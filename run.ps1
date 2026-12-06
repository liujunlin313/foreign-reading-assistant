<#
.SYNOPSIS
    Start the desktop reader and monitor page heartbeats before stopping its services.
#>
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
    $shellName = if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh.exe' } else { 'powershell.exe' }
    $worker = Start-Process -FilePath (Join-Path $PSHOME $shellName) -ArgumentList $argsList -WindowStyle Hidden -PassThru
    Write-Host 'Starting the reader in the background. The browser will open when it is ready.'
    while (!$worker.HasExited -and !(Test-Path -LiteralPath $receipt)) { Start-Sleep -Milliseconds 400 }
    if (!(Test-Path -LiteralPath $receipt)) { throw 'The launcher exited before the reader was ready.' }
    $result = Get-Content -LiteralPath $receipt -Raw -Encoding UTF8
    Remove-Item -LiteralPath $receipt
    if ($result.StartsWith('open-manually ')) {
        $result = $result.Substring('open-manually '.Length)
        Write-Warning 'The default browser could not be opened. Open the address below.'
    }
    if ($result -notmatch '^https?://[\d.]+:\d+$') { throw $result }
    Write-Host "Reader: $result"
    Write-Host "Activity monitor: http://127.0.0.1:$HttpPort/monitor/admin/activity"
    Write-Host "Phone QR: $(Join-Path $state 'join.html')"
    return
}
$receipt = Join-Path $state "launch-$BackgroundSession.txt"
function Report-Startup([string]$message) {
    [IO.File]::WriteAllText("$receipt.tmp", $message)
    [IO.File]::Move("$receipt.tmp", $receipt)
}
function Get-ReaderAddress($network) {
    $secure = "https://$($network.LAN_IP):$($network.HTTPS_PORT)"
    if ($network.LAN_IP -ne '127.0.0.1') {
        $probe = [Net.HttpWebRequest]::Create("$secure/api/v1/system/health")
        $probe.Proxy = $null
        $probe.Timeout = 3000
        try {
            $result = $probe.GetResponse()
            $result.Close()
            return $secure
        } catch [Net.WebException] {
            # The PC can read through loopback while phones use the trusted LAN certificate.
        }
    }
    return "http://127.0.0.1:$($network.HTTP_PORT)"
}
try {
    $options = @{HttpPort=$HttpPort; HttpsPort=$HttpsPort; LocalOnly=$LocalOnly; OpenFirewall=$OpenFirewall}
    if ($LanIp) { $options.LanIp = $LanIp }
    & $reader start @options -DesktopSession $BackgroundSession
    $network = ConvertFrom-StringData (Get-Content (Join-Path $state 'network.env') -Raw)
    $address = Get-ReaderAddress $network
    try { Start-Process -FilePath $address }
    catch { $address = "open-manually $address" }
    Report-Startup $address
} catch {
    Report-Startup $_.Exception.Message
    exit 1
}
while ($true) {
    Start-Sleep -Seconds 15
    try {
        $status = & $reader desktop-idle -DesktopSession $BackgroundSession
        if ($status -in @('released','stopped')) { break }
    } catch {
        # A temporary Docker error is not evidence that the last reader has gone.
        Start-Sleep -Seconds 30
    }
}
