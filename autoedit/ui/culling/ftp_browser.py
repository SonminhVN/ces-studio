"""Khối chọn thư mục trên máy chủ FTP: điền máy chủ, bấm Kết nối, cây thư mục hiện ra và mở dần từng nhánh."""
from __future__ import annotations

import queue
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from autoedit import LITE
from autoedit.library import ftp_in
from autoedit.ui.common.icons import icon

PATH, LOADED = Qt.UserRole, Qt.UserRole + 1


class _Sig(QObject):
    got = Signal(int, str, object)               # lượt, thư mục, danh sách Entry hoặc chuỗi lỗi


class FtpBrowser(QWidget):
    """changed: thư mục đang chọn hoặc tình trạng kết nối vừa đổi."""
    changed = Signal()

    def __init__(self, server, remote="/"):
        super().__init__()
        self.gen, self.want, self.online = 0, remote or "/", False
        self.q, self.sig = queue.Queue(), _Sig(self)
        self.sig.got.connect(self._got)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        g = QGridLayout()
        self.host, self.port, self.user, self.pw = QLineEdit(), QSpinBox(), QLineEdit(), QLineEdit()
        self.host.setPlaceholderText("vd: ftp.toasoan.vn hoặc 192.168.1.20")
        self.port.setRange(1, 65535)
        self.port.setButtonSymbols(QSpinBox.NoButtons)
        self.port.setFixedWidth(64)
        self.pw.setEchoMode(QLineEdit.Password)
        self.tls, self.pasv, self.keep = QCheckBox("FTPS (TLS)"), QCheckBox("Passive"), QCheckBox("Nhớ mật khẩu trong USB")
        self.pasv.setToolTip("Hầu hết máy chủ cần bật. Kết nối được mà không đọc được thư mục thì thử tắt.")
        self.b_go = QPushButton("Kết nối")
        self.b_go.setAutoDefault(False)
        self.b_go.clicked.connect(self.toggle)
        g.addWidget(QLabel("Máy chủ:"), 0, 0)
        g.addWidget(self.host, 0, 1, 1, 3)
        g.addWidget(QLabel("Cổng:"), 0, 4)
        g.addWidget(self.port, 0, 5)
        g.addWidget(QLabel("Tài khoản:"), 1, 0)
        g.addWidget(self.user, 1, 1)
        g.addWidget(QLabel("Mật khẩu:"), 1, 2)
        g.addWidget(self.pw, 1, 3, 1, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        lay.addLayout(g)
        h = QHBoxLayout()
        for w in (self.tls, self.pasv, *((self.keep,) if LITE else ())):
            h.addWidget(w)
        h.addStretch(1)
        h.addWidget(self.b_go)
        lay.addLayout(h)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(150)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.itemExpanded.connect(self._expand)
        self.tree.currentItemChanged.connect(lambda *_: self.changed.emit())
        lay.addWidget(self.tree, 1)
        self.status = QLabel("Chưa kết nối")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(20)
        self.status.setStyleSheet("color:#9a9a9a")
        lay.addWidget(self.status)
        self.set_server(server)
        for w in (self.host, self.user, self.pw):
            w.returnPressed.connect(self.connect_now)

    # ------------------------------------------------------------ máy chủ
    def set_server(self, s):
        self.host.setText(s.get("host", ""))
        self.port.setValue(int(s.get("port", 21) or 21))
        self.user.setText(s.get("user", ""))
        self.pw.setText(s.get("password", ""))
        self.tls.setChecked(bool(s.get("tls")))
        self.pasv.setChecked(bool(s.get("passive", True)))
        self.keep.setChecked(bool(s.get("keep")))

    def server(self):
        return {"host": self.host.text().strip(), "port": self.port.value(), "user": self.user.text().strip(), "password": self.pw.text(),
                "tls": self.tls.isChecked(), "passive": self.pasv.isChecked(), "timeout": 20, **({"keep": self.keep.isChecked()} if LITE else {})}

    def toggle(self):
        if self.online or self.b_go.text() == "Huỷ":
            self.disconnect_now()
        else:
            self.connect_now()

    def connect_now(self):
        self.disconnect_now()
        self.gen += 1
        gen, server, q = self.gen, self.server(), queue.Queue()
        self.q = q
        self.b_go.setText("Huỷ")
        self._say("Đang kết nối...")

        def work():
            r = ftp_in.Remote(server)
            try:
                r.open()
                home = r.home()
            except Exception as e:  # noqa: BLE001  (mọi lỗi mạng: báo ra màn hình)
                self._send(gen, "", "Không kết nối được: " + ftp_in.friendly(e))
                return
            self._send(gen, "", home)
            while (path := q.get()) is not None:
                try:
                    r.alive()
                    self._send(gen, path, r.listdir(path))
                except Exception as e:  # noqa: BLE001
                    self._send(gen, path, ftp_in.friendly(e))
            r.close()
        threading.Thread(target=work, daemon=True, name="ftp-browse").start()

    def _send(self, *a):
        try:
            self.sig.got.emit(*a)
        except RuntimeError:                             # cửa sổ đã đóng
            pass

    def disconnect_now(self):
        self.gen += 1
        self.q.put(None)
        self.online = False
        self.tree.clear()
        self.b_go.setText("Kết nối")
        self._say("Chưa kết nối")
        self.changed.emit()

    def _say(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet("color:#f0a09c" if bad else "color:#9a9a9a")

    # ------------------------------------------------------------ cây thư mục
    def _item(self, parent, name, path):
        it = QTreeWidgetItem(parent, [name])
        it.setIcon(0, icon("folder", 16))
        it.setData(0, PATH, path)
        it.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        return it

    def _expand(self, it):
        if not it.data(0, LOADED):
            it.setData(0, LOADED, True)
            self._say("Đang đọc " + it.data(0, PATH))
            self.q.put(it.data(0, PATH))

    def _find(self, path):
        todo = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        for it in todo:
            if it.data(0, PATH) == path:
                return it
            todo += [it.child(i) for i in range(it.childCount())]
        return None

    def _got(self, gen, path, res):
        if gen != self.gen:
            return
        if not path:                                     # kết quả đăng nhập
            if not isinstance(res, str) or not res.startswith("/"):
                self.b_go.setText("Kết nối")
                self._say(str(res), True)
                return
            self.online = True
            self.b_go.setText("Ngắt")
            root = self._item(self.tree, self.host.text().strip(), "/")
            if self.want == "/" and res != "/":
                self.want = res                          # máy chủ đưa thẳng vào thư mục riêng của tài khoản
            self.tree.setCurrentItem(root)
            root.setExpanded(True)
            return
        it = self._find(path)
        if it is None:
            return
        if isinstance(res, str):
            it.setData(0, LOADED, False)
            it.setExpanded(False)
            self._say(f"Không đọc được {path}: {res}", True)
            return
        for e in res:
            if e.is_dir and not e.name.startswith("."):
                self._item(it, e.name, path.rstrip("/") + "/" + e.name)
        if not it.childCount():
            it.setChildIndicatorPolicy(QTreeWidgetItem.DontShowIndicator)
        n = sum(1 for e in res if not e.is_dir and e.name.lower().endswith(ftp_in.EXTS))
        it.setText(0, f"{it.text(0).split('   (')[0]}   ({n} ảnh)" if n else it.text(0).split("   (")[0])
        self._say(f"Đã kết nối {self.host.text().strip()}")
        self._toward(it)
        self.changed.emit()

    def _toward(self, it):
        """Lần theo thư mục đã chọn lần trước, mở từng cấp tới nơi."""
        want = self.want.rstrip("/") + "/"
        for i in range(it.childCount()):
            c = it.child(i)
            p = c.data(0, PATH)
            if want.startswith(p.rstrip("/") + "/"):
                self.tree.setCurrentItem(c)
                self.tree.scrollToItem(c)
                if p.rstrip("/") + "/" == want:
                    self.want = "/"
                c.setExpanded(True)
                return

    def selected(self):
        """Thư mục đang chọn trên máy chủ, "" khi chưa kết nối."""
        it = self.tree.currentItem()
        return it.data(0, PATH) if self.online and it is not None else ""

    def closing(self):
        self.gen += 1
        self.q.put(None)
