"""Gói autoedit/models/moment.npz thành ai/models/moment.bin cho bản Rust (ai/src/moment.rs): python3 tools/goi_khoanh_khac.py.
Các mảng float32 nối nhau: look (9 x 1280), geo (9 x 46), mean (46), std (46), bias (9)."""
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    z = np.load(os.path.join(ROOT, "autoedit", "models", "moment.npz"))
    dst = os.path.join(ROOT, "ai", "models", "moment.bin")
    with open(dst, "wb") as f:
        f.write(b"".join(np.ascontiguousarray(z[k], np.float32).tobytes() for k in ("look", "geo", "mean", "std", "bias")))
    print(dst, os.path.getsize(dst) // 1024, "KB")
