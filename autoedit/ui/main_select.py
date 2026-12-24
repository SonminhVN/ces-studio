"""Chọn ảnh, gắn Tag / Loại / sao / nhãn màu và chuyển ảnh trong lưới."""
from __future__ import annotations

from PySide6.QtCore import QItemSelection, QItemSelectionModel

from autoedit.ui.common.widgets import ItemRole
from autoedit.ui.develop.glide import glide


class SelectMixin:
    """Trộn vào MainWindow. Mọi thay đổi đi qua _touch() để lưới vẽ lại và catalog được lưu."""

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
            self.sdn.fill(items)                   # khung crop đổi: phục hồi nét lại nếu ảnh đang bật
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
        if val and self.k_ontag.isChecked():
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
        glide().settle()                    # đang chỉnh thanh bằng phím: chốt vào ảnh cũ trước khi đổi ảnh
        cur = self.view.currentIndex()
        n = self.proxy.rowCount()
        if n == 0:
            return
        r = 0 if not cur.isValid() else min(max(cur.row() + step, 0), n - 1)
        idx = self.proxy.index(r, 0)
        self.view.selectionModel().setCurrentIndex(idx, QItemSelectionModel.ClearAndSelect)
        self.view.scrollTo(idx)

    def set_auto_advance(self, on):
        self.cfg["app"]["auto_advance"] = bool(on)
        for w in (getattr(self, "act_adv", None), getattr(self.big, "k_adv", None) if self.big else None):
            if w is not None and w.isChecked() != bool(on):
                w.setChecked(bool(on))

    def _advance(self, items):
        if self.cfg["app"].get("auto_advance") and len(items) == 1:
            self.move_current(1)
