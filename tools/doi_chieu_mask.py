"""So Masking, Spot Removal, Red Eye và các vùng AI (chủ thể, trời, răng) của bản 2.0 với bản 1.x.

    python3 tools/doi_chieu_mask.py ảnh1.jpg ...        (cần: cd ai && cargo build --release --example vung)"""
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import automask, core, devlocal, masking  # noqa: E402

KINDS = ("linear", "radial", "lum_range", "color_range", "brush", "subject", "background", "skin", "teeth", "sky")
Q = {"linear": ("x0", "y0", "x1", "y1"), "radial": ("cx", "cy", "rx", "ry", "angle", "feather"), "lum_range": ("lo", "hi", "smooth"), "color_range": ("a", "b", "tol")}
ADJ = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "temp", "tint", "hue", "saturation", "texture", "clarity", "dehaze", "sharpness", "noise", "color_h", "color_s")


def pack(spots, eyes, masks):
    """Thiết lập của bản 1.x -> dãy số của Local::pack."""
    v = [len(spots)]
    for s in spots:
        v += [s["x"], s["y"], s["sx"], s["sy"], s["r"], s["mode"] == "heal", s["feather"], s["opacity"]]
    v.append(len(eyes))
    for e in eyes:
        v += [e[k] for k in ("x", "y", "rx", "ry", "pupil", "darken")]
    v.append(len(masks))
    for m in masks:
        v += [0, 1, bool(m.get("invert")), m.get("amount", 100)] + [m["adj"].get(k, 0) for k in ADJ] + [len(m["parts"])]
        for p in m["parts"]:
            q = [p.get(k, 0) for k in Q.get(p["type"], ("shift", "feather"))]
            v += [KINDS.index(p["type"]), ("add", "sub", "intersect").index(p.get("mode", "add")), bool(p.get("invert")), *q, *[0] * (6 - len(q)), len(p.get("strokes", []))]
            for s in p.get("strokes", []):
                v += [s["size"], s["feather"], s["flow"], s["density"], bool(s.get("erase")), len(s["pts"]), *np.ravel(s["pts"])]
    return np.float32(v)


BRUSH = {"type": "brush", "strokes": [{"size": .06, "feather": 60, "flow": 100, "density": 90, "pts": [[.2, .3], [.35, .5], [.6, .55]]},
                                      {"size": .03, "feather": 20, "flow": 80, "density": 100, "erase": True, "pts": [[.3, .4], [.5, .5]]}]}
MASKS = [
    {"parts": [{"type": "linear", "x0": .5, "y0": .1, "x1": .55, "y1": .7}], "adj": {"exposure": -.8, "temp": 20, "dehaze": 25}},
    {"parts": [{"type": "radial", "cx": .45, "cy": .5, "rx": .25, "ry": .3, "angle": 20, "feather": 60}, dict(BRUSH, mode="add")], "invert": True, "adj": {"contrast": 30, "clarity": 40, "saturation": -40}},
    {"parts": [{"type": "lum_range", "lo": 40, "hi": 80, "smooth": 50}, {"type": "color_range", "a": 5, "b": 12, "tol": 60, "mode": "intersect"}], "adj": {"highlights": -50, "shadows": 40, "hue": 60}},
    {"parts": [{"type": "subject", "shift": 30, "feather": 20}, dict(BRUSH, mode="sub")], "adj": {"exposure": .6, "texture": 30, "sharpness": 60, "color_h": 40, "color_s": 50}},
    {"parts": [{"type": "background", "shift": 0, "feather": 0}], "adj": {"sharpness": -60, "noise": 50, "whites": -20, "blacks": 15, "tint": 10}}]
SPOTS = [dict(x=x, y=y, sx=x + .06, sy=y + .02, r=r, mode=m, feather=50, opacity=100) for x, y, r, m in ((.3, .3, .02, "heal"), (.62, .55, .035, "clone"), (.99, .5, .03, "heal"))]
EYES = [dict(x=.5, y=.4, rx=.05, ry=.05, pupil=50, darken=50)]
exe = os.path.join(ROOT, "ai", "target", "release", "examples", "vung")
for path in sys.argv[1:]:
    rgb = core.load_rgb(path, 1600)
    h, w = rgb.shape[:2]
    regions = {k: (np.clip(f(rgb), 0, 1) * 255 + .5).astype(np.uint8) for k, f in (("chu_the", automask._subject), ("troi", automask._sky), ("rang", automask._teeth))}
    regions["chu_the"] = cv2.resize(regions["chu_the"], (w, h), interpolation=cv2.INTER_LINEAR)

    class Known(automask.Regions):
        def _find(self, kind):
            return regions["chu_the"]
    known = Known(path, {})
    with tempfile.TemporaryDirectory() as d:
        put = lambda n, v: open(os.path.join(d, n), "wb").write(v)  # noqa: E731
        put("anh.bin", np.uint32([w, h]).tobytes() + (rgb * 255 + .5).astype(np.uint8).tobytes())
        put("vung.bin", regions["chu_the"].tobytes())
        put("sua.bin", pack(SPOTS, EYES, MASKS).tobytes())
        print(os.path.basename(path), rgb.shape)
        print(subprocess.run([exe, d], check=True, capture_output=True, text=True).stdout.rstrip())
        got = lambda n, t="<f4": np.fromfile(os.path.join(d, n), t)  # noqa: E731
        for k in regions:
            a, b = got(k + ".bin", "u1").reshape(h, w), cv2.resize(regions[k], (w, h), interpolation=cv2.INTER_LINEAR)
            both = ((a > 127) | (b > 127)).sum()
            print(f"  vùng {k}: trùng nhau {((a > 127) & (b > 127)).sum() / both if both else 1:.3f}, chiếm {(b > 127).mean():.3f} ảnh")
        for i, m in enumerate(MASKS):
            a, b = got(f"mask_{i}.bin").reshape(h, w), masking.raster(m, rgb, known)
            c, e = got(f"anh_{i}.bin").reshape(h, w, 3), masking.apply(rgb, [m], regions=known)
            print(f"  mask {i}: vùng lệch {np.abs(a - b).mean() * 255:.3f} / 255, ảnh lệch {np.abs(c - e).mean() * 255:.3f}, lớn nhất {np.abs(c - e).max() * 255:.1f}")
        a, b = got("cham.bin").reshape(h, w, 3), devlocal.apply_redeye(devlocal.apply_spots(rgb, SPOTS), EYES)
        print(f"  chấm xoá, mắt đỏ: lệch {np.abs(a - b).mean() * 255:.4f}, lớn nhất {np.abs(a - b).max() * 255:.1f}; chỗ lấy mẫu lệch nhiều nhất",
              np.abs(got("nguon.bin").reshape(-1, 2) - [devlocal.find_source(rgb, s["x"], s["y"], s["r"]) for s in SPOTS]).max().round(4))
