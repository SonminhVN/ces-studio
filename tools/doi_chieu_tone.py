"""So AI Auto Tone, Auto màu viết bằng Rust (ai/src/tune.rs) với bản Python: python3 tools/doi_chieu_tone.py ảnh1.jpg ...

So từng thanh kéo, rồi so hai ảnh dựng ra (điều người dùng thấy): lệch trung bình dưới 2 / 255 coi như giống."""
import json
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

BIN = os.path.join(ROOT, "ai", "target", "release", "examples", "chinh")
COLORS = ("red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta")
DIALS = ["temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity", "vibrance", "saturation"] + [
    f"{p}_{c}" for p in ("hue", "sat", "lum") for c in COLORS]


def one(path):
    from autoedit.engine import ai_tone, core, develop
    rgb = core.load_rgb(path, 512)
    mine = [ai_tone.auto_tone(rgb, {}, recolour=r) for r in (False, True)]
    with tempfile.TemporaryDirectory() as d:
        dump(d + "/a", rgb)
        his = json.loads(subprocess.run([BIN, os.path.join(ROOT, "autoedit", "models"), d + "/a"], check=True, stdout=subprocess.PIPE, text=True).stdout)
    out = []
    for m, h in zip(mine, (his["tone"], his["full"])):
        h = dict(zip(DIALS, h))
        far = {k: (round(float(m.get(k) or 0), 2), round(h[k], 2)) for k in DIALS if abs(float(m.get(k) or 0) - h[k]) > (.12 if k == "exposure" else 4)}
        a, b = (develop.apply_global(rgb, {k: float(e.get(k) or 0) for k in DIALS}) for e in (m, h))
        out.append((far, float(np.abs(np.clip(a, 0, 1) - np.clip(b, 0, 1)).mean() * 255), float(np.clip(b, 0, 1).mean() - np.clip(a, 0, 1).mean()) * 255))
    return out, his["ms"], bool(mine[1].get("auto_lum")), his["lift"] > 0


def main(paths):
    ms, tone, full, lift = [], [], [], 0
    with ProcessPoolExecutor(3) as pool:
        for path, ((a, b), t, l1, l2) in zip(paths, pool.map(one, paths)):
            ms.append(t)
            tone.append(a[1])
            full.append(b[1])
            lift += l1 != l2
            if a[1] > 2 or b[1] > 2 or l1 != l2:
                print(f"  {os.path.basename(path)}: ảnh lệch {a[1]:.1f} / {b[1]:.1f} (sáng hơn {b[2]:+.1f}), nâng da {l1} / {l2}; thanh lệch {b[0]}")
    close = sum(v < 2 for v in full) / len(full)
    print(f"{len(paths)} ảnh, Rust {np.median(ms):.0f} ms. Ảnh dựng ra lệch trung bình: Auto Tone {np.mean(tone):.2f}, kèm Color Mixer {np.mean(full):.2f} / 255; "
          f"dưới 2: {close:.0%}; khác quyết định nâng da: {lift}")
    print("ĐẠT" if close > .9 and np.mean(full) < 1.5 else "HỎNG")


if __name__ == "__main__":
    main(sys.argv[1:])
