"""Ô Navigator ở góc trên trái của Develop: ảnh nhỏ, khung vùng đang phóng to, xem trước preset / snapshot / History."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class Navigator(QWidget):
    panTo = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.pix = None
        self.hover = None
        self.hover_name = ""
        self.view = QRectF(0, 0, 1, 1)
        self.zoomed = False
        self.setCursor(Qt.PointingHandCursor)

    def set_pix(self, pm):
        self.pix = pm
        self.update()

    def set_hover(self, pm, name=""):
        self.hover, self.hover_name = pm, name
        self.update()

    def _rect(self, pm):
        W, H = self.width() - 8, self.height() - 8
        s = min(W / pm.width(), H / pm.height())
        w, h = pm.width() * s, pm.height() * s
        return QRectF(4 + (W - w) / 2, 4 + (H - h) / 2, w, h)

    def mousePressEvent(self, e):
        self._pan(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._pan(e.position())

    def _pan(self, pos):
        if self.pix is None:
            return
        r = self._rect(self.pix)
        self.panTo.emit(min(max((pos.x() - r.left()) / r.width(), 0), 1),
                        min(max((pos.y() - r.top()) / r.height(), 0), 1))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1b1b1b"))
        pm = self.hover or self.pix
        if pm is None:
            return
        r = self._rect(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        if self.hover is not None:
            p.fillRect(QRectF(r.left(), r.bottom() - 18, r.width(), 18), QColor(0, 0, 0, 150))
            p.setPen(QColor("#ffcc80"))
            p.drawText(QRectF(r.left() + 4, r.bottom() - 17, r.width() - 8, 16), Qt.AlignLeft, self.hover_name)
        elif self.zoomed:
            v = self.view
            p.setPen(QPen(QColor("#ffffff"), 1.2))
            p.drawRect(QRectF(r.left() + v.left() * r.width(), r.top() + v.top() * r.height(),
                              v.width() * r.width(), v.height() * r.height()))
