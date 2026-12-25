"""So lõi Rust 2.0 (native/src/photo.rs) với bản Python trên vài ảnh: lệch màu lớn nhất, Auto Tone có ra cùng số không.

    python3 tools/doi_chieu_rust.py ảnh1.jpg ảnh2.jpg ...        (cần: cd native && cargo build --release --example doi_chieu)"""
import os
import subprocess
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import core, denoise, develop as dv, devlocal as dl  # noqa: E402
from autoedit.library import pipeline  # noqa: E402

KEYS = ("temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity", "vibrance", "saturation",
        *(f"{k}_{c}" for k in ("hue", "sat", "lum") for c in dv.COLORS8))
MORE = ["profile", "profile_amount", "dehaze", "pc_highlights", "pc_lights", "pc_darks", "pc_shadows", "pc_split1", "pc_split2", "pc_split3",
        *(f"bw_{c}" for c in dv.COLORS8), *(f"cg_{z}_{k}" for z in ("shadow", "mid", "high", "global") for k in "hsl"), "cg_blend", "cg_balance",
        "cal_shadow_tint", *(f"cal_{c}_{k}" for c in ("red", "green", "blue") for k in "hs"),
        "nr_lum", "nr_lum_detail", "nr_lum_contrast", "nr_color", "nr_color_detail", "nr_color_smooth",
        "lens_ca", "defringe_purple", "defringe_green", "lens_vig", "lens_vig_mid", "lens_distort", "upright", "up_rot", "up_v", "up_h",
        "tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_scale", "tr_x", "tr_y", "tr_constrain", "x", "y", "w", "h",
        "sharp_amount", "sharp_radius", "sharp_detail", "sharp_masking", "vig_style", "vig_amount", "vig_mid", "vig_round", "vig_feather",
        "vig_highlights", "grain_amount", "grain_size", "grain_rough"]                # đúng thứ tự enum Dial trong native/src/more.rs
WORDS = {"profile": ["color", "vivid", "landscape", "portrait", "neutral", "flat", "mono"], "vig_style": ["highlight", "paint", "color"]}
CURVES = ("curve_rgb", "curve_r", "curve_g", "curve_b")
CASES = ({"exposure": .7}, {"temp": 25, "tint": -10, "contrast": 20}, {"highlights": -60, "shadows": 45}, {"whites": 15, "blacks": -20, "vibrance": 30},
         {"clarity": 40, "texture": 30}, {"hue_green": -30, "sat_blue": 25, "lum_orange": 40, "saturation": -15},
         {"exposure": -.4, "highlights": -40, "shadows": 60, "temp": -12, "vibrance": 12, "lum_red": 18, "lum_orange": 60},
         {"dehaze": 40, "shadows": 20}, {"dehaze": -35}, {"pc_highlights": -40, "pc_lights": 30, "pc_shadows": 25, "pc_split2": 40},
         {"curve_rgb": [[0, 10], [70, 50], [180, 210], [255, 250]], "curve_b": [[0, 0], [128, 145], [255, 255]]},
         {"bw": True, "bw_red": 30, "bw_blue": -40, "contrast": 15}, {"profile": "landscape", "profile_amount": 150}, {"profile": "portrait", "temp": 8},
         {"cg_shadow_h": 220, "cg_shadow_s": 30, "cg_high_h": 45, "cg_high_s": 25, "cg_mid_l": 15, "cg_blend": 70, "cg_balance": -20},
         {"cal_red_h": 20, "cal_green_s": 30, "cal_blue_h": -25, "cal_shadow_tint": 15}, {"nr_color": 40, "nr_lum": 50}, {"nr_lum": 30, "clarity": 20},
         {"lens_vig": 40, "lens_vig_mid": 30}, {"defringe_purple": 12, "defringe_green": 8}, {"lens_ca": True}, {"rotate": 3.5},
         {"tr_vertical": 30, "tr_horizontal": -20, "tr_scale": 90, "tr_x": 5}, {"lens_distort": 40}, {"lens_distort": -30, "rotate": -2, "tr_constrain": True},
         {"sharp_amount": 80, "sharp_radius": 1.4, "sharp_masking": 40}, {"sharp_amount": 50, "x": .1, "y": .2, "w": .5, "h": .6},
         {"vig_amount": -50, "vig_round": 40, "vig_highlights": 30}, {"vig_amount": 40, "vig_round": -50, "vig_feather": 80},
         {"vig_amount": -60, "vig_style": "color"}, {"vig_amount": -60, "vig_style": "paint", "exposure": .3})


def pack(c):
    """Như Edit::pack của Rust."""
    more = []
    for i, k in enumerate(MORE):
        rest = {"w": 1, "h": 1, "profile": 0, "vig_style": 0, "upright": 0}.get(k, dv.DEFAULTS.get(k, 0))
        v = WORDS[k].index(c[k]) if k in c and k in WORDS else float(c.get(k, rest))
        more += [i, v] if v != rest else []
    curves = [x for k in CURVES for x in (len(c.get(k, ())), *(v for p in c.get(k, ()) for v in p))]
    return np.float32([*(c.get(k, 0) for k in KEYS), c.get("bw", False), 0, 0, 0, 0, 0, 0, 0, 0, 50, 50, 1, 0, 50, 0, 0, 50, 50, 0, 0, 0, 50, len(more) // 2, *more, *curves])


def main():
    exe = os.path.join(ROOT, "native", "target", "release", "examples", "doi_chieu")
    bad = 0
    for path in sys.argv[1:]:
        img, small = core.load_rgb(path, 1200), None
        small = dv.shrink(core.load_rgb(path, 512), 240)
        with tempfile.TemporaryDirectory() as d:
            for name, a in (("vao", img), ("nho", small)):
                with open(f"{d}/{name}.bin", "wb") as f:
                    f.write(np.float32(a.shape[1::-1]).tobytes() + np.ascontiguousarray(a, np.float32).tobytes())
            for i, c in enumerate(CASES):
                pack(c).tofile(f"{d}/sua{i}.bin")
            r = subprocess.run([exe, d], capture_output=True, text=True, check=True)
            for i, c in enumerate(CASES):
                e = {k: v for k, v in c.items() if k in dv.DEFAULTS}
                a = np.clip(pipeline.render(img, e, crop=[c[k] for k in "xywh"] if "x" in c else None, logo=False), 0, 1)
                b = np.clip(np.fromfile(f"{d}/ra{i}.bin", np.float32).reshape(a.shape), 0, 1)
                e = np.abs(a - b) * 255
                bad += np.percentile(e, 99.9) > 1.5
                print(f"{os.path.basename(path)} {c}: lệch giữa {np.median(e):.2f}, 99,9 % {np.percentile(e, 99.9):.2f}, lớn nhất {e.max():.1f} (trên 255)")
            first, *others = r.stdout.splitlines()
            print(*others)
            mine, py = [float(v) for v in first.split()], dv.auto_tone(small, {})
            want = [py.get(k, 0.0) for k in ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "vibrance")]
            same = np.allclose(mine, want, atol=.011)
            bad += not same
            up = [dl.upright_params(img, m) for m in ("level", "vertical", "full")]
            print("Upright: Python", [tuple(u.values()) for u in up], "| Auto WB: Python", dv.auto_wb(img), "| nhiễu: Python", denoise.estimate(img))
            print("Auto Tone", "giống hệt" if same else f"KHÁC {mine} / {want}", "|", r.stderr.replace("\n", " "))
    print("ĐẠT" if not bad else f"{bad} chỗ lệch")


if __name__ == "__main__":
    main()
