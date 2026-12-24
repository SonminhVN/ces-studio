"""Các panel chỉnh ở cột phải của Develop: Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens, Transform, Effects, Calibration.

Thêm một thanh kéo mới: khai báo khoá ở engine/develop.py (DEFAULTS, nhóm), rồi gọi self._row(panel, khoá, nhãn, từ, đến) ở đúng panel.
`_make_row` nối thanh với `set_value`, nên hiện số, Undo, Copy / Sync và lưu preset tự có."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QToolButton, QVBoxLayout, QWidget)

from autoedit.engine import colorlut, develop as dv
from autoedit.ui.common.icons import icon
from autoedit.ui.develop.colormatch_ui import HSL_NAMES
from autoedit.ui.develop.widgets import (cap_label, ColorWheel, CurveWidget, flat_button, grad, GRADIENTS,
                                         hue_grad, muted_label, PageStack, Panel, ParamCurveWidget, SliderRow)

MIX_COLORS = {"red": "#e53935", "orange": "#fb8c00", "yellow": "#fdd835", "green": "#43a047", "aqua": "#26c6da",
              "blue": "#1e88e5", "purple": "#8e24aa", "magenta": "#d81b60"}
WB_PRESETS = [("asshot", "Như lúc chụp (As Shot)"), ("auto", "Auto"), ("custom", "Tuỳ chỉnh (Custom)"),
              ("cloudy", "Trời mây"), ("shade", "Bóng râm"), ("tungsten", "Đèn sợi đốt"),
              ("fluor", "Đèn huỳnh quang"), ("flash", "Flash")]


class PanelsMixin:
    """Trộn vào DevelopTab: tạo panel và các nút nằm trong panel."""

    # ------------------------------------------------------------ tiện ích dựng
    def _make_row(self, key, label, lo, hi, step=1.0, dec=0, groove=None):
        """Thanh gắn thẳng với khoá develop `key`. Khoá đã có thanh chính -> thành thanh phụ (đồng bộ giá trị)."""
        r = SliderRow(key, label, lo, hi, step, dec, groove)
        r.changed.connect(self.set_value)
        if key in self.rows:
            self.mirrors.setdefault(key, []).append(r)
        else:
            self.rows[key] = r
        return r

    def _row(self, panel, key, label, lo, hi, step=1.0, dec=0, groove=None):
        return panel.add(self._make_row(key, label, lo, hi, step, dec, groove))

    def _show_value(self, key, value):
        """Cập nhật mọi thanh hiển thị khoá `key` (không phát tín hiệu)."""
        for r in [self.rows.get(key)] + self.mirrors.get(key, []):
            if r is not None:
                r.set_value(value)

    def _panel(self, title, group=None, expanded=False):
        p = Panel(title, key=group or "", switch=bool(group), expanded=expanded, manager=self.panels)
        if p.switch is not None:
            p.switch.toggled.connect(lambda on, g=group: self._panel_switch(g, on))
        return p

    def _seg(self, items, fn, checked=0):
        """Dãy nút chữ chọn một (kiểu "Color | Black & White" của LrC)."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        h.setSpacing(2)
        grp = QButtonGroup(w)
        grp.setExclusive(True)
        for i, (k, t) in enumerate(items):
            b = flat_button(t.replace("&", "&&"))
            b.setProperty("key", k)
            grp.addButton(b, i)
            h.addWidget(b)
            b.clicked.connect(lambda _=False, k=k: fn(k))
        if 0 <= checked < len(items):
            grp.button(checked).setChecked(True)
        h.addStretch(1)
        w.grp = grp
        return w

    @staticmethod
    def _seg_set(seg, key):
        for b in seg.grp.buttons():
            if b.property("key") == key:
                b.setChecked(True)

    @staticmethod
    def _seg_key(seg):
        b = seg.grp.checkedButton()
        return b.property("key") if b else None

    @staticmethod
    def _quiet(widget, fn):
        widget.blockSignals(True)
        try:
            fn()
        finally:
            widget.blockSignals(False)

    def _tat_button(self, tip, mode_fn):
        """Nút kéo trên ảnh. mode_fn cho biết đang chỉnh gì: "curve", "mix_hue", "mix_sat", "mix_lum", "mix_bw"."""
        b = QToolButton()
        b.setIcon(icon("tat", 16))
        b.setCheckable(True)
        b.setToolTip(tip)
        b.toggled.connect(lambda on: self._tat_mode(mode_fn() if on else None))
        self.tat_btns.append((b, mode_fn))
        return b

    # ------------------------------------------------------------ Basic
    def _basic(self):
        p = self._panel("Basic", expanded=True)
        self._basic_profile(p)
        self._basic_wb(p)
        p.caption("Tone")
        self._basic_ai_tone(p)
        self._row(p, "exposure", "Exposure", -5, 5, 0.01, 2, grad("#111", "#eee"))
        self._row(p, "contrast", "Contrast", -100, 100)
        p.gap(4)
        self._row(p, "highlights", "Highlights", -100, 100)
        self._row(p, "shadows", "Shadows", -100, 100)
        self._row(p, "whites", "Whites", -100, 100)
        self._row(p, "blacks", "Blacks", -100, 100)
        p.gap(4)
        self._row(p, "burn_amt", "Vùng cháy (AI)", 0, 100)
        self.rows["burn_amt"].setToolTip("Dựng lại vùng cháy sáng của ảnh JPG: AI đoán phần sáng và màu đã mất từ các điểm xung quanh.\n"
                                         "Chỗ còn một kênh màu chưa cháy thì chi tiết thật được lấy lại. Chỗ trắng xoá hoàn toàn thì chỉ có lại\n"
                                         "mảng sáng tối và màu, không có lại vân vải hay nét chữ.\n"
                                         "Ảnh không cháy thì không đổi. Ảnh RAW không cần thanh này: kéo Highlights xuống là lấy lại được.")
        p.caption("Presence")
        self._row(p, "texture", "Texture", -100, 100)
        self._row(p, "clarity", "Clarity", -100, 100)
        self._row(p, "dehaze", "Dehaze", -100, 100)
        p.gap(4)
        self._row(p, "vibrance", "Vibrance", -100, 100, groove=grad(*GRADIENTS["vibrance"]))
        self._row(p, "saturation", "Saturation", -100, 100, groove=grad(*GRADIENTS["saturation"]))
        return p

    def _basic_profile(self, p):
        """Màu / đen trắng, Profile, Auto màu."""
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        h.addWidget(cap_label("Treatment:"))
        self.seg_treat = self._seg([("color", "Màu"), ("bw", "Đen trắng")], lambda k: self.set_value("bw", k == "bw"))
        h.addWidget(self.seg_treat, 1)
        self.b_bw = QPushButton("B&&W")      # nút ẩn: tương thích phím V
        self.b_bw.setCheckable(True)
        self.b_bw.setVisible(False)
        self.b_bw.clicked.connect(lambda on: self.set_value("bw", bool(on)))
        p.add_layout(h)
        f = QGridLayout()
        f.setContentsMargins(6, 2, 6, 2)
        f.addWidget(cap_label("Profile"), 0, 0)
        self.c_profile = QComboBox()
        self.c_profile.setMaxVisibleItems(24)
        self.c_profile.setToolTip("Màu nền trước khi chỉnh. Profile có bảng màu trong preset Lightroom đã nhập nằm ở cuối danh sách")
        self.fill_profiles()
        self.c_profile.activated.connect(lambda _i: self.set_value("profile", self.c_profile.currentData()))
        f.addWidget(self.c_profile, 0, 1)
        lab = cap_label("Auto màu")
        lab.setToolTip("Tự khớp màu / sáng theo màu mặc định của app hoặc preset màu đã đo")
        f.addWidget(lab, 1, 0)
        ah = QHBoxLayout()
        self.b_auto = QPushButton("Bật")
        self.b_auto.setCheckable(True)
        self.b_auto.setToolTip("Bật/tắt tự chỉnh màu & sáng theo đích màu cho ảnh này")
        self.b_auto.clicked.connect(self._toggle_auto)
        self.b_auto.toggled.connect(lambda on: self.b_auto.setText("Bật" if on else "Tắt"))
        self.color_list = QComboBox()
        self.color_list.setToolTip("Đích của Auto màu: màu mặc định của app hoặc preset màu đã đo")
        self.color_list.activated.connect(lambda i: self.main.c_preset.setCurrentIndex(i))
        ah.addWidget(self.b_auto)
        ah.addWidget(self.color_list, 1)
        f.addLayout(ah, 1, 1)
        f.setColumnStretch(1, 1)
        p.add_layout(f)
        p.add(self._make_row("profile_amount", "Amount", 0, 200))

    def _basic_wb(self, p):
        """Cân bằng trắng: ống hút, preset, Temp, Tint."""
        wb = QHBoxLayout()
        wb.setContentsMargins(6, 4, 6, 0)
        self.b_pick = QToolButton()
        self.b_pick.setText("💧")
        self.b_pick.setCheckable(True)
        self.b_pick.setToolTip("Ống hút cân bằng trắng (W): nhấp vào vùng lẽ ra trắng / xám")
        self.b_pick.toggled.connect(self._pick_mode)
        self.c_wb = QComboBox()
        for k, t in WB_PRESETS:
            self.c_wb.addItem(t, k)
        self.c_wb.activated.connect(lambda _i: self._wb_preset(self.c_wb.currentData()))
        wb.addWidget(self.b_pick)
        wb.addWidget(cap_label("WB:"))
        wb.addWidget(self.c_wb, 1)
        p.add_layout(wb)
        self._row(p, "temp", "Temp", -100, 100, groove=grad(*GRADIENTS["temp"]))
        self._row(p, "tint", "Tint", -100, 100, groove=grad(*GRADIENTS["tint"]))

    def _basic_ai_tone(self, p):
        """Nút AI Auto Tone và menu phong cách đã học."""
        at = self.b_ai_tone = QPushButton(icon("spark", 16, "#bcd8ff"), "AI Auto Tone")
        at.setObjectName("smartDenoise")
        at.setToolTip("1 click (Ctrl+U): AI đo sáng theo da người (phần sáng của da về khoảng 76 IRE), nền theo phong cách CES,\n"
                      "cộng phong cách riêng bạn đã dạy, rồi tự đặt Exposure / Contrast / Highlights / Shadows / Whites /\n"
                      "Blacks (+ Vibrance). Ảnh trong nhà (hoặc đã áp preset Nhà thi đấu) được chừa vùng sáng.\n"
                      "Ảnh ngược sáng: nền giữ nguyên, da được nâng thêm bằng Luminance kênh Cam, Đỏ của Color Mixer.\n"
                      "Chỉnh lại theo ý bạn: AI ghi nhớ để lần sau làm giống bạn hơn.")
        at.setStyleSheet("QPushButton#smartDenoise{background:#2f4f7a;color:#e8f0ff;border:1px solid #4b74ad;"
                         "border-radius:4px;padding:5px;font-weight:600} QPushButton#smartDenoise:hover{background:#3a5e90}")
        at.clicked.connect(self.auto_tone)
        am = QToolButton()
        am.setText("⋯")
        am.setToolTip("Phong cách AI đã học từ bạn: xem, bật / tắt học, xuất / nhập, quên")
        am.setFixedWidth(28)
        am.clicked.connect(lambda: self._ai_style_menu(am))
        roww = QWidget()
        rl = QHBoxLayout(roww)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        rl.addWidget(at, 1)
        rl.addWidget(am)
        p.add(roww)
        self.l_ai = QLabel("")
        self.l_ai.setWordWrap(True)
        self.l_ai.setStyleSheet("color:#8fa6c4;font-size:11px;padding:0 6px")
        self.l_ai.setVisible(False)
        p.add(self.l_ai)

    # ------------------------------------------------------------ Tone Curve
    def fill_profiles(self, now="color"):
        """Danh sách Profile: của app, rồi các bảng màu đã nhập; chọn sẵn `now`."""
        c, luts = self.c_profile, colorlut.names()
        want = dv.PROFILES + list(luts.items())
        if now.startswith("lut:") and now not in luts:
            want.append((now, "Thiếu file bảng màu"))
        if [c.itemData(i) for i in range(c.count())] != [k for k, _t in want]:
            c.clear()
            for k, t in want:
                c.addItem(t, k)
        c.setCurrentIndex(max(0, c.findData(now)))

    def _tone_curve(self):
        p = self._panel("Tone Curve", "curve")
        top = QHBoxLayout()
        top.setContentsMargins(4, 0, 4, 0)
        self.seg_curve = self._seg([("param", "Parametric"), ("curve_rgb", "Point"), ("curve_r", "Đỏ"),
                                    ("curve_g", "Lục"), ("curve_b", "Lam")], self._set_channel)
        top.addWidget(self.seg_curve, 1)
        self.b_tat_curve = self._tat_button("Target Adjustment: kéo lên/xuống trên ảnh để chỉnh vùng tông dưới con trỏ",
                                            lambda: "curve")
        top.addWidget(self.b_tat_curve)
        p.add_layout(top)
        self.curve_stack = PageStack()
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 0, 0, 0)
        self.pcurve = ParamCurveWidget()
        self.pcurve.changed.connect(lambda k, v, d: (self._show_value(k, v), self.set_value(k, v, d)))
        pv.addWidget(self.pcurve)
        for k, t in (("pc_highlights", "Highlights"), ("pc_lights", "Lights"), ("pc_darks", "Darks"),
                     ("pc_shadows", "Shadows")):
            pv.addWidget(self._make_row(k, t, -100, 100))
        for k, t, lo, hi in (("pc_split1", "Chia 1", 5, 45), ("pc_split2", "Chia 2", 30, 70),
                             ("pc_split3", "Chia 3", 55, 95)):
            r = self._make_row(k, t, lo, hi)
            r.setVisible(False)       # chỉnh bằng 3 tay nắm dưới đường cong (như LrC)
            pv.addWidget(r)
        self.curve_stack.addWidget(pw)
        cw = QWidget()
        cv = QVBoxLayout(cw)
        cv.setContentsMargins(0, 0, 0, 0)
        self.curve = CurveWidget()
        self.curve.changed.connect(lambda k, pts, d: self.set_value(k, pts, d))
        cv.addWidget(self.curve)
        cv.addWidget(muted_label("Nhấp để thêm điểm · kéo để chỉnh · nhấp đúp / chuột phải vào điểm để xoá · "
                            "nhấp đúp ô trống: về đường thẳng"))
        self.curve_stack.addWidget(cw)
        p.add(self.curve_stack)
        self._set_channel("param")
        return p

    # ------------------------------------------------------------ Color Mixer
    def _mixer(self):
        p = self._panel("Color Mixer", "mixer")
        top = QHBoxLayout()
        top.setContentsMargins(4, 0, 4, 0)
        self.seg_mixmode = self._seg([("hsl", "HSL"), ("color", "Color"), ("bwmix", "B&W")], self._mix_mode)
        top.addWidget(self.seg_mixmode, 1)
        self.b_mix_auto = QPushButton("Auto")
        self.b_mix_auto.setToolTip("Tự cân cả ba mục Hue, Saturation, Luminance: kéo các kênh màu về màu tự nhiên (da, cỏ, trời...)\n"
                                   "và độ đậm vừa phải, không cần ảnh mẫu. Chỉ đổi các thanh Color Mixer, cân bằng trắng giữ nguyên")
        self.b_mix_auto.clicked.connect(lambda: self.auto_mixer())
        top.addWidget(self.b_mix_auto)
        self.b_tat_mix = self._tat_button("Kéo trên ảnh: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên / xuống",
                                          lambda: "mix_bw" if self.mix_stack.currentIndex() == 2 else "mix_sat")
        self.b_tat_mix.hide()                      # tab HSL: mỗi mục có nút riêng
        top.addWidget(self.b_tat_mix)
        p.add_layout(top)
        self._build_skin_box(p)
        self._build_match_box(p)
        p.caption("Chỉnh tay")
        self.mix_stack = PageStack()
        self._mixer_hsl()
        self._mixer_color()
        self._mixer_bw()
        p.add(self.mix_stack)
        return p

    def _mixer_hsl(self):
        """Trang HSL: 8 màu theo Hue, Saturation, Luminance hoặc tất cả."""
        # HSL
        hw = QWidget()
        hv = QVBoxLayout(hw)
        hv.setContentsMargins(0, 0, 0, 0)
        self.seg_hsl = self._seg([("hue", "Hue"), ("sat", "Saturation"), ("lum", "Luminance"), ("all", "Tất cả")],
                                 self._hsl_tab)
        hv.addWidget(self.seg_hsl)
        self.hsl_stack = PageStack()
        self.b_hsl_tat = {}
        for tab in ("hue", "sat", "lum", "all"):
            page = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(2)
            for pf in (("hue", "sat", "lum") if tab == "all" else (tab,)):
                v.addLayout(self._hsl_head(tab, pf))
                for c in dv.COLORS8:
                    groove = grad("#111", MIX_COLORS[c]) if pf == "lum" else grad("#555", MIX_COLORS[c])
                    v.addWidget(self._make_row(f"{pf}_{c}", dv.COLOR_LABELS[c], -100, 100, groove=groove))
            self.hsl_stack.addWidget(page)
        hv.addWidget(self.hsl_stack)
        self.mix_stack.addWidget(hw)

    def _mixer_color(self):
        """Trang Color: chọn một màu rồi chỉnh Hue / Sat / Lum của nó."""
        # Color: chọn 1 màu -> Hue / Sat / Lum
        cw = QWidget()
        cv = QVBoxLayout(cw)
        cv.setContentsMargins(4, 0, 4, 0)
        chips = QHBoxLayout()
        self.color_chips = QButtonGroup(cw)
        for i, c in enumerate(dv.COLORS8):
            b = QPushButton("")
            b.setCheckable(True)
            b.setFixedSize(26, 18)
            b.setToolTip(dv.COLOR_LABELS[c])
            b.setStyleSheet(f"QPushButton{{background:{MIX_COLORS[c]};border:1px solid #111;border-radius:9px}}"
                            f"QPushButton:checked{{border:2px solid #fff}}")
            self.color_chips.addButton(b, i)
            chips.addWidget(b)
        self.color_chips.button(0).setChecked(True)
        self.color_chips.idClicked.connect(lambda _i: self._load_color_rows())
        cv.addLayout(chips)
        self.crow = {}
        for pf in ("hue", "sat", "lum"):
            r = SliderRow("hue_red", HSL_NAMES[pf], -100, 100)
            r.changed.connect(lambda _k, v, d, pf=pf: self.set_value(f"{pf}_{self._chip_color()}", v, d))
            self.crow[pf] = r
            cv.addWidget(r)
        self.mix_stack.addWidget(cw)

    def _mixer_bw(self):
        """Trang B&W: độ sáng của từng màu khi chuyển đen trắng."""
        # B&W mix
        bw = QWidget()
        bv = QVBoxLayout(bw)
        bv.setContentsMargins(0, 0, 0, 0)
        b = QPushButton("Auto")
        b.setToolTip("Tự đặt B&W Mix theo màu của ảnh")
        b.clicked.connect(self.auto_bw_mix)
        bv.addWidget(b, 0, Qt.AlignRight)
        for c in dv.COLORS8:
            bv.addWidget(self._make_row(f"bw_{c}", dv.COLOR_LABELS[c], -100, 100, groove=grad("#222", MIX_COLORS[c])))
        self.mix_stack.addWidget(bw)

    # ------------------------------------------------------------ Color Grading
    def _grading(self):
        p = self._panel("Color Grading", "grading")
        self.seg_cg = self._seg([("3way", "3 vùng"), ("shadow", "Shadows"), ("mid", "Midtones"),
                                 ("high", "Highlights"), ("global", "Global")], self._cg_view)
        p.add(self.seg_cg)
        self.cg_stack = PageStack()
        self.wheels = {}
        w3 = QWidget()
        g = QGridLayout(w3)
        g.setContentsMargins(2, 2, 2, 2)
        for key, title, r, c in (("mid", "Midtones", 0, 0), ("shadow", "Shadows", 1, 0), ("high", "Highlights", 1, 1)):
            box = QVBoxLayout()
            lab = cap_label(title)
            lab.setAlignment(Qt.AlignCenter)
            wh = ColorWheel(118)
            wh.changed.connect(lambda hh, ss, d, k=key: self._wheel(k, hh, ss, d))
            self.wheels.setdefault(key, []).append(wh)
            lum = SliderRow(f"cg_{key}_l", "", -100, 100, label_w=0)
            lum.lab.setVisible(False)
            lum.setToolTip("Luminance")
            lum.changed.connect(self.set_value)
            self.mirrors.setdefault(f"cg_{key}_l", []).append(lum)
            box.addWidget(lab)
            box.addWidget(wh, 0, Qt.AlignCenter)
            box.addWidget(lum)
            if key == "mid":
                g.addLayout(box, 0, 0, 1, 2, Qt.AlignHCenter)
            else:
                g.addLayout(box, r, c)
        self.cg_stack.addWidget(w3)
        for key in ("shadow", "mid", "high", "global"):
            page = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(0, 0, 0, 0)
            wh = ColorWheel(190)
            wh.changed.connect(lambda hh, ss, d, k=key: self._wheel(k, hh, ss, d))
            self.wheels.setdefault(key, []).append(wh)
            v.addWidget(wh, 0, Qt.AlignCenter)
            v.addWidget(self._make_row(f"cg_{key}_h", "Hue", 0, 360, groove=hue_grad()))
            v.addWidget(self._make_row(f"cg_{key}_s", "Saturation", 0, 100))
            v.addWidget(self._make_row(f"cg_{key}_l", "Luminance", -100, 100))
            self.cg_stack.addWidget(page)
        p.add(self.cg_stack)
        self._row(p, "cg_blend", "Blending", 0, 100)
        self._row(p, "cg_balance", "Balance", -100, 100)
        return p

    # ------------------------------------------------------------ Detail
    def _detail(self):
        p = self._panel("Detail", "detail")
        p.caption("Sharpening")
        self._row(p, "sharp_amount", "Amount", 0, 150)
        self._row(p, "sharp_radius", "Radius", 0.5, 3.0, 0.1, 1)
        self._row(p, "sharp_detail", "Detail", 0, 100)
        self._row(p, "sharp_masking", "Masking", 0, 100)
        p.caption("Smart Denoise")
        self._build_smart_box(p)
        b = QPushButton("Auto")
        b.setToolTip("Đo mức nhiễu của ảnh (ở 100%) và tự đặt Nhiễu hạt / Nhiễu màu")
        b.clicked.connect(self.auto_noise)
        p.caption("Noise Reduction (thủ công)", b)
        tips = {"nr_lum": "Nhiễu hạt (luminance): hạt lấm tấm sáng/tối. Ngưỡng tự theo mức nhiễu đo được của ảnh, "
                          "vùng tối được khử mạnh hơn vùng sáng.",
                "nr_lum_detail": "Cao = giữ chi tiết nhỏ (tóc, vải), thấp = mịn hơn",
                "nr_lum_contrast": "Cao = giữ tương phản cục bộ, tránh da bị bết/nhựa",
                "nr_color": "Nhiễu màu (chroma): đốm/vệt màu xanh đỏ lốm đốm, nhất là ở vùng tối",
                "nr_color_detail": "Cao = giữ viền màu nhỏ sắc nét, thấp = khử sạch hơn",
                "nr_color_smooth": "Cao = khử thêm các mảng màu loang lớn"}
        for key, label in (("nr_lum", "Nhiễu hạt"), ("nr_lum_detail", "Detail"), ("nr_lum_contrast", "Contrast"),
                           (None, None), ("nr_color", "Nhiễu màu"), ("nr_color_detail", "Detail"),
                           ("nr_color_smooth", "Smoothness")):
            if key is None:
                p.gap(4)
                continue
            self._row(p, key, label, 0, 100).setToolTip(tips[key])
        return p

    # ------------------------------------------------------------ Lens
    def _lens(self):
        p = self._panel("Lens Corrections", "lens")
        self.seg_lens = self._seg([("profile", "Profile"), ("manual", "Manual")],
                                  lambda k: self.lens_stack.setCurrentIndex(0 if k == "profile" else 1))
        p.add(self.seg_lens)
        self.lens_stack = PageStack()
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(8, 4, 8, 4)
        self.k_ca = QCheckBox("Remove Chromatic Aberration (khử viền sắc sai)")
        self.k_ca.toggled.connect(lambda on: self.set_value("lens_ca", bool(on)))
        pv.addWidget(self.k_ca)
        k = QCheckBox("Enable Profile Corrections")
        k.setEnabled(False)
        k.setToolTip("File JPG không kèm dữ liệu méo / tối góc của ống kính. Dùng tab Manual để chỉnh tay.")
        pv.addWidget(k)
        pv.addWidget(muted_label("Ảnh JPG đã được máy ảnh sửa ống kính một phần; méo hình / tối góc còn lại: chỉnh ở "
                            "tab Manual."))
        self.lens_stack.addWidget(pw)
        mw = QWidget()
        mv = QVBoxLayout(mw)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.addWidget(cap_label("Distortion"))
        mv.addWidget(self._make_row("lens_distort", "Amount", -100, 100))
        self.k_constrain1 = QCheckBox("Constrain Crop")
        self.k_constrain1.toggled.connect(lambda on: self.set_value("tr_constrain", bool(on)))
        mv.addWidget(self.k_constrain1)
        mv.addWidget(cap_label("Defringe"))
        mv.addWidget(self._make_row("defringe_purple", "Purple", 0, 20, groove=grad("#333", "#a040ff")))
        mv.addWidget(self._make_row("defringe_green", "Green", 0, 20, groove=grad("#333", "#40c040")))
        mv.addWidget(cap_label("Vignetting"))
        mv.addWidget(self._make_row("lens_vig", "Amount", -100, 100))
        mv.addWidget(self._make_row("lens_vig_mid", "Midpoint", 0, 100))
        self.lens_stack.addWidget(mw)
        p.add(self.lens_stack)
        return p

    # ------------------------------------------------------------ Transform
    def _transform(self):
        p = self._panel("Transform", "transform")
        p.add(cap_label("Upright"))
        self.seg_upright = self._seg([("off", "Off"), ("auto", "Auto"), ("guided", "Guided"), ("level", "Level"),
                                      ("vertical", "Vertical"), ("full", "Full")], self.set_upright)
        p.add(self.seg_upright)
        self.l_up = muted_label("")
        p.add(self.l_up)
        self.k_constrain = QCheckBox("Constrain Crop")
        self.k_constrain.toggled.connect(lambda on: self.set_value("tr_constrain", bool(on)))
        p.add(self.k_constrain)
        p.caption("Transform")
        self._row(p, "tr_vertical", "Vertical", -100, 100)
        self._row(p, "tr_horizontal", "Horizontal", -100, 100)
        self._row(p, "rotate", "Rotate", -45, 45, 0.1, 1)
        self._row(p, "tr_aspect", "Aspect", -100, 100)
        self._row(p, "tr_scale", "Scale", 50, 150)
        self._row(p, "tr_x", "X Offset", -100, 100)
        self._row(p, "tr_y", "Y Offset", -100, 100)
        return p

    # ------------------------------------------------------------ Effects
    def _effects(self):
        p = self._panel("Effects", "effects")
        p.caption("Post-Crop Vignetting")
        h = QHBoxLayout()
        h.setContentsMargins(8, 0, 8, 0)
        self.c_vstyle = QComboBox()
        for k, t in (("highlight", "Highlight Priority"), ("color", "Color Priority"), ("paint", "Paint Overlay")):
            self.c_vstyle.addItem(t, k)
        self.c_vstyle.activated.connect(lambda _i: self.set_value("vig_style", self.c_vstyle.currentData()))
        h.addWidget(cap_label("Style"))
        h.addWidget(self.c_vstyle, 1)
        p.add_layout(h)
        self._row(p, "vig_amount", "Amount", -100, 100, groove=grad("#111", "#eee"))
        self._row(p, "vig_mid", "Midpoint", 0, 100)
        self._row(p, "vig_round", "Roundness", -100, 100)
        self._row(p, "vig_feather", "Feather", 0, 100)
        self._row(p, "vig_highlights", "Highlights", 0, 100)
        p.caption("Grain")
        self._row(p, "grain_amount", "Amount", 0, 100)
        self._row(p, "grain_size", "Size", 0, 100)
        self._row(p, "grain_rough", "Roughness", 0, 100)
        return p

    # ------------------------------------------------------------ Calibration
    def _calibration(self):
        p = self._panel("Calibration", "calibration")
        p.add(muted_label("Process: phiên bản hiện tại"))
        p.caption("Shadows")
        self._row(p, "cal_shadow_tint", "Tint", -100, 100, groove=grad("#3cae47", "#c23cc2"))
        for c, col, t in (("red", "#e53935", "Red Primary"), ("green", "#43a047", "Green Primary"),
                          ("blue", "#1e88e5", "Blue Primary")):
            p.caption(t)
            self._row(p, f"cal_{c}_h", "Hue", -100, 100, groove=hue_grad())
            self._row(p, f"cal_{c}_s", "Saturation", -100, 100, groove=grad("#777", col))
        return p

    def _panel_switch(self, group, on):
        if not self.item:
            return
        items = self.targets()
        for it in items:
            off = set((it.edit or {}).get("off") or [])
            (off.discard if on else off.add)(group)
            self._write([it], {"off": sorted(off)})
        self._commit(items, f"{dv.GROUPS[group][0]}: {'bật' if on else 'tắt'}")

    def _set_channel(self, k):
        self._seg_set(self.seg_curve, k)
        if k == "param":
            self.curve_stack.setCurrentIndex(0)
        else:
            self.curve_stack.setCurrentIndex(1)
            self.curve.set_channel(k)

    def _mix_mode(self, k):
        if self.tool == "tat" and self._tat_target != "curve":
            self.set_tool(None)
        self.mix_stack.setCurrentIndex({"hsl": 0, "color": 1, "bwmix": 2}[k])
        self.b_tat_mix.setVisible(k != "hsl")

    def _hsl_head(self, tab, pf):
        """Đầu mỗi mục Hue / Saturation / Luminance: nút kéo trên ảnh, tên mục, nút Reset của riêng mục đó."""
        name = HSL_NAMES[pf]
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 4, 0)
        what = {"hue": "sắc của màu đó đổi dần sang màu bên cạnh", "sat": "màu đó đậm lên hoặc nhạt đi",
                "lum": "màu đó sáng lên hoặc tối đi"}[pf]
        b = self.b_hsl_tat[tab, pf] = self._tat_button(
            f"Kéo {name} trên ảnh: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên / xuống,\n{what}. "
            f"Bấm lại nút hoặc Esc để thôi", lambda: "mix_" + pf)
        row.addWidget(b)
        row.addWidget(cap_label(name))
        row.addStretch(1)
        b = QPushButton("Reset")
        b.setToolTip(f"Đưa các thanh {name} về 0")
        b.setStyleSheet("padding:1px 9px")
        b.clicked.connect(lambda: self.reset_mixer((pf,)))
        row.addWidget(b)
        return row

    def _hsl_tab(self, k):
        self.hsl_stack.setCurrentIndex({"hue": 0, "sat": 1, "lum": 2, "all": 3}[k])
        if self.tool == "tat" and k != "all" and self._tat_target != "curve":
            self._tat_mode("mix_" + k)             # đang kéo trên ảnh mà đổi mục: kéo tiếp theo mục mới

    def _chip_color(self):
        return dv.COLORS8[max(0, self.color_chips.checkedId())]

    def _load_color_rows(self):
        if self.item:
            for pf, r in self.crow.items():
                r.set_value(dv.get(self.item.edit, f"{pf}_{self._chip_color()}"))

    def _cg_view(self, k):
        self.cg_stack.setCurrentIndex({"3way": 0, "shadow": 1, "mid": 2, "high": 3, "global": 4}[k])

    def _wheel(self, key, h, s, dragging):
        if not self.item:
            return
        items = self.targets()
        self._write(items, {f"cg_{key}_h": float(h), f"cg_{key}_s": float(s)})
        for wh in self.wheels.get(key, []):
            if not wh._drag:
                wh.set_value(h, s)
        for kk in (f"cg_{key}_h", f"cg_{key}_s"):
            self._show_value(kk, dv.get(self.item.edit, kk))
        self._commit(items, f"Color Grading: {key}", dragging)
