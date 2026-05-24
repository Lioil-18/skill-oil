<#
    Video Batch Toolkit - Windows One-Click Startup Script
    Usage:
        .\start.ps1                     # API server only, port 5000
        .\start.ps1 -Port 5001          # Custom port
        .\start.ps1 -Gui                # API server + Electron GUI
        .\start.ps1 -Gui -Port 5000     # GUI with custom port
        .\start.ps1 -Debug              # Debug mode (API only)
    Stop:
        Close the PowerShell window, or run .\stop.ps1
#>

param(
    [int]$Port = 5000,
    [switch]$Gui,
    [switch]$Debug
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = 'C:\Users\36434\.claude\projects\video-batch-toolkit'
$LogDir = Join-Path $ProjectRoot 'logs'
$DateStr = (Get-Date).ToString('yyyy-MM-dd')
$LogFile = Join-Path $LogDir "server_$DateStr.log"
$UiDir = Join-Path $ProjectRoot 'ui'

# ==================================================================
# 1. Ensure logs directory exists
# ==================================================================
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
    Write-Host "[OK] Log directory created: $LogDir" -ForegroundColor Green
}

# ==================================================================
# 2. Clean up stale process on target port
# ==================================================================
function Clear-Port {
    param([int]$TargetPort)
    Write-Host "[..] Checking port $TargetPort ..." -ForegroundColor Cyan
    $netstatOutput = netstat -ano 2>$null
    $matchPattern = ":$TargetPort\s+.*LISTENING"
    $pidLine = $netstatOutput | Select-String $matchPattern
    if ($pidLine) {
        $procId = ($pidLine -split '\s+')[-1]
        if ($procId) {
            try {
                $staleProc = Get-Process -Id $procId -ErrorAction Stop
                Write-Host "[!!] Port $TargetPort is occupied by $($staleProc.ProcessName) (PID=$procId), killing..." -ForegroundColor Yellow
                Stop-Process -Id $procId -Force
                Start-Sleep -Seconds 1
                Write-Host "[OK] Stale process cleaned" -ForegroundColor Green
            } catch {
                Write-Host "[WARN] Cannot stop PID=$procId via Get-Process, trying taskkill..." -ForegroundColor Yellow
                taskkill /F /PID $procId 2>$null
                Start-Sleep -Seconds 1
            }
        }
    } else {
        Write-Host "[OK] Port $TargetPort is free" -ForegroundColor Green
    }
}

Clear-Port -TargetPort $Port
# Electron dev server also uses port 5173
if ($Gui) {
    Clear-Port -TargetPort 5173
}

# ==================================================================
# 3. Start services
# ==================================================================
if ($Gui) {
    # ── GUI mode: npm run dev handles Vite + Electron + API server ──

    # Check Node.js
    $NodeExe = (Get-Command node -ErrorAction SilentlyContinue).Source
    if (-not $NodeExe) {
        Write-Host "[FATAL] Node.js not found. Please install Node.js 18+" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Node.js: $NodeExe" -ForegroundColor Green

    # Check npm
    $NpmExe = (Get-Command npm -ErrorAction SilentlyContinue).Source
    if (-not $NpmExe) {
        Write-Host "[FATAL] npm not found" -ForegroundColor Red
        exit 1
    }

    # Check node_modules
    if (-not (Test-Path (Join-Path $UiDir 'node_modules'))) {
        Write-Host "[..] Installing UI dependencies (npm install)..." -ForegroundColor Cyan
        Push-Location $UiDir
        try {
            npm install 2>&1 | Out-File -FilePath $LogFile -Append -Encoding utf8
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[FATAL] npm install failed. Check log: $LogFile" -ForegroundColor Red
                Pop-Location
                exit 1
            }
        } finally {
            Pop-Location
        }
        Write-Host "[OK] Dependencies installed" -ForegroundColor Green
    }

    Write-Host "[..] Starting Electron app via npm run dev..." -ForegroundColor Cyan
    Write-Host "[..] (Vite + Electron + API server are managed automatically)" -ForegroundColor DarkGray
    Write-Host "[..] Log: $LogFile" -ForegroundColor DarkGray

    $npmPsi = New-Object System.Diagnostics.ProcessStartInfo
    $npmPsi.FileName = $NpmExe
    $npmPsi.Arguments = 'run dev'
    $npmPsi.WorkingDirectory = $UiDir
    $npmPsi.UseShellExecute = $false
    $npmPsi.RedirectStandardOutput = $true
    $npmPsi.RedirectStandardError = $true
    $npmPsi.CreateNoWindow = $false

    $npmProc = New-Object System.Diagnostics.Process
    $npmProc.StartInfo = $npmPsi
    $npmProc.Start() | Out-Null

    $PidFile = Join-Path $LogDir 'server.pid'
    $npmProc.Id | Out-File -FilePath $PidFile -Encoding utf8

    Write-Host ('=' * 56) -ForegroundColor Cyan
    Write-Host '  Video Batch Toolkit - GUI Mode' -ForegroundColor White
    Write-Host ('=' * 56) -ForegroundColor Cyan
    Write-Host "  Electron    : starting (watch for the window)" -ForegroundColor Yellow
    Write-Host "  Vite dev    : http://localhost:5173" -ForegroundColor Yellow
    Write-Host "  API server  : managed by Electron" -ForegroundColor DarkGray
    Write-Host "  Log         : $LogFile" -ForegroundColor Yellow
    Write-Host ''
    Write-Host "  Stop        : Close the Electron window, then press Ctrl+C" -ForegroundColor White
    Write-Host ('=' * 56) -ForegroundColor Cyan
    Write-Host ''
    Write-Host 'Waiting for Electron... Press Ctrl+C to stop all services.' -ForegroundColor DarkGray

    try {
        while (-not $npmProc.HasExited) {
            Start-Sleep -Seconds 3
        }
        Write-Host "[!!] npm dev process exited (exit code=$($npmProc.ExitCode))" -ForegroundColor Red
    } finally {
        if (-not $npmProc.HasExited) {
            Write-Host "[..] Shutting down..." -ForegroundColor Cyan
            $npmProc.Kill()
            Write-Host "[OK] Stopped" -ForegroundColor Green
        }
        # Cleanup port 5000 in case Electron left the API server running
        Clear-Port -TargetPort $Port
        Clear-Port -TargetPort 5173
        if (Test-Path $PidFile) {
            Remove-Item $PidFile -Force
        }
    }

} else {
    # ── Headless mode: API server only ──

    $PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
    if (-not $PythonExe) {
        $PythonExe = (Get-Command python3 -ErrorAction SilentlyContinue).Source
    }
    if (-not $PythonExe) {
        Write-Host "[FATAL] Python not found. Please install Python 3.10+" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Python: $PythonExe" -ForegroundColor Green

    $ServerScript = Join-Path $ProjectRoot 'src\api_server.py'

    $argList = @(
        $ServerScript,
        '--port', $Port,
        '--host', '127.0.0.1'
    )
    if ($Debug) { $argList += '--debug' }

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $PythonExe
    $psi.Arguments = $argList -join ' '
    $psi.WorkingDirectory = $ProjectRoot
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi

    $PidFile = Join-Path $LogDir 'server.pid'
    $proc.Id | Out-File -FilePath $PidFile -Encoding utf8

    $proc.Start() | Out-Null

    Write-Host "[OK] API Server started (PID=$($proc.Id))" -ForegroundColor Green
    Write-Host "[..] Log file: $LogFile" -ForegroundColor Cyan

    # Verify service is healthy
    $BaseUrl = "http://127.0.0.1:$Port"
    $MaxRetries = 20
    $RetryDelay = 1.5
    $Success = $false

    Write-Host "[..] Waiting for service to be ready..." -ForegroundColor Cyan
    for ($i = 1; $i -le $MaxRetries; $i++) {
        try {
            $response = Invoke-RestMethod -Uri "$BaseUrl/api/health" -TimeoutSec 3 -ErrorAction Stop
            $statusText = $response.status
            Write-Host "[OK] Service responded: $statusText" -ForegroundColor Green
            $Success = $true
            break
        } catch {
            if ($i -eq 1) {
                Write-Host "[..] First health check failed (normal, server is initializing)" -ForegroundColor DarkGray
            }
            Start-Sleep -Seconds $RetryDelay
        }
    }

    if (-not $Success) {
        $timeoutSec = [math]::Round($MaxRetries * $RetryDelay)
        Write-Host "[FAIL] Service did not start within $timeoutSec seconds" -ForegroundColor Red
        Write-Host "[FAIL] Check log: $LogFile" -ForegroundColor Red
        exit 1
    }

    Write-Host ''
    Write-Host ('=' * 56) -ForegroundColor Cyan
    Write-Host '  Video Batch Toolkit - Service Ready' -ForegroundColor White
    Write-Host ('=' * 56) -ForegroundColor Cyan
    Write-Host "  URL       : $BaseUrl" -ForegroundColor Yellow
    Write-Host "  Health    : $BaseUrl/api/health" -ForegroundColor Yellow
    Write-Host "  Log       : $LogFile" -ForegroundColor Yellow
    Write-Host "  FFmpeg    : $LogDir\ffmpeg_*.log" -ForegroundColor DarkGray
    Write-Host ''
    Write-Host "  Stop      : .\stop.ps1" -ForegroundColor White
    Write-Host "           or close this window" -ForegroundColor DarkGray
    Write-Host ('=' * 56) -ForegroundColor Cyan

    Write-Host ''
    Write-Host 'Press Ctrl+C to stop the service and exit' -ForegroundColor DarkGray
    try {
        while ($true) {
            if ($proc.HasExited) {
                Write-Host "[!!] API Server exited unexpectedly (exit code=$($proc.ExitCode))" -ForegroundColor Red
                Write-Host "[!!] Check log: $LogFile" -ForegroundColor Red
                break
            }
            Start-Sleep -Seconds 5
        }
    } finally {
        if (-not $proc.HasExited) {
            Write-Host "[..] Shutting down service..." -ForegroundColor Cyan
            $proc.Kill()
            Write-Host "[OK] Service stopped" -ForegroundColor Green
        }
        if (Test-Path $PidFile) {
            Remove-Item $PidFile -Force
        }
    }
}