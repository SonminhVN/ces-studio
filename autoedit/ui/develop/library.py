"""Tab Develop, phần thư viện: History, Snapshots, Presets (xem trước ở Navigator), Copy / Paste / Sync.

LibraryMixin được DevelopTab kế thừa."""
from __future__ import annotations

import copy
import html
import json
import os
import time
from collections import namedtuple

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QInputDialog, QListWidget, QListWidgetItem, QMenu, QMessageBox, QTreeWidget, QTreeWidgetItem

from autoedit.engine import automask, colormatch, develop as dv, skintone
from autoedit.library import pipeline
from autoedit.paths import asset, read_json
from autoedit.ui.common.jobs import FnJob
from autoedit.ui.develop.copy_dialog import DEFAULT_SYNC, GroupDialog  # noqa: F401  (GroupDialog: code / test cũ gọi library.GroupDialog)
from autoedit.ui.common.widgets import rgb_to_qimage as to_qimage

NAV_SIDE = 320
HIST_MAX = 40          # số bước History giữ cho mỗi ảnh
RECENT_MAX = 10        # số ảnh đã chỉnh gần đây nhớ cho Sync gần nhất / trước đó
RecentEdit = namedtuple("RecentEdit", "path name edit")

FOLDER_ROLE = Qt.UserRole + 1        # dòng nhóm trong cây preset: tên thư mục con của presets/develop
MATCH_GROUP = "Có sẵn · Theo ảnh mẫu"     # hồ sơ khớp màu (engine/colormatch.py) hiện như preset

BUILTIN_PRESETS = {
    "Màu": {
        "Tươi sáng": {"vibrance": 25.0, "clarity": 10.0, "contrast": 10.0},
        "Ấm áp": {"temp": 15.0, "vibrance": 10.0},
        "Mát": {"temp": -12.0, "tint": 3.0},
        "Matte (phim mờ)": {"curve_rgb": [[0, 28], [64, 66], [192, 190], [255, 240]], "contrast": -10.0,
                            "saturation": -10.0},
        "Tương phản cao": {"contrast": 35.0, "clarity": 15.0, "blacks": -10.0, "whites": 10.0},
    },
    "Đen trắng": {
        "Tương phản cao": {"bw": True, "contrast": 40.0, "clarity": 20.0, "blacks": -15.0},
        "Mềm": {"bw": True, "contrast": -10.0, "highlights": -20.0, "shadows": 15.0},
        "Phim cổ": {"bw": True, "cg_shadow_h": 230.0, "cg_shadow_s": 12.0, "cg_high_h": 40.0,
                    "cg_high_s": 10.0, "grain_amount": 25.0},
    },
    "Chân dung": {
        "Da mịn": {"texture": -20.0, "clarity": -10.0, "vibrance": 10.0},
        "Sáng da": {"exposure": 0.2, "shadows": 20.0, "lum_orange": 15.0, "sat_orange": -8.0},
    },
    "Thể thao / sự kiện": {
        "Nét & rực": {"clarity": 25.0, "texture": 15.0, "vibrance": 20.0, "sharp_amount": 50.0, "dehaze": 5.0},
        # Màu của album bóng đá đêm đã chỉnh ưng ý, giải ra thanh kéo trên ảnh gốc chụp sân đèn LED: cỏ từ xanh ngọc về xanh lá, xanh lam trầm.
        # Không đặt sáng tối: bấm kèm AI Auto Tone, phần đó cũng học từ cùng album
        "Sân cỏ đêm": {"hue_orange": -6.0, "hue_yellow": 14.0, "hue_green": -32.0, "hue_aqua": 4.0, "hue_blue": 10.0, "sat_yellow": 8.0,
                       "sat_green": 28.0, "sat_blue": 6.0, "lum_green": 4.0, "lum_aqua": -4.0, "lum_blue": -4.0},
        "Sửa đèn trong nhà": {"highlights": -40.0, "shadows": 30.0, "whites": 10.0, "blacks": -10.0,
                              "nr_lum": 20.0, "nr_color": 25.0},
    },
    "Hiệu ứng": {
        "Vignette nhẹ": {"vig_amount": -20.0},
        "Vignette mạnh": {"vig_amount": -45.0, "vig_feather": 70.0},
        "Hạt phim": {"grain_amount": 30.0, "grain_size": 30.0, "grain_rough": 60.0},
    },
}



def _bundled():
    """Gói preset giấy phép mở (MIT, CC0) kèm sẵn trong app: assets/packs/the_thao.json (giấy phép nằm trong file).
    Khoá thuộc nhóm của preset mà preset không đặt thì ghi giá trị mặc định, để ảnh ra giống nhau dù trước đó đã chỉnh gì."""
    try:
        pk = read_json(asset("packs/the_thao.json"))
    except (OSError, ValueError):
        return
    BUILTIN_PRESETS[pk["title"]] = {
        p["name"]: {**{k: dv.get({}, k) for g in p["groups"] for k in dv.item_keys(g)}, **p["edit"]} for p in pk["presets"]}


_bundled()

# ================================================================== hộp chọn nhóm (copy / sync / preset)

PRESET_GROUPS = [g for g in DEFAULT_SYNC if g != "treatment"]


class _PresetTree(QTreeWidget):
    hovered = Signal(object)          # item hoặc None
    dropped = Signal(list)            # file / thư mục kéo từ ngoài vào

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setMouseTracking(True)
        self.itemEntered.connect(lambda it, _c: self.hovered.emit(it))
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        e.setAccepted(e.mimeData().hasUrls())

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        e.acceptProposedAction()
        if paths:
            QTimer.singleShot(0, lambda: self.dropped.emit(paths))      # để cửa sổ nguồn kết thúc thao tác kéo trước

    def leaveEvent(self, e):
        self.hovered.emit(None)
        super().leaveEvent(e)


class _HoverList(QListWidget):
    hovered = Signal(object)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.itemEntered.connect(self.hovered.emit)

    def leaveEvent(self, e):
        self.hovered.emit(None)
        super().leaveEvent(e)




class LibraryMixin:
    # ============================================================ History / Snapshots
    @staticmethod
    def _state(it, label):
        e = dict(it.edit or {})
        if e.get("flicker") and e["flicker"] == (it.extra.get("flicker") or {}).get("fix"):
            del e["flicker"]                                # số đo nháy đèn (vài KB) đã có sẵn ở ảnh: không chép vào từng bước
        return {"l": label, "e": copy.deepcopy(e), "c": list(it.crop) if it.crop else None, "t": time.time()}

    def _state_edit(self, it, e):
        """Thiết lập của một bước History / Snapshot, kèm lại số đo nháy đèn."""
        e = copy.deepcopy(e or {})
        return self.main.flicker.with_fix(it, e) if e.get("flicker_amt") else e

    def _ensure_history(self, it):
        if not it.extra.get("hist"):
            h = [{"l": "Nhập ảnh (Import)", "e": {}, "c": None, "t": time.time()}]
            if it.edit or it.crop:
                h.append(self._state(it, "Thiết lập hiện có"))
            it.extra["hist"] = h
            it.extra["hist_i"] = len(h) - 1

    def _sync_crop_history(self, it):
        """Ảnh vừa được crop ở nơi khác (Culling, cửa sổ xem lớn): ghi thành một bước, để Undo không trả về crop cũ."""
        h = it.extra["hist"]
        st = h[min(it.extra.get("hist_i", len(h) - 1), len(h) - 1)]
        if (st["c"] or None) != (list(it.crop) if it.crop else None):
            self._push_history([it], "Crop (Culling)")

    def _push_history(self, items, label):
        if self.item in items:
            self._remember(self.item)
        merge_key = label.rsplit(" ", 1)[0] if label[-1:].isdigit() else None   # "Exposure +0.50" -> "Exposure"
        for it in items:
            self._ensure_history(it)
            h = it.extra["hist"]
            i = it.extra.get("hist_i", len(h) - 1)
            del h[i + 1:]
            entry = self._state(it, label)
            # kéo cùng một thanh nhiều lần liền nhau -> gộp thành một bước (như LrC)
            if merge_key and len(h) > 1 and h[-1]["l"].rsplit(" ", 1)[0] == merge_key and \
                    time.time() - h[-1]["t"] < 1.5:
                h[-1] = entry
            else:
                h.append(entry)
            del h[:-HIST_MAX]
            it.extra["hist_i"] = len(h) - 1
        if self.item in items:
            self.refresh_history()

    def refresh_history(self):
        it = self.item
        self.hist_list.blockSignals(True)
        self.hist_list.clear()
        if it and it.extra.get("hist"):
            h = it.extra["hist"]
            cur = it.extra.get("hist_i", len(h) - 1)
            for i in range(len(h) - 1, -1, -1):
                li = QListWidgetItem(h[i]["l"])
                li.setData(Qt.UserRole, i)
                if i > cur:
                    li.setForeground(QColor("#6a6a6a"))
                self.hist_list.addItem(li)
                if i == cur:
                    self.hist_list.setCurrentItem(li)
        self.hist_list.blockSignals(False)

    def _go_history(self, i):
        it = self.item
        st = it.extra["hist"][i]
        it.extra["hist_i"] = i
        it.edit = self._state_edit(it, st["e"])
        it.crop = list(st["c"]) if st["c"] else None
        self.editChanged.emit([it])
        self.load_item(it)

    def _hist_clicked(self, li):
        self._go_history(li.data(Qt.UserRole))

    def undo(self):
        it = self.item
        if it and it.extra.get("hist"):
            i = it.extra.get("hist_i", len(it.extra["hist"]) - 1)
            if i > 0:
                self.main.log(f"Hoàn tác: {it.extra['hist'][i]['l']}")
                self._go_history(i - 1)

    def redo(self):
        it = self.item
        if it and it.extra.get("hist"):
            i = it.extra.get("hist_i", len(it.extra["hist"]) - 1)
            if i < len(it.extra["hist"]) - 1:
                self._go_history(i + 1)

    def clear_history(self):
        it = self.item
        if it:
            it.extra["hist"] = [self._state(it, "Lịch sử đã xoá")]
            it.extra["hist_i"] = 0
            self.refresh_history()

    def refresh_snapshots(self):
        self.snap_list.clear()
        if self.item:
            for i, s in enumerate(self.item.extra.get("snaps") or []):
                li = QListWidgetItem(s["n"])
                li.setData(Qt.UserRole, i)
                self.snap_list.addItem(li)

    def new_snapshot(self, name=None):
        it = self.item
        if not it:
            return
        if name is None:
            dflt = time.strftime("%d/%m/%Y %H:%M:%S")
            name, ok = QInputDialog.getText(self, "Snapshot", "Tên snapshot:", text=dflt)
            if not ok:
                return
            name = name or dflt
        s = self._state(it, name)
        it.extra.setdefault("snaps", []).append({"n": name, "e": s["e"], "c": s["c"]})
        self.refresh_snapshots()
        self._mark_dirty()

    def _mark_dirty(self):
        if self.main.catalog:
            self.main.catalog.dirty = True

    def _snap_clicked(self, li):
        it = self.item
        s = it.extra["snaps"][li.data(Qt.UserRole)]
        it.edit = self._state_edit(it, s["e"])
        it.crop = list(s["c"]) if s["c"] else None
        self._push_history([it], f"Snapshot: {s['n']}")
        self.editChanged.emit([it])
        self.load_item(it)

    def _snap_menu(self, pos):
        li = self.snap_list.itemAt(pos)
        if li is None:
            return
        i = li.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Cập nhật bằng thiết lập hiện tại").triggered.connect(lambda: self._snap_update(i))
        m.addAction("Đổi tên...").triggered.connect(lambda: self._snap_rename(i))
        m.addAction("Xoá").triggered.connect(lambda: self._snap_delete(i))
        m.exec(self.snap_list.mapToGlobal(pos))

    def _snap_update(self, i):
        s = self.item.extra["snaps"][i]
        st = self._state(self.item, s["n"])
        s["e"], s["c"] = st["e"], st["c"]
        self._mark_dirty()

    def _snap_rename(self, i):
        s = self.item.extra["snaps"][i]
        name, ok = QInputDialog.getText(self, "Snapshot", "Tên mới:", text=s["n"])
        if ok and name:
            s["n"] = name
            self.refresh_snapshots()
            self._mark_dirty()

    def _snap_delete(self, i):
        self.item.extra["snaps"].pop(i)
        self.refresh_snapshots()
        self._mark_dirty()

    # ============================================================ Presets
    def dev_dir(self):
        d = os.path.join(self.main.preset_dir, "develop")
        os.makedirs(d, exist_ok=True)
        return d

    def _user_presets(self):
        """{thư mục: {tên: đường dẫn}} các preset người dùng (presets/develop/[thư mục/]tên.json)."""
        out = {}
        base = self.dev_dir()
        for root, dirs, files in os.walk(base):
            dirs.sort()
            folder = os.path.relpath(root, base)
            folder = "Preset của tôi" if folder == "." else folder
            for f in sorted(files):
                if f.endswith(".json"):
                    out.setdefault(folder, {})[f[:-5]] = os.path.join(root, f)
        return out

    def reload_dev_presets(self):
        """Dựng lại cây preset: của app, bộ cài thêm, của người dùng."""
        t = self.preset_tree
        opened = {t.topLevelItem(i).text(0): t.topLevelItem(i).isExpanded() for i in range(t.topLevelItemCount())}
        t.clear()
        for folder, items in BUILTIN_PRESETS.items():
            top = QTreeWidgetItem([f"Có sẵn · {folder}"])
            for name, e in items.items():
                ch = QTreeWidgetItem([name])
                ch.setData(0, Qt.UserRole, {"builtin": True, "edit": e, "name": name})
                top.addChild(ch)
            t.addTopLevelItem(top)
        profs = colormatch.list_profiles(self.main.preset_dir)
        if profs:
            top = QTreeWidgetItem([MATCH_GROUP])
            top.setToolTip(0, "Khớp màu theo bộ ảnh mẫu (tính riêng cho từng ảnh, xem Color Mixer)")
            for key, name in profs:
                ch = QTreeWidgetItem([name])
                ch.setToolTip(0, "Khớp màu theo ảnh mẫu: tự đặt Temp / Tint + Color Mixer cho từng ảnh đang chọn")
                ch.setData(0, Qt.UserRole, {"builtin": colormatch.is_builtin(key), "match": key, "name": name})
                top.addChild(ch)
            t.addTopLevelItem(top)
        more = QTreeWidgetItem(["＋  Get more..."])
        more.setForeground(0, QColor("#7fb2ff"))
        more.setToolTip(0, "Tải thêm bộ preset miễn phí")
        more.setData(0, Qt.UserRole, {"more": True})
        t.addTopLevelItem(more)
        for folder, items in (self._user_presets() or {"Preset của tôi": {}}).items():
            top = QTreeWidgetItem([folder])
            for name, path in items.items():
                ch = QTreeWidgetItem([name])
                ch.setData(0, Qt.UserRole, {"path": path, "name": name})
                top.addChild(ch)
            t.addTopLevelItem(top)
            top.setData(0, FOLDER_ROLE, folder)
            top.setExpanded(opened.get(folder, len(items) <= 40))
        self.reload_color_list()

    def reload_color_list(self):
        c = getattr(self.main, "c_preset", None)
        if c is None or not hasattr(self, "color_list"):
            return
        self.color_list.blockSignals(True)
        self.color_list.clear()
        for i in range(c.count()):
            self.color_list.addItem(c.itemText(i))
        self.color_list.setCurrentIndex(c.currentIndex())
        self.color_list.blockSignals(False)

    @staticmethod
    def _preset_data(d):
        """-> (edit, groups). groups None = chỉ ghi các khoá preset có (preset có sẵn)."""
        if d.get("match"):
            return None, None                  # khớp màu: tính riêng từng ảnh, không có thiết lập cố định
        if d.get("builtin"):
            return dict(d["edit"]), None
        try:
            with open(d["path"], encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return None, None
        if isinstance(raw, dict) and "edit" in raw and "groups" in raw:
            return dict(raw["edit"]), [g for g in raw["groups"] if dv.is_copy_item(g) and g != "crop"]
        return dict(raw), list(PRESET_GROUPS)        # định dạng cũ: dict thiết lập

    @staticmethod
    def _preset_scene(d):
        """Preset dành cho ảnh trong nhà thì ghi dấu vào ảnh, preset khác thì bỏ dấu cũ."""
        return {"scene": dv.scene_of(d.get("name"), os.path.basename(os.path.dirname(d.get("path") or "")))}

    @staticmethod
    def _merge_preset(cur, pe, groups):
        """Áp preset nhưng giữ các tuỳ chọn riêng của ảnh (auto màu, crop tự động, logo...)."""
        pe = {k: v for k, v in pe.items() if k not in dv.OVERRIDES}
        if not dv.get(pe, "skin_amt") > 0:          # preset không nói gì về da: phần da đang bật vẫn còn, FULL AUTO bấm trước hay sau đều được
            pe = {k: v for k, v in pe.items() if k not in skintone.KEYS} | {k: v for k, v in (cur or {}).items() if k in skintone.KEYS}
        if groups:
            return dv.merge(cur, pe, groups)        # các tuỳ chọn riêng (auto...) được _apply_preset giữ lại
        return dv.clean({**(cur or {}), **pe})

    def _find_preset(self, name):
        for items in self._user_presets().values():
            if name in items:
                return {"path": items[name], "name": name}
        for items in BUILTIN_PRESETS.values():
            if name in items:
                return {"builtin": True, "edit": items[name], "name": name}
        for key, pname in colormatch.list_profiles(self.main.preset_dir):
            if name == pname:
                return {"builtin": colormatch.is_builtin(key), "match": key, "name": pname}
        folder, sep, short = (name or "").rpartition(" · ")         # tên trùng ở nhiều nhóm: "nhóm · tên"
        if sep and folder == "Theo ảnh mẫu":
            return next(({"builtin": colormatch.is_builtin(k), "match": k, "name": n}
                         for k, n in colormatch.list_profiles(self.main.preset_dir) if n == short), None)
        if sep and short in (own := self._user_presets().get(folder, {})):
            return {"path": own[short], "name": short}
        if sep and short in (own := BUILTIN_PRESETS.get(folder.removeprefix("Có sẵn · "), {})):
            return {"builtin": True, "edit": own[short], "name": short}
        return None

    def _apply_preset(self, d, items):
        if d.get("match"):
            self._write(items, self._preset_scene(d))
            self.color_match(d["match"], items)
            return
        pe, groups = self._preset_data(d)
        if pe is None or not items:
            return
        for it in items:
            ov = dv.overrides(it.edit)
            it.edit = dv.clean({**self._merge_preset(it.edit, pe, groups), **ov, **self._preset_scene(d)})
        self._push_history(items, f"Preset: {d['name']}")
        self.editChanged.emit(items)
        self.refresh()
        self.main.log(f"Áp preset '{d['name']}' cho {len(items)} ảnh")

    def _preset_clicked(self, ti, _col=0):
        d = ti.data(0, Qt.UserRole)
        if d and d.get("more"):
            self.get_more()
        elif d:
            self._apply_preset(d, self.main.selected_items() or ([self.item] if self.item else []))

    def apply_dev_preset(self, name=None, items=None):
        """Áp preset theo tên (Quick Develop / cửa sổ xem lớn dùng) hoặc preset đang chọn trong cây."""
        if name is None:
            ti = self.preset_tree.currentItem()
            d = ti.data(0, Qt.UserRole) if ti else None
        else:
            d = self._find_preset(name)
        if not d or d.get("more"):
            self.main.log(f"Không thấy preset {name or ''}")
            return
        self._apply_preset(d, items or self.main.selected_items() or ([self.item] if self.item else []))

    def save_dev_preset(self):
        if not self.item:
            return
        d = GroupDialog("New Develop Preset — Tạo preset mới", ["treatment"] + PRESET_GROUPS, self, name_field=True,
                        ok_text="Create")
        d.e_folder.addItems(["Preset của tôi"] + [f for f in self._user_presets() if f != "Preset của tôi"])
        if not d.exec():
            return
        name = "".join(ch for ch in d.e_name.text() if ch not in '\\/:*?"<>|').strip()
        if not name:
            return
        folder = "".join(ch for ch in d.e_folder.currentText() if ch not in '\\/:*?"<>|.').strip()
        base = self.dev_dir() if folder in ("", "Preset của tôi") else os.path.join(self.dev_dir(), folder)
        self._write_preset(os.path.join(base, name + ".json"), [g for g in d.groups() if g != "crop"])
        self.reload_dev_presets()
        self.main.log(f"Đã lưu preset: {name}")

    def _write_preset(self, path, groups):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        e = {k: v for k, v in dv.subset(self.item.edit or {}, groups).items() if k not in dv.OVERRIDES}
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"groups": groups, "edit": e}, f, ensure_ascii=False, indent=1)

    def _preset_menu(self, pos):
        ti = self.preset_tree.itemAt(pos)
        d = ti.data(0, Qt.UserRole) if ti else None
        if d and d.get("more"):
            d = None
        m = QMenu(self)
        if d:
            m.addAction("Áp cho ảnh đang chọn").triggered.connect(lambda: self._preset_clicked(ti))
        if d and not d.get("builtin") and not d.get("match"):
            m.addAction("Cập nhật bằng thiết lập hiện tại").triggered.connect(lambda: self._preset_update(d))
            m.addAction("Xoá").triggered.connect(lambda: self._preset_delete(d))
        folder = ti.data(0, FOLDER_ROLE) if ti else None
        if folder and folder != "Preset của tôi":
            m.addAction(f"Xoá cả nhóm “{folder}”...").triggered.connect(lambda: self._preset_folder_delete(folder))
        m.addAction("Tạo preset mới...").triggered.connect(self.save_dev_preset)
        m.addAction("Nhập preset Lightroom...").triggered.connect(self.import_lr_files)
        m.addAction("Get more...").triggered.connect(self.get_more)
        m.exec(self.preset_tree.mapToGlobal(pos))

    def _preset_update(self, d):
        if self.item:
            _pe, groups = self._preset_data(d)
            self._write_preset(d["path"], groups or list(PRESET_GROUPS))
            self.main.log(f"Đã cập nhật preset {d['name']}")

    def _preset_delete(self, d):
        try:
            os.remove(d["path"])
        except OSError:
            pass
        self.reload_dev_presets()

    def _preset_folder_delete(self, folder):
        items = self._user_presets().get(folder, {})
        if QMessageBox.question(self, "Xoá nhóm preset", f"Xoá {len(items)} preset trong nhóm “{folder}”?") != QMessageBox.Yes:
            return
        for p in items.values():
            try:
                os.remove(p)
            except OSError:
                pass
        self.presets_changed()

    # ------------------------------------------------------------ xem trước ở Navigator khi rê chuột
    def _preset_hover(self, ti):
        d = ti.data(0, Qt.UserRole) if ti is not None else None
        if not d or d.get("more") or not self.item:
            self.navigator.set_hover(None)
            return
        pe, groups = self._preset_data(d)
        if pe is None:
            self.navigator.set_hover(None)
        else:
            self._hover_render(self._merge_preset(self.item.edit, pe, groups), self.item.crop, d["name"])

    def _snap_hover(self, li):
        if li is None or not self.item:
            self.navigator.set_hover(None)
            return
        s = self.item.extra["snaps"][li.data(Qt.UserRole)]
        self._hover_render(s["e"], s["c"], s["n"])

    def _hist_hover(self, li):
        if li is None or not self.item:
            self.navigator.set_hover(None)
            return
        st = self.item.extra["hist"][li.data(Qt.UserRole)]
        self._hover_render(st["e"], st["c"], st["l"])

    def _hover_render(self, edit, crop, name):
        base = self.last.get("base")
        if base is None or not self.main.pref("hover_preview"):
            return
        import cv2
        s = NAV_SIDE / max(base.shape[:2])
        small = cv2.resize(base, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else base
        it = self.item
        self._hover_gen += 1
        cfg = self.main.cfg
        edit = copy.deepcopy(edit)
        sc = max(small.shape[:2]) / (max(it.width, it.height) or 6000)
        regions = automask.Regions(it.path, edit, compute=False)

        def fn():
            out = pipeline.render_stages(small, edit, False, None, cfg, crop, nr_scale=sc, px_scale=sc, logo=False,
                                         base_done=True, regions=regions)["out"]
            return {"img": to_qimage(out), "name": name}
        self.hpool.start(FnJob(self._hover_gen, fn, self.hsig, it.path))

    def _hover_done(self, gen, res, path):
        if gen == self._hover_gen and isinstance(res, dict) and self.item and path == self.item.path:
            self.navigator.set_hover(QPixmap.fromImage(res["img"]), res["name"])

    # ============================================================ copy / paste / sync
    def copy_settings(self):
        if not self.item:
            return
        d = GroupDialog("Copy Settings — Sao chép thiết lập", self.copy_groups, self, ok_text="Copy")
        if not d.exec():
            return
        self.copy_groups = d.groups()
        self.clipboard = {"groups": self.copy_groups, "edit": copy.deepcopy(self.item.edit or {}),
                          "crop": list(self.item.crop) if self.item.crop else None}
        self.main.log(f"Đã copy thiết lập từ {self.item.name} ({len(self.copy_groups)} mục)")
        self._remember_groups()

    def _apply_to(self, items, src_edit, src_crop, groups, label="Paste thiết lập"):
        g = [x for x in groups if x != "crop"]
        for it in items:
            it.edit = dv.merge(it.edit, copy.deepcopy(src_edit or {}), g)
            if "crop" in groups:
                it.crop = list(src_crop) if src_crop else None
        self._push_history(items, label)
        self.editChanged.emit(items)
        self.refresh()

    def paste_settings(self):
        if not self.clipboard:
            self.main.log("Chưa copy thiết lập nào")
            return
        items = self.main.selected_items()
        self._apply_to(items, self.clipboard["edit"], self.clipboard["crop"], self.clipboard["groups"])
        self.main.log(f"Đã paste thiết lập cho {len(items)} ảnh")

    # ------------------------------------------------------------ Sync gần nhất / trước đó
    def _remember(self, it):
        """Ghi nhớ thiết lập của ảnh vừa chỉnh (nguồn cho Sync gần nhất / trước đó)."""
        if it is None or self.draft is not None or not dv.is_edited(it.edit or {}):
            return
        rec = self.__dict__.setdefault("recent_edits", [])
        rec[:] = [r for r in rec if r.path != it.path]
        rec.insert(0, RecentEdit(it.path, it.name, copy.deepcopy(it.edit or {})))
        del rec[RECENT_MAX:]
        self._update_sync_btn()

    def _recent_sources(self):
        """Thiết lập đã chỉnh gần đây của ẢNH KHÁC ảnh đang xem, mới nhất trước."""
        cur = self.item.path if self.item else None
        return [r for r in self.__dict__.get("recent_edits", []) if r.path != cur]

    def sync_recent(self, n=0):
        """n = 0: Sync thiết lập gần nhất (ảnh vừa chỉnh trước ảnh này) · n = 1: thiết lập trước đó nữa."""
        src = self._recent_sources()
        if len(src) <= n:
            self.main.log("Sync: chưa có " + ("thiết lập gần nhất" if n == 0 else "thiết lập trước đó") +
                          " (hãy chỉnh một ảnh khác trước)")
            return
        r = src[n]
        items = self.main.selected_items() or ([self.item] if self.item else [])
        label = "Sync gần nhất" if n == 0 else "Sync trước đó"
        self._apply_to(items, r.edit, None, DEFAULT_SYNC, f"{label} ({r.name})")
        self.main.log(f"{label}: dán thiết lập của {r.name} cho {len(items)} ảnh")

    def paste_previous(self):
        """Ctrl+Alt+V (Previous của LrC) = Sync thiết lập gần nhất."""
        self.sync_recent(0)

    def _sync_menu(self, anchor):
        src = self._recent_sources()
        multi = len(self.main.selected_items()) > 1
        m = QMenu(self)
        a = m.addAction("Sync thiết lập gần nhất" + (f"  —  {src[0].name}" if src else "") + "\tCtrl+Alt+V")
        a.setEnabled(bool(src))
        a.triggered.connect(lambda: self.sync_recent(0))
        a = m.addAction("Sync thiết lập trước đó" + (f"  —  {src[1].name}" if len(src) > 1 else ""))
        a.setEnabled(len(src) > 1)
        a.triggered.connect(lambda: self.sync_recent(1))
        m.addSeparator()
        first = self.main.picked_first(self.main.selected_items())
        a = m.addAction("Quick Sync từ ảnh chọn trước..." + (f"  —  {first.name}" if first else "") + "\tCtrl+Alt+S")
        a.setEnabled(first is not None)
        a.triggered.connect(self.quick_sync)
        a = m.addAction("Sync từ ảnh đang xem...\tCtrl+Shift+S")
        a.setEnabled(multi)
        a.triggered.connect(lambda: self.sync(dialog=True))
        m.addSeparator()
        a = m.addAction("Đồng bộ màu theo ảnh đang xem (bù từng góc máy)\tCtrl+Alt+M")
        a.setEnabled(multi)
        a.triggered.connect(self.color_sync)
        m.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def quick_sync(self):
        """Hỏi mục cần chép, rồi chép từ ảnh được chọn trước sang các ảnh chọn sau (không theo thứ tự sắp xếp)."""
        src = self.main.picked_first(self.main.selected_items()) if self.item else None
        if src is None:
            self.main.log("Quick Sync: hãy chọn ảnh mẫu trước, rồi chọn (Ctrl / Shift + nhấp) các ảnh cần chép sang")
        else:
            self.sync(src=src)

    def sync(self, dialog=True, src=None):
        """Chép thiết lập từ `src` (mặc định: ảnh đang xem) sang các ảnh còn lại đang chọn."""
        src = src or self.item
        if not src:
            return
        items = [i for i in self.main.selected_items() if i.path != src.path]
        if not items:
            self.main.log("Sync: hãy chọn thêm ảnh ở filmstrip (Ctrl/Shift + nhấp) trước khi Sync")
            return
        if dialog:
            to = items[0].name if len(items) == 1 else f"{len(items)} ảnh"
            d = GroupDialog(f"Đồng bộ thiết lập: {src.name} → {to}", self.sync_groups, self, ok_text="Synchronize",
                            note=f"Lấy từ  <b>{html.escape(src.name)}</b>  →  chép sang  <b>{html.escape(to)}</b>",
                            balance=bool(self.main.cfg.get("develop_ui", {}).get("sync_balance")))
            if not d.exec():
                return
            self.sync_groups = d.groups()
            self.main.cfg.setdefault("develop_ui", {})["sync_balance"] = d.k_balance.isChecked()
            self._remember_groups()
        self._apply_to(items, src.edit, src.crop, self.sync_groups, f"Sync từ {src.name}")
        self.main.log(f"Sync thiết lập của {src.name} → {len(items)} ảnh")
        if dialog and d.k_balance.isChecked():
            self.color_balance(src, items)

    def _remember_groups(self):
        """Nhớ lựa chọn của hộp Copy / Sync giữa các lần mở app (như LrC)."""
        self.main.cfg.setdefault("develop_ui", {}).update(copy_groups=list(self.copy_groups),
                                                          sync_groups=list(self.sync_groups), groups_known=dv.expand_items(dv.GROUPS))
        self.main.save_cfg()

    def reset_selected(self):
        items = self.main.selected_items() or ([self.item] if self.item else [])
        for it in items:
            it.edit = dv.overrides(it.edit)
        self._push_history(items, "Reset")
        self.editChanged.emit(items)
        self.refresh()
