@echo off
chcp 65001 > nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist logs mkdir logs
set PY=python
where py >nul 2>nul && set PY=py
%PY% remind.py >> logs\remind.log 2>&1
