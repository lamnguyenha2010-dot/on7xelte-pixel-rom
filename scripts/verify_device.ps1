<#
.SYNOPSIS
    Kiem tra sau khi flash NovaOS 11 tren SM-G610F da boot vao Android 11 (qua ADB).
#>
[CmdletBinding()]
param(
    [switch]$ExpectGapps = $true,
    [string]$RomName = 'NovaOS',
    [string]$KernelTag = 'NovaKernel-7870'
)

$ErrorActionPreference = 'Stop'

function Get-AdbPath {
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $fallback = 'C:\dev\android-sdk\platform-tools\adb.exe'
    if (Test-Path $fallback) { return $fallback }
    throw 'Khong tim thay adb.exe.'
}

$adb = Get-AdbPath
$devOnline = & $adb devices | Where-Object { $_ -match '^\S+\s+device$' }
if (-not $devOnline) {
    throw 'Khong thay thiet bi ADB o trang thai Android (device). Hay bat USB Debugging va cap quyen tren man hinh dien thoai.'
}

function Invoke-AdbShell([string]$Cmd) {
    $out = & $adb shell $Cmd 2>&1
    return ($out -join "`n").Trim()
}

$results = New-Object System.Collections.Generic.List[object]
function Add-Check([string]$Name, [bool]$Passed, [string]$Actual, [string]$Expected) {
    $results.Add([PSCustomObject]@{
        Check    = $Name
        Status   = if ($Passed) { 'PASS' } else { 'FAIL' }
        Actual   = $Actual
        Expected = $Expected
    })
}

$release = Invoke-AdbShell 'getprop ro.build.version.release'
Add-Check 'Android Version' ($release -eq '11') $release '11'

$device = Invoke-AdbShell 'getprop ro.product.device'
Add-Check 'Device Codename' ($device -eq 'on7xelte') $device 'on7xelte'

$novaosVer = Invoke-AdbShell 'getprop ro.novaos.version'
$displayId = Invoke-AdbShell 'getprop ro.build.display.id'
$romBrandingActual = if ($novaosVer) { "$novaosVer ($displayId)" } else { $displayId }
$romBrandingOk = ($novaosVer -match [regex]::Escape($RomName)) -or ($displayId -match [regex]::Escape($RomName))
Add-Check 'NovaOS Branding' $romBrandingOk $romBrandingActual "Contains $RomName"

$kernelVer = Invoke-AdbShell 'uname -r'
Add-Check 'Custom Kernel Tag' ($kernelVer -match [regex]::Escape($KernelTag)) $kernelVer "Contains $KernelTag"

$swaps = Invoke-AdbShell 'cat /proc/swaps'
$zramOk = $swaps -match 'zram0\s+partition\s+(\d+)' -and ([int64]$Matches[1] -ge 1400000)
Add-Check 'ZRAM Active (~1.5GB)' $zramOk ($swaps -replace "`n", ' | ') '>= 1400000 KB on zram0'

$compAlgo = Invoke-AdbShell 'cat /sys/block/zram0/comp_algorithm'
Add-Check 'ZRAM LZ4 Compression' ($compAlgo -match '\[lz4\]') $compAlgo '[lz4]'

$hiFreq0 = Invoke-AdbShell 'cat /sys/devices/system/cpu/cpu0/cpufreq/interactive/hispeed_freq'
Add-Check 'CPU0 hispeed_freq' ($hiFreq0 -eq '1144000') $hiFreq0 '1144000'

$hiLoad0 = Invoke-AdbShell 'cat /sys/devices/system/cpu/cpu0/cpufreq/interactive/go_hispeed_load'
Add-Check 'CPU0 go_hispeed_load' ($hiLoad0 -eq '70') $hiLoad0 '70'

$ra = Invoke-AdbShell 'cat /sys/block/mmcblk0/queue/read_ahead_kb'
Add-Check 'eMMC read_ahead_kb' ($ra -eq '128') $ra '128'

$sched = Invoke-AdbShell 'cat /sys/block/mmcblk0/queue/scheduler'
Add-Check 'eMMC I/O Scheduler' ($sched -match '\[noop\]') $sched '[noop]'

$blur = Invoke-AdbShell 'getprop ro.surface_flinger.supports_background_blur'
Add-Check 'SurfaceFlinger Blur Off' ($blur -eq 'false') $blur 'false'

$adbSec = Invoke-AdbShell 'getprop ro.adb.secure'
Add-Check 'ADB Secure Hardening' ($adbSec -eq '1') $adbSec '1'

if ($ExpectGapps) {
    $gms = Invoke-AdbShell 'pm list packages com.google.android.gms'
    $vending = Invoke-AdbShell 'pm list packages com.android.vending'
    Add-Check 'Play Services & Store' (($gms -match 'com.google.android.gms') -and ($vending -match 'com.android.vending')) "$gms | $vending" 'Both installed'
}

$results | Format-Table -AutoSize

$failed = @($results | Where-Object { $_.Status -eq 'FAIL' })
if ($failed.Count -gt 0) {
    Write-Warning "$($failed.Count) muc kiem tra chua dat."
    exit 1
}
Write-Host 'TAT CA KIEM TRA KY THUAT NOVAOS 11 DEU DAT!' -ForegroundColor Green
