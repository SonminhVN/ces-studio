"""Thanh thao tác nhanh nổi dưới canvas (kiểu Contextual Task Bar), bảng chỉnh màu nhanh, thanh Blend If."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider, QSpinBox,
                               QVBoxLayout, QWidget)

from autoedit.design import compose as cp
from autoedit.ui.common import theme
from autoedit.ui.edit.controls import PS_CSS, IconButton

BAR_CSS = "#psTaskBar { background:#323232; border:1px solid #626262; border-radius:10px; }"

# chế độ -> [(action, chữ, biểu tượng, gợi ý)]: có chữ thì nút có viền, không chữ thì chỉ biểu tượng
MODES = {
    "image": [
        ("remove_bg", "Xoá nền", "remove_bg", "Tách nhanh người / chủ thể khỏi nền (một bấm, dùng mẫu hiệu ứng mặc định)"),
        ("subject_module", "Tách người…", "people", "Mở module Tách người: chọn người, chỉnh mép, hiệu ứng nổi bật"),
        ("adjust_colors", "Chỉnh màu", "adjust", "Chỉnh màu nhanh cho lớp này (không phá huỷ, chỉnh lại được)"),
        ("select_subject", "", "person", "Chọn chủ thể (tạo vùng chọn quanh người)"),
        ("mask", "", "add_mask", "Thêm mask (theo vùng chọn nếu có)"),
        ("transform", "", "transform", "Free Transform (Ctrl+T)"),
        ("style", "", "fx", "Layer Style: viền, bóng, phát sáng…"),
        ("more", "", "more", "Các thao tác khác cho lớp"),
    ],
    "selection": [
        ("sel_invert", "Đảo vùng chọn", "invert", "Đảo vùng chọn (Ctrl+Shift+I)"),
        ("sel_mask", "Tạo mask", "add_mask", "Mask cho lớp đang chọn từ vùng chọn"),
        ("sel_layer", "Lớp từ vùng chọn", "dup", "Copy vùng chọn thành lớp mới (Ctrl+J)"),
        ("sel_fill", "", "bucket", "Tô màu chính vào vùng chọn"),
        ("sel_feather", "", "feather", "Feather (làm mềm mép vùng chọn)"),
        ("sel_clear", "", "close", "Bỏ chọn (Ctrl+D)"),
        ("more", "", "more", "Các thao tác khác"),
    ],
}


class TaskBar(QFrame):
    """Thanh nổi ở đáy canvas, nội dung theo ngữ cảnh (lớp ảnh / có vùng chọn). Kéo ở tay nắm ⋮⋮ để dời."""
    action = Signal(str)
    moreMenu = Signal(object)          # QMenu: module thêm mục cho nút "Thêm"

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("psTaskBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(BAR_CSS)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(5, 4, 6, 4)
        self.lay.setSpacing(4)
        self.mode = None
        self.off = QPoint(0, 0)
        self._drag = None
        self.enabled_by_user = True
        parent.installEventFilter(self)
        self.hide()

    # --- nội dung
    def set_mode(self, mode):
        if not self.enabled_by_user:
            mode = None
        if mode == self.mode:
            if mode is not None:
                self.reposition()
            return
        self.mode = mode
        while self.lay.count():
            it = self.lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        if mode is None:
            self.hide()
            return
        self.grip = QLabel()
        self.grip.setPixmap(theme.icon("grip", 16, "#8a8a8a").pixmap(16, 16))
        self.grip.setCursor(Qt.SizeAllCursor)
        self.grip.setToolTip("Kéo để dời thanh · bấm đúp để về giữa")
        self.lay.addWidget(self.grip)
        for key, text, icon, tip in MODES[mode]:
            b = IconButton(icon, tip, text=text, size=17, box=(29, 26), boxed=bool(text))
            b.setProperty("key", key)
            b.clicked.connect((lambda _=False, bb=b: self._more(bb)) if key == "more" else
                              (lambda _=False, k=key: self.action.emit(k)))
            self.lay.addWidget(b)
            b.show()                   # nút thêm vào thanh đang hiện: phải hiện ngay thì thanh mới tính đúng bề rộng
        self.grip.show()
        self.show()
        self.raise_()
        self.reposition()

    def button(self, key):
        for i in range(self.lay.count()):
            w = self.lay.itemAt(i).widget()
            if w is not None and w.property("key") == key:
                return w
        return None

    def _more(self, b):
        m = QMenu(self)
        self.moreMenu.emit(m)
        m.addSeparator()
        m.addAction("Ẩn thanh thao tác nhanh", lambda: self.action.emit("hide_bar"))
        m.exec(b.mapToGlobal(QPoint(0, b.height() + 2)))

    # --- vị trí
    def reposition(self):
        p = self.parentWidget()
        if p is None:
            return
        self.adjustSize()
        x = (p.width() - self.width()) // 2 + self.off.x()
        y = p.height() - self.height() - 16 + self.off.y()
        x = max(4, min(p.width() - self.width() - 4, x))
        y = max(4, min(p.height() - self.height() - 4, y))
        self.move(x, y)

    def eventFilter(self, obj, e):
        if obj is self.parentWidget() and e.type() == QEvent.Resize and self.isVisible():
            self.reposition()
        return False

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.childAt(e.position().toPoint()) in (getattr(self, "grip", None), None):
            self._drag = (e.globalPosition().toPoint(), QPoint(self.off))
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            g0, o0 = self._drag
            self.off = o0 + (e.globalPosition().toPoint() - g0)
            self.reposition()
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag = None
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.off = QPoint(0, 0)
        self.reposition()


class ColorAdjPopup(QFrame):
    """Bảng chỉnh màu nhanh (popup). changed(dict) khi kéo; finished(dict hoặc None khi huỷ) khi đóng."""
    changed = Signal(dict)
    finished = Signal(object)

    def __init__(self, values, title="Chỉnh màu", parent=None):
        super().__init__(parent, Qt.Popup)
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS + "#psRoot { border:1px solid #5a5a5a; }")
        self.orig = dict(values or {})
        self.v = dict(self.orig)
        self._done = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        t = QLabel(f"<b>{title}</b>")
        lay.addWidget(t)
        g = QGridLayout()
        g.setHorizontalSpacing(8)
        self.sl = {}
        self.sp = {}
        for r, (k, name, lo, hi) in enumerate(cp.COLOR_ADJ):
            g.addWidget(QLabel(name), r, 0)
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setValue(int(self.v.get(k, 0) or 0))
            s.setFixedWidth(170)
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(s.value())
            sp.setFixedWidth(58)
            s.valueChanged.connect(sp.setValue)
            sp.valueChanged.connect(s.setValue)
            sp.valueChanged.connect(lambda val, kk=k: self._set(kk, val))
            self.sl[k], self.sp[k] = s, sp
            g.addWidget(s, r, 1)
            g.addWidget(sp, r, 2)
        lay.addLayout(g)
        row = QHBoxLayout()
        for txt, fn in (("Tự động nổi bật", self._auto), ("Đặt lại", self._reset)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        ok = QPushButton("Xong")
        ok.clicked.connect(self._ok)
        cancel = QPushButton("Huỷ")
        cancel.clicked.connect(self._cancel)
        row.addWidget(ok)
        row.addWidget(cancel)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(40)
        self.timer.timeout.connect(lambda: self.changed.emit(dict(self.v)))

    def _set(self, k, val):
        self.v[k] = val
        self.timer.start()

    def set_values(self, d):
        for k, *_ in cp.COLOR_ADJ:
            self.sp[k].setValue(int(d.get(k, 0) or 0))

    def _auto(self):
        # "nổi bật": sáng hơn chút, tương phản + bão hoà nhẹ, vùng tối mở ra
        self.set_values({"exposure": 6, "contrast": 14, "shadows": 18, "highlights": -6, "vibrance": 22,
                         "saturation": 6})

    def _reset(self):
        self.set_values({})

    def _ok(self):
        self._done = True
        self.timer.stop()
        self.finished.emit({k: v for k, v in self.v.items() if v})
        self.close()

    def _cancel(self):
        self._done = True
        self.timer.stop()
        self.finished.emit(None)
        self.close()

    def closeEvent(self, e):
        if not self._done:           # bấm ra ngoài: giữ thay đổi (như Photoshop)
            self._done = True
            self.timer.stop()
            self.finished.emit({k: v for k, v in self.v.items() if v})
        super().closeEvent(e)


class BlendIfBar(QWidget):
    """Thanh trượt Blend If: 4 giá trị [đen0, đen1, trắng0, trắng1]. Alt + kéo để tách đôi tam giác."""
    changed = Signal(list)

    def __init__(self, values=None, parent=None):
        super().__init__(parent)
        self.v = list(values or [0, 0, 255, 255])
        self.setMinimumSize(260, 40)
        self.setMouseTracking(True)
        self._grab = None

    def values(self):
        return list(self.v)

    def set_values(self, v):
        self.v = list(v)
        self.update()

    def _x(self, val):
        return 8 + (self.width() - 16) * val / 255.0

    def _val(self, x):
        return int(round(max(0, min(255, (x - 8) / max(1, self.width() - 16) * 255))))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(8, 4, self.width() - 16, 14)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor(0, 0, 0))
        g.setColorAt(1, QColor(255, 255, 255))
        p.fillRect(r, g)
        p.setPen(QPen(QColor("#1e1e1e")))
        p.drawRect(r)
        for i, val in enumerate(self.v):
            x = self._x(val)
            tri = QPolygonF([QPointF(x, 20), QPointF(x - 6, 30), QPointF(x + 6, 30)])
            p.setBrush(QColor("#111") if i < 2 else QColor("#f2f2f2"))
            p.setPen(QPen(QColor("#cfcfcf") if i < 2 else QColor("#333")))
            p.drawPolygon(tri)
        p.setPen(QColor("#bbb"))
        b = f"{self.v[0]}" if self.v[0] == self.v[1] else f"{self.v[0]}/{self.v[1]}"
        w = f"{self.v[3]}" if self.v[2] == self.v[3] else f"{self.v[2]}/{self.v[3]}"
        p.drawText(QRectF(8, 30, self.width() - 16, 12), Qt.AlignLeft | Qt.AlignVCenter, b)
        p.drawText(QRectF(8, 30, self.width() - 16, 12), Qt.AlignRight | Qt.AlignVCenter, w)

    def mousePressEvent(self, e):
        x = e.position().x()
        d = [abs(self._x(v) - x) for v in self.v]
        i = min(range(4), key=lambda k: (d[k], 0 if k in (1, 2) else 1))
        alt = bool(e.modifiers() & Qt.AltModifier)
        pair = (0, 1) if i < 2 else (2, 3)
        joined = self.v[pair[0]] == self.v[pair[1]]
        self._grab = (i,) if (alt or not joined) else pair
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self._grab is None:
            return
        val = self._val(e.position().x())
        for i in self._grab:
            self.v[i] = val
        self.v[0] = min(self.v[0], self.v[1])
        self.v[3] = max(self.v[2], self.v[3])
        if self.v[1] > self.v[2]:            # đen không vượt trắng
            if self._grab[0] < 2:
                self.v[1] = self.v[2]
                self.v[0] = min(self.v[0], self.v[1])
            else:
                self.v[2] = self.v[1]
                self.v[3] = max(self.v[2], self.v[3])
        self.update()
        self.changed.emit(list(self.v))

    def mouseReleaseEvent(self, _e):
        self._grab = None


__all__ = ["TaskBar", "ColorAdjPopup", "BlendIfBar"]
