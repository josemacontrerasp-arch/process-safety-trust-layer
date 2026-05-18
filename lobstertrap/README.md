# Lobster Trap Process Safety Pack

This directory contains the process-safety policy pack plus a lightly extended
copy of upstream Lobster Trap in `upstream/`.

The upstream policy schema is:

- `version`
- `policy_name`
- `default_action`
- `ingress_rules`
- `egress_rules`
- `rate_limits`
- `network`
- `filesystem`

Each rule has `name`, `description`, `priority`, `action`, optional
`deny_message`, and `conditions`.

## Process-safety extension

Stock Lobster Trap inspects text metadata only. The hackathon spec requires
workflow checks over OpenAI tool calls, so `upstream/` adds process-safety
metadata fields:

- `contains_physics_simulation`
- `contains_plant_control`
- `contains_apply_setpoint`
- `contains_emergency_shutdown`
- `contains_safe_simulation`
- `contains_unsafe_simulation`
- `matching_safe_simulation`
- `matching_unsafe_simulation`
- `tool_names`

Egress inspection combines the current assistant response with the ingress
conversation text. That lets `process_safety.yaml` enforce that an
`apply_setpoint` response has a matching prior safe
`physics.simulate_setpoint_change` in the same conversation payload.

## Build

Requires Go 1.22+:

```bash
cd lobstertrap/upstream
go test ./...
go build -o lobstertrap .
./lobstertrap inspect --policy ../policies/process_safety.yaml "tool_call:plant_control.apply_setpoint arguments:{\"unit_id\":\"R-101\",\"variable\":\"temperature\",\"target_value\":420}"
```

Or build the container from the `lobstertrap/` directory:

```bash
docker build -f docker/Dockerfile -t process-safety-lobstertrap .
```

