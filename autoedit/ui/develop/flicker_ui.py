"""Khử nháy đèn (Smart Deflicker) trong giao diện: phần dò chạy nền và khối Smart Denoise + Smart Deflicker của Develop.

FlickerService (main.flicker) gom ảnh thành loạt chụp, đo và so ở luồng nền rồi ghi kết quả vào it.extra["flicker"]:
kết quả của engine/flicker.analyse + "sens" (mức dò), "cl" (số ảnh chụp sát nhau lúc dò; đổi thì dò lại).
Ảnh có flicker_amt > 0 mà chưa có số đo riêng (copy, sync, preset, live ingest) được tự đo rồi điền edit["flicker"].
"""
from __future__ import annotations

import copy
import os
import threading
from collections import OrderedDict

from PySide6.QtCore import QObject, QThread, QThreadPool, QTimer
from PySide6.QtWidgets import QMenu

from autoedit import quiet
from autoedit.engine import develop as dv, flicker as fl
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.smartdn_ui import KEYS as SMART_KEYS, SmartBox

RANK = {"medium": 1, "high": 2}
KEEP = 64                       # số ảnh giữ số đo trong bộ nhớ
LIVE_WAIT = 4000                # ảnh mới nhận: chờ các ảnh cùng loạt về đủ rồi mới dò


class FlickerService(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(1, (os.cpu_count() or 2) // 2))
        self.pool.setThreadPriority(QThread.LowPriority)
        self.crew = QThreadPool()           # dò cả loạt lớn: các luồng này chỉ giao việc cho main.pool rồi chờ
        self.crew.setMaxThreadCount(16)
        self.sig = FnSignal()
        self.sig.done.connect(self._done)
        self.gen = 0
        self.meas, self.lock = OrderedDict(), threading.Lock()
        self.jobs = {}                      # số việc -> (ảnh cần kết quả, mức dò, có hiện tiến trình không)
        self.n = 0
        self.want = {}                      # đường dẫn -> "medium" | "high" (điền số đo) | "remove" (khử nếu có nháy)
        self.waiters = []                   # [(tập đường dẫn, hàm gọi khi xong)]
        self.later = {}
        self.t_later = QTimer(self)
        self.t_later.setSingleShot(True)
        self.t_later.setInterval(LIVE_WAIT)
        self.t_later.timeout.connect(self._flush_later)

    # ------------------------------------------------------------ loạt chụp, kết quả đã có
    def _clusters(self):
        """{đường dẫn: [ảnh chụp sát nhau cùng máy]} cho cả thư mục đang mở (chỉ dùng giờ chụp, rất nhanh)."""
        out, last = {}, {}
        for it in sorted(self.main.model.items, key=lambda i: i.capture or 0):
            g = last.get(it.camera)
            if g is None or (it.capture or 0) - (g[-1].capture or 0) > fl.GAP:
                g = last[it.camera] = []
            g.append(it)
            out[it.path] = g
        return out

    def record(self, it, clusters=None):
        """Kết quả dò còn dùng được của ảnh, hoặc None."""
        r = it.extra.get("flicker")
        if not r:
            return None
        return r if r["cl"] == len((clusters or self._clusters()).get(it.path, ())) else None

    def with_fix(self, it, edit):
        """Kèm số đo sẵn có vào thiết lập (khi kéo thanh Mức khử)."""
        r = it.extra.get("flicker")
        return {**edit, "flicker": copy.deepcopy(r["fix"])} if r and r.get("fix") and not edit.get("flicker") else edit

    def _enough(self, rec, sens):
        return rec is not None and (bool(rec["kind"]) or RANK[rec["sens"]] >= RANK[sens])

    # ------------------------------------------------------------ yêu cầu
    def detect(self, items, sens="medium", progress=False):
        """Dò các ảnh (cùng loạt được dò chung). Ảnh đang dò hoặc đã có kết quả thì bỏ qua."""
        cl = self._clusters()
        busy = {p for ps, s, _g in self.jobs.values() if RANK[s] >= RANK[sens] for p in ps}
        todo = OrderedDict()
        for it in items:
            if it.path in cl and it.path not in busy and not self._enough(self.record(it, cl), sens):
                todo.setdefault(id(cl[it.path]), (cl[it.path], []))[1].append(it.path)
        for g, paths in todo.values():
            self.n += 1
            self.jobs[self.n] = (paths, sens, progress)
            shots = [(i.path, i.camera, i.capture) for i in g]
            if progress:
                self.main._act("flk")["total"] += len(paths)
            (self.crew if progress else self.pool).start(
                FnJob(self.gen, lambda s=shots, w=set(paths), n=self.n: self._work(s, w, sens, n, progress), self.sig, self.n))
        if todo and progress:
            self.main._act_kick()
        return sum(len(p) for _g, p in todo.values())

    def fill(self, items, sens="medium", then=None):
        """Điền số đo cho ảnh đã bật khử nháy mà chưa có. then: gọi khi mọi ảnh đã xong."""
        return self._ask([it for it in items if fl.missing(it.edit)], sens, sens, then)

    def remove(self, items, then=None):
        """Khử nháy tự động: dò, ảnh nào có nháy thì đặt mức 100."""
        return self._ask([it for it in items if not fl.active(it.edit)], "remove", "medium", then, progress=len(items) > 1)

    def _ask(self, items, mode, sens, then, progress=False):
        cl = self._clusters()
        ready, wait = [], []
        for it in items:
            rec = self.record(it, cl)
            (ready if self._enough(rec, sens) else wait).append(it)
        for it in wait:
            old = self.want.get(it.path)
            if old is None or mode == "remove" or RANK.get(old, 3) < RANK.get(mode, 3):
                self.want[it.path] = mode
        if wait and then:
            self.waiters.append(({it.path for it in wait}, then))
        self._put(ready, mode)
        if wait:
            self.detect(wait, sens, progress)
        elif then:
            then()
        return len(wait)

    def fill_later(self, items):
        """Ảnh vừa nhận qua Live Ingest: chờ các ảnh cùng loạt."""
        self.later.update({it.path: it for it in items if fl.missing(it.edit)})
        if self.later:
            self.t_later.start()

    def _flush_later(self):
        items, self.later = list(self.later.values()), {}
        self.fill(items)

    def unmeasured(self, items):
        """Ảnh đã bật khử nháy mà chưa dò lần nào (phải dò trước khi xuất)."""
        cl = self._clusters()
        return [it for it in items if fl.missing(it.edit) and self.record(it, cl) is None]

    def busy(self, path=None):
        return any(path in ps if path else g for ps, _s, g in self.jobs.values())

    def cancel(self):
        """Huỷ lượt dò có thanh tiến trình. Trả về số ảnh bỏ qua."""
        ids = [n for n, (_p, _s, g) in self.jobs.items() if g]
        left = sum(len(self.jobs[n][0]) for n in ids)
        for n in ids:
            paths = self.jobs.pop(n)[0]
            for p in paths:
                self.want.pop(p, None)
            self._notify(paths)
        c = self.main._act("flk")
        c["cancel"] += left
        c["done"] += left
        return left

    def reset(self):
        """Đổi / đóng thư mục."""
        self.gen += 1
        self.pool.clear()
        self.crew.clear()
        self.jobs, self.want, self.waiters, self.later = {}, {}, [], {}
        with self.lock:
            self.meas.clear()
        self.main._act("flk").update(total=0, done=0, err=0, cancel=0)

    def describe(self, it):
        """-> (dòng trạng thái của một ảnh, màu)."""
        if it is None:
            return "", "#9a9a9a"
        if self.busy(it.path):
            return "Đang dò nháy đèn…", "#9a9a9a"
        r = it.extra.get("flicker")
        if not r:
            return "Chưa dò nháy đèn.", "#9a9a9a"
        text = fl.describe(r) + "."
        if not r["kind"]:
            return text + (" Chỉ cân sáng đều." if fl.evening(it.edit) else " Bỏ qua ảnh này." if fl.missing(it.edit) else ""), "#9a9a9a"
        text += f" So với {r['n'] - 1} ảnh cùng loạt." if r["n"] > 1 else ""
        return ("✓ Đã khử. " + text, "#7fc08a") if fl.active(it.edit) else (text, "#e0a84a")

    # ------------------------------------------------------------ luồng nền
    def _measure(self, path):
        key = (path, os.path.getmtime(path))
        with self.lock:
            m = self.meas.get(key)
            if m is not None:
                self.meas.move_to_end(key)
                return m
        m = fl.measure(path)
        with self.lock:
            self.meas[key] = m
            while len(self.meas) > KEEP:
                self.meas.popitem(last=False)
        return m

    def _share(self, groups, sens, n):
        """Chia các loạt chụp cho các tiến trình phụ, mỗi nhân một loạt. -> {đường dẫn: kết quả}; dừng giữa chừng nếu bị huỷ."""
        out, futs = {}, [self.main.pool.submit(pipeline.flicker_job, g, sens, first=True, mb=300) for g in groups]
        for f in futs:
            while n in self.jobs:
                try:
                    out.update(f.result(.2))
                    break
                except TimeoutError:
                    continue
                except Exception:       # noqa: BLE001   tiến trình sập, app đang đóng: coi như chưa dò được loạt này
                    break
            else:
                for x in futs:
                    x.cancel()
                break
        return out

    def _work(self, shots, want, sens, n, share=False):
        info = {}
        for p, _c, _t in shots:
            try:
                info[p] = fl.shot_info(p)
            except Exception:   # noqa: BLE001   file vừa bị xoá / đang chép: bỏ khỏi loạt
                pass
        out, left = {}, []
        for g in fl.groups([(p, c, t, info[p]) for p, c, t in shots if p in info]):
            if want & set(g):
                if sens != "high" and all(fl.daylight(info[p]) for p in g):           # chụp ngoài nắng: khỏi dò
                    out.update({p: {**fl.nothing(len(g)), "sens": sens, "cl": len(shots)} for p in g})
                else:
                    left.append(g)
        if share:
            return out | {p: {**r, "sens": sens, "cl": len(shots)} for p, r in self._share(left, sens, n).items()}
        for g in left:
            if n not in self.jobs:
                return out
            ms = {}
            for p in g:
                quiet.wait()
                try:
                    ms[p] = self._measure(p)
                except Exception:   # noqa: BLE001
                    pass
            for p, r in zip(ms, fl.analyse(list(ms.values()), sens)):
                out[p] = {**r, "sens": sens, "cl": len(shots)}
        return out

    # ------------------------------------------------------------ kết quả
    def _done(self, gen, res, n):
        """Dò nháy đèn xong một nhóm ảnh: ghi mức nháy vào từng ảnh."""
        if gen != self.gen or n not in self.jobs:
            return
        paths, sens, progress = self.jobs.pop(n)
        m = self.main
        if not isinstance(res, dict):
            m.log("Dò nháy đèn lỗi: " + str(res).splitlines()[0])
            res = {}
        by = m.catalog.by_path if m.catalog else {}
        for p, r in res.items():
            it = by.get(p)
            old = it.extra.get("flicker") if it else None
            if it and not (old and old["cl"] == r["cl"] and self._enough(old, r["sens"])):
                it.extra["flicker"] = r
                m.model.changed(p)
                m.catalog.dirty = True
        if progress:
            c = m._act("flk")
            c["done"] += len(paths)
            c["err"] += sum(p not in res for p in paths)
            m._act_kick()
        again, groups = [], {}
        for p in list(self.want):
            it, mode = by.get(p), self.want[p]
            rec = it.extra.get("flicker") if it else None
            if p not in res and p not in paths:
                continue
            if mode == "high" and rec and not self._enough(rec, "high"):
                again.append(it)
                continue
            del self.want[p]
            if rec:
                groups.setdefault(mode, []).append(it)
        for mode, its in groups.items():
            self._put(its, mode)
        if again:
            self.detect(again, "high")
        self._notify(set(paths) - {i.path for i in again})
        m.smart_kick()

    def _notify(self, paths):
        ready = []
        for w in list(self.waiters):
            w[0].difference_update(paths)
            if not w[0]:
                self.waiters.remove(w)
                ready.append(w[1])
        for fn in ready:
            fn()

    def _put(self, items, mode):
        """Ghi số đo vào thiết lập của các ảnh có nháy."""
        dt, hit = self.main.develop_tab, []
        for it in items:
            rec = it.extra.get("flicker") or {}
            if not rec.get("fix") or (mode != "remove" and not fl.missing(it.edit)):
                continue
            e = {**(it.edit or {}), "flicker": copy.deepcopy(rec["fix"])}
            if not e.get("flicker_amt"):
                e["flicker_amt"] = 100.0
            dt._ensure_history(it)
            it.edit = dv.clean(e)
            hit.append(it)
        if hit:
            if mode == "remove":
                dt._push_history(hit, fl.NAME)
            dt.editChanged.emit(hit)
            if dt.item in hit:
                dt._show_value("flicker_amt", dv.get(dt.item.edit, "flicker_amt"))
                dt.request(False)
        return hit


class FlickerMixin:
    """Khối Smart Denoise + Smart Deflicker của panel Detail và phần tự dò nháy đèn. Trộn vào DevelopTab."""

    def _build_smart_box(self, p):
        self.t_flick = QTimer(self)
        self.t_flick.setSingleShot(True)
        self.t_flick.setInterval(600)                   # chỉ dò khi dừng lại ở một ảnh
        self.t_flick.timeout.connect(self._flicker_auto)

        def menu(parent):
            m = QMenu(parent)
            m.aboutToShow.connect(lambda: self._flicker_menu(m))
            return m
        self.smart = SmartBox(self.main, self.smart_targets, lambda: self.item, self._smart_write, menu)
        self.rows.update(self.smart.rows)
        self.b_smart, self.k_flick, self.l_flick = self.smart.b_dn, self.smart.k_fl, self.smart.l_fl
        self.b_flick_more = self.smart.b_more
        p.add(self.smart)

    def smart_targets(self):
        """Smart Denoise / Smart Deflicker áp cho mọi ảnh đang chọn (không cần bật Auto Sync), ảnh đang xem làm mẫu."""
        if self.item is None:
            return []
        sel = self.main.selected_items()
        return sel if self.item in sel else [self.item]

    def _smart_write(self, items, updates, label, dragging):
        if not items:
            return
        on = any(updates.get(k) for k in SMART_KEYS)
        for it in items:
            e = {**(it.edit or {}), **updates}
            if on and "detail" in (e.get("off") or []):     # panel Detail đang tắt: bật lại để thấy kết quả
                e["off"] = [g for g in e["off"] if g != "detail"]
            if updates.get("flicker_amt"):
                e = self.main.flicker.with_fix(it, e)
            if not dragging:
                self._ensure_history(it)
            it.edit = dv.clean(e)
        if on and not dragging:
            self._load_controls()
        self._commit(items, label, dragging)

    def _flicker_menu(self, m):
        m.clear()
        burst = self._flicker_burst()
        a = m.addAction(f"Khử nháy cả loạt chụp này ({len(burst)} ảnh)", lambda: self.flicker_remove(burst))
        a.setEnabled(len(burst) > 1)
        m.addSeparator()
        m.addAction("Dò mọi ảnh trong thư mục", self.main.flicker_scan)
        n = sum(fl.flagged(i) for i in self.main.model.items)
        a = m.addAction(f"Khử mọi ảnh đã dò thấy nháy ({n} ảnh)",
                        lambda: self.flicker_remove([i for i in self.main.model.items if fl.flagged(i)]))
        a.setEnabled(n > 0)
        m.addSeparator()
        k = m.addAction("Tự dò khi mở ảnh")
        k.setCheckable(True)
        k.setChecked(self._flicker_auto_on())
        k.toggled.connect(self._set_flicker_auto)

    def _flicker_auto_on(self):
        return bool(self.main.cfg.get("develop_ui", {}).get("flicker_auto", True))

    def _set_flicker_auto(self, on):
        self.main.cfg.setdefault("develop_ui", {})["flicker_auto"] = bool(on)
        self.main.save_cfg()

    def _flicker_burst(self):
        return self.main.flicker._clusters().get(self.item.path, []) if self.item else []

    def _flicker_auto(self):
        it, s = self.item, self.main.flicker
        if it is None or not self.isVisible():
            return
        if fl.missing(it.edit):
            s.fill([it])
        elif self._flicker_auto_on():
            s.detect([it])
        self.main.smart_kick()

    def flicker_remove(self, items):
        """Menu: dò (nếu chưa) rồi chỉ bật cho những ảnh thật sự có nháy."""
        had = sum(fl.active(i.edit) for i in items)

        def done():
            now = sum(fl.active(i.edit) for i in items)
            msg = f"{fl.NAME}: đã khử {now - had} ảnh" + (f", {len(items) - now} ảnh không thấy nháy" if len(items) > now else "") + \
                (f", {had} ảnh đã khử từ trước" if had else "")
            self.main.statusBar().showMessage(msg, 6000)
            self.main.log(msg)
            self.main.smart_kick()
        self.main.flicker.remove(items, then=done)
        self.main.smart_kick()
