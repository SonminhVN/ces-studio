"""Dựng khung của tab Develop: cột trái, vùng ảnh, cột phải, dải phim.

Từng panel chỉnh (Basic, Tone Curve...) nằm ở panels.py; các trang công cụ (Crop, Spot, Mask...) ở tools.py, mask_ui.py và shape_ui.py."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSplitter,
                               QToolButton, QVBoxLayout, QWidget)

from autoedit.ui.common import theme
from autoedit.ui.common.widgets import film_strip
from autoedit.ui.common.wrap import low_screen, wrap_bar
from autoedit.ui.culling.quick_develop import full_button, skin_button
from autoedit.ui.develop.library import _HoverList, _PresetTree
from autoedit.ui.develop.navigator import Navigator
from autoedit.ui.develop.preview import DevPreview
from autoedit.ui.develop.scope import VectorScope
from autoedit.ui.develop.widgets import flat_button, HistogramWidget, PageStack, Panel, PanelGroup, Switch

RIGHT_W = 410           # bề rộng ban đầu của cột phải; kéo mép cột để đổi, app nhớ cho lần sau


class LayoutMixin:
    """Trộn vào DevelopTab. Chỉ tạo widget và nối tín hiệu."""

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

        self._navigator_panel(il)
        self._presets_panel(il)
        self._snapshots_panel(il)
        self._history_panel(il)
        il.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(inner)
        ll.addWidget(sc, 1)
        self._copy_bar(ll)
        self.reload_dev_presets()
        return left

    def _navigator_panel(self, il):
        """Navigator: ảnh nhỏ kèm khung vùng đang xem và các mức zoom."""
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

    def _presets_panel(self, il):
        """Cây preset: của app, của người dùng, nhập từ Lightroom."""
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

    def _snapshots_panel(self, il):
        """Snapshots: các bản chỉnh đã đặt tên."""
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

    def _history_panel(self, il):
        """History: từng bước chỉnh của ảnh."""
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

    def _copy_bar(self, ll):
        """Thanh đáy cột trái: Copy, Paste."""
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

    # ------------------------------------------------------------ giữa
    def _build_center(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._ui_preview(lay)
        self._toolbar(lay)
        self.center = w                    # thanh Tethered Capture nằm dưới cùng cột này
        return w

    def _ui_preview(self, lay):
        """Vùng ảnh, và nơi mỗi thao tác trên ảnh được xử lý."""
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
        p.pushStroke.connect(self._push_stroke)
        p.personPicked.connect(self.pick_person)
        p.colorPicked.connect(self._color_picked)
        p.tatDrag.connect(self._tat_drag)
        p.guidesChanged.connect(self._guides_changed)
        p.keyAction.connect(self._key_action)
        p.zoomChanged.connect(self._zoom_changed)
        p.resized.connect(self.t_size.start)
        p.zoomRequest.connect(self._zoom_request)
        lay.addWidget(p, 1)

    def _toolbar(self, lay):
        """Thanh dưới ảnh: Loupe, Trước / Sau, cờ, sao, zoom."""
        tb, tl = wrap_bar("devToolbar")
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
        self._ui_scopes(rl)
        self._tool_strip(rl)
        self.drawer = PageStack()
        self.drawer_pages = {"crop": self._crop_page(), "spot": self._spot_page(), "redeye": self._eye_page(),
                             "mask": self._mask_page(), "shape": self._shape_page()}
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
        pl.addWidget(self._full_auto_box())
        self.panels = PanelGroup()
        for fn in (self._basic, self._tone_curve, self._mixer, self._grading, self._detail, self._lens,
                   self._transform, self._effects, self._calibration):
            pl.addWidget(fn())
        pl.addStretch(1)
        scroll.setWidget(panel)
        self.right_scroll = scroll
        rl.addWidget(scroll, 1)

        self._sync_bar(rl)
        return right

    def _full_auto_box(self):
        """Nút FULL AUTO và Trắng da trên cùng, trước panel Basic. Áp cho mọi ảnh đang chọn, chạy ở Quick Develop của cửa sổ chính."""
        box = QWidget()
        box.setObjectName("fullAutoBox")
        h = QHBoxLayout(box)
        h.setContentsMargins(12, 9, 12, 9)
        self.b_full = full_button(lambda: self.main.quick_dev.full_auto(self.smart_targets()))
        self.b_bright = skin_button(lambda: self.main.quick_dev.bright_skin(self.smart_targets()))
        h.setSpacing(6)
        h.addWidget(self.b_full, 1)
        h.addWidget(self.b_bright)
        return box

    def _ui_scopes(self, rl):
        """Histogram và vectorscope trên cùng cột phải."""
        self.hist = HistogramWidget()
        self.hist.setToolTip("Kéo ngang trên histogram để chỉnh Blacks / Shadows / Exposure / Highlights / Whites.\n"
                             "Nhấp tam giác ở góc (hoặc J) để hiện vùng cháy / bệt đen.")
        self.hist.dragged.connect(self._hist_drag)
        self.hist.clipToggled.connect(self._clip_toggled)
        self.preview.probed.connect(self.hist.set_probe)
        rl.addWidget(self.hist)
        self.scope = VectorScope(self.main.cfg["app"].setdefault(self.scope_key, {"show": self.scope_show}), self)
        self.scope.changed.connect(self._scope_changed)
        self.hist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.hist.customContextMenuRequested.connect(self._hist_menu)
        rl.addWidget(self.scope)

    def _tool_strip(self, rl):
        """Dãy công cụ: Crop, Spot, Mắt đỏ, Masking."""
        strip = QWidget()
        strip.setObjectName("devToolStrip")
        strip.setAttribute(Qt.WA_StyledBackground, True)
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(10, 3, 10, 3)
        sl.setSpacing(14)
        sl.addStretch(1)
        self.tool_btns = {}
        # chỉ hình như LrC, tên ở tooltip
        for key, ico, txt, tip in (("crop", "crop", "Crop", "Crop Overlay — cắt & xoay thẳng (R)"),
                                   ("spot", "heal", "Spot", "Spot Removal — xoá đốm (Q)"),
                                   ("redeye", "redeye", "Mắt đỏ", "Red Eye Correction — sửa mắt đỏ"),
                                   ("mask", "mask", "Masking",
                                    "Masking — chỉnh cục bộ (Shift+W · M / Shift+M / K), nắn dáng người")):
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

    def _sync_bar(self, rl):
        """Thanh đáy cột phải: Auto Sync, Sync, Reset."""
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

    # ------------------------------------------------------------ filmstrip
    def _build_film(self):
        fw = QWidget()
        fl = QVBoxLayout(fw)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.film_head = QLabel("")
        self.film_head.setObjectName("filmHead")
        fl.addWidget(self.film_head)
        self.film, self.film_delegate = film_strip(self.main, height=112 if low_screen() else 146)
        fl.addWidget(self.film, 1)
        return fw
