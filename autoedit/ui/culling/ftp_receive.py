"""Nhận ảnh từ máy chủ FTP vào thẳng app: hộp thiết lập và phần chạy nền (mixin của MainWindow)."""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSpinBox, QVBoxLayout)

from autoedit.library import cards, copier, ftp_in
from autoedit.ui.common import theme
from autoedit.ui.common.shell import preset_combo
from autoedit.ui.culling.ftp_browser import FtpBrowser

OLD = [(True, "Chỉ tải ảnh gửi lên từ lúc này"), (False, "Tải cả ảnh đã có sẵn trong thư mục")]


class _Sig(QObject):
    event = Signal(object, str, object)


class FtpReceiveDialog(QDialog):
    """accept() = bấm Bắt đầu nhận: self.values() cho MainWindow.start_ftp_in."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        c = main.ftp_in_cfg()
        self.setWindowTitle("Nhận ảnh từ máy chủ FTP")
        theme.style_dialog(self)
        self.setMinimumWidth(620)
        self.resize(640, 700)
        lay = QVBoxLayout(self)
        g = QGroupBox("Máy chủ")
        gl = QVBoxLayout(g)
        up = main.cfg.get("ftp") or {}
        self.br = FtpBrowser(c.get("server") or up, c.get("remote", "/"))
        self.br.changed.connect(self._sync)
        gl.addWidget(self.br, 1)
        lay.addWidget(g, 1)
        self._ui_options(c, main, lay)
        note = QLabel("Ảnh về tới đâu hiện trong lưới tới đó. Chỉ đọc máy chủ, không xoá hay sửa gì trên đó. "
                      "Mật khẩu lưu dạng chữ thường trong config.json trên máy này.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        lay.addWidget(note)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#f0a09c")
        lay.addWidget(self.warn)
        self._ui_buttons(main, lay)
        self._sync()
        if self.br.server()["host"]:
            QTimer.singleShot(0, self.br.connect_now)

    def _ui_options(self, c, main, lay):
        """Nơi lưu, tải ảnh nào, nhịp xem ảnh mới, preset khi nhập."""
        f = QFormLayout()
        self.l_remote = QLabel()
        f.addRow("Lấy ảnh từ:", self.l_remote)
        self.k_deep = QCheckBox("Lấy cả thư mục con (mỗi máy ảnh một thư mục)")
        self.k_deep.setChecked(c.get("deep", True))
        f.addRow("", self.k_deep)
        self.e_dst = QLineEdit(c.get("dest") or main.ingest_dest())
        self.e_dst.textChanged.connect(self._sync)
        b = QPushButton("Chọn...")
        b.setAutoDefault(False)
        b.clicked.connect(self._pick)
        h = QHBoxLayout()
        h.addWidget(self.e_dst, 1)
        h.addWidget(b)
        f.addRow("Lưu vào:", h)
        self.c_old = QComboBox()
        for k, t in OLD:
            self.c_old.addItem(t, k)
        self.c_old.setCurrentIndex(max(0, self.c_old.findData(c.get("only_new", True))))
        f.addRow("Tải:", self.c_old)
        self.s_every, self.s_conns = QSpinBox(), QSpinBox()
        self.s_every.setRange(1, 60)
        self.s_every.setSuffix(" giây")
        self.s_every.setValue(int(c.get("every", 3)))
        self.s_conns.setRange(1, 5)
        self.s_conns.setSuffix(" ảnh")
        self.s_conns.setValue(int(c.get("conns", 3)))
        self.s_conns.setToolTip("Máy chủ báo quá nhiều kết nối thì giảm xuống")
        h = QHBoxLayout()
        for s, t in ((self.s_every, "một lần, tải cùng lúc"), (self.s_conns, "")):
            s.setButtonSymbols(QSpinBox.NoButtons)
            s.setFixedWidth(72)
            h.addWidget(s)
            if t:
                h.addWidget(QLabel(t))
        h.addStretch(1)
        f.addRow("Xem ảnh mới mỗi:", h)
        self.c_preset = preset_combo(main, main.ingest_preset())
        self.c_preset.activated.connect(lambda _i: main.set_ingest_preset(self.c_preset.currentData()))
        f.addRow("Áp preset Develop:", self.c_preset)
        lay.addLayout(f)

    def _ui_buttons(self, main, lay):
        """Dừng nhận, Đóng, Bắt đầu nhận."""
        h = QHBoxLayout()
        self.b_stop = QPushButton("Dừng nhận")
        self.b_stop.setAutoDefault(False)
        self.b_stop.clicked.connect(self._stop)
        self.b_stop.setVisible(main.ftp_in is not None)
        h.addWidget(self.b_stop)
        h.addStretch(1)
        b = QPushButton("Đóng")
        b.setAutoDefault(False)
        b.clicked.connect(self._close)
        h.addWidget(b)
        self.b_go = QPushButton("Bắt đầu nhận")
        self.b_go.setObjectName("primary")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self.accept)
        h.addWidget(self.b_go)
        lay.addLayout(h)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu ảnh", self.e_dst.text())
        if d:
            self.e_dst.setText(os.path.normpath(d))

    def _sync(self):
        if not hasattr(self, "b_go"):
            return
        remote, dst = self.br.selected(), self.e_dst.text().strip()
        self.l_remote.setText(remote or "Kết nối rồi chọn một thư mục ở cây bên trên")
        bad = "" if os.path.isabs(dst) else "Hãy chọn thư mục lưu ảnh trên máy."
        if not bad and cards.card_of(dst):
            bad = "Nơi lưu đang nằm trên thẻ nhớ. Hãy chọn thư mục trên máy."
        self.warn.setText(bad if remote else "")
        self.b_go.setEnabled(bool(remote) and not bad)

    def values(self):
        old = self.main.ftp_in_cfg()
        return {"server": self.br.server(), "remote": self.br.selected() or old.get("remote", "/"), "dest": self.e_dst.text().strip(),
                "deep": self.k_deep.isChecked(), "only_new": self.c_old.currentData(), "every": self.s_every.value(), "conns": self.s_conns.value()}

    def _stop(self):
        self.main.stop_ftp_in()
        self.b_stop.hide()

    def _close(self):
        self.main.cfg["ftp_in"] = self.values()
        self.main.save_cfg()
        self.reject()

    def accept(self):
        if self.b_go.isEnabled():
            self.main.cfg["ftp_in"] = self.values()
            self.main.save_cfg()
            super().accept()

    def done(self, r):
        self.br.closing()
        super().done(r)


class FtpInMixin:
    def setup_ftp_in(self):
        self.ftp_in, self.ftp_ready, self.ftp_state = None, set(), ""
        self.fin_sig = _Sig(self)
        self.fin_sig.event.connect(self._ftp_in_event)
        self.fin_timer = QTimer(self)                    # ảnh về dồn dập: gom lại, mỗi 0,3 giây đưa vào lưới một lần
        self.fin_timer.setSingleShot(True)
        self.fin_timer.setInterval(300)
        self.fin_timer.timeout.connect(self._ftp_in_show)

    def ftp_in_cfg(self):
        return self.cfg.setdefault("ftp_in", {})

    def _ftp_book(self):
        return os.path.join(self.preset_dir, "da_nhan_ftp.txt")

    def ftp_book(self):
        """Sổ ảnh đã nhận từ máy chủ {khoá: file ở máy}."""
        return dict(self.ftp_in.seen) if self.ftp_in is not None else ftp_in.load_seen(self._ftp_book())

    def receive_ftp(self, _checked=False):
        """Menu File > Nhận ảnh từ máy chủ FTP..."""
        d = FtpReceiveDialog(self)
        if d.exec():
            self.start_ftp_in(d.values())

    def toggle_ftp_in(self, on):
        """Bật / tắt nhanh theo thiết lập lần trước."""
        c = self.ftp_in_cfg()
        if not on:
            self.stop_ftp_in()
        elif c.get("dest") and (c.get("server") or {}).get("host"):
            self.start_ftp_in(c)
        else:
            self.act_ftp_in.setChecked(False)
            self.receive_ftp()

    def watch_into(self, folder, who):
        """Chuẩn bị thư mục sắp có ảnh đổ vào: tạo nếu chưa có, mở trong app, bật Live Ingest. -> đường dẫn, None nếu không tạo được."""
        dst = os.path.normpath(folder)
        try:
            os.makedirs(dst, exist_ok=True)
        except OSError as e:
            self.log(f"{who}: không tạo được thư mục {dst} ({e})")
            return None
        if self.catalog and copier.inside(dst, self.catalog.folder):
            self.act_live.setChecked(True)
        else:
            self.open_folder(dst)
        return dst

    def start_ftp_in(self, c):
        self.stop_ftp_in()
        dst = self.watch_into(c["dest"], "Nhận ảnh FTP")
        if dst is None:
            self._ftp_in_mark(False)
            return
        self._act("fin").update(total=0, done=0, err=0, cancel=0)
        p = ftp_in.Puller({**c, "dest": dst}, None, ftp_in.load_seen(self._ftp_book()))
        p.on_event = lambda kind, data: self._ftp_in_emit(p, kind, data)
        self.ftp_in = p
        p.start()
        self._ftp_in_mark(True)
        self.log(f"Nhận ảnh FTP: {c['server']['host']}{c.get('remote', '/')} → {dst}")

    def _ftp_in_emit(self, p, kind, data):
        try:
            self.fin_sig.event.emit(p, kind, data)
        except RuntimeError:                             # app đang đóng
            pass

    def _ftp_in_mark(self, on):
        a = self.act_ftp_in
        a.blockSignals(True)
        a.setChecked(on)
        a.blockSignals(False)

    def stop_ftp_in(self, wait=False):
        p, self.ftp_in = self.ftp_in, None
        self.ftp_state = ""
        if p is None:
            return
        p.stop()
        if wait:
            p.join(12)
        ftp_in.save_seen(self._ftp_book(), dict(p.seen))
        self._ftp_in_mark(False)
        c = self._act("fin")
        c["cancel"] += max(0, c["total"] - c["done"])
        c["done"] = c["total"]
        self._act_kick()
        self.log(f"Đã dừng nhận ảnh FTP, tải được {p.done - p.failed} ảnh")
        if self.tether is not None and self.tether.o["source"] == "ftp":
            self.stop_tether()

    def _ftp_in_event(self, p, kind, data):
        if p is not self.ftp_in:
            return
        if kind == "state":
            if data != self.ftp_state:
                self.log("Nhận ảnh FTP: " + data)
            self.ftp_state = data
            self.update_status()
            if p.fatal:
                self.stop_ftp_in()
        elif kind == "count":
            c = self._act("fin")
            if c["done"] >= c["total"]:                  # đợt trước xong rồi: đếm lại từ đầu cho đợt mới
                self.fin_base = data[0] if data[0] < data[1] else self.__dict__.get("fin_base", 0)
                c["err"] = 0
            base = self.__dict__.get("fin_base", 0)
            c.update(done=data[0] - base, total=data[1] - base)
            self._act_kick()
        elif kind == "file":
            self.show_received(data)
        elif kind == "error":
            self._act("fin")["err"] += 1
            self.log("Nhận ảnh FTP LỖI " + data)

    def show_received(self, path):
        """Một ảnh đã nằm đủ trên đĩa: đưa vào lưới ở lượt gần nhất."""
        self.ftp_ready.add(path)
        if not self.fin_timer.isActive():
            self.fin_timer.start()

    def _ftp_in_show(self):
        """Đưa ảnh vừa về vào lưới ngay, không đợi Live Ingest xem cỡ file hai lần."""
        if self.ftp_in is not None:
            ftp_in.save_seen(self._ftp_book(), dict(self.ftp_in.seen))
        if self.catalog is None:
            self.ftp_ready.clear()
        elif self.act_live.isChecked():
            self.poll_ingest()
            if self.ftp_ready:
                self.fin_timer.start()                   # lượt quét trước chưa xong, hoặc còn ảnh chưa vào lưới
