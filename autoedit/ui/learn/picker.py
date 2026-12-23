"""Hộp "Bạn muốn học mô-đun nào?"."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from autoedit.ui import tabs

KEYS = ("import", *(k for k in tabs.SHOWN if k != "culling"))       # mô-đun đầu dạy tab Culling
CSS = """
QDialog { background:#232529; }
QLabel { color:#c9cfd8; font-size:12.5px; }
QLabel#h1 { color:#fff; font-size:19px; font-weight:700; }
QFrame#card { background:#2d3036; border:1px solid #3a3e46; border-radius:9px; }
QFrame#card:hover { border-color:#4b9bff; background:#31353d; }
QLabel#icon { font-size:26px; }
QLabel#name { color:#fff; font-size:15px; font-weight:700; }
QLabel#state { color:#8a94a6; font-size:11.5px; }
QPushButton { background:#3a4250; color:#fff; border:none; border-radius:5px; padding:7px 14px; }
QPushButton:hover { background:#4a5568; }
QPushButton#go { background:#1473e6; font-weight:600; }
QPushButton#go:hover { background:#2b86f5; }
QProgressBar { background:#3a3f47; border:none; border-radius:2px; max-height:4px; min-height:4px; }
QProgressBar::chunk { background:#4b9bff; border-radius:2px; }
"""


def lessons(key):
    if key == "edit":
        from autoedit.ui.learn import l_edit
        return l_edit
    from autoedit.ui.learn import l_develop, l_export, l_import, l_retouch      # ghi rõ tên để PyInstaller gom đủ
    return {"import": l_import, "develop": l_develop, "retouch": l_retouch, "export": l_export}[key]


def wait_cursor():
    return QCursor(Qt.WaitCursor)


class _Card(QFrame):
    def __init__(self, dlg, key, pr):
        super().__init__()
        self.dlg, self.key = dlg, key
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)
        les = lessons(key)
        ch = les.chapters(dlg.main)
        n, done = len(ch), len(pr.get("done", []))
        going = not pr.get("finished") and (pr.get("at") or done)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 12, 14, 12)
        h.setSpacing(14)
        ic = QLabel(les.ICON)
        ic.setObjectName("icon")
        ic.setFixedWidth(40)
        h.addWidget(ic)
        v = QVBoxLayout()
        v.setSpacing(3)
        for text, name in ((les.TITLE, "name"), (les.SUB, "")):
            lab = QLabel(text)
            lab.setObjectName(name)
            v.addWidget(lab)
        state = "✓ Đã học xong" if pr.get("finished") else f"Đã học {done}/{n} phần" if going else f"{n} phần"
        lab = QLabel(state)
        lab.setObjectName("state")
        v.addWidget(lab)
        if going:
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, n)
            bar.setValue(done)
            v.addWidget(bar)
        h.addLayout(v, 1)
        if going:
            again = QPushButton("Từ đầu")
            again.clicked.connect(lambda: dlg.take(key, True))
            h.addWidget(again)
        self.b_go = QPushButton("Học tiếp" if going else "Học lại" if pr.get("finished") else "Bắt đầu")
        self.b_go.setObjectName("go")
        self.b_go.clicked.connect(lambda: dlg.take(key, not going))
        h.addWidget(self.b_go)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.b_go.click()


class Picker(QDialog):
    """choice = (mô-đun, học từ đầu?) hoặc None."""

    def __init__(self, main, session):
        super().__init__(main)
        self.main, self.choice = main, None
        self.setWindowTitle("Learn")
        self.setStyleSheet(CSS)
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(10)
        t = QLabel("Học tiếp mô-đun nào?" if session else "Bạn muốn học mô-đun nào?")
        t.setObjectName("h1")
        v.addWidget(t)
        s = QLabel("App mở bộ ảnh demo có sẵn, chuyển tới đúng tab rồi giải thích từng công cụ. Phần nào biết rồi thì bỏ qua. "
                   "Ảnh và thiết lập của bạn được giữ nguyên, học xong app trả lại như cũ.")
        s.setWordWrap(True)
        v.addWidget(s)
        v.addSpacing(4)
        pr = main.cfg["app"].get("learn") or {}
        self.cards = {k: _Card(self, k, pr.get(k) or {}) for k in KEYS}
        for c in self.cards.values():
            v.addWidget(c)
        row = QHBoxLayout()
        row.addStretch(1)
        b = QPushButton("Thoát Learn" if session else "Đóng")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        v.addLayout(row)

    def take(self, key, restart):
        self.choice = (key, restart)
        self.accept()
