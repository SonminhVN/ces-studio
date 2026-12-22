"""Hộp công cụ bên trái: danh sách nhóm công cụ, nút nhóm có menu, ô màu chính / nền."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QButtonGroup, QColorDialog, QMenu, QVBoxLayout, QWidget

from autoedit.ui.common import theme
from autoedit.ui.edit.controls import IconButton
from autoedit.ui.edit.qtdraw import qcolor, tup

TOOL_GROUPS = (  # (phím, ((công cụ, biểu tượng, tên), ...)): bấm phím = công cụ dùng gần nhất, Shift + phím = đổi vòng trong nhóm
    ("V", (("move", "move", "Di chuyển / biến đổi"),)),
    ("M", (("marquee", "marquee", "Chọn vùng chữ nhật"), ("ellipse", "ellipse", "Chọn vùng elip"),
           ("row", "row", "Chọn một hàng pixel"), ("col", "col", "Chọn một cột pixel"))),
    ("L", (("lasso", "lasso", "Lasso (chọn tự do)"), ("polylasso", "polylasso", "Polygonal Lasso (đoạn thẳng)"),
           ("maglasso", "maglasso", "Magnetic Lasso (tự bám mép)"))),
    ("W", (("object", "object", "Object Selection (khoanh khung, tự tìm vật)"),
           ("quicksel", "quicksel", "Quick Selection (quét để chọn)"), ("wand", "wand", "Magic Wand (chọn theo màu)"))),
    ("C", (("crop", "crop_tool", "Crop canvas"), ("pcrop", "pcrop", "Perspective Crop (cắt + nắn phối cảnh)"))),
    ("I", (("eyedropper", "eyedropper", "Eyedropper (hút màu)"), ("ruler", "ruler", "Ruler (đo, làm thẳng)"))),
    ("J", (("spot", "spot", "Spot Healing (xoá đốm, tự lấy mẫu)"), ("heal", "heal", "Healing Brush (Alt+bấm lấy mẫu)"),
           ("patch", "patch", "Patch (vá vùng chọn)"), ("camove", "camove", "Content-Aware Move (dời vật)"),
           ("redeye", "redeye", "Red Eye (khử mắt đỏ)"))),
    ("B", (("brush", "brush", "Brush (cọ vẽ)"), ("pencil", "pencil", "Pencil (nét cứng)"),
           ("replace", "replace", "Color Replacement (thay màu)"))),
    ("S", (("clone", "clone", "Clone Stamp (Alt+bấm để lấy mẫu)"),)),
    ("Y", (("history", "history", "History Brush (tô lại trạng thái cũ)"),)),
    ("E", (("eraser", "eraser", "Eraser (tẩy)"), ("bgeraser", "bgeraser", "Background Eraser (tẩy nền theo màu)"),
           ("magiceraser", "magiceraser", "Magic Eraser (bấm để xoá vùng cùng màu)"))),
    ("G", (("gradient", "gradient", "Gradient"), ("bucket", "bucket", "Paint Bucket (đổ màu)"))),
    ("", (("blurt", "blurt", "Blur (làm mờ)"), ("sharpt", "sharpt", "Sharpen (làm nét)"), ("smudge", "smudge", "Smudge (kéo nhoè)"))),
    ("O", (("dodge", "dodge", "Dodge (làm sáng)"), ("burn", "burn", "Burn (làm tối)"), ("sponge", "sponge", "Sponge (bão hoà)"))),
    ("P", (("pen", "pen", "Pen (đường cong)"),)),
    ("T", (("text", "text_tool", "Text (chữ)"),)),
    ("U", (("shape", "shape", "Shape (hình)"),)),
    ("H", (("hand", "hand", "Hand (kéo khung nhìn)"),)),
    ("Z", (("zoom", "zoom", "Zoom"),)),
)
TOOL_NAMES = {k: n for _sc, g in TOOL_GROUPS for k, _ic, n in g}
TOOL_ICON = {k: ic for _sc, g in TOOL_GROUPS for k, ic, _n in g}
NO_CYCLE = ("row", "col")            # chỉ chọn được bằng menu của nhóm


class ColorSwatch(QWidget):
    """Ô màu chính / màu nền ở cuối thanh công cụ (giống Photoshop)."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.fg, self.bg = (0, 0, 0), (255, 255, 255)
        self.setFixedSize(44, 48)
        self.setToolTip("Màu chính / màu nền — bấm để chọn. X: đổi chỗ, D: mặc định đen/trắng")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for x, y, c in ((16, 18, self.bg), (4, 6, self.fg)):
            p.setPen(QPen(QColor("#1e1e1e"), 1))
            p.setBrush(QColor("#c8c8c8"))
            p.drawRoundedRect(QRectF(x - .5, y - .5, 23, 23), 4, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(c))
            p.drawRoundedRect(QRectF(x + 1.5, y + 1.5, 19, 19), 2.5, 2.5)
        theme.icon("swap", 13, "#bbbbbb").paint(p, 29, 1, 13, 13)
        p.fillRect(4, 34, 6, 6, QColor("black"))
        p.fillRect(8, 38, 6, 6, QColor("white"))

    def mousePressEvent(self, e):
        x, y = e.position().x(), e.position().y()
        if x >= 28 and y < 14:
            self.swap()
        elif x < 16 and y > 32:
            self.reset()
        elif x < 27 and y < 29:
            c = QColorDialog.getColor(qcolor(self.fg), self, "Màu chính")
            if c.isValid():
                self.fg = tup(c)
        else:
            c = QColorDialog.getColor(qcolor(self.bg), self, "Màu nền")
            if c.isValid():
                self.bg = tup(c)
        self.update()
        self.changed.emit()

    def swap(self):
        self.fg, self.bg = self.bg, self.fg
        self.update()
        self.changed.emit()

    def reset(self):
        self.fg, self.bg = (0, 0, 0), (255, 255, 255)
        self.update()
        self.changed.emit()


class _ToolBtn(IconButton):
    """Nút của một nhóm công cụ: giữ chuột hoặc chuột phải để mở danh sách, bấm đúp để chạy thao tác nhanh."""
    menuAt = Signal()
    double = Signal()

    def __init__(self, many):
        super().__init__(size=20, box=(34, 26), check=True)
        self.many = many
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.setInterval(380)
        self.hold.timeout.connect(self._open)

    def _open(self):
        self.setDown(False)
        self.menuAt.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            if self.many:
                self.menuAt.emit()
            return
        super().mousePressEvent(e)
        if self.many:
            self.hold.start()

    def mouseReleaseEvent(self, e):
        self.hold.stop()
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.hold.stop()
        super().mouseDoubleClickEvent(e)
        self.double.emit()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.many:                      # tam giác nhỏ ở góc: nhóm có nhiều công cụ
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#9a9a9a"))
            w, h = self.width() - 3, self.height() - 3
            p.drawPolygon(QPolygonF([QPointF(w, h), QPointF(w - 4.5, h), QPointF(w, h - 4.5)]))


class ToolBar(QWidget):
    toolChanged = Signal(str)
    action = Signal(str)                   # zoom_fit / zoom_100 (bấm đúp Hand / Zoom), quickmask, screen, cutout

    def __init__(self):
        super().__init__()
        self.setObjectName("psTools")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(48)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 4)
        v.setSpacing(1)
        self.group = QButtonGroup(self)
        self.btns, self.gbtn, self.last = {}, [], []
        for i, (sc, tools) in enumerate(TOOL_GROUPS):
            b = _ToolBtn(len(tools) > 1)
            b.clicked.connect(lambda _=False, i=i: self.toolChanged.emit(self.last[i]))
            b.menuAt.connect(lambda i=i: self._flyout(i))
            self.group.addButton(b)
            self.gbtn.append(b)
            self.last.append(tools[0][0])
            for k, _ic, _n in tools:
                self.btns[k] = b
            self._face(i)
            v.addWidget(b, 0, Qt.AlignHCenter)
        self.btns["hand"].double.connect(lambda: self.action.emit("zoom_fit"))
        self.btns["zoom"].double.connect(lambda: self.action.emit("zoom_100"))
        v.addStretch(1)
        self.extra = {}
        for k, ic, tip in (("cutout", "person", "Tách người khỏi ảnh nền (Ctrl+Alt+K)"),
                           ("quickmask", "quickmask", "Quick Mask: vẽ vùng chọn bằng cọ (Q)"),
                           ("screen", "screen", "Đổi chế độ màn hình (F)")):
            self.extra[k] = IconButton(ic, tip, lambda k=k: self.action.emit(k), size=20, box=(34, 26), check=k == "quickmask")
        self.swatch = ColorSwatch()
        v.addWidget(self.extra["cutout"], 0, Qt.AlignHCenter)
        v.addWidget(self.swatch, 0, Qt.AlignHCenter)
        v.addWidget(self.extra["quickmask"], 0, Qt.AlignHCenter)
        v.addWidget(self.extra["screen"], 0, Qt.AlignHCenter)

    def _face(self, i):
        """Nút của nhóm mang biểu tượng công cụ dùng gần nhất."""
        sc, tools = TOOL_GROUPS[i]
        k = self.last[i]
        b = self.gbtn[i]
        b.set_icon(TOOL_ICON[k])
        tip = TOOL_NAMES[k] + (f" ({sc})" if sc else "")
        if len(tools) > 1:
            tip += "\nGiữ chuột / chuột phải: công cụ khác" + (f" · Shift+{sc}: đổi vòng" if sc else "")
        b.setToolTip(tip)

    def _flyout(self, i):
        m = QMenu(self)
        sc = TOOL_GROUPS[i][0]
        for k, ic, n in TOOL_GROUPS[i][1]:
            a = m.addAction(theme.icon(ic, 18, "#d6d6d6", "#ffffff"), n + (f"\t{sc}" if sc and k not in NO_CYCLE else ""))
            a.triggered.connect(lambda _=False, k=k: self.toolChanged.emit(k))
        b = self.gbtn[i]
        m.exec(b.mapToGlobal(b.rect().topRight()))
        b.setDown(False)

    def set_tool(self, k):
        for i, (_sc, tools) in enumerate(TOOL_GROUPS):
            if any(t[0] == k for t in tools):
                if self.last[i] != k:
                    self.last[i] = k
                    self._face(i)
                self.gbtn[i].setChecked(True)

    def pick(self, letter, cur, cycle=False):
        """Công cụ ứng với phím `letter` (cycle: Shift + phím, sang công cụ kế trong nhóm)."""
        i = next(i for i, g in enumerate(TOOL_GROUPS) if g[0] == letter)
        ks = [t[0] for t in TOOL_GROUPS[i][1] if t[0] not in NO_CYCLE]
        if cycle and cur in ks:
            return ks[(ks.index(cur) + 1) % len(ks)]
        return self.last[i] if not cycle else ks[(ks.index(self.last[i]) + 1) % len(ks)] if self.last[i] in ks else ks[0]


__all__ = ["TOOL_GROUPS", "TOOL_NAMES", "TOOL_ICON", "NO_CYCLE", "ColorSwatch", "ToolBar"]
