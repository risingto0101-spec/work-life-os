@echo off
setlocal enableextensions
cd /d "%~dp0.."

if not exist "runtime\python\python.exe" goto NO_PY
if not exist "scripts\env_check.py" goto NO_SCRIPT

"runtime\python\python.exe" "scripts\env_check.py"
exit /b 0

:NO_PY
echo.
echo [ERROR] runtime\python\python.exe not found. Extract the zip again.
echo.
pause
exit /b 1

:NO_SCRIPT
echo.
echo [ERROR] scripts\env_check.py not found. The package is incomplete.
echo.
pause
exit /b 1
