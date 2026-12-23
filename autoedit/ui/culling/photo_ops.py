"""Mixin của MainWindow: giữ yên ảnh đang chọn khi có việc nền, chép ảnh sang thư mục khác, caption, preset khi nhập."""
from __future__ import annotations

import functools
import os
from contextlib import contextmanager

from PySide6.QtCore import QPersistentModelIndex, QPoint, QThreadPool, QTimer, QUrl, QVariantAnimation
from PySide6.QtGui import QDesktopServices

from autoedit.engine import develop, raw
from autoedit.library import copier, iptc
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import ItemRole


def steady(fn):
    """Việc chạy nền (ảnh mới tới, phân tích xong, xuất xong...): không làm đổi ảnh đang chọn, không làm trôi lưới."""
    @functools.wraps(fn)
    def run(self, *a, **k):
        with self.hold_view():
            return fn(self, *a, **k)
    return run


class PhotoOpsMixin:
    # ------------------------------------------------------------ giữ yên ảnh đang chọn
    @contextmanager
    def hold_view(self):
        px = self.proxy
        if px.holding:                          # đang giữ rồi (hàm lồng nhau)
            yield
            return
        big = getattr(self, "big", None)
        views = [v for v in (self.view, self.develop_tab.film, self.edit_module.film, big and big.film) if v is not None]
        if self.retouch_tab.tab:
            views.append(self.retouch_tab.tab.film)
        marks = [m for m in map(self._anchor, views) if m]
        it = self.current_item()
        px.holding, px.pinned = True, it or px.pinned
        try:
            yield
        finally:
            px.holding = False
            if px.pinned is not None and px.accepts(px.pinned):
                px.pinned = None                # vẫn hợp bộ lọc: không cần ghim
            for v, idx, pos, horizontal in marks:
                if idx.isValid():
                    r = v.visualRect(px.index(idx.row(), 0))
                    self._shift(v, (r.left() if horizontal else r.top()) - pos, horizontal)

    @staticmethod
    def _anchor(v):
        """Ảnh làm mốc: ảnh đang chọn nếu đang thấy, không thì một ảnh đang thấy trên màn hình."""
        if not v.isVisible():
            return None
        vp = v.viewport().rect()
        idx = v.currentIndex()
        if not idx.isValid() or not vp.intersects(v.visualRect(idx)):
            pts = (QPoint(vp.width() * a // 8, vp.height() * b // 8) for b in (1, 3, 5) for a in (1, 3, 5))
            idx = next((i for i in map(v.indexAt, pts) if i.isValid()), None)
            if idx is None:
                return None
        horizontal = not v.isWrapping()
        r = v.visualRect(idx)
        return v, QPersistentModelIndex(idx), r.left() if horizontal else r.top(), horizontal

    @staticmethod
    def _shift(v, d, horizontal):
        if not d:
            return
        sb = v.horizontalScrollBar() if horizontal else v.verticalScrollBar()
        s = getattr(v, "_smooth", None)
        if s is not None and s.target is not None and s.anim.state() == QVariantAnimation.Running:
            s.target += d                       # đang lăn chuột dở: dời cả quãng trượt
            s.anim.setStartValue(float(s.anim.startValue() + d))
            s.anim.setEndValue(float(s.target))
        sb.setValue(sb.value() + d)

    def _unpin(self, it):
        """Người dùng đã sang ảnh khác: ảnh được ghim trở lại theo bộ lọc / stack."""
        if self.proxy.pinned is not None and self.proxy.pinned is not it:
            self.proxy.pinned = None
            QTimer.singleShot(0, self._refilter)

    @steady
    def _refilter(self):
        self.proxy.invalidateFilter()

    # ------------------------------------------------------------ việc với file ở luồng nền (từng file một)
    def _run_files(self, key, jobs, each, finish=None):
        """each(job) chạy nền cho từng job, trả về bất kỳ thứ gì trừ chuỗi (chuỗi = lỗi). finish(kết quả) khi xong cả lô."""
        if not jobs:
            return
        d = self.__dict__
        if "file_pool" not in d:
            self.file_pool = QThreadPool()
            self.file_pool.setMaxThreadCount(1)          # đọc / ghi ổ đĩa lần lượt: nhanh hơn chen nhau
            self.file_sig = FnSignal()
            self.file_sig.done.connect(self._file_done)
            self.file_batches = []
        if not self.n_files(key):
            self._act(key).update(total=0, done=0, err=0, cancel=0)
        b = {"key": key, "left": len(jobs), "res": [], "stop": False, "finish": finish}
        self.file_batches.append(b)
        self._act(key)["total"] += len(jobs)
        for j in jobs:
            self.file_pool.start(FnJob(0, lambda j=j: None if b["stop"] else each(j), self.file_sig, b))
        self._act_kick()

    def n_files(self, key):
        return sum(b["left"] for b in self.__dict__.get("file_batches", ()) if b["key"] == key)

    def _file_done(self, _gen, res, b):
        b["left"] -= 1
        b["res"].append(res)
        c = self._act(b["key"])
        c["done"] += 1
        c["cancel"] += res is None
        if isinstance(res, str):
            c["err"] += 1
            if sum(isinstance(r, str) for r in b["res"]) <= 5:          # hỏng cả loạt (rút ổ...): không ghi đầy nhật ký
                self.log("LỖI " + res.splitlines()[0])
        self._act_kick()
        if b["left"] <= 0:
            self.file_batches.remove(b)
            if b["finish"]:
                b["finish"](b["res"])

    def stop_files(self, key):
        for b in self.__dict__.get("file_batches", ()):
            if b["key"] == key:
                b["stop"] = True

    # ------------------------------------------------------------ chép ảnh sang thư mục khác
    def _copy_guard(self):
        """Thư mục đích nằm trong thư mục đang mở: ghi nhớ bản sao để Live Ingest không nhập lại nó thành ảnh mới."""
        cat = self.catalog

        def before(out):
            if cat is not None and copier.inside(out, cat.folder):
                cat.ignored = cat.ignored | {os.path.join(cat.folder, os.path.relpath(out, cat.folder))}
                cat.dirty = True
        return before

    def copy_items(self, items, folder, existing="both", open_after=False):
        """Chép file gốc của items sang folder (chạy nền, tiến trình ở góc trên trái)."""
        guard, cat = self._copy_guard(), self.catalog
        prefix = self.live_cfg().get("export_prefix", True)

        def each(it):
            name = os.path.basename(it.path)
            if prefix and os.sep in it.name:                # CamA/DSC_1.jpg -> CamA_DSC_1.jpg, như khi xuất
                name = it.name.split(os.sep)[0] + "_" + name
            data = None
            if it.extra.get("iptc_local") and not raw.is_raw(it.path):      # caption chưa ghi được vào file gốc: ghi vào bản sao
                with open(it.path, "rb") as f:
                    data = iptc.embed(f.read(), it.extra.get("iptc") or {})
            res = self._copy_mates(cat, it.path, copier.copy(it.path, folder, name, existing, guard, data), guard, existing)
            if res[0] and it.extra.get("iptc_local") and raw.is_raw(it.path):
                iptc.write_file(res[1], it.extra.get("iptc") or {})        # caption của RAW: file .xmp cạnh bản sao
            return res

        def finish(res):
            n = sum(1 for r in res if isinstance(r, tuple) and r[0])
            same = sum(1 for r in res if isinstance(r, tuple) and not r[0])
            err = sum(1 for r in res if isinstance(r, str))
            self.log(f"Đã chép {n} ảnh gốc sang {folder}" + (f", bỏ qua {same} ảnh đã có" if same else "")
                     + (f", {err} ảnh lỗi" if err else ""))
            if open_after and n:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        self._run_files("cp", list(items), each, finish)

    @staticmethod
    def _copy_mates(cat, src, res, guard, existing="both"):
        """Chép tiếp file đi kèm (RAW / JPG đang ẩn, .xmp), đặt cùng tên với bản sao vừa chép."""
        for p in cat.mates(src) if res[0] else ():
            name = os.path.splitext(os.path.basename(res[1]))[0] + os.path.splitext(p)[1]
            copier.copy(p, os.path.dirname(res[1]), name, existing, guard)
        return res

    def copy_new(self, paths):
        """Live Ingest: chép thêm một bản ảnh vừa nhận sang thư mục đã chọn (giữ thư mục con của từng máy)."""
        lc = self.live_cfg()
        folder = (lc.get("copy_to") or "").strip()
        if not lc.get("copy_on") or not folder or not self.catalog or not paths:
            return
        cat, root, guard = self.catalog, self.catalog.folder, self._copy_guard()

        def each(p):
            sub = os.path.dirname(os.path.relpath(p, root))
            return self._copy_mates(cat, p, copier.copy(p, os.path.join(folder, sub) if sub else folder, before=guard), guard)
        self._run_files("cp", list(paths), each,
                        lambda res: self.log(f"Live Ingest: chép {sum(isinstance(r, tuple) and r[0] for r in res)} ảnh mới sang {folder}"))

    def copy_scopes(self):
        """[(khoá, nhãn, ảnh)] các nhóm ảnh có thể chép."""
        every = list(self.model.items)
        shown = [self.proxy.index(r, 0).data(ItemRole) for r in range(self.proxy.rowCount())]
        return [("sel", "Ảnh đang chọn", self.selected_items()),
                ("good", "Ảnh đạt sau khi lọc (không bị loại)", [i for i in every if not i.rejected]),
                ("tag", "Ảnh đã Tag", [i for i in every if i.tag]),
                ("star", "Ảnh có sao", [i for i in every if i.rating]),
                ("shown", "Ảnh đang hiện trong lưới", shown)]

    def copy_dialog(self, scope=None, move=False):
        if not self.catalog:
            return
        from autoedit.ui.culling.copy_dialog import CopyDialog
        if scope is None:
            scope = "sel" if len(self.selected_items()) > 1 else "good"
        d = CopyDialog(self, self.copy_scopes(), scope, move)
        if not d.exec():
            return
        a = self.cfg["app"]
        a["copy_recent"] = [d.base] + [p for p in a.get("copy_recent", []) if p != d.base][:7]
        a["copy_existing"], a["copy_open"] = d.c_exist.currentData(), d.k_open.isChecked()
        self.save_cfg()
        if d.moving:
            self.move_items(d.items, d.folder, a["copy_open"])
        else:
            self.copy_items(d.items, d.folder, a["copy_existing"], a["copy_open"])

    # ------------------------------------------------------------ caption (IPTC / XMP)
    def iptc_of(self, it):
        """Caption, từ khoá... của ảnh (đọc từ file ở lần hỏi đầu, sau đó nhớ trong catalog)."""
        if "iptc" not in it.extra:
            it.extra["iptc"] = iptc.read(it.path)
        return it.extra["iptc"]

    def save_captions(self, items, fields):
        """Ghi các mục trong fields vào items: hiện ngay, ghi vào file JPG ở luồng nền. Biến {ngay}... thay theo từng ảnh."""
        if not items or not fields:
            return
        self.last_iptc = dict(fields)
        es = self.export_settings()
        jobs = []
        for i, it in enumerate(items, 1):
            vals = {k: iptc.expand(v, it.name, it.capture, it.camera, i).strip() for k, v in fields.items()}
            it.extra["iptc"] = {k: v for k, v in {**self.iptc_of(it), **vals}.items() if v}
            it.extra["iptc_local"] = True            # bỏ khi đã ghi được vào file
            jobs.append((it, vals))
            self.model.changed(it.path)
        self.catalog.dirty = True

        def each(job):
            it, vals = job
            try:
                it.size, it.mtime = iptc.write_file(it.path, vals)
            except (OSError, ValueError) as e:
                return f"{it.name}: không ghi được caption vào file gốc ({e}). Caption vẫn có trong app và khi xuất."
            it.extra.pop("iptc_local", None)
            out = it.export_path
            if out and it.status != "exporting" and out.lower().endswith((".jpg", ".jpeg")) and os.path.isfile(out):
                keys = iptc.for_export(dict.fromkeys(vals, "x"), es)       # file đã xuất: cập nhật luôn, khỏi xuất lại
                iptc.write_file(out, {k: vals[k] for k in keys})
            return (it.path,)

        def finish(res):
            if self.catalog:
                self.catalog.dirty = True
            self.log(f"Caption: đã ghi vào {sum(isinstance(r, tuple) for r in res)}/{len(res)} ảnh")
        self._run_files("cap", jobs, each, finish)
        self.caption_bar.reload()
        self.update_info()

    def edit_caption(self):
        """I: cửa sổ Caption & thông tin ảnh (không khoá cửa sổ chính, đi theo ảnh đang chọn)."""
        if not self.catalog or not self.current_item():
            return
        from autoedit.ui.culling.caption import CaptionDialog
        d = self.__dict__.get("caption_win")
        if d is None:
            d = self.caption_win = CaptionDialog(self)
        d.open_for(self.big if self.big_open() else self)

    # ------------------------------------------------------------ preset tự áp cho ảnh mới
    def ingest_preset(self):
        """Tên preset đang tự áp cho ảnh mới, "" nếu tắt."""
        lc = self.live_cfg()
        return (lc.get("preset") or "") if lc.get("preset_on", True) else ""

    def set_ingest_preset(self, name=None, on=None):
        """Đổi preset và / hoặc bật tắt. Chọn "(không áp preset)" = tắt, vẫn nhớ preset đã chọn trước đó."""
        lc = self.live_cfg()
        if name is not None:
            lc["preset_on"] = bool(name)
            if name:
                lc["preset"] = name
        if on is not None:
            lc["preset_on"] = bool(on)
        self.save_cfg()
        self._fill_ingest_preset()

    def _apply_ingest_preset(self, items):
        """Áp preset cho ảnh vừa vào: preset chung, hoặc preset đặt riêng cho máy ảnh đó (Cài đặt > Preset)."""
        by, groups = self.live_cfg().get("by_camera") or {}, {}
        for it in items or []:
            groups.setdefault(by.get(it.camera) or self.ingest_preset(), []).append(it)
        for name, part in groups.items():
            if name and name != "-":
                self._apply_preset_new(name, part)

    def _apply_preset_new(self, name, items):
        dt = self.develop_tab
        d = dt._find_preset(name)
        if not d:
            self.log(f"Không thấy preset '{name}': ảnh mới không được áp preset")
            return
        if d.get("match"):                       # khớp màu theo bộ ảnh mẫu: tính riêng từng ảnh, chạy nền
            dt._write(items, dt._preset_scene(d))
            QTimer.singleShot(0, lambda: self._match_new(d["match"], name, items))
            return
        pe, groups = dt._preset_data(d)
        if pe is None:
            return
        for it in items:
            it.edit = develop.clean({**dt._merge_preset(it.edit, pe, groups), **develop.overrides(it.edit), **dt._preset_scene(d)})
        self.flicker.fill_later(items)
        self.sdn.fill(items)
        self.log(f"Áp preset '{name}' cho {len(items)} ảnh mới")

    def _match_new(self, key, name, items):
        dt = self.develop_tab
        items = [i for i in items if self.catalog and self.catalog.by_path.get(i.path) is i]
        if not items:
            return
        if dt._mleft:                            # đang khớp loạt trước: chờ
            QTimer.singleShot(400, lambda: self._match_new(key, name, items))
            return
        cur = dt.c_match.currentIndex()
        dt.color_match(key, items)
        if dt.c_match.currentIndex() != cur:     # trả lại hồ sơ người dùng đang chọn ở Color Mixer
            dt.c_match.setCurrentIndex(cur)
            dt._match_save_opts()
        self.log(f"Áp preset '{name}' cho {len(items)} ảnh mới")


