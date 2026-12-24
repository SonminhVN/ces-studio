"""Phím tắt và chế độ màn hình của tab Develop, theo Lightroom Classic (Windows).

KeysMixin được DevelopTab kế thừa. Cửa sổ chính đăng ký các phím trong shortcut_map() (chỉ chạy khi đang ở
Develop); phím trùng với tab khác (P, Space, Ctrl+E, Ctrl+= ...) được cửa sổ chính chia theo tab đang mở.
Bảng phím đầy đủ: SHORTCUT_HELP (Ctrl+/ trong app)."""
from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QRect, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from autoedit import host
from autoedit.ui import tabs

# thanh Basic theo đúng thứ tự LrC (phím , . để chọn, + - để chỉnh)
BASIC_KEYS = ["temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "texture",
              "clarity", "dehaze", "vibrance", "saturation"]
BUMP = {"exposure": (0.1, 0.33), "temp": (2, 10), "tint": (2, 10)}     # (+/-, Shift + +/-); còn lại (5, 20)
PANEL_KEYS = {1: "Basic", 2: "Tone Curve", 3: "Color Mixer", 4: "Color Grading", 5: "Detail",
              6: "Lens Corrections", 7: "Transform", 8: "Effects", 9: "Calibration"}
LEFT_KEYS = {0: "Navigator", 1: "Presets", 2: "Snapshots", 3: "History"}
SEL_STYLE = "color:#ffffff;background:#3b5d86;border-radius:2px"
LAB_STYLE = "color:#bdbdbd;background:transparent"

SHORTCUT_HELP = [
    ("Chuyển module", [("G", "Culling (lưới ảnh)"), ("D", "Develop"), ("Ctrl+E", "Mở ảnh ở tab Edit" if tabs.has("edit") else "Mở ảnh bằng app khác (Photoshop...)"),
                       (f"Ctrl+Alt+1 ... {len(tabs.SHOWN)}", " / ".join(tabs.NAMES[k] for k in tabs.SHOWN))]),
    ("Xem ảnh", [("Nhấp chuột trái", "Phóng to đúng chỗ nhấp · nhấp lần nữa: về Fit"), ("Z / Space", "Fit ↔ 1:1"),
                 ("Ctrl+= / Ctrl+-", "Phóng to / thu nhỏ một nấc"), ("\\", "Trước / Sau"),
                 ("Y · Alt+Y · Shift+Y", "Trước|Sau trái-phải · trên-dưới · chia đôi"), ("J", "Báo cháy sáng / mất vùng tối"),
                 ("F", "Toàn màn hình (chỉ ảnh) · Esc để thoát"), ("L", "Lights Out: tối mờ → tắt đèn → bình thường"),
                 ("Tab", "Ẩn / hiện 2 cột bên"), ("Shift+Tab", "Ẩn / hiện mọi panel"), ("← / →", "Ảnh trước / sau")]),
    ("Đánh dấu", [("P", "Chọn (Pick = Tag)"), ("X", "Loại (Reject)"), ("U", "Bỏ đánh dấu"), ("0 – 5", "Số sao"),
                  ("6 / 7 / 8 / 9", "Nhãn đỏ / vàng / xanh lá / xanh dương")]),
    ("Quick Collection và lọc", [("B", "Đưa vào / bỏ khỏi Quick Collection"), ("Ctrl+B", "Chỉ hiện Quick Collection"),
                                 ("Ctrl+Alt+B", "Lưu Quick Collection thành bộ sưu tập"), ("Ctrl+Shift+B", "Bỏ hết ảnh khỏi Quick Collection"),
                                 ("Ctrl+L", "Tắt / bật bộ lọc ảnh đang đặt")]),
    ("Chỉnh ảnh", [(", / .", "Chọn thanh Basic trước / sau"), ("+ / -", "Tăng / giảm thanh đang chọn (Shift: bước lớn, giữ phím: chạy liên tục)"),
                   ("↑ ↓ ← →", "Sau khi bấm vào một thanh hay ô số: tăng / giảm từng nấc nhỏ (Shift: gấp 10)"),
                   ("Ctrl+U", "Auto Tone"), ("Ctrl+Shift+U", "Auto White Balance"), ("W", "Ống hút cân bằng trắng"),
                   ("V", "Đen trắng"), ("Ctrl+Shift+R", "Reset"), ("Ctrl+Alt+R", "Bỏ crop"),
                   ("Ctrl+Alt+Shift+M", "Match Total Exposures: đưa cả loạt về cùng độ sáng với ảnh đang xem"),
                   ("Ctrl+Alt+Shift+H / S / L", "Kéo trên ảnh để đổi Hue / Saturation / Luminance (N: thôi)"), ("Ctrl+Z / Ctrl+Shift+Z", "Hoàn tác / làm lại")]),
    ("Công cụ", [("R", "Crop"), ("Q", "Spot Removal"), ("Shift+W", "Masking"), ("M / Shift+M / K",
                 "Mask Linear / Radial / Brush"), ("O", "Hiện lớp phủ mask"), ("H", "Ẩn / hiện ghim"),
                 ("[ / ]", "Cỡ cọ nhỏ / lớn")]),
    ("Panel", [("Ctrl+1 … Ctrl+9", "Mở / đóng Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens, "
                "Transform, Effects, Calibration"), ("Ctrl+0", "Đóng mọi panel phải"),
               ("Ctrl+Shift+0 … 3", "Navigator, Presets, Snapshots, History")]),
    ("Copy / Sync", [("Ctrl+Shift+C / Ctrl+Shift+V", "Copy / Paste thiết lập"),
                     ("Ctrl+Alt+V", "Sync thiết lập gần nhất (Previous)"), ("Ctrl+Shift+S", "Sync... (chọn mục)"),
                     ("Ctrl+Alt+S", "Quick Sync (ảnh chọn trước → chọn sau)"),
                     ("Ctrl+Alt+M", "Đồng bộ màu theo ảnh đang xem, bù từng góc máy"), ("Ctrl+N", "Tạo Snapshot"),
                     ("Ctrl+Shift+N", "Tạo preset mới")]),
    ("Tệp", [("Ctrl+Shift+E", "Xuất ngay theo thiết lập lần trước"), ("Ctrl+Alt+X", "Mở tab Export"), ("Ctrl+Alt+E", "Mở bằng app khác"),
             ("Ctrl+T", "Chụp nối máy (Tethered Capture) · đang chụp: ẩn / hiện thanh"), ("Ctrl+R", "Mở thư mục chứa ảnh"), ("Ctrl+,", "Cài đặt"), ("Ctrl+/", "Bảng phím tắt này")]),
]


class _LightsOut(QWidget):
    """Lớp phủ lên cả cửa sổ trừ vùng ảnh (Lights Dim / Lights Off của LrC). Không chặn chuột."""

    def __init__(self, host, hole):
        super().__init__(host)
        self.hole, self.alpha, self.color = hole, 0, QColor("#000000")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        host.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(obj.rect())
        return False

    def set_alpha(self, a):
        self.alpha = a
        if a:
            self.setGeometry(self.parentWidget().rect())
            self.show()
            self.raise_()
            self.update()
        else:
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        r = QRect(self.hole.mapTo(self.parentWidget(), self.hole.rect().topLeft()), self.hole.size())
        col = QColor(self.color)
        col.setAlpha(self.alpha)
        full = self.rect()
        p.fillRect(QRect(full.left(), full.top(), full.width(), r.top() - full.top()), col)
        p.fillRect(QRect(full.left(), r.bottom() + 1, full.width(), full.bottom() - r.bottom()), col)
        p.fillRect(QRect(full.left(), r.top(), r.left() - full.left(), r.height()), col)
        p.fillRect(QRect(r.right() + 1, r.top(), full.right() - r.right(), r.height()), col)


class _ShortcutDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Phím tắt Develop (giống Lightroom Classic)")
        self.setStyleSheet("QDialog{background:#232323}QLabel{color:#cfcfcf}")
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setStyleSheet("QScrollArea{border:none;background:#232323}")
        body = QWidget()
        body.setStyleSheet("background:#232323")
        bl = QVBoxLayout(body)
        for title, rows in SHORTCUT_HELP:
            h = QLabel(title.upper())
            h.setStyleSheet("color:#8fb4e8;font-weight:600;margin-top:10px")
            bl.addWidget(h)
            for k, text in rows:
                rl = QHBoxLayout()
                kl = QLabel(host.keys(k))
                kl.setFixedWidth(230)
                kl.setStyleSheet("color:#ffffff;font-family:Consolas,monospace")
                rl.addWidget(kl)
                rl.addWidget(QLabel(text), 1)
                bl.addLayout(rl)
        bl.addStretch(1)
        sc.setWidget(body)
        lay.addWidget(sc)
        b = QPushButton("Đóng")
        b.clicked.connect(self.accept)
        lay.addWidget(b, 0, Qt.AlignRight)


class KeysMixin:
    """Dùng: self.main, self.preview, self.rows, self.w_left / w_right / w_film, self.panels, self.left_panels."""

    # ------------------------------------------------------------ bảng phím (cửa sổ chính đăng ký)
    def shortcut_map(self):
        """Phím -> việc làm của tab Develop. Bảng phím tắt trong app cũng lấy từ đây."""
        m = [
            ("R", lambda: self.toggle_tool("crop")),
            ("Q", lambda: self.toggle_tool("spot")),
            ("Shift+W", lambda: self.toggle_tool("mask")),
            ("M", lambda: self.new_mask("linear")),
            ("Shift+M", lambda: self.new_mask("radial")),
            ("K", lambda: self.new_mask("brush")),
            ("O", self.toggle_overlay),
            ("H", self.toggle_pins),
            ("J", self.toggle_clipping),
            ("Y", lambda: self.cycle_view("lr")),
            ("Alt+Y", lambda: self.cycle_view("tb")),
            ("Shift+Y", lambda: self.cycle_view("split_lr")),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+N", self.new_snapshot),
            ("Ctrl+Shift+N", self.save_dev_preset),
            ("Ctrl+Shift+U", self.auto_wb),
            ("[", lambda: self._key_action("size-")),
            ("]", lambda: self._key_action("size+")),
            ("U", self.flag_unflag),
            ("Tab", self.toggle_side_panels),
            ("Shift+Tab", self.toggle_all_panels),
            ("F", self.toggle_fullscreen),
            ("L", self.cycle_lights),
            (",", lambda: self.select_basic(-1)),
            (".", lambda: self.select_basic(1)),
            ("=", lambda: self.bump_basic(1, False)),
            ("+", lambda: self.bump_basic(1, True)),
            ("Shift+=", lambda: self.bump_basic(1, True)),
            ("-", lambda: self.bump_basic(-1, False)),
            ("_", lambda: self.bump_basic(-1, True)),
            ("Shift+-", lambda: self.bump_basic(-1, True)),
            ("Ctrl+0", self.collapse_right_panels),
            ("Ctrl+R", self.reveal_in_folder),
            ("Ctrl+/", self.show_shortcuts),
            ("Ctrl+T", lambda: self.main.tether.toggle_bar() if self.main.tether else self.main.start_tether()),
            ("Ctrl+Shift+A", lambda: self.main._reselect(self.main.current_item())),
            ("Ctrl+Alt+R", lambda: self.main.dev_menus.drop("Bỏ crop", ("rotate",), crop=True) if self.item else None),
            ("Ctrl+Alt+Shift+M", lambda: self.main.dev_menus.match_exposure()),
        ]
        m += [(f"Ctrl+Alt+Shift+{k}", lambda v=v: self.main.dev_menus.target(v)) for k, v in (("H", "hue"), ("S", "sat"), ("L", "lum"), ("N", ""))]
        m += [(f"Ctrl+{n}", lambda t=t: self.toggle_panel(t)) for n, t in PANEL_KEYS.items()]
        m += [(f"Ctrl+Shift+{n}", lambda t=t: self.toggle_panel(t, left=True)) for n, t in LEFT_KEYS.items()]
        return m

    # phím có ở cả tab khác: cửa sổ chính gọi hàm này khi đang ở Develop
    def dev_override(self):
        return {
            "P": self.flag_pick,
            "Space": self.toggle_zoom,
            "Ctrl+=": lambda: self.zoom_step(1),
            "Ctrl++": lambda: self.zoom_step(1),
            "Ctrl+-": lambda: self.zoom_step(-1),
        }

    # ------------------------------------------------------------ cờ
    def flag_pick(self):
        items = self.main.selected_items()
        if items:
            for it in items:
                it.reject = it.auto_reject = False
            self.main._set_tag(items, True)
            self._sync_flags()

    def flag_unflag(self):
        items = self.main.selected_items()
        if items:
            for it in items:
                it.reject = it.auto_reject = False
            self.main._set_tag(items, False)
            self._sync_flags()

    # ------------------------------------------------------------ panel
    def _all_panels(self, left=False):
        return list(self.left_panels if left else self.panels)

    def toggle_panel(self, title, left=False):
        for p in self._all_panels(left):
            if p.title.text() == title:
                if not (self.w_left if left else self.w_right).isVisible():
                    (self.w_left if left else self.w_right).show()
                    p.set_expanded(True)
                else:
                    p.set_expanded(not p.expanded)
                return

    def collapse_right_panels(self):
        for p in self._all_panels():
            p.set_expanded(False, notify=False)

    def toggle_side_panels(self):
        show = not (self.w_left.isVisible() or self.w_right.isVisible())
        self.w_left.setVisible(show)
        self.w_right.setVisible(show)

    def _chrome(self):
        mw = self.main
        return [self.w_left, self.w_right, self.w_film, getattr(mw, "header", None), mw.statusBar()]

    def toggle_all_panels(self):
        ws = [w for w in self._chrome() if w is not None]
        show = not any(w.isVisible() for w in ws)
        for w in ws:
            w.setVisible(show)

    # ------------------------------------------------------------ toàn màn hình / Lights Out
    def toggle_fullscreen(self):
        mw = self.main
        st = getattr(self, "_fs_state", None)
        if st is None:
            ws = [w for w in self._chrome() + [mw.menuBar()] if w is not None]
            self._fs_state = ([w for w in ws if w.isVisible()], mw.isFullScreen(), mw.isMaximized())
            for w in ws:
                w.hide()
            self.preview.bg = QColor(mw.pref("bg_full"))
            if not mw.isFullScreen():
                mw.showFullScreen()
            self._esc = QShortcut(QKeySequence("Esc"), mw)
            self._esc.setContext(Qt.WindowShortcut)
            self._esc.activated.connect(self.toggle_fullscreen)
        else:
            vis, was_fs, was_max = st
            self._fs_state = None
            for w in vis:
                w.show()
            self.preview.bg = QColor(mw.pref("bg"))
            if not was_fs:
                mw.showMaximized() if was_max else mw.showNormal()
            if getattr(self, "_esc", None) is not None:
                self._esc.setEnabled(False)
                self._esc.deleteLater()
                self._esc = None
        self.preview.update()

    def cycle_lights(self):
        """L: Lights Dim (mờ một phần) → Lights Off (che kín) → bình thường, như LrC. Màu và mức che ở Cài đặt > Giao diện."""
        if getattr(self, "_lights", None) is None:
            self._lights = _LightsOut(self.main, self.preview)
        dim = round(self.main.pref("lights_dim") * 2.55)
        self._lights.color = QColor(self.main.pref("lights_color"))
        self._lights.set_alpha({0: dim, 255: 0}.get(self._lights.alpha, 255))

    # ------------------------------------------------------------ thanh Basic bằng bàn phím
    def select_basic(self, d):
        keys = [k for k in BASIC_KEYS if k in self.rows]
        if not keys:
            return
        cur = getattr(self, "_sel_basic", None)
        i = keys.index(cur) if cur in keys else (-1 if d > 0 else len(keys))
        nk = keys[(i + d) % len(keys)]
        if cur in self.rows:
            self.rows[cur].lab.setStyleSheet(LAB_STYLE)
        self._sel_basic = nk
        row = self.rows[nk]
        row.lab.setStyleSheet(SEL_STYLE)
        for p in self._all_panels():
            if p.title.text() == "Basic":
                p.set_expanded(True)
        sc = getattr(self, "right_scroll", None)
        if sc is not None:
            sc.ensureWidgetVisible(row, 0, 40)

    def bump_basic(self, sign, big):
        if not self.item:
            return
        k = getattr(self, "_sel_basic", None)
        if k not in self.rows:
            self.select_basic(1)
            k = self._sel_basic
        small, large = BUMP.get(k, (5, 20))
        self.rows[k].nudge(sign, big, large if big else small)

    # ------------------------------------------------------------ khác
    def reveal_in_folder(self):
        if self.item:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.item.path)))

    def show_shortcuts(self):
        _ShortcutDialog(self).exec()
