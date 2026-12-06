<#
.SYNOPSIS
    Run the book library CLI with the project Python environment.
#>

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw 'Project environment missing. Follow the installation instructions in README.md.'
}
Push-Location -LiteralPath $root
try {
    & $python -B -m reader @args
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
