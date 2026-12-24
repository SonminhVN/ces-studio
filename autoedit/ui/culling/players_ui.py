"""Nhận dạng cầu thủ ở nền cho tab Culling (main.players): quét từng ảnh rồi gom, xong thì gọi lại Chạy lọc.

Hai bước, đều ở nhóm tiến trình chung (main.pool): pipeline.player_job tả từng người trong một ảnh và cất cạnh ảnh, nên mỗi ảnh chỉ
quét một lần; pipeline.player_groups đọc lại các bản tả đó và gom ảnh theo cầu thủ (library/players.py)."""
from __future__ import annotations

from PySide6.QtCore import QObject

from autoedit.library import pipeline, players
from autoedit.ui.common.jobs import FnSignal

# mức tách -> (tên, ngưỡng ghép của library/players.py, mô tả)
TIGHT = {"loose": ("Gộp mạnh", .9, "ít stack hơn, dễ lẫn người hơn"), "medium": ("Vừa (khuyên dùng)", players.JOIN, "hợp với đa số trận"),
         "tight": ("Tách kỹ", 1.7, "ít lẫn người hơn, một cầu thủ có thể thành vài stack")}


class PlayerService(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.gen, self.futures, self.left, self.then = 0, [], 0, None
        self.known = None                  # (tập ảnh, mức tách, {đường dẫn: số thứ tự cầu thủ hoặc None}) của lần gom gần nhất
        self.sig = FnSignal()
        self.sig.done.connect(self._done)

    def busy(self):
        return self.then is not None

    def labels(self, items):
        """{đường dẫn: cầu thủ thứ mấy, None = không có ai đủ lớn} nếu đúng các ảnh này đã gom xong, không thì None."""
        key = frozenset(i.path for i in items), *self._how()
        return self.known[1] if self.known and self.known[0] == key else None

    def _tight(self):
        t = self.main.cfg["cull"].get("players_tight", "medium")
        return t if t in TIGHT else "medium"

    def _how(self):
        """Cách gom đang chọn: đổi thì phải gom lại."""
        return self._tight(), bool(self.main.cfg["cull"].get("whole_on", True))

    def scan(self, items, then):
        """Quét rồi gom các ảnh này; then(xong hay bị huỷ / lỗi) gọi ở luồng giao diện."""
        self.reset()
        m, gen = self.main, self.gen
        self.then, self.items = then, list(items)
        c = m._act("pl")
        c.update(total=len(items), done=0, err=0, cancel=0)
        m._act_kick()
        self.left = len(self.items)
        for it in self.items:
            boxes = [p["box"] for p in (it.analysis or {}).get("people") or [] if p.get("conf", 1) >= .4]
            self._send(gen, "scan", pipeline.player_job, it.path, boxes, m.cfg)
        if not self.items:
            self._group(gen)

    def _send(self, gen, step, fn, *args):
        f = self.main.pool.submit(fn, *args, mb=pipeline.PLAYER_MB)
        self.futures.append(f)

        def done(f):
            if not f.cancelled():
                try:
                    self.sig.done.emit(gen, f.exception() or f.result(), step)
                except RuntimeError:                # app đang đóng
                    pass
        f.add_done_callback(done)

    def _group(self, gen):
        self._send(gen, "group", pipeline.player_groups, [(i.path, i.capture, i.camera, bool((i.analysis or {}).get("whole"))) for i in self.items], TIGHT[self._tight()][1], self.main.cfg)

    def _done(self, gen, res, step):
        if gen != self.gen or self.then is None:
            return
        m, bad = self.main, isinstance(res, BaseException)
        c = m._act("pl")
        if step == "scan":
            c["done"] += 1
            c["err"] += bad
            if bad:
                m.log(f"Nhận dạng cầu thủ, bỏ qua một ảnh: {res}")
            self.left -= 1
            m._act_kick()
            if not self.left:
                self._group(gen)
            return
        then, self.then, self.futures = self.then, None, []
        m._act_kick()
        if bad:
            m.log(f"Nhận dạng cầu thủ lỗi: {res}")
        else:
            self.known = (frozenset(i.path for i in self.items), *self._how()), dict(zip((i.path for i in self.items), res))
        then(not bad)

    def cancel(self):
        """Dừng quét. -> số ảnh chưa quét (ảnh đã quét được giữ lại, lần sau khỏi quét)."""
        left, then = self.left, self.then
        self.reset()
        self.main._act("pl").update(done=self.main._act("pl")["done"] + left, cancel=left)
        self.main._act_kick()
        if then:
            then(False)
        return left

    def reset(self):
        """Đổi, đóng thư mục, hoặc quét lại từ đầu."""
        self.gen += 1
        for f in self.futures:
            f.cancel()
        self.futures, self.left, self.then = [], 0, None
