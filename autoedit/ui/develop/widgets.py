"""Widget giao diện tối kiểu Lightroom Classic (Develop): thanh kéo, panel thu gọn có công tắc, histogram
kéo được, đường cong Parametric / Point, bánh xe màu (Color Grading), công tắc nhỏ."""
from __future__ import annotations

import math
import re

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QLineEdit, QMenu, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from autoedit.engine import develop as dv
from autoedit.ui.common import theme
from autoedit.ui.common.wrap import low_screen
from autoedit.ui.develop.glide import glide

# ------------------------------------------------------------------ giao diện tối (xám-đen như LrC)

DEV_CSS = theme.dev_css()


GRADIENTS = {
    "temp": ("#3d6fd1", "#d8c03c"), "tint": ("#3cae47", "#c23cc2"),
    "exposure": ("#111", "#eee"), "whites": ("#555", "#fff"), "blacks": ("#000", "#777"),
    "vibrance": ("#777", "#e040a0"), "saturation": ("#777", "#e04040"),
}
HUE_RAINBOW = ("stop:0 #ff3030, stop:0.17 #ffff30, stop:0.33 #30ff30, stop:0.5 #30ffff, "
               "stop:0.67 #3030ff, stop:0.83 #ff30ff, stop:1 #ff3030")


def grad(a, b):
    return f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {a}, stop:1 {b})"


def hue_grad():
    return f"qlineargradient(x1:0, y1:0, x2:1, y2:0, {HUE_RAINBOW})"


# ------------------------------------------------------------------ thanh kéo

_STOP = re.compile(r"stop:\s*([\d.]+)\s+(#[0-9a-fA-F]{3,8}|[a-z]+)")


def _parse_groove(spec):
    """'#5e5e5e' hoặc chuỗi qlineargradient(...) -> danh sách (vị trí, QColor)."""
    spec = (spec or "").strip()
    stops = [(float(a), QColor(b)) for a, b in _STOP.findall(spec)]
    if stops:
        return stops
    return [(0.0, QColor(spec or "#5a5a5a"))]


class _Slider(QSlider):
    """Thanh kéo vẽ tay: rãnh mảnh (có dải màu nếu cần), núm tròn đủ to để bấm trúng. Cả chiều cao của dòng đều kéo được.
    Bấm trúng núm thì núm không nhảy; bấm chỗ khác trên rãnh thì núm tới đó và kéo tiếp được ngay. Giữ Shift: kéo chậm, chính xác."""
    reset = Signal()
    key = Signal(int, bool)       # phím mũi tên: hướng, bước lớn?
    ends = Signal(bool)           # Home (False) / End (True)
    wheel = Signal(float)         # số nấc con lăn
    PAD = 8                   # chừa hai đầu cho nửa núm
    KNOB, KNOB_BIG = 5.5, 6.5     # bán kính núm: thường, khi rê chuột / đang kéo
    GRAB = 10                 # bấm cách tâm núm trong khoảng này là nắm đúng núm
    FINE = 0.2                # tốc độ kéo khi giữ Shift
    flat = False              # kiểu của tab Culling: phần đã kéo tô màu nhấn

    def __init__(self, *a):
        super().__init__(*a)
        self.stops = _parse_groove(None)
        self.colored = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._hover = False
        self._from = (0.0, 0.0)              # đang kéo: (vị trí chuột lần trước, vị trí núm chưa làm tròn)

    def set_groove(self, spec):
        self.stops = _parse_groove(spec)
        self.colored = bool(spec)
        self.update()

    def sizeHint(self):
        return QSize(120, 16)

    def minimumSizeHint(self):
        return QSize(40, 16)

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    # ------------------------------------------------------------ vị trí <-> giá trị
    def _x(self, v):
        lo, hi = self.minimum(), self.maximum()
        t = 0.0 if hi == lo else (v - lo) / (hi - lo)
        return self.PAD + t * (self.width() - 2 * self.PAD)

    def _val(self, x):
        lo, hi = self.minimum(), self.maximum()
        t = (x - self.PAD) / max(self.width() - 2 * self.PAD, 1)
        return int(round(lo + min(max(t, 0.0), 1.0) * (hi - lo)))

    # ------------------------------------------------------------ kéo
    def grab(self, mouse_x, knob_x):
        """Bắt đầu kéo (từ rãnh, hoặc từ tên thanh: SliderRow)."""
        glide().settle()                       # đang lướt vì phím hay con lăn thì chốt trước
        self._from = (mouse_x, knob_x)
        self.setSliderDown(True)
        self.setValue(self._val(knob_x))
        self.update()

    def drag(self, mouse_x, fine):
        last, knob = self._from
        knob += (mouse_x - last) * (self.FINE if fine else 1)
        self._from = (mouse_x, knob)
        self.setValue(self._val(knob))

    def drop(self):
        self.setSliderDown(False)            # phát sliderReleased
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        x, knob = e.position().x(), self._x(self.value())
        self.grab(x, knob if abs(x - knob) <= self.GRAB else x)

    def mouseMoveEvent(self, e):
        if self.isSliderDown():
            self.drag(e.position().x(), bool(e.modifiers() & Qt.ShiftModifier))
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.isSliderDown():
            self.drop()
        else:
            super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.reset.emit()

    def wheelEvent(self, e):
        d = e.angleDelta().y() or e.angleDelta().x()
        if d and self.underMouse():     # như LrC: rê chuột lên thanh rồi lăn chuột để chỉnh
            self.wheel.emit(d / 120)
            e.accept()
        else:
            e.ignore()

    # ------------------------------------------------------------ bàn phím
    KEYS = {Qt.Key_Left: (-1, False), Qt.Key_Down: (-1, False), Qt.Key_PageDown: (-1, True),
            Qt.Key_Right: (1, False), Qt.Key_Up: (1, False), Qt.Key_PageUp: (1, True)}

    def keyPressEvent(self, e):
        k = e.key()
        if k in self.KEYS:
            sign, big = self.KEYS[k]
            self.key.emit(sign, big or bool(e.modifiers() & Qt.ShiftModifier))
        elif k in (Qt.Key_Home, Qt.Key_End):
            self.ends.emit(k == Qt.Key_End)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.update()

    # ------------------------------------------------------------ vẽ
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        x0, x1, x, y = float(self.PAD), float(self.width() - self.PAD), self._x(self.value()), self.height() / 2
        track = QRectF(x0, y - 1.5, x1 - x0, 3)
        two_way = self.minimum() < 0 < self.maximum()
        p.setBrush(self._rainbow(track) if self.colored else QColor("#4c4c4c" if self.isEnabled() else "#363636"))
        p.drawRoundedRect(track, 1.5, 1.5)
        if self.isEnabled() and not self.colored:          # phần đã kéo, tính từ số 0
            zero = self._x(0) if two_way else x0
            p.setBrush(QColor(theme.ACCENT if self.flat else "#a2a2a2"))
            p.drawRoundedRect(QRectF(min(zero, x), y - 1.5, abs(x - zero), 3), 1.5, 1.5)
        if two_way:                                        # vạch số 0
            p.setBrush(QColor(255, 255, 255, 60))
            p.drawRect(QRectF(self._x(0) - .5, y - 5, 1, 10))
        self._knob(p, x, y)

    def _rainbow(self, track):
        g = QLinearGradient(track.left(), 0, track.right(), 0)
        for pos, color in self.stops:
            g.setColorAt(pos, color.darker(112) if self.isEnabled() else QColor.fromHsvF(0, 0, color.valueF() * .5))
        return QBrush(g)

    def _knob(self, p, x, y):
        active = self._hover or self.isSliderDown()
        r = self.KNOB_BIG if active and self.isEnabled() else self.KNOB
        if self.hasFocus() and self.isEnabled():           # thanh đang nhận phím mũi tên
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QPointF(x, y), r + 1.6, r + 1.6)
        p.setPen(QPen(QColor(0, 0, 0, 150), 1))
        p.setBrush(QColor("#5a5a5a" if not self.isEnabled() else "#ffffff" if active else "#d2d2d2"))
        p.drawEllipse(QPointF(x, y), r, r)


class _Label(QLabel):
    """Tên thanh: nhấp đúp để về mặc định, kéo ngang trên tên cũng là kéo thanh."""
    reset = Signal()

    def __init__(self, text, slider):
        super().__init__(text)
        self.sl, self._at = slider, None
        self.setCursor(Qt.SizeHorCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.sl.isEnabled():
            self._at = e.position().x()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._at is not None and not self.sl.isSliderDown() and abs(x - self._at) > 2:
            self.sl.grab(self._at, self.sl._x(self.sl.value()))
        if self.sl.isSliderDown():
            self.sl.drag(x, bool(e.modifiers() & Qt.ShiftModifier))

    def mouseReleaseEvent(self, e):
        self._at = None
        if self.sl.isSliderDown():
            self.sl.drop()

    def mouseDoubleClickEvent(self, e):
        self.reset.emit()


class _Number(QLineEdit):
    """Ô số bên phải thanh: gõ số, hoặc mũi tên lên / xuống để tăng giảm."""
    key = Signal(int, bool)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.key.emit(1 if e.key() == Qt.Key_Up else -1, bool(e.modifiers() & Qt.ShiftModifier))
        else:
            super().keyPressEvent(e)


class SliderRow(QWidget):
    """Một dòng: nhãn | thanh kéo | giá trị. Nhấp đúp nhãn hoặc thanh để về mặc định; lăn chuột khi rê lên thanh.
    Bấm vào thanh rồi dùng phím mũi tên: từng nấc nhỏ, giữ Shift là nấc lớn, giữ phím thì chạy liên tục (glide.py)."""
    changed = Signal(str, object, bool)      # key, value, đang kéo?
    HEIGHTS = {"roomy": 25, "compact": 19}   # chiều cao dòng (Cài đặt > Giao diện): thoáng cho dễ bấm, gọn để thấy nhiều thanh
    height_now = HEIGHTS["roomy"]

    def __init__(self, key, label, lo, hi, step=1.0, decimals=0, groove=None, default=None, label_w=88):
        super().__init__()
        self.key, self.lo, self.hi, self.step, self.dec = key, lo, hi, step, decimals
        self.default = dv.DEFAULTS.get(key, 0.0) if default is None else default
        if self.default is None:
            self.default = 0.0
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(4)
        self.setFixedHeight(self.height_now)
        self.sl = _Slider(Qt.Horizontal)
        self.lab = _Label(label, self.sl)
        self.lab.setFixedWidth(label_w)
        self.lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lab.setStyleSheet("color:#bdbdbd;background:transparent")
        self.lab.setToolTip("Kéo ngang để chỉnh · nhấp đúp để về mặc định")
        self.sl.setRange(int(round(lo / step)), int(round(hi / step)))
        self.sl.setFocusPolicy(Qt.ClickFocus)
        n = max(1, (hi - lo) / 200 / step)                 # nấc của phím mũi tên: 1 hoặc 5 ở hàng gần 1/200 thanh; Shift: gấp 10
        ten = 10 ** math.floor(math.log10(n) + 1e-9)
        self.small = (5 if n / ten >= 5 - 1e-9 else 1) * ten * step
        self.sl.set_groove(groove)
        self.ed = _Number()
        self.ed.setFixedWidth(44)
        self.ed.setAlignment(Qt.AlignRight)
        self.ed.setStyleSheet("QLineEdit{background:transparent;border:1px solid transparent;border-radius:2px;color:#d8d8d8;"
                              "padding:0 2px}QLineEdit:hover{border-color:#3e3e3e}"
                              "QLineEdit:focus{background:#1b1b1b;border-color:#5a5a5a;color:#fff}")
        lay.addWidget(self.lab)
        lay.addWidget(self.sl, 1)
        lay.addWidget(self.ed)
        self.sl.valueChanged.connect(self._on_slider)
        self.sl.sliderReleased.connect(lambda: self.changed.emit(self.key, self.value(), False))
        self.sl.reset.connect(self.reset)
        self.lab.reset.connect(self.reset)
        self.ed.editingFinished.connect(self._on_edit)
        self.sl.key.connect(self.nudge)
        self.ed.key.connect(self._nudge_typed)
        self.sl.ends.connect(lambda end: glide().jump(self, self.hi if end else self.lo))
        self.sl.wheel.connect(lambda n: glide().move(self, 3 * n * self.small))
        self.set_value(self.default)

    @classmethod
    def set_density(cls, density, root):
        """Đổi chiều cao dòng cho các thanh sẽ dựng và mọi thanh đang có trong `root`."""
        cls.height_now = cls.HEIGHTS.get(density, cls.HEIGHTS["roomy"])
        for row in root.findChildren(cls):
            if not row.sl.flat:
                row.setFixedHeight(cls.height_now)

    def make_flat(self):
        """Kiểu của tab Culling: dòng luôn gọn (bảng phải hiện hết không cần cuộn), phần đã kéo tô màu nhấn."""
        self.sl.flat = True
        self.setFixedHeight(self.HEIGHTS["compact"])

    # ------------------------------------------------------------ bàn phím
    def nudge(self, sign, big=False, size=None, start=None):
        """Nhấn một phím tăng / giảm. size: cỡ nấc (mặc định theo độ dài của thanh)."""
        if self.isEnabled():
            glide().press(self, sign, size or self.small * (10 if big else 1), big, start)

    def _nudge_typed(self, sign, big):
        old = self.value()
        if glide().row is not self:
            self._read()                    # số vừa gõ mà chưa Enter
        self.nudge(sign, big, start=old)

    def has_keyboard(self):
        return self.sl.hasFocus() or self.ed.hasFocus()

    def snap(self, v):
        """Giá trị gần v nhất mà thanh chứa được."""
        v = round(v / self.step) * self.step
        return round(v, self.dec) if self.dec else float(round(v))

    def value(self):
        v = self.sl.value() * self.step
        return round(v, self.dec) if self.dec else float(round(v))

    def _fmt(self, v):
        if self.dec:
            return f"{v:+.{self.dec}f}" if self.lo < 0 else f"{v:.{self.dec}f}"
        return f"{v:+.0f}" if (self.lo < 0 and v) else f"{v:.0f}"

    def set_value(self, v):
        v = self.default if v is None else v
        self.sl.blockSignals(True)
        self.sl.setValue(int(round(float(v) / self.step)))
        self.sl.blockSignals(False)
        self.ed.setText(self._fmt(float(v)))

    def _on_slider(self, _):
        v = self.value()
        self.ed.setText(self._fmt(v))
        self.changed.emit(self.key, v, self.sl.isSliderDown())

    def _read(self):
        """Đưa số trong ô vào thanh."""
        try:
            v = float(self.ed.text().replace(",", "."))
        except ValueError:
            v = self.value()
        self.set_value(min(max(v, self.lo), self.hi))

    def _on_edit(self):
        if glide().row is self:               # vừa tăng giảm bằng mũi tên: chốt lượt đó là đủ
            return glide().settle()
        self._read()
        self.changed.emit(self.key, self.value(), False)

    def reset(self):
        glide().settle(self)
        self.set_value(self.default)
        self.changed.emit(self.key, self.default, False)


# ------------------------------------------------------------------ công tắc nhỏ đầu panel

class Switch(QAbstractButton):
    def __init__(self, tip=""):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip or "Bật / tắt tác dụng của panel này")
        self.setFixedSize(26, 14)

    def sizeHint(self):
        return QSize(26, 14)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        r = QRectF(1.5, 2, self.width() - 3, self.height() - 4)
        p.setPen(QPen(QColor("#151515"), 1))
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, QColor("#9a9a9a" if on else "#2a2a2a"))
        g.setColorAt(1, QColor("#7e7e7e" if on else "#363636"))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() + 1
        x = r.right() - d + 0.5 if on else r.left() - 0.5
        k = QRectF(x, r.top() - 0.5, d, d)
        p.setPen(QPen(QColor("#1a1a1a"), 0.8))
        kg = QLinearGradient(0, k.top(), 0, k.bottom())
        kg.setColorAt(0, QColor("#f4f4f4" if on else "#8a8a8a"))
        kg.setColorAt(1, QColor("#cfcfcf" if on else "#666666"))
        p.setBrush(QBrush(kg))
        p.drawEllipse(k)


# ------------------------------------------------------------------ panel thu gọn kiểu LrC

class _Header(QWidget):
    clicked = Signal()
    menu = Signal(object)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        elif e.button() == Qt.RightButton:
            self.menu.emit(e.globalPosition().toPoint())


class Panel(QWidget):
    """Panel bên phải: tiêu đề + tam giác + (tuỳ chọn) công tắc. Nhấp tiêu đề để mở/đóng, chuột phải: Solo mode."""
    expandedChanged = Signal(bool)

    def __init__(self, title, key="", switch=False, expanded=True, manager=None):
        super().__init__()
        self.key, self.manager = key, manager
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.head = _Header()
        self.head.setAttribute(Qt.WA_StyledBackground, True)
        self.head.setObjectName("panelHead")
        self.head.setStyleSheet("#panelHead{background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #323232, "
                                "stop:1 #2b2b2b);border-top:1px solid #3a3a3a;border-bottom:1px solid #181818}"
                                "#panelHead:hover{background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #373737, "
                                "stop:1 #2f2f2f)}")
        self.head.setCursor(Qt.PointingHandCursor)
        hl = QHBoxLayout(self.head)
        hl.setContentsMargins(10, 6, 10, 6)
        hl.setSpacing(6)
        self.switch = Switch() if switch else None
        if self.switch:
            hl.addWidget(self.switch)
        self.title = QLabel(title)
        f = QFont()
        f.setPointSizeF(f.pointSizeF() + 1.0)
        f.setLetterSpacing(QFont.PercentageSpacing, 102)
        self.title.setFont(f)
        self.title.setStyleSheet("color:#d4d4d4;background:transparent;border:none")
        hl.addWidget(self.title, 1, Qt.AlignRight)
        self.tri = QLabel()
        self.tri.setStyleSheet("background:transparent;border:none")
        self.tri.setFixedSize(10, 10)
        hl.addWidget(self.tri)
        self.extra = QHBoxLayout()
        hl.insertLayout(1 if self.switch else 0, self.extra)
        self.body = QWidget()
        self.body.setAttribute(Qt.WA_StyledBackground, True)
        self.body.setObjectName("panelBody")
        self.body.setStyleSheet("#panelBody{background:#282828;border-bottom:1px solid #1c1c1c}")
        self.bl = QVBoxLayout(self.body)
        self.bl.setContentsMargins(6, 8, 6, 12)
        self.bl.setSpacing(3)
        lay.addWidget(self.head)
        lay.addWidget(self.body)
        self.head.clicked.connect(lambda: self.set_expanded(not self.expanded))
        self.head.menu.connect(self._menu)
        self.expanded = None
        self.set_expanded(expanded, notify=False)
        if manager is not None:
            manager.append(self)

    def set_expanded(self, on, notify=True):
        on = bool(on)
        if on == self.expanded:
            return
        self.expanded = on
        self.body.setVisible(on)
        self.tri.setPixmap(theme.triangle_pixmap(on))
        if notify:
            if on and self.manager is not None and getattr(self.manager, "solo", False):
                for p in self.manager:
                    if p is not self:
                        p.set_expanded(False, notify=False)
            self.expandedChanged.emit(on)

    def _menu(self, pos):
        m = QMenu(self)
        mg = self.manager
        if mg is not None:
            a = m.addAction("Solo Mode (mở panel này thì đóng các panel khác)")
            a.setCheckable(True)
            a.setChecked(getattr(mg, "solo", False))
            a.toggled.connect(lambda on: setattr(mg, "solo", on))
            m.addSeparator()
            m.addAction("Mở tất cả").triggered.connect(lambda: [p.set_expanded(True, False) for p in mg])
            m.addAction("Đóng tất cả").triggered.connect(lambda: [p.set_expanded(False, False) for p in mg])
        m.exec(pos)

    def add(self, w):
        self.bl.addWidget(w)
        return w

    def add_layout(self, lay):
        self.bl.addLayout(lay)
        return lay

    def caption(self, text, right=None):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 6, 6, 0)
        lab = QLabel(text)
        lab.setObjectName("cap")
        h.addWidget(lab)
        h.addStretch(1)
        if right is not None:
            h.addWidget(right)
        self.bl.addWidget(w)
        return w

    def gap(self, px=6):
        s = QWidget()
        s.setFixedHeight(px)
        self.bl.addWidget(s)


class PanelGroup(list):
    solo = False


# ------------------------------------------------------------------ histogram (kéo để chỉnh như LrC)

REGIONS = [("blacks", "Blacks", 0.0, 0.1), ("shadows", "Shadows", 0.1, 0.33), ("exposure", "Exposure", 0.33, 0.66),
           ("highlights", "Highlights", 0.66, 0.9), ("whites", "Whites", 0.9, 1.0)]


class HistogramWidget(QWidget):
    dragged = Signal(str, float, bool)      # key, giá trị mới, đang kéo?
    clipToggled = Signal(bool, bool)        # shadows, highlights

    def __init__(self):
        super().__init__()
        self.setFixedHeight(108 if low_screen() else 132)
        self.setMouseTracking(True)
        self.hist = self._pic = None
        self.info = ""
        self.exif = ""
        self.clip_lo = self.clip_hi = False
        self.clip_frac = (0.0, 0.0)
        self.hover = None
        self.values = {}
        self.probe = None
        self._drag = None

    def set_probe(self, rgb):
        """Màu điểm ảnh dưới con trỏ, hiện ở dòng chữ dưới histogram (phần trăm như LrC)."""
        if rgb != self.probe:
            self.probe = rgb
            self.update(QRect(0, self.height() - 20, self.width(), 20))

    def set_hist(self, hist, info="", clip=None):
        self.hist, self._pic = hist, None
        self.info = info
        if clip is not None:
            self.clip_frac = clip
        self.update()

    def _area(self):
        return QRectF(6, 18, self.width() - 12, self.height() - 40)

    def _region(self, x):
        a = self._area()
        t = (x - a.left()) / max(a.width(), 1)
        for k, name, lo, hi in REGIONS:
            if lo <= t < hi or (hi == 1.0 and t >= 1.0):
                return k, name, lo, hi
        return None

    def _tri(self, right):
        a = self._area()
        x = a.right() - 12 if right else a.left()
        return QRectF(x, 2, 12, 12)

    def mousePressEvent(self, e):
        pos = e.position()
        if self._tri(False).contains(pos):
            self.clip_lo = not self.clip_lo
            self.clipToggled.emit(self.clip_lo, self.clip_hi)
            self.update()
            return
        if self._tri(True).contains(pos):
            self.clip_hi = not self.clip_hi
            self.clipToggled.emit(self.clip_lo, self.clip_hi)
            self.update()
            return
        r = self._region(pos.x())
        if r and e.button() == Qt.LeftButton:
            self._drag = (r[0], pos.x(), float(self.values.get(r[0], 0.0)))

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._drag:
            k, x0, v0 = self._drag
            dx = (pos.x() - x0) / max(self._area().width(), 1)
            if k == "exposure":
                v = float(np.clip(v0 + dx * 5, -5, 5))
                v = round(v, 2)
            else:
                v = float(np.clip(round(v0 + dx * 200), -100, 100))
            self.values[k] = v
            self.dragged.emit(k, v, True)
            self.update()
            return
        r = self._region(pos.x()) if self._area().adjusted(0, -16, 0, 22).contains(pos) else None
        nh = r[0] if r else None
        if nh != self.hover:
            self.hover = nh
            self.setCursor(Qt.SizeHorCursor if nh else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            k = self._drag[0]
            self._drag = None
            self.dragged.emit(k, float(self.values.get(k, 0.0)), False)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def _bars(self, w, h):
        """Ba kênh màu cộng vào nhau, dựng thẳng thành ảnh: nhanh gấp nhiều lần vẽ 768 đoạn thẳng ở mỗi khung hình."""
        k = self.devicePixelRatioF()
        w, h = max(2, round(w * k)), max(2, round(h * k))
        if self._pic is None or self._pic[0] != (w, h):
            top = max(float(np.percentile(self.hist, 99.5)), 1e-6)
            at = np.linspace(0, len(self.hist[0]) - 1, w)
            tall = np.stack([np.interp(at, np.arange(len(c)), np.minimum(c / top, 1.0)) for c in self.hist]) * h
            cover = np.clip(tall[:, None, :] - np.arange(h - 1, -1, -1)[:, None], 0, 1).astype(np.float32)     # 0..1: mép mịn
            rgb = np.tensordot(cover, np.float32(((190, 40, 40), (40, 160, 40), (50, 80, 210))) * (210 / 255), (0, 0))
            px = np.full((h, w, 4), 255, np.uint8)
            px[..., :3] = np.minimum(rgb, 255)
            self._pic = (w, h), QImage(px.tobytes(), w, h, 4 * w, QImage.Format_RGBX8888).copy()
        return self._pic[1]

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#262626"))
        a = self._area()
        p.fillRect(a, QColor("#1a1a1a"))
        if self.hover:
            for k, name, lo, hi in REGIONS:
                if k == self.hover:
                    p.fillRect(QRectF(a.left() + lo * a.width(), a.top(), (hi - lo) * a.width(), a.height()),
                               QColor(255, 255, 255, 22))
        p.setPen(QPen(QColor("#2f2f2f"), 1))
        for i in (1, 2, 3):
            x = a.left() + a.width() * i / 4
            p.drawLine(QPointF(x, a.top()), QPointF(x, a.bottom()))
        if self.hist is not None:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            p.drawImage(a, self._bars(a.width(), a.height()))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setRenderHint(QPainter.Antialiasing, True)
        # tam giác báo cháy sáng / mất chi tiết vùng tối (bấm để bật hiển thị trên ảnh, phím J)
        for right, on, frac, col in ((False, self.clip_lo, self.clip_frac[0], "#4aa3ff"),
                                     (True, self.clip_hi, self.clip_frac[1], "#ff5050")):
            r = self._tri(right)
            path = QPainterPath()
            if right:
                path.moveTo(r.right(), r.top())
                path.lineTo(r.right(), r.bottom())
                path.lineTo(r.left(), r.top())
            else:
                path.moveTo(r.left(), r.top())
                path.lineTo(r.left(), r.bottom())
                path.lineTo(r.right(), r.top())
            path.closeSubpath()
            c = QColor(col) if frac > 0.0005 else QColor("#777")
            p.setPen(QPen(QColor("#ffffff") if on else QColor("#111"), 1.2 if on else 1))
            p.fillPath(path, c)
            p.drawPath(path)
        p.setPen(QColor("#a8a8a8"))
        if self.hover:
            for k, name, lo, hi in REGIONS:
                if k == self.hover:
                    v = self.values.get(k, 0.0)
                    txt = f"{name}   {v:+.2f}" if k == "exposure" else f"{name}   {v:+.0f}"
                    p.drawText(QRectF(0, self.height() - 20, self.width(), 18), Qt.AlignCenter, txt)
        elif self.probe is not None:
            w = self.width() / 3
            for i, (n, c) in enumerate((("R", "#ff8a80"), ("G", "#8fd694"), ("B", "#8ab4ff"))):
                p.setPen(QColor(c))
                p.drawText(QRectF(i * w, self.height() - 20, w, 18), Qt.AlignCenter, f"{n}  {self.probe[i] / 2.55:.1f} %")
        else:
            p.drawText(QRectF(6, self.height() - 20, self.width() - 12, 18), Qt.AlignCenter, self.exif or self.info)


# ------------------------------------------------------------------ đường cong

class CurveWidget(QWidget):
    """Point Curve (RGB / R / G / B): nhấp thêm điểm, kéo chỉnh, nhấp đúp / chuột phải vào điểm để xoá."""
    changed = Signal(str, object, bool)   # key, points, đang kéo?

    CH = {"curve_rgb": "#dddddd", "curve_r": "#ef5350", "curve_g": "#66bb6a", "curve_b": "#42a5f5"}

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(230)
        self.setMouseTracking(True)
        self.channel = "curve_rgb"
        self.curves = {k: [[0, 0], [255, 255]] for k in self.CH}
        self.hist = None
        self.drag = None
        self.hover = None
        self.readout = ""

    def set_curves(self, edit):
        for k in self.CH:
            pts = dv.get(edit, k)
            self.curves[k] = [list(p) for p in pts] if pts else [[0, 0], [255, 255]]
        self.update()

    def set_channel(self, ch):
        self.channel = ch
        self.update()

    def set_hist(self, hist):
        self.hist = hist
        self.update()

    def area(self):
        s = min(self.width() - 16, self.height() - 26)
        return QRectF((self.width() - s) / 2, 6, s, s)

    def to_w(self, x, y):
        a = self.area()
        return QPointF(a.left() + x / 255 * a.width(), a.bottom() - y / 255 * a.height())

    def to_c(self, pt):
        a = self.area()
        x = (pt.x() - a.left()) / a.width() * 255
        y = (a.bottom() - pt.y()) / a.height() * 255
        return min(max(x, 0), 255), min(max(y, 0), 255)

    def _near(self, pos):
        for i, (x, y) in enumerate(self.curves[self.channel]):
            w = self.to_w(x, y)
            if abs(w.x() - pos.x()) < 8 and abs(w.y() - pos.y()) < 8:
                return i
        return None

    def mousePressEvent(self, e):
        pts = self.curves[self.channel]
        i = self._near(e.position())
        if e.button() == Qt.RightButton:
            if i is not None and 0 < i < len(pts) - 1:
                pts.pop(i)
                self.changed.emit(self.channel, [list(p) for p in pts], False)
                self.update()
            return
        if i is None:
            if not self.area().contains(e.position()):
                return
            x, y = self.to_c(e.position())
            pts.append([round(x, 1), round(y, 1)])
            pts.sort(key=lambda p: p[0])
            i = next(j for j, p in enumerate(pts) if p[0] == round(x, 1))
        self.drag = i
        self.update()

    def mouseMoveEvent(self, e):
        x, y = self.to_c(e.position())
        self.readout = f"{x:.0f} / {y:.0f}" if self.area().contains(e.position()) else ""
        if self.drag is None:
            self.hover = self._near(e.position())
            self.update()
            return
        pts = self.curves[self.channel]
        i = self.drag
        if i == 0:
            x = min(x, pts[1][0] - 2)
        elif i == len(pts) - 1:
            x = max(x, pts[-2][0] + 2)
        else:
            x = min(max(x, pts[i - 1][0] + 2), pts[i + 1][0] - 2)
        pts[i] = [round(x, 1), round(y, 1)]
        self.changed.emit(self.channel, [list(p) for p in pts], True)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            self.changed.emit(self.channel, [list(p) for p in self.curves[self.channel]], False)

    def mouseDoubleClickEvent(self, e):
        i = self._near(e.position())
        pts = self.curves[self.channel]
        if i is not None and 0 < i < len(pts) - 1:
            pts.pop(i)
        elif i is None:
            self.curves[self.channel] = [[0, 0], [255, 255]]
        self.changed.emit(self.channel, [list(p) for p in self.curves[self.channel]], False)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#262626"))
        a = self.area()
        p.fillRect(a, QColor("#1b1b1b"))
        _draw_hist_bg(p, a, self.hist, {"curve_rgb": None, "curve_r": 0, "curve_g": 1, "curve_b": 2}[self.channel])
        _grid(p, a)
        lut = dv.monotone_curve(self.curves[self.channel])
        col = QColor(self.CH[self.channel])
        _draw_lut(p, a, lut, col)
        for i, (x, y) in enumerate(self.curves[self.channel]):
            w = self.to_w(x, y)
            p.setBrush(col if i in (self.drag, self.hover) else QColor("#1b1b1b"))
            p.setPen(QPen(col, 1.5))
            p.drawEllipse(w, 4.5, 4.5)
        p.setPen(QColor("#888"))
        p.drawText(QRectF(a.left(), a.bottom() + 2, a.width(), 16), Qt.AlignCenter, self.readout)


def _grid(p, a):
    p.setPen(QPen(QColor("#353535"), 1))
    for i in (1, 2, 3):
        p.drawLine(QPointF(a.left() + a.width() * i / 4, a.top()), QPointF(a.left() + a.width() * i / 4, a.bottom()))
        p.drawLine(QPointF(a.left(), a.top() + a.height() * i / 4), QPointF(a.right(), a.top() + a.height() * i / 4))
    p.setPen(QPen(QColor("#4a4a4a"), 1, Qt.DashLine))
    p.drawLine(a.bottomLeft(), a.topRight())


def _draw_hist_bg(p, a, hist, idx):
    if hist is None:
        return
    h = hist.mean(0) if idx is None else hist[idx]
    h = np.minimum(h / max(float(np.percentile(h, 99)), 1e-6), 1)
    path = QPainterPath(QPointF(a.left(), a.bottom()))
    for i in range(len(h)):
        path.lineTo(QPointF(a.left() + i / (len(h) - 1) * a.width(), a.bottom() - h[i] * a.height() * 0.9))
    path.lineTo(QPointF(a.right(), a.bottom()))
    p.fillPath(path, QColor(85, 85, 85, 160))


def _draw_lut(p, a, lut, col, width=1.8):
    p.setPen(QPen(col, width))
    path = QPainterPath()
    n = len(lut)
    for i in range(0, n, 16):
        pt = QPointF(a.left() + i / (n - 1) * a.width(), a.bottom() - float(lut[i]) * a.height())
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.lineTo(QPointF(a.right(), a.bottom() - float(lut[-1]) * a.height()))
    p.drawPath(path)


class ParamCurveWidget(QWidget):
    """Parametric curve: vẽ đường cong từ 4 vùng; kéo dọc trong ô để chỉnh vùng dưới con trỏ; 3 tay nắm chia vùng."""
    changed = Signal(str, float, bool)

    KEYS = ["pc_shadows", "pc_darks", "pc_lights", "pc_highlights"]
    NAMES = ["Shadows", "Darks", "Lights", "Highlights"]

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(250)
        self.setMouseTracking(True)
        self.edit = {}
        self.hist = None
        self.hover = None
        self._drag = None

    def set_edit(self, e):
        self.edit = dict(e or {})
        self.update()

    def set_hist(self, h):
        self.hist = h
        self.update()

    def area(self):
        s = min(self.width() - 16, self.height() - 44)
        return QRectF((self.width() - s) / 2, 6, s, s)

    def splits(self):
        return [dv.get(self.edit, k) / 100.0 for k in ("pc_split1", "pc_split2", "pc_split3")]

    def _zone(self, x01):
        s1, s2, s3 = self.splits()
        return 0 if x01 < s1 else 1 if x01 < s2 else 2 if x01 < s3 else 3

    def _handle_at(self, pos):
        a = self.area()
        if not (a.bottom() + 4 <= pos.y() <= a.bottom() + 20):
            return None
        for i, s in enumerate(self.splits()):
            if abs(a.left() + s * a.width() - pos.x()) < 7:
                return i
        return None

    def mousePressEvent(self, e):
        pos = e.position()
        a = self.area()
        hnd = self._handle_at(pos)
        if hnd is not None:
            self._drag = ("split", hnd)
            return
        if a.contains(pos):
            z = self._zone((pos.x() - a.left()) / a.width())
            self._drag = ("zone", z, pos.y(), float(dv.get(self.edit, self.KEYS[z])))

    def mouseMoveEvent(self, e):
        pos = e.position()
        a = self.area()
        if self._drag:
            if self._drag[0] == "split":
                i = self._drag[1]
                lo, hi = [(5, 45), (30, 70), (55, 95)][i]
                v = float(np.clip(round((pos.x() - a.left()) / a.width() * 100), lo, hi))
                key = ("pc_split1", "pc_split2", "pc_split3")[i]
                self.edit[key] = v
                self.changed.emit(key, v, True)
            else:
                _, z, y0, v0 = self._drag
                v = float(np.clip(round(v0 + (y0 - pos.y()) / a.height() * 250), -100, 100))
                self.edit[self.KEYS[z]] = v
                self.changed.emit(self.KEYS[z], v, True)
            self.update()
            return
        nh = self._zone((pos.x() - a.left()) / a.width()) if a.contains(pos) else None
        if nh != self.hover:
            self.hover = nh
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            if self._drag[0] == "split":
                key = ("pc_split1", "pc_split2", "pc_split3")[self._drag[1]]
            else:
                key = self.KEYS[self._drag[1]]
            self._drag = None
            self.changed.emit(key, float(dv.get(self.edit, key)), False)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#262626"))
        a = self.area()
        p.fillRect(a, QColor("#1b1b1b"))
        _draw_hist_bg(p, a, self.hist, None)
        s = [0.0] + self.splits() + [1.0]
        if self.hover is not None:   # vùng ảnh hưởng (như LrC tô xám vùng có thể kéo)
            z = self.hover
            lut0 = dv.parametric_lut({**self.edit, self.KEYS[z]: 100})
            lut1 = dv.parametric_lut({**self.edit, self.KEYS[z]: -100})
            if lut0 is not None and lut1 is not None:
                path = QPainterPath()
                n = len(lut0)
                for i in range(0, n, 16):
                    pt = QPointF(a.left() + i / (n - 1) * a.width(), a.bottom() - float(lut0[i]) * a.height())
                    path.moveTo(pt) if i == 0 else path.lineTo(pt)
                for i in range(n - 1, -1, -16):
                    path.lineTo(QPointF(a.left() + i / (n - 1) * a.width(), a.bottom() - float(lut1[i]) * a.height()))
                path.closeSubpath()
                p.fillPath(path, QColor(255, 255, 255, 30))
        _grid(p, a)
        lut = dv.parametric_lut(self.edit)
        _draw_lut(p, a, lut if lut is not None else np.linspace(0, 1, 4096), QColor("#dddddd"))
        # thanh chia vùng + tay nắm
        bar = QRectF(a.left(), a.bottom() + 6, a.width(), 8)
        for i in range(4):
            x0, x1 = a.left() + s[i] * a.width(), a.left() + s[i + 1] * a.width()
            g = 40 + i * 45
            p.fillRect(QRectF(x0, bar.top(), x1 - x0, bar.height()), QColor(g, g, g))
        p.setPen(QPen(QColor("#111"), 1))
        p.setBrush(QColor("#cfcfcf"))
        for v in self.splits():
            x = a.left() + v * a.width()
            tri = QPainterPath()
            tri.moveTo(x, bar.bottom() - 2)
            tri.lineTo(x - 5, bar.bottom() + 7)
            tri.lineTo(x + 5, bar.bottom() + 7)
            tri.closeSubpath()
            p.drawPath(tri)
        if self.hover is not None:
            p.setPen(QColor("#bbb"))
            p.drawText(QRectF(a.left(), a.top() + 4, a.width(), 16), Qt.AlignCenter,
                       f"{self.NAMES[self.hover]}  {dv.get(self.edit, self.KEYS[self.hover]):+.0f}")


# ------------------------------------------------------------------ bánh xe màu (Color Grading)

class ColorWheel(QWidget):
    changed = Signal(float, float, bool)      # hue (0..360), sat (0..100), đang kéo?

    def __init__(self, size=120):
        super().__init__()
        self.setFixedSize(size, size)
        self.h = 0.0
        self.s = 0.0
        self.setCursor(Qt.CrossCursor)
        self._drag = False

    def set_value(self, h, s):
        self.h, self.s = float(h), float(s)
        self.update()

    def _rad(self):
        return min(self.width(), self.height()) / 2 - 5

    def _from_pos(self, pos):
        c = QPointF(self.width() / 2, self.height() / 2)
        dx, dy = pos.x() - c.x(), c.y() - pos.y()
        r = min(math.hypot(dx, dy) / self._rad(), 1.0)
        h = (math.degrees(math.atan2(dy, dx))) % 360
        return round(h), round(r * 100)

    def mousePressEvent(self, e):
        self._drag = True
        self.h, self.s = self._from_pos(e.position())
        self.changed.emit(self.h, self.s, True)
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag:
            self.h, self.s = self._from_pos(e.position())
            self.changed.emit(self.h, self.s, True)
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.changed.emit(self.h, self.s, False)

    def mouseDoubleClickEvent(self, e):
        self.h, self.s = 0.0, 0.0
        self.changed.emit(0.0, 0.0, False)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self._rad()
        cg = QConicalGradient(c, 0)
        for i in range(13):
            col = QColor.fromHsvF((i / 12.0) % 1.0, 0.75, 0.85)
            cg.setColorAt(i / 12.0, col)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(cg))
        p.drawEllipse(c, r, r)
        rg = QRadialGradient(c, r)
        rg.setColorAt(0, QColor(150, 150, 150, 255))
        rg.setColorAt(1, QColor(150, 150, 150, 0))
        p.setBrush(QBrush(rg))
        p.drawEllipse(c, r, r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#111"), 1))
        p.drawEllipse(c, r, r)
        t = math.radians(self.h)
        pt = QPointF(c.x() + math.cos(t) * r * self.s / 100, c.y() - math.sin(t) * r * self.s / 100)
        p.setPen(QPen(QColor("#ffffff"), 1.5))
        p.setBrush(QColor.fromHsvF(self.h / 360.0, self.s / 100.0, 0.9))
        p.drawEllipse(pt, 5, 5)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawLine(c - QPointF(4, 0), c + QPointF(4, 0))
        p.drawLine(c - QPointF(0, 4), c + QPointF(0, 4))


def flat_button(text, checkable=True, tip=""):
    from PySide6.QtWidgets import QPushButton
    b = QPushButton(text)
    b.setObjectName("flat")
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    b.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
    return b


class PageStack(QWidget):
    """Như QStackedWidget nhưng chỉ cao bằng trang đang hiện (QStackedWidget luôn chừa chỗ cho trang cao nhất)."""

    def __init__(self):
        super().__init__()
        self.pages = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

    def addWidget(self, page):
        self.layout().addWidget(page)                  # có cha rồi mới hiện, không thì trang nháy lên thành cửa sổ rời
        page.setVisible(not self.pages)
        self.pages.append(page)

    def currentWidget(self):
        return next((p for p in self.pages if not p.isHidden()), None)

    def currentIndex(self):
        cur = self.currentWidget()
        return self.pages.index(cur) if cur else -1

    def setCurrentWidget(self, page):
        for p in sorted(self.pages, key=lambda p: p is page):         # ẩn trang cũ trước khi hiện trang mới: cột không giật
            p.setVisible(p is page)

    def setCurrentIndex(self, i):
        self.setCurrentWidget(self.pages[i])


def cap_label(text):
    lab = QLabel(text)
    lab.setObjectName("cap")
    return lab


def muted_label(text):
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab
