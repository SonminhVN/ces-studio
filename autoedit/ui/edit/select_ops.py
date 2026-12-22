"""Lệnh trong menu Chọn của tab Edit (mixin) và hai hộp thoại Color Range, Select and Mask; tô theo nội dung cho vùng chọn."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog,
                               QLabel, QVBoxLayout)

from autoedit.design import compose as cp
from autoedit.design import inpaint
from autoedit.ui.edit.paint import unpremul
from autoedit.ui.edit.controls import PS_CSS
from autoedit.ui.edit.qtdraw import rgba_to_qimage
from autoedit.ui.edit.param_form import ParamForm


def guided(I, p, r, eps=1e-4):
    """Guided filter (ảnh dẫn xám I, mask p, đều float 0..1): mép mask bám theo mép ảnh."""
    k = (2 * r + 1, 2 * r + 1)
    b = lambda x: cv2.blur(x, k, borderType=cv2.BORDER_REFLECT)
    mI, mp = b(I), b(p)
    a = (b(I * p) - mI * mp) / (b(I * I) - mI * mI + eps)
    return np.clip(b(a) * I + b(mp - a * mI), 0, 1)


def refine_mask(m, gray, v, s=1.0):
    """Chỉnh mép kiểu Select and Mask. m, gray float 0..1; v: radius, smooth, feather, contrast, shift; s: tỉ lệ xem trước."""
    m = m.astype(np.float32)
    r = v.get("radius", 0) * s
    if r >= 0.5:
        g = guided(gray, m, max(1, int(round(r))), 1e-4)
        band = cv2.GaussianBlur((cv2.dilate(m, np.ones((3, 3))) - cv2.erode(m, np.ones((3, 3)))), (0, 0), max(1.0, r))
        k = np.clip(band / max(1e-6, float(band.max())) * 3, 0, 1)
        m = m * (1 - k) + np.clip((g - 0.5) * 1.6 + 0.5, 0, 1) * k
    if v.get("smooth"):
        q = cv2.GaussianBlur(m, (0, 0), max(0.4, v["smooth"] * 0.12 * max(s, 0.25)))
        m = np.clip((q - 0.5) * (1 + v["smooth"] * 0.12) + 0.5, 0, 1)
    sh = v.get("shift", 0)
    if sh:
        n = max(1, int(round(abs(sh) / 100.0 * 14 * s)))
        K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1, 2 * n + 1))
        m = cv2.dilate(m, K) if sh > 0 else cv2.erode(m, K)
    if v.get("feather"):
        m = cv2.GaussianBlur(m, (0, 0), max(0.3, v["feather"] * s))
    c = v.get("contrast", 0)
    if c:
        m = np.clip((m - 0.5) / max(0.02, 1 - c / 100.0) + 0.5, 0, 1)
    return m


class _PreviewDialog(QDialog):
    """Khung chung: ảnh xem trước bên trái, tham số bên phải."""
    SIDE = 760

    def __init__(self, title, img, params, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("psRoot")
        self.setStyleSheet(PS_CSS)
        self.img = img                                  # uint8 RGB
        lay = QHBoxLayout(self)
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(420, 300)
        self.view.setFixedSize(img.shape[1], img.shape[0])
        self.view.mousePressEvent = self.picked
        lay.addWidget(self.view)
        self.side = QVBoxLayout()
        lay.addLayout(self.side)
        self.head = QFormLayout()
        self.side.addLayout(self.head)
        self.form = ParamForm("", params=params)
        self.form.setMinimumWidth(300)
        self.form.changed.connect(self.kick)
        self.side.addWidget(self.form)
        self.foot = QFormLayout()
        self.side.addLayout(self.foot)
        self.side.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.side.addWidget(bb)
        self.c_view = QComboBox()
        self.c_view.addItems(["Phủ đỏ", "Trên nền đen", "Trên nền trắng", "Đen trắng (mask)", "Ảnh gốc"])
        self.c_view.currentIndexChanged.connect(lambda *_: self.kick())
        self.head.addRow("Xem", self.c_view)
        self.t = QTimer(self)
        self.t.setSingleShot(True)
        self.t.setInterval(30)
        self.t.timeout.connect(self.refresh)

    def kick(self):
        self.t.start()

    def picked(self, e):
        pass

    def mask(self):
        raise NotImplementedError

    def refresh(self):
        m = np.clip(self.mask(), 0, 1)[..., None]
        x = self.img.astype(np.float32)
        k = self.c_view.currentIndex()
        if k == 0:
            y = x * (0.45 + 0.55 * m) + np.array([255, 30, 30], np.float32) * 0.55 * (1 - m)
        elif k == 1:
            y = x * m
        elif k == 2:
            y = x * m + 255 * (1 - m)
        elif k == 3:
            y = np.repeat(m * 255, 3, 2)
        else:
            y = x
        q = np.dstack([np.clip(y, 0, 255).astype(np.uint8), np.full(m.shape[:2], 255, np.uint8)])
        self.view.setPixmap(QPixmap.fromImage(rgba_to_qimage(q)))


class ColorRangeDialog(_PreviewDialog):
    RANGES = ["Màu lấy mẫu", "Reds", "Yellows", "Greens", "Cyans", "Blues", "Magentas", "Highlights", "Midtones", "Shadows",
              "Màu da (Skin Tones)"]

    def __init__(self, img, color, parent):
        super().__init__("Color Range", img, [("fuzz", "Fuzziness", 0, 200, 40), ("invert", "Đảo (Invert)", "bool", None, 0)], parent)
        self.colors, self.minus = [np.array(color, np.float32)], []
        self.c_range = QComboBox()
        self.c_range.addItems(self.RANGES)
        self.c_range.currentIndexChanged.connect(lambda *_: self.kick())
        self.head.insertRow(0, "Chọn", self.c_range)
        n = QLabel("Bấm vào ảnh để lấy màu · Shift+bấm: thêm màu · Alt+bấm: bớt màu")
        n.setWordWrap(True)
        n.setObjectName("dim")
        self.foot.addRow(n)
        self.view.setCursor(Qt.CrossCursor)
        self.kick()

    def picked(self, e):
        x, y = int(e.position().x()), int(e.position().y())
        h, w = self.img.shape[:2]
        if not (0 <= x < w and 0 <= y < h):
            return
        c = self.img[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3).mean(0).astype(np.float32)
        md = e.modifiers()
        if md & Qt.ShiftModifier:
            self.colors.append(c)
        elif md & Qt.AltModifier:
            self.minus.append(c)
        else:
            self.colors, self.minus = [c], []
        self.c_range.setCurrentIndex(0)
        self.kick()

    def spec(self):
        v = self.form.values()
        return {"range": self.c_range.currentIndex(), "colors": self.colors, "minus": self.minus, "fuzz": v["fuzz"], "invert": v["invert"]}

    def mask(self):
        return color_range(self.img, self.spec())


def color_range(img, sp):
    """Mask float theo dải màu (Color Range). img uint8 RGB."""
    x = img.astype(np.float32)
    k, fz = sp["range"], float(sp["fuzz"])
    if k == 0:
        lab = cv2.cvtColor(x / 255, cv2.COLOR_RGB2LAB)
        t = max(2.0, fz * 0.6)

        def near(cs):
            out = np.zeros(x.shape[:2], np.float32)
            for c in cs:
                l = cv2.cvtColor((c / 255).reshape(1, 1, 3).astype(np.float32), cv2.COLOR_RGB2LAB)
                out = np.maximum(out, np.clip(1.5 - np.sqrt((((lab - l) * [0.7, 1, 1]) ** 2).sum(-1)) / t, 0, 1).astype(np.float32))
            return out
        m = near(sp["colors"])
        if sp["minus"]:
            m = m * (1 - near(sp["minus"]))
    elif k in (7, 8, 9):
        L = (x @ np.array([0.299, 0.587, 0.114], np.float32)) / 255
        w = 0.05 + fz / 400.0
        m = np.clip((L - 0.72) / w + 0.5, 0, 1) if k == 7 else np.clip((0.28 - L) / w + 0.5, 0, 1) if k == 9 else \
            np.clip((L - 0.28) / w + 0.5, 0, 1) * np.clip((0.72 - L) / w + 0.5, 0, 1)
    elif k == 10:
        yc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb).astype(np.float32)
        d = np.sqrt(((yc[..., 1] - 152) / 14) ** 2 + ((yc[..., 2] - 108) / 13) ** 2)
        m = np.clip((1.2 + fz / 80.0 - d) * 1.5, 0, 1) * np.clip((yc[..., 0] - 35) / 25, 0, 1)
    else:
        hsv = cv2.cvtColor(x / 255, cv2.COLOR_RGB2HSV)
        h0 = (0, 60, 120, 180, 240, 300)[k - 1]
        d = np.abs((hsv[..., 0] - h0 + 180) % 360 - 180)
        m = np.clip((30 + fz * 0.12 - d) / 15 + 0.5, 0, 1) * np.clip(hsv[..., 1] * 3 - 0.2, 0, 1)
    return 1 - m if sp["invert"] else m


class SelectMaskDialog(_PreviewDialog):
    PARAMS = [("radius", "Radius – dò mép (px)", 0, 100, 3), ("smooth", "Smooth", 0, 100, 0), ("feather", "Feather (px)", 0, 100, 0),
              ("contrast", "Contrast (%)", 0, 95, 0), ("shift", "Shift Edge (%)", -100, 100, 0)]

    def __init__(self, img, sel, s, parent, output=0):
        super().__init__("Select and Mask", img, self.PARAMS, parent)
        self.sel, self.s = sel, s
        self.gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        self.c_out = QComboBox()
        self.c_out.addItems(["Vùng chọn", "Layer Mask", "Lớp mới có Layer Mask", "Lớp mới"])
        self.c_out.setCurrentIndex(output)
        self.foot.addRow("Xuất ra", self.c_out)
        self.k_dec = QCheckBox("Khử viền màu nền (Decontaminate)")
        self.k_dec.setToolTip("Chỉ áp dụng khi xuất ra Lớp mới")
        self.foot.addRow(self.k_dec)
        self.kick()

    def mask(self):
        return refine_mask(self.sel, self.gray, self.form.values(), self.s)


class SelectOpsMixin:
    """Color Range, Focus Area, Grow / Similar, Modify, Transform Selection, Quick Mask, lưu / nạp vùng chọn, Content-Aware Fill."""

    def _refine_edge(self, m, img):
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        q = guided(g, m.astype(np.float32) / 255, 3, 1e-3)
        return (np.clip((q - 0.5) * 2.2 + 0.5, 0, 1) * 255 + 0.5).astype(np.uint8)

    def _need_sel(self):
        if self.doc is None or self.sel is None:
            self.status("Cần có vùng chọn trước")
            return False
        return True

    def color_range(self):
        if not self._need_doc():
            return
        img, _s, _k = self.view_rgb(_PreviewDialog.SIDE)
        dlg = ColorRangeDialog(img, self.toolbar.swatch.fg, self)
        if dlg.exec():
            big, _s, _k = self.view_rgb(2400)
            m = color_range(big, dlg.spec())
            m = cv2.resize(m, (self.doc.w, self.doc.h), interpolation=cv2.INTER_LINEAR)
            if self.sel is not None:
                m = m * self._norm_sel()
            self.set_selection((m * 255 + 0.5).astype(np.uint8))

    def focus_area(self):
        """Chọn phần đang nét trong ảnh."""
        if not self._need_doc():
            return
        with self.busy():
            img, _s, _k = self.view_rgb(1200)
            g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
            hp = np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.6))
            e = cv2.GaussianBlur(hp, (0, 0), 7)
            t = max(float(np.quantile(e, 0.5)) * 1.8, float(e.max()) * 0.22)
            m = (e > t).astype(np.uint8)
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
            m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
            m = self._refine_edge(m * 255, img)
        if m.any():
            self.set_selection(self._to_doc_mask(m))
        else:
            self.status("Không thấy vùng nét rõ ràng")

    def grow(self, similar=False):
        """Grow: lan vùng chọn sang điểm liền kề cùng màu. Similar: mọi điểm cùng màu trong ảnh."""
        if not self._need_sel():
            return
        img, s, _k = self.view_rgb(1400)
        x = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.int16)
        m = cv2.resize(self.sel, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_AREA) > 127
        if not m.any():
            return
        c = x[m].astype(np.float32)
        c = c[np.linspace(0, len(c) - 1, min(len(c), 3000)).astype(int)]
        K = min(5, len(c))
        _e, lab, cen = cv2.kmeans(c, K, None, (3, 15, 1.0), 2, cv2.KMEANS_PP_CENTERS)
        t = max(4.0, self.opts.get("wand_tol", 32) * 0.55)
        near = np.min([np.abs(x - q).max(-1) for q in cen], 0) <= t
        near |= m
        if not similar:
            _n, L = cv2.connectedComponents(near.astype(np.uint8), connectivity=8)
            hit = np.unique(L[m])
            near = np.isin(L, hit[hit > 0])
        self.set_selection(np.maximum(self.sel, self._to_doc_mask(near.astype(np.uint8) * 255)))

    def modify_sel(self, what, r=None):
        """border / smooth / expand / contract / feather."""
        if not self._need_sel():
            return
        tl = {"border": ("Border", "Độ rộng (px):", 10), "smooth": ("Smooth", "Bán kính (px):", 8), "expand": ("Expand", "Số px:", 10),
              "contract": ("Contract", "Số px:", 10)}[what]
        if r is None:
            r, ok = QInputDialog.getInt(self, tl[0], tl[1], tl[2], 1, 500)
            if not ok:
                return
        s = self.sel
        if what == "smooth":
            g = cv2.GaussianBlur(s.astype(np.float32), (0, 0), max(0.5, r / 1.6))
            m = np.clip((g - 127.5) * 3 + 127.5, 0, 255)
        else:
            n = max(1, r // 2) if what == "border" else r
            K = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1, 2 * n + 1))
            pad = cv2.copyMakeBorder(s, 1, 1, 1, 1, cv2.BORDER_REPLICATE)
            m = cv2.dilate(s, K) if what != "contract" else cv2.erode(pad, K, borderType=cv2.BORDER_REPLICATE)[1:-1, 1:-1]
            if what == "border":
                m = cv2.GaussianBlur(cv2.subtract(m, cv2.erode(s, K)), (0, 0), max(0.6, r / 8))
        self.set_selection(m)

    # ------------------------------------------------------------ Transform Selection
    def transform_selection(self):
        if self._need_sel():
            if self.canvas.tf is not None:
                self.tf_commit()
            self.canvas.tf = SelSession(self)
            self.opts.show_tool("transform", "Transform Selection")
            self.tf_feedback(self.canvas.tf)
            self.canvas.update()

    # ------------------------------------------------------------ lưu / nạp
    def save_selection(self):
        if not self._need_sel():
            return
        n = 1
        while f"Vùng chọn {n}" in self.doc.alphas:
            n += 1
        name, ok = QInputDialog.getText(self, "Save Selection", "Tên:", text=f"Vùng chọn {n}")
        if ok and name.strip():
            self.doc.alphas[name.strip()] = self.sel.copy()
            self.commit("Lưu vùng chọn")

    def load_selection(self):
        if not self._need_doc():
            return
        if not self.doc.alphas:
            self.status("Chưa lưu vùng chọn nào (Chọn → Save Selection)")
            return
        name, ok = QInputDialog.getItem(self, "Load Selection", "Vùng chọn:", list(self.doc.alphas), 0, False)
        if ok:
            m = self.doc.alphas[name]
            if m.shape != (self.doc.h, self.doc.w):
                m = self._to_doc_mask(m)
            self.set_selection(m.copy())

    # ------------------------------------------------------------ Quick Mask
    def quick_mask(self):
        """Q: vẽ vùng chọn bằng cọ (đỏ = không chọn). Bấm Q lần nữa để đổi lại thành vùng chọn."""
        if not self._need_doc():
            return
        d = self.doc
        if self.qm is None:
            m = self.sel if self.sel is not None else np.full((d.h, d.w), 255, np.uint8)
            self.qm = cp.Layer("Quick Mask", "pixel")
            self.qm.mask = {"img": m.copy(), "x": 0, "y": 0, "default": 0, "enabled": True}
            self._qm_old = self.sel
            self.deselect()
            if self.canvas.tool not in ("brush", "eraser", "pencil", "gradient"):
                self.set_tool("brush")
            self.status("Quick Mask: tô đen để bỏ chọn, tô trắng để chọn (X đổi màu) — bấm Q để xong")
        else:
            m = (cp._mask_region(self.qm.mask, 1.0, 0, 0, d.w, d.h) * 255 + 0.5).astype(np.uint8)
            self.qm = None
            self.set_selection(None if m.min() == 255 and self._qm_old is None else m)
        self.canvas.request()
        self.refresh_panels()

    # ------------------------------------------------------------ Select and Mask
    def select_and_mask(self):
        if not self._need_doc():
            return
        L, d = self.active, self.doc
        from_mask = self.sel is None and L is not None and L.mask is not None
        if self.sel is not None:
            base = self._norm_sel()
        elif from_mask:
            base = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
        else:
            m = self._subject_in_doc()                  # chưa chọn gì: bắt đầu từ người trong ảnh
            if m is None:
                self.status("Hãy tạo vùng chọn trước rồi mở Select and Mask")
                return
            base = m.astype(np.float32) / 255
        img, s, _k = self.view_rgb(_PreviewDialog.SIDE)
        dlg = SelectMaskDialog(img, cv2.resize(base, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_AREA), s, self, int(from_mask))
        if not dlg.exec():
            return
        with self.busy():
            k = min(1.0, (16e6 / (d.w * d.h)) ** 0.5)
            r = cp.render(d, k, *self.sample_photo())
            g = cv2.cvtColor(r[..., :3], cv2.COLOR_RGB2GRAY)
            m = refine_mask(cv2.resize(base, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_AREA), g, dlg.form.values(), k)
            m = (cv2.resize(m, (d.w, d.h), interpolation=cv2.INTER_LINEAR) * 255 + 0.5).astype(np.uint8)
        out = dlg.c_out.currentIndex()
        if out == 0 or L is None:
            self.set_selection(m)
            return
        if out == 1:
            L.mask = cp._trim_mask({"img": m, "x": 0, "y": 0, "default": 0, "enabled": True})
            L.touch()
            self.deselect()
            self.commit("Select and Mask")
            return
        self.sel = m
        if out == 2 or L.kind == "photo":
            c = L.clone(new_id=True)
            c.name, c.effects, c.clip = L.name + " (tách)", [], False
            c.mask = cp._trim_mask({"img": m, "x": 0, "y": 0, "default": 0, "enabled": True})
            self._insert(c, above=L)
            self.commit("Select and Mask")
        else:
            self.layer_via_copy()
            if dlg.k_dec.isChecked():
                self._decontaminate(self.active)
        self.deselect()

    def _decontaminate(self, L):
        """Thay màu ở mép bán trong suốt bằng màu bên trong vật (bỏ viền ám màu nền)."""
        if L is None or L.src is None or L.kind != "pixel":
            return
        a = L.src[..., 3].astype(np.float32) / 255
        k = (cv2.erode(a, np.ones((3, 3))) > 0.97).astype(np.float32)
        c = L.src[..., :3].astype(np.float32)
        w = cv2.GaussianBlur(k, (0, 0), 4)
        fill = cv2.GaussianBlur(c * k[..., None], (0, 0), 4) / np.maximum(w, 1e-4)[..., None]
        t = ((1 - k) * np.clip(w * 20, 0, 1))[..., None]
        src = L.src.copy()
        src[..., :3] = np.clip(c + (fill - c) * t + 0.5, 0, 255).astype(np.uint8)
        L.src = src
        L.touch()
        self.commit("Decontaminate Colors")

    # ------------------------------------------------------------ tô theo nội dung
    def content_aware_fill(self, grow=2):
        """Lấp vùng chọn theo nội dung xung quanh, đặt lên lớp pixel đang chọn hoặc một lớp mới."""
        if not self._need_sel():
            return
        d = self.doc
        with self.busy():
            x0, y0, x1, y1 = self._sel_box()
            p = int(max(64, 1.2 * max(x1 - x0, y1 - y0)))
            X0, Y0, X1, Y1 = max(0, x0 - p), max(0, y0 - p), min(d.w, x1 + p), min(d.h, y1 + p)
            R = self.region(X0, Y0, X1, Y1)
            m = self._norm_sel()[Y0:Y1, X0:X1]
            hole = cv2.dilate((m > 0.05).astype(np.float32), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
            rgb = inpaint.fill(unpremul(R), hole, avoid=R[..., 3] < 0.5, reach=1.2, work=520)
            a = np.maximum(m, cv2.GaussianBlur(hole, (0, 0), 1.0) * (hole > 0))
            old, self.sel = self.sel, None
            self.put_region(rgb, a, X0, Y0, "Content-Aware Fill", "Content-Aware Fill")
            self.sel = old
            self.canvas.update()


class SelSession:
    """Transform Selection: cùng giao diện với TfSession nhưng biến đổi vùng chọn."""

    def __init__(self, m):
        self.m, self.snap, self.L = m, m.sel, None
        x0, y0, x1, y1 = m._sel_box()
        self.F0 = [x1 - x0, 0, x0, 0, y1 - y0, y0]
        self.A = [1, 0, 0, 0, 1, 0]
        self.old = m.last_sel

    def set(self, A):
        self.A = A
        d = self.m.doc
        self.m.sel = cv2.warpAffine(self.snap, np.array([A[0:3], A[3:6]], np.float64), (d.w, d.h), flags=cv2.INTER_LINEAR)
        self.m.sel_version += 1

    def frame(self):
        return cp.mat_mul(self.A, self.F0)

    def cancel(self):
        self.m.sel = self.snap
        self.m.sel_version += 1

    def changed(self):
        return False                                    # vùng chọn không ghi vào lịch sử


__all__ = ["SelectOpsMixin", "ColorRangeDialog", "SelectMaskDialog", "refine_mask", "color_range", "guided"]
