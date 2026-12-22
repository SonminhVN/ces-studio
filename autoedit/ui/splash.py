"""Màn hình khởi động (splash): logo CLB + tên app + dòng trạng thái + thanh tiến trình, kiểu màn hình tải của
các phần mềm đồ hoạ. Chỉ dùng PySide6 để hiện ngay, trước khi nạp các module nặng.

Đổi logo: đặt file `splash_logo.png` (nền trong suốt) cạnh file chạy / thư mục dự án — app ưu tiên file đó,
nếu không có thì dùng logo đóng kèm (autoedit/assets/club_logo.png)."""
from __future__ import annotations

import os
import sys
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QSplashScreen

from autoedit import APP_NAME, APP_SUB, APP_VERSION, paths

ASSETS = paths.ASSETS_DIR
W, H = 760, 440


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
        self.msg = "Đang khởi động…"
        self.prog = 0.0
        super().__init__(self._compose())
        self.setWindowFlags(Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)     # góc bo tròn trong suốt
        self.t0 = time.time()

    # --- vẽ
    def _compose(self):
        r = self.ratio
        pm = QPixmap(int(W * r), int(H * r))
        pm.setDevicePixelRatio(r)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, W, H), 10, 10)
        p.setClipPath(path)
        # nền: xanh than -> đỏ đô (màu CLB), thêm quầng sáng sau logo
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
        f.setPointSizeF(11)
        p.setFont(f)
        p.setPen(QColor(215, 215, 225))
        p.drawText(QRectF(44, 196, 400, 60), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   "Culling · Develop · Edit (PSD) · Tách người\nChỉnh và xuất ảnh sự kiện thể thao")
        p.setPen(QColor(160, 160, 175))
        f.setPointSizeF(9)
        p.setFont(f)
        p.drawText(QRectF(44, 262, 300, 20), Qt.AlignLeft | Qt.AlignVCenter, f"Phiên bản {APP_VERSION}")
        # trạng thái + thanh tiến trình
        p.setPen(QColor(230, 230, 235))
        f.setPointSizeF(9.5)
        p.setFont(f)
        p.drawText(QRectF(44, H - 64, W - 88, 20), Qt.AlignLeft | Qt.AlignVCenter, self.msg)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(QRectF(44, H - 36, W - 88, 4), 2, 2)
        gp = QLinearGradient(44, 0, W - 44, 0)
        gp.setColorAt(0, QColor(255, 200, 40))
        gp.setColorAt(1, QColor(230, 40, 40))
        p.setBrush(gp)
        p.drawRoundedRect(QRectF(44, H - 36, max(4.0, (W - 88) * self.prog), 4), 2, 2)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), 10, 10)
        p.end()
        return pm

    def step(self, msg, prog):
        self.msg = msg
        self.prog = max(0.0, min(1.0, prog))
        self.setPixmap(self._compose())
        QApplication.processEvents()

    def finish_after(self, w, min_seconds=1.6):
        """Đóng splash khi cửa sổ chính đã hiện (giữ tối thiểu min_seconds cho người xem kịp thấy logo)."""
        self.step("Sẵn sàng", 1.0)
        while time.time() - self.t0 < min_seconds:
            QApplication.processEvents()
            time.sleep(0.02)
        self.finish(w)


def run():
    """Điểm vào của giao diện: splash -> nạp module -> cửa sổ chính."""
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    sp = Splash()
    sp.show()
    app.processEvents()
    sp.step("Đang nạp thư viện xử lý ảnh…", 0.08)
    __import__("numpy")
    __import__("cv2")
    sp.step("Đang nạp giao diện…", 0.30)
    from autoedit.ui import mainwindow as mw
    sp.step("Đang nạp mô hình nhận diện người…", 0.55)
    try:
        from autoedit.ai import people
        people._get_net() if hasattr(people, "_get_net") else None
    except Exception:
        pass
    sp.step("Đang nạp mô hình tách người…", 0.72)
    try:
        from autoedit.ai import segment
        segment._get_net() if segment.available() else None
    except Exception:
        pass
    sp.step("Đang mở cửa sổ làm việc…", 0.88)
    mw.dark_palette(app)
    w = mw.MainWindow()
    w.setWindowIcon(app_icon())
    w.show()
    sp.finish_after(w)
    if os.environ.get("APD_SMOKE_TEST"):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(800, lambda: app.exit(_smoke(w, os.environ["APD_SMOKE_TEST"])))
    return app.exec()


def _smoke(w, out):
    """Kiểm tra bản đóng gói: mở đủ các tab, chạy AI khử nhiễu ở tiến trình riêng như lúc dùng thật rồi thoát.
    out: file ghi kết quả (app cửa sổ trên Windows không có màn hình dòng lệnh để in)."""
    import multiprocessing as mp
    import traceback
    from concurrent.futures import ProcessPoolExecutor
    try:
        from autoedit.ai import faceai, people, segment
        from autoedit.engine import ai_scene, smartdn
        for i in range(w.tabs.count()):
            w.tabs.setCurrentIndex(i)
            w.repaint()
        with ProcessPoolExecutor(1, mp_context=mp.get_context("spawn")) as ex:
            dev = ex.submit(smartdn.device).result(300)
        ai_scene._load()
        nets = {"mặt": faceai._detector(), "mắt": all(faceai._nets()), "người": people._get_net(), "tách người": segment._get_net(),
                "cảnh": ai_scene._net}
        bad = [k for k, n in nets.items() if n is None or n is False]
        good = not bad
        text = f"SMOKE {'OK' if good else 'LOI'} tab: {w.tabs.count()}, Smart Denoise: {dev}, mô hình lỗi: {bad or 'không'}"
    except Exception:   # noqa: BLE001
        good, text = False, "SMOKE LOI\n" + traceback.format_exc()
    print(text, flush=True)
    if os.path.dirname(out):
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    return 0 if good else 1


__all__ = ["Splash", "run"]
