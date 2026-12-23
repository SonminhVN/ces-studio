"""Canh RAM cho giao diện: áp giới hạn trong Cài đặt, và tự thu gọn bộ nhớ đệm khi máy sắp hết RAM.

Việc nặng (phân tích, xuất) do library/jobpool.py điều phối theo cùng các con số trong autoedit/sysmem.py."""
from __future__ import annotations

import gc
import os
import time

from PySide6.QtCore import QObject, QTimer

from autoedit import sysmem
from autoedit.design import compose
from autoedit.engine import raw

EVERY = 2000                    # ms giữa hai lần xem RAM
QUIET = 120                     # giây giữa hai lần nhắc


class MemoryGuard(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main, self.told, self.eased = main, 0.0, 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(EVERY)

    def apply(self):
        """Đưa giới hạn RAM và số tiến trình trong Cài đặt vào app; có tác dụng ngay."""
        m, a = self.main, self.main.cfg["app"]
        sysmem.LIMIT = int(a.get("ram_limit") or 0)
        m.pool.resize(a.get("workers") or sysmem.workers(os.cpu_count() or 2))
        # mỗi ảnh nhỏ chừng 175 KB: máy ít RAM giữ vài trăm ảnh, máy khác theo số trong Cài đặt (tới khoảng 10 % RAM)
        m.thumbs.limit = min(int(m.pref("thumb_count")), sysmem.share(.2 if sysmem.small() else .57, 600, 1 << 20))
        raw.keep(sysmem.share(.015, 50, 180))

    def look(self):
        """Còn ít RAM: bỏ các ảnh giữ sẵn (cần thì đọc lại), chứ không để app bị treo hoặc bị Windows đóng."""
        free = sysmem.free()
        if free >= sysmem.LOW or time.monotonic() - self.eased < 10:
            return
        self.eased = time.monotonic()
        self.ease()
        if time.monotonic() - self.told > QUIET or not self.told:
            self.told = time.monotonic()
            text = "Sắp hết RAM: app đã thu gọn bộ nhớ đệm và làm ít ảnh cùng lúc hơn"
            self.main.statusBar().showMessage(text, 8000)
            self.main.log(f"{text} (còn {max(0, free)} MB)")

    def ease(self):
        m, t = self.main, self.main.develop_tab
        for k in [k for k in m.preview_cache if k[1] != m.current_path]:
            m.preview_cache.pop(k, None)
        sysmem.trim(t.base_cache, 0, lambda a: a.nbytes)
        t._steps = None
        t.before_cache.clear()
        m.thumbs.scaled_cache.clear()
        m.thumbs.edited.base.clear()
        if m.tabs.currentIndex() != 1 or not t.preview.zoom:
            t.region.clear()
        raw.forget()
        compose.clear_cache()
        gc.collect()
        sysmem.give_back()
