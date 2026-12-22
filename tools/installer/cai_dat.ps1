# Cài CES Studio 1 click (Windows 10/11, không cần quyền Admin). Gọi qua Cai_Dat.bat.
#
# Tự chọn cách cài:
#   * Bản exe : nếu cạnh file .bat có "CES Studio.exe" (thư mục dist đã đóng gói) hoặc có dist\CES Studio\.
#               Chép nguyên thư mục, không cần Python.
#   * Mã nguồn: còn lại. Tự tìm Python 3.10–3.13 (không có thì tự cài Python 3.12 cho user hiện tại),
#               tạo môi trường .venv riêng trong thư mục app và cài thư viện (requirements.txt).
# Cài vào %LOCALAPPDATA%\CES Studio, tạo shortcut Desktop + Start Menu, đăng ký trong
# Settings → Apps (gỡ được từ đó hoặc bằng Go_Cai_Dat.bat).
# Cài đè bản mới GIỮ NGUYÊN config.json (FTP, cài đặt), presets\, logo\, ref\, splash_logo.png.
#
# Tham số: -Quiet (không hỏi, không mở app khi xong), -Mode auto|exe|source, -Dir <thư mục cài>.
param(
    [switch]$Quiet,
    [ValidateSet("auto", "exe", "source")][string]$Mode = "auto",
    [string]$Dir = ""
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$env:PYTHONIOENCODING = "utf-8"          # Python in tiếng Việt ra ống dẫn không bị lỗi mã hoá
$env:PYTHONUTF8 = "1"

$AppName = "CES Studio"
$AppVersion = "1.1.0"                    # giữ khớp APP_VERSION trong autoedit/__init__.py
$Publisher = "Ban điều hành Thể thao Nhân văn CES"
$RegKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CES Studio"
$OldName = "AutoPhotoDesk"               # tên nội bộ của bản 1.0.1 trở về trước
$OldKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\" + $OldName
$PyVersions = @("3.12", "3.13", "3.11", "3.10")      # thứ tự ưu tiên
$PyInstallerUrl = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
$UserData = @("config.json", "presets", "logo", "ref", "splash_logo.png")   # không ghi đè khi cài lại

$Src = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $Dir) { $Dir = Join-Path $env:LOCALAPPDATA $AppName }
$Log = Join-Path $env:TEMP "CES_Studio_cai_dat.log"
Set-Content -Path $Log -Value ("Cai dat " + (Get-Date)) -Encoding UTF8

Add-Type -AssemblyName System.Windows.Forms
$Owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }   # hộp thoại luôn nổi trên cùng

function Say([string]$msg, [string]$color = "Gray") {
    Write-Host $msg -ForegroundColor $color
    Add-Content -Path $Log -Value $msg -Encoding UTF8
}

function Step([string]$msg) { Say ""; Say ("» " + $msg) "Cyan" }

function Ask([string]$text, [string]$buttons = "YesNo", [string]$icon = "Question") {
    if ($Quiet) { return "Yes" }
    return [System.Windows.Forms.MessageBox]::Show($Owner, $text, $AppName, $buttons, $icon).ToString()
}

function Fail([string]$msg) {
    Say ""
    Say ("[LỖI] " + $msg) "Red"
    Say ("Chi tiết: " + $Log) "Yellow"
    if (-not $Quiet) {
        [void][System.Windows.Forms.MessageBox]::Show($Owner, $msg + "`n`nChi tiết ghi ở:`n" + $Log, $AppName + " - lỗi cài đặt",
            "OK", "Error")
    }
    exit 1
}

# Chạy chương trình ngoài, in kết quả ra màn hình + log; trả về mã thoát.
function Run-Native([string]$exe, [string[]]$argList) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $exe @argList 2>&1 | ForEach-Object {
            $line = "$_"
            Write-Host ("    " + $line) -ForegroundColor DarkGray
            Add-Content -Path $Log -Value $line -Encoding UTF8
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $old
    }
}

# Chạy và lấy kết quả (chuỗi), $null nếu lỗi.
function Get-Output([string]$exe, [string[]]$argList) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $exe @argList 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        return ("" + ($out | Select-Object -Last 1)).Trim()
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $old
    }
}

# ------------------------------------------------------------------ tìm / cài Python (chế độ mã nguồn)
function Test-Python([string]$exe, [string[]]$pre) {
    $code = "import sys; print('%d.%d|%s' % (sys.version_info[0], sys.version_info[1], sys.executable))"
    $r = Get-Output $exe ($pre + @("-c", $code))
    if (-not $r -or $r -notmatch "^(\d+\.\d+)\|(.+)$") { return $null }
    if ($PyVersions -notcontains $Matches[1]) { return $null }
    $path = $Matches[2]
    if ($path -like "*\WindowsApps\*") { return $null }    # bản Store: venv hay lỗi đường dẫn, bỏ qua
    return @{ Version = $Matches[1]; Path = $path }
}

function Find-Python {
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        foreach ($v in $PyVersions) {
            $r = Test-Python "py.exe" @("-$v")
            if ($r) { return $r }
        }
    }
    foreach ($c in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) {
        if ($c.Source -like "*\WindowsApps\*") { continue }   # lối tắt Microsoft Store: chạy có thể mở Store
        $r = Test-Python $c.Source @()
        if ($r) { return $r }
    }
    foreach ($v in $PyVersions) {
        $n = "Python" + $v.Replace(".", "")
        foreach ($base in @((Join-Path $env:LOCALAPPDATA "Programs\Python"), $env:ProgramFiles)) {
            $p = Join-Path (Join-Path $base $n) "python.exe"
            if (Test-Path $p) {
                $r = Test-Python $p @()
                if ($r) { return $r }
            }
        }
    }
    return $null
}

function Install-Python {
    if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
        Say "Cài Python 3.12 bằng winget (chỉ cho tài khoản này)..."
        [void](Run-Native "winget.exe" @("install", "-e", "--id", "Python.Python.3.12", "--scope", "user", "--silent",
            "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"))
    }
    if (-not (Find-Python)) {
        Say "Tải bộ cài Python 3.12 từ python.org..."
        $exe = Join-Path $env:TEMP "python-3.12-amd64.exe"
        try {
            Invoke-WebRequest -Uri $PyInstallerUrl -OutFile $exe -UseBasicParsing
        } catch {
            Fail ("Không tải được Python (kiểm tra mạng). Có thể tự cài Python 3.12 từ python.org rồi chạy lại.`n" + $_)
        }
        Say "Đang cài Python 3.12 (1-3 phút)..."
        $p = Start-Process -FilePath $exe -Wait -PassThru -ArgumentList @("/quiet", "InstallAllUsers=0",
            "PrependPath=0", "Include_test=0", "Include_doc=0", "Include_tcltk=0", "Shortcuts=0")
        Remove-Item $exe -Force -ErrorAction SilentlyContinue
        if ($p.ExitCode -ne 0) { Say ("Bộ cài Python trả mã " + $p.ExitCode) "Yellow" }
    }
    $py = Find-Python
    if (-not $py) { Fail "Cài Python không thành công. Hãy tự cài Python 3.12 từ python.org rồi chạy lại Cai_Dat.bat." }
    return $py
}

# ------------------------------------------------------------------ app đang chạy
function Get-AppProcesses([string]$root) {
    $root = $root.TrimEnd("\") + "\"
    $list = @()
    foreach ($p in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        $exe = "" + $p.ExecutablePath
        $cmd = "" + $p.CommandLine
        if ($p.ProcessId -eq $PID) { continue }
        if ($exe -like ($root + "*") -or ($p.Name -like "python*.exe" -and $cmd -like ("*" + $root + "*"))) {
            $list += $p
        }
    }
    return $list
}

function Stop-App([string]$root) {
    $procs = @(Get-AppProcesses $root)
    if ($procs.Count -eq 0) { return }
    $a = Ask ($AppName + " đang mở. Đóng app để tiếp tục?`n(Ảnh và thiết kế đã tự lưu.)") "OKCancel" "Warning"
    if ($a -ne "OK" -and $a -ne "Yes") { Say "Đã huỷ." "Yellow"; exit 2 }
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
}

# ------------------------------------------------------------------ chép file
function Copy-Tree([string]$from, [string]$to, [string[]]$extra) {
    $args2 = @($from, $to, "/E", "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS", "/NP") + $extra
    $rc = Run-Native "robocopy.exe" $args2
    if ($rc -ge 8) { Fail ("Chép file thất bại (robocopy mã " + $rc + "): " + $from) }
}

function Same-Path([string]$a, [string]$b) {
    return ([IO.Path]::GetFullPath($a).TrimEnd("\") -ieq [IO.Path]::GetFullPath($b).TrimEnd("\"))
}

function New-Shortcut([string]$lnk, [string]$target, [string]$arguments, [string]$workdir, [string]$icon) {
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = $target
    $s.Arguments = $arguments
    $s.WorkingDirectory = $workdir
    if ($icon) { $s.IconLocation = $icon }
    $s.Description = $AppName
    $s.Save()
}

# ================================================================== bắt đầu
Write-Host ""
Write-Host "  ==============================================" -ForegroundColor White
Write-Host ("   Cài đặt " + $AppName + " " + $AppVersion) -ForegroundColor White
Write-Host "  ==============================================" -ForegroundColor White

# 1. nguồn cài
$ExeSrc = $null
if (Test-Path (Join-Path $Src "CES Studio.exe")) { $ExeSrc = $Src }
elseif (Test-Path (Join-Path $Src "dist\CES Studio\CES Studio.exe")) { $ExeSrc = Join-Path $Src "dist\CES Studio" }
$HasSource = (Test-Path (Join-Path $Src "autoedit\__init__.py")) -and (Test-Path (Join-Path $Src "run_gui.py"))
if ($Mode -eq "auto") { if ($ExeSrc) { $Mode = "exe" } else { $Mode = "source" } }
if ($Mode -eq "exe" -and -not $ExeSrc) { Fail "Không thấy CES Studio.exe. Hãy chạy Dong_Goi_EXE.bat trước, hoặc cài dạng mã nguồn." }
if ($Mode -eq "source" -and -not $HasSource) { Fail ("Thiếu mã nguồn (autoedit\, run_gui.py) trong " + $Src + ". Hãy giải nén đầy đủ file zip.") }
if ($Mode -eq "exe") { $From = $ExeSrc } else { $From = $Src }
Say ("Cách cài   : " + $(if ($Mode -eq "exe") { "bản exe (không cần Python)" } else { "mã nguồn + Python" }))
Say ("Lấy từ     : " + $From)
Say ("Cài vào    : " + $Dir)
# bản 1.0.1 trở về trước nằm ở thư mục tên cũ: chuyển cả thư mục sang tên mới
$OldDir = Join-Path $env:LOCALAPPDATA $OldName
if (Test-Path $OldKey) { $loc = "" + (Get-ItemProperty -Path $OldKey).InstallLocation; if ($loc) { $OldDir = $loc.TrimEnd("\") } }
$MoveOld = (Test-Path (Join-Path $OldDir "config.json")) -and -not (Test-Path (Join-Path $OldDir ".git")) -and
    -not (Test-Path (Join-Path $Dir "config.json")) -and -not (Same-Path $From $OldDir) -and -not (Same-Path $OldDir $Dir)
$Upgrade = $MoveOld -or (Test-Path (Join-Path $Dir "install_info.json"))
if ($Upgrade) { Say "Đã có bản cài trước: cài đè, giữ nguyên cài đặt / preset / logo." "Yellow" }

if (-not $Quiet -and -not $Upgrade) {
    $a = Ask ("Cài " + $AppName + " vào:`n" + $Dir + "`n`nSẽ tạo shortcut ngoài Desktop và Start Menu.") "OKCancel"
    if ($a -ne "OK") { Say "Đã huỷ." "Yellow"; exit 2 }
}

# 2. đóng app đang chạy
Step "Kiểm tra app đang mở"
Stop-App $Dir
if ($MoveOld) {
    Stop-App $OldDir
    Say ("Chuyển cài đặt, preset, logo từ: " + $OldDir)
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $Dir -Parent) | Out-Null
        if ((Test-Path $Dir) -and @(Get-ChildItem -LiteralPath $Dir -Force).Count -eq 0) { Remove-Item -LiteralPath $Dir -Force }
        if (Test-Path $Dir) { throw "thư mục mới đã có file" }
        Move-Item -LiteralPath $OldDir -Destination $Dir
    } catch {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
        foreach ($u in $UserData) {
            $p = Join-Path $OldDir $u
            if (Test-Path $p) { Copy-Item -LiteralPath $p -Destination $Dir -Recurse -Force }
        }
        Say ("Không đổi tên được thư mục cũ nên đã chép dữ liệu sang. Thư mục cũ còn ở " + $OldDir) "Yellow"
    }
    if (Test-Path $OldKey) { Remove-Item $OldKey -Recurse -Force }
}

# 3. Python (chế độ mã nguồn)
$Py = $null
if ($Mode -eq "source") {
    Step "Tìm Python 3.10 - 3.13"
    $Py = Find-Python
    if ($Py) { Say ("Dùng Python " + $Py.Version + ": " + $Py.Path) "Green" } else { $Py = Install-Python }
}

# 4. chép file
Step "Chép file chương trình"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
if (Same-Path $From $Dir) {
    Say "Đang chạy ngay trong thư mục cài: bỏ qua bước chép."
} else {
    # xoá phần chương trình cũ để không sót file thừa của bản trước (giữ dữ liệu người dùng và .venv)
    foreach ($old in @("autoedit", "_internal", "tools", "CES Studio.exe", "AutoPhotoDesk.exe", "uninstall.exe")) {
        $p = Join-Path $Dir $old
        if (Test-Path $p) { Remove-Item $p -Recurse -Force }
    }
    if ($Mode -eq "exe" -and (Test-Path (Join-Path $Dir ".venv"))) { Remove-Item (Join-Path $Dir ".venv") -Recurse -Force }
    $xd = @(".venv", ".venv-build", "build", "dist", ".git", "__pycache__", ".autoedit")
    $keepDirs = @(); $keepFiles = @()
    foreach ($u in $UserData) {
        $p = Join-Path $From $u
        if (Test-Path $p -PathType Container) { $keepDirs += $p } elseif (Test-Path $p) { $keepFiles += $u }
    }
    Copy-Tree $From $Dir (@("/XD") + $xd + $keepDirs + @("/XF") + $keepFiles + @("*.pyc", "*.log"))
    # dữ liệu người dùng: chỉ thêm file chưa có, không ghi đè
    foreach ($u in $UserData) {
        $p = Join-Path $From $u
        if (Test-Path $p -PathType Container) {
            Copy-Tree $p (Join-Path $Dir $u) @("/XC", "/XN", "/XO")
        } elseif ((Test-Path $p) -and -not (Test-Path (Join-Path $Dir $u))) {
            Copy-Item $p (Join-Path $Dir $u)
        }
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $Dir "presets") | Out-Null
}
Get-ChildItem -Path $Dir -Recurse -Include *.ps1, *.bat, *.exe, *.dll, *.pyd -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue
Say "Xong." "Green"

# 5. môi trường Python + thư viện
if ($Mode -eq "source") {
    Step "Cài thư viện (lần đầu 3-10 phút, cần mạng)"
    $venvPy = Join-Path $Dir ".venv\Scripts\python.exe"
    if (Test-Path $venvPy) {
        if (-not (Get-Output $venvPy @("-c", "print(1)"))) {
            Say "Môi trường cũ bị hỏng (có thể Python đã bị gỡ): tạo lại." "Yellow"
            Remove-Item (Join-Path $Dir ".venv") -Recurse -Force
        }
    }
    if (-not (Test-Path $venvPy)) {
        $rc = Run-Native $Py.Path @("-m", "venv", (Join-Path $Dir ".venv"))
        if ($rc -ne 0 -or -not (Test-Path $venvPy)) { Fail "Không tạo được môi trường Python (.venv)." }
    }
    $rc = Run-Native $venvPy @("-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
        "-r", (Join-Path $Dir "requirements.txt"))
    if ($rc -ne 0) { Fail "Cài thư viện thất bại (xem thông báo phía trên; thường do mất mạng)." }
    Step "Kiểm tra nhanh"
    $rc = Run-Native $venvPy @((Join-Path $Dir "tools\kiem_tra_nhanh.py"), "--no-gui")
    if ($rc -ne 0) { Say "Kiểm tra nhanh báo lỗi (xem phía trên). App vẫn được cài, nhưng có thể thiếu chức năng." "Yellow" }
    $Target = Join-Path $Dir ".venv\Scripts\pythonw.exe"
    $TargetArgs = '"' + (Join-Path $Dir "run_gui.py") + '"'
    $Icon = Join-Path $Dir "autoedit\assets\app.ico"
} else {
    $Target = Join-Path $Dir "CES Studio.exe"
    $TargetArgs = ""
    $Icon = $Target + ",0"
}

# 6. shortcut
Step "Tạo shortcut"
$Desktop = [Environment]::GetFolderPath("Desktop")
$Programs = [Environment]::GetFolderPath("Programs")
foreach ($oldLnk in @((Join-Path $Desktop "Auto Photo Desk.lnk"), (Join-Path $Programs "Auto Photo Desk.lnk"))) {
    if (Test-Path $oldLnk) { Remove-Item $oldLnk -Force -ErrorAction SilentlyContinue }   # shortcut tên cũ
}
New-Shortcut (Join-Path $Desktop ($AppName + ".lnk")) $Target $TargetArgs $Dir $Icon
New-Shortcut (Join-Path $Programs ($AppName + ".lnk")) $Target $TargetArgs $Dir $Icon
Say ("Desktop + Start Menu: " + $AppName) "Green"

# 7. đăng ký gỡ cài đặt (Settings → Apps)
Step "Đăng ký trong Settings → Apps"
$Uninst = Join-Path $Dir "tools\installer\go_cai_dat.ps1"
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$size = 0
try { $size = [int]((Get-ChildItem $Dir -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1KB) } catch { }
New-Item -Path $RegKey -Force | Out-Null
$vals = @{
    DisplayName          = $AppName
    DisplayVersion       = $AppVersion
    Publisher            = $Publisher
    InstallLocation      = $Dir
    DisplayIcon          = $(if ($Mode -eq "exe") { $Target } else { $Icon })
    UninstallString      = ('"' + $ps + '" -NoProfile -ExecutionPolicy Bypass -File "' + $Uninst + '"')
    QuietUninstallString = ('"' + $ps + '" -NoProfile -ExecutionPolicy Bypass -File "' + $Uninst + '" -Quiet')
    InstallDate          = (Get-Date -Format "yyyyMMdd")
}
foreach ($k in $vals.Keys) { New-ItemProperty -Path $RegKey -Name $k -Value $vals[$k] -PropertyType String -Force | Out-Null }
foreach ($k in @("NoModify", "NoRepair")) { New-ItemProperty -Path $RegKey -Name $k -Value 1 -PropertyType DWord -Force | Out-Null }
New-ItemProperty -Path $RegKey -Name "EstimatedSize" -Value $size -PropertyType DWord -Force | Out-Null

$info = @{ app = $AppName; version = $AppVersion; mode = $Mode; installed = (Get-Date -Format "s"); source = $From }
$info | ConvertTo-Json | Set-Content -Path (Join-Path $Dir "install_info.json") -Encoding UTF8
Say "Xong." "Green"

Write-Host ""
Say ("===== ĐÃ CÀI XONG " + $AppName + " =====") "Green"
Say ("Mở bằng shortcut '" + $AppName + "' ngoài Desktop hoặc Start Menu.")
Say ("Gỡ: Settings → Apps → " + $AppName + ", hoặc chạy Go_Cai_Dat.bat trong " + $Dir)
if (-not $Quiet) {
    $a = Ask ("Đã cài xong " + $AppName + ".`n`nMở app ngay?") "YesNo" "Information"
    if ($a -eq "Yes") {
        try {
            if ($TargetArgs) { Start-Process -FilePath $Target -ArgumentList $TargetArgs -WorkingDirectory $Dir }
            else { Start-Process -FilePath $Target -WorkingDirectory $Dir }
        } catch {
            Say ("Không mở được app: " + $_) "Yellow"
        }
    }
}
exit 0
