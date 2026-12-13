@echo off
rem Start the API and dashboard against a clean demo audit database, after checking the demo flights.
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set AIRLINIFY_AUDIT_PATH=data\demo\pricing_audit_demo.sqlite3
".venv\Scripts\python.exe" scripts\reset_demo.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\demo_cases.py --audit-path "%AIRLINIFY_AUDIT_PATH%"
if errorlevel 1 (
    echo The demo flights did not reproduce. Not starting the demo.
    exit /b 1
)
echo Demo mode: decisions are saved to %AIRLINIFY_AUDIT_PATH%, never to the real audit log.
".venv\Scripts\python.exe" scripts\start_all.py
exit /b %errorlevel%
