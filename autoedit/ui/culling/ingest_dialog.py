"""Cửa sổ Ingest (bố cục như Photo Mechanic): nguồn, nơi lưu, lọc file, caption, đổi tên, và xem trước nơi ảnh sẽ nằm."""
from __future__ import annotations

import copy
import os
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QVBoxLayout)

from autoedit.library import cards, copier, ftp_in, ingest, iptc
from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon
from autoedit.ui.common.shell import preset_combo
from autoedit.ui.culling.ftp_browser import FtpBrowser

FROM = [("disks", "Thẻ nhớ"), ("folders", "Thư mục"), ("ftp", "Máy chủ FTP"), ("sel", "Ảnh đang chọn")]
OPEN = [("during", "Mở lưới ngay khi bắt đầu chép"), ("after", "Mở lưới sau khi chép xong"), ("no", "Không mở lưới")]
DATE_LABEL = {"%Y%m%d": "20261223", "%Y-%m-%d": "2026-12-23", "%d-%m-%Y": "23-12-2026", "%Y/%m/%d": "2026 / 12 / 23"}
DEFAULTS = {"from": "disks", "folders": [], "structure": "flat", "into": "dated", "date_fmt": "%Y%m%d", "folder_name": "", "dest": "",
            "dest2_on": False, "dest2": "", "lock": "all", "kind": "all", "only_new": True, "iptc_on": False, "iptc_tpl": "",
            "rename_on": False, "rename": "{ngay}_{so}", "start": 1, "open": "during", "auto": False, "watch": True}


def gb(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def fill_combo(c, rows, cur):
    for k, t in rows:
        c.addItem(t, k)
    c.setCurrentIndex(max(0, c.findData(cur)))
    return c


class _Sig(QObject):
    done = Signal(int, object, object)           # lượt đếm, [Shot], số ảnh cũ được bỏ qua hoặc chuỗi lỗi
    seen = Signal(int, int)                      # lượt đếm, số ảnh đã thấy


class TemplateDialog(QDialog):
    """Sửa mẫu caption (IPTC) dùng khi Ingest và trong cửa sổ Caption."""

    def __init__(self, parent, main, name=""):
        super().__init__(parent)
        self.main, self.name = main, name
        self.setWindowTitle("Mẫu caption (IPTC)")
        theme.style_dialog(self)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.e_name = QLineEdit(name)
        self.e_name.setPlaceholderText("vd: Giải futsal 2026")
        f.addRow("Tên mẫu:", self.e_name)
        vals = (main.cfg.get("caption_templates") or {}).get(name) or {}
        self.w = {}
        for k, (label, *_r) in iptc.FIELDS.items():
            e = self.w[k] = QPlainTextEdit(vals.get(k, "")) if k == "caption" else QLineEdit(vals.get(k, ""))
            if k == "caption":
                e.setTabChangesFocus(True)
                e.setFixedHeight(84)
            f.addRow(label + ":", e)
        lay.addLayout(f)
        note = QLabel("Biến thay theo từng ảnh: " + " · ".join(f"{k} {t}" for k, t in iptc.VARS[:4]))
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Lưu mẫu")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def accept(self):
        name = self.e_name.text().strip()
        vals = {k: (e.toPlainText() if k == "caption" else e.text()).strip() for k, e in self.w.items()}
        if not name:
            self.e_name.setFocus()
            return
        self.main.cfg.setdefault("caption_templates", {})[name] = {k: v for k, v in vals.items() if v}
        self.main.save_cfg()
        self.name = name
        super().accept()


class IngestDialog(QDialog):
    """accept() = bấm Ingest: self.shots và self.options() cho MainWindow.run_ingest."""

    def __init__(self, main, source="", card="", files=None):
        """source: thư mục nguồn chọn sẵn · card: gốc thẻ nhớ vừa nhận ra · files: ảnh đang chọn trong lưới."""
        super().__init__(main)
        self.main, self.card, self.sel_files = main, card, files or []
        self.shots, self.old, self.gen, self.counting, self.open_card = [], 0, 0, True, False
        self.server, self.at, self.fail = None, "", ""   # khi nguồn là FTP: máy chủ, thư mục đang chọn, lỗi lúc đếm
        self.setWindowTitle("Ingest: chép ảnh vào máy")
        theme.style_dialog(self)
        self.sig = _Sig(self)
        self.sig.done.connect(self._counted)
        self.sig.seen.connect(lambda gen, n: gen == self.gen and self.counting and self.l_size.setText(f"Đang đếm ảnh trên máy chủ: {n}"))
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._count)
        o = {**DEFAULTS, **main.ingest_cfg()}
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        if card and source:
            lay.addLayout(self._card_note(card))
        cols = QHBoxLayout()
        cols.setSpacing(14)
        cols.addLayout(self._left(o), 1)
        cols.addLayout(self._right(o), 1)
        lay.addLayout(cols)
        lay.addWidget(self._foot())
        lay.addLayout(self._buttons())
        self.setMinimumWidth(860)
        if files:
            o["from"] = "sel"
        elif source:
            o["from"] = "disks" if card and copier.inside(card, source) else "folders"
            if o["from"] == "folders":
                o["folders"] = [source]
        elif card or o["from"] == "sel" or (o["from"] == "folders" and not o["folders"]):
            o["from"] = "disks"
        self.folders = [d for d in o["folders"] if os.path.isdir(d)]
        self.r_from[o["from"]].setChecked(True)
        self._fill_sources()
        self._sync()

    # ------------------------------------------------------------ các phần
    def _card_note(self, card):
        h = QHBoxLayout()
        t = QLabel(f"Thư mục bạn chọn nằm trên thẻ nhớ <b>{cards.label(card)}</b>. Chép ảnh vào máy rồi làm việc sẽ nhanh và an toàn hơn.")
        t.setWordWrap(True)
        t.setStyleSheet("background:#25384c;color:#dce9f7;padding:8px 10px;border-radius:5px")
        h.addWidget(t, 1)
        b = QPushButton("Mở thẳng trên thẻ")
        b.setAutoDefault(False)
        b.setToolTip("Không chép, làm việc trực tiếp với ảnh trên thẻ. Sao, cờ và chỉnh màu cũng ghi lên thẻ.")
        b.clicked.connect(self._straight)
        h.addWidget(b)
        return h

    def _left(self, o):
        v = QVBoxLayout()
        g = QGroupBox("Nguồn")
        gl = QVBoxLayout(g)
        h = QHBoxLayout()
        self.r_from, group = {}, QButtonGroup(self)
        for k, t in FROM:
            r = self.r_from[k] = QRadioButton(t)
            group.addButton(r)
            r.toggled.connect(lambda on: on and self._fill_sources())
            h.addWidget(r)
        self.r_from["sel"].setEnabled(bool(self.sel_files))
        h.addStretch(1)
        gl.addLayout(h)
        self.list = QListWidget()
        self.list.setMinimumHeight(118)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.itemChanged.connect(lambda _i: self.recount())
        gl.addWidget(self.list, 1)
        h = QHBoxLayout()
        self.b_add = QPushButton("Thêm...")
        self.b_add.clicked.connect(self._add)
        self.b_del = QPushButton("Bỏ")
        self.b_del.clicked.connect(self._remove)
        for b in (self.b_add, self.b_del):
            b.setAutoDefault(False)
            h.addWidget(b)
        h.addStretch(1)
        gl.addLayout(h)
        c, up = o.get("ftp") or {}, self.main.cfg.get("ftp") or {}
        self.br = FtpBrowser(c.get("server") or self.main.ftp_in_cfg().get("server") or up, c.get("remote", "/"), compact=True)
        self.br.changed.connect(self._ftp_moved)
        self.k_deep = QCheckBox("Lấy cả ảnh trong thư mục con")
        self.k_deep.setChecked(c.get("deep", True))
        self.k_deep.toggled.connect(lambda _c: self.recount())
        self.l_pw = QLabel("Mật khẩu lưu dạng chữ thường trong config.json")
        self.l_pw.setToolTip("File cài đặt trên máy này. Đừng gửi file đó cho người khác. App chỉ đọc máy chủ, không xoá hay sửa gì trên đó.")
        self.l_pw.setStyleSheet("color:#8a8a8a")
        gl.addWidget(self.br, 1)
        gl.addWidget(self.l_pw)
        gl.addWidget(self.k_deep)
        self.k_new = QCheckBox("Chỉ chép ảnh chưa nhập lần nào")
        self.k_new.setToolTip("App nhớ ảnh đã nhập, nên cắm lại thẻ cũ thì chỉ chép phần chụp thêm.")
        self.k_new.setChecked(o["only_new"])
        self.k_new.toggled.connect(lambda _c: self.recount())
        self.k_auto = QCheckBox("Tự chép ngay khi cắm thẻ, không hỏi")
        self.k_auto.setToolTip("Cắm thẻ vào là app chép theo đúng các mục đang chọn ở đây.")
        self.k_auto.setChecked(o["auto"])
        gl.addWidget(self.k_new)
        gl.addWidget(self.k_auto)
        v.addWidget(g, 1)
        f = QFormLayout()
        self.c_struct = fill_combo(QComboBox(), ingest.STRUCT, o["structure"])
        f.addRow("Thư mục con ở nguồn:", self.c_struct)
        self.c_into = fill_combo(QComboBox(), ingest.INTO, o["into"])
        f.addRow("Chép ảnh:", self.c_into)
        self.c_date = fill_combo(QComboBox(), [(k, DATE_LABEL[k]) for k in ingest.DATE_FORMATS], o["date_fmt"])
        self.e_name = QLineEdit(o["folder_name"])
        self.e_name.setPlaceholderText("Tên thư mục, vd: Chung kết futsal")
        h = QHBoxLayout()
        h.addWidget(self.c_date)
        h.addWidget(self.e_name, 1)
        f.addRow("Tên thư mục:", h)
        v.addLayout(f)
        for c in (self.c_struct, self.c_into, self.c_date):
            c.currentIndexChanged.connect(self._sync)
        self.e_name.textChanged.connect(self._sync)
        return v

    def _path_row(self, text, title):
        e = QLineEdit(text)
        b = QPushButton("Chọn...")
        b.setAutoDefault(False)

        def pick():
            d = QFileDialog.getExistingDirectory(self, title, e.text())
            if d:
                e.setText(os.path.normpath(d))
        b.clicked.connect(pick)
        e.textChanged.connect(self._sync)
        return e, b

    def _right(self, o):
        v = QVBoxLayout()
        g = QGroupBox("Nơi lưu")
        gl = QGridLayout(g)
        dest = o["dest"] or self.main.ingest_dest()
        self.e_dst, b1 = self._path_row(dest, "Chọn thư mục đích")
        self.k_dst2 = QCheckBox("Bản sao:")
        self.k_dst2.setToolTip("Ghi thêm một bản sang nơi thứ hai (ổ cứng ngoài, ổ mạng) ngay lúc chép.")
        self.k_dst2.setChecked(o["dest2_on"])
        self.e_dst2, self.b_dst2 = self._path_row(o["dest2"], "Chọn nơi lưu bản sao")
        gl.addWidget(QLabel("Chính:"), 0, 0)
        gl.addWidget(self.e_dst, 0, 1)
        gl.addWidget(b1, 0, 2)
        gl.addWidget(self.k_dst2, 1, 0)
        gl.addWidget(self.e_dst2, 1, 1)
        gl.addWidget(self.b_dst2, 1, 2)
        self.k_dst2.toggled.connect(self._sync)
        v.addWidget(g)
        self.c_lock = fill_combo(QComboBox(), ingest.LOCK, o["lock"])
        self.c_lock.setToolTip("Ảnh bạn bấm khoá (Protect) trên máy ảnh. Ảnh khoá vào app được Tag sẵn.")
        self.c_kind = fill_combo(QComboBox(), ingest.KIND, o["kind"])
        f = QFormLayout()
        f.addRow("Lọc file:", self.c_lock)
        f.addRow("", self.c_kind)
        for c in (self.c_lock, self.c_kind):
            c.currentIndexChanged.connect(lambda _i: self.recount())
        self.k_iptc = QCheckBox("Ghi caption theo mẫu:")
        self.k_iptc.setChecked(o["iptc_on"])
        self.k_iptc.toggled.connect(self._sync)
        self.c_tpl = QComboBox()
        self._templates(o["iptc_tpl"])
        f.addRow(self.k_iptc, self.c_tpl)
        self.k_ren = QCheckBox("Đổi tên ảnh thành:")
        self.k_ren.setToolTip("RAW, JPG và XMP của cùng một tấm luôn nhận chung một tên.")
        self.k_ren.setChecked(o["rename_on"])
        self.k_ren.toggled.connect(self._sync)
        self.e_ren = QLineEdit(o["rename"])
        self.e_ren.textChanged.connect(self._sync)
        f.addRow(self.k_ren, self.e_ren)
        self.s_start = QSpinBox()
        self.s_start.setRange(0, 999999)
        self.s_start.setButtonSymbols(QSpinBox.NoButtons)
        self.s_start.setValue(int(o["start"]))
        self.s_start.valueChanged.connect(self._sync)
        self.l_ren = QLabel()
        self.l_ren.setStyleSheet("color:#9a9a9a")
        h = QHBoxLayout()
        h.addWidget(self.s_start)
        h.addWidget(self.l_ren, 1)
        f.addRow("Số bắt đầu:", h)
        self.c_preset = preset_combo(self.main, self.main.ingest_preset())
        self.c_preset.activated.connect(lambda _i: self.main.set_ingest_preset(self.c_preset.currentData()))
        f.addRow("Áp preset Develop:", self.c_preset)
        self.c_open = fill_combo(QComboBox(), OPEN, o["open"])
        f.addRow("Lưới ảnh:", self.c_open)
        v.addLayout(f)
        v.addStretch(1)
        return v

    def _foot(self):
        g = QGroupBox("Sẽ chép")
        f = QFormLayout(g)
        self.l_path, self.l_size = QLabel(), QLabel()
        for w in (self.l_path, self.l_size):
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
            w.setWordWrap(True)
        f.addRow("Tới:", self.l_path)
        f.addRow("Số ảnh:", self.l_size)
        return g

    def _buttons(self):
        h = QHBoxLayout()
        self.b_set = QPushButton()
        self.b_set.setIcon(icon("bolt", 16))
        self.b_set.setToolTip("Lưu cả cửa sổ này thành một bộ thiết lập để lần sau chọn lại một lần bấm")
        self.b_set.setMenu(QMenu(self.b_set))
        self.b_set.menu().aboutToShow.connect(self._fill_sets)
        self.b_var = QPushButton("Biến...")
        self.b_var.setToolTip("Chèn tên máy, ngày chụp, số thứ tự... vào ô đang gõ (đổi tên ảnh hoặc tên thư mục)")
        m = QMenu(self.b_var)
        for k, t in ingest.VARS:
            m.addAction(f"{k}    {t}").triggered.connect(lambda _c=False, k=k: self._insert(k))
        self.b_var.setMenu(m)
        self.b_tpl = QPushButton("Mẫu caption...")
        self.b_tpl.setToolTip("Sửa mẫu đang chọn, hoặc tạo mẫu mới")
        self.b_tpl.clicked.connect(self._edit_template)
        for b in (self.b_set, self.b_var, self.b_tpl):
            b.setAutoDefault(False)
            h.addWidget(b)
        h.addStretch(1)
        self.b_close = QPushButton("Đóng")
        self.b_close.setToolTip("Nhớ các mục đã chọn, không chép")
        self.b_close.clicked.connect(self._close)
        self.b_cancel = QPushButton("Huỷ")
        self.b_cancel.setToolTip("Đóng và bỏ các thay đổi")
        self.b_cancel.clicked.connect(self.reject)
        self.b_go = QPushButton("Ingest")
        self.b_go.setObjectName("primary")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self.accept)
        for b in (self.b_close, self.b_cancel):
            b.setAutoDefault(False)
        for b in (self.b_close, self.b_cancel, self.b_go):
            b.setMinimumWidth(92)
            h.addWidget(b)
        self._last_edit = self.e_ren
        self.e_ren.installEventFilter(self)
        self.e_name.installEventFilter(self)
        return h

    def eventFilter(self, obj, e):
        if e.type() == e.Type.FocusIn:
            self._last_edit = obj
        return super().eventFilter(obj, e)

    # ------------------------------------------------------------ nguồn
    def _from(self):
        return next(k for k, r in self.r_from.items() if r.isChecked())

    def _fill_sources(self):
        """Điền danh sách nguồn theo loại đang chọn: thẻ nhớ đang cắm, thư mục đã thêm, hoặc ảnh đang chọn trong lưới."""
        kind = self._from()
        self.list.blockSignals(True)
        self.list.clear()
        if kind == "disks":
            found = cards.cards()
            rows = [(r, cards.label(r), not self.card or r == self.card) for r in found]
            if not rows:
                self.list.addItem("Chưa thấy thẻ nhớ. Cắm thẻ vào, danh sách tự cập nhật.")
                self.list.item(0).setFlags(Qt.NoItemFlags)
        elif kind == "folders":
            rows = [(d, d, True) for d in self.folders]
            if not rows:
                self.list.addItem("Bấm Thêm... để chọn thư mục ảnh.")
                self.list.item(0).setFlags(Qt.NoItemFlags)
        else:
            rows = []
            if kind == "sel":
                self.list.addItem(f"{len(self.sel_files)} file của ảnh đang chọn trong lưới")
        for path, text, on in rows:
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, path)
            it.setToolTip(path)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if on else Qt.Unchecked)
            self.list.addItem(it)
        self.list.blockSignals(False)
        for b in (self.b_add, self.b_del):
            b.setEnabled(kind == "folders")
        ftp = kind == "ftp"
        for w in (self.list, self.b_add, self.b_del, self.k_auto):
            w.setVisible(not ftp)
        for w in (self.br, self.l_pw, self.k_deep):
            w.setVisible(ftp)
        if ftp and not self.br.online and not self.br.opening() and self.br.server()["host"]:
            self.br.connect_now()
        self.recount()

    def _ftp_moved(self):
        """Chọn thư mục khác trên máy chủ, hoặc vừa nối / ngắt."""
        at = "" if self.br.opening() else self.br.selected()
        if at != self.at:
            self.at = at
            if self._from() == "ftp":
                self.recount()
        else:
            self._sync()

    def cards_changed(self):
        """Thẻ vừa cắm thêm lúc cửa sổ đang mở."""
        if self._from() == "disks":
            self._fill_sources()

    def _add(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục ảnh nguồn", self.folders[-1] if self.folders else "")
        if d:
            d = os.path.normpath(d)
            self.folders = [x for x in self.folders if x != d] + [d]
            self._fill_sources()

    def _remove(self):
        it = self.list.currentItem()
        if it is not None and it.data(Qt.UserRole) in self.folders:
            self.folders.remove(it.data(Qt.UserRole))
            self._fill_sources()

    def sources(self):
        if self._from() == "sel":
            return list(self.sel_files)
        rows = [self.list.item(i) for i in range(self.list.count())]
        return [r.data(Qt.UserRole) for r in rows if r.data(Qt.UserRole) and r.checkState() == Qt.Checked]

    # ------------------------------------------------------------ đếm ảnh (luồng nền)
    def recount(self):
        """Nguồn hoặc bộ lọc vừa đổi: đếm lại sau một nhịp (gõ, bấm liên tiếp chỉ đếm một lần)."""
        self.gen += 1                                    # kết quả lượt đếm trước không còn đúng
        self.counting = True
        self.timer.start()
        self._sync()

    def _count(self):
        """Quét nguồn ở luồng nền: ảnh nào sẽ chép, ảnh nào đã chép lần trước."""
        self.gen += 1
        gen, src, kind, lock, new = self.gen, self.sources(), self.c_kind.currentData(), self.c_lock.currentData(), self.k_new.isChecked()
        ledger, main, at, deep = self.main.ingest_ledger(), self.main, self.at, self.k_deep.isChecked()
        self.shots, self.old, self.fail = [], 0, ""
        self.server = server = self.br.server() if self._from() == "ftp" else None
        if server and not at:
            self.counting = False
            self._sync()
            return

        def send(sig, *a):
            try:
                sig.emit(gen, *a)
            except RuntimeError:                         # cửa sổ đã đóng
                pass

        def work():
            if server:
                try:
                    shots = ingest.scan_ftp(server, at, kind, deep, lambda: gen != self.gen, lambda n: send(self.sig.seen, n))
                except Exception as e:  # noqa: BLE001  (mọi lỗi mạng: báo ra màn hình)
                    send(self.sig.done, [], ftp_in.friendly(e))
                    return
                have = ingest.received(server, main.ftp_book())
            else:
                shots, have = ingest.scan(src, kind, lock, stop=lambda: gen != self.gen), lambda f: False
            keep = ingest.only_new(shots, ledger, have) if new else shots
            if keep and not server:
                ingest.read_times(keep[:1])
            send(self.sig.done, keep, len(shots) - len(keep))
        threading.Thread(target=work, daemon=True, name="ingest-scan").start()

    def _counted(self, gen, shots, old):
        if gen == self.gen:
            self.fail, self.old = (old, 0) if isinstance(old, str) else ("", old)
            self.shots, self.counting = shots, False
            self._sync()

    # ------------------------------------------------------------ đồng bộ giao diện
    def _sync(self, *_a):
        """Bật tắt các ô theo lựa chọn và viết lại dòng xem trước đường dẫn."""
        if not hasattr(self, "b_go"):                    # đang dựng cửa sổ
            return
        into, ftp = self.c_into.currentData(), self._from() == "ftp"
        self.c_lock.setEnabled(not ftp)                  # máy chủ không cho biết ảnh nào được khoá trong máy ảnh
        self.c_date.setEnabled(into in ("dated", "dated_named"))
        self.e_name.setEnabled(into in ("named", "dated_named"))
        for w in (self.e_dst2, self.b_dst2):
            w.setEnabled(self.k_dst2.isChecked())
        self.c_tpl.setEnabled(self.k_iptc.isChecked())
        for w in (self.e_ren, self.s_start):
            w.setEnabled(self.k_ren.isChecked())
        o = self.options()
        s = self.shots[0] if self.shots else ingest.Shot("100MSDCF", "DSC00123")
        n, size = len(self.shots), sum(x.size for x in self.shots)
        self.l_ren.setText(f"vd: {ingest.new_stem(s, o, 0, n or 1)}.jpg" if self.k_ren.isChecked() else "")
        path = os.path.join(o["dest"], ingest.subfolder(s, o, o["start"])) if o["dest"] else ""
        dated = ftp and path and into in ("dated", "dated_named")
        self.l_path.setText((os.path.normpath(path) if path else "Chưa chọn nơi lưu")
                            + ("   (tải về rồi chia lại theo ngày chụp ghi trong từng ảnh)" if dated else ""))
        old = f"  ·  {self.old} ảnh đã nhập trước đó được bỏ qua" if self.old else ""
        wait = "Đang đếm ảnh..." if self.counting else ""
        if ftp and not self.at:
            wait = "Đang nối máy chủ..." if self.br.opening() else "Nối máy chủ rồi chọn thư mục có ảnh"
        if wait or self.fail:
            self.l_size.setText(wait or f"Không đọc được thư mục này: {self.fail}")
            self.b_go.setEnabled(False)
            return
        text = f"{n} ảnh, {gb(size)}" if n else ("Không còn ảnh mới" if old else "Chưa có ảnh nào")
        bad = self._problem(o, size)
        self.l_size.setText(text + old + (f'<br><span style="color:#f0a09c">{bad}</span>' if bad and n else ""))
        self.b_go.setEnabled(bool(n) and not bad)

    def _problem(self, o, size):
        """Lý do chưa chép được, "" nếu ổn."""
        if not o["dest"] or not os.path.isabs(o["dest"]):
            return "Hãy chọn nơi lưu."
        if self.c_into.currentData() == "named" and not ingest.clean(o["folder_name"]):
            return "Hãy đặt tên thư mục."
        if cards.card_of(o["dest"]):
            return "Nơi lưu đang nằm trên thẻ nhớ. Hãy chọn thư mục trên máy."
        for d in self.sources():
            if os.path.isdir(d) and copier.inside(o["dest"], d):
                return "Nơi lưu nằm trong thư mục nguồn."
        if self.k_dst2.isChecked():
            if not o["dest2"] or not os.path.isabs(o["dest2"]):
                return "Hãy chọn nơi lưu bản sao, hoặc bỏ tích ô Bản sao."
            if copier.inside(o["dest2"], o["dest"]) and copier.inside(o["dest"], o["dest2"]):
                return "Nơi lưu bản sao trùng với nơi lưu chính."
        for d, name in ((o["dest"], "nơi lưu chính"), (o["dest2"], "nơi lưu bản sao")):
            free = cards.free_space(d) if d else None
            if free is not None and free < size * 1.02:
                return f"Ổ chứa {name} chỉ còn {gb(free)}."
        return ""

    # ------------------------------------------------------------ biến, mẫu, bộ thiết lập
    def _insert(self, var):
        e = self._last_edit
        if e is self.e_ren and not self.k_ren.isChecked():
            self.k_ren.setChecked(True)
        if e is self.e_name and not e.isEnabled():
            self.c_into.setCurrentIndex(self.c_into.findData("dated_named"))
        e.insert(var)
        e.setFocus()

    def _templates(self, select=""):
        self.c_tpl.clear()
        self.c_tpl.addItem("Chọn mẫu", "")
        for name in sorted(self.main.cfg.get("caption_templates") or {}, key=str.lower):
            self.c_tpl.addItem(name, name)
        self.c_tpl.setCurrentIndex(max(0, self.c_tpl.findData(select)))

    def _edit_template(self):
        d = TemplateDialog(self, self.main, self.c_tpl.currentData() or "")
        if d.exec():
            self._templates(d.name)
            self.k_iptc.setChecked(True)

    def _fill_sets(self):
        m = self.b_set.menu()
        m.clear()
        sets = self.main.cfg.setdefault("ingest_sets", {})
        for name in sorted(sets, key=str.lower):
            m.addAction(name).triggered.connect(lambda _c=False, n=name: self.load(sets[n]))
        if sets:
            m.addSeparator()
        m.addAction("Lưu thành bộ thiết lập...").triggered.connect(self._save_set)
        if sets:
            d = m.addMenu("Xoá bộ thiết lập")
            for name in sorted(sets, key=str.lower):
                d.addAction(name).triggered.connect(lambda _c=False, n=name: (sets.pop(n, None), self.main.save_cfg()))

    def _save_set(self):
        name, ok = QInputDialog.getText(self, "Lưu bộ thiết lập", "Tên bộ thiết lập:")
        if ok and name.strip():
            self.main.cfg.setdefault("ingest_sets", {})[name.strip()] = self.values()
            self.main.save_cfg()

    def load(self, v):
        """Đặt lại các mục theo một bộ thiết lập (nguồn giữ nguyên)."""
        o = {**DEFAULTS, **copy.deepcopy(v)}
        for c, k in ((self.c_struct, "structure"), (self.c_into, "into"), (self.c_date, "date_fmt"), (self.c_lock, "lock"),
                     (self.c_kind, "kind"), (self.c_open, "open"), (self.c_tpl, "iptc_tpl")):
            c.setCurrentIndex(max(0, c.findData(o[k])))
        for k, name in ((self.k_new, "only_new"), (self.k_auto, "auto"), (self.k_dst2, "dest2_on"), (self.k_iptc, "iptc_on"),
                        (self.k_ren, "rename_on")):
            k.setChecked(o[name])
        for e, name in ((self.e_name, "folder_name"), (self.e_dst, "dest"), (self.e_dst2, "dest2"), (self.e_ren, "rename")):
            e.setText(o[name])
        self.s_start.setValue(int(o["start"]))
        self._sync()

    # ------------------------------------------------------------ kết quả
    def values(self):
        """Mọi mục đang chọn, để nhớ cho lần sau."""
        return {"from": self._from(), "folders": list(self.folders), "structure": self.c_struct.currentData(),
                "into": self.c_into.currentData(), "date_fmt": self.c_date.currentData(), "folder_name": self.e_name.text().strip(),
                "dest": self.e_dst.text().strip(), "dest2_on": self.k_dst2.isChecked(), "dest2": self.e_dst2.text().strip(),
                "lock": self.c_lock.currentData(), "kind": self.c_kind.currentData(), "only_new": self.k_new.isChecked(),
                "iptc_on": self.k_iptc.isChecked(), "iptc_tpl": self.c_tpl.currentData() or "", "rename_on": self.k_ren.isChecked(),
                "rename": self.e_ren.text().strip(), "start": self.s_start.value(), "open": self.c_open.currentData(),
                "auto": self.k_auto.isChecked()}

    def options(self):
        return self.main.ingest_options(self.values())

    def _straight(self):
        self.open_card = True
        self.reject()

    def _keep(self):
        """Nhớ mọi mục cho lần sau. Máy chủ để riêng, không nằm trong bộ thiết lập."""
        c, server = self.main.ingest_cfg(), self.br.server()
        c.update(self.values())
        if server["host"]:
            server.pop("encoding", None)
            c["ftp"] = {"server": server, "remote": self.at or (c.get("ftp") or {}).get("remote", "/"), "deep": self.k_deep.isChecked()}
        self.main.save_cfg()

    def _close(self):
        self._keep()
        self.reject()

    def accept(self):
        if self.b_go.isEnabled():
            self._keep()
            super().accept()

    def done(self, r):
        self.gen += 1                                    # dừng lượt đếm còn dở
        self.br.closing()
        super().done(r)
