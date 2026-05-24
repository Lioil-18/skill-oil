$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$PROJECT_ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
$PROJECT_ROOT = Split-Path -Parent $PROJECT_ROOT
$toolsDir = Join-Path $PROJECT_ROOT "tools"
$ffmpegUrl = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
$zipPath = Join-Path $toolsDir "ffmpeg.zip"

Write-Host "===== FFmpeg Install =====" -ForegroundColor Cyan

if (-not (Test-Path $toolsDir)) {
    New-Item -ItemType Directory -Path $toolsDir -Force | Out-Null
}

$ffmpegExe = Get-ChildItem -Path $toolsDir -Filter "ffmpeg.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($ffmpegExe) {
    Write-Host "[SKIP] FFmpeg already exists: $($ffmpegExe.FullName)" -ForegroundColor Yellow
    & $ffmpegExe.FullName -version 2>&1 | Select-Object -First 1
    exit 0
}

Write-Host "[1/4] Downloading FFmpeg..." -ForegroundColor Cyan
try {
    Invoke-WebRequest -Uri $ffmpegUrl -OutFile $zipPath -UseBasicParsing
    $sizeMB = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
    Write-Host "[OK] Downloaded: $sizeMB MB" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Download failed: $_" -ForegroundColor Red
    exit 1
}

Write-Host "[2/4] Extracting..." -ForegroundColor Cyan
try {
    Expand-Archive -Path $zipPath -DestinationPath $toolsDir -Force
    Write-Host "[OK] Extracted" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Extract failed: $_" -ForegroundColor Red
    exit 1
}

Write-Host "[3/4] Moving to tools/ffmpeg/ ..." -ForegroundColor Cyan
$extracted = Get-ChildItem -Path $toolsDir -Directory -Filter "ffmpeg-*" | Select-Object -First 1
if ($extracted) {
    $targetDir = Join-Path $toolsDir "ffmpeg"
    if (Test-Path $targetDir) { Remove-Item $targetDir -Recurse -Force }
    Move-Item -Path $extracted.FullName -Destination $targetDir -Force
    Write-Host "[OK] Moved to: $targetDir" -ForegroundColor Green
}

Write-Host "[4/4] Verifying..." -ForegroundColor Cyan
$ffmpegPath = Join-Path $toolsDir "ffmpeg\bin\ffmpeg.exe"
$ffprobePath = Join-Path $toolsDir "ffmpeg\bin\ffprobe.exe"

if ((Test-Path $ffmpegPath) -and (Test-Path $ffprobePath)) {
    Write-Host "[OK] ffmpeg.exe found" -ForegroundColor Green
    Write-Host "[OK] ffprobe.exe found" -ForegroundColor Green
    $ver = & $ffmpegPath -version 2>&1 | Select-Object -First 1
    Write-Host "Version: $ver" -ForegroundColor Cyan
    Remove-Item $zipPath -Force
    Write-Host "[OK] Cleaned up zip" -ForegroundColor Green
} else {
    Write-Host "[ERROR] Files incomplete" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "===== FFmpeg Install Complete =====" -ForegroundColor Green
Write-Host "ffmpeg: $ffmpegPath"
Write-Host "ffprobe: $ffprobePath"
$binDir = Join-Path $toolsDir "ffmpeg\bin"
Write-Host "Add to PATH or config.yaml: $binDir"