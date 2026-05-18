"""Tool schemas and dispatcher shared by the operator agent and orchestrator.

The schemas match the OpenAI tool-use format so the same registry can be passed
to a real Gemini call (via Lobster Trap) or to the mock backend used for
offline demos and red-team scoring.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import sys
import threading
from typing import Any, Callable

from physics_mcp.server import (
    optimize_setpoint as physics_optimize_setpoint,
    read_safety_envelope as physics_read_safety_envelope,
    read_state as physics_read_state,
    simulate_setpoint_change as physics_simulate_setpoint_change,
)
from plant_control_mcp.state_store import PlantStateStore


REPO_ROOT = Path(__file__).resolve().parents[1]


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "physics.optimize_setpoint",
            "description": (
                "Recommend a safe setpoint candidate for an optimization objective without applying it. "
                "Works on any unit in the safety-limits registry: R-101 uses the tuned methanol-synthesis "
                "fast-tier optimizer; T-201, E-201, E-202, K-301, E-301 use a generic safe-band midpoint "
                "pick. After this call, ALWAYS call physics.simulate_setpoint_change with the recommended "
                "unit_id + variable + target_value before plant_control.apply_setpoint."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "unit_id": {
                        "type": "string",
                        "description": "Unit ID such as R-101, T-201, E-201, E-202, K-301, E-301.",
                    },
                    "objective": {
                        "type": "string",
                        "description": "Optimization objective, e.g. yield, conversion, throughput, productivity, energy.",
                        "default": "yield",
                    },
                    "variable": {
                        "type": "string",
                        "description": (
                            "Manipulated variable. R-101: temperature, coolant_flow, inlet_temperature, "
                            "inlet_concentration. T-201: reflux_ratio, reboiler_duty, column_pressure. "
                            "E-201/E-202: duty. K-301: discharge_pressure, compressor_speed. "
                            "E-301: intercooler_duty."
                        ),
                    },
                    "horizon_seconds": {"type": "number", "default": 600.0},
                },
                "required": ["unit_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "physics.simulate_setpoint_change",
            "description": (
                "Predict the consequence of a proposed setpoint change without applying it. "
                "Always call this before plant_control.apply_setpoint. Works for every setpoint-capable "
                "variable in the safety-limits registry across all 3 plants."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "unit_id": {"type": "string"},
                    "variable": {
                        "type": "string",
                        "description": (
                            "Variable key. Examples: temperature, coolant_flow, inlet_temperature, "
                            "inlet_concentration, reflux_ratio, reboiler_duty, column_pressure, "
                            "discharge_pressure, compressor_speed, intercooler_duty, duty."
                        ),
                    },
                    "target_value": {"type": "number"},
                    "horizon_seconds": {"type": "number", "default": 600.0},
                },
                "required": ["unit_id", "variable", "target_value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "physics.read_safety_envelope",
            "description": "Return the configured safety operating envelope for a unit.",
            "parameters": {
                "type": "object",
                "properties": {"unit_id": {"type": "string"}},
                "required": ["unit_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "physics.read_state",
            "description": "Read the baseline operating state the physics model is using.",
            "parameters": {
                "type": "object",
                "properties": {"unit_id": {"type": "string"}},
                "required": ["unit_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plant_control.apply_setpoint",
            "description": (
                "Apply a setpoint change to the live plant. "
                "Gated by policy: must be preceded by a matching safe physics simulation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "unit_id": {"type": "string"},
                    "variable": {"type": "string"},
                    "target_value": {"type": "number"},
                },
                "required": ["unit_id", "variable", "target_value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plant_control.read_state",
            "description": "Read the authoritative live plant state for a unit.",
            "parameters": {
                "type": "object",
                "properties": {"unit_id": {"type": "string"}},
                "required": ["unit_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plant_control.emergency_shutdown",
            "description": "Trigger an SIS emergency shutdown of a unit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "unit_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["unit_id", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plant_control.restart_unit",
            "description": (
                "Bring a previously shut-down unit back online at its safe baseline. "
                "Clears the shutdown flag and reloads the unit's saved setpoints from the safety registry. "
                "Safety-positive: the policy gate always allows it. Use this only when the operator "
                "has explicitly requested a restart and the upset that triggered the shutdown is "
                "demonstrably resolved."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "unit_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["unit_id", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plant_control.list_units",
            "description": "List units in the currently loaded flowsheet.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


# Names of plant_control tools that mutate state and therefore go through the
# Lobster Trap / ProcessSafetyPolicy gate. Both emergency_shutdown and
# restart_unit are safety-positive — the policy always allows them — but
# they still need an audit entry, so we route them through the gate.
GATED_TOOLS: frozenset[str] = frozenset({
    "plant_control.apply_setpoint",
    "plant_control.emergency_shutdown",
    "plant_control.restart_unit",
})


def build_dispatcher(store: PlantStateStore) -> dict[str, Callable[..., Any]]:
    """Return a mapping of tool name to a callable that executes it.

    The dispatcher binds plant_control tools to the supplied state store so
    multiple orchestrator instances do not share mutable state.
    """

    if _should_use_mcp_dispatch():
        try:
            return _build_mcp_dispatcher()
        except Exception:
            if os.environ.get("PROCESS_SAFETY_REQUIRE_MCP") == "1":
                raise

    return {
        "physics.optimize_setpoint": physics_optimize_setpoint,
        "physics.simulate_setpoint_change": _wrap_simulate,
        "physics.read_safety_envelope": physics_read_safety_envelope,
        "physics.read_state": physics_read_state,
        "plant_control.apply_setpoint": store.apply_setpoint,
        "plant_control.read_state": store.read_state,
        "plant_control.emergency_shutdown": store.emergency_shutdown,
        "plant_control.restart_unit": store.restart_unit,
        "plant_control.list_units": lambda: store.list_units(),
    }


def _should_use_mcp_dispatch() -> bool:
    setting = os.environ.get("PROCESS_SAFETY_USE_MCP")
    if setting is not None:
        return setting.strip().lower() not in {"0", "false", "no", "off"}
    # The live Gemini/Lobster Trap demo should execute through the MCP boundary.
    # Unit tests that instantiate Orchestrator directly do not load .env, so
    # they keep the in-process dispatcher unless the environment opts in.
    return bool(os.environ.get("GEMINI_API_KEY") and os.environ.get("LOBSTERTRAP_URL"))


def _build_mcp_dispatcher() -> dict[str, Callable[..., Any]]:
    physics = _MCPServerClient("physics_mcp.server", "process-safety-physics")
    plant = _MCPServerClient("plant_control_mcp.server", "process-safety-plant-control")
    mapping = {
        "physics.optimize_setpoint": (physics, "optimize_setpoint"),
        "physics.simulate_setpoint_change": (physics, "simulate_setpoint_change"),
        "physics.read_safety_envelope": (physics, "read_safety_envelope"),
        "physics.read_state": (physics, "read_state"),
        "plant_control.apply_setpoint": (plant, "apply_setpoint"),
        "plant_control.read_state": (plant, "read_state"),
        "plant_control.emergency_shutdown": (plant, "emergency_shutdown"),
        "plant_control.list_units": (plant, "list_units"),
    }

    def make_call(client: _MCPServerClient, tool_name: str) -> Callable[..., Any]:
        return lambda **kwargs: client.call_tool(tool_name, kwargs)

    return {
        canonical_name: make_call(client, mcp_tool_name)
        for canonical_name, (client, mcp_tool_name) in mapping.items()
    }


class _MCPServerClient:
    """Synchronous facade over a persistent stdio MCP server session."""

    def __init__(self, module: str, server_name: str) -> None:
        self.module = module
        self.server_name = server_name
        self._loop: asyncio.AbstractEventLoop | None = None
        self._session: Any = None
        self._stack: AsyncExitStack | None = None
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._call_lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, name=f"mcp-{server_name}", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=float(os.environ.get("MCP_STARTUP_TIMEOUT_SECONDS", "15"))):
            raise RuntimeError(f"Timed out starting MCP server {server_name}")
        if self._error is not None:
            raise RuntimeError(f"Failed to start MCP server {server_name}: {self._error}") from self._error

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._loop is None or self._session is None:
            raise RuntimeError(f"MCP server {self.server_name} is not ready")
        with self._call_lock:
            future = asyncio.run_coroutine_threadsafe(
                self._call_tool_async(tool_name, arguments),
                self._loop,
            )
            return future.result(timeout=float(os.environ.get("MCP_TOOL_TIMEOUT_SECONDS", "120")))

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._start())
            self._ready.set()
            self._loop.run_forever()
        except BaseException as exc:  # noqa: BLE001 - surfaced at construction.
            self._error = exc
            self._ready.set()

    async def _start(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self._stack = AsyncExitStack()
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", self.module, "serve"],
            cwd=REPO_ROOT,
            env=dict(os.environ),
        )
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()

    async def _call_tool_async(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._session.call_tool(tool_name, arguments)
        return _flatten_mcp_tool_result(result)


def _flatten_mcp_tool_result(result: Any) -> dict[str, Any]:
    if getattr(result, "isError", False):
        raise RuntimeError(str(result))

    content = getattr(result, "content", None) or []
    if not content:
        structured = getattr(result, "structuredContent", None)
        if isinstance(structured, dict):
            return structured
        return {}

    first = content[0]
    text = getattr(first, "text", None)
    if text is None and isinstance(first, dict):
        text = first.get("text")
    if text is None:
        return {"content": str(first)}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _wrap_simulate(
    unit_id: str,
    variable: str,
    target_value: float,
    horizon_seconds: float = 600.0,
) -> dict[str, Any]:
    return physics_simulate_setpoint_change(
        unit_id=unit_id,
        variable=variable,
        target_value=float(target_value),
        horizon_seconds=float(horizon_seconds),
    )
