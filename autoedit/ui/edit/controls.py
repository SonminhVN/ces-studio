"""Stylesheet và các ô điều khiển nhỏ dùng chung trong module Edit."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QPushButton,
                               QSpinBox, QToolButton, QWidget)

from autoedit.ui.common import theme
from autoedit.ui.edit.qtdraw import qcolor, tup

_UI = theme.UI          # ảnh nhỏ dùng trong stylesheet (mũi tên, dấu tích, con trượt)
# Giao diện tối như Photoshop (theme "Dark"): panel #323232, viền #1e1e1e, nhấn xanh #1473e6
PS_CSS = f"""
#psRoot, #psRoot QWidget {{ background:#323232; color:#d6d6d6; font-size:12px; }}
#psRoot QLabel {{ background:transparent; }}
#psRoot QLabel#dim {{ color:#a6a6a6; }}
#psRoot QFrame#sep {{ background:#484848; }}
#psRoot QMenuBar {{ background:#2b2b2b; border-bottom:1px solid #1e1e1e; color:#d6d6d6; }}
#psRoot QMenuBar::item {{ padding:4px 10px; background:transparent; border-radius:3px; }}
#psRoot QMenuBar::item:selected {{ background:#454545; }}
#psRoot QMenu {{ background:#3a3a3a; border:1px solid #1e1e1e; padding:4px 0; }}
#psRoot QMenu::item {{ padding:4px 24px 4px 20px; background:transparent; }}
#psRoot QMenu::item:selected {{ background:#1473e6; color:white; }}
#psRoot QMenu::item:disabled {{ color:#777; }}
#psRoot QMenu::separator {{ height:1px; background:#4e4e4e; margin:4px 8px; }}
#psTools {{ background:#323232; border-right:1px solid #1e1e1e; }}
#psCanvasWrap {{ background:#282828; }}
#psRoot QPushButton {{ background:#3a3a3a; color:#e6e6e6; border:1px solid #686868; border-radius:11px;
    padding:2px 12px; min-height:16px; }}
#psRoot QPushButton:hover {{ background:#4a4a4a; border-color:#8a8a8a; }}
#psRoot QPushButton:pressed {{ background:#2c2c2c; }}
#psRoot QPushButton:checked, #psRoot QDialogButtonBox QPushButton:default {{ background:#1473e6; color:white;
    border-color:#1473e6; }}
#psRoot QDialogButtonBox QPushButton:default:hover {{ background:#2b86f5; border-color:#2b86f5; }}
#psRoot QPushButton:disabled {{ background:#353535; color:#777; border-color:#484848; }}
#psRoot QComboBox, #psRoot QSpinBox, #psRoot QDoubleSpinBox, #psRoot QLineEdit, #psRoot QPlainTextEdit,
#psRoot QFontComboBox {{ background:#262626; color:#e6e6e6; border:1px solid #4e4e4e; border-radius:5px;
    padding:2px 6px; selection-background-color:#1473e6; }}
#psRoot QComboBox:hover, #psRoot QSpinBox:hover, #psRoot QDoubleSpinBox:hover, #psRoot QLineEdit:hover
    {{ border-color:#5e5e5e; }}
#psRoot QComboBox:focus, #psRoot QSpinBox:focus, #psRoot QDoubleSpinBox:focus, #psRoot QLineEdit:focus,
#psRoot QPlainTextEdit:focus {{ border-color:#1473e6; }}
#psRoot QComboBox::drop-down {{ subcontrol-origin:padding; subcontrol-position:center right; width:16px;
    border:none; }}
#psRoot QComboBox::down-arrow {{ image:url("{_UI}/arrow_down.png"); width:10px; height:10px; }}
#psRoot QComboBox::down-arrow:hover {{ image:url("{_UI}/arrow_down_hover.png"); }}
#psRoot QComboBox QAbstractItemView {{ background:#3a3a3a; border:1px solid #1e1e1e;
    selection-background-color:#1473e6; outline:0; }}
#psRoot QAbstractSpinBox::up-button, #psRoot QAbstractSpinBox::down-button {{ width:0px; border:none; }}
#psRoot QTreeWidget, #psRoot QListWidget {{ background:#2b2b2b; border:none; outline:0; }}
#psRoot QTreeWidget::item {{ height:38px; border-bottom:1px solid #262626; }}
#psRoot QListWidget::item {{ min-height:20px; padding-left:2px; }}
#psRoot QTreeWidget::item:hover:!selected, #psRoot QListWidget::item:hover:!selected {{ background:#383838; }}
#psRoot QTreeWidget::item:selected, #psRoot QListWidget::item:selected {{ background:#505050; color:white; }}
#psRoot QCheckBox {{ spacing:6px; background:transparent; }}
#psRoot QCheckBox::indicator {{ width:12px; height:12px; border:1px solid #7a7a7a; border-radius:3px;
    background:#262626; }}
#psRoot QCheckBox::indicator:hover {{ border-color:#b0b0b0; }}
#psRoot QCheckBox::indicator:checked {{ background:#d6d6d6; border-color:#e6e6e6; image:url("{_UI}/check.png"); }}
#psRoot QRadioButton {{ background:transparent; spacing:6px; }}
#psRoot QRadioButton::indicator {{ width:11px; height:11px; border:1px solid #7a7a7a; border-radius:6px;
    background:#262626; }}
#psRoot QRadioButton::indicator:hover {{ border-color:#b0b0b0; }}
#psRoot QRadioButton::indicator:checked {{ border-color:#1473e6; background:qradialgradient(cx:0.5, cy:0.5,
    radius:0.5, fx:0.5, fy:0.5, stop:0 #ffffff, stop:0.4 #ffffff, stop:0.5 #1473e6, stop:1 #1473e6); }}
#psRoot QListWidget::indicator {{ width:12px; height:12px; border:1px solid #7a7a7a; border-radius:3px;
    background:#262626; }}
#psRoot QListWidget::indicator:checked {{ background:#d6d6d6; border-color:#e6e6e6; image:url("{_UI}/check.png"); }}
#psRoot QSlider {{ background:transparent; min-height:14px; }}
#psRoot QSlider::groove:horizontal {{ height:1px; background:#8a8a8a; margin:0 5px; }}
#psRoot QSlider::handle:horizontal {{ image:url("{_UI}/slider_tri.png"); width:12px; height:10px;
    margin:-1px -5px -9px -5px; background:transparent; }}
#psRoot QSlider::handle:horizontal:hover {{ image:url("{_UI}/slider_tri_hover.png"); }}
#psRoot QGroupBox {{ border:1px solid #464646; border-radius:6px; margin-top:9px; padding-top:7px; }}
#psRoot QGroupBox::title {{ subcontrol-origin:margin; left:9px; padding:0 4px; color:#c4c4c4; }}
#psRoot QScrollArea {{ border:none; }}
#psRoot QScrollBar:vertical {{ background:transparent; width:9px; margin:2px 1px; }}
#psRoot QScrollBar::handle:vertical {{ background:#555555; min-height:30px; border-radius:4px; }}
#psRoot QScrollBar::handle:vertical:hover {{ background:#6a6a6a; }}
#psRoot QScrollBar:horizontal {{ background:transparent; height:9px; margin:1px 2px; }}
#psRoot QScrollBar::handle:horizontal {{ background:#555555; min-width:30px; border-radius:4px; }}
#psRoot QScrollBar::handle:horizontal:hover {{ background:#6a6a6a; }}
#psRoot QScrollBar::add-line, #psRoot QScrollBar::sub-line {{ width:0; height:0; }}
#psRoot QScrollBar::add-page, #psRoot QScrollBar::sub-page {{ background:transparent; }}
#psRoot QSplitter::handle {{ background:#1e1e1e; }}
#psRoot QToolTip {{ background:#3a3a3a; color:#eeeeee; border:1px solid #1e1e1e; padding:3px; }}
"""


class IconButton(QToolButton):
    """Nút phẳng bo góc kiểu Photoshop: biểu tượng và / hoặc chữ, sáng lên khi rê chuột, nền xám khi đang bật.
    Tự vẽ thẳng (không qua stylesheet) nên nhẹ hơn nút thường nhiều lần. boxed: có viền ngay cả khi không rê chuột."""

    def __init__(self, icon="", tip="", fn=None, text="", size=18, box=(26, 24), check=False, boxed=False):
        super().__init__()
        self.kind, self.isz, self.boxed = icon, size, boxed
        self.setText(text)
        self.setToolTip(tip)
        self.setCheckable(check)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)
        w = box[0]
        if text:
            w = self.fontMetrics().horizontalAdvance(text) + (size + 5 if icon else 0) + 18
        self.setFixedSize(w, box[1])
        if fn is not None:
            self.clicked.connect(lambda *_: fn())

    def set_icon(self, kind):
        if kind != self.kind:
            self.kind = kind
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, en = self.isChecked(), self.isEnabled()
        hov = en and self.underMouse()
        bg = "#2c2c2c" if self.isDown() else "#5c5c5c" if on else "#484848" if hov else None
        line = "#7e7e7e" if on or hov else "#5e5e5e" if self.boxed else None
        if bg or line:
            p.setPen(QPen(QColor(line), 1) if line else Qt.NoPen)
            p.setBrush(QColor(bg) if bg else Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 5, 5)
        w, h, z = self.width(), self.height(), self.isz
        x = 9 if self.text() else (w - z) // 2
        if self.kind:
            mode = QIcon.Disabled if not en else QIcon.Active if hov or on else QIcon.Normal
            theme.icon(self.kind, z, "#cfcfcf").paint(p, x, (h - z) // 2, z, z, Qt.AlignCenter, mode)
            x += z + 5
        if self.text():
            p.setPen(QColor("#ffffff" if hov or on else "#dcdcdc" if en else "#777777"))
            p.setFont(self.font())
            p.drawText(QRectF(x, 0, w - x, h), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class IconGroup(QWidget):
    """Dãy nút chọn một (kiểu vùng chọn, căn chữ). Cách dùng giống QComboBox: currentIndex / setCurrentIndex."""
    currentIndexChanged = Signal(int)

    def __init__(self, items):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(1)
        self.group = QButtonGroup(self)
        for i, (icon, tip) in enumerate(items):
            b = IconButton(icon, tip, size=16, box=(25, 24), check=True)
            self.group.addButton(b, i)
            h.addWidget(b)
        self.group.button(0).setChecked(True)
        self.group.idToggled.connect(lambda i, on: on and self.currentIndexChanged.emit(i))

    def currentIndex(self):
        return self.group.checkedId()

    def setCurrentIndex(self, i):
        b = self.group.button(i)
        if b is not None:
            b.setChecked(True)


class PanelHead(QWidget):
    """Đầu panel: tên nằm trong một thẻ (tab) như Photoshop, nút phụ ở bên phải."""

    def __init__(self, title, *buttons):
        super().__init__()
        self.title = title
        self.setFixedHeight(27)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 1, 5, 1)
        h.addStretch(1)
        for b in buttons:
            h.addWidget(b)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.fontMetrics().horizontalAdvance(self.title) + 24
        p.fillRect(self.rect(), QColor("#282828"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#323232"))
        p.drawRoundedRect(QRectF(0, 4, w, 32), 5, 5)
        p.setPen(QColor("#f0f0f0"))
        p.drawText(QRectF(0, 4, w, 23), Qt.AlignCenter, self.title)


class TextLine(QWidget):
    """Dòng chữ trạng thái. Đổi chữ chỉ vẽ lại chính nó, không bắt cả cửa sổ sắp xếp lại như QLabel.
    tab: vẽ thành thẻ tài liệu (tên ảnh) thay cho dòng chữ thường."""

    def __init__(self, tab=False):
        super().__init__()
        self.tab, self._text = tab, ""
        self.setFixedHeight(27 if tab else 22)

    def text(self):
        return self._text

    def setText(self, t):
        if t != self._text:
            self._text = t
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#282828"))
        r = QRectF(12, 0, self.width() - 24, self.height())
        if self.tab and self._text:
            w = min(self.width() - 8.0, self.fontMetrics().horizontalAdvance(self._text) + 24.0)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#3c3c3c"))
            p.drawRoundedRect(QRectF(0, 3, w, 32), 5, 5)
            r = QRectF(12, 3, w - 24, 24)
        p.setPen(QColor("#ececec" if self.tab else "#a8a8a8"))
        p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, self.fontMetrics().elidedText(self._text, Qt.ElideRight, int(r.width()) + 1))


class ColorButton(QPushButton):
    """Ô màu bo góc, bấm để đổi màu."""
    changed = Signal(tuple)

    def __init__(self, color=(0, 0, 0), size=(36, 20), title="Chọn màu"):
        super().__init__()
        self.color = tuple(color[:3])
        self.title = title
        self.setFixedSize(*size)
        self.setAttribute(Qt.WA_Hover, True)
        self.clicked.connect(self.pick)

    def set_color(self, c, emit=False):
        self.color = tuple(int(v) for v in c[:3])
        self.update()
        if emit:
            self.changed.emit(self.color)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#b4b4b4" if self.underMouse() else "#7a7a7a"), 1))
        p.setBrush(qcolor(self.color))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 5, 5)

    def pick(self):
        c = QColorDialog.getColor(qcolor(self.color), self, self.title)
        if c.isValid():
            self.set_color(tup(c), emit=True)


def spin(lo, hi, v, suffix="", step=1, dec=0, w=64):
    s = QDoubleSpinBox() if dec else QSpinBox()
    s.setRange(lo, hi)
    if dec:
        s.setDecimals(dec)
    s.setSingleStep(step)
    s.setValue(v)
    s.setSuffix(suffix)
    s.setFixedWidth(w)
    s.setKeyboardTracking(False)
    return s


def pick_open(parent, title, filt):
    p, _ = QFileDialog.getOpenFileName(parent, title, "", filt)
    return p


def pick_save(parent, title, filt, name=""):
    p, _ = QFileDialog.getSaveFileName(parent, title, name, filt)
    return p


__all__ = ["PS_CSS", "ColorButton", "IconButton", "IconGroup", "PanelHead", "TextLine", "spin", "pick_open", "pick_save"]
