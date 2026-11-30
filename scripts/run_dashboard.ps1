$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Frontend = Join-Path $ProjectRoot "frontend"

if (-not (Test-Path $Python)) {
    throw "Virtual environment not found. Run scripts\setup.ps1 first."
}

if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    throw "Frontend dependencies not found. Run scripts\setup.ps1 first."
}

Set-Location $Frontend
& npm.cmd run dev
