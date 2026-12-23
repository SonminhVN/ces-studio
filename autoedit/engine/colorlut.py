"""Bảng màu 3D (LUT) dùng làm Profile ở Develop: đọc bảng RGB trong preset Camera Raw, lưu, nội suy nhanh.

    decode(text)          bảng RGB dạng chữ trong .xmp -> Lut | None
    save(lut) / load(k)   presets/profiles/<mã>.npz; k = "lut:<mã>" là giá trị lưu ở edit["profile"]
    names()               {k: tên} các bảng đang có
    sample(T, x)          nội suy bảng [r][g][b] cho ảnh float 0..1

Bảng luôn được lưu theo sRGB; bảng đo ở không gian màu khác được đổi ngay lúc đọc."""
from __future__ import annotations

import hashlib
import math
import os
import struct
import zlib
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from autoedit import disk
from autoedit.engine import icc
from autoedit.paths import APP_ROOT

DIR = os.path.join(APP_ROOT, "presets", "profiles")
_CODE = {c: i for i, c in enumerate("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-:+=^!/*?`'|()[]{}@%$#")}
# mã không gian màu ghi trong bảng -> (toạ độ xy của đỏ / lục / lam, điểm trắng), và mã đường cong -> gamma (0 = sRGB)
_SPACE = {0: (icc.SPACES["srgb"][1], icc.D65), 1: (icc.SPACES["adobe"][1], icc.D65),
          2: (((.7347, .2653), (.1596, .8404), (.0366, .0001)), icc.D50), 3: (icc.SPACES["p3"][1], icc.D65),
          4: (((.708, .292), (.170, .797), (.131, .046)), icc.D65)}
_GAMMA = {0: 1.0, 1: 0, 2: 1.8, 3: 2.2, 4: 2.4}


@dataclass
class Lut:
    table: np.ndarray          # uint16 [r][g][b][3]
    lo: float = 0.0            # độ mạnh ở Amount 0 / 200 (Amount 100 luôn là 1)
    hi: float = 2.0
    name: str = ""


def _matrix(code):
    xy, white = _SPACE[code]
    m = np.array([[x / y, 1, (1 - x - y) / y] for x, y in xy]).T
    m = m * np.linalg.solve(m, white)
    if white is icc.D50:
        B = icc.BRADFORD
        m = np.linalg.solve(B, np.diag(B @ icc.D65 / (B @ icc.D50)) @ B) @ m
    return m


def _to_srgb(T, prim, gam):
    """Bảng T đo ở không gian (prim, gam) -> bảng 33 nấc tương đương ở sRGB."""
    g = np.linspace(0, 1, 33, dtype=np.float32)
    x = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(33, -1, 3)
    m, k = np.linalg.solve(_matrix(prim), _matrix(0)), _GAMMA[gam]
    enc = (lambda v: icc.core.linear_to_srgb(v)) if not k else (lambda v: v ** (1 / k))
    dec = (lambda v: icc.core.srgb_to_linear(v)) if not k else (lambda v: v ** k)
    y = sample(T, enc(np.clip(icc.core.srgb_to_linear(x) @ m.T, 0, 1)).astype(np.float32))
    y = icc.core.linear_to_srgb(np.clip(dec(np.clip(y, 0, 1)) @ np.linalg.inv(m).T, 0, 1))
    return y.reshape(33, 33, 33, 3).astype(np.float32)


def decode(text, name=""):
    """Chữ mã 85 ký tự -> zlib -> bảng lệch so với bảng đồng nhất. Hỏng hoặc lạ thì None."""
    try:
        v = np.array([_CODE[c] for c in text], np.uint64)
        v = np.append(v, np.zeros(-len(v) % 5, np.uint64)).reshape(-1, 5) @ np.array([85 ** k for k in range(5)], np.uint64)
        raw = v.astype("<u4").tobytes()
        size = struct.unpack_from("<I", raw)[0]
        b = zlib.decompressobj().decompress(raw[4:], 1 << 20)
        kind, _ver, dims, n = struct.unpack_from("<4I", b)
        if len(b) < size or kind != 1 or not (dims == 3 and 2 <= n <= 32 or dims == 1 and 2 <= n <= 4096):
            return None
        cnt = 3 * n ** dims
        prim, gam, _gamut, lo, hi = struct.unpack_from("<3I2d", b, 16 + 2 * cnt)
        a = np.frombuffer(b, "<u2", cnt, 16).reshape((n,) * dims + (3,))
        g = ((np.arange(n) * 65535 + (n >> 1)) // (n - 1)).astype(np.uint16)
        same = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1) if dims == 3 else np.repeat(g[:, None], 3, 1)
        T = (a + same).astype(np.float32) / 65535          # uint16 tự quay vòng đúng như cách bảng được ghi
        if dims == 1:                                      # ba đường cong riêng cho R, G, B
            q = np.linspace(0, 1, 33)
            T = np.stack(np.meshgrid(*(np.interp(q, np.linspace(0, 1, n), T[:, i]) for i in range(3)), indexing="ij"),
                         -1).astype(np.float32)
        if prim or gam != 1:
            T = _to_srgb(T, prim, gam)
        if not (math.isfinite(lo) and math.isfinite(hi)):
            lo, hi = 0.0, 2.0
    except (KeyError, ValueError, struct.error, zlib.error):
        return None
    return Lut((T * 65535 + .5).astype(np.uint16), min(1.0, max(0.0, lo)), min(2.0, max(1.0, hi)), name)


# ------------------------------------------------------------------ lưu / nạp
def key(lut):
    return "lut:" + hashlib.sha1(lut.table.tobytes() + lut.name.encode()).hexdigest()[:16]


def _path(k):
    return os.path.join(DIR, k[4:] + ".npz")


def save(lut):
    k = key(lut)
    if not os.path.exists(_path(k)):
        os.makedirs(DIR, exist_ok=True)
        with open(_path(k) + ".tmp", "wb") as f:
            np.savez_compressed(f, table=lut.table, amount=[lut.lo, lut.hi], name=lut.name)
        disk.replace(_path(k) + ".tmp", _path(k))
    return k


@lru_cache(maxsize=512)
def _name(path, _mtime):
    with np.load(path) as z:
        return str(z["name"])


def names():
    out = {}
    if os.path.isdir(DIR):
        for f in os.listdir(DIR):
            if f.endswith(".npz"):
                p = os.path.join(DIR, f)
                try:
                    out["lut:" + f[:-4]] = _name(p, os.path.getmtime(p))
                except (OSError, ValueError, KeyError):
                    pass
    return dict(sorted(out.items(), key=lambda t: t[1].lower()))


@lru_cache(maxsize=6)
def _load(path, _mtime):
    with np.load(path) as z:
        T, (lo, hi) = z["table"].astype(np.float32) / 65535, z["amount"]
    return texture(T), float(lo), float(hi)


def look(rgb, k, amt):
    """Áp bảng k lên ảnh; amt 0..2 (Amount 0..200%). Mất file bảng thì giữ nguyên ảnh."""
    try:
        tex, lo, hi = _load(_path(k), os.path.getmtime(_path(k)))
    except (OSError, ValueError, KeyError):
        return rgb
    x = np.clip(rgb, 0, 1)
    s = lo + (1 - lo) * amt if amt <= 1 else 1 + (hi - 1) * (amt - 1)
    y = lookup(tex, x)
    return y if s == 1 else np.clip(x + (y - x) * s, 0, 1)


# ------------------------------------------------------------------ nội suy
def texture(T):
    """Bảng [r][g][b] -> ảnh (b·n + g, r) cho cv2.remap. Bảng thưa được chia mịn vì remap chỉ có 32 nấc giữa hai điểm."""
    n = len(T)
    k = max(1, math.ceil(28 / (n - 1)))
    if k > 1:
        q = np.arange(k * (n - 1) + 1) / k
        i = np.minimum(q.astype(int), n - 2)
        for ax in range(3):
            f = (q - i).reshape([-1 if a == ax else 1 for a in range(4)])
            T = np.take(T, i, ax) * (1 - f) + np.take(T, i + 1, ax) * f
        n = len(q)
    return np.ascontiguousarray(T.transpose(2, 1, 0, 3).reshape(n * n, n, 3), np.float32)


def lookup(tex, x):
    """Nội suy bảng (dạng texture()) cho ảnh float 0..1."""
    n, out = tex.shape[1], np.empty(x.shape, np.float32)
    h, w = x.shape[:2]
    step = max(1, min(h, 200_000 // max(1, w)))            # từng dải nhỏ, dùng lại vùng nhớ: nhanh hơn nhiều lần
    pool, bufs = {}, None
    for y in range(0, h, step):
        s = x[y:y + step]
        if len(s) not in pool:
            pool[len(s)] = [np.empty((len(s), w), np.float32) for _ in range(5)] + [np.empty((len(s), w, 3), np.float32) for _ in range(3)]
        r, g, b, i, row, q, hi, f3 = bufs = pool[len(s)]
        np.multiply(s, np.float32(n - 1), out=q)
        cv2.split(q, bufs[:3])
        np.floor(b, out=i)
        np.minimum(i, n - 2, out=i)
        np.subtract(b, i, out=b)                           # phần lẻ giữa hai lớp theo B
        cv2.scaleAdd(i, float(n), g, row)
        lo = out[y:y + step]
        cv2.remap(tex, r, row, cv2.INTER_LINEAR, lo, cv2.BORDER_REPLICATE)
        np.add(row, n, out=row)
        cv2.remap(tex, r, row, cv2.INTER_LINEAR, hi, cv2.BORDER_REPLICATE)
        cv2.merge((b, b, b), f3)
        np.subtract(hi, lo, out=hi)
        np.multiply(hi, f3, out=hi)
        np.add(lo, hi, out=lo)
    return out


def sample(T, x):
    return lookup(texture(T), x)
