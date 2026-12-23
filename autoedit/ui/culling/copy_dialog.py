"""Hộp "Chép / chuyển ảnh sang thư mục": chọn nhóm ảnh, thư mục đích, thư mục con (không bắt buộc) và cách xử lý khi trùng tên."""
from __future__ import annotations

import os

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QVBoxLayout)

from autoedit.ui.common import theme

EXISTING = [("both", "Giữ cả hai (thêm _1), bỏ qua nếu là cùng một file"), ("skip", "Bỏ qua"),
            ("overwrite", "Ghi đè file cũ")]


class CopyDialog(QDialog):
    def __init__(self, main, scopes, scope, move=False):
        super().__init__(main)
        self.main = main
        self.scopes = {k: items for k, _t, items in scopes}
        self.setWindowTitle("Chép hoặc chuyển ảnh sang thư mục")
        theme.style_dialog(self)
        self.setMinimumWidth(620)
        a = main.cfg["app"]
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.c_how = QComboBox()
        self.c_how.addItem("Chép: ảnh ở đây giữ nguyên", "copy")
        self.c_how.addItem("Chuyển hẳn: ảnh rời khỏi thư mục này", "move")
        self.c_how.setCurrentIndex(1 if move else 0)
        f.addRow("Cách làm:", self.c_how)
        self.c_scope = QComboBox()
        for k, t, items in scopes:
            self.c_scope.addItem(f"{t}  ({len(items)})", k)
        self.c_scope.setCurrentIndex(max(0, self.c_scope.findData(scope)))
        f.addRow("Nhóm ảnh:", self.c_scope)
        self.c_dir = QComboBox()
        self.c_dir.setEditable(True)
        self.c_dir.addItems(a.get("copy_recent", []))
        self.c_dir.lineEdit().setPlaceholderText("Chọn thư mục đích")
        b = QPushButton("Chọn...")
        b.clicked.connect(self._pick)
        h = QHBoxLayout()
        h.addWidget(self.c_dir, 1)
        h.addWidget(b)
        f.addRow("Vào thư mục:", h)
        self.e_sub = QLineEdit()
        self.e_sub.setPlaceholderText("Không bắt buộc, vd: Chung kết - đã chọn")
        f.addRow("Tạo thư mục con:", self.e_sub)
        self.c_exist = QComboBox()
        for k, t in EXISTING:
            self.c_exist.addItem(t, k)
        self.c_exist.setCurrentIndex(max(0, self.c_exist.findData(a.get("copy_existing", "both"))))
        f.addRow("Nếu trùng tên:", self.c_exist)
        lay.addLayout(f)
        self.k_open = QCheckBox("Mở thư mục khi xong")
        self.k_open.setChecked(bool(a.get("copy_open", False)))
        lay.addWidget(self.k_open)
        self.note = note = QLabel("")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        lay.addWidget(note)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#ef9a9a")
        lay.addWidget(self.warn)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_ok = bb.button(QDialogButtonBox.Ok)
        self.b_ok.setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.c_scope.currentIndexChanged.connect(self._check)
        self.c_how.currentIndexChanged.connect(self._check)
        self.c_dir.editTextChanged.connect(self._check)
        self._check()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục đích", self.c_dir.currentText())
        if d:
            self.c_dir.setEditText(d)

    @property
    def moving(self):
        return self.c_how.currentData() == "move"

    @property
    def items(self):
        return self.scopes[self.c_scope.currentData()]

    @property
    def base(self):
        return self.c_dir.currentText().strip()

    @property
    def folder(self):
        sub = "".join(ch for ch in self.e_sub.text() if ch not in '\\/:*?"<>|').strip(" .")
        return os.path.join(self.base, sub) if sub else self.base

    def _check(self, *_):
        self.b_ok.setText("Chuyển" if self.moving else "Chép")
        self.c_exist.setEnabled(not self.moving)
        self.note.setText("Chuyển file gốc cùng sao, cờ, chỉnh màu và thiết kế của ảnh. Trùng tên thì thêm _1, không đè ảnh nào. "
                          "Chuyển nhầm thì dùng File → Hoàn tác đổi tên / chuyển ảnh." if self.moving else
                          "Chép file gốc (kèm caption đã ghi). Muốn lấy ảnh đã chỉnh màu, crop, gắn logo thì dùng Xuất.")
        self.b_ok.setEnabled(bool(self.base and self.items))
        self.warn.setText("" if self.items else "Không có ảnh nào trong nhóm này.")

    def accept(self):
        if not os.path.isabs(self.base):
            self.warn.setText("Hãy bấm Chọn... hoặc nhập đường dẫn đầy đủ của thư mục.")
            return
        try:
            os.makedirs(self.folder, exist_ok=True)
        except OSError as e:
            self.warn.setText(f"Không tạo được thư mục: {e}")
            return
        super().accept()
