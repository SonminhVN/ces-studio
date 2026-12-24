"""Cửa sổ đăng nhập bằng mã thành viên (hiện trước cửa sổ chính khi máy chưa có quyền), cửa sổ Tài khoản và việc gia hạn âm thầm.
Phần hỏi máy chủ, kiểm giấy phép: library/access.py."""
from __future__ import annotations

import datetime as dt
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout

from autoedit import APP_NAME, APP_SUB, paths
from autoedit.library import access

AGAIN = 20_000                     # chờ duyệt: tự hỏi lại sau mỗi 20 giây
RENEW = 6 * 3600_000               # app mở cả ngày: gia hạn mỗi 6 giờ
SOON = 3                           # còn ít hơn chừng này ngày mà vẫn chưa nối được máy chủ thì nhắc


class Login(QDialog):
    done_ask = Signal(object)      # None nếu được phép, hoặc lỗi

    def __init__(self, acc, parent=None):
        super().__init__(parent)
        self.acc, self.busy = acc, False
        self.setWindowTitle(f"Đăng nhập {APP_NAME}")
        self.setFixedWidth(460)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 26, 28, 22)
        v.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(QPixmap(paths.asset("app_icon.png")).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setMinimumSize(64, 64)
        top.addWidget(logo)
        top.addWidget(QLabel(f"<div style='font-size:19px;font-weight:600'>{APP_NAME}</div><div style='color:#a8a8a8'>{APP_SUB}</div>"), 1)
        v.addLayout(top)
        v.addSpacing(6)
        v.addWidget(QLabel("Mã thành viên"))
        self.e_code = QLineEdit()
        self.e_code.setPlaceholderText("Ví dụ: KTRW-2946")
        self.e_code.setMaxLength(24)
        self.e_code.setStyleSheet("QLineEdit{font-size:20px;font-weight:600;padding:7px 10px;placeholder-text-color:#6a6a6a}")
        self.e_code.textEdited.connect(self._typed)
        v.addWidget(self.e_code)
        self.l_msg = QLabel()
        self.l_msg.setWordWrap(True)
        self.l_msg.setMinimumHeight(54)
        self.l_msg.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        v.addWidget(self.l_msg)
        h = QHBoxLayout()
        note = QLabel("App gửi cho người quản lý: mã thành viên, tên máy, số phiên bản. Không gửi ảnh.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        h.addWidget(note, 1)
        b = QPushButton("Thoát")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        h.addWidget(b)
        self.b_go = QPushButton("Đăng nhập")
        self.b_go.setDefault(True)
        self.b_go.setMinimumWidth(110)
        self.b_go.clicked.connect(self.go)
        h.addWidget(self.b_go)
        v.addLayout(h)
        self.done_ask.connect(self._answer)
        self.wait = QTimer(self, singleShot=True, interval=AGAIN)
        self.wait.timeout.connect(self.go)
        self.e_code.setText(acc.info.get("code", ""))
        self._say(f"Máy này: {acc.dev_name}" if not acc.info else "Đã lâu app chưa nối được máy chủ cấp quyền. Bật mạng rồi bấm Đăng nhập.")
        self._typed()

    def _say(self, text, color="#a8a8a8"):
        self.l_msg.setStyleSheet(f"color:{color}")
        self.l_msg.setText(text)

    def _typed(self, _t=""):
        self.wait.stop()
        self.b_go.setEnabled(bool(self.e_code.text().strip()) and not self.busy)

    def go(self):
        code = self.e_code.text().strip()
        if self.busy or not code:
            return
        self.busy = True
        self.wait.stop()
        self._typed()
        self.e_code.setReadOnly(True)
        self._say("Đang hỏi máy chủ cấp quyền...")
        threading.Thread(target=self._ask, args=(code,), daemon=True).start()

    def _ask(self, code):
        try:
            self.acc.login(code)
            e = None
        except (access.Refused, ConnectionError) as err:
            e = err
        try:
            self.done_ask.emit(e)
        except RuntimeError:       # người dùng đã đóng cửa sổ
            pass

    def _answer(self, e):
        self.busy = False
        self.e_code.setReadOnly(False)
        self._typed()
        if e is None:
            self.accept()
            return
        waiting = getattr(e, "kind", "") == "cho"
        self._say(str(e) + (" App tự hỏi lại, bạn cứ để cửa sổ này mở." if waiting else ""), "#e8c46a" if waiting else "#f0a09c")
        if waiting:
            self.wait.start()


def allowed():
    """Gọi trước khi dựng cửa sổ chính. -> Access đang có quyền, None nếu bản này không đòi đăng nhập, False nếu người dùng thoát."""
    if not access.needed():
        return None
    acc = access.Access()
    return acc if acc.ok() or Login(acc).exec() else False


class AccountDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main, acc = main, main.access
        self.setWindowTitle("Tài khoản")
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 18)
        v.setSpacing(16)
        f = QFormLayout()
        f.setHorizontalSpacing(20)
        f.setVerticalSpacing(8)
        d = acc.info
        for k, t in (("Thành viên", d.get("name", "Chưa đăng nhập")), ("Mã", d.get("code", "")), ("Máy này", acc.dev_name),
                     ("Dùng không cần mạng tới", dt.datetime.fromtimestamp(d["until"]).strftime("%H:%M ngày %d/%m/%Y") if d else "")):
            f.addRow(k + ":", QLabel(t, textInteractionFlags=Qt.TextSelectableByMouse))
        v.addLayout(f)
        h = QHBoxLayout()
        self.b_out = QPushButton("Đăng xuất khỏi máy này")
        self.b_out.setAutoDefault(False)
        self.b_out.setEnabled(bool(d))
        self.b_out.clicked.connect(self._out)
        h.addWidget(self.b_out)
        h.addStretch(1)
        b = QPushButton("Đóng")
        b.setDefault(True)
        b.clicked.connect(self.accept)
        h.addWidget(b)
        v.addLayout(h)

    def _out(self):
        if QMessageBox.question(self, "Đăng xuất", "Trả lại chỗ của máy này để dùng mã trên máy khác?\n\nApp vẫn mở cho tới khi bạn thoát. "
                                                   "Lần mở sau phải nhập lại mã.") != QMessageBox.Yes:
            return
        try:
            self.main.access.logout()
        except ConnectionError as e:
            QMessageBox.warning(self, "Đăng xuất", str(e))
            return
        self.accept()


class _Sig(QObject):
    renewed = Signal(object)       # None nếu gia hạn được, hoặc lỗi


class AccountMixin:
    """Phần của cửa sổ chính: giữ quyền đang dùng, gia hạn ở luồng nền."""
    access = None

    def setup_access(self, acc):
        self.access, self.acc_sig = acc, _Sig(self)
        self.acc_sig.renewed.connect(self._renewed, Qt.QueuedConnection)
        self._renew_timer = QTimer(self, interval=RENEW)
        self._renew_timer.timeout.connect(self.renew_access)
        self._renew_timer.start()
        QTimer.singleShot(8000, self.renew_access)          # sau khi app đã mở xong

    def renew_access(self):
        if self.access.info:
            threading.Thread(target=self._renew, daemon=True).start()

    def _renew(self):
        try:
            self.access.renew()
            e = None
        except (access.Refused, ConnectionError) as err:
            e = err
        try:
            self.acc_sig.renewed.emit(e)
        except RuntimeError:       # app đang đóng
            pass

    def _renewed(self, e):
        if isinstance(e, access.Refused):
            QMessageBox.warning(self, APP_NAME, f"{e}\n\nBạn cứ làm và lưu nốt việc đang dở. Lần mở app sau phải đăng nhập lại.")
        elif e is not None:
            self.access.save()                               # vẫn ghi lại giờ đã thấy
            if self.access.days_left() < SOON:
                self.log(f"Chưa nối được máy chủ cấp quyền. Còn {self.access.days_left()} ngày dùng không cần mạng.")

    def show_account(self):
        if self.access is not None:
            AccountDialog(self).exec()
