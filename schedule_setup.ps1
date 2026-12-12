# Weekly schedule for the faceless channel (Windows Task Scheduler).
# Run once (normal user, no admin needed):
#   powershell -NoProfile -ExecutionPolicy Bypass -File schedule_setup.ps1
#
# New model for a laptop that is NOT on at a fixed morning time:
#   - No fixed 06:00 / 07:00 morning task.
#   - FacelessCatchup runs on LOGON (whenever the PC is switched on - morning,
#     evening or night) and also as a daily 18:30 back-up trigger if the PC
#     happens to be on then.
#   - catchup logic: if an upload day (Mon/Wed/Fri/Sun) was missed because the
#     PC was off, it uploads ONE owed buffered video (max 1 per day), then
#     tops the buffer up to BUFFER_TARGET.
#   - 7-8 din chutti / laptop band: nothing uploads (no cloud server).
#     When the PC comes back, catchup uploads one owed video and refills
#     the buffer. Backlog is NOT uploaded all at once.
#
# Remove old morning tasks if present.
foreach ($old in @('FacelessBuffer','FacelessUpload')) {
    if (Get-ScheduledTask -TaskName $old -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $old -Confirm:$false
        Write-Host "removed old task: $old"
    }
}

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }

$action = New-ScheduledTaskAction -Execute $py -Argument '-m autopost.scheduler catchup' -WorkingDirectory $root
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6) -Hidden
$tLogon = New-ScheduledTaskTrigger -AtLogOn
$tDaily = New-ScheduledTaskTrigger -Daily -At 6:30PM
Register-ScheduledTask -TaskName 'FacelessCatchup' -Action $action -Trigger @($tLogon,$tDaily) -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "created task: FacelessCatchup (logon + daily 18:30)"

Write-Host ''
Write-Host 'Done. Check with: Get-ScheduledTask Faceless*'
Write-Host 'Remove with:      Unregister-ScheduledTask -TaskName FacelessCatchup -Confirm:$false'
Write-Host 'Manual test:      .venv\Scripts\python.exe -m autopost.scheduler status'
Write-Host 'Manual run now:   .venv\Scripts\python.exe -m autopost.scheduler catchup'
Write-Host ''
Write-Host 'Weekly learn task:'
$tMonday9 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 9:00AM
$actionLearn = New-ScheduledTaskAction -Execute $py -Argument '-m autopost.scheduler learn' -WorkingDirectory $root
if (-not (Get-ScheduledTask -TaskName 'FacelessLearn' -ErrorAction SilentlyContinue)) {
    Register-ScheduledTask -TaskName 'FacelessLearn' -Action $actionLearn -Trigger $tMonday9 -Settings $settings -Principal $principal -Force | Out-Null
    Write-Host 'created task: FacelessLearn (Monday 09:00)'
}
