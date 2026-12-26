"""So phần đọc preset Lightroom của bản 2.0 (app/src/lrc.rs) với bản 1.x trên các file preset thật.

    cd app && cargo test --profile thu --no-run        rồi        python3 tools/doi_chieu_preset.py file_test file.zip thư_mục ..."""
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
from autoedit.engine import colorlut, develop as dv, lrpreset  # noqa: E402

WORDS = {"profile": ["color", "vivid", "landscape", "portrait", "neutral", "flat", "mono"], "vig_style": ["highlight", "paint", "color"]}
KINDS = ("linear", "radial", "lum_range", "color_range", "brush", "subject", "background", "skin", "teeth", "sky")
Q = {"linear": ("x0", "y0", "x1", "y1"), "radial": ("cx", "cy", "rx", "ry", "angle", "feather")}
ADJ = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "temp", "tint", "hue", "saturation", "texture", "clarity", "dehaze", "sharpness", "noise")
SAME = {"lens_ca": "lens_ca"}
NAMES = [k for k in dv.DEFAULTS if k.split("_")[0] in ("temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity", "vibrance", "saturation",
         "hue", "sat", "lum", "bw", "profile", "dehaze", "pc", "cg", "cal", "sharp", "vig", "grain", "defringe", "tr", "rotate", "lens") or k in ("nr_lum", "nr_lum_detail", "nr_lum_contrast", "nr_color", "nr_color_detail", "nr_color_smooth")]
NAMES = [k for k in NAMES if k not in ("lens_profile",)]
exe, *src = sys.argv[1:]
with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([exe, "dump_presets", "--nocapture"], env={**os.environ, "CES_LR": "|".join(src), "CES_LR_RA": d + "/ra", "CES_LR_TEN": " ".join(NAMES)}, capture_output=True, text=True)
    if not os.path.exists(d + "/ra"):
        sys.exit(r.stdout[-2000:] + r.stderr[-2000:])
    new = json.load(open(d + "/ra", encoding="utf-8"))
old, bad = lrpreset.scan(src)
print(f"{len(old)} preset ở 1.x, {len(new['found'])} ở 2.0; bỏ qua {len(bad)} / {len(new['bad'])}")
num = lambda k, v: float(WORDS[k].index(v)) if isinstance(v, str) and k in WORDS and v in WORDS[k] else (float(v) if isinstance(v, (int, float, bool)) else None)  # noqa: E731
key = lambda n, f: (n.strip(), f.strip())  # noqa: E731
off, table = Counter(), {}
for g in new["found"]:
    table.setdefault(key(g["name"], g["folder"]), []).append(g)
worst = 0
for o in old:
    c = table.get(key(o.name, o.folder))
    if not c:
        off["thiếu: " + o.name] += 1
        continue
    g = c.pop(0)
    for k in NAMES:
        v = dv.get(o.edit, k)
        if k == "profile" and str(v).startswith("lut:"):
            if g["lut"] is None:
                off["bảng màu"] += 1
                continue
            lo, hi, n, px = g["lut"]
            want = colorlut.sample(o.lut.table.astype(np.float32) / 65535, np.float32([[[.1, .5, .9], [.8, .3, .2], [.33, .66, .5]]]))[0]
            worst = max(worst, float(np.abs(want - np.array(px)).max()), abs(lo - o.lut.lo), abs(hi - o.lut.hi))
            continue
        a, b = num(k, v), g["edit"][k]
        if a is not None and abs(a - b) > .06:
            off[k] += 1
            if off[k] < 3:
                print("   lệch", o.name, k, a, b)
    for i, k in enumerate(("curve_rgb", "curve_r", "curve_g", "curve_b")):
        a = dv.get(o.edit, k) or []
        if len(a) != len(g["curves"][i]) or a and np.abs(np.array(a) - np.array(g["curves"][i])).max() > .01:
            off[k] += 1
    if sorted(set(o.groups) & {p for p in o.groups if dv.is_copy_item(p)}) != sorted(g["parts"]):
        off["các mục"] += 1
        if off["các mục"] < 4:
            print("   mục", o.name, sorted(set(o.groups) ^ set(g["parts"])))
    if sorted(o.notes) != sorted(g["notes"]):
        off["ghi chú"] += 1
        if off["ghi chú"] < 4:
            print("   ghi chú", o.name, o.notes, g["notes"])
    m = o.edit.get("masks") or []
    if len(m) != len(g["masks"]):
        off["mask"] += 1
        continue
    for a, b in zip(m, g["masks"]):
        ok = all(abs(a["adj"].get(k, 0) - b["adj"][i]) < .02 for i, k in enumerate(ADJ)) and abs(a["amount"] - b["amount"]) < .1 and len(a["parts"]) == len(b["parts"])
        for p, (kind, join, inv, q) in zip(a["parts"], b["parts"]):
            ok &= KINDS[kind] == p["type"] and ("add", "sub", "intersect")[join] == p.get("mode", "add") and inv == bool(p.get("invert")) and all(abs(p[n] - v) < .06 for n, v in zip(Q.get(p["type"], ()), q))
        off["mask"] += not ok
print("  bảng màu lệch nhiều nhất", round(worst, 4), "  khác nhau:", dict(off) or "không có")
