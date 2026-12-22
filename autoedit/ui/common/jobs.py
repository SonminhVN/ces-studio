"""Chạy một hàm ở QThreadPool rồi báo kết quả về luồng giao diện qua tín hiệu (dùng chung cho mọi tab)."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal


class FnSignal(QObject):
    done = Signal(int, object, object)     # gen, kết quả hoặc chuỗi lỗi, tag (đường dẫn / ảnh...)


class FnJob(QRunnable):
    """Chạy fn() ở QThreadPool rồi phát sig.done(gen, kết quả, tag). Lỗi -> kết quả là chuỗi mô tả."""
    def __init__(self, gen, fn, sig, tag=None):
        super().__init__()
        self.gen, self.fn, self.sig, self.path = gen, fn, sig, tag

    def run(self):
        try:
            res = self.fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            res = f"{e}\n{traceback.format_exc(limit=4)}"
        try:
            self.sig.done.emit(self.gen, res, self.path)
        except RuntimeError:        # app đang đóng: đối tượng nhận kết quả đã bị huỷ
            pass
