<# Video Batch Toolkit — 一键环境安装脚本 (增强版)
 PowerShell 5.1+
 用法: powershell -ExecutionPolicy Bypass -File .\scripts\install_deps.ps1
 参数: -SkipFFmpeg -SkipPython -SkipNode -SkipNpm -Force -InstallPortable
#>

param(
    [switch]$SkipFFmpeg, [switch]$SkipPython, [switch]$SkipNode, [switch]$SkipNpm,
    [switch]$Force, [switch]$InstallPortable
)

$ErrorActionPreference = "Continue"
$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
# Resolve to absolute project root regardless of working directory
$PROJECT_ROOT = (Resolve-Path (Join-Path $SCRIPT_DIR "..")).Path
$TOOLS_DIR = Join-Path $PROJECT_ROOT "tools"
$VENV_DIR = Join-Path $PROJECT_ROOT "venv"

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Video Batch Toolkit — 环境安装向导" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

$allOk = $true
$warnings = @()

# ---- 1. PowerShell 执行策略 ----
Write-Host "[1/12] PowerShell 执行策略..." -ForegroundColor Yellow
$policy = Get-ExecutionPolicy -Scope CurrentUser -ErrorAction SilentlyContinue
if ($policy -eq "Restricted" -or $policy -eq "Undefined") {
    try {
        Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
        Write-Host "  [OK] 已开启 (RemoteSigned)" -ForegroundColor Green
    } catch {
        Write-Host "  [WARN] 无法自动设置，请手动运行:" -ForegroundColor Red
        Write-Host "    Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [OK] $policy" -ForegroundColor Green
}

# ---- 2. Visual C++ Redistributable ----
Write-Host "[2/12] Visual C++ Redistributable..." -ForegroundColor Yellow
$vcReg = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64" -ErrorAction SilentlyContinue
if ($vcReg) {
    Write-Host "  [OK] 已安装 (v$($vcReg.Version))" -ForegroundColor Green
} else {
    Write-Host "  [MISS] 未安装" -ForegroundColor Red
    Write-Host "    -> 下载: https://aka.ms/vs/17/release/vc_redist.x64.exe" -ForegroundColor Yellow
    Write-Host "    -> 安装后重新运行此脚本" -ForegroundColor Yellow
    $allOk = $false
}

# ---- 3. Python ----
Write-Host "[3/12] Python..." -ForegroundColor Yellow
$pythonFound = $false
$pythonCmd = "python"
if (-not $SkipPython) {
    # Portable Python first
    $portablePy = Join-Path $TOOLS_DIR "python/python.exe"
    if (Test-Path $portablePy) {
        Write-Host "  [OK] 便携版 Python: $portablePy" -ForegroundColor Green
        $pythonFound = $true
        $pythonCmd = $portablePy
    } else {
        foreach ($py in @("python", "python3", "py")) {
            try {
                $ver = & $py --version 2>$null
                if ($LASTEXITCODE -eq 0) {
                    $vStr = ($ver -replace "Python ","").Trim()
                    $major = [int]($vStr.Split('.')[0])
                    $minor = [int]($vStr.Split('.')[1])
                    if (($major -gt 3) -or ($major -eq 3 -and $minor -ge 10)) {
                        Write-Host "  [OK] $vStr" -ForegroundColor Green
                        $pythonFound = $true
                        $pythonCmd = $py
                        break
                    } elseif ($major -ge 3) {
                        Write-Host "  [WARN] $vStr (需要 3.10+)" -ForegroundColor Yellow
                    }
                }
            } catch {}
        }
    }
    if (-not $pythonFound) {
        Write-Host "  [MISS] Python 3.10+ 未安装" -ForegroundColor Red
        Write-Host "    -> 下载: https://www.python.org/downloads/" -ForegroundColor Yellow
        Write-Host "    -> 安装时勾选 'Add Python to PATH'" -ForegroundColor Yellow
        $allOk = $false
    }
}

# ---- 4. FFmpeg + FFprobe ----
Write-Host "[4/12] FFmpeg + FFprobe..." -ForegroundColor Yellow
$ffmpegFound = $false
if (-not $SkipFFmpeg) {
    # Check project tools/ first
    $localFFmpeg = Join-Path $TOOLS_DIR "ffmpeg/bin/ffmpeg.exe"
    $localProbe = Join-Path $TOOLS_DIR "ffmpeg/bin/ffprobe.exe"
    if (Test-Path $localFFmpeg) {
        $v = & $localFFmpeg -version 2>&1 | Select-Object -First 1
        Write-Host "  [OK] $v" -ForegroundColor Green
        $ffmpegFound = $true
    }
    if (Test-Path $localProbe) {
        Write-Host "  [OK] ffprobe 可用" -ForegroundColor Green
    } elseif ($ffmpegFound) {
        Write-Host "  [WARN] ffprobe 不可用" -ForegroundColor Yellow
    }

    # Check system PATH
    if (-not $ffmpegFound) {
        try {
            $v = & ffmpeg -version 2>$null
            if ($LASTEXITCODE -eq 0) {
                $line = ($v -split "`n")[0]
                Write-Host "  [OK] $line" -ForegroundColor Green
                $ffmpegFound = $true
            }
        } catch {}
    }

    if (-not $ffmpegFound) {
        Write-Host "  [MISS] FFmpeg 未安装" -ForegroundColor Red
        Write-Host "    -> 自动下载中..." -ForegroundColor Cyan
        $installScript = Join-Path $PROJECT_ROOT "scripts/install_ffmpeg.ps1"
        if (Test-Path $installScript) {
            & powershell -NoProfile -ExecutionPolicy Bypass -File $installScript
            if ($LASTEXITCODE -ne 0) {
                Write-Host "  [FAIL] 自动安装失败" -ForegroundColor Red
                Write-Host "    -> 手动下载 Full Build: https://www.gyan.dev/ffmpeg/builds/" -ForegroundColor Yellow
                Write-Host "    -> 解压到 tools/ffmpeg/ 目录" -ForegroundColor Yellow
                $allOk = $false
            }
        } else {
            Write-Host "  [FAIL] 找不到 install_ffmpeg.ps1" -ForegroundColor Red
            $allOk = $false
        }
    }
}

# ---- 5. Python venv + 依赖 ----
Write-Host "[5/12] Python 虚拟环境 + 依赖..." -ForegroundColor Yellow
if (-not $SkipPython -and $pythonFound) {
    if (-not (Test-Path $VENV_DIR) -or $Force) {
        Write-Host "  创建 venv..." -ForegroundColor Cyan
        & $pythonCmd -m venv $VENV_DIR 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [FAIL] venv 创建失败" -ForegroundColor Red
            $allOk = $false
        } else {
            Write-Host "  [OK] venv 已创建" -ForegroundColor Green
        }
    } else {
        Write-Host "  [OK] venv 已存在" -ForegroundColor Green
    }

    if (Test-Path $VENV_DIR) {
        $pip = Join-Path $VENV_DIR "Scripts/pip.exe"
        $reqFile = Join-Path $PROJECT_ROOT "requirements.txt"
        if (-not (Test-Path $reqFile)) {
            @"
# Video Batch Toolkit Python 依赖
opencv-python>=4.8
scikit-image>=0.22
faster-whisper>=1.0
pyannote.audio>=3.1
paddleocr>=2.7
openai>=1.0
flask>=3.0
flask-cors>=4.0
pyyaml>=6.0
pypinyin>=0.49
huggingface-hub>=0.20
"@ | Out-File -FilePath $reqFile -Encoding utf8
        }
        Write-Host "  安装 Python 依赖..." -ForegroundColor Cyan
        & $pip install -r $reqFile --quiet 2>$null
        if ($LASTEXITCODE -eq 0) {
            $count = (& $pip list 2>$null | Measure-Object).Count - 2
            Write-Host "  [OK] 依赖已安装 (~$count packages)" -ForegroundColor Green
        } else {
            Write-Host "  [WARN] 部分依赖安装失败，可能需要手动处理" -ForegroundColor Yellow
            $warnings += "pip 依赖安装有异常"
        }
    }
}

# ---- 6. Node.js ----
Write-Host "[6/12] Node.js..." -ForegroundColor Yellow
$nodeFound = $false
if (-not $SkipNode) {
    try {
        $nv = & node --version 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  [OK] $nv" -ForegroundColor Green
            $nodeFound = $true
        }
    } catch {}
    if (-not $nodeFound) {
        Write-Host "  [MISS] Node.js 未安装 (需要 v20+ LTS)" -ForegroundColor Red
        Write-Host "    -> 下载: https://nodejs.org/" -ForegroundColor Yellow
        $allOk = $false
    }
}

# ---- 7. npm 依赖 ----
Write-Host "[7/12] npm 依赖..." -ForegroundColor Yellow
if (-not $SkipNpm -and $nodeFound) {
    $pkgJson = Join-Path $PROJECT_ROOT "ui/package.json"
    if (Test-Path $pkgJson) {
        Push-Location (Join-Path $PROJECT_ROOT "ui")
        try {
            npm install --silent 2>$null
            if ($LASTEXITCODE -eq 0) {
                Write-Host "  [OK] npm 依赖已安装" -ForegroundColor Green
            } else {
                Write-Host "  [WARN] npm install 失败" -ForegroundColor Yellow
                $warnings += "npm install 失败"
            }
        } finally { Pop-Location }
    }
}

# ---- 8. 磁盘空间 ----
Write-Host "[8/12] 磁盘空间..." -ForegroundColor Yellow
try {
    $drive = (Get-Item $PROJECT_ROOT).PSDrive
    $freeGB = [math]::Round($drive.Free / 1GB, 1)
    if ($freeGB -lt 10) {
        Write-Host "  [WARN] 仅 $freeGB GB 可用 (建议 >=10GB)" -ForegroundColor Yellow
        $warnings += "磁盘空间不足 10GB (当前: ${freeGB}GB)"
    } else {
        Write-Host "  [OK] $freeGB GB 可用" -ForegroundColor Green
    }
} catch { Write-Host "  [SKIP] 无法检测磁盘空间" -ForegroundColor Yellow }

# ---- 9. CUDA / GPU ----
Write-Host "[9/12] CUDA / GPU 加速..." -ForegroundColor Yellow
$cudaAvailable = $false
try {
    $nvsmi = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  [OK] GPU 检测: $nvsmi" -ForegroundColor Green
        $cudaAvailable = $true
    }
} catch {}
if (-not $cudaAvailable) {
    Write-Host "  [INFO] 未检测到 NVIDIA GPU 或 nvidia-smi" -ForegroundColor DarkGray
    Write-Host "    Whisper 将使用 CPU 模式 (GPU 加速可选)" -ForegroundColor DarkGray
}

# ---- 10. 端口 5000 检查 ----
Write-Host "[10/12] 端口 5000 检查..." -ForegroundColor Yellow
$port5000Free = $true
try {
    $conn = (Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue 2>$null)
    if ($conn) {
        Write-Host "  [WARN] 端口 5000 已被占用" -ForegroundColor Yellow
        Write-Host "    -> 可修改 config.yaml 中的 port 设置" -ForegroundColor Yellow
        $port5000Free = $false
        $warnings += "端口 5000 已被占用"
    } else {
        Write-Host "  [OK] 端口 5000 可用" -ForegroundColor Green
    }
} catch {
    Write-Host "  [OK] 端口检测跳过 (非管理员)" -ForegroundColor DarkGray
}

# ---- 11. 中文路径兼容 ----
Write-Host "[11/12] 中文路径兼容..." -ForegroundColor Yellow
$projPath = $PROJECT_ROOT.ToString()
$hasCjk = $projPath -match '[\u4e00-\u9fff]'
if ($hasCjk) {
    try {
        $enc = [System.Text.Encoding]::GetEncoding('GBK')
        $bytes = $enc.GetBytes($projPath)
        $back = $enc.GetString($bytes)
        if ($back -eq $projPath) {
            Write-Host "  [OK] 中文路径 GBK 兼容" -ForegroundColor Green
        } else {
            Write-Host "  [WARN] 路径含 GBK 不兼容字符，建议移至纯英文路径" -ForegroundColor Yellow
            $warnings += "项目路径含 GBK 不兼容字符"
        }
    } catch { Write-Host "  [WARN] GBK 编码检测失败" -ForegroundColor Yellow }
} else {
    Write-Host "  [OK] 纯英文路径" -ForegroundColor Green
}

# ---- 12. 生成配置文件 ----
Write-Host "[12/12] 配置文件..." -ForegroundColor Yellow
$configPath = Join-Path $PROJECT_ROOT "config.yaml"
$configExample = Join-Path $PROJECT_ROOT "config.yaml.example"
if (Test-Path $configExample) {
    if (-not (Test-Path $configPath) -or $Force) {
        Copy-Item $configExample $configPath
        Write-Host "  [OK] config.yaml 已生成" -ForegroundColor Green
        Write-Host "    -> 编辑 config.yaml 填写 LLM API Key 和 HuggingFace Token (可选)" -ForegroundColor Cyan
    } else {
        Write-Host "  [SKIP] config.yaml 已存在 (--Force 可覆盖)" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [WARN] config.yaml.example 不存在" -ForegroundColor Yellow
}

# ---- 创建必要目录 ----
$dirs = @("logs", "output", "temp", "models", "data")
foreach ($dir in $dirs) {
    $p = Join-Path $PROJECT_ROOT $dir
    if (-not (Test-Path $p)) {
        New-Item -ItemType Directory -Path $p -Force | Out-Null
    }
}

# ---- 便携版额外步骤 ----
if ($InstallPortable) {
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Magenta
    Write-Host "  便携版安装" -ForegroundColor Magenta
    Write-Host "========================================" -ForegroundColor Magenta

    # 下载 Python embedded
    $pyEmbedDir = Join-Path $TOOLS_DIR "python"
    if (-not (Test-Path (Join-Path $pyEmbedDir "python.exe"))) {
        Write-Host "下载 Python 嵌入式运行时..." -ForegroundColor Cyan
        $pyZip = Join-Path $env:TEMP "python-embed-amd64.zip"
        $pyUrl = "https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip"
        try {
            Invoke-WebRequest -Uri $pyUrl -OutFile $pyZip -UseBasicParsing
            Expand-Archive -Path $pyZip -DestinationPath $pyEmbedDir -Force
            Remove-Item $pyZip
            Write-Host "  [OK] Python 嵌入式运行时已安装" -ForegroundColor Green
        } catch {
            Write-Host "  [FAIL] Python 嵌入式下载失败: $_" -ForegroundColor Red
        }
    }

    # Enable pip in embed Python
    $pthFile = Join-Path $pyEmbedDir "python312._pth"
    if (Test-Path $pthFile) {
        $pthContent = @"
python312.zip
.
Lib
Lib\site-packages
import site
"@
        Set-Content -Path $pthFile -Value $pthContent -Encoding utf8
    }

    Write-Host ""
    Write-Host "便携版环境就绪！双击 portable_start.bat 启动" -ForegroundColor Green
}

# ---- 总结 ----
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
if ($allOk) {
    Write-Host "  环境就绪！" -ForegroundColor Green
} else {
    Write-Host "  部分环境未就绪，请根据上方 [MISS] 提示修复" -ForegroundColor Yellow
}
if ($warnings.Count -gt 0) {
    Write-Host ""
    Write-Host "  注意事项:" -ForegroundColor Yellow
    foreach ($w in $warnings) { Write-Host "    - $w" -ForegroundColor Yellow }
}
Write-Host ""
Write-Host "  启动命令:" -ForegroundColor White
Write-Host "    npm run dev                        (开发模式)" -ForegroundColor Cyan
Write-Host "    python src/api_server.py           (仅 API 服务器)" -ForegroundColor Cyan
Write-Host "    双击 portable_start.bat            (便携版一键启动)" -ForegroundColor Cyan
Write-Host ""
Write-Host "  HuggingFace Token 配置 (可选，用于说话人分离):" -ForegroundColor DarkGray
Write-Host "    1. 访问 https://huggingface.co/settings/tokens" -ForegroundColor DarkGray
Write-Host "    2. 创建 Access Token" -ForegroundColor DarkGray
Write-Host "    3. 填入 config.yaml 的 subtitle.hf_token 字段" -ForegroundColor DarkGray
Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan