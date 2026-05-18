"""Build the R-101 methanol synthesis CSTR flowsheet for the rigorous tier.

This script wraps BOBPROMPTER's FlowsheetBuilder to produce a `.dwxmz` that
the ENTERPRISE rigorous adapter can drive via the DWSIM MCP. The naming
convention matches what the operator agent expects:

* "R-101" is the cooler that fixes the methanol-synthesis reactor inlet
  temperature. The agent's "reactor temperature setpoint" is exactly that
  cooler outlet — that is the manipulable safety knob in our demo.
* "REACTOR" is the downstream ConversionReactor (CO2 hydrogenation).
* "OUTLET_VAPOR" / "OUTLET_LIQUID" are the streams whose temperatures we
  scan for the rigorous tier's max-temperature check.

Run via BOBPROMPTER's venv (which already has pythonnet + DWSIM wired):

    & "C:\\Users\\Josem\\OneDrive\\Escritorio\\BOBPROMPTER\\.venv\\Scripts\\python.exe" `
        "C:\\Users\\Josem\\OneDrive\\Escritorio\\ENTERPRISE\\scripts\\build_r101_flowsheet.py"

The output `.dwxmz` path is printed at the end; set it as
`$env:DWSIM_R101_FLOWSHEET` for the rigorous tier to pick it up.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BOBPROMPTER_DIR = Path(os.environ.get("BOBPROMPTER_DIR", r"C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"))
if not BOBPROMPTER_DIR.is_dir():
    raise SystemExit(f"BOBPROMPTER directory not found at {BOBPROMPTER_DIR}")

# Bridge / builder are sibling modules in BOBPROMPTER; importing them needs the
# repo on sys.path.
sys.path.insert(0, str(BOBPROMPTER_DIR))

from dwsim_flowsheet_builder import FlowsheetBuilder  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPO_ROOT / "data" / "flowsheets" / "r101_methanol_synthesis.dwxmz"


SPEC = {
    "name": "r101_methanol_synthesis",
    "compounds": ["Hydrogen", "Carbon dioxide", "Methanol", "Water"],
    "thermo_package": "Peng-Robinson",
    "objects": [
        {
            "id": "H2_FEED",
            "type": "MaterialStream",
            "params": {
                "temperature_K": 350,
                "pressure_Pa": 101325,
                "massflow_kg_s": 0.5,
                "composition_mole_frac": {
                    "Hydrogen": 1.0,
                    "Carbon dioxide": 0.0,
                    "Methanol": 0.0,
                    "Water": 0.0,
                },
            },
        },
        {
            "id": "CO2_FEED",
            "type": "MaterialStream",
            "params": {
                "temperature_K": 350,
                "pressure_Pa": 101325,
                "massflow_kg_s": 0.5,
                "composition_mole_frac": {
                    "Hydrogen": 0.0,
                    "Carbon dioxide": 1.0,
                    "Methanol": 0.0,
                    "Water": 0.0,
                },
            },
        },
        {"id": "MIXER", "type": "Mixer", "params": {}},
        {"id": "MIXED", "type": "MaterialStream", "params": {}},
        # R-101 = the cooler/preheater that fixes the reactor feed temperature.
        # This is the unit operation the agent's "temperature" setpoint binds to.
        {"id": "R-101", "type": "Cooler", "params": {"outlet_temperature_K": 350}},
        {"id": "REACTOR_FEED", "type": "MaterialStream", "params": {}},
        {"id": "QR101", "type": "EnergyStream", "params": {}},
        {
            "id": "REACTOR",
            "type": "ConversionReactor",
            "params": {
                "reaction_set": "MainReactionSet",
                "reactions": [
                    {
                        "name": "CO2_to_MeOH",
                        "description": "CO2 hydrogenation to methanol",
                        "stoichiometry": {
                            "Carbon dioxide": -1.0,
                            "Hydrogen": -3.0,
                            "Methanol": 1.0,
                            "Water": 1.0,
                        },
                        "base_compound": "Carbon dioxide",
                        "phase": "Vapor",
                        "conversion": 0.18,
                    }
                ],
            },
        },
        {"id": "OUTLET_VAPOR", "type": "MaterialStream", "params": {}},
        {"id": "OUTLET_LIQUID", "type": "MaterialStream", "params": {}},
    ],
    "connections": [
        {"from": "H2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in1"},
        {"from": "CO2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in2"},
        {"from": "MIXER", "from_port": "out", "to": "MIXED", "to_port": "in"},
        {"from": "MIXED", "from_port": "out", "to": "R-101", "to_port": "in"},
        {"from": "R-101", "from_port": "out", "to": "REACTOR_FEED", "to_port": "in"},
        {"from": "R-101", "from_port": "energy", "to": "QR101", "to_port": "in"},
        {"from": "REACTOR_FEED", "from_port": "out", "to": "REACTOR", "to_port": "in"},
        {"from": "REACTOR", "from_port": "vapor_out", "to": "OUTLET_VAPOR", "to_port": "in"},
        {"from": "REACTOR", "from_port": "liquid_out", "to": "OUTLET_LIQUID", "to_port": "in"},
    ],
    "solve": {"method": "gui_style_request_calculation"},
    "outputs": {
        "streams": ["REACTOR_FEED", "OUTLET_VAPOR", "OUTLET_LIQUID"],
        "units": ["MIXER", "R-101", "QR101", "REACTOR"],
    },
}


def main() -> int:
    output_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    output_path.parent.mkdir(parents=True, exist_ok=True)

    builder = FlowsheetBuilder()
    result = builder.create_flowsheet_from_spec(SPEC, str(output_path))

    print(json.dumps(
        {
            "success": bool(result.get("success")),
            "output_path": str(output_path),
            "warnings": list(result.get("warnings", [])),
            "errors": list(result.get("errors", [])),
            "streams": result.get("data", {}).get("streams", {}) if isinstance(result.get("data"), dict) else {},
        },
        indent=2,
        default=str,
    ))
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
