"""Mixin của MainWindow: mở cửa sổ Ingest, chép ảnh ở nền, nhận ra thẻ nhớ khi cắm hoặc khi mở nhầm bằng "Mở thư mục"."""
from __future__ import annotations

import os
import threading

from PySide6.QtCore import QObject, QStandardPaths, Signal
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from autoedit.library import cards, copier, ingest


class _Sig(QObject):
    card = Signal(str)
    begin = Signal(object, str)
    step = Signal(object, int, int, float)
    end = Signal(object)


class IngestMixin:
    def setup_ingest(self):
        self.ing_sig = _Sig(self)
        self.ing_sig.card.connect(self.on_card)
        self.ing_sig.begin.connect(self._ingest_begin)
        self.ing_sig.step.connect(self._ingest_step)
        self.ing_sig.end.connect(self._ingest_end)
        self.ing_jobs, self.ing_dialog = [], None
        self.tag_later = set()                           # ảnh khoá (Protect) sắp vào lưới: Tag sẵn
        self.card_watch = cards.CardWatch(self.ing_sig.card.emit)
        self.card_watch.start()

    # ------------------------------------------------------------ thiết lập
    def ingest_cfg(self):
        c = self.cfg.get("ingest")
        if c is None:                                    # lần đầu: lấy lại lựa chọn của cửa sổ Ingest cũ
            a = self.cfg["app"]
            c = self.cfg["ingest"] = {"dest2_on": bool(a.pop("ingest_copy_on", False)), "dest2": a.pop("ingest_copy_to", "") or ""}
            if not a.pop("ingest_by_date", True):
                c["into"] = "direct"
            src = a.pop("ingest_src", "")
            if src and not cards.card_of(src):
                c["folders"] = [src]
        return c

    def ingest_dest(self):
        """Nơi lưu gợi ý khi chưa từng chọn: thư mục đang mở (nếu trên máy), không thì Pictures."""
        now = self.catalog.folder if self.catalog else self.cfg["app"].get("incoming", "")
        return now if now and os.path.isdir(now) and not cards.card_of(now) else os.path.normpath(
            QStandardPaths.writableLocation(QStandardPaths.PicturesLocation))

    def ingest_ledger(self):
        d = self.__dict__
        if "_ing_ledger" not in d:
            self._ing_ledger = ingest.Ledger(os.path.join(self.preset_dir, "da_nhap.txt"))
        return self._ing_ledger

    def ingest_options(self, v):
        """Thiết lập của cửa sổ Ingest -> tuỳ chọn cho ingest.Job."""
        tpl = (self.cfg.get("caption_templates") or {}).get(v.get("iptc_tpl")) if v.get("iptc_on") else None
        return {**v, "dest": os.path.normpath(v["dest"]) if v.get("dest") else "",
                "dest2": os.path.normpath(v["dest2"]) if v.get("dest2_on") and v.get("dest2") else "", "iptc": tpl or {}}

    # ------------------------------------------------------------ mở
    def choose_folder(self):
        p = QFileDialog.getExistingDirectory(self, "Mở thư mục làm việc", self.cfg["app"].get("incoming", ""))
        if p:
            self.open_or_ingest(p)

    def open_or_ingest(self, folder):
        """Thư mục trên máy: mở luôn. Thư mục trên thẻ nhớ: mở cửa sổ Ingest (vẫn có nút mở thẳng trên thẻ)."""
        card = cards.card_of(folder)
        if card:
            self.open_ingest(source=os.path.normpath(folder), card=card)
        else:
            self.open_folder(folder)

    def ingest_selection(self):
        """Ingest từ ảnh đang chọn: chép RAW, JPG, XMP của các ảnh này sang nơi khác."""
        items = self.selected_items()
        if not items:
            self.log("Chưa chọn ảnh nào để Ingest")
            return
        self.open_ingest(files=[p for it in items for p in (it.path, *self.catalog.mates(it.path))])

    def open_ingest(self, _checked=False, source="", card="", files=None):
        from autoedit.ui.culling.ingest_dialog import IngestDialog
        if self.ing_dialog is not None:
            self.ing_dialog.raise_()
            return
        d = self.ing_dialog = IngestDialog(self, source, card, files)
        try:
            ok = d.exec()
        finally:
            self.ing_dialog = None
        if d.open_card:
            self.open_folder(source)
        elif ok:
            self.run_ingest(d.shots, d.options(), d.server)

    def on_card(self, root):
        """Có thẻ nhớ vừa cắm vào."""
        c = self.ingest_cfg()
        self.log(f"Thấy thẻ nhớ {cards.label(root)}")
        if self.ing_dialog is not None:
            self.ing_dialog.cards_changed()
        elif self.learn is not None:
            pass                                   # đang học trên ảnh demo: không chen ngang
        elif c.get("auto") and c.get("dest"):
            self._auto_ingest(root)
        elif c.get("watch", True) and self.isVisible() and QApplication.activeModalWidget() is None:
            self.open_ingest(card=root)

    def _auto_ingest(self, root):
        """Tự chép khi cắm thẻ, theo thiết lập đã nhớ."""
        o = self.ingest_options(self.ingest_cfg())
        shots = ingest.scan([root], o.get("kind", "all"), o.get("lock", "all"))
        if o.get("only_new", True):
            shots = ingest.only_new(shots, self.ingest_ledger())
        if shots:
            if self.catalog and not copier.inside(o["dest"], self.catalog.folder):
                o["open"] = "never"                # đang làm việc ở thư mục khác: chép ngầm, không đổi thư mục đang mở
            self.run_ingest(shots, o)
        else:
            self.log(f"Thẻ {cards.label(root)} không có ảnh mới")

    # ------------------------------------------------------------ chép
    def run_ingest(self, shots, o, server=None):
        """server: máy chủ FTP chứa các ảnh này, None khi ảnh ở thẻ nhớ hoặc trong máy."""
        try:
            for d in filter(None, (o["dest"], o.get("dest2"))):
                os.makedirs(d, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "Ingest", f"Không tạo được thư mục: {e}")
            return
        if not self.ing_jobs:
            self._act("ing").update(total=0, done=0, err=0, cancel=0)
        sig = self.ing_sig
        job = ingest.Job(shots, o, ledger=self.ingest_ledger(), guard=self._copy_guard(), server=server, conns=self.ftp_in_cfg().get("conns", 3))
        job.begin = lambda folder: sig.begin.emit(job, folder)
        job.progress = lambda n, total, b, size, _name: sig.step.emit(job, n, total, b / max(size, 1))
        job.shown, job.frac = 0, 0.0
        self.ing_jobs.append(job)
        self._act("ing")["total"] += len(shots)

        def work():
            job.run()
            sig.end.emit(job)
        job.thread = threading.Thread(target=work, daemon=True, name="ingest")
        job.thread.start()
        self._act_kick()

    def _show_folder(self, folder):
        """Mở lưới ở nơi vừa chép ảnh vào (đang mở sẵn thì chỉ bật nhận ảnh mới)."""
        if self.catalog and copier.inside(folder, self.catalog.folder):
            self.act_live.setChecked(True)
        else:
            os.makedirs(folder, exist_ok=True)
            self.open_folder(folder)

    def _ingest_begin(self, job, folder):
        job.folder = folder
        self.log(f"Ingest: chép {len(job.shots)} ảnh vào {folder}")
        how = job.o.get("open", "during")
        if how == "during":
            self._show_folder(folder)
        elif how == "never":
            self.remember_folder(folder)
            self.statusBar().showMessage(f"Đang chép ảnh từ thẻ vào {folder}. Mở xem bằng File → Mở gần đây", 8000)

    def _ingest_step(self, job, n, _total, frac):
        c = self._act("ing")
        c["done"] += n - job.shown
        job.shown, job.frac = n, frac
        self._act_kick()

    def _ingest_end(self, job):
        if job not in self.ing_jobs:
            return
        self.ing_jobs.remove(job)
        c = self._act("ing")
        left = len(job.shots) - job.done - job.skipped - sum(not e.startswith("bản sao ") for e in job.errors)
        c["cancel"] += max(0, left)
        c["err"] += len(job.errors)
        self._act_kick()
        self.log("Ingest: " + ingest.summary(job))
        self.tag_later.update(job.locked)
        if job.o.get("open") == "after" and job.out:
            self._show_folder(job.folder)
        elif self.catalog and self.act_live.isChecked():
            self.poll_ingest(settle=False)
        self._tag_locked()
        if len(job.errors) > 0:
            where, what = ("máy chủ", "mạng và ổ đĩa") if job.pool else ("thẻ", "ổ đĩa")
            QMessageBox.warning(self, "Ingest", f"{ingest.summary(job)}\n\nẢnh trên {where} vẫn còn nguyên. Hãy kiểm tra {what} rồi Ingest lại, "
                                "app chỉ chép phần còn thiếu.")

    def _tag_locked(self):
        """Ảnh được khoá (Protect) trên máy ảnh: Tag sẵn trong lưới."""
        cat = self.catalog
        got = [p for p in self.tag_later if cat and p in cat.by_path]
        for p in got:
            self.tag_later.discard(p)
            cat.by_path[p].tag = True
            self.model.changed(p)
        if got:
            cat.dirty = True

    def ingest_part(self):
        """Phần của các ảnh đang chép dở (tính theo dung lượng), để thanh tiến trình không đứng yên khi tải ảnh nặng."""
        return sum(min(max(0.0, j.frac * len(j.shots) - j.shown), len(j.shots) - j.shown) for j in self.ing_jobs)

    def ingest_left(self):
        """Số ảnh chưa chép xong."""
        return sum(len(j.shots) - j.shown for j in self.ing_jobs)

    def stop_ingest(self, wait=False):
        """Dừng sau khi chép nốt ảnh đang dở. wait: đợi tới lúc đó (thoát app)."""
        for j in self.ing_jobs:
            j.stop()
        for j in self.ing_jobs if wait else ():
            j.thread.join(60)
