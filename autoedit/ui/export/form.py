"""Bảng thiết lập xuất (cột giữa của tab Export), theo hộp thoại Export của Lightroom Classic: mỗi mục thu gọn được.

ExportForm.load(es) / value(): dict thiết lập, khoá xem library/exporter.EXPORT_DEFAULTS. changed phát mỗi lần đổi."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMenu, QPushButton, QSizePolicy, QSlider, QSpinBox, QVBoxLayout, QWidget)

from autoedit import LITE, host
from autoedit.engine import retouch, watermark as wm
from autoedit.library import exporter

SECTION_CSS = """
QFrame#secBody { background:#2c2c2c; border:1px solid #1c1c1c; border-top:none; }
QPushButton#secHead { background:#353535; color:#e8e8e8; border:1px solid #1c1c1c; text-align:left;
                      padding:6px 9px; font-weight:600; border-radius:0; }
QPushButton#secHead:hover { background:#3f3f3f; }
QLabel#example { color:#e8e8e8; }
"""
LOCATIONS = [("default", "Thư mục xuất (trong Cài đặt)"), ("folder", "Thư mục chọn riêng"),
             ("same", "Cùng thư mục với ảnh gốc"), ("desktop", "Desktop")]
EXISTING = [("ask", "Hỏi tôi (Ask what to do)"), ("unique", "Đặt tên mới cho file xuất"),
            ("overwrite", "Ghi đè không hỏi"), ("skip", "Bỏ qua (không xuất ảnh đó)")]
RESIZE = [("long", "Cạnh dài (Long Edge)"), ("short", "Cạnh ngắn (Short Edge)"), ("wh", "Rộng & Cao (Width & Height)"),
          ("mp", "Megapixel"), ("pct", "Phần trăm (Percentage)")]
SIZES = [("Facebook, web: cạnh dài 2048 px", "long", 2048, 0), ("Instagram dọc: vừa khung 1080 × 1350", "wh", 1080, 1350),
         ("Story, Reels: vừa khung 1080 × 1920", "wh", 1080, 1920), ("Zalo, Messenger: cạnh dài 1200 px", "long", 1200, 0),
         ("Màn hình Full HD: vừa khung 1920 × 1080", "wh", 1920, 1080), ("Màn hình 4K: vừa khung 3840 × 2160", "wh", 3840, 2160),
         ("In 10 × 15 cm (300 ppi): cạnh dài 1772 px", "long", 1772, 0), ("In A4 (300 ppi): cạnh dài 3508 px", "long", 3508, 0)]
CHROMA = [("auto", "Tự động"), ("444", "Giữ đủ màu (4:4:4)"), ("420", "Nhẹ hơn (4:2:0)")]
SPACES = [("same", "Như ảnh gốc (thường là sRGB)"), ("srgb", "sRGB (web, điện thoại)"), ("adobe", "Adobe RGB (1998) (in ấn)"),
          ("p3", "Display P3 (màn hình rộng màu)")]
TIF_COMP = [("lzw", "LZW"), ("zip", "ZIP"), ("none", "Không nén")]
SHARP_FOR = [("screen", "Màn hình (Screen)"), ("matte", "Giấy mờ (Matte Paper)"), ("glossy", "Giấy bóng (Glossy Paper)")]
SHARP_AMOUNT = [("low", "Nhẹ (Low)"), ("standard", "Vừa (Standard)"), ("high", "Mạnh (High)")]
METADATA = [("all", "Tất cả metadata (EXIF, caption)"), ("copyright", "Chỉ bản quyền (Artist, Copyright)"), ("none", "Không có")]
AFTER = [("nothing", "Không làm gì (Do nothing)"), ("explorer", f"Mở thư mục chứa ảnh xuất (Show in {host.FILES})" if host.FILES[0].isupper() else "Mở thư mục chứa ảnh xuất"),
         ("app", "Mở bằng ứng dụng khác (Open in Other Application)")]
WM_EDIT = "__edit__"


def combo(items, tip=""):
    c = QComboBox()
    c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)        # chữ dài không đẩy cả bảng rộng ra
    c.setMinimumContentsLength(min(30, max(len(t) for _k, t in items)))
    c.setMaximumWidth(340)
    for k, t in items:
        c.addItem(t, k)
    c.setToolTip(tip)
    return c


def pick(c, key):
    c.setCurrentIndex(max(0, c.findData(key)))


def muted(text=""):
    lab = QLabel(text)
    lab.setObjectName("muted")
    return lab


def spin(lo, hi, suffix="", cls=QSpinBox):
    s = cls()
    s.setRange(lo, hi)
    s.setSuffix(suffix)
    return s


class Section(QWidget):
    """Mục thu gọn được: tiêu đề ▼ / ▶, khi thu gọn hiện tóm tắt cạnh tên (như LrC)."""

    def __init__(self, title, expanded=True):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(0)
        self.title, self.summary = title, ""
        self.head = QPushButton()
        self.head.setObjectName("secHead")
        self.head.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.head.clicked.connect(lambda: self.set_expanded(self.body.isHidden()))
        self.body = QFrame()
        self.body.setObjectName("secBody")
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(12, 9, 12, 9)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(6)
        self.grid.setColumnMinimumWidth(0, 92)
        self.grid.setColumnStretch(1, 1)
        v.addWidget(self.head)
        v.addWidget(self.body)
        self.set_expanded(expanded)

    def row(self, label, *widgets, stretch_last=True):
        r = self.grid.rowCount()
        if label is not None:
            lab = QLabel(label)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.grid.addWidget(lab, r, 0)
        h = QHBoxLayout()
        h.setSpacing(8)
        for w in widgets:
            h.addWidget(QLabel(w) if isinstance(w, str) else w)
        if not stretch_last:
            h.addStretch(1)
        self.grid.addLayout(h, r, 1)
        return h

    def set_summary(self, text):
        self.summary = text
        self._head_text()

    def set_expanded(self, on):
        self.body.setVisible(on)
        self._head_text()

    def _head_text(self):
        opened = not self.body.isHidden()       # isVisible() sai khi cửa sổ chưa hiện
        extra = "" if opened or not self.summary else f"      {self.summary}"
        self.head.setText(f"{'▼' if opened else '▶'}  {self.title}{extra}".replace("&", "&&"))


class ExportForm(QWidget):
    changed = Signal()
    retouch_setup = Signal()          # nút Cài đặt của mục Retouch
    ftp_setup = Signal()

    def __init__(self, main):
        super().__init__()
        self.main = main
        self._loading, self._rt, self._wm_key = True, {}, "auto"
        self.sec = {}
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 4, 0)
        self.lay.setSpacing(0)
        for fn in (self._location, self._naming, self._file, self._sizing, self._sharpen, self._content, self._retouch, self._watermark,
                   self._metadata, self._post):
            fn()
        self.lay.addStretch(1)
        self.load(None)

    def _add(self, key, title):
        s = self.sec[key] = Section(title)
        self.lay.addWidget(s)
        return s

    def _watch(self, *widgets):
        for w in widgets:
            sig = (w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged if isinstance(w, QLineEdit) else
                   w.toggled if isinstance(w, QCheckBox) else w.valueChanged)
            sig.connect(self._update)

    # ======================================================== các mục
    def _location(self):
        s = self._add("location", "Export Location: nơi lưu")
        self.c_loc = combo(LOCATIONS)
        s.row("Export To:", self.c_loc, stretch_last=False)
        self.e_folder = QLineEdit()
        self.e_folder.setPlaceholderText("Chọn thư mục...")
        self.e_folder.setToolTip("Folder\nThư mục nhận file xuất. Gõ đường dẫn hoặc bấm Choose...")
        b = QPushButton("Choose...")
        b.clicked.connect(self._choose_folder)
        s.row("Folder:", self.e_folder, b)
        self.k_sub = QCheckBox("Đặt vào thư mục con:")
        self.e_sub = QLineEdit()
        s.row("Subfolder:", self.k_sub, self.e_sub)
        self.l_folder = muted()
        self.l_folder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.l_folder.setWordWrap(True)
        s.row("", self.l_folder)
        self.c_exist = combo(EXISTING, "Khi trong thư mục đã có file trùng tên")
        s.row("Existing Files:", self.c_exist, stretch_last=False)
        self._watch(self.c_loc, self.c_exist, self.e_folder, self.e_sub, self.k_sub)

    def _naming(self):
        s = self._add("naming", "File Naming: đặt tên file")
        self.k_rename = QCheckBox("Đổi tên theo:")
        self.c_rename = combo(exporter.RENAME_TEMPLATES)
        s.row("Rename To:", self.k_rename, self.c_rename, stretch_last=False)
        self.e_template = QLineEdit()
        self.e_template.setToolTip("Gõ chữ và các biến trong ngoặc nhọn")
        self.b_vars = QPushButton("Chèn biến")
        m = QMenu(self.b_vars)
        for k, t in exporter.NAME_VARS:
            m.addAction(f"{k}   {t}", lambda k=k: (self.e_template.insert(k), self.e_template.setFocus()))
        self.b_vars.setMenu(m)
        s.row("Template:", self.e_template, self.b_vars)
        self.e_custom = QLineEdit()
        self.e_custom.setPlaceholderText("vd: ThuanHai_vs_HaiCa")
        self.s_start = spin(0, 999999)
        s.row("Custom Text:", self.e_custom, "Start Number:", self.s_start)
        self.l_example = QLabel()
        self.l_example.setObjectName("example")
        self.c_case = combo([("lower", "chữ thường (.jpg)"), ("upper", "CHỮ HOA (.JPG)")])
        s.row("Extensions:", self.c_case, stretch_last=False)
        s.row("Example:", self.l_example)
        self._watch(self.c_rename, self.c_case, self.k_rename, self.e_template, self.e_custom, self.s_start)

    def _file(self):
        s = self._add("file", "File Settings: định dạng")
        self.c_format = combo(exporter.FORMATS)
        self.c_space = combo(SPACES, "Đăng web, gửi điện thoại: sRGB. Adobe RGB chỉ dùng khi nhà in yêu cầu.")
        s.row("Image Format:", self.c_format, stretch_last=False)
        s.row("Color Space:", self.c_space, stretch_last=False)
        self.sl_q = QSlider(Qt.Horizontal)
        self.sl_q.setRange(10, 100)
        self.s_q = spin(10, 100)
        self.sl_q.valueChanged.connect(self.s_q.setValue)
        self.s_q.valueChanged.connect(self.sl_q.setValue)
        s.row("Quality:", self.sl_q, self.s_q)
        self.k_limit = QCheckBox("Giới hạn dung lượng:")
        self.s_limit = spin(50, 100000, " KB")
        s.row("File Size:", self.k_limit, self.s_limit, stretch_last=False)
        self.c_chroma = combo(CHROMA, "JPEG lưu màu đầy đủ hay giảm một nửa. Tự động: chất lượng từ 90 trở lên thì giữ đủ.")
        self.k_prog = QCheckBox("Progressive (hiện dần trên web)")
        self.w_jpg = self._line(s, "JPEG:", "Màu:", self.c_chroma, self.k_prog)
        self.c_bits = combo([(8, "8 bit"), (16, "16 bit")], "16 bit: chuyển màu mịn hơn khi còn chỉnh tiếp, file nặng gấp đôi")
        self.c_tif = combo(TIF_COMP)
        self.l_tif = QLabel("Nén:")
        self.w_bits = self._line(s, "Bit Depth:", self.c_bits, self.l_tif, self.c_tif)
        self._watch(self.c_format, self.c_space, self.k_limit, self.s_limit, self.s_q, self.c_chroma, self.k_prog, self.c_bits, self.c_tif)

    @staticmethod
    def _line(s, label, *widgets):
        """Một dòng ẩn / hiện được cả nhãn -> danh sách widget của dòng."""
        r = s.grid.rowCount()
        h = s.row(label, *widgets, stretch_last=False)
        return [s.grid.itemAtPosition(r, 0).widget()] + [h.itemAt(i).widget() for i in range(h.count()) if h.itemAt(i).widget()]

    def _sizing(self):
        s = self._add("sizing", "Image Sizing: kích thước")
        self.k_resize = QCheckBox("Đổi cỡ theo:")
        self.c_resize = combo(RESIZE)
        b = self.b_sizes = QPushButton("Cỡ hay dùng")
        m = QMenu(b)
        for t, mode, w, h in SIZES:
            m.addAction(t, lambda mode=mode, w=w, h=h: self._use_size(mode, w, h))
        b.setMenu(m)
        s.row("Resize to Fit:", self.k_resize, self.c_resize, b, stretch_last=False)
        self.s_w, self.s_h = spin(16, 30000, " px"), spin(16, 30000, " px")
        self.s_w.setToolTip("Size\nCạnh hoặc bề rộng tối đa. Ảnh nhỏ hơn mức này giữ nguyên nếu có tích Không phóng to.")
        self.s_h.setToolTip("Size\nChiều cao tối đa, dùng khi chọn cỡ theo khung.")
        self.l_x = QLabel("×")
        self.s_mp = spin(0.1, 200, " MP", QDoubleSpinBox)
        self.s_pct = spin(1, 400, " %")
        self.k_enlarge = QCheckBox("Không phóng to (Don't Enlarge)")
        s.row("Size:", self.s_w, self.l_x, self.s_h, self.s_mp, self.s_pct, self.k_enlarge, stretch_last=False)
        self.s_ppi = spin(30, 1200, " ppi")
        self.l_size = muted()
        s.row("Resolution:", self.s_ppi, self.l_size, stretch_last=False)
        self._watch(self.c_resize, self.k_resize, self.k_enlarge, self.s_w, self.s_h, self.s_mp, self.s_pct, self.s_ppi)

    def _sharpen(self):
        s = self._add("sharpen", "Output Sharpening: làm nét khi xuất")
        self.k_sharp = QCheckBox("Làm nét cho:")
        self.c_sharp, self.c_amount = combo(SHARP_FOR), combo(SHARP_AMOUNT)
        s.row("Sharpen For:", self.k_sharp, self.c_sharp, stretch_last=False)
        s.row("Amount:", self.c_amount, stretch_last=False)
        self._watch(self.k_sharp, self.c_sharp, self.c_amount)

    def _content(self):
        s = self._add("content", "Nội dung ảnh: áp những chỉnh sửa nào")
        self.k_edit = QCheckBox("Chỉnh màu, retouch, khử nháy đèn")
        self.k_sdn = QCheckBox("Smart Denoise")
        self.k_sdn.setToolTip("Bỏ tích: xuất ngay với ảnh chưa khử nhiễu, không phải chờ AI. Thiết lập của ảnh giữ nguyên")
        self.k_crop = QCheckBox("Crop")
        self.k_design = QCheckBox("Khung và lớp thiết kế đã làm ở tab Edit")
        for label, k in (("Áp vào ảnh:", self.k_edit), ("", self.k_sdn), ("", self.k_crop), ("", self.k_design)):
            s.row(label, k)
        self._watch(self.k_edit, self.k_sdn, self.k_crop, self.k_design)

    def _retouch(self):
        s = self._add("retouch", "Retouch: da mặt")
        self.k_rt = QCheckBox("Retouch tất cả ảnh khi xuất")
        self.k_rt.setToolTip("Tắt: chỉ ảnh đã chỉnh riêng ở tab Retouch mới có retouch")
        self.b_rt = QPushButton("Cài đặt...")
        self.b_rt.setToolTip("Sang tab Retouch với ảnh đầu tiên trong nhóm xuất để xem trước và chỉnh, xác nhận xong quay lại đây")
        self.b_rt.clicked.connect(self.retouch_setup)
        if LITE:
            self.b_rt.hide()                         # bản Lite không có tab Retouch: dùng mức đang đặt
        s.row("", self.k_rt, self.b_rt, stretch_last=False)
        self.k_rt_tools = {g: QCheckBox(name.replace("&", "&&")) for g, name, _ks in retouch.TOOLS}
        s.row("Công cụ:", *self.k_rt_tools.values(), stretch_last=False)
        self.l_rt = QLabel("")
        self.l_rt.setObjectName("example")
        s.row("Mức đang đặt:", self.l_rt)
        self.k_rt_keep = QCheckBox("Ảnh đã retouch riêng thì giữ thiết lập của ảnh đó")
        s.row("", self.k_rt_keep)
        self._watch(self.k_rt, self.k_rt_keep, *self.k_rt_tools.values())

    def _watermark(self):
        s = self._add("watermark", "Watermarking: logo, chữ bản quyền")
        self.k_wm = QCheckBox("Gắn:")
        self.c_wm = combo([("auto", "Logo CES (theo Cài đặt)")])
        self.b_wm = QPushButton("Sửa...")
        self.b_wm.setToolTip("Mở Watermark Editor")
        self.b_wm.clicked.connect(self.edit_watermark)
        s.row("Watermark:", self.k_wm, self.c_wm, self.b_wm, stretch_last=False)
        self.c_wm.activated.connect(self._wm_chosen)
        self._watch(self.k_wm)

    def _metadata(self):
        s = self._add("metadata", "Metadata: thông tin ghi trong file")
        self.c_meta = combo(METADATA)
        s.row("Include:", self.c_meta, stretch_last=False)
        self.k_person = QCheckBox("Bỏ tên người")
        self.k_person.setToolTip("Bỏ tên tác giả (Artist), chủ máy ảnh, Author khỏi EXIF")
        self.k_gps = QCheckBox("Bỏ vị trí GPS")
        self.k_nocap = QCheckBox("Bỏ caption, từ khoá")
        s.row("Remove:", self.k_person, self.k_gps, self.k_nocap, stretch_last=False)
        self.e_artist, self.e_copy = QLineEdit(), QLineEdit()
        for e in (self.e_artist, self.e_copy):
            e.setPlaceholderText("trống = giữ như ảnh gốc")
        s.row("Tác giả:", self.e_artist)
        s.row("Bản quyền:", self.e_copy)
        self._watch(self.c_meta, self.k_person, self.k_gps, self.k_nocap, self.e_artist, self.e_copy)

    def _post(self):
        s = self._add("post", "Post-Processing: sau khi xuất")
        self.c_after = combo(AFTER)
        self.c_after.setToolTip("After Export\nXuất xong thì mở thư mục, mở bằng ứng dụng khác hoặc không làm gì.")
        s.row("After Export:", self.c_after, stretch_last=False)
        self.e_app = QLineEdit()
        self.e_app.setPlaceholderText("Chọn ứng dụng (vd Photoshop, Zalo)...")
        self.b_app = QPushButton("Choose...")
        self.b_app.clicked.connect(self._choose_app)
        s.row("Application:", self.e_app, self.b_app)
        self.k_ftp = QCheckBox("Upload FTP")
        self.b_ftp = QPushButton("Cài đặt FTP...")
        self.b_ftp.clicked.connect(self.ftp_setup)
        self.k_beep = QCheckBox("Kêu bíp khi xong")
        s.row("Thêm:", self.k_ftp, self.b_ftp, self.k_beep, stretch_last=False)
        self._watch(self.c_after, self.e_app, self.k_ftp, self.k_beep)

    # ======================================================== nạp / đọc thiết lập
    def _binds(self):
        """[(khoá, widget)]: một chỗ duy nhất nối thiết lập với ô trên màn hình."""
        return (("location", self.c_loc), ("folder", self.e_folder), ("subfolder_on", self.k_sub), ("subfolder", self.e_sub),
                ("existing", self.c_exist), ("rename_on", self.k_rename), ("rename", self.c_rename), ("custom", self.e_custom),
                ("template", self.e_template), ("start", self.s_start), ("ext_case", self.c_case), ("format", self.c_format),
                ("quality", self.s_q), ("limit_on", self.k_limit), ("limit_kb", self.s_limit), ("chroma", self.c_chroma),
                ("progressive", self.k_prog), ("bits", self.c_bits), ("tif_comp", self.c_tif), ("colorspace", self.c_space),
                ("resize_on", self.k_resize), ("resize_mode", self.c_resize), ("resize_w", self.s_w), ("resize_h", self.s_h),
                ("resize_mp", self.s_mp), ("resize_pct", self.s_pct), ("no_enlarge", self.k_enlarge), ("ppi", self.s_ppi),
                ("sharpen_on", self.k_sharp), ("sharpen_for", self.c_sharp), ("sharpen_amount", self.c_amount),
                ("use_edit", self.k_edit), ("use_sdn", self.k_sdn), ("use_crop", self.k_crop), ("use_design", self.k_design),
                ("retouch_on", self.k_rt), ("retouch_keep", self.k_rt_keep), ("watermark_on", self.k_wm),
                ("metadata", self.c_meta), ("strip_person", self.k_person), ("strip_gps", self.k_gps), ("strip_caption", self.k_nocap),
                ("artist", self.e_artist), ("copyright", self.e_copy), ("after", self.c_after), ("app_path", self.e_app),
                ("beep", self.k_beep), ("ftp", self.k_ftp))

    def load(self, es):
        self._loading = True
        es = exporter.settings(es)
        for key, w in self._binds():
            v = es[key]
            if isinstance(w, QComboBox):
                pick(w, v)
            elif isinstance(w, QLineEdit):
                w.setText(v)
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            else:
                w.setValue(float(v) if isinstance(w, QDoubleSpinBox) else int(v))
        self._rt = dict(es["retouch"] or {})
        for g, k in self.k_rt_tools.items():
            k.setChecked(g in es["retouch_tools"])
        self._fill_wm(es["watermark"])
        self._loading = False
        self._update()

    def value(self):
        out = {}
        for key, w in self._binds():
            out[key] = (w.currentData() if isinstance(w, QComboBox) else w.text().strip() if isinstance(w, QLineEdit) else
                        w.isChecked() if isinstance(w, QCheckBox) else w.value())
        out.update(retouch=dict(self._rt), retouch_tools=[g for g, k in self.k_rt_tools.items() if k.isChecked()], watermark=self._wm_key)
        return exporter.settings(out)

    def problem(self, es):
        """Thiếu gì mà chưa xuất được -> câu báo, đủ rồi -> ""."""
        if es["location"] == "folder" and not es["folder"]:
            return "Chưa chọn thư mục xuất (mục Export Location, dòng Folder)."
        if es["after"] == "app" and not es["app_path"]:
            return "Chưa chọn ứng dụng mở ảnh (mục Post-Processing, dòng Application)."
        if es["retouch_on"] and es["use_edit"] and not es["retouch_tools"]:
            return "Đang bật Retouch nhưng chưa chọn công cụ nào (Heal, Dodge & Burn, Portrait Volumes, Làm trắng răng)."
        return ""

    # ======================================================== cập nhật theo lựa chọn
    def _update(self, *_a):
        """Bật tắt các ô theo lựa chọn đang có và viết lại dòng tóm tắt của từng mục."""
        if self._loading:
            return
        es = self.value()
        sm = lambda k, t: self.sec[k].set_summary(t)          # noqa: E731
        self.e_folder.setEnabled(es["location"] == "folder")
        self.e_sub.setEnabled(es["subfolder_on"])
        d = exporter.export_dir(es, self.main.default_export_dir() if self.main.catalog else "<thư mục xuất>",
                                os.path.join("<thư mục ảnh gốc>", "x.jpg"))
        self.l_folder.setText(d)
        sm("location", d)
        on, t = es["rename_on"], es["rename"]
        self.c_rename.setEnabled(on)
        for w in (self.e_template, self.b_vars):
            w.setEnabled(on and t == "template")
        self.e_custom.setEnabled(on and (t.startswith("custom") or t == "template" and "{chu}" in es["template"]))
        self.s_start.setEnabled(on and t not in ("filename", "date_filename"))
        fmt = es["format"]
        lossy, deep = fmt in exporter.LOSSY, fmt in ("png", "tif")
        for w in (self.sl_q, self.s_q, self.k_limit):
            w.setEnabled(lossy)
        self.s_limit.setEnabled(lossy and es["limit_on"])
        for w in self.w_jpg:
            w.setVisible(fmt == "jpg")
        for w in self.w_bits:
            w.setVisible(deep)
        for w in (self.l_tif, self.c_tif):
            w.setVisible(fmt == "tif")
        summary = exporter.summary(es).split(" · ")
        sm("file", summary[0] + ("" if es["colorspace"] == "same" else " · " + self.c_space.currentText().split(" (")[0]))
        r, m = es["resize_on"], es["resize_mode"]
        for w in (self.c_resize, self.k_enlarge, self.s_w, self.s_h, self.s_mp, self.s_pct):
            w.setEnabled(r)
        for w, vis in ((self.s_h, m == "wh"), (self.l_x, m == "wh"), (self.s_w, m not in ("mp", "pct")), (self.s_mp, m == "mp"),
                       (self.s_pct, m == "pct")):
            w.setVisible(vis)
        sm("sizing", f"{summary[1]} · {es['ppi']} ppi")
        self.c_sharp.setEnabled(es["sharpen_on"])
        self.c_amount.setEnabled(es["sharpen_on"])
        sm("sharpen", f"{self.c_sharp.currentText()}, {self.c_amount.currentText()}" if es["sharpen_on"] else "Tắt")
        off = [n for k, n in (("use_edit", "chỉnh màu"), ("use_sdn", "Smart Denoise"), ("use_crop", "crop"), ("use_design", "thiết kế")) if not es[k]]
        sm("content", "Không áp " + ", ".join(off) if off else "Đầy đủ như trong app")
        rt = retouch.export_summary(es) or "Chưa chọn công cụ nào"
        self.k_rt.setEnabled(es["use_edit"])
        self.k_sdn.setEnabled(es["use_edit"])
        for w in (*self.k_rt_tools.values(), self.k_rt_keep):
            w.setEnabled(es["retouch_on"] and es["use_edit"])
        self.l_rt.setText(rt)
        sm("retouch", rt if es["retouch_on"] and es["use_edit"] else "Tắt")
        self.c_wm.setEnabled(es["watermark_on"])
        sm("watermark", self.c_wm.currentText().lstrip("★ ") if es["watermark_on"] else "Không gắn")
        meta = es["metadata"]
        self.k_nocap.setEnabled(meta == "all")
        for w in (self.k_person, self.k_gps):
            w.setEnabled(meta != "none")
        for w in (self.e_artist, self.e_copy):
            w.setEnabled(meta != "none")
        sm("metadata", self.c_meta.currentText().split(" (")[0] + "".join(
            f" · bỏ {n}" for k, n in (("strip_gps", "GPS"), ("strip_person", "tên người"), ("strip_caption", "caption")) if es[k] and meta != "none"))
        app = es["after"] == "app"
        self.e_app.setEnabled(app)
        self.b_app.setEnabled(app)
        sm("post", self.c_after.currentText().split(" (")[0] + (" · upload FTP" if es["ftp"] else "") + (" · kêu bíp" if es["beep"] else ""))
        self.changed.emit()

    def set_example(self, name, size_text):
        self.l_example.setText(name)
        self.sec["naming"].set_summary(name)
        self.l_size.setText(size_text)

    def _use_size(self, mode, w, h):
        self._loading = True
        self.k_resize.setChecked(True)
        pick(self.c_resize, mode)
        self.s_w.setValue(w)
        self.s_h.setValue(h or w)
        self._loading = False
        self._update()

    def set_retouch(self, rt):
        """Mức vừa xác nhận ở tab Retouch."""
        on = [g for g, _n, ks in retouch.TOOLS if any(rt.get(k) for k in ks)]
        self.load({**self.value(), "retouch_on": bool(on), "retouch_tools": on or self.value()["retouch_tools"], "retouch": rt})

    # ======================================================== watermark
    def _fill_wm(self, key):
        mine = self.main.cfg.get("watermarks") or {}
        self.c_wm.blockSignals(True)
        self.c_wm.clear()
        self.c_wm.addItem("Logo CES (theo Cài đặt)", "auto")
        for n in wm.BUILTIN:
            self.c_wm.addItem(f"★ {n}", n)
        for n in sorted(mine):
            self.c_wm.addItem(n, n)
        self.c_wm.insertSeparator(self.c_wm.count())
        self.c_wm.addItem("Sửa watermark... (Edit Watermarks)", WM_EDIT)
        pick(self.c_wm, key)
        self._wm_key = self.c_wm.currentData()
        self.c_wm.blockSignals(False)

    def _wm_chosen(self, _i):
        if self.c_wm.currentData() == WM_EDIT:
            self.edit_watermark()
        else:
            self._wm_key = self.c_wm.currentData()
            self._update()

    def edit_watermark(self):
        from autoedit.ui.export.watermark_dialog import WatermarkEditor
        m, cur = self.main, self._wm_key
        samples = [i.path for i in (m.selected_items() or m.model.items)[:200]]
        d = WatermarkEditor(wm.from_logo_cfg(m.cfg["logo"]) if cur == "auto" else None, None if cur == "auto" else cur,
                            m.cfg.get("watermarks") or {}, samples, m.logo_path(), self.window(), self._out_width)
        saved = d.exec() and d.saved_name
        m.cfg["watermarks"] = d.user_wms                  # lưu, sửa hoặc xoá trong Editor
        self._fill_wm(d.saved_name if saved else cur if cur in d.user_wms or cur == "auto" or cur in wm.BUILTIN else "auto")
        if saved:
            self.k_wm.setChecked(True)
        self._update()

    def _out_width(self, path):
        """Bề rộng (px) của ảnh khi xuất theo Image Sizing đang chọn, chưa tính crop."""
        w, h = exporter.photo_info(path)[3:]
        return w and w * exporter.output_scale(w, h, None, exporter.settings(self.value()))

    # ======================================================== chọn file / thư mục
    def _choose_app(self):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn ứng dụng mở ảnh sau khi xuất", "",
                                           host.APPS)
        if p:
            self.e_app.setText(p)
            pick(self.c_after, "app")

    def _choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục xuất", self.e_folder.text() or self.main.default_export_dir())
        if d:
            self.e_folder.setText(d)
            pick(self.c_loc, "folder")
