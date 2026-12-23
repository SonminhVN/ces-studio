"""Tab Edit, phần công cụ trên ảnh: Crop & Straighten, Upright, Spot Removal, Red Eye, Masking, Target Adjustment.

ToolsMixin được DevelopTab kế thừa; dùng các thuộc tính của DevelopTab (item, preview, last, rows...)."""
from __future__ import annotations

import copy
import math

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMenu, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from autoedit.engine import develop as dv, devlocal as dl
from autoedit.ui.develop.widgets import ColorWheel, GRADIENTS, SliderRow, cap_label, grad, hue_grad, muted_label

ASPECTS = [("keep", "Theo khung hiện tại"), ("original", "Như ảnh gốc"), ("free", "Tự do"), ("1:1", "1 x 1"), ("4:5", "4 x 5 / 8 x 10"),
           ("5:7", "5 x 7"), ("2:3", "2 x 3 / 4 x 6"), ("3:4", "3 x 4"), ("16:9", "16 x 9"), ("16:10", "16 x 10")]
LOCAL_ROWS = [("temp", "Temp", -100, 100, 1, 0, grad(*GRADIENTS["temp"])),
              ("tint", "Tint", -100, 100, 1, 0, grad(*GRADIENTS["tint"])),
              ("exposure", "Exposure", -4, 4, 0.01, 2, None), ("contrast", "Contrast", -100, 100, 1, 0, None),
              ("highlights", "Highlights", -100, 100, 1, 0, None), ("shadows", "Shadows", -100, 100, 1, 0, None),
              ("whites", "Whites", -100, 100, 1, 0, None), ("blacks", "Blacks", -100, 100, 1, 0, None),
              ("texture", "Texture", -100, 100, 1, 0, None), ("clarity", "Clarity", -100, 100, 1, 0, None),
              ("dehaze", "Dehaze", -100, 100, 1, 0, None), ("hue", "Hue", -180, 180, 1, 0, hue_grad()),
              ("saturation", "Saturation", -100, 100, 1, 0, None), ("sharpness", "Sharpness", -100, 100, 1, 0, None),
              ("noise", "Noise", 0, 100, 1, 0, None)]
PART_NAMES = {"linear": "Linear Gradient", "radial": "Radial Gradient", "brush": "Brush", "subject": "Chủ thể",
              "sky": "Bầu trời", "color_range": "Dải màu", "lum_range": "Dải sáng"}


class ToolsMixin:
    # ------------------------------------------------------------ ngăn công cụ (trên các panel)
    @staticmethod
    def _tool_title(text):
        lab = QLabel(text)
        lab.setStyleSheet("color:#e0e0e0;font-weight:bold;padding:6px 8px;background:#2f2f2f")
        return lab

    def _done_row(self, *buttons):
        h = QHBoxLayout()
        h.setContentsMargins(8, 4, 8, 0)
        for b in buttons:
            h.addWidget(b)
        h.addStretch(1)
        bd = QPushButton("Xong")
        bd.clicked.connect(lambda: self.set_tool(None))
        h.addWidget(bd)
        return h

    @staticmethod
    def _btn(text, fn, tip=""):
        b = QPushButton(text)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(fn)
        return b

    def _crop_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.addWidget(self._tool_title("Crop & Straighten"))
        h = QHBoxLayout()
        h.setContentsMargins(8, 0, 8, 0)
        self.c_crop_aspect = QComboBox()
        for k, t in ASPECTS:
            self.c_crop_aspect.addItem(t, k)
        self.c_crop_aspect.currentIndexChanged.connect(self._crop_aspect)
        self.b_lock = QToolButton()
        self.b_lock.setText("🔒")
        self.b_lock.setCheckable(True)
        self.b_lock.setChecked(True)
        self.b_lock.setToolTip("Khoá tỉ lệ")
        self.b_lock.toggled.connect(lambda _on: self._crop_aspect())
        h.addWidget(cap_label("Aspect"))
        h.addWidget(self.c_crop_aspect, 1)
        h.addWidget(self.b_lock)
        v.addLayout(h)
        self.b_suggest = self._btn("", self._crop_suggest)
        self.preview.cropChanged.connect(self._suggest_ui)
        h = QHBoxLayout()
        h.setContentsMargins(8, 2, 8, 2)
        h.addWidget(self.b_suggest)
        v.addLayout(h)
        self.crop_angle = SliderRow("rotate", "Angle", -45, 45, 0.1, 1)
        self.crop_angle.changed.connect(lambda _k, val, d: self.set_value("rotate", val, d))
        self.mirrors.setdefault("rotate", []).append(self.crop_angle)
        v.addWidget(self.crop_angle)
        h = QHBoxLayout()
        h.setContentsMargins(8, 0, 8, 0)
        h.addWidget(self._btn("Auto", self._auto_straighten, "Tự xoay thẳng theo đường chân trời / đường dọc"))
        self.k_constrain2 = QCheckBox("Constrain to Image")
        self.k_constrain2.toggled.connect(lambda on: self.set_value("tr_constrain", bool(on)))
        h.addWidget(self.k_constrain2)
        h.addStretch(1)
        v.addLayout(h)
        v.addLayout(self._done_row(self._btn("Reset", self._crop_reset)))
        v.addWidget(muted_label("Kéo góc / cạnh để cắt · kéo bên ngoài khung để xoay · nhấp đúp hoặc Enter để xong · "
                           "Esc để huỷ"))
        return w

    def _spot_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.addWidget(self._tool_title("Spot Removal"))
        self.seg_spot = self._seg([("heal", "Heal"), ("clone", "Clone")], lambda k: self._spot_param("mode", k, False))
        v.addWidget(self.seg_spot)
        self.spot_rows = {}
        for k, t, lo, hi, step, dec, dflt in (("r", "Size", 0.3, 15, 0.1, 1, 2.0), ("feather", "Feather", 0, 100, 1, 0, 50),
                                              ("opacity", "Opacity", 0, 100, 1, 0, 100)):
            r = SliderRow("spot_" + k, t, lo, hi, step, dec, default=dflt)
            r.changed.connect(lambda _k, val, d, k=k: self._spot_param(k, val, d))
            self.spot_rows[k] = r
            v.addWidget(r)
        self.k_visualize = QCheckBox("Visualize Spots (hiện vết bụi)")
        self.k_visualize.toggled.connect(lambda _on: self.request(False))
        v.addWidget(self.k_visualize)
        v.addLayout(self._done_row(self._btn("Xoá chấm chọn", lambda: self._key_action("delete")),
                                   self._btn("Xoá hết", lambda: self._clear_list("spots", "Xoá hết spot"))))
        v.addWidget(muted_label("Nhấp vào vết bụi / mụn: phần mềm tự chọn vùng nguồn. Kéo vòng nguồn để đổi. "
                           "Lăn chuột hoặc [ ] để đổi cỡ. Delete để xoá."))
        return w

    def _eye_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.addWidget(self._tool_title("Red Eye Correction"))
        self.eye_rows = {}
        for k, t in (("pupil", "Pupil Size"), ("darken", "Darken")):
            r = SliderRow("eye_" + k, t, 0, 100, default=50)
            r.changed.connect(lambda _k, val, d, k=k: self._eye_param(k, val, d))
            self.eye_rows[k] = r
            v.addWidget(r)
        v.addLayout(self._done_row(self._btn("Xoá hết", lambda: self._clear_list("redeye", "Xoá hết Red Eye"))))
        v.addWidget(muted_label("Kéo một khung quanh mắt đỏ. Nhấp để chọn, Delete để xoá."))
        return w

    def _mask_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(3)
        v.addWidget(self._tool_title("Masks"))
        v.addWidget(cap_label("Tạo mask mới:"))
        g = QGridLayout()
        g.setContentsMargins(6, 0, 6, 0)
        g.setSpacing(3)
        for i, (k, t, tip) in enumerate((("subject", "Chủ thể", "Select Subject: tự nhận diện người"),
                                         ("sky", "Bầu trời", "Select Sky"),
                                         ("brush", "Brush (K)", "Tô bằng cọ"),
                                         ("linear", "Linear (M)", "Linear Gradient: kéo trên ảnh"),
                                         ("radial", "Radial (⇧M)", "Radial Gradient: kéo từ tâm"),
                                         ("color", "Dải màu", "Color Range: nhấp chọn màu trên ảnh"),
                                         ("lum_range", "Dải sáng", "Luminance Range"))):
            g.addWidget(self._btn(t, lambda _=False, k=k: self.new_mask(k), tip), i // 3, i % 3)
        v.addLayout(g)
        self.mask_list = QListWidget()
        self.mask_list.setMaximumHeight(96)
        self.mask_list.setToolTip("Tích: bật/tắt mask · nhấp đúp: đổi tên")
        self.mask_list.currentRowChanged.connect(self._mask_row)
        self.mask_list.itemChanged.connect(self._mask_item_changed)
        v.addWidget(self.mask_list)
        self.part_list = QListWidget()
        self.part_list.setMaximumHeight(80)
        self.part_list.currentRowChanged.connect(self._part_row)
        v.addWidget(self.part_list)
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        for mode, t, tip in (("add", "Thêm ▾", "Thêm vùng vào mask"), ("sub", "Trừ ▾", "Trừ vùng khỏi mask"),
                             ("intersect", "Giao ▾", "Giữ phần giao với vùng mới")):
            b = QPushButton(t)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode, bb=b: self._part_menu(m, bb))
            h.addWidget(b)
        h.addWidget(self._btn("Xoá", self._delete_part, "Xoá thành phần đang chọn (hoặc cả mask nếu chỉ còn 1)"))
        v.addLayout(h)
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        self.k_minv = QCheckBox("Đảo mask")
        self.k_minv.toggled.connect(lambda on: self._mask_prop("invert", bool(on)))
        self.k_overlay = QCheckBox("Lớp phủ đỏ (O)")
        self.k_overlay.setChecked(True)
        self.k_overlay.toggled.connect(lambda on: (setattr(self.preview, "show_overlay", on), self.request(False)))
        self.preview.show_overlay = True
        h.addWidget(self.k_minv)
        h.addWidget(self.k_overlay)
        v.addLayout(h)
        # cọ
        self.brush_box = QWidget()
        bv = QVBoxLayout(self.brush_box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(2)
        self.seg_brush = self._seg([("paint", "Tô"), ("erase", "Xoá (Alt)")],
                                   lambda k: self.preview.brush.__setitem__("erase", k == "erase"))
        bv.addWidget(self.seg_brush)
        self.brush_rows = {}
        for k, t, lo, hi, step, dec, dflt in (("size", "Size", 0.5, 25, 0.1, 1, 4.0),
                                              ("feather", "Feather", 0, 100, 1, 0, 60),
                                              ("flow", "Flow", 1, 100, 1, 0, 100),
                                              ("density", "Density", 1, 100, 1, 0, 100)):
            r = SliderRow("brush_" + k, t, lo, hi, step, dec, default=dflt)
            r.changed.connect(lambda _k, val, d, k=k: self._brush_param(k, val))
            self.brush_rows[k] = r
            bv.addWidget(r)
        v.addWidget(self.brush_box)
        # thông số thành phần (radial / dải sáng / dải màu)
        self.part_box = QWidget()
        pv = QVBoxLayout(self.part_box)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(2)
        self.part_rows = {}
        for k, t, lo, hi, dflt in (("feather", "Feather", 0, 100, 50), ("angle", "Góc xoay", -180, 180, 0),
                                   ("lo", "Từ độ sáng", 0, 100, 50), ("hi", "Đến độ sáng", 0, 100, 100),
                                   ("smooth", "Smoothness", 0, 100, 50), ("tol", "Độ rộng màu", 0, 100, 50)):
            r = SliderRow("part_" + k, t, lo, hi, default=dflt)
            r.changed.connect(lambda _k, val, d, k=k: self._part_param(k, val, d))
            self.part_rows[k] = r
            pv.addWidget(r)
        v.addWidget(self.part_box)
        v.addWidget(cap_label("Chỉnh cho vùng mask"))
        self.mask_amount = SliderRow("mask_amount", "Amount", 0, 200, default=100)
        self.mask_amount.changed.connect(lambda _k, val, d: self._mask_prop("amount", val, d))
        v.addWidget(self.mask_amount)
        for k, t, lo, hi, step, dec, grv in LOCAL_ROWS:
            r = SliderRow("loc_" + k, t, lo, hi, step, dec, grv, default=0.0)
            r.changed.connect(lambda _k, val, d, k=k: self._local_value(k, val, d))
            self.local_rows[k] = r
            v.addWidget(r)
        h = QHBoxLayout()
        h.setContentsMargins(8, 0, 8, 0)
        h.addWidget(cap_label("Color"))
        self.mask_color = ColorWheel(64)
        self.mask_color.setToolTip("Phủ màu cho vùng mask (nhấp đúp để bỏ)")
        self.mask_color.changed.connect(self._mask_color)
        h.addWidget(self.mask_color)
        h.addStretch(1)
        h.addWidget(self._btn("Reset thanh", self._mask_reset_sliders))
        v.addLayout(h)
        v.addLayout(self._done_row(self._btn("Xoá mask", self._delete_mask)))
        return w

    # ------------------------------------------------------------ Target Adjustment
    def _tat_mode(self, mode):
        self._tat_target = mode
        for b, fn in self.tat_btns:
            self._quiet(b, lambda b=b, fn=fn: b.setChecked(fn() == mode))
        if mode:
            self.set_tool("tat")
            self._tat_say()
        elif self.tool == "tat":
            self.set_tool(None)

    def _tat_say(self, keys=()):
        """Dòng chữ trên ảnh: đang chỉnh gì, và khi kéo thì màu nào đang đổi bao nhiêu."""
        mode = self._tat_target or "curve"
        name = {"mix_hue": "Hue", "mix_sat": "Saturation", "mix_lum": "Luminance", "mix_bw": "B&W Mix"}.get(mode, "Tone Curve")
        e = (self.item.edit if self.item else None) or {}
        now = ["%s %+d" % (dv.COLOR_LABELS.get(k.split("_", 1)[1], k.split("_", 1)[1].capitalize()), dv.get(e, k)) for k in keys]
        self.preview.label = f"{name}:  {'   '.join(now)}" if now else f"{name}: kéo lên / xuống trên ảnh để chỉnh"
        self.preview.update()

    def _tat_drag(self, u, v, delta, dragging):
        out = self.last.get("out")
        if out is None or not self.item:
            return
        if self._tat is None:
            h, w = out.shape[:2]
            x, y, r = int(u * w), int(v * h), max(2, w // 400)      # trung bình một vùng nhỏ: một điểm ảnh lẻ dễ dính nhiễu
            px = out[max(0, min(h - 1, y) - r):max(0, y) + r + 1, max(0, min(w - 1, x) - r):max(0, x) + r + 1].reshape(-1, 3).mean(0)
            mode = self._tat_target or "curve"
            e = self.item.edit or {}
            if mode == "curve":
                L = float(px @ np.array([0.2126, 0.7152, 0.0722]))
                s1, s2, s3 = (dv.get(e, k) / 100 for k in ("pc_split1", "pc_split2", "pc_split3"))
                key = "pc_shadows" if L < s1 else "pc_darks" if L < s2 else "pc_lights" if L < s3 else "pc_highlights"
                keys = [(key, 1.0)]
            else:
                import colorsys
                hue = colorsys.rgb_to_hls(*[float(x) for x in px])[0] * 360
                cs = dv.HUE_CENTERS + [360]
                j = min(max(int(np.searchsorted(cs, hue, side="right") - 1), 0), 7)
                t = (hue - cs[j]) / max(cs[j + 1] - cs[j], 1e-6)
                pf = mode.split("_", 1)[1]
                keys = [(k, g) for k, g in ((f"{pf}_{dv.COLORS8[j]}", 1 - t), (f"{pf}_{dv.COLORS8[(j + 1) % 8]}", t)) if g > 0.05]
            self._tat = {"keys": keys, "start": {k: float(dv.get(e, k)) for k, _w in keys}}
        keys = self._tat["keys"]
        for n, (k, wgt) in enumerate(keys, 1):
            val = float(np.clip(round(self._tat["start"][k] + delta * 0.5 * wgt), -100, 100))
            self.set_value(k, val, dragging or n < len(keys))        # cả lượt kéo chỉ một bước trong History
        self._tat_say([k for k, _g in keys] if dragging else ())
        if not dragging:
            self._tat = None

    # ============================================================ công cụ
    def set_tool(self, tool):
        prev = self.tool
        if prev == tool:
            return
        if prev == "crop" and self.item is not None:
            self._crop_commit()
        self.tool = tool
        p = self.preview
        p.tool = tool
        p.new_part = None
        for k, b in self.tool_btns.items():
            b.setChecked(k == tool)
        page = self.drawer_pages.get(tool)
        self.drawer.setVisible(page is not None)
        if page is not None:
            for pg in self.drawer_pages.values():      # ngăn co giãn theo trang đang mở, không theo trang cao nhất
                pg.setSizePolicy(QSizePolicy.Preferred,
                                 QSizePolicy.Preferred if pg is page else QSizePolicy.Ignored)
            self.drawer.setCurrentWidget(page)
            self.drawer.adjustSize()
            self.right_scroll.verticalScrollBar().setValue(0)
        if tool != "wb":
            self._quiet(self.b_pick, lambda: self.b_pick.setChecked(False))
        if tool != "tat":
            for b, _fn in self.tat_btns:
                self._quiet(b, lambda b=b: b.setChecked(False))
        show = tool in ("crop", "spot", "redeye", "mask", "guided")
        for wdg in (self.l_overlay, self.c_overlay, self.b_done):
            wdg.setVisible(show)
        p.label = {"wb": "Nhấp vào vùng trắng / xám trung tính để cân bằng trắng",
                   "tat": "Kéo lên / xuống trên ảnh để chỉnh",
                   "guided": "Guided Upright: vẽ 2–4 đường lẽ ra phải thẳng đứng / nằm ngang"}.get(tool, "")
        if tool == "crop" and self.item:
            p.angle = dv.get(self.item.edit, "rotate")
            self._crop_open()
        if prev == "guided":
            p.guides = []
        if tool == "mask":
            self._mask_ui()
        p.setFocus()
        p.update()
        self.request(False)

    def toggle_tool(self, tool):
        self.set_tool(None if self.tool == tool else tool)

    def _key_action(self, act):
        t = self.tool
        if act in ("enter", "crop_done"):
            if t == "mask":
                self.preview.new_part = None
                self.preview.update()
            elif t:
                self.set_tool(None)
        elif act == "escape":
            if t == "crop":
                self._crop_open()
                self.set_tool(None)
            elif t == "mask" and self.preview.new_part:
                self.preview.new_part = None
                self.preview.label = ""
                self.preview.update()
            elif t:
                self.set_tool(None)
        elif act == "delete" and self.item:
            if t == "spot" and self.preview.spot_sel >= 0:
                self._delete_at("spots", self.preview.spot_sel, "Xoá spot")
                self.preview.spot_sel = -1
            elif t == "redeye" and self.preview.eye_sel >= 0:
                self._delete_at("redeye", self.preview.eye_sel, "Xoá Red Eye")
                self.preview.eye_sel = -1
            elif t == "mask":
                self._delete_part()
        elif act in ("size+", "size-"):
            f = 1.15 if act == "size+" else 1 / 1.15
            if t == "mask":
                r = self.brush_rows["size"]
                r.set_value(min(max(r.value() * f, r.lo), r.hi))
                self._brush_param("size", r.value())
            elif t == "spot":
                r = self.spot_rows["r"]
                r.set_value(min(max(r.value() * f, r.lo), r.hi))
                self._spot_param("r", r.value(), False)
            self.preview.update()

    def _delete_at(self, key, i, label):
        lst = self._edit_list(key)
        if 0 <= i < len(lst):
            lst.pop(i)
            self.set_edit(self.item, {**(self.item.edit or {}), key: lst}, label)
            self._load_tool_data()

    def _clear_list(self, key, label):
        if self.item and (self.item.edit or {}).get(key):
            self.set_edit(self.item, {**(self.item.edit or {}), key: []}, label)
            self._load_tool_data()

    # ------------------------------------------------------------ Crop
    _crop_start = None                   # khung lúc mở công cụ

    def _crop_open(self):
        """Khung bắt đầu = phần ảnh đang thấy (crop tay ở bất kỳ tab nào, hoặc gợi ý auto crop đang áp).
        Giữ đúng khung đó: tỉ lệ khoá lấy theo khung, không ép về tỉ lệ ở ô Aspect."""
        p = self.preview
        c = self.main.item_crop(self.item) if self.item else None
        p.crop = self._crop_start = list(c) if c else [0.0, 0.0, 1.0, 1.0]
        if self.c_crop_aspect.currentData() != "free":
            self._quiet(self.c_crop_aspect, lambda: self.c_crop_aspect.setCurrentIndex(
                self.c_crop_aspect.findData("keep" if c else "original")))
        self._crop_aspect()
        p.crop_suggest = self.main.suggest_crop(self.item)
        self._suggest_ui()

    def _suggest_ui(self, *_):
        self.main.suggest_button(self.b_suggest, self.item, self.preview.crop)

    def _crop_suggest(self):
        """Đưa khung về crop gợi ý, hoặc về cả ảnh nếu khung đang là gợi ý. Áp khi xong (Enter), Esc để bỏ."""
        s = self.main.suggest_crop(self.item)
        if s is None:
            return
        on = not self.main.same_crop(self.preview.crop, s)
        self.preview.crop = s if on else [0.0, 0.0, 1.0, 1.0]
        if self.c_crop_aspect.currentData() != "free":
            self._quiet(self.c_crop_aspect, lambda: self.c_crop_aspect.setCurrentIndex(
                self.c_crop_aspect.findData("keep" if on else "original")))
        self._crop_aspect()
        self._suggest_ui()
        self.preview.update()

    def _crop_aspect(self, *_):
        k = self.c_crop_aspect.currentData()
        p = self.preview
        ga = self.last.get("geom_aspect") or (self.item.width / max(self.item.height, 1) if self.item else 1.5)
        p.geom_aspect = ga
        if k == "free" or not self.b_lock.isChecked():
            p.crop_ratio = None
            return
        if k == "keep":
            c = p.crop or [0, 0, 1, 1]
            p.crop_ratio = ga * c[2] / max(c[3], 1e-6)
            return
        if k == "original":
            r = ga
        else:
            a, b = (float(x) for x in k.split(":"))
            r = a / b
            if (r >= 1) != (ga >= 1):          # theo hướng ảnh (dọc / ngang) như LrC
                r = 1 / r
        p.crop_ratio = r
        if p.crop:                              # ép khung hiện tại theo tỉ lệ mới, giữ tâm
            x, y, w, h = p.crop
            rr = r / ga                         # tỉ lệ w/h trong toạ độ chuẩn hoá
            nw = math.sqrt(w * h * rr)
            nh = nw / rr
            s = min(1.0, 1 / nw, 1 / nh)
            nw, nh = nw * s, nh * s
            cx, cy = x + w / 2, y + h / 2
            p.crop = [min(max(cx - nw / 2, 0), 1 - nw), min(max(cy - nh / 2, 0), 1 - nh), nw, nh]
            self._suggest_ui()
            p.update()

    def _crop_commit(self):
        c = self.preview.crop
        if not c or c == self._crop_start:           # không kéo gì: giữ nguyên (kể cả đang theo gợi ý auto crop)
            return
        c = [round(float(v), 5) for v in c]
        if c[2] > 0.995 and c[3] > 0.995:
            c = self.main.full_crop(self.item)
        if c != self.item.crop:
            self.item.crop = c
            self._push_history([self.item], "Crop")
            self.editChanged.emit([self.item])

    def _crop_reset(self):
        self.preview.crop = [0.0, 0.0, 1.0, 1.0]
        self.c_crop_aspect.setCurrentIndex(self.c_crop_aspect.findData("original"))
        self._suggest_ui()
        self.set_value("rotate", 0.0)

    def _angle_from_preview(self, a, dragging):
        self.set_value("rotate", float(a), dragging)

    def _auto_straighten(self):
        rgb = self.last.get("geom_noup")
        if rgb is None or not self.item:
            return
        res = dl.upright_params(rgb, "level")
        self.set_value("rotate", round(dv.get(self.item.edit, "rotate") + res["up_rot"], 2))

    # ------------------------------------------------------------ Upright
    def set_upright(self, mode):
        if not self.item:
            return
        e = dict(self.item.edit or {})
        if mode in ("off", "guided"):
            e.update(upright=mode, up_rot=0.0, up_v=0.0, up_h=0.0)
        else:
            rgb = self.last.get("geom_noup")
            if rgb is None:
                self.main.log("Upright: chờ ảnh dựng xong rồi bấm lại")
                self._seg_set(self.seg_upright, dv.get(e, "upright"))
                return
            e.update(dl.upright_params(rgb, mode))
            e["upright"] = mode
        self.set_edit(self.item, e, f"Upright: {mode.capitalize()}")
        self._load_controls()
        if mode == "guided":
            self.preview.guides = []
            self.set_tool("guided")

    def _guides_changed(self, guides):
        if not self.item or len(guides) < 2:
            return
        g = self.last.get("geom_noup")
        h, w = g.shape[:2] if g is not None else (self.item.height, self.item.width)
        e = dict(self.item.edit or {})
        e.update(dl.upright_from_guides(guides, w, h))
        e["upright"] = "guided"
        self.set_edit(self.item, e, "Upright: Guided")
        self._load_controls()

    # ------------------------------------------------------------ Spot Removal
    def _spot_add(self, gx, gy):
        if not self.item:
            return
        r = self.spot_rows["r"].value() / 100.0
        g = self.last.get("geom")
        sx, sy = dl.find_source(g, gx, gy, r) if g is not None else (min(gx + 3 * r, 1.0), gy)
        sp = self._edit_list("spots")
        sp.append({"x": round(gx, 4), "y": round(gy, 4), "r": round(r, 4), "sx": round(float(sx), 4),
                   "sy": round(float(sy), 4), "mode": self._seg_key(self.seg_spot) or "heal",
                   "feather": self.spot_rows["feather"].value(), "opacity": self.spot_rows["opacity"].value()})
        self.set_edit(self.item, {**(self.item.edit or {}), "spots": sp}, "Spot Removal")
        self._load_tool_data()
        self.preview.spot_sel = len(sp) - 1

    def _spot_select(self, i):
        sp = self.preview.spots
        if 0 <= i < len(sp):
            s = sp[i]
            self.spot_rows["r"].set_value(s["r"] * 100)
            self.spot_rows["feather"].set_value(s.get("feather", 50))
            self.spot_rows["opacity"].set_value(s.get("opacity", 100))
            self._seg_set(self.seg_spot, s.get("mode", "heal"))

    def _spot_changed(self, i, dragging):
        if not dragging and self.item:
            self.set_edit(self.item, {**(self.item.edit or {}), "spots": copy.deepcopy(self.preview.spots)}, "Sửa spot")

    def _spot_param(self, k, val, dragging):
        self.preview.brush["spot_r"] = self.spot_rows["r"].value() / 100.0
        i = self.preview.spot_sel
        if self.item is not None and 0 <= i < len(self.preview.spots):
            self.preview.spots[i][k] = (val / 100.0) if k == "r" else val
            if not dragging:
                self._spot_changed(i, False)
        self.preview.update()

    # ------------------------------------------------------------ Red Eye
    def _eye_add(self, ex):
        if not self.item:
            return
        ex = dict(ex, pupil=self.eye_rows["pupil"].value(), darken=self.eye_rows["darken"].value())
        ey = self._edit_list("redeye")
        ey.append({k: (round(v, 4) if isinstance(v, float) else v) for k, v in ex.items()})
        self.set_edit(self.item, {**(self.item.edit or {}), "redeye": ey}, "Red Eye")
        self._load_tool_data()
        self.preview.eye_sel = len(ey) - 1

    def _eye_select(self, i):
        if 0 <= i < len(self.preview.eyes):
            for k in ("pupil", "darken"):
                self.eye_rows[k].set_value(self.preview.eyes[i].get(k, 50))

    def _eye_changed(self, i, dragging):
        if not dragging and self.item:
            self.set_edit(self.item, {**(self.item.edit or {}), "redeye": copy.deepcopy(self.preview.eyes)},
                          "Sửa Red Eye")

    def _eye_param(self, k, val, dragging):
        i = self.preview.eye_sel
        if self.item is not None and 0 <= i < len(self.preview.eyes):
            self.preview.eyes[i][k] = val
            if not dragging:
                self._eye_changed(i, False)

    # ------------------------------------------------------------ Masking
    def _masks(self):
        return self._edit_list("masks")

    def _cur_mask(self, masks):
        return masks[self.mask_sel] if 0 <= self.mask_sel < len(masks) else None

    def _save_masks(self, masks, label, dragging=False):
        if dragging:     # đang kéo: chỉ dựng lại, chưa ghi History
            self.item.edit = dv.clean({**(self.item.edit or {}), "masks": masks})
            self.request(True)
        else:
            self.set_edit(self.item, {**(self.item.edit or {}), "masks": masks}, label)

    def _mask_ui(self):
        """Cập nhật danh sách mask / thành phần / các thanh theo mask đang chọn."""
        masks = self._masks()
        if self.mask_sel >= len(masks):
            self.mask_sel = len(masks) - 1
        self.mask_list.blockSignals(True)
        self.mask_list.clear()
        for i, m in enumerate(masks):
            kinds = ", ".join(PART_NAMES.get(p.get("type"), "?") for p in m.get("parts", []))
            li = QListWidgetItem(m.get("name") or f"Mask {i + 1}")
            li.setToolTip(kinds)
            li.setFlags(li.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            li.setCheckState(Qt.Checked if m.get("on", True) else Qt.Unchecked)
            self.mask_list.addItem(li)
        self.mask_list.setCurrentRow(self.mask_sel)
        self.mask_list.blockSignals(False)
        m = self._cur_mask(masks)
        parts = (m or {}).get("parts", [])
        if self.part_sel >= len(parts):
            self.part_sel = len(parts) - 1
        self.part_list.blockSignals(True)
        self.part_list.clear()
        for p in parts:
            sign = {"add": "+", "sub": "−", "intersect": "∩"}.get(p.get("mode", "add"), "+")
            self.part_list.addItem(f"{sign} {PART_NAMES.get(p.get('type'), '?')}")
        self.part_list.setCurrentRow(self.part_sel)
        self.part_list.blockSignals(False)
        for wdg in list(self.local_rows.values()) + [self.mask_amount, self.k_minv, self.mask_color]:
            wdg.setEnabled(m is not None)
        adj = (m or {}).get("adj") or {}
        for k, r in self.local_rows.items():
            r.set_value(adj.get(k, 0.0))
        self.mask_amount.set_value((m or {}).get("amount", 100))
        self._quiet(self.k_minv, lambda: self.k_minv.setChecked(bool((m or {}).get("invert"))))
        self.mask_color.set_value(adj.get("color_h", 0), adj.get("color_s", 0))
        part = parts[self.part_sel] if 0 <= self.part_sel < len(parts) else None
        pt = (part or {}).get("type")
        self.brush_box.setVisible(self.preview.new_part == "brush" or pt == "brush")
        vis = {"feather": pt == "radial", "angle": pt == "radial", "lo": pt == "lum_range", "hi": pt == "lum_range",
               "smooth": pt == "lum_range", "tol": pt == "color_range"}
        for k, r in self.part_rows.items():
            r.setVisible(vis[k])
            if vis[k]:
                r.set_value(part.get(k, r.default))
        self.part_box.setVisible(any(vis.values()))
        pv = self.preview
        pv.parts = copy.deepcopy(parts)
        pv.part_sel = self.part_sel
        pv.update()

    def _mask_row(self, r):
        self.mask_sel = r
        self.part_sel = 0
        self.preview.new_part = None
        self._mask_ui()
        self.request(False)

    def _part_row(self, r):
        self.part_sel = r
        self._mask_ui()

    def _mask_item_changed(self, li):
        i = self.mask_list.row(li)
        masks = self._masks()
        if 0 <= i < len(masks):
            on = li.checkState() == Qt.Checked
            name = li.text().strip() or f"Mask {i + 1}"
            if masks[i].get("on", True) != on or masks[i].get("name") != name:
                masks[i]["on"], masks[i]["name"] = on, name
                self._save_masks(masks, f"Mask: {'bật' if on else 'tắt'} {name}")

    def new_mask(self, kind, mode="new"):
        """Tạo mask mới (mode=new) hoặc thêm thành phần (add / sub / intersect) vào mask đang chọn."""
        if not self.item:
            return
        if self.tool != "mask":
            self.set_tool("mask")
        if mode != "new" and self._cur_mask(self._masks()) is None:
            mode = "new"
        self.part_mode = mode
        if kind in ("subject", "sky", "lum_range"):
            part = {"type": kind}
            if kind == "lum_range":
                part.update(lo=50, hi=100, smooth=50)
            self._add_part(part)
            return
        self.preview.new_part = kind
        if kind == "brush":
            for k, r in self.brush_rows.items():
                self._brush_param(k, r.value())
        self.preview.label = {"linear": "Kéo trên ảnh để tạo Linear Gradient",
                              "radial": "Kéo từ tâm ra để tạo Radial Gradient",
                              "brush": "Tô lên vùng cần chỉnh (giữ Alt để xoá) · [ ] đổi cỡ cọ",
                              "color": "Nhấp vào màu cần chọn"}.get(kind, "")
        self._mask_ui()

    def _add_part(self, part):
        part = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in part.items()}
        masks = self._masks()
        m = self._cur_mask(masks)
        if self.part_mode == "new" or m is None:
            masks.append({"name": f"Mask {len(masks) + 1}", "parts": [dict(part, mode="add")], "adj": {}, "on": True})
            self.mask_sel, self.part_sel = len(masks) - 1, 0
            label = f"Mask mới: {PART_NAMES.get(part['type'])}"
        else:
            m["parts"].append(dict(part, mode=self.part_mode))
            self.part_sel = len(m["parts"]) - 1
            label = f"Mask {self.part_mode}: {PART_NAMES.get(part['type'])}"
        self.part_mode = "new"
        self.preview.new_part = None
        self.preview.label = ""
        self._save_masks(masks, label)
        self._mask_ui()

    def _part_menu(self, mode, btn):
        m = QMenu(self)
        for k, t in (("brush", "Brush"), ("linear", "Linear Gradient"), ("radial", "Radial Gradient"),
                     ("subject", "Chủ thể"), ("sky", "Bầu trời"), ("color", "Dải màu"), ("lum_range", "Dải sáng")):
            m.addAction(t).triggered.connect(lambda _=False, k=k: self.new_mask(k, mode))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _mask_edited(self, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m["parts"] = copy.deepcopy(self.preview.parts)
            self.part_sel = self.preview.part_sel
            self._save_masks(masks, "Sửa mask", dragging)
            if not dragging:
                self._mask_ui()

    def _brush_param(self, k, val):
        self.preview.brush[k] = val / 100.0 if k == "size" else val

    def _brush_stroke(self, stroke, dragging):
        """Một nét cọ. Nét đầu tiên quyết định nó vào thành phần nào (cọ đang chọn / mask mới / add-sub)."""
        if not self.item:
            return
        if self._brush is None:
            masks = self._masks()
            m = self._cur_mask(masks)
            parts = (m or {}).get("parts", [])
            if self.part_mode == "new" and m is not None and 0 <= self.part_sel < len(parts) and \
                    parts[self.part_sel].get("type") == "brush" and self.preview.new_part != "brush":
                tgt = (self.mask_sel, self.part_sel)
            elif self.part_mode != "new" and m is not None:
                parts.append({"type": "brush", "mode": self.part_mode, "strokes": []})
                tgt = (self.mask_sel, len(parts) - 1)
            else:
                masks.append({"name": f"Mask {len(masks) + 1}",
                              "parts": [{"type": "brush", "mode": "add", "strokes": []}], "adj": {}, "on": True})
                tgt = (len(masks) - 1, 0)
            self.part_mode = "new"
            self.mask_sel, self.part_sel = tgt
            self.preview.new_part = None        # các nét sau sửa tiếp thành phần cọ này
            base = masks[tgt[0]]["parts"][tgt[1]].get("strokes", [])
            self._brush = {"masks": masks, "tgt": tgt, "base": list(base)}
        b = self._brush
        masks = b["masks"]
        st = dict(stroke, pts=[list(pt) for pt in stroke["pts"]])
        masks[b["tgt"][0]]["parts"][b["tgt"][1]]["strokes"] = b["base"] + [st]
        if dragging:
            self.item.edit = dv.clean({**(self.item.edit or {}), "masks": copy.deepcopy(masks)})
            self.request(True)
            return
        self._brush = None
        self._save_masks(masks, "Brush")
        self._mask_ui()

    def _color_picked(self, gx, gy):
        g = self.last.get("geom")
        if g is None:
            return
        import cv2
        h, w = g.shape[:2]
        x, y = min(w - 1, max(0, int(gx * w))), min(h - 1, max(0, int(gy * h)))
        patch = g[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
        lab = cv2.cvtColor(np.float32([[patch]]), cv2.COLOR_RGB2Lab)[0, 0]
        self._add_part({"type": "color_range", "a": float(lab[1]), "b": float(lab[2]), "tol": 50})

    def _part_param(self, k, val, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None or not (0 <= self.part_sel < len(m["parts"])):
            return
        m["parts"][self.part_sel][k] = val
        self.preview.parts = copy.deepcopy(m["parts"])
        self.preview.update()
        self._save_masks(masks, "Sửa mask", dragging)

    def _mask_prop(self, k, val, dragging=False):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m[k] = val
            self._save_masks(masks, "Sửa mask", dragging)

    def _local_value(self, k, val, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        adj = dict(m.get("adj") or {})
        if val:
            adj[k] = val
        else:
            adj.pop(k, None)
        m["adj"] = adj
        self._save_masks(masks, f"Mask: {self.local_rows[k].lab.text()} {val:+g}", dragging)

    def _mask_color(self, h, s, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        adj = {k: v for k, v in (m.get("adj") or {}).items() if k not in ("color_h", "color_s")}
        if s:
            adj["color_h"], adj["color_s"] = float(h), float(s)
        m["adj"] = adj
        self._save_masks(masks, "Mask: phủ màu", dragging)

    def _mask_reset_sliders(self):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m["adj"], m["amount"] = {}, 100
            self._save_masks(masks, "Mask: reset thanh")
            self._mask_ui()

    def _delete_part(self):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        if len(m["parts"]) <= 1 or not (0 <= self.part_sel < len(m["parts"])):
            self._delete_mask()
            return
        m["parts"].pop(self.part_sel)
        m["parts"][0]["mode"] = "add"
        self.part_sel = 0
        self._save_masks(masks, "Xoá thành phần mask")
        self._mask_ui()

    def _delete_mask(self):
        masks = self._masks()
        if 0 <= self.mask_sel < len(masks):
            masks.pop(self.mask_sel)
            self.mask_sel, self.part_sel = len(masks) - 1, 0
            self._save_masks(masks, "Xoá mask")
            self._mask_ui()

    def toggle_overlay(self):
        self.k_overlay.setChecked(not self.k_overlay.isChecked())
