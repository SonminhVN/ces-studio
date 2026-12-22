"""Phong cách Lightroom Classic cho tab Develop: bảng màu, stylesheet (nút bo góc, ô chọn không khung,
thanh cuộn mảnh...). Biểu tượng nằm ở icons.py."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QPolygonF

from autoedit import paths
from autoedit.ui.common.icons import icon

UI = paths.UI_ASSETS_DIR.replace("\\", "/")

# bảng màu (xám trung tính như LrC)
BG = "#1f1f1f"            # nền quanh ảnh
PANEL = "#282828"         # thân panel
HEAD = "#2e2e2e"          # đầu panel
LINE = "#191919"          # đường kẻ tối
TEXT = "#c9c9c9"
TEXT_DIM = "#8e8e8e"
TEXT_HI = "#ececec"


def _u(name):
    return f"{UI}/{name}"


def dev_css(root="#devRoot"):
    """Stylesheet LrC (nút bo góc, ô chọn, thanh cuộn...) cho cây widget có objectName `root`
    (#devRoot: tab Develop; #cullingPage: tab Culling)."""
    btn = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #595959, stop:0.5 #4f4f4f, stop:1 #474747)")
    btn_h = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #666666, stop:0.5 #5b5b5b, stop:1 #525252)")
    btn_p = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3c3c3c, stop:1 #444444)")
    btn_c = ("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #8a8a8a, stop:1 #757575)")
    return f"""
{root}, {root} QWidget {{ color:{TEXT}; font-size:11px; }}
{root} {{ background:{BG}; }}
#devLeft, #devRight {{ background:{PANEL}; }}
{root} QScrollArea {{ background:{PANEL}; border:none; }}
{root} QScrollArea > QWidget > QWidget {{ background:{PANEL}; }}

{root} QPushButton {{ background:{btn}; color:#e2e2e2; border:1px solid #1a1a1a; border-top-color:#2a2a2a;
  border-radius:4px; padding:3px 12px; min-height:16px; }}
{root} QPushButton:hover {{ background:{btn_h}; color:#ffffff; }}
{root} QPushButton:pressed {{ background:{btn_p}; }}
{root} QPushButton:checked {{ background:{btn_c}; color:#ffffff; border-color:#202020; }}
{root} QPushButton:disabled {{ background:#353535; color:#6c6c6c; border-color:#242424; }}
{root} QPushButton#flat {{ background:transparent; border:1px solid transparent; color:{TEXT_DIM};
  padding:1px 6px; border-radius:3px; }}
{root} QPushButton#flat:hover {{ color:{TEXT_HI}; }}
{root} QPushButton#flat:checked {{ color:#ffffff; font-weight:bold; }}

{root} QComboBox {{ background:transparent; color:#dadada; border:1px solid transparent; border-radius:3px;
  padding:1px 16px 1px 5px; min-height:16px; }}
{root} QComboBox:hover {{ background:#333333; border-color:#464646; }}
{root} QComboBox:on {{ background:#3a3a3a; border-color:#505050; }}
{root} QComboBox::drop-down {{ subcontrol-origin:padding; subcontrol-position:center right; width:14px;
  border:none; }}
{root} QComboBox::down-arrow {{ image:url("{_u('arrow_down.png')}"); width:10px; height:10px; }}
{root} QComboBox::down-arrow:hover {{ image:url("{_u('arrow_down_hover.png')}"); }}
{root} QComboBox QAbstractItemView {{ background:#2f2f2f; color:#e0e0e0; border:1px solid #151515;
  selection-background-color:#5a5a5a; outline:0; padding:2px; }}

{root} QLineEdit {{ background:#1d1d1d; color:#e0e0e0; border:1px solid #141414; border-radius:3px;
  padding:1px 3px; selection-background-color:#666; }}
{root} QLineEdit:focus {{ border-color:#6a6a6a; }}
{root} QSpinBox, {root} QDoubleSpinBox {{ background:#1d1d1d; color:#e0e0e0; border:1px solid #141414;
  border-radius:3px; padding:1px 3px; }}

{root} QCheckBox {{ color:#c2c2c2; spacing:6px; }}
{root} QCheckBox::indicator, {root} QListWidget::indicator {{ width:11px; height:11px; border:1px solid #6e6e6e;
  background:#1f1f1f; border-radius:2px; }}
{root} QCheckBox::indicator:hover {{ border-color:#a0a0a0; }}
{root} QCheckBox::indicator:checked, {root} QListWidget::indicator:checked {{ background:#c8c8c8;
  border-color:#dedede; image:url("{_u('check.png')}"); }}
{root} QCheckBox:disabled, {root} QRadioButton:disabled {{ color:#646464; }}
{root} QCheckBox::indicator:disabled {{ border-color:#444; background:#282828; }}
{root} QCheckBox::indicator:checked:disabled {{ background:#5a5a5a; border-color:#5a5a5a; }}
{root} QRadioButton::indicator {{ width:10px; height:10px; border:1px solid #6e6e6e; border-radius:6px;
  background:#1f1f1f; }}
{root} QRadioButton::indicator:checked {{ background:qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
  stop:0 #e6e6e6, stop:0.45 #e6e6e6, stop:0.55 #1f1f1f, stop:1 #1f1f1f); border-color:#d0d0d0; }}

{root} QListWidget, {root} QTreeWidget, {root} QTreeView {{ background:#232323; color:#cdcdcd; border:none;
  outline:0; }}
{root} QListWidget::item, {root} QTreeWidget::item {{ padding:2px 2px; border-radius:2px; }}
{root} QListWidget::item:selected, {root} QTreeWidget::item:selected {{ background:#555555; color:#ffffff; }}
{root} QListWidget::item:hover:!selected, {root} QTreeWidget::item:hover:!selected {{ background:#2f2f2f; }}
{root} QTreeView::branch {{ background:transparent; }}
{root} QTreeView::branch:has-children:closed {{ image:url("{_u('branch_closed.png')}"); }}
{root} QTreeView::branch:has-children:open {{ image:url("{_u('branch_open.png')}"); }}

{root} QToolButton {{ background:transparent; color:#cfcfcf; border:1px solid transparent; border-radius:4px;
  padding:3px 6px; }}
{root} QToolButton:hover {{ color:#ffffff; background:#353535; }}
{root} QToolButton:checked {{ color:#ffffff; background:#4a4a4a; border-color:#5c5c5c; }}

{root} QScrollBar:vertical {{ background:transparent; width:8px; margin:2px 1px; }}
{root} QScrollBar::handle:vertical {{ background:#474747; min-height:30px; border-radius:3px; }}
{root} QScrollBar::handle:vertical:hover {{ background:#5e5e5e; }}
{root} QScrollBar::add-line, {root} QScrollBar::sub-line {{ height:0; width:0; }}
{root} QScrollBar::add-page, {root} QScrollBar::sub-page {{ background:transparent; }}
{root} QScrollBar:horizontal {{ background:transparent; height:8px; margin:1px 2px; }}
{root} QScrollBar::handle:horizontal {{ background:#474747; min-width:30px; border-radius:3px; }}
{root} QScrollBar::handle:horizontal:hover {{ background:#5e5e5e; }}

{root} QSplitter::handle {{ background:#121212; }}
{root} QMenu {{ background:#2f2f2f; color:#e0e0e0; border:1px solid #151515; padding:3px; }}
{root} QMenu::item {{ padding:4px 18px; border-radius:2px; }}
{root} QMenu::item:selected {{ background:#5a5a5a; }}
{root} QMenu::separator {{ height:1px; background:#454545; margin:3px 6px; }}
{root} QToolTip {{ background:#3a3a3a; color:#eeeeee; border:1px solid #1a1a1a; padding:3px; }}
{root} QLabel#cap {{ color:#9a9a9a; }}
{root} QLabel#muted {{ color:#7c7c7c; font-size:10px; }}
#devToolbar {{ background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #313131, stop:1 #2a2a2a);
  border-top:1px solid #151515; }}
#devToolStrip {{ background:{PANEL}; border-top:1px solid {LINE}; border-bottom:1px solid {LINE}; }}
#devBottom {{ background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2f2f2f, stop:1 #282828);
  border-top:1px solid {LINE}; }}
#filmHead {{ background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2f2f2f, stop:1 #292929); color:#a0a0a0;
  border-top:1px solid #101010; border-bottom:1px solid #161616; padding:3px 10px; }}
"""


def triangle_pixmap(open_, size=9, color="#9a9a9a"):
    """Tam giác đầu panel: ▼ mở, ◀ đóng (vẽ mịn thay cho ký tự)."""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    s = float(size)
    if open_:
        p.drawPolygon(QPolygonF([QPointF(1, s * 0.3), QPointF(s - 1, s * 0.3), QPointF(s / 2, s * 0.8)]))
    else:
        p.drawPolygon(QPolygonF([QPointF(s * 0.75, 1.5), QPointF(s * 0.75, s - 1.5), QPointF(s * 0.25, s / 2)]))
    p.end()
    return pm


__all__ = ["dev_css", "icon", "triangle_pixmap", "BG", "PANEL", "HEAD", "TEXT", "TEXT_DIM", "TEXT_HI"]
