"""In ảnh: chia trang (1 đến 30 ảnh mỗi trang), xem trước từng trang, in ra máy in hoặc lưu PDF."""
from __future__ import annotations

import math
import os
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPen, QPixmap, QTransform
from PySide6.QtPrintSupport import QPageSetupDialog, QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QMessageBox, QProgressDialog, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from autoedit.ui.common import theme

GRIDS = [(1, 1), (2, 1), (2, 2), (3, 2), (3, 3), (4, 3), (5, 4), (6, 5)]      # hàng x cột, theo trang đứng
DPI = 300
MM = 25.4


def make_printer(main):
    """Máy in dùng chung cho Page Setup và cửa sổ In, nhớ khổ giấy và hướng giấy."""
    pr = main.__dict__.get("printer")
    if pr is None:
        c = main.cfg.setdefault("print", {})
        pr = main.printer = QPrinter(QPrinter.HighResolution)
        pr.setPageSize(QPageSize(QPageSize.PageSizeId(int(c.get("paper", QPageSize.A4.value)))))
        pr.setPageOrientation(QPageLayout.Landscape if c.get("landscape") else QPageLayout.Portrait)
        pr.setFullPage(True)
    return pr


def save_page(main):
    lay = main.printer.pageLayout()
    pid = lay.pageSize().id()
    c = main.cfg.setdefault("print", {})
    c["landscape"] = lay.orientation() == QPageLayout.Landscape
    if pid != QPageSize.Custom:
        c["paper"] = pid.value
    main.save_cfg()


def page_setup(main, parent=None):
    """Khổ giấy, hướng giấy, máy in (Ctrl+Shift+P)."""
    d = QPageSetupDialog(make_printer(main), parent or main)
    d.setWindowTitle("Thiết lập trang in")
    if d.exec():
        main.printer.setFullPage(True)
        save_page(main)
        return True
    return False


def layout_page(w, h, rows, cols, margin, gap, cap):
    """Chia trang w x h (mm) -> [(ô ảnh, ô chữ)]. Trang nằm ngang thì đổi hàng với cột cho ô đỡ dẹt."""
    if w > h:
        rows, cols = cols, rows
    cw = (w - 2 * margin - (cols - 1) * gap) / cols
    ch = (h - 2 * margin - (rows - 1) * gap) / rows
    if cw < 5 or ch < 5 + cap:
        return []
    out = []
    for r in range(rows):
        for c in range(cols):
            x, y = margin + c * (cw + gap), margin + r * (ch + gap)
            out.append((QRectF(x, y, cw, ch - cap), QRectF(x, y + ch - cap, cw, cap)))
    return out


def turn(img, cell, rotate):
    """Xoay 90 độ khi ảnh và ô khác chiều."""
    if rotate and (img.width() - img.height()) * (cell.width() - cell.height()) < 0:
        return img.transformed(QTransform().rotate(90))
    return img


def draw_photo(p, img, cell, fill):
    """Vẽ ảnh vừa khít ô (fill: phủ kín, cắt phần thừa đều hai bên)."""
    kx, ky = cell.width() / img.width(), cell.height() / img.height()
    if fill:
        k = max(kx, ky)
        w, h = cell.width() / k, cell.height() / k
        p.drawImage(cell, img, QRectF((img.width() - w) / 2, (img.height() - h) / 2, w, h))
    else:
        k = min(kx, ky)
        w, h = img.width() * k, img.height() * k
        p.drawImage(QRectF(cell.x() + (cell.width() - w) / 2, cell.y() + (cell.height() - h) / 2, w, h), img, QRectF(img.rect()))


class _Page(QWidget):
    """Bản xem trước của một trang."""

    def __init__(self, dlg):
        super().__init__()
        self.d = dlg
        self.setMinimumSize(420, 460)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = self.d.paper()
        k = min((self.width() - 24) / w, (self.height() - 24) / h)
        ox, oy = (self.width() - w * k) / 2, (self.height() - h * k) / 2
        p.fillRect(QRectF(ox, oy, w * k, h * k), QColor("#ffffff"))
        p.setPen(QPen(QColor("#101010"), 1))
        p.drawRect(QRectF(ox, oy, w * k, h * k))
        self.d.draw_page(p, self.d.page, k, ox, oy, self.d.preview_of)
        if not self.d.cells():
            p.setPen(QColor("#b04040"))
            p.drawText(self.rect(), Qt.AlignCenter, "Lề hoặc khoảng cách quá lớn so với khổ giấy")


class PrintDialog(QDialog):
    def __init__(self, main, items):
        super().__init__(main)
        self.main, self.items, self.page = main, items, 0
        self.pr = make_printer(main)
        self.c = main.cfg["print"]
        self.small = {}                            # ảnh xem trước: đường dẫn -> QImage
        self.jobs = {}
        self.pool = ThreadPoolExecutor(2)
        self.setWindowTitle(f"In {len(items)} ảnh")
        theme.style_dialog(self)
        self.resize(900, 640)
        lay = QHBoxLayout(self)
        self._ui_page(lay)
        side = QWidget()
        side.setFixedWidth(330)
        right = QVBoxLayout(side)
        right.setContentsMargins(6, 0, 0, 0)
        self._ui_paper(right)
        self.k_fill = QCheckBox("Phủ kín ô, cắt phần thừa của ảnh")
        self.k_rot = QCheckBox("Xoay ảnh cho hợp chiều của ô")
        self.k_edit = QCheckBox("In bản đã chỉnh (màu, crop, logo)")
        for k in (self.k_fill, self.k_rot, self.k_edit):
            right.addWidget(k)
        right.addStretch(1)
        self._ui_buttons(right)
        lay.addWidget(side)
        if not QPrinterInfo.availablePrinterNames():
            self.b_ok.setEnabled(False)
            self.b_setup.setEnabled(False)
            self.b_ok.setToolTip("Máy này chưa cài máy in. Vẫn lưu thành PDF được.")
        self._fill()
        for w in (self.c_paper, self.c_dir, self.c_grid, self.c_text):
            w.currentIndexChanged.connect(self.changed)
        for w in (self.s_copy, self.s_margin, self.s_gap):
            w.valueChanged.connect(self.changed)
        for w in (self.k_fill, self.k_rot, self.k_edit):
            w.toggled.connect(self.changed)
        self.poll = QTimer(self)                   # nhận ảnh xem trước từ luồng nền
        self.poll.setInterval(60)
        self.poll.timeout.connect(self._poll)
        self.changed()

    def _ui_page(self, lay):
        """Trang giấy xem trước và nút lật trang."""
        left = QVBoxLayout()
        self.view = _Page(self)
        left.addWidget(self.view, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        self.b_prev, self.l_page, self.b_next = QPushButton("‹"), QLabel(""), QPushButton("›")
        for b, d in ((self.b_prev, -1), (self.b_next, 1)):
            b.setAutoDefault(False)
            b.setFixedWidth(34)
            b.clicked.connect(lambda _=False, d=d: self.go(d))
        self.l_page.setMinimumWidth(90)
        self.l_page.setAlignment(Qt.AlignCenter)
        for x in (self.b_prev, self.l_page, self.b_next):
            h.addWidget(x)
        h.addStretch(1)
        left.addLayout(h)
        lay.addLayout(left, 1)

    def _ui_paper(self, right):
        """Khổ giấy, hướng, bố cục, số bản, lề, chữ dưới ảnh."""
        f = QFormLayout()
        self.c_paper = QComboBox()
        for pid in (QPageSize.A4, QPageSize.A3, QPageSize.A5, QPageSize.Letter, QPageSize.Postcard, QPageSize.A6):
            self.c_paper.addItem(QPageSize.name(pid), pid)
        f.addRow("Khổ giấy:", self.c_paper)
        self.c_dir = QComboBox()
        self.c_dir.addItem("Đứng", False)
        self.c_dir.addItem("Ngang", True)
        f.addRow("Hướng giấy:", self.c_dir)
        self.c_grid = QComboBox()
        for r, c in GRIDS:
            self.c_grid.addItem(f"{r * c} ảnh mỗi trang" + (f"  ({r} × {c})" if r * c > 1 else ""), (r, c))
        f.addRow("Bố cục:", self.c_grid)
        self.s_copy = QSpinBox()
        self.s_copy.setRange(1, 99)
        f.addRow("Mỗi ảnh in:", self.s_copy)
        self.s_copy.setSuffix(" bản")
        self.s_margin, self.s_gap = QDoubleSpinBox(), QDoubleSpinBox()
        for s, t, top in ((self.s_margin, "Lề giấy:", 60), (self.s_gap, "Khoảng cách:", 40)):
            s.setRange(0, top)
            s.setDecimals(1)
            s.setSuffix(" mm")
            f.addRow(t, s)
        self.c_text = QComboBox()
        for k, t in (("", "Không ghi gì"), ("name", "Tên file"), ("caption", "Caption"), ("both", "Tên file và caption")):
            self.c_text.addItem(t, k)
        f.addRow("Chữ dưới ảnh:", self.c_text)
        right.addLayout(f)

    def _ui_buttons(self, right):
        """Dòng thông tin, thiết lập máy in, lưu PDF, in."""
        self.l_info = QLabel("")
        self.l_info.setWordWrap(True)
        self.l_info.setStyleSheet("color:#8a8a8a")
        right.addWidget(self.l_info)
        b = QPushButton("Thiết lập máy in...")
        b.setAutoDefault(False)
        b.clicked.connect(self._setup)
        right.addWidget(b)
        self.b_setup = b
        b = QPushButton("Lưu thành PDF...")
        b.setAutoDefault(False)
        b.clicked.connect(self.save_pdf)
        right.addWidget(b)
        h = QHBoxLayout()
        b = QPushButton("Đóng")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        h.addWidget(b)
        self.b_ok = QPushButton("In...")
        self.b_ok.setObjectName("primary")
        self.b_ok.setDefault(True)
        self.b_ok.clicked.connect(self.print_now)
        h.addWidget(self.b_ok)
        right.addLayout(h)

    def _fill(self):
        c = self.c
        self._paper_from_printer()
        self.c_grid.setCurrentIndex(max(0, next((i for i, g in enumerate(GRIDS) if list(g) == list(c.get("grid", (1, 1)))), 0)))
        self.s_copy.setValue(1)
        self.s_margin.setValue(float(c.get("margin", 10)))
        self.s_gap.setValue(float(c.get("gap", 5)))
        self.c_text.setCurrentIndex(max(0, self.c_text.findData(c.get("text", ""))))
        self.k_fill.setChecked(bool(c.get("fill", False)))
        self.k_rot.setChecked(bool(c.get("rotate", True)))
        self.k_edit.setChecked(bool(c.get("edited", True)))

    def _paper_from_printer(self):
        lay = self.pr.pageLayout()
        for w in (self.c_paper, self.c_dir):
            w.blockSignals(True)
        i = self.c_paper.findData(lay.pageSize().id())
        if i < 0:
            self.c_paper.addItem(lay.pageSize().name(), lay.pageSize().id())
            i = self.c_paper.count() - 1
        self.c_paper.setCurrentIndex(i)
        self.c_dir.setCurrentIndex(int(lay.orientation() == QPageLayout.Landscape))
        for w in (self.c_paper, self.c_dir):
            w.blockSignals(False)

    def _setup(self):
        if page_setup(self.main, self):
            self._paper_from_printer()
            self.changed()

    # ------------------------------------------------------------ bố cục
    def paper(self):
        """(rộng, cao) của tờ giấy, mm."""
        r = self.pr.pageLayout().fullRect(QPageLayout.Millimeter)
        return r.width(), r.height()

    def cells(self):
        cap = {"": 0, "both": 11}.get(self.c_text.currentData(), 6)
        return layout_page(*self.paper(), *self.c_grid.currentData(), self.s_margin.value(), self.s_gap.value(), cap)

    def order(self):
        return [i for i in self.items for _k in range(self.s_copy.value())]

    def pages(self):
        return max(1, math.ceil(len(self.order()) / max(1, len(self.cells()))))

    def on_page(self, n):
        cells = self.cells()
        return list(zip(self.order()[n * len(cells):(n + 1) * len(cells)], cells)) if cells else []

    def text_of(self, it):
        k, name = self.c_text.currentData(), os.path.basename(it.path)
        cap = self.main.iptc_of(it).get("caption", "") if k in ("caption", "both") else ""
        return {"name": name, "caption": cap, "both": name + ("\n" + cap if cap else "")}.get(k, "")

    def changed(self, *_a):
        pid = self.c_paper.currentData()
        if pid != self.pr.pageLayout().pageSize().id():
            self.pr.setPageSize(QPageSize(pid))
        self.pr.setPageOrientation(QPageLayout.Landscape if self.c_dir.currentData() else QPageLayout.Portrait)
        c = self.c
        if c.get("edited", True) != self.k_edit.isChecked():
            self.small.clear()
        c.update(grid=list(self.c_grid.currentData()), margin=self.s_margin.value(), gap=self.s_gap.value(), text=self.c_text.currentData(),
                 fill=self.k_fill.isChecked(), rotate=self.k_rot.isChecked(), edited=self.k_edit.isChecked())
        self.page = min(self.page, self.pages() - 1)
        self.go(0)

    def go(self, d):
        n = self.pages()
        self.page = max(0, min(n - 1, self.page + d))
        self.l_page.setText(f"Trang {self.page + 1} / {n}")
        self.b_prev.setEnabled(self.page > 0)
        self.b_next.setEnabled(self.page < n - 1)
        cells = self.cells()
        if cells:
            r = cells[0][0]
            self.l_info.setText(f"Mỗi ô {r.width() / 10:.1f} × {r.height() / 10:.1f} cm. Tổng cộng {n} trang.")
        for it, _c in self.on_page(self.page):
            self._load(it)
        self.view.update()

    # ------------------------------------------------------------ ảnh xem trước
    def _load(self, it):
        key = (it.path, self.k_edit.isChecked())
        if it.path not in self.small and key not in self.jobs:
            side = 1400 if len(self.cells()) <= 2 else 700
            self.jobs[key] = self.pool.submit(self.main.photo_fn(it, side, edited=key[1]))
            self.poll.start()

    def _poll(self):
        for key, f in list(self.jobs.items()):
            if f.done():
                del self.jobs[key]
                if key[1] == self.k_edit.isChecked():
                    self.small[key[0]] = QImage() if f.exception() else f.result()
                    self.view.update()
        if not self.jobs:
            self.poll.stop()

    def preview_of(self, it, _cell):
        im = self.small.get(it.path)
        if im is not None:
            return im
        pm = self.main.thumbs.cache.get(it.path)
        return pm.toImage() if isinstance(pm, QPixmap) and not pm.isNull() else None

    def draw_page(self, p, n, k, ox, oy, image):
        """Vẽ trang n lên p. k: số điểm vẽ cho 1 mm. image(ảnh, ô) -> QImage hoặc None."""
        def box(r):
            return QRectF(ox + r.x() * k, oy + r.y() * k, r.width() * k, r.height() * k)
        for it, (cell, cap) in self.on_page(n):
            im = image(it, cell)
            if im is not None and not im.isNull():
                draw_photo(p, turn(im, cell, self.k_rot.isChecked()), box(cell), self.k_fill.isChecked())
            else:
                p.fillRect(box(cell), QColor("#e4e4e4"))
            text = self.text_of(it) if cap.height() else ""
            if text:
                f = QFont(self.font())
                f.setPixelSize(max(1, round(3.2 * k)))
                p.setFont(f)
                p.setPen(QColor("#202020"))
                p.drawText(box(cap).adjusted(0, k, 0, 0), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, text)

    # ------------------------------------------------------------ in
    def print_now(self):
        d = QPrintDialog(self.pr, self)
        d.setWindowTitle("In ảnh")
        self.pr.setFromTo(1, self.pages())
        if d.exec():
            self.pr.setFullPage(True)
            first, last = (self.pr.fromPage(), self.pr.toPage()) if self.pr.printRange() == QPrinter.PageRange else (1, self.pages())
            self._paper_from_printer()
            self.go(0)
            if self.run(self.pr, max(1, first), min(self.pages(), last or self.pages())):
                self.main.log(f"Đã gửi {len(self.items)} ảnh tới máy in {self.pr.printerName()}")
                self.accept()

    def save_pdf(self):
        start = os.path.join(self.main.cfg["app"].get("save_dir") or self.main.default_export_dir(), "In anh.pdf")
        path, _f = QFileDialog.getSaveFileName(self, "Lưu thành PDF", start, "PDF (*.pdf)")
        if not path:
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        pr = QPrinter(QPrinter.HighResolution)
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(path if path.lower().endswith(".pdf") else path + ".pdf")
        pr.setResolution(DPI)
        w, h = self.paper()
        pr.setFullPage(True)
        pr.setPageSize(QPageSize(QSizeF(min(w, h), max(w, h)), QPageSize.Millimeter))
        pr.setPageOrientation(QPageLayout.Landscape if w > h else QPageLayout.Portrait)
        pr.setPageMargins(QMarginsF(0, 0, 0, 0))
        if self.run(pr, 1, self.pages()):
            self.main.log(f"Đã lưu trang in: {pr.outputFileName()}")
            self.accept()

    def run(self, pr, first, last):
        """Dựng ảnh nét ở luồng nền rồi vẽ lên trang. -> False nếu người dùng dừng hoặc máy in từ chối."""
        p = QPainter()
        if not p.begin(pr):
            QMessageBox.warning(self, "In ảnh", "Không bắt đầu in được. Hãy kiểm tra máy in, hoặc file PDF cũ đang mở ở chương trình khác.")
            return False
        k = pr.resolution() / MM
        todo = [x for n in range(first - 1, last) for x in self.on_page(n)]
        dlg = QProgressDialog("Đang dựng ảnh để in...", "Dừng", 0, len(todo), self)
        dlg.setWindowTitle("In ảnh")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)
        count, last_img = [0], [None, None]

        def big(it, cell):
            if last_img[0] is not it:              # in nhiều bản của một ảnh: chỉ dựng một lần
                side = int(max(cell.width(), cell.height()) / MM * min(DPI, pr.resolution()))
                f = self.pool.submit(self.main.photo_fn(it, side, edited=self.k_edit.isChecked()))
                while not f.done():
                    QApplication.processEvents()
                    time.sleep(.01)
                last_img[:] = it, (f.result() if not f.exception() else None)
                if f.exception():
                    self.main.log(f"LỖI in {os.path.basename(it.path)}: {f.exception()}")
            count[0] += 1
            dlg.setValue(count[0])
            return last_img[1]
        for n in range(first - 1, last):
            if n > first - 1:
                pr.newPage()
            self.draw_page(p, n, k, 0, 0, big)
            if dlg.wasCanceled():
                p.end()
                pr.abort()
                return False
        p.end()
        dlg.close()
        return True

    def done(self, r):
        self.poll.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
        save_page(self.main)
        super().done(r)
