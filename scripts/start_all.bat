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
if not exist "models\v2\sim_policy.json" (
    ".venv\Scripts\python.exe" scripts\evaluate_simulator.py
    if errorlevel 1 exit /b 1
)
if not exist "models\v2\varied_seat_factor_policy.json" goto train_variation
if not exist "models\v2\varied_seat_factor_policy_high_variation.json" goto train_variation
if not exist "models\v2\varied_seat_factor_policy_stress_test.json" goto train_variation
goto start_services

:train_variation
".venv\Scripts\python.exe" scripts\train_rl.py
if errorlevel 1 echo The seat-factor study is unavailable. Starting with the rule-based fallback.

:start_services
".venv\Scripts\python.exe" scripts\start_all.py
exit /b %errorlevel%
