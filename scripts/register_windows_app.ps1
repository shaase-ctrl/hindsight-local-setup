$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$root='__HINDSIGHT_ROOT__'
if($root.StartsWith('__')){throw 'Replace the placeholders first (guide P1)'}
$key='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\HindsightLocal'
$ps="$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$management="$root\scripts\manage.ps1"
if(!(Test-Path $management)){throw 'Maintenance/uninstall script is missing'}
$existing=Get-ItemProperty $key -ErrorAction SilentlyContinue
if($existing -and $existing.InstallLocation -ne $root){throw 'Another Hindsight Local installation owns the app entry'}
New-Item $key -Force | Out-Null
$values=@{
 DisplayName='Hindsight Local (with PostgreSQL 18.6)'
 DisplayVersion='1.0.0'
 Publisher='Local installation; Hindsight by Vectorize'
 InstallLocation=$root
 InstallDate=(Get-Date -Format 'yyyyMMdd')
 UninstallString=('"'+$ps+'" -NoProfile -WindowStyle Hidden -File "'+$management+'" -Action Uninstall')
 ModifyPath=('"'+$ps+'" -NoProfile -WindowStyle Hidden -File "'+$management+'" -Action Manage')
 DisplayIcon=($ps+',0')
 HelpLink='https://hindsight.vectorize.io/developer/installation#windows'
 Comments='Local Windows stack. Management: start and stop services, logs, data folder and database backup. Uninstall keeps database, configuration, models and backups. Not an official Vectorize installer.'
}
foreach($n in $values.Keys){New-ItemProperty $key -Name $n -Value $values[$n] -PropertyType String -Force | Out-Null}
foreach($v in @(@('NoModify',0),@('NoRepair',1),@('NoRemove',0))){New-ItemProperty $key -Name $v[0] -Value $v[1] -PropertyType DWord -Force | Out-Null}
$shell=New-Object -ComObject WScript.Shell
$shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'Hindsight Local.lnk'))
$shortcut.TargetPath=$ps;$shortcut.Arguments=('-NoProfile -WindowStyle Hidden -File "'+$management+'" -Action Manage');$shortcut.WorkingDirectory=$root;$shortcut.Description='Manage Hindsight Local';$shortcut.Save()
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
New-Item -ItemType Directory '__BACKUP_ROOT__' -Force | Out-Null
& icacls '__BACKUP_ROOT__' /inheritance:r /grant:r ('*'+$sid+':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
if($LASTEXITCODE -ne 0){throw 'Backup ACL failed'}
Get-ItemProperty $key | Select-Object DisplayName,DisplayVersion,InstallLocation,UninstallString,ModifyPath,NoRepair | ConvertTo-Json -Compress
