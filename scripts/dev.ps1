# Start Twiggy Genie backend (+ /mcp) and frontend dev servers on Windows
param(
    [switch]$BackendOnly,
    [switch]$FrontendOnly
)

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not $FrontendOnly) {
    Write-Host "Seeding database (idempotent)..." -ForegroundColor Cyan
    & $Python (Join-Path $Root "scripts\seed_db.py")

    Write-Host "Starting Twiggy Genie FastAPI + MCP Server on http://127.0.0.1:8000 (MCP at /mcp)..." -ForegroundColor Green
    if ($BackendOnly) {
        Set-Location $Root
        & $Python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
        exit $LASTEXITCODE
    } else {
        Start-Process -FilePath $Python -ArgumentList "-m","uvicorn","backend.app.main:app","--host","0.0.0.0","--port","8000","--reload" -WorkingDirectory $Root
    }
}

if (-not $BackendOnly) {
    Write-Host "Starting Twiggy Genie Frontend on http://localhost:5173..." -ForegroundColor Green
    Set-Location (Join-Path $Root "frontend")
    npm run dev
}
