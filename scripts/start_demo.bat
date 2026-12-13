@echo off
rem Start the API and dashboard against the demo audit database, after resetting it.
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set AIRLINIFY_AUDIT_PATH=data\demo\pricing_audit_demo.sqlite3
".venv\Scripts\python.exe" scripts\reset_demo.py
if errorlevel 1 exit /b 1
echo Demo mode: decisions are saved to %AIRLINIFY_AUDIT_PATH%.
".venv\Scripts\python.exe" scripts\start_all.py
exit /b %errorlevel%
