"""Mượn app để học: mở bộ ảnh demo bằng thiết lập nháp, học xong trả lại thư mục, thiết lập, tab như trước khi học."""
from __future__ import annotations

import copy
import os
import shutil
import tempfile
import time

from PySide6.QtCore import QItemSelectionModel, QObject, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from autoedit.ui.learn import demo, picker
from autoedit.ui.common.widgets import ItemRole
from autoedit.ui.learn.player import LearnTour


def folder():
    return os.path.join(tempfile.gettempdir(), "CES_Studio_Learn")


class Session(QObject):
    """Một buổi học. main.learn = Session khi đang học, None khi không."""

    def __init__(self, main):
        super().__init__(main)
        self.m, self.tour = main, None

    # ------------------------------------------------------------ vào / ra
    def begin(self):
        """-> True nếu bắt đầu được. Không học khi app đang bận xuất / gửi / chép."""
        m = self.m
        busy = m.n_exporting or m.uploader.pending() or m.n_files("cp") or m.retouch_tab.session
        if busy:
            QMessageBox.information(m, "Learn", "App đang xuất, gửi hoặc chép ảnh. Đợi xong rồi mở Learn nhé.")
            return False
        m.caption_bar.save()
        m.develop_tab.ai_learn_flush()
        m.edit_module.flush_save()
        if m.export_tab.tab:
            m.export_tab.tab.flush()
        m.save_cfg()
        it = m.current_item()
        self.keep = {"cfg": m.cfg, "folder": m.catalog.folder if m.catalog else "", "tab": m.tabs.currentIndex(),
                     "live": m.act_live.isChecked(), "path": it.path if it else "", "sel": [i.path for i in m.selected_items()],
                     "view": self._view()}
        self._view(self.PLAIN)
        m.act_live.setChecked(False)
        m.cfg = copy.deepcopy(m.cfg)
        m.cfg["app"].update(auto_advance=False, mode="partial", auto_crop=False, auto_color=False, auto_logo=False, auto_ftp=False,
                            export_on_tag=False, output=os.path.join(folder(), "_XUAT"), ingest_preset="")
        m.cfg["ftp"] = {**m.cfg.get("ftp", {}), "host": "", "user": "", "password": ""}      # bài học không gửi gì ra ngoài
        m.__dict__.update(save_cfg=lambda: None)             # thiết lập thử trong bài học không ghi xuống đĩa
        m.develop_tab.__dict__["ai_learn_flush"] = lambda *_: None
        real = m.open_folder

        def other(path):                                     # người dùng tự mở thư mục khác: nghỉ học, mở thư mục đó
            self.end(restore_folder=False)
            m.open_folder(path)
        m.__dict__["open_folder"] = other
        self.sync_controls()
        d = folder()
        shutil.rmtree(d, ignore_errors=True)
        demo.make(d)
        m.learn = self
        real(d)
        m.act_live.setChecked(False)
        return True

    PLAIN = {"sort": 0, "show": 0, "rev": False, "text": "", "chips": (), "big": 180}

    def _view(self, v=None):
        """Đọc (v=None) hoặc đặt cách lưới đang hiện: sắp xếp, lọc, cỡ ô ảnh."""
        m, rc = self.m, self.m.rc_filter
        chips = rc.stars + rc.flags + rc.cols
        if v is None:
            return {"sort": m.c_sort.currentIndex(), "show": m.c_show.currentIndex(), "rev": m.k_reverse.isChecked(),
                    "text": m.e_search.text(), "chips": [i for i, c in enumerate(chips) if c.isChecked()], "big": m.sl_size.value()}
        m.c_sort.setCurrentIndex(v["sort"])
        m.c_show.setCurrentIndex(v["show"])
        m.k_reverse.setChecked(v["rev"])
        m.e_search.setText(v["text"])
        for i, c in enumerate(chips):
            c.setChecked(i in v["chips"])
        m.sl_size.setValue(v["big"])

    def end(self, restore_folder=True):
        m, k = self.m, self.keep
        if self.tour is not None:
            t, self.tour = self.tour, None
            t.finished.disconnect()
            t.close_tour(False)
        self.clean_view()
        m.develop_tab.set_tool(None)
        if m.export_tab.tab:
            m.export_tab.tab.flush()                         # còn chờ lưu: lưu vào bản nháp, không phải thiết lập thật
        m.close_folder()
        m.__dict__.pop("open_folder", None)
        m.learn = None
        learned = m.cfg["app"].get("learn")
        m.cfg = k["cfg"]
        m.cfg["app"]["learn"] = learned or {}
        self.sync_controls()
        self._view(k["view"])
        m.__dict__.pop("save_cfg", None)
        m.develop_tab.__dict__.pop("ai_learn_flush", None)
        m.save_cfg()
        shutil.rmtree(folder(), ignore_errors=True)
        if not restore_folder:
            return
        m.tabs.setCurrentIndex(0)
        if k["folder"] and os.path.isdir(k["folder"]):
            m.open_folder(k["folder"])
            m.act_live.setChecked(k["live"])
            self._back_to(k, 200)
        else:
            m.tabs.setCurrentIndex(k["tab"])

    def _back_to(self, k, tries):
        """Thư mục lớn đọc dần: chờ đọc xong rồi mới chọn lại ảnh và về tab cũ."""
        m = self.m
        if m.learn is not None:
            return
        if m._opening is not None and tries:
            QTimer.singleShot(100, lambda: self._back_to(k, tries - 1))
            return
        by = {i.path: i for i in m.model.items}
        m.select_items([by[p] for p in k["sel"] if p in by])
        for r in range(m.proxy.rowCount()):
            if m.proxy.index(r, 0).data(ItemRole).path == k["path"]:
                m.view.selectionModel().setCurrentIndex(m.proxy.index(r, 0), QItemSelectionModel.NoUpdate)
        m.tabs.setCurrentIndex(k["tab"])

    def sync_controls(self):
        """Đưa các ô ở cột trái, tab Export về đúng thiết lập đang dùng (thật hoặc nháp)."""
        m = self.m
        a = m.cfg["app"]
        pairs = ((m.k_crop, "auto_crop"), (m.k_color, "auto_color"), (m.k_logo, "auto_logo"), (m.k_ontag, "export_on_tag"),
                 (m.k_ftp, "auto_ftp"))
        for w in [m.c_mode] + [p[0] for p in pairs]:
            w.blockSignals(True)
        m.c_mode.setCurrentIndex(max(0, m.c_mode.findData(a.get("mode", "partial"))))
        for w, key in pairs:
            w.setChecked(bool(a.get(key)))
        for w in [m.c_mode] + [p[0] for p in pairs]:
            w.blockSignals(False)
        m.apply_mode_ui()
        m.act_adv.setChecked(bool(a.get("auto_advance")))
        m.reload_preset_combo()
        m._fill_ingest_preset()
        m.cull_panel.load_from_cfg()
        if m.export_tab.tab:
            m.export_tab.tab.activate()

    def clean_view(self):
        """Tắt các chế độ xem mà bài học đã bật."""
        m = self.m
        self._view(self.PLAIN)
        if m.b_crop.isChecked():
            m.b_crop.setChecked(False)
        m.b_edit.setChecked(False)

    def wait_ready(self):
        """Đợi bộ ảnh demo vào lưới (ít ảnh, thường xong ngay)."""
        t = time.monotonic() + 15
        while self.m._opening is not None and time.monotonic() < t:
            QApplication.processEvents()
            time.sleep(.01)

    # ------------------------------------------------------------ học
    def progress(self, key):
        return self.m.cfg["app"].setdefault("learn", {}).setdefault(key, {"at": 0, "done": [], "finished": False})

    def pick(self):
        """Hộp chọn mô-đun -> học, hoặc kết thúc buổi học."""
        d = picker.Picker(self.m, self)
        if d.exec() and d.choice:
            self.play(*d.choice)
        else:
            self.end()

    def play(self, key, restart=False):
        m = self.m
        self.clean_view()
        les = picker.lessons(key)
        m.tabs.setCurrentIndex(les.TAB)
        QApplication.sendPostedEvents()
        pr = self.progress(key)
        if restart:
            pr.update(at=0, done=[])
        t = self.tour = LearnTour(m, les.chapters(m), les.TAB, pr, on_learn=m.open_help)
        t.finished.connect(self._played)
        t.start(pr["at"])

    def _played(self, done):
        self.tour = None
        QTimer.singleShot(0, lambda: self.pick() if done and self.m.learn is self else self.end() if self.m.learn is self else None)


def start(main, key=None):
    """Nút Learn / menu Help. key: vào thẳng một mô-đun."""
    if main.learn is not None:
        return
    if key is None:
        d = picker.Picker(main, None)
        if not d.exec() or not d.choice:
            return
        key, restart = d.choice
    else:
        restart = False
    s = Session(main)
    QApplication.setOverrideCursor(picker.wait_cursor())
    try:
        if not s.begin():
            return
        s.wait_ready()
    finally:
        QApplication.restoreOverrideCursor()
    s.play(key, restart)
