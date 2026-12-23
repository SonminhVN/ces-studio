"""Tab Develop: nhập preset Lightroom và đọc thiết lập Lightroom kèm ảnh.

LrImportMixin được DevelopTab kế thừa. Phần đọc file nằm ở engine/lrpreset.py, tải thêm bộ preset ở get_more.py."""
from __future__ import annotations

import json
import os
from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox

from autoedit.engine import develop as dv, lrpreset
from autoedit.paths import read_json

FILTER = ("Preset Lightroom (*.xmp *.lrtemplate *.zip *.dng);;Ảnh đã chỉnh trong Lightroom (*.jpg *.jpeg *.tif *.tiff *.dng);;"
          "Tất cả (*.*)")


def safe_name(s, fallback):
    s = "".join("-" if ch in '\\/:' else ch for ch in str(s) if ch not in '*?"<>|' and ord(ch) >= 32).strip(" .")[:80].strip()
    return s or fallback


def write_preset(folder, name, data):
    """Ghi preset vào thư mục; trùng tên mà khác nội dung thì thêm số. -> đường dẫn"""
    os.makedirs(folder, exist_ok=True)
    n = 1
    while True:
        path = os.path.join(folder, (name if n == 1 else f"{name} {n}") + ".json")
        if not os.path.exists(path):
            break
        try:
            if read_json(path) == data:
                return path
        except (OSError, ValueError):
            pass
        n += 1
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


class LrImportMixin:
    # ------------------------------------------------------------ nút ở đầu panel Presets
    def preset_import_menu(self):
        m = QMenu(self)
        m.addAction("Nhập preset Lightroom (.xmp, .lrtemplate, .zip, .dng)...").triggered.connect(self.import_lr_files)
        m.addAction("Nhập cả thư mục preset...").triggered.connect(self.import_lr_folder)
        m.addAction("Áp thiết lập Lightroom có sẵn trong ảnh đang chọn").triggered.connect(self.read_lr_settings)
        m.addSeparator()
        m.addAction("Get more: tải thêm bộ preset miễn phí...").triggered.connect(self.get_more)
        m.exec(QCursor.pos())

    def get_more(self):
        from autoedit.ui.develop.get_more import GetMoreDialog
        d = GetMoreDialog(self)
        d.exec()
        d.deleteLater()

    # ------------------------------------------------------------ nhập preset
    def import_lr_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Nhập preset Lightroom", self.main.cfg["app"].get("lr_dir", ""), FILTER)
        self.import_lr(paths)

    def import_lr_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa preset Lightroom", self.main.cfg["app"].get("lr_dir", ""))
        self.import_lr([d] if d else [])

    def import_lr(self, paths, quiet=False):
        """Nhập preset từ file / thư mục -> số preset. quiet: không hiện bảng kết quả."""
        if not paths:
            return 0
        self.main.cfg["app"]["lr_dir"] = os.path.dirname(paths[0])
        self.main.save_cfg()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            found, bad = lrpreset.scan(paths)
            groups, err = Counter(), ""
            for f in found:
                folder = safe_name(f.folder, "Lightroom")
                try:
                    f.keep()
                    write_preset(os.path.join(self.dev_dir(), folder), safe_name(f.name, "Preset"),
                                 {"groups": f.groups, "edit": f.edit, "source": "lightroom", "notes": f.notes})
                except OSError as e:
                    err = str(e)
                    break
                groups[folder] += 1
        finally:
            QApplication.restoreOverrideCursor()
        n = sum(groups.values())
        self.presets_changed()
        self.main.log(f"Nhập preset Lightroom: {n} preset, bỏ qua {len(bad)} file")
        if not quiet:
            self._import_report(n, groups, Counter(x for f in found for x in f.notes), bad, err)
        return n

    def _import_report(self, n, groups, notes, bad, err):
        t = [f"Đã nhập {n} preset vào panel Presets." if n else "Không nhập được preset nào."]
        if groups:
            names = list(groups.items())
            t.append("Nhóm: " + ", ".join(f"{k} ({v})" for k, v in names[:8]) + (f" và {len(names) - 8} nhóm nữa" if len(names) > 8 else ""))
        if notes:
            t.append("Phần Lightroom có mà app không đọc được, đã bỏ qua:\n"
                     + "\n".join(f"  •  {k}: {v} preset" for k, v in notes.most_common(8)))
        if bad:
            t.append(f"Bỏ qua {len(bad)} file:\n" + "\n".join(f"  •  {a}: {b}" for a, b in bad[:8]) + ("\n  •  ..." if len(bad) > 8 else ""))
        if err:
            t.append("Dừng giữa chừng: " + err)
        (QMessageBox.information if n else QMessageBox.warning)(self, "Nhập preset Lightroom", "\n\n".join(t))

    def presets_changed(self):
        """Danh sách preset vừa đổi: cập nhật cây preset, ô Profile và các ô chọn preset ở tab Culling."""
        self.reload_dev_presets()
        self.fill_profiles(self.c_profile.currentData())
        self.main._fill_ingest_preset()

    # ------------------------------------------------------------ thiết lập Lightroom kèm ảnh
    def read_lr_settings(self):
        """Đọc thiết lập Lightroom có trong ảnh hoặc file .xmp cạnh ảnh, rồi áp cho các ảnh đang chọn."""
        items = self.main.selected_items() or ([self.item] if self.item else [])
        done, baked, none, notes = [], [], 0, Counter()
        for it in items:
            f = lrpreset.read_photo(it.path)
            if f is None:
                none += 1
            elif f.applied:
                baked.append(it)
            else:
                f.keep()
                ov = dv.overrides(it.edit)
                it.edit = {**self._merge_preset(it.edit, f.edit, f.groups), **ov}
                notes.update(f.notes)
                done.append((it, f.crop))
        if done:
            its = [it for it, _c in done]
            self.main._set_crops([(it, c) for it, c in done if c])
            self._push_history(its, "Thiết lập Lightroom")
            self.editChanged.emit(its)
            self.refresh()
        self.main.log(f"Thiết lập Lightroom: áp {len(done)} ảnh, {len(baked)} ảnh đã xuất kèm màu, {none} ảnh không có")
        t = []
        if done:
            t.append(f"Đã áp thiết lập Lightroom cho {len(done)} ảnh.")
        if notes:
            t.append("Không đọc được: " + ", ".join(notes) + ".")
        if baked:
            t.append(f"{len(baked)} ảnh được Lightroom xuất ra với màu đã nằm sẵn trong ảnh, nên không áp thêm lần nữa. "
                     "Muốn dùng màu đó cho ảnh khác, chọn “Nhập preset Lightroom...” rồi mở chính file ảnh này.")
        if none:
            t.append(f"{none} ảnh không kèm thiết lập Lightroom.")
        if baked or none or notes or not items:
            QMessageBox.information(self, "Thiết lập Lightroom", "\n\n".join(t) or "Chưa chọn ảnh nào.")
        return len(done)
