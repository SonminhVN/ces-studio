"""Công cụ trên ảnh của Develop: Crop & Straighten, Upright, Spot Removal, Red Eye, Target Adjustment (Masking: mask_ui.py).

ToolsMixin được DevelopTab kế thừa; dùng các thuộc tính của DevelopTab (item, preview, last, rows...)."""
from __future__ import annotations

import copy
import math

import numpy as np
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from autoedit.engine import develop as dv, devlocal as dl
from autoedit.ui.develop.cropai_ui import CropSharpBox
from autoedit.ui.develop.widgets import SliderRow, cap_label, muted_label

ASPECTS = [("keep", "Theo khung hiện tại"), ("original", "Như ảnh gốc"), ("free", "Tự do"), ("1:1", "1 x 1"), ("4:5", "4 x 5 / 8 x 10"),
           ("5:7", "5 x 7"), ("2:3", "2 x 3 / 4 x 6"), ("3:4", "3 x 4"), ("16:9", "16 x 9"), ("16:10", "16 x 10")]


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
        if fn:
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
        self.crop_sharp = CropSharpBox(self)
        v.addWidget(self.crop_sharp)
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
        """Kéo trên ảnh (Target Adjustment): đổi thanh của màu / vùng tông dưới con trỏ."""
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
        """Mở / đóng một công cụ (crop, spot, redeye, mask, shape; None = đóng). mask và shape là hai trang của ngăn Masking."""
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
            b.setChecked(k == ("mask" if tool == "shape" else tool))
        page = self.drawer_pages.get(tool)
        self.drawer.setVisible(page is not None)
        if page is not None:
            self.drawer.setCurrentWidget(page)
            self.right_scroll.verticalScrollBar().setValue(0)
        if tool != "wb":
            self._quiet(self.b_pick, lambda: self.b_pick.setChecked(False))
        if tool != "tat":
            for b, _fn in self.tat_btns:
                self._quiet(b, lambda b=b: b.setChecked(False))
        show = tool in ("crop", "spot", "redeye", "mask", "shape", "guided")
        for wdg in (self.l_overlay, self.c_overlay, self.b_done):
            wdg.setVisible(show)
        p.label = {"wb": "Nhấp vào vùng trắng / xám trung tính để cân bằng trắng",
                   "tat": "Kéo lên / xuống trên ảnh để chỉnh",
                   "guided": "Guided Upright: vẽ 2–4 đường lẽ ra phải thẳng đứng / nằm ngang"}.get(tool, "")
        if tool == "crop" and self.item:
            p.angle = dv.get(self.item.edit, "rotate")
            self._crop_open()
            self.crop_sharp.refresh()
        if prev == "guided":
            p.guides = []
        if tool == "mask":
            self._mask_ui()
        if "shape" in (tool, prev):
            self._shape_brush(None)
            self.shape_peek = False
            self._shape_ui()
        p.setFocus()
        p.update()
        self.request(False)

    def toggle_tool(self, tool):
        self.set_tool(None if self.tool == tool else tool)

    def _key_action(self, act):
        """Phím bấm khi con trỏ ở trên ảnh, tuỳ công cụ đang mở."""
        t = self.tool
        if t == "shape" and self.preview.push_mode and act in ("enter", "escape"):
            self._shape_brush(None)
        elif act in ("enter", "crop_done"):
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
            elif t == "shape":
                self._push_size(f)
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
        """Khung bắt đầu = phần ảnh đang thấy (crop đặt ở bất kỳ tab nào).
        Giữ đúng khung đó: tỉ lệ khoá lấy theo khung, không ép về tỉ lệ ở ô Aspect."""
        p = self.preview
        c = self.item.crop if self.item else None
        p.crop = self._crop_start = list(c) if c else [0.0, 0.0, 1.0, 1.0]
        if self.c_crop_aspect.currentData() != "free":
            self._quiet(self.c_crop_aspect, lambda: self.c_crop_aspect.setCurrentIndex(
                self.c_crop_aspect.findData("keep" if c else "original")))
        self._crop_aspect()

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
            p.update()
            self.crop_sharp.refresh()

    def _crop_commit(self):
        c = self.preview.crop
        if not c or c == self._crop_start:           # không kéo gì: giữ nguyên
            return
        c = [round(float(v), 5) for v in c]
        if c[2] > 0.995 and c[3] > 0.995:
            c = None
        if c != self.item.crop:
            self.item.crop = c
            self._push_history([self.item], "Crop")
            self.editChanged.emit([self.item])

    def _crop_reset(self):
        self.preview.crop = [0.0, 0.0, 1.0, 1.0]
        self.c_crop_aspect.setCurrentIndex(self.c_crop_aspect.findData("original"))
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
