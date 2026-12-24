"""Masking: chỉnh màu và ánh sáng riêng cho từng vùng của ảnh, chạy sau phần chỉnh màu chung và trước crop.

Một mask = nhiều thành phần (parts) cộng / trừ / giao với nhau + các thanh chỉnh (adj) + mức độ (amount):
    {"name", "on", "invert", "amount", "parts": [{"type", "mode": add | sub | intersect, "invert", ...}], "adj": {...}}
Loại thành phần: linear, radial, brush (vẽ tay); color_range, lum_range (theo điểm ảnh); subject, background, sky (AI tìm,
engine/automask.py). Toạ độ chuẩn hoá 0..1 trên ảnh sau Lens + Transform, trước crop.

Loại AI không lưu hình dạng mà chỉ lưu tên loại, nên copy / sync sang ảnh khác thì ảnh đó tự được nhận diện lại."""
from __future__ import annotations

import math

import cv2
import numpy as np

from autoedit.engine import develop as dv, grade, native
from autoedit.engine.automask import KINDS as AI_KINDS

GEOMETRY_SIDE = 1200           # mask hình học rất trơn: tính ở cỡ này rồi phóng lên


# ------------------------------------------------------------------ hình dạng
def _brush(part, h, w):
    s = min(1.0, 1024 / max(h, w))
    sh, sw = max(1, int(h * s)), max(1, int(w * s))
    m = np.zeros((sh, sw), np.float32)
    L = max(sh, sw)
    for st in part.get("strokes", []):
        pts = st.get("pts") or []
        if not pts:
            continue
        rad = max(1, int(st.get("size", 0.03) * L))
        layer = np.zeros_like(m)
        P = [(int(x * sw), int(y * sh)) for x, y in pts]
        for i, p in enumerate(P):
            cv2.circle(layer, p, rad, 1.0, -1, cv2.LINE_AA)
            if i:
                cv2.line(layer, P[i - 1], p, 1.0, 2 * rad, cv2.LINE_AA)
        fe = st.get("feather", 50) / 100.0
        if fe > 0:
            layer = cv2.GaussianBlur(layer, (0, 0), max(0.5, rad * fe * 0.6))
        flow = st.get("flow", 100) / 100.0 * st.get("density", 100) / 100.0
        if st.get("erase"):
            m = m * (1 - layer * flow)
        else:
            m = m + (1 - m) * layer * flow
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)


def _linear(part, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x0, y0, x1, y1 = part["x0"] * w, part["y0"] * h, part["x1"] * w, part["y1"] * h
    dx, dy = x1 - x0, y1 - y0
    along = ((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy + 1e-6)
    return 1 - dv.smoothstep(0.0, 1.0, along)


def _radial(part, h, w):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = part["cx"] * w, part["cy"] * h
    rx, ry = max(part["rx"] * w, 1), max(part["ry"] * h, 1)
    an = math.radians(part.get("angle", 0))
    u = (xx - cx) * math.cos(an) + (yy - cy) * math.sin(an)
    v = -(xx - cx) * math.sin(an) + (yy - cy) * math.cos(an)
    feather = max(part.get("feather", 50) / 100.0, 0.01)
    return 1 - dv.smoothstep(1 - feather, 1.0, np.sqrt((u / rx) ** 2 + (v / ry) ** 2))


def _lum_range(part, rgb):
    Y = rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
    lo, hi = part.get("lo", 0) / 100.0, part.get("hi", 100) / 100.0
    soft = max(part.get("smooth", 50) / 100.0 * 0.25, 0.005)
    return dv.smoothstep(lo - soft, lo, Y) * (1 - dv.smoothstep(hi, hi + soft, Y))


def _color_range(part, rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    d = np.hypot(lab[..., 1] - part.get("a", 0), lab[..., 2] - part.get("b", 0))
    tol = 6 + part.get("tol", 50) / 100.0 * 40
    return 1 - dv.smoothstep(tol * 0.6, tol, d)


_SHAPES = {"linear": _linear, "radial": _radial, "brush": _brush}
_RANGES = {"lum_range": _lum_range, "color_range": _color_range}


def _part(part, rgb, regions):
    """Một thành phần -> (h, w) float 0..1. regions: automask.Regions của ảnh (chỉ cần khi có thành phần AI)."""
    h, w = rgb.shape[:2]
    kind = part.get("type")
    if kind in AI_KINDS:
        return regions.map(part, (h, w))
    if kind in _RANGES:
        return _RANGES[kind](part, rgb)
    if kind not in _SHAPES:
        return np.zeros((h, w), np.float32)
    f = GEOMETRY_SIDE / max(h, w)
    if f < 1 and kind != "brush":                       # cọ tự thu nhỏ bên trong
        small = _SHAPES[kind](part, max(1, round(h * f)), max(1, round(w * f)))
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    return _SHAPES[kind](part, h, w)


def ready(mask, regions):
    """Các vùng AI của mask đã được nhận diện xong chưa (mask thường: luôn xong)."""
    return all(p.get("type") not in AI_KINDS or regions is not None and regions.ready(p["type"]) for p in mask.get("parts", []))


def _numbers(part, h, w):
    """Thông số của một thành phần cho Rust (native.mask) -> (loại, các số), None = không có công thức (cọ, vùng AI)."""
    kind, g = part.get("type"), part.get
    if kind == "linear":
        x0, y0 = part["x0"] * w, part["y0"] * h
        dx, dy = part["x1"] * w - x0, part["y1"] * h - y0
        return native.LINEAR, (x0, y0, dx, dy, 1 / (dx * dx + dy * dy + 1e-6))
    if kind == "radial":
        an, soft = math.radians(g("angle", 0)), max(g("feather", 50) / 100.0, 0.01)
        return native.RADIAL, (part["cx"] * w, part["cy"] * h, math.cos(an), math.sin(an), 1 / max(part["rx"] * w, 1),
                               1 / max(part["ry"] * h, 1), 1 - soft, 1 / soft)
    if kind == "lum_range":
        return native.LUM, (g("lo", 0) / 100.0, g("hi", 100) / 100.0, max(g("smooth", 50) / 100.0 * 0.25, 0.005))
    if kind == "color_range":
        tol = 6 + g("tol", 50) / 100.0 * 40
        return native.COLOUR, (g("a", 0), g("b", 0), tol * 0.6, 1 / (tol * 0.4))
    return None


def _raster_fast(mask, rgb, regions):
    """raster() bằng Rust: mỗi thành phần tính và gộp luôn trong một lượt."""
    h, w = rgb.shape[:2]
    out, parts = np.empty((h, w), np.float32), mask.get("parts", [])
    if not parts:
        out[:] = bool(mask.get("invert"))
        return out
    for i, part in enumerate(parts):
        mode, inv = part.get("mode", "add"), bool(part.get("invert"))
        known = _numbers(part, h, w)
        kind, args = known or (native.GIVEN, ())
        src = rgb if known else np.ascontiguousarray(_part(part, rgb, regions), np.float32)
        native.mask(out, kind, args, src, mode if i else None, inv != (not i and mode == "sub"))
    if mask.get("invert"):
        native.mask(out, native.GIVEN, (), out, None, True)
    return out


def raster(mask, rgb, regions=None):
    """Mask -> (h, w) float 0..1. rgb: ảnh sau chỉnh màu, để chọn theo dải màu / dải sáng. Vùng AI chưa có thì trả mask rỗng."""
    h, w = rgb.shape[:2]
    if not ready(mask, regions):
        return np.zeros((h, w), np.float32)
    if native.LIB is not None and grade.usable(rgb):
        return _raster_fast(mask, rgb, regions)
    m = None
    for part in mask.get("parts", []):
        c = _part(part, rgb, regions).astype(np.float32)
        if part.get("invert"):
            c = 1 - c
        mode = part.get("mode", "add")
        if m is None:
            m = c if mode != "sub" else 1 - c
        elif mode == "sub":
            m = m * (1 - c)
        elif mode == "intersect":
            m = m * c
        else:
            m = np.maximum(m, c)
    if m is None:
        m = np.zeros((h, w), np.float32)
    if mask.get("invert"):
        m = 1 - m
    return np.clip(m, 0, 1)


# ------------------------------------------------------------------ chỉnh trong vùng
def local_adjust(rgb, adj, amount=1.0, nr_scale=1.0, view=None):
    """Ảnh sau khi áp các thanh chỉnh cục bộ (toàn ảnh); trộn bằng mask ở ngoài."""
    a = {k: float(v) * amount for k, v in (adj or {}).items() if v}
    if not a:
        return rgb
    g = {k: a[k] for k in ("temp", "tint", "exposure", "contrast", "highlights", "shadows", "whites", "blacks",
                           "texture", "clarity", "dehaze", "saturation") if k in a}
    out = dv.apply_global(rgb, g, nr_scale, view) if g else rgb.copy()
    hue, ch, cs = a.get("hue", 0), (adj or {}).get("color_h", 0), a.get("color_s", 0)
    if hue or cs:
        lab = cv2.cvtColor(np.clip(out, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
        if hue:
            t = math.radians(hue / 180.0 * 60)
            A, B = lab[..., 1].copy(), lab[..., 2].copy()
            lab[..., 1] = A * math.cos(t) - B * math.sin(t)
            lab[..., 2] = A * math.sin(t) + B * math.cos(t)
        if cs:
            r = math.radians(ch)
            lab[..., 1] += cs / 100.0 * 25 * math.cos(r)
            lab[..., 2] += cs / 100.0 * 25 * math.sin(r)
        out = np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)
    sharp, noise = a.get("sharpness", 0), a.get("noise", 0)
    if sharp > 0:
        out = np.clip(out + sharp / 100.0 * 1.2 * (out - cv2.GaussianBlur(out, (0, 0), max(0.6, 1.0 * nr_scale))), 0, 1)
    elif sharp < 0:
        out = cv2.GaussianBlur(out, (0, 0), max(0.5, -sharp / 100.0 * 4 * max(nr_scale, 0.2)))
    if noise > 0:
        out = cv2.bilateralFilter(out.astype(np.float32), 0, noise / 100.0 * 0.12, max(1.0, 3 * nr_scale))
    return out


LIFT = "light"                 # mask["auto"]: mask nâng người do AI Auto Tone tới bản 1.11.0 tạo; nay không tạo nữa, ảnh cũ vẫn dựng đúng


def first(masks):
    """Tách danh sách mask: (mask phải áp trước Auto trắng da, các mask còn lại). Mask nâng người đi trước để Auto trắng da đo trên mặt
    đã đủ sáng, không thì da bị nâng hai lần."""
    masks = active(masks)
    return [m for m in masks if m.get("auto") == LIFT], [m for m in masks if m.get("auto") != LIFT]


def active(masks):
    return [mk for mk in masks or () if mk.get("on", True) and mk.get("adj")]


def apply(rgb, masks, nr_scale=1.0, view=None, own=False, regions=None):
    """Áp các mask lên ảnh. view (region.View): rgb chỉ là một phần ảnh, mask lấy từ ảnh nhỏ. own: được ghi đè lên rgb."""
    masks = active(masks)
    if not masks:
        return rgb
    base = rgb
    own = own and len(masks) == 1 and rgb.dtype == np.float32 and rgb.flags.writeable      # nhiều mask: mask sau còn đọc ảnh gốc
    for mk in masks:
        m = view.mask(mk, base.shape) if view else raster(mk, base, regions)
        if float(m.max()) <= 1e-4:
            continue
        h, w = m.shape
        ys, xs = np.nonzero(m[::4, ::4] > 1e-3)
        if not len(ys):
            continue
        y0, y1, x0, x1 = ys.min() * 4, ys.max() * 4 + 4, xs.min() * 4, xs.max() * 4 + 4
        pad = int((view.long if view else max(h, w)) * 0.04)          # lề cho clarity / dehaze (dùng làm mờ diện rộng)
        y0, y1, x0, x1 = max(0, y0 - pad), min(h, y1 + pad), max(0, x0 - pad), min(w, x1 + pad)
        if (y1 - y0) * (x1 - x0) > 0.75 * h * w:
            y0, y1, x0, x1 = 0, h, 0, w
        sub = rgb[y0:y1, x0:x1]
        adj = local_adjust(sub, mk.get("adj"), mk.get("amount", 100) / 100.0, nr_scale, view)
        rgb = rgb.copy() if rgb is base and not own else rgb
        if native.mask_mix(rgb[y0:y1, x0:x1], adj, m[y0:y1, x0:x1]):
            continue
        for a, b in dv.bands(y1 - y0, x1 - x0):
            x = sub[a:b]
            rgb[y0 + a:y0 + b, x0:x1] = x + (adj[a:b] - x) * m[y0 + a:y0 + b, x0:x1, None]
    if rgb is base and not own:
        return np.clip(rgb, 0, 1).astype(np.float32)
    return np.clip(rgb, 0, 1, out=rgb)
