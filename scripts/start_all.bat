@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Create the Python 3.12 .venv and install requirements.txt first.
    exit /b 1
)
if not exist "data\processed\fares_long.csv" (
    ".venv\Scripts\python.exe" scripts\run_pipeline.py
    if errorlevel 1 exit /b 1
)
if not exist "models\v2\fare_model.joblib" (
    ".venv\Scripts\python.exe" scripts\train_fare.py
    if errorlevel 1 exit /b 1
)
if not exist "dashboard\dist\index.html" (
    if not exist "dashboard\node_modules\vite" (
        call npm.cmd --prefix dashboard ci --no-audit --no-fund
        if errorlevel 1 exit /b 1
    )
    call npm.cmd --prefix dashboard run build
    if errorlevel 1 exit /b 1
)
echo Dashboard and API available at http://127.0.0.1:8010
".venv\Scripts\python.exe" -m uvicorn src.pricing.api.main:app --host 127.0.0.1 --port 8010
exit /b %errorlevel%
