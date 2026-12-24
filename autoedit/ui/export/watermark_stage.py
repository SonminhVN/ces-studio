"""Ảnh xem thử trong Watermark Editor: kéo logo để đặt chỗ, kéo góc để đổi cỡ. Không biết gì về cách dựng watermark."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

GRIP = 9                           # nửa cạnh vùng bấm ở góc
SNAP = 1.2                         # % ảnh: gần giữa chừng này thì hút vào giữa


class Stage(QWidget):
    picked = Signal(int)           # bấm vào watermark thứ mấy
    grabbed = Signal()             # bắt đầu kéo
    moved = Signal(float, float)   # tâm mới, % bề rộng / bề cao ảnh
    resized = Signal(float)        # gấp mấy lần cỡ lúc bắt đầu kéo

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setToolTip("Kéo logo để đặt vào chỗ bất kỳ, kéo ô vuông ở góc để đổi cỡ. Gần giữa ảnh logo tự hút vào giữa, giữ Alt để không hút.")
        self.pm, self.boxes, self.cur = None, [], 0
        self.mode, self.at, self.reach, self.guides = "", QPointF(), 1.0, (False, False)

    def show_image(self, pm, boxes, cur):
        """boxes: khung từng watermark (x, y, w, h) theo tỉ lệ 0..1 của ảnh, None nếu trống."""
        self.pm, self.boxes, self.cur = pm, boxes, cur
        self.update()

    def area(self):
        """Chỗ ảnh nằm trong khung."""
        if self.pm is None:
            return QRectF(self.rect())
        f = min(self.width() / self.pm.width(), self.height() / self.pm.height(), 1.0)
        w, h = self.pm.width() * f, self.pm.height() * f
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def box(self, i):
        b = self.boxes[i] if 0 <= i < len(self.boxes) else None
        a = self.area()
        return b and QRectF(a.x() + b[0] * a.width(), a.y() + b[1] * a.height(), b[2] * a.width(), b[3] * a.height())

    @staticmethod
    def corners(r):
        return r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()

    def _hit(self, p):
        """-> ("size", đang chọn) | ("move", thứ mấy) | ("", -1)."""
        r = self.box(self.cur)
        if r and any(abs(c.x() - p.x()) <= GRIP and abs(c.y() - p.y()) <= GRIP for c in self.corners(r)):
            return "size", self.cur
        for i in (self.cur, *reversed(range(len(self.boxes)))):
            r = self.box(i)
            if r and r.adjusted(-3, -3, 3, 3).contains(p):
                return "move", i
        return "", -1

    # -------------------------------------------------------------- chuột
    def mousePressEvent(self, e):
        self.mode, i = self._hit(e.position()) if e.button() == Qt.LeftButton else ("", -1)
        if not self.mode:
            return
        if i != self.cur:
            self.picked.emit(i)
        c = self.box(i).center()
        self.at, self.reach = c - e.position(), max(6.0, math.dist(c.toTuple(), e.position().toTuple()))
        self.grabbed.emit()

    def mouseMoveEvent(self, e):
        p = e.position()
        if not self.mode:
            kind, i = self._hit(p)
            r = self.box(i) if kind == "size" else None
            slant = r and (p.x() < r.center().x()) == (p.y() < r.center().y())
            self.setCursor({"size": Qt.SizeFDiagCursor if slant else Qt.SizeBDiagCursor, "move": Qt.SizeAllCursor}.get(kind, Qt.ArrowCursor))
            return
        a = self.area()
        if self.mode == "size":
            c = p + self.at if self.box(self.cur) is None else self.box(self.cur).center()
            self.resized.emit(math.dist(c.toTuple(), p.toTuple()) / self.reach)
            return
        q = p + self.at
        x, y = (q.x() - a.x()) / a.width() * 100, (q.y() - a.y()) / a.height() * 100
        free = e.modifiers() & Qt.AltModifier
        self.guides = (not free and abs(x - 50) < SNAP, not free and abs(y - 50) < SNAP)
        self.moved.emit(50.0 if self.guides[0] else min(100.0, max(0.0, x)), 50.0 if self.guides[1] else min(100.0, max(0.0, y)))

    def mouseReleaseEvent(self, _e):
        self.mode, self.guides = "", (False, False)
        self.update()

    # -------------------------------------------------------------- vẽ
    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1e1e1e"))
        if self.pm is None:
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        a = self.area()
        p.drawPixmap(a, self.pm, QRectF(self.pm.rect()))
        for i in range(len(self.boxes)):
            r = self.box(i)
            if r:
                p.setPen(QPen(QColor(255, 255, 255, 220 if i == self.cur else 90), 1, Qt.DashLine))
                p.drawRect(r)
        r = self.box(self.cur)
        if r:
            p.setPen(QPen(QColor(30, 30, 30), 1))
            p.setBrush(QColor(255, 255, 255))
            for c in self.corners(r):
                p.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
        p.setPen(QPen(QColor(88, 166, 255), 1))
        if self.guides[0]:
            p.drawLine(QPointF(a.center().x(), a.top()), QPointF(a.center().x(), a.bottom()))
        if self.guides[1]:
            p.drawLine(QPointF(a.left(), a.center().y()), QPointF(a.right(), a.center().y()))
