"""Khối Auto trắng da trong panel Color Mixer (engine/skintone.py). Trộn vào DevelopTab.

Vùng da do MaskService tìm ở luồng nền; khối này chỉ ghi thiết lập và báo đang tới đâu. Nút và các thanh áp cho mọi ảnh đang chọn
vì mỗi ảnh được đo riêng."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from autoedit.engine import automask, develop as dv, skintone
from autoedit.ui.common.icons import icon
from autoedit.ui.culling.quick_develop import is_bright
from autoedit.ui.develop.smartdn_ui import BTN_CSS
from autoedit.ui.develop.widgets import GRADIENTS, grad, muted_label

ROWS = (("skin_amt", "Mức", 0, None, "Hoà ảnh gốc với da đã chỉnh: 0 = tắt, 100 = trọn vẹn"),
        ("skin_light", "Sáng", -100, None, "Da sáng hơn hoặc tối hơn mức app chọn"),
        ("skin_pink", "Hồng", -100, grad("#d9b45f", "#e58fa0"), "Trái: ngả vàng · phải: ngả hồng"),
        ("skin_sat", "Đậm", -100, grad(*GRADIENTS["saturation"]), "Màu da nhạt đi hoặc đậm lên"))


class SkinMixin:
    def _build_skin_box(self, p):
        p.caption("Da người")
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        self.b_skin = QPushButton(icon("spark", 16, "#bcd8ff"), "Auto trắng da")
        self.b_skin.setObjectName("smartDenoise")
        self.b_skin.setCheckable(True)
        self.b_skin.setStyleSheet(BTN_CSS)
        self.b_skin.setToolTip("AI tìm da của từng người, kéo màu da về đúng đường skin tone trên vectorscope,\n"
                               "rồi chỉnh độ đậm và độ sáng thành da trắng hồng. Màu xung quanh và ánh sáng giữ nguyên.\n"
                               "Chọn nhiều ảnh thì áp cho cả loạt, mỗi ảnh đo riêng. Bấm lần nữa để tắt.")
        self.b_skin.clicked.connect(self.auto_skin)
        h.addWidget(self.b_skin, 1)
        self.seg_skin = self._seg([(k, v[0]) for k, v in skintone.LOOKS.items()], lambda k: self.set_value("skin_look", k))
        h.addWidget(self.seg_skin)
        p.add_layout(h)
        self.l_skin = muted_label("")
        self.l_skin.setContentsMargins(8, 0, 8, 0)
        p.add(self.l_skin)
        self.skin_rows = QWidget()
        v = QVBoxLayout(self.skin_rows)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        for key, label, lo, groove, tip in ROWS:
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
        text, region = "", automask.find(it.path, "skin") if on else None
        if on and dv.get(e, "bw"):
            text = "Ảnh đang ở chế độ đen trắng nên không chỉnh màu da."
        elif on and region is None:
            text = "Không tìm được người trong ảnh này." if it.path in svc.failed else "AI đang tìm da…"
        elif on and region.max() < 128:
            text = "Không thấy da người trong ảnh này, ảnh giữ nguyên."
        self.l_skin.setText(text)
        self.l_skin.setVisible(bool(text))
