"""So Đồng bộ màu, Khớp màu theo ảnh mẫu của bản 2.0 (native/src/sync.rs, alike.rs) với bản 1.x.

    python3 tools/doi_chieu_mau.py thư_mục_ảnh bắt_đầu số_ảnh        (cần: cd native && cargo build --release --example dongbo)"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ai import faceai, people  # noqa: E402
from autoedit.engine import colormatch as cm, colorsync as cs, core, develop as dv  # noqa: E402

at, n = int(sys.argv[2]), int(sys.argv[3])
files = sorted(os.listdir(sys.argv[1]))[at:at + n]
with tempfile.TemporaryDirectory() as d:
    samples, imgs = [], []
    for i, f in enumerate(files):
        rgb = core.load_rgb(os.path.join(sys.argv[1], f), 1000)
        boxes, faces = people.detect(rgb) or [], faceai.detect(rgb)
        samples.append(cs.sample(rgb, boxes, faces))
        imgs.append(rgb)
        open(f"{d}/{i}.bin", "wb").write(np.uint32([rgb.shape[1], rgb.shape[0], len(boxes), len(faces)]).tobytes() + np.float32([b[:4] for b in boxes]).tobytes() + np.float32([x["box"] for x in faces]).tobytes() + (rgb * 255 + .5).astype(np.uint8).tobytes())
    a, b = (np.array(json.loads(x)) for x in subprocess.run([os.path.join(ROOT, "native/target/release/examples/dongbo"), d], check=True, capture_output=True, text=True).stdout.splitlines())
color, ev = cs.align(samples)
old = np.array([[cs.sliders(c, e)[k] for k in ("temp", "tint", "exposure")] for c, e in zip(color, ev)])
print("Đồng bộ màu, Temp Tint Exposure của từng ảnh, 1.x rồi 2.0:")
for x, y in zip(old, a):
    print("  ", x.round(1 if 1 else 2), y.round(1), "EV", x[2].round(2), y[2].round(2))
print("  lệch trung bình", np.abs(old - a).mean(0).round(2), "nhiều nhất", np.abs(old - a).max(0).round(2), "  (mức bù trung bình", np.abs(old).mean(0).round(2), ")")
half = len(files) // 2
prof = cm.merge_stats([cm.band_stats(x) for x in imgs[:half]])
keys = ["temp", "tint", "exposure", *cm.HSL_KEYS]
old = np.array([[m.get(k, 0) for k in keys] for m in (cm.match(x, {}, prof, wb=True, hsl=True, exposure=True) for x in imgs[half:])])
e = np.abs(old - b)
print("Khớp màu: lệch trung bình", {k: round(float(v), 2) for k, v in zip(("temp", "tint", "exposure"), e.mean(0))}, "Hue Sat Lum", [round(float(e[:, 3 + 8 * i:11 + 8 * i].mean()), 2) for i in range(3)], "nhiều nhất", e.max(0)[:3].round(2), e[:, 3:].max().round(1), "(thanh kéo trung bình", np.abs(old[:, 3:]).mean().round(1), ")")
