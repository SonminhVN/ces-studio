"""Đổi tên, thay, xoá file an toàn trên Windows, và dọn file tạm.

Windows không cho đổi tên / xoá file đang có ai mở: app đang đọc ảnh đó để xem trước, phần mềm diệt virus đang quét file vừa ghi...
Những lần giữ này chỉ vài chục mili giây, nên chờ một chút rồi làm lại thay vì báo lỗi cho người dùng."""
from __future__ import annotations

import contextlib
import glob
import os
import shutil
import tempfile
import time

BUSY = (32, 33)                # Windows: file đang được chương trình khác dùng
DENIED = 5                     # Windows: từ chối; cũng gặp khi file đích đang mở
WAIT = 2.0                     # giây chờ tối đa
TEMP_DAYS, TEMP_MB = 14, 2048  # bản khử nhiễu cất tạm trong máy (ảnh nằm trên thẻ khoá / ổ chỉ đọc)


def patient(fn, *a, wait=WAIT):
    """fn(*a), làm lại trong tối đa `wait` giây nếu file đang bận."""
    end = time.monotonic() + wait
    while True:
        try:
            return fn(*a)
        except PermissionError as e:
            code = getattr(e, "winerror", 0)
            if code not in BUSY and code != DENIED or time.monotonic() > (end if code in BUSY else end - wait * .75):
                raise
            time.sleep(.04)


def replace(a, b):
    patient(os.replace, a, b)


def rename(a, b):
    patient(os.rename, a, b)


def remove(p):
    patient(os.remove, p)


def released(p, wait=WAIT):
    """Chờ tới khi không ai giữ file. -> True nếu xoá / chuyển được."""
    if os.name != "nt" or not os.path.exists(p):
        return True
    try:
        patient(os.rename, p, p, wait=wait)                # đổi sang đúng tên cũ: chỉ hỏng khi file đang bị giữ
        return True
    except OSError as e:
        return getattr(e, "winerror", 0) not in BUSY


def tidy():
    """Dọn file tạm app để lại ở những lần bị tắt ngang, và giữ phần tạm trong ổ hệ thống không phình ra. -> số MB đã xoá."""
    root, now = tempfile.gettempdir(), time.time()
    for d in glob.glob(os.path.join(glob.escape(root), "ces_preset_*")) + [os.path.join(root, "CES_Studio_Learn")]:
        with contextlib.suppress(OSError):
            if now - os.path.getmtime(d) > 86400:
                shutil.rmtree(d, ignore_errors=True)
    return trim(glob.glob(os.path.join(glob.escape(root), "ces_studio_denoise", "*")), TEMP_MB, TEMP_DAYS)


def trim(dirs, mb, days=0):
    """Giữ tổng dung lượng các thư mục cất tạm không quá `mb` (0 = không giới hạn): xoá file cũ nhất trước, cả file quá `days`
    ngày và file ghi dở từ hôm trước. -> số MB đã xoá."""
    now, kept, freed = time.time(), [], 0

    def drop(p, size):
        nonlocal freed
        with contextlib.suppress(OSError):
            os.remove(p)
            freed += size
    for d in dirs:
        with contextlib.suppress(OSError):
            for e in os.scandir(d):
                if e.is_file():
                    st = e.stat()
                    old = now - st.st_mtime
                    if (e.name.endswith(".part") and old > 86400) or (days and old > days * 86400):
                        drop(e.path, st.st_size)
                    else:
                        kept.append((st.st_mtime, st.st_size, e.path))
    left = sum(s for _t, s, _p in kept)
    for _t, s, p in sorted(kept):
        if not mb or left <= mb << 20:
            break
        drop(p, s)
        left -= s
    return freed >> 20
