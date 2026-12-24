"""Khối Auto trắng da trong panel Color Mixer (engine/skintone.py). Trộn vào DevelopTab.

Vùng da do MaskService tìm ở luồng nền; khối này chỉ ghi thiết lập và báo đang tới đâu. Nút và các thanh áp cho mọi ảnh đang chọn
vì mỗi ảnh được đo riêng."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from autoedit.engine import develop as dv, skintone
from autoedit.ui.culling.quick_develop import is_bright
from autoedit.ui.develop import skin_box
from autoedit.ui.develop.widgets import muted_label


class SkinMixin:
    def _build_skin_box(self, p):
        p.caption("Da người")
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        self.b_skin = skin_box.button()
        self.b_skin.clicked.connect(self.auto_skin)
        h.addWidget(self.b_skin, 1)
        self.seg_skin = self._seg(skin_box.looks(), lambda k: self.set_value("skin_look", k))
        h.addWidget(self.seg_skin)
        p.add_layout(h)
        self.l_skin = muted_label("")
        self.l_skin.setContentsMargins(8, 0, 8, 0)
        p.add(self.l_skin)
        self.skin_rows = QWidget()
        v = QVBoxLayout(self.skin_rows)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        for key, label, lo, groove, tip in skin_box.ROWS:
            r = self._make_row(key, label, lo, 100, groove=groove)
            r.setToolTip(tip)
            v.addWidget(r)
        p.add(self.skin_rows)

    def auto_skin(self):
        """Bật cho mọi ảnh đang chọn; ảnh đang xem đã bật thì tắt."""
        items = self.smart_targets()
        if not items:
            self._skin_ui()
            return
        on = not dv.get(self.item.edit, "skin_amt") > 0
        look = self.main.cfg.get("develop_ui", {}).get("skin_look", "natural")
        for it in items:
            e = {**(it.edit or {}), **({"skin_amt": skintone.LEVEL, "skin_look": look} if on else {"skin_amt": 0.0})}
            if on and "mixer" in (e.get("off") or []):              # panel đang tắt: bật lại để thấy kết quả
                e["off"] = [g for g in e["off"] if g != "mixer"]
            self._ensure_history(it)
            it.edit = dv.clean(e)
        self._load_controls()
        self._commit(items, "Auto trắng da" if on else "Tắt Auto trắng da")

    def _skin_ui(self):
        """Đưa trạng thái của ảnh đang xem lên khối."""
        if "b_skin" not in self.__dict__:                           # tab Retouch không có panel Color Mixer
            return
        it, svc = self.item, self.main.masks
        e = it.edit if it else {}
        on = dv.get(e, "skin_amt") > 0
        self.b_skin.setChecked(on)
        self.b_bright.setChecked(is_bright(e))
        self._seg_set(self.seg_skin, dv.get(e, "skin_look"))
        self.seg_skin.setVisible(on)
        self.skin_rows.setVisible(on)
        text = skin_box.describe(it, svc)
        self.l_skin.setText(text)
        self.l_skin.setVisible(bool(text))
