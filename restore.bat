@echo off
setlocal enableextensions
cd /d "%~dp0"

if not exist "runtime\python\python.exe" goto NO_PY

echo Close the Work-Life OS window first, then continue.
"runtime\python\python.exe" "scripts\restore_cli.py"
echo.
pause
exit /b 0

:NO_PY
echo.
echo [ERROR] runtime\python\python.exe not found. Extract the zip again.
echo.
pause
exit /b 1
