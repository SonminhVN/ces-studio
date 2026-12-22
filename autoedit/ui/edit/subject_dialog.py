"""Module "Tách người" của tab Edit: tách người khỏi ảnh nền, chọn từng người, sửa mép, thêm hiệu ứng nổi bật,
rồi đặt lớp người lên trên các lớp thiết kế (ví dụ đè lên chữ FULL TIME)."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QRadioButton,
                               QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget)

from autoedit.ai import segment
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.edit.controls import ColorButton, PS_CSS
from autoedit.ui.edit.qtdraw import checker_pixmap

PRESETS = {   # tên: (viền, phát sáng, bóng đổ)
    "Viền trắng + bóng đổ": ({"on": True, "color": (255, 255, 255), "size": 6},
                             {"on": False, "color": (255, 255, 255), "size": 30, "opacity": 60},
                             {"on": True, "opacity": 65, "distance": 10, "size": 28}),
    "Viền trắng": ({"on": True, "color": (255, 255, 255), "size": 6}, {"on": False}, {"on": False}),
    "Phát sáng trắng": ({"on": False}, {"on": True, "color": (255, 255, 255), "size": 40, "opacity": 75}, {"on": False}),
    "Phát sáng vàng + bóng": ({"on": False}, {"on": True, "color": (255, 214, 90), "size": 45, "opacity": 80},
                              {"on": True, "opacity": 55, "distance": 8, "size": 30}),
    "Bóng đổ mềm": ({"on": False}, {"on": False}, {"on": True, "opacity": 70, "distance": 14, "size": 40}),
    "Không hiệu ứng": ({"on": False}, {"on": False}, {"on": False}),
}
DEFAULT_PRESET = "Viền trắng + bóng đổ"


def preset_effects(name=DEFAULT_PRESET, k=1.0):
    """Danh sách hiệu ứng lớp của một kiểu nổi bật (k: hệ số cỡ theo tài liệu, 1 = 1200 px)."""
    st, gl, sh = PRESETS.get(name, PRESETS[DEFAULT_PRESET])
    fx = []
    if sh.get("on"):
        fx.append({"type": "drop_shadow", "enabled": True, "blend": "multiply", "color": (0, 0, 0),
                   "opacity": sh.get("opacity", 60) / 100.0, "angle": 120, "distance": int(round(sh.get("distance", 10) * k)),
                   "spread": 0, "size": int(round(sh.get("size", 25) * k))})
    if gl.get("on"):
        fx.append({"type": "outer_glow", "enabled": True, "blend": "screen", "color": tuple(gl.get("color", (255, 255, 255))),
                   "opacity": gl.get("opacity", 60) / 100.0, "spread": 10, "size": int(round(gl.get("size", 30) * k))})
    if st.get("on"):
        fx.append({"type": "stroke", "enabled": True, "blend": "normal", "color": tuple(st.get("color", (255, 255, 255))),
                   "opacity": 1.0, "size": max(1, int(round(st.get("size", 6) * k))), "position": "outside"})
    return fx


VIEWS = ["Lớp phủ đỏ (vùng bỏ đi)", "Trên nền đen", "Trên nền trắng", "Trong suốt (ô caro)", "Mask trắng / đen"]


def _slider(lo, hi, v):
    s = QSlider(Qt.Horizontal)
    s.setRange(lo, hi)
    s.setValue(v)
    return s


class MattePreview(QWidget):
    """Ảnh + mask, vẽ cọ Thêm / Bớt trực tiếp."""
    painted = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 440)
        self.setMouseTracking(True)
        self.img = None          # RGB float (h, w, 3) ở cỡ tính mask
        self.alpha = None        # float (h, w)
        self.paint = None        # float (h, w) -1..1
        self.view = 0
        self.brush = 40          # px trên màn hình
        self.add = True
        self.boxes = []
        self.hi = -1
        self.qimg = None
        self.hover = None
        self._last = None
        self.msg = "Đang tách người..."
        self.checker = QBrush(checker_pixmap(8))

    def set_data(self, img, alpha, paint, boxes):
        self.img, self.alpha, self.paint, self.boxes = img, alpha, paint, boxes
        self._disp = None
        self.refresh()

    def _rect(self):
        if self.img is None:
            return QRectF()
        h, w = self.img.shape[:2]
        s = min((self.width() - 10) / w, (self.height() - 10) / h)
        return QRectF((self.width() - w * s) / 2, (self.height() - h * s) / 2, w * s, h * s)

    def refresh(self):
        if self.img is None or self.alpha is None:
            self.qimg = None
            self.update()
            return
        r = self._rect()
        dw, dh = max(1, int(r.width())), max(1, int(r.height()))
        key = (dw, dh)
        if getattr(self, "_disp", None) is None or self._disp[0] != key:
            self._disp = (key, cv2.resize(self.img, (dw, dh), interpolation=cv2.INTER_AREA))
        base = self._disp[1]
        a = cv2.resize(self.alpha, (dw, dh), interpolation=cv2.INTER_AREA)[..., None]
        v = self.view
        if v == 0:
            out = base * a + (base * 0.35 + np.array([0.85, 0.1, 0.15]) * 0.65) * (1 - a)
            rgba = np.dstack([out, np.ones((dh, dw))])
        elif v == 1:
            rgba = np.dstack([base * a, np.ones((dh, dw))])
        elif v == 2:
            rgba = np.dstack([base * a + (1 - a), np.ones((dh, dw))])
        elif v == 3:
            rgba = np.dstack([base, a[..., 0]])
        else:
            rgba = np.dstack([np.repeat(a, 3, 2), np.ones((dh, dw))])
        u8 = np.ascontiguousarray(np.clip(rgba * 255 + 0.5, 0, 255).astype(np.uint8))
        self.qimg = QImage(u8.data, dw, dh, dw * 4, QImage.Format_RGBA8888).copy()
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#262626"))
        if self.qimg is None:
            p.setPen(QColor("#aaa"))
            p.drawText(self.rect(), Qt.AlignCenter, self.msg)
            p.end()
            return
        r = self._rect()
        if self.view == 3:
            p.fillRect(r, self.checker)
        p.drawImage(r, self.qimg)
        h, w = self.img.shape[:2]
        for i, (x, y, bw, bh, _) in enumerate(self.boxes):
            if i != self.hi:
                continue
            p.setPen(QPen(QColor("#1e90ff"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(r.left() + x * r.width(), r.top() + y * r.height(), bw * r.width(), bh * r.height()))
        if self.hover is not None:
            p.setPen(QPen(QColor(255, 255, 255, 220), 1))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(self.hover, self.brush / 2, self.brush / 2)
            p.drawText(self.hover + QPointF(self.brush / 2 + 4, 4), "+" if self.add else "−")
        p.end()

    def resizeEvent(self, e):
        self.refresh()
        super().resizeEvent(e)

    def _to_img(self, pos):
        r = self._rect()
        h, w = self.img.shape[:2]
        return ((pos.x() - r.left()) / r.width() * w, (pos.y() - r.top()) / r.height() * h)

    def _dab(self, pos, alt):
        if self.paint is None:
            return
        x, y = self._to_img(pos)
        r = self._rect()
        rad = self.brush / 2 * self.img.shape[1] / max(1, r.width())
        v = -1.0 if (self.add == alt) else 1.0
        pt = (int(round(x)), int(round(y)))
        if self._last is not None:
            cv2.line(self.paint, self._last, pt, v, max(1, int(rad * 2)))
        cv2.circle(self.paint, pt, max(1, int(rad)), v, -1)
        self._last = pt
        self.painted.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.img is not None:
            self._last = None
            self._dab(e.position(), bool(e.modifiers() & Qt.AltModifier))

    def mouseMoveEvent(self, e):
        self.hover = e.position()
        if e.buttons() & Qt.LeftButton and self.img is not None:
            self._dab(e.position(), bool(e.modifiers() & Qt.AltModifier))
        self.update()

    def mouseReleaseEvent(self, _e):
        self._last = None

    def leaveEvent(self, _e):
        self.hover = None
        self.update()

    def wheelEvent(self, e):
        self.brush = int(max(4, min(400, self.brush * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15))))
        self.update()


class SubjectDialog(QDialog):
    """photo: ảnh chính RGB float. seg: kết quả segment.analyze có sẵn (hoặc None để tính).
    above_name: tên lớp đang chọn (để đặt lớp người ngay trên nó). prev: thông số cũ (sửa lại lớp người)."""

    def __init__(self, photo, seg=None, above_name=None, prev=None, scale=1.0, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tách người khỏi ảnh nền")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.photo = photo
        self.seg = seg
        self.fx_scale = scale
        prev = dict(prev or {})
        lay = QHBoxLayout(self)
        self.preview = MattePreview()
        self.preview.painted.connect(self._kick)
        lay.addWidget(self.preview, 1)
        side = QScrollArea()
        side.setWidgetResizable(True)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.setFrameShape(QScrollArea.NoFrame)
        sidebox = QWidget()
        sidebox.setFixedWidth(390)
        sv = QVBoxLayout(sidebox)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.addWidget(side, 1)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(6, 6, 6, 6)
        side.setWidget(body)
        lay.addWidget(sidebox)

        g = QGroupBox("Người tìm thấy (bỏ tích người không muốn đưa lên)")
        gl = QVBoxLayout(g)
        self.people = QListWidget()
        self.people.setIconSize(QSize(40, 40))
        self.people.setFixedHeight(170)
        self.people.itemChanged.connect(lambda *_: self._kick())
        self.people.currentRowChanged.connect(self._hl)
        gl.addWidget(self.people)
        row = QHBoxLayout()
        for t, on in (("Chọn hết", True), ("Bỏ hết", False)):
            b = QPushButton(t)
            b.clicked.connect(lambda _=False, on=on: self._all(on))
            row.addWidget(b)
        gl.addLayout(row)
        self.k_others = QCheckBox("Giữ cả người nhỏ / bị che (ngoài các khung)")
        self.k_others.setChecked(prev.get("others", True))
        self.k_others.toggled.connect(lambda *_: self._kick())
        gl.addWidget(self.k_others)
        v.addWidget(g)

        g = QGroupBox("Xem")
        gl = QVBoxLayout(g)
        self.c_view = QComboBox()
        self.c_view.addItems(VIEWS)
        self.c_view.currentIndexChanged.connect(self._view)
        gl.addWidget(self.c_view)
        v.addWidget(g)

        g = QGroupBox("Chỉnh mép")
        f = QFormLayout(g)
        self.s_smooth = _slider(0, 100, int(prev.get("smooth", 0)))
        self.s_shift = _slider(-15, 15, int(prev.get("shift", -1)))
        self.s_feather = _slider(0, 20, int(prev.get("feather", 1)))
        self.s_contrast = _slider(0, 100, int(prev.get("contrast", 10)))
        for lab, s, tip in (("Làm trơn", self.s_smooth, "Làm đường viền trơn hơn (bớt răng cưa)"),
                            ("Dời mép", self.s_shift, "Âm: co vào (bỏ viền nền còn sót) · Dương: nở ra"),
                            ("Làm mềm", self.s_feather, "Làm mềm mép (px)"),
                            ("Độ sắc", self.s_contrast, "Làm mép sắc gọn hơn")):
            s.setToolTip(tip)
            s.valueChanged.connect(lambda *_: self._kick())
            f.addRow(lab, s)
        v.addWidget(g)

        g = QGroupBox("Cọ sửa (vẽ lên ảnh bên trái)")
        gl = QVBoxLayout(g)
        row = QHBoxLayout()
        self.r_add, self.r_sub = QRadioButton("Thêm vào"), QRadioButton("Bớt đi")
        self.r_add.setChecked(True)
        bg = QButtonGroup(self)
        for r in (self.r_add, self.r_sub):
            bg.addButton(r)
            row.addWidget(r)
            r.toggled.connect(lambda *_: setattr(self.preview, "add", self.r_add.isChecked()))
        gl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Cỡ cọ"))
        self.s_brush = _slider(4, 300, 40)
        self.s_brush.valueChanged.connect(lambda val: setattr(self.preview, "brush", val))
        row.addWidget(self.s_brush, 1)
        gl.addLayout(row)
        b = QPushButton("Xoá các nét cọ")
        b.clicked.connect(self._clear_paint)
        gl.addWidget(b)
        hint = QLabel("Alt + kéo: đổi Thêm ↔ Bớt tạm thời · lăn chuột: đổi cỡ cọ")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        gl.addWidget(hint)
        v.addWidget(g)

        g = QGroupBox("Hiệu ứng cho nổi bật")
        f = QFormLayout(g)
        self.c_preset = QComboBox()
        self.c_preset.addItems(list(PRESETS))
        self.c_preset.currentTextChanged.connect(self._preset)
        f.addRow("Kiểu", self.c_preset)
        self.k_stroke = QCheckBox("Viền")
        self.b_stroke = ColorButton((255, 255, 255))
        self.s_stroke = QSpinBox()
        self.s_stroke.setRange(1, 60)
        self.s_stroke.setSuffix(" px")
        row = QHBoxLayout()
        for wdg in (self.k_stroke, self.b_stroke, self.s_stroke):
            row.addWidget(wdg)
        f.addRow(row)
        self.k_glow = QCheckBox("Phát sáng")
        self.b_glow = ColorButton((255, 255, 255))
        self.s_glow = QSpinBox()
        self.s_glow.setRange(2, 250)
        self.s_glow.setSuffix(" px")
        self.s_glow_op = QSpinBox()
        self.s_glow_op.setRange(5, 100)
        self.s_glow_op.setSuffix(" %")
        row = QHBoxLayout()
        for wdg in (self.k_glow, self.b_glow, self.s_glow, self.s_glow_op):
            row.addWidget(wdg)
        f.addRow(row)
        self.k_shadow = QCheckBox("Bóng đổ")
        self.s_sh_op = QSpinBox()
        self.s_sh_op.setRange(5, 100)
        self.s_sh_op.setSuffix(" %")
        self.s_sh_dist = QSpinBox()
        self.s_sh_dist.setRange(0, 200)
        self.s_sh_dist.setSuffix(" px")
        self.s_sh_size = QSpinBox()
        self.s_sh_size.setRange(0, 250)
        self.s_sh_size.setSuffix(" px")
        row = QHBoxLayout()
        for wdg in (self.k_shadow, self.s_sh_op, self.s_sh_dist, self.s_sh_size):
            row.addWidget(wdg)
        f.addRow(row)
        v.addWidget(g)

        g = QGroupBox("Đặt lớp người")
        gl = QVBoxLayout(g)
        self.r_top = QRadioButton("Trên cùng (đè lên mọi lớp thiết kế)")
        self.r_above = QRadioButton(f"Ngay trên lớp đang chọn: “{above_name}”" if above_name else "Ngay trên lớp đang chọn")
        self.r_above.setEnabled(bool(above_name))
        self.r_keep = QRadioButton("Giữ vị trí hiện tại của lớp")
        if prev.get("edit"):
            self.r_keep.setChecked(True)
            gl.addWidget(self.r_keep)
        else:
            self.r_keep.hide()
            (self.r_above if prev.get("position", "above") == "above" and above_name else self.r_top).setChecked(True)
        gl.addWidget(self.r_top)
        gl.addWidget(self.r_above)
        self.k_auto = QCheckBox("Tự tách lại khi áp thiết kế cho ảnh khác / xuất hàng loạt")
        self.k_auto.setChecked(prev.get("auto", True))
        gl.addWidget(self.k_auto)
        v.addWidget(g)
        v.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Tạo lớp người" if not prev.get("edit") else "Cập nhật lớp người")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok_btn = bb.button(QDialogButtonBox.Ok)
        self.ok_btn.setEnabled(False)
        sv.addWidget(bb)
        self.c_preset.setCurrentText(prev.get("preset", "Viền trắng + bóng đổ"))
        self._preset(self.c_preset.currentText())
        if prev.get("effects"):
            self._load_effects(prev["effects"])
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._update)
        self.paint = None
        self.resize(1400, 860)
        if seg is None:
            self.pool = QThreadPool()
            self.sig = FnSignal()
            self.sig.done.connect(self._seg_done)
            self.pool.start(FnJob(0, lambda: segment.analyze(photo), self.sig))
        else:
            QTimer.singleShot(0, lambda: self._seg_done(0, seg, None))

    # ------------------------------------------------------------ dữ liệu
    def _seg_done(self, _g, res, _t):
        if isinstance(res, str):
            self.preview.msg = "Lỗi tách người: " + res.splitlines()[0]
            self.preview.update()
            return
        self.seg = res
        a = res["alpha"]
        h, w = a.shape
        self.small = cv2.resize(self.photo, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
        self.paint = np.zeros((h, w), np.float32)
        self.people.blockSignals(True)
        self.people.clear()
        for i, (x, y, bw, bh, sc) in enumerate(res["boxes"]):
            x0, y0, x1, y1 = int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h)
            crop = self.small[y0:max(y0 + 1, y1), x0:max(x0 + 1, x1)]
            s = 40 / max(crop.shape[:2])
            th = cv2.resize(crop, (max(1, int(crop.shape[1] * s)), max(1, int(crop.shape[0] * s))))
            u8 = np.ascontiguousarray((th * 255).astype(np.uint8))
            q = QImage(u8.data, u8.shape[1], u8.shape[0], u8.shape[1] * 3, QImage.Format_RGB888).copy()
            it = QListWidgetItem(QIcon(QPixmap.fromImage(q)), f"Người {i + 1}  ({int(sc * 100)}%)")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.people.addItem(it)
        self.people.blockSignals(False)
        if not res["boxes"]:
            self.people.addItem("(không thấy người rõ ràng — dùng cọ Thêm vào)")
        if not res.get("model"):
            self.preview.msg = "Thiếu mô hình tách người — đang dùng cách đơn giản"
        self.ok_btn.setEnabled(True)
        self._update()

    def keep(self):
        out = []
        for i in range(self.people.count()):
            it = self.people.item(i)
            if it.flags() & Qt.ItemIsUserCheckable and it.checkState() == Qt.Checked:
                out.append(i)
        return out

    def _all(self, on):
        self.people.blockSignals(True)
        for i in range(self.people.count()):
            it = self.people.item(i)
            if it.flags() & Qt.ItemIsUserCheckable:
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.people.blockSignals(False)
        self._kick()

    def _hl(self, row):
        self.preview.hi = row
        self.preview.update()

    def _view(self, i):
        self.preview.view = i
        self.preview.refresh()

    def _clear_paint(self):
        if self.paint is not None:
            self.paint[...] = 0
            self._kick()

    def _kick(self):
        self.timer.start()

    def params(self):
        return {"smooth": self.s_smooth.value(), "shift": self.s_shift.value(), "feather": self.s_feather.value(),
                "contrast": self.s_contrast.value(), "others": self.k_others.isChecked()}

    def alpha(self):
        if self.seg is None:
            return None
        p = self.params()
        return segment.build(self.seg, self.keep(), p["others"], p["shift"], p["feather"], p["smooth"], p["contrast"],
                             self.paint)

    def _update(self):
        a = self.alpha()
        if a is None:
            return
        self.preview.set_data(self.small, a, self.paint, self.seg["boxes"])

    # ------------------------------------------------------------ hiệu ứng
    def _preset(self, name):
        st, gl, sh = PRESETS.get(name, PRESETS["Viền trắng + bóng đổ"])
        k = self.fx_scale
        self.k_stroke.setChecked(st.get("on", False))
        self.b_stroke.set_color(st.get("color", (255, 255, 255)))
        self.s_stroke.setValue(int(round(st.get("size", 6) * k)))
        self.k_glow.setChecked(gl.get("on", False))
        self.b_glow.set_color(gl.get("color", (255, 255, 255)))
        self.s_glow.setValue(int(round(gl.get("size", 30) * k)))
        self.s_glow_op.setValue(gl.get("opacity", 60))
        self.k_shadow.setChecked(sh.get("on", False))
        self.s_sh_op.setValue(sh.get("opacity", 60))
        self.s_sh_dist.setValue(int(round(sh.get("distance", 10) * k)))
        self.s_sh_size.setValue(int(round(sh.get("size", 25) * k)))

    def _load_effects(self, fx):
        for w in (self.k_stroke, self.k_glow, self.k_shadow):
            w.setChecked(False)
        for e in fx:
            if e["type"] == "stroke":
                self.k_stroke.setChecked(True)
                self.b_stroke.set_color(e.get("color", (255, 255, 255)))
                self.s_stroke.setValue(int(e.get("size", 6)))
            elif e["type"] == "outer_glow":
                self.k_glow.setChecked(True)
                self.b_glow.set_color(e.get("color", (255, 255, 255)))
                self.s_glow.setValue(int(e.get("size", 30)))
                self.s_glow_op.setValue(int(e.get("opacity", 0.6) * 100))
            elif e["type"] == "drop_shadow":
                self.k_shadow.setChecked(True)
                self.s_sh_op.setValue(int(e.get("opacity", 0.6) * 100))
                self.s_sh_dist.setValue(int(e.get("distance", 10)))
                self.s_sh_size.setValue(int(e.get("size", 25)))

    def effects(self):
        fx = []
        if self.k_shadow.isChecked():
            fx.append({"type": "drop_shadow", "enabled": True, "blend": "multiply", "color": (0, 0, 0),
                       "opacity": self.s_sh_op.value() / 100.0, "angle": 120, "distance": self.s_sh_dist.value(),
                       "spread": 0, "size": self.s_sh_size.value()})
        if self.k_glow.isChecked():
            fx.append({"type": "outer_glow", "enabled": True, "blend": "screen", "color": self.b_glow.color,
                       "opacity": self.s_glow_op.value() / 100.0, "spread": 10, "size": self.s_glow.value()})
        if self.k_stroke.isChecked():
            fx.append({"type": "stroke", "enabled": True, "blend": "normal", "color": self.b_stroke.color,
                       "opacity": 1.0, "size": self.s_stroke.value(), "position": "outside"})
        return fx

    def outcome(self):
        return {"alpha": self.alpha(), "effects": self.effects(), "position": "keep" if self.r_keep.isChecked() else ("above" if self.r_above.isChecked() else "top"),
                "auto": self.k_auto.isChecked(), "params": self.params(), "preset": self.c_preset.currentText()}
