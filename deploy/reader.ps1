<#
.SYNOPSIS
    Start, inspect or stop the Compose stack and generate links for the selected LAN adapter.
#>
param(
    [ValidateSet('start','prepare','links','status','stop','desktop-idle')][string]$Action = 'start',
    [string]$LanIp,
    [switch]$LocalOnly,
    [switch]$OpenFirewall,
    [ValidateRange(1,65535)][int]$HttpPort = 8780,
    [ValidateRange(1,65535)][int]$HttpsPort = 8443,
    [Guid]$DesktopSession = [Guid]::Empty
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$state = Join-Path $root '.reader-local'
$cred = Join-Path $state 'db.env'
$net = Join-Path $state 'network.env'
$app = Join-Path $state 'app.env'
$avatarCred = Join-Path $state 'avatars.env'
$owner = Join-Path $state 'desktop-owner.txt'
function Write-Utf8($path, $value) {
    [IO.File]::WriteAllText($path, $value, [Text.UTF8Encoding]::new($false))
}
function Compose {
    $files = @('-f', (Join-Path $root 'compose.yaml'))
    if (Test-Path -LiteralPath $avatarCred) {
        $files += @('--env-file', $avatarCred, '-f', (Join-Path $PSScriptRoot 'avatars.yaml'))
    }
    if ((ConvertFrom-StringData (Get-Content $net -Raw)).LAN_IP -ne '127.0.0.1') {
        $files += @('-f', (Join-Path $PSScriptRoot 'loopback.yaml'))
    }
    & docker compose --env-file $cred --env-file $app --env-file $net @files @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit $LASTEXITCODE)." }
}
function Start-DockerEngine {
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop with Linux containers first.' }
    function LinuxEngineReady {
        $ErrorActionPreference = 'Continue'
        $system = & docker info --format '{{.OSType}}' 2>$null
        if ($LASTEXITCODE -eq 0 -and $system -eq 'windows') { throw 'Switch Docker Desktop to Linux containers.' }
        return ($LASTEXITCODE -eq 0 -and $system -eq 'linux')
    }
    if (LinuxEngineReady) { return }
    $dockerRoot = (Get-Item (Get-Command docker).Source).Directory.Parent.Parent.FullName
    $desktop = @(
        (Join-Path $dockerRoot 'Docker Desktop.exe')
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')
    ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (!$desktop) { throw 'Open Docker Desktop, then run the launcher again.' }
    Start-Process -FilePath $desktop -WindowStyle Hidden
    $limit = [datetime]::UtcNow.AddMinutes(5)
    while (!(LinuxEngineReady)) {
        if ([datetime]::UtcNow -gt $limit) { throw 'Docker Desktop did not become ready within 5 minutes. Check its status.' }
        Start-Sleep -Seconds 3
    }
}
function PhysicalNetwork {
    $physical = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | Select-Object -ExpandProperty ifIndex)
    @(Get-NetIPConfiguration | Where-Object { $physical -contains $_.InterfaceIndex -and $_.IPv4Address -and $_.IPv4DefaultGateway })
}
function Show-Links {
    $opts = ConvertFrom-StringData (Get-Content $net -Raw)
    $addr = $opts.LAN_IP
    $plain = "http://$($addr):$($opts.HTTP_PORT)"
    $secure = "https://$($addr):$($opts.HTTPS_PORT)"
    Write-Host "Online reading: $plain"
    Write-Host "Activity monitor on this PC: http://127.0.0.1:$($opts.HTTP_PORT)/monitor/admin/activity"
    Write-Host "Offline-capable HTTPS (trust the exported CA first): $secure"
    $page = Compose exec -T web python /opt/reader/deploy/join.py $plain $secure
    Write-Utf8 (Join-Path $state 'join.html') ($page -join [Environment]::NewLine)
    Compose cp 'gateway:/data/caddy/pki/authorities/local/root.crt' (Join-Path $state 'reader-ca.crt')
    Write-Host "Share links and QR: $(Join-Path $state 'join.html')"
}
function Check-DesktopIdle {
    if ($DesktopSession -eq [Guid]::Empty -or !(Test-Path -LiteralPath $owner) -or
        ([IO.File]::ReadAllText($owner) -ne $DesktopSession.ToString())) { return 'released' }
    if (!(Compose ps --status running --quiet web)) { return 'released' }
    $seconds = Compose exec -T web python -m app.core.presence
    if (([int]$seconds) -lt 180) { return 'active' }
    Compose stop | Out-Null
    Write-Utf8 $owner ''
    return 'stopped'
}
function Start-Reader {
    [void][IO.Directory]::CreateDirectory($state)
    foreach ($entry in @(@{ Path=$cred; Key='DB_PASSWORD' }, @{ Path=$avatarCred; Key='AVATAR_STORAGE_PASSWORD' })) {
        if (Test-Path -LiteralPath $entry.Path) { continue }
        $bytes = New-Object byte[] 32
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        Write-Utf8 $entry.Path ($entry.Key + '=' + [BitConverter]::ToString($bytes).Replace('-',''))
    }
    if (!(Test-Path $app)) { Write-Utf8 $app "# Optional application settings for SMTP and DeepSeek" }
    if ($LocalOnly) { $LanIp='127.0.0.1' }
    if (!$LanIp) {
        $choices = @(PhysicalNetwork)
        $addresses = @($choices | ForEach-Object { $_.IPv4Address.IPAddress })
        $previous = if (Test-Path $net) { (ConvertFrom-StringData (Get-Content $net -Raw)).LAN_IP }
        if ($addresses -contains $previous) { $LanIp = $previous }
        elseif ($addresses.Count -eq 1) { $LanIp = $addresses[0] }
        elseif (!$addresses.Count) { $LanIp = '127.0.0.1' }
        else {
            $wifi = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and
                ($_.InterfaceType -eq 71 -or $_.NdisPhysicalMedium -in @(1,9,'WirelessLan','Native802_11')) })
            $wirelessIp = @($choices | Where-Object { $_.InterfaceIndex -in $wifi.ifIndex } | ForEach-Object { $_.IPv4Address.IPAddress })
            if ($wirelessIp.Count -ne 1) { throw "Choose the hotspot address with -LanIp. Available: $($addresses -join ', ')." }
            $LanIp = $wirelessIp[0]
        }
    }
    $ip = [Net.IPAddress]::Parse($LanIp)
    if ($ip.AddressFamily -ne 'InterNetwork' -or $LanIp -eq '0.0.0.0' -or !(Get-NetIPAddress -IPAddress $LanIp -ErrorAction SilentlyContinue)) {throw 'Choose an IPv4 address assigned to this computer.'}
    if ($HttpPort -eq $HttpsPort) {throw 'HTTP and HTTPS need different ports.'}
    Write-Utf8 $net ("LAN_IP=$LanIp" + [Environment]::NewLine + "HTTP_PORT=$HttpPort" + [Environment]::NewLine + "HTTPS_PORT=$HttpsPort")
    if ($OpenFirewall -and $LanIp -ne '127.0.0.1') {
        $alias=(Get-NetIPAddress -AddressFamily IPv4 -IPAddress $LanIp).InterfaceAlias
        $name='ForeignReader-Hotspot'
        $rule=Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue
        if ($rule) {
            $rule | Set-NetFirewallRule -LocalAddress $LanIp -InterfaceAlias $alias -LocalPort $HttpPort,$HttpsPort -Protocol TCP -RemoteAddress LocalSubnet
        } else {
            New-NetFirewallRule -Name $name -DisplayName 'Foreign Reader - hotspot' -Direction Inbound -Action Allow -InterfaceAlias $alias -Profile Any -Protocol TCP -LocalPort $HttpPort,$HttpsPort -LocalAddress $LanIp -RemoteAddress LocalSubnet | Out-Null
        }
    }
    if ($Action -eq 'prepare') { Write-Host 'Deployment settings prepared.'; return }
    Start-DockerEngine
    $keyPath = Join-Path $state 'deepseek-api-key.txt'
    $previousKey = $env:DEEPSEEK_API_KEY
    try {
        if (Test-Path -LiteralPath $keyPath -PathType Leaf) {
            $localKey = [IO.File]::ReadAllText($keyPath).Trim()
            if ($localKey -match '\s') { throw 'The DeepSeek key file must contain one key on one line.' }
            if ($localKey) { $env:DEEPSEEK_API_KEY = $localKey }
        }
        Compose build web
        Compose up -d --wait --wait-timeout 240
    } finally {
        $env:DEEPSEEK_API_KEY = $previousKey
    }
    Show-Links
    if ($DesktopSession -ne [Guid]::Empty) {
        Compose exec -T web python -m app.core.presence --reset
        Write-Utf8 $owner $DesktopSession.ToString()
    } else { Write-Utf8 $owner '' }
}
function Run-Deployment {
    if ($Action -in @('prepare','start')) { Start-Reader; return }
    if ($Action -eq 'desktop-idle') { Check-DesktopIdle; return }
    if (!(Test-Path $net)) {throw 'Start this deployment first.'}
    switch ($Action) {
        'links' { Show-Links }
        'stop' { Compose stop; Write-Utf8 $owner '' }
        'status' {
            Compose ps
            $opts = ConvertFrom-StringData (Get-Content $net -Raw)
            if (!(Get-NetIPAddress -IPAddress $opts.LAN_IP -ErrorAction SilentlyContinue)) {
                Write-Warning 'The Wi-Fi address changed. Run start again to update links and QR.'
            }
            Compose exec -T library python -m reader stats
            Compose exec -T web python -m scripts.public_catalog status
            $url="http://$($opts.LAN_IP):$($opts.HTTP_PORT)/api/v1/system/health"
            Invoke-RestMethod $url -TimeoutSec 5
        }
    }
}

# Serialize starts and the final idle check so an older launcher cannot stop a new session.
if ($Action -in @('start','prepare','stop','desktop-idle')) {
    $digest = [Security.Cryptography.SHA256]::Create()
    try { $id = [BitConverter]::ToString($digest.ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToUpperInvariant()))) }
    finally { $digest.Dispose() }
    $lock = [Threading.Mutex]::new($false, "Local\LinguaReader-$id")
    try {
        try { [void]$lock.WaitOne() } catch [Threading.AbandonedMutexException] {}
        try { Run-Deployment } finally { $lock.ReleaseMutex() }
    } finally { $lock.Dispose() }
} else { Run-Deployment }
