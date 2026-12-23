"""Watermark Editor kiểu Lightroom Classic (mở từ tab Export → Watermarking → "Sửa...").

Trên: preset watermark · ◀ ▶ đổi ảnh xem trước · Watermark Style (Text / Graphic).
Giữa: ảnh xem trước có watermark (khung nét đứt quanh watermark). Dưới: ô nhập chữ (kiểu Text).
Phải: Image Options · Text Options (font, kiểu, căn lề, màu, bóng đổ) · Watermark Effects (opacity, size,
inset, anchor 9 điểm, xoay). Save / Cancel. Dựng bằng engine/watermark.py — đúng như khi xuất file.
"""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from autoedit.engine import core, watermark as wm
from autoedit.ui.export.form import SECTION_CSS, Section
from autoedit.ui.common.widgets import rgb_to_qimage

CSS = SECTION_CSS + """
QDialog#wmDlg { background:#2b2b2b; }
QLabel { color:#cfcfcf; }
QLabel#muted { color:#8a8a8a; }
QCheckBox { color:#d6d6d6; }
QScrollArea { border:none; background:#2b2b2b; }
QLabel#preview { background:#1e1e1e; border:1px solid #3e3e3e; }
QPlainTextEdit { background:#1f1f1f; color:#e8e8e8; border:1px solid #444; }
QRadioButton { color:#d6d6d6; }
"""
CUSTOM = "__custom__"
PREVIEW_SIDE = 1100
ANCHOR_TIPS = {"tl": "Trên trái", "tc": "Trên giữa", "tr": "Trên phải", "ml": "Giữa trái", "mc": "Chính giữa",
               "mr": "Giữa phải", "bl": "Dưới trái", "bc": "Dưới giữa", "br": "Dưới phải"}


def _slider(lo, hi, suffix=""):
    sl = QSlider(Qt.Horizontal)
    sl.setRange(lo, hi)
    sp = QSpinBox()
    sp.setRange(lo, hi)
    sp.setFixedWidth(64)
    if suffix:
        sp.setSuffix(suffix)
    sl.valueChanged.connect(sp.setValue)
    sp.valueChanged.connect(sl.setValue)
    return sl, sp


class WatermarkEditor(QDialog):
    def __init__(self, spec=None, name=None, user_wms=None, samples=None, logo_path=None, parent=None):
        super().__init__(parent)
        self.setObjectName("wmDlg")
        self.setStyleSheet(CSS)
        self.setWindowTitle("Watermark Editor — Sửa watermark")
        self.resize(1380, 860)
        self.user_wms = dict(user_wms or {})
        self.samples = [p for p in (samples or []) if p and os.path.isfile(p)]
        self.si = 0
        self.logo_path = logo_path
        self.saved_name = None
        self._img_cache = {}
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._render)

        outer = QVBoxLayout(self)
        self._ui_top(outer)
        body = QHBoxLayout()
        self._ui_preview(body)
        self._ui_options(body)
        outer.addLayout(body, 1)

        self._ui_bottom(outer)
        self._reload_presets(name)
        start = wm.spec_of(spec)
        if name and name in self.user_wms:
            start = wm.spec_of(self.user_wms[name])
        elif name and name in wm.BUILTIN:
            start = wm.spec_of(wm.BUILTIN[name])
        self.load(start)
        from autoedit.ui.common import smooth
        smooth.apply_all(self)

    def _ui_top(self, outer):
        """Hàng trên: preset, đổi ảnh xem thử, kiểu chữ / logo."""
        top = QHBoxLayout()
        self.c_preset = QComboBox()
        self.c_preset.setMinimumWidth(260)
        self.c_preset.activated.connect(self._preset_chosen)
        top.addWidget(self.c_preset)
        self.b_del = QPushButton("Xoá preset")
        self.b_del.clicked.connect(self._preset_delete)
        top.addWidget(self.b_del)
        top.addStretch(1)
        self.b_prev = QPushButton("◀")
        self.b_next = QPushButton("▶")
        for b, d in ((self.b_prev, -1), (self.b_next, 1)):
            b.setFixedWidth(34)
            b.setToolTip("Xem trước trên ảnh khác trong các ảnh đang xuất")
            b.clicked.connect(lambda _c=False, d=d: self._step(d))
            top.addWidget(b)
        self.l_count = QLabel()
        self.l_count.setObjectName("muted")
        top.addWidget(self.l_count)
        top.addSpacing(30)
        top.addWidget(QLabel("Watermark Style:"))
        self.r_text = QRadioButton("Text")
        self.r_graphic = QRadioButton("Graphic")
        self.g_style = QButtonGroup(self)
        for r in (self.r_text, self.r_graphic):
            self.g_style.addButton(r)
            r.toggled.connect(self._changed)
            top.addWidget(r)
        outer.addLayout(top)

    def _ui_preview(self, body):
        """Ảnh xem thử và ô gõ chữ."""
        mid = QVBoxLayout()
        self.preview = QLabel()
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(640, 420)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        mid.addWidget(self.preview, 1)
        self.e_text = QPlainTextEdit()
        self.e_text.setPlaceholderText("Nội dung watermark chữ (nhiều dòng được), vd: © CES 2026")
        self.e_text.setFixedHeight(70)
        self.e_text.textChanged.connect(self._changed)
        mid.addWidget(self.e_text)
        body.addLayout(mid, 1)

    def _ui_options(self, body):
        """Cột tuỳ chọn: ảnh logo, chữ, hiệu ứng."""
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 4, 0)
        rv.setSpacing(0)
        self._build_image(rv)
        self._build_text(rv)
        self._build_effects(rv)
        rv.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(right)
        sc.setFixedWidth(380)
        body.addWidget(sc)

    def _ui_bottom(self, outer):
        """Dòng thông tin, Save, Cancel."""
        bottom = QHBoxLayout()
        self.l_info = QLabel("")
        self.l_info.setObjectName("muted")
        bottom.addWidget(self.l_info, 1)
        b_save = QPushButton("Save")
        b_save.setDefault(True)
        b_save.clicked.connect(self._save)
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        for b in (b_save, b_cancel):
            b.setMinimumWidth(90)
            bottom.addWidget(b)
        outer.addLayout(bottom)

    # ================================================== các mục bên phải
    def _build_image(self, rv):
        s = self.sec_image = Section("Image Options — Ảnh logo")
        self.l_img = QLabel()
        self.l_img.setWordWrap(True)
        self.l_img.setObjectName("muted")
        b = QPushButton("Choose...")
        b.setToolTip("Chọn ảnh PNG (nên có nền trong suốt) hoặc JPG")
        b.clicked.connect(self._choose_image)
        b2 = QPushButton("Logo CES")
        b2.setToolTip("Dùng logo CES trong Cài đặt")
        b2.clicked.connect(lambda: self._set_image("@logo"))
        s.row(None, self.l_img)
        s.row(None, b, b2, stretch_last=False)
        self._image = "@logo"
        rv.addWidget(s)

    def _build_text(self, rv):
        s = self.sec_text = Section("Text Options — Chữ")
        self.c_font = QComboBox()
        self.c_font.setEditable(False)
        self.c_font.setMaxVisibleItems(25)
        self.c_style = QComboBox()
        s.row("Font:", self.c_font)
        s.row("Style:", self.c_style)
        self.c_font.currentIndexChanged.connect(self._font_changed)
        self.c_style.currentIndexChanged.connect(self._changed)
        self.g_align = QButtonGroup(self)
        h = []
        for k, t in (("left", "Left"), ("center", "Center"), ("right", "Right")):
            r = QRadioButton(t)
            r.setProperty("key", k)
            self.g_align.addButton(r)
            r.toggled.connect(self._changed)
            h.append(r)
        s.row("Align:", *h, stretch_last=False)
        self.b_color = QPushButton()
        self.b_color.setFixedSize(44, 22)
        self.b_color.clicked.connect(self._pick_color)
        self._color = "#ffffff"
        s.row("Color:", self.b_color, stretch_last=False)
        self.k_shadow = QCheckBox("Shadow (bóng đổ)")
        self.k_shadow.toggled.connect(self._changed)
        s.row("", self.k_shadow)
        self.sh = {}
        for key, label, lo, hi, suf in (("shadow_opacity", "Opacity:", 0, 100, ""), ("shadow_offset", "Offset:", 0, 100, ""),
                                        ("shadow_radius", "Radius:", 0, 100, ""), ("shadow_angle", "Angle:", -180, 180, "°")):
            sl, sp = _slider(lo, hi, suf)
            sp.valueChanged.connect(self._changed)
            s.row(label, sl, sp)
            self.sh[key] = sp
        rv.addWidget(s)

    def _build_effects(self, rv):
        s = Section("Watermark Effects — Hiệu ứng")
        sl, self.s_opacity = _slider(0, 100)
        self.s_opacity.valueChanged.connect(self._changed)
        s.row("Opacity:", sl, self.s_opacity)
        self.g_size = QButtonGroup(self)
        self.r_prop = QRadioButton("Proportional (theo % bề rộng ảnh)")
        self.r_fit = QRadioButton("Fit (vừa khít ảnh)")
        self.r_fill = QRadioButton("Fill (phủ kín ảnh)")
        for r, k in ((self.r_prop, "proportional"), (self.r_fit, "fit"), (self.r_fill, "fill")):
            r.setProperty("key", k)
            self.g_size.addButton(r)
            r.toggled.connect(self._changed)
        s.row("Size:", self.r_prop)
        sl, self.s_size = _slider(1, 100, " %")
        self.s_size.valueChanged.connect(self._changed)
        s.row("", sl, self.s_size)
        s.row("", self.r_fit)
        s.row("", self.r_fill)
        s.row(None, QLabel("Inset (khoảng cách tới mép ảnh)"))
        sl, self.s_ih = _slider(0, 50, " %")
        self.s_ih.valueChanged.connect(self._changed)
        s.row("Horizontal:", sl, self.s_ih)
        sl, self.s_iv = _slider(0, 50, " %")
        self.s_iv.valueChanged.connect(self._changed)
        s.row("Vertical:", sl, self.s_iv)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.g_anchor = QButtonGroup(self)
        for i, a in enumerate(wm.ANCHORS):
            r = QRadioButton()
            r.setProperty("key", a)
            r.setToolTip(ANCHOR_TIPS[a])
            self.g_anchor.addButton(r)
            r.toggled.connect(self._changed)
            grid.addWidget(r, i // 3, i % 3)
        aw = QWidget()
        aw.setLayout(grid)
        b_l = QPushButton("↶")
        b_l.setToolTip("Xoay 90° ngược chiều kim đồng hồ")
        b_r = QPushButton("↷")
        b_r.setToolTip("Xoay 90° theo chiều kim đồng hồ")
        for b, d in ((b_l, -90), (b_r, 90)):
            b.setFixedWidth(36)
            b.clicked.connect(lambda _c=False, d=d: self._rotate(d))
        self._rot = 0
        self.l_rot = QLabel("0°")
        s.row("Anchor:", aw, QLabel("   Rotate:"), b_l, b_r, self.l_rot, stretch_last=False)
        rv.addWidget(s)

    # ================================================== font
    def _fill_fonts(self, family=None):
        idx = wm.font_index()
        self.c_font.blockSignals(True)
        self.c_font.clear()
        self.c_font.addItem("(mặc định của máy)", "")
        for fam in idx:
            self.c_font.addItem(fam, fam)
        i = self.c_font.findData(family or "")
        self.c_font.setCurrentIndex(max(0, i))
        self.c_font.blockSignals(False)

    def _fill_styles(self, style=None):
        styles = list(wm.font_index().get(self.c_font.currentData() or "", {}) or ["Regular", "Bold"])
        self.c_style.blockSignals(True)
        self.c_style.clear()
        for st in styles:
            self.c_style.addItem(st, st)
        i = self.c_style.findData(style) if style else -1
        if i < 0:
            i = max(0, self.c_style.findData("Regular"))
        self.c_style.setCurrentIndex(i)
        self.c_style.blockSignals(False)

    def _font_changed(self, _i):
        self._fill_styles(self.c_style.currentData())
        self._changed()

    # ================================================== nạp / đọc
    def load(self, spec):
        self._loading = True
        s = wm.spec_of(spec)
        (self.r_text if s["style"] == "text" else self.r_graphic).setChecked(True)
        self._set_image(s["image"], refresh=False)
        self.e_text.setPlainText(s["text"])
        self._fill_fonts(s["font"])
        self._fill_styles(s["font_style"])
        for b in self.g_align.buttons():
            b.setChecked(b.property("key") == s["align"])
        self._set_color(s["color"])
        self.k_shadow.setChecked(bool(s["shadow_on"]))
        for k, sp in self.sh.items():
            sp.setValue(int(s[k]))
        self.s_opacity.setValue(int(s["opacity"]))
        for b in self.g_size.buttons():
            b.setChecked(b.property("key") == s["size_mode"])
        self.s_size.setValue(int(round(s["size"])))
        self.s_ih.setValue(int(round(s["inset_h"])))
        self.s_iv.setValue(int(round(s["inset_v"])))
        for b in self.g_anchor.buttons():
            b.setChecked(b.property("key") == s["anchor"])
        self._rot = int(s["rotate"]) % 360
        self._loading = False
        self._changed()

    def spec(self):
        b = self.g_align.checkedButton()
        z = self.g_size.checkedButton()
        a = self.g_anchor.checkedButton()
        return wm.spec_of({
            "style": "text" if self.r_text.isChecked() else "graphic",
            "image": self._image, "text": self.e_text.toPlainText(),
            "font": self.c_font.currentData() or "", "font_style": self.c_style.currentData() or "Regular",
            "align": b.property("key") if b else "center", "color": self._color,
            "shadow_on": self.k_shadow.isChecked(), **{k: sp.value() for k, sp in self.sh.items()},
            "opacity": self.s_opacity.value(), "size_mode": z.property("key") if z else "proportional",
            "size": self.s_size.value(), "inset_h": self.s_ih.value(), "inset_v": self.s_iv.value(),
            "anchor": a.property("key") if a else "tc", "rotate": self._rot})

    # ================================================== thao tác
    def _changed(self, *_a):
        if self._loading:
            return
        text = self.r_text.isChecked()
        self.sec_text.setEnabled(text)
        self.e_text.setEnabled(text)
        self.sec_image.setEnabled(not text)
        shadow = self.k_shadow.isChecked()
        for sp in self.sh.values():
            sp.setEnabled(shadow)
        self.s_size.setEnabled(self.r_prop.isChecked())
        self.l_rot.setText(f"{self._rot}°")
        if self.c_preset.currentData() != CUSTOM and not self._is_saved_spec():
            self.c_preset.setCurrentIndex(0)          # đã sửa -> "Tuỳ chỉnh" (như LrC: Custom)
        self.timer.start()

    def _is_saved_spec(self):
        k = self.c_preset.currentData()
        ref = self.user_wms.get(k) or wm.BUILTIN.get(k)
        return ref is not None and wm.spec_of(ref) == self.spec()

    def _rotate(self, d):
        self._rot = (self._rot + d) % 360
        self._changed()

    def _set_image(self, path, refresh=True):
        self._image = path or "@logo"
        shown = "Logo CES (trong Cài đặt)" if self._image == "@logo" else os.path.basename(self._image)
        self.l_img.setText(shown)
        self.l_img.setToolTip("" if self._image == "@logo" else self._image)
        if refresh:
            self._changed()

    def _choose_image(self):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh PNG hoặc JPG làm watermark", "",
                                           "Ảnh (*.png *.jpg *.jpeg)")
        if p:
            self._set_image(p)

    def _set_color(self, c):
        self._color = QColor(c).name() if QColor(c).isValid() else "#ffffff"
        self.b_color.setStyleSheet(f"background:{self._color}; border:1px solid #777;")

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._color), self, "Màu chữ")
        if c.isValid():
            self._set_color(c.name())
            self._changed()

    def _step(self, d):
        if self.samples:
            self.si = (self.si + d) % len(self.samples)
            self._render()

    # ================================================== xem trước
    def _sample_rgb(self):
        if not self.samples:
            return np.full((680, 1020, 3), 0.35, np.float32)
        p = self.samples[self.si]
        if p not in self._img_cache:
            try:
                self._img_cache[p] = core.load_rgb(p, PREVIEW_SIDE)
            except Exception:  # noqa: BLE001
                self._img_cache[p] = np.full((680, 1020, 3), 0.35, np.float32)
        return self._img_cache[p]

    def _render(self):
        rgb = self._sample_rgb()
        out, box = wm.apply(rgb, self.spec(), self.logo_path)
        pm = QPixmap.fromImage(rgb_to_qimage(out))
        avail = self.preview.size()
        f = min(avail.width() / pm.width(), avail.height() / pm.height(), 1.0)
        pm = pm.scaled(int(pm.width() * f), int(pm.height() * f), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if box:
            p = QPainter(pm)
            pen = QPen(QColor(255, 255, 255, 220), 1, Qt.DashLine)
            p.setPen(pen)
            x, y, w, h = (v * f for v in box)
            p.drawRect(QRectF(x, y, w, h))
            p.end()
        self.preview.setPixmap(pm)
        n = len(self.samples)
        self.l_count.setText(f"{self.si + 1}/{n}" if n else "")
        self.b_prev.setEnabled(n > 1)
        self.b_next.setEnabled(n > 1)
        self.l_info.setText(os.path.basename(self.samples[self.si]) if n else "Không có ảnh xem trước")
        if not box:
            self.l_info.setText(self.l_info.text() + " · (watermark trống: chưa có chữ / chưa chọn ảnh)")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.timer.start()

    # ================================================== preset
    def _reload_presets(self, select=None):
        self.c_preset.blockSignals(True)
        self.c_preset.clear()
        self.c_preset.addItem("Tuỳ chỉnh (Custom)", CUSTOM)
        for n in wm.BUILTIN:
            self.c_preset.addItem(f"★ {n}", n)
        for n in sorted(self.user_wms):
            self.c_preset.addItem(n, n)
        i = self.c_preset.findData(select) if select else 0
        self.c_preset.setCurrentIndex(max(0, i))
        self.c_preset.blockSignals(False)
        self.b_del.setEnabled(self.c_preset.currentData() in self.user_wms)

    def _preset_chosen(self, _i):
        k = self.c_preset.currentData()
        self.b_del.setEnabled(k in self.user_wms)
        ref = self.user_wms.get(k) or wm.BUILTIN.get(k)
        if ref is not None:
            self.load(ref)
            self.c_preset.setCurrentIndex(self.c_preset.findData(k))

    def _preset_delete(self):
        k = self.c_preset.currentData()
        if k in self.user_wms and QMessageBox.question(self, "Watermark", f"Xoá watermark “{k}”?") == QMessageBox.Yes:
            self.user_wms.pop(k)
            self._reload_presets()

    def _save(self):
        k = self.c_preset.currentData()
        name = k if k in self.user_wms else ""
        name, ok = QInputDialog.getText(self, "Lưu watermark", "Tên watermark:", text=name or "Watermark của tôi")
        name = (name or "").strip()
        if not ok or not name:
            return
        if name in wm.BUILTIN:
            QMessageBox.information(self, "Watermark", "Tên này trùng watermark có sẵn, hãy đặt tên khác.")
            return
        self.user_wms[name] = self.spec()
        self.saved_name = name
        self.accept()
