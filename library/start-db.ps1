<#
.SYNOPSIS
    Start the native PostgreSQL book database for development outside Docker.
#>

param([string]$PostgresBin = 'C:\Program Files\PostgreSQL\18\bin')
$ErrorActionPreference = 'Stop'
$cluster = Join-Path $PSScriptRoot 'data/postgres'
if (!(Test-Path -LiteralPath (Join-Path $cluster 'PG_VERSION'))) {
    throw 'Project PostgreSQL cluster does not exist. See README.md.'
}
$pgctl = Join-Path $PostgresBin 'pg_ctl.exe'
& $pgctl -D $cluster status | Out-Null
if ($LASTEXITCODE -eq 0) {
    'Reader PostgreSQL is running.'
    exit 0
}
& $pgctl -D $cluster -l (Join-Path $PSScriptRoot 'data/postgres.log') -o '-h 127.0.0.1 -p 55432' -w start
exit $LASTEXITCODE
