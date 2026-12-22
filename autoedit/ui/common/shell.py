"""Khung giao diện lai Photo Mechanic + Lightroom: thanh module (Culling | Develop | Edit), panel kiểu PM,
thanh lọc sao/nhãn màu, hộp thoại Ingest (chép ảnh từ thẻ nhớ)."""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from autoedit.library import copier
from autoedit.library.catalog import COLORS, read_meta
from autoedit.ui.common import theme

# ------------------------------------------------------------------ giao diện tối kiểu Lightroom Classic (Library)

LIB_EXTRA = """
#cullingPage { background:#1f1f1f; }
#cullingPage QWidget#pmChrome { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #313131, stop:1 #2a2a2a);
    color:#c9c9c9; border-bottom:1px solid #161616; }
#cullingPage QWidget#pmPreviewPane { background:#1e1e1e; }
#cullingPage QLabel { color:#c4c4c4; background:transparent; }
#pmPanelTitle { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #343434, stop:1 #2c2c2c); color:#d4d4d4;
    border-top:1px solid #3c3c3c; border-bottom:1px solid #171717; padding:5px 8px; font-size:12px; }
#pmPanelTitle:hover { color:#ffffff; }
#pmPanelBody { background:#282828; color:#c8c8c8; }
#pmPanelBody QLabel { color:#c4c4c4; }
#pmQuick { background:#282828; }
#pmQuick QPushButton#pmAction { background:transparent; color:#cdcdcd; border:none; border-radius:3px;
    text-align:left; padding:4px 10px; min-height:14px; }
#pmQuick QPushButton#pmAction:hover { background:#373737; color:#ffffff; }
#pmQuick QPushButton#pmAction:checked { background:#4c4c4c; color:#ffffff; font-weight:bold; }
#cullingPage QPushButton#pmSecHead { background:transparent; border:none; border-top:1px solid #343434;
    border-radius:0px; color:#a2a2a2; font-weight:bold; text-align:left; padding:6px 6px 3px 6px; min-height:14px; }
#cullingPage QPushButton#pmSecHead:hover { color:#eeeeee; background:transparent; }
#pmSection { color:#a2a2a2; font-weight:bold; padding:6px 6px 2px 6px; border-top:1px solid #343434; }
#pmTasks QPlainTextEdit { background:#202020; color:#a8a8a8; border:none; font-size:11px; }
#pmTasks QProgressBar { background:#1c1c1c; border:1px solid #141414; border-radius:3px; text-align:center;
    color:#dcdcdc; font-size:10px; }
#pmTasks QProgressBar::chunk { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #727272, stop:1 #5c5c5c);
    border-radius:2px; }
#cullingPage QListView#pmGrid { background:#262626; border:none; }
#cullingPage QSplitter::handle { background:#121212; }
#pmInfo { color:#bdbdbd; background:#232323; padding:5px 8px; border-top:1px solid #161616; }
#cullingPage QLabel#pmMuted { color:#8a8a8a; font-size:10px; }
#cullingPage QAbstractSpinBox { padding-right:3px; }
#cullingPage QAbstractSpinBox::up-button, #cullingPage QAbstractSpinBox::down-button { width:0px; border:none; }
"""

PM_CSS = theme.dev_css("#cullingPage") + LIB_EXTRA      # tên cũ giữ lại cho mã cũ / bigpreview

HEADER_CSS = """
#lrHeader { background:#1b1b1b; border-bottom:1px solid #000; }
#lrBrand { color:#bdbdbd; font-size:15px; }
#lrBrandSub { color:#7a7a7a; font-size:10px; }
#actText { color:#cfcfcf; font-size:11px; }
#actMore { color:#8a8a8a; font-size:10px; }
QProgressBar#actBar { background:#3a3a3a; border:none; border-radius:1px; }
QProgressBar#actBar::chunk { background:#a8a8a8; border-radius:1px; }
QProgressBar#actBar[done="true"]::chunk { background:#6fa86f; }
QToolButton#actCancel { color:#8a8a8a; background:transparent; border:none; font-size:11px; padding:0 2px; }
QToolButton#actCancel:hover { color:#f0f0f0; }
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

    def __init__(self, modules):
        super().__init__()
        self.setObjectName("lrHeader")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(HEADER_CSS)
        self.setFixedHeight(54)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 4, 18, 4)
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
        self.btns = []
        for i, (name, key) in enumerate(modules):
            b = QToolButton()
            b.setText(name)
            b.setToolTip(f"{name} ({key})")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.clicked.emit(i))
            self.btns.append(b)
            lay.addWidget(b)
            if i < len(modules) - 1:
                sep = QLabel("|")
                sep.setStyleSheet("color:#555; font-size:16px; padding:0 4px")
                lay.addWidget(sep)
        lay.addSpacing(10)
        self.b_help = QToolButton()
        self.b_help.setText("?")
        self.b_help.setCursor(Qt.PointingHandCursor)
        self.b_help.setToolTip("Hướng dẫn nhanh cho module đang mở (F1: sách hướng dẫn)")
        self.b_help.setFixedSize(24, 24)
        self.b_help.setStyleSheet("QToolButton{background:#2f3a4a;color:#bcd2f0;border:1px solid #4b6a94;"
                                  "border-radius:12px;font-weight:700;font-size:13px}"
                                  "QToolButton:hover{background:#3a4c66;color:#ffffff}")
        self.b_help.clicked.connect(self.help.emit)
        lay.addWidget(self.b_help)
        self.set_active(0)

    def set_active(self, idx):
        for i, b in enumerate(self.btns):
            col = "#ececec" if i == idx else "#808080"
            b.setStyleSheet(f"QToolButton{{background:transparent;border:none;color:{col};font-size:17px;"
                            f"padding:2px 6px;}} QToolButton:hover{{color:#ffffff;}}")


class _PanelTitle(QLabel):
    clicked = Signal()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class PMPanel(QWidget):
    """Panel kiểu Photo Mechanic: thanh tiêu đề xám + thân trắng. collapsible=True: nhấp tiêu đề để thu gọn /
    mở ra như panel của Lightroom (tam giác ▾ / ▸)."""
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
            self.title.setText(("▾  " if self.expanded else "▸  ") + self.title_text)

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
        self.setToolTip((a.toolTip() if a.toolTip() != a.text() else text) + (f"  ({sc})" if sc else ""))
        self.setEnabled(a.isEnabled())
        if a.isCheckable():
            self.setChecked(a.isChecked())


# ------------------------------------------------------------------ lọc sao / nhãn màu kiểu PM

class _Chip(QToolButton):
    def __init__(self, text="", color=None):
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.color = color
        self.setFixedHeight(20)
        self.setCursor(Qt.PointingHandCursor)
        if color is None:
            self.setStyleSheet("QToolButton{background:transparent;color:#9a9a9a;border:1px solid transparent;"
                               "border-radius:3px;padding:0 4px;font-size:11px}"
                               "QToolButton:hover{color:#ffffff;background:#383838}"
                               "QToolButton:checked{background:#5a5a5a;color:#ffffff;border:1px solid #6e6e6e;"
                               "font-weight:bold}")
        else:
            self.setFixedWidth(18)

    def paintEvent(self, e):
        if self.color is None:
            return super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(2, 4, -2, -4)
        p.setPen(QColor("#ffffff") if self.isChecked() else QColor("#141414"))
        p.setBrush(QColor(self.color) if self.color != "#ffffff" else QColor("#4a4a4a"))
        p.drawRoundedRect(r.adjusted(0, 0, -1, -1), 2, 2)
        if self.isChecked():
            p.setPen(QColor("white" if self.color not in ("#fdd835", "#ffffff") else "#111"))
            f = QFont()
            f.setBold(True)
            f.setPointSize(8)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, "✓")


class RatingColorFilter(QWidget):
    """[0★ 1★ 2★ 3★ 4★ 5★] [■■■■■■] — bấm để lọc (nhiều lựa chọn), không chọn gì = tất cả."""
    changed = Signal(object, object, object)       # sao, nhãn màu, cờ

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.k_rate = QCheckBox()
        self.k_rate.setToolTip("Bật lọc theo sao")
        self.k_rate.setChecked(True)
        self.k_rate.toggled.connect(self._emit)
        lay.addWidget(self.k_rate)
        self.stars = []
        for i in range(6):
            c = _Chip(f"{i}★")
            c.setToolTip(f"Hiện ảnh {i} sao (bấm nhiều nút để chọn nhiều mức)")
            c.toggled.connect(self._emit)
            self.stars.append(c)
            lay.addWidget(c)
        lay.addSpacing(10)
        self.flags = []                   # lọc theo cờ như thanh Attribute của LrC
        for key, text, tip in (("tag", "⚑", "Ảnh có cờ (Tag / Pick)"), ("none", "⚐", "Ảnh không cờ"),
                               ("reject", "✕", "Ảnh bị loại (Reject)")):
            c = _Chip(text)
            c.key = key
            c.setToolTip(tip + " — bấm nhiều nút để chọn nhiều loại")
            c.toggled.connect(self._emit)
            self.flags.append(c)
            lay.addWidget(c)
        self.b_del = QToolButton()                 # chỉ hiện khi đang xem riêng ảnh bị loại
        self.b_del.setText("🗑")
        self.b_del.setToolTip("Xoá mọi ảnh bị loại (hỏi trước khi xoá). Phím Delete.")
        self.b_del.setVisible(False)
        lay.addWidget(self.b_del)
        lay.addSpacing(10)
        self.k_col = QCheckBox()
        self.k_col.setToolTip("Bật lọc theo nhãn màu")
        self.k_col.setChecked(True)
        self.k_col.toggled.connect(self._emit)
        lay.addWidget(self.k_col)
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
                "dup": self.c_dup.currentData(), "export_prefix": self.k_prefix.isChecked(),
                "preset": self.c_preset.currentData()}


class IngestDialog(QDialog):
    """Chép ảnh JPG từ thẻ nhớ / thư mục nguồn sang thư mục làm việc (Incoming), như Ingest của PM.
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
                if f.lower().endswith((".jpg", ".jpeg")) and not f.startswith("."):
                    files.append(os.path.join(root, f))
        if not files:
            self.status.setText("Không có ảnh JPG nào trong nguồn.")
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
        for i, f in enumerate(files, 1):
            if self.stop:
                break
            sub = ""
            if by_date:
                sub = time.strftime("%Y-%m-%d", time.localtime(read_meta(f).get("capture") or os.path.getmtime(f)))
            for k, d in enumerate(dests):
                try:
                    done, _out = copier.copy(f, os.path.join(d, sub) if sub else d, existing="both" if skip else "always",
                                             before=guard if k else None)
                    if k == 0:
                        n_ok += done
                        n_skip += not done
                except OSError as e:
                    errs.append(f"{'bản sao' if k else 'ảnh'} {os.path.basename(f)}: {e}")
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
