"""Cửa sổ chính: trạng thái chung của app, đổi tab, chế độ xử lý, lưu cài đặt, thanh trạng thái, mở và đóng cửa sổ.

Phần còn lại là các mixin:
    main_layout, main_menus            dựng giao diện, menu, phím tắt
    main_select, main_preview          chọn và đánh dấu ảnh; ô preview, zoom, crop
    main_color, main_gpu, main_help    đích màu và bù màu theo máy; đo GPU; trợ giúp
    folder_io, main_live, main_jobs    mở thư mục; Live Ingest; phân tích, lọc, xuất, FTP ở nền
    culling/*, prefs/ops, develop/tether   chép ảnh, menu File, Ingest, bộ sưu tập; Cài đặt; chụp nối máy"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from collections import OrderedDict

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from autoedit import APP_NAME, disk, LITE, paths, portable, sysmem
from autoedit.engine import accel, colorprofile as cp, core
from autoedit.library import ftpup, pipeline
from autoedit.library.catalog import Catalog
from autoedit.library.jobpool import JobPool
from autoedit.ui import tabs
from autoedit.ui.common import smooth
from autoedit.ui.common.widgets import _Sig, FilterProxy, PhotoModel, ThumbCache
from autoedit.ui.culling.collect import CollectMixin
from autoedit.ui.culling.file_ops import FileOpsMixin
from autoedit.ui.culling.ftp_receive import FtpInMixin
from autoedit.ui.culling.ingest_ops import IngestMixin
from autoedit.ui.culling.photo_ops import PhotoOpsMixin
from autoedit.ui.develop.tether import TetherMixin
from autoedit.ui.edited_thumbs import EditedThumbs
from autoedit.ui.folder_io import FolderMixin
from autoedit.ui.main_color import ColorMixin
from autoedit.ui.main_gpu import GpuMixin
from autoedit.ui.main_help import HelpMixin
from autoedit.ui.main_jobs import JobsMixin
from autoedit.ui.main_layout import MainLayout
from autoedit.ui.main_live import LiveMixin
from autoedit.ui.main_menus import MenusMixin
from autoedit.ui.main_preview import PreviewMixin
from autoedit.ui.main_select import SelectMixin
from autoedit.ui.memory import MemoryGuard
from autoedit.ui.prefs.ops import PrefsMixin

ROOT = paths.APP_ROOT              # test có thể gán lại ROOT / CONFIG_PATH
CONFIG_PATH = paths.CONFIG_PATH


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


# ================================================================== cửa sổ chính

class MainWindow(MainLayout, MenusMixin, SelectMixin, PreviewMixin, ColorMixin, LiveMixin, GpuMixin, HelpMixin, JobsMixin, PhotoOpsMixin,
                 FolderMixin, IngestMixin, FtpInMixin, FileOpsMixin, CollectMixin, TetherMixin, PrefsMixin, QMainWindow):
    APP_TITLE = APP_NAME

    def __init__(self):
        super().__init__()
        sys.setswitchinterval(.0005)       # luồng nền nhường lượt sau 0,5 ms (mặc định 5 ms): lưới sắp / vẽ không phải chờ
        self.setWindowTitle(APP_NAME)
        self.resize(1500, 920)
        self.cfg = core.load_config(CONFIG_PATH)
        if LITE:
            portable.follow(self.cfg)
        self._upgrade_config()
        self.catalog: Catalog | None = None
        self._init_folder_io()
        self.target = None
        self.target_key = None
        self.preset_dir = os.path.join(ROOT, "presets")
        self.editing_preset = None
        self.cams = cp.load_cameras(self.preset_dir)
        self._init_workers()
        self._init_model()
        self._init_preview()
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
        self._start_timers()
        inc = self.cfg["app"].get("incoming")
        if inc and self.pref("start") == "last" and os.path.isdir(inc):
            QTimer.singleShot(100, lambda: self.open_folder(inc))

    def _upgrade_config(self):
        """Config của bản cũ: đổi các mặc định đã đổi ở bản mới, mỗi thứ đúng một lần."""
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

    def _init_workers(self):
        """Tiến trình phân tích / xuất, hàng gửi FTP, và tín hiệu báo kết quả về luồng giao diện."""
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

    def _init_model(self):
        """Danh sách ảnh, bộ lọc và kho ảnh nhỏ của lưới."""
        self.thumbs = ThumbCache()
        self.model = PhotoModel()
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)
        self.proxy.sort(0)
        self.thumbs.ready.connect(self.model.changed)
        self.thumbs.edited = EditedThumbs(self)

    def _init_preview(self):
        """Trạng thái của ô preview: ảnh đã nạp, luồng nạp, cửa sổ tách ra."""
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
        self._size_wait = QTimer(self)                  # khung xem rộng ra: nạp lại bản nét hơn
        self._size_wait.setSingleShot(True)
        self._size_wait.setInterval(250)
        self._size_wait.timeout.connect(lambda: self.current_path and self.request_preview(self.current_path))
        self._near_wait = QTimer(self)                  # lật nhanh qua nhiều ảnh thì chưa nạp sẵn gì
        self._near_wait.setSingleShot(True)
        self._near_wait.setInterval(150 if (os.cpu_count() or 2) <= 4 else 0)
        self._near_wait.timeout.connect(self._load_near)

    def _start_timers(self):
        """Việc định kỳ: quét thư mục Live Ingest, tự lưu, gom loạt chụp, thanh trạng thái, dọn file tạm."""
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
        lock = {"manual": {"auto_color": False, "export_on_tag": False},
                "full": {"auto_logo": True, "export_on_tag": False}}.get(m, {})
        for k, key in self.mode_boxes:
            k.blockSignals(True)
            k.setEnabled(key not in lock)
            k.setChecked(bool(lock.get(key, self.cfg["app"].get(key))))
            k.blockSignals(False)
        if not self.isVisible():
            return                      # lúc khởi động: chưa cần báo, và chữ báo sẽ đè lên dòng trạng thái
        if full:
            self.statusBar().showMessage("Full Auto: ảnh mới tự lọc. Logo, màu (nếu tích) áp khi bạn bấm Xuất", 5000)
        elif manual:
            self.statusBar().showMessage("Thủ công: các ô tự động bị khoá. Khi xuất chỉ áp crop tay, và logo nếu bật", 5000)

    def _sort_picked(self):
        self.proxy.set_filter(sort_key=self.c_sort.currentData())
        self.analyze_new(self.model.items)              # xếp theo điểm thì phải chấm điểm trước

    def on_mode_changed(self):
        self.cfg["app"]["mode"] = self.mode()
        self.save_cfg()
        self.apply_mode_ui()
        self.log("Chế độ: " + self.c_mode.currentText())
        if self.mode() == "full" and self.catalog:
            todo = [it for it in self.model.items if it.status in ("new", "ready") and not it.export_path
                    and not it.extra.get("fa_done") and not it.rejected]
            if todo:
                r = QMessageBox.question(self, "Full Auto",
                                         f"Có {len(todo)} ảnh đã có nhưng chưa qua Full Auto.\n"
                                         "Lọc luôn các ảnh này không? (chỉ đánh dấu loại, không xuất)\n"
                                         "(Chọn No: chỉ xử lý ảnh mới đến từ giờ)")
                if r == QMessageBox.Yes:
                    for it in sorted(todo, key=lambda i: i.capture):
                        if it.analysis:
                            self.fa_feed(it)
                        else:
                            self.submit_analysis(it)            # xong thì tự vào hàng lọc (on_analyzed)
                else:
                    for it in todo:
                        it.extra["fa_done"] = True
        self.refresh_preview()

    def on_edit_changed(self, items):
        for it in items:
            if it.export_path:
                it.extra["stale"] = True
            self.model.changed(it.path)
        if self.catalog:
            self.catalog.dirty = True
            self.flicker.fill(items)           # copy / sync / preset bật khử nháy: đo riêng cho từng ảnh
            self.sdn.fill(items)               # ... khử nhiễu riêng từng ảnh
            self.masks.fill(items)             # ... và tìm chủ thể riêng từng ảnh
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

    def open_in_edit(self):
        """Mở ảnh đang chọn ở tab Edit; bản không có tab Edit thì mở bằng app ngoài đã chọn trong Cài đặt."""
        if not tabs.has("edit"):
            self.edit_outside()
        elif self.current_item() is not None:
            self.go("edit")

    def go(self, key):
        """Chuyển sang một tab theo tên ("culling", "develop"...)."""
        self.tabs.setCurrentIndex(tabs.index(key))

    def on_tab_changed(self, idx):
        """Đổi tab: áp crop đang kéo dở ở tab cũ, đổi menu và phím tắt, đưa ảnh đang chọn sang tab mới."""
        QTimer.singleShot(600, lambda: self.maybe_tour(tabs.ALL[idx]))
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

    # ------------------------------------------------------------ hướng dẫn trực quan cho người mới
    learn = None                               # buổi học đang mở (ui/learn/session.Session)

    def on_pool_crash(self):
        t = self.cfg["app"].get("face_gpu_test") or {}
        off = t.get("use")
        if off:                                   # nghi driver: từ giờ dò mặt bằng CPU
            t["use"] = False
            self.save_cfg()
        self.log("Một tiến trình phân tích / xuất bị sập, app đã mở lại và làm tiếp" + (" (dò mặt chuyển về CPU)" if off else ""))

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
            QTimer.singleShot(1200, lambda: self.maybe_tour(tabs.ALL[self.tabs.currentIndex()]))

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
        self.masks.reset()
        self.uploader.stop()
        self.pool.shutdown(wait=False)
        super().closeEvent(e)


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
