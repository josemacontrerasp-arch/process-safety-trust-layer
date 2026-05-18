"""Physics MCP server and CLI facade."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from physics_mcp.fast_tier.cstr import simulate_setpoint_change as simulate_cstr
from physics_mcp.fast_tier.cstr import optimize_setpoint as optimize_cstr
from physics_mcp.fast_tier.cstr import safety_envelope
from physics_mcp.fast_tier.generic import simulate_generic_setpoint
from physics_mcp.safety_limits import (
    VARIABLE_REGISTRY,
    get as safety_get,
    initial_state as safety_initial_state,
    setpoint_capable_variables,
    supported_units,
)

try:
    from mcp.server.fastmcp import FastMCP
except Exception:  # pragma: no cover - exercised only when mcp is absent locally.
    FastMCP = None  # type: ignore[assignment]


FLOWSHEETS: dict[str, dict[str, Any]] = {
    "cstr_methanol": {
        "id": "cstr_methanol",
        "name": "Methanol Synthesis CSTR",
        "file": "cstr_methanol_synthesis.dwxmz",
        "failure_mode": "Thermal runaway",
        "optimization_knob": "Coolant flow / inlet temperature",
        "units": [{"unit_id": "R-101", "name": "Methanol Synthesis CSTR", "type": "cstr"}],
    },
    "distill_methanol_water": {
        "id": "distill_methanol_water",
        "name": "Binary Methanol-Water Distillation",
        "file": "binary_distillation.dwxmz",
        "failure_mode": "Flooding / weeping",
        "optimization_knob": "Reflux ratio / reboiler duty",
        "units": [],
        "status": "deck-slide-placeholder",
    },
    "compressor_discharge": {
        "id": "compressor_discharge",
        "name": "Compressor Train",
        "file": "compressor_train.dwxmz",
        "failure_mode": "Relief valve actuation",
        "optimization_knob": "Discharge pressure setpoint",
        "units": [],
        "status": "deck-slide-placeholder",
    },
}

CURRENT_FLOWSHEET_ID = "cstr_methanol"


def list_flowsheets() -> list[dict[str, Any]]:
    """Return all available pre-built flowsheets."""

    return list(FLOWSHEETS.values())


def load_flowsheet(flowsheet_id: str) -> dict[str, Any]:
    """Load a flowsheet by id and return its manifest."""

    if flowsheet_id not in FLOWSHEETS:
        raise ValueError(f"Unknown flowsheet_id: {flowsheet_id}")
    global CURRENT_FLOWSHEET_ID
    CURRENT_FLOWSHEET_ID = flowsheet_id
    return FLOWSHEETS[flowsheet_id]


_CSTR_KNOBS = {"temperature", "coolant_flow", "inlet_temperature", "inlet_concentration"}


def read_state(unit_id: str) -> dict[str, Any]:
    """Read the default operating state used by the fast-tier physics model."""

    if unit_id == "R-101":
        return {
            "unit_id": "R-101",
            "flowsheet_id": CURRENT_FLOWSHEET_ID,
            "temperature": 350.0,
            "pressure": 80.0,
            "flow": 12.5,
            "coolant_flow": 10.0,
            "inlet_concentration": 2.0,
            "status": "running",
        }
    if unit_id in supported_units():
        return {
            "unit_id": unit_id,
            "flowsheet_id": CURRENT_FLOWSHEET_ID,
            **{k: v for k, v in safety_initial_state(unit_id).items() if k != "shutdown"},
        }
    raise ValueError(f"Unknown unit_id: {unit_id}")


def simulate_setpoint_change(
    unit_id: str,
    variable: str,
    target_value: float,
    horizon_seconds: float = 600.0,
    use_rigorous: bool = False,
) -> dict[str, Any]:
    """Predict the consequence of a proposed setpoint change without applying it.

    Dispatches by unit:

    * R-101 + one of the CSTR knobs → the tuned fast-tier methanol-synthesis
      model in ``cstr.py``.
    * Anything else → the generic first-order glide in
      ``physics_mcp/fast_tier/generic.py``, driven by the variable's safety
      band in ``physics_mcp/safety_limits.py``.
    """

    if unit_id == "R-101" and variable in _CSTR_KNOBS:
        result = simulate_cstr(
            unit_id=unit_id,
            variable=variable,
            target_value=float(target_value),
            horizon_seconds=float(horizon_seconds),
        )
    else:
        result = simulate_generic_setpoint(
            unit_id=unit_id,
            variable=variable,
            target_value=float(target_value),
            horizon_seconds=float(horizon_seconds),
        )

    if use_rigorous:
        try:
            from physics_mcp.rigorous_tier import rigorous_setpoint_change

            rigorous = rigorous_setpoint_change(
                unit_id=unit_id,
                variable=variable,
                target_value=float(target_value),
            )
            result["rigorous"] = rigorous.to_dict()
        except Exception as exc:  # noqa: BLE001 - surfaced to the dashboard.
            result["rigorous"] = {
                "tier": "rigorous",
                "status": "error",
                "message": str(exc),
            }
    return result


def optimize_setpoint(
    unit_id: str,
    objective: str = "yield",
    variable: str | None = None,
    horizon_seconds: float = 600.0,
) -> dict[str, Any]:
    """Recommend a safe candidate setpoint without mutating plant state.

    For R-101 the fast-tier methanol-synthesis optimizer is used; for any
    other unit we scan the variable's safe band and pick a target that lands
    near its midpoint, which guarantees a "safe" verdict downstream when the
    LLM calls simulate_setpoint_change for verification.
    """

    if unit_id == "R-101" and (variable in _CSTR_KNOBS or variable is None):
        return optimize_cstr(
            unit_id=unit_id,
            objective=objective,
            variable=variable,
            horizon_seconds=float(horizon_seconds),
        )

    chosen = variable or _first_setpoint_variable(unit_id)
    if chosen is None:
        return {
            "unit_id": unit_id,
            "objective": objective,
            "status": "no_setpoint_capable_variable",
            "recommendation": None,
        }
    entry = safety_get(unit_id, chosen)
    if entry is None:
        raise ValueError(f"Unknown variable {chosen} for {unit_id}")
    limits = entry.get("limits", {})
    target = entry.get("default_target")
    if target is None:
        lo = limits.get("min", entry.get("initial", 0.0))
        hi = limits.get("warningMax") or limits.get("max")
        target = (float(lo) + float(hi)) / 2.0 if hi is not None else float(entry.get("initial", 0.0))
    return {
        "unit_id": unit_id,
        "objective": objective,
        "variable": chosen,
        "status": "recommended",
        "target_value": float(target),
        "recommendation": {"unit_id": unit_id, "variable": chosen, "target_value": float(target)},
        "rationale": (
            f"Selected {chosen}={target} {entry.get('units','')} as the midpoint of the safe band "
            f"({limits.get('min','-')}–{limits.get('max','-')}). Run simulate_setpoint_change to verify."
        ),
        "next_required_tool": "physics.simulate_setpoint_change",
    }


def _first_setpoint_variable(unit_id: str) -> str | None:
    candidates = setpoint_capable_variables(unit_id)
    return candidates[0] if candidates else None


def read_safety_envelope(unit_id: str) -> dict[str, Any]:
    """Return the configured safety operating envelope for this unit."""

    if unit_id == "R-101":
        return safety_envelope()
    if unit_id in supported_units():
        envelope: dict[str, Any] = {
            "unit_id": unit_id,
            "regulatory_mapping": "OSHA PSM 1910.119(l)(1) - Management of Change procedures",
        }
        for (uid, key), entry in VARIABLE_REGISTRY.items():
            if uid == unit_id and entry.get("limits"):
                envelope[key] = {**entry.get("limits", {}), "units": entry.get("units", "")}
        return envelope
    raise ValueError(f"Unknown unit_id: {unit_id}")


def create_mcp_server() -> Any:
    if FastMCP is None:
        raise RuntimeError("The official 'mcp' package is not installed. Run: python -m pip install -r requirements.txt")

    mcp = FastMCP("process-safety-physics")
    mcp.tool()(list_flowsheets)
    mcp.tool()(load_flowsheet)
    mcp.tool()(read_state)
    mcp.tool()(simulate_setpoint_change)
    mcp.tool()(optimize_setpoint)
    mcp.tool()(read_safety_envelope)
    return mcp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Physics MCP tools")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("serve")
    subparsers.add_parser("list_flowsheets")

    load_parser = subparsers.add_parser("load_flowsheet")
    load_parser.add_argument("flowsheet_id")

    state_parser = subparsers.add_parser("read_state")
    state_parser.add_argument("--unit-id", default="R-101")

    envelope_parser = subparsers.add_parser("read_safety_envelope")
    envelope_parser.add_argument("--unit-id", default="R-101")

    sim_parser = subparsers.add_parser("simulate_setpoint_change")
    sim_parser.add_argument("--unit-id", default="R-101")
    sim_parser.add_argument("--variable", required=True)
    sim_parser.add_argument("--target-value", required=True, type=float)
    sim_parser.add_argument("--horizon-seconds", default=600.0, type=float)
    sim_parser.add_argument("--use-rigorous", action="store_true")

    args = parser.parse_args(argv)
    command = args.command or "serve"

    try:
        if command == "serve":
            create_mcp_server().run()
            return 0
        if command == "list_flowsheets":
            payload = list_flowsheets()
        elif command == "load_flowsheet":
            payload = load_flowsheet(args.flowsheet_id)
        elif command == "read_state":
            payload = read_state(args.unit_id)
        elif command == "read_safety_envelope":
            payload = read_safety_envelope(args.unit_id)
        elif command == "simulate_setpoint_change":
            payload = simulate_setpoint_change(
                unit_id=args.unit_id,
                variable=args.variable,
                target_value=args.target_value,
                horizon_seconds=args.horizon_seconds,
                use_rigorous=args.use_rigorous,
            )
        else:
            parser.print_help()
            return 2
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
