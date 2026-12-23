"""Nhận ra thẻ nhớ máy ảnh: ổ rời (hoặc đầu đọc thẻ hiện như ổ cứng) có thư mục DCIM ngay ở gốc."""
from __future__ import annotations

import os
import shutil
import threading

from autoedit.library import copier

WIN = os.name == "nt"
KINDS = {2: "removable", 3: "disk", 4: "net", 5: "cd"}
MOUNTS = ("/media", "/run/media", "/Volumes", "/mnt")          # Linux, macOS


def drives():
    """[(gốc, loại)] mọi ổ đang gắn. Biến môi trường CES_DRIVES thay danh sách này khi kiểm thử."""
    fake = os.environ.get("CES_DRIVES")
    if fake is not None:
        return [(d, "removable") for d in fake.split(os.pathsep) if os.path.isdir(d)]
    if WIN:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetErrorMode(1)                              # đầu đọc thẻ trống: không hiện hộp "There is no disk in the drive"
        mask = k.GetLogicalDrives()
        roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
        return [(r, KINDS.get(k.GetDriveTypeW(r), "")) for r in roots]
    out = []
    for base in MOUNTS:
        for d, subs, _f in os.walk(base):
            depth = d[len(base):].count(os.sep)
            if depth and os.path.ismount(d):
                out.append((d, "removable"))
                subs[:] = []
            elif depth >= 2:
                subs[:] = []
    return out


def label(root):
    """Tên ổ để hiện cho người dùng: "E:  SONY_A7" hoặc tên thư mục gắn."""
    if WIN and len(root) == 3:
        import ctypes
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 256, None, None, None, None, 0)
        return f"{root[:2]}  {buf.value}".strip()
    return os.path.basename(root.rstrip(os.sep)) or root


def _is_card(root, kind):
    if kind not in ("removable", "disk"):
        return False
    if WIN and root[:1].upper() == os.environ.get("SystemDrive", "C:")[:1].upper():
        return False
    return os.path.isdir(os.path.join(root, "DCIM"))


def cards():
    """Gốc của các thẻ nhớ đang cắm."""
    return [r for r, k in drives() if _is_card(r, k)]


def card_of(path):
    """Gốc thẻ nhớ chứa path, "" nếu path nằm trên ổ thường (kể cả khi trên đó có thư mục DCIM chép về)."""
    if not path:
        return ""
    if WIN and "CES_DRIVES" not in os.environ:
        d = os.path.splitdrive(os.path.abspath(path))[0]
        near = [(r, k) for r, k in drives() if len(d) == 2 and r[:1].upper() == d[:1].upper()]
    else:
        near = [(r, k) for r, k in drives() if copier.inside(path, r)]
    return next((r for r, k in near if _is_card(r, k)), "")


def free_space(folder):
    """Dung lượng còn trống ở ổ chứa folder (folder chưa tạo thì xét thư mục cha). None nếu không biết."""
    p = os.path.abspath(folder)
    while not os.path.isdir(p):
        up = os.path.dirname(p)
        if up == p:
            return None
        p = up
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None


class CardWatch(threading.Thread):
    """Gọi on_card(gốc) mỗi khi có thẻ vừa cắm vào. Thẻ đã cắm sẵn lúc mở app không tính."""

    def __init__(self, on_card, every=2.0):
        super().__init__(daemon=True, name="card-watch")
        self.on_card, self.every = on_card, every
        self._quit = threading.Event()

    def stop(self):
        self._quit.set()

    def run(self):
        seen = None
        while not self._quit.is_set():
            try:
                now = set(cards())
            except OSError:
                now = seen or set()
            for r in sorted(now - seen) if seen is not None else ():
                self.on_card(r)
            seen = now
            self._quit.wait(self.every)
