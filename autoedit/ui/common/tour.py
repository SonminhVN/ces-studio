"""Hướng dẫn trực quan kiểu "coach marks" của Adobe: phủ tối cửa sổ, làm sáng một công cụ, bong bóng giải thích
ngắn (Tiếp / Quay lại / Bỏ qua) và nút "Tìm hiểu thêm" mở đúng mục trong sách hướng dẫn (HUONG_DAN.md).

Một bước (step) là dict:
    target   hàm trả về QWidget cần làm sáng (None = bong bóng giữa màn hình)
    title    tiêu đề ngắn
    text     1–3 câu (HTML đơn giản), chỉ tính năng chính
    learn    đề mục trong HUONG_DAN.md cho "Tìm hiểu thêm" (tính năng chuyên sâu)
    prepare  (tuỳ chọn) hàm chạy trước khi hiện bước: mở panel, chuyển tab...
"""
from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QPolygonF, QShortcut, QTextCursor
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QTextBrowser, QVBoxLayout, QWidget)

from autoedit import host

BUBBLE_W = 340
CSS = """
QFrame#tourBubble { background:#2b2f36; border:1px solid #4b84d8; border-radius:10px; }
QLabel#tourTitle { color:#ffffff; font-size:15px; font-weight:700; }
QLabel#tourText { color:#d6dbe3; font-size:12.5px; }
QLabel#tourStep { color:#8a94a6; font-size:11px; }
QPushButton#tourNext { background:#1473e6; color:#fff; border:none; border-radius:5px; padding:6px 16px; font-weight:600; }
QPushButton#tourNext:hover { background:#2b86f5; }
QPushButton#tourBack { background:transparent; color:#c9cfd8; border:1px solid #4a505a; border-radius:5px; padding:6px 12px; }
QPushButton#tourBack:hover { border-color:#7a8394; }
QPushButton#tourLearn { background:transparent; color:#7fb2ff; border:none; padding:6px 2px; text-align:left; }
QPushButton#tourLearn:hover { color:#a9ccff; text-decoration:underline; }
QPushButton#tourClose { background:transparent; color:#8a94a6; border:none; font-size:14px; padding:0 4px; }
QPushButton#tourClose:hover { color:#ffffff; }
"""


class Tour(QWidget):
    """Lớp phủ hướng dẫn trên cửa sổ `host`. Hết bước / bỏ qua -> phát `finished(đã xem hết?)`."""
    finished = Signal(bool)
    css = CSS

    def __init__(self, host, steps, name="", on_learn=None):
        super().__init__(host)
        self.host, self.steps, self.name, self.on_learn = host, steps, name, on_learn
        self.i = -1
        self.hole = QRectF()                 # vùng sáng hiện tại (đang chạy hiệu ứng)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet(self.css)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._anim_step)
        self.anim.finished.connect(self._place_bubble)
        b = self.bubble = QFrame(self)
        b.setObjectName("tourBubble")
        b.setFixedWidth(BUBBLE_W)
        v = QVBoxLayout(b)
        v.setContentsMargins(16, 12, 12, 12)
        v.setSpacing(8)
        top = QHBoxLayout()
        self.l_title = QLabel("")
        self.l_title.setObjectName("tourTitle")
        self.l_title.setWordWrap(True)
        top.addWidget(self.l_title, 1)
        x = QPushButton("✕")
        x.setObjectName("tourClose")
        x.setToolTip("Bỏ qua hướng dẫn (Esc)")
        x.setCursor(Qt.PointingHandCursor)
        x.clicked.connect(lambda: self.close_tour(False))
        top.addWidget(x, 0, Qt.AlignTop)
        v.addLayout(top)
        self.l_text = QLabel("")
        self.l_text.setObjectName("tourText")
        self.l_text.setWordWrap(True)
        self.l_text.setTextFormat(Qt.RichText)
        v.addWidget(self.l_text)
        self.b_learn = QPushButton("Tìm hiểu thêm ↗")
        self.b_learn.setObjectName("tourLearn")
        self.b_learn.setCursor(Qt.PointingHandCursor)
        self.b_learn.clicked.connect(self._learn)
        v.addWidget(self.b_learn, 0, Qt.AlignLeft)
        bot = QHBoxLayout()
        self.l_step = QLabel("")
        self.l_step.setObjectName("tourStep")
        bot.addWidget(self.l_step)
        bot.addStretch(1)
        self.b_back = QPushButton("Quay lại")
        self.b_back.setObjectName("tourBack")
        self.b_back.setCursor(Qt.PointingHandCursor)
        self.b_back.clicked.connect(self.back)
        bot.addWidget(self.b_back)
        self.b_next = QPushButton("Tiếp")
        self.b_next.setObjectName("tourNext")
        self.b_next.setCursor(Qt.PointingHandCursor)
        self.b_next.clicked.connect(self.next)
        bot.addWidget(self.b_next)
        v.addLayout(bot)
        host.installEventFilter(self)
        for k, fn in (("Right", self.next), ("Return", self.next), ("Enter", self.next), ("Left", self.back),
                      ("Escape", lambda: self.close_tour(False))):
            QShortcut(QKeySequence(k), self, activated=fn, context=Qt.WidgetWithChildrenShortcut)

    # ------------------------------------------------------------ vòng đời
    def start(self, at=0):
        self.setGeometry(self.host.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(at)

    def close_tour(self, done):
        self.host.removeEventFilter(self)
        self.hide()
        self.finished.emit(bool(done))
        self.deleteLater()

    def eventFilter(self, obj, e):
        if obj is self.host and e.type() == QEvent.Resize:
            self.setGeometry(self.host.rect())
            QTimer.singleShot(0, lambda: self.go(self.i, animate=False))
        return False

    # ------------------------------------------------------------ bước
    def go(self, i, animate=True):
        """Chuyển sang bước i của lượt giới thiệu."""
        if not 0 <= i < len(self.steps):
            return
        self.i = i
        st = self.steps[i]
        if st.get("prepare"):
            try:
                st["prepare"]()
            except Exception:  # noqa: BLE001  (bước chuẩn bị hỏng: vẫn hiện bong bóng)
                pass
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()
            self.setFocus()                      # bước chuẩn bị có thể đổi tab và kéo focus đi: Esc, mũi tên phải còn chạy
        self.l_title.setText(st["title"])
        self.l_text.setText(host.keys(st["text"]))
        self.b_learn.setVisible(bool(st.get("learn")) and self.on_learn is not None)
        self.l_step.setText(f"{i + 1} / {len(self.steps)}")
        self.b_back.setVisible(i > 0)
        self.b_next.setText("Xong" if i == len(self.steps) - 1 else "Tiếp")
        self.bubble.adjustSize()
        target = self._target_rect(st)
        self.anim.stop()
        if animate and not self.hole.isNull() and not target.isNull():
            self.anim.setStartValue(self.hole)
            self.anim.setEndValue(target)
            self.bubble.hide()
            self.anim.start()
        else:
            self.hole = target
            self._place_bubble()
        self.update()

    def next(self):
        if self.i >= len(self.steps) - 1:
            self.close_tour(True)
        else:
            self.go(self.i + 1)

    def back(self):
        if self.i > 0:
            self.go(self.i - 1)

    def _learn(self):
        st = self.steps[self.i]
        if self.on_learn and st.get("learn"):
            self.on_learn(st["learn"])

    # ------------------------------------------------------------ vị trí
    def _target_rect(self, st):
        fn = st.get("target")
        w = fn() if fn else None
        if w is None or not w.isVisible():
            return QRectF()
        area = _ensure_visible(w)
        tl = w.mapTo(self.host, w.rect().topLeft())
        r = QRectF(QRect(tl, w.size()))
        if area is not None:                        # chỉ làm sáng phần đang thấy trong panel cuộn
            vp = area.viewport()
            r = r.intersected(QRectF(QRect(vp.mapTo(self.host, vp.rect().topLeft()), vp.size())))
        r = r.adjusted(-6, -6, 6, 6)
        return r.intersected(QRectF(self.rect()).adjusted(4, 4, -4, -4))

    def _anim_step(self, v):
        self.hole = v
        self.update()

    def _place_bubble(self):
        b = self.bubble
        b.adjustSize()
        bw, bh = b.width(), b.height()
        W, H = self.width(), self.height()
        r = self.hole
        m = 16
        if r.isNull():
            x, y, self.side = (W - bw) / 2, (H - bh) / 2, None
        else:
            cands = [("right", r.right() + m, r.center().y() - bh / 2), ("left", r.left() - m - bw, r.center().y() - bh / 2),
                     ("bottom", r.center().x() - bw / 2, r.bottom() + m), ("top", r.center().x() - bw / 2, r.top() - m - bh)]
            fit = [c for c in cands if (c[0] in ("right", "left") and 8 <= c[1] <= W - bw - 8) or
                   (c[0] in ("top", "bottom") and 8 <= c[2] <= H - bh - 8)]
            self.side, x, y = (fit[0] if fit else ("inside", r.center().x() - bw / 2, r.center().y() - bh / 2))
            x = min(max(8, x), W - bw - 8)
            y = min(max(8, y), H - bh - 8)
        b.move(int(x), int(y))
        b.show()
        b.raise_()
        self.update()

    # ------------------------------------------------------------ vẽ
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        if not self.hole.isNull():
            hole = QPainterPath()
            hole.addRoundedRect(self.hole, 8, 8)
            path = path.subtracted(hole)
        p.fillPath(path, QColor(0, 0, 0, 165))
        if not self.hole.isNull():
            p.setPen(QPen(QColor(43, 134, 245, 90), 6))
            p.drawRoundedRect(self.hole, 8, 8)
            p.setPen(QPen(QColor("#4b9bff"), 2))
            p.drawRoundedRect(self.hole, 8, 8)
            if self.bubble.isVisible() and getattr(self, "side", None) in ("right", "left", "top", "bottom"):
                self._arrow(p)

    def _arrow(self, p):
        b = self.bubble.geometry()
        r = self.hole
        s = 9
        if self.side == "right":
            y = min(max(r.center().y(), b.top() + 18), b.bottom() - 18)
            pts = [QPointF(b.left() + 1, y - s), QPointF(b.left() - s, y), QPointF(b.left() + 1, y + s)]
        elif self.side == "left":
            y = min(max(r.center().y(), b.top() + 18), b.bottom() - 18)
            pts = [QPointF(b.right(), y - s), QPointF(b.right() + s + 1, y), QPointF(b.right(), y + s)]
        elif self.side == "bottom":
            x = min(max(r.center().x(), b.left() + 18), b.right() - 18)
            pts = [QPointF(x - s, b.top() + 1), QPointF(x, b.top() - s), QPointF(x + s, b.top() + 1)]
        else:
            x = min(max(r.center().x(), b.left() + 18), b.right() - 18)
            pts = [QPointF(x - s, b.bottom()), QPointF(x, b.bottom() + s + 1), QPointF(x + s, b.bottom())]
        p.setPen(QPen(QColor("#4b84d8"), 1))
        p.setBrush(QColor("#2b2f36"))
        p.drawPolygon(QPolygonF(pts))

    def mousePressEvent(self, e):          # chặn thao tác bên dưới khi đang hướng dẫn (như Adobe)
        e.accept()


def _ensure_visible(w):
    """Cuộn DỌC panel chứa `w` (nếu có) để nó hiện ra trong khung (không cuộn ngang). -> QScrollArea hoặc None."""
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea) and p.widget() is not None and p.widget().isAncestorOf(w):
            hb = p.horizontalScrollBar()
            x = hb.value()
            if w.height() > p.viewport().height():       # dài hơn khung: đưa đầu của nó lên trên cùng
                p.verticalScrollBar().setValue(w.mapTo(p.widget(), QPoint(0, 0)).y())
            else:
                p.ensureWidgetVisible(w, 0, 40)
            hb.setValue(x)
            return p
        p = p.parentWidget()
    return None


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class HelpWindow(QDialog):
    """Sách hướng dẫn trong app, có ô tìm và mở thẳng tới một đề mục."""

    def __init__(self, parent, md_paths):
        super().__init__(parent)
        self.setWindowTitle("Hướng dẫn sử dụng")
        self.resize(820, 760)
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.e_find = QLineEdit()
        self.e_find.setPlaceholderText("Tìm trong hướng dẫn (Enter để tìm tiếp)...")
        self.e_find.returnPressed.connect(lambda: self.find(self.e_find.text(), again=True))
        row.addWidget(self.e_find, 1)
        v.addLayout(row)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.setStyleSheet("QTextBrowser{background:#1f1f1f;color:#dcdcdc;border:none;padding:10px}")
        try:
            self.view.setMarkdown(host.keys("\n\n".join(_read(p) for p in md_paths)))
        except OSError as e:
            self.view.setPlainText(f"Không tìm thấy file hướng dẫn: {e.filename}")
        v.addWidget(self.view, 1)

    def find(self, text, again=False):
        """Đưa đoạn chứa `text` lên đầu khung (lần đầu tìm từ đầu sách)."""
        if not text:
            return False
        if not again:
            c = self.view.textCursor()
            c.movePosition(QTextCursor.Start)
            self.view.setTextCursor(c)
        ok = self.view.find(text)
        if not ok and again:                    # hết: quay lại đầu
            c = self.view.textCursor()
            c.movePosition(QTextCursor.Start)
            self.view.setTextCursor(c)
            ok = self.view.find(text)
        if ok:
            sb = self.view.verticalScrollBar()
            sb.setValue(sb.value() + self.view.cursorRect().top() - 12)
        return ok

    def open_at(self, heading):
        self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(0, lambda: self.find(heading))


def help_window(main):
    hw = main.__dict__.get("_help_win")
    if hw is None:
        from autoedit import paths
        from autoedit.ui import tabs
        books = [paths.BOOK]
        if tabs.has("edit"):                    # phần của tab Edit nằm cạnh mã nguồn của nó
            books.append(os.path.join(os.path.dirname(os.path.dirname(__file__)), "edit", "HUONG_DAN_EDIT.md"))
        hw = main._help_win = HelpWindow(main, books)
    return hw
