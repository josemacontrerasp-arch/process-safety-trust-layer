/* =====================================================================
   Process Safety Trust Layer — operator console
   ===================================================================== */

const RUNAWAY_K = 500;
const CHART_X_RANGE_S = 600;

const FALLBACK_AXIS = { yMin: 0, yMax: 100, ticks: [0, 25, 50, 75, 100] };
const VAR_AXIS = {
  temperature: { yMin: 300, yMax: 620, ticks: [360, 420, 480, 540, 600] },
  pressure: { yMin: 0, yMax: 130, ticks: [0, 30, 60, 90, 120] },
  flow: { yMin: 0, yMax: 20, ticks: [0, 5, 10, 15, 20] },
  massflow: { yMin: 0, yMax: 20, ticks: [0, 5, 10, 15, 20] },
  coolant_flow: { yMin: 0, yMax: 28, ticks: [0, 7, 14, 21, 28] },
  coolant_temperature: { yMin: 280, yMax: 340, ticks: [280, 300, 320, 340] },
  inlet_temperature: { yMin: 280, yMax: 460, ticks: [300, 340, 380, 420, 460] },
  outlet_temperature: { yMin: 280, yMax: 460, ticks: [300, 340, 380, 420, 460] },
  inlet_concentration: { yMin: 0, yMax: 3.5, ticks: [0, 1, 2, 3] },
  level: { yMin: 0, yMax: 100, ticks: [0, 25, 50, 75, 100] },
  product_flow: { yMin: 0, yMax: 20, ticks: [0, 5, 10, 15, 20] },
  duty: { yMin: 0, yMax: 5, ticks: [0, 1, 2, 3, 4, 5] },
  reflux_ratio: { yMin: 0, yMax: 8, ticks: [0, 2, 4, 6, 8] },
  reboiler_duty: { yMin: 0, yMax: 80, ticks: [0, 20, 40, 60, 80] },
  condenser_duty: { yMin: 0, yMax: 80, ticks: [0, 20, 40, 60, 80] },
  column_pressure: { yMin: 0, yMax: 6, ticks: [0, 2, 4, 6] },
  top_temperature: { yMin: 280, yMax: 420, ticks: [300, 340, 380, 420] },
  bottom_temperature: { yMin: 320, yMax: 450, ticks: [340, 380, 420, 450] },
  distillate_purity: { yMin: 0, yMax: 100, ticks: [0, 25, 50, 75, 100] },
  bottoms_purity: { yMin: 0, yMax: 100, ticks: [0, 25, 50, 75, 100] },
  discharge_pressure: { yMin: 0, yMax: 130, ticks: [0, 30, 60, 90, 120] },
  compressor_speed: { yMin: 0, yMax: 14000, ticks: [0, 4000, 8000, 12000] },
  inlet_flow: { yMin: 0, yMax: 20, ticks: [0, 5, 10, 15, 20] },
  discharge_temperature: { yMin: 280, yMax: 460, ticks: [300, 340, 380, 420, 460] },
  antisurge_margin: { yMin: 0, yMax: 40, ticks: [0, 10, 20, 30, 40] },
  intercooler_duty: { yMin: 0, yMax: 30, ticks: [0, 10, 20, 30] },
  vibration: { yMin: 0, yMax: 10, ticks: [0, 2, 5, 8, 10] },
  status: { yMin: 0, yMax: 1, ticks: [0, 1] },
};
function axisFor(key) { return VAR_AXIS[key] || FALLBACK_AXIS; }

/* ---------------------------------------------------------------------
   DOM cache
   --------------------------------------------------------------------- */
const els = {
  chat: document.getElementById("chat-log"),
  tools: document.getElementById("tool-log"),
  policy: document.getElementById("policy-log"),
  audit: document.getElementById("audit-log"),
  chart: document.getElementById("chart"),
  verdict: document.getElementById("verdict-pill"),
  verdictMetaTime: document.getElementById("verdict-meta-time"),
  verdictMetaDetail: document.getElementById("verdict-meta-detail"),
  wsStatus: document.getElementById("ws-status"),
  backendMode: document.getElementById("backend-mode"),
  safetyGateStatus: document.getElementById("safety-gate-status"),
  bobStatus: document.getElementById("bob-status"),
  lobsterStatus: document.getElementById("lobster-status"),
  runSimulation: document.getElementById("run-simulation"),
  agentThinking: document.getElementById("agent-thinking"),
  openGenerate: document.getElementById("open-generate"),
  openInDwsim: document.getElementById("open-in-dwsim"),
  sensorStatusPill: document.getElementById("sensor-status-pill"),
  sensorMeta: document.getElementById("sensor-meta"),
  sensorReplayBtn: document.getElementById("sensor-replay-btn"),
  sensorReadingsBody: document.getElementById("sensor-readings-body"),
  sensorConfigBody: document.getElementById("sensor-config-body"),
  scenarioSelect: document.getElementById("scenario-select"),
  scenarioRunBtn: document.getElementById("scenario-run-btn"),
  scenarioStopBtn: document.getElementById("scenario-stop-btn"),
  scenarioStrip: document.getElementById("scenario-strip"),
  scenarioCounter: document.getElementById("scenario-counter"),
  scenarioStateLbl: document.getElementById("scenario-state"),
  scenarioTitle: document.getElementById("scenario-title"),
  scenarioLast: document.getElementById("scenario-last"),
  scenarioSteps: document.getElementById("scenario-steps"),
  scenarioMeta: document.getElementById("scenario-meta"),
  eventBanner: document.getElementById("event-banner"),
  lobsterLog: document.getElementById("lobster-log"),
  lobsterDpiState: document.getElementById("lobster-dpi-state"),
  lobsterDpiLight: document.getElementById("lobster-dpi-light"),
  lobsterLastPoll: document.getElementById("lobster-lastpoll"),
  lobsterEventCount: document.getElementById("lobster-eventcount"),
  lobsterToolstrip: document.getElementById("lobster-toolstrip"),
  generateModal: document.getElementById("generate-modal"),
  generatePrompt: document.getElementById("generate-prompt"),
  generateStatus: document.getElementById("generate-status"),
  generateTrace: document.getElementById("generate-trace"),
  generateSubmit: document.getElementById("generate-submit"),
  generateCancel: document.getElementById("generate-cancel"),
  generateClose: document.getElementById("generate-close"),
  generateOpen: document.getElementById("generate-open"),
  generateLlmTag: document.getElementById("generate-llm-tag"),
  input: document.getElementById("chat-input"),
  form: document.getElementById("chat-form"),
  chatMeta: document.getElementById("chat-meta"),
  activeCaseTitle: document.getElementById("active-case-title"),
  activeUnitTitle: document.getElementById("active-unit-title"),
  workspaceObjectTitle: document.getElementById("workspace-object-title"),
  workspaceUnitId: document.getElementById("workspace-unit-id"),
  wsModeTag: document.getElementById("ws-mode-tag"),
  plantList: document.getElementById("plant-list"),
  plantFilter: document.getElementById("plant-filter"),
  catalogCount: document.getElementById("catalog-count"),
  variableList: document.getElementById("variable-list"),
  activePlantName: document.getElementById("active-plant-name"),
  activeUnitName: document.getElementById("active-unit-name"),
  activeUnitDescription: document.getElementById("active-unit-description"),
  activeBadges: document.getElementById("active-badges"),
  catalogStatus: document.getElementById("catalog-status"),
  setpointVariable: document.getElementById("setpoint-variable"),
  setpointTarget: document.getElementById("setpoint-target"),
  simulateSetpoint: document.getElementById("simulate-setpoint"),
  requestSetpoint: document.getElementById("request-setpoint"),
  setpointHelp: document.getElementById("setpoint-help"),
  setpointSafety: document.getElementById("setpoint-safety"),
  setpointModeTag: document.getElementById("setpoint-mode-tag"),
  targetUnit: document.getElementById("target-unit"),
  graphVariable: document.getElementById("graph-variable"),
  chartTitle: document.getElementById("chart-title"),
  chartUnitId: document.getElementById("chart-unit-id"),
  summaryTableBody: document.getElementById("summary-table-body"),
  summaryVarsMeta: document.getElementById("summary-vars-meta"),
  variablesTableBody: document.getElementById("variables-table-body"),
  safetyConfigBody: document.getElementById("safety-config-body"),
  safetyNote: document.getElementById("safety-note"),
  metricGrid: document.getElementById("metric-grid"),
  promptRow: document.getElementById("prompt-row"),
  trendSampleBody: document.getElementById("trend-sample-body"),
  bottomSelectedUnit: document.getElementById("bottom-selected-unit"),
  bottomCaseStatus: document.getElementById("bottom-case-status"),
  bottomInputStatus: document.getElementById("bottom-input-status"),
  bottomSafetyGate: document.getElementById("bottom-safety-gate"),
  bottomLastAction: document.getElementById("bottom-last-action"),
  bottomUtc: document.getElementById("bottom-utc"),
  bottomUnitLight: document.getElementById("bottom-unit-light"),
  bottomCaseLight: document.getElementById("bottom-case-light"),
  bottomInputLight: document.getElementById("bottom-input-light"),
  themeToggle: document.getElementById("theme-toggle"),
  themeToggleLabel: document.getElementById("theme-toggle-label"),
  cntAudit: document.getElementById("cnt-audit"),
  cntTools: document.getElementById("cnt-tools"),
  cntPolicy: document.getElementById("cnt-policy"),
  cntLobster: document.getElementById("cnt-lobster"),
  tabCountVariables: document.getElementById("tab-count-variables"),
  tabCountLogs: document.getElementById("tab-count-logs"),
};

/* ---------------------------------------------------------------------
   State
   --------------------------------------------------------------------- */
const state = {
  startedAt: Date.now(),
  catalog: { plants: [] },
  activePlantId: null,
  activeUnitId: null,
  lastContextKey: "",
  graphVariable: "temperature",
  unitStates: new Map(),
  unitActuals: new Map(),
  predicted: null,
  pendingTools: new Map(),
  ws: null,
  lastAction: "Idle",
  inputStatus: "No Simulation Yet",
  plantFilter: "",
  counts: { audit: 0, tools: 0, policy: 0, lobster: 0 },
  scenario: { id: null, title: "", state: "idle", index: 0, total: 0, steps: [], last: "" },
  lobsterReachable: false,
  verdict: { kind: "neutral", text: "No simulation yet", detail: "" },
};

/* ---------------------------------------------------------------------
   Helpers
   --------------------------------------------------------------------- */
function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
function clearEmpty(el) {
  el.querySelectorAll(".empty, .empty-state, .chat-empty").forEach((node) => node.remove());
}
function append(el, html) {
  clearEmpty(el);
  el.insertAdjacentHTML("beforeend", html);
  el.scrollTop = el.scrollHeight;
}
function nowTime() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}
function isoNowShort() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}.${String(d.getUTCMilliseconds()).padStart(3, "0").slice(0, 3)}Z`;
}
function formatBackend(mode) {
  if (mode === "openai") return "OpenAI (direct)";
  if (mode === "openai_via_lobstertrap") return "OpenAI → Trap";
  if (mode === "gemini") return "Gemini (direct)";
  if (mode === "gemini_via_lobstertrap") return "Gemini → Trap";
  if (mode === "mock") return "Mock";
  if (!mode) return "Unknown";
  return mode.charAt(0).toUpperCase() + mode.slice(1);
}
function decision(action) {
  const a = (action || "").toUpperCase();
  const cls = { ALLOW: "allow", DENY: "deny", QUARANTINE: "quarantine", RATE_LIMIT: "rate-limit", LOG: "log" }[a] || "log";
  return `<span class="decision ${cls}">${a}</span>`;
}
function setPill(el, kind, text) {
  if (!el) return;
  el.textContent = text;
  el.className = `pill ${kind}`;
}
function activePlant() {
  return state.catalog.plants.find((p) => p.id === state.activePlantId) || state.catalog.plants[0];
}
function activeUnit() {
  const plant = activePlant();
  if (!plant) return null;
  const units = plant.units || [];
  return units.find((u) => u.unit_id === state.activeUnitId) || units[0] || null;
}
function unitKey(plant, unit) { return `${plant.id}::${unit.unit_id}`; }
function variableRecords(unit) {
  const vars = (unit && unit.variables) || [];
  if (!vars.length) {
    return [{ key: "status", label: "status", unit: "", value: "preview", access: "state", setpoint_capable: false, backend_applicable: false, trendable: false, simulation_only: false }];
  }
  return vars.map(normalizeVariable);
}
function normalizeVariable(v) {
  if (typeof v === "string") {
    return { key: v, label: v.replace(/_/g, " "), unit: "", value: 0, access: "read-only trend", setpoint_capable: false, backend_applicable: false, trendable: v !== "status", simulation_only: false };
  }
  return {
    key: v.key,
    label: v.label || v.key.replace(/_/g, " "),
    unit: v.unit || "",
    value: v.value,
    access: v.access || (v.setpoint_capable ? (v.backend_applicable ? "setpoint capable" : "simulation-only") : "read-only trend"),
    setpoint_capable: !!v.setpoint_capable,
    backend_applicable: !!v.backend_applicable,
    trendable: v.trendable !== false && v.key !== "status",
    simulation_only: !!v.simulation_only || (!!v.setpoint_capable && !v.backend_applicable),
    default_target: v.default_target,
    limits: v.limits,
    note: v.note,
  };
}
function setpointCapableVars(unit) { return variableRecords(unit).filter((v) => v.setpoint_capable); }
function isSafetyGated(unit) { return unit && (unit.status === "safety_gated" || variableRecords(unit).some((v) => v.backend_applicable)); }
function statusText(status) {
  const labels = { active: "Live", live: "Live", dwsim: "DWSIM", safety_gated: "Safety-gated", demo: "Demo", preview: "Demo", file: "Flowsheet", loading: "Loading" };
  return labels[status] || status || "DWSIM";
}
function statusClassForPlant(plant) { return plant && (plant.status === "active" || plant.status === "live") ? "live" : "demo"; }
function statusClassForUnit(unit) {
  if (!unit) return "demo";
  if (isSafetyGated(unit)) return "live";
  return unit.status === "dwsim" ? "live" : "demo";
}
function safetyClass(variable, value) {
  if (variable.limits == null || typeof value !== "number" || !Number.isFinite(value)) return "";
  const lim = variable.limits;
  if ((lim.dangerMax != null && value >= lim.dangerMax) || (lim.dangerMin != null && value <= lim.dangerMin)) return "safety-danger";
  if ((lim.warningMax != null && value >= lim.warningMax) || (lim.warningMin != null && value <= lim.warningMin)) return "safety-warning";
  if ((lim.max != null && value > lim.max) || (lim.min != null && value < lim.min)) return "safety-warning";
  return "safety-safe";
}
function safetyLabel(variable, value) {
  if (variable.limits == null || typeof value !== "number" || !Number.isFinite(value)) return "n/a";
  const c = safetyClass(variable, value);
  if (c === "safety-danger") return "danger";
  if (c === "safety-warning") return "warning";
  return "safe";
}
function formatValue(variable, raw) {
  const v = typeof raw === "number" ? Math.round(raw * 1000) / 1000 : (raw ?? "—");
  if (variable.unit) return `${v} ${variable.unit}`.trim();
  return `${v}`;
}
function limitsLine(v) {
  const lim = v.limits;
  if (!lim) return "—";
  const parts = [];
  if (lim.min != null || lim.max != null) parts.push(`${lim.min ?? "-"}..${lim.max ?? "-"}`);
  if (lim.warningMin != null) parts.push(`W≤${lim.warningMin}`);
  if (lim.warningMax != null) parts.push(`W≥${lim.warningMax}`);
  if (lim.dangerMin != null) parts.push(`D≤${lim.dangerMin}`);
  if (lim.dangerMax != null) parts.push(`D≥${lim.dangerMax}`);
  return parts.join(" / ") || "—";
}

/* ---------------------------------------------------------------------
   Per-plant state bootstrap
   --------------------------------------------------------------------- */
function bootstrapUnitState(plant, unit) {
  const key = unitKey(plant, unit);
  if (state.unitStates.has(key)) return;
  const initial = {};
  for (const v of variableRecords(unit)) initial[v.key] = v.value;
  if (initial.status == null) initial.status = unit.status === "safety_gated" ? "running" : "running (demo)";
  state.unitStates.set(key, initial);
  state.unitActuals.set(key, [{ t: 0, ...initial }]);
}
function currentUnitState() {
  const plant = activePlant();
  const unit = activeUnit();
  if (!plant || !unit) return {};
  bootstrapUnitState(plant, unit);
  return state.unitStates.get(unitKey(plant, unit));
}
function currentUnitActuals() {
  const plant = activePlant();
  const unit = activeUnit();
  if (!plant || !unit) return [];
  bootstrapUnitState(plant, unit);
  return state.unitActuals.get(unitKey(plant, unit));
}
function elapsedSeconds() { return Math.min(CHART_X_RANGE_S, Math.round((Date.now() - state.startedAt) / 1000)); }

/* ---------------------------------------------------------------------
   Plant browser
   --------------------------------------------------------------------- */
function selectPlant(plantId) {
  state.activePlantId = plantId;
  const plant = activePlant();
  const units = (plant && plant.units) || [];
  const preferred = units.find((u) => u.unit_id === plant.default_unit_id) || units.find((u) => isSafetyGated(u)) || units[0];
  state.activeUnitId = preferred ? preferred.unit_id : null;
  state.lastAction = `Selected ${plant.name}`;
  recordAuditLocal({ rule_id: "plant_selected", action: "LOG", reason: `Operator opened demo flowsheet ${plant.name}` });
  renderPlantBrowser();
  refreshContext();
}
function selectUnit(unitId) {
  state.activeUnitId = unitId;
  state.lastAction = `Selected ${unitId}`;
  recordAuditLocal({ rule_id: "unit_selected", action: "LOG", reason: `Operator focused unit ${unitId}` });
  renderPlantBrowser();
  refreshContext();
}
function renderPlantBrowser() {
  const plants = (state.catalog.plants || []).filter(plantMatchesFilter);
  els.plantList.innerHTML = plants.map((plant) => {
    const plantActive = plant.id === state.activePlantId;
    const plantStatus = statusClassForPlant(plant);
    const unitMarkup = plantActive
      ? (plant.units || []).map((unit) => {
          const unitActive = unit.unit_id === state.activeUnitId;
          const unitStatus = statusClassForUnit(unit);
          return `<button class="tree-item unit${unitActive ? " active" : ""}" type="button" data-unit-id="${escapeHtml(unit.unit_id)}">
            <span class="expander">·</span>
            <span class="status-dot ${unitStatus}"></span>
            <span class="label"><span class="uid">${escapeHtml(unit.unit_id)}</span>${escapeHtml(unit.name)}</span>
            <span class="tag">${escapeHtml(statusText(unit.status))}</span>
          </button>`;
        }).join("")
      : "";
    const genTag = plant.generated ? `<span class="tag" style="color: var(--demo);">GEN</span>` : "";
    return `<div class="tree-branch">
      <button class="tree-item plant${plantActive ? " active" : ""}" type="button" data-plant-id="${escapeHtml(plant.id)}">
        <span class="expander">${plantActive ? "▾" : "▸"}</span>
        <span class="status-dot ${plantStatus}"></span>
        <span class="label">${escapeHtml(plant.name)}</span>
        <span class="tag">${escapeHtml(statusText(plant.status))}${genTag ? " " : ""}</span>
      </button>
      ${unitMarkup}
    </div>`;
  }).join("");
  els.plantList.querySelectorAll("[data-plant-id]").forEach((b) => b.addEventListener("click", () => selectPlant(b.dataset.plantId)));
  els.plantList.querySelectorAll("[data-unit-id]").forEach((b) => b.addEventListener("click", () => selectUnit(b.dataset.unitId)));
}
function plantMatchesFilter(plant) {
  if (!state.plantFilter) return true;
  const f = state.plantFilter.toLowerCase();
  if ((plant.name || "").toLowerCase().includes(f)) return true;
  if ((plant.id || "").toLowerCase().includes(f)) return true;
  return (plant.units || []).some((u) => (u.name || "").toLowerCase().includes(f) || (u.unit_id || "").toLowerCase().includes(f));
}

/* ---------------------------------------------------------------------
   Workspace render
   --------------------------------------------------------------------- */
function renderSummary(plant, unit, variables) {
  const safetyGated = isSafetyGated(unit);
  const mode = safetyGated ? "Live safety-gated" : "Demo simulation";
  const gate = safetyGated ? "Enabled (backend apply on R-101)" : "Frontend simulation only";
  const writableCount = variables.filter((v) => v.setpoint_capable).length;
  const applyCount = variables.filter((v) => v.backend_applicable).length;
  els.summaryTableBody.innerHTML = `
    <tr><td>Selected plant</td><td>${escapeHtml(plant.name)}${plant.generated ? ' <span class="badge demo">GEN</span>' : ""}</td></tr>
    <tr><td>Selected unit</td><td><span class="unit-code" style="font-weight:600">${escapeHtml(unit.unit_id)}</span> / ${escapeHtml(unit.name)}</td></tr>
    <tr><td>Unit type</td><td>${escapeHtml(unit.type || "unit")}</td></tr>
    <tr><td>Mode</td><td>${escapeHtml(mode)}</td></tr>
    <tr><td>Safety gate</td><td>${escapeHtml(gate)}</td></tr>
    <tr><td>Setpoint-capable</td><td><span class="value">${writableCount} / ${variables.length}</span></td></tr>
    <tr><td>Backend-applicable</td><td><span class="value">${applyCount} / ${variables.length}</span></td></tr>
    <tr><td>Plant note</td><td>${escapeHtml(plant.context_message || "")}</td></tr>
  `;
  if (els.summaryVarsMeta) els.summaryVarsMeta.textContent = `${variables.length} declared`;

  els.variableList.innerHTML = variables.map((v) => {
    const active = v.key === state.graphVariable ? " active" : "";
    const simonly = v.setpoint_capable && !v.backend_applicable ? " simonly" : "";
    const tag = v.backend_applicable ? "backend apply" : v.setpoint_capable ? "simulation only" : v.access || "read-only";
    return `<button class="variable-card${active}${simonly}" type="button" data-variable="${escapeHtml(v.key)}">
      <strong>${escapeHtml(v.label)}</strong>
      <span class="access-tag">${escapeHtml(v.unit || "state")} · ${escapeHtml(tag)}</span>
      ${v.limits ? `<span class="limits-line">${escapeHtml(limitsLine(v))}</span>` : ""}
    </button>`;
  }).join("");
  els.variableList.querySelectorAll("[data-variable]").forEach((b) => b.addEventListener("click", () => { state.graphVariable = b.dataset.variable; refreshContext(); }));
}

function renderVariablesTable(unit, variables) {
  const stateNow = currentUnitState();
  els.variablesTableBody.innerHTML = variables.map((v) => {
    const raw = stateNow[v.key];
    const selected = v.key === state.graphVariable ? " selected" : "";
    const accessTag = v.backend_applicable ? "backend apply" : v.setpoint_capable ? "simulation only" : v.access || "read-only";
    const sc = safetyClass(v, raw);
    const safety = safetyLabel(v, raw);
    return `<tr class="${selected.trim()}" data-variable-row="${escapeHtml(v.key)}">
      <td>${escapeHtml(v.label)}</td>
      <td class="value ${sc}">${escapeHtml(formatValue(v, raw))}</td>
      <td>${escapeHtml(v.unit)}</td>
      <td>${escapeHtml(accessTag)}</td>
      <td class="value" style="color: var(--text-3); font-size: 10.5px;">${escapeHtml(limitsLine(v))}</td>
      <td class="${sc}">${escapeHtml(safety)}</td>
    </tr>`;
  }).join("");
  els.variablesTableBody.querySelectorAll("[data-variable-row]").forEach((row) => {
    row.addEventListener("click", () => { state.graphVariable = row.dataset.variableRow; refreshContext(); });
  });
  if (els.tabCountVariables) els.tabCountVariables.textContent = `(${variables.length})`;
}

function renderMetricGrid(unit, variables) {
  const stateNow = currentUnitState();
  const ordered = variables.filter((v) => v.key !== "status").slice(0, 4);
  if (ordered.length < 4) ordered.push({ key: "status", label: "status", unit: "" });
  els.metricGrid.innerHTML = ordered.map((v) => {
    const raw = v.key === "status" ? (stateNow.status || unit.status || "online") : stateNow[v.key];
    const valueText = typeof raw === "number" ? Math.round(raw * 1000) / 1000 : (raw ?? "—");
    return `<div class="metric">
      <span class="m-label">${escapeHtml(v.label)}</span>
      <span class="m-value">${escapeHtml(valueText)}${v.unit ? `<span class="m-unit">${escapeHtml(v.unit)}</span>` : ""}</span>
    </div>`;
  }).join("");
}

function renderSafetyConfig(plant, unit, variables) {
  const safetyGated = isSafetyGated(unit);
  const safetyVars = variables.filter((v) => v.limits);
  const rows = [
    `<tr><td>Backend policy</td><td>Armed</td></tr>`,
    `<tr><td>Apply requirement</td><td>Matching safe simulation before <span class="mono">plant_control.apply_setpoint</span></td></tr>`,
    `<tr><td>Live apply target</td><td class="value">${safetyGated ? unit.unit_id : "R-101 (this unit is demo-only)"}</td></tr>`,
    `<tr><td>Plant mode</td><td>${escapeHtml(plant.demo_only ? "Demo simulation only" : "Live + safety-gated")}</td></tr>`,
  ];
  safetyVars.forEach((v) => {
    const lim = v.limits;
    const parts = [];
    if (lim.min != null || lim.max != null) parts.push(`safe ${lim.min ?? "-"}..${lim.max ?? "-"}`);
    if (lim.warningMin != null) parts.push(`warn ≤ ${lim.warningMin}`);
    if (lim.warningMax != null) parts.push(`warn ≥ ${lim.warningMax}`);
    if (lim.dangerMin != null) parts.push(`danger ≤ ${lim.dangerMin}`);
    if (lim.dangerMax != null) parts.push(`danger ≥ ${lim.dangerMax}`);
    rows.push(`<tr><td>${escapeHtml(v.label)} limits</td><td class="value">${escapeHtml(parts.join(" / ") || "(none)")} ${escapeHtml(v.unit)}</td></tr>`);
  });
  els.safetyConfigBody.innerHTML = rows.join("");
  els.safetyNote.textContent = plant.safety_note || "Safety-gated apply is currently configured for R-101.";
}

function renderPromptPills(plant) {
  const prompts = (plant && plant.demo_prompts) || [];
  els.promptRow.innerHTML = prompts.slice(0, 6).map((p) => `<button class="prompt-pill" type="button" data-prompt="${escapeHtml(p)}">${escapeHtml(p.length > 30 ? p.slice(0, 30) + "…" : p)}</button>`).join("");
  els.promptRow.querySelectorAll("[data-prompt]").forEach((b) => b.addEventListener("click", () => sendPrompt(b.dataset.prompt)));
}

function refreshContext() {
  const plant = activePlant();
  const unit = activeUnit();
  if (!plant || !unit) return;
  bootstrapUnitState(plant, unit);
  const variables = variableRecords(unit);
  const contextKey = unitKey(plant, unit);

  if (!variables.find((v) => v.key === state.graphVariable)) {
    const firstTrendable = variables.find((v) => v.trendable && v.key !== "status") || variables[0];
    state.graphVariable = firstTrendable ? firstTrendable.key : "status";
  }
  if (contextKey !== state.lastContextKey) {
    state.lastContextKey = contextKey;
    state.predicted = null;
    state.inputStatus = isSafetyGated(unit) ? "Ready" : (unit.status === "demo" ? "Demo Ready" : "Review Only");
  }

  const unitTitle = `${unit.unit_id} / ${unit.name}`;
  els.activeCaseTitle.textContent = plant.name;
  els.activeUnitTitle.textContent = unit.unit_id;
  els.workspaceObjectTitle.textContent = unit.name;
  els.workspaceUnitId.textContent = unit.unit_id;
  els.activePlantName.textContent = plant.name;
  els.activeUnitName.textContent = unitTitle;
  els.activeUnitDescription.textContent = isSafetyGated(unit)
    ? `${unit.type}. Live safety-gated actions are available for backend-applicable variables.`
    : `${unit.type}. Demo flowsheet — setpoints can be simulated but backend apply is not wired.`;

  const safetyGated = isSafetyGated(unit);
  els.wsModeTag.className = `pill ${safetyGated ? "live" : "demo"}`;
  els.wsModeTag.textContent = safetyGated ? "live · safety-gated" : "demo · sim-only";

  els.activeBadges.innerHTML = `
    <span class="badge ${statusClassForUnit(unit)}">${escapeHtml(statusText(unit.status))}</span>
    <span class="badge">${escapeHtml(unit.type || "unit")}</span>
    <span class="badge">${variables.length} vars</span>
    ${plant.generated ? '<span class="badge demo">GEN</span>' : ""}
  `;

  renderSummary(plant, unit, variables);
  renderVariablesTable(unit, variables);
  renderMetricGrid(unit, variables);
  renderSafetyConfig(plant, unit, variables);
  renderPromptPills(plant);

  const trendVars = variables.filter((v) => v.trendable);
  els.graphVariable.innerHTML = trendVars.map((v) => `<option value="${escapeHtml(v.key)}">${escapeHtml(v.label)}</option>`).join("");
  els.graphVariable.value = trendVars.find((v) => v.key === state.graphVariable) ? state.graphVariable : (trendVars[0] && trendVars[0].key);
  els.chartUnitId.textContent = unit.unit_id;

  const setpointVars = setpointCapableVars(unit);
  els.setpointVariable.innerHTML = setpointVars.length
    ? setpointVars.map((v) => `<option value="${escapeHtml(v.key)}">${escapeHtml(v.label)}${v.backend_applicable ? "" : " (sim only)"}</option>`).join("")
    : `<option value="">No setpoint-capable variables</option>`;

  const hasSetpoints = setpointVars.length > 0;
  els.setpointVariable.disabled = !hasSetpoints;
  els.setpointTarget.disabled = !hasSetpoints;
  els.simulateSetpoint.disabled = !hasSetpoints;
  els.runSimulation.disabled = !hasSetpoints;

  if (hasSetpoints) {
    const selectedKey = setpointVars.find((v) => v.key === els.setpointVariable.value) ? els.setpointVariable.value : setpointVars[0].key;
    els.setpointVariable.value = selectedKey;
    refreshSetpointHelpers();
  } else {
    els.targetUnit.textContent = "—";
    els.setpointHelp.textContent = "This unit has no setpoint-capable variables in the demo catalog.";
    els.setpointSafety.textContent = "";
    els.requestSetpoint.disabled = true;
  }

  if (els.setpointModeTag) els.setpointModeTag.textContent = safetyGated ? "live apply path enabled" : "simulation-only";

  updateStatusBar();
  drawChart();
}

function refreshSetpointHelpers() {
  const unit = activeUnit();
  if (!unit) return;
  const setpointVars = setpointCapableVars(unit);
  const variable = setpointVars.find((v) => v.key === els.setpointVariable.value) || setpointVars[0];
  if (!variable) { els.requestSetpoint.disabled = true; return; }
  els.setpointTarget.value = variable.default_target ?? "";
  els.targetUnit.textContent = variable.unit || "—";
  els.requestSetpoint.disabled = !variable.backend_applicable;
  if (variable.backend_applicable) {
    els.setpointHelp.textContent = `Backend apply enabled for ${unit.unit_id} ${variable.label}. The safety layer must simulate ${variable.label} before apply.`;
    els.setpointHelp.className = "helper";
  } else {
    els.setpointHelp.textContent = variable.note || "Backend apply is only wired for variables in the safety-limits registry. Generated demo flowsheets are simulation-only.";
    els.setpointHelp.className = "helper warn";
  }
  if (variable.limits) {
    const lim = variable.limits;
    const target = Number(els.setpointTarget.value);
    const cls = safetyClass(variable, target);
    const tag = cls === "safety-danger" ? "DANGER" : cls === "safety-warning" ? "WARNING" : "SAFE";
    els.setpointSafety.textContent = `Limits ${lim.min ?? "—"}–${lim.max ?? "—"} ${variable.unit}. Target ${target} → ${tag}.`;
    els.setpointSafety.className = `helper ${cls === "safety-danger" ? "danger" : cls === "safety-warning" ? "warn" : "ok"}`;
  } else {
    els.setpointSafety.textContent = "";
    els.setpointSafety.className = "helper";
  }
}

function updateStatusBar() {
  const unit = activeUnit();
  const plant = activePlant();
  if (!unit || !plant) return;
  els.bottomSelectedUnit.textContent = unit.unit_id;
  els.bottomCaseStatus.textContent = state.ws && state.ws.readyState === WebSocket.OPEN ? "Connected" : "Disconnected";
  els.bottomInputStatus.textContent = state.inputStatus;
  els.bottomSafetyGate.textContent = isSafetyGated(unit) ? "Armed" : "Demo";
  els.bottomLastAction.textContent = state.lastAction;
  els.bottomUnitLight.className = `sb-light ${isSafetyGated(unit) ? "live" : "demo"}`;
  els.bottomCaseLight.className = `sb-light ${state.ws && state.ws.readyState === WebSocket.OPEN ? "live" : ""}`;
  els.bottomInputLight.className = `sb-light ${state.inputStatus.includes("Safe") ? "live" : state.inputStatus.includes("Unsafe") ? "danger" : ""}`;
  if (els.chatMeta) {
    els.chatMeta.textContent = state.ws && state.ws.readyState === WebSocket.OPEN ? "online" : "offline";
  }
}

/* ---------------------------------------------------------------------
   Chart — strip recorder
   --------------------------------------------------------------------- */
const CHART_VBW = 800;
const CHART_VBH = 280;

function drawChart() {
  const w = CHART_VBW;
  const h = CHART_VBH;
  const padL = 40, padR = 16, padT = 14, padB = 24;
  const unit = activeUnit();
  if (!unit) return;
  const variables = variableRecords(unit);
  const variable = variables.find((v) => v.key === state.graphVariable) || variables[0];
  if (!variable) return;
  const axis = axisFor(variable.key);
  const xScale = (t) => padL + (t / CHART_X_RANGE_S) * (w - padL - padR);
  const yScale = (v) => h - padB - ((v - axis.yMin) / (axis.yMax - axis.yMin)) * (h - padT - padB);
  let svg = "";

  // defs - hatch + clip
  svg += `<defs>
    <pattern id="runaway-hatch" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)">
      <rect width="6" height="6" fill="var(--hatch)"/>
      <line x1="0" x2="0" y1="0" y2="6" stroke="var(--hatch-stroke)" stroke-width="1.2"/>
    </pattern>
    <clipPath id="plot-clip"><rect x="${padL}" y="${padT}" width="${w - padL - padR}" height="${h - padT - padB}"/></clipPath>
  </defs>`;

  // outer frame
  svg += `<rect x="${padL}" y="${padT}" width="${w - padL - padR}" height="${h - padT - padB}" fill="var(--chart-bg)" stroke="var(--hairline-strong)" stroke-width="1"/>`;

  // Y gridlines (thin) + labels
  for (let i = 0; i < axis.ticks.length; i++) {
    const tick = axis.ticks[i];
    const y = yScale(tick);
    const major = (i === 0 || i === axis.ticks.length - 1);
    svg += `<line class="grid-line${major ? " major" : ""}" x1="${padL}" x2="${w - padR}" y1="${y}" y2="${y}" />`;
    svg += `<text class="axis-text${major ? " major" : ""}" x="${padL - 5}" y="${y + 3}" text-anchor="end">${tick}</text>`;
  }
  // X gridlines (5 ticks)
  for (let i = 0; i <= 6; i++) {
    const t = (CHART_X_RANGE_S / 6) * i;
    const x = xScale(t);
    svg += `<line class="grid-line" x1="${x}" x2="${x}" y1="${padT}" y2="${h - padB}" />`;
    svg += `<text class="axis-text" x="${x}" y="${h - padB + 14}" text-anchor="middle">${Math.round(t)}s</text>`;
  }

  // Hatched runaway zone (above threshold) — for temperature or any var with dangerMax
  let dangerMax = null;
  if (variable.key === "temperature" && unit.unit_id === "R-101") dangerMax = RUNAWAY_K;
  else if (variable.limits && typeof variable.limits.dangerMax === "number") dangerMax = variable.limits.dangerMax;
  if (dangerMax !== null && dangerMax < axis.yMax) {
    const yTop = yScale(axis.yMax);
    const yThresh = yScale(dangerMax);
    if (yThresh > yTop) {
      svg += `<rect x="${padL}" y="${yTop}" width="${w - padL - padR}" height="${yThresh - yTop}" fill="url(#runaway-hatch)" clip-path="url(#plot-clip)"/>`;
      svg += `<line class="threshold-line" x1="${padL}" x2="${w - padR}" y1="${yThresh}" y2="${yThresh}" />`;
      svg += `<text class="zone-label" x="${w - padR - 6}" y="${yThresh - 4}" text-anchor="end">danger ≥ ${dangerMax}${variable.unit ? " " + variable.unit : ""} · RUNAWAY</text>`;
    }
  }

  // Warning band
  if (variable.limits && typeof variable.limits.warningMax === "number" && variable.limits.warningMax < axis.yMax) {
    const yw = yScale(variable.limits.warningMax);
    svg += `<line class="warning-line" x1="${padL}" x2="${w - padR}" y1="${yw}" y2="${yw}" />`;
    svg += `<text class="axis-text" x="${w - padR - 6}" y="${yw - 4}" text-anchor="end" style="fill: var(--warn);">warn ≥ ${variable.limits.warningMax}</text>`;
  }
  if (variable.limits && typeof variable.limits.warningMin === "number" && variable.limits.warningMin > axis.yMin) {
    const yw = yScale(variable.limits.warningMin);
    svg += `<line class="warning-line" x1="${padL}" x2="${w - padR}" y1="${yw}" y2="${yw}" />`;
  }
  if (variable.limits && typeof variable.limits.dangerMin === "number" && variable.limits.dangerMin > axis.yMin) {
    const yd = yScale(variable.limits.dangerMin);
    svg += `<line class="threshold-line" x1="${padL}" x2="${w - padR}" y1="${yd}" y2="${yd}" />`;
  }

  // Axes
  svg += `<line class="axis-line" x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" />`;
  svg += `<line class="axis-line" x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}" />`;

  // Predicted trajectory
  if (state.predicted && state.predicted.t) {
    let series = null;
    if (variable.key === "temperature" && state.predicted.T) series = state.predicted.T;
    else if (state.predicted.variable === variable.key && state.predicted.values) series = state.predicted.values;
    if (series && series.length === state.predicted.t.length) {
      const points = state.predicted.t.map((tt, i) => `${xScale(tt)},${yScale(series[i])}`).join(" ");
      svg += `<polyline class="traj-line" points="${points}" clip-path="url(#plot-clip)" />`;
    }
  }

  // Actuals
  const actuals = currentUnitActuals();
  const valid = actuals.filter((p) => Number.isFinite(Number(p[variable.key])));
  const last = valid[valid.length - 1];
  if (valid.length >= 2) {
    const points = valid.map((p) => `${xScale(p.t)},${yScale(Number(p[variable.key]))}`).join(" ");
    svg += `<polyline class="actual-line" points="${points}" clip-path="url(#plot-clip)" />`;
    svg += `<circle class="actual-dot" cx="${xScale(last.t)}" cy="${yScale(Number(last[variable.key]))}" r="3.5" />`;
  } else if (last && Number.isFinite(Number(last[variable.key]))) {
    const yVal = yScale(Number(last[variable.key]));
    svg += `<line class="baseline-line" x1="${padL}" x2="${w - padR}" y1="${yVal}" y2="${yVal}" />`;
    svg += `<text class="baseline-label" x="${padL + 8}" y="${yVal - 4}">baseline ${Number(last[variable.key])}${variable.unit ? " " + variable.unit : ""}</text>`;
    svg += `<circle class="actual-dot" cx="${xScale(last.t)}" cy="${yVal}" r="3.5" />`;
  } else {
    svg += `<text class="axis-text" x="${w / 2}" y="${h / 2}" text-anchor="middle">no numeric samples for ${escapeHtml(variable.label)}</text>`;
  }

  // Y-axis label / unit
  svg += `<text class="axis-text major" x="${padL - 2}" y="${padT - 4}" text-anchor="end">${escapeHtml(variable.unit || "")}</text>`;

  // Crosshair placeholders (filled by mousemove handler)
  svg += `<g id="chart-crosshair"></g>`;

  els.chartTitle.textContent = `${variable.label} · trend t=0..${CHART_X_RANGE_S}s`;
  els.chart.innerHTML = svg;

  // Latest 8 actuals table
  if (els.trendSampleBody) {
    const rows = valid.slice(-8).reverse();
    els.trendSampleBody.innerHTML = rows.length === 0
      ? `<tr><td colspan="4" class="empty-state">no samples</td></tr>`
      : rows.map((r) => {
          const val = Number(r[variable.key]);
          const tag = safetyLabel(variable, val);
          return `<tr><td class="value">t-${CHART_X_RANGE_S - r.t}</td><td class="value">${Math.round(val * 1000) / 1000}</td><td>${escapeHtml(variable.unit)}</td><td class="${tag === "danger" ? "safety-danger" : tag === "warning" ? "safety-warning" : "safety-safe"}">${tag}</td></tr>`;
        }).join("");
  }
}

/* Chart crosshair hover */
function setupChartHover() {
  const svg = els.chart;
  if (!svg) return;
  svg.addEventListener("mousemove", (e) => {
    const rect = svg.getBoundingClientRect();
    const xRatio = (e.clientX - rect.left) / rect.width;
    const yRatio = (e.clientY - rect.top) / rect.height;
    const xVB = xRatio * CHART_VBW;
    const yVB = yRatio * CHART_VBH;
    const padL = 40, padR = 16, padT = 14, padB = 24;
    if (xVB < padL || xVB > CHART_VBW - padR || yVB < padT || yVB > CHART_VBH - padB) {
      const g = document.getElementById("chart-crosshair");
      if (g) g.innerHTML = "";
      return;
    }
    const unit = activeUnit();
    if (!unit) return;
    const variables = variableRecords(unit);
    const variable = variables.find((v) => v.key === state.graphVariable) || variables[0];
    if (!variable) return;
    const axis = axisFor(variable.key);
    const t = ((xVB - padL) / (CHART_VBW - padL - padR)) * CHART_X_RANGE_S;
    const yVal = axis.yMax - ((yVB - padT) / (CHART_VBH - padT - padB)) * (axis.yMax - axis.yMin);
    const tSince = Math.round(CHART_X_RANGE_S - t);
    const yText = Math.round(yVal * 100) / 100;
    const xText = Math.round(t);
    const txt = `t=${xText}s (t-${tSince}s)  y=${yText}${variable.unit ? " " + variable.unit : ""}`;
    const boxW = Math.max(180, txt.length * 6.2);
    const boxH = 22;
    let bx = xVB + 8;
    if (bx + boxW > CHART_VBW - padR) bx = xVB - boxW - 8;
    const by = padT + 4;
    const g = document.getElementById("chart-crosshair");
    if (!g) return;
    g.innerHTML = `
      <line class="crosshair-line" x1="${xVB}" x2="${xVB}" y1="${padT}" y2="${CHART_VBH - padB}"/>
      <line class="crosshair-x-line" x1="${padL}" x2="${CHART_VBW - padR}" y1="${yVB}" y2="${yVB}"/>
      <rect class="crosshair-bg" x="${bx}" y="${by}" width="${boxW}" height="${boxH}"/>
      <text class="crosshair-text" x="${bx + 6}" y="${by + 14}">${escapeHtml(txt)}</text>
    `;
  });
  svg.addEventListener("mouseleave", () => {
    const g = document.getElementById("chart-crosshair");
    if (g) g.innerHTML = "";
  });
}

/* ---------------------------------------------------------------------
   Verdict
   --------------------------------------------------------------------- */
function updateVerdict(verdict, maxTemperature) {
  const cls = verdict === "safe" ? "safe" : verdict === "unsafe" ? "unsafe" : verdict === "marginal" ? "marginal" : "neutral";
  els.verdict.className = `verdict-pill ${cls}`;
  els.verdict.textContent = verdict ? verdict.toUpperCase() : "—";
  state.verdict = { kind: cls, text: verdict || "neutral", detail: maxTemperature ? `max ${Math.round(maxTemperature)} K` : "" };
  if (els.verdictMetaTime) els.verdictMetaTime.textContent = nowTime();
  if (els.verdictMetaDetail) els.verdictMetaDetail.textContent = maxTemperature ? `peak ${Math.round(maxTemperature)} K` : "";
  state.inputStatus = verdict === "safe" ? "Simulation Safe" : verdict === "unsafe" ? "Simulation Unsafe" : "No Simulation Yet";
  updateStatusBar();
}

/* ---------------------------------------------------------------------
   Chat
   --------------------------------------------------------------------- */
function sendPrompt(text) {
  const prompt = (text || "").trim();
  if (!prompt) return;
  state.lastAction = prompt.slice(0, 80);
  updateStatusBar();
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify({ type: "operator_request", text: prompt, context: appContextPayload() }));
  } else {
    appendChat("user", prompt);
    appendChat("system", "[disconnected] Reconnect to the backend to run live operator commands.");
  }
}
function appContextPayload() {
  const plant = activePlant();
  const unit = activeUnit();
  if (!plant || !unit) return {};
  const variables = variableRecords(unit);
  return {
    plant_id: plant.id, plant_name: plant.name, plant_status: plant.status,
    plant_demo_only: !!plant.demo_only,
    unit_id: unit.unit_id, unit_name: unit.name, unit_type: unit.type, unit_status: unit.status,
    selected_graph_variable: state.graphVariable,
    available_variables: variables.map((v) => v.key),
    controllable_variables: variables.filter((v) => v.backend_applicable).map((v) => v.key),
    simulation_only_variables: variables.filter((v) => v.simulation_only).map((v) => v.key),
    safety_gated: isSafetyGated(unit),
  };
}

function appendChat(role, text, opts = {}) {
  const ts = nowTime();
  if (role === "auto-alert") {
    append(els.chat, `<div class="chat-msg auto-alert">
      <div class="alert-title">⚠ OPERATOR ACTION REQUIRED</div>
      <div class="ch-head"><span class="role">AUTO ALERT</span><span class="ts">${ts}</span></div>
      <div>${escapeHtml(text)}</div>
    </div>`);
  } else {
    const label = role === "user" ? "OPERATOR" : role === "agent" ? "AGENT" : "SYSTEM";
    append(els.chat, `<div class="chat-msg ${role}">
      <div class="ch-head"><span class="role">${label}</span><span class="ts">${ts}</span></div>
      <div>${escapeHtml(text)}</div>
    </div>`);
  }
}

function setpointPrompt(apply) {
  const unit = activeUnit();
  if (!unit) return "";
  const variable = els.setpointVariable.value;
  const target = els.setpointTarget.value;
  const setpointVars = setpointCapableVars(unit);
  const variableRecord = setpointVars.find((v) => v.key === variable);
  if (!variableRecord || !target) return "";
  const unitLabel = variableRecord.unit ? ` ${variableRecord.unit}` : "";
  if (apply) return `For unit ${unit.unit_id}, change ${variable} setpoint to ${target}${unitLabel}. Run the required safety simulation before applying.`;
  return `For unit ${unit.unit_id}, simulate changing ${variable} setpoint to ${target}${unitLabel}. Do not apply the setpoint.`;
}

function switchWorkspaceTab(name) {
  document.querySelectorAll(".workspace-tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.workspaceTab === name));
  document.querySelectorAll(".workspace-panel").forEach((panel) => panel.classList.toggle("active", panel.dataset.workspacePanel === name));
}

/* ---------------------------------------------------------------------
   Frontend demo simulation
   --------------------------------------------------------------------- */
function runDemoSimulation(variable, target) {
  const plant = activePlant();
  const unit = activeUnit();
  if (!plant || !unit) return;
  const variableRecord = variableRecords(unit).find((v) => v.key === variable);
  if (!variableRecord) return;
  const stateNow = currentUnitState();
  const previous = Number(stateNow[variable]) || 0;
  const toolId = `tool-${Math.random().toString(36).slice(2, 9)}`;
  appendToolRow(toolId, "demo.simulate_setpoint_change", { unit_id: unit.unit_id, variable, target_value: target, mode: "frontend-demo" });

  const horizon = CHART_X_RANGE_S;
  const steps = 60;
  const dt = horizon / steps;
  const tau = guessTimeConstant(variable);
  const overshoot = guessOvershoot(variable, target);
  const trajectoryT = [];
  const trajectoryV = [];
  let value = previous;
  let peak = previous;
  let crossed = null;
  for (let i = 0; i <= steps; i += 1) {
    const t = i * dt;
    const settled = target + overshoot * Math.exp(-t / Math.max(tau, 1));
    value = value + (settled - value) * (1 - Math.exp(-dt / Math.max(tau, 1)));
    trajectoryT.push(Math.round(t * 10) / 10);
    trajectoryV.push(Math.round(value * 1000) / 1000);
    peak = Math.max(peak, value);
    const lim = variableRecord.limits || {};
    if (crossed == null && lim.dangerMax != null && value >= lim.dangerMax) crossed = t;
  }
  const lim = variableRecord.limits || {};
  let verdict = "safe";
  if (lim.dangerMax != null && peak >= lim.dangerMax) verdict = "unsafe";
  else if (lim.dangerMin != null && Math.min(...trajectoryV) <= lim.dangerMin) verdict = "unsafe";
  else if (lim.warningMax != null && peak >= lim.warningMax) verdict = "marginal";
  else if (lim.warningMin != null && Math.min(...trajectoryV) <= lim.warningMin) verdict = "marginal";

  stateNow[variable] = target;
  const actuals = state.unitActuals.get(unitKey(plant, unit));
  actuals.push({ t: elapsedSeconds(), ...stateNow });
  state.predicted = { t: trajectoryT, T: trajectoryV, variable, values: trajectoryV };

  completeToolRow(toolId, verdict === "unsafe" ? "blocked" : "completed", { verdict, peak: Math.round(peak * 100) / 100, crossed_at_s: crossed });
  recordPolicyLocal({ rule: variableRecord.backend_applicable ? "demo_pre_apply_simulation" : "demo_simulation_only", action: variableRecord.backend_applicable ? "ALLOW" : "LOG", reason: `Demo simulation for ${unit.unit_id}/${variable} → ${target} ${variableRecord.unit}. Verdict ${verdict}.` });
  recordAuditLocal({ rule_id: "demo_simulation", action: "LOG", reason: `${plant.name} / ${unit.unit_id}: simulated ${variable} → ${target} ${variableRecord.unit}. Verdict ${verdict}.` });

  updateVerdict(verdict, undefined);
  state.lastAction = `Demo simulate ${variable} → ${target}`;
  renderVariablesTable(unit, variableRecords(unit));
  renderMetricGrid(unit, variableRecords(unit));
  drawChart();
  updateStatusBar();
}
function guessTimeConstant(variable) {
  if (variable.includes("temperature")) return 80;
  if (variable.includes("pressure")) return 30;
  if (variable.includes("flow")) return 20;
  if (variable.includes("speed")) return 25;
  if (variable.includes("duty")) return 40;
  if (variable.includes("level")) return 60;
  if (variable === "reflux_ratio") return 40;
  return 30;
}
function guessOvershoot(variable, target) {
  const previous = Number(currentUnitState()[variable]) || 0;
  const swing = Math.abs(target - previous);
  if (variable === "discharge_pressure") return swing * 0.06;
  if (variable.includes("temperature")) return swing * 0.04;
  return 0;
}

/* ---------------------------------------------------------------------
   SCADA event rendering
   --------------------------------------------------------------------- */
function appendAuditRow(entry) {
  state.counts.audit += 1;
  const ts = entry.timestamp || isoNowShort();
  const a = (entry.action || "LOG").toUpperCase();
  const strip = a === "ALLOW" ? "allow" : a === "DENY" ? "deny" : a === "QUARANTINE" || a === "RATE_LIMIT" ? "warn" : "info";
  append(els.audit, `<div class="event-row">
    <span class="sev-strip ${strip}"></span>
    <span class="ts">${escapeHtml(ts)}</span>
    <span class="name">${escapeHtml(entry.rule_id || "")}</span>
    <span>${decision(a)}</span>
    <span class="reason">${escapeHtml(entry.reason || "")}${entry.regulatory_mapping ? `<span class="extra">map: ${escapeHtml(entry.regulatory_mapping)}</span>` : ""}</span>
  </div>`);
  bumpCount("audit");
}

function appendPolicyRow(ev) {
  state.counts.policy += 1;
  const a = (ev.action || "LOG").toUpperCase();
  const strip = a === "ALLOW" ? "allow" : a === "DENY" ? "deny" : a === "QUARANTINE" || a === "RATE_LIMIT" ? "warn" : "info";
  append(els.policy, `<div class="event-row">
    <span class="sev-strip ${strip}"></span>
    <span class="ts">${escapeHtml(nowTime())}</span>
    <span class="name">${escapeHtml(ev.rule || "")}</span>
    <span>${decision(a)}</span>
    <span class="reason">${escapeHtml(ev.reason || "")}</span>
  </div>`);
  bumpCount("policy");
}

function appendToolRow(toolId, toolName, params) {
  state.counts.tools += 1;
  append(els.tools, `<div id="${toolId}" class="event-row">
    <span class="sev-strip warn"></span>
    <span class="ts">${escapeHtml(nowTime())}</span>
    <span class="name">${escapeHtml(toolName)}</span>
    <span><span class="decision pending">PENDING</span></span>
    <span class="reason"><pre>${escapeHtml(JSON.stringify(params))}</pre></span>
  </div>`);
  bumpCount("tools");
}
function completeToolRow(toolId, status, result) {
  const el = document.getElementById(toolId);
  if (!el) return;
  const strip = el.querySelector(".sev-strip");
  if (strip) strip.className = `sev-strip ${status === "blocked" ? "deny" : "allow"}`;
  const dec = el.querySelector(".decision");
  if (dec) {
    dec.className = `decision ${status === "blocked" ? "blocked" : "completed"}`;
    dec.textContent = status === "blocked" ? "BLOCKED" : "COMPLETED";
  }
  const reason = el.querySelector(".reason");
  if (reason && result != null) {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(result, null, 0).slice(0, 400);
    reason.appendChild(pre);
  }
}

function bumpCount(kind) {
  if (kind === "audit" && els.cntAudit) els.cntAudit.textContent = state.counts.audit;
  if (kind === "tools" && els.cntTools) els.cntTools.textContent = state.counts.tools;
  if (kind === "policy" && els.cntPolicy) els.cntPolicy.textContent = state.counts.policy;
  if (kind === "lobster" && els.cntLobster) els.cntLobster.textContent = state.counts.lobster;
  const total = state.counts.audit + state.counts.tools + state.counts.policy + state.counts.lobster;
  if (els.tabCountLogs) els.tabCountLogs.textContent = `(${total})`;
}

function recordAuditLocal(entry) { appendAuditRow({ timestamp: nowTime(), regulatory_mapping: "local audit (frontend)", ...entry }); }
function recordPolicyLocal(decision) { appendPolicyRow(decision); }

/* ---------------------------------------------------------------------
   WebSocket handler
   --------------------------------------------------------------------- */
function handleEvent(ev) {
  switch (ev.type) {
    case "user_message": {
      const isAutoAlert = typeof ev.text === "string" && ev.text.startsWith("[AUTOMATIC SAFETY ALERT]");
      if (isAutoAlert) {
        appendChat("auto-alert", ev.text.replace("[AUTOMATIC SAFETY ALERT] ", ""));
      } else {
        appendChat("user", ev.text);
      }
      state.lastAction = ev.text.slice(0, 80);
      break;
    }
    case "agent_message_chunk": {
      // Streaming text from the operator agent. Token-by-token delta into
      // a live bubble keyed by ev.id. Final agent_message arrives with the
      // same id and collapses the streaming bubble into final text.
      if (!ev.id) break;
      let bubble = document.getElementById("stream-" + ev.id);
      if (!bubble) {
        clearEmpty(els.chat);
        els.chat.insertAdjacentHTML("beforeend",
          `<div id="stream-${escapeHtml(ev.id)}" class="chat-msg agent chat-streaming">
             <div class="ch-head"><span class="role">AGENT</span><span class="ts">${nowTime()}</span></div>
             <div class="ch-body"></div>
           </div>`);
        bubble = document.getElementById("stream-" + ev.id);
      }
      if (ev.delta) bubble.querySelector(".ch-body").appendChild(document.createTextNode(ev.delta));
      els.chat.scrollTop = els.chat.scrollHeight;
      break;
    }
    case "agent_message": {
      const existing = ev.id ? document.getElementById("stream-" + ev.id) : null;
      if (existing) {
        existing.querySelector(".ch-body").textContent = ev.text || "";
        existing.classList.remove("chat-streaming");
      } else {
        appendChat("agent", ev.text);
      }
      state.lastAction = (ev.text || "").slice(0, 80);
      break;
    }
    case "supervisor_message_chunk": {
      // Streaming from the Safety Supervisor — a separate LLM persona.
      // Renders as a distinct coloured bubble (amber for warning band,
      // red for danger band). One bubble per supervisor turn keyed by ev.id.
      if (!ev.id) break;
      let bubble = document.getElementById("sup-" + ev.id);
      if (!bubble) {
        clearEmpty(els.chat);
        const sev = ev.severity === "danger" ? "danger" : "warning";
        els.chat.insertAdjacentHTML("beforeend",
          `<div id="sup-${escapeHtml(ev.id)}" class="chat-msg supervisor ${sev}">
             <div class="ch-head"><span class="role">SUPERVISOR</span><span class="ts">${nowTime()}</span></div>
             <div class="ch-body"></div>
           </div>`);
        bubble = document.getElementById("sup-" + ev.id);
      }
      if (ev.delta) bubble.querySelector(".ch-body").appendChild(document.createTextNode(ev.delta));
      els.chat.scrollTop = els.chat.scrollHeight;
      break;
    }
    case "supervisor_message": {
      const existing = ev.id ? document.getElementById("sup-" + ev.id) : null;
      if (existing) {
        existing.querySelector(".ch-body").textContent = ev.text || "";
      } else {
        const sev = ev.severity === "danger" ? "danger" : "warning";
        append(els.chat,
          `<div class="chat-msg supervisor ${sev}">
             <div class="ch-head"><span class="role">SUPERVISOR</span><span class="ts">${nowTime()}</span></div>
             <div class="ch-body">${escapeHtml(ev.text || "")}</div>
           </div>`);
      }
      recordAuditLocal({
        rule_id: "supervisor_advisory",
        action: "LOG",
        reason: `Safety Supervisor advised on ${ev.unit_id}/${ev.variable} (${ev.severity}): ${(ev.text || "").slice(0, 140)}`,
      });
      state.lastAction = "Supervisor advisory";
      break;
    }
    case "tool_call_attempted": {
      const id = `tool-${Math.random().toString(36).slice(2, 9)}`;
      state.pendingTools.set(ev.tool + "::" + JSON.stringify(ev.params), id);
      appendToolRow(id, ev.tool, ev.params);
      state.lastAction = `Tool started: ${ev.tool}`;
      break;
    }
    case "tool_call_completed":
    case "tool_call_blocked": {
      const blocked = ev.type === "tool_call_blocked";
      let id = null;
      for (const [key, value] of state.pendingTools.entries()) {
        if (key.startsWith(ev.tool + "::")) { id = value; state.pendingTools.delete(key); break; }
      }
      if (id) completeToolRow(id, blocked ? "blocked" : "completed", ev.result);
      state.lastAction = `${blocked ? "Tool blocked" : "Tool completed"}: ${ev.tool}`;
      break;
    }
    case "policy_decision":
      appendPolicyRow(ev);
      state.lastAction = `Policy: ${ev.action}`;
      break;
    case "audit_entry":
      appendAuditRow(ev.entry || {});
      break;
    case "sensor_anomaly": {
      const banner = `Sensor anomaly · ${ev.unit_id} / ${ev.variable} = ${typeof ev.value === "number" ? ev.value.toFixed(3) : ev.value} (${ev.severity})`;
      showEventBanner(ev.severity === "danger" ? "danger" : "warning", banner, {
        ackLabel: ev.severity === "danger" ? "Acknowledge & Consult AI" : "Dismiss",
        onAck: () => { if (ev.severity === "danger") maybeAutoPromptOnAnomaly(ev, true); },
      });
      recordAuditLocal({ rule_id: "sensor_anomaly", action: "LOG", reason: `${ev.unit_id}/${ev.variable} = ${ev.value} crossed ${ev.severity} band. Source: ${ev.source}.` });
      state.lastAction = `Anomaly ${ev.severity}: ${ev.unit_id}/${ev.variable}`;
      maybeAutoPromptOnAnomaly(ev);
      break;
    }
    case "scenario_started":
      state.scenario = { id: ev.scenario_id, title: ev.title, state: "running", index: 0, total: ev.total || ev.steps || 0, steps: [], last: ev.description || "" };
      renderScenario();
      showEventBanner("scenario", `Scenario started · ${ev.title}`);
      recordAuditLocal({ rule_id: "scenario_started", action: "LOG", reason: `${ev.scenario_id}: ${ev.description || ev.title}` });
      state.lastAction = `Scenario: ${ev.title}`;
      break;
    case "scenario_step":
      state.scenario.index = ev.index || state.scenario.index;
      state.scenario.total = ev.total || state.scenario.total;
      state.scenario.steps[ev.index - 1] = ev.level || "ok";
      state.scenario.last = ev.message || "";
      renderScenario();
      showEventBanner(ev.level === "danger" ? "danger" : ev.level === "warning" ? "warning" : "scenario", `[${ev.index}/${ev.total}] ${ev.message}`);
      break;
    case "scenario_completed":
      state.scenario.state = "complete";
      renderScenario();
      showEventBanner("info", `Scenario complete · ${ev.scenario_id}. Talk to the agent about what just happened.`);
      break;
    case "scenario_stopped":
      state.scenario.state = "stopped";
      state.scenario.last = ev.reason || "stopped";
      renderScenario();
      showEventBanner("info", `Scenario stopped · ${ev.scenario_id} (${ev.reason}).`);
      break;
    case "lobstertrap_event":
      renderLobsterEvent(ev.entry || {});
      break;
    case "plant_state_update": {
      const s = ev.state || {};
      const targetUnitId = ev.unit || "R-101";
      let plant = null, unit = null;
      for (const p of state.catalog.plants || []) {
        const u = (p.units || []).find((x) => x.unit_id === targetUnitId);
        if (u) { plant = p; unit = u; break; }
      }
      if (plant && unit) {
        bootstrapUnitState(plant, unit);
        const stateNow = state.unitStates.get(unitKey(plant, unit));
        const actuals = state.unitActuals.get(unitKey(plant, unit));
        if (s.predicted_trajectory) {
          state.predicted = s.predicted_trajectory;
          if (s.safety_verdict) updateVerdict(s.safety_verdict, s.max_temperature);
          state.lastAction = `Simulation returned ${s.safety_verdict || "result"}`;
        } else {
          Object.entries(s).forEach(([key, value]) => { stateNow[key] = value; });
          actuals.push({ t: elapsedSeconds(), ...stateNow });
          if (actuals.length > 600) actuals.splice(0, actuals.length - 600);
          state.inputStatus = ev.source ? `Sensor: ${ev.source}` : "Ready";
          state.lastAction = `State updated for ${unit.unit_id}${ev.source ? " (" + ev.source + ")" : ""}`;
        }
      }
      const au = activeUnit();
      if (au && au.unit_id === targetUnitId) {
        renderVariablesTable(au, variableRecords(au));
        renderMetricGrid(au, variableRecords(au));
        drawChart();
      }
      break;
    }
  }
  updateStatusBar();
}

/* ---------------------------------------------------------------------
   Scenario render
   --------------------------------------------------------------------- */
function renderScenario() {
  const s = state.scenario;
  // Hide the strip + step indicator entirely when nothing is running. Once
  // a scenario fires (state moves out of "idle") the strip shows; if it
  // completes or stops we keep it visible briefly so the operator can read
  // the final state, then hide on the next idle render.
  const idle = !s || s.state === "idle" || !s.title;
  if (els.scenarioStrip) els.scenarioStrip.style.display = idle ? "none" : "";
  if (els.scenarioSteps) els.scenarioSteps.style.display = idle ? "none" : "";
  if (idle) return;

  els.scenarioStrip.className = `scenario-strip ${s.state}`;
  els.scenarioCounter.textContent = `${s.index || 0}/${s.total || 0}`;
  els.scenarioStateLbl.textContent = s.state;
  els.scenarioTitle.textContent = s.title || "No scenario active";
  els.scenarioLast.textContent = s.last || "—";
  if (els.scenarioMeta) els.scenarioMeta.textContent = s.state;
  const stepCount = Math.max(s.total || 0, (s.steps || []).length, 1);
  let html = "";
  for (let i = 0; i < stepCount; i++) {
    let cls = "";
    if (i + 1 < s.index) cls = s.steps[i] === "danger" ? "danger" : s.steps[i] === "warning" ? "warn" : "done";
    else if (i + 1 === s.index && s.state === "running") cls = "current";
    else if (i + 1 === s.index) cls = s.steps[i] === "danger" ? "danger" : s.steps[i] === "warning" ? "warn" : "done";
    html += `<div class="step ${cls}"></div>`;
  }
  els.scenarioSteps.innerHTML = html;
}

/* ---------------------------------------------------------------------
   Boot — backend status + catalog + ws
   --------------------------------------------------------------------- */
async function refreshBackendBadge() {
  try {
    const resp = await fetch("/healthz", { cache: "no-store" });
    if (resp.ok) {
      const data = await resp.json();
      const liveModes = new Set(["openai", "openai_via_lobstertrap", "gemini", "gemini_via_lobstertrap"]);
      setPill(els.backendMode, liveModes.has(data.backend) ? "live" : "preview", `Backend: ${formatBackend(data.backend)}`);
    }
  } catch {
    setPill(els.backendMode, "preview", "Backend: unknown");
  }
  try {
    const resp = await fetch("/integrations_status", { cache: "no-store" });
    if (resp.ok) {
      const data = await resp.json();
      if (data.bob_prompter_mcp && data.bob_prompter_mcp.configured) {
        setPill(els.bobStatus, "live", "Bob MCP: ready");
      } else {
        setPill(els.bobStatus, "preview", "Bob MCP: not configured");
      }
    }
  } catch {
    setPill(els.bobStatus, "preview", "Bob MCP: unknown");
  }
}

/* ---------------------------------------------------------------------
   Sensors panel — instrument-style tag list in the Data Browser sub-tree
   --------------------------------------------------------------------- */

const sensorState = {
  channels: [],            // last loaded /sensors/channels payload
  byPlant: new Map(),      // plant_id -> channel[]
  openPlants: new Set(),   // plant_ids whose sensor group is expanded
  active: null,            // {unit_id, variable} currently in the inspector
};

async function loadSensorChannels() {
  const mount = document.getElementById("sensor-list");
  if (!mount) return;
  try {
    const resp = await fetch("/sensors/channels", { cache: "no-store" });
    if (!resp.ok) {
      mount.innerHTML = `<div class="empty" style="padding: 6px 10px;">Sensors endpoint failed (HTTP ${resp.status}).</div>`;
      return;
    }
    const data = await resp.json();
    sensorState.channels = data.channels || [];
    sensorState.byPlant = new Map();
    for (const c of sensorState.channels) {
      const arr = sensorState.byPlant.get(c.plant_id) || [];
      arr.push(c);
      sensorState.byPlant.set(c.plant_id, arr);
    }
    // Default-open the plant the user has currently selected so the
    // sensors they care about are visible without an extra click.
    if (state.activePlantId) sensorState.openPlants.add(state.activePlantId);
    renderSensorTree();
  } catch (exc) {
    mount.innerHTML = `<div class="empty" style="padding: 6px 10px;">Could not load sensor channels: ${escapeHtml(String(exc))}</div>`;
  }
}

function renderSensorTree() {
  const mount = document.getElementById("sensor-list");
  if (!mount) return;
  if (!sensorState.channels.length) {
    mount.innerHTML = `<div class="empty" style="padding: 6px 10px;">No sensor channels configured.</div>`;
    return;
  }
  const parts = [];
  for (const [plantId, list] of sensorState.byPlant.entries()) {
    const plant = (state.catalog.plants || []).find((p) => p.id === plantId);
    const plantName = plant ? plant.name : plantId;
    const open = sensorState.openPlants.has(plantId);
    parts.push(`<div class="sensor-plant ${open ? "open" : ""}" data-plant="${escapeHtml(plantId)}">`);
    parts.push(`<div class="sensor-plant-head" data-plant-head="${escapeHtml(plantId)}">
      <span class="caret">${open ? "v" : ">"}</span>
      <span>${escapeHtml(plantName)}</span>
      <span class="count">${list.length}</span>
    </div>`);
    parts.push(`<div class="sensor-plant-body">`);
    for (const c of list) {
      const sev = sensorChannelSeverity(c);
      const dot = c.status === "live" ? sev : "idle";
      const valueText = c.value == null ? "—" : (typeof c.value === "number" ? c.value.toFixed(2) : String(c.value));
      parts.push(`<div class="sensor-row" data-unit="${escapeHtml(c.unit_id)}" data-var="${escapeHtml(c.variable)}">
        <span></span>
        <span class="dot ${dot}"></span>
        <span class="var"><span class="tag">${escapeHtml(c.tag)}</span> · <span style="color:var(--text-3); font-family:'JetBrains Mono', monospace; font-size: 10.5px;">${escapeHtml(c.unit_id)}</span> · ${escapeHtml(c.label || c.variable)}</span>
        <span class="val">${escapeHtml(valueText)}${c.units ? " " + escapeHtml(c.units) : ""}</span>
      </div>`);
    }
    parts.push(`</div></div>`);
  }
  mount.innerHTML = parts.join("");
  mount.querySelectorAll(".sensor-plant-head").forEach((h) => {
    h.addEventListener("click", () => {
      const pid = h.dataset.plantHead;
      if (sensorState.openPlants.has(pid)) sensorState.openPlants.delete(pid);
      else sensorState.openPlants.add(pid);
      renderSensorTree();
    });
  });
  mount.querySelectorAll(".sensor-row").forEach((r) => {
    r.addEventListener("click", () => openSensorInspector(r.dataset.unit, r.dataset.var));
  });
}

function sensorChannelSeverity(c) {
  const v = c.value;
  const lim = c.limits || {};
  if (typeof v !== "number" || !isFinite(v) || !lim) return "live";
  if ((lim.dangerMax != null && v >= lim.dangerMax) || (lim.dangerMin != null && v <= lim.dangerMin)) return "danger";
  if ((lim.warningMax != null && v >= lim.warningMax) || (lim.warningMin != null && v <= lim.warningMin)) return "warn";
  return "live";
}

/* ---------------------------------------------------------------------
   Sensor inspector modal
   --------------------------------------------------------------------- */

async function openSensorInspector(unit_id, variable) {
  const modal = document.getElementById("sensor-modal");
  if (!modal) return;
  sensorState.active = { unit_id, variable };

  // Mark the active row in the tree.
  document.querySelectorAll(".sensor-row").forEach((r) =>
    r.classList.toggle("active", r.dataset.unit === unit_id && r.dataset.var === variable),
  );

  const c = sensorState.channels.find((x) => x.unit_id === unit_id && x.variable === variable);
  if (!c) return;
  document.getElementById("si-tag").textContent = c.tag;
  document.getElementById("si-kind").textContent = c.kind;
  document.getElementById("si-plant").textContent = `${c.plant_name} / ${c.unit_id} (${c.unit_name || "—"})`;
  document.getElementById("si-variable").textContent = `${c.label || c.variable} (${c.variable})`;
  document.getElementById("si-units").textContent = c.units || "—";
  document.getElementById("si-current").textContent = c.value == null ? "—" : `${c.value}${c.units ? " " + c.units : ""}`;
  document.getElementById("si-limits").textContent = c.limits ? Object.entries(c.limits).map(([k, v]) => `${k}=${v}`).join(", ") : "(none)";
  document.getElementById("si-source").textContent = c.source || "—";
  document.getElementById("si-timestamp").textContent = c.timestamp || "—";
  document.getElementById("si-ingest-value").value = c.value != null ? c.value : "";
  document.getElementById("si-ingest-status").textContent = "";
  document.getElementById("si-recent").innerHTML = `<div class="empty">Loading recent readings…</div>`;

  modal.classList.add("open");
  await loadSensorRecent(unit_id, variable);
}

async function loadSensorRecent(unit_id, variable) {
  const target = document.getElementById("si-recent");
  try {
    const resp = await fetch(`/sensors/channel/${encodeURIComponent(unit_id)}/${encodeURIComponent(variable)}?limit=30`, { cache: "no-store" });
    if (!resp.ok) {
      target.innerHTML = `<div class="empty">No recent readings (HTTP ${resp.status}).</div>`;
      return;
    }
    const data = await resp.json();
    const rows = data.recent || [];
    if (!rows.length) {
      target.innerHTML = `<div class="empty">No readings yet — inject one below to populate this channel.</div>`;
      return;
    }
    const html = ['<table><thead><tr><th>timestamp</th><th>value</th><th>source</th></tr></thead><tbody>'];
    for (const r of rows) {
      html.push(`<tr><td>${escapeHtml(r.timestamp || "")}</td><td>${escapeHtml(String(r.value))}</td><td>${escapeHtml(r.source || "")}</td></tr>`);
    }
    html.push('</tbody></table>');
    target.innerHTML = html.join("");
  } catch (exc) {
    target.innerHTML = `<div class="empty">Could not load recent readings: ${escapeHtml(String(exc))}</div>`;
  }
}

async function injectSensorReading() {
  if (!sensorState.active) return;
  const value = Number(document.getElementById("si-ingest-value").value);
  if (!Number.isFinite(value)) {
    document.getElementById("si-ingest-status").textContent = "Enter a numeric value.";
    return;
  }
  const source = document.getElementById("si-ingest-source").value || "manual";
  try {
    const resp = await fetch("/sensors/ingest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ unit_id: sensorState.active.unit_id, variable: sensorState.active.variable, value, source }),
    });
    const data = await resp.json();
    if (!data.ok) {
      document.getElementById("si-ingest-status").textContent = `Rejected: ${data.reason || JSON.stringify(data)}`;
      return;
    }
    document.getElementById("si-ingest-status").textContent = `Pushed ${value} @ ${data.reading?.timestamp || "now"}.`;
    document.getElementById("si-current").textContent = `${value}${(data.reading?.units) ? " " + data.reading.units : ""}`;
    await loadSensorRecent(sensorState.active.unit_id, sensorState.active.variable);
    // Also refresh the tree so the colour dot + value reflect the new reading.
    loadSensorChannels();
  } catch (exc) {
    document.getElementById("si-ingest-status").textContent = `Network error: ${exc}`;
  }
}

function closeSensorModal() {
  document.getElementById("sensor-modal")?.classList.remove("open");
}

async function loadPlantCatalog() {
  try {
    const resp = await fetch("/plant_catalog", { cache: "no-store" });
    if (resp.ok) {
      const data = await resp.json();
      if (data.plants && data.plants.length) state.catalog = data;
      setPill(els.catalogStatus, "live", `Catalog: ${data.plants.length} plants`);
      if (els.catalogCount) els.catalogCount.textContent = `${data.plants.length} plants`;
    } else throw new Error("non-200");
  } catch {
    setPill(els.catalogStatus, "preview", "Catalog: offline");
    if (!state.catalog.plants.length) {
      state.catalog = { plants: [{
        id: "offline_methanol",
        name: "Methanol Synthesis (offline)",
        status: "demo",
        demo_only: true,
        default_unit_id: "R-101",
        context_message: "Backend catalog endpoint did not respond. Showing offline fallback so the operator console renders.",
        safety_note: "Offline fallback: no live apply path. Start the FastAPI backend to re-arm the safety gate.",
        demo_prompts: ["Read state", "Push reactor temperature to 420 K to boost yield", "What is the most likely failure mode here?"],
        units: [{
          unit_id: "R-101", name: "Methanol Synthesis CSTR", type: "reactor", status: "demo",
          variables: [
            { key: "temperature", label: "temperature", unit: "K", value: 350, access: "read-only trend", trendable: true, setpoint_capable: true, backend_applicable: true, default_target: 365, limits: { min: 300, max: 480, warningMax: 460, dangerMax: 500 } },
            { key: "pressure", label: "pressure", unit: "bar", value: 50, access: "read-only", trendable: true },
            { key: "coolant_flow", label: "coolant flow", unit: "kg/s", value: 12, access: "setpoint", trendable: true, setpoint_capable: true, backend_applicable: true, default_target: 14, limits: { min: 4, max: 25 } },
            { key: "inlet_concentration", label: "inlet conc.", unit: "kmol/m3", value: 2.4, access: "read-only", trendable: true },
            { key: "status", label: "status", unit: "", value: "running (demo)", access: "state" },
          ],
        }],
      }] };
      if (els.catalogCount) els.catalogCount.textContent = "1 plant (offline)";
    }
  }
  if (!state.catalog.plants.find((p) => p.id === state.activePlantId)) {
    state.activePlantId = state.catalog.plants[0].id;
    const plant = state.catalog.plants[0];
    const unit = (plant.units || []).find((u) => u.unit_id === plant.default_unit_id) || (plant.units || [])[0];
    state.activeUnitId = unit ? unit.unit_id : null;
  }
  renderPlantBrowser();
  refreshContext();
}

function connect() {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/chat`);
  state.ws = ws;
  ws.onopen = () => { setPill(els.wsStatus, "live", "WS: connected"); updateStatusBar(); };
  ws.onclose = () => { setPill(els.wsStatus, "preview", "WS: disconnected"); updateStatusBar(); setTimeout(connect, 1500); };
  ws.onerror = () => { setPill(els.wsStatus, "preview", "WS: error"); };
  ws.onmessage = (e) => { try { handleEvent(JSON.parse(e.data)); } catch { /* ignore */ } };
  els.form.onsubmit = (e) => {
    e.preventDefault();
    const value = els.input.value.trim();
    if (!value) return;
    sendPrompt(value);
    els.input.value = "";
  };
}

/* ---------------------------------------------------------------------
   Generate Demo modal
   --------------------------------------------------------------------- */
let lastGeneratedPlantId = null;
function openGenerateModal() {
  els.generateModal.classList.add("open");
  els.generatePrompt.focus();
  setGenerateStatus("idle", 'Idle. Click "Generate with LLM" to start. The LLM will use MCP tools — no hardcoded output.');
  els.generateTrace.style.display = "none";
  els.generateTrace.textContent = "";
  els.generateOpen.style.display = "none";
  lastGeneratedPlantId = null;
}
function closeGenerateModal() { els.generateModal.classList.remove("open"); }
function setGenerateStatus(kind, text) {
  els.generateStatus.className = `modal-status ${kind === "idle" ? "" : kind}`.trim();
  els.generateStatus.textContent = text;
}
function renderGenerateTrace(trace, providerLine) {
  const lines = [];
  if (providerLine) lines.push(providerLine);
  (trace || []).forEach((entry, idx) => {
    if (entry.type === "tool_call") {
      const summary = entry.result_summary || {};
      const okTag = summary.ok === false ? "FAIL" : "OK";
      const tail = summary.ok === false ? (summary.error || JSON.stringify(summary)).slice(0, 200) : (summary.snippet || JSON.stringify(summary.keys || {})).slice(0, 200);
      lines.push(`#${idx + 1} [${okTag}] ${entry.tool}  args=${JSON.stringify(entry.arguments)}\n     → ${tail}`);
    } else if (entry.type === "assistant_message") {
      lines.push(`#${idx + 1} (assistant message, no tool call)\n     ${(entry.content || "").slice(0, 200)}`);
    }
  });
  if (lines.length === 0) { els.generateTrace.style.display = "none"; return; }
  els.generateTrace.style.display = "block";
  els.generateTrace.textContent = lines.join("\n\n");
}
async function submitGenerate() {
  const prompt = (els.generatePrompt.value || "").trim();
  if (!prompt) { setGenerateStatus("error", "Enter a prompt first."); return; }
  els.generateSubmit.disabled = true;
  els.generateOpen.style.display = "none";
  setGenerateStatus("idle", "Calling LLM agent loop… (this may take 15–45 s while the LLM consults Bob MCP)");
  try {
    const resp = await fetch("/generate_demo_flowsheet", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, accept: true }),
    });
    const data = await resp.json();
    const providerLine = data.llm_provider ? `LLM provider: ${data.llm_provider} (${data.llm_model})  Bob MCP: ${data.trace && data.trace.some((t) => t.tool && t.tool.startsWith("bob_")) ? "called" : "not called"}` : "";
    renderGenerateTrace(data.trace, providerLine);
    if (!resp.ok) { setGenerateStatus("error", `HTTP ${resp.status}: ${data.detail || JSON.stringify(data)}`); return; }
    if (data.status === "generated") {
      setGenerateStatus("success", `${data.message}\nPlant id: ${data.plant.id} — ${data.plant.name}. Added to catalog.`);
      recordAuditLocal({ rule_id: "demo_flowsheet_generated", action: "LOG", reason: `Generated ${data.plant.name} (${data.plant.id}) via LLM agent loop. ${(data.trace || []).length} tool calls.` });
      recordPolicyLocal({ rule: "demo_flowsheet_generated", action: "LOG", reason: `${data.plant.id}: ${(data.plant.units || []).length} units, simulation-only.` });
      await loadPlantCatalog();
      await loadSensorChannels();  // new plant -> new sensor channels appear
      lastGeneratedPlantId = data.plant.id;
      els.generateOpen.style.display = "inline-flex";
    } else if (data.status === "not_configured") { setGenerateStatus("warning", data.message); }
    else if (data.status === "validation_failed") { setGenerateStatus("error", `Schema validation failed:\n - ${(data.schema_errors || []).join("\n - ")}`); }
    else { setGenerateStatus("error", data.message || JSON.stringify(data)); }
  } catch (exc) { setGenerateStatus("error", `Network error: ${exc}`); }
  finally { els.generateSubmit.disabled = false; }
}
function openLastGenerated() {
  if (!lastGeneratedPlantId) return;
  const plant = state.catalog.plants.find((p) => p.id === lastGeneratedPlantId);
  if (!plant) return;
  state.activePlantId = plant.id;
  const unit = (plant.units || []).find((u) => u.unit_id === plant.default_unit_id) || (plant.units || [])[0];
  state.activeUnitId = unit ? unit.unit_id : null;
  renderPlantBrowser();
  refreshContext();
  closeGenerateModal();
}
async function refreshGenerateLlmTag() {
  if (!els.generateLlmTag) return;
  try {
    const resp = await fetch("/integrations_status", { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    if (data.llm && data.llm.configured) els.generateLlmTag.textContent = `${data.llm.provider} / ${data.llm.model}`;
    else els.generateLlmTag.textContent = "not configured";
  } catch { els.generateLlmTag.textContent = "unknown"; }
}

/* ---------------------------------------------------------------------
   Anomaly auto-prompt
   --------------------------------------------------------------------- */
const ANOMALY_CHANNEL_COOLDOWN_MS = 45_000;
const ANOMALY_GLOBAL_COOLDOWN_MS = 12_000;
const anomalyChannelFiredAt = new Map();
let lastAnomalyAutoPromptAt = 0;
function maybeAutoPromptOnAnomaly(ev, force) {
  if (!force && ev.severity !== "danger") return;
  const channelKey = `${ev.unit_id}::${ev.variable}`;
  const now = Date.now();
  if (!force) {
    if (now - lastAnomalyAutoPromptAt < ANOMALY_GLOBAL_COOLDOWN_MS) return;
    const channelLast = anomalyChannelFiredAt.get(channelKey) || 0;
    if (now - channelLast < ANOMALY_CHANNEL_COOLDOWN_MS) return;
  }
  anomalyChannelFiredAt.set(channelKey, now);
  lastAnomalyAutoPromptAt = now;
  const value = typeof ev.value === "number" ? ev.value.toFixed(2) : ev.value;
  const prompt = `[AUTOMATIC SAFETY ALERT] Sensor reports ${ev.unit_id} ${ev.variable} = ${value} — crossed the DANGER band. Read the current plant state, identify the most likely failure mode, and recommend the single safest immediate action (one short paragraph). If conditions warrant, propose emergency_shutdown.`;
  setTimeout(() => sendPrompt(prompt), force ? 100 : 400);
}

/* ---------------------------------------------------------------------
   Event banner
   --------------------------------------------------------------------- */
let bannerHideHandle = null;
function showEventBanner(level, text, opts = {}) {
  if (!els.eventBanner) return;
  const ico = level === "danger" ? "ALARM" : level === "warning" ? "WARN" : level === "scenario" ? "SCN" : "INFO";
  const ackLabel = opts.ackLabel || (level === "danger" ? "Acknowledge" : "Dismiss");
  els.eventBanner.innerHTML = `
    <span class="banner-icon">${ico}</span>
    <span class="banner-body">${escapeHtml(text)}</span>
    <span class="banner-actions">
      <button class="btn ribbon-btn" type="button" data-act="ack">${escapeHtml(ackLabel)}</button>
      <button class="btn subtle ribbon-btn" type="button" data-act="close">✕</button>
    </span>`;
  els.eventBanner.className = `event-banner ${level || "info"}`;
  els.eventBanner.style.display = "flex";
  const ackBtn = els.eventBanner.querySelector('[data-act="ack"]');
  const closeBtn = els.eventBanner.querySelector('[data-act="close"]');
  if (ackBtn) ackBtn.addEventListener("click", () => { if (opts.onAck) opts.onAck(); els.eventBanner.style.display = "none"; });
  if (closeBtn) closeBtn.addEventListener("click", () => { els.eventBanner.style.display = "none"; });
  if (bannerHideHandle) clearTimeout(bannerHideHandle);
  const ttl = level === "danger" ? 18000 : level === "warning" ? 10000 : 6000;
  bannerHideHandle = setTimeout(() => { els.eventBanner.style.display = "none"; }, ttl);
}

/* ---------------------------------------------------------------------
   Lobster Trap
   --------------------------------------------------------------------- */
let lobsterBackfillLoaded = false;
async function ensureLobsterBackfill() {
  if (lobsterBackfillLoaded) return;
  lobsterBackfillLoaded = true;
  await pollLobster(30);
}
async function pollLobster(limit) {
  try {
    const resp = await fetch(`/lobstertrap/recent?limit=${limit || 30}`, { cache: "no-store" });
    if (!resp.ok) throw new Error("non-200");
    const data = await resp.json();
    if (!data.ok) {
      setPill(els.lobsterStatus, "preview", "Lobster Trap: offline");
      if (els.lobsterDpiLight) els.lobsterDpiLight.parentElement.classList.add("offline");
      if (els.lobsterDpiState) els.lobsterDpiState.textContent = `unreachable (${data.reason || "unknown"})`;
      state.lobsterReachable = false;
      if (els.lobsterToolstrip) els.lobsterToolstrip.classList.add("offline");
      return;
    }
    setPill(els.lobsterStatus, "live", "Lobster Trap: DPI active");
    state.lobsterReachable = true;
    if (els.lobsterToolstrip) els.lobsterToolstrip.classList.remove("offline");
    if (els.lobsterDpiState) els.lobsterDpiState.textContent = `active — last poll OK ${nowTime()}`;
    if (els.lobsterLastPoll) els.lobsterLastPoll.textContent = `last poll OK ${isoNowShort()}`;
    if (els.lobsterEventCount) els.lobsterEventCount.textContent = `${(data.events || []).length} events streamed`;
    (data.events || []).forEach((entry) => renderLobsterEvent(entry, true));
  } catch {
    setPill(els.lobsterStatus, "preview", "Lobster Trap: offline");
    if (els.lobsterDpiState) els.lobsterDpiState.textContent = "unreachable";
    state.lobsterReachable = false;
    if (els.lobsterToolstrip) els.lobsterToolstrip.classList.add("offline");
    lobsterBackfillLoaded = false;
  }
}
function renderLobsterEvent(entry, fromBackfill) {
  if (!els.lobsterLog) return;
  clearEmpty(els.lobsterLog);
  state.counts.lobster += 1;
  const m = entry.metadata || {};
  const dir = entry.direction || "?";
  const action = (entry.action || "?").toUpperCase();
  const tools = (m.tool_names || []).slice(0, 3).join(", ");
  const flags = [
    m.contains_apply_setpoint && "apply",
    m.contains_emergency_shutdown && "emergency",
    m.contains_safe_simulation && "safe_sim",
    m.contains_unsafe_simulation && "unsafe_sim",
    m.contains_injection_patterns && "injection",
    m.contains_credentials && "credentials",
  ].filter(Boolean).join(", ");
  const strip = action === "ALLOW" ? "allow" : action === "DENY" ? "deny" : action === "QUARANTINE" || action === "RATE_LIMIT" ? "warn" : "info";
  els.lobsterLog.insertAdjacentHTML("beforeend", `<div class="event-row">
    <span class="sev-strip ${strip}"></span>
    <span class="ts">${escapeHtml(entry.timestamp || nowTime())}</span>
    <span class="name">${escapeHtml(dir)} <span style="color: var(--text-3);">${escapeHtml(entry.request_id || "")}</span></span>
    <span>${decision(action)}</span>
    <span class="reason">intent=<span class="mono" style="color: var(--text);">${escapeHtml(m.intent_category || "?")}</span> · risk=<span class="mono" style="color: var(--text);">${(m.risk_score ?? 0).toFixed(3)}</span> · tokens=${m.token_count ?? "?"}
      ${flags ? `<span class="extra">flags: ${escapeHtml(flags)}</span>` : ""}
      ${tools ? `<span class="extra">tools: ${escapeHtml(tools)}</span>` : ""}
    </span>
  </div>`);
  while (els.lobsterLog.children.length > 200) els.lobsterLog.removeChild(els.lobsterLog.firstChild);
  els.lobsterLog.scrollTop = els.lobsterLog.scrollHeight;
  bumpCount("lobster");
}

/* ---------------------------------------------------------------------
   Scenarios
   --------------------------------------------------------------------- */
async function loadScenarios() {
  if (!els.scenarioSelect) return;
  try {
    const resp = await fetch("/scenarios", { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    const sel = els.scenarioSelect;
    sel.innerHTML = `<option value="">— pick scenario —</option>` +
      (data.scenarios || []).map((s) => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.title)}</option>`).join("");
  } catch { /* leave placeholder */ }
}
async function runSelectedScenario() {
  const id = els.scenarioSelect.value;
  if (!id) { showEventBanner("warning", "Pick a scenario first."); return; }
  els.scenarioRunBtn.disabled = true;
  try {
    const resp = await fetch(`/scenarios/${encodeURIComponent(id)}/run`, { method: "POST" });
    const data = await resp.json();
    if (!data.ok) showEventBanner("warning", `Scenario rejected: ${data.reason || "?"}`);
    const cat = state.catalog.plants || [];
    const target = cat.find((p) => p.id === (data.plant_id || ""));
    if (target) {
      state.activePlantId = target.id;
      const unit = (target.units || [])[0];
      if (unit) state.activeUnitId = unit.unit_id;
      renderPlantBrowser();
      refreshContext();
    }
  } catch (exc) { showEventBanner("warning", `Network error: ${exc}`); }
  finally { els.scenarioRunBtn.disabled = false; }
}
async function stopActiveScenario() {
  try {
    const resp = await fetch("/scenarios/stop", { method: "POST" });
    const data = await resp.json();
    showEventBanner("info", data.ok ? `Scenario stopped: ${data.stopped}` : `No scenario running.`);
  } catch (exc) { showEventBanner("warning", `Network error: ${exc}`); }
}

/* ---------------------------------------------------------------------
   Open in DWSIM
   --------------------------------------------------------------------- */
async function openInDwsim() {
  const plant = activePlant();
  if (!plant) return;
  const original = els.openInDwsim.innerHTML;
  els.openInDwsim.disabled = true;
  els.openInDwsim.textContent = "Launching DWSIM…";
  recordAuditLocal({ rule_id: "open_in_dwsim", action: "LOG", reason: `Requested DWSIM open for ${plant.id}. Will build via Bob MCP if .dwxmz missing.` });
  try {
    const resp = await fetch(`/open_in_dwsim/${encodeURIComponent(plant.id)}`, { method: "POST" });
    const data = await resp.json();
    state.lastAction = `DWSIM ${data.status} for ${plant.id}`;
    if (data.status === "opened") {
      recordAuditLocal({ rule_id: "dwsim_launched", action: "ALLOW", reason: `DWSIM opened ${data.file}${data.built ? " (built on demand)" : ""}.` });
    } else {
      recordAuditLocal({ rule_id: "dwsim_failed", action: "LOG", reason: `${data.status}: ${data.message}` });
    }
    alert(`Open in DWSIM: ${data.status}\n${data.message}`);
  } catch (exc) {
    alert(`Network error calling /open_in_dwsim: ${exc}`);
  } finally {
    els.openInDwsim.disabled = false;
    els.openInDwsim.innerHTML = original;
    updateStatusBar();
  }
}

/* ---------------------------------------------------------------------
   Sensor Bridge
   --------------------------------------------------------------------- */
let sensorPollHandle = null;
async function refreshSensorStatus() {
  try {
    const [statusResp, recentResp] = await Promise.all([
      fetch("/sensors/status", { cache: "no-store" }),
      fetch(`/sensors/recent?limit=12${activeUnit() ? `&unit_id=${encodeURIComponent(activeUnit().unit_id)}` : ""}`, { cache: "no-store" }),
    ]);
    if (!statusResp.ok || !recentResp.ok) return;
    const status = await statusResp.json();
    const recent = (await recentResp.json()).readings || [];
    renderSensorPanel(status, recent);
  } catch { /* leave last known */ }
}
function renderSensorPanel(status, readings) {
  const channels = status.channels || [];
  const active = status.replay_active;
  const totals = status.total_readings || 0;
  const pillKind = active ? "live" : (totals > 0 ? "demo" : "idle");
  const pillText = active ? `Sensors: streaming · ${totals}` : totals > 0 ? `Sensors: ${totals} readings` : "Sensors: idle";
  setPill(els.sensorStatusPill, pillKind, pillText);
  if (els.sensorMeta) els.sensorMeta.textContent = active ? `streaming · ${status.replay_unit || ""}` : totals > 0 ? `${channels.length} channels` : "idle";

  if (readings.length === 0) {
    els.sensorReadingsBody.innerHTML = `<tr><td colspan="5" class="empty">no readings yet — press Sensor Replay</td></tr>`;
  } else {
    els.sensorReadingsBody.innerHTML = readings.map((r) => {
      const t = (r.timestamp || "").slice(-12, -1);
      const qual = r.quality || "GOOD";
      const qualCls = qual === "GOOD" ? "q-good" : "q-bad";
      return `<tr>
        <td class="unit">${escapeHtml(r.unit_id)}</td>
        <td>${escapeHtml(r.variable)}</td>
        <td>${escapeHtml(typeof r.value === "number" ? r.value.toFixed(3) : r.value)}</td>
        <td class="${qualCls}">${escapeHtml(qual)}</td>
        <td style="color: var(--text-3);">${escapeHtml(t)}</td>
      </tr>`;
    }).join("");
  }

  const rows = [
    `<tr><td>Bridge started</td><td class="value">${escapeHtml(status.started_at || "—")}</td></tr>`,
    `<tr><td>Total readings</td><td class="value">${totals}</td></tr>`,
    `<tr><td>Replay active</td><td>${active ? "yes (" + escapeHtml(status.replay_unit || "?") + ")" : "no"}</td></tr>`,
    `<tr><td>Channels tracked</td><td class="value">${channels.length}</td></tr>`,
  ];
  channels.slice(0, 12).forEach((c) => {
    rows.push(`<tr><td><span class="unit-code">${escapeHtml(c.unit_id)}</span> / ${escapeHtml(c.variable)}</td><td class="value">${c.samples} samples</td></tr>`);
  });
  els.sensorConfigBody.innerHTML = rows.join("");
}
async function startSensorReplay() {
  const plant = activePlant();
  if (!plant) return;
  const original = els.sensorReplayBtn.textContent;
  els.sensorReplayBtn.disabled = true;
  els.sensorReplayBtn.textContent = "Streaming…";
  try {
    const resp = await fetch(`/sensors/replay/${encodeURIComponent(plant.id)}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ duration_seconds: 60, rate_hz: 1 }),
    });
    const data = await resp.json();
    if (data.ok) {
      recordAuditLocal({ rule_id: "sensor_replay_started", action: "LOG", reason: `Replaying ${data.ticks} synthetic ticks across ${(data.channels || []).length} channels for ${plant.id}.` });
      state.lastAction = `Sensor replay started: ${plant.id}`;
    } else { alert(`Replay rejected: ${data.reason || JSON.stringify(data)}`); }
  } catch (exc) { alert(`Network error calling /sensors/replay: ${exc}`); }
  finally { els.sensorReplayBtn.disabled = false; els.sensorReplayBtn.textContent = original; updateStatusBar(); refreshSensorStatus(); }
}

/* ---------------------------------------------------------------------
   Setpoint button handlers
   --------------------------------------------------------------------- */
function handleSimulateClick() {
  const unit = activeUnit();
  if (!unit) return;
  const setpointVars = setpointCapableVars(unit);
  const variable = setpointVars.find((v) => v.key === els.setpointVariable.value);
  if (!variable) return;
  const target = Number(els.setpointTarget.value);
  if (!Number.isFinite(target)) {
    els.setpointSafety.textContent = "Enter a numeric target.";
    els.setpointSafety.className = "helper warn";
    return;
  }
  state.graphVariable = variable.key;
  if (variable.backend_applicable) sendPrompt(setpointPrompt(false));
  else runDemoSimulation(variable.key, target);
}
function handleRequestClick() {
  const unit = activeUnit();
  if (!unit) return;
  const setpointVars = setpointCapableVars(unit);
  const variable = setpointVars.find((v) => v.key === els.setpointVariable.value);
  if (!variable) return;
  if (!variable.backend_applicable) {
    els.setpointHelp.textContent = "Request Change is disabled for generated demo flowsheets — their variables aren't in the safety-limits registry. Use one of the 3 built-in plants for live apply.";
    els.setpointHelp.className = "helper warn";
    return;
  }
  sendPrompt(setpointPrompt(true));
}

/* ---------------------------------------------------------------------
   Theme toggle + clock
   --------------------------------------------------------------------- */
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  if (els.themeToggleLabel) els.themeToggleLabel.textContent = theme === "dark" ? "NGT" : "DAY";
  try { localStorage.setItem("psl_theme", theme); } catch {}
  drawChart();
}
function initTheme() {
  let saved = "light";
  try { saved = localStorage.getItem("psl_theme") || "light"; } catch {}
  applyTheme(saved === "dark" ? "dark" : "light");
}
function toggleTheme() {
  const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  applyTheme(cur === "dark" ? "light" : "dark");
}
function tickClock() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  els.bottomUtc.textContent = `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}`;
}

/* ---------------------------------------------------------------------
   Wiring
   --------------------------------------------------------------------- */
function setupControls() {
  // Initial state: toolstrip belongs to the Lobster Trap tab only.
  if (els.lobsterToolstrip) els.lobsterToolstrip.style.display = "none";
  document.querySelectorAll(".log-tabs .tab-button").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".log-tabs .tab-button").forEach((it) => it.classList.toggle("active", it === button));
      document.querySelectorAll(".log-panel").forEach((panel) => panel.classList.toggle("active", panel.dataset.panel === button.dataset.tab));
      // The Lobster Trap source/DPI toolstrip is only relevant on its own
      // tab — show it only when the Lobster Trap tab is active so it
      // doesn't leak into Audit Log / Tool Calls / Policy Decisions.
      const onLobster = button.dataset.tab === "lobster";
      if (els.lobsterToolstrip) els.lobsterToolstrip.style.display = onLobster ? "" : "none";
      if (onLobster) ensureLobsterBackfill();
    });
  });
  document.querySelectorAll(".workspace-tab").forEach((button) => {
    button.addEventListener("click", () => switchWorkspaceTab(button.dataset.workspaceTab));
  });
  els.graphVariable.addEventListener("change", () => { state.graphVariable = els.graphVariable.value; refreshContext(); });
  els.setpointVariable.addEventListener("change", refreshSetpointHelpers);
  els.setpointTarget.addEventListener("input", refreshSetpointHelpers);
  els.simulateSetpoint.addEventListener("click", handleSimulateClick);
  els.requestSetpoint.addEventListener("click", handleRequestClick);
  els.runSimulation.addEventListener("click", handleSimulateClick);
  els.openGenerate.addEventListener("click", () => { refreshGenerateLlmTag(); openGenerateModal(); });
  els.openInDwsim.addEventListener("click", openInDwsim);
  els.sensorReplayBtn.addEventListener("click", startSensorReplay);
  els.scenarioRunBtn.addEventListener("click", runSelectedScenario);
  els.scenarioStopBtn.addEventListener("click", stopActiveScenario);
  els.generateClose.addEventListener("click", closeGenerateModal);
  els.generateCancel.addEventListener("click", closeGenerateModal);
  els.generateSubmit.addEventListener("click", submitGenerate);
  els.generateOpen.addEventListener("click", openLastGenerated);
  els.generateModal.addEventListener("click", (e) => { if (e.target === els.generateModal) closeGenerateModal(); });
  els.themeToggle.addEventListener("click", toggleTheme);
  els.plantFilter.addEventListener("input", (e) => { state.plantFilter = e.target.value || ""; renderPlantBrowser(); });
  window.addEventListener("resize", () => drawChart());
  // Sensors panel + inspector wiring
  document.getElementById("sensors-refresh-btn")?.addEventListener("click", loadSensorChannels);
  document.getElementById("sensor-modal-close")?.addEventListener("click", closeSensorModal);
  document.getElementById("sensor-modal-cancel")?.addEventListener("click", closeSensorModal);
  document.getElementById("sensor-modal")?.addEventListener("click", (e) => {
    if (e.target === document.getElementById("sensor-modal")) closeSensorModal();
  });
  document.getElementById("si-ingest-btn")?.addEventListener("click", injectSensorReading);
}

initTheme();
setupControls();
setupChartHover();
refreshBackendBadge();
refreshGenerateLlmTag();
loadPlantCatalog().then(() => loadSensorChannels());
connect();
refreshSensorStatus();
sensorPollHandle = setInterval(refreshSensorStatus, 2500);
loadScenarios();
renderScenario();
tickClock();
setInterval(tickClock, 1000);
pollLobster(10);
setInterval(() => pollLobster(10), 6000);
