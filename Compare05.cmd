@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Missing .venv - see docs/ORBIT05.md
 pause
 exit /b 1
)
set "OUT=runs\compare-%RANDOM%-%RANDOM%"
"%PY%" -X utf8 -u compare05.py "%OUT%" --qwen %*
set "RC=%ERRORLEVEL%"
echo Report: %OUT%\summary.json
if "%RC%"=="2" echo Local model unavailable. No model score was recorded.
if "%RC%"=="3" echo Initial RGB mismatch. Inspect the audits before comparing.
pause
exit /b %RC%
