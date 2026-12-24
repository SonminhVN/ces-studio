"""Smart Denoise trong giao diện: hàng đợi chạy nền và khối điều khiển dùng chung cho Develop và Quick Develop.

DenoiseService (main.sdn) chạy AI lần lượt từng ảnh ở một tiến trình riêng, ưu tiên ảnh đang xem: Smart Denoise (engine/smartdn.make)
rồi phục hồi nét sau crop (engine/cropai.make, cần ảnh đã khử nhiễu nên đi sau).
Copy / sync / preset chỉ chép con số trên thanh; ảnh nào có mức khử > 0 mà chưa chạy thì tự vào hàng đợi.
SmartBox là nút Smart Denoise + hai thanh + ô tick Smart Deflicker; nơi chứa nó chỉ cần cho biết ảnh mẫu, các ảnh nhận
và cách ghi thiết lập.
"""
from __future__ import annotations

import multiprocessing as mp
import time
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget

from autoedit import quiet
from autoedit.ai import upnet
from autoedit.engine import cropai, develop as dv, flicker as fl, photocache, smartdn
from autoedit.library import pipeline
from autoedit.ui.common.icons import icon
from autoedit.ui.common.jobs import FnSignal
from autoedit.ui.develop.widgets import SliderRow
from autoedit.ui.prefs import ops

KEYS = ("sd_amt", "sd_sharp", "sd_tex", "flicker_amt", "flicker_even")
EVEN = 60.0                     # mức "Đều sáng" khi tích Smart Deflicker
IDLE = 60_000                   # hết việc bấy lâu thì đóng tiến trình, trả lại RAM và bộ nhớ card đồ hoạ
NEED = 600                      # MB: RAM cần cho một ảnh 24 MP lúc cao nhất
LEVEL = 80.0                    # mức khử lần đầu; sau đó nhớ mức dùng gần nhất

_prog = _ctl = None


def _init(prog, ctl):
    global _prog, _ctl
    _prog, _ctl = prog, ctl
    pipeline.worker_init()


def _job(path, gpu, cfg, edit, crop, draft=False):
    """-> (kết quả: None = bị dừng, "" = ảnh để nguyên, giây, thiết bị vừa chạy Smart Denoise). _prog: 0..1 khử nhiễu, 1..2 phục hồi nét."""
    photocache.use(cfg)
    t, got, dev, edit = time.time(), "", "", dv.effective(edit)

    def step(x):
        _prog.value = part + x
        return _ctl.value == smartdn.STOP
    part = _prog.value = 0
    if smartdn.active(edit):
        new = smartdn.find(path) is None
        got = smartdn.make(path, gpu, step, _ctl, draft)
        dev = upnet.device(smartdn.MODEL, gpu) if new else ""
    if got is not None and cropai.active(edit, crop):
        part = _prog.value = 1
        got = cropai.make(path, edit, crop, gpu, step, _ctl)
    return got, time.time() - t, dev


class DenoiseService(QObject):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.sig = FnSignal()
        self.sig.done.connect(self._done)
        self.gen = 0
        self.pool = None
        self.queue = OrderedDict()          # đường dẫn đang chờ
        self.now = self.draft = None        # đường dẫn đang chạy; bản đang hiện của nó lúc bắt đầu, hoặc bản nháp
        self.sent = None                    # (thiết lập, khung crop) lúc giao việc: đổi giữa chừng thì chạy lại
        self.ran = set()                    # những việc đã làm trong đợt này: "dn", "crop"
        self.skip = {}                      # ảnh đã huỷ / bị lỗi: đường dẫn -> lý do; không tự chạy lại
        self.crops = {}                     # khung crop lúc huỷ / lỗi: crop khác đi thì được chạy lại
        self.waiters = []                   # [(tập đường dẫn, hàm gọi khi xong)]
        self.gpu = True
        self.times, self.dev = [], ""
        self.seat = None                    # chỗ đã xin ở main.pool (chia RAM với phân tích, xuất)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(700)
        self.wait.timeout.connect(self._next)
        self.tick = QTimer(self)
        self.tick.setInterval(300)
        self.tick.timeout.connect(self._tick)
        self.give = QTimer(self)                # nhường CPU trong lúc người dùng kéo thanh, cuộn, lật ảnh
        self.give.setInterval(60)
        self.give.timeout.connect(self._give)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.setInterval(IDLE)
        self.idle.timeout.connect(self._close)

    # ------------------------------------------------------------ yêu cầu
    @staticmethod
    def waiting(it):
        """Ảnh đã bật Smart Denoise hoặc phục hồi nét sau crop mà AI chưa chạy."""
        e = dv.effective(it.edit)
        return smartdn.active(e) and smartdn.find(it.path) is None or cropai.waiting(it.path, e, it.crop)

    def pending(self, items):
        return [it for it in items if self.waiting(it) and self.skip.get(it.path) != "err"]

    def fill(self, items, again=False, then=None):
        """Xếp hàng các ảnh cần chạy. again: chạy lại cả ảnh đã huỷ / bị lỗi. then: gọi khi mọi ảnh đã xong."""
        todo = []
        for it in items:
            if self.waiting(it):
                todo.append(it.path)
                if self.skip.get(it.path) and self.crops.get(it.path, it.crop) != it.crop:      # vừa crop lại: thử lại
                    self.skip.pop(it.path)
        if again:
            for p in todo:
                self.skip.pop(p, None)
        todo = [p for p in todo if p not in self.skip]
        new = [p for p in todo if p != self.now and p not in self.queue]
        for p in new:
            self.queue[p] = True
        if new:
            if not self.busy_before(new):
                self.ran.clear()
            c = self.main._act("sdn")
            c["total"] += len(new)
            self.main._act_kick()
        if then:
            if todo:
                self.waiters.append((set(todo), then))
                for p in reversed(todo):                 # có việc (xuất ảnh) đang chờ các ảnh này: làm trước
                    if p in self.queue:
                        self.queue.move_to_end(p, last=False)
            else:
                then()
        self._next()
        return len(todo)

    def busy_before(self, new):
        """Đã có việc từ trước, không kể các ảnh vừa xếp vào."""
        return self.now is not None or len(self.queue) > len(new)

    def busy(self):
        return self.now is not None or bool(self.queue)

    def cancel(self):
        """Huỷ mọi ảnh đang chờ và ảnh đang chạy. Việc xuất đang chờ khử nhiễu cũng dừng. -> số ảnh bỏ."""
        left = list(self.queue) + ([self.now] if self.now else [])
        for p in left:
            self._skip(p, "cancel")
        c = self.main._act("sdn")
        c["cancel"] += len(self.queue)
        c["done"] += len(self.queue)
        self.queue.clear()
        if self.pool is not None:
            self.ctl.value = smartdn.STOP
        stopped, self.waiters = bool(self.waiters), []
        if stopped:
            self.main.__dict__["_ex_measuring"] = False
        self.main.smart_kick()
        return len(left), stopped

    def _skip(self, path, why):
        it = self.main.catalog.by_path.get(path) if self.main.catalog else None
        self.skip[path], self.crops[path] = why, it and it.crop

    def reset(self):
        """Đổi / đóng thư mục."""
        self.gen += 1
        self.queue.clear()
        self.skip.clear()
        self.waiters = []
        self.now = None
        self.tick.stop()
        self._leave()
        self._close()
        self.main._act("sdn").update(total=0, done=0, err=0, cancel=0)
        ops.trim_cache(self.main)

    def _leave(self):
        if self.seat is not None:
            self.main.pool.leave(self.seat)
            self.seat = None

    def _close(self):
        if self.pool is not None:
            self.ctl.value = smartdn.STOP
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.pool = None

    # ------------------------------------------------------------ chạy
    def _next(self):
        if self.now is not None or not self.queue:
            return
        self.idle.stop()
        if self.main.n_exporting and not self.waiters:      # đang xuất ảnh khác: xuất xong mới khử tiếp
            self.wait.start()
            return
        if self.seat is None:
            self.seat = self.main.pool.join(NEED)
            if self.seat is None:                # đang phân tích / xuất và RAM không đủ cho cả hai: chờ
                self.wait.start()
                return
        cur = self.main.develop_tab.item
        p = cur.path if cur is not None and cur.path in self.queue and not self.waiters else next(iter(self.queue))
        del self.queue[p]
        if self.pool is None:
            ctx = mp.get_context("spawn")
            self.prog, self.ctl = ctx.Value("d", 0.0, lock=False), ctx.Value("i", 0, lock=False)
            self.pool = ProcessPoolExecutor(1, mp_context=ctx, initializer=_init, initargs=(self.prog, self.ctl))
        self.ctl.value, self.prog.value = 0, 0.0
        self.now, gen, self.draft = p, self.gen, smartdn.seen(p)
        it = self.main.catalog.by_path.get(p) if self.main.catalog else None
        self.sent = (dict(it.edit or {}), it.crop) if it else ({}, None)
        gpu = self.gpu and self.main.cfg["app"].get("ai_gpu", True)
        try:
            fut = self.pool.submit(_job, p, gpu, self.main.cfg, *self.sent, self.watched(p) and not self.waiters)
        except (BrokenProcessPool, RuntimeError) as e:
            QTimer.singleShot(0, lambda e=e: self._done(gen, e, p))
            return
        fut.add_done_callback(lambda f: self._report(gen, f, p))
        self.tick.start()
        self.give.start()
        self.main.smart_kick()

    def _report(self, gen, fut, path):
        if fut.cancelled():
            return
        try:
            self.sig.done.emit(gen, fut.exception() or fut.result(), path)
        except RuntimeError:                # app đang đóng
            pass

    def _done(self, gen, res, path):
        """Khử nhiễu xong một ảnh: lưu trạng thái, chạy ảnh kế, và dựng lại preview nếu đang xem ảnh đó."""
        if gen != self.gen or path != self.now:
            return
        m, self.now = self.main, None
        self.tick.stop()
        self._leave()
        if isinstance(res, BrokenProcessPool):              # driver card đồ hoạ làm sập tiến trình: chạy lại bằng CPU
            self.pool = None
            if self.gpu:
                self.gpu = False
                m.log("Smart Denoise: card đồ hoạ gặp lỗi, chuyển sang CPU")
                self.queue[path] = True
                self.queue.move_to_end(path, last=False)
                self._next()
                return
        c = m._act("sdn")
        c["done"] += 1
        it = m.catalog.by_path.get(path) if m.catalog else None
        self.ran |= {k for k, on in zip(("dn", "crop"), self._parts(*self.sent)) if on}
        if isinstance(res, BaseException):
            c["err"] += 1
            self._skip(path, "err")
            m.log(f"{'Phục hồi nét sau crop' if self.prog.value >= 1 else 'Smart Denoise'} lỗi ({it.name if it else path}): {res}")
        elif res[0] is None:
            c["cancel"] += 1
        else:
            got, sec, dev = res
            if got:
                self.times = (self.times + [sec])[-8:]
                if dev and dev != self.dev:
                    self.dev = dev
                    m.log(f"Smart Denoise chạy bằng {dev}, khoảng {sec:.0f} giây mỗi ảnh")
            if it:
                m.model.changed(path)
        m._act_kick()
        for w in list(self.waiters):
            w[0].discard(path)
            if not w[0]:
                self.waiters.remove(w)
                w[1]()
        if it and res.__class__ is tuple and res[0]:
            self._show(it)
        if it and path not in self.skip and self.waiting(it) and self.sent != (it.edit or {}, it.crop):
            self.fill([it])                     # khung crop đổi trong lúc chạy
        m.smart_kick()
        self._next()
        if self.now is None:
            self.idle.start()

    def _give(self):
        """Người dùng đang thao tác thì tạm dừng AI, ngơi tay thì chạy tiếp. Đang chờ khử xong để xuất thì chạy luôn."""
        if self.now is None or self.pool is None:
            self.give.stop()
        elif self.ctl.value != smartdn.STOP:
            self.ctl.value = smartdn.PAUSE if quiet.wanted() and not self.waiters else 0

    def watched(self, path):
        """Ảnh này đang hiện trên màn hình."""
        m = self.main
        dev = m.develop_tab.isVisible()
        it = m.develop_tab.item if dev else m.current_item() if m.show_edited else None
        return it is not None and it.path == path

    def _show(self, it):
        """Bản khử nhiễu của ảnh vừa đổi: dựng lại nơi đang hiện nó."""
        dt, m = self.main.develop_tab, self.main
        if dt.item is it:
            dt.request(False)
            dt._prefetch()
        if m.show_edited and m.current_item() is it:
            m.refresh_preview()

    def _tick(self):
        it = self.main.catalog.by_path.get(self.now) if self.now and self.main.catalog else None
        if it is not None and self.draft is None:
            self.draft = smartdn.seen(self.now)          # tiến trình phụ vừa cất bản nháp
            if self.draft:
                self._show(it)
        self.main._act_kick()
        self.main.smart_kick()

    # ------------------------------------------------------------ hiển thị
    @staticmethod
    def _parts(edit, crop):
        e = dv.effective(edit)
        return smartdn.active(e), cropai.active(e, crop)

    def fraction(self):
        """Phần đã xong của việc đang chạy (khử nhiễu hoặc phục hồi nét), 0..1."""
        return min(1.0, self.prog.value % 1 if self.prog.value < 2 else 1.0) if self.now else 0.0

    def cropping(self):
        """AI đang ở bước phục hồi nét sau crop."""
        return bool(self.now) and self.prog.value >= 1 and self._parts(*self.sent)[1]

    def finished(self):
        return "Smart Denoise xong" if "dn" in self.ran else "Đã phục hồi nét"

    def crop_state(self, it):
        """Dòng trạng thái của ngăn Crop khi lớp nét chưa có."""
        if it.path == self.now:
            return f"AI đang phục hồi nét… {self.fraction() * 100:.0f} %" if self.cropping() else "AI đang khử nhiễu, xong sẽ phục hồi nét."
        if it.path in self.queue:
            return f"Đang chờ, còn {len(self.queue)} ảnh."
        return {"err": "Bị lỗi, xem Nhật ký.", "cancel": "Đã huỷ. Đổi khung crop hoặc xuất ảnh để chạy lại."}.get(self.skip.get(it.path), "Chưa chạy.")

    def verb(self):
        """Chữ trên thanh tiến trình, kèm thời gian còn lại khi đã biết tốc độ."""
        left = len(self.queue) + (1 - self.fraction() if self.now else 0)
        s = left * sum(self.times) / len(self.times) if self.times else 0
        eta = "" if s < 20 else f", còn ~{s:.0f} giây" if s < 90 else f", còn ~{s / 60:.0f} phút"
        return ("Phục hồi nét sau crop" if self.cropping() or not self.now and "dn" not in self.ran and self.ran else "Smart Denoise") + eta

    def describe(self, it):
        """-> (dòng trạng thái của một ảnh, màu)."""
        if it is None or not smartdn.active(dv.effective(it.edit)):
            return "", "#9a9a9a"
        if it.path == self.now and not self.cropping():
            return f"AI đang khử nhiễu, phục hồi nét… {self.fraction() * 100:.0f} %", "#e0a84a"
        if it.path in self.queue:
            return f"Đang chờ, còn {len(self.queue)} ảnh.", "#e0a84a"
        got = smartdn.find(it.path)
        if got is None:
            why = self.skip.get(it.path)
            return ("Bị lỗi, xem Nhật ký." if why == "err" else "Đã huỷ. Bấm nút để chạy lại." if why else "Chưa chạy."), "#e0a84a"
        return ("✓ Đã khử nhiễu và phục hồi nét.", "#7fc08a") if got else ("Ảnh sạch nhiễu, để nguyên.", "#9a9a9a")


BTN_CSS = ("QPushButton#smartDenoise{background:#2f4f7a;color:#e8f0ff;border:1px solid #4b74ad;border-radius:6px;padding:5px;"
           "font-weight:600} QPushButton#smartDenoise:hover{background:#3a5e90}"
           "QPushButton#smartDenoise:checked{background:#2e6b4a;border-color:#54a37a}"
           "QPushButton#smartDenoise:checked:hover{background:#377d57}")


class SmartBox(QWidget):
    """items(): các ảnh nhận thiết lập. ref(): ảnh mẫu (các thanh hiện số của ảnh này).
    write(items, updates, label, dragging): ghi thiết lập, History / Hoàn tác, dựng lại ảnh."""

    def __init__(self, main, items, ref, write, menu=None, label_w=88):
        super().__init__()
        self.main, self.items, self.ref, self.write = main, items, ref, write
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(3)
        self.b_dn = QPushButton(icon("spark", 16, "#bcd8ff"), "Smart Denoise")
        self.b_dn.setObjectName("smartDenoise")
        self.b_dn.setCheckable(True)
        self.b_dn.setStyleSheet(BTN_CSS)
        self.b_dn.setToolTip("Một nút làm hai việc: AI khử nhiễu rồi bù nét lại, dùng được cho JPG. Chạy nền, mỗi ảnh được đo riêng: "
                             "ảnh sạch để nguyên, nhiễu nhẹ khử nhẹ, ISO cao bị bết thì AI dựng lại.\n"
                             "Không đụng tới ánh sáng, màu. Chọn nhiều ảnh thì áp cho cả loạt. Bấm lần nữa để tắt.")
        self.b_dn.clicked.connect(self.denoise)
        lay.addWidget(self.b_dn)
        self.l_dn = self._note(lay)
        self.rows = {}
        self._row(lay, "sd_amt", "Mức khử", 100, label_w, "Hoà ảnh gốc với bản đã khử nhiễu: 0 = ảnh gốc, 100 = khử hết.\n"
                  "Kéo tới đâu thấy tới đó, không phải chạy lại.")
        self._row(lay, "sd_sharp", "Phục hồi nét", 100, label_w, "Độ gọn của cạnh sau khi khử nhiễu.\n50 = đúng như AI dựng lại, "
                  "thấp = mềm như ảnh gốc, cao = sắc hơn.")
        self._row(lay, "sd_tex", "Vân mịn", 100, label_w, "Trả lại hạt mịn của ảnh gốc cho da, vải khỏi bệt như sáp. Chỉ độ sáng, không có đốm màu.\n"
                  "0 = nhẵn hết, 35 = tự nhiên, cao = có chất phim.")
        h = QHBoxLayout()
        h.setContentsMargins(6, 4, 6, 0)
        self.k_fl = QCheckBox(fl.NAME)
        self.k_fl.setToolTip("Làm đều ánh sáng đèn sân, trước khi khử nhiễu.\n"
                             "Khử nháy: đưa cả loạt chụp về một độ sáng, một màu, san phẳng sọc đèn LED. App tự dò, ảnh không nháy thì bỏ qua.\n"
                             "Đều sáng: trong từng ảnh, chỗ tối được nâng lên, chỗ chói dịu xuống. Ảnh lẻ cũng dùng được.")
        self.k_fl.clicked.connect(self.deflicker)
        h.addWidget(self.k_fl, 1)
        if menu is not None:
            self.b_more = QToolButton()
            self.b_more.setText("▾")
            self.b_more.setToolTip("Khử cả loạt, dò cả thư mục, tự dò khi mở ảnh")
            self.b_more.setPopupMode(QToolButton.InstantPopup)
            self.b_more.setStyleSheet("QToolButton::menu-indicator{image:none}")
            self.b_more.setMenu(menu(self.b_more))
            h.addWidget(self.b_more)
        lay.addLayout(h)
        self.l_fl = self._note(lay)
        self._row(lay, "flicker_amt", "Khử nháy", 200, label_w, "100 = đúng mức đo được, thấp hơn = giữ lại một phần, cao hơn = bù mạnh tay.\n"
                  "Kéo thanh ở ảnh chưa thấy nháy: app dò lại kỹ hơn.")
        self._row(lay, "flicker_even", "Đều sáng", 100, label_w, "Cân ánh sáng trong từng ảnh: sân bên sáng bên tối, bên xanh bên vàng thì về gần nhau.\n"
                  "So cỏ với cỏ, tường với tường, áo với áo. Nền trời đêm giữ nguyên. 0 = không cân.")
        main.__dict__.setdefault("_smart_boxes", []).append(self)

    def _note(self, lay):
        lab = QLabel("")
        lab.setWordWrap(True)
        lab.setContentsMargins(8, 0, 8, 0)
        lab.hide()
        lay.addWidget(lab)
        return lab

    def _row(self, lay, key, label, hi, label_w, tip):
        r = self.rows[key] = SliderRow(key, label, 0, hi, label_w=label_w)
        r.setToolTip(tip)
        r.changed.connect(self.set)
        lay.addWidget(r)

    # ------------------------------------------------------------ thao tác
    def _ui(self):
        return self.main.cfg.setdefault("develop_ui", {})

    def denoise(self):
        """Nút Smart Denoise: bật cho mọi ảnh đang chọn theo mức của ảnh mẫu; mọi ảnh đã bật y như nhau thì tắt."""
        items, ref = self.items(), self.ref()
        if ref is None:
            self.refresh()
            return
        want = {k: dv.get(ref.edit, k) for k in KEYS[:3]}
        same = want["sd_amt"] > 0 and all(dv.get(i.edit, k) == v for i in items for k, v in want.items())
        if same and self.main.sdn.skip.get(ref.path):       # đã huỷ / lỗi: bấm là chạy lại
            self.main.sdn.fill(items, again=True)
        elif same:
            self.write(items, {"sd_amt": 0.0}, "Tắt Smart Denoise", False)
        else:
            if not want["sd_amt"]:
                want = {k: float(self._ui().get(k, LEVEL if k == "sd_amt" else dv.DEFAULTS[k])) for k in want}
            self.write(items, want, "Smart Denoise", False)
            self.main.sdn.fill(items, again=True)
        self.refresh()

    def deflicker(self, on):
        items = self.items()
        self.write(items, {"flicker_amt": 100.0 if on else 0.0, "flicker_even": EVEN if on else 0.0}, fl.NAME if on else f"Tắt {fl.NAME}", False)
        if on:
            self.main.flicker.fill(items)
        self.refresh()

    def set(self, key, value, dragging=False):
        items = self.items()
        if not items:
            return
        row = self.rows[key]
        name = fl.NAME if key.startswith("flicker") else "Smart Denoise"
        self.write(items, {key: value}, f"{name}: {row.lab.text()} {value:g}", dragging)
        if dragging:
            return
        if key == "flicker_amt":
            self.main.flicker.fill(items, "high")
        elif key.startswith("sd_"):
            if value:
                self._ui()[key] = value                 # lần sau bấm nút là dùng mức này
            self.main.sdn.fill(items, again=True)
        self.refresh()

    # ------------------------------------------------------------ hiển thị
    def showEvent(self, e):                         # khi ẩn không cập nhật: mở panel ra thì cập nhật bù
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        items, ref = self.items(), self.ref()
        e = (ref.edit if ref else None) or {}
        for k, r in self.rows.items():
            if not r.sl.isSliderDown() and not r.ed.hasFocus():
                r.set_value(dv.get(e, k))
        on = dv.get(e, "sd_amt") > 0
        n = f"  ·  {len(items)} ảnh" if len(items) > 1 else ""
        self.b_dn.setText("Smart Denoise" + n)
        self.b_dn.setChecked(on)
        self.rows["sd_sharp"].setEnabled(on)
        self.rows["sd_tex"].setEnabled(on)
        self.k_fl.setChecked(dv.get(e, "flicker_amt") > 0 or dv.get(e, "flicker_even") > 0)
        for w in (self.b_dn, self.k_fl, self.rows["sd_amt"], self.rows["flicker_amt"], self.rows["flicker_even"]):
            w.setEnabled(ref is not None)
        self._say(self.l_dn, *self.main.sdn.describe(ref))
        self._say(self.l_fl, *self.main.flicker.describe(ref))

    @staticmethod
    def _say(lab, text, col):
        if lab.text() != text:
            lab.setText(text)
        lab.setStyleSheet(f"color:{col}")
        lab.setVisible(bool(text))
