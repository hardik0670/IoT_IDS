$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VirtualEnvironment = Join-Path $ProjectRoot ".venv"
$Python = Join-Path $VirtualEnvironment "Scripts\python.exe"

if (-not (Test-Path $Python)) {
    py -3.12 -m venv $VirtualEnvironment
}

& $Python -m pip install --upgrade pip
& $Python -m pip install -e "$ProjectRoot[dev]"
& $Python -m iot_ai_ids.cli init

$Npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $Npm) {
    throw "Node.js/npm was not found. Install Node.js 20 or newer, then rerun setup."
}

Push-Location (Join-Path $ProjectRoot "frontend")
try {
    & npm.cmd install
}
finally {
    Pop-Location
}

Write-Output "IoT AI IDS is ready. Run scripts\run_dashboard.ps1 to start the dashboard."
