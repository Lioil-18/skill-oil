@echo off
chcp 65001 >nul 2>&1

:: Video Batch Toolkit - API Server Launcher
set "PROJECT_ROOT=%~dp0.."
set "SRC_DIR=%PROJECT_ROOT%\src"
set "LOG_DIR=%PROJECT_ROOT%\logs"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo ===== Video Batch Toolkit API Server =====
echo Xiang Mu Mu Lu: %PROJECT_ROOT%
echo.

:: Jian Ce Yi Lai
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Wei Zhao Dao Python
    pause
    exit /b 1
)

python -c "import flask" 2>nul
if errorlevel 1 (
    echo [WARN] Flask Wei An Zhuang, Kai Shi An Zhuang...
    pip install flask flask-cors
    if errorlevel 1 (
        echo [ERROR] Flask An Zhuang Shi Bai
        pause
        exit /b 1
    )
)

:: Qi Dong Fu Wu Qi
echo Flask API Server: http://127.0.0.1:5000
echo Duan Kou: 5000
echo.
python "%SRC_DIR%\api_server.py" %*

pause