@echo off
setlocal
cd /d "%~dp0"
set "ORBIT_PORT=8767"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Create .venv in the project root first. See README.md
 pause
 exit /b 1
)
if /I "%~1"=="check" goto check
"%PY%" -B -X utf8 -u studio.py --open
if errorlevel 1 pause
exit /b
 :check
"%PY%" -B -X utf8 test_adapter.py
