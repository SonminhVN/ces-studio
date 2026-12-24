"""Thẻ mô tả công cụ: rê chuột lên một nút, thanh kéo, ô chọn rồi để yên một chút thì hiện tên, phím tắt và lời giải thích.

Lời giải thích lấy từ bài Learn của tab đang mở (ui/learn/l_*.py), nên thẻ và bài học luôn nói giống nhau; công cụ
không có trong bài thì dùng dòng gợi ý (toolTip) của chính nó hoặc hovertext.py. Đang hiện thẻ mà bấm F1 thì mở sách đúng mục đó.
Đồng hồ nhẹ hỏi vị trí chuột 8 lần mỗi giây, không chặn sự kiện của cả app nên không làm giao diện chậm đi."""
from __future__ import annotations

import re
import time

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QApplication, QFormLayout, QHBoxLayout, QLabel, QVBoxLayout,
                               QWidget)

from autoedit import host
from autoedit.ui import tabs
from autoedit.ui.common.hovertext import more

REST, NEXT = .55, .2            # chuột đứng yên bao lâu thì hiện; vừa xem thẻ khác xong thì hiện nhanh hơn (giây)
POLL = 120
BIG = 130                       # vùng cao hơn mức này (lưới ảnh, cả panel) không coi là một công cụ
WIDTH = 300
SIDE = 480                      # cột hẹp hơn mức này là cột công cụ
PLAIN = ("Nhấp đúp để về mặc định", "Nhấp để thu gọn / mở ra")
KEYS = re.compile(r"\s*\(((?:(?:Ctrl|Shift|Alt)\s?\+\s?)*(?:[A-Z0-9\\\[\]=+-]|F\d{1,2}|Space|Enter|Esc|Delete|Tab|[←→↑↓])(?: / [^()]{1,14})?)\)")
CSS = """
QLabel { background:transparent; border:none; }
QLabel#hcTitle { color:#ffffff; font-size:13px; font-weight:700; }
QLabel#hcKey { color:#dfe6f0; background:#3d444f; border:1px solid #566071; border-radius:4px; padding:1px 6px; font-size:11px; }
QLabel#hcText { color:#ced5df; font-size:12px; }
QLabel#hcFoot { color:#7f8a9b; font-size:10.5px; }
"""


class Card(QWidget):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 9, 12, 9)
        v.setSpacing(5)
        h = QHBoxLayout()
        self.title, self.key, self.text, self.foot = QLabel(), QLabel(), QLabel(), QLabel("F1: đọc thêm trong sách hướng dẫn")
        for lab, name in ((self.title, "hcTitle"), (self.key, "hcKey"), (self.text, "hcText"), (self.foot, "hcFoot")):
            lab.setObjectName(name)
            lab.setTextFormat(Qt.RichText if lab in (self.title, self.text) else Qt.PlainText)
        self.title.setWordWrap(True)
        self.text.setWordWrap(True)
        h.addWidget(self.title, 1)
        h.addWidget(self.key, 0, Qt.AlignTop)
        v.addLayout(h)
        v.addWidget(self.text)
        v.addWidget(self.foot)
        self.setFixedWidth(WIDTH)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#4b5666"), 1))
        p.setBrush(QColor("#2b2f36"))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 8, 8)

    def fill(self, title, key, text, learn):
        self.title.setText(title)
        self.key.setText(host.keys(key))
        self.key.setVisible(bool(key))
        self.text.setText(host.keys(text))
        self.text.setVisible(bool(text))
        self.foot.setVisible(bool(learn))
        self.setFixedHeight(self.layout().totalHeightForWidth(WIDTH))

    def place(self, w):
        """Trong cột công cụ thì đặt sang bên cạnh cột (không che các thanh bên dưới), chỗ khác thì đặt ngay dưới công cụ."""
        col, q = None, w
        while not q.isWindow():
            if q.width() <= SIDE and q.height() >= 300:
                col = q
            q = q.parentWidget()
        scr = w.screen().availableGeometry()
        top = w.mapToGlobal(QPoint(0, 0))
        if col is not None:
            x0 = col.mapToGlobal(QPoint(0, 0)).x()
            right = x0 + col.width() / 2 < q.mapToGlobal(QPoint(q.width() // 2, 0)).x()
            x, y = (x0 + col.width() + 8 if right else x0 - WIDTH - 8), top.y()
        else:
            x, y = top.x(), top.y() + w.height() + 6
            if y + self.height() > scr.bottom():
                y = top.y() - self.height() - 6
        self.move(min(max(x, scr.left() + 6), scr.right() - WIDTH - 6), min(max(y, scr.top() + 6), scr.bottom() - self.height() - 6))


def split_keys(s):
    """"Move (V)" -> ("Move", "V")."""
    m = KEYS.search(s)
    return (KEYS.sub("", s, 1).strip(), m.group(1)) if m else (s.strip(), "")


def _html(s):
    return s if re.search(r"<(b|br|i)\b", s) else s.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")


def own_name(w):
    """Tên công cụ lấy từ chính nó (chữ trên nút, nhãn của thanh kéo)."""
    lab = getattr(w, "lab", None)
    if not isinstance(lab, QLabel) and not isinstance(w, QAbstractButton) and w.parentWidget() is not None:
        f = w.parentWidget().layout()
        i = f.indexOf(w) if f is not None else 0
        lab = f.labelForField(w) if isinstance(f, QFormLayout) else f.itemAt(i - 1).widget() if i > 0 else None      # nhãn đứng trước
    s = lab.text() if isinstance(lab, QLabel) else w.text() if isinstance(w, QAbstractButton) else ""
    s = re.sub(r"^[^\w(]+", "", s.replace("&&", "&").replace("\n", " ")).strip(" :·")
    return s if len(s) > 1 or s in "XYWH" else ""


class HoverCards(QObject):
    """main.cards. info(widget) -> (tên, phím tắt, lời, mục trong sách, widget công cụ) hoặc None."""

    def __init__(self, main):
        super().__init__(main)
        self.main, self.card = main, None
        self.at, self.since, self.seen = None, 0.0, 0.0
        self.w = self.muted = None              # widget dưới chuột; widget vừa bấm (không hiện nữa tới khi rời đi)
        self.took = []                          # toolTip mượn tạm trong lúc hiện thẻ, để Qt không hiện thêm khung của nó
        self.learn = ""
        self.index_of = (-1, 0.0, {})
        self.t = QTimer(self)
        self.t.setInterval(POLL)
        self.t.timeout.connect(self._poll)
        self.apply_cfg()

    def apply_cfg(self):
        if self.main.cfg["app"].get("hover_help", True):
            self.t.start()
        else:
            self.t.stop()
            self.hide()

    # ------------------------------------------------------------ theo dõi chuột
    def _poll(self):
        p = QCursor.pos()
        if self.at is None or (p - self.at).manhattanLength() > 3:
            self.at, self.since = p, time.monotonic()
            w = QApplication.widgetAt(p)
            if w is not self.w:
                self._enter(w)
            return
        if (self.w is None or self.muted is not None or self.visible() or QApplication.activePopupWidget() or QApplication.mouseButtons()
                or QApplication.activeWindow() is None):            # app khác đang ở trên
            return
        now = time.monotonic()
        if now - self.since >= (NEXT if now - self.seen < .8 else REST):
            self.show(self.w)

    def _enter(self, w):
        old = self.w
        if self.visible():
            self.seen = time.monotonic()
            if w is not None and self.card.owner is not None and self.card.owner.isAncestorOf(w):
                self.w = w                      # vẫn trong cùng một công cụ (nhãn, thanh, ô số)
                return
            self.hide()
        try:
            if old is not None:
                old.removeEventFilter(self)
        except RuntimeError:                    # widget đã bị huỷ
            pass
        self.w, self.muted = w, None
        if w is not None:
            w.installEventFilter(self)

    def eventFilter(self, w, e):
        t = e.type()
        if t in (QEvent.MouseButtonPress, QEvent.Wheel, QEvent.MouseButtonDblClick):
            self.dismiss()
        return False

    def dismiss(self):
        """Ẩn, và không hiện lại cho công cụ này tới khi chuột rời đi."""
        self.muted = self.w
        self.hide()

    def visible(self):
        return self.card is not None and self.card.isVisible()

    # ------------------------------------------------------------ nội dung
    def index(self):
        """{id(widget): (widget, tên, lời, mục)} của tab đang mở, dựng lại sau mỗi 20 giây vì panel có thể đổi.
        Giữ cả widget để id không bị dùng lại cho widget mới."""
        tab, now = self.main.tabs.currentIndex(), time.monotonic()
        if self.index_of[0] == tab and now - self.index_of[1] < 20:
            return self.index_of[2]
        from autoedit.ui.learn.picker import lessons
        out = {}
        for ch in lessons({"culling": "import"}.get(tabs.ALL[tab], tabs.ALL[tab])).chapters(self.main):
            for st in ch["steps"]:
                for name, text, target, *_ in st.get("items") or [(st["title"], st["text"], st.get("target"))]:
                    try:
                        got = target() if target else None
                    except Exception:   # noqa: BLE001   công cụ chưa được tạo (tab chưa mở tới)
                        continue
                    for w in got if isinstance(got, list) else [got]:
                        if w is not None and not isinstance(w, tuple):
                            out.setdefault(id(w), (w, name, text, st.get("learn")))
        self.index_of = (tab, now, out)
        return out

    def info(self, w):
        """Đi từ widget dưới chuột lên cha, gặp công cụ đầu tiên có lời mô tả thì trả về (tên, phím, lời, mục, widget)."""
        top = w.window()
        idx = self.index() if top is self.main else {}
        while w is not None and w is not top:
            _, name, text, learn = idx.get(id(w)) or (w, "", "", "")
            tip = "" if w.toolTip() in PLAIN else w.toolTip()
            if (w.height() <= BIG or tip) and not isinstance(w, QAbstractItemView):
                first, rest = (tip.split("\n", 1) + [""])[:2]
                title, key = split_keys(name or own_name(w))
                short, k = split_keys(first)
                if not title and len(short) <= 45:          # nút chỉ có hình: dòng đầu của gợi ý là tên
                    title, tip = short, rest
                elif k:
                    tip = "\n".join(filter(None, (short, rest)))
                text = text or "<br>".join(filter(None, (_html(tip), more(title))))
                if title and text or tip or short and first:
                    return title or "Công cụ", key or k, text, learn, w
            w = w.parentWidget()
        return None

    # ------------------------------------------------------------ hiện / ẩn
    def show(self, w):
        try:
            got = self.info(w)
        except RuntimeError:
            return
        if not got:
            self.muted = w
            return
        title, key, text, self.learn, owner = got
        if self.card is None:
            self.card = Card()
        self.card.owner = owner
        while w is not None:
            if w.toolTip():
                self.took.append((w, w.toolTip()))
                w.setToolTip("")
            w = None if w.isWindow() else w.parentWidget()
        self.card.fill(title, key, text, self.learn)
        self.card.place(owner)
        self.card.show()

    def hide(self):
        for w, tip in self.took:
            try:
                if not w.toolTip():                     # app vừa đặt gợi ý mới thì giữ cái mới
                    w.setToolTip(tip)
            except RuntimeError:
                pass
        self.took = []
        if self.visible():
            self.card.hide()
