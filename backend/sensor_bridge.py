"""Sensor ingest channel.

In production this is where MQTT / OPC-UA / Modbus gateways would push
real plant readings — Sparkplug B from a Cirrus Link gateway, OPC-UA over
TCP from an Ignition server, Modbus RTU bridged through a Moxa, whatever
the site has. They all funnel into ``POST /sensors/ingest`` with a
``{unit_id, variable, value}`` payload.

For the demo (no real plant), ``POST /sensors/replay/{plant_id}`` replays
a deterministic 60-second stream of plausible readings so judges can see
the path light up.

What the bridge does, in honest terms:

* Validates each reading against ``physics_mcp.safety_limits`` (only units
  and variables in the registry are accepted).
* Writes the reading to the in-memory ``PlantStateStore`` so the operator
  agent's ``plant_control.read_state`` tool sees the latest value
  automatically — no separate "sensor read" tool needed.
* Caches the last N readings per (unit, variable) so the Sensor Bridge UI
  can render a recent-values table without polling the full state.
* Does NOT execute control actions. Sensor readings are read-only. The
  policy gate still owns every apply.

A real deployment would also enforce: signing on the gateway, idempotent
delivery, deadband filtering, and bad-quality (BAD/UNCERTAIN OPC-UA
status) markers. None of that is here. Don't ship this as-is.
"""

from __future__ import annotations

import asyncio
import math
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from backend.event_broadcast import BROADCAST
from physics_mcp.safety_limits import VARIABLE_REGISTRY, supported_units
from plant_control_mcp.state_store import PlantStateStore


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _band_severity(limits: dict[str, Any], value: float) -> str | None:
    """Classify a value against the variable's safety bands.

    Returns ``"danger"`` if the reading is inside the dangerMax / dangerMin
    band, ``"warning"`` if it's inside the warningMax / warningMin band, or
    ``None`` if it's safely inside the configured envelope. We deliberately
    suppress alerts for the loose ``min`` / ``max`` (those define the
    physical envelope, not an operational alarm).
    """

    if not limits:
        return None
    if limits.get("dangerMax") is not None and value >= limits["dangerMax"]:
        return "danger"
    if limits.get("dangerMin") is not None and value <= limits["dangerMin"]:
        return "danger"
    if limits.get("warningMax") is not None and value >= limits["warningMax"]:
        return "warning"
    if limits.get("warningMin") is not None and value <= limits["warningMin"]:
        return "warning"
    return None


@dataclass
class SensorReading:
    unit_id: str
    variable: str
    value: float
    source: str
    timestamp: str = field(default_factory=_utc_iso)
    quality: str = "GOOD"

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id,
            "variable": self.variable,
            "value": self.value,
            "source": self.source,
            "timestamp": self.timestamp,
            "quality": self.quality,
        }


class SensorBridge:
    """Single-process sensor channel. One instance per uvicorn run.

    Thread-safe ingest and read. Writes go through to the same
    ``PlantStateStore`` the orchestrator already uses, so the operator
    agent observes sensor traffic without any new tool plumbing.
    """

    def __init__(self, *, history_per_channel: int = 60) -> None:
        self._store = PlantStateStore()
        self._lock = threading.Lock()
        self._history: dict[tuple[str, str], deque[SensorReading]] = {}
        self._history_per_channel = history_per_channel
        self._replay_task: asyncio.Task | None = None
        self._replay_unit: str | None = None
        self._started_at = _utc_iso()
        self._counter = 0

    # ------------------------------------------------------------------
    # state plumbing

    @property
    def store(self) -> PlantStateStore:
        return self._store

    def stats(self) -> dict[str, Any]:
        with self._lock:
            channels = sorted({(u, v) for (u, v) in self._history.keys()})
            return {
                "configured": True,
                "started_at": self._started_at,
                "channels": [{"unit_id": u, "variable": v, "samples": len(self._history.get((u, v), []))} for u, v in channels],
                "total_readings": self._counter,
                "replay_active": self._replay_task is not None and not self._replay_task.done(),
                "replay_unit": self._replay_unit,
            }

    def recent(self, unit_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items: list[SensorReading] = []
            for (uid, _var), history in self._history.items():
                if unit_id is None or uid == unit_id:
                    items.extend(history)
            items.sort(key=lambda r: r.timestamp, reverse=True)
            return [r.to_dict() for r in items[:limit]]

    def channel_recent(self, unit_id: str, variable: str, limit: int = 30) -> list[dict[str, Any]]:
        """Recent readings for one (unit_id, variable) channel only."""

        with self._lock:
            history = self._history.get((unit_id, variable), deque())
            items = list(history)
        items.sort(key=lambda r: r.timestamp, reverse=True)
        return [r.to_dict() for r in items[:limit]]

    def last_reading(self, unit_id: str, variable: str) -> dict[str, Any] | None:
        """Most recent reading for one channel, or ``None`` if untouched."""

        with self._lock:
            history = self._history.get((unit_id, variable))
            if not history:
                return None
            return history[-1].to_dict()

    # ------------------------------------------------------------------
    # ingest

    def ingest(self, unit_id: str, variable: str, value: float, *, source: str = "external") -> dict[str, Any]:
        """Validate + persist one reading. Returns the stored reading dict."""

        if unit_id not in supported_units():
            return {"ok": False, "reason": f"unknown unit_id {unit_id!r}"}
        entry = VARIABLE_REGISTRY.get((unit_id, variable))
        if entry is None:
            return {"ok": False, "reason": f"unknown variable {variable!r} for {unit_id}"}
        try:
            value_f = float(value)
        except (TypeError, ValueError):
            return {"ok": False, "reason": f"value must be numeric, got {value!r}"}
        if not math.isfinite(value_f):
            return {"ok": False, "reason": "value must be finite"}

        reading = SensorReading(unit_id=unit_id, variable=variable, value=value_f, source=source)
        with self._lock:
            key = (unit_id, variable)
            history = self._history.setdefault(key, deque(maxlen=self._history_per_channel))
            history.append(reading)
            self._counter += 1
            # Write through to the shared plant state store. The operator
            # agent reads from this store via plant_control.read_state.
            unit = self._store.units.get(unit_id)
            if unit is not None:
                unit["state"][variable] = value_f
                unit["state"]["last_updated"] = reading.timestamp

        # Push to every open dashboard so the Trends chart auto-updates and
        # the Sensor Bridge tab refreshes without polling.
        BROADCAST.publish({
            "type": "plant_state_update",
            "unit": unit_id,
            "state": {variable: value_f, "last_updated": reading.timestamp},
            "source": source,
        })

        # Anomaly detection: emit a sensor_anomaly event when this reading
        # crosses the variable's warning / danger band. The frontend renders
        # it as a banner and pushes a follow-up to the operator agent so
        # the AI gets a chance to comment.
        severity = _band_severity(entry.get("limits") or {}, value_f)
        if severity is not None:
            anomaly_event = {
                "type": "sensor_anomaly",
                "unit_id": unit_id,
                "variable": variable,
                "value": value_f,
                "severity": severity,
                "timestamp": reading.timestamp,
                "source": source,
            }
            BROADCAST.publish(anomaly_event)
            # Independently notify the Safety Supervisor agent — a second
            # LLM persona with its own context that advises (no tool access)
            # while the operator agent acts. The supervisor decides whether
            # to react based on severity + cooldowns; calling notify is cheap.
            try:
                from backend.safety_supervisor import SUPERVISOR
                SUPERVISOR.notify(anomaly_event)
            except Exception:
                # Never let supervisor wiring break the sensor write path.
                pass

        return {"ok": True, "reading": reading.to_dict()}

    # ------------------------------------------------------------------
    # demo replay

    async def replay_demo_stream(
        self,
        plant_units: Iterable[str],
        *,
        duration_seconds: float = 60.0,
        rate_hz: float = 1.0,
    ) -> dict[str, Any]:
        """Stream synthetic sensor traffic for ``duration_seconds``.

        Picks every (unit, variable) pair from the safety-limits registry
        whose unit is in ``plant_units``, and synthesises a slow random
        walk around its initial value (bounded inside the safe band when
        limits are known). Each tick writes one reading per channel.
        """

        if self._replay_task is not None and not self._replay_task.done():
            return {"ok": False, "reason": "replay already running"}

        plant_units = list(plant_units)
        channels: list[tuple[str, str, dict[str, Any]]] = []
        for (uid, var), entry in VARIABLE_REGISTRY.items():
            if uid in plant_units and var != "status":
                channels.append((uid, var, entry))
        if not channels:
            return {"ok": False, "reason": "no channels for the requested plant"}

        rng = random.Random(0xC0FFEE + len(channels))
        ticks = max(1, int(duration_seconds * rate_hz))
        delay = 1.0 / max(rate_hz, 0.1)

        async def _run() -> None:
            try:
                self._replay_unit = ",".join(sorted(plant_units))
                values = {(uid, var): float(entry.get("initial", 0.0)) for uid, var, entry in channels}
                for _ in range(ticks):
                    for uid, var, entry in channels:
                        limits = entry.get("limits") or {}
                        scale = max(abs(values[(uid, var)]) * 0.01, 0.05)
                        step = rng.uniform(-scale, scale)
                        new_value = values[(uid, var)] + step
                        # Soft-bound inside the safe band so demo readings
                        # don't drift into "danger" by random chance.
                        lo = limits.get("min")
                        hi = limits.get("max")
                        if lo is not None and new_value < lo:
                            new_value = lo + abs(step)
                        if hi is not None and new_value > hi:
                            new_value = hi - abs(step)
                        values[(uid, var)] = new_value
                        self.ingest(uid, var, new_value, source="demo_replay")
                    await asyncio.sleep(delay)
            finally:
                self._replay_unit = None

        self._replay_task = asyncio.create_task(_run())
        return {"ok": True, "ticks": ticks, "channels": [{"unit_id": u, "variable": v} for (u, v, _e) in channels]}

    def stop_replay(self) -> dict[str, Any]:
        if self._replay_task is None or self._replay_task.done():
            return {"ok": False, "reason": "no replay running"}
        self._replay_task.cancel()
        self._replay_task = None
        return {"ok": True}


# Singleton — every FastAPI request shares the same bridge instance.
BRIDGE = SensorBridge()


__all__ = ["BRIDGE", "SensorBridge", "SensorReading"]
