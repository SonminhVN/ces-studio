"""Khối "Phục hồi nét sau crop" trong ngăn Crop của Develop: hai thanh, dòng trạng thái, ô so sánh trước / sau.

Khung crop đang mở thì ảnh lớn hiện cả tấm chưa cắt, nên ô so sánh (Peek) phóng to một mẩu trong khung để thấy ngay tác dụng của
thanh Độ mạnh. Mẩu này nhỏ nên AI chạy tức thì; cả khung thì chạy nền sau khi bấm Xong (DenoiseService, smartdn_ui.py)."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import QRectF, Qt, QThreadPool, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from autoedit.engine import cropai, cropping, develop as dv, region
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import rgb_to_qimage
from autoedit.ui.develop.widgets import SliderRow

GREY, AMBER, GREEN = "#9a9a9a", "#e0a84a", "#7fc08a"


class Peek(QWidget):
    """Hai ô cạnh nhau, cùng một mẩu ảnh phóng to gấp đôi: phóng to thường | AI phục hồi nét."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(132)
        self.setToolTip("Một mẩu trong khung crop, phóng to gấp đôi: bên trái là phóng to thường, bên phải là AI phục hồi nét.\n"
                        "Mẩu lấy ở khuôn mặt gần giữa khung nhất, không có mặt thì lấy giữa khung.")
        self.pair = None

    def patch(self):
        """Cỡ mẩu ảnh gốc vừa một ô: (rộng, cao)."""
        d = self.devicePixelRatioF()
        return max(24, int((self.width() - 20) / 2 * d / cropai.UP)), max(24, int(self.height() * d / cropai.UP))

    def show_pair(self, a, b):
        self.pair = [QPixmap.fromImage(rgb_to_qimage(np.ascontiguousarray(x))) for x in (a, b)]
        self.update()

    def clear(self):
        self.pair = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w = (self.width() - 20) / 2
        for i, name in enumerate(("Thường", "AI")):
            r = QRectF(8 + i * (w + 4), 0, w, self.height())
            p.fillRect(r, QColor("#161616"))
            if self.pair:
                p.drawPixmap(r, self.pair[i], QRectF(self.pair[i].rect()))
            tag = QRectF(r.left() + 4, r.top() + 4, p.fontMetrics().horizontalAdvance(name) + 10, p.fontMetrics().height() + 2)
            p.fillRect(tag, QColor(0, 0, 0, 150))
            p.setPen(QColor("#e8e8e8"))
            p.drawText(tag, Qt.AlignCenter, name)


class CropSharpBox(QWidget):
    """tab: DevelopTab. Thiết lập ghi qua tab.set_value như mọi thanh khác nên có History, Undo, Auto Sync."""
    def __init__(self, tab):
        super().__init__()
        self.tab = tab
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 8, 0, 4)
        v.setSpacing(3)
        t = QLabel("Phục hồi nét sau crop")
        t.setStyleSheet("color:#d6d6d6;font-weight:600;padding:2px 8px;border-top:1px solid #3a3a3a")
        t.setToolTip("Crop sâu thì ảnh còn ít điểm ảnh nên mờ. AI dựng lại phần còn lại ở cỡ gấp đôi với cạnh gọn, giữ nguyên màu.")
        v.addWidget(t)
        self.rows = {}
        for key, name, hi, tip in (
                ("ca_from", "Ngưỡng crop", 99, "Cắt bỏ từ bấy nhiêu phần trăm ảnh trở lên thì AI mới chạy.\n"
                 "50 = khung crop còn nửa tấm ảnh hoặc ít hơn. 0 = crop bao nhiêu cũng chạy."),
                ("ca_amt", "Độ mạnh AI", 100, "Mức phục hồi nét: 0 = tắt, 70 = tự nhiên, 100 = nét gắt.\n"
                 "Kéo tới đâu thấy tới đó, không phải chạy lại AI.")):
            r = self.rows[key] = tab.rows[key] = SliderRow(key, name, 0, hi)
            r.setToolTip(tip)
            r.changed.connect(self._changed)
            v.addWidget(r)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setContentsMargins(8, 0, 8, 2)
        v.addWidget(self.note)
        self.peek = Peek()
        v.addWidget(self.peek)
        h = QHBoxLayout()
        h.setContentsMargins(8, 4, 8, 0)
        self.b_all = QPushButton("Áp cho cả thư mục")
        self.b_all.setToolTip("Đặt ngưỡng và độ mạnh này cho mọi ảnh trong thư mục. AI chỉ chạy ở ảnh crop quá ngưỡng.")
        self.b_all.clicked.connect(self.apply_all)
        h.addWidget(self.b_all)
        h.addStretch(1)
        v.addLayout(h)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.sig = FnSignal()
        self.sig.done.connect(self._peeked)
        self.gen, self.base = 0, None           # base: (dấu, mẩu ảnh đã chỉnh, lớp nét của mẩu)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(120)
        self.wait.timeout.connect(self._ask)
        tab.preview.cropChanged.connect(lambda *_: self.refresh())
        main = tab.main
        main.__dict__.setdefault("_smart_boxes", []).append(self)            # main.smart_kick() gọi refresh() khi AI chạy tới đâu

    def frame(self):
        """Khung crop đang thấy: đang kéo thì theo tay, chưa cần bấm Xong."""
        it = self.tab.item
        c = (self.tab.preview.crop if self.tab.tool == "crop" else it.crop) if it else None
        return None if not c or c[2] > .995 and c[3] > .995 else [round(float(v), 5) for v in c]

    def _changed(self, key, value, dragging):
        self.tab.set_value(key, value, dragging)
        self.refresh()

    def apply_all(self):
        main, edit = self.tab.main, self.tab.item.edit if self.tab.item else {}
        if not main.catalog or not self.tab.item:
            return
        items = list(main.model.items)
        self.tab._write(items, {k: dv.get(edit, k) for k in cropai.KEYS})
        self.tab._push_history(items, "Phục hồi nét sau crop")
        self.tab.editChanged.emit(items)
        n = sum(cropai.active(dv.effective(i.edit), i.crop) for i in items)
        main.log(f"Phục hồi nét sau crop: đặt cho {len(items)} ảnh, {n} ảnh crop quá ngưỡng")
        self.refresh()

    # ------------------------------------------------------------ hiển thị
    def refresh(self):
        it = self.tab.item
        text, colour = self.describe(it, self.frame())
        self.note.setText(text)
        self.note.setStyleSheet(f"color:{colour}")
        self.b_all.setEnabled(it is not None)
        if self.isVisible():
            self.wait.start()

    def describe(self, it, crop):
        """-> (dòng trạng thái, màu)."""
        if it is None:
            return "", GREY
        if not cropai.available():
            return "Thiếu file mô hình AI, hãy cài lại app.", AMBER
        edit = dv.effective(it.edit)
        gone, start = cropai.lost(crop), dv.get(edit, "ca_from")
        if dv.get(edit, "ca_amt") <= 0:
            return f"Đang tắt. Kéo Độ mạnh AI để dùng (nên thử {cropai.LEVEL:.0f}).", GREY
        if not crop:
            return "Ảnh chưa crop nên AI không chạy.", GREY
        if not cropai.active(edit, crop):
            return f"Khung này bỏ {gone:.0f} % ảnh, chưa tới ngưỡng {start:.0f} % nên AI không chạy.", GREY
        up = cropai.enlarge(edit, crop)
        x0, y0, x1, y1 = cropping.crop_box(crop, it.width or 6000, it.height or 4000)
        size = f"{round((x1 - x0) * up)} × {round((y1 - y0) * up)} px (gốc {x1 - x0} × {y1 - y0})"
        if crop != ([round(float(v), 5) for v in it.crop] if it.crop else None):
            return f"Khung này bỏ {gone:.0f} % ảnh. Bấm Xong để AI chạy, ảnh ra {size}.", AMBER
        if cropai.find(it.path, edit, crop):
            return f"✓ Đã phục hồi nét, ảnh ra {size}.", GREEN
        return self.tab.main.sdn.crop_state(it), AMBER

    # ------------------------------------------------------------ ô so sánh
    def _focus(self, it, crop):
        """Điểm đặt mẩu ảnh, theo tỉ lệ 0..1 của cả tấm: mặt người gần giữa khung nhất, hoặc giữa khung."""
        x, y, w, h = crop or (0, 0, 1, 1)
        cx, cy = x + w / 2, y + h / 2
        faces = [(f[0] + f[2] / 2, f[1] + f[3] / 2) for f in (it.analysis or {}).get("faces_q") or []]
        inside = [f for f in faces if x < f[0] < x + w and y < f[1] < y + h]
        return min(inside, key=lambda f: (f[0] - cx) ** 2 + (f[1] - cy) ** 2) if inside else (cx, cy)

    def _ask(self):
        """Hẹn dựng mẩu so sánh ở luồng nền. Chỉ đổi độ mạnh thì dùng lại lớp nét đã có."""
        tab, it = self.tab, self.tab.item
        if it is None or not self.isVisible() or not cropai.available():
            self.peek.clear()
            return
        edit, crop = dict(it.edit or {}), self.frame()
        amount = cropai.power(dv.get(edit, "ca_amt"))
        at, size = self._focus(it, crop), self.peek.patch()
        rest = {k: v for k, v in edit.items() if k not in cropai.KEYS}
        mark = it.path, it.mtime, at, size, repr(sorted(rest.items(), key=lambda t: t[0]))
        self.gen += 1
        shown = amount or cropai.power(cropai.LEVEL)                # đang tắt: cho xem trước mức gợi ý
        if self.base and self.base[0] == mark:
            self._draw(shown)
            return
        cfg, cam, src = tab.main.cfg, tab.main.cam_of(it), tab.region

        def work():
            geom = src.geom((it.path, it.mtime), rest, False, None, "", cfg, cam)
            H, W = geom[0].shape[:2]
            w, h = min(size[0], W), min(size[1], H)
            x, y = int(np.clip(at[0] * W - w / 2, 0, W - w)), int(np.clip(at[1] * H - h / 2, 0, H - h))
            look = region.render(geom, rest, None, (x / W, y / H, (x + w) / W, (y + h) / H))[0]
            layer = cropai.detail(np.clip(region.to_float(geom[0][y:y + h, x:x + w]), 0, 1), gpu=False)
            return mark, look, layer
        self.pool.start(FnJob(self.gen, work, self.sig, shown))

    def _peeked(self, gen, res, amount):
        if gen == self.gen and isinstance(res, tuple):
            self.base = res
            self._draw(amount)

    def _draw(self, amount):
        _mark, look, layer = self.base
        size = layer.shape[1::-1]
        plain = cv2.resize(look, size, interpolation=cv2.INTER_CUBIC)
        self.peek.show_pair(np.clip(plain, 0, 1), np.clip(cropai.blend(plain, layer, amount), 0, 1))
