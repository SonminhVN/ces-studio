"""Dựng giao diện của cửa sổ chính: thanh tab, tab Culling (cột trái, thanh lọc, lưới, ô preview) và các lệnh dùng chung.

Mỗi lệnh khai báo một lần trong `_ui_actions` (self.acts[khoá]), rồi menu, nút và phím tắt cùng dùng lại."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QPlainTextEdit, QProgressBar, QPushButton, QSlider, QSplitter, QTabBar, QTabWidget,
                               QVBoxLayout, QWidget)

from autoedit import host
from autoedit.ui import tabs
from autoedit.library import cull
from autoedit.ui.common.dialogs import ASPECT_LABELS
from autoedit.ui.common.hovercard import HoverCards
from autoedit.ui.common.icons import icon
from autoedit.ui.common.shell import ActionButton, ModuleHeader, PanelColumn, PM_CSS, PMPanel, RatingColorFilter
from autoedit.ui.common.widgets import PreviewWidget, ThumbDelegate
from autoedit.ui.common.wrap import AutoSplit, wrap_bar
from autoedit.ui.culling.caption import CaptionBar
from autoedit.ui.culling.color_dialogs import CameraDialog, PresetDialog
from autoedit.ui.culling.cull_panel import CullPanel
from autoedit.ui.culling.quick_develop import QuickDevelop
from autoedit.ui.develop.develop_tab import DevelopTab
from autoedit.ui.develop.taste import Taste
from autoedit.ui.develop.flicker_ui import FlickerService
from autoedit.ui.culling.players_ui import PlayerService
from autoedit.ui.develop.mask_ui import MaskService
from autoedit.ui.develop.smartdn_ui import DenoiseService
from autoedit.ui.export.export_tab import ExportPage

SHOW = [("all", "Tất cả"), ("tagged", "Đã Tag"), ("untagged", "Chưa Tag"), ("good", "Ảnh đạt (không bị loại)"),
        ("rejected", "Bị loại"), ("groups", "Nhóm ảnh lặp / loạt chụp"),
        ("flicker", "Bị nháy đèn (flicker), chưa khử"), ("exported", "Đã xuất"), ("notexported", "Chưa xuất"), ("error", "Lỗi"),
        ("quick", "Quick Collection")]          # sau mục này là các bộ sưu tập của thư mục (CollectMixin)
SORTS = [("capture", "Giờ chụp"), ("name", "Tên file"), ("ingest", "Thứ tự nhận"), ("score", "Điểm chất lượng")]


# lệnh -> biểu tượng trên nút ở cột trái
ACT_ICONS = {
    "open": "folder", "ingest": "ingest", "live": "live", "live_dir": "folder", "live_set": "tune", "ftp_get": "ftp_in", "cam_ftp": "camera",
    "copyto": "copy_to", "caption": "pencil", "export": "export", "export_prev": "export", "del_rej": "trash",
    "export_tag": "flag_on", "ftp_up": "cloud_up", "ftp_set": "tune", "cull": "filter", "eyes": "eye",
    "preset": "palette", "camcal": "camera", "settings": "gear"}


class MainLayout:
    """Trộn vào MainWindow. Chỉ tạo widget và nối tín hiệu, việc thật nằm ở các mixin khác."""

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        self._ui_actions()
        self.header = ModuleHeader([(tabs.index(k), tabs.NAMES[k], tabs.label_key(k)) for k in tabs.SHOWN])
        self._ui_modules()
        central = QWidget()
        vl = QVBoxLayout(central)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        vl.addWidget(self.header)
        vl.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.l_status = QLabel("")
        self.statusBar().addWidget(self.l_status, 1)
        self.statusBar().setStyleSheet("QStatusBar{background:#1a1a1a;color:#a2a2a2;border-top:1px solid #0e0e0e}"
                                       "QStatusBar::item{border:none} QStatusBar QLabel{color:#a2a2a2;padding-left:6px}")
        self._build_menus()

    def _ui_actions(self):
        """Các lệnh dùng chung cho menu + bảng Thao tác nhanh."""
        self.acts = {}

        def act(key, text, fn, shortcut=None, checkable=False, tip=""):
            ac = QAction(host.keys(text), self)
            if key in ACT_ICONS:
                ac.setIcon(icon(ACT_ICONS[key], 16, "#a8a8a8"))
                ac.setIconVisibleInMenu(False)
            if shortcut:
                ac.setShortcut(QKeySequence(shortcut))
                ac.setShortcutContext(Qt.WindowShortcut)
            ac.setCheckable(checkable)
            if tip:
                ac.setToolTip(tip)
                ac.setStatusTip(tip)
            (ac.toggled if checkable else ac.triggered).connect(fn)
            self.acts[key] = ac
            self.addAction(ac)
            return ac

        act("open", "Mở thư mục làm việc...", self.choose_folder, "Ctrl+O")
        act("ingest", "Ingest (chép từ thẻ nhớ)...", self.open_ingest, "Ctrl+G",
            tip="Chép ảnh từ thẻ nhớ, thư mục khác hoặc máy chủ FTP vào thư mục làm việc, ảnh hiện ngay khi đang chép")
        self.act_live = act("live", "Live Ingest", self.toggle_live, "Ctrl+Alt+G", checkable=True,
                            tip="Theo dõi thư mục làm việc, ảnh mới (từ máy ảnh/FTP/thẻ) tự vào hàng chờ")
        act("live_dir", "Chọn thư mục Live Ingest...", self.choose_live_folder,
            tip="Chọn thư mục để theo dõi ảnh mới (vd thư mục máy chủ FTP nhận ảnh từ máy ảnh)")
        act("live_set", "Cài đặt Live Ingest...", self.live_settings,
            tip="Thư mục con (nhiều máy ảnh), ảnh trùng tên, preset áp khi nhập")
        act("cam_ftp", "Máy ảnh gửi ảnh vào app...", self.open_cam_ftp,
            tip="App tự làm máy chủ FTP: hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để nhập vào máy ảnh. Cùng mạng là ảnh về thẳng app")
        act("ftp_get", "Nhận ảnh từ máy chủ FTP...", self.receive_ftp,
            tip="Kết nối máy chủ FTP, chọn thư mục, ảnh mới trên đó tự tải về và hiện ngay trong lưới")
        self.act_ftp_in = act("ftp_live", "Đang nhận ảnh từ FTP", self.toggle_ftp_in, checkable=True,
                              tip="Bật / tắt nhận ảnh FTP theo thiết lập lần trước")
        act("close", "Đóng thư mục", self.close_folder, "Ctrl+W")
        act("ingest_sel", "Ingest từ ảnh đang chọn...", self.ingest_selection,
            tip="Chép các ảnh đang chọn trong lưới sang thư mục khác bằng cửa sổ Ingest: thư mục theo ngày, đổi tên, mẫu caption, hai bản sao")
        act("slides", "Trình chiếu ảnh (Live Slide Show)...", self.slide_show, "Ctrl+Alt+L",
            tip="Chiếu toàn màn hình. Đang Live Ingest thì ảnh vừa chụp hiện lên ngay")
        act("rename", "Đổi tên ảnh...\tCtrl+M", self.rename_photos,
            tip="Đổi tên hàng loạt theo mẫu có số thứ tự, ngày chụp. RAW, JPG và .xmp cùng tên đổi theo")
        act("rename_undo", "Hoàn tác đổi tên / chuyển ảnh", self.undo_rename, tip="Đưa file về tên và thư mục trước lần đổi tên hoặc chuyển gần nhất")
        act("copyto", "Chép / chuyển ảnh sang thư mục...", lambda: self.copy_dialog(), "Ctrl+Y",
            tip="Chép hoặc chuyển hẳn file gốc của ảnh đang chọn / ảnh đạt sau khi lọc / ảnh đã Tag sang thư mục khác")
        act("del_sel", "Xoá ảnh đang chọn...", self.delete_photos, "Ctrl+Delete",
            tip="Chuyển ảnh đang chọn vào Thùng rác, hoặc chỉ bỏ khỏi danh sách. App hỏi trước khi làm")
        act("save_as", "Lưu ảnh thành...", self.save_as, "Ctrl+S",
            tip="Lưu ảnh đang chọn thành file mới (đã chỉnh màu, crop, logo) ở nơi và với tên bạn đặt")
        act("page_setup", "Thiết lập trang in...", self.print_setup, "Ctrl+Shift+P", tip="Chọn máy in, khổ giấy, hướng giấy")
        act("print", "In ảnh...", self.print_photos, "Ctrl+P", tip="In ảnh đang chọn, 1 đến 30 ảnh mỗi trang, hoặc lưu thành PDF")
        act("caption", "Caption và thông tin ảnh...\tI", self.edit_caption,
            tip="Sửa caption, tiêu đề, từ khoá, bản quyền... cho một hoặc nhiều ảnh")
        act("edit_ext", "Mở bằng app khác...", self.edit_outside, "Ctrl+Alt+E",
            tip="Dựng bản đã chỉnh của ảnh đang chọn, đặt cạnh ảnh gốc, rồi mở bằng Photoshop, Affinity Photo... Chọn ứng dụng trong Cài đặt")
        act("export", "Xuất... (tab Export)", lambda: self.open_export(), "Ctrl+Alt+X")
        act("export_prev", "Xuất ngay theo thiết lập lần trước\tCtrl+Shift+E", self.export_previous)
        act("del_rej", "Xoá ảnh bị loại...\tDelete", self.delete_rejected,
            tip="Xoá các ảnh bị loại (cờ ✕) khỏi danh sách hoặc chuyển vào Thùng rác")
        act("export_tag", "Xuất tất cả ảnh đã Tag", self.export_tagged, "Ctrl+Alt+Shift+X")
        act("ftp_up", "FTP: upload ảnh đang chọn\tCtrl+U", lambda: self.upload_items(self.selected_items()))
        act("ftp_set", "Cài đặt FTP...", self.ftp_settings)
        act("cull", "Lọc hỗ trợ (mặt, độ nét, mắt, ảnh lặp)", self.show_cull_panel, "Ctrl+Alt+C",
            tip="Mở panel Lọc hỗ trợ ở cột trái")
        self.act_eyes = act("eyes", "Xét mắt nhắm (AI)", self.set_eyes_check, checkable=True,
                            tip="Bật: trong nhóm ảnh lặp, tấm nét ngang nhau thì tấm chớp mắt xếp sau (độ nét vẫn ưu "
                                "tiên trước). Tắt cho cảnh cảm xúc: chỉ cần ảnh nét. Áp dụng ở lần lọc tiếp theo.")
        self.act_eyes.blockSignals(True)
        self.act_eyes.setChecked(bool(self.cfg["cull"].get("eyes_check", True)))
        self.act_eyes.blockSignals(False)
        act("preset", "Preset màu...", lambda: PresetDialog(self).exec())
        act("lr_import", "Nhập preset Lightroom...", lambda: self.develop_tab.import_lr_files(),
            tip="File .xmp, .lrtemplate, .zip, .dng, hoặc ảnh đã xuất từ Lightroom")
        act("lr_read", "Áp thiết lập Lightroom có sẵn trong ảnh", lambda: self.develop_tab.read_lr_settings(),
            tip="Đọc chỉnh màu Lightroom lưu trong ảnh (hoặc file .xmp cạnh ảnh) cho các ảnh đang chọn")
        act("camcal", "Hiệu chỉnh màu theo máy...", lambda: CameraDialog(self).exec())
        act("settings", "Cài đặt...", self.settings)
        act("fullscreen", f"Toàn màn hình (ẩn cả {host.BAR})", self.toggle_window_fs, "F11")
        act("help", "Sách hướng dẫn đầy đủ", lambda: self.open_help(), "F1")
        act("helper", "Trợ lý: hỏi, chỉ chỗ, làm giúp", self.toggle_helper, "F2")
        act("quit", "Thoát", self.close, "Ctrl+Q")

    def _ui_modules(self):
        """Dựng các tab theo đúng thứ tự tabs.ALL; tab bản này không có thì để chỗ trống."""
        EditModule = RetouchPage = tabs.OffTab
        if tabs.has("edit"):
            from autoedit.ui.edit.edit_module import EditModule
        if tabs.has("retouch"):
            from autoedit.ui.retouch.retouch_tab import RetouchPage
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._ui_culling(), "Culling")
        self.flicker = FlickerService(self)       # dò / khử nháy đèn ở luồng nền
        self.sdn = DenoiseService(self)           # Smart Denoise: hàng đợi chạy ở tiến trình riêng
        self.players = PlayerService(self)        # Culling: nhận dạng cầu thủ, mỗi người một stack
        self.masks = MaskService(self)            # Masking: AI tìm chủ thể của từng ảnh ở luồng nền
        self.t_smart = QTimer(self)               # gộp các lần cập nhật khối Smart Denoise (Develop, Quick Develop)
        self.t_smart.setSingleShot(True)
        self.t_smart.setInterval(60)
        self.t_smart.timeout.connect(self._smart_refresh)
        self.cards = HoverCards(self)             # rê chuột để yên trên công cụ: thẻ mô tả
        self.taste = Taste(self)
        self.develop_tab = DevelopTab(self)
        self.develop_tab.attach(self.proxy, self.view.selectionModel())
        self.develop_tab.editChanged.connect(self.on_edit_changed)
        self.tabs.addTab(self.develop_tab, "Develop")
        self.edit_module = EditModule(self)       # ghép thiết kế / PSD kiểu Photoshop
        self.edit_module.attach(self.proxy, self.view.selectionModel())
        self.tabs.addTab(self.edit_module, "Edit")
        self.retouch_tab = RetouchPage(self)
        self.tabs.addTab(self.retouch_tab, "Retouch")
        self.export_tab = ExportPage(self)
        self.tabs.addTab(self.export_tab, "Export")
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.currentChanged.connect(self.header.set_active)
        self.header.clicked.connect(self.tabs.setCurrentIndex)
        self.header.activity.cancel.connect(self.cancel_task)
        self.header.help.connect(lambda: self.start_tour())
        self.header.chat.connect(self.toggle_helper)

    def _ui_culling(self):
        """Trang Culling: cột trái, thanh lọc, lưới ảnh, ô preview."""
        page = QWidget()
        page.setObjectName("cullingPage")
        page.setAttribute(Qt.WA_StyledBackground, True)
        page.setStyleSheet(PM_CSS)
        self.culling_page = page
        left, bar = self._ui_left(), self._ui_filter_bar()
        self._ui_grid()
        self._ui_preview()

        self.split = AutoSplit(self._share)
        # tab phiên làm việc theo thư mục con (Live Ingest: nhiều máy ảnh cùng đẩy ảnh, như tab của Photo Mechanic)
        self.sess_tabs = QTabBar()
        self.sess_tabs.setObjectName("sessTabs")
        self.sess_tabs.setDocumentMode(True)
        self.sess_tabs.setExpanding(False)
        self.sess_tabs.setDrawBase(False)
        self.sess_tabs.currentChanged.connect(self._sess_tab_changed)
        self.sess_tabs.hide()
        gw = QWidget()
        gl = QVBoxLayout(gw)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(0)
        gl.addWidget(self.sess_tabs)
        gl.addWidget(self.view, 1)
        self.split.addWidget(gw)
        self.split.addWidget(self.preview_pane)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)

        centre = QWidget()
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(bar)
        cl.addWidget(self.split, 1)

        outer = QSplitter(Qt.Horizontal)
        outer.addWidget(left)
        outer.addWidget(centre)
        outer.setStretchFactor(1, 1)
        outer.setSizes([302, 1300])
        pgl = QVBoxLayout(page)
        pgl.setContentsMargins(0, 0, 0, 0)
        pgl.addWidget(outer)
        return page

    def _share(self, room):
        """Lưới ảnh và ô xem trước: đủ chỗ thì ô xem rộng bằng hàng nút của nó, để các nút nằm trên một hàng."""
        bar = self.b_crop.parentWidget().sizeHint().width()
        pane = max(room * 560 // 1460, bar if bar <= room * .48 else room * 42 // 100)
        return [room - pane, pane]

    def _ui_left(self):
        """Cột trái: nút Learn, Thao tác nhanh, Lọc hỗ trợ, Quick Develop, Tác vụ."""
        left = self.left_col = PanelColumn("#pmQuick,#quickDev{background:#242424}")
        lp = self.cfg["app"].get("left_panels", {})

        def lpanel(key, title, body, dflt=True):
            pnl = PMPanel(title, body, collapsible=True, expanded=lp.get(key, dflt))
            pnl.expandedChanged.connect(lambda on, key=key: self._left_panel_saved(key, on))
            left.add(pnl)
            return pnl
        quick, colors = self._ui_quick()
        tasks = self._ui_tasks()
        self.lp_quick = lpanel("quick", "Thao tác nhanh", quick)
        # --- Lọc hỗ trợ (Assisted Culling) thu gọn được, như panel của Library trong LrC
        self.cull_panel = CullPanel(self)
        self.cull_panel.add_color_widget(colors)
        cp_box = QWidget()
        cbl = QVBoxLayout(cp_box)
        cbl.setContentsMargins(0, 0, 0, 0)
        cbl.setSpacing(0)
        cbl.addWidget(self.cull_panel)
        cbl.addWidget(self.cull_panel.runbar)
        self.lp_cull = lpanel("cull", "Lọc hỗ trợ (Assisted Culling)", cp_box)
        self.quick_dev = QuickDevelop(self)
        self.lp_qd = lpanel("qd", "Quick Develop", self.quick_dev)
        self.lp_tasks = lpanel("tasks", "Tác vụ", tasks)
        left.setMinimumWidth(298)

        self.b_learn = QPushButton(icon("learn", 18, "#7fb2f0", "#a9cdf8"), "Learn: học dùng từng công cụ")
        self.b_learn.setObjectName("learnBtn")
        self.b_learn.setToolTip("Bài học từng thanh công cụ trên ảnh demo: nhập ảnh, hậu kỳ, edit, retouch, xuất ảnh.\n"
                                "Ảnh và thiết lập của bạn được giữ nguyên.")
        self.b_learn.setCursor(Qt.PointingHandCursor)
        self.b_learn.clicked.connect(lambda: self.start_learn())
        lcol = QWidget()
        lcol.setObjectName("pmChrome")
        lcol.setAttribute(Qt.WA_StyledBackground, True)
        lv = QVBoxLayout(lcol)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        lv.addWidget(self.b_learn)
        lv.addWidget(left, 1)
        return lcol

    def _ui_quick(self):
        """Bảng Thao tác nhanh -> (bảng, khối màu gắn vào panel Lọc hỗ trợ)."""
        quick = QWidget()
        quick.setObjectName("pmQuick")
        ql = QVBoxLayout(quick)
        ql.setContentsMargins(2, 2, 2, 6)
        ql.setSpacing(0)
        self.quick_secs = {}
        self._quick_section(ql, "import", "Nhập ảnh", ("open", "ingest", "live", "live_dir", "live_set", "cam_ftp", "ftp_get")).addWidget(self._ui_ingest_preset())
        self._quick_section(ql, "export", "Xuất & gửi", ("export", "export_tag", "copyto", "ftp_up", "ftp_set")).addWidget(self._ui_export_auto())
        colors = self._ui_auto_color()
        self._quick_section(ql, "settings", "Cài đặt", ("settings",))
        ql.addStretch(1)
        self.reload_preset_combo()
        return quick, colors

    def _quick_section(self, lay, key, title, acts=()):
        """Một mục thu gọn được, như các mục của panel LrC. Mỗi lệnh trong `acts` thành một nút. Trả về layout bên trong."""
        head = QPushButton(title.replace("&", "&&"))
        head.setObjectName("pmSecHead")
        head.setCursor(Qt.PointingHandCursor)
        head.setFlat(True)
        box = QWidget()
        inner = QVBoxLayout(box)
        inner.setContentsMargins(0, 0, 0, 4)
        inner.setSpacing(0)
        lay.addWidget(head)
        lay.addWidget(box)

        def show(on, save=True):
            box.setVisible(on)
            head.setIcon(icon("chev_d" if on else "chev_r", 14, "#8a8a8a"))
            head.setProperty("open", on)
            if save:
                self.cfg["app"].setdefault("quick_sections", {})[key] = bool(on)
                self.save_cfg()
        head.clicked.connect(lambda: show(not box.isVisible()))
        show(bool(self.cfg["app"].get("quick_sections", {}).get(key, True)), save=False)
        self.quick_secs[key] = (head, box, show)
        for k in acts:
            inner.addWidget(ActionButton(self.acts[k]))
        return inner

    def _ui_ingest_preset(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 3, 10, 3)
        h.addWidget(QLabel("Preset khi nhập:"))
        c = self.c_ingest_preset = QComboBox()
        c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)   # tên dài không nới rộng cột
        c.setMinimumContentsLength(8)
        c.setToolTip("Preset Develop tự áp cho mọi ảnh mới ngay khi nhập (Ingest / Live Ingest)")
        c.activated.connect(lambda _i: self.set_ingest_preset(c.currentData()))
        h.addWidget(c, 1)
        return w

    def _ui_export_auto(self):
        """Những việc app tự làm quanh lúc xuất ảnh."""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(14, 2, 10, 4)
        v.setSpacing(5)
        self.k_logo = QCheckBox("Gắn logo")
        self.k_ontag = QCheckBox("Xuất ngay khi Tag")
        self.k_ftp = QCheckBox("Tự upload FTP sau khi xuất")
        self.export_boxes = (self.k_logo, "auto_logo"), (self.k_ontag, "export_on_tag"), (self.k_ftp, "auto_ftp")
        for box, key in self.export_boxes:
            box.setObjectName("switch")
            box.setChecked(bool(self.cfg["app"].get(key)))
            box.toggled.connect(self.on_options_changed)
            v.addWidget(box)
        return w

    def _ui_auto_color(self):
        """Khối chọn đích của Auto màu và bù màu theo máy. Nằm ở mục Màu của panel Lọc hỗ trợ."""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 2, 2, 4)
        v.setSpacing(2)
        v.addWidget(QLabel("Auto màu theo:"))
        self.c_preset = QComboBox()
        self.c_preset.setToolTip("Đích màu cho Auto màu: màu mặc định của app, hoặc một preset màu bạn đã đo")
        self.c_preset.currentIndexChanged.connect(self.on_preset_combo)
        v.addWidget(self.c_preset)
        self.k_cam = QCheckBox("Bù màu theo máy")
        self.k_cam.setToolTip("Áp ma trận màu riêng cho từng đời máy (đưa về máy chuẩn) trước khi Auto màu")
        self.k_cam.setChecked(bool(self.cfg.get("camera_calib", {}).get("enabled", True)))
        self.k_cam.toggled.connect(self.on_cam_toggle)
        v.addWidget(self.k_cam)
        self.l_color = QLabel()
        self.l_color.setWordWrap(True)
        self.l_color.setObjectName("pmMuted")
        v.addWidget(self.l_color)
        return w

    def _ui_tasks(self):
        """Bảng Tác vụ (như Tasks của Photo Mechanic): tiến độ + nhật ký."""
        tasks = QWidget()
        tasks.setObjectName("pmTasks")
        tl = QVBoxLayout(tasks)
        tl.setContentsMargins(6, 4, 6, 4)
        tl.setSpacing(2)
        self.task_lbl = {}
        for k, t in (("an", "Phân tích"), ("ex", "Xuất ảnh"), ("ftp", "FTP")):
            row = QHBoxLayout()
            lab = QLabel(t)
            lab.setFixedWidth(62)
            bar = QProgressBar()
            bar.setRange(0, 1)
            bar.setValue(1)
            bar.setFormat("—")
            bar.setFixedHeight(14)
            row.addWidget(lab)
            row.addWidget(bar, 1)
            tl.addLayout(row)
            self.task_lbl[k] = bar
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(3000)
        tl.addWidget(self.log_box, 1)
        return tasks

    def _ui_filter_bar(self):
        """Thanh trên lưới: cỡ ô, sắp xếp, lọc, tìm."""
        fb, fl = wrap_bar("pmChrome")
        fl.setContentsMargins(8, 5, 8, 5)
        fl.setSpacing(6)
        self.sl_size = QSlider(Qt.Horizontal)
        self.sl_size.setRange(100, 320)
        self.sl_size.setValue(int(self.cfg["app"].get("thumb_size", 180)))
        self.sl_size.setFixedWidth(110)
        self.sl_size.setToolTip("Cỡ ô ảnh (Ctrl+= / Ctrl+-)")
        self.sl_size.valueChanged.connect(self.on_thumb_size)
        lab = QLabel()
        lab.setPixmap(icon("grid", 14, "#9a9a9a").pixmap(14, 14))
        fl.addWidget(lab)
        fl.addWidget(self.sl_size)
        self.c_sort = QComboBox()
        for k, v in SORTS:
            self.c_sort.addItem(v, k)
        self.c_sort.currentIndexChanged.connect(self._sort_picked)
        fl.addWidget(self.c_sort)
        self.k_reverse = QCheckBox("Đảo ngược")
        self.k_reverse.toggled.connect(lambda on: self.proxy.set_filter(reverse=on, sort_key=self.proxy.sort_key))
        fl.addWidget(self.k_reverse)
        self.c_show = QComboBox()
        for k, v in SHOW:
            self.c_show.addItem(v, k)
        self.c_show.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)     # mục dài không nới rộng thanh
        self.c_show.setMinimumContentsLength(12)
        self.c_show.view().setMinimumWidth(self.c_show.view().sizeHintForColumn(0) + 24)
        self.c_show.currentIndexChanged.connect(lambda: self._grid_filter(show=self.c_show.currentData()))
        fl.addWidget(self.c_show)
        self.e_search = QLineEdit()
        self.e_search.setPlaceholderText("Tìm tên, caption...")
        self.e_search.setMaximumWidth(170)
        self.e_search.addAction(icon("search", 14, "#8e8e8e"), QLineEdit.LeadingPosition)
        self.e_search.textChanged.connect(lambda t: self.proxy.set_filter(text=t.strip()))
        fl.addWidget(self.e_search)
        fl.addStretch(1)
        self.rc_filter = RatingColorFilter()
        self.rc_filter.changed.connect(lambda r, c, f: self._grid_filter(ratings=r, colors=c, flag_filter=f))
        self.rc_filter.b_del.clicked.connect(self.delete_rejected)
        fl.addWidget(self.rc_filter)
        self.l_count = QLabel("")
        fl.addWidget(self.l_count)
        self.pm_bar = fl
        return fb

    def _grid_filter(self, **kw):
        if self.proxy.off:                 # đổi bộ lọc khi đang tạm tắt: bật lại
            self.toggle_filters()
        self.proxy.set_filter(**kw)
        rc = self.rc_filter
        rc.b_del.setVisible(self.c_show.currentData() == "rejected" or any(f.key == "reject" and f.isChecked() for f in rc.flags))

    def _ui_grid(self):
        """Lưới ảnh (contact sheet)."""
        self.view = QListView()
        self.view.setObjectName("pmGrid")
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setUniformItemSizes(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setSpacing(3)
        self.view.setMouseTracking(True)
        self.view.setModel(self.proxy)
        self.delegate = ThumbDelegate(self.thumbs, self.toggle_tag_item, self.view, style="grid")
        self.delegate.size = self.sl_size.value()
        self.delegate.on_stack = self.toggle_stack
        self.delegate.is_expanded = lambda key: key in self.proxy.expanded
        self.proxy.stacks_on = cull.stacks(self.cfg["cull"])
        self.thumbs.display = self.delegate.size
        self.view.setItemDelegate(self.delegate)
        self.view.selectionModel().currentChanged.connect(self.on_current_changed)
        self.pick_order = {}                       # đường dẫn các ảnh đang chọn, theo thứ tự được chọn
        self.prev_path = None                      # ảnh xem ngay trước ảnh hiện tại
        self.view.selectionModel().selectionChanged.connect(self._note_picks)
        self.view.selectionModel().selectionChanged.connect(lambda *_: (self.update_status(), self.smart_kick()))
        self.view.doubleClicked.connect(lambda _: self.toggle_big_preview())

    def _ui_preview(self):
        """Ô preview bên phải (bật / tắt bằng P)."""
        right = QWidget()
        right.setObjectName("pmPreviewPane")
        right.setAttribute(Qt.WA_StyledBackground, True)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        pbar, pl = wrap_bar("pmChrome")
        pl.setContentsMargins(8, 5, 8, 5)
        pl.setSpacing(4)
        self.b_crop = QPushButton(icon("crop", 16, "#d0d0d0"), "Crop (C)")
        self.b_crop.setCheckable(True)
        self.b_crop.clicked.connect(self.toggle_crop)
        pl.addWidget(self.b_crop)
        self.c_aspect = QComboBox()
        for k, v in ASPECT_LABELS:
            self.c_aspect.addItem(v, k)
        self.c_aspect.currentIndexChanged.connect(lambda: self.preview.set_aspect(self.c_aspect.currentData()))
        pl.addWidget(self.c_aspect)
        b = QPushButton("Xoá crop")
        b.clicked.connect(self.clear_crop)
        pl.addWidget(b)
        pl.addStretch(1)
        self.b_edit = QPushButton(icon("eye", 16, "#d0d0d0"), "Xem bản chỉnh (E)")
        self.b_edit.setCheckable(True)
        self.b_edit.toggled.connect(self.toggle_edited)
        pl.addWidget(self.b_edit)
        self.b_pop = QPushButton(icon("popout", 16, "#d0d0d0"), "Tách ra")
        self.b_pop.setToolTip("Tách ô preview thành cửa sổ riêng (kéo sang màn hình thứ 2) / gắn lại")
        self.b_pop.clicked.connect(self.pop_preview)
        pl.addWidget(self.b_pop)
        b = QPushButton(icon("side", 16, "#d0d0d0"), "Thu gọn")
        b.setToolTip("Ẩn ô preview (P). Bấm nút Preview trên thanh lọc để hiện lại")
        b.clicked.connect(lambda: self.act_pane.setChecked(False))
        pl.addWidget(b)
        b = QPushButton(icon("expand", 16, "#d0d0d0"), "Xem lớn")
        b.setToolTip("Mở cửa sổ xem ảnh lớn (Space)")
        b.clicked.connect(self.toggle_big_preview)
        pl.addWidget(b)
        rl.addWidget(pbar)
        self.preview = PreviewWidget()
        self.preview.navigate.connect(self.move_current)
        self.preview.cropApplied.connect(self.on_crop_applied)
        self.preview.cropModeChanged.connect(self.b_crop.setChecked)
        self.preview.zoomChanged.connect(self.on_zoom)
        self.preview.resized.connect(self._size_wait.start)
        rl.addWidget(self.preview, 1)
        self.preview_host = rl
        self.caption_bar = CaptionBar(self)
        rl.addWidget(self.caption_bar)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.caption_bar.selection_changed())
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info.setObjectName("pmInfo")
        rl.addWidget(self.info)
        self.preview_pane = right
