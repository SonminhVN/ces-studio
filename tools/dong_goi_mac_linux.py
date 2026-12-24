"""Đóng gói bản macOS (.dmg) hoặc Linux (.deb và .tar.xz), chạy ngay trên hệ đó. Cần: pip install -r requirements.txt pyinstaller

    python tools/dong_goi_mac_linux.py              build bằng PyInstaller rồi đóng gói, ra ở dist/
    python tools/dong_goi_mac_linux.py --chi-goi    đã build sẵn trong dist/, chỉ đóng gói

Lite chỉ có cho Windows (tools/dong_goi_lite.py)."""
import os
import platform
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit import APP_NAME, APP_SUB, APP_VERSION  # noqa: E402

DIST = os.path.join(ROOT, "dist")
READ_MAC = """CÀI: kéo biểu tượng CES Studio thả vào thư mục Applications ở bên cạnh.

LẦN MỞ ĐẦU: app chưa có chữ ký của Apple nên máy sẽ chặn. Mở app một lần, bấm Done (Xong), rồi:

  macOS 15 trở lên:  System Settings > Privacy & Security, kéo xuống cuối, bấm "Open Anyway" cạnh tên CES Studio.
  macOS 13, 14:      vào Applications, giữ phím Control và nhấp vào CES Studio, chọn Open, rồi Open lần nữa.

Chỉ phải làm một lần. Các lần sau mở như app khác.

Cài đặt, preset, logo của bạn nằm ở:  ~/Library/Application Support/CES Studio
Cài bản mới thì kéo đè lên bản cũ, dữ liệu này giữ nguyên.
"""
READ_LINUX = """CHẠY NGAY:  nhấp đúp file "CES Studio" trong thư mục này (hoặc chạy ./"CES Studio" trong terminal).

ĐƯA VÀO MENU ỨNG DỤNG:  đặt thư mục này ở chỗ cố định rồi chạy  ./them_vao_menu.sh

Ubuntu, Debian, Mint: nên dùng file .deb cho gọn.

Cài đặt, preset, logo của bạn nằm ở:  ~/.local/share/CES Studio
"""
DESKTOP = """[Desktop Entry]
Type=Application
Name={name}
Comment=Chọn ảnh, chỉnh màu và xuất ảnh hàng loạt
Exec={exe}
Icon={icon}
Terminal=false
Categories=Graphics;Photography;
StartupWMClass=CES Studio
"""
ADD_MENU = """#!/bin/sh
# Thêm CES Studio vào menu ứng dụng của người dùng đang đăng nhập.
here=$(cd "$(dirname "$0")" && pwd)
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/ces-studio.desktop" <<END
%s
END
echo "Đã thêm CES Studio vào menu."
"""
# Thư viện hệ thống Qt cần mà không gói kèm
NEEDS = ("libc6 (>= 2.35), libegl1, libgl1, libopengl0, libfontconfig1, libfreetype6, libdbus-1-3, libx11-6, libx11-xcb1, libxcb1, libxkbcommon0, "
         "libxkbcommon-x11-0, libglib2.0-0 | libglib2.0-0t64, xdg-utils")


def run(*cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def fresh(path):
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, mode)


def mac():
    app = os.path.join(DIST, APP_NAME + ".app")
    run("codesign", "--verify", "--deep", "--strict", app)              # chữ ký tự ký của PyInstaller: thiếu nó máy Apple Silicon không cho chạy
    box = fresh(os.path.join(ROOT, "build", "dmg"))
    run("ditto", app, os.path.join(box, APP_NAME + ".app"))
    os.symlink("/Applications", os.path.join(box, "Applications"))
    write(os.path.join(box, "Đọc trước khi mở.txt"), READ_MAC)
    out = os.path.join(DIST, f"CES_Studio_{APP_VERSION}_macOS_{'AppleSilicon' if platform.machine() == 'arm64' else 'Intel'}.dmg")
    run("hdiutil", "create", "-volname", APP_NAME, "-srcfolder", box, "-format", "UDZO", "-fs", "HFS+", "-ov", out)
    return [out]


def missing(folder):
    """Thư viện mà bản đóng gói cần nhưng không có cả trong gói lẫn trên máy này."""
    env, bad = {**os.environ, "LD_LIBRARY_PATH": os.path.join(folder, "_internal")}, set()
    for d, _s, files in os.walk(os.path.join(folder, "_internal", "PySide6", "Qt", "plugins")):
        for f in files:
            out = subprocess.run(["ldd", os.path.join(d, f)], capture_output=True, text=True, env=env).stdout
            bad |= {f"{line.split()[0]} (cho {f})" for line in out.splitlines() if "not found" in line}
    return sorted(bad)


def linux():
    src, icon = os.path.join(DIST, APP_NAME), os.path.join(ROOT, "autoedit", "assets", "app_icon.png")
    bad = [b for b in missing(src) if "libqxcb" in b or "xcbglintegrations" in b]
    if bad:
        sys.exit("Máy này thiếu thư viện nên bản đóng gói sẽ không mở được, cài rồi làm lại: " + ", ".join(bad))
    # .deb: Ubuntu, Debian, Mint
    root = fresh(os.path.join(ROOT, "build", "deb"))
    os.chmod(root, 0o755)
    shutil.copytree(src, os.path.join(root, "opt", "ces-studio"), symlinks=True)
    os.makedirs(os.path.join(root, "usr", "bin"))
    os.symlink(f"/opt/ces-studio/{APP_NAME}", os.path.join(root, "usr", "bin", "ces-studio"))
    write(os.path.join(root, "usr/share/applications/ces-studio.desktop"), DESKTOP.format(name=APP_NAME, exe="ces-studio", icon="ces-studio"))
    pic = os.path.join(root, "usr/share/icons/hicolor/256x256/apps")
    os.makedirs(pic)
    shutil.copy2(icon, os.path.join(pic, "ces-studio.png"))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _s, fs in os.walk(root) for f in fs if not os.path.islink(os.path.join(d, f)))
    write(os.path.join(root, "DEBIAN", "control"), f"""Package: ces-studio
Version: {APP_VERSION}
Architecture: amd64
Maintainer: {APP_SUB} <noreply@github.com>
Installed-Size: {size >> 10}
Depends: {NEEDS}
Section: graphics
Priority: optional
Homepage: https://github.com/SonminhVN/ces-studio
Description: Chon anh, chinh mau va xuat anh hang loat
 CES Studio: loc anh, chinh mau JPG va RAW, khu nhieu, xuat anh va gui FTP.
""")
    deb = os.path.join(DIST, f"CES_Studio_{APP_VERSION}_Linux_amd64.deb")
    run("dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, deb)
    # .tar.xz: mọi bản Linux khác, giải nén là chạy
    write(os.path.join(src, "DOC_TRUOC.txt"), READ_LINUX)
    write(os.path.join(src, "them_vao_menu.sh"), ADD_MENU % DESKTOP.format(name=APP_NAME, exe=f'"$here/{APP_NAME}"', icon="$here/ces-studio.png").strip(), 0o755)
    shutil.copy2(icon, os.path.join(src, "ces-studio.png"))
    tar = os.path.join(DIST, f"CES_Studio_{APP_VERSION}_Linux_x86_64.tar.xz")
    with tarfile.open(tar, "w:xz", preset=4) as t:
        t.add(src, APP_NAME)
    return [deb, tar]


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.exit("Trên Windows dùng Dong_Goi_EXE.bat")
    os.chdir(ROOT)
    if "--chi-goi" not in sys.argv:
        run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "CES_Studio.spec")
    for p in mac() if sys.platform == "darwin" else linux():
        print(f"{os.path.basename(p)}: {os.path.getsize(p) / 2**20:.0f} MB")
