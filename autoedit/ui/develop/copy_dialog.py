"""Hộp chọn mục thiết lập cho Copy / Sync / Tạo preset — bố cục giống "Copy Settings" của Lightroom Classic.

4 cột, mỗi panel là một ô cha (tích / bỏ cả nhóm, hiện ■ khi chỉ chọn một phần) và các ô con. Dưới cùng:
Check All · Check None · Subset (bộ chọn sẵn) · nút xác nhận / Cancel.
Kết quả (groups()) là danh sách mục lá: tên nhóm engine (wb, grading...) hoặc mục con (exposure, sharpen...)
— dùng thẳng được với develop.merge / develop.subset.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from autoedit.engine import develop as dv

DEFAULT_SYNC = [g for g in dv.GROUPS if g not in ("transform", "spots", "redeye", "masks", "shape")]



def saved_groups(ui, key):
    """Lựa chọn đã nhớ của hộp Copy / Sync. Mục mới có từ bản app sau (chưa có lúc lưu) thì theo mặc định."""
    got = ui.get(key)
    if got is None:
        return list(DEFAULT_SYNC)
    known = set(ui.get("groups_known") or [i for i in dv.expand_items(dv.GROUPS) if i not in ("smart_dn", "flicker_rm")])
    return [g for g in got if dv.is_copy_item(g)] + [g for g in dv.expand_items(DEFAULT_SYNC) if g not in known and g not in got]


SUBSETS = [
    ("default", "Default (mặc định)", lambda: dv.expand_items(DEFAULT_SYNC)),
    ("all", "Tất cả", lambda: None),
    ("basic", "Basic", lambda: dv.expand_items(["basic"])),
    ("tone", "Tone (sáng / tương phản / curve)", lambda: dv.expand_items(["tone", "curve"])),
    ("color", "Màu (WB, Color Mixer, Grading, Calibration)",
     lambda: dv.expand_items(["wb", "vibrance", "saturation", "mixer", "grading", "calibration"])),
    ("detail", "Detail & Effects", lambda: dv.expand_items(["detail", "effects"])),
    ("none", "Không chọn", list),
]

CSS = """
QDialog#copyDlg { background:#2b2b2b; }
QFrame#copyBox { background:#333; border:1px solid #444; border-radius:4px; }
QCheckBox { color:#d6d6d6; spacing:6px; padding:1px 0; }
QCheckBox#parent { color:#f0f0f0; font-weight:600; }
QCheckBox:disabled { color:#777; }
"""


class GroupDialog(QDialog):
    """GroupDialog(tiêu đề, các mục đang chọn, parent, name_field=True khi tạo preset, ok_text="Copy"...)."""

    def __init__(self, title, preset, parent=None, name_field=False, ok_text="OK", note="", balance=None):
        super().__init__(parent)
        self.setObjectName("copyDlg")
        self.setStyleSheet(CSS)
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        self.e_name = self.e_folder = None
        if note:
            head = QLabel(note)
            head.setObjectName("copyNote")
            lay.addWidget(head)
        if name_field:
            f = QFormLayout()
            self.e_name = QLineEdit()
            self.e_name.setPlaceholderText("Tên preset")
            self.e_folder = QComboBox()
            self.e_folder.setEditable(True)
            f.addRow("Preset Name:", self.e_name)
            f.addRow("Folder:", self.e_folder)
            lay.addLayout(f)
        self._ui_groups(preset, lay)
        self.k_balance = QCheckBox("Bù màu và độ sáng theo từng góc máy")
        self.k_balance.setToolTip("Sau khi chép, app so áo, da, cỏ, tường giữa các ảnh rồi chỉnh thêm Temp, Tint, Exposure của từng ảnh\n"
                                  "để cùng một chiếc áo ra cùng một màu, dù chụp từ góc khác.")
        self.k_balance.setChecked(bool(balance))
        lay.addWidget(self.k_balance)
        self.k_balance.setVisible(balance is not None)      # sau addWidget: chưa có cha mà hiện thì thành một cửa sổ riêng, cướp phím tắt
        self._ui_bottom(ok_text, lay)
        self._mark_subset()

    def _ui_groups(self, preset, lay):
        """Các cột ô tích theo dv.COPY_LAYOUT: mục cha gồm nhiều mục con."""
        box = QFrame()
        box.setObjectName("copyBox")
        cols = QHBoxLayout(box)
        cols.setContentsMargins(14, 12, 14, 12)
        cols.setSpacing(28)
        self.leaf = {}                     # mục lá -> QCheckBox
        self.parents = {}                  # mục cha -> (QCheckBox, [mục con])
        chosen = set(dv.expand_items(preset or []))
        for col in dv.COPY_LAYOUT:
            v = QVBoxLayout()
            v.setSpacing(1)
            for pid, label, children in col:
                cb = QCheckBox(label.replace("&", "&&"))
                cb.setObjectName("parent")
                v.addWidget(cb)
                if not children:
                    cb.setChecked(pid in chosen)
                    self.leaf[pid] = cb
                    cb.toggled.connect(self._changed)
                else:
                    cb.setTristate(True)
                    kids = []
                    for cid, clabel in children:
                        c = QCheckBox(clabel.replace("&", "&&"))
                        c.setChecked(cid in chosen)
                        c.toggled.connect(lambda _on, p=pid: (self._sync_parent(p), self._changed()))
                        row = QHBoxLayout()
                        row.setContentsMargins(20, 0, 0, 0)
                        row.addWidget(c)
                        v.addLayout(row)
                        self.leaf[cid] = c
                        kids.append(cid)
                    self.parents[pid] = (cb, kids)
                    cb.clicked.connect(lambda _c=False, p=pid: self._parent_clicked(p))
                    self._sync_parent(pid)
                v.addSpacing(8)
            v.addStretch(1)
            w = QWidget()
            w.setLayout(v)
            cols.addWidget(w, 0, Qt.AlignTop)
        cols.addStretch(1)
        lay.addWidget(box)

    def _ui_bottom(self, ok_text, lay):
        """Check All / None, Subset, OK, Cancel."""
        bottom = QHBoxLayout()
        b_all = QPushButton("Check All")
        b_all.clicked.connect(lambda: self.set_items(None))
        b_none = QPushButton("Check None")
        b_none.clicked.connect(lambda: self.set_items([]))
        self.c_subset = QComboBox()
        self.c_subset.addItem("Tuỳ chọn", "custom")
        for k, t, _fn in SUBSETS:
            self.c_subset.addItem(t, k)
        self.c_subset.activated.connect(self._subset)
        bottom.addWidget(b_all)
        bottom.addWidget(b_none)
        bottom.addSpacing(12)
        bottom.addWidget(QLabel("Subset:"))
        bottom.addWidget(self.c_subset, 1)
        bottom.addSpacing(24)
        self.b_ok = QPushButton(ok_text)
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self.accept)
        b_cancel = QPushButton("Cancel")
        b_cancel.clicked.connect(self.reject)
        for b in (self.b_ok, b_cancel):
            b.setMinimumWidth(86)
        bottom.addWidget(self.b_ok)
        bottom.addWidget(b_cancel)
        lay.addLayout(bottom)

    # ------------------------------------------------------------ trạng thái ô cha / con
    def _sync_parent(self, pid):
        cb, kids = self.parents[pid]
        n = sum(self.leaf[k].isChecked() for k in kids)
        cb.blockSignals(True)
        cb.setCheckState(Qt.Checked if n == len(kids) else Qt.Unchecked if n == 0 else Qt.PartiallyChecked)
        cb.blockSignals(False)

    def _parent_clicked(self, pid):
        _cb, kids = self.parents[pid]
        on = not all(self.leaf[k].isChecked() for k in kids)     # chưa đủ -> tích hết; đủ rồi -> bỏ hết
        for k in kids:
            self.leaf[k].blockSignals(True)
            self.leaf[k].setChecked(on)
            self.leaf[k].blockSignals(False)
        self._sync_parent(pid)
        self._changed()

    def _changed(self):
        self._mark_subset()

    def set_items(self, items):
        """items None = tất cả."""
        want = None if items is None else set(dv.expand_items(items))
        for k, cb in self.leaf.items():
            cb.blockSignals(True)
            cb.setChecked(want is None or k in want)
            cb.blockSignals(False)
        for pid in self.parents:
            self._sync_parent(pid)
        self._mark_subset()

    def _subset(self, _i):
        k = self.c_subset.currentData()
        for key, _t, fn in SUBSETS:
            if key == k:
                self.set_items(fn())

    def _mark_subset(self):
        cur = set(self.groups())
        for i, (key, _t, fn) in enumerate(SUBSETS):
            items = fn()
            want = set(self.leaf) if items is None else set(items)
            if cur == want:
                self.c_subset.setCurrentIndex(i + 1)
                return
        self.c_subset.setCurrentIndex(0)

    def groups(self):
        return [k for k, cb in self.leaf.items() if cb.isChecked()]

