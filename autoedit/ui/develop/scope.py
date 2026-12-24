"""Vectorscope dưới Histogram của Develop: mỗi điểm là màu có trong ảnh, hướng = sắc màu, xa tâm = đậm màu.

Đường "da" là hướng của màu da người: vệt da nằm dọc đường này thì da đúng màu, lệch về phía nào là ám màu đó.
scope_data() chạy ở luồng nền cùng histogram; widget chỉ tô màu bảng 128 x 128 nên vẽ rất nhẹ."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QVBoxLayout, QWidget

from autoedit.engine.skintone import SKIN_DEG
from autoedit.ui.common.wrap import low_screen

BINS = 128
FULL = 0.56                 # bán kính vòng ngoài (đơn vị Cb / Cr), vừa bao các màu đậm 100 %
HEIGHT = {False: 168, True: 300}
TARGETS = (("R", (.75, 0, 0)), ("M", (.75, 0, .75)), ("B", (0, 0, .75)), ("C", (0, .75, .75)), ("G", (0, .75, 0)), ("Y", (.75, .75, 0)))


def chroma(rgb):
    """RGB hiển thị 0..1 -> (Cb, Cr) theo BT.709, trong khoảng -0,5..0,5."""
    rgb = np.asarray(rgb, np.float32)
    y = rgb @ np.float32([0.2126, 0.7152, 0.0722])
    return (rgb[..., 2] - y) / 1.8556, (rgb[..., 0] - y) / 1.5748


def scope_data(rgb):
    """Ảnh float 0..1 -> bảng mật độ màu BINS x BINS (hàng = Cr, cột = Cb)."""
    k = -(-max(rgb.shape[:2]) // 320)
    cb, cr = chroma(np.clip(rgb[::k, ::k], 0, 1))
    return cv2.calcHist([cr.ravel(), cb.ravel()], [0, 1], None, [BINS, BINS], [-FULL, FULL, -FULL, FULL])


def _palette():
    """Màu của từng ô trong bảng, ở độ sáng vừa."""
    c = (np.arange(BINS, dtype=np.float32) + .5) / BINS * 2 * FULL - FULL
    cb, cr = np.meshgrid(c, c)
    y = 0.58
    r, b = y + 1.5748 * cr, y + 1.8556 * cb
    g = (y - 0.2126 * r - 0.0722 * b) / 0.7152
    return np.clip(np.stack([r, g, b], -1), 0.12, 1)


class _Plot(QWidget):
    def __init__(self, box):
        super().__init__()
        self.box, self.img, self.zoom = box, None, 1
        self.pal = _palette()

    def set_data(self, d):
        if d is None:
            self.img = None
        else:
            v = np.log1p(d) / np.log1p(max(float(np.percentile(d[d > 0], 99.5)) if (d > 0).any() else 1.0, 1.0))
            a = np.clip(v, 0, 1)[::-1, :, None] ** 0.6                    # Cr dương ở trên
            rgba = np.concatenate([self.pal[::-1] * a, a], -1)
            rgba = np.ascontiguousarray((rgba * 255 + .5).astype(np.uint8))
            self.img = QImage(rgba.data, BINS, BINS, BINS * 4, QImage.Format_RGBA8888_Premultiplied).copy()
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.box.set_zoom(1 if self.zoom == 2 else 2)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        R = min(self.width(), self.height()) / 2 - 4
        c = QPointF(self.width() / 2, self.height() / 2)
        disc = QPainterPath()
        disc.addEllipse(c, R, R)
        p.fillPath(disc, QColor("#161616"))
        p.setClipPath(disc)
        k = R * self.zoom / FULL
        at = lambda cb, cr: QPointF(c.x() + cb * k, c.y() - cr * k)            # noqa: E731
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        for t in (.25, .5, .75):
            p.drawEllipse(c, R * t, R * t)
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        if self.img is not None:
            r = R * self.zoom
            p.drawImage(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), self.img)
        a = np.radians(SKIN_DEG)
        tip = QPointF(c.x() + np.cos(a) * R, c.y() - np.sin(a) * R)
        p.setPen(QPen(QColor(255, 206, 160, 190), 1, Qt.DashLine))
        p.drawLine(c, tip)
        f = p.font()
        f.setPixelSize(10)
        p.setFont(f)
        for name, rgb in TARGETS:
            q = at(*(float(v) for v in chroma(rgb)))
            p.setPen(QPen(QColor(255, 255, 255, 120), 1))
            p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
            p.setPen(QColor(230, 230, 230, 190))
            d = q - c
            n = max((d.x() ** 2 + d.y() ** 2) ** .5, 1)
            p.drawText(QRectF(q.x() - d.x() / n * 13 - 7, q.y() - d.y() / n * 13 - 7, 14, 14), Qt.AlignCenter, name)
        p.setPen(QColor(255, 206, 160, 220))
        p.drawText(QRectF(c.x() + np.cos(a) * R * .8 - 24, c.y() - np.sin(a) * R * .8 - 12, 20, 14), Qt.AlignRight, "da")
        p.setClipping(False)
        p.setPen(QPen(QColor("#4a4a4a"), 1))
        p.drawEllipse(c, R, R)


class VectorScope(QWidget):
    """Khối Vectorscope: nhấp tên để thu gọn, nút phóng to, nút × để ẩn. `state` là dict lưu trong config."""
    changed = Signal()                      # vừa mở / thu / ẩn / đổi cỡ

    def __init__(self, state, parent):
        super().__init__(parent)                # _sync() gọi setVisible: chưa có cha thì khối này loé lên thành một cửa sổ riêng
        self.state = state
        self.setObjectName("devScope")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("#devScope{background:#262626} #devScope QToolButton{border:none;background:transparent;color:#a8a8a8;"
                           "padding:1px 5px} #devScope QToolButton:hover{color:#fff} #devScope QToolButton:checked{color:#fff}")
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 0, 6, 2)
        v.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(0)

        def btn(text, tip, fn, check=False):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(check)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False: fn())
            return b
        self.b_title = btn("", "Vectorscope: màu có trong ảnh. Hướng là sắc màu, càng xa tâm càng đậm.\n"
                               "Vệt da nằm dọc đường nét đứt \"da\" thì da đúng màu. Nhấp để thu gọn hoặc mở", self.toggle)
        self.b_zoom = btn("2×", "Phóng gấp đôi phần giữa để xem màu nhạt (hoặc nhấp đúp vào hình)",
                          lambda: self.set_zoom(1 if self.plot.zoom == 2 else 2), True)
        self.b_big = btn("⤢", "Đổi cỡ: nhỏ hoặc to", self.toggle_size)
        self.b_hide = btn("×", "Ẩn Vectorscope. Hiện lại: chuột phải vào histogram, hoặc menu View", lambda: self.show_scope(False))
        head.addWidget(self.b_title)
        head.addStretch(1)
        for b in (self.b_zoom, self.b_big, self.b_hide):
            head.addWidget(b)
        v.addLayout(head)
        self.plot = _Plot(self)
        self.plot.setToolTip(self.b_title.toolTip())
        v.addWidget(self.plot)
        self.plot.zoom = 2 if state.get("zoom") == 2 else 1
        self._sync()

    def on(self):
        """Đang hiện hình (cần tính dữ liệu)."""
        return bool(self.state.get("show", True) and self.state.get("open", True))

    def _sync(self):
        opened, big = self.state.get("open", True), bool(self.state.get("big"))
        self.setVisible(bool(self.state.get("show", True)))
        self.plot.setVisible(opened)
        self.plot.setFixedHeight(132 if low_screen() and not big else HEIGHT[big])
        self.b_title.setText(("▾ " if opened else "▸ ") + "Vectorscope")
        self.b_zoom.setVisible(opened)
        self.b_zoom.setChecked(self.plot.zoom == 2)
        self.b_big.setVisible(opened)

    def _put(self, **kw):
        self.state.update(kw)
        self._sync()
        self.changed.emit()

    def toggle(self):
        self._put(open=not self.state.get("open", True))

    def toggle_size(self):
        self._put(big=not self.state.get("big"))

    def show_scope(self, on):
        self._put(show=on, **({"open": True} if on else {}))

    def set_zoom(self, z):
        self.plot.zoom = z
        self.plot.update()
        self._put(zoom=z)

    def set_data(self, d):
        self.plot.set_data(d)
