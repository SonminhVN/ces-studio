"""Tab Edit: bản sao module Develop của Lightroom Classic (giao diện tối xám-đen).

Trái : Navigator (Fit/Fill/1:1/2:1, rê preset / snapshot / history để xem trước) · Presets · Snapshots · History ·
       Copy / Paste
Giữa : ảnh (Loupe / Trước-Sau) + thanh công cụ (chế độ xem, cờ / sao, zoom)
Phải : Histogram (kéo để chỉnh, cảnh báo cháy/bệt) · dải công cụ Crop / Spot Removal / Red Eye / Masking ·
       Basic · Tone Curve · Color Mixer · Color Grading · Detail · Lens Corrections · Transform · Effects ·
       Calibration · Sync / Previous / Reset
Dưới : filmstrip
"""
from __future__ import annotations

import copy
import json
import threading
import time

import numpy as np
from PySide6.QtCore import QRectF, QSize, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog,
                               QGridLayout, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton,
                               QScrollArea, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from autoedit import sysmem
from autoedit.engine import (ai_tone, automask, colorlut, core, cropping, denoise, develop as dv, fastjpeg, flicker, masking, region,
                             smartdn)
from autoedit.library import pipeline
from autoedit.ui.develop.preview import DevPreview
from autoedit.ui.develop.library import DEFAULT_SYNC, GroupDialog, LibraryMixin, NAV_SIDE, _HoverList, _PresetTree
from autoedit.ui.develop.colormatch_ui import HSL_NAMES, ColorMatchMixin
from autoedit.ui.develop.colorsync_ui import ColorSyncMixin
from autoedit.ui.develop.copy_dialog import saved_groups
from autoedit.ui.develop.flicker_ui import FlickerMixin
from autoedit.ui.develop.keys import KeysMixin
from autoedit.ui.develop.lr_import import LrImportMixin
from autoedit.ui.develop.scope import VectorScope, scope_data
from autoedit.ui.develop.mask_ui import MaskMixin
from autoedit.ui.develop.tools import ToolsMixin
from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.widgets import (ColorWheel, CurveWidget, DEV_CSS, GRADIENTS, HistogramWidget, Panel,
                                         PanelGroup, ParamCurveWidget, SliderRow, Switch, cap_label, fit_stack,
                                         flat_button, grad, hue_grad, muted_label)
from autoedit.ui.common.widgets import ItemRole, film_strip, rgb_to_qimage as to_qimage

__all__ = ["DevelopTab", "GroupDialog", "DEFAULT_SYNC"]   # GroupDialog: code / test cũ gọi editpanel.GroupDialog

BASE_SIDE = 1800       # độ phân giải preview khi đứng yên
DRAG_SIDE = 1000       # khi đang kéo thanh (tối đa)
DRAG_SIDES = (1000, 820, 680, 560)   # tự hạ độ phân giải khi kéo nếu máy dựng chậm (giống LrC)
ROI_SIDES = (1300, 1000, 760, 560)    # cạnh dài vùng nét khi kéo thanh lúc đang phóng to
DRAG_TARGET_MS = 45    # thời gian dựng mong muốn cho 1 khung khi kéo

MIX_COLORS = {"red": "#e53935", "orange": "#fb8c00", "yellow": "#fdd835", "green": "#43a047", "aqua": "#26c6da",
              "blue": "#1e88e5", "purple": "#8e24aa", "magenta": "#d81b60"}
WB_PRESETS = [("asshot", "Như lúc chụp (As Shot)"), ("auto", "Auto"), ("custom", "Tuỳ chỉnh (Custom)"),
              ("cloudy", "Trời mây"), ("shade", "Bóng râm"), ("tungsten", "Đèn sợi đốt"),
              ("fluor", "Đèn huỳnh quang"), ("flash", "Flash")]
WB_VALUES = {"asshot": (0, 0), "cloudy": (10, 2), "shade": (18, 4), "tungsten": (-35, 0), "fluor": (-22, 12),
             "flash": (6, 0)}
GEOM_KEYS = ("lens_distort", "upright", "up_rot", "up_v", "up_h", "tr_vertical", "tr_horizontal", "rotate",
             "tr_aspect", "tr_scale", "tr_x", "tr_y", "tr_constrain")


# ================================================================== render nền
_CACHE_LOCK = threading.Lock()


def get_base(cache, path, side, auto, target, tkey_s, cfg, cam, edit=None):
    """Ảnh nền của preview (đã khử nháy + bù máy + auto màu) ở cạnh dài `side`, có cache.

    Cùng ảnh / cùng thiết lập mà đã có bản lớn hơn thì chỉ thu nhỏ bản đó (nhanh hơn nhiều so với đọc JPG và
    tính lại auto màu). Dùng được từ nhiều luồng (luồng dựng preview + luồng nạp sẵn ảnh kế tiếp)."""
    import cv2
    fk = flicker.key(dv.effective(edit)), smartdn.key(dv.effective(edit), path)
    key = (path, side, auto, tkey_s, json.dumps(cam), fk)
    with _CACHE_LOCK:
        base = cache.get(key)
        if base is not None:
            cache[key] = cache.pop(key)          # dùng gần đây -> đưa về cuối (bỏ sau cùng)
            return base
        bigger = [v for k, v in cache.items() if k[0] == path and k[2:] == key[2:] and k[1] > side]
    if bigger:
        src = min(bigger, key=lambda a: max(a.shape[:2]))
        f = side / max(src.shape[:2])
        base = cv2.resize(src, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else src
    else:                        # đang kéo thanh khử nháy / khử nhiễu: tính tiếp từ bản chưa khử, khỏi giải mã lại JPG
        def plain(p, n):
            return get_base(cache, p, n, False, None, "", cfg, None)
        rgb = plain(path, side) if any(fk) else core.load_rgb(path, side, develop=True)
        if fk[1]:
            rgb = smartdn.apply(rgb, path, dv.effective(edit), load=plain)
        base = pipeline.base_auto(rgb, auto, target, cfg, cam, edit)
    with _CACHE_LOCK:
        for k in [k for k in cache if any(fk) and any(k[5]) and k[5] != fk and k[0] == path]:
            cache.pop(k)         # mức khử cũ của ảnh này
        if max(base.shape[:2]) > BASE_SIDE:     # chỉ giữ 1 bản độ phân giải cao (tốn RAM)
            for k in [k for k in cache if max(cache[k].shape[:2]) > BASE_SIDE]:
                cache.pop(k)
        while len(cache) >= 14:
            cache.pop(next(iter(cache)))
        cache[key] = base
        sysmem.trim(cache, sysmem.share(.03, 110, 420), lambda a: a.nbytes)
    return base


def placeholder_image(path, crop, side=1100):
    """Ảnh tạm hiện ngay khi mở ảnh (preview nhúng trong JPG hoặc giải mã nhanh), đã cắt theo crop."""
    im = fastjpeg.embedded_preview(path, min_side=900)
    if im is not None:
        rgb = np.asarray(im, np.float32) / 255.0
    else:
        rgb = core.load_rgb(path, side)
    if crop:
        h, w = rgb.shape[:2]
        x, y, cw, ch = crop
        rgb = rgb[int(y * h):max(int(y * h) + 1, int((y + ch) * h)), int(x * w):max(int(x * w) + 1, int((x + cw) * w))]
    return to_qimage(np.ascontiguousarray(rgb))


def histogram(rgb):
    s = rgb[::3, ::3].reshape(-1, 3)
    return np.stack([np.bincount(np.clip((s[:, c] * 127).astype(np.int32), 0, 127), minlength=128)
                     for c in range(3)]).astype(np.float32)


def _rgba(a):
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    return QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()


def _alpha_img(mask, rgb_col, alpha):
    h, w = mask.shape
    a = np.zeros((h, w, 4), np.uint8)
    a[..., 0], a[..., 1], a[..., 2] = rgb_col
    a[..., 3] = (np.clip(mask, 0, 1) * alpha).astype(np.uint8)
    return _rgba(a)


def _clip_img(out, lo, hi):
    """Cảnh báo cháy (đỏ) / bệt đen (xanh) như phím J của LrC."""
    a = np.zeros(out.shape[:2] + (4,), np.uint8)
    if hi:
        a[out.max(axis=2) >= 0.995] = (255, 40, 40, 255)
    if lo:
        a[out.max(axis=2) <= 0.004] = (40, 120, 255, 255)
    return _rgba(a)


# ================================================================== Navigator

class Navigator(QWidget):
    panTo = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.pix = None
        self.hover = None
        self.hover_name = ""
        self.view = QRectF(0, 0, 1, 1)
        self.zoomed = False
        self.setCursor(Qt.PointingHandCursor)

    def set_pix(self, pm):
        self.pix = pm
        self.update()

    def set_hover(self, pm, name=""):
        self.hover, self.hover_name = pm, name
        self.update()

    def _rect(self, pm):
        W, H = self.width() - 8, self.height() - 8
        s = min(W / pm.width(), H / pm.height())
        w, h = pm.width() * s, pm.height() * s
        return QRectF(4 + (W - w) / 2, 4 + (H - h) / 2, w, h)

    def mousePressEvent(self, e):
        self._pan(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._pan(e.position())

    def _pan(self, pos):
        if self.pix is None:
            return
        r = self._rect(self.pix)
        self.panTo.emit(min(max((pos.x() - r.left()) / r.width(), 0), 1),
                        min(max((pos.y() - r.top()) / r.height(), 0), 1))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1b1b1b"))
        pm = self.hover or self.pix
        if pm is None:
            return
        r = self._rect(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawPixmap(r, pm, QRectF(pm.rect()))
        if self.hover is not None:
            p.fillRect(QRectF(r.left(), r.bottom() - 18, r.width(), 18), QColor(0, 0, 0, 150))
            p.setPen(QColor("#ffcc80"))
            p.drawText(QRectF(r.left() + 4, r.bottom() - 17, r.width() - 8, 16), Qt.AlignLeft, self.hover_name)
        elif self.zoomed:
            v = self.view
            p.setPen(QPen(QColor("#ffffff"), 1.2))
            p.drawRect(QRectF(r.left() + v.left() * r.width(), r.top() + v.top() * r.height(),
                              v.width() * r.width(), v.height() * r.height()))


# ================================================================== tab Develop (lớp DevelopTab)

RIGHT_W = 410           # bề rộng ban đầu của cột phải; kéo mép cột để đổi, app nhớ cho lần sau

class DevelopTab(ToolsMixin, MaskMixin, LibraryMixin, LrImportMixin, KeysMixin, ColorMatchMixin, ColorSyncMixin, FlickerMixin, QWidget):
    editChanged = Signal(object)      # list[Item]
    scope_key, scope_show = "scope", True      # vectorscope: khoá lưu trạng thái trong config, mặc định hiện

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.item = None
        self.rows: dict[str, SliderRow] = {}       # key -> thanh chính
        self.mirrors: dict[str, list] = {}         # key -> các thanh phụ cùng key (HSL "Tất cả", Color Grading...)
        self.local_rows: dict[str, SliderRow] = {}
        self.base_cache: dict = {}
        self._csync_init()
        self.region = region.Source()        # ảnh cỡ gốc của tấm đang xem (dựng vùng nét khi phóng to)
        self.before_cache: dict = {}
        self.gen = 0
        self.busy = False
        self.pending = None
        self.clipboard = None
        ui = self.main.cfg.get("develop_ui", {})
        self.sync_groups, self.copy_groups = (saved_groups(ui, k) for k in ("sync_groups", "copy_groups"))
        self.tool = None
        self.mask_sel = -1
        self._overlay_hold = False                 # người dùng bật lại lớp phủ đỏ dù mask đã có chỉnh sửa
        self.part_sel = -1
        self.part_mode = "new"          # new | add | sub | intersect
        self.clip = (False, False)
        self.last = {}                  # ảnh nhỏ của lần dựng gần nhất (lấy mẫu WB, spot, TAT, dải màu...)
        self._tat = None
        self._tat_target = None
        self.tat_btns = []
        self._brush = None
        self._hover_gen = 0
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.hpool = QThreadPool()
        self.hpool.setMaxThreadCount(1)
        self.xpool = QThreadPool()          # nạp sẵn ảnh kế tiếp / trước
        self.xpool.setMaxThreadCount(1)
        self.ppool = QThreadPool()          # ảnh tạm hiện ngay khi mở ảnh
        self.ppool.setMaxThreadCount(1)
        self.drag_side = DRAG_SIDE
        self.roi_side = ROI_SIDES[1]
        self._base_due = True                # cần dựng lại ảnh nền (đã đổi thiết lập, không chỉ đổi zoom)
        self._ver = 0                        # tăng mỗi lần đổi thiết lập; vùng nét của bản cũ bị thay
        self.click_zoom = 1.0                # mức phóng to khi nhấp lên ảnh (đổi ở Navigator / ô zoom)
        self._drag_ms = self._roi_ms = None
        self._shown_path = self._shown_crop = None
        self.psig = FnSignal()
        self.psig.done.connect(self._placeholder_done)
        self.nsig = FnSignal()               # nạp sẵn: không cần xử lý kết quả
        self.rsig = FnSignal()
        self.rsig.done.connect(self._rendered)
        self.ssig = FnSignal()               # vùng nét khi phóng to
        self.ssig.done.connect(self._sharp_done)
        self.hsig = FnSignal()
        self.hsig.done.connect(self._hover_done)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._kick)
        self.setObjectName("devRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(DEV_CSS)
        self._build()

    # ============================================================ dựng giao diện
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        ui = self.main.cfg.setdefault("develop_ui", {})
        self.w_left, center = self._build_left(), self._build_center()      # trước cột phải: các trang công cụ dùng self.preview
        self.w_film, self.w_right = self._build_film(), self._build_right()
        top = self._split(Qt.Horizontal, [(self.w_left, 240, 0), (center, 1000, 1)])
        work = self._split(Qt.Vertical, [(top, 820, 1), (self.w_film, 150, 0)])
        # cột phải cao hết cửa sổ (dải phim không cắt ngang bên dưới): thấy được nhiều thanh kéo hơn
        whole = self._split(Qt.Horizontal, [(work, 1240, 1), (self.w_right, ui.get("right_w", RIGHT_W), 0)])
        whole.splitterMoved.connect(lambda _pos, _i: ui.update(right_w=self.w_right.width()))
        outer.addWidget(whole)

    @staticmethod
    def _split(direction, parts):
        """Xếp các phần cạnh nhau, kéo mép để đổi cỡ. parts: [(widget, cỡ ban đầu, giãn theo cửa sổ hay không)]."""
        split = QSplitter(direction)
        split.setHandleWidth(7)                     # mép đủ dày để nắm
        for i, (w, _size, stretch) in enumerate(parts):
            split.addWidget(w)
            split.setStretchFactor(i, stretch)
        split.setSizes([size for _w, size, _s in parts])
        return split

    # ------------------------------------------------------------ trái
    def _build_left(self):
        left = QWidget()
        left.setObjectName("devLeft")
        left.setAttribute(Qt.WA_StyledBackground, True)
        left.setMinimumWidth(210)
        left.setMaximumWidth(340)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(0)
        self.left_panels = PanelGroup()

        nav = Panel("Navigator", manager=self.left_panels)
        self.nav_zoom = QButtonGroup(self)
        self.nav_zoom.setExclusive(False)
        for i, (z, t) in enumerate((("fit", "FIT"), ("fill", "FILL"), (1.0, "1:1"), (2.0, "2:1"))):
            b = flat_button(t)
            b.clicked.connect(lambda _=False, z=z: self.set_zoom(z))
            self.nav_zoom.addButton(b, i)
            nav.extra.addWidget(b)
        self.nav_zoom.button(0).setChecked(True)
        self.navigator = Navigator()
        self.navigator.panTo.connect(self._nav_pan)
        nav.add(self.navigator)
        il.addWidget(nav)

        pre = Panel("Presets", manager=self.left_panels)
        b = QToolButton()
        b.setText("+")
        b.setIcon(theme.icon("plus", 12))
        b.setToolButtonStyle(Qt.ToolButtonIconOnly)
        b.setToolTip("Tạo preset từ thiết lập hiện tại")
        b.clicked.connect(self.save_dev_preset)
        self.b_lr = flat_button("Nhập", checkable=False)
        self.b_lr.setToolTip("Nhập preset Lightroom, áp thiết lập Lightroom có sẵn trong ảnh, tải thêm bộ preset.\n"
                             "Cũng có thể kéo file preset hoặc thư mục thả vào danh sách bên dưới.")
        self.b_lr.clicked.connect(self.preset_import_menu)
        pre.extra.addWidget(self.b_lr)
        pre.extra.addWidget(b)
        self.preset_tree = _PresetTree()
        self.preset_tree.setMinimumHeight(180)
        self.preset_tree.setToolTip("Nhấp: áp cho các ảnh đang chọn · rê chuột: xem trước ở Navigator")
        self.preset_tree.itemClicked.connect(self._preset_clicked)
        self.preset_tree.hovered.connect(self._preset_hover)
        self.preset_tree.dropped.connect(self.import_lr)
        self.preset_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.preset_tree.customContextMenuRequested.connect(self._preset_menu)
        pre.add(self.preset_tree)
        il.addWidget(pre)

        snap = Panel("Snapshots", manager=self.left_panels)
        b = QToolButton()
        b.setText("+")
        b.setIcon(theme.icon("plus", 12))
        b.setToolButtonStyle(Qt.ToolButtonIconOnly)
        b.setToolTip("Tạo snapshot (Ctrl+N)")
        b.clicked.connect(self.new_snapshot)
        snap.extra.addWidget(b)
        self.snap_list = _HoverList()
        self.snap_list.setMinimumHeight(70)
        self.snap_list.itemClicked.connect(self._snap_clicked)
        self.snap_list.hovered.connect(self._snap_hover)
        self.snap_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.snap_list.customContextMenuRequested.connect(self._snap_menu)
        snap.add(self.snap_list)
        il.addWidget(snap)

        hist = Panel("History", manager=self.left_panels)
        b = QToolButton()
        b.setText("✕")
        b.setIcon(theme.icon("close", 11))
        b.setToolButtonStyle(Qt.ToolButtonIconOnly)
        b.setToolTip("Xoá lịch sử (giữ trạng thái hiện tại)")
        b.clicked.connect(self.clear_history)
        hist.extra.addWidget(b)
        self.hist_list = _HoverList()
        self.hist_list.setMinimumHeight(160)
        self.hist_list.setToolTip("Nhấp để quay về bước đó · Ctrl+Z / Ctrl+Shift+Z: hoàn tác / làm lại")
        self.hist_list.itemClicked.connect(self._hist_clicked)
        self.hist_list.hovered.connect(self._hist_hover)
        hist.add(self.hist_list)
        il.addWidget(hist)
        il.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(inner)
        ll.addWidget(sc, 1)
        botw = QWidget()
        botw.setObjectName("devBottom")
        botw.setAttribute(Qt.WA_StyledBackground, True)
        bot = QHBoxLayout(botw)
        bot.setContentsMargins(8, 6, 8, 7)
        bot.setSpacing(5)
        self.b_copy = QPushButton("Copy...")
        self.b_copy.setToolTip("Sao chép thiết lập (Ctrl+Shift+C)")
        self.b_copy.clicked.connect(self.copy_settings)
        self.b_paste = QPushButton("Paste")
        self.b_paste.setToolTip("Dán thiết lập cho các ảnh đang chọn (Ctrl+Shift+V)")
        self.b_paste.clicked.connect(self.paste_settings)
        bot.addWidget(self.b_copy)
        bot.addWidget(self.b_paste)
        ll.addWidget(botw)
        self.reload_dev_presets()
        return left

    # ------------------------------------------------------------ giữa
    def _build_center(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.preview = p = DevPreview()
        p.navigate.connect(self.main.move_current)
        p.picked.connect(self._on_pick)
        p.spotAdd.connect(self._spot_add)
        p.spotSelect.connect(self._spot_select)
        p.spotChanged.connect(self._spot_changed)
        p.redeyeAdd.connect(self._eye_add)
        p.redeyeSelect.connect(self._eye_select)
        p.redeyeChanged.connect(self._eye_changed)
        p.angleChanged.connect(self._angle_from_preview)
        p.maskEdited.connect(self._mask_edited)
        p.maskCreated.connect(self._add_part)
        p.brushStroke.connect(self._brush_stroke)
        p.colorPicked.connect(self._color_picked)
        p.tatDrag.connect(self._tat_drag)
        p.guidesChanged.connect(self._guides_changed)
        p.keyAction.connect(self._key_action)
        p.zoomChanged.connect(self._zoom_changed)
        p.zoomRequest.connect(self._zoom_request)
        lay.addWidget(p, 1)

        tb = QWidget()
        tb.setObjectName("devToolbar")
        tb.setAttribute(Qt.WA_StyledBackground, True)
        tl = QHBoxLayout(tb)
        tl.setContentsMargins(10, 4, 10, 4)
        tl.setSpacing(4)
        self.b_loupe = flat_button("", tip="Loupe: một ảnh")
        self.b_loupe.setIcon(theme.icon("loupe", 18))
        self.b_loupe.setChecked(True)
        self.b_loupe.clicked.connect(lambda: self.set_view("loupe"))
        tl.addWidget(self.b_loupe)
        self.b_compare = flat_button("", tip="Trước / Sau (Y: trái|phải · Alt+Y: trên|dưới · Shift+Y: chia đôi)")
        self.b_compare.setIcon(theme.icon("before_after", 18))
        self.b_compare.clicked.connect(lambda: self.set_view(self.c_view.currentData()))
        tl.addWidget(self.b_compare)
        self.c_view = QComboBox()
        self.c_view.setToolTip("Trước / Sau")
        for k, t in (("lr", "Trái | Phải"), ("tb", "Trên | Dưới"), ("split_lr", "Chia đôi trái | phải"),
                     ("split_tb", "Chia đôi trên | dưới")):
            self.c_view.addItem(t, k)
        self.c_view.activated.connect(lambda _i: self.set_view(self.c_view.currentData()))
        tl.addWidget(self.c_view)
        self.b_before = flat_button("Trước \\", tip="Xem ảnh trước khi chỉnh (\\)")
        self.b_before.toggled.connect(self._toggle_before)
        tl.addWidget(self.b_before)
        tl.addSpacing(14)
        self.t_tag = flat_button("", tip="Tag / bỏ Tag (T)")
        self.t_tag.setIcon(theme.icon("flag", 16))
        self.t_tag.clicked.connect(lambda: (self.main.toggle_tag_selected(), self._sync_flags()))
        self.t_rej = flat_button("", tip="Loại / bỏ loại (X)")
        self.t_rej.setIcon(theme.icon("reject", 16))
        self.t_rej.clicked.connect(lambda: (self.main.toggle_reject_selected(), self._sync_flags()))
        tl.addWidget(self.t_tag)
        tl.addWidget(self.t_rej)
        self.t_stars = []
        for i in range(1, 6):
            b = flat_button("", tip=f"{i} sao (phím {i})")
            b.setIcon(theme.icon("star", 13, "#6a6a6a", "#e8e8e8"))
            b.setIconSize(QSize(13, 13))
            b.setStyleSheet("padding:1px 1px")
            b.clicked.connect(lambda _=False, i=i: self._star(i))
            self.t_stars.append(b)
            tl.addWidget(b)
        tl.addSpacing(14)
        tl.addWidget(QLabel("Zoom"))
        self.c_zoom = QComboBox()
        self.c_zoom.setToolTip("Zoom")
        for z, t in (("fit", "Fit"), ("fill", "Fill"), (0.25, "1:4"), (0.5, "1:2"), (1.0, "1:1"), (2.0, "2:1"),
                     (3.0, "3:1"), (4.0, "4:1")):
            self.c_zoom.addItem(t, z)
        self.c_zoom.activated.connect(lambda _i: self.set_zoom(self.c_zoom.currentData()))
        tl.addWidget(self.c_zoom)
        tl.addStretch(1)
        self.l_overlay = QLabel("Hiện ghim:")
        self.c_overlay = QComboBox()
        for k, t in (("auto", "Tự động"), ("always", "Luôn hiện"), ("never", "Ẩn")):
            self.c_overlay.addItem(t, k)
        self.c_overlay.activated.connect(self._overlay_mode)
        tl.addWidget(self.l_overlay)
        tl.addWidget(self.c_overlay)
        self.b_done = QPushButton("Xong")
        self.b_done.setToolTip("Đóng công cụ (Enter)")
        self.b_done.clicked.connect(lambda: self.set_tool(None))
        tl.addWidget(self.b_done)
        for wdg in (self.l_overlay, self.c_overlay, self.b_done):
            wdg.setVisible(False)
        lay.addWidget(tb)
        self.center = w                    # thanh Tethered Capture nằm dưới cùng cột này
        return w

    # ------------------------------------------------------------ phải
    def _build_right(self):
        right = QWidget()
        right.setObjectName("devRight")
        right.setAttribute(Qt.WA_StyledBackground, True)
        right.setMinimumWidth(330)
        right.setMaximumWidth(700)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.hist = HistogramWidget()
        self.hist.setToolTip("Kéo ngang trên histogram để chỉnh Blacks / Shadows / Exposure / Highlights / Whites.\n"
                             "Nhấp tam giác ở góc (hoặc J) để hiện vùng cháy / bệt đen.")
        self.hist.dragged.connect(self._hist_drag)
        self.hist.clipToggled.connect(self._clip_toggled)
        self.preview.probed.connect(self.hist.set_probe)
        rl.addWidget(self.hist)
        self.scope = VectorScope(self.main.cfg["app"].setdefault(self.scope_key, {"show": self.scope_show}))
        self.scope.changed.connect(self._scope_changed)
        self.hist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.hist.customContextMenuRequested.connect(self._hist_menu)
        rl.addWidget(self.scope)

        strip = QWidget()
        strip.setObjectName("devToolStrip")
        strip.setAttribute(Qt.WA_StyledBackground, True)
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(10, 3, 10, 3)
        sl.setSpacing(14)
        sl.addStretch(1)
        self.tool_btns = {}
        # dãy biểu tượng công cụ như LrC (chỉ hình, tên ở tooltip)
        for key, ico, txt, tip in (("crop", "crop", "Crop", "Crop Overlay — cắt & xoay thẳng (R)"),
                                   ("spot", "heal", "Spot", "Spot Removal — xoá đốm (Q)"),
                                   ("redeye", "redeye", "Mắt đỏ", "Red Eye Correction — sửa mắt đỏ"),
                                   ("mask", "mask", "Masking",
                                    "Masking — chỉnh cục bộ (Shift+W · M / Shift+M / K)")):
            b = QToolButton()
            b.setText(txt)
            b.setIcon(theme.icon(ico, 18))
            b.setIconSize(QSize(18, 18))
            b.setToolButtonStyle(Qt.ToolButtonIconOnly)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.setFixedSize(34, 26)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda on, k=key: self.set_tool(k if on else None))
            sl.addWidget(b)
            self.tool_btns[key] = b
        sl.addStretch(1)
        rl.addWidget(strip)

        self.drawer = QStackedWidget()
        self.drawer_pages = {"crop": self._crop_page(), "spot": self._spot_page(), "redeye": self._eye_page(),
                             "mask": self._mask_page()}
        for pg in self.drawer_pages.values():
            self.drawer.addWidget(pg)
        self.drawer.setVisible(False)

        scroll = self.right_scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel = QWidget()
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        pl.addWidget(self.drawer)
        self.panels = PanelGroup()
        for fn in (self._basic, self._tone_curve, self._mixer, self._grading, self._detail, self._lens,
                   self._transform, self._effects, self._calibration):
            pl.addWidget(fn())
        pl.addStretch(1)
        scroll.setWidget(panel)
        self.right_scroll = scroll
        rl.addWidget(scroll, 1)

        botw = QWidget()
        botw.setObjectName("devBottom")
        botw.setAttribute(Qt.WA_StyledBackground, True)
        bot = QHBoxLayout(botw)
        bot.setContentsMargins(8, 6, 8, 7)
        bot.setSpacing(5)
        self.k_autosync = Switch("Auto Sync: mỗi thay đổi áp cho TẤT CẢ ảnh đang chọn")
        self.k_autosync.setChecked(False)
        self.k_autosync.toggled.connect(self._update_sync_btn)
        bot.addWidget(self.k_autosync)
        self.b_sync = QPushButton("Sync")
        self.b_sync.setObjectName("syncBtn")
        self.b_sync.clicked.connect(self._sync_clicked)
        self.b_sync_more = QToolButton()          # ▾: mọi lựa chọn Sync
        self.b_sync_more.setObjectName("syncMore")
        self.b_sync_more.setText("▾")
        self.b_sync_more.setToolTip("Các lựa chọn Sync")
        self.b_sync_more.setFixedWidth(22)
        self.b_sync_more.clicked.connect(lambda: self._sync_menu(self.b_sync_more))
        self.b_reset = QPushButton("Reset")
        self.b_reset.setToolTip("Xoá mọi chỉnh của ảnh đang chọn (Ctrl+Shift+R)")
        self.b_reset.clicked.connect(self.reset_selected)
        botw.setStyleSheet("QPushButton#syncBtn[quick=\"true\"]{background:#1473e6;border:1px solid #2b86f5;"
                           "color:#ffffff;font-weight:600}"
                           "QPushButton#syncBtn[quick=\"true\"]:hover{background:#2b86f5}"
                           "QPushButton#syncBtn[quick=\"true\"]:pressed{background:#0f5fc0}")
        sync_box = QHBoxLayout()
        sync_box.setSpacing(0)
        sync_box.addWidget(self.b_sync, 1)
        sync_box.addWidget(self.b_sync_more)
        bot.addLayout(sync_box, 1)
        bot.addWidget(self.b_reset, 1)
        rl.addWidget(botw)
        return right

    # ------------------------------------------------------------ filmstrip
    def _build_film(self):
        fw = QWidget()
        fl = QVBoxLayout(fw)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.film_head = QLabel("")
        self.film_head.setObjectName("filmHead")
        fl.addWidget(self.film_head)
        self.film, self.film_delegate = film_strip(self.main, height=146)
        fl.addWidget(self.film, 1)
        return fw

    # ------------------------------------------------------------ tiện ích dựng
    def _make_row(self, key, label, lo, hi, step=1.0, dec=0, groove=None):
        """Thanh gắn thẳng với khoá develop `key`. Khoá đã có thanh chính -> thành thanh phụ (đồng bộ giá trị)."""
        r = SliderRow(key, label, lo, hi, step, dec, groove)
        r.changed.connect(self.set_value)
        if key in self.rows:
            self.mirrors.setdefault(key, []).append(r)
        else:
            self.rows[key] = r
        return r

    def _row(self, panel, key, label, lo, hi, step=1.0, dec=0, groove=None):
        return panel.add(self._make_row(key, label, lo, hi, step, dec, groove))

    def _show_value(self, key, value):
        """Cập nhật mọi thanh hiển thị khoá `key` (không phát tín hiệu)."""
        for r in [self.rows.get(key)] + self.mirrors.get(key, []):
            if r is not None:
                r.set_value(value)

    def _panel(self, title, group=None, expanded=False):
        p = Panel(title, key=group or "", switch=bool(group), expanded=expanded, manager=self.panels)
        if p.switch is not None:
            p.switch.toggled.connect(lambda on, g=group: self._panel_switch(g, on))
        return p

    def _seg(self, items, fn, checked=0):
        """Dãy nút chữ chọn một (kiểu "Color | Black & White" của LrC)."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        h.setSpacing(2)
        grp = QButtonGroup(w)
        grp.setExclusive(True)
        for i, (k, t) in enumerate(items):
            b = flat_button(t.replace("&", "&&"))
            b.setProperty("key", k)
            grp.addButton(b, i)
            h.addWidget(b)
            b.clicked.connect(lambda _=False, k=k: fn(k))
        if 0 <= checked < len(items):
            grp.button(checked).setChecked(True)
        h.addStretch(1)
        w.grp = grp
        return w

    @staticmethod
    def _seg_set(seg, key):
        for b in seg.grp.buttons():
            if b.property("key") == key:
                b.setChecked(True)

    @staticmethod
    def _seg_key(seg):
        b = seg.grp.checkedButton()
        return b.property("key") if b else None

    @staticmethod
    def _quiet(widget, fn):
        widget.blockSignals(True)
        try:
            fn()
        finally:
            widget.blockSignals(False)

    def _tat_button(self, tip, mode_fn):
        """Nút kéo trên ảnh. mode_fn cho biết đang chỉnh gì: "curve", "mix_hue", "mix_sat", "mix_lum", "mix_bw"."""
        b = QToolButton()
        b.setIcon(icon("tat", 16))
        b.setCheckable(True)
        b.setToolTip(tip)
        b.toggled.connect(lambda on: self._tat_mode(mode_fn() if on else None))
        self.tat_btns.append((b, mode_fn))
        return b

    # ------------------------------------------------------------ Basic
    def _basic(self):
        p = self._panel("Basic", expanded=True)
        h = QHBoxLayout()
        h.setContentsMargins(6, 0, 6, 0)
        h.addWidget(cap_label("Treatment:"))
        self.seg_treat = self._seg([("color", "Màu"), ("bw", "Đen trắng")], lambda k: self.set_value("bw", k == "bw"))
        h.addWidget(self.seg_treat, 1)
        self.b_bw = QPushButton("B&&W")      # nút ẩn: tương thích phím V
        self.b_bw.setCheckable(True)
        self.b_bw.setVisible(False)
        self.b_bw.clicked.connect(lambda on: self.set_value("bw", bool(on)))
        p.add_layout(h)
        f = QGridLayout()
        f.setContentsMargins(6, 2, 6, 2)
        f.addWidget(cap_label("Profile"), 0, 0)
        self.c_profile = QComboBox()
        self.c_profile.setMaxVisibleItems(24)
        self.c_profile.setToolTip("Màu nền trước khi chỉnh. Profile có bảng màu trong preset Lightroom đã nhập nằm ở cuối danh sách")
        self.fill_profiles()
        self.c_profile.activated.connect(lambda _i: self.set_value("profile", self.c_profile.currentData()))
        f.addWidget(self.c_profile, 0, 1)
        lab = cap_label("Auto màu")
        lab.setToolTip("Tự khớp màu / sáng theo màu mặc định của app hoặc preset màu đã đo")
        f.addWidget(lab, 1, 0)
        ah = QHBoxLayout()
        self.b_auto = QPushButton("Bật")
        self.b_auto.setCheckable(True)
        self.b_auto.setToolTip("Bật/tắt tự chỉnh màu & sáng theo đích màu cho ảnh này")
        self.b_auto.clicked.connect(self._toggle_auto)
        self.b_auto.toggled.connect(lambda on: self.b_auto.setText("Bật" if on else "Tắt"))
        self.color_list = QComboBox()
        self.color_list.setToolTip("Đích của Auto màu: màu mặc định của app hoặc preset màu đã đo")
        self.color_list.activated.connect(lambda i: self.main.c_preset.setCurrentIndex(i))
        ah.addWidget(self.b_auto)
        ah.addWidget(self.color_list, 1)
        f.addLayout(ah, 1, 1)
        f.setColumnStretch(1, 1)
        p.add_layout(f)
        p.add(self._make_row("profile_amount", "Amount", 0, 200))
        wb = QHBoxLayout()
        wb.setContentsMargins(6, 4, 6, 0)
        self.b_pick = QToolButton()
        self.b_pick.setText("💧")
        self.b_pick.setCheckable(True)
        self.b_pick.setToolTip("Ống hút cân bằng trắng (W): nhấp vào vùng lẽ ra trắng / xám")
        self.b_pick.toggled.connect(self._pick_mode)
        self.c_wb = QComboBox()
        for k, t in WB_PRESETS:
            self.c_wb.addItem(t, k)
        self.c_wb.activated.connect(lambda _i: self._wb_preset(self.c_wb.currentData()))
        wb.addWidget(self.b_pick)
        wb.addWidget(cap_label("WB:"))
        wb.addWidget(self.c_wb, 1)
        p.add_layout(wb)
        self._row(p, "temp", "Temp", -100, 100, groove=grad(*GRADIENTS["temp"]))
        self._row(p, "tint", "Tint", -100, 100, groove=grad(*GRADIENTS["tint"]))
        p.caption("Tone")
        at = self.b_ai_tone = QPushButton(icon("spark", 16, "#bcd8ff"), "AI Auto Tone")
        at.setObjectName("smartDenoise")
        at.setToolTip("1 click (Ctrl+U): AI đo sáng toàn khung rồi tới khuôn mặt, dự đoán độ sáng theo phong cách CES\n"
                      "và phong cách riêng bạn đã dạy, rồi tự đặt Exposure / Contrast / Highlights / Shadows / Whites /\n"
                      "Blacks (+ Vibrance). Ảnh trong nhà (hoặc đã áp preset Nhà thi đấu) được chừa vùng sáng.\n"
                      "Chỉnh lại theo ý bạn: AI ghi nhớ để lần sau làm giống bạn hơn.")
        at.setStyleSheet("QPushButton#smartDenoise{background:#2f4f7a;color:#e8f0ff;border:1px solid #4b74ad;"
                         "border-radius:4px;padding:5px;font-weight:600} QPushButton#smartDenoise:hover{background:#3a5e90}")
        at.clicked.connect(self.auto_tone)
        am = QToolButton()
        am.setText("⋯")
        am.setToolTip("Phong cách AI đã học từ bạn: xem, bật / tắt học, xuất / nhập, quên")
        am.setFixedWidth(28)
        am.clicked.connect(lambda: self._ai_style_menu(am))
        roww = QWidget()
        rl = QHBoxLayout(roww)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(4)
        rl.addWidget(at, 1)
        rl.addWidget(am)
        p.add(roww)
        self.l_ai = QLabel("")
        self.l_ai.setWordWrap(True)
        self.l_ai.setStyleSheet("color:#8fa6c4;font-size:11px;padding:0 6px")
        self.l_ai.setVisible(False)
        p.add(self.l_ai)
        self._row(p, "exposure", "Exposure", -5, 5, 0.01, 2, grad("#111", "#eee"))
        self._row(p, "contrast", "Contrast", -100, 100)
        p.gap(4)
        self._row(p, "highlights", "Highlights", -100, 100)
        self._row(p, "shadows", "Shadows", -100, 100)
        self._row(p, "whites", "Whites", -100, 100)
        self._row(p, "blacks", "Blacks", -100, 100)
        p.caption("Presence")
        self._row(p, "texture", "Texture", -100, 100)
        self._row(p, "clarity", "Clarity", -100, 100)
        self._row(p, "dehaze", "Dehaze", -100, 100)
        p.gap(4)
        self._row(p, "vibrance", "Vibrance", -100, 100, groove=grad(*GRADIENTS["vibrance"]))
        self._row(p, "saturation", "Saturation", -100, 100, groove=grad(*GRADIENTS["saturation"]))
        return p

    # ------------------------------------------------------------ Tone Curve
    def fill_profiles(self, now="color"):
        """Danh sách Profile: của app, rồi các bảng màu đã nhập; chọn sẵn `now`."""
        c, luts = self.c_profile, colorlut.names()
        want = dv.PROFILES + list(luts.items())
        if now.startswith("lut:") and now not in luts:
            want.append((now, "Thiếu file bảng màu"))
        if [c.itemData(i) for i in range(c.count())] != [k for k, _t in want]:
            c.clear()
            for k, t in want:
                c.addItem(t, k)
        c.setCurrentIndex(max(0, c.findData(now)))

    def _tone_curve(self):
        p = self._panel("Tone Curve", "curve")
        top = QHBoxLayout()
        top.setContentsMargins(4, 0, 4, 0)
        self.seg_curve = self._seg([("param", "Parametric"), ("curve_rgb", "Point"), ("curve_r", "Đỏ"),
                                    ("curve_g", "Lục"), ("curve_b", "Lam")], self._set_channel)
        top.addWidget(self.seg_curve, 1)
        self.b_tat_curve = self._tat_button("Target Adjustment: kéo lên/xuống trên ảnh để chỉnh vùng tông dưới con trỏ",
                                            lambda: "curve")
        top.addWidget(self.b_tat_curve)
        p.add_layout(top)
        self.curve_stack = QStackedWidget()
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 0, 0, 0)
        self.pcurve = ParamCurveWidget()
        self.pcurve.changed.connect(lambda k, v, d: (self._show_value(k, v), self.set_value(k, v, d)))
        pv.addWidget(self.pcurve)
        for k, t in (("pc_highlights", "Highlights"), ("pc_lights", "Lights"), ("pc_darks", "Darks"),
                     ("pc_shadows", "Shadows")):
            pv.addWidget(self._make_row(k, t, -100, 100))
        for k, t, lo, hi in (("pc_split1", "Chia 1", 5, 45), ("pc_split2", "Chia 2", 30, 70),
                             ("pc_split3", "Chia 3", 55, 95)):
            r = self._make_row(k, t, lo, hi)
            r.setVisible(False)       # chỉnh bằng 3 tay nắm dưới đường cong (như LrC)
            pv.addWidget(r)
        self.curve_stack.addWidget(pw)
        cw = QWidget()
        cv = QVBoxLayout(cw)
        cv.setContentsMargins(0, 0, 0, 0)
        self.curve = CurveWidget()
        self.curve.changed.connect(lambda k, pts, d: self.set_value(k, pts, d))
        cv.addWidget(self.curve)
        cv.addWidget(muted_label("Nhấp để thêm điểm · kéo để chỉnh · nhấp đúp / chuột phải vào điểm để xoá · "
                            "nhấp đúp ô trống: về đường thẳng"))
        self.curve_stack.addWidget(cw)
        p.add(fit_stack(self.curve_stack))
        self._set_channel("param")
        return p

    # ------------------------------------------------------------ Color Mixer
    def _mixer(self):
        p = self._panel("Color Mixer", "mixer")
        top = QHBoxLayout()
        top.setContentsMargins(4, 0, 4, 0)
        self.seg_mixmode = self._seg([("hsl", "HSL"), ("color", "Color"), ("bwmix", "B&W")], self._mix_mode)
        top.addWidget(self.seg_mixmode, 1)
        self.b_mix_auto = QPushButton("Auto")
        self.b_mix_auto.setToolTip("Tự cân cả ba mục Hue, Saturation, Luminance: kéo các kênh màu về màu tự nhiên (da, cỏ, trời...)\n"
                                   "và độ đậm vừa phải, không cần ảnh mẫu. Chỉ đổi các thanh Color Mixer, cân bằng trắng giữ nguyên")
        self.b_mix_auto.clicked.connect(lambda: self.auto_mixer())
        top.addWidget(self.b_mix_auto)
        self.b_tat_mix = self._tat_button("Kéo trên ảnh: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên / xuống",
                                          lambda: "mix_bw" if self.mix_stack.currentIndex() == 2 else "mix_sat")
        self.b_tat_mix.hide()                      # tab HSL: mỗi mục có nút riêng
        top.addWidget(self.b_tat_mix)
        p.add_layout(top)
        self._build_match_box(p)
        p.caption("Chỉnh tay")
        self.mix_stack = QStackedWidget()
        # HSL
        hw = QWidget()
        hv = QVBoxLayout(hw)
        hv.setContentsMargins(0, 0, 0, 0)
        self.seg_hsl = self._seg([("hue", "Hue"), ("sat", "Saturation"), ("lum", "Luminance"), ("all", "Tất cả")],
                                 self._hsl_tab)
        hv.addWidget(self.seg_hsl)
        self.hsl_stack = QStackedWidget()
        self.b_hsl_tat = {}
        for tab in ("hue", "sat", "lum", "all"):
            page = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(2)
            for pf in (("hue", "sat", "lum") if tab == "all" else (tab,)):
                v.addLayout(self._hsl_head(tab, pf))
                for c in dv.COLORS8:
                    groove = grad("#111", MIX_COLORS[c]) if pf == "lum" else grad("#555", MIX_COLORS[c])
                    v.addWidget(self._make_row(f"{pf}_{c}", dv.COLOR_LABELS[c], -100, 100, groove=groove))
            self.hsl_stack.addWidget(page)
        hv.addWidget(fit_stack(self.hsl_stack))
        self.mix_stack.addWidget(hw)
        # Color: chọn 1 màu -> Hue / Sat / Lum
        cw = QWidget()
        cv = QVBoxLayout(cw)
        cv.setContentsMargins(4, 0, 4, 0)
        chips = QHBoxLayout()
        self.color_chips = QButtonGroup(cw)
        for i, c in enumerate(dv.COLORS8):
            b = QPushButton("")
            b.setCheckable(True)
            b.setFixedSize(26, 18)
            b.setToolTip(dv.COLOR_LABELS[c])
            b.setStyleSheet(f"QPushButton{{background:{MIX_COLORS[c]};border:1px solid #111;border-radius:9px}}"
                            f"QPushButton:checked{{border:2px solid #fff}}")
            self.color_chips.addButton(b, i)
            chips.addWidget(b)
        self.color_chips.button(0).setChecked(True)
        self.color_chips.idClicked.connect(lambda _i: self._load_color_rows())
        cv.addLayout(chips)
        self.crow = {}
        for pf in ("hue", "sat", "lum"):
            r = SliderRow("hue_red", HSL_NAMES[pf], -100, 100)
            r.changed.connect(lambda _k, v, d, pf=pf: self.set_value(f"{pf}_{self._chip_color()}", v, d))
            self.crow[pf] = r
            cv.addWidget(r)
        self.mix_stack.addWidget(cw)
        # B&W mix
        bw = QWidget()
        bv = QVBoxLayout(bw)
        bv.setContentsMargins(0, 0, 0, 0)
        b = QPushButton("Auto")
        b.setToolTip("Tự đặt B&W Mix theo màu của ảnh")
        b.clicked.connect(self.auto_bw_mix)
        bv.addWidget(b, 0, Qt.AlignRight)
        for c in dv.COLORS8:
            bv.addWidget(self._make_row(f"bw_{c}", dv.COLOR_LABELS[c], -100, 100, groove=grad("#222", MIX_COLORS[c])))
        self.mix_stack.addWidget(bw)
        p.add(fit_stack(self.mix_stack))
        return p

    # ------------------------------------------------------------ Color Grading
    def _grading(self):
        p = self._panel("Color Grading", "grading")
        self.seg_cg = self._seg([("3way", "3 vùng"), ("shadow", "Shadows"), ("mid", "Midtones"),
                                 ("high", "Highlights"), ("global", "Global")], self._cg_view)
        p.add(self.seg_cg)
        self.cg_stack = QStackedWidget()
        self.wheels = {}
        w3 = QWidget()
        g = QGridLayout(w3)
        g.setContentsMargins(2, 2, 2, 2)
        for key, title, r, c in (("mid", "Midtones", 0, 0), ("shadow", "Shadows", 1, 0), ("high", "Highlights", 1, 1)):
            box = QVBoxLayout()
            lab = cap_label(title)
            lab.setAlignment(Qt.AlignCenter)
            wh = ColorWheel(118)
            wh.changed.connect(lambda hh, ss, d, k=key: self._wheel(k, hh, ss, d))
            self.wheels.setdefault(key, []).append(wh)
            lum = SliderRow(f"cg_{key}_l", "", -100, 100, label_w=0)
            lum.lab.setVisible(False)
            lum.setToolTip("Luminance")
            lum.changed.connect(self.set_value)
            self.mirrors.setdefault(f"cg_{key}_l", []).append(lum)
            box.addWidget(lab)
            box.addWidget(wh, 0, Qt.AlignCenter)
            box.addWidget(lum)
            if key == "mid":
                g.addLayout(box, 0, 0, 1, 2, Qt.AlignHCenter)
            else:
                g.addLayout(box, r, c)
        self.cg_stack.addWidget(w3)
        for key in ("shadow", "mid", "high", "global"):
            page = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(0, 0, 0, 0)
            wh = ColorWheel(190)
            wh.changed.connect(lambda hh, ss, d, k=key: self._wheel(k, hh, ss, d))
            self.wheels.setdefault(key, []).append(wh)
            v.addWidget(wh, 0, Qt.AlignCenter)
            v.addWidget(self._make_row(f"cg_{key}_h", "Hue", 0, 360, groove=hue_grad()))
            v.addWidget(self._make_row(f"cg_{key}_s", "Saturation", 0, 100))
            v.addWidget(self._make_row(f"cg_{key}_l", "Luminance", -100, 100))
            self.cg_stack.addWidget(page)
        p.add(fit_stack(self.cg_stack))
        self._row(p, "cg_blend", "Blending", 0, 100)
        self._row(p, "cg_balance", "Balance", -100, 100)
        return p

    # ------------------------------------------------------------ Detail
    def _detail(self):
        p = self._panel("Detail", "detail")
        p.caption("Sharpening")
        self._row(p, "sharp_amount", "Amount", 0, 150)
        self._row(p, "sharp_radius", "Radius", 0.5, 3.0, 0.1, 1)
        self._row(p, "sharp_detail", "Detail", 0, 100)
        self._row(p, "sharp_masking", "Masking", 0, 100)
        p.caption("Smart Denoise")
        self._build_smart_box(p)
        b = QPushButton("Auto")
        b.setToolTip("Đo mức nhiễu của ảnh (ở 100%) và tự đặt Nhiễu hạt / Nhiễu màu")
        b.clicked.connect(self.auto_noise)
        p.caption("Noise Reduction (thủ công)", b)
        tips = {"nr_lum": "Nhiễu hạt (luminance): hạt lấm tấm sáng/tối. Ngưỡng tự theo mức nhiễu đo được của ảnh, "
                          "vùng tối được khử mạnh hơn vùng sáng.",
                "nr_lum_detail": "Cao = giữ chi tiết nhỏ (tóc, vải), thấp = mịn hơn",
                "nr_lum_contrast": "Cao = giữ tương phản cục bộ, tránh da bị bết/nhựa",
                "nr_color": "Nhiễu màu (chroma): đốm/vệt màu xanh đỏ lốm đốm, nhất là ở vùng tối",
                "nr_color_detail": "Cao = giữ viền màu nhỏ sắc nét, thấp = khử sạch hơn",
                "nr_color_smooth": "Cao = khử thêm các mảng màu loang lớn"}
        for key, label in (("nr_lum", "Nhiễu hạt"), ("nr_lum_detail", "Detail"), ("nr_lum_contrast", "Contrast"),
                           (None, None), ("nr_color", "Nhiễu màu"), ("nr_color_detail", "Detail"),
                           ("nr_color_smooth", "Smoothness")):
            if key is None:
                p.gap(4)
                continue
            self._row(p, key, label, 0, 100).setToolTip(tips[key])
        return p

    # ------------------------------------------------------------ Lens
    def _lens(self):
        p = self._panel("Lens Corrections", "lens")
        self.seg_lens = self._seg([("profile", "Profile"), ("manual", "Manual")],
                                  lambda k: self.lens_stack.setCurrentIndex(0 if k == "profile" else 1))
        p.add(self.seg_lens)
        self.lens_stack = QStackedWidget()
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(8, 4, 8, 4)
        self.k_ca = QCheckBox("Remove Chromatic Aberration (khử viền sắc sai)")
        self.k_ca.toggled.connect(lambda on: self.set_value("lens_ca", bool(on)))
        pv.addWidget(self.k_ca)
        k = QCheckBox("Enable Profile Corrections")
        k.setEnabled(False)
        k.setToolTip("File JPG không kèm dữ liệu méo / tối góc của ống kính. Dùng tab Manual để chỉnh tay.")
        pv.addWidget(k)
        pv.addWidget(muted_label("Ảnh JPG đã được máy ảnh sửa ống kính một phần; méo hình / tối góc còn lại: chỉnh ở "
                            "tab Manual."))
        self.lens_stack.addWidget(pw)
        mw = QWidget()
        mv = QVBoxLayout(mw)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.addWidget(cap_label("Distortion"))
        mv.addWidget(self._make_row("lens_distort", "Amount", -100, 100))
        self.k_constrain1 = QCheckBox("Constrain Crop")
        self.k_constrain1.toggled.connect(lambda on: self.set_value("tr_constrain", bool(on)))
        mv.addWidget(self.k_constrain1)
        mv.addWidget(cap_label("Defringe"))
        mv.addWidget(self._make_row("defringe_purple", "Purple", 0, 20, groove=grad("#333", "#a040ff")))
        mv.addWidget(self._make_row("defringe_green", "Green", 0, 20, groove=grad("#333", "#40c040")))
        mv.addWidget(cap_label("Vignetting"))
        mv.addWidget(self._make_row("lens_vig", "Amount", -100, 100))
        mv.addWidget(self._make_row("lens_vig_mid", "Midpoint", 0, 100))
        self.lens_stack.addWidget(mw)
        p.add(fit_stack(self.lens_stack))
        return p

    # ------------------------------------------------------------ Transform
    def _transform(self):
        p = self._panel("Transform", "transform")
        p.add(cap_label("Upright"))
        self.seg_upright = self._seg([("off", "Off"), ("auto", "Auto"), ("guided", "Guided"), ("level", "Level"),
                                      ("vertical", "Vertical"), ("full", "Full")], self.set_upright)
        p.add(self.seg_upright)
        self.l_up = muted_label("")
        p.add(self.l_up)
        self.k_constrain = QCheckBox("Constrain Crop")
        self.k_constrain.toggled.connect(lambda on: self.set_value("tr_constrain", bool(on)))
        p.add(self.k_constrain)
        p.caption("Transform")
        self._row(p, "tr_vertical", "Vertical", -100, 100)
        self._row(p, "tr_horizontal", "Horizontal", -100, 100)
        self._row(p, "rotate", "Rotate", -45, 45, 0.1, 1)
        self._row(p, "tr_aspect", "Aspect", -100, 100)
        self._row(p, "tr_scale", "Scale", 50, 150)
        self._row(p, "tr_x", "X Offset", -100, 100)
        self._row(p, "tr_y", "Y Offset", -100, 100)
        return p

    # ------------------------------------------------------------ Effects
    def _effects(self):
        p = self._panel("Effects", "effects")
        p.caption("Post-Crop Vignetting")
        h = QHBoxLayout()
        h.setContentsMargins(8, 0, 8, 0)
        self.c_vstyle = QComboBox()
        for k, t in (("highlight", "Highlight Priority"), ("color", "Color Priority"), ("paint", "Paint Overlay")):
            self.c_vstyle.addItem(t, k)
        self.c_vstyle.activated.connect(lambda _i: self.set_value("vig_style", self.c_vstyle.currentData()))
        h.addWidget(cap_label("Style"))
        h.addWidget(self.c_vstyle, 1)
        p.add_layout(h)
        self._row(p, "vig_amount", "Amount", -100, 100, groove=grad("#111", "#eee"))
        self._row(p, "vig_mid", "Midpoint", 0, 100)
        self._row(p, "vig_round", "Roundness", -100, 100)
        self._row(p, "vig_feather", "Feather", 0, 100)
        self._row(p, "vig_highlights", "Highlights", 0, 100)
        p.caption("Grain")
        self._row(p, "grain_amount", "Amount", 0, 100)
        self._row(p, "grain_size", "Size", 0, 100)
        self._row(p, "grain_rough", "Roughness", 0, 100)
        return p

    # ------------------------------------------------------------ Calibration
    def _calibration(self):
        p = self._panel("Calibration", "calibration")
        p.add(muted_label("Process: phiên bản hiện tại"))
        p.caption("Shadows")
        self._row(p, "cal_shadow_tint", "Tint", -100, 100, groove=grad("#3cae47", "#c23cc2"))
        for c, col, t in (("red", "#e53935", "Red Primary"), ("green", "#43a047", "Green Primary"),
                          ("blue", "#1e88e5", "Blue Primary")):
            p.caption(t)
            self._row(p, f"cal_{c}_h", "Hue", -100, 100, groove=hue_grad())
            self._row(p, f"cal_{c}_s", "Saturation", -100, 100, groove=grad("#777", col))
        return p

    # ============================================================ gắn model / nạp ảnh
    def attach(self, proxy, selection_model):
        self.film.setModel(proxy)
        self.film.setSelectionModel(selection_model)
        self.film.setItemDelegate(self.film_delegate)
        selection_model.selectionChanged.connect(lambda *_: (self._update_film_head(), self._update_sync_btn()))
        self.main.c_preset.currentIndexChanged.connect(lambda i: self.color_list.setCurrentIndex(i))
        self.reload_color_list()

    def auto_of(self, it):
        a = (it.edit or {}).get("auto")
        return self.main.effective()["color"] if a is None else bool(a)

    def load_item(self, it):
        if it is not self.item:
            self.ai_learn_flush()                # vừa chạy AI Auto Tone trên ảnh cũ: ghi nhớ cách người dùng chỉnh
            if self.l_ai.isVisible():
                self.l_ai.setVisible(False)
            if self.tool == "crop" and self.item is not None:
                self.set_tool(None)
            self.mask_sel = self.part_sel = 0 if it is not None and (it.edit or {}).get("masks") else -1
            self._overlay_hold = False
            self.preview.spot_sel = self.preview.eye_sel = -1
            self.preview.guides = []
            self.last = {}
            if it is not None and self._shown_path != it.path:
                self._start_placeholder(it)
        self.item = it
        self._quiet(self.b_pick, lambda: self.b_pick.setChecked(False))
        self._sync_flags()
        self._update_film_head()
        self._update_sync_btn()
        if not it:
            self.preview.set_message("Chọn một ảnh ở filmstrip bên dưới")
            self.hist.set_hist(None)
            self.scope.set_data(None)
            self.navigator.set_pix(None)
            self.hist_list.clear()
            self.snap_list.clear()
            return
        self._ensure_history(it)
        self._sync_crop_history(it)
        self._load_controls()
        self._load_tool_data()
        self.refresh_history()
        self.refresh_snapshots()
        if "t_flick" in self.__dict__:
            self.main.smart_kick()
            self.main.sdn.fill([it])
            self.t_flick.start()
        self.hist.exif = self._exif_line(it)
        self.request(False)

    @staticmethod
    def _exif_line(it):
        try:
            from autoedit.ui.culling.big_preview import exif_details
            ex = exif_details(it.path)
        except Exception:   # noqa: BLE001
            return ""
        parts = [f"ISO {ex['iso']}" if ex.get("iso") else "", ex.get("focal", ""), ex.get("aperture", ""),
                 (ex.get("shutter", "") + " s") if ex.get("shutter") else ""]
        return "    ".join(x for x in parts if x)

    def _load_controls(self):
        e = self.item.edit or {}
        for k in set(self.rows) | set(self.mirrors):
            self._show_value(k, dv.get(e, k))
        self.curve.set_curves(e)
        self.pcurve.set_edit(e)
        self._quiet(self.b_auto, lambda: self.b_auto.setChecked(self.auto_of(self.item)))
        self.b_auto.setText("Bật" if self.b_auto.isChecked() else "Tắt")
        bw = bool(dv.get(e, "bw"))
        self.b_bw.setChecked(bw)
        self._seg_set(self.seg_treat, "bw" if bw else "color")
        prof = dv.get(e, "profile")
        self.fill_profiles(prof)
        self.rows["profile_amount"].setVisible(prof not in ("color", "mono"))
        t, ti = dv.get(e, "temp"), dv.get(e, "tint")
        wbk = next((k for k, (a, b) in WB_VALUES.items() if a == t and b == ti), "custom")
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData(wbk)))
        for key, whs in self.wheels.items():
            for wh in whs:
                wh.set_value(dv.get(e, f"cg_{key}_h"), dv.get(e, f"cg_{key}_s"))
        self.c_vstyle.setCurrentIndex(max(0, self.c_vstyle.findData(dv.get(e, "vig_style"))))
        self._quiet(self.k_ca, lambda: self.k_ca.setChecked(bool(dv.get(e, "lens_ca"))))
        for k in (self.k_constrain, self.k_constrain1, self.k_constrain2):
            self._quiet(k, lambda k=k: k.setChecked(bool(dv.get(e, "tr_constrain"))))
        self._seg_set(self.seg_upright, dv.get(e, "upright"))
        up = [dv.get(e, k) for k in ("up_rot", "up_v", "up_h")]
        self.l_up.setText(f"Upright: xoay {up[0]:+.2f}° · dọc {up[1]:+.0f} · ngang {up[2]:+.0f}" if any(up) else "")
        off = set(e.get("off") or [])
        for pnl in self.panels:
            if pnl.switch is not None:
                self._quiet(pnl.switch, lambda pnl=pnl: pnl.switch.setChecked(pnl.key not in off))
                pnl.switch.update()
        self._load_color_rows()

    def _load_tool_data(self):
        e = self.item.edit or {}
        p = self.preview
        p.spots = copy.deepcopy(e.get("spots") or [])
        p.eyes = copy.deepcopy(e.get("redeye") or [])
        p.angle = dv.get(e, "rotate")
        if self.tool != "crop":
            p.crop = list(self.item.crop) if self.item.crop else None
        self._mask_ui()
        p.update()

    def refresh(self):
        if self.item:
            self.load_item(self.item)

    def _sync_flags(self):
        it = self.item
        self.t_tag.setChecked(bool(it and it.tag))
        self.t_rej.setChecked(bool(it and it.rejected))
        for i, b in enumerate(self.t_stars, 1):
            b.setChecked(bool(it and it.rating >= i))

    def _star(self, i):
        self.main.set_rating(0 if self.item and self.item.rating == i else i)
        self._sync_flags()

    def _update_film_head(self):
        n = self.main.proxy.rowCount()
        sel = len(self.main.selected_items())
        name = self.item.name if self.item else ""
        self.film_head.setText(f"{n} ảnh  /  {sel} đang chọn   ·   {name}")

    def _update_sync_btn(self, *_):
        """1 ảnh: "Sync" (nhấp để chọn: thiết lập gần nhất / trước đó). Từ 2 ảnh: "Quick Sync" màu xanh dương,
        nhấp là hỏi mục cần chép, rồi chép từ ảnh chọn trước sang các ảnh chọn sau."""
        multi = len(self.main.selected_items()) > 1
        auto = self.k_autosync.isChecked()
        quick = multi and not auto
        self.b_sync.setText("Auto Sync" if (multi and auto) else ("Quick Sync" if quick else "Sync"))
        if self.b_sync.property("quick") != quick:         # nạp lại kiểu tốn thời gian: chỉ làm khi đổi trạng thái
            self.b_sync.setProperty("quick", quick)
            self.b_sync.style().unpolish(self.b_sync)
            self.b_sync.style().polish(self.b_sync)
        names = self._recent_sources()
        if quick:
            tip = f"Quick Sync (Ctrl+Alt+S): chép từ ảnh chọn trước ({self.main.picked_first(self.main.selected_items()).name})\n" \
                  "sang các ảnh chọn sau, có cửa sổ để tích mục cần chép.\n" \
                  "▾ bên cạnh: Sync từ ảnh đang xem (Ctrl+Shift+S), hoặc dán thiết lập gần nhất / trước đó."
        else:
            tip = ("Sync: dán thiết lập ảnh đã chỉnh gần nhất (Ctrl+Alt+V) hoặc trước đó cho ảnh đang chọn.\n"
                   f"Gần nhất: {names[0].name if names else '—'} · Trước đó: {names[1].name if len(names) > 1 else '—'}")
        self.b_sync.setToolTip(tip)
        self.main.smart_kick()

    def _sync_clicked(self):
        if len(self.main.selected_items()) > 1:
            if not self.k_autosync.isChecked():
                self.quick_sync()
        else:
            self._sync_menu(self.b_sync)

    # ============================================================ thay đổi thiết lập
    def targets(self):
        """Các ảnh nhận thay đổi: ảnh đang xem, + các ảnh đang chọn nếu bật Auto Sync."""
        if not self.item:
            return []
        if self.k_autosync.isChecked():
            sel = self.main.selected_items()
            if self.item not in sel:
                sel.append(self.item)
            return sel
        return [self.item]

    PREFIX = {"hue_": "HSL Hue", "sat_": "HSL Sat", "lum_": "HSL Lum", "bw_": "B&W Mix", "cg_": "Color Grading",
              "sharp_": "Sharpen", "nr_": "Noise", "vig_": "Vignette", "grain_": "Grain", "cal_": "Calibration",
              "lens_": "Lens", "defringe_": "Defringe", "profile_": "Profile", "pc_": "Curve"}

    def _label(self, key, value):
        r = self.rows.get(key)
        name = r.lab.text() if r is not None and r.lab.text() else key
        pre = next((v for k, v in self.PREFIX.items() if key.startswith(k)), "")
        if pre:
            name = f"{pre}: {name}"
        if isinstance(value, bool):
            return f"{name}: {'bật' if value else 'tắt'}"
        if isinstance(value, (int, float)):
            return f"{name} {value:+.2f}" if key == "exposure" else f"{name} {value:+g}"
        if isinstance(value, str):
            return f"{name}: {value}"
        return name

    def _commit(self, items, label, dragging=False):
        """Sau mọi thay đổi: dựng lại preview, (khi thả chuột) ghi History và báo cửa sổ chính."""
        self.request(dragging)
        if not dragging:
            self._push_history(items, label)
            self.editChanged.emit(items)

    def _write(self, items, updates, drop=()):
        for it in items:
            e = {k: v for k, v in (it.edit or {}).items() if k not in drop}
            e.update(updates)
            it.edit = dv.clean(e)

    def set_value(self, key, value, dragging=False):
        if key in self.smart.rows:
            self._show_value(key, value)
            self.smart.set(key, value, dragging)
            return
        items = self.targets()
        for it in items:
            e = dict(it.edit or {})
            e[key] = value
            it.edit = dv.clean(e) if key != "auto" else {**dv.clean(e), "auto": value}
        if self.item is None:
            return
        e = self.item.edit or {}
        self._show_value(key, value) if not isinstance(value, (list, str, bool)) else None
        if key == "bw":
            self.b_bw.setChecked(bool(value))
            self._seg_set(self.seg_treat, "bw" if value else "color")
        elif key == "profile":
            self.rows["profile_amount"].setVisible(value not in ("color", "mono"))
        elif key.startswith("pc_"):
            self.pcurve.set_edit(e)
        elif key.startswith(("hue_", "sat_", "lum_")):
            self._load_color_rows()
        elif key.startswith("cg_") and key.endswith(("_h", "_s")):
            k = key[3:-2]
            for wh in self.wheels.get(k, []):
                wh.set_value(dv.get(e, f"cg_{k}_h"), dv.get(e, f"cg_{k}_s"))
        elif key in ("temp", "tint"):
            self.c_wb.setCurrentIndex(max(0, self.c_wb.findData("custom")))
        elif key == "rotate":
            self.preview.angle = float(value)
            self.preview.update()
        elif key == "tr_constrain":
            for k in (self.k_constrain, self.k_constrain1, self.k_constrain2):
                self._quiet(k, lambda k=k: k.setChecked(bool(value)))
        self._commit(items, self._label(key, value), dragging)

    def reload_edit(self):
        """Thiết lập của ảnh đang mở vừa bị thay từ bên ngoài (Learn): nạp lại các thanh và dựng lại ảnh."""
        self._load_controls()
        self._load_tool_data()
        self.request(False)

    def set_edit(self, it, new_edit, label, render=True):
        """Thay thiết lập cấu trúc (spot / mask / upright...) của một ảnh, ghi History."""
        it.edit = dv.clean(new_edit)
        self._push_history([it], label)
        self.editChanged.emit([it])
        if render:
            self.request(False)

    def _edit_list(self, key):
        return copy.deepcopy((self.item.edit or {}).get(key) or []) if self.item else []

    def _panel_switch(self, group, on):
        if not self.item:
            return
        items = self.targets()
        for it in items:
            off = set((it.edit or {}).get("off") or [])
            (off.discard if on else off.add)(group)
            self._write([it], {"off": sorted(off)})
        self._commit(items, f"{dv.GROUPS[group][0]}: {'bật' if on else 'tắt'}")

    def _toggle_auto(self, on):
        self.set_value("auto", bool(on))

    def _set_channel(self, k):
        self._seg_set(self.seg_curve, k)
        if k == "param":
            self.curve_stack.setCurrentIndex(0)
        else:
            self.curve_stack.setCurrentIndex(1)
            self.curve.set_channel(k)

    def _mix_mode(self, k):
        if self.tool == "tat" and self._tat_target != "curve":
            self.set_tool(None)
        self.mix_stack.setCurrentIndex({"hsl": 0, "color": 1, "bwmix": 2}[k])
        self.b_tat_mix.setVisible(k != "hsl")

    def _hsl_head(self, tab, pf):
        """Đầu mỗi mục Hue / Saturation / Luminance: nút kéo trên ảnh, tên mục, nút Reset của riêng mục đó."""
        name = HSL_NAMES[pf]
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 4, 0)
        what = {"hue": "sắc của màu đó đổi dần sang màu bên cạnh", "sat": "màu đó đậm lên hoặc nhạt đi",
                "lum": "màu đó sáng lên hoặc tối đi"}[pf]
        b = self.b_hsl_tat[tab, pf] = self._tat_button(
            f"Kéo {name} trên ảnh: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên / xuống,\n{what}. "
            f"Bấm lại nút hoặc Esc để thôi", lambda: "mix_" + pf)
        row.addWidget(b)
        row.addWidget(cap_label(name))
        row.addStretch(1)
        b = QPushButton("Reset")
        b.setToolTip(f"Đưa các thanh {name} về 0")
        b.setStyleSheet("padding:1px 9px")
        b.clicked.connect(lambda: self.reset_mixer((pf,)))
        row.addWidget(b)
        return row

    def _hsl_tab(self, k):
        self.hsl_stack.setCurrentIndex({"hue": 0, "sat": 1, "lum": 2, "all": 3}[k])
        if self.tool == "tat" and k != "all" and self._tat_target != "curve":
            self._tat_mode("mix_" + k)             # đang kéo trên ảnh mà đổi mục: kéo tiếp theo mục mới

    def _chip_color(self):
        return dv.COLORS8[max(0, self.color_chips.checkedId())]

    def _load_color_rows(self):
        if self.item:
            for pf, r in self.crow.items():
                r.set_value(dv.get(self.item.edit, f"{pf}_{self._chip_color()}"))

    def _cg_view(self, k):
        self.cg_stack.setCurrentIndex({"3way": 0, "shadow": 1, "mid": 2, "high": 3, "global": 4}[k])

    def _wheel(self, key, h, s, dragging):
        if not self.item:
            return
        items = self.targets()
        self._write(items, {f"cg_{key}_h": float(h), f"cg_{key}_s": float(s)})
        for wh in self.wheels.get(key, []):
            if not wh._drag:
                wh.set_value(h, s)
        for kk in (f"cg_{key}_h", f"cg_{key}_s"):
            self._show_value(kk, dv.get(self.item.edit, kk))
        self._commit(items, f"Color Grading: {key}", dragging)

    def _wb_preset(self, k):
        if not self.item or k == "custom":
            return
        if k == "auto":
            rgb = self.last.get("base")
            if rgb is None:
                return
            res = dv.auto_wb(rgb)
            t, ti = res["temp"], res["tint"]
        else:
            t, ti = WB_VALUES[k]
        items = self.targets()
        self._write(items, {"temp": float(t), "tint": float(ti)})
        self._show_value("temp", t)
        self._show_value("tint", ti)
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData(k)))
        self._commit(items, f"White Balance: {self.c_wb.currentText()}")

    def auto_wb(self):
        self._wb_preset("auto")

    def auto_tone(self):
        rgb = self.last.get("geom")
        if rgb is None or not self.item:
            return
        self.ai_learn_flush(rerun=True)
        style = self.main.ai_style()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res, info = ai_tone.auto_tone(rgb, self.item.edit or {}, style=style, with_info=True)
        finally:
            QApplication.restoreOverrideCursor()
        items = self.targets()
        self._write(items, res, drop=dv.TONE_KEYS + ("vibrance",))
        for k in dv.TONE_KEYS + ("vibrance",):
            self._show_value(k, dv.get(self.item.edit, k))
        self._commit(items, "AI Auto Tone")
        self._ai_pending = {"path": self.item.path, "info": info}
        self.l_ai.setText(ai_tone.describe(info))
        self.l_ai.setVisible(True)

    # ------------------------------------------------------------ học phong cách người dùng
    def ai_learn_flush(self, rerun=False):
        """Rời ảnh vừa chạy AI Auto Tone (hoặc chạy lại): so thông số hiện tại với thông số AI rồi ghi nhớ.
        rerun=True (bấm AI lại trên cùng ảnh): chỉ học nếu người dùng đã chỉnh, không tính là "đồng ý"."""
        p, self._ai_pending = getattr(self, "_ai_pending", None), None
        style = self.main.ai_style()
        if not p or not style.enabled:
            return
        it = self.main.catalog.by_path.get(p["path"]) if self.main.catalog else None
        if it is None:
            return
        ue = dict(it.edit or {})
        ai_e = p["info"].get("ai_edit", {})
        changed = any(abs(float(ue.get(k, 0)) - float(v)) > (0.04 if k == "exposure" else 2.5) for k, v in ai_e.items())
        if rerun and not changed:
            return
        try:
            learned = ai_tone.learn(p["info"], ue, style, it.name)
        except Exception as e:  # noqa: BLE001  (học hỏng không được làm hỏng thao tác chỉnh)
            self.main.log(f"AI Auto Tone: không ghi nhớ được ({e})")
            return
        if learned:
            self.main.statusBar().showMessage(f"AI đã ghi nhớ cách bạn chỉnh {it.name} — đã học {len(style)} ảnh", 5000)
            self.main.log(f"AI Auto Tone học phong cách từ {it.name} ({len(style)} mẫu)")

    def _ai_style_menu(self, btn):
        style = self.main.ai_style()
        m = QMenu(self)
        a1 = m.addAction("Học từ chỉnh sửa của tôi")
        a1.setCheckable(True)
        a1.setChecked(style.enabled)
        a2 = m.addAction("Áp phong cách đã học khi chạy AI")
        a2.setCheckable(True)
        a2.setChecked(style.apply)
        m.addSeparator()
        a_view = m.addAction(f"Phong cách đã học ({len(style)} ảnh)...")
        a_exp = m.addAction("Xuất phong cách ra file...")
        a_imp = m.addAction("Nhập phong cách từ file...")
        m.addSeparator()
        a_clr = m.addAction("Quên phong cách đã học...")
        a_exp.setEnabled(len(style) > 0)
        a_clr.setEnabled(len(style) > 0)
        act = m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))
        if act is a1:
            style.enabled = a1.isChecked()
            style.save()
        elif act is a2:
            style.apply = a2.isChecked()
            style.save()
        elif act is a_view:
            QMessageBox.information(self, "Phong cách AI đã học", style.summary() +
                                    "\n\nAI dùng thói quen chung của bạn, và ưu tiên cách bạn đã chỉnh những ảnh cùng loại "
                                    "cảnh (vd đá bóng đêm, trong nhà, chân dung). Càng chỉnh nhiều, AI càng giống bạn.")
        elif act is a_exp:
            path, _ = QFileDialog.getSaveFileName(self, "Xuất phong cách AI", "phong_cach_ai.json", "Phong cách (*.json)")
            if path:
                style.export(path)
                self.main.statusBar().showMessage(f"Đã xuất phong cách ({len(style)} ảnh)", 4000)
        elif act is a_imp:
            path, _ = QFileDialog.getOpenFileName(self, "Nhập phong cách AI", "", "Phong cách (*.json)")
            if path:
                try:
                    n = style.import_(path, merge=True)
                    QMessageBox.information(self, "Phong cách AI", f"Đã thêm {n} mẫu. Tổng: {len(style)} ảnh.")
                except (OSError, ValueError) as e:
                    QMessageBox.warning(self, "Phong cách AI", f"Không đọc được file: {e}")
        elif act is a_clr:
            if QMessageBox.question(self, "Quên phong cách", f"Xoá {len(style)} mẫu AI đã học từ bạn?") == \
                    QMessageBox.Yes:
                style.clear()
                self.main.statusBar().showMessage("Đã xoá phong cách AI đã học", 4000)

    def auto_noise(self):
        """Nút Auto của Noise Reduction: đo nhiễu ở độ phân giải gốc (vùng giữa ảnh) rồi đặt 2 thang."""
        if not self.item:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            lum, col = denoise.estimate_file(self.item.path)
        finally:
            QApplication.restoreOverrideCursor()
        vals = {"nr_lum": float(lum), "nr_color": float(col)}
        items = self.targets()
        self._write(items, vals)
        for k in vals:
            self._show_value(k, dv.get(self.item.edit, k))
        self._commit(items, "Noise Reduction: Auto")

    def auto_bw_mix(self):
        """B&W Mix tự động: màu nào tối (so với độ bão hoà) thì được nâng sáng để tách khối khi chuyển đen trắng."""
        rgb = self.last.get("geom")
        if rgb is None or not self.item:
            return
        import cv2
        hsv = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        vals = {}
        for i, c in enumerate(dv.COLORS8):
            ctr = dv.HUE_CENTERS[i]
            d = np.minimum(np.abs(H - ctr), 360 - np.abs(H - ctr))
            wgt = np.exp(-(d / 25) ** 2) * S
            vals[f"bw_{c}"] = 0.0 if wgt.sum() < 1e-3 else \
                float(np.clip(round((0.55 - float((V * wgt).sum() / wgt.sum())) * 80), -40, 40))
        items = self.targets()
        self._write(items, vals)
        for k in vals:
            self._show_value(k, dv.get(self.item.edit, k))
        self._commit(items, "B&W Mix: Auto")

    def _toggle_before(self, on):
        self.preview.show_before = on
        self.request(False)

    def set_view(self, mode):
        self.preview.mode = mode
        self.b_loupe.setChecked(mode == "loupe")
        self.b_compare.setChecked(mode != "loupe")
        if mode != "loupe":
            self.c_view.setCurrentIndex(max(0, self.c_view.findData(mode)))
        self.request(False)

    def cycle_view(self, mode):
        self.set_view("loupe" if self.preview.mode == mode else mode)

    def _overlay_mode(self, _i=0):
        self.preview.overlay_mode = self.c_overlay.currentData()
        self.preview.show_pins = self.preview.overlay_mode != "never"
        self.preview.update()

    def toggle_pins(self):
        i = self.c_overlay.findData("never" if self.preview.show_pins else "auto")
        self.c_overlay.setCurrentIndex(i)
        self._overlay_mode()

    def _pick_mode(self, on):
        if on:
            self.set_tool("wb")
        elif self.tool == "wb":
            self.set_tool(None)

    def _on_pick(self, fx, fy):
        """Ống hút WB: fx, fy là toạ độ trên ảnh đang xem (0..1)."""
        pm = self.preview.after
        if not pm or not self.item:
            return
        img = pm.toImage().convertToFormat(QImage.Format_RGB888)
        w, h = img.width(), img.height()
        cx, cy = int(fx * w), int(fy * h)
        vals = []
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                c = img.pixelColor(min(max(cx + dx, 0), w - 1), min(max(cy + dy, 0), h - 1))
                vals.append((c.redF(), c.greenF(), c.blueF()))
        e = self.item.edit or {}
        t, ti = dv.wb_from_sample(np.mean(vals, axis=0), dv.get(e, "temp"), dv.get(e, "tint"))
        items = self.targets()
        self._write(items, {"temp": float(round(t)), "tint": float(round(ti))})
        self._show_value("temp", round(t))
        self._show_value("tint", round(ti))
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData("custom")))
        self.b_pick.setChecked(False)
        self._commit(items, "White Balance: ống hút")

    # ------------------------------------------------------------ vectorscope
    def _scope_changed(self):
        self.main.save_cfg()
        out = self.last.get("out")
        if self.scope.on() and out is not None:
            self.scope.set_data(scope_data(out))

    def _hist_menu(self, pos):
        m = QMenu(self)
        a = m.addAction("Vectorscope")
        a.setCheckable(True)
        a.setChecked(self.scope.state.get("show", True))
        a.triggered.connect(self.scope.show_scope)
        m.exec(self.hist.mapToGlobal(pos))

    # ------------------------------------------------------------ histogram kéo / cảnh báo cháy
    def _hist_drag(self, key, value, dragging):
        self.set_value(key, value, dragging)

    def _clip_toggled(self, lo, hi):
        self.clip = (lo, hi)
        self.request(False)

    def toggle_clipping(self):
        on = not (self.clip[0] and self.clip[1])
        self.hist.clip_lo = self.hist.clip_hi = on
        self.hist.update()
        self._clip_toggled(on, on)

    # ============================================================ zoom / navigator
    def set_zoom(self, z, anchor=None, center=False):
        if isinstance(z, float):
            self.click_zoom = z              # mức phóng to khi nhấp chuột lên ảnh (như Navigator của LrC)
        self.preview.zoom_at(z, anchor, center=center)
        i = self.c_zoom.findData(z)
        if i >= 0:
            self.c_zoom.setCurrentIndex(i)
        idx = {"fit": 0, "fill": 1, 1.0: 2, 2.0: 3}.get(z)
        for j, b in enumerate(self.nav_zoom.buttons()):
            b.setChecked(j == idx)
        self._zoom_changed()
        self.request(False)

    def toggle_zoom(self):
        """Z / Space: Fit <-> mức phóng to đang chọn (mặc định 1:1), lấy tâm ảnh làm neo."""
        self.set_zoom("fit" if self.preview.zoomed() else getattr(self, "click_zoom", 1.0))

    def _zoom_request(self, z, pos):
        """Nhấp chuột lên ảnh: z None = phóng to tại điểm nhấp, "fit" = thu về vừa khung."""
        self.set_zoom(getattr(self, "click_zoom", 1.0) if z is None else z, pos, z is None and self.preview.center_zoom)

    def zoom_step(self, d):
        """Ctrl + / Ctrl - (như LrC): tăng / giảm một nấc zoom."""
        levels = ["fit", "fill", 0.25, 0.5, 1.0, 2.0, 3.0, 4.0]
        z = self.preview.zoom
        i = levels.index(z) if z in levels else (4 if isinstance(z, float) and z >= 1 else 0)
        self.set_zoom(levels[min(max(i + d, 0), len(levels) - 1)])

    def _nav_pan(self, u, v):
        if self.preview.zoomed():
            self.preview.zc = [u, v]
            self.preview.update()
            self._zoom_changed()

    def _zoom_changed(self):
        self.navigator.zoomed = self.preview.zoomed()
        self.navigator.view = self.preview.visible_rect01()
        self.navigator.update()
        s = self._view_scale()
        if s and not self.preview.covered(s):
            self.request(False, view=True)       # chỉ cần dựng vùng đang nhìn

    # ============================================================ render
    def request(self, dragging, view=False):
        """Hẹn dựng ảnh. view=True: thiết lập không đổi, chỉ đổi zoom / vị trí."""
        if not self.item or not self.isVisible():
            return
        if not view:
            self._base_due = True
            self._ver += 1
            if not self.preview.zoomed():
                self.preview.sharp = self.preview.sharp_before = None
        self.pending = dragging if not view else bool(self.pending)
        # đang hẹn rồi thì giữ nguyên giờ hẹn: chuột gửi sự kiện dày hơn 10 ms mà hẹn lại từ đầu mỗi lần thì ảnh
        # không bao giờ được dựng cho tới khi dừng tay
        if not self.timer.isActive():
            self.timer.start(8 if dragging or view else 0)

    def _view_scale(self):
        """Đang phóng to quá độ nét của ảnh nền -> tỉ lệ dựng vùng nét (1 = điểm ảnh gốc). 0: ảnh nền đủ nét."""
        p, it = self.preview, self.item
        if not it or not p.zoomed() or p.after is None or not p.full_size or self.tool == "crop":
            return 0.0
        fw = p.full_size[0]
        s = p.image_rect().width() * p.devicePixelRatioF() / max(fw, 1)
        long = max(it.width, it.height) or 6000
        return min(1.0, s) if long > BASE_SIDE and s > BASE_SIDE / long * 1.05 else 0.0

    def _view_spec(self, dragging):
        """Vùng cần dựng nét: ((u0, v0, u1, v1), tỉ lệ) hoặc None."""
        s = self._view_scale()
        if not s:
            return None
        p = self.preview
        v = p.visible_rect01()
        m = 0.0 if dragging else .08              # chừa lề để kéo ảnh một chút vẫn nét
        w, h = v.width() * m, v.height() * m
        rect = (max(0.0, v.left() - w), max(0.0, v.top() - h), min(1.0, v.right() + w), min(1.0, v.bottom() + h))
        if dragging:
            px = max(v.width() * p.full_size[0], v.height() * p.full_size[1]) * s
            s *= min(1.0, self.roi_side / max(px, 1))
        return rect, s

    def _kick(self):
        if self.busy or self.pending is None or not self.item:
            return
        dragging = self.pending
        self.pending = None
        it = self.item
        cfg = self.main.cfg
        side = self.drag_side if dragging else BASE_SIDE
        auto = self.auto_of(it)
        target = self.main.target_for(it) if auto else None
        tkey = self.main.target_key_for(it)
        cam = self.main.cam_of(it)
        edit = dict(it.edit or {})
        crop = None if self.tool == "crop" else it.crop
        path = it.path
        orig_long = max(it.width, it.height) or 6000
        cache, bcache = self.base_cache, self.before_cache
        need_before = self.preview.show_before or self.preview.mode != "loupe"
        clip = self.clip
        mask_sel = self.mask_sel if self.overlay_shown() else -1
        regions = automask.Regions(path, edit, compute=False)      # vùng AI chưa có: MaskService tìm ở luồng nền rồi dựng lại
        self.main.masks.fill([it])
        visualize = self.tool == "spot" and self.k_visualize.isChecked()
        quick = dragging
        same_crop = crop == self._shown_crop          # khung vừa đổi: dựng ảnh nền trước rồi mới tới vùng nét
        spec, src, ver, rkey = self._view_spec(dragging) if same_crop else None, self.region, self._ver, (path, it.mtime)
        tkey_s = json.dumps(tkey) if auto else ""
        if dragging and spec and not src.ready(rkey, edit, auto, tkey_s, cam):
            spec = None                          # chưa có sẵn (vd đang kéo Transform): tạm dùng ảnh nền
        base_due = self._base_due or not spec
        if spec and dragging:
            side = 480                           # vùng nét che hết màn hình; ảnh nền chỉ để vẽ histogram
        self._base_due = False

        scoped = self.scope.on()

        def stop():                              # có thao tác mới hơn đang chờ: bỏ dở bản đầy đủ
            return not quick and self.pending is True

        def edges(x):
            import cv2
            g = cv2.cvtColor(np.clip(x, 0, 1).astype(np.float32), cv2.COLOR_RGB2GRAY)
            return np.dstack([1 - np.clip(np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.0), cv2.CV_32F, ksize=3)) * 12,
                                          0, 1)] * 3)

        def sharp():
            t1 = time.perf_counter()
            geom = src.geom(rkey, edit, auto, target, tkey_s, cfg, cam)
            rect, s = spec
            px = 1.0 / pipeline.export_scale(it.width or 1, it.height or 1, crop, cfg)
            out, r = region.render(geom, edit, crop, rect, s, px, pipeline.seed_of(path), regions)
            res = {"sharp": to_qimage(edges(out) if visualize else out), "rect": r, "scale": s, "ver": ver, "quick": quick}
            if clip[0] or clip[1]:
                res["clip"] = _clip_img(out, clip[0], clip[1])
            if need_before:
                e0 = self._before_edit(edit)
                g0 = src.geom(rkey, e0, auto and self.before_from_base, target, tkey_s, cfg,
                              cam if self.before_from_base else None)
                res["before"] = to_qimage(region.render(g0, e0, crop, rect, s, px, pipeline.seed_of(path))[0])
            res["ms"] = (time.perf_counter() - t1) * 1000
            return res

        def fn():
            if spec:
                self.ssig.done.emit(0, sharp(), path)
                if not base_due:
                    return {"view": True}
                if stop():
                    return {"stopped": True}
            return full()

        def full():
            import cv2
            base = get_base(cache, path, side, auto, target, tkey_s, cfg, cam, edit)
            t1 = time.perf_counter()
            sc = max(base.shape[:2]) / orig_long
            f = pipeline.export_scale(it.width or 1, it.height or 1, crop, cfg)
            st = pipeline.render_stages(base, edit, False, None, cfg, crop, nr_scale=sc, px_scale=sc / f,
                                        seed=pipeline.seed_of(path), logo=False, base_done=True, stop=stop, regions=regions)
            if st is None:
                return {"stopped": True}
            out = st["out"]
            res = {"hist": histogram(out), "w": out.shape[1], "h": out.shape[0], "sc": sc}
            if scoped:
                res["scope"] = scope_data(out)
            sub = out[::4, ::4]
            if visualize:
                res["img"] = to_qimage(edges(out))
            else:
                res["img"] = to_qimage(out)
            mx = sub.max(axis=2)
            res["clip_frac"] = (float(np.mean(mx <= 0.004)), float(np.mean(mx >= 0.995)))
            if clip[0] or clip[1]:
                res["clip"] = _clip_img(out, clip[0], clip[1])
            if mask_sel >= 0:
                masks = edit.get("masks") or []
                if mask_sel < len(masks):
                    m = masking.raster(masks[mask_sel], st["geom"], regions)
                    if crop:
                        m = cropping.apply_crop(m[..., None], crop)[..., 0]
                    res["mask"] = _alpha_img(m, (255, 40, 40), 120)
            self._extra(res, base, edit, crop, quick)
            res["roi"] = spec is not None
            if quick:
                res["ms"] = (time.perf_counter() - t1) * 1000       # thời gian dựng (không tính nạp ảnh nền)
                return res
            small = 900 / max(out.shape[:2])

            def shrink(x):
                return cv2.resize(x, None, fx=small, fy=small, interpolation=cv2.INTER_AREA) if small < 1 else x
            res["out"] = shrink(out)
            res["geom"] = shrink(st["geom"])
            res["base"] = shrink(base)
            res["geom_aspect"] = st["geom"].shape[1] / st["geom"].shape[0]
            if any(edit.get(k) for k in ("up_rot", "up_v", "up_h")):     # ảnh chưa Upright (để tính lại Upright)
                noup = {k: v for k, v in edit.items() if k in GEOM_KEYS and k not in ("up_rot", "up_v", "up_h")}
                res["geom_noup"] = pipeline.render_stages(res["base"], noup, False, None, cfg, None, logo=False,
                                                          base_done=True)["geom"]
            else:
                res["geom_noup"] = res["geom"]
            if need_before:     # ảnh "trước": chưa chỉnh màu / auto, nhưng cùng hình học + crop để so sánh
                geo = self._before_edit(edit)
                bkey = (path, side, json.dumps(crop), json.dumps(geo, sort_keys=True))
                bimg = bcache.get(bkey)
                if bimg is None:
                    raw = base if self.before_from_base else core.load_rgb(path, side, develop=True)
                    bimg = to_qimage(pipeline.render_stages(raw, geo, False, None, cfg, crop, logo=False,
                                                            base_done=True)["out"])
                    if len(bcache) > 4:
                        bcache.pop(next(iter(bcache)))
                    bcache[bkey] = bimg
                res["before"] = bimg
            return res

        self.busy = True
        self.gen += 1
        self.pool.start(FnJob(self.gen, fn, self.rsig, path))

    # điểm nối cho tab Retouch (kế thừa DevelopTab)
    draft = None                          # tab Retouch: rt_* đang đặt thử cho lần xuất, None = dùng bình thường
    before_from_base = False

    def _before_edit(self, edit):
        """Thiết lập của ảnh "Trước": chỉ giữ hình học."""
        return {k: v for k, v in edit.items() if k in GEOM_KEYS}

    def _extra(self, res, base, edit, crop, dragging):
        pass

    def _adapt_drag(self, ms):
        """Kéo thanh: máy dựng chậm thì hạ độ phân giải tạm thời để ảnh vẫn theo kịp tay (như LrC)."""
        self._drag_ms = ms if self._drag_ms is None else self._drag_ms * 0.6 + ms * 0.4
        self.drag_side, self._drag_ms = self._adapt(DRAG_SIDES, self.drag_side, self._drag_ms)

    @staticmethod
    def _adapt(sides, cur, ms):
        i = sides.index(cur) if cur in sides else 0
        if ms > DRAG_TARGET_MS * 1.5 and i < len(sides) - 1:
            return sides[i + 1], None
        if ms < DRAG_TARGET_MS * 0.5 and i > 0:
            return sides[i - 1], None
        return cur, ms

    def _sharp_done(self, _gen, res, path):
        """Vùng nét đã dựng xong: phủ lên ảnh đang xem."""
        p = self.preview
        if not self.item or path != self.item.path or not p.zoomed() or p.after is None:
            return
        if res["quick"]:
            self._roi_ms = res["ms"] if self._roi_ms is None else self._roi_ms * .6 + res["ms"] * .4
            self.roi_side, self._roi_ms = self._adapt(ROI_SIDES, self.roi_side, self._roi_ms)
        p.sharp = (QPixmap.fromImage(res["sharp"]), res["rect"], res["scale"])
        p.sharp_before = (QPixmap.fromImage(res["before"]), res["rect"], res["scale"]) if "before" in res else None
        p.sharp_clip = res.get("clip")
        p.update()

    @staticmethod
    def _full_size(it, crop, res):
        """Cỡ gốc của phần ảnh đang xem; lấy từ cỡ file để không lệch theo độ phân giải của từng lần dựng."""
        if it.width and it.height:
            x0, y0, x1, y1 = cropping.crop_box(crop, it.width, it.height)
            if abs((x1 - x0) / (y1 - y0) - res["w"] / res["h"]) < .01 * res["w"] / res["h"]:
                return x1 - x0, y1 - y0
        return res["w"] / res["sc"], res["h"] / res["sc"]

    def _neighbors(self):
        """Hai ảnh kế tiếp và ảnh trước trong filmstrip (để nạp sẵn)."""
        v = self.main.view
        cur = v.currentIndex()
        out = []
        if cur.isValid():
            for r in (cur.row() + 1, cur.row() - 1, cur.row() + 2):
                if 0 <= r < self.main.proxy.rowCount():
                    it = self.main.proxy.index(r, 0).data(ItemRole)
                    if it is not None and it is not self.item:
                        out.append(it)
        return out

    def _prefetch(self):
        """Nạp sẵn ảnh nền của ảnh kế tiếp / trước (luồng riêng) để chuyển ảnh gần như tức thì."""
        cfg, cache = self.main.cfg, self.base_cache
        it, src = self.item, self.region
        if max(it.width, it.height) > BASE_SIDE and not sysmem.small():          # giải mã sẵn ảnh cỡ gốc: bấm phóng to là nét ngay
            key = (it.path, it.mtime)
            self.xpool.start(FnJob(0, lambda: self.item is it and src.raw(key) is not None, self.nsig, it.path))
        for it in self._neighbors():
            auto = self.auto_of(it)
            target = self.main.target_for(it) if auto else None
            tkey = json.dumps(self.main.target_key_for(it)) if auto else ""
            cam = self.main.cam_of(it)
            edit = dict(it.edit or {})
            key = (it.path, BASE_SIDE, auto, tkey, json.dumps(cam),
                   (flicker.key(dv.effective(edit)), smartdn.key(dv.effective(edit), it.path)))
            if key in cache:
                continue
            self.xpool.start(FnJob(0, lambda p=it.path, a=auto, t=target, k=tkey, c=cam, e=edit:
                                   get_base(cache, p, BASE_SIDE, a, t, k, cfg, c, e) is not None, self.nsig, it.path))

    def _start_placeholder(self, it):
        crop = it.crop
        self.ppool.start(FnJob(self.gen, lambda: placeholder_image(it.path, crop), self.psig, it.path))

    def _placeholder_done(self, _gen, img, path):
        p = self.preview
        if not self.item or path != self.item.path or self._shown_path == path or not hasattr(img, "width"):
            return
        crop = None if self.tool == "crop" else self.item.crop
        p.view_crop = tuple(crop) if crop else (0.0, 0.0, 1.0, 1.0)
        p.set_images(QPixmap.fromImage(img), None)
        self._shown_path = path

    def _rendered(self, gen, res, path):
        self.busy = False
        if isinstance(res, dict) and ("stopped" in res or "view" in res):
            if "stopped" in res:
                self._base_due = True
                if self.pending is None:
                    self.pending = False
            elif self.pending is None and not self.preview.covered(self._view_scale()) and self._view_scale():
                self.pending = False             # ảnh đã bị kéo đi trong lúc dựng
        elif isinstance(res, dict) and self.item and path == self.item.path:
            it = self.item
            p = self.preview
            self._shown_path = path
            if "ms" in res:
                self._adapt_drag(res["ms"])
            pm = QPixmap.fromImage(res["img"])
            before = QPixmap.fromImage(res["before"]) if res.get("before") is not None else p.before
            p.set_images(pm, before)
            crop = None if self.tool == "crop" else it.crop
            p.view_crop = tuple(crop) if crop else (0.0, 0.0, 1.0, 1.0)
            p.full_size = self._full_size(it, crop, res)
            self._shown_crop = crop
            if not res["roi"]:
                p.sharp = p.sharp_before = p.sharp_clip = None
            p.clip_img = res.get("clip")
            p.mask_img = res.get("mask")
            if "out" in res:
                self.last = {k: res.get(k) for k in ("out", "geom", "base", "geom_aspect", "geom_noup")}
                if self.tool == "crop":
                    p.geom_aspect = res["geom_aspect"]
                self.navigator.set_pix(pm.scaled(NAV_SIDE, NAV_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            e = it.edit or {}
            info = (("Bù máy · " if self.main.cam_of(it) is not None else "") +
                    ("Auto màu · " if self.auto_of(it) else "") + ("B&W · " if dv.get(e, "bw") else "") +
                    ("đã chỉnh" if dv.is_edited(e) else "chưa chỉnh"))
            self.hist.values = {k: dv.get(e, k) for k in ("blacks", "shadows", "exposure", "highlights", "whites")}
            self.hist.set_hist(res["hist"], info, res.get("clip_frac"))
            if "scope" in res:
                self.scope.set_data(res["scope"])
            self.curve.set_hist(res["hist"])
            self.pcurve.set_hist(res["hist"])
            self.navigator.zoomed = p.zoomed()
            self.navigator.view = p.visible_rect01()
            self._update_film_head()
            if "out" not in res and self.pending is None:
                self.pending = False        # sau lúc kéo: dựng lại bản đầy đủ
                self._base_due = True
            elif "out" in res and self.pending is None and self._view_scale() and not p.covered(self._view_scale()):
                self.pending = False        # vừa phóng to trong lúc dựng ảnh nền: còn thiếu vùng nét
            elif "out" in res and self.pending is None:
                self._prefetch()
        elif isinstance(res, str):
            self.main.log("Lỗi dựng preview: " + res.splitlines()[0])
            print(res)
        if self.pending is not None:
            self._kick()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()


