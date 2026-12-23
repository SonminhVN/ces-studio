"""Cửa sổ xem ảnh lớn kiểu "Preview" của Photo Mechanic (mở bằng phím Space ở Culling).

Bố cục: thanh công cụ trên cùng · ảnh lớn ở giữa · filmstrip dưới đáy · cột panel bên phải
(Info, Lọc nhanh, Auto cho ảnh này, Crop, Zoom, Histogram). Mọi phím tắt lọc ảnh (T, X, 0-5, 6-9, C, E,
mũi tên...) hoạt động ngay trong cửa sổ này."""
from __future__ import annotations

import html
import os
from datetime import datetime

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QScrollArea,
                               QSplitter, QToolButton, QVBoxLayout, QWidget)

from autoedit.engine import develop as dv
from autoedit.engine import raw
from autoedit.library.catalog import COLORS, COLOR_NAMES
from autoedit.ui.develop.widgets import HistogramWidget
from autoedit.ui.culling.quick_develop import QuickDevelop
from autoedit.ui.common.icons import icon
from autoedit.ui.common.shell import PM_CSS, PMPanel
from autoedit.ui.common.widgets import film_strip

BIG_CSS = PM_CSS + """
#bigTools { background:#242424; border-bottom:1px solid #161616; }
#bigTools QToolButton { background:transparent; color:#d4d4d4; border:1px solid transparent; border-radius:6px;
    padding:3px 8px; font-size:12px; }
#bigTools QToolButton:hover { background:#393939; color:#ffffff; }
#bigTools QToolButton:checked { background:#393939; color:#ffffff; }
#bigInfo { color:#c8c8c8; font-size:11px; padding:4px; }
#cullBtn { min-width:26px; padding:3px 4px; }
"""

ZOOMS = [(0.0, "Vừa khung"), (0.25, "25%"), (0.5, "50%"), (1.0, "100%"), (2.0, "200%")]

_EXIF_CACHE: dict = {}


def exif_details(path):
    """Thông số chụp đọc từ EXIF (chỉ đọc phần đầu file, rất nhanh). Có cache."""
    if path in _EXIF_CACHE:
        return _EXIF_CACHE[path]
    d = {}
    try:
        with raw.header(path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(0x8769)
            d["make"] = str(ex.get(0x010F, "")).strip("\x00 ")
            d["model"] = str(ex.get(0x0110, "")).strip("\x00 ")
            d["software"] = str(ex.get(0x0131, "")).strip("\x00 ")

            def num(v):
                try:
                    return float(v)
                except (TypeError, ValueError, ZeroDivisionError):
                    return None
            et = num(sub.get(0x829A))
            if et:
                d["shutter"] = f"1/{round(1 / et)}" if et < 1 else f"{et:g}s"
            fn = num(sub.get(0x829D))
            if fn:
                d["aperture"] = f"f/{fn:g}"
            iso = sub.get(0x8827)
            if isinstance(iso, (tuple, list)):
                iso = iso[0] if iso else None
            if iso:
                d["iso"] = str(iso)
            eb = num(sub.get(0x9204))
            if eb is not None:
                d["ev"] = f"{eb:+.1f}"
            fl = num(sub.get(0x920A))
            if fl:
                d["focal"] = f"{fl:g} mm"
            lens = sub.get(0xA434)
            if lens:
                d["lens"] = str(lens).strip("\x00 ")
            prog = {0: "", 1: "Manual", 2: "Program", 3: "Ưu tiên khẩu (A)", 4: "Ưu tiên tốc (S)"}.get(sub.get(0x8822))
            if prog:
                d["program"] = prog
            sn = sub.get(0xA431)
            if sn:
                d["serial"] = str(sn).strip("\x00 ")
            flash = sub.get(0x9209)
            if flash is not None:
                d["flash"] = "có" if int(flash) & 1 else "không"
    except Exception:   # noqa: BLE001  (file hỏng / không có EXIF)
        pass
    if len(_EXIF_CACHE) > 4000:
        _EXIF_CACHE.clear()
    _EXIF_CACHE[path] = d
    return d


def pixmap_hist(pm, side=320):
    """Histogram RGB (3 x 64) từ pixmap đang hiển thị."""
    if pm is None or pm.isNull():
        return None
    img = pm.toImage().scaled(side, side, Qt.KeepAspectRatio, Qt.FastTransformation).convertToFormat(QImage.Format_RGB888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    a = np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)[:, :w * 3].reshape(h, w, 3)
    return np.stack([np.bincount(a[..., c].ravel() >> 2, minlength=64).astype(np.float32) for c in range(3)])


class _Tri(QComboBox):
    """Combo 3 trạng thái: theo chế độ (None) / Bật (True) / Tắt (False)."""

    def __init__(self):
        super().__init__()
        self.addItem("Theo chế độ", None)
        self.addItem("Bật", True)
        self.addItem("Tắt", False)

    def set_value(self, v, default_on):
        self.blockSignals(True)
        self.setItemText(0, f"Theo chế độ ({'bật' if default_on else 'tắt'})")
        self.setCurrentIndex({None: 0, True: 1, False: 2}[v if v in (True, False) else None])
        self.blockSignals(False)


class BigPreview(QWidget):
    def __init__(self, main):
        super().__init__(main, Qt.Window)
        self.main = main
        self.setObjectName("cullingPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(BIG_CSS)
        self.setWindowTitle("Preview")
        self.resize(1500, 950)
        self.crop_clip = None
        self._build()
        main._shortcuts(self)
        from autoedit.ui.common import smooth
        smooth.apply_all(self)

    # ------------------------------------------------------------ dựng giao diện
    def _tool(self, kind, text, tip, fn, checkable=False):
        b = QToolButton()
        b.setIcon(icon(kind, 16, "#c8c8c8"))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setCursor(Qt.PointingHandCursor)
        (b.toggled if checkable else b.clicked).connect(fn)
        self.tl.addWidget(b)
        return b

    def _build(self):
        m = self.main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("bigTools")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        self.tl = QHBoxLayout(bar)
        self.tl.setContentsMargins(6, 3, 6, 3)
        self.tl.setSpacing(2)
        self._tool("chev_l", "", "Ảnh trước (←)", lambda: m.move_current(-1))
        self._tool("chev_r", "", "Ảnh sau (→)", lambda: m.move_current(1))
        self.tl.addSpacing(10)
        self.t_tag = self._tool("flag", "Tag", "Tag / bỏ Tag (T)", lambda: m.toggle_tag_selected())
        self.t_rej = self._tool("reject", "Loại", "Loại / bỏ loại (X)", lambda: m.toggle_reject_selected())
        self.tl.addSpacing(10)
        self._tool("crop", "Crop", "Crop thủ công (C)", lambda: m.toggle_crop())
        self._tool("eye", "Bản chỉnh", "Xem bản đã chỉnh: auto + chỉnh tay + crop + logo (E)",
                   lambda: m.b_edit.toggle())
        self._tool("search", "Zoom 100%", "Zoom 100% kiểm tra nét (Z, hoặc nhấp đúp vào ảnh)",
                   lambda: m.toggle_zoom())
        self.tl.addSpacing(10)
        self._tool("export", "Xuất", "Xuất các ảnh đang chọn (Ctrl+E)",
                   lambda: m.export_items(m.selected_items(), force=True))
        self._tool("cloud_up", "FTP", "Upload FTP ảnh đang chọn (Ctrl+U)", lambda: m.upload_items(m.selected_items()))
        self.tl.addStretch(1)
        self.t_film = self._tool("film", "Filmstrip", "Ẩn/hiện filmstrip", lambda on: self.film_wrap.setVisible(on), True)
        self.t_panel = self._tool("side", "Panel", "Ẩn/hiện cột panel bên phải", lambda on: self.side.setVisible(on), True)
        self._tool("close", "Đóng (Space)", "Đóng cửa sổ xem lớn (Space / Esc)", self.close)
        lay.addWidget(bar)

        split = QSplitter(Qt.Horizontal)
        centre = QWidget()
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.holder = QVBoxLayout()
        self.holder.setContentsMargins(0, 0, 0, 0)
        cl.addLayout(self.holder, 1)
        # filmstrip
        self.film_wrap = QWidget()
        fl = QVBoxLayout(self.film_wrap)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.film, self.film_delegate = film_strip(m, size=110)
        self.film.setFixedHeight(172)
        self.film.setObjectName("pmGrid")
        self.film.setModel(m.proxy)
        self.film.setSelectionModel(m.view.selectionModel())
        self.film.setItemDelegate(self.film_delegate)
        fl.addWidget(self.film)
        cl.addWidget(self.film_wrap)
        split.addWidget(centre)

        # cột panel phải
        col = QWidget()
        col.setObjectName("pmChrome")
        col.setAttribute(Qt.WA_StyledBackground, True)
        vl = QVBoxLayout(col)
        vl.setContentsMargins(4, 4, 4, 4)
        vl.setSpacing(6)
        self.info = QLabel()
        self.info.setObjectName("bigInfo")
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info.setWordWrap(True)
        self.info.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        vl.addWidget(PMPanel("Info", self.info))
        vl.addWidget(PMPanel("Lọc nhanh", self._cull_panel()))
        vl.addWidget(PMPanel("Auto cho ảnh này", self._auto_panel()))
        self.quick_dev = QuickDevelop(m)
        vl.addWidget(PMPanel("Quick Develop", self.quick_dev))
        vl.addWidget(PMPanel("Crop", self._crop_panel()))
        vl.addWidget(PMPanel("Zoom", self._zoom_panel()))
        self.hist = HistogramWidget()
        vl.addWidget(PMPanel("Histogram", self.hist))
        vl.addStretch(1)
        self.side = QScrollArea()
        self.side.setWidgetResizable(True)
        self.side.setFrameShape(QFrame.NoFrame)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side.setWidget(col)
        self.side.setMinimumWidth(300)
        self.side.setMaximumWidth(420)
        split.addWidget(self.side)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([1150, 340])
        lay.addWidget(split, 1)
        self.t_film.setChecked(True)
        self.t_panel.setChecked(True)

    def _cull_panel(self):
        m = self.main
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(6, 6, 6, 6)
        g.setSpacing(3)
        self.b_tag = QPushButton(icon("flag_on", 16, "#d0d0d0"), "Tag  (T)")
        self.b_tag.setCheckable(True)
        self.b_tag.clicked.connect(lambda: (m.toggle_tag_selected(), self.refresh_state()))
        self.b_rej = QPushButton(icon("reject", 16, "#d0d0d0"), "Loại  (X)")
        self.b_rej.setCheckable(True)
        self.b_rej.clicked.connect(lambda: (m.toggle_reject_selected(), self.refresh_state()))
        g.addWidget(self.b_tag, 0, 0, 1, 3)
        g.addWidget(self.b_rej, 0, 3, 1, 3)
        self.stars = QButtonGroup(self)
        for i in range(6):
            b = QPushButton(f"{i}★" if i else "0")
            b.setObjectName("cullBtn")
            b.setCheckable(True)
            b.setToolTip(f"Phím {i}")
            b.clicked.connect(lambda _=False, i=i: (m.set_rating(i), self.refresh_state()))
            self.stars.addButton(b, i)
            g.addWidget(b, 1, i)
        self.colors = QButtonGroup(self)
        keys = {0: "`", 1: "6", 2: "7", 3: "8", 4: "9"}
        for k in range(len(COLORS)):
            b = QPushButton("" if k else "∅")
            b.setObjectName("cullBtn")
            b.setCheckable(True)
            b.setToolTip(COLOR_NAMES[k] + (f" (phím {keys[k]})" if k in keys else ""))
            if k:
                b.setStyleSheet(f"QPushButton{{background:{COLORS[k]};border:1px solid #777}}"
                                f"QPushButton:checked{{border:3px solid #f0f0f0}}")
            b.clicked.connect(lambda _=False, k=k: (m.set_color(k), self.refresh_state()))
            self.colors.addButton(b, k)
            g.addWidget(b, 2, k)
        self.k_adv = QCheckBox("Tự sang ảnh kế sau khi Tag / Loại / chấm sao")
        self.k_adv.setChecked(bool(m.cfg["app"].get("auto_advance")))
        self.k_adv.toggled.connect(m.set_auto_advance)
        g.addWidget(self.k_adv, 3, 0, 1, 6)
        hint = QLabel("Phím: T tag · X loại · 0–5 sao · 6–9 ` nhãn · ← → chuyển ảnh · Z zoom · C crop · E bản chỉnh")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#8a8a8a;font-size:10px")
        g.addWidget(hint, 4, 0, 1, 6)
        return w

    def _auto_panel(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(3)
        f = QFormLayout()
        f.setContentsMargins(0, 0, 0, 0)
        self.c_auto = _Tri()
        self.c_crop = _Tri()
        self.c_logo = _Tri()
        self.c_target = QComboBox()
        self.c_auto.currentIndexChanged.connect(lambda: self.set_override("auto", self.c_auto.currentData()))
        self.c_crop.currentIndexChanged.connect(lambda: self.set_override("auto_crop", self.c_crop.currentData()))
        self.c_logo.currentIndexChanged.connect(lambda: self.set_override("logo", self.c_logo.currentData()))
        self.c_target.currentIndexChanged.connect(lambda: self.set_override("preset", self.c_target.currentData()))
        f.addRow("Auto màu / sáng", self.c_auto)
        f.addRow("Đích màu", self.c_target)
        f.addRow("Auto crop", self.c_crop)
        f.addRow("Gắn logo", self.c_logo)
        v.addLayout(f)
        note = QLabel("Áp cho mọi ảnh đang chọn. Ưu tiên hơn chế độ chung, dùng cả khi xuất.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8a8a8a;font-size:10px")
        v.addWidget(note)
        v.addWidget(QLabel("Preset chỉnh tay (nhấp đúp để áp):"))
        self.l_dev = QListWidget()
        self.l_dev.setMaximumHeight(96)
        self.l_dev.itemDoubleClicked.connect(lambda it: self.apply_dev(it.text()))
        v.addWidget(self.l_dev)
        h = QHBoxLayout()
        b = QPushButton("Áp preset")
        b.clicked.connect(lambda: self.l_dev.currentItem() and self.apply_dev(self.l_dev.currentItem().text()))
        h.addWidget(b)
        b = QPushButton("Về theo chế độ")
        b.setToolTip("Bỏ mọi tuỳ chọn auto riêng của các ảnh đang chọn")
        b.clicked.connect(self.clear_overrides)
        h.addWidget(b)
        v.addLayout(h)
        h = QHBoxLayout()
        self.b_view = QPushButton(icon("eye", 16, "#d0d0d0"), "Xem bản chỉnh (E)")
        self.b_view.setCheckable(True)
        self.b_view.clicked.connect(lambda on: self.main.b_edit.setChecked(on))
        h.addWidget(self.b_view)
        b = QPushButton(icon("export", 16, "#d0d0d0"), "Xuất ảnh")
        b.clicked.connect(lambda: self.main.export_items(self.main.selected_items(), force=True))
        h.addWidget(b)
        v.addLayout(h)
        return w

    def _crop_panel(self):
        m = self.main
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(6, 6, 6, 6)
        g.setSpacing(3)
        self.b_crop = QPushButton(icon("crop", 16, "#d0d0d0"), "Crop (C)")
        self.b_crop.setCheckable(True)
        self.b_crop.clicked.connect(lambda: m.toggle_crop())
        self.c_aspect = QComboBox()
        for i in range(m.c_aspect.count()):
            self.c_aspect.addItem(m.c_aspect.itemText(i), m.c_aspect.itemData(i))
        self.c_aspect.setCurrentIndex(m.c_aspect.currentIndex())
        self.c_aspect.currentIndexChanged.connect(m.c_aspect.setCurrentIndex)
        m.c_aspect.currentIndexChanged.connect(self.c_aspect.setCurrentIndex)
        g.addWidget(self.b_crop, 0, 0)
        g.addWidget(self.c_aspect, 0, 1, 1, 2)
        for i, (t, fn) in enumerate((("Copy", self.copy_crop), ("Paste", self.paste_crop), ("Xoá", m.clear_crop))):
            b = QPushButton(t)
            b.clicked.connect(fn)
            g.addWidget(b, 1, i)
        self.b_suggest = QPushButton()
        self.b_suggest.clicked.connect(m.toggle_suggest_crop)
        g.addWidget(self.b_suggest, 2, 0, 1, 3)
        self.l_crop = QLabel("")
        self.l_crop.setStyleSheet("color:#9a9a9a;font-size:10px")
        g.addWidget(self.l_crop, 3, 0, 1, 3)
        return w

    def _zoom_panel(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 6, 6, 6)
        h.setSpacing(2)
        self.zooms = QButtonGroup(self)
        for i, (z, t) in enumerate(ZOOMS):
            b = QPushButton(t)
            b.setObjectName("cullBtn")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, z=z: self.main.preview.set_zoom(z))
            self.zooms.addButton(b, i)
            h.addWidget(b)
        return w

    # ------------------------------------------------------------ gắn / trả ô preview
    def attach(self):
        p = self.main.preview
        self.holder.addWidget(p, 1)
        p.zoomChanged.connect(self._on_zoom)
        self.refresh()
        p.setFocus()

    def detach(self):
        p = self.main.preview
        try:
            p.zoomChanged.disconnect(self._on_zoom)
        except (RuntimeError, TypeError):
            pass
        self.holder.removeWidget(p)
        return p

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and not self.main.preview.crop_mode:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        super().closeEvent(e)
        QTimer.singleShot(0, self.main.close_big_preview)

    # ------------------------------------------------------------ cập nhật
    def refresh(self):
        m = self.main
        it = m.current_item()
        n = m.proxy.rowCount()
        row = m.view.currentIndex().row() + 1
        if it:
            try:
                mb = os.path.getsize(it.path) // 1024
            except OSError:
                mb = 0
            self.setWindowTitle(f"Preview: {it.name}  ({it.width} x {it.height}, {mb}K)  ({row} / {n})")
            idx = m.view.currentIndex()
            if idx.isValid():
                self.film.scrollTo(idx, QAbstractItemView.PositionAtCenter)
        else:
            self.setWindowTitle("Preview")
        self.refresh_info()
        self.refresh_state()

    def refresh_info(self):
        m = self.main
        it = m.current_item()
        if not it:
            self.info.setText("")
            return
        e = exif_details(it.path)
        esc = html.escape
        t = datetime.fromtimestamp(it.capture) if it.capture else None
        rows = [("Ngày", t.strftime("%d/%m/%Y") if t else ""), ("Giờ", t.strftime("%H:%M:%S.%f")[:-4] if t else ""),
                ("Máy", it.camera or e.get("model", "")), ("Ống kính", e.get("lens", "")),
                ("Tiêu cự", e.get("focal", "")), ("ISO", e.get("iso", "")), ("Khẩu", e.get("aperture", "")),
                ("Tốc", e.get("shutter", "")), ("Bù sáng", e.get("ev", "")), ("Chế độ", e.get("program", "")),
                ("Flash", e.get("flash", "")), ("Serial", e.get("serial", "")), ("Firmware", e.get("software", "")),
                ("Cỡ", f"{it.width} x {it.height}")]
        a = it.analysis or {}
        if a:
            fs = a.get("face_sharp")
            rows += [("Chủ thể nét", f"{a['subj_sharp']:.0f}/100" if "subj_sharp" in a else "?"),
                     ("Mặt nét", f"{fs:.0f}/100" if fs is not None else ("mặt nhỏ" if a.get("has_face") else "không mặt")),
                     ("Số mặt", str(a.get("n_faces", 0))), ("Điểm", f"{it.score}")]
            if a.get("eyes_open") is not None:
                eo = a["eyes_open"]
                rows.append(("Mắt (AI)", f"mở {eo:.0f}/100" + (" · nhắm / lim dim" if eo < 15 else "")
                             + (" · đang biểu cảm" if a.get("emotion") else "")))
            if a.get("smile") is not None:
                rows.append(("Cười (AI)", f"{a['smile'] * 100:.0f}%"))
            if a.get("people"):
                rows.append(("Người", str(len(a["people"]))))
        if it.extra.get("group_n"):
            rows.append(("Nhóm lặp", f"{it.extra['group_n']} ảnh" + (" ★ giữ" if it.extra.get("group_best") else "")))
        txt = "<table cellspacing=0 cellpadding=1>" + "".join(
            f"<tr><td style='color:#8a8a8a'>{k}:&nbsp;</td><td>{esc(str(v))}</td></tr>" for k, v in rows if v) + "</table>"
        cap = m.iptc_of(it).get("caption")
        if cap:
            txt += f"<div style='color:#cfcfcf'><b>Caption:</b> {esc(cap)}</div>"
        if it.rejected:
            txt += (f"<div style='color:#ef6b6b'>LOẠI: "
                    f"{esc(it.cull_reason) if it.auto_reject else 'thủ công'}</div>")
        elif it.cull_ok is False:
            txt += f"<div style='color:#ffb74d'>Cảnh báo: {esc(it.cull_reason)}</div>"
        if it.export_path:
            txt += f"<div style='color:#81c784'>Đã xuất{' · FTP ' + it.ftp if it.ftp else ''}</div>"
        self.info.setText(txt)

    def refresh_state(self):
        m = self.main
        it = m.current_item()
        on = it is not None
        for wdg in (self.b_tag, self.b_rej, self.c_auto, self.c_crop, self.c_logo, self.c_target):
            wdg.setEnabled(on)
        if not it:
            return
        self.b_tag.setChecked(it.tag)
        self.b_rej.setChecked(it.rejected)
        self.t_tag.setText("Đã Tag" if it.tag else "Tag")
        self.t_tag.setIcon(icon("flag_on" if it.tag else "flag", 16, "#ffffff" if it.tag else "#c8c8c8"))
        self.t_rej.setText("Đã loại" if it.rejected else "Loại")
        self.t_rej.setIcon(icon("reject", 16, "#ff8a86" if it.rejected else "#c8c8c8"))
        b = self.stars.button(it.rating)
        if b:
            b.setChecked(True)
        b = self.colors.button(it.color)
        if b:
            b.setChecked(True)
        opts = m.effective()
        e = it.edit or {}
        self.c_auto.set_value(e.get("auto"), opts["color"])
        self.c_crop.set_value(e.get("auto_crop"), opts["crop"])
        self.c_logo.set_value(e.get("logo"), opts["logo"])
        self.c_target.blockSignals(True)
        self.c_target.clear()
        g = m.c_preset.currentText()
        self.c_target.addItem(f"Theo chung ({g})", None)
        for i in range(m.c_preset.count()):
            self.c_target.addItem(m.c_preset.itemText(i), m.c_preset.itemData(i) or "")
        cur = e.get("preset")
        self.c_target.setCurrentIndex(0 if cur is None else max(0, self.c_target.findData(cur)))
        self.c_target.blockSignals(False)
        self.l_dev.clear()
        try:
            d = m.develop_tab.dev_dir()
            for f in sorted(os.listdir(d)):
                if f.endswith(".json"):
                    self.l_dev.addItem(f[:-5])
        except OSError:
            pass
        self.b_view.setChecked(m.show_edited)
        self.b_crop.setChecked(m.preview.crop_mode)
        m.suggest_button(self.b_suggest, it, m.item_crop(it))
        c = it.crop
        self.l_crop.setText("Crop tay: " + (f"{c[2] * 100:.0f}% x {c[3] * 100:.0f}%" if c else "không") +
                            (" · auto crop bật" if m.item_crop_on(it) else ""))
        z = m.preview.zoom
        for i, (zz, _t) in enumerate(ZOOMS):
            if abs(zz - z) < 1e-3:
                self.zooms.button(i).setChecked(True)
        self.hist.set_hist(pixmap_hist(m.preview.pix), "bản đã chỉnh" if m.show_edited else "ảnh gốc")

    def _on_zoom(self, _z):
        self.refresh_state()

    # ------------------------------------------------------------ hành động
    def _items(self):
        m = self.main
        return m.selected_items() or ([m.current_item()] if m.current_item() else [])

    def set_override(self, key, value):
        items = self._items()
        for it in items:
            e = dict(it.edit or {})
            if value is None:
                e.pop(key, None)
            else:
                e[key] = value
            it.edit = dv.clean(e)
        if items:
            self.main.develop_tab.editChanged.emit(items)
            self.main.develop_tab.refresh()
            self.main.log(f"Auto riêng ({key} = {value}) cho {len(items)} ảnh")
        self.refresh_state()

    def clear_overrides(self):
        items = self._items()
        for it in items:
            it.edit = dv.clean({k: v for k, v in (it.edit or {}).items() if k not in dv.OVERRIDES})
        if items:
            self.main.develop_tab.editChanged.emit(items)
        self.refresh_state()

    def apply_dev(self, name):
        self.main.develop_tab.apply_dev_preset(name, self._items())
        self.refresh_state()

    def copy_crop(self):
        it = self.main.current_item()
        if it:
            self.crop_clip = list(it.crop) if it.crop else None
            self.main.log(f"Copy crop của {it.name}")

    def paste_crop(self):
        m = self.main
        items = self._items()
        for it in items:
            it.crop = list(self.crop_clip) if self.crop_clip else None
        m._touch(items)
        m.export_items([i for i in items if i.export_path])
        m.refresh_preview()
        m.log(f"Paste crop cho {len(items)} ảnh")
