# Start the Lobster Trap Go proxy in front of Gemini (submission mode) or
# OpenAI (only useful if you're re-recording — recording mode is archived).
#
# Usage from PowerShell:
#   .\scripts\start_lobstertrap.ps1                  # Gemini (hackathon submission, DEFAULT)
#   .\scripts\start_lobstertrap.ps1 -Provider openai # OpenAI (recording-mode archive only)
#
# Leave this running in its own terminal. Then start uvicorn in a second
# terminal (.\.venv\Scripts\Activate.ps1 ; python -m uvicorn backend.main:app).

param(
    [ValidateSet("gemini", "openai")]
    [string]$Provider = "gemini",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $repo "lobstertrap\upstream\lobstertrap.exe"
$policy = Join-Path $repo "lobstertrap\policies\process_safety.yaml"

if (-not (Test-Path $exe)) {
    Write-Host "lobstertrap.exe not found at $exe" -ForegroundColor Red
    Write-Host "Build it first: cd lobstertrap/upstream && go build -o lobstertrap.exe ." -ForegroundColor Yellow
    exit 1
}

if ($Provider -eq "openai") {
    $backend = "https://api.openai.com"
    Write-Host "Starting Lobster Trap on :$Port -> $backend (OpenAI)" -ForegroundColor Cyan
    Write-Host "Make sure .env has OPENAI_API_KEY set and LOBSTERTRAP_URL=http://localhost:$Port" -ForegroundColor Yellow
} else {
    $backend = "https://generativelanguage.googleapis.com/v1beta/openai"
    Write-Host "Starting Lobster Trap on :$Port -> $backend (Gemini)" -ForegroundColor Cyan
    Write-Host "Make sure .env has GEMINI_API_KEY set (clear OPENAI_API_KEY) and LOBSTERTRAP_URL=http://localhost:$Port" -ForegroundColor Yellow
}

& $exe serve --policy $policy --listen ":$Port" --backend $backend
