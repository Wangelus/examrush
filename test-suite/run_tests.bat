@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   ExamRush - Automated Test Suite [24 Cases]
echo ============================================================
echo.

if exist "..\backend\.venv\Scripts\pytest.exe" goto :run_now
echo [ERROR] Python venv not found in ..\backend\.venv
echo Please run ..\start.bat once first to create the virtual environment.
pause
exit /b 1

:run_now
..\backend\.venv\Scripts\pytest -v
echo.
pause
