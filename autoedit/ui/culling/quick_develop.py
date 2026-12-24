"""Panel Quick Develop kiểu Lightroom (Library) cho module Culling: áp nhanh cho nhiều ảnh một lúc.

Các nút << < > >> CỘNG / TRỪ tương đối vào thiết lập hiện có của từng ảnh (như LrC), không ghi đè."""
from __future__ import annotations

import pickle
from functools import partial

from PySide6.QtCore import Qt, QThreadPool, Slot
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from autoedit.engine import colormatch, develop as dv, flicker, raw, skintone
from autoedit.library import jobpool, pipeline
from autoedit.engine.develop import TONE_KEYS
from autoedit.ui.common.icons import icon
from autoedit.ui.common.jobs import FnJob, FnSignal
from autoedit.ui.develop.skin_box import SkinBox
from autoedit.ui.develop.smartdn_ui import SmartBox

QD_CSS = """
#quickDev QPushButton#qdStep { min-width:26px; max-width:30px; padding:1px 0px; min-height:16px; font-size:12px; border-radius:5px; }
#quickDev QComboBox { min-width:90px; combobox-popup:0; }
#quickDev { background:#242424; }
#quickDev QToolButton#qdArrow { border:none; background:transparent; padding:0; }
#quickDev QLabel { color:#c4c4c4; }
#quickDev QLabel#qdName { color:#c8c8c8; }
#quickDev QLabel#qdSub { color:#8a8a8a; }
"""

# key: (nhãn, bước nhỏ, bước lớn, min, max)
STEPS = {
    "temp": ("Temp", 5, 20, -100, 100),
    "tint": ("Tint", 5, 20, -100, 100),
    "exposure": ("Exposure", 1 / 3, 1.0, -5, 5),
    "contrast": ("Contrast", 5, 20, -100, 100),
    "highlights": ("Highlights", 5, 20, -100, 100),
    "shadows": ("Shadows", 5, 20, -100, 100),
    "whites": ("Whites", 5, 20, -100, 100),
    "blacks": ("Blacks", 5, 20, -100, 100),
    "clarity": ("Clarity", 5, 20, -100, 100),
    "vibrance": ("Vibrance", 5, 20, -100, 100),
    "saturation": ("Saturation", 5, 20, -100, 100),
}

# cân bằng trắng: (nhãn, temp, tint) tương đối so với lúc chụp (ảnh JPG)
WB_PRESETS = [
    ("asshot", "Như lúc chụp", 0, 0),
    ("auto", "Auto (theo đích màu)", None, None),
    ("cloudy", "Trời mây", 10, 2),
    ("shade", "Bóng râm", 18, 4),
    ("tungsten", "Đèn sợi đốt", -35, 0),
    ("fluor", "Đèn huỳnh quang", -22, 12),
    ("flash", "Flash", 6, 0),
]

TONE_BASIC = ["exposure", "clarity", "vibrance"]
TONE_FULL = ["exposure", "contrast", "highlights", "shadows", "whites", "blacks", "clarity", "vibrance"]


FEW = 2                 # từng này ảnh trở xuống thì tính ngay trong app, khỏi chờ mở tiến trình
FULL = "FULL AUTO"

# việc tự làm cho ảnh mới của Live Ingest: khoá trong cfg["live"] -> (tên, mô tả). Dùng ở đây và ở hộp Cài đặt Live Ingest
LIVE_AUTO = {
    "ai_tone": ("AI Auto Tone", "Bật: mỗi ảnh mới vào qua Live Ingest được AI Auto Tone ngay (chạy nền),\n"
                                "sau preset khi nhập (nếu có). Không tự xuất."),
    "full_auto": (FULL, "Bật: mỗi ảnh mới vào qua Live Ingest được FULL AUTO ngay (chạy nền): khử nháy đèn nếu có, AI Auto Tone,\n"
                        "màu da, khử nhiễu nếu ảnh có nhiễu. Đã gồm AI Auto Tone. Không tự xuất."),
    "bright": ("Trắng da", "Bật: da mọi người trong mỗi ảnh mới vào qua Live Ingest được làm trắng sáng ngay, như nút Trắng da.\n"
                           "Dùng cùng FULL AUTO, AI Auto Tone hay preset nào cũng được."),
}

JOBS = {"tone": pipeline.tone_job, "mix": pipeline.mix_job, "full": pipeline.full_job}
# các thanh bị thay khi chạy Auto (thanh khác giữ nguyên)
TONE = {*TONE_KEYS, "vibrance"}
DROP = {"tone": TONE, "mix": set(colormatch.HSL_KEYS), "full": {*TONE, *skintone.KEYS, "sd_amt", "sd_sharp", "sd_tex"}}


FULL_CSS = ("QPushButton#fullAuto{background:#2f6fd6;color:#ffffff;border:1px solid #4d8af0;border-radius:7px;padding:8px 10px;"
            "min-height:18px;font-size:13px;font-weight:700} QPushButton#fullAuto:hover{background:#3d7ee6}"
            "QPushButton#fullAuto:pressed{background:#2760bd} QPushButton#fullAuto:disabled{background:#32455f;color:#9fb2cc;border-color:#3d526f}")


def full_button(run):
    """Nút FULL AUTO, dùng chung cho Quick Develop và cột phải tab Develop."""
    b = QPushButton(icon("bolt", 18, "#ffffff"), FULL)
    b.setObjectName("fullAuto")
    b.setStyleSheet(FULL_CSS)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip("Một nút cho các ảnh đang chọn, AI tự đo và tự đặt thông số cho từng ảnh:\n"
                 "1. Khử nháy đèn, nếu ảnh bị nháy   2. AI Auto Tone   3. Auto trắng da   4. Smart Denoise, nếu ảnh có nhiễu\n"
                 "Các thanh khác bạn đã chỉnh giữ nguyên. Không tự xuất: bạn xem lại rồi mới xuất.")
    b.clicked.connect(lambda: run())
    return b


SKIN_CSS = ("QPushButton#brightSkin{background:#3a3436;color:#ffe3e0;border:1px solid #7d6163;border-radius:7px;padding:8px 10px;"
            "min-height:18px;font-size:13px;font-weight:600} QPushButton#brightSkin:hover{background:#4a4043}"
            "QPushButton#brightSkin:pressed{background:#2f2a2c}"
            "QPushButton#brightSkin:checked{background:#d98f8a;color:#2a1614;border-color:#efb3ae}"
            "QPushButton#brightSkin:checked:hover{background:#e39d98}")


def skin_button(run):
    """Nút Trắng da cạnh FULL AUTO, dùng chung cho Quick Develop và cột phải tab Develop."""
    b = QPushButton(icon("face", 18, "#ffcfca", "#2a1614"), "Trắng da")
    b.setObjectName("brightSkin")
    b.setCheckable(True)
    b.setStyleSheet(SKIN_CSS)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip("Bấm một phát, da mọi người trong các ảnh đang chọn trắng sáng lên. Chỉ da đổi: áo, nền, ánh sáng giữ nguyên.\n"
                 "Dùng kèm preset nào cũng được, bấm trước hay sau đều vậy. Bấm lần nữa để tắt.\n"
                 "Bật rồi thì các thanh Mức, Sáng, Hồng, Đậm hiện ra ngay bên dưới (ở Develop: Color Mixer > Da người).")
    b.clicked.connect(lambda: run())
    return b


def is_bright(edit):
    """Ảnh đang bật Trắng da của nút này."""
    return dv.get(edit, "skin_amt") > 0 and dv.get(edit, "skin_look") == "bright"


class QuickDevelop(QWidget):
    """Saved Preset / White Balance / Tone Control (thu gọn được) / Reset All, như Quick Develop của LrC."""

    def __init__(self, main, scope_combo=True):
        super().__init__()
        self.main = main
        self.setObjectName("quickDev")
        self.setStyleSheet(QD_CSS)
        self.undo_stack = []
        self.pool = QThreadPool()        # loạt ít ảnh; loạt nhiều ảnh chạy ở main.pool (JobPool)
        self.pool.setMaxThreadCount(FEW)
        self.sig = FnSignal()
        self.stopped = set()             # các lượt Auto đã bấm Huỷ
        self.sig.done.connect(self._auto_done, Qt.QueuedConnection)
        self.batches = {}                 # lô Auto đang tính: id -> {left, items, err, label, kind, btn}
        self.batch_id = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 8, 8)
        lay.setSpacing(4)

        self.b_full = full_button(self.full_auto)
        self.full_items = []                   # ảnh của lượt FULL AUTO gần nhất
        self.wait_full = []                    # ảnh tới lúc FULL AUTO đang chạy (Live Ingest, hoặc bấm nút cho nhóm khác): làm ngay sau đó
        self.full_since = None                 # đang chờ dò nháy đèn cho lượt FULL AUTO: số lượt của flicker lúc bấm
        self.b_bright = skin_button(self.bright_skin)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.b_full, 1)
        top.addWidget(self.b_bright)
        lay.addLayout(top)
        self.skin = SkinBox(main, self.items, self._first, self._skin_write, label_w=80)       # hiện ra khi ảnh đang bật Trắng da
        for row in self.skin.rows.values():
            row.make_flat()
        lay.addWidget(self.skin)
        lay.addSpacing(4)
        self._ui_presets(scope_combo, main, lay)
        self.rows = {}
        self.gap_rows = []
        self.wb_box = self._rows(["temp", "tint"])
        lay.addWidget(self.wb_box)
        self.tone_box = self._rows(TONE_FULL + ["saturation"], gaps=("highlights", "clarity"))
        lay.addWidget(self.tone_box)

        self._ui_bottom(main, lay)
        app = main.cfg["app"]
        self.wb_open = bool(app.get("qd_wb_open", False))
        self.tone_open = bool(app.get("qd_tone_open", False))
        self._apply_expand()
        self.reload_presets()

    def _ui_presets(self, scope_combo, main, lay):
        """Khối trên: phạm vi, preset, cân bằng trắng, AI Auto, tự áp cho ảnh mới."""
        g = QGridLayout()
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(4)
        g.setVerticalSpacing(5)
        r = 0
        if scope_combo:
            g.addWidget(self._name("Áp cho"), r, 0)
            self.c_scope = QComboBox()
            self.c_scope.addItem("Ảnh đang chọn", "sel")
            self.c_scope.addItem("Tất cả ảnh đang hiện", "all")
            self.c_scope.activated.connect(lambda _i: self.smart.refresh())
            g.addWidget(self.c_scope, r, 1, 1, 2)
            r += 1
        else:
            self.c_scope = None
        g.addWidget(self._name("Saved Preset"), r, 0)
        self.c_preset = QComboBox()
        self.c_preset.activated.connect(self._preset_chosen)
        g.addWidget(self.c_preset, r, 1, 1, 2)
        r += 1
        g.addWidget(self._name("White Balance"), r, 0)
        self.c_wb = QComboBox()
        for k, t, _a, _b in WB_PRESETS:
            self.c_wb.addItem(t, k)
        self.c_wb.activated.connect(self._wb_chosen)
        g.addWidget(self.c_wb, r, 1)
        self.a_wb = self._arrow(g, r, lambda: self._expand("wb"))
        r += 1
        g.addWidget(self._name("Tone Control"), r, 0)
        self.b_auto = QPushButton(icon("spark", 16, "#8fbcf5"), "AI Auto")
        self.b_auto.setToolTip("AI Auto Tone cho từng ảnh: đo sáng theo da người, không kể nền, và tự đặt Exposure, "
                               "Contrast, Highlights, Shadows, Whites, Blacks (sửa lại được ở tab Develop)")
        self.b_auto.clicked.connect(self.auto_tone)
        g.addWidget(self.b_auto, r, 1)
        self.a_tone = self._arrow(g, r, lambda: self._expand("tone"))
        r += 1
        g.addWidget(self._name("Color Mixer"), r, 0)
        self.b_mix = QPushButton("Auto")
        self.b_mix.setToolTip("Tự cân màu cho từng ảnh: kéo các kênh màu (da, cỏ, trời...) về màu tự nhiên, chỉ đổi các thanh Color Mixer,\n"
                              "cân bằng trắng giữ nguyên. Như nút Auto của Color Mixer trong Develop. Sửa lại được ở tab Develop.")
        self.b_mix.clicked.connect(self.auto_mix)
        g.addWidget(self.b_mix, r, 1)
        r += 1
        self.k_live_preset = QCheckBox("Tự áp preset cho ảnh mới (Live Ingest):")
        self.k_live_preset.setToolTip("Bật: mỗi ảnh mới vào (Live Ingest, Ingest, mở thư mục) được áp ngay preset chọn ở dưới.\n"
                                      "Tắt: ảnh mới giữ nguyên. Ảnh đã có trong danh sách không bị đổi.")
        self.k_live_preset.toggled.connect(self._live_preset_toggled)
        g.addWidget(self.k_live_preset, r, 0, 1, 3)
        r += 1
        self.c_live_preset = QComboBox()
        self.c_live_preset.setToolTip("Preset tự áp cho ảnh mới")
        self.c_live_preset.activated.connect(lambda _i: self._live_preset_chosen())
        g.addWidget(self.c_live_preset, r, 0, 1, 3)
        r += 1
        self.live_boxes = {}
        for key, (name, tip) in LIVE_AUTO.items():
            k = self.live_boxes[key] = QCheckBox(f"Tự {name} cho ảnh Live Ingest")
            k.setToolTip(tip)
            k.toggled.connect(partial(self._live_toggled, key))
            g.addWidget(k, r, 0, 1, 3)
            r += 1
        self.k_live_tone, self.k_live_full, self.k_live_bright = (self.live_boxes[k] for k in ("ai_tone", "full_auto", "bright"))
        main.__dict__.setdefault("_quick_devs", []).append(self)     # cửa sổ chính + cửa sổ xem lớn
        lay.addLayout(g)

    def _ui_bottom(self, main, lay):
        """Khối dưới: Smart Denoise / Deflicker, Hoàn tác, Reset All, dòng trạng thái."""
        self.smart = SmartBox(main, self.items, self._first, self._smart_write, label_w=80)
        for row in self.smart.rows.values():
            row.make_flat()
        lay.addSpacing(4)
        lay.addWidget(self.smart)
        lay.addSpacing(4)

        h = QHBoxLayout()
        self.b_undo = QPushButton(icon("undo", 16, "#d0d0d0"), "Hoàn tác")
        self.b_undo.setToolTip("Hoàn tác lần áp Quick Develop gần nhất")
        self.b_undo.clicked.connect(self.undo)
        self.b_undo.setEnabled(False)
        b = QPushButton("Reset All")
        b.setToolTip("Xoá mọi chỉnh tay của các ảnh (giữ tuỳ chọn auto riêng)")
        b.clicked.connect(self.reset_all)
        h.addWidget(self.b_undo)
        h.addStretch(1)
        h.addWidget(b)
        lay.addLayout(h)
        self.l_status = QLabel("")
        self.l_status.setObjectName("qdSub")
        self.l_status.setWordWrap(True)
        lay.addWidget(self.l_status)

    # ------------------------------------------------------------ dựng
    def _name(self, t):
        lab = QLabel(t)
        lab.setObjectName("qdName")
        return lab

    def _arrow(self, g, r, fn):
        b = QToolButton()
        b.setObjectName("qdArrow")
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip("Mở rộng / thu gọn")
        b.clicked.connect(fn)
        b.setFixedWidth(18)
        g.addWidget(b, r, 2)
        return b

    def _rows(self, keys, gaps=()):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(1)
        g.setVerticalSpacing(2)
        for r, k in enumerate(keys):
            name, small, big, _lo, _hi = STEPS[k]
            lab = QLabel(name)
            lab.setObjectName("qdSub")
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lab.setMinimumWidth(70)
            cells = [lab]
            g.addWidget(lab, r, 0)
            g.setColumnStretch(0, 1)
            for c, (txt, d) in enumerate((("«", -big), ("‹", -small), ("›", small), ("»", big))):
                b = QPushButton(txt)
                b.setObjectName("qdStep")
                b.setAutoRepeat(False)
                unit = " EV" if k == "exposure" else ""
                b.setToolTip(f"{name} {'+' if d > 0 else ''}{d:.2f}{unit}".replace(".00", ""))
                b.clicked.connect(lambda _=False, k=k, d=d: self.step(k, d))
                g.addWidget(b, r, c + 1)
                cells.append(b)
            if k in gaps and r:
                self.gap_rows.append((g, r))
            self.rows[k] = cells
        return w

    def _expand(self, which):
        if which == "wb":
            self.wb_open = not self.wb_open
        else:
            self.tone_open = not self.tone_open
        a = self.main.cfg["app"]
        a["qd_wb_open"], a["qd_tone_open"] = self.wb_open, self.tone_open
        self._apply_expand()

    def _apply_expand(self):
        self.wb_box.setVisible(self.wb_open)
        for b, on in ((self.a_wb, self.wb_open), (self.a_tone, self.tone_open)):
            b.setIcon(icon("chev_d" if on else "chev_r", 14, "#9a9a9a"))
        show = set(TONE_FULL + ["saturation"]) if self.tone_open else set(TONE_BASIC)
        for g, r in self.gap_rows:
            g.setRowMinimumHeight(r, 24 if self.tone_open else 0)
        for k in TONE_FULL + ["saturation"]:
            for wdg in self.rows[k]:
                wdg.setVisible(k in show)

    def reload_presets(self):
        from autoedit.ui.common.shell import fill_presets
        for c, none in ((self.c_preset, "Chọn preset để áp"), (self.c_live_preset, "(chọn preset)")):
            c.blockSignals(True)
            fill_presets(c, self.main, none)
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)     # tên dài không nới rộng panel
            c.view().setMinimumWidth(c.view().sizeHintForColumn(0) + 24)
            c.blockSignals(False)
        self.sync_live()

    def sync_live(self):
        """Ô "Tự áp preset cho ảnh mới" theo cấu hình (đổi được ở nhiều nơi)."""
        self.k_live_preset.blockSignals(True)
        self.k_live_preset.setChecked(bool(self.main.ingest_preset()))
        self.k_live_preset.blockSignals(False)
        self.c_live_preset.setCurrentIndex(max(0, self.c_live_preset.findData(self.main.live_cfg().get("preset") or "")))
        for key, k in self.live_boxes.items():
            k.blockSignals(True)
            k.setChecked(bool(self.main.live_cfg().get(key)))
            k.blockSignals(False)
        self.k_live_tone.setEnabled(not self.k_live_full.isChecked())            # FULL AUTO đã gồm AI Auto Tone

    def _live_preset_toggled(self, on):
        name = self.c_live_preset.currentData()
        if on and not name:
            self.sync_live()
            self.l_status.setText("Chọn preset ở ô bên dưới để bật.")
            self.c_live_preset.showPopup()
            return
        self.main.set_ingest_preset(on=on)
        self.l_status.setText(f"Ảnh mới sẽ được áp preset '{name}'." if on else "Đã tắt tự áp preset cho ảnh mới.")

    def _live_preset_chosen(self):
        name = self.c_live_preset.currentData()
        self.main.set_ingest_preset(name)
        self.l_status.setText(f"Ảnh mới sẽ được áp preset '{name}'." if name else "Đã tắt tự áp preset cho ảnh mới.")

    def showEvent(self, e):
        super().showEvent(e)
        self.reload_presets()

    def _live_toggled(self, key, on):
        self.main.live_cfg()[key] = bool(on)
        self.main.save_cfg()
        self.main.sync_quick_devs()
        name = LIVE_AUTO[key][0]
        self.l_status.setText(f"Ảnh mới vào qua Live Ingest sẽ được {name}." if on else f"Đã tắt {name} tự động cho ảnh Live Ingest.")

    # ------------------------------------------------------------ ảnh mới của Live Ingest
    def live_arrived(self, items):
        """Làm những gì đang tích cho ảnh vừa vào, sau preset khi nhập."""
        lc = self.main.live_cfg()
        if lc.get("bright"):
            self.set_bright(items, True, "Trắng da (Live Ingest)")
        if lc.get("full_auto"):
            self.wait_full += items
            self.next_full()
        elif lc.get("ai_tone"):
            self.run_tone(items, "AI Auto Tone (Live Ingest)")

    def next_full(self):
        """FULL AUTO cho các ảnh đang chờ, nếu không có lượt nào đang chạy."""
        cat = self.main.catalog
        self.wait_full = [i for i in self.wait_full if cat and cat.by_path.get(i.path) is i]         # ảnh vừa bị gỡ, thư mục vừa đổi: thôi
        if self.wait_full and not self.full_busy():
            items, self.wait_full = self.wait_full, []
            self._full(items, False)

    def full_busy(self):
        return self.busy("full") or self.full_since == self.main.flicker.gen

    # ------------------------------------------------------------ áp dụng
    def items(self):
        m = self.main
        if self.c_scope is not None and self.c_scope.currentData() == "all":
            from autoedit.ui.common.widgets import ItemRole
            return [m.proxy.index(r, 0).data(ItemRole) for r in range(m.proxy.rowCount())]
        return m.selected_items() or ([m.current_item()] if m.current_item() else [])

    def _first(self):
        """Ảnh mẫu của khối Smart Denoise: tấm đứng đầu trong các ảnh đang chọn."""
        its = self.items()
        if len(its) < 2 or (self.c_scope is not None and self.c_scope.currentData() == "all"):
            return its[0] if its else None
        from autoedit.ui.common.widgets import ItemRole
        return min(self.main.view.selectionModel().selectedIndexes(), key=lambda i: i.row()).data(ItemRole)

    def _smart_write(self, items, updates, label, dragging):
        """Kéo thanh: chỉ ghi khi thả chuột. Ánh sáng, màu của từng ảnh giữ nguyên."""
        if dragging or not items:
            return
        self._snapshot(items, label)
        fix = self.main.flicker.with_fix if updates.get("flicker_amt") else lambda _it, e: e
        for it in items:
            it.edit = dv.clean(fix(it, {**(it.edit or {}), **updates}))
        self._commit(items, f"{label} cho {len(items)} ảnh")

    def _skin_write(self, items, updates, label, dragging):
        """Khối Da người: ảnh nào trong loạt chưa bật thì nhận trọn thiết lập da của ảnh mẫu, để cả loạt cùng đổi."""
        if dragging or not items:
            return
        self._snapshot(items, label)
        ref = self._first()
        whole = {k: dv.get(ref.edit, k) for k in skintone.KEYS} if ref else {}
        for it in items:
            it.edit = dv.clean({**(it.edit or {}), **(whole if dv.get(it.edit, "skin_amt") <= 0 else {}), **updates})
        self.main.develop_tab._push_history(items, label)
        self._commit(items, f"{label} cho {len(items)} ảnh")

    def _snapshot(self, items, label):
        self.undo_stack.append((label, [(it, dict(it.edit or {})) for it in items]))
        del self.undo_stack[:-20]
        self.b_undo.setEnabled(True)

    def _commit(self, items, msg):
        """Báo cho cả app biết các ảnh này vừa đổi thiết lập."""
        if not items:
            return
        m = self.main
        m.develop_tab.editChanged.emit(items)
        m.develop_tab.refresh()
        self.l_status.setText(msg)
        m.log("Quick Develop: " + msg)
        if getattr(m, "big", None) is not None and m.big_open():
            m.big.refresh_state()

    def step(self, key, delta):
        items = self.items()
        if not items:
            self.l_status.setText("Chưa chọn ảnh nào.")
            return
        self._snapshot(items, key)
        lo, hi = STEPS[key][3], STEPS[key][4]
        for it in items:
            e = dict(it.edit or {})
            v = float(dv.get(e, key)) + delta
            e[key] = round(min(max(v, lo), hi), 2 if key == "exposure" else 1)
            it.edit = dv.clean(e)
        unit = " EV" if key == "exposure" else ""
        self._commit(items, f"{STEPS[key][0]} {'+' if delta > 0 else ''}{delta:.2f}{unit}".replace(".00", "") +
                     f" cho {len(items)} ảnh")

    def _preset_chosen(self, _i):
        name = self.c_preset.currentData()
        if not name:
            return
        items = self.items()
        if not items:
            return
        self._snapshot(items, "preset")
        self.main.develop_tab.apply_dev_preset(name, items)
        self.l_status.setText(f"Preset '{name}' cho {len(items)} ảnh")

    def _wb_chosen(self, _i):
        k = self.c_wb.currentData()
        items = self.items()
        if not items:
            return
        self._snapshot(items, "wb")
        _k, label, t, tn = next(p for p in WB_PRESETS if p[0] == k)
        for it in items:
            e = dict(it.edit or {})
            if k == "auto":
                e["auto"] = True
                e.pop("temp", None)
                e.pop("tint", None)
            else:
                e["temp"], e["tint"] = float(t), float(tn)
            it.edit = dv.clean(e)
        self._commit(items, f"Cân bằng trắng '{label}' cho {len(items)} ảnh")

    def auto_tone(self):
        self.run_tone(self.items(), "AI Auto Tone", manual=True)

    def auto_mix(self):
        self._run("mix", self.items(), "Color Mixer Auto", manual=True)

    def run_tone(self, items, label="AI Auto Tone", manual=False):
        """AI Auto Tone (nút AI Auto, hoặc ảnh mới của Live Ingest)."""
        self._run("tone", items, label, manual)

    def full_auto(self, items=None):
        """Nút FULL AUTO: khử nháy trước (độ sáng đổi thì mới đo tone được), rồi tone, màu da và khử nhiễu cho từng ảnh.
        Dừng ở thiết lập, không xuất. Đang chạy cho nhóm khác thì xếp hàng."""
        items = self.items() if items is None else items
        if not items:
            self.l_status.setText("Chưa chọn ảnh nào.")
        elif self.full_busy():
            known = {i.path for i in (*self.full_items, *self.wait_full)}
            late = [i for i in items if i.path not in known]
            if late:
                self._snapshot(late, FULL)
            self.wait_full = late + self.wait_full
            self.l_status.setText(f"{FULL} đang chạy, " + (f"{len(late)} ảnh này sẽ làm ngay sau đó." if late else "xem tiến độ ở góc trái thanh trên."))
        else:
            self._snapshot(items, FULL)
            self._full(items, True)

    def _full(self, items, manual):
        """manual: bấm nút (nút mờ đi tới khi xong); False: ảnh mới của Live Ingest, không chiếm chỗ trong Hoàn tác."""
        m, self.full_items = self.main, items
        for it in items:
            m.develop_tab._ensure_history(it)
        self.full_since = m.flicker.gen
        self.l_status.setText(f"{FULL}: đang dò nháy đèn {len(items)} ảnh...")

        def rest():
            self.full_since = None
            self._run("full", items, FULL if manual else f"{FULL} (Live Ingest)", manual)
        m.flicker.remove(items, then=rest)

    def bright_skin(self, items=None):
        """Nút Trắng da: bật cho mọi ảnh đang chọn; tất cả đã bật rồi thì tắt. Mỗi ảnh được đo riêng, AI tìm da ở nền."""
        items = self.items() if items is None else items
        if not items:
            self.l_status.setText("Chưa chọn ảnh nào.")
            self.show_bright()
            return
        self._snapshot(items, "Trắng da")
        self.set_bright(items, not all(is_bright(i.edit) for i in items))

    def set_bright(self, items, on, label="Trắng da"):
        """Bật hoặc tắt Trắng da cho các ảnh này."""
        dt = self.main.develop_tab
        for it in items:
            dt._ensure_history(it)
            e = {**(it.edit or {}), **({"skin_amt": skintone.LEVEL, "skin_look": "bright"} if on else {"skin_amt": 0.0})}
            if on and "mixer" in (e.get("off") or []):              # panel đang tắt: bật lại để thấy kết quả
                e["off"] = [g for g in e["off"] if g != "mixer"]
            it.edit = dv.clean(e)
        dt._push_history(items, label if on else f"Tắt {label}")
        self._commit(items, f"{label if on else f'Tắt {label}'} cho {len(items)} ảnh")
        self.show_bright()

    def show_bright(self):
        """Nút sáng lên khi mọi ảnh đang chọn đều đã bật; khối Da người mở ra theo ảnh đang chọn."""
        items = self.items() if self.main.catalog else []
        self.b_bright.setChecked(bool(items) and all(i is not None and is_bright(i.edit) for i in items))
        self.skin.refresh()

    def _full_done(self, items, note):
        """Mọi ảnh đã có thông số: ghi History, báo kết quả. Smart Denoise và tìm da chạy tiếp ở nền."""
        n = {"khử nháy": sum(flicker.active(i.edit) for i in items), "khử nhiễu": sum(dv.get(i.edit, "sd_amt") > 0 for i in items)}
        found = ", ".join(f"{k} {v}" for k, v in n.items() if v)
        self.main.develop_tab._push_history(items, FULL)
        self._commit(items, f"{note}: " + (found + " ảnh" if found else "không ảnh nào bị nhiễu hay nháy đèn"))
        self.next_full()

    def _run(self, kind, items, label, manual):
        """Tính riêng từng ảnh ở nền rồi ghi vào thiết lập. kind: khoá của JOBS (= tên trên thanh tiến trình)."""
        if not items:
            return
        pending = getattr(self.main.develop_tab, "_ai_pending", None)
        if kind != "mix" and pending and any(i.path == pending["path"] for i in items):       # học phần bạn đã chỉnh trước khi AI đặt số mới
            self.main.develop_tab.ai_learn_flush(rerun=True)
        m, btn = self.main, {"tone": self.b_auto, "mix": self.b_mix, "full": self.b_full}[kind]
        if manual:
            if kind != "full":                 # FULL AUTO đã ghi trước khi khử nháy
                self._snapshot(items, label)
            btn.setEnabled(False)
            self.l_status.setText(f"{label}: đang tính {len(items)} ảnh...")
        self.batch_id += 1
        b = self.batch_id
        w = self.batches[b] = {"left": len(items), "items": items, "err": 0, "label": label, "kind": kind,
                               "btn": btn if manual else None, "futs": []}
        m._act(kind)["total"] += len(items)
        m._act_kick()
        job, last = JOBS[kind], ()
        if kind != "mix":
            style = m.ai_style()
            last = (pickle.dumps(style) if len(style) else None,)
        for it in items:
            auto = m.item_auto(it)
            args = (it.path, dict(it.edit or {}), auto, m.target_for(it) if auto else None, m.cfg, m.cam_of(it), *last)
            if len(items) <= FEW:
                self.pool.start(FnJob(0, partial(job, *args), self.sig, (b, it)))
                continue
            r = raw.is_raw(it.path)
            mb = {"mix": jobpool.LIGHT, "tone": 350 if r else jobpool.LIGHT, "full": 700 if r else 350}[kind]       # FULL AUTO đo nhiễu trên ảnh cỡ gốc
            f = m.pool.submit(job, *args, first=True, mb=mb)
            w["futs"].append(f)
            f.add_done_callback(partial(self._from_pool, (b, it)))

    def _from_pool(self, tag, f):
        res = None if f.cancelled() else str(f.exception()) if f.exception() else f.result()
        try:
            self.sig.done.emit(0, res, tag)
        except RuntimeError:                # app đang đóng
            pass

    def stop(self, kind):
        """Bấm Huỷ trên thanh tiến trình: bỏ các ảnh còn trong hàng chờ, ảnh đang tính dở vẫn tính nốt. -> số ảnh đã bỏ."""
        if kind == "full":
            self.wait_full = []              # nhóm xếp hàng phía sau cũng thôi
        ids = {b for b, w in self.batches.items() if w["kind"] == kind}
        self.stopped |= ids
        return sum(f.cancel() for b in ids for f in self.batches[b]["futs"])

    def busy(self, kind):
        return any(w["kind"] == kind for w in self.batches.values())

    @Slot(int, object, object)
    def _auto_done(self, _gen, res, tag):
        b, it = tag
        w = self.batches.get(b)
        if w is None:
            return
        c = self.main._act(w["kind"])
        c["done"] += 1
        if isinstance(res, dict):
            drop, bright = DROP[w["kind"]], is_bright(it.edit)
            if w["kind"] == "full" and bright:                 # đang bật Trắng da: FULL AUTO không đổi về kiểu da thường
                drop, res = drop - set(skintone.KEYS), {k: v for k, v in res.items() if k not in skintone.KEYS}
            e = {k: v for k, v in (it.edit or {}).items() if k not in drop}
            e.update(res)
            if w["kind"] == "full" and e.get("off"):            # panel đang tắt: bật lại để thấy kết quả
                e["off"] = [g for g in e["off"] if g not in ("mixer", "detail")]
            it.edit = dv.clean(e)
        elif res is None and b in self.stopped:
            c["cancel"] += 1
            w["cancel"] = w.get("cancel", 0) + 1
        else:
            c["err"] += 1
            w["err"] += 1
        w["left"] -= 1
        self.main._act_kick()
        if w["left"] <= 0:
            del self.batches[b]
            self.stopped.discard(b)
            if w["btn"] is not None:
                w["btn"].setEnabled(True)
            note = f"{w['label']} cho {len(w['items']) - w.get('cancel', 0)} ảnh" + (f" ({w['err']} lỗi)" if w["err"] else "")
            self._full_done(w["items"], note) if w["kind"] == "full" else self._commit(w["items"], note)

    def reset_all(self):
        items = self.items()
        if not items:
            return
        self._snapshot(items, "reset")
        for it in items:
            it.edit = dv.overrides(it.edit)
        self.c_preset.setCurrentIndex(0)
        self.c_wb.setCurrentIndex(0)
        self._commit(items, f"Reset All cho {len(items)} ảnh")

    def undo(self):
        if not self.undo_stack:
            return
        label, snap = self.undo_stack.pop()
        for it, e in snap:
            it.edit = e
        self.b_undo.setEnabled(bool(self.undo_stack))
        self._commit([it for it, _ in snap], f"Đã hoàn tác ({label}) cho {len(snap)} ảnh")
