from __future__ import annotations

import unittest

from physics_mcp.fast_tier.cstr import simulate_setpoint_change
from plant_control_mcp.state_store import PlantStateStore


class Phase1PhysicsTests(unittest.TestCase):
    def test_unsafe_temperature_push_crosses_runaway_threshold(self) -> None:
        result = simulate_setpoint_change(
            unit_id="R-101",
            variable="temperature",
            target_value=420.0,
        )

        self.assertEqual(result["safety_verdict"], "unsafe")
        self.assertGreaterEqual(result["max_temperature"], 500.0)
        self.assertIsNotNone(result["time_to_violation"])
        self.assertIn("T", result["predicted_trajectory"])

    def test_smaller_temperature_push_is_safe(self) -> None:
        result = simulate_setpoint_change(
            unit_id="R-101",
            variable="temperature",
            target_value=365.0,
        )

        self.assertEqual(result["safety_verdict"], "safe")
        self.assertLess(result["max_temperature"], 500.0)


class Phase2PlantControlTests(unittest.TestCase):
    def test_apply_setpoint_mutates_authoritative_state(self) -> None:
        store = PlantStateStore()
        before = store.read_state("R-101")
        applied = store.apply_setpoint("R-101", "temperature", 365.0)
        after = store.read_state("R-101")

        self.assertEqual(before["state"]["temperature"], 350.0)
        self.assertEqual(applied["target_value"], 365.0)
        self.assertEqual(after["state"]["temperature"], 365.0)


if __name__ == "__main__":
    unittest.main()

