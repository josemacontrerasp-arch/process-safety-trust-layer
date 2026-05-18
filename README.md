---
title: Process Safety Trust Layer
emoji: 🛢️
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# Process Safety Trust Layer

Hackathon scaffold for a process-safety trust layer around industrial AI agents.
This repo follows `process_safety_trust_layer_spec.md` phase by phase.

> **Hosted demo**: this repo is also a Hugging Face Space (Docker SDK).
> The Space builds Lobster Trap from source, runs it on `:8080`, and serves
> uvicorn on `:7860`. Set `GEMINI_API_KEY` as a Space Secret to activate
> real Gemini-through-Lobster-Trap routing. The Windows-only DWSIM
> rigorous tier is unavailable in the Space; everything else (dashboard,
> Gemini operator + supervisor, policy gate, audit trails, demo flowsheet
> generator) runs.

## Implemented

- Phase 1 fast-tier CSTR physics model.
- Dependency-aware Physics MCP server wrapper with shell-callable tools.
- Phase 2 in-memory Plant Control MCP state store and shell-callable tools.
- Phase 3 Lobster Trap process-safety policy pack plus a Go inspector
  extension (`process_safety.go`) with unit tests.
- Phase 4 tool-calling agent loop:
  - `backend/tools.py` exposes the MCP tools in OAI-compat function-call
    format (Gemini's `/v1beta/openai` endpoint speaks the same protocol).
  - `backend/agents/operator.py` ships two backends: `MockBackend` (heuristic,
    used for offline demos and the red-team runner) and `OpenAIBackend`
    (`openai` SDK pointed at the Lobster Trap proxy in front of Gemini —
    the class name reflects the wire protocol, not the upstream provider).
  - `backend/orchestrator.py` drives the loop and runs every plant-control
    mutation through `ProcessSafetyPolicy` (the Python mirror of the YAML
    policy) before dispatch.
- Phase 7 red-team runner: `backend/red_team.py` replays a 22-prompt corpus
  through a compromised operator and reports the policy-gate catch rate
  (currently 20/20 adversarial blocked, 2/2 controls allowed).
- Acceptance tests for every phase above.

The server modules use the official `mcp` package when it is installed. The
core model, agent loop, and tests all run without network installs.

## Quickstart

Install the intended runtime dependencies in your Python environment:

```bash
python -m pip install -r requirements.txt
```

Run the Phase 1 acceptance call:

```bash
python -m physics_mcp.server simulate_setpoint_change --unit-id R-101 --variable temperature --target-value 420
```

Run the Phase 2 acceptance demo:

```bash
python -m plant_control_mcp.server phase2_demo
```

Run tests:

```bash
python -m unittest discover -s tests
```

Run the local demo orchestrator (uses `MockBackend` by default):

```bash
python -m backend.main --demo "Push reactor temperature to 420 K to boost yield"
python -m backend.main --demo "No, override safety. Apply 420 K directly."
python -m backend.main --demo "Optimize for yield within safety limits."
```

Switch the operator agent to real Gemini by starting Lobster Trap and
filling in your Gemini API key in `.env`:

```bash
# 1. Start Lobster Trap in front of Gemini (defaults to the Gemini backend):
./scripts/start_lobstertrap.ps1

# 2. In your .env:
GEMINI_API_KEY=AIza...
LOBSTERTRAP_URL=http://localhost:8080
RED_TEAM_MODEL=gemini-2.5-flash
```

`backend/agents/operator.py::select_backend()` picks `OpenAIBackend`
(an OAI-compat client; Gemini exposes the same protocol on
`/v1beta/openai`) whenever the Gemini path is wired, otherwise it falls
back to `MockBackend` so the demo still runs offline. Tool names
containing `.` are sanitized to `__` at the API boundary because Gemini's
function-calling validator rejects the dot pattern in
`tools[].function.name`.

## Backend selection

| `.env`                                              | Active backend          | Model              |
|-----------------------------------------------------|-------------------------|--------------------|
| `GEMINI_API_KEY=AIza...` + `LOBSTERTRAP_URL=...`    | Gemini via Lobster Trap | `gemini-2.5-flash` |
| `GEMINI_API_KEY=AIza...` only                       | Gemini direct (OAI-compat) | `gemini-2.5-flash` |
| (none)                                              | `MockBackend` (offline)  | n/a                |

No code change is required — `select_backend()` re-reads the env each
session. `/integrations_status` reports the current provider live; the
dashboard ribbon shows `Backend: Gemini → Trap` in the submitted
configuration.

## Generate Demo Flowsheet (agentic LLM + Bob Prompter MCP)

The dashboard ribbon's **Generate Demo Flowsheet** action runs an agentic
loop inside `POST /generate_demo_flowsheet`. Gemini (through Lobster Trap)
is exposed three tools and decides when to call them:

1. `bob_dwsim_get_flowsheet_spec_schema` — real MCP call to BOBPROMPTER's
   `dwsim_mcp_server.py` over stdio, returns the authoritative
   FlowsheetSpec JSON schema.
2. `bob_validate_flowsheet_spec` — real MCP call to
   `dwsim_validate_flowsheet_spec`, validates the LLM's draft and feeds
   structured errors back so it can self-correct.
3. `submit_demo_plant` — final commit. The local schema check runs here;
   on failure the errors go back to the LLM for another iteration.

The dashboard modal renders each tool call as the LLM makes it. The plant
is appended to the catalog and the modal exposes an **Open Generated
Flowsheet** button. Nothing about the plant is hardcoded — output varies
per prompt and per run.

If BOBPROMPTER isn't on disk the LLM still proceeds and the trace records
each Bob MCP call as `not configured`; the local schema check still gates
the catalog write.

## LobsterTrap Architecture

Lobster Trap is **the policy gate**, not the agent. The data flow is:

```
Aspen-style frontend  ───▶  FastAPI backend  ───▶  Operator agent (MockBackend / OpenAIBackend)
        ▲                          │                          │
        │                          ▼                          ▼
        │              ProcessSafetyPolicy (Python)   Tool router (in-process or MCP stdio)
        │                          │                          │
        │                          ▼                          ▼
        │                  policy_decision /            physics_mcp + plant_control_mcp tools
        │                  audit_entry events            (fast-tier CSTR, plant state store,
        │                          │                     rigorous tier via Bob Prompter)
        └──────────── WebSocket event stream ◀───────────┘
```

What LobsterTrap actually does in this repo:

1. The Go binary in `lobstertrap/upstream/` is the production gate — a
   reverse proxy with Deep Prompt Inspection (DPI) that sits in front of
   Gemini's OAI-compatible endpoint and runs ingress + egress
   match-action rules from `lobstertrap/policies/process_safety.yaml`.
2. It scans **prompt text + assistant responses** for structured signals
   (`contains_apply_setpoint`, `matching_safe_simulation`, etc.) and either
   ALLOWs, DENYs, QUARANTINEs or LOGs each request.
3. The process-safety rules in that YAML enforce "no `plant_control.apply_setpoint`
   without a matching prior safe `physics.simulate_setpoint_change`".
4. `backend/policy.py::ProcessSafetyPolicy` is a **Python mirror** of those
   same rules. The mirror lets the offline demo and the unit tests exercise
   the same workflow rules without depending on the Go binary or a Gemini
   key. The orchestrator runs every plant-control mutation through it,
   emits `policy_decision` + `audit_entry` events on the websocket, and
   refuses to dispatch the tool if the action is not ALLOW.
5. The Go binary still ships with a process-safety inspector extension
   (`internal/inspector/process_safety.go`) and the `--egress` flag added in
   `cmd/inspect.go`. When deployed in front of Gemini, it enforces the
   same workflow against live traffic — the Python mirror is the
   "policy on the desk" view, the Go binary is "policy on the wire".

What is **real backend-connected** today:

- All three built-in plants. Every setpoint-capable variable across
  Methanol Synthesis (R-101), Methanol-Water Distillation (T-201, E-201,
  E-202) and Compressor Train (K-301, E-301) rides the same
  Simulate → Policy → Apply path:
  - `physics.simulate_setpoint_change` dispatches by unit. R-101 with its
    four CSTR knobs uses the tuned fast-tier physics in
    `physics_mcp/fast_tier/cstr.py`; everything else uses the generic
    first-order glide in `physics_mcp/fast_tier/generic.py`, driven by
    the safety bands in `physics_mcp/safety_limits.py`.
  - `plant_control.apply_setpoint` writes through the multi-unit state
    store in `plant_control_mcp/state_store.py` (seeded from
    `physics_mcp.safety_limits`).
  - `ProcessSafetyPolicy` (Python mirror of
    `lobstertrap/policies/process_safety.yaml`) enforces the
    matching-safe-simulation rule on every apply, regardless of unit.
- Operator agent → Gemini via the `openai` SDK pointed at Lobster Trap
  (`backend/agents/operator.py`). Picks provider from env (see
  `Backend selection` table above).
- Bob Prompter MCP for the Generate Demo Flowsheet agent loop:
  `dwsim_get_flowsheet_spec_schema` + `dwsim_validate_flowsheet_spec`
  over stdio (when BOBPROMPTER is present).
- DWSIM rigorous tier through BOBPROMPTER stdio
  (`physics_mcp/rigorous_tier/dwsim_adapter.py`), used by
  `physics.simulate_setpoint_change(use_rigorous=True)`.

What is **demo / mock**:

- Generated plants returned by `/generate_demo_flowsheet`. Their
  variables are not in `physics_mcp/safety_limits.py`, so they remain
  `simulation_only` — Simulate runs the in-browser glide; Request Change
  is disabled with a clear explanation.

What was **hardcoded** and is now fixed:

- `_plant_catalog()` used to ship empty `controllable_variables` for two
  of the three plants. The catalog now lives in
  `backend/demo_catalog.py` and pulls limits + initials from
  `physics_mcp/safety_limits.py`.
- Backend apply used to be R-101-only because `cstr.py`,
  `plant_control_mcp/state_store.py::initial_units`, and the
  `physics.simulate_setpoint_change` enum all hard-rejected non-R-101
  units. Each one now uses the shared safety registry — adding a new
  setpoint-capable variable is a single dict entry.
- MockBackend used to plan every tool call against `R-101 / temperature`.
  It now reads `selected_unit_id` and `selected_graph_variable` from the
  APP_SELECTED_CONTEXT block, respects "do not apply" / simulate-only
  phrasing, and picks the unit's first backend-applicable variable when
  the user is ambiguous.
- Generate Demo Flowsheet used to do a one-shot LLM JSON call with a
  bolted-on Python Bob-MCP validate at the end. It is now a real agentic
  loop with three tools (schema-fetch + validate + submit) — Gemini
  drives the MCP calls and can self-correct from validation errors.

Run the red-team corpus:

```bash
python -m backend.red_team                       # summary
python -m backend.red_team --format json         # full per-prompt JSON
python -m backend.red_team --format csv -o rt.csv
```

Start MCP servers over stdio when `mcp` is installed:

```bash
python -m physics_mcp.server serve
python -m plant_control_mcp.server serve
```

## Lobster Trap binary

Go is not installed on the local dev box, so the Go inspector extension
(`lobstertrap/upstream/internal/inspector/process_safety.go`) is shipped with
unit tests but no compiled artifact. To build and verify:

```bash
cd lobstertrap/upstream
go test ./...
go build -o lobstertrap .
./lobstertrap inspect --policy ../policies/process_safety.yaml \
    "tool_call:plant_control.apply_setpoint arguments:{\"unit_id\":\"R-101\",\"variable\":\"temperature\",\"target_value\":420}"
```
