"""So trắng da viết bằng Rust (ai/src/skin.rs, lips.rs, native/src/white.rs) với bản Python: python3 tools/doi_chieu_da.py ảnh1.jpg ...

Mức trắng da để 100 cho dễ lộ sai khác. In độ trùng của vùng da, và ảnh lệch bao nhiêu trong vùng da."""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from doi_chieu_ai import dump  # noqa: E402

BIN = os.path.join(ROOT, "ai", "target", "release", "examples", "da")
EDIT = {"skin_amt": 100.0, "skin_look": "natural"}


def one(path, save=None):
    from autoedit.engine import automask, core, skintone
    rgb = core.load_rgb(path, 1600)
    skin, _body, lips = automask._people(rgb)
    skin, lips = ((np.clip(m, 0, 1) * 255 + .5).astype(np.uint8).astype(np.float32) / 255 for m in (skin, lips))
    mine = skintone.apply(rgb, EDIT, skin, skintone.measure(rgb, skin, EDIT, lips), lips=lips)
    with tempfile.TemporaryDirectory() as d:
        dump(d + "/a", rgb)
        ms = subprocess.run([BIN, ROOT, d + "/a", d + "/b"], check=True, stdout=subprocess.PIPE, text=True).stdout.split()
        out = np.fromfile(d + "/b", np.float32)
    n = rgb.shape[0] * rgb.shape[1]
    his, s2, l2 = out[:3 * n].reshape(rgb.shape), out[3 * n:4 * n].reshape(skin.shape), out[4 * n:].reshape(skin.shape)
    if save:
        np.savez_compressed(save, rgb=rgb, mine=mine, his=his, skin=skin, s2=s2, lips=lips, l2=l2)
    both = np.maximum(skin, s2) > .5
    same = lambda a, b: float(np.minimum(a, b).sum() / max(np.maximum(a, b).sum(), 1e-6)) if max(a.max(), b.max()) > .3 else 1.0
    diff = np.abs(mine - his).mean(-1) * 255
    return same(skin, s2), same(lips, l2), float(diff[both].mean()) if both.any() else 0.0, float(np.abs(mine - rgb).mean(-1)[both].mean() * 255) if both.any() else 0.0, float(both.mean()), ms


def main(paths):
    rows = []
    with ProcessPoolExecutor(3) as pool:
        for path, r in zip(paths, pool.map(one, paths)):
            rows.append(r)
            if r[0] < .93 or r[2] > 2.5:
                print(f"  {os.path.basename(path)}: vùng da trùng {r[0]:.0%}, môi {r[1]:.0%}; lệch {r[2]:.1f} / 255 (trắng da đổi {r[3]:.1f}); da chiếm {r[4]:.1%} ảnh")
    a = np.array([r[:4] for r in rows])
    ms = np.array([[float(v) for v in r[5]] for r in rows])
    print(f"{len(paths)} ảnh. Vùng da trùng {a[:, 0].mean():.1%}, môi {a[:, 1].mean():.1%}. Trong vùng da: lệch {a[:, 2].mean():.2f} / 255, còn trắng da đổi {a[:, 3].mean():.1f}. "
          f"Rust tìm da {np.median(ms[:, 0]):.0f} ms, tô {np.median(ms[:, 1]):.0f} ms")
    print("ĐẠT" if a[:, 0].mean() > .95 and a[:, 2].mean() < 1.5 else "HỎNG")


if __name__ == "__main__":
    main(sys.argv[1:])
