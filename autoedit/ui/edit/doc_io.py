"""Nhập / xuất tệp của EditModule (mixin)."""
from __future__ import annotations

import os

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from autoedit.design import compose as cp
from autoedit.design import psd as psdlib
from autoedit.ui.common.jobs import FnJob
from autoedit.ui.edit.controls import pick_open, pick_save
from autoedit.ui.edit.dialogs import PsdImportDialog


class DocIOMixin:
    """Nhập PSD / ảnh, khung mẫu, xuất JPG / PNG / PSD."""

    # ============================================================ tệp
    def import_psd(self, path=None):
        if not self._need_doc():
            return
        path = path or pick_open(self, "Mở file Photoshop", "Photoshop (*.psd *.psb);;Tất cả (*)")
        if not path:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            p = psdlib.read(path)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Mở PSD", f"Không đọc được file:\n{e}")
            return
        QApplication.restoreOverrideCursor()
        p["_path"] = path
        n_sel = len(self.main.selected_items()) if self.main is not None else 1
        dlg = PsdImportDialog(p, path, n_sel, self)
        if not dlg.exec():
            return
        o = dlg.options()
        if o["mode"] == "frame" and o["slot"] is not None:
            for it, rec in dlg.items:
                if id(rec) == o["slot"]:
                    rec["_slot"] = True
                    it.setCheckState(0, Qt.Checked)
        tree = dlg.selected_tree()
        self.import_psd_tree(p, tree, o)

    def import_psd_tree(self, p, tree, o):
        """Áp lớp PSD (cây đã lọc) theo tuỳ chọn o lên ảnh hiện tại (và các ảnh đang chọn nếu o['all'])."""
        q = dict(p, layers=tree)
        name = os.path.splitext(os.path.basename(p.get("_path", "PSD")))[0]
        targets = [self.item]
        if o.get("all") and self.main is not None:
            targets += [it for it in self.main.selected_items() if it is not self.item]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for it in targets:
                cur = it is self.item
                doc = self.doc if cur else self._doc_for(it)
                new = self._psd_into(doc, q, o, name)
                if cur:
                    self.doc = new
                    if o["mode"] == "frame":
                        self.active_id = new.layers[0].id if new.layers else None
                        self.canvas.fit_view()
                    self.commit("Nhập PSD: " + name)
                else:
                    self._save_doc(it, new)
        finally:
            QApplication.restoreOverrideCursor()
        if len(targets) > 1:
            self.status(f"Đã áp “{name}” cho {len(targets)} ảnh")

    def _psd_into(self, doc, q, o, name):
        W, H = q["width"], q["height"]
        if o["mode"] == "frame":
            pw, ph = doc.photo_size
            slot = "flag" if o.get("slot") is not None else None
            new = cp.build_from_template(q, pw, ph, "psd_canvas", slot=slot, fit=o.get("slot_fit", "cover"))
            # giữ màu nền xuất
            new.bg = doc.bg
            return new
        if o["mode"] == "merged":
            layers = [cp.merged_layer(q, name)]
        else:
            layers, _ = cp.from_psd(q, keep_text=o.get("keep_text", True))
            if not layers:
                return doc
        fit = o.get("fit", "cover")
        if fit in ("cover", "contain", "stretch"):
            A = cp.fit_matrix(W, H, (0, 0, doc.w, doc.h), fit)
        elif fit == "width":
            s = doc.w / float(W)
            A = [s, 0, 0, 0, s, (doc.h - H * s) / 2]
        else:
            A = [1, 0, 0, 0, 1, 0]
        if len(layers) == 1:
            G = layers[0]
        else:
            G = cp.Layer(name, "group")
            G.children = layers
        cp.transform_layer(G, A, doc.photo_size)
        new = doc if doc is self.doc else doc
        if doc is self.doc:
            self._insert(G, above=self._top_level(self.active))
        else:
            new.layers.insert(0, G)
        return new

    def _top_level(self, L):
        if L is None or self.doc is None:
            return None
        for c in self.doc.layers:
            if c.id == L.id or (c.is_group and any(x.id == L.id for x, _ in self.doc.walk(c.children))):
                return c
        return None

    def place_image(self, path=None):
        if not self._need_doc():
            return
        path = path or pick_open(self, "Chèn ảnh", "Ảnh (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.psd *.psb)")
        if not path:
            return
        if path.lower().endswith((".psd", ".psb")):
            self.import_psd(path)
            return
        from PIL import Image
        try:
            with Image.open(path) as im:
                rgba = np.asarray(im.convert("RGBA")).copy()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Chèn ảnh", f"Không mở được ảnh:\n{e}")
            return
        self._add_image_layer(rgba, os.path.splitext(os.path.basename(path))[0])

    def save_template(self):
        if not self._need_doc():
            return
        p = pick_save(self, "Lưu mẫu thiết kế", "Mẫu thiết kế (*.apd)", "mau_thiet_ke.apd")
        if not p:
            return
        if not p.lower().endswith(".apd"):
            p += ".apd"
        t = self.doc.clone()
        cp.drop_photo_pixels(t)
        cp.save(t, p)
        self.status(f"Đã lưu mẫu: {p}")

    def open_template(self, path=None):
        if not self._need_doc():
            return
        path = path or pick_open(self, "Mở mẫu thiết kế", "Mẫu thiết kế (*.apd)")
        if not path:
            return
        try:
            t = cp.load(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Mở mẫu", f"Không mở được:\n{e}")
            return
        pw, ph = self.doc.photo_size
        self.doc = cp.retarget(t, pw, ph, other=True)
        self.active_id = self.doc.layers[0].id if self.doc.layers else None
        self.canvas.fit_view()
        self.commit("Mở mẫu")

    def apply_to_selected(self):
        if not self._need_doc() or self.main is None:
            return
        others = [it for it in self.main.selected_items() if it is not self.item]
        if not others:
            self.status("Chọn thêm ảnh ở filmstrip (Ctrl/Shift+bấm) để áp thiết kế")
            return
        self.flush_save()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for it in others:
                pw, ph = self._photo_size(it)
                self._save_doc(it, cp.retarget(self.doc, pw, ph, other=True))
        finally:
            QApplication.restoreOverrideCursor()
        n = cp.drop_photo_pixels(self.doc.clone())
        self.status(f"Đã áp thiết kế cho {len(others)} ảnh khác" + (f" (bỏ {n} lớp sửa ảnh, vì chỉ đúng với ảnh này)" if n else ""))

    def clear_design(self):
        if self.item is None:
            return
        if QMessageBox.question(self, "Xoá thiết kế", "Xoá toàn bộ lớp thiết kế của ảnh này và về ảnh gốc từ Develop?") \
                != QMessageBox.Yes:
            return
        pw, ph = self._photo_size(self.item)
        self.doc = cp.new_document(pw, ph)
        self.active_id = self.doc.layers[0].id
        self.canvas.fit_view()
        self.commit("Xoá thiết kế")
        self.flush_save()

    def export_jpg(self):
        if self.item is None or self.main is None:
            return
        self.flush_save()
        self.main.export_items([self.item], force=True)
        self.status("Đang xuất JPG (kèm thiết kế)...")

    def export_selected(self):
        if self.main is None:
            return
        self.flush_save()
        items = self.main.selected_items()
        self.main.export_items(items, force=True)
        self.status(f"Đang xuất {len(items)} ảnh...")

    def export_psd(self):
        if self.item is None or self.doc is None:
            return
        base = os.path.splitext(self.item.name)[0]
        p = pick_save(self, "Xuất PSD nhiều lớp", "Photoshop (*.psd)", base + "_edit.psd")
        if not p:
            return
        if not p.lower().endswith(".psd"):
            p += ".psd"
        lost = cp.psd_dropped(self.doc)
        if lost and not self.ask_yes("Xuất PSD", "Photoshop không có loại lớp chỉnh màu tương ứng với: " + ", ".join(lost) +
                                     ".\nCác lớp này sẽ không có trong file PSD (JPG / PNG thì vẫn đủ). Vẫn xuất?"):
            return
        self._export_bg(p, "psd")

    def export_png(self):
        if self.item is None or self.doc is None:
            return
        base = os.path.splitext(self.item.name)[0]
        p = pick_save(self, "Xuất PNG", "PNG (*.png)", base + "_edit.png")
        if not p:
            return
        if not p.lower().endswith(".png"):
            p += ".png"
        self._export_bg(p, "png")

    def _export_bg(self, path, kind):
        doc = self.doc.clone()
        it = self.item
        self.status(f"Đang xuất {kind.upper()}...")

        def fn():
            full = self._full_photo(it)
            k = full.shape[1] / float(doc.photo_size[0])
            if kind == "psd":
                cp.export_psd(doc, path, full, k)
            else:
                rgba = cp.unpremul_u8(cp.render(doc, 1.0, full, k))
                Image.fromarray(rgba).save(path, compress_level=3)
            cp.clear_cache()
            return path
        self.xpool.start(FnJob(0, fn, self.xsig, kind))

    def _job_done(self, _gen, res, kind):
        if isinstance(res, str) and not os.path.isfile(res):
            self.status(f"Lỗi xuất {kind}: " + res.splitlines()[0])
            if self.main is not None:
                self.main.log(f"LỖI xuất {kind}: {res}")
        else:
            self.status(f"Đã xuất {res}")
            if self.main is not None:
                self.main.log(f"Edit: đã xuất {res}")
