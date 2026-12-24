"""Màn hình khởi động (splash): logo, tên app, hai ảnh hoạt động của CES tan vào nền và thanh tiến trình.
Chỉ dùng PySide6 để hiện ngay, trước khi nạp các module nặng.

Mỗi lần mở app hiện hai ảnh kế tiếp trong PHOTOS, mỗi ảnh hơn 2 giây, cả màn hình khoảng 5 giây (nhấp chuột để vào ngay).
Thêm ảnh: đặt file JPG cao 940 điểm vào autoedit/assets/khoi_dong rồi thêm một dòng vào PHOTOS.

Đổi logo: đặt file `splash_logo.png` (nền trong suốt) cạnh file chạy / thư mục dự án — app ưu tiên file đó,
nếu không có thì dùng logo đóng kèm (autoedit/assets/club_logo.png)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QSplashScreen

from autoedit import APP_NAME, APP_SUB, APP_VERSION, LITE, host, paths
from autoedit.ui import prefs, tabs

ASSETS = paths.ASSETS_DIR
W, H = 940, 470
AGAIN = False               # Cài đặt > Khởi động lại app: thoát xong thì again() mở bản mới
SECONDS = 5.0               # giữ màn hình khởi động ít nhất chừng này
PHOTO_SECONDS = 2.3         # rồi chuyển sang ảnh thứ hai
EARLY = 1.5                 # sắp tới bước làm app đứng hình thì chuyển sớm, miễn là ảnh đầu đã hiện được chừng này
FADE = 0.5                  # thời gian hiện dần / chuyển ảnh
CREDIT = "Sản phẩm được phát triển bởi\nThanh Sơn và Trung Hiếu"
# (file, mép trái tan dài, xoá góc trên trái). Ảnh đông người thì mép tan ngắn để ai cũng rõ mặt
PHOTOS = (("1_cup.jpg", True, False), ("2_bong.jpg", False, False), ("3_lau_san.jpg", True, False),
          ("4_tap_the.jpg", False, True), ("5_may_quay.jpg", True, False))


def app_root():
    return paths.APP_ROOT


def logo_path():
    for p in (os.path.join(app_root(), "splash_logo.png"), os.path.join(ASSETS, "club_logo.png")):
        if os.path.isfile(p):
            return p
    return None


def app_icon():
    for n in ("app.ico", "app_icon.png"):
        p = os.path.join(ASSETS, n)
        if os.path.isfile(p):
            return QIcon(p)
    return QIcon()


def pick():
    """-> ([hai ảnh của lần mở này], số thứ tự ảnh đầu cho lần mở sau). Đọc thẳng config vì lúc này app chưa nạp xong."""
    try:
        with open(paths.CONFIG_PATH, encoding="utf-8") as f:
            n = int(json.load(f)["app"]["splash_next"])
    except (OSError, ValueError, KeyError, TypeError):
        n = 0
    two = [PHOTOS[(n + i) % len(PHOTOS)] for i in range(2)]
    return two, (n + 2) % len(PHOTOS)


def _ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _font(px, weight=QFont.Normal):
    f = QFont()
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


class Splash(QSplashScreen):
    def __init__(self):
        scr = QGuiApplication.primaryScreen()
        self.ratio = scr.devicePixelRatio() if scr else 1.0
        room = scr.availableGeometry() if scr else QRectF(0, 0, W, H)
        self.k = min(1.0, room.width() * 0.94 / W, room.height() * 0.9 / H)      # màn hình nhỏ: thu lại cho vừa
        self.logo = QPixmap(logo_path() or "")
        self.msg = "Đang khởi động…"
        self.prog = 0.0
        self.skip = False
        self.plain = self._scene(None)
        two, self.next_photo = pick()
        self.scenes = [self._scene(p) for p in two]
        self.t0 = time.time()
        self.t_swap = None                     # lúc bắt đầu chuyển sang ảnh thứ hai
        super().__init__(self._compose())
        self.setWindowFlags(Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)     # góc bo tròn trong suốt
        self.t_modal = QTimer(self, interval=200, timeout=self._yield_to_dialog)
        self.t_modal.start()

    def _yield_to_dialog(self):
        """App cần hỏi gì trong lúc khởi động thì màn hình này lùi đi, không che hộp thoại."""
        if QApplication.activeModalWidget() is not None:
            self.skip = True
            self.hide()

    # --- vẽ
    def _canvas(self):
        pm = QPixmap(round(W * self.k * self.ratio), round(H * self.k * self.ratio))
        pm.setDevicePixelRatio(self.ratio)
        pm.fill(Qt.transparent)
        return pm

    def _painter(self, pm):
        """Vẽ theo toạ độ W x H, bất kể màn hình thu nhỏ hay độ phân giải cao."""
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.scale(self.k, self.k)
        return p

    def _photo(self, name, long_fade, corner):
        """Ảnh nằm bên phải, mép trái và mép dưới tan dần vào nền. None nếu thiếu file."""
        im = QPixmap(os.path.join(ASSETS, "khoi_dong", name))
        if im.isNull():
            return None
        pm = self._canvas()
        w = H * im.width() / im.height()
        left = W - w
        p = self._painter(pm)
        p.drawPixmap(QRectF(left, 0, w, H), im, QRectF(im.rect()))
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        side = QLinearGradient(left, 0, left + (150 if long_fade else 64), 0)
        for t, a in ((0, 0), (.18, .11), (.46, .52), (.74, .89), (1, 1)):
            side.setColorAt(t, QColor(0, 0, 0, int(a * 255)))
        p.fillRect(QRectF(0, 0, W, H), side)
        foot = QLinearGradient(0, 0, 0, H)
        for t, a in ((0, 1), (.72, 1), (.80, .86), (.90, .42), (1, .12)):
            foot.setColorAt(t, QColor(0, 0, 0, int(a * 255)))
        p.fillRect(QRectF(0, 0, W, H), foot)
        if corner:                             # ảnh có logo đóng sẵn ở góc trên trái: góc đó tan hẳn vào nền
            p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
            c = QRadialGradient(left + 14, 10, 112)
            for t, a in ((0, 255), (.52, 255), (.75, 120), (1, 0)):
                c.setColorAt(t, QColor(0, 0, 0, a))
            p.fillRect(QRectF(left - 98, -102, 224, 224), c)
        p.end()
        return pm

    def _scene(self, photo):
        """Một cảnh đủ nền, ảnh, logo và chữ: vẽ một lần, mỗi nhịp chỉ chồng cảnh và vẽ thêm dòng trạng thái, thanh tiến trình."""
        pm = self._canvas()
        p = self._painter(pm)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, W, H), 10, 10)
        p.setClipPath(path)
        g = QLinearGradient(0, 0, W, H)                    # xanh than -> đỏ đô (màu CES)
        g.setColorAt(0.0, QColor(10, 14, 38))
        g.setColorAt(0.55, QColor(28, 16, 40))
        g.setColorAt(1.0, QColor(110, 14, 18))
        p.fillRect(QRectF(0, 0, W, H), g)
        im = self._photo(*photo) if photo else None
        if im is not None:
            p.drawPixmap(QRectF(0, 0, W, H), im, QRectF(im.rect()))
        if not self.logo.isNull():
            z = self.k * self.ratio
            lg = self.logo.scaled(round(84 * z), round(92 * z), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            w, h = lg.width() / z, lg.height() / z
            p.drawPixmap(QRectF(76 - w / 2, 82 - h / 2, w, h), lg, QRectF(lg.rect()))
        p.setPen(QColor(255, 255, 255))
        p.setFont(_font(35, QFont.Bold))
        p.drawText(QRectF(34, 146, 220, 48), Qt.AlignLeft | Qt.AlignVCenter, APP_NAME)
        p.setPen(QColor(255, 200, 40))
        p.setFont(_font(14, QFont.DemiBold))
        p.drawText(QRectF(36, 196, 180, 44), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, APP_SUB)
        p.setPen(QColor(236, 232, 240))
        p.setFont(_font(12))
        p.drawText(QRectF(36, 248, 210, 60), Qt.AlignLeft | Qt.AlignTop, CREDIT)
        p.setPen(QColor(226, 216, 226))
        p.drawText(QRectF(W - 236, H - 52, 200, 20), Qt.AlignRight | Qt.AlignVCenter, f"Phiên bản {APP_VERSION}")
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), 10, 10)
        p.end()
        return pm

    def _compose(self):
        now = time.time()
        pm = QPixmap(self.plain)
        p = self._painter(pm)
        box, src = QRectF(0, 0, W, H), QRectF(self.plain.rect())
        swap = _ease((now - self.t_swap) / FADE) if self.t_swap else 0.0
        for scene, a in ((self.scenes[0], _ease((now - self.t0) / FADE)), (self.scenes[1], swap)):
            if a > 0:
                p.setOpacity(a)
                p.drawPixmap(box, scene, src)
        p.setOpacity(1.0)
        p.setFont(_font(12))
        p.setPen(QColor(236, 232, 240))
        p.drawText(QRectF(36, H - 52, 460, 20), Qt.AlignLeft | Qt.AlignVCenter, self.msg)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 46))
        p.drawRoundedRect(QRectF(36, H - 24, W - 72, 3), 1.5, 1.5)
        gp = QLinearGradient(36, 0, W - 36, 0)
        gp.setColorAt(0, QColor(255, 200, 40))
        gp.setColorAt(1, QColor(230, 40, 40))
        p.setBrush(gp)
        done = self.prog if self.skip else min(self.prog, (now - self.t0) / SECONDS)      # máy nhanh: thanh chạy đều cho tới lúc vào app
        p.drawRoundedRect(QRectF(36, H - 24, max(4.0, (W - 72) * done), 3), 1.5, 1.5)
        p.end()
        return pm

    def step(self, msg, prog):
        self.msg = msg
        self.prog = max(0.0, min(1.0, prog))
        self.setPixmap(self._compose())
        QApplication.processEvents()

    def fading(self):
        """Ảnh đang hiện dần hoặc đang chuyển."""
        return not self.skip and time.time() - (self.t_swap or self.t0) < FADE

    def glide(self, msg, prog, until, last=False):
        """Cho thanh chạy êm và ảnh chuyển mượt trong lúc chờ until() thành đúng. Ảnh luôn chuyển xong rồi mới trả về, vì bước sau
        (dựng cửa sổ) làm app đứng hình một lúc. last: sắp vào app, còn quá ít thời gian thì thôi không chuyển ảnh nữa."""
        while True:
            t = time.time() - self.t0
            if last:
                due = PHOTO_SECONDS <= t < SECONDS - 1.5
            else:
                due = t >= PHOTO_SECONDS or (t >= EARLY and until())
            if due and self.t_swap is None and not self.skip:
                self.t_swap = time.time()
            left = prog - self.prog
            if msg != self.msg or left > 0.002 or t < SECONDS or self.fading():
                self.step(msg, self.prog + max(0.003, left * 0.08) if left > 0.002 else self.prog)
            QApplication.processEvents()
            if until() and not self.fading():
                return
            time.sleep(0.02)

    def mousePressEvent(self, _e):
        self.skip = True                       # nhấp vào màn hình khởi động: vào app ngay khi nạp xong

    def shown_enough(self):
        return self.skip or time.time() - self.t0 >= SECONDS


def _load_libs():
    """Nạp ở luồng nền để ảnh đầu tiên hiện dần mượt."""
    __import__("numpy")
    __import__("cv2")


def _load_models():
    """Nạp sẵn các mô hình AI ở luồng nền, để lần bấm đầu tiên trong app không phải chờ. Thiếu file thì bỏ qua."""
    def people():
        from autoedit.ai import people as m
        m.NET.get(False)

    def subject():
        from autoedit.ai import segment as m
        if m.available():
            m._get_net()

    def face():
        import numpy as np

        from autoedit.ai import faceai as m
        m.detect(np.zeros((341, 512, 3), np.uint8))
        m._nets()

    def scene():
        from autoedit.engine import ai_scene as m
        m._load()
    for fn in (people, face, scene, subject):
        try:
            fn()
        except Exception:   # noqa: BLE001   (máy thiếu file / thư viện: app vẫn mở, tính năng đó tự báo khi dùng)
            pass


def run():
    """Điểm vào của giao diện: splash -> nạp module -> cửa sổ chính."""
    pf = _early_prefs()
    if pf["scale"] != 100:
        os.environ["QT_SCALE_FACTOR"] = str(pf["scale"] / 100)       # Qt chỉ đọc lúc khởi động
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    if host.MAC:
        QApplication.setAttribute(Qt.AA_DontUseNativeMenuBar, True)      # menu nằm trong cửa sổ như Windows: mỗi tab một bộ menu riêng
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    if not host.WIN:                                                     # cùng cỡ chữ với Windows, bố cục mới vừa
        f = app.font()
        f.setPointSizeF(host.pt(9))
        app.setFont(f)
    app.setWindowIcon(app_icon())
    sp = Splash()
    if pf["splash"]:
        sp.show()
    else:
        sp.skip = True
    app.processEvents()
    libs = threading.Thread(target=_load_libs, daemon=True)
    libs.start()
    sp.glide("Đang nạp thư viện xử lý ảnh…", 0.16, lambda: not libs.is_alive())
    sp.step("Đang nạp giao diện…", 0.18)
    from autoedit.ui import mainwindow as mw
    models = threading.Thread(target=_load_models, daemon=True)
    models.start()
    sp.glide("Đang đánh thức các mô hình AI…", 0.6, lambda: not models.is_alive() or not pf["splash"])
    sp.step("Đang dựng không gian làm việc…", 0.66)
    mw.dark_palette(app)
    from autoedit.ui import login
    acc = None if os.environ.get("APD_SMOKE_TEST") else login.allowed()       # chạy thử bản đóng gói: tự thoát ngay, không cần mã
    if acc is False:
        return 0
    t = time.time()
    w = mw.MainWindow()
    if acc:
        w.setup_access(acc)
    w.setWindowIcon(app_icon())
    w.cfg["app"]["splash_next"] = sp.next_photo
    w.cfg["app"].pop("quotes_seen", None)      # của các bản trước 1.9.1
    w.save_cfg()
    took = time.time() - t
    sp.glide("Đang chuẩn bị Export…" if LITE else "Đang chuẩn bị Retouch và Export…", 0.82, lambda: True)
    w.export_tab.ensure()                      # hai tab này bình thường chỉ dựng khi mở lần đầu
    if time.time() - sp.t0 + took * 0.6 < SECONDS + 1:           # Retouch tốn cỡ 0,6 lần cửa sổ chính; máy chậm thì để lúc mở tab
        w.retouch_tab.ensure()
    sp.glide("Sẵn sàng", 1.0, sp.shown_enough, last=True)
    sp.step("Sẵn sàng", 1.0)
    w.open_window()
    sp.finish(w)
    if os.environ.get("APD_SMOKE_TEST"):
        QTimer.singleShot(800, lambda: app.exit(_smoke(w, os.environ["APD_SMOKE_TEST"])))
    return app.exec()


def _early_prefs():
    """Vài cài đặt cần biết trước khi có cửa sổ nào (chưa nạp phần nặng của app)."""
    try:
        with open(paths.CONFIG_PATH, encoding="utf-8") as f:
            return {**prefs.DEFAULTS, **(json.load(f).get("prefs") or {})}
    except (OSError, ValueError, AttributeError):
        return prefs.DEFAULTS


def again():
    """Người dùng bấm "Khởi động lại app" trong Cài đặt: mở một bản mới sau khi bản này đã dọn xong."""
    if AGAIN:
        env = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"               # bản .exe: coi như mở mới, không phải tiến trình phụ
        me = [] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])]
        subprocess.Popen([sys.executable, *me, *sys.argv[1:]], env=env, close_fds=True)


def _ask_server():
    """Máy chủ cấp quyền có trả lời đúng cho bản đóng gói này không. Hỏi bằng mã không thể có thật (mã thật không có chữ O), không ghi gì."""
    from autoedit.library import access
    if not access.needed():
        return "bản này không đòi mã"
    try:
        access.Access().login("KHONG-CO")
    except access.Refused as e:
        if e.kind == "sai":
            return "máy chủ trả lời đúng"
        raise
    raise RuntimeError("máy chủ cấp quyền cho qua một mã không có thật")


def _smoke(w, out):
    """Kiểm tra bản đóng gói: mở đủ các tab, chạy AI khử nhiễu ở tiến trình riêng như lúc dùng thật rồi thoát.
    out: file ghi kết quả (app cửa sổ trên Windows không có màn hình dòng lệnh để in)."""
    import multiprocessing as mp
    import traceback
    from concurrent.futures import ProcessPoolExecutor
    try:
        from autoedit.ai import faceai, people, segment
        from autoedit.engine import ai_scene, native, raw, smartdn
        from autoedit.library import access
        for k in tabs.SHOWN:
            w.go(k)
            w.repaint()
        with ProcessPoolExecutor(1, mp_context=mp.get_context("spawn")) as ex:
            dev = ex.submit(smartdn.device).result(300)
            cpu, gpu = ex.submit(faceai.benchmark).result(300)
        ai_scene._load()
        nets = {"mặt": faceai._detector(), "mắt": all(faceai._nets()), "người": people.NET.get(False), "tách người": LITE or segment._get_net(),
                "cảnh": ai_scene._net, "phần Rust": native.LIB, "ảnh RAW": raw.available()}
        bad = [k for k, n in nets.items() if n is None or n is False]
        good = not bad and access.device()[0].startswith("m")
        server = _ask_server()
        face = f"CPU {cpu:.0f} ms, GPU " + (f"{gpu:.0f} ms" if gpu else "không có")
        text = f"SMOKE {'OK' if good else 'LOI'} tab: {len(tabs.SHOWN)}, Smart Denoise: {dev}, dò mặt: {face}, mô hình lỗi: {bad or 'không'}, quyền: {server}"
    except Exception:   # noqa: BLE001
        good, text = False, "SMOKE LOI\n" + traceback.format_exc()
    print(text, flush=True)
    if os.path.dirname(out):
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    return 0 if good else 1


__all__ = ["Splash", "run"]
