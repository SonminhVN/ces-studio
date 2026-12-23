"""Tài liệu nhiều lớp của module Edit (kiểu Photoshop) — không phụ thuộc Qt để dùng được khi xuất ảnh.

* Layer: pixel / chữ / hình / màu đặc / ảnh chính (photo, ảnh đã chỉnh ở Develop) / lớp chỉnh màu / nhóm.
  Mỗi lớp giữ ảnh nguồn RGBA + ma trận affine (di chuyển, co giãn, xoay không phá huỷ chất lượng),
  mask pixel (toạ độ tài liệu), opacity, fill, chế độ hoà trộn, clipping mask, hiệu ứng (layer style).
* Dựng ảnh: tổ hợp alpha premultiplied float32, 27 chế độ hoà trộn theo công thức W3C/Photoshop, nhóm
  pass-through / cô lập, clipping group, mask, hiệu ứng Drop Shadow / Outer Glow / Stroke / Inner Shadow /
  Inner Glow / Color - Gradient - Pattern Overlay / Bevel & Emboss / Satin.
* Lưu/mở file .apd (zip: doc.json + PNG từng lớp), nhập cây layer từ PSD, xuất PSD nhiều lớp, áp tài liệu lên
  ảnh xuất (pipeline gọi apply_file).
"""
from __future__ import annotations

import json
import math
import os
import weakref
import zipfile
from itertools import count

import cv2
import numpy as np

from autoedit import disk
from autoedit.design import filters as flt
from autoedit.design import psd as psdlib
from autoedit.design import psd_adjust
from autoedit.engine import native

BLENDS = ["normal", "dissolve", None, "darken", "multiply", "color_burn", "linear_burn", "darker_color", None,
          "lighten", "screen", "color_dodge", "linear_dodge", "lighter_color", None, "overlay", "soft_light",
          "hard_light", "vivid_light", "linear_light", "pin_light", "hard_mix", None, "difference", "exclusion",
          "subtract", "divide", None, "hue", "saturation", "color", "luminosity"]
BLEND_LABELS = {
    "pass": "Pass Through", "normal": "Normal", "dissolve": "Dissolve", "darken": "Darken", "multiply": "Multiply",
    "color_burn": "Color Burn", "linear_burn": "Linear Burn", "darker_color": "Darker Color", "lighten": "Lighten",
    "screen": "Screen", "color_dodge": "Color Dodge", "linear_dodge": "Linear Dodge (Add)",
    "lighter_color": "Lighter Color", "overlay": "Overlay", "soft_light": "Soft Light", "hard_light": "Hard Light",
    "vivid_light": "Vivid Light", "linear_light": "Linear Light", "pin_light": "Pin Light", "hard_mix": "Hard Mix",
    "difference": "Difference", "exclusion": "Exclusion", "subtract": "Subtract", "divide": "Divide", "hue": "Hue",
    "saturation": "Saturation", "color": "Color", "luminosity": "Luminosity"}
EFFECT_LABELS = {"drop_shadow": "Drop Shadow", "outer_glow": "Outer Glow", "stroke": "Stroke",
                 "inner_shadow": "Inner Shadow", "inner_glow": "Inner Glow", "color_overlay": "Color Overlay",
                 "gradient_overlay": "Gradient Overlay", "bevel": "Bevel & Emboss", "satin": "Satin",
                 "pattern_overlay": "Pattern Overlay"}
EFFECT_DEFAULTS = {
    "drop_shadow": {"blend": "multiply", "color": (0, 0, 0), "opacity": 0.75, "angle": 120, "distance": 8,
                    "spread": 0, "size": 10},
    "outer_glow": {"blend": "screen", "color": (255, 255, 190), "opacity": 0.75, "spread": 0, "size": 10},
    "stroke": {"blend": "normal", "color": (0, 0, 0), "opacity": 1.0, "size": 3, "position": "outside"},
    "inner_shadow": {"blend": "multiply", "color": (0, 0, 0), "opacity": 0.75, "angle": 120, "distance": 5,
                     "spread": 0, "size": 5},
    "inner_glow": {"blend": "screen", "color": (255, 255, 190), "opacity": 0.75, "spread": 0, "size": 5},
    "color_overlay": {"blend": "normal", "color": (255, 0, 0), "opacity": 1.0},
    "gradient_overlay": {"blend": "normal", "opacity": 1.0, "angle": 90, "style": "Lnr ", "reverse": False,
                         "scale": 1.0, "stops": [(0, (0, 0, 0)), (1, (255, 255, 255))], "alphas": [(0, 1.0), (1, 1.0)]},
    "bevel": {"blend": "normal", "opacity": 1.0, "style": "inner", "depth": 100, "size": 7, "soften": 0, "up": True,
              "angle": 120, "altitude": 30, "hi_blend": "screen", "hi_color": (255, 255, 255), "hi_opacity": 0.75,
              "sh_blend": "multiply", "sh_color": (0, 0, 0), "sh_opacity": 0.75},
    "satin": {"blend": "multiply", "color": (0, 0, 0), "opacity": 0.5, "angle": 19, "distance": 11, "size": 14,
              "invert": True},
    "pattern_overlay": {"blend": "normal", "opacity": 1.0, "pattern": "Kẻ chéo", "scale": 100},
}
_uid = count(1)


# ====================================================================== mô hình
class Layer:
    FIELDS = ("name", "kind", "visible", "opacity", "fill", "blend", "clip", "locked", "M", "effects", "text",
              "shape", "fill_color", "gradient", "open", "box", "note", "auto", "color_adj", "blend_if", "channels",
              "label", "adjust", "lock_alpha")

    def __init__(self, name="Layer", kind="pixel", src=None, M=None, **kw):
        self.id = next(_uid)
        self.name = name
        self.kind = kind                # pixel | text | shape | fill | photo | group | adjust
        self.src = src                  # RGBA uint8 (ảnh nguồn của lớp)
        self.M = list(M) if M is not None else [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]  # src px -> doc px (2x3)
        self.visible = True
        self.opacity = 1.0
        self.fill = 1.0
        self.blend = "pass" if kind == "group" else "normal"
        self.clip = False
        self.locked = False
        self.mask = None                # {"img": uint8 (h, w), "x", "y", "default": 0/255, "enabled": bool}
        self.effects = []
        self.text = None                # thông số chữ (lớp chữ)
        self.shape = None               # thông số hình (lớp hình)
        self.fill_color = None          # lớp màu đặc
        self.gradient = None            # lớp gradient fill
        self.children = [] if kind == "group" else None
        self.open = True
        self.box = None                 # lớp ảnh chính: khung cắt (x, y, w, h) trong toạ độ tài liệu
        self.note = ""
        self.auto = None                # "subject": lớp ảnh tách người, mask tự tính lại theo từng ảnh
        self.color_adj = None           # chỉnh màu riêng của lớp (không phá huỷ): {"brightness", "contrast", ...}
        self.blend_if = None            # Blend If (xám): {"this": [đen0, đen1, trắng0, trắng1], "under": [...]}, 0..255
        self.channels = None            # kênh hoà trộn [R, G, B] (None = cả 3)
        self.label = None               # màu nhãn của lớp trong bảng Layers ("red", "orange", ...)
        self.adjust = None              # lớp chỉnh màu: {"type": key của filters.ADJUSTMENTS, "params": {...}}
        self.lock_alpha = False         # khoá trong suốt: vẽ không làm đổi alpha của lớp
        self.version = 0
        for k, v in kw.items():
            setattr(self, k, v)

    # --- tiện ích
    def touch(self):
        self.version += 1

    def clone(self, new_id=False):
        c = Layer.__new__(Layer)
        c.__dict__.update(self.__dict__)
        c.M = list(self.M)
        c.effects = [dict(e) for e in self.effects]
        c.mask = dict(self.mask) if self.mask else None
        c.text = dict(self.text) if self.text else None
        c.shape = dict(self.shape) if self.shape else None
        c.box = list(self.box) if self.box else None
        c.adjust = {**self.adjust, "params": dict(self.adjust.get("params") or {})} if self.adjust else None
        if self.children is not None:
            c.children = [ch.clone(new_id) for ch in self.children]
        if new_id:
            c.id = next(_uid)
        return c

    @property
    def is_group(self):
        return self.kind == "group"

    def src_size(self, photo_size=None):
        if self.kind == "photo":
            return photo_size or (0, 0)
        if self.src is None:
            return (0, 0)
        return (self.src.shape[1], self.src.shape[0])

    def bounds(self, doc):
        """Khung bao (x0, y0, x1, y1) trong toạ độ tài liệu."""
        if self.is_group:
            bb = [c.bounds(doc) for c in self.children if c.visible]
            bb = [b for b in bb if b]
            if not bb:
                return None
            return (min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb))
        if self.kind in ("fill", "adjust"):
            if self.mask is not None and self.mask.get("enabled", True) and self.mask.get("default", 0) == 0:
                m = self.mask
                return (m["x"], m["y"], m["x"] + m["img"].shape[1], m["y"] + m["img"].shape[0])
            return (0, 0, doc.w, doc.h)
        w, h = self.src_size(doc.photo_size)
        if not w or not h:
            return None
        pts = corners(self.M, w, h)
        return (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))


def corners(M, w, h):
    A = np.array([[M[0], M[1], M[2]], [M[3], M[4], M[5]]], np.float64)
    P = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]], np.float64)
    return P @ A.T


def mat_mul(A, B):
    """Ghép 2 affine 2x3 (dạng list 6 số): A sau B."""
    a = np.array([A[0:3], A[3:6], [0, 0, 1]], np.float64)
    b = np.array([B[0:3], B[3:6], [0, 0, 1]], np.float64)
    r = a @ b
    return [float(v) for v in (*r[0], *r[1])]


def mat_inv(A):
    a = np.array([A[0:3], A[3:6], [0, 0, 1]], np.float64)
    r = np.linalg.inv(a)
    return [float(v) for v in (*r[0], *r[1])]


def mat_scale_about(sx, sy, cx, cy, angle=0.0):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [sx * c, -sy * s, cx - sx * c * cx + sy * s * cy, sx * s, sy * c, cy - sx * s * cx - sy * c * cy]


class Document:
    def __init__(self, w, h, photo_size=None):
        self.w, self.h = int(w), int(h)
        self.photo_size = tuple(photo_size) if photo_size else None   # cỡ ảnh chính (đã crop) ở độ phân giải gốc
        self.layers = []               # trên -> dưới
        self.bg = (255, 255, 255)      # nền khi xuất JPG (chỗ trong suốt)
        self.source = ""               # file PSD mẫu gốc (nếu có)
        self.guides = []               # đường dẫn hướng: [("v" hoặc "h", vị trí px)]
        self.alphas = {}               # vùng chọn đã lưu: tên -> uint8 (h, w)

    def clone(self):
        d = Document.__new__(Document)
        d.__dict__.update(self.__dict__)
        d.layers = [L.clone() for L in self.layers]
        d.guides, d.alphas = list(self.guides), dict(self.alphas)
        return d

    def walk(self, layers=None, parent=None):
        """-> (layer, danh sách chứa nó) theo thứ tự trên -> dưới, vào cả nhóm."""
        for L in (self.layers if layers is None else layers):
            yield L, (self.layers if layers is None else layers)
            if L.is_group:
                yield from self.walk(L.children, L)

    def find(self, lid):
        for L, _ in self.walk():
            if L.id == lid:
                return L
        return None

    def container(self, lid):
        for L, lst in self.walk():
            if L.id == lid:
                return lst
        return None

    def photo_layer(self):
        """Lớp ảnh chính: lớp ảnh dưới cùng (các bản tách người / tách vùng chọn luôn nằm trên nó)."""
        found = None
        for L, _ in self.walk():
            if L.kind == "photo" and not is_subject(L):
                found = L
        if found is None:
            for L, _ in self.walk():
                if L.kind == "photo":
                    found = L
        return found


def new_document(photo_w, photo_h):
    d = Document(photo_w, photo_h, (photo_w, photo_h))
    d.layers.append(Layer("Ảnh (Develop)", "photo", locked=False))
    return d


# ====================================================================== hoà trộn
def _lum(c):
    return c[..., 0] * 0.3 + c[..., 1] * 0.59 + c[..., 2] * 0.11


def _clip_color(c):
    L = _lum(c)[..., None]
    n = c.min(-1, keepdims=True)
    x = c.max(-1, keepdims=True)
    c = np.where(n < 0, L + (c - L) * L / np.maximum(L - n, 1e-6), c)
    return np.where(x > 1, L + (c - L) * (1 - L) / np.maximum(x - L, 1e-6), c)


def _set_lum(c, L):
    return _clip_color(c + (L - _lum(c))[..., None])


def _sat(c):
    return c.max(-1) - c.min(-1)


def _set_sat(c, s):
    mx = c.max(-1, keepdims=True)
    mn = c.min(-1, keepdims=True)
    rng = mx - mn
    return np.where(rng > 1e-6, (c - mn) * s[..., None] / np.maximum(rng, 1e-6), 0.0)


def blend_fn(mode, b, s):
    """Màu kết quả B(Cb, Cs) — b, s không premultiply, 0..1."""
    if mode in ("normal", "dissolve", "pass"):
        return s
    if mode == "multiply":
        return b * s
    if mode == "screen":
        return b + s - b * s
    if mode == "overlay":
        return np.where(b <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
    if mode == "darken":
        return np.minimum(b, s)
    if mode == "lighten":
        return np.maximum(b, s)
    if mode == "color_dodge":
        return np.where(b <= 0, 0.0, np.where(s >= 1, 1.0, np.minimum(1.0, b / np.maximum(1 - s, 1e-6))))
    if mode == "color_burn":
        return np.where(b >= 1, 1.0, np.where(s <= 0, 0.0, 1 - np.minimum(1.0, (1 - b) / np.maximum(s, 1e-6))))
    if mode == "hard_light":
        return np.where(s <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
    if mode == "soft_light":     # công thức Photoshop
        return np.where(s <= 0.5, 2 * b * s + b * b * (1 - 2 * s), 2 * b * (1 - s) + np.sqrt(np.maximum(b, 0)) * (2 * s - 1))
    if mode == "difference":
        return np.abs(b - s)
    if mode == "exclusion":
        return b + s - 2 * b * s
    if mode == "linear_dodge":
        return np.minimum(1.0, b + s)
    if mode == "linear_burn":
        return np.maximum(0.0, b + s - 1)
    if mode == "subtract":
        return np.maximum(0.0, b - s)
    if mode == "divide":
        return np.where(s <= 0, np.where(b > 0, 1.0, 0.0), np.minimum(1.0, b / np.maximum(s, 1e-6)))
    if mode == "vivid_light":
        burn = np.where(s <= 0, 0.0, 1 - np.minimum(1.0, (1 - b) / np.maximum(2 * s, 1e-6)))
        dodge = np.where(s >= 1, 1.0, np.minimum(1.0, b / np.maximum(2 * (1 - s), 1e-6)))
        return np.where(s <= 0.5, burn, dodge)
    if mode == "linear_light":
        return np.clip(b + 2 * s - 1, 0, 1)
    if mode == "pin_light":
        return np.where(s <= 0.5, np.minimum(b, 2 * s), np.maximum(b, 2 * s - 1))
    if mode == "hard_mix":
        return np.where(b + s >= 1, 1.0, 0.0)
    if mode in ("darker_color", "lighter_color"):
        lb, ls = _lum(b)[..., None], _lum(s)[..., None]
        return np.where((ls < lb) if mode == "darker_color" else (ls > lb), s, b)
    if mode == "hue":
        return _set_lum(_set_sat(s, _sat(b)), _lum(b))
    if mode == "saturation":
        return _set_lum(_set_sat(b, _sat(s)), _lum(b))
    if mode == "color":
        return _set_lum(s, _lum(b))
    if mode == "luminosity":
        return _set_lum(b, _lum(s))
    return s


def composite(dst, src, x0, y0, mode="normal", opacity=1.0, mask=None):
    """Hoà src (h, w, 4 premultiplied float32) vào dst (H, W, 4 premultiplied) tại (x0, y0).
    mask: (h, w) float 0..1 nhân vào alpha của src."""
    H, W = dst.shape[:2]
    h, w = src.shape[:2]
    ax0, ay0 = max(0, x0), max(0, y0)
    ax1, ay1 = min(W, x0 + w), min(H, y0 + h)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    s = src[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    d = dst[ay0:ay1, ax0:ax1]
    if mode != "dissolve" and native.over(d, s, opacity, None if mask is None else mask[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0], mode):
        return
    k = opacity
    if mask is not None:
        mk = mask[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0][..., None] * k
        s = s * mk
    elif k < 1:
        s = s * k
    sa = s[..., 3:4]
    if mode == "dissolve":
        rnd = np.random.default_rng(7).random(sa.shape, dtype=np.float32)
        keep = (rnd < np.minimum(sa, 1)).astype(np.float32)
        s = np.where(sa > 0, s / np.maximum(sa, 1e-6), 0) * keep
        sa = keep
        mode = "normal"
    if mode in ("normal", "pass"):
        d[...] = s + d * (1 - sa)
        return
    da = d[..., 3:4]
    cs = np.where(sa > 1e-6, s[..., :3] / np.maximum(sa, 1e-6), 0)
    cb = np.where(da > 1e-6, d[..., :3] / np.maximum(da, 1e-6), 0)
    B = np.clip(blend_fn(mode, cb, cs), 0, 1)
    co = s[..., :3] * (1 - da) + d[..., :3] * (1 - sa) + sa * da * B
    d[..., :3] = co
    d[..., 3:4] = sa + da - sa * da


def premul(rgba_u8):
    out = native.premul(rgba_u8)
    if out is not None:
        return out
    a = rgba_u8[..., 3:4].astype(np.float32) / 255.0
    out = np.empty(rgba_u8.shape[:2] + (4,), np.float32)
    out[..., :3] = rgba_u8[..., :3].astype(np.float32) / 255.0 * a
    out[..., 3:4] = a
    return out


def unpremul_u8(p):
    a = p[..., 3:4]
    c = np.where(a > 1e-6, p[..., :3] / np.maximum(a, 1e-6), 0)
    return np.dstack([np.clip(c * 255 + 0.5, 0, 255), np.clip(a * 255 + 0.5, 0, 255)]).astype(np.uint8)


# ====================================================================== đặt lớp lên canvas
_CACHE = {}
_CACHE_MAX = 64
_CACHE_LIMIT = 320 * 1024 * 1024
_CACHE_BYTES = 0
_PM = {}
_PHOTO_PM = None


def _shrink(src_u8, n):
    """premul float của ảnh nguồn, nhỏ đi n lần (trung bình ô n × n; phần ô thò ra ngoài ảnh là trong suốt)."""
    if n == 1:
        return premul(src_u8)
    out = native.shrink(src_u8, n)
    if out is None:
        h, w = src_u8.shape[:2]
        pm = cv2.cvtColor(src_u8, cv2.COLOR_RGBA2mRGBA)
        if h % n or w % n:
            pm = cv2.copyMakeBorder(pm, 0, -h % n, 0, -w % n, cv2.BORDER_CONSTANT)
        out = cv2.resize(pm, (pm.shape[1] // n, pm.shape[0] // n), interpolation=cv2.INTER_AREA).astype(np.float32) * (1 / 255.0)
    return out


def _src_box(A, x0, y0, x1, y1, sw, sh, n=1):
    """Vùng ảnh nguồn (kèm lề 2 px sau khi thu nhỏ n lần, mép trái / trên là bội của n) phủ lên khung đích
    [x0, x1) × [y0, y1) với ma trận A (nguồn -> đích)."""
    I = mat_inv(A)
    c = [(I[0] * x + I[1] * y + I[2], I[3] * x + I[4] * y + I[5]) for x in (x0, x1) for y in (y0, y1)]
    xs, ys = [q[0] for q in c], [q[1] for q in c]
    bx0, by0 = max(0, int(math.floor(min(xs) / n)) - 2) * n, max(0, int(math.floor(min(ys) / n)) - 2) * n
    bx1, by1 = min(sw, (int(math.ceil(max(xs) / n)) + 2) * n), min(sh, (int(math.ceil(max(ys) / n)) + 2) * n)
    return (bx0, by0, bx1, by1) if bx1 > bx0 and by1 > by0 else None


def _place(src_u8, M, scale, W, H, key=None, src_premul=None, off=(0, 0), keep=True):
    """Biến đổi ảnh nguồn lên canvas (W, H) theo M (src -> doc) * scale; canvas bắt đầu tại `off`
    (toạ độ đã nhân scale — dựng riêng vùng đang xem). -> (premultiplied float32 (h, w, 4), x0, y0) hoặc None.
    keep=False: không nhớ kết quả (vá một vùng nhỏ, không dùng lại). Lưới lấy mẫu không phụ thuộc vùng dựng, nên vá khớp với
    phần xung quanh."""
    sh, sw = src_u8.shape[:2] if src_u8 is not None else src_premul.shape[:2]
    A = [m * scale for m in M]
    A[2] -= off[0]
    A[5] -= off[1]
    pts = corners(A, sw, sh)
    x0, y0 = int(math.floor(pts[:, 0].min())), int(math.floor(pts[:, 1].min()))
    x1, y1 = int(math.ceil(pts[:, 0].max())), int(math.ceil(pts[:, 1].max()))
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return None
    ck = None
    if key is not None and keep:
        ck = (key, tuple(round(v, 6) for v in A), W, H)
        hit = _CACHE.get(ck)
        if hit is not None:
            return hit
    src = src_premul
    if src is None:
        # thu nhỏ mạnh (xem trên màn hình): lấy trung bình ô n × n trước, n là luỹ thừa của 2 như mipmap của ảnh chính
        big, n = max(math.hypot(A[0], A[3]), math.hypot(A[1], A[4])), 1
        while 0 < big * n <= 0.5 and n < 64:
            n *= 2
        src = _premul_get(src_u8, key, n)
        if src is None:
            b = _src_box(A, x0, y0, x1, y1, sw, sh, n)
            if b is None:
                return None
            bx0, by0, bx1, by1 = b
            if (bx1 - bx0) * (by1 - by0) < 0.6 * sw * sh:
                src = _shrink(src_u8[by0:by1, bx0:bx1], n)
                A = [A[0], A[1], A[0] * bx0 + A[1] * by0 + A[2], A[3], A[4], A[3] * bx0 + A[4] * by0 + A[5]]
            else:
                src = _premul_cached(src_u8, key, n)
        A = [A[0] * n, A[1] * n, A[2], A[3] * n, A[4] * n, A[5]]
        sh, sw = src.shape[:2]
    # dịch chuyển nguyên, không co giãn: cắt thẳng
    if abs(A[0] - 1) < 1e-9 and abs(A[4] - 1) < 1e-9 and abs(A[1]) < 1e-9 and abs(A[3]) < 1e-9 and \
            abs(A[2] - round(A[2])) < 1e-6 and abs(A[5] - round(A[5])) < 1e-6:
        tx, ty = int(round(A[2])), int(round(A[5]))
        out = np.ascontiguousarray(src[y0 - ty:y1 - ty, x0 - tx:x1 - tx])
    else:
        sx = math.hypot(A[0], A[3])
        sy = math.hypot(A[1], A[4])
        pre = 1.0
        if max(sx, sy) < 0.5:          # thu nhỏ mạnh: giảm trước bằng INTER_AREA cho mịn
            pre = max(sx, sy) * 1.5
            nw, nh = max(1, int(round(sw * pre))), max(1, int(round(sh * pre)))
            src = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_AREA)
            pre_x, pre_y = nw / sw, nh / sh
            A = [A[0] / pre_x, A[1] / pre_y, A[2], A[3] / pre_x, A[4] / pre_y, A[5]]
        T = np.array([[A[0], A[1], A[2] - x0], [A[3], A[4], A[5] - y0]], np.float64)
        out = cv2.warpAffine(src, T, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                             borderValue=(0, 0, 0, 0))
    res = (out, x0, y0)
    if ck is not None:
        global _CACHE_BYTES
        _CACHE[ck] = res
        _CACHE_BYTES += out.nbytes
        while _CACHE and (len(_CACHE) > _CACHE_MAX or _CACHE_BYTES > _CACHE_LIMIT):
            old = _CACHE.pop(next(iter(_CACHE)))
            _CACHE_BYTES -= old[0].nbytes
    return res


def _premul_get(src_u8, key, n):
    k = (key, id(src_u8), n)
    if key is None or k not in _PM:
        return None
    _PM[k] = _PM.pop(k)
    return _PM[k]


def _premul_cached(src_u8, key, n=1):
    """premul float của ảnh nguồn (nhỏ đi n lần) — giữ lại vài bản để kéo / xoay lớp không phải tính lại."""
    pm = _premul_get(src_u8, key, n)
    if pm is not None:
        return pm
    pm = _shrink(src_u8, n)
    if key is None:
        return pm
    _PM[(key, id(src_u8), n)] = pm
    while len(_PM) > 1 and sum(v.nbytes for v in _PM.values()) > _CACHE_LIMIT:
        _PM.pop(next(iter(_PM)))
    return pm


def photo_premul(photo, f=1.0):
    """Ảnh chính RGB float -> RGBA premul (alpha = 1) thu nhỏ theo hệ số f (1, 1/2, 1/4...: mipmap).
    Có cache theo đối tượng ảnh: xem ảnh nhỏ trên màn hình không phải đổi cả ảnh 2400 px sang RGBA."""
    global _PHOTO_PM
    if _PHOTO_PM is None or _PHOTO_PM[0] is not photo:
        _PHOTO_PM = (photo, {})
    lv = _PHOTO_PM[1]
    if f not in lv:
        src = photo
        if f < 1.0:          # thu nhỏ thẳng từ ảnh RGB gốc (không cần dựng bản RGBA đầy đủ trước)
            h, w = photo.shape[:2]
            src = cv2.resize(photo, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
        if src.shape[-1] == 4:
            lv[f] = np.ascontiguousarray(src, np.float32)
        else:
            pm = np.empty(src.shape[:2] + (4,), np.float32)
            pm[..., :3] = src
            pm[..., 3] = 1
            lv[f] = pm
    return lv[f]


def clear_cache():
    global _CACHE_BYTES, _PHOTO_PM
    _CACHE.clear()
    _PM.clear()
    _PHOTO_PM = None
    _CACHE_BYTES = 0


def _mask_region(m, scale, x0, y0, w, h):
    """Mask lớp (toạ độ tài liệu) -> float (h, w) tại vùng canvas (x0, y0)."""
    img = m["img"]
    dflt = m.get("default", 0) / 255.0
    out = np.full((h, w), dflt, np.float32)
    mx, my = m["x"] * scale, m["y"] * scale
    mw, mh = img.shape[1] * scale, img.shape[0] * scale
    if mw < 1 or mh < 1:
        return out
    ix0, iy0 = int(math.floor(mx)), int(math.floor(my))
    ix1, iy1 = int(math.ceil(mx + mw)), int(math.ceil(my + mh))
    cx0, cy0, cx1, cy1 = max(ix0, x0), max(iy0, y0), min(ix1, x0 + w), min(iy1, y0 + h)
    if cx1 <= cx0 or cy1 <= cy0:
        return out
    T = np.array([[scale, 0, mx - cx0], [0, scale, my - cy0]], np.float64)
    reg = cv2.warpAffine(img.astype(np.float32) / 255.0, T, (cx1 - cx0, cy1 - cy0), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=dflt)
    out[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0] = reg
    return out


# ====================================================================== hiệu ứng
def _gauss(a, size):
    if size <= 0.3:
        return a
    return cv2.GaussianBlur(a, (0, 0), max(0.3, size / 2.6))


def _dilate(a, r):
    if r <= 0.3:
        return a
    d = cv2.distanceTransform((a < 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    return np.maximum(a, np.clip(r + 0.5 - d, 0, 1)).astype(np.float32)


def _erode(a, r):
    return 1 - _dilate(1 - a, r)


def _glow(alpha, size, spread):
    """Quầng sáng: giảm dần theo khoảng cách tới mép hình (kiểu Softer của Photoshop)."""
    if size <= 0.3:
        return alpha
    d = cv2.distanceTransform((alpha < 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    core = spread * size
    t = np.clip((d - core) / max(size - core, 1e-3), 0, 1)
    g = (1 - t) ** 2
    g = _gauss(g.astype(np.float32), size * 0.25)
    return np.maximum(g, alpha).astype(np.float32)


def _solid(color, alpha):
    c = np.array(color[:3], np.float32) / 255.0
    out = np.empty(alpha.shape + (4,), np.float32)
    out[..., :3] = alpha[..., None] * c
    out[..., 3] = alpha
    return out


def gradient_image(w, h, g, x0=0, y0=0, bw=None, bh=None):
    """Ảnh gradient (h, w, 4 premultiplied) trên khung (x0, y0, bw, bh)."""
    bw, bh = bw or w, bh or h
    ang = math.radians(g.get("angle", 90))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = x0 + bw / 2, y0 + bh / 2
    dx, dy = xx - cx, yy - cy
    scale = max(g.get("scale", 1.0), 1e-3)
    style = g.get("style", "Lnr ")
    if style in ("Rdl ", "radial"):
        t = np.sqrt(dx * dx + dy * dy) / (0.5 * math.hypot(bw, bh) * scale)
    elif style in ("Angl", "angle"):
        t = ((np.arctan2(-dy, dx) - ang) / (2 * math.pi)) % 1.0
    elif style in ("Rflc", "reflected"):
        L = abs(bw * math.cos(ang)) + abs(bh * math.sin(ang))
        t = np.abs(dx * math.cos(ang) - dy * math.sin(ang)) / max(L * scale * 0.5, 1e-3)
    elif style in ("Dmnd", "diamond"):
        u = dx * math.cos(ang) - dy * math.sin(ang)
        v = dx * math.sin(ang) + dy * math.cos(ang)
        t = (np.abs(u) + np.abs(v)) / (0.5 * max(bw, bh) * scale)
    else:
        L = abs(bw * math.cos(ang)) + abs(bh * math.sin(ang))
        t = (dx * math.cos(ang) - dy * math.sin(ang)) / max(L * scale, 1e-3) + 0.5
    t = np.clip(t, 0, 1)
    if g.get("reverse"):
        t = 1 - t
    stops = sorted(g.get("stops") or [(0, (0, 0, 0)), (1, (255, 255, 255))])
    pos = [p for p, _ in stops]
    rgb = np.dstack([np.interp(t, pos, [c[i] / 255.0 for _, c in stops]) for i in range(3)]).astype(np.float32)
    al = sorted(g.get("alphas") or [(0, 1.0), (1, 1.0)])
    a = np.interp(t, [p for p, _ in al], [v for _, v in al]).astype(np.float32)
    return np.dstack([rgb * a[..., None], a])


def _fx_pad(effects, scale):
    p = 0
    for e in effects:
        if not e.get("enabled", True):
            continue
        t = e["type"]
        if t in ("drop_shadow",):
            p = max(p, (e.get("distance", 0) + e.get("size", 0) * 1.5 + 2) * scale)
        elif t == "outer_glow":
            p = max(p, (e.get("size", 0) * 1.6 + 2) * scale)
        elif t == "stroke" or (t == "bevel" and e.get("style", "inner") != "inner"):
            p = max(p, (e.get("size", 0) + 2) * scale)
    return int(math.ceil(p))


def bevel_maps(alpha, e, scale):
    """Bevel & Emboss: bản đồ sáng / tối theo hướng đèn -> (sáng, tối, phủ) 0..1."""
    size = max(0.6, float(e.get("size", 7)) * scale)
    st = e.get("style", "inner")
    ins = (alpha > 0.5).astype(np.uint8)
    d_in = cv2.distanceTransform(ins, cv2.DIST_L2, 5)
    d_out = cv2.distanceTransform(1 - ins, cv2.DIST_L2, 5)
    sd = np.where(ins > 0, d_in - 0.5, 0.5 - d_out).astype(np.float32)
    if st == "outer":
        h, cover = np.clip(sd + size, 0, size), np.clip(size - d_out + 0.5, 0, 1) * (1 - alpha)
    elif st == "emboss":
        h, cover = np.clip(sd + size / 2, 0, size), np.clip(size / 2 - d_out + 0.5, 0, 1)
    elif st == "pillow":
        h, cover = np.minimum(np.abs(sd), size / 2) * 2, np.clip(size / 2 - d_out + 0.5, 0, 1)
    else:
        h, cover = np.clip(sd, 0, size), alpha
    h = cv2.GaussianBlur(h.astype(np.float32), (0, 0), max(0.6, size * 0.22 + float(e.get("soften", 0)) * scale / 2))
    k = float(e.get("depth", 100)) / 100.0 * (1 if e.get("up", True) else -1)
    gx, gy = cv2.Sobel(h, cv2.CV_32F, 1, 0, scale=1 / 8) * k, cv2.Sobel(h, cv2.CV_32F, 0, 1, scale=1 / 8) * k
    a, t = math.radians(e.get("angle", 120)), math.radians(e.get("altitude", 30))
    lx, ly, lz = math.cos(a) * math.cos(t), -math.sin(a) * math.cos(t), math.sin(t)
    lit = (-gx * lx - gy * ly + lz) / np.sqrt(gx * gx + gy * gy + 1)      # tích vô hướng pháp tuyến · hướng đèn
    hi, sh = np.clip((lit - lz) / max(1 - lz, 1e-3), 0, 1), np.clip((lz - lit) / max(lz + math.cos(t), 1e-3) * 1.6, 0, 1)
    return hi * cover, sh * cover, cover


PATTERNS = {   # hoạ tiết dựng sẵn: tên -> hàm(x, y, chu kỳ = 1) trả độ đậm 0..1
    "Kẻ chéo": lambda x, y: ((x + y) % 1 < 0.5),
    "Kẻ ngang": lambda x, y: (y % 1 < 0.5),
    "Kẻ dọc": lambda x, y: (x % 1 < 0.5),
    "Chấm tròn": lambda x, y: (np.hypot(x % 1 - 0.5, y % 1 - 0.5) < 0.28),
    "Ô bàn cờ": lambda x, y: ((x % 1 < 0.5) ^ (y % 1 < 0.5)),
    "Lưới": lambda x, y: ((x % 1 < 0.1) | (y % 1 < 0.1)),
    "Kim cương": lambda x, y: (np.abs(x % 1 - 0.5) + np.abs(y % 1 - 0.5) < 0.3),
    "Chữ V": lambda x, y: ((y + np.abs(x % 1 - 0.5)) % 0.5 < 0.22),
}
_PAT: dict = {}


def pattern_tile(e):
    """Ô hoạ tiết RGBA uint8: hoạ tiết người dùng (e["png"], base64) hoặc dựng sẵn (đen trên nền trong suốt)."""
    key = (e.get("pattern"), hash(e.get("png") or ""), tuple(e.get("color") or (0, 0, 0)))
    if key not in _PAT:
        if len(_PAT) > 24:
            _PAT.clear()
        if e.get("png"):
            import base64
            _PAT[key] = _unpng(base64.b64decode(e["png"]))
        else:
            n = 32
            yy, xx = np.mgrid[0:n * 4, 0:n * 4].astype(np.float32)
            m = PATTERNS.get(e.get("pattern"), PATTERNS["Kẻ chéo"])((xx + 0.5) / (n * 4), (yy + 0.5) / (n * 4))
            t = np.zeros((n, n, 4), np.uint8)
            t[..., :3] = np.array(tuple(e.get("color") or (0, 0, 0))[:3], np.uint8)
            t[..., 3] = cv2.resize(m.astype(np.float32) * 255, (n, n), interpolation=cv2.INTER_AREA).astype(np.uint8)
            _PAT[key] = t
    return _PAT[key]


def pattern_image(e, w, h, scale, ox=0, oy=0):
    """Lát hoạ tiết lên khung (h, w) bắt đầu từ (ox, oy) — premul float32."""
    t = premul(pattern_tile(e))
    k = max(1e-3, float(e.get("scale", 100)) / 100.0 * scale)
    th, tw = t.shape[:2]
    pw, ph = max(1, int(round(tw * k))), max(1, int(round(th * k)))
    t = cv2.resize(t, (pw, ph), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    return t[(np.arange(h) + oy) % ph][:, (np.arange(w) + ox) % pw]


def _shift(a, dx, dy):
    T = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(a, T, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


def _draw_effects_below(dst, alpha, x0, y0, effects, scale, opacity, maskf):
    for e in effects:
        if not e.get("enabled", True):
            continue
        t = e["type"]
        if t == "drop_shadow":
            a = _dilate(alpha, e.get("spread", 0) / 100.0 * e.get("size", 0) * scale)
            a = _gauss(a, e.get("size", 0) * (1 - e.get("spread", 0) / 100.0) * scale)
            ang = math.radians(e.get("angle", 120))
            d = e.get("distance", 0) * scale
            a = _shift(a, -math.cos(ang) * d, math.sin(ang) * d)
            composite(dst, _solid(e.get("color", (0, 0, 0)), a), x0, y0, e.get("blend", "multiply"),
                      e.get("opacity", 0.75) * opacity, maskf)
        elif t == "outer_glow":
            a = _glow(alpha, e.get("size", 0) * scale, e.get("spread", 0) / 100.0)
            composite(dst, _solid(e.get("color", (255, 255, 190)), a), x0, y0, e.get("blend", "screen"),
                      e.get("opacity", 0.75) * opacity, maskf)
        elif t == "stroke" and e.get("position", "outside") == "outside":
            a = np.clip(_dilate(alpha, e.get("size", 3) * scale) - alpha, 0, 1)
            composite(dst, _stroke_paint(e, a, x0, y0), x0, y0, e.get("blend", "normal"),
                      e.get("opacity", 1.0) * opacity, maskf)


def _stroke_paint(e, a, x0, y0):
    if e.get("gradient"):
        g = gradient_image(a.shape[1], a.shape[0], e["gradient"])
        return g * a[..., None]
    return _solid(e.get("color", (0, 0, 0)), a)


def _draw_effects_above(dst, content, alpha, x0, y0, effects, scale, opacity, maskf):
    for e in effects:
        if not e.get("enabled", True):
            continue
        t = e["type"]
        if t == "inner_glow":
            a = _glow(1 - alpha, e.get("size", 0) * scale, e.get("spread", 0) / 100.0) * alpha
            composite(dst, _solid(e.get("color", (255, 255, 190)), a), x0, y0, e.get("blend", "screen"),
                      e.get("opacity", 0.75) * opacity, maskf)
        elif t == "satin":
            ang = math.radians(e.get("angle", 19))
            dx, dy = math.cos(ang) * e.get("distance", 11) * scale, -math.sin(ang) * e.get("distance", 11) * scale
            b = _gauss(alpha, e.get("size", 14) * scale)
            a = np.abs(_shift(b, dx, dy) - _shift(b, -dx, -dy))
            a = (1 - a if e.get("invert", True) else a) * alpha
            composite(dst, _solid(e.get("color", (0, 0, 0)), a), x0, y0, e.get("blend", "multiply"),
                      e.get("opacity", 0.5) * opacity, maskf)
        elif t == "bevel":
            hi, sh, cover = bevel_maps(alpha, e, scale)
            for a, p in ((sh, "sh"), (hi, "hi")):
                composite(dst, _solid(e.get(p + "_color", (0, 0, 0)), a), x0, y0, e.get(p + "_blend", "normal"),
                          e.get(p + "_opacity", 0.75) * opacity, maskf)
        elif t == "inner_shadow":
            ang = math.radians(e.get("angle", 120))
            d = e.get("distance", 0) * scale
            inv = _shift(1 - alpha, -math.cos(ang) * d, math.sin(ang) * d)
            inv = _gauss(_dilate(inv, e.get("spread", 0) / 100.0 * e.get("size", 0) * scale), e.get("size", 0) * scale)
            a = inv * alpha
            composite(dst, _solid(e.get("color", (0, 0, 0)), a), x0, y0, e.get("blend", "multiply"),
                      e.get("opacity", 0.75) * opacity, maskf)
        elif t == "stroke":
            pos = e.get("position", "outside")
            if pos == "inside":
                a = np.clip(alpha - _erode(alpha, e.get("size", 3) * scale), 0, 1)
            elif pos == "center":
                s = e.get("size", 3) * scale * 0.5
                a = np.clip(_dilate(alpha, s) - _erode(alpha, s), 0, 1)
            else:
                continue
            composite(dst, _stroke_paint(e, a, x0, y0), x0, y0, e.get("blend", "normal"),
                      e.get("opacity", 1.0) * opacity, maskf)


def _apply_overlays(content, alpha, effects, x0, y0, scale=1.0, off=(0, 0)):
    """Color / Gradient / Pattern Overlay: đổi màu nội dung lớp (trong vùng alpha)."""
    for e in effects:
        if not e.get("enabled", True) or e["type"] not in ("color_overlay", "gradient_overlay", "pattern_overlay"):
            continue
        if e["type"] == "color_overlay":
            over = _solid(e.get("color", (255, 0, 0)), alpha)
        elif e["type"] == "pattern_overlay":
            over = pattern_image(e, alpha.shape[1], alpha.shape[0], scale, x0 + off[0], y0 + off[1]) * alpha[..., None]
        else:
            over = gradient_image(alpha.shape[1], alpha.shape[0], e) * alpha[..., None]
        tmp = content.copy()
        composite(tmp, over, 0, 0, e.get("blend", "normal"), e.get("opacity", 1.0))
        content[..., :3] = tmp[..., :3]
    return content


# ====================================================================== dựng
class RenderContext:
    def __init__(self, scale=1.0, photo=None, photo_k=1.0, skip=None, off=(0, 0), full=None, keep=True):
        self.scale = scale
        self.off = off                # gốc canvas (toạ độ tài liệu * scale) khi chỉ dựng 1 vùng
        self.full = full              # (W, H) của cả tài liệu ở tỉ lệ scale
        self.photo = photo            # ảnh chính RGB float 0..1 (cỡ = photo_size * photo_k) hoặc premul RGBA
        self.photo_k = photo_k
        self.skip = skip or set()     # id lớp không vẽ (đang kéo / ẩn tạm)
        self.keep = keep              # False: chỉ vá một vùng nhỏ, đừng nhớ kết quả


COLOR_ADJ = (   # key, nhãn, min, max
    ("exposure", "Phơi sáng", -100, 100), ("brightness", "Độ sáng", -100, 100), ("contrast", "Tương phản", -100, 100),
    ("highlights", "Vùng sáng", -100, 100), ("shadows", "Vùng tối", -100, 100),
    ("temperature", "Nhiệt độ màu", -100, 100), ("tint", "Tint", -100, 100), ("hue", "Hue", -180, 180),
    ("saturation", "Bão hoà", -100, 100), ("vibrance", "Vibrance", -100, 100),
)


def color_adj_active(adj):
    return bool(adj) and any(abs(float(adj.get(k, 0) or 0)) > 1e-6 for k, *_ in COLOR_ADJ)


def adjust_rgb(rgb, adj):
    """Chỉnh màu nhanh (RGB float 0..1, không premul) theo dict adj (giá trị như thanh trượt)."""
    g = lambda k: float(adj.get(k, 0) or 0)
    x = rgb.astype(np.float32, copy=True)
    if g("exposure"):
        x *= 2.0 ** (g("exposure") / 50.0)
    if g("temperature") or g("tint"):
        t, n = g("temperature") / 100.0, g("tint") / 100.0
        x *= np.array([1 + 0.18 * t + 0.05 * n, 1 - 0.12 * n, 1 - 0.18 * t + 0.05 * n], np.float32)
    x = np.clip(x, 0, 1)
    if g("brightness"):
        b = g("brightness") / 100.0
        x = 1 - (1 - x) ** (1 + b) if b > 0 else x ** (1 - b)
    if g("highlights") or g("shadows"):
        lum = x @ np.array([0.299, 0.587, 0.114], np.float32)
        h, sh = g("highlights") / 100.0, g("shadows") / 100.0
        wl = np.clip((lum - 0.5) * 2, 0, 1) ** 2
        ws = np.clip((0.5 - lum) * 2, 0, 1) ** 2
        d = (h * 0.35 * wl + sh * 0.35 * ws)[..., None]
        x = np.clip(x + d * np.where(d > 0, 1 - x, x), 0, 1)
    if g("contrast"):
        c = g("contrast") / 100.0
        k = 1 + c * (1.2 if c > 0 else 0.8)
        x = np.clip((x - 0.5) * k + 0.5, 0, 1)
    if g("hue"):
        hsv = cv2.cvtColor(x, cv2.COLOR_RGB2HSV)
        hsv[..., 0] = (hsv[..., 0] + g("hue")) % 360
        x = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    if g("saturation") or g("vibrance"):
        lum = (x @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
        s = g("saturation") / 100.0
        if g("vibrance"):
            sat = (x.max(axis=2) - x.min(axis=2))[..., None]
            s = s + g("vibrance") / 100.0 * (1 - sat) * 1.2
        x = np.clip(lum + (x - lum) * (1 + s), 0, 1)
    return x


def _adj_premul(img, adj):
    a = img[..., 3:4]
    rgb = np.where(a > 1e-6, img[..., :3] / np.maximum(a, 1e-6), 0)
    out = np.empty_like(img)
    out[..., :3] = adjust_rgb(rgb, adj) * a
    out[..., 3:4] = a
    return out


def layer_content(L, doc, ctx, W, H):
    """Nội dung của 1 lớp (không phải nhóm) trên canvas -> (premul float32, x0, y0) hoặc None (đã chỉnh màu)."""
    r = _layer_content(L, doc, ctx, W, H)
    if r is not None and color_adj_active(getattr(L, "color_adj", None)):
        img, x0, y0 = r
        r = (_adj_premul(img, L.color_adj), x0, y0)
    return r


def _ramp(v, r):
    """Trọng số Blend If cho giá trị v (0..255) theo [đen0, đen1, trắng0, trắng1]."""
    b0, b1, w0, w1 = [float(t) for t in r]
    lo = np.clip((v - b0) / (b1 - b0), 0, 1) if b1 > b0 else (v >= b0).astype(np.float32)
    hi = np.clip((w1 - v) / (w1 - w0), 0, 1) if w1 > w0 else (v <= w1).astype(np.float32)
    return lo * hi


def blend_if_active(bi):
    return bool(bi) and any(list(bi.get(k) or [0, 0, 255, 255]) != [0, 0, 255, 255] for k in ("this", "under"))


def blend_if_weight(img, canvas, x0, y0, bi):
    """Trọng số (h, w) của Blend If: theo độ sáng lớp này và lớp bên dưới."""
    h, w = img.shape[:2]
    wt = np.ones((h, w), np.float32)
    lw = np.array([0.299, 0.587, 0.114], np.float32)
    r = bi.get("this")
    if r and list(r) != [0, 0, 255, 255]:
        a = img[..., 3]
        v = np.where(a > 1e-6, (img[..., :3] @ lw) / np.maximum(a, 1e-6), 0) * 255
        wt *= _ramp(v, r)
    r = bi.get("under")
    if r and list(r) != [0, 0, 255, 255]:
        H, W = canvas.shape[:2]
        under = np.zeros((h, w), np.float32)
        ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if ax1 > ax0 and ay1 > ay0:
            c = canvas[ay0:ay1, ax0:ax1]
            ca = c[..., 3]
            under[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = np.where(ca > 1e-6, (c[..., :3] @ lw) / np.maximum(ca, 1e-6), 0) * 255
        wt *= _ramp(under, r)
    return wt


def _in_box(r, L, ctx):
    """Cắt ảnh chính theo khung đặt ảnh (L.box) nếu có."""
    if r is None or not L.box:
        return r
    bx, by, bw, bh = (v * ctx.scale for v in L.box)
    bx, by = bx - ctx.off[0], by - ctx.off[1]
    out, x0, y0 = r
    out = out.copy()
    hh, ww = out.shape[:2]
    yy0, yy1 = int(round(by)) - y0, int(round(by + bh)) - y0
    xx0, xx1 = int(round(bx)) - x0, int(round(bx + bw)) - x0
    keep = np.zeros((hh, ww), np.float32)
    keep[max(0, yy0):max(0, min(hh, yy1)), max(0, xx0):max(0, min(ww, xx1))] = 1
    out *= keep[..., None]
    return out, x0, y0


def _layer_content(L, doc, ctx, W, H):
    s = ctx.scale
    if L.kind == "photo":
        if ctx.photo is None:
            return None
        if ctx.photo.dtype == np.uint8:
            k = ctx.photo_k
            M = [L.M[0] / k, L.M[1] / k, L.M[2], L.M[3] / k, L.M[4] / k, L.M[5]]
            return _in_box(_place(ctx.photo, M, s, W, H, off=ctx.off), L, ctx)
        f = 1.0                    # mức mipmap: ảnh nguồn vẫn >= độ phân giải cần vẽ
        sx = s * math.hypot(L.M[0], L.M[3]) / ctx.photo_k
        while f > 1 / 16 and sx <= f / 2:
            f /= 2
        pm = photo_premul(ctx.photo, f)
        k = ctx.photo_k * pm.shape[1] / ctx.photo.shape[1]
        M = [L.M[0] / k, L.M[1] / k, L.M[2], L.M[3] / k, L.M[4] / k, L.M[5]]
        r = _place(None, M, s, W, H, key=("photo", id(ctx.photo), f), src_premul=pm, off=ctx.off, keep=ctx.keep)
        return _in_box(r, L, ctx)
    if L.kind == "fill":
        if L.gradient:
            fw, fh = ctx.full or (W, H)
            img = gradient_image(W, H, L.gradient, -ctx.off[0], -ctx.off[1], fw, fh)
        else:
            img = _solid(L.fill_color or (128, 128, 128), np.ones((H, W), np.float32))
        return (img, 0, 0)
    if L.src is None or L.kind == "adjust" or (L.kind == "pixel" and _is_empty(L)):
        return None
    return _place(L.src, L.M, s, W, H, key=("L", L.id, L.version, id(L.src)), off=ctx.off, keep=ctx.keep)


_NONEMPTY: dict = {}     # (id lớp, id ảnh nguồn) -> đã có nét vẽ (không cần kiểm lại)
_EMPTY: dict = {}        # (id lớp, phiên bản, id ảnh nguồn) -> hoàn toàn trong suốt


def _is_empty(L):
    """Lớp pixel chưa có gì (vd. vừa Ctrl+Shift+N): bỏ qua khi dựng thay vì xử lý cả tấm ảnh trong suốt."""
    src = L.src
    if src.ndim != 3 or src.shape[-1] != 4:
        return False
    k = (L.id, id(src))
    if k in _NONEMPTY:
        return False
    kv = (L.id, L.version, id(src))
    if kv in _EMPTY:
        return True
    empty = not src[..., 3].any()
    for dct in (_EMPTY, _NONEMPTY):
        if len(dct) > 512:
            dct.clear()
    if empty:
        _EMPTY[kv] = True
    else:
        _NONEMPTY[k] = True
    return empty


def view_safe(doc):
    """Dựng riêng một vùng có cho kết quả như dựng cả tài liệu không? (không, nếu có lớp Dissolve hoặc
    Gradient Overlay — hai thứ này tính theo cả khung lớp nên bị lệch khi cắt theo vùng)."""
    for L, _ in doc.walk():
        if L.visible and L.kind == "adjust" and (L.adjust or {}).get("type") == "clarity":
            return False
        if L.visible and (L.blend == "dissolve" or any(
                e.get("enabled", True) and e.get("type") == "gradient_overlay" for e in (L.effects or []))):
            return False
    return True


def _fp(v):
    if isinstance(v, dict):
        return tuple((k, _fp(x)) for k, x in v.items())
    if isinstance(v, (list, tuple)) and len(v) <= 256:
        return tuple(map(_fp, v))
    return v if v is None or isinstance(v, (str, int, float, bool)) else id(v)


def fingerprint(layers):
    """Khoá so sánh nhanh: hai lần gọi cho cùng khoá thì các lớp dựng ra như nhau. Mảng ảnh so theo id (xem quy ước không
    sửa tại chỗ), nên nơi nhớ khoá phải giữ luôn các lớp."""
    return tuple((L.id, L.version, id(L.src), _fp(L.mask), tuple(_fp(getattr(L, k)) for k in Layer.FIELDS),
                  fingerprint(L.children) if L.is_group else None) for L in layers)


def fx_reach(L):
    """Hiệu ứng của lớp (và các lớp con) có thể đổi điểm ảnh cách xa chỗ vừa sửa bao nhiêu px tài liệu."""
    r = 0.0
    for e in L.effects or ():
        if e.get("enabled", True):
            r = max(r, 3 + 1.7 * sum(abs(float(e.get(k) or 0)) for k in ("distance", "size", "soften")))
    return r + max((fx_reach(c) for c in L.children), default=0.0) if L.is_group else r


def render(doc, scale=1.0, photo=None, photo_k=1.0, skip=None, layers=None, bg=None, view=None, onto=None, keep=True):
    """Dựng tài liệu -> ảnh premultiplied float32 (H, W, 4) ở tỉ lệ `scale`.
    view=(x, y, w, h) (toạ độ đã nhân scale): chỉ dựng vùng đó (khung nhìn khi phóng to).
    onto: kết quả đã dựng của các lớp bên dưới (cùng tỉ lệ, cùng vùng) -> dựng tiếp `layers` lên bản sao của nó."""
    W, H = max(1, int(round(doc.w * scale))), max(1, int(round(doc.h * scale)))
    full, off = (W, H), (0, 0)
    if view is not None:
        x, y, w, h = (int(v) for v in view)
        off, W, H = (x, y), max(1, w), max(1, h)
    canvas = np.zeros((H, W, 4), np.float32) if onto is None else onto.copy()
    if bg is not None:
        canvas[..., :3] = np.array(bg[:3], np.float32) / 255.0
        canvas[..., 3] = 1
    ctx = RenderContext(scale, photo, photo_k, skip, off, full, keep)
    render_list(canvas, doc.layers if layers is None else layers, doc, ctx)
    return canvas


def render_list(canvas, layers, doc, ctx):
    items = list(reversed(layers))             # dưới -> trên
    i = 0
    while i < len(items):
        L = items[i]
        j = i + 1
        clipped = []
        while j < len(items) and items[j].clip:
            clipped.append(items[j])
            j += 1
        if L.visible and L.id not in ctx.skip:
            draw_layer(canvas, L, doc, ctx, clipped)
        i = j


def _mask_f(L, scale, x0, y0, w, h):
    if L.mask is None or not L.mask.get("enabled", True):
        return None
    return _mask_region(L.mask, scale, x0, y0, w, h)


def adjust_active(L):
    a = L.adjust
    return bool(a) and a.get("type") in flt.ADJUSTMENTS and not flt.is_default(a["type"], a.get("params") or {})


def draw_adjust(canvas, L, ctx, x0=0, y0=0):
    """Áp lớp chỉnh màu lên những gì đã dựng bên dưới (canvas premul, gốc tại (x0, y0) của khung dựng)."""
    if not adjust_active(L):
        return
    h, w = canvas.shape[:2]
    m = _mask_f(L, ctx.scale, x0 + ctx.off[0], y0 + ctx.off[1], w, h)
    if native.LIB is not None and L.blend in ("normal", "pass", "dissolve") and not blend_if_active(L.blend_if) and \
            (L.channels is None or all(L.channels)):
        luts = flt.adjust_luts(L.adjust)
        if luts and native.adjust_lut(canvas, luts, L.opacity * L.fill, m):
            return
    ys = slice(0, h)
    xs = slice(0, w)
    if m is not None:                      # chỉ tính trong vùng mask còn tác dụng
        r, c = np.flatnonzero(m.max(1) > 0), np.flatnonzero(m.max(0) > 0)
        if not len(r):
            return
        if L.adjust["type"] != "clarity":
            ys, xs = slice(r[0], r[-1] + 1), slice(c[0], c[-1] + 1)
    reg = canvas[ys, xs]
    a = reg[..., 3:4]
    solid = float(a.min()) > 0.9999
    cb = reg[..., :3] if solid else np.where(a > 1e-6, reg[..., :3] / np.maximum(a, 1e-6), 0)
    out = flt.apply_adjust(np.ascontiguousarray(cb), L.adjust, ctx.scale)
    if L.blend not in ("normal", "pass", "dissolve"):
        out = np.clip(blend_fn(L.blend, cb, out), 0, 1)
    k = float(L.opacity * L.fill)
    if m is not None:
        k = m[ys, xs][..., None] * k
    if blend_if_active(L.blend_if):
        k = k * blend_if_weight(np.dstack([out * a, a]), reg, 0, 0, L.blend_if)[..., None]
    if L.channels is not None and not all(L.channels):
        k = k * np.array([1.0 if c else 0.0 for c in L.channels[:3]], np.float32)
    if solid and isinstance(k, float) and k >= 0.9999:      # trường hợp hay gặp nhất: phủ kín, không mask
        reg[..., :3] = out
        return
    d = np.subtract(out, cb, dtype=np.float32)
    d *= np.asarray(k, np.float32)
    if not solid:
        d *= a
    reg[..., :3] += d


def _atop(dst, src, mode="normal", opacity=1.0, mask=None):
    """Hoà src lên dst mà giữ nguyên alpha của dst (cùng cỡ, premul)."""
    if mask is not None:
        opacity = mask[..., None] * opacity
    sa, da = src[..., 3:4] * opacity, dst[..., 3:4]
    cs = np.where(src[..., 3:4] > 1e-6, src[..., :3] / np.maximum(src[..., 3:4], 1e-6), 0)
    if mode not in ("normal", "pass", "dissolve"):
        cs = np.clip(blend_fn(mode, np.where(da > 1e-6, dst[..., :3] / np.maximum(da, 1e-6), 0), cs), 0, 1)
    dst[..., :3] += (cs * da - dst[..., :3]) * sa


def _clip_group(img, clipped, doc, ctx, x0, y0, W, H, mask=None):
    """Hoà các lớp kẹp (kể cả lớp chỉnh màu) vào img — khung của lớp gốc, đặt tại (x0, y0) trên canvas (H, W)."""
    h, w = img.shape[:2]
    for C in clipped:
        if not C.visible or C.id in ctx.skip:
            continue
        if C.kind == "adjust":
            draw_adjust(img, C, ctx, x0, y0)
            continue
        tmp = np.zeros((H, W, 4), np.float32)
        T = C.clone()
        T.blend, T.opacity, T.clip = "pass" if C.blend == "pass" else "normal", 1.0, False
        draw_layer(tmp, T, doc, ctx)
        ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if ax1 > ax0 and ay1 > ay0:
            r = (slice(ay0 - y0, ay1 - y0), slice(ax0 - x0, ax1 - x0))
            _atop(img[r], tmp[ay0:ay1, ax0:ax1], C.blend, C.opacity, None if mask is None else mask[r])


def draw_layer(canvas, L, doc, ctx, clipped=()):
    """Vẽ một lớp lên nền: mask, clipping, Blend If, hiệu ứng, chế độ hoà trộn."""
    H, W = canvas.shape[:2]
    s = ctx.scale
    if L.kind == "adjust":
        draw_adjust(canvas, L, ctx)
        if clipped:                        # lớp kẹp vào lớp chỉnh màu: giới hạn trong phần đã có hình bên dưới
            _clip_group(canvas, clipped, doc, ctx, 0, 0, W, H, _mask_f(L, s, *ctx.off, W, H))
        return
    if L.is_group:
        if L.blend == "pass" and L.fill >= 0.999 and not clipped and not any(e.get("enabled", True) for e in L.effects or ()):
            # Pass Through: các con hoà thẳng vào nền; opacity / mask của nhóm trộn giữa trước và sau
            m = _mask_f(L, s, *ctx.off, W, H)
            op = L.opacity
            if op >= 0.999 and m is None:
                render_list(canvas, L.children, doc, ctx)
            else:
                tmp = canvas.copy()
                render_list(tmp, L.children, doc, ctx)
                canvas += (tmp - canvas) * (op if m is None else m[..., None] * op)
            return
        buf = np.zeros_like(canvas)
        render_list(buf, L.children, doc, ctx)
        content = (buf, 0, 0)
    else:
        content = layer_content(L, doc, ctx, W, H)
    if content is None:
        return
    img, x0, y0 = content
    h, w = img.shape[:2]
    fx = [e for e in (L.effects or []) if e.get("enabled", True)]
    pad = _fx_pad(fx, s)
    if pad:
        nx0, ny0 = max(0, x0 - pad), max(0, y0 - pad)
        nx1, ny1 = min(W, x0 + w + pad), min(H, y0 + h + pad)
        big = np.zeros((ny1 - ny0, nx1 - nx0, 4), np.float32)
        big[y0 - ny0:y0 - ny0 + h, x0 - nx0:x0 - nx0 + w] = img
        img, x0, y0 = big, nx0, ny0
        h, w = img.shape[:2]
    maskf = _mask_f(L, s, x0 + ctx.off[0], y0 + ctx.off[1], w, h)
    alpha = img[..., 3].copy()
    op = L.opacity
    # vùng giới hạn của clipping group (alpha lớp gốc + mask)
    base_alpha = alpha * (maskf if maskf is not None else 1.0)
    # như Photoshop: hiệu ứng lấy theo hình của lớp SAU mask (viền / bóng ôm theo phần còn lại)
    fx_alpha = base_alpha if maskf is not None else alpha
    if fx:
        _draw_effects_below(canvas, fx_alpha, x0, y0, fx, s, op, None)
        img = _apply_overlays(img.copy(), alpha, fx, x0, y0, s, ctx.off)
    if any(C.kind == "adjust" and C.visible and C.id not in ctx.skip for C in clipped):
        # có lớp chỉnh màu kẹp vào lớp này: hoà cả cụm trong khung riêng rồi mới đặt lên nền (như Photoshop)
        if not fx:
            img = img.copy()
        _clip_group(img, clipped, doc, ctx, x0, y0, W, H)
        clipped = ()
    comp_mask = maskf
    bi = getattr(L, "blend_if", None)
    if blend_if_active(bi):
        wt = blend_if_weight(img, canvas, x0, y0, bi)
        comp_mask = wt if maskf is None else maskf * wt
    chans = getattr(L, "channels", None)
    keep = None
    if chans is not None and not all(chans):
        ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        keep = (ay0, ay1, ax0, ax1, canvas[ay0:ay1, ax0:ax1].copy())
    composite(canvas, img, x0, y0, L.blend if not L.is_group else ("normal" if L.blend == "pass" else L.blend),
              op * L.fill, comp_mask)
    if keep is not None:
        ay0, ay1, ax0, ax1, before = keep
        reg = canvas[ay0:ay1, ax0:ax1]
        for i, on in enumerate(chans[:3]):
            if not on:          # kênh tắt: giữ màu bên dưới (theo alpha mới)
                bb = np.where(before[..., 3] > 1e-6, before[..., i] / np.maximum(before[..., 3], 1e-6), 0)
                reg[..., i] = bb * reg[..., 3]
    if fx:
        _draw_effects_above(canvas, img if maskf is None else img * maskf[..., None], fx_alpha, x0, y0, fx, s, op, None)
    if clipped:
        clip_map = np.zeros((H, W), np.float32)
        ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        clip_map[ay0:ay1, ax0:ax1] = base_alpha[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] * op
        for C in clipped:
            if not C.visible or C.id in ctx.skip:
                continue
            _draw_clipped(canvas, C, doc, ctx, clip_map)


def _draw_clipped(canvas, C, doc, ctx, clip_map):
    """Lớp bị clip: dựng riêng (cả hiệu ứng) rồi hoà vào canvas, giới hạn trong alpha của lớp gốc."""
    tmp = np.zeros_like(canvas)
    T = C.clone()
    T.blend = "normal" if C.blend != "pass" else "pass"
    T.opacity, T.clip = 1.0, False
    draw_layer(tmp, T, doc, ctx)
    ys, xs = np.nonzero(tmp[..., 3] > 0)
    if len(xs) == 0:
        return
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    composite(canvas, tmp[y0:y1, x0:x1], int(x0), int(y0), "normal" if C.blend == "pass" else C.blend, C.opacity,
              clip_map[y0:y1, x0:x1])


def to_rgb(canvas, bg=(255, 255, 255)):
    """premul RGBA -> RGB float 0..1 trên nền bg."""
    a = canvas[..., 3:4]
    b = np.array(bg[:3], np.float32) / 255.0
    return np.clip(canvas[..., :3] + b * (1 - a), 0, 1)


# ====================================================================== nhập từ PSD
PHOTO_HINTS = ("ảnh", "anh", "photo", "image", "img", "picture", "hinh", "hình")


def from_psd(p, keep_text=True):
    """dict của psd.read -> (danh sách Layer trên -> dưới, (W, H))."""
    W, H = p["width"], p["height"]

    def conv(rec):
        kind = rec.get("kind", "pixel")
        name = rec.get("name") or "Layer"
        if kind == "group":
            L = Layer(name, "group")
            L.children = [c for c in (conv(ch) for ch in rec.get("children", [])) if c is not None]
            L.open = rec.get("open", True)
            L.blend = rec.get("blend") or "pass"
        elif kind == "fill" and (rec.get("image") is None or not rec["image"][..., 3].any()):
            L = Layer(name, "fill")
            L.fill_color = tuple(rec.get("fill_color") or (128, 128, 128))
            L.gradient = rec.get("gradient_fill")
            L.blend = rec.get("blend", "normal")
        elif kind in ("adjustment",):
            L = Layer(name, "adjust")
            L.adjust = rec.get("adjust")
            L.blend = rec.get("blend", "normal")
            if L.adjust is None:
                L.note = "Loại lớp chỉnh màu này chưa đọc được — không ảnh hưởng ảnh"
                rec = dict(rec, visible=False)
        else:
            img = rec.get("image")
            if img is not None and img.size and img[..., 3].any() and (kind == "fill" or rec.get("shape")):
                rec = dict(rec, vector=None)       # lớp hình: pixel Photoshop đã dựng sẵn (kể cả viền)
            if img is None or img.size == 0 or not img[..., 3].any():
                rw, rh = rec.get("right", 0) - rec.get("left", 0), rec.get("bottom", 0) - rec.get("top", 0)
                if rec.get("_slot") and rw > 0 and rh > 0:      # lớp giữ chỗ ảnh rỗng: giữ khung
                    img = np.zeros((rh, rw, 4), np.uint8)
                elif rec.get("vector") is None and not rec.get("effects"):
                    return None
            L = Layer(name, "text" if (kind == "text" and keep_text) else "pixel", src=img,
                      M=[1, 0, rec.get("left", 0), 0, 1, rec.get("top", 0)])
            if kind == "text" and rec.get("text"):
                t = dict(rec["text"])
                t["color"] = list(t.get("color", (0, 0, 0)))
                t["psd"] = True                  # chưa sửa: dùng nguyên pixel của Photoshop
                L.text = t
            if kind == "smart":
                L.note = "Smart object (đã chuyển thành pixel)"
            L.blend = rec.get("blend", "normal")
        if rec.get("_slot"):
            L.slot = True
        L.visible = bool(rec.get("visible", True))
        L.opacity = float(rec.get("opacity", 1.0) or 0.0) if rec.get("opacity") is not None else 1.0
        L.fill = float(rec.get("fill", 1.0) if rec.get("fill") is not None else 1.0)
        L.clip = bool(rec.get("clip", False))
        L.blend_if = rec.get("blend_if")
        L.effects = [dict(e) for e in (rec.get("effects") or [])]
        m = rec.get("mask")
        mask = None
        if m is not None and m.get("image") is not None and m["image"].size:
            mi = m["image"]
            dflt = m.get("default", 0)
            if m.get("feather"):
                pad = int(m["feather"] * 2) + 2
                mi = cv2.copyMakeBorder(mi, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=dflt)
                mi = cv2.GaussianBlur(mi, (0, 0), max(0.3, m["feather"] / 2.0))
                m = dict(m, left=m["left"] - pad, top=m["top"] - pad)
            if m.get("density") is not None and m["density"] < 1:
                d = m["density"]
                mi = (255 - (255 - mi.astype(np.float32)) * d).astype(np.uint8)
                dflt = int(round(255 - (255 - dflt) * d))
            mask = {"img": mi, "x": m["left"], "y": m["top"], "default": dflt,
                    "enabled": not m.get("disabled", False)}
        vec = rec.get("vector")
        if vec is not None:
            vm = psdlib.rasterize_paths(vec[0], W, H, vec[1])
            mp = rec.get("mask_params") or {}
            if mp.get("vfeather"):
                vm = cv2.GaussianBlur(vm, (0, 0), max(0.3, mp["vfeather"] / 2.0))
            if mp.get("vdensity") is not None and mp["vdensity"] < 1:
                vm = (255 - (255 - vm.astype(np.float32)) * mp["vdensity"]).astype(np.uint8)
            if mask is not None and mask["enabled"]:
                full = _mask_region(mask, 1.0, 0, 0, W, H)
                vm = (vm.astype(np.float32) * full).astype(np.uint8)
            mask = {"img": vm, "x": 0, "y": 0, "default": 0, "enabled": True}
        if mask is not None:
            mask = _trim_mask(mask)
        L.mask = mask
        return L

    layers = [c for c in (conv(r) for r in p.get("layers", [])) if c is not None]
    return layers, (W, H)


def _trim_mask(m):
    """Cắt bớt vùng mask trùng giá trị mặc định cho nhẹ."""
    img = m["img"]
    diff = img != m.get("default", 0)
    if not diff.any():
        return m
    ys, xs = np.nonzero(diff)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    if (y1 - y0) * (x1 - x0) > 0.9 * img.size:
        return m
    return {**m, "img": np.ascontiguousarray(img[y0:y1, x0:x1]), "x": m["x"] + int(x0), "y": m["y"] + int(y0)}


def merged_layer(p, name=None):
    """Toàn bộ PSD (ảnh gộp, đã có hiệu ứng chính xác như Photoshop) thành 1 lớp."""
    img = p.get("merged")
    if img is None:
        lay, _ = from_psd(p)
        tmp = Document(p["width"], p["height"])
        tmp.layers = lay
        img = unpremul_u8(render(tmp))
    return Layer(name or "Mẫu PSD", "pixel", src=img)


def fit_matrix(pw, ph, box, mode="cover"):
    """Ma trận đặt ảnh (pw, ph) vào khung box (x, y, w, h)."""
    bx, by, bw, bh = box
    if mode == "stretch":
        return [bw / pw, 0, bx, 0, bh / ph, by]
    s = max(bw / pw, bh / ph) if mode == "cover" else min(bw / pw, bh / ph)
    return [s, 0, bx + (bw - pw * s) / 2, 0, s, by + (bh - ph * s) / 2]


def xform_mask(m, A):
    """Biến đổi mask (toạ độ tài liệu) theo affine A — chính xác cả khi xoay / lật."""
    img = m["img"]
    if abs(A[0] - 1) < 1e-9 and abs(A[4] - 1) < 1e-9 and abs(A[1]) < 1e-9 and abs(A[3]) < 1e-9 and \
            abs(A[2] - round(A[2])) < 1e-6 and abs(A[5] - round(A[5])) < 1e-6:
        return {**m, "x": m["x"] + int(round(A[2])), "y": m["y"] + int(round(A[5]))}
    T = mat_mul(A, [1, 0, m["x"], 0, 1, m["y"]])
    pts = corners(T, img.shape[1], img.shape[0])
    x0, y0 = int(math.floor(pts[:, 0].min())), int(math.floor(pts[:, 1].min()))
    x1, y1 = int(math.ceil(pts[:, 0].max())), int(math.ceil(pts[:, 1].max()))
    T2 = np.array([[T[0], T[1], T[2] - x0], [T[3], T[4], T[5] - y0]], np.float64)
    sx = math.hypot(A[0], A[3])
    src = img
    if sx < 0.5:
        f = max(sx * 1.5, 1.0 / max(img.shape))
        src = cv2.resize(img, (max(1, int(img.shape[1] * f)), max(1, int(img.shape[0] * f))), interpolation=cv2.INTER_AREA)
        T2[:, 0] *= img.shape[1] / src.shape[1]
        T2[:, 1] *= img.shape[0] / src.shape[0]
    out = cv2.warpAffine(src, T2, (max(1, x1 - x0), max(1, y1 - y0)), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=int(m.get("default", 0)))
    return {**m, "img": out, "x": x0, "y": y0}


def transform_layer(L, A, photo_size=None):
    """Áp affine A (doc -> doc) cho lớp (và mask, khung ảnh, con của nhóm)."""
    if L.is_group:
        for c in L.children:
            transform_layer(c, A, photo_size)
    else:
        L.M = mat_mul(A, L.M)
        if L.box:
            x, y, w, h = L.box
            pts = corners(mat_mul(A, [w, 0, x, 0, h, y]), 1, 1)
            L.box = [float(pts[:, 0].min()), float(pts[:, 1].min()), float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))]
    if L.mask is not None:
        L.mask = xform_mask(L.mask, A)
    L.touch()


def build_from_template(p, pw, ph, mode="psd_canvas", slot=None, fit="cover", as_merged=False):
    """Tạo tài liệu cho ảnh (pw, ph) từ PSD mẫu.
    mode: 'psd_canvas' = canvas theo cỡ PSD, ảnh đặt vào khung `slot` (id lớp) hoặc cả canvas;
          'photo_canvas' = canvas theo cỡ ảnh, mẫu co giãn phủ lên ảnh (fit: cover/contain/stretch)."""
    W, H = p["width"], p["height"]
    if as_merged:
        layers = [merged_layer(p)]
    else:
        layers, _ = from_psd(p)
    photo = Layer("Ảnh (Develop)", "photo")
    if mode == "photo_canvas":
        doc = Document(pw, ph, (pw, ph))
        A = fit_matrix(W, H, (0, 0, pw, ph), fit)
        for L in layers:
            transform_layer(L, A)
        doc.layers = layers + [photo]
    else:
        doc = Document(W, H, (pw, ph))
        slot_layer = None
        if slot is not None:
            for L, _ in Document(1, 1).walk(layers):
                if L.id == slot or (slot == "flag" and getattr(L, "slot", False)):
                    slot_layer = L
        if slot_layer is not None:
            tmp = Document(W, H)
            b = slot_layer.bounds(tmp)
            box = (b[0], b[1], b[2] - b[0], b[3] - b[1]) if b else (0, 0, W, H)
            photo.M = fit_matrix(pw, ph, box, fit)
            photo.box = list(box) if fit == "cover" else None
            # ảnh nằm đúng vị trí lớp khung trong ngăn xếp, lớp khung ẩn đi
            lst = Document(1, 1)
            lst.layers = layers
            cont = lst.container(slot_layer.id)
            idx = cont.index(slot_layer)
            cont.insert(idx, photo)
            slot_layer.visible = False
        else:
            photo.M = fit_matrix(pw, ph, (0, 0, W, H), fit)
            layers.append(photo)
        doc.layers = layers
    doc.source = p.get("_path", "")
    return doc


# ====================================================================== lưu / mở .apd
def doc_path_for(photo_path):
    """Nơi lưu thiết kế của 1 ảnh: <thư mục ảnh>/.autoedit/edit/<tên ảnh>.apd"""
    d, f = os.path.split(os.path.abspath(photo_path))
    return os.path.join(d, ".autoedit", "edit", os.path.splitext(f)[0] + ".apd")


def is_trivial(doc):
    """Tài liệu chỉ có ảnh chính, không đổi gì -> không cần lưu / không ghép khi xuất."""
    if len(doc.layers) != 1 or doc.photo_size is None:
        return False
    P = doc.layers[0]
    return (P.kind == "photo" and (doc.w, doc.h) == tuple(doc.photo_size) and P.visible and P.opacity >= 0.999
            and P.fill >= 0.999 and P.mask is None and not P.effects and P.blend == "normal" and not P.box
            and all(abs(a - b) < 1e-6 for a, b in zip(P.M, [1, 0, 0, 0, 1, 0])))


def _png(img):
    if img.ndim == 3 and img.shape[2] == 4:
        ok, b = cv2.imencode(".png", cv2.cvtColor(img, cv2.COLOR_RGBA2BGRA), [cv2.IMWRITE_PNG_COMPRESSION, 3])
    else:
        ok, b = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    return b.tobytes()


_PNG_CACHE = {}                         # id(mảng) -> (weakref, bytes): lớp không đổi thì khỏi nén lại mỗi lần tự lưu


def _png_cached(img, used=None):
    k = id(img)
    e = _PNG_CACHE.get(k)
    if e is None or e[0]() is not img:
        e = _PNG_CACHE[k] = (weakref.ref(img), _png(img))
    if used is not None:
        used.add(k)
    return e[1]


def encode(doc):
    """Nén sẵn ảnh của mọi lớp (chạy ở luồng nền) để save() ngay sau đó chỉ còn việc ghi file."""
    for L, _ in doc.walk():
        if L.src is not None and L.kind != "photo":
            _png_cached(L.src)
        if L.mask is not None:
            _png_cached(L.mask["img"])


def _unpng(b, rgba=True):
    a = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None:
        return None
    if rgba:
        if a.ndim == 2:
            a = cv2.cvtColor(a, cv2.COLOR_GRAY2BGRA)
        elif a.shape[2] == 3:
            a = cv2.cvtColor(a, cv2.COLOR_BGR2BGRA)
        return cv2.cvtColor(a, cv2.COLOR_BGRA2RGBA)
    return a


def _jsonable(v):
    if isinstance(v, tuple):
        return [_jsonable(x) for x in v]
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items() if not k.startswith("_")}
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    return v


def save(doc, path, cache=True):
    """Ghi tài liệu ra .apd. cache=False khi mảng của lớp còn đang bị sửa tại chỗ (giữa một nét cọ)."""
    files, used = {}, set()

    def png(a):
        return _png_cached(a, used) if cache else _png(a)

    def ser(L):
        d = {k: _jsonable(getattr(L, k)) for k in Layer.FIELDS}
        d["id"] = L.id
        if L.src is not None and L.kind != "photo":
            fn = f"layers/{L.id}.png"
            files[fn] = png(L.src)
            d["src"] = fn
        if L.mask is not None:
            fn = f"masks/{L.id}.png"
            files[fn] = png(L.mask["img"])
            d["mask"] = {k: _jsonable(v) for k, v in L.mask.items() if k != "img"}
            d["mask"]["file"] = fn
        if L.is_group:
            d["children"] = [ser(c) for c in L.children]
        return d

    meta = {"version": 1, "w": doc.w, "h": doc.h, "photo_size": doc.photo_size, "bg": doc.bg,
            "source": doc.source, "guides": doc.guides, "alphas": list(doc.alphas),
            "layers": [ser(L) for L in doc.layers]}
    for i, a in enumerate(doc.alphas.values()):
        files[f"alpha{i}.png"] = _png(a)
    tmp = path + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        z.writestr("doc.json", json.dumps(meta, ensure_ascii=False))
        for fn, b in files.items():
            z.writestr(fn, b)
    disk.replace(tmp, path)
    for k in set(_PNG_CACHE) - used:
        _PNG_CACHE.pop(k, None)


def load(path):
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("doc.json").decode("utf-8"))

        def de(d):
            L = Layer(d.get("name", "Layer"), d.get("kind", "pixel"))
            for k in Layer.FIELDS:
                if k in d:
                    v = d[k]
                    if k in ("fill_color",) and v is not None:
                        v = tuple(v)
                    setattr(L, k, v)
            if d.get("src"):
                L.src = _unpng(z.read(d["src"]))
            if d.get("mask"):
                m = dict(d["mask"])
                m["img"] = _unpng(z.read(m.pop("file")), rgba=False)
                L.mask = m
            if L.kind == "group":
                L.children = [de(c) for c in d.get("children", [])]
            for e in L.effects:
                if "color" in e:
                    e["color"] = tuple(e["color"])
            return L

        doc = Document(meta["w"], meta["h"], meta.get("photo_size"))
        doc.bg = tuple(meta.get("bg") or (255, 255, 255))
        doc.source = meta.get("source", "")
        doc.guides = [(a, float(v)) for a, v in meta.get("guides") or []]
        doc.alphas = {n: _unpng(z.read(f"alpha{i}.png"), False) for i, n in enumerate(meta.get("alphas") or [])}
        doc.layers = [de(d) for d in meta["layers"]]
    return doc


def drop_photo_pixels(d):
    """Bỏ các lớp chứa pixel của riêng một ảnh (nét sửa ảnh, bản pixel của ảnh) trước khi dùng thiết kế cho ảnh khác. Trả số lớp đã bỏ."""
    n = copies = 0

    def go(layers):
        nonlocal n, copies
        for L in list(layers):
            if L.kind == "pixel" and L.auto in ("retouch", "photo_px"):
                n += 1
                copies += L.auto == "photo_px"
                layers.remove(L)
            elif L.is_group:
                go(L.children)
    go(d.layers)
    P = d.photo_layer()
    if copies and P is not None and not any(L.visible for L, _ in d.walk() if L.kind == "photo"):
        P.visible = True                 # bản pixel đã thế chỗ ảnh chính (lớp ảnh bị ẩn)
    return n


def retarget(doc, pw, ph, other=False):
    """Dùng tài liệu (mẫu) cho ảnh khác cỡ (pw, ph): giữ khung ảnh, đặt lại ảnh chính cho vừa. other: ảnh khác hẳn, không chỉ khác cỡ."""
    d = doc.clone()
    if other:
        drop_photo_pixels(d)
    for L, _ in d.walk():
        L.id = next(_uid)
    old = d.photo_size
    d.photo_size = (pw, ph)
    P = d.photo_layer()
    if P is None or not old:
        return d
    subj = [L for L, _ in d.walk() if L.kind == "photo" and L is not P]
    if P.box:
        P.M = fit_matrix(pw, ph, P.box, "cover")
    else:
        # giữ vùng ảnh cũ chiếm trên canvas, phủ (cover) theo tỉ lệ ảnh mới
        pts = corners(P.M, old[0], old[1])
        x0, y0 = pts[:, 0].min(), pts[:, 1].min()
        box = (x0, y0, pts[:, 0].max() - x0, pts[:, 1].max() - y0)
        if d.w == old[0] and d.h == old[1] and abs(box[0]) < 1 and abs(box[1]) < 1:
            # tài liệu theo cỡ ảnh: đổi canvas theo ảnh mới, lớp khác co giãn theo
            A = [pw / d.w, 0, 0, 0, ph / d.h, 0]
            for L in d.layers:
                if L.kind != "photo":
                    transform_layer(L, A)
            d.guides = [(o, v * (A[0] if o == "v" else A[4])) for o, v in d.guides]
            d.alphas = {n: cv2.resize(m, (pw, ph), interpolation=cv2.INTER_LINEAR) for n, m in d.alphas.items()}
            d.w, d.h = pw, ph
            P.M = [1, 0, 0, 0, 1, 0]
        else:
            P.M = fit_matrix(pw, ph, box, "cover")
    for L in subj:                      # bản sao ảnh: theo vị trí ảnh mới; người tách nền: mask tính lại khi có ảnh
        L.M, L.box = list(P.M), (list(P.box) if P.box else None)
        if is_subject(L):
            L.mask = None
        L.touch()
    return d


def psd_dropped(doc):
    """Tên các lớp chỉnh màu Photoshop không có dạng tương đương nên không ghi được vào PSD."""
    return [L.name for L, _ in doc.walk() if L.kind == "adjust" and L.adjust and psd_adjust.build(L.adjust) is None]


def is_subject(L):
    """Lớp ảnh tách người tự động (mask tính lại theo từng ảnh)."""
    a = getattr(L, "auto", None)
    return L.kind == "photo" and (a == "subject" or (isinstance(a, dict) and a.get("type") == "subject"))


def subject_layers(doc):
    """Các lớp tách người chưa có mask (cần tính theo ảnh)."""
    return [L for L, _ in doc.walk() if is_subject(L) and L.mask is None]


def fill_subject_masks(doc, photo, photo_k):
    """Tính mask người cho các lớp tách người còn thiếu. photo: ảnh chính RGB float (cỡ photo_size*photo_k)."""
    todo = subject_layers(doc)
    if not todo:
        return False
    from autoedit.ai import segment
    cache = {}
    for L in todo:
        params = L.auto if isinstance(L.auto, dict) else {}
        key = json.dumps(params, sort_keys=True, default=str)
        if key not in cache:
            cache[key] = segment.matte(photo, params)
        m = cache[key]
        if m is None:
            L.mask = {"img": np.zeros((1, 1), np.uint8), "x": 0, "y": 0, "default": 0, "enabled": True}
            continue
        k = photo_k
        M = [L.M[0] / k, L.M[1] / k, L.M[2], L.M[3] / k, L.M[4] / k, L.M[5]]
        out = cv2.warpAffine(m, np.array([M[0:3], M[3:6]], np.float64), (doc.w, doc.h), flags=cv2.INTER_LINEAR)
        if L.box:
            bx, by, bw, bh = [int(round(v)) for v in L.box]
            keep = np.zeros_like(out)
            keep[max(0, by):max(0, by + bh), max(0, bx):max(0, bx + bw)] = 1
            out *= keep
        L.mask = _trim_mask({"img": out, "x": 0, "y": 0, "default": 0, "enabled": True})
        L.touch()
    return True


# ====================================================================== xuất
def apply_file(rgb, path, bg=None):
    """Pipeline xuất: ảnh đã chỉnh + crop (float RGB) -> ảnh sau khi ghép tài liệu .apd (float RGB)."""
    doc = load(path)
    if not doc.photo_size:
        return rgb
    h, w = rgb.shape[:2]
    pw, ph = doc.photo_size
    if abs(pw / float(ph) - w / float(h)) > 0.005 * (w / float(h)):     # crop đổi tỉ lệ sau khi thiết kế
        doc = retarget(doc, pw, max(1, int(round(pw * h / float(w)))))
    k = w / float(doc.photo_size[0])
    fill_subject_masks(doc, rgb.astype(np.float32), k)
    canvas = render(doc, k, rgb.astype(np.float32), photo_k=k)
    out = to_rgb(canvas, bg or doc.bg)
    clear_cache()
    return out


def export_psd(doc, path, photo=None, photo_k=1.0, bake_effects=True):
    """Xuất tài liệu thành PSD nhiều lớp (pixel). Chữ / hình / màu đặc / hiệu ứng được dựng thành pixel."""
    W, H = doc.w, doc.h
    ctx = RenderContext(1.0, photo, photo_k)

    def mask_of(L):
        m = L.mask if L.mask is not None and L.mask.get("enabled", True) else None
        return {"left": m["x"], "top": m["y"], "image": m["img"], "default": m.get("default", 0)} if m else None

    def conv(L):
        if L.is_group:
            return {"name": L.name, "kind": "group", "visible": L.visible, "opacity": L.opacity, "fill": L.fill,
                    "mask": mask_of(L),
                    "blend": L.blend, "clip": L.clip, "blend_if": L.blend_if,
                    "children": [c for c in (conv(x) for x in L.children) if c]}
        if L.kind == "adjust":
            blocks = psd_adjust.build(L.adjust) if L.adjust else None
            if blocks is None:
                return None
            return {"name": L.name, "kind": "pixel", "visible": L.visible, "opacity": L.opacity, "fill": L.fill,
                    "blend": "normal" if L.blend == "pass" else L.blend, "clip": L.clip, "blocks": blocks,
                    "mask": mask_of(L), "blend_if": L.blend_if if blend_if_active(L.blend_if) else None}
        if bake_effects and any(e.get("enabled", True) for e in L.effects):
            buf = np.zeros((H, W, 4), np.float32)
            tmp = L.clone()
            tmp.opacity, tmp.blend, tmp.clip, tmp.visible = 1.0, "normal", False, True
            tmp.mask, tmp.blend_if, tmp.channels = L.mask, None, None
            draw_layer(buf, tmp, doc, ctx)
            img, x0, y0 = buf, 0, 0
            mask = None
        else:
            r = layer_content(L, doc, ctx, W, H)
            if r is None:
                return None
            img, x0, y0 = r
            if L.fill < 1:
                img = img * L.fill
            mask = mask_of(L)
        u8 = unpremul_u8(img)
        ys, xs = np.nonzero(u8[..., 3])
        if len(xs) == 0:
            return None
        cy0, cy1, cx0, cx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        return {"name": L.name, "kind": "pixel", "visible": L.visible, "opacity": L.opacity,
                "blend": "normal" if L.blend == "pass" else L.blend, "clip": L.clip,
                "left": int(x0 + cx0), "top": int(y0 + cy0), "image": np.ascontiguousarray(u8[cy0:cy1, cx0:cx1]),
                "mask": mask, "blend_if": L.blend_if if blend_if_active(L.blend_if) else None}

    layers = [c for c in (conv(L) for L in doc.layers) if c]
    merged = unpremul_u8(render(doc, 1.0, photo, photo_k))
    psdlib.write(path, W, H, layers, merged)

