@echo off
chcp 65001 > nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py
%PY% -m pip install -r requirements.txt
%PY% -m playwright install chromium
if not exist .env copy .env.example .env
if not exist data\queue mkdir data\queue
echo.
echo 설치 완료. .env 파일을 메모장으로 열어 키를 넣으세요.
pause
