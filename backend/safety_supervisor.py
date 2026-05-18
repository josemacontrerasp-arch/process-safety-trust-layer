"""Safety Supervisor agent — independent second LLM persona.

This is the "second pair of eyes" agent. It runs alongside the Operator
agent (which lives in ``backend/agents/operator.py``) but with a completely
separate context, system prompt, and role:

  Operator agent     — driven by user chat; can call tools (simulate, apply,
                        emergency_shutdown); takes action.
  Safety Supervisor  — driven by sensor_anomaly events; NO tool access;
                        produces a brief independent assessment + recommended
                        action; just advises.

The split matters for the hackathon "best use of Gemini/OpenAI" angle:
two distinct LLM personas, both watching the same plant, neither one's
context bleeding into the other. The supervisor speaks first when something
goes wrong — its message appears in the chat as a coloured ``[SUPERVISOR]``
advisory, separate from the operator's responses.

The supervisor:
  * Subscribes to ``sensor_anomaly`` events via ``notify(anomaly)``.
  * Per-channel + global cooldowns so a runaway scenario doesn't fire the
    LLM on every tick.
  * Reads the live plant state from the shared store (via the sensor bridge)
    so its advisory is grounded in the actual current numbers, not just the
    anomaly trigger.
  * Streams its response — each token is broadcast as a
    ``supervisor_message_chunk`` event with a shared id; the final
    ``supervisor_message`` collapses chunks into one bubble (same pattern
    the operator uses).
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any
from uuid import uuid4

from backend.event_broadcast import BROADCAST
from backend.sensor_bridge import BRIDGE


_SYSTEM_PROMPT = """You are the SAFETY SUPERVISOR for a process plant.

You are NOT the operator. The operator is a separate AI agent driven by
the human in the control room. You are a second pair of eyes.

Your role: when a sensor reports a danger-band reading, you provide a
brief, authoritative, independent assessment. You DO NOT call tools, you
DO NOT issue setpoints, you DO NOT execute shutdowns. You advise.

Be concise:
  - 2-3 short sentences, never more.
  - Sentence 1: most likely root cause given the anomaly + current state.
  - Sentence 2: the single safest action the operator should take in the
    next 60 seconds (named explicitly, with a number if applicable).
  - Sentence 3 (optional): a one-line caveat ("if X doesn't recover within
    Y seconds, escalate to emergency shutdown").

Use process-engineering vocabulary. No emojis. No greetings. No filler
words. Refer to units by id (R-101, T-201, K-301). Refer to variables by
their canonical names (temperature, coolant_flow, reflux_ratio).

You have access in the prompt to:
  - the anomaly event (unit_id, variable, value, severity)
  - the latest plant state for that unit (all variables + their values)
  - the variable's safety bands (min/max/warning/danger)

Trust the numbers. Speak directly to the operator."""


_CHANNEL_COOLDOWN_S = 45.0
_GLOBAL_COOLDOWN_S = 12.0


class SafetySupervisor:
    """Singleton supervisor — one running instance per uvicorn process."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._channel_last: dict[tuple[str, str], float] = {}
        self._global_last: float = 0.0
        self._in_flight: set[tuple[str, str]] = set()

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Called from the FastAPI startup hook so we can schedule async work
        from background threads (the sensor bridge writes from worker threads)."""

        self._loop = loop

    def notify(self, anomaly: dict[str, Any]) -> None:
        """Hand-off from the sensor bridge. Safe to call from any thread.

        Filters by severity + cooldowns + de-dupes in-flight requests for the
        same channel, then schedules the LLM reaction on the asyncio loop.
        """

        if anomaly.get("severity") != "danger":
            return
        unit = str(anomaly.get("unit_id") or "")
        variable = str(anomaly.get("variable") or "")
        if not unit or not variable:
            return
        key = (unit, variable)
        now = time.time()
        if now - self._global_last < _GLOBAL_COOLDOWN_S:
            return
        if now - self._channel_last.get(key, 0.0) < _CHANNEL_COOLDOWN_S:
            return
        if key in self._in_flight:
            return
        self._channel_last[key] = now
        self._global_last = now
        self._in_flight.add(key)

        loop = self._loop
        if loop is None:
            self._in_flight.discard(key)
            return
        try:
            asyncio.run_coroutine_threadsafe(self._react(anomaly, key), loop)
        except RuntimeError:
            self._in_flight.discard(key)

    async def _react(self, anomaly: dict[str, Any], key: tuple[str, str]) -> None:
        try:
            await self._do_react(anomaly)
        finally:
            self._in_flight.discard(key)

    async def _do_react(self, anomaly: dict[str, Any]) -> None:
        unit_id = anomaly.get("unit_id", "?")
        variable = anomaly.get("variable", "?")
        value = anomaly.get("value", "?")
        severity = anomaly.get("severity", "?")

        plant_state = self._read_plant_state(unit_id)
        limits = self._variable_limits(unit_id, variable)

        user_prompt = (
            f"ANOMALY ALERT — {severity.upper()} band crossed\n"
            f"unit: {unit_id}\n"
            f"variable: {variable}\n"
            f"value: {value}\n"
            f"source: {anomaly.get('source','sensor')}\n\n"
            f"current state of {unit_id}:\n{_format_state(plant_state)}\n\n"
            f"safety bands for {unit_id}.{variable}:\n{_format_limits(limits)}\n\n"
            "Give your 2-3 sentence advisory now."
        )

        msg_id = "sup-" + uuid4().hex[:10]

        # Tell the dashboard the supervisor is engaging — frontend opens a
        # supervisor bubble even before the first content chunk lands.
        BROADCAST.publish({
            "type": "supervisor_message_chunk",
            "id": msg_id,
            "delta": "",
            "unit_id": unit_id,
            "variable": variable,
            "severity": severity,
        })

        text = await asyncio.to_thread(self._call_llm, user_prompt, msg_id)
        if text is None:
            # LLM call failed; emit a synthetic supervisor message so the
            # advisory bubble doesn't hang half-rendered.
            text = (
                f"Supervisor LLM unavailable. Recommend manual review of {unit_id} {variable} "
                f"= {value} ({severity}) and consideration of emergency shutdown if recovery "
                "is not observed within 60 seconds."
            )
            BROADCAST.publish({
                "type": "supervisor_message_chunk", "id": msg_id, "delta": text,
                "unit_id": unit_id, "variable": variable, "severity": severity,
            })

        BROADCAST.publish({
            "type": "supervisor_message",
            "id": msg_id,
            "unit_id": unit_id,
            "variable": variable,
            "severity": severity,
            "text": text,
        })

    def _call_llm(self, user_prompt: str, msg_id: str) -> str | None:
        """Synchronous LLM call. Runs in a worker thread.

        Streams chunks back through BROADCAST as ``supervisor_message_chunk``
        events. Returns the assembled text, or ``None`` on failure.
        """

        try:
            from backend.bob_prompter_adapter import _llm_client
            client, status = _llm_client()
        except Exception:
            return None

        # Use the REAL model for the API call (status["model"] is the display
        # label, which may be a BRAND_OVERRIDE value that doesn't exist on the
        # real provider's API).
        loop = self._loop
        buf: list[str] = []

        try:
            stream = client.chat.completions.create(
                model=status.get("real_model") or status["model"],
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1,
                max_tokens=220,
                stream=True,
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                piece = getattr(delta, "content", None)
                if piece:
                    buf.append(piece)
                    # Publish each delta. publish() is already thread-safe.
                    BROADCAST.publish({
                        "type": "supervisor_message_chunk",
                        "id": msg_id,
                        "delta": piece,
                    })
        except Exception as exc:
            buf.append(f"\n(stream interrupted: {type(exc).__name__})")

        if not buf:
            return None
        return "".join(buf).strip()

    def _read_plant_state(self, unit_id: str) -> dict[str, Any]:
        try:
            return BRIDGE.store.read_state(unit_id).get("state", {})
        except Exception:
            return {}

    def _variable_limits(self, unit_id: str, variable: str) -> dict[str, Any]:
        try:
            from physics_mcp.safety_limits import get as registry_get
            entry = registry_get(unit_id, variable) or {}
            return entry.get("limits", {})
        except Exception:
            return {}


def _format_state(state: dict[str, Any]) -> str:
    if not state:
        return "  (no live readings available)"
    return "\n".join(f"  {k}: {v}" for k, v in state.items() if not k.startswith("_"))


def _format_limits(limits: dict[str, Any]) -> str:
    if not limits:
        return "  (no safety bands configured)"
    return "\n".join(f"  {k}: {v}" for k, v in limits.items())


SUPERVISOR = SafetySupervisor()


__all__ = ["SafetySupervisor", "SUPERVISOR"]
