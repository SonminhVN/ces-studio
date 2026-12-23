"""Hộp thoại Cài đặt, FTP và các tiện ích dựng form dùng chung."""
from __future__ import annotations

import json

from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from autoedit import LITE
from autoedit.engine import colorprofile as cp
from autoedit.library import ftpup

ASPECT_LABELS = [("original", "Theo ảnh gốc"), ("3:2", "3:2"), ("2:3", "2:3"), ("4:5", "4:5"), ("5:4", "5:4"),
                 ("1:1", "1:1"), ("16:9", "16:9"), ("4:3", "4:3"), ("3:4", "3:4"), ("free", "Tự do")]


def dspin(v, lo, hi, step, dec=1, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(dec)
    s.setValue(v)
    if suffix:
        s.setSuffix(suffix)
    return s


def _path_row(edit: QLineEdit, kind, parent):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(edit)
    b = QPushButton("...")
    b.setFixedWidth(32)

    def pick():
        if kind == "dir":
            p = QFileDialog.getExistingDirectory(parent, "Chọn thư mục", edit.text())
        else:
            p, _ = QFileDialog.getOpenFileName(parent, "Chọn file", edit.text(), kind)
        if p:
            edit.setText(p)
    b.clicked.connect(pick)
    h.addWidget(b)
    return w


class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt")
        self.cfg = json.loads(json.dumps(cfg))
        c = self.cfg
        tabs = QTabWidget()
        # --- chung
        g = QWidget()
        f = QFormLayout(g)
        self.e_out = QLineEdit(c["app"]["output"])
        f.addRow("Thư mục xuất", _path_row(self.e_out, "dir", self))
        self.e_ref = QLineEdit(c["app"]["ref"])
        if c["app"]["ref"]:                 # người dùng từng tự chọn ảnh mẫu riêng: cho xem và xoá. Cách mới: Preset màu
            f.addRow("Ảnh mẫu riêng", _path_row(self.e_ref, "Ảnh (*.jpg *.jpeg *.png)", self))
        self.e_logo = QLineEdit(c["logo"]["path"])
        f.addRow("Logo PNG", _path_row(self.e_logo, "PNG (*.png)", self))
        self.e_logo2 = QLineEdit(c["logo"].get("path_dark", ""))
        f.addRow("Logo bản tối (tuỳ chọn)", _path_row(self.e_logo2, "PNG (*.png)", self))
        self.c_pos = QComboBox()
        for v in ["top-center", "top-left", "top-right", "bottom-center", "bottom-left", "bottom-right", "center"]:
            self.c_pos.addItem(v)
        self.c_pos.setCurrentText(c["logo"]["position"])
        f.addRow("Vị trí logo", self.c_pos)
        self.s_lw = dspin(c["logo"]["width_ratio"] * 100, 2, 60, 1)
        f.addRow("Cỡ logo (% rộng ảnh)", self.s_lw)
        self.s_lm = dspin(c["logo"]["margin_ratio"] * 100, 0, 20, 0.5)
        f.addRow("Lề logo (%)", self.s_lm)
        self.s_q = QSpinBox()
        self.s_q.setRange(70, 100)
        from autoedit.library import exporter
        es = exporter.settings(c.get("export"), c["output"])        # cùng nguồn với tab Export
        self.s_q.setValue(max(70, int(es["quality"])))
        f.addRow("Chất lượng JPG", self.s_q)
        self.s_le = QSpinBox()
        self.s_le.setRange(0, 12000)
        self.s_le.setSingleStep(256)
        self.s_le.setValue(int(es["resize_w"]) if es["resize_on"] and es["resize_mode"] == "long" else 0)
        self.s_le.setSpecialValueText("Giữ nguyên")
        f.addRow("Cạnh dài tối đa (px)", self.s_le)
        self.s_wk = QSpinBox()
        self.s_wk.setRange(0, 64)
        self.s_wk.setValue(c["app"].get("workers", 0))
        self.s_wk.setSpecialValueText("Tự động")
        f.addRow("Số tiến trình xử lý", self.s_wk)
        from autoedit.engine import accel
        self.k_hover = QCheckBox("Rê chuột để yên trên công cụ: hiện thẻ mô tả")
        self.k_hover.setChecked(bool(c["app"].get("hover_help", True)))
        f.addRow("Hướng dẫn", self.k_hover)
        self.k_gpu = QCheckBox("Tăng tốc GPU (OpenCL)" + ("" if accel.available() else " — máy không có GPU OpenCL"))
        self.k_gpu.setToolTip("Dùng card đồ hoạ (NVIDIA / AMD / Intel, qua OpenCL) cho các phép lọc nặng khi dựng preview\n"
                              "và xuất ảnh. Khi bật, app tự đo so sánh CPU / GPU và chỉ dùng GPU nếu nhanh hơn.")
        self.k_gpu.setChecked(bool(c["app"].get("gpu", False)))
        self.k_gpu.setEnabled(accel.available() or self.k_gpu.isChecked())
        f.addRow("GPU", self.k_gpu)
        self.k_aigpu = QCheckBox("Smart Denoise chạy bằng card đồ hoạ")
        self.k_aigpu.setToolTip("Dùng DirectML (card NVIDIA / AMD / Intel trên Windows). App tự thử trước và chỉ dùng nếu nhanh hơn CPU.\n"
                                "Bỏ tick nếu driver gặp lỗi. Có tác dụng từ ảnh kế tiếp.")
        self.k_aigpu.setChecked(bool(c["app"].get("ai_gpu", True)))
        f.addRow("", self.k_aigpu)
        tabs.addTab(g, "Chung")
        # --- màu
        g = QWidget()
        f = QFormLayout(g)
        self.s_tone = dspin(c["tone_match"]["strength"] * 100, 0, 100, 5)
        f.addRow("Mức theo đích màu - độ sáng (%)", self.s_tone)
        self.s_wb = dspin(c["white_balance"]["strength"] * 100, 0, 100, 5)
        f.addRow("Mức khử ám màu (%)", self.s_wb)
        self.s_face = dspin(c["face"]["strength"] * 100, 0, 100, 5)
        f.addRow("Mức căn sáng mặt (%)", self.s_face)
        self.k_sat = QCheckBox("Đồng bộ độ bão hoà theo đích màu")
        self.k_sat.setChecked(c["saturation_match"]["enabled"])
        f.addRow(self.k_sat)
        hm = {**cp.HUE_DEFAULTS, **(c.get("hue_match") or {})}
        self.k_hue = QCheckBox("Khớp từng dải màu / màu da / vùng màu chuẩn theo preset")
        self.k_hue.setChecked(hm["enabled"])
        f.addRow(self.k_hue)
        self.s_hue = dspin(hm["strength"] * 100, 0, 100, 5)
        f.addRow("Mức khớp dải màu (%)", self.s_hue)
        self.s_skin = dspin(hm["skin_strength"] * 100, 0, 100, 5)
        f.addRow("Mức kéo màu da về đích (%)", self.s_skin)
        self.s_anchor = dspin(hm["anchor_strength"] * 100, 0, 100, 5)
        f.addRow("Mức kéo vùng màu chuẩn (%)", self.s_anchor)
        tabs.addTab(g, "Chỉnh màu")
        # --- crop & lọc
        g = QWidget()
        f = QFormLayout(g)
        self.c_asp = QComboBox()
        for k, v in ASPECT_LABELS[:-1]:
            self.c_asp.addItem(v, k)
        self.c_asp.setCurrentIndex(max(0, self.c_asp.findData(c["autocrop"]["aspect"])))
        f.addRow("Tỉ lệ auto crop", self.c_asp)
        self.s_area = dspin(c["autocrop"]["min_area"] * 100, 30, 100, 5)
        f.addRow("Giữ tối thiểu (% diện tích)", self.s_area)
        note = QLabel("<small>Các lựa chọn lọc ảnh (không có mặt, mặt mờ, chủ thể mờ, ảnh lặp) nằm trong menu "
                      "Tools → Lọc ảnh (hoặc nút Chạy lọc ở cột trái).</small>")
        note.setWordWrap(True)
        f.addRow(note)
        tabs.addTab(g, "Auto crop")

        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def result_config(self):
        c = self.cfg
        c["app"]["output"] = self.e_out.text().strip()
        c["app"]["ref"] = self.e_ref.text().strip()
        c["app"]["workers"] = self.s_wk.value()
        c["app"]["gpu"] = self.k_gpu.isChecked()
        c["app"]["ai_gpu"] = self.k_aigpu.isChecked()
        c["app"]["hover_help"] = self.k_hover.isChecked()
        c["logo"].update(path=self.e_logo.text().strip(), path_dark=self.e_logo2.text().strip(),
                         position=self.c_pos.currentText(), width_ratio=self.s_lw.value() / 100,
                         margin_ratio=self.s_lm.value() / 100)
        c["output"]["quality"] = self.s_q.value()
        c["output"]["max_long_edge"] = self.s_le.value()
        le = self.s_le.value()            # giữ tab Export (cfg["export"]) khớp với 2 ô này
        ex = c.setdefault("export", {})
        ex["quality"] = self.s_q.value()
        if le:
            ex.update(resize_on=True, resize_mode="long", resize_w=le, resize_h=le)
        elif ex.get("resize_mode", "long") == "long":
            ex["resize_on"] = False
        c["tone_match"]["strength"] = self.s_tone.value() / 100
        c["white_balance"]["strength"] = self.s_wb.value() / 100
        c["face"]["strength"] = self.s_face.value() / 100
        c["saturation_match"]["enabled"] = self.k_sat.isChecked()
        c["hue_match"] = {**cp.HUE_DEFAULTS, **(c.get("hue_match") or {}), "enabled": self.k_hue.isChecked(),
                          "strength": self.s_hue.value() / 100, "skin_strength": self.s_skin.value() / 100,
                          "anchor_strength": self.s_anchor.value() / 100}
        c["autocrop"]["aspect"] = self.c_asp.currentData()
        c["autocrop"]["min_area"] = self.s_area.value() / 100
        return c


class FtpDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt FTP")
        fc = cfg
        f = QFormLayout(self)
        self.host = QLineEdit(fc.get("host", ""))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(fc.get("port", 21) or 21))
        self.user = QLineEdit(fc.get("user", ""))
        self.pw = QLineEdit(fc.get("password", ""))
        self.pw.setEchoMode(QLineEdit.Password)
        self.rdir = QLineEdit(fc.get("remote_dir", "/"))
        self.tls = QCheckBox("Dùng FTPS (TLS)")
        self.tls.setChecked(bool(fc.get("tls")))
        self.pasv = QCheckBox("Chế độ Passive")
        self.pasv.setChecked(bool(fc.get("passive", True)))
        f.addRow("Máy chủ", self.host)
        f.addRow("Cổng", self.port)
        f.addRow("Tài khoản", self.user)
        f.addRow("Mật khẩu", self.pw)
        f.addRow("Thư mục trên server", self.rdir)
        f.addRow(self.tls)
        f.addRow(self.pasv)
        self.keep = QCheckBox("Nhớ mật khẩu trong USB")
        self.keep.setChecked(bool(fc.get("keep")))
        if LITE:
            f.addRow(self.keep)
        note = QLabel("Không tích: mật khẩu chỉ dùng tới khi thoát app. Tích: mật khẩu nằm dạng chữ thường trong config.json, ai cầm USB "
                      "cũng đọc được." if LITE else "Lưu ý: mật khẩu được lưu dạng chữ thường trong config.json trên máy này.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#999")
        f.addRow(note)
        self.status = QLabel("")
        bt = QPushButton("Kiểm tra kết nối")
        bt.clicked.connect(self.test)
        f.addRow(bt, self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def value(self):
        return {"host": self.host.text().strip(), "port": self.port.value(), "user": self.user.text(),
                "password": self.pw.text(), "remote_dir": self.rdir.text().strip() or "/",
                "tls": self.tls.isChecked(), "passive": self.pasv.isChecked(), "timeout": 30,
                **({"keep": self.keep.isChecked()} if LITE else {})}

    def test(self):
        self.status.setText("Đang kết nối...")
        QApplication.processEvents()
        try:
            pwd = ftpup.test_connection(self.value())
            self.status.setText(f"OK, thư mục: {pwd}")
            self.status.setStyleSheet("color:#81c784")
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Lỗi: {e}")
            self.status.setStyleSheet("color:#e57373")
