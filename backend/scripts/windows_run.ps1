<#
.SYNOPSIS
    Run the FastAPI development server in the backend virtual environment.
#>
param([string]$BindAddress = "127.0.0.1", [int]$Port = 8000)
$ErrorActionPreference = "Stop"
$Backend = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Backend
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Virtual environment missing. Run scripts\windows_setup.ps1 first." }
& $Python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {throw "Database migration failed."}
& $Python -m scripts.public_catalog seed
if ($LASTEXITCODE -ne 0) {throw "Public catalog import failed."}
& $Python -m uvicorn app.main:app --reload --host $BindAddress --port $Port
