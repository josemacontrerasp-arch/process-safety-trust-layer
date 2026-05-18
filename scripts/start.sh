#!/bin/sh
# Container entrypoint for Hugging Face Spaces.
#
# Runs Lobster Trap (Go reverse-proxy with Deep Prompt Inspection) on :8080
# in front of Gemini's OAI-compatible endpoint, then starts uvicorn on
# :7860 (the port HF Spaces proxies). The backend reads LOBSTERTRAP_URL
# from the environment and routes the operator agent's traffic through
# the proxy.
#
# GEMINI_API_KEY must be set as a Space Secret. If missing, the operator
# agent falls back to MockBackend (the dashboard still works, but the
# chat responses are heuristic instead of real Gemini).

set -eu

# Lobster Trap as a background sidecar. Output goes to the container log.
lobstertrap serve \
    --policy /app/lobstertrap/policies/process_safety.yaml \
    --listen :8080 \
    --backend https://generativelanguage.googleapis.com/v1beta/openai &

# Give the proxy a moment to bind before uvicorn starts hitting it.
sleep 1

# Foreground process — exits when uvicorn dies, which is what HF Spaces
# tracks for liveness.
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port 7860
