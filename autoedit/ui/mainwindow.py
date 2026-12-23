"""Cửa sổ chính kiểu Photo Mechanic: contact sheet + preview, lọc ảnh, crop, chế độ tự động, live ingest, FTP."""
from __future__ import annotations

import html
import json
import os
import sys
import threading
import time
from collections import OrderedDict
from datetime import datetime

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QObject, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSlider, QSplitter, QTabBar, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from autoedit import APP_NAME, APP_VERSION, LITE, disk, paths, portable, sysmem
from autoedit.ai import faceai
from autoedit.engine import colorprofile as cp
from autoedit.engine import accel, core, develop, fastjpeg, smartdn
from autoedit.library import cull, ftpup, pipeline
from autoedit.library.catalog import COLOR_NAMES, Catalog, read_meta
from autoedit.library.jobpool import JobPool
from autoedit.ui.culling.color_dialogs import CameraDialog, PresetDialog
from autoedit.ui.culling.collect import CollectMixin
from autoedit.ui.culling.file_ops import FileOpsMixin
from autoedit.ui.culling.ftp_receive import FtpInMixin
from autoedit.ui.culling.ingest_ops import IngestMixin
from autoedit.ui.culling.caption import CaptionBar
from autoedit.ui.culling.cull_panel import CullPanel
from autoedit.ui.culling.photo_ops import PhotoOpsMixin
from autoedit.ui.common import smooth
from autoedit.ui.memory import MemoryGuard
from autoedit.ui.common.dialogs import ASPECT_LABELS
from autoedit.ui.culling.big_preview import BigPreview
from autoedit.ui.develop.develop_tab import DevelopTab
from autoedit.ui.develop.flicker_ui import FlickerService
from autoedit.ui.develop.menus import DevMenus
from autoedit.ui.develop.smartdn_ui import DenoiseService
from autoedit.ui.develop.tether import TetherMixin
from autoedit.ui.common.hovercard import HoverCards
from autoedit.ui.common.icons import icon
from autoedit.ui.folder_io import FolderMixin
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.export.export_tab import ExportPage
from autoedit.ui.main_jobs import JobsMixin
from autoedit.ui.prefs.ops import PrefsMixin
from autoedit.ui.culling.quick_develop import QuickDevelop
from autoedit.ui.common.shell import ActionButton, ModuleHeader, PMPanel, PM_CSS, PanelColumn, RatingColorFilter
from autoedit.ui.common.widgets import (FilterProxy, ItemRole, LoadTask, PhotoModel, PreviewWidget, ThumbCache,
                                        ThumbDelegate, _Sig, pil_to_qimage, rgb_to_qimage)

ROOT = paths.APP_ROOT              # test có thể gán lại ROOT / CONFIG_PATH
CONFIG_PATH = paths.CONFIG_PATH

MODES = [("manual", "Thủ công"), ("partial", "Auto 1 phần"), ("full", "Full Auto")]
SHOW = [("all", "Tất cả"), ("tagged", "Đã Tag"), ("untagged", "Chưa Tag"), ("good", "Ảnh đạt (không bị loại)"),
        ("rejected", "Bị loại"), ("groups", "Nhóm ảnh lặp / loạt chụp"),
        ("flicker", "Bị nháy đèn (flicker), chưa khử"), ("exported", "Đã xuất"), ("notexported", "Chưa xuất"), ("error", "Lỗi"),
        ("quick", "Quick Collection")]          # sau mục này là các bộ sưu tập của thư mục (CollectMixin)
SORTS = [("capture", "Giờ chụp"), ("name", "Tên file"), ("ingest", "Thứ tự nhận"), ("score", "Điểm chất lượng")]


class Bridge(QObject):
    analyzed = Signal(str, object, str)
    exported = Signal(str, object, str)
    ftp = Signal(str, str, str)
    sig = Signal(str, object)              # chữ ký ảnh trùng (pipeline.dup_sig_job)
    crashed = Signal()                     # một tiến trình phân tích / xuất vừa sập (JobPool đã mở nhóm mới)
    face_gpu = Signal(object)              # kết quả đo dò mặt: (ms CPU, ms GPU hoặc None)


def save_config(cfg):
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(portable.to_disk(cfg), f, ensure_ascii=False, indent=2)
    disk.replace(tmp, CONFIG_PATH)


# lệnh -> biểu tượng trên nút ở cột trái
ACT_ICONS = {
    "open": "folder", "ingest": "ingest", "live": "live", "live_dir": "folder", "live_set": "tune", "ftp_get": "ftp_in",
    "copyto": "copy_to", "caption": "pencil", "export": "export", "export_prev": "export", "del_rej": "trash",
    "export_tag": "flag_on", "ftp_up": "cloud_up", "ftp_set": "tune", "cull": "filter", "eyes": "eye",
    "preset": "palette", "camcal": "camera", "settings": "gear"}


# ================================================================== cửa sổ chính

class MainWindow(JobsMixin, PhotoOpsMixin, FolderMixin, IngestMixin, FtpInMixin, FileOpsMixin, CollectMixin, TetherMixin, PrefsMixin,
                 QMainWindow):
    APP_TITLE = APP_NAME

    def __init__(self):
        super().__init__()
        sys.setswitchinterval(.0005)       # luồng nền nhường lượt sau 0,5 ms (mặc định 5 ms): lưới sắp / vẽ không phải chờ
        self.setWindowTitle(APP_NAME)
        self.resize(1500, 920)
        self.cfg = core.load_config(CONFIG_PATH)
        if LITE:
            portable.follow(self.cfg)
        if not self.cfg["cull"].get("dup_v2"):
            # ảnh trùng bản 2: chỉ gom ảnh chụp liên tiếp cách nhau <= 0,7 s (bản cũ 5 s gom nhầm khác pha bóng)
            self.cfg["cull"].update(dup_window=min(float(self.cfg["cull"].get("dup_window", 0.7)), 0.7), dup_v2=True)
            save_config(self.cfg)
        if not self.cfg["cull"].get("dup_opt_in"):
            # Chạy lọc chỉ xét các ô đã tích: ảnh trùng tắt sẵn (bản cũ tự loại bớt mỗi loạt chụp). Tắt 1 lần cho config cũ
            self.cfg["cull"].update(group_off=True, dup_enabled=True, dup_opt_in=True)
            save_config(self.cfg)
        if not self.cfg["app"].get("auto_color_off_v2"):
            # từ bản 2.x: chế độ mặc định không tự chỉnh màu nữa (tắt 1 lần cho config cũ; bật lại vẫn được)
            self.cfg["app"].update(auto_color=False, auto_color_off_v2=True)
            save_config(self.cfg)
        self.catalog: Catalog | None = None
        self._init_folder_io()
        self.target = None
        self.target_key = None
        self.preset_dir = os.path.join(ROOT, "presets")
        self.editing_preset = None
        self.cams = cp.load_cameras(self.preset_dir)
        self.bridge = Bridge()
        self.bridge.analyzed.connect(self.on_analyzed)
        self.bridge.exported.connect(self.on_exported)
        self.bridge.ftp.connect(self.on_ftp)
        self.bridge.sig.connect(self.on_sig)
        self.pool = JobPool(sysmem.workers(os.cpu_count() or 2), pipeline.worker_init, self.bridge.crashed.emit)
        self.memory = MemoryGuard(self)
        self.bridge.crashed.connect(self.on_pool_crash)
        self.bridge.face_gpu.connect(self.on_face_gpu)
        self.n_analyzing = 0
        self.n_exporting = 0
        self.bursts: dict[str, list] = {}
        self.uploader = ftpup.Uploader(lambda: self.cfg["ftp"], lambda k, s, m: self.bridge.ftp.emit(k, s, m))
        self.uploader.start()
        self.n_ftp = 0
        self.cull_wait: set = set()
        self.cull_after = None

        self.thumbs = ThumbCache()
        self.model = PhotoModel()
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)
        self.proxy.sort(0)
        self.thumbs.ready.connect(self.model.changed)

        self.preview_cache: OrderedDict = OrderedDict()
        self.preview_pool = QThreadPool()
        self.preview_pool.setMaxThreadCount(2)
        self.fast_pool = QThreadPool()
        self.fast_pool.setMaxThreadCount(1)
        self.psig = _Sig()
        self.psig.done.connect(self.on_preview_loaded)
        self.current_path = None
        self.show_edited = False
        self.big = None
        self.float_win = None
        self._restarting = False
        self._ploading: set = set()

        self._build_ui()
        self._shortcuts()
        self.apply_mode_ui()
        self._fill_ingest_preset()
        accel.configure(self.cfg["app"].get("gpu", False))
        self.apply_prefs()
        QTimer.singleShot(2500, self.auto_gpu)
        smooth.install(QApplication.instance())     # ô chọn / ô số / thanh trượt không "nuốt" nấc lăn
        smooth.apply_all(self)                       # cuộn mượt cho lưới, filmstrip, mọi panel

        self.setup_ingest()
        self.setup_ftp_in()
        self.ingest_timer = QTimer(self)
        self.ingest_timer.timeout.connect(self.poll_ingest)
        self.save_timer = QTimer(self)
        self.save_timer.timeout.connect(self.autosave)
        self.save_timer.start(2000)
        threading.Thread(target=disk.tidy, daemon=True, name="don-file-tam").start()
        self.burst_timer = QTimer(self)
        self.burst_timer.timeout.connect(self.check_bursts)
        self.burst_timer.start(1000)
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start(700)

        inc = self.cfg["app"].get("incoming")
        if inc and self.pref("start") == "last" and os.path.isdir(inc):
            QTimer.singleShot(100, lambda: self.open_folder(inc))

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        self._ui_actions()
        self.header = ModuleHeader([("Culling", "G"), ("Develop", "D"), ("Edit", "Ctrl+Alt+3"),
                                    ("Retouch", "Ctrl+Alt+4"), ("Export", "Ctrl+Alt+5")], self.TABS)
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
            ac = QAction(text, self)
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
        act("fullscreen", "Toàn màn hình (ẩn cả thanh Windows)", self.toggle_window_fs, "F11")
        act("help", "Sách hướng dẫn đầy đủ", lambda: self.open_help(), "F1")
        act("quit", "Thoát", self.close, "Ctrl+Q")

    def _ui_modules(self):
        """Năm tab: Culling, Develop, Edit, Retouch, Export. Bản Lite để trống chỗ của Edit và Retouch."""
        if LITE:
            EditModule = RetouchPage = portable.OffTab
        else:
            from autoedit.ui.edit.edit_module import EditModule
            from autoedit.ui.retouch.retouch_tab import RetouchPage
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._ui_culling(), "Culling")
        self.flicker = FlickerService(self)       # dò / khử nháy đèn ở luồng nền
        self.sdn = DenoiseService(self)           # Smart Denoise: hàng đợi chạy ở tiến trình riêng
        self.t_smart = QTimer(self)               # gộp các lần cập nhật khối Smart Denoise (Develop, Quick Develop)
        self.t_smart.setSingleShot(True)
        self.t_smart.setInterval(60)
        self.t_smart.timeout.connect(self._smart_refresh)
        self.cards = HoverCards(self)             # rê chuột để yên trên công cụ: thẻ mô tả
        self.develop_tab = DevelopTab(self)
        self.develop_tab.attach(self.proxy, self.view.selectionModel())
        self.develop_tab.editChanged.connect(self.on_edit_changed)
        self.tabs.addTab(self.develop_tab, "Develop")
        self.edit_module = EditModule(self)       # module Edit: ghép thiết kế / PSD kiểu Photoshop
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

        self.split = QSplitter(Qt.Horizontal)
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
        self.split.setSizes([900, 560])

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
        self.lp_qd = lpanel("qd", "Quick Develop", self.quick_dev, False)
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

        a = self.cfg["app"]
        qs_state = a.get("quick_sections", {})
        self.quick_secs = {}

        def qsection(key, title, dflt=True):
            """Mục con thu gọn được trong Thao tác nhanh, như các mục của panel LrC."""
            head = QPushButton(title.replace("&", "&&"))
            head.setObjectName("pmSecHead")
            head.setCursor(Qt.PointingHandCursor)
            head.setFlat(True)
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 4)
            bl.setSpacing(0)
            ql.addWidget(head)
            ql.addWidget(box)

            def setx(on, save=True):
                box.setVisible(on)
                head.setIcon(icon("chev_d" if on else "chev_r", 14, "#8a8a8a"))
                head.setProperty("open", on)
                if save:
                    self.cfg["app"].setdefault("quick_sections", {})[key] = bool(on)
                    self.save_cfg()
            head.clicked.connect(lambda: setx(not box.isVisible()))
            setx(bool(qs_state.get(key, dflt)), save=False)
            self.quick_secs[key] = (head, box, setx)
            return bl

        def qbtn(key, lay):
            b = ActionButton(self.acts[key])
            lay.addWidget(b)
            return b
        sl_in = qsection("import", "Nhập ảnh")
        for k in ("open", "ingest", "live", "live_dir", "live_set", "ftp_get"):
            qbtn(k, sl_in)
        pw = QWidget()
        ph = QHBoxLayout(pw)
        ph.setContentsMargins(14, 3, 10, 3)
        ph.addWidget(QLabel("Preset khi nhập:"))
        self.c_ingest_preset = QComboBox()
        self.c_ingest_preset.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)   # tên dài không nới rộng cột
        self.c_ingest_preset.setMinimumContentsLength(8)
        self.c_ingest_preset.setToolTip("Preset Develop tự áp cho mọi ảnh mới ngay khi nhập (Ingest / Live Ingest)")
        self.c_ingest_preset.activated.connect(lambda _i: self.set_ingest_preset(self.c_ingest_preset.currentData()))
        ph.addWidget(self.c_ingest_preset, 1)
        sl_in.addWidget(pw)
        sl_out = qsection("export", "Xuất & gửi")
        for k in ("export", "export_tag", "copyto", "ftp_up", "ftp_set"):
            qbtn(k, sl_out)
        sl_mode = qsection("mode", "Chế độ xử lý")
        mode_w = QWidget()
        mf = QVBoxLayout(mode_w)
        mf.setContentsMargins(14, 2, 10, 4)
        mf.setSpacing(5)
        self.c_mode = QComboBox()
        for k, v in MODES:
            self.c_mode.addItem(v, k)
        self.c_mode.setCurrentIndex(max(0, self.c_mode.findData(a.get("mode", "partial"))))
        self.c_mode.currentIndexChanged.connect(self.on_mode_changed)
        mf.addWidget(self.c_mode)
        self.k_crop = QCheckBox("Auto crop")
        self.k_crop.setToolTip("Dùng crop gợi ý cho mọi ảnh chưa crop tay. Ảnh nào không muốn thì bấm \"Bỏ gợi ý\" cạnh nút Crop")
        self.k_color = QCheckBox("Auto màu / sáng")
        self.k_logo = QCheckBox("Gắn logo")
        self.k_ontag = QCheckBox("Xuất ngay khi Tag")
        self.k_ftp = QCheckBox("Tự upload FTP sau khi xuất")
        self.mode_boxes = ((self.k_crop, "auto_crop"), (self.k_color, "auto_color"), (self.k_logo, "auto_logo"),
                           (self.k_ontag, "export_on_tag"), (self.k_ftp, "auto_ftp"))
        for k, key in self.mode_boxes:
            k.setObjectName("switch")
            k.setChecked(bool(a.get(key)))
            k.toggled.connect(self.on_options_changed)
            mf.addWidget(k)
        sl_mode.addWidget(mode_w)
        col_w = QWidget()          # khối màu: gắn vào mục Màu của panel Lọc hỗ trợ (bên dưới)
        cf = QVBoxLayout(col_w)
        cf.setContentsMargins(2, 2, 2, 4)
        cf.setSpacing(2)
        cf.addWidget(QLabel("Auto màu theo:"))
        self.c_preset = QComboBox()
        self.c_preset.setToolTip("Đích màu cho Auto màu: màu mặc định của app, hoặc một preset màu bạn đã đo")
        self.c_preset.currentIndexChanged.connect(self.on_preset_combo)
        cf.addWidget(self.c_preset)
        self.k_cam = QCheckBox("Bù màu theo máy")
        self.k_cam.setToolTip("Áp ma trận màu riêng cho từng đời máy (đưa về máy chuẩn) trước khi Auto màu")
        self.k_cam.setChecked(bool(self.cfg.get("camera_calib", {}).get("enabled", True)))
        self.k_cam.toggled.connect(self.on_cam_toggle)
        cf.addWidget(self.k_cam)
        self.l_color = QLabel()
        self.l_color.setWordWrap(True)
        self.l_color.setObjectName("pmMuted")
        cf.addWidget(self.l_color)
        sl_set = qsection("settings", "Cài đặt")
        qbtn("settings", sl_set)
        ql.addStretch(1)
        self.reload_preset_combo()
        return quick, col_w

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
        fb = QWidget()
        fb.setObjectName("pmChrome")
        fb.setAttribute(Qt.WA_StyledBackground, True)
        fl = QHBoxLayout(fb)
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
        self.c_sort.currentIndexChanged.connect(lambda: self.proxy.set_filter(sort_key=self.c_sort.currentData()))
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
        self.proxy.stacks_on = bool(self.cfg["cull"].get("stack", True))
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
        pbar = QWidget()
        pbar.setObjectName("pmChrome")
        pbar.setAttribute(Qt.WA_StyledBackground, True)
        pl = QHBoxLayout(pbar)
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
        self.b_suggest = QPushButton()
        self.b_suggest.clicked.connect(self.toggle_suggest_crop)
        self.b_suggest.hide()                  # chỉ hiện khi ảnh đang xem có crop gợi ý
        pl.addWidget(self.b_suggest)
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
        self.preview.cropApplied.connect(lambda c: self.on_crop_applied(c or self.full_crop(self.current_item())))
        self.preview.cropModeChanged.connect(self.b_crop.setChecked)
        self.preview.zoomChanged.connect(self.on_zoom)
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

    def _build_menus(self):
        """Menu kiểu Photo Mechanic. Phím đã có QShortcut riêng chỉ ghi chú sau dấu tab để không trùng."""
        mb = self.menuBar()
        A = self.acts

        def item(menu, text, fn, shortcut=None, checkable=False, checked=False):
            ac = menu.addAction(text)
            if shortcut:
                ac.setShortcut(QKeySequence(shortcut))
            if checkable:
                ac.setCheckable(True)
                ac.setChecked(checked)
                ac.toggled.connect(fn)
            else:
                ac.triggered.connect(fn)
            return ac
        m = mb.addMenu("&File")
        m.addAction(A["open"])
        for text, key in (("Mở gần đây", "recent"), ("Thư mục hay dùng", "favorites")):
            sm = m.addMenu(text)
            sm.setToolTipsVisible(True)
            sm.aboutToShow.connect(lambda sm=sm, key=key: self.fill_folders(sm, key))
        for k in ("close", None, "ingest", "ingest_sel", "live", "ftp_get", "ftp_live", "slides", None, "rename", "copyto", "rename_undo",
                  "del_sel", "del_rej", "save_as", "edit_ext", None, "ftp_up", "export", "export_prev", "export_tag", None, "lr_import", "lr_read", None,
                  "page_setup", "print", None, "quit"):
            m.addAction(A[k]) if k else m.addSeparator()
        m = mb.addMenu("&Edit")
        item(m, "Chọn tất cả\tCtrl+A", lambda: self.view.selectAll())
        item(m, "Bỏ chọn", lambda: self.view.clearSelection(), "Ctrl+Shift+A")
        item(m, "Chọn các ảnh đã Tag", self.select_tagged)
        item(m, "Đảo vùng chọn", self.invert_selection)
        m.addSeparator()
        et = self.develop_tab
        item(m, "Copy thiết lập chỉnh màu...\tCtrl+Shift+C", et.copy_settings)
        item(m, "Paste thiết lập\tCtrl+Shift+V", et.paste_settings)
        item(m, "Quick Sync: ảnh chọn trước → ảnh chọn sau...\tCtrl+Alt+S", et.quick_sync)
        m.addSeparator()
        m.addAction(A["settings"])
        m = mb.addMenu("&Image")
        pm = m.addMenu("Photo Merge (ghép ảnh)")
        item(pm, "HDR...\tCtrl+H", lambda: self.photo_merge("hdr"))
        item(pm, "Panorama...", lambda: self.photo_merge("pano"))
        item(pm, "HDR Panorama...", lambda: self.photo_merge("hdrpano"))
        sm = m.addMenu("Stack (ảnh trùng)")
        item(sm, "Mở / gộp stack\tS", lambda: self.toggle_stack())
        item(sm, "Stack các ảnh đang chọn\tCtrl+K", self.stack_selected)
        item(sm, "Unstack (tách stack)\tCtrl+Shift+K", lambda: self.unstack())
        sm.addSeparator()
        item(sm, "Mở tất cả stack", lambda: self.set_all_stacks(True))
        item(sm, "Gộp tất cả stack", lambda: self.set_all_stacks(False))
        m.addSeparator()
        item(m, "Tag / bỏ Tag\tT", self.toggle_tag_selected)
        item(m, "Loại / bỏ loại\tX", self.toggle_reject_selected)
        sm = m.addMenu("Đánh sao")
        for i in range(6):
            item(sm, f"{'★' * i or 'Không sao'}\t{i}", lambda _=False, i=i: self.set_rating(i))
        sm = m.addMenu("Nhãn màu")
        for k, keyname in ((0, "`"), (1, "6"), (2, "7"), (3, "8"), (4, "9"), (5, "")):
            item(sm, f"{COLOR_NAMES[k]}\t{keyname}", lambda _=False, k=k: self.set_color(k))
        m.addSeparator()
        m.addAction(A["caption"])
        item(m, "Sửa nhanh caption dưới ảnh\tCtrl+I", self.focus_caption)
        m.addSeparator()
        item(m, "Crop thủ công\tC", self.toggle_crop)
        item(m, "Dùng / không dùng crop gợi ý", self.toggle_suggest_crop)
        item(m, "Xoá crop", self.clear_crop)
        m.addSeparator()
        item(m, "Xem bản đã chỉnh\tE", lambda: self.b_edit.toggle())
        m.addSeparator()
        self.act_adv = item(m, "Tự sang ảnh kế sau khi Tag / Loại / chấm sao", self.set_auto_advance, checkable=True,
                            checked=bool(self.cfg["app"].get("auto_advance")))
        m = mb.addMenu("&View")
        item(m, "Culling\tG", lambda: self.tabs.setCurrentIndex(0))
        item(m, "Develop\tD", lambda: self.tabs.setCurrentIndex(1))
        if not LITE:
            item(m, "Edit\tCtrl+Alt+3", lambda: self.tabs.setCurrentIndex(2))
            item(m, "Retouch\tCtrl+Alt+4", lambda: self.tabs.setCurrentIndex(3))
        item(m, "Export\tCtrl+Alt+5", lambda: self.tabs.setCurrentIndex(4))
        m.addSeparator()
        self.act_pane = item(m, "Ô preview bên phải", self.set_preview_pane, "P", checkable=True,
                             checked=bool(self.cfg["app"].get("preview_pane", True)))
        item(m, "Xem ảnh lớn\tSpace", self.toggle_big_preview)
        self.acts["bigger"] = item(m, "Phóng to ô ảnh", lambda: self.sl_size.setValue(self.sl_size.value() + 20),
                                   "Ctrl+=")
        self.acts["smaller"] = item(m, "Thu nhỏ ô ảnh", lambda: self.sl_size.setValue(self.sl_size.value() - 20),
                                    "Ctrl+-")
        self.acts["pane"] = self.act_pane
        m.addSeparator()
        item(m, "Hiện / ẩn Vectorscope (Develop)", lambda: self.develop_tab.scope.show_scope(not self.develop_tab.scope.state.get("show", True)))
        m.addAction(A["fullscreen"])
        m = mb.addMenu("&Tools")
        item(m, "Smart Deflicker: dò nháy đèn mọi ảnh trong thư mục", self.flicker_scan)
        for k in ("cull", "eyes", "preset", "camcal"):
            m.addAction(A[k])
        m.addSeparator()
        m.addAction(A["ftp_set"])
        m.addAction(A["settings"])
        m = mb.addMenu("&Help")
        item(m, "Learn: học từng công cụ trên ảnh demo...", lambda: self.start_learn())
        item(m, "Hướng dẫn nhanh cho module đang mở", lambda: self.start_tour())
        item(m, "Hiện lại hướng dẫn cho người mới (mọi module)", self.reset_tours)
        m.addSeparator()
        m.addAction(A["help"])
        item(m, "Phím tắt", self.show_keys)
        item(m, f"Giới thiệu {APP_NAME}...", self.show_about)
        b = QToolButton()
        b.setDefaultAction(self.act_pane)
        b.setText("Preview")
        b.setToolTip("Hiện / ẩn ô preview bên phải (P)")
        self.pm_bar.addWidget(b)
        self.set_preview_pane(self.act_pane.isChecked())
        self.main_menus = mb.actions()              # ở Develop thay bằng bộ menu riêng kiểu LrC
        self.dev_menus = DevMenus(self)

    def _shortcuts(self, host=None):
        host = host or self

        def sc(key, fn):
            s = QShortcut(QKeySequence(key), host)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect(fn)
            if host is self:
                self._main_sc.append(s)
        if host is self:
            self._main_sc = []
        sc("T", self.toggle_tag_selected)
        sc("X", self.toggle_reject_selected)
        for i in range(6):
            sc(str(i), lambda i=i: self.set_rating(i))
        for i, c in zip("6789", (1, 2, 3, 4)):
            sc(i, lambda c=c: self.set_color(c))
        sc("`", lambda: self.set_color(0))
        sc("C", lambda: self.toggle_crop() if self.in_culling() else None)
        sc("E", lambda: self.b_edit.toggle() if self.in_culling() else None)
        et = self.develop_tab
        ov = et.dev_override()
        rt = self.retouch_tab.ensure
        sc("Space", lambda: rt().toggle_zoom() if self.in_retouch() else ov["Space"]() if self.in_edit() else (self.toggle_big_preview() if self.in_culling()
                                                                    else None))
        sc("Z", lambda: rt().toggle_zoom() if self.in_retouch() else et.toggle_zoom() if self.in_edit() else self.toggle_zoom())
        sc("D", lambda: self.tabs.setCurrentWidget(self.develop_tab))
        sc("G", lambda: self.tabs.setCurrentWidget(self.culling_page))
        for i in self.TABS:   # như LrC: Ctrl+Alt+1..5 = Culling / Develop / Edit / Retouch / Export
            sc(f"Ctrl+Alt+{i + 1}", lambda i=i: self.tabs.setCurrentIndex(i))
        sc("\\", lambda: (rt() if self.in_retouch() else et).b_before.toggle() if self.in_edit() or self.in_retouch() else None)
        sc("W", lambda: et.b_pick.toggle() if self.in_edit() else None)
        sc("V", lambda: (et.b_bw.toggle(), et.set_value("bw", et.b_bw.isChecked())) if self.in_edit() else None)
        sc("Ctrl+Shift+C", et.copy_settings)
        sc("Ctrl+Shift+V", et.paste_settings)
        sc("Ctrl+Shift+S", lambda: et.sync(dialog=True))
        sc("Ctrl+Alt+S", et.quick_sync)
        sc("Ctrl+Alt+V", et.paste_previous)
        sc("Ctrl+Shift+R", lambda: (rt() if self.in_retouch() else et).reset_selected())
        sc("Ctrl+Shift+E", self.export_shortcut)        # xuất ngay theo thiết lập lần trước (không hỏi)
        sc("Ctrl+Alt+Shift+E", lambda: self.open_export())
        sc("Ctrl+Backspace", self._ctrl_backspace)
        pick = lambda fn: lambda: fn() if self.in_culling() or self.in_edit() else None      # noqa: E731
        for key, fn in (("B", self.toggle_quick), ("Ctrl+B", self.show_quick), ("Ctrl+Alt+B", self.save_quick), ("Ctrl+Shift+B", self.clear_quick),
                        ("Ctrl+L", self.toggle_filters)):
            sc(key, pick(fn))
        sc("S", lambda: self.toggle_stack() if (self.in_culling() or self.in_edit()) else None)
        sc("I", lambda: self.edit_caption() if self.in_culling() else None)
        sc("Ctrl+I", lambda: self.focus_caption() if self.in_culling() else None)
        sc("Ctrl+K", lambda: self.stack_selected() if self.in_culling() else None)
        sc("Ctrl+H", lambda: self.photo_merge("hdr") if (self.in_culling() or self.in_edit()) else None)
        sc("Ctrl+M", lambda: self.rename_photos() if self.in_culling() else self.photo_merge("pano") if self.in_edit() else None)
        sc("Ctrl+Shift+K", lambda: self.unstack() if self.in_culling() else None)
        if not LITE:
            sc("Ctrl+E", self.open_in_edit)      # như LrC "Edit in Photoshop": mở ảnh ở module Edit
        sc("Ctrl+U", lambda: et.auto_tone() if self.in_edit() else self.upload_items(self.selected_items()))
        sc("Ctrl+A", self.view.selectAll)
        if host is self:
            # phím vừa là QAction của Culling (P, Ctrl+= / Ctrl+-) vừa là phím Develop: bật / tắt theo tab
            # và toàn bộ phím riêng của Develop (Tab, F, L, , . + - ...): chỉ bật khi đang ở Develop
            self._dev_only_sc = []
            for key, fn in [(k, ov[k]) for k in ("P", "Ctrl+=", "Ctrl++", "Ctrl+-")] + et.shortcut_map():
                s = QShortcut(QKeySequence(key), self)
                s.setContext(Qt.WindowShortcut)
                s.activated.connect(fn)
                s.setEnabled(self.in_edit())
                self._dev_only_sc.append(s)
            # Delete: chỉ bật ở Culling (Develop, Edit dùng phím này để xoá mask, vết sửa, lớp)
            self._cull_del = QShortcut(QKeySequence("Delete"), self)
            self._cull_del.setContext(Qt.WindowShortcut)
            self._cull_del.activated.connect(self.delete_rejected)
            self._cull_del.setEnabled(self.in_culling())
        if host is not self:
            sc("Delete", lambda: self.delete_rejected() if self.in_culling() else None)
            sc("Left", lambda: self.move_current(-1))
            sc("Right", lambda: self.move_current(1))

    def _ctrl_backspace(self):
        """Đang gõ chữ thì Ctrl+Backspace xoá một từ như mọi ô nhập, ngoài ra là xoá ảnh bị loại (Culling)."""
        fw = QApplication.focusWidget()
        if isinstance(fw, QLineEdit) and not fw.isReadOnly():
            if not fw.hasSelectedText():
                fw.cursorWordBackward(True)
            fw.del_()
        elif isinstance(fw, QPlainTextEdit) and not fw.isReadOnly():
            c = fw.textCursor()
            if not c.hasSelection():
                c.movePosition(QTextCursor.PreviousWord, QTextCursor.KeepAnchor)
            c.removeSelectedText()
        elif self.in_culling():
            self.delete_rejected()

    def save_cfg(self):
        try:
            save_config(self.cfg)
        except OSError as e:                       # USB khoá ghi, ổ đầy: app vẫn chạy tiếp
            if not self.__dict__.get("_cfg_bad") and hasattr(self, "log_box"):
                self._cfg_bad = True
                self.log(f"Không ghi được cài đặt ({e}). Thay đổi trong cài đặt sẽ mất khi thoát app.")

    def ai_style(self):
        """Bộ nhớ phong cách AI Auto Tone học từ thao tác của người dùng (presets/ai_style.json)."""
        st = self.__dict__.get("_ai_style")
        if st is None:
            from autoedit.engine import ai_style
            st = self._ai_style = ai_style.StyleMemory(ai_style.default_path(self.preset_dir))
        return st

    def log(self, msg):
        self.log_box.appendPlainText(time.strftime("%H:%M:%S  ") + msg)

    # ------------------------------------------------------------ chế độ / tuỳ chọn
    def mode(self):
        return self.c_mode.currentData()

    def apply_mode_ui(self):
        """Ô mà chế độ đang chọn không cho đổi: làm mờ và hiện đúng điều đang áp dụng. Lựa chọn của bạn vẫn nằm trong
        cfg, về lại chế độ cũ là có lại."""
        m = self.mode()
        full = m == "full"
        manual = m == "manual"
        lock = {"manual": {"auto_crop": False, "auto_color": False, "export_on_tag": False},
                "full": {"auto_crop": True, "auto_logo": True, "export_on_tag": False}}.get(m, {})
        for k, key in self.mode_boxes:
            k.blockSignals(True)
            k.setEnabled(key not in lock)
            k.setChecked(bool(lock.get(key, self.cfg["app"].get(key))))
            k.blockSignals(False)
        if not self.isVisible():
            return                      # lúc khởi động: chưa cần báo, và chữ báo sẽ đè lên dòng trạng thái
        if full:
            self.statusBar().showMessage("Full Auto: ảnh mới tự lọc và crop. Logo, màu (nếu tích) áp khi bạn bấm Xuất", 5000)
        elif manual:
            self.statusBar().showMessage("Thủ công: các ô tự động bị khoá. Khi xuất chỉ áp crop tay, và logo nếu bật", 5000)

    def effective(self):
        """Tuỳ chọn xử lý đang áp dụng theo chế độ."""
        m = self.mode()
        if m == "full":
            return dict(crop=True, color=self.k_color.isChecked(), logo=True)     # Auto màu: tắt sẵn, tích mới bật
        if m == "manual":
            return dict(crop=False, color=False, logo=self.k_logo.isChecked())
        return dict(crop=self.k_crop.isChecked(), color=self.k_color.isChecked(), logo=self.k_logo.isChecked())

    def on_mode_changed(self):
        self.cfg["app"]["mode"] = self.mode()
        self.save_cfg()
        self.apply_mode_ui()
        self.log("Chế độ: " + self.c_mode.currentText())
        if self.mode() == "full" and self.catalog:
            todo = [it for it in self.model.items if it.status == "ready" and not it.export_path
                    and not it.extra.get("fa_done") and not it.rejected]
            if todo:
                r = QMessageBox.question(self, "Full Auto",
                                         f"Có {len(todo)} ảnh đã có nhưng chưa qua Full Auto.\n"
                                         "Lọc luôn các ảnh này không? (chỉ đánh dấu loại, không xuất)\n"
                                         "(Chọn No: chỉ xử lý ảnh mới đến từ giờ)")
                if r == QMessageBox.Yes:
                    for it in sorted(todo, key=lambda i: i.capture):
                        self.fa_feed(it)
                else:
                    for it in todo:
                        it.extra["fa_done"] = True
        self.refresh_preview()

    def item_auto(self, it, opts=None):
        """Ảnh này có dùng auto màu theo mẫu không (nút Auto ở tab Develop ghi đè theo từng ảnh)."""
        opts = opts or self.effective()
        a = (it.edit or {}).get("auto")
        return bool(opts["color"]) if a is None else bool(a)

    def _ov(self, it, key, default):
        v = (it.edit or {}).get(key)
        return bool(default) if v is None else bool(v)

    def item_crop_on(self, it, opts=None):
        return self._ov(it, "auto_crop", (opts or self.effective())["crop"])

    def item_logo(self, it, opts=None):
        return self._ov(it, "logo", (opts or self.effective())["logo"])

    def item_crop(self, it, opts=None):
        """Crop dùng khi xuất: crop tay, hoặc gợi ý auto nếu ảnh này bật auto crop."""
        return it.crop or (it.auto_crop if self.item_crop_on(it, opts) else None)

    def full_crop(self, it):
        """Người dùng chọn lấy cả ảnh: None, hoặc khung cả ảnh nếu bỏ trống sẽ bị gợi ý auto crop thay vào."""
        return [0.0, 0.0, 1.0, 1.0] if it is not None and it.auto_crop and self.item_crop_on(it) else None

    @staticmethod
    def suggest_crop(it):
        """Khung gợi ý của ảnh, None nếu chưa có hoặc gợi ý là giữ cả ảnh."""
        c = it.auto_crop if it is not None else None
        return list(c) if c and not (c[2] > 0.985 and c[3] > 0.985) else None

    @classmethod
    def suggest_button(cls, b, it, crop, word="crop gợi ý"):
        """Nút đổi qua lại dùng / không dùng crop gợi ý; `crop` = khung đang áp. Ảnh không có gợi ý thì ẩn nút."""
        s = cls.suggest_crop(it)
        b.setVisible(s is not None)
        b.setText(("Không dùng " if word != "gợi ý" else "Bỏ ") + word if cls.same_crop(crop, s) else "Dùng " + word)
        b.setToolTip("Không dùng crop gợi ý, lấy lại cả ảnh" if cls.same_crop(crop, s) else
                     "Áp khung app gợi ý theo chủ thể (khung vàng nét đứt trên ảnh), sau đó vẫn kéo sửa được")

    @staticmethod
    def same_crop(a, b):
        return bool(a and b) and all(abs(x - y) < .003 for x, y in zip(a, b))

    def target_for(self, it):
        """Đích màu cho ảnh: preset riêng của ảnh (nếu đặt) hoặc đích chung."""
        name = (it.edit or {}).get("preset")
        if name is None or name == (self.cfg["app"].get("preset") or ""):
            return self.get_target()
        key = json.dumps(self.target_key_for(it))
        cache = self.__dict__.setdefault("_item_targets", {})
        if key not in cache:
            c = json.loads(json.dumps(self.cfg))
            c["app"]["preset"] = name
            cache[key] = cp.resolve_target(c, self.preset_dir)
            if len(cache) > 8:
                cache.pop(next(iter(cache)))
        return cache[key]

    def target_key_for(self, it):
        name = (it.edit or {}).get("preset")
        if name is None:
            return cp.target_key(self.cfg, self.preset_dir)
        c = dict(self.cfg)
        c["app"] = dict(self.cfg["app"], preset=name)
        return cp.target_key(c, self.preset_dir)

    def on_edit_changed(self, items):
        for it in items:
            if it.export_path:
                it.extra["stale"] = True
            self.model.changed(it.path)
        if self.catalog:
            self.catalog.dirty = True
            self.flicker.fill(items)           # copy / sync / preset bật khử nháy: đo riêng cho từng ảnh
            self.sdn.fill(items)               # ... và khử nhiễu riêng từng ảnh
        self.smart_kick()
        if self.show_edited:
            self.refresh_preview()
        self.update_info()

    def smart_kick(self):
        if not self.t_smart.isActive():
            self.t_smart.start()

    def _smart_refresh(self):
        for b in self.__dict__.get("_smart_boxes", []):
            if b.isVisible():
                b.refresh()

    def reexport_stale(self, items):
        todo = [it for it in items if it.extra.get("stale") and it.export_path and it.status != "exporting"]
        if todo:
            self.log(f"Xuất lại {len(todo)} ảnh đã sửa")
            for it in todo:
                self.export_items([it], opts=it.extra.get("last_opts") or self.effective())

    def set_main_shortcuts(self, on):
        """Module Edit có bộ phím tắt kiểu Photoshop riêng: tắt phím tắt chung khi ở đó để không đụng nhau."""
        for s in getattr(self, "_main_sc", []):
            s.setEnabled(on)
        saved = self.__dict__.setdefault("_act_sc", {})
        for k, ac in self.acts.items():
            if on:
                if k in saved:
                    ac.setShortcuts(saved.pop(k))
            elif ac.shortcuts():
                saved[k] = ac.shortcuts()
                ac.setShortcuts([])

    def open_in_edit(self):
        """Ctrl+E (như "Edit in Photoshop" của LrC): mở ảnh đang chọn ở module Edit."""
        if self.current_item() is not None:
            self.tabs.setCurrentWidget(self.edit_module)

    def _dev_keys(self, on):
        """Ở Develop: P = Pick, Ctrl+= / Ctrl+- = zoom ảnh (thay cho phím của Culling: ô preview, cỡ ô lưới)."""
        for s in getattr(self, "_dev_only_sc", []):
            s.setEnabled(on)
        saved = self.__dict__.setdefault("_dev_saved", {})
        for k in ("pane", "bigger", "smaller"):
            ac = self.acts.get(k)
            if ac is None:
                continue
            if on and ac.shortcuts():
                saved[k] = ac.shortcuts()
                ac.setShortcuts([])
            elif not on and k in saved:
                ac.setShortcuts(saved.pop(k))

    def on_tab_changed(self, idx):
        QTimer.singleShot(600, lambda: self.maybe_tour(self.TOUR_NAMES[idx]))
        dev = self.tabs.widget(idx) is self.develop_tab
        self._cull_del.setEnabled(self.in_culling())
        # khung crop đang kéo dở ở tab vừa rời: áp luôn, để tab mới thấy đúng crop
        if self.tabs.widget(idx) is not self.culling_page:
            self.preview.exit_crop(apply=True)
        if not dev and self.develop_tab.tool == "crop":
            self.develop_tab.set_tool(None)
        if not dev:
            self._dev_keys(False)       # trả phím QAction về trước khi module Edit cất đi
            self.develop_tab.ai_learn_flush()
        em = self.tabs.widget(idx) is self.edit_module
        if em != getattr(self, "_in_em", False):
            self._in_em = em
            self.set_main_shortcuts(not em)
            self.edit_module.set_active_module(em)
        if dev:
            self._dev_keys(True)        # sau khi module Edit trả phím (cùng QAction)
        self.dev_menus.show(dev)
        for a in self.main_menus:
            a.setVisible(not dev)
        if self.tabs.widget(idx) is self.develop_tab:
            self.develop_tab.load_item(self.current_item())
            self.develop_tab.film.setFocus()
        elif self.tabs.widget(idx) is self.retouch_tab:
            t = self.retouch_tab.ensure()
            t.load_item(self.current_item())
            t.film.setFocus()
        elif self.in_export():
            self.export_tab.ensure().activate()
        elif self.tabs.widget(idx) is self.edit_module:
            QTimer.singleShot(400, lambda: self.reexport_stale(self.model.items))   # để tab Edit hiện ra trước
        else:
            self.reexport_stale(self.model.items)
            self.refresh_preview()
            self._fill_ingest_preset()           # preset Develop mới tạo hiện ngay trong "Preset khi nhập"
            self.view.setFocus()

    def in_edit(self):
        """Đang ở module Develop (tab chỉnh màu kiểu LrC; tên lớp vẫn là DevelopTab)."""
        return self.tabs.currentWidget() is self.develop_tab

    def in_retouch(self):
        return self.tabs.currentWidget() is self.retouch_tab

    def in_export(self):
        return self.tabs.currentWidget() is self.export_tab

    def in_culling(self):
        return self.tabs.currentWidget() is self.culling_page

    def on_options_changed(self):
        self.cfg["app"].update({key: k.isChecked() for k, key in self.mode_boxes if k.isEnabled()})
        self.save_cfg()
        self.refresh_preview()

    def on_thumb_size(self, v):
        self.delegate.size = v
        self.thumbs.display = v
        self.cfg["app"]["thumb_size"] = v
        self.view.doItemsLayout()

    def get_target(self):
        key = cp.target_key(self.cfg, self.preset_dir)
        if self.target is None or key != self.target_key:
            self.target = cp.resolve_target(self.cfg, self.preset_dir)
            self.target_key = key
            name = self.cfg["app"].get("preset") or ""
            ref = self.cfg["app"].get("ref") or ""
            self.log("Đích màu: " + (f"preset '{name}'" if name and self.target.get("version") else
                                      f"ảnh mẫu {os.path.basename(ref)}" if ref else "mặc định"))
        return self.target

    # ------------------------------------------------------------ preset màu / hiệu chỉnh máy
    def reload_preset_combo(self):
        cur = self.cfg["app"].get("preset") or ""
        self.c_preset.blockSignals(True)
        self.c_preset.clear()
        self.c_preset.addItem("Mặc định", "")
        for n in cp.list_presets(self.preset_dir):
            self.c_preset.addItem(n, n)
        i = self.c_preset.findData(cur)
        self.c_preset.setCurrentIndex(max(0, i))
        self.c_preset.blockSignals(False)
        self.update_color_label()
        if hasattr(self, "develop_tab"):
            self.develop_tab.reload_color_list()

    def on_preset_combo(self):
        self.set_preset(self.c_preset.currentData() or "")

    def set_preset(self, name):
        if (self.cfg["app"].get("preset") or "") != name:
            self.cfg["app"]["preset"] = name
            self.save_cfg()
            self.log("Auto màu theo " + (f"preset '{name}'" if name else "màu mặc định"))
        self.target = None
        self.reload_preset_combo()
        self.color_changed()

    def on_cam_toggle(self, on):
        self.cfg.setdefault("camera_calib", {})["enabled"] = on
        self.on_cameras_changed(save_cfg=True)

    def on_cameras_changed(self, save_cfg=False):
        self.cams = cp.load_cameras(self.preset_dir)
        on = bool(self.cfg.get("camera_calib", {}).get("enabled", True))
        if self.k_cam.isChecked() != on:
            self.k_cam.blockSignals(True)
            self.k_cam.setChecked(on)
            self.k_cam.blockSignals(False)
        if save_cfg:
            self.save_cfg()
        self.update_color_label()
        self.color_changed()

    def color_changed(self):
        """Đích màu / hiệu chỉnh máy thay đổi -> dựng lại preview."""
        self.preview_cache = OrderedDict((k, v) for k, v in self.preview_cache.items() if k[0] != "edit")
        self.develop_tab.base_cache.clear()
        if self.in_edit():
            self.develop_tab.refresh()
        elif self.in_retouch():
            self.retouch_tab.ensure().refresh()
        elif self.in_export():
            self.export_tab.ensure().activate()
        elif self.show_edited:
            self.refresh_preview()
        self.update_info()

    def update_color_label(self):
        n = len([c for k, c in self.cams.get("cameras", {}).items() if c.get("enabled", True)])
        ref = self.cams.get("reference") or ""
        on = self.cfg.get("camera_calib", {}).get("enabled", True)
        self.l_color.setText(f"Máy chuẩn: {ref} · {n} máy đã hiệu chỉnh" + ("" if on else " (đang tắt)")
                             if ref else "Chưa hiệu chỉnh máy nào")

    def cam_matrix_for(self, camera):
        if not self.cfg.get("camera_calib", {}).get("enabled", True):
            return None
        return cp.camera_matrix(self.cams, camera)

    def cam_of(self, it):
        return self.cam_matrix_for(it.camera) if it else None

    def camera_of_path(self, path):
        if self.catalog:
            for it in self.model.items:
                if it.path == path:
                    return it.camera
        return read_meta(path).get("camera", "")

    # ------------------------------------------------------------ thư mục / ingest
    def close_folder(self):
        opening = self._opening is not None
        self.stop_folder_io()
        self.drop_analysis()
        if not self.catalog and not opening:
            return
        self.stop_tether()
        self.act_live.setChecked(False)
        self.caption_bar.save()
        self.edit_module.flush_save()
        self.autosave(final=True)
        self.catalog = None
        self.current_path = None
        self.model.set_items([])
        self.preview_cache.clear()
        self.thumbs.cache.clear()
        self.develop_tab.load_item(None)
        self.retouch_tab.drop_session()
        if self.retouch_tab.tab:
            self.retouch_tab.tab.load_item(None)
        if self.in_export():
            self.export_tab.ensure().activate()
        self.edit_module.load_item(None)
        self.refresh_preview()
        self.setWindowTitle(APP_NAME)
        self.log("Đã đóng thư mục")

    def select_tagged(self):
        sm = self.view.selectionModel()
        sel = QItemSelection()
        for r in range(self.proxy.rowCount()):
            idx = self.proxy.index(r, 0)
            if idx.data(ItemRole).tag:
                sel.select(idx, idx)
        sm.select(sel, QItemSelectionModel.ClearAndSelect)

    def invert_selection(self):
        sm = self.view.selectionModel()
        n = self.proxy.rowCount()
        if not n:
            return
        sel = QItemSelection(self.proxy.index(0, 0), self.proxy.index(n - 1, 0))
        sm.select(sel, QItemSelectionModel.Toggle)

    def set_preview_pane(self, on):
        if self.float_win is not None and self.float_win.isVisible():
            if not on:
                self.float_win.close()
            return
        self.preview_pane.setVisible(on)
        if not on:
            self.view.setVisible(True)
        self.cfg["app"]["preview_pane"] = bool(on)

    def open_help(self, heading=""):
        """Sách hướng dẫn trong app; heading: mở thẳng tới đề mục đó ("Tìm hiểu thêm")."""
        from autoedit.ui.common.tour import help_window
        if not isinstance(heading, str):                    # F1 / menu: đang xem thẻ mô tả thì mở đúng mục của công cụ đó
            heading = self.cards.learn if self.cards.visible() else ""
            self.cards.dismiss()
        help_window(self).open_at(heading or "")

    # ------------------------------------------------------------ hướng dẫn trực quan cho người mới
    TOUR_NAMES = ("culling", "develop", "edit", "retouch", "export")
    TABS = (0, 1, 4) if LITE else (0, 1, 2, 3, 4)      # các tab bản này có

    learn = None                               # buổi học đang mở (ui/learn/session.Session)

    def show_about(self):
        from autoedit.ui.common.about import About
        About(self).exec()

    def start_learn(self, key=None):
        """Chế độ Learn: hỏi mô-đun rồi mở bài học trên ảnh demo."""
        from autoedit.ui.learn import session
        session.start(self, key)

    def start_tour(self, name=None):
        """Chạy hướng dẫn trực quan của module `name` (mặc định: module đang mở)."""
        if self.learn is not None:
            return
        from autoedit.ui.common import tour, tours
        name = name or self.TOUR_NAMES[self.tabs.currentIndex()]
        old = self.__dict__.pop("_tour", None)
        if old is not None:
            try:
                old.close_tour(False)
            except RuntimeError:           # hướng dẫn trước đã đóng
                pass
        self.tabs.setCurrentIndex(self.TOUR_NAMES.index(name))
        QApplication.sendPostedEvents()        # tab vừa dựng lần đầu: xếp bố cục xong mới tính được chỗ cần làm sáng
        t = self._tour = tour.Tour(self, tours.STEPS[name](self), name, on_learn=self.open_help)
        t.finished.connect(lambda _done, n=name: self._tour_done(n))
        t.start()

    def _tour_done(self, name):
        self.__dict__.pop("_tour", None)
        seen = self.cfg["app"].setdefault("tours_seen", [])
        if name not in seen:
            seen.append(name)
            self.save_cfg()

    def maybe_tour(self, name):
        """Lần đầu mở module: tự chạy hướng dẫn (không chạy trong kiểm thử không màn hình)."""
        a = self.cfg["app"]
        if self.learn or not a.get("tours_on", True) or name in a.get("tours_seen", []) or "_tour" in self.__dict__:
            return
        if self.retouch_tab.session or QApplication.platformName() == "offscreen" or QApplication.activeModalWidget() is not None:
            return
        if self.isVisible() and self.TOUR_NAMES[self.tabs.currentIndex()] == name:
            self.start_tour(name)

    def reset_tours(self):
        self.cfg["app"]["tours_seen"] = []
        self.save_cfg()
        self.start_tour()

    def show_keys(self):
        QMessageBox.information(self, "Phím tắt", (
            "G  Culling   ·   D  Develop   ·   P  bật/tắt ô preview   ·   Space  xem ảnh lớn\n"
            "T  Tag   ·   X  loại   ·   0–5  sao   ·   6–9, `  nhãn màu\n"
            "C  crop   ·   E  xem bản chỉnh   ·   ← →  ảnh trước/sau\n"
            "Ctrl+O  mở thư mục   ·   Ctrl+G  Ingest   ·   Ctrl+Alt+G  Live Ingest   ·   Ctrl+Alt+L  trình chiếu\n"
            "Ctrl+M  đổi tên ảnh   ·   Ctrl+Y  chép / chuyển sang thư mục   ·   Ctrl+S  lưu thành file mới   ·   Ctrl+P  in\n"
            "Delete  xoá ảnh bị loại   ·   Ctrl+Delete  xoá ảnh đang chọn\n"
            "Ctrl+Shift+E  xuất ngay   ·   Ctrl+Alt+X  tab Export   ·   Ctrl+Alt+Shift+X  xuất ảnh Tag   ·   Ctrl+U  FTP\n"
            "Ctrl+Alt+E  mở bằng app khác" + ("" if LITE else "   ·   Ctrl+E  mở ở tab Edit") + "\n"
            "I  caption và thông tin ảnh   ·   Ctrl+I  sửa nhanh caption\n"
            "Ctrl+Shift+C / V  copy / paste chỉnh màu   ·   Ctrl+Alt+S  Quick Sync   ·   Ctrl+,  Cài đặt"))

    def toggle_live(self, on):
        if on and not self.catalog:
            self.act_live.setChecked(False)
            QMessageBox.information(self, "Live Ingest", "Hãy chọn thư mục Incoming trước.")
            return
        if on:
            self.ingest_timer.start(1500)
            self.log("Live Ingest: BẬT, đang theo dõi " + self.catalog.folder)
        else:
            self.ingest_timer.stop()
            self.log("Live Ingest: TẮT")
        self.act_live.setText("Live Ingest (đang chạy)" if on else "Live Ingest")

    # ------------------------------------------------------------ Live Ingest: thư mục, cài đặt, tab phiên
    def auto_gpu(self):
        """Tự bật GPU: đo ngầm một lần cho mỗi card, nhanh hơn CPU thì bật luôn, không hỏi. Người dùng tự chọn trong
        Cài đặt thì giữ theo lựa chọn đó."""
        a = self.cfg["app"]
        if a.get("gpu_by_user"):
            return
        if a.get("gpu_test") == "đang đo":        # lần trước app tắt đột ngột giữa lúc đo: driver có vấn đề
            a.update(gpu=False, gpu_test="lỗi")
            accel.configure(False)
            self.save_cfg()
            self.log("GPU: lần đo trước bị ngắt giữa chừng, giữ chạy bằng CPU (bật lại trong Cài đặt)")
            return
        if a.get("gpu_test") == "lỗi":
            return

        def test():
            name = accel.device_name() if accel.available() else ""
            if name == prev:
                return None
            return (name,) + (accel.benchmark() if name else (0, None))
        prev = a.get("gpu_test")
        a["gpu_test"] = "đang đo"                 # ghi trước khi đo: driver làm sập app thì lần sau không đo nữa
        self.save_cfg()
        self._gsig = FnSignal()
        self._gsig.done.connect(self._gpu_tested)
        self.preview_pool.start(FnJob(0, test, self._gsig))

    def _gpu_tested(self, _gen, res, _tag):
        a = self.cfg["app"]
        if a.get("gpu_by_user"):
            return
        if isinstance(res, tuple):
            name, cpu, gpu = res
            on = gpu is not None and gpu < cpu * .9
            a.update(gpu=on, gpu_test=name)
            accel.configure(on)
            if on:
                self.log(f"GPU tự BẬT ({name}): lọc ảnh {cpu:.0f} ms (CPU) → {gpu:.0f} ms (GPU)")
            elif name:
                self.log(f"GPU {name} không nhanh hơn CPU ({gpu:.0f} / {cpu:.0f} ms): giữ chạy bằng CPU")
        elif isinstance(res, str):
            a.update(gpu=False, gpu_test="lỗi")
        else:
            a["gpu_test"] = accel.device_name() if accel.available() else ""
        self.save_cfg()

    def measure_face_gpu(self):
        """Lần phân tích đầu tiên của mỗi phiên bản app: đo dò mặt bằng CPU và GPU ở tiến trình phân tích."""
        a = self.cfg["app"]
        if self.__dict__.get("_face_asked") or not a.get("face_gpu", True) or (a.get("face_gpu_test") or {}).get("app") == APP_VERSION:
            return
        self._face_asked = True

        def done(f):
            if not f.cancelled():
                self.bridge.face_gpu.emit((None, None) if f.exception() else f.result())
        self.pool.submit(faceai.benchmark, first=True).add_done_callback(done)

    def on_face_gpu(self, res):
        cpu, gpu = res
        # GPU chỉ có một mà mọi tiến trình cùng dùng: phải nhanh tới mức xếp hàng vẫn lợi hơn tự tính bằng CPU
        use = bool(cpu and gpu and gpu < cpu * .7 and gpu * self.pool.workers < cpu * 5)
        self.cfg["app"]["face_gpu_test"] = {"app": APP_VERSION, "cpu": cpu, "gpu": gpu, "use": use}
        self.save_cfg()
        if gpu:
            self.log(f"Dò mặt: CPU {cpu:.0f} ms, GPU {gpu:.0f} ms mỗi lần → chạy bằng {'GPU' if use else 'CPU'}")

    def on_pool_crash(self):
        t = self.cfg["app"].get("face_gpu_test") or {}
        off = t.get("use")
        if off:                                   # nghi driver: từ giờ dò mặt bằng CPU
            t["use"] = False
            self.save_cfg()
        self.log("Một tiến trình phân tích / xuất bị sập, app đã mở lại và làm tiếp" + (" (dò mặt chuyển về CPU)" if off else ""))

    def enable_gpu(self):
        """Bật GPU (OpenCL): đo so sánh trên máy này, chỉ bật nếu GPU nhanh hơn CPU. -> trạng thái cuối."""
        if not accel.available():
            QMessageBox.information(self, "GPU", "Máy này không có GPU hỗ trợ OpenCL (hoặc chưa cài driver card "
                                    "đồ hoạ) — app tiếp tục chạy bằng CPU.")
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            cpu, gpu = accel.benchmark()
        finally:
            QApplication.restoreOverrideCursor()
        name = accel.device_name()
        if gpu is not None and gpu < cpu * 0.9:
            accel.configure(True)
            self.log(f"GPU BẬT ({name}): lọc ảnh {cpu:.0f} ms (CPU) → {gpu:.0f} ms (GPU)")
            QMessageBox.information(self, "GPU", f"Đã bật tăng tốc GPU: {name}\nPhép lọc thử: CPU {cpu:.0f} ms → "
                                    f"GPU {gpu:.0f} ms (nhanh hơn {cpu / max(gpu, 1e-3):.1f} lần).")
            return True
        accel.configure(False)
        QMessageBox.information(self, "GPU", f"GPU {name} không nhanh hơn CPU trên máy này (CPU {cpu:.0f} ms, GPU "
                                f"{gpu:.0f} ms) — giữ chạy bằng CPU." if gpu is not None else "Không đo được GPU.")
        return False

    def live_cfg(self):
        return self.cfg.setdefault("live", {})

    def choose_live_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Live Ingest (vd thư mục máy chủ FTP nhận ảnh)",
                                             self.catalog.folder if self.catalog else self.cfg["app"].get("incoming", ""))
        if d:
            self.open_folder(d)          # mở làm thư mục làm việc + bật Live Ingest

    def live_settings(self):
        from autoedit.ui.common.shell import LiveIngestDialog
        d = LiveIngestDialog(self)
        if not d.exec():
            return
        v = d.values()
        folder, preset = v.pop("folder"), v.pop("preset")
        self.live_cfg().update(v)
        if self.catalog:
            self.catalog.pairs = v["raw_jpg"]
        self.set_ingest_preset(preset)
        if folder and (not self.catalog or os.path.abspath(folder) != os.path.abspath(self.catalog.folder)):
            self.open_folder(folder)
        else:
            self.apply_live_mode()
            if self.catalog:
                self.poll_ingest(settle=False)

    def apply_live_mode(self):
        m = self.live_cfg().get("subdirs", "merge_time")
        sort = {"merge_time": "capture", "merge_name": "name", "merge_ingest": "ingest"}.get(m)
        if sort:
            i = self.c_sort.findData(sort)
            if i >= 0 and self.c_sort.currentIndex() != i:
                self.c_sort.setCurrentIndex(i)
        self.refresh_sess_tabs()

    def refresh_sess_tabs(self):
        """Tab: Tất cả + mỗi thư mục con (chỉ khi chế độ 'tab riêng' và có thư mục con)."""
        on = self.live_cfg().get("subdirs") == "tabs"
        subs = {}
        for it in self.model.items:
            k = it.name.split(os.sep)[0] if os.sep in it.name else ""
            subs[k] = subs.get(k, 0) + 1
        keys = [None] + sorted(subs, key=lambda k: (k == "", k.lower()))
        if not on or len(subs) < 2 and "" in subs:
            self.sess_tabs.hide()
            if self.proxy.subfolder is not None:
                self.proxy.set_filter(subfolder=None)
            return
        cur = self.sess_tabs.tabData(self.sess_tabs.currentIndex()) if self.sess_tabs.count() else None
        self.sess_tabs.blockSignals(True)
        while self.sess_tabs.count():
            self.sess_tabs.removeTab(0)
        for k in keys:
            n = len(self.model.items) if k is None else subs[k]
            label = "Tất cả" if k is None else (k or "(thư mục gốc)")
            i = self.sess_tabs.addTab(f"{label}  ({n})")
            self.sess_tabs.setTabData(i, k)
        self.sess_tabs.setCurrentIndex(max(0, keys.index(cur) if cur in keys else 0))
        self.sess_tabs.blockSignals(False)
        self.sess_tabs.show()
        self._sess_tab_changed(self.sess_tabs.currentIndex())

    def _sess_tab_changed(self, i):
        k = self.sess_tabs.tabData(i) if i >= 0 else None
        if k != self.proxy.subfolder:
            self.proxy.set_filter(subfolder=k)

    def _fill_ingest_preset(self):
        """Danh sách preset ở cột trái và ở mọi bảng Quick Develop (preset mới tạo hiện ngay, đồng bộ lựa chọn)."""
        from autoedit.ui.common.shell import fill_presets
        c = self.c_ingest_preset
        fill_presets(c, self, "(không áp preset)")
        c.setCurrentIndex(max(0, c.findData(self.ingest_preset())))
        for q in self.__dict__.get("_quick_devs", []):
            try:
                q.reload_presets()
            except RuntimeError:                 # bảng của cửa sổ đã đóng
                pass

    # ------------------------------------------------------------ chọn / gắn nhãn
    def selected_items(self):
        rows = self.view.selectionModel().selectedIndexes()
        items = [i.data(ItemRole) for i in rows]
        if not items:
            cur = self.view.currentIndex()
            if cur.isValid():
                items = [cur.data(ItemRole)]
        return items

    def _note_picks(self, added, removed):
        for i in removed.indexes():
            if it := i.data(ItemRole):
                self.pick_order.pop(it.path, None)
        for i in added.indexes():
            if it := i.data(ItemRole):
                self.pick_order.pop(it.path, None)
                self.pick_order[it.path] = True

    def picked_first(self, items):
        """Ảnh được chọn trước nhất trong `items` (không theo thứ tự sắp xếp). Chỉ một ảnh: ảnh xem ngay trước nó."""
        by = {i.path: i for i in items}
        if len(items) > 1:
            return next((by[p] for p in self.pick_order if p in by), items[0])
        prev = self.catalog.by_path.get(self.prev_path) if self.catalog and self.prev_path else None
        return prev if prev is not None and prev.path not in by else None

    def _touch(self, items):
        for it in items:
            self.model.changed(it.path)
        if self.catalog:
            self.catalog.dirty = True
        self.update_info()
        if self.big_open():
            self.big.refresh_state()
            self.big.refresh_info()

    def toggle_tag_item(self, it):
        self._set_tag([it], not it.tag)

    def toggle_tag_selected(self):
        items = self.selected_items()
        if items:
            self._set_tag(items, not all(i.tag for i in items))
            self._advance(items)

    def _set_tag(self, items, val):
        for it in items:
            it.tag = val
        self._touch(items)
        if val and self.mode() == "partial" and self.k_ontag.isChecked():
            self.export_items([i for i in items if not i.rejected])

    def toggle_reject_selected(self):
        items = self.selected_items()
        if not items:
            return
        val = not all(i.rejected for i in items)
        for it in items:
            it.reject = val
            if not val:
                it.auto_reject = False
        self._touch(items)
        self._advance(items)

    def set_rating(self, n):
        items = self.selected_items()
        for it in items:
            it.rating = n
        self._touch(items)
        self._advance(items)

    def set_color(self, c):
        items = self.selected_items()
        for it in items:
            it.color = c
        self._touch(items)
        self._advance(items)

    def move_current(self, step):
        cur = self.view.currentIndex()
        n = self.proxy.rowCount()
        if n == 0:
            return
        r = 0 if not cur.isValid() else min(max(cur.row() + step, 0), n - 1)
        idx = self.proxy.index(r, 0)
        self.view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.ClearAndSelect)
        self.view.scrollTo(idx)

    def toggle_big_preview(self):
        """Space: mở / đóng cửa sổ xem ảnh lớn kiểu Preview của Photo Mechanic."""
        if self.big is not None and self.big.isVisible():
            self.big.close()
            return
        if self.big is None:
            self.big = BigPreview(self)
        self.preview_host.removeWidget(self.preview)
        self.big.attach()
        self.put_on_screen(self.big, self.pref("screen_big"))
        if self.cfg["app"].get("big_maximized", True) and QApplication.platformName() != "offscreen":
            self.big.showMaximized()
        else:
            self.big.show()
        self.big.raise_()
        self.big.activateWindow()
        self.preview.setFocus()

    def close_big_preview(self):
        if self.big is None or self.preview.parent() is self.preview_pane:
            return
        if self.big.isVisible():
            self.big.hide()
        self.big.detach()
        self.preview_host.insertWidget(1, self.preview, 1)
        self.preview.show()
        self.activateWindow()
        self.view.setFocus()

    def focus_caption(self):
        """Ctrl+I: đặt con trỏ vào ô caption dưới ảnh (ô này đang khuất thì mở cửa sổ Caption)."""
        if self.big_open() or not self.caption_bar.isVisible():
            self.edit_caption()
        else:
            self.caption_bar.edit.setFocus()

    def big_open(self):
        return self.big is not None and self.big.isVisible()

    # ------------------------------------------------------------ zoom 100%
    def toggle_zoom(self):
        self.preview.set_zoom(0 if self.preview.zoom else 1.0)

    def on_zoom(self, z):
        it = self.current_item()
        if z and it and not self.show_edited:
            self.request_full(it.path)

    def request_full(self, path):
        key = ("full", path)
        if key in self.preview_cache:
            self.preview.set_zoom_pix(self.preview_cache[key])
            return
        if key in self._ploading:
            return
        self._ploading.add(key)

        def load(p=path):
            return pil_to_qimage(core.fast_load(p, None)), "full"
        self.fast_pool.start(LoadTask(json.dumps(key), path, None, self.psig, fn=load))

    # ------------------------------------------------------------ ô preview: tách ra / thu gọn
    def pop_preview(self):
        if self.float_win is not None and self.float_win.isVisible():
            self.float_win.close()
            return
        if self.float_win is None:
            self.float_win = FloatPane(self)
        self.preview_pane.setParent(None)
        self.float_win.lay.addWidget(self.preview_pane)
        self.preview_pane.show()
        self.float_win.show()
        self.b_pop.setText("Gắn lại")
        self.b_pop.setIcon(icon("dock", 16, "#d0d0d0"))
        if not self.act_pane.isChecked():
            self.act_pane.setChecked(True)

    def dock_preview(self):
        self.preview_pane.setParent(None)
        self.split.insertWidget(1, self.preview_pane)
        self.preview_pane.setVisible(self.act_pane.isChecked())
        self.b_pop.setText("Tách ra")
        self.b_pop.setIcon(icon("popout", 16, "#d0d0d0"))
        self.split.setSizes([900, 560])

    def set_auto_advance(self, on):
        self.cfg["app"]["auto_advance"] = bool(on)
        for w in (getattr(self, "act_adv", None), getattr(self.big, "k_adv", None) if self.big else None):
            if w is not None and w.isChecked() != bool(on):
                w.setChecked(bool(on))

    def _advance(self, items):
        if self.cfg["app"].get("auto_advance") and len(items) == 1:
            self.move_current(1)

    # ------------------------------------------------------------ preview
    def current_item(self):
        return self.catalog.by_path.get(self.current_path) if (self.catalog and self.current_path) else None

    def on_current_changed(self, cur, _prev):
        it = cur.data(ItemRole) if cur.isValid() else None
        old = self.current_item()
        if old is not None and old is not it:
            self.preview.exit_crop(apply=True)       # đang kéo khung crop: áp cho ảnh cũ, như LrC
            self.reexport_stale([old])
            self.prev_path = old.path
        self.current_path = it.path if it else None
        self._unpin(it)
        self.develop_tab.load_item(it)
        if self.in_retouch():
            self.retouch_tab.ensure().load_item(it)
        if getattr(self, "_in_em", False):
            self.edit_module.load_item(it)
        self.refresh_preview()
        if self.big_open():
            self.big.refresh()
        if it:  # nạp sẵn ảnh kế tiếp / trước đó
            for d in (1, -1, 2):
                idx = self.proxy.index(cur.row() + d, 0)
                if idx.isValid():
                    self.request_preview(idx.data(ItemRole).path, prefetch=True)

    def preview_side(self):
        scr = self.screen().availableGeometry() if self.screen() else None
        return max(1600, min(2560, int(max(scr.width(), scr.height()) * 1.0))) if scr else 2048

    def request_preview(self, path, prefetch=False):
        key = ("orig", path)
        if key in self.preview_cache:
            return self.preview_cache[key]
        if key in getattr(self, "_ploading", set()):
            return None
        self._ploading = getattr(self, "_ploading", set())
        self._ploading.add(key)
        fkey = ("fast", path)
        if not prefetch and fkey not in self.preview_cache and fkey not in self._ploading:
            # pha 1 (kiểu Photo Mechanic): ảnh preview JPEG nhúng sẵn trong file máy ảnh, đọc ~15 ms
            self._ploading.add(fkey)
            self.fast_pool.start(LoadTask(json.dumps(fkey), path, None, self.psig, fn=lambda p=path: self._fast_preview(p)))
        # pha 2: giải mã DCT thu nhỏ đúng cỡ màn hình
        self.preview_pool.start(LoadTask(json.dumps(key), path, self.preview_side(), self.psig))
        return None

    @staticmethod
    def _fast_preview(path):
        im = fastjpeg.embedded_preview(path, min_side=900)
        if im is None:
            return None, "none"
        return pil_to_qimage(im), "embedded"

    def on_preview_loaded(self, key, qimg, extra):
        k = tuple(json.loads(key))
        getattr(self, "_ploading", set()).discard(k)
        if k[0] == "full":
            if qimg is not None:
                pm = QPixmap.fromImage(qimg)
                for old in [x for x in self.preview_cache if x[0] == "full"]:
                    self.preview_cache.pop(old)
                self.preview_cache[k] = pm
                if k[1] == self.current_path and self.preview.zoom and not self.show_edited:
                    self.preview.set_zoom_pix(pm)
            return
        if k[0] == "fast":
            if qimg is not None and ("orig", k[1]) not in self.preview_cache:
                self.preview_cache[k] = QPixmap.fromImage(qimg)
                if k[1] == self.current_path and not self.show_edited:
                    self.show_preview()
            return
        if qimg is None:
            if k[1] == self.current_path:
                self.preview.set_message(f"Không đọc được ảnh: {extra}")
            return
        self.preview_cache[k] = QPixmap.fromImage(qimg)
        if k[0] == "orig":
            self.preview_cache.pop(("fast", k[1]), None)
        while len(self.preview_cache) > 24:
            self.preview_cache.popitem(last=False)
        sysmem.trim(self.preview_cache, sysmem.share(.02, 70, 400), lambda p: p.width() * p.height() * 4)
        if k[1] == self.current_path and k[0] == ("edit" if self.show_edited else "orig"):
            self.show_preview()

    def show_preview(self):
        it = self.current_item()
        if not it:
            self.preview.set_message("Chọn một ảnh để xem")
            return
        if self.show_edited:
            pm = self.preview_cache.get(("edit", it.path, self._edit_sig(it)))
            if pm is None:
                return
            self.preview.full_size = None
            c = self.item_crop(it)                      # bản chỉnh đã cắt theo crop thì khung gợi ý không còn chỗ vẽ
            whole = not c or (c[2] > 0.985 and c[3] > 0.985)
            self.preview.show_suggest = False
            self.preview.set_image(pm, suggest=self.suggest_crop(it) if whole else None, edited=True)
        else:
            pm = self.preview_cache.get(("orig", it.path)) or self.preview_cache.get(("fast", it.path))
            if pm is None:
                return
            opts = self.effective()
            self.preview.show_suggest = self.item_crop_on(it, opts)
            fw, fh = it.width or pm.width(), it.height or pm.height()
            if (fw > fh) != (pm.width() > pm.height()):
                fw, fh = fh, fw
            self.preview.full_size = (fw, fh)
            self.preview.set_image(pm, crop=it.crop, suggest=self.suggest_crop(it), key=it.path)
            if self.preview.zoom:
                fpm = self.preview_cache.get(("full", it.path))
                if fpm is not None:
                    self.preview.set_zoom_pix(fpm)
                else:
                    self.preview.zpix = None
                    self.request_full(it.path)
        self.update_info()
        if self.big_open():
            self.big.refresh_state()

    def _edit_sig(self, it):
        return json.dumps([self.effective(), it.crop, it.auto_crop, it.edit, cp.target_key(self.cfg, self.preset_dir),
                           self.cfg["logo"], self.cam_of(it), smartdn.key(develop.effective(it.edit), it.path)])

    def refresh_preview(self):
        it = self.current_item()
        if not it:
            self.preview.set_message("Chọn một ảnh để xem")
            self.info.setText("")
            return
        if self.show_edited:
            sig = self._edit_sig(it)
            key = ("edit", it.path, sig)
            if key in self.preview_cache:
                self.show_preview()
                return
            make = self.photo_fn(it, min(self.preview_side(), 2000), sharp=False)
            self.preview.set_message("Đang tạo bản xem trước đã chỉnh...")
            self.preview_pool.start(LoadTask(json.dumps(list(key)), it.path, None, self.psig, fn=lambda: (make(), None)))
        else:
            if self.request_preview(it.path) is not None:
                self.show_preview()
            else:
                self.preview.set_message("Đang tải...")
        self.update_info()

    def photo_fn(self, it, side, edited=True, sharp=True):
        """Hàm (chạy ở luồng nền) trả QImage cạnh dài khoảng side px: bản đã chỉnh, crop, gắn logo; edited=False: ảnh gốc.
        sharp: ảnh crop hẹp thì đọc lớn hơn để phần còn lại vẫn đủ nét."""
        path = it.path
        if not edited:
            return lambda: pil_to_qimage(core.fast_load(path, side))
        opts = self.effective()
        auto = self.item_auto(it, opts)
        target = self.target_for(it) if auto else None
        cfg = json.loads(json.dumps(self.cfg))
        cfg["output"]["max_long_edge"] = 0
        crop, logo = self.item_crop(it, opts), self.item_logo(it, opts)
        edit, cam = dict(it.edit or {}), self.cam_of(it)
        long = max(it.width, it.height, 1)
        if crop and sharp:
            side = round(side / max(.05, min(1.0, max(crop[2] * it.width, crop[3] * it.height) / long)))
        side = min(side, long) if long > 1 else side
        sc = side / long

        def make():
            out = pipeline.render(pipeline.load(path, side, edit, light=True), edit, auto, target, cfg, crop, nr_scale=sc,
                                  px_scale=sc, seed=pipeline.seed_of(path), logo=logo, cam=cam)
            return rgb_to_qimage(out)
        return make

    def toggle_edited(self, on):
        self.show_edited = on
        if on and self.preview.crop_mode:
            self.preview.exit_crop(apply=False)
        self.refresh_preview()

    def update_info(self):
        it = self.current_item()
        if not it:
            self.info.setText("")
            self.b_suggest.hide()
            return
        t = datetime.fromtimestamp(it.capture).strftime("%d/%m/%Y %H:%M:%S.%f")[:-4] if it.capture else "?"
        esc = html.escape
        cam = esc(it.camera or "không rõ máy")
        if self.cam_of(it) is not None:
            cam += " <span style='color:#81c784'>(đã bù màu máy)</span>"
        parts = [f"<b>{esc(it.name)}</b>  ·  {cam}  ·  {t}  ·  {it.width}x{it.height}"]
        if it.analysis:
            a = it.analysis
            line = (f"{cull.describe(a) or 'cần phân tích lại'} · mặt {a.get('n_faces', 0)} · "
                    f"sáng trung vị {a['L_median']:.0f} · cháy {a['clip_hi'] * 100:.1f}% · điểm {it.score}")
            if a.get("people"):
                line += f" · người {len(a['people'])}"
            if it.extra.get("group_n"):
                line += f" · nhóm {it.extra['group_n']} ảnh" + (" ★ ảnh được giữ" if it.extra.get("group_best") else "")
            parts.append(line)
        st = {"new": "chờ", "analyzing": "đang phân tích", "ready": "sẵn sàng", "exporting": "đang xuất",
              "exported": "đã xuất", "error": "lỗi"}.get(it.status, it.status)
        line = f"Trạng thái: {st}"
        if it.rejected:
            line += f" · <span style='color:#ef5350'>LOẠI: {esc(it.cull_reason) if it.auto_reject else 'thủ công'}</span>"
        elif it.cull_ok is False:
            line += f" · <span style='color:#ffb74d'>Cảnh báo: {esc(it.cull_reason)}</span>"
        if it.export_path:
            line += f" · {esc(it.export_path)}"
        if it.ftp:
            line += f" · FTP: {it.ftp}"
        if it.message:
            line += f" · {esc(it.message)}"
        parts.append(line)
        self.info.setText("<br>".join(parts))
        self.suggest_button(self.b_suggest, it, self.item_crop(it), "gợi ý")

    # ------------------------------------------------------------ crop
    def toggle_crop(self):
        if self.preview.crop_mode:
            self.preview.exit_crop(apply=True)
            return
        if self.show_edited:
            self.b_edit.setChecked(False)
        if self.current_item():
            self.preview.enter_crop()
        self.b_crop.setChecked(self.preview.crop_mode)

    def on_crop_applied(self, crop):
        it = self.current_item()
        if self._set_crops([(it, crop)] if it else []):
            self.log(f"Crop {it.name}: " + ("bỏ crop" if not crop else f"{crop[2] * 100:.0f}% x {crop[3] * 100:.0f}%"))

    def _set_crops(self, pairs):
        """[(ảnh, khung)] -> số ảnh thật sự đổi. Ảnh đã xuất được xuất lại với crop mới (và upload lại nếu bật)."""
        pairs = [(it, c) for it, c in pairs if it.crop != c]
        for it, c in pairs:
            it.crop = c
        if pairs:
            self._touch([it for it, _c in pairs])
        for it, _c in pairs:
            if it.export_path:
                self.export_items([it], opts=it.extra.get("last_opts") or self.effective())
        return len(pairs)

    def toggle_suggest_crop(self):
        """Dùng / không dùng crop gợi ý cho các ảnh đang chọn (ảnh đang xem quyết định chiều đổi)."""
        it = self.current_item()
        s = self.suggest_crop(it)
        if s is None:
            return
        on = not self.same_crop(self.item_crop(it), s)
        if self.preview.crop_mode:
            self.preview.exit_crop(apply=False)
        sel = self.selected_items()
        pairs = []
        for i in sel if it in sel else [it]:
            c = self.suggest_crop(i)
            if c is None:
                continue
            if on:
                pairs.append((i, c))
            elif i.crop is None or self.same_crop(i.crop, c):       # bỏ gợi ý không đụng tới crop tay
                pairs.append((i, self.full_crop(i)))
        n = self._set_crops(pairs)
        self.log(("Dùng" if on else "Không dùng") + f" crop gợi ý: {n} ảnh")
        self.refresh_preview()

    def clear_crop(self):
        if self.preview.crop_mode:
            self.preview.exit_crop(apply=False)
        self.preview.crop = None
        self.preview.update()
        self.on_crop_applied(None)

    def _left_panel_saved(self, key, on):
        self.cfg["app"].setdefault("left_panels", {})[key] = bool(on)
        self.save_cfg()

    def show_cull_panel(self):
        """Mở panel Lọc hỗ trợ ở cột trái (về tab Culling nếu đang ở tab khác)."""
        if self.tabs.currentIndex() != 0:
            self.tabs.setCurrentIndex(0)
        self.lp_cull.set_expanded(True)
        self.cull_panel.sec_crit.set_expanded(True)
        self.cull_panel.refresh()

    def set_eyes_check(self, on):
        """Bật/tắt xét mắt nhắm (AI) khi lọc. Tắt cho cảnh cảm xúc (cầu thủ nhắm mắt ăn mừng): chỉ cần ảnh nét."""
        self.cfg["cull"]["eyes_check"] = bool(on)
        self.save_cfg()
        if hasattr(self, "cull_panel"):
            self.cull_panel.load_from_cfg()
        self.log("Xét mắt nhắm (AI): " + ("BẬT — ảnh nét ngang nhau thì tấm chớp mắt xếp sau" if on else
                                          "TẮT — chỉ xét độ nét, bỏ qua mắt") + " (áp dụng ở lần lọc tiếp theo)")

    # ------------------------------------------------------------ định kỳ
    def autosave(self, final=False):
        """Tự lưu định kỳ (ghi nền, không khựng giao diện); final=True khi đóng thư mục / thoát: ghi đủ và chờ xong."""
        if self.catalog and (self.catalog.dirty or final):
            try:
                self.catalog.save(background=not final)
                err, self.catalog.error = self.catalog.error, None      # lỗi của lần ghi nền trước
                if err:
                    self.log(f"Không lưu được catalog: {err}")
            except OSError as e:
                self.log(f"Không lưu được catalog: {e}")

    def update_status(self):
        items = self.model.items
        n = len(items)
        self.l_count.setText(f"  {self.proxy.rowCount()} / {n} ảnh")
        tags = sum(1 for i in items if i.tag)
        rej = sum(1 for i in items if i.rejected)
        exp = sum(1 for i in items if i.export_path)
        done = sum(1 for i in items if i.analysis)
        sel = self.selected_items()
        mb = sum(it.size for it in sel) / 1048576        # cỡ file đã lưu trong catalog (không đọc ổ đĩa mỗi 0,7 s)
        timer = getattr(self, "ingest_timer", None)
        live = "BẬT" if timer is not None and timer.isActive() else "tắt"
        folder = self.catalog.folder if self.catalog else "(chưa mở thư mục)"
        self.l_status.setText(f"Chọn {len(sel)} / {n}  ({mb:.1f} MB)   |   Tag {tags} · Loại {rej} · Đã xuất {exp}   |   "
                              f"Live Ingest: {live}   |   {folder}" + (f"   |   FTP: {self.ftp_state}" if self.ftp_state else ""))
        self.cull_panel.set_rejected(rej)
        self._task("an", done, n, f"{done}/{n}" + (f"  (đang {self.n_analyzing})" if self.n_analyzing else ""))
        self._task("ex", self.n_exporting, 0, f"đang xuất {self.n_exporting} · đã xuất {exp}")
        self._task("ftp", self.n_ftp, 0, f"chờ {self.n_ftp}")

    def _task(self, key, val, total, text):
        bar = self.task_lbl[key]
        bar.setUpdatesEnabled(False)       # vẽ một lần ở lượt sau thay vì repaint() ngay từng thay đổi
        if total:
            bar.setRange(0, total)
            bar.setValue(val)
        elif val:
            bar.setRange(0, 0)          # đang chạy: thanh chạy liên tục
        else:
            bar.setRange(0, 1)
            bar.setValue(1)
        bar.setFormat(text)
        bar.setUpdatesEnabled(True)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.__dict__.get("_shown_once"):       # lần đầu mở app: hướng dẫn cho người mới
            self._shown_once = True
            QTimer.singleShot(1200, lambda: self.maybe_tour(self.TOUR_NAMES[self.tabs.currentIndex()]))

    # ------------------------------------------------------------------ mở / đóng cửa sổ
    def open_window(self):
        """Mở app: đầy màn hình; lần trước đang bật F11 (ẩn cả thanh Windows) thì mở lại đúng như vậy."""
        self.put_on_screen(self, self.pref("screen_main"))
        self.showFullScreen() if self.cfg["app"].get("fullscreen") else self.showMaximized()

    def toggle_window_fs(self):
        if getattr(self.develop_tab, "_fs_state", None) is not None:      # Develop đang chỉ hiện ảnh (phím F): thoát ra trước
            self.develop_tab.toggle_fullscreen()
        on = not self.isFullScreen()
        self.showFullScreen() if on else self.showMaximized()
        self.cfg["app"]["fullscreen"] = on
        self.save_cfg()

    def confirm_exit(self):
        """Hỏi trước khi thoát, kèm việc đang chạy dở sẽ bị dừng. -> True nếu thoát."""
        left = [f"{n} ảnh {t}" for n, t in ((self.n_files("cp") + self.ingest_left(), "đang chép"), (self.n_exporting, "đang xuất"), (self.n_ftp, "chờ gửi FTP")) if n]
        if not left and (self._restarting or not self.pref("ask_exit")):
            return True
        box = QMessageBox(QMessageBox.Warning if left else QMessageBox.Question, f"Thoát {APP_NAME}", "Bạn có chắc muốn thoát?", parent=self)
        box.setInformativeText("Còn " + ", ".join(left) + ". Thoát bây giờ thì phần này dừng lại." if left else
                               "Ảnh đã chọn, chỉnh màu và thiết kế đều được tự lưu.")
        go = box.addButton("Thoát", QMessageBox.AcceptRole)
        stay = box.addButton("Ở lại", QMessageBox.RejectRole)
        box.setDefaultButton(stay if left else go)
        box.setEscapeButton(stay)
        box.exec()
        return box.clickedButton() is go

    def closeEvent(self, e):
        if not QApplication.instance().isSavingSession() and not self.confirm_exit():     # Windows đang tắt máy thì không hỏi
            e.ignore()
            return
        if self.learn is not None:
            self.learn.end(restore_folder=False)          # trả thiết lập thật trước khi lưu
        self.caption_bar.save()
        self.stop_files("cp")
        self.stop_tether()
        self.card_watch.stop()
        self.stop_ftp_in(wait=True)
        self.stop_ingest(wait=True)
        if "file_pool" in self.__dict__:
            self.file_pool.waitForDone(60000)           # ghi nốt caption và ảnh đang chép dở
        self.develop_tab.ai_learn_flush()
        self.edit_module.flush_save()
        if self.export_tab.tab:
            self.export_tab.tab.flush()
        self.stop_folder_io(wait=True)
        self.autosave(final=True)
        self.save_cfg()
        self.flicker.reset()
        self.sdn.reset()
        self.uploader.stop()
        self.pool.shutdown(wait=False)
        super().closeEvent(e)


class FloatPane(QWidget):
    """Cửa sổ riêng chứa ô preview khi bấm "Tách ra"; đóng cửa sổ là gắn lại vào Culling."""

    def __init__(self, main):
        super().__init__(main, Qt.Window)
        self.main = main
        self.setWindowTitle("Preview (Culling)")
        self.setObjectName("cullingPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PM_CSS)
        self.resize(1000, 760)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        main._shortcuts(self)

    def closeEvent(self, e):
        super().closeEvent(e)
        QTimer.singleShot(0, self.main.dock_preview)


def dark_palette(app):
    app.setStyle("Fusion")
    p = QPalette()
    p.setColor(QPalette.Window, QColor(45, 45, 45))
    p.setColor(QPalette.WindowText, QColor(220, 220, 220))
    p.setColor(QPalette.Base, QColor(30, 30, 30))
    p.setColor(QPalette.AlternateBase, QColor(45, 45, 45))
    p.setColor(QPalette.ToolTipBase, QColor(50, 50, 50))
    p.setColor(QPalette.ToolTipText, QColor(230, 230, 230))
    p.setColor(QPalette.Text, QColor(220, 220, 220))
    p.setColor(QPalette.Button, QColor(55, 55, 55))
    p.setColor(QPalette.ButtonText, QColor(220, 220, 220))
    p.setColor(QPalette.Highlight, QColor(75, 110, 160))
    p.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(120, 120, 120))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(120, 120, 120))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(120, 120, 120))
    app.setPalette(p)
    app.setStyleSheet("QPushButton:checked, QToolButton:checked { background:#4b6ea0; color:white; "
                      "border:1px solid #7fa6dd; }")
