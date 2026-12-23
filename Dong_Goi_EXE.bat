@echo off
chcp 65001 >nul
REM ================================================================
REM  Dong goi CES Studio thanh FILE CAI DAT .exe giong cac app thuong mai
REM  Can: Windows 10/11 64-bit + Python 3.10 - 3.13 (python.org, tick "Add to PATH")
REM  Ket qua:
REM    dist\CES_Studio_Setup_<phien ban>.exe   <- gui 1 file nay cho moi nguoi
REM    dist\CES Studio\                           <- ban chay thang, khong can cai
REM    dist\CES_Studio_Lite_<phien ban>_Portable.zip   <- ban Lite chay tu USB, khong cai
REM  File cai dat duoc tao bang NSIS 3 (mien phi). Chua co thi script tu cai qua winget.
REM ================================================================
cd /d "%~dp0"
where python >nul 2>nul || (
  echo [LOI] Chua cai Python. Tai Python 3.12 tai python.org, khi cai nho tick "Add python.exe to PATH".
  pause & exit /b 1
)
if not exist .venv-build (
  echo Dang tao moi truong dong goi...
  python -m venv .venv-build || goto :err
)
echo [1/4] Dang cai thu vien (lan dau mat vai phut)...
.venv-build\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller || goto :err
.venv-build\Scripts\python tools\build_native.py || goto :err
echo [2/4] Dang dong goi app (2-5 phut)...
.venv-build\Scripts\pyinstaller --noconfirm --clean CES_Studio.spec || goto :err
set "OUT=dist\CES Studio"
if not exist "%OUT%\config.json" copy /Y config.json "%OUT%\" >nul
xcopy /E /I /Y /Q logo "%OUT%\logo" >nul
if exist presets xcopy /E /I /Y /Q presets "%OUT%\presets" >nul
copy /Y HUONG_DAN.md "%OUT%\" >nul

echo [3/4] Tim NSIS de tao file cai dat...
for /f "delims=" %%v in ('.venv-build\Scripts\python tools\installer\version.py') do set VER=%%v
call :find_nsis
if not defined MAKENSIS (
  echo Chua co NSIS: dang cai bang winget (Windows co the hoi quyen, bam Yes^)...
  winget install -e --id NSIS.NSIS --silent --accept-package-agreements --accept-source-agreements
  call :find_nsis
)
if not defined MAKENSIS goto :nonsis
echo [4/4] Dang tao file cai dat (1-3 phut)...
"%MAKENSIS%" /V2 "/DDIST=%CD%\%OUT%" /DVERSION=%VER% "/DOUTDIR=%CD%\dist" tools\installer\CES_Studio.nsi || goto :err

REM bo cai 1 click dang script cho ban chay thang (chep sau khi tao Setup de khong lot vao file cai)
copy /Y Cai_Dat.bat "%OUT%\" >nul
copy /Y Go_Cai_Dat.bat "%OUT%\" >nul
xcopy /E /I /Y /Q tools\installer "%OUT%\tools\installer" >nul
echo.
echo ===== XONG =====
echo FILE CAI DAT: dist\CES_Studio_Setup_%VER%.exe
echo   Gui 1 file nay cho moi nguoi: nhap dup - Tiep - Cai dat - Xong.
echo   Go cai dat: Settings - Apps - CES Studio - Uninstall.
echo Ban chay thang (khong cai): %OUT%\CES Studio.exe
echo.
echo Dang dong goi them ban Lite chay tu USB (2-5 phut)...
.venv-build\Scripts\python tools\dong_goi_lite.py || goto :err
pause
exit /b 0

:nonsis
copy /Y Cai_Dat.bat "%OUT%\" >nul
copy /Y Go_Cai_Dat.bat "%OUT%\" >nul
xcopy /E /I /Y /Q tools\installer "%OUT%\tools\installer" >nul
echo.
echo [CANH BAO] Khong tim thay / khong cai duoc NSIS nen chua tao file Setup .exe.
echo Cai NSIS 3 (nsis.sourceforge.io) roi chay lai, hoac dung tam:
echo   mang ca thu muc %OUT% sang may khac, nhap dup Cai_Dat.bat.
pause
exit /b 0

:find_nsis
set MAKENSIS=
for /f "delims=" %%p in ('where makensis 2^>nul') do if not defined MAKENSIS set "MAKENSIS=%%p"
if not defined MAKENSIS if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%ProgramFiles%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%LOCALAPPDATA%\Programs\NSIS\makensis.exe" set "MAKENSIS=%LOCALAPPDATA%\Programs\NSIS\makensis.exe"
exit /b 0

:err
echo.
echo [LOI] Dong goi that bai - xem thong bao phia tren.
pause
exit /b 1
