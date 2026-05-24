@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: Video Batch Toolkit - LLM Wen An Chu Li Liu Cheng
set "PROJECT_ROOT=%~dp0.."
set "LIB_DIR=%PROJECT_ROOT%\src\lib"
set "OUTPUT_DIR=%PROJECT_ROOT%\output"

if "%1"=="" (
    echo Usage: llm_workflow.bat transcript.json [operation] [options]
    echo   Operations: optimize ^| summarize ^| all
    exit /b 2
)

set "TRANSCRIPT=%1"
shift
set "OP=%1"
if "%OP%"=="" set "OP=all"
shift

if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"

echo ===== LLM Wen An Chu Li Liu Cheng =====
echo Shu Ru: %TRANSCRIPT%
echo Cao Zuo: %OP%
echo.

set "BASE_NAME=%~n1"

if /i "%OP%"=="optimize" goto :DO_OPTIMIZE
if /i "%OP%"=="summarize" goto :DO_SUMMARIZE
if /i "%OP%"=="all" goto :DO_ALL
echo [ERROR] Wu Xiao Cao Zuo: %OP%
exit /b 1

:DO_OPTIMIZE
set /p STYLE="Qing Shu Ru Feng Ge (polish/shorten/expand/platform_douyin/platform_bilibili/platform_xiaohongshu, Mo Nin polish): "
if "!STYLE!"=="" set "STYLE=polish"
echo.
echo [1/1] LLM You Hua (Feng Ge: !STYLE!)...
python "%LIB_DIR%\llm_optimizer.py" "%TRANSCRIPT%" --style "!STYLE!" --output "%OUTPUT_DIR%\%BASE_NAME%_optimized.json"
if errorlevel 1 exit /b 1
echo [OK] Shu Chu: %OUTPUT_DIR%\%BASE_NAME%_optimized.json
goto :DONE

:DO_SUMMARIZE
set /p TOPIC="Qing Shu Ru Shi Pin Hua Ti (Ke Xuan): "
echo.
echo [1/1] LLM Nei Rong Fen Xi...
python "%LIB_DIR%\llm_summarizer.py" "%TRANSCRIPT%" --topic "!TOPIC!" --output "%OUTPUT_DIR%\%BASE_NAME%_analysis.json"
if errorlevel 1 exit /b 1
echo [OK] Shu Chu: %OUTPUT_DIR%\%BASE_NAME%_analysis.json
goto :DONE

:DO_ALL
echo [1/2] You Hua Wen An...
python "%LIB_DIR%\llm_optimizer.py" "%TRANSCRIPT%" --output "%OUTPUT_DIR%\%BASE_NAME%_optimized.json"
echo [2/2] Nei Rong Fen Xi...
python "%LIB_DIR%\llm_summarizer.py" "%TRANSCRIPT%" --output "%OUTPUT_DIR%\%BASE_NAME%_analysis.json"
echo.
echo [OK] Fan Cheng!
echo   Wu Hua: %OUTPUT_DIR%\%BASE_NAME%_optimized.json
echo   Fen Xi: %OUTPUT_DIR%\%BASE_NAME%_analysis.json
goto :DONE

:DONE
endlocal