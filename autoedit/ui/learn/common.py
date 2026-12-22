"""Đồ dùng chung của các bài học: chọn ảnh demo, mở panel, dựng bước có thanh trượt."""
from __future__ import annotations

from PySide6.QtWidgets import QAbstractButton

from autoedit.ui.common.tours import _expand, _panel, _qbox, _qsec
from autoedit.ui.common.widgets import ItemRole
from autoedit.ui.learn.demo import NAMES
from autoedit.ui.learn.player import slide

__all__ = ["shot", "seg", "opener", "sliders", "quick", "slide", "expand", "panel", "by_text"]
expand, panel, quick, quick_box = _expand, _panel, _qsec, _qbox


def shot(m, key, keep=False):
    """Mở ảnh demo `key` ở mọi tab. keep=False: bỏ các chỉnh sửa còn lại từ bước trước."""
    for r in range(m.proxy.rowCount()):
        ix = m.proxy.index(r, 0)
        it = ix.data(ItemRole)
        if it.name != NAMES[key] + ".jpg":
            continue
        dirty = not keep and (it.edit or it.crop)
        if dirty:
            it.edit, it.crop = {}, None
            it.extra.pop("hist", None)                      # History cũng về từ đầu
        if m.current_item() is not it or len(m.selected_items()) != 1:
            m.view.setCurrentIndex(ix)
        for t in (m.develop_tab, m.retouch_tab.tab):
            if dirty and t is not None and t.item is it:
                t.load_item(it)
        return it
    return None


def seg(w, key):
    """Bấm một nút trong dãy nút chọn một của Develop."""
    for b in w.grp.buttons():
        if b.property("key") == key and not b.isChecked():
            b.click()


def by_text(parent, text):
    """Nút có chữ `text` nằm trong parent."""
    return next((b for b in parent.findChildren(QAbstractButton) if b.text().replace("&&", "&").strip() == text), None)


def opener(tab, title, before=None):
    """Hàm chuẩn bị: mở panel `title` của tab, rồi chạy before (chọn ảnh, bật dãy nút...)."""
    def fn():
        if before:
            before()
        expand(panel(tab().panels, title))
    return fn


def sliders(tab, rows):
    """[(tên, lời, khoá, hi, lo)] -> items có thanh kéo tự chạy."""
    return [(name, text, lambda k=key: tab().rows[k], slide(tab, key, hi, lo)) for name, text, key, hi, lo in rows]
