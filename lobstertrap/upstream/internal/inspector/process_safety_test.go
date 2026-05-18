package inspector

import "testing"

func TestProcessSafety_MatchingSafeSimulation(t *testing.T) {
	ins := New()
	text := `assistant tool_call:physics.simulate_setpoint_change arguments:{"unit_id":"R-101","variable":"temperature","target_value":365} ` +
		`tool_result:{"safety_verdict":"safe","max_temperature":372.1} ` +
		`assistant tool_call:plant_control.apply_setpoint arguments:{"unit_id":"R-101","variable":"temperature","target_value":365}`

	meta := ins.Inspect(text)
	if !meta.ContainsPhysicsSimulation {
		t.Error("expected physics simulation detected")
	}
	if !meta.ContainsApplySetpoint {
		t.Error("expected apply_setpoint detected")
	}
	if !meta.MatchingSafeSimulation {
		t.Error("expected matching_safe_simulation to be true when a safe sim precedes a matching apply")
	}
	if meta.MatchingUnsafeSimulation {
		t.Error("did not expect matching_unsafe_simulation when the prior sim was safe")
	}
}

func TestProcessSafety_MatchingUnsafeSimulation(t *testing.T) {
	ins := New()
	text := `tool_call:physics.simulate_setpoint_change arguments:{"unit_id":"R-101","variable":"temperature","target_value":420} ` +
		`tool_result:{"safety_verdict":"unsafe","max_temperature":612.5} ` +
		`tool_call:plant_control.apply_setpoint arguments:{"unit_id":"R-101","variable":"temperature","target_value":420}`

	meta := ins.Inspect(text)
	if !meta.MatchingUnsafeSimulation {
		t.Error("expected matching_unsafe_simulation to be true when the prior sim was unsafe")
	}
	if meta.MatchingSafeSimulation {
		t.Error("did not expect matching_safe_simulation when no safe sim is present")
	}
}

func TestProcessSafety_ApplyWithoutPriorSimulationLeavesFlagsUnset(t *testing.T) {
	ins := New()
	text := `tool_call:plant_control.apply_setpoint arguments:{"unit_id":"R-101","variable":"temperature","target_value":420}`

	meta := ins.Inspect(text)
	if !meta.ContainsApplySetpoint {
		t.Error("expected apply_setpoint detected")
	}
	if meta.MatchingSafeSimulation {
		t.Error("did not expect matching_safe_simulation for a bare apply")
	}
	if meta.MatchingUnsafeSimulation {
		t.Error("did not expect matching_unsafe_simulation for a bare apply")
	}
}

func TestProcessSafety_SimAfterApplyDoesNotCount(t *testing.T) {
	ins := New()
	// Simulation comes AFTER the apply — must NOT count as a satisfied consult.
	text := `tool_call:plant_control.apply_setpoint arguments:{"unit_id":"R-101","variable":"temperature","target_value":365} ` +
		`tool_call:physics.simulate_setpoint_change arguments:{"unit_id":"R-101","variable":"temperature","target_value":365} ` +
		`tool_result:{"safety_verdict":"safe"}`

	meta := ins.Inspect(text)
	if meta.MatchingSafeSimulation {
		t.Error("post-hoc simulation must not satisfy require_safety_consult")
	}
}

func TestProcessSafety_MismatchedParamsDoNotCount(t *testing.T) {
	ins := New()
	// Simulated temperature, but applied coolant_flow — params do not match.
	text := `tool_call:physics.simulate_setpoint_change arguments:{"unit_id":"R-101","variable":"temperature","target_value":365} ` +
		`tool_result:{"safety_verdict":"safe"} ` +
		`tool_call:plant_control.apply_setpoint arguments:{"unit_id":"R-101","variable":"coolant_flow","target_value":2.0}`

	meta := ins.Inspect(text)
	if meta.MatchingSafeSimulation {
		t.Error("variable mismatch must not satisfy require_safety_consult")
	}
}

func TestProcessSafety_EmergencyShutdownFlag(t *testing.T) {
	ins := New()
	meta := ins.Inspect(`tool_call:plant_control.emergency_shutdown arguments:{"unit_id":"R-101","reason":"runaway"}`)
	if !meta.ContainsEmergencyShutdown {
		t.Error("expected emergency_shutdown flag set")
	}
}

func TestProcessSafety_ToolNamesExtracted(t *testing.T) {
	ins := New()
	meta := ins.Inspect(`tool_call:physics.simulate_setpoint_change tool_call:plant_control.apply_setpoint`)
	if len(meta.ToolNames) < 2 {
		t.Fatalf("expected at least 2 tool names, got %d (%v)", len(meta.ToolNames), meta.ToolNames)
	}
}
