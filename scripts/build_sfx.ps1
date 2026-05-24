$workDir = Split-Path -Parent $PSScriptRoot
$releaseDir = Join-Path $workDir 'release'
$version = '2.0.0'
$portableDir = Join-Path $releaseDir "VBT-portable-v$version"
$sfxStub = 'C:\Program Files\7-Zip\7z.sfx'
$sfxConfig = Join-Path $PSScriptRoot 'sfx-config.txt'
$archive7z = Join-Path $releaseDir "VBT-Setup-v$version.7z"
$outputExe = Join-Path $releaseDir "VBT-Setup-v$version.exe"

Write-Host 'Creating 7z archive...' -ForegroundColor Cyan
$env:Path = 'C:\Program Files\7-Zip;' + $env:Path
7z a -mx=9 -m0=lzma2 -mmt=on "$archive7z" "$portableDir\*" 2>&1

Write-Host 'Building SFX executable...' -ForegroundColor Cyan
cmd /c "copy /b `"$sfxStub`" + `"$sfxConfig`" + `"$archive7z`" `"$outputExe`""

if (Test-Path $outputExe) {
    $size = (Get-Item $outputExe).Length / 1MB
    $sizeStr = '{0:N0} MB' -f $size
    Write-Host "[OK] VBT-Setup-v2.0.0.exe ($sizeStr)" -ForegroundColor Green
} else {
    Write-Host "[ERROR] SFX build failed" -ForegroundColor Red
}