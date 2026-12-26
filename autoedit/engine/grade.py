"""Các bước chỉnh màu theo từng điểm ảnh của Develop, tính bằng Rust (native/src/dev.rs) trên mọi nhân của CPU.

develop.py gọi vào đây khi có thư viện, không có thì tự tính bằng numpy. Rust đổi màu Lab đúng công thức; OpenCV (bản numpy
dùng) tra bảng gần đúng, nên hai bản lệch nhau trung bình 0,2 đến 0,4 / 255."""
from __future__ import annotations

import ctypes as C
import math

import numpy as np

from autoedit.engine import native

_F, _I = C.c_float, C.c_int32


class Params(C.Structure):
    """Khớp với struct Params trong native/src/dev.rs."""
    _fields_ = [("m", _F * 9), ("plain", _I)] + [(k, _F) for k in ("dehaze", "air", "pull", "look_c", "look_s", "look_w", "look_g", "look_p")] + [
        ("look", _I)] + [(k, _F) for k in ("contrast", "highlights", "shadows", "whites", "blacks", "vib", "sat", "tint")] + [
        ("cg", _F * 12), ("cg_mid", _F), ("cg_pow", _F), ("grade", _I), ("bw", _I), ("mix", _I), ("curves", C.c_void_p), ("table", C.c_void_p), ("lut", C.c_void_p), ("lut_k", _F)]


LIGHT, COLOUR, COLOUR_LAB, ALL, ALL_LAB = range(5)               # việc của run()
SPLIT, LEVELS, TEXTURE, CLARITY, LIGHTNESS = range(5)            # việc của lum()


def ready():
    return native.LIB is not None and native.LIB.ces_params_size() == C.sizeof(Params)


def _at(a):
    return (None, 0) if a is None else (a.ctypes.data, a.strides[0])


def usable(a):
    """Rust đọc thẳng được mảng này không (float32, ba kênh liền nhau)."""
    return a.dtype == np.float32 and a.ndim == 3 and a.shape[2] == 3 and a.strides[1:] == (12, 4) and a.strides[0] > 0


def run(job, src, dst, p, dark=None, lum=None):
    native.LIB.ces_dev(*_at(src), *_at(dst), *_at(dark), *_at(lum), src.shape[1], src.shape[0], C.byref(p), job)
    return dst


def darkest(src, p):
    """Kênh tối nhất của ảnh tuyến tính sau WB, Exposure (Dehaze)."""
    out = np.empty(src.shape[:2], np.float32)
    native.LIB.ces_dev_dark(*_at(src), *_at(out), src.shape[1], src.shape[0], C.byref(p))
    return out


def lum(job, L, p=None, src=None, soft=None, k=0.0):
    """Một bước trên kênh sáng L (ghi đè)."""
    native.LIB.ces_dev_lum(*_at(src), *_at(L), *_at(soft), L.shape[1], L.shape[0], C.byref(p or Params()), job, k)
    return L


def crisp(rgb, L, soft, edge, amount, lim, gain, thr):
    native.LIB.ces_dev_crisp(*_at(rgb), *_at(L), *_at(soft), *_at(edge), L.shape[1], L.shape[0], amount, lim, gain, thr)


def vignette(rgb, nx, ny, pw, start, end, amount, keep, style):
    native.LIB.ces_dev_vignette(*_at(rgb), nx.ctypes.data, ny.ctypes.data, rgb.shape[1], rgb.shape[0], pw, start, end, amount, keep, style)


def params(s, pull=0.0):
    """Đổi thiết lập Develop thành số cho Rust. pull: mức gom vùng sáng của ảnh RAW."""
    from autoedit.engine import develop as dv
    get = dv.get
    g = lambda k: get(s, k) / 100.0                              # noqa: E731
    p, calm = Params(), dv.calibration_matrix(s)
    m = np.eye(3) if calm is None else np.asarray(calm, float)
    p.m[:] = (m * (dv.wb_gains(get(s, "temp"), get(s, "tint")) * 2.0 ** get(s, "exposure"))[:, None]).ravel().tolist()
    p.dehaze, p.air, p.pull = g("dehaze"), 1.0, pull
    p.plain = not (get(s, "temp") or get(s, "tint") or get(s, "exposure") or p.dehaze or calm is not None or pull)
    look, amt = dv.LOOKS.get(get(s, "profile")), g("profile_amount")
    if look and amt:
        p.look = 1
        p.look_c, p.look_s, p.look_w, p.look_g = (v * amt for v in look)
        p.look_p = .12 * amt if get(s, "profile") == "portrait" else 0
    p.contrast, p.highlights, p.shadows, p.whites, p.blacks = (g(k) for k in ("contrast", "highlights", "shadows", "whites", "blacks"))
    p.vib, p.sat, p.bw = g("vibrance"), g("saturation"), bool(get(s, "bw")) or get(s, "profile") == "mono"
    p.tint = 0 if p.bw else g("cal_shadow_tint")
    p.grade, p.cg_mid, p.cg_pow = any(get(s, k) for k in dv.GRADE), g("cg_balance") * .3, 1 + (50 - get(s, "cg_blend")) / 50.0
    for i, k in enumerate(("shadow", "mid", "high", "global")):
        a, sat = math.radians(get(s, f"cg_{k}_h")), g(f"cg_{k}_s") * 30
        p.cg[i * 3:i * 3 + 3] = [sat * math.cos(a), sat * math.sin(a), g(f"cg_{k}_l") * 20]
    p.keep = []                                                  # giữ các bảng sống cùng p
    luts = dv.curve_luts(s)
    if luts:
        p.keep.append(np.ascontiguousarray(np.stack(luts), np.float32))
        p.curves = p.keep[-1].ctypes.data
    table, deg = np.zeros((4, 362), np.float32), np.minimum(np.arange(362), 360)
    for i, (k, scale) in enumerate((("hue", .3), ("sat", .01), ("lum", .22), ("bw", .3))):
        v = [get(s, f"{k}_{c}") * scale for c in dv.COLORS8]
        if any(v) and (k != "bw" or p.bw):
            p.mix |= 1 << i
            table[i] = np.interp(deg, dv.HUE_CENTERS + [360], v + v[:1])
    if p.mix:
        p.keep.append(table)
        p.table = table.ctypes.data
    return p
