"""So Nắn dáng của bản 2.0 (ai/src/form.rs, native/src/shape.rs) với bản 1.x (autoedit/engine/bodyshape.py).

    python3 tools/doi_chieu_dang.py ảnh1.jpg ...        (cần: cd ai && cargo build --release --example dang)"""
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import bodyshape as bs, core  # noqa: E402

exe = os.path.join(ROOT, "ai", "target", "release", "examples", "dang")
for path in sys.argv[1:]:
    rgb = core.load_rgb(path, 1600)
    h, w = rgb.shape[:2]
    rec = bs.measure(rgb)
    long = max(h, w)
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "anh.bin"), "wb").write(np.uint32([w, h]).tobytes() + (rgb * 255 + .5).astype(np.uint8).tobytes())
        print(os.path.basename(path), rgb.shape, f"1.x: {len(rec['people'])} người, {len(rec['lines'])} đoạn thẳng nền")
        print(subprocess.run([exe, d], check=True, capture_output=True, text=True).stdout.rstrip())
        got = lambda n: np.fromfile(os.path.join(d, n), "<f4")  # noqa: E731
        a = got("nguoi.bin").reshape(-1, 28)
        b = np.float32([[*bs.middle(p), *p["half"].values(), *np.ravel(p["torso"])] for p in rec["people"]]).reshape(-1, 28)
        if len(a) == len(b) and len(a):
            print(f"  số đo lệch nhiều nhất {np.abs(a - b).max() * long:.1f} px, trung bình {np.abs(a - b).mean() * long:.2f} px")
        for k, name in enumerate([*bs.SLIDERS, "tất cả"]):
            edit = {"sh_" + name: 100} if k < len(bs.SLIDERS) else {"sh_" + n: 40 for n in bs.SLIDERS}
            D = bs.field(rec, edit)
            v = got(f"t{k}.bin")
            F = v[2:].reshape(int(v[1]), int(v[0]), 2)
            if D is None:
                print(f"  {name}: 1.x không nắn, 2.0 dịch nhiều nhất {np.abs(F).max() * long:.1f} px")
                continue
            F = cv2.resize(F, D.shape[1::-1]) if F.shape != D.shape else F
            e = np.hypot(*np.moveaxis(F - D, -1, 0)) * long
            print(f"  {name}: 1.x dịch nhiều nhất {np.hypot(*np.moveaxis(D, -1, 0)).max() * long:.1f} px, 2.0 lệch 1.x nhiều nhất {e.max():.1f} px, 99% dưới {np.percentile(e, 99):.2f} px")
        out = got("anh_ra.bin").reshape(h, w, 3)
        ref = bs.warp(rgb, D)
        if os.environ.get("CES_RA"):                                # xem tận mắt: ảnh gốc, 1.x, 2.0 cạnh nhau
            cv2.imwrite(os.path.join(os.environ["CES_RA"], f"dang_{os.path.basename(path)}.png"), (np.hstack([rgb, ref, out])[..., ::-1] * 255).clip(0, 255).astype(np.uint8))
