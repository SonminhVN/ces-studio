"""Hộp Giới thiệu: tên, phiên bản, giấy phép các thành phần dùng trong app (assets/giay_phep.txt)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from autoedit import APP_NAME, APP_SUB, APP_VERSION, paths


class About(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Giới thiệu {APP_NAME}")
        self.setMinimumSize(620, 480)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(QPixmap(paths.asset("app_icon.png")).scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        top.addWidget(logo)
        name = QLabel(f"<div style='font-size:20px;font-weight:600'>{APP_NAME} {APP_VERSION}</div><div>{APP_SUB}</div>")
        top.addWidget(name, 1)
        v.addLayout(top)
        v.addWidget(QLabel("Giấy phép các thành phần"))
        text = QPlainTextEdit()
        text.setReadOnly(True)
        try:
            with open(paths.asset("giay_phep.txt"), encoding="utf-8") as f:
                text.setPlainText(f.read())
        except OSError:
            text.setPlainText("Thiếu file giay_phep.txt trong thư mục assets.")
        v.addWidget(text, 1)
        b = QPushButton("Đóng")
        b.clicked.connect(self.accept)
        v.addWidget(b, 0, Qt.AlignRight)
