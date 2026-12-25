"""Panel "Lọc hỗ trợ" (Assisted Culling) gắn trong cột trái của tab Culling, như các panel thu gọn được của
Library trong Lightroom Classic. Gồm 4 mục con thu gọn được (tam giác ▼ / ◀):

- Tiêu chí: không có mặt, mặt mờ, chủ thể mờ, ngưỡng mắt — mỗi dòng có biểu đồ phân bố của thư viện (bấm / kéo
  để đặt ngưỡng), ô số và số ảnh sẽ bị loại cập nhật ngay; công tắc Xét mắt nhắm (AI) + bỏ qua mặt biểu cảm.
- Cầu thủ: nhận dạng từng cầu thủ rồi stack lại, và chỉ lấy N ảnh đẹp nhất chia đều cho mọi người (players_ui.py).
- Ảnh trùng: loạt chụp theo thời gian hoặc nhận diện chuỗi ảnh lặp, giữ N ảnh tốt nhất.
- Màu: đích Auto màu, Bù màu theo máy, Preset màu..., Hiệu chỉnh màu theo máy... (mục "LỌC & MÀU" cũ).
- Thanh Chạy lọc ở đáy panel (runbar): số ảnh sẽ bị loại, phạm vi, Chạy lọc / Bỏ dấu, kết quả.

Mọi thay đổi được lưu vào cấu hình ngay (không cần nút Lưu)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from autoedit.library import cull, moments
from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon
from autoedit.ui.culling.players_ui import TIGHT

SENS = [("low", "Thấp — tách nhóm ngay khi khung hình đổi một chút"), ("medium", "Vừa (khuyên dùng)"),
        ("high", "Cao — chỉ tách khi máy lia hẳn sang cảnh khác")]
MOST = (50, 100, 200, 300, 500)          # số ảnh muốn lấy có sẵn trong danh sách; gõ số khác cũng được
BINS = 25


class ScoreHist(QWidget):
    """Phân bố điểm nét 0..100 của thư viện; cột bên trái ngưỡng (bị loại) tô đỏ. Bấm/kéo để đặt ngưỡng."""
    picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(34)
        self.setMinimumWidth(220)
        self.counts = [0] * BINS
        self.thr = 0
        self.active = True
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Phân bố độ nét của các ảnh đã phân tích (trái = mờ, phải = nét). Bấm để đặt ngưỡng.")

    def set_scores(self, scores):
        c = [0] * BINS
        for v in scores:
            c[min(BINS - 1, int(v / 100 * BINS))] += 1
        self.counts = c
        self.update()

    def set_threshold(self, t, active=True):
        self.thr, self.active = t, active
        self.update()

    def _pick(self, e):
        self.picked.emit(int(round(max(0.0, min(1.0, e.position().x() / max(1, self.width()))) * 100)))

    mousePressEvent = mouseMoveEvent = _pick

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.WELL))
        p.drawRoundedRect(QRectF(0, 0, w, h), 5, 5)
        mx = max(self.counts) or 1
        bw = w / BINS
        for i, n in enumerate(self.counts):
            if not n:
                continue
            bh = max(2.0, (h - 4) * n / mx)
            low = (i + 0.5) / BINS * 100 < self.thr
            p.setBrush(QColor("#666666" if not self.active else "#e0605c" if low else "#5b96d8"))
            p.drawRoundedRect(QRectF(i * bw + 1, h - bh, bw - 2, bh), 1, 1)
        x = min(max(self.thr / 100 * w, 1.5), w - 1.5)
        p.setBrush(QColor("#f2f2f2" if self.active else "#808080"))       # vạch ngưỡng có núm: nhìn là biết kéo được
        p.drawRect(QRectF(x - .75, 0, 1.5, h))
        p.drawEllipse(QRectF(min(max(x - 3.5, 0), w - 7), h / 2 - 3.5, 7, 7))
        p.end()


CP_CSS = """
#cullPanel { background:#242424; }
#cullPanel QLabel#cpCount { color:#8a8a8a; font-size:10px; }
#cullPanel QLabel#cpHint { color:#8a8a8a; font-size:10px; }
#cullPanel QSpinBox { max-width:46px; }
#cullPanel QDoubleSpinBox { min-width:78px; max-width:84px; }
#cullRun { background:#242424; border-top:1px solid #323232; }
#cullRun QPushButton#cpFlat { padding:3px 6px; }
#cullRun QPushButton#cpDel { padding:3px 8px; }
#cullRun QPushButton#cpDel:enabled { color:#ff9a96; }
"""

CRIT = [  # key, on_key, thr_key, nhãn, mặc định, tooltip
    ("faceblur", "face_blur_on", "face_min", "Mặt mờ", 40,
     "Đo độ nét trên khuôn mặt lớn nhất (mặt nhỏ được đo trên bản ảnh lớn hơn). Ảnh không có mặt không bị xét."),
    ("subjblur", "subj_blur_on", "subj_min", "Chủ thể mờ", 30,
     "Đo độ nét trên đầu và thân chủ thể, không tính nền hai bên. Người nhoè sát ống kính mà phía sau có người nét thì chấm người phía sau. Bắt ảnh rung tay,\n"
     "lệch nét, người chạy bị nhoè. Kéo sang phải là khắt khe hơn."),
    ("eyes", "eyes_on", "eyes_min", "Loại theo ngưỡng mắt (thử)", 15,
     "Loại hẳn ảnh có mặt chính mở mắt dưới ngưỡng, kể cả khi ảnh nét (0 = nhắm hẳn, 50+ = mở). Thử nghiệm: "
     "thường không cần bật, chỉ cần “Xét mắt nhắm” là AI đã so mắt giữa các tấm cùng nhóm."),
]


class _Section(QWidget):
    """Mục con thu gọn được."""
    toggled = Signal(bool)

    def __init__(self, title, expanded=True):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.head = QPushButton(title.replace("&", "&&"))
        self.head.setObjectName("cpHead")
        self.head.setCursor(Qt.PointingHandCursor)
        self.head.setFlat(True)
        self.head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.head.clicked.connect(lambda: self.set_expanded(not self.expanded))
        lay.addWidget(self.head)
        self.body = QWidget()
        self.bl = QVBoxLayout(self.body)
        self.bl.setContentsMargins(8, 2, 4, 6)
        self.bl.setSpacing(5)
        lay.addWidget(self.body)
        self.expanded = None
        self.set_expanded(expanded)

    def set_expanded(self, on):
        on = bool(on)
        if on == self.expanded:
            return
        self.expanded = on
        self.body.setVisible(on)
        self.head.setIcon(icon("chev_d" if on else "chev_r", 14, "#8a8a8a"))
        self.toggled.emit(on)


class CullPanel(QWidget):
    """Lọc hỗ trợ gọn trong cột trái. main: MainWindow (cfg, save_cfg, model, run_cull, clear_auto_reject...)."""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.setObjectName("cullPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(CP_CSS)
        self._loading = False
        self._sig = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 6, 6)
        lay.setSpacing(2)
        app = main.cfg.get("app", {})
        sec_state = app.get("cull_sections", {})

        self._ui_criteria(sec_state, lay)
        self._ui_players(sec_state, lay)
        self._ui_moments(sec_state, lay)
        self._ui_duplicates(sec_state, lay)
        self._ui_color(sec_state, main, lay)
        lay.addStretch(1)

        self._ui_runbar()
        for key, s in (("crit", self.sec_crit), ("players", self.sec_players), ("moments", self.sec_moments), ("dup", self.sec_dup), ("color", self.sec_color)):
            s.toggled.connect(lambda on, key=key: self._sec_saved(key, on))

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self.main.save_cfg)
        self._poll = QTimer(self)               # ảnh mới được phân tích -> cập nhật số đếm
        self._poll.setInterval(1500)
        self._poll.timeout.connect(self._maybe_refresh)
        self._poll.start()
        self.load_from_cfg()

    def _ui_criteria(self, sec_state, lay):
        """Mục Tiêu chí: mỗi tiêu chí một ô tích, một biểu đồ điểm và một ngưỡng."""
        s1 = self.sec_crit = _Section("Tiêu chí", sec_state.get("crit", True))
        self.k_face = QCheckBox("Không có mặt người")
        self.k_face.setToolTip("Loại ảnh không nhận ra khuôn mặt nào (người quay lưng, cảnh, đồ vật...).")
        self.n_face = self._count_label()
        h = QHBoxLayout()
        h.addWidget(self.k_face, 1)
        h.addWidget(self.n_face)
        s1.bl.addLayout(h)
        self.k_whole = QCheckBox("Chủ thể bị cắt đầu, cắt chân")
        self.k_whole.setToolTip("Loại ảnh mà người chính bị mép khung cắt mất đầu, chân hay một bên người.\n"
                                "Người nhoè đứng sát ống kính không tính là chủ thể nếu phía sau có người được lấy nét.\n"
                                "Nhận dạng cầu thủ cũng theo ô này. Bỏ tích khi chụp chân dung, nửa người, trao giải.")
        self.n_whole = self._count_label()
        h = QHBoxLayout()
        h.addWidget(self.k_whole, 1)
        h.addWidget(self.n_whole)
        s1.bl.addLayout(h)
        self.rows = {}
        for key, on_key, thr_key, label, dflt, tip in CRIT:
            k = QCheckBox(label)
            k.setToolTip(tip)
            n = self._count_label()
            hist = ScoreHist()
            hist.setMinimumWidth(80)
            hist.setFixedHeight(24)
            spin = QSpinBox()
            spin.setRange(0, 100)
            spin.setToolTip("Ngưỡng: ảnh có điểm dưới mức này bị loại (bấm / kéo trên biểu đồ để đặt)")
            hist.picked.connect(spin.setValue)
            spin.valueChanged.connect(self._changed)
            k.toggled.connect(self._changed)
            top = QHBoxLayout()
            top.addWidget(k, 1)
            top.addWidget(n)
            bot = QHBoxLayout()
            bot.setContentsMargins(22, 0, 0, 2)
            bot.addWidget(hist, 1)
            bot.addWidget(spin)
            s1.bl.addLayout(top)
            s1.bl.addLayout(bot)
            self.rows[key] = (k, None, spin, hist, n, on_key, thr_key, dflt)
        self.k_eyes = QCheckBox("Xét mắt nhắm (AI)")
        self.k_eyes.setToolTip(
            "Bật: trong nhóm ảnh lặp, các tấm NÉT NGANG NHAU thì tấm chớp mắt bị xếp sau tấm mở mắt.\n"
            "Độ nét luôn ưu tiên trước: tấm nhắm mắt mà nét vẫn được giữ hơn tấm mở mắt mà mờ.\n"
            "Tắt cho cảnh cảm xúc (ăn mừng, cầu nguyện...): chỉ cần ảnh nét.")
        self.k_emo = QCheckBox("Bỏ qua mặt đang biểu cảm")
        self.k_emo.setToolTip("Miệng há to (hét, ăn mừng, cười to): mắt khép lúc đó là cảm xúc, không coi là chớp mắt.")
        s1.bl.addWidget(self.k_eyes)
        e2 = QHBoxLayout()
        e2.setContentsMargins(22, 0, 0, 0)
        e2.addWidget(self.k_emo)
        s1.bl.addLayout(e2)
        from autoedit.ai import faceai
        if not faceai.eyes_available():
            for wdg in (self.k_eyes, self.k_emo, self.rows["eyes"][0]):
                wdg.setEnabled(False)
                wdg.setToolTip("Thiếu mô hình AI khuôn mặt (autoedit/models) hoặc OpenCV quá cũ (cần 4.8+)")
        hc = QHBoxLayout()
        self.k_clip = QCheckBox("Cháy sáng quá")
        self.k_clip.setToolTip("Loại ảnh cháy sáng nhiều hoặc quá tối")
        hc.addWidget(self.k_clip)
        self.s_clip = QSpinBox()
        self.s_clip.setRange(1, 100)
        self.s_clip.setSuffix(" %")
        self.s_clip.setToolTip("Loại ảnh có vùng cháy sáng lớn hơn X% diện tích (và ảnh quá tối)")
        hc.addWidget(self.s_clip)
        hc.addStretch(1)
        s1.bl.addLayout(hc)
        self.k_dup = QCheckBox("Ảnh trùng")
        self.k_dup.setToolTip("Tích: Chạy lọc gom ảnh trùng và loại bớt, theo cách chọn ở mục Ảnh trùng bên dưới.\n"
                              "Không tích: Chạy lọc bỏ qua ảnh trùng.")
        s1.bl.addWidget(self.k_dup)
        self.k_dup.toggled.connect(lambda on: None if self._loading else self.sec_dup.set_expanded(on))
        self.k_dup.toggled.connect(self._mode_vis)
        for wdg in (self.k_face, self.k_whole, self.k_eyes, self.k_emo, self.k_clip, self.k_dup):
            wdg.toggled.connect(self._changed)
        self.s_clip.valueChanged.connect(self._changed)
        lay.addWidget(s1)

    def _ui_players(self, sec_state, lay):
        """Mục Cầu thủ: bật nhận dạng, mức tách, số ảnh muốn lấy."""
        s = self.sec_players = _Section("Cầu thủ", sec_state.get("players", True))
        self.k_players = QCheckBox("Nhận dạng cầu thủ (bóng đá)")
        self.k_players.setToolTip("Bật rồi bấm Chạy lọc: AI quét các ảnh, nhận ra từng cầu thủ và gom ảnh của mỗi người thành một stack,\n"
                                  "ảnh đẹp nhất lên đầu. Mỗi ảnh tính cho người chính: to, gần giữa, nét.\n"
                                  "AI nhìn mặt, tóc, áo, quần. Người quay lưng hay mặt nhoè có thể bị lẫn với đồng đội.\n"
                                  "Chạy ngay trên máy, không gửi ảnh đi đâu và không gắn tên ai.")
        s.bl.addWidget(self.k_players)
        self.w_players = QWidget()
        g = QGridLayout(self.w_players)
        g.setContentsMargins(22, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(4)
        self.c_most, self.c_each, self.c_ptight = QComboBox(), QComboBox(), QComboBox()
        self._number_box(self.c_most)
        self.c_most.setToolTip("Chỉ giữ bấy nhiêu ảnh đẹp nhất, chia đều cho mọi cầu thủ; ảnh còn lại được đánh dấu loại (không xoá).\n"
                               "Mỗi pha bóng lấy một tấm trước rồi mới tới tấm kế tiếp. Ảnh đã Tag luôn được giữ và tính vào số này.\n"
                               "Chọn trong danh sách hoặc gõ số bất kỳ.")
        self.c_each.addItem("Không giới hạn", 0)
        for n in (1, 2, 3, 4, 5, 8, 10):
            self.c_each.addItem(f"Tối đa {n} ảnh", n)
        self.c_each.setToolTip("Mỗi cầu thủ không quá bấy nhiêu ảnh. Đang đặt \"Chỉ lấy\" mà không đủ người thì app lấy thêm cho đủ số và báo cho bạn biết.")
        for k, (name, _join, _tip) in TIGHT.items():
            self.c_ptight.addItem(name, k)
        self.c_ptight.setToolTip("\n".join(f"{name}: {tip}" for name, _join, tip in TIGHT.values()))
        for r, (text, wdg) in enumerate((("Chỉ lấy", self.c_most), ("Mỗi người", self.c_each), ("Mức tách", self.c_ptight))):
            g.addWidget(QLabel(text), r, 0)
            g.addWidget(wdg, r, 1)
        g.setColumnStretch(1, 1)
        s.bl.addWidget(self.w_players)
        from autoedit.ai import players as ai_players
        if not ai_players.available():
            self.k_players.setEnabled(False)
            self.k_players.setToolTip("Thiếu mô hình AI (autoedit/models)")
        self.k_players.toggled.connect(self.w_players.setVisible)
        self.k_players.toggled.connect(self._changed)
        self.c_most.currentIndexChanged.connect(self._changed)
        self.c_each.currentIndexChanged.connect(self._changed)
        self.c_ptight.currentIndexChanged.connect(self._changed)
        lay.addWidget(s)

    def _ui_moments(self, sec_state, lay):
        """Mục Khoảnh khắc: nhận loại cảnh, chọn loại muốn lấy, số ảnh muốn lấy."""
        s = self.sec_moments = _Section("Khoảnh khắc", sec_state.get("moments", True))
        self.k_moment = QCheckBox("Ưu tiên khoảnh khắc đẹp (AI)")
        self.k_moment.setToolTip("Bật rồi bấm Chạy lọc: AI xem mỗi ảnh là cảnh gì (tranh bóng, xử lý bóng, thủ môn, ăn mừng...), ai đang cười, hét.\n"
                                 "Trong các tấm nét ngang nhau, tấm có khoảnh khắc đẹp hơn được xếp lên trước.\n"
                                 "AI học từ hai album futsal của giải. Ảnh không phải bóng đá thì chỉ xét biểu cảm.\n"
                                 "Mỗi ảnh chỉ xem một lần, chạy ngay trên máy.")
        s.bl.addWidget(self.k_moment)
        self.w_moments = QWidget()
        g = QGridLayout(self.w_moments)
        g.setContentsMargins(22, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(3)
        self.c_many = QComboBox()
        self._number_box(self.c_many)
        self.c_many.setToolTip("Chỉ giữ bấy nhiêu ảnh, chia theo tỉ lệ các loại cảnh của một bộ ảnh hoàn chỉnh; loại nào thiếu ảnh thì nhường cho loại khác.\n"
                               "Mỗi pha lấy một tấm trước. Ảnh đã Tag luôn được giữ và tính vào số này. Ảnh còn lại chỉ bị đánh dấu loại, không xoá.")
        self.l_many, self.l_many_players = QLabel("Chỉ lấy"), QLabel("Số ảnh muốn lấy: đặt ở mục Cầu thủ.")
        self.l_many_players.setObjectName("cpHint")
        g.addWidget(self.l_many, 0, 0)
        g.addWidget(self.c_many, 0, 1)
        g.addWidget(self.l_many_players, 1, 0, 1, 2)
        self.kinds = {}
        for r, key in enumerate(moments.KEYS):
            k, n = QCheckBox(moments.NAMES[key]), self._count_label()
            k.setToolTip("Bỏ tích: khi Chạy lọc, ảnh loại này bị đánh dấu loại.\nBấm số ảnh ở bên phải để chỉ xem loại này trên lưới.")
            n.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
            n.linkActivated.connect(lambda _u, key=key: self.main.show_moment(key))
            k.toggled.connect(self._changed)
            g.addWidget(k, r + 2, 0)
            g.addWidget(n, r + 2, 1, Qt.AlignRight)
            self.kinds[key] = (k, n)
        self.l_plain = QLabel("Bộ ảnh này không giống bóng đá, nên AI chỉ xét biểu cảm khuôn mặt.")
        self.l_plain.setObjectName("cpHint")
        self.l_plain.setWordWrap(True)
        g.addWidget(self.l_plain, len(self.kinds) + 2, 0, 1, 2)
        g.setColumnStretch(1, 1)
        s.bl.addWidget(self.w_moments)
        from autoedit.ai import moment
        if not moment.available():
            self.k_moment.setEnabled(False)
            self.k_moment.setToolTip("Thiếu mô hình AI (autoedit/models)")
        self.k_moment.toggled.connect(self._changed)
        self.k_moment.toggled.connect(self._moments_vis)
        self.k_players.toggled.connect(self._moments_vis)
        self.c_many.currentIndexChanged.connect(self._changed)
        lay.addWidget(s)

    def _moments_vis(self, *_):
        by_player = self.k_players.isChecked()
        self.w_moments.setVisible(self.k_moment.isChecked())
        self.l_many.setVisible(not by_player)
        self.c_many.setVisible(not by_player)
        self.l_many_players.setVisible(by_player)

    def _number_box(self, box):
        """Ô chọn hoặc gõ số ảnh muốn lấy."""
        box.setEditable(True)
        box.setInsertPolicy(QComboBox.NoInsert)
        box.addItem("Tất cả ảnh", 0)
        for n in MOST:
            box.addItem(f"{n} ảnh", n)
        box.lineEdit().editingFinished.connect(lambda: self._typed_number(box))

    @staticmethod
    def _number(box):
        """Số ảnh muốn lấy đang ghi trong ô (0 = tất cả)."""
        digits = "".join(ch for ch in box.currentText() if ch.isdigit())
        return min(int(digits), 99999) if digits else 0

    @staticmethod
    def _set_number(box, n):
        i = box.findData(n)
        if i >= 0:
            box.setCurrentIndex(i)
        box.setEditText("Tất cả ảnh" if not n else f"{n} ảnh")

    def set_pick(self, most, each=0, moment=False):
        """Số ảnh muốn lấy, mỗi người tối đa, có ưu tiên khoảnh khắc không."""
        self._set_number(self.c_most, most)
        if self.c_each.findData(each) < 0:
            self.c_each.addItem(f"Tối đa {each} ảnh", each)
        self.c_each.setCurrentIndex(self.c_each.findData(each))
        self.k_moment.setChecked(moment and self.k_moment.isEnabled())

    def set_moments(self, most):
        """Số ảnh muốn lấy theo khoảnh khắc (đang nhận dạng cầu thủ thì là số của mục Cầu thủ)."""
        self._set_number(self.c_most if self.k_players.isChecked() else self.c_many, most)
        self._changed()

    def _typed_number(self, box):
        self._set_number(box, self._number(box))
        self._changed()

    def _ui_duplicates(self, sec_state, lay):
        """Mục Ảnh trùng: cách gom loạt chụp, số ảnh giữ lại, stack."""
        s2 = self.sec_dup = _Section("Ảnh trùng", sec_state.get("dup", False))
        self.c_mode = QComboBox()
        self.c_mode.addItem("Loạt chụp liên tiếp (chỉ theo giờ chụp)", "burst")
        self.c_mode.addItem("Ảnh trùng (giờ chụp + nội dung)", "dup")
        self.c_mode.setToolTip("Ảnh trùng = cùng máy, chụp LIÊN TIẾP cách nhau không quá vài giây (theo giờ chụp EXIF);\n"
                               "nội dung vùng giữa ảnh chỉ dùng để tách nhóm khi máy lia sang cảnh khác giữa loạt.\n"
                               "Ảnh tốt nhất (nét trước, rồi mới tới mắt) đứng đầu stack.")
        self.l_dup_off = QLabel("Đang tắt. Tích ô Ảnh trùng ở mục Tiêu chí để dùng.")
        self.l_dup_off.setWordWrap(True)
        self.l_dup_off.setStyleSheet("color:#8a8a8a")
        s2.bl.addWidget(self.l_dup_off)
        s2.bl.addWidget(self.c_mode)
        self.k_stack = QCheckBox("Tự stack ảnh trùng (ảnh tốt nhất lên đầu)")
        self.k_stack.setToolTip("Gom mỗi nhóm thành 1 stack: lưới chỉ hiện ảnh tốt nhất, nhãn ⧉ n.\n"
                                "Bấm nhãn ⧉ hoặc phím S để mở / gộp; Ctrl+Shift+K để Unstack.")
        s2.bl.addWidget(self.k_stack)
        g = QGridLayout()
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(3)
        self.l_gap, self.s_gap = QLabel("Cách nhau tối đa"), self._dspin(0.1, 5, 0.1, 1, " giây")
        self.l_keep, self.s_keep = QLabel("Giữ / loạt"), QSpinBox()
        self.s_keep.setRange(0, 20)
        self.s_keep.setSpecialValueText("Không lọc")
        self.l_sens, self.c_sens = QLabel("Độ nhạy"), QComboBox()
        for k, t in SENS:
            self.c_sens.addItem(t.split(" — ")[0], k)
        self.c_sens.setToolTip("\n".join(t for _k, t in SENS))
        self.l_win, self.s_win = QLabel("Ảnh liên tiếp cách nhau tối đa"), self._dspin(0.1, 10, 0.1, 1, " giây")
        self.l_dkeep, self.s_dkeep = QLabel("Giữ / nhóm"), QSpinBox()
        self.s_dkeep.setRange(0, 10)
        self.s_dkeep.setSpecialValueText("Không loại (chỉ stack)")
        for r, (lab, wdg) in enumerate(((self.l_gap, self.s_gap), (self.l_keep, self.s_keep),
                                        (self.l_sens, self.c_sens), (self.l_win, self.s_win),
                                        (self.l_dkeep, self.s_dkeep))):
            g.addWidget(lab, r, 0)
            g.addWidget(wdg, r, 1)
        g.setColumnStretch(0, 1)
        s2.bl.addLayout(g)
        self.c_mode.currentIndexChanged.connect(self._mode_vis)
        self.c_mode.currentIndexChanged.connect(self._changed)
        for wdg in (self.s_gap, self.s_win):
            wdg.valueChanged.connect(self._changed)
        for wdg in (self.s_keep, self.s_dkeep):
            wdg.valueChanged.connect(self._changed)
        self.c_sens.currentIndexChanged.connect(self._changed)
        self.k_stack.toggled.connect(self._changed)
        lay.addWidget(s2)

    def _ui_color(self, sec_state, main, lay):
        """Mục Màu. Khối Auto màu được thêm sau bằng add_color_widget()."""
        s4 = self.sec_color = _Section("Màu", sec_state.get("color", False))
        from autoedit.ui.common.shell import ActionButton
        for key in ("preset", "camcal"):
            if key in getattr(main, "acts", {}):
                s4.bl.addWidget(ActionButton(main.acts[key]))
        lay.addWidget(s4)

    def _ui_runbar(self):
        """Thanh đáy: phạm vi, Chạy lọc, Bỏ dấu, xoá ảnh loại, chép ảnh đạt."""
        rb = self.runbar = QWidget()
        rb.setObjectName("cullRun")
        rb.setAttribute(Qt.WA_StyledBackground, True)
        rb.setStyleSheet(CP_CSS)
        rl = QVBoxLayout(rb)
        rl.setContentsMargins(8, 8, 6, 10)
        rl.setSpacing(6)
        self.total = QLabel()
        self.total.setObjectName("cpTotal")
        self.total.setWordWrap(True)
        self.total.linkActivated.connect(lambda _link: self.main.analyze_new(self._items(), force=True))
        rl.addWidget(self.total)
        hb = QHBoxLayout()
        hb.setSpacing(4)
        self.c_scope = QComboBox()
        self.c_scope.addItem("Tất cả ảnh", "all")
        self.c_scope.addItem("Ảnh đang chọn", "sel")
        self.c_scope.setToolTip("Phạm vi lọc")
        self.b_run = QPushButton(icon("filter", 16, "#ffffff"), "Chạy lọc")
        self.b_run.setObjectName("primary")
        self.b_run.setCursor(Qt.PointingHandCursor)
        self.b_run.setToolTip("Đánh dấu loại / giữ theo các tiêu chí trên. Ảnh loại thủ công (X) và ảnh đã Tag "
                              "không bị đổi.")
        self.b_run.clicked.connect(self.run)
        self.b_clear = QPushButton("Bỏ dấu")
        self.b_clear.setObjectName("cpFlat")
        self.b_clear.setToolTip("Bỏ toàn bộ đánh dấu loại tự động (trong phạm vi đã chọn)")
        self.b_clear.clicked.connect(self.clear)
        hb.addWidget(self.c_scope)
        hb.addWidget(self.b_run, 1)
        hb.addWidget(self.b_clear)
        rl.addLayout(hb)
        self.b_del = QPushButton(icon("trash", 16, "#ff9a96"), "")
        self.b_del.setObjectName("cpDel")
        self.b_del.setToolTip("Xoá mọi ảnh bị loại, cả ảnh lọc tự động lẫn ảnh bạn bấm X. App hỏi trước: chuyển vào Thùng rác "
                              "hoặc chỉ bỏ khỏi danh sách. Phím Delete.")
        self.b_del.clicked.connect(self.main.delete_rejected)
        self.set_rejected(0)
        rl.addWidget(self.b_del)
        b = QPushButton(icon("copy_to", 16, "#d0d0d0"), "Chép ảnh đạt sang thư mục...")
        b.setObjectName("cpFlat")
        b.setToolTip("Chép file gốc của các ảnh không bị loại sang thư mục khác (đổi được nhóm ảnh trong hộp thoại)")
        b.clicked.connect(lambda: self.main.copy_dialog("good"))
        rl.addWidget(b)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        self.result.setVisible(False)
        rl.addWidget(self.result)

    def add_color_widget(self, w):
        """Gắn khối "Auto màu theo / Bù màu theo máy" (tạo ở cửa sổ chính) vào mục Màu."""
        self.sec_color.bl.insertWidget(0, w)

    # ------------------------------------------------------------ tiện ích
    @staticmethod
    def _count_label():
        lab = QLabel("—")
        lab.setObjectName("cpCount")
        lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return lab

    @staticmethod
    def _dspin(lo, hi, step, dec, suffix):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(dec)
        s.setSuffix(suffix)
        return s

    def _sec_saved(self, key, on):
        app = self.main.cfg.setdefault("app", {})
        app.setdefault("cull_sections", {})[key] = bool(on)
        if not self._loading:
            self._save_timer.start()

    def _mode_vis(self, *_):
        off = not self.k_dup.isChecked()
        dup = self.c_mode.currentData() == "dup" and not off
        self.l_dup_off.setVisible(off)
        self.c_mode.setVisible(not off)
        self.k_stack.setVisible(not off)
        for wdg in (self.l_gap, self.s_gap, self.l_keep, self.s_keep):
            wdg.setVisible(not dup and not off)
        for wdg in (self.l_sens, self.c_sens, self.l_win, self.s_win, self.l_dkeep, self.s_dkeep):
            wdg.setVisible(dup)

    # ------------------------------------------------------------ cấu hình <-> giao diện
    def load_from_cfg(self):
        """Đọc lại cấu hình lọc (khi mở thư mục / hộp thoại Lọc ảnh vừa lưu / Cài đặt)."""
        c = self.main.cfg["cull"]
        if c.pop("players_moment", False):              # tên cũ của ô này (trước 1.14.0)
            c["moments"] = True
        self._loading = True
        try:
            self.k_face.setChecked(bool(c.get("require_face", False)))
            self.k_whole.setChecked(bool(c.get("whole_on", True)))
            for key, (k, _s, spin, _h, _n, on_key, thr_key, dflt) in self.rows.items():
                k.setChecked(bool(c.get(on_key, key == "subjblur")))
                spin.setValue(int(c.get(thr_key, dflt)))
            self.k_eyes.setChecked(bool(c.get("eyes_check", True)))
            self.k_emo.setChecked(bool(c.get("eyes_emotion", True)))
            self.s_clip.setValue(int(round(c.get("max_clip_hi", 0.35) * 100)))
            self.k_clip.setChecked(bool(c.get("clip_on", True)))
            self.k_dup.setChecked(not c.get("group_off"))
            self.c_mode.setCurrentIndex(self.c_mode.findData("dup" if c.get("dup_enabled") else "burst"))
            self.k_stack.setChecked(bool(c.get("stack", True)))
            self.k_players.setChecked(bool(c.get("players")) and self.k_players.isEnabled())
            self.w_players.setVisible(self.k_players.isChecked())
            self.set_pick(int(c.get("players_most") or 0), int(c.get("players_each") or 0), bool(c.get("moments")))
            self._set_number(self.c_many, int(c.get("moments_most") or 0))
            for key, (k, _n) in self.kinds.items():
                k.setChecked(key not in (c.get("moments_skip") or ()))
            self.c_ptight.setCurrentIndex(max(0, self.c_ptight.findData(c.get("players_tight", "medium"))))
            self.s_gap.setValue(float(c.get("burst_gap", 0.6)))
            self.s_keep.setValue(int(c.get("keep_per_burst", 2)))
            self.c_sens.setCurrentIndex(max(0, self.c_sens.findData(c.get("dup_sensitivity", "medium"))))
            self.s_win.setValue(float(c.get("dup_window", 0.7)))
            self.s_dkeep.setValue(int(c.get("dup_keep", 1)))
        finally:
            self._loading = False
        self._mode_vis()
        self._moments_vis()
        self._eyes_enable()
        self.refresh()

    def values(self):
        v = dict(require_face=self.k_face.isChecked(), whole_on=self.k_whole.isChecked(), eyes_check=self.k_eyes.isChecked(),
                 eyes_emotion=self.k_emo.isChecked(), max_clip_hi=self.s_clip.value() / 100,
                 dup_enabled=self.c_mode.currentData() == "dup", group_off=not self.k_dup.isChecked(),
                 clip_on=self.k_clip.isChecked(),
                 stack=self.k_stack.isChecked(), burst_gap=self.s_gap.value(),
                 keep_per_burst=self.s_keep.value(), dup_sensitivity=self.c_sens.currentData(),
                 dup_window=self.s_win.value(), dup_keep=self.s_dkeep.value(),
                 players=self.k_players.isChecked(), players_most=self._number(self.c_most), players_each=self.c_each.currentData() or 0,
                 moments=self.k_moment.isChecked(), moments_most=self._number(self.c_many), moments_skip=[key for key, (k, _n) in self.kinds.items() if not k.isChecked()],
                 players_tight=self.c_ptight.currentData())
        for k, _s, spin, _h, _n, on_key, thr_key, _d in self.rows.values():
            v[on_key], v[thr_key] = k.isChecked(), spin.value()
        return v

    def _eyes_enable(self):
        on = self.k_eyes.isChecked() and self.k_eyes.isEnabled()
        self.k_emo.setEnabled(on)
        k, _s, spin, hist, n, *_ = self.rows["eyes"]
        for wdg in (k, spin, hist, n):
            wdg.setEnabled(on)

    def _changed(self, *_):
        if self._loading:
            return
        self._eyes_enable()
        self.main.cfg["cull"].update(self.values())
        px = getattr(self.main, "proxy", None)
        on = cull.stacks(self.main.cfg["cull"])
        if px is not None and px.stacks_on != on:
            px.stacks_on = on
            px.invalidateFilter()
        ae = getattr(self.main, "act_eyes", None)
        if ae is not None and ae.isChecked() != self.k_eyes.isChecked():
            ae.blockSignals(True)
            ae.setChecked(self.k_eyes.isChecked())
            ae.blockSignals(False)
        self._save_timer.start()
        self.refresh()

    # ------------------------------------------------------------ số đếm
    def set_rejected(self, n):
        """Số ảnh đang bị loại trong thư mục (tự động + bấm X) -> chữ trên nút xoá."""
        self.b_del.setText(f"Xoá {n} ảnh bị loại...  (Delete)" if n else "Chưa có ảnh bị loại")
        self.b_del.setEnabled(n > 0)

    def _analyses(self):
        return [it.analysis for it in self.main.model.items if it.analysis and not it.reject]

    def _maybe_refresh(self):
        if not self.isVisible():
            return
        sig = sum(1 for it in self.main.model.items if it.analysis), len(self.main.model.items)
        if sig != self._sig:
            self.refresh()

    def refresh(self, *_):
        c = {**self.main.cfg["cull"], **self.values()}
        al = self._analyses()
        self._sig = (sum(1 for it in self.main.model.items if it.analysis), len(self.main.model.items))
        new = [a for a in al if cull.measured(a)]
        nf = sum(1 for a in new if not a.get("has_face"))
        self.n_face.setText(self._count(nf, len(new), self.k_face.isChecked()))
        self.n_whole.setText(self._count(sum(a.get("whole") is False for a in new), len(new), self.k_whole.isChecked()))
        for key, (k, _s, spin, hist, n, *_r) in self.rows.items():
            if key == "faceblur":
                sc = [a["face_sharp"] for a in new if a.get("face_sharp") is not None]
            elif key == "eyes":
                sc = [v for v in (cull.eyes_value(a, c) for a in new) if v is not None]
            else:
                sc = [a["subj_sharp"] for a in new]
            on = k.isChecked() and (key != "eyes" or self.k_eyes.isChecked())
            hist.set_scores(sc)
            hist.set_threshold(spin.value(), on)
            n.setText(self._count(sum(1 for v in sc if v < spin.value()), len(sc), on))
        plain, seen = moments.foreign(new), moments.counts(new)
        for key, (k, n) in self.kinds.items():
            k.setEnabled(not plain)
            n.setText("—" if not seen else f"<a href='x' style='color:#7ab0e8'>{seen[key]} ảnh</a>" if seen[key] else "0")
        self.l_plain.setVisible(plain)
        tot = sum(1 for a in new if cull.reasons(a, c) or moments.skipped(a, c, plain))
        old = len(al) - len(new)
        if new:
            txt = f"Theo tiêu chí: <b style='color:#ef6b6b'>loại {tot}</b> / {len(new)} ảnh"
        else:
            txt = ("<span style='color:#8a8a8a'>Bấm Chạy lọc để AI phân tích và lọc luôn, hoặc </span>"
                   "<a href='an' style='color:#7ab0e8'>chỉ phân tích</a><span style='color:#8a8a8a'> để xem trước số ảnh bị loại.</span>")
        if old:
            txt += f" · <span style='color:#e0a050'>{old} ảnh bản cũ sẽ được phân tích lại</span>"
        self.total.setText(txt)

    @staticmethod
    def _count(n, total, on):
        if not total:
            return "—"
        col = "#ef6b6b" if on else "#777"
        return f"<span style='color:{col}'>loại <b>{n}</b>/{total}</span>"

    # ------------------------------------------------------------ chạy
    def _items(self):
        return self.main.model.items if self.c_scope.currentData() == "all" else self.main.selected_items()

    def run(self):
        self.main.cfg["cull"].update(self.values())
        self.main.save_cfg()
        items = self._items()
        if not items:
            self.result.setText("Không có ảnh nào.")
            self.result.setVisible(True)
            return
        self.b_run.setEnabled(False)
        self.result.setText("Đang lọc...")
        self.result.setVisible(True)
        self.main.run_cull(items, self.show_result)

    def show_result(self, st):
        if st.get("waiting"):
            self.result.setText(f"Đang phân tích {st['waiting']} ảnh, kết quả hiện khi xong.")
            return
        if st.get("eyes"):
            self.result.setText(f"Đang xét mắt {st['eyes']} ảnh trong các nhóm, kết quả hiện khi xong." if not self.main.cfg["cull"].get("eyes_on") else
                                f"Đang xét mắt {st['eyes']} ảnh, kết quả hiện khi xong.")
            return
        if st.get("moment"):
            self.result.setText(f"Đang nhận khoảnh khắc trong {st['moment']} ảnh, kết quả hiện khi xong. Mỗi ảnh chỉ xem một lần.")
            return
        if st.get("cancelled"):
            self.b_run.setEnabled(True)
            self.result.setText("Đã huỷ. Bấm Chạy lọc để làm tiếp.")
            return
        if st.get("scanning"):
            self.result.setText(f"Đang nhận dạng cầu thủ trong {st['scanning']} ảnh, kết quả hiện khi xong. Mỗi ảnh chỉ quét một lần.")
            return
        self.b_run.setEnabled(True)
        det = [f"{st[k]} {t}" for k, t in (("noface", "không mặt"), ("part", "người bị cắt"), ("faceblur", "mặt mờ"), ("subjblur", "chủ thể mờ"),
                                           ("eyes", "mắt nhắm"), ("quality", "cháy/tối"), ("kind", "loại cảnh không lấy"), ("dup", "ảnh lặp"), ("pick", "ngoài số ảnh muốn lấy"))
               if st.get(k)]
        txt = f"Đã lọc {st['n']} ảnh: <b>giữ {st['kept']}</b>, <b style='color:#ef6b6b'>loại {st['rejected']}</b>"
        if det:
            txt += " (" + ", ".join(det) + ")"
        if st.get("groups"):
            txt += f" · {st['groups']} nhóm lặp"
        if st.get("players"):
            txt += f" · <b>{st['players']} cầu thủ</b>, mỗi người một stack"
        if st.get("short"):
            txt += f" · chỉ có {st['kept']} ảnh đủ điều kiện, ít hơn số {st['short']} bạn muốn lấy"
        if st.get("skipped"):
            txt += f" · bỏ qua {st['skipped']} ảnh loại tay / đã Tag"
        self.result.setText(txt)
        self.refresh()
        self.main.update_status()

    def clear(self):
        n = self.main.clear_auto_reject(self._items())
        self.result.setText(f"Đã bỏ đánh dấu loại tự động cho {n} ảnh.")
        self.result.setVisible(True)
        self.refresh()
        self.main.update_status()



__all__ = ["CullPanel"]
