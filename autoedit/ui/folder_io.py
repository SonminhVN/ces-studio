"""Mở thư mục làm việc và quét Live Ingest ở luồng nền.

Thư mục trên ổ mạng / thẻ nhớ có thể mất cả phút để đọc vài nghìn ảnh, nên luồng giao diện không được tự chạm vào file:
luồng nền liệt kê, đọc EXIF (nhiều file cùng lúc) rồi gửi từng gói qua hàng đợi; giao diện nhận dần, ảnh hiện tới đâu
lọc được tới đó."""
from __future__ import annotations

import os
import queue
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from autoedit.library.catalog import READERS, Catalog, read_metas

CHUNK = 48             # số ảnh mỗi gói gửi về giao diện
STEP = 200             # mỗi lần thêm vào lưới nhiều nhất chừng này ảnh (khoảng 0,1 giây)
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
    def leave_photos(self):
        """Rời thư mục đang mở: không tab nào còn giữ ảnh của nó (chỉnh tiếp vào ảnh đó là chỉnh vào chỗ không ai lưu)."""
        self.current_path = None
        self.model.set_items([])
        self.preview_cache.clear()
        self.thumbs.cache.clear()
        self.develop_tab.load_item(None)
        self.retouch_tab.drop_session()
        if self.retouch_tab.tab:
            self.retouch_tab.tab.load_item(None)
        self.edit_module.load_item(None)
        self.refresh_preview()

    def pick_first(self):
        """Chưa chọn ảnh nào mà lưới đã có ảnh: chọn ảnh đầu, để khung xem và Develop không trống."""
        if self.current_item() is None and self.proxy.rowCount():
            self.view.setCurrentIndex(self.proxy.index(0, 0))

    def open_folder(self, folder):
        """Mở thư mục làm việc. Đọc catalog và quét file chạy ở luồng nền, kết quả về dần qua _handle()."""
        self.stop_tether()
        self.taste.flush()
        self.caption_bar.save()
        old, self.catalog = self.catalog, None
        self._fgen += 1
        gen, prev = self._fgen, self._fthread
        self.drop_analysis()
        self.cfg["app"]["incoming"] = folder
        self.remember_folder(folder)
        if not self.cfg["app"].get("output"):
            self.cfg["app"]["output"] = os.path.join(folder, "_XUAT")
        self.save_cfg()
        self.leave_photos()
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
                cat = Catalog(folder, self.live_cfg().get("raw_jpg", "raw"))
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
        threads = 2
        for i in range(0, len(paths), CHUNK):
            if gen != self._fgen:
                return
            part, t = paths[i:i + CHUNK], time.perf_counter()
            metas = read_metas(part, threads)
            # ổ mạng: phần lớn là chờ, đọc nhiều file cùng lúc; ổ nhanh: 2 luồng là đủ, nhiều hơn chỉ giành lượt của giao diện
            threads = READERS if time.perf_counter() - t > .003 * len(part) else 2
            self._send(gen, kind, [(p, m) for p, m in zip(part, metas) if m is not None])      # None: file biến mất giữa chừng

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
        """Nhận từng phần kết quả của luồng mở thư mục. gen cũ = người dùng đã mở thư mục khác, bỏ qua."""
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
            self.analyze_new(self.catalog.items)       # ảnh chưa phân tích xong lần trước
            self.fill_collections()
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
            self.pick_first()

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
        """[(đường dẫn, thông tin EXIF)] -> thêm vào catalog + lưới (và phân tích ngay nếu đang cần)."""
        cat = self.catalog
        items = [cat.add(p, m) for p, m in sorted(metas, key=lambda t: (t[1]["capture"], t[0])) if p not in cat.by_path]
        if items:
            with self.hold_view():                     # không đổi ảnh đang chọn, không cuộn
                self.model.append(items)
            if self.tag_later:
                self._tag_locked()
            gone, cat.replaced = cat.replaced, []
            if gone:                                   # RAW vừa tới thay chỗ tấm JPG cùng tên
                self.remove_items(gone)
            if self.live_cfg().get("subdirs") == "tabs":
                self.refresh_sess_tabs()
            self.analyze_new(items)
        return items

    def ingest(self, paths, metas=None):
        """Thêm vài ảnh ngay (kết quả ghép ảnh, ảnh Live Ingest vừa chép xong)."""
        metas = metas or [(p, m) for p, m in zip(paths, read_metas(paths)) if m is not None]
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
        self.quick_dev.next_full()                     # ảnh tới trong lúc lượt FULL AUTO trước chưa xong
        if not self.catalog or self._opening is not None or (self._poll_thread and self._poll_thread.is_alive()):
            return
        lc, cat, gen, out = dict(self.live_cfg()), self.catalog, self._fgen, self.cfg["app"].get("output")
        trusted, self.ftp_ready = self.ftp_ready, set()          # vừa tải từ FTP: chắc chắn đã đủ
        pend = getattr(cat, "pending", None)
        pend = {} if pend is None else pend
        cat.pending = pend

        def settled(key, p):
            try:
                sz = os.path.getsize(p)
            except OSError:
                return False
            if sz > 0 and (not settle or p in trusted or pend.get(key) == sz):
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
            chg = [p for p in changed or [] if settled("chg|" + p, p)]
            chg = [(p, m) for p, m in zip(chg, read_metas(chg)) if m is not None]
            ready = [p for p in cands if settled(p, p)]
            if chg:
                self._send(gen, "poll", [], chg)
            for i in range(0, len(ready), CHUNK):
                part = ready[i:i + CHUNK]
                self._send(gen, "poll", [(p, m) for p, m in zip(part, read_metas(part)) if m is not None], [])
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
            self.analyze_new([it])
            with self.hold_view():
                self.model.changed(p)
            self.copy_new([p])
            self.log(f"Live Ingest: {it.name} vừa được chép đè (ảnh mới cùng tên) — đã đọc lại")
        if ready:
            items = self.ingest([], ready)
            self.pick_first()                          # ảnh đầu tiên của buổi chụp
            if self.tether is not None:
                self.tether.arrived(items)
            if items:
                self.copy_new([i.path for i in items])
                self.quick_dev.live_arrived(items)     # các ô "Tự ... cho ảnh Live Ingest" của Quick Develop
