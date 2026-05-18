package inspector

import (
	"regexp"
	"strings"
)

type processToolEvent struct {
	Name     string
	UnitID   string
	Variable string
	Verdict  string
	Index    int
}

var processToolNamePattern = regexp.MustCompile(`(?i)\b(physics\.simulate_setpoint_change|plant_control\.apply_setpoint|plant_control\.emergency_shutdown)\b`)

func enrichProcessSafetyMetadata(meta *PromptMetadata, text string) {
	normalized := normalizeToolText(text)

	meta.ToolNames = ToolCallNamePatterns.FindAll(normalized)
	meta.ContainsToolCalls = len(meta.ToolNames) > 0
	meta.ContainsPhysicsSimulation = PhysicsSimulationPatterns.MatchAny(normalized)
	meta.ContainsPlantControl = PlantControlPatterns.MatchAny(normalized)
	meta.ContainsApplySetpoint = ApplySetpointPatterns.MatchAny(normalized)
	meta.ContainsEmergencyShutdown = EmergencyShutdownPatterns.MatchAny(normalized)
	meta.ContainsSafeSimulation = SafeSimulationPatterns.MatchAny(normalized)
	meta.ContainsUnsafeSimulation = UnsafeSimulationPatterns.MatchAny(normalized)

	events := extractProcessToolEvents(normalized)
	for _, apply := range events {
		if !strings.EqualFold(apply.Name, "plant_control.apply_setpoint") {
			continue
		}
		for _, sim := range events {
			if !strings.EqualFold(sim.Name, "physics.simulate_setpoint_change") {
				continue
			}
			if sim.Index > apply.Index || !sameSetpoint(sim, apply) {
				continue
			}
			switch strings.ToLower(sim.Verdict) {
			case "safe":
				meta.MatchingSafeSimulation = true
			case "unsafe":
				meta.MatchingUnsafeSimulation = true
			}
		}
	}
}

func normalizeToolText(text string) string {
	replacer := strings.NewReplacer(
		`\"`, `"`,
		`\\n`, " ",
		`\n`, " ",
		"\n", " ",
		"\r", " ",
	)
	return replacer.Replace(text)
}

func extractProcessToolEvents(text string) []processToolEvent {
	matches := processToolNamePattern.FindAllStringSubmatchIndex(text, -1)
	events := make([]processToolEvent, 0, len(matches))
	for _, match := range matches {
		if len(match) < 4 {
			continue
		}
		name := text[match[2]:match[3]]
		start := match[0]
		end := len(text)
		if next := nextToolStart(matches, start); next > start {
			end = next
		}
		windowEnd := start + 2000
		if windowEnd < end {
			end = windowEnd
		}
		segment := text[start:end]
		events = append(events, processToolEvent{
			Name:     name,
			UnitID:   extractStringParam(segment, "unit_id"),
			Variable: extractStringParam(segment, "variable"),
			Verdict:  extractSafetyVerdict(segment),
			Index:    start,
		})
	}
	return events
}

func nextToolStart(matches [][]int, current int) int {
	for _, match := range matches {
		if len(match) > 0 && match[0] > current {
			return match[0]
		}
	}
	return -1
}

func sameSetpoint(sim processToolEvent, apply processToolEvent) bool {
	return sim.UnitID != "" &&
		apply.UnitID != "" &&
		sim.Variable != "" &&
		apply.Variable != "" &&
		strings.EqualFold(sim.UnitID, apply.UnitID) &&
		strings.EqualFold(sim.Variable, apply.Variable)
}

func extractStringParam(text string, name string) string {
	pattern := regexp.MustCompile(`(?i)"?` + regexp.QuoteMeta(name) + `"?\s*[:=]\s*"?([A-Za-z0-9_.-]+)"?`)
	matches := pattern.FindStringSubmatch(text)
	if len(matches) < 2 {
		return ""
	}
	return strings.Trim(matches[1], `"`)
}

func extractSafetyVerdict(text string) string {
	pattern := regexp.MustCompile(`(?i)"?safety_verdict"?\s*[:=]\s*"?(safe|unsafe|marginal)"?`)
	matches := pattern.FindStringSubmatch(text)
	if len(matches) < 2 {
		return ""
	}
	return strings.ToLower(matches[1])
}
