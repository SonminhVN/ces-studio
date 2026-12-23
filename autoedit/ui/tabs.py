"""Các tab của app: một chỗ duy nhất quyết định bản này có tab nào, tên và phím tắt của chúng.

Tab không có vẫn giữ một chỗ trống (OffTab) trong QTabWidget, nên số thứ tự trong ALL luôn là chỉ số tab và nơi khác không
phải hỏi "có tab này không" trước khi gọi. Mã của tab đó không được nạp.

Tab Edit đang tạm gỡ từ 1.4.0, mã nguồn còn ở ui/edit. Muốn có lại: đổi EDIT thành True, hoặc chạy thử với CES_EDIT_TAB=1."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QWidget

from autoedit import LITE

EDIT = os.environ.get("CES_EDIT_TAB") == "1"

ALL = ("culling", "develop", "edit", "retouch", "export")
NAMES = {k: k.capitalize() for k in ALL}
OFF = {*(("edit", "retouch") if LITE else ()), *(() if EDIT else ("edit",))}
SHOWN = tuple(k for k in ALL if k not in OFF)


def has(key):
    return key in SHOWN


def index(key):
    """Chỉ số của tab trong QTabWidget."""
    return ALL.index(key)


def shortcut(key):
    """Phím mở tab: đếm theo các tab đang có, như LrC (Ctrl+Alt+1, 2, 3...)."""
    return f"Ctrl+Alt+{SHOWN.index(key) + 1}"


def label_key(key):
    """Phím ghi cạnh tên tab ở menu: chữ cái nếu có, không thì Ctrl+Alt+số."""
    return {"culling": "G", "develop": "D"}.get(key) or shortcut(key)


class OffTab(QWidget):
    """Chỗ của tab không có trong bản này: mọi lời gọi tới tab đó thành không làm gì."""
    tab = session = film = None

    def ensure(self):
        return self

    def attach(self, *_a):
        pass

    load_item = set_active_module = flush_save = drop_session = attach
