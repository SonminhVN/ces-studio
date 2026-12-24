"""Live Ingest: bật tắt, chọn thư mục theo dõi, cài đặt, tab phiên theo thư mục con. Việc quét thư mục nằm ở folder_io.py."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QFileDialog, QMessageBox


class LiveMixin:
    """Trộn vào MainWindow."""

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
        self.sync_quick_devs()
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

    def sync_quick_devs(self):
        """Các ô về Live Ingest giống nhau ở mọi bảng Quick Develop (Culling, cửa sổ xem lớn)."""
        for q in self.__dict__.get("_quick_devs", []):
            try:
                q.sync_live()
            except RuntimeError:           # bảng đã bị huỷ
                pass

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
