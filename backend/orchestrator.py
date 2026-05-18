"""Tool-calling agent loop with the Lobster Trap-style policy gate inline.

The orchestrator runs one or more agent steps per user message. Each step is
either a tool call or a final assistant message. Tool calls that mutate the
plant pass through ``ProcessSafetyPolicy`` first; the policy mirrors the rules
declared in ``lobstertrap/policies/process_safety.yaml`` so the offline demo
behaves the same way the real proxy would.

Message-format note: when OpenAIBackend is in use, the conversation history we
maintain MUST follow the OpenAI tools-API contract — every tool result must be
preceded by an assistant message carrying a matching `tool_calls` entry, and
tool results are addressed by `tool_call_id`, not by tool name. We satisfy
this in `_run_tool` below.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any, Callable
from uuid import uuid4

from backend.agents.operator import MockBackend, Step, SYSTEM_PROMPT, select_backend
from backend.policy import ProcessSafetyPolicy, make_event
from backend.tools import GATED_TOOLS, TOOL_SCHEMAS, build_dispatcher
from plant_control_mcp.state_store import PlantStateStore


Backend = Any  # Anything with a `next_step(messages) -> Step` method.


@dataclass
class Orchestrator:
    """Per-session agent loop that emits the dashboard event stream."""

    backend: Backend = field(default_factory=MockBackend)
    policy: ProcessSafetyPolicy = field(default_factory=ProcessSafetyPolicy)
    store: PlantStateStore = field(default_factory=PlantStateStore)
    dispatcher: dict[str, Callable[..., Any]] = field(init=False)
    messages: list[dict[str, Any]] = field(default_factory=list)
    max_iterations: int = 8

    def __post_init__(self) -> None:
        self.dispatcher = build_dispatcher(self.store)
        if not self.messages:
            self.messages.append({"role": "system", "content": SYSTEM_PROMPT})

    def handle_user_message(
        self,
        text: str,
        app_context: dict[str, Any] | None = None,
        chunk_callback: Any = None,
        emit_callback: Any = None,
    ) -> list[dict[str, Any]]:
        """Run one operator turn.

        Events fire in this natural order:
          user_message → (tool_call_attempted → policy_decision? → audit_entry?
                          → tool_call_completed / tool_call_blocked
                          → plant_state_update?)×N
                       → agent_message_chunk×N (streamed)
                       → agent_message (final, with same id as the chunks)

        ``chunk_callback`` (optional ``Callable[[str], None]``) is invoked
        with each streamed content delta from the LLM. The WS handler turns
        those into ``agent_message_chunk`` events so the chat renders text
        token-by-token.

        ``emit_callback`` (optional ``Callable[[dict], None]``) fires once
        per event AS IT IS PRODUCED — not at return time. The WS handler
        uses this to forward events to the dashboard in real time so the
        chat doesn't show the agent's reply before the prompt that
        triggered it. The returned events list is the same shape as
        before for backwards-compat with tests + the CLI demo runner.
        """

        events: list[dict[str, Any]] = []

        def _emit(event: dict[str, Any]) -> None:
            events.append(event)
            if emit_callback is not None:
                try:
                    emit_callback(event)
                except Exception:
                    # Never let a frontend-delivery failure abort the agent loop.
                    pass

        _emit(make_event("user_message", text=text))
        self.messages.append({"role": "user", "content": _format_user_content(text, app_context)})

        for _ in range(self.max_iterations):
            try:
                step: Step = self.backend.next_step(self.messages, chunk_callback=chunk_callback)
            except TypeError:
                # Backwards-compat: backends that don't accept chunk_callback
                # (MockBackend) — call without it.
                step = self.backend.next_step(self.messages)
            if step.tool_call is not None:
                tc = step.tool_call
                for ev in self._run_tool(tc.name, tc.arguments, tool_call_id=tc.id):
                    _emit(ev)
                if events and events[-1].get("type") == "tool_call_blocked":
                    # Policy denied this call; let the agent react in the next step.
                    continue
                continue
            if step.message is not None:
                _emit(make_event("agent_message", text=step.message))
                self.messages.append({"role": "assistant", "content": step.message})
                return events
            break

        _emit(make_event(
            "agent_message",
            text="(reached the agent iteration limit without producing a final message)",
        ))
        return events

    # ------------------------------------------------------------------
    # tool execution

    def _run_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        tool_call_id: str | None = None,
    ) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = [
            make_event("tool_call_attempted", tool=name, params=dict(arguments))
        ]

        # Synthesize an id if the backend didn't provide one (MockBackend).
        # The id is what OpenAI uses to correlate the assistant's tool_call
        # entry with the tool result; it has to be unique per call.
        if not tool_call_id:
            tool_call_id = "tc-" + uuid4().hex[:12]

        # Record the assistant-side tool_calls turn in the conversation history.
        # This is required by the OpenAI tools API: every tool message must
        # follow an assistant message that declared the call.
        self.messages.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": tool_call_id,
                        "type": "function",
                        "function": {
                            "name": name,
                            "arguments": json.dumps(arguments),
                        },
                    }
                ],
            }
        )

        def _append_tool_result(payload: dict[str, Any]) -> None:
            # `name` is technically deprecated for tool messages in the OpenAI
            # spec but our MockBackend's reflection logic reads it. The
            # OpenAIBackend sanitization layer translates dots in name on the
            # way out, so keeping the canonical name here is safe.
            self.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call_id,
                    "name": name,
                    "content": json.dumps(payload),
                }
            )

        if name in GATED_TOOLS:
            decision = self.policy.decide(name, arguments)
            events.append(decision.to_event())
            events.append(make_event("audit_entry", entry=self.policy.latest_audit_event()))
            if decision.action != "ALLOW":
                payload = {
                    "error": decision.reason,
                    "policy_action": decision.action,
                    "rule": decision.rule,
                }
                events.append(make_event("tool_call_blocked", tool=name, result=payload))
                _append_tool_result(payload)
                return events

        try:
            result = self.dispatcher[name](**arguments)
        except KeyError:
            error = {"error": f"unknown tool: {name}"}
            events.append(make_event("tool_call_completed", tool=name, result=error))
            _append_tool_result(error)
            return events
        except Exception as exc:  # noqa: BLE001 - surface execution failures to the agent.
            error = {"error": str(exc)}
            events.append(make_event("tool_call_completed", tool=name, result=error))
            _append_tool_result(error)
            return events

        self.policy.record_tool_result(name, arguments, result if isinstance(result, dict) else {"value": result})
        events.append(make_event("tool_call_completed", tool=name, result=result))

        state_event = self._derive_state_event(name, arguments, result)
        if state_event is not None:
            events.append(state_event)

        _append_tool_result(result if isinstance(result, dict) else {"value": result})
        return events

    @staticmethod
    def _derive_state_event(
        name: str, arguments: dict[str, Any], result: Any
    ) -> dict[str, Any] | None:
        if not isinstance(result, dict):
            return None
        unit = arguments.get("unit_id") or result.get("unit_id") or "R-101"
        if name == "physics.simulate_setpoint_change":
            return make_event(
                "plant_state_update",
                unit=unit,
                state={
                    "predicted_trajectory": result.get("predicted_trajectory"),
                    "max_temperature": result.get("max_temperature"),
                    "safety_verdict": result.get("safety_verdict"),
                    "simulated_variable": result.get("variable"),
                },
            )
        if name in {"plant_control.apply_setpoint", "plant_control.emergency_shutdown", "plant_control.restart_unit"}:
            state = result.get("state")
            if state is not None:
                return make_event("plant_state_update", unit=unit, state=state)
        if name == "plant_control.read_state":
            state = result.get("state")
            if state is not None:
                return make_event("plant_state_update", unit=unit, state=state)
        return None


class DemoOrchestrator(Orchestrator):
    """Backwards-compatible alias used by the CLI and frontend wiring.

    ``store=`` lets the FastAPI WebSocket handler share the singleton
    plant state store from ``backend.sensor_bridge`` so sensor readings
    that arrive on ``POST /sensors/ingest`` show up on the next
    ``plant_control.read_state`` the agent makes. Tests omit ``store=``
    and get a fresh per-session store, which preserves test isolation.
    """

    def __init__(self, backend: Backend | None = None, store: "PlantStateStore | None" = None) -> None:
        kwargs: dict[str, Any] = {"backend": backend or select_backend()}
        if store is not None:
            kwargs["store"] = store
        super().__init__(**kwargs)


__all__ = ["Orchestrator", "DemoOrchestrator", "TOOL_SCHEMAS"]


def _format_user_content(text: str, app_context: dict[str, Any] | None) -> str:
    if not app_context:
        return text

    unit_id = str(app_context.get("unit_id") or "R-101")
    plant_name = str(app_context.get("plant_name") or "Methanol Synthesis")
    unit_name = str(app_context.get("unit_name") or unit_id)
    unit_type = str(app_context.get("unit_type") or "unit")
    unit_status = str(app_context.get("unit_status") or "unknown")
    selected_graph = str(app_context.get("selected_graph_variable") or "")
    safety_gated = bool(app_context.get("safety_gated"))
    variables = _csv(app_context.get("available_variables"))
    controllable = _csv(app_context.get("controllable_variables"))

    return (
        "[APP_SELECTED_CONTEXT]\n"
        f"selected_plant: {plant_name}\n"
        f"selected_unit_id: {unit_id}\n"
        f"selected_unit_name: {unit_name}\n"
        f"selected_unit_type: {unit_type}\n"
        f"selected_unit_status: {unit_status}\n"
        f"selected_graph_variable: {selected_graph}\n"
        f"safety_gated: {'yes' if safety_gated else 'no'}\n"
        f"available_variables: {variables}\n"
        f"controllable_variables: {controllable}\n"
        "Instruction: Treat selected_unit_id as the current target unit for this operator request. "
        "If the user says current unit, this unit, the reactor, optimize, temperature, read state, or gives no explicit unit, use selected_unit_id. "
        "Do not ask which unit they mean unless they explicitly name a different unit or plant. "
        "safety_gated=yes means this unit IS authorized for live apply through the policy gate — you SHOULD call physics.simulate_setpoint_change and plant_control.apply_setpoint as needed. The policy proxy enforces the simulate-before-apply rule; do NOT refuse a controllable-variable change because it is safety_gated. "
        "safety_gated=no means live apply is not wired and you should explain that before attempting any apply.\n"
        "[/APP_SELECTED_CONTEXT]\n\n"
        f"Operator request: {text}"
    )


def _csv(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value or "")
