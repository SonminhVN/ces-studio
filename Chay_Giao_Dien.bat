@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Dang tao moi truong Python lan dau...
  python -m venv .venv
)
.venv\Scripts\python -c "import PySide6, cv2, PIL, numpy" 2>nul || (
  echo Dang cai dat thu vien, vui long doi vai phut...
  .venv\Scripts\python -m pip install --disable-pip-version-check -r requirements.txt
)
start "" .venv\Scripts\pythonw run_gui.py
