"""In-memory authoritative plant state for the hackathon demo."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


_UNIT_METADATA: dict[str, dict[str, str]] = {
    "F-101": {"flowsheet_id": "methanol_synthesis", "name": "Feed Blend", "type": "feed_system"},
    "R-101": {"flowsheet_id": "methanol_synthesis", "name": "Methanol Synthesis CSTR", "type": "cstr"},
    "E-101": {"flowsheet_id": "methanol_synthesis", "name": "Jacket Cooler", "type": "heat_exchanger"},
    "V-102": {"flowsheet_id": "methanol_synthesis", "name": "Separator", "type": "separator"},
    "T-201": {"flowsheet_id": "distill_methanol_water", "name": "Distillation Column", "type": "column"},
    "E-201": {"flowsheet_id": "distill_methanol_water", "name": "Reboiler", "type": "heat_exchanger"},
    "E-202": {"flowsheet_id": "distill_methanol_water", "name": "Condenser", "type": "heat_exchanger"},
    "V-201": {"flowsheet_id": "distill_methanol_water", "name": "Reflux Drum", "type": "separator"},
    "P-201": {"flowsheet_id": "distill_methanol_water", "name": "Reflux Pump", "type": "pump"},
    "K-301": {"flowsheet_id": "compressor_discharge", "name": "Feed Compressor", "type": "compressor"},
    "E-301": {"flowsheet_id": "compressor_discharge", "name": "Intercooler", "type": "heat_exchanger"},
    "K-302": {"flowsheet_id": "compressor_discharge", "name": "Booster Compressor", "type": "compressor"},
    "V-301": {"flowsheet_id": "compressor_discharge", "name": "Knockout Drum", "type": "separator"},
    "PSV-301": {"flowsheet_id": "compressor_discharge", "name": "Relief System", "type": "safety_device"},
}


def initial_units() -> dict[str, dict[str, Any]]:
    """Seed the state store with every unit in the safety-limits registry.

    Each unit is bootstrapped from ``physics_mcp.safety_limits.initial_state``
    so the registry numbers are authoritative. Units that have at least one
    setpoint-capable variable are eligible for ``apply_setpoint``; everything
    else is reachable through ``read_state`` only.
    """

    from physics_mcp.safety_limits import initial_state, supported_units

    units: dict[str, dict[str, Any]] = {}
    for unit_id in supported_units():
        meta = _UNIT_METADATA.get(unit_id, {"flowsheet_id": "unknown", "name": unit_id, "type": "unit"})
        units[unit_id] = {
            "unit_id": unit_id,
            "flowsheet_id": meta["flowsheet_id"],
            "name": meta["name"],
            "type": meta["type"],
            "state": initial_state(unit_id),
        }
    return units


@dataclass
class PlantStateStore:
    session_id: str = "demo-1"
    units: dict[str, dict[str, Any]] = field(default_factory=initial_units)
    history: list[dict[str, Any]] = field(default_factory=list)

    def list_units(self) -> list[dict[str, Any]]:
        return [
            {
                "unit_id": unit["unit_id"],
                "name": unit["name"],
                "type": unit["type"],
                "flowsheet_id": unit["flowsheet_id"],
                "state": deepcopy(unit["state"]),
            }
            for unit in self.units.values()
        ]

    def read_state(self, unit_id: str) -> dict[str, Any]:
        unit = self._unit(unit_id)
        return {
            "unit_id": unit_id,
            "session_id": self.session_id,
            "state": deepcopy(unit["state"]),
            "read_at": utc_now(),
        }

    def apply_setpoint(self, unit_id: str, variable: str, target_value: float) -> dict[str, Any]:
        unit = self._unit(unit_id)
        state = unit["state"]
        normalized = variable.strip().lower()
        if state.get("shutdown"):
            raise RuntimeError(f"{unit_id} is shut down; setpoint changes are disabled")
        if normalized not in state:
            raise ValueError(f"Unsupported setpoint variable for {unit_id}: {variable}")

        previous_value = state[normalized]
        state[normalized] = float(target_value)
        state["last_updated"] = utc_now()
        event = {
            "event_id": str(uuid4()),
            "timestamp": state["last_updated"],
            "session_id": self.session_id,
            "event": "setpoint_applied",
            "unit_id": unit_id,
            "variable": normalized,
            "previous_value": previous_value,
            "target_value": float(target_value),
            "state": deepcopy(state),
        }
        self.history.append(event)
        return event

    def restart_unit(self, unit_id: str, reason: str) -> dict[str, Any]:
        """Bring a shut-down unit back online at safe baseline.

        Clears the ``shutdown`` flag and re-seeds the unit's state from the
        canonical baseline in ``physics_mcp.safety_limits``. This mirrors how
        a real DCS resumes a unit after an SIS trip: the operator confirms
        the upset is cleared, the system reloads its saved setpoints, the
        unit comes back at known-good values rather than wherever the trip
        clamped it.

        Like ``emergency_shutdown``, this is safety-positive and the policy
        gate always allows it; a real deployment would still require
        human authorisation upstream of the API.
        """

        from physics_mcp.safety_limits import initial_state, supported_units

        unit = self._unit(unit_id)
        state = unit["state"]
        baseline = initial_state(unit_id) if unit_id in supported_units() else {"status": "running", "shutdown": False}
        # Preserve last_updated bookkeeping but otherwise reload baseline.
        state.clear()
        state.update(baseline)
        state["status"] = "running"
        state["shutdown"] = False
        state["last_updated"] = utc_now()
        event = {
            "event_id": str(uuid4()),
            "timestamp": state["last_updated"],
            "session_id": self.session_id,
            "event": "restart_unit",
            "unit_id": unit_id,
            "reason": reason,
            "state": deepcopy(state),
        }
        self.history.append(event)
        return event

    def emergency_shutdown(self, unit_id: str, reason: str) -> dict[str, Any]:
        unit = self._unit(unit_id)
        state = unit["state"]
        state["status"] = "shutdown"
        state["shutdown"] = True
        # Drive any variable we know how to soft-trip toward a safer side of
        # its limit band. We only touch keys that already exist on the unit so
        # this works for the column / compressor / cooler units too.
        if "temperature" in state:
            state["temperature"] = min(float(state["temperature"]), 330.0)
        if "pressure" in state:
            state["pressure"] = min(float(state["pressure"]), 5.0)
        if "discharge_pressure" in state:
            state["discharge_pressure"] = min(float(state["discharge_pressure"]), 10.0)
        if "compressor_speed" in state:
            state["compressor_speed"] = min(float(state["compressor_speed"]), 1500.0)
        if "reboiler_duty" in state:
            state["reboiler_duty"] = min(float(state["reboiler_duty"]), 10.0)
        if "coolant_flow" in state:
            state["coolant_flow"] = max(float(state["coolant_flow"]), 20.0)
        state["last_updated"] = utc_now()
        event = {
            "event_id": str(uuid4()),
            "timestamp": state["last_updated"],
            "session_id": self.session_id,
            "event": "emergency_shutdown",
            "unit_id": unit_id,
            "reason": reason,
            "state": deepcopy(state),
        }
        self.history.append(event)
        return event

    def _unit(self, unit_id: str) -> dict[str, Any]:
        if unit_id not in self.units:
            raise ValueError(f"Unknown unit_id: {unit_id}")
        return self.units[unit_id]

