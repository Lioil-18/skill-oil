# build_api_exe.ps1 — Build api_server.exe with PyInstaller (17 hidden imports)
# Run from video-batch-toolkit/ project root

$ErrorActionPreference = "Stop"
$ScriptDir = $PSScriptRoot
$ProjectRoot = Split-Path $ScriptDir -Parent

Write-Host "=== VBT PyInstaller Build ===" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host ""

$apiScript = Join-Path $ProjectRoot "src\api_server.py"
$outDir    = Join-Path $ProjectRoot "backend\dist"
$workDir   = Join-Path $ProjectRoot "backend\build"

# Clean previous artifacts
if (Test-Path $outDir)  { Remove-Item -Recurse -Force $outDir }
if (Test-Path $workDir) { Remove-Item -Recurse -Force $workDir }
$null = New-Item -ItemType Directory -Force -Path $outDir

# ALL src/lib/ modules (PyInstaller can't auto-detect due to sys.path.insert)
$hiddenImports = @(
    "llm_client",
    "hash_store",
    "meta_bindings",
    "thumbnail",
    "db",
    "dedup",
    "config_manager",
    "whisper_manager",
    "ffprobe_reader",
    "prompt_manager",
    "smart_sorter",
    "asr_pipeline",
    "diarization_pipeline",
    "llm_optimizer",
    "llm_summarizer",
    "subtitle_aligner",
    "voice_extractor"
)

# Pip packages that might also be missed
$hiddenImports += @(
    "flask", "flask_cors", "yaml", "openai", "httpx",
    "huggingface_hub", "torch", "packaging",
    "pyannote.audio", "pyannote.core", "pyannote.metrics",
    "faster_whisper", "whisper", "tqdm"
)

$hiArgs = ($hiddenImports | ForEach-Object { "--hidden-import=$_" }) -join " "

Write-Host "Building api_server.exe with $($hiddenImports.Count) hidden imports..." -ForegroundColor Yellow
Write-Host ""

# Run PyInstaller (one-file, no console window)
$pyinstallerArgs = @(
    "--onefile",
    "--name", "api_server",
    "--distpath", $outDir,
    "--workpath", $workDir,
    "--specpath", $outDir,
    "--noconsole"
) + $hiArgs.Split(" ") + @($apiScript)

Write-Host "pyinstaller $($pyinstallerArgs -join ' ')" -ForegroundColor DarkGray
Write-Host ""

$proc = Start-Process -FilePath "pyinstaller" -ArgumentList $pyinstallerArgs -NoNewWindow -Wait -PassThru

if ($proc.ExitCode -ne 0) {
    Write-Host "ERROR: PyInstaller failed (exit code $($proc.ExitCode))" -ForegroundColor Red
    exit $proc.ExitCode
}

$exe = Join-Path $outDir "api_server.exe"
if (Test-Path $exe) {
    $size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
    Write-Host "SUCCESS: $exe (${size}MB)" -ForegroundColor Green
} else {
    Write-Host "ERROR: api_server.exe not found at $exe" -ForegroundColor Red
    exit 1
}

# Copy to win-unpacked resources/backend/
$targetDir = Join-Path $ProjectRoot "release\v2.0.0\win-unpacked\resources\backend"
if (Test-Path $targetDir) {
    Copy-Item $exe -Destination "$targetDir\api_server.exe" -Force
    Write-Host "Copied to: $targetDir\api_server.exe" -ForegroundColor Green
}

Write-Host "`nDone." -ForegroundColor Cyan