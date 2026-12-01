$ErrorActionPreference = "Stop"
$Backend = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Backend
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Virtual environment missing. Run scripts\windows_setup.ps1 first." }
& $Python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
