@echo off
chcp 65001 > nul
set TASKDIR=%~dp0
schtasks /create /tn "acheok_daily_reels" /tr "\"%TASKDIR%run_daily.bat\"" /sc daily /st 07:00 /f
rem Run as soon as possible if the PC was off or asleep at 07:00
powershell -NoProfile -Command "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; Set-ScheduledTask -TaskName 'acheok_daily_reels' -Settings $s | Out-Null"
echo Daily task registered: 07:00 (wakes the PC from sleep; runs later if it was off).
pause
