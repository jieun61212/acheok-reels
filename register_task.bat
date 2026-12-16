@echo off
chcp 65001 > nul
set TASKDIR=%~dp0
schtasks /create /tn "acheok_daily_reels" /tr "\"%TASKDIR%run_daily.bat\"" /sc daily /st 07:00 /f
echo 매일 오전 7시에 실행되도록 등록했습니다.
pause
