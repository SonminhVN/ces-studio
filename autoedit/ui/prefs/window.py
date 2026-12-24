"""Cửa sổ Cài đặt, chia thẻ như Preferences của Lightroom Classic."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTabWidget, QVBoxLayout,
                               QWidget)

from autoedit import host, sysmem
from autoedit.engine import accel
from autoedit.engine import colorprofile as cp
from autoedit.library import naming
from autoedit.ui import prefs
from autoedit.ui.common import theme
from autoedit.ui.common.dialogs import FtpDialog
from autoedit.ui.common.shell import RAW_JPG, fill_presets
from autoedit.ui.main_gpu import NETS
from autoedit.ui.prefs import ops

POSITIONS = [("top-left", "Trên trái"), ("top-center", "Trên giữa"), ("top-right", "Trên phải"), ("center", "Chính giữa"),
             ("bottom-left", "Dưới trái"), ("bottom-center", "Dưới giữa"), ("bottom-right", "Dưới phải")]
GREYS = [("#000000", "Đen"), ("#161616", "Rất tối"), ("#262626", "Xám tối"), ("#4a4a4a", "Xám vừa"), ("#808080", "Xám trung tính"), ("#c8c8c8", "Xám sáng"),
         ("#ffffff", "Trắng")]


def note(text):
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color:#9a9a9a")
    return lab


RAM_STEPS = (1536, 2048, 3072, 4096, 6144, 8192, 12288, 16384, 24576, 32768, 49152, 65536)       # MB


class Section(QGroupBox):
    """Một nhóm có tiêu đề: nhãn bên trái, ô nhập bên phải."""

    def __init__(self, title, page):
        super().__init__(title)
        self.g = QGridLayout(self)
        self.g.setContentsMargins(12, 8, 12, 10)
        self.g.setHorizontalSpacing(12)
        self.g.setVerticalSpacing(8)
        self.g.setColumnMinimumWidth(0, 230)
        self.g.setColumnStretch(1, 1)
        page.addWidget(self)

    def row(self, label, *widgets, tip=""):
        r = self.g.rowCount()
        self.g.addWidget(QLabel(label), r, 0)
        h = QHBoxLayout()
        h.setSpacing(8)
        for w in widgets:
            wide = isinstance(w, (QLineEdit, QLabel))
            h.addWidget(w, 1 if wide else 0)
            if tip:
                w.setToolTip(tip)
        if not any(isinstance(w, (QLineEdit, QLabel)) for w in widgets):
            h.addStretch(1)
        self.g.addLayout(h, r, 1)
        return widgets[0]

    def wide(self, w):
        self.g.addWidget(w, self.g.rowCount(), 0, 1, 2)
        return w


class PrefsDialog(QDialog):
    TABS = ("Chung", "Preset", "Tự động", "Mở app ngoài", "File", "Giao diện", "Hiệu năng", "Màn hình", "Mạng")

    def __init__(self, main, tab=0):
        super().__init__(main)
        self.main, self.cfg = main, main.cfg
        self.binds = []                      # (đường dẫn trong cfg, hàm đọc ô, giá trị lúc mở)
        self.restart = False
        self.setWindowTitle("Cài đặt")
        self.resize(860, 700)
        theme.style_dialog(self)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("prefTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        for name, build in zip(self.TABS, (self._general, self._presets, self._auto, self._external, self._files, self._look, self._speed, self._screens,
                                           self._net)):
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(14, 6, 14, 12)
            lay.setSpacing(4)
            build(lay)
            lay.addStretch(1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QScrollArea.NoFrame)
            sc.setWidget(page)
            self.tabs.addTab(sc, name)
        self.tabs.setCurrentIndex(tab)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 12)
        lay.setSpacing(10)
        lay.addWidget(self.tabs, 1)
        bb = QDialogButtonBox()
        b = bb.addButton("Khởi động lại app", QDialogButtonBox.ResetRole)
        b.setToolTip("Lưu cài đặt rồi mở lại app, cho các mục cần khởi động lại (cỡ giao diện, số tiến trình)")
        b.clicked.connect(self._restart)
        self.b_ok = bb.addButton("OK", QDialogButtonBox.AcceptRole)
        self.b_ok.setObjectName("primary")
        self.b_ok.setDefault(True)
        bb.addButton("Huỷ", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    # ------------------------------------------------------------ gắn ô với cài đặt
    def _get(self, path, default=None):
        sec, key = path.split(".")
        if sec == "prefs":
            return prefs.get(self.cfg, key)
        return (self.cfg.get(sec) or {}).get(key, default)

    def bind(self, w, path, default=None, k=1):
        """Ô w đọc và ghi cfg[mục][khoá]. k: hệ số giữa số trên ô và số trong cfg (phần trăm: 100)."""
        v = self._get(path, default)
        if isinstance(w, QCheckBox):
            w.setChecked(bool(v))
            read = w.isChecked
        elif isinstance(w, QComboBox):
            i = w.findData(v)
            if i < 0 and isinstance(v, str) and v:
                w.addItem(os.path.basename(v) or v, v)
                i = w.count() - 1
            w.setCurrentIndex(max(0, i))
            read = w.currentData
        elif isinstance(w, (QSpinBox, QDoubleSpinBox)):
            w.setValue(type(w.value())(v * k))
            read = lambda: w.value() / k if k != 1 else w.value()      # noqa: E731
        else:
            w.setText(str(v or ""))
            read = lambda: w.text().strip()                            # noqa: E731
        self.binds.append((path, read, read()))
        return w

    def check(self, text, path, default=None, tip=""):
        w = self.bind(QCheckBox(text), path, default)
        w.setToolTip(tip)
        return w

    def combo(self, items, path, default=None):
        w = QComboBox()
        for key, text in items:
            w.addItem(text, key)
        return self.bind(w, path, default)

    def spin(self, lo, hi, path, default=None, step=1, suffix="", k=1, dec=0, special=""):
        w = QDoubleSpinBox() if dec else QSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        if dec:
            w.setDecimals(dec)
        w.setSuffix(suffix)
        w.setSpecialValueText(special)
        w.setMinimumWidth(110)
        return self.bind(w, path, default, k)

    def button(self, text, fn, tip=""):
        b = QPushButton(text)
        b.setAutoDefault(False)
        b.setToolTip(tip)
        b.clicked.connect(lambda: fn())
        return b

    def path_row(self, sec, label, path, kind, default="", clear=""):
        """clear: chữ trên nút trả ô về trống."""
        e = self.bind(QLineEdit(), path, default)

        def pick():
            p = QFileDialog.getExistingDirectory(self, label, e.text()) if kind == "dir" else QFileDialog.getOpenFileName(self, label, e.text(), kind)[0]
            if p:
                e.setText(os.path.normpath(p))
        sec.row(label, e, self.button("Chọn...", pick), *([self.button(clear, e.clear)] if clear else []))
        return e

    def changes(self):
        """{đường dẫn: giá trị mới} của những ô người dùng đã đổi."""
        return {path: read() for path, read, old in self.binds if read() != old}

    def _restart(self):
        self.restart = True
        self.accept()

    # ------------------------------------------------------------ Chung
    def _general(self, p):
        s = Section("Khởi động", p)
        s.row("Khi mở app", self.combo([("last", "Mở thư mục làm việc lần trước"), ("none", "Không mở thư mục nào")], "prefs.start"))
        s.row("", self.check("Hiện màn hình chào", "prefs.splash", tip="Tắt: app mở nhanh hơn một chút, các mô hình AI nạp sau"))
        s.row("", self.check("Hỏi lại khi thoát", "prefs.ask_exit", tip="Còn việc đang chép, xuất hoặc upload dở thì app vẫn hỏi"))
        s = Section("Nhập ảnh", p)
        s.row("", self.check("Tự mở cửa sổ Ingest khi cắm thẻ nhớ", "ingest.watch", True))
        s.row("Chụp RAW + JPG", self.combo(RAW_JPG, "live.raw_jpg", "raw"))
        s.row("", self.check("Phân tích AI mọi ảnh ngay khi mở thư mục", "app.analyze_open",
                             tip="Đo sẵn độ nét, mặt, mắt để bấm Chạy lọc là có kết quả ngay. Tắt: mở thư mục nhẹ máy, app chỉ phân tích khi bạn bấm Chạy lọc"))
        s = Section("Âm báo khi xong", p)
        for label, key in (("Nhập ảnh (Ingest, FTP, chép)", "import"), ("Tether: mỗi ảnh vừa về", "tether"), ("Xuất ảnh", "export"),
                           ("Chỉnh ảnh bằng AI", "ai")):
            c = self.combo(ops.SOUNDS, "prefs.snd_" + key)
            c.addItem("Chọn file .wav...", "?")
            c.setProperty("last", c.currentIndex())
            c.activated.connect(lambda i, c=c: self._sound(c, i))
            s.row(label, c, self.button("Nghe thử", lambda c=c: ops.play(c.currentData())))
        s = Section("Lời nhắc", p)
        s.row("", self.check("Tự hiện hướng dẫn nhanh khi mở một tab lần đầu", "app.tours_on", True))
        s.row("", self.button("Hiện lại mọi lời nhắc và hướng dẫn", self._reset_notes, "Bật lại hướng dẫn nhanh, thẻ mô tả và các câu hỏi đã tắt"))

    def _sound(self, c, i):
        if c.itemData(i) == "?":
            f = QFileDialog.getOpenFileName(self, "Chọn âm báo", "", "Âm thanh (*.wav)")[0]
            if f:
                f = os.path.normpath(f)
                c.insertItem(c.count() - 1, os.path.basename(f), f)
                c.setCurrentIndex(c.count() - 2)
            else:
                c.setCurrentIndex(c.property("last"))
        c.setProperty("last", c.currentIndex())
        ops.play(c.currentData())

    def _reset_notes(self):
        self.main.reset_tours()
        self.cfg.setdefault("prefs", {})["ask_exit"] = True
        self.cfg["app"].update(tours_on=True, hover_help=True)
        for path, read, _old in self.binds:
            if path in ("prefs.ask_exit", "app.tours_on", "app.hover_help"):
                read.__self__.setChecked(True)
        self.main.cards.apply_cfg()
        self.main.save_cfg()

    # ------------------------------------------------------------ Preset
    def _presets(self, p):
        m = self.main
        s = Section("Preset tự áp cho ảnh mới", p)
        c = QComboBox()
        fill_presets(c, m, "Không áp preset")
        c.setCurrentIndex(max(0, c.findData(m.ingest_preset())))
        self.c_preset, self.preset0 = c, c.currentData()
        s.row("Mọi ảnh", c, tip="Áp ngay khi mở thư mục, Ingest, Live Ingest, nhận từ FTP")
        s.wide(note("Riêng từng máy ảnh: chọn preset khác cho máy đó, vd hai thân máy lên màu khác nhau."))
        cams = sorted({i.camera for i in m.model.items if i.camera} | set(m.live_cfg().get("by_camera") or {}))
        t = self.t_cams = QTableWidget(len(cams), 2)
        t.setHorizontalHeaderLabels(["Máy ảnh", "Preset"])
        t.verticalHeader().hide()
        t.horizontalHeader().setStretchLastSection(True)
        t.setColumnWidth(0, 260)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionMode(QTableWidget.NoSelection)
        t.setMinimumHeight(140)
        self.cams = []
        for r, cam in enumerate(cams):
            t.setCellWidget(r, 0, QLabel("  " + cam))
            c = QComboBox()
            fill_presets(c, m, "Như mọi ảnh")
            c.insertItem(1, "Không áp preset", "-")
            c.setCurrentIndex(max(0, c.findData((m.live_cfg().get("by_camera") or {}).get(cam, ""))))
            t.setCellWidget(r, 1, c)
            t.setRowHeight(r, 32)
            self.cams.append((cam, c))
        s.wide(t if cams else note("Mở một thư mục ảnh trước, máy ảnh có trong đó sẽ hiện ở đây."))
        s = Section("Thư viện preset", p)
        d = m.develop_tab
        s.row("Preset Develop", self.button("Nhập từ Lightroom, LUT...", d.import_lr_files), self.button("Get more...", d.get_more),
              self.button("Mở thư mục preset", lambda: self._open(d.dev_dir())))
        s.row("Preset màu và máy ảnh", self.button("Mở thư mục", lambda: self._open(m.preset_dir)))

    def _open(self, d):
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ------------------------------------------------------------ Tự động
    def _auto(self, p):
        pct = {"suffix": " %", "k": 100}
        s = Section("Auto màu", p)
        s.row("Theo độ sáng của màu đích", self.spin(0, 100, "tone_match.strength", .85, 5, **pct))
        s.row("Khử ám màu", self.spin(0, 100, "white_balance.strength", .9, 5, **pct), tip="0 = giữ nguyên white balance của ảnh")
        s.row("Căn sáng khuôn mặt", self.spin(0, 100, "face.strength", .85, 5, **pct))
        s.row("", self.check("Đồng bộ độ bão hoà theo màu đích", "saturation_match.enabled", True))
        s.row("", self.check("Khớp từng dải màu, màu da, vùng màu chuẩn theo preset", "hue_match.enabled", cp.HUE_DEFAULTS["enabled"]))
        s.row("Mức khớp dải màu", self.spin(0, 100, "hue_match.strength", cp.HUE_DEFAULTS["strength"], 5, **pct))
        s.row("Kéo màu da về đích", self.spin(0, 100, "hue_match.skin_strength", cp.HUE_DEFAULTS["skin_strength"], 5, **pct))
        s.row("Kéo vùng màu chuẩn", self.spin(0, 100, "hue_match.anchor_strength", cp.HUE_DEFAULTS["anchor_strength"], 5, **pct))
        if self.cfg["app"].get("ref"):       # người dùng từng tự chọn ảnh mẫu riêng: cho xem và xoá. Cách mới: Preset màu
            self.path_row(s, "Ảnh mẫu riêng", "app.ref", "Ảnh (*.jpg *.jpeg *.png)")
        s = Section("Gắn logo", p)
        self.path_row(s, "Logo", "logo.path", "PNG (*.png)")
        self.path_row(s, "Logo cho nền sáng (tuỳ chọn)", "logo.path_dark", "PNG (*.png)")
        s.row("Vị trí", self.combo(POSITIONS, "logo.position", "top-center"))
        s.row("Cỡ", self.spin(2, 60, "logo.width_ratio", .17, 1, " % bề rộng ảnh", 100, 1))
        s.row("Cách mép", self.spin(0, 20, "logo.margin_ratio", .03, .5, " %", 100, 1))

    # ------------------------------------------------------------ Mở app ngoài
    def _external(self, p):
        s = Section("Mở ảnh bằng app khác (Ctrl+Alt+E)", p)
        self.path_row(s, "Ứng dụng", "prefs.ext_app", host.APPS)
        fmt = s.row("Định dạng gửi đi", self.combo([("jpg", "JPEG chất lượng 100"), ("tif", "TIFF"), ("png", "PNG"), ("raw", "File gốc, không kèm chỉnh sửa")],
                                                   "prefs.ext_format"))
        bits = s.row("Độ sâu màu", self.combo([(8, "8 bit"), (16, "16 bit")], "prefs.ext_bits"))
        space = s.row("Không gian màu", self.combo([("same", "Như ảnh gốc"), ("srgb", "sRGB"), ("adobe", "Adobe RGB"), ("p3", "Display P3")], "prefs.ext_space"))
        ppi = s.row("Độ phân giải", self.spin(72, 1200, "prefs.ext_ppi", suffix=" ppi"))
        name = s.row("Tên file", self.bind(QLineEdit(), "prefs.ext_name"), tip="{ten} = tên ảnh gốc. File nằm cạnh ảnh gốc")
        stack = s.row("", self.check("Xếp chung stack với ảnh gốc", "prefs.ext_stack"))
        s.wide(note("App dựng một bản đã chỉnh màu, crop, đặt cạnh ảnh gốc rồi mở bằng ứng dụng trên. Bản JPEG hiện luôn trong danh sách và tự cập nhật "
                    "mỗi khi bạn lưu ở app kia. Bản TIFF, PNG giữ nhiều chi tiết hơn nhưng danh sách ảnh của app không hiện hai loại này."))

        def sync(*_):
            f = fmt.currentData()
            for w in (space, ppi, name):
                w.setEnabled(f != "raw")
            bits.setEnabled(f in ("tif", "png"))
            stack.setEnabled(f == "jpg")
        fmt.currentIndexChanged.connect(sync)
        sync()

    # ------------------------------------------------------------ File
    def _files(self, p):
        s = Section("Nơi lưu", p)
        self.path_row(s, "Thư mục xuất mặc định", "app.output", "dir")
        s.wide(note("Định dạng, chất lượng và cỡ ảnh xuất đặt ở tab Export."))
        s.row("", self.check("Tự xuất lại khi sửa ảnh đã xuất", "app.reexport",
                             tip="Bật: ảnh có dấu ↻ (đã xuất rồi mới sửa) được xuất đè lên file cũ khi bạn chuyển sang ảnh khác hoặc về tab Culling.\n"
                                 "Tắt: chỉ hiện dấu ↻, app chờ bạn bấm xuất"))
        s = Section("Tên file khi xuất, đổi tên, Ingest", p)
        bad = s.row("Thay ký tự cấm  / \\ : * ? \" < > |", self.combo([("_", "Gạch dưới  _"), ("-", "Gạch nối  -")], "prefs.name_bad"))
        space = s.row("Khoảng trắng", self.combo([(" ", "Để nguyên"), ("_", "Đổi thành  _"), ("-", "Đổi thành  -")], "prefs.name_space"))
        plain = s.row("", self.check("Bỏ dấu tiếng Việt", "prefs.name_ascii", tip="Nên bật khi gửi ảnh lên máy chủ FTP hoặc web cũ"))
        ex = s.row("Ví dụ", QLabel())

        def sync(*_):
            old = dict(naming.RULE)
            naming.configure(bad.currentData(), space.currentData(), plain.isChecked())
            ex.setText(naming.tidy("Chung kết: Đội A gặp Đội B") + ".jpg")
            naming.RULE.update(old)
        for sig in (bad.currentIndexChanged, space.currentIndexChanged, plain.toggled):
            sig.connect(sync)
        sync()
        s = Section("Dữ liệu app cất trong thư mục ảnh", p)
        s.wide(note("Sao, nhãn, chỉnh màu, thiết kế nằm trong thư mục con .autoedit của từng thư mục ảnh. Chép cả thư mục sang máy khác là mang theo đủ."))

    def _cache(self, p):
        s = Section("Cache trên ổ đĩa (bản khử nhiễu đã tính)", p)
        e = self.path_row(s, "Thư mục cache", "app.cache_dir", "dir", clear="Cạnh ảnh")
        e.setPlaceholderText("Cạnh ảnh, trong thư mục .autoedit (mặc định)")
        gb = s.row("Dung lượng tối đa", self.spin(0, 4000, "app.cache_gb", 10, suffix=" GB", special="Không giới hạn"),
                   note("vượt mức thì xoá bản cũ nhất trước, mỗi ảnh khoảng 3 MB"))
        gb.setMinimumWidth(150)
        self.l_cache = QLabel()
        s.row("Đang dùng", self.l_cache, self.button("Xoá cache", self._purge, "Chỉ xoá bản khử nhiễu. Ảnh, sao, chỉnh màu giữ nguyên; ảnh nào cần thì app tính lại"))
        s.wide(note("Nên chọn ổ SSD còn trống nhiều. App chỉ ghi và xoá trong thư mục con CES Studio Cache ở nơi bạn chọn. Đổi nơi đặt thì các bản đã tính "
                    "được chuyển theo. Để cạnh ảnh thì chép thư mục ảnh sang máy khác là mang theo luôn."))
        e.textChanged.connect(self._cache_size)
        self._cache_size()

    def _cache_size(self, *_):
        n, size = ops.cache_info(self.main)
        vn = lambda x: f"{x:.1f}".replace(".", ",")
        text = f"{n} ảnh, {vn(size / 1e9)} GB" if size >= 1e9 else f"{n} ảnh, {size / 1e6:.0f} MB" if n else "Chưa có gì"
        at = dict((path, read()) for path, read, _old in self.binds).get("app.cache_dir") or (self.main.catalog.folder if self.main.catalog else "")
        try:
            text += f"; ổ này còn trống {vn(shutil.disk_usage(at).free / 1e9)} GB" if at else ""
        except OSError:
            text += "; không mở được thư mục đã chọn"
        self.l_cache.setText(text)

    def _purge(self):
        ops.purge_cache(self.main)
        self._cache_size()

    # ------------------------------------------------------------ Giao diện
    def _look(self, p):
        s = Section("Cỡ chữ và nút", p)
        s.row("Cỡ giao diện", self.combo([(n, f"{n} %" + (" (mặc định)" if n == 100 else "")) for n in (80, 90, 100, 110, 125, 150)], "prefs.scale"),
              note("có tác dụng khi mở lại app"))
        s.row("Các dòng thanh kéo", self.combo([("roomy", "Thoáng, dễ bấm (mặc định)"), ("compact", "Gọn, thấy nhiều thanh hơn")], "prefs.slider_rows"))
        s = Section("Nền quanh ảnh (Develop)", p)
        s.row("Bình thường", self.combo(GREYS, "prefs.bg"))
        s.row("Toàn màn hình (F)", self.combo(GREYS, "prefs.bg_full"))
        s = Section("Tối đèn (Lights Out, phím L)", p)
        s.row("Màu che", self.combo([GREYS[0], GREYS[2], GREYS[4], GREYS[6]], "prefs.lights_color"))
        s.row("Mức che lần bấm đầu", self.spin(50, 95, "prefs.lights_dim", step=5, suffix=" %"))
        s = Section("Dải phim (Filmstrip)", p)
        s.row("", self.check("Ảnh nhỏ đổi theo thông số đã chỉnh (cả lưới Culling)", "prefs.thumb_edits",
                             tip="Dựng ở luồng nền sau khi bạn ngơi tay, chỉ các ô đang nhìn thấy"))
        s.row("", self.check("Hiện dấu đã chỉnh, crop, stack", "prefs.film_badges"))
        s.row("", self.check("Hiện sao", "prefs.film_stars"))
        s.row("", self.check("Hiện thông tin ảnh khi rê chuột", "prefs.film_tips"))
        s = Section("Thao tác", p)
        s.row("", self.check("Nhấp để phóng to: đưa điểm nhấp vào giữa khung", "prefs.zoom_center", tip="Tắt: điểm nhấp nằm yên dưới con trỏ"))
        s.row("", self.check("Rê chuột để yên trên công cụ: hiện thẻ mô tả", "app.hover_help", True))

    # ------------------------------------------------------------ Hiệu năng
    def _speed(self, p):
        a, have = self.cfg["app"], accel.available()
        s = Section("Card đồ hoạ (GPU)", p)
        c = QComboBox()
        for key, text in (("auto", "Tự động"), ("on", "Bật"), ("off", "Tắt")):
            c.addItem(text, key)
        self.gpu0 = "auto" if not a.get("gpu_by_user") else "on" if a.get("gpu") else "off"
        c.setCurrentIndex(c.findData(self.gpu0))
        self.c_gpu = c
        s.row("Dùng GPU khi lọc ảnh", c, tip="Tự động: app đo một lần trên máy này, GPU nhanh hơn CPU thì dùng")
        s.row("Card đang thấy", QLabel(accel.device_name() if have else "Không có card nào hỗ trợ OpenCL"))
        s.row("Đang chạy bằng", QLabel("GPU" if accel.enabled() else "CPU" + (" (đo thấy nhanh hơn GPU)" if have and self.gpu0 == "auto" and a.get("gpu_test") else "")))
        s.row("", self.check("Smart Denoise dùng GPU (DirectML)", "app.ai_gpu", True, "App tự thử trước, chỉ dùng nếu nhanh hơn CPU. Bỏ tick nếu driver gặp lỗi"))
        s.row("", self.check("Dò mặt, dò người, tách da dùng GPU (DirectML)", "app.face_gpu", True,
                             "App tự đo cả hai trên máy này, chỉ dùng GPU nếu có lợi. Bỏ tick rồi tick lại để đo lần nữa"))
        s.row("", note(self._face_note(a)))
        s.row("", self.button("Thông tin hệ thống...", self._info))
        s = Section("Bộ nhớ (RAM)", p)
        total, free = sysmem.read()
        lim = s.row("Giới hạn RAM cho app", self.combo([(0, "Tự động (nên dùng)")] + [(g, f"{g / 1024:g} GB".replace(".", ",")) for g in RAM_STEPS
                                                                                     if g < total - 512], "app.ram_limit", 0),
                    tip="Tự động: app xem RAM trống của máy rồi quyết định làm bao nhiêu ảnh cùng lúc.\nĐặt một mức: tính cả giao diện lẫn các tiến trình "
                        "chạy nền. Mức thấp thì xuất chậm hơn, bù lại máy còn chỗ cho app khác")
        num = s.row("Số tiến trình chạy cùng lúc", self.spin(0, 64, "app.workers", 0, special="Tự động"),
                    note(f"máy có {os.cpu_count() or 1} luồng"))
        s.row("", note("Máy có {} GB, đang trống {} GB. App đang dùng {} GB.".format(
            *(f"{mb / 1024:.1f}".replace(".", ",") for mb in (total, free, sysmem.used())))))
        says = s.row("", note(""))

        def effect(*_):
            old, sysmem.LIMIT = sysmem.LIMIT, int(lim.currentData() or 0)
            n = num.value() or sysmem.workers(os.cpu_count() or 2)
            sysmem.LIMIT = old
            says.setText(f"Với thiết lập này: phân tích và xuất tối đa {n} ảnh cùng lúc. Khi RAM gần hết, app tự làm ít ảnh lại và bỏ bớt ảnh giữ "
                         "sẵn, không để treo máy.")
        lim.currentIndexChanged.connect(effect)
        num.valueChanged.connect(effect)
        effect()
        s.row("Ảnh nhỏ giữ trong bộ nhớ", self.combo([(1000, "1.000 ảnh"), (3000, "3.000 ảnh (mặc định)"), (6000, "6.000 ảnh"), (12000, "12.000 ảnh")],
                                                     "prefs.thumb_count"), tip="Nhiều hơn: cuộn thư mục lớn mượt hơn, tốn RAM hơn")
        self._cache(p)
        s = Section("Develop", p)
        s.row("", self.check("Hiện số R G B dưới con trỏ ở histogram", "prefs.hist_rgb"))
        s.row("", self.check("Xem thử preset, snapshot, history khi rê chuột", "prefs.hover_preview", tip="Hiện ở ô Navigator. Tắt nếu máy yếu"))

    @staticmethod
    def _face_note(a):
        t = a.get("face_gpu_test")
        if not t:
            return "Sẽ đo ở lần chạy cả loạt ảnh kế tiếp"
        if not t.get("gpu"):
            return "Không đo được GPU, đang dùng CPU"
        on = [NETS[k] for k in (["face"] if t.get("use") else []) + list(t.get("nets") or ()) if k in NETS] if a.get("face_gpu", True) else []
        return f"Dò mặt: CPU {t['cpu']:.0f} ms, GPU {t['gpu']:.0f} ms. Đang chạy bằng GPU: {', '.join(on) or 'không có'}"

    def _info(self):
        d = QDialog(self)
        d.setWindowTitle("Thông tin hệ thống")
        d.resize(620, 460)
        theme.style_dialog(d)
        lay = QVBoxLayout(d)
        t = QPlainTextEdit(ops.system_info(self.main))
        t.setReadOnly(True)
        lay.addWidget(t)
        h = QHBoxLayout()
        h.addWidget(note("Gửi kèm phần này khi báo lỗi."), 1)
        h.addWidget(self.button("Chép", lambda: QApplication.clipboard().setText(t.toPlainText())))
        h.addWidget(self.button("Đóng", d.accept))
        lay.addLayout(h)
        d.exec()

    # ------------------------------------------------------------ Màn hình
    def _screens(self, p):
        ss = QGuiApplication.screens()
        items = [(x.name(), f"{i + 1}. {x.name()}  {x.geometry().width()} × {x.geometry().height()}" + (" (chính)" if x is QGuiApplication.primaryScreen()
                                                                                                     else "")) for i, x in enumerate(ss)]
        s = Section("Cửa sổ", p)
        s.row("Mở app ở màn hình", self.combo([("", f"{host.NAME} tự chọn")] + items, "prefs.screen_main"))
        s.row("", self.check(f"Mở app ở chế độ toàn màn hình, ẩn cả {host.BAR} (F11)", "app.fullscreen", False))
        s.row("Cửa sổ xem ảnh lớn", self.combo([("", "Cùng màn hình với app")] + items, "prefs.screen_big"), tip="Cửa sổ mở bằng phím Space ở Culling")
        s.row("", self.check("Cửa sổ xem ảnh lớn mở đầy màn hình", "app.big_maximized", True))
        s.wide(note(f"Đang nối {len(ss)} màn hình." + ("" if len(ss) > 1 else " Nối thêm màn hình thứ hai thì có thể xem ảnh lớn ở đó, còn lưới ảnh ở màn hình này.")))

    # ------------------------------------------------------------ Mạng
    def _net(self, p):
        s = Section("Proxy", p)
        c = s.row("Kết nối mạng", self.combo([("system", f"Theo cài đặt của {host.NAME}"), ("none", "Không dùng proxy"), ("manual", "Tự nhập")], "prefs.proxy"))
        e = s.row("Địa chỉ proxy", self.bind(QLineEdit(), "prefs.proxy_host"))
        e.setPlaceholderText("vd 192.168.1.10:8080")
        c.currentIndexChanged.connect(lambda *_: e.setEnabled(c.currentData() == "manual"))
        e.setEnabled(c.currentData() == "manual")
        s.wide(note("Dùng khi tải preset. FTP nối thẳng, không qua proxy."))
        s = Section("FTP", p)
        s.row("Chờ máy chủ tối đa", self.spin(5, 300, "prefs.ftp_timeout", step=5, suffix=" giây"))
        s.row("Lỗi thì thử lại", self.spin(0, 10, "prefs.ftp_retries", suffix=" lần"))
        s.row("Gửi ảnh đi", self.button("Máy chủ và tài khoản...", self._ftp))
        s.row("Nhận ảnh về", self.button("Máy ảnh gửi ảnh vào app...", self._cam_ftp), self.button("Nhận ảnh từ máy chủ FTP...", self._ftp_in))

    def _ftp(self):
        d = FtpDialog(self.cfg["ftp"], self)
        if d.exec():
            self.cfg["ftp"] = d.value()
            self.main.save_cfg()

    def _ftp_in(self):
        self.reject()
        self.main.receive_ftp()

    def _cam_ftp(self):
        self.reject()
        self.main.open_cam_ftp()


__all__ = ["PrefsDialog"]
