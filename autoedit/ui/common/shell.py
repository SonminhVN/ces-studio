"""Khung giao diện lai Photo Mechanic + Lightroom: thanh module (Culling | Develop | Edit), panel kiểu PM,
thanh lọc sao/nhãn màu, hộp thoại Ingest (chép ảnh từ thẻ nhớ)."""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from autoedit.library import copier
from autoedit.library.catalog import COLORS, EXTS, read_meta
from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon

COPIES = 3          # Ingest: số ảnh chép cùng lúc

# ------------------------------------------------------------------ giao diện tab Culling

LIB_EXTRA = f"""
#cullingPage QWidget#pmChrome {{ background:#242424; color:#cfcfcf; border-bottom:1px solid #161616; }}
#cullingPage QWidget#pmPreviewPane {{ background:#1a1a1a; }}
#cullingPage QLabel {{ color:#cacaca; background:transparent; }}
#cullingPage QLabel#pmPanelTitle {{ background:#2b2b2b; color:#ececec; border-top:1px solid #161616; border-bottom:1px solid #161616;
    padding:7px 8px 7px 26px; font-size:12px; font-weight:600; }}
#cullingPage QLabel#pmPanelTitle[plain="true"] {{ padding-left:10px; }}
#cullingPage QLabel#pmPanelTitle:hover {{ background:#323232; color:#ffffff; }}
#cullingPage #pmPanelBody, #cullingPage #pmQuick {{ background:#242424; }}
#cullingPage QPushButton#pmAction {{ background:transparent; color:#d4d4d4; border:none; border-radius:6px; text-align:left;
    padding:4px 8px; margin:0 6px; min-height:16px; }}
#cullingPage QPushButton#pmAction:hover {{ background:{theme.CTL}; color:#ffffff; }}
#cullingPage QPushButton#pmAction:pressed {{ background:#2e2e2e; }}
#cullingPage QPushButton#pmAction:checked {{ background:#25405f; color:#dcebff; font-weight:600; }}
#cullingPage QPushButton#pmAction:checked:hover {{ background:#2c4d73; }}
#cullingPage QPushButton#pmSecHead, #cullingPage QPushButton#cpHead {{ background:transparent; border:none; border-radius:0;
    color:#9c9c9c; font-weight:600; text-align:left; padding:8px 4px 4px 6px; min-height:14px; }}
#cullingPage QPushButton#pmSecHead:hover, #cullingPage QPushButton#cpHead:hover {{ color:#ffffff; background:transparent; }}
#cullingPage QPushButton#learnBtn {{ background:transparent; border:1px solid #3e3e3e; color:#d8d8d8; margin:7px 8px; padding:5px; }}
#cullingPage QPushButton#learnBtn:hover {{ background:{theme.CTL}; border-color:{theme.CTL}; color:#ffffff; }}
#pmTasks QPlainTextEdit {{ background:{theme.WELL}; color:#a8a8a8; border:none; border-radius:6px; font-size:11px; }}
#pmTasks QProgressBar {{ background:{theme.WELL}; border:none; border-radius:4px; text-align:center; color:#dcdcdc; font-size:10px; }}
#pmTasks QProgressBar::chunk {{ background:#34506f; border-radius:4px; }}
#cullingPage QListView#pmGrid {{ background:#1a1a1a; border:none; }}
#cullingPage QLabel#pmInfo {{ color:#b4b4b4; background:#242424; padding:6px 10px; border-top:1px solid #161616; }}
#cullingPage QLabel#pmMuted {{ color:#8e8e8e; font-size:10px; }}
#cullingPage QAbstractSpinBox::up-button, #cullingPage QAbstractSpinBox::down-button {{ width:0px; border:none; }}
#cullingPage QFrame#chips {{ background:{theme.WELL}; border-radius:7px; }}
#cullingPage #chips QToolButton {{ background:transparent; color:#9a9a9a; border:none; border-radius:5px; padding:0 3px; }}
#cullingPage #chips QToolButton:hover {{ color:#ffffff; background:#303030; }}
#cullingPage #chips QToolButton:checked {{ background:{theme.ACCENT}; color:#ffffff; font-weight:600; }}
#cullingPage QTabBar#sessTabs {{ background:#242424; }}
#cullingPage QTabBar#sessTabs::tab {{ background:transparent; color:#a2a2a2; padding:6px 14px; border:none;
    border-bottom:2px solid transparent; }}
#cullingPage QTabBar#sessTabs::tab:hover {{ color:#ffffff; }}
#cullingPage QTabBar#sessTabs::tab:selected {{ color:#ffffff; border-bottom-color:{theme.ACCENT}; }}
"""

PM_CSS = theme.flat_css("#cullingPage") + LIB_EXTRA      # dùng cả cho cửa sổ xem lớn và cửa sổ preview tách rời

HEADER_CSS = f"""
#lrHeader {{ background:#1a1a1a; border-bottom:1px solid #0e0e0e; }}
#lrBrand {{ color:#c8c8c8; font-size:15px; }}
#lrBrandSub {{ color:#7e7e7e; font-size:10px; }}
#lrHeader QToolButton#module {{ background:transparent; border:none; border-radius:0; border-top:2px solid transparent;
    border-bottom:2px solid transparent; color:#969696; font-size:15px; padding:0 14px; }}
#lrHeader QToolButton#module:hover {{ color:#ffffff; }}
#lrHeader QToolButton#module:checked {{ color:#ffffff; border-bottom-color:{theme.ACCENT}; background:transparent; }}
#lrHeader QToolButton#help {{ background:#303030; color:#d0d0d0; border:none; border-radius:12px; font-weight:600; font-size:13px; }}
#lrHeader QToolButton#help:hover {{ background:{theme.ACCENT}; color:#ffffff; }}
#actText {{ color:#cfcfcf; font-size:11px; }}
#actMore {{ color:#8a8a8a; font-size:10px; }}
QProgressBar#actBar {{ background:#3a3a3a; border:none; border-radius:1px; }}
QProgressBar#actBar::chunk {{ background:{theme.ACCENT}; border-radius:1px; }}
QProgressBar#actBar[done="true"]::chunk {{ background:#5fa56a; }}
QToolButton#actCancel {{ color:#8a8a8a; background:transparent; border:none; font-size:11px; padding:0 2px; }}
QToolButton#actCancel:hover {{ color:#f0f0f0; }}
"""


class ActivityView(QWidget):
    """Vùng tên app ở góc trái thanh trên — như "Activity Center" của Lightroom Classic: khi có việc đang chạy
    (xuất, upload FTP, phân tích...) thì hiện dòng chữ + thanh tiến trình mảnh + nút ✕ huỷ; nhiều việc thì
    xếp chồng (tối đa 2 dòng, còn lại ghi "+n việc"); hết việc thì hiện lại tên app."""
    cancel = Signal(str)
    MAX_ROWS = 2

    def __init__(self, brand: QWidget):
        super().__init__()
        self.brand = brand
        self.setFixedWidth(330)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(brand)
        self.box = QWidget()
        self.rows_lay = QVBoxLayout(self.box)
        self.rows_lay.setContentsMargins(0, 2, 0, 2)
        self.rows_lay.setSpacing(3)
        self.more = QLabel("")
        self.more.setObjectName("actMore")
        v.addWidget(self.box)
        self.box.hide()
        self.rows = {}                   # key -> dict(w, text, bar, x)
        self.order = []
        self.timers = {}

    def _row(self, key, cancellable):
        r = self.rows.get(key)
        if r is not None:
            r["x"].setVisible(cancellable)
            return r
        w = QWidget()
        g = QVBoxLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(4)
        text = QLabel("")
        text.setObjectName("actText")
        x = QToolButton()
        x.setObjectName("actCancel")
        x.setText("✕")
        x.setToolTip("Huỷ")
        x.setCursor(Qt.PointingHandCursor)
        x.clicked.connect(lambda _c=False, k=key: self.cancel.emit(k))
        top.addWidget(text, 1)
        top.addWidget(x)
        bar = QProgressBar()
        bar.setObjectName("actBar")
        bar.setTextVisible(False)
        bar.setFixedHeight(4)
        g.addLayout(top)
        g.addWidget(bar)
        x.setVisible(cancellable)     # chỉ sau khi x đã có widget cha: nếu không nó hiện thành cửa sổ riêng
        r = self.rows[key] = {"w": w, "text": text, "bar": bar, "x": x}
        self.order.append(key)
        self._relayout()
        return r

    def set_task(self, key, text, value=0, total=0, cancellable=False):
        """total = 0: chưa biết tổng -> thanh chạy liên tục."""
        t = self.timers.pop(key, None)
        if t is not None:
            t.stop()
        r = self._row(key, cancellable)
        r["text"].setText(text)
        bar = r["bar"]
        if bar.property("done"):
            bar.setProperty("done", False)
            bar.style().unpolish(bar)
            bar.style().polish(bar)
        bar.setUpdatesEnabled(False)       # QProgressBar tự repaint() ngay khi đổi số, kéo cả cửa sổ vẽ theo: hoãn lại
        if total:
            bar.setRange(0, total)
            bar.setValue(min(value, total))
        else:
            bar.setRange(0, 0)
        bar.setUpdatesEnabled(True)

    def finish(self, key, text, hold_ms=2500):
        """Việc xong: thanh đầy (xanh) + chữ kết quả trong hold_ms rồi tự ẩn."""
        r = self._row(key, False)
        r["text"].setText(text)
        r["bar"].setRange(0, 1)
        r["bar"].setValue(1)
        r["bar"].setProperty("done", True)
        r["bar"].style().unpolish(r["bar"])
        r["bar"].style().polish(r["bar"])
        t = self.timers.get(key)
        if t is None:
            from PySide6.QtCore import QTimer
            t = self.timers[key] = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(lambda k=key: self.remove(k))
        t.start(hold_ms)

    def remove(self, key):
        r = self.rows.pop(key, None)
        self.timers.pop(key, None)
        if r is None:
            return
        self.order.remove(key)
        r["w"].setParent(None)
        r["w"].deleteLater()
        self._relayout()

    def _relayout(self):
        while self.rows_lay.count():
            self.rows_lay.takeAt(0)
        for k in self.order[:self.MAX_ROWS]:
            self.rows_lay.addWidget(self.rows[k]["w"])
            self.rows[k]["w"].show()
        for k in self.order[self.MAX_ROWS:]:
            self.rows[k]["w"].hide()
        extra = len(self.order) - self.MAX_ROWS
        if extra > 0:
            self.more.setText(f"+{extra} việc khác đang chạy")
            self.rows_lay.addWidget(self.more)
            self.more.show()
        else:
            self.more.hide()
        busy = bool(self.order)
        self.box.setVisible(busy)
        self.brand.setVisible(not busy)


class ModuleHeader(QWidget):
    """Thanh trên cùng kiểu Lightroom: tên app bên trái, các module bên phải (Culling | Develop | Edit)."""
    clicked = Signal(int)
    help = Signal()              # nút ?: hướng dẫn nhanh của module đang mở

    def __init__(self, modules, shown=None):
        """modules: (tên, phím) theo đúng thứ tự tab; shown: chỉ số các tab bản app này có."""
        super().__init__()
        self.setObjectName("lrHeader")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(HEADER_CSS)
        self.setFixedHeight(54)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 18, 0)
        lay.setSpacing(0)
        from autoedit import APP_NAME, APP_SUB
        bw = QWidget()                        # logo chữ 2 dòng nối nhau (kiểu cũ): "Ban điều hành Thể thao Nhân văn CES" / "CES Studio"
        brand = QVBoxLayout(bw)
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setSpacing(0)
        sub = QLabel(APP_SUB)
        sub.setObjectName("lrBrandSub")
        title = QLabel(APP_NAME)
        title.setObjectName("lrBrand")
        brand.addWidget(sub)
        brand.addWidget(title)
        self.activity = ActivityView(bw)
        lay.addWidget(self.activity)
        lay.addStretch(1)
        self.btns = {}
        shown = tuple(shown or range(len(modules)))
        for i in shown:
            name, key = modules[i]
            b = QToolButton()
            b.setObjectName("module")
            b.setCheckable(True)
            b.setFixedHeight(53)                # gạch chân của tab đang mở nằm sát mép dưới thanh
            b.setText(name)
            b.setToolTip(f"{name} ({key})")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: (self.set_active(self.active), self.clicked.emit(i)))
            self.btns[i] = b
            lay.addWidget(b)
        lay.addSpacing(14)
        self.b_help = QToolButton()
        self.b_help.setText("?")
        self.b_help.setCursor(Qt.PointingHandCursor)
        self.b_help.setToolTip("Hướng dẫn nhanh cho module đang mở (F1: sách hướng dẫn)")
        self.b_help.setFixedSize(24, 24)
        self.b_help.setObjectName("help")
        self.b_help.clicked.connect(self.help.emit)
        lay.addWidget(self.b_help)
        self.set_active(0)

    def set_active(self, idx):
        self.active = idx
        for i, b in self.btns.items():
            b.setChecked(i == idx)


class _PanelTitle(QLabel):
    clicked = Signal()
    chev = ""                     # "chev_d" / "chev_r": panel thu gọn được

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.chev:
            icon(self.chev, 14, "#a8a8a8").paint(QPainter(self), 8, (self.height() - 14) // 2, 14, 14)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class PMPanel(QWidget):
    """Panel có thanh tiêu đề. collapsible=True: nhấp tiêu đề để thu gọn / mở ra."""
    expandedChanged = Signal(bool)

    def __init__(self, title, body: QWidget, name="", collapsible=False, expanded=True):
        super().__init__()
        if name:
            self.setObjectName(name)
        self.title_text = title
        self.collapsible = collapsible
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        t = self.title = _PanelTitle(title)
        t.setObjectName("pmPanelTitle")
        t.setProperty("plain", not collapsible)
        lay.addWidget(t)
        body.setObjectName(body.objectName() or "pmPanelBody")
        body.setAttribute(Qt.WA_StyledBackground, True)
        wrap = self.wrap = QFrame()
        wrap.setObjectName("pmPanelBody")
        wrap.setAttribute(Qt.WA_StyledBackground, True)
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(body)
        lay.addWidget(wrap, 1)
        self.expanded = True
        if collapsible:
            t.setCursor(Qt.PointingHandCursor)
            t.setToolTip("Nhấp để thu gọn / mở ra")
            t.clicked.connect(lambda: self.set_expanded(not self.expanded))
            self._label()
            if not expanded:
                self.set_expanded(False)

    def _label(self):
        if self.collapsible:
            self.title.chev = "chev_d" if self.expanded else "chev_r"
            self.title.update()

    def set_expanded(self, on):
        on = bool(on)
        if on == self.expanded:
            return
        self.expanded = on
        self.wrap.setVisible(on)
        self._label()
        self.expandedChanged.emit(on)


class PanelColumn(QScrollArea):
    """Chồng PMPanel ở cột trái, như cột panel của Lightroom: panel mở luôn cao đủ mọi dòng của nó (không cuộn riêng,
    không bị bóp), panel thu gọn nằm ngay bên dưới, chỗ trống dồn xuống đáy. Dài hơn màn hình thì cả cột cuộn chung."""

    def __init__(self, css=""):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea, #panelCol{background:transparent;border:none}" + css)
        col = QWidget()
        col.setObjectName("panelCol")
        self._lay = QVBoxLayout(col)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._lay.addStretch(1)
        self.setWidget(col)
        self._opened = None
        self._later = QTimer(self)          # chờ bố cục tính xong chiều cao mới rồi mới cuộn
        self._later.setSingleShot(True)
        self._later.timeout.connect(self._reveal)

    def add(self, panel):
        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)      # không thấp hơn nội dung
        self._lay.insertWidget(self._lay.count() - 1, panel)
        panel.expandedChanged.connect(lambda on: self._toggled(panel, on))

    def _toggled(self, panel, on):
        if on:
            self._opened = panel
            self._later.start(0)

    def _reveal(self):
        """Panel vừa mở nằm khuất dưới đáy: cuộn vừa đủ cho thấy nó (dài hơn cột thì đưa tiêu đề lên đầu)."""
        self.widget().layout().activate()
        p, bar = self._opened, self.verticalScrollBar()
        y, v = p.y(), bar.value()
        bar.setValue(min(y, max(v, y + p.height() - self.viewport().height())))


class ActionButton(QPushButton):
    """Nút chữ căn trái trong bảng thao tác nhanh, gắn với một QAction (chữ / bật-tắt / enable đồng bộ)."""

    def __init__(self, action):
        super().__init__()
        self.action = action
        self.setObjectName("pmAction")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setIconSize(QSize(16, 16))
        self.setCheckable(action.isCheckable())
        action.changed.connect(self._sync)
        if action.isCheckable():
            action.toggled.connect(self.setChecked)
            self.clicked.connect(lambda on: action.setChecked(on))
        else:
            self.clicked.connect(action.trigger)
        self._sync()

    def _sync(self):
        a = self.action
        text = a.text().split("\t")[0]
        sc = a.shortcut().toString() or (a.text().split("\t")[1] if "\t" in a.text() else "")
        self.setText(text)
        self.setIcon(a.icon())
        self.setToolTip((a.toolTip() if a.toolTip() != a.text() else text) + (f"  ({sc})" if sc else ""))
        self.setEnabled(a.isEnabled())
        if a.isCheckable():
            self.setChecked(a.isChecked())


# ------------------------------------------------------------------ lọc sao / nhãn màu kiểu PM

class _Chip(QToolButton):
    def __init__(self, text="", color=None, kind=""):
        super().__init__()
        self.setText(text)
        if kind:
            self.setIcon(icon(kind, 14, "#9a9a9a"))
            self.setIconSize(QSize(14, 14))
        self.setCheckable(True)
        self.color = color
        self.setFixedHeight(20)
        self.setCursor(Qt.PointingHandCursor)
        if color is not None:
            self.setFixedWidth(19)

    def paintEvent(self, e):
        if self.color is None:
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c, none = QPointF(self.width() / 2, self.height() / 2), self.color == "#ffffff"
        p.setPen(QPen(QColor("#8a8a8a"), 1.3) if none else Qt.NoPen)
        p.setBrush(Qt.NoBrush if none else QColor(self.color))
        r = 4.6 if none else 5.6 if self.underMouse() and not self.isChecked() else 5
        p.drawEllipse(c, r, r)
        if self.isChecked():                       # đang lọc theo màu này: vòng trắng bao quanh
            p.setPen(QPen(QColor("#ffffff"), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 7.8, 7.8)


class RatingColorFilter(QWidget):
    """[0★ 1★ 2★ 3★ 4★ 5★] [■■■■■■] — bấm để lọc (nhiều lựa chọn), không chọn gì = tất cả."""
    changed = Signal(object, object, object)       # sao, nhãn màu, cờ

    def __init__(self):
        super().__init__()
        out = QHBoxLayout(self)
        out.setContentsMargins(0, 0, 0, 0)
        out.setSpacing(5)

        def group():
            """Một dãy nút liền nhau trên nền lõm."""
            f = QFrame()
            f.setObjectName("chips")
            h = QHBoxLayout(f)
            h.setContentsMargins(2, 2, 2, 2)
            h.setSpacing(1)
            out.addWidget(f)
            return h
        self.k_rate = QCheckBox()
        self.k_rate.setToolTip("Bật lọc theo sao")
        self.k_rate.setChecked(True)
        self.k_rate.toggled.connect(self._emit)
        out.addWidget(self.k_rate)
        lay = group()
        self.stars = []
        for i in range(6):
            c = _Chip(f"{i}★")
            c.setToolTip(f"Hiện ảnh {i} sao (bấm nhiều nút để chọn nhiều mức)")
            c.toggled.connect(self._emit)
            self.stars.append(c)
            lay.addWidget(c)
        lay = group()
        self.flags = []                   # lọc theo cờ như thanh Attribute của LrC
        for key, kind, tip in (("tag", "flag_on", "Ảnh có cờ (Tag / Pick)"), ("none", "flag", "Ảnh không cờ"),
                               ("reject", "close", "Ảnh bị loại (Reject)")):
            c = _Chip(kind=kind)
            c.key = key
            c.setToolTip(tip + " — bấm nhiều nút để chọn nhiều loại")
            c.toggled.connect(self._emit)
            self.flags.append(c)
            lay.addWidget(c)
        self.b_del = QToolButton()                 # chỉ hiện khi đang xem riêng ảnh bị loại
        self.b_del.setIcon(icon("trash", 16, "#f08080", "#ffb0b0"))
        self.b_del.setToolTip("Xoá mọi ảnh bị loại (hỏi trước khi xoá). Phím Delete.")
        self.b_del.setVisible(False)
        out.addWidget(self.b_del)
        self.k_col = QCheckBox()
        self.k_col.setToolTip("Bật lọc theo nhãn màu")
        self.k_col.setChecked(True)
        self.k_col.toggled.connect(self._emit)
        out.addWidget(self.k_col)
        lay = group()
        self.cols = []
        for k in sorted(COLORS):
            c = _Chip(color=COLORS[k] or "#ffffff")
            c.key = k
            c.setToolTip("Không nhãn" if k == 0 else f"Nhãn màu {k}")
            c.toggled.connect(self._emit)
            self.cols.append(c)
            lay.addWidget(c)

    def _emit(self, *_):
        r = {i for i, c in enumerate(self.stars) if c.isChecked()} if self.k_rate.isChecked() else set()
        c = {ch.key for ch in self.cols if ch.isChecked()} if self.k_col.isChecked() else set()
        self.changed.emit(r, c, {f.key for f in self.flags if f.isChecked()})


# ------------------------------------------------------------------ Ingest (chép ảnh từ thẻ nhớ)

class _ISig(QObject):
    progress = Signal(int, int, str)
    finished = Signal(int, int, str)


LIVE_SUBDIRS = [("merge_time", "Gộp chung — sắp theo giờ chụp"),
                ("merge_name", "Gộp chung — sắp theo tên file"),
                ("merge_ingest", "Gộp chung — ảnh mới nhận luôn nằm cuối"),
                ("tabs", "Mỗi thư mục con một tab riêng (phiên làm việc độc lập, như Photo Mechanic)"),
                ("top", "Không theo dõi thư mục con")]
RAW_JPG = [("raw", "Chỉ hiện RAW (JPG đi kèm được ẩn)"), ("jpg", "Chỉ hiện JPG (RAW đi kèm được ẩn)"),
           ("both", "Hiện cả hai như hai ảnh riêng")]
LIVE_DUP = [("update", "Cập nhật ảnh (phân tích lại, giữ chỉnh màu / cờ / sao)"),
            ("skip", "Bỏ qua, giữ ảnh cũ trong danh sách")]


def fill_presets(c, main, none=""):
    """Điền mọi preset Develop vào ô chọn c: của tôi, theo bộ ảnh mẫu, có sẵn. none: nhãn dòng đầu (không chọn gì)."""
    from autoedit.engine import colormatch
    from autoedit.ui.develop.library import BUILTIN_PRESETS
    c.clear()
    c.addItem(none, "")
    dt = getattr(main, "develop_tab", None)
    groups = list(dt._user_presets().items()) if dt is not None else []
    if dt is not None:
        groups.append(("Theo ảnh mẫu", [name for _k, name in colormatch.list_profiles(main.preset_dir)]))
    groups += [(f"Có sẵn · {folder}", items) for folder, items in BUILTIN_PRESETS.items()]
    seen = set()
    for folder, items in groups:
        for name in items:
            label = f"{folder} · {name}"
            c.addItem(label, label if name in seen else name)       # tên trùng ở nhóm khác: gọi bằng cả tên nhóm
            seen.add(name)


def preset_combo(main, current=""):
    """Ô chọn preset Develop áp cho ảnh mới khi nhập."""
    c = QComboBox()
    fill_presets(c, main, "(không áp preset)")
    c.setCurrentIndex(max(0, c.findData(current)))
    c.setToolTip("Preset Develop tự áp cho mọi ảnh mới ngay khi nhập (Ingest / Live Ingest / mở thư mục),\n"
                 "để sang tab Develop đỡ phải chỉnh lại từng ảnh")
    return c


class CopyToRow(QWidget):
    """Ô tick + thư mục: chép thêm một bản ảnh sang nơi khác (không bắt buộc)."""

    def __init__(self, text, tip, on, folder):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.k = QCheckBox(text)
        self.k.setToolTip(tip)
        self.k.setChecked(bool(on))
        self.e = QLineEdit(folder or "")
        self.e.setPlaceholderText("Thư mục nhận bản sao")
        b = QPushButton("Chọn...")
        b.clicked.connect(self._pick)
        for w in (self.k, self.e, b):
            h.addWidget(w, w is self.e)
        self.e.setEnabled(self.k.isChecked())
        self.k.toggled.connect(self.e.setEnabled)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục nhận bản sao", self.e.text())
        if d:
            self.k.setChecked(True)
            self.e.setText(d)

    def value(self):
        return self.k.isChecked(), self.e.text().strip()

    def problem(self, main_folder):
        """Lý do chưa dùng được, "" nếu ổn."""
        on, d = self.value()
        if not on:
            return ""
        if not d or not os.path.isabs(d):
            return "Hãy chọn thư mục nhận bản sao, hoặc bỏ tick ô chép thêm."
        if main_folder and copier.inside(d, main_folder) and copier.inside(main_folder, d):
            return "Thư mục nhận bản sao trùng với thư mục làm việc."
        return ""


def with_photo(files):
    """Bỏ các file .xmp không đi cùng ảnh nào."""
    stems = {os.path.splitext(f)[0].lower() for f in files if not f.lower().endswith(".xmp")}
    return [f for f in files if os.path.splitext(f)[0].lower() in stems]


class LiveIngestDialog(QDialog):
    """Cài đặt Live Ingest: thư mục theo dõi, thư mục con (vd 2 máy ảnh cùng đẩy FTP), ảnh bị chép đè cùng tên,
    tên file khi xuất, preset Develop áp ngay khi nhập."""

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Cài đặt Live Ingest")
        self.setMinimumWidth(640)
        lc = main.cfg.setdefault("live", {})
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.e_dir = QLineEdit(main.catalog.folder if main.catalog else main.cfg["app"].get("incoming", ""))
        b = QPushButton("Chọn...")
        b.clicked.connect(self._choose)
        h = QHBoxLayout()
        h.addWidget(self.e_dir, 1)
        h.addWidget(b)
        f.addRow("Thư mục theo dõi:", h)
        self.c_sub = QComboBox()
        for k, t in LIVE_SUBDIRS:
            self.c_sub.addItem(t, k)
        self.c_sub.setCurrentIndex(max(0, self.c_sub.findData(lc.get("subdirs", "merge_time"))))
        self.c_sub.setToolTip("Vd 2 máy ảnh cùng đẩy ảnh lên máy chủ FTP, mỗi máy một thư mục con (CamA, CamB).")
        f.addRow("Thư mục con:", self.c_sub)
        self.c_dup = QComboBox()
        for k, t in LIVE_DUP:
            self.c_dup.addItem(t, k)
        self.c_dup.setCurrentIndex(max(0, self.c_dup.findData(lc.get("dup", "update"))))
        f.addRow("Ảnh mới cùng tên ảnh đã có\n(file bị chép đè):", self.c_dup)
        self.c_pair = QComboBox()
        for k, t in RAW_JPG:
            self.c_pair.addItem(t, k)
        self.c_pair.setCurrentIndex(max(0, self.c_pair.findData(lc.get("raw_jpg", "raw"))))
        self.c_pair.setToolTip("Máy ghi mỗi tấm thành hai file cùng tên (RAW và JPG). File được ẩn vẫn nằm nguyên trên ổ,\n"
                               "và đi cùng ảnh khi bạn chép hoặc xoá. Ảnh đã có trong lưới thì giữ nguyên.")
        f.addRow("Chụp RAW + JPG:", self.c_pair)
        self.k_prefix = QCheckBox("Khi xuất, thêm tên thư mục con vào tên file (CamA/DSC_0001 → CamA_DSC_0001.jpg)")
        self.k_prefix.setToolTip("Tránh 2 máy cùng tên file ghi đè nhau trong thư mục xuất")
        self.k_prefix.setChecked(bool(lc.get("export_prefix", True)))
        f.addRow("Trùng tên khi xuất:", self.k_prefix)
        self.c_preset = preset_combo(main, main.ingest_preset())
        f.addRow("Preset khi nhập ảnh:", self.c_preset)
        self.copy_row = CopyToRow("Chép thêm một bản sang", "Mỗi ảnh mới nhận được chép thêm một bản sang thư mục này\n"
                                  "(vd ổ cứng ngoài, thư mục dùng chung). Ảnh có sẵn từ trước không được chép.",
                                  lc.get("copy_on"), lc.get("copy_to"))
        f.addRow("Bản sao (tuỳ chọn):", self.copy_row)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _choose(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục Live Ingest (vd thư mục máy chủ FTP nhận ảnh)",
                                             self.e_dir.text())
        if d:
            self.e_dir.setText(d)

    def accept(self):
        msg = self.copy_row.problem(self.e_dir.text().strip())
        if msg:
            QMessageBox.warning(self, "Live Ingest", msg)
            return
        super().accept()

    def values(self):
        on, to = self.copy_row.value()
        return {"copy_on": on, "copy_to": to, "folder": self.e_dir.text().strip(), "subdirs": self.c_sub.currentData(),
                "raw_jpg": self.c_pair.currentData(), "dup": self.c_dup.currentData(), "export_prefix": self.k_prefix.isChecked(),
                "preset": self.c_preset.currentData()}


class IngestDialog(QDialog):
    """Chép ảnh (JPG, RAW) từ thẻ nhớ / thư mục nguồn sang thư mục làm việc (Incoming), như Ingest của PM.
    Chép ra file .part rồi đổi tên nên Live Ingest không đọc phải ảnh dở dang."""

    def __init__(self, main, dest=""):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Ingest — chép ảnh từ thẻ nhớ")
        self.setMinimumWidth(620)
        self.stop = False
        self.sig = _ISig()
        self.sig.progress.connect(self._progress)
        self.sig.finished.connect(self._finished)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Nguồn (thẻ nhớ, ví dụ E:\\DCIM):"))
        self.e_src = QLineEdit(main.cfg["app"].get("ingest_src", ""))
        lay.addLayout(self._row(self.e_src, "Chọn nguồn"))
        lay.addWidget(QLabel("Chép vào thư mục làm việc:"))
        self.e_dst = QLineEdit(dest or main.cfg["app"].get("incoming", ""))
        lay.addLayout(self._row(self.e_dst, "Chọn đích"))
        self.copy_row = CopyToRow("Chép thêm một bản sang (không bắt buộc)", "Sao lưu ngay lúc chép từ thẻ nhớ: mỗi ảnh "
                                  "được ghi vào cả hai nơi", main.cfg["app"].get("ingest_copy_on"),
                                  main.cfg["app"].get("ingest_copy_to"))
        lay.addWidget(self.copy_row)
        self.k_date = QCheckBox("Tạo thư mục con theo ngày chụp (YYYY-MM-DD)")
        self.k_date.setChecked(bool(main.cfg["app"].get("ingest_by_date", False)))
        lay.addWidget(self.k_date)
        self.k_skip = QCheckBox("Bỏ qua ảnh đã có (trùng tên và dung lượng)")
        self.k_skip.setChecked(True)
        lay.addWidget(self.k_skip)
        self.k_open = QCheckBox("Mở thư mục đích và bật Live Ingest để xem ảnh ngay trong lúc chép")
        self.k_open.setChecked(True)
        lay.addWidget(self.k_open)
        hp = QHBoxLayout()
        hp.addWidget(QLabel("Áp preset Develop cho ảnh mới:"))
        self.c_preset = preset_combo(main, main.ingest_preset())
        self.c_preset.activated.connect(lambda _i: main.set_ingest_preset(self.c_preset.currentData()))
        hp.addWidget(self.c_preset, 1)
        lay.addLayout(hp)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        lay.addWidget(self.status)
        hb = QHBoxLayout()
        hb.addStretch(1)
        self.b_go = QPushButton("Ingest")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self.start)
        self.b_close = QPushButton("Đóng")
        self.b_close.clicked.connect(self.close_or_stop)
        hb.addWidget(self.b_go)
        hb.addWidget(self.b_close)
        lay.addLayout(hb)

    def _row(self, edit, title):
        h = QHBoxLayout()
        h.addWidget(edit)
        b = QPushButton("...")
        b.setFixedWidth(32)
        b.clicked.connect(lambda: self._pick(edit, title))
        h.addWidget(b)
        return h

    def _pick(self, edit, title):
        p = QFileDialog.getExistingDirectory(self, title, edit.text())
        if p:
            edit.setText(p)

    def start(self):
        src, dst = self.e_src.text().strip(), self.e_dst.text().strip()
        if not os.path.isdir(src):
            self.status.setText("Thư mục nguồn không tồn tại.")
            return
        if not dst:
            self.status.setText("Chưa chọn thư mục đích.")
            return
        if os.path.abspath(src) == os.path.abspath(dst):
            self.status.setText("Nguồn và đích trùng nhau.")
            return
        msg = self.copy_row.problem(dst)
        if msg:
            self.status.setText(msg)
            return
        two, dst2 = self.copy_row.value()
        try:
            for d in (dst, dst2) if two else (dst,):
                os.makedirs(d, exist_ok=True)
        except OSError as e:
            self.status.setText(f"Không tạo được thư mục: {e}")
            return
        a = self.main.cfg["app"]
        a["ingest_copy_on"], a["ingest_copy_to"] = two, dst2
        a["ingest_src"], a["ingest_by_date"] = src, self.k_date.isChecked()
        self.main.save_cfg()
        files = []
        self.stop = False
        for root, _, fs in os.walk(src):
            for f in sorted(fs):
                if f.lower().endswith(EXTS + (".xmp",)) and not f.startswith("."):
                    files.append(os.path.join(root, f))
        files = with_photo(files)
        if not files:
            self.status.setText("Không có ảnh JPG hay RAW nào trong nguồn.")
            return
        self.b_go.setEnabled(False)
        self.b_close.setText("Dừng")
        self.bar.setMaximum(len(files))
        if self.k_open.isChecked():
            self.main.open_folder(dst)
        threading.Thread(target=self._copy, args=(files, [dst] + ([dst2] if two else []), self.k_date.isChecked(),
                                                  self.k_skip.isChecked(), self.main._copy_guard() if two else None),
                         daemon=True).start()

    def _copy(self, files, dests, by_date, skip, guard=None):
        """dests[0] = thư mục làm việc; dests[1] (nếu có) = nơi giữ bản sao. Lỗi ở một nơi không làm hỏng nơi kia."""
        n_ok = n_skip = 0
        errs = []

        def one(f):
            if self.stop:
                return None
            sub, src, res = "", f, []
            if by_date:
                sub = time.strftime("%Y-%m-%d", time.localtime(read_meta(f).get("capture") or os.path.getmtime(f)))
            for k, d in enumerate(dests):
                try:
                    done, out = copier.copy(src, os.path.join(d, sub) if sub else d, os.path.basename(f),
                                            existing="both" if skip else "always", before=guard if k else None)
                    res.append(done)
                    src = out if done else f          # bản sao thứ hai chép từ ổ đích, không đọc thẻ nhớ thêm lần nữa
                except OSError as e:
                    res.append(f"{'bản sao' if k else 'ảnh'} {os.path.basename(f)}: {e}")
            return res

        # vài ảnh cùng lúc: thẻ nhớ đọc ảnh sau trong khi ổ đích đang ghi ảnh trước
        with ThreadPoolExecutor(COPIES, thread_name_prefix="ingest") as ex:
            for i, (f, res) in enumerate(zip(files, ex.map(one, files)), 1):
                if res is None:                        # đã bấm Dừng
                    continue
                errs += [r for r in res if isinstance(r, str)]
                n_ok += res[0] is True
                n_skip += res[0] is False
                self.sig.progress.emit(i, len(files), os.path.basename(f))
        self.sig.finished.emit(n_ok, n_skip, f"{len(errs)} lỗi, gần nhất: {errs[-1]}" if errs else "")

    def _progress(self, i, n, name):
        self.bar.setValue(i)
        self.status.setText(f"{i}/{n}  {name}")

    def _finished(self, n_ok, n_skip, err):
        self.b_go.setEnabled(True)
        self.b_close.setText("Đóng")
        msg = f"Đã chép {n_ok} ảnh" + (f", bỏ qua {n_skip} ảnh đã có" if n_skip else "")
        if err:
            msg += f". Có {err}"
        if self.stop:
            msg += " (đã dừng)"
        self.status.setText(msg)
        self.main.log("Ingest: " + msg)

    def close_or_stop(self):
        if not self.b_go.isEnabled():
            self.stop = True
        else:
            self.accept()
