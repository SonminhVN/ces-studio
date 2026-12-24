"""So lõi Rust 2.0 (native/src/photo.rs) với bản Python trên vài ảnh: lệch màu lớn nhất, Auto Tone có ra cùng số không.

    python3 tools/doi_chieu_rust.py ảnh1.jpg ảnh2.jpg ...        (cần: cd native && cargo build --release --example doi_chieu)"""
import os
import subprocess
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.engine import core, develop as dv  # noqa: E402

KEYS = ("temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity", "vibrance", "saturation",
        *(f"{k}_{c}" for k in ("hue", "sat", "lum") for c in dv.COLORS8))
CASES = ({"exposure": .7}, {"temp": 25, "tint": -10, "contrast": 20}, {"highlights": -60, "shadows": 45}, {"whites": 15, "blacks": -20, "vibrance": 30},
         {"clarity": 40, "texture": 30}, {"hue_green": -30, "sat_blue": 25, "lum_orange": 40, "saturation": -15},
         {"exposure": -.4, "highlights": -40, "shadows": 60, "temp": -12, "vibrance": 12, "lum_red": 18, "lum_orange": 60})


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
            np.float32([[c.get(k, 0) for k in KEYS] for c in CASES]).tofile(f"{d}/sua.bin")
            r = subprocess.run([exe, d], capture_output=True, text=True, check=True)
            for i, c in enumerate(CASES):
                a, b = np.clip(dv.apply_global(img, c), 0, 1), np.clip(np.fromfile(f"{d}/ra{i}.bin", np.float32).reshape(img.shape), 0, 1)
                e = np.abs(a - b) * 255
                bad += np.percentile(e, 99.9) > 1.5
                print(f"{os.path.basename(path)} {c}: lệch giữa {np.median(e):.2f}, 99,9 % {np.percentile(e, 99.9):.2f}, lớn nhất {e.max():.1f} (trên 255)")
            mine, py = [float(v) for v in r.stdout.split()], dv.auto_tone(small, {})
            want = [py.get(k, 0.0) for k in ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "vibrance")]
            same = np.allclose(mine, want, atol=.011)
            bad += not same
            print("Auto Tone", "giống hệt" if same else f"KHÁC {mine} / {want}", "|", r.stderr.replace("\n", " "))
    print("ĐẠT" if not bad else f"{bad} chỗ lệch")


if __name__ == "__main__":
    main()
