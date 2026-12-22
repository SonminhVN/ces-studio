# -*- mode: python ; coding: utf-8 -*-
# Cấu hình PyInstaller: đóng gói Auto Photo Desk thành thư mục chạy (onedir) có file AutoPhotoDesk.exe.
# Dùng qua Dong_Goi_EXE.bat (Windows) hoặc: pyinstaller --noconfirm AutoPhotoDesk.spec
import os
import re
import sys

VER = re.search(r'APP_VERSION = "([^"]+)"', open(os.path.join("autoedit", "__init__.py"), encoding="utf-8").read()).group(1)
VERINFO = None
if sys.platform == "win32":               # chuột phải vào file exe -> Properties -> Details
    from PyInstaller.utils.win32 import versioninfo as vi
    nums = (tuple(int(n) for n in VER.split(".")) + (0, 0, 0))[:4]
    VERINFO = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[vi.StringFileInfo([vi.StringTable("042A04B0", [vi.StringStruct(k, v) for k, v in (
                  ("CompanyName", "Ban điều hành Thể thao Nhân văn CES"), ("FileDescription", "CES Studio"), ("FileVersion", VER),
                  ("ProductName", "CES Studio"), ("ProductVersion", VER), ("OriginalFilename", "AutoPhotoDesk.exe"))])]),
              vi.VarFileInfo([vi.VarStruct("Translation", [0x042A, 1200])])])

ICON = "autoedit/assets/app.ico" if sys.platform == "win32" else None

a = Analysis(
    ["run_gui.py"],
    pathex=[],
    binaries=[],
    datas=[("autoedit/models", "autoedit/models"), ("autoedit/assets", "autoedit/assets")],
    hiddenimports=["anthropic", "onnxruntime"],          # Trợ lý AI, Smart Denoise (import trong hàm)
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "sympy", "onnx", "matplotlib", "scipy", "pandas", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtPdf", "PySide6.QtBluetooth", "PySide6.QtSql"],
    noarchive=False,
)
# Bỏ thư viện Qt / hệ thống app không dùng (giảm dung lượng): Qt Quick / QML / PDF / bàn phím ảo, gói phần
# mềm OpenGL dự phòng (opengl32sw, ~20 MB), giao diện GTK trên Linux, và file dịch của Qt (app dùng tiếng Việt riêng).
DROP = ("qt6pdf", "qt6quick", "qt6qml", "qt6virtualkeyboard", "qt6webengine", "qt63d", "qpdf", "opengl32sw",
        "libqgtk3", "libgtk-3", "libgdk-3")
a.binaries = [b for b in a.binaries if not any(k in b[0].lower() for k in DROP)]
a.datas = [d for d in a.datas if "pyside6/qt/translations" not in d[0].replace("\\", "/").lower()]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AutoPhotoDesk",
    icon=ICON,
    console=False,            # app cửa sổ, không hiện cửa sổ đen
    upx=False,
    version=VERINFO,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AutoPhotoDesk")
