"""Mở app bằng màn hình thật của hệ điều hành, dò từng tab xem có chữ nào bị cắt, cửa sổ có rộng quá không. Font mỗi hệ mỗi khác nên
giao diện vừa trên Windows vẫn có thể chật trên macOS, Linux.

    python tools/kiem_tra_chu.py [rộng cao]        thoát mã 1 nếu có chữ bị cắt"""
import os
import re
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def cut(w):
    """-> mô tả nếu chữ của widget không nằm trọn trong nó."""
    from PySide6.QtWidgets import QAbstractButton, QCheckBox, QLabel, QRadioButton, QToolButton
    from PySide6.QtCore import Qt
    if not isinstance(w, (QAbstractButton, QLabel)) or not w.isVisible() or w.visibleRegion().isEmpty():
        return None
    text = w.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
    if not text or isinstance(w, QLabel) and (w.wordWrap() or re.search(r"<[a-z/]", text)):
        return None
    if isinstance(w, QToolButton) and w.toolButtonStyle() == Qt.ToolButtonIconOnly and not w.icon().isNull():
        return None                                 # nút chỉ hiện hình
    if w.property("elide") or text.endswith("…") and isinstance(w, QLabel):
        return None
    fm, lines = w.fontMetrics(), text.split("\n")
    need, tall = max(fm.horizontalAdvance(t) for t in lines), fm.capHeight() + (len(lines) - 1) * fm.lineSpacing()
    if isinstance(w, QAbstractButton) and not w.icon().isNull():
        need += w.iconSize().width() + 2
    if isinstance(w, (QCheckBox, QRadioButton)):
        need += 16
    if w.width() + 1 >= need and w.height() >= tall:
        return None
    return f"{type(w).__name__} {text[:40]!r}: có {w.width()}x{w.height()}, cần {need}x{tall}"


def main(size):
    from PySide6.QtWidgets import QApplication, QWidget
    from autoedit import host
    from autoedit.ui import mainwindow as mw, tabs
    host.prepare()
    tmp = tempfile.mkdtemp()
    mw.CONFIG_PATH = os.path.join(tmp, "config.json")
    app = QApplication(sys.argv)
    if not host.WIN:
        f = app.font()
        f.setPointSizeF(host.pt(9))
        app.setFont(f)
    mw.dark_palette(app)
    w = mw.MainWindow()
    w.maybe_tour = lambda *_: None
    w.retouch_tab.ensure()
    w.export_tab.ensure()

    def pump(t):
        end = time.time() + t
        while time.time() < end:
            app.processEvents()
            time.sleep(.005)
    print(f"{host.NAME}, {app.platformName()}, font {app.font().family()} {app.font().pointSizeF():.0f} pt, tỉ lệ màn hình {w.devicePixelRatioF():g}")
    bad = []
    for wide, high in [size] if size else [(1280, 720), (1600, 900)]:
        w.resize(wide, high)
        w.show()
        pump(.5)
        if w.width() > wide:
            bad.append(f"cửa sổ đòi rộng {w.width()}, chỉ có {wide}")
        for k in tabs.SHOWN:
            w.go(k)
            pump(.5)
            bad += [f"{tabs.NAMES[k]} {wide}: {c}" for c in filter(None, map(cut, w.findChildren(QWidget)))]
    for b in dict.fromkeys(bad):
        print("CẮT ", b)
    print("ĐẠT" if not bad else f"{len(set(bad))} chỗ")
    sys.stdout.flush()
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main(tuple(int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else None)
