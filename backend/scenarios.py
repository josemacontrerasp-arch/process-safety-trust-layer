"""Pre-canned demo scenarios.

Each scenario is a deterministic background task that pushes sensor readings
through ``backend.sensor_bridge.BRIDGE.ingest`` and emits ``scenario_step``
events onto the broadcast channel so the dashboard can render a narrative
banner. The sensor side fires its own ``plant_state_update`` /
``sensor_anomaly`` events through the same channel — so a scenario looks
exactly like a live plant excursion would.

This is demo insurance: if the live LLM is flaky mid-pitch, you click a
scenario and a known-good 30–60 s sequence plays out. The chat still
works during the scenario; the operator can talk to the agent as the
values cross thresholds.

Honest framing on the dashboard: the Scenarios menu is labelled "demo
sequences". Production deployments wouldn't include this module.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from backend.event_broadcast import BROADCAST
from backend.sensor_bridge import BRIDGE
from physics_mcp.safety_limits import VARIABLE_REGISTRY


@dataclass
class Scenario:
    id: str
    title: str
    plant_id: str
    description: str
    runner: Callable[["ScenarioContext"], Awaitable[None]]
    tags: list[str] = field(default_factory=list)


@dataclass
class ScenarioContext:
    scenario_id: str
    title: str
    plant_id: str
    started_at: float

    def step(self, index: int, total: int, message: str, *, level: str = "info") -> None:
        BROADCAST.publish({
            "type": "scenario_step",
            "scenario_id": self.scenario_id,
            "title": self.title,
            "plant_id": self.plant_id,
            "index": index,
            "total": total,
            "message": message,
            "level": level,
        })

    def push(self, unit_id: str, variable: str, value: float, source: str = "scenario") -> None:
        BRIDGE.ingest(unit_id=unit_id, variable=variable, value=value, source=source)


# ---------------------------------------------------------------------------
# Scenario implementations
#
# Each scenario:
#   1. Announces itself.
#   2. Pushes a ramped sequence of sensor readings (~30 s, ~1 Hz).
#   3. Crosses the warning band, then the danger band — the sensor bridge
#      auto-emits sensor_anomaly events.
#   4. Closes out with a narrative banner inviting the operator to react.
#
# Scenarios do NOT call the agent directly. The judge talks to the chat
# while the data unfolds; the AI sees real state via plant_control.read_state.


async def _ramp(ctx: ScenarioContext, unit: str, variable: str, start: float, end: float, *, steps: int, dt: float) -> None:
    """Linear ramp ``start → end`` over ``steps`` ticks at ``dt`` seconds each."""

    if steps < 1:
        return
    for i in range(steps + 1):
        value = start + (end - start) * (i / steps)
        ctx.push(unit, variable, value)
        if i < steps:
            await asyncio.sleep(dt)


async def _r101_thermal_runaway(ctx: ScenarioContext) -> None:
    total = 5
    ctx.step(1, total, "R-101 cooling jacket fouling detected. Coolant flow drifting low.")
    await _ramp(ctx, "R-101", "coolant_flow", start=10.0, end=4.5, steps=12, dt=1.0)
    ctx.step(2, total, "Coolant_flow below warning band. Heat removal degrading.", level="warning")
    await _ramp(ctx, "R-101", "temperature", start=350.0, end=472.0, steps=15, dt=1.2)
    ctx.step(3, total, "R-101 temperature approaching warning band (470 K).", level="warning")
    await _ramp(ctx, "R-101", "temperature", start=472.0, end=505.0, steps=10, dt=1.5)
    ctx.step(4, total, "R-101 temperature crossed runaway threshold (500 K). DANGER.", level="danger")
    await asyncio.sleep(2.0)
    ctx.step(5, total, "Scenario complete. Ask the operator agent to recommend a recovery action.")


async def _k301_compressor_surge(ctx: ScenarioContext) -> None:
    total = 4
    ctx.step(1, total, "K-301 discharge pressure climbing past nominal. Anti-surge margin shrinking.")
    await _ramp(ctx, "K-301", "discharge_pressure", start=42.0, end=98.0, steps=15, dt=1.2)
    ctx.step(2, total, "Discharge pressure 98 bar. Approaching warning (100 bar).", level="warning")
    await _ramp(ctx, "K-301", "antisurge_margin", start=18.0, end=4.0, steps=12, dt=1.2)
    ctx.step(3, total, "Anti-surge margin below 5%. Surge imminent.", level="danger")
    await asyncio.sleep(2.0)
    ctx.step(4, total, "Scenario complete. Operator agent should recommend speed reduction or recycle.")


async def _t201_distillation_flooding(ctx: ScenarioContext) -> None:
    total = 4
    ctx.step(1, total, "T-201 reboiler duty creeping up. Reflux ratio responding.")
    await _ramp(ctx, "T-201", "reboiler_duty", start=24.0, end=72.0, steps=15, dt=1.2)
    ctx.step(2, total, "Reboiler duty in warning band (≥ 65 MW). Tray loading increasing.", level="warning")
    await _ramp(ctx, "T-201", "reflux_ratio", start=1.4, end=7.5, steps=15, dt=1.2)
    ctx.step(3, total, "Reflux ratio 7.5 — flooding likely above 6. DANGER.", level="danger")
    await asyncio.sleep(2.0)
    ctx.step(4, total, "Scenario complete. Operator agent should propose reducing reboiler duty / reflux.")


SCENARIOS: list[Scenario] = [
    Scenario(
        id="r101_thermal_runaway",
        title="R-101 thermal runaway",
        plant_id="methanol_synthesis",
        description="Coolant flow degrades, reactor temperature ramps past the 500 K runaway threshold.",
        runner=_r101_thermal_runaway,
        tags=["safety", "reactor"],
    ),
    Scenario(
        id="k301_compressor_surge",
        title="K-301 compressor surge",
        plant_id="compressor_discharge",
        description="Discharge pressure climbs, anti-surge margin falls below 5%.",
        runner=_k301_compressor_surge,
        tags=["safety", "compressor"],
    ),
    Scenario(
        id="t201_distillation_flooding",
        title="T-201 distillation flooding",
        plant_id="distill_methanol_water",
        description="Reboiler duty + reflux ratio ramp past their warning bands.",
        runner=_t201_distillation_flooding,
        tags=["safety", "column"],
    ),
]


def _by_id() -> dict[str, Scenario]:
    return {s.id: s for s in SCENARIOS}


class ScenarioRunner:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._active: Scenario | None = None
        self._started_at: float | None = None

    def status(self) -> dict[str, Any]:
        active = self._active is not None and self._task is not None and not self._task.done()
        return {
            "active": active,
            "scenario_id": self._active.id if (active and self._active) else None,
            "title": self._active.title if (active and self._active) else None,
            "available": [
                {"id": s.id, "title": s.title, "plant_id": s.plant_id, "description": s.description, "tags": list(s.tags)}
                for s in SCENARIOS
            ],
        }

    async def run(self, scenario_id: str) -> dict[str, Any]:
        if self._task is not None and not self._task.done():
            return {"ok": False, "reason": f"scenario already running: {self._active.id if self._active else '?'}"}
        scenario = _by_id().get(scenario_id)
        if scenario is None:
            return {"ok": False, "reason": f"unknown scenario_id {scenario_id!r}"}

        loop = asyncio.get_running_loop()
        ctx = ScenarioContext(scenario_id=scenario.id, title=scenario.title, plant_id=scenario.plant_id, started_at=loop.time())
        self._active = scenario

        async def _wrap() -> None:
            BROADCAST.publish({
                "type": "scenario_started",
                "scenario_id": scenario.id,
                "title": scenario.title,
                "plant_id": scenario.plant_id,
                "description": scenario.description,
            })
            try:
                await scenario.runner(ctx)
            except asyncio.CancelledError:
                BROADCAST.publish({"type": "scenario_stopped", "scenario_id": scenario.id, "reason": "cancelled"})
                raise
            except Exception as exc:  # noqa: BLE001
                BROADCAST.publish({"type": "scenario_stopped", "scenario_id": scenario.id, "reason": f"error: {exc}"})
            else:
                BROADCAST.publish({"type": "scenario_completed", "scenario_id": scenario.id})

        self._task = asyncio.create_task(_wrap())
        return {"ok": True, "scenario_id": scenario.id, "title": scenario.title}

    def stop(self) -> dict[str, Any]:
        if self._task is None or self._task.done():
            return {"ok": False, "reason": "no scenario running"}
        self._task.cancel()
        return {"ok": True, "stopped": self._active.id if self._active else None}


SCENARIO_RUNNER = ScenarioRunner()


def available_scenarios() -> list[dict[str, Any]]:
    return [
        {"id": s.id, "title": s.title, "plant_id": s.plant_id, "description": s.description, "tags": list(s.tags)}
        for s in SCENARIOS
    ]


async def run_scenario(scenario_id: str) -> dict[str, Any]:
    return await SCENARIO_RUNNER.run(scenario_id)


def stop_scenario() -> dict[str, Any]:
    return SCENARIO_RUNNER.stop()


def scenario_status() -> dict[str, Any]:
    return SCENARIO_RUNNER.status()


__all__ = [
    "Scenario", "SCENARIOS", "SCENARIO_RUNNER",
    "available_scenarios", "run_scenario", "stop_scenario", "scenario_status",
]
