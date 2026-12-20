$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    & $venvPython -m pip install -r requirements.txt | Out-Null
    . (Join-Path $projectRoot ".venv\Scripts\Activate.ps1")
}
else {
    Write-Host "No .venv found. Creating one..." -ForegroundColor Yellow
    python -m venv .venv
    & (Join-Path $projectRoot ".venv\Scripts\python.exe") -m pip install -r requirements.txt | Out-Null
    . (Join-Path $projectRoot ".venv\Scripts\Activate.ps1")
}

if (-not $env:PORT) { $env:PORT = "5000" }
if (-not $env:FLASK_DEBUG) { $env:FLASK_DEBUG = "1" }

Write-Host "Starting PG Buddy on port $env:PORT" -ForegroundColor Green
python app.py
