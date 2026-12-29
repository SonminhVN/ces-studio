"""Gói các bảng số của AI Auto Tone (lut3d_fivek.npz, ai_tone_ces.npz, scene_indoor.npz, scene_portrait.npz) thành một file cho bản Rust: python3 tools/goi_tone.py.
Ra ai/models/tone.bin: các mảng nối nhau theo đúng thứ tự mà ai/src/taste.rs đọc; mỗi mảng gồm số phần tử (u32) rồi tới số liệu
float16, float32 hoặc int32, chêm cho chẵn 4 byte."""
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "autoedit", "models")


def main():
    lut, ces, room, posed = (np.load(os.path.join(MODELS, n + ".npz")) for n in ("lut3d_fivek", "ai_tone_ces", "scene_indoor", "scene_portrait"))
    assert list(ces["ykeys"]) == ["med", "p25", "p75", "p995", "p005", "C", "face"], ces["ykeys"]
    half, full, whole = np.float16, np.float32, np.int32
    c = "cls.model."
    parts = [(lut[f"lut{i}"], half) for i in range(3)]
    for conv, norm in ((1, 3), (4, 6), (7, 9), (10, 12), (13, None), (16, None)):
        parts += [(lut[f"{c}{n}.{k}"], half) for n in (conv, norm) if n for k in ("weight", "bias")]
    parts += [(ces[k], full) for k in ("pca_mean", "pca_comp", "scene_mu", "scene_sd", "sc_mean", "sc_scale", "ridge_coef", "ridge_int")]
    leaf = ces["g_leaf"]
    # lá: feat = -1, thr mang luôn giá trị của lá
    parts += [(np.where(leaf, -1, ces["g_feat"]), whole), (np.where(leaf, ces["g_val"], ces["g_thr"]), full), (ces["g_left"], whole), (ces["g_right"], whole),
              (ces["g_roots"], whole), (ces["g_base"], full), (ces["w_ridge"], full), (room["w"], half), (room["b"], full), (posed["w"], half), (posed["b"], full)]
    out = b""
    for a, kind in parts:
        b = np.ascontiguousarray(a, kind).tobytes()
        out += np.uint32(np.size(a)).tobytes() + b + b"\0" * (-len(b) % 4)
    dst = os.path.join(ROOT, "ai", "models", "tone.bin")
    with open(dst, "wb") as f:
        f.write(out)
    print(dst, f"{len(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
