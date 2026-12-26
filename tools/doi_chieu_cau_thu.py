"""So Nhận dạng cầu thủ của bản 2.0 (ai/src/squad.rs, native/src/squad.rs) với bản 1.x trên một bộ ảnh.

    python3 tools/doi_chieu_cau_thu.py thư_mục_ảnh số_ảnh        (cần: cd ai && cargo build --release --example cau_thu)"""
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ai import people, players  # noqa: E402
from autoedit.engine import core  # noqa: E402
from autoedit.library import players as squad  # noqa: E402

files = sorted(os.listdir(sys.argv[1]))[int(sys.argv[3]) if len(sys.argv) > 3 else 0:][:int(sys.argv[2])]
exe = os.path.join(ROOT, "ai", "target", "release", "examples", "cau_thu")
shots, when, spent = [], [], 0
with tempfile.TemporaryDirectory() as d:
    for i, f in enumerate(files):
        p = os.path.join(sys.argv[1], f)
        rgb = core.load_rgb(p, players.SIDE)
        e = Image.open(p).getexif().get_ifd(0x8769)
        h, m, s = e.get(0x9003, "0 0:0:0").split(" ")[1].split(":")
        when.append(int(h) * 3600 + int(m) * 60 + float(s + "." + str(e.get(0x9291, "0")).strip()))
        boxes = [b[:4] for b in people.detect(rgb) if b[4] >= .4]
        t = time.time()
        got = players.look(rgb, boxes)
        spent += time.time() - t
        shots.append(squad.Shot(f, when[-1], "A", got))
        open(os.path.join(d, f"{i}.bin"), "wb").write(np.uint32([rgb.shape[1], rgb.shape[0], len(boxes)]).tobytes() + np.float32(boxes).tobytes() + (rgb * 255 + .5).astype(np.uint8).tobytes())
    np.float32(when).tofile(os.path.join(d, "gio.bin"))
    a = np.array([-1 if g is None else g for g in squad.gather(shots, whole=True)])
    print(f"{len(files)} ảnh, 1.x tả {spent:.1f} giây")
    print(subprocess.run([exe, d], check=True, capture_output=True, text=True).stdout.rstrip())
    b = np.fromfile(os.path.join(d, "nhom.bin"), "<f4").astype(int)
    x, y = np.fromfile(os.path.join(d, "ta.bin"), "<f4").reshape(-1, sum(players.SIZES) + 2), np.concatenate([np.c_[s.kit, s.sharp, s.clear] for s in shots])
print(f"  số người {len(x)} / {len(y)}")
if len(x) == len(y):
    at = np.cumsum([0, *players.SIZES])
    print("  độ giống giữa hai bản của cùng một người (1 = trùng):", [round(float(np.median((x[:, p:q] * y[:, p:q]).sum(1) / np.linalg.norm(x[:, p:q], axis=1) / np.linalg.norm(y[:, p:q], axis=1))), 4) for p, q in zip(at, at[1:])], "nét lệch", np.abs(x[:, -2] - y[:, -2]).max().round(1), "mặt lệch", np.abs(x[:, -1] - y[:, -1]).max().round(2))
print(f"  có cầu thủ: 1.x {(a >= 0).sum()}, 2.0 {(b >= 0).sum()}, cùng có / không {((a >= 0) == (b >= 0)).mean():.3f}; số nhóm {a.max() + 1} / {b.max() + 1}")
i, j = np.triu_indices(len(a), 1)
ok = (a[i] >= 0) & (a[j] >= 0) & (b[i] >= 0) & (b[j] >= 0)
s, t = (a[i] == a[j])[ok], (b[i] == b[j])[ok]
print(f"  cặp ảnh cùng người theo 1.x mà 2.0 cũng nói vậy {(s & t).sum() / max(1, s.sum()):.3f}, theo 2.0 mà 1.x cũng nói vậy {(s & t).sum() / max(1, t.sum()):.3f}")
