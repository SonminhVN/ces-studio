"""Thanh tuỳ chọn của công cụ đang chọn (Options bar)."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFontComboBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSpinBox, QWidget)

from autoedit.design import compose as cp
from autoedit.ui.common import theme
from autoedit.ui.edit.controls import ColorButton, IconButton, IconGroup, spin
from autoedit.ui.edit.toolbar import TOOL_ICON

RATIOS = ((1, 1), (5, 4), (4, 5), (4, 3), (3, 4), (3, 2), (2, 3), (16, 9), (9, 16), (2, 1), (1, 2))
TEXT_ALIGN = (("text_l", "Căn trái"), ("text_c", "Căn giữa"), ("text_r", "Căn phải"))


class OptionsBar(QWidget):
    """Thanh tuỳ chọn của công cụ (giống Options bar của Photoshop). Giá trị đọc qua opts()."""
    changed = Signal()
    action = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("psOptions")
        self.setFixedHeight(36)
        self.key, self.title, self.page = "", "", None
        self.pages = {}
        self.w = {}
        self.photo_ratio = lambda: 0       # EditModule gắn hàm trả tỉ lệ ảnh gốc
        self._build()

    def _page(self, key, widgets):
        p = QWidget(self)
        l = QHBoxLayout(p)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(6)
        for it in widgets:
            if isinstance(it, str):
                lab = QLabel(it)
                lab.setObjectName("dim")
                l.addWidget(lab)
            elif it is None:
                sep = QFrame()
                sep.setObjectName("sep")
                sep.setFixedSize(1, 22)
                l.addWidget(sep)
            else:
                l.addWidget(it)
        l.addStretch(1)
        p.hide()
        self.pages[key] = p

    def _reg(self, name, w, sig="changed"):
        self.w[name] = w
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            w.valueChanged.connect(lambda *_: self.changed.emit())
        elif isinstance(w, (QCheckBox, IconButton)):
            w.toggled.connect(lambda *_: self.changed.emit())
        elif isinstance(w, (QComboBox, IconGroup)):
            w.currentIndexChanged.connect(lambda *_: self.changed.emit())
        elif isinstance(w, ColorButton):
            w.changed.connect(lambda *_: self.changed.emit())
        return w

    def _btn(self, text, act, tip=""):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.clicked.connect(lambda: self.action.emit(act))
        return b

    def _ico(self, icon, act, tip):
        return IconButton(icon, tip, lambda: self.action.emit(act), size=17)

    def _finish(self, ok):
        """Hai nút kết thúc của công cụ phải xác nhận (crop, biến đổi...)."""
        return [None, self._btn(ok + " (Enter)", "commit"), self._btn("Huỷ (Esc)", "cancel")]

    def _build(self):
        R = self._reg
        auto = R("auto_select", QCheckBox("Tự chọn lớp"))
        auto.setChecked(True)
        show = R("show_tf", QCheckBox("Hiện khung biến đổi"))
        show.setChecked(True)
        self._page("move", [auto, show, None, "Căn với canvas:",
                            *(self._ico("align_" + ic, "align_" + act, tip) for ic, act, tip in (
                                ("l", "left", "Căn trái"), ("hc", "hcenter", "Căn giữa ngang"), ("r", "right", "Căn phải"),
                                ("t", "top", "Căn trên"), ("vc", "vcenter", "Căn giữa dọc"), ("b", "bottom", "Căn dưới"))),
                            None, self._ico("flip_h", "flip_h", "Lật ngang"), self._ico("flip_v", "flip_v", "Lật dọc")])
        modes = (("sel_new", "Vùng chọn mới"), ("sel_add", "Thêm vào vùng chọn (Shift)"), ("sel_sub", "Bớt khỏi vùng chọn (Alt)"),
                 ("sel_int", "Lấy phần giao (Shift + Alt)"))
        subj = ("Chọn chủ thể", "subject", "Tự chọn người trong ảnh (giống Select Subject)")
        sam = ("Select and Mask...", "select_mask", "Tinh chỉnh mép vùng chọn (Ctrl+Alt+R)")
        for k in ("marquee", "ellipse", "lasso"):
            row = [self._icons(k + "_mode", modes), "Feather:", R(k + "_feather", spin(0, 250, 0, " px"))]
            if k != "lasso":
                row += ["Kiểu:", self._ratio(k + "_ratio", ["Tự do"])]
            self._page(k, row + [None, self._btn("Đảo vùng chọn", "invert_sel"), self._btn(*subj), self._btn(*sam)])
        self._page("wand", [self._icons("wand_mode", modes), "Tolerance:", R("wand_tol", spin(0, 255, 32)),
                            self._check("wand_contig", "Liền kề", True), self._check("wand_all", "Lấy mẫu mọi lớp"), None,
                            self._btn(*subj), self._btn(*sam)])
        self._page("object", [self._icons("object_mode", modes), "Feather:", R("object_feather", spin(0, 250, 0, " px")),
                              "Kéo khung quanh vật cần chọn", None, self._btn(*subj), self._btn(*sam)])
        qm = self._icons("quicksel_mode", modes[:3])
        qm.setCurrentIndex(1)
        self._page("quicksel", [qm, "Cỡ:", R("quicksel_size", spin(1, 2000, 40, " px")), "Quét lên vật cần chọn (Alt: bớt)", None,
                                self._btn(*subj), self._btn(*sam)])
        self._page("crop", ["Tỉ lệ:", self._ratio("crop_ratio", ["Tự do", "Ảnh gốc"]),
                            self._ico("swap", "crop_swap", "Đổi khung dọc / ngang (X)"), "O: đổi lưới gợi ý"]
                   + self._finish("Cắt"))
        self._page("pcrop", ["Kéo khung rồi đặt 4 góc theo vật bị nghiêng, Enter để cắt và nắn thẳng"] + self._finish("Cắt"))
        es = R("eye_size", QComboBox())
        es.addItems(["Điểm", "Trung bình 3×3", "Trung bình 5×5"])
        self._page("eyedropper", ["Lấy mẫu:", es, R("eye_all", QCheckBox("Mọi lớp"))])
        self.w["eye_all"].setChecked(True)
        self.rl = QLabel("Kéo một đường để đo")
        self._page("ruler", [self.rl, None, self._btn("Làm thẳng ảnh theo đường này", "straighten"), self._btn("Xoá", "cancel")])
        self._paint_pages()
        gt = R("grad_type", QComboBox())
        gt.addItems(["Linear", "Radial", "Reflected", "Diamond", "Angle"])
        gm = R("grad_mode", QComboBox())
        gm.addItems(["Màu chính → màu nền", "Màu chính → trong suốt"])
        self._page("gradient", [gt, gm, R("grad_rev", QCheckBox("Đảo")), "Opacity:",
                                R("grad_op", spin(1, 100, 100, " %"))])
        self._page("bucket", ["Tolerance:", R("bucket_tol", spin(0, 255, 32)), R("bucket_contig", QCheckBox("Liền kề")),
                              "Opacity:", R("bucket_op", spin(1, 100, 100, " %"))])
        self.w["bucket_contig"].setChecked(True)
        ff = R("text_font", QFontComboBox())
        ff.setFixedWidth(170)
        ff.currentFontChanged.connect(lambda *_: self.changed.emit())
        tb = R("text_bold", IconButton("bold", "Đậm", size=16, check=True))
        ti = R("text_italic", IconButton("italic", "Nghiêng", size=16, check=True))
        ta = self._icons("text_align", TEXT_ALIGN)
        self._page("text", [ff, R("text_size", spin(1, 2000, 72, " px")), R("text_color", ColorButton((0, 0, 0))),
                            tb, ti, ta, None, "Bấm lên ảnh để tạo chữ, gõ nội dung ở panel Properties"])
        st = R("shape_type", QComboBox())
        for k, n in (("rect", "Chữ nhật"), ("round", "Bo góc"), ("ellipse", "Elip"), ("triangle", "Tam giác"),
                     ("polygon", "Đa giác"), ("star", "Ngôi sao"), ("line", "Đường thẳng"), ("arrow", "Mũi tên"),
                     ("heart", "Trái tim"), ("bubble", "Khung thoại")):
            st.addItem(n, k)
        self._page("shape", [st, "Tô:", R("shape_fill", ColorButton((20, 115, 230))), R("shape_nofill", QCheckBox("Không tô")),
                             "Viền:", R("shape_stroke", ColorButton((255, 255, 255))), R("shape_sw", spin(0, 200, 0, " px")),
                             "Bo:", R("shape_radius", spin(0, 1000, 24, " px")), "Số cạnh:", R("shape_sides", spin(3, 60, 5))])
        for k in ("hand", "zoom"):
            self._page(k, [self._btn("100%", "zoom_100"), self._btn("Vừa màn hình", "zoom_fit"),
                           self._btn("Phóng to", "zoom_in"), self._btn("Thu nhỏ", "zoom_out")])
        self._page("pen", [self._btn("Thành vùng chọn (Ctrl+Enter)", "path_select"), self._btn("Thành hình", "path_shape"),
                           self._btn("Tô màu", "path_fill"), self._btn("Vẽ viền bằng cọ", "path_stroke"), self._btn("Xoá đường", "path_clear"),
                           None, "Bấm: góc · kéo: cong · Alt+bấm: góc ↔ cong · Ctrl+kéo: dời điểm"])
        self._page("quad", ["Kéo 4 góc"] + self._finish("Áp dụng"))
        for k, page in (("row", "marquee"), ("col", "marquee"), ("polylasso", "lasso"), ("maglasso", "lasso")):
            self.pages[k] = self.pages[page]
        self.tf = {n: spin(-100000, 100000, 0, s, 1, 1, 84) for n, s in
                   (("x", " px"), ("y", " px"), ("w", " %"), ("h", " %"), ("a", "°"))}
        for n, s in self.tf.items():
            s.valueChanged.connect(lambda *_: self.action.emit("tf_fields"))
        self._page("transform", ["X:", self.tf["x"], "Y:", self.tf["y"], "W:", self.tf["w"], "H:", self.tf["h"],
                                 "Xoay:", self.tf["a"]] + self._finish("Áp dụng"))

    def _icons(self, name, items):
        return self._reg(name, IconGroup(items))

    def _combo(self, name, items):
        c = self._reg(name, QComboBox())
        c.addItems(items)
        return c

    def _check(self, name, text, on=False, tip=""):
        k = QCheckBox(text)
        k.setChecked(on)
        k.setToolTip(tip)
        return self._reg(name, k)

    def _ratio(self, name, first):
        c = self._reg(name, QComboBox())
        for i, t in enumerate(first):
            c.addItem(t, -i)
        for a, b in RATIOS:
            c.addItem(f"{a} : {b}", a / b)
        return c

    def ratio(self, name):
        """Tỉ lệ khung (rộng / cao) đang chọn, 0 = tự do."""
        v = self.w[name].currentData()
        return self.photo_ratio() if v == -1 else max(0, v)

    def swap_ratio(self):
        """Đổi 3:2 thành 2:3..."""
        c = self.w["crop_ratio"]
        i = next((i for i in range(c.count()) if c.itemData(i) > 0 and abs(c.itemData(i) * max(1e-6, c.currentData()) - 1) < 1e-3), None)
        if i is not None:
            c.setCurrentIndex(i)

    def _paint_pages(self):
        """Trang tuỳ chọn của các công cụ vẽ. Tên giá trị: <công cụ>_size / _hard / _op / _flow / _mode..."""
        R = self._reg

        def basic(k, hard=70, size=30):
            return ["Cỡ:", R(k + "_size", spin(1, 3000, size, " px")), "Cứng:", R(k + "_hard", spin(0, 100, hard, " %"))]

        def pct(k, name, lab, v):
            return [lab, R(f"{k}_{name}", spin(1, 100, v, " %"))]

        def blend(k):
            c = R(k + "_mode", QComboBox())
            for b in cp.BLENDS:
                if b is None:
                    c.insertSeparator(c.count())
                else:
                    c.addItem(cp.BLEND_LABELS[b], b)
            c.setMaximumWidth(130)
            return ["Chế độ:", c]
        tip = self._combo("brush_tip", ["Tròn", "Phấn", "Vẩy màu", "Ngôi sao"])
        for i, t in enumerate(("round", "chalk", "spatter", "star")):
            tip.setItemData(i, t)
        self._page("brush", basic("brush") + blend("brush") + pct("brush", "op", "Opacity:", 100) + pct("brush", "flow", "Flow:", 100)
                   + [None, "Đầu cọ:", tip, "Giãn cách:", R("brush_spacing", spin(0, 300, 0, " %")),
                      "Rải:", R("brush_scatter", spin(0, 500, 0, " %"))])
        self.w["brush_spacing"].setToolTip("Khoảng cách giữa các chấm cọ (0 = tự động)")
        self._page("pencil", basic("pencil", 100, 3) + blend("pencil") + pct("pencil", "op", "Opacity:", 100))
        self._page("replace", basic("replace") + ["Đổi:", self._combo("replace_mode", ["Color", "Hue", "Saturation", "Luminosity"]),
                                                  "Lấy mẫu:", self._combo("replace_sampling", ["Liên tục", "Một lần"]),
                                                  "Tolerance:", R("replace_tol", spin(1, 100, 30, " %"))])
        self._page("history", basic("history") + pct("history", "op", "Opacity:", 100) + pct("history", "flow", "Flow:", 100)
                   + [None, "Nguồn: bấm ô đầu dòng trong panel History"])
        self._page("eraser", basic("eraser") + pct("eraser", "op", "Opacity:", 100) + pct("eraser", "flow", "Flow:", 100)
                   + ["Shift+bấm: nối thẳng"])
        self._page("bgeraser", basic("bgeraser", 70, 60) + ["Lấy mẫu:", self._combo("bgeraser_sampling", ["Liên tục", "Một lần"]),
                                                            "Tolerance:", R("bgeraser_tol", spin(1, 100, 30, " %"))])
        self._page("magiceraser", ["Tolerance:", R("magiceraser_tol", spin(0, 255, 32)), self._check("magiceraser_contig", "Liền kề", True)])
        al = "Bật: các nét sau giữ cùng khoảng cách tới điểm mẫu. Tắt: nét nào cũng bắt đầu lại từ điểm mẫu"
        for k in ("clone", "heal"):
            self._page(k, basic(k, 50) + pct(k, "op", "Opacity:", 100) + (pct(k, "flow", "Flow:", 100) if k == "clone" else [])
                       + [self._check(k + "_aligned", "Aligned", True, al), None, "Alt+bấm để lấy điểm mẫu"])
        self._page("spot", basic("spot", 60) + ["Cách vá:", self._combo("spot_mode", ["Content-Aware", "Proximity Match"]), None,
                                                "Tô lên vết cần xoá"])
        self._page("patch", [self._combo("patch_mode", ["Nguồn (Source)", "Đích (Destination)"]),
                             "Khoanh vùng lỗi rồi kéo vùng đó sang chỗ đẹp"])
        self._page("camove", [self._combo("camove_mode", ["Dời (Move)", "Nhân thêm (Extend)"]),
                              "Khoanh vật rồi kéo sang chỗ mới, chỗ cũ tự lấp"])
        self._page("redeye", ["Độ tối con ngươi:", R("redeye_dark", spin(0, 100, 50, " %")), "Bấm vào mắt đỏ hoặc kéo khung quanh mắt"])
        for k in ("blurt", "sharpt", "smudge"):
            self._page(k, basic(k, 30, 60) + pct(k, "strength", "Cường độ:", 50)
                       + ([self._check("smudge_finger", "Finger Painting", False, "Bắt đầu nét bằng màu chính")] if k == "smudge" else []))
        for k in ("dodge", "burn"):
            c = self._combo(k + "_range", ["Shadows", "Midtones", "Highlights"])
            c.setCurrentIndex(1)
            self._page(k, basic(k, 0, 120) + ["Vùng:", c] + pct(k, "strength", "Exposure:", 30)
                       + [self._check(k + "_protect", "Giữ sắc màu", True), "Alt: đổi Dodge ↔ Burn"])
        self._page("sponge", basic("sponge", 0, 120) + ["Kiểu:", self._combo("sponge_mode", ["Giảm bão hoà", "Tăng bão hoà"])]
                   + pct("sponge", "strength", "Flow:", 50))

    def set_ruler(self, a, b):
        ang = -math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        self.rl.setText(f"X: {a[0]:.0f}  Y: {a[1]:.0f}  W: {b[0] - a[0]:.0f}  H: {b[1] - a[1]:.0f}  "
                        f"A: {ang:.1f}°  L: {math.hypot(b[0] - a[0], b[1] - a[1]):.0f} px")

    # Trang của từng công cụ được đặt chỗ thẳng ở đây, không qua layout: đổi công cụ chỉ vẽ lại thanh này,
    # không bắt cả cửa sổ sắp xếp và vẽ lại.
    def show_tool(self, key, title):
        self.key, self.title = key, title
        page = self.pages.get(key, self.page)
        if page is not self.page:
            if self.page is not None:
                self.page.hide()
            self.page = page
        self._place()
        self.page.show()
        self.update()

    def _place(self):
        if self.page is not None:
            f = QFont(self.font())
            f.setBold(True)
            x = max(144, 42 + QFontMetrics(f).horizontalAdvance(self.title) + 16)
            self.page.setGeometry(x, 2, max(self.page.sizeHint().width(), self.width() - x - 8), self.height() - 5)

    def resizeEvent(self, _e):
        self._place()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#323232"))
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor("#1e1e1e"))
        if self.key in TOOL_ICON:
            theme.icon(TOOL_ICON[self.key], 20, "#ffffff").paint(p, 12, 7, 20, 20)
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(42, 0, 400, self.height() - 1), Qt.AlignVCenter | Qt.AlignLeft, self.title)

    def get(self, name, default=None):
        w = self.w.get(name)
        if w is None:
            return default
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            return w.value()
        if isinstance(w, (QCheckBox, IconButton)):
            return w.isChecked()
        if isinstance(w, IconGroup):
            return w.currentIndex()
        if isinstance(w, QFontComboBox):
            return w.currentFont().family()
        if isinstance(w, QComboBox):
            return w.currentData() if w.currentData() is not None else w.currentIndex()
        if isinstance(w, ColorButton):
            return w.color
        return default

    def set_tf(self, x, y, w, h, a):
        for k, v in zip("xywha", (x, y, w, h, a)):
            s = self.tf[k]
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)


__all__ = ["RATIOS", "TEXT_ALIGN", "OptionsBar"]
