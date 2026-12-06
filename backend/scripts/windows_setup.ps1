<#
.SYNOPSIS
    Prepare the backend development environment and install its Python dependencies.
#>
param(
    [string]$PythonExe = "py",
    [string[]]$PythonArgs = @("-3.12")
)
$ErrorActionPreference = "Stop"
$Backend = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Backend

Write-Host "== LinguaFlow Windows setup ==" -ForegroundColor Cyan
$pyArgs = @($PythonArgs) + @("--version")
& $PythonExe @pyArgs
if ($LASTEXITCODE -ne 0) {
    throw "Python launcher failed. Install Python 3.11/3.12 or rerun with -PythonExe python -PythonArgs @()."
}

$VenvPython = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating virtual environment..."
    $createArgs = @($PythonArgs) + @("-m", "venv", ".venv")
    & $PythonExe @createArgs
    if ($LASTEXITCODE -ne 0) { throw "venv creation failed." }
}

Write-Host "Installing dependencies..."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $VenvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "dependency installation failed." }

$EnvExample = Join-Path $Backend ".env.example"
$EnvFile = Join-Path $Backend ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Created backend\.env from .env.example. Add your API key locally; never share it." -ForegroundColor Yellow
} else {
    Write-Host "Existing .env preserved."
}

Write-Host "Running Alembic migration..."
& $VenvPython -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Alembic migration failed. Check DATABASE_URL and the error above." }

Write-Host "Setup completed. Next: edit .env, then run windows_verify.ps1." -ForegroundColor Green
