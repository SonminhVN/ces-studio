@echo off
REM Che do dong lenh, khong giao dien: sua 2 duong dan duoi day roi chay.
REM Anh moi chep vao INPUT se tu dong duoc loc, crop, chinh mau, gan logo va xuat ra OUTPUT.
cd /d "%~dp0"
set INPUT=D:\Anh_goc
set OUTPUT=D:\Anh_xuat
if not exist .venv ( python -m venv .venv )
.venv\Scripts\python -c "import cv2, PIL, numpy" 2>nul || .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m autoedit.app -i "%INPUT%" -o "%OUTPUT%" -r ref\ref_mau.jpg --auto-crop --cull --watch
pause
