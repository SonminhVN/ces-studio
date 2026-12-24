"""Tab Develop: chỉnh màu và ánh sáng, bố cục như module Develop của Lightroom Classic.

File này giữ trạng thái của tab, nạp ảnh, ghi thay đổi (`_write` + `_commit`), Auto Tone, xem trước / sau và zoom.
Phần còn lại là các mixin cùng thư mục: layout (khung), panels (các panel chỉnh), render (dựng ảnh ở luồng nền), tools (Crop, Spot...),
mask_ui (Masking), shape_ui (Nắn dáng), library (History, Snapshot, Preset, Copy / Sync), keys (phím tắt), colormatch_ui,
colorsync_ui, flicker_ui, lr_import."""
from __future__ import annotations

import copy

import numpy as np
from PySide6.QtCore import Qt, QThread, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QWidget

from autoedit.engine import ai_tone, denoise, develop as dv, region, skintone
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnSignal
from autoedit.ui.develop.colormatch_ui import ColorMatchMixin
from autoedit.ui.develop.colorsync_ui import ColorSyncMixin
from autoedit.ui.develop.copy_dialog import saved_groups
from autoedit.ui.develop.flicker_ui import FlickerMixin
from autoedit.ui.develop.keys import KeysMixin
from autoedit.ui.develop.layout import LayoutMixin
from autoedit.ui.develop.library import DEFAULT_SYNC, GroupDialog, LibraryMixin
from autoedit.ui.develop.lr_import import LrImportMixin
from autoedit.ui.develop.mask_ui import MaskMixin
from autoedit.ui.develop.panels import PanelsMixin
from autoedit.ui.develop.render import DRAG_SIDE, RenderMixin, ROI_SIDES
from autoedit.ui.develop.scope import scope_data
from autoedit.ui.develop.shape_ui import ShapeMixin
from autoedit.ui.develop.skin_ui import SkinMixin
from autoedit.ui.develop.tools import ToolsMixin
from autoedit.ui.develop.widgets import DEV_CSS, SliderRow

__all__ = ["DevelopTab", "GroupDialog", "DEFAULT_SYNC"]   # GroupDialog: code / test cũ gọi editpanel.GroupDialog


WB_VALUES = {"asshot": (0, 0), "cloudy": (10, 2), "shade": (18, 4), "tungsten": (-35, 0), "fluor": (-22, 12),
             "flash": (6, 0)}


class DevelopTab(LayoutMixin, PanelsMixin, RenderMixin, ToolsMixin, MaskMixin, ShapeMixin, LibraryMixin, LrImportMixin, KeysMixin,
                 ColorMatchMixin, ColorSyncMixin, FlickerMixin, SkinMixin, QWidget):
    editChanged = Signal(object)      # list[Item]
    scope_key, scope_show = "scope", True      # vectorscope: khoá lưu trạng thái trong config, mặc định hiện

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.item = None
        self.rows: dict[str, SliderRow] = {}       # key -> thanh chính
        self.mirrors: dict[str, list] = {}         # key -> các thanh phụ cùng key (HSL "Tất cả", Color Grading...)
        self.local_rows: dict[str, SliderRow] = {}
        self.base_cache: dict = {}
        self._csync_init()
        self.region = region.Source()        # ảnh cỡ gốc của tấm đang xem (dựng vùng nét khi phóng to)
        self.before_cache: dict = {}
        self.gen = 0
        self.busy = False
        self.pending = None
        self.clipboard = None
        ui = self.main.cfg.get("develop_ui", {})
        self.sync_groups, self.copy_groups = (saved_groups(ui, k) for k in ("sync_groups", "copy_groups"))
        self.tool = None
        self.mask_sel = -1
        self._overlay_hold = False                 # người dùng bật lại lớp phủ đỏ dù mask đã có chỉnh sửa
        self.part_sel = -1
        self.part_mode = "new"          # new | add | sub | intersect
        self.clip = (False, False)
        self.last = {}                  # ảnh nhỏ của lần dựng gần nhất (lấy mẫu WB, spot, TAT, dải màu...)
        self._tat = None
        self._tat_target = None
        self.tat_btns = []
        self._brush = None
        self.shape_sel = None           # Nắn dáng: đang chỉnh riêng người thứ mấy (None: mọi người)
        self.shape_peek = False         # đang giữ nút so sánh: dựng ảnh không nắn
        self._push_base = None          # các nét nắn tay đã có trước nét đang kéo
        self._hover_gen = 0
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.hpool = QThreadPool()
        self.hpool.setMaxThreadCount(1)
        self.xpool = QThreadPool()          # nạp sẵn ảnh kế tiếp / trước
        self.xpool.setMaxThreadCount(1)
        self.xpool.setThreadPriority(QThread.LowPriority)
        self.ppool = QThreadPool()          # ảnh tạm hiện ngay khi mở ảnh
        self.ppool.setMaxThreadCount(1)
        self.drag_side = DRAG_SIDE
        self.roi_side = ROI_SIDES[1]
        self._base_due = True                # cần dựng lại ảnh nền (đã đổi thiết lập, không chỉ đổi zoom)
        self._shown_side = 0                 # cạnh dài của ảnh nền đang hiện
        self._steps = None                   # các bước đã dựng khi đang kéo thanh (steps_of)
        self._ver = 0                        # tăng mỗi lần đổi thiết lập; vùng nét của bản cũ bị thay
        self.click_zoom = 1.0                # mức phóng to khi nhấp lên ảnh (đổi ở Navigator / ô zoom)
        self._drag_ms = self._roi_ms = None
        self._shown_path = self._shown_crop = None
        self.psig = FnSignal()
        self.psig.done.connect(self._placeholder_done)
        self.nsig = FnSignal()               # nạp sẵn: không cần xử lý kết quả
        self.rsig = FnSignal()
        self.rsig.done.connect(self._rendered)
        self.ssig = FnSignal()               # vùng nét khi phóng to
        self.ssig.done.connect(self._sharp_done)
        self.hsig = FnSignal()
        self.hsig.done.connect(self._hover_done)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._kick)
        self.t_size = QTimer(self)
        self.t_size.setSingleShot(True)
        self.t_size.setInterval(200)
        self.t_size.timeout.connect(self._resized)
        self.setObjectName("devRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(DEV_CSS)
        self._build()


    # ============================================================ gắn model / nạp ảnh
    def attach(self, proxy, selection_model):
        self.film.setModel(proxy)
        self.film.setSelectionModel(selection_model)
        self.film.setItemDelegate(self.film_delegate)
        selection_model.selectionChanged.connect(lambda *_: (self._update_film_head(), self._update_sync_btn()))
        self.main.c_preset.currentIndexChanged.connect(lambda i: self.color_list.setCurrentIndex(i))
        self.reload_color_list()

    def auto_of(self, it):
        return self.main.item_auto(it)

    def load_item(self, it):
        """Đổi sang ảnh khác: lưu ảnh cũ, nạp thiết lập lên thanh kéo, hiện ngay bản có sẵn rồi dựng bản đúng."""
        if it is not self.item:
            self.ai_learn_flush()                # vừa chạy AI Auto Tone trên ảnh cũ: ghi nhớ cách người dùng chỉnh
            if self.l_ai.isVisible():
                self.l_ai.setVisible(False)
            if self.tool == "crop" and self.item is not None:
                self.set_tool(None)
            self.mask_sel = self.part_sel = 0 if it is not None and (it.edit or {}).get("masks") else -1
            self._overlay_hold = False
            self.shape_sel = self._push_base = None
            self.preview.spot_sel = self.preview.eye_sel = -1
            self.preview.guides = []
            self.last = {}
            if it is not None and self._shown_path != it.path:
                self._start_placeholder(it)
        self.item = it
        self._quiet(self.b_pick, lambda: self.b_pick.setChecked(False))
        self._sync_flags()
        self._update_film_head()
        self._update_sync_btn()
        if not it:
            self.preview.set_message("Chọn một ảnh ở filmstrip bên dưới")
            self.hist.set_hist(None)
            self.scope.set_data(None)
            self.navigator.set_pix(None)
            self.hist_list.clear()
            self.snap_list.clear()
            return
        self._ensure_history(it)
        self._sync_crop_history(it)
        self._load_controls()
        self._load_tool_data()
        self.refresh_history()
        self.refresh_snapshots()
        if "t_flick" in self.__dict__:
            self.main.smart_kick()
            self.main.sdn.fill([it])
            self.t_flick.start()
        self.hist.exif = self._exif_line(it)
        self.request(False)

    @staticmethod
    def _exif_line(it):
        try:
            from autoedit.ui.culling.big_preview import exif_details
            ex = exif_details(it.path)
        except Exception:   # noqa: BLE001
            return ""
        parts = [f"ISO {ex['iso']}" if ex.get("iso") else "", ex.get("focal", ""), ex.get("aperture", ""),
                 (ex.get("shutter", "") + " s") if ex.get("shutter") else ""]
        return "    ".join(x for x in parts if x)

    def _load_controls(self):
        """Đưa thiết lập của ảnh đang xem lên mọi thanh kéo, không phát tín hiệu thay đổi."""
        e = self.item.edit or {}
        for k in set(self.rows) | set(self.mirrors):
            self._show_value(k, dv.get(e, k))
        self.curve.set_curves(e)
        self.pcurve.set_edit(e)
        self._quiet(self.b_auto, lambda: self.b_auto.setChecked(self.auto_of(self.item)))
        self.b_auto.setText("Bật" if self.b_auto.isChecked() else "Tắt")
        bw = bool(dv.get(e, "bw"))
        self.b_bw.setChecked(bw)
        self._seg_set(self.seg_treat, "bw" if bw else "color")
        prof = dv.get(e, "profile")
        self.fill_profiles(prof)
        self.rows["profile_amount"].setVisible(prof not in ("color", "mono"))
        t, ti = dv.get(e, "temp"), dv.get(e, "tint")
        wbk = next((k for k, (a, b) in WB_VALUES.items() if a == t and b == ti), "custom")
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData(wbk)))
        for key, whs in self.wheels.items():
            for wh in whs:
                wh.set_value(dv.get(e, f"cg_{key}_h"), dv.get(e, f"cg_{key}_s"))
        self.c_vstyle.setCurrentIndex(max(0, self.c_vstyle.findData(dv.get(e, "vig_style"))))
        self._quiet(self.k_ca, lambda: self.k_ca.setChecked(bool(dv.get(e, "lens_ca"))))
        for k in (self.k_constrain, self.k_constrain1, self.k_constrain2):
            self._quiet(k, lambda k=k: k.setChecked(bool(dv.get(e, "tr_constrain"))))
        self._seg_set(self.seg_upright, dv.get(e, "upright"))
        up = [dv.get(e, k) for k in ("up_rot", "up_v", "up_h")]
        self.l_up.setText(f"Upright: xoay {up[0]:+.2f}° · dọc {up[1]:+.0f} · ngang {up[2]:+.0f}" if any(up) else "")
        off = set(e.get("off") or [])
        for pnl in self.panels:
            if pnl.switch is not None:
                self._quiet(pnl.switch, lambda pnl=pnl: pnl.switch.setChecked(pnl.key not in off))
                pnl.switch.update()
        self._load_color_rows()
        self._skin_ui()

    def _load_tool_data(self):
        e = self.item.edit or {}
        p = self.preview
        p.spots = copy.deepcopy(e.get("spots") or [])
        p.eyes = copy.deepcopy(e.get("redeye") or [])
        p.angle = dv.get(e, "rotate")
        if self.tool != "crop":
            p.crop = list(self.item.crop) if self.item.crop else None
        self._mask_ui()
        self._shape_ui()
        p.update()

    def refresh(self):
        if self.item:
            self.load_item(self.item)

    def _sync_flags(self):
        it = self.item
        self.t_tag.setChecked(bool(it and it.tag))
        self.t_rej.setChecked(bool(it and it.rejected))
        for i, b in enumerate(self.t_stars, 1):
            b.setChecked(bool(it and it.rating >= i))

    def _star(self, i):
        self.main.set_rating(0 if self.item and self.item.rating == i else i)
        self._sync_flags()

    def _update_film_head(self):
        n = self.main.proxy.rowCount()
        sel = len(self.main.selected_items())
        name = self.item.name if self.item else ""
        self.film_head.setText(f"{n} ảnh  /  {sel} đang chọn   ·   {name}")

    def _update_sync_btn(self, *_):
        """1 ảnh: "Sync" (nhấp để chọn: thiết lập gần nhất / trước đó). Từ 2 ảnh: "Quick Sync" màu xanh dương,
        nhấp là hỏi mục cần chép, rồi chép từ ảnh chọn trước sang các ảnh chọn sau."""
        multi = len(self.main.selected_items()) > 1
        auto = self.k_autosync.isChecked()
        quick = multi and not auto
        self.b_sync.setText("Auto Sync" if (multi and auto) else ("Quick Sync" if quick else "Sync"))
        if self.b_sync.property("quick") != quick:         # nạp lại kiểu tốn thời gian: chỉ làm khi đổi trạng thái
            self.b_sync.setProperty("quick", quick)
            self.b_sync.style().unpolish(self.b_sync)
            self.b_sync.style().polish(self.b_sync)
        names = self._recent_sources()
        if quick:
            tip = f"Quick Sync (Ctrl+Alt+S): chép từ ảnh chọn trước ({self.main.picked_first(self.main.selected_items()).name})\n" \
                  "sang các ảnh chọn sau, có cửa sổ để tích mục cần chép.\n" \
                  "▾ bên cạnh: Sync từ ảnh đang xem (Ctrl+Shift+S), hoặc dán thiết lập gần nhất / trước đó."
        else:
            tip = ("Sync: dán thiết lập ảnh đã chỉnh gần nhất (Ctrl+Alt+V) hoặc trước đó cho ảnh đang chọn.\n"
                   f"Gần nhất: {names[0].name if names else '—'} · Trước đó: {names[1].name if len(names) > 1 else '—'}")
        self.b_sync.setToolTip(tip)
        self.main.smart_kick()

    def _sync_clicked(self):
        if len(self.main.selected_items()) > 1:
            if not self.k_autosync.isChecked():
                self.quick_sync()
        else:
            self._sync_menu(self.b_sync)

    # ============================================================ thay đổi thiết lập
    def targets(self):
        """Các ảnh nhận thay đổi: ảnh đang xem, + các ảnh đang chọn nếu bật Auto Sync."""
        if not self.item:
            return []
        if self.k_autosync.isChecked():
            sel = self.main.selected_items()
            if self.item not in sel:
                sel.append(self.item)
            return sel
        return [self.item]

    PREFIX = {"hue_": "HSL Hue", "sat_": "HSL Sat", "lum_": "HSL Lum", "bw_": "B&W Mix", "cg_": "Color Grading",
              "sharp_": "Sharpen", "nr_": "Noise", "vig_": "Vignette", "grain_": "Grain", "cal_": "Calibration",
              "lens_": "Lens", "defringe_": "Defringe", "sh_": "Nắn dáng", "skin_": "Da", "profile_": "Profile", "pc_": "Curve",
              "ca_": "Phục hồi nét"}

    def _label(self, key, value):
        r = self.rows.get(key)
        name = r.lab.text() if r is not None and r.lab.text() else key
        pre = next((v for k, v in self.PREFIX.items() if key.startswith(k)), "")
        if pre:
            name = f"{pre}: {name}"
        if isinstance(value, bool):
            return f"{name}: {'bật' if value else 'tắt'}"
        if isinstance(value, (int, float)):
            return f"{name} {value:+.2f}" if key == "exposure" else f"{name} {value:+g}"
        if isinstance(value, str):
            return f"{name}: {value}"
        return name

    def _commit(self, items, label, dragging=False):
        """Sau mọi thay đổi: dựng lại preview, (khi thả chuột) ghi History và báo cửa sổ chính."""
        self.request(dragging)
        if not dragging:
            self._push_history(items, label)
            self.editChanged.emit(items)

    def _write(self, items, updates, drop=()):
        for it in items:
            e = {k: v for k, v in (it.edit or {}).items() if k not in drop}
            e.update(updates)
            it.edit = dv.clean(e)

    def set_value(self, key, value, dragging=False):
        """Mọi thanh kéo và ô chọn đều đi qua đây: ghi giá trị, dựng lại ảnh, và ghi History khi thả tay."""
        if key in self.smart.rows:
            self._show_value(key, value)
            self.smart.set(key, value, dragging)
            return
        items = self.smart_targets() if key in skintone.KEYS else self.targets()
        for it in items:
            e = dict(it.edit or {})
            e[key] = value
            it.edit = dv.clean(e) if key != "auto" else {**dv.clean(e), "auto": value}
        if self.item is None:
            return
        e = self.item.edit or {}
        self._show_value(key, value) if not isinstance(value, (list, str, bool)) else None
        if key == "bw":
            self.b_bw.setChecked(bool(value))
            self._seg_set(self.seg_treat, "bw" if value else "color")
        elif key == "profile":
            self.rows["profile_amount"].setVisible(value not in ("color", "mono"))
        elif key.startswith("pc_"):
            self.pcurve.set_edit(e)
        elif key.startswith(("hue_", "sat_", "lum_")):
            self._load_color_rows()
        elif key in skintone.KEYS:
            if key == "skin_look":                              # lần sau bấm nút là dùng kiểu này
                self.main.cfg.setdefault("develop_ui", {})[key] = value
            self._skin_ui()
        elif key.startswith("cg_") and key.endswith(("_h", "_s")):
            k = key[3:-2]
            for wh in self.wheels.get(k, []):
                wh.set_value(dv.get(e, f"cg_{k}_h"), dv.get(e, f"cg_{k}_s"))
        elif key in ("temp", "tint"):
            self.c_wb.setCurrentIndex(max(0, self.c_wb.findData("custom")))
        elif key == "rotate":
            self.preview.angle = float(value)
            self.preview.update()
        elif key == "tr_constrain":
            for k in (self.k_constrain, self.k_constrain1, self.k_constrain2):
                self._quiet(k, lambda k=k: k.setChecked(bool(value)))
        self._commit(items, self._label(key, value), dragging)

    def reload_edit(self):
        """Thiết lập của ảnh đang mở vừa bị thay từ bên ngoài (Learn): nạp lại các thanh và dựng lại ảnh."""
        self._load_controls()
        self._load_tool_data()
        self.request(False)

    def set_edit(self, it, new_edit, label, render=True):
        """Thay thiết lập cấu trúc (spot / mask / upright...) của một ảnh, ghi History."""
        it.edit = dv.clean(new_edit)
        self._push_history([it], label)
        self.editChanged.emit([it])
        if render:
            self.request(False)

    def _edit_list(self, key):
        return copy.deepcopy((self.item.edit or {}).get(key) or []) if self.item else []


    def _toggle_auto(self, on):
        self.set_value("auto", bool(on))


    def _wb_preset(self, k):
        if not self.item or k == "custom":
            return
        if k == "auto":
            rgb = self.last.get("base")
            if rgb is None:
                return
            res = dv.auto_wb(rgb)
            t, ti = res["temp"], res["tint"]
        else:
            t, ti = WB_VALUES[k]
        items = self.targets()
        self._write(items, {"temp": float(t), "tint": float(ti)})
        self._show_value("temp", t)
        self._show_value("tint", ti)
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData(k)))
        self._commit(items, f"White Balance: {self.c_wb.currentText()}")

    def auto_wb(self):
        self._wb_preset("auto")

    def auto_tone(self):
        """Nút AI Auto Tone: cùng phép đo với FULL AUTO và AI Auto của Quick Develop, thêm phần cho biết AI nhận ra gì và học khi bạn chỉnh lại."""
        it, m = self.item, self.main
        if not it:
            return
        self.ai_learn_flush(rerun=True)
        auto = m.item_auto(it)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rgb = pipeline.tone_image(it.path, it.edit, auto, m.target_for(it) if auto else None, m.cfg, m.cam_of(it))
            res, info = ai_tone.auto_tone(rgb, it.edit or {}, style=m.ai_style(), with_info=True)
        except (OSError, ValueError) as e:
            m.statusBar().showMessage(f"Không đọc được {it.name}: {e}", 6000)
            return
        finally:
            QApplication.restoreOverrideCursor()
        others = [i for i in self.targets() if i is not it]
        self._write([it], res, drop=dv.TONE_KEYS + ("vibrance",))
        if "masks" in res:                       # vừa bỏ mask nâng người của bản cũ
            self._load_tool_data()
        for k in dv.TONE_KEYS + ("vibrance",) + tuple(k for k, _v in ai_tone.SKIN_LUM):
            self._show_value(k, dv.get(it.edit, k))
        self._commit([it], "AI Auto Tone")
        if others:                               # Auto Sync: mỗi ảnh được đo riêng, không chép số của ảnh này
            m.quick_dev.run_tone(others, manual=True)
        self._ai_pending = {"path": self.item.path, "info": info}
        self.l_ai.setText(ai_tone.describe(info))
        self.l_ai.setVisible(True)

    # ------------------------------------------------------------ học phong cách người dùng
    def ai_learn_flush(self, rerun=False):
        """Rời ảnh vừa chạy AI Auto Tone (hoặc chạy lại): so thông số hiện tại với thông số AI rồi ghi nhớ.
        rerun=True (bấm AI lại trên cùng ảnh): chỉ học nếu người dùng đã chỉnh, không tính là "đồng ý"."""
        p, self._ai_pending = getattr(self, "_ai_pending", None), None
        style = self.main.ai_style()
        if not p or not style.enabled:
            return
        it = self.main.catalog.by_path.get(p["path"]) if self.main.catalog else None
        if it is None:
            return
        ue = dict(it.edit or {})
        ai_e = p["info"].get("ai_edit", {})
        changed = any(abs(float(ue.get(k, 0)) - float(v)) > (0.04 if k == "exposure" else 2.5) for k, v in ai_e.items())
        if rerun and not changed:
            return
        try:
            learned = ai_tone.learn(p["info"], ue, style, it.name)
        except Exception as e:  # noqa: BLE001  (học hỏng không được làm hỏng thao tác chỉnh)
            self.main.log(f"AI Auto Tone: không ghi nhớ được ({e})")
            return
        if learned:
            self.main.statusBar().showMessage(f"AI đã ghi nhớ cách bạn chỉnh {it.name} — đã học {len(style)} ảnh", 5000)
            self.main.log(f"AI Auto Tone học phong cách từ {it.name} ({len(style)} mẫu)")

    def _ai_style_menu(self, btn):
        style = self.main.ai_style()
        m = QMenu(self)
        a1 = m.addAction("Học từ chỉnh sửa của tôi")
        a1.setCheckable(True)
        a1.setChecked(style.enabled)
        a2 = m.addAction("Áp phong cách đã học khi chạy AI")
        a2.setCheckable(True)
        a2.setChecked(style.apply)
        m.addSeparator()
        a_view = m.addAction(f"Phong cách đã học ({len(style)} ảnh)...")
        a_exp = m.addAction("Xuất phong cách ra file...")
        a_imp = m.addAction("Nhập phong cách từ file...")
        m.addSeparator()
        a_clr = m.addAction("Quên phong cách đã học...")
        a_exp.setEnabled(len(style) > 0)
        a_clr.setEnabled(len(style) > 0)
        act = m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))
        if act is a1:
            style.enabled = a1.isChecked()
            style.save()
        elif act is a2:
            style.apply = a2.isChecked()
            style.save()
        elif act is a_view:
            QMessageBox.information(self, "Phong cách AI đã học", style.summary() +
                                    "\n\nAI dùng thói quen chung của bạn, và ưu tiên cách bạn đã chỉnh những ảnh cùng loại "
                                    "cảnh (vd đá bóng đêm, trong nhà, chân dung). Càng chỉnh nhiều, AI càng giống bạn.")
        elif act is a_exp:
            path, _ = QFileDialog.getSaveFileName(self, "Xuất phong cách AI", "phong_cach_ai.json", "Phong cách (*.json)")
            if path:
                style.export(path)
                self.main.statusBar().showMessage(f"Đã xuất phong cách ({len(style)} ảnh)", 4000)
        elif act is a_imp:
            path, _ = QFileDialog.getOpenFileName(self, "Nhập phong cách AI", "", "Phong cách (*.json)")
            if path:
                try:
                    n = style.import_(path, merge=True)
                    QMessageBox.information(self, "Phong cách AI", f"Đã thêm {n} mẫu. Tổng: {len(style)} ảnh.")
                except (OSError, ValueError) as e:
                    QMessageBox.warning(self, "Phong cách AI", f"Không đọc được file: {e}")
        elif act is a_clr:
            if QMessageBox.question(self, "Quên phong cách", f"Xoá {len(style)} mẫu AI đã học từ bạn?") == \
                    QMessageBox.Yes:
                style.clear()
                self.main.statusBar().showMessage("Đã xoá phong cách AI đã học", 4000)

    def auto_noise(self):
        """Nút Auto của Noise Reduction: đo nhiễu ở độ phân giải gốc (vùng giữa ảnh) rồi đặt 2 thang."""
        if not self.item:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            lum, col = denoise.estimate_file(self.item.path)
        finally:
            QApplication.restoreOverrideCursor()
        vals = {"nr_lum": float(lum), "nr_color": float(col)}
        items = self.targets()
        self._write(items, vals)
        for k in vals:
            self._show_value(k, dv.get(self.item.edit, k))
        self._commit(items, "Noise Reduction: Auto")

    def auto_bw_mix(self):
        """B&W Mix tự động: màu nào tối (so với độ bão hoà) thì được nâng sáng để tách khối khi chuyển đen trắng."""
        rgb = self.last.get("geom")
        if rgb is None or not self.item:
            return
        import cv2
        hsv = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        vals = {}
        for i, c in enumerate(dv.COLORS8):
            ctr = dv.HUE_CENTERS[i]
            d = np.minimum(np.abs(H - ctr), 360 - np.abs(H - ctr))
            wgt = np.exp(-(d / 25) ** 2) * S
            vals[f"bw_{c}"] = 0.0 if wgt.sum() < 1e-3 else \
                float(np.clip(round((0.55 - float((V * wgt).sum() / wgt.sum())) * 80), -40, 40))
        items = self.targets()
        self._write(items, vals)
        for k in vals:
            self._show_value(k, dv.get(self.item.edit, k))
        self._commit(items, "B&W Mix: Auto")

    def _toggle_before(self, on):
        self.preview.show_before = on
        self.request(False)

    def set_view(self, mode):
        self.preview.mode = mode
        self.b_loupe.setChecked(mode == "loupe")
        self.b_compare.setChecked(mode != "loupe")
        if mode != "loupe":
            self.c_view.setCurrentIndex(max(0, self.c_view.findData(mode)))
        self.request(False)

    def cycle_view(self, mode):
        self.set_view("loupe" if self.preview.mode == mode else mode)

    def _overlay_mode(self, _i=0):
        self.preview.overlay_mode = self.c_overlay.currentData()
        self.preview.show_pins = self.preview.overlay_mode != "never"
        self.preview.update()

    def toggle_pins(self):
        i = self.c_overlay.findData("never" if self.preview.show_pins else "auto")
        self.c_overlay.setCurrentIndex(i)
        self._overlay_mode()

    def _pick_mode(self, on):
        if on:
            self.set_tool("wb")
        elif self.tool == "wb":
            self.set_tool(None)

    def _on_pick(self, fx, fy):
        """Ống hút WB: fx, fy là toạ độ trên ảnh đang xem (0..1)."""
        pm = self.preview.after
        if not pm or not self.item:
            return
        img = pm.toImage().convertToFormat(QImage.Format_RGB888)
        w, h = img.width(), img.height()
        cx, cy = int(fx * w), int(fy * h)
        vals = []
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                c = img.pixelColor(min(max(cx + dx, 0), w - 1), min(max(cy + dy, 0), h - 1))
                vals.append((c.redF(), c.greenF(), c.blueF()))
        e = self.item.edit or {}
        t, ti = dv.wb_from_sample(np.mean(vals, axis=0), dv.get(e, "temp"), dv.get(e, "tint"))
        items = self.targets()
        self._write(items, {"temp": float(round(t)), "tint": float(round(ti))})
        self._show_value("temp", round(t))
        self._show_value("tint", round(ti))
        self.c_wb.setCurrentIndex(max(0, self.c_wb.findData("custom")))
        self.b_pick.setChecked(False)
        self._commit(items, "White Balance: ống hút")

    # ------------------------------------------------------------ vectorscope
    def _scope_changed(self):
        self.main.save_cfg()
        out = self.last.get("out")
        if self.scope.on() and out is not None:
            self.scope.set_data(scope_data(out))

    def _hist_menu(self, pos):
        m = QMenu(self)
        a = m.addAction("Vectorscope")
        a.setCheckable(True)
        a.setChecked(self.scope.state.get("show", True))
        a.triggered.connect(self.scope.show_scope)
        m.exec(self.hist.mapToGlobal(pos))

    # ------------------------------------------------------------ histogram kéo / cảnh báo cháy
    def _hist_drag(self, key, value, dragging):
        self.set_value(key, value, dragging)

    def _clip_toggled(self, lo, hi):
        self.clip = (lo, hi)
        self.request(False)

    def toggle_clipping(self):
        on = not (self.clip[0] and self.clip[1])
        self.hist.clip_lo = self.hist.clip_hi = on
        self.hist.update()
        self._clip_toggled(on, on)

    # ============================================================ zoom / navigator
    def set_zoom(self, z, anchor=None, center=False):
        if isinstance(z, float):
            self.click_zoom = z              # mức phóng to khi nhấp chuột lên ảnh (như Navigator của LrC)
        self.preview.zoom_at(z, anchor, center=center)
        i = self.c_zoom.findData(z)
        if i >= 0:
            self.c_zoom.setCurrentIndex(i)
        idx = {"fit": 0, "fill": 1, 1.0: 2, 2.0: 3}.get(z)
        for j, b in enumerate(self.nav_zoom.buttons()):
            b.setChecked(j == idx)
        self._zoom_changed()
        self.request(False)

    def toggle_zoom(self):
        """Z / Space: Fit <-> mức phóng to đang chọn (mặc định 1:1), lấy tâm ảnh làm neo."""
        self.set_zoom("fit" if self.preview.zoomed() else getattr(self, "click_zoom", 1.0))

    def _zoom_request(self, z, pos):
        """Nhấp chuột lên ảnh: z None = phóng to tại điểm nhấp, "fit" = thu về vừa khung."""
        self.set_zoom(getattr(self, "click_zoom", 1.0) if z is None else z, pos, z is None and self.preview.center_zoom)

    def zoom_step(self, d):
        """Ctrl + / Ctrl - (như LrC): tăng / giảm một nấc zoom."""
        levels = ["fit", "fill", 0.25, 0.5, 1.0, 2.0, 3.0, 4.0]
        z = self.preview.zoom
        i = levels.index(z) if z in levels else (4 if isinstance(z, float) and z >= 1 else 0)
        self.set_zoom(levels[min(max(i + d, 0), len(levels) - 1)])

    def _nav_pan(self, u, v):
        if self.preview.zoomed():
            self.preview.zc = [u, v]
            self.preview.update()
            self._zoom_changed()

    def _zoom_changed(self):
        self.navigator.zoomed = self.preview.zoomed()
        self.navigator.view = self.preview.visible_rect01()
        self.navigator.update()
        self._resized()


    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()


