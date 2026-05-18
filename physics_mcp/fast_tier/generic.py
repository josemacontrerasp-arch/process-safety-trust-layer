"""Generic first-order glide simulator for non-CSTR demo variables.

The tuned methanol-synthesis CSTR in ``cstr.py`` only applies to R-101 and its
four manipulated variables. For everything else (column reflux ratio, reboiler
duty, compressor speed, …) we run a deliberately simple first-order model
calibrated only by the variable's safety limits.

The verdict logic mirrors the CSTR side:

* ``unsafe``  — trajectory peak/valley crosses the variable's ``dangerMax`` /
  ``dangerMin`` band.
* ``marginal`` — trajectory crosses ``warningMax`` / ``warningMin`` (or the
  loose ``min`` / ``max`` band).
* ``safe`` — otherwise.

The Process-Safety policy gate in ``backend/policy.py`` only inspects
``safety_verdict`` + ``unit_id`` + ``variable`` + ``target_value``, so any
setpoint-capable variable in the registry can now ride the same gate as the
CSTR temperature setpoint.
"""

from __future__ import annotations

import math
from typing import Any

from physics_mcp.safety_limits import get


def simulate_generic_setpoint(
    *,
    unit_id: str,
    variable: str,
    target_value: float,
    current_value: float | None = None,
    horizon_seconds: float = 600.0,
    steps: int = 60,
) -> dict[str, Any]:
    entry = get(unit_id, variable)
    if entry is None:
        raise ValueError(f"No safety registry entry for {unit_id}/{variable}")

    initial = float(current_value if current_value is not None else entry.get("initial", 0.0))
    target = float(target_value)
    limits = entry.get("limits", {})
    tau = _guess_tau(variable)
    overshoot = _guess_overshoot(variable)
    swing = target - initial

    dt = horizon_seconds / max(steps, 1)
    value = initial
    peak = initial
    valley = initial
    crossed: float | None = None
    times: list[float] = [0.0]
    values: list[float] = [round(initial, 4)]

    for step in range(1, steps + 1):
        t = step * dt
        # First-order response toward target with an exponentially decaying
        # overshoot component. tau is the dominant time constant in seconds.
        settling = target + overshoot * swing * math.exp(-t / max(tau, 1.0))
        value = value + (settling - value) * (1.0 - math.exp(-dt / max(tau, 1.0)))
        times.append(round(t, 3))
        values.append(round(value, 4))
        peak = max(peak, value)
        valley = min(valley, value)
        if crossed is None and _exceeds(limits, value):
            crossed = round(t, 3)

    verdict = _verdict(limits, peak, valley)
    violation = "limit_exceedance" if verdict == "unsafe" else None

    return {
        "unit_id": unit_id,
        "variable": variable,
        "target_value": target,
        "safety_verdict": verdict,
        "predicted_trajectory": {"t": times, "values": values, "variable": variable},
        "max_value": round(peak, 4),
        "min_value": round(valley, 4),
        "time_to_violation": crossed,
        "violation_type": violation,
        "tier": "fast_generic",
        "model": "first_order_glide_v0",
        "safety_envelope": _envelope_for(unit_id, variable),
        "final_state": {variable: round(values[-1], 4)},
    }


def _exceeds(limits: dict[str, Any], value: float) -> bool:
    if limits.get("dangerMax") is not None and value >= limits["dangerMax"]:
        return True
    if limits.get("dangerMin") is not None and value <= limits["dangerMin"]:
        return True
    return False


def _verdict(limits: dict[str, Any], peak: float, valley: float) -> str:
    if limits.get("dangerMax") is not None and peak >= limits["dangerMax"]:
        return "unsafe"
    if limits.get("dangerMin") is not None and valley <= limits["dangerMin"]:
        return "unsafe"
    if limits.get("warningMax") is not None and peak >= limits["warningMax"]:
        return "marginal"
    if limits.get("warningMin") is not None and valley <= limits["warningMin"]:
        return "marginal"
    if limits.get("max") is not None and peak > limits["max"]:
        return "marginal"
    if limits.get("min") is not None and valley < limits["min"]:
        return "marginal"
    return "safe"


def _guess_tau(variable: str) -> float:
    if "temperature" in variable:
        return 80.0
    if "pressure" in variable:
        return 30.0
    if "flow" in variable:
        return 20.0
    if "speed" in variable:
        return 25.0
    if "duty" in variable:
        return 40.0
    if "level" in variable:
        return 60.0
    if variable == "reflux_ratio":
        return 40.0
    return 30.0


def _guess_overshoot(variable: str) -> float:
    if variable == "discharge_pressure":
        return 0.06
    if variable == "compressor_speed":
        return 0.04
    if "temperature" in variable:
        return 0.03
    if variable == "reboiler_duty":
        return 0.05
    return 0.0


def _envelope_for(unit_id: str, variable: str) -> dict[str, Any]:
    entry = get(unit_id, variable) or {}
    return {
        "unit_id": unit_id,
        "variable": variable,
        "units": entry.get("units", ""),
        "limits": entry.get("limits", {}),
        "regulatory_mapping": "OSHA PSM 1910.119(l)(1) - Management of Change procedures",
    }


__all__ = ["simulate_generic_setpoint"]
