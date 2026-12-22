"""Thao tác lớp của EditModule (mixin)."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QInputDialog

from autoedit.design import compose as cp
from autoedit.design.filters import ADJUSTMENTS
from autoedit.ui.edit.consts import MERGE_PIX, PAINT_MAX
from autoedit.ui.edit.layer_style import LayerStyleDialog


class LayerOpsMixin:
    """Tạo / nhân bản / xoá / gộp / sắp xếp lớp, mask, Layer Style, Tách người."""

    # ============================================================ helpers lớp
    def _need_doc(self):
        if self.doc is None:
            self.status("Chưa chọn ảnh")
            return False
        return True

    def picked(self):
        """Các lớp đang chọn trong panel Layers (trên -> dưới); lớp nằm trong nhóm đã chọn thì tính theo nhóm."""
        if self.doc is None:
            return []
        ids, out = self.picks | {self.active_id}, []

        def walk(ls):
            for L in ls:
                if L.id in ids:
                    out.append(L)
                elif L.is_group:
                    walk(L.children)
        walk(self.doc.layers)
        return out

    def set_picks(self, ids, active):
        self.picks, self.active_id, self.mask_mode = set(ids), active, False
        self.refresh_panels()
        self.canvas.update()

    def toggle_pick(self, lid):
        """Shift + bấm trên ảnh: thêm / bớt một lớp vào nhóm đang chọn."""
        ids = {L.id for L in self.picked()} ^ {lid}
        if ids:
            self.set_picks(ids, lid if lid in ids else next(iter(ids)))

    def select_all_layers(self):
        if self._need_doc():
            ids = [L.id for L in self.doc.layers if L.kind != "photo"] or [L.id for L in self.doc.layers]
            self.set_picks(ids, self.active_id if self.active_id in ids else ids[0])

    def _has_photo(self, L):
        return L.kind == "photo" or (L.is_group and any(c.kind == "photo" for c, _ in self.doc.walk(L.children)))

    def _insert(self, L, above=None):
        above = above if above is not None else self.active
        if above is not None:
            cont = self.doc.container(above.id)
            cont.insert(cont.index(above), L)
            if above.clip and not L.is_group and above.kind != "photo":
                L.clip = True
        else:
            self.doc.layers.insert(0, L)
        self.active_id = L.id
        self.picks = set()
        self.mask_mode = False

    def _name(self, base="Lớp"):
        names = {L.name for L, _ in self.doc.walk()}
        i = 1
        while f"{base} {i}" in names:
            i += 1
        return f"{base} {i}"

    def _empty_layer(self, name=None, side=PAINT_MAX):
        W, H = self.doc.w, self.doc.h
        f = max(1.0, max(W, H) / side)
        src = np.zeros((int(math.ceil(H / f)), int(math.ceil(W / f)), 4), np.uint8)
        return cp.Layer(name or self._name(), "pixel", src=src, M=[f, 0, 0, 0, f, 0])

    def _editable(self, L, what="thao tác này"):
        if L is None:
            self.status("Chưa chọn lớp")
            return False
        if L.locked:
            self.status(f"Lớp “{L.name}” đang khoá — mở khoá (Ctrl+/) để {what}")
            return False
        return True

    def _sel_in(self, L):
        """Vùng chọn ánh xạ sang toạ độ ảnh nguồn của lớp -> float (h, w) hoặc None."""
        if self.sel is None:
            return None
        h, w = L.src.shape[:2]
        return cv2.warpAffine(self.sel, np.array([L.M[0:3], L.M[3:6]], np.float64), (w, h),
                              flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR).astype(np.float32) / 255.0

    def _layer_pixels(self, L):
        """-> (RGBA uint8, M) của lớp bất kỳ (ảnh chính lấy bản xem trước; nhóm / màu đặc thì dựng)."""
        if L.kind in ("pixel", "text", "shape") and L.src is not None:
            return L.src, L.M
        if L.kind == "photo" and self.photo is not None:
            k = self.photo_k
            rgba = np.dstack([np.clip(self.photo * 255 + 0.5, 0, 255).astype(np.uint8),
                              np.full(self.photo.shape[:2], 255, np.uint8)])
            M = [L.M[0] / k, L.M[1] / k, L.M[2], L.M[3] / k, L.M[4] / k, L.M[5]]
            if L.box:
                bx, by, bw, bh = L.box
                yy, xx = np.mgrid[0:rgba.shape[0], 0:rgba.shape[1]]
                X = M[0] * xx + M[1] * yy + M[2]
                Y = M[3] * xx + M[4] * yy + M[5]
                rgba[..., 3] = ((X >= bx) & (X < bx + bw) & (Y >= by) & (Y < by + bh)) * 255
            return rgba, M
        ms = self._merge_scale()
        tmp = cp.render(self.doc, ms, self.photo, self.photo_k, layers=[L.clone()])
        return cp.unpremul_u8(tmp), [1 / ms, 0, 0, 0, 1 / ms, 0]

    def _merge_scale(self):
        d = self.doc
        return min(1.0, math.sqrt(MERGE_PIX / max(1, d.w * d.h)))

    def _set_src(self, L, src, keep_kind=False):
        L.src = src
        if not keep_kind and L.kind in ("text", "shape"):
            L.kind = "pixel"
            L.text = L.shape = None
        L.touch()

    # ============================================================ thao tác lớp
    def layer_request(self, a):
        fn = {"new": self.new_layer, "dup": self.duplicate_layer, "delete": self.delete_layer, "group": self.new_group,
              "group_sel": self.group_layer, "ungroup": self.ungroup, "fx": self.layer_style, "clear_fx": self.clear_fx,
              "mask": self._mask_button, "adj_reset": self.reset_adjust,
              "mask_sel": lambda: self.add_mask("selection"), "mask_delete": self.delete_mask,
              "mask_apply": self.apply_mask, "mask_invert": self.invert_mask, "mask_toggle": self.toggle_mask,
              "clip": self.toggle_clip, "rasterize": self.rasterize, "merge_down": self.merge_down,
              "merge_visible": self.merge_visible, "photo_cover": lambda: self.photo_fit("cover"),
              "photo_contain": lambda: self.photo_fit("contain"), "photo_reset": lambda: self.photo_fit("reset")}.get(a)
        if fn:
            fn()

    def _mask_button(self):
        hide = bool(QApplication.keyboardModifiers() & Qt.AltModifier)
        if self.sel is not None:
            self.add_mask("hide_selection" if hide else "selection")
        else:
            self.add_mask("hide" if hide else "reveal")

    # ------------------------------------------------------------ lớp chỉnh màu
    def new_adjust(self, key, params=None):
        """Lớp chỉnh màu mới ngay trên lớp đang chọn; có vùng chọn thì thành mask."""
        if not self._need_doc():
            return None
        title, _fn, ps = ADJUSTMENTS[key]
        L = cp.Layer(self._name(title), "adjust")
        L.adjust = {"type": key, "params": dict(params or {})}
        if self.sel is not None:
            L.mask = cp._trim_mask({"img": self.sel.copy(), "x": 0, "y": 0, "default": 0, "enabled": True})
        self._insert(L)
        if self.sel is not None:
            self.deselect()
        self.commit(title)
        if ps and not params:
            self.status("Kéo các thanh ở panel Properties. Tô đen bằng cọ (B) để bỏ tác dụng ở chỗ không muốn")
        return L

    def set_adjust(self, v):
        """Thông số từ panel Properties."""
        L = self.active
        if L is None or L.kind != "adjust" or not L.adjust or not self._editable(L, "chỉnh"):
            return
        L.adjust = {**L.adjust, "params": dict(v)}
        L.touch()
        self._from_props = True
        try:
            self.commit(ADJUSTMENTS[L.adjust["type"]][0], coalesce=True)
        finally:
            self._from_props = False

    def reset_adjust(self):
        L = self.active
        if L is not None and L.kind == "adjust" and L.adjust:
            L.adjust = {"type": L.adjust["type"], "params": {}}
            L.touch()
            self.commit("Đặt lại chỉnh màu")

    def new_gradient_layer(self):
        """Lớp gradient mới từ màu chính sang màu nền (sửa màu / góc bằng Layer Style → Gradient Overlay)."""
        if self._need_doc():
            sw = self.toolbar.swatch
            L = cp.Layer(self._name("Gradient"), "fill", fill_color=tuple(sw.fg))
            L.gradient = {"stops": [(0.0, tuple(sw.fg)), (1.0, tuple(sw.bg))], "alphas": [(0, 1.0), (1, 1.0)], "angle": 90, "style": "Lnr ",
                          "scale": 1.0, "reverse": False}
            self._fill_layer(L, "Lớp gradient")

    def new_pattern_layer(self):
        if self._need_doc():
            L = cp.Layer(self._name("Hoạ tiết"), "fill", fill_color=(255, 255, 255))
            L.effects = [dict(cp.EFFECT_DEFAULTS["pattern_overlay"], type="pattern_overlay", enabled=True)]
            self._fill_layer(L, "Lớp hoạ tiết")
            self.layer_style("pattern_overlay")

    def _fill_layer(self, L, label):
        if self.sel is not None:
            L.mask = cp._trim_mask({"img": self.sel.copy(), "x": 0, "y": 0, "default": 0, "enabled": True})
        self._insert(L)
        self.commit(label)

    def new_layer(self):
        if not self._need_doc():
            return
        self._insert(self._empty_layer())
        self.commit("Lớp mới")

    def new_group(self):
        if not self._need_doc():
            return
        G = cp.Layer(self._name("Nhóm"), "group")
        self._insert(G)
        self.commit("Nhóm mới")

    def new_fill_layer(self):
        if not self._need_doc():
            return
        from PySide6.QtWidgets import QColorDialog
        c = QColorDialog.getColor(QColor(*self.toolbar.swatch.fg), self, "Màu cho lớp màu đặc")
        if not c.isValid():
            return
        self._fill_layer(cp.Layer(self._name("Màu đặc"), "fill", fill_color=(c.red(), c.green(), c.blue())), "Lớp màu đặc")

    def duplicate_layer(self, select=True, label="Nhân bản lớp"):
        Ls = self.picked()
        if not Ls:
            return None
        new, act = [], None
        for L in Ls:
            c = L.clone(new_id=True)
            c.name = L.name + " copy"
            cont = self.doc.container(L.id)
            cont.insert(cont.index(L), c)
            new.append(c)
            if L.id == self.active_id:
                act = c
        act = act or new[0]
        if select:
            self.active_id = act.id
            self.picks = {c.id for c in new} if len(new) > 1 else set()
        self.commit(label)
        return act

    def layer_via_copy(self, cut=False):
        L = self.active
        if L is None:
            return
        if self.sel is None or L.is_group:
            if not cut:
                self.duplicate_layer()
            return
        if L.kind == "photo":
            self._photo_cutout(L, self.active)
            return
        src, M = self._layer_pixels(L)
        h, w = src.shape[:2]
        s = cv2.warpAffine(self.sel, np.array([M[0:3], M[3:6]], np.float64), (w, h),
                           flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR).astype(np.float32) / 255.0
        out = src.copy()
        out[..., 3] = (out[..., 3] * s).astype(np.uint8)
        nl = self._cropped_layer(out, M, L.name + (" (cắt)" if cut else " (copy)"))
        if nl is None:
            self.status("Vùng chọn không có pixel trên lớp này")
            return
        if cut and L.kind in ("pixel",) and not L.locked:
            keep = L.src.copy()
            keep[..., 3] = (keep[..., 3] * (1 - s)).astype(np.uint8)
            self._set_src(L, keep)
        self._insert(nl, above=L)
        self.commit("Lớp từ vùng chọn")

    def _photo_cutout(self, P, above, name="Ảnh (tách theo vùng chọn)", label="Lớp từ vùng chọn"):
        """Lớp ảnh chính + mask = vùng chọn: vẫn lấy ảnh từ Develop (đủ nét khi xuất), không phá ảnh."""
        d = self.doc
        c = P.clone(new_id=True)
        c.name = name
        c.visible = True
        sel = self.sel
        if P.mask is not None and P.mask.get("enabled", True):
            sel = (sel.astype(np.float32) * cp._mask_region(P.mask, 1.0, 0, 0, d.w, d.h)).astype(np.uint8)
        c.mask = cp._trim_mask({"img": sel.copy(), "x": 0, "y": 0, "default": 0, "enabled": True})
        c.effects = []
        c.clip = False
        self._insert(c, above=above)
        c.clip = False
        self.commit(label)
        return c

    def _seg(self):
        """Kết quả tách người của ảnh chính hiện tại (có cache)."""
        from autoedit.ai import segment
        c = getattr(self, "_seg_cache", None)
        if c is not None and c[0] is self.photo:
            return c[1]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            seg = segment.analyze(self.photo)
        finally:
            QApplication.restoreOverrideCursor()
        self._seg_cache = (self.photo, seg)
        return seg

    def _alpha_to_doc(self, a, P):
        """Mask (cỡ tính mask, theo ảnh chính) -> uint8 theo toạ độ tài liệu."""
        d = self.doc
        ph, pw = self.photo.shape[:2]
        a8 = (np.clip(cv2.resize(a, (pw, ph), interpolation=cv2.INTER_LINEAR), 0, 1) * 255 + 0.5).astype(np.uint8)
        k = self.photo_k
        M = [P.M[0] / k, P.M[1] / k, P.M[2], P.M[3] / k, P.M[4] / k, P.M[5]]
        out = cv2.warpAffine(a8, np.array([M[0:3], M[3:6]], np.float64), (d.w, d.h), flags=cv2.INTER_LINEAR)
        if P.box:
            bx, by, bw, bh = [int(round(v)) for v in P.box]
            keep = np.zeros_like(out)
            keep[max(0, by):max(0, by + bh), max(0, bx):max(0, bx + bw)] = 1
            out *= keep
        return out

    def _subject_in_doc(self):
        """Mask người trong ảnh chính, theo toạ độ tài liệu (uint8 doc.h x doc.w) hoặc None."""
        from autoedit.ai import segment
        d = self.doc
        P = d.photo_layer() if d else None
        if P is None or self.photo is None:
            self.status("Chưa có ảnh chính (đợi ảnh dựng xong)")
            return None
        seg = self._seg()
        a = segment.build(seg, None, True, -1, 1, 0, 10)
        if not a.any():
            self.status("Không tìm thấy người trong ảnh")
            return None
        return self._alpha_to_doc(a, P)

    def select_subject(self, mode=0):
        if not self._need_doc():
            return
        m = self._subject_in_doc()
        if m is not None:
            self.set_selection(m, mode)
            self.status("Đã chọn người trong ảnh — chỉnh thêm bằng Shift/Alt + công cụ chọn, rồi Ctrl+J để tách lớp")

    def subject_above(self):
        self.open_subject(position="above")

    def open_subject(self, position=None):
        """Module Tách người: tách người khỏi ảnh nền -> lớp người (ảnh từ Develop + mask) có hiệu ứng nổi bật,
        đặt trên cùng hoặc ngay trên lớp đang chọn (vd. đè lên chữ FULL TIME)."""
        from autoedit.ui.edit.subject_dialog import SubjectDialog
        if not self._need_doc():
            return
        d = self.doc
        P = d.photo_layer()
        if P is None or self.photo is None:
            self.status("Chưa có ảnh chính (đợi ảnh dựng xong)")
            return
        L = self.active
        editing = L if (L is not None and cp.is_subject(L)) or (L is not None and L.kind == "photo" and L is not P
                                                                  and L.name.startswith("Người")) else None
        above = None
        if editing is None and L is not None and L is not P:
            above = self._top_level(L)
        prev = {}
        if editing is not None:
            prev = dict(editing.auto) if isinstance(editing.auto, dict) else {}
            prev.update(edit=True, effects=editing.effects, auto=cp.is_subject(editing))
        if position == "above" and above is not None:
            prev["position"] = "above"
        seg = getattr(self, "_seg_cache", None)
        seg = seg[1] if seg is not None and seg[0] is self.photo else None
        k = max(d.w, d.h) / 1200.0
        dlg = SubjectDialog(self.photo, seg, above.name if above is not None else None, prev, k, self)
        ok = dlg.exec()
        if dlg.seg is not None:
            self._seg_cache = (self.photo, dlg.seg)
        if not ok:
            return
        r = dlg.outcome()
        if r["alpha"] is None:
            return
        mask = cp._trim_mask({"img": self._alpha_to_doc(r["alpha"], P), "x": 0, "y": 0, "default": 0, "enabled": True})
        pos = r["position"]
        if editing is not None and pos == "keep":
            pos = (editing.auto or {}).get("position", "top") if isinstance(editing.auto, dict) else "top"
        auto = dict(r["params"], type="subject", preset=r["preset"], position=pos) if r["auto"] else None
        if editing is not None:
            c = editing
            c.mask, c.effects = mask, r["effects"]
            c.auto = auto
            c.touch()
            if r["position"] == "top":
                cont = d.container(c.id)
                cont.remove(c)
                d.layers.insert(0, c)
            self.active_id = c.id
            self.commit("Sửa lớp người")
            return
        c = P.clone(new_id=True)
        c.name = "Người (tách nền)"
        c.visible, c.clip, c.opacity, c.fill, c.blend = True, False, 1.0, 1.0, "normal"
        c.mask, c.effects, c.auto = mask, r["effects"], auto
        if r["position"] == "above" and above is not None:
            self._insert(c, above=above)
            c.clip = False
        else:
            d.layers.insert(0, c)
            self.active_id = c.id
        self.mask_mode = False
        self.commit("Tách người")
        self.status("Đã tạo lớp “Người (tách nền)”. Sửa lại: chọn lớp đó rồi mở Tách người lần nữa (Ctrl+Alt+K). "
                    "Mép chưa khéo thì bấm ô mask và vẽ bằng Brush (B)")

    def layer_via_cut(self):
        self.layer_via_copy(cut=True)

    def _cropped_layer(self, rgba, M, name):
        ys, xs = np.nonzero(rgba[..., 3])
        if len(xs) == 0:
            return None
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        sub = np.ascontiguousarray(rgba[y0:y1, x0:x1])
        M2 = [M[0], M[1], M[0] * x0 + M[1] * y0 + M[2], M[3], M[4], M[3] * x0 + M[4] * y0 + M[5]]
        return cp.Layer(name, "pixel", src=sub, M=M2)

    def delete_layer(self):
        Ls = self.picked()
        if not Ls:
            return
        dele = [L for L in Ls if not self._has_photo(L)]
        if not dele:
            self.status("Không xoá lớp ảnh chính — có thể ẩn bằng biểu tượng mắt")
            return
        cont = self.doc.container(dele[-1].id)
        i = cont.index(dele[-1]) - sum(1 for L in dele[:-1] if L in cont)
        for L in dele:
            self.doc.container(L.id).remove(L)
        nxt = cont[min(i, len(cont) - 1)] if cont else None
        self.active_id = nxt.id if nxt else (self.doc.layers[0].id if self.doc.layers else None)
        self.picks = set()
        self.commit("Xoá lớp" if len(dele) == 1 else f"Xoá {len(dele)} lớp")

    def rename(self, lid, name):
        L = self.doc.find(lid) if self.doc else None
        if L is not None:
            L.name = name
            self.commit("Đổi tên lớp")

    def rename_dialog(self):
        L = self.active
        if L is None:
            return
        name, ok = QInputDialog.getText(self, "Đổi tên lớp", "Tên:", text=L.name)
        if ok and name.strip():
            self.rename(L.id, name.strip())

    def set_visible(self, lid, on):
        L = self.doc.find(lid) if self.doc else None
        if L is None:
            return
        Ls = self.picked()
        for X in Ls if len(Ls) > 1 and L in Ls else [L]:
            X.visible = bool(on)
        self.commit("Ẩn/hiện lớp")

    def solo(self, lid):
        """Alt + bấm mắt: chỉ hiện lớp này; bấm lần nữa để hiện lại như cũ."""
        d = self.doc
        if d is None or d.find(lid) is None:
            return
        old = getattr(self, "_solo", None)
        if old is not None and old[0] == lid:
            for L, _ in d.walk():
                L.visible = old[1].get(L.id, L.visible)
            self._solo = None
        else:
            self._solo = (lid, {L.id: L.visible for L, _ in d.walk()})
            for L, _ in d.walk():
                inside = L.is_group and any(c.id == lid for c, _ in d.walk(L.children))
                L.visible = L.id == lid or inside
            for c, _ in d.walk(d.find(lid).children or []):
                c.visible = self._solo[1][c.id]
        self.commit("Chỉ hiện một lớp")

    def set_prop(self, k, v):
        Ls = self.picked()
        if not Ls or (k == "blend" and v is None):
            return
        for L in Ls:
            setattr(L, k, "normal" if k == "blend" and v == "pass" and not L.is_group else v)
            L.touch()
        self.commit({"blend": "Blend mode", "opacity": "Opacity", "fill": "Fill", "locked": "Khoá lớp",
                     "lock_alpha": "Khoá điểm trong suốt"}[k], coalesce=True)

    def toggle_lock(self, k="locked"):
        L = self.active
        if L is not None:
            self.set_prop(k, not getattr(L, k))
            self.refresh_panels()

    def reorder(self, order):
        d = self.doc
        objs = {L.id: L for L, _ in d.walk()}
        if len(order) != len(objs) or any(i not in objs for i, _ in order):
            self.refresh_panels()
            return
        kids = {i: [] for i, L in objs.items() if L.is_group}
        root = []
        for i, pid in order:
            (root if not pid else kids.setdefault(pid, [])).append(objs[i])
        for gid, lst in kids.items():
            if gid in objs:
                objs[gid].children = lst
        d.layers = root
        self.commit("Sắp xếp lớp")

    def arrange(self, how):
        Ls = self.picked()
        if not Ls:
            return
        cont = self.doc.container(Ls[0].id)
        Ls = [L for L in Ls if L in cont]
        old = list(cont)
        if how in ("front", "back"):
            rest = [L for L in cont if L not in Ls]
            cont[:] = Ls + rest if how == "front" else rest + Ls
        else:
            step = -1 if how == "up" else 1
            for L in Ls if how == "up" else Ls[::-1]:
                i = cont.index(L)
                j = i + step
                if 0 <= j < len(cont) and cont[j] not in Ls:
                    cont[i], cont[j] = cont[j], cont[i]
        if cont != old:
            self.commit("Sắp xếp lớp")
        else:
            self.refresh_panels()

    def group_layer(self):
        Ls = self.picked()
        if not Ls:
            return
        G = cp.Layer(self._name("Nhóm"), "group")
        cont = self.doc.container(Ls[0].id)
        cont.insert(cont.index(Ls[0]), G)
        for L in Ls:
            self.doc.container(L.id).remove(L)
        G.children = Ls
        self.active_id, self.picks = G.id, set()
        self.commit("Nhóm lớp")

    def ungroup(self):
        G = self.active
        if G is None or not G.is_group:
            self.status("Chọn một nhóm để bỏ nhóm")
            return
        cont = self.doc.container(G.id)
        i = cont.index(G)
        for c in G.children:
            if G.opacity < 1:
                c.opacity *= G.opacity
            c.visible = c.visible and G.visible
        cont[i:i + 1] = G.children
        self.active_id = G.children[0].id if G.children else (cont[0].id if cont else None)
        self.commit("Bỏ nhóm")

    def toggle_clip(self):
        L = self.active
        if L is None:
            return
        cont = self.doc.container(L.id)
        if cont.index(L) == len(cont) - 1 and not L.clip:
            self.status("Lớp dưới cùng không thể clip")
            return
        L.clip = not L.clip
        self.commit("Clipping mask")

    def rasterize(self, L=None, quiet=False):
        L = L or self.active
        if L is None:
            return False
        if L.kind in ("text", "shape"):
            L.kind = "pixel"
            L.text = L.shape = None
            L.touch()
        elif L.kind == "fill":
            src, M = self._layer_pixels(L)
            L.kind, L.src, L.M = "pixel", src, M
            L.mask = None
            L.fill_color = L.gradient = None
            L.touch()
        elif L.kind == "photo":
            if self.item is None:
                return False
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                full = self._full_photo(self.item)
            finally:
                QApplication.restoreOverrideCursor()
            k = full.shape[1] / float(self.doc.photo_size[0])
            rgba = np.dstack([np.clip(full * 255 + 0.5, 0, 255).astype(np.uint8), np.full(full.shape[:2], 255, np.uint8)])
            c = cp.Layer(L.name + " (pixel)", "pixel", src=rgba, M=[L.M[0] / k, L.M[1] / k, L.M[2], L.M[3] / k, L.M[4] / k, L.M[5]])
            c.auto = "photo_px"
            if L.box:
                bx, by, bw, bh = L.box
                c.mask = {"img": np.full((max(1, int(round(bh))), max(1, int(round(bw)))), 255, np.uint8),
                          "x": int(round(bx)), "y": int(round(by)), "default": 0, "enabled": True}
            L.visible = False
            self._insert(c, above=L)
            if not quiet:
                self.commit("Rasterize ảnh")
            self.status("Đã tạo bản pixel của ảnh (lớp ảnh gốc được ẩn, vẫn cập nhật theo Develop)")
            return True
        elif L.is_group:
            self.status("Nhóm: dùng Gộp xuống / Gộp các lớp đang hiện")
            return False
        if not quiet:
            self.commit("Rasterize")
        return True

    def _merge(self, layers, name):
        ms = self._merge_scale()
        clones = [x.clone() for x in layers]
        canvas = cp.render(self.doc, ms, self.photo, self.photo_k, layers=clones)
        rgba = cp.unpremul_u8(canvas)
        nl = self._cropped_layer(rgba, [1 / ms, 0, 0, 0, 1 / ms, 0], name)
        if nl is None:
            nl = self._empty_layer(name)
        return nl

    def merge_down(self):
        """Ctrl+E: gộp với lớp bên dưới, hoặc gộp các lớp đang chọn."""
        Ls = self.picked()
        if not Ls:
            return
        if len(Ls) == 1:
            cont = self.doc.container(Ls[0].id)
            i = cont.index(Ls[0])
            if Ls[0].is_group and not self._has_photo(Ls[0]):       # một nhóm: gộp cả nhóm
                pass
            elif i == len(cont) - 1:
                self.status("Không có lớp bên dưới để gộp")
                return
            else:
                Ls = [Ls[0], cont[i + 1]]
        if any(self._has_photo(L) for L in Ls):
            self.status("Không gộp lớp ảnh chính (ảnh luôn lấy từ Develop). Rasterize ảnh trước, hoặc dùng Ctrl+Alt+Shift+E.")
            return
        B = Ls[-1]
        nl = self._merge(Ls, B.name)
        nl.clip = B.clip
        cont = self.doc.container(B.id)
        cont[cont.index(B)] = nl
        for L in Ls[:-1]:
            self.doc.container(L.id).remove(L)
        self.active_id, self.picks = nl.id, set()
        self.commit("Gộp lớp" if len(Ls) > 2 else "Gộp xuống")

    def stamp_selected(self):
        """Ctrl+Alt+E: bản gộp của các lớp đang chọn (một lớp: gộp với lớp dưới) đặt ngay phía trên, lớp cũ giữ nguyên."""
        Ls = self.picked()
        if not Ls:
            return
        if len(Ls) == 1 and not Ls[0].is_group:
            cont = self.doc.container(Ls[0].id)
            i = cont.index(Ls[0])
            Ls = cont[i:i + 2]
        with self.busy():
            nl = self._merge(Ls, self._name("Bản gộp"))
        if any(self._has_photo(L) for L in Ls):
            nl.auto = "photo_px"
        self._insert(nl, above=Ls[0])
        self.commit("Stamp")

    def stamp_visible(self):
        """Ctrl+Alt+Shift+E: ảnh gộp của mọi thứ đang hiện thành một lớp mới trên cùng, các lớp cũ giữ nguyên."""
        if not self._need_doc():
            return
        with self.busy():
            r = cp.unpremul_u8(cp.render(self.doc, 1.0, *self._photo_full_now()))
        L = cp.Layer(self._name("Gộp nhìn thấy"), "pixel", src=r)
        L.auto = "photo_px"
        self.doc.layers.insert(0, L)
        self.active_id, self.picks, self.mask_mode = L.id, set(), False
        self.commit("Stamp Visible")

    def merge_visible(self):
        if not self._need_doc():
            return
        d = self.doc
        vis = [L for L in d.layers if L.visible and L.kind != "photo" and
               not self._has_photo(L)]
        if len(vis) < 2:
            self.status("Cần ít nhất 2 lớp đang hiện (không tính ảnh chính)")
            return
        nl = self._merge(vis, "Đã gộp")
        i = d.layers.index(vis[0])
        for L in vis:
            d.layers.remove(L)
        d.layers.insert(min(i, len(d.layers)), nl)
        self.active_id, self.picks = nl.id, set()
        self.commit("Gộp các lớp đang hiện")

    # ------------------------------------------------------------ mask
    def add_mask(self, how):
        L = self.active
        if L is None or not self._need_doc():
            return
        d = self.doc
        if how in ("selection", "hide_selection") and self.sel is None:
            how = "reveal" if how == "selection" else "hide"
        if how == "reveal":
            m = {"img": np.full((1, 1), 255, np.uint8), "x": 0, "y": 0, "default": 255, "enabled": True}
        elif how == "hide":
            m = {"img": np.zeros((1, 1), np.uint8), "x": 0, "y": 0, "default": 0, "enabled": True}
        elif how == "selection":
            m = cp._trim_mask({"img": self.sel.copy(), "x": 0, "y": 0, "default": 0, "enabled": True})
        else:
            m = cp._trim_mask({"img": 255 - self.sel, "x": 0, "y": 0, "default": 255, "enabled": True})
        if L.mask is not None and L.mask.get("enabled", True):
            # đã có mask: nhân thêm
            old = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
            new = cp._mask_region(m, 1.0, 0, 0, d.w, d.h)
            m = cp._trim_mask({"img": (old * new * 255 + 0.5).astype(np.uint8), "x": 0, "y": 0,
                               "default": int(L.mask.get("default", 0) * m["default"] / 255), "enabled": True})
        L.mask = m
        L.touch()
        self.mask_mode = True
        self.commit("Thêm mask")

    def delete_mask(self):
        L = self.active
        if L is not None and L.mask is not None:
            L.mask = None
            L.touch()
            self.mask_mode = False
            self.commit("Xoá mask")

    def invert_mask(self):
        L = self.active
        if L is not None and L.mask is not None:
            m = L.mask
            L.mask = {**m, "img": 255 - m["img"], "default": 255 - m.get("default", 0)}
            L.touch()
            self.commit("Đảo mask")

    def toggle_mask(self):
        L = self.active
        if L is not None and L.mask is not None:
            L.mask = {**L.mask, "enabled": not L.mask.get("enabled", True)}
            L.touch()
            self.commit("Bật/tắt mask")

    def toggle_mask_mode(self):
        L = self.active
        if L is not None and L.mask is not None:
            self.mask_mode = not self.mask_mode
            self.refresh_panels()

    def apply_mask(self):
        L = self.active
        if L is None or L.mask is None:
            return
        if L.kind == "photo" or L.is_group or L.kind == "fill":
            self.status("Mask của lớp này luôn giữ dạng mask (không có pixel để áp)")
            return
        if not self.rasterize(L, quiet=True):
            return
        src = L.src.copy()
        h, w = src.shape[:2]
        d = self.doc
        full = cp._mask_region(L.mask, 1.0, 0, 0, d.w, d.h)
        mm = cv2.warpAffine(full, np.array([L.M[0:3], L.M[3:6]], np.float64), (w, h),
                            flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR, borderValue=L.mask.get("default", 0) / 255.0)
        src[..., 3] = (src[..., 3] * mm).astype(np.uint8)
        L.mask = None
        self._set_src(L, src)
        self.mask_mode = False
        self.commit("Áp mask")

    # ------------------------------------------------------------ hiệu ứng
    def layer_style(self, start=None):
        L = self.active
        if L is None or not self._editable(L, "thêm hiệu ứng"):
            return
        orig = [dict(e) for e in L.effects]
        BK = ("blend", "opacity", "fill", "channels", "blend_if")
        orig_b = {k: getattr(L, k) for k in BK}
        blending = dict(orig_b, group=L.is_group)
        holder = {}

        def preview(fx):
            L.effects = fx
            dlg = holder.get("dlg")
            b = dlg.blending() if dlg is not None else None
            if b:
                for k in BK:
                    setattr(L, k, b[k])
            L.touch()
            self.canvas.request(fast=True)
        dlg = LayerStyleDialog(orig, preview, self, start, blending)
        holder["dlg"] = dlg
        if dlg.exec():
            L.effects = dlg.effects()
            b = dlg.blending()
            for k in BK:
                setattr(L, k, b[k])
            L.touch()
            self.commit("Blending Options" if start == "blending" else "Layer Style")
        else:
            L.effects = orig
            for k in BK:
                setattr(L, k, orig_b[k])
            L.touch()
            self.canvas.request()

    def defringe(self):
        """Khử viền: thay màu ở mép bán trong suốt bằng màu bên trong (hết viền trắng / đen quanh vật cắt)."""
        L = self.active
        if L is None or not self._editable(L, "khử viền"):
            return
        if L.kind != "pixel" or L.src is None:
            self.status("Khử viền dùng cho lớp pixel (ảnh cắt nền dán vào)")
            return
        self._decontaminate(L)

    def clear_fx(self):
        L = self.active
        if L is not None and L.effects:
            L.effects = []
            L.touch()
            self.commit("Xoá Layer Style")
