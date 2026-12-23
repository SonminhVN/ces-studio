"""Auto màu của cửa sổ chính: đích màu (preset đã đo), bù màu theo máy, và ảnh nào được tự chỉnh màu / gắn logo khi xuất."""
from __future__ import annotations

import json
import os
from collections import OrderedDict

from autoedit.engine import colorprofile as cp
from autoedit.library.catalog import read_meta


class ColorMixin:
    """Trộn vào MainWindow."""

    def effective(self):
        """Tuỳ chọn xử lý đang áp dụng theo chế độ."""
        m = self.mode()
        if m == "full":
            return dict(color=self.k_color.isChecked(), logo=True)     # Auto màu: tắt sẵn, tích mới bật
        if m == "manual":
            return dict(color=False, logo=self.k_logo.isChecked())
        return dict(color=self.k_color.isChecked(), logo=self.k_logo.isChecked())

    def item_auto(self, it, opts=None):
        """Ảnh này có dùng auto màu theo mẫu không (nút Auto ở tab Develop ghi đè theo từng ảnh)."""
        opts = opts or self.effective()
        a = (it.edit or {}).get("auto")
        return bool(opts["color"]) if a is None else bool(a)

    def _ov(self, it, key, default):
        v = (it.edit or {}).get(key)
        return bool(default) if v is None else bool(v)

    def item_logo(self, it, opts=None):
        return self._ov(it, "logo", (opts or self.effective())["logo"])

    def target_for(self, it):
        """Đích màu cho ảnh: preset riêng của ảnh (nếu đặt) hoặc đích chung."""
        name = (it.edit or {}).get("preset")
        if name is None or name == (self.cfg["app"].get("preset") or ""):
            return self.get_target()
        key = json.dumps(self.target_key_for(it))
        cache = self.__dict__.setdefault("_item_targets", {})
        if key not in cache:
            c = json.loads(json.dumps(self.cfg))
            c["app"]["preset"] = name
            cache[key] = cp.resolve_target(c, self.preset_dir)
            if len(cache) > 8:
                cache.pop(next(iter(cache)))
        return cache[key]

    def target_key_for(self, it):
        name = (it.edit or {}).get("preset")
        if name is None:
            return cp.target_key(self.cfg, self.preset_dir)
        c = dict(self.cfg)
        c["app"] = dict(self.cfg["app"], preset=name)
        return cp.target_key(c, self.preset_dir)

    def get_target(self):
        key = cp.target_key(self.cfg, self.preset_dir)
        if self.target is None or key != self.target_key:
            self.target = cp.resolve_target(self.cfg, self.preset_dir)
            self.target_key = key
            name = self.cfg["app"].get("preset") or ""
            ref = self.cfg["app"].get("ref") or ""
            self.log("Đích màu: " + (f"preset '{name}'" if name and self.target.get("version") else
                                      f"ảnh mẫu {os.path.basename(ref)}" if ref else "mặc định"))
        return self.target

    # ------------------------------------------------------------ preset màu / hiệu chỉnh máy
    def reload_preset_combo(self):
        cur = self.cfg["app"].get("preset") or ""
        self.c_preset.blockSignals(True)
        self.c_preset.clear()
        self.c_preset.addItem("Mặc định", "")
        for n in cp.list_presets(self.preset_dir):
            self.c_preset.addItem(n, n)
        i = self.c_preset.findData(cur)
        self.c_preset.setCurrentIndex(max(0, i))
        self.c_preset.blockSignals(False)
        self.update_color_label()
        if hasattr(self, "develop_tab"):
            self.develop_tab.reload_color_list()

    def on_preset_combo(self):
        self.set_preset(self.c_preset.currentData() or "")

    def set_preset(self, name):
        if (self.cfg["app"].get("preset") or "") != name:
            self.cfg["app"]["preset"] = name
            self.save_cfg()
            self.log("Auto màu theo " + (f"preset '{name}'" if name else "màu mặc định"))
        self.target = None
        self.reload_preset_combo()
        self.color_changed()

    def on_cam_toggle(self, on):
        self.cfg.setdefault("camera_calib", {})["enabled"] = on
        self.on_cameras_changed(save_cfg=True)

    def on_cameras_changed(self, save_cfg=False):
        self.cams = cp.load_cameras(self.preset_dir)
        on = bool(self.cfg.get("camera_calib", {}).get("enabled", True))
        if self.k_cam.isChecked() != on:
            self.k_cam.blockSignals(True)
            self.k_cam.setChecked(on)
            self.k_cam.blockSignals(False)
        if save_cfg:
            self.save_cfg()
        self.update_color_label()
        self.color_changed()

    def color_changed(self):
        """Đích màu / hiệu chỉnh máy thay đổi -> dựng lại preview."""
        self.preview_cache = OrderedDict((k, v) for k, v in self.preview_cache.items() if k[0] != "edit")
        self.develop_tab.base_cache.clear()
        self.thumbs.edited.refresh()
        if self.in_edit():
            self.develop_tab.refresh()
        elif self.in_retouch():
            self.retouch_tab.ensure().refresh()
        elif self.in_export():
            self.export_tab.ensure().activate()
        elif self.show_edited:
            self.refresh_preview()
        self.update_info()

    def update_color_label(self):
        n = len([c for k, c in self.cams.get("cameras", {}).items() if c.get("enabled", True)])
        ref = self.cams.get("reference") or ""
        on = self.cfg.get("camera_calib", {}).get("enabled", True)
        self.l_color.setText(f"Máy chuẩn: {ref} · {n} máy đã hiệu chỉnh" + ("" if on else " (đang tắt)")
                             if ref else "Chưa hiệu chỉnh máy nào")

    def cam_matrix_for(self, camera):
        if not self.cfg.get("camera_calib", {}).get("enabled", True):
            return None
        return cp.camera_matrix(self.cams, camera)

    def cam_of(self, it):
        return self.cam_matrix_for(it.camera) if it else None

    def camera_of_path(self, path):
        if self.catalog:
            for it in self.model.items:
                if it.path == path:
                    return it.camera
        return read_meta(path).get("camera", "")
