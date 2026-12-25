"""Kiểm tra nhanh sau khi sửa code (không cần ảnh thật, chạy ~30 giây).

    python tools/kiem_tra_nhanh.py            # đủ các bước
    python tools/kiem_tra_nhanh.py --no-gui   # bỏ bước mở giao diện

Các bước: nạp mọi module -> mô hình AI -> dựng ảnh qua pipeline -> khớp màu -> lọc ảnh (cull) -> thiết kế nhiều lớp + ghi / đọc PSD
-> mở cửa sổ chính (không hiện màn hình) và chuyển qua các tab, mở hộp Giới thiệu và đọc các bài học của Learn. Báo OK / LỖI từng bước, mã thoát 0 khi tất cả đạt.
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


@step("Phần Rust: ghép lớp")
def _native():
    import numpy as np
    from autoedit.design import compose as cp
    from autoedit.engine import native
    if native.LIB is None:
        assert not os.environ.get("CI"), "đóng gói trên GitHub phải có " + native.NAME
        return "chưa biên dịch, dùng bản numpy (python tools/build_native.py)"
    rng = np.random.default_rng(1)
    a, b = (cp.premul((rng.random((90, 130, 4)) * 255).astype(np.uint8)) for _ in range(2))
    lib, worst = native.LIB, 0.0
    for m in native.BLEND_IDS:
        x, y = a.copy(), a.copy()
        cp.composite(x, b, 0, 0, m, 0.8)
        native.LIB = None
        cp.composite(y, b, 0, 0, m, 0.8)
        native.LIB = lib
        worst = max(worst, float(np.quantile(np.abs(x - y), 0.999)))
    assert worst < 1e-4, worst
    return f"{len(native.BLEND_IDS)} kiểu hoà trộn khớp bản numpy"


@step("Phần Rust: Smart Denoise, phục hồi nét sau crop")
def _native_restore():
    import numpy as np
    from autoedit.ai import upnet
    from autoedit.engine import cropai, smartdn
    tile, d = np.random.default_rng(1).random((134, 108, 3)).astype(np.float32), []
    for model in (smartdn.MODEL, cropai.MODEL):
        fast = upnet.rust(model)
        if fast is None:
            return "CPU không có AVX2 hoặc chưa biên dịch, dùng onnxruntime"
        got = fast.run(tile)
        for slow in (upnet.onnx(model), upnet.opencv(model)):
            d.append(float(np.abs(got - slow.run(tile)).max()))
    assert max(d) < 5e-3, d
    return f"khớp {len(d)} bộ chạy khác, lệch tối đa {max(d):.0e}"


@step("Phần Rust: chỉnh màu Develop")
def _native_develop():
    import numpy as np
    from autoedit.engine import develop as dv, native
    if native.LIB is None:
        return "chưa biên dịch"
    rgb, lib, worst = sample_image(600, 400), native.LIB, 0.0
    for edit in ({"exposure": .4, "temp": 20, "contrast": 25, "highlights": -40, "shadows": 40, "dehaze": 15},
                 {"vibrance": 30, "saturation": -10, "hue_orange": 20, "sat_blue": 40, "lum_green": -30, "cg_shadow_h": 220, "cg_shadow_s": 30},
                 {"texture": 40, "clarity": 30, "bw": True, "profile": "vivid", "pc_lights": 20}):
        fast = dv.apply_global(rgb.copy(), edit)
        native.LIB = None
        try:
            slow = dv.apply_global(rgb.copy(), edit)
        finally:
            native.LIB = lib
        worst = max(worst, float(np.abs(fast - slow).mean()) * 255)
    assert worst < 1, worst                       # hai bản đổi màu Lab theo cách khác nhau nên không trùng tuyệt đối
    return f"lệch bản numpy trung bình {worst:.2f} / 255"


def tiny_dng(path, w=600, h=400):
    """File DNG nhỏ nhất đọc được: mẫu Bayer 16 bit của một ảnh chuyển sáng dần, không có JPG nhúng."""
    import struct
    import numpy as np
    y, x = np.mgrid[0:h, 0:w]
    px = (600 + 9000 * x / w + 2000 * (y > h // 2)).astype("<u2").tobytes()
    m = [3.1339, -1.6169, -.4906, -.9788, 1.9161, .0335, .0719, -.2290, 1.4052]
    tags = [(254, 4, [0]), (256, 4, [w]), (257, 4, [h]), (258, 3, [16]), (259, 3, [1]), (262, 3, [32803]), (271, 2, b"CES\0"),
            (272, 2, b"Test\0"), (273, 4, [0]), (274, 3, [6]), (277, 3, [1]), (278, 4, [h]), (279, 4, [len(px)]), (33421, 3, [2, 2]),
            (33422, 1, bytes([0, 1, 1, 2])), (50706, 1, bytes([1, 4, 0, 0])), (50708, 2, b"CES Test\0"), (50714, 3, [512]),
            (50717, 3, [16383]), (50721, 10, m), (50728, 5, [1, 1, 1])]
    data, more, at = b"", b"", 8 + 2 + 12 * len(tags) + 4
    for tag, typ, v in tags:
        if tag == 273:
            v = [4096]
        d = v if isinstance(v, bytes) else b"".join(struct.pack("<ii" if typ in (5, 10) else "<H" if typ == 3 else "<I", *(
            (round(k * 10000), 10000) if typ in (5, 10) else (k,))) for k in v)
        n = len(d) // {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 10: 8}[typ]
        if len(d) > 4:
            d, more = struct.pack("<I", at + len(more)), more + d + b"\0" * (len(d) % 2)
        data += struct.pack("<HHI", tag, typ, n) + d.ljust(4, b"\0")
    with open(path, "wb") as f:
        f.write((b"II*\0\x08\0\0\0" + struct.pack("<H", len(tags)) + data + b"\0\0\0\0" + more).ljust(4096, b"\0") + px)


@step("Đọc JPG bằng Rust")
def _reader():
    import cv2
    import numpy as np
    from PIL import Image
    from autoedit.engine import core, native
    from autoedit.library import catalog
    rng = np.random.default_rng(3)
    with tempfile.TemporaryDirectory() as d:
        ps = []
        for i, turn in enumerate((1, 6, 3)):
            ex = Image.Exif()
            ex[0x110], ex[0x112], ex[306] = "CES Test", turn, "2025:01:02 03:04:05"
            ps.append(os.path.join(d, f"Ảnh thử {i}.jpg"))
            Image.fromarray(cv2.resize(rng.integers(0, 255, (12, 18, 3), np.uint8), (900, 600))).save(ps[-1], exif=ex, quality=92)
        assert catalog.read_metas(ps) == [catalog.read_meta_st(p) for p in ps], "thông tin ảnh khác Pillow"
        for p in ps:
            assert np.array_equal(core.load_u8(p), np.asarray(core.fast_load(p, None).convert("RGB"))), "điểm ảnh khác nhau"
    if native.LIB is None:
        return "chưa biên dịch, dùng Pillow"
    a = rng.integers(0, 255, (601, 907, 3), np.uint8)
    worst = float(np.abs(native.area(a, 333, 211) - cv2.resize(a.astype(np.float32) / 255, (333, 211), interpolation=cv2.INTER_AREA)).max())
    assert worst < 1e-4, worst
    return f"giống Pillow / OpenCV (lệch {worst:.1e})"


@step("Ảnh RAW (LibRaw)")
def _raw():
    import rawpy
    from autoedit.engine import core
    from autoedit.library.catalog import read_meta
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "Ảnh thử.DNG")
        tiny_dng(p)
        meta = read_meta(p)
        rgb, exif, _icc = core.load_image(p)
        small = core.fast_load(p, 300)
    assert (meta["width"], meta["height"], meta["camera"]) == (400, 600, "CES Test"), meta
    assert rgb.shape == (600, 400, 3) and small.size == (200, 300) and exif, (rgb.shape, small.size)
    top, bottom = rgb[:60].mean(), rgb[-60:].mean()
    assert bottom > top + .1, (top, bottom)
    return "LibRaw " + ".".join(map(str, rawpy.libraw_version))


HELPER = """import multiprocessing as mp, os, sys, time
sys.path.insert(0, sys.argv[1])
def wait():
    from autoedit import sysmem
    sysmem.follow_app()
    time.sleep(120)
if __name__ == "__main__":
    p = mp.get_context("spawn").Process(target=wait)
    p.start()
    print(p.pid, flush=True)
    time.sleep(120)
"""


@step("RAM, file đang bận, tiến trình phụ")
def _machine():
    """Ba việc khác nhau giữa Windows và Linux: đọc RAM, thay file đang có ai mở, tiến trình phụ tự thoát khi app bị tắt ngang."""
    import subprocess
    import threading
    from autoedit import disk, sysmem
    total, free = sysmem.read()
    assert (total, free) != (8192, 4096) and total > 1000 and 0 < free <= total and sysmem.used() > 5, (total, free, sysmem.used())

    def alive(pid):
        try:
            return sysmem._private(pid) > 0
        except OSError:
            return False
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "mới.jpg"), os.path.join(d, "Ảnh cũ.jpg")
        for p, text in ((a, "2"), (b, "1")):
            with open(p, "w") as f:
                f.write(text)
        held = open(b)                                           # noqa: SIM115 - giữ file đích một lúc như phần mềm diệt virus
        threading.Timer(.3, held.close).start()
        disk.replace(a, b)
        with open(b) as f:
            assert f.read() == "2"
        script = os.path.join(d, "phu.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(HELPER)
        app = subprocess.Popen([sys.executable, script, ROOT], stdout=subprocess.PIPE, text=True)
        pid = int(app.stdout.readline())
        end = time.time() + 20
        while time.time() < end and not alive(pid):
            time.sleep(.1)
        time.sleep(3)                                            # tiến trình phụ nạp xong và bắt đầu theo dõi app
        assert alive(pid), "tiến trình phụ không chạy"
        app.kill()
        app.wait()
        app.stdout.close()
        end = time.time() + 10
        while time.time() < end and alive(pid):
            time.sleep(.1)
        assert not alive(pid), "tiến trình phụ còn nằm lại sau khi app bị tắt"
    return f"{total} MB, trống {free} MB; app này dùng {sysmem.used()} MB"


@step("Phiên bản ghi khớp nhau")
def _version():
    from autoedit import APP_VERSION
    ps1 = os.path.join(ROOT, "tools", "installer", "cai_dat.ps1")
    assert not os.path.isfile(ps1) or f'$AppVersion = "{APP_VERSION}"' in open(ps1, encoding="utf-8-sig").read(), "đổi phiên bản bằng tools/doi_phien_ban.py"
    if os.path.isfile(os.path.join(ROOT, "CHANGELOG.md")):
        from tools import ghi_chu_ban
        assert ghi_chu_ban.section(APP_VERSION), f"CHANGELOG.md chưa có phần cho bản {APP_VERSION}, GitHub sẽ không đăng được"
    return APP_VERSION


@step("Mô hình AI (people / segment / faceai)")
def _models():
    from autoedit.ai import moment, faceai, people, players, pose, segment, skin
    from autoedit.engine import cropai, highlight, smartdn
    st = {"people": people.available(), "segment": segment.available(), "face": faceai.available(),
          "eyes": faceai.eyes_available(), "pose": os.path.isfile(pose.MODEL), "skin": os.path.isfile(skin.MODEL),
          "smart denoise": smartdn.available(), "crop": cropai.available(), "vùng cháy": highlight.available(), "cầu thủ": players.available() and os.path.isfile(players.FACE), "khoảnh khắc": moment.available()}
    missing = [k for k, v in st.items() if not v]
    if missing:
        raise RuntimeError("thiếu mô hình: " + ", ".join(missing) + " (xem autoedit/models/README.txt)")
    return str(st)


@step("Chạy thử mô hình tách người (U²-Net)")
def _segment():
    from autoedit.ai import segment
    import numpy as np
    a = segment._run(sample_image(640, 480))        # ảnh tổng hợp không có người: chỉ kiểm mô hình chạy được
    assert a.shape == (480, 640) and np.isfinite(a).all(), a.shape
    return f"bản đồ {a.shape[1]}x{a.shape[0]}"


@step("Nắn dáng (MediaPipe Pose + phép nắn)")
def _shape():
    from autoedit.ai import pose
    from autoedit.engine import bodyshape
    import numpy as np
    rgb = sample_image(640, 480)
    pts, conf, area, _m = pose._look(rgb, (320, 240), 300, 0)     # ảnh tổng hợp không có người: chỉ kiểm mô hình chạy được
    assert pts.shape == (39, 4) and area.shape == (pose.SIZE, pose.SIZE) and np.isfinite(pts).all() and 0 <= conf <= 1, (pts.shape, conf)
    push = {"shape_push": [{"mode": "push", "r": .1, "k": 60, "pts": [[.5, .375], [.55, .375]]}]}
    D = bodyshape.field({"size": (1, .75)}, push)
    out = bodyshape.warp(rgb, D)
    assert out.shape == rgb.shape and np.abs(out - rgb).max() > .01 and np.array_equal(out[:40], rgb[:40]), "cọ đẩy phải đổi ảnh, và chỉ đổi quanh nét"
    return f"{len(pts)} điểm khớp, cọ đẩy dời {np.abs(D).max() * 640:.0f} px"


@step("Phần Rust: khử nhiễu, da, viền tím, hạt phim giống bản numpy")
def _():
    import cv2
    import numpy as np

    from autoedit.engine import denoise, develop, devlocal, native, skintone
    if native.LIB is None:
        return "không có thư viện Rust, dùng numpy"
    x = np.clip(sample_image(900, 700) + np.random.default_rng(2).normal(0, .03, (700, 900, 3)).astype(np.float32), 0, 1)
    lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
    mask = np.zeros((700, 900), np.float32)
    mask[200:600, 400:700] = 1
    edit = {"skin_amt": 100}
    fix = skintone.measure(x, mask, edit)
    jobs = {"nhiễu màu": lambda: denoise.color(lab, .6) / 100, "nhiễu sáng": lambda: denoise.luminance(lab[..., 0], .6) / 100,
            "viền tím": lambda: devlocal.defringe(x, 12, 8), "da": lambda: skintone.apply(x, edit, mask, fix)}
    lib, off = native.LIB, {}
    for name, fn in jobs.items():
        a = fn()
        native.LIB = None
        try:
            b = fn()
        finally:
            native.LIB = lib
        off[name] = float(np.abs(a - b).mean())
        assert off[name] < 5e-4, (name, off[name])
    g = develop.apply_output(np.full((300, 400, 3), .5, np.float32), {"grain_amount": 50.0})
    assert .002 < g.std() < .05
    return "lệch trung bình " + ", ".join(f"{k} {v:.6f}" for k, v in off.items())


@step("Auto trắng da (MediaPipe Selfie Multiclass + đường skin tone)")
def _skin():
    from autoedit.ai import skin
    from autoedit.engine import skintone
    import numpy as np
    rgb = sample_image(640, 480)
    rgb[:] = (.62, .47, .30)                                       # da ngả vàng, có chút chênh sáng
    rgb *= np.linspace(.9, 1.1, 640, dtype=np.float32)[None, :, None]
    out = skin.NET(np.zeros((1, skin.SIZE, skin.SIZE, 3), np.float32))      # ảnh tổng hợp không có người: chỉ kiểm mô hình chạy được
    assert out.shape[-1] == 6 and np.isfinite(out).all(), out.shape
    m = np.zeros((480, 640), np.float32)
    m[100:380, 150:490] = 1
    edit = {"skin_amt": 100}
    new = skintone.apply(rgb, edit, m, skintone.measure(rgb, m, edit))

    def angle(a):
        _y, cb, cr = (float(v.mean()) for v in skintone.split(a[150:330, 200:440]))
        return np.degrees(np.arctan2(cr, cb))
    want = np.degrees(skintone.target(edit)[0])
    assert abs(angle(new) - want) < abs(angle(rgb) - want) and np.array_equal(new[:90], rgb[:90]), "chỉ da được đổi, và đổi về đúng hướng"
    return f"góc màu da {angle(rgb):.0f}° -> {angle(new):.0f}° (đích {want:.0f}°)"


@step("Quyền dùng app (mã máy, giấy phép)")
def _():
    from autoedit.library import access
    a, b = access.device(), access.device()
    assert a == b and len(a[0]) == 33 and a[1], a
    assert not access.signed("x", "1f", (1 << 2047) + 9)
    if not access.needed():
        return "bản này không đòi mã"
    url, n = access.server()
    assert url.startswith("https://script.google.com/") and n.bit_length() == 2048, "quyen.json không đúng"
    return "đòi mã thành viên"


@step("Máy chủ FTP cho máy ảnh")
def _cam_ftp():
    import ftplib
    import io
    from autoedit.library import ftp_server
    d, data = tempfile.mkdtemp(), b"\xff\xd8" + bytes(5000) + b"\xff\xd9"
    box = ftp_server.Box({"dest": d, "port": 0, "user": "ces", "password": "thu"})
    box.start()
    try:
        f = ftplib.FTP()
        f.connect("127.0.0.1", box.port, timeout=10)
        f.login("ces", "thu")
        f.storbinary("STOR A.JPG", io.BytesIO(data))
        f.quit()
    finally:
        box.stop(5)
    with open(os.path.join(d, "A.JPG"), "rb") as got:
        assert got.read() == data, "ảnh nhận được khác ảnh gửi"
    return f"gửi, nhận {len(data)} byte"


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


@step("Nhận dạng cầu thủ (tả người, gom, chọn ảnh)")
def _players():
    import numpy as np
    from autoedit.ai import players as look
    from autoedit.library import players
    img, box = sample_image(), (.35, .1, .3, .85)
    red, blue = (np.clip(img * np.float32(c), 0, 1) for c in ((1, .3, .3), (.3, .3, 1)))
    shots = [players.Shot(str(i), i * 10.0, "a", look.look(im, [box])) for i, im in enumerate((red, blue, red, blue, red))]
    look._face_net()(np.zeros((1, 3, 112, 112), np.float32))
    who = players.gather(shots, .9)
    if who[0] == who[1]:
        raise RuntimeError(f"hai màu áo khác hẳn mà gom chung: {who}")
    if len(players.pick([[1, 2, 3], [4, 5]], 3, float)) != 3:
        raise RuntimeError("chọn sai số ảnh")
    return f"{who}"


@step("Khoảnh khắc (nhận loại cảnh, chọn ảnh)")
def _moments():
    from types import SimpleNamespace as Shot
    from autoedit.ai import moment
    from autoedit.library import moments
    got = moment.read(sample_image())
    if got["kind"] not in moment.NAMES or not 0 <= got["worth"] <= 1:
        raise RuntimeError(f"kết quả lạ: {got}")
    its = [Shot(analysis={"moment": {"v": moment.VERSION, "kind": moments.KEYS[i % 8], "worth": .5}}, capture=i * 10.0, score=i) for i in range(80)]
    kept = moments.counts(i.analysis for i in moments.pick(its, 40, lambda i: i.score, lambda i: i.capture))
    if sum(kept.values()) != 40 or len(kept) != 8 or kept["ball"] <= kept["wait"]:
        raise RuntimeError(f"chọn ảnh sai tỉ lệ: {dict(kept)}")
    return f"{got['kind']}; chọn 40 ảnh: {dict(kept)}"


@step("Làm trắng răng (tìm răng, bớt vàng)")
def _teeth():
    import numpy as np
    from autoedit.ai import teeth
    # miệng vẽ tay: da, môi đỏ, lòng miệng có hàm răng ngả vàng và khe tối
    im, pts, t = np.full((160, 240, 3), (.75, .56, .46), np.float32), np.zeros((478, 3), np.float32), np.linspace(0, 2 * np.pi, 21)[:-1]
    yy, xx = np.mgrid[:160, :240]
    oval = lambda a, b: ((xx - 120) / a) ** 2 + ((yy - 80) / b) ** 2 < 1      # noqa: E731
    im[oval(80, 40)], im[oval(60, 22)], im[oval(56, 18) & (yy < 86)] = (.72, .3, .3), (.15, .06, .06), (.85, .78, .58)
    for ring, a, b in ((teeth.OUTER, 80, 40), (teeth.INNER, 60, 22)):
        pts[list(ring), 0], pts[list(ring), 1] = 120 - a * np.cos(t), 80 + b * np.sin(t)
    seen, was = teeth.look(im, pts), im.copy()
    if seen is None:
        raise RuntimeError("không thấy răng ở miệng vẽ mẫu")
    teeth.whiten(im, seen, 1.0)
    if im[78, 120, 2] < was[78, 120, 2] + .08 or np.abs(im[115, 120] - was[115, 120]).max() > .01 or np.abs(im[96, 120] - was[96, 120]).max() > .03:
        raise RuntimeError(f"răng {was[78, 120]} -> {im[78, 120]}, môi {was[115, 120]} -> {im[115, 120]}")
    p = teeth.NET(np.zeros((1, 3, teeth.CELL, teeth.CELL), np.float32))      # mô hình cho mặt quay nghiêng
    if p.shape != (1, 1, 48, 48) or p.max() > .5:
        raise RuntimeError(f"teeth.onnx: {p.shape}, {p.max():.2f} ở ô trống")
    return f"răng {np.round(was[78, 120], 2)} -> {np.round(im[78, 120], 2)}, môi giữ nguyên"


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


def watch_strays(app):
    """Danh sách widget bị hiện khi chưa có cha: chúng loé lên thành cửa sổ riêng và cướp phím tắt của cửa sổ chính."""
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtWidgets import QDialog, QMainWindow, QWidget
    found = []

    class Watch(QObject):
        def eventFilter(self, o, e):
            if e.type() == QEvent.Show and isinstance(o, QWidget) and o.isWindow() and o.windowType() == Qt.Window \
                    and not isinstance(o, (QDialog, QMainWindow)):
                found.append(f"{type(o).__name__} {o.objectName()}")
            return False
    app.strays = Watch()
    app.installEventFilter(app.strays)
    return found


def gui():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QPlainTextEdit
    from autoedit.ui import mainwindow as mw, tabs
    tmp = tempfile.mkdtemp()
    mw.CONFIG_PATH = os.path.join(tmp, "config.json")        # không đụng config.json thật
    app = QApplication.instance() or QApplication(sys.argv)
    mw.dark_palette(app)
    strays = watch_strays(app)
    w = mw.MainWindow()
    w.resize(1400, 860)
    w.show()
    names = []
    for k in tabs.SHOWN:
        w.go(k)
        for _ in range(10):
            app.processEvents()
        names.append(tabs.NAMES[k])
    assert "Develop" in names and w.tabs.currentWidget() is w.export_tab, names
    from autoedit.ui.common.about import About
    from autoedit.ui.learn import picker
    assert "MIT" in About(w).findChild(QPlainTextEdit).toPlainText()
    names.append(f"{sum(len(picker.lessons(k).chapters(w)) for k in picker.KEYS)} phần học")
    assert not strays, f"hiện trước khi có cha: {strays}"
    w.confirm_exit = lambda: True                              # không có người bấm "Thoát"
    w.close()
    app.processEvents()
    return ", ".join(names)


if __name__ == "__main__":
    if "--no-gui" not in sys.argv:
        step("Mở cửa sổ chính + các tab + bài học Learn (offscreen)")(gui)
    ok = all(RESULTS)
    print("\nTẤT CẢ ĐẠT" if ok else f"\n{RESULTS.count(False)} BƯỚC LỖI")
    sys.exit(0 if ok else 1)
