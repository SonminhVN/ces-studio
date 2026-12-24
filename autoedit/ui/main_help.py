"""Trợ giúp: sách hướng dẫn, danh sách phím tắt, Learn, lượt giới thiệu cho người mới, hộp Giới thiệu."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMessageBox

from autoedit import host
from autoedit.ui import tabs


class HelpMixin:
    """Trộn vào MainWindow."""

    def open_help(self, heading=None):
        """Sách hướng dẫn trong app; heading: mở thẳng tới đề mục đó ("Tìm hiểu thêm"), None = của thẻ mô tả đang hiện."""
        from autoedit.ui.common.tour import help_window
        if heading is None:                                 # F1 / menu
            heading = self.cards.learn if self.cards.visible() else ""
            self.cards.dismiss()
        help_window(self).open_at(heading or "")

    def toggle_helper(self):
        """Mở / đóng khung trò chuyện của trợ lý."""
        from autoedit.ui.helper import panel
        panel.toggle(self)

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
        name = name or tabs.ALL[self.tabs.currentIndex()]
        old = self.__dict__.pop("_tour", None)
        if old is not None:
            try:
                old.close_tour(False)
            except RuntimeError:           # hướng dẫn trước đã đóng
                pass
        self.go(name)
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
        if self.isVisible() and tabs.ALL[self.tabs.currentIndex()] == name:
            self.start_tour(name)

    def reset_tours(self):
        self.cfg["app"]["tours_seen"] = []
        self.save_cfg()
        self.start_tour()

    def show_keys(self):
        QMessageBox.information(self, "Phím tắt", host.keys(
            "G  Culling   ·   D  Develop   ·   P  bật/tắt ô preview   ·   Space  xem ảnh lớn\n"
            "T  Tag   ·   X  loại   ·   0–5  sao   ·   6–9, `  nhãn màu\n"
            "C  crop   ·   E  xem bản chỉnh   ·   ← →  ảnh trước/sau\n"
            "Ctrl+O  mở thư mục   ·   Ctrl+G  Ingest   ·   Ctrl+Alt+G  Live Ingest   ·   Ctrl+Alt+L  trình chiếu\n"
            "Ctrl+M  đổi tên ảnh   ·   Ctrl+Y  chép / chuyển sang thư mục   ·   Ctrl+S  lưu thành file mới   ·   Ctrl+P  in\n"
            "Delete  xoá ảnh bị loại   ·   Ctrl+Delete  xoá ảnh đang chọn\n"
            "Ctrl+Shift+E  xuất ngay   ·   Ctrl+Alt+X  tab Export   ·   Ctrl+Alt+Shift+X  xuất ảnh Tag   ·   Ctrl+U  FTP\n"
            "Ctrl+Alt+E  mở bằng app khác" + ("   ·   Ctrl+E  mở ở tab Edit" if tabs.has("edit") else "") + "\n"
            "I  caption và thông tin ảnh   ·   Ctrl+I  sửa nhanh caption\n"
            "Ctrl+Shift+C / V  copy / paste chỉnh màu   ·   Ctrl+Alt+S  Quick Sync   ·   Ctrl+,  Cài đặt"))
