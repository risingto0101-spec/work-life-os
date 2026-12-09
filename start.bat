@echo off
setlocal enableextensions
cd /d "%~dp0"

set "PY=runtime\python\python.exe"

if not exist "%PY%" goto NO_PY
if not exist "backend\run.py" goto NO_APP
if not exist "web\index.html" echo [WARN] web\index.html not found. The page may not load.

"%PY%" "backend\run.py"
set "RC=%ERRORLEVEL%"

rem Ctrl+C and window close also return non-zero. Treat them as a normal stop,
rem otherwise a plain Ctrl+C looks like a crash.
if "%RC%"=="0" goto STOPPED
if "%RC%"=="-1073741510" goto STOPPED
if "%RC%"=="3221225786" goto STOPPED

echo.
echo [ERROR] backend exited abnormally. Exit code: %RC%
echo Read the messages above. If it says the port is busy, close the other window.
echo.
pause
exit /b 1

:STOPPED
echo.
echo [STOPPED] service stopped. Data is already saved on disk.
pause
exit /b 0

:NO_PY
echo.
echo [ERROR] %PY% not found.
echo Reason: the zip was not fully extracted, or only part of the files was copied.
echo Fix   : right-click the zip, choose "Extract All", then run start.bat from the
echo         extracted folder. Do not run start.bat from inside the zip window.
echo.
pause
exit /b 1

:NO_APP
echo.
echo [ERROR] backend\run.py not found. The package is incomplete.
echo Fix   : extract the zip again and keep the folder structure as is.
echo.
pause
exit /b 1
