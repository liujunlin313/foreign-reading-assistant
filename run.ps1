param(
    [ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$LanIp,
    [switch]$LocalOnly,
    [switch]$OpenFirewall,
    [ValidateRange(1,65535)][int]$HttpPort = 8780,
    [ValidateRange(1,65535)][int]$HttpsPort = 8443,
    [Guid]$BackgroundSession = [Guid]::Empty
)
$ErrorActionPreference = 'Stop'
$state = Join-Path $PSScriptRoot '.reader-local'
[void][IO.Directory]::CreateDirectory($state)
$reader = Join-Path $PSScriptRoot 'deploy\reader.ps1'
if ($BackgroundSession -eq [Guid]::Empty) {
    $session = [Guid]::NewGuid()
    $argsList = @('-NoProfile','-File', ('"' + $PSCommandPath + '"'), '-BackgroundSession', $session,
                  '-HttpPort', $HttpPort, '-HttpsPort', $HttpsPort)
    if ($LanIp) { $argsList += @('-LanIp', $LanIp) }
    if ($LocalOnly) { $argsList += '-LocalOnly' }
    if ($OpenFirewall) { $argsList += '-OpenFirewall' }
    $receipt = Join-Path $state "launch-$session.txt"
    $worker = Start-Process -FilePath (Get-Process -Id $PID).Path -ArgumentList $argsList -WindowStyle Hidden -PassThru
    Write-Host 'Starting the reader in the background. The browser will open when it is ready.'
    while (!$worker.HasExited -and !(Test-Path -LiteralPath $receipt)) { Start-Sleep -Milliseconds 400 }
    if (!(Test-Path -LiteralPath $receipt)) { throw 'The launcher exited before the reader was ready.' }
    $result = Get-Content -LiteralPath $receipt -Raw -Encoding UTF8
    Remove-Item -LiteralPath $receipt
    if (!$result.StartsWith('https://')) { throw $result }
    Write-Host "Reader: $result"
    Write-Host "Phone QR: $(Join-Path $state 'join.html')"
    return
}
$receipt = Join-Path $state "launch-$BackgroundSession.txt"
function Report-Startup([string]$message) {
    [IO.File]::WriteAllText("$receipt.tmp", $message)
    [IO.File]::Move("$receipt.tmp", $receipt)
}
try {
    $options = @{HttpPort=$HttpPort; HttpsPort=$HttpsPort; LocalOnly=$LocalOnly; OpenFirewall=$OpenFirewall}
    if ($LanIp) { $options.LanIp = $LanIp }
    & $reader start @options
    $network = ConvertFrom-StringData (Get-Content (Join-Path $state 'network.env') -Raw)
    $address = "https://$($network.LAN_IP):$($network.HTTPS_PORT)"
    Start-Process -FilePath $address
    Report-Startup $address
} catch {
    Report-Startup $_.Exception.Message
    exit 1
}
