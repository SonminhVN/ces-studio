"""Hộp thoại máy chủ FTP và các tiện ích dựng form dùng chung. Cửa sổ Cài đặt: ui/prefs/."""
from __future__ import annotations

from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox)

from autoedit import LITE
from autoedit.library import ftpup

ASPECT_LABELS = [("original", "Theo ảnh gốc"), ("3:2", "3:2"), ("2:3", "2:3"), ("4:5", "4:5"), ("5:4", "5:4"),
                 ("1:1", "1:1"), ("16:9", "16:9"), ("4:3", "4:3"), ("3:4", "3:4"), ("free", "Tự do")]


def dspin(v, lo, hi, step, dec=1, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(dec)
    s.setValue(v)
    if suffix:
        s.setSuffix(suffix)
    return s


class FtpDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt FTP")
        fc = cfg
        f = QFormLayout(self)
        self.host = QLineEdit(fc.get("host", ""))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(fc.get("port", 21) or 21))
        self.user = QLineEdit(fc.get("user", ""))
        self.pw = QLineEdit(fc.get("password", ""))
        self.pw.setEchoMode(QLineEdit.Password)
        self.rdir = QLineEdit(fc.get("remote_dir", "/"))
        self.tls = QCheckBox("Dùng FTPS (TLS)")
        self.tls.setChecked(bool(fc.get("tls")))
        self.pasv = QCheckBox("Chế độ Passive")
        self.pasv.setChecked(bool(fc.get("passive", True)))
        f.addRow("Máy chủ", self.host)
        f.addRow("Cổng", self.port)
        f.addRow("Tài khoản", self.user)
        f.addRow("Mật khẩu", self.pw)
        f.addRow("Thư mục trên server", self.rdir)
        f.addRow(self.tls)
        f.addRow(self.pasv)
        self.keep = QCheckBox("Nhớ mật khẩu trong USB")
        self.keep.setChecked(bool(fc.get("keep")))
        if LITE:
            f.addRow(self.keep)
        note = QLabel("Không tích: mật khẩu chỉ dùng tới khi thoát app. Tích: mật khẩu nằm dạng chữ thường trong config.json, ai cầm USB "
                      "cũng đọc được." if LITE else "Lưu ý: mật khẩu được lưu dạng chữ thường trong config.json trên máy này.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#999")
        f.addRow(note)
        self.status = QLabel("")
        bt = QPushButton("Kiểm tra kết nối")
        bt.clicked.connect(self.test)
        f.addRow(bt, self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def value(self):
        return {"host": self.host.text().strip(), "port": self.port.value(), "user": self.user.text(),
                "password": self.pw.text(), "remote_dir": self.rdir.text().strip() or "/",
                "tls": self.tls.isChecked(), "passive": self.pasv.isChecked(), "timeout": 30,
                **({"keep": self.keep.isChecked()} if LITE else {})}

    def test(self):
        self.status.setText("Đang kết nối...")
        QApplication.processEvents()
        try:
            pwd = ftpup.test_connection(self.value())
            self.status.setText(f"OK, thư mục: {pwd}")
            self.status.setStyleSheet("color:#81c784")
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Lỗi: {e}")
            self.status.setStyleSheet("color:#e57373")
