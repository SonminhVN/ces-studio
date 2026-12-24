"""Máy ảnh gửi ảnh thẳng vào app: cửa sổ bật máy chủ FTP nhỏ (library/ftp_server.py) và phần chạy nền (mixin của MainWindow)."""
from __future__ import annotations

import os
import socket

from PySide6.QtCore import QRegularExpression, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QRegularExpressionValidator
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from autoedit import host
from autoedit.library import cards, ftp_server
from autoedit.ui.common import theme
from autoedit.ui.common.shell import preset_combo
from autoedit.ui.culling.ftp_receive import _Sig

USER = "ces"
GREEN, AMBER, GREY = "#5fce87", "#e8b04b", "#6e6e6e"
HELP = ("Máy ảnh và máy tính nối cùng một Wi-Fi hoặc cùng một bộ phát. Trong máy ảnh, mở phần FTP, tạo máy chủ mới kiểu <b>FTP</b> "
        "(không phải FTPS hay SFTP), nhập bốn dòng trên, thư mục đích để trống hoặc “/”, rồi bật gửi ảnh tự động.<br>" +
        ("Lần đầu bật, máy hỏi về tường lửa: bấm <b>Cho phép (Allow)</b>, nếu không máy ảnh sẽ báo không nối được." if not host.LINUX else
         "Máy có bật tường lửa thì cho phép cổng ghi ở trên, nếu không máy ảnh sẽ báo không nối được."))


def networks():
    """[(tên mạng, địa chỉ)] các mạng máy tính đang nối, mạng dễ dùng nhất đứng đầu."""
    out = []
    try:
        from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface as N
        for i in N.allInterfaces():
            f = i.flags()
            if f & N.IsLoopBack or not f & N.IsUp or not f & N.IsRunning:
                continue
            name = {N.Wifi: "Wi-Fi", N.Ethernet: "Mạng dây"}.get(i.type(), "")
            if ftp_server.rank(i.humanReadableName(), "") or not name:
                name = i.humanReadableName()
            out += [(name, e.ip().toString()) for e in i.addressEntries() if e.ip().protocol() == QAbstractSocket.IPv4Protocol]
    except ImportError:
        out = [("Mạng", ip) for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")]
    return sorted(out, key=lambda x: ftp_server.rank(*x))


class CamFtpWindow(QDialog):
    """Để mở được trong lúc làm việc khác. Đóng cửa sổ không tắt máy chủ."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Máy ảnh gửi ảnh vào app")
        theme.style_dialog(self)
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(12)
        lay.addLayout(self._ui_state())
        lay.addWidget(self._ui_login())
        lay.addWidget(self._ui_dest())
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#f0a09c")
        lay.addWidget(self.warn)
        lay.addStretch(1)
        h = QHBoxLayout()
        self.l_keep = QLabel("Đóng cửa sổ này, app vẫn nhận ảnh.")
        self.l_keep.setStyleSheet("color:#8a8a8a")
        h.addWidget(self.l_keep)
        h.addStretch(1)
        b = QPushButton("Đóng")
        b.setAutoDefault(False)
        b.clicked.connect(self.close)
        h.addWidget(b)
        lay.addLayout(h)
        self.net_timer = QTimer(self)                    # vừa nối Wi-Fi, vừa bật điểm phát sóng: địa chỉ tự cập nhật
        self.net_timer.setInterval(3000)
        self.net_timer.timeout.connect(self._nets)
        self.refresh()

    # -------------------------------------------------------------- giao diện
    def _ui_state(self):
        h = QHBoxLayout()
        h.setSpacing(10)
        self.dot = QLabel()
        self.dot.setFixedSize(12, 12)
        h.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.l_state, self.l_sub = QLabel(), QLabel()
        self.l_state.setStyleSheet("color:#f4f4f4;font-size:15px;font-weight:600")
        self.l_sub.setStyleSheet("color:#9a9a9a")
        col.addWidget(self.l_state)
        col.addWidget(self.l_sub)
        h.addLayout(col, 1)
        self.b_go = QPushButton()
        self.b_go.setDefault(True)
        self.b_go.setMinimumWidth(130)
        self.b_go.clicked.connect(self._toggle)
        h.addWidget(self.b_go)
        return h

    def _ui_login(self):
        """Bốn dòng người dùng chép vào máy ảnh, chữ to để nhìn từ xa."""
        c = self.main.cam_cfg()
        g = QGroupBox("Nhập vào máy ảnh")
        v = QVBoxLayout(g)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(10)
        box = QFrame()
        box.setObjectName("camCard")
        box.setStyleSheet("#camCard{background:#1c1c1c;border:1px solid #343434;border-radius:8px}"
                          "#camCard QLabel{color:#a0a0a0}"
                          "#camCard QLineEdit,#camCard QComboBox{background:#262626;color:#ffffff;font-size:18px;font-weight:600;padding:4px 8px;"
                          "border:1px solid #3a3a3a;border-radius:6px}"
                          "#camCard QLineEdit:read-only{background:transparent;border-color:transparent}")
        t = QGridLayout(box)
        t.setContentsMargins(14, 12, 12, 12)
        t.setHorizontalSpacing(12)
        t.setVerticalSpacing(6)
        t.setColumnMinimumWidth(0, 150)
        t.setColumnStretch(1, 1)
        self.c_ip, self.e_ip = QComboBox(), QLineEdit()
        self.c_ip.currentIndexChanged.connect(lambda _i: self.e_ip.setText(self.c_ip.currentData() or ""))
        self.e_ip.setReadOnly(True)
        self.e_port, self.e_user, self.e_pw = QLineEdit(str(c["port"])), QLineEdit(c["user"]), QLineEdit(c["password"])
        self.e_port.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{1,5}")))
        plain = QRegularExpressionValidator(QRegularExpression(r"[\x21-\x7e]{1,32}"))        # máy ảnh không gõ được dấu, dấu cách
        self.e_user.setValidator(plain)
        self.e_pw.setValidator(plain)
        for r, (text, e) in enumerate((("Địa chỉ máy chủ (IP)", self.e_ip), ("Cổng (port)", self.e_port), ("Tên đăng nhập (user)", self.e_user),
                                       ("Mật khẩu (password)", self.e_pw))):
            t.addWidget(QLabel(text), r, 0)
            t.addWidget(e, r, 1)
            b = QPushButton("Chép")
            b.setAutoDefault(False)
            b.setToolTip("Chép dòng này, để dán vào phần mềm cài đặt máy ảnh trên máy tính")
            b.clicked.connect(lambda _c=False, e=e: QGuiApplication.clipboard().setText(e.text()))
            t.addWidget(b, r, 2)
        for e in (self.e_port, self.e_user, self.e_pw):
            e.textEdited.connect(self._save)
        self.l_net = QLabel("Mạng đang dùng")
        t.addWidget(self.l_net, 4, 0)
        t.addWidget(self.c_ip, 4, 1, 1, 2)
        self.c_ip.setStyleSheet("font-size:13px;font-weight:400")
        v.addWidget(box)
        self.b_new = QPushButton("Đổi mật khẩu khác")
        self.b_new.setAutoDefault(False)
        self.b_new.clicked.connect(self._new_pw)
        note = QLabel(HELP)
        note.setWordWrap(True)
        note.setStyleSheet("color:#a8a8a8")
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(self.b_new)
        v.addLayout(h)
        v.addWidget(note)
        return g

    def _ui_dest(self):
        main, c = self.main, self.main.cam_cfg()
        g = QGroupBox("Ảnh nhận được")
        f = QFormLayout(g)
        f.setContentsMargins(10, 8, 10, 10)
        self.e_dst = QLineEdit(c.get("dest") or main.ingest_dest())
        self.e_dst.textChanged.connect(self._save)
        self.b_dst = QPushButton("Chọn...")
        self.b_dst.setAutoDefault(False)
        self.b_dst.clicked.connect(self._pick)
        h = QHBoxLayout()
        h.addWidget(self.e_dst, 1)
        h.addWidget(self.b_dst)
        f.addRow("Lưu vào:", h)
        self.c_preset = preset_combo(main, main.ingest_preset())
        self.c_preset.activated.connect(lambda _i: main.set_ingest_preset(self.c_preset.currentData()))
        f.addRow("Áp preset Develop:", self.c_preset)
        return g

    # -------------------------------------------------------------- thao tác
    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu ảnh", self.e_dst.text())
        if d:
            self.e_dst.setText(os.path.normpath(d))

    def _new_pw(self):
        self.e_pw.setText(ftp_server.new_password())
        self._save()

    def _save(self, *_):
        self.main.cam_cfg().update(port=int(self.e_port.text() or 0), user=self.e_user.text(), password=self.e_pw.text(), dest=self.e_dst.text().strip())
        self.refresh()

    def _toggle(self):
        if self.main.cam_ftp is not None:
            self.main.stop_cam_ftp()
        else:
            self.main.save_cfg()
            self.main.start_cam_ftp()
        self.refresh()

    def _nets(self):
        """Danh sách mạng, giữ nguyên mạng đang chọn nếu còn."""
        now = networks()
        if now == [(self.c_ip.itemText(i).rsplit("  (", 1)[0], self.c_ip.itemData(i)) for i in range(self.c_ip.count())]:
            return
        keep = self.c_ip.currentData()
        self.c_ip.blockSignals(True)
        self.c_ip.clear()
        for name, ip in now:
            self.c_ip.addItem(f"{name}  ({ip})", ip)
        self.c_ip.setCurrentIndex(max(0, self.c_ip.findData(keep)) if now else -1)
        self.c_ip.blockSignals(False)
        self.e_ip.setText(self.c_ip.currentData() or "Chưa nối mạng")
        for w in (self.l_net, self.c_ip):
            w.setVisible(len(now) > 1)

    def bad(self):
        """Lý do chưa bật được, "" nếu đủ."""
        dst, port = self.e_dst.text().strip(), int(self.e_port.text() or 0)
        if not 1 <= port <= 65535:
            return "Cổng là một số từ 1 đến 65535. Máy ảnh thường để sẵn 21."
        if not self.e_user.text() or not self.e_pw.text():
            return "Hãy đặt tên đăng nhập và mật khẩu."
        if not os.path.isabs(dst):
            return "Hãy chọn thư mục lưu ảnh trên máy."
        return "Nơi lưu đang nằm trên thẻ nhớ. Hãy chọn thư mục trên máy." if cards.card_of(dst) else ""

    def refresh(self):
        m = self.main
        box, on, bad = m.cam_ftp, m.cam_ftp is not None, self.bad()
        self._nets()
        color = GREY if not on else GREEN if m.cam_n else AMBER
        self.dot.setStyleSheet(f"background:{color};border-radius:6px")
        self.l_state.setText("Đang tắt" if not on else f"{m.cam_n} máy ảnh đang nối" if m.cam_n else "Đang bật, chờ máy ảnh nối vào")
        self.l_sub.setText("Bật lên rồi nhập các dòng dưới vào máy ảnh." if not on else
                           f"Đã nhận {box.n} ảnh ({box.bytes / 1048576:.0f} MB), mới nhất: {box.last}" if box.n else "Ảnh gửi tới sẽ hiện ngay trong lưới.")
        self.b_go.setText("Tắt" if on else "Bật nhận ảnh")
        self.b_go.setObjectName("" if on else "primary")
        self.b_go.style().unpolish(self.b_go)
        self.b_go.style().polish(self.b_go)
        self.b_go.setEnabled(on or not bad)
        for e in (self.e_port, self.e_user, self.e_pw):
            e.setReadOnly(on)
            e.style().unpolish(e)
            e.style().polish(e)
        for w in (self.b_new, self.e_dst, self.b_dst):
            w.setEnabled(not on)
        self.l_keep.setVisible(on)
        self.warn.setText(m.cam_err or bad if not on else "")
        self.warn.setVisible(bool(self.warn.text()))

    def showEvent(self, e):
        super().showEvent(e)
        self.net_timer.start()
        self.refresh()
        self.b_go.setFocus()                             # không bôi đen sẵn dòng địa chỉ

    def hideEvent(self, e):
        super().hideEvent(e)
        self.net_timer.stop()
        self.main.save_cfg()


class CamFtpMixin:
    def setup_cam_ftp(self):
        self.cam_ftp, self.cam_n, self.cam_err, self.cam_win = None, 0, "", None
        self.cam_sig = _Sig(self)
        self.cam_sig.event.connect(self._cam_event, Qt.QueuedConnection)

    def cam_cfg(self):
        c = self.cfg.setdefault("cam_ftp", {})
        for k, v in (("port", ftp_server.PORT), ("user", USER), ("password", "")):
            c.setdefault(k, v)
        c["password"] = c["password"] or ftp_server.new_password()
        return c

    def open_cam_ftp(self, _checked=False):
        """Menu File > Máy ảnh gửi ảnh vào app..."""
        if self.cam_win is None:
            self.cam_win = CamFtpWindow(self)
        self.cam_win.show()
        self.cam_win.raise_()
        self.cam_win.activateWindow()

    def start_cam_ftp(self):
        """Bật máy chủ theo thiết lập đã lưu. -> True nếu bật được."""
        self.stop_cam_ftp()
        c, self.cam_err = self.cam_cfg(), ""
        dst = self.watch_into(c.get("dest") or self.ingest_dest(), "Nhận ảnh từ máy ảnh")
        if dst is None:
            self.cam_err = "Không tạo được thư mục lưu ảnh."
            return False
        try:
            box = ftp_server.Box({**c, "dest": dst})
        except OSError as e:
            self.cam_err = "Chưa bật được: " + ftp_server.friendly(e, c["port"]) + "."
            self.log("Nhận ảnh từ máy ảnh: " + self.cam_err)
            return False
        box.on_event = lambda kind, data: self._cam_emit(box, kind, data)
        self.cam_ftp = box
        box.start()
        self.log(f"Nhận ảnh từ máy ảnh: đã mở cổng {box.port}, lưu vào {dst}")
        self._cam_show()
        return True

    def stop_cam_ftp(self):
        box, self.cam_ftp, self.cam_n = self.cam_ftp, None, 0
        if box is None:
            return
        box.stop()
        self.log(f"Đã tắt nhận ảnh từ máy ảnh, nhận được {box.n} ảnh")
        if self.tether is not None and self.tether.o["source"] == "cam":
            self.stop_tether()
        self._cam_show()

    def _cam_emit(self, box, kind, data):
        try:
            self.cam_sig.event.emit(box, kind, data)
        except RuntimeError:                             # app đang đóng
            pass

    def _cam_event(self, box, kind, data):
        if kind == "file":
            self.show_received(data)                     # cả ảnh nhận xong đúng lúc bấm Tắt
        if box is not self.cam_ftp:
            return
        if kind == "cams":
            if data != self.cam_n:
                self.log(f"Máy ảnh: đang nối {data} máy" if data else "Máy ảnh: đã ngắt kết nối")
            self.cam_n = data
        elif kind == "refuse":
            self.log(f"Máy ảnh gửi {data}: không phải ảnh nên không nhận")
        elif kind == "denied":
            self.log(f"Máy ảnh ({data}) gõ sai tên đăng nhập hoặc mật khẩu")
        elif kind == "error":
            self.log("Nhận ảnh từ máy ảnh LỖI: " + data)
        self._cam_show()

    def cam_state(self):
        """Chữ trên thanh trạng thái, "" khi đang tắt."""
        b = self.cam_ftp
        return "" if b is None else (f"{self.cam_n} máy đang nối" if self.cam_n else "chờ kết nối") + (f", đã nhận {b.n} ảnh" if b.n else "")

    def _cam_show(self):
        self.update_status()
        if self.cam_win is not None and self.cam_win.isVisible():
            self.cam_win.refresh()


__all__ = ["CamFtpMixin", "CamFtpWindow", "networks"]
