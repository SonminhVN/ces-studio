"""Bảng tham số dùng chung của tab Edit: hộp thoại chỉnh màu / bộ lọc và Properties của lớp chỉnh màu.

ParamForm dựng ô điều khiển từ danh sách tham số trong design/filters.py (thanh kéo, danh sách, ô tích, ô màu, đường cong,
file LUT, tham số chia trang). FilterDialog: hộp thoại có xem trước. GalleryDialog: chọn bộ lọc rồi chỉnh ngay tại chỗ.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QListWidget, QMessageBox, QPushButton, QSlider, QStackedWidget, QVBoxLayout,
                               QWidget)

from autoedit.design import filters as flt
from autoedit.ui.edit.controls import ColorButton, PS_CSS, spin

CH_COLORS = {"rgb": "#d6d6d6", "r": "#ff6b6b", "g": "#6bdc7a", "b": "#6fa8ff"}

PRESETS = {   # mẫu có sẵn theo từng loại (tham số khác giữ mặc định)
    "curves": {"Tương phản vừa": {"curve": {"rgb": [[0, 0], [64, 54], [192, 202], [255, 255]]}},
               "Tương phản mạnh": {"curve": {"rgb": [[0, 0], [64, 44], [192, 212], [255, 255]]}},
               "Sáng hơn": {"curve": {"rgb": [[0, 0], [128, 150], [255, 255]]}},
               "Tối hơn": {"curve": {"rgb": [[0, 0], [128, 106], [255, 255]]}},
               "Phim (đen xám nhẹ)": {"curve": {"rgb": [[0, 18], [64, 62], [192, 200], [255, 246]]}},
               "Cross Process": {"curve": {"r": [[0, 0], [70, 50], [185, 210], [255, 255]],
                                           "g": [[0, 0], [70, 58], [185, 205], [255, 255]],
                                           "b": [[0, 40], [255, 215]]}},
               "Âm bản": {"curve": {"rgb": [[0, 255], [255, 0]]}}},
    "levels": {"Tăng tương phản": {"rgb.black": 15, "rgb.white": 240}, "Sáng vùng giữa": {"rgb.gamma": 1.25},
               "Tối vùng giữa": {"rgb.gamma": 0.8}},
    "bw": {"Kính lọc đỏ": {"red": 120, "yellow": 110, "green": -10, "cyan": -50, "blue": 0, "magenta": 120},
           "Kính lọc vàng": {"red": 120, "yellow": 110, "green": 40, "cyan": -30, "blue": 0, "magenta": 70},
           "Hồng ngoại": {"red": -40, "yellow": 235, "green": 144, "cyan": -68, "blue": -3, "magenta": -107},
           "Tương phản cao": {"red": 40, "yellow": 60, "green": 40, "cyan": 60, "blue": -30, "magenta": 40},
           "Sepia": {"tint": 1}},
    "photo_filter": {"Ấm (85)": {"color": (236, 138, 0)}, "Ấm (81)": {"color": (235, 177, 19)},
                     "Lạnh (80)": {"color": (0, 109, 255)}, "Lạnh (82)": {"color": (0, 181, 255)},
                     "Đỏ": {"color": (234, 26, 26)}, "Lục": {"color": (25, 201, 25)}, "Sepia": {"color": (172, 122, 51)}},
    "hue_sat": {"Màu rực hơn": {"m.saturation": 25}, "Nhạt màu": {"m.saturation": -35},
                "Sepia": {"colorize": 1, "m.hue": 35, "m.saturation": 25}, "Cyanotype": {"colorize": 1, "m.hue": -150, "m.saturation": 25}},
    "gradmap": {"Xanh đêm → vàng": {"c1": (20, 24, 82), "c2": (255, 214, 120)}, "Đen → trắng": {"c1": (0, 0, 0), "c2": (255, 255, 255)},
                "Tím → cam": {"c1": (41, 10, 89), "c2": (255, 124, 0)}, "Đỏ đen → trắng": {"c1": (60, 0, 10), "c2": (255, 245, 240)}},
}


class CurveEdit(QWidget):
    """Đường cong kiểu Curves: bấm để thêm điểm, kéo để sửa, kéo ra ngoài hoặc bấm chuột phải để bỏ."""
    changed = Signal()

    def __init__(self, value=None, hist=None, height=276):
        super().__init__()
        self.setFixedSize(276, height)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.hist = hist
        self.ch = "rgb"
        self.sel = None
        self.set_value(value or {})

    def set_value(self, v):
        self.pts = {c: [list(map(float, p)) for p in (v.get(c) or [[0, 0], [255, 255]])] for c in ("rgb", "r", "g", "b")}
        self.sel = None
        self.update()

    def value(self):
        return {c: [[round(a, 1), round(b, 1)] for a, b in p] for c, p in self.pts.items()
                if p != [[0.0, 0.0], [255.0, 255.0]]}

    def set_channel(self, c):
        self.ch, self.sel = c, None
        self.update()

    def _box(self):
        return QRectF(8, 8, self.width() - 16, self.height() - 16)

    def _scr(self, a, b):
        r = self._box()
        return QPointF(r.left() + a / 255 * r.width(), r.bottom() - b / 255 * r.height())

    def _val(self, pos):
        r = self._box()
        return (pos.x() - r.left()) / r.width() * 255, (r.bottom() - pos.y()) / r.height() * 255

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._box()
        p.fillRect(r, QColor("#1f1f1f"))
        if self.hist is not None:
            h = self.hist[{"rgb": 3, "r": 0, "g": 1, "b": 2}[self.ch]]
            m = max(1e-9, float(np.sort(h)[-6]))
            poly = [QPointF(r.left(), r.bottom())]
            poly += [QPointF(r.left() + (i + 0.5) / len(h) * r.width(), r.bottom() - min(1, x / m) * r.height() * 0.9)
                     for i, x in enumerate(h)]
            poly.append(QPointF(r.right(), r.bottom()))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(110, 110, 110, 90))
            p.drawPolygon(QPolygonF(poly))
        p.setPen(QPen(QColor("#3c3c3c"), 1))
        for i in range(1, 4):
            p.drawLine(QPointF(r.left() + r.width() * i / 4, r.top()), QPointF(r.left() + r.width() * i / 4, r.bottom()))
            p.drawLine(QPointF(r.left(), r.top() + r.height() * i / 4), QPointF(r.right(), r.top() + r.height() * i / 4))
        p.setPen(QPen(QColor("#4a4a4a"), 1))
        p.drawLine(r.bottomLeft(), r.topRight())
        for c in [x for x in ("r", "g", "b", "rgb") if x != self.ch] + [self.ch]:
            if c != self.ch and self.pts[c] == [[0.0, 0.0], [255.0, 255.0]]:
                continue
            y = flt.curve_lut(self.pts[c], 129)
            col = QColor(CH_COLORS[c])
            col.setAlpha(255 if c == self.ch else 90)
            p.setPen(QPen(col, 1.6 if c == self.ch else 1))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([self._scr(i / 128 * 255, v * 255) for i, v in enumerate(y)]))
        for i, (a, b) in enumerate(self.pts[self.ch]):
            q = self._scr(a, b)
            p.setPen(QPen(QColor(CH_COLORS[self.ch]), 1.2))
            p.setBrush(QColor(CH_COLORS[self.ch]) if i == self.sel else QColor("#1f1f1f"))
            p.drawRect(QRectF(q.x() - 3.5, q.y() - 3.5, 7, 7))
        p.end()

    def _near(self, pos):
        for i, (a, b) in enumerate(self.pts[self.ch]):
            q = self._scr(a, b)
            if abs(q.x() - pos.x()) < 9 and abs(q.y() - pos.y()) < 9:
                return i
        return None

    def _drop(self, i):
        if len(self.pts[self.ch]) > 2:
            self.pts[self.ch].pop(i)
            self.sel = None
            self.update()
            self.changed.emit()

    def mousePressEvent(self, e):
        i = self._near(e.position())
        if e.button() == Qt.RightButton:
            if i is not None:
                self._drop(i)
            return
        if i is None:
            a, b = self._val(e.position())
            a, b = min(255, max(0, a)), min(255, max(0, b))
            P = self.pts[self.ch]
            i = sum(1 for q in P if q[0] < a)
            P.insert(i, [a, b])
        self.sel = i
        self.update()
        self.changed.emit()

    def mouseMoveEvent(self, e):
        if self.sel is None or not e.buttons() & Qt.LeftButton:
            return
        P, i = self.pts[self.ch], self.sel
        a, b = self._val(e.position())
        if (a < -30 or a > 285 or b < -30 or b > 285) and 0 < i < len(P) - 1:
            self._drop(i)
            return
        lo = P[i - 1][0] + 2 if i else 0
        hi = P[i + 1][0] - 2 if i < len(P) - 1 else 255
        P[i] = [min(hi, max(lo, a)), min(255, max(0, b))]
        self.update()
        self.changed.emit()

    def keyPressEvent(self, e):
        if self.sel is not None and e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self._drop(self.sel)
            return
        st = 10 if e.modifiers() & Qt.ShiftModifier else 1
        d = {Qt.Key_Up: (0, st), Qt.Key_Down: (0, -st), Qt.Key_Left: (-st, 0), Qt.Key_Right: (st, 0)}.get(e.key())
        if self.sel is None or d is None:
            super().keyPressEvent(e)
            return
        q = self.pts[self.ch][self.sel]
        q[1] = min(255, max(0, q[1] + d[1]))
        P, i = self.pts[self.ch], self.sel
        lo, hi = (P[i - 1][0] + 2 if i else 0), (P[i + 1][0] - 2 if i < len(P) - 1 else 255)
        q[0] = min(hi, max(lo, q[0] + d[0]))
        self.update()
        self.changed.emit()


class HistView(QWidget):
    """Histogram nhỏ (Levels)."""

    def __init__(self, hist):
        super().__init__()
        self.hist, self.ch = hist, "rgb"
        self.setFixedHeight(84)

    def paintEvent(self, _e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(0, 0, 0, -2)
        p.fillRect(r, QColor("#1f1f1f"))
        h = self.hist[{"rgb": 3, "r": 0, "g": 1, "b": 2}[self.ch]]
        m = max(1e-9, float(np.sort(h)[-6]))
        n = len(h)
        for i, x in enumerate(h):
            hh = min(1, x / m) * (r.height() - 4)
            p.fillRect(QRectF(r.left() + i / n * r.width(), r.bottom() - hh, r.width() / n + 0.6, hh), QColor(CH_COLORS[self.ch]))
        p.end()


def histogram(rgb, a=None, n=128):
    """[đỏ, lục, lam, sáng] mỗi cái n mức; rgb float 0..1."""
    st = max(1, int(np.sqrt(rgb.shape[0] * rgb.shape[1] / 250000)))
    x = np.clip(rgb[::st, ::st], 0, 1).reshape(-1, 3)
    if a is not None:
        x = x[a[::st, ::st].reshape(-1) > 0.05]
    chans = [x[:, 0], x[:, 1], x[:, 2], x @ np.array([0.299, 0.587, 0.114], np.float32)]
    return [np.histogram(c, n, (0, 1))[0].astype(np.float64) for c in chans]


class ParamForm(QWidget):
    """Ô điều khiển cho các tham số của một mục trong filters.ADJUSTMENTS."""
    changed = Signal()

    def __init__(self, key, values=None, hist=None, params=None, compact=False):
        super().__init__()
        self.compact = compact                  # trong panel Properties: biểu đồ thấp hơn cho đỡ phải cuộn
        self.key, self.hist = key, hist
        self.params = params if params is not None else flt.ADJUSTMENTS[key][2]
        self.ctl = {}
        self._quiet = False
        v = {p[0]: p[4] for p in self.params}
        v.update(values or {})
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        pre = PRESETS.get(key)
        if pre:
            self.c_pre = QComboBox()
            self.c_pre.addItem("Mẫu có sẵn…")
            for n in ["Mặc định"] + list(pre):
                self.c_pre.addItem(n)
            self.c_pre.activated.connect(self._preset)
            lay.addWidget(self.c_pre)
        self.hv = None
        if key == "levels" and hist is not None:
            self.hv = HistView(hist)
            lay.addWidget(self.hv)
        pages = flt.PAGES.get(key)
        rest = self.params
        if pages:
            self.c_page = QComboBox()
            self.stack = QStackedWidget()
            for pg, title in pages:
                self.c_page.addItem(title, pg)
                w = QWidget()
                f = self._form(w)
                for p in self.params:
                    if p[0].startswith(pg + "."):
                        self._row(f, p, v[p[0]])
                self.stack.addWidget(w)
            self.c_page.currentIndexChanged.connect(self._page)
            lay.addWidget(self.c_page)
            lay.addWidget(self.stack)
            rest = [p for p in self.params if "." not in p[0]]
        if rest:
            w = QWidget()
            f = self._form(w)
            for p in rest:
                self._row(f, p, v[p[0]])
            lay.addWidget(w)

    @staticmethod
    def _form(w):
        f = QFormLayout(w)
        f.setContentsMargins(0, 0, 0, 0)
        f.setVerticalSpacing(4)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        return f

    def _page(self, i):
        self.stack.setCurrentIndex(i)
        if self.hv is not None:
            self.hv.ch = self.c_page.currentData()
            self.hv.update()

    def _emit(self):
        if not self._quiet:
            self.changed.emit()

    def _row(self, f, p, val):
        key, lab, typ = p[0], p[1], p[2]
        if typ == "choice":
            w = QComboBox()
            w.addItems(p[3])
            w.setCurrentIndex(int(val or 0))
            w.currentIndexChanged.connect(lambda *_: self._emit())
            f.addRow(lab, w)
            self.ctl[key] = (w.currentIndex, lambda x: w.setCurrentIndex(int(x or 0)))
        elif typ == "bool":
            w = QCheckBox(lab)
            w.setChecked(bool(val))
            w.toggled.connect(lambda *_: self._emit())
            f.addRow(w)
            self.ctl[key] = (lambda: int(w.isChecked()), lambda x: w.setChecked(bool(x)))
        elif typ == "color":
            w = ColorButton(tuple(val), (60, 22))
            w.changed.connect(lambda *_: self._emit())
            f.addRow(lab, w)
            self.ctl[key] = (lambda: tuple(w.color), lambda x: w.set_color(x))
        elif typ == "curve":
            self._curve(f, key, val)
        elif typ == "lut":
            self._lut(f, key, val)
        else:
            self._slider(f, p, val)

    def _slider(self, f, p, val):
        key, lab, lo, hi, _dv = p
        small = hi - lo <= 10 or lo == 0.1
        dec = 2 if hi - lo <= 10 else 1 if small else 0
        row = QHBoxLayout()
        s = QSlider(Qt.Horizontal)
        log = lo > 0 and hi / lo >= 90              # khoảng rất rộng (bán kính, gamma): thanh kéo theo thang log
        if log:
            s.setRange(0, 1000)
            to_s = lambda x: int(round(1000 * np.log(max(x, lo) / lo) / np.log(hi / lo)))
            to_v = lambda t: float(lo * (hi / lo) ** (t / 1000.0))
        else:
            k = 100 if dec else 1
            s.setRange(int(round(lo * k)), int(round(hi * k)))
            to_s = lambda x: int(round(x * k))
            to_v = lambda t: t / k
        s.setValue(to_s(float(val)))
        sp = spin(lo, hi, float(val) if dec else int(round(float(val))), "", 0.1 if dec else 1, dec, 62)
        sp.setToolTip("Bấm đúp vào thanh kéo để về mặc định")

        def from_s(t):
            sp.blockSignals(True)
            sp.setValue(to_v(t) if dec else int(round(to_v(t))))
            sp.blockSignals(False)
            self._emit()

        def from_sp(x):
            s.blockSignals(True)
            s.setValue(to_s(x))
            s.blockSignals(False)
            self._emit()
        s.valueChanged.connect(from_s)
        sp.valueChanged.connect(from_sp)
        s.mouseDoubleClickEvent = lambda _e, d=p[4]: sp.setValue(d if dec else int(d))
        row.addWidget(s, 1)
        row.addWidget(sp)
        f.addRow(lab, row)
        self.ctl[key] = (sp.value, lambda x: sp.setValue(float(x) if dec else int(round(float(x)))))

    def _curve(self, f, key, val):
        box = QVBoxLayout()
        top = QHBoxLayout()
        ch = QComboBox()
        for k, n in (("rgb", "RGB"), ("r", "Đỏ (Red)"), ("g", "Lục (Green)"), ("b", "Lam (Blue)")):
            ch.addItem(n, k)
        self.curve = CurveEdit(val, self.hist, 200 if self.compact else 276)
        ch.currentIndexChanged.connect(lambda *_: self.curve.set_channel(ch.currentData()))
        rs = QPushButton("Đặt lại kênh")
        rs.clicked.connect(lambda: (self.curve.pts.__setitem__(self.curve.ch, [[0.0, 0.0], [255.0, 255.0]]),
                                    self.curve.set_channel(self.curve.ch), self._emit()))
        top.setSpacing(6)
        top.addWidget(ch, 1)
        top.addWidget(rs)
        self.curve.changed.connect(self._emit)
        box.addLayout(top)
        box.addWidget(self.curve, 0, Qt.AlignHCenter)
        note = QLabel("Bấm để thêm điểm · kéo để sửa · chuột phải để bỏ điểm")
        note.setStyleSheet("color:#8f8f8f; font-size:11px;")
        note.setWordWrap(True)
        box.addWidget(note)
        f.addRow(box)
        self.ctl[key] = (self.curve.value, lambda x: self.curve.set_value(x or {}))

    def _lut(self, f, key, val):
        st = {"v": val}
        name = QLabel((val or {}).get("name") or "(chưa chọn)")
        b = QPushButton("Chọn file .cube…")

        def pick():
            path, _ = QFileDialog.getOpenFileName(self, "Chọn LUT", "", "LUT 3D (*.cube)")
            if not path:
                return
            try:
                st["v"] = flt.read_cube(path)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Color Lookup", f"Không đọc được LUT:\n{e}")
                return
            name.setText(st["v"]["name"])
            self._emit()
        b.clicked.connect(pick)
        row = QHBoxLayout()
        row.addWidget(b)
        row.addWidget(name, 1)
        f.addRow(row)
        self.ctl[key] = (lambda: st["v"], lambda x: (st.__setitem__("v", x), name.setText((x or {}).get("name") or "(chưa chọn)")))

    def _preset(self, i):
        self.c_pre.setCurrentIndex(0)
        if i < 1:
            return
        n = self.c_pre.itemText(i)
        self.set_values(PRESETS[self.key].get(n, {}), reset=True)
        self.changed.emit()

    def values(self):
        return {k: g() for k, (g, _s) in self.ctl.items()}

    def set_values(self, v, reset=False):
        self._quiet = True
        try:
            for p in self.params:
                if p[0] in v or reset:
                    self.ctl[p[0]][1](v.get(p[0], p[4]))
        finally:
            self._quiet = False


class FilterDialog(QDialog):
    """Hộp thoại chỉnh màu / bộ lọc có xem trước. preview(values hoặc None) được gọi mỗi khi đổi."""

    def __init__(self, title, key, preview, parent=None, values=None, hist=None, gallery=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.preview, self.key, self.hist = preview, key, hist
        root = QHBoxLayout(self)
        if gallery:
            self.lst = QListWidget()
            self.lst.setFixedWidth(180)
            for k in gallery:
                self.lst.addItem(flt.ADJUSTMENTS[k][0])
            self.lst.setCurrentRow(gallery.index(key))
            self.lst.currentRowChanged.connect(lambda i: self._switch(gallery[i]))
            root.addWidget(self.lst)
        col = QVBoxLayout()
        root.addLayout(col, 1)
        self.slot = QVBoxLayout()
        col.addLayout(self.slot, 1)
        self.form = None
        row = QHBoxLayout()
        self.k_prev = QCheckBox("Xem trước")
        self.k_prev.setChecked(True)
        self.k_prev.toggled.connect(lambda *_: self.kick())
        rs = QPushButton("Đặt lại")
        rs.clicked.connect(lambda: (self.form.set_values({}, reset=True), self.kick()))
        row.addWidget(self.k_prev)
        row.addStretch(1)
        row.addWidget(rs)
        col.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        col.addWidget(bb)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._fire)
        self.setMinimumWidth(620 if gallery else 420)
        self._switch(key, values)

    def _switch(self, key, values=None):
        if self.form is not None:
            self.form.setParent(None)
            self.form.deleteLater()
        self.key = key
        self.form = ParamForm(key, values, self.hist)
        self.form.changed.connect(self.kick)
        self.slot.insertWidget(0, self.form, 0, Qt.AlignTop)
        self.kick()

    def kick(self):
        self.timer.start()

    def _fire(self):
        self.preview(self.values() if self.k_prev.isChecked() else None)

    def done(self, r):
        self.timer.stop()
        super().done(r)

    def values(self):
        return self.form.values()


__all__ = ["ParamForm", "FilterDialog", "CurveEdit", "histogram", "PRESETS"]
