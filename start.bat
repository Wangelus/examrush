@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   ExamRush 期末冲刺刷题系统 - 一键启动脚本
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.10 及以上版本并勾选 Add to PATH。
    pause
    exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/4] 首次运行：正在创建 Python 虚拟环境...
    python -m venv backend\.venv
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败。
        pause
        exit /b 1
    )
    echo [2/4] 正在安装后端依赖（使用国内镜像加速）...
    backend\.venv\Scripts\pip install -r backend\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    if errorlevel 1 (
        echo [提示] 镜像安装失败，尝试官方源安装...
        backend\.venv\Scripts\pip install -r backend\requirements.txt
        if errorlevel 1 (
            echo [错误] 依赖安装失败，请检查网络连接。
            pause
            exit /b 1
        )
    )
) else (
    echo [1/4] 已检测到 Python 虚拟环境。
)

if not exist "frontend\dist\index.html" (
    where npm >nul 2>nul
    if not errorlevel 1 (
        echo [2/4] 未检测到前端打包产物，正在自动执行 npm run build...
        pushd frontend
        if not exist "node_modules" call npm install
        call npm run build
        popd
    ) else (
        echo [提示] 未找到 frontend\dist 且本机未安装 Node.js，仅后端接口文档 /docs 可用。
    )
) else (
    echo [2/4] 已检测到预编译前端产物（免装 Node.js 直接运行）。
)

if not exist "backend\data\examrush.db" (
    echo [3/4] 首次运行：正在初始化演示数据库与示例题库...
    pushd backend
    .venv\Scripts\python seed.py
    popd
) else (
    echo [3/4] 已检测到本地 SQLite 数据库（backend\data\examrush.db）。
)

echo [4/4] 正在启动 ExamRush 服务（单端口 http://127.0.0.1:8000）...
echo.
echo   系统首页：   http://127.0.0.1:8000
echo   接口文档：   http://127.0.0.1:8000/docs
echo   管理员账号： admin / admin123
echo   学生账号：   stu01 / 123456（也可自行注册）
echo   按 Ctrl+C 可停止服务。
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
pushd backend
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
popd
pause
