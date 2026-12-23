"""Nắn dáng trong giao diện: trang thứ hai của ngăn Masking (bóp mặt, chỉnh form người, cọ nắn tay). Phép nắn: engine/bodyshape.py.

Mỗi thanh gắn với một khoá sh_*. Chọn "Mọi người" thì ghi thẳng khoá đó; chọn một người thì ghi mức riêng của người ấy vào shape_who.
Nét cọ ghi vào shape_push. Nhận dáng người chạy ở hàng đợi AI chung với Masking (MaskService trong mask_ui.py)."""
from __future__ import annotations

import copy

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from autoedit.engine import bodyshape, develop as dv, devlocal as dl
from autoedit.ui.develop.widgets import flat_button, muted_label, SliderRow

BRUSHES = (("push", "Đẩy", "Kéo ảnh theo tay: thu cằm, thon tay, chỉnh nếp áo"),
           ("shrink", "Thu nhỏ", "Tô lên chỗ cần nhỏ lại"),
           ("grow", "Phồng to", "Tô lên chỗ cần đầy hơn"),
           ("restore", "Khôi phục", "Tô để trả lại như trước khi nắn tay"))
SHAPE_KEYS = tuple("sh_" + k for k in bodyshape.SLIDERS) + ("shape_who", "shape_push")


class ShapeMixin:
    """Trộn vào DevelopTab: trang Nắn dáng của ngăn Masking."""

    # ------------------------------------------------------------ dựng trang
    def _mask_head(self, here):
        """Hàng đầu của cả hai trang trong ngăn Masking: Mask | Nắn dáng."""
        head = QWidget()
        head.setObjectName("maskHead")
        head.setAttribute(Qt.WA_StyledBackground, True)
        head.setStyleSheet("#maskHead{background:#2f2f2f}"
                           "#maskHead QPushButton{background:transparent;border:0;border-bottom:2px solid transparent;border-radius:0;"
                           "color:#9a9a9a;font-weight:bold;padding:7px 0 5px}"
                           "#maskHead QPushButton:hover{color:#dcdcdc}"
                           "#maskHead QPushButton:checked{color:#ffffff;border-bottom-color:#2f80ed}")
        h = QHBoxLayout(head)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        for k, name, tip in (("mask", "Mask", "Chọn vùng rồi chỉnh màu, ánh sáng riêng cho vùng đó"),
                             ("shape", "Nắn dáng", "Bóp mặt, chỉnh form người, nắn tay từng chỗ")):
            b = self._btn(name, None, tip)
            b.setCheckable(True)
            b.setChecked(k == here)
            b.clicked.connect(lambda _on, k=k, b=b: (b.setChecked(k == here), self.set_tool(k)))      # nút của mỗi trang đứng yên, chỉ đổi trang
            h.addWidget(b, 1)
        return head

    def _shape_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(4)
        v.addWidget(self._mask_head("shape"))
        self.shape_info = muted_label("")
        self.shape_info.setContentsMargins(8, 0, 8, 0)
        v.addWidget(self.shape_info)
        self.who_box = QWidget()                        # nút chọn người: chỉ hiện khi ảnh có từ hai người
        self.who_lay = QHBoxLayout(self.who_box)
        self.who_lay.setContentsMargins(6, 0, 6, 0)
        self.who_lay.setSpacing(3)
        self.who_btns = []
        v.addWidget(self.who_box)
        self.shape_rows = {}
        group = None
        for k, (name, title, _most) in bodyshape.SLIDERS.items():
            if title != group:
                group = title
                v.addWidget(self._mask_cap(title))
            r = self.shape_rows[k] = self.rows["sh_" + k] = SliderRow("sh_" + k, name, -100, 100)
            r.changed.connect(self._shape_value)
            v.addWidget(r)
        v.addWidget(self._mask_cap("Nắn tay"))
        h = self._mask_line()
        self.push_btns = {}
        for k, name, tip in BRUSHES:
            b = self.push_btns[k] = self._btn(name, lambda on, k=k: self._shape_brush(k if on else None), tip)
            b.setCheckable(True)
            h.addWidget(b)
        v.addLayout(h)
        self.push_rows = {}
        for k, name, lo, hi, dflt in (("size", "Size", .5, 30, 6.0), ("power", "Độ mạnh", 1, 100, 50)):
            r = self.push_rows[k] = SliderRow("push_" + k, name, lo, hi, .1 if k == "size" else 1, int(k == "size"), default=dflt)
            r.set_value(dflt)
            r.changed.connect(lambda *_: self._push_changed())
            v.addWidget(r)
        h = self._mask_line()
        self.b_push_undo = self._btn("Bỏ nét cuối", lambda: self._drop_push(1), "Bỏ nét nắn tay vừa vẽ")
        self.b_push_clear = self._btn("Xoá hết nét", lambda: self._drop_push(None), "Bỏ mọi nét nắn tay, các thanh giữ nguyên")
        self.b_peek = self._btn("Giữ để so sánh", None, "Nhấn giữ để thấy ảnh lúc chưa nắn, thả ra để quay lại")
        self.b_peek.pressed.connect(lambda: self._shape_peek(True))
        self.b_peek.released.connect(lambda: self._shape_peek(False))
        for b in (self.b_push_undo, self.b_push_clear, self.b_peek):
            h.addWidget(b)
        v.addLayout(h)
        self.b_shape_reset = self._btn("Bỏ nắn dáng", self._shape_reset, "Đưa mọi người trong ảnh về như cũ, bỏ cả nét nắn tay")
        v.addLayout(self._done_row(self.b_shape_reset))
        return w

    # ------------------------------------------------------------ trạng thái
    def _shape_rec(self):
        """Số đo dáng người của ảnh đang xem, None nếu AI chưa đo xong."""
        return bodyshape.find(self.item.path) if self.item else None

    def _shape_ui(self):
        """Cập nhật trang theo ảnh đang xem: dòng trạng thái, nút chọn người, mức các thanh, thẻ số trên ảnh."""
        it, pv = self.item, self.preview
        if self.tool != "shape" or it is None:
            pv.people = []
            return
        rec, svc = self._shape_rec(), self.main.masks
        if rec is None and it.path not in svc.failed:
            svc.measure(it)
        n = len(rec["people"]) if rec else 0
        if self.shape_sel is not None and self.shape_sel >= n:
            self.shape_sel = None
        if rec is None:
            text = "Không nhận được dáng người trong ảnh này. Vẫn dùng được các cọ Nắn tay." if it.path in svc.failed else "AI đang nhận dáng người…"
        elif not n:
            text = "Không thấy người nào đủ lớn trong ảnh. Vẫn dùng được các cọ Nắn tay."
        elif n == 1:
            text = "Kéo nhẹ tay: khoảng 10 đến 40 là tự nhiên nhất. App cố giữ các đường thẳng ở nền không bị cong."
        else:
            text = f"Có {n} người. Chọn số để chỉnh riêng từng người, hoặc bấm vào số trên ảnh."
        self.shape_info.setText(text)
        self._who_buttons(n)
        for r in self.shape_rows.values():
            r.setEnabled(rec is None or n > 0)
        if self.shape_sel is not None:
            now = bodyshape.values(rec, dv.effective(it.edit))[self.shape_sel]
            for k, r in self.shape_rows.items():
                r.set_value(now[k])
        else:
            for k, r in self.shape_rows.items():
                r.set_value(dv.get(it.edit, "sh_" + k))
        push = bool(dv.get(it.edit, "shape_push"))
        self.b_push_undo.setEnabled(push)
        self.b_push_clear.setEnabled(push)
        self.b_shape_reset.setEnabled(bodyshape.part(it.edit) is not None)
        self.b_peek.setEnabled(bodyshape.part(it.edit) is not None)
        pv.people = [self._head_at(who, rec["size"]) for who in rec["people"]] if n > 1 else []
        pv.person = self.shape_sel
        pv.update()

    def _who_buttons(self, n):
        """Nút "Mọi người", 1, 2, 3... theo thứ tự từ trái qua phải trong ảnh."""
        if len(self.who_btns) != (n + 1 if n > 1 else 0):
            while self.who_lay.count():
                w = self.who_lay.takeAt(0).widget()
                if w is not None:
                    w.deleteLater()
            self.who_btns = []
            for i in range(n + 1) if n > 1 else ():
                b = flat_button("Mọi người" if i == 0 else str(i), tip="Chỉnh cho tất cả" if i == 0 else f"Chỉ chỉnh người số {i} (tính từ trái)")
                b.clicked.connect(lambda _=False, i=i: self.pick_person(i - 1 if i else None))
                self.who_btns.append(b)
                self.who_lay.addWidget(b)
            self.who_lay.addStretch(1)
        for i, b in enumerate(self.who_btns):
            b.setChecked(i == (0 if self.shape_sel is None else self.shape_sel + 1))
        self.who_box.setVisible(n > 1)

    def _head_at(self, who, size):
        """Chỗ đặt thẻ số của một người trên ảnh đang xem: trên đỉnh đầu (toạ độ hình học 0..1)."""
        if who.get("face"):
            brow, chin = np.array(who["face"])[[10, 152]]              # điểm trên trán, điểm dưới cằm của mô hình mặt
            x, y = brow + .3 * (brow - chin)
        else:
            (x, y), box = bodyshape.middle(who), who["box"]
            y = box[1] * size[1]
        return dl.from_source(x / size[0], max(0.0, y / size[1]), size[0] * 1000, size[1] * 1000, dv.effective(self.item.edit))

    def pick_person(self, i):
        """Chỉnh riêng người thứ i (None: mọi người)."""
        self.shape_sel = i
        self._shape_ui()

    # ------------------------------------------------------------ thanh kéo
    def _shape_value(self, key, val, dragging):
        """Kéo một thanh: mức chung thì bỏ mức riêng của thanh đó; đang chọn một người thì chỉ ghi cho người ấy."""
        it, rec = self.item, self._shape_rec()
        if it is None:
            return
        own = [dict(o) for o in dv.get(it.edit, "shape_who") or []]
        if self.shape_sel is None or rec is None:
            own = [o for o in ({k: v for k, v in o.items() if k != key} for o in own) if len(o) > 1]
            it.edit = dv.clean({**(it.edit or {}), "shape_who": own})
            self.set_value(key, val, dragging)
        else:
            i = self.shape_sel
            mine = next((o for o in own if bodyshape.nearest(rec, o["at"]) == i), None)
            if mine is None:
                own.append(mine := {"at": bodyshape.middle(rec["people"][i]).round(4).tolist()})
            mine[key] = val
            self._shape_write({"shape_who": own}, f"Nắn dáng người {i + 1}: {self.rows[key].lab.text()} {val:+g}", dragging)
        if not dragging:
            self._shape_ui()

    def _shape_write(self, updates, label, dragging=False):
        """Ghi phần gắn với riêng ảnh đang xem (mức từng người, nét nắn tay)."""
        self.item.edit = dv.clean({**(self.item.edit or {}), **updates})
        self._commit([self.item], label, dragging)

    def _shape_reset(self):
        if self.item and bodyshape.part(self.item.edit):
            self._write([self.item], {}, drop=SHAPE_KEYS)
            self._commit([self.item], "Bỏ nắn dáng")
            self._shape_ui()

    def _shape_peek(self, on):
        """Nút Giữ để so sánh: tạm dựng ảnh không nắn (thiết lập giữ nguyên)."""
        self.shape_peek = on
        self.request(False)

    # ------------------------------------------------------------ cọ nắn tay
    def _shape_brush(self, mode):
        """Bật một cọ (None: tắt cọ, chuột lại dùng để phóng to và dời ảnh)."""
        for k, b in self.push_btns.items():
            b.setChecked(k == mode)
        pv = self.preview
        pv.push_mode = mode
        pv.label = dict((k, f"{name}: {tip[0].lower() + tip[1:]} · lăn chuột hoặc [ ] để đổi cỡ") for k, name, tip in BRUSHES).get(mode, "")
        self._push_changed()

    def _push_changed(self):
        self.preview.push_r = self.push_rows["size"].value() / 100
        self.preview.update()

    def _push_size(self, f):
        r = self.push_rows["size"]
        r.set_value(min(max(r.value() * f, r.lo), r.hi))
        self._push_changed()

    def _push_stroke(self, stroke, dragging):
        """Một nét cọ từ vùng xem: đổi về toạ độ ảnh gốc rồi ghi vào shape_push."""
        it = self.item
        if it is None:
            return
        w, h = self._source_size()
        s, long = dv.effective(it.edit), max(w, h)
        pts = np.array([dl.to_source(x, y, w, h, s) for x, y in stroke["pts"]]) * [w / long, h / long]
        x, y = stroke["pts"][0]                            # cỡ cọ tính theo ảnh đang thấy: Transform phóng ảnh thì đổi theo
        side = np.array(dl.to_source(x + .01 * long / w, y, w, h, s)) * [w / long, h / long]
        r = stroke["r"] * float(np.hypot(*(side - pts[0]))) / .01
        one = {"mode": stroke["mode"], "r": round(r, 5), "k": self.push_rows["power"].value(), "pts": pts.round(5).tolist()}
        if self._push_base is None:
            self._push_base = self._edit_list("shape_push")
        name = next(n for k, n, _t in BRUSHES if k == stroke["mode"])
        self._shape_write({"shape_push": [*self._push_base, one]}, f"Nắn tay: {name}", dragging)
        if not dragging:
            self._push_base = None
            self._shape_ui()

    def _source_size(self):
        """(rộng, cao) của ảnh gốc đang xem, trước lens / transform / crop."""
        g = self.last.get("geom")
        return (g.shape[1], g.shape[0]) if g is not None else (self.item.width or 3, self.item.height or 2)

    def _drop_push(self, n):
        """Bỏ n nét cuối (None: bỏ hết)."""
        lst = self._edit_list("shape_push")
        if lst:
            self._shape_write({"shape_push": copy.deepcopy(lst[:-n]) if n else []}, "Bỏ nét nắn tay" if n else "Xoá hết nét nắn tay")
            self._shape_ui()
