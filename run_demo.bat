@echo off
setlocal EnableExtensions

echo ========================================
echo ACADEMIC PERFORMANCE PREDICTION SYSTEM
echo ========================================
echo.
echo [1/4] Checking project environment...

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "BACKEND_DIR=%ROOT%\backend"
set "FRONTEND_DIR=%ROOT%\frontend"
set "LAUNCHER_PS=%ROOT%\scripts\demo_launcher.ps1"

if not exist "%BACKEND_DIR%\" (
    echo ERROR: Backend folder not found: "%BACKEND_DIR%"
    echo Make sure run_demo.bat is located in the project root directory.
    pause
    exit /b 1
)

if not exist "%FRONTEND_DIR%\" (
    echo ERROR: Frontend folder not found: "%FRONTEND_DIR%"
    echo Make sure run_demo.bat is located in the project root directory.
    pause
    exit /b 1
)

if not exist "%LAUNCHER_PS%" (
    echo ERROR: Missing launcher helper script: "%LAUNCHER_PS%"
    pause
    exit /b 1
)

rem Detect existing Python virtual environment first, then fall back to system Python.
set "PY_EXE="
if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" set "PY_EXE=%BACKEND_DIR%\.venv\Scripts\python.exe"
if not defined PY_EXE if exist "%BACKEND_DIR%\venv\Scripts\python.exe" set "PY_EXE=%BACKEND_DIR%\venv\Scripts\python.exe"
if not defined PY_EXE if exist "%ROOT%\.venv\Scripts\python.exe" set "PY_EXE=%ROOT%\.venv\Scripts\python.exe"
if not defined PY_EXE if exist "%ROOT%\venv\Scripts\python.exe" set "PY_EXE=%ROOT%\venv\Scripts\python.exe"

if not defined PY_EXE (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        if not defined PY_EXE set "PY_EXE=%%I"
    )
)

if not defined PY_EXE (
    echo ERROR: Python was not found.
    echo Install Python 3.10+ or create a virtual environment in backend\.venv and re-run run_demo.bat.
    pause
    exit /b 1
)

echo       Python: "%PY_EXE%"

rem Verify FastAPI, Uvicorn, and core ML/Excel packages are installed without modifying the environment.
"%PY_EXE%" -c "import importlib.util, sys; req=['fastapi','uvicorn','pydantic','pandas','openpyxl','sklearn','xgboost','joblib']; miss=[m for m in req if importlib.util.find_spec(m) is None]; print('MISSING:' + ','.join(miss)) if miss else print('DEPS_OK'); sys.exit(1 if miss else 0)"
if errorlevel 1 (
    echo ERROR: Required Python package(s^) are missing in "%PY_EXE%".
    echo Install dependencies manually using:
    echo   cd /d "%BACKEND_DIR%"
    echo   "%PY_EXE%" -m pip install -r requirements.txt
    pause
    exit /b 1
)

rem Verify Node.js and npm.cmd are installed.
where node >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js was not found on PATH.
    echo Install Node.js LTS from https://nodejs.org/ and re-run run_demo.bat.
    pause
    exit /b 1
)

where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo ERROR: npm.cmd was not found on PATH.
    echo Repair or reinstall Node.js so npm.cmd is available.
    pause
    exit /b 1
)

rem Install frontend dependencies only if node_modules is missing.
if not exist "%FRONTEND_DIR%\node_modules\" (
    echo       frontend\node_modules not found. Running npm.cmd install...
    pushd "%FRONTEND_DIR%"
    call npm.cmd install
    if errorlevel 1 (
        popd
        echo ERROR: npm.cmd install failed in "%FRONTEND_DIR%".
        echo Check your network connection and Node.js installation, then try again.
        pause
        exit /b 1
    )
    popd
)

echo       Environment checks passed.
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER_PS%" -Action start -ProjectRoot "%ROOT%" -PythonExe "%PY_EXE%"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" (
    echo Launcher exited with code %RC%. See error details above.
)
pause
exit /b %RC%

