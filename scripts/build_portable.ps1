<# Video Batch Toolkit — 便携版打包脚本
 用法: powershell -ExecutionPolicy Bypass -File .\scripts\build_portable.ps1 [-Version "2.0.0"]
 产出: release/VBT-portable-vX.Y.Z.zip
#>
param([string]$Version = "3.0.0")

$ErrorActionPreference = "Stop"
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$PROJECT_ROOT = (Resolve-Path (Join-Path $SCRIPT_DIR "..")).Path
$RELEASE_DIR = Join-Path $PROJECT_ROOT "release"
$BUILD_DIR = Join-Path $RELEASE_DIR "VBT-portable-v$Version"
$TOOLS_DIR = Join-Path $PROJECT_ROOT "tools"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Video Batch Toolkit — 便携版打包" -ForegroundColor Cyan
Write-Host "  版本: v$Version" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ---- 1. 清理并准备 ----
Write-Host "[1/6] 准备构建目录..." -ForegroundColor Yellow
if (Test-Path $BUILD_DIR) { Remove-Item $BUILD_DIR -Recurse -Force }
New-Item -ItemType Directory -Path $BUILD_DIR -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BUILD_DIR "output") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BUILD_DIR "data") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BUILD_DIR "logs") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BUILD_DIR "temp") -Force | Out-Null

# ---- 2. 复制源码 ----
Write-Host "[2/6] 复制源码..." -ForegroundColor Yellow
$srcFiles = @(
    "src", "scripts", "prompts", "config.yaml.example",
    "requirements.txt", "README.md", "LICENSE", ".gitignore"
)
foreach ($f in $srcFiles) {
    $src = Join-Path $PROJECT_ROOT $f
    if (Test-Path $src) {
        Copy-Item $src -Destination (Join-Path $BUILD_DIR $f) -Recurse -Force
        Write-Host "  [OK] $f" -ForegroundColor DarkGray
    }
}

# ---- 3. 复制启动脚本 ----
Write-Host "[3/6] 创建启动脚本..." -ForegroundColor Yellow
Copy-Item (Join-Path $PROJECT_ROOT "scripts/portable_start.bat") -Destination (Join-Path $BUILD_DIR "启动VBT.bat") -Force

# Create config.yaml from example (never package source config.yaml)
$cfgDir = Join-Path $BUILD_DIR "config.yaml"
# Explicitly remove source config.yaml if it was copied (belt-and-suspenders)
if (Test-Path $cfgDir) { Remove-Item $cfgDir -Force }
Copy-Item (Join-Path $BUILD_DIR "config.yaml.example") -Destination $cfgDir -Force
Write-Host "  [OK] 启动VBT.bat" -ForegroundColor DarkGray

# ---- 4. 复制 Electron dist ----
Write-Host "[4/6] 复制前端构建产物..." -ForegroundColor Yellow
$uiDist = Join-Path $PROJECT_ROOT "ui/dist"
if (Test-Path $uiDist) {
    $targetDist = Join-Path $BUILD_DIR "ui/dist"
    New-Item -ItemType Directory -Path (Join-Path $BUILD_DIR "ui") -Force | Out-Null
    Copy-Item $uiDist -Destination $targetDist -Recurse -Force
    Write-Host "  [OK] ui/dist" -ForegroundColor DarkGray
} else {
    Write-Host "  [WARN] ui/dist 不存在，请先执行 npm run build" -ForegroundColor Yellow
}

# ---- 5. 复制 FFmpeg (如有) ----
Write-Host "[5/6] 复制 FFmpeg..." -ForegroundColor Yellow
$ffmpegSrc = Join-Path $PROJECT_ROOT "tools/ffmpeg"
if (Test-Path $ffmpegSrc) {
    $targetFfmpeg = Join-Path $BUILD_DIR "tools/ffmpeg"
    Copy-Item $ffmpegSrc -Destination $targetFfmpeg -Recurse -Force
    Write-Host "  [OK] ported FFmpeg" -ForegroundColor DarkGray
} else {
    Write-Host "  [SKIP] FFmpeg 未安装 (用户首次启动会自动下载)" -ForegroundColor Yellow
}

# ---- 6. 打包为 ZIP ----
Write-Host "[6/6] 压缩打包..." -ForegroundColor Yellow
$zipPath = Join-Path $RELEASE_DIR "VBT-portable-v$Version.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path $BUILD_DIR -DestinationPath $zipPath -Force
$zipSize = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Write-Host "  [OK] $zipPath ($($zipSize) MB)" -ForegroundColor Green

# 计算 SHA256
$hash = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash
Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  便携版打包完成！" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host "  产物: $zipPath" -ForegroundColor White
Write-Host "  大小: $zipSize MB" -ForegroundColor White
Write-Host "  SHA256: $hash" -ForegroundColor White
Write-Host ""
Write-Host "  使用方式:" -ForegroundColor White
Write-Host "    1. 解压 ZIP 到任意目录" -ForegroundColor White
Write-Host "    2. 双击 启动VBT.bat" -ForegroundColor White
Write-Host "    3. 首次启动会自动安装依赖" -ForegroundColor White
Write-Host ""
Write-Host "  注意：首次启动可能需要 5-10 分钟安装 Python 依赖" -ForegroundColor Yellow