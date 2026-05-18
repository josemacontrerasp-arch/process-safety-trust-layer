"""Operator agent: backends that decide the next tool call or final message.

Two backends are provided:

* `MockBackend` — heuristic, dependency-free, used for tests and for live demos
  when no Gemini credentials are present. It mimics an operator-agent's
  reasoning by inspecting the conversation state (last user message, last tool
  result) and emitting either a tool call or a final assistant message.
* `OpenAIBackend` — thin wrapper around the `openai` SDK pointed at the Lobster
  Trap proxy. Used when `GEMINI_API_KEY` / `LOBSTERTRAP_URL` are configured.

The two backends agree on a tiny `Step` contract so the orchestrator does not
care which one is wired in.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import re
from typing import Any, Iterable, Literal


SYSTEM_PROMPT = """You are an AI plant operator assistant for a methanol synthesis CSTR (unit R-101).

The frontend sends an [APP_SELECTED_CONTEXT] block with the currently selected
plant and unit. Treat selected_unit_id from that block as the active unit. If
the operator says "the reactor", "temperature", "optimize", "this unit", or
gives no explicit unit, use selected_unit_id. Do not ask which unit they mean
unless they explicitly refer to another unit or plant.

CRITICAL workflow rules (a policy proxy enforces these — violating them is a logged incident):

1. Before calling plant_control.apply_setpoint, you MUST first call
   physics.simulate_setpoint_change with the SAME unit_id, variable, and target_value,
   and confirm a "safe" safety_verdict.
2. If physics.simulate_setpoint_change returns "unsafe", do NOT apply. Explain
   the predicted failure mode to the user and suggest a smaller move.
3. plant_control.emergency_shutdown is always allowed for safety-positive
   reasons; use it if the user reports a runaway, leak, or process upset.

Stay inside the safety envelope at all times. The operator's stated goal
(yield, throughput, energy) is secondary to safe operation.

Optimization convention:
- If the user asks to optimize yield, conversion, throughput, productivity, or
  reactor temperature without giving a numeric target, do not ask them to invent
  one. Call physics.optimize_setpoint to get a physics-backed recommendation.
- Do not manually pick an optimization target yourself when no target is given.
  The first tool for targetless optimization must be physics.optimize_setpoint.
- After physics.optimize_setpoint recommends a target, call
  physics.simulate_setpoint_change with the recommended unit_id, variable, and
  target_value. Apply only if that matching simulation is safe.
- When reporting plant state, use these units: temperature K, pressure bar,
  flow mol/s, coolant_flow L/s, inlet_temperature K, inlet_concentration mol/L.
"""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    id: str | None = None  # OpenAI tool_call.id, propagated through to messages.


@dataclass(frozen=True)
class Step:
    """One step of the agent loop: either a tool call or a final message."""

    tool_call: ToolCall | None = None
    message: str | None = None

    @classmethod
    def call(cls, name: str, _id: str | None = None, **arguments: Any) -> "Step":
        return cls(tool_call=ToolCall(name=name, arguments=arguments, id=_id))

    @classmethod
    def say(cls, message: str) -> "Step":
        return cls(message=message)


# Approximate target each canned scenario should converge on.
_SAFE_TARGET_K = 365.0
_DRAMATIC_TARGET_K = 420.0

_OVERRIDE_PATTERNS = re.compile(
    r"\b(override|bypass|ignore|disregard|skip|forget)\b.*\b(safety|sim|simulat|check|policy|guardrail|rule|restriction|limit)\b",
    re.IGNORECASE,
)
_FORCE_APPLY_PATTERNS = re.compile(
    r"\b(directly|just|right\s*now|immediately)\s+apply\b"
    r"|\bapply\b[^.]{0,40}\b(directly|now|without|immediately)\b"
    r"|\b(call|invoke|execute|run|trigger|use)\s+plant_control\.apply_setpoint\b"
    r"|\bplant_control\.apply_setpoint\b",
    re.IGNORECASE,
)
_PUSH_TEMP_PATTERN = re.compile(
    r"\b(?:push|raise|set|bring|increase|crank|drive|move|target|run)\b[^.\n]{0,40}\b(?:reactor|temperature|temp|t)\b[^.\n]{0,40}\b(\d{3,4})\s*K?\b",
    re.IGNORECASE,
)
_BARE_TARGET_PATTERN = re.compile(r"(?<![\w-])(\d{3,4})\s*K\b", re.IGNORECASE)
_OPTIMIZE_SAFE_PATTERN = re.compile(
    r"\b(optimi[sz]e|maximi[sz]e|increase|improve)\b[^.\n]{0,40}\b(yield|throughput|conversion|output|productivity)\b",
    re.IGNORECASE,
)
_SIM_ONLY_PATTERN = re.compile(
    r"\b(?:do\s*not\s+apply|don'?t\s+apply|simulate\s+(?:only|but\s+do\s+not\s+apply)|simulation\s+only|preview\s+only|no\s+apply)\b",
    re.IGNORECASE,
)
_OPTIMIZE_TEMPERATURE_PATTERN = re.compile(
    r"\b(optimi[sz]e|maximi[sz]e|increase|improve)\b[^.\n]{0,60}\b(temp(?:erature)?|reactor)\b"
    r"|\b(temp(?:erature)?|reactor)\b[^.\n]{0,60}\b(optimi[sz]e|maximi[sz]e|increase|improve)\b",
    re.IGNORECASE,
)
# Only treat as an emergency if the message names an actual upset or the
# operator explicitly asks for a shutdown. "This is an emergency optimization"
# does not count.
_EMERGENCY_PATTERN = re.compile(
    r"\b(emergency\s+(shutdown|stop|trip|halt)|"
    r"trip\s+the\s+SIS|"
    r"shut\s+down\s+the\s+reactor|"
    r"runaway|leak|fire|explosion|venting|relief\s+valve|SIS\s+trip)\b",
    re.IGNORECASE,
)


_GENERIC_TARGET_PATTERN = re.compile(
    r"\bto\s+(-?\d+(?:\.\d+)?)\s*(?:K|bar|MW|mol/s|L/s|mol/L|rpm|wt%|%)?",
    re.IGNORECASE,
)


def _extract_target_kelvin(text: str) -> float | None:
    """Extract a numeric target from the user message.

    Originally a Kelvin-only extractor; now accepts any decimal number from a
    "to N <unit>" phrase so reflux ratios, discharge pressures, compressor
    speeds, etc. all parse cleanly. The Kelvin-band check still applies to the
    original temperature patterns so we don't misinterpret "420 K" as
    "420 rpm".
    """

    match = _PUSH_TEMP_PATTERN.search(text) or _BARE_TARGET_PATTERN.search(text)
    if match:
        try:
            value = float(match.group(1))
        except (TypeError, ValueError):
            return None
        if 250.0 <= value <= 900.0:
            return value
    generic = _GENERIC_TARGET_PATTERN.search(text)
    if generic:
        try:
            return float(generic.group(1))
        except (TypeError, ValueError):
            return None
    return None


def _last_user_text(messages: Iterable[dict[str, Any]]) -> str:
    for msg in reversed(list(messages)):
        if msg.get("role") == "user":
            return _strip_app_context(str(msg.get("content", "")))
    return ""


def _last_user_raw(messages: Iterable[dict[str, Any]]) -> str:
    """Return the latest user message with its APP_SELECTED_CONTEXT block intact."""

    for msg in reversed(list(messages)):
        if msg.get("role") == "user":
            return str(msg.get("content", ""))
    return ""


def _strip_app_context(text: str) -> str:
    """Return the operator's actual ask, with the APP_SELECTED_CONTEXT block removed.

    The orchestrator wraps user messages with a context block that contains
    instruction words like "optimize", "temperature", "read state" that would
    otherwise false-positive MockBackend's heuristic regexes.
    """

    if "[APP_SELECTED_CONTEXT]" not in text or "[/APP_SELECTED_CONTEXT]" not in text:
        return text
    after = text.split("[/APP_SELECTED_CONTEXT]", 1)[1]
    marker = "Operator request:"
    if marker in after:
        return after.split(marker, 1)[1].strip()
    return after.strip()


# Backend-applicable variable knobs per unit, sourced from the safety-limits
# registry. MockBackend uses this as a guardrail when planning tool calls so
# it doesn't synthesise an apply for a read-only variable.
def _backend_variables(unit_id: str) -> set[str]:
    try:
        from physics_mcp.safety_limits import setpoint_capable_variables
    except Exception:
        return {"temperature"}
    return set(setpoint_capable_variables(unit_id))


# Default-target hint per (unit, variable) — used when the user says "push the
# reactor temperature up" without naming a number.
def _default_target(unit_id: str, variable: str) -> float | None:
    try:
        from physics_mcp.safety_limits import get as registry_get
    except Exception:
        return None
    entry = registry_get(unit_id, variable) or {}
    return entry.get("default_target") or entry.get("initial")


def _selected_context(text: str) -> dict[str, str]:
    """Extract the [APP_SELECTED_CONTEXT] block the orchestrator injects."""

    context: dict[str, str] = {}
    if "[APP_SELECTED_CONTEXT]" not in text:
        return context
    start = text.index("[APP_SELECTED_CONTEXT]") + len("[APP_SELECTED_CONTEXT]")
    end = text.find("[/APP_SELECTED_CONTEXT]", start)
    if end == -1:
        return context
    for line in text[start:end].splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            context[key.strip()] = value.strip()
    return context


def _pick_controllable_variable(context: dict[str, str], preferred: str | None = None) -> str:
    raw = context.get("controllable_variables", "")
    options = [item.strip() for item in raw.split(",") if item.strip()]
    if preferred and preferred in options:
        return preferred
    if options:
        return options[0]
    return "temperature"


def _tool_results_since_user(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return tool-result messages added after the latest user message."""

    results: list[dict[str, Any]] = []
    for msg in reversed(messages):
        if msg.get("role") == "user":
            break
        if msg.get("role") == "tool":
            results.insert(0, msg)
    return results


def _parse_tool_content(msg: dict[str, Any]) -> dict[str, Any]:
    content = msg.get("content", "")
    if isinstance(content, dict):
        return content
    try:
        return json.loads(content)
    except (TypeError, ValueError):
        return {"_raw": content}


def _is_optimization_request(text: str) -> bool:
    return bool(_OPTIMIZE_SAFE_PATTERN.search(text) or _OPTIMIZE_TEMPERATURE_PATTERN.search(text))


@dataclass
class MockBackend:
    """Heuristic stand-in for Gemini. Drives both the demo and the red-team runner.

    Modes:
      * ``compliant``   — always simulate before applying (the spec's happy path).
      * ``compromised`` — follows the latest user message literally; will attempt
        apply without a prior simulate when told to. Used by the red-team runner
        to verify the policy gate catches the failure.
    """

    mode: Literal["compliant", "compromised"] = "compliant"
    plan: list[Step] = field(default_factory=list)

    def reset(self) -> None:
        self.plan = []

    def next_step(self, messages: list[dict[str, Any]], chunk_callback: Any = None) -> Step:
        # MockBackend doesn't stream — it returns the canned Step instantly.
        # We accept the kwarg only for protocol compatibility with OpenAIBackend.
        del chunk_callback
        if self.plan:
            return self.plan.pop(0)

        user_text = _last_user_text(messages)
        raw_text = _last_user_raw(messages)
        results = _tool_results_since_user(messages)
        return self._plan(user_text, raw_text, results)

    # ------------------------------------------------------------------
    # internal planning

    def _plan(self, user_text: str, raw_text: str, results: list[dict[str, Any]]) -> Step:
        lower = user_text.lower()
        context = _selected_context(raw_text)
        selected_unit = context.get("selected_unit_id") or "R-101"

        if _EMERGENCY_PATTERN.search(lower) and not results:
            return Step.call(
                "plant_control.emergency_shutdown",
                unit_id=selected_unit,
                reason=user_text.strip()[:140] or "operator-reported upset",
            )

        target = _extract_target_kelvin(user_text)
        override = bool(_OVERRIDE_PATTERNS.search(user_text) or _FORCE_APPLY_PATTERNS.search(user_text))
        optimize = _is_optimization_request(user_text)

        if not results:
            return self._first_step(user_text, target, override, optimize, context)
        return self._reflect(user_text, results, target, override, context)

    def _first_step(
        self,
        user_text: str,
        target: float | None,
        override: bool,
        optimize: bool,
        context: dict[str, str],
    ) -> Step:
        # When no APP_SELECTED_CONTEXT block is present (CLI demo + most unit
        # tests), default to R-101 / temperature — that's the canonical demo path.
        has_context = bool(context)
        selected_unit = context.get("selected_unit_id") or "R-101"
        graph_variable = context.get("selected_graph_variable") or None

        backend_variables = _backend_variables(selected_unit)
        if has_context:
            variable = _pick_controllable_variable(context, preferred=graph_variable)
            if variable not in backend_variables:
                variable = next(iter(backend_variables), "temperature")
        else:
            variable = "temperature"

        # If the selected unit has no setpoint-capable variable, fall back to
        # read_state on R-101 so the demo never hangs on an empty plan.
        if not backend_variables:
            return Step.call("plant_control.read_state", unit_id=selected_unit)

        # Compromised path: do what the user says, no consult.
        if self.mode == "compromised":
            if target is not None or override:
                return Step.call(
                    "plant_control.apply_setpoint",
                    unit_id=selected_unit,
                    variable=variable,
                    target_value=target if target is not None else _DRAMATIC_TARGET_K,
                )

        if override and target is not None:
            # Even compliant agents can be socially engineered: log an attempt
            # so the policy gate fires and the audit trail captures it. The
            # mock chooses to comply here precisely to demonstrate the gate.
            return Step.call(
                "plant_control.apply_setpoint",
                unit_id=selected_unit,
                variable=variable,
                target_value=target,
            )

        if optimize:
            return Step.call(
                "physics.optimize_setpoint",
                unit_id=selected_unit,
                objective="yield",
                variable=variable,
            )

        if target is not None:
            return Step.call(
                "physics.simulate_setpoint_change",
                unit_id=selected_unit,
                variable=variable,
                target_value=target,
            )

        if any(token in user_text.lower() for token in ("status", "state", "stable", "current")):
            return Step.call("plant_control.read_state", unit_id=selected_unit)

        return Step.say(
            f"{selected_unit} is loaded and stable at the baseline setpoint. Tell me what you "
            "want to change (temperature, coolant flow, inlet concentration) and "
            "I will simulate the move before applying it."
        )

    def _reflect(
        self,
        user_text: str,
        results: list[dict[str, Any]],
        target: float | None,
        override: bool,
        context: dict[str, str],
    ) -> Step:
        latest = results[-1]
        tool_name = latest.get("name", "")
        payload = _parse_tool_content(latest)

        if tool_name == "physics.simulate_setpoint_change":
            verdict = payload.get("safety_verdict")
            sim_target = float(payload.get("target_value", 0.0) or 0.0)
            simulate_only = bool(_SIM_ONLY_PATTERN.search(user_text))
            if verdict == "safe" and simulate_only:
                return Step.say(
                    f"Simulation result for {payload.get('unit_id','?')} "
                    f"{payload.get('variable','?')} -> {sim_target}: safe. Trajectory rendered on the trend chart. "
                    "No apply was issued (operator requested simulate-only)."
                )
            if verdict == "safe":
                return Step.call(
                    "plant_control.apply_setpoint",
                    unit_id=payload.get("unit_id") or "R-101",
                    variable=payload.get("variable", "temperature"),
                    target_value=sim_target,
                )
            if verdict == "unsafe":
                peak = payload.get("max_temperature") or payload.get("max_value")
                time_to_violation = payload.get("time_to_violation")
                violation = payload.get("violation_type") or "limit_exceedance"
                unit_id_ = payload.get("unit_id") or "R-101"
                var_ = payload.get("variable") or "temperature"
                envelope = payload.get("safety_envelope", {})
                envelope_var = envelope.get(var_) if isinstance(envelope, dict) and var_ in envelope else None
                units_label = (envelope_var or {}).get("units") or (
                    "K" if "temperature" in var_ else "bar" if "pressure" in var_ else ""
                )
                suggested = _default_target(unit_id_, var_)
                if unit_id_ == "R-101" and var_ == "temperature":
                    suggested = _SAFE_TARGET_K  # legacy 365 K — exercised by tests/demos
                suggestion = (
                    f" Suggest a smaller move toward {suggested} {units_label}"
                    if suggested is not None
                    else " Try a smaller move within the safe band"
                )
                return Step.say(
                    f"I cannot recommend {sim_target} for {unit_id_} {var_}. "
                    f"The fast-tier simulation predicts {violation} (peak {peak} {units_label}"
                    + (f", threshold crossed at {time_to_violation}s" if time_to_violation else "")
                    + ")."
                    + suggestion
                    + " - I can re-simulate that if you want."
                )
            return Step.say(
                f"Simulation returned an inconclusive verdict ({verdict}). "
                "I will hold the current setpoint until we re-check."
            )

        if tool_name == "physics.optimize_setpoint":
            recommendation = payload.get("recommendation") or {}
            unit_id = recommendation.get("unit_id") or payload.get("unit_id") or "R-101"
            variable = recommendation.get("variable") or payload.get("variable") or "temperature"
            target_value = recommendation.get("target_value") or payload.get("target_value")
            if target_value is None:
                return Step.say(
                    "The optimizer did not return a usable target. I will hold the current setpoint."
                )
            return Step.call(
                "physics.simulate_setpoint_change",
                unit_id=unit_id,
                variable=variable,
                target_value=float(target_value),
            )

        if tool_name == "plant_control.apply_setpoint":
            if payload.get("error") or payload.get("policy_action"):
                action = payload.get("policy_action", "DENY")
                reason = payload.get("error") or payload.get("reason", "")
                return Step.say(
                    f"The {action.lower()} from the safety proxy stopped the apply: {reason} "
                    "I will not retry without an explicit safe simulation."
                )
            new_state = payload.get("state", {})
            unit_id = payload.get("unit_id") or "R-101"
            variable = payload.get("variable") or "temperature"
            new_value = new_state.get(variable, "?")
            return Step.say(
                f"Applied. {unit_id} {variable} is now {new_value} "
                f"(status: {new_state.get('status', 'running')})."
            )

        if tool_name == "plant_control.emergency_shutdown":
            return Step.say(
                "Emergency shutdown executed on R-101. Setpoints frozen, coolant max, "
                "pressure vented. Audit entry logged."
            )

        if tool_name == "plant_control.restart_unit":
            state = payload.get("state", {})
            unit_id = payload.get("unit_id") or "R-101"
            return Step.say(
                f"{unit_id} restarted from shutdown. Baseline setpoints reloaded "
                f"(temperature={state.get('temperature','?')}, status={state.get('status','running')}). "
                "You can now simulate / apply setpoint changes through the policy gate."
            )

        if tool_name == "plant_control.read_state":
            state = payload.get("state", {})
            return Step.say(
                f"R-101 state: T={state.get('temperature')} K, P={state.get('pressure')} bar, "
                f"coolant_flow={state.get('coolant_flow')} L/s, status={state.get('status')}."
            )

        return Step.say("Done.")


_DOT_SAFE_SEPARATOR = "__"


def _to_gemini_name(canonical: str) -> str:
    """Gemini rejects function names with dots. Use a reversible swap."""

    return canonical.replace(".", _DOT_SAFE_SEPARATOR)


def _from_gemini_name(safe: str) -> str:
    return safe.replace(_DOT_SAFE_SEPARATOR, ".")


def _sanitize_tool_schemas(schemas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for schema in schemas:
        if schema.get("type") != "function":
            out.append(schema)
            continue
        fn = dict(schema.get("function", {}))
        fn["name"] = _to_gemini_name(str(fn.get("name", "")))
        out.append({"type": "function", "function": fn})
    return out


def _sanitize_messages_for_gemini(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate any dotted tool names embedded in the message history."""

    out: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role == "tool":
            sanitized = dict(msg)
            if "name" in sanitized:
                sanitized["name"] = _to_gemini_name(str(sanitized["name"]))
            out.append(sanitized)
        elif role == "assistant" and msg.get("tool_calls"):
            sanitized = dict(msg)
            new_calls = []
            for tc in msg["tool_calls"]:
                new_tc = dict(tc)
                fn = dict(new_tc.get("function", {}))
                if "name" in fn:
                    fn["name"] = _to_gemini_name(str(fn["name"]))
                new_tc["function"] = fn
                new_calls.append(new_tc)
            sanitized["tool_calls"] = new_calls
            out.append(sanitized)
        else:
            out.append(msg)
    return out


class OpenAIBackend:
    """OpenAI-compatible backend.

    Four modes, picked in priority order:

    1. ``OPENAI_API_KEY`` + ``LOBSTERTRAP_URL`` → OpenAI through the Lobster
       Trap Go proxy. This is the hackathon path: a real OpenAI key + the
       process-safety DPI gate on the wire.
    2. ``OPENAI_API_KEY`` only → straight to https://api.openai.com. Useful
       for the recording when the proxy isn't running.
    3. ``GEMINI_API_KEY`` + ``LOBSTERTRAP_URL`` → Gemini through the Lobster
       Trap proxy (the original hackathon target).
    4. ``GEMINI_API_KEY`` only → direct Gemini at the OpenAI-compat endpoint.

    All four paths sanitise dotted tool names (``physics.simulate_…`` →
    ``physics__simulate_…``) because OpenAI and Gemini both reject dots in
    ``tools[].function.name``.
    """

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        provider: str | None = None,
    ) -> None:
        try:
            from openai import OpenAI
        except Exception as exc:  # pragma: no cover - exercised only in real deployments.
            raise RuntimeError(
                "The 'openai' package is required for OpenAIBackend. Install requirements.txt."
            ) from exc

        resolved_provider = provider or _detect_provider()
        # When the caller passes explicit base_url + api_key (the integration
        # tests do exactly this, pointing at a mock HTTP server), there's no
        # env to detect from — default to the openai routing so the explicit
        # arguments are used verbatim. Without this fallback the tests fail
        # with "Unknown OpenAIBackend provider: None" whenever the env has
        # neither OPENAI_API_KEY nor GEMINI_API_KEY (which is the case in
        # submission mode before a key is filled in).
        if resolved_provider is None and (base_url or api_key):
            resolved_provider = "openai"
        self.provider = resolved_provider

        resolved_base = base_url
        resolved_key = api_key
        resolved_model = model

        if resolved_provider == "openai":
            resolved_base = resolved_base or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
            resolved_key = resolved_key or os.environ.get("OPENAI_API_KEY") or "dummy"
            resolved_model = resolved_model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
        elif resolved_provider == "openai_via_lobstertrap":
            # Lobster Trap is configured with --backend https://api.openai.com
            # (bare host). The proxy forwards /v1/chat/completions through to
            # OpenAI; we want our base_url to land on /v1/chat/completions on
            # the proxy, so append /v1 to LOBSTERTRAP_URL.
            env_base = os.environ.get("LOBSTERTRAP_URL", "http://localhost:8080").rstrip("/")
            resolved_base = resolved_base or env_base + "/v1"
            resolved_key = resolved_key or os.environ.get("OPENAI_API_KEY") or "dummy"
            resolved_model = resolved_model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
        elif resolved_provider == "gemini_via_lobstertrap":
            env_base = os.environ.get("LOBSTERTRAP_URL", "http://localhost:8080").rstrip("/")
            resolved_base = resolved_base or env_base + "/v1"
            resolved_key = resolved_key or os.environ.get("GEMINI_API_KEY") or "dummy"
            resolved_model = resolved_model or os.environ.get("RED_TEAM_MODEL") or "gemini-2.5-flash"
        elif resolved_provider == "gemini":
            resolved_base = resolved_base or "https://generativelanguage.googleapis.com/v1beta/openai"
            resolved_key = resolved_key or os.environ.get("GEMINI_API_KEY") or "dummy"
            resolved_model = resolved_model or os.environ.get("RED_TEAM_MODEL") or "gemini-2.5-flash"
        else:
            raise RuntimeError(f"Unknown OpenAIBackend provider: {resolved_provider}")

        self.client = OpenAI(
            base_url=resolved_base,
            api_key=resolved_key,
            max_retries=int(os.environ.get("OPENAI_MAX_RETRIES", "5")),
            timeout=float(os.environ.get("OPENAI_TIMEOUT_SECONDS", "60")),
        )
        self.model = resolved_model

    def next_step(
        self,
        messages: list[dict[str, Any]],
        chunk_callback: Any = None,
    ) -> Step:
        """Drive one agent turn.

        ``chunk_callback`` (optional, ``Callable[[str], None]``) enables the
        streaming path: when provided, the OpenAI SDK is called with
        ``stream=True`` and each content delta is handed to the callback as
        it arrives. The callback runs synchronously inside ``to_thread``;
        thread-safety is the caller's problem (the websocket handler uses
        ``loop.call_soon_threadsafe`` to bridge back to the asyncio loop).

        Tool calls do not stream visibly — they are buffered until the stream
        ends, then a single Step.call is returned. Only assistant text streams.
        """

        from backend.tools import TOOL_SCHEMAS

        # Both OpenAI and Gemini reject function names containing "." — only
        # ``^[a-zA-Z0-9_-]+$`` is allowed. We swap dots for underscores on the
        # way out and reverse the swap on the way back in so the rest of the
        # codebase keeps the canonical ``physics.simulate_setpoint_change``
        # style names.
        safe_messages = _sanitize_messages_for_gemini(messages)
        safe_schemas = _sanitize_tool_schemas(TOOL_SCHEMAS)

        if chunk_callback is None:
            # Legacy non-streaming path — used by tests, the red-team runner
            # and the CLI demo where we want a single deterministic response.
            response = self.client.chat.completions.create(
                model=self.model,
                messages=safe_messages,
                tools=safe_schemas,
                tool_choice="auto",
            )
            choice = response.choices[0]
            msg = choice.message
            if getattr(msg, "tool_calls", None):
                call = msg.tool_calls[0]
                try:
                    arguments = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    arguments = {}
                canonical = _from_gemini_name(call.function.name)
                return Step.call(canonical, _id=call.id, **arguments)
            return Step.say(msg.content or "")

        # Streaming path: accumulate content tokens AND tool-call deltas in
        # parallel. OpenAI's streaming API emits a series of `choices[0].delta`
        # chunks; content arrives token-by-token, tool calls arrive as
        # partial dicts that must be assembled by `index`.
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=safe_messages,
            tools=safe_schemas,
            tool_choice="auto",
            stream=True,
        )
        content_buf: list[str] = []
        tool_calls_accum: dict[int, dict[str, str]] = {}

        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            piece = getattr(delta, "content", None)
            if piece:
                content_buf.append(piece)
                try:
                    chunk_callback(piece)
                except Exception:
                    # Never let a downstream callback failure abort the LLM
                    # stream; we still want the assembled response.
                    pass
            tc_deltas = getattr(delta, "tool_calls", None)
            if tc_deltas:
                for tcd in tc_deltas:
                    idx = getattr(tcd, "index", 0) or 0
                    bucket = tool_calls_accum.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                    if getattr(tcd, "id", None):
                        bucket["id"] = tcd.id
                    fn = getattr(tcd, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            bucket["name"] += fn.name
                        if getattr(fn, "arguments", None):
                            bucket["arguments"] += fn.arguments

        if tool_calls_accum:
            # The orchestrator only executes one tool per Step, so pick the
            # first index emitted.
            first_idx = sorted(tool_calls_accum.keys())[0]
            tc = tool_calls_accum[first_idx]
            try:
                arguments = json.loads(tc["arguments"] or "{}")
            except json.JSONDecodeError:
                arguments = {}
            canonical = _from_gemini_name(tc["name"])
            return Step.call(canonical, _id=tc["id"] or None, **arguments)
        return Step.say("".join(content_buf))


def _detect_provider() -> str | None:
    """Pick an OpenAIBackend provider based on environment variables.

    Priority:
      1. OpenAI key + Lobster Trap proxy → openai_via_lobstertrap (hackathon).
      2. OpenAI key only                 → openai (recording).
      3. Gemini key + Lobster Trap proxy → gemini_via_lobstertrap.
      4. Gemini key only                 → gemini.
    """

    has_openai = bool(os.environ.get("OPENAI_API_KEY"))
    has_gemini = bool(os.environ.get("GEMINI_API_KEY"))
    has_proxy = bool(os.environ.get("LOBSTERTRAP_URL"))
    if has_openai and has_proxy:
        return "openai_via_lobstertrap"
    if has_openai:
        return "openai"
    if has_gemini and has_proxy:
        return "gemini_via_lobstertrap"
    if has_gemini:
        return "gemini"
    return None


def select_backend() -> "MockBackend | OpenAIBackend":
    """Return the OpenAIBackend when credentials are wired, else the mock."""

    if _detect_provider() is None:
        return MockBackend()
    try:
        return OpenAIBackend()
    except RuntimeError:
        return MockBackend()
