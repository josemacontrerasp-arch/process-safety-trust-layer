"""Graceful-error tests for the DWSIM rigorous-tier adapter.

These tests run without DWSIM / pythonnet / BOBPROMPTER. They exercise the
adapter's failure paths, not a real solve. The real-solve smoke test lives in
docs/SETUP.md §5 and runs against the local BOBPROMPTER venv.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from physics_mcp.rigorous_tier.dwsim_adapter import (
    DwsimAdapterError,
    _extract_max_temperature,
    _map_variable_to_dwsim,
    _patch_spec_setpoint,
    _r101_methanol_synthesis_spec,
    _verdict_from_max_temperature,
    rigorous_setpoint_change,
)


class VerdictMappingTests(unittest.TestCase):
    def test_safe_below_marginal_band(self) -> None:
        self.assertEqual(_verdict_from_max_temperature(380.0), "safe")

    def test_marginal_band(self) -> None:
        self.assertEqual(_verdict_from_max_temperature(490.0), "marginal")

    def test_unsafe_above_threshold(self) -> None:
        self.assertEqual(_verdict_from_max_temperature(535.0), "unsafe")

    def test_none_passthrough(self) -> None:
        self.assertIsNone(_verdict_from_max_temperature(None))


class TemperatureExtractionTests(unittest.TestCase):
    def test_flat_temperature_key(self) -> None:
        streams = {"OUT": {"temperature_K": 412.5}}
        self.assertEqual(_extract_max_temperature(streams), 412.5)

    def test_nested_properties_envelope(self) -> None:
        streams = {
            "OUT": {"stream": "OUT", "properties": {"temperature_K": 451.2}},
            "OUT2": {"stream": "OUT2", "properties": {"temperature_K": 488.8}},
        }
        self.assertEqual(_extract_max_temperature(streams), 488.8)

    def test_no_temperature_returns_none(self) -> None:
        streams = {"OUT": {"pressure_Pa": 100000}}
        self.assertIsNone(_extract_max_temperature(streams))


class VariableMappingTests(unittest.TestCase):
    def test_temperature_maps_to_outlet_temperature_K(self) -> None:
        self.assertEqual(_map_variable_to_dwsim("temperature"), "outlet_temperature_K")

    def test_unknown_variable_raises(self) -> None:
        with self.assertRaises(DwsimAdapterError):
            _map_variable_to_dwsim("color")


class SpecPatchingTests(unittest.TestCase):
    def test_patches_existing_unit(self) -> None:
        spec = _r101_methanol_synthesis_spec()
        patched = _patch_spec_setpoint(spec, "R-101", "outlet_temperature_K", 412.0)

        cooler = next(obj for obj in patched["objects"] if obj["id"] == "R-101")
        self.assertEqual(cooler["params"]["outlet_temperature_K"], 412.0)

        # Original spec should be unmodified.
        original_cooler = next(obj for obj in spec["objects"] if obj["id"] == "R-101")
        self.assertEqual(original_cooler["params"]["outlet_temperature_K"], 350)

    def test_unknown_unit_raises(self) -> None:
        with self.assertRaises(DwsimAdapterError):
            _patch_spec_setpoint(_r101_methanol_synthesis_spec(), "Z-999", "x", 1.0)


class RigorousSetpointGracefulFailureTests(unittest.TestCase):
    """Drive `rigorous_setpoint_change` without DWSIM and assert structured fallback."""

    def test_unsupported_variable_returns_structured_payload(self) -> None:
        result = rigorous_setpoint_change("R-101", "color", 1.0).to_dict()
        self.assertIsNone(result["safety_verdict"])
        self.assertEqual(result["raw"]["status"], "unsupported_variable")
        self.assertTrue(result["warnings"])

    def test_missing_bobprompter_returns_unavailable(self) -> None:
        old_dir = os.environ.get("BOBPROMPTER_DIR")
        try:
            os.environ["BOBPROMPTER_DIR"] = str(Path.cwd() / "does-not-exist-xyz")
            result = rigorous_setpoint_change("R-101", "temperature", 365.0).to_dict()
            self.assertIsNone(result["safety_verdict"])
            self.assertEqual(result["raw"]["status"], "unavailable")
            self.assertTrue(any("not found" in w.lower() for w in result["warnings"]))
        finally:
            if old_dir is None:
                os.environ.pop("BOBPROMPTER_DIR", None)
            else:
                os.environ["BOBPROMPTER_DIR"] = old_dir


if __name__ == "__main__":
    unittest.main()
