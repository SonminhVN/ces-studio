"""So Smart Denoise, phục hồi nét sau crop, dựng lại vùng cháy của lõi Rust 2.0 (native/src/smart.rs) với bản Python.

    python3 tools/doi_chieu_phuc_hoi.py ảnh1.jpg ...        (cần: cd native && cargo build --release --example phuc_hoi)"""
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import core, cropai, denoise, highlight, smartdn  # noqa: E402

exe = os.path.join(ROOT, "native", "target", "release", "examples", "phuc_hoi")
for path in sys.argv[1:]:
    img = core.load_u8(path)
    h, w = img.shape[:2]
    lum = denoise.estimate_array(img)
    t = time.time()
    clean = smartdn.run(img, lum[0], gpu=False)
    sec = time.time() - t
    y, x = h // 4, w // 4
    a, b = (np.float32(i[y:y + 600, x:x + 900]) / 255 for i in (img, clean))
    f = np.float32(img) / 255
    hold = {}
    net, highlight.NET = highlight.NET, lambda v: hold.setdefault("ra", (hold.__setitem__("vao", v), net(v))[1])
    burn = highlight.estimate(f)
    highlight.NET = net
    layer = cropai.detail(a, gpu=False)
    want = {"khu": (clean, "u1"), "hoa": (smartdn.mix(a, b, .8, .7, .35, 1.0), "<f4"), "net": (layer, "u1"), "ghep": (cropai.blend(a, layer, cropai.power(70)), "<f4"),
            "sang": (highlight.apply(f, {"burn_amt": 80}, burn), "<f4"), "ban_do": (burn, "<f4")}
    with tempfile.TemporaryDirectory() as d:
        put = lambda n, v: open(os.path.join(d, n), "wb").write(v)  # noqa: E731
        put("anh.bin", np.uint32([w, h]).tobytes() + img.tobytes())
        put("chay.bin", np.uint32(burn.shape[1::-1]).tobytes() + burn.astype("<f4").tobytes())
        put("ra_mo_hinh.bin", hold.get("ra", np.zeros(0, "f4")).tobytes())
        print(os.path.basename(path), img.shape, "nhiễu", lum, f"Python {sec:.2f} giây")
        print(subprocess.run([exe, d], check=True, capture_output=True, text=True).stdout.strip())
        for k, (v, kind) in want.items():
            g = np.fromfile(os.path.join(d, k + ".bin"), kind)
            if g.size != v.size:
                print(f"  {k}: khác cỡ {g.size} / {v.size}" if burn.any() or k != "ban_do" else f"  {k}: ảnh không cháy")
                continue
            e = np.abs(g.astype(np.float32) - v.ravel()) * (1 if kind == "u1" else 255)
            print(f"  {k}: lệch trung bình {e.mean():.3f}, 99,9 % dưới {np.percentile(e, 99.9):.2f}, lớn nhất {e.max():.1f} /255")
