param(
    [Parameter(Mandatory=$true)][string]$Binary,
    [string]$Directory = (Join-Path $env:TEMP ('aa-a8-acceptance-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [switch]$LoginAndLive
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Requires actual Windows; do not count a simulated run.' }
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$tools = "$Directory-tools"
if ((Test-Path $Directory) -or (Test-Path $tools)) { throw 'Choose a new isolated directory; existing data is never replaced.' }
$oldPythonPath = $env:PYTHONPATH
$oldLocation = Get-Location
try {
    Set-Location $repo
    py -3.12 -m venv $tools
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 venv failed' }
    $python = Join-Path $tools 'Scripts\python.exe'
    & $python -m pip install -r experiments/a8_local_bridge/requirements-client.txt ./connector
    if ($LASTEXITCODE -ne 0) { throw 'Acceptance dependencies failed; no profile changed' }
    $env:PYTHONPATH = "$repo;$repo\connector"
    & $python -m experiments.a8_local_bridge.client_acceptance prepare --directory $Directory --binary $Binary
    if ($LASTEXITCODE -ne 0) { throw 'Preparation failed' }
    & $python -m experiments.a8_local_bridge.client_acceptance checks --directory $Directory
    if ($LASTEXITCODE -ne 0) { throw 'Actual Windows source checks failed; stop live test' }
    & $python -m experiments.a8_local_bridge.client_acceptance desktop-probe --directory $Directory
    if ($LASTEXITCODE -ne 0) { throw 'Desktop endpoint probe failed' }
    if ($LoginAndLive) {
        Write-Host 'Official interactive login only. Do not send credentials or login output to AI. Normal model quota is used; no reset cards.'
        & $python -m experiments.a8_local_bridge.client_acceptance login --directory $Directory
        if ($LASTEXITCODE -ne 0) { throw 'Official login failed' }
        & $python -m experiments.a8_local_bridge.client_acceptance live --directory $Directory
        if ($LASTEXITCODE -ne 0) { throw 'Live CLI acceptance failed; no task is replayed' }
    }
    Write-Host "Evidence: $Directory\evidence . Existing official settings and Connector were not replaced."
    Write-Host 'Desktop owner/follower execution, package cycle, A-12 and real old-client networking remain separate attended checks.'
} finally {
    $env:PYTHONPATH = $oldPythonPath
    Set-Location $oldLocation
}
