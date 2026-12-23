@echo off
setlocal EnableExtensions

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "LAUNCHER_PS=%ROOT%\scripts\demo_launcher.ps1"

if not exist "%LAUNCHER_PS%" (
    echo ERROR: Missing launcher helper script: "%LAUNCHER_PS%"
    echo.
    echo Manual safe shutdown:
    echo   Close the "Academic Backend (Port 8000)" and "Academic Frontend (Port 5173)" windows.
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER_PS%" -Action stop -ProjectRoot "%ROOT%"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%

