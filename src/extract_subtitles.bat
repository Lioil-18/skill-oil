@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: Video Batch Toolkit - Yu Yin Wen An Ti Qu
set "PROJECT_ROOT=%~dp0.."
set "LIB_DIR=%PROJECT_ROOT%\src\lib"
set "LOG_DIR=%PROJECT_ROOT%\logs"
set "OUTPUT_DIR=%PROJECT_ROOT%\output"

set "INPUT=%~1"
if "%INPUT%"=="" (
    echo Usage: extract_subtitles.bat input.mp4 [options]
    exit /b 2
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
set "LOG_FILE=%LOG_DIR%\extract_subtitles.log"
set "BASE_NAME=%~n1"

echo [%date% %time%] [INFO] ========== extract_subtitles.bat Kai Shi ========== >> "%LOG_FILE%"
echo [%date% %time%] [INFO] Input: %INPUT% >> "%LOG_FILE%"

:: Step 1: Ti Qu Yin Pin
echo [1/4] Ti Qu Yin Pin...
set "AUDIO_WAV=%OUTPUT_DIR%\%BASE_NAME%_audio.wav"
python "%LIB_DIR%\voice_extractor.py" "%INPUT%" --output "%AUDIO_WAV%" --denoise
if errorlevel 1 (
    echo [ERROR] Yin Pin Ti Qu Shi Bai
    exit /b 1
)

:: Step 2: ASR Zhuan Xie
echo [2/4] ASR Zhuan Xie (Ke Neng Xu Yao Xia Zai Mo Xing, Qing Nai Xin Deng Dai)...
set "ASR_JSON=%OUTPUT_DIR%\%BASE_NAME%_asr.json"
python "%LIB_DIR%\asr_pipeline.py" "%AUDIO_WAV%" --output "%ASR_JSON%"
if errorlevel 1 (
    echo [ERROR] ASR Zhuan Xie Shi Bai
    exit /b 1
)

:: Step 3: Shuo Hua Ren Fen Li (Ke Xuan)
set "DIA_JSON="
set /p DO_DIARIZE="Shi Fou Jin Xing Shuo Hua Ren Fen Li? (y/n, Mo Ren n): "
if /i "!DO_DIARIZE!"=="y" (
    echo [3/4] Shuo Hua Ren Fen Li...
    set "DIA_JSON=%OUTPUT_DIR%\%BASE_NAME%_diarization.json"
    python "%LIB_DIR%\diarization_pipeline.py" "%AUDIO_WAV%" --output "!DIA_JSON!"
    if errorlevel 1 (
        echo [WARN] Shuo Hua Ren Fen Li Shi Bai, Tiao Guo
        set "DIA_JSON="
    )
)

:: Step 4: Dui Qi Shu Chu
if "!DIA_JSON!"=="" (
    echo [4/4] Sheng Cheng Wen An (Wu Shuo Hua Ren Biao Qian)...
    python "%LIB_DIR%\subtitle_aligner.py" "%ASR_JSON%" --output "%OUTPUT_DIR%\%BASE_NAME%_transcript.json" --format json
    python "%LIB_DIR%\subtitle_aligner.py" "%ASR_JSON%" --output "%OUTPUT_DIR%\%BASE_NAME%_transcript.md" --format markdown
) else (
    echo [4/4] Sheng Cheng Dai Shuo Hua Ren De Wen An...
    python "%LIB_DIR%\subtitle_aligner.py" "%ASR_JSON%" "!DIA_JSON!" --output "%OUTPUT_DIR%\%BASE_NAME%_transcript.json" --format json
    python "%LIB_DIR%\subtitle_aligner.py" "%ASR_JSON%" "!DIA_JSON!" --output "%OUTPUT_DIR%\%BASE_NAME%_transcript.md" --format markdown
)

:: Qing Li Yin Pin Wen Jian
del "%AUDIO_WAV%" 2>nul

echo.
echo [OK] Wan Cheng!
echo   JSON: %OUTPUT_DIR%\%BASE_NAME%_transcript.json
echo   Markdown: %OUTPUT_DIR%\%BASE_NAME%_transcript.md

echo [%date% %time%] [INFO] ========== extract_subtitles.bat Wan Cheng ========== >> "%LOG_FILE%"
endlocal