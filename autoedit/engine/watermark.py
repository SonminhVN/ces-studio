"""Watermark kiểu Watermark Editor của Lightroom Classic (phần xử lý, không Qt — chạy được ở tiến trình xuất).

Một watermark là dict `spec` (khoá xem DEFAULT):
  style "text"  : chữ (nhiều dòng), font (family + style), căn lề, màu, bóng đổ (opacity / offset / radius / angle)
  style "graphic": ảnh PNG (giữ nền trong suốt) hoặc JPG; image "@logo" = logo CES trong Cài đặt
  hiệu ứng chung : opacity, size (proportional % bề rộng ảnh | fit | fill), inset ngang / dọc (% cạnh ảnh),
                   anchor 9 điểm (tl tc tr / ml mc mr / bl bc br), rotate (0 / 90 / 180 / 270 độ, theo chiều kim đồng hồ)
apply(rgb, spec) -> (ảnh đã gắn, khung (x, y, w, h)).
"""
from __future__ import annotations

import functools
import glob
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT = {
    "style": "graphic",          # text | graphic
    # graphic
    "image": "@logo",
    # text
    "text": "© Ban điều hành Thể thao Nhân văn CES",
    "font": "",                  # tên họ font (family); trống = font mặc định của máy
    "font_style": "Bold",
    "align": "center",           # left | center | right
    "color": "#ffffff",
    "shadow_on": True,
    "shadow_opacity": 80,        # %
    "shadow_offset": 10,         # 0..100 (tỉ lệ theo cỡ chữ)
    "shadow_radius": 20,         # 0..100 (độ nhoè, tỉ lệ theo cỡ chữ)
    "shadow_angle": -90,         # độ; -90 = bóng đổ thẳng xuống
    # hiệu ứng
    "opacity": 100,              # %
    "size_mode": "proportional",  # proportional | fit | fill
    "size": 17,                  # % bề rộng ảnh (proportional)
    "inset_h": 3,                # % bề rộng ảnh
    "inset_v": 3,                # % chiều cao ảnh
    "anchor": "tc",
    "rotate": 0,
}
ANCHORS = ["tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br"]
# Watermark có sẵn (ngoài "Logo CES theo Cài đặt" = cách gắn logo cũ, khoá "auto" trong thiết lập xuất)
BUILTIN = {
    "Bản quyền đơn giản (chữ)": {"style": "text", "text": "© Ban điều hành Thể thao Nhân văn CES", "font_style": "Regular", "size": 18,
                                 "anchor": "br", "inset_h": 2, "inset_v": 2, "opacity": 85},
    "Logo CES góc dưới phải": {"style": "graphic", "image": "@logo", "size": 12, "anchor": "br",
                               "inset_h": 2.5, "inset_v": 2.5},
}
TEXT_BASE = 160                  # cỡ chữ dựng gốc (px) trước khi co theo ảnh


def spec_of(spec):
    out = dict(DEFAULT)
    out.update({k: v for k, v in (spec or {}).items() if k in DEFAULT})
    return out


def from_logo_cfg(logo_cfg):
    """Watermark tương đương cài đặt logo cũ (cfg["logo"]) — dùng làm điểm khởi đầu trong Watermark Editor."""
    pos = (logo_cfg or {}).get("position", "top-center")
    if pos == "center":
        anchor = "mc"
    else:
        v, _, h = pos.partition("-")
        anchor = {"top": "t", "bottom": "b"}.get(v, "t") + {"left": "l", "center": "c", "right": "r"}.get(h, "c")
    m = float((logo_cfg or {}).get("margin_ratio", 0.03)) * 100
    return spec_of({"style": "graphic", "image": "@logo", "size": float(logo_cfg.get("width_ratio", 0.17)) * 100,
                    "inset_h": m, "inset_v": m, "anchor": anchor,
                    "opacity": float(logo_cfg.get("opacity", 1.0)) * 100})


# ------------------------------------------------------------------ font
def font_dirs():
    if sys.platform == "win32":
        d = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
        if os.environ.get("LOCALAPPDATA"):
            d.append(os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts"))
        return d
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts")]


@functools.lru_cache(maxsize=1)
def font_index():
    """{family: {style: đường dẫn}} các font TrueType / OpenType trên máy (quét 1 lần)."""
    idx = {}
    for d in font_dirs():
        for ext in ("ttf", "otf", "ttc", "TTF", "OTF", "TTC"):
            for p in glob.glob(os.path.join(d, "**", f"*.{ext}"), recursive=True):
                try:
                    fam, sty = ImageFont.truetype(p, 12).getname()
                except Exception:  # noqa: BLE001  (font hỏng / định dạng lạ)
                    continue
                if fam:
                    idx.setdefault(fam, {}).setdefault(sty or "Regular", p)
    return dict(sorted(idx.items(), key=lambda kv: kv[0].lower()))


FALLBACK_FAMILIES = ("Segoe UI", "Arial", "Roboto", "Inter", "DejaVu Sans", "Liberation Sans", "FreeSans")


def resolve_font(family, style, size):
    idx = font_index()
    fams = ([family] if family else []) + [f for f in FALLBACK_FAMILIES if f != family]
    for fam in fams:
        styles = idx.get(fam)
        if not styles:
            continue
        path = styles.get(style) or styles.get("Regular") or styles.get("Book") or next(iter(styles.values()))
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:                     # Pillow cũ
        return ImageFont.load_default()


# ------------------------------------------------------------------ dựng watermark (RGBA float 0..1)
@functools.lru_cache(maxsize=8)
def _load_graphic(path, mtime):
    with Image.open(path) as im:
        im = im.convert("RGBA")
    return np.asarray(im, np.float32) / 255.0


def _hex(c):
    c = (c or "#ffffff").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return (1.0, 1.0, 1.0)


def _text_mark(s):
    """Vẽ watermark chữ thành ảnh trong suốt."""
    text = (s.get("text") or "").rstrip()
    if not text:
        return None
    font = resolve_font(s.get("font"), s.get("font_style"), TEXT_BASE)
    probe = ImageDraw.Draw(Image.new("L", (8, 8)))
    sp = int(TEXT_BASE * 0.15)
    x0, y0, x1, y1 = probe.multiline_textbbox((0, 0), text, font=font, align=s["align"], spacing=sp)
    x0, y0 = int(math.floor(x0)), int(math.floor(y0))
    tw, th = int(math.ceil(x1)) - x0, int(math.ceil(y1)) - y0
    off = s["shadow_offset"] / 100.0 * TEXT_BASE * 0.25 if s["shadow_on"] else 0.0
    blur = s["shadow_radius"] / 100.0 * TEXT_BASE * 0.10 if s["shadow_on"] else 0.0
    pad = int(math.ceil(off + 3 * blur)) + 2
    W, H = tw + 2 * pad, th + 2 * pad
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).multiline_text((pad - x0, pad - y0), text, font=font, fill=255, align=s["align"], spacing=sp)
    a = np.asarray(m, np.float32) / 255.0
    col = np.array(_hex(s["color"]), np.float32)
    rgb = np.empty((H, W, 3), np.float32)
    rgb[:] = col
    if s["shadow_on"] and s["shadow_opacity"] > 0:
        ang = math.radians(s["shadow_angle"])
        dx, dy = off * math.cos(ang), -off * math.sin(ang)
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        sh = cv2.warpAffine(a, M, (W, H))
        if blur > 0.3:
            sh = cv2.GaussianBlur(sh, (0, 0), blur)
        sh = sh * (s["shadow_opacity"] / 100.0)
        out_a = a + sh * (1 - a)                  # chữ đè lên bóng (bóng màu đen)
        rgb = rgb * (a / np.maximum(out_a, 1e-6))[..., None]
        a = out_a
    return np.dstack([rgb, a])


def build_mark(spec, logo_path=None):
    """Watermark ở cỡ gốc (RGBA float), đã xoay. None nếu không có gì để gắn."""
    s = spec_of(spec)
    if s["style"] == "text":
        mark = _text_mark(s)
    else:
        p = logo_path if s["image"] in ("", "@logo") else s["image"]
        if not p or not os.path.isfile(p):
            return None
        mark = _load_graphic(p, os.path.getmtime(p))
    if mark is None:
        return None
    k = int(s["rotate"]) // 90 % 4
    if k:
        mark = np.ascontiguousarray(np.rot90(mark, -k))     # theo chiều kim đồng hồ
    return mark


def place(img_w, img_h, mark_w, mark_h, spec):
    """-> (x, y, w, h) của watermark trên ảnh img_w x img_h."""
    s = spec_of(spec)
    mode = s["size_mode"]
    if mode == "fit":
        f = min(img_w / mark_w, img_h / mark_h)
    elif mode == "fill":
        f = max(img_w / mark_w, img_h / mark_h)
    else:
        f = max(1e-4, s["size"] / 100.0) * img_w / mark_w
        if mark_h * f > img_h:                  # không cao quá ảnh
            f = img_h / mark_h
    w, h = max(1, round(mark_w * f)), max(1, round(mark_h * f))
    ih, iv = s["inset_h"] / 100.0 * img_w, s["inset_v"] / 100.0 * img_h
    a = s["anchor"] if s["anchor"] in ANCHORS else "tc"
    x = {"l": ih, "c": (img_w - w) / 2, "r": img_w - w - ih}[a[1]]
    y = {"t": iv, "m": (img_h - h) / 2, "b": img_h - h - iv}[a[0]]
    return int(round(x)), int(round(y)), w, h


def apply(rgb, spec, logo_path=None, own=False):
    """Gắn watermark lên rgb (float 0..1). -> (ảnh mới, (x, y, w, h)) hoặc (rgb, None) nếu không có gì."""
    mark = build_mark(spec, logo_path)
    if mark is None:
        return rgb, None
    s = spec_of(spec)
    H, W = rgb.shape[:2]
    x, y, w, h = place(W, H, mark.shape[1], mark.shape[0], s)
    interp = cv2.INTER_AREA if w < mark.shape[1] else cv2.INTER_CUBIC
    mk = np.clip(cv2.resize(mark, (w, h), interpolation=interp), 0, 1)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return rgb, (x, y, w, h)
    part = mk[y0 - y:y1 - y, x0 - x:x1 - x]
    alpha = part[..., 3:4] * (s["opacity"] / 100.0)
    out = rgb if own else rgb.copy()
    roi = out[y0:y1, x0:x1]
    out[y0:y1, x0:x1] = roi * (1 - alpha) + part[..., :3] * alpha
    return out, (x, y, w, h)
