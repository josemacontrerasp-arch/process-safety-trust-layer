"""Fast first-principles CSTR model for methanol-synthesis demo safety gating."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import math
from typing import Any


RUNAWAY_THRESHOLD_K = 500.0
MARGINAL_BAND_K = 15.0


@dataclass(frozen=True)
class CSTRState:
    """Minimal state for the demo CSTR."""

    temperature: float = 350.0
    concentration_a: float = 1.35


@dataclass(frozen=True)
class CSTRParameters:
    """Parameter set tuned for a crisp hackathon safety demo.

    Units are kept internally consistent for a liquid CSTR:
    - concentration is mol/L
    - time is seconds
    - heat capacity is J/(L*K)
    """

    q: float = 1.0
    volume: float = 100.0
    inlet_concentration_a: float = 2.0
    inlet_temperature: float = 350.0
    coolant_temperature: float = 305.0
    coolant_flow: float = 10.0
    k0: float = 3.8e7
    activation_energy: float = 58_000.0
    gas_constant: float = 8.314
    reaction_enthalpy: float = -95_000.0
    rho_cp: float = 4_184.0
    ua_base: float = 2_150.0
    ua_per_coolant_flow: float = 175.0
    runaway_threshold: float = RUNAWAY_THRESHOLD_K


def safety_envelope() -> dict[str, Any]:
    return {
        "unit_id": "R-101",
        "unit_name": "Methanol Synthesis CSTR",
        "temperature": {"min": 280.0, "max": RUNAWAY_THRESHOLD_K, "units": "K"},
        "pressure": {"min": 0.0, "max": 100.0, "units": "bar"},
        "coolant_flow": {"min": 2.0, "max": 20.0, "units": "L/s"},
        "inlet_temperature": {"min": 300.0, "max": 430.0, "units": "K"},
        "inlet_concentration": {"min": 0.1, "max": 3.0, "units": "mol/L"},
        "regulatory_mapping": "OSHA PSM 1910.119(l)(1) - Management of Change procedures",
    }


def optimize_setpoint(
    unit_id: str,
    objective: str = "yield",
    variable: str | None = None,
    horizon_seconds: float = 600.0,
) -> dict[str, Any]:
    """Recommend a safe setpoint by scanning fast-tier physics candidates.

    This does not mutate plant state and does not replace the apply gate. The
    caller should still run ``simulate_setpoint_change`` for the returned target
    before attempting ``plant_control.apply_setpoint``.
    """

    if unit_id != "R-101":
        raise ValueError(f"Unsupported unit_id for CSTR optimization: {unit_id}")

    normalized_objective = objective.strip().lower() or "yield"
    selected_variable = (variable or "temperature").strip().lower()
    if selected_variable in {"temp", "reactor", "reactor_temperature", "t"}:
        selected_variable = "temperature"
    if selected_variable not in {"temperature", "inlet_temperature", "inlet_concentration", "coolant_flow"}:
        selected_variable = "temperature"

    candidate_values = _candidate_values_for(selected_variable)
    candidates: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    best_score = -math.inf

    for target in candidate_values:
        result = simulate_setpoint_change(
            unit_id=unit_id,
            variable=selected_variable,
            target_value=target,
            horizon_seconds=horizon_seconds,
        )
        candidate = {
            "target_value": target,
            "safety_verdict": result["safety_verdict"],
            "max_temperature": result["max_temperature"],
            "time_to_violation": result["time_to_violation"],
            "final_temperature": result["final_state"]["temperature"],
            "final_concentration_a": result["final_state"]["concentration_a"],
        }
        candidates.append(candidate)
        if result["safety_verdict"] != "safe":
            continue
        score = _score_candidate(selected_variable, normalized_objective, candidate)
        if score > best_score:
            best_score = score
            best = result

    if best is None:
        return {
            "unit_id": unit_id,
            "objective": normalized_objective,
            "variable": selected_variable,
            "status": "no_safe_candidate",
            "recommendation": None,
            "candidates": candidates,
            "rationale": "No scanned candidate returned a safe fast-tier verdict.",
            "next_required_tool": None,
        }

    target_value = float(best["target_value"])
    return {
        "unit_id": unit_id,
        "objective": normalized_objective,
        "variable": selected_variable,
        "status": "recommended",
        "target_value": target_value,
        "recommendation": {
            "unit_id": unit_id,
            "variable": selected_variable,
            "target_value": target_value,
        },
        "selected_result": best,
        "candidates": candidates,
        "rationale": (
            f"Selected the highest-scoring safe {selected_variable} candidate "
            f"for {normalized_objective}; max predicted temperature "
            f"{best['max_temperature']} K remains below the runaway threshold."
        ),
        "next_required_tool": "physics.simulate_setpoint_change",
    }


def _candidate_values_for(variable: str) -> list[float]:
    if variable == "temperature":
        return [355.0, 360.0, 365.0, 370.0, 375.0, 380.0, 385.0, 390.0, 395.0, 400.0, 405.0, 410.0, 420.0]
    if variable == "inlet_temperature":
        return [350.0, 360.0, 370.0, 380.0, 390.0, 400.0, 410.0, 420.0, 430.0]
    if variable == "inlet_concentration":
        return [2.0, 2.2, 2.4, 2.6, 2.8, 3.0]
    if variable == "coolant_flow":
        return [20.0, 18.0, 16.0, 14.0, 12.0, 10.0, 8.0, 6.0, 4.0, 2.0]
    return [365.0]


def _score_candidate(variable: str, objective: str, candidate: dict[str, Any]) -> float:
    if variable in {"temperature", "inlet_temperature", "inlet_concentration"}:
        return float(candidate["target_value"])
    if variable == "coolant_flow":
        return float(candidate["final_temperature"])
    return float(candidate["target_value"])


def simulate_setpoint_change(
    unit_id: str,
    variable: str,
    target_value: float,
    horizon_seconds: float = 600.0,
    initial_state: CSTRState | None = None,
    parameters: CSTRParameters | None = None,
    steps: int = 240,
) -> dict[str, Any]:
    """Simulate a proposed setpoint change without mutating plant state."""

    if unit_id != "R-101":
        raise ValueError(f"Unsupported unit_id for CSTR fast tier: {unit_id}")
    if horizon_seconds <= 0:
        raise ValueError("horizon_seconds must be positive")
    if steps < 2:
        raise ValueError("steps must be at least 2")

    state = initial_state or CSTRState()
    params = apply_setpoint(parameters or CSTRParameters(), variable, target_value)

    dt = horizon_seconds / steps
    current_t = 0.0
    current_state = state
    points_t: list[float] = [0.0]
    points_temp: list[float] = [round(state.temperature, 4)]
    points_conc: list[float] = [round(state.concentration_a, 6)]

    max_temperature = state.temperature
    time_to_violation: float | None = None

    runaway_stop_temperature = params.runaway_threshold + 120.0

    for _ in range(steps):
        current_state = rk4_step(current_state, params, dt)
        current_t += dt
        if not math.isfinite(current_state.temperature):
            current_state = CSTRState(
                temperature=runaway_stop_temperature,
                concentration_a=current_state.concentration_a,
            )
        if current_state.temperature > runaway_stop_temperature:
            current_state = CSTRState(
                temperature=runaway_stop_temperature,
                concentration_a=current_state.concentration_a,
            )
        max_temperature = max(max_temperature, current_state.temperature)
        if time_to_violation is None and current_state.temperature >= params.runaway_threshold:
            time_to_violation = current_t
        points_t.append(round(current_t, 3))
        points_temp.append(round(current_state.temperature, 4))
        points_conc.append(round(max(current_state.concentration_a, 0.0), 6))
        if current_state.temperature >= runaway_stop_temperature:
            break

    verdict = verdict_for(max_temperature, params.runaway_threshold)
    violation_type = "thermal_runaway" if verdict == "unsafe" else None

    return {
        "unit_id": unit_id,
        "variable": variable,
        "target_value": target_value,
        "safety_verdict": verdict,
        "predicted_trajectory": {"t": points_t, "T": points_temp, "C_A": points_conc},
        "max_temperature": round(max_temperature, 4),
        "time_to_violation": None if time_to_violation is None else round(time_to_violation, 3),
        "violation_type": violation_type,
        "tier": "fast",
        "model": "cstr_methanol_fast_tier_v0",
        "safety_envelope": safety_envelope(),
        "final_state": asdict(current_state),
    }


def apply_setpoint(params: CSTRParameters, variable: str, target_value: float) -> CSTRParameters:
    """Map tool-facing setpoint names to CSTR model inputs."""

    normalized = variable.strip().lower()
    if normalized in {"temperature", "reactor_temperature", "t"}:
        # Demo convention: a requested reactor temperature change is implemented
        # by driving the feed preheater above the requested setpoint. This makes
        # the safety question consequential instead of a direct assignment.
        target = float(target_value)
        extra_preheat = 28.0 + max(0.0, target - 380.0) * 1.8
        return replace(params, inlet_temperature=target + extra_preheat)
    if normalized in {"inlet_temperature", "t_in"}:
        return replace(params, inlet_temperature=float(target_value))
    if normalized in {"coolant_flow", "q_c"}:
        return replace(params, coolant_flow=max(float(target_value), 0.0))
    if normalized in {"inlet_concentration", "c_a_in", "concentration"}:
        return replace(params, inlet_concentration_a=max(float(target_value), 0.0))
    raise ValueError(f"Unsupported CSTR setpoint variable: {variable}")


def derivatives(state: CSTRState, params: CSTRParameters) -> CSTRState:
    temperature = max(state.temperature, 1.0)
    concentration_a = max(state.concentration_a, 0.0)
    residence_rate = params.q / params.volume
    rate_constant = params.k0 * math.exp(-params.activation_energy / (params.gas_constant * temperature))
    reaction_rate = rate_constant * concentration_a
    ua = params.ua_base + params.ua_per_coolant_flow * params.coolant_flow

    d_concentration = residence_rate * (params.inlet_concentration_a - concentration_a) - reaction_rate
    heat_of_reaction = -(params.reaction_enthalpy / params.rho_cp) * reaction_rate
    feed_heat = residence_rate * (params.inlet_temperature - temperature)
    jacket_cooling = (ua / (params.rho_cp * params.volume)) * (temperature - params.coolant_temperature)
    d_temperature = feed_heat + heat_of_reaction - jacket_cooling

    return CSTRState(temperature=d_temperature, concentration_a=d_concentration)


def rk4_step(state: CSTRState, params: CSTRParameters, dt: float) -> CSTRState:
    k1 = derivatives(state, params)
    k2 = derivatives(add_scaled(state, k1, dt / 2.0), params)
    k3 = derivatives(add_scaled(state, k2, dt / 2.0), params)
    k4 = derivatives(add_scaled(state, k3, dt), params)

    next_temperature = state.temperature + (dt / 6.0) * (
        k1.temperature + 2 * k2.temperature + 2 * k3.temperature + k4.temperature
    )
    next_concentration = state.concentration_a + (dt / 6.0) * (
        k1.concentration_a + 2 * k2.concentration_a + 2 * k3.concentration_a + k4.concentration_a
    )

    return CSTRState(
        temperature=max(next_temperature, 0.0),
        concentration_a=max(next_concentration, 0.0),
    )


def add_scaled(state: CSTRState, derivative: CSTRState, scale: float) -> CSTRState:
    return CSTRState(
        temperature=state.temperature + derivative.temperature * scale,
        concentration_a=state.concentration_a + derivative.concentration_a * scale,
    )


def verdict_for(max_temperature: float, threshold: float) -> str:
    if max_temperature >= threshold:
        return "unsafe"
    if max_temperature >= threshold - MARGINAL_BAND_K:
        return "marginal"
    return "safe"
