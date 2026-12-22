@echo off
REM ================================================================
REM  CAI DAT Auto Photo Desk - nhap dup la xong (khong can quyen Admin)
REM  - Thu muc ma nguon: tu tim / tu cai Python, cai thu vien, tao shortcut
REM  - Thu muc dist da dong goi (co AutoPhotoDesk.exe): chep app, tao shortcut
REM  Cai vao %LOCALAPPDATA%\AutoPhotoDesk. Cai de ban moi van giu config.json, presets, logo.
REM  Go cai dat: Go_Cai_Dat.bat hoac Settings - Apps - Auto Photo Desk.
REM ================================================================
set "PS1=%~dp0tools\installer\cai_dat.ps1"
if not exist "%PS1%" (
  echo [LOI] Thieu file tools\installer\cai_dat.ps1
  echo Hay giai nen DAY DU file zip ra mot thu muc roi chay lai Cai_Dat.bat.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" %*
REM ma 2 = nguoi dung bam Huy: dong luon; ma 1 = loi: giu cua so de doc thong bao
if errorlevel 2 exit /b 2
if errorlevel 1 pause
