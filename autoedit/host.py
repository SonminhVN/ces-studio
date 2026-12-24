"""Những chỗ khác nhau giữa Windows, macOS và Linux, gom về một nơi. Nơi lưu cài đặt của từng hệ: paths.APP_ROOT.

prepare()     gọi một lần lúc mở app, trước khi có Qt
keys(chữ)     "Ctrl+Shift+E" -> "⌘⇧E" trên macOS (Qt đã tự coi phím ⌘ là Ctrl)
pt(cỡ)        cỡ chữ theo point để ra cùng cỡ trên màn hình như Windows
open_with()   mở ảnh bằng một ứng dụng khác
sound()       phát một file âm thanh"""
from __future__ import annotations

import multiprocessing
import os
import re
import shutil
import subprocess
import sys

from autoedit import paths

MAC, WIN = sys.platform == "darwin", sys.platform == "win32"
LINUX = not MAC and not WIN
NAME = "Windows" if WIN else "macOS" if MAC else "Linux"
FILES = "Explorer" if WIN else "Finder" if MAC else "trình quản lý file"           # nơi xem thư mục
BAR = "thanh Windows" if WIN else "thanh menu và Dock" if MAC else "thanh hệ thống"
APPS = "Ứng dụng (*.exe *.lnk *.bat);;Mọi file (*)" if WIN else "Ứng dụng (*.app);;Mọi file (*)" if MAC else "Mọi file (*)"


def prepare():
    if WIN:
        return
    multiprocessing.set_start_method("spawn", force=True)            # như Windows; fork giữa lúc Qt và AI có nhiều luồng dễ treo
    if LINUX:
        if paths.FROZEN:                    # bản đóng gói trỏ thư viện về thư mục của nó: trả lại như cũ để app khác mở từ đây chạy bình thường
            old = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
            os.environ.pop("LD_LIBRARY_PATH", None)
            if old:
                os.environ["LD_LIBRARY_PATH"] = old
        if os.environ.get("DISPLAY"):       # Wayland không cho app tự đặt chỗ cửa sổ, thẻ mô tả sẽ hiện sai chỗ: chạy qua XWayland
            os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    if paths.FROZEN:
        seed()


def seed(root=paths.APP_ROOT, src=paths.SEED_DIR):
    """Lần đầu mở app: tạo thư mục dữ liệu của người dùng và chép cài đặt mẫu vào. Không đè lên thứ đã có."""
    for d in ("presets", "logo"):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for f in ("config.json", os.path.join("logo", "DAT_LOGO_VAO_DAY.txt")):
        a, b = os.path.join(src, f), os.path.join(root, f)
        if os.path.isfile(a) and not os.path.exists(b):
            shutil.copyfile(a, b)


# ------------------------------------------------------------------ chữ
_KEY = re.compile(r"\b(Ctrl|Shift|Alt|Win)\s?\+\s?(?=\S)")
_SIGN = {"Ctrl": "⌘", "Shift": "⇧", "Alt": "⌥", "Win": "⌃"}


def keys(text, mac=MAC):
    """Tên phím theo bàn phím Mac trong một đoạn chữ. Hệ khác: giữ nguyên."""
    if not mac or not text or "+" not in text:
        return text
    text = _KEY.sub(lambda m: _SIGN[m.group(1)], text)
    return re.sub(r"([⌘⇧⌥⌃])(?=(lăn|kéo|nhấp|bấm|chuột|click|giữ|mũi|số)\b)", r"\1 + ", text)


def pt(size):
    """macOS tính 72 point một inch, Windows và Linux 96: cùng một số thì chữ trên Mac nhỏ đi một phần tư."""
    return size * 96 / 72 if MAC else size


# ------------------------------------------------------------------ app khác
def open_with(app, files):
    """-> True nếu mở được."""
    from PySide6.QtCore import QProcess, QUrl
    from PySide6.QtGui import QDesktopServices
    if WIN and app.lower().endswith(".lnk"):
        return QDesktopServices.openUrl(QUrl.fromLocalFile(app))
    ok = QProcess.startDetached("/usr/bin/open", ["-a", app, *files]) if MAC and app.rstrip("/").endswith(".app") else QProcess.startDetached(app, list(files))
    return bool(ok[0] if isinstance(ok, tuple) else ok)


def sound(path):
    """Phát file âm thanh, không chờ. -> False nếu máy không có gì để phát (nơi gọi tự kêu bíp)."""
    if not os.path.isfile(path):
        return False
    tool = "/usr/bin/afplay" if MAC else next(filter(None, map(shutil.which, ("pw-play", "paplay", "aplay"))), None)
    if not tool:
        return False
    subprocess.Popen([tool, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def chime():
    """Âm báo sẵn có của hệ điều hành."""
    return sound("/System/Library/Sounds/Glass.aiff" if MAC else "/usr/share/sounds/freedesktop/stereo/complete.oga")
