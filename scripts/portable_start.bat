@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion
set "ROOT=%~dp0.."
cd /d "%ROOT%"

echo ========================================
echo   Video Batch Toolkit — 便携版启动
echo ========================================
echo.

REM ---- 第一步：Python 环境 ----
set "PYTHON="
if exist "tools\python\python.exe" (
    set "PYTHON=tools\python\python.exe"
    echo [1/5] 使用便携版 Python...
) else (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
        set "PYTHON=python"
        echo [1/5] 使用系统 Python...
    ) else (
        echo [FAIL] 未找到 Python，请先运行 scripts\install_deps.ps1 -InstallPortable
        pause
        exit /b 1
    )
)

REM ---- 第二步：FFmpeg ----
set "PATH=%ROOT%\tools\ffmpeg\bin;%PATH%"
echo [2/5] FFmpeg 路径已添加

REM ---- 第三步：检查 venv ----
if not exist "venv\Scripts\python.exe" (
    echo [3/5] 创建 Python 虚拟环境...
    !PYTHON! -m venv venv
    echo [3/5] 安装 Python 依赖...
    venv\Scripts\pip install -r requirements.txt --quiet
) else (
    echo [3/5] Python 虚拟环境就绪
)
set "PYTHON_VENV=venv\Scripts\python.exe"

REM ---- 第四步：检查 npm 依赖 ----
if not exist "ui\node_modules" (
    echo [4/5] 安装 npm 依赖...
    cd ui
    call npm install --silent
    cd ..
) else (
    echo [4/5] npm 依赖就绪
)

REM ---- 第五步：启动 ----
echo [5/5] 启动 API 服务器 + Electron 前端...
echo.
echo 正在启动，请稍候...
echo.

REM 启动 Flask API (后台)
start /B "" "%PYTHON_VENV%" "src\api_server.py" --port 5000

REM 等待 API 就绪
:wait_api
timeout /t 1 /nobreak >nul
curl -s http://127.0.0.1:5000/api/health >nul 2>&1
if !errorlevel! neq 0 goto wait_api

echo API 服务器已就绪

REM 启动 Electron
cd ui
call npx electron .