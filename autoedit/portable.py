"""Bản CES Studio Lite: chạy thẳng từ USB, không cài đặt, có Culling, Develop, Export.

Khác bản đầy đủ: không có tab Edit, tab Retouch và Trợ lý AI (bỏ được mô hình tách người, phần nặng nhất). Ảnh đã làm ở bản
đầy đủ vẫn xuất ra đúng như cũ. Mọi thứ app ghi đều nằm trong thư mục của nó: cài đặt, preset, file tạm.

Bật bằng file assets/lite.txt (CES_Studio.spec tạo khi đóng gói với CES_LITE=1), hoặc biến môi trường CES_LITE=1 khi chạy thử."""
from __future__ import annotations

import os
import shutil
import tempfile

from PySide6.QtWidgets import QWidget

from autoedit import LITE, paths

TEMP = os.path.join(paths.APP_ROOT, "tam")


class OffTab(QWidget):
    """Chỗ của tab không có trong bản Lite: giữ nguyên thứ tự tab, mọi lời gọi tới tab đó thành không làm gì."""
    tab = session = film = None

    def ensure(self):
        return self

    def attach(self, *_a):
        pass

    load_item = set_active_module = flush_save = drop_session = attach


def start():
    """Gọi ở mọi tiến trình của bản Lite trước khi app chạy: file tạm nằm cạnh app, không để lại gì trên máy đang dùng."""
    if not LITE:
        return
    try:
        os.makedirs(TEMP, exist_ok=True)
        tempfile.tempdir = os.environ["TEMP"] = os.environ["TMP"] = TEMP        # tiến trình phụ thừa hưởng biến môi trường
    except OSError:                    # USB khoá ghi: dùng thư mục tạm của máy
        pass


def clean():
    if LITE:
        shutil.rmtree(TEMP, ignore_errors=True)


def follow(cfg, here=paths.APP_ROOT):
    """USB cắm máy khác thường đổi ký tự ổ (E: thành F:). Đường dẫn nào trong cài đặt nằm trên ổ của app lần trước, giờ không
    còn, mà ổ mới có thì sửa theo. here: thư mục app lần này."""
    old, cfg["app"]["home"] = cfg["app"].get("home") or here, here
    a, b = (os.path.splitdrive(p)[0] for p in (old, here))
    if not a or not b or a.lower() == b.lower():
        return

    def fix(v):
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, str) and v.lower().startswith(a.lower() + os.sep) and not os.path.exists(v):
            return b + v[len(a):] if os.path.exists(b + v[len(a):]) else v
        return v
    for k in list(cfg):
        cfg[k] = fix(cfg[k]) if k != "ftp" else cfg[k]


def to_disk(cfg):
    """Bản cài đặt để ghi ra file. USB dễ thất lạc: mật khẩu FTP chỉ ghi khi người dùng tích "Nhớ mật khẩu"."""
    if not LITE:
        return cfg

    def strip(f):
        return {**f, "password": ""} if f.get("password") and not f.get("keep") else f
    out, got, ing = {**cfg, "ftp": strip(cfg.get("ftp") or {})}, cfg.get("ftp_in") or {}, (cfg.get("ingest") or {}).get("ftp") or {}
    if got.get("server"):
        out["ftp_in"] = {**got, "server": strip(got["server"])}
    if ing.get("server"):
        out["ingest"] = {**cfg["ingest"], "ftp": {**ing, "server": strip(ing["server"])}}
    return out
