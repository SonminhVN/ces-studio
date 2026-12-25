"""Nối thao tác chỉnh ảnh với bộ nhớ thói quen của AI Auto Tone (engine/ai_style.py).

Mọi nút Auto (AI Auto Tone, FULL AUTO, ở Develop, Culling hay Live Ingest) đi qua put(): ghi vào ảnh các thanh AI vừa đặt.
Người dùng kéo lại thanh thì đi qua hand(). Lúc họ làm xong (sang ảnh khác, rời tab, chạy Auto tiếp, xuất, đóng thư mục, thoát app)
thì learn() so hai bên. Chỉ học khi biết chắc là họ kéo từ số của AI: Undo về trước, Reset, preset, dán hay đồng bộ từ ảnh khác không tính.
Ảnh giữ nguyên số của AI mà họ đã ngắm kỹ hoặc đem xuất thì tính là đồng ý; không đếm các ảnh này thì sửa 5 tấm hỏng trong 200 tấm,
AI sẽ tưởng cả 200 tấm đều cần sửa như thế."""
from __future__ import annotations

import time
from contextlib import contextmanager

from PySide6.QtCore import QObject, QThreadPool

from autoedit.engine.ai_style import FORMULA, sliders
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal

LOOKED = 1.5                 # giây: mở ảnh trong Develop lâu hơn thế mà không chỉnh gì là đã xem và thấy được
STEPS = 12                   # nhớ chừng này lần kéo gần nhất của một ảnh, để Undo một, hai bước vẫn biết là số của người dùng
AT_ONCE = 40                 # một lượt học tối đa chừng này ảnh sửa và chừng này ảnh giữ nguyên, lấy đều trong nhóm


def _look(edit):
    """Phần thiết lập đổi hẳn dáng sáng tối của ảnh. Nó đổi sau khi AI chạy thì các thanh không còn so với số của AI được."""
    return sorted([k, v] for k, v in (edit or {}).items() if k in ("preset", "profile", "profile_amount", "bw", "scene") or k.startswith(("pc_", "curve_")))


def _some(items):
    n = len(items)
    return items if n <= AT_ONCE else [items[i * n // AT_ONCE] for i in range(AT_ONCE)]


class Taste(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.m = main
        self.scenes = {}             # đường dẫn -> đặc trưng cảnh, có sẵn từ lúc AI chạy; mở lại app thì tính lại khi cần
        self.touched = {}            # đường dẫn -> ảnh đã kéo lại thanh, chưa học
        self.paused = False          # đang ở chế độ Learn: ảnh bài học không phải gu của người dùng
        self.on = False              # đang ở tab Develop
        self.since = 0.0             # ... và mở ảnh đang xem từ lúc nào
        self._live = None            # ảnh đang kéo dở một thanh
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.sig = FnSignal()
        self.sig.done.connect(self._scenes_done)

    # ------------------------------------------------------------ theo dõi
    def put(self, it, own, scene=None, asked=False):
        """AI vừa đặt xong các thanh của `it`. own: phần thói quen đã cộng. asked: người dùng bấm nút cho riêng ảnh này và đang nhìn nó."""
        if scene:
            self.scenes[it.path] = scene
        it.extra["ai"] = {"v": FORMULA, "t": sliders(it.edit), "own": dict(own or {}), "look": _look(it.edit), "by": [], "ask": asked}

    def shift(self, it):
        """App (không phải người dùng) vừa sửa tiếp các thanh AI đã đặt: lấy số mới làm mốc để so."""
        ai = it.extra.get("ai")
        if ai and ai.get("v") == FORMULA and not ai["by"]:
            ai["t"] = sliders(it.edit)

    @contextmanager
    def hand(self, items, dragging=False):
        """Bọc quanh một lần người dùng tự kéo các thanh Basic của items."""
        follow = []
        for it in items:
            ai = it.extra.get("ai")
            if ai and ai.get("v") == FORMULA:
                now = sliders(it.edit)
                if now == ai["t"] or now in ai["by"]:            # đang ở số của AI, hoặc số họ đã kéo từ đó
                    follow.append((it, ai, now))
        yield
        for it, ai, before in follow:
            now = sliders(it.edit)
            if now != before:
                if self._live == it.path and ai["by"]:           # vẫn là lần kéo đó: thay số cũ
                    ai["by"].pop()
                ai["by"] = [*ai["by"], now][-STEPS:]
                self.touched[it.path] = it
        self._live = items[0].path if dragging and len(items) == 1 else None

    # ------------------------------------------------------------ học
    def tab(self, develop):
        """Vừa đổi tab."""
        if self.on and not develop:
            self.left(self.m.develop_tab.item)
        self.flush()
        self.on, self.since = develop, time.time()

    def swap(self, old):
        """Develop vừa chuyển từ ảnh `old` sang ảnh khác."""
        if self.on:
            self.left(old)
        self.since = time.time()

    def left(self, it):
        if it is not None:
            ask = (it.extra.get("ai") or {}).get("ask")
            self.learn([it], .5 if ask or time.time() - self.since >= LOOKED else 0.0)

    def flush(self, last=False):
        """Học hết các ảnh đã kéo lại mà chưa học. last: sắp đóng app, không chờ việc nền được."""
        if last and self.on:
            self.left(self.m.develop_tab.item)
        self.learn(list(self.touched.values()), last=last)

    def learn(self, items, agree=0.0, last=False):
        """agree: ảnh còn nguyên số của AI thì tính là đồng ý, nặng chừng này; 0 thì bỏ qua."""
        style = self.m.ai_style()
        for it in items:
            self.touched.pop(it.path, None)
        if self.paused or not style.enabled:
            return
        fixed, same = [], []
        for it in items:
            ai = it.extra.get("ai")
            if not ai or ai.get("v") != FORMULA:
                continue
            now = sliders(it.edit)
            if now == ai.get("told") or _look(it.edit) != ai["look"]:
                continue
            if now == ai["t"]:
                if agree:
                    same.append((it, ai, now, agree))
            elif now in ai["by"]:
                fixed.append((it, ai, now, 1.0))
        todo = _some(fixed) + _some(same)
        for _it, ai, now, _w in fixed + same:
            ai["told"] = now
        lost = [t for t in todo if t[0].path not in self.scenes]
        if not lost:
            self._add(todo)
        elif last:
            self._add([t for t in todo if t not in lost])
            self.scenes.update(self._look_again(lost[:3]))
            self._add([t for t in lost[:3] if t[0].path in self.scenes])
        else:
            self.pool.start(FnJob(0, lambda: self._look_again(lost), self.sig, todo))

    def _look_again(self, todo):
        """Ảnh được AI chỉnh từ lần mở app trước: nhận lại cảnh. -> {đường dẫn: đặc trưng}"""
        m, out = self.m, {}
        for it, *_ in todo:
            try:
                auto = m.item_auto(it)
                out[it.path] = pipeline.scene_job(it.path, dict(it.edit or {}), auto, m.target_for(it) if auto else None, m.cfg, m.cam_of(it))
            except (OSError, ValueError):                        # ảnh vừa bị xoá, ổ vừa rút
                pass
        return out

    def _scenes_done(self, _gen, res, todo):
        if isinstance(res, dict):
            self.scenes.update(res)
        self._add([t for t in todo if t[0].path in self.scenes])

    def _add(self, todo):
        if not todo:
            return
        style, names = self.m.ai_style(), []
        try:
            for it, ai, now, w in todo:
                me = style.add(self.scenes[it.path], ai["t"], ai["own"], now, w, name=it.name, replace=ai.get("id"), save=False)
                if me:
                    ai["id"] = me
                    if now != ai["t"]:
                        names.append(it.name)
            style.save()
        except (OSError, ValueError) as e:                       # học hỏng không được làm hỏng thao tác chỉnh
            self.m.log(f"AI Auto Tone: không ghi nhớ được ({e})")
            return
        if self.m.catalog:
            self.m.catalog.dirty = True
        if names:
            what = names[0] if len(names) == 1 else f"{len(names)} ảnh"
            self.m.statusBar().showMessage(f"AI đã ghi nhớ cách bạn chỉnh {what}. Đã học {len(style)} ảnh", 5000)
            self.m.log(f"AI Auto Tone học từ {what} ({len(style)} mẫu)")


__all__ = ["Taste"]
