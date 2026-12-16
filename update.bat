@echo off
rem Get the newest version from GitHub. Keeps .env, data, out, logs.
rem Runs from a temp copy so this file can be replaced during the update.
if /i not "%~1"=="--run" (
  copy /y "%~f0" "%TEMP%\acheok_update.bat" >nul
  "%TEMP%\acheok_update.bat" --run "%~dp0"
  exit /b
)
chcp 65001 > nul
set PYTHONUTF8=1
cd /d "%~2"
set PY=python
where py >nul 2>nul && set PY=py
%PY% update.py
echo.
pause
