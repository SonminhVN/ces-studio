"""Cửa sổ chính, phần công việc nền: phân tích ảnh, Lọc ảnh (gồm loạt chụp), xuất file, upload FTP.

JobsMixin được MainWindow kế thừa."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import QItemSelection, QItemSelectionModel, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from autoedit import host
from autoedit.design import compose
from autoedit import disk, paths, sysmem
from autoedit.ai import faceai, moment
from autoedit.engine import flicker, retouch, watermark
from autoedit.ui import tabs
from autoedit.ui.culling.photo_ops import steady
from autoedit.library import cull, exporter, moments, pipeline, players
from autoedit.ui.common.dialogs import FtpDialog
from autoedit.ui.common.widgets import ItemRole
from autoedit.ui.develop.glide import glide


def _file_sig(path):
    try:
        st = os.stat(path)
        return [st.st_size, int(st.st_mtime)]
    except OSError:
        return None


AUTO_NAMES = {"tone": "AI Auto Tone", "mix": "Color Mixer Auto", "full": "FULL AUTO", "burn": "Soi vùng cháy sáng"}       # các nút Auto của Quick Develop
GROUP_KEYS = ("group", "group_n", "group_best", "stack_top", "stack_t", "stack_i", "stack_man", "player")
CANCELLED = "__cancelled__"      # mã lỗi riêng: người dùng huỷ xuất (không phải lỗi)


APART = 4.0                    # đặt "Mỗi người" vài tấm thì các tấm đó nên khác nhau: chụp cách nhau dưới bấy nhiêu giây coi như một pha
ONLY = {"eyes": pipeline.eyes_job, "moment": pipeline.moment_job}           # việc đo thêm cho ảnh đã phân tích
ONLY_TEXT = {"": "phân tích", "eyes": "xét mắt", "moment": "nhận khoảnh khắc"}

class JobsMixin:
    # ------------------------------------------------------------ phân tích
    # ------------------------------------------------------------ Activity (góc trái thanh trên, như LrC)
    def _act(self, key):
        """Bộ đếm của một loạt việc: total, done, err, cancel (về 0 khi bắt đầu loạt mới)."""
        a = self.__dict__.setdefault("_act_counts", {})
        return a.setdefault(key, {"total": 0, "done": 0, "err": 0, "cancel": 0})

    def _act_kick(self):
        t = self.__dict__.get("_act_timer")
        if t is None:
            t = self._act_timer = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(80)                 # gộp sự kiện: tối đa ~12 lần cập nhật / giây
            t.timeout.connect(self.refresh_activity)
        if not t.isActive():                  # không khởi động lại (nếu không, việc dồn dập sẽ không bao giờ cập nhật)
            t.start()

    def _quick_busy(self, kind):
        """Bảng Quick Develop nào (Culling, cửa sổ xem lớn) đang chạy Auto loại này."""
        return any(q.busy(kind) for q in self.__dict__.get("_quick_devs", []))

    def refresh_activity(self):
        """Vẽ lại các dòng tiến độ ở góc trái thanh trên."""
        av = self.header.activity
        for key, running, verb, done_verb, can in (
                ("ing", len(self.ing_jobs), "Ingest: đang chép", "Ingest: đã xong", True),
                ("fin", self._act("fin")["total"] - self._act("fin")["done"], "Đang nhận ảnh từ FTP", "Đã nhận từ FTP", True),
                ("an", self.n_analyzing, "Đang phân tích ảnh", "Đã phân tích", True),
                ("ex", self.n_exporting, "Đang xuất ảnh", "Đã xuất", True),
                ("ftp", self.n_ftp, "Đang upload FTP", "Đã upload FTP", True),
                ("cp", self.n_files("cp"), "Đang chép ảnh", "Đã chép", True),
                ("tone", self._quick_busy("tone"), "AI Auto Tone đang chạy", "AI Auto Tone xong", True),
                ("mix", self._quick_busy("mix"), "Color Mixer Auto đang chạy", "Color Mixer Auto xong", True),
                ("full", self._quick_busy("full"), "FULL AUTO đang đo từng ảnh", "FULL AUTO xong", True),
                ("burn", self._quick_busy("burn"), "Đang soi vùng cháy sáng", "Đã soi vùng cháy sáng", True),
                ("flk", self.flicker.busy(), "Đang dò nháy đèn", "Đã dò nháy đèn", True),
                ("csync", self.develop_tab.csync_busy(), "Đang so màu giữa các ảnh", "Đã đồng bộ màu", True),
                ("sdn", self.sdn.busy(), self.sdn.verb(), self.sdn.finished(), True),
                ("msk", self.masks.busy(), "AI đang nhận diện người", "Đã nhận diện người", True),
                ("pl", self.players.busy(), "Đang nhận dạng cầu thủ", "Đã nhận dạng cầu thủ trong", True),
                ("cap", self.n_files("cap"), "Đang ghi caption", "Đã ghi caption", False)):
            c = self._act(key)
            if running:
                part = self.sdn.fraction() if key == "sdn" else self.ingest_part() if key == "ing" else 0       # việc dài: thanh chạy cả trong từng ảnh
                av.set_task(key, f"{verb}   {c['done']} / {c['total']}", round(100 * (c["done"] + part)), 100 * c["total"], cancellable=can)
            elif c["total"]:
                ok = c["done"] - c["err"] - c["cancel"]
                parts = [f"{done_verb} {ok} ảnh"] if ok or not c["cancel"] else []
                if c["err"]:
                    parts.append(f"{c['err']} lỗi")
                if c["cancel"]:
                    parts.append(f"đã huỷ {c['cancel']} ảnh")
                msg = " · ".join(parts)
                msg = msg[0].upper() + msg[1:]
                av.finish(key, msg)
                if ok:
                    self.done_sound(key)
                c.update(total=0, done=0, err=0, cancel=0)

    def cancel_task(self, key):
        """Nút ✕ ở dòng tiến độ: huỷ phân tích, xuất, FTP... Việc đang chạy dở thì chạy nốt."""
        if key == "an":
            n = sum(1 for f in list(self.__dict__.get("_an_futs", {}).values()) if f.cancel())
            note, self.cull_note = self.__dict__.get("cull_note"), None
            if self.cull_after and note:
                note({"cancelled": True})
            self.cull_after = None                     # huỷ luôn lượt "Lọc ảnh" đang chờ phân tích
            self.log(f"Huỷ phân tích: bỏ {n} ảnh chưa xử lý (bấm Chạy lọc để phân tích tiếp)")
        elif key == "pl":
            self.log(f"Huỷ nhận dạng cầu thủ: còn {self.players.cancel()} ảnh chưa quét (ảnh đã quét được giữ lại)")
        elif key == "ex":
            self.__dict__.get("_ex_queue", []).clear()
            if self.__dict__.get("_ex_measuring"):          # đang chờ dò nháy, khử nhiễu, tìm chủ thể: thôi chờ, việc đó cứ chạy nền
                self._ex_measuring = False
                for svc in (self.flicker, self.sdn, self.masks):
                    svc.waiters = []
            n = sum(1 for f in list(self.__dict__.get("_ex_futs", {}).values()) if f.cancel())
            self.log(f"Huỷ xuất: bỏ {n} ảnh chưa xử lý" + (" (ảnh đang xử lý dở sẽ xuất nốt)" if self.n_exporting > n else ""))
        elif key in AUTO_NAMES:
            n = sum(q.stop(key) for q in self._quick_devs)
            self.log(f"Huỷ {AUTO_NAMES[key]}: bỏ {n} ảnh chưa tính (ảnh đã tính xong vẫn được áp)")
        elif key == "flk":
            self.log(f"Huỷ dò nháy đèn: bỏ {self.flicker.cancel()} ảnh chưa dò")
        elif key == "csync":
            self.log(f"Huỷ đồng bộ màu: bỏ {self.develop_tab.csync_cancel()} ảnh chưa đo")
        elif key == "sdn":
            n, stopped = self.sdn.cancel()
            self.log(f"Huỷ Smart Denoise: bỏ {n} ảnh chưa khử" + (", dừng luôn lượt xuất đang chờ" if stopped else ""))
        elif key == "msk":
            n, stopped = self.masks.cancel()
            self.log(f"Huỷ nhận diện người: bỏ {n} ảnh" + (", dừng luôn lượt xuất đang chờ" if stopped else ""))
        elif key == "ing":
            self.stop_ingest()
            self.log("Dừng Ingest: bỏ các ảnh chưa chép")
        elif key == "fin":
            self.stop_ftp_in()
        elif key == "cp":
            self.stop_files("cp")
            self.log("Huỷ chép ảnh: bỏ các ảnh chưa chép")
        elif key == "ftp":
            keys = self.uploader.clear()
            for k in keys:
                it = self.catalog.by_path.get(k) if self.catalog else None
                if it:
                    it.ftp = ""
                    self.model.changed(k)
            self.n_ftp = max(0, self.n_ftp - len(keys))
            c = self._act("ftp")
            c["cancel"] += len(keys)
            c["done"] += len(keys)
            self.log(f"Huỷ upload FTP: bỏ {len(keys)} ảnh trong hàng chờ")
        self._act_kick()

    def analyze_now(self):
        """Có phân tích AI (nét, mặt, mắt, bố cục) ngay khi ảnh vào app không. Việc này nặng, nên chỉ làm khi có chỗ dùng ngay:
        lưới đang xếp theo điểm, hoặc người dùng bật trong Cài đặt. Còn lại chờ tới lúc bấm Chạy lọc."""
        return self.proxy.sort_key == "score" or self.cfg["app"].get("analyze_open", False)

    def analyze_new(self, items, force=False):
        """Phân tích các ảnh chưa có kết quả. force: người dùng yêu cầu. -> số ảnh đưa vào hàng chờ."""
        todo = [it for it in items if not it.analysis and it.status not in ("analyzing", "exporting", "error")] if force or self.analyze_now() else []
        self.submit_all(todo)
        return len(todo)

    def submit_all(self, items):
        """Phân tích các ảnh này. Ảnh nào nhìn giờ chụp đã biết sẽ cần xét mắt thì làm luôn trong một lượt."""
        c = self.cfg["cull"]
        eyes = {id(i) for i in (items if c.get("players") and cull.eyes_check(c) else cull.eyes_needed(items, c))}
        for it in items:
            self.submit_analysis(it, id(it) in eyes)

    def submit_analysis(self, it, eyes=False, only=""):
        """eyes: xét cả mắt nhắm. only: ảnh đã phân tích, chỉ đo thêm một thứ trong ONLY (trạng thái của ảnh giữ nguyên)."""
        if not only:
            it.status = "analyzing"
        job = (ONLY[only], it.path, self.cfg) if only else (pipeline.analyze_job, it.path, self.cfg, eyes)
        if self.n_analyzing == 0:
            self._act("an").update(total=0, done=0, err=0, cancel=0)
        self._act("an")["total"] += 1
        self._act_kick()
        self.n_analyzing += 1
        self.measure_face_gpu()
        fut = self.pool.submit(*job, mb=pipeline.ANALYZE_MB)
        path = it.path
        self.__dict__.setdefault("_an_futs", {})[path] = fut

        def done(f):
            if f.cancelled():
                if self.__dict__.get("_dropping"):          # đổi thư mục: đã trừ số đếm trong drop_analysis
                    return
                self.bridge.analyzed.emit(path, None, CANCELLED)
                return
            try:
                self.bridge.analyzed.emit(path, f.result(), "")
            except Exception as e:  # noqa: BLE001
                self.bridge.analyzed.emit(path, None, f"{type(e).__name__}: {e}")
        fut.add_done_callback(done)

    def drop_analysis(self):
        """Đổi / đóng thư mục: bỏ các ảnh cũ còn xếp hàng để thư mục mới được phân tích ngay."""
        self.flicker.reset()
        self.sdn.reset()
        self.masks.reset()
        self.players.reset()
        futs = self.__dict__.setdefault("_an_futs", {})
        self._dropping = True
        try:
            n = sum(1 for f in list(futs.values()) if f.cancel())
        finally:
            self._dropping = False
        futs.clear()
        self.n_analyzing = max(0, self.n_analyzing - n)
        self.cull_wait.clear()
        self.cull_after = None
        if n:
            self._act("an").update(total=self.n_analyzing, done=0, err=0, cancel=0)
            self._act_kick()

    @steady
    def on_analyzed(self, path, res, err):
        """Một ảnh phân tích xong (hoặc lỗi, hoặc bị huỷ)."""
        self.n_analyzing = max(0, self.n_analyzing - 1)
        self.__dict__.get("_an_futs", {}).pop(path, None)
        self._count_done("an", err)
        it = self.catalog.by_path.get(path) if self.catalog else None
        if err == CANCELLED:
            if it and it.status == "analyzing":
                it.status = "new" if not it.analysis else ("exported" if it.export_path else "ready")
                self.model.changed(path)
            self.cull_wait.discard(path)
            return
        if not it:
            return
        if err:
            it.status = "error"
            it.message = "Phân tích lỗi: " + err
            it.extra["err_sig"] = _file_sig(path)     # file không đổi thì không phân tích lại nữa (tránh lặp)
            self.log(f"LỖI phân tích {it.name}: {err}")
        else:
            self._store_analysis(it, res)
        self.catalog.dirty = True
        self.model.changed(path)
        if path in self.cull_wait:                    # Chạy lọc đang chờ nốt các ảnh này
            self.cull_wait.discard(path)
            if not self.cull_wait and self.cull_after:
                fn, self.cull_after = self.cull_after, None
                fn()
        if path == self.current_path:
            self.update_info()

    def _store_analysis(self, it, res):
        it.extra.pop("err_sig", None)
        if "more" in res:                              # chỉ đo thêm mắt, khoảnh khắc
            it.analysis = {**(it.analysis or {}), **res["more"]}
            it.score = round(cull.score(it.analysis), 2)
            return
        if res.get("truncated"):
            if not it.extra.get("truncated"):
                self.log(f"Cảnh báo: {it.name} bị thiếu dữ liệu cuối file (thẻ nhớ lỗi / chép dở). "
                         "Vẫn mở được, phần cuối ảnh có thể bị xám — nên chép lại từ thẻ nếu còn.")
            it.extra["truncated"] = True
            it.message = "File ảnh bị cắt dở (thiếu dữ liệu cuối)"
        else:
            it.extra.pop("truncated", None)
        it.analysis, it.score = res["analysis"], res["score"]
        it.cull_ok, it.cull_reason = res["cull_ok"], res["cull_reason"]
        it.extra["faces"] = res["faces"]
        if it.status == "analyzing":
            it.status = "exported" if it.export_path else "ready"

    # ------------------------------------------------------------ nhóm ảnh lặp, loạt chụp
    def _group_reason(self, n, keep):
        if self.cfg["cull"].get("dup_enabled"):
            return f"ảnh lặp (nhóm {n} ảnh, giữ {keep} tấm tốt nhất)"
        return f"trùng loạt chụp ({n} ảnh, giữ {keep} ảnh tốt nhất)"

    @staticmethod
    def _clear_group(it):
        for k in GROUP_KEYS:
            it.extra.pop(k, None)

    def _plus(self):
        """Điểm cộng cho khoảnh khắc khi xếp hạng trong nhóm; None khi không dùng."""
        plain = self.__dict__.get("moment_plain", False)
        return (lambda a: moments.bonus(a, plain)) if moments.on(self.cfg["cull"]) else None

    def _mark_group(self, group, ok, keep):
        """Đánh dấu nhóm + stack (ảnh tốt nhất lên đầu); trả về danh sách ảnh được giữ trong ok.
        keep = 0: không loại ảnh nào, chỉ gom thành stack."""
        key = group[0].name
        for it in group:
            self._clear_group(it)
            if len(group) > 1:
                it.extra["group"], it.extra["group_n"] = key, len(group)
        ranked = cull.group_rank(ok, self.cfg["cull"], self._plus())   # nét trước; nét ngang nhau thì tấm chớp mắt xếp sau
        if len(group) > 1:                                # stack: tốt nhất (trong ảnh đạt) đứng đầu
            rest = [it for it, _s, _b in cull.group_rank([g for g in group if g not in ok], self.cfg["cull"], self._plus())]
            order = [it for it, _s, _b in ranked] + rest
            for i, it in enumerate(order):
                it.extra["stack_i"] = i + 1
                it.extra["stack_t"] = order[0].capture or 0
            order[0].extra["stack_top"] = True
        ok = [it for it, _s, _b in ranked]
        blink = {id(it) for it, _s, b in ranked if b}
        if keep > 0 and len(ok) > keep:
            for it in ok[keep:]:
                it.auto_reject = True
                it.cull_reason = self._group_reason(len(group), keep) + (
                    " — mắt nhắm so với ảnh khác cùng nhóm" if id(it) in blink else "")
                it.extra["cull_kind"] = "dup"
            ok = ok[:keep]
        if len(group) > 1:
            for it in ok:
                it.extra["group_best"] = True
        return ok

    # ------------------------------------------------------------ lọc ảnh theo yêu cầu (hộp thoại Lọc ảnh)
    def on_sig(self, path, sig):
        it = self.catalog.by_path.get(path) if self.catalog else None
        if it and it.analysis is not None:
            it.analysis = {**it.analysis, "sig2": sig or {}}     # thay object (catalog nhận biết để ghi lại)
            self.catalog.dirty = True
        if path in self.cull_wait:
            self.cull_wait.discard(path)
            if not self.cull_wait and self.cull_after:
                fn, self.cull_after = self.cull_after, None
                fn()

    # ------------------------------------------------------------ stack (ảnh trùng gom lại, tốt nhất lên đầu)
    def toggle_stack(self, it=None):
        """S: mở / gộp stack của ảnh đang chọn."""
        it = it or self.current_item()
        key = it.extra.get("group") if it else None
        if not key:
            return
        ex = self.proxy.expanded
        (ex.discard if key in ex else ex.add)(key)
        self.proxy.invalidateFilter()
        self._reselect(it)

    def set_all_stacks(self, expand):
        self.proxy.expanded = {it.extra["group"] for it in self.model.items if it.extra.get("group")} if expand \
            else set()
        cur = self.current_item()
        self.proxy.invalidateFilter()
        self._reselect(cur)

    def unstack(self, items=None):
        """Ctrl+Shift+K: bỏ stack của các ảnh đang chọn (cả stack chứa chúng); Lọc ảnh sau không gom lại."""
        items = items or self.selected_items()
        keys = {it.extra.get("group") for it in items if it.extra.get("group")}
        if not keys:
            return
        n = 0
        for it in self.model.items:
            if it.extra.get("group") in keys:
                self._clear_group(it)
                it.extra["nostack"] = True
                self.model.changed(it.path)
                n += 1
        self.catalog.dirty = True
        self.proxy.invalidate()
        self.log(f"Unstack: tách {n} ảnh khỏi {len(keys)} stack")

    def stack_selected(self):
        """Ctrl+K: gom các ảnh đang chọn thành 1 stack (ảnh tốt nhất lên đầu)."""
        self.stack_items([it for it in self.selected_items() if it])

    def stack_items(self, items):
        if len(items) < 2:
            return
        for it in items:
            it.extra.pop("nostack", None)
        self._mark_group(sorted(items, key=lambda i: (i.capture or 0, i.name)), [i for i in items if not i.rejected],
                         0)
        for it in items:
            it.extra["stack_man"] = True              # gom tay: Chạy lọc không tự tách khi ô "Ảnh trùng" tắt
            self.model.changed(it.path)
        self.catalog.dirty = True
        self.proxy.invalidate()
        self.log(f"Stack: gom {len(items)} ảnh")

    def _reselect(self, it):
        if it is None:
            return
        glide().settle()
        for r in range(self.proxy.rowCount()):
            if self.proxy.index(r, 0).data(ItemRole) is it:
                self.view.selectionModel().setCurrentIndex(self.proxy.index(r, 0), QItemSelectionModel.ClearAndSelect)
                self.view.scrollTo(self.proxy.index(r, 0))
                return

    def _wait_analysis(self, items, waiting, items_again, callback, only=""):
        """Phân tích xong các ảnh này rồi lọc lại từ đầu. waiting: ảnh đang phân tích dở từ trước, chờ luôn."""
        self.cull_wait = {it.path for it in (*items, *waiting)}
        self.cull_after, self.cull_note = lambda: self.run_cull(items_again, callback), callback
        if only:
            for it in items:
                self.submit_analysis(it, only=only)
        else:
            self.submit_all(items)
        self.log(f"Lọc ảnh: {ONLY_TEXT[only]} {len(self.cull_wait)} ảnh trước khi lọc")
        if callback:
            callback({only or "waiting": len(self.cull_wait)})

    def run_cull(self, items, callback=None, skip_players=False):
        """Áp các lựa chọn lọc hiện tại cho items. Ảnh loại thủ công / đã Tag không bị đổi. skip_players: vừa huỷ nhận dạng cầu thủ."""
        c = self.cfg["cull"]
        items = list(items)
        need = [it for it in items if not cull.measured(it.analysis) and it.status != "analyzing"
                and not (it.status == "error" and it.extra.get("err_sig") == _file_sig(it.path))]
        late = [it for it in items if it.status == "analyzing"]           # đang phân tích dở từ trước: chờ luôn, không thì lượt lọc này bỏ sót
        if need or late:
            self._wait_analysis(need, late, items, callback)
            return
        need_sig = [it for it in items if cull.group_mode(c) == "dup" and it.analysis and "sig2" not in it.analysis]
        if need_sig:                    # ảnh phân tích bằng bản cũ: chỉ tính chữ ký ảnh trùng (nhanh)
            self.cull_wait = {it.path for it in need_sig}
            self.cull_after = lambda: self.run_cull(items, callback)
            for it in need_sig:
                fut = self.pool.submit(pipeline.dup_sig_job, it.path)
                fut.add_done_callback(lambda f, p=it.path: self.bridge.sig.emit(
                    p, None if f.cancelled() or f.exception() else f.result()))
            self.log(f"Lọc ảnh: tính chữ ký ảnh trùng cho {len(need_sig)} ảnh")
            if callback:
                callback({"waiting": len(need_sig)})
            return
        who = {}
        if c.get("players") and not skip_players:
            seen = [it for it in items if it.analysis and not (it.reject or it.tag)]
            who = self.players.labels(seen)
            if who is None:                 # chưa quét, có ảnh mới hoặc vừa đổi mức tách
                self.players.scan(seen, lambda ok: self.run_cull(items, callback, skip_players=not ok))
                if callback:
                    callback({"scanning": len(seen)})
                return
        if faceai.eyes_available():
            live, squads = [it for it in items if it.analysis and not (it.reject or it.tag)], {}
            for it in live if who else ():
                if who.get(it.path) is not None:
                    squads.setdefault(who[it.path], []).append(it)
            blind = [it for it in cull.eyes_needed(live, c, squads.values()) if it.analysis.get("ai", 0) < faceai.AI_VERSION]
            if blind:
                self._wait_analysis(blind, (), items, callback, only="eyes")
                return
        plain = self.moment_plain = False                       # có nhận khoảnh khắc mà bộ ảnh không phải bóng đá
        if moments.on(c) and moment.available():
            unread = [it for it in items if it.analysis and not it.reject and not moments.known(it.analysis)]
            if unread:
                self._wait_analysis(unread, (), items, callback, only="moment")
                return
            plain = self.moment_plain = moments.foreign([it.analysis for it in items if it.analysis])
        st = {"n": len(items), "kept": 0, "rejected": 0, "quality": 0, "noface": 0, "part": 0, "faceblur": 0, "subjblur": 0, "eyes": 0, "dup": 0, "pick": 0, "kind": 0, "plain": plain,
              "groups": 0, "skipped": 0, "players": 0}
        pool = []
        for it in items:
            if not it.analysis:
                continue
            if it.reject or it.tag:
                st["skipped"] += 1
                if it.extra.get("player"):           # vừa Tag / loại tay sau lần gom trước: đứng riêng, không ẩn trong stack cũ
                    self._clear_group(it)
                continue
            it.auto_reject = False
            it.extra.pop("cull_kind", None)
            ok, reason = cull.verdict(it.analysis, c)
            if ok and (reason := moments.skipped(it.analysis, c, plain)):
                ok, it.extra["cull_kind"] = False, "kind"
            it.cull_ok, it.cull_reason = ok, reason
            it.score = round(cull.score(it.analysis), 2)
            pool.append(it)
        keep = cull.keep_count(c)
        singles = [[it] for it in pool if it.extra.get("nostack")]     # đã Unstack: không gom lại
        for g in cull.group_items([it for it in pool if not it.extra.get("nostack")], c) + singles:
            ok = []
            for it in g:
                if it.cull_ok:
                    ok.append(it)
                else:
                    it.auto_reject = True
                    it.extra["cull_kind"] = it.extra.get("cull_kind") or cull.kind_of(it.analysis, c) or "quality"
            if cull.group_mode(c) == "off":
                for it in g:
                    if not it.extra.get("stack_man"):
                        self._clear_group(it)
            else:
                ok = self._mark_group(g, ok, keep)
            if len(g) > 1:
                st["groups"] += 1
        if who:
            st["players"], st["groups"] = self._stack_players(pool, who, plain), 0
        elif moments.on(c) and c.get("moments_most"):
            self._pick_moments(pool, int(c["moments_most"]), plain)
        for it in pool:
            if it.auto_reject:
                st["rejected"] += 1
                st[it.extra.get("cull_kind", "quality")] += 1
            else:
                st["kept"] += 1
            self.model.changed(it.path)
        if who:
            each = {}
            for it in pool:
                if not it.auto_reject and who.get(it.path) is not None:
                    each[who[it.path]] = each.get(who[it.path], 0) + 1
            st["people"], st["each"] = len(each), max(each.values(), default=0)
        self.cull_stats = st                    # kết quả lượt lọc gần nhất, cho trợ lý kể lại
        most = int(c.get("players_most") or 0) if who else int(c.get("moments_most") or 0) if moments.on(c) else 0
        if st["kept"] + sum(1 for i in items if i.tag and not i.reject) < most:
            st["short"] = most
        if self.catalog:
            self.catalog.dirty = True
        self.fill_collections()                 # ô "Hiện" có thêm các loại khoảnh khắc vừa nhận ra
        self.proxy.invalidate()
        self.update_info()
        self.log(f"Lọc ảnh: {st['n']} ảnh → giữ {st['kept']}, loại {st['rejected']} "
                 f"(không mặt {st['noface']}, người bị cắt {st['part']}, mặt mờ {st['faceblur']}, chủ thể mờ {st['subjblur']}, mắt nhắm {st['eyes']}, "
                 f"cháy/tối {st['quality']}, loại cảnh không lấy {st['kind']}, lặp {st['dup']}, ngoài số ảnh muốn lấy {st['pick']}), {st['groups']} nhóm, {st['players']} cầu thủ")
        if callback:
            callback(st)
        return st

    def _pick_moments(self, pool, most, plain):
        """Chỉ giữ `most` ảnh, đủ các loại khoảnh khắc như bộ ảnh mẫu (ảnh đã Tag tính vào số đó)."""
        kept = [i for i in self.model.items if i.tag and not i.reject]
        good = [i for i in pool if not i.auto_reject]
        got = {id(i) for i in moments.pick(good, max(0, most - len(kept)), lambda i: (i.score or 0) + moments.bonus(i.analysis, plain), lambda i: i.capture or 0, kept)}
        for it in good:
            if id(it) not in got:
                it.auto_reject, it.cull_reason, it.extra["cull_kind"] = True, f"ngoài {most} ảnh muốn lấy", "pick"

    def _stack_players(self, pool, who, plain=False):
        """Mỗi cầu thủ một stack, ảnh đẹp nhất lên đầu. Có đặt "Chỉ lấy" thì loại bớt, chia đều cho mọi người (ảnh đã
        Tag cũng tính vào số đó). who: {đường dẫn: cầu thủ}. -> số cầu thủ có từ hai ảnh."""
        c, squad = self.cfg["cull"], {}
        for it in pool:
            it.extra.pop("player", None)
            if it.extra.get("stack_man") or it.extra.get("nostack"):         # stack người dùng tự gom, tự tách: giữ nguyên
                continue
            self._clear_group(it)
            if who.get(it.path) is not None:
                squad.setdefault(who[it.path], []).append(it)
        most, each = int(c.get("players_most") or 0), int(c.get("players_each") or 0)
        if most or each:
            best = {}
            for k, g in squad.items():
                rank = cull.group_rank([i for i in g if not i.auto_reject], c)
                if moments.on(c):                            # khoảnh khắc đẹp, có biểu cảm lên trước; tấm chớp mắt vẫn đứng sau
                    rank.sort(key=lambda t: (t[2], -(t[1] + moments.bonus(t[0].analysis, plain))))
                best[k] = [it for it, _s, _b in rank]
            least = 1 if each and each < players.REGULAR else players.REGULAR
            main = [best[k] for k in sorted(best) if len(best[k]) >= least]
            named = {i.path for g in main for i in g}
            whole = c.get("whole_on", True)
            rest = sorted((i for i in pool if not i.auto_reject and i.path not in named and not (whole and who.get(i.path) is None)), key=lambda i: -(i.score or 0))
            tagged = sum(1 for i in self.model.items if i.tag and not i.reject)
            when, left = (lambda i: i.capture or 0), max(0, most - tagged)
            got = [] if most and not left else players.pick(main, left, when, gap=APART, each=each, free=rest) if each else players.pick([*main, rest], left, when)
            chosen = {i.path for i in got}
            for it in pool:
                if not it.auto_reject and it.path not in chosen:
                    it.auto_reject = True
                    it.cull_reason = "không có cầu thủ nào trọn trong khung" if whole and who.get(it.path) is None else f"ngoài {most} ảnh muốn lấy" if most else f"ngoài {each} ảnh mỗi người"
                    it.extra["cull_kind"] = "pick"
        n = 0
        for k in sorted(squad):
            group = sorted(squad[k], key=lambda i: (i.capture or 0, i.name))
            self._mark_group(group, [i for i in group if not i.auto_reject], 0)
            n += len(group) > 1
            for it in group:
                it.extra["player"] = k + 1
        return n

    def clear_auto_reject(self, items):
        n = 0
        for it in items:
            if it.auto_reject:
                it.auto_reject = False
                it.extra.pop("cull_kind", None)
                n += 1
                self.model.changed(it.path)
        if self.catalog:
            self.catalog.dirty = True
        self.proxy.invalidate()
        return n

    # ------------------------------------------------------------ xuất
    def export_settings(self):
        """Thiết lập xuất hiện tại (lần Export gần nhất), đủ mọi khoá."""
        return exporter.settings(self.cfg.get("export"), self.cfg["output"])

    def default_export_dir(self):
        return self.cfg["app"].get("output") or os.path.join(self.catalog.folder, "_XUAT")

    def out_path(self, it, es=None, idx=0, total=1):
        es = es or self.export_settings()
        d = exporter.export_dir(es, self.default_export_dir(), it.path)
        if os.sep in it.name and self.cfg.get("live", {}).get("export_prefix", True):
            es = {**es, "_prefix": it.name.split(os.sep)[0]}     # CamA/DSC_0001.jpg -> CamA_DSC_0001.jpg
        return os.path.join(d, exporter.file_name(it.path, es, idx, total, self.cfg["output"].get("suffix", "")))

    def logo_path(self):
        """Logo CES dùng cho watermark "@logo": logo trong Cài đặt, không có thì logo đi kèm app."""
        p = self.cfg["logo"].get("path")
        return p if p and os.path.isfile(p) else paths.asset("club_logo.png")

    def watermark_spec(self, name):
        if not name or name == "auto":
            return None
        return watermark.BUILTIN.get(name) or (self.cfg.get("watermarks") or {}).get(name)

    def open_export(self, items=None, show=None):
        """Mở tab Export với các ảnh đang chọn (hoặc `items`). show: mục cần mở sẵn."""
        if items:
            self.select_items(items)
        self.export_tab.ensure().open_at(show, selected=bool(items))
        self.tabs.setCurrentWidget(self.export_tab)

    def select_items(self, items):
        glide().settle()
        sel, chosen = QItemSelection(), {i.path for i in items}
        for r in range(self.proxy.rowCount()):
            ix = self.proxy.index(r, 0)
            if ix.data(ItemRole).path in chosen:
                sel.select(ix, ix)
        self.view.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect)

    def export_retouch(self, items, es, done):
        """Nút Cài đặt của mục Retouch: sang tab Retouch với ảnh đầu tiên, xác nhận hoặc huỷ thì về lại tab Export."""
        chosen = self.selected_items()

        def finish(rt):
            self.tabs.setCurrentWidget(self.export_tab)
            self.select_items(chosen)                       # có thể đã bấm xem ảnh khác
            done(rt)
        rows = {self.proxy.index(r, 0).data(ItemRole).path: r for r in range(self.proxy.rowCount())}
        first = min(items, key=lambda i: rows.get(i.path, 1 << 30))
        self.retouch_tab.start_session(first, rows.get(first.path), len(items), retouch.export_set(es), finish)

    # ------------------------------------------------------------ Photo Merge (HDR / Panorama / HDR Panorama)
    def photo_merge(self, kind):
        """Ctrl+H HDR, Ctrl+M Panorama (như LrC): ghép các ảnh đang chọn, kết quả lưu cạnh ảnh đầu tiên."""
        if not self.catalog:
            return
        items = sorted(self.selected_items(), key=lambda i: (i.capture or 0, i.name))
        if len(items) < 2:
            QMessageBox.information(self, "Photo Merge", "Chọn ít nhất 2 ảnh để ghép (Ctrl / Shift + nhấp).")
            return
        from autoedit.ui.culling.merge_dialog import MergeDialog, out_path, run
        d = MergeDialog(kind, [i.path for i in items], self)
        if not d.exec():
            return
        opts, paths = d.options(), [i.path for i in items]
        dst = out_path(kind, paths)
        name = {"hdr": "HDR", "pano": "Panorama", "hdrpano": "HDR Panorama"}[kind]
        av = self.header.activity
        av.set_task("merge", f"Đang ghép {name} ({len(paths)} ảnh)...")
        from PySide6.QtCore import QThreadPool
        from autoedit.ui.common.jobs import FnJob, FnSignal
        pool = self.__dict__.setdefault("_merge_pool", QThreadPool())
        pool.setMaxThreadCount(1)
        sig = self.__dict__.get("_merge_sig")
        if sig is None:
            sig = self._merge_sig = FnSignal()
            sig.done.connect(self._merge_done)

        def job():
            from autoedit.engine import core
            out = run(kind, paths, opts)
            exif = core.load_image(paths[len(paths) // 2])[1]
            core.save_image(dst, out, quality=96, exif=exif)
            return {"dst": dst, "name": name, "shape": out.shape}
        pool.start(FnJob(0, job, sig, name))

    def _merge_done(self, _gen, res, name):
        av = self.header.activity
        if isinstance(res, str):
            av.finish("merge", f"Ghép {name} lỗi")
            QMessageBox.warning(self, "Photo Merge", f"Ghép {name} không thành công:\n{res.splitlines()[0]}")
            return
        av.finish("merge", f"Đã ghép {name}: {os.path.basename(res['dst'])}")
        self.log(f"Photo Merge: {name} {res['shape'][1]}×{res['shape'][0]} → {res['dst']}")
        if self.catalog and res["dst"] not in self.catalog.by_path:
            self.ingest([res["dst"]])
            it = self.catalog.by_path.get(res["dst"])
            if it is not None:
                self._reselect(it)

    def delete_rejected(self):
        """Delete / Ctrl+Backspace (như "Delete Rejected Photos" của LrC): xoá mọi ảnh bị loại, không đụng ảnh khác."""
        if not self.catalog:
            return
        win = QApplication.activeWindow() or self          # bấm từ cửa sổ preview riêng: hộp hỏi hiện trên cửa sổ đó
        rej = [it for it in self.model.items if it.rejected]
        if not rej:
            QMessageBox.information(win, "Xoá ảnh bị loại", "Không có ảnh nào bị loại (cờ ✕).\n"
                                    "Lệnh này chỉ xoá ảnh bị loại: bấm Chạy lọc, hoặc chọn ảnh rồi bấm X để loại trước.")
            return
        shown = {id(self.proxy.index(r, 0).data(ItemRole)) for r in range(self.proxy.rowCount())}
        hidden = sum(id(it) not in shown for it in rej)
        self.delete_items(rej, "Xoá ảnh bị loại", f"Có {len(rej)} ảnh bị loại (cờ ✕)"
                          + (f", trong đó {hidden} ảnh đang ẩn do bộ lọc hoặc stack" if hidden else ""), "bị loại")

    def delete_items(self, items, title, count, which):
        """Hỏi rồi chuyển items vào Thùng rác hoặc bỏ khỏi danh sách. count: câu cho biết đang xoá bao nhiêu ảnh."""
        if not items or not self.catalog:
            return
        win = QApplication.activeWindow() or self
        mates = {it.path: self.catalog.mates(it.path) for it in items}      # RAW + JPG, .xmp: đi cùng ảnh
        extra = sum(map(len, mates.values()))
        m = QMessageBox(win)
        m.setWindowTitle(title)
        m.setIcon(QMessageBox.Warning)
        m.setText(count + (f". Kèm theo là {extra} file cùng tên (RAW / JPG / .xmp)" if extra else "") + ". Bạn muốn xoá thế nào?")
        m.setInformativeText("• Chuyển vào Thùng rác: xoá file khỏi thư mục, khôi phục được từ Thùng rác.\n"
                             "• Chỉ bỏ khỏi danh sách: file vẫn còn trên ổ, chỉ không hiện trong app nữa.")
        b_trash = m.addButton("Chuyển vào Thùng rác", QMessageBox.DestructiveRole)
        b_list = m.addButton("Chỉ bỏ khỏi danh sách", QMessageBox.AcceptRole)
        m.addButton("Huỷ", QMessageBox.RejectRole)
        m.setDefaultButton(b_trash)                        # Delete rồi Enter; vẫn khôi phục được từ Thùng rác
        m.exec()
        c = m.clickedButton()
        if c not in (b_trash, b_list):
            return
        done, failed, fallback = [], [], []
        if c is b_trash:
            from PySide6.QtCore import QFile
            spare = os.path.join(self.catalog.folder, ".autoedit", "thung_rac")
            dlg = QProgressDialog(f"Đang chuyển ảnh {which} vào Thùng rác...", "Dừng", 0, len(items), win)
            dlg.setWindowTitle(title)
            dlg.setWindowModality(Qt.ApplicationModal)
            dlg.setMinimumDuration(500)
            for n, it in enumerate(items):
                dlg.setValue(n)
                if dlg.wasCanceled():                      # ảnh chưa tới lượt vẫn nguyên chỗ cũ
                    break
                for p in [it.path] + mates[it.path]:
                    if not disk.released(p):              # chương trình khác đang mở: để nguyên, không chép ra bản thừa
                        break
                    r = QFile.moveToTrash(p)
                    ok = r[0] if isinstance(r, tuple) else bool(r)
                    if not ok and os.path.exists(p):
                        try:        # ổ không có Thùng rác (ổ mạng, USB...): chuyển vào thư mục dự phòng
                            os.makedirs(spare, exist_ok=True)
                            disk.patient(shutil.move, p, exporter.unique_path(os.path.join(spare, os.path.basename(p))))
                            fallback.append(p)
                        except OSError:
                            break                          # ảnh không xoá được thì file đi kèm cũng để nguyên
                (failed if os.path.exists(it.path) else done).append(it)
            dlg.close()
            if fallback:
                QMessageBox.information(win, title,
                                        f"{len(fallback)} file nằm trên ổ không có Thùng rác nên được chuyển vào:\n"
                                        f"{spare}\n(khôi phục: chép ngược ra thư mục ảnh).")
        else:
            done = items
        self.remove_items(done, ignore=c is b_list)
        verb = "chuyển vào Thùng rác" if c is b_trash else "bỏ khỏi danh sách"
        self.log(f"Đã {verb} {len(done)} ảnh {which}" + (f", {len(failed)} ảnh không xoá được" if failed else ""))
        self.statusBar().showMessage(f"Đã {verb} {len(done)} ảnh {which}", 6000)
        if failed:
            QMessageBox.warning(win, title, f"{len(failed)} ảnh không chuyển được vào Thùng rác "
                                f"(chương trình khác đang mở file, hoặc ổ không có Thùng rác), vd: {failed[0].name}")

    def remove_items(self, items, ignore=False):
        if not items:
            return
        cur = self.current_item()
        self.catalog.remove(items, ignore=ignore)
        for it in items:
            self.thumbs.invalidate(it.path)
        self.model.set_items(self.catalog.items)
        self.catalog.dirty = True
        if self.proxy.rowCount():
            row = 0
            if cur is not None and cur not in items:
                for r in range(self.proxy.rowCount()):
                    if self.proxy.index(r, 0).data(ItemRole) is cur:
                        row = r
                        break
            self.view.selectionModel().setCurrentIndex(self.proxy.index(row, 0), QItemSelectionModel.ClearAndSelect)
        self.update_status()

    def export_shortcut(self):
        """Ctrl+Shift+E: xuất ngay theo thiết lập lần trước. Chỉ mở tab Export khi chưa thiết lập lần nào
        hoặc khi bạn tích "Ctrl+Shift+E mở tab này" trong tab Export."""
        if not self.cfg.get("export") or self.cfg.get("export_ui", {}).get("ask", False):
            self.open_export()
        else:
            self.export_previous()
            self.statusBar().showMessage("Xuất theo thiết lập lần trước — đổi thiết lập: tab Export "
                                         f"({tabs.shortcut('export')})", 6000)

    def export_previous(self):
        """Xuất ngay ảnh đang chọn với thiết lập lần trước (Export with Previous)."""
        self.export_items(self.selected_items(), force=True)

    def _plan_export(self, items, es, interactive):
        """-> [(ảnh, file đích)] sau khi áp mục "Existing Files"; None nếu người dùng huỷ."""
        policy = es.get("existing", "ask")
        if not interactive and policy == "ask":
            policy = "overwrite"            # "Xuất ngay khi Tag", "Tự xuất lại": không hỏi, ghi đè bản xuất cũ của chính ảnh
        plan, taken, conflicts = [], set(), []
        same = os.path.normcase
        originals = {same(p) for p in self.catalog.by_path} if self.catalog else set()
        for i, it in enumerate(items):
            own = it.export_path if it.export_path and os.path.isfile(it.export_path) else None
            dst = own if (own and not interactive) else self.out_path(it, es, i, len(items))
            if dst != own and os.path.exists(dst) and (same(dst) in originals or same(dst) in map(same, self.catalog.mates(it.path))):
                dst = exporter.unique_path(dst, taken)      # không bao giờ đè lên ảnh gốc (kể cả JPG đi kèm RAW)
            # hai ô tự xuất đó được ghi đè bản xuất cũ của chính ảnh; người dùng bấm xuất thì hỏi như LrC
            clash = dst in taken or (os.path.exists(dst) and (interactive or dst != own))
            plan.append([it, dst, clash])
            taken.add(dst)
            if clash:
                conflicts.append(dst)
        if conflicts and policy == "ask":
            m = QMessageBox(self)
            m.setWindowTitle("File đã tồn tại")
            m.setIcon(QMessageBox.Question)
            more = f" (và {len(conflicts) - 1} file khác)" if len(conflicts) > 1 else ""
            m.setText(f"Trong thư mục xuất đã có “{os.path.basename(conflicts[0])}”{more}.\nBạn muốn làm gì?")
            b_new = m.addButton("Đặt tên mới", QMessageBox.AcceptRole)
            b_over = m.addButton("Ghi đè", QMessageBox.DestructiveRole)
            b_skip = m.addButton("Bỏ qua các file đó", QMessageBox.RejectRole)
            m.addButton("Huỷ", QMessageBox.NoRole)
            m.setDefaultButton(b_new)
            m.exec()
            c = m.clickedButton()
            policy = "unique" if c is b_new else "overwrite" if c is b_over else "skip" if c is b_skip else None
            if policy is None:
                return None
        out, used = [], set()
        for it, dst, clash in plan:
            if clash and policy == "skip":
                self.log(f"Bỏ qua {it.name}: đã có {os.path.basename(dst)}")
                continue
            if (clash and policy == "unique") or dst in used:
                dst = exporter.unique_path(dst, used)
            used.add(dst)
            out.append((it, dst))
        return out

    def export_tagged(self):
        items = [it for it in self.model.items if it.tag and not it.rejected]
        if not items:
            QMessageBox.information(self, "Xuất", "Chưa có ảnh nào được Tag.")
            return
        self.export_items(items, force=True)

    def compose_of(self, it):
        """File thiết kế (.apd) của module Edit cho ảnh này, nếu có."""
        if not (it.extra or {}).get("compose"):
            return None
        p = compose.doc_path_for(it.path)
        return p if os.path.isfile(p) else None

    def flicker_scan(self):
        """Dò nháy đèn cả thư mục (có thanh tiến trình); lọc ở ô Hiện: "Bị nháy đèn"."""
        if self.catalog and not self.flicker.detect(self.model.items, progress=True):
            n = sum(map(flicker.flagged, self.model.items))
            self.statusBar().showMessage(f"Đã dò hết. {n} ảnh bị nháy đèn chưa khử." if self.model.items else "Chưa có ảnh nào.", 6000)

    def make_job(self, it, es, opts=None, dst=""):
        """Gói việc xuất một ảnh cho pipeline (dùng chung cho xuất thật và xem trước ở tab Export)."""
        opts = opts or self.effective()
        edit = it.edit if es["use_edit"] else {}
        if not es["use_sdn"]:
            edit = {k: v for k, v in (edit or {}).items() if k != "sd_amt"}
        auto = es["use_edit"] and self.item_auto(it)
        mark, logo = None, False
        if es["watermark_on"]:
            if es["watermark"] == "auto":
                logo = self.item_logo(it, opts)            # logo CES theo Cài đặt
            elif self._ov(it, "logo", True):               # ảnh này không bị tắt logo riêng
                mark = self.watermark_spec(es["watermark"])
        return {"src": it.path, "dst": dst, "crop": it.crop if es["use_crop"] else None, "auto": auto,
                "edit": retouch.for_export(edit, es) if es["use_edit"] else {}, "logo": logo,
                "target": self.target_for(it) if auto else None, "config": self.cfg, "export": es, "watermark": mark,
                "logo_path": self.logo_path(), "cam": self.cam_of(it) if es["use_edit"] else None,
                "compose": self.compose_of(it) if es["use_design"] else None,
                "iptc": it.extra.get("iptc") if it.extra.get("iptc_local") else None}

    def export_queue(self, jobs):
        """jobs: [(ảnh, thiết lập)] xuất lần lượt (nhiều preset cùng lúc ở tab Export)."""
        self.__dict__.setdefault("_ex_queue", []).extend(jobs)
        self._ex_next()

    def _ex_next(self):
        q = self.__dict__.get("_ex_queue") or []
        while q and not self.n_exporting and not self.__dict__.get("_ex_measuring"):
            items, es = q.pop(0)
            self.export_items(items, force=True, es=es)

    def export_items(self, items, opts=None, force=False, es=None):
        """Xuất ảnh. force=True: người dùng bấm xuất (hỏi khi trùng tên file); False: tự xuất theo ô người dùng đã bật.
        es: thiết lập của tab Export (mặc định: lần trước)."""
        if not self.catalog or not items:
            return
        opts = opts or self.effective()
        es = exporter.settings(es, self.cfg["output"]) if es else self.export_settings()
        for svc, todo, what in ((self.flicker, self.flicker.unmeasured(items), "Dò nháy đèn"),
                                (self.sdn, self.sdn.pending(items) if es["use_sdn"] else [], "AI khử nhiễu, phục hồi nét"),
                                (self.masks, self.masks.pending(items), "Nhận diện người (Masking, Nắn dáng)")) if es["use_edit"] else ():
            if todo:                               # đã bật (copy, sync, preset) nhưng chưa chạy: làm xong mới xuất
                self.log(f"{what} {len(todo)} ảnh trước khi xuất")
                self._ex_measuring = what

                def go():
                    self._ex_measuring = False
                    self.export_items(items, opts, force, es)
                    self._ex_next()
                svc.fill(todo, then=go, **({"again": True} if svc is self.sdn else {}))
                return
        plan = self._plan_export([it for it in items if it.status != "exporting"], es, interactive=force)
        if not plan:
            return
        if es["use_edit"]:
            self.taste.learn(items, agree=1.0)           # ảnh đem giao là ảnh đã ưng
        if self.n_exporting == 0:
            self._act("ex").update(total=0, done=0, err=0, cancel=0)
        self._act("ex")["total"] += len(plan)
        self._act_kick()
        futs = self.__dict__.setdefault("_ex_futs", {})
        if force and (es["after"] != "nothing" or es["ftp"] or es["beep"]):
            self._export_batch = {"left": {it.path for it, _d in plan}, "dirs": [], "files": [],
                                  "after": es["after"], "app": es["app_path"], "ftp": es["ftp"], "beep": es["beep"]}
        if force and es["retouch_on"] and es["use_edit"]:
            self.log(f"Retouch khi xuất: {retouch.export_summary(es)}")
        jobs = [(it, dst, self.make_job(it, es, opts, dst)) for it, dst in plan]
        cost = [pipeline.export_cost(job, it.width or 6000, it.height or 4000) for it, _dst, job in jobs]
        side_by_side = self.pool.fit(max(cost), len(jobs))
        for (it, _dst, job), mb in zip(jobs, cost):
            job["threads"] = max(1, self.pool.workers // side_by_side)       # ít ảnh một lúc: mỗi ảnh được nhiều nhân hơn
            it.extra.pop("stale", None)
            it.status = "exporting"
            self.n_exporting += 1
            self.model.changed(it.path)
            fut = self.pool.submit(pipeline.export_job, job, now=True, mb=mb)          # trước cả FULL AUTO đang chạy dở
            path = it.path

            futs[path] = fut

            def done(f, path=path):
                if f.cancelled():
                    self.bridge.exported.emit(path, None, CANCELLED)
                    return
                try:
                    self.bridge.exported.emit(path, f.result(), "")
                except Exception as e:  # noqa: BLE001
                    self.bridge.exported.emit(path, None, sysmem.explain(e))
            fut.add_done_callback(done)

    @steady
    def on_exported(self, path, info, err):
        """Một ảnh xuất xong (hoặc lỗi, hoặc bị huỷ): cập nhật tiến độ, trạng thái ảnh, và cả loạt nếu đây là ảnh cuối."""
        self.n_exporting = max(0, self.n_exporting - 1)
        self.__dict__.get("_ex_futs", {}).pop(path, None)
        self._count_done("ex", err)
        if not self.n_exporting and self.__dict__.get("_ex_queue"):
            QTimer.singleShot(0, self._ex_next)
        it = self.catalog.by_path.get(path) if self.catalog else None
        if not it:
            return
        batch = self.__dict__.get("_export_batch")
        mine = bool(batch) and path in batch["left"]
        if mine:
            batch["left"].discard(path)
        if err == CANCELLED:
            it.status = "exported" if it.export_path else "ready"
            it.message = "Đã huỷ xuất"
            self.model.changed(path)
            return
        if err:
            it.status = "error"
            it.message = "Xuất lỗi: " + err
            self.log(f"LỖI xuất {it.name}: {err}")
        else:
            it.status = "exported"
            it.export_path = info["dst"]
            it.message = ""
            self.log(f"Đã xuất {it.name} → {os.path.basename(info['dst'])} ({info.get('t')}s)")
            if self.k_ftp.isChecked() or (mine and batch.get("ftp")):
                self.upload_items([it])
            if mine:
                batch["dirs"].append(os.path.dirname(info["dst"]))
                batch["files"].append(info["dst"])
        if mine and not batch["left"]:
            self._export_batch = None
            self._after_export(batch)
        self.catalog.dirty = True
        self.model.changed(path)
        if path == self.current_path:
            self.update_info()

    def _count_done(self, key, err):
        """Thêm một việc đã xong vào dòng tiến độ `key` ở góc trái thanh trên."""
        c = self._act(key)
        c["done"] += 1
        c["cancel"] += err == CANCELLED
        c["err"] += bool(err) and err != CANCELLED
        self._act_kick()

    def _after_export(self, batch):
        """Cả loạt xuất xong: kêu bíp, mở thư mục hoặc mở bằng app khác, theo lựa chọn ở tab Export."""
        if batch["beep"]:
            QApplication.beep()
            QApplication.alert(self)
        if batch.get("after") == "explorer" and batch["dirs"]:
            QDesktopServices.openUrl(QUrl.fromLocalFile(batch["dirs"][-1]))
        elif batch.get("after") == "app" and batch.get("app") and batch["files"]:
            if not all([host.open_with(batch["app"], some) for some in exporter.handfuls(batch["files"])]):
                self.log(f"Không mở được ứng dụng {batch['app']}")

    # ------------------------------------------------------------ FTP
    def ftp_settings(self):
        d = FtpDialog(self.cfg["ftp"], self)
        if d.exec():
            self.cfg["ftp"] = d.value()
            self.save_cfg()
            self.log("Đã lưu cài đặt FTP")

    def upload_items(self, items):
        if not self.cfg["ftp"].get("host"):
            QMessageBox.warning(self, "FTP", "Chưa cài đặt máy chủ FTP (bấm nút FTP...).")
            return
        n = 0
        for it in items:
            if it.export_path and os.path.exists(it.export_path) and it.ftp not in ("queued", "uploading"):
                it.ftp = "queued"
                if self.n_ftp == 0:
                    self._act("ftp").update(total=0, done=0, err=0, cancel=0)
                self._act("ftp")["total"] += 1
                self._act_kick()
                self.uploader.put(it.path, it.export_path)
                self.n_ftp += 1
                n += 1
                self.model.changed(it.path)
        if n == 0 and items:
            self.log("Không có ảnh đã xuất trong số ảnh chọn để upload")

    @steady
    def on_ftp(self, key, status, msg):
        it = self.catalog.by_path.get(key) if self.catalog else None
        if status in ("done", "error"):
            self.n_ftp = max(0, self.n_ftp - 1)
            c = self._act("ftp")
            c["done"] += 1
            c["err"] += status == "error"
            self._act_kick()
        if not it:
            return
        it.ftp = status
        it.message = msg
        if status == "done":
            self.log(f"FTP ✓ {it.name}")
        elif status == "error":
            self.log(f"FTP LỖI {it.name}: {msg}")
        self.catalog.dirty = True
        self.model.changed(key)
        if key == self.current_path:
            self.update_info()
