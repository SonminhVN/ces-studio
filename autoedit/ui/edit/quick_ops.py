"""Thanh thao tác nhanh và menu chuột phải của EditModule (mixin)."""
from __future__ import annotations

import os

import cv2
import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox

from autoedit.design import compose as cp
from autoedit.ui.common.jobs import FnJob
from autoedit.ui.edit.controls import pick_save
from autoedit.ui.edit.layers_panel import LABEL_COLORS
from autoedit.ui.edit.taskbar import ColorAdjPopup


class QuickOpsMixin:
    """Thanh thao tác nhanh, xoá nền nhanh, thao tác lớp thêm, menu chuột phải."""

    # ============================================================ thanh thao tác nhanh
    def _is_image_layer(self, L):
        return L is not None and not L.is_group and L.kind in ("photo", "pixel")

    def _update_taskbar(self):
        tb = getattr(self, "taskbar", None)
        if tb is None:
            return
        mode = None
        if self.doc is not None and getattr(self.canvas, "tf", None) is None:
            if self.sel is not None:
                mode = "selection"
            elif self._is_image_layer(self.active):
                mode = "image"
        tb.set_mode(mode)

    def toggle_taskbar(self):
        self.taskbar.enabled_by_user = not self.taskbar.enabled_by_user
        self.taskbar.mode = "_"
        self._update_taskbar()
        self.status("Thanh thao tác nhanh: " + ("hiện" if self.taskbar.enabled_by_user else "ẩn (Xem → bật lại)"))

    def task_action(self, k):
        fn = {"remove_bg": self.quick_remove_bg, "subject_module": self.open_subject, "adjust_colors": self.quick_colors,
              "select_subject": self.select_subject,
              "mask": lambda: self.add_mask("selection" if self.sel is not None else "reveal"),
              "transform": self.free_transform, "style": self.layer_style,
              "sel_invert": self.invert_selection, "sel_mask": lambda: self.add_mask("selection"),
              "sel_layer": self.layer_via_copy, "sel_fill": lambda: self.fill(self.toolbar.swatch.fg),
              "sel_feather": self.feather_dialog, "sel_clear": self.deselect,
              "hide_bar": self.toggle_taskbar}.get(k)
        if fn:
            fn()

    def _fill_more_menu(self, m):
        L = self.active
        if self.sel is not None:
            m.addAction("Mở rộng vùng chọn...", lambda: self.modify_sel("expand"))
            m.addAction("Thu hẹp vùng chọn...", lambda: self.modify_sel("contract"))
            m.addAction("Viền vùng chọn (Stroke)...", self.stroke_selection)
            m.addAction("Crop theo vùng chọn", self.crop_to_selection)
            m.addSeparator()
        if L is not None:
            self._layer_actions(m, L, compact=True)

    def quick_remove_bg(self):
        """Xoá nền nhanh: ảnh chính -> lớp người tách nền (hiệu ứng mặc định, đặt trên cùng);
        lớp pixel / bản sao ảnh -> thêm mask chủ thể cho chính lớp đó."""
        from autoedit.ai import segment
        from autoedit.ui.edit.subject_dialog import DEFAULT_PRESET, preset_effects
        L = self.active
        d = self.doc
        if L is None or d is None or not self._is_image_layer(L):
            self.status("Chọn một lớp ảnh")
            return
        P = d.photo_layer()
        if L.kind == "photo":
            if self.photo is None:
                self.status("Chưa có ảnh chính (đợi ảnh dựng xong)")
                return
            seg = self._seg()
            params = {"smooth": 0, "shift": -1, "feather": 1, "contrast": 10, "others": True}
            a = segment.build(seg, None, True, -1, 1, 0, 10)
            if not a.any():
                self.status("Không tìm thấy người / chủ thể trong ảnh")
                return
            m = self._alpha_to_doc(a, L)
            mask = cp._trim_mask({"img": m, "x": 0, "y": 0, "default": 0, "enabled": True})
            if L is P:
                c = P.clone(new_id=True)
                c.name = "Người (tách nền)"
                c.visible, c.clip, c.opacity, c.fill, c.blend = True, False, 1.0, 1.0, "normal"
                c.mask = mask
                c.effects = preset_effects(DEFAULT_PRESET, max(d.w, d.h) / 1200.0)
                c.auto = dict(params, type="subject", preset=DEFAULT_PRESET, position="top")
                d.layers.insert(0, c)
                self.active_id = c.id
                self.mask_mode = False
                self.commit("Xoá nền nhanh")
                self.status("Đã tạo lớp “Người (tách nền)” trên cùng, có viền trắng + bóng đổ. "
                            "Kéo xuống dưới tỉ số / logo nếu cần; chỉnh kỹ: Tách người… (Ctrl+Alt+K)")
            else:                            # bản sao ảnh: mask chủ thể cho chính lớp
                L.mask = mask
                L.touch()
                self.commit("Xoá nền")
            return
        # lớp pixel: tách theo pixel của chính lớp
        if L.src is None or not self._editable(L, "xoá nền"):
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            src = L.src
            rgb = src[..., :3].astype(np.float32) / 255.0
            seg = segment.analyze(rgb)
            a = segment.build(seg, None, True, -1, 1, 0, 10)
        finally:
            QApplication.restoreOverrideCursor()
        if not a.any():
            self.status("Không tìm thấy người / chủ thể trong lớp")
            return
        a8 = (np.clip(cv2.resize(a, (src.shape[1], src.shape[0])), 0, 1) * 255 + 0.5).astype(np.uint8)
        a8 = np.minimum(a8, src[..., 3])
        m = cv2.warpAffine(a8, np.array([L.M[0:3], L.M[3:6]], np.float64), (d.w, d.h), flags=cv2.INTER_LINEAR)
        L.mask = cp._trim_mask({"img": m, "x": 0, "y": 0, "default": 0, "enabled": True})
        L.touch()
        self.commit("Xoá nền")
        self.status("Đã thêm mask chủ thể cho lớp (nền bị ẩn, không mất pixel — xoá mask để lấy lại)")

    def quick_colors(self):
        L = self.active
        if L is None or L.is_group or L.kind in ("adjust",):
            self.status("Chọn một lớp để chỉnh màu")
            return
        if L.locked:
            self.status("Lớp đang khoá")
            return
        orig = dict(L.color_adj) if L.color_adj else None
        pop = ColorAdjPopup(orig, f"Chỉnh màu — {L.name}", self)

        def changed(v):
            L.color_adj = {k: x for k, x in v.items() if x} or None
            L.touch()
            self.canvas.request(fast=True)

        def finished(v):
            if v is None:
                L.color_adj = orig
                L.touch()
                self.canvas.request()
                return
            L.color_adj = v or None
            L.touch()
            if (L.color_adj or None) != (orig or None):
                self.commit("Chỉnh màu lớp")
            else:
                self.canvas.request()
        pop.changed.connect(changed)
        pop.finished.connect(finished)
        pop.adjustSize()
        b = self.taskbar.button("adjust_colors") if self.taskbar.isVisible() else None
        if b is not None:
            g = b.mapToGlobal(b.rect().topLeft())
            pop.move(g.x() - pop.width() // 3, g.y() - pop.height() - 8)
        else:
            g = self.canvas.mapToGlobal(self.canvas.rect().center())
            pop.move(g.x() - pop.width() // 2, g.y() - pop.height() // 2)
        pop.show()
        self._color_pop = pop

    # ------------------------------------------------------------ thao tác lớp thêm
    def copy_style(self):
        L = self.active
        if L is None:
            return
        self._style_clip = {"effects": [dict(e) for e in L.effects], "blend": L.blend, "opacity": L.opacity,
                            "fill": L.fill, "blend_if": L.blend_if, "channels": L.channels}
        self.status("Đã copy Layer Style của “" + L.name + "”")

    def paste_style(self):
        L = self.active
        st = getattr(self, "_style_clip", None)
        if L is None or st is None or not self._editable(L, "dán style"):
            if st is None:
                self.status("Chưa copy Layer Style nào")
            return
        L.effects = [dict(e) for e in st["effects"]]
        for k in ("blend", "opacity", "fill", "blend_if", "channels"):
            v = st[k]
            if k == "blend" and v == "pass" and not L.is_group:
                v = "normal"
            setattr(L, k, v)
        L.touch()
        self.commit("Paste Layer Style")

    def rasterize_style(self):
        L = self.active
        if L is None or L.is_group or not L.effects or not self._editable(L, "rasterize style"):
            if L is not None and not L.effects:
                self.status("Lớp không có hiệu ứng")
            return
        ms = self._merge_scale()
        T = L.clone()
        T.visible, T.clip, T.opacity, T.blend = True, False, 1.0, "normal"
        canvas = cp.render(self.doc, ms, self.photo, self.photo_k, layers=[T])
        rgba = cp.unpremul_u8(canvas)
        nl = self._cropped_layer(rgba, [1 / ms, 0, 0, 0, 1 / ms, 0], L.name)
        if nl is None:
            return
        nl.opacity, nl.blend, nl.clip, nl.visible = L.opacity, L.blend, L.clip, L.visible
        nl.label = L.label
        cont = self.doc.container(L.id)
        cont[cont.index(L)] = nl
        self.active_id = nl.id
        self.commit("Rasterize Layer Style")

    def flatten_image(self):
        if not self._need_doc():
            return
        if QMessageBox.question(self, "Làm phẳng ảnh",
                                "Gộp TẤT CẢ lớp (kể cả ảnh chính) thành một lớp pixel?\n"
                                "Ảnh sẽ không còn tự cập nhật theo Develop. Có thể Undo.") != QMessageBox.Yes:
            return
        d = self.doc
        ms = self._merge_scale()
        if self.item is not None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                full = self._full_photo(self.item)
            finally:
                QApplication.restoreOverrideCursor()
            k = full.shape[1] / float(d.photo_size[0])
            canvas = cp.render(d, 1.0, full, k, layers=[x.clone() for x in d.layers])
            ms = 1.0
        else:
            canvas = cp.render(d, ms, self.photo, self.photo_k, layers=[x.clone() for x in d.layers])
        rgba = cp.unpremul_u8(canvas)
        nl = cp.Layer("Background", "pixel", src=rgba, M=[1 / ms, 0, 0, 0, 1 / ms, 0])
        P = d.photo_layer()
        keep = []
        if P is not None:         # giữ lớp ảnh chính (ẩn) để còn mốc vị trí ảnh
            P.visible = False
            P.mask = None
            keep = [P]
        d.layers = [nl] + keep
        self.active_id = nl.id
        self.commit("Làm phẳng ảnh")

    def cleanup_layers(self):
        if not self._need_doc():
            return
        d = self.doc
        n = 0

        def empty(L):
            if L.is_group:
                return not L.children
            if L.kind == "pixel":
                return L.src is None or not L.src[..., 3].any()
            return False

        def clean(lst):
            nonlocal n
            out = []
            for L in lst:
                if L.is_group:
                    L.children = clean(L.children)
                if empty(L):
                    n += 1
                    continue
                out.append(L)
            return out
        d.layers = clean(d.layers)
        if n:
            if self.active is None:
                self.active_id = d.layers[0].id if d.layers else None
            self.commit("Dọn lớp")
        self.status(f"Đã xoá {n} lớp trống" if n else "Không có lớp trống")

    def collapse_groups(self, open_=False):
        if self.doc is None:
            return
        for L, _ in self.doc.walk():
            if L.is_group:
                L.open = open_
        self.refresh_panels()

    def set_label(self, key):
        if self.active is None:
            return
        for L in self.picked():
            L.label = key
        self.commit("Màu nhãn lớp")

    def text_align(self, al):
        L = self.active
        if L is not None and L.kind == "text":
            self.update_text({"align": al})

    def toggle_visible(self):
        L = self.active
        if L is not None:
            self.set_visible(L.id, not L.visible)

    def export_layer(self, quick=True):
        L = self.active
        if L is None or self.doc is None or self.item is None:
            return
        base = os.path.splitext(self.item.name)[0] + "_" + "".join(ch if ch.isalnum() else "_" for ch in L.name)[:40]
        if quick:
            folder = os.path.join(os.path.dirname(self.item.path), "layers")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, base + ".png")
        else:
            path = pick_save(self, "Xuất lớp", "PNG (*.png);;JPEG (*.jpg)", base + ".png")
            if not path:
                return
            if not os.path.splitext(path)[1]:
                path += ".png"
        doc = self.doc.clone()
        T = doc.find(L.id)
        it = self.item

        def fn():
            full = self._full_photo(it)
            k = full.shape[1] / float(doc.photo_size[0])
            canvas = cp.render(doc, 1.0, full, k, layers=[T])
            rgba = cp.unpremul_u8(canvas)
            ys, xs = np.nonzero(rgba[..., 3])
            if len(xs):
                rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            if path.lower().endswith((".jpg", ".jpeg")):
                a = rgba[..., 3:4].astype(np.float32) / 255
                rgb = (rgba[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
                Image.fromarray(rgb).save(path, quality=95)
            else:
                Image.fromarray(rgba).save(path, compress_level=3)
            cp.clear_cache()
            return path
        self.status("Đang xuất lớp...")
        self.xpool.start(FnJob(0, fn, self.xsig, "layer"))

    def _layer_actions(self, m, L, compact=False):
        """Các mục thao tác theo loại lớp (dùng cho menu chuột phải và nút Thêm của thanh nhanh)."""
        d = self.doc
        img = self._is_image_layer(L)
        if img:
            m.addAction("Xoá nền nhanh (tách chủ thể)", self.quick_remove_bg)
            if L.kind == "photo":
                m.addAction("Tách người… (module)", self.open_subject)
                m.addAction("Chọn chủ thể", self.select_subject)
            m.addAction("Chỉnh màu nhanh…", self.quick_colors)
            if L.color_adj:
                m.addAction("Bỏ chỉnh màu nhanh", lambda: (setattr(L, "color_adj", None), L.touch(),
                                                          self.commit("Bỏ chỉnh màu lớp")))
            if L.kind == "photo" and L is d.photo_layer():
                pf = m.addMenu("Ảnh trong khung")
                pf.addAction("Phủ kín khung (cover)", lambda: self.photo_fit("cover"))
                pf.addAction("Vừa khung (contain)", lambda: self.photo_fit("contain"))
                pf.addAction("Về vị trí gốc", lambda: self.photo_fit("reset"))
            m.addSeparator()
        if L.kind == "text":
            ta = m.addMenu("Căn chữ")
            for k, n in (("left", "Trái"), ("center", "Giữa"), ("right", "Phải")):
                ta.addAction(n, lambda k=k: self.text_align(k))
            m.addAction("Rasterize chữ", self.rasterize)
            m.addSeparator()
        tf = m.addMenu("Transform")
        tf.addAction("Free Transform", self.free_transform)
        tf.addAction("Lật ngang", lambda: self.flip_layer(True))
        tf.addAction("Lật dọc", lambda: self.flip_layer(False))
        tf.addAction("Xoay 90° phải", lambda: self.rotate_layer(90))
        tf.addAction("Xoay 90° trái", lambda: self.rotate_layer(-90))
        ar = m.addMenu("Sắp xếp")
        ar.addAction("Lên trên cùng", lambda: self.arrange("front"))
        ar.addAction("Lên một lớp", lambda: self.arrange("up"))
        ar.addAction("Xuống một lớp", lambda: self.arrange("down"))
        ar.addAction("Xuống dưới cùng", lambda: self.arrange("back"))
        if compact:
            m.addSeparator()
            m.addAction("Blending Options…", lambda: self.layer_style("blending"))
            m.addAction("Layer Style…", self.layer_style)
            m.addAction("Nhân bản lớp", self.duplicate_layer)
            m.addAction("Xuất nhanh lớp ra PNG", lambda: self.export_layer(True))
            m.addAction("Xoá lớp", self.delete_layer)

    def layer_menu(self, gpos):
        """Menu chuột phải trong bảng Layers (theo bố cục Photoshop, mục tuỳ loại lớp)."""
        if self.doc is None:
            return
        L = self.active
        m = QMenu(self)
        m.addAction("Dọn lớp (xoá lớp trống)", self.cleanup_layers)
        m.addSeparator()
        m.addAction("Lớp mới…", self.new_layer)
        m.addAction("Nhóm mới", self.new_group)
        if L is not None:
            m.addAction("Nhân bản lớp…", self.duplicate_layer)
            m.addAction("Xoá lớp", self.delete_layer)
            m.addSeparator()
            m.addAction("Xuất nhanh lớp ra PNG", lambda: self.export_layer(True))
            m.addAction("Xuất lớp thành…", lambda: self.export_layer(False))
            m.addSeparator()
            m.addAction("Gộp xuống", self.merge_down)
        m.addAction("Gộp các lớp đang hiện", self.merge_visible)
        m.addAction("Làm phẳng ảnh", self.flatten_image)
        if L is None:
            m.exec(gpos)
            return
        m.addSeparator()
        m.addAction("Mở khoá lớp" if L.locked else "Khoá lớp", self.toggle_lock)
        m.addAction("Đổi tên lớp…", self.rename_dialog)
        m.addAction("Hiện lớp" if not L.visible else "Ẩn lớp", self.toggle_visible)
        m.addSeparator()
        m.addAction("Blending Options…", lambda: self.layer_style("blending"))
        m.addAction("Layer Style…", self.layer_style)
        m.addSeparator()
        m.addAction("Nhóm từ lớp (Ctrl+G)", self.group_layer)
        if L.is_group:
            m.addAction("Bỏ nhóm", self.ungroup)
        m.addAction("Thu gọn mọi nhóm", self.collapse_groups)
        m.addAction("Mở rộng mọi nhóm", lambda: self.collapse_groups(True))
        m.addSeparator()
        m.addAction("Bỏ Clipping Mask" if L.clip else "Tạo Clipping Mask", self.toggle_clip)
        mk = m.addMenu("Layer Mask")
        if L.mask is None:
            mk.addAction("Hiện tất cả (mask trắng)", lambda: self.add_mask("reveal"))
            mk.addAction("Ẩn tất cả (mask đen)", lambda: self.add_mask("hide"))
            if self.sel is not None:
                mk.addAction("Mask từ vùng chọn", lambda: self.add_mask("selection"))
        else:
            mk.addAction("Đảo mask", self.invert_mask)
            mk.addAction("Tắt mask" if L.mask.get("enabled", True) else "Bật mask", self.toggle_mask)
            mk.addAction("Áp mask vào pixel", self.apply_mask)
            mk.addAction("Xoá mask", self.delete_mask)
        m.addSeparator()
        m.addAction("Copy Layer Style", self.copy_style)
        a = m.addAction("Paste Layer Style", self.paste_style)
        a.setEnabled(getattr(self, "_style_clip", None) is not None)
        m.addAction("Xoá Layer Style", self.clear_fx).setEnabled(bool(L.effects))
        m.addSeparator()
        self._layer_actions(m, L)
        m.addSeparator()
        if L.kind in ("text", "shape", "fill", "photo"):
            m.addAction("Rasterize lớp", self.rasterize)
        m.addAction("Rasterize Layer Style", self.rasterize_style).setEnabled(bool(L.effects) and not L.is_group)
        m.addSeparator()
        cm = m.addMenu("Màu nhãn")
        cm.addAction("Không màu", lambda: self.set_label(None))
        for k, (n, _rgb) in LABEL_COLORS.items():
            cm.addAction(n, lambda k=k: self.set_label(k))
        m.exec(gpos)

    # ============================================================ menu chuột phải
    def canvas_menu(self, gpos, pt):
        m = QMenu(self)
        if self.sel is not None:
            m.addAction("Bỏ chọn", self.deselect)
            m.addAction("Đảo vùng chọn", self.invert_selection)
            m.addAction("Feather...", self.feather_dialog)
            m.addAction("Select and Mask...", self.select_and_mask)
            m.addAction("Transform Selection", self.transform_selection)
            m.addAction("Lấp theo xung quanh (Content-Aware Fill)", self.content_aware_fill)
            m.addSeparator()
            m.addAction("Lớp từ vùng chọn", self.layer_via_copy)
            m.addAction("Mask từ vùng chọn", lambda: self.add_mask("selection"))
            m.addAction("Tô màu chính", lambda: self.fill(self.toolbar.swatch.fg))
            m.addAction("Viền vùng chọn...", self.stroke_selection)
            m.addAction("Lưu vùng chọn...", self.save_selection)
            m.addSeparator()
        hit = self.canvas.hit_layer(*pt)
        if hit is not None:
            m.addAction(f"Chọn lớp “{hit.name}”", lambda: self.set_active(hit.id))
        m.addAction("Free Transform", self.free_transform)
        m.addAction("Layer Style...", self.layer_style)
        m.addAction("Nhân bản lớp", self.duplicate_layer)
        m.addAction("Xoá lớp", self.delete_layer)
        m.addSeparator()
        m.addAction("Dán", self.paste)
        m.addAction("Nhập PSD...", self.import_psd)
        m.exec(gpos)
