"""Inline BOBPROMPTER FlowsheetSpec for each built-in plant.

These are the JSON specs the dashboard's "Open in DWSIM" action hands to
BOBPROMPTER's ``dwsim_create_flowsheet_from_spec`` MCP tool when no
pre-built ``.dwxmz`` is on disk. The spec format is the one documented in
``BOBPROMPTER/flowsheet_spec_schema.json``.

Keeping these inline (rather than re-using ``scripts/build_r101_flowsheet.py``)
gives the launcher a clean import and lets us add specs for T-201 / K-301
without spreading data through a second package.

We only ship specs for the three built-in plants. Generated demo plants
(``CATALOG_STORE.add_generated``) intentionally don't have specs — they live
purely as catalog/state entries and the frontend would have to round-trip
through the Generate Demo Flowsheet LLM loop to get one. The launcher
surfaces this honestly with ``status="no_spec"``.
"""

from __future__ import annotations

from typing import Any


def _methanol_synthesis_spec() -> dict[str, Any]:
    """The R-101 methanol-synthesis CSTR. Identical to scripts/build_r101_flowsheet.py."""

    return {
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
                    "composition_mole_frac": {"Hydrogen": 1.0, "Carbon dioxide": 0.0, "Methanol": 0.0, "Water": 0.0},
                },
            },
            {
                "id": "CO2_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {"Hydrogen": 0.0, "Carbon dioxide": 1.0, "Methanol": 0.0, "Water": 0.0},
                },
            },
            {"id": "MIXER", "type": "Mixer", "params": {}},
            {"id": "MIXED", "type": "MaterialStream", "params": {}},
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
                            "stoichiometry": {"Carbon dioxide": -1.0, "Hydrogen": -3.0, "Methanol": 1.0, "Water": 1.0},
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


def _methanol_water_distillation_spec() -> dict[str, Any]:
    """Methanol-water distillation column, modelled as a ShortcutColumn.

    BOBPROMPTER's ``ShortcutColumn`` is a simplified column model (Fenske /
    Underwood / Gilliland). For the demo we just want a flowsheet that opens
    in DWSIM with reasonable defaults; the safety policy + apply path live
    in the Python state store, not in DWSIM itself.
    """

    return {
        "name": "t201_methanol_water_distillation",
        "compounds": ["Methanol", "Water"],
        "thermo_package": "NRTL",
        "objects": [
            {
                "id": "T201_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 200000,
                    "massflow_kg_s": 1.0,
                    "composition_mole_frac": {"Methanol": 0.45, "Water": 0.55},
                },
            },
            {
                "id": "T-201",
                "type": "ShortcutColumn",
                "params": {
                    "light_key": "Methanol",
                    "heavy_key": "Water",
                    "reflux_ratio": 1.4,
                    "operating_pressure_Pa": 180000,
                },
            },
            {"id": "DISTILLATE", "type": "MaterialStream", "params": {}},
            {"id": "BOTTOMS", "type": "MaterialStream", "params": {}},
            {"id": "QREB", "type": "EnergyStream", "params": {}},
            {"id": "QCND", "type": "EnergyStream", "params": {}},
        ],
        "connections": [
            {"from": "T201_FEED", "from_port": "out", "to": "T-201", "to_port": "in"},
            {"from": "T-201", "from_port": "distillate", "to": "DISTILLATE", "to_port": "in"},
            {"from": "T-201", "from_port": "bottoms", "to": "BOTTOMS", "to_port": "in"},
            {"from": "T-201", "from_port": "reboiler_duty", "to": "QREB", "to_port": "in"},
            {"from": "T-201", "from_port": "condenser_duty", "to": "QCND", "to_port": "in"},
        ],
        "solve": {"method": "gui_style_request_calculation"},
        "outputs": {
            "streams": ["T201_FEED", "DISTILLATE", "BOTTOMS"],
            "units": ["T-201", "QREB", "QCND"],
        },
    }


def _compressor_train_spec() -> dict[str, Any]:
    """Single-stage compressor + intercooler + downstream KO drum stand-in.

    BOBPROMPTER's ``Compressor`` type is the simplest stand-in. Anti-surge
    margin, vibration, etc. live in the Python state store; DWSIM gets a
    flowsheet that solves cleanly with reasonable inlet/outlet conditions.
    """

    return {
        "name": "k301_compressor_train",
        "compounds": ["Methane", "Ethane", "Nitrogen"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "K301_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 300,
                    "pressure_Pa": 500000,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {"Methane": 0.85, "Ethane": 0.10, "Nitrogen": 0.05},
                },
            },
            {
                "id": "K-301",
                "type": "Compressor",
                "params": {"outlet_pressure_Pa": 4200000, "efficiency": 0.78},
            },
            {"id": "K301_OUT", "type": "MaterialStream", "params": {}},
            {"id": "QK301", "type": "EnergyStream", "params": {}},
            {"id": "E-301", "type": "Cooler", "params": {"outlet_temperature_K": 318}},
            {"id": "E301_OUT", "type": "MaterialStream", "params": {}},
            {"id": "QE301", "type": "EnergyStream", "params": {}},
        ],
        "connections": [
            {"from": "K301_FEED", "from_port": "out", "to": "K-301", "to_port": "in"},
            {"from": "K-301", "from_port": "out", "to": "K301_OUT", "to_port": "in"},
            {"from": "K-301", "from_port": "energy", "to": "QK301", "to_port": "in"},
            {"from": "K301_OUT", "from_port": "out", "to": "E-301", "to_port": "in"},
            {"from": "E-301", "from_port": "out", "to": "E301_OUT", "to_port": "in"},
            {"from": "E-301", "from_port": "energy", "to": "QE301", "to_port": "in"},
        ],
        "solve": {"method": "gui_style_request_calculation"},
        "outputs": {
            "streams": ["K301_FEED", "K301_OUT", "E301_OUT"],
            "units": ["K-301", "E-301", "QK301", "QE301"],
        },
    }


_SPECS: dict[str, Any] = {
    "methanol_synthesis": _methanol_synthesis_spec,
    "distill_methanol_water": _methanol_water_distillation_spec,
    "compressor_discharge": _compressor_train_spec,
}


def flowsheet_spec_for_plant(plant_id: str) -> dict[str, Any] | None:
    factory = _SPECS.get(plant_id)
    return factory() if factory else None


def supported_plant_ids() -> list[str]:
    return sorted(_SPECS.keys())


__all__ = ["flowsheet_spec_for_plant", "supported_plant_ids"]
