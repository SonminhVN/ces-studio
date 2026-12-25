"""Tab Retouch: Heal, Dodge & Burn, Portrait Volumes, làm trắng răng. Phép tính ở autoedit/engine/retouch.py.

Dùng lại khung của tab Develop (vùng xem, zoom, so sánh, History, filmstrip, Sync), chỉ thay cột phải bằng các công cụ
retouch. Thiết lập nằm chung trong item.edit (khoá rt_*) nên Copy / Sync / preset / xuất ảnh dùng được ngay."""
from __future__ import annotations

import copy

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from autoedit.engine import develop as dv
from autoedit.engine import automask, devlocal, retouch
from autoedit.engine.cropping import apply_crop
from autoedit.ui.develop.develop_tab import DevelopTab
from autoedit.ui.develop.render import BASE_SIDE, tint_image
from autoedit.ui.develop.widgets import PanelGroup, muted_label

GROUPS = ("rt_heal", "rt_db", "rt_vol", "rt_teeth", "rt_area")
RT_KEYS = [k for g in GROUPS for k in dv.GROUPS[g][1]]
PRESETS = [("Tự nhiên", {"rt_heal": 80, "rt_db": 30, "rt_color": 20, "rt_vol": 15}),
           ("Chân dung", {"rt_heal": 100, "rt_db": 50, "rt_color": 40, "rt_vol": 35, "rt_teeth": 40}),
           ("Kỹ (beauty)", {"rt_heal": 100, "rt_heal_sens": 70, "rt_db": 75, "rt_color": 60, "rt_vol": 50, "rt_teeth": 60}),
           ("Ảnh thể thao", {"rt_heal": 60, "rt_db": 35, "rt_color": 30, "rt_vol": 25, "rt_heal_sens": 35})]


class RetouchTab(DevelopTab):
    scope_key, scope_show = "scope_retouch", False     # vectorscope: mặc định ẩn, chuột phải vào histogram để hiện
    before_from_base = True               # "Trước" = ảnh đã chỉnh màu nhưng chưa retouch

    def _base_side(self, it=None):
        return BASE_SIDE                  # dò da và mụn cần ảnh đủ lớn

    def _build_right(self):
        right = super()._build_right()    # giữ khung + histogram + Sync / Reset, cất dải công cụ và các panel màu
        lay = right.layout()
        for b in self.tool_btns.values():
            b.parentWidget().setVisible(False)
        self.right_scroll.setVisible(False)
        self.dev_panels, self.panels = self.panels, PanelGroup()
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._head())
        for fn in (self._heal, self._dodge, self._volumes, self._teeth):
            v.addWidget(fn())
        v.addWidget(self._area())
        v.addStretch(1)
        self.rt_scroll = sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(page)
        lay.insertWidget(lay.count() - 1, sc, 1)
        self.b_reset.setToolTip("Bỏ retouch của các ảnh đang chọn (màu và crop giữ nguyên)")
        for key, f in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo),
                       ("O", lambda: self.k_mask.toggle())):
            QShortcut(QKeySequence(key), self, f, context=Qt.WidgetWithChildrenShortcut)
        return right

    # ------------------------------------------------------------ cột phải
    def _head(self):
        w = QWidget()
        w.setObjectName("rtHead")
        w.setAttribute(Qt.WA_StyledBackground, True)
        w.setStyleSheet("#rtHead{background:#262626;border-bottom:1px solid #181818}"
                        "QPushButton#rtPre{background:#333;border:1px solid #474747;border-radius:5px;padding:6px 4px;color:#dcdcdc}"
                        "QPushButton#rtPre:hover{background:#3d3d3d;border-color:#5b5b5b}"
                        "QPushButton#rtPre:pressed{background:#2a2a2a}")
        g = QGridLayout(w)
        g.setContentsMargins(12, 10, 12, 10)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)
        self.l_state = QLabel("")
        self.l_state.setWordWrap(True)
        self.l_state.setStyleSheet("color:#b8b8b8")
        g.addWidget(self.l_state, 0, 0, 1, 2)
        self.pre_btns = []
        for i, (name, vals) in enumerate(PRESETS):
            b = QPushButton(name)
            b.setObjectName("rtPre")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Áp mức gợi ý cho các công cụ, sau đó kéo thanh để tăng giảm")
            b.clicked.connect(lambda _=False, n=name, vals=vals: self.apply_level(n, vals))
            g.addWidget(b, 1 + i // 2, i % 2)
            self.pre_btns.append(b)
        return w

    def _tool(self, title, group, note):
        p = self._panel(title, group, expanded=True)
        lab = muted_label(note)
        lab.setWordWrap(True)
        p.add(lab)
        return p

    def _heal(self):
        p = self._tool("Heal", "rt_heal", "Tự tìm và xoá mụn, đốm đỏ nhỏ trên da. Lỗ chân lông và nếp nhăn được giữ lại.")
        self._row(p, "rt_heal", "Cường độ", 0, 100)
        self._row(p, "rt_heal_sens", "Độ nhạy", 0, 100).setToolTip("Cao = xoá cả đốm mờ, thấp = chỉ xoá đốm rõ")
        self._row(p, "rt_heal_size", "Cỡ đốm", 0, 100).setToolTip("Cỡ đốm lớn nhất được coi là mụn (theo bề ngang mặt)")
        self.k_mole = QCheckBox("Giữ nốt ruồi")
        self.k_mole.setToolTip("Đốm đậm, nâu đen, không đỏ được coi là nốt ruồi và để nguyên")
        self.k_mole.toggled.connect(lambda on: self.set_value("rt_mole", bool(on)))
        p.add(self.k_mole)
        return p

    def _dodge(self):
        p = self._tool("Dodge & Burn", "rt_db", "San các mảng sáng tối loang lổ trên da, không làm bệt vân da.")
        self._row(p, "rt_db", "Cường độ", 0, 100)
        self._row(p, "rt_db_size", "Cỡ mảng", 0, 100).setToolTip("Thấp = san vết nhỏ, cao = san cả quầng lớn")
        self._row(p, "rt_color", "Đều màu da", 0, 100).setToolTip("Giảm chỗ đỏ, chỗ vàng lệch với màu da chung của khuôn mặt")
        return p

    def _volumes(self):
        p = self._tool("Portrait Volumes", "rt_vol", "Tăng khối cho khuôn mặt: sáng gò má, sống mũi, trán; tối hõm má, cạnh hàm.")
        self._row(p, "rt_vol", "Cường độ", 0, 100)
        self._row(p, "rt_vol_hi", "Vùng sáng", 0, 100)
        self._row(p, "rt_vol_sh", "Vùng tối", 0, 100)
        return p

    def _teeth(self):
        p = self._tool("Làm trắng răng", "rt_teeth", "AI tìm răng của từng người, chỉ răng: bớt ngả vàng và sáng lên, môi và lợi giữ nguyên.")
        self._row(p, "rt_teeth", "Cường độ", 0, 100).setToolTip("Bớt màu vàng của răng. 30 đến 60 là tự nhiên")
        self._row(p, "rt_teeth_light", "Độ sáng", 0, 100).setToolTip("Răng sáng thêm bao nhiêu khi làm trắng. 0 là chỉ bớt vàng")
        return p

    def _area(self):
        p = self._panel("Vùng da", None, expanded=True)
        self.k_mask = QCheckBox("Hiện vùng được chỉnh (O)")
        self.k_mask.toggled.connect(self._mask_toggled)
        p.add(self.k_mask)
        self.k_body = QCheckBox("Gồm cả tai và cổ")
        self.k_body.toggled.connect(lambda on: self.set_value("rt_body", bool(on)))
        p.add(self.k_body)
        return p

    # ------------------------------------------------------------ thao tác
    def apply_level(self, name, vals):
        items = self._chosen()
        if not items or self.item is None:
            return
        for it in items:
            keep = {k: v for k, v in (it.edit or {}).items() if k == "rt_body"}
            self._write([it], {**keep, **{k: float(v) for k, v in vals.items()}}, drop=RT_KEYS)
        self._load_controls()
        self._commit(items, f"Retouch: {name}")
        self.main.log(f"Retouch “{name}” cho {len(items)} ảnh")

    def reset_selected(self):
        items = self._chosen()
        for it in items:
            self._write([it], {}, drop=RT_KEYS)
        if self.item:
            self._load_controls()
        self._commit(items, "Bỏ retouch")

    def _mask_toggled(self, on):
        self.preview.show_area = bool(on)
        self.request(False)

    def _chosen(self):
        return self.targets() if self.draft is not None else self.main.selected_items() or self.targets()

    def targets(self):
        return ([self.item] if self.item else []) if self.draft is not None else super().targets()

    def draft_now(self):
        """Phần retouch của bản nháp đang chỉnh (công tắc panel tắt = công cụ đó không chạy)."""
        e = dv.effective(self.item.edit or {}) if self.item else self.draft
        return {k: v for k, v in e.items() if k in RT_KEYS}

    def set_draft(self, rt):
        """rt: thiết lập cần đặt thử. Mọi thay đổi khi đó nằm trên bản nháp của ảnh, ảnh thật giữ nguyên. None = thôi."""
        self.draft, self.item = rt, None
        self.w_left.setEnabled(rt is None)          # preset, History, Snapshot là của ảnh thật
        for b in (self.b_sync, self.b_sync_more, self.k_autosync):
            b.setVisible(rt is None)

    def _stand_in(self, it):
        if self.item is not None and self.item.path == it.path:
            return self.item
        self.draft = self.draft_now()               # xem thử ảnh khác: mang theo mức đang đặt
        new = copy.copy(it)
        new.edit = dv.clean(retouch.with_set(copy.deepcopy(it.edit or {}), self.draft))
        new.extra = {k: v for k, v in (it.extra or {}).items() if k not in ("hist", "hist_i", "snaps")}
        return new

    def load_item(self, it):
        if self.draft is not None and it is not None:
            it = self._stand_in(it)
        if it is not self.item:
            self.l_state.setText("Đang tìm khuôn mặt…" if it is not None else "")
        super().load_item(it)

    def _load_controls(self):
        super()._load_controls()
        e = self.item.edit or {}
        for k, key in ((self.k_mole, "rt_mole"), (self.k_body, "rt_body")):
            self._quiet(k, lambda k=k, key=key: k.setChecked(bool(dv.get(e, key))))

    def _before_edit(self, edit):
        return {k: v for k, v in edit.items() if k not in RT_KEYS}

    # ------------------------------------------------------------ dựng ảnh
    def _extra(self, res, base, edit, crop, dragging):
        """Chạy trong luồng nền: đếm mặt / đốm và vẽ vùng da."""
        if dragging and not self.k_mask.isChecked():
            return
        eff = dv.effective(edit)
        m, faces, spots, smiles = retouch.overlay(base, eff)
        m = automask.Regions(self.item.path, edit, compute=False).reshape(m) if self.item else m
        res["rt"] = (faces, spots, bool(dv.get(eff, "rt_heal")), smiles, bool(dv.get(eff, "rt_teeth")))
        if self.k_mask.isChecked():
            m = devlocal.apply_geometry(devlocal.apply_lens(m[..., None].repeat(3, 2), {k: eff[k] for k in ("lens_distort",) if k in eff}), eff)
            res["mask"] = tint_image(apply_crop(m, crop)[..., 0], (255, 40, 40), 120)

    def _rendered(self, gen, res, path):
        if isinstance(res, dict) and "rt" in res and self.item and path == self.item.path:
            faces, spots, on, smiles, white = res["rt"]
            self.l_state.setText("Không thấy khuôn mặt đủ lớn trong ảnh này, retouch sẽ không đổi gì." if not faces and not smiles else
                                 f"{faces} khuôn mặt" + (f" · {spots} đốm được xoá" if on else "") + (f" · {smiles} người thấy răng" if white else ""))
        super()._rendered(gen, res, path)


class RetouchPage(QWidget):
    """Vỏ của tab: RetouchTab chỉ được dựng khi mở lần đầu (app khởi động không chậm thêm)."""

    def __init__(self, main):
        super().__init__()
        self.main, self.tab = main, None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.session = None                   # hàm nhận kết quả khi đang đặt retouch cho lần xuất
        self.bar = QFrame()
        self.bar.setObjectName("rtBar")
        self.bar.setStyleSheet("#rtBar{background:#1f3b57;border-bottom:1px solid #16293c}QLabel{color:#e6eef6}"
                               "QPushButton{padding:6px 14px;border-radius:5px;background:#34506c;border:1px solid #47678a;color:#eef4fa}"
                               "QPushButton:hover{background:#3d5d7d}"
                               "QPushButton#rtOk{background:#2f7dd1;border-color:#4a94e4;font-weight:600}"
                               "QPushButton#rtOk:hover{background:#3a8ae0}")
        h = QHBoxLayout(self.bar)
        h.setContentsMargins(12, 7, 12, 7)
        self.l_bar = QLabel("")
        h.addWidget(self.l_bar, 1)
        self.b_cancel = QPushButton("Huỷ")
        self.b_cancel.clicked.connect(lambda: self.end_session(False))
        self.b_ok = QPushButton("Xác nhận, về tab Export")
        self.b_ok.setObjectName("rtOk")
        self.b_ok.clicked.connect(lambda: self.end_session(True))
        h.addWidget(self.b_cancel)
        h.addWidget(self.b_ok)
        self.bar.hide()
        self.lay.addWidget(self.bar)

    def ensure(self):
        if self.tab is None:
            m = self.main
            self.tab = RetouchTab(m)
            self.tab.base_cache = m.develop_tab.base_cache          # chung ảnh nền với Develop
            self.tab.region = m.develop_tab.region
            self.tab.attach(m.proxy, m.view.selectionModel())
            self.tab.editChanged.connect(lambda items: m.on_edit_changed(items) if self.session is None else None)
            m.develop_tab.editChanged.connect(lambda _i: self.tab.refresh() if self.isVisible() else None)
            self.lay.addWidget(self.tab)
        return self.tab

    # ------------------------------------------------------------ đặt retouch cho lần xuất
    def start_session(self, it, row, n, rt, done):
        """Mở tab với ảnh `it` (dòng `row` của lưới, None = đang bị lọc ẩn) và mức `rt`.
        Xong gọi done(rt mới), huỷ gọi done(None). Ảnh thật không bị sửa."""
        m, t = self.main, self.ensure()
        self.session = done
        t.set_draft(dict(rt))
        self.l_bar.setText(f"<b>Retouch cho {n} ảnh sắp xuất.</b>  Chỉnh ở cột phải, bấm ảnh khác bên dưới để xem thử. "
                           "Ảnh gốc và thiết lập riêng của ảnh không bị đổi.")
        self.bar.show()
        if row is not None:
            m.view.selectionModel().setCurrentIndex(m.proxy.index(row, 0), QItemSelectionModel.NoUpdate)
        m.tabs.setCurrentWidget(self)
        t.load_item(it)

    def end_session(self, ok):
        done, self.session = self.session, None
        if done is None:
            return
        rt = self.tab.draft_now() if ok else None
        self.drop_session()
        done(rt)

    def drop_session(self):
        self.session = None
        self.bar.hide()
        if self.tab is not None and self.tab.draft is not None:
            self.tab.set_draft(None)
            if self.main.in_retouch():
                self.tab.load_item(self.main.current_item())
