"""Masking trong giao diện: hàng đợi nhận diện người và trang Mask của ngăn Masking.

MaskService (main.masks) chạy engine/automask.make (vùng chủ thể, nền, trời) và engine/bodyshape.make (dáng người) lần lượt từng
ảnh ở một luồng nền, ưu tiên ảnh đang xem. Copy / sync chỉ chép loại vùng và mức nắn, nên mỗi ảnh nhận được nhận diện riêng.
MaskMixin là trang Mask: tạo mask, ghép thành phần, các thanh chỉnh riêng cho vùng. Cách tính mask: engine/masking.py."""
from __future__ import annotations

import copy
from collections import OrderedDict

import cv2
import numpy as np
from PySide6.QtCore import QObject, QSize, Qt, QThread, QThreadPool, QTimer
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QVBoxLayout, QWidget)

from autoedit import quiet, sysmem
from autoedit.ai import pose, segment, skin
from autoedit.engine import automask, bodyshape, develop as dv
from autoedit.library import pipeline
from autoedit.ui.common import theme
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.widgets import ColorWheel, GRADIENTS, SliderRow, cap_label, grad, hue_grad, muted_label

NEED = 800                      # MB: RAM cần khi nhận diện một ảnh (máy ít RAM nạp mô hình kiểu gọn hơn: 600)
IDLE = 60_000                   # hết việc bấy lâu thì trả lại bộ nhớ của mô hình

PART_NAMES = {"subject": "Chủ thể", "person": "Dáng người", "background": "Nền", "skin": "Da", "teeth": "Răng", "sky": "Bầu trời", "linear": "Linear Gradient", "radial": "Radial Gradient",
              "brush": "Brush", "color_range": "Dải màu", "lum_range": "Dải sáng"}
# (khoá, tên, nhỏ nhất, lớn nhất, bước, số lẻ, màu rãnh), theo nhóm như Lightroom
LOCAL_ROWS = {
    "Ánh sáng": [("exposure", "Exposure", -4, 4, 0.01, 2, None), ("contrast", "Contrast", -100, 100, 1, 0, None),
                 ("highlights", "Highlights", -100, 100, 1, 0, None), ("shadows", "Shadows", -100, 100, 1, 0, None),
                 ("whites", "Whites", -100, 100, 1, 0, None), ("blacks", "Blacks", -100, 100, 1, 0, None)],
    "Màu": [("temp", "Temp", -100, 100, 1, 0, grad(*GRADIENTS["temp"])), ("tint", "Tint", -100, 100, 1, 0, grad(*GRADIENTS["tint"])),
            ("hue", "Hue", -180, 180, 1, 0, hue_grad()),
            ("saturation", "Saturation", -100, 100, 1, 0, grad(*GRADIENTS["saturation"]))],
    "Hiệu ứng": [("texture", "Texture", -100, 100, 1, 0, None), ("clarity", "Clarity", -100, 100, 1, 0, None),
                 ("dehaze", "Dehaze", -100, 100, 1, 0, None)],
    "Chi tiết": [("sharpness", "Sharpness", -100, 100, 1, 0, None), ("noise", "Noise", 0, 100, 1, 0, None)]}
# thanh riêng của từng loại thành phần: (khoá, tên, nhỏ nhất, lớn nhất, mặc định, loại dùng nó)
PART_ROWS = (("shift", "Nở / co mép", -100, 100, 0, automask.KINDS), ("feather", "Feather", 0, 100, 0, automask.KINDS),
             ("radial_feather", "Feather", 0, 100, 50, ("radial",)), ("angle", "Góc xoay", -180, 180, 0, ("radial",)),
             ("lo", "Từ độ sáng", 0, 100, 50, ("lum_range",)), ("hi", "Đến độ sáng", 0, 100, 100, ("lum_range",)),
             ("smooth", "Smoothness", 0, 100, 50, ("lum_range",)), ("tol", "Độ rộng màu", 0, 100, 50, ("color_range",)))


def ai_missing(it, shape=False):
    """Những gì ảnh này cần AI làm mà chưa có: các vùng của Masking, "shape" = đo dáng người (shape=True: đo dù chưa kéo thanh nào)."""
    out = [k for k in automask.needed(it.edit, it.path) if automask.find(it.path, k) is None]
    if (shape or bodyshape.needs_ai(it.edit)) and bodyshape.find(it.path) is None:
        out.append("shape")
    return out


FAR = {"skin", "person", "lips", "teeth", "burn"}         # mô hình nhẹ, kết quả cất trên đĩa: cả loạt ảnh thì chia cho các tiến trình của main.pool
FAR_MB = 350


def _release():
    segment.release()
    pose.release()
    skin.release()


class MaskService(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.pool.setThreadPriority(QThread.LowPriority)
        self.sig = FnSignal()
        self.sig.done.connect(self._done)
        self.gen = 0
        self.queue = OrderedDict()          # đường dẫn -> ảnh đang chờ
        self.now = None                     # đường dẫn đang chạy ngay trong app
        self.far = {}                       # đường dẫn -> Future: đã giao cho main.pool
        self.failed = {}                    # đường dẫn -> lý do; không tự chạy lại
        self.asked = set()                  # ảnh đang mở ở trang Nắn dáng: đo dáng ngay để sẵn sàng khi kéo
        self.waiters = []                   # [(tập đường dẫn, hàm gọi khi xong)]
        self.seat = None                    # chỗ đã xin ở main.pool (chia RAM với phân tích, xuất)
        self.wait, self.idle = QTimer(self), QTimer(self)
        for t, ms, fn in ((self.wait, 700, self._next), (self.idle, IDLE, _release)):
            t.setSingleShot(True)
            t.setInterval(ms)
            t.timeout.connect(fn)

    def pending(self, items):
        return [it for it in items if it.path not in self.failed and self._missing(it)]

    def _missing(self, it):
        return ai_missing(it, it.path in self.asked)

    def measure(self, it):
        """Đo dáng người của ảnh đang mở ở trang Nắn dáng."""
        self.asked.add(it.path)
        self.fill([it])

    def fill(self, items, then=None):
        """Xếp hàng các ảnh có mask AI hoặc nắn dáng chưa nhận diện. then: gọi khi mọi ảnh đã xong."""
        todo, cur = self.pending(items), self.main.develop_tab.item
        if cur in todo:                             # đang mở ở Develop: khỏi chờ lượt trong loạt
            self._take_back(cur)
        new = [it for it in todo if it.path != self.now and it.path not in self.queue and it.path not in self.far]
        self.queue.update({it.path: it for it in new})
        if new:
            self.main._act("msk")["total"] += len(new)
            self.main._act_kick()
        if then:
            if todo:
                self.waiters.append(({it.path for it in todo}, then))
                for it in reversed(todo):            # có việc (xuất ảnh) đang chờ các ảnh này: làm trước
                    self._take_back(it)
                    if it.path in self.queue:
                        self.queue.move_to_end(it.path, last=False)
            else:
                then()
        self._next()

    def _take_back(self, it):
        """Ảnh đã giao cho main.pool mà còn xếp hàng: lấy lại để làm sớm hơn."""
        f = self.far.get(it.path)
        if f is not None and f.cancel():
            del self.far[it.path]
            self.queue[it.path] = it

    def busy(self, path=None):
        return path in (self.now, *self.queue, *self.far) if path else self.now is not None or bool(self.queue or self.far)

    def cancel(self):
        """Bỏ các ảnh đang chờ (ảnh đang chạy làm nốt). -> (số ảnh bỏ, có lượt xuất đang chờ bị dừng theo không)."""
        far = [p for p, f in self.far.items() if f.cancel()]
        for p in far:
            del self.far[p]
        c, n, stopped = self.main._act("msk"), len(self.queue) + len(far), bool(self.waiters)
        c["cancel"] += n
        c["done"] += n
        self.queue.clear()
        self.waiters = []
        if stopped:
            self.main.__dict__["_ex_measuring"] = False
        return n, stopped

    def reset(self):
        """Đổi / đóng thư mục."""
        self.gen += 1
        self.queue.clear()
        for f in self.far.values():
            f.cancel()
        self.far = {}
        self.failed.clear()
        self.asked.clear()
        self.waiters, self.now = [], None
        self._leave()
        self.main._act("msk").update(total=0, done=0, err=0, cancel=0)

    def _leave(self):
        if self.seat is not None:
            self.main.pool.leave(self.seat)
            self.seat = None

    def _share(self):
        """Cả loạt ảnh: chia cho các tiến trình phụ, mỗi nhân một ảnh. Ảnh đang mở ở Develop thì làm ngay trong app cho nhanh thấy."""
        self.main.measure_face_gpu()                 # máy này chưa đo GPU: đo luôn, các ảnh sau hưởng
        cur, rush = self.main.develop_tab.item, {p for paths, _fn in self.waiters for p in paths}
        for p, it in list(self.queue.items()):
            kinds = self._missing(it)
            if not set(kinds) <= FAR or (cur is not None and p == cur.path and self.now is None):
                continue
            del self.queue[p]
            f = self.far[p] = self.main.pool.submit(pipeline.mask_job, p, kinds, self.main.cfg, now=p in rush, mb=FAR_MB)
            f.add_done_callback(lambda f, p=p, gen=self.gen: self._report(gen, f, p))

    def _report(self, gen, f, path):
        if not f.cancelled():
            try:
                self.sig.done.emit(gen, str(f.exception()) if f.exception() else f.result(), path)
            except RuntimeError:            # app đang đóng
                pass

    def _next(self):
        if len(self.queue) + len(self.far) > 1:
            self._share()
        if self.now is not None or not self.queue:
            return
        self.idle.stop()
        if self.seat is None:
            self.seat = self.main.pool.join(600 if sysmem.small() else NEED)
            if self.seat is None:                # đang phân tích / xuất và RAM không đủ cho cả hai: chờ
                self.wait.start()
                return
        cur = self.main.develop_tab.item
        it = self.queue.pop(cur.path if cur is not None and cur.path in self.queue else next(iter(self.queue)))
        self.now, kinds = it.path, self._missing(it)
        if sysmem.small():
            self.main.memory.ease()

        def work():
            with quiet.asked():
                return [(bodyshape.make(it.path) if k == "shape" else automask.make(it.path, k)) is not None for k in kinds]
        self.pool.start(FnJob(self.gen, work, self.sig, it.path))

    def _done(self, gen, res, path):
        if gen != self.gen or path not in (self.now, *self.far):
            return
        m = self.main
        if self.far.pop(path, None) is None:
            self.now = None
            self._leave()
        self.asked.discard(path)
        c = m._act("msk")
        c["done"] += 1
        if isinstance(res, str):
            c["err"] += 1
            self.failed[path] = res
            m.log(f"Không nhận diện được người trong {path}: {res}")
        m._act_kick()
        for w in list(self.waiters):
            w[0].discard(path)
            if not w[0]:
                self.waiters.remove(w)
                w[1]()
        m.model.changed(path)                       # ảnh nhỏ dựng lại với vùng vừa tìm được
        for dt in (m.develop_tab, getattr(m.retouch_tab, "tab", None)):
            if dt is not None and dt.item is not None and dt.item.path == path:
                dt.before_cache.clear()
                dt.request(False)
                dt.mask_note()
                dt._shape_ui()
                dt._skin_ui()
        m.smart_kick()                              # câu báo "AI đang tìm da" của Quick Develop
        self._next()
        if not self.busy():
            self.idle.start(0 if sysmem.small() else IDLE)


class MaskMixin:
    # ------------------------------------------------------------ ngăn Masks
    def _mask_page(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(4)
        v.addWidget(self._mask_head("mask"))
        v.addLayout(self._mask_new_buttons())
        self.mask_info = muted_label("")
        self.mask_info.setContentsMargins(8, 0, 8, 0)
        v.addWidget(self.mask_info)
        self.mask_list = self._mask_listing(96, "Tích: bật / tắt mask · nhấp đúp: đổi tên", self._mask_row)
        self.mask_list.itemChanged.connect(self._mask_item_changed)
        v.addWidget(self.mask_list)
        self.part_list = self._mask_listing(80, "Các thành phần ghép nên mask đang chọn", self._part_row)
        v.addWidget(self.part_list)
        h = self._mask_line()
        self.combine_btns = []
        for mode, t, tip in (("add", "Thêm ▾", "Thêm vùng vào mask"), ("sub", "Trừ ▾", "Trừ vùng khỏi mask"),
                             ("intersect", "Giao ▾", "Giữ phần giao với vùng mới")):
            b = self._btn(t, None, tip)
            b.clicked.connect(lambda _=False, m=mode, bb=b: self._part_menu(m, bb))
            self.combine_btns.append(b)
            h.addWidget(b)
        h.addWidget(self._btn("Xoá", self._delete_part, "Xoá thành phần đang chọn (hoặc cả mask nếu chỉ còn 1)"))
        v.addLayout(h)
        h = self._mask_line()
        self.k_minv = QCheckBox("Đảo mask")
        self.k_minv.toggled.connect(lambda on: self._mask_prop("invert", bool(on)))
        self.k_overlay = QCheckBox("Lớp phủ đỏ (O)")
        self.k_overlay.setToolTip("Tô đỏ vùng đang chọn. Tự ẩn khi bắt đầu kéo thanh để thấy màu thật; bấm O để hiện lại")
        self.k_overlay.setChecked(True)
        self.k_overlay.toggled.connect(self._overlay_toggled)
        h.addWidget(self.k_minv)
        h.addWidget(self.k_overlay)
        v.addLayout(h)
        v.addWidget(self._brush_controls())
        v.addWidget(self._part_controls())
        self._mask_sliders(v)
        v.addLayout(self._done_row(self._btn("Xoá mask", self._delete_mask), self._btn("Reset thanh", self._mask_reset_sliders)))
        return w

    @staticmethod
    def _mask_line():
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        return h

    @staticmethod
    def _mask_cap(text):
        lab = cap_label(text)
        lab.setContentsMargins(8, 5, 0, 0)
        return lab

    @staticmethod
    def _mask_listing(height, tip, picked):
        w = QListWidget()
        w.setMaximumHeight(height)
        w.setToolTip(tip)
        w.currentRowChanged.connect(picked)
        return w

    def _mask_new_buttons(self):
        """Bốn nút lớn Chủ thể / Nền / Da / Răng ở trên (AI tự chọn), các cách chọn vùng khác ở dưới."""
        g = QGridLayout()
        g.setContentsMargins(6, 2, 6, 0)
        g.setSpacing(4)
        self.mask_btns = {}
        for i, (k, ico, tip) in enumerate((("subject", "person", "AI tìm người trong ảnh, rồi chỉnh màu và ánh sáng riêng cho họ"),
                                           ("background", "background", "Mọi thứ phía sau chủ thể: làm tối nền, bớt màu nền..."),
                                           ("skin", "face", "AI tìm da mặt, tay, chân của mọi người trong ảnh"),
                                           ("teeth", "tooth", "AI tìm răng của mọi người đang cười.\nMuốn làm trắng nhanh: tab Retouch, mục Làm trắng răng"))):
            b = self._btn(PART_NAMES[k], lambda _=False, k=k: self.pick_region(k), tip)
            b.setIcon(theme.icon(ico, 18))
            b.setIconSize(QSize(18, 18))
            b.setMinimumHeight(34)
            b.setCheckable(True)
            g.addWidget(b, 0, i * 3, 1, 3)
            self.mask_btns[k] = b
        for i, (k, t, tip) in enumerate((("sky", "Bầu trời", "AI tìm bầu trời"), ("brush", "Brush (K)", "Tô vùng bằng cọ"),
                                         ("linear", "Linear (M)", "Linear Gradient: kéo trên ảnh"),
                                         ("radial", "Radial (⇧M)", "Radial Gradient: kéo từ tâm"),
                                         ("color", "Dải màu", "Color Range: nhấp chọn màu trên ảnh"),
                                         ("lum_range", "Dải sáng", "Luminance Range: chọn theo độ sáng"))):
            g.addWidget(self._btn(t, lambda _=False, k=k: self.new_mask(k), tip), 1 + i // 3, i % 3 * 4, 1, 4)
        return g

    def _brush_controls(self):
        self.brush_box = QWidget()
        v = QVBoxLayout(self.brush_box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.seg_brush = self._seg([("paint", "Tô"), ("erase", "Xoá (Alt)")],
                                   lambda k: self.preview.brush.__setitem__("erase", k == "erase"))
        v.addWidget(self.seg_brush)
        self.brush_rows = {}
        for k, t, lo, hi, step, dec, dflt in (("size", "Size", 0.5, 25, 0.1, 1, 4.0), ("feather", "Feather", 0, 100, 1, 0, 60),
                                              ("flow", "Flow", 1, 100, 1, 0, 100), ("density", "Density", 1, 100, 1, 0, 100)):
            r = self.brush_rows[k] = SliderRow("brush_" + k, t, lo, hi, step, dec, default=dflt)
            r.changed.connect(lambda _k, val, d, k=k: self._brush_param(k, val))
            v.addWidget(r)
        return self.brush_box

    def _part_controls(self):
        self.part_box = QWidget()
        v = QVBoxLayout(self.part_box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.part_rows = {}
        for k, t, lo, hi, dflt, _kinds in PART_ROWS:
            r = self.part_rows[k] = SliderRow("part_" + k, t, lo, hi, default=dflt)
            r.changed.connect(lambda _k, val, d, k=k: self._part_param(k.removeprefix("radial_"), val, d))
            v.addWidget(r)
        return self.part_box

    def _mask_sliders(self, v):
        """Các thanh chỉnh riêng cho vùng mask, chia nhóm Ánh sáng / Màu / Hiệu ứng / Chi tiết."""
        self.mask_amount = SliderRow("mask_amount", "Amount", 0, 200, default=100)
        self.mask_amount.changed.connect(lambda _k, val, d: self._mask_prop("amount", val, d))
        v.addWidget(self.mask_amount)
        for title, rows in LOCAL_ROWS.items():
            v.addWidget(self._mask_cap(title))
            for k, t, lo, hi, step, dec, groove in rows:
                r = self.local_rows[k] = SliderRow("loc_" + k, t, lo, hi, step, dec, groove, default=0.0)
                r.changed.connect(lambda _k, val, d, k=k: self._local_value(k, val, d))
                v.addWidget(r)
            if title == "Màu":
                h = QHBoxLayout()
                h.setContentsMargins(8, 0, 8, 0)
                h.addWidget(muted_label("Phủ màu"))
                self.mask_color = ColorWheel(64)
                self.mask_color.setToolTip("Phủ một màu lên vùng mask (nhấp đúp để bỏ)")
                self.mask_color.changed.connect(self._mask_color)
                h.addWidget(self.mask_color)
                h.addStretch(1)
                v.addLayout(h)

    # ------------------------------------------------------------ lớp phủ đỏ, dòng trạng thái
    def _overlay_toggled(self, on):
        self._overlay_hold = on
        self.request(False)

    def toggle_overlay(self):
        """Phím O: đang thấy lớp phủ thì ẩn, không thì hiện."""
        if self.overlay_shown():
            self.k_overlay.setChecked(False)
        elif self.k_overlay.isChecked():               # đang tự ẩn vì đã chỉnh
            self._overlay_toggled(True)
        else:
            self.k_overlay.setChecked(True)

    def overlay_shown(self):
        """Lớp phủ tự ẩn khi mask đã có chỉnh sửa, trừ khi người dùng bật lại."""
        m = self._cur_mask(self._masks())
        return self.tool == "mask" and m is not None and self.k_overlay.isChecked() and (self._overlay_hold or not m.get("adj"))

    def mask_note(self):
        """Dòng chữ dưới các nút: AI đang làm gì."""
        it, svc = self.item, self.main.masks
        kinds = automask.needed(it.edit) if it and self._masks() else ()
        if kinds and svc.busy(it.path):
            text = "AI đang tìm chủ thể…"
        elif it and it.path in svc.failed:
            text = "Không tìm được chủ thể của ảnh này. Dùng Brush để tô tay."
        elif not self._masks():
            text = "Bấm Chủ thể hoặc Nền: AI tự chọn vùng, sau đó kéo các thanh bên dưới để chỉnh riêng vùng đó."
        elif kinds & {"subject", "person", "background"}:
            text = "Copy / Sync mask này sang ảnh khác: AI tự tìm lại chủ thể của từng ảnh."
        else:
            text = ""
        self.mask_info.setText(text)
        self.mask_info.setVisible(bool(text))

    # ------------------------------------------------------------ dữ liệu mask của ảnh
    def _masks(self):
        return self._edit_list("masks")

    def _cur_mask(self, masks):
        return masks[self.mask_sel] if 0 <= self.mask_sel < len(masks) else None

    def _save_masks(self, masks, label, dragging=False):
        if dragging:     # đang kéo: chỉ dựng lại, chưa ghi History
            self.item.edit = dv.clean({**(self.item.edit or {}), "masks": masks})
            self.request(True)
        else:
            self.set_edit(self.item, {**(self.item.edit or {}), "masks": masks}, label)

    def _mask_ui(self):
        """Cập nhật danh sách mask / thành phần / các thanh theo mask đang chọn."""
        masks = self._masks()
        self.mask_sel = min(self.mask_sel, len(masks) - 1)
        self.mask_list.blockSignals(True)
        self.mask_list.clear()
        for i, m in enumerate(masks):
            li = QListWidgetItem(m.get("name") or f"Mask {i + 1}")
            li.setToolTip(", ".join(PART_NAMES.get(p.get("type"), "?") for p in m.get("parts", [])))
            li.setFlags(li.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            li.setCheckState(Qt.Checked if m.get("on", True) else Qt.Unchecked)
            self.mask_list.addItem(li)
        self.mask_list.setCurrentRow(self.mask_sel)
        self.mask_list.blockSignals(False)
        self.mask_list.setVisible(bool(masks))
        m = self._cur_mask(masks)
        parts = (m or {}).get("parts", [])
        self.part_sel = min(self.part_sel, len(parts) - 1)
        self.part_list.blockSignals(True)
        self.part_list.clear()
        for p in parts:
            sign = {"add": "+", "sub": "−", "intersect": "∩"}.get(p.get("mode", "add"), "+")
            self.part_list.addItem(f"{sign} {PART_NAMES.get(p.get('type'), '?')}")
        self.part_list.setCurrentRow(self.part_sel)
        self.part_list.blockSignals(False)
        self.part_list.setVisible(len(parts) > 1)          # một thành phần thì tên mask đã nói đủ
        for k, b in self.mask_btns.items():
            self._quiet(b, lambda b=b, k=k: b.setChecked(self._is_region(m, k)))
        self._load_mask_sliders(m)
        self._load_part_controls(parts[self.part_sel] if 0 <= self.part_sel < len(parts) else None)
        self.mask_note()
        pv = self.preview
        pv.parts = copy.deepcopy(parts)
        pv.part_sel = self.part_sel
        pv.update()

    def _load_mask_sliders(self, m):
        for wdg in list(self.local_rows.values()) + [self.mask_amount, self.k_minv, self.mask_color]:
            wdg.setEnabled(m is not None)
        m = m or {}
        adj = m.get("adj") or {}
        for k, r in self.local_rows.items():
            r.set_value(adj.get(k, 0.0))
        self.mask_amount.set_value(m.get("amount", 100))
        self._quiet(self.k_minv, lambda: self.k_minv.setChecked(bool(m.get("invert"))))
        self.mask_color.set_value(adj.get("color_h", 0), adj.get("color_s", 0))

    def _load_part_controls(self, part):
        kind = (part or {}).get("type")
        self.brush_box.setVisible(self.preview.new_part == "brush" or kind == "brush")
        for k, _t, _lo, _hi, dflt, kinds in PART_ROWS:
            r = self.part_rows[k]
            r.setVisible(kind in kinds)
            if kind in kinds:
                r.set_value(part.get(k.removeprefix("radial_"), dflt))
        self.part_box.setVisible(any(kind in row[-1] for row in PART_ROWS))

    def _mask_row(self, r):
        self.mask_sel = r
        self.part_sel = 0
        self._overlay_hold = False
        self.preview.new_part = None
        self._mask_ui()
        self.request(False)

    def _part_row(self, r):
        self.part_sel = r
        self._mask_ui()

    def _mask_item_changed(self, li):
        i = self.mask_list.row(li)
        masks = self._masks()
        if 0 <= i < len(masks):
            on = li.checkState() == Qt.Checked
            name = li.text().strip() or f"Mask {i + 1}"
            if masks[i].get("on", True) != on or masks[i].get("name") != name:
                masks[i]["on"], masks[i]["name"] = on, name
                self._save_masks(masks, f"Mask: {'bật' if on else 'tắt'} {name}")

    @staticmethod
    def _is_region(mask, kind):
        """Mask chỉ gồm đúng một vùng AI loại này, không đảo."""
        parts = (mask or {}).get("parts", [])
        return len(parts) == 1 and parts[0].get("type") == kind and not parts[0].get("invert") and not mask.get("invert")

    def pick_region(self, kind):
        """Nút Chủ thể / Nền: mở mask của vùng đó nếu ảnh đã có, chưa có thì tạo."""
        for i, m in enumerate(self._masks()):
            if self._is_region(m, kind):
                self._mask_row(i)
                return
        self.new_mask(kind)
        self._mask_ui()

    def new_mask(self, kind, mode="new"):
        """Tạo mask mới (mode=new) hoặc thêm thành phần (add / sub / intersect) vào mask đang chọn."""
        if not self.item:
            return
        if self.tool != "mask":
            self.set_tool("mask")
        if mode != "new" and self._cur_mask(self._masks()) is None:
            mode = "new"
        self.part_mode = mode
        if kind in automask.KINDS or kind == "lum_range":
            part = {"type": kind}
            if kind == "lum_range":
                part.update(lo=50, hi=100, smooth=50)
            self._add_part(part)
            return
        self.preview.new_part = kind
        if kind == "brush":
            for k, r in self.brush_rows.items():
                self._brush_param(k, r.value())
        self.preview.label = {"linear": "Kéo trên ảnh để tạo Linear Gradient",
                              "radial": "Kéo từ tâm ra để tạo Radial Gradient",
                              "brush": "Tô lên vùng cần chỉnh (giữ Alt để xoá) · [ ] đổi cỡ cọ",
                              "color": "Nhấp vào màu cần chọn"}.get(kind, "")
        self._mask_ui()

    def _add_part(self, part):
        part = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in part.items()}
        masks = self._masks()
        m = self._cur_mask(masks)
        if self.part_mode == "new" or m is None:
            name = PART_NAMES[part["type"]] if part["type"] in automask.KINDS else f"Mask {len(masks) + 1}"
            masks.append({"name": name, "parts": [dict(part, mode="add")], "adj": {}, "on": True})
            self.mask_sel, self.part_sel = len(masks) - 1, 0
            label = f"Mask mới: {PART_NAMES.get(part['type'])}"
        else:
            m["parts"].append(dict(part, mode=self.part_mode))
            self.part_sel = len(m["parts"]) - 1
            label = f"Mask {self.part_mode}: {PART_NAMES.get(part['type'])}"
        self.part_mode = "new"
        self.preview.new_part = None
        self.preview.label = ""
        self._save_masks(masks, label)
        self._mask_ui()

    def _part_menu(self, mode, btn):
        m = QMenu(self)
        for k, t in PART_NAMES.items():
            m.addAction(t).triggered.connect(lambda _=False, k=k.removesuffix("_range") if k == "color_range" else k: self.new_mask(k, mode))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _mask_edited(self, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m["parts"] = copy.deepcopy(self.preview.parts)
            self.part_sel = self.preview.part_sel
            self._save_masks(masks, "Sửa mask", dragging)
            if not dragging:
                self._mask_ui()

    def _brush_param(self, k, val):
        self.preview.brush[k] = val / 100.0 if k == "size" else val

    def _brush_stroke(self, stroke, dragging):
        """Một nét cọ. Nét đầu tiên quyết định nó vào thành phần nào (cọ đang chọn / mask mới / add-sub)."""
        if not self.item:
            return
        if self._brush is None:
            masks = self._masks()
            m = self._cur_mask(masks)
            parts = (m or {}).get("parts", [])
            if self.part_mode == "new" and m is not None and 0 <= self.part_sel < len(parts) and \
                    parts[self.part_sel].get("type") == "brush" and self.preview.new_part != "brush":
                tgt = (self.mask_sel, self.part_sel)
            elif self.part_mode != "new" and m is not None:
                parts.append({"type": "brush", "mode": self.part_mode, "strokes": []})
                tgt = (self.mask_sel, len(parts) - 1)
            else:
                masks.append({"name": f"Mask {len(masks) + 1}",
                              "parts": [{"type": "brush", "mode": "add", "strokes": []}], "adj": {}, "on": True})
                tgt = (len(masks) - 1, 0)
            self.part_mode = "new"
            self.mask_sel, self.part_sel = tgt
            self.preview.new_part = None        # các nét sau sửa tiếp thành phần cọ này
            base = masks[tgt[0]]["parts"][tgt[1]].get("strokes", [])
            self._brush = {"masks": masks, "tgt": tgt, "base": list(base)}
        b = self._brush
        masks = b["masks"]
        st = dict(stroke, pts=[list(pt) for pt in stroke["pts"]])
        masks[b["tgt"][0]]["parts"][b["tgt"][1]]["strokes"] = b["base"] + [st]
        if dragging:
            self.item.edit = dv.clean({**(self.item.edit or {}), "masks": copy.deepcopy(masks)})
            self.request(True)
            return
        self._brush = None
        self._save_masks(masks, "Brush")
        self._mask_ui()

    def _color_picked(self, gx, gy):
        g = self.last.get("geom")
        if g is None:
            return
        h, w = g.shape[:2]
        x, y = min(w - 1, max(0, int(gx * w))), min(h - 1, max(0, int(gy * h)))
        patch = g[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
        lab = cv2.cvtColor(np.float32([[patch]]), cv2.COLOR_RGB2Lab)[0, 0]
        self._add_part({"type": "color_range", "a": float(lab[1]), "b": float(lab[2]), "tol": 50})

    def _part_param(self, k, val, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None or not (0 <= self.part_sel < len(m["parts"])):
            return
        m["parts"][self.part_sel][k] = val
        self.preview.parts = copy.deepcopy(m["parts"])
        self.preview.update()
        self._save_masks(masks, "Sửa mask", dragging)

    def _mask_prop(self, k, val, dragging=False):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m[k] = val
            self._save_masks(masks, "Sửa mask", dragging)

    def _local_value(self, k, val, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        adj = dict(m.get("adj") or {})
        if val:
            adj[k] = val
        else:
            adj.pop(k, None)
        m["adj"] = adj
        self._overlay_hold = False
        self._save_masks(masks, f"{m.get('name') or 'Mask'}: {self.local_rows[k].lab.text()} {val:+g}", dragging)

    def _mask_color(self, h, s, dragging):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        adj = {k: v for k, v in (m.get("adj") or {}).items() if k not in ("color_h", "color_s")}
        if s:
            adj["color_h"], adj["color_s"] = float(h), float(s)
        m["adj"] = adj
        self._save_masks(masks, "Mask: phủ màu", dragging)

    def _mask_reset_sliders(self):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is not None:
            m["adj"], m["amount"] = {}, 100
            self._save_masks(masks, "Mask: reset thanh")
            self._mask_ui()

    def _delete_part(self):
        masks = self._masks()
        m = self._cur_mask(masks)
        if m is None:
            return
        if len(m["parts"]) <= 1 or not (0 <= self.part_sel < len(m["parts"])):
            self._delete_mask()
            return
        m["parts"].pop(self.part_sel)
        m["parts"][0]["mode"] = "add"
        self.part_sel = 0
        self._save_masks(masks, "Xoá thành phần mask")
        self._mask_ui()

    def _delete_mask(self):
        masks = self._masks()
        if 0 <= self.mask_sel < len(masks):
            masks.pop(self.mask_sel)
            self.mask_sel, self.part_sel = len(masks) - 1, 0
            self._save_masks(masks, "Xoá mask")
            self._mask_ui()
