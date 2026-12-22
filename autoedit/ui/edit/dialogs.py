"""Các hộp thoại của tab Edit: Fill, Stroke, Image / Canvas Size, Trim, nhập PSD, bảng phím tắt, tìm lệnh."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QBrush, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QKeySequenceEdit, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QRadioButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from autoedit.design import compose as cp
from autoedit.ui.edit.controls import ColorButton, PS_CSS, spin
from autoedit.ui.edit.qtdraw import checker_pixmap, premul_to_qimage, rgba_to_qimage


class _Dialog(QDialog):
    """Hộp thoại dạng bảng, giao diện tối, có nút OK / Huỷ."""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.f = QFormLayout(self)
        self.f.setHorizontalSpacing(12)
        self.setMinimumWidth(320)

    def buttons(self):
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.f.addRow(bb)
        return bb


def blend_combo(cur="normal"):
    c = QComboBox()
    for b in cp.BLENDS:
        if b is None:
            c.insertSeparator(c.count())
        else:
            c.addItem(cp.BLEND_LABELS[b], b)
    c.setCurrentIndex(max(0, c.findData(cur)))
    return c


def pattern_combo(extra=None):
    """Ô chọn hoạ tiết: có sẵn + của người dùng (extra: tên -> png base64)."""
    c = QComboBox()
    c.setIconSize(QSize(28, 28))
    for n, png in [(n, None) for n in cp.PATTERNS] + list((extra or {}).items()):
        k = 0.6
        if png:
            h, w = cp.pattern_tile({"pattern": n, "png": png}).shape[:2]
            k = 28 / max(h, w)
        t = cp.pattern_image({"pattern": n, "png": png}, 28, 28, k)
        c.addItem(QIcon(QPixmap.fromImage(premul_to_qimage(t + (1 - t[..., 3:4]) * np.float32(0.85)))), n, n)
    return c


class FillDialog(_Dialog):
    WHAT = (("fg", "Màu chính"), ("bg", "Màu nền"), ("color", "Màu khác..."), ("content", "Content-Aware (tự lấp theo xung quanh)"),
            ("pattern", "Hoạ tiết"), ("history", "History (trạng thái cũ)"), ("black", "Đen"), ("gray", "50% xám"), ("white", "Trắng"))

    def __init__(self, fg, bg, patterns, has_sel, parent=None):
        super().__init__("Fill", parent)
        self.colors = {"fg": fg, "bg": bg, "black": (0, 0, 0), "white": (255, 255, 255), "gray": (128, 128, 128)}
        self.what = QComboBox()
        for k, n in self.WHAT:
            if k != "content" or has_sel:
                self.what.addItem(n, k)
        self.color = ColorButton(fg, (60, 22))
        self.pat = pattern_combo(patterns)
        self.scale = spin(1, 1000, 100, " %", w=80)
        self.mode, self.op = blend_combo(), spin(1, 100, 100, " %", w=80)
        self.keep = QCheckBox("Giữ phần trong suốt")
        self.f.addRow("Tô bằng", self.what)
        for lab, w in (("Màu", self.color), ("Hoạ tiết", self.pat), ("Tỉ lệ hoạ tiết", self.scale), ("Chế độ", self.mode),
                       ("Opacity", self.op)):
            self.f.addRow(lab, w)
        self.f.addRow(self.keep)
        self.what.currentIndexChanged.connect(self._sync)
        self.buttons()
        self._sync()

    def _sync(self):
        k = self.what.currentData()
        for w, on in ((self.color, k == "color"), (self.pat, k == "pattern"), (self.scale, k == "pattern"),
                      (self.mode, k != "content"), (self.op, k != "content")):
            self.f.setRowVisible(w, on)
        self.keep.setVisible(k != "content")
        self.adjustSize()

    def values(self):
        k = self.what.currentData()
        return {"what": k, "color": self.colors.get(k, self.color.color), "pattern": self.pat.currentData(), "scale": self.scale.value(),
                "mode": self.mode.currentData(), "op": self.op.value() / 100.0, "keep": self.keep.isChecked()}


class StrokeDialog(_Dialog):
    def __init__(self, fg, parent=None):
        super().__init__("Stroke", parent)
        self.w, self.color = spin(1, 500, 4, " px", w=80), ColorButton(fg, (60, 22))
        self.pos = QComboBox()
        for k, n in (("outside", "Bên ngoài"), ("center", "Ở giữa"), ("inside", "Bên trong")):
            self.pos.addItem(n, k)
        self.mode, self.op = blend_combo(), spin(1, 100, 100, " %", w=80)
        self.keep = QCheckBox("Giữ phần trong suốt")
        for lab, w in (("Độ dày", self.w), ("Màu", self.color), ("Vị trí", self.pos), ("Chế độ", self.mode), ("Opacity", self.op)):
            self.f.addRow(lab, w)
        self.f.addRow(self.keep)
        self.buttons()

    def values(self):
        return {"width": self.w.value(), "color": self.color.color, "pos": self.pos.currentData(), "mode": self.mode.currentData(),
                "op": self.op.value() / 100.0, "keep": self.keep.isChecked()}


class ImageSizeDialog(_Dialog):
    """Đổi cỡ cả tài liệu (px hoặc %), giữ tỉ lệ."""

    def __init__(self, w, h, parent=None):
        super().__init__("Image Size", parent)
        self.w0, self.h0 = w, h
        self.f.addRow(QLabel(f"Hiện tại: {w} × {h} px"))
        self.pre = QComboBox()
        self.pre.addItem("Tự nhập", None)
        for n, v in (("50%", 0.5), ("25%", 0.25), ("200%", 2.0), ("Cạnh dài 4096 px", 4096), ("Cạnh dài 2048 px (Facebook)", 2048),
                     ("Cạnh dài 1350 px (Instagram)", 1350), ("Cạnh dài 1080 px", 1080)):
            self.pre.addItem(n, v)
        self.sw, self.sh = spin(1, 30000, w, " px", w=100), spin(1, 30000, h, " px", w=100)
        self.lock = QCheckBox("Giữ tỉ lệ")
        self.lock.setChecked(True)
        self.fx = QCheckBox("Co giãn cả hiệu ứng lớp (viền, bóng...)")
        self.fx.setChecked(True)
        for lab, q in (("Mẫu", self.pre), ("Rộng", self.sw), ("Cao", self.sh)):
            self.f.addRow(lab, q)
        self.f.addRow(self.lock)
        self.f.addRow(self.fx)
        self.pre.activated.connect(self._preset)
        self.sw.valueChanged.connect(lambda v: self._other(self.sh, v * self.h0 / self.w0))
        self.sh.valueChanged.connect(lambda v: self._other(self.sw, v * self.w0 / self.h0))
        self.buttons()

    def _other(self, s, v):
        if self.lock.isChecked():
            s.blockSignals(True)
            s.setValue(max(1, round(v)))
            s.blockSignals(False)

    def _preset(self):
        v = self.pre.currentData()
        if v is not None:
            self.lock.setChecked(True)
            self.sw.setValue(max(1, round(self.w0 * (v if v < 10 else v / max(self.w0, self.h0)))))


class TrimDialog(_Dialog):
    def __init__(self, parent=None):
        super().__init__("Trim", parent)
        self.by = QComboBox()
        for k, n in (("alpha", "Phần trong suốt"), ("tl", "Màu của góc trên trái"), ("br", "Màu của góc dưới phải")):
            self.by.addItem(n, k)
        self.f.addRow("Cắt bỏ", self.by)
        row = QHBoxLayout()
        self.side = {}
        for k, n in (("t", "Trên"), ("l", "Trái"), ("b", "Dưới"), ("r", "Phải")):
            self.side[k] = QCheckBox(n)
            self.side[k].setChecked(True)
            row.addWidget(self.side[k])
        self.f.addRow("Ở phía", row)
        self.buttons()


# ====================================================================== phím tắt / tìm lệnh
def _plain(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower().replace("đ", "d"))
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


class CommandSearch(QDialog):
    """Gõ vài chữ để tìm lệnh trong mọi menu, Enter để chạy (có dấu hay không dấu đều được)."""

    def __init__(self, actions, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tìm lệnh")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.resize(520, 420)
        v = QVBoxLayout(self)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Vd: xoá nền, curves, mở rộng, làm nét…")
        self.lst = QListWidget()
        v.addWidget(self.edit)
        v.addWidget(self.lst, 1)
        self.acts = [(a, _plain(a.property("path"))) for a in actions if a.property("path") and a.isEnabled()]
        self.chosen = None
        self.edit.textChanged.connect(self._find)
        self.edit.returnPressed.connect(self._run)
        self.lst.itemActivated.connect(lambda *_: self._run())
        self.lst.itemClicked.connect(lambda *_: self._run())
        self.edit.installEventFilter(self)
        self._find("")

    def _find(self, t):
        ws = _plain(t).split()
        self.lst.clear()
        hit = [(a, p) for a, p in self.acts if all(w in p for w in ws)]
        if ws:
            hit.sort(key=lambda q: (not q[1].rsplit(" › ", 1)[-1].startswith(ws[0]), len(q[1])))
        for a, _p in hit[:60]:
            sc = a.shortcut().toString(QKeySequence.NativeText)
            it = QListWidgetItem(a.property("path") + (f"      {sc}" if sc else ""))
            it.setData(Qt.UserRole, a)
            self.lst.addItem(it)
        self.lst.setCurrentRow(0)

    def eventFilter(self, _o, e):
        if e.type() == e.Type.KeyPress and e.key() in (Qt.Key_Up, Qt.Key_Down):
            n = self.lst.count()
            if n:
                self.lst.setCurrentRow((self.lst.currentRow() + (1 if e.key() == Qt.Key_Down else -1)) % n)
            return True
        return False

    def _run(self):
        it = self.lst.currentItem()
        if it is not None:
            self.chosen = it.data(Qt.UserRole)
            self.accept()


class ShortcutsDialog(QDialog):
    """Xem và đổi phím tắt của tab Edit. result: {đường dẫn lệnh: [phím, ...]} chỉ gồm những lệnh khác mặc định."""

    def __init__(self, actions, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bảng phím tắt")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS + "#psRoot QTreeWidget::item { height:22px; }")
        self.resize(680, 620)
        self.acts = [a for a in actions if a.property("path")]
        self.keys = {a.property("path"): [s.toString() for s in a.shortcuts()] for a in self.acts}
        self.base = {a.property("path"): list(a.property("keys0") or []) for a in self.acts}
        v = QVBoxLayout(self)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Tìm lệnh hoặc phím (vd: ctrl+j)")
        self.find.textChanged.connect(self._filter)
        v.addWidget(self.find)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Lệnh", "Phím tắt"])
        self.tree.setColumnWidth(0, 430)
        v.addWidget(self.tree, 1)
        tops = {}
        for p in self.keys:
            g, _sep, n = p.partition(" › ")
            if g not in tops:
                tops[g] = QTreeWidgetItem([g])
                self.tree.addTopLevelItem(tops[g])
            it = QTreeWidgetItem([n, ""])
            it.setData(0, Qt.UserRole, p)
            tops[g].addChild(it)
            self._show(it)
        self.tree.expandAll()
        self.tree.currentItemChanged.connect(lambda *_: self._pick())
        row = QHBoxLayout()
        self.ed = QKeySequenceEdit()
        self.ed.setMaximumSequenceLength(1)
        row.addWidget(QLabel("Phím mới:"))
        row.addWidget(self.ed, 1)
        for n, fn in (("Gán", self._assign), ("Bỏ phím", self._clear), ("Mặc định", self._default), ("Tất cả về mặc định", self._all_default)):
            b = QPushButton(n)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        self.note = QLabel("Chọn một lệnh, bấm vào ô Phím mới rồi nhấn tổ hợp phím, sau đó bấm Gán.")
        self.note.setObjectName("dim")
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        for b in bb.buttons():
            b.setAutoDefault(False)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            t = self.tree.topLevelItem(i)
            for j in range(t.childCount()):
                yield t, t.child(j)

    def _show(self, it):
        p = it.data(0, Qt.UserRole)
        it.setText(1, "   ".join(QKeySequence(k).toString(QKeySequence.NativeText) for k in self.keys[p]))
        f = it.font(1)
        f.setBold(self.keys[p] != self.base[p])
        it.setFont(1, f)

    def _filter(self, t):
        ws = _plain(t).split()
        seen = {}
        for top, it in self._items():
            s = _plain(top.text(0) + " " + it.text(0) + " " + it.text(1))
            on = all(w in s for w in ws)
            it.setHidden(not on)
            seen[id(top)] = seen.get(id(top), False) or on
        for i in range(self.tree.topLevelItemCount()):
            t = self.tree.topLevelItem(i)
            t.setHidden(not seen.get(id(t), False))

    def _pick(self):
        self.ed.clear()

    def _cur(self):
        it = self.tree.currentItem()
        return it if it is not None and it.data(0, Qt.UserRole) else None

    def _assign(self):
        it, k = self._cur(), self.ed.keySequence().toString()
        if it is None or not k:
            return
        p = it.data(0, Qt.UserRole)
        for _t, o in self._items():                      # phím đang thuộc lệnh khác: hỏi rồi chuyển
            q = o.data(0, Qt.UserRole)
            if q != p and k in self.keys[q]:
                if QMessageBox.question(self, "Phím tắt", f"{k} đang dùng cho “{q}”. Chuyển sang “{p}”?") != QMessageBox.Yes:
                    return
                self.keys[q] = [x for x in self.keys[q] if x != k]
                self._show(o)
        self.keys[p] = [k]
        self._show(it)

    def _clear(self):
        it = self._cur()
        if it is not None:
            self.keys[it.data(0, Qt.UserRole)] = []
            self._show(it)

    def _default(self):
        it = self._cur()
        if it is not None:
            self.keys[it.data(0, Qt.UserRole)] = list(self.base[it.data(0, Qt.UserRole)])
            self._show(it)

    def _all_default(self):
        self.keys = {k: list(v) for k, v in self.base.items()}
        for _t, it in self._items():
            self._show(it)

    def result_keys(self):
        return {p: v for p, v in self.keys.items() if v != self.base[p]}


class PsdImportDialog(QDialog):
    """Xem cây layer của PSD, chọn lớp và cách đưa vào ảnh."""

    def __init__(self, info, path, n_selected=1, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nhập file Photoshop — " + path.split("/")[-1].split("\\")[-1])
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.info = info
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.prev = QLabel()
        self.prev.setFixedSize(320, 240)
        self.prev.setAlignment(Qt.AlignCenter)
        self.prev.setStyleSheet("background:#222;")
        m = info.get("merged")
        if m is not None:
            q = rgba_to_qimage(m)
            pm = QPixmap(q.size())
            pm.fill(Qt.transparent)
            pp = QPainter(pm)
            pp.fillRect(pm.rect(), QBrush(checker_pixmap(8)))
            pp.drawImage(0, 0, q)
            pp.end()
            self.prev.setPixmap(pm.scaled(320, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.prev.setText("(file không lưu ảnh gộp)")
        left.addWidget(self.prev)
        left.addWidget(QLabel(f"{info['width']} × {info['height']} px · {info['mode'].upper()} {info['depth']}-bit"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Lớp", "Loại"])
        self.tree.setColumnWidth(0, 220)
        kinds = {"pixel": "pixel", "text": "chữ", "fill": "màu/hình", "smart": "smart object", "group": "nhóm",
                 "adjustment": "chỉnh màu", "empty": "rỗng"}
        self.items = []
        idmap = {}

        def add(L, parent):
            it = QTreeWidgetItem([L.get("name") or "(không tên)", kinds.get(L.get("kind"), L.get("kind"))])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked if L.get("visible", True) else Qt.Unchecked)
            (parent.addChild(it) if parent else self.tree.addTopLevelItem(it))
            idmap[id(it)] = L
            self.items.append((it, L))
            for c in L.get("children", []) or []:
                add(c, it)
            it.setExpanded(True)
        for L in info.get("layers", []):
            add(L, None)
        left.addWidget(self.tree, 1)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        g = QGroupBox("Cách đưa vào")
        gl = QVBoxLayout(g)
        self.r_add = QRadioButton("Thêm các lớp đã chọn vào ảnh (giữ nguyên lớp, sửa được)")
        self.r_frame = QRadioButton("Dùng làm khung / mẫu thiết kế: canvas theo cỡ PSD, ảnh đặt vào chỗ ảnh")
        self.r_merged = QRadioButton("Gộp cả file thành 1 lớp (giống hệt Photoshop, kể cả mọi hiệu ứng)")
        for r in (self.r_add, self.r_frame, self.r_merged):
            gl.addWidget(r)
        self.r_add.setChecked(True)
        right.addWidget(g)
        g2 = QGroupBox("Khi thêm lớp vào ảnh")
        f2 = QFormLayout(g2)
        self.c_fit = QComboBox()
        for v, n in (("cover", "Co giãn phủ kín ảnh (giữ tỉ lệ)"), ("contain", "Co giãn vừa trong ảnh (giữ tỉ lệ)"),
                     ("stretch", "Kéo giãn đúng khung ảnh"), ("width", "Theo chiều ngang ảnh"),
                     ("none", "Giữ nguyên cỡ pixel")):
            self.c_fit.addItem(n, v)
        f2.addRow("Cỡ mẫu", self.c_fit)
        right.addWidget(g2)
        g3 = QGroupBox("Khi dùng làm khung")
        f3 = QFormLayout(g3)
        self.c_slot = QComboBox()
        self.c_slot.addItem("Toàn bộ canvas (ảnh nằm dưới cùng)", None)
        for it, L in self.items:
            if L.get("kind") not in ("group", "adjustment"):
                self.c_slot.addItem("Lớp: " + (L.get("name") or "?"), id(L))
        hint = None
        for it, L in self.items:
            n = (L.get("name") or "").lower()
            if L.get("kind") not in ("group", "adjustment") and any(h in n for h in cp.PHOTO_HINTS):
                hint = id(L)
                break
        if hint is not None:
            self.c_slot.setCurrentIndex(max(0, self.c_slot.findData(hint)))
        self.c_slotfit = QComboBox()
        self.c_slotfit.addItem("Phủ kín khung (cắt phần thừa)", "cover")
        self.c_slotfit.addItem("Vừa trong khung", "contain")
        f3.addRow("Ảnh đặt vào", self.c_slot)
        f3.addRow("Cách đặt", self.c_slotfit)
        note = QLabel("Mẹo: đặt tên lớp giữ chỗ trong PSD là “ẢNH” / “PHOTO”, phần mềm tự nhận ra.")
        note.setWordWrap(True)
        note.setObjectName("dim")
        f3.addRow(note)
        right.addWidget(g3)
        self.k_all = QCheckBox(f"Áp cho tất cả {n_selected} ảnh đang chọn")
        self.k_all.setVisible(n_selected > 1)
        right.addWidget(self.k_all)
        self.k_text = QCheckBox("Giữ lớp chữ sửa được (nội dung, font, cỡ, màu)")
        self.k_text.setChecked(True)
        right.addWidget(self.k_text)
        right.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Nhập")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        lay.addLayout(right, 1)
        self.resize(900, 560)

    def selected_tree(self):
        """Cây layer PSD chỉ gồm các lớp được tích (nhóm giữ lại nếu có con được tích)."""
        checked = {id(L) for it, L in self.items if it.checkState(0) == Qt.Checked}

        def filt(lst):
            out = []
            for L in lst:
                if L.get("kind") == "group":
                    ch = filt(L.get("children", []))
                    if ch and id(L) in checked or ch:
                        out.append(dict(L, children=ch))
                elif id(L) in checked:
                    out.append(dict(L, visible=True))
            return out
        return filt(self.info.get("layers", []))

    def options(self):
        mode = "add" if self.r_add.isChecked() else "frame" if self.r_frame.isChecked() else "merged"
        return {"mode": mode, "fit": self.c_fit.currentData(), "slot": self.c_slot.currentData(),
                "slot_fit": self.c_slotfit.currentData(), "all": self.k_all.isChecked() and self.k_all.isVisible(),
                "keep_text": self.k_text.isChecked()}


class CanvasSizeDialog(QDialog):
    def __init__(self, w, h, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Canvas Size")
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        f = QFormLayout(self)
        self.sw = spin(1, 30000, w, " px", w=100)
        self.sh = spin(1, 30000, h, " px", w=100)
        f.addRow("Rộng", self.sw)
        f.addRow("Cao", self.sh)
        self.anchor = QComboBox()
        for v, n in (("c", "Giữa"), ("tl", "Trên trái"), ("t", "Trên"), ("tr", "Trên phải"), ("l", "Trái"), ("r", "Phải"),
                     ("bl", "Dưới trái"), ("b", "Dưới"), ("br", "Dưới phải")):
            self.anchor.addItem(n, v)
        f.addRow("Neo", self.anchor)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


__all__ = ["CanvasSizeDialog", "CommandSearch", "FillDialog", "ImageSizeDialog", "PsdImportDialog", "ShortcutsDialog",
           "StrokeDialog", "TrimDialog", "blend_combo", "pattern_combo"]
