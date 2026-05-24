@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: ===== 初始化日志 =====
set LOG_DIR=logs
if not exist "!LOG_DIR!" mkdir "!LOG_DIR!"
set LOG_FILE=!LOG_DIR!\%~n0_%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%.log
set LOG_FILE=!LOG_FILE: =0!

:: ===== LOG_INFO =====
:LOG_INFO
echo [%date% %time%] [INFO] %~1
echo [%date% %time%] [INFO] %~1>>"!LOG_FILE!"
goto :eof

:: ===== LOG_ERROR =====
:LOG_ERROR
echo [%date% %time%] [ERROR] %~1
echo [%date% %time%] [ERROR] %~1>>"!LOG_FILE!"
exit /b 1

:: ===== LOG_DEBUG =====
:LOG_DEBUG
if not "!DEBUG!"=="1" goto :eof
echo [%date% %time%] [DEBUG] %~1
echo [%date% %time%] [DEBUG] %~1>>"!LOG_FILE!"
goto :eof

:: ===== CREATE_TEMP_DIR =====
:CREATE_TEMP_DIR
set TEMP_DIR=%TEMP%\video_batch_%RANDOM%
mkdir "!TEMP_DIR!" 2>nul
call :LOG_INFO "临时目录: !TEMP_DIR!"
goto :eof

:: ===== CLEANUP =====
:CLEANUP
if defined TEMP_DIR (
    if exist "!TEMP_DIR!" (
        rmdir /s /q "!TEMP_DIR!"
        call :LOG_INFO "已清理临时目录: !TEMP_DIR!"
    )
)
goto :eof

:: ===== CHECK_DISK_SPACE =====
:CHECK_DISK_SPACE
:: %1 = 目标目录  %2 = 预估字节数(4x源文件大小)
if "%~2"=="" goto :eof
for /f "tokens=3" %%i in ('dir "%~1" 2^>nul ^| find "可用字节"') do set FREE=%%i
if not defined FREE goto :eof
if !FREE! LSS %~2 (
    call :LOG_ERROR "磁盘空间不足！需要 %~2 字节，剩余 !FREE! 字节"
)
goto :eof
