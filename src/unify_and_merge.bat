@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: ==============================================================
:: Video Batch Toolkit - Mo Kuai 2: Can Shu Tong Yi Yu Pi Liang He Bing
:: Shi Yong: unify_and_merge.bat [Gong Zuo Mu Lu]
:: ==============================================================

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."
set "LIB_DIR=%PROJECT_ROOT%\src\lib"
set "LOG_DIR=%PROJECT_ROOT%\logs"
set "OUTPUT_DIR=%PROJECT_ROOT%\output"

set "WORK_DIR=%~1"
if "%WORK_DIR%"=="" set "WORK_DIR=%cd%"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
set "LOG_FILE=%LOG_DIR%\unify_merge.log"

goto :MAIN

:: ==============================================================
:: Han Shu Ding Yi
:: ==============================================================

:LOG
echo [%date% %time%] [%~1] %~2
echo [%date% %time%] [%~1] %~2 >> "%LOG_FILE%"
exit /b 0

:LOG_INFO
call :LOG "INFO" "%~1"
exit /b 0

:LOG_ERROR
call :LOG "ERROR" "%~1"
echo [ERROR] %~1
exit /b 1

:: ==============================================================
:: Zhu Luo Ji
:: ==============================================================

:MAIN

call :LOG_INFO "========== unify_and_merge.bat Kai Shi =========="
call :LOG_INFO "Gong Zuo Mu Lu: %WORK_DIR%"

:: Step 1: Jian Ce FFmpeg
call :LOG_INFO "Jian Ce FFmpeg..."
where ffmpeg >nul 2>&1
if errorlevel 1 (
    call :LOG_ERROR "Wei Zhao Dao ffmpeg"
    exit /b 1
)

:: Step 2: Sao Miao Shi Pin Wen Jian
call :LOG_INFO "Sao Miao Shi Pin Wen Jian..."
set "VIDEO_COUNT=0"
set "FILELIST_TXT=%TEMP%\video_list_%RANDOM%.txt"

for %%e in (mp4 avi mov mkv flv wmv) do (
    for %%f in ("%WORK_DIR%\*.%%e") do (
        if exist "%%~f" (
            set /a VIDEO_COUNT += 1
            set "VIDEO_!VIDEO_COUNT!=%%~f"
            echo %%~f >> "%FILELIST_TXT%"
        )
    )
)

call :LOG_INFO "Zhao Dao !VIDEO_COUNT! Ge Shi Pin Wen Jian"

if !VIDEO_COUNT!==0 (
    call :LOG_ERROR "Wei Zhao Dao Ren He Shi Pin Wen Jian"
    del "%FILELIST_TXT%" 2>nul
    exit /b 2
)

if !VIDEO_COUNT!==1 (
    call :LOG_INFO "Zhi You 1 Ge Shi Pin, Tiao Guo He Bing"
    set "SINGLE_FILE=!VIDEO_1!"
    goto :TRANSCODE_SINGLE
)

:: Step 3: Diao Yong ffprobe_reader Jian Ce Can Shu
call :LOG_INFO "Jian Ce Shi Pin Can Shu Jian Rong Xing..."
python "%LIB_DIR%\ffprobe_reader.py" --batch "%FILELIST_TXT%" --check-concat --output "%TEMP%\params_%RANDOM%.json" 2>"%TEMP%\ffprobe_err_%RANDOM%.txt"
if errorlevel 1 (
    type "%TEMP%\ffprobe_err_*.txt" >> "%LOG_FILE%" 2>nul
    call :LOG_ERROR "ffprobe_reader.py Zhi Xing Shi Bai"
    del "%FILELIST_TXT%" 2>nul
    endlocal
    exit /b 1
)

:: Jian Cha concat.compatible Zi Duan
findstr /C:"\"compatible\": true" "%TEMP%\params_*.json" >nul 2>&1
if not errorlevel 1 (
    call :LOG_INFO "Suo You Can Shu Yi Zhi Qie Jun Wei mp4, Tiao Guo Zhuan Ma"
    goto :DIRECT_CONCAT
)

call :LOG_INFO "Can Shu Bu Yi Zhi, Kai Shi Zhuan Ma Tong Yi..."

:: Step 4: Zhu Wen Jian Zhuan Ma
set "UNIFIED_COUNT=0"
for /L %%i in (1,1,!VIDEO_COUNT!) do (
    set "INPUT_FILE=!VIDEO_%%i!"
    set "BASE_NAME=!INPUT_FILE:~0,-4!"
    set "UNIFIED_FILE=!BASE_NAME!_unified.mp4"
    
    call :LOG_INFO "Zhuan Ma: !INPUT_FILE!"
    
    ffmpeg -y -i "!INPUT_FILE!" ^
        -vf "scale=min(1920,iw):min(1080,ih):force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2" ^
        -r 30 ^
        -c:v libx264 -crf 18 -preset medium ^
        -pix_fmt yuv420p ^
        -c:a aac -b:a 192k -ar 48000 -ac 2 ^
        -movflags +faststart ^
        -loglevel error -stats ^
        "!UNIFIED_FILE!" >> "%LOG_FILE%" 2>&1
    
    if errorlevel 1 (
        call :LOG_ERROR "Zhuan Ma Shi Bai: !INPUT_FILE!"
        goto :CLEANUP
    )
    
    if not exist "!UNIFIED_FILE!" (
        call :LOG_ERROR "Zhuan Ma Wen Jian Wei Sheng Cheng: !UNIFIED_FILE!"
        goto :CLEANUP
    )
    
    set /a UNIFIED_COUNT += 1
    set "UNIFIED_!UNIFIED_COUNT!=!UNIFIED_FILE!"
)

call :LOG_INFO "Zhuan Ma Wan Cheng, Gong !UNIFIED_COUNT! Ge Wen Jian"

:: Step 5: Sheng Cheng filelist.txt Bing He Bing
call :LOG_INFO "Sheng Cheng filelist.txt..."
set "CONCAT_FILE=%WORK_DIR%\filelist.txt"
> "%CONCAT_FILE%" (
    for /L %%i in (1,1,!UNIFIED_COUNT!) do (
        echo file '!UNIFIED_%%i!'
    )
)

call :LOG_INFO "Kai Shi FFmpeg concat He Bing..."
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
set "OUTPUT_FILE=%OUTPUT_DIR%\compressed_merged.mp4"

ffmpeg -y -f concat -safe 0 -i "%CONCAT_FILE%" ^
    -c copy ^
    -loglevel error -stats ^
    "%OUTPUT_FILE%" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    call :LOG_ERROR "FFmpeg He Bing Shi Bai"
    goto :CLEANUP
)

:: Step 6: Qing Li Zhong Jian Wen Jian
:CLEANUP
call :LOG_INFO "Qing Li Zhong Jian Wen Jian..."
for /L %%i in (1,1,!VIDEO_COUNT!) do (
    set "INPUT_FILE=!VIDEO_%%i!"
    set "BASE_NAME=!INPUT_FILE:~0,-4!"
    set "UNIFIED_FILE=!BASE_NAME!_unified.mp4"
    if exist "!UNIFIED_FILE!" del "!UNIFIED_FILE!" 2>nul
)
del "%FILELIST_TXT%" 2>nul
del "%CONCAT_FILE%" 2>nul
for %%f in ("%TEMP%\params_*.json") do del "%%f" 2>nul

if exist "%OUTPUT_FILE%" (
    for %%s in ("%OUTPUT_FILE%") do call :LOG_INFO "Wan Cheng: %OUTPUT_FILE% (%%~zs bytes)"
    call :LOG_INFO "========== unify_and_merge.bat Wan Cheng =========="
    endlocal
    exit /b 0
) else (
    call :LOG_ERROR "Shu Chu Wen Jian Wei Sheng Cheng"
    endlocal
    exit /b 6
)

:: ==============================================================
:: Zhi Jie He Bing (Can Shu Yi Zhi)
:: ==============================================================

:DIRECT_CONCAT
call :LOG_INFO "Sheng Cheng filelist.txt Zhi Jie He Bing..."
set "CONCAT_FILE=%WORK_DIR%\filelist.txt"
> "%CONCAT_FILE%" (
    for /L %%i in (1,1,!VIDEO_COUNT!) do (
        echo file '!VIDEO_%%i!'
    )
)

if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
set "OUTPUT_FILE=%OUTPUT_DIR%\compressed_merged.mp4"

ffmpeg -y -f concat -safe 0 -i "%CONCAT_FILE%" ^
    -c copy ^
    -loglevel error -stats ^
    "%OUTPUT_FILE%" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    call :LOG_ERROR "FFmpeg He Bing Shi Bai"
    del "%FILELIST_TXT%" 2>nul
    del "%CONCAT_FILE%" 2>nul
    exit /b 5
)

del "%FILELIST_TXT%" 2>nul
del "%CONCAT_FILE%" 2>nul
for %%s in ("%OUTPUT_FILE%") do call :LOG_INFO "Wan Cheng: %OUTPUT_FILE% (%%~zs bytes)"
call :LOG_INFO "========== unify_and_merge.bat Wan Cheng =========="
endlocal
exit /b 0

:: ==============================================================
:: Dan Wen Jian Zhuan Ma
:: ==============================================================

:TRANSCODE_SINGLE
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
set "BASE_NAME=%~n1"
set "OUTPUT_FILE=%OUTPUT_DIR%\%BASE_NAME%_unified.mp4"

call :LOG_INFO "Zhuan Ma Dan Wen Jian: %SINGLE_FILE%"

ffmpeg -y -i "%SINGLE_FILE%" ^
    -vf "scale=min(1920,iw):min(1080,ih):force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2" ^
    -r 30 ^
    -c:v libx264 -crf 18 -preset medium ^
    -pix_fmt yuv420p ^
    -c:a aac -b:a 192k -ar 48000 -ac 2 ^
    -movflags +faststart ^
    -loglevel error -stats ^
    "%OUTPUT_FILE%" >> "%LOG_FILE%" 2>&1

if errorlevel 1 (
    call :LOG_ERROR "FFmpeg Zhuan Ma Shi Bai"
    exit /b 7
)

for %%s in ("%OUTPUT_FILE%") do call :LOG_INFO "Wan Cheng: %OUTPUT_FILE% (%%~zs bytes)"
call :LOG_INFO "========== unify_and_merge.bat Wan Cheng =========="
endlocal
exit /b 0