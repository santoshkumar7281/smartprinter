# ==============================================================================
# SmartPrinter Local Full-Stack Launcher (Backend API + Web App + Desktop App)
# Usage: .\start_smartprinter.ps1
# ==============================================================================
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

Write-Host "Starting SmartPrinter Platform..." -ForegroundColor Cyan

# 1. Run Alembic migrations and start FastAPI Backend
$BackendPython = Join-Path $Root "backend\.venv\Scripts\python.exe"
$BackendUvicorn = Join-Path $Root "backend\.venv\Scripts\uvicorn.exe"
$BackendAlembic = Join-Path $Root "backend\.venv\Scripts\alembic.exe"

if (-not (Test-Path $BackendUvicorn)) {
    throw "Backend virtual environment not found. Follow README.md setup steps."
}

Push-Location (Join-Path $Root "backend")
& $BackendAlembic upgrade head
Pop-Location

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\backend'; & '$BackendUvicorn' app.main:app --host 127.0.0.1 --port 8000 --reload"
) -WindowStyle Normal

# 2. Start Vite Web Frontend
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$Root\web'; npm run dev"
) -WindowStyle Normal

Start-Sleep -Seconds 3

# 3. Start Windows Desktop Application
$DesktopPython = Join-Path $Root "desktop\.venv\Scripts\python.exe"
if (Test-Path $DesktopPython) {
    Start-Process -FilePath $DesktopPython -ArgumentList @("main.py") -WorkingDirectory (Join-Path $Root "desktop")
}

Write-Host ""
Write-Host "SmartPrinter services launched:" -ForegroundColor Green
Write-Host "  Backend API & Docs : http://127.0.0.1:8000/docs"
Write-Host "  Marketing & Portal : http://localhost:5173"
Write-Host "  Demo Shop QR Page  : http://localhost:5173/s/apex-xerox-pune"
Write-Host "  Windows Desktop    : Launching PySide6 Desktop App..."
