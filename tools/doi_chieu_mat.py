"""So phần xét mắt nhắm của bản 2.0 (ai/src/blink.rs) với bản 1.x.

    python3 tools/doi_chieu_mat.py thư_mục_ảnh bước số_ảnh        (cần: cd ai && cargo build --release --example mat)"""
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ai import faceai  # noqa: E402
from autoedit.engine import core  # noqa: E402
from autoedit.library import pipeline  # noqa: E402

files = sorted(f for f in os.listdir(sys.argv[1]) if not f.startswith("."))[::int(sys.argv[2])][:int(sys.argv[3])]
rows, names, spent = [], [], 0
with tempfile.TemporaryDirectory() as d:
    for i, f in enumerate(files):
        big = core.load_rgb(os.path.join(sys.argv[1], f), 2048)
        rgb = core.resize_long(big, pipeline.ANALYZE_SIDE)
        t = time.time()
        a = faceai.analyze(rgb, pipeline._look_faces(rgb)[1], lambda big=big: big)
        spent += time.time() - t
        rows.append([-1 if a.get(k) is None else a[k] for k in ("eyes_open", "eyes_open_calm", "smile")])
        u = lambda x: (x * 255 + .5).astype(np.uint8)  # noqa: E731
        names.append(f"{d}/{i}")
        open(names[-1], "wb").write(np.uint32([rgb.shape[1], rgb.shape[0], big.shape[1], big.shape[0]]).tobytes() + u(rgb).tobytes() + u(big).tobytes())
    r = subprocess.run([os.path.join(ROOT, "ai/target/release/examples/mat"), *names], capture_output=True, text=True, check=True)
a, b = np.array(rows, float), np.array([[float(v) for v in x.split()] for x in r.stdout.splitlines()])
print(f"{len(a)} ảnh, 1.x {spent:.1f} giây, 2.0 {r.stderr.strip()}")
for k, n in enumerate(("mở", "mở, bỏ mặt biểu cảm", "cười")):
    both = (a[:, k] >= 0) & (b[:, k] >= 0)
    e = np.abs(a[both, k] - b[both, k])
    print(f"  {n}: cùng có số {both.sum()}, chỉ một bản có {((a[:, k] >= 0) != (b[:, k] >= 0)).sum()}, lệch giữa {np.median(e) if len(e) else 0:.3f}, nhiều nhất {e.max() if len(e) else 0:.2f}")
print("  nhắm (dưới 25):", int(((a[:, 0] >= 0) & (a[:, 0] < 25)).sum()), "/", int(((b[:, 0] >= 0) & (b[:, 0] < 25)).sum()))
