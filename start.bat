@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   ExamRush - One-Click Launcher (Single-Port Mode)
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found. Please install Python and add it to PATH.
    pause
    exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    python -m venv backend\.venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo [2/4] Installing backend dependencies (Tsinghua PyPI mirror)...
    backend\.venv\Scripts\pip install -r backend\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    if errorlevel 1 (
        echo [WARN] Mirror failed, falling back to official PyPI...
        backend\.venv\Scripts\pip install -r backend\requirements.txt
        if errorlevel 1 (
            echo [ERROR] Failed to install Python dependencies.
            pause
            exit /b 1
        )
    )
) else (
    echo [1/4] Python virtual environment detected.
)

if not exist "frontend\dist\index.html" (
    where npm >nul 2>nul
    if not errorlevel 1 (
        echo [2/4] Building frontend bundle...
        pushd frontend
        if not exist "node_modules" call npm install
        call npm run build
        popd
    ) else (
        echo [WARN] frontend\dist not found and Node.js is not installed. API /docs only.
    )
) else (
    echo [2/4] Pre-built frontend bundle detected (Node.js not required).
)

if not exist "backend\data\examrush.db" (
    echo [3/4] Initializing SQLite demo database...
    pushd backend
    .venv\Scripts\python seed.py
    popd
) else (
    echo [3/4] SQLite database detected (backend\data\examrush.db).
)

echo [4/4] Starting ExamRush server on http://127.0.0.1:8000 ...
echo.
echo   Web UI:      http://127.0.0.1:8000
echo   API Docs:    http://127.0.0.1:8000/docs
echo   Admin Login: admin / admin123
echo   Demo Student: stu01 / 123456
echo   Press Ctrl+C to stop the server.
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
pushd backend
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
popd
pause
