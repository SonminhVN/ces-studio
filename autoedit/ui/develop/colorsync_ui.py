"""Đồng bộ màu giữa các ảnh khác góc máy (engine/colorsync.py) trong giao diện.

Ảnh đang xem là mẫu. Các ảnh còn lại đang chọn nhận màu và ánh sáng của mẫu, rồi Temp, Tint, Exposure của từng ảnh được bù
riêng để cùng một chiếc áo, cùng mặt sân ra cùng một màu. Kết quả là số trên thanh kéo: xem được, sửa được, Undo được."""
from __future__ import annotations

import os
from functools import partial

from PySide6.QtCore import QThreadPool

from autoedit.engine import colorsync, develop as dv
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal

NAME = "Đồng bộ màu"
# chép từ ảnh mẫu khi bấm "Đồng bộ màu". Hộp Sync thì theo các mục người dùng tích
LOOK = dv.expand_items(["treatment", "basic", "curve", "mixer", "grading", "calibration"])
LIMITS = {"temp": (100, 1), "tint": (100, 1), "exposure": (5, 2)}                 # thanh: (trần, số lẻ)
KEEP = 600                      # số ảnh giữ mẫu màu trong bộ nhớ (khoảng 30 KB mỗi ảnh)


class ColorSyncMixin:
    """Trộn vào DevelopTab. Cần: self.main, self.item, self._apply_to(), self._write(), self._push_history(), self.refresh()."""

    def _csync_init(self):
        self._cs_pool = QThreadPool()
        self._cs_pool.setMaxThreadCount(max(1, min(4, (os.cpu_count() or 2) // 2)))
        self._cs_sig = FnSignal()
        self._cs_sig.done.connect(self._csync_done)
        self._cs_seen = {}                  # (đường dẫn, thiết lập ảnh hưởng tới số đo) -> mẫu màu
        self._cs_gen = 0
        self._cs_run = None                 # lượt đang chạy

    # ------------------------------------------------------------ lệnh
    def color_sync(self):
        """Menu / phím tắt: chép màu và ánh sáng của ảnh đang xem sang các ảnh đang chọn, bù theo từng góc máy."""
        src = self.item or self.main.current_item()
        items = [i for i in self.main.selected_items() if src and i.path != src.path]
        if not items:
            self.main.log(f"{NAME}: mở ảnh mẫu, rồi chọn thêm các ảnh cần đồng bộ (Ctrl / Shift + nhấp)")
            return
        if not self.csync_busy():
            self._apply_to(items, src.edit, None, LOOK, f"{NAME} theo {src.name}")
        self.color_balance(src, items)

    def color_balance(self, src, items):
        """Bù Temp, Tint, Exposure cho `items` (đã mang thiết lập của `src`) để khớp màu với `src`."""
        if self.csync_busy():
            self.main.log(f"{NAME}: chờ xong lượt đang chạy đã")
            return
        self._cs_gen += 1
        group = [src, *items]
        self._cs_run = {"items": group, "left": len(group), "samples": {}, "err": 0}
        self.main._act("csync")["total"] += len(group)
        self.main._act_kick()
        for it in group:
            key = self._csync_key(it)
            m, auto = self.main, self.main.item_auto(it)
            old = None if auto else self._cs_seen.get(key)          # đang Auto màu: số đo còn tuỳ preset, đo lại cho chắc
            job = (lambda s=old: s) if old else partial(pipeline.color_sample, it.path, dict(it.edit or {}), auto,
                                                        m.target_for(it) if auto else None, m.cfg, m.cam_of(it))
            self._cs_pool.start(FnJob(self._cs_gen, job, self._cs_sig, key))

    def csync_busy(self):
        return self._cs_run is not None and self._cs_run["left"] or 0

    def csync_cancel(self):
        """-> số ảnh chưa đo đã bỏ. Ảnh đã nhận màu của mẫu thì vẫn giữ, chỉ không bù thêm."""
        n = self.csync_busy()
        self._cs_pool.clear()
        self._cs_gen += 1
        self._cs_run = None
        c = self.main._act("csync")
        c["done"] += n
        c["cancel"] += n
        self.main._act_kick()
        return n

    # ------------------------------------------------------------ chạy nền
    def _csync_key(self, it):
        """Số đo chỉ phụ thuộc phần đứng trước Develop: màu máy, khử nháy, cân sáng đều."""
        e = it.edit or {}
        return it.path, repr([self.main.cam_of(it) is not None] + [e.get(k) for k in dv.COPY_ITEMS["flicker_rm"]])

    def _csync_done(self, gen, res, key):
        run = self._cs_run
        if gen != self._cs_gen or run is None:
            return
        if key == "align":
            self._csync_apply(run, res)
            return
        if isinstance(res, tuple):
            run["samples"][key[0]] = res
            self._cs_seen[key] = res
            while len(self._cs_seen) > KEEP:
                self._cs_seen.pop(next(iter(self._cs_seen)))
        else:
            run["err"] += 1
            self.main._act("csync")["err"] += 1
            self.main.log(f"{NAME} lỗi {os.path.basename(key[0])}: {str(res).splitlines()[0]}")
        run["left"] -= 1
        self.main._act("csync")["done"] += 1
        self.main._act_kick()
        if run["left"]:
            return
        src = run["items"][0]
        run["items"] = [i for i in run["items"] if i.path in run["samples"]]
        if len(run["items"]) < 2 or run["items"][0] is not src:             # không đo được ảnh mẫu
            self._cs_run = None
            return
        samples = [run["samples"][i.path] for i in run["items"]]
        self._cs_pool.start(FnJob(gen, lambda: colorsync.align(samples), self._cs_sig, "align"))

    def _csync_apply(self, run, res):
        self._cs_run = None
        if isinstance(res, str):
            self.main.log(f"{NAME} lỗi: {res.splitlines()[0]}")
            return
        src, *items = run["items"]
        for it, color, ev in list(zip(run["items"], *res))[1:]:
            add = colorsync.sliders(color, ev)
            self._write([it], {k: round(min(top, max(-top, dv.get(src.edit, k) + add[k])), digits) for k, (top, digits) in LIMITS.items()})
        self._push_history(items, f"{NAME}: bù theo góc máy")
        self.editChanged.emit(items)
        self.refresh()
        self.main.log(f"{NAME}: {len(items)} ảnh đã khớp với {src.name} (xem Temp, Tint, Exposure của từng ảnh)")
