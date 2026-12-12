#Requires -Version 7.2
[CmdletBinding()]
param([Parameter(Mandatory)][string]$PythonExe, [Parameter(Mandatory)][string]$NodeExe,
      [ValidatePattern('^[a-f0-9]{32}$')][string]$Reopen)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$local = Join-Path $root '.local'

function Confirm-Path([string]$Path) {
    for ($item = Get-Item -LiteralPath $Path -Force; $item; ) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked path.' }
        $parent = Split-Path -Parent $item.FullName
        $item = if ($parent) { Get-Item -LiteralPath $parent -Force }
    }
}

function Get-Binary([string]$Path, [string]$Name) {
    if (![IO.Path]::IsPathFullyQualified($Path)) { throw "Supply an absolute $Name path." }
    $file = Get-Item -LiteralPath $Path
    Confirm-Path $file.FullName
    if ($file.PSIsContainer -or $file.Name -ne $Name -or $file.FullName -match 'WindowsApps|PyManager') {
        throw "Unverified executable $Name."
    }
    $file.FullName
}

function Start-ServiceProcess([string]$Exe, [string[]]$Arguments, [int]$GatewayPort) {
    $info = [Diagnostics.ProcessStartInfo]::new($Exe)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WorkingDirectory = $root
    $info.Environment.Clear()
    foreach ($name in 'SystemRoot','WINDIR','SystemDrive','ComSpec') {
        $value = [Environment]::GetEnvironmentVariable($name, 'Process')
        if ($value) { $info.Environment[$name] = $value }
    }
    $info.Environment['TMP'] = $run
    $info.Environment['TEMP'] = $run
    $info.Environment['RPF100_GATEWAY_TOKEN'] = $token
    if ($GatewayPort) { $info.Environment['RPF100_GATEWAY_PORT'] = [string]$GatewayPort }
    if ($checkout) {
        $info.Environment['VITE_CONTROL_PLANE_DATA_SOURCE'] = 'fixture'
    }
    foreach ($argument in $Arguments) { $info.ArgumentList.Add($argument) }
    [Diagnostics.Process]::Start($info)
}

function Wait-ServiceListener([Diagnostics.Process]$Process, [string]$Service, [DateTime]$Deadline, [int]$Port) {
    do {
        if ($Process.HasExited) { throw "$Service exited. Run stop.ps1 -Nonce $nonce." }
        $options = @{
            State = 'Listen'; LocalAddress = '127.0.0.1'; OwningProcess = $Process.Id
            ErrorAction = 'SilentlyContinue'
        }
        if ($Port) { $options.LocalPort = $Port }
        $listeners = @(Get-NetTCPConnection @options | Where-Object { $Port -or $_.LocalPort -ne 4187 })
        if ($listeners.Count -gt 1) { throw "$Service has multiple listeners. Run stop.ps1 -Nonce $nonce." }
        if ($listeners.Count -eq 1) { return [int]$listeners[0].LocalPort }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $Deadline)
    throw "$Service readiness unconfirmed. Run stop.ps1 -Nonce $nonce."
}

Confirm-Path $root
$manifestPath = Join-Path $root 'bundle-manifest.json'
$checkout = !(Test-Path -LiteralPath $manifestPath) -and (Test-Path -LiteralPath (Join-Path $root 'build-bundle.mjs'))
if ($checkout) {
    $root = (Get-Item -LiteralPath (Join-Path $root '../..')).FullName
    $local = Join-Path $root '.local/rpf-115'
    $agent = $true
    $vite = Join-Path $root 'node_modules/vite/bin/vite.js'
    Confirm-Path $vite
    foreach ($name in '.env','.env.local','.env.development','.env.development.local') {
        if (Test-Path -LiteralPath (Join-Path $root $name)) { throw 'Use a checkout without Vite environment files.' }
    }
} else {
    Confirm-Path $manifestPath
    $manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
    if ($manifest.schema -cnotin @('runproof-competition-bundle/v1', 'runproof-competition-bundle/v2', 'runproof-competition-bundle/v3', 'runproof-competition-complete/v1')) {
        throw 'Unsupported bundle schema.'
    }
    $agent = $manifest.schema -ceq 'runproof-competition-complete/v1'
}
$page = if ($agent) { 'agent' } else { 'live-local' }
$gatewayModule = if ($agent) { 'local_demo_gateway' } else { 'rpf112_competition_gateway' }
$automaticLight = !$agent -and $manifest.schema -ceq 'runproof-competition-bundle/v3'
$expectedGatewayPort = if ($agent -or $automaticLight) { 0 } else { 8780 }
if ($Reopen) {
    if (!$agent) { throw 'Read-only investigation requires the reference Agent.' }
    $owner = $root
    foreach ($part in '.local', 'rpf-100-product', "competition-rpf114-$Reopen") {
        $owner = Join-Path $owner $part
        if (!(Test-Path -LiteralPath $owner -PathType Container)) {
            throw 'No saved Reference Agent run for this nonce.'
        }
        Confirm-Path $owner
    }
    $ledger = Join-Path $owner 'ledger.sqlite'
    if (!(Test-Path -LiteralPath $ledger -PathType Leaf)) {
        throw 'The saved Reference Agent run has no session ledger.'
    }
    Confirm-Path $ledger
}
$PythonExe = Get-Binary $PythonExe 'python.exe'
$NodeExe = Get-Binary $NodeExe 'node.exe'
& $PythonExe -I -B -c 'import sys, sqlite3; assert sys.version_info >= (3,11)'
if ($LASTEXITCODE) { throw 'CPython 3.11+ with SQLite required.' }
& $NodeExe -e 'if (+process.versions.node.split(".")[0] < 22) process.exit(1)'
if ($LASTEXITCODE) { throw 'Node 22+ required.' }
$requiredPorts = @(4187)
if ($expectedGatewayPort) { $requiredPorts += $expectedGatewayPort }
if (Get-NetTCPConnection -State Listen -LocalPort $requiredPorts -ErrorAction SilentlyContinue) { throw 'Demo port occupied.' }
$nonce = if ($Reopen) { $Reopen } else { [guid]::NewGuid().ToString('N') }
if (!$agent -and (Test-Path -LiteralPath $local)) { throw 'This extraction already has local state.' }
if (!(Test-Path -LiteralPath $local)) { $null = New-Item -ItemType Directory -Path $local -Force }
Confirm-Path $local
$launch = Join-Path $local "launch/$nonce"
if (!(Test-Path -LiteralPath $launch)) { $null = New-Item -ItemType Directory -Path $launch -Force }
Confirm-Path $launch
$run = Join-Path $launch ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $run
$gatewayArgs = @('-E','-B','-m',("runtime.runproof_runtime.effectwitness." + $gatewayModule),'--nonce',$nonce)
if ($automaticLight) { $gatewayArgs += '--auto-port' }
if ($Reopen) { $gatewayArgs += '--readonly' }
$webArgs = if ($checkout) { @((Join-Path $PSScriptRoot 'checkout-server.mjs'), $PythonExe) }
           elseif ($agent) { @((Join-Path $root 'competition-server.cjs'), $PythonExe) }
           else { @(Join-Path $root 'competition-server.cjs') }
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
$claim = [IO.File]::Open((Join-Path $run 'processes.json'), 'CreateNew', 'Write', 'None')
$processes = @()
$records = @()
$gatewayPort = 0
$deadline = [DateTime]::UtcNow.AddSeconds(50)
try {
    foreach ($service in @(
        @{ exe = $PythonExe; args = $gatewayArgs },
        @{ exe = $NodeExe; args = @($webArgs) }
    )) {
        $process = Start-ServiceProcess $service.exe $service.args $gatewayPort
        $processes += $process
        $records += @{ pid = $process.Id; exe = $service.exe; started = $process.StartTime.ToUniversalTime().Ticks.ToString() }
        if ($gatewayPort -eq 0) { $gatewayPort = Wait-ServiceListener $process 'Gateway' $deadline $expectedGatewayPort }
    }
} finally {
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject @{ nonce = $nonce; records = $records; gatewayPort = $gatewayPort } -Compress))
        $claim.Write($bytes, 0, $bytes.Length)
        $claim.Flush($true)
    } finally { $claim.Dispose() }
}
$null = Wait-ServiceListener $processes[1] 'Browser service' $deadline 4187
if ($processes[0].HasExited) { throw "Gateway exited. Run stop.ps1 -Nonce $nonce." }
Write-Output "http://127.0.0.1:4187/effectwitness/$page"
Write-Output "Nonce=$nonce"
