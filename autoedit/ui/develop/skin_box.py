"""Khối Da người của Quick Develop (Culling, cửa sổ xem lớn): hiện ra khi da đang được làm trắng (FULL AUTO, Auto trắng da), cùng các thanh với khối trong
panel Color Mixer của Develop (skin_ui.py). Các thanh và câu báo của hai khối lấy chung ở đây."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from autoedit.engine import automask, develop as dv, skintone
from autoedit.ui.common.icons import icon
from autoedit.ui.develop.panels import PanelsMixin
from autoedit.ui.develop.smartdn_ui import BTN_CSS
from autoedit.ui.develop.widgets import GRADIENTS, SliderRow, grad, muted_label

ROWS = (("skin_amt", "Mức", 0, None, "Hoà ảnh gốc với da đã chỉnh: 0 = tắt, 100 = trọn vẹn"),
        ("skin_light", "Sáng", -100, None, "Da sáng hơn hoặc tối hơn mức app chọn"),
        ("skin_pink", "Hồng", -100, grad("#d9b45f", "#e58fa0"), "Trái: ngả vàng · phải: ngả hồng"),
        ("skin_sat", "Đậm", -100, grad(*GRADIENTS["saturation"]), "Màu da nhạt đi hoặc đậm lên"))
TIP = ("AI tìm da của từng người, kéo màu da về đúng đường skin tone trên vectorscope,\n"
       "rồi chỉnh độ đậm và độ sáng thành da trắng hồng. Màu xung quanh và ánh sáng giữ nguyên.\n"
       "Chọn nhiều ảnh thì áp cho cả loạt, mỗi ảnh đo riêng. Bấm lần nữa để tắt.")


def looks():
    return [(k, v[0]) for k, v in skintone.LOOKS.items()]


def button():
    b = QPushButton(icon("spark", 16, "#bcd8ff"), "Auto trắng da")
    b.setObjectName("smartDenoise")
    b.setCheckable(True)
    b.setStyleSheet(BTN_CSS)
    b.setToolTip(TIP)
    return b


def describe(it, svc):
    """Câu báo dưới nút, "" = không có gì phải báo. svc: MaskService."""
    e = it.edit if it else {}
    if dv.get(e, "skin_amt") <= 0:
        return ""
    if dv.get(e, "bw"):
        return "Ảnh đang ở chế độ đen trắng nên không chỉnh màu da."
    region = automask.find(it.path, "skin")
    if region is None:
        return "Không tìm được người trong ảnh này." if it.path in svc.failed else "AI đang tìm da…"
    return "Không thấy da người trong ảnh này, ảnh giữ nguyên." if region.max() < 128 else ""


class SkinBox(QWidget):
    """items(): các ảnh nhận thiết lập. ref(): ảnh mẫu, các thanh hiện số của ảnh này. write(items, updates, label, dragging): như SmartBox."""

    def __init__(self, main, items, ref, write, label_w=88):
        super().__init__()
        self.main, self.items, self.ref, self.write = main, items, ref, write
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.body = QWidget()                       # ẩn khi ảnh chưa bật; bản thân khối vẫn "hiện" để được cập nhật
        outer.addWidget(self.body)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(3)
        cap = QLabel("Da người")
        cap.setObjectName("qdSub")
        lay.addWidget(cap)
        self.b_skin = button()
        self.b_skin.clicked.connect(lambda: self._write({"skin_amt": 0.0}, "Tắt Auto trắng da"))         # khối chỉ hiện khi đang bật
        lay.addWidget(self.b_skin)
        self.seg = PanelsMixin._seg(self, looks(), self._look)
        lay.addWidget(self.seg)
        self.note = muted_label("")
        self.note.setContentsMargins(8, 0, 8, 0)
        lay.addWidget(self.note)
        self.rows = {}
        for key, label, lo, groove, tip in ROWS:
            r = self.rows[key] = SliderRow(key, label, lo, 100, groove=groove, label_w=label_w)
            r.setToolTip(tip)
            r.changed.connect(self._slide)
            lay.addWidget(r)
        self.body.hide()
        main.__dict__.setdefault("_smart_boxes", []).append(self)

    def _write(self, updates, label, dragging=False):
        self.write(self.items(), updates, label, dragging)
        if not dragging:
            self.refresh()

    def _look(self, key):
        self.main.cfg.setdefault("develop_ui", {})["skin_look"] = key            # lần sau bấm Auto trắng da ở Develop là dùng kiểu này
        self._write({"skin_look": key}, f"Da: {skintone.LOOKS[key][0]}")

    def _slide(self, key, value, dragging=False):
        self._write({key: value}, f"Da: {self.rows[key].lab.text()} {value:g}", dragging)

    def refresh(self):
        it = self.ref()
        e = (it.edit if it else None) or {}
        on = dv.get(e, "skin_amt") > 0
        self.body.setVisible(on)
        if not on:
            return
        n = len(self.items())
        self.b_skin.setText("Auto trắng da" + (f"  ·  {n} ảnh" if n > 1 else ""))
        self.b_skin.setChecked(True)
        PanelsMixin._seg_set(self.seg, dv.get(e, "skin_look"))
        for k, r in self.rows.items():
            if not r.sl.isSliderDown() and not r.ed.hasFocus():
                r.set_value(dv.get(e, k))
        text = describe(it, self.main.masks)
        self.note.setText(text)
        self.note.setVisible(bool(text))
