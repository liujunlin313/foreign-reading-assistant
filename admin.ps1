<#
.SYNOPSIS
    Open a short-lived account administration session on the deployment host.
#>
$ErrorActionPreference = 'Stop'
$state = Join-Path $PSScriptRoot '.reader-local'
$net = Join-Path $state 'network.env'
function Get-ReaderPort {
    $network = ConvertFrom-StringData (Get-Content -LiteralPath $net -Raw)
    return [int]$network.HTTP_PORT
}
function Test-Reader {
    if (!(Test-Path -LiteralPath $net)) { return $false }
    try {
        $health = Invoke-RestMethod -TimeoutSec 3 -Uri "http://127.0.0.1:$(Get-ReaderPort)/api/v1/system/health"
        return $health.data.service -eq 'linguaflow'
    } catch { return $false }
}
if (!(Test-Reader)) { & (Join-Path $PSScriptRoot 'run.ps1') }
Push-Location $PSScriptRoot
try {
    $ticket = & docker compose --env-file (Join-Path $state 'db.env') --env-file (Join-Path $state 'app.env') --env-file $net -f (Join-Path $PSScriptRoot 'compose.yaml') exec -T web python -m scripts.open_admin
    if ($LASTEXITCODE -ne 0 -or $ticket -notmatch '^[A-Za-z0-9_-]{43}$') { throw 'Unable to open the local account console.' }
    try { Start-Process -FilePath "http://127.0.0.1:$(Get-ReaderPort)/admin#$ticket" }
    catch { throw 'Unable to open the account console in your default browser. Check your browser and retry.' }
} finally {
    Pop-Location
}
