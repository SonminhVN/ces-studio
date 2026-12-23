"""Khối chọn thư mục trên máy chủ FTP: điền máy chủ, bấm Kết nối, cây thư mục hiện ra và mở dần từng nhánh."""
from __future__ import annotations

import queue
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTreeWidget,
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

    def __init__(self, server, remote="/", compact=False):
        """compact: nối xong thì giấu phần điền máy chủ, nhường chỗ cho cây thư mục."""
        super().__init__()
        self.gen, self.want, self.online, self.compact = 0, remote or "/", False, compact
        self.q, self.sig, self.live = queue.Queue(), _Sig(self), {}
        self.sig.got.connect(self._got)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.form = QWidget()
        g = QVBoxLayout(self.form)
        g.setContentsMargins(0, 2, 0, 0)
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
        heads = QLabel("Máy chủ:"), QLabel("Tài khoản:")
        for row in ((heads[0], self.host, QLabel("Cổng:"), self.port), (heads[1], self.user, QLabel("Mật khẩu:"), self.pw)):
            h = QHBoxLayout()
            for w in row:
                h.addWidget(w, isinstance(w, QLineEdit))
            g.addLayout(h)
        for w in heads:
            w.setMinimumWidth(heads[1].sizeHint().width())
        self.l_on = QLabel()
        lay.addWidget(self.form)
        h = QHBoxLayout()
        for w in (self.tls, self.pasv, *((self.keep,) if LITE else ()), self.l_on):
            h.addWidget(w)
        h.addStretch(1)
        h.addWidget(self.b_go)
        lay.addLayout(h)
        self._fold()
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(150)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.itemExpanded.connect(self._expand)
        self.tree.itemClicked.connect(lambda *_: setattr(self, "want", "/"))      # đã tự chọn: thôi lần theo thư mục cũ
        self.tree.currentItemChanged.connect(lambda *_: self.changed.emit())
        lay.addWidget(self.tree, 1)
        self.status = QLabel("Chưa kết nối")
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.status.setMinimumHeight(34)                 # câu báo lỗi dài hai dòng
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
        now = {"host": self.host.text().strip(), "port": self.port.value(), "user": self.user.text().strip(), "password": self.pw.text(),
               "tls": self.tls.isChecked(), "passive": self.pasv.isChecked(), "timeout": 20, **({"keep": self.keep.isChecked()} if LITE else {})}
        return {**now, "encoding": self.live["encoding"]} if self.live.get("encoding") and self.live["host"] == now["host"] else now

    def toggle(self):
        if self.online or self.b_go.text() == "Huỷ":
            self.disconnect_now()
        else:
            self.connect_now()

    def connect_now(self):
        self.disconnect_now()
        self.gen += 1
        self.live = {}
        gen, server, q = self.gen, self.server(), queue.Queue()
        self.live = server                               # Remote ghi vào đây nếu máy chủ không dùng UTF-8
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
        self._fold()
        self.tree.clear()
        self.b_go.setText("Kết nối")
        self._say("Chưa kết nối")
        self.changed.emit()

    def _fold(self):
        """Đang nối thì ở dạng gọn chỉ còn tên máy chủ và nút Ngắt."""
        slim = self.compact and self.online
        for w in (self.form, self.tls, self.pasv, *((self.keep,) if LITE else ())):
            w.setVisible(not slim)
        self.l_on.setVisible(slim)
        s = self.server() if slim else {}
        self.l_on.setText(f"{s['user'] or 'khách'} @ {s['host']}" if slim else "")

    def _say(self, text, bad=False):
        self.status.setText(text)
        self.status.setStyleSheet("color:#f0a09c" if bad else "color:#9a9a9a")

    # ------------------------------------------------------------ cây thư mục
    def _item(self, parent, name, path):
        it = QTreeWidgetItem(parent, [ftp_in.readable(name)])
        it.setIcon(0, icon("folder", 16))
        it.setData(0, PATH, path)
        it.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        return it

    def _expand(self, it):
        if not it.data(0, LOADED):
            it.setData(0, LOADED, True)
            self._say("Đang đọc " + ftp_in.readable(it.data(0, PATH)))
            self.q.put(it.data(0, PATH))

    def _find(self, path):
        todo = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        for it in todo:
            if it.data(0, PATH) == path:
                return it
            todo += [it.child(i) for i in range(it.childCount())]
        return None

    def _got(self, gen, path, res):
        """Nhận danh sách một thư mục từ luồng FTP và điền vào cây."""
        if gen != self.gen:
            return
        if not path:                                     # kết quả đăng nhập
            if not isinstance(res, str) or not res.startswith("/"):
                self.b_go.setText("Kết nối")
                self._say(str(res), True)
                return
            self.online = True
            self._fold()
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
            self.want = "/"
            self._say(f"Không đọc được {ftp_in.readable(path)}: {res}", True)
            self.changed.emit()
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
        self.want = "/"                                  # thư mục cũ không còn

    def selected(self):
        """Thư mục đang chọn trên máy chủ, "" khi chưa kết nối."""
        it = self.tree.currentItem()
        return it.data(0, PATH) if self.online and it is not None else ""

    def opening(self):
        """Còn đang nối, hoặc đang lần tới thư mục đã chọn lần trước."""
        return self.b_go.text() == "Huỷ" or self.online and self.want != "/"

    def closing(self):
        self.gen += 1
        self.q.put(None)
