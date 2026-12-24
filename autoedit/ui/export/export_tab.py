"""Tab Export: cửa sổ xuất ảnh đầy đủ.

Trái : ảnh nào được xuất · preset xuất (tích nhiều preset để xuất một lượt nhiều bản).
Giữa : mọi thiết lập (form.ExportForm), tự lưu, Ctrl+Shift+E ở nơi khác dùng lại đúng thiết lập này.
Phải : xem trước đúng ảnh sẽ xuất (crop, màu, watermark), tên file, cỡ, dung lượng, nơi lưu, tiến trình, nút Xuất.
Dưới : filmstrip chung với các tab khác."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, QThreadPool, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QScrollArea, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from autoedit.engine import cropai, develop, smartdn
from autoedit.library import exporter, pipeline
from autoedit.ui.common import smooth, theme
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import ItemRole, film_strip, rgb_to_qimage
from autoedit.ui.common.wrap import AutoSplit, low_screen
from autoedit.ui.export.form import ExportForm, SECTION_CSS, combo, muted, pick

SCOPES = [("sel", "Ảnh đang chọn"), ("tag", "Ảnh đã Tag"), ("shown", "Mọi ảnh đang hiện ở lưới"), ("good", "Ảnh đạt (không bị loại)"),
          ("todo", "Chưa xuất hoặc đã sửa sau khi xuất")]
SIDE = 1400                 # cỡ bản xem trước
# preset có sẵn không đổi nơi lưu, cách đặt tên, watermark, retouch... của bạn
KEEP = ("location", "folder", "subfolder_on", "subfolder", "existing", "rename_on", "rename", "custom", "template", "start",
        "ext_case", "after", "app_path", "ftp", "beep", "watermark_on", "watermark", "retouch_on", "retouch", "retouch_tools",
        "retouch_keep", "use_edit", "use_sdn", "use_crop", "use_design", "artist", "copyright")
CSS = theme.dev_css("#exportTab") + SECTION_CSS + """
#exportSide { background:#282828; }
#exportTab QLabel#h { color:#e8e8e8; font-size:12px; font-weight:600; }
#exportTab QLabel#val { color:#e4e4e4; font-size:12px; }
#exportTab QPushButton#go { background:#2f7dd1; border:1px solid #4a94e4; color:#fff; font-size:14px; font-weight:600;
  padding:9px; border-radius:6px; }
#exportTab QPushButton#go:hover { background:#3a8ae0; }
#exportTab QPushButton#go:disabled { background:#34404d; border-color:#3a4652; color:#7f8a95; }
#exportTab QProgressBar { background:#1c1c1c; border:1px solid #141414; border-radius:3px; height:8px; }
#exportTab QProgressBar::chunk { background:#4d8fd1; border-radius:2px; }
#exportTab QComboBox { background:#1f1f1f; border:1px solid #3d3d3d; padding:3px 18px 3px 7px; }
#exportTab QComboBox:disabled, #exportTab QLineEdit:disabled, #exportTab QSpinBox:disabled { color:#6e6e6e; border-color:#303030; }
#exportTab QLineEdit, #exportTab QSpinBox, #exportTab QDoubleSpinBox { padding:3px 5px; border:1px solid #3d3d3d; }
#exportTab QCheckBox:disabled { color:#6e6e6e; }
#exportTab QTreeWidget::indicator { width:12px; height:12px; border:1px solid #777; border-radius:2px; background:#1f1f1f; }
#exportTab QTreeWidget::indicator:checked { background:#4d8fd1; border-color:#7fb0e6; }
"""


def mb(n):
    return f"{n / 1024:.0f} KB" if n < 1 << 20 else f"{n / (1 << 20):.1f} MB".replace(".", ",") if n < 1 << 30 else \
        f"{n / (1 << 30):.1f} GB".replace(".", ",")


class OutView(QWidget):
    """Ảnh sẽ xuất. Nhấp: xem ở 100 % đúng file thật (kéo để di chuyển), nhấp lại: vừa khung."""
    want_exact = Signal()

    def __init__(self):
        super().__init__()
        self.pix, self.exact, self.full, self.text = None, False, False, ""
        self.center, self.press = QPointF(.5, .5), None
        self.setMinimumSize(280, 130)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Nhấp: xem ở 100 %, đúng như file xuất ra")

    def set_pix(self, pix, exact=False):
        self.pix, self.exact, self.text = pix, exact, ""
        self.full = self.full and exact
        self.update()

    def set_text(self, text):
        self.text = text
        self.update()

    def _rect(self):
        w, h = self.pix.width(), self.pix.height()
        if self.full:
            r = self.devicePixelRatioF()
            w, h = w / r, h / r
            half = QPointF(min(.5, self.width() / 2 / w), min(.5, self.height() / 2 / h))
            self.center = QPointF(min(max(self.center.x(), half.x()), 1 - half.x()), min(max(self.center.y(), half.y()), 1 - half.y()))
            return QRectF(self.width() / 2 - self.center.x() * w, self.height() / 2 - self.center.y() * h, w, h)
        f = min((self.width() - 24) / w, (self.height() - 24) / h, 1 if self.exact else 9)
        return QRectF((self.width() - w * f) / 2, (self.height() - h * f) / 2, w * f, h * f)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#191919"))
        if self.pix is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform, not self.full)
            p.drawPixmap(self._rect(), self.pix, QRectF(self.pix.rect()))
        if self.text:
            p.setPen(QColor("#d8d8d8"))
            r = p.fontMetrics().boundingRect(self.text).adjusted(-12, -6, 12, 6)
            r.moveCenter(self.rect().center() if self.pix is None else QPoint(self.width() // 2, self.height() - 26))
            p.setBrush(QColor(20, 20, 20, 200))
            p.save()
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 6, 6)
            p.restore()
            p.drawText(r, Qt.AlignCenter, self.text)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.pix is not None:
            self.press = (e.position(), QPointF(self.center), False)

    def mouseMoveEvent(self, e):
        if self.press and self.full:
            at, c, _m = self.press
            d = e.position() - at
            r = self._rect()
            self.center = QPointF(c.x() - d.x() / r.width(), c.y() - d.y() / r.height())
            self.press = (at, c, d.manhattanLength() > 4 or _m)
            self.update()

    def mouseReleaseEvent(self, e):
        press, self.press = self.press, None
        if press is None or press[2]:
            return
        if not self.full:
            r = self._rect()
            self.center = QPointF((e.position().x() - r.x()) / r.width(), (e.position().y() - r.y()) / r.height())
        self.full = not self.full
        if self.full and not self.exact:
            self.full = False
            self.want_exact.emit()
        self.update()


class ExportTab(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.setObjectName("exportTab")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(CSS)
        self.gen, self.items, self.shot, self.n_sdn = 0, [], None, 0
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.sig = FnSignal()
        self.sig.done.connect(self._rendered)
        ui = self._ui()
        body = self.body = AutoSplit(self._share)
        body.setChildrenCollapsible(False)

        self._ui_left(ui, body)
        self._ui_form(main, ui, body)
        self._ui_right(main, ui, body)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 2)
        body.setStretchFactor(2, 3)
        self.form_wide = max(x.body.minimumSizeHint().width() for x in self.form.sec.values()) + 24
        for x, m in ((body.widget(0), 200), (self.sc, min(480, self.form_wide)), (body.widget(2), 300)):
            x.setMinimumWidth(m)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(body, 1)
        self.film, self.film_delegate = film_strip(main)
        self.film.setFixedHeight(104 if low_screen() else 140)
        lay.addWidget(self.film)

        self.t_render, self.t_save = QTimer(self), QTimer(self)
        for t, ms, fn in ((self.t_render, 220, self.render), (self.t_save, 500, self._save)):
            t.setSingleShot(True)
            t.setInterval(ms)
            t.timeout.connect(fn)
        self.t_run = QTimer(self)
        self.t_run.setInterval(200)
        self.t_run.timeout.connect(self._progress)
        self.form.changed.connect(self._changed)
        self.form.retouch_setup.connect(self._retouch_setup)
        self.form.ftp_setup.connect(main.ftp_settings)
        for sig in (self.c_scope.currentIndexChanged, self.k_skip.toggled, self.k_multi.toggled, self.k_ask.toggled):
            sig.connect(lambda *_: (self._refresh_items(), self.t_save.start()))
        for s in self.form.sec.values():
            s.head.clicked.connect(self.t_save.start)
        self._reload_presets()
        smooth.apply_all(self)

    def _share(self, room):
        """Ba cột theo cửa sổ. Màn hình hẹp: bảng thiết lập ở giữa được đủ chỗ trước, khỏi phải cuộn ngang."""
        left = max(200, min(250, room * 250 // 1570))
        form = max(min(self.form_wide, room - left - 300), room * 560 // 1570)
        return [left, form, room - left - form]

    def _ui_left(self, ui, body):
        """Cột trái: nhóm ảnh sẽ xuất và danh sách preset xuất."""
        left = QFrame()
        left.setObjectName("exportSide")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(10, 10, 10, 8)
        lv.addWidget(self._h("Ảnh sẽ xuất"))
        self.c_scope = combo(SCOPES, "Nhóm ảnh được xuất")
        pick(self.c_scope, ui.get("scope", "sel"))
        lv.addWidget(self.c_scope)
        self.k_skip = QCheckBox("Bỏ qua ảnh bị loại")
        self.k_skip.setChecked(ui.get("skip_rejected", True))
        lv.addWidget(self.k_skip)
        self.l_count = muted()
        self.l_count.setWordWrap(True)
        lv.addWidget(self.l_count)
        lv.addSpacing(10)
        lv.addWidget(self._h("Preset xuất"))
        t = muted("Nhấp để nạp vào bảng bên phải. Tích ô để xuất một lượt nhiều bản, ví dụ bản web và bản cỡ gốc.")
        t.setWordWrap(True)
        lv.addWidget(t)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(12)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setTextElideMode(Qt.ElideRight)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.itemClicked.connect(self._preset_clicked)
        self.tree.itemChanged.connect(lambda *_: self._refresh_button())
        self.tree.customContextMenuRequested.connect(self._preset_menu)
        lv.addWidget(self.tree, 1)
        self.k_multi = QCheckBox("Mỗi preset một thư mục con")
        self.k_multi.setToolTip("Khi tích từ 2 preset trở lên: ảnh của mỗi preset vào thư mục con mang tên preset đó")
        self.k_multi.setChecked(ui.get("multi_sub", True))
        lv.addWidget(self.k_multi)
        h = QHBoxLayout()
        self.b_add, self.b_remove = QPushButton("Lưu preset..."), QPushButton("Xoá")
        self.b_add.setToolTip("Lưu thiết lập hiện tại thành preset xuất (trùng tên = cập nhật)")
        self.b_add.clicked.connect(self._preset_add)
        self.b_remove.clicked.connect(self._preset_remove)
        h.addWidget(self.b_add, 1)
        h.addWidget(self.b_remove)
        lv.addLayout(h)
        body.addWidget(left)

    def _ui_form(self, main, ui, body):
        """Cột giữa: bảng thiết lập (form.py)."""
        self.form = ExportForm(main)
        for k in ui.get("closed", ["sharpen", "content", "post"]):
            if k in self.form.sec:
                self.form.sec[k].set_expanded(False)
        self.sc = QScrollArea()
        self.sc.setWidgetResizable(True)
        self.sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.sc.setWidget(self.form)
        body.addWidget(self.sc)

    def _ui_right(self, main, ui, body):
        """Cột phải: ảnh xem trước, thông tin file ra, tiến độ, nút Xuất."""
        right = QFrame()
        right.setObjectName("exportSide")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 8)
        self.view = OutView()
        self.view.want_exact.connect(lambda: self.render(exact=True))
        rv.addWidget(self.view, 1)
        g = QGridLayout()
        g.setContentsMargins(12, 6, 12, 2)
        g.setHorizontalSpacing(12)
        g.setColumnStretch(1, 1)
        self.vals = {}
        for r, (k, name) in enumerate((("name", "Tên file"), ("size", "Kích thước"), ("bytes", "Dung lượng"), ("dir", "Nơi lưu"))):
            g.addWidget(muted(name), r, 0)
            v = self.vals[k] = QLabel("")
            v.setObjectName("val")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.setMinimumWidth(60)
            g.addWidget(v, r, 1)
        self.b_open = QPushButton("Mở")
        self.b_open.setToolTip("Mở thư mục xuất")
        self.b_open.clicked.connect(self._open_dir)
        g.addWidget(self.b_open, 3, 2)
        self.b_exact = QPushButton("Dựng thử")
        self.b_exact.setToolTip("Dựng ảnh đang xem đúng như khi xuất (không ghi file): xem ở 100 % và biết dung lượng chính xác")
        self.b_exact.clicked.connect(lambda: self.render(exact=True))
        g.addWidget(self.b_exact, 2, 2)
        rv.addLayout(g)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.l_run = muted()
        self.l_run.setWordWrap(True)
        h = QHBoxLayout()
        h.setContentsMargins(12, 2, 12, 0)
        h.addWidget(self.bar, 1)
        self.b_stop = QPushButton("Dừng")
        self.b_stop.clicked.connect(lambda: main.cancel_task("ex"))
        h.addWidget(self.b_stop)
        self.bar.hide()
        self.b_stop.hide()
        rv.addLayout(h)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(12, 0, 12, 0)
        v.addWidget(self.l_run)
        self.b_go = QPushButton("Xuất")
        self.b_go.setObjectName("go")
        self.b_go.setCursor(Qt.PointingHandCursor)
        self.b_go.clicked.connect(self.run)
        v.addWidget(self.b_go)
        self.k_fast = QCheckBox("")                 # cùng một lựa chọn với ô Smart Denoise ở mục Nội dung ảnh
        self.k_fast.setToolTip("Xuất ngay với ảnh chưa khử nhiễu, không phải chờ AI. Thiết lập Smart Denoise của ảnh giữ nguyên")
        self.k_fast.toggled.connect(lambda on: self.form.k_sdn.setChecked(not on))
        v.addWidget(self.k_fast)
        self.k_ask = QCheckBox("Ctrl+Shift+E mở tab này")
        self.k_ask.setToolTip("Bỏ tích: Ctrl+Shift+E xuất ngay theo thiết lập đang có, không mở tab")
        self.k_ask.setChecked(bool(ui.get("ask", False)))
        v.addWidget(self.k_ask)
        rv.addWidget(w)
        body.addWidget(right)

    @staticmethod
    def _h(text):
        lab = QLabel(text)
        lab.setObjectName("h")
        return lab

    def _ui(self):
        return self.main.cfg.setdefault("export_ui", {})

    # ============================================================ mở tab, chọn ảnh
    def attach(self, proxy, sel):
        self.film.setModel(proxy)
        self.film.setSelectionModel(sel)
        self.film.setItemDelegate(self.film_delegate)
        self.film.setIconSize(QSize(96, 96))
        sel.selectionChanged.connect(lambda *_: self.isVisible() and self._refresh_items())
        sel.currentChanged.connect(lambda *_: self.isVisible() and self.t_render.start())

    def open_at(self, section=None, selected=False):
        if selected:
            pick(self.c_scope, "sel")
        if section:
            s = self.form.sec[section]
            s.set_expanded(True)
            QTimer.singleShot(0, lambda: self.sc.ensureWidgetVisible(s, 0, 20))

    def activate(self):
        """Vừa chuyển sang tab này: thiết lập có thể đã đổi ở Cài đặt, danh sách ảnh có thể đã khác."""
        self.flush()                              # vừa đổi chưa kịp lưu: lưu trước, kẻo bị bản cũ đè lên
        es = self.main.export_settings()
        if es != self.form.value():
            self.form.load(es)
        self._refresh_items()
        self.t_render.start()
        self.film.setFocus()

    def scope_items(self):
        m, s = self.main, self.c_scope.currentData()
        rows = [m.proxy.index(r, 0).data(ItemRole) for r in range(m.proxy.rowCount())]
        if s == "sel":
            out = m.selected_items()
        elif s == "tag":
            out = [i for i in m.model.items if i.tag]
        elif s == "shown":
            out = rows
        elif s == "good":
            out = m.model.items
        else:
            out = [i for i in m.model.items if not i.export_path or i.extra.get("stale")]
        at = {i.path: r for r, i in enumerate(rows)}
        out = [i for i in out if i and not (i.rejected and (s == "good" or s != "sel" and self.k_skip.isChecked()))]
        return sorted(out, key=lambda i: (at.get(i.path, 1 << 30), i.seq))        # đánh số theo thứ tự đang xếp ở lưới

    def _refresh_items(self):
        self.k_skip.setVisible(self.c_scope.currentData() not in ("sel", "good"))
        self.items = self.scope_items() if self.main.catalog else []
        n = len(self.items)
        px = sum((i.width or 0) * (i.height or 0) for i in self.items) / 1e6
        self.l_count.setText(f"{n} ảnh · {px:,.0f} MP".replace(",", ".") if n else "Chưa có ảnh nào." if self.c_scope.currentData() != "sel" else
                             "Chưa chọn ảnh. Chọn ở dải ảnh bên dưới.")
        self.n_sdn = sum(smartdn.active(develop.effective(i.edit)) for i in self.items if i.edit)
        self._refresh_button()
        self._info()

    def _refresh_button(self):
        n, k = len(self.items), len(self.ticked())
        self.b_go.setEnabled(n > 0)
        self.b_go.setText(f"Xuất {n} ảnh" + (f" × {k} preset" if k > 1 else " theo preset đã tích" if k else "") if n else "Xuất")
        self.k_multi.setEnabled(k > 1)
        d = self._current()
        self.b_remove.setEnabled(bool(d and not d["builtin"]))
        self._refresh_fast()

    # ============================================================ xem trước
    def _sample(self):
        it = self.main.current_item()
        if it is None or (self.items and it not in self.items and self.c_scope.currentData() != "sel"):
            it = self.items[0] if self.items else it
        return it

    def _refresh_fast(self):
        """Ô "Bỏ qua Smart Denoise" dưới nút Xuất: chỉ hiện khi trong nhóm có ảnh đang bật Smart Denoise."""
        es = self.form.value()
        self.k_fast.setVisible(self.n_sdn > 0 and es["use_edit"])
        self.k_fast.setText(f"Bỏ qua Smart Denoise ({self.n_sdn} ảnh đang bật)")
        self.k_fast.blockSignals(True)
        self.k_fast.setChecked(not es["use_sdn"])
        self.k_fast.blockSignals(False)

    def _changed(self):
        self._refresh_fast()
        self._info()
        self.t_render.start()
        self.t_save.start()

    def _info(self):
        """Tên file, cỡ in, nơi lưu: tính ngay, không chờ dựng ảnh."""
        it, es = self._sample(), self.form.value()
        if it is None or not self.main.catalog:
            for v in self.vals.values():
                v.setText("")
            self.form.set_example("", "")
            return
        i = self.items.index(it) if it in self.items else 0
        path = self.main.out_path(it, es, i, max(1, len(self.items)))
        self._dir = os.path.dirname(path)
        name = os.path.basename(path)
        text = ""
        if it.width and it.height:
            crop = it.crop if es["use_crop"] else None
            f = exporter.output_scale(it.width, it.height, crop, es, cropai.enlarge(it.edit if es["use_edit"] else None, crop))
            w, h = round(it.width * (crop[2] if crop else 1) * f), round(it.height * (crop[3] if crop else 1) * f)
            text = f"{w} × {h} px · {w * h / 1e6:.1f} MP · in {w / es['ppi'] * 2.54:.1f} × {h / es['ppi'] * 2.54:.1f} cm".replace(".", ",")
        self.form.set_example(name, text)
        self.vals["name"].setText(name)
        self.vals["size"].setText(text)
        self.vals["dir"].setText(self.vals["dir"].fontMetrics().elidedText(self._dir, Qt.ElideMiddle, max(120, self.vals["dir"].width())))
        self.vals["dir"].setToolTip(self._dir)

    def render(self, exact=False):
        it = self._sample()
        if not self.isVisible():
            return
        self.gen += 1
        self.pool.clear()
        self.b_exact.setEnabled(it is not None)
        if it is None:
            self.view.set_pix(None)
            self.view.set_text("Chưa có ảnh")
            return
        es = self.form.value()
        job = self.main.make_job(it, es)
        d = getattr(self, "_dir", "")
        self.view.set_text("Đang dựng đúng như file xuất…" if exact else "Đang dựng…" if self.shot != it.path else "")

        def fn():
            if exact:
                out, n = pipeline.export_exact(job)
                size = (out.shape[1], out.shape[0])
            else:
                out, size, n = pipeline.export_preview(job, SIDE)
            return {"img": rgb_to_qimage(out), "size": size, "bytes": n, "exact": exact, "free": _free(d)}
        self.pool.start(FnJob(self.gen, fn, self.sig, it.path))

    def _rendered(self, gen, res, path):
        if gen != self.gen:
            return
        if not isinstance(res, dict):
            self.view.set_text("Không dựng được: " + str(res).splitlines()[0])
            return
        self.shot = path
        self.view.set_pix(QPixmap.fromImage(res["img"]), res["exact"])
        if res["exact"]:
            self.view.full = True
            self.view.update()
        n, total = len(self.items), res["bytes"] * len(self.items)
        text = f"{'' if res['exact'] else '≈ '}{mb(res['bytes'])}" + (f" mỗi ảnh · ≈ {mb(total)} cho {n} ảnh" if n > 1 else "")
        if res["free"] is not None:
            low = res["free"] < total * 1.1 + (50 << 20)
            text += f" · ổ còn {mb(res['free'])}" + (" (KHÔNG ĐỦ CHỖ)" if low else "")
        self.vals["bytes"].setText(text)

    def _open_dir(self):
        d = getattr(self, "_dir", "")
        while d and not os.path.isdir(d) and os.path.dirname(d) != d:
            d = os.path.dirname(d)
        if d:
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ============================================================ lưu thiết lập
    def _save(self):
        m, ui = self.main, self._ui()
        m.cfg["export"] = self.form.value()
        ui.update(scope=self.c_scope.currentData(), skip_rejected=self.k_skip.isChecked(), multi_sub=self.k_multi.isChecked(),
                  ask=self.k_ask.isChecked(), closed=[k for k, s in self.form.sec.items() if s.body.isHidden()])
        m.save_cfg()

    def flush(self):
        if self.t_save.isActive():
            self.t_save.stop()
            self._save()

    # ============================================================ preset xuất
    def _presets(self):
        return self.main.cfg.setdefault("export_presets", {})

    def _reload_presets(self, select=None):
        ticked = {d["name"] for d in self.ticked()}
        self.tree.blockSignals(True)
        self.tree.clear()
        for title, data in (("Có sẵn", exporter.BUILTIN_PRESETS), ("Preset của tôi", dict(sorted(self._presets().items())))):
            top = QTreeWidgetItem([title])
            top.setFlags(Qt.ItemIsEnabled)
            self.tree.addTopLevelItem(top)
            for name, es in data.items():
                ch = QTreeWidgetItem([name])
                ch.setToolTip(0, f"{name}\n{exporter.summary(exporter.settings(es))}")
                ch.setData(0, Qt.UserRole, {"builtin": title == "Có sẵn", "name": name, "es": es})
                ch.setCheckState(0, Qt.Checked if name in ticked else Qt.Unchecked)
                top.addChild(ch)
                if name == select:
                    self.tree.setCurrentItem(ch)
            top.setExpanded(True)
        self.tree.blockSignals(False)
        self._refresh_button()

    def ticked(self):
        """Các preset đang tích, theo thứ tự trên cây."""
        tops = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        return [c.data(0, Qt.UserRole) for t in tops for c in (t.child(i) for i in range(t.childCount())) if c.checkState(0) == Qt.Checked]

    def _current(self):
        ti = self.tree.currentItem()
        return ti.data(0, Qt.UserRole) if ti else None

    def preset_settings(self, d):
        es = dict(d["es"])
        if d["builtin"]:
            cur = self.form.value()
            es = {**exporter.EXPORT_DEFAULTS, **{k: cur[k] for k in KEEP}, **es}
        return exporter.settings(es)

    def _preset_clicked(self, ti, _c=0):
        d = ti.data(0, Qt.UserRole)
        if d:
            self.form.load(self.preset_settings(d))
        self._refresh_button()

    def _preset_menu(self, pos):
        ti = self.tree.itemAt(pos)
        d = ti.data(0, Qt.UserRole) if ti else None
        if not d or d["builtin"]:
            return
        self.tree.setCurrentItem(ti)
        m = QMenu(self)
        m.addAction("Cập nhật bằng thiết lập hiện tại", lambda: self._preset_put(d["name"]))
        m.addAction("Xoá", self._preset_remove)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _preset_put(self, name):
        self._presets()[name] = self.form.value()
        self.main.save_cfg()
        self._reload_presets(select=name)

    def _preset_add(self):
        d = self._current()
        name, ok = QInputDialog.getText(self, "Lưu preset xuất", "Tên preset (trùng tên = cập nhật):",
                                        text=d["name"] if d and not d["builtin"] else "")
        if ok and name.strip():
            self._preset_put(name.strip())

    def _preset_remove(self):
        d = self._current()
        if d and not d["builtin"] and QMessageBox.question(self, "Preset xuất", f"Xoá preset “{d['name']}”?") == QMessageBox.Yes:
            self._presets().pop(d["name"], None)
            self.main.save_cfg()
            self._reload_presets()

    # ============================================================ retouch, xuất
    def _retouch_setup(self):
        items = self.items or ([self._sample()] if self._sample() else [])
        if not items:
            QMessageBox.information(self, "Retouch", "Chọn ít nhất một ảnh để xem thử.")
            return
        es = self.form.value()

        def done(rt):
            if rt is not None:
                self.form.set_retouch(rt)
            self.open_at("retouch")
        self.main.export_retouch(items, es, done)

    def run(self):
        """Nút Xuất: các preset đang tích, hoặc thiết lập ở giữa nếu không tích preset nào."""
        self.flush()
        picks = [(d["name"], self.preset_settings(d)) for d in self.ticked()] or [("", self.form.value())]
        for name, es in picks:
            bad = self.form.problem(es)
            if bad:
                QMessageBox.warning(self, "Export", (f"Preset “{name}”: " if name else "") + bad)
                return
            if len(picks) > 1 and self.k_multi.isChecked():
                es.update(subfolder_on=True, subfolder=name if not es["subfolder_on"] or name in exporter.BUILTIN_PRESETS else es["subfolder"])
        self._refresh_items()
        if not self.items:
            return
        self.l_run.setText("")
        self.main.export_queue([(list(self.items), es) for _n, es in picks])
        self.t_run.start()
        self._progress()

    def _progress(self):
        m, c = self.main, self.main._act("ex")
        left = len(m.__dict__.get("_ex_queue") or [])
        busy = bool(m.n_exporting or left or m.__dict__.get("_ex_measuring"))
        self.bar.setVisible(busy)
        self.b_stop.setVisible(busy)
        if busy:
            self.bar.setRange(0, max(1, c["total"]))
            self.bar.setValue(c["done"])
            self.l_run.setText(f"{m._ex_measuring} trước khi xuất…" if m.__dict__.get("_ex_measuring") else
                               f"Đang xuất {c['done']} / {c['total']}" + (f" · còn {left} preset nữa" if left else ""))
        elif self.t_run.isActive():
            self.t_run.stop()
            bad = [i for i in self.items if i.status == "error"]
            done = sum(i.status == "exported" for i in self.items)
            self.l_run.setText((f"Xong: {done} ảnh đã xuất" if done else "Chưa xuất ảnh nào") + (f", {len(bad)} ảnh lỗi ({bad[0].message})" if bad else "") + ".")


def _free(d):
    while d and not os.path.isdir(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    try:
        return shutil.disk_usage(d).free if d else None
    except OSError:
        return None


class ExportPage(QWidget):
    """Vỏ của tab: ExportTab chỉ được dựng khi mở lần đầu (app khởi động không chậm thêm)."""

    def __init__(self, main):
        super().__init__()
        self.main, self.tab = main, None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)

    def ensure(self):
        if self.tab is None:
            m = self.main
            self.tab = ExportTab(m)
            self.tab.attach(m.proxy, m.view.selectionModel())
            self.lay.addWidget(self.tab)
        return self.tab
