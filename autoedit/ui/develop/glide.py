"""Chỉnh thanh kéo bằng bàn phím và con lăn chuột cho mượt.

Trước đây mỗi lần nhấn phím bị coi như một lần thả chuột: núm nhảy cóc và ảnh phải dựng đầy đủ từng nấc. Ở đây cả lượt chỉnh
được coi là một lần kéo: nhấn thì núm lướt tới nấc mới, giữ phím thì chạy liên tục và nhanh dần, ảnh đi theo bằng bản xem nhanh.
Ngừng tay SETTLE giây (hoặc làm việc khác) thì mới chốt: dựng ảnh đầy đủ, ghi một dòng History.

Chỉ có một lượt chỉnh tại một thời điểm (glide()). Trong lúc đó bộ lọc sự kiện của app canh phím nhả, và chốt ngay khi người dùng
bấm phím khác, bấm chuột hay rời cửa sổ, để giá trị không bao giờ rơi nhầm sang ảnh kế tiếp."""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

TICK = 12                   # ms giữa hai bước lướt
EASE = 0.045                # giây: núm đi được 63 % quãng còn lại sau chừng này
HOLD = 0.24                 # giữ phím quá chừng này giây thì chạy liên tục
SETTLE = 0.3                # ngừng tay chừng này giây thì chốt
SPEED = (0.10, 0.55)        # phần của cả thanh đi được mỗi giây khi giữ phím: lúc đầu, sau RAMP giây
RAMP = 1.6
STEP_KEYS = {Qt.Key_Plus, Qt.Key_Minus, Qt.Key_Equal, Qt.Key_Underscore}
ARROWS = {Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End}
MODIFIERS = {Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr}


class Glide(QObject):
    def __init__(self):
        super().__init__()
        self.row = None                     # SliderRow đang được chỉnh
        self.at = self.to = 0.0             # chỗ núm đang ở, chỗ sẽ tới
        self.start = 0.0                    # giá trị trước lượt chỉnh
        self.sign, self.big = 0, False      # hướng đang giữ phím (0 = không giữ)
        self.moved = False                  # đã báo thay đổi nào chưa
        self.since = self.last = self.idle = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self._tick)

    # ------------------------------------------------------------ thao tác
    def press(self, row, sign, size, big=False, start=None):
        """Nhấn phím tăng / giảm. Phím tự lặp khi giữ cũng gọi vào đây: bỏ qua, vì _tick đã lo phần chạy liên tục.
        start: giá trị trước lượt chỉnh, nếu khác số thanh đang hiện (vừa gõ vào ô số)."""
        if self.row is row and self.sign == sign and self.big == big:
            return
        self._begin(row, start)
        self.sign, self.big, self.since = sign, big, time.perf_counter()
        self._aim(self.to + sign * size)

    def move(self, row, delta):
        """Đi thêm một quãng (con lăn chuột)."""
        self._begin(row)
        self._aim(self.to + delta)

    def jump(self, row, value):
        """Lướt tới một giá trị (Home, End)."""
        self._begin(row)
        self._aim(value)

    def settle(self, row=None):
        """Chốt lượt đang chỉnh ngay (row: chỉ khi đúng là thanh này)."""
        r = self.row
        if r is None or row not in (None, r):
            return
        self.row, self.sign = None, 0
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        r.set_value(r.snap(self.to))
        if r.value() != self.start or self.moved:           # đang ở sẵn cuối thanh thì không có gì để ghi
            r.changed.emit(r.key, r.value(), False)

    # ------------------------------------------------------------ chạy
    def _begin(self, row, start=None):
        if self.row is row:
            return
        self.settle()
        self.row, self.at = row, row.value()
        self.to, self.sign, self.moved = self.at, 0, False
        self.start = self.at if start is None else start
        self.last = time.perf_counter()
        QApplication.instance().installEventFilter(self)
        self.timer.start()

    def _aim(self, v):
        self.to = min(max(v, self.row.lo), self.row.hi)
        self.idle = time.perf_counter()

    def _tick(self):
        r, now = self.row, time.perf_counter()
        dt, self.last = min(now - self.last, .1), now
        held = now - self.since
        if self.sign and held > HOLD:
            t = min((held - HOLD) / RAMP, 1.0)
            speed = SPEED[0] + (SPEED[1] - SPEED[0]) * t * t
            self._aim(self.to + self.sign * speed * (2 if self.big else 1) * (r.hi - r.lo) * dt)
        left = self.to - self.at
        self.at = self.to if abs(left) < r.step / 2 else self.at + left * min(1.0, dt / EASE)
        v = r.snap(self.at)
        if v != r.value():
            r.set_value(v)
            self.moved = True
            r.changed.emit(r.key, r.value(), True)
        if self.row is r and not self.sign and self.at == self.to and now - self.idle > SETTLE:
            self.settle()

    # ------------------------------------------------------------ canh thao tác khác
    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.KeyRelease:
            if not e.isAutoRepeat() and e.key() not in MODIFIERS and self.sign:
                self.sign, self.idle = 0, time.perf_counter()
        elif t in (QEvent.ShortcutOverride, QEvent.KeyPress):
            if e.key() not in MODIFIERS and not self._mine(e.key()):
                self.settle()
        elif t in (QEvent.MouseButtonPress, QEvent.WindowDeactivate, QEvent.Close):
            self.settle()
        return False

    def _mine(self, key):
        """Phím này đang chỉnh chính thanh đó? Mũi tên chỉ tính khi thanh giữ bàn phím, còn không thì nó là phím đổi ảnh."""
        return key in STEP_KEYS or (key in ARROWS and self.row.has_keyboard())


_one = None


def glide():
    """Bộ lướt dùng chung, tạo ở lần dùng đầu (phải ở luồng giao diện)."""
    global _one
    if _one is None:
        _one = Glide()
    return _one
