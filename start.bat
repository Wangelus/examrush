@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   ExamRush - One-Click Launcher [Single-Port Mode]
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 goto :no_python

if exist "backend\.venv\Scripts\python.exe" goto :venv_ok
echo [1/4] Creating Python virtual environment...
python -m venv backend\.venv
if errorlevel 1 goto :venv_fail
echo [1/4] Installing backend dependencies from Tsinghua mirror...
backend\.venv\Scripts\pip install -r backend\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if not errorlevel 1 goto :venv_ok
echo [WARN] Mirror failed, falling back to official PyPI...
backend\.venv\Scripts\pip install -r backend\requirements.txt
if errorlevel 1 goto :pip_fail
goto :venv_ok

:venv_ok
echo [1/4] Python virtual environment ready.

if exist "frontend\dist\index.html" goto :dist_ok
where npm >nul 2>nul
if errorlevel 1 goto :dist_missing
echo [2/4] Building frontend bundle...
pushd frontend
if not exist "node_modules" call npm install
call npm run build
popd
goto :dist_done

:dist_missing
echo [2/4] WARN: frontend\dist missing and Node.js not found. Only /docs API is available.
goto :dist_done

:dist_ok
echo [2/4] Pre-built frontend bundle ready - Node.js not required.

:dist_done
if exist "backend\data\examrush.db" goto :db_ok
echo [3/4] Initializing SQLite demo database...
pushd backend
.venv\Scripts\python seed.py
popd
goto :db_done

:db_ok
echo [3/4] SQLite database ready: backend\data\examrush.db

:db_done
echo [4/4] Starting ExamRush server at http://127.0.0.1:8000 ...
echo.
echo   Web UI:       http://127.0.0.1:8000
echo   API Docs:     http://127.0.0.1:8000/docs
echo   Admin Login:  admin / admin123
echo   Demo Student: stu01 / 123456
echo   Press Ctrl+C to stop the server.
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
pushd backend
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
popd
echo.
echo Server stopped.
pause
exit /b 0

:no_python
echo [ERROR] Python 3.10+ not found. Please install Python and add it to PATH.
pause
exit /b 1

:venv_fail
echo [ERROR] Failed to create Python virtual environment.
pause
exit /b 1

:pip_fail
echo [ERROR] Failed to install backend dependencies. Please check network.
pause
exit /b 1
