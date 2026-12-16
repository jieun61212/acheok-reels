@echo off
chcp 65001 > nul
set TASKDIR=%~dp0
schtasks /create /tn "acheok_weekly_remind" /tr "\"%TASKDIR%run_remind.bat\"" /sc weekly /d SUN /st 09:00 /f
echo 매주 일요일 오전 9시에 카드 주문 알림이 오도록 등록했습니다.
pause
