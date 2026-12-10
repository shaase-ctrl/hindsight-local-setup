# Sets up the sync of one Hindsight bank on the laptop: local bank <Bank> <-> workstation bank <Bank>.
# Run on the laptop in PowerShell as the normal user (the task needs the user variable HINDSIGHT_REMOTE_API_KEY).
# Order matters: run this BEFORE any client on the laptop writes to the local bank,
# because the seed only restores into a bank that does not exist yet.
param(
    [Parameter(Mandatory)] [string] $HindsightRoot,   # e.g. D:\Hindsight
    [Parameter(Mandatory)] [string] $Bank,
    [Parameter(Mandatory)] [string] $RemoteUrl,     # Tailnet IP of the workstation, e.g. http://100.x.y.z:8888
    [string] $Venv = '.venv'                        # .venv-cuda, .venv-rocm or .venv
)
$ErrorActionPreference = 'Stop'

$python = Join-Path $HindsightRoot "$Venv\Scripts\python.exe"
$pythonw = Join-Path $HindsightRoot "$Venv\Scripts\pythonw.exe"
$script = Join-Path $HindsightRoot 'scripts\hindsight_sync.py'
$state = Join-Path $env:LOCALAPPDATA "hindsight-sync\$Bank\state.json"   # own folder: own watermarks and own sync.log
$syncArgs = @('-I', $script, '--local-bank', $Bank, '--remote-bank', $Bank, '--remote-url', $RemoteUrl, '--state', $state)

foreach ($p in $python, $pythonw, $script) { if (-not (Test-Path $p)) { throw "missing: $p" } }
if (-not [Environment]::GetEnvironmentVariable('HINDSIGHT_REMOTE_API_KEY', 'User')) { throw 'user variable HINDSIGHT_REMOTE_API_KEY is not set (guide P13b)' }
Invoke-RestMethod "$RemoteUrl/health" | Out-Null
Invoke-RestMethod 'http://127.0.0.1:8888/health' | Out-Null

# 1. Seed: restore the whole workstation bank into a new local bank.
& $python @syncArgs --seed
if ($LASTEXITCODE -ne 0) { throw "seed failed (exit $LASTEXITCODE), see $(Split-Path $state)\sync.log" }

# 2. First normal run: reconciles everything written on either side since the export.
& $python @syncArgs
if ($LASTEXITCODE -ne 0) { throw "first sync failed (exit $LASTEXITCODE), see $(Split-Path $state)\sync.log" }

# 3. Scheduled task, one per bank.
$argLine = ($syncArgs | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join ' '
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $argLine
$triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"),   # without -User the logon trigger needs admin rights ("access denied")
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(7) -RepetitionInterval (New-TimeSpan -Minutes 15))
)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName "Hindsight Sync $Bank" -Action $action -Trigger $triggers -Settings $settings -Force | Out-Null

Get-ScheduledTask -TaskName 'Hindsight Sync*' | Select-Object TaskName, State
Write-Host "Log: $(Split-Path $state)\sync.log"
