"""Watermark Editor kiểu Lightroom Classic (mở từ tab Export → Watermarking → "Sửa...").

Trên: preset watermark · ◀ ▶ đổi ảnh xem trước · Watermark Style (Text / Graphic).
Giữa: ảnh xem thử (watermark_stage.py), kéo logo để đặt chỗ và đổi cỡ. Dưới: ô nhập chữ (kiểu Text).
Phải: các logo trên ảnh · ảnh logo · chữ · cỡ · vị trí · hiệu ứng · lặp kín ảnh. Save / Cancel.
Dựng bằng engine/watermark.py, đúng như khi xuất file. Các ô nhập luôn thuộc về logo đang chọn (self.marks[self.mi]).
"""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from autoedit.engine import core, watermark as wm
from autoedit.ui.common.widgets import rgb_to_qimage
from autoedit.ui.export.form import SECTION_CSS, Section
from autoedit.ui.export.watermark_stage import Stage

CSS = SECTION_CSS + """
QDialog#wmDlg { background:#2b2b2b; }
QLabel { color:#cfcfcf; }
QLabel#muted { color:#8a8a8a; }
QCheckBox { color:#d6d6d6; }
QScrollArea { border:none; background:#2b2b2b; }
QPlainTextEdit { background:#1f1f1f; color:#e8e8e8; border:1px solid #444; }
QRadioButton { color:#d6d6d6; }
"""
CUSTOM = "__custom__"
PREVIEW_SIDE = 1100
ANCHOR_TIPS = {"tl": "Trên trái", "tc": "Trên giữa", "tr": "Trên phải", "ml": "Giữa trái", "mc": "Chính giữa",
               "mr": "Giữa phải", "bl": "Dưới trái", "bc": "Dưới giữa", "br": "Dưới phải"}


MAX_MARKS = 8
SIDES = [("width", "Bề rộng ảnh"), ("height", "Bề cao ảnh"), ("long", "Cạnh dài"), ("short", "Cạnh ngắn")]
UNITS = [("%", "%"), ("px", "px")]


class Num:
    """Thanh kéo đi cùng ô số. dec: số chữ số lẻ."""

    def __init__(self, lo, hi, suffix="", dec=0, on=None):
        self.sl, self.sp = QSlider(Qt.Horizontal), QDoubleSpinBox()
        self.sp.setFixedWidth(82)
        self.span(lo, hi, suffix, dec)
        self.sl.valueChanged.connect(self._slid)
        self.sp.valueChanged.connect(self._typed)
        if on:
            self.sp.valueChanged.connect(on)

    def span(self, lo, hi, suffix="", dec=0):
        for w in (self.sl, self.sp):
            w.blockSignals(True)
        self.dec, self.k = dec, 10 ** dec
        self.sp.setDecimals(dec)
        self.sp.setRange(lo, hi)
        self.sp.setSuffix(suffix)
        self.sl.setRange(int(lo * self.k), int(hi * self.k))
        for w in (self.sl, self.sp):
            w.blockSignals(False)

    def _slid(self, v):
        if round(self.sp.value() * self.k) != v:
            self.sp.setValue(v / self.k)

    def _typed(self, v):
        self.sl.setValue(round(v * self.k))

    def value(self):
        return round(self.sp.value(), self.dec) if self.dec else int(round(self.sp.value()))

    def setValue(self, v):
        self.sp.setValue(v)

    def setEnabled(self, on):
        self.sl.setEnabled(on)
        self.sp.setEnabled(on)


def _pick(box, key):
    box.setCurrentIndex(max(0, box.findData(key)))


class WatermarkEditor(QDialog):
    def __init__(self, spec=None, name=None, user_wms=None, samples=None, logo_path=None, parent=None, out_width=None):
        """out_width(đường dẫn): bề rộng ảnh sẽ xuất (px), để cỡ tính bằng px hiện đúng tỉ lệ trên ảnh xem thử."""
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
        self.out_width = out_width
        self.marks, self.mi = [wm.spec_of({})], 0
        self._img_cache, self._wide = {}, {}
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(15)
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
        self.preview = Stage()
        self.preview.picked.connect(self._pick_mark)
        self.preview.grabbed.connect(self._grab)
        self.preview.moved.connect(self._drag_to)
        self.preview.resized.connect(self._drag_size)
        mid.addWidget(self.preview, 1)
        self.e_text = QPlainTextEdit()
        self.e_text.setPlaceholderText("Nội dung watermark chữ (nhiều dòng được), vd: © CES 2026")
        self.e_text.setFixedHeight(70)
        self.e_text.textChanged.connect(self._changed)
        mid.addWidget(self.e_text)
        body.addLayout(mid, 1)

    def _ui_options(self, body):
        """Cột tuỳ chọn của logo đang chọn."""
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 4, 0)
        rv.setSpacing(0)
        for build in (self._build_marks, self._build_image, self._build_text, self._build_size, self._build_place, self._build_effects,
                      self._build_tile):
            build(rv)
        rv.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(right)
        sc.setFixedWidth(430)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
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
    def _button(self, text, tip, fn):
        b = QPushButton(text)
        b.setAutoDefault(False)
        b.setToolTip(tip)
        b.clicked.connect(lambda _c=False: fn())
        return b

    def _build_marks(self, rv):
        s = Section("Các logo trên ảnh")
        self.c_mark = QComboBox()
        self.c_mark.setToolTip("Logo đang sửa. Bấm thẳng vào logo trên ảnh cũng chọn được")
        self.c_mark.activated.connect(self._pick_mark)
        self.c_mark.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.b_drop = self._button("Bỏ", "Bỏ logo đang sửa", self._drop)
        s.row("Đang sửa:", self.c_mark, self.b_drop).setStretch(0, 1)
        self.b_add = self._button("Thêm logo", "Gắn thêm một logo nữa lên ảnh", lambda: self._add({"style": "graphic", "anchor": "br"}))
        self.b_addt = self._button("Thêm chữ", "Gắn thêm một dòng chữ", lambda: self._add({"style": "text", "anchor": "bl", "size": 18}))
        self.b_dup = self._button("Nhân đôi", "Thêm một bản giống hệt logo đang sửa", lambda: self._add(self.mark(), 4))
        s.row(None, self.b_add, self.b_addt, self.b_dup, stretch_last=False)
        rv.addWidget(s)

    def _build_image(self, rv):
        s = self.sec_image = Section("Image Options — Ảnh logo")
        self._images, self.l_images = {"image": "@logo", "image_tall": "", "image_bright": ""}, {}
        for key, label, tip in (("image", "Logo:", "Ảnh PNG (nên có nền trong suốt) hoặc JPG"),
                                ("image_tall", "Ảnh dọc:", "Logo riêng cho ảnh chụp dọc. Để trống thì dùng logo chính"),
                                ("image_bright", "Nền sáng:", "Logo riêng khi chỗ gắn có nền sáng, ví dụ logo màu tối. Để trống thì dùng logo chính")):
            lab = self.l_images[key] = QLabel()
            lab.setObjectName("muted")
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            other = self._button("Logo CES", "Dùng logo CES trong Cài đặt", lambda: self._set_image("@logo")) if key == "image" else \
                self._button("Bỏ", "Dùng lại logo chính", lambda key=key: self._set_image("", key))
            s.row(label, lab, self._button("Choose...", tip, lambda key=key: self._choose_image(key)), other).setStretch(0, 1)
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
            n = self.sh[key] = Num(lo, hi, suf, on=self._changed)
            s.row(label, n.sl, n.sp)
        rv.addWidget(s)

    def _build_size(self, rv):
        s = Section("Cỡ")
        self.g_size = QButtonGroup(self)
        self.r_prop, self.r_fit, self.r_fill = QRadioButton("Proportional (tự chọn)"), QRadioButton("Fit (vừa khít ảnh)"), QRadioButton("Fill (phủ kín ảnh)")
        for r, k in ((self.r_prop, "proportional"), (self.r_fit, "fit"), (self.r_fill, "fill")):
            r.setProperty("key", k)
            self.g_size.addButton(r)
            r.toggled.connect(self._changed)
        s.row("Size:", self.r_prop)
        self.s_size = Num(1, 100, " %", 1, self._changed)
        s.row("", self.s_size.sl, self.s_size.sp)
        self.c_by, self.c_unit = QComboBox(), QComboBox()
        for box, items, tip in ((self.c_by, SIDES, "Cỡ logo tính theo cạnh nào. Cạnh dài / Cạnh ngắn: ảnh ngang và ảnh dọc có logo bằng nhau"),
                                (self.c_unit, UNITS, "px: cỡ cố định trên ảnh đã đổi cỡ lúc xuất, ảnh to nhỏ gì logo vẫn bằng đó")):
            for k, t in items:
                box.addItem(t, k)
            box.setToolTip(tip)
            box.activated.connect(self._reunit)
        s.row("Theo:", self.c_by, self.c_unit, stretch_last=False)
        s.row("", self.r_fit)
        s.row("", self.r_fill)
        rv.addWidget(s)

    def _build_place(self, rv):
        s = Section("Vị trí")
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
        self.r_free = QRadioButton("Tự do")
        self.r_free.setProperty("key", "free")
        self.r_free.setToolTip("Đặt vào chỗ bất kỳ. Kéo logo trên ảnh là tự chuyển sang kiểu này")
        self.g_anchor.addButton(self.r_free)
        self.r_free.toggled.connect(self._changed)
        s.row("Anchor:", aw, self.r_free, stretch_last=False)
        self.s_ih, self.s_iv = Num(0, 50, " %", 1, self._changed), Num(0, 50, " %", 1, self._changed)
        self.s_x, self.s_y = Num(0, 100, " %", 1, self._changed), Num(0, 100, " %", 1, self._changed)
        for t, n in (("Cách ngang:", self.s_ih), ("Cách dọc:", self.s_iv), ("Tâm ngang:", self.s_x), ("Tâm dọc:", self.s_y)):
            s.row(t, n.sl, n.sp)
        rv.addWidget(s)

    def _build_effects(self, rv):
        s = Section("Watermark Effects — Hiệu ứng")
        self.s_opacity = Num(0, 100, " %", on=self._changed)
        s.row("Opacity:", self.s_opacity.sl, self.s_opacity.sp)
        self.c_blend = QComboBox()
        for k, (t, _f) in wm.BLENDS.items():
            self.c_blend.addItem(t, k)
        self.c_blend.setToolTip("Cách logo hoà vào ảnh. Multiply bỏ nền trắng của logo JPG, Screen bỏ nền đen")
        self.c_blend.currentIndexChanged.connect(self._changed)
        s.row("Hoà vào ảnh:", self.c_blend)
        self.s_angle = Num(-180, 180, "°", 1, self._changed)
        s.row("Xoay:", self.s_angle.sl, self.s_angle.sp)
        self._rot = 0
        self.l_rot = QLabel("0°")
        s.row("Xoay 90°:", self._button("↶", "Xoay 90° ngược chiều kim đồng hồ", lambda: self._rotate(-90)),
              self._button("↷", "Xoay 90° theo chiều kim đồng hồ", lambda: self._rotate(90)), self.l_rot, stretch_last=False)
        rv.addWidget(s)

    def _build_tile(self, rv):
        s = Section("Lặp kín ảnh")
        self.k_tile = QCheckBox("Lặp logo này khắp ảnh")
        self.k_tile.setToolTip("Dùng cho ảnh xem trước gửi khách: khó cắt bỏ logo")
        self.k_shift = QCheckBox("Hàng so le")
        for k in (self.k_tile, self.k_shift):
            k.toggled.connect(self._changed)
        s.row("", self.k_tile)
        self.s_gap = Num(0, 400, " %", on=self._changed)
        self.s_gap.sp.setToolTip("Khoảng hở giữa hai logo, tính theo cỡ logo")
        s.row("Khoảng hở:", self.s_gap.sl, self.s_gap.sp)
        s.row("", self.k_shift)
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
        """Nạp cả bộ watermark, chọn cái đầu tiên."""
        s = wm.spec_of(spec)
        self.marks = [{**wm.spec_of(m), "more": []} for m in (s, *s["more"])]
        self.mi = 0
        self._show_mark()

    def _show_mark(self):
        """Đưa logo đang chọn lên các ô nhập."""
        self._loading = True
        s = self.marks[self.mi]
        (self.r_text if s["style"] == "text" else self.r_graphic).setChecked(True)
        for k in self._images:
            self._set_image(s[k], k, refresh=False)
        self.e_text.setPlainText(s["text"])
        self._fill_fonts(s["font"])
        self._fill_styles(s["font_style"])
        self._set_color(s["color"])
        self.k_shadow.setChecked(bool(s["shadow_on"]))
        for group, key in ((self.g_align, "align"), (self.g_size, "size_mode"), (self.g_anchor, "anchor")):
            for b in group.buttons():
                b.setChecked(b.property("key") == s[key])
        for box, key in ((self.c_by, "size_by"), (self.c_unit, "unit"), (self.c_blend, "blend")):
            _pick(box, s[key])
        self._spans()
        for n, key in (*((n, k) for k, n in self.sh.items()), (self.s_opacity, "opacity"), (self.s_size, "size"), (self.s_ih, "inset_h"),
                       (self.s_iv, "inset_v"), (self.s_x, "pos_x"), (self.s_y, "pos_y"), (self.s_angle, "angle"), (self.s_gap, "tile_gap")):
            n.setValue(s[key])
        self.k_tile.setChecked(bool(s["tile"]))
        self.k_shift.setChecked(bool(s["tile_shift"]))
        self._rot = int(s["rotate"]) % 360
        self._loading = False
        self._changed()

    def _spans(self):
        """Khoảng của các thanh cỡ, khoảng cách theo đơn vị đang chọn."""
        px = self.c_unit.currentData() == "px"
        self.s_size.span(*((8, 6000, " px") if px else (1, 100, " %", 1)))
        for n in (self.s_ih, self.s_iv):
            n.span(*((0, 2000, " px") if px else (0, 50, " %", 1)))

    def mark(self):
        """Logo đang sửa, đọc từ các ô nhập."""
        key = lambda g, d: g.checkedButton().property("key") if g.checkedButton() else d       # noqa: E731
        return wm.spec_of({
            "style": "text" if self.r_text.isChecked() else "graphic", **self._images,
            "text": self.e_text.toPlainText(), "font": self.c_font.currentData() or "", "font_style": self.c_style.currentData() or "Regular",
            "align": key(self.g_align, "center"), "color": self._color,
            "shadow_on": self.k_shadow.isChecked(), **{k: n.value() for k, n in self.sh.items()},
            "opacity": self.s_opacity.value(), "blend": self.c_blend.currentData(), "size_mode": key(self.g_size, "proportional"),
            "size": self.s_size.value(), "size_by": self.c_by.currentData(), "unit": self.c_unit.currentData(),
            "inset_h": self.s_ih.value(), "inset_v": self.s_iv.value(), "anchor": key(self.g_anchor, "tc"),
            "pos_x": self.s_x.value(), "pos_y": self.s_y.value(), "rotate": self._rot, "angle": self.s_angle.value(),
            "tile": self.k_tile.isChecked(), "tile_gap": self.s_gap.value(), "tile_shift": self.k_shift.isChecked()})

    def spec(self):
        """Cả bộ watermark, để lưu và để xuất."""
        return {**self.marks[0], "more": [dict(m) for m in self.marks[1:]]}

    # ================================================== nhiều logo
    def _pick_mark(self, i):
        if i != self.mi and 0 <= i < len(self.marks):
            self.mi = i
            self._show_mark()

    def _add(self, spec, shift=0):
        """Thêm một logo. shift: dời đi vài % để bản nhân đôi không nằm chồng lên bản gốc."""
        m = {**wm.spec_of(spec), "more": []}
        if shift:
            self._render()                             # khung trên ảnh có thể là của lần dựng trước
        if shift and self.preview.boxes[self.mi]:
            x, y, w, h = self.preview.boxes[self.mi]
            m.update(anchor="free", pos_x=round(min(100, max(0, (x + w / 2) * 100 + shift)), 1), pos_y=round(min(100, max(0, (y + h / 2) * 100 + shift)), 1))
        self.marks.append(m)
        self.mi = len(self.marks) - 1
        self._show_mark()

    def _drop(self):
        self.marks.pop(self.mi)
        self.mi = max(0, self.mi - 1)
        self._show_mark()

    def _list_marks(self):
        self.c_mark.blockSignals(True)
        self.c_mark.clear()
        for i, m in enumerate(self.marks):
            name = "Chữ: " + (" ".join(m["text"].split()) or "(trống)")[:28] if m["style"] == "text" else self._image_name(m["image"])
            self.c_mark.addItem(f"{i + 1}. {name}")
        self.c_mark.setCurrentIndex(self.mi)
        self.c_mark.blockSignals(False)
        self.c_mark.setToolTip(self.c_mark.currentText() + "\nBấm thẳng vào logo trên ảnh cũng chọn được")
        for b in (self.b_add, self.b_addt, self.b_dup):
            b.setEnabled(len(self.marks) < MAX_MARKS)
        self.b_drop.setEnabled(len(self.marks) > 1)

    # ================================================== kéo trên ảnh
    def _grab(self):
        """Bắt đầu kéo. Fit, Fill không có cỡ riêng, nên đổi góc thì tính từ cỡ đang thấy."""
        self._size0 = self._seen_size() if not self.r_prop.isChecked() else self.s_size.value()

    def _seen_size(self):
        """Cỡ đang thấy trên ảnh, theo cạnh và đơn vị đang chọn."""
        b, (w, h) = self.preview.boxes[self.mi], self._out_size()
        by = self.c_by.currentData()
        px = b[3] * h if by == "height" else b[2] * w
        return px if self.c_unit.currentData() == "px" else px / self._side(by, w, h) * 100

    def _drag_to(self, x, y):
        self._loading = True
        self.r_free.setChecked(True)
        self.s_x.setValue(x)
        self.s_y.setValue(y)
        self._loading = False
        self._changed()

    def _drag_size(self, ratio):
        self._loading = True
        self.r_prop.setChecked(True)
        self.s_size.setValue(self._size0 * ratio)
        self._loading = False
        self._changed()

    # ================================================== đơn vị
    @staticmethod
    def _side(by, w, h):
        return {"height": h, "long": max(w, h), "short": min(w, h)}.get(by, w)

    def _out_size(self):
        """Cỡ (px) của ảnh đang xem khi xuất ra."""
        h, w = self._sample_rgb().shape[:2]
        p = self.samples[self.si] if self.samples else None
        if p and p not in self._wide and self.out_width:
            self._wide[p] = self.out_width(p)
        k = (self._wide.get(p) or w) / w
        return w * k, h * k

    def _reunit(self, _i=0):
        """Đổi đơn vị hoặc cạnh: đổi số theo để logo trên ảnh không nhảy cỡ."""
        old, (w, h) = self.marks[self.mi], self._out_size()
        by, unit = self.c_by.currentData(), self.c_unit.currentData()
        size, ih, iv = old["size"], old["inset_h"], old["inset_v"]
        if old["unit"] != "px":
            size, ih, iv = size / 100 * self._side(old["size_by"], w, h), ih / 100 * w, iv / 100 * h
        mk = wm.build_mark(old, self.logo_path)
        if mk is not None and (old["size_by"] == "height") != (by == "height"):
            size *= mk.shape[0] / mk.shape[1] if by == "height" else mk.shape[1] / mk.shape[0]
        if unit != "px":
            size, ih, iv = size / self._side(by, w, h) * 100, ih / w * 100, iv / h * 100
        self._loading = True
        self._spans()
        for n, v in ((self.s_size, size), (self.s_ih, ih), (self.s_iv, iv)):
            n.setValue(v)
        self._loading = False
        self._changed()

    # ================================================== thao tác
    def _changed(self, *_a):
        if self._loading:
            return
        self.marks[self.mi] = self.mark()
        self._list_marks()
        text = self.r_text.isChecked()
        self.sec_text.setVisible(text)
        self.e_text.setVisible(text)
        self.sec_image.setVisible(not text)
        shadow = self.k_shadow.isChecked()
        for sp in self.sh.values():
            sp.setEnabled(shadow)
        for w in (self.s_size, self.c_by):
            w.setEnabled(self.r_prop.isChecked())
        free = self.r_free.isChecked()
        for n, on in ((self.s_ih, not free), (self.s_iv, not free), (self.s_x, free), (self.s_y, free), (self.s_gap, self.k_tile.isChecked()),
                      (self.k_shift, self.k_tile.isChecked())):
            n.setEnabled(on)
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

    @staticmethod
    def _image_name(path):
        return "Logo CES (trong Cài đặt)" if path in ("", "@logo") else os.path.basename(path)

    def _set_image(self, path, key="image", refresh=True):
        self._images[key] = path or ("@logo" if key == "image" else "")
        lab, p = self.l_images[key], self._images[key]
        lab.setText(lab.fontMetrics().elidedText(self._image_name(p) if p else "(như logo chính)", Qt.ElideMiddle, 150))
        lab.setToolTip("" if p in ("", "@logo") else p)
        if refresh:
            self._changed()

    def _choose_image(self, key="image"):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh PNG hoặc JPG làm watermark", "",
                                           "Ảnh (*.png *.jpg *.jpeg)")
        if p:
            self._set_image(p, key)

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
        rgb = self._sample_rgb().copy()
        h, w = rgb.shape[:2]
        boxes = wm.put(rgb, wm.scaled(self.spec(), w / self._out_size()[0]), self.logo_path)
        self.preview.show_image(QPixmap.fromImage(rgb_to_qimage(rgb)), [b and (b[0] / w, b[1] / h, b[2] / w, b[3] / h) for b in boxes], self.mi)
        n = len(self.samples)
        self.l_count.setText(f"{self.si + 1}/{n}" if n else "")
        self.b_prev.setEnabled(n > 1)
        self.b_next.setEnabled(n > 1)
        self.l_info.setText(os.path.basename(self.samples[self.si]) if n else "Không có ảnh xem trước")
        if not boxes[self.mi]:
            self.l_info.setText(self.l_info.text() + " · (watermark trống: chưa có chữ / chưa chọn ảnh)")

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
