"""Hộp "Đổi tên ảnh": gõ mẫu tên có biến, xem trước tên cũ -> tên mới."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from autoedit.library import ingest, rename
from autoedit.ui.common import theme

SHOW = 400                                         # số dòng xem trước
START = ["{ten}_{so}", "{ngay}_{so}", "{ngay}_{gio}_{ten}"]


class RenameDialog(QDialog):
    """accept(): self.moves là danh sách cần đổi (library.rename)."""

    def __init__(self, main, scopes, scope):
        super().__init__(main)
        self.main, self.moves = main, []
        self.scopes = {k: items for k, _t, items in scopes}
        self.planner = rename.Planner(main.catalog)
        c = main.cfg.setdefault("rename", {})
        self.setWindowTitle("Đổi tên ảnh")
        theme.style_dialog(self)
        self.resize(680, 560)
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.c_scope = QComboBox()
        for k, t, items in scopes:
            self.c_scope.addItem(f"{t}  ({len(items)})", k)
        self.c_scope.setCurrentIndex(max(0, self.c_scope.findData(scope)))
        f.addRow("Đổi tên:", self.c_scope)
        self.c_name = QComboBox()
        self.c_name.setEditable(True)
        self.c_name.addItems(list(dict.fromkeys(c.get("recent", []) + START)))
        self.b_var = QPushButton("Biến...")
        self.b_var.setAutoDefault(False)
        m = QMenu(self.b_var)
        for k, t in ingest.VARS:
            m.addAction(f"{k}   {t}").triggered.connect(lambda _=False, k=k: self.c_name.lineEdit().insert(k))
        self.b_var.setMenu(m)
        h = QHBoxLayout()
        h.addWidget(self.c_name, 1)
        h.addWidget(self.b_var)
        f.addRow("Tên mới:", h)
        self.s_start = QSpinBox()
        self.s_start.setRange(0, 999999)
        self.s_start.setValue(int(c.get("start", 1)))
        self.s_start.setFixedWidth(90)
        f.addRow("{so} bắt đầu từ:", self.s_start)
        lay.addLayout(f)
        self.t = QTableWidget(0, 2)
        self.t.setHorizontalHeaderLabels(["Tên đang có", "Tên mới"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.verticalHeader().hide()
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t.setSelectionMode(QTableWidget.NoSelection)
        self.t.setShowGrid(False)
        lay.addWidget(self.t, 1)
        self.l_sum = QLabel("")
        self.l_sum.setWordWrap(True)
        lay.addWidget(self.l_sum)
        note = QLabel("RAW, JPG và .xmp cùng tên được đổi chung một tên. Sao, cờ, chỉnh màu và thiết kế của ảnh giữ nguyên. "
                      "Đổi nhầm thì dùng File → Hoàn tác đổi tên.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        lay.addWidget(note)
        h = QHBoxLayout()
        h.addStretch(1)
        b = QPushButton("Huỷ")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        h.addWidget(b)
        self.b_ok = QPushButton("Đổi tên")
        self.b_ok.setObjectName("primary")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self.accept)
        h.addWidget(self.b_ok)
        lay.addLayout(h)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.refresh)
        for s in (self.c_scope.currentIndexChanged, self.c_name.editTextChanged, self.s_start.valueChanged):
            s.connect(lambda *_a: self.timer.start())
        self.refresh()

    def refresh(self):
        text = self.c_name.currentText().strip()
        items = self.scopes[self.c_scope.currentData()]
        self.moves = self.planner.plan(items, {"rename": text, "start": self.s_start.value()}) if text else []
        self.t.setRowCount(min(SHOW, len(self.moves)))
        for r, m in enumerate(self.moves[:SHOW]):
            old = os.path.basename(m.files[0][0]) if m.files else ""
            more = [os.path.splitext(a)[1].lstrip(".").upper() for a, _b in m.files[1:] if ".autoedit" not in a]
            new = os.path.basename(m.files[0][1]) if m.files else ""
            for c, s in ((0, old + (f"  (+ {', '.join(more)})" if more else "")), (1, new)):
                it = QTableWidgetItem(s)
                if c == 1 and m.changed:
                    it.setForeground(Qt.white)
                self.t.setItem(r, c, it)
        n = sum(m.changed for m in self.moves)
        self.l_sum.setText("Gõ mẫu tên mới, bấm Biến... để chèn số thứ tự, ngày chụp." if not text else
                           f"{n} ảnh sẽ đổi tên" + (f", danh sách trên chỉ hiện {SHOW} ảnh đầu" if len(self.moves) > SHOW else "")
                           if n else "Tên mới trùng tên đang có, không có gì để đổi.")
        self.b_ok.setEnabled(n > 0)

    def accept(self):
        self.timer.stop()
        self.refresh()
        if not self.b_ok.isEnabled():
            return
        c, text = self.main.cfg["rename"], self.c_name.currentText().strip()
        c["recent"] = [text] + [x for x in c.get("recent", []) if x != text][:9]
        c["start"] = self.s_start.value()
        self.main.save_cfg()
        super().accept()
