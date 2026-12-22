"""Hộp thoại Layer Style (hiệu ứng lớp, Blending Options)."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from autoedit.design import compose as cp
from autoedit.ui.edit.controls import ColorButton, PS_CSS, spin
from autoedit.ui.edit.qtdraw import premul_to_qimage

BEVEL_STYLES = (("inner", "Inner Bevel"), ("outer", "Outer Bevel"), ("emboss", "Emboss"), ("pillow", "Pillow Emboss"))


class LayerStyleDialog(QDialog):
    """Hộp thoại hiệu ứng lớp; preview(effects) gọi mỗi khi đổi để xem trực tiếp."""

    ORDER = ["drop_shadow", "outer_glow", "stroke", "inner_shadow", "inner_glow", "satin", "color_overlay", "gradient_overlay",
             "pattern_overlay", "bevel"]

    def __init__(self, effects, preview, parent=None, start=None, blending=None):
        super().__init__(parent)
        self.setWindowTitle("Layer Style")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.preview = preview
        self.fx = {e["type"]: dict(e) for e in effects if e["type"] in self.ORDER}
        self.others = [dict(e) for e in effects if e["type"] not in self.ORDER]
        self.blend0 = dict(blending) if blending else None
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.lst = QListWidget()
        self.lst.setFixedWidth(170)
        self.npre = 0
        if self.blend0 is not None:
            it = QListWidgetItem("Blending Options")
            it.setData(Qt.UserRole, "_blending")
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            self.lst.addItem(it)
            self.npre = 1
        for k in self.ORDER:
            it = QListWidgetItem(cp.EFFECT_LABELS[k])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if k in self.fx and self.fx[k].get("enabled", True) else Qt.Unchecked)
            it.setData(Qt.UserRole, k)
            self.lst.addItem(it)
        self.lst.itemChanged.connect(self._toggled)
        self.lst.currentRowChanged.connect(lambda r: self.stack.setCurrentIndex(r))
        left.addWidget(self.lst)
        lay.addLayout(left)
        right = QVBoxLayout()
        self.stack = QStackedWidget()
        self.ctrl = {}
        if self.blend0 is not None:
            self.stack.addWidget(self._blend_page(self.blend0))
        for k in self.ORDER:
            self.stack.addWidget(self._page(k))
        right.addWidget(self.stack, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        lay.addLayout(right, 1)
        self.resize(720, 560)
        if start == "blending" and self.npre:
            r = 0
        else:
            r = (self.ORDER.index(start) + self.npre) if start in self.ORDER else 0
        self.lst.setCurrentRow(r)
        self.stack.setCurrentIndex(r)

    def _blend_page(self, b):
        from autoedit.ui.edit.taskbar import BlendIfBar
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Hoà trộn chung")
        f = QFormLayout(g)
        self.b_mode = QComboBox()
        for x in cp.BLENDS:
            if x is None:
                self.b_mode.insertSeparator(self.b_mode.count())
            else:
                self.b_mode.addItem(cp.BLEND_LABELS[x], x)
        if b.get("group"):
            self.b_mode.insertItem(0, cp.BLEND_LABELS["pass"], "pass")
        self.b_mode.setCurrentIndex(max(0, self.b_mode.findData(b.get("blend", "normal"))))
        self.b_op = spin(0, 100, round(b.get("opacity", 1) * 100), " %", w=80)
        f.addRow("Blend Mode", self.b_mode)
        f.addRow("Opacity", self.b_op)
        v.addWidget(g)
        g = QGroupBox("Hoà trộn nâng cao")
        f = QFormLayout(g)
        self.b_fill = spin(0, 100, round(b.get("fill", 1) * 100), " %", w=80)
        f.addRow("Fill Opacity", self.b_fill)
        row = QHBoxLayout()
        ch = b.get("channels") or [True, True, True]
        self.b_ch = []
        for i, n in enumerate("RGB"):
            k = QCheckBox(n)
            k.setChecked(bool(ch[i]))
            k.toggled.connect(lambda *_: self._blend_edit())
            self.b_ch.append(k)
            row.addWidget(k)
        row.addStretch(1)
        f.addRow("Kênh", row)
        v.addWidget(g)
        g = QGroupBox("Blend If: Xám  (Alt + kéo để tách đôi tam giác, chuyển mềm)")
        f = QVBoxLayout(g)
        bi = b.get("blend_if") or {}
        f.addWidget(QLabel("Lớp này (ẩn phần tối / sáng của chính lớp):"))
        self.b_this = BlendIfBar(bi.get("this"))
        f.addWidget(self.b_this)
        f.addWidget(QLabel("Lớp bên dưới (để lộ phần tối / sáng của các lớp dưới):"))
        self.b_under = BlendIfBar(bi.get("under"))
        f.addWidget(self.b_under)
        rs = QPushButton("Đặt lại Blend If")
        rs.clicked.connect(lambda: (self.b_this.set_values([0, 0, 255, 255]), self.b_under.set_values([0, 0, 255, 255]),
                                    self._blend_edit()))
        f.addWidget(rs, 0, Qt.AlignLeft)
        v.addWidget(g)
        v.addStretch(1)
        self.b_mode.currentIndexChanged.connect(lambda *_: self._blend_edit())
        self.b_op.valueChanged.connect(lambda *_: self._blend_edit())
        self.b_fill.valueChanged.connect(lambda *_: self._blend_edit())
        self.b_this.changed.connect(lambda *_: self._blend_edit())
        self.b_under.changed.connect(lambda *_: self._blend_edit())
        return w

    def blending(self):
        if self.blend0 is None:
            return None
        bi = {"this": self.b_this.values(), "under": self.b_under.values()}
        ch = [k.isChecked() for k in self.b_ch]
        return {"blend": self.b_mode.currentData(), "opacity": self.b_op.value() / 100.0,
                "fill": self.b_fill.value() / 100.0, "channels": None if all(ch) else ch,
                "blend_if": bi if cp.blend_if_active(bi) else None}

    def _blend_edit(self):
        self.preview(self.effects())

    def _row(self, k):
        return self.ORDER.index(k) + self.npre

    def _val(self, k, name):
        e = self.fx.get(k) or cp.EFFECT_DEFAULTS[k]
        return e.get(name, cp.EFFECT_DEFAULTS[k].get(name))

    def _page(self, k):
        w = QWidget()
        f = QFormLayout(w)
        c = {}
        f.addRow(QLabel(f"<b>{cp.EFFECT_LABELS[k]}</b>"))
        bl = QComboBox()
        for b in cp.BLENDS:
            if b is None:
                bl.insertSeparator(bl.count())
            else:
                bl.addItem(cp.BLEND_LABELS[b], b)
        if k == "bevel":
            return self._bevel_page(w, f, bl)
        bl.setCurrentIndex(max(0, bl.findData(self._val(k, "blend"))))
        c["blend"] = bl
        f.addRow("Blend Mode", bl)
        if k == "pattern_overlay":
            pt = QComboBox()
            pt.setIconSize(QSize(28, 28))
            names = list(cp.PATTERNS)
            cur = self._val(k, "pattern")
            if cur not in names:
                names.insert(0, cur)                   # hoạ tiết riêng (Define Pattern / PSD)
            for n in names:
                e = {"pattern": n, "png": self._val(k, "png") if n == cur else None}
                pt.addItem(QIcon(QPixmap.fromImage(premul_to_qimage(np.maximum(cp.pattern_image(e, 28, 28, 0.6), (0, 0, 0, 0))))), str(n), n)
            pt.setCurrentIndex(max(0, pt.findData(cur)))
            c["pattern"], c["scale"] = pt, spin(1, 1000, self._val(k, "scale") or 100, " %", w=80)
            f.addRow("Hoạ tiết", pt)
            f.addRow("Tỉ lệ", c["scale"])
        elif k != "gradient_overlay":
            cb = ColorButton(self._val(k, "color") or (0, 0, 0), (60, 22))
            c["color"] = cb
            f.addRow("Màu", cb)
        op = spin(0, 100, round(self._val(k, "opacity") * 100), " %", w=80)
        c["opacity"] = op
        f.addRow("Opacity", op)
        if k == "satin":
            c["angle"] = spin(-180, 180, self._val(k, "angle"), "°", w=80)
            c["distance"] = spin(0, 250, self._val(k, "distance"), " px", w=80)
            c["size"] = spin(0, 250, self._val(k, "size"), " px", w=80)
            c["invert"] = QCheckBox("Đảo")
            c["invert"].setChecked(bool(self._val(k, "invert")))
            f.addRow("Góc", c["angle"])
            f.addRow("Khoảng cách", c["distance"])
            f.addRow("Size", c["size"])
            f.addRow(c["invert"])
        if k in ("drop_shadow", "inner_shadow"):
            c["angle"] = spin(-180, 180, self._val(k, "angle"), "°", w=80)
            c["distance"] = spin(0, 3000, self._val(k, "distance"), " px", w=80)
            f.addRow("Góc", c["angle"])
            f.addRow("Khoảng cách", c["distance"])
        if k in ("drop_shadow", "inner_shadow", "outer_glow", "inner_glow"):
            c["spread"] = spin(0, 100, self._val(k, "spread"), " %", w=80)
            c["size"] = spin(0, 250, self._val(k, "size"), " px", w=80)
            f.addRow("Spread", c["spread"])
            f.addRow("Size", c["size"])
        if k == "stroke":
            c["size"] = spin(1, 250, self._val(k, "size"), " px", w=80)
            pos = QComboBox()
            for v, n in (("outside", "Bên ngoài"), ("inside", "Bên trong"), ("center", "Ở giữa")):
                pos.addItem(n, v)
            pos.setCurrentIndex(max(0, pos.findData(self._val(k, "position"))))
            c["position"] = pos
            f.addRow("Size", c["size"])
            f.addRow("Vị trí", pos)
        if k == "gradient_overlay":
            stops = self._val(k, "stops") or [(0, (0, 0, 0)), (1, (255, 255, 255))]
            c["c1"] = ColorButton(stops[0][1], (60, 22))
            c["c2"] = ColorButton(stops[-1][1], (60, 22))
            c["angle"] = spin(-180, 180, self._val(k, "angle"), "°", w=80)
            st = QComboBox()
            for v, n in (("Lnr ", "Linear"), ("Rdl ", "Radial"), ("Rflc", "Reflected"), ("Dmnd", "Diamond")):
                st.addItem(n, v)
            st.setCurrentIndex(max(0, st.findData(self._val(k, "style"))))
            c["style"] = st
            c["reverse"] = QCheckBox("Đảo")
            c["reverse"].setChecked(bool(self._val(k, "reverse")))
            f.addRow("Màu đầu", c["c1"])
            f.addRow("Màu cuối", c["c2"])
            f.addRow("Kiểu", st)
            f.addRow("Góc", c["angle"])
            f.addRow(c["reverse"])
        return self._wire(k, w, c)

    def _bevel_page(self, w, f, mode):
        """Bevel & Emboss."""
        k, c = "bevel", {}
        for name, lab, items in (("style", "Kiểu", BEVEL_STYLES), ("up", "Hướng", ((True, "Nổi lên"), (False, "Lõm xuống")))):
            q = QComboBox()
            for v, n in items:
                q.addItem(n, v)
            q.setCurrentIndex(max(0, q.findData(self._val(k, name))))
            c[name] = q
            f.addRow(lab, q)
        for name, lab, lo, hi, suf in (("depth", "Depth", 1, 1000, " %"), ("size", "Size", 0, 250, " px"), ("soften", "Soften", 0, 16, " px"),
                                       ("angle", "Góc sáng", -180, 180, "°"), ("altitude", "Độ cao đèn", 0, 90, "°")):
            c[name] = spin(lo, hi, self._val(k, name), suf, w=80)
            f.addRow(lab, c[name])
        for pre, lab in (("hi_", "Vùng sáng"), ("sh_", "Vùng tối")):
            row = QHBoxLayout()
            m = QComboBox()
            for i in range(mode.count()):
                if mode.itemData(i):
                    m.addItem(mode.itemText(i), mode.itemData(i))
            m.setCurrentIndex(max(0, m.findData(self._val(k, pre + "blend"))))
            c[pre + "blend"], c[pre + "color"] = m, ColorButton(self._val(k, pre + "color"))
            c[pre + "opacity"] = spin(0, 100, round(self._val(k, pre + "opacity") * 100), " %", w=70)
            for q in (m, c[pre + "color"], c[pre + "opacity"]):
                row.addWidget(q)
            f.addRow(lab, row)
        return self._wire(k, w, c)

    def _wire(self, k, w, c):
        for wdg in c.values():
            if isinstance(wdg, (QSpinBox, QDoubleSpinBox)):
                wdg.valueChanged.connect(lambda *_, kk=k: self._edit(kk))
            elif isinstance(wdg, QComboBox):
                wdg.currentIndexChanged.connect(lambda *_, kk=k: self._edit(kk))
            elif isinstance(wdg, ColorButton):
                wdg.changed.connect(lambda *_, kk=k: self._edit(kk))
            elif isinstance(wdg, QCheckBox):
                wdg.toggled.connect(lambda *_, kk=k: self._edit(kk))
        self.ctrl[k] = c
        return w

    def _read(self, k):
        c = self.ctrl[k]
        e = {"type": k, "enabled": True}
        for name, w in c.items():
            if isinstance(w, (QSpinBox, QDoubleSpinBox)):
                e[name] = w.value() / (100.0 if name.endswith("opacity") else 1.0)
            elif isinstance(w, QComboBox):
                e[name] = w.currentData()
            elif isinstance(w, ColorButton):
                e[name] = w.color
            elif isinstance(w, QCheckBox):
                e[name] = w.isChecked()
        if k == "gradient_overlay":
            e["stops"] = [(0.0, e.pop("c1")), (1.0, e.pop("c2"))]
            e["alphas"] = [(0, 1.0), (1, 1.0)]
            e["scale"] = 1.0
        if k == "pattern_overlay" and e["pattern"] == self._val(k, "pattern") and self._val(k, "png"):
            e["png"] = self._val(k, "png")
        return e

    def _edit(self, k):
        self.fx[k] = self._read(k)
        it = self.lst.item(self._row(k))
        if it.checkState() != Qt.Checked:
            self.lst.blockSignals(True)
            it.setCheckState(Qt.Checked)
            self.lst.blockSignals(False)
        self.preview(self.effects())

    def _toggled(self, it):
        k = it.data(Qt.UserRole)
        if k == "_blending":
            return
        if it.checkState() == Qt.Checked:
            self.fx[k] = self._read(k)
        else:
            self.fx.pop(k, None)
        self.preview(self.effects())

    def effects(self):
        out = []
        for k in self.ORDER:
            it = self.lst.item(self._row(k))
            if k in self.fx and it.checkState() == Qt.Checked:
                out.append(dict(self.fx[k], enabled=True))
        return out + self.others


__all__ = ["BEVEL_STYLES", "LayerStyleDialog"]
