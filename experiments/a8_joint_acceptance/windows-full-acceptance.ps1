param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{40}$')][string]$SourceCommit,
    [ValidateSet('Preflight','Full')][string]$Mode = 'Preflight',
    # No defaults: the old Oracle host/checkout must never be used silently.
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_.@:\[\]-]+$')][string]$OracleTarget,
    [Parameter(Mandatory=$true)][ValidatePattern('^/')][string]$OracleRoot,
    # Loopback end of the operator's SSH tunnel to the isolated test Server.
    [Parameter(Mandatory=$true)][ValidatePattern('^http://(127\.0\.0\.1|\[::1\]):[0-9]{2,5}$')][string]$ServerUrl,
    # Test-account credential FILE (outside the checkout); its content is never logged.
    [Parameter(Mandatory=$true)][string]$ServerCredentials,
    # Official Codex desktop executable launched by the desktop driver in the isolated profile.
    [Parameter(Mandatory=$true)][string]$DesktopExe,
    # Single: user-approved exception (one Codex account); Dual: full two-account switch.
    [Parameter(Mandatory=$true)][ValidateSet('Single','Dual')][string]$AccountMode,
    # Official default; an operator may point this at a local mirror when GitHub
    # is unreachable. The checkout still has to be the declared SourceCommit.
    [string]$RepoUrl = 'https://github.com/zzyyaa916/Agents-Anywhere.git',
    # Target-account experiments interpreter used only for the isolated Oracle preflight.
    [string]$ExperimentsPython = '',
    [string]$Binary = 'C:\Program Files\WindowsApps\OpenAI.Codex_26.1201.5006.0_x64__2p2nqsd0c76g0\app\resources\codex.exe'
)
$ErrorActionPreference = 'Stop'
# User ruling 2026-12-09: run only under the authorised account (CodexTest no longer required).
$AuthorizedAccount = 'CIRCLEPC\Circl'
$account = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($account -ine $AuthorizedAccount) { throw 'NO-GO: run only as the user-authorised account; nothing has been initialized.' }
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitProcess) { throw 'NO-GO: actual Windows x64 required.' }
$profile = [Environment]::GetFolderPath('UserProfile')
$parent = Join-Path $profile 'AA-Fork-Joint-Acceptance'
$ancestor = $profile
while ($ancestor) {
    $item = Get-Item -LiteralPath $ancestor -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'NO-GO: profile ancestor is a reparse point.' }
    $next = Split-Path -Parent $ancestor
    if ($next -eq $ancestor) { break }
    $ancestor = $next
}
if ((Test-Path $parent) -and ((Get-Item $parent -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'NO-GO: acceptance parent is a reparse point.'
}
$run = Join-Path $parent ('run-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $run | Out-Null
$bootstrap = New-Item -ItemType Directory -Path (Join-Path $run 'bootstrap')
$oldLocation = Get-Location
$oldPythonPath = $env:PYTHONPATH
$records = @()
$failure = $null
function Capture([string]$Label, [string]$Command, [string[]]$Arguments) {
    $out = Join-Path $bootstrap.FullName ($Label + '.stdout.log')
    $err = Join-Path $bootstrap.FullName ($Label + '.stderr.log')
    $started = [DateTime]::UtcNow.ToString('o')
    $code = 125
    $oldEap = $ErrorActionPreference
    try {
        # Native stderr is normal output. With ErrorActionPreference=Stop,
        # Windows PowerShell 5.1 turns any child stderr into a terminating
        # RemoteException (125) before $LASTEXITCODE can be read.
        $ErrorActionPreference = 'Continue'
        & $Command @Arguments 1> $out 2> $err
        $code = $LASTEXITCODE
    } catch {
        [IO.File]::WriteAllText($err, ('launch failed: ' + $_.Exception.GetType().Name + "`n"))
    } finally {
        $ErrorActionPreference = $oldEap
    }
    if (-not (Test-Path $out)) { [IO.File]::WriteAllText($out, '') }
    if (-not (Test-Path $err)) { [IO.File]::WriteAllText($err, '') }
    $row = @{label=$Label; command=$Command; arguments=$Arguments; startedUTC=$started;
        finishedUTC=[DateTime]::UtcNow.ToString('o'); exitCode=$code;
        stdout=(Split-Path $out -Leaf); stderr=(Split-Path $err -Leaf);
        stdoutSHA256=(Get-FileHash $out -Algorithm SHA256).Hash; stderrSHA256=(Get-FileHash $err -Algorithm SHA256).Hash}
    $script:records += $row
    if ($code -ne 0) { throw "NO-GO: $Label failed (exit $code); see bootstrap evidence." }
}
try {
    $version = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $app = Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
    $environment = @{account=$account; WindowsBuild=$version.CurrentBuildNumber; UBR=$version.UBR;
        desktopVersion=if ($app) {$app.Version.ToString()} else {$null};
        PowerShell=$PSVersionTable.PSVersion.ToString(); binary=$Binary; root=$run;
        dailyProfilesRead=$false; OAuthStarted=$false}
    [IO.File]::WriteAllText((Join-Path $bootstrap.FullName 'environment.json'), ($environment | ConvertTo-Json -Depth 5))
    if ($version.CurrentBuildNumber -ne '26300' -or $version.UBR -ne 9974) { throw 'NO-GO: Windows build differs from the confirmed environment.' }
    if (-not $app -or $app.Version.ToString() -ne '26.1201.5006.0') { throw 'NO-GO: Codex desktop registration/version differs for the authorised account.' }
    if (-not (Test-Path -LiteralPath $Binary -PathType Leaf)) { throw 'NO-GO: actual codex.exe inaccessible.' }
    $errors = $null; $tokens = $null
    [Management.Automation.Language.Parser]::ParseFile($PSCommandPath, [ref]$tokens, [ref]$errors) | Out-Null
    if ($errors.Count -gt 0) { throw 'NO-GO: PowerShell parse failed.' }
    Capture 'git-version' 'git' @('--version')
    Capture 'python-list' 'py' @('-0p')
    $pythonLine = Get-Content (Join-Path $bootstrap.FullName 'python-list.stdout.log') | Where-Object { $_ -match '3\.12' } | Select-Object -First 1
    if (-not $pythonLine -or $pythonLine -notmatch '(?<exe>[A-Za-z]:\\.+?python(?:3(?:\.12)?)?\.exe)\s*$') {
        throw 'NO-GO: existing native Python 3.12 not found. No automatic runtime installation.'
    }
    $python = $Matches['exe']
    Capture 'python-runtime' $python @('-I','-c',"import sys,struct; print(sys.version); print(sys.executable); assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8")
    Capture 'native-version' $Binary @('--version')
    [IO.File]::WriteAllText((Join-Path $bootstrap.FullName 'native-SHA256.txt'), (Get-FileHash -LiteralPath $Binary -Algorithm SHA256).Hash)
    Capture 'ssh-version' 'ssh' @('-V')
    $checkout = Join-Path $run 'checkout'
    Capture 'clone' 'git' @('clone','--no-checkout','--depth','1',$RepoUrl,$checkout)
    # The committed evidence tree contains two POSIX-created files literally named
    # "con.sh". Windows normally rejects the CON device name; Git's extended-path
    # handling with protectNTFS disabled can materialise them as inert evidence.
    Capture 'checkout-config' 'git' @('-C',$checkout,'config','core.protectNTFS','false')
    Capture 'checkout-config' 'git' @('-C',$checkout,'config','core.autocrlf','false')
    Capture 'checkout' 'git' @('-C',$checkout,'checkout','--detach',$SourceCommit)
    Set-Location $checkout
    $env:PYTHONPATH = "$checkout;$checkout\connector"
    if (-not (Test-Path -LiteralPath $ServerCredentials -PathType Leaf)) { throw 'NO-GO: test credential file missing.' }
    if (-not (Test-Path -LiteralPath $DesktopExe -PathType Leaf)) { throw 'NO-GO: official desktop executable missing.' }
    $env:AA_JOINT_ORACLE_TARGET = $OracleTarget
    $env:AA_JOINT_ORACLE_ROOT = $OracleRoot
    $env:AA_JOINT_SERVER_URL = $ServerUrl
    $env:AA_JOINT_SERVER_CREDENTIALS = (Resolve-Path -LiteralPath $ServerCredentials).Path
    $env:AA_JOINT_DESKTOP_EXE = (Resolve-Path -LiteralPath $DesktopExe).Path
    $env:AA_JOINT_ACCOUNT_MODE = $AccountMode.ToLowerInvariant()
    $env:AA_JOINT_SSH_AS_DSH = '1'
    if ($ExperimentsPython) { $env:AA_JOINT_EXPERIMENTS_PYTHON = $ExperimentsPython }
    Capture 'native-protocol-inventory' $python @('-m','experiments.a8_joint_acceptance.native_inventory','--binary',$Binary,'--root',(Join-Path $run 'native-protocol'))
    # Stdlib-only gate FIRST: missing joint material must never trigger OAuth or pip dependency execution.
    Capture 'joint-material-gate' $python @('-m','experiments.a8_joint_acceptance.runner','--output',(Join-Path $run 'gate-evidence'),
        '--oracle-target',$OracleTarget,'--oracle-root',$OracleRoot,'--binary',$Binary)
    $tools = Join-Path $run 'tools'
        Capture 'venv' $python @('-m','venv',$tools)
        $testPython = Join-Path $tools 'Scripts\python.exe'
        # Same package versions as the unified Linux regression (pinned lock); Connector without re-resolution.
        Capture 'dependencies' $testPython @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','--no-deps','-r','experiments/pr1_integrated/env/experiments.lock.txt')
        Capture 'connector-package' $testPython @('-m','pip','--isolated','install','--no-deps','./connector')
        $isolatedProfile = Join-Path $run 'profile'
        Capture 'isolated-profile' $testPython @('-m','experiments.a8_local_bridge.client_acceptance','prepare','--directory',$isolatedProfile,'--binary',$Binary)
        Capture 'isolated-kernel-checks' $testPython @('-m','experiments.a8_local_bridge.client_acceptance','checks','--directory',$isolatedProfile)
        Capture 'win32-endpoint-probe' $testPython @('-m','experiments.a8_local_bridge.client_acceptance','desktop-probe','--directory',$isolatedProfile)
        Capture 'owned-process-tree-checks' $testPython @('-m','pytest','-q','experiments/a8_joint_acceptance/test_runner.py','experiments/a8_joint_acceptance/test_desktop_observation.py','experiments/a8_joint_acceptance/test_native_inventory.py')
    if ($Mode -eq 'Full') {
        # This is the same invocation/window; interactive pauses occur only inside the coordinator.
        & $testPython -m experiments.a8_joint_acceptance.runner --output (Join-Path $run 'evidence') --oracle-target $OracleTarget --oracle-root $OracleRoot --binary $Binary --full --profile-ready
        if ($LASTEXITCODE -ne 0) { throw 'NO-GO: full joint run failed; consult categorized evidence and restoration result.' }
    }
} catch {
    $failure = $_.Exception.Message
    Write-Host $failure
} finally {
    try {
        $env:PYTHONPATH = $oldPythonPath
        foreach ($name in 'AA_JOINT_ORACLE_TARGET','AA_JOINT_ORACLE_ROOT','AA_JOINT_SERVER_URL','AA_JOINT_SERVER_CREDENTIALS','AA_JOINT_DESKTOP_EXE','AA_JOINT_ACCOUNT_MODE','AA_JOINT_SSH_AS_DSH','AA_JOINT_EXPERIMENTS_PYTHON') {
            Remove-Item -LiteralPath ('Env:' + $name) -ErrorAction SilentlyContinue
        }
        Set-Location $oldLocation
    } catch {
        $failure = 'NO-GO: bootstrap environment/location restoration failed.'
    }
    $result = @{decision=if ($failure) {'NO-GO'} else {'GO'}; failure=$failure;
        mode=$Mode; commands=$records; root=$run; productionDeploymentAuthorized=$false}
    [IO.File]::WriteAllText((Join-Path $bootstrap.FullName 'result.json'), ($result | ConvertTo-Json -Depth 10))
    $hashes = Get-ChildItem $bootstrap.FullName -File | ForEach-Object { (Get-FileHash $_.FullName -Algorithm SHA256).Hash + '  ' + $_.Name }
    [IO.File]::WriteAllLines((Join-Path $bootstrap.FullName 'SHA256SUMS'), $hashes)
    Write-Host "Evidence retained: $run"
}
if ($failure) { exit 2 }
