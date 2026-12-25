"""Quick Collection, bộ sưu tập đã lưu, bật / tắt bộ lọc và chọn ảnh theo điều kiện (như menu File, Edit của Lightroom Classic).

Bộ sưu tập chỉ là dấu ghi trong Catalog của thư mục (extra["quick"], extra["cols"]): không chép, không chuyển file."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QItemSelection, QItemSelectionModel
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from autoedit.library import exporter, moments
from autoedit.ui.common.widgets import ItemRole

FIXED = "quick"            # mục cuối cùng có sẵn trong ô "Hiện"; sau nó là các bộ sưu tập


class CollectMixin:
    # ------------------------------------------------------------ Quick Collection
    def quick_items(self):
        return [i for i in self.model.items if i.extra.get("quick")] if self.catalog else []

    def _collect_changed(self, items, note):
        self.catalog.dirty = True
        for it in items:
            self.model.changed(it.path)
        self.fill_collections()
        if self.proxy.show == "quick" or self.proxy.show.startswith("col:"):
            self.proxy.invalidate()
        self.statusBar().showMessage(note, 5000)

    def toggle_quick(self):
        """B: đưa ảnh đang chọn vào Quick Collection; mọi ảnh đã ở trong đó rồi thì bỏ ra."""
        items = self.selected_items()
        if not items:
            return
        on = not all(i.extra.get("quick") for i in items)
        for it in items:
            it.extra.update(quick=True) if on else it.extra.pop("quick", None)
        self._collect_changed(items, f"Quick Collection: {'thêm' if on else 'bỏ'} {len(items)} ảnh, đang có {len(self.quick_items())} ảnh")

    def show_quick(self):
        """Ctrl+B: chỉ hiện Quick Collection; bấm lần nữa thì hiện lại mọi ảnh."""
        if self.c_show.currentData() != "quick" and not self.quick_items():
            self.statusBar().showMessage("Quick Collection đang trống: chọn ảnh rồi bấm B để đưa vào", 5000)
            return
        self._show_only("all" if self.c_show.currentData() == "quick" else "quick")

    def clear_quick(self):
        items = self.quick_items()
        for it in items:
            it.extra.pop("quick", None)
        if items:
            if self.c_show.currentData() == "quick":
                self._show_only("all")
            self._collect_changed(items, f"Đã bỏ {len(items)} ảnh khỏi Quick Collection (ảnh và chỉnh sửa giữ nguyên)")

    def save_quick(self):
        items = self.quick_items()
        if not items:
            self.show_quick()
            return
        name, ok = QInputDialog.getText(self, "Lưu Quick Collection", f"Tên bộ sưu tập cho {len(items)} ảnh:", QLineEdit.Normal, "")
        if ok and name.strip():
            self.add_to_collection(name.strip(), items)
            if QMessageBox.question(self, "Quick Collection", "Đã lưu. Bỏ hết ảnh khỏi Quick Collection để gom bộ mới?") == QMessageBox.Yes:
                self.clear_quick()

    # ------------------------------------------------------------ bộ sưu tập
    def collections(self):
        """{tên: số ảnh}"""
        return dict(sorted(Counter(n for i in (self.model.items if self.catalog else ()) for n in i.extra.get("cols", ())).items()))

    def add_to_collection(self, name, items):
        for it in items:
            cols = it.extra.setdefault("cols", [])
            if name not in cols:
                cols.append(name)
        self._collect_changed(items, f"Bộ sưu tập “{name}”: {self.collections().get(name, 0)} ảnh")

    def show_collection(self, name):
        self._show_only("all" if self.c_show.currentData() == "col:" + name else "col:" + name)

    def drop_collection(self, name):
        items = [i for i in self.model.items if name in i.extra.get("cols", ())]
        if QMessageBox.question(self, "Bộ sưu tập", f"Xoá bộ sưu tập “{name}” ({len(items)} ảnh)?\nẢnh và chỉnh sửa giữ nguyên.") != QMessageBox.Yes:
            return
        if self.c_show.currentData() == "col:" + name:
            self._show_only("all")
        for it in items:
            it.extra["cols"].remove(name)
            if not it.extra["cols"]:
                del it.extra["cols"]
        self._collect_changed(items, f"Đã xoá bộ sưu tập “{name}”")

    def _show_only(self, key):
        self.c_show.setCurrentIndex(max(0, self.c_show.findData(key)))
        self._reselect(self.current_item())

    def show_moment(self, key):
        """Chỉ hiện ảnh thuộc một loại khoảnh khắc trên lưới; bấm lần nữa thì hiện lại tất cả."""
        self.fill_collections()
        self._show_only("all" if self.c_show.currentData() == "mm:" + key else "mm:" + key)

    def fill_collections(self):
        """Các loại khoảnh khắc AI đã nhận ra và các bộ sưu tập của thư mục đang mở nằm cuối ô "Hiện" của lưới."""
        c, now = self.c_show, self.c_show.currentData()
        first = c.findData(FIXED) + 1
        seen = moments.counts(i.analysis for i in (self.model.items if self.catalog else ()))
        old, new = [c.itemData(i) for i in range(first, c.count())], [(f"Khoảnh khắc: {moments.NAMES[k].lower()}", "mm:" + k) for k in moments.KEYS if seen[k]]
        new += [(f"Bộ sưu tập: {n}", "col:" + n) for n in self.collections()]
        if old == [key for _text, key in new]:
            return
        c.blockSignals(True)
        while c.count() > first:
            c.removeItem(first)
        for text, key in new:
            c.addItem(text, key)
        i = c.findData(now)
        c.setCurrentIndex(max(0, i))
        c.blockSignals(False)
        if i < 0:                                   # bộ đang xem không còn
            self._grid_filter(show="all")

    # ------------------------------------------------------------ bộ lọc
    def filters_on(self):
        return not self.proxy.off

    def toggle_filters(self):
        """Ctrl+L: tạm tắt mọi bộ lọc rồi bật lại như cũ."""
        self.proxy.set_filter(off=not self.proxy.off)
        for w in (self.rc_filter, self.c_show):
            w.setEnabled(not self.proxy.off)
        self._reselect(self.current_item())
        self.statusBar().showMessage("Đã tạm tắt bộ lọc ảnh. Ctrl+L để bật lại" if self.proxy.off else "Đã bật lại bộ lọc ảnh", 5000)

    def clear_filters(self):
        if self.proxy.off:
            self.toggle_filters()
        rc = self.rc_filter
        for chip in rc.stars + rc.flags + rc.cols:
            chip.setChecked(False)
        self.c_show.setCurrentIndex(0)
        self.e_search.clear()

    # ------------------------------------------------------------ chọn ảnh, xuất theo preset
    def select_where(self, test):
        sel, n = QItemSelection(), 0
        for r in range(self.proxy.rowCount()):
            idx = self.proxy.index(r, 0)
            if test(idx.data(ItemRole)):
                sel.select(idx, idx)
                n += 1
        if n:
            sm = self.view.selectionModel()
            sm.setCurrentIndex(sel.indexes()[0], QItemSelectionModel.NoUpdate)
            sm.select(sel, QItemSelectionModel.ClearAndSelect)
        self.statusBar().showMessage(f"Đã chọn {n} ảnh" if n else "Không có ảnh nào khớp, giữ nguyên vùng chọn", 4000)

    def export_preset(self, name, builtin):
        """Xuất ngay ảnh đang chọn theo một preset của tab Export."""
        items, tab = self.selected_items(), self.export_tab.ensure()
        es = tab.preset_settings({"builtin": builtin, "name": name,
                                  "es": (exporter.BUILTIN_PRESETS if builtin else self.cfg.get("export_presets") or {})[name]})
        bad = tab.form.problem(es) if items else "Chưa chọn ảnh nào."
        if bad:
            QMessageBox.warning(self, "Xuất theo preset", f"{name}: {bad}")
            return
        self.export_queue([(items, es)])
        self.log(f"Xuất {len(items)} ảnh theo preset '{name}'")
