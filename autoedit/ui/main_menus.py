"""Thanh menu và phím tắt của cửa sổ chính. Menu riêng của Develop ở develop/menus.py, phím của Develop ở develop/keys.py."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QToolButton

from autoedit import APP_NAME
from autoedit.library import access
from autoedit.library.catalog import COLOR_NAMES
from autoedit.ui import tabs
from autoedit.ui.develop.menus import DevMenus


def item(menu, text, fn, shortcut=None, checkable=False, checked=False):
    """Thêm một mục vào menu và nối nó với fn."""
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


class MenusMixin:
    """Trộn vào MainWindow."""

    def _build_menus(self):
        """Menu kiểu Photo Mechanic. Phím đã có QShortcut riêng chỉ ghi chú sau dấu tab để không trùng."""
        mb = self.menuBar()
        A = self.acts

        self._menu_file(mb, A)
        self._menu_edit(mb, A)
        self._menu_image(mb, A)
        self._menu_view(mb, A)
        self._menu_tools(mb, A)
        self._menu_help(mb, A)
        b = QToolButton()
        b.setDefaultAction(self.act_pane)
        b.setText("Preview")
        b.setToolTip("Hiện / ẩn ô preview bên phải (P)")
        self.pm_bar.addWidget(b)
        self.set_preview_pane(self.act_pane.isChecked())
        self.main_menus = mb.actions()              # ở Develop thay bằng bộ menu riêng kiểu LrC
        self.dev_menus = DevMenus(self)

    def _menu_file(self, mb, A):
        """File: mở, nhập, đổi tên, xoá, xuất, in."""
        m = mb.addMenu("&File")
        m.addAction(A["open"])
        for text, key in (("Mở gần đây", "recent"), ("Thư mục hay dùng", "favorites")):
            sm = m.addMenu(text)
            sm.setToolTipsVisible(True)
            sm.aboutToShow.connect(lambda sm=sm, key=key: self.fill_folders(sm, key))
        for k in ("close", None, "ingest", "ingest_sel", "live", "cam_ftp", "ftp_get", "ftp_live", "slides", None, "rename", "copyto", "rename_undo",
                  "del_sel", "del_rej", "save_as", "edit_ext", None, "ftp_up", "export", "export_prev", "export_tag", None, "lr_import", "lr_read", None,
                  "page_setup", "print", None, "quit"):
            m.addAction(A[k]) if k else m.addSeparator()

    def _menu_edit(self, mb, A):
        """Edit: chọn ảnh, copy / sync thiết lập."""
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
        item(m, "Đồng bộ màu theo ảnh đang xem (bù từng góc máy)\tCtrl+Alt+M", et.color_sync)
        m.addSeparator()
        m.addAction(A["settings"])

    def _menu_image(self, mb, A):
        """Image: ghép ảnh, stack, đánh dấu, caption, crop."""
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
        item(m, "Xoá crop", self.clear_crop)
        m.addSeparator()
        item(m, "Xem bản đã chỉnh\tE", lambda: self.b_edit.toggle())
        m.addSeparator()
        self.act_adv = item(m, "Tự sang ảnh kế sau khi Tag / Loại / chấm sao", self.set_auto_advance, checkable=True,
                            checked=bool(self.cfg["app"].get("auto_advance")))

    def _menu_view(self, mb, A):
        """View: đổi tab, ô preview, cỡ ô ảnh."""
        m = mb.addMenu("&View")
        for k in tabs.SHOWN:
            item(m, f"{tabs.NAMES[k]}\t{tabs.label_key(k)}", lambda k=k: self.go(k))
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

    def _menu_tools(self, mb, A):
        """Tools: deflicker, lọc, màu, FTP, cài đặt."""
        m = mb.addMenu("&Tools")
        item(m, "Smart Deflicker: dò nháy đèn mọi ảnh trong thư mục", self.flicker_scan)
        for k in ("cull", "eyes", "preset", "camcal"):
            m.addAction(A[k])
        m.addSeparator()
        m.addAction(A["ftp_set"])
        m.addAction(A["settings"])

    def _menu_help(self, mb, A):
        """Help: Learn, hướng dẫn, sách, phím tắt."""
        m = mb.addMenu("&Help")
        m.addAction(A["helper"])
        item(m, "Learn: học từng công cụ trên ảnh demo...", lambda: self.start_learn())
        item(m, "Hướng dẫn nhanh cho module đang mở", lambda: self.start_tour())
        item(m, "Hiện lại hướng dẫn cho người mới (mọi module)", self.reset_tours)
        m.addSeparator()
        m.addAction(A["help"])
        item(m, "Phím tắt", self.show_keys)
        if access.needed():
            item(m, "Tài khoản...", self.show_account)
        item(m, f"Giới thiệu {APP_NAME}...", self.show_about)

    def _shortcuts(self, host=None):
        """Gắn mọi phím tắt của Culling cho cửa sổ `host` (cửa sổ chính, và cửa sổ xem lớn)."""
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
        for k in tabs.SHOWN:
            sc(tabs.shortcut(k), lambda k=k: self.go(k))
        sc("\\", lambda: (rt() if self.in_retouch() else et).b_before.toggle() if self.in_edit() or self.in_retouch() else None)
        sc("W", lambda: et.b_pick.toggle() if self.in_edit() else None)
        sc("V", lambda: (et.b_bw.toggle(), et.set_value("bw", et.b_bw.isChecked())) if self.in_edit() else None)
        sc("Ctrl+Shift+C", et.copy_settings)
        sc("Ctrl+Shift+V", et.paste_settings)
        sc("Ctrl+Shift+S", lambda: et.sync(dialog=True))
        sc("Ctrl+Alt+S", et.quick_sync)
        sc("Ctrl+Alt+M", et.color_sync)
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
        sc("Ctrl+E", self.open_in_edit)          # như "Edit in Photoshop" của LrC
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
