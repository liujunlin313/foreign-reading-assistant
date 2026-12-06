<#
.SYNOPSIS
    Stop the native PostgreSQL book database started by the development scripts.
#>

param([string]$PostgresBin = 'C:\Program Files\PostgreSQL\18\bin')
$ErrorActionPreference = 'Stop'
$cluster = Join-Path $PSScriptRoot 'data/postgres'
& (Join-Path $PostgresBin 'pg_ctl.exe') -D $cluster -m fast -w stop
exit $LASTEXITCODE
