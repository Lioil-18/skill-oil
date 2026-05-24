<#
    Video Batch Toolkit - Stop Service Script
    Usage:
        .\stop.ps1
        .\stop.ps1 -Port 5001
#>

param(
    [int]$Port = 5000
)

$ErrorActionPreference = 'Continue'
$ProjectRoot = 'C:\Users\36434\.claude\projects\video-batch-toolkit'
$LogDir = Join-Path $ProjectRoot 'logs'
$PidFile = Join-Path $LogDir 'server.pid'

Write-Host "[..] Looking for Video Batch Toolkit service processes..." -ForegroundColor Cyan

$stopped = $false

# Method 1: via PID file
if (Test-Path $PidFile) {
    $savedPid = (Get-Content $PidFile -Raw).Trim()
    try {
        $proc = Get-Process -Id $savedPid -ErrorAction Stop
        Write-Host "[!!] Killing PID=$savedPid ($($proc.ProcessName))..." -ForegroundColor Yellow
        Stop-Process -Id $savedPid -Force
        Start-Sleep -Seconds 1
        Write-Host "[OK] Service stopped (PID=$savedPid)" -ForegroundColor Green
        $stopped = $true
    } catch {
        Write-Host "[..] PID file process no longer exists" -ForegroundColor DarkGray
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

# Method 2: via port scan
$pidLine = netstat -ano 2>$null | Select-String ":$Port\s+.*LISTENING"
if ($pidLine) {
    $procId = ($pidLine -split '\s+')[-1]
    Write-Host "[!!] Port $Port still has a leftover process (PID=$procId), force killing..." -ForegroundColor Yellow
    try {
        Stop-Process -Id $procId -Force
        Start-Sleep -Seconds 1
        Write-Host "[OK] Leftover process cleaned" -ForegroundColor Green
        $stopped = $true
    } catch {
        taskkill /F /PID $procId 2>$null
        Write-Host "[OK] taskkill executed" -ForegroundColor Green
        $stopped = $true
    }
}

if (-not $stopped) {
    Write-Host "[OK] No running service found" -ForegroundColor Green
}

Write-Host "[OK] Port $Port is released" -ForegroundColor Green