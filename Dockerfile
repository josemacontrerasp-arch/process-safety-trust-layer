# syntax=docker/dockerfile:1.6

# Two-stage build for Hugging Face Spaces (Docker SDK):
#   1. Build the Lobster Trap Go reverse-proxy binary for linux/amd64.
#   2. Run uvicorn + Lobster Trap together in a slim Python image.
#
# The host on Spaces is Linux, so the Windows-only DWSIM rigorous tier
# (pythonnet + DWSIM .NET DLLs + BOBPROMPTER) is not available — the
# fast-tier physics, policy gate, audit trail, Lobster Trap DPI, and
# Gemini chat all run normally. The DWSIM features degrade gracefully:
# physics.simulate_setpoint_change(use_rigorous=True) reports
# `status: "unavailable"` and the dashboard's "Open in DWSIM" launcher
# is hidden when no DWSIM install is detected.

# -----------------------------------------------------------------------------
# Stage 1: build the Go Lobster Trap binary
# -----------------------------------------------------------------------------
FROM golang:1.22-bookworm AS lobstertrap-build
WORKDIR /src
COPY lobstertrap/upstream/go.mod lobstertrap/upstream/go.sum ./
RUN go mod download
COPY lobstertrap/upstream/ ./
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 \
    go build -trimpath -ldflags="-s -w" -o /out/lobstertrap .

# -----------------------------------------------------------------------------
# Stage 2: Python runtime
# -----------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    LOBSTERTRAP_URL=http://localhost:8080 \
    RED_TEAM_MODEL=gemini-2.5-flash

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --from=lobstertrap-build /out/lobstertrap /usr/local/bin/lobstertrap
COPY lobstertrap/policies/ /app/lobstertrap/policies/

COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY physics_mcp/ /app/physics_mcp/
COPY plant_control_mcp/ /app/plant_control_mcp/
COPY scripts/start.sh /app/start.sh
RUN chmod +x /app/start.sh

EXPOSE 7860
CMD ["/app/start.sh"]
