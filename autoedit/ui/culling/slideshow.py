"""Live Slide Show: chiếu ảnh toàn màn hình, ảnh mới chụp vào tới nơi thì hiện ngay (màn hình ở sân, ở bàn thư ký)."""
from __future__ import annotations

import os

from PySide6.QtCore import QPropertyAnimation, QRectF, Qt, QThreadPool, QTimer, Property
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QWidget

from autoedit import host
from autoedit.ui.common import theme
from autoedit.ui.common.jobs import FnJob, FnSignal

HIDE_MS = 2500                                     # thanh điều khiển tự ẩn khi chuột đứng yên
HELP = "Space dừng / chạy · ← → chuyển ảnh · 1-5 chấm sao · T tag · Esc thoát"


class SlideShow(QWidget):
    def __init__(self, main, items, first, follow=True):
        """follow: chiếu theo lưới, kể cả ảnh vào sau; False: chỉ các ảnh đưa vào."""
        super().__init__(None, Qt.Window)
        self.main, self.items, self.follow = main, list(items), follow
        self.c = main.cfg.setdefault("slideshow", {})
        self.at = first if any(i is first for i in self.items) else self.items[0]
        self.seen = {i.path for i in main.model.items}
        self.fresh = []                            # ảnh mới vào, chờ chiếu
        self.pix, self.loading, self.gen = {}, set(), 0
        self.old, self._fade, self.playing = None, 1.0, True
        self.shown = None                          # ảnh đang nằm trên màn hình
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Trình chiếu")
        self.setMouseTracking(True)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.sig = FnSignal(self)
        self.sig.done.connect(self._loaded)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        self.look = QTimer(self)                   # xem có ảnh mới trong lưới không
        self.look.setInterval(400)
        self.look.timeout.connect(self._look)
        self.hide_t = QTimer(self)
        self.hide_t.setSingleShot(True)
        self.hide_t.setInterval(HIDE_MS)
        self.hide_t.timeout.connect(self._hide_bar)
        self.anim = QPropertyAnimation(self, b"fade", self)
        self.anim.setDuration(350)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self._ui_bar()

    def _ui_bar(self):
        self.bar = b = QWidget(self)
        b.setObjectName("slideBar")
        b.setStyleSheet(theme.flat_css("#slideBar") + "#slideBar{background:rgba(24,24,24,225);border-radius:10px}"
                        "#slideBar QLabel,#slideBar QCheckBox{color:#d8d8d8}")
        h = QHBoxLayout(b)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(12)

        def btn(text, fn, tip=""):
            x = QPushButton(text)
            x.setFocusPolicy(Qt.NoFocus)
            x.setToolTip(tip)
            x.clicked.connect(fn)
            h.addWidget(x)
            return x
        btn("‹", lambda: self.step(-1), "Ảnh trước (←)")
        self.b_play = btn("Dừng", self.toggle, "Space")
        self.b_play.setMinimumWidth(64)
        btn("›", lambda: self.step(1), "Ảnh sau (→)")
        h.addWidget(QLabel("Mỗi ảnh"))
        self.s_sec = QDoubleSpinBox()
        self.s_sec.setRange(.5, 60)
        self.s_sec.setSingleStep(.5)
        self.s_sec.setDecimals(1)
        self.s_sec.setSuffix(" giây")
        self.s_sec.setValue(float(self.c.get("sec", 4)))
        self.s_sec.valueChanged.connect(lambda v: self._save(sec=v))
        h.addWidget(self.s_sec)
        self.k = {}
        for key, text, on in (("edited", "Bản đã chỉnh", True), ("live", "Ảnh mới hiện ngay", True), ("loop", "Chiếu vòng lại", True),
                              ("name", "Hiện tên ảnh", False)):
            if key == "live" and not self.follow:
                continue
            w = self.k[key] = QCheckBox(text)
            w.setFocusPolicy(Qt.NoFocus)
            w.setChecked(bool(self.c.get(key, on)))
            w.toggled.connect(lambda v, key=key: self._opt(key, v))
            h.addWidget(w)
        btn("Thoát", self.close, "Esc")
        b.adjustSize()

    # ------------------------------------------------------------ thiết lập
    def _save(self, **kw):
        self.c.update(kw)
        self.main.save_cfg()

    def _opt(self, key, on):
        self._save(**{key: on})
        if key == "edited":
            self.gen += 1
            self.pix.clear()
            self.loading.clear()
            self._want(self.at)
        self.update()

    def on(self, key):
        w = self.k.get(key)
        return w is not None and w.isChecked()

    # ------------------------------------------------------------ chiếu
    def start(self):
        s = self.main.screen()
        if s is not None:
            self.setGeometry(s.geometry())
        self.showFullScreen()
        self.setFocus()
        self._wake()
        self.look.start()
        self._want(self.at)

    def _side(self):
        r = self.devicePixelRatioF()
        return int(max(self.width(), self.height()) * r) or 1920

    def _want(self, it):
        """Tải ảnh ở luồng nền; tới nơi thì _loaded hiện lên."""
        if it is None or it.path in self.pix or it.path in self.loading:
            if it is self.at and it is not None and it.path in self.pix:
                self._show()
            return
        self.loading.add(it.path)
        self.pool.start(FnJob(self.gen, self.main.photo_fn(it, self._side(), edited=self.on("edited")), self.sig, it.path))

    def _loaded(self, gen, img, path):
        if gen != self.gen:
            return
        self.loading.discard(path)
        self.pix[path] = QPixmap() if isinstance(img, str) else QPixmap.fromImage(img)
        if self.at is not None and path == self.at.path:
            self._show()

    def _show(self):
        if self.shown is not self.at:
            self.old = self.pix.get(self.shown.path) if self.shown is not None else None
            self.shown = self.at
            self.anim.stop()
            self.anim.start()
        self.update()
        nxt = self._next(1)
        self._want(nxt)
        keep = {i.path for i in (self.shown, nxt) if i is not None}
        self.pix = {p: v for p, v in self.pix.items() if p in keep}
        if self.playing:
            self.timer.start(int(self.s_sec.value() * 1000))

    def _next(self, d):
        """Ảnh kế (d = 1) hoặc trước (d = -1); hết danh sách mà không chiếu vòng thì None."""
        if d > 0 and self.fresh:
            return self.fresh[0]
        n = next((k for k, i in enumerate(self.items) if i is self.at), -1) + d
        if 0 <= n < len(self.items):
            return self.items[n]
        return self.items[n % len(self.items)] if self.items and self.on("loop") else None

    def step(self, d):
        nxt = self._next(d)
        self.timer.stop()
        if nxt is None:
            if self.playing and d > 0 and not self.follow:
                self.toggle()
            elif self.playing:                     # hết ảnh: đứng ở tấm cuối, chờ ảnh mới
                self.timer.start(1000)
            return
        if self.fresh and nxt is self.fresh[0]:
            self.fresh.pop(0)
        self.at = nxt
        self._want(nxt)

    def advance(self):
        self.step(1)

    def _look(self):
        if not self.follow or not self.main.catalog:
            return
        self.items = self.main.shown_items()
        if not any(i is self.at for i in self.items) and self.items and self.at.path not in self.main.catalog.by_path:
            self.at = self.items[0]                # ảnh đang chiếu vừa bị xoá, hoặc đổi thư mục
            self._want(self.at)
        new = [i for i in self.main.model.items if i.path not in self.seen]
        if new:
            self.seen |= {i.path for i in new}
            shown = {id(i) for i in self.items}
            self.fresh += [i for i in new if id(i) in shown] if self.on("live") else []
            if self.fresh and self.playing:        # ảnh vừa chụp: hiện ngay, không đợi hết giờ của ảnh đang chiếu
                self.step(1)

    def toggle(self):
        self.playing = not self.playing
        self.b_play.setText("Dừng" if self.playing else "Chạy")
        self.timer.start(int(self.s_sec.value() * 1000)) if self.playing else self.timer.stop()
        self._wake()

    # ------------------------------------------------------------ vẽ, phím, chuột
    def _get_fade(self):
        return self._fade

    def _set_fade(self, v):
        self._fade = v
        self.update()

    fade = Property(float, _get_fade, _set_fade)

    def _fit(self, pm):
        k = min(self.width() / max(1, pm.width()), self.height() / max(1, pm.height()))
        w, h = pm.width() * k, pm.height() * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        pm = self.pix.get(self.shown.path) if self.shown is not None else None
        for x, a in ((self.old, 1 - self._fade), (pm, self._fade if self.old is not None else 1)):
            if x is not None and not x.isNull() and a > 0:
                p.setOpacity(a)
                p.drawPixmap(self._fit(x), x, QRectF(x.rect()))
        p.setOpacity(1)
        f = QFont(self.font())
        f.setPointSizeF(host.pt(13))
        p.setFont(f)
        if pm is None or pm.isNull():
            p.setPen(QColor("#9a9a9a"))
            p.drawText(self.rect(), Qt.AlignCenter, "Đang tải ảnh..." if pm is None else f"Không đọc được {os.path.basename(self.shown.path)}")
        if self.shown is not None and self.on("name"):
            it = self.shown
            text = os.path.basename(it.path) + ("   " + "★" * it.rating if it.rating else "") + ("   Tag" if it.tag else "")
            r = p.fontMetrics().boundingRect(text).adjusted(-12, -6, 12, 6)
            r.moveTopLeft(self.rect().topLeft())
            r.translate(20, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor("#f0f0f0"))
            p.drawText(r, Qt.AlignCenter, text)
        if self.bar.isVisible():
            f.setPointSizeF(host.pt(10))
            p.setFont(f)
            p.setPen(QColor(230, 230, 230, 200))
            p.drawText(QRectF(0, self.bar.y() - 30, self.width(), 24), Qt.AlignCenter, HELP)

    def resizeEvent(self, _e):
        self.bar.move((self.width() - self.bar.width()) // 2, self.height() - self.bar.height() - 28)

    def _wake(self):
        self.unsetCursor()
        self.bar.show()
        self.hide_t.start()
        self.update()

    def _hide_bar(self):
        if self.bar.underMouse() or self.s_sec.hasFocus():
            self.hide_t.start()
            return
        self.bar.hide()
        self.setCursor(Qt.BlankCursor)
        self.update()

    def mouseMoveEvent(self, _e):
        self._wake()

    def mousePressEvent(self, e):
        self.setFocus()
        self.step(-1 if e.button() == Qt.RightButton else 1)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.close()
        elif k == Qt.Key_Space:
            self.toggle()
        elif k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown):
            self.step(1)
        elif k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp):
            self.step(-1)
        elif Qt.Key_0 <= k <= Qt.Key_5 and self.shown is not None:
            self.shown.rating = k - Qt.Key_0
            self.main._touch([self.shown])
            self.update()
        elif k == Qt.Key_T and self.shown is not None:
            self.main._set_tag([self.shown], not self.shown.tag)
            self.update()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.gen += 1
        for t in (self.timer, self.look, self.hide_t):
            t.stop()
        self.pool.clear()
        self.pool.waitForDone(3000)
        if self.main.__dict__.get("show_win") is self:
            self.main.show_win = None
        if self.shown is not None and self.main.catalog and self.shown.path in self.main.catalog.by_path:
            self.main._reselect(self.shown)        # về lưới ở đúng tấm vừa xem
        super().closeEvent(e)
