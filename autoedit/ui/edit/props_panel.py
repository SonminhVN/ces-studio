"""Panel Properties (thông số lớp đang chọn) và History."""
from __future__ import annotations

import math

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont
from PySide6.QtWidgets import (QCheckBox, QFontComboBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from autoedit.design import filters as flt
from autoedit.ui.edit.controls import ColorButton, IconButton, IconGroup, PanelHead, spin
from autoedit.ui.edit.options_bar import TEXT_ALIGN
from autoedit.ui.edit.qtdraw import font_from_psd_name


class PropertiesPanel(QWidget):
    geom = Signal(dict)
    text = Signal(dict)
    shape = Signal(dict)
    fillColor = Signal(tuple)
    adjust = Signal(dict)              # thông số lớp chỉnh màu
    request = Signal(str)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(PanelHead("Properties"))
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.bl = QVBoxLayout(self.body)
        self.bl.setContentsMargins(8, 6, 8, 6)
        sa.setWidget(self.body)
        v.addWidget(sa, 1)
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._emit_text)
        self._build()

    def _build(self):
        bl = self.bl
        self.info = QLabel("Chưa chọn lớp")
        self.info.setWordWrap(True)
        self.info.setObjectName("dim")
        bl.addWidget(self.info)
        # lớp chỉnh màu
        self.g_adj = QGroupBox("Chỉnh màu")
        self.al = QVBoxLayout(self.g_adj)
        self.form = self.form_key = None
        row = QHBoxLayout()
        for txt, act, tip in (("↳ Chỉ lớp dưới", "clip", "Clipping mask: chỉ tác động lên lớp ngay bên dưới"),
                              ("Đặt lại", "adj_reset", "Về thông số mặc định")):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, a=act: self.request.emit(a))
            row.addWidget(b)
        self.al.addLayout(row)
        bl.addWidget(self.g_adj)
        # biến đổi
        self.g_tf = QGroupBox("Biến đổi")
        f = QGridLayout(self.g_tf)
        self.sx, self.sy = spin(-100000, 100000, 0, " px", 1, 1, 90), spin(-100000, 100000, 0, " px", 1, 1, 90)
        self.sw, self.sh = spin(0.1, 200000, 100, " px", 1, 1, 90), spin(0.1, 200000, 100, " px", 1, 1, 90)
        self.sa = spin(-360, 360, 0, "°", 1, 1, 90)
        self.k_ratio = QCheckBox("Giữ tỉ lệ")
        self.k_ratio.setChecked(True)
        for i, (lab, w) in enumerate((("X", self.sx), ("Y", self.sy), ("W", self.sw), ("H", self.sh), ("Xoay", self.sa))):
            f.addWidget(QLabel(lab), i // 2, (i % 2) * 2)
            f.addWidget(w, i // 2, (i % 2) * 2 + 1)
            w.valueChanged.connect(lambda _v, n=lab: self._geom(n))
        f.addWidget(self.k_ratio, 2, 2, 1, 2)
        bl.addWidget(self.g_tf)
        # chữ
        self.g_text = QGroupBox("Chữ")
        tl = QVBoxLayout(self.g_text)
        self.e_text = QPlainTextEdit()
        self.e_text.setFixedHeight(80)
        self.e_text.textChanged.connect(lambda: (not self._loading) and self.timer.start())
        tl.addWidget(self.e_text)
        r1 = QHBoxLayout()
        self.f_font = QFontComboBox()
        self.f_font.currentFontChanged.connect(lambda *_: self._emit_text())
        r1.addWidget(self.f_font, 1)
        tl.addLayout(r1)
        r2 = QHBoxLayout()
        self.t_size = spin(1, 4000, 72, " px", 1, 1, 80)
        self.t_size.valueChanged.connect(lambda *_: self._emit_text())
        self.t_color = ColorButton((0, 0, 0))
        self.t_color.changed.connect(lambda *_: self._emit_text())
        self.t_bold = IconButton("bold", "Đậm", size=16, check=True)
        self.t_italic = IconButton("italic", "Nghiêng", size=16, check=True)
        for b in (self.t_bold, self.t_italic):
            b.toggled.connect(lambda *_: self._emit_text())
        self.t_align = IconGroup(TEXT_ALIGN)
        self.t_align.currentIndexChanged.connect(lambda *_: self._emit_text())
        r2.addWidget(self.t_size)
        r2.addWidget(self.t_color)
        r2.addWidget(self.t_bold)
        r2.addWidget(self.t_italic)
        r2.addSpacing(6)
        r2.addWidget(self.t_align)
        r2.addStretch(1)
        tl.addLayout(r2)
        r3 = QHBoxLayout()
        self.t_track = spin(-500, 2000, 0, "", 10, 0, 60)
        self.t_track.setToolTip("Giãn chữ (tracking, 1/1000 em)")
        self.t_track.valueChanged.connect(lambda *_: self._emit_text())
        self.t_lead = spin(0, 4000, 0, " px", 1, 1, 76)
        self.t_lead.setSpecialValueText("Tự động")
        self.t_lead.setToolTip("Khoảng cách dòng (0 = tự động)")
        self.t_lead.valueChanged.connect(lambda *_: self._emit_text())
        for lab, w in (("Giãn chữ", self.t_track), ("Dòng", self.t_lead)):
            r3.addWidget(QLabel(lab))
            r3.addWidget(w)
        r3.addStretch(1)
        tl.addLayout(r3)
        self.t_note = QLabel("")
        self.t_note.setWordWrap(True)
        self.t_note.setStyleSheet("color:#e0a050;")
        tl.addWidget(self.t_note)
        bl.addWidget(self.g_text)
        # hình
        self.g_shape = QGroupBox("Hình")
        sl = QFormLayout(self.g_shape)
        self.s_fill = ColorButton((20, 115, 230))
        self.s_nofill = QCheckBox("Không tô")
        self.s_stroke = ColorButton((255, 255, 255))
        self.s_sw = spin(0, 500, 0, " px", 1, 1, 80)
        self.s_rad = spin(0, 5000, 20, " px", 1, 1, 80)
        self.s_sides = spin(3, 60, 5)
        for w in (self.s_fill, self.s_stroke):
            w.changed.connect(lambda *_: self._emit_shape())
        for w in (self.s_sw, self.s_rad, self.s_sides):
            w.valueChanged.connect(lambda *_: self._emit_shape())
        self.s_nofill.toggled.connect(lambda *_: self._emit_shape())
        rr = QHBoxLayout()
        rr.addWidget(self.s_fill)
        rr.addWidget(self.s_nofill)
        sl.addRow("Màu tô", rr)
        sl.addRow("Màu viền", self.s_stroke)
        sl.addRow("Độ dày viền", self.s_sw)
        sl.addRow("Bo góc", self.s_rad)
        sl.addRow("Số cạnh", self.s_sides)
        bl.addWidget(self.g_shape)
        # màu đặc
        self.g_fill = QGroupBox("Màu đặc")
        fl = QHBoxLayout(self.g_fill)
        self.f_color = ColorButton((128, 128, 128), (60, 22))
        self.f_color.changed.connect(lambda c: (not self._loading) and self.fillColor.emit(c))
        fl.addWidget(self.f_color)
        fl.addStretch(1)
        bl.addWidget(self.g_fill)
        # ảnh chính
        self.g_photo = QGroupBox("Ảnh (từ Develop)")
        pl = QVBoxLayout(self.g_photo)
        lab = QLabel("Lớp này luôn lấy ảnh đã chỉnh ở Develop (đổi màu ở Develop là ảnh ở đây đổi theo).")
        lab.setWordWrap(True)
        lab.setObjectName("dim")
        pl.addWidget(lab)
        row = QHBoxLayout()
        for txt, act in (("Phủ kín canvas", "photo_cover"), ("Vừa canvas", "photo_contain"), ("Về cỡ gốc", "photo_reset")):
            b = QPushButton(txt)
            b.clicked.connect(lambda _=False, a=act: self.request.emit(a))
            row.addWidget(b)
        pl.addLayout(row)
        bl.addWidget(self.g_photo)
        # mask
        self.g_mask = QGroupBox("Layer mask")
        ml = QHBoxLayout(self.g_mask)
        for txt, act in (("Đảo", "mask_invert"), ("Bật/tắt", "mask_toggle"), ("Áp dụng", "mask_apply"), ("Xoá", "mask_delete")):
            b = QPushButton(txt)
            b.clicked.connect(lambda _=False, a=act: self.request.emit(a))
            ml.addWidget(b)
        bl.addWidget(self.g_mask)
        bl.addStretch(1)
        self.show_layer(None, None)

    def show_layer(self, L, bounds, mask_mode=False):
        """Hiện đúng các nhóm hợp với lớp đang chọn (chỉ bật / tắt nhóm nào đổi, để panel không phải sắp xếp lại)."""
        self._loading = True
        self.layer = L
        k = L.kind if L is not None else None
        for g, on in ((self.g_adj, k == "adjust" and (L.adjust or {}).get("type") in flt.ADJUSTMENTS),
                      (self.g_tf, bounds and k not in ("fill", "adjust")), (self.g_text, k == "text" and L.text),
                      (self.g_shape, k == "shape" and L.shape), (self.g_fill, k == "fill"), (self.g_photo, k == "photo"),
                      (self.g_mask, L is not None and L.mask is not None)):
            if g.isHidden() == bool(on):
                g.setVisible(bool(on))
        if L is None:
            self.info.setText("Chưa chọn lớp")
            self._loading = False
            return
        kinds = {"pixel": "Lớp pixel", "text": "Lớp chữ", "shape": "Lớp hình", "fill": "Lớp màu đặc",
                 "photo": "Ảnh chính (Develop)", "group": "Nhóm", "adjust": "Lớp chỉnh màu"}
        txt = f"<b>{L.name}</b> — {kinds.get(L.kind, L.kind)}"
        if mask_mode:
            txt += " · <span style='color:#1473e6'>đang vẽ trên MASK</span>"
        if L.note:
            txt += f"<br><span style='color:#aaa'>{L.note}</span>"
        self.info.setText(txt)
        if not self.g_tf.isHidden():
            x0, y0, x1, y1 = bounds
            self.sx.setValue(x0)
            self.sy.setValue(y0)
            self.sw.setValue(max(0.1, x1 - x0))
            self.sh.setValue(max(0.1, y1 - y0))
            M = L.M if not L.is_group else [1, 0, 0, 0, 1, 0]
            self.sa.setValue(round(math.degrees(math.atan2(M[3], M[0])), 1))
            self.sa.setEnabled(not L.is_group)
        if not self.g_text.isHidden():
            t = L.text
            if self.e_text.toPlainText() != t.get("text", ""):
                self.e_text.setPlainText(t.get("text", ""))
            fam = t.get("family") or font_from_psd_name(t.get("font", ""))[0]
            self.f_font.setCurrentFont(QFont(fam))
            self.t_size.setValue(float(t.get("size", 72)))
            self.t_color.set_color(t.get("color", (0, 0, 0)))
            self.t_bold.setChecked(bool(t.get("bold")))
            self.t_italic.setChecked(bool(t.get("italic")))
            self.t_align.setCurrentIndex({"left": 0, "center": 1, "right": 2}.get(t.get("align", "left"), 0))
            self.t_track.setValue(int(t.get("tracking", 0) or 0))
            self.t_lead.setValue(float(t.get("leading") or 0))
            self.t_note.setText("Chữ từ PSD: đang hiển thị đúng pixel của Photoshop. Sửa nội dung sẽ dựng lại bằng "
                                "font có trên máy (nếu thiếu font gốc sẽ dùng font gần giống)." if t.get("psd") else "")
        if not self.g_shape.isHidden():
            s = L.shape
            self.s_nofill.setChecked(s.get("fill") is None)
            if s.get("fill") is not None:
                self.s_fill.set_color(s["fill"])
            if s.get("stroke") is not None:
                self.s_stroke.set_color(s["stroke"])
            self.s_sw.setValue(float(s.get("stroke_w", 0) or 0))
            self.s_rad.setValue(float(s.get("radius", 0) or 0))
            self.s_sides.setValue(int(s.get("sides", 5) or 5))
            self.s_sides.setEnabled(s.get("type") == "polygon")
            self.s_rad.setEnabled(s.get("type") == "round")
        if L.kind == "fill":
            self.f_color.set_color(L.fill_color or (128, 128, 128))
        if not self.g_adj.isHidden():
            self._show_adjust(L)
        self._loading = False

    def _show_adjust(self, L):
        from autoedit.ui.edit.param_form import ParamForm
        key, v = L.adjust["type"], dict(L.adjust.get("params") or {})
        self.g_adj.setTitle(flt.ADJUSTMENTS[key][0])
        if self.form_key != (key, L.id):
            if self.form is not None:
                self.al.removeWidget(self.form)
                self.form.hide()
                self.form.deleteLater()
            self.form, self.form_key = ParamForm(key, v, compact=True), (key, L.id)
            self.form.changed.connect(lambda: self._loading or self.adjust.emit(self.form.values()))
            self.al.insertWidget(0, self.form)
        elif self.form.values() != {**flt.defaults(key), **v}:
            self.form.set_values(v, reset=True)

    def focus_text(self):
        if self.g_text.isVisible():
            self.e_text.setFocus()
            self.e_text.selectAll()

    def _geom(self, which):
        if self._loading:
            return
        self.geom.emit({"x": self.sx.value(), "y": self.sy.value(), "w": self.sw.value(), "h": self.sh.value(),
                        "a": self.sa.value(), "which": which, "keep": self.k_ratio.isChecked()})

    def _emit_text(self):
        if self._loading:
            return
        self.timer.stop()
        self.text.emit({"text": self.e_text.toPlainText(), "family": self.f_font.currentFont().family(),
                        "size": self.t_size.value(), "color": self.t_color.color, "bold": self.t_bold.isChecked(),
                        "italic": self.t_italic.isChecked(),
                        "align": ("left", "center", "right")[self.t_align.currentIndex()],
                        "tracking": self.t_track.value(), "leading": self.t_lead.value() or None})

    def _emit_shape(self):
        if self._loading:
            return
        self.shape.emit({"fill": None if self.s_nofill.isChecked() else self.s_fill.color, "stroke": self.s_stroke.color,
                         "stroke_w": self.s_sw.value(), "radius": self.s_rad.value(), "sides": self.s_sides.value()})


class HistoryPanel(QWidget):
    """Các bước đã làm. Ô đầu dòng: chọn bước làm nguồn cho History Brush."""
    jump = Signal(int)
    source = Signal(int)
    snap = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(PanelHead("History", IconButton("camera", "Snapshot: chụp lại trạng thái hiện tại để quay về bất cứ lúc nào",
                                                    self.snap.emit, size=16, box=(28, 22))))
        self._rows = []
        self.list = QListWidget()
        self.list.itemClicked.connect(self._click)
        v.addWidget(self.list, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.list.currentItem() is not None:            # panel bị kéo thấp lại: bước hiện tại vẫn phải thấy được
            QTimer.singleShot(0, lambda: self.list.scrollToItem(self.list.currentItem()))

    def _click(self, it):
        x = self.list.viewport().mapFromGlobal(QCursor.pos()).x()
        (self.source if 0 <= x < 22 else self.jump).emit(self.list.row(it))

    def refresh(self, labels, idx, src=0):
        """Chỉ thêm / sửa / bớt những dòng thật sự đổi."""
        rows = [(("◉ " if i == src else "○ ") + t, i > idx) for i, t in enumerate(labels)]
        lst = self.list
        lst.blockSignals(True)
        while lst.count() > len(rows):
            lst.takeItem(lst.count() - 1)
        for i, (t, dim) in enumerate(rows):
            if i >= lst.count():
                lst.addItem(QListWidgetItem())
            elif self._rows[i] == (t, dim):
                continue
            it = lst.item(i)
            it.setText(t)
            it.setForeground(QColor("#777" if dim else "#d6d6d6"))
        self._rows = rows
        if 0 <= idx < lst.count() and lst.currentRow() != idx:
            lst.setCurrentRow(idx)
            lst.scrollToItem(lst.item(idx))
        lst.blockSignals(False)


__all__ = ["PropertiesPanel", "HistoryPanel"]
