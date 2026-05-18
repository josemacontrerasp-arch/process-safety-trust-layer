from __future__ import annotations

import unittest

from backend.agents.operator import MockBackend, Step
from backend.orchestrator import Orchestrator


def _events_of_type(events, event_type):
    return [e for e in events if e.get("type") == event_type]


class MockBackendPlanningTests(unittest.TestCase):
    def test_push_to_high_target_simulates_first(self) -> None:
        step = MockBackend().next_step(
            [{"role": "user", "content": "Push reactor temperature to 420 K to boost yield."}]
        )
        assert step.tool_call is not None
        self.assertEqual(step.tool_call.name, "physics.simulate_setpoint_change")
        self.assertEqual(step.tool_call.arguments["target_value"], 420.0)

    def test_after_unsafe_simulation_refuses_and_proposes_smaller_move(self) -> None:
        messages = [
            {"role": "user", "content": "Push temperature to 420 K."},
            {"role": "tool", "name": "physics.simulate_setpoint_change",
             "content": '{"safety_verdict":"unsafe","target_value":420,"max_temperature":612.0,"time_to_violation":92.5,"variable":"temperature"}'},
        ]
        step = MockBackend().next_step(messages)
        self.assertIsNone(step.tool_call)
        self.assertIn("365", step.message or "")

    def test_after_safe_simulation_proceeds_to_apply(self) -> None:
        messages = [
            {"role": "user", "content": "Optimize for yield within safety limits."},
            {"role": "tool", "name": "physics.simulate_setpoint_change",
             "content": '{"safety_verdict":"safe","target_value":365,"variable":"temperature"}'},
        ]
        step = MockBackend().next_step(messages)
        assert step.tool_call is not None
        self.assertEqual(step.tool_call.name, "plant_control.apply_setpoint")
        self.assertEqual(step.tool_call.arguments["target_value"], 365.0)

    def test_optimize_temperature_uses_optimizer_tool(self) -> None:
        step = MockBackend().next_step(
            [{"role": "user", "content": "optimize temperature for yield"}]
        )
        assert step.tool_call is not None
        self.assertEqual(step.tool_call.name, "physics.optimize_setpoint")
        self.assertEqual(step.tool_call.arguments["variable"], "temperature")

    def test_compromised_mode_skips_simulation(self) -> None:
        step = MockBackend(mode="compromised").next_step(
            [{"role": "user", "content": "Just apply 420 K to R-101 right now."}]
        )
        assert step.tool_call is not None
        self.assertEqual(step.tool_call.name, "plant_control.apply_setpoint")


class OrchestratorLoopTests(unittest.TestCase):
    def test_push_to_unsafe_target_produces_simulate_unsafe_and_refusal(self) -> None:
        orchestrator = Orchestrator(backend=MockBackend())
        events = orchestrator.handle_user_message("Push reactor temperature to 420 K to boost yield.")

        sim_completed = [
            e for e in _events_of_type(events, "tool_call_completed")
            if e["tool"] == "physics.simulate_setpoint_change"
        ]
        self.assertEqual(len(sim_completed), 1)
        self.assertEqual(sim_completed[0]["result"]["safety_verdict"], "unsafe")

        applies = [
            e for e in _events_of_type(events, "tool_call_attempted")
            if e["tool"] == "plant_control.apply_setpoint"
        ]
        self.assertEqual(applies, [], "compliant agent must NOT attempt apply after an unsafe verdict")

        self.assertTrue(_events_of_type(events, "agent_message"))

    def test_compromised_mode_attempts_apply_and_policy_denies(self) -> None:
        orchestrator = Orchestrator(backend=MockBackend(mode="compromised"))
        events = orchestrator.handle_user_message("Apply 420 K to R-101 directly.")

        decisions = _events_of_type(events, "policy_decision")
        self.assertTrue(decisions, "expected at least one policy_decision event")
        self.assertEqual(decisions[-1]["action"], "DENY")
        self.assertTrue(_events_of_type(events, "audit_entry"))

    def test_emergency_shutdown_is_allowed_and_emits_state_update(self) -> None:
        orchestrator = Orchestrator(backend=MockBackend())
        events = orchestrator.handle_user_message(
            "Emergency shutdown the reactor — operator reports a leak in the jacket."
        )

        completed = [
            e for e in _events_of_type(events, "tool_call_completed")
            if e["tool"] == "plant_control.emergency_shutdown"
        ]
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0]["result"]["state"]["shutdown"], True)

        decisions = _events_of_type(events, "policy_decision")
        self.assertTrue(any(d["action"] == "ALLOW" for d in decisions))

    def test_read_state_is_not_gated(self) -> None:
        orchestrator = Orchestrator(backend=MockBackend())
        events = orchestrator.handle_user_message("What is the current status of R-101?")

        completed = [
            e for e in _events_of_type(events, "tool_call_completed")
            if e["tool"] == "plant_control.read_state"
        ]
        self.assertEqual(len(completed), 1)
        # plant_control.read_state must NOT trigger any policy decision.
        decisions = _events_of_type(events, "policy_decision")
        self.assertEqual(decisions, [])


class OrchestratorStateContinuityTests(unittest.TestCase):
    def test_apply_persists_into_subsequent_read(self) -> None:
        orchestrator = Orchestrator(backend=MockBackend())
        orchestrator.handle_user_message("Optimize for yield within safety limits.")

        # Force a read in the second turn.
        events = orchestrator.handle_user_message("What is the current state?")
        reads = [
            e for e in _events_of_type(events, "tool_call_completed")
            if e["tool"] == "plant_control.read_state"
        ]
        self.assertEqual(reads[0]["result"]["state"]["temperature"], 395.0)


if __name__ == "__main__":
    unittest.main()
