"""Chỉnh màu lớp, bộ lọc, Liquify và thao tác canvas của EditModule (mixin)."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtGui import QColor

from autoedit.design import compose as cp
from autoedit.design import filters as flt
from autoedit.design.filters import ADJUSTMENTS, _lum
from autoedit.ui.edit.canvas import apply
from autoedit.ui.edit.dialogs import ImageSizeDialog, TrimDialog, _Dialog
from autoedit.ui.edit.dialogs import CanvasSizeDialog
from autoedit.ui.edit.param_form import FilterDialog, ParamForm, histogram

PREVIEW_PIX = 1.4e6          # số điểm ảnh tối đa khi xem trước (OK mới tính đủ)
LOCAL = {k for g, ks in flt.FILTER_MENU if g in ("Noise", "Sharpen", "Other") for k in ks if k and k != "offset"} | {
    k for k in flt.ADJUST_LAYERS if k} | {"blur1", "blur2", "box", "blur", "lens_blur", "motion", "surface", "emboss", "find_edges",
                                          "oil", "camera_raw", "grain", "diffuse"}     # chỉ phụ thuộc vùng lân cận: xem trước theo vùng đang phóng to


class AdjustCanvasMixin:
    """Chỉnh màu / bộ lọc cho lớp, đổi cỡ / xoay / crop canvas."""

    # ============================================================ chỉnh màu / bộ lọc
    def _adjust_layer_for(self, key):
        """Đang chọn ảnh chính / nhóm / lớp màu: thay vì sửa pixel thì tạo lớp chỉnh màu. -> đã xử lý hay chưa."""
        if key in flt.ADJUST_LAYERS:
            self.new_adjust(key)
        elif key == "desat":
            self.new_adjust("hue_sat", {"m.saturation": -100})
        elif key.startswith("auto_"):
            img, _s, _k = self.view_rgb(900)
            self.new_adjust("levels", flt.auto_levels(img.astype(np.float32) / 255, np.ones(img.shape[:2], np.float32), key[5:]))
        else:
            return False
        self.status("Đã tạo lớp chỉnh màu phía trên, ảnh gốc giữ nguyên. Sửa lại ở panel Properties")
        return True

    def _filter_layer(self, key):
        """Lớp pixel để áp bộ lọc (hỏi rồi chuyển đổi nếu cần) hoặc None."""
        L = self.active
        title = ADJUSTMENTS[key][0]
        if L is None or not self._editable(L, "chỉnh"):
            return None
        if L.kind in ("photo", "group", "adjust", "fill") and self._adjust_layer_for(key):
            return None
        if L.kind == "photo":
            if not self.ask_yes(title, "Lớp ảnh chính luôn lấy từ Develop nên bộ lọc cần một bản pixel riêng.\n"
                                       "Tạo bản pixel của ảnh (lớp gốc được ẩn, không mất) rồi áp bộ lọc?"):
                return None
            self.rasterize(L, quiet=True)
            L = self.active
        elif L.kind in ("text", "shape", "fill"):
            if not self.ask_yes(title, f"Lớp “{L.name}” cần chuyển thành pixel. Tiếp tục?"):
                return None
            self.rasterize(L, quiet=True)
        if L.is_group or L.src is None:
            self.status("Chọn một lớp pixel (hoặc Ctrl+Alt+Shift+E để có lớp gộp rồi áp bộ lọc)")
            return None
        return L

    def adjust(self, key, values=None, gallery=None):
        """Chỉnh màu / bộ lọc `key` cho lớp hoặc mask đang chọn. values: áp luôn, không hiện hộp thoại."""
        if self.doc is None:
            return
        L = self.active
        mask_t = self.mask_mode and L is not None and L.mask is not None
        if not mask_t:
            L = self._filter_layer(key)
            if L is None:
                return
        d = self.doc
        o_src, o_M, o_mask = L.src, list(L.M), L.mask
        if mask_t:
            full = cp._mask_region(o_mask, 1.0, 0, 0, d.w, d.h)
            base, alpha = np.dstack([full] * 3), np.ones_like(full)
            sel = self.sel.astype(np.float32) / 255 if self.sel is not None else None
        else:
            base = alpha = None
            sel = self._sel_in(L)

        def split(src):
            f = src.astype(np.float32) / 255.0
            return f[..., :3], f[..., 3]

        def calc(k, rgb, a, v, s):
            r, na = flt.run(k, rgb, a, v)
            if s is not None:
                r = rgb * (1 - s[..., None]) + r * s[..., None]
                na = a * (1 - s) + na * s
            return r, na

        def restore():
            L.src, L.M, L.mask = o_src, list(o_M), o_mask
            L.touch()

        def full_put(k, v):
            restore()
            with self.busy():
                if mask_t:
                    r, _a = calc(k, base, alpha, v, sel)
                    self._put_mask(L, _lum(r))
                else:
                    r, a = calc(k, *split(o_src), v, sel)
                    self._set_src(L, (np.clip(np.dstack([r, a]), 0, 1) * 255 + 0.5).astype(np.uint8))
        title, _fn, params = ADJUSTMENTS[key]
        if values is None and not params and not gallery:
            values = {}
        if values is not None:
            full_put(key, values)
            self._last_filter = (key, values)
            self.commit(title)
            return
        small = {}

        def plan(k):
            """Ảnh thu nhỏ (hoặc vùng đang xem ở cỡ thật khi đang phóng to) để xem trước nhanh."""
            h, w = o_src.shape[:2]
            s = min(1.0, math.sqrt(PREVIEW_PIX / (h * w)))
            if s < 1 and k in LOCAL and self.canvas.zoom * math.hypot(o_M[0], o_M[3]) > 1.3 * s:
                x0, y0, x1, y1 = self.canvas._visible_doc(0.05)
                Mi = cp.mat_inv(o_M)
                P = [apply(Mi, x, y) for x in (x0, x1) for y in (y0, y1)]
                b = (max(0, int(min(q[0] for q in P)) - 40), max(0, int(min(q[1] for q in P)) - 40),
                     min(w, int(max(q[0] for q in P)) + 40), min(h, int(max(q[1] for q in P)) + 40))
                if b[2] > b[0] and b[3] > b[1] and (b[2] - b[0]) * (b[3] - b[1]) < 2.5e6:
                    return ("crop", b)
            return ("scale", s)

        def preview(v):
            k = dlg.key if dlg is not None else key
            if v is None:
                restore()
            elif mask_t:
                r, _a = calc(k, base, alpha, v, sel)
                L.mask = {**o_mask, "img": (np.clip(_lum(r), 0, 1) * 255 + 0.5).astype(np.uint8), "x": 0, "y": 0}
                L.touch()
            else:
                how, t = plan(k)
                if small.get("key") != (how, t):
                    small.clear()
                    small["key"] = (how, t)
                    if how == "crop":
                        c = (slice(t[1], t[3]), slice(t[0], t[2]))
                        small["base"], small["sel"] = split(o_src[c]), None if sel is None else sel[c]
                    elif t < 1:
                        h, w = o_src.shape[:2]
                        size = (max(1, int(w * t)), max(1, int(h * t)))
                        pm = cv2.resize(cv2.cvtColor(o_src, cv2.COLOR_RGBA2mRGBA), size, interpolation=cv2.INTER_AREA)
                        small["base"] = split(cv2.cvtColor(pm, cv2.COLOR_mRGBA2RGBA))
                        small["sel"] = None if sel is None else cv2.resize(sel, size, interpolation=cv2.INTER_AREA)
                        small["k"] = (w / size[0], h / size[1])
                    else:
                        small["base"], small["sel"], small["k"] = split(o_src), sel, (1.0, 1.0)
                r, a = calc(k, *small["base"], v if how == "crop" else flt.scale_params(k, v, t), small["sel"])
                u8 = (np.clip(np.dstack([r, a]), 0, 1) * 255 + 0.5).astype(np.uint8)
                if how == "crop":
                    L.src = o_src.copy()
                    L.src[t[1]:t[3], t[0]:t[2]] = u8
                    L.M = list(o_M)
                else:
                    kx, ky = small["k"]
                    L.src, L.M = u8, [o_M[0] * kx, o_M[1] * ky, o_M[2], o_M[3] * kx, o_M[4] * ky, o_M[5]]
                L.touch()
            self.canvas.request()
        dlg = None
        hist = None
        if not mask_t and key in ("levels", "curves"):
            q = o_src[::max(1, o_src.shape[0] // 500), ::max(1, o_src.shape[1] // 500)]
            hist = histogram(*split(q))
        dlg = FilterDialog(title, key, preview, self, self._last_values.get(key) if gallery is None and key not in flt.ADJUST_LAYERS else None,
                           hist, gallery)
        if dlg.exec():
            k, v = dlg.key, dlg.values()
            full_put(k, v)
            if k not in flt.ADJUST_LAYERS:
                self._last_filter, self._last_values[k] = (k, v), v
            self.commit(ADJUSTMENTS[k][0])
        else:
            restore()
            self.canvas.request()

    def last_filter(self):
        """Ctrl+Alt+F: áp lại bộ lọc vừa dùng với đúng thông số đó."""
        if self._last_filter is None:
            self.status("Chưa dùng bộ lọc nào")
            return
        self.adjust(*self._last_filter)

    def filter_gallery(self):
        ks = [k for g, q in flt.FILTER_MENU if g == "Filter Gallery" for k in q if k]
        self.adjust(ks[0], gallery=ks)

    def fade(self):
        """Fade: giảm bớt / đổi chế độ hoà trộn của thao tác pixel vừa làm."""
        L = self.active
        B = self.history[self.hidx - 1][1].find(L.id) if L is not None and self.hidx > 0 else None
        if B is None or L.src is None or B.src is None or B.src is L.src or B.src.shape != L.src.shape or list(B.M) != list(L.M):
            self.status("Fade dùng ngay sau một bộ lọc / nét vẽ trên lớp pixel")
            return
        new, old = L.src, B.src
        ks = [b for b in cp.BLENDS if b and b != "dissolve"]
        dlg = _Dialog("Fade " + self.history[self.hidx][0], self)
        form = ParamForm("", params=[("op", "Opacity (%)", 0, 100, 100), ("mode", "Chế độ", "choice", [cp.BLEND_LABELS[b] for b in ks], 0)])
        dlg.f.addRow(form)

        def put():
            v = form.values()
            f, g = old.astype(np.float32) / 255, new.astype(np.float32) / 255
            m = ks[int(v["mode"])]
            c = g[..., :3] if m == "normal" else np.clip(cp.blend_fn(m, f[..., :3], g[..., :3]), 0, 1)
            k = v["op"] / 100.0
            L.src = (np.dstack([f[..., :3] * (1 - k) + c * k, f[..., 3] * (1 - k) + g[..., 3] * k]) * 255 + 0.5).astype(np.uint8)
            L.touch()
            self.canvas.request()
        form.changed.connect(put)
        dlg.buttons()
        if dlg.exec():
            put()
            self.commit("Fade")
        else:
            L.src = new
            L.touch()
            self.canvas.request()

    def liquify(self):
        """Liquify: đẩy, phồng, co, xoáy pixel của lớp đang chọn."""
        from autoedit.ui.edit.liquify import LiquifyDialog
        L = self.active
        if L is None or not self._editable(L, "Liquify"):
            return
        if L.kind == "photo":
            if not self.ask_yes("Liquify", "Lớp ảnh chính luôn lấy từ Develop nên cần một bản pixel riêng.\nTạo bản pixel để Liquify?"):
                return
            self.rasterize(L, quiet=True)
            L = self.active
        elif L.kind in ("text", "shape"):
            if not self.ask_yes("Liquify", f"Lớp “{L.name}” cần chuyển thành pixel. Tiếp tục?"):
                return
            self.rasterize(L, quiet=True)
        if L.src is None or L.kind != "pixel":
            self.status("Chọn một lớp pixel để Liquify")
            return
        dlg = LiquifyDialog(L.src, self)
        if dlg.exec() and dlg.changed():
            with self.busy():
                self._set_src(L, dlg.result_rgba())
            self.commit("Liquify")

    # ============================================================ canvas
    def _doc_transform(self, A, nw, nh, label):
        d = self.doc
        for L in d.layers:
            cp.transform_layer(L, A, d.photo_size)
        g = []
        for ax, v in d.guides:                          # đường dẫn và vùng chọn đã lưu đi theo canvas
            x, y = apply(A, v, 0) if ax == "v" else apply(A, 0, v)
            turn = abs(A[0]) < 1e-9
            nax = {"v": "h", "h": "v"}[ax] if turn else ax
            q = x if nax == "v" else y
            if -0.5 <= q <= (nw if nax == "v" else nh) + 0.5:
                g.append((nax, float(q)))
        d.guides = g
        T = np.array([A[0:3], A[3:6]], np.float64)
        d.alphas = {k: cv2.warpAffine(m, T, (int(nw), int(nh)), flags=cv2.INTER_LINEAR) for k, m in d.alphas.items()}
        d.w, d.h = int(nw), int(nh)
        self.deselect()
        self.canvas.crop = None
        self.commit(label)
        self.canvas.fit_view()

    def canvas_size(self):
        if not self._need_doc():
            return
        d = self.doc
        dlg = CanvasSizeDialog(d.w, d.h, self)
        if not dlg.exec():
            return
        nw, nh = dlg.sw.value(), dlg.sh.value()
        an = dlg.anchor.currentData()
        dx = 0 if "l" in an else (nw - d.w) if "r" in an else (nw - d.w) / 2
        dy = 0 if "t" in an else (nh - d.h) if "b" in an else (nh - d.h) / 2
        self._doc_transform([1, 0, round(dx), 0, 1, round(dy)], nw, nh, "Canvas Size")

    def image_size(self):
        """Đổi cỡ cả tài liệu, mọi lớp co giãn theo."""
        if not self._need_doc():
            return
        d = self.doc
        dlg = ImageSizeDialog(d.w, d.h, self)
        if not dlg.exec():
            return
        w, h = dlg.sw.value(), dlg.sh.value()
        if (w, h) == (d.w, d.h):
            return
        sx, sy = w / d.w, h / d.h
        if dlg.fx.isChecked():
            k = math.sqrt(sx * sy)
            for L, _ in d.walk():
                for e in L.effects:
                    for n in ("size", "distance", "soften"):
                        if isinstance(e.get(n), (int, float)):
                            e[n] = e[n] * k
        self._doc_transform([sx, 0, 0, 0, sy, 0], w, h, "Image Size")

    def trim(self):
        """Cắt bỏ viền trong suốt hoặc viền một màu quanh ảnh."""
        if not self._need_doc():
            return
        dlg = TrimDialog(self)
        if not dlg.exec():
            return
        d = self.doc
        s = min(1.0, 3000 / max(d.w, d.h))
        r = cp.render(d, s, self.photo, self.photo_k)
        by = dlg.by.currentData()
        ref = r[0, 0] if by == "tl" else r[-1, -1]
        m = r[..., 3] > 0.004 if by == "alpha" else np.abs(r - ref).max(-1) > 0.02
        ys, xs = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
        if not len(ys):
            self.status("Không có gì để cắt")
            return
        on = {k: c.isChecked() for k, c in dlg.side.items()}
        x0 = int(xs[0] / s) if on["l"] else 0
        y0 = int(ys[0] / s) if on["t"] else 0
        x1 = min(d.w, int(math.ceil((xs[-1] + 1) / s))) if on["r"] else d.w
        y1 = min(d.h, int(math.ceil((ys[-1] + 1) / s))) if on["b"] else d.h
        if (x0, y0, x1, y1) == (0, 0, d.w, d.h):
            self.status("Không có viền để cắt")
            return
        self._crop_rect([x0, y0, x1 - x0, y1 - y0], "Trim")

    def reveal_all(self):
        """Nới canvas cho thấy hết phần lớp nằm ngoài khung."""
        if not self._need_doc():
            return
        d = self.doc
        bs = [b for b in (self._tight(L) for L in d.layers if L.visible) if b]
        x0, y0 = int(math.floor(min([0] + [b[0] for b in bs]))), int(math.floor(min([0] + [b[1] for b in bs])))
        x1, y1 = int(math.ceil(max([d.w] + [b[2] for b in bs]))), int(math.ceil(max([d.h] + [b[3] for b in bs])))
        if (x0, y0, x1, y1) != (0, 0, d.w, d.h) and x1 - x0 <= 30000 and y1 - y0 <= 30000:
            self._crop_rect([x0, y0, x1 - x0, y1 - y0], "Reveal All")
        else:
            self.status("Không có phần nào nằm ngoài canvas")

    def rotate_any(self):
        """Xoay canvas một góc bất kỳ (canvas nới ra cho vừa)."""
        from PySide6.QtWidgets import QInputDialog
        if not self._need_doc():
            return
        a, ok = QInputDialog.getDouble(self, "Xoay canvas", "Góc (độ, dương = theo chiều kim đồng hồ):", 0, -359.9, 359.9, 1)
        if ok and a:
            d = self.doc
            t = math.radians(a)
            nw, nh = abs(d.w * math.cos(t)) + abs(d.h * math.sin(t)), abs(d.w * math.sin(t)) + abs(d.h * math.cos(t))
            A = cp.mat_mul([1, 0, (nw - d.w) / 2, 0, 1, (nh - d.h) / 2], cp.mat_scale_about(1, 1, d.w / 2, d.h / 2, a))
            d.guides = []
            self._doc_transform(A, round(nw), round(nh), f"Xoay canvas {a:g}°")

    def rotate_canvas(self, deg):
        if not self._need_doc():
            return
        d = self.doc
        if deg == 90:
            A, nw, nh = [0, -1, d.h, 1, 0, 0], d.h, d.w
        elif deg == -90:
            A, nw, nh = [0, 1, 0, -1, 0, d.w], d.h, d.w
        else:
            A, nw, nh = [-1, 0, d.w, 0, -1, d.h], d.w, d.h
        self._doc_transform(A, nw, nh, f"Xoay canvas {deg}°")

    def flip_canvas(self, horizontal):
        if not self._need_doc():
            return
        d = self.doc
        A = [-1, 0, d.w, 0, 1, 0] if horizontal else [1, 0, 0, 0, -1, d.h]
        self._doc_transform(A, d.w, d.h, "Lật canvas")

    def crop_to_selection(self):
        if self.sel is None:
            self.status("Cần có vùng chọn")
            return
        x0, y0, x1, y1 = self._sel_box()
        self._crop_rect([x0, y0, x1 - x0, y1 - y0])

    def commit_crop(self):
        r = self.canvas.crop
        self.canvas.crop = None
        if r is None:
            return
        d = self.doc
        x, y, w, h = [int(round(v)) for v in r]
        if (x, y, w, h) == (0, 0, d.w, d.h) or w < 2 or h < 2:
            self.canvas.update()
            return
        self._crop_rect([x, y, w, h])
        if self.canvas.tool == "crop":
            self.canvas.crop = [0, 0, self.doc.w, self.doc.h]

    def _crop_rect(self, r, label="Crop"):
        x, y, w, h = [int(round(v)) for v in r]
        self._doc_transform([1, 0, -x, 0, 1, -y], w, h, label)

    def canvas_to_photo(self):
        P = self.doc.photo_layer() if self.doc else None
        if P is None:
            return
        pw, ph = self.doc.photo_size
        self._doc_transform(cp.mat_inv(P.M), pw, ph, "Canvas theo ảnh")

    def set_doc_bg(self):
        if not self._need_doc():
            return
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(*self.doc.bg), self, "Màu nền khi xuất JPG")
        if c.isValid():
            self.doc.bg = (c.red(), c.green(), c.blue())
            self.commit("Màu nền xuất")
