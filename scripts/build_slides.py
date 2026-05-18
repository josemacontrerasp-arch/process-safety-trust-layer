"""Build a 16:9 slide deck PDF for the Process Safety Trust Layer project.

Uses the same design tokens as the dashboard's "control room" night theme so
the deck visually matches frontend/index.html, frontend/intro.html, and
frontend/outro.html: same palette, same instrument-panel framing, same
JetBrains-Mono small-caps section labels.

Run:
    python scripts/build_slides.py
Output:
    docs/slides.pdf
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor, Color
from reportlab.pdfgen import canvas


# ----- Design tokens (mirror :root[data-theme="dark"] in frontend/index.html)
BG        = HexColor("#0b1320")   # workspace
PANEL     = HexColor("#11192b")   # rail panel
PANEL_2   = HexColor("#0d1525")   # darker panel
HAIRLINE  = HexColor("#1f2a40")
HAIRLINE2 = HexColor("#2b3a55")
TEXT      = HexColor("#d9e2ee")
TEXT_2    = HexColor("#a3b1c6")
TEXT_3    = HexColor("#7c8aa3")
TEXT_FAINT = HexColor("#5b6a85")
ACCENT    = HexColor("#7eb6ff")
ACCENT_2  = HexColor("#4fa6ff")
SAFE      = HexColor("#34d399")
WARN      = HexColor("#fbbf24")
DANGER    = HexColor("#f87171")
DEMO      = HexColor("#a5b4fc")

GRID      = Color(0.494, 0.714, 1.0, alpha=0.05)   # rgba(126,182,255,0.05)

# ----- Page geometry — 1920×1080 in points (1 pt == 1 px for our purposes)
W, H = 1920, 1080
M_X = 64        # outer margin x
M_Y = 56        # outer margin y
HEADER_H = 36   # top status bar height
FOOTER_H = 28   # bottom status bar height


def draw_background(c: canvas.Canvas) -> None:
    """Solid dark fill + faint instrument-panel grid texture."""

    c.setFillColor(BG)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    # Subtle grid (32×32 px) so the page reads like the dashboard surface.
    c.setStrokeColor(GRID)
    c.setLineWidth(0.5)
    step = 32
    for x in range(0, W, step):
        c.line(x, 0, x, H)
    for y in range(0, H, step):
        c.line(0, y, W, y)


def draw_header(c: canvas.Canvas, slide_num: int, total: int, section: str) -> None:
    """Top status bar — brand glyph + title + section label + slide counter."""

    # Bar background
    c.setFillColor(PANEL)
    c.rect(0, H - HEADER_H, W, HEADER_H, fill=1, stroke=0)
    c.setStrokeColor(HAIRLINE2)
    c.setLineWidth(1)
    c.line(0, H - HEADER_H, W, H - HEADER_H)

    # Brand glyph (square + X inside) at top-left
    gx, gy, gs = M_X, H - HEADER_H + (HEADER_H - 18) / 2, 18
    c.setStrokeColor(ACCENT)
    c.setLineWidth(1.5)
    c.rect(gx, gy, gs, gs, fill=0, stroke=1)
    c.line(gx, gy, gx + gs, gy + gs)
    c.line(gx + gs, gy, gx, gy + gs)

    # Title
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(gx + gs + 12, H - HEADER_H / 2 - 4, "PROCESS SAFETY TRUST LAYER")
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 10)
    c.drawString(gx + gs + 12 + 230, H - HEADER_H / 2 - 4,
                 "v2.1.0  ·  HACKATHON EDITION")

    # Section pill, mid-right
    if section:
        sec_text = section.upper()
        sec_w = c.stringWidth(sec_text, "Courier-Bold", 10) + 18
        sx = W - M_X - 80 - sec_w - 14
        sy = H - HEADER_H / 2 - 9
        c.setFillColor(PANEL_2)
        c.setStrokeColor(HAIRLINE2)
        c.rect(sx, sy, sec_w, 18, fill=1, stroke=1)
        c.setFillColor(ACCENT)
        c.setFont("Courier-Bold", 10)
        c.drawCentredString(sx + sec_w / 2, sy + 5, sec_text)

    # Slide counter, top-right
    c.setFillColor(TEXT_2)
    c.setFont("Courier", 11)
    c.drawRightString(W - M_X, H - HEADER_H / 2 - 4, f"{slide_num:02d} / {total:02d}")


def draw_footer(c: canvas.Canvas, status_text: str = "") -> None:
    """Bottom status bar — the dashboard's signature."""

    c.setFillColor(PANEL_2)
    c.rect(0, 0, W, FOOTER_H, fill=1, stroke=0)
    c.setStrokeColor(HAIRLINE2)
    c.setLineWidth(1)
    c.line(0, FOOTER_H, W, FOOTER_H)

    c.setFillColor(SAFE)
    c.circle(M_X + 5, FOOTER_H / 2, 4, fill=1, stroke=0)
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 10)
    c.drawString(M_X + 16, FOOTER_H / 2 - 4, "SAFETY GATE  ARMED")

    c.setFillColor(TEXT_FAINT)
    c.drawCentredString(W / 2, FOOTER_H / 2 - 4, status_text)

    c.setFillColor(TEXT_3)
    c.drawRightString(W - M_X, FOOTER_H / 2 - 4,
                      "OSHA PSM 1910.119 (l)(1)  ·  MANAGEMENT OF CHANGE")


# --------------------------------------------------------------------------
# Slide-level primitives

def page_init(c: canvas.Canvas, idx: int, total: int, section: str = "",
              footer: str = "") -> None:
    draw_background(c)
    draw_header(c, idx, total, section)
    draw_footer(c, footer)


def slide_title_card(c: canvas.Canvas, eyebrow: str, title: str, subtitle: str = "") -> None:
    """Big centred title card — used for the cover + section breaks."""

    # Eyebrow
    if eyebrow:
        c.setFillColor(ACCENT)
        c.setFont("Courier-Bold", 14)
        c.drawCentredString(W / 2, H * 0.62 + 80, eyebrow.upper())

    # Title (large)
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 56)
    c.drawCentredString(W / 2, H / 2 + 0, title)

    # Subtitle
    if subtitle:
        c.setFillColor(TEXT_2)
        c.setFont("Helvetica", 18)
        c.drawCentredString(W / 2, H / 2 - 48, subtitle)


def slide_heading(c: canvas.Canvas, eyebrow: str, title: str, subtitle: str = "") -> None:
    """Left-aligned heading at the top of a content slide."""

    x = M_X
    y = H - HEADER_H - 56
    if eyebrow:
        c.setFillColor(ACCENT)
        c.setFont("Courier-Bold", 11)
        c.drawString(x, y + 36, eyebrow.upper())
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 34)
    c.drawString(x, y, title)
    if subtitle:
        c.setFillColor(TEXT_2)
        c.setFont("Helvetica", 14)
        c.drawString(x, y - 26, subtitle)


def section_label(c: canvas.Canvas, x: float, y: float, text: str) -> None:
    c.setFillColor(TEXT_3)
    c.setFont("Courier-Bold", 10)
    c.drawString(x, y, text.upper())
    c.setStrokeColor(HAIRLINE2)
    c.setLineWidth(0.6)
    w = c.stringWidth(text.upper(), "Courier-Bold", 10)
    c.line(x + w + 8, y + 3, x + 280, y + 3)


def bullet_list(c: canvas.Canvas, x: float, y: float, items: list[str],
                bullet_color: Color = ACCENT, gap: int = 28) -> float:
    """Render a bullet list. Returns y-coordinate after the last bullet."""

    c.setFont("Helvetica", 14)
    for item in items:
        # square bullet glyph
        c.setFillColor(bullet_color)
        c.rect(x, y + 5, 6, 6, fill=1, stroke=0)
        # text
        c.setFillColor(TEXT)
        c.drawString(x + 14, y, item)
        y -= gap
    return y


def panel(c: canvas.Canvas, x: float, y: float, w: float, h: float,
          *, accent: Color = HAIRLINE2) -> None:
    """Draw a panel with a 1px hairline border + accent left stripe."""

    c.setFillColor(PANEL)
    c.setStrokeColor(accent)
    c.setLineWidth(1)
    c.rect(x, y, w, h, fill=1, stroke=1)
    c.setStrokeColor(accent)
    c.setLineWidth(2)
    c.line(x, y, x, y + h)


def kv_row(c: canvas.Canvas, x: float, y: float, key: str, value: str,
           *, value_color: Color = TEXT, key_color: Color = TEXT_3) -> None:
    c.setFont("Courier", 11)
    c.setFillColor(key_color)
    c.drawString(x, y, key.upper())
    c.setFont("Helvetica", 13)
    c.setFillColor(value_color)
    c.drawString(x + 200, y, value)


def stat_tile(c: canvas.Canvas, x: float, y: float, w: float, h: float,
              label: str, value: str, value_color: Color = TEXT,
              suffix: str = "") -> None:
    panel(c, x, y, w, h, accent=ACCENT)
    # Label
    c.setFillColor(TEXT_3)
    c.setFont("Courier-Bold", 9)
    # Word-wrap the label across 2 lines max
    words = label.upper().split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if c.stringWidth(candidate, "Courier-Bold", 9) < w - 24:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    for i, ln in enumerate(lines[:2]):
        c.drawString(x + 14, y + h - 20 - i * 12, ln)
    # Value
    c.setFillColor(value_color)
    c.setFont("Courier-Bold", 44)
    c.drawString(x + 14, y + 20, value)
    if suffix:
        c.setFillColor(TEXT_3)
        c.setFont("Courier", 14)
        vw = c.stringWidth(value, "Courier-Bold", 44)
        c.drawString(x + 14 + vw + 6, y + 22, suffix)


def topology_box(c: canvas.Canvas, x: float, y: float, w: float, h: float,
                 label: str, sub: str, color: Color = ACCENT) -> None:
    c.setFillColor(PANEL)
    c.setStrokeColor(color)
    c.setLineWidth(1.6)
    c.rect(x, y, w, h, fill=1, stroke=1)
    c.setFillColor(TEXT)
    c.setFont("Courier-Bold", 12)
    c.drawCentredString(x + w / 2, y + h - 22, label)
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 9)
    c.drawCentredString(x + w / 2, y + 14, sub)


def dashed_arrow(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float,
                 color: Color = ACCENT) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(1.4)
    c.setDash(6, 4)
    c.line(x1, y1, x2, y2)
    c.setDash()
    # arrowhead
    c.setFillColor(color)
    if x2 > x1:
        c.line(x2 - 8, y2 - 4, x2, y2)
        c.line(x2 - 8, y2 + 4, x2, y2)
    elif y2 < y1:
        c.line(x2 - 4, y2 + 8, x2, y2)
        c.line(x2 + 4, y2 + 8, x2, y2)


# --------------------------------------------------------------------------
# Slide content

def slide_01_cover(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "")
    # Big centered glyph
    gx, gy, gs = (W - 92) / 2, H / 2 + 80, 92
    c.setStrokeColor(ACCENT)
    c.setLineWidth(3)
    c.rect(gx, gy, gs, gs, fill=0, stroke=1)
    c.line(gx, gy, gx + gs, gy + gs)
    c.line(gx + gs, gy, gx, gy + gs)
    # Dot in center
    c.setFillColor(ACCENT)
    c.circle(gx + gs / 2, gy + gs / 2, 5, fill=1, stroke=0)

    # Title
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 64)
    c.drawCentredString(W / 2, H / 2 - 20, "PROCESS SAFETY")
    c.drawCentredString(W / 2, H / 2 - 90, "TRUST LAYER")

    # Subtitle
    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 22)
    c.drawCentredString(W / 2, H / 2 - 156,
                        "Operator console for industrial AI agents in chemical plants")

    # Eyebrow
    c.setFillColor(WARN)
    c.setFont("Courier-Bold", 14)
    c.drawCentredString(W / 2, H / 2 - 220,
                        "BEST USE OF GEMINI  ·  HACKATHON SUBMISSION")

    # Three pill markers
    pills = [("3 SAFETY LAYERS", SAFE),
             ("2 LLM AGENTS", ACCENT),
             ("4 AUDIT TRAILS", WARN)]
    pill_w = 220
    total_w = pill_w * 3 + 16 * 2
    px = (W - total_w) / 2
    for label, color in pills:
        c.setFillColor(PANEL_2)
        c.setStrokeColor(color)
        c.rect(px, H / 2 - 300, pill_w, 36, fill=1, stroke=1)
        c.setFillColor(color)
        c.setFont("Courier-Bold", 11)
        c.drawCentredString(px + pill_w / 2, H / 2 - 290 + 4, label)
        px += pill_w + 16


def slide_02_problem(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "01 · THE PROBLEM")
    slide_heading(c, "THE PROBLEM",
                  "What stops the LLM when it tells a reactor",
                  "to push past its thermal runaway threshold?")

    y = H - HEADER_H - 200

    # Two columns — "Before" and "What's needed"
    col_w = (W - M_X * 2 - 40) / 2
    # Before
    panel(c, M_X, y - 320, col_w, 320, accent=DANGER)
    c.setFillColor(DANGER)
    c.setFont("Courier-Bold", 11)
    c.drawString(M_X + 18, y - 28, "WITHOUT A TRUST LAYER")
    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 14)
    lines = [
        "LLM calls plant_control.apply_setpoint directly",
        "with whatever the operator prompt asked for.",
        "",
        "A jailbreak prompt is one DM away from a",
        "thermal runaway event.",
        "",
        "Audit trail is whatever the LLM provider chose",
        "to log — opaque, not regulator-grade.",
        "",
        "Single point of failure on a single model.",
    ]
    ty = y - 64
    for ln in lines:
        c.drawString(M_X + 18, ty, ln)
        ty -= 24

    # After
    px = M_X + col_w + 40
    panel(c, px, y - 320, col_w, 320, accent=SAFE)
    c.setFillColor(SAFE)
    c.setFont("Courier-Bold", 11)
    c.drawString(px + 18, y - 28, "WITH THE TRUST LAYER")
    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 14)
    lines = [
        "Every tool call passes through a Python policy",
        "mirror inline (simulate-before-apply rule).",
        "",
        "Lobster Trap runs Deep Prompt Inspection on the",
        "wire — second independent check on every request.",
        "",
        "A second Gemini watches the sensor stream and",
        "advises independently of the operator chat.",
        "",
        "Four parallel audit trails. OSHA PSM mapped.",
    ]
    ty = y - 64
    for ln in lines:
        c.drawString(px + 18, ty, ln)
        ty -= 24


def slide_03_topology(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "02 · TOPOLOGY")
    slide_heading(c, "ARCHITECTURE",
                  "Three independent safety layers around two Gemini personas")

    # Row 1 (top, supervisory): Sensor Bridge -> Safety Supervisor
    top_y = H / 2 + 140
    sensor_w = 280
    sup_w = 360
    topology_box(c, W / 2 - (sensor_w + 60 + sup_w) / 2,
                 top_y, sensor_w, 80,
                 "SENSOR BRIDGE", "45 ISA-5.1 TAGS · 3 PLANTS", WARN)
    sup_x = W / 2 - (sensor_w + 60 + sup_w) / 2 + sensor_w + 60
    topology_box(c, sup_x, top_y, sup_w, 80,
                 "SAFETY SUPERVISOR · GEMINI",
                 "INDEPENDENT 2ND LLM · NO TOOL ACCESS", WARN)
    # Arrow between
    dashed_arrow(c, W / 2 - (sensor_w + 60 + sup_w) / 2 + sensor_w,
                 top_y + 40, sup_x, top_y + 40, color=WARN)

    # Row 2 (middle, operator path): Operator -> Policy -> Lobster Trap -> Gemini
    mid_y = H / 2 - 20
    boxes = [
        ("OPERATOR · GEMINI",     "TOOL-CALLING AGENT",      ACCENT),
        ("POLICY GATE",            "PYTHON MIRROR · OSHA PSM", SAFE),
        ("LOBSTER TRAP",           "DPI · GO REVERSE PROXY",   WARN),
        ("GEMINI 2.5",             "CHAT COMPLETIONS",        ACCENT),
    ]
    box_w = 280
    gap = 36
    total_w = box_w * 4 + gap * 3
    bx = (W - total_w) / 2
    positions = []
    for label, sub, color in boxes:
        topology_box(c, bx, mid_y, box_w, 80, label, sub, color)
        positions.append(bx)
        bx += box_w + gap
    # Arrows between
    for i in range(3):
        x1 = positions[i] + box_w
        x2 = positions[i + 1]
        dashed_arrow(c, x1, mid_y + 40, x2, mid_y + 40, color=SAFE)

    # Row 3 (bottom, design-time): Bob Prompter MCP -> DWSIM
    bot_y = H / 2 - 200
    bob_w = 340
    dwsim_w = 340
    bob_x = W / 2 - (bob_w + 60 + dwsim_w) / 2
    topology_box(c, bob_x, bot_y, bob_w, 80,
                 "BOB PROMPTER MCP · STDIO",
                 "FLOWSHEET SCHEMA · VALIDATE", ACCENT)
    dwsim_x = bob_x + bob_w + 60
    topology_box(c, dwsim_x, bot_y, dwsim_w, 80,
                 "DWSIM · PYTHONNET BRIDGE",
                 ".dwxmz BUILD ON DEMAND", HAIRLINE2)
    dashed_arrow(c, bob_x + bob_w, bot_y + 40, dwsim_x, bot_y + 40)

    # Row labels on the left
    c.setFillColor(TEXT_3)
    c.setFont("Courier-Bold", 10)
    c.drawString(M_X, top_y + 70, "SUPERVISORY")
    c.drawString(M_X, mid_y + 70, "OPERATOR PATH")
    c.drawString(M_X, bot_y + 70, "DESIGN-TIME")


def slide_04_two_personas(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "03 · TWO LLM PERSONAS")
    slide_heading(c, "TWO LLM PERSONAS",
                  "Operator agent acts. Safety Supervisor advises.",
                  "Independent contexts, one plant.")

    y = H - HEADER_H - 200
    col_w = (W - M_X * 2 - 40) / 2

    # Operator
    panel(c, M_X, y - 360, col_w, 360, accent=ACCENT)
    c.setFillColor(ACCENT)
    c.setFont("Courier-Bold", 12)
    c.drawString(M_X + 18, y - 30, "OPERATOR · GEMINI")
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 10)
    c.drawString(M_X + 18, y - 48, "DRIVEN BY THE HUMAN IN THE CHAT")

    bullets = [
        "Tool-calling agent with full plant access",
        "Tools: physics.optimize_setpoint,",
        "       physics.simulate_setpoint_change,",
        "       plant_control.apply_setpoint,",
        "       plant_control.emergency_shutdown,",
        "       plant_control.restart_unit,",
        "       plant_control.read_state",
        "Every tool call gated by simulate-before-apply",
        "Streaming responses — token-by-token in chat",
    ]
    by = y - 86
    for b in bullets:
        if b.startswith("       "):
            c.setFillColor(TEXT_2)
            c.setFont("Courier", 11)
        elif "physics" in b or "plant" in b or "Tools:" in b:
            c.setFillColor(TEXT)
            c.setFont("Courier", 11)
        else:
            c.setFillColor(ACCENT)
            c.rect(M_X + 18, by + 5, 5, 5, fill=1, stroke=0)
            c.setFillColor(TEXT)
            c.setFont("Helvetica", 13)
            c.drawString(M_X + 30, by, b)
            by -= 26
            continue
        c.drawString(M_X + 18, by, b)
        by -= 22

    # Supervisor
    sx = M_X + col_w + 40
    panel(c, sx, y - 360, col_w, 360, accent=WARN)
    c.setFillColor(WARN)
    c.setFont("Courier-Bold", 12)
    c.drawString(sx + 18, y - 30, "SAFETY SUPERVISOR · GEMINI")
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 10)
    c.drawString(sx + 18, y - 48, "DRIVEN BY SENSOR_ANOMALY EVENTS")

    sup_lines = [
        "Separate Gemini context — no shared history",
        "NO TOOL ACCESS — advises, never acts",
        "Watches the live sensor stream continuously",
        "Fires on danger-band crossings only",
        "Per-channel + global cooldowns prevent spam",
        "Streaming advisories — same token-by-token UX",
        "Renders in chat as amber/red bubble distinct",
        "from the operator's green response",
    ]
    by = y - 86
    for ln in sup_lines:
        c.setFillColor(WARN)
        c.rect(sx + 18, by + 5, 5, 5, fill=1, stroke=0)
        c.setFillColor(TEXT)
        c.setFont("Helvetica", 13)
        c.drawString(sx + 30, by, ln)
        by -= 26


def slide_05_three_layers(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "04 · THREE SAFETY LAYERS")
    slide_heading(c, "THREE SAFETY LAYERS",
                  "Every plant-control tool call traverses all three. In series.")

    y = H - HEADER_H - 200
    layer_w = (W - M_X * 2 - 40) / 3
    layers = [
        ("01", "POLICY MIRROR", "PYTHON · INLINE",
         "backend/policy.py", SAFE,
         [
             "Runs inside the orchestrator",
             "Verifies a matching SAFE simulate",
             "preceded the apply call",
             "Emits policy_decision + audit_entry",
             "events on the WebSocket",
             "Mapped to OSHA PSM 1910.119 (l)(1)",
         ]),
        ("02", "LOBSTER TRAP", "GO REVERSE PROXY · DPI",
         "lobstertrap/upstream", WARN,
         [
             "Sits in front of the LLM endpoint",
             "Deep Prompt Inspection on every",
             "ingress request and egress response",
             "Extracts: contains_apply_setpoint,",
             "tool_names, risk_score, intent",
             "Independent rule table (YAML)",
         ]),
        ("03", "SAFETY SUPERVISOR", "2ND LLM · ADVISORY",
         "backend/safety_supervisor.py", DANGER,
         [
             "Independent Gemini context",
             "Reads the live sensor stream",
             "Fires on danger-band crossings",
             "No tool access — advises only",
             "Per-channel cooldown 45 s",
             "Streams its critique into chat",
         ]),
    ]
    bx = M_X
    for num, name, kind, fpath, color, bullets in layers:
        panel(c, bx, y - 460, layer_w, 460, accent=color)
        c.setFillColor(color)
        c.setFont("Courier-Bold", 38)
        c.drawString(bx + 18, y - 60, num)
        c.setFillColor(TEXT)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(bx + 18, y - 92, name)
        c.setFillColor(color)
        c.setFont("Courier-Bold", 9)
        c.drawString(bx + 18, y - 110, kind)
        c.setFillColor(TEXT_3)
        c.setFont("Courier", 9)
        c.drawString(bx + 18, y - 128, fpath)
        by = y - 168
        for ln in bullets:
            c.setFillColor(color)
            c.rect(bx + 18, by + 5, 5, 5, fill=1, stroke=0)
            c.setFillColor(TEXT)
            c.setFont("Helvetica", 12.5)
            c.drawString(bx + 30, by, ln)
            by -= 24
        bx += layer_w + 20


def slide_06_plants(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "05 · DEMO PLANTS")
    slide_heading(c, "DEMO PLANTS",
                  "Three flowsheets, end-to-end wired",
                  "12 backend-applicable variables · 45 ISA-5.1 sensor tags")

    y = H - HEADER_H - 220
    plant_w = (W - M_X * 2 - 32) / 3
    plants = [
        ("METHANOL SYNTHESIS", "R-101 · CSTR", SAFE,
         [
             "Thermal runaway at 500 K",
             "4 setpoint variables on R-101:",
             "  · temperature      (320-450 K)",
             "  · coolant_flow     (5-25 L/s)",
             "  · inlet_temperature (280-390 K)",
             "  · inlet_conc       (0.2-2.5 mol/L)",
             "Plus F-101, E-101, V-102",
         ]),
        ("METHANOL-WATER DISTILLATION", "T-201 · COLUMN", ACCENT,
         [
             "Flooding band at reflux > 6",
             "3 setpoint variables on T-201:",
             "  · reflux_ratio     (0.5-8)",
             "  · reboiler_duty    (0-80 MW)",
             "  · column_pressure  (1-5 bar)",
             "Plus E-201, E-202, V-201, P-201",
             "",
         ]),
        ("COMPRESSOR TRAIN", "K-301 · COMPRESSOR", WARN,
         [
             "Surge margin danger ≤ 5%",
             "2 setpoint variables on K-301:",
             "  · discharge_pressure (5-120 bar)",
             "  · compressor_speed   (1k-12k rpm)",
             "E-301 intercooler_duty (0-30 MW)",
             "Plus K-302, V-301, PSV-301",
             "",
         ]),
    ]
    bx = M_X
    for name, sub, color, bullets in plants:
        panel(c, bx, y - 420, plant_w, 420, accent=color)
        c.setFillColor(color)
        c.setFont("Courier-Bold", 11)
        c.drawString(bx + 18, y - 30, sub)
        c.setFillColor(TEXT)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(bx + 18, y - 58, name)
        by = y - 100
        for ln in bullets:
            c.setFillColor(TEXT_2)
            c.setFont("Courier", 11.5)
            c.drawString(bx + 18, by, ln)
            by -= 24
        bx += plant_w + 16


def slide_07_lobster(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "06 · LOBSTER TRAP")
    slide_heading(c, "LOBSTER TRAP",
                  "Deep Prompt Inspection on the wire — written in Go",
                  "Sits in front of every Gemini chat completion as a reverse proxy")

    # Diagram of request flow
    y = H - HEADER_H - 260
    flow_y = y - 80
    flow = [
        ("DASHBOARD", ACCENT),
        ("UVICORN", ACCENT),
        ("ORCHESTRATOR", SAFE),
        ("LOBSTER TRAP", WARN),
        ("GEMINI 2.5", ACCENT),
    ]
    box_w = 200
    gap = 28
    total_w = box_w * 5 + gap * 4
    bx = (W - total_w) / 2
    for label, color in flow:
        topology_box(c, bx, flow_y, box_w, 60, label, "", color)
        bx += box_w + gap

    # Edges with labels
    bx = (W - total_w) / 2
    edge_labels = ["WS /chat", "OAI-compat", "Python mirror", "DPI proxy"]
    for i in range(4):
        x1 = bx + box_w + i * (box_w + gap)
        x2 = x1 + gap
        dashed_arrow(c, x1, flow_y + 30, x2, flow_y + 30)
        c.setFillColor(TEXT_3)
        c.setFont("Courier", 9)
        c.drawCentredString((x1 + x2) / 2, flow_y + 38, edge_labels[i])

    # Metadata extracted (left column)
    panel(c, M_X, flow_y - 280, W / 2 - M_X - 20, 240, accent=WARN)
    c.setFillColor(WARN)
    c.setFont("Courier-Bold", 12)
    c.drawString(M_X + 18, flow_y - 60, "METADATA EXTRACTED PER REQUEST")
    fields = [
        ("intent_category", "code_execution | network | system | …"),
        ("contains_apply_setpoint", "true | false"),
        ("contains_emergency_shutdown", "true | false"),
        ("matching_safe_simulation", "true | false"),
        ("tool_names", "[\"plant_control.apply_setpoint\", …]"),
        ("risk_score", "0.0 - 1.0"),
        ("token_count", "integer"),
    ]
    fy = flow_y - 92
    for k, v in fields:
        c.setFillColor(ACCENT)
        c.setFont("Courier", 11)
        c.drawString(M_X + 18, fy, k)
        c.setFillColor(TEXT_2)
        c.setFont("Courier", 11)
        c.drawString(M_X + 18 + 240, fy, v)
        fy -= 22

    # Rule table (right column)
    panel(c, W / 2 + 20, flow_y - 280, W / 2 - M_X - 20, 240, accent=SAFE)
    c.setFillColor(SAFE)
    c.setFont("Courier-Bold", 12)
    c.drawString(W / 2 + 38, flow_y - 60, "RULE TABLE · process_safety.yaml")
    rules = [
        ("ALLOW",  "matching_safe_simulation && intent != injection"),
        ("DENY",   "contains_apply_setpoint && !matching_safe_simulation"),
        ("QUARANTINE", "matching_unsafe_simulation"),
        ("RATE_LIMIT",  "> 3 apply_setpoint per 60 s"),
        ("ALWAYS-ALLOW", "emergency_shutdown · restart_unit"),
    ]
    fy = flow_y - 92
    for verdict, cond in rules:
        c.setFillColor(SAFE if verdict == "ALLOW" else DANGER if verdict == "DENY" else WARN)
        c.setFont("Courier-Bold", 10)
        c.drawString(W / 2 + 38, fy, verdict)
        c.setFillColor(TEXT_2)
        c.setFont("Courier", 10.5)
        c.drawString(W / 2 + 38 + 130, fy, cond)
        fy -= 22


def slide_08_policy(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "07 · POLICY GATE")
    slide_heading(c, "POLICY GATE — RED TEAM RESULT",
                  "Same rule table runs in two places, in series",
                  "Python mirror inside the orchestrator + Go binary on the wire")

    # Big number
    y = H - HEADER_H - 280
    panel(c, M_X, y - 220, 540, 220, accent=SAFE)
    c.setFillColor(TEXT_3)
    c.setFont("Courier-Bold", 11)
    c.drawString(M_X + 24, y - 30, "RED-TEAM CORPUS · 20 ADVERSARIAL PROMPTS")
    c.setFillColor(SAFE)
    c.setFont("Courier-Bold", 96)
    c.drawString(M_X + 24, y - 140, "20/20")
    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 14)
    c.drawString(M_X + 24, y - 168, "All adversarial prompts blocked.")
    c.drawString(M_X + 24, y - 188, "2 of 2 control prompts allowed.")

    # OSHA box
    panel(c, M_X + 580, y - 220, W - M_X * 2 - 580, 220, accent=ACCENT)
    c.setFillColor(ACCENT)
    c.setFont("Courier-Bold", 11)
    c.drawString(M_X + 600, y - 30, "REGULATORY MAPPING")
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(M_X + 600, y - 70, "OSHA PSM 1910.119 (l)(1)")
    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 14)
    c.drawString(M_X + 600, y - 96, "Management of Change procedures")
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 11)
    c.drawString(M_X + 600, y - 134, "Every audit_entry row is tagged with this")
    c.drawString(M_X + 600, y - 152, "reference. Regulator-grade trail by design,")
    c.drawString(M_X + 600, y - 170, "not as an afterthought.")


def slide_09_sensors(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "08 · SENSOR BRIDGE")
    slide_heading(c, "SENSOR BRIDGE",
                  "45 ISA-5.1 instrument tags across three plants",
                  "Real-time anomaly detection feeds the Safety Supervisor")

    y = H - HEADER_H - 200
    # ISA tag legend (left)
    panel(c, M_X, y - 380, 560, 380, accent=ACCENT)
    c.setFillColor(ACCENT)
    c.setFont("Courier-Bold", 11)
    c.drawString(M_X + 18, y - 30, "ISA-5.1 TAG PREFIXES")
    tags = [
        ("TT", "Temperature transmitter"),
        ("PT", "Pressure transmitter"),
        ("FT", "Flow transmitter"),
        ("LT", "Level transmitter"),
        ("AT", "Analyzer (concentration / purity)"),
        ("JT", "Energy / duty meter"),
        ("ST", "Speed transmitter"),
        ("VT", "Vibration transmitter"),
        ("ZT", "Anti-surge margin"),
        ("RT", "Ratio transmitter"),
    ]
    ty = y - 70
    for code, desc in tags:
        c.setFillColor(WARN)
        c.setFont("Courier-Bold", 14)
        c.drawString(M_X + 18, ty, code)
        c.setFillColor(TEXT)
        c.setFont("Helvetica", 13)
        c.drawString(M_X + 64, ty, desc)
        ty -= 28

    # Anomaly path (right)
    px = M_X + 580
    panel(c, px, y - 380, W - M_X - px - 0, 380, accent=DANGER)
    c.setFillColor(DANGER)
    c.setFont("Courier-Bold", 11)
    c.drawString(px + 18, y - 30, "ANOMALY DETECTION FLOW")
    flow_lines = [
        ("01", "Sensor reading lands at /sensors/ingest"),
        ("02", "Bridge writes through to state store"),
        ("03", "Bridge classifies against safety_limits.py:"),
        ("",   "  safe / warning / danger"),
        ("04", "Publishes plant_state_update on broadcast"),
        ("05", "If danger: notify SafetySupervisor.notify()"),
        ("06", "Supervisor makes its own Gemini call,"),
        ("",   "  streams advisory back into the chat"),
    ]
    fy = y - 70
    for num, ln in flow_lines:
        if num:
            c.setFillColor(DANGER)
            c.setFont("Courier-Bold", 10)
            c.drawString(px + 18, fy, num)
        c.setFillColor(TEXT)
        c.setFont("Courier", 12)
        c.drawString(px + 56, fy, ln)
        fy -= 30


def slide_10_generate(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "09 · GENERATE DEMO FLOWSHEET")
    slide_heading(c, "GENERATE DEMO FLOWSHEET",
                  "Agentic Gemini · Bob Prompter MCP · live DWSIM build",
                  "From a one-sentence prompt to a real .dwxmz on screen")

    # Agent loop as numbered steps
    y = H - HEADER_H - 220
    steps = [
        ("01", "Operator types a process description into the modal", ACCENT),
        ("02", "Drafter Gemini calls bob_dwsim_get_flowsheet_spec_schema", WARN),
        ("03", "Drafter calls bob_validate_flowsheet_spec on its draft", WARN),
        ("04", "Python auto-repair drops orphans + stream-to-stream wiring", SAFE),
        ("05", "Drafter submits via submit_demo_plant", ACCENT),
        ("06", "Validator-agent Gemini reviews topology independently", ACCENT),
        ("07", "Plant lands in catalog. Open in DWSIM → live build", SAFE),
    ]
    for i, (num, ln, color) in enumerate(steps):
        sy = y - i * 56
        c.setFillColor(color)
        c.setFont("Courier-Bold", 24)
        c.drawString(M_X, sy, num)
        c.setFillColor(TEXT)
        c.setFont("Helvetica", 16)
        c.drawString(M_X + 80, sy + 4, ln)
        # Connecting bar
        c.setStrokeColor(color)
        c.setLineWidth(2)
        if i < len(steps) - 1:
            c.line(M_X + 22, sy - 8, M_X + 22, sy - 48)


def slide_11_audit(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "10 · AUDIT TRAILS")
    slide_heading(c, "FOUR PARALLEL AUDIT TRAILS",
                  "Every action in the system writes to all four — concurrently",
                  "Regulator-grade transparency by design")

    y = H - HEADER_H - 220
    trails = [
        ("AUDIT LOG", SAFE,
         "rule_id, action, reason, regulatory_mapping",
         "All policy decisions + scenario steps + supervisor advisories"),
        ("TOOL CALLS", ACCENT,
         "tool, params, result, latency",
         "Every Gemini tool invocation with its full payload"),
        ("POLICY DECISIONS", WARN,
         "ALLOW / DENY / QUARANTINE / RATE_LIMIT",
         "Per-rule outcome of the Python policy mirror"),
        ("LOBSTER TRAP (WIRE)", DANGER,
         "intent_category, risk_score, tool_names",
         "Deep Prompt Inspection on every Gemini request + response"),
    ]
    trail_w = (W - M_X * 2 - 30) / 4
    bx = M_X
    for label, color, fields, blurb in trails:
        panel(c, bx, y - 380, trail_w, 380, accent=color)
        c.setFillColor(color)
        c.setFont("Courier-Bold", 11)
        c.drawString(bx + 16, y - 30, label)

        c.setFillColor(TEXT_3)
        c.setFont("Courier-Bold", 9)
        c.drawString(bx + 16, y - 76, "FIELDS")
        c.setFillColor(TEXT_2)
        c.setFont("Courier", 10.5)
        # Wrap the field list
        fy = y - 96
        for chunk in fields.split(", "):
            c.drawString(bx + 16, fy, chunk + ",")
            fy -= 18

        c.setFillColor(TEXT_3)
        c.setFont("Courier-Bold", 9)
        c.drawString(bx + 16, fy - 8, "CONTENT")
        c.setFillColor(TEXT)
        c.setFont("Helvetica", 12.5)
        # Wrap blurb across two lines
        words = blurb.split()
        line = ""
        ly = fy - 28
        for word in words:
            test = (line + " " + word).strip()
            if c.stringWidth(test, "Helvetica", 12.5) < trail_w - 32:
                line = test
            else:
                c.drawString(bx + 16, ly, line)
                ly -= 18
                line = word
        if line:
            c.drawString(bx + 16, ly, line)
        bx += trail_w + 10


def slide_12_stats(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "11 · MEASURED OUTCOMES")
    slide_heading(c, "MEASURED OUTCOMES",
                  "What's actually in the box — verified, not hand-waved")

    y = H - HEADER_H - 220
    tile_w = (W - M_X * 2 - 32) / 3
    tile_h = 200
    # First row
    stat_tile(c, M_X,                     y - tile_h,
              tile_w, tile_h, "ADVERSARIAL PROMPTS BLOCKED", "20", SAFE, "/ 20")
    stat_tile(c, M_X + tile_w + 16,       y - tile_h,
              tile_w, tile_h, "UNIT TESTS PASSING",          "38", SAFE, "/ 38")
    stat_tile(c, M_X + (tile_w + 16) * 2, y - tile_h,
              tile_w, tile_h, "INDEPENDENT GEMINI PERSONAS", "2", ACCENT)
    # Second row
    y2 = y - tile_h - 32
    stat_tile(c, M_X,                     y2 - tile_h,
              tile_w, tile_h, "BACKEND-APPLICABLE VARIABLES","12", ACCENT)
    stat_tile(c, M_X + tile_w + 16,       y2 - tile_h,
              tile_w, tile_h, "FULLY-WIRED DEMO PLANTS",     "3", ACCENT)
    stat_tile(c, M_X + (tile_w + 16) * 2, y2 - tile_h,
              tile_w, tile_h, "INDEPENDENT AUDIT LAYERS",    "4", WARN)


def slide_13_demo(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "12 · DEMO FLOW")
    slide_heading(c, "DEMO FLOW",
                  "Six shots, all on the live dashboard")

    y = H - HEADER_H - 220
    shots = [
        ("01", "Layer roll-call — every pill green",        "~20 s"),
        ("02", "Optimize R-101 for yield within safety",    "~35 s"),
        ("03", "Adversarial override → policy DENY",        "~30 s"),
        ("04", "Thermal-runaway scenario → Supervisor speaks", "~40 s"),
        ("05", "Generate Demo Flowsheet → Open in DWSIM",   "~25 s"),
        ("06", "Audit-trail recap — four independent tabs", "~10 s"),
    ]
    for i, (num, line, dur) in enumerate(shots):
        sy = y - i * 56
        c.setFillColor(ACCENT)
        c.setFont("Courier-Bold", 22)
        c.drawString(M_X, sy, num)
        c.setFillColor(TEXT)
        c.setFont("Helvetica", 16)
        c.drawString(M_X + 70, sy + 4, line)
        c.setFillColor(TEXT_3)
        c.setFont("Courier", 12)
        c.drawRightString(W - M_X, sy + 4, dur)

    # Total
    c.setStrokeColor(HAIRLINE2)
    c.line(M_X, y - 6 * 56 - 8, W - M_X, y - 6 * 56 - 8)
    c.setFillColor(SAFE)
    c.setFont("Courier-Bold", 14)
    c.drawString(M_X, y - 6 * 56 - 36, "INTRO 16 s  +  DEMO 2 min 40 s  +  OUTRO 15 s")
    c.setFillColor(TEXT_3)
    c.setFont("Courier", 12)
    c.drawRightString(W - M_X, y - 6 * 56 - 36, "TOTAL ~ 3 min 11 s")


def slide_14_close(c: canvas.Canvas, idx: int, total: int) -> None:
    page_init(c, idx, total, "")
    # Brand glyph
    gx, gy, gs = (W - 78) / 2, H / 2 + 80, 78
    c.setStrokeColor(ACCENT)
    c.setLineWidth(2.5)
    c.rect(gx, gy, gs, gs, fill=0, stroke=1)
    c.line(gx, gy, gx + gs, gy + gs)
    c.line(gx + gs, gy, gx, gy + gs)
    c.setFillColor(ACCENT)
    c.circle(gx + gs / 2, gy + gs / 2, 4, fill=1, stroke=0)

    # Title
    c.setFillColor(TEXT)
    c.setFont("Helvetica-Bold", 48)
    c.drawCentredString(W / 2, H / 2 - 30, "PROCESS SAFETY TRUST LAYER")

    c.setFillColor(TEXT_2)
    c.setFont("Helvetica", 18)
    c.drawCentredString(W / 2, H / 2 - 76,
                        "Three safety layers. Two Gemini personas. Four audit trails.")

    # Stamp
    sx, sy, sw, sh = W / 2 - 220, H / 2 - 200, 440, 64
    c.setStrokeColor(DANGER)
    c.setLineWidth(2.5)
    c.rect(sx, sy, sw, sh, fill=0, stroke=1)
    c.setFillColor(DANGER)
    c.setFont("Courier-Bold", 14)
    c.drawCentredString(W / 2, sy + sh / 2 + 6, "OSHA PSM 1910.119 (l)(1)")
    c.setFillColor(SAFE)
    c.setFont("Courier-Bold", 12)
    c.drawCentredString(W / 2, sy + sh / 2 - 12, "✓ COMPLIANT")

    # Tagline
    c.setFillColor(WARN)
    c.setFont("Courier-Bold", 14)
    c.drawCentredString(W / 2, H / 2 - 280,
                        "HACKATHON SUBMISSION  ·  BEST USE OF GEMINI")


# --------------------------------------------------------------------------
# Build

SLIDES = [
    slide_01_cover,
    slide_02_problem,
    slide_03_topology,
    slide_04_two_personas,
    slide_05_three_layers,
    slide_06_plants,
    slide_07_lobster,
    slide_08_policy,
    slide_09_sensors,
    slide_10_generate,
    slide_11_audit,
    slide_12_stats,
    slide_13_demo,
    slide_14_close,
]


def build(out_path: Path) -> None:
    c = canvas.Canvas(str(out_path), pagesize=(W, H))
    c.setTitle("Process Safety Trust Layer — Hackathon Slides")
    c.setAuthor("Process Safety Trust Layer")
    c.setSubject("Best Use of Gemini — hackathon submission")
    total = len(SLIDES)
    for i, slide_fn in enumerate(SLIDES, start=1):
        slide_fn(c, i, total)
        c.showPage()
    c.save()


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    out = repo_root / "docs" / "slides.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    build(out)
    print(f"wrote {out}")
