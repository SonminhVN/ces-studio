"""Mở thư mục làm việc và quét Live Ingest ở luồng nền.

Thư mục trên ổ mạng / thẻ nhớ có thể mất cả phút để đọc vài nghìn ảnh, nên luồng giao diện không được tự chạm vào file:
luồng nền liệt kê, đọc EXIF (nhiều file cùng lúc) rồi gửi từng gói qua hàng đợi; giao diện nhận dần, ảnh hiện tới đâu
lọc được tới đó."""
from __future__ import annotations

import itertools
import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, Signal

from autoedit.library.catalog import Catalog, read_meta_st

CHUNK = 48             # số ảnh mỗi gói gửi về giao diện
STEP = 200             # mỗi lần thêm vào lưới nhiều nhất chừng này ảnh (khoảng 0,1 giây)
READERS = 12           # số file đọc EXIF cùng lúc (ổ mạng: phần lớn thời gian là chờ)
WAIT = .35             # thư mục nhỏ đọc xong trong chừng này giây thì mở luôn một lần, không hiện dần


class _Wake(QObject):
    sig = Signal()


class FolderMixin:
    def _init_folder_io(self):
        self._fq = queue.Queue()
        self._fgen = 0                     # đổi thư mục -> tăng, gói của lần cũ bị bỏ
        self._opening = None               # {"total", "done", "items", "wait"} trong lúc đang mở
        self._fthread = None
        self._poll_thread = None
        self._fwake = _Wake()
        self._fwake.sig.connect(self._drain)
        self._fwoken = False               # đã hẹn _drain: gói tới thêm không hẹn nữa (tránh dồn cục)
        self._fshown = 0.0

    def _send(self, gen, kind, *data):
        self._fq.put((gen, kind, data))
        if self._fwoken:
            return
        self._fwoken = True
        try:
            self._fwake.sig.emit()
        except RuntimeError:               # app đang đóng
            pass

    # ------------------------------------------------------------ mở thư mục
    def open_folder(self, folder):
        self.caption_bar.save()
        self.retouch_tab.drop_session()
        old, self.catalog = self.catalog, None
        self._fgen += 1
        gen, prev = self._fgen, self._fthread
        self.drop_analysis()
        self.cfg["app"]["incoming"] = folder
        rec = [f for f in self.cfg["app"].get("recent", []) if f != folder]
        self.cfg["app"]["recent"] = [folder] + rec[:7]
        if not self.cfg["app"].get("output"):
            self.cfg["app"]["output"] = os.path.join(folder, "_XUAT")
        self.save_cfg()
        self.model.set_items([])
        self.thumbs.cache.clear()
        self.preview_cache.clear()
        self.bursts.clear()
        self.setWindowTitle(f"{self.APP_TITLE} — {folder}")
        self._opening = {"total": 0, "done": 0, "items": [], "wait": [], "folder": folder}
        out, recursive = self.cfg["app"].get("output"), self.live_cfg().get("subdirs") != "top"

        def work():
            if prev is not None:
                prev.join()
            if old is not None:
                try:
                    old.save()
                except OSError as e:
                    self._send(gen, "log", f"Không lưu được catalog: {e}")
            if gen != self._fgen:
                return
            try:
                cat = Catalog(folder)
                new = cat.scan(exclude_dirs=[out], recursive=recursive)
            except Exception as e:  # noqa: BLE001  (ổ mạng rớt giữa chừng: báo, app vẫn chạy)
                self._send(gen, "fail", f"Không đọc được thư mục {folder}: {e}")
                return
            self._send(gen, "cat", cat, len(new))
            self._read(gen, sorted(new), "chunk")
            self._send(gen, "end")
        self._fthread = threading.Thread(target=work, daemon=True, name="open-folder")
        self._fthread.start()
        t = time.monotonic() + WAIT
        while self._opening is not None and (left := t - time.monotonic()) > 0:
            try:
                self._handle(*self._fq.get(timeout=left))
            except queue.Empty:
                break
            if self._opening is not None and self._opening["total"] > STEP:
                break                              # thư mục lớn: trả giao diện ngay, ảnh hiện dần
        self._show_opening()
        if self._opening is not None and not self._fq.empty():
            QTimer.singleShot(0, self._drain)

    def _read(self, gen, paths, kind):
        """Đọc EXIF song song, gửi từng gói theo đúng thứ tự đường dẫn."""
        if not paths:
            return
        t = time.perf_counter()
        first = [read_meta_st(p) for p in paths[:8]]
        # ổ mạng: phần lớn là chờ, đọc nhiều file cùng lúc; ổ nhanh: 2 luồng là đủ, nhiều hơn chỉ giành lượt của giao diện
        slow = time.perf_counter() - t > .006 * len(first)
        with ThreadPoolExecutor(READERS if slow else 2, thread_name_prefix="exif") as ex:
            for i in range(0, len(paths), CHUNK * 4):
                if gen != self._fgen:
                    return
                part, buf = paths[i:i + CHUNK * 4], []
                done = first if i == 0 else []
                for p, m in zip(part, itertools.chain(done, ex.map(read_meta_st, part[len(done):]))):
                    if m is not None:                  # None: file biến mất giữa chừng
                        buf.append((p, m))
                    if len(buf) >= CHUNK:
                        self._send(gen, kind, buf)
                        buf = []
                if buf:
                    self._send(gen, kind, buf)

    def _drain(self):
        """Nhận gói ở luồng giao diện, mỗi lượt tối đa ~25 ms để chuột và cuộn vẫn mượt."""
        t = time.perf_counter()
        self._fwoken = False
        while time.perf_counter() - t < .025:
            try:
                m = self._fq.get_nowait()
            except queue.Empty:
                return
            self._handle(*m)
        self._fwoken = True
        QTimer.singleShot(8, self._drain)          # nhường một nhịp cho chuột / vẽ lại

    def _handle(self, gen, kind, data):
        if kind == "log":
            self.log(data[0])
            return
        if gen != self._fgen:
            return
        op = self._opening
        if kind == "cat" and op is not None:
            self.catalog, op["total"] = data
            self.model.set_items(self.catalog.items)
            self.log(f"Mở thư mục: {self.catalog.folder}  ({len(self.catalog.items)} ảnh trong catalog)")
            for it in self.catalog.items:              # ảnh chưa phân tích xong lần trước
                if it.status == "new" or not it.analysis:
                    self.submit_analysis(it)
            self.apply_live_mode()
            self._show_opening()
        elif kind == "chunk" and op is not None and self.catalog:
            op["wait"] += data[0]
            op["done"] += len(data[0])
            if time.monotonic() - self._fshown > .25:     # gom gói: lưới sắp lại tối đa 4 lần mỗi giây
                self._flush_chunks()
                self._show_opening()
        elif kind in ("end", "fail"):
            if op is not None and len(op["wait"]) > STEP:      # còn nhiều: thêm từng phần, nhường nhịp cho giao diện
                self._flush_chunks()
                self._fq.put((gen, kind, data))
                return
            self._flush_chunks()
            self._finish_open(data[0] if data else "")
        elif kind == "poll" and self.catalog:
            self._poll_result(*data)

    def _flush_chunks(self):
        op = self._opening
        if op is not None and op["wait"] and self.catalog:
            metas, op["wait"] = op["wait"][:STEP], op["wait"][STEP:]
            op["items"] += self.add_photos(metas)

    def _show_opening(self):
        op = self._opening
        self._fshown = time.monotonic()
        if op is not None:
            text = f"Đang đọc thư mục   {op['done']} / {op['total']}" if op["total"] else "Đang đọc thư mục…"
            self.header.activity.set_task("open", text, op["done"], op["total"], cancellable=False)

    def _finish_open(self, err):
        op, self._opening = self._opening, None
        if op is None:
            return
        items = op["items"]
        self.header.activity.finish("open", "Không đọc được thư mục" if err else f"Đã mở {len(self.model.items)} ảnh")
        if err:
            self.log(err)
        if items:                                      # thứ tự ingest = thứ tự chụp, như khi đọc một lần
            for seq, it in zip(sorted(i.seq for i in items), sorted(items, key=lambda i: (i.capture, i.path))):
                it.seq = seq
            if self.proxy.sort_key == "ingest":
                self.proxy.invalidate()
            self._apply_ingest_preset(items)
            self.view.viewport().update()
            self.log(f"Ingest {len(items)} ảnh mới (có sẵn trong thư mục)")
        if self.catalog:
            self.apply_live_mode()
            self.act_live.setChecked(True)

    def stop_folder_io(self, wait=False):
        """Bỏ việc đọc đang dở (đóng thư mục / thoát app). wait: chờ ghi xong catalog cũ."""
        self._fgen += 1
        if self._opening is not None:
            self._opening = None
            self.header.activity.finish("open", "Đã dừng đọc thư mục")
        if wait and self._fthread is not None:
            self._fthread.join(60)

    # ------------------------------------------------------------ thêm ảnh
    def add_photos(self, metas):
        """[(đường dẫn, thông tin EXIF)] -> thêm vào catalog + lưới và đưa đi phân tích."""
        cat = self.catalog
        items = [cat.add(p, m) for p, m in sorted(metas, key=lambda t: (t[1]["capture"], t[0])) if p not in cat.by_path]
        if items:
            with self.hold_view():                     # không đổi ảnh đang chọn, không cuộn
                self.model.append(items)
            if self.live_cfg().get("subdirs") == "tabs":
                self.refresh_sess_tabs()
            for it in items:
                self.submit_analysis(it)
        return items

    def ingest(self, paths, metas=None):
        """Thêm vài ảnh ngay (kết quả ghép ảnh, ảnh Live Ingest vừa chép xong)."""
        metas = metas or [(p, m) for p in paths if (m := read_meta_st(p)) is not None]
        if not metas or not self.catalog:
            return []
        items = self.add_photos(metas)
        if items:
            self._apply_ingest_preset(items)
            self.view.viewport().update()
            self.log(f"Ingest {len(items)} ảnh mới")
        return items

    # ------------------------------------------------------------ Live Ingest
    def poll_ingest(self, settle=True):
        """Quét thư mục ở luồng nền. settle: chỉ nhận file có cỡ không đổi qua hai lần quét (đã chép xong)."""
        if not self.catalog or self._opening is not None or (self._poll_thread and self._poll_thread.is_alive()):
            return
        lc, cat, gen, out = dict(self.live_cfg()), self.catalog, self._fgen, self.cfg["app"].get("output")
        pend = getattr(cat, "pending", None)
        pend = {} if pend is None else pend
        cat.pending = pend

        def settled(key, p):
            try:
                sz = os.path.getsize(p)
            except OSError:
                return False
            if sz > 0 and (not settle or pend.get(key) == sz):
                pend.pop(key, None)
                return True
            pend[key] = sz
            return False

        def work():
            changed = [] if lc.get("dup", "update") == "update" else None
            try:
                cands = cat.scan(exclude_dirs=[out], recursive=lc.get("subdirs") != "top", changed=changed)
            except (OSError, RuntimeError):            # ổ mạng rớt / catalog vừa đổi: đợi lần quét sau
                return
            chg = [(p, m) for p in changed or [] if settled("chg|" + p, p) and (m := read_meta_st(p)) is not None]
            ready = [p for p in cands if settled(p, p)]
            if chg:
                self._send(gen, "poll", [], chg)
            with ThreadPoolExecutor(READERS) as ex:
                for i in range(0, len(ready), CHUNK):
                    ms = [(p, m) for p, m in zip(ready[i:i + CHUNK], ex.map(read_meta_st, ready[i:i + CHUNK])) if m is not None]
                    self._send(gen, "poll", ms, [])
        self._poll_thread = threading.Thread(target=work, daemon=True, name="live-ingest")
        self._poll_thread.start()

    def _poll_result(self, ready, changed):
        for p, m in changed:                           # ảnh cùng tên bị chép đè, đã chép xong
            it = self.catalog.by_path.get(p)
            if it is None:
                continue
            self.catalog.refresh(it, m)
            self.thumbs.invalidate(p)
            self.preview_cache.clear()
            self.submit_analysis(it)
            with self.hold_view():
                self.model.changed(p)
            self.copy_new([p])
            self.log(f"Live Ingest: {it.name} vừa được chép đè (ảnh mới cùng tên) — cập nhật và phân tích lại")
        if ready:
            items = self.ingest([], ready)
            if items:
                self.copy_new([i.path for i in items])
                if self.live_cfg().get("ai_tone"):     # Quick Develop: "Tự AI Auto Tone cho ảnh Live Ingest"
                    self.quick_dev.run_tone(items, "AI Auto Tone (Live Ingest)")
