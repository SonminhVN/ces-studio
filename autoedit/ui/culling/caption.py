"""Sửa caption nhanh kiểu Photo Mechanic.

CaptionBar      ô caption ngay dưới ảnh xem trước: gõ, Enter = lưu, Ctrl+Enter = lưu và sang ảnh sau, Esc = bỏ
CaptionDialog   phím I: đủ các mục (tiêu đề, từ khoá, người chụp...), mẫu điền sẵn, áp cho nhiều ảnh cùng lúc
Cả hai tự lưu phần đang gõ khi chuyển sang ảnh khác, vào đúng những ảnh được chọn lúc bắt đầu gõ."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon
from autoedit.library import iptc

ENTER = (Qt.Key_Return, Qt.Key_Enter)
MIXED = "(các ảnh đang chọn có nội dung khác nhau — gõ để thay tất cả)"


def common_fields(main, items):
    """-> (mục chung của mọi ảnh, tập các mục khác nhau giữa các ảnh)"""
    if not items:
        return {}, set()
    first = main.iptc_of(items[0])
    mixed = {k for k in iptc.FIELDS for it in items[1:] if main.iptc_of(it).get(k, "") != first.get(k, "")}
    return {k: v for k, v in first.items() if k not in mixed}, mixed


def _hint_color(edit):
    """Chữ gợi ý của ô nhiều dòng mặc định gần như đen trên nền tối."""
    p = edit.palette()
    p.setColor(QPalette.PlaceholderText, QColor("#8a8a8a"))
    edit.setPalette(p)


class CaptionBar(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.targets = []                 # ảnh sẽ nhận caption đang gõ
        self.dirty = False
        self.setObjectName("captionBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("#captionBar{background:#242424}"
                           f"#captionBar QPlainTextEdit{{background:{theme.WELL};color:#e4e4e4;border:1px solid #3a3a3a;"
                           f"border-radius:6px;padding:1px 5px}}#captionBar QPlainTextEdit:focus{{border-color:{theme.ACCENT}}}")
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(8)
        self.edit = QPlainTextEdit()
        self.edit.setTabChangesFocus(True)
        self.edit.setFixedHeight(42)
        _hint_color(self.edit)
        self.edit.setToolTip("Enter: lưu · Ctrl+Enter: lưu và sang ảnh sau · Shift+Enter: xuống dòng · Esc: bỏ.\n"
                             "Dùng được {ngay} {gio} {file} {may} {stt}. Phím tắt vào ô này: Ctrl+I")
        self.edit.textChanged.connect(self._typed)
        self.edit.installEventFilter(self)
        h.addWidget(self.edit, 1)
        b = QPushButton(icon("info", 16, "#d0d0d0"), "Thông tin (I)")
        b.setToolTip("Tiêu đề, từ khoá, người chụp, bản quyền, địa điểm, mẫu điền sẵn; áp cho nhiều ảnh (I)")
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(main.edit_caption)
        h.addWidget(b)
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(40)
        self._later.timeout.connect(self.sync)
        self._show("", False)

    def _show(self, text, mixed):
        self.edit.blockSignals(True)
        self.edit.setPlainText(text)
        self.edit.setPlaceholderText(MIXED if mixed else "Caption (Enter để lưu)")
        self.edit.blockSignals(False)

    def _typed(self):
        if not self.dirty:
            self.dirty = True
            self.targets = self.main.selected_items()

    def selection_changed(self):
        self._later.start()               # gộp nhiều thay đổi liên tiếp (kéo chọn, giữ phím mũi tên)

    def sync(self):
        """Ảnh đang chọn đổi: lưu phần đang gõ cho ảnh cũ rồi hiện caption ảnh mới."""
        if self.dirty and {id(i) for i in self.targets} == {id(i) for i in self.main.selected_items()}:
            return
        self.save()
        self.reload()

    def reload(self):
        if self.dirty:
            return
        items = self.main.selected_items() if self.main.catalog else []
        self.edit.setEnabled(bool(items))
        if len(items) > 300:                 # chọn cả nghìn ảnh: không đọc từng file để so
            self._show("", True)
            return
        vals, mixed = common_fields(self.main, items)
        self._show(vals.get("caption", ""), "caption" in mixed)

    def save(self):
        if self.dirty:
            self.dirty = False
            items = [i for i in self.targets if self.main.catalog and self.main.catalog.by_path.get(i.path) is i]
            self.main.save_captions(items, {"caption": self.edit.toPlainText()})

    def eventFilter(self, obj, e):
        if e.type() == QEvent.KeyPress:
            if e.key() in ENTER and not e.modifiers() & Qt.ShiftModifier:
                self.save()
                if e.modifiers() & Qt.ControlModifier:
                    self.main.move_current(1)
                else:
                    self.main.view.setFocus()
                return True
            if e.key() == Qt.Key_Escape:
                self.dirty = False
                self.reload()
                self.main.view.setFocus()
                return True
        elif e.type() == QEvent.FocusOut and e.reason() != Qt.PopupFocusReason:
            self.save()
        return super().eventFilter(obj, e)


class CaptionDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.targets, self.dirty = [], set()
        self.setWindowTitle("Caption và thông tin ảnh")
        self.resize(560, 520)
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setStyleSheet("font-weight:600")
        lay.addWidget(self.head)
        t = QHBoxLayout()
        t.addWidget(QLabel("Mẫu:"))
        self.c_tpl = QComboBox()
        self.c_tpl.setToolTip("Điền nhanh các mục đã lưu trong mẫu. Bấm Lưu để ghi vào ảnh.")
        self.c_tpl.activated.connect(self._use_template)
        t.addWidget(self.c_tpl, 1)
        for text, tip, fn in (("Lưu mẫu...", "Lưu các mục đang có nội dung thành mẫu", self._save_template),
                              ("Xoá mẫu", "Xoá mẫu đang chọn", self._del_template),
                              ("Dán lần trước", "Điền lại đúng những mục vừa lưu cho ảnh trước", self._paste_last)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            t.addWidget(b)
        lay.addLayout(t)
        f = QFormLayout()
        self.w = {}
        for k, (label, *_r) in iptc.FIELDS.items():
            e = QPlainTextEdit() if k == "caption" else QLineEdit()
            if k == "caption":
                e.setTabChangesFocus(True)
                e.setFixedHeight(96)
                _hint_color(e)
            e.textChanged.connect(lambda *_, k=k: self._typed(k))
            self.w[k] = e
            f.addRow(label + ":", e)
        self.w["keywords"].setToolTip("Cách nhau bằng dấu phẩy")
        lay.addLayout(f)
        note = QLabel("Biến thay theo từng ảnh: " + " · ".join(f"{k} {t}" for k, t in iptc.VARS)
                      + ".\nLưu thẳng vào file JPG gốc (chuẩn IPTC và XMP), không nén lại ảnh. Ảnh RAW: lưu vào file .xmp bên cạnh.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a")
        lay.addWidget(note)
        lay.addStretch(1)
        h = QHBoxLayout()
        for text, fn in (("◀ Ảnh trước", lambda: self._go(-1)), ("Ảnh sau ▶", lambda: self._go(1))):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        self.b_close = QPushButton("Đóng")
        self.b_close.setAutoDefault(False)
        self.b_close.clicked.connect(self.close)
        self.b_save = QPushButton("Lưu")
        self.b_save.setDefault(True)
        self.b_save.clicked.connect(self.save)
        self.b_next = QPushButton("Lưu, ảnh sau")
        self.b_next.setToolTip("Ctrl+Enter")
        self.b_next.setAutoDefault(False)
        self.b_next.clicked.connect(lambda: self._go(1))
        for b in (self.b_close, self.b_save, self.b_next):
            h.addWidget(b)
        lay.addLayout(h)
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(key), self, activated=lambda: self._go(1))
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(60)
        self._later.timeout.connect(self.sync)
        main.view.selectionModel().selectionChanged.connect(lambda *_: self.isVisible() and self._later.start())
        self._templates()

    def open_for(self, parent):
        if self.parent() is not parent:                 # mở từ cửa sổ xem lớn: nằm trên cửa sổ đó
            self.setParent(parent, self.windowFlags())
        self.main.caption_bar.save()
        self.dirty.clear()
        self.load()
        self.show()
        self.raise_()
        self.activateWindow()
        self.w["caption"].setFocus()

    # ------------------------------------------------------------ nạp / lưu
    def _get(self, k):
        e = self.w[k]
        return e.toPlainText() if k == "caption" else e.text()

    def _set(self, k, text):
        (self.w[k].setPlainText if k == "caption" else self.w[k].setText)(text)

    def _typed(self, k):
        if not self.dirty:
            self.targets = self.main.selected_items()
        self.dirty.add(k)

    def sync(self):
        if self.dirty and {id(i) for i in self.targets} == {id(i) for i in self.main.selected_items()}:
            return
        self.save()
        self.load()

    def load(self):
        items = self.main.selected_items() if self.main.catalog else []
        vals, mixed = common_fields(self.main, items)
        for k, e in self.w.items():
            e.blockSignals(True)
            self._set(k, vals.get(k, ""))
            e.setPlaceholderText(MIXED if k in mixed else "")
            e.blockSignals(False)
            e.setEnabled(bool(items))
        self.head.setText(items[0].name if len(items) == 1 else f"{len(items)} ảnh đang chọn"
                          + (": chỉ những mục bạn sửa được ghi vào tất cả" if items else ""))

    def save(self):
        if self.dirty:
            vals = {k: self._get(k) for k in self.dirty}
            self.dirty.clear()
            items = [i for i in self.targets if self.main.catalog and self.main.catalog.by_path.get(i.path) is i]
            self.main.save_captions(items, vals)
            self.load()

    def _go(self, step):
        self.save()
        self.main.move_current(step)
        self.sync()

    def closeEvent(self, e):
        self.save()
        super().closeEvent(e)

    def reject(self):                                   # Esc: đóng, bỏ phần đang gõ
        self.dirty.clear()
        super().reject()

    # ------------------------------------------------------------ mẫu
    def _templates(self, select=""):
        self.c_tpl.clear()
        self.c_tpl.addItem("Chọn mẫu", None)
        for name in sorted(self.main.cfg.get("caption_templates") or {}, key=str.lower):
            self.c_tpl.addItem(name, name)
        self.c_tpl.setCurrentIndex(max(0, self.c_tpl.findData(select or None)))

    def _fill(self, vals):
        for k, v in vals.items():
            if k in self.w:
                self._set(k, v)
                self._typed(k)

    def _use_template(self, *_):
        name = self.c_tpl.currentData()
        if name:
            self._fill(self.main.cfg["caption_templates"][name])

    def _paste_last(self):
        self._fill(self.main.__dict__.get("last_iptc") or {})

    def _save_template(self):
        vals = {k: self._get(k).strip() for k in self.w if self._get(k).strip()}
        if not vals:
            return
        name, ok = QInputDialog.getText(self, "Lưu mẫu caption", "Tên mẫu:", text=self.c_tpl.currentData() or "")
        name = name.strip()
        if ok and name:
            self.main.cfg.setdefault("caption_templates", {})[name] = vals
            self.main.save_cfg()
            self._templates(name)

    def _del_template(self):
        name = self.c_tpl.currentData()
        if name:
            self.main.cfg["caption_templates"].pop(name, None)
            self.main.save_cfg()
            self._templates()
