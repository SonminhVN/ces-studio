"""Liquify: đẩy, phồng, co, xoắn điểm ảnh bằng cọ trên một lớp pixel (hộp thoại riêng)."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from autoedit.ui.edit.controls import PS_CSS
from autoedit.ui.edit.qtdraw import checker_pixmap, rgba_to_qimage
from autoedit.ui.edit.param_form import ParamForm

TOOLS = (("push", "Forward Warp – đẩy (W)", "W"), ("restore", "Reconstruct – trả lại (R)", "R"), ("smooth", "Smooth – làm mượt (E)", "E"),
         ("twirl", "Twirl – xoắn (C, Alt = ngược)", "C"), ("pucker", "Pucker – co (S)", "S"), ("bloat", "Bloat – phồng (B)", "B"),
         ("left", "Push Left – dạt trái (O)", "O"), ("freeze", "Freeze – khoá vùng (F, Alt = mở)", "F"), ("hand", "Hand – kéo khung (H)", "H"))
MESH = 900                    # cạnh dài của lưới biến dạng


class Mesh:
    """Trường dời ngược: điểm đích (x, y) lấy màu ở (x + dx, y + dy), đơn vị px của lưới."""

    def __init__(self, w, h):
        self.k = min(1.0, MESH / max(w, h))
        self.h, self.w = max(2, int(round(h * self.k))), max(2, int(round(w * self.k)))
        self.d = np.zeros((self.h, self.w, 2), np.float32)
        self.frozen = np.zeros((self.h, self.w), np.float32)

    def brush(self, tool, x, y, vx, vy, r, power, inv=False):
        """x, y, vx, vy, r theo toạ độ ảnh nguồn; power 0..1."""
        k = self.k
        x, y, vx, vy, r = x * k, y * k, vx * k, vy * k, max(2.0, r * k)
        x0, y0, x1, y1 = max(0, int(x - r)), max(0, int(y - r)), min(self.w, int(x + r) + 2), min(self.h, int(y + r) + 2)
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        u, v = xx - x, yy - y
        q = np.clip(1 - (u * u + v * v) / (r * r), 0, 1)
        f = q * q
        reg = self.frozen[y0:y1, x0:x1]
        if tool == "freeze":
            np.clip(reg + (-f if inv else f) * 1.5, 0, 1, out=reg)
            return
        f = (f * (1 - reg))[..., None]
        D = self.d[y0:y1, x0:x1]
        if tool == "restore":
            D *= 1 - f * power * 0.35
            return
        if tool == "smooth":
            D += (cv2.GaussianBlur(D, (0, 0), max(1.0, r * 0.2)) - D) * f * power * 0.6
            return
        if tool in ("push", "left"):
            mv = (vx, vy) if tool == "push" else (vy, -vx) if not inv else (-vy, vx)
            n = math.hypot(*mv)
            lim = r * 0.45
            c = min(1.0, lim / n) if n > 1e-6 else 0
            off = -np.array(mv, np.float32) * c * (0.4 + 0.6 * power)
            step = np.broadcast_to(off, D.shape) * f
        elif tool == "twirl":
            a = (0.09 if inv else -0.09) * power * f[..., 0]
            c, s = np.cos(a), np.sin(a)
            step = np.dstack([u * c - v * s - u, u * s + v * c - v])
        else:
            a = (0.055 if (tool == "pucker") != inv else -0.055) * power * f
            step = np.dstack([u, v]) * a
        # ghép: đích mới = trường cũ lấy tại vị trí đã dời + bước dời
        mx, my = (xx + step[..., 0]), (yy + step[..., 1])
        self.d[y0:y1, x0:x1] = cv2.remap(self.d, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) + step

    def warp(self, img, x0=0, y0=0, w=None, h=None, s=1.0):
        """Áp lên ảnh premul; img có tỉ lệ `s` so với ảnh nguồn."""
        H, W = img.shape[:2]
        m = self.d * (s / self.k)
        m = cv2.resize(m, (W, H), interpolation=cv2.INTER_CUBIC if W > self.w else cv2.INTER_AREA)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        return cv2.remap(img, xx + m[..., 0], yy + m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


class LiqView(QWidget):
    def __init__(self, dlg, src, back):
        super().__init__()
        self.d = dlg
        h, w = src.shape[:2]
        self.s = min(1.0, 1400 / max(w, h))
        self.size0 = (w, h)
        self.small = cv2.resize(src, (max(2, int(w * self.s)), max(2, int(h * self.s))), interpolation=cv2.INTER_AREA)
        self.mesh = Mesh(w, h)
        self.undo = []
        self.back = back
        self.setMinimumSize(360, 320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.BlankCursor)
        self.zoom, self.ox, self.oy, self.fit = 1.0, 0.0, 0.0, True
        self.last = self.pan = self.pos = None
        self.check = QBrush(checker_pixmap(8))
        self.t = QTimer(self)
        self.t.setInterval(30)
        self.t.timeout.connect(self._hold)
        self._render()

    def _render(self):
        pm = self.mesh.warp(self.small, s=self.s)
        if self.mesh.frozen.any():
            f = cv2.resize(self.mesh.frozen, (pm.shape[1], pm.shape[0]))[..., None] * 0.5
            pm = pm.astype(np.float32) * (1 - f) + np.array([255, 40, 40, 255], np.float32) * f
        out = pm.astype(np.uint8)
        self.img = rgba_to_qimage(np.ascontiguousarray(cv2.cvtColor(out, cv2.COLOR_mRGBA2RGBA)))
        self.update()

    def resizeEvent(self, e):
        if self.fit:
            self.fit_view()

    def fit_view(self):
        w, h = self.size0
        self.zoom = min((self.width() - 20) / w, (self.height() - 20) / h)
        self.ox, self.oy, self.fit = (self.width() - w * self.zoom) / 2, (self.height() - h * self.zoom) / 2, True
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#262626"))
        w, h = self.size0
        r = QRectF(self.ox, self.oy, w * self.zoom, h * self.zoom)
        p.fillRect(r, self.check)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(r, self.img)
        if self.pos is not None and self.d.tool != "hand":
            p.setRenderHint(QPainter.Antialiasing)
            q = self.d.form.values()["size"] * self.zoom / 2
            for c, k in (("#000000", 1), ("#ffffff", 0)):
                p.setPen(QPen(QColor(c), 1))
                p.drawEllipse(self.pos, q + k, q + k)
        p.end()

    def _doc(self, pos):
        return (pos.x() - self.ox) / self.zoom, (pos.y() - self.oy) / self.zoom

    def mousePressEvent(self, e):
        self.setFocus()
        if self.d.tool == "hand" or e.button() == Qt.MiddleButton:
            self.pan = (e.position(), self.ox, self.oy)
            return
        self.undo.append((self.mesh.d.copy(), self.mesh.frozen.copy()))
        del self.undo[:-30]
        self.last = self._doc(e.position())
        self.inv = bool(e.modifiers() & Qt.AltModifier)
        self._apply(*self.last, 0, 0)
        self.t.start()

    def _apply(self, x, y, vx, vy):
        v = self.d.form.values()
        self.mesh.brush(self.d.tool, x, y, vx, vy, v["size"] / 2, v["pressure"] / 100.0, self.inv)
        self._render()

    def _hold(self):
        """Giữ chuột một chỗ: xoắn / co / phồng / trả lại tiếp tục tăng."""
        if self.last is not None and self.d.tool in ("twirl", "pucker", "bloat", "restore", "smooth"):
            self._apply(*self.last, 0, 0)

    def mouseMoveEvent(self, e):
        self.pos = e.position()
        if self.pan:
            self.ox, self.oy, self.fit = self.pan[1] + e.position().x() - self.pan[0].x(), self.pan[2] + e.position().y() - self.pan[0].y(), False
        elif self.last is not None:
            x, y = self._doc(e.position())
            lx, ly = self.last
            step = max(1.0, self.d.form.values()["size"] * 0.1)
            n = max(1, int(math.hypot(x - lx, y - ly) / step))
            v = self.d.form.values()
            for i in range(1, n + 1):
                self.mesh.brush(self.d.tool, lx + (x - lx) * i / n, ly + (y - ly) * i / n, (x - lx) / n, (y - ly) / n, v["size"] / 2,
                                v["pressure"] / 100.0, self.inv)
            self.last = (x, y)
            self._render()
        self.update()

    def mouseReleaseEvent(self, _e):
        self.pan = self.last = None
        self.t.stop()

    def leaveEvent(self, _e):
        self.pos = None
        self.update()

    def wheelEvent(self, e):
        v = e.angleDelta().y() or e.angleDelta().x()
        f = 1.15 if v > 0 else 1 / 1.15
        x, y = self._doc(e.position())
        self.zoom = min(16.0, max(0.02, self.zoom * f))
        self.ox, self.oy, self.fit = e.position().x() - x * self.zoom, e.position().y() - y * self.zoom, False
        self.update()

    def do_undo(self):
        if self.undo:
            self.mesh.d, self.mesh.frozen = self.undo.pop()
            self._render()

    def reset(self):
        self.undo.append((self.mesh.d.copy(), self.mesh.frozen.copy()))
        self.mesh.d[:] = 0
        self.mesh.frozen[:] = 0
        self._render()


class LiquifyDialog(QDialog):
    def __init__(self, src, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Liquify")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)
        self.src = cv2.cvtColor(src, cv2.COLOR_RGBA2mRGBA)
        self.tool = "push"
        lay = QHBoxLayout(self)
        self.view = LiqView(self, self.src, None)
        lay.addWidget(self.view, 1)
        side = QVBoxLayout()
        lay.addLayout(side)
        self.group = QButtonGroup(self)
        self.btn = {}
        for k, n, _sc in TOOLS:
            b = QPushButton(n)
            b.setCheckable(True)
            b.setStyleSheet("text-align:left; padding:5px 8px;")
            b.clicked.connect(lambda _=False, kk=k: self.set_tool(kk))
            self.group.addButton(b)
            self.btn[k] = b
            side.addWidget(b)
        self.btn["push"].setChecked(True)
        m = max(src.shape[:2])
        self.form = ParamForm("", params=[("size", "Cỡ cọ (px)", 4, max(200, int(m)), max(20, int(m * 0.12))),
                                          ("pressure", "Lực (%)", 1, 100, 60)])
        self.form.setMinimumWidth(270)
        side.addWidget(self.form)
        r = QHBoxLayout()
        for n, fn in (("Undo", self.view.do_undo), ("Đặt lại", self.view.reset), ("Vừa khung", self.view.fit_view)):
            b = QPushButton(n)
            b.clicked.connect(fn)
            r.addWidget(b)
        side.addLayout(r)
        note = QLabel("[ ] đổi cỡ cọ · lăn chuột để zoom · Ctrl+Z lùi một nét")
        note.setWordWrap(True)
        note.setObjectName("dim")
        side.addWidget(note)
        side.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        for b in bb.buttons():
            b.setAutoDefault(False)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        side.addWidget(bb)

    def set_tool(self, k):
        self.tool = k
        self.btn[k].setChecked(True)
        self.view.setCursor(Qt.OpenHandCursor if k == "hand" else Qt.BlankCursor)

    def keyPressEvent(self, e):
        t = e.text().upper()
        if e.key() == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            self.view.do_undo()
        elif e.key() in (Qt.Key_BracketLeft, Qt.Key_BracketRight):
            v = self.form.values()["size"]
            self.form.set_values({"size": v * (1.12 if e.key() == Qt.Key_BracketRight else 0.89) + (1 if e.key() == Qt.Key_BracketRight else -1)})
            self.view.update()
        elif t and any(t == s for _k, _n, s in TOOLS):
            self.set_tool(next(k for k, _n, s in TOOLS if s == t))
        else:
            super().keyPressEvent(e)

    def changed(self):
        return bool(np.abs(self.view.mesh.d).max() > 0.01)

    def result_rgba(self):
        return cv2.cvtColor(self.view.mesh.warp(self.src), cv2.COLOR_mRGBA2RGBA)


__all__ = ["LiquifyDialog", "Mesh"]
