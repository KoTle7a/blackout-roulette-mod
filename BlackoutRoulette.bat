@echo off
cd /d "%~dp0"

set "PY_CMD="
where py >nul 2>nul
if not errorlevel 1 (
    py -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py"
)
if "%PY_CMD%"=="" (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
        if not errorlevel 1 set "PY_CMD=python"
    )
)
if "%PY_CMD%"=="" (
    echo [Blackout Roulette] Python 3.10+ not found. Please install Python from python.org.
    pause
    exit /b 1
)

%PY_CMD% -c "import PyQt6, PIL, imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
    echo [Blackout Roulette] Installing required Python packages...
    %PY_CMD% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [Blackout Roulette] Failed to install dependencies.
        pause
        exit /b 1
    )
)

if "%~1"=="" (
    %PY_CMD% "src\gui_launcher.py"
) else (
    %PY_CMD% "src\launcher.py" %*
)
if errorlevel 1 (
    echo.
    echo [Blackout Roulette] Exited with error %errorlevel%.
    pause
)
