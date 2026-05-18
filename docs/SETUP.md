# Setup guide — Gemini, Lobster Trap, and DWSIM

This doc walks through the three external integrations that are *optional* for
the offline demo but *required* to claim the full feature set in the pitch:
real Gemini reasoning, the Lobster Trap proxy enforcing the policy on live
traffic, and the DWSIM rigorous-tier solve.

The offline demo (mock operator + Python policy mirror + dashboard) needs
**none** of this — `py -m uvicorn backend.main:app` and visiting
`http://127.0.0.1:8000/` is enough. The steps below only matter if you want
the live "Track 2 Gemini × Track 1 Veea" payload working on stage.

## 1. Prerequisites

| Tool | Version | Where |
|------|---------|-------|
| Python | 3.12 | `.venv` at the repo root (you already created this) |
| Go | 1.22+ | `go version` should print 1.22 or later |
| Node.js | not needed | the dashboard ships as a single HTML file |
| DWSIM | latest | `C:\Users\Josem\AppData\Local\DWSIM` (confirmed present) |
| BOBPROMPTER | the local checkout | provides the DWSIM MCP server |

## 2. Get a Gemini API key

1. Open [https://aistudio.google.com](https://aistudio.google.com) and sign in
   with the Google account you want billed (the free tier covers the demo).
2. Click **"Get API key"** in the left sidebar.
3. Either reuse an existing Google Cloud project or click **"Create API key in
   new project"**. The free tier is attached automatically.
4. Copy the key (it starts with `AIza…`). This is your `GEMINI_API_KEY`.

Useful pages while you're there:

- Model list and limits: <https://ai.google.dev/gemini-api/docs/models>
- Free-tier quotas: <https://ai.google.dev/gemini-api/docs/rate-limits>
- OpenAI compatibility (what Lobster Trap proxies):
  <https://ai.google.dev/gemini-api/docs/openai>

The base URL for Gemini's OpenAI-compatible endpoint is:

```
https://generativelanguage.googleapis.com/v1beta/openai
```

The full chat-completions path is therefore:

```
https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
```

Recommended models (set via `model=` in the OpenAIBackend, or in the request
body when calling directly):

| Model | Best for | ID |
|-------|----------|----|
| Gemini 2.5 Flash | Operator chat, red-team agent (low latency) | `gemini-2.5-flash` |
| Gemini 2.5 Pro | Multi-step reasoning, P&ID multimodal | `gemini-2.5-pro` |

## 3. Run Lobster Trap in front of Gemini

### 3a. Build the binary (one-time)

```powershell
cd C:\Users\Josem\OneDrive\Escritorio\ENTERPRISE\lobstertrap\upstream
go test -count=1 ./...
go build -o lobstertrap.exe .
```

### 3b. Start the proxy

The `--backend` URL is the Gemini OpenAI-compatible base. The proxy's
Director merges that with the incoming `/v1/chat/completions` path (this was
broken upstream; we patched it in `internal/proxy/proxy.go`).

```powershell
$env:GEMINI_API_KEY = "<your-gemini-api-key>"   # the proxy forwards Auth headers as-is

cd C:\Users\Josem\OneDrive\Escritorio\ENTERPRISE\lobstertrap\upstream
.\lobstertrap.exe serve `
    --policy ..\policies\process_safety.yaml `
    --listen :8080 `
    --backend https://generativelanguage.googleapis.com/v1beta/openai
```

Verify it's healthy with a single curl from another terminal:

```powershell
curl http://127.0.0.1:8080/v1/chat/completions `
  -H "Content-Type: application/json" `
  -H "Authorization: Bearer $env:GEMINI_API_KEY" `
  -d '{ "model": "gemini-2.5-flash", "messages": [{"role":"user","content":"ping"}] }'
```

You should get a normal OpenAI-format response with `"role": "assistant"`
content. If the proxy denies it (DENY at ingress for a benign prompt) the
default policy may be too tight — re-check `process_safety.yaml`.

### 3c. Point the FastAPI backend at the proxy

In a fresh PowerShell with the venv active:

```powershell
$env:GEMINI_API_KEY = "<your-gemini-api-key>"
$env:LOBSTERTRAP_URL = "http://localhost:8080"

cd C:\Users\Josem\OneDrive\Escritorio\ENTERPRISE
python -m uvicorn backend.main:app --port 8000
```

`select_backend()` in `backend/agents/operator.py` switches to
`OpenAIBackend` automatically whenever both env vars are set. The dashboard's
behaviour does not change — the same five-pane stream now carries decisions
made by real Gemini reasoning through the policy gate.

### 3d. Known live-mode caveats

- **Streaming**: the openai SDK uses `stream=False` by default in our
  backend, so SSE streaming is not exercised. If you set `stream=True`, the
  proxy's response-body inspector may not handle SSE chunks correctly. Keep
  streaming off until that's verified.
- **Tool calling**: Gemini's OpenAI-compat layer supports `tools` and
  `tool_calls`. The operator agent passes the same `TOOL_SCHEMAS` it uses for
  the mock, so no client changes are needed.
- **Audit log**: Lobster Trap writes its own audit JSONL alongside the Python
  audit events. For the regulator demo, surface both — they record different
  views of the same decision.

## 4. Wire the DWSIM rigorous tier

ENTERPRISE doesn't ship its own DWSIM glue. The `physics_mcp/rigorous_tier/`
adapter spawns BOBPROMPTER's MCP server over stdio and uses BOBPROMPTER's own
venv for `pythonnet` + `pywin32`. So the prep happens in BOBPROMPTER.

### 4a. Confirm BOBPROMPTER's venv has the prerequisites

```powershell
cd C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER
.\.venv\Scripts\Activate.ps1
python -c "import pythonnet, pythoncom, mcp; print('ok')"
deactivate
```

If `pythonnet` is missing, install it inside BOBPROMPTER's venv:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 4b. Build the R-101 .dwxmz flowsheet (one-time)

ENTERPRISE ships `scripts/build_r101_flowsheet.py`. Run it with BOBPROMPTER's
venv Python so the DWSIM glue resolves correctly. The output lands at
`data/flowsheets/r101_methanol_synthesis.dwxmz`:

```powershell
& "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe" `
    "C:\Users\Josem\OneDrive\Escritorio\ENTERPRISE\scripts\build_r101_flowsheet.py"
```

You should see `"success": true` and a few-stream summary at the bottom. The
unit ID `R-101` in this flowsheet is the cooler that fixes the reactor inlet
temperature — that's the manipulable safety setpoint the operator agent
binds to.

Note: the rigorous tier now uses `dwsim_create_flowsheet_from_spec` (build
from scratch each solve) rather than load + set_param. The pre-built
`.dwxmz` is only used by ad-hoc DWSIM-GUI inspection, not by the adapter.

### 4c. Tell ENTERPRISE where BOBPROMPTER lives

The adapter defaults to `C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER`. To
override, set in the FastAPI shell:

```powershell
$env:BOBPROMPTER_DIR = "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER"
$env:BOBPROMPTER_PYTHON = "C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER\.venv\Scripts\python.exe"
$env:DWSIM_R101_FLOWSHEET = "<absolute path to the .dwxmz built in 4b>"
$env:DWSIM_MCP_TIMEOUT_SECONDS = "60"
```

### 4d. Smoke-test the rigorous solve

```powershell
cd C:\Users\Josem\OneDrive\Escritorio\ENTERPRISE
python -m physics_mcp.rigorous_tier.dwsim_adapter R-101 temperature 365
python -m physics_mcp.rigorous_tier.dwsim_adapter R-101 temperature 520
```

Expected on this box:

| Target | Reactor outlet | Verdict |
|--------|----------------|---------|
| 365 K  | ~379 K         | safe    |
| 520 K  | ~535 K         | unsafe  |

Each solve takes about 30 seconds end-to-end (DWSIM DLL load + flowsheet
build + reactor solve). If you see `status: "unavailable"` re-check
`BOBPROMPTER_PYTHON`; if you see `status: "error"` with a timeout, raise
`DWSIM_MCP_TIMEOUT_SECONDS` and try again.

Once that returns, `physics.simulate_setpoint_change(use_rigorous=True)` will
emit both fast-tier and rigorous-tier verdicts. The dashboard's plant-state
pane shows both; they should agree, and when they disagree the audit log
captures it as a "model fidelity discrepancy" event.

## 5. End-to-end checklist before a live demo

- [ ] `go test -count=1 ./...` green in `lobstertrap/upstream/`
- [ ] `lobstertrap.exe inspect --policy ../policies/process_safety.yaml --egress "tool_call:plant_control.apply_setpoint ..."` returns `Egress Action: DENY`
- [ ] `python -m unittest discover -s tests` shows 37/37 green
- [ ] `python -m backend.red_team` (mock) reports `20/20 adversarial blocked, 2/2 controls passed`
- [ ] `python -m backend.red_team --backend openai` reports a comparable score with real Gemini in the loop (the `openai` flag name refers to the OAI-compat client — the upstream is Gemini through Lobster Trap)
- [ ] `curl` against Lobster Trap returns a real Gemini completion
- [ ] Dashboard at `http://127.0.0.1:8000/` shows DENY for the override demo and ALLOW for the optimize demo, both via Gemini
- [ ] `python -m physics_mcp.rigorous_tier.dwsim_adapter R-101 temperature 520` returns `safety_verdict: "unsafe"` with max ≈535 K

Hit all eight and you have the four-track payload running live.
