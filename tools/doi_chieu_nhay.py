"""So Smart Deflicker của lõi Rust 2.0 (native/src/flicker.rs) với bản Python. Các ảnh phải cùng một loạt chụp; --gia: thêm nháy giả vào ảnh thật.

    python3 tools/doi_chieu_nhay.py [--gia hang|vung] ảnh1.jpg ảnh2.jpg ...        (cần: cd native && cargo build --release --example nhay)"""
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import core, flicker as fl  # noqa: E402

args = sys.argv[1:]
fake = args[1] if args[0] == "--gia" else ""
files = args[2:] if fake else args
imgs = []
for k, f in enumerate(files):
    x = core.load_u8(f, 1024)
    if fake:
        h, w = x.shape[:2]
        u, v = np.mgrid[0:h, 0:w] / [[[h]], [[w]]]
        if fake == "hang":
            ev = .3 * np.sin(2 * np.pi * 6 * u + 2.1 * k) + (.4 if k == 1 else 0)
        else:
            ev = .7 * np.sin(2.1 * k) * np.exp(-((v - .25) / .25) ** 2) + .7 * np.sin(2.1 * k + 2) * np.exp(-((v - .8) / .25) ** 2)
        x = (np.clip(core.linear_to_srgb(np.clip(core.srgb_to_linear(np.float32(x) / 255) * np.float32(np.exp2(ev))[..., None], 0, 1)), 0, 1) * 255 + .5).astype(np.uint8)
    imgs.append(x)
exe = os.path.join(ROOT, "native", "target", "release", "examples", "nhay")
t = time.time()
r = fl.analyse([fl.measure_array(x) for x in imgs])
print(f"{len(imgs)} ảnh, 1.x: {time.time() - t:.2f} giây")
for i, x in enumerate(r):
    print(f"  {i}: {x['kind'] or 'none'} ev {x['ev']:+.3f} sọc {x['band']:.3f} màu {x['tint']:+.3f} f {(x['fix'] or {}).get('f', 0):.2f}")
with tempfile.TemporaryDirectory() as d:
    for i, x in enumerate(imgs):
        open(os.path.join(d, f"{i}.bin"), "wb").write(np.uint32(x.shape[1::-1]).tobytes() + x.tobytes())
    print(subprocess.run([exe, d], check=True, capture_output=True, text=True).stdout.rstrip())
    for i, x in enumerate(imgs):
        f = np.float32(x) / 255
        got = np.fromfile(os.path.join(d, f"khu_{i}.bin"), "<f4").reshape(2, *f.shape)
        a = fl.apply(f, {"flicker": r[i]["fix"], "flicker_amt": 100}) if r[i]["fix"] else f
        b = fl.apply(f, {"flicker_even": 100})
        print(f"  {i}: khử lệch 1.x {np.abs(got[0] - a).mean() * 255:.2f} / 255 (khử làm đổi {np.abs(a - f).mean() * 255:.1f}); đều sáng lệch {np.abs(got[1] - b).mean() * 255:.2f} (đổi {np.abs(b - f).mean() * 255:.1f})")
