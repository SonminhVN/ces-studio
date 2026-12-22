"""Hộp Photo Merge (Image → Photo Merge: HDR Ctrl+H, Panorama Ctrl+M, HDR Panorama) — xem trước nhanh ở độ phân
giải thấp, chọn tuỳ chọn như LrC, bấm Merge để ghép bản gốc ở nền (thanh Activity góc trái)."""
from __future__ import annotations

import os

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout)

from autoedit.engine import merge
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.common.widgets import rgb_to_qimage

TITLES = {"hdr": "HDR Merge Preview", "pano": "Panorama Merge Preview", "hdrpano": "HDR Panorama Merge Preview"}
PREVIEW_SIDE = 900
DEGHOST = [("off", "Tắt"), ("low", "Nhẹ"), ("medium", "Vừa"), ("high", "Mạnh")]


def run(kind, paths, opts, side=None, progress=None):
    """Ghép (dùng cho cả xem trước và bản gốc). -> rgb float32."""
    if kind == "hdr":
        return merge.hdr(merge.load(paths, side), align=opts["align"], deghost=opts["deghost"], progress=progress)
    if kind == "pano":
        return merge.panorama(merge.load(paths, side), opts["projection"], opts["crop"], progress=progress)
    sets = merge.bracket_sets(paths, opts.get("per_set") or None)
    return merge.hdr_panorama(sets, side, opts["align"], opts["deghost"], opts["projection"], opts["crop"],
                              progress=progress)


def out_path(kind, paths):
    """Tên file kết quả cạnh ảnh đầu tiên: <tên>-HDR.jpg / -Pano.jpg / -HDR-Pano.jpg (không ghi đè file có sẵn)."""
    from autoedit.library import exporter
    stem = os.path.splitext(paths[0])[0]
    return exporter.unique_path(stem + {"hdr": "-HDR", "pano": "-Pano", "hdrpano": "-HDR-Pano"}[kind] + ".jpg")


class MergeDialog(QDialog):
    def __init__(self, kind, paths, parent=None):
        super().__init__(parent)
        self.kind, self.paths = kind, list(paths)
        self.setWindowTitle(TITLES[kind])
        self.resize(1000, 700)
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.sig = FnSignal()
        self.sig.done.connect(self._preview_done)
        self.gen = 0
        lay = QVBoxLayout(self)
        self.view = QLabel("Đang tạo bản xem trước...")
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(640, 420)
        self.view.setStyleSheet("background:#1e1e1e;color:#aaa;border:1px solid #333")
        lay.addWidget(self.view, 1)
        self.info = QLabel(f"{len(self.paths)} ảnh")
        self.info.setStyleSheet("color:#9a9a9a")
        lay.addWidget(self.info)
        f = QFormLayout()
        self.k_align = QCheckBox("Auto Align (căn ảnh tự động)")
        self.k_align.setChecked(True)
        self.c_ghost = QComboBox()
        for k, t in DEGHOST:
            self.c_ghost.addItem(t, k)
        self.c_ghost.setToolTip("Khử bóng ma: vật / người di chuyển giữa các tấm được lấy từ tấm phơi sáng giữa")
        self.c_proj = QComboBox()
        self.c_proj.addItem("Spherical — chiếu cầu (toàn cảnh, góc rộng)", "spherical")
        self.c_proj.addItem("Flat / Scan — phẳng (ảnh tài liệu, bảng, tường)", "flat")
        self.k_crop = QCheckBox("Auto Crop (cắt bỏ viền trống)")
        self.k_crop.setChecked(True)
        self.s_set = QSpinBox()
        self.s_set.setRange(0, 9)
        self.s_set.setSpecialValueText("Tự đoán (theo bù sáng EXIF)")
        self.s_set.setSuffix(" tấm / bộ")
        if kind in ("hdr", "hdrpano"):
            f.addRow("HDR:", self.k_align)
            f.addRow("Deghost Amount:", self.c_ghost)
        if kind in ("pano", "hdrpano"):
            f.addRow("Projection:", self.c_proj)
            f.addRow("", self.k_crop)
        if kind == "hdrpano":
            f.addRow("Bracket:", self.s_set)
        lay.addLayout(f)
        bh = QHBoxLayout()
        bh.addStretch(1)
        self.b_merge = QPushButton("Merge")
        self.b_merge.setDefault(True)
        self.b_merge.clicked.connect(self.accept)
        bc = QPushButton("Cancel")
        bc.clicked.connect(self.reject)
        bh.addWidget(self.b_merge)
        bh.addWidget(bc)
        lay.addLayout(bh)
        for w in (self.k_align, self.k_crop):
            w.toggled.connect(self._preview)
        for w in (self.c_ghost, self.c_proj):
            w.currentIndexChanged.connect(self._preview)
        self.s_set.valueChanged.connect(self._preview)
        self._preview()

    def options(self):
        return {"align": self.k_align.isChecked(), "deghost": self.c_ghost.currentData(),
                "projection": self.c_proj.currentData(), "crop": self.k_crop.isChecked(),
                "per_set": self.s_set.value()}

    def _preview(self, *_a):
        self.gen += 1
        self.view.setText("Đang tạo bản xem trước...")
        self.view.setPixmap(QPixmap())
        kind, paths, opts = self.kind, self.paths, self.options()
        self.pool.start(FnJob(self.gen, lambda: run(kind, paths, opts, PREVIEW_SIDE), self.sig))

    def _preview_done(self, gen, res, _tag):
        if gen != self.gen:
            return
        if isinstance(res, str):
            msg = res.splitlines()[0]
            self.view.setText("Không ghép được:\n" + msg.split(": ", 1)[-1])
            self.b_merge.setEnabled(False)
            return
        self.b_merge.setEnabled(True)
        pm = QPixmap.fromImage(rgb_to_qimage(res))
        self.view.setPixmap(pm.scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.info.setText(f"{len(self.paths)} ảnh → xem trước {res.shape[1]}×{res.shape[0]} (bản ghép thật dùng ảnh gốc)")
