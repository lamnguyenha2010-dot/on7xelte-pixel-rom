<#
.SYNOPSIS
    Kiem tra backup EFS, xac minh SHA256 file ROM va day file ZIP sang SM-G610F (TWRP) de flash.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$RomZip,

    [string]$Sha256File = '',

    [switch]$SkipBackupCheck
)

$ErrorActionPreference = 'Stop'

function Get-AdbPath {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $fallback = 'C:\dev\android-sdk\platform-tools\adb.exe'
    if (Test-Path $fallback) { return $fallback }
    throw 'Khong tim thay adb.exe.'
}

$romItem = Get-Item -Path $RomZip -ErrorAction Stop
$repoRoot = Split-Path -Parent $PSScriptRoot
$backupRoot = Join-Path $repoRoot 'backups'

if (-not $SkipBackupCheck) {
    $efsFiles = Get-ChildItem -Path $backupRoot -Filter 'efs.img' -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.Length -ge 10MB }
    if (-not $efsFiles) {
        throw "CHUA CO BACKUP EFS trong '$backupRoot'! Hay chay .\scripts\backup_efs_and_boot.ps1 truoc khi flash de tranh mat IMEI."
    }
    Write-Host "[OK] Da xac nhan co ban backup EFS hop le." -ForegroundColor Green
}

if (-not $Sha256File) {
    $candidate = "$($romItem.FullName).sha256sum"
    if (Test-Path $candidate) { $Sha256File = $candidate }
}

if ($Sha256File) {
    if (-not (Test-Path $Sha256File)) {
        throw "Khong tim thay file checksum: $Sha256File"
    }
    $expectedLine = (Get-Content -Path $Sha256File -TotalCount 1).Trim()
    $expectedHash = ($expectedLine -split '\s+')[0].ToLowerInvariant()
    $actualHash = (Get-FileHash -Path $romItem.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($expectedHash -ne $actualHash) {
        throw "SHA256 KHONG KHOP! Ky vong=$expectedHash | Thuc te=$actualHash"
    }
    Write-Host "[OK] SHA256 khop chinh xac: $actualHash" -ForegroundColor Green
} else {
    Write-Warning "Khong co file .sha256sum de doi chieu. Bo qua buoc kiem tra checksum."
}

$adb = Get-AdbPath
$devState = (& $adb devices | Where-Object { $_ -match '^\S+\s+recovery$' })
if (-not $devState) {
    throw 'Hay dua SM-G610F vao TWRP Recovery truoc khi chay flash_rom.ps1.'
}
$deviceName = (& $adb shell getprop ro.product.device).Trim()
if ($deviceName -ne 'on7xelte') {
    throw "Thiet bi ket noi la '$deviceName', khong phai 'on7xelte'."
}

$remoteZip = "/sdcard/$($romItem.Name)"
Write-Host "[*] Dang day $($romItem.Name) ($([math]::Round($romItem.Length / 1MB, 1)) MB) vao $remoteZip..." -ForegroundColor Cyan
& $adb push $romItem.FullName $remoteZip
if ($LASTEXITCODE -ne 0) {
    throw "Loi adb push file ROM vao $remoteZip."
}

Write-Host "`n=== HUONG DAN FLASH TRONG TWRP TREN DIEN THOAI ===" -ForegroundColor Yellow
Write-Host "1. Chon [Wipe] -> [Advanced Wipe]"
Write-Host "2. Tich CHON 4 muc sau (TUYET DOI KHONG chon Internal Storage / MicroSD / EFS):"
Write-Host "   - Dalvik / ART Cache"
Write-Host "   - System"
Write-Host "   - Data"
Write-Host "   - Cache"
Write-Host "3. Vuot thanh 'Swipe to Wipe'"
Write-Host "4. Quay lai man hinh chinh -> chon [Install] -> chon file: $remoteZip"
Write-Host "5. Vuot 'Swipe to Confirm Flash' (GApps & toi uu da tich hop san trong ROM, khong can flash them GApps!)"
Write-Host "6. Chon [Reboot System] (lan khoi dong dau mat ~3-5 phut)"
Write-Host "7. Sau khi vao man hinh chinh, bat USB Debugging va chay: .\scripts\verify_device.ps1`n"
