"""Vùng chọn, clipboard và công cụ vẽ của EditModule (mixin)."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtWidgets import QApplication, QInputDialog

from autoedit.design import compose as cp
from autoedit.ui.edit.consts import PAINT_MAX, RETOUCH_MAX
from autoedit.ui.edit.dialogs import FillDialog, StrokeDialog
from autoedit.ui.edit.paint import EFFECT_TOOLS, SAMPLE_TOOLS, Sampler, Stroke, apply, unpremul
from autoedit.ui.edit.qtdraw import qimage_to_rgba, rgba_to_qimage
from autoedit.ui.edit.toolbar import TOOL_NAMES

RETOUCH = SAMPLE_TOOLS + EFFECT_TOOLS + ("spot", "history")      # sửa ảnh: vẽ đè lên một lớp riêng khi đang chọn ảnh chính
GRAY = np.array([0.299, 0.587, 0.114], np.float32)


class SelectionPaintMixin:
    """Vùng chọn, copy / paste / xoá / tô, cọ, gradient, đổ màu, lấy màu."""

    # ============================================================ vùng chọn
    def set_selection(self, m, mode=0):
        if m is not None and m.dtype != np.uint8:
            m = np.clip(m, 0, 255).astype(np.uint8)
        cur = self.sel
        if mode == 1 and cur is not None and m is not None:
            m = np.maximum(cur, m)
        elif mode == 2:
            if cur is None:
                return
            m = (cur.astype(np.float32) * (1 - m.astype(np.float32) / 255.0)).astype(np.uint8) if m is not None else cur
        elif mode == 3:
            if cur is None:
                return
            m = np.minimum(cur, m) if m is not None else None
        if m is not None and not (m > 0).any():
            m = None
        if self.sel is not None:
            self.last_sel = self.sel
        self.sel = m
        self.sel_version += 1
        self.canvas.update()
        self._update_taskbar()
        if m is not None:
            ys, xs = np.nonzero(m > 127)
            if len(xs):
                self.status(f"Vùng chọn: {xs.max() - xs.min() + 1} × {ys.max() - ys.min() + 1} px")

    def _feather(self, m, r):
        if r and r > 0:
            m = cv2.GaussianBlur(m, (0, 0), max(0.3, r / 2.0))
        return m

    def select_shape(self, kind, rect, mode):
        d = self.doc
        m = np.zeros((d.h, d.w), np.uint8)
        x, y, w, h = rect
        if kind == "ellipse":
            cv2.ellipse(m, (int(round((x + w / 2) * 8)), int(round((y + h / 2) * 8))),
                        (int(round(w / 2 * 8)), int(round(h / 2 * 8))), 0, 0, 360, 255, -1, cv2.LINE_AA, 3)
        else:
            x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
            x1, y1 = min(d.w, int(round(x + w))), min(d.h, int(round(y + h)))
            m[y0:y1, x0:x1] = 255
        m = self._feather(m, self.opts.get(kind + "_feather", 0))
        self.set_selection(m, mode)

    def select_polygon(self, pts, mode):
        d = self.doc
        m = np.zeros((d.h, d.w), np.uint8)
        p = np.round(np.array(pts, np.float64) * 8).astype(np.int32)
        cv2.fillPoly(m, [p], 255, cv2.LINE_AA, 3)
        m = self._feather(m, self.opts.get("lasso_feather", 0))
        self.set_selection(m, mode)

    def shift_selection(self, dx, dy):
        """Dời vùng chọn (không dời pixel)."""
        if self.sel is not None:
            m = cv2.warpAffine(self.sel, np.array([[1, 0, dx], [0, 1, dy]], np.float64), (self.doc.w, self.doc.h),
                               flags=cv2.INTER_NEAREST)
            self.set_selection(m)

    def magic_wand(self, x, y, mode, tol=None, contig=None, allv=None):
        d = self.doc
        if d is None or not (0 <= x < d.w and 0 <= y < d.h):
            return
        allv = self.opts.get("wand_all") if allv is None else allv
        key = (self.hidx, id(self.photo), allv, self.active_id)
        if self._wand_cache is None or self._wand_cache[0] != key:
            ws = min(1.0, 1600 / max(d.w, d.h))
            layers = None if allv or self.active is None else [self.active.clone()]
            img = cp.render(d, ws, self.photo, self.photo_k, layers=layers)
            self._wand_cache = (key, img, ws)
        _k, img, ws = self._wand_cache
        h, w = img.shape[:2]
        px, py = min(w - 1, int(x * ws)), min(h - 1, int(y * ws))
        seed = img[py, px]
        diff = np.abs(img - seed).max(-1) * 255
        reg = (diff <= (self.opts.get("wand_tol", 32) if tol is None else tol)).astype(np.uint8)
        if self.opts.get("wand_contig") if contig is None else contig:
            _n, lab = cv2.connectedComponents(reg, connectivity=8)
            reg = (lab == lab[py, px]).astype(np.uint8)
        m = cv2.resize(reg * 255, (d.w, d.h), interpolation=cv2.INTER_LINEAR)
        self.set_selection(m, mode)

    def select_all(self):
        if self._need_doc():
            self.set_selection(np.full((self.doc.h, self.doc.w), 255, np.uint8))

    def deselect(self):
        if self.sel is not None:
            self.last_sel = self.sel
        self.sel = None
        self.sel_version += 1
        self.canvas.update()
        self._update_taskbar()

    def reselect(self):
        if self.last_sel is not None and self.doc is not None and self.last_sel.shape == (self.doc.h, self.doc.w):
            self.sel = self.last_sel
            self.sel_version += 1
            self.canvas.update()
            self._update_taskbar()

    def invert_selection(self):
        if self.sel is not None:
            self.set_selection(255 - self.sel)

    def select_mask(self, lid):
        """Ctrl + bấm ô mask: mask thành vùng chọn."""
        L = self.doc.find(lid) if self.doc else None
        if L is not None and L.mask is not None:
            self.set_selection(cp._mask_region(L.mask, 1.0, 0, 0, self.doc.w, self.doc.h) * 255)

    def select_channel(self, i):
        """Độ sáng của một kênh (0, 1, 2) hoặc cả ảnh (None) thành vùng chọn."""
        if not self._need_doc():
            return
        r = cp.render(self.doc, min(1.0, 3000 / max(self.doc.w, self.doc.h)), self.photo, self.photo_k)
        v = r[..., :3] @ GRAY if i is None else r[..., i]
        self.set_selection(self._to_doc_mask((np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)))

    def select_layer_pixels(self, lid, mode=0):
        L = self.doc.find(lid) if self.doc else None
        if L is None:
            return
        d = self.doc
        if L.kind in ("pixel", "text", "shape") and L.src is not None:
            a = cv2.warpAffine(L.src[..., 3], np.array([L.M[0:3], L.M[3:6]], np.float64), (d.w, d.h),
                               flags=cv2.INTER_LINEAR)
        else:
            b = L.bounds(d)
            a = np.zeros((d.h, d.w), np.uint8)
            if b:
                a[max(0, int(b[1])):max(0, int(b[3])), max(0, int(b[0])):max(0, int(b[2]))] = 255
        if L.mask is not None and L.mask.get("enabled", True):
            a = (a.astype(np.float32) * cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)).astype(np.uint8)
        self.set_selection(a, mode)

    def feather_dialog(self):
        if self.sel is None:
            return
        r, ok = QInputDialog.getDouble(self, "Feather", "Bán kính (px):", 10, 0.1, 500, 1)
        if ok:
            self.set_selection(self._feather(self.sel, r))

    # ============================================================ copy / paste / xoá / tô
    def copy(self, cut=False):
        L = self.active
        if L is None:
            return
        src, M = self._layer_pixels(L)
        if self.sel is not None:
            h, w = src.shape[:2]
            s = cv2.warpAffine(self.sel, np.array([M[0:3], M[3:6]], np.float64), (w, h),
                               flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR).astype(np.float32) / 255.0
            src = src.copy()
            src[..., 3] = (src[..., 3] * s).astype(np.uint8)
        nl = self._cropped_layer(src, M, "Dán")
        if nl is None:
            self.status("Không có pixel để copy")
            return
        self._to_clipboard(nl.src, nl.M)
        if cut:
            self.clear(keep_layer=True)

    def cut(self):
        self.copy(cut=True)

    def copy_merged(self):
        if not self._need_doc():
            return
        ms = self._merge_scale()
        rgba = cp.unpremul_u8(cp.render(self.doc, ms, self.photo, self.photo_k))
        if self.sel is not None:
            s = cv2.resize(self.sel, (rgba.shape[1], rgba.shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            rgba[..., 3] = (rgba[..., 3] * s).astype(np.uint8)
        nl = self._cropped_layer(rgba, [1 / ms, 0, 0, 0, 1 / ms, 0], "Dán")
        if nl is not None:
            self._to_clipboard(nl.src, nl.M)

    def _to_clipboard(self, src, M):
        self.clipboard = {"src": src, "M": list(M)}
        try:
            img = rgba_to_qimage(src)
            QApplication.clipboard().setImage(img)
            self._clip_key = QApplication.clipboard().image().cacheKey()
        except Exception:  # noqa: BLE001
            self._clip_key = None
        self.status(f"Đã copy {src.shape[1]} × {src.shape[0]} px")

    def paste_into(self):
        """Dán vào trong vùng chọn: ảnh dán được che bằng mask theo vùng chọn."""
        sel = self.sel
        n = self.hidx
        self.paste()
        L = self.active
        if sel is not None and L is not None and (self.hidx != n):
            L.mask = cp._trim_mask({"img": sel.copy(), "x": 0, "y": 0, "default": 0, "enabled": True})
            L.touch()
            self.deselect()
            self.commit("Dán", coalesce=True)

    def paste_in_place(self):
        """Dán đúng toạ độ cũ, kể cả khi chỗ đó đang nằm ngoài khung nhìn hoặc sang ảnh khác."""
        self.paste(in_place=True)

    def paste(self, in_place=False):
        if not self._need_doc():
            return
        cb = QApplication.clipboard()
        img = cb.image()
        own = self.clipboard is not None and (img.isNull() or img.cacheKey() == getattr(self, "_clip_key", None)
                                              or (img.width(), img.height()) == self.clipboard["src"].shape[1::-1])
        if own:
            L = cp.Layer(self._name("Dán"), "pixel", src=self.clipboard["src"], M=list(self.clipboard["M"]))
            b, v = L.bounds(self.doc), self.canvas._visible_doc()
            if not in_place and (b[0] > v[2] or b[2] < v[0] or b[1] > v[3] or b[3] < v[1]):      # chỗ cũ không thấy được: đặt giữa khung nhìn
                L.M = cp.mat_mul([1, 0, round((v[0] + v[2] - b[0] - b[2]) / 2), 0, 1, round((v[1] + v[3] - b[1] - b[3]) / 2)], L.M)
        elif not img.isNull():
            self._add_image_layer(qimage_to_rgba(img), "Dán")
            return
        else:
            self.status("Clipboard không có ảnh")
            return
        self._insert(L)
        self.commit("Dán")

    def _add_image_layer(self, rgba, name, fit=True):
        d = self.doc
        h, w = rgba.shape[:2]
        s = 1.0
        if fit and (w > d.w or h > d.h):
            s = min(d.w / w, d.h / h) * 0.9
        M = [s, 0, (d.w - w * s) / 2, 0, s, (d.h - h * s) / 2]
        L = cp.Layer(name, "pixel", src=rgba, M=M)
        self._insert(L)
        self.commit("Chèn ảnh")
        return L

    def clear(self, keep_layer=False):
        L = self.active
        if L is None or self.qm is not None:
            return
        if self.mask_mode and L.mask is not None and self.sel is not None:
            d = self.doc
            full = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
            self._put_mask(L, full * (1 - self.sel.astype(np.float32) / 255.0))
            self.commit("Xoá trên mask")
            return
        if self.sel is None:
            if not keep_layer:
                self.delete_layer()
            return
        if not self._editable(L, "xoá pixel"):
            return
        if L.kind == "photo":
            # ảnh chính: xoá = thêm mask ẩn vùng chọn (không phá ảnh)
            self.add_mask("hide_selection")
            return
        if L.kind in ("text", "shape", "fill"):
            if not self.ask_yes("Rasterize", f"Lớp “{L.name}” cần chuyển thành pixel để xoá. Tiếp tục?"):
                return
            self.rasterize(L, quiet=True)
        if L.src is None:
            return
        s = self._sel_in(L)
        src = L.src.copy()
        src[..., 3] = (src[..., 3] * (1 - s)).astype(np.uint8)
        self._set_src(L, src)
        self.commit("Xoá pixel")

    def _put_mask(self, L, full):
        L.mask = cp._trim_mask({**L.mask, "img": (np.clip(full, 0, 1) * 255 + 0.5).astype(np.uint8), "x": 0, "y": 0})
        L.touch()

    def _done(self, L, label):
        """Kết thúc một thao tác vẽ: ghi lịch sử, trừ khi đang vẽ trên Quick Mask."""
        if L is self.qm:
            self.canvas.request()
        else:
            self.commit(label)

    def fill(self, color, opacity=1.0, mode="normal", keep=False, label="Tô màu"):
        """Tô vùng chọn (hoặc cả lớp). color: (r, g, b) hoặc hàm (L) -> ảnh premul (h, w, 4) theo toạ độ pixel của lớp."""
        tgt = self.paint_target("fill")
        if tgt is None:
            return
        L, where = tgt
        img = color(L) if callable(color) else None
        if where == "mask":
            d = self.doc
            full = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
            a = (self.sel.astype(np.float32) / 255.0 if self.sel is not None else 1.0) * opacity
            if img is not None:
                v, a = unpremul(img) @ GRAY, a * img[..., 3]
            else:
                v = float(np.dot(np.array(color[:3], np.float32) / 255.0, GRAY))
            self._put_mask(L, full * (1 - a) + v * a)
            self._done(L, "Tô mask")
            return
        s = self._sel_in(L)
        a = (s if s is not None else np.ones(L.src.shape[:2], np.float32)) * opacity
        if img is not None:
            self._paint_over(L, unpremul(img), a * img[..., 3], mode, keep)
        else:
            self._paint_over(L, np.array(color[:3], np.float32) / 255.0, a, mode, keep)
        self.commit(label)

    def fill_dialog(self):
        if not self._need_doc():
            return
        dlg = FillDialog(self.toolbar.swatch.fg, self.toolbar.swatch.bg, self.patterns, self.sel is not None, self)
        if not dlg.exec():
            return
        r = dlg.values()
        if r["what"] == "content":
            self.content_aware_fill()
        elif r["what"] == "pattern":
            e = {"pattern": r["pattern"], "png": self.patterns.get(r["pattern"]), "scale": r["scale"], "color": self.toolbar.swatch.fg}
            self.fill(lambda L: self._pattern_px(e, L), r["op"], r["mode"], r["keep"], "Tô hoạ tiết")
        elif r["what"] == "history":
            self.fill(self._history_px, r["op"], r["mode"], r["keep"], "Tô bằng trạng thái cũ")
        else:
            self.fill(r["color"], r["op"], r["mode"], r["keep"])

    def _pattern_px(self, e, L):
        h, w = (self.doc.h, self.doc.w) if L is self.qm or (self.mask_mode and L.mask is not None) else L.src.shape[:2]
        f = 1.0 if L.src is None else math.hypot(L.M[0], L.M[3])
        return cp.pattern_image(e, w, h, 1.0 / f)

    def _history_px(self, L):
        if L.src is None or (self.mask_mode and L.mask is not None):
            T = cp.Layer("t", "pixel", src=np.zeros((self.doc.h, self.doc.w, 4), np.uint8))
            return Sampler(self, T, doc=self.history[self.hist_src][1]).get(0, 0, self.doc.w, self.doc.h)
        S = self._history_sampler(L)
        if S is None:
            self.status("Lớp này chưa có ở bước lịch sử được chọn làm nguồn")
            return np.zeros(L.src.shape, np.float32)
        return S.get(0, 0, L.src.shape[1], L.src.shape[0])

    def define_pattern(self):
        """Vùng chọn chữ nhật (hoặc cả ảnh) thành hoạ tiết dùng cho Fill và Pattern Overlay."""
        import base64
        if not self._need_doc():
            return
        d = self.doc
        x0, y0, x1, y1 = self._sel_box() if self.sel is not None else (0, 0, d.w, d.h)
        name, ok = QInputDialog.getText(self, "Define Pattern", "Tên hoạ tiết:", text=f"Hoạ tiết {len(self.patterns) + 1}")
        if not ok or not name.strip():
            return
        s = min(1.0, 1024 / max(x1 - x0, y1 - y0))
        r = cp.unpremul_u8(cp.render(d, s, *self.sample_photo(), view=(int(x0 * s), int(y0 * s), max(1, int((x1 - x0) * s)),
                                                                      max(1, int((y1 - y0) * s)))))
        self.patterns[name.strip()] = base64.b64encode(cp._png(r)).decode()
        if self.main is not None:
            self.main.cfg["app"]["patterns"] = self.patterns
            self.main.save_cfg()
        self.status(f"Đã lưu hoạ tiết “{name.strip()}” ({r.shape[1]} × {r.shape[0]} px), dùng ở Fill (Shift+F5)")

    def stroke_selection(self):
        """Viền quanh vùng chọn, hoặc quanh hình của lớp nếu chưa chọn gì."""
        L = self.active
        if self.sel is None and (L is None or L.kind not in ("pixel", "text", "shape")):
            self.status("Cần có vùng chọn (hoặc chọn một lớp có hình)")
            return
        dlg = StrokeDialog(self.toolbar.swatch.fg, self)
        if not dlg.exec():
            return
        r = dlg.values()
        old = self.sel
        if old is None:
            self.select_layer_pixels(L.id)
            if self.sel is None:
                return
        w = r["width"]
        out, ins = {"outside": (w, 0), "inside": (0, w), "center": (w - w // 2, w // 2)}[r["pos"]]

        def disc(n):
            return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1, 2 * n + 1))
        b = self.sel
        ring = cv2.subtract(cv2.dilate(b, disc(out)) if out else b,
                            cv2.erode(b, disc(ins), borderType=cv2.BORDER_CONSTANT, borderValue=0) if ins else b)
        self.sel = ring
        try:
            self.fill(r["color"], r["op"], r["mode"], r["keep"], "Viền (Stroke)")
        finally:
            self.sel = old
            self.sel_version += 1
            self.canvas.update()

    def _paint_over(self, L, c, a, mode="normal", keep=False):
        """Tô màu c (float rgb, một màu hoặc cả ảnh) với độ phủ a (h, w) lên pixel lớp."""
        src = L.src.astype(np.float32) / 255.0
        oa = src[..., 3]
        if mode not in ("normal", "dissolve", "pass"):
            m = np.clip(cp.blend_fn(mode, src[..., :3], np.broadcast_to(c, src.shape[:2] + (3,)).astype(np.float32)), 0, 1)
            c = c * (1 - oa[..., None]) + m * oa[..., None]
        if keep or L.lock_alpha:
            rgb, na = src[..., :3] * (1 - a[..., None]) + c * a[..., None], oa
        else:
            na = oa + a - oa * a
            prem = src[..., :3] * oa[..., None] * (1 - a[..., None]) + c * a[..., None]
            rgb = np.where(na[..., None] > 1e-6, prem / np.maximum(na[..., None], 1e-6), 0)
        self._set_src(L, np.clip(np.dstack([rgb, na]) * 255 + 0.5, 0, 255).astype(np.uint8))

    # ============================================================ vẽ
    def paint_target(self, tool):
        """Lớp / mask để vẽ. Lớp không vẽ được (ảnh chính, màu đặc, nhóm) -> tạo lớp mới bên trên."""
        if not self._need_doc():
            return None
        if self.qm is not None:
            return self.qm, "mask"
        L = self.active
        if L is not None and L.locked:
            self.status(f"Lớp “{L.name}” đang khoá")
            return None
        if L is not None and self.mask_mode and L.mask is not None:
            return L, "mask"
        if L is not None and L.kind == "photo" and tool == "eraser":
            if L.mask is None:
                L.mask = {"img": np.full((1, 1), 255, np.uint8), "x": 0, "y": 0, "default": 255, "enabled": True}
            self.mask_mode = True
            self.status("Tẩy trên ảnh chính = vẽ đen lên mask (không phá ảnh)")
            self.refresh_panels()
            return L, "mask"
        if L is not None and L.kind == "photo" and tool == "bgeraser":
            if not self.ask_yes("Background Eraser", "Ảnh chính luôn lấy từ Develop nên không tẩy trực tiếp được.\n"
                                                     "Tạo một bản pixel của ảnh để tẩy nền?"):
                return None
            self.rasterize(L, quiet=True)
            return self.active, "src"
        if L is not None and L.kind == "pixel" and L.src is not None:
            return L, "src"
        if L is not None and L.kind in ("text", "shape"):
            if not self.ask_yes("Rasterize", f"Lớp “{L.name}” cần chuyển thành pixel để vẽ. Tiếp tục?"):
                return None
            self.rasterize(L, quiet=True)
            return L, "src"
        fix = tool in RETOUCH
        if fix and L is not None:                       # dùng tiếp lớp sửa ảnh ngay phía trên nếu đã có
            cont = self.doc.container(L.id)
            i = cont.index(L)
            U = cont[i - 1] if i else None
            if U is not None and U.auto == "retouch" and U.kind == "pixel" and U.visible and not U.locked:
                self.active_id = U.id
                self.mask_mode = False
                return U, "src"
        nl = self._empty_layer(self._name("Sửa ảnh") if fix else None, RETOUCH_MAX if fix or tool in ("brush", "pencil") else PAINT_MAX)
        if fix:
            nl.auto = "retouch"
        self._auto_layer = (nl.id, self.active_id)
        self._insert(nl)
        self.refresh_panels()
        self.status(f"Đã tạo “{nl.name}” để " + ("sửa, ảnh gốc giữ nguyên" if fix else "vẽ (lớp đang chọn không vẽ trực tiếp được)"))
        return nl, "src"

    def _history_sampler(self, L):
        """Ảnh ở bước lịch sử được chọn làm nguồn, theo toạ độ pixel của lớp L."""
        doc = self.history[min(self.hist_src, len(self.history) - 1)][1]
        if L.auto != "retouch":                         # lớp pixel thường: lấy lại đúng pixel cũ của chính lớp đó
            X = doc.find(L.id)
            if X is None or X.kind not in ("pixel", "text", "shape"):
                return None
            X = X.clone()
            X.visible, X.clip, X.opacity, X.fill, X.blend, X.mask, X.effects = True, False, 1.0, 1.0, "normal", None, []
            return Sampler(self, L, doc=doc, layers=[X])
        S = Sampler(self, L, doc=doc)
        above = []
        for U in self.doc.layers:
            if U.id == L.id or (U.is_group and any(c.id == L.id for c, _ in self.doc.walk(U.children))):
                break
            above.append(U.id)
        S.skip |= set(above)
        return S

    def stroke_begin(self, tool, x, y, opt=None):
        """Bắt đầu một nét. opt: công cụ có thanh tuỳ chọn đang dùng (giữ phím ` hoặc Alt thì khác `tool`)."""
        opt, o = opt or tool, self.opts
        if tool in SAMPLE_TOOLS and self.clone_src is None:
            self.status(f"{TOOL_NAMES[tool].split(' (')[0]}: giữ Alt và bấm để lấy điểm mẫu trước")
            return None
        self._auto_layer = None
        tgt = self.paint_target(tool)
        if tgt is None:
            return None
        L, where = tgt
        if where == "mask" and tool in SAMPLE_TOOLS + ("spot", "history", "replace", "bgeraser"):
            self.status("Công cụ này không dùng trên mask")
            return None
        over = where == "src" and tool in RETOUCH and (L.auto == "retouch" or not L.src[..., 3].any())
        if over:
            L.auto = "retouch"
        offset = None
        if tool in SAMPLE_TOOLS:
            if self.clone_off is None or not o.get(opt + "_aligned", True):
                self.clone_off = (self.clone_src[0] - x, self.clone_src[1] - y)
            offset = self.clone_off
        sampler = None
        if tool == "history":
            sampler = self._history_sampler(L)
            if sampler is None:
                self.status("Lớp này chưa có ở bước lịch sử được chọn làm nguồn")
                return None
        elif over or tool in SAMPLE_TOOLS or tool == "spot":
            sampler = Sampler(self, L)
        keys = {"size": 30, "hard": 70, "op": 100, "flow": 100, "strength": 50, "mode": "normal", "range": 1, "protect": True, "tol": 30,
                "sampling": 0, "tip": "round", "scatter": 0, "spacing": 0, "finger": False}
        sw = self.toolbar.swatch
        return Stroke(self, L, where, tool, {k: o.get(f"{opt}_{k}", v) for k, v in keys.items()}, sw.fg, offset, sampler, over, sw.bg)

    def stroke_end(self, st):
        big = st.tool in ("spot", "heal") and st.target == "src"
        if big:
            with self.busy():
                st.finish()
        else:
            st.finish()
        self._auto_layer = None
        self._done(st.L, TOOL_NAMES.get(st.tool, "Vẽ").split(" (")[0])

    def stroke_cancel(self, st):
        """Esc giữa chừng: bỏ nét đang vẽ (và lớp vừa tự tạo cho nó)."""
        st.cancel()
        if self._auto_layer is not None:
            lid, prev = self._auto_layer
            L = self.doc.find(lid)
            if L is not None:
                self.doc.container(lid).remove(L)
            self.active_id, self._auto_layer = prev, None
        self.canvas.request()
        self.refresh_panels()

    def apply_gradient(self, a, b):
        tgt = self.paint_target("gradient")
        if tgt is None:
            return
        L, where = tgt
        d = self.doc
        if where == "mask":
            th, tw = d.h, d.w
            M = [1, 0, 0, 0, 1, 0]
        else:
            th, tw = L.src.shape[:2]
            M = L.M
        f = min(1.0, 1024 / max(th, tw))
        gh, gw = max(2, int(th * f)), max(2, int(tw * f))
        yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
        u, v = (xx + 0.5) / f, (yy + 0.5) / f
        X = M[0] * u + M[1] * v + M[2] - a[0]
        Y = M[3] * u + M[4] * v + M[5] - a[1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln2 = max(1e-6, dx * dx + dy * dy)
        ln = math.sqrt(ln2)
        typ = self.opts.get("grad_type", 0)
        lin = (X * dx + Y * dy) / ln2
        if typ == 1:
            t = np.sqrt(X * X + Y * Y) / ln
        elif typ == 2:
            t = np.abs(lin)
        elif typ == 4:
            t = ((np.arctan2(-Y, X) - math.atan2(-dy, dx)) / (2 * math.pi)) % 1.0
        elif typ == 3:
            perp = (-X * dy + Y * dx) / ln2
            t = np.abs(lin) + np.abs(perp)
        else:
            t = lin
        t = np.clip(t, 0, 1).astype(np.float32)
        if self.opts.get("grad_rev"):
            t = 1 - t
        if (gh, gw) != (th, tw):
            t = cv2.resize(t, (tw, th), interpolation=cv2.INTER_LINEAR)
        sw = self.toolbar.swatch
        fg, bgc = np.array(sw.fg, np.float32) / 255, np.array(sw.bg, np.float32) / 255
        op = self.opts.get("grad_op", 100) / 100.0
        to_transparent = self.opts.get("grad_mode", 0) == 1
        if where == "mask":
            full = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
            lf, lb = float(np.dot(fg, GRAY)), float(np.dot(bgc, GRAY))
            if to_transparent:
                amt = (1 - t) * op
                val = lf
            else:
                amt = np.full_like(t, op)
                val = lf * (1 - t) + lb * t
            if self.sel is not None:
                amt = amt * (self.sel.astype(np.float32) / 255.0)
            self._put_mask(L, full * (1 - amt) + val * amt)
        else:
            if to_transparent:
                col = np.broadcast_to(fg, t.shape + (3,))
                amt = (1 - t) * op
            else:
                col = fg * (1 - t[..., None]) + bgc * t[..., None]
                amt = np.full_like(t, op)
            s = self._sel_in(L)
            if s is not None:
                amt = amt * s
            n = np.random.default_rng(5).random((256, 256)).astype(np.float32)      # nhiễu rất nhẹ (dither) để không bị sọc
            n = np.tile(n, (th // 256 + 1, tw // 256 + 1))[:th, :tw, None]
            self._paint_over(L, col + (n - 0.5) / 255.0, amt)
        self._done(L, "Gradient")

    def bucket(self, x, y):
        tgt = self.paint_target("bucket")
        if tgt is None:
            return
        L, where = tgt
        c = np.array(self.toolbar.swatch.fg, np.float32) / 255.0
        op = self.opts.get("bucket_op", 100) / 100.0
        tol = self.opts.get("bucket_tol", 32)
        if where == "mask":
            d = self.doc
            full = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
            ix, iy = int(x), int(y)
            if not (0 <= ix < d.w and 0 <= iy < d.h):
                return
            reg = (np.abs(full - full[iy, ix]) * 255 <= tol).astype(np.uint8)
            if self.opts.get("bucket_contig"):
                _n, lab = cv2.connectedComponents(reg, connectivity=8)
                reg = (lab == lab[iy, ix]).astype(np.uint8)
            a = reg.astype(np.float32) * op
            if self.sel is not None:
                a *= self.sel.astype(np.float32) / 255
            v = float(np.dot(c, GRAY))
            self._put_mask(L, full * (1 - a) + v * a)
            self._done(L, "Đổ màu mask")
            return
        u, v = apply(cp.mat_inv(L.M), x, y)
        iu, iv = int(u), int(v)
        h, w = L.src.shape[:2]
        if not (0 <= iu < w and 0 <= iv < h):
            return
        src = L.src.astype(np.int16)
        diff = np.abs(src - src[iv, iu]).max(-1)
        reg = (diff <= tol).astype(np.uint8)
        if self.opts.get("bucket_contig"):
            _n, lab = cv2.connectedComponents(reg, connectivity=8)
            reg = (lab == lab[iv, iu]).astype(np.uint8)
        a = reg.astype(np.float32) * op
        s = self._sel_in(L)
        if s is not None:
            a *= s
        self._paint_over(L, c, a)
        self.commit("Đổ màu")

    def sample_color(self, x, y):
        d = self.doc
        if d is None:
            return None
        n = {0: 0, 1: 1, 2: 2}.get(self.opts.get("eye_size", 0), 0)
        if self.opts.get("eye_all") or self.active is None:
            cv = getattr(self.canvas, "last_canvas", None)
            if cv is None:
                return None
            s = self.canvas.qimg_scale
            ox, oy = self.canvas.qimg_off
            px, py = int(x * s) - ox, int(y * s) - oy
            h, w = cv.shape[:2]
            if not (0 <= px < w and 0 <= py < h):
                return None
            reg = cv[max(0, py - n):py + n + 1, max(0, px - n):px + n + 1].reshape(-1, 4).mean(0)
            a = reg[3]
            rgb = reg[:3] / a if a > 1e-4 else reg[:3]
            bgc = np.array(d.bg, np.float32) / 255
            rgb = rgb * a + bgc * (1 - a)
        else:
            src, M = self._layer_pixels(self.active)
            u, v = apply(cp.mat_inv(M), x, y)
            iu, iv = int(u), int(v)
            if not (0 <= iv < src.shape[0] and 0 <= iu < src.shape[1]):
                return None
            rgb = src[max(0, iv - n):iv + n + 1, max(0, iu - n):iu + n + 1, :3].reshape(-1, 3).mean(0) / 255.0
        return tuple(int(round(v)) for v in np.clip(rgb, 0, 1) * 255)
