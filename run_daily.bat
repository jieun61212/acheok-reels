@echo off
chcp 65001 > nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist logs mkdir logs
set PY=python
where py >nul 2>nul && set PY=py
rem Update first (if it fails, keep going with the current version)
%PY% update.py --quiet >> logs\update.log 2>&1
%PY% daily.py %* >> logs\daily.log 2>&1
