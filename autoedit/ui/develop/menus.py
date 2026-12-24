"""Menu của tab Develop, xếp như Lightroom Classic (không có phần Catalog và Import: hai việc đó nằm ở Culling).

Bảng menu: (chữ, hàm[, phím[, {"check": hàm, "on": hàm}]]); (chữ, [mục con]) hoặc (chữ, hàm trả danh sách) là menu con; None là
vạch ngăn. Phím chỉ ghi cạnh chữ: phím thật do cửa sổ chính và develop/keys.py giữ."""
from __future__ import annotations

import math
import os

from autoedit import host
from autoedit.engine import develop as dv
from autoedit.engine import flicker
from autoedit.library import exporter
from autoedit.library.catalog import COLOR_NAMES
from autoedit.ui import tabs
from autoedit.ui.develop.keys import LEFT_KEYS, PANEL_KEYS
from autoedit.ui.develop.shape_ui import SHAPE_KEYS

VIEWS = (("lr", "Trái | Phải", "Y"), ("tb", "Trên | Dưới", "Alt+Y"), ("split_lr", "Chia đôi", "Shift+Y"))


class DevMenus:
    """Dựng menu một lần; mỗi lần mở menu thì cập nhật dấu tích và mục mờ."""

    def __init__(self, main):
        self.m, self.t = main, main.develop_tab
        self.menus = []
        for title, items in self.table():
            menu = main.menuBar().addMenu(title)
            self._fill(menu, items)
            self.menus.append(menu)
        self.show(False)

    def show(self, on):
        for menu in self.menus:
            menu.menuAction().setVisible(on)

    def _fill(self, menu, items, once=False):
        """once: menu dựng lại mỗi lần mở nên chỉ cần cập nhật ngay một lần."""
        menu.setToolTipsVisible(True)
        live = []
        for it in items:
            if it is None:
                menu.addSeparator()
                continue
            text, fn = it[0], it[1]
            if isinstance(fn, list):
                self._fill(menu.addMenu(text), fn, once)
                continue
            if len(it) > 2 and it[2] == "list":    # danh sách đổi theo lúc: dựng lại mỗi lần mở
                sub = menu.addMenu(text)
                sub.aboutToShow.connect(lambda s=sub, f=fn: (s.clear(), self._fill(s, f(), once=True)))
                continue
            key = it[2] if len(it) > 2 and it[2] else ""
            a = menu.addAction(text + (f"\t{key}" if key else ""))
            a.triggered.connect(lambda _=False, f=fn: f())
            opt = it[3] if len(it) > 3 else {}
            if "check" in opt:
                a.setCheckable(True)
            if "tip" in opt:
                a.setToolTip(opt["tip"])
            if "check" in opt or "on" in opt:
                live.append((a, opt.get("check"), opt.get("on")))

        def refresh():
            for a, check, on in live:
                if check:
                    a.setChecked(bool(check()))
                if on:
                    a.setEnabled(bool(on()))
        if live and not once:
            menu.aboutToShow.connect(refresh)
        refresh()

    # ------------------------------------------------------------ bảng
    def table(self):
        """Nội dung các menu: danh sách (tên, việc làm, phím, điều kiện). Thêm mục mới thì thêm một dòng ở đây."""
        m, t = self.m, self.t
        has = {"on": lambda: t.item is not None}
        many = {"on": lambda: len(m.selected_items()) > 1}
        exported = {"on": lambda: bool(m.selected_items())}
        teth = {"on": lambda: m.tether is not None}
        photo = [("Đưa vào / bỏ khỏi Quick Collection", m.toggle_quick, "B", has), None]
        if tabs.has("edit"):
            photo += [("Mở ở tab Edit", m.open_in_edit, "Ctrl+E", has)]
        photo += [
            ("Mở bằng app khác...", m.edit_outside, "Ctrl+Alt+E" if tabs.has("edit") else "Ctrl+E", has),
            ("Ghép ảnh (Photo Merge)", [("HDR...", lambda: m.photo_merge("hdr"), "Ctrl+H", many), ("Panorama...", lambda: m.photo_merge("pano"), "Ctrl+M", many),
                                        ("HDR Panorama...", lambda: m.photo_merge("hdrpano"), "", many)]),
            ("Stack (ảnh trùng)", [("Mở / gộp stack", m.toggle_stack, "S"), ("Mở tất cả stack", lambda: m.set_all_stacks(True)),
                                   ("Gộp tất cả stack", lambda: m.set_all_stacks(False))]), None,
            ("Cờ", [("Chọn (Pick / Tag)", t.flag_pick, "P", has), ("Bỏ cờ", t.flag_unflag, "U", has), ("Loại (Reject)", m.toggle_reject_selected, "X", has)]),
            ("Đánh sao", [("★" * i or "Không sao", lambda i=i: m.set_rating(i), str(i), has) for i in range(6)]),
            ("Nhãn màu", [(COLOR_NAMES[k], lambda k=k: m.set_color(k), key, has) for k, key in ((0, "`"), (1, "6"), (2, "7"), (3, "8"), (4, "9"), (5, ""))]),
            None,
            ("Caption và thông tin ảnh...", m.edit_caption, "", has), ("Mở thư mục chứa ảnh", t.reveal_in_folder, "Ctrl+R", has), None,
            ("Xoá ảnh đang chọn...", m.delete_photos, "Ctrl+Delete", has), ("Xoá ảnh bị loại...", m.delete_rejected, "Ctrl+Backspace")]
        view = [(tabs.NAMES[k], lambda k=k: m.go(k), tabs.label_key(k)) for k in tabs.SHOWN]
        view += [None,
                 ("Trước / Sau", [("Bật / tắt", t.b_before.toggle, "\\", {"check": t.b_before.isChecked}), None] +
                  [(name, lambda k=k: t.cycle_view(k), key, {"check": lambda k=k: t.preview.mode == k}) for k, name, key in VIEWS]), None,
                 ("Phóng to", lambda: t.zoom_step(1), "Ctrl+="), ("Thu nhỏ", lambda: t.zoom_step(-1), "Ctrl+-"), ("Vừa khung / 1:1", t.toggle_zoom, "Z"), None,
                 ("Báo cháy sáng, mất vùng tối", t.toggle_clipping, "J"),
                 ("Vectorscope", lambda: t.scope.show_scope(not t.scope.state.get("show", True)), "", {"check": lambda: t.scope.state.get("show", True)}),
                 ("Tối đèn (Lights Out)", t.cycle_lights, "L"), None,
                 ("Dùng bộ lọc ảnh", m.toggle_filters, "Ctrl+L", {"check": m.filters_on})]
        return [
            ("&File", [
                ("Tethered Capture (nhận ảnh thẳng từ máy)", [
                    ("Bắt đầu...", m.start_tether, "", {"on": lambda: m.tether is None}),
                    ("Dừng", m.stop_tether, "", teth),
                    ("Hiện / ẩn thanh tether", lambda: m.tether.toggle_bar(), "Ctrl+T", {**teth, "check": lambda: m.tether is not None and m.tether.bar.isVisible()})]),
                None,
                ("Nhập profile và preset (Lightroom, LUT)...", t.import_lr_files),
                ("Thêm preset từ mạng (Get more)...", t.get_more), None,
                ("Xuất...", m.open_export, "Ctrl+Alt+X"), ("Xuất theo thiết lập lần trước", m.export_previous, "Ctrl+Shift+E", exported),
                ("Xuất theo preset", self.export_list, "list"), ("Lưu ảnh thành...", m.save_as, "Ctrl+S", exported), None,
                ("Hiện Quick Collection", m.show_quick, "Ctrl+B", {"check": lambda: m.c_show.currentData() == "quick"}),
                ("Lưu Quick Collection thành bộ sưu tập...", m.save_quick, "Ctrl+Alt+B", {"on": lambda: bool(m.quick_items())}),
                ("Bỏ hết ảnh khỏi Quick Collection", m.clear_quick, "Ctrl+Shift+B", {"on": lambda: bool(m.quick_items())}),
                ("Bộ sưu tập đã lưu", self.collection_list, "list"), None,
                ("Lọc ảnh (Library Filters)", self.filter_list, "list"), None,
                ("In ảnh...", m.print_photos, "Ctrl+P", exported), ("Thiết lập trang in...", m.print_setup, "Ctrl+Shift+P"), None,
                ("Thoát", m.close, "Ctrl+Q")]),
            ("&Edit", [
                ("Undo", t.undo, "Ctrl+Z", has), ("Redo", t.redo, "Ctrl+Shift+Z", has), None,
                ("Chọn tất cả", m.view.selectAll, "Ctrl+A"), ("Bỏ chọn, chỉ giữ ảnh đang xem", lambda: m._reselect(m.current_item()), "Ctrl+Shift+A", has),
                ("Đảo vùng chọn", m.invert_selection), ("Chọn ảnh đã Tag", m.select_tagged),
                ("Chọn theo số sao", [("★" * i or "Không sao", lambda i=i: m.select_where(lambda it: it.rating == i)) for i in range(6)]),
                ("Chọn theo nhãn màu", [(COLOR_NAMES[k], lambda k=k: m.select_where(lambda it: (it.color or 0) == k)) for k in range(6)]), None,
                ("Cài đặt...", m.settings, "Ctrl+,")]),
            ("&Develop", [
                ("Preset mới...", t.save_dev_preset, "Ctrl+Shift+N", has), ("Snapshot mới...", t.new_snapshot, "Ctrl+N", has), None,
                ("Lưu thiết lập hiện tại làm preset tự áp khi nhập...", self.preset_for_new), None,
                ("Xoá History của ảnh này", t.clear_history, "", has)]),
            ("&Photo", photo),
            ("&Settings", [
                ("Copy Settings...", t.copy_settings, "Ctrl+Shift+C", has), ("Paste Settings", t.paste_settings, "Ctrl+Shift+V", {"on": lambda: bool(t.clipboard)}),
                ("Paste thiết lập của ảnh trước", t.paste_previous, "Ctrl+Alt+V", has), None,
                ("Sync Settings...", lambda: t.sync(dialog=True), "Ctrl+Shift+S", many), ("Quick Sync: ảnh chọn trước sang ảnh chọn sau...", t.quick_sync, "Ctrl+Alt+S", many),
                ("Đồng bộ màu theo ảnh đang xem (bù từng góc máy)", t.color_sync, "Ctrl+Alt+M", many),
                ("Auto Sync", t.k_autosync.toggle, "", {"check": t.k_autosync.isChecked, "tip": "Mọi thay đổi áp luôn cho tất cả ảnh đang chọn"}), None,
                ("FULL AUTO (nháy, tone, màu da, nhiễu)", lambda: m.quick_dev.full_auto(t.smart_targets()), "", has),
                ("Trắng da (sáng rõ, một lần bấm)", lambda: m.quick_dev.bright_skin(t.smart_targets()), "", {**has, "check": t.b_bright.isChecked}),
                ("Auto trắng da", t.auto_skin, "", {**has, "check": t.b_skin.isChecked}),
                ("Auto Tone", t.auto_tone, "Ctrl+U", has), ("Auto White Balance", t.auto_wb, "Ctrl+Shift+U", has),
                ("Cân sáng các ảnh theo ảnh đang xem (Match Total Exposures)", self.match_exposure, "Ctrl+Alt+Shift+M", many),
                ("Đổi sang đen trắng / màu", lambda: (t.b_bw.toggle(), t.set_value("bw", t.b_bw.isChecked())), "V", {**has, "check": t.b_bw.isChecked}), None,
                ("Bỏ riêng", [("Crop và góc xoay", lambda: self.drop("Bỏ crop", ("rotate",), crop=True), "Ctrl+Alt+R", has),
                              ("Vết sửa (Spot Removal)", lambda: self.drop("Bỏ vết sửa", ("spots",)), "", has),
                              ("Mắt đỏ", lambda: self.drop("Bỏ sửa mắt đỏ", ("redeye",)), "", has), ("Mask", lambda: self.drop("Bỏ mask", ("masks",)), "", has),
                              ("Nắn dáng", lambda: self.drop("Bỏ nắn dáng", SHAPE_KEYS), "", has),
                              ("Transform", lambda: self.drop("Bỏ Transform", dv.GROUPS["transform"][1]), "", has)]),
                ("Reset mọi thiết lập", t.reset_selected, "Ctrl+Shift+R", has)]),
            ("&Tools", [
                ("Crop", lambda: t.toggle_tool("crop"), "R", {**has, "check": lambda: t.tool == "crop"}),
                ("Spot Removal", lambda: t.toggle_tool("spot"), "Q", {**has, "check": lambda: t.tool == "spot"}),
                ("Red Eye", lambda: t.toggle_tool("redeye"), "", {**has, "check": lambda: t.tool == "redeye"}),
                ("Masking", lambda: t.toggle_tool("mask"), "Shift+W", {**has, "check": lambda: t.tool == "mask"}),
                ("Nắn dáng (bóp mặt, chỉnh form)", lambda: t.toggle_tool("shape"), "", {**has, "check": lambda: t.tool == "shape"}),
                ("Mask mới", [("Chủ thể", lambda: t.new_mask("subject"), "", has), ("Nền", lambda: t.new_mask("background"), "", has), None,
                              ("Linear Gradient", lambda: t.new_mask("linear"), "M", has), ("Radial Gradient", lambda: t.new_mask("radial"), "Shift+M", has),
                              ("Brush", lambda: t.new_mask("brush"), "K", has)]), None,
                ("Kéo trên ảnh (Targeted Adjustment)", [(name, lambda k=k: self.target(k), key, has) for k, name, key in
                                                        (("hue", "Hue", "Ctrl+Alt+Shift+H"), ("sat", "Saturation", "Ctrl+Alt+Shift+S"),
                                                         ("lum", "Luminance", "Ctrl+Alt+Shift+L"), ("", "Tắt", "Ctrl+Alt+Shift+N"))]),
                ("Hút màu cân bằng trắng", t.b_pick.toggle, "W", {**has, "check": t.b_pick.isChecked}), None,
                ("Hiện vùng mask", t.toggle_overlay, "O"), ("Hiện điểm sửa trên ảnh", t.toggle_pins, "H")]),
            ("&View", view),
            ("&Window", [
                ("Panel bên phải", [(name, lambda n=name: t.toggle_panel(n), f"Ctrl+{k}", {"check": lambda n=name: self.panel_open(n)}) for k, name in PANEL_KEYS.items()] +
                 [None, ("Thu gọn tất cả", t.collapse_right_panels, "Ctrl+0")]),
                ("Panel bên trái", [(name, lambda n=name: t.toggle_panel(n, left=True), f"Ctrl+Shift+{k}", {"check": lambda n=name: self.panel_open(n, True)})
                                    for k, name in LEFT_KEYS.items()]),
                ("Ẩn / hiện hai cột bên", t.toggle_side_panels, "Tab"), ("Ẩn / hiện mọi panel", t.toggle_all_panels, "Shift+Tab"), None,
                ("Chỉ xem ảnh, toàn màn hình", t.toggle_fullscreen, "F"), (f"Toàn màn hình (ẩn {host.BAR})", m.toggle_window_fs, "F11"),
                ("Cửa sổ xem ảnh riêng (màn hình thứ hai)", m.toggle_big_preview, "", {"check": m.big_open})]),
            ("&Help", [
                ("Phím tắt của Develop", t.show_shortcuts, "Ctrl+/"), ("Learn: học từng công cụ trên ảnh demo...", m.start_learn),
                ("Hướng dẫn nhanh cho Develop", m.start_tour), None, ("Sách hướng dẫn đầy đủ", m.open_help, "F1"), ("Giới thiệu...", m.show_about)])]

    # ------------------------------------------------------------ danh sách đổi theo lúc
    def export_list(self):
        mine = dict(sorted((self.m.cfg.get("export_presets") or {}).items()))
        run = self.m.export_preset
        out = [(name, lambda n=name: run(n, True)) for name in exporter.BUILTIN_PRESETS]
        return out + ([None] + [(name, lambda n=name: run(n, False)) for name in mine] if mine else [])

    def collection_list(self):
        m, now = self.m, self.m.c_show.currentData()
        names = m.collections()
        if not names:
            return [("(chưa có)", lambda: None, "", {"on": lambda: False})]
        out = [(f"{n}  ({c})", lambda n=n: m.show_collection(n), "", {"check": lambda n=n: now == "col:" + n}) for n, c in names.items()]
        return out + [None, ("Xoá một bộ sưu tập", [(n, lambda n=n: m.drop_collection(n)) for n in names])]

    def filter_list(self):
        rc, m = self.m.rc_filter, self.m

        def chips(ws, names):
            return [(name, w.toggle, "", {"check": w.isChecked}) for w, name in zip(ws, names)]
        return [("Dùng bộ lọc", m.toggle_filters, "Ctrl+L", {"check": m.filters_on}), None,
                ("Theo cờ", chips(rc.flags, ("Đã Tag", "Không cờ", "Bị loại"))), ("Theo sao", chips(rc.stars, ["★" * i or "Không sao" for i in range(6)])),
                ("Theo nhãn màu", chips(rc.cols, [COLOR_NAMES[c.key] for c in rc.cols])),
                ("Theo tình trạng", [(m.c_show.itemText(i), lambda i=i: m.c_show.setCurrentIndex(i), "", {"check": lambda i=i: m.c_show.currentIndex() == i})
                                     for i in range(m.c_show.count())]), None, ("Xoá mọi bộ lọc", m.clear_filters)]

    # ------------------------------------------------------------ lệnh
    def panel_open(self, name, left=False):
        return any(p.expanded for p in self.t._all_panels(left) if p.title.text() == name)

    def drop(self, label, keys, crop=False):
        """Trả các mục về mặc định cho mọi ảnh đang chọn."""
        t = self.t
        items = self.m.selected_items() or [t.item]
        t._write(items, {}, drop=keys)
        for it in items if crop else ():
            it.crop = None
        t._push_history(items, label)
        t.editChanged.emit(items)
        t.refresh()

    def target(self, tab):
        """Bật kéo trên ảnh cho Hue / Saturation / Luminance; "" = tắt."""
        t = self.t
        for b, _mode in t.tat_btns:
            if b.isChecked():
                b.click()
        if tab:
            for p in t._all_panels():
                if p.title.text() == "Color Mixer":
                    p.set_expanded(True)
            next(b for (_t, pf), b in t.b_hsl_tat.items() if pf == tab).click()

    def preset_for_new(self):
        """Lưu preset từ ảnh đang xem rồi đặt làm preset tự áp cho ảnh mới."""
        old = set(self._mine())
        self.t.save_dev_preset()
        new = [n for n in self._mine() if n not in old]
        if new:
            self.m.set_ingest_preset(new[0])
            self.m.log(f"Ảnh mới nhập sẽ tự áp preset '{new[0]}'")

    def _mine(self):
        return [n for items in self.t._user_presets().values() for n in items]

    def match_exposure(self):
        """Bù Exposure để các ảnh chọn có cùng độ sáng với ảnh đang xem, tính từ tốc độ, khẩu độ, ISO của từng ảnh."""
        t, src = self.t, self.t.item
        items = [i for i in self.m.selected_items() if i is not src]

        def light(it):
            i = flicker.shot_info(it.path)
            return math.log2(i["t"] * i["iso"] / i["f"] ** 2) if i["t"] and i["f"] and i["iso"] else None
        base, skip = light(src) if src else None, []
        if base is None:
            self.m.log("Cân sáng: ảnh đang xem không có thông số chụp trong file")
            return
        want = base + dv.get(src.edit, "exposure")
        done = []
        for it in items:
            v = light(it)
            if v is None:
                skip.append(it)
                continue
            t._write([it], {"exposure": round(max(-5.0, min(5.0, want - v)), 2)})
            done.append(it)
        t._push_history(done, "Match Total Exposures")
        t.editChanged.emit(done)
        t.refresh()
        self.m.log(f"Cân sáng {len(done)} ảnh theo {os.path.basename(src.path)}" + (f", bỏ qua {len(skip)} ảnh thiếu thông số chụp" if skip else ""))
