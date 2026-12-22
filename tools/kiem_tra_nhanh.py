"""Kiểm tra nhanh sau khi sửa code (không cần ảnh thật, chạy ~30 giây).

    python tools/kiem_tra_nhanh.py            # đủ các bước
    python tools/kiem_tra_nhanh.py --no-gui   # bỏ bước mở giao diện

Các bước: nạp mọi module -> mô hình AI -> dựng ảnh qua pipeline -> khớp màu -> lọc ảnh (cull) -> thiết kế nhiều lớp + ghi / đọc PSD
-> mở cửa sổ chính (không hiện màn hình) và chuyển qua 5 tab, mở hộp Giới thiệu và đọc các bài học của Learn. Báo OK / LỖI từng bước, mã thoát 0 khi tất cả đạt.
"""
from __future__ import annotations

import importlib
import os
import pkgutil
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
RESULTS = []


def step(name):
    def deco(fn):
        t = time.time()
        try:
            info = fn() or ""
            RESULTS.append(True)
            print(f"[OK]   {name} ({time.time() - t:.1f}s) {info}")
        except Exception:
            RESULTS.append(False)
            print(f"[LỖI]  {name}")
            traceback.print_exc()
        return fn
    return deco


def sample_image(w=1200, h=800):
    """Ảnh tổng hợp (rgb float32 0..1, như core.load_image): nền gradient + khối màu + chi tiết sắc nét."""
    import numpy as np
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.dstack([x / w, y / h, 0.5 + 0.3 * np.sin(x / 40)]) * 200
    img[200:600, 400:700] = (180, 120, 90)
    img[::8, :] += 30
    return np.clip(img, 0, 255).astype(np.float32) / 255.0


@step("Nạp mọi module của package autoedit")
def _imports():
    import autoedit
    n = 0
    for m in pkgutil.walk_packages(autoedit.__path__, "autoedit."):
        importlib.import_module(m.name)
        n += 1
    return f"{n} module"


@step("Phiên bản ghi khớp nhau")
def _version():
    from autoedit import APP_VERSION
    ps1 = os.path.join(ROOT, "tools", "installer", "cai_dat.ps1")
    assert not os.path.isfile(ps1) or f'$AppVersion = "{APP_VERSION}"' in open(ps1, encoding="utf-8-sig").read(), "đổi phiên bản bằng tools/doi_phien_ban.py"
    return APP_VERSION


@step("Mô hình AI (people / segment / faceai)")
def _models():
    from autoedit.ai import faceai, people, segment
    st = {"people": people.available(), "segment": segment.available(), "face": faceai.available(),
          "eyes": faceai.eyes_available()}
    missing = [k for k, v in st.items() if not v]
    if missing:
        raise RuntimeError("thiếu mô hình: " + ", ".join(missing) + " (xem autoedit/models/README.txt)")
    return str(st)


@step("Chạy thử mô hình tách người (U²-Net)")
def _segment():
    from autoedit.ai import segment
    import numpy as np
    a = segment._run([sample_image(640, 480)])[0]        # ảnh tổng hợp không có người: chỉ kiểm mô hình chạy được
    assert a.shape == (480, 640) and np.isfinite(a).all(), a.shape
    return f"bản đồ {a.shape[1]}x{a.shape[0]}"


@step("Dựng ảnh qua pipeline (Develop + auto màu)")
def _pipeline():
    from autoedit import paths
    from autoedit.engine import core
    from autoedit.library import pipeline
    cfg = core.load_config(paths.CONFIG_PATH if os.path.isfile(paths.CONFIG_PATH) else None)
    rgb = sample_image()
    out = pipeline.render(rgb, {"exposure": 0.5, "contrast": 20}, auto=True, cfg=cfg, logo=False)
    assert out.shape == rgb.shape and 0 <= out.min() and out.max() <= 1, (out.shape, out.min(), out.max())
    return f"{out.shape[1]}x{out.shape[0]}"


@step("Khớp màu theo ảnh mẫu (colormatch)")
def _colormatch():
    from autoedit.engine import colormatch as cm, develop as dv
    rgb = sample_image(480, 320)
    look = {"temp": 40, "hue_orange": -40, "sat_blue": -45}       # lệch rõ (vượt vùng chấp nhận mặc định)
    ref = cm.band_stats(dv.apply_global(rgb, look))
    res = cm.match(rgb, {}, ref, strength=1.0)
    e0 = cm.match_error(rgb, ref)
    e1 = cm.match_error(dv.apply_global(rgb, {**res, "auto": False}), ref)
    # ảnh tổng hợp gần như không có vùng xám thật nên chỉ kiểm hue / sat (WB được test bằng ảnh thật)
    assert e1["hue"] < e0["hue"] and e1["sat"] < e0["sat"] and e1["neutral"] < e0["neutral"] + 0.5, (e0, e1)
    n = len(cm.list_profiles(os.path.join(ROOT, "presets")))
    return f"lệch hue {e0['hue']:.1f}->{e1['hue']:.1f}, sat {e0['sat']:.3f}->{e1['sat']:.3f}; {n} hồ sơ có sẵn"


@step("Lọc ảnh (cull.analyze + score)")
def _cull():
    from autoedit.library import cull
    a = cull.analyze(sample_image())
    s = cull.score(a)
    return f"score={s}"


@step("Thiết kế nhiều lớp + ghi / đọc PSD")
def _psd():
    import numpy as np
    from autoedit.design import compose as cp
    from autoedit.design import psd
    doc = cp.new_document(600, 400)
    logo = np.zeros((80, 160, 4), np.uint8)
    logo[..., 0], logo[..., 3] = 255, 200
    doc.layers.insert(0, cp.Layer("Logo", "pixel", src=logo, M=[1, 0, 20, 0, 1, 20]))
    photo = sample_image(600, 400)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.psd")
        cp.export_psd(doc, p, photo=photo)
        back = psd.read(p)
        layers, size = cp.from_psd(back)
        assert size == (600, 400), size
        cp.save(doc, os.path.join(d, "t.apd"))
        cp.load(os.path.join(d, "t.apd"))
    return f"{len(layers)} lớp đọc lại"


def gui():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    from autoedit.ui import mainwindow as mw
    tmp = tempfile.mkdtemp()
    mw.CONFIG_PATH = os.path.join(tmp, "config.json")        # không đụng config.json thật
    app = QApplication.instance() or QApplication(sys.argv)
    mw.dark_palette(app)
    w = mw.MainWindow()
    w.resize(1400, 860)
    w.show()
    names = []
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        for _ in range(10):
            app.processEvents()
        names.append(w.tabs.tabText(i))
    assert len(names) == 5, names
    from autoedit.ui.common.about import About
    from autoedit.ui.learn import picker
    assert "MIT" in About(w).findChild(QPlainTextEdit).toPlainText()
    names.append(f"{sum(len(picker.lessons(k).chapters(w)) for k in picker.KEYS)} phần học")
    w.confirm_exit = lambda: True                              # không có người bấm "Thoát"
    w.close()
    app.processEvents()
    return ", ".join(names)


if __name__ == "__main__":
    if "--no-gui" not in sys.argv:
        step("Mở cửa sổ chính + 5 tab + bài học Learn (offscreen)")(gui)
    ok = all(RESULTS)
    print("\nTẤT CẢ ĐẠT" if ok else f"\n{RESULTS.count(False)} BƯỚC LỖI")
    sys.exit(0 if ok else 1)
