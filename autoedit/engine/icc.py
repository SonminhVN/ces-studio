"""Đổi không gian màu khi xuất (Adobe RGB, Display P3) và tạo hồ sơ ICC đi kèm, không cần file .icc ngoài."""
from __future__ import annotations

import struct
from functools import lru_cache

import numpy as np

from autoedit.engine import core

# (tên hiện trong phần mềm khác, toạ độ xy của đỏ / lục / lam, gamma; 0 = đường cong sRGB). Điểm trắng D65.
SPACES = {
    "srgb": ("sRGB IEC61966-2.1", ((.64, .33), (.30, .60), (.15, .06)), 0),
    "adobe": ("Compatible with Adobe RGB (1998)", ((.64, .33), (.21, .71), (.15, .06)), 563 / 256),
    "p3": ("Display P3", ((.68, .32), (.265, .69), (.15, .06)), 0),
}
D65, D50 = np.array([.95047, 1.0, 1.08883]), np.array([.9642, 1.0, .8249])
BRADFORD = np.array([[.8951, .2664, -.1614], [-.7502, 1.7135, .0367], [.0389, -.0685, 1.0296]])


def _to_xyz(space):
    m = np.array([[x / y, 1, (1 - x - y) / y] for x, y in SPACES[space][1]]).T
    return m * np.linalg.solve(m, D65)


def detect(profile):
    """Không gian màu của ảnh gốc theo ICC nhúng trong file (mặc định sRGB)."""
    b = (profile or b"").replace(b"\0", b"")
    return "adobe" if b"Adobe RGB" in b else "p3" if b"Display P3" in b else "srgb"


def _decode(x, space):
    g = SPACES[space][2]
    return np.power(np.clip(x, 0, 1), g, dtype=np.float32) if g else core.srgb_to_linear(np.clip(x, 0, 1))


def _encode(x, space):
    g = SPACES[space][2]
    return np.power(np.clip(x, 0, 1), 1 / g, dtype=np.float32) if g else core.linear_to_srgb(np.clip(x, 0, 1))


def convert(rgb, src, dst):
    """Ảnh float 0..1 từ không gian `src` sang `dst`."""
    if src == dst:
        return rgb
    m = np.linalg.solve(_to_xyz(dst), _to_xyz(src)).astype(np.float32)
    out = np.empty_like(rgb, np.float32)
    for y in range(0, rgb.shape[0], 512):                 # từng dải: đỡ tốn RAM với ảnh lớn
        out[y:y + 512] = _encode(_decode(rgb[y:y + 512], src) @ m.T, dst)
    return out


@lru_cache(maxsize=None)
def profile(space):
    """Hồ sơ ICC v2 dạng ma trận + đường cong cho không gian màu."""
    name, _xy, gamma = SPACES[space]
    adapt = np.linalg.solve(BRADFORD, np.diag(BRADFORD @ D50 / (BRADFORD @ D65)) @ BRADFORD)
    cols = (adapt @ _to_xyz(space)).T

    def xyz(v):
        return b"XYZ \0\0\0\0" + b"".join(struct.pack(">i", round(float(a) * 65536)) for a in v)
    if gamma:
        trc = b"curv\0\0\0\0" + struct.pack(">IH", 1, round(gamma * 256)) + b"\0\0"
    else:
        t = core.srgb_to_linear(np.linspace(0, 1, 1024))
        trc = b"curv\0\0\0\0" + struct.pack(">I", 1024) + (t * 65535 + .5).astype(">u2").tobytes()
    text = name.encode("ascii") + b"\0"
    desc = b"desc\0\0\0\0" + struct.pack(">I", len(text)) + text + b"\0" * 78
    tags = [(b"desc", desc), (b"cprt", b"text\0\0\0\0No copyright, use freely\0"), (b"wtpt", xyz(D50)),
            (b"rXYZ", xyz(cols[0])), (b"gXYZ", xyz(cols[1])), (b"bXYZ", xyz(cols[2])),
            (b"rTRC", trc), (b"gTRC", trc), (b"bTRC", trc)]
    table, body, at, seen = struct.pack(">I", len(tags)), b"", 128 + 4 + 12 * len(tags), {}
    for sig, data in tags:
        if data not in seen:
            seen[data] = at + len(body)
            body += data + b"\0" * (-len(data) % 4)
        table += sig + struct.pack(">II", seen[data], len(data))
    head = struct.pack(">I4sI4s4s4s6H4s4sI4s4sQI3i", at + len(body), b"\0\0\0\0", 0x02100000, b"mntr", b"RGB ", b"XYZ ",
                       2024, 1, 1, 0, 0, 0, b"acsp", b"\0\0\0\0", 0, b"\0\0\0\0", b"\0\0\0\0", 0, 0, *(round(float(v) * 65536) for v in D50))
    return head + b"\0" * (128 - len(head)) + table + body


__all__ = ["SPACES", "convert", "detect", "profile"]
