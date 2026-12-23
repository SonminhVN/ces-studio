"""Các lệnh của menu File như Photo Mechanic: đổi tên, chuyển, xoá, lưu ảnh thành, trình chiếu, in, thư mục hay dùng."""
from __future__ import annotations

import concurrent.futures as cf
import os
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QProgressDialog

from autoedit.library import rename
from autoedit.ui.common.widgets import ItemRole


class FileOpsMixin:
    def shown_items(self):
        """Ảnh đang hiện trong lưới, đúng thứ tự trên màn hình."""
        return [self.proxy.index(r, 0).data(ItemRole) for r in range(self.proxy.rowCount())]

    def picked(self):
        """Ảnh đang chọn theo thứ tự trên màn hình."""
        sel = {id(i) for i in self.selected_items()}
        return [i for i in self.shown_items() if id(i) in sel]

    def _scopes(self):
        sel, shown = self.picked(), self.shown_items()
        return [("sel", "Ảnh đang chọn", sel), ("shown", "Mọi ảnh đang hiện trong lưới", shown),
                ("tag", "Ảnh đã Tag", [i for i in shown if i.tag])]

    # ------------------------------------------------------------ đổi tên
    def rename_photos(self):
        """Ctrl+M."""
        if not self.catalog or not self.model.items or not self._free_for("đổi tên"):
            return
        from autoedit.ui.culling.rename_dialog import RenameDialog
        self.caption_bar.save()
        d = RenameDialog(self, self._scopes(), "sel" if len(self.selected_items()) > 1 else "shown")
        if d.exec():
            self.run_rename([m for m in d.moves if m.changed])

    def move_items(self, items, folder, open_after=False):
        """Chuyển ảnh (kèm sao, cờ, chỉnh màu, thiết kế) sang folder."""
        if not items or not self._free_for("chuyển ảnh"):
            return
        self.caption_bar.save()
        self.edit_module.flush_save()
        moves = rename.Planner(self.catalog).plan_move(items, folder)
        if not moves:
            QMessageBox.information(self, "Chuyển ảnh", "Các ảnh này đã nằm sẵn trong thư mục đó.")
            return
        done = self.run_rename(moves, "chuyển")
        if open_after and done:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def undo_rename(self):
        last = self.__dict__.get("last_rename")
        title = "Hoàn tác đổi tên / chuyển ảnh"
        if not last:
            QMessageBox.information(self, title, "Chưa đổi tên hay chuyển ảnh lần nào kể từ khi mở app.")
        elif not self.catalog or self.catalog.folder != last[0]:
            QMessageBox.information(self, title, f"Lần gần nhất ở thư mục khác. Hãy mở lại thư mục đó trước:\n{last[0]}")
        elif self._free_for("hoàn tác"):
            self.run_rename(rename.undo(last[1]), "hoàn tác")

    def _free_for(self, what):
        """File ảnh đang được dùng (xuất, chép, gửi) thì chưa đổi tên được."""
        busy = [t for n, t in ((self.n_exporting, "xuất ảnh"), (self.n_ftp, "gửi FTP"), (self.ingest_left(), "Ingest"),
                               (int(self._opening is not None), "mở thư mục")) if n]
        if busy:
            QMessageBox.information(self, "CES Studio", f"Đang {', '.join(busy)}. Hãy đợi xong rồi {what}.")
        return not busy

    def run_rename(self, moves, what="đổi tên"):
        """Đóng thư mục, đổi tên / chuyển file trên ổ, mở lại đúng ảnh đang chọn. File đang được đọc dở thì đợi đọc xong.
        -> số ảnh làm được"""
        cat, live = self.catalog, self.act_live.isChecked()
        chosen, cur, row = [i.path for i in self.selected_items()], self.current_path, self.view.verticalScrollBar().value()
        futs = [f for f in self.__dict__.get("_an_futs", {}).values() if f.running()]
        self.close_folder()
        title = {"đổi tên": "Đổi tên ảnh", "chuyển": "Chuyển ảnh"}.get(what, "Hoàn tác đổi tên / chuyển ảnh")
        dlg = QProgressDialog(f"Đang {what} ảnh...", "Dừng", 0, len(moves), self)
        dlg.setWindowTitle(title)
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setMinimumDuration(400)
        for _i in range(150):
            if not cf.wait(futs, timeout=.1).not_done:
                break
            QApplication.processEvents()
        for pool in (self.preview_pool, self.fast_pool, self.thumbs.pool):
            pool.waitForDone(3000)

        shown = [0.0]

        def step(i, _n):
            if time.monotonic() - shown[0] > .08:
                shown[0] = time.monotonic()
                dlg.setValue(i)
            return not dlg.wasCanceled()
        done = rename.run(moves, step)
        dlg.close()
        dlg.deleteLater()
        pairs = rename.finish(cat, done, back=what == "hoàn tác")
        bad = [m for m in moves if m.error]
        try:
            cat.save()
        except OSError as e:
            self.log(f"Không lưu được catalog: {e}")
        self.last_rename = None if what == "hoàn tác" else (cat.folder, done)
        self.open_folder(cat.folder)
        self.act_live.setChecked(live)
        self._choose({pairs.get(p, p) for p in chosen}, pairs.get(cur, cur), row)
        msg = f"Đã {what} {len(done)} ảnh" + (f", {len(bad)} ảnh không làm được" if bad else "")
        self.log(msg)
        self.statusBar().showMessage(msg, 6000)
        if bad:
            QMessageBox.warning(self, title, f"{len(bad)} ảnh giữ nguyên vì file đang bị chương trình khác mở hoặc bị khoá, "
                                f"vd: {os.path.basename(bad[0].files[0][0])}\n{bad[0].error}")
        return len(done)

    def _choose(self, paths, cur, scroll=None, tries=100):
        """Chọn lại ảnh sau khi mở lại thư mục (thư mục lớn hiện dần nên thử vài lần)."""
        if self._opening is not None and tries:
            QTimer.singleShot(100, lambda: self._choose(paths, cur, scroll, tries - 1))
            return
        items = [i for i in self.model.items if i.path in paths]
        at = next((i for i in self.shown_items() if i.path == cur), None)
        if at is not None:
            self._reselect(at)
        if len(items) > 1:
            self.select_items(items)
        if scroll is not None:
            self.view.verticalScrollBar().setValue(scroll)

    # ------------------------------------------------------------ xoá, lưu thành
    def delete_photos(self):
        """Ctrl+Delete: chuyển ảnh đang chọn vào Thùng rác sau khi hỏi."""
        self.delete_items(self.picked(), "Xoá ảnh đang chọn", f"Bạn đang chọn {len(self.picked())} ảnh", "đang chọn")

    def save_as(self):
        """Ctrl+S: lưu ảnh đang chọn thành file mới theo thiết lập xuất lần trước. Một ảnh: đặt tên; nhiều ảnh: chọn thư mục."""
        items = self.picked() or [i for i in [self.current_item()] if i]
        if not items:
            return
        es = dict(self.export_settings())
        ext = {"jpg": "JPEG (*.jpg)", "png": "PNG (*.png)", "tif": "TIFF (*.tif)", "webp": "WebP (*.webp)", "avif": "AVIF (*.avif)"}
        start = self.cfg["app"].get("save_dir") or self.default_export_dir()
        if len(items) == 1:
            fmt = es.get("format", "jpg")
            order = [ext[fmt]] + [t for k, t in ext.items() if k != fmt]
            stem = os.path.splitext(os.path.basename(items[0].path))[0]
            p, flt = QFileDialog.getSaveFileName(self, "Lưu ảnh thành", os.path.join(start, stem + os.path.splitext(order[0][:-1])[1]), ";;".join(order))
            if not p:
                return
            folder, name = os.path.split(os.path.normpath(p))
            stem, given = os.path.splitext(name)
            fmt = next((k for k in ext if given.lower() in ("." + k, ".jpeg" if k == "jpg" else "", ".tiff" if k == "tif" else "") and given),
                       next((k for k, t in ext.items() if t == flt), fmt))
            es.update(format=fmt, rename_on=True, rename="custom", custom=stem, existing="overwrite")     # hộp lưu đã hỏi ghi đè
        else:
            folder = QFileDialog.getExistingDirectory(self, f"Lưu {len(items)} ảnh vào thư mục", start)
            if not folder:
                return
        es.update(location="folder", folder=os.path.normpath(folder), subfolder_on=False)
        self.cfg["app"]["save_dir"] = es["folder"]
        self.save_cfg()
        self.export_items(items, force=True, es=es)

    # ------------------------------------------------------------ trình chiếu, in
    def slide_show(self):
        """Ctrl+Alt+L."""
        items = self.picked() if len(self.selected_items()) > 1 else self.shown_items()
        if not items:
            return
        from autoedit.ui.culling.slideshow import SlideShow
        old = self.__dict__.get("show_win")
        if old is not None:
            old.close()
        self.show_win = SlideShow(self, items, self.current_item(), follow=len(self.selected_items()) <= 1)
        self.show_win.start()

    def print_photos(self):
        """Ctrl+P."""
        items = self.picked() or [i for i in [self.current_item()] if i]
        if not items:
            QMessageBox.information(self, "In ảnh", "Hãy chọn ảnh cần in trước.")
            return
        from autoedit.ui.culling.print_dialog import PrintDialog
        PrintDialog(self, items).exec()

    def print_setup(self):
        """Ctrl+Shift+P."""
        from autoedit.ui.culling.print_dialog import page_setup
        page_setup(self)

    # ------------------------------------------------------------ thư mục gần đây, hay dùng
    def fill_folders(self, menu, key):
        """Menu con "Mở gần đây" / "Thư mục hay dùng", đánh số 1-9 như Photo Mechanic."""
        menu.clear()
        now = self.catalog.folder if self.catalog else ""
        rec = [f for f in self.cfg["app"].get(key, []) if os.path.isdir(f)]
        if key == "favorites" and now:
            on = now in rec
            menu.addAction("Bỏ thư mục này khỏi danh sách" if on else "Nhớ thư mục đang mở").triggered.connect(lambda: self.toggle_favorite(now))
            menu.addSeparator()
        for n, f in enumerate(rec, 1):
            head, tail = os.path.split(f)
            short = f if len(f) < 60 else os.path.join(os.path.splitdrive(f)[0] + os.sep, "...", os.path.basename(head), tail)
            a = menu.addAction((f"&{n}  " if n < 10 else "    ") + short.replace("&", "&&"))
            a.setToolTip(f)
            a.triggered.connect(lambda _=False, f=f: self.open_or_ingest(f))
        if not rec:
            menu.addAction("(chưa có)").setEnabled(False)
        elif key == "recent":
            menu.addSeparator()
            menu.addAction("Xoá danh sách này").triggered.connect(lambda: (self.cfg["app"].update(recent=[]), self.save_cfg()))

    def remember_folder(self, folder):
        a = self.cfg["app"]
        a["recent"] = [folder] + [f for f in a.get("recent", []) if f != folder][:8]

    def toggle_favorite(self, folder):
        fav = self.cfg["app"].setdefault("favorites", [])
        fav.remove(folder) if folder in fav else fav.append(folder)
        self.save_cfg()
