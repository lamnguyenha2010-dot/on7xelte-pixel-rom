<#
.SYNOPSIS
    Backup phan vung EFS, CPEFS va BOOT cho Samsung Galaxy J7 Prime (SM-G610F / on7xelte) qua ADB (TWRP).
.DESCRIPTION
    Chay script nay TRUOC KHI wipe hoac flash bat ky Custom ROM nao de bao ve tuyet doi IMEI va song di dong.
#>
[CmdletBinding()]
param(
    [string]$BackupRoot = ''
)

$ErrorActionPreference = 'Stop'
if (-not $BackupRoot) {
    $BackupRoot = Join-Path (Split-Path -Parent $PSScriptRoot) 'backups'
}

function Get-AdbPath {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $fallback = 'C:\dev\android-sdk\platform-tools\adb.exe'
    if (Test-Path $fallback) { return $fallback }
    throw 'Khong tim thay adb.exe. Hay cai Android Platform Tools hoac them adb vao PATH.'
}

$adb = Get-AdbPath
Write-Host "[1/5] Dang kiem tra ket noi ADB..." -ForegroundColor Cyan

$devLines = & $adb devices | Where-Object { $_ -match '^\S+\s+(recovery|device)$' }
if (-not $devLines) {
    throw 'Khong tim thay thiet bi ADB nao o che do recovery/device. Hay cam cap va mo TWRP.'
}
if ($devLines -notmatch '\s+recovery$') {
    throw "Thiet bi chua o che do TWRP recovery ($devLines). Hay khoi dong vao TWRP truoc khi backup EFS!"
}

$deviceName = (& $adb shell getprop ro.product.device).Trim()
if ($deviceName -ne 'on7xelte') {
    throw "Thiet bi ket noi la '$deviceName', khong phai 'on7xelte' (SM-G610F). Dung khan cap!"
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$destDir = Join-Path $BackupRoot $stamp
New-Item -ItemType Directory -Path $destDir -Force | Out-Null

$partitions = @(
    @{ Name = 'efs';   Block = '/dev/block/platform/13540000.dwmmc0/by-name/EFS';   MinBytes = 10MB },
    @{ Name = 'cpefs'; Block = '/dev/block/platform/13540000.dwmmc0/by-name/CPEFS'; MinBytes = 1MB },
    @{ Name = 'boot';  Block = '/dev/block/platform/13540000.dwmmc0/by-name/BOOT';  MinBytes = 16MB }
)

Write-Host "[2/5] Dang dump EFS, CPEFS va BOOT tren thiet bi..." -ForegroundColor Cyan
foreach ($p in $partitions) {
    $remoteTmp = "/tmp/backup_$($p.Name).img"
    $localFile = Join-Path $destDir "$($p.Name).img"

    & $adb shell "dd if=$($p.Block) of=$remoteTmp bs=4096" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Loi khi dd phan vung $($p.Name) ($($p.Block))."
    }

    Write-Host "[3/5] Dang tai $($p.Name).img ve may tinh..." -ForegroundColor Cyan
    & $adb pull $remoteTmp $localFile | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $localFile)) {
        throw "Loi khi pull $remoteTmp ve $localFile."
    }

    & $adb shell "rm -f $remoteTmp" | Out-Null

    $size = (Get-Item $localFile).Length
    if ($size -lt $p.MinBytes) {
        throw "Kich thuoc $($p.Name).img bat thuong ($size bytes < $($p.MinBytes))."
    }
}

Write-Host "[4/5] Dang tinh SHA256 checksum..." -ForegroundColor Cyan
$hashLines = foreach ($p in $partitions) {
    $f = Join-Path $destDir "$($p.Name).img"
    $h = (Get-FileHash -Path $f -Algorithm SHA256).Hash.ToLowerInvariant()
    $szMB = [math]::Round(((Get-Item $f).Length / 1MB), 2)
    "$h  $($p.Name).img ($szMB MB)"
}
$hashLines | Set-Content -Path (Join-Path $destDir 'SHA256SUMS.txt') -Encoding UTF8

Write-Host "[5/5] BACKUP THANH CONG!" -ForegroundColor Green
Write-Host "Thu muc backup: $destDir" -ForegroundColor Green
$hashLines | ForEach-Object { Write-Host "  $_" }
