param(
 [ValidateSet('Manage','Status','Plan','Start','Stop','Restart','Backup','Uninstall')][string]$Action='Manage',
 [switch]$WhatIf,
 [switch]$NoPrompt
)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$Root='__HINDSIGHT_ROOT__'
if($Root.StartsWith('__')){throw 'Replace the placeholders first (guide P1)'}
$Reg='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\HindsightLocal'
$Names=@('HindsightAPI','HindsightPostgreSQL')
$Remove=@('.venv','.venv-cuda','.venv-rocm','runtime','app','downloads','cache','postgresql\18.6','postgresql\bin','postgresql\lib','postgresql\share','postgresql\include') | ForEach-Object { Join-Path $Root $_ }
$Preserve=@("$Root\postgresql\data","$Root\config","$Root\logs","$Root\scripts",'__MODEL_ROOT__','__BACKUP_ROOT__')
function Get-Plan { return [ordered]@{ root=$Root; services=$Names; remove=@($Remove); preserve=$Preserve; registry=$Reg; scheduledTask='Hindsight Daily Backup'; policy='Remove software/services only. Keep database, protected credentials, models, logs, management scripts and backups.' } }
function Get-Status {
 $services=@(foreach($n in $Names){$s=Get-Service -Name $n -ErrorAction SilentlyContinue;[ordered]@{name=$n;state=if($s){$s.Status.ToString()}else{'NotInstalled'}}})
 return [ordered]@{root=$Root;services=$services;databaseExists=(Test-Path "$Root\postgresql\data\PG_VERSION");appRegistered=(Test-Path $Reg)}
}
function Stop-Stack {
 foreach($n in $Names){$s=Get-Service $n -ErrorAction SilentlyContinue;if($s -and $s.Status -ne 'Stopped'){Stop-Service $n -ErrorAction Stop;$s.WaitForStatus('Stopped',[TimeSpan]::FromSeconds(90))}}
}
function Start-Stack {
 foreach($n in @('HindsightPostgreSQL','HindsightAPI')){$s=Get-Service $n -ErrorAction SilentlyContinue;if($s -and $s.Status -ne 'Running'){Start-Service $n -ErrorAction Stop;$s.WaitForStatus('Running',[TimeSpan]::FromSeconds(90))}}
}
function Backup-Database {
 $dest='__BACKUP_ROOT__';New-Item -ItemType Directory -Path $dest -Force | Out-Null
 $stamp=Get-Date -Format 'yyyyMMdd-HHmmss';$file=Join-Path $dest "hindsight-$stamp.dump"
 $line=Get-Content "$Root\config\postgresql.env" | Where-Object { $_ -match '^PG_ADMIN_PASSWORD=' }
 if(@($line).Count -ne 1){throw 'Database password not configured'}
 $old=$env:PGPASSWORD
 try {
  $env:PGPASSWORD=$line.Substring('PG_ADMIN_PASSWORD='.Length)
  & "$Root\postgresql\18.6\bin\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -d hindsight -Fc -f $file
  if($LASTEXITCODE -ne 0){throw 'pg_dump failed'}
  $toc=& "$Root\postgresql\18.6\bin\pg_restore.exe" --list $file
  if($LASTEXITCODE -ne 0){throw 'pg_restore could not read backup'}
  $hash=Get-FileHash $file -Algorithm SHA256
  [ordered]@{file=$file;sha256=$hash.Hash;bytes=(Get-Item $file).Length;tocEntries=@($toc).Count;created=(Get-Date).ToString('o')} | ConvertTo-Json | Set-Content "$file.json" -Encoding UTF8
  return $file
 } finally { $env:PGPASSWORD=$old }
}
function Assert-HermesDetached {
 $hermesHome=[Environment]::GetFolderPath('LocalApplicationData')+'\hermes'
 $files=@(Join-Path $hermesHome 'config.yaml')+@(Get-ChildItem (Join-Path $hermesHome 'profiles') -Filter config.yaml -Recurse -ErrorAction SilentlyContinue | ForEach-Object FullName)
 foreach($file in $files){
  if(!(Test-Path $file)){continue}
  $block=[regex]::Match([IO.File]::ReadAllText($file),'(?ms)^memory:\r?\n(?:(?:[ \t]+[^\r\n]*|)[\r\n])+')
  if($block.Success -and $block.Value -match '(?m)^  provider:\s*[''"]?hindsight[''"]?\s*$'){throw "Hermes still uses Hindsight as memory provider ($file). Switch memory.provider first, then uninstall."}
 }
}
if($Action -eq 'Plan' -or ($WhatIf -and $Action -eq 'Uninstall')){Get-Plan | ConvertTo-Json -Depth 5;exit 0}
if($Action -eq 'Status'){Get-Status | ConvertTo-Json -Depth 5;exit 0}
$admin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if(!$admin){
 $elevArgs="-NoProfile -WindowStyle Hidden -File `"$PSCommandPath`" -Action $Action"
 Start-Process powershell.exe -Verb RunAs -ArgumentList $elevArgs;exit
}
Add-Type -AssemblyName System.Windows.Forms
try {
 switch($Action){
  'Start' { Start-Stack;Write-Output 'Services started';exit 0 }
  'Stop' { Stop-Stack;Write-Output 'Services stopped';exit 0 }
  'Restart' { Stop-Stack;Start-Stack;Write-Output 'Services restarted';exit 0 }
  'Backup' { Backup-Database;exit 0 }
  'Uninstall' {
   if(!$NoPrompt){$answer=[Windows.Forms.MessageBox]::Show("Remove Hindsight Local with its PostgreSQL service and program files?`n`nDatabase, models, protected configuration and backups stay. A database backup is created first. If Hermes still uses Hindsight, uninstall stops.",'Uninstall Hindsight Local','YesNo','Warning');if($answer -ne 'Yes'){exit 0}}
   Assert-HermesDetached
   if(Test-Path "$Root\postgresql\data\PG_VERSION"){$backup=Backup-Database;Write-Output "Backup: $backup"}
   Stop-Stack
   foreach($n in $Names){if(Get-Service $n -ErrorAction SilentlyContinue){& sc.exe delete $n | Out-Null;if($LASTEXITCODE -ne 0){throw "Cannot remove service $n"}}}
   if(Get-ScheduledTask -TaskName 'Hindsight Daily Backup' -ErrorAction SilentlyContinue){Unregister-ScheduledTask -TaskName 'Hindsight Daily Backup' -Confirm:$false}
   foreach($path in $Remove){
    if(!$path.StartsWith($Root+'\',[StringComparison]::OrdinalIgnoreCase) -or $path -in $Preserve){throw 'Unsafe removal path'}
    if(Test-Path $path){if((Get-Item $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Unexpected link: $path"};Remove-Item $path -Recurse -Force -ErrorAction Stop}
   }
   $shortcut=Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'Hindsight Local.lnk';if(Test-Path $shortcut){Remove-Item $shortcut}
   if(Test-Path $Reg){Remove-Item $Reg -Recurse -Force}
   if(!$NoPrompt){[Windows.Forms.MessageBox]::Show('Software and services removed. Data and backups stay.','Hindsight Local') | Out-Null}
   exit 0
  }
 }
 $form=New-Object Windows.Forms.Form;$form.Text='Hindsight Local - Management';$form.Size=New-Object Drawing.Size(620,390);$form.StartPosition='CenterScreen'
 $status=New-Object Windows.Forms.TextBox;$status.Multiline=$true;$status.ReadOnly=$true;$status.ScrollBars='Vertical';$status.Location=New-Object Drawing.Point(15,15);$status.Size=New-Object Drawing.Size(575,155);$form.Controls.Add($status)
 $refresh={ $status.Text=(Get-Status | ConvertTo-Json -Depth 4) }; &$refresh
 $buttons=@(@('Start','Start'),@('Stop','Stop'),@('Restart','Restart'),@('Create backup','Backup'),@('Open logs','Logs'),@('Data folder','Data'),@('Refresh','Refresh'),@('Uninstall','Uninstall'))
 for($i=0;$i -lt $buttons.Count;$i++){
  $b=New-Object Windows.Forms.Button;$b.Text=$buttons[$i][0];$b.Tag=$buttons[$i][1];$b.Location=New-Object Drawing.Point((15+($i%4)*145),(185+[math]::Floor($i/4)*48));$b.Size=New-Object Drawing.Size(135,36)
  $b.Add_Click({param($sender,$eventArgs)
   try {
    switch($sender.Tag){
     'Start'{Start-Stack}
     'Stop'{Stop-Stack}
     'Restart'{Stop-Stack;Start-Stack}
     'Backup'{$f=Backup-Database;[Windows.Forms.MessageBox]::Show("Backup created: $f",'Hindsight Local') | Out-Null}
     'Logs'{Start-Process explorer.exe -ArgumentList "$Root\logs"}
     'Data'{Start-Process explorer.exe -ArgumentList "$Root\postgresql\data"}
     'Uninstall'{Start-Process powershell.exe -ArgumentList "-NoProfile -WindowStyle Hidden -File `"$PSCommandPath`" -Action Uninstall";$form.Close()}
    }
    &$refresh
   }catch{[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Hindsight Local - Error') | Out-Null}
  });$form.Controls.Add($b)
 }
 $label=New-Object Windows.Forms.Label;$label.Text='Version 1.0.0 | PostgreSQL 18.6 | Native local installation';$label.AutoSize=$true;$label.Location=New-Object Drawing.Point(15,305);$form.Controls.Add($label)
 [Windows.Forms.Application]::Run($form)
}catch{
 if($Action -eq 'Manage' -or !$NoPrompt){[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Hindsight Local - Error') | Out-Null}
 Write-Error $_;exit 1
}
