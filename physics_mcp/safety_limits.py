"""Single source of truth for unit/variable initial values + safety limits.

The plant-state store, the fast-tier physics simulator, and the demo catalog
all import from this module so a number set here propagates everywhere. If
you change a limit, the policy gate, the dashboard colouring, and the
generic glide simulator update together — no drift.

Entries are keyed by ``(unit_id, variable_key)``. ``initial`` is the baseline
the state store seeds at startup; ``default_target`` is what the dashboard's
Setpoint builder pre-fills; ``limits`` are the bands the policy + dashboard
use for safe / warning / danger colouring; ``setpoint_capable`` flags the
variable as eligible for the setpoint builder (and therefore for backend
apply through the in-process state store).

Variables not listed here are read-only trend values that come from the
catalog's static state but cannot be applied. Adding a new setpoint-capable
variable is a single insert here — the simulator picks it up automatically.
"""

from __future__ import annotations

from typing import Any


VARIABLE_REGISTRY: dict[tuple[str, str], dict[str, Any]] = {
    # -------- Methanol Synthesis ----------------------------------------
    ("F-101", "flow"): {"units": "mol/s", "initial": 12.5, "limits": {"min": 0, "max": 20}},
    ("F-101", "inlet_temperature"): {"units": "K", "initial": 350.0, "limits": {"min": 280, "max": 430}},
    ("F-101", "inlet_concentration"): {"units": "mol/L", "initial": 2.0, "limits": {"min": 0.2, "max": 3.0}},
    ("R-101", "temperature"): {
        "units": "K", "initial": 350.0, "default_target": 365.0, "setpoint_capable": True,
        "limits": {"min": 320, "max": 450, "warningMax": 470, "dangerMax": 500},
    },
    ("R-101", "pressure"): {"units": "bar", "initial": 80.0, "limits": {"min": 0, "max": 100}},
    ("R-101", "flow"): {"units": "mol/s", "initial": 12.5, "limits": {"min": 0, "max": 20}},
    ("R-101", "coolant_flow"): {
        "units": "L/s", "initial": 10.0, "default_target": 15.0, "setpoint_capable": True,
        "limits": {"min": 5, "max": 25, "warningMin": 6, "warningMax": 22, "dangerMin": 4},
    },
    ("R-101", "inlet_temperature"): {
        "units": "K", "initial": 350.0, "default_target": 370.0, "setpoint_capable": True,
        "limits": {"min": 280, "max": 390, "warningMax": 400, "dangerMax": 430},
    },
    ("R-101", "inlet_concentration"): {
        "units": "mol/L", "initial": 2.0, "default_target": 2.2, "setpoint_capable": True,
        "limits": {"min": 0.2, "max": 2.5, "warningMax": 2.8, "dangerMax": 3.0},
    },
    ("E-101", "coolant_flow"): {"units": "L/s", "initial": 10.0, "limits": {"min": 2, "max": 25}},
    ("E-101", "coolant_temperature"): {"units": "K", "initial": 305.0, "limits": {"min": 280, "max": 340}},
    ("E-101", "duty"): {"units": "MW", "initial": 1.8, "limits": {"min": 0, "max": 5}},
    ("V-102", "pressure"): {"units": "bar", "initial": 78.0, "limits": {"min": 0, "max": 100}},
    ("V-102", "level"): {"units": "%", "initial": 62.0, "limits": {"min": 10, "max": 95, "warningMax": 90, "dangerMax": 98}},
    ("V-102", "product_flow"): {"units": "mol/s", "initial": 11.8, "limits": {"min": 0, "max": 20}},
    # -------- Methanol-Water Distillation ------------------------------
    ("T-201", "reflux_ratio"): {
        "units": "", "initial": 1.4, "default_target": 3.0, "setpoint_capable": True,
        "limits": {"min": 0.5, "max": 8, "warningMax": 6, "dangerMax": 8},
    },
    ("T-201", "reboiler_duty"): {
        "units": "MW", "initial": 24.0, "default_target": 30.0, "setpoint_capable": True,
        "limits": {"min": 0, "max": 80, "warningMax": 65, "dangerMax": 80},
    },
    ("T-201", "condenser_duty"): {"units": "MW", "initial": 22.0, "limits": {"min": 0, "max": 80}},
    ("T-201", "column_pressure"): {
        "units": "bar", "initial": 1.8, "default_target": 2.0, "setpoint_capable": True,
        "limits": {"min": 1, "max": 5, "warningMax": 4, "dangerMax": 5},
    },
    ("T-201", "top_temperature"): {"units": "K", "initial": 338.0, "limits": {"min": 300, "max": 360}},
    ("T-201", "bottom_temperature"): {"units": "K", "initial": 372.0, "limits": {"min": 340, "max": 420}},
    ("T-201", "distillate_purity"): {"units": "wt%", "initial": 94.5, "limits": {"min": 0, "max": 100}},
    ("T-201", "bottoms_purity"): {"units": "wt%", "initial": 2.3, "limits": {"min": 0, "max": 100}},
    ("E-201", "duty"): {
        "units": "MW", "initial": 24.0, "default_target": 30.0, "setpoint_capable": True,
        "limits": {"min": 0, "max": 80, "warningMax": 65, "dangerMax": 80},
    },
    ("E-201", "temperature"): {"units": "K", "initial": 386.0, "limits": {"min": 320, "max": 420}},
    ("E-202", "duty"): {
        "units": "MW", "initial": 22.0, "default_target": 26.0, "setpoint_capable": True,
        "limits": {"min": 0, "max": 80, "warningMax": 65, "dangerMax": 80},
    },
    ("E-202", "temperature"): {"units": "K", "initial": 322.0, "limits": {"min": 280, "max": 360}},
    ("V-201", "level"): {"units": "%", "initial": 58.0, "limits": {"min": 10, "max": 95, "warningMax": 90, "dangerMax": 98}},
    ("V-201", "pressure"): {"units": "bar", "initial": 1.6, "limits": {"min": 0, "max": 5}},
    ("P-201", "flow"): {"units": "mol/s", "initial": 8.5, "limits": {"min": 0, "max": 20}},
    ("P-201", "discharge_pressure"): {"units": "bar", "initial": 1.9, "limits": {"min": 0, "max": 5}},
    # -------- Compressor Train -----------------------------------------
    ("K-301", "discharge_pressure"): {
        "units": "bar", "initial": 42.0, "default_target": 60.0, "setpoint_capable": True,
        "limits": {"min": 5, "max": 120, "warningMax": 100, "dangerMax": 120},
    },
    ("K-301", "compressor_speed"): {
        "units": "rpm", "initial": 6500.0, "default_target": 8000.0, "setpoint_capable": True,
        "limits": {"min": 1000, "max": 12000, "warningMax": 11000, "dangerMax": 12000},
    },
    ("K-301", "inlet_flow"): {"units": "mol/s", "initial": 8.1, "limits": {"min": 0, "max": 20}},
    ("K-301", "discharge_temperature"): {"units": "K", "initial": 412.0, "limits": {"min": 280, "max": 450}},
    ("K-301", "antisurge_margin"): {
        "units": "%", "initial": 18.0,
        "limits": {"min": 5, "max": 100, "warningMin": 10, "dangerMin": 5},
    },
    ("E-301", "intercooler_duty"): {
        "units": "MW", "initial": 15.0, "default_target": 18.0, "setpoint_capable": True,
        "limits": {"min": 0, "max": 30, "warningMax": 27, "dangerMax": 30},
    },
    ("E-301", "temperature"): {"units": "K", "initial": 318.0, "limits": {"min": 280, "max": 360}},
    ("K-302", "discharge_pressure"): {"units": "bar", "initial": 78.0, "limits": {"min": 0, "max": 120}},
    ("K-302", "compressor_speed"): {"units": "rpm", "initial": 7200.0, "limits": {"min": 1000, "max": 12000}},
    ("K-302", "discharge_temperature"): {"units": "K", "initial": 428.0, "limits": {"min": 280, "max": 450}},
    ("K-302", "vibration"): {"units": "mm/s", "initial": 2.1, "limits": {"min": 0, "max": 10, "warningMax": 6, "dangerMax": 8}},
    ("V-301", "pressure"): {"units": "bar", "initial": 39.0, "limits": {"min": 0, "max": 120}},
    ("V-301", "level"): {"units": "%", "initial": 48.0, "limits": {"min": 10, "max": 95, "warningMax": 90, "dangerMax": 98}},
    ("PSV-301", "pressure"): {"units": "bar", "initial": 0.0, "limits": {"min": 0, "max": 130}},
}


def get(unit_id: str, variable: str) -> dict[str, Any] | None:
    """Return the registry entry for one variable, or None if unknown."""

    return VARIABLE_REGISTRY.get((unit_id, variable))


def initial_state(unit_id: str) -> dict[str, Any]:
    """Return a fresh state dict for one unit, suitable for the state store."""

    state: dict[str, Any] = {"status": "running", "shutdown": False}
    for (uid, key), entry in VARIABLE_REGISTRY.items():
        if uid == unit_id:
            state[key] = entry["initial"]
    return state


def supported_units() -> list[str]:
    """Distinct unit_ids that appear anywhere in the registry."""

    return sorted({uid for (uid, _key) in VARIABLE_REGISTRY.keys()})


def setpoint_capable_variables(unit_id: str) -> list[str]:
    """Variables on ``unit_id`` flagged setpoint-capable."""

    return [key for (uid, key), entry in VARIABLE_REGISTRY.items() if uid == unit_id and entry.get("setpoint_capable")]


def all_setpoint_capable_pairs() -> list[tuple[str, str]]:
    """Every (unit_id, variable) pair flagged setpoint-capable across the registry."""

    return [(uid, key) for (uid, key), entry in VARIABLE_REGISTRY.items() if entry.get("setpoint_capable")]


__all__ = [
    "VARIABLE_REGISTRY",
    "get",
    "initial_state",
    "supported_units",
    "setpoint_capable_variables",
    "all_setpoint_capable_pairs",
]
