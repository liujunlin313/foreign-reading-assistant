<#
.SYNOPSIS
    Check the backend environment and run its local verification steps.
#>
$ErrorActionPreference = "Stop"
$Backend = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Backend
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Virtual environment missing. Run scripts\windows_setup.ps1 first." }

Write-Host "== Python ==" -ForegroundColor Cyan
& $Python --version
if ($LASTEXITCODE -ne 0) { throw "Python check failed." }

Write-Host "== Safe environment check ==" -ForegroundColor Cyan
& $Python .\scripts\check_env.py
if ($LASTEXITCODE -ne 0) { throw "Environment check failed." }

Write-Host "== Compile ==" -ForegroundColor Cyan
& $Python -m compileall app
if ($LASTEXITCODE -ne 0) { throw "Compile check failed." }

Write-Host "== Tests ==" -ForegroundColor Cyan
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Pytest failed." }

Write-Host "== Alembic current ==" -ForegroundColor Cyan
& $Python -m alembic current
if ($LASTEXITCODE -ne 0) { throw "Alembic current failed." }

Write-Host "Verification completed. This script does not claim a live DeepSeek test." -ForegroundColor Green
