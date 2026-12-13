@echo off
rem Restore a clean demo audit database (the real audit log is never touched).
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
".venv\Scripts\python.exe" scripts\reset_demo.py
exit /b %errorlevel%
