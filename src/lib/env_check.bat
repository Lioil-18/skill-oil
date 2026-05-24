@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

set LOG_DIR=logs
if not exist logs mkdir logs
set LOG_FILE=logs\env_check.log

echo [%date% %time%] [INFO] 开始环境检测...>>%LOG_FILE%

:: 1. ffmpeg
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo [FAIL] ffmpeg 未找到
    echo 请安装 FFmpeg Full Build: https://www.gyan.dev/ffmpeg/builds/
    exit /b 1
)
for /f "tokens=2" %%i in ('ffmpeg -version 2^>^&1 ^| findstr /b "ffmpeg version"') do set VER=%%i
echo [OK] ffmpeg !VER!
echo [%date% %time%] [OK] ffmpeg !VER!>>%LOG_FILE%

:: 2. ffprobe
where ffprobe >nul 2>&1
if errorlevel 1 (
    echo [FAIL] ffprobe 未找到
    exit /b 1
)
echo [OK] ffprobe 可用
echo [%date% %time%] [OK] ffprobe 可用>>%LOG_FILE%

:: 3. Python
where python >nul 2>&1
if errorlevel 1 (
    echo [FAIL] python 未找到
    exit /b 1
)
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYVER=%%i
echo [OK] Python !PYVER!
echo [%date% %time%] [OK] Python !PYVER!>>%LOG_FILE%

:: 4. 编码器
set ENC_OK=1
ffmpeg -encoders 2>nul | findstr /C:"libx264" >nul 2>&1 || set ENC_OK=0
ffmpeg -encoders 2>nul | findstr /C:"libx265" >nul 2>&1 || set ENC_OK=0
ffmpeg -encoders 2>nul | findstr /C:" aac " >nul 2>&1 || set ENC_OK=0
if !ENC_OK! equ 0 (
    echo [FAIL] 编码器 libx264/libx265/aac 不完整，请安装 FFmpeg Full Build
    exit /b 1
)
echo [OK] 编码器: libx264 libx265 aac
echo [%date% %time%] [OK] 编码器: libx264 libx265 aac>>%LOG_FILE%

:: 5. 滤镜
set FLT_OK=1
ffmpeg -filters 2>nul | findstr /C:" scale " >nul 2>&1 || set FLT_OK=0
ffmpeg -filters 2>nul | findstr /C:" fps " >nul 2>&1 || set FLT_OK=0
ffmpeg -filters 2>nul | findstr /C:" format " >nul 2>&1 || set FLT_OK=0
ffmpeg -filters 2>nul | findstr /C:" concat " >nul 2>&1 || set FLT_OK=0
if !FLT_OK! equ 0 (
    echo [FAIL] 滤镜 scale/fps/format/concat 不完整
    exit /b 1
)
echo [OK] 滤镜: scale fps format concat
echo [%date% %time%] [OK] 滤镜: scale fps format concat>>%LOG_FILE%

echo.
echo 环境就绪！
echo [%date% %time%] [INFO] 环境就绪>>%LOG_FILE%
exit /b 0
