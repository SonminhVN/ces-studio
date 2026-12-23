"""Màn hình khởi động (splash): logo CES + tên app + một câu nói của danh nhân (quotes.py) + thanh tiến trình, kiểu màn hình tải của
các phần mềm đồ hoạ. Chỉ dùng PySide6 để hiện ngay, trước khi nạp các module nặng.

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

from autoedit import APP_NAME, APP_SUB, APP_VERSION, LITE, paths
from autoedit.ui import prefs, tabs
from autoedit.ui.common import quotes

ASSETS = paths.ASSETS_DIR
W, H = 760, 440
AGAIN = False               # Cài đặt > Khởi động lại app: thoát xong thì again() mở bản mới
READ_SECONDS = 3.0          # giữ màn hình khởi động ít nhất chừng này để đọc câu nói (nhấp chuột để vào ngay)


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


class Splash(QSplashScreen):
    def __init__(self):
        self.ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
        self.logo = QPixmap(logo_path() or "")
        self.quote, self.quotes_seen = quotes.pick(paths.CONFIG_PATH)
        self.msg = "Đang khởi động…"
        self.prog = 0.0
        self.skip = False
        self.back = self._backdrop()
        super().__init__(self._compose())
        self.setWindowFlags(Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)     # góc bo tròn trong suốt
        self.t0 = time.time()
        self.t_modal = QTimer(self, interval=200, timeout=self._yield_to_dialog)
        self.t_modal.start()

    def _yield_to_dialog(self):
        """App cần hỏi gì trong lúc khởi động thì màn hình này lùi đi, không che hộp thoại."""
        if QApplication.activeModalWidget() is not None:
            self.skip = True
            self.hide()

    # --- vẽ
    def _backdrop(self):
        """Phần không đổi (nền, logo, chữ): vẽ một lần, mỗi nhịp chỉ vẽ thêm dòng trạng thái và thanh tiến trình."""
        r = self.ratio
        pm = QPixmap(int(W * r), int(H * r))
        pm.setDevicePixelRatio(r)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, W, H), 10, 10)
        p.setClipPath(path)
        # nền: xanh than -> đỏ đô (màu CES), thêm quầng sáng sau logo
        g = QLinearGradient(0, 0, W, H)
        g.setColorAt(0.0, QColor(10, 14, 38))
        g.setColorAt(0.55, QColor(28, 16, 40))
        g.setColorAt(1.0, QColor(110, 14, 18))
        p.fillRect(QRectF(0, 0, W, H), g)
        rg = QRadialGradient(W * 0.72, H * 0.42, 260)
        rg.setColorAt(0, QColor(255, 196, 40, 70))
        rg.setColorAt(1, QColor(255, 196, 40, 0))
        p.fillRect(QRectF(0, 0, W, H), rg)
        # sọc chéo trang trí
        p.setPen(Qt.NoPen)
        for i, a in enumerate((18, 12, 8)):
            p.setBrush(QColor(255, 255, 255, a))
            x = W * 0.42 + i * 60
            poly = QPainterPath()
            poly.moveTo(x, H)
            poly.lineTo(x + 140, 0)
            poly.lineTo(x + 175, 0)
            poly.lineTo(x + 35, H)
            p.drawPath(poly)
        # logo bên phải
        if not self.logo.isNull():
            box = QRectF(W - 300, 40, 250, 290)
            lg = self.logo.scaled(int(box.width() * r), int(box.height() * r), Qt.KeepAspectRatio,
                                  Qt.SmoothTransformation)
            lg.setDevicePixelRatio(r)
            lw, lh = lg.width() / r, lg.height() / r
            p.drawPixmap(QRectF(box.center().x() - lw / 2, box.center().y() - lh / 2, lw, lh), lg,
                         QRectF(0, 0, lg.width(), lg.height()))
        # chữ bên trái
        p.setPen(QColor(255, 200, 40))
        f = QFont()
        f.setPointSizeF(10.5)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        p.setFont(f)
        p.drawText(QRectF(44, 58, 460, 22), Qt.AlignLeft | Qt.AlignVCenter, APP_SUB.upper())
        p.setPen(QColor(255, 255, 255))
        f = QFont()
        f.setPointSizeF(30)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(42, 88, 420, 110), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, APP_NAME)
        f = QFont()
        f.setPointSizeF(13)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(236, 232, 240))
        p.drawText(QRectF(44, 160, 410, 60), Qt.AlignLeft | Qt.AlignTop, quotes.TAGLINE)
        # câu nói của danh nhân, có vạch vàng bên trái
        f = QFont()
        f.setPointSizeF(10.5)
        f.setItalic(True)
        p.setFont(f)
        room, flags = QRectF(58, 244, 372, 78), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
        text = "“" + self.quote[0] + "”"
        used = p.boundingRect(room, flags, text)
        p.setPen(QColor(205, 203, 216))
        p.drawText(room, flags, text)
        f = QFont()
        f.setPointSizeF(9)
        p.setFont(f)
        p.setPen(QColor(255, 200, 40, 220))
        p.drawText(QRectF(58, used.bottom() + 5, 372, 18), Qt.AlignLeft | Qt.AlignVCenter, self.quote[1])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 200, 40, 170))
        p.drawRoundedRect(QRectF(44, 246, 2.5, used.height() + 20), 1.2, 1.2)
        p.setPen(QColor(160, 160, 175))
        p.drawText(QRectF(W - 244, H - 64, 200, 20), Qt.AlignRight | Qt.AlignVCenter, f"Phiên bản {APP_VERSION}")
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), 10, 10)
        p.end()
        return pm

    def _compose(self):
        pm = QPixmap(self.back)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        f = QFont()
        f.setPointSizeF(9.5)
        p.setFont(f)
        p.setPen(QColor(230, 230, 235))
        p.drawText(QRectF(44, H - 64, W - 88, 20), Qt.AlignLeft | Qt.AlignVCenter, self.msg)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(QRectF(44, H - 36, W - 88, 4), 2, 2)
        gp = QLinearGradient(44, 0, W - 44, 0)
        gp.setColorAt(0, QColor(255, 200, 40))
        gp.setColorAt(1, QColor(230, 40, 40))
        p.setBrush(gp)
        p.drawRoundedRect(QRectF(44, H - 36, max(4.0, (W - 88) * self.prog), 4), 2, 2)
        p.end()
        return pm

    def step(self, msg, prog):
        self.msg = msg
        self.prog = max(0.0, min(1.0, prog))
        self.setPixmap(self._compose())
        QApplication.processEvents()

    def glide(self, msg, prog, until):
        """Cho thanh chạy êm tới `prog` trong lúc chờ until() thành đúng."""
        while True:
            left = prog - self.prog
            if msg != self.msg or left > 0.002:
                self.step(msg, self.prog + max(0.003, left * 0.08) if left > 0.002 else self.prog)
            QApplication.processEvents()
            if until():
                return
            time.sleep(0.03)

    def mousePressEvent(self, _e):
        self.skip = True                       # nhấp vào màn hình khởi động: không chờ đọc hết câu nói nữa

    def read_done(self):
        return self.skip or time.time() - self.t0 >= READ_SECONDS


def _load_models():
    """Nạp sẵn các mô hình AI ở luồng nền, để lần bấm đầu tiên trong app không phải chờ. Thiếu file thì bỏ qua."""
    def people():
        from autoedit.ai import people as m
        m._get_net()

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
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    sp = Splash()
    if pf["splash"]:
        sp.show()
    else:
        sp.skip = True
    app.processEvents()
    sp.step("Đang nạp thư viện xử lý ảnh…", 0.06)
    __import__("numpy")
    __import__("cv2")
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
    w = mw.MainWindow()
    if acc:
        w.setup_access(acc)
    w.setWindowIcon(app_icon())
    w.cfg["app"]["quotes_seen"] = sp.quotes_seen
    w.save_cfg()
    sp.step("Đang chuẩn bị Export…" if LITE else "Đang chuẩn bị Retouch và Export…", 0.82)
    w.retouch_tab.ensure()                     # hai tab này bình thường chỉ dựng khi mở lần đầu
    w.export_tab.ensure()
    sp.glide("Sẵn sàng", 1.0, lambda: sp.read_done())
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
        nets = {"mặt": faceai._detector(), "mắt": all(faceai._nets()), "người": people._get_net(), "tách người": LITE or segment._get_net(),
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
