# start-dev.ps1
# One-shot launcher for the Test Case Management Platform dev environment
# (backend on :8000 + frontend on :5173).
#
# Usage:  powershell -ExecutionPolicy Bypass -File .\start-dev.ps1
#         powershell -ExecutionPolicy Bypass -File .\start-dev.ps1 -Bind 127.0.0.1
#
# Each service opens its own window; closing that window stops that service.
#
# -Bind defaults to 0.0.0.0, matching this project's existing convention
# (vite.config.ts sets host '0.0.0.0' and backend/README.md uses --host 0.0.0.0),
# so other machines on the LAN can reach the app. The API has NO authentication,
# so pass -Bind 127.0.0.1 if you only need it on this machine.
#
# NOTE: messages are intentionally ASCII-only. PowerShell 5.1 reads BOM-less
#       .ps1 files as ANSI, which would garble non-ASCII console output.
#
# This script deliberately avoids three pitfalls found the hard way:
#   1. Node version: vite 8 / rolldown declare engines.node ^20.19.0 || >=22.12.0.
#      An older Node (e.g. the 16.x in C:\Program Files\nodejs) crashes with
#      "does not provide an export named 'styleText'". We gate on the version
#      and auto-pick a suitable binary instead of trusting PATH blindly.
#   2. Backend: do NOT use .venv\Scripts\uvicorn.exe (it exited silently in a
#      non-interactive shell). Use `python -m uvicorn` instead - equivalent,
#      but stable in both interactive and non-interactive contexts.
#   3. Frontend: do NOT go through the `npm run dev` wrapper when launching from
#      a script - its vite child was reaped. Call node on vite.js directly.

param(
    [string]$Bind = "0.0.0.0"
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

$backendDir  = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"
$venvPy      = Join-Path $backendDir ".venv\Scripts\python.exe"
$viteJs      = Join-Path $frontendDir "node_modules\vite\bin\vite.js"

# ---------- helpers ----------
# vite 8 + rolldown need node ^20.19.0 || >=22.12.0 (Node 21 is NOT in range).
function Test-NodeVersionOk {
    param([string]$Exe)
    if (-not $Exe) { return $false }
    if (-not (Test-Path $Exe)) { return $false }
    try { $raw = (& $Exe --version 2>&1 | Select-Object -First 1) } catch { return $false }
    if ($raw -notmatch '^v(\d+)\.(\d+)\.') { return $false }
    $major = [int]$Matches[1]; $minor = [int]$Matches[2]
    if ($major -eq 20 -and $minor -ge 19) { return $true }
    if ($major -gt 22) { return $true }
    if ($major -eq 22 -and $minor -ge 12) { return $true }
    return $false
}

function Get-NodeVersionString {
    param([string]$Exe)
    try { return ((& $Exe --version 2>&1 | Select-Object -First 1) -replace '^v', '') } catch { return "unknown" }
}

# ---------- preflight: python venv ----------
if (-not (Test-Path $venvPy)) {
    Write-Host "[X] Python venv not found: $venvPy" -ForegroundColor Red
    Write-Host "    Run in backend\ :  python -m venv .venv"
    Write-Host "    Then            :  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

# ---------- preflight: node_modules ----------
if (-not (Test-Path (Join-Path $frontendDir "node_modules"))) {
    Write-Host "[X] frontend\node_modules not found." -ForegroundColor Red
    Write-Host "    Run 'npm install' in frontend\ first (with Node 20.19+/22.12+)."
    exit 1
}

# ---------- preflight: node version ----------
$onPath = Get-Command node -ErrorAction SilentlyContinue
$candidates = @()
if ($onPath) { $candidates += $onPath.Source }
$managedRoot = Join-Path $env:USERPROFILE ".workbuddy\binaries\node\versions"
if (Test-Path $managedRoot) {
    $candidates += (Get-ChildItem -Path $managedRoot -Filter "node.exe" -Recurse -Depth 3 -ErrorAction SilentlyContinue |
                    ForEach-Object { $_.FullName })
}
$candidates += "C:\Program Files\nodejs\node.exe"

$nodeExe = $null
foreach ($c in $candidates) {
    if (Test-NodeVersionOk $c) { $nodeExe = $c; break }
}

if (-not $nodeExe) {
    Write-Host "[X] No suitable Node.js found." -ForegroundColor Red
    Write-Host "    vite 8 / rolldown require Node ^20.19.0 || >=22.12.0."
    if ($onPath) {
        Write-Host ("    'node' on PATH is v" + (Get-NodeVersionString $onPath.Source) + "  (" + $onPath.Source + ")") -ForegroundColor Yellow
    }
    Write-Host "    Install Node 22 LTS, e.g.:  winget install OpenJS.NodeJS.LTS"
    exit 1
}
Write-Host ("[i] node v" + (Get-NodeVersionString $nodeExe)) -ForegroundColor DarkGray
Write-Host ("    " + $nodeExe) -ForegroundColor DarkGray

# ---------- preflight: database ----------
if (-not (Test-Path (Join-Path $backendDir "data\app.db"))) {
    Write-Host "[!] data\app.db missing - seeding the database..." -ForegroundColor Yellow
    Push-Location $backendDir
    & $venvPy "scripts\seed.py"
    Pop-Location
}

# ---------- start backend ----------
$backendArgs = @("-m", "uvicorn", "app.main:app", "--host", $Bind, "--port", "8000")
Write-Host "[>] starting backend on ${Bind}:8000 ..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath $venvPy -ArgumentList $backendArgs `
    -WorkingDirectory $backendDir -PassThru

# ---------- start frontend ----------
if (-not (Test-Path $viteJs)) {
    Write-Host "[X] vite.js not found: $viteJs" -ForegroundColor Red
    Write-Host "    Re-run 'npm install' in frontend\."
    Stop-Process -Id $backendProc.Id -ErrorAction SilentlyContinue
    exit 1
}
$frontendArgs = @($viteJs, "--host", $Bind, "--port", "5173")
Write-Host "[>] starting frontend on ${Bind}:5173 ..." -ForegroundColor Cyan
$frontendProc = Start-Process -FilePath $nodeExe -ArgumentList $frontendArgs `
    -WorkingDirectory $frontendDir -PassThru

# ---------- wait until ready ----------
$ok = $false
for ($i = 1; $i -le 30; $i++) {
    Start-Sleep -Milliseconds 800
    try {
        $null = Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 2
        $null = Invoke-WebRequest "http://127.0.0.1:5173/"          -UseBasicParsing -TimeoutSec 2
        $ok = $true; break
    } catch { }
}

Write-Host ""
if ($ok) {
    Write-Host "[OK] all services are up" -ForegroundColor Green
} else {
    Write-Host "[!] timed out waiting; services may still be starting - check their windows" -ForegroundColor Yellow
}
Write-Host ""
Write-Host "  App        : http://127.0.0.1:5173/"
Write-Host "  API docs   : http://127.0.0.1:8000/docs"
Write-Host "  Health     : http://127.0.0.1:8000/health"
Write-Host ""
Write-Host "  backend PID $($backendProc.Id) / frontend PID $($frontendProc.Id)" -ForegroundColor DarkGray
Write-Host "  Stop       : close the two windows, or run" -ForegroundColor DarkGray
Write-Host "               Stop-Process -Id $($backendProc.Id),$($frontendProc.Id)" -ForegroundColor DarkGray
