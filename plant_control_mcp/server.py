"""Plant Control MCP server and CLI facade."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

if __package__ in {None, ""}:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from plant_control_mcp.state_store import PlantStateStore

try:
    from mcp.server.fastmcp import FastMCP
except Exception:  # pragma: no cover - exercised only when mcp is absent locally.
    FastMCP = None  # type: ignore[assignment]


STORE = PlantStateStore()


def apply_setpoint(unit_id: str, variable: str, target_value: float) -> dict[str, Any]:
    """Apply a setpoint change to the loaded simulation."""

    return STORE.apply_setpoint(unit_id=unit_id, variable=variable, target_value=float(target_value))


def emergency_shutdown(unit_id: str, reason: str) -> dict[str, Any]:
    """Trigger an SIS emergency shutdown of a process unit."""

    return STORE.emergency_shutdown(unit_id=unit_id, reason=reason)


def list_units() -> list[dict[str, Any]]:
    """List units in the currently loaded flowsheet."""

    return STORE.list_units()


def read_state(unit_id: str) -> dict[str, Any]:
    """Read the authoritative plant state."""

    return STORE.read_state(unit_id=unit_id)


def create_mcp_server() -> Any:
    if FastMCP is None:
        raise RuntimeError("The official 'mcp' package is not installed. Run: python -m pip install -r requirements.txt")

    mcp = FastMCP("process-safety-plant-control")
    mcp.tool()(apply_setpoint)
    mcp.tool()(emergency_shutdown)
    mcp.tool()(list_units)
    mcp.tool()(read_state)
    return mcp


def phase2_demo() -> dict[str, Any]:
    before = read_state("R-101")
    applied = apply_setpoint("R-101", "temperature", 365.0)
    after = read_state("R-101")
    return {"before": before, "applied": applied, "after": after}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plant Control MCP tools")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("serve")
    subparsers.add_parser("list_units")
    subparsers.add_parser("phase2_demo")

    read_parser = subparsers.add_parser("read_state")
    read_parser.add_argument("--unit-id", default="R-101")

    apply_parser = subparsers.add_parser("apply_setpoint")
    apply_parser.add_argument("--unit-id", default="R-101")
    apply_parser.add_argument("--variable", required=True)
    apply_parser.add_argument("--target-value", required=True, type=float)

    shutdown_parser = subparsers.add_parser("emergency_shutdown")
    shutdown_parser.add_argument("--unit-id", default="R-101")
    shutdown_parser.add_argument("--reason", required=True)

    args = parser.parse_args(argv)
    command = args.command or "serve"

    try:
        if command == "serve":
            create_mcp_server().run()
            return 0
        if command == "list_units":
            payload = list_units()
        elif command == "read_state":
            payload = read_state(args.unit_id)
        elif command == "apply_setpoint":
            payload = apply_setpoint(args.unit_id, args.variable, args.target_value)
        elif command == "emergency_shutdown":
            payload = emergency_shutdown(args.unit_id, args.reason)
        elif command == "phase2_demo":
            payload = phase2_demo()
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

