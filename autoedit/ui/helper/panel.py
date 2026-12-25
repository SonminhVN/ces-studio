"""Khung trò chuyện của trợ lý: nổi ở góc phải dưới cửa sổ, mở bằng nút cạnh dấu ? hoặc phím F2.

Một câu đi qua: đọc câu (ai/helper.py) -> chọn việc -> trả lời, chỉ nút (Tour một bước), hoặc làm thay (acts.py). Không chắc thì hỏi lại,
người dùng chọn đúng ý nào thì nhớ câu đó cho lần sau (cfg["app"]["helper_known"])."""
from __future__ import annotations

import html
import os
import re

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget

from autoedit import host, paths
from autoedit.ai import helper, wish
from autoedit.ui import tabs
from autoedit.ui.common import theme
from autoedit.ui.helper import plan
from autoedit.ui.helper.acts import Ask, Done, Job, Sorry
from autoedit.ui.helper.skills import BY_KEY

WIDE, TALL, GAP = 372, 540, 14
KNOWN = 200                     # nhớ nhiều nhất bấy nhiêu câu người dùng đã chỉ đúng ý
CSS = f"""
#helper {{ background:#262626; border:1px solid #3d3d3d; border-radius:12px; }}
#helperHead {{ background:transparent; border-bottom:1px solid #353535; }}
#helperTitle {{ color:{theme.TEXT_HI}; font-size:13px; font-weight:600; }}
#helperClose {{ background:transparent; color:#8e8e8e; border:none; font-size:13px; padding:2px 6px; }}
#helperClose:hover {{ color:#ffffff; }}
#helper QScrollArea, #helperBody {{ background:transparent; border:none; }}
QFrame#mine {{ background:{theme.ACCENT}; border-radius:10px; }}
QFrame#mine QLabel {{ color:#ffffff; font-size:12.5px; }}
QFrame#yours {{ background:#323232; border-radius:10px; }}
QFrame#yours QLabel {{ color:#dcdcdc; font-size:12.5px; }}
QPushButton#act {{ background:{theme.ACCENT}; color:#ffffff; border:none; border-radius:6px; padding:5px 10px; font-size:12px; font-weight:600; }}
QPushButton#act:hover {{ background:{theme.ACCENT_HI}; }}
QPushButton#chip {{ background:#3b3b3b; color:#dcdcdc; border:none; border-radius:6px; padding:5px 10px; font-size:12px; text-align:left; }}
QPushButton#chip:hover {{ background:#484848; color:#ffffff; }}
QPushButton#act:disabled, QPushButton#chip:disabled {{ background:#2c2c2c; color:#6f6f6f; }}
#helperAsk {{ background:{theme.WELL}; color:{theme.TEXT_HI}; border:1px solid #3d3d3d; border-radius:8px; padding:7px 10px; font-size:12.5px; }}
#helperAsk:focus {{ border-color:{theme.ACCENT}; }}
"""
TRY = {"culling": ("lọc 100 tấm đẹp nhất, mỗi người 2-3 tấm, chỉnh màu, da trắng, không cháy sáng", "full auto tất cả ảnh", "loại ảnh mờ", "xuất ảnh đã tag"), "develop": ("tăng sáng 0.3", "làm mờ nền", "khử nhiễu", "xem ảnh gốc"),
       "retouch": ("làm mịn da thế nào", "xoá mụn ở đâu"), "export": ("xuất ảnh cho facebook", "gắn logo ở đâu", "ảnh xuất ra nằm đâu"), "edit": ()}
# câu ngắn nói tiếp việc vừa nhắc: "ở đâu", "làm luôn đi"
SAME = re.compile(r"^(o dau|cho nao|o cho nao|chi (toi|minh|di|cho toi)|dan toi toi do|nam o dau|no o dau|mo no( ra)?)$")
GO = re.compile(r"^(ok |uh |u |vay |the )?(ok|uh|co|dung vay|duoc|lam (di|luon|luon di|giup toi|cho toi|ho toi)|dung roi|dong y|ok lam di|bat no( len)?( di)?|chay di|tien hanh)$")
NO = re.compile(r"^(thoi|thoi (khoi|di|dung|bo di)|khoi|huy|huy di|bo di|khong|khong can|dung)$")
ADD = re.compile(r"^(them|va|nho|doi|chi|con|uu tien|khong|dung|a|ma|nhung|cho)\b")            # câu nói thêm vào kế hoạch
VERBS = set("mo bat tat chay lam ap tang giam xuat chon loc loai gan xoa crop cat khu nang ha keo copy chep dan sync dong bo huy hoan tac chuyen doi cham danh tag them dat nhap cho "
            "giup hay export upload gui in chieu sua cuu tach tao reset don gom gop lay tim nhan ve qua vao xep dao can khop xoay phuc undo hien chi thu phong de cai dua".split())


def wolf(name, high, near):
    """Linh vật sói, cao `high` điểm, nét trên màn hình mật độ cao."""
    k = near.devicePixelRatioF()
    pm = QPixmap(os.path.join(paths.UI_ASSETS_DIR, name)).scaledToHeight(round(high * k), Qt.SmoothTransformation)
    pm.setDevicePixelRatio(k)
    return pm


class Bubble(QFrame):
    """Một lời thoại, kèm các nút."""

    def __init__(self, text, mine=False, buttons=()):
        super().__init__()
        self.setObjectName("mine" if mine else "yours")
        v = QVBoxLayout(self)
        v.setContentsMargins(11, 8, 11, 9)
        v.setSpacing(7)
        self.label = QLabel(text)
        self.label.setTextFormat(Qt.RichText)
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.label.setMaximumWidth(WIDE - 74)
        flat = html.unescape(re.sub(r"<br>|<[^>]+>", " ", text))
        if self.label.fontMetrics().horizontalAdvance(flat) < WIDE - 130:          # câu ngắn: một dòng
            self.label.setWordWrap(False)
        else:                                                                     # để mặc thì Qt thu nhãn hẹp quá mức
            self.label.setMinimumWidth(WIDE - 74)
        v.addWidget(self.label)
        self.buttons = []
        for name, fn, main in buttons:
            b = QPushButton(name)
            b.setObjectName("act" if main else "chip")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=fn: self._press(f))
            self.buttons.append(b)
            v.addWidget(b, 0, Qt.AlignLeft)

    def _press(self, fn):
        for b in self.buttons:                      # mỗi câu chỉ bấm một lần
            b.setEnabled(False)
        fn()


class Helper(QFrame):
    def __init__(self, main):
        super().__init__(main)
        self.m, self.brain, self.book = main, None, None
        self.last = None                            # việc vừa nói tới, cho câu "ở đâu", "làm đi"
        self.todo, self.wait = [], None             # các bước còn lại (hàm không tham số) của một lệnh nhiều việc; bước đang chờ
        self.plan = None                            # yêu cầu trọn gói đang chờ người dùng gật đầu (ai/wish.py)
        self.setObjectName("helper")
        self.setStyleSheet(CSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QWidget()
        head.setObjectName("helperHead")
        h = QHBoxLayout(head)
        h.setContentsMargins(14, 9, 8, 9)
        ic = QLabel()
        ic.setPixmap(wolf("soi_dau.png", 24, self))
        h.addWidget(ic)
        t = QLabel("Trợ lý")
        t.setObjectName("helperTitle")
        h.addWidget(t, 1)
        x = QToolButton()
        x.setObjectName("helperClose")
        x.setText("✕")
        x.setToolTip("Đóng (Esc)")
        x.setCursor(Qt.PointingHandCursor)
        x.clicked.connect(self.hide)
        h.addWidget(x)
        v.addWidget(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("helperBody")
        self.talk = QVBoxLayout(body)
        self.talk.setContentsMargins(12, 12, 12, 12)
        self.talk.setSpacing(8)
        self.talk.addStretch(1)
        self.scroll.setWidget(body)
        v.addWidget(self.scroll, 1)
        bar = self.scroll.verticalScrollBar()
        bar.rangeChanged.connect(lambda _lo, hi: bar.setValue(hi))          # có lời mới, hay chữ xuống dòng làm khung dài ra: luôn thấy câu cuối
        low = QHBoxLayout()
        low.setContentsMargins(12, 6, 12, 12)
        self.e = QLineEdit()
        self.e.setObjectName("helperAsk")
        self.e.setPlaceholderText("Hỏi, hoặc bảo tôi làm...")
        self.e.setMaxLength(600)
        self.e.returnPressed.connect(self._enter)
        low.addWidget(self.e)
        v.addLayout(low)
        self.clock = QTimer(self)
        self.clock.setInterval(250)
        self.clock.timeout.connect(self._tick)
        main.installEventFilter(self)
        self.hide()

    # ------------------------------------------------------------ khung
    def toggle(self):
        if self.isVisible():
            self.hide()
            return
        if self.brain is None:
            self.brain = helper.Brain.load()
        if self.talk.count() == 1:
            self.hello()
        self._place()
        self.show()
        self.raise_()
        self.e.setFocus()

    def _place(self):
        w, h = self.m.width(), self.m.height()
        tall = min(TALL, h - 130)
        self.setGeometry(w - WIDE - GAP, h - tall - GAP - 22, WIDE, tall)

    def eventFilter(self, obj, e):
        if obj is self.m and e.type() == QEvent.Resize and self.isVisible():
            self._place()
        return False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def tab(self):
        return tabs.ALL[self.m.tabs.currentIndex()]

    def hello(self):
        pic = QLabel()
        pic.setPixmap(wolf("soi.png", 150, self))
        pic.setAlignment(Qt.AlignCenter)
        self.talk.addWidget(pic)
        self.say("Chào bạn. Hỏi tôi cách dùng app, tôi chỉ tận nơi. Hoặc bảo tôi làm luôn, ví dụ:",
                 [(s, lambda s=s: self.ask(s), False) for s in TRY.get(self.tab()) or TRY["culling"]])

    def _add(self, b, right=False):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        if right:
            row.addStretch(1)
        row.addWidget(b)
        if not right:
            row.addStretch(1)
        w = QWidget()
        w.setLayout(row)
        self.talk.addWidget(w)
        while self.talk.count() > 80:                   # trò chuyện dài thì bỏ bớt lời cũ nhất
            old = self.talk.takeAt(1).widget()
            old.deleteLater()
        return b

    def say(self, text, buttons=()):
        return self._add(Bubble(host.keys(text), False, buttons))

    # ------------------------------------------------------------ nghe
    def _enter(self):
        t = self.e.text().strip()
        self.e.clear()
        if t:
            self.ask(t)

    def ask(self, text):
        """Một câu của người dùng."""
        self._add(Bubble(html.escape(text), True), right=True)
        if self.m.learn is not None:
            return self.say("Đang ở chế độ Learn. Thoát Learn rồi tôi giúp bạn nhé.")
        flat = " ".join(helper.plain(w) for w in helper.words(text))
        if self._wished(text, flat):
            return
        if self.last and SAME.match(flat):
            return self.guide(self.last)
        if self.last and GO.match(flat) and self.last.do:
            return self._do(self.last, helper.Said(self.last_text))
        parts = helper.steps(text)
        ways = [(self.pick(p), p) for p in parts]
        if len(parts) > 1 and all(r[0][1] >= helper.MAYBE and BY_KEY[r[0][0]].do for r, _ in ways):
            self.todo = [lambda k=BY_KEY[r[0][0]], p=p: self._act(k, helper.Said(p)) for r, p in ways]
            return self._next()
        self.todo = []
        self.answer(text, self.pick(text))

    # ------------------------------------------------------------ yêu cầu trọn gói
    def _wished(self, text, flat):
        """Câu có nhiều ý ("100 tấm đẹp nhất, mỗi người 2, 3 tấm, da trắng, không cháy") -> kế hoạch, chờ gật đầu. Đang có kế hoạch thì câu ngắn
        kế tiếp là sửa kế hoạch. -> True: đã trả lời."""
        w, words = wish.read(text), len(flat.split())
        if self.plan:
            if GO.match(flat):
                self._start(self.plan)
                return True
            if NO.match(flat):
                self._stop()
                return True
            k, p = self.brain.rank(text)[0]
            tweak = w.count or w.per or w.share or False in (w.edit, w.out) or w.skin == 0 or ADD.match(flat)
            if w.ideas() and words <= 14 and (tweak or p < helper.SURE or not BY_KEY[k].order):
                return self._propose(self.plan.over(w))
            self.plan = None                                    # chuyển sang việc khác
        return self._propose(w) if w.whole(words) else False

    def _propose(self, w):
        try:
            text = plan.show(self.m, w)
        except Sorry as e:
            self.plan = None
            self.say(str(e))
            return True
        self.plan = w
        self.say(text, [("Làm luôn", lambda: self._start(w), True), ("Thôi", self._stop, False)])
        return True

    def _start(self, w):
        if self.wait or self.todo:
            return self.say("Tôi đang làm dở việc trước, xong tôi làm tiếp nhé.")
        self.plan, self.todo = None, plan.steps(self.m, w)
        self._next()

    def _guess(self, text):
        """Câu dài mà không khớp hẳn việc nào: bắt ý từng đoạn. -> các việc bắt được."""
        out = []
        for part in re.split(r"[,.;\n]| và | với | để | nhưng | mà | rồi ", text):
            if len(part.split()) > 1:
                k, p = self.brain.rank(part)[0]
                if p >= .4 and k not in ("other", "hello", "who", "thanks", "dumb") and BY_KEY[k] not in out:
                    out.append(BY_KEY[k])
        return out[:4]

    def pick(self, text):
        """[(tên việc, độ chắc)]: câu người dùng từng chỉ đúng ý thì theo đó."""
        known = self.m.cfg["app"].get("helper_known") or {}
        key = known.get(" ".join(helper.words(text)))
        got = self.brain.rank(text)
        return [(key, 1.0)] + [g for g in got if g[0] != key] if key in BY_KEY else got

    def answer(self, text, rank):
        said = helper.Said(text)
        k, p = BY_KEY[rank[0][0]], rank[0][1]
        if k.key == "other" or p < helper.MAYBE:
            near = [BY_KEY[n] for n, q in rank[:3] if q > helper.HINT]
            if near and near[0] is k and not {"other", "hello", "thanks", "who"} & {s.key for s in near}:       # chưa đủ chắc, nhưng ý đúng thường nằm trong mấy việc đầu
                return self.offer(text, [BY_KEY[n] for n, _q in rank[:3] if n != "dumb"])
            return self.search(text, rank)
        if not k.at and not k.do and not k.learn:                     # chào hỏi
            return self.say(k.text, [(s, lambda s=s: self.ask(s), False) for s in TRY.get(self.tab(), ())[:3]] if k.key in ("hello", "who", "dumb") else ())
        self.last, self.last_text = k, text
        order = k.do and not said.ask and not said.where and (k.order or set(said.flat.split()[:5]) & VERBS or (k.key == "slider" and (said.nums or said.up or " qua" in said.flat)))
        if p < helper.SURE:
            near = [BY_KEY[n] for n, q in rank[:4] if n != "other" and q > .04][:3]
            return self.offer(text, near)
        if said.where and k.at:
            self.say(k.text)
            return self.guide(k)
        if order:
            return self._do(k, said)
        self.explain(k, text)

    def offer(self, text, near):
        self.say("Ý bạn là việc nào?", [(s.name, lambda s=s: self.chosen(text, s), False) for s in near] + [("Không phải các việc này", lambda: self.search(text, ()), False)])

    def explain(self, k, text):
        b = [("Chỉ cho tôi", lambda: self.guide(k), True)] if k.at else []
        if k.do:
            b.append(("Làm luôn" if k.at else "Mở giúp tôi", lambda: self._do(k, helper.Said(text)), not k.at))
        if k.learn:
            b.append(("Đọc thêm", lambda: self.m.open_help(k.learn), False))
        self.say(k.text, b)

    def chosen(self, text, k):
        """Người dùng chỉ đúng ý: nhớ câu này."""
        known = self.m.cfg["app"].setdefault("helper_known", {})
        known[" ".join(helper.words(text))] = k.key
        while len(known) > KNOWN:
            known.pop(next(iter(known)))
        self.m.save_cfg()
        self.answer(text, [(k.key, 1.0)])

    def search(self, text, rank):
        """Không có việc nào khớp: tìm trong sách hướng dẫn."""
        if self.book is None:
            with open(paths.BOOK, encoding="utf-8") as f:
                self.book = helper.Book(f.read())
        near = self._guess(text) if rank and len(text.split()) > 7 else []
        if len(near) > 1:
            return self.say("Câu này nhiều ý, tôi bắt được mấy việc sau. Bạn cần việc nào?", [(s.name, lambda s=s: self.explain(s, text), False) for s in near])
        sure = not rank or rank[0][0] != "other" or rank[0][1] < .8
        got = [g for g in self.book.find(text) if g[2] > 7 and g[1]] if sure else []           # find đã bỏ những đoạn chỉ trúng vài chữ của câu
        if not got:
            near = [BY_KEY[n] for n, q in rank[:4] if n != "other" and q > .05][:3]
            return self.say("Tôi chưa hiểu câu này. Bạn nói cách khác thử nhé" + (", hoặc ý bạn là:" if near else ". Tôi chỉ rành những việc trong app."),
                            [(s.name, lambda s=s: self.chosen(text, s), False) for s in near])
        head, quote, _s = got[0]
        quote = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(quote))
        quote = re.sub(r"\*(.+?)\*", r"<i>\1</i>", quote).replace("`", "")
        self.say(f"Trong sách hướng dẫn, mục <b>{html.escape(head)}</b>:<br>{quote}",
                 [("Đọc cả mục", lambda: self.m.open_help(head), True)] + [(h, lambda h=h: self.m.open_help(h), False) for h, _q, _s in got[1:]])

    # ------------------------------------------------------------ chỉ
    def guide(self, k):
        """Mở đúng tab, đúng panel rồi làm sáng nút."""
        from autoedit.ui.common import tour
        if not k.at:
            return self.say("Việc này nằm trong menu, không có nút riêng.<br>" + k.text)
        tab, prepare, target = k.at
        m = self.m
        if tab and not tabs.has(tab):
            return self.say(f"Bản này không có tab {tabs.NAMES.get(tab, tab)}.")
        if tab == "develop" and not m.develop_tab.item and not m.current_item():
            return self.say("Mở một ảnh trước đã, rồi tôi chỉ trong Develop.")
        if tab:
            m.go(tab)
        self.hide()
        step = {"title": k.name, "text": k.text, "learn": k.learn, "target": lambda: target(m), "prepare": (lambda: prepare(m)) if prepare else None}
        QTimer.singleShot(80, self, lambda: self._show(tour.Tour(m, [step], "helper", on_learn=m.open_help)))

    def _show(self, t):
        self.tour = t
        t.finished.connect(lambda _done: (self.show(), self.raise_()))
        t.start()

    # ------------------------------------------------------------ làm
    def _act(self, k, said):
        self.last, self.last_text = k, said.text
        return k.do(Job(self.m, said))

    def _do(self, k, said):
        self._run(lambda: self._act(k, said))

    def _result(self, r):
        if isinstance(r, Ask):
            self.say(r.text, [(r.button, lambda: self._run(r.run), True), ("Thôi", self._stop, False)])
            return
        if isinstance(r, str):
            r = Done(r)
        if r.text:
            self.say(r.text, ([("Hoàn tác", self.undo, False)] if r.undo and not r.busy else []) + [(t, lambda f=f: self._run(f), False) for t, f in r.more])
        if r.busy:
            self.wait = r
            self.clock.start()
        elif self.todo:
            QTimer.singleShot(150 if r.text else 0, self, self._next)

    def _run(self, fn):
        try:
            self._result(fn())
        except Sorry as e:
            self.todo = []
            self.say(str(e))

    def _stop(self):
        self.todo, self.plan = [], None
        self.say("Vậy thôi nhé.")

    def undo(self):
        q = self.m.quick_dev
        if q.undo_stack:
            q.undo()
            self.say("Đã hoàn tác.")
        else:
            self.say("Không còn bước nào để hoàn tác.")

    def _tick(self):
        """Việc đang chạy nền xong chưa."""
        if self.wait is None or self.wait.busy():
            return
        self.clock.stop()
        r, self.wait = self.wait, None
        try:
            note = r.note() if r.note else "Xong. " + (self.m.quick_dev.l_status.text() if r.undo else self.m.cull_panel.result.text() if self.m.cull_panel.result.isVisibleTo(self.m.cull_panel) else "")
        except Sorry as e:
            self.todo = []
            self.say(str(e))
            return
        self.say(note, [("Hoàn tác", self.undo, False)] if r.undo and not self.todo else ())
        if self.todo:
            self._next()

    def _next(self):
        """Bước kế tiếp của lệnh nhiều việc."""
        if self.todo:
            self._run(self.todo.pop(0))


def toggle(main):
    h = main.__dict__.get("_helper")
    if h is None:
        h = main._helper = Helper(main)
    h.toggle()
