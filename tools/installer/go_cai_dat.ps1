# Gỡ Auto Photo Desk 1 click. Gọi qua Go_Cai_Dat.bat hoặc Settings → Apps → Auto Photo Desk → Uninstall.
#
# Hỏi có giữ lại cài đặt không:
#   * Giữ (mặc định): xoá chương trình, giữ config.json (FTP, cài đặt), presets\, logo\, ref\, splash_logo.png
#     trong thư mục cài, để lần cài sau dùng lại.
#   * Không giữ: xoá sạch thư mục cài.
# Luôn xoá shortcut Desktop / Start Menu và mục trong Settings → Apps.
# KHÔNG đụng tới ảnh và thư mục .autoedit\ trong các thư mục ảnh (sao, nhãn, chỉnh màu, thiết kế của từng ảnh).
#
# Tham số: -Quiet (không hỏi, giữ cài đặt), -Purge (xoá cả cài đặt), -App <thư mục cài>.
param(
    [switch]$Quiet,
    [switch]$Purge,
    [string]$App = ""
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }

$AppName = "CES Studio"
$RegKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\AutoPhotoDesk"
$UserData = @("config.json", "presets", "logo", "ref", "splash_logo.png")

Add-Type -AssemblyName System.Windows.Forms
$Owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }   # hộp thoại luôn nổi trên cùng

function Msg([string]$text, [string]$buttons = "OK", [string]$icon = "Information", [string]$def = "Button1") {
    return [System.Windows.Forms.MessageBox]::Show($Owner, $text, $AppName, $buttons, $icon, $def).ToString()
}

# ------------------------------------------------------------------ thư mục cài
if (-not $App) {
    $here = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
    if (Test-Path (Join-Path $here "install_info.json")) {
        $App = $here
    } elseif (Test-Path $RegKey) {
        $App = (Get-ItemProperty -Path $RegKey).InstallLocation
    }
    if (-not $App) { $App = Join-Path $env:LOCALAPPDATA "AutoPhotoDesk" }
}
$App = [IO.Path]::GetFullPath($App).TrimEnd("\")

# Bản cài bằng file Setup .exe: dùng trình gỡ của nó (uninstall.exe) cho đồng bộ
$nsisUninst = Join-Path $App "uninstall.exe"
if (Test-Path $nsisUninst) {
    $a = @()
    if ($Quiet) { $a += "/S" }
    if ($a.Count -gt 0) { Start-Process -FilePath $nsisUninst -ArgumentList $a } else { Start-Process -FilePath $nsisUninst }
    exit 0
}
$installed = Test-Path (Join-Path $App "install_info.json")
if (-not $installed) {
    if (-not $Quiet) { [void](Msg ("Không tìm thấy bản cài " + $AppName + " ở:`n" + $App) "OK" "Warning") }
    exit 1
}

# Script đang nằm trong thư mục sắp xoá: chép ra TEMP rồi chạy lại từ đó.
if ($PSCommandPath -and ([IO.Path]::GetFullPath($PSCommandPath)).StartsWith($App + "\", [StringComparison]::OrdinalIgnoreCase)) {
    $tmp = Join-Path $env:TEMP "AutoPhotoDesk_go_cai_dat.ps1"
    Copy-Item -Path $PSCommandPath -Destination $tmp -Force
    $a = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", ('"' + $tmp + '"'), "-App", ('"' + $App + '"'))
    if ($Quiet) { $a += "-Quiet" }
    if ($Purge) { $a += "-Purge" }
    Start-Process -FilePath (Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe") -ArgumentList $a
    exit 0
}
Set-Location $env:TEMP

# ------------------------------------------------------------------ hỏi
$keep = -not $Purge
if (-not $Quiet) {
    $a = Msg ("Gỡ " + $AppName + " khỏi máy?`n`n" + $App) "OKCancel" "Question"
    if ($a -ne "OK") { exit 2 }
    if (-not $Purge) {
        $a = Msg ("Giữ lại cài đặt (config.json, FTP), preset màu và logo để lần cài sau dùng lại?`n`n" +
            "Có: giữ lại (khuyên dùng)`nKhông: xoá sạch") "YesNoCancel" "Question"
        if ($a -eq "Cancel") { exit 2 }
        $keep = ($a -eq "Yes")
    }
}

# ------------------------------------------------------------------ đóng app đang chạy
$procs = @()
foreach ($p in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
    if ($p.ProcessId -eq $PID) { continue }
    $exe = "" + $p.ExecutablePath
    $cmd = "" + $p.CommandLine
    if ($exe.StartsWith($App + "\", [StringComparison]::OrdinalIgnoreCase) -or
        ($p.Name -like "python*.exe" -and $cmd.IndexOf($App + "\", [StringComparison]::OrdinalIgnoreCase) -ge 0)) {
        $procs += $p
    }
}
if ($procs.Count -gt 0) {
    if (-not $Quiet) {
        $a = Msg ($AppName + " đang mở. Đóng app để gỡ?`n(Ảnh và thiết kế đã tự lưu.)") "OKCancel" "Warning"
        if ($a -ne "OK") { exit 2 }
    }
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
}
Start-Sleep -Seconds 2        # chờ app / file .bat gọi script này đóng hẳn

# ------------------------------------------------------------------ shortcut + đăng ký
foreach ($lnkName in @(($AppName + ".lnk"), "Auto Photo Desk.lnk")) {
foreach ($d in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    $lnk = Join-Path $d $lnkName
    if (Test-Path $lnk) {
        try {
            $t = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath
            if (-not $t -or $t.StartsWith($App + "\", [StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path $t)) {
                Remove-Item $lnk -Force
            }
        } catch { Remove-Item $lnk -Force -ErrorAction SilentlyContinue }
    }
}
}
foreach ($k in @($RegKey)) {
    if (Test-Path $k) {
        $loc = "" + (Get-ItemProperty -Path $k).InstallLocation
        if (-not $loc -or [IO.Path]::GetFullPath($loc).TrimEnd("\") -ieq $App) { Remove-Item $k -Recurse -Force }
    }
}

# ------------------------------------------------------------------ xoá file
$failed = @()
foreach ($item in @(Get-ChildItem -LiteralPath $App -Force -ErrorAction SilentlyContinue)) {
    if ($keep -and ($UserData -contains $item.Name)) { continue }
    for ($i = 0; $i -lt 3; $i++) {
        try { Remove-Item -LiteralPath $item.FullName -Recurse -Force; break }
        catch { Start-Sleep -Seconds 2 }
    }
    if (Test-Path -LiteralPath $item.FullName) { $failed += $item.Name }
}
if (-not $keep -or @(Get-ChildItem -LiteralPath $App -Force -ErrorAction SilentlyContinue).Count -eq 0) {
    Remove-Item -LiteralPath $App -Recurse -Force -ErrorAction SilentlyContinue
}

# ------------------------------------------------------------------ báo kết quả
$msg = "Đã gỡ " + $AppName + "."
if ($keep -and (Test-Path $App)) { $msg += "`n`nĐã giữ cài đặt / preset / logo ở:`n" + $App + "`n(cài lại sẽ dùng tiếp; muốn xoá hẳn thì xoá thư mục này)." }
$msg += "`n`nẢnh và dữ liệu .autoedit trong các thư mục ảnh không bị đụng tới."
if ($failed.Count -gt 0) { $msg += "`n`nChưa xoá được (đang bị khoá, hãy khởi động lại máy rồi xoá tay):`n" + ($failed -join ", ") }
if (-not $Quiet) {
    $icon = "Information"
    if ($failed.Count -gt 0) { $icon = "Warning" }
    [void](Msg $msg "OK" $icon)
} else {
    Write-Host $msg
}
if ($PSCommandPath -and $PSCommandPath -like ($env:TEMP + "*")) { Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue }
if ($failed.Count -gt 0) { exit 1 } else { exit 0 }
