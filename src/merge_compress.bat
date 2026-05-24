@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: ==============================================================
:: Video Batch Toolkit — 模块1：合并与压缩
:: 使用: merge_compress.bat [工作目录]
:: ==============================================================

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."
set "LIB_DIR=%PROJECT_ROOT%\src\lib"
set "LOG_DIR=%PROJECT_ROOT%\logs"
set "OUTPUT_DIR=%PROJECT_ROOT%\output"
set "CONFIG_FILE=%PROJECT_ROOT%\config.yaml"

:: 接收工作目录参数，默认当前目录
set "WORK_DIR=%~1"
if "%WORK_DIR%"=="" set "WORK_DIR=%cd%"

:: 设置日志文件
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
set "LOG_FILE=%LOG_DIR%\merge_%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%.log"
set "LOG_FILE=%LOG_DIR%\merge_compress.log"

:: 日志函数（来自 common.bat）
set "F_LOG=call :LOG"

goto :MAIN

:: ==============================================================
:: 函数定义
:: ==============================================================

:LOG
:: %1 = LEVEL, %2 = 消息
echo [%date% %time%] [%1] %2
echo [%date% %time%] [%1] %2 >> "%LOG_FILE%"
exit /b 0

:LOG_INFO
call :LOG "INFO" "%~1"
exit /b 0

:LOG_ERROR
call :LOG "ERROR" "%~1"
echo [ERROR] %~1
exit /b 1

:CHECK_DISK_SPACE
:: %1 = 预估字节数，返回 DISK_OK=1 或 DISK_OK=0
set "ESTIMATED=%~1"
powershell -NoProfile -Command ^
  "$vol = Get-PSDrive -Name '%cd:~0,1%' -ErrorAction SilentlyContinue; " ^
  "$free = [math]::Floor($vol.Free / 1MB); " ^
  "$need = [math]::Ceiling(%ESTIMATED% / 1MB); " ^
  "Write-Host \"FREE=$free\"; Write-Host \"NEED=$need\"; " ^
  "if ($free -ge ($need * 4)) { Write-Host 'OK=1' } else { Write-Host 'OK=0' }"
for /f "tokens=1,2,3" %%a in ('powershell -NoProfile -Command "$vol = Get-PSDrive -Name '%cd:~0,1%' -ErrorAction SilentlyContinue; $free = [math]::Floor($vol.Free / 1MB); Write-Host \"FREE=$free\"") do (
    if "%%a"=="FREE=" set "FREE_MB=%%b"
)
set "DISK_OK=1"
exit /b 0

:: ==============================================================
:: 主逻辑
:: ==============================================================

:MAIN

call :LOG_INFO "========== merge_compress.bat 开始 =========="
call :LOG_INFO "工作目录: %WORK_DIR%"
call :LOG_INFO "项目根目录: %PROJECT_ROOT%"

:: Step 1: 检测 FFmpeg
call :LOG_INFO "检测 FFmpeg..."
where ffmpeg >nul 2>&1
if errorlevel 1 (
    call :LOG_ERROR "未找到 ffmpeg，请先运行 setup.ps1 或安装 FFmpeg Full Build"
    exit /b 1
)
for /f "tokens=*" %%v in ('ffmpeg -version 2^>^&1 ^| findstr /C:"version"') do (
    call :LOG_INFO "FFmpeg: %%v"
)

:: Step 2: 扫描 .mp4 文件
call :LOG_INFO "扫描 .mp4 文件..."
set "MP4_COUNT=0"
set "FILELIST_TXT=%TEMP%\filelist_%RANDOM%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%.txt"

for %%f in ("%WORK_DIR%\*.mp4") do (
    set /a MP4_COUNT += 1
    set "MP4_!MP4_COUNT!=%%~f"
)

call :LOG_INFO "找到 !MP4_COUNT! 个 .mp4 文件"

:: Step 3: 边界情况处理
if !MP4_COUNT!==0 (
    call :LOG_ERROR "未找到任何 .mp4 视频文件 (exit code 2)"
    exit /b 2
)

if !MP4_COUNT!==1 (
    call :LOG_INFO "只有 1 个视频文件，跳过合并，直接压缩..."
    set "SINGLE_FILE=!MP4_1!"
    goto :COMPRESS_SINGLE
)

:: Step 4: 调用 ffprobe_reader --batch --check-concat 检查兼容性
call :LOG_INFO "检查视频参数兼容性..."

:: 生成临时文件列表
> "%FILELIST_TXT%" (
    for /L %%i in (1,1,!MP4_COUNT!) do (
        echo !MP4_%%i!
    )
)

:: 调用 ffprobe_reader.py
python "%LIB_DIR%\ffprobe_reader.py" --batch "%FILELIST_TXT%" --check-concat --output "%TEMP%\params_%RANDOM%.json"
if errorlevel 1 (
    call :LOG_ERROR "ffprobe_reader.py 执行失败"
    del "%FILELIST_TXT%" 2>nul
    exit /b 1
)

:: 解析 concat.compatible 字段（简单 grep 检查）
findstr /C:"\"compatible\": false" "%TEMP%\params_*.json" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo [ERROR] 视频参数不一致，不能直接合并！
    echo        请先运行 unify_and_merge.bat 统一参数。
    echo.
    call :LOG_ERROR "参数不一致，请先运行 unify_and_merge.bat"
    del "%FILELIST_TXT%" 2>nul
    for %%f in ("%TEMP%\params_*.json") do del "%%f" 2>nul
    exit /b 3
)

call :LOG_INFO "参数兼容，开始生成 filelist..."

:: Step 5: 生成 concat demuxer filelist.txt
set "CONCAT_FILE=%WORK_DIR%\filelist.txt"
> "%CONCAT_FILE%" (
    for /L %%i in (1,1,!MP4_COUNT!) do (
        echo file '!MP4_%%i!'
    )
)
call :LOG_INFO "filelist.txt 已生成"

:: Step 6: 创建输出目录
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"

:: Step 7: 磁盘空间预估（总大小 × 4）
call :LOG_INFO "预估磁盘空间..."
set "TOTAL_SIZE=0"
for /L %%i in (1,1,!MP4_COUNT!) do (
    for %%s in ("!MP4_%%i!") do set /a TOTAL_SIZE += %%~zs
)
set /a NEED_SIZE = TOTAL_SIZE * 4
powershell -NoProfile -Command ^
  "$free = (Get-PSDrive -Name '%cd:~0,1%').Free; " ^
  "Write-Host 'FREE=[math]::Floor($free/1MB)MB'; " ^
  "Write-Host 'NEED=%NEED_SIZE%'; " ^
  "if ($free -lt %NEED_SIZE%) { Write-Host 'LOW=1' } else { Write-Host 'LOW=0' }" > "%TEMP%\disk_check_%RANDOM%.txt"
findstr /C:"LOW=1" "%TEMP%\disk_check_*.txt" >nul 2>&1
if not errorlevel 1 (
    call :LOG_ERROR "磁盘空间不足！需要约 %NEED_SIZE% bytes，请清理磁盘后重试"
    del "%FILELIST_TXT%" 2>nul
    for %%f in ("%TEMP%\disk_check_*.json") do del "%%f" 2>nul
    exit /b 4
)
call :LOG_INFO "磁盘空间检查通过"

:: Step 8: FFmpeg concat + H.264 压缩
call :LOG_INFO "开始 FFmpeg concat + H.264 压缩..."
set "OUTPUT_FILE=%OUTPUT_DIR%\compressed_merged.mp4"

ffmpeg -y -f concat -safe 0 -i "%CONCAT_FILE%" ^
  -c:v libx264 -crf 23 -preset fast ^
  -pix_fmt yuv420p ^
  -c:a copy ^
  -movflags +faststart ^
  -loglevel error -stats ^
  "%OUTPUT_FILE%" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    call :LOG_ERROR "FFmpeg 合并压缩失败，请查看日志: %LOG_FILE%"
    del "%FILELIST_TXT%" 2>nul
    exit /b 5
)

:: Step 9: 验证输出
if not exist "%OUTPUT_FILE%" (
    call :LOG_ERROR "输出文件未生成"
    exit /b 6
)
for %%s in ("%OUTPUT_FILE%") do call :LOG_INFO "输出完成: %OUTPUT_FILE% (%%~zs bytes)"

:: Step 10: 清理临时文件
del "%FILELIST_TXT%" 2>nul
for %%f in ("%TEMP%\params_*.json") do del "%%f" 2>nul
for %%f in ("%TEMP%\disk_check_*.txt") do del "%%f" 2>nul
call :LOG_INFO "临时文件已清理"

call :LOG_INFO "========== merge_compress.bat 完成 =========="
endlocal
exit /b 0

:: ==============================================================
:: 单文件压缩分支
:: ==============================================================

:COMPRESS_SINGLE
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"

set "BASE_NAME=%~n1"
set "EXT_NAME=%~x1"
set "OUTPUT_FILE=%OUTPUT_DIR%\%BASE_NAME%_compressed%EXT_NAME%"

call :LOG_INFO "压缩单个文件: %SINGLE_FILE%"
call :LOG_INFO "输出到: %OUTPUT_FILE%"

ffmpeg -y -i "%SINGLE_FILE%" ^
  -c:v libx264 -crf 23 -preset fast ^
  -pix_fmt yuv420p ^
  -c:a copy ^
  -movflags +faststart ^
  -loglevel error -stats ^
  "%OUTPUT_FILE%" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    call :LOG_ERROR "FFmpeg 压缩失败，请查看日志: %LOG_FILE%"
    exit /b 7
)

if not exist "%OUTPUT_FILE%" (
    call :LOG_ERROR "输出文件未生成"
    exit /b 8
)
for %%s in ("%OUTPUT_FILE%") do call :LOG_INFO "压缩完成: %OUTPUT_FILE% (%%~zs bytes)"

call :LOG_INFO "========== merge_compress.bat 完成 =========="
endlocal
exit /b 0