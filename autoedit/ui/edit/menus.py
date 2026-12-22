"""Menu và phím tắt của tab Edit (mixin).

Mỗi mục là (chữ, hàm, phím[, thuộc tính bật / tắt]); (chữ, [mục con]) là menu con; None là vạch ngăn. Mọi lệnh có
"đường dẫn" (Menu › Mục) dùng cho Tìm lệnh (Ctrl+F) và bảng phím tắt (Ctrl+Alt+Shift+K). Phím người dùng tự đặt nằm ở
config ["app"]["edit_keys"] = {đường dẫn: [phím, ...]}.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QToolTip

from autoedit.design import compose as cp
from autoedit.design.filters import ADJUST_LAYERS, ADJUSTMENTS, FILTER_MENU
from autoedit.ui.edit.dialogs import CommandSearch, ShortcutsDialog
from autoedit.ui.edit.paint import PAINT_TOOLS
from autoedit.ui.edit.toolbar import TOOL_GROUPS, TOOL_NAMES

BLEND_KEYS = {"normal": "N", "dissolve": "I", "darken": "K", "multiply": "M", "color_burn": "B", "linear_burn": "A", "lighten": "G",
              "screen": "S", "color_dodge": "D", "linear_dodge": "W", "overlay": "O", "soft_light": "F", "hard_light": "H",
              "vivid_light": "V", "linear_light": "J", "pin_light": "Z", "hard_mix": "L", "difference": "E", "exclusion": "X",
              "hue": "U", "saturation": "T", "color": "C", "luminosity": "Y"}
ADJ_KEYS = {"levels": "Ctrl+L", "curves": "Ctrl+M", "hue_sat": "Ctrl+U", "color_balance": "Ctrl+B", "bw": "Ctrl+Alt+Shift+B",
            "invert": "Ctrl+I", "desat": "Ctrl+Shift+U"}


class MenusMixin:
    """Dựng menu, phím tắt, tìm lệnh, đổi phím."""

    def _menus(self):
        self.actions_all = []
        self._user_keys = dict(self.main.cfg["app"].get("edit_keys") or {}) if self.main is not None else {}
        for title, items in self._menu_table():
            self._fill_menu(self.menubar.addMenu(title), title, items)
        self._keys_only()

    # ------------------------------------------------------------ dựng
    def _act(self, menu, path, text, fn, sc=None, attr=None):
        a = QAction(text, self)
        keys = [QKeySequence(k).toString() for k in (sc if isinstance(sc, (list, tuple)) else [sc] if sc else [])]
        if path:
            a.setProperty("path", path)
            a.setProperty("keys0", keys)
            keys = self._user_keys.get(path, keys)
        a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        a.setShortcuts([QKeySequence(k) for k in keys])
        if attr:
            a.setCheckable(True)
            a.setChecked(bool(getattr(self, attr, True)))
            self.toggles[attr] = a
        a.triggered.connect(lambda _=False: fn())
        if menu is not None:
            menu.addAction(a)
        self.addAction(a)
        self.actions_all.append(a)
        return a

    def _fill_menu(self, menu, path, items):
        for it in items:
            if it is None:
                menu.addSeparator()
            elif isinstance(it[1], list):
                self._fill_menu(menu.addMenu(it[0]), f"{path} › {it[0]}", it[1])
            else:
                a = self._act(menu, f"{path} › {it[0]}", *it)
                if it[0] == "Undo":
                    self.a_undo = a
                elif it[0] == "Redo":
                    self.a_redo = a

    def _adj(self, k):
        t, _fn, ps = ADJUSTMENTS[k]
        return (t + ("..." if ps else ""), lambda: self.adjust(k), ADJ_KEYS.get(k))

    def _menu_table(self):
        cv, sw = self.canvas, self.toolbar.swatch
        act = lambda f: lambda: self.active is not None and f(self.active)      # noqa: E731
        yield "Tệp", [
            ("Mở / nhập file Photoshop (PSD, PSB)...", self.import_psd, "Ctrl+O"),
            ("Chèn ảnh (PNG, JPG, logo...)...", self.place_image, "Ctrl+Shift+O"),
            None,
            ("Lưu thiết kế", lambda: (self.flush_save(), self.status("Đã lưu thiết kế cho ảnh này")), "Ctrl+S"),
            ("Lưu thiết kế thành mẫu (.apd)...", self.save_template, "Ctrl+Shift+S"),
            ("Mở mẫu (.apd) cho ảnh này...", self.open_template),
            ("Áp thiết kế này cho các ảnh đang chọn", self.apply_to_selected, "Ctrl+Alt+Shift+A"),
            None,
            ("Xuất JPG ngay (ảnh này)", self.export_jpg, "Ctrl+Alt+Shift+W"),
            ("Xuất JPG các ảnh đang chọn", self.export_selected),
            ("Xuất PSD nhiều lớp...", self.export_psd),
            ("Xuất PNG (giữ trong suốt)...", self.export_png),
            None,
            ("Trở lại lúc mới mở (Revert)", lambda: self.history_jump(0), "F12"),
            ("Xoá thiết kế của ảnh này (về ảnh gốc Develop)", self.clear_design),
        ]
        yield "Sửa", [
            ("Undo", self.undo, "Ctrl+Z"),
            ("Redo", self.redo, ["Ctrl+Shift+Z", "Ctrl+Y"]),
            ("Lùi một bước", self.undo, "Ctrl+Alt+Z"),
            ("Fade (giảm bớt thao tác vừa làm)...", self.fade, "Ctrl+Shift+F"),
            None,
            ("Cắt", self.cut, ["Ctrl+X", "F2"]),
            ("Copy", self.copy, ["Ctrl+C", "F3"]),
            ("Copy Merged (gộp mọi lớp)", self.copy_merged, "Ctrl+Shift+C"),
            ("Dán", self.paste, ["Ctrl+V", "F4"]),
            ("Dán đặc biệt", [("Dán đúng chỗ cũ (Paste in Place)", self.paste_in_place, "Ctrl+Shift+V"),
                              ("Dán vào trong vùng chọn (Paste Into)", self.paste_into, "Ctrl+Alt+Shift+V")]),
            ("Xoá vùng chọn / lớp", self.delete_key, ["Delete", "Backspace"]),
            None,
            ("Tô màu chính", lambda: self.fill(sw.fg), "Alt+Backspace"),
            ("Tô màu nền", lambda: self.fill(sw.bg), "Ctrl+Backspace"),
            ("Tô màu chính, giữ phần trong suốt", lambda: self.fill(sw.fg, keep=True), "Alt+Shift+Backspace"),
            ("Tô màu nền, giữ phần trong suốt", lambda: self.fill(sw.bg, keep=True), "Ctrl+Shift+Backspace"),
            ("Fill...", self.fill_dialog, ["Shift+F5", "Shift+Backspace"]),
            ("Viền vùng chọn / lớp (Stroke)...", self.stroke_selection),
            ("Content-Aware Fill (lấp theo xung quanh)", self.content_aware_fill, "Alt+Shift+F5"),
            ("Define Pattern (lưu hoạ tiết)...", self.define_pattern),
            None,
            ("Free Transform", self.free_transform, "Ctrl+T"),
            ("Free Transform trên bản sao", self.transform_duplicate, "Ctrl+Alt+T"),
            ("Transform", [
                ("Lặp lại (Again)", self.transform_again, "Ctrl+Shift+T"),
                ("Nhân bản rồi lặp lại", self.transform_copy, "Ctrl+Alt+Shift+T"),
                None,
                ("Skew (nghiêng)", lambda: self.start_quad("skew")),
                ("Distort (kéo từng góc)", lambda: self.start_quad("distort")),
                ("Perspective (phối cảnh)", lambda: self.start_quad("perspective")),
                None,
                ("Lật ngang", lambda: self.flip_layer(True)), ("Lật dọc", lambda: self.flip_layer(False)),
                ("Xoay 90° phải", lambda: self.rotate_layer(90)), ("Xoay 90° trái", lambda: self.rotate_layer(-90)),
                ("Xoay 180°", lambda: self.rotate_layer(180))]),
            None,
            ("Tìm lệnh...", self.command_search, "Ctrl+F"),
            ("Bảng phím tắt / đổi phím...", self.shortcuts_dialog, "Ctrl+Alt+Shift+K"),
        ]
        yield "Ảnh", [
            ("Adjustments (lớp đang chọn)", [None if k is None else self._adj(k) for k in
                                             ADJUST_LAYERS + (None, "shadows", "desat", "equalize")]),
            ("Auto Tone", lambda: self.adjust("auto_tone"), "Ctrl+Shift+L"),
            ("Auto Contrast", lambda: self.adjust("auto_contrast"), "Ctrl+Alt+Shift+L"),
            ("Auto Color", lambda: self.adjust("auto_color"), "Ctrl+Shift+B"),
            None,
            ("Image Size...", self.image_size, "Ctrl+Alt+I"),
            ("Canvas Size...", self.canvas_size, "Ctrl+Alt+C"),
            ("Xoay canvas", [
                ("90° phải", lambda: self.rotate_canvas(90)), ("90° trái", lambda: self.rotate_canvas(-90)),
                ("180°", lambda: self.rotate_canvas(180)), ("Góc bất kỳ...", self.rotate_any),
                ("Lật canvas ngang", lambda: self.flip_canvas(True)), ("Lật canvas dọc", lambda: self.flip_canvas(False))]),
            ("Crop theo vùng chọn", self.crop_to_selection),
            ("Trim (cắt viền thừa)...", self.trim),
            ("Reveal All (hiện hết phần ngoài khung)", self.reveal_all),
            ("Canvas về đúng cỡ ảnh", self.canvas_to_photo),
            None,
            ("Màu nền khi xuất (chỗ trong suốt)...", self.set_doc_bg),
        ]
        yield "Lớp", [
            ("Lớp mới", self.new_layer, ["Ctrl+Shift+N", "Ctrl+Alt+Shift+N"]),
            ("Lớp chỉnh màu mới", [None if k is None else (ADJUSTMENTS[k][0], lambda k=k: self.new_adjust(k)) for k in ADJUST_LAYERS]),
            ("Lớp tô mới", [("Màu đặc...", self.new_fill_layer), ("Gradient", self.new_gradient_layer),
                            ("Hoạ tiết...", self.new_pattern_layer)]),
            ("Nhân bản lớp / Lớp từ vùng chọn", self.layer_via_copy, "Ctrl+J"),
            ("Lớp từ vùng chọn (cắt)", self.layer_via_cut, "Ctrl+Shift+J"),
            ("Xoá lớp", self.delete_layer),
            ("Đổi tên lớp...", self.rename_dialog),
            None,
            ("Tách người khỏi ảnh nền (module Tách người)...", self.open_subject, "Ctrl+Alt+K"),
            ("Tách người, đặt ngay trên lớp đang chọn...", self.subject_above),
            ("Xoá nền nhanh (tách chủ thể)", self.quick_remove_bg, "Ctrl+Alt+B"),
            ("Khử viền quanh vật cắt (Defringe)", self.defringe),
            ("Chỉnh màu nhanh cho lớp...", self.quick_colors, "Ctrl+Alt+U"),
            None,
            ("Layer Style", [
                ("Mở Layer Style...", self.layer_style), ("Blending Options...", lambda: self.layer_style("blending")), None,
                ("Copy Layer Style", self.copy_style), ("Paste Layer Style", self.paste_style), ("Xoá Layer Style", self.clear_fx),
                ("Rasterize Layer Style (đổ hiệu ứng vào pixel)", self.rasterize_style)]),
            ("Layer Mask", [
                ("Hiện tất cả (mask trắng)", lambda: self.add_mask("reveal")), ("Ẩn tất cả (mask đen)", lambda: self.add_mask("hide")),
                ("Hiện vùng chọn", lambda: self.add_mask("selection")), ("Ẩn vùng chọn", lambda: self.add_mask("hide_selection")),
                None,
                ("Đảo mask", self.invert_mask), ("Bật / tắt mask", self.toggle_mask), ("Áp mask vào pixel", self.apply_mask),
                ("Xoá mask", self.delete_mask), ("Vẽ trên mask / trên lớp", self.toggle_mask_mode, "Ctrl+\\")]),
            ("Bật / tắt Clipping Mask", self.toggle_clip, "Ctrl+Alt+G"),
            None,
            ("Nhóm lớp", self.group_layer, "Ctrl+G"), ("Bỏ nhóm", self.ungroup, "Ctrl+Shift+G"),
            ("Chọn lớp", [
                ("Lớp bên trên", lambda: self.select_near(-1), "Alt+]"), ("Lớp bên dưới", lambda: self.select_near(1), "Alt+["),
                ("Thêm lớp bên trên vào nhóm chọn", lambda: self.select_near(-1, True), "Alt+Shift+]"),
                ("Thêm lớp bên dưới vào nhóm chọn", lambda: self.select_near(1, True), "Alt+Shift+["),
                ("Lớp trên cùng", lambda: self.select_near(-99999), "Alt+."), ("Lớp dưới cùng", lambda: self.select_near(99999), "Alt+,"),
                ("Mọi lớp", self.select_all_layers, "Ctrl+Alt+A")]),
            ("Sắp xếp", [
                ("Lên trên cùng", lambda: self.arrange("front"), "Ctrl+Shift+]"), ("Lên một lớp", lambda: self.arrange("up"), "Ctrl+]"),
                ("Xuống một lớp", lambda: self.arrange("down"), "Ctrl+["), ("Xuống dưới cùng", lambda: self.arrange("back"), "Ctrl+Shift+[")]),
            ("Căn lớp (với canvas / vùng chọn / nhau)", [
                (n, lambda k=k: self.align(k)) for k, n in (("left", "Trái"), ("hcenter", "Giữa ngang"), ("right", "Phải"),
                                                            ("top", "Trên"), ("vcenter", "Giữa dọc"), ("bottom", "Dưới"))]),
            ("Chia đều các lớp", [
                (n, lambda k=k: self.distribute(k)) for k, n in (("h", "Theo tâm, ngang"), ("v", "Theo tâm, dọc"),
                                                                 ("hs", "Khoảng hở ngang"), ("vs", "Khoảng hở dọc"))]),
            None,
            ("Gộp xuống / gộp các lớp đang chọn", self.merge_down, "Ctrl+E"),
            ("Gộp các lớp đang hiện (trừ ảnh chính)", self.merge_visible, "Ctrl+Shift+E"),
            ("Stamp các lớp đang chọn (giữ lớp cũ)", self.stamp_selected, "Ctrl+Alt+E"),
            ("Stamp Visible (gộp mọi lớp thành lớp mới)", self.stamp_visible, "Ctrl+Alt+Shift+E"),
            ("Rasterize (chuyển thành pixel)", self.rasterize),
            ("Làm phẳng ảnh (Flatten)", self.flatten_image),
            ("Dọn lớp (xoá lớp trống)", self.cleanup_layers),
            None,
            ("Xuất lớp", [
                ("Xuất nhanh lớp ra PNG", lambda: self.export_layer(True), "Ctrl+Shift+'"),
                ("Xuất lớp thành...", lambda: self.export_layer(False), "Ctrl+Alt+Shift+'")]),
            ("Khoá / ẩn", [
                ("Khoá / mở khoá lớp", self.toggle_lock, "Ctrl+/"),
                ("Khoá điểm trong suốt", lambda: self.toggle_lock("lock_alpha"), "/"),
                ("Ẩn / hiện lớp", self.toggle_visible, "Ctrl+,")]),
        ]
        yield "Chọn", [
            ("Chọn tất cả", self.select_all, "Ctrl+A"), ("Bỏ chọn", self.deselect, "Ctrl+D"), ("Chọn lại", self.reselect, "Ctrl+Shift+D"),
            ("Đảo vùng chọn", self.invert_selection, ["Ctrl+Shift+I", "Shift+F7"]),
            None,
            ("Chọn chủ thể (người trong ảnh)", self.select_subject, "Ctrl+Alt+Shift+S"),
            ("Color Range (chọn theo màu)...", self.color_range),
            ("Focus Area (vùng nét)", self.focus_area),
            ("Chọn theo pixel lớp", act(lambda L: self.select_layer_pixels(L.id))),
            ("Chọn theo mask của lớp", act(lambda L: self.select_mask(L.id))),
            ("Chọn theo độ sáng", [(n, lambda i=i: self.select_channel(i)) for i, n in ((None, "Cả ảnh (RGB)"), (0, "Kênh đỏ"),
                                                                                       (1, "Kênh lục"), (2, "Kênh lam"))]),
            None,
            ("Select and Mask (tinh chỉnh mép)...", self.select_and_mask, "Ctrl+Alt+R"),
            ("Feather (làm mềm mép)...", self.feather_dialog, "Shift+F6"),
            ("Modify", [("Border (viền)...", lambda: self.modify_sel("border")), ("Smooth (làm tròn)...", lambda: self.modify_sel("smooth")),
                        ("Expand (mở rộng)...", lambda: self.modify_sel("expand")),
                        ("Contract (thu hẹp)...", lambda: self.modify_sel("contract"))]),
            ("Grow (lan sang vùng kề cùng màu)", self.grow), ("Similar (mọi chỗ cùng màu)", lambda: self.grow(True)),
            ("Transform Selection", self.transform_selection),
            None,
            ("Quick Mask", self.quick_mask, "Q"),
            ("Lưu vùng chọn...", self.save_selection), ("Nạp vùng chọn đã lưu...", self.load_selection),
        ]
        rows = [("Bộ lọc gần nhất", self.last_filter, "Ctrl+Alt+F"), None,
                ("Filter Gallery...", self.filter_gallery), ("Camera Raw Filter...", lambda: self.adjust("camera_raw"), "Ctrl+Shift+A"),
                ("Lens Correction...", lambda: self.adjust("lens"), "Ctrl+Shift+R"),
                ("Liquify (đẩy, phồng, xoáy)...", self.liquify, "Ctrl+Shift+X"), None]
        for g, ks in FILTER_MENU:
            if g != "Filter Gallery":
                rows.append((g, [None if k is None else self._adj(k) for k in ks]))
        yield "Bộ lọc", rows
        yield "Xem", [
            ("Phóng to", lambda: cv.zoom_step(1), ["Ctrl+=", "Ctrl++"]), ("Thu nhỏ", lambda: cv.zoom_step(-1), "Ctrl+-"),
            ("Vừa màn hình", cv.fit_view, "Ctrl+0"),
            ("100%", lambda: cv.set_zoom(1.0 / max(1.0, cv.devicePixelRatioF())), "Ctrl+1"),
            ("200%", lambda: cv.set_zoom(2.0 / max(1.0, cv.devicePixelRatioF()))),
            None,
            ("So sánh với ảnh gốc (Quick Compare)", self.quick_compare, "\\"),
            ("Đổi chế độ màn hình", self.cycle_screen, "F"),
            ("Kênh màu", [(n, lambda i=i: self.view_channel(i), k) for i, n, k in ((None, "RGB", "Ctrl+2"), (0, "Đỏ", "Ctrl+3"),
                                                                                  (1, "Lục", "Ctrl+4"), (2, "Lam", "Ctrl+5"))]),
            None,
            ("Thước", lambda: self._flip("show_rulers", "Thước"), "Ctrl+R", "show_rulers"),
            ("Lưới", lambda: self._flip("show_grid", "Lưới"), "Ctrl+'", "show_grid"),
            ("Cỡ lưới...", self.grid_dialog),
            ("Đường dẫn hướng", lambda: self._flip("show_guides", "Đường dẫn hướng"), "Ctrl+;", "show_guides"),
            ("Guides", [("Khoá đường dẫn", lambda: self._flip("lock_guides", "Khoá đường dẫn"), "Ctrl+Alt+;", "lock_guides"),
                        ("Đường dẫn mới...", self.new_guide), ("Chia cột / hàng...", self.guide_layout), ("Xoá hết đường dẫn", self.clear_guides)]),
            ("Bắt dính (Snap)", lambda: self._flip("snap_on", "Bắt dính"), "Ctrl+Shift+;", "snap_on"),
            None,
            ("Ẩn / hiện đường vùng chọn", self._toggle_edges, "Ctrl+H"),
        ]
        yield "Cửa sổ", [
            ("Layers", lambda: self._panel("layers"), "F7", "p_layers"), ("Properties", lambda: self._panel("props"), None, "p_props"),
            ("History", lambda: self._panel("hist_panel"), None, "p_hist_panel"),
            None,
            ("Hộp công cụ", lambda: self._panel("toolbar"), None, "p_toolbar"),
            ("Thanh tuỳ chọn", lambda: self._panel("opts"), None, "p_opts"),
            ("Dải ảnh bên dưới", lambda: self._panel("film_box"), None, "p_film_box"),
            ("Thanh thao tác nhanh dưới ảnh", self.toggle_taskbar),
            None,
            ("Ẩn / hiện mọi panel", self.toggle_panels, "Tab"),
            ("Ẩn / hiện các panel bên phải", lambda: self.toggle_panels(True), "Shift+Tab"),
        ]
        if self.main is not None:
            yield "Trợ giúp", [("Hướng dẫn trực quan tab Edit", lambda: self.main.start_tour("edit")),
                               ("Sách hướng dẫn: tab Edit", lambda: self.main.open_help("Công cụ (phím tắt như Photoshop)")),
                               ("Bảng phím tắt...", self.shortcuts_dialog), ("Tìm lệnh...", self.command_search)]

    def _keys_only(self):
        """Phím không nằm trong menu: công cụ, blend mode, màu, chuyển module."""
        for sc, tools in TOOL_GROUPS:
            if not sc:
                for k, _ic, n in tools:
                    self._act(None, "Công cụ › " + n, k, lambda k=k: self.set_tool(k))
                continue
            name = " / ".join(n.split(" (")[0] for _k, _ic, n in tools)
            self._act(None, "Công cụ › " + name, sc, lambda sc=sc: self.set_tool(self.toolbar.pick(sc, self.canvas.tool)), sc)
            if len(tools) > 1:
                self._act(None, f"Công cụ › Đổi công cụ trong nhóm {sc}", sc + "+",
                          lambda sc=sc: self.cycle_tool(sc), "Shift+" + sc)
        self._act(None, "Công cụ › Đổi màu chính ↔ màu nền", "swap", self.toolbar.swatch.swap, "X")
        self._act(None, "Công cụ › Màu mặc định (đen / trắng)", "default", self.toolbar.swatch.reset, "D")
        for b, k in BLEND_KEYS.items():
            self._act(None, "Blend mode › " + cp.BLEND_LABELS[b], b, lambda b=b: self.quick_blend(b), "Alt+Shift+" + k)
        self._act(None, "Blend mode › Pass Through (nhóm)", "pass", lambda: self.quick_blend("pass"), "Alt+Shift+P")
        self._act(None, "Blend mode › Chế độ kế tiếp", "next", lambda: self.quick_blend(1), ["Shift+=", "Shift++"])
        self._act(None, "Blend mode › Chế độ trước", "prev", lambda: self.quick_blend(-1), ["Shift+-", "Shift+_"])
        for i in range(10):
            self._act(None, None, f"fill{i}", lambda i=i: self.quick_fill(self.canvas._digits(i)), f"Shift+{i}")
        if self.main is not None:
            for i in range(4):
                self._act(None, None, f"module{i}", lambda i=i: self.main.tabs.setCurrentIndex(i), f"Ctrl+Alt+{i + 1}")

    # ------------------------------------------------------------ lệnh của phím
    def cycle_tool(self, sc):
        self.set_tool(self.toolbar.pick(sc, self.canvas.tool, True))
        self.status(TOOL_NAMES[self.canvas.tool])

    def delete_key(self):
        """Delete: lùi một điểm khi đang vẽ đường / lasso, không thì xoá vùng chọn hoặc lớp."""
        c = self.canvas.ctl()
        if self.canvas.tf is None and not (c is not None and c.back()):
            self.clear()

    def quick_blend(self, b):
        """Shift+Alt+chữ: đổi blend mode của cọ (đang cầm cọ) hoặc của lớp. b = ±1: chế độ kế / trước."""
        w = self.opts.w.get(self.canvas.tool + "_mode") if self.canvas.tool in PAINT_TOOLS else None
        if w is None and self.active is None:
            return
        cur = w.currentData() if w is not None else self.active.blend
        if isinstance(b, int):
            ks = [x for x in cp.BLENDS if x]
            b = ks[(ks.index(cur) + b) % len(ks)] if cur in ks else ks[0]
        if w is not None:
            i = w.findData(b)
            if i >= 0:
                w.setCurrentIndex(i)
        elif b != "pass" or self.active.is_group:
            self.set_prop("blend", b)
        self.status("Blend mode: " + cp.BLEND_LABELS.get(b, "Pass Through"))

    def quick_fill(self, v):
        """Shift + phím số: Flow của cọ hoặc Fill của lớp."""
        w = self.opts.w.get(self.canvas.tool + "_flow") if self.canvas.tool in PAINT_TOOLS else None
        if w is not None:
            w.setValue(v)
            self.status(f"Flow {v}%")
        elif self.active is not None and not self.active.locked:
            self.set_prop("fill", v / 100.0)
            self.status(f"Fill {v}%")

    # ------------------------------------------------------------ panel
    def _panel_w(self, name):
        return self.film.parentWidget() if name == "film_box" else getattr(self, name)

    def _panel(self, name, on=None):
        w = self._panel_w(name)
        on = w.isHidden() if on is None else on
        w.setVisible(on)
        if on and name in ("layers", "props", "hist_panel"):
            self.right_panels.show()
        self.sync_panels()

    def sync_panels(self):
        for k, a in self.toggles.items():
            if k.startswith("p_"):
                w = self._panel_w(k[2:])
                a.setChecked(not w.isHidden() and not (k[2:] in ("layers", "props", "hist_panel") and self.right_panels.isHidden()))

    def toggle_panels(self, right_only=False):
        ws = [self.right_panels] if right_only else [self.toolbar, self.opts, self.right_panels]
        on = all(w.isHidden() for w in ws)
        for w in ws:
            w.setVisible(on)
        self.sync_panels()
        if not on:
            self.canvas.setFocus()
            self.status("Bấm Tab để hiện lại panel" if not right_only else "Bấm Shift+Tab để hiện lại panel")

    # ------------------------------------------------------------ tìm lệnh / đổi phím
    def command_search(self):
        dlg = CommandSearch(self.actions_all, self)
        if dlg.exec() and dlg.chosen is not None:
            sc = dlg.chosen.shortcut().toString(QKeySequence.NativeText)
            dlg.chosen.trigger()
            if sc:
                QToolTip.showText(self.canvas.mapToGlobal(self.canvas.rect().topLeft()), f"Phím tắt: {sc}", self.canvas)

    def shortcuts_dialog(self):
        dlg = ShortcutsDialog(self.actions_all, self)
        if dlg.exec():
            self.apply_keys(dlg.result_keys())

    def apply_keys(self, keys):
        """keys: {đường dẫn lệnh: [phím, ...]} khác mặc định."""
        self._user_keys = dict(keys)
        for a in self.actions_all:
            p = a.property("path")
            if p:
                a.setShortcuts([QKeySequence(k) for k in keys.get(p, a.property("keys0") or [])])
        if self.main is not None:
            self.main.cfg["app"]["edit_keys"] = self._user_keys
            self.main.save_cfg()


__all__ = ["MenusMixin", "BLEND_KEYS"]
