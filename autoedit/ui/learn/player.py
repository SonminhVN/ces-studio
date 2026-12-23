"""Trình phát bài học: như hướng dẫn nhanh (common/tour.Tour) nhưng chia phần, nhảy được tới từng công cụ, tự kéo thử
thanh trượt trên ảnh demo và cho người học bấm thử ngay vào công cụ đang được làm sáng.

Mô-đun = [phần]; phần = {"title", "steps"}; bước = {"title", "text", "target", ...} như Tour, thêm:
    items    [(tên, lời giải thích, target, demo)]   mỗi công cụ một trang, bấm tên để nhảy tới
    also     hàm trả về widget khác cũng được làm sáng (thường là ảnh, để thấy kết quả)
    demo     slide(...) hoặc hàm chạy khi bấm "Xem thử" (tự chạy một lần khi mở)
    hands    False: không cho bấm vào vùng sáng
target trả về widget, danh sách widget, hoặc (widget, QRect).
"""
from __future__ import annotations

import copy

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit,
                               QProgressBar, QPushButton, QTextEdit, QWidget)

from autoedit.ui.common import tour

WIDE, NARROW = 400, 330
CSS = tour.CSS + """
QLabel#learnChap { color:#7fb2ff; font-size:11px; font-weight:600; }
QLabel#learnNames { color:#8a94a6; font-size:11.5px; background:#23262c; border-radius:5px; padding:6px 8px; }
QPushButton#learnPlay { background:#3a4250; color:#fff; border:none; border-radius:5px; padding:5px 12px; }
QPushButton#learnPlay:hover { background:#4a5568; }
QProgressBar { background:#3a3f47; border:none; border-radius:1px; max-height:3px; min-height:3px; }
QProgressBar::chunk { background:#4b9bff; }
"""


def slide(tab, key, hi, lo=None, ms=3600):
    """Kéo thử một thanh: giá trị đang có -> hi -> lo -> về chỗ cũ. tab: hàm trả về tab có set_value(key, v, dragging)."""
    return {"tab": tab, "key": key, "stops": [hi] + ([lo] if lo is not None else []), "ms": ms}


def quiet(fn):
    """Việc làm ngay khi mở trang (chọn công cụ...), không có nút Xem thử."""
    return ("quiet", fn)


def flatten(chapters):
    """Phần / bước / công cụ -> danh sách trang phẳng cho Tour."""
    out = []
    for c, ch in enumerate(chapters):
        for st in ch["steps"]:
            base = {k: v for k, v in st.items() if k != "items"}
            items, first = st.get("items") or [], len(out)
            names = [i[0] for i in items]
            out.append({**base, "chap": c, "names": names, "first": first, "k": -1})
            for k, it in enumerate(items):
                name, text, target, demo = (tuple(it) + (None, None))[:4]
                out.append({**base, "title": name, "text": text, "target": target or st.get("target"), "demo": demo,
                            "group": st["title"], "chap": c, "names": names, "first": first, "k": k})
    return out


class LearnTour(tour.Tour):
    css = CSS

    def __init__(self, host, chapters, tab, progress, on_learn=None):
        super().__init__(host, flatten(chapters), "learn", on_learn)
        self.chapters, self.tab, self.pr = chapters, tab, progress
        self.also, self.auto, self.demo_of = QRectF(), None, None
        v = self.bubble.layout()
        head = QHBoxLayout()
        self.l_chap = QLabel("")
        self.l_chap.setObjectName("learnChap")
        self.l_chap.setWordWrap(True)
        head.addWidget(self.l_chap, 1)
        self.b_toc = self._button("☰ Mục lục", "tourLearn", self._toc)
        head.addWidget(self.b_toc)
        v.insertLayout(0, head)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        v.insertWidget(1, self.bar)
        self.l_names = QLabel("")
        self.l_names.setObjectName("learnNames")
        self.l_names.setWordWrap(True)
        self.l_names.linkActivated.connect(lambda i: self.go(int(i)))
        v.insertWidget(4, self.l_names)
        row = QHBoxLayout()
        self.b_play = self._button("▶ Xem thử", "learnPlay", self.play)
        row.addWidget(self.b_play)
        row.addWidget(self.b_learn)
        row.addStretch(1)
        self.b_skip = self._button("Bỏ qua phần này ⏭", "tourLearn", self.skip_chapter)
        row.addWidget(self.b_skip)
        v.insertLayout(5, row)
        self.once = QTimer(self, singleShot=True, interval=450)
        self.once.timeout.connect(self.play)
        QApplication.instance().focusChanged.connect(self._focus)

    def _focus(self, _old, w):
        """Bấm thử vào công cụ xong thì phím →, ←, Esc vẫn thuộc về bài học (trừ khi đang gõ chữ)."""
        if w is not None and w.window() is self.window() and w is not self and not self.isAncestorOf(w) \
                and not isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)):
            QTimer.singleShot(0, self, self.setFocus)

    def _button(self, text, name, fn):
        b = QPushButton(text)
        b.setObjectName(name)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(fn)
        return b

    # ------------------------------------------------------------ chuyển trang
    def go(self, i, animate=True):
        """Chuyển sang bước i: mở đúng tab, làm sáng công cụ, đặt bong bóng."""
        if not 0 <= i < len(self.steps):
            return
        same = i == self.i
        self.stop()
        st, m = self.steps[i], self.host
        if self.i >= 0 and i == self.i + 1 and st["chap"] != self.steps[self.i]["chap"]:
            self._done(self.steps[self.i]["chap"])
        if m.tabs.currentIndex() != st.get("tab", self.tab):
            m.tabs.setCurrentIndex(st.get("tab", self.tab))
            QApplication.sendPostedEvents()
        c = st["chap"]
        self.l_chap.setText(f"PHẦN {c + 1}/{len(self.chapters)} · {st.get('group') or self.chapters[c]['title']}")
        self.bar.setRange(0, len(self.steps))
        self.bar.setValue(i + 1)
        links = [f'<a href="{st["first"] + 1 + k}" style="text-decoration:none;color:{"#ffffff" if k == st["k"] else "#8fb8f0"}">'
                 + (f"<b>{n}</b>" if k == st["k"] else n) + "</a>" for k, n in enumerate(st["names"])]
        self.l_names.setText(" · ".join(links))
        self.l_names.setVisible(bool(links))
        self.b_play.setText("▶ Xem thử")
        self.b_skip.setVisible(c < len(self.chapters) - 1)
        self.pr["at"] = i
        self.also = QRectF()
        d = st.get("demo")
        if isinstance(d, tuple):
            st = {**st, "demo": None}
            self.steps[i]["prepare"] = self._both(self.steps[i].get("prepare"), d[1])
            self.steps[i]["demo"] = None
        self.b_play.setVisible(bool(st.get("demo")))
        super().go(i, animate)
        if st.get("also"):
            self.also = self._rect(st["also"]())
            self._place_bubble() if self.anim.state() != self.anim.State.Running else None
        if st.get("demo") and not same:
            self.once.start()

    @staticmethod
    def _both(a, b):
        return lambda: (a() if a else None, b())

    def next(self):
        if self.i >= len(self.steps) - 1:
            self._done(self.steps[self.i]["chap"])
            self.pr.update(at=0, finished=True)
        super().next()

    def _done(self, c):
        if c not in self.pr["done"]:
            self.pr["done"].append(c)

    def _first(self, c):
        return next(i for i, s in enumerate(self.steps) if s["chap"] == c)

    def skip_chapter(self):
        c = self.steps[self.i]["chap"]
        if c < len(self.chapters) - 1:
            self.go(self._first(c + 1))

    def _toc(self):
        menu = QMenu(self)
        now = self.steps[self.i]["chap"]
        for c, ch in enumerate(self.chapters):
            mark = "✓" if c in self.pr["done"] else "▸" if c == now else "   "
            menu.addAction(f"{mark}  {c + 1}. {ch['title']}", lambda c=c: self.go(self._first(c)))
        menu.exec(self.b_toc.mapToGlobal(self.b_toc.rect().bottomLeft()))

    def close_tour(self, done):
        self.stop()
        QApplication.instance().focusChanged.disconnect(self._focus)
        super().close_tour(done)

    # ------------------------------------------------------------ xem thử
    def play(self):
        """Chạy phần tự diễn của bước: kéo thanh, bấm nút giúp người học xem."""
        self.stop()
        d = self.steps[self.i].get("demo")
        if not d or not self.isVisible():
            return
        if callable(d):
            try:
                d()
            except Exception as e:  # noqa: BLE001  (bài học không được làm hỏng app)
                self.host.log(f"Learn: không chạy được phần xem thử ({e})")
            self._later_refresh()
            return
        tab = d["tab"]()
        it = tab.item
        if it is None:
            return
        self.b_play.setText("▶ Xem lại")
        v0 = (it.edit or {}).get(d["key"])
        base = float(v0 if v0 is not None else tab.rows[d["key"]].default)
        pts = [base] + d["stops"] + [base]
        self.auto = a = QVariantAnimation(self)
        self.demo_of = (tab, it, copy.deepcopy(it.edit))
        a.setDuration(d["ms"])
        a.setStartValue(0.0)
        a.setEndValue(float(len(pts) - 1))

        def step(x):
            i = min(int(x), len(pts) - 2)
            t = x - i
            t = min(1.0, t * 1.35)                          # tới nơi thì dừng một nhịp cho kịp nhìn
            tab.set_value(d["key"], pts[i] + (pts[i + 1] - pts[i]) * t * t * (3 - 2 * t), True)
        a.valueChanged.connect(step)
        a.finished.connect(self.stop)
        QApplication.instance().installEventFilter(self)
        a.start()

    def stop(self):
        """Dừng xem thử, trả ảnh về như trước khi xem."""
        self.once.stop()
        a, self.auto = self.auto, None
        if a is None:
            return
        QApplication.instance().removeEventFilter(self)
        a.stop()
        a.deleteLater()
        tab, it, edit = self.demo_of
        it.edit = edit
        if tab.item is it:
            tab.reload_edit()

    def _later_refresh(self):
        """Demo có thể mở / đóng panel: tính lại vùng sáng khi bố cục đã yên."""
        QTimer.singleShot(60, lambda: self.isVisible() and self._again())

    def _again(self):
        st = self.steps[self.i]
        self.hole = self._target_rect(st)
        self.also = self._rect(st["also"]()) if st.get("also") else QRectF()
        self._place_bubble()

    def eventFilter(self, obj, e):
        if e.type() == QEvent.MouseButtonPress and self.auto is not None and isinstance(obj, QWidget) and not self.isAncestorOf(obj):
            self.stop()                                     # người học tự kéo: nhường
        return super().eventFilter(obj, e)

    # ------------------------------------------------------------ vùng sáng
    def _rect(self, t):
        """Widget / danh sách widget / (widget, QRect) -> khung theo cửa sổ chính."""
        if isinstance(t, tuple):
            w, r = t
            return QRectF(QRect(w.mapTo(self.host, r.topLeft()), r.size()))
        if isinstance(t, list):
            out = QRectF()
            for w in t:
                out = out.united(self._rect(w))
            return out
        return super()._target_rect({"target": lambda: t})

    def _target_rect(self, st):
        fn = st.get("target")
        return self._rect(fn()) if fn else QRectF()

    def _place_bubble(self):
        r, side = self.hole, not self.also.isNull() and self.hole.left() > NARROW + 40
        self.bubble.setFixedWidth(NARROW if side else WIDE)
        super()._place_bubble()
        if side:                                            # để trống ảnh cho dễ thấy kết quả
            b = self.bubble
            y = min(max(70, r.center().y() - b.height() / 2), self.height() - b.height() - 8)
            b.move(8, int(y))
            self.side = None
        self._cut()

    def _cut(self):
        """Khoét vùng sáng khỏi lớp phủ để bấm thử được vào công cụ bên dưới."""
        full = QRegion(self.rect())
        if self.steps[self.i].get("hands", True):
            for h in (self.hole, self.also):
                if not h.isNull():
                    full -= QRegion(h.adjusted(5, 5, -5, -5).toRect())
        self.setMask(full + QRegion(self.bubble.geometry()))

    def _anim_step(self, v):
        self.clearMask()
        super()._anim_step(v)

    def paintEvent(self, e):
        if self.also.isNull():
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        for h in (self.hole, self.also):
            if not h.isNull():
                q = QPainterPath()
                q.addRoundedRect(h, 8, 8)
                path = path.subtracted(q)
        p.fillPath(path, QColor(0, 0, 0, 150))
        for w, c in ((6, QColor(43, 134, 245, 90)), (2, QColor("#4b9bff"))):
            p.setPen(QPen(c, w))
            p.drawRoundedRect(self.hole, 8, 8)

    def mousePressEvent(self, e):
        self.setFocus()
        e.accept()
