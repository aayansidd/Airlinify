@echo off
rem One command for a fresh Windows checkout: environment, data, models, policy study, then the app.
rem Set AIRLINIFY_PYTHON to a python.exe (3.12) if the "py -3.12" launcher is not available.
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

if not exist ".venv\Scripts\python.exe" (
    if defined AIRLINIFY_PYTHON (
        "%AIRLINIFY_PYTHON%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))"
        if errorlevel 1 (
            echo AIRLINIFY_PYTHON must point to Python 3.12.
            exit /b 1
        )
        echo Creating the virtual environment in .venv with %AIRLINIFY_PYTHON% ...
        "%AIRLINIFY_PYTHON%" -m venv .venv
    ) else (
        py -3.12 -c "import sys" >nul 2>&1
        if errorlevel 1 (
            echo Python 3.12 was not found through "py -3.12".
            echo Install official CPython 3.12 x64 from python.org, or run:
            echo     set AIRLINIFY_PYTHON=C:\path\to\python312\python.exe
            echo and run this script again.
            exit /b 1
        )
        echo Creating the virtual environment in .venv ...
        py -3.12 -m venv .venv
    )
    if errorlevel 1 exit /b 1
)
echo Installing pinned requirements. The first install takes about 3 to 4 minutes ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 exit /b 1

".venv\Scripts\python.exe" scripts\bootstrap.py
if errorlevel 1 exit /b 1

if "%AIRLINIFY_NO_START%"=="1" exit /b 0
echo.
echo Starting the API (8010) and dashboard (8502). Press Ctrl+C to stop.
".venv\Scripts\python.exe" scripts\start_all.py
exit /b %errorlevel%
