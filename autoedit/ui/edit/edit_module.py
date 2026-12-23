"""Module Edit — giao diện kiểu Photoshop để ghép thiết kế (khung thi đấu, bảng tên, bài đăng...) lên ảnh.

* Ảnh đã chỉnh ở Develop là lớp "Ảnh (Develop)" — luôn cập nhật theo Develop, không mất chất lượng.
* Mở / nhập file Photoshop (.psd, .psb): chọn lớp, chèn vào ảnh, hoặc dùng cả file làm khung mẫu.
* Lớp pixel / chữ / hình / màu đặc / gradient / chỉnh màu / nhóm, mask, clipping mask, blend mode, Layer Style, Free
  Transform, distort / perspective; vùng chọn (chữ nhật, elip, lasso các kiểu, object / quick selection, wand, Quick Mask,
  Select and Mask, color range); cọ, tẩy, hàn vết, vá, clone, dodge / burn, pen; hơn 60 bộ lọc, Liquify, Camera Raw;
  crop / đổi cỡ, thước, đường dẫn, lưới, bắt dính; undo/redo (History), xuất PSD nhiều lớp.
* Thiết kế tự lưu theo từng ảnh (<thư mục ảnh>/.autoedit/edit/<tên>.apd) và được ghép khi xuất JPG.

Mã được chia thành lõi (file này: giao diện, nạp ảnh, lịch sử, lưu, công cụ) và các mixin:
layer_ops, transform, selection_paint, select_ops, tools_extra, view_ops, adjust_canvas, doc_io, quick_ops, menus.
Phép tính của bộ lọc nằm ở autoedit/design/filters.py, lấp nội dung ở autoedit/design/inpaint.py.
"""
from __future__ import annotations

import contextlib
import json
import os
import time

import cv2
import numpy as np
from PySide6.QtCore import QThreadPool, QTimer, Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMenuBar, QMessageBox, QSplitter, QVBoxLayout, QWidget

from autoedit import sysmem
from autoedit.design import compose as cp
from autoedit.engine import core, develop, smartdn
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import film_strip
from autoedit.ui.edit.canvas import PsCanvas
from autoedit.ui.edit.consts import HIST_MAX, PHOTO_SIDE
from autoedit.ui.edit.paint import PAINT_TOOLS
from autoedit.ui.edit.controls import PS_CSS, TextLine
from autoedit.ui.edit.layers_panel import LayersPanel
from autoedit.ui.edit.options_bar import OptionsBar
from autoedit.ui.edit.props_panel import HistoryPanel, PropertiesPanel
from autoedit.ui.edit.toolbar import TOOL_NAMES, ToolBar
from autoedit.ui.edit.taskbar import TaskBar
from autoedit.ui.edit.adjust_canvas import AdjustCanvasMixin
from autoedit.ui.edit.doc_io import DocIOMixin
from autoedit.ui.edit.layer_ops import LayerOpsMixin
from autoedit.ui.edit.menus import MenusMixin
from autoedit.ui.edit.quick_ops import QuickOpsMixin
from autoedit.ui.edit.select_ops import SelectOpsMixin
from autoedit.ui.edit.selection_paint import RETOUCH, SelectionPaintMixin
from autoedit.ui.edit.tools_extra import ToolsMixin
from autoedit.ui.edit.transform import TransformMixin
from autoedit.ui.edit.view_ops import ViewOpsMixin

NEED_FULL = RETOUCH + ("patch", "camove", "redeye", "bgeraser", "magiceraser")     # công cụ lấy pixel từ ảnh gốc đủ nét


# ====================================================================== module
class EditModule(LayerOpsMixin, TransformMixin, SelectionPaintMixin, SelectOpsMixin, ToolsMixin, ViewOpsMixin,
                 AdjustCanvasMixin, DocIOMixin, QuickOpsMixin, MenusMixin, QWidget):
    def __init__(self, main=None):
        super().__init__()
        self.main = main
        self.item = None
        self.doc = None
        self.active_id = None
        self.photo = None
        self.photo_small = None
        self.photo_k = 1.0
        self.photo_key = None
        self.sel = None
        self.sel_version = 0
        self.last_sel = None
        self.mask_mode = False
        self.history = []
        self.hidx = -1
        self._last_commit = (None, 0, None)
        self._split_user, self._split_kind = False, 0
        self.clipboard = None
        self.clone_src = None
        self.clone_off = None
        self.picks = set()                 # các lớp đang chọn cùng lúc (ngoài lớp hiện hành)
        self.qm = None                     # lớp tạm của Quick Mask
        self.hist_src = 0                  # bước lịch sử làm nguồn cho History Brush
        self.ctls, self.toggles = {}, {}   # bộ điều khiển công cụ; QAction bật / tắt
        self.patterns = self._load_patterns()
        self._full = None                  # (khoá, ảnh chính RGBA uint8 đủ độ phân giải) cho công cụ sửa ảnh
        self._full_key = None
        self._last_tf = self._last_filter = self._auto_layer = None
        self._last_values = {}
        self._init_view()
        self._from_props = False
        self._loading = False
        self.gen = 0
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.xpool = QThreadPool()
        self.xpool.setMaxThreadCount(1)
        self.sig = FnSignal()
        self.sig.done.connect(self._photo_done)
        self.xsig = FnSignal()
        self.xsig.done.connect(self._job_done)
        self.fsig = FnSignal()
        self.fsig.done.connect(self._full_done)
        self.psig = FnSignal()
        self.psig.done.connect(self._encoded)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(900)
        self.save_timer.timeout.connect(self._autosave)
        self._encoding = False
        self._wand_cache = None
        self.setObjectName("psRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PS_CSS)
        self._build()
        self._make_tools()
        self.set_tool("move")
        self._set_actions_enabled(False)

    # ============================================================ giao diện
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.menubar = QMenuBar()
        self.menubar.setNativeMenuBar(False)
        outer.addWidget(self.menubar)
        self.opts = OptionsBar()
        self.opts.action.connect(self._opt_action)
        self.opts.changed.connect(self._opt_changed)
        self.opts.photo_ratio = lambda: self.doc.photo_size[0] / self.doc.photo_size[1] if self.doc and self.doc.photo_size else 0
        outer.addWidget(self.opts)
        vsplit = QSplitter(Qt.Vertical)
        work = QWidget()
        wl = QHBoxLayout(work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)
        self.toolbar = ToolBar()
        self.toolbar.toolChanged.connect(self.set_tool)
        self.toolbar.swatch.changed.connect(self._colors_changed)
        self.toolbar.action.connect(self._opt_action)
        wl.addWidget(self.toolbar)
        hsplit = QSplitter(Qt.Horizontal)
        cw = QWidget()
        cw.setObjectName("psCanvasWrap")
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.doc_tab = TextLine(tab=True)
        cl.addWidget(self.doc_tab)
        self.canvas = PsCanvas(self)
        cl.addWidget(self.canvas, 1)
        self.taskbar = TaskBar(self.canvas)
        self.taskbar.action.connect(self.task_action)
        self.taskbar.moreMenu.connect(self._fill_more_menu)
        self.status_bar = TextLine()
        cl.addWidget(self.status_bar)
        hsplit.addWidget(cw)
        right = QSplitter(Qt.Vertical)
        self.props = PropertiesPanel()
        self.layers = LayersPanel()
        self.hist_panel = HistoryPanel()
        right.addWidget(self.props)
        right.addWidget(self.layers)
        right.addWidget(self.hist_panel)
        right.setSizes([330, 400, 120])
        right.splitterMoved.connect(lambda *_: setattr(self, "_split_user", True))
        right.setMinimumWidth(338)
        hsplit.addWidget(right)
        hsplit.setStretchFactor(0, 1)
        hsplit.setStretchFactor(1, 0)
        hsplit.setSizes([1100, 340])
        wl.addWidget(hsplit, 1)
        vsplit.addWidget(work)
        vsplit.addWidget(self._build_film())
        vsplit.setStretchFactor(0, 1)
        vsplit.setStretchFactor(1, 0)
        vsplit.setSizes([820, 150])
        outer.addWidget(vsplit, 1)
        self.right_panels = right
        # tín hiệu panel
        L = self.layers
        L.selected.connect(lambda lid: self.set_active(lid, mask=False))
        L.visibility.connect(self.set_visible)
        L.reordered.connect(self.reorder)
        L.prop.connect(self.set_prop)
        L.request.connect(self.layer_request)
        L.renamed.connect(self.rename)
        L.maskClicked.connect(lambda lid, on: self.set_active(lid, mask=on))
        L.thumbCtrl.connect(self.select_layer_pixels)
        L.maskCtrl.connect(self.select_mask)
        L.menuAt.connect(self.layer_menu)
        L.picked.connect(self.set_picks)
        L.solo.connect(self.solo)
        L.adjustNew.connect(self.new_adjust)
        L.opened.connect(lambda lid, on: setattr(self.doc.find(lid), "open", on))
        P = self.props
        P.geom.connect(self.set_geometry)
        P.text.connect(self.update_text)
        P.shape.connect(self.update_shape)
        P.fillColor.connect(self.update_fill_color)
        P.adjust.connect(self.set_adjust)
        P.request.connect(self.layer_request)
        self.hist_panel.jump.connect(self.history_jump)
        self.hist_panel.source.connect(self.set_hist_src)
        self.hist_panel.snap.connect(self.snapshot)
        self._menus()

    def _build_film(self):
        fw = QWidget()
        fl = QVBoxLayout(fw)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.film_head = TextLine()
        fl.addWidget(self.film_head)
        self.film, self.film_delegate = film_strip(self.main, "#262626")
        fl.addWidget(self.film, 1)
        return fw

    def attach(self, proxy, selection_model):
        self.film.setModel(proxy)
        self.film.setSelectionModel(selection_model)
        if self.film_delegate is not None:
            self.film.setItemDelegate(self.film_delegate)
        selection_model.selectionChanged.connect(lambda *_: self._update_film_head())

    def _update_film_head(self):
        if self.main is None:
            return
        n = self.main.proxy.rowCount()
        sel = len(self.main.selected_items())
        name = self.item.name if self.item else ""
        mark = "   ·   có thiết kế" if self.item is not None and self.item.extra.get("compose") else ""
        self.film_head.setText(f"{n} ảnh  /  {sel} đang chọn   ·   {name}{mark}")

    def _set_actions_enabled(self, on):
        for a in self.actions_all:
            a.setEnabled(on)

    def set_active_module(self, on):
        """Gọi khi vào / rời module (MainWindow tắt phím tắt chung khi ở đây)."""
        self._set_actions_enabled(on)
        if on:
            it = self.main.current_item() if self.main is not None else None
            self.load_item(it)
            self.canvas.setFocus()
        else:
            self._end_modal()
            self.flush_save()

    @contextlib.contextmanager
    def busy(self):
        """Con trỏ chờ trong lúc tính lâu."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()

    def ask_yes(self, title, text):
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def _end_modal(self, keep=True):
        """Kết thúc việc đang dở (Free Transform, kéo góc, Quick Mask) trước khi đổi việc khác. keep: áp dụng hay bỏ."""
        cv = self.canvas
        if cv.tf is not None:
            self.tf_commit() if keep else self.tf_cancel()
        if cv.modal is not None:
            self.quad_commit(cv.modal) if keep else self.quad_cancel()
        if self.qm is not None and keep:
            self.quick_mask()

    # ============================================================ nạp ảnh
    def _photo_size(self, it):
        w, h = it.width, it.height
        if not w or not h:
            try:
                from autoedit.engine import raw
                with raw.header(it.path) as im:
                    w, h = im.size
            except Exception:  # noqa: BLE001
                w, h = 3000, 2000
        crop = self.main.item_crop(it) if self.main is not None else None
        if crop:
            w, h = w * crop[2], h * crop[3]
        return max(1, int(round(w))), max(1, int(round(h)))

    def _doc_for(self, it):
        pw, ph = self._photo_size(it)
        doc = None
        if it.extra.get("compose"):
            p = cp.doc_path_for(it.path)
            if os.path.isfile(p):
                try:
                    doc = cp.load(p)
                except Exception as e:  # noqa: BLE001
                    self.status(f"Không mở được thiết kế cũ: {e}")
        if doc is None:
            return cp.new_document(pw, ph)
        if not doc.photo_size or tuple(doc.photo_size) != (pw, ph):
            doc = cp.retarget(doc, pw, ph)
        return doc

    def load_item(self, it):
        if it is self.item and self.doc is not None:
            self._request_photo()
            self.refresh_panels()
            return
        self._end_modal(keep=self.canvas.tf is not None)
        self.flush_save()
        cv = self.canvas
        cv.compare = False
        cv.tf = cv.crop = cv.modal = cv.drag = cv.channel = None
        cv.skip, cv.snap_lines = set(), []
        self.qm, self.picks, self.hist_src = None, set(), 0
        self._full = self._full_key = self._auto_layer = None
        self._view_cache = self._snap_cache = self._solo = None
        self._make_tools()
        self.item = it
        self.photo = self.photo_small = None
        self.photo_key = None
        self.sel = self.last_sel = None
        self.sel_version += 1
        self.clone_src = self.clone_off = None
        self.mask_mode = False
        self._wand_cache = None
        cp.clear_cache()
        self._update_film_head()
        if it is None:
            self.doc = None
            self.history, self.hidx = [], -1
            self.canvas.set_message("Chọn một ảnh ở filmstrip bên dưới")
            self.canvas.request()
            self.refresh_panels()
            return
        self.doc = self._doc_for(it)
        top = self.doc.layers[0] if self.doc.layers else None
        self.active_id = top.id if top else None
        self.history = [("Mở " + it.name, self.doc.clone(), self.active_id)]
        self.hidx = 0
        self.canvas.fit_view()
        self.refresh_panels()
        self._request_photo()

    def _photo_params(self, it):
        m = self.main
        auto = m.develop_tab.auto_of(it)
        target = m.target_for(it) if auto else None
        tkey = m.target_key_for(it) if auto else ""
        cam = m.cam_of(it)
        crop = m.item_crop(it)
        edit = dict(it.edit or {})
        key = json.dumps([it.path, edit, crop, auto, tkey, cam, smartdn.key(develop.effective(edit), it.path)], default=str, sort_keys=True)
        return auto, target, cam, crop, edit, key

    def _request_photo(self):
        it = self.item
        if it is None or self.main is None:
            return
        auto, target, cam, crop, edit, key = self._photo_params(it)
        if key == self.photo_key and self.photo is not None:
            return
        self.gen += 1
        cfg = self.main.cfg
        path = it.path
        orig_long = max(it.width, it.height) or 6000
        self.status("Đang dựng ảnh từ Develop...")

        def fn():
            rgb = pipeline.load(path, PHOTO_SIDE, edit)
            sc = max(rgb.shape[:2]) / orig_long
            f = pipeline.export_scale(it.width or 1, it.height or 1, crop, cfg)
            out = pipeline.render_stages(rgb, edit, auto, target, cfg, crop, nr_scale=sc, px_scale=sc / f,
                                         seed=pipeline.seed_of(path), logo=False, cam=cam)["out"]
            return np.ascontiguousarray(np.clip(out, 0, 1).astype(np.float32))
        self.pool.start(FnJob(self.gen, fn, self.sig, (path, key)))

    def _photo_done(self, gen, res, tag):
        if gen != self.gen or self.item is None or tag[0] != self.item.path:
            return
        if isinstance(res, str):
            self.status("Lỗi dựng ảnh: " + res.splitlines()[0])
            return
        self.photo = res
        self.photo_key = tag[1]
        pw = self.doc.photo_size[0] if self.doc and self.doc.photo_size else res.shape[1]
        self.photo_k = res.shape[1] / float(pw)
        s = 64 / max(res.shape[:2])
        self.photo_small = cv2.resize(res, (max(1, int(res.shape[1] * s)), max(1, int(res.shape[0] * s))),
                                      interpolation=cv2.INTER_AREA)
        self._wand_cache = None
        cp.clear_cache()
        if self.doc is not None and cp.subject_layers(self.doc):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                cp.fill_subject_masks(self.doc, self.photo, self.photo_k)
            finally:
                QApplication.restoreOverrideCursor()
            self.history[self.hidx] = (self.history[self.hidx][0], self.doc.clone(), self.active_id)
            self.save_timer.start()
        self.canvas.request()
        self.refresh_panels()
        self.status("")
        self._want_full()

    # ---- ảnh chính đủ độ phân giải, dựng ngầm khi cầm công cụ sửa ảnh
    @staticmethod
    def _rgba8(rgb):
        a = np.full((*rgb.shape[:2], 4), 255, np.uint8)
        a[..., :3] = np.clip(rgb * 255 + 0.5, 0, 255).astype(np.uint8)
        return a

    def _want_full(self):
        it, key = self.item, self.photo_key
        if it is None or self.photo is None or self.main is None or self.canvas.tool not in NEED_FULL or self.photo_k >= 0.98 \
                or key == self._full_key:
            return
        self._full_key = key
        self.xpool.start(FnJob(self.gen, lambda: self._rgba8(self._full_photo(it)), self.fsig, key))

    def _full_done(self, _gen, res, key):
        if isinstance(res, str) or key != self.photo_key:
            self._full_key = None if key == self._full_key else self._full_key
            return
        self._full = (key, res)

    def _full_photo(self, it):
        """Ảnh chính ở độ phân giải gốc (cho xuất PSD / rasterize)."""
        auto, target, cam, crop, edit, _ = self._photo_params(it)
        rgb, _exif, _icc = core.load_image(it.path, headroom=True)
        hold = [smartdn.apply(rgb, it.path, develop.effective(edit), own=True)]     # có Smart Denoise thì dùng luôn, như bản xem trước
        del rgb
        out = pipeline.render_stages(hold, edit, auto, target, self.main.cfg, crop, nr_scale=1.0, px_scale=1.0,
                                     seed=pipeline.seed_of(it.path), logo=False, cam=cam, own=True)["out"]
        return np.ascontiguousarray(np.clip(out, 0, 1).astype(np.float32))

    # ============================================================ trạng thái
    @property
    def active(self):
        return self.doc.find(self.active_id) if (self.doc is not None and self.active_id is not None) else None

    def set_active(self, lid, mask=None):
        if self.doc is None:
            return
        changed = lid != self.active_id
        self.active_id, self.picks = lid, set()
        L = self.active
        if mask is not None:
            self.mask_mode = bool(mask and L is not None and L.mask is not None)
        elif changed:
            self.mask_mode = False
        self.refresh_panels()
        self.canvas.update()

    def status(self, msg):
        self._status_msg = msg
        self._update_status()

    def show_pos(self, x, y):
        self._pos = (x, y)
        self._update_status()

    def zoom_changed(self, _z):
        self._update_status()
        self._update_doc_tab()

    def _update_status(self):
        d = self.doc
        parts = []
        if d is not None:
            parts.append(f"{round(self.canvas.zoom * 100, 1)}%")
            parts.append(f"{d.w} × {d.h} px")
            pos = getattr(self, "_pos", None)
            if pos:
                parts.append(f"x {int(pos[0])}  y {int(pos[1])}")
        msg = getattr(self, "_status_msg", "")
        if msg:
            parts.append(msg)
        self.status_bar.setText("     ".join(parts))

    def _update_doc_tab(self):
        if self.doc is None or self.item is None:
            self.doc_tab.setText("")
            return
        L = self.active
        what = (L.name + (" / mask" if self.mask_mode else "")) if L else ""
        self.doc_tab.setText(f"{self.item.name} @ {round(self.canvas.zoom * 100, 1)}% ({what}, RGB/8)   ✕")

    def refresh_panels(self):
        d = self.doc
        L = self.active
        self.toolbar.extra["quickmask"].setChecked(self.qm is not None)
        if d is None:
            self.layers.clear()
            self.props.show_layer(None, None)
            self.hist_panel.refresh([], -1)
            self._update_doc_tab()
            self._update_status()
            return
        self.layers.refresh(d, self.active_id, self.photo_small, self.mask_mode, {L_.id for L_ in self.picked()})
        self.layers.set_props(L)
        if not self._from_props:
            self.props.show_layer(L, L.bounds(d) if L is not None else None, self.mask_mode)
            self._fit_props(L)
        self.hist_panel.refresh([h[0] for h in self.history], self.hidx, self.hist_src)
        self._update_doc_tab()
        self._update_status()
        self.a_undo.setText("Undo " + self.history[self.hidx][0] if self.hidx > 0 else "Undo")
        self.a_redo.setText("Redo " + self.history[self.hidx + 1][0] if self.hidx + 1 < len(self.history) else "Redo")
        self._update_taskbar()

    def _fit_props(self, L):
        """Chia lại chiều cao panel phải: lớp chỉnh màu nhiều thanh kéo thì Properties cao hơn (trừ khi người dùng đã tự kéo)."""
        k = (L.kind, (L.adjust or {}).get("type")) if L is not None and L.kind == "adjust" else None
        if k == self._split_kind or self._split_user:
            return
        self._split_kind = k
        QTimer.singleShot(0, lambda: self._split_props(k))           # chờ form mới có kích thước thật

    def _split_props(self, k):
        h = sum(self.right_panels.sizes())
        if h > 300:
            want = min(self.props.body.sizeHint().height() + 34, int(h * 0.62)) if k else int(h * 0.36)
            hist = int(h * (0.13 if k else 0.16))
            self.right_panels.setSizes([want, h - want - hist, hist])

    # ============================================================ lịch sử
    def commit(self, label, coalesce=False, render=True):
        if self.doc is None:
            return
        now = time.time()
        lab, t, aid = self._last_commit
        self.canvas.compare = False
        snap = (label, self.doc.clone(), self.active_id)
        if coalesce and lab == label and aid == self.active_id and now - t < 2.0 and self.hidx == len(self.history) - 1 \
                and self.hidx > 0:
            self.history[self.hidx] = snap
        else:
            del self.history[self.hidx + 1:]
            self.history.append(snap)
            self.hist_src = min(self.hist_src, len(self.history) - 1)
            most = sysmem.share(.08, 200, 1300) * 1e6               # RAM tối đa cho pixel trong History
            while len(self.history) > 3 and (len(self.history) > HIST_MAX or self._hist_bytes() > most):
                i = 1 if self.hist_src != 1 else 2          # giữ bước đầu và bước đang làm nguồn cho History Brush
                self.history.pop(i)
                self.hist_src -= self.hist_src > i
            self.hidx = len(self.history) - 1
        self._last_commit = (label, now, self.active_id)
        self._wand_cache = None
        self.save_timer.start()
        if render:
            self.canvas.request()
        self.refresh_panels()

    def _hist_bytes(self):
        """Bộ nhớ pixel của toàn bộ lịch sử (ảnh dùng chung giữa các bước chỉ tính một lần)."""
        seen = {}
        for _lab, d, _a in self.history:
            for L, _ in d.walk():
                for a in (L.src, L.mask["img"] if L.mask else None):
                    if a is not None:
                        seen[id(a)] = a.nbytes
        return sum(seen.values())

    def set_hist_src(self, i):
        if 0 <= i < len(self.history):
            self.hist_src = i
            self.refresh_panels()
            self.status(f"History Brush lấy từ bước “{self.history[i][0]}”")

    def snapshot(self):
        """Ghi lại trạng thái hiện tại thành một mốc trong History để quay lại hoặc làm nguồn History Brush."""
        n = 1 + sum(1 for h in self.history if h[0].startswith("📷"))
        self.commit(f"📷 Snapshot {n}", render=False)

    def _restore(self, i):
        if not (0 <= i < len(self.history)):
            return
        self._end_modal(keep=False)
        self.hidx = i
        _lab, d, aid = self.history[i]
        self.doc = d.clone()
        self.active_id = aid if self.doc.find(aid) else (self.doc.layers[0].id if self.doc.layers else None)
        self.picks = {i for i in self.picks if self.doc.find(i)} if self.active_id in self.picks else set()
        self._last_commit = (None, 0, None)
        self.mask_mode = self.mask_mode and self.active is not None and self.active.mask is not None
        self._wand_cache = None
        self.save_timer.start()
        self.canvas.request()
        self.refresh_panels()

    def undo(self):
        if self.canvas.tf is not None or self.canvas.modal is not None:
            self._end_modal(keep=False)
            return
        self._restore(self.hidx - 1)

    def redo(self):
        self._restore(self.hidx + 1)

    def history_jump(self, i):
        self._restore(i)

    # ============================================================ lưu
    def _hands_busy(self):
        """Đang kéo chuột / vẽ dở, hoặc đang mở hộp thoại xem trước."""
        return self.canvas.drag is not None or QApplication.activeModalWidget() is not None

    def _autosave(self):
        """Tự lưu: nén ảnh các lớp ở luồng nền rồi mới ghi, không chen vào lúc đang vẽ."""
        if self._encoding or self._hands_busy():
            self.save_timer.start()
        elif self.doc is None or cp.is_trivial(self.doc):
            self.flush_save()
        else:
            self._encoding = True
            d = self.doc.clone()
            self.xpool.start(FnJob(0, lambda: cp.encode(d), self.psig, self.item))

    def _encoded(self, _gen, _res, it):
        self._encoding = False
        if it is not self.item or self.save_timer.isActive():        # đã sang ảnh khác (đã lưu lúc chuyển) / vừa sửa tiếp
            return
        if self._hands_busy():
            self.save_timer.start()
        else:
            self.flush_save()

    def flush_save(self):
        self.save_timer.stop()
        it, d = self.item, self.doc
        if it is None or d is None or self.main is None:
            return
        if self.hidx <= 0 and not it.extra.get("compose"):
            return
        self._save_doc(it, d)

    def _save_doc(self, it, d):
        p = cp.doc_path_for(it.path)
        had = bool(it.extra.get("compose"))
        if cp.is_trivial(d):
            if os.path.isfile(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
            it.extra.pop("compose", None)
            if had:
                self._notify([it])
            return
        try:
            cp.save(d, p, cache=self.canvas.drag is None)
        except Exception as e:  # noqa: BLE001
            self.status(f"Lỗi lưu thiết kế: {e}")
            return
        mt = os.path.getmtime(p)
        if had and it.extra.get("compose_mtime") == mt:
            return
        it.extra["compose"] = True
        it.extra["compose_mtime"] = mt
        self._notify([it])

    def _notify(self, items):
        if self.main is not None:
            self.main.on_edit_changed(items)
        self._update_film_head()

    # ============================================================ công cụ
    def set_tool(self, k):
        cv = self.canvas
        old = cv.tool
        if k != old:
            if cv.tf is not None:
                self.tf_commit()
            if cv.modal is not None:
                self.quad_commit(cv.modal)
            c = self.ctls.get(old)
            if c is not None:
                c.leave()
        if k != "crop":
            cv.crop = None
        cv.tool = k
        self.toolbar.set_tool(k)
        self.opts.show_tool(k, TOOL_NAMES.get(k, k).split(" (")[0])
        if k == "crop" and self.doc is not None and cv.crop is None:
            cv.crop = [0, 0, self.doc.w, self.doc.h]
        self._want_full()
        cv.update()
        cv.setFocus()

    def _opt_changed(self):
        self.canvas.update()

    def _opt_action(self, a):
        """Nút trên thanh tuỳ chọn và dưới hộp công cụ."""
        cv = self.canvas
        if a.startswith("align_"):
            self.align(a[6:])
        elif a.startswith("path_"):
            self.path_action(a[5:])
        elif a in ("commit", "cancel"):
            self._finish(a == "commit")
        else:
            fn = {"flip_h": lambda: self.flip_layer(True), "flip_v": lambda: self.flip_layer(False), "select_all": self.select_all,
                  "deselect": self.deselect, "invert_sel": self.invert_selection, "subject": self.select_subject,
                  "select_mask": self.select_and_mask, "crop_swap": self.crop_swap, "straighten": self.straighten,
                  "zoom_100": lambda: cv.set_zoom(1.0 / max(1.0, cv.devicePixelRatioF())), "zoom_fit": cv.fit_view,
                  "zoom_in": lambda: cv.zoom_step(1), "zoom_out": lambda: cv.zoom_step(-1), "tf_fields": self.tf_fields,
                  "quickmask": self.quick_mask, "screen": self.cycle_screen, "cutout": self.open_subject}.get(a)
            if fn is not None:
                fn()

    def _finish(self, ok):
        """Nút ✓ / ✕ của việc đang làm."""
        cv = self.canvas
        c = cv.ctl()
        if cv.tf is not None:
            self.tf_commit() if ok else self.tf_cancel()
        elif cv.crop is not None:
            if ok:
                self.commit_crop()
            else:
                cv.crop = [0, 0, self.doc.w, self.doc.h] if self.doc else None
                cv.update()
        elif c is not None:
            c.commit() if ok else c.cancel()
            cv.update()

    def crop_swap(self):
        """Đổi khung crop dọc ↔ ngang."""
        cv = self.canvas
        if cv.crop is not None:
            x, y, w, h = cv.crop
            cv.crop = [x + (w - h) / 2, y + (h - w) / 2, h, w]
        self.opts.swap_ratio()
        cv.update()

    def _colors_changed(self):
        pass

    def set_color(self, c, bg=False):
        sw = self.toolbar.swatch
        if bg:
            sw.bg = tuple(c)
        else:
            sw.fg = tuple(c)
        sw.update()
        self.status(f"{'Màu nền' if bg else 'Màu chính'}: RGB {tuple(c)}  #{c[0]:02X}{c[1]:02X}{c[2]:02X}")

    def _load_patterns(self):
        """Hoạ tiết người dùng tự lưu (Define Pattern): tên -> png base64, nằm trong config."""
        return dict(self.main.cfg["app"].get("patterns") or {}) if self.main is not None else {}

    def select_near(self, d, extend=False):
        """Alt+] / Alt+[ như Photoshop: chọn lớp ngay trên / dưới lớp đang chọn (kể cả trong nhóm). extend: thêm vào nhóm chọn."""
        if self.doc is None:
            return
        order = [L for L, _ in self.doc.walk()]
        if not order:
            return
        ids = [L.id for L in order]
        i = ids.index(self.active_id) if self.active_id in ids else -1
        j = min(len(order) - 1, max(0, i + d)) if i >= 0 else 0
        if order[j].id != self.active_id:
            if extend:
                self.set_picks({L.id for L in self.picked()} | {order[j].id}, order[j].id)
            else:
                self.set_active(order[j].id)

    def quick_opacity(self, v):
        """Phím số như Photoshop: 1 = 10% ... 9 = 90%, 0 = 100%. Đang cầm cọ -> opacity cọ, còn lại -> opacity lớp."""
        w = self._brush_opt("_op", "_strength")
        if w is not None:
            w.setValue(v)
        elif self.active is not None and not self.active.locked:
            self.set_prop("opacity", v / 100.0)
            self.refresh_panels()
        self.status(f"Opacity {v}%")

    def _brush_opt(self, *names):
        """Ô tuỳ chọn của cọ đang cầm (cái đầu tiên có trong `names`) hoặc None."""
        t = self.canvas.tool
        if t in PAINT_TOOLS or t == "quicksel":
            return next((self.opts.w[t + n] for n in names if t + n in self.opts.w), None)
        return None

    def brush_hard(self, d):
        """Shift+[ / Shift+] như Photoshop: giảm / tăng độ cứng cọ 25%."""
        w = self._brush_opt("_hard")
        if w is not None:
            w.setValue(min(100, max(0, w.value() + d * 25)))

    def brush_size(self, d):
        w = self._brush_opt("_size")
        if w is not None:
            v = w.value()
            w.setValue(max(1, v + d * max(1, int(v * 0.12))))

    def _toggle_edges(self):
        self.canvas.show_edges = not self.canvas.show_edges
        self.canvas.update()


__all__ = ["EditModule"]
