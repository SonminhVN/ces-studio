"""So phần chấm ảnh viết bằng Rust (crate ai/) với bản Python, trên ảnh thật: python3 tools/doi_chieu_ai.py ảnh1.jpg ảnh2.jpg ...

Hai bên nhận cùng một ảnh đã giải mã. Lệch nhỏ ở số lẻ là bình thường; phải giống ở điều người dùng thấy: ảnh nào bị loại, vì sao."""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
BIN = os.path.join(ROOT, "ai", "target", "release", "examples", "cham")
CUTS = {"cắt đầu": 1, "cắt chân": 2, "cắt ở mép bên": 4}
CFG = {"app": {}, "cull": {}}


def dump(name, rgb):
    rgb = np.asarray(rgb, np.float32) / (255 if rgb.dtype == np.uint8 else 1)
    with open(name, "wb") as f:
        f.write(np.float32([rgb.shape[1], rgb.shape[0]]).tobytes() + rgb.tobytes())


def one(path):
    """-> (kết quả Python, kết quả Rust) của một ảnh."""
    from autoedit.library import pipeline
    a = pipeline.analyze_job(path, CFG)
    src = pipeline._Source(path)
    with tempfile.TemporaryDirectory() as d:
        name = os.path.join(d, "a")
        dump(name + ".f32", src(pipeline.ANALYZE_SIDE))
        dump(name + ".big", src.half(3000))
        out = subprocess.run([BIN, os.path.join(ROOT, "autoedit", "models"), name], stdout=subprocess.PIPE, text=True, check=True).stdout
    return a, json.loads(out)


def main(paths):
    bad, far, ms, gaps = [], [], [], {"subj_sharp": [], "face_sharp": [], "L_median": [], "score": []}
    with ProcessPoolExecutor(3) as pool:
        for path, (p, r) in zip(paths, pool.map(one, paths)):
            a, name = p["analysis"], os.path.basename(path)
            ms.append(r["ms"])
            for k, g in gaps.items():
                x, y = (p["score"] if k == "score" else a[k]), r[k]
                if (x is None) != (y is None):
                    far.append((name, k, x, y))
                elif x is not None:
                    g.append(abs(x - y))
                    if g[-1] > 3:
                        far.append((name, k, x, round(y, 1)))
            cut = sum(v for t, v in CUTS.items() if t in a["cut"])
            mine = (a["whole"], cut, a["subj_sharp"] < 30, a["has_face"], len(a["people"] or []))
            his = (r["whole"], r["cut"], r["subj_sharp"] < 30, bool(r["faces_q"]), len(r["people"]))
            if mine != his:
                bad.append((name, mine, his))
            c, o = np.abs(np.float32(a["sig2"]["c"]).ravel() - np.float32(r["c"])).mean(), np.abs(np.float32(a["sig2"]["o"]) - np.float32(r["o"])).mean()
            if c > 1.5 or o > .02:
                far.append((name, "chữ ký", round(float(c), 2), round(float(o), 3)))
    print(f"{len(paths)} ảnh, Rust {np.median(ms):.0f} ms một ảnh. Lệch trung bình / lớn nhất:", {k: (round(float(np.mean(g)), 2), round(float(np.max(g)), 1)) for k, g in gaps.items() if g})
    for t in far:
        print("  lệch số:", *t)
    for t in bad:
        print("  KHÁC KẾT LUẬN (trọn khung, chỗ cắt, mờ, có mặt, số người):", *t)
    print("ĐẠT" if len(bad) <= len(paths) * .02 else "HỎNG", f"khác kết luận {len(bad)} / {len(paths)}")
    return len(bad)


if __name__ == "__main__":
    main(sys.argv[1:])
