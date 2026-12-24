"""Hộp thoại: quản lý Preset màu (đo từ ảnh ưng ý, khoanh vùng) và Hiệu chỉnh màu theo máy."""
from __future__ import annotations

import html
import math
import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from autoedit import host
from autoedit.engine import colorprofile as cp
from autoedit.engine import core, raw
from autoedit.ui.common.widgets import rgb_to_qimage

KINDS = [("color", "Màu chuẩn", QColor(255, 214, 0)),
         ("neutral", "Trắng / xám", QColor(240, 240, 240)),
         ("skin", "Da người", QColor(255, 140, 60))]
KIND_NAME = {k: n for k, n, _ in KINDS}
KIND_COLOR = {k: c for k, _, c in KINDS}


def lch_color(L, C, h):
    lab = np.array([[[L, C * math.cos(math.radians(h)), C * math.sin(math.radians(h))]]], np.float32)
    r, g, b = (core.from_lab(lab)[0, 0] * 255).astype(int)
    return QColor(int(r), int(g), int(b))


def lab_color(L, a, b):
    rgb = (core.from_lab(np.array([[[L, a, b]]], np.float32))[0, 0] * 255).astype(int)
    return QColor(*[int(v) for v in rgb])


def swatch_icon(color, size=16):
    pm = QPixmap(size, size)
    pm.fill(color)
    return QIcon(pm)


def np_to_pixmap(rgb):
    return QPixmap.fromImage(rgb_to_qimage(rgb))


# ================================================================== bảng màu của preset

class PresetSwatches(QWidget):
    """Vẽ thông số đích của preset: 12 dải màu (độ rộng theo diện tích), trắng/xám, da, vùng khoanh."""

    def __init__(self):
        super().__init__()
        self.preset = None
        self.setMinimumHeight(150)

    def set_preset(self, p):
        self.preset = p
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(32, 32, 32))
        pr = self.preset
        if not pr:
            p.setPen(QColor(150, 150, 150))
            p.drawText(self.rect(), Qt.AlignCenter, "Chưa chọn preset")
            return
        w = self.width() - 16
        p.setPen(QColor(200, 200, 200))
        p.drawText(8, 16, "12 dải màu đích (cao = độ bão hoà, đậm = có nhiều trong ảnh mẫu)")
        bins = pr.get("hue_bins") or []
        bw = w / max(1, len(bins))
        for i, b in enumerate(bins):
            x = 8 + i * bw
            if b["frac"] <= 0:
                p.fillRect(QRectF(x + 2, 70, bw - 4, 4), QColor(70, 70, 70))
                continue
            c = lch_color(b["L"], b["C"], b["h"])
            hgt = min(52, 8 + b["C"] * 0.9)
            c.setAlpha(int(np.clip(80 + b["frac"] * 2500, 80, 255)))
            p.fillRect(QRectF(x + 2, 74 - hgt, bw - 4, hgt), c)
            p.setPen(QColor(170, 170, 170))
            p.drawText(QRectF(x, 76, bw, 14), Qt.AlignCenter, f"{b['frac'] * 100:.0f}%")
        for i, n in enumerate(cp.BIN_NAMES[:len(bins)]):
            p.setPen(QColor(130, 130, 130))
            f = p.font()
            f.setPointSizeF(host.pt(7))
            p.setFont(f)
            p.drawText(QRectF(8 + i * bw, 90, bw, 12), Qt.AlignCenter, n)
        f = p.font()
        f.setPointSizeF(host.pt(9))
        p.setFont(f)
        y = 112
        x = 8
        chips = []
        na = pr.get("neutral_ab") or [0, 0]
        chips.append(("Trắng/xám" + (" (khoanh)" if pr.get("neutral_from_region") else ""), lab_color(85, *na)))
        if pr.get("face_found_in_ref") and pr.get("face_ab"):
            chips.append(("Da", lab_color(pr.get("face_L") or 68, *pr["face_ab"])))
        for a in pr.get("anchors") or []:
            chips.append((a.get("label") or "Màu chuẩn", lch_color(a["L"], a["C"], a["h"])))
        for name, col in chips:
            p.fillRect(QRectF(x, y, 22, 22), col)
            p.setPen(QColor(90, 90, 90))
            p.drawRect(QRectF(x, y, 22, 22))
            p.setPen(QColor(210, 210, 210))
            tw = p.fontMetrics().horizontalAdvance(name)
            p.drawText(QPointF(x + 28, y + 15), name)
            x += 28 + tw + 16
            if x > self.width() - 80:
                x = 8
                y += 26


# ================================================================== khung khoanh vùng

class RegionCanvas(QWidget):
    changed = Signal()

    def __init__(self, pixmap):
        super().__init__()
        self.pm = pixmap
        self.regions: list[dict] = []
        self.kind = "color"
        self.drag = None
        self.selected = -1
        self.setMinimumSize(500, 350)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def img_rect(self):
        if self.pm.isNull():
            return QRectF()
        s = min(self.width() / self.pm.width(), self.height() / self.pm.height())
        w, h = self.pm.width() * s, self.pm.height() * s
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def to_norm(self, pt):
        r = self.img_rect()
        return (min(1, max(0, (pt.x() - r.x()) / r.width())), min(1, max(0, (pt.y() - r.y()) / r.height())))

    def box_rect(self, box):
        r = self.img_rect()
        return QRectF(r.x() + box[0] * r.width(), r.y() + box[1] * r.height(), box[2] * r.width(),
                      box[3] * r.height())

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(25, 25, 25))
        r = self.img_rect()
        p.drawPixmap(r.toRect(), self.pm)
        for i, reg in enumerate(self.regions):
            col = KIND_COLOR[reg["kind"]]
            rr = self.box_rect(reg["box"])
            p.setPen(QPen(col, 3 if i == self.selected else 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rr)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            txt = f"{i + 1}. {reg.get('label') or KIND_NAME[reg['kind']]}"
            tw = p.fontMetrics().horizontalAdvance(txt) + 8
            p.drawRect(QRectF(rr.x(), rr.y() - 17, tw, 17))
            p.setPen(col)
            p.drawText(QPointF(rr.x() + 4, rr.y() - 4), txt)
        if self.drag:
            a, b = self.drag
            p.setPen(QPen(KIND_COLOR[self.kind], 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(a, b).normalized())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag = [e.position(), e.position()]
        elif e.button() == Qt.RightButton:   # chuột phải: xoá vùng dưới con trỏ
            for i in range(len(self.regions) - 1, -1, -1):
                if self.box_rect(self.regions[i]["box"]).contains(e.position()):
                    self.regions.pop(i)
                    self.selected = -1
                    self.changed.emit()
                    self.update()
                    break

    def mouseMoveEvent(self, e):
        if self.drag:
            self.drag[1] = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if not self.drag:
            return
        a, b = self.drag
        self.drag = None
        (x0, y0), (x1, y1) = self.to_norm(a), self.to_norm(b)
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if (x1 - x0) * self.img_rect().width() > 6 and (y1 - y0) * self.img_rect().height() > 6:
            self.regions.append({"kind": self.kind, "box": [x0, y0, x1 - x0, y1 - y0], "label": ""})
            self.selected = len(self.regions) - 1
            self.changed.emit()
        self.update()


class PresetEditor(QDialog):
    """Tạo/sửa preset: hiện ảnh mẫu, khoanh vùng màu chuẩn / trắng-xám / da, đặt tên rồi đo & lưu."""

    def __init__(self, main, path, preset=None):
        super().__init__(main)
        self.main = main
        self.path = path
        self.setWindowTitle("Preset màu — đo từ ảnh ưng ý")
        self.resize(1300, 820)
        rgb, _, _ = core.load_image(path)
        self.small = core.resize_long(rgb, 1600)
        self.cam_name = (main.camera_of_path(path) or "")
        self.cam = main.cam_matrix_for(self.cam_name)
        self.lab = core.to_lab(cp.apply_matrix(self.small, self.cam) if self.cam is not None else self.small)

        lay = QHBoxLayout(self)
        sp = QSplitter()
        lay.addWidget(sp)
        self._ui_canvas(sp)
        self._ui_right(path, preset, sp)
        sp.setSizes([950, 350])
        if preset:
            self.canvas.regions = [dict(r) for r in preset.get("regions") or []]
        self.refresh_list()
        self.result_name = None

    def _ui_canvas(self, sp):
        """Bên trái: ảnh để khoanh vùng và loại vùng."""
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        kb = QHBoxLayout()
        kb.addWidget(QLabel("Kéo chuột để khoanh vùng:"))
        self.kgroup = QButtonGroup(self)
        for i, (k, name, col) in enumerate(KINDS):
            rb = QRadioButton(name)
            rb.setStyleSheet(f"color: {col.name()}")
            rb.setChecked(i == 0)
            rb.toggled.connect(lambda on, k=k: on and setattr(self.canvas, "kind", k))
            self.kgroup.addButton(rb)
            kb.addWidget(rb)
        kb.addStretch(1)
        kb.addWidget(QLabel("Chuột phải: xoá vùng"))
        ll.addLayout(kb)
        self.canvas = RegionCanvas(np_to_pixmap(self.small))
        self.canvas.changed.connect(self.refresh_list)
        ll.addWidget(self.canvas, 1)
        sp.addWidget(left)

    def _ui_right(self, path, preset, sp):
        """Bên phải: tên preset, danh sách vùng, hướng dẫn, nút lưu."""
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("<b>Tên preset</b>"))
        self.e_name = QLineEdit(preset["name"] if preset else os.path.splitext(os.path.basename(path))[0])
        rl.addWidget(self.e_name)
        rl.addWidget(QLabel("<b>Các vùng đã khoanh</b> (bấm đúp để đặt nhãn)"))
        self.lst = QListWidget()
        self.lst.itemDoubleClicked.connect(self.rename_region)
        self.lst.currentRowChanged.connect(self.on_sel)
        rl.addWidget(self.lst, 1)
        hb = QHBoxLayout()
        b_lab = QPushButton("Đặt nhãn")
        b_lab.clicked.connect(lambda: self.rename_region(self.lst.currentItem()))
        b_del = QPushButton("Xoá vùng")
        b_del.clicked.connect(self.delete_region)
        hb.addWidget(b_lab)
        hb.addWidget(b_del)
        rl.addLayout(hb)
        tip = QLabel(
            "<small><b>Không bắt buộc khoanh vùng</b>: app luôn tự đo toàn ảnh (điểm trắng, phân bố sáng, "
            "độ bão hoà, 12 dải màu, màu da nếu thấy mặt).<br><br>"
            "Khoanh thêm để chính xác hơn:<br>"
            "• <b>Màu chuẩn</b>: màu quan trọng phải giữ đúng (áo đấu, logo nhà tài trợ, sàn, tường...). "
            "Ảnh mới có màu gần giống sẽ được kéo về đúng màu này.<br>"
            "• <b>Trắng / xám</b>: vật thật sự trắng/xám (áo trắng, vạch sân, tường trắng) → làm điểm trắng.<br>"
            "• <b>Da người</b>: vùng da mặt/tay đẹp nhất → màu da đích.</small>")
        tip.setWordWrap(True)
        rl.addWidget(tip)
        self.k_cam = QCheckBox(f"Bù màu theo máy trước khi đo ({self.cam_name})")
        self.k_cam.setVisible(self.cam is not None)
        self.k_cam.setChecked(self.cam is not None)
        rl.addWidget(self.k_cam)
        bb = QHBoxLayout()
        b_save = QPushButton("💾 Đo && Lưu preset")
        b_save.setDefault(True)
        b_save.clicked.connect(self.save)
        b_cancel = QPushButton("Huỷ")
        b_cancel.clicked.connect(self.reject)
        bb.addWidget(b_save)
        bb.addWidget(b_cancel)
        rl.addLayout(bb)
        sp.addWidget(right)

    def refresh_list(self):
        self.lst.blockSignals(True)
        self.lst.clear()
        for i, r in enumerate(self.canvas.regions):
            st = cp.region_stats(self.lab, r["box"])
            if st:
                txt = f"{i + 1}. {KIND_NAME[r['kind']]}" + (f" — {r['label']}" if r.get("label") else "") + \
                      f"   L {st['L']:.0f} · độ màu {st['C']:.0f} · hue {st['h']:.0f}°"
                if r["kind"] == "neutral" and st["C"] > 10:
                    txt += "   ⚠ vùng này còn nhiều màu, có chắc là trắng/xám?"
                if r["kind"] == "skin" and not (15 <= st["h"] <= 95 and st["C"] >= 6):
                    txt += "   ⚠ màu này không giống màu da"
                if r["kind"] == "color" and st["C"] < 8:
                    txt += "   (gần như không màu → sẽ dùng làm trắng/xám)"
                it = QListWidgetItem(swatch_icon(lab_color(st["L"], st["a"], st["b"])), txt)
            else:
                it = QListWidgetItem(f"{i + 1}. (vùng quá nhỏ)")
            self.lst.addItem(it)
        self.lst.setCurrentRow(self.canvas.selected)
        self.lst.blockSignals(False)

    def on_sel(self, row):
        self.canvas.selected = row
        self.canvas.update()

    def rename_region(self, item):
        row = self.lst.row(item) if item else -1
        if row < 0:
            return
        r = self.canvas.regions[row]
        t, ok = QInputDialog.getText(self, "Nhãn vùng", "Tên vùng (vd: Áo đỏ đội nhà, Sàn gỗ, Logo...):",
                                     text=r.get("label", ""))
        if ok:
            r["label"] = t.strip()
            self.refresh_list()
            self.canvas.update()

    def delete_region(self):
        row = self.lst.currentRow()
        if 0 <= row < len(self.canvas.regions):
            self.canvas.regions.pop(row)
            self.canvas.selected = -1
            self.refresh_list()
            self.canvas.update()

    def save(self):
        name = self.e_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Preset", "Hãy đặt tên preset.")
            return
        d = self.main.preset_dir
        if os.path.exists(cp.preset_path(d, name)) and (self.main.editing_preset or "") != name:
            if QMessageBox.question(self, "Preset", f"Đã có preset '{name}'. Ghi đè?") != QMessageBox.Yes:
                return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            cam = self.cam if self.k_cam.isChecked() else None
            pr = cp.build_preset(self.path, self.main.cfg, self.canvas.regions, name=name, cam=cam)
            pr["camera"] = self.cam_name
            cp.save_preset(d, pr, self.small)
            old = self.main.editing_preset
            if old and cp.safe_name(old) != cp.safe_name(name) and os.path.exists(cp.preset_path(d, old)):
                cp.delete_preset(d, old)
        finally:
            QApplication.restoreOverrideCursor()
        self.result_name = name
        self.accept()


# ================================================================== quản lý preset

class PresetDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Preset màu")
        self.resize(980, 600)
        lay = QHBoxLayout(self)
        self.lst = QListWidget()
        self.lst.setViewMode(QListWidget.IconMode)
        self.lst.setIconSize(QSize(200, 134))
        self.lst.setResizeMode(QListWidget.Adjust)
        self.lst.setMovement(QListWidget.Static)
        self.lst.setSpacing(6)
        self.lst.setMinimumWidth(460)
        self.lst.currentItemChanged.connect(self.on_select)
        self.lst.itemDoubleClicked.connect(lambda _: self.use())
        lay.addWidget(self.lst, 1)
        right = QVBoxLayout()
        self.title = QLabel()
        self.title.setWordWrap(True)
        right.addWidget(self.title)
        self.sw = PresetSwatches()
        right.addWidget(self.sw)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.RichText)
        right.addWidget(self.detail)
        right.addStretch(1)
        for text, fn in (("➕ Tạo từ ảnh đang chọn", self.new_from_current), ("➕ Tạo từ file ảnh...", self.new_from_file),
                         ("✎ Sửa vùng đo / đo lại", self.edit), ("Đổi tên...", self.rename), ("🗑 Xoá", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            right.addWidget(b)
        self.b_use = QPushButton("✔ Dùng preset này cho Auto màu")
        self.b_use.clicked.connect(self.use)
        right.addWidget(self.b_use)
        b_ref = QPushButton("Dùng màu mặc định")
        b_ref.clicked.connect(lambda: (self.main.set_preset(""), self.reload()))
        right.addWidget(b_ref)
        b_close = QPushButton("Đóng")
        b_close.clicked.connect(self.accept)
        right.addWidget(b_close)
        rw = QWidget()
        rw.setLayout(right)
        rw.setFixedWidth(480)
        lay.addWidget(rw)
        self.reload()

    def reload(self, select=None):
        d = self.main.preset_dir
        active = self.main.cfg["app"].get("preset") or ""
        self.lst.clear()
        for n in cp.list_presets(d):
            thumb = os.path.splitext(cp.preset_path(d, n))[0] + ".jpg"
            icon = QIcon(QPixmap(thumb)) if os.path.exists(thumb) else QIcon()
            it = QListWidgetItem(icon, ("✔ " if n == active else "") + n)
            it.setData(Qt.UserRole, n)
            self.lst.addItem(it)
            if n == (select or active):
                self.lst.setCurrentItem(it)
        if self.lst.currentItem() is None and self.lst.count():
            self.lst.setCurrentRow(0)
        self.on_select()

    def name(self):
        it = self.lst.currentItem()
        return it.data(Qt.UserRole) if it else None

    def on_select(self, *a):
        n = self.name()
        pr = cp.load_preset(self.main.preset_dir, n) if n else None
        self.sw.set_preset(pr)
        if not pr:
            self.title.setText("<b>Chưa có preset nào.</b> Chọn một ảnh có màu ưng ý trong thư viện rồi bấm "
                               "“Tạo từ ảnh đang chọn”.")
            self.detail.setText("")
            return
        active = self.main.cfg["app"].get("preset") == n
        self.title.setText(f"<h3>{html.escape(n)}{' (đang dùng)' if active else ''}</h3>")
        L = pr.get("L_percentiles") or [0] * 101
        regs = pr.get("regions") or []
        cnt = {k: sum(1 for r in regs if r["kind"] == k) for k in KIND_NAME}
        lines = [
            f"Ảnh gốc: {html.escape(pr.get('source') or '?')}  ·  máy: {html.escape(pr.get('camera') or 'không rõ')}"
            f"  ·  tạo lúc {pr.get('created', '?')}",
            f"Độ sáng: vùng tối L{L[5]:.0f} · trung vị L{L[50]:.0f} · vùng sáng L{L[95]:.0f}",
            f"Độ bão hoà trung vị: {pr.get('chroma_median') or 0:.1f}",
            f"Mặt/da: {'L%.0f' % pr['face_L'] if pr.get('face_found_in_ref') else 'không có (dùng mặc định)'}",
            f"Vùng khoanh: {cnt['color']} màu chuẩn · {cnt['neutral']} trắng/xám · {cnt['skin']} da",
        ]
        self.detail.setText("<br>".join(lines))

    def _create(self, path, preset=None):
        self.main.editing_preset = preset["name"] if preset else None
        d = PresetEditor(self.main, path, preset)
        if d.exec() and d.result_name:
            self.main.log(f"Đã lưu preset màu: {d.result_name}")
            if preset is None and QMessageBox.question(
                    self, "Preset", f"Dùng preset '{d.result_name}' cho Auto màu ngay bây giờ?") == QMessageBox.Yes or preset is not None and self.main.cfg["app"].get("preset") in (preset["name"], d.result_name):
                self.main.set_preset(d.result_name)
            self.reload(d.result_name)
        self.main.editing_preset = None

    def new_from_current(self):
        it = self.main.current_item()
        if not it:
            QMessageBox.information(self, "Preset", "Chọn một ảnh trong thư viện trước.")
            return
        self._create(it.path)

    def new_from_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh có màu ưng ý", "", raw.file_filter())
        if p:
            self._create(p)

    def edit(self):
        n = self.name()
        pr = cp.load_preset(self.main.preset_dir, n) if n else None
        if not pr:
            return
        src = pr.get("source_path")
        if not src or not os.path.exists(src):
            QMessageBox.information(self, "Preset", "Không tìm thấy ảnh gốc của preset này nữa, hãy chọn lại ảnh.")
            src, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh gốc", "", raw.file_filter())
            if not src:
                return
        self._create(src, pr)

    def rename(self):
        n = self.name()
        if not n:
            return
        t, ok = QInputDialog.getText(self, "Đổi tên preset", "Tên mới:", text=n)
        t = t.strip()
        if ok and t and t != n:
            cp.rename_preset(self.main.preset_dir, n, t)
            if self.main.cfg["app"].get("preset") == n:
                self.main.set_preset(t)
            self.reload(t)

    def delete(self):
        n = self.name()
        if n and QMessageBox.question(self, "Xoá preset", f"Xoá preset '{n}'?") == QMessageBox.Yes:
            cp.delete_preset(self.main.preset_dir, n)
            if self.main.cfg["app"].get("preset") == n:
                self.main.set_preset("")
            self.reload()

    def use(self):
        n = self.name()
        if n:
            self.main.set_preset(n)
            self.reload(n)


# ================================================================== hiệu chỉnh theo máy

class CameraDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Hiệu chỉnh màu theo máy")
        self.resize(1000, 640)
        self.data = cp.load_cameras(main.preset_dir)
        self.fut = None
        lay = QVBoxLayout(self)
        intro = QLabel(
            "<b>Cách làm (một lần cho mỗi bộ máy):</b> cho tất cả máy chụp <b>cùng một cảnh, cùng lúc, cùng ánh sáng</b> "
            "(tốt nhất có bảng màu ColorChecker hoặc cảnh nhiều màu: áo đấu, banner, sàn). Copy vào thư mục Incoming, "
            "chọn các ảnh đó trong thư viện (mỗi máy 1–6 ảnh) rồi bấm <b>Hiệu chỉnh từ ảnh đang chọn</b>.<br>"
            "App tự căn khớp ảnh giữa các máy, so màu từng điểm và tính ma trận màu đưa mỗi máy về <b>máy chuẩn</b>. "
            "Ma trận không chứa cân bằng trắng (WB từng kiểu vẫn do Auto màu xử lý), chỉ bù “chất màu” của máy.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        hb = QHBoxLayout()
        hb.addWidget(QLabel("Máy chuẩn:"))
        self.c_ref = QComboBox()
        self.c_ref.setMinimumWidth(260)
        hb.addWidget(self.c_ref)
        self.k_on = QCheckBox("Bật bù màu theo máy")
        self.k_on.setChecked(bool(main.cfg.get("camera_calib", {}).get("enabled", True)))
        self.k_on.toggled.connect(self.on_enable)
        hb.addWidget(self.k_on)
        hb.addStretch(1)
        lay.addLayout(hb)
        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["Máy", "Ảnh trong thư mục", "Trạng thái", "Lệch màu ΔE (trước → sau)",
                                            "Cường độ", "Bật", "Ngày"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.verticalHeader().setVisible(False)
        lay.addWidget(self.tbl, 1)
        bh = QHBoxLayout()
        self.b_cal = QPushButton("📷 Hiệu chỉnh từ ảnh đang chọn")
        self.b_cal.clicked.connect(self.calibrate)
        b_del = QPushButton("Xoá hiệu chỉnh của máy đã chọn")
        b_del.clicked.connect(self.delete)
        b_close = QPushButton("Đóng")
        b_close.clicked.connect(self.accept)
        bh.addWidget(self.b_cal)
        bh.addWidget(b_del)
        bh.addStretch(1)
        bh.addWidget(b_close)
        lay.addLayout(bh)
        self.logw = QPlainTextEdit()
        self.logw.setReadOnly(True)
        self.logw.setMaximumHeight(140)
        lay.addWidget(self.logw)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.populate()
        self.c_ref.currentIndexChanged.connect(self.on_ref)

    def cameras_in_folder(self):
        cnt = {}
        for it in self.main.model.items:
            if it.camera:
                cnt[it.camera] = cnt.get(it.camera, 0) + 1
        return cnt

    def populate(self):
        """Điền bảng máy ảnh: máy có trong thư mục và máy đã hiệu chỉnh trước đây."""
        cnt = self.cameras_in_folder()
        names = sorted(set(cnt) | set(self.data["cameras"]) | ({self.data["reference"]} - {""}))
        self.c_ref.blockSignals(True)
        self.c_ref.clear()
        for n in names:
            self.c_ref.addItem(n)
        ref = self.data.get("reference") or (max(cnt, key=cnt.get) if cnt else "")
        if ref and self.c_ref.findText(ref) < 0:
            self.c_ref.addItem(ref)
        self.c_ref.setCurrentText(ref)
        self.c_ref.blockSignals(False)
        self.tbl.setRowCount(len(names))
        for r, n in enumerate(names):
            c = self.data["cameras"].get(n)
            self.tbl.setItem(r, 0, QTableWidgetItem(n))
            self.tbl.setItem(r, 1, QTableWidgetItem(str(cnt.get(n, 0))))
            if n == ref:
                st, de, date = "★ Máy chuẩn", "—", ""
            elif c:
                st = "Đã hiệu chỉnh (căn khớp)" if c["method"] == "align" else "Ước lượng (không căn khớp được)"
                de, date = f"{c['de_before']:.2f} → {c['de_after']:.2f}", c.get("date", "")
            else:
                st, de, date = "Chưa hiệu chỉnh", "", ""
            self.tbl.setItem(r, 2, QTableWidgetItem(st))
            self.tbl.setItem(r, 3, QTableWidgetItem(de))
            self.tbl.setItem(r, 6, QTableWidgetItem(date))
            if c and n != ref:
                sp = QDoubleSpinBox()
                sp.setRange(0, 150)
                sp.setSuffix(" %")
                sp.setDecimals(0)
                sp.setValue(float(c.get("strength", 1.0)) * 100)
                sp.valueChanged.connect(lambda v, n=n: self.set_field(n, "strength", v / 100))
                self.tbl.setCellWidget(r, 4, sp)
                k = QCheckBox()
                k.setChecked(bool(c.get("enabled", True)))
                k.toggled.connect(lambda on, n=n: self.set_field(n, "enabled", on))
                self.tbl.setCellWidget(r, 5, k)
            else:
                self.tbl.removeCellWidget(r, 4)
                self.tbl.removeCellWidget(r, 5)
                self.tbl.setItem(r, 4, QTableWidgetItem(""))
                self.tbl.setItem(r, 5, QTableWidgetItem(""))
        self.tbl.resizeColumnsToContents()
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)

    def save(self):
        cp.save_cameras(self.main.preset_dir, self.data)
        self.main.on_cameras_changed()

    def set_field(self, cam, key, val):
        if cam in self.data["cameras"]:
            self.data["cameras"][cam][key] = val
            self.save()

    def on_enable(self, on):
        self.main.cfg.setdefault("camera_calib", {})["enabled"] = on
        self.main.on_cameras_changed(save_cfg=True)

    def on_ref(self):
        new = self.c_ref.currentText()
        if new == self.data.get("reference"):
            return
        if self.data["cameras"] and QMessageBox.question(
                self, "Đổi máy chuẩn", "Các hiệu chỉnh hiện có được tính theo máy chuẩn cũ và sẽ bị xoá. Tiếp tục?") \
                != QMessageBox.Yes:
            self.c_ref.blockSignals(True)
            self.c_ref.setCurrentText(self.data.get("reference", ""))
            self.c_ref.blockSignals(False)
            return
        self.data = {"reference": new, "cameras": {}}
        self.save()
        self.populate()

    def delete(self):
        r = self.tbl.currentRow()
        if r < 0:
            return
        n = self.tbl.item(r, 0).text()
        if n in self.data["cameras"]:
            del self.data["cameras"][n]
            self.save()
            self.populate()

    def calibrate(self):
        items = self.main.selected_items()
        ref = self.c_ref.currentText()
        groups = {}
        for it in items:
            if it.camera:
                groups.setdefault(it.camera, []).append(it.path)
        if not ref:
            QMessageBox.warning(self, "Hiệu chỉnh", "Chưa chọn máy chuẩn.")
            return
        if ref not in groups or len(groups) < 2:
            QMessageBox.information(
                self, "Hiệu chỉnh",
                f"Cần chọn ảnh của máy chuẩn ({ref}) và ít nhất một máy khác.\n\nĐang chọn: " +
                (", ".join(f"{k} ({len(v)})" for k, v in groups.items()) or "không có ảnh nào có tên máy"))
            return
        self.data["reference"] = ref
        self.logw.appendPlainText(f"Đang hiệu chỉnh {len(groups) - 1} máy theo {ref}...")
        self.b_cal.setEnabled(False)
        self.fut = self.main.pool.submit(cp.calibrate_job, groups, ref)
        self.timer.start(300)

    def poll(self):
        if not self.fut or not self.fut.done():
            return
        self.timer.stop()
        self.b_cal.setEnabled(True)
        try:
            res = self.fut.result()
        except Exception as e:  # noqa: BLE001
            self.logw.appendPlainText(f"Lỗi: {type(e).__name__}: {e}")
            return
        finally:
            self.fut = None
        for line in res["log"]:
            self.logw.appendPlainText(line)
        self.data["cameras"].update(res["cameras"])
        self.save()
        self.populate()
        self.logw.appendPlainText(f"Xong ({res['t']}s): {len(res['cameras'])} máy được hiệu chỉnh.")
        self.main.log(f"Hiệu chỉnh màu theo máy: {len(res['cameras'])} máy")
