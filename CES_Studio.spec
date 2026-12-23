# -*- mode: python ; coding: utf-8 -*-
# Cấu hình PyInstaller: đóng gói CES Studio thành thư mục chạy (onedir) có file "CES Studio.exe".
# Dùng qua Dong_Goi_EXE.bat (Windows) hoặc: pyinstaller --noconfirm CES_Studio.spec
# Tab Edit đang tạm gỡ (autoedit/ui/tabs.py): mã của nó không vào bản đóng gói, trừ khi đặt CES_EDIT_TAB=1.
# Đặt biến môi trường CES_LITE=1 để ra bản Lite chạy từ USB (autoedit/portable.py): dist/CES Studio Lite
import os
import re
import sys

from PyInstaller.utils.hooks import collect_dynamic_libs

VER = re.search(r'APP_VERSION = "([^"]+)"', open(os.path.join("autoedit", "__init__.py"), encoding="utf-8").read()).group(1)
LITE = os.environ.get("CES_LITE") == "1"
NAME = "CES Studio Lite" if LITE else "CES Studio"
VERINFO = None
if sys.platform == "win32":               # chuột phải vào file exe -> Properties -> Details
    from PyInstaller.utils.win32 import versioninfo as vi
    nums = (tuple(int(n) for n in VER.split(".")) + (0, 0, 0))[:4]
    VERINFO = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[vi.StringFileInfo([vi.StringTable("042A04B0", [vi.StringStruct(k, v) for k, v in (
                  ("CompanyName", "Ban điều hành Thể thao Nhân văn CES"), ("FileDescription", NAME), ("FileVersion", VER),
                  ("ProductName", NAME), ("ProductVersion", VER), ("OriginalFilename", NAME + ".exe"))])]),
              vi.VarFileInfo([vi.VarStruct("Translation", [0x042A, 1200])])])

LIB = {"win32": "ces_core.dll", "darwin": "libces_core.dylib"}.get(sys.platform, "libces_core.so")
NATIVE = [(f"autoedit/native/{LIB}", "autoedit/native")]        # phần Rust, tạo bằng tools/build_native.py
if not os.path.exists(NATIVE[0][0]):
    print("CHÚ Ý: chưa biên dịch phần Rust, bản đóng gói sẽ chỉnh ảnh chậm hơn (python tools/build_native.py)")
    NATIVE = []
ICON = "autoedit/assets/app.ico" if sys.platform == "win32" else None

MODELS = [("autoedit/models", "autoedit/models")]
if LITE:                                  # bỏ mô hình tách người (84 MB), mask Chủ thể dùng cách cũ; lite.txt báo cho app biết nó là bản Lite
    MODELS = [(f"autoedit/models/{n}", "autoedit/models") for n in os.listdir("autoedit/models")
              if os.path.isfile(f"autoedit/models/{n}") and not n.startswith("u2net")]
    os.makedirs("build", exist_ok=True)
    with open("build/lite.txt", "w", encoding="utf-8") as f:
        f.write("CES Studio Lite " + VER)
    MODELS.append(("build/lite.txt", "autoedit/assets"))

a = Analysis(
    ["run_gui.py"],
    pathex=[],
    binaries=NATIVE + collect_dynamic_libs("rawpy"),            # LibRaw: đọc ảnh RAW
    datas=MODELS + [("autoedit/assets", "autoedit/assets")],
    hiddenimports=["onnxruntime", "rawpy", "rawpy._rawpy", "pyftpdlib.servers", "asyncore", "asynchat", "PySide6.QtNetwork"],     # các gói được import trong hàm
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "sympy", "onnx", "matplotlib", "scipy", "pandas", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtPdf", "PySide6.QtBluetooth", "PySide6.QtSql", "anthropic"]
             + ([] if os.environ.get("CES_EDIT_TAB") == "1" else ["autoedit.ui.edit", "autoedit.ui.learn.l_edit"]),
    noarchive=False,
)
# Bỏ thư viện Qt / hệ thống app không dùng (giảm dung lượng): Qt Quick / QML / PDF / bàn phím ảo, gói phần
# mềm OpenGL dự phòng (opengl32sw, ~20 MB), bộ đọc video của OpenCV (~28 MB), giao diện GTK trên Linux, và file dịch của Qt (app dùng tiếng Việt riêng).
DROP = ("qt6pdf", "qt6quick", "qt6qml", "qt6virtualkeyboard", "qt6webengine", "qt63d", "qpdf", "opengl32sw", "opencv_videoio_ffmpeg",
        "libqgtk3", "libgtk-3", "libgdk-3")
a.binaries = [b for b in a.binaries if not any(k in b[0].lower() for k in DROP)]
a.datas = [d for d in a.datas if "pyside6/qt/translations" not in d[0].replace("\\", "/").lower()]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    icon=ICON,
    console=False,            # app cửa sổ, không hiện cửa sổ đen
    upx=False,
    version=VERINFO,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
