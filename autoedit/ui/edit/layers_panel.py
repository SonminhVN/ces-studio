"""Panel Layers: cây lớp, ảnh thu nhỏ, chế độ hoà trộn, hàng nút dưới."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QGridLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QMenu, QStyledItemDelegate, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QTreeWidgetItemIterator, QVBoxLayout, QWidget)

from autoedit.design import compose as cp
from autoedit.design import filters as flt
from autoedit.ui.common import theme
from autoedit.ui.edit.controls import IconButton, PanelHead, spin
from autoedit.ui.edit.qtdraw import checker_pixmap, qcolor, rgba_to_qimage

LABEL_COLORS = {  # màu nhãn lớp (như Photoshop): key -> (tên, rgb)
    "red": ("Đỏ", (120, 45, 45)), "orange": ("Cam", (130, 80, 35)), "yellow": ("Vàng", (125, 115, 40)),
    "green": ("Xanh lá", (50, 105, 55)), "blue": ("Xanh dương", (45, 80, 130)), "violet": ("Tím", (95, 60, 125)),
    "gray": ("Xám", (85, 85, 85)),
}
MARKS = Qt.UserRole + 1          # cột mắt: lớp có đang hiện; cột mask: các biểu tượng nhỏ (fx, khoá...)
_THUMBS = {}


def layer_thumb(L, photo=None, size=30):
    key = (L.id, L.version, id(L.src), L.kind, id(photo) if L.kind == "photo" else 0, tuple(L.fill_color or ()))
    ic = _THUMBS.get(key)
    if ic is None:
        ic = _layer_thumb(L, photo, size)
        if len(_THUMBS) > 400:
            _THUMBS.clear()
        _THUMBS[key] = ic
    return ic


def _plain_icon(pm):
    """Icon giữ nguyên màu khi dòng được chọn (Qt mặc định phủ màu lên)."""
    ic = QIcon(pm)
    ic.addPixmap(pm, QIcon.Selected)
    return ic


def _layer_thumb(L, photo=None, size=30):
    pm = QPixmap(size, size)
    pm.fill(QColor("#2a2a2a"))
    p = QPainter(pm)
    if L.is_group:
        p.setPen(QColor("#c9a54a"))
        p.setBrush(QColor("#c9a54a"))
        p.drawRect(4, 9, size - 8, size - 15)
        p.drawRect(4, 6, 10, 5)
    else:
        img = None
        if L.kind == "photo" and photo is not None:
            img = (np.clip(photo, 0, 1) * 255).astype(np.uint8)
            img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
        elif L.kind == "adjust":
            theme.icon("adjust", size - 8, "#e6e6e6").paint(p, 4, 4, size - 8, size - 8)
        elif L.kind == "fill":
            c = L.fill_color or (128, 128, 128)
            p.fillRect(3, 3, size - 6, size - 6, qcolor(c))
        elif L.src is not None:
            img = L.src
        if img is not None and img.size:
            h, w = img.shape[:2]
            s = (size - 4) / max(w, h)
            sm = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
            q = rgba_to_qimage(sm)
            x, y = (size - q.width()) // 2, (size - q.height()) // 2
            p.fillRect(x, y, q.width(), q.height(), QBrush(checker_pixmap(3)))
            p.drawImage(x, y, q)
        if L.kind == "text":
            p.setPen(QColor("#ffffff"))
            f = QFont()
            f.setBold(True)
            f.setPixelSize(16)
            p.setFont(f)
            p.fillRect(0, 0, size, size, QColor(40, 40, 40, 170))
            p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "T")
    p.setPen(QColor("#111"))
    p.setBrush(Qt.NoBrush)
    p.drawRect(0, 0, size - 1, size - 1)
    p.end()
    return _plain_icon(pm)


def mask_thumb(m, size=30):
    img = m["img"]
    h, w = img.shape[:2]
    s = (size - 4) / max(w, h, 1)
    sm = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    pm = QPixmap(size, size)
    pm.fill(QColor(m.get("default", 0), m.get("default", 0), m.get("default", 0)))
    p = QPainter(pm)
    q = QImage(np.ascontiguousarray(sm).data, sm.shape[1], sm.shape[0], sm.shape[1], QImage.Format_Grayscale8).copy()
    p.drawImage((size - q.width()) // 2, (size - q.height()) // 2, q)
    p.setPen(QColor("#111"))
    p.drawRect(0, 0, size - 1, size - 1)
    p.end()
    return _plain_icon(pm)


class _RowDelegate(QStyledItemDelegate):
    """Cột mắt và cột mask: nền theo stylesheet, biểu tượng vẽ thêm lên trên."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        r, v = option.rect, index.data(MARKS)
        if index.column() == 0:
            if v:
                theme.icon("eye", 16, "#d0d0d0").paint(p, r.left() + 5, r.center().y() - 7, 16, 16)
        else:
            for i, k in enumerate(reversed(v or ())):
                theme.icon(k, 14, "#c4c4c4").paint(p, r.right() - 17 - 17 * i, r.center().y() - 6, 14, 14)


class _Tree(QTreeWidget):
    dropped = Signal()
    grab_click = None                      # hàm(item, cột, x, phím bổ trợ) -> True: đã xử lý, không đổi lớp đang chọn

    def mousePressEvent(self, e):
        q = e.position().toPoint()
        it = self.itemAt(q)
        if it is not None and e.button() == Qt.LeftButton and self.grab_click(it, self.columnAt(q.x()), q.x(), e.modifiers()):
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        q = e.position().toPoint()
        it = self.itemAt(q)
        if it is not None and self.grab_click(it, self.columnAt(q.x()), q.x(), e.modifiers()):
            return
        super().mouseDoubleClickEvent(e)

    def dropEvent(self, e):
        super().dropEvent(e)
        self.dropped.emit()


class LayersPanel(QWidget):
    selected = Signal(int)
    visibility = Signal(int, bool)
    reordered = Signal(list)           # [(id, parent_id hoặc 0)] theo thứ tự trên -> dưới
    prop = Signal(str, object)         # blend / opacity / fill / locked
    request = Signal(str)              # new / group / delete / mask / fx / dup / ...
    renamed = Signal(int, str)
    maskClicked = Signal(int, bool)    # id, có đang chọn mask
    picked = Signal(list, int)         # nhiều lớp: [id...], lớp hiện hành
    thumbCtrl = Signal(int, int)       # Ctrl+bấm thumbnail: chọn theo pixel lớp (0 mới, 1 thêm, 2 bớt, 3 giao)
    maskCtrl = Signal(int)             # Ctrl+bấm ô mask: chọn theo mask
    solo = Signal(int)                 # Alt+bấm mắt: chỉ hiện một lớp
    adjustNew = Signal(str)            # lớp chỉnh màu mới
    opened = Signal(int, bool)         # mở / thu một nhóm
    menuAt = Signal(object)            # QPoint toàn cục: module dựng menu chuột phải cho lớp

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(PanelHead("Layers"))
        top = QGridLayout()
        top.setContentsMargins(6, 6, 6, 4)
        self.c_blend = QComboBox()
        for b in cp.BLENDS:
            if b is None:
                self.c_blend.insertSeparator(self.c_blend.count())
            else:
                self.c_blend.addItem(cp.BLEND_LABELS[b], b)
        self.c_blend.currentIndexChanged.connect(lambda *_: self._emit("blend", self.c_blend.currentData()))
        self.s_op = spin(0, 100, 100, " %", w=70)
        self.s_op.valueChanged.connect(lambda v: self._emit("opacity", v / 100))
        self.s_fill = spin(0, 100, 100, " %", w=70)
        self.s_fill.valueChanged.connect(lambda v: self._emit("fill", v / 100))
        self.k_alpha = IconButton("alpha", "Khoá điểm trong suốt: cọ chỉ tô lên phần đã có hình (phím /)", size=15, check=True)
        self.k_lock = IconButton("lock", "Khoá hẳn lớp (Ctrl+/)", size=15, check=True)
        lk = QHBoxLayout()
        lk.setSpacing(2)
        lk.addWidget(QLabel("Khoá:"))
        lk.addSpacing(4)
        for b, k in ((self.k_alpha, "lock_alpha"), (self.k_lock, "locked")):
            b.toggled.connect(lambda on, k=k: self._emit(k, on))
            lk.addWidget(b)
        lk.addStretch(1)
        top.addWidget(self.c_blend, 0, 0)
        top.setHorizontalSpacing(8)
        top.setVerticalSpacing(5)
        top.addWidget(QLabel("Opacity:"), 0, 1)
        top.addWidget(self.s_op, 0, 2)
        top.addLayout(lk, 1, 0)
        top.addWidget(QLabel("Fill:"), 1, 1)
        top.addWidget(self.s_fill, 1, 2)
        v.addLayout(top)
        self.tree = _Tree()
        self.tree.grab_click = self._grab_click
        self._items, self._shape, self._sigs = {}, None, {}
        self.marks = _RowDelegate(self.tree)
        for c in (0, 2):
            self.tree.setItemDelegateForColumn(c, self.marks)
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(3)
        self.tree.setIconSize(QSize(30, 30))
        self.tree.setIndentation(12)
        self.tree.setTreePosition(1)           # mũi tên mở nhóm nằm cạnh tên, cột mắt luôn thẳng hàng
        self.tree.setColumnWidth(0, 26)
        self.tree.setColumnWidth(2, 6)
        self.tree.header().setMinimumSectionSize(4)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemDoubleClicked.connect(self._dbl)
        self.tree.itemSelectionChanged.connect(self._sel_changed)
        self.tree.dropped.connect(self._dropped)
        self.tree.itemExpanded.connect(lambda it: self._opened(it, True))
        self.tree.itemCollapsed.connect(lambda it: self._opened(it, False))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        v.addWidget(self.tree, 1)
        bot = QHBoxLayout()
        bot.setContentsMargins(6, 4, 6, 5)
        bot.addStretch(1)
        self.foot = {}
        for ic, act, tip in (("fx", "fx", "Layer Style (hiệu ứng)"), ("add_mask", "mask", "Thêm layer mask (Alt: mask ẩn hết)"),
                             ("adjust", "adjust", "Lớp chỉnh màu mới: chỉnh màu các lớp bên dưới, sửa lại lúc nào cũng được"),
                             ("folder", "group", "Nhóm mới (Ctrl+G)"), ("new_layer", "new", "Lớp mới (Ctrl+Shift+N)"),
                             ("dup", "dup", "Nhân bản lớp (Ctrl+J)"), ("trash", "delete", "Xoá lớp")):
            b = self.foot[act] = IconButton(ic, tip, None if act == "adjust" else lambda a=act: self.request.emit(a), size=17,
                                            box=(32, 25))
            bot.addWidget(b)
        bot.addStretch(1)
        m = QMenu(self)
        for k in flt.ADJUST_LAYERS:
            if k is None:
                m.addSeparator()
            else:
                m.addAction(flt.ADJUSTMENTS[k][0]).triggered.connect(lambda _=False, k=k: self.adjustNew.emit(k))
        self.foot["adjust"].setMenu(m)
        self.foot["adjust"].setPopupMode(QToolButton.InstantPopup)
        v.addLayout(bot)
        self._loading = False
        self.mask_mode = False

    def _emit(self, k, v):
        if not self._loading:
            self.prop.emit(k, v)

    def refresh(self, doc, active, photo=None, mask_mode=False, picks=()):
        self._loading = True
        self.mask_mode = mask_mode
        shape = tuple(L.id for L, _ in doc.walk()), tuple(L.id for L, _ in doc.walk() if L.is_group), \
            tuple((L.id, c.id) for L, _ in doc.walk() if L.is_group for c in L.children)
        if shape != self._shape:                         # đổi cấu trúc: dựng lại cây; không thì chỉ cập nhật tại chỗ
            self._shape = shape
            self.tree.clear()
            self._items, self._sigs = {}, {}

            def add(L, parent):
                it = self._items[L.id] = QTreeWidgetItem()
                it.setData(0, Qt.UserRole, L.id)
                fl = Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled
                it.setFlags(fl | Qt.ItemIsDropEnabled if L.is_group else fl)
                (parent.addChild(it) if parent is not None else self.tree.addTopLevelItem(it))
                for c in L.children or ():
                    add(c, it)
            for L in doc.layers:
                add(L, None)
        for L, _ in doc.walk():
            self._fill_row(self._items[L.id], L, photo)
        w = 6 + max((34 if L.mask is not None else 0) + 17 * len(self._badges(L)) for L, _ in doc.walk()) if doc.layers else 6
        if self.tree.columnWidth(2) != w:
            self.tree.setColumnWidth(2, w)
        cur = self._items.get(active)
        want = {i for i in ({active} | set(picks)) if i in self._items}
        if {it.data(0, Qt.UserRole) for it in self.tree.selectedItems()} != want or self.tree.currentItem() is not cur:
            if cur is not None:
                self.tree.setCurrentItem(cur)
            for i, it in self._items.items():
                if it.isSelected() != (i in want):
                    it.setSelected(i in want)
        self._loading = False

    def clear(self):
        self.tree.clear()
        self._items, self._shape, self._sigs = {}, None, {}

    @staticmethod
    def _badges(L):
        return [k for k, on in (("fx", L.effects), ("adjust", cp.color_adj_active(L.color_adj)),
                                ("blend_if", cp.blend_if_active(L.blend_if)), ("alpha", L.lock_alpha and not L.locked),
                                ("lock", L.locked)) if on]

    def _fill_row(self, it, L, photo):
        """Cập nhật một dòng, chỉ khi có gì đổi so với lần trước."""
        thumb, marks = layer_thumb(L, photo), self._badges(L)
        mk = (L.mask["img"], L.mask.get("default", 0)) if L.mask is not None else (None, 0)
        sig = (L.visible, L.label, L.clip, L.name, marks, L.blend, L.opacity, L.note, id(thumb), mk[1])
        old = self._sigs.get(L.id)
        if old is None or old[0] != sig or old[1] is not mk[0]:
            self._sigs[L.id] = (sig, mk[0], thumb)
            it.setData(0, MARKS, L.visible)
            lab = LABEL_COLORS.get(L.label)
            it.setBackground(0, QColor(*lab[1]) if lab else QBrush())
            it.setIcon(1, thumb)
            it.setText(1, ("↳ " if L.clip else "") + L.name)
            it.setData(2, MARKS, marks)
            if old is None or old[1] is not mk[0] or old[0][-1] != mk[1]:
                it.setIcon(2, mask_thumb(L.mask) if L.mask is not None else QIcon())
            tip = cp.BLEND_LABELS.get(L.blend, L.blend) + f" · {round(L.opacity * 100)}%"
            it.setToolTip(1, tip + ("\n" + L.note if L.note else ""))
            it.setForeground(1, QColor("#e0e0e0" if L.visible else "#888"))
        if L.is_group and it.isExpanded() != L.open:
            it.setExpanded(L.open)

    def set_props(self, L):
        self._loading = True
        if L is None:
            self.setEnabled(True)
        else:
            if L.is_group and self.c_blend.findData("pass") < 0:
                self.c_blend.insertItem(0, cp.BLEND_LABELS["pass"], "pass")
            i = self.c_blend.findData(L.blend)
            self.c_blend.setCurrentIndex(max(0, i))
            self.s_op.setValue(round(L.opacity * 100))
            self.s_fill.setValue(round(L.fill * 100))
            self.k_lock.setChecked(L.locked)
            self.k_alpha.setChecked(L.lock_alpha)
        self._loading = False

    def _grab_click(self, it, col, x, md):
        """Bấm vào mắt / Ctrl+bấm ô ảnh, ô mask: làm việc đó mà không đổi lớp đang chọn."""
        lid = it.data(0, Qt.UserRole)
        if col == 0:
            if md & Qt.AltModifier:
                self.solo.emit(lid)
            else:
                self.visibility.emit(lid, not it.data(0, MARKS))
            return True
        if md & Qt.ControlModifier:
            if col == 2 and not it.icon(2).isNull():
                self.maskCtrl.emit(lid)
                return True
            if col == 1 and 0 <= x - self.tree.visualRect(self.tree.indexFromItem(it, 1)).left() < 34:
                sh, al = bool(md & Qt.ShiftModifier), bool(md & Qt.AltModifier)
                self.thumbCtrl.emit(lid, 3 if sh and al else 1 if sh else 2 if al else 0)
                return True
        return False

    def _clicked(self, it, col):
        lid = it.data(0, Qt.UserRole)
        md = QApplication.keyboardModifiers()
        if col == 2 and not it.icon(2).isNull():
            if md & Qt.ShiftModifier:
                self.selected.emit(lid)
                self.request.emit("mask_toggle")
            else:
                self.maskClicked.emit(lid, True)
        elif col == 1 and self.mask_mode and not md:
            self.maskClicked.emit(lid, False)

    def _dbl(self, it, col):
        if col == 1:
            name, ok = QInputDialog.getText(self, "Đổi tên lớp", "Tên:", text=it.text(1).lstrip("↳ "))
            if ok and name.strip():
                self.renamed.emit(it.data(0, Qt.UserRole), name.strip())
        elif col == 2:
            self.request.emit("fx")

    def _opened(self, it, on):
        if not self._loading:
            self.opened.emit(it.data(0, Qt.UserRole), on)

    def _sel_changed(self):
        if self._loading:
            return
        ids = [it.data(0, Qt.UserRole) for it in self.tree.selectedItems()]
        cur = self.tree.currentItem()
        c = cur.data(0, Qt.UserRole) if cur is not None else None
        if len(ids) > 1:
            self.picked.emit(ids, c if c in ids else ids[0])
        elif ids:
            self.selected.emit(ids[0])

    def _dropped(self):
        self._shape = None                               # cây đã bị kéo đổi: dựng lại theo tài liệu
        order = []
        it = QTreeWidgetItemIterator(self.tree)
        while it.value():
            item = it.value()
            par = item.parent()
            order.append((item.data(0, Qt.UserRole), par.data(0, Qt.UserRole) if par else 0))
            it += 1
        self.reordered.emit(order)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is not None and not it.isSelected():
            self.tree.setCurrentItem(it)
        self.menuAt.emit(self.tree.viewport().mapToGlobal(pos))


__all__ = ["LABEL_COLORS", "layer_thumb", "mask_thumb", "LayersPanel"]
