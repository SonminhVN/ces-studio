"""Khớp màu theo ảnh mẫu (trong panel Color Mixer của tab Develop).

Người dùng tạo "hồ sơ màu" từ bộ ảnh họ thấy hài lòng (đo 1 lần, lưu presets/match/<tên>.json), rồi bấm
"Khớp màu": với từng ảnh đang chọn, engine/colormatch.py giải Temp/Tint (+ Exposure nếu bật) và 24 thanh
HSL của Color Mixer sao cho màu ảnh gần hồ sơ nhất. Chạy ở luồng nền, ghi History như mọi thay đổi khác.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QThreadPool, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QMenu, QMessageBox,
                               QPushButton, QSpinBox, QToolButton)

from autoedit.engine import colormatch, core, develop as dv, raw
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.widgets import cap_label

HSL_NAMES = {"hue": "Hue", "sat": "Saturation", "lum": "Luminance"}      # ba mục của Color Mixer
IMG_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp") + raw.EXTS


def _crop_rgb(rgb, crop):
    if not crop:
        return rgb
    h, w = rgb.shape[:2]
    x, y, cw, ch = crop
    return rgb[int(y * h):max(int(y * h) + 1, int((y + ch) * h)), int(x * w):max(int(x * w) + 1, int((x + cw) * w))]


def match_photo(path, edit, crop, prof, cfg, cam, opts):
    """Chạy ở luồng nền: trả về dict các thanh mới cho một ảnh."""
    rgb = core.load_rgb(path, colormatch.SIDE)
    base = _crop_rgb(pipeline.base_auto(rgb, False, None, cfg, cam, edit), crop)
    return colormatch.match(base, edit, prof, strength=opts["strength"], wb=opts["wb"], hsl=opts["hsl"],
                            exposure=opts["exposure"])


class ColorMatchMixin:
    """Trộn vào DevelopTab. Cần: self.main, self.item, self.targets(), self._write, self._commit, self._show_value."""

    def _match_init(self):
        self.mpool = QThreadPool()
        self.mpool.setMaxThreadCount(2)
        self.msig = FnSignal()
        self.msig.done.connect(self._match_done)
        self._mgen = 0
        self._mleft = {}

    def _match_cfg(self):
        return self.main.cfg.setdefault("color_match", dict(core.DEFAULT_CONFIG["color_match"]))

    # ------------------------------------------------------------ giao diện
    def _build_match_box(self, p):
        """Khối Auto màu theo ảnh mẫu trong panel Color Mixer."""
        self._match_init()
        mc = self._match_cfg()
        p.caption("Khớp màu theo ảnh mẫu")
        r1 = QHBoxLayout()
        r1.setContentsMargins(6, 0, 6, 0)
        self.c_match = QComboBox()
        self.c_match.setToolTip("Hồ sơ màu: đo từ bộ ảnh mẫu bạn thấy ưng ý")
        self.c_match.activated.connect(lambda _i: self._match_save_opts())
        self.b_match_add = QToolButton()
        self.b_match_add.setText("+")
        self.b_match_add.setToolTip("Hồ sơ màu\nTạo hồ sơ mới từ ảnh mẫu, đổi tên hoặc xoá hồ sơ.")
        self.b_match_add.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(self.b_match_add)
        m.addAction("Tạo từ các file ảnh...", lambda: self._match_new("files"))
        m.addAction("Tạo từ một thư mục...", lambda: self._match_new("folder"))
        m.addAction("Tạo từ các ảnh đang chọn ở filmstrip", lambda: self._match_new("selected"))
        m.addSeparator()
        m.addAction("Mở thư mục hồ sơ", self._match_open_dir)
        m.addAction("Xoá hồ sơ đang chọn", self._match_delete)
        self.b_match_add.setMenu(m)
        self.b_match = QPushButton("Khớp màu")
        self.b_match.setToolTip("Tự chỉnh Temp / Tint và các kênh Color Mixer cho giống hồ sơ màu\n"
                                "(áp cho ảnh đang xem, hoặc tất cả ảnh đang chọn ở filmstrip)")
        self.b_match.clicked.connect(self.color_match)
        r1.addWidget(cap_label("Hồ sơ:"))
        r1.addWidget(self.c_match, 1)
        r1.addWidget(self.b_match_add)
        r1.addWidget(self.b_match)
        p.add_layout(r1)
        r2 = QHBoxLayout()
        r2.setContentsMargins(6, 0, 6, 2)
        self.k_match_wb = QCheckBox("WB")
        self.k_match_wb.setToolTip("Khớp cân bằng trắng (Temp / Tint) theo các vùng gần trung tính")
        self.k_match_hsl = QCheckBox("HSL")
        self.k_match_hsl.setToolTip("Khớp Hue / Saturation / Luminance của 8 kênh màu")
        self.k_match_exp = QCheckBox("Sáng")
        self.k_match_exp.setToolTip("Khớp cả độ sáng trung bình (Exposure)")
        self.s_match = QSpinBox()
        self.s_match.setRange(20, 100)
        self.s_match.setSuffix(" %")
        self.s_match.setToolTip("Mức khớp: 100% = giống hồ sơ nhất có thể, thấp hơn = nhẹ tay hơn")
        for k, key in ((self.k_match_wb, "wb"), (self.k_match_hsl, "hsl"), (self.k_match_exp, "exposure")):
            k.setChecked(bool(mc.get(key)))
            k.toggled.connect(lambda _on: self._match_save_opts())
            r2.addWidget(k)
        r2.addStretch(1)
        r2.addWidget(cap_label("Mức:"))
        self.s_match.setValue(int(mc.get("strength", 85)))
        self.s_match.valueChanged.connect(lambda _v: self._match_save_opts())
        r2.addWidget(self.s_match)
        p.add_layout(r2)
        self.reload_match_profiles()

    def reload_match_profiles(self, select=None):
        profs = colormatch.list_profiles(self.main.preset_dir)
        want = select or self._match_cfg().get("profile", "")
        self.c_match.clear()
        if not profs:
            self.c_match.addItem("(chưa có — bấm + để tạo)", "")
        for key, name in profs:
            self.c_match.addItem(("★ " if colormatch.is_builtin(key) else "") + name, key)
            if colormatch.is_builtin(key):
                self.c_match.setItemData(self.c_match.count() - 1, "Hồ sơ có sẵn của app", Qt.ToolTipRole)
        i = self.c_match.findData(want)
        self.c_match.setCurrentIndex(max(0, i))
        self.b_match.setEnabled(bool(profs))
        if hasattr(self, "preset_tree"):
            self.reload_dev_presets()          # nhóm "Có sẵn · Theo ảnh mẫu" ở panel Presets

    def _match_save_opts(self):
        mc = self._match_cfg()
        mc.update(profile=self.c_match.currentData() or "", wb=self.k_match_wb.isChecked(),
                  hsl=self.k_match_hsl.isChecked(), exposure=self.k_match_exp.isChecked(),
                  strength=self.s_match.value())
        self.main.save_cfg()

    # ------------------------------------------------------------ tạo / xoá hồ sơ
    def _match_new(self, how):
        if how == "files":
            paths, _ = QFileDialog.getOpenFileNames(self, "Chọn các ảnh mẫu có màu bạn ưng ý", "",
                                                    "Ảnh (" + " ".join("*" + e for e in IMG_EXT) + ")")
        elif how == "folder":
            d = QFileDialog.getExistingDirectory(self, "Chọn thư mục ảnh mẫu")
            paths = sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(IMG_EXT)) if d else []
        else:
            paths = [it.path for it in self.main.selected_items()]
        if not paths:
            if how == "selected":
                QMessageBox.information(self, "Hồ sơ màu", "Chưa chọn ảnh nào ở filmstrip.")
            return
        name, ok = QInputDialog.getText(self, "Hồ sơ màu mới", f"Tên hồ sơ ({len(paths)} ảnh mẫu):")
        name = "".join(ch for ch in (name or "").strip() if ch not in '\\/:*?"<>|')
        if not ok or not name:
            return
        if name in dict(colormatch.list_profiles(self.main.preset_dir, builtin=False)) and QMessageBox.question(
                self, "Hồ sơ màu", f"Đã có hồ sơ “{name}”. Ghi đè?") != QMessageBox.Yes:
            return
        self.b_match_add.setEnabled(False)
        self.main.statusBar().showMessage(f"Đang đo {len(paths)} ảnh mẫu cho hồ sơ “{name}”...")
        pdir = self.main.preset_dir
        self.mpool.start(FnJob(-1, lambda: colormatch.build_profile(paths, name, pdir), self.msig, name))

    def _match_open_dir(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        d = colormatch.profile_dir(self.main.preset_dir)
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def _match_delete(self):
        n = self.c_match.currentData()
        if not n:
            return
        if colormatch.is_builtin(n):
            QMessageBox.information(self, "Hồ sơ màu", "Hồ sơ có sẵn (★) đi kèm app, không xoá được.")
            return
        if QMessageBox.question(self, "Hồ sơ màu", f"Xoá hồ sơ “{n}”?") != QMessageBox.Yes:
            return
        try:
            colormatch.delete_profile(self.main.preset_dir, n)
        except OSError:
            pass
        self.reload_match_profiles()
        self._match_save_opts()

    # ------------------------------------------------------------ AUTO cân màu (không cần ảnh mẫu)
    def auto_mixer(self, parts=tuple(HSL_NAMES)):
        """Auto cho cả Color Mixer, hoặc riêng vài mục trong Hue / Saturation / Luminance."""
        it, m = self.item, self.main
        if not it:
            return
        auto, others = m.item_auto(it), [i for i in self.targets() if i is not it]
        try:
            got = pipeline.mix_job(it.path, it.edit, auto, m.target_for(it) if auto else None, m.cfg, m.cam_of(it), parts)
        except (OSError, ValueError) as e:
            m.statusBar().showMessage(f"Không đọc được {it.name}: {e}", 6000)
            return
        whole = len(parts) == len(HSL_NAMES)
        self._put_mixer(parts, got, "Auto", [it] if whole else None)
        if others and whole:                     # Auto Sync: mỗi ảnh được đo riêng
            m.quick_dev._run("mix", others, "Color Mixer Auto", manual=True)

    def reset_mixer(self, parts):
        if self.item:
            gone, e = set(colormatch.hsl_keys(parts)), self.item.edit or {}
            self._put_mixer(parts, {m: [r for r in e.get(m) or [] if r[0] not in gone] or None for m in ("auto_lum", "auto_mix")}, "Reset")

    def _put_mixer(self, parts, values, what, items=None):
        items = items or self.targets()
        self._write(items, values, drop=colormatch.hsl_keys(parts))
        e = self.item.edit or {}
        for k in set(self.rows) | set(self.mirrors):
            self._show_value(k, dv.get(e, k))
        self._load_color_rows()
        self._commit(items, f"Color Mixer: {what}" + ("" if len(parts) == 3 else " " + HSL_NAMES[parts[0]]))

    # ------------------------------------------------------------ khớp màu
    def match_targets(self):
        sel = self.main.selected_items()
        if self.item is not None and len(sel) > 1 and self.item in sel:
            return sel
        return [self.item] if self.item is not None else []

    def color_match(self, key=None, items=None):
        """Khớp màu theo hồ sơ `key` (mặc định: hồ sơ đang chọn ở Color Mixer) cho `items`
        (mặc định: ảnh đang xem, hoặc mọi ảnh đang chọn nếu chọn nhiều)."""
        if key is not None:
            i = self.c_match.findData(key)
            if i >= 0:
                self.c_match.setCurrentIndex(i)
                self._match_save_opts()
        key = self.c_match.currentData()
        items = items or self.match_targets()
        if not key or not items:
            return
        if self._mleft:
            self.main.statusBar().showMessage("Đang khớp màu, chờ xong lượt trước...", 3000)
            return
        try:
            prof = colormatch.load_profile(self.main.preset_dir, key)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Hồ sơ màu", f"Không đọc được hồ sơ “{key}”:\n{e}")
            return
        name = prof.get("name") or key
        opts = {"strength": self.s_match.value() / 100.0, "wb": self.k_match_wb.isChecked(),
                "hsl": self.k_match_hsl.isChecked(), "exposure": self.k_match_exp.isChecked()}
        if not (opts["wb"] or opts["hsl"] or opts["exposure"]):
            return
        self._mgen += 1
        self._mname, self._mopts = name, opts
        self._mleft = {it.path: it for it in items}
        self._mdone = []
        self.b_match.setEnabled(False)
        self.b_match.setText("Đang khớp...")
        cfg = self.main.cfg
        for it in items:
            edit = dict(it.edit or {})
            crop = it.crop
            cam = self.main.cam_of(it)
            self.mpool.start(FnJob(self._mgen, lambda p=it.path, e=edit, c=crop, cm=cam:
                                   match_photo(p, e, c, prof, cfg, cm, opts), self.msig, it.path))

    def _match_done(self, gen, res, tag):
        """Đo xong một ảnh theo ảnh mẫu (gen > 0), hoặc tạo xong hồ sơ màu (gen = -1)."""
        if gen == -1:                                    # xong tạo hồ sơ
            self.b_match_add.setEnabled(True)
            if isinstance(res, str):
                QMessageBox.warning(self, "Hồ sơ màu", f"Không tạo được hồ sơ:\n{res.splitlines()[0]}")
                self.main.statusBar().clearMessage()
                return
            self.reload_match_profiles(select=tag)
            self._match_save_opts()
            self.main.statusBar().showMessage(f"Đã tạo hồ sơ màu “{tag}” từ {res['n_images']} ảnh mẫu", 6000)
            return
        if gen != self._mgen or tag not in self._mleft:
            return
        it = self._mleft.pop(tag)
        if isinstance(res, dict):
            o = self._mopts
            drop = set(colormatch.HSL_KEYS) if o["hsl"] else set()
            self._write([it], {**res, "auto": False}, drop=drop)
            self._mdone.append(it)
        else:
            self.main.log(f"Khớp màu lỗi {os.path.basename(tag)}: {res.splitlines()[0]}")
        n = len(self._mdone) + len(self._mleft)
        self.main.statusBar().showMessage(f"Khớp màu “{self._mname}”: {len(self._mdone)}/{n}")
        if self._mleft:
            return
        self.b_match.setEnabled(True)
        self.b_match.setText("Khớp màu")
        if not self._mdone:
            return
        if self.item in self._mdone:
            e = self.item.edit or {}
            for k in set(self.rows) | set(self.mirrors):
                self._show_value(k, dv.get(e, k))
            self._quiet(self.b_auto, lambda: self.b_auto.setChecked(False))
            self.b_auto.setText("Tắt")
        self._commit(self._mdone, f"Khớp màu ảnh mẫu ({self._mname})")
        self.main.statusBar().showMessage(f"Đã khớp màu “{self._mname}” cho {len(self._mdone)} ảnh", 5000)

