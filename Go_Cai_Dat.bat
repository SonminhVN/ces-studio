@echo off
REM ================================================================
REM  GO CAI DAT CES Studio - nhap dup la xong
REM  Hoi co giu lai cai dat (config.json, FTP, preset, logo) hay xoa sach.
REM  Khong dung toi anh va du lieu .autoedit trong cac thu muc anh.
REM ================================================================
set "PS1=%~dp0tools\installer\go_cai_dat.ps1"
if not exist "%PS1%" set "PS1=%LOCALAPPDATA%\CES Studio\tools\installer\go_cai_dat.ps1"
if not exist "%PS1%" (
  echo Khong tim thay ban cai dat CES Studio tren may nay.
  pause
  exit /b 1
)
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%PS1%" %*
exit
