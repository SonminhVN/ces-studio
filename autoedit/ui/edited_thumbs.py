"""Ảnh nhỏ theo đúng thiết lập đã chỉnh, cho dải phim và lưới (như Lightroom).

Ô ảnh hỏi `get()` lúc vẽ, nên chỉ những ô đang nhìn thấy mới được dựng. Dựng ở một luồng nền ưu tiên thấp, sau khi người dùng ngơi tay
(quiet.wait), bằng chính `pipeline.render_stages` của Develop ở cỡ ảnh nhỏ: mỗi ô vài chục ms. Trong lúc chờ, ô giữ hình cũ."""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict

import numpy as np
from PySide6.QtCore import QObject, QThread, QThreadPool
from PySide6.QtGui import QPixmap

from autoedit import quiet, sysmem
from autoedit.engine import automask, bodyshape, develop, fastjpeg
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import THUMB_LOAD, rgb_to_qimage

UNSEEN = ("rt_", "sd_", "nr_", "sharp_", "grain_")       # quá nhỏ để thấy ở cỡ này: đổi chúng thì khỏi dựng lại
WAITING = 120                                            # cuộn nhanh qua cả nghìn ảnh: chỉ giữ các ô vừa thấy gần đây nhất


class EditedThumbs(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.on = True                      # Cài đặt > Giao diện
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.pool.setThreadPriority(QThread.LowPriority)
        self.sig = FnSignal()
        self.sig.done.connect(self._done)
        self.gen, self.busy, self.setup = 0, False, ""
        self.known = {}                     # (đường dẫn, có crop) -> dấu nhận biết thiết lập; thiếu = phải xem lại
        self.made = OrderedDict()           # (đường dẫn, có crop) -> (dấu nhận biết, QPixmap hoặc None nếu dựng lỗi)
        self.todo = OrderedDict()           # (đường dẫn, có crop) -> ảnh đang chờ dựng
        self.base = OrderedDict()           # ảnh nhỏ gốc của vài ảnh vừa chỉnh
        main.model.dataChanged.connect(self._changed)
        main.model.modelReset.connect(self.clear)

    # ------------------------------------------------------------ giao diện hỏi
    def get(self, it, cropped=False):
        """-> QPixmap theo thiết lập của ảnh; None: ảnh chưa chỉnh gì, hoặc chưa dựng xong lần đầu. cropped: cắt theo khung crop."""
        if not self.on:
            return None
        at = it.path, cropped
        if at not in self.known:
            key = self.known[at] = self._key(it, cropped)
            if key is None:
                self.made.pop(at, None)
            elif self.made.get(at, ("",))[0] != key:
                self._ask(at, it)
        if self.known[at] is None or at not in self.made:
            return None
        self.made.move_to_end(at)
        return self.made[at][1]

    def _look(self, it, cropped):
        """(thiết lập nhìn thấy được, auto màu, ma trận bù máy, crop) hoặc None nếu ảnh nhỏ y như ảnh gốc."""
        edit = {k: v for k, v in (develop.effective(it.edit) or {}).items() if not k.startswith(UNSEEN)}
        auto, cam, crop = self.main.item_auto(it), self.main.cam_of(it), tuple(it.crop) if cropped and it.crop else None
        return (edit, auto, cam, crop) if auto or crop or cam is not None or develop.is_edited(edit) else None

    def _key(self, it, cropped):
        look = self._look(it, cropped)
        if look is None:
            return None
        edit, auto, cam, crop = look
        regions = [p["type"] for m in edit.get("masks") or [] for p in m.get("parts", [])
                   if p.get("type") in automask.KINDS and automask.find(it.path, p["type"]) is not None]
        if bodyshape.needs_ai(edit) and bodyshape.find(it.path) is not None:
            regions.append("shape")
        text = json.dumps([it.mtime, edit, auto and self.main.target_key_for(it), cam, crop, regions], sort_keys=True, default=str)
        return hashlib.md5(text.encode()).hexdigest()

    # ------------------------------------------------------------ khi nào phải xem lại
    def _changed(self, first, last, _roles=None):
        for it in self.main.model.items[first.row():last.row() + 1]:
            self.forget(it.path)

    def forget(self, path):
        for cropped in (False, True):
            self.known.pop((path, cropped), None)

    def settings_changed(self):
        """Gọi mỗi khi dựng lại preview: chế độ hay đích màu vừa đổi thì xem lại mọi ô."""
        m = self.main
        now = json.dumps([m.effective(), m.cfg["app"].get("preset"), m.cfg.get("camera_calib")], default=str)
        if now != self.setup:
            self.setup = now
            self.refresh()

    def refresh(self):
        self.known.clear()
        for v in (self.main.view, self.main.develop_tab.film):
            v.viewport().update()

    def clear(self):
        self.gen += 1
        self.busy = False
        for d in (self.known, self.made, self.todo, self.base):
            d.clear()

    # ------------------------------------------------------------ dựng
    def _ask(self, at, it):
        self.todo[at] = it
        self.todo.move_to_end(at)
        while len(self.todo) > WAITING:
            self.known.pop(self.todo.popitem(last=False)[0], None)       # thấy lại thì hỏi lại
        self._next()

    def _next(self):
        if self.busy or not self.todo:
            return
        at, it = self.todo.popitem()                    # ô vừa thấy sau cùng làm trước
        look, key = self._look(it, at[1]), self.known.get(at)
        if look is None or key is None:                 # vừa đổi lại trong lúc chờ
            self.known.pop(at, None)
            self._next()
            return
        self.busy = True
        edit, auto, cam, crop = look
        target, cfg = self.main.target_for(it) if auto else None, self.main.cfg
        path, stamp, long = it.path, it.mtime, max(it.width, it.height) or 6000

        def work():
            quiet.wait()
            side = THUMB_LOAD if not crop else min(640, round(THUMB_LOAD / max(.2, crop[2], crop[3])))
            try:
                rgb = self._small(path, stamp, side)
            except OSError:                             # file bị dời, ổ cứng rút ra: ô giữ hình đang có
                return key, None
            scale = max(rgb.shape[:2]) / long
            out = pipeline.render_stages(rgb, edit, auto, target, cfg, crop, nr_scale=scale, px_scale=scale, seed=pipeline.seed_of(path),
                                         logo=False, cam=cam, regions=automask.Regions(path, edit, compute=False))["out"]
            return key, rgb_to_qimage(np.ascontiguousarray(out, np.float32))
        self.pool.start(FnJob(self.gen, work, self.sig, at))

    def _small(self, path, stamp, side):
        """Ảnh nhỏ gốc (0..1). RAW: lấy JPG máy ảnh nhúng sẵn. Chạy ở luồng nền."""
        key = path, stamp, side
        a = self.base.get(key)
        if a is None:
            a = self.base[key] = np.asarray(fastjpeg.sharp_thumb(path, side).convert("RGB"))
            while len(self.base) > 12:
                self.base.popitem(last=False)
        return a.astype(np.float32) / 255

    def _done(self, gen, res, at):
        if gen != self.gen:
            return
        self.busy = False
        if isinstance(res, str):                        # ảnh hỏng, đang bị khoá...: giữ ảnh gốc, đổi thiết lập thì thử lại
            print(res)
            self.made[at] = self.known.get(at) or "", None
        else:
            self.made[at] = res[0], res[1] and QPixmap.fromImage(res[1])
            self.main.thumbs.ready.emit(at[0])
        self.made.move_to_end(at)
        most = sysmem.share(.03, 40, 200) * 1024 // 175
        while len(self.made) > most:
            old = self.made.popitem(last=False)[0]
            self.known.pop(old, None)
        self._next()
