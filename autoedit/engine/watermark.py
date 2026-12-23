"""Watermark kiểu Watermark Editor của Lightroom Classic (phần xử lý, không Qt — chạy được ở tiến trình xuất).

Một watermark là dict `spec` (khoá xem DEFAULT):
  style "text"  : chữ (nhiều dòng), font (family + style), căn lề, màu, bóng đổ (opacity / offset / radius / angle)
  style "graphic": ảnh PNG (giữ nền trong suốt) hoặc JPG; image "@logo" = logo CES trong Cài đặt
  hiệu ứng chung : opacity, blend (cách hoà vào ảnh), size (proportional % cạnh ảnh chọn ở size_by, hoặc px | fit | fill),
                   inset ngang / dọc (% cạnh ảnh hoặc px), anchor 9 điểm (tl tc tr / ml mc mr / bl bc br) hoặc "free" (tâm đặt ở
                   pos_x, pos_y % ảnh), rotate (0 / 90 / 180 / 270 độ) cộng angle (độ, tuỳ ý), đều theo chiều kim đồng hồ
  lặp kín ảnh    : tile, tile_gap (khoảng hở, % cỡ watermark), tile_shift (hàng chẵn lệch nửa bước)
  chọn theo ảnh  : image_tall (logo riêng cho ảnh dọc), image_bright (logo riêng cho chỗ nền sáng); trống = dùng image
  nhiều cái      : more = danh sách spec gắn thêm, lần lượt từ dưới lên
apply(rgb, spec) -> (ảnh đã gắn, khung (x, y, w, h) của cái đầu tiên).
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
    "blend": "normal",
    "size_by": "width",          # width | height | long | short: % của cạnh nào
    "unit": "%",                 # % | px, cho size và inset
    "pos_x": 50.0, "pos_y": 50.0,
    "angle": 0.0,
    "tile": False, "tile_gap": 60, "tile_shift": True,
    "image_tall": "", "image_bright": "",
    "more": [],
}
ANCHORS = ["tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br"]
# Watermark có sẵn (ngoài "Logo CES theo Cài đặt" = cách gắn logo cũ, khoá "auto" trong thiết lập xuất)
BUILTIN = {
    "Bản quyền đơn giản (chữ)": {"style": "text", "text": "© Ban điều hành Thể thao Nhân văn CES", "font_style": "Regular", "size": 18,
                                 "anchor": "br", "inset_h": 2, "inset_v": 2, "opacity": 85},
    "Logo CES góc dưới phải": {"style": "graphic", "image": "@logo", "size": 12, "anchor": "br",
                               "inset_h": 2.5, "inset_v": 2.5},
}
# Cách hoà màu logo m vào nền b (cả hai 0..1)
BLENDS = {
    "normal": ("Bình thường", None),
    "multiply": ("Làm tối (Multiply)", lambda b, m: b * m),
    "screen": ("Làm sáng (Screen)", lambda b, m: 1 - (1 - b) * (1 - m)),
    "overlay": ("Overlay", lambda b, m: np.where(b < .5, 2 * b * m, 1 - 2 * (1 - b) * (1 - m))),
    "soft": ("Soft Light", lambda b, m: (1 - 2 * m) * b * b + 2 * m * b),
}
BRIGHT = 0.62                    # nền dưới logo sáng hơn mức này thì dùng image_bright
MAX_TILES = 4000                 # logo quá nhỏ mà lặp kín ảnh lớn: tăng khoảng hở thay vì chạy mãi
TEXT_BASE = 160                  # cỡ chữ dựng gốc (px) trước khi co theo ảnh


def spec_of(spec):
    out = dict(DEFAULT)
    out.update({k: v for k, v in (spec or {}).items() if k in DEFAULT})
    return out


def scaled(spec, k):
    """Bộ watermark cho ảnh xem thử nhỏ bằng `k` lần ảnh thật: cỡ và khoảng cách tính bằng px phải nhỏ theo."""
    s = spec_of(spec)
    if s["unit"] == "px":
        s.update({key: s[key] * k for key in ("size", "inset_h", "inset_v")})
    s["more"] = [scaled(m, k) for m in s["more"]]
    return s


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


def build_mark(spec, logo_path=None, image=None):
    """Watermark ở cỡ gốc (RGBA float), đã xoay theo `rotate`. image: logo dùng thay cho spec["image"]. None nếu không có gì để gắn."""
    s = spec_of(spec)
    if s["style"] == "text":
        mark = _text_mark(s)
    else:
        image = image or s["image"]
        p = logo_path if image in ("", "@logo") else image
        if not p or not os.path.isfile(p):
            return None
        mark = _load_graphic(p, os.path.getmtime(p))
    if mark is None:
        return None
    k = int(s["rotate"]) // 90 % 4
    if k:
        mark = np.ascontiguousarray(np.rot90(mark, -k))     # theo chiều kim đồng hồ
    return mark


def _turned(w, h, angle):
    """Khung bao của hình w x h sau khi xoay `angle` độ."""
    if not angle % 360:
        return w, h
    c, s = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
    return w * c + h * s, w * s + h * c


def _scale(img_w, img_h, mark_w, mark_h, s):
    """Hệ số phóng watermark. Cỡ tính trước khi xoay `angle`, nên kéo thanh xoay thì logo không to nhỏ theo."""
    if s["size_mode"] in ("fit", "fill"):
        bw, bh = _turned(mark_w, mark_h, s["angle"])
        return (min if s["size_mode"] == "fit" else max)(img_w / bw, img_h / bh)
    side = {"width": img_w, "height": img_h, "long": max(img_w, img_h), "short": min(img_w, img_h)}.get(s["size_by"], img_w)
    want = s["size"] if s["unit"] == "px" else max(1e-4, s["size"] / 100.0) * side
    f = max(1.0, want) / (mark_h if s["size_by"] == "height" else mark_w)
    return img_h / mark_h if mark_h * f > img_h else f                   # không cao quá ảnh


def place(img_w, img_h, mark_w, mark_h, spec):
    """-> (x, y, w, h) khung của watermark trên ảnh img_w x img_h."""
    s = spec_of(spec)
    f = _scale(img_w, img_h, mark_w, mark_h, s)
    w, h = _turned(mark_w * f, mark_h * f, s["angle"])
    w, h = max(1, round(w)), max(1, round(h))
    if s["anchor"] == "free":
        return round(s["pos_x"] / 100.0 * img_w - w / 2), round(s["pos_y"] / 100.0 * img_h - h / 2), w, h
    px = s["unit"] == "px"
    ih, iv = (s["inset_h"], s["inset_v"]) if px else (s["inset_h"] / 100.0 * img_w, s["inset_v"] / 100.0 * img_h)
    a = s["anchor"] if s["anchor"] in ANCHORS else "tc"
    x = {"l": ih, "c": (img_w - w) / 2, "r": img_w - w - ih}[a[1]]
    y = {"t": iv, "m": (img_h - h) / 2, "b": img_h - h - iv}[a[0]]
    return int(round(x)), int(round(y)), w, h


def _fitted(mark, img_w, img_h, w, h, s):
    """Watermark ở đúng cỡ gắn lên ảnh, đã xoay `angle`."""
    if not s["angle"] % 360:
        interp = cv2.INTER_AREA if w < mark.shape[1] else cv2.INTER_CUBIC
        return np.clip(cv2.resize(mark, (w, h), interpolation=interp), 0, 1)
    f = _scale(img_w, img_h, mark.shape[1], mark.shape[0], s)
    size = max(1, round(mark.shape[1] * f)), max(1, round(mark.shape[0] * f))
    m = np.dstack([mark[..., :3] * mark[..., 3:4], mark[..., 3]])        # nhân trước với độ trong: mép xoay không bị viền đen
    m = cv2.resize(m, size, interpolation=cv2.INTER_AREA if size[0] < mark.shape[1] else cv2.INTER_CUBIC)
    M = cv2.getRotationMatrix2D(((size[0] - 1) / 2, (size[1] - 1) / 2), -s["angle"], 1.0)
    M[:, 2] += (w - size[0]) / 2, (h - size[1]) / 2
    m = np.clip(cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR), 0, 1)
    m[..., :3] = np.clip(m[..., :3] / np.maximum(m[..., 3:4], 1e-4), 0, 1)
    return m


def _spots(img_w, img_h, x, y, w, h, s):
    """Các chỗ gắn (góc trên trái). Lặp kín ảnh thì lưới đi qua đúng chỗ của cái đầu tiên. w, h: cỡ chưa làm tròn, để sai số không dồn
    lại qua từng ô."""
    if not s["tile"]:
        return [(x, y)]
    gap = max(0.0, s["tile_gap"] / 100.0)
    dx, dy = w * (1 + gap), h * (1 + gap)
    more = math.sqrt(max(1.0, (img_w / dx + 2) * (img_h / dy + 2) / MAX_TILES))
    dx, dy = dx * more, dy * more
    out = []
    for j in range(math.floor(-(y + h) / dy), math.ceil((img_h - y) / dy) + 1):
        x0 = x + (dx / 2 if s["tile_shift"] and j % 2 else 0)
        for i in range(math.floor(-(x0 + w) / dx), math.ceil((img_w - x0) / dx) + 1):
            out.append((round(x0 + i * dx), round(y + j * dy)))
    return out


def _put(out, mk, x, y, s):
    """Gắn một cái vào `out`, phần thò ra ngoài ảnh thì bỏ."""
    H, W = out.shape[:2]
    h, w = mk.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    part = mk[y0 - y:y1 - y, x0 - x:x1 - x]
    alpha = part[..., 3:4] * (s["opacity"] / 100.0)
    roi, col = out[y0:y1, x0:x1], part[..., :3]
    how = BLENDS.get(s["blend"], BLENDS["normal"])[1]
    if how:
        col = np.clip(how(np.clip(roi, 0, 1), col), 0, 1)
    out[y0:y1, x0:x1] = roi * (1 - alpha) + col * alpha


def _behind(rgb, x, y, w, h):
    """Độ sáng của ảnh ngay dưới watermark."""
    H, W = rgb.shape[:2]
    part = rgb[max(0, y):min(H, y + h), max(0, x):min(W, x + w)]
    part = part[::max(1, part.shape[0] // 64), ::max(1, part.shape[1] // 64)]
    return float((np.clip(part, 0, 1) @ np.float32([.299, .587, .114])).mean()) if part.size else 0.0


def _one(out, s, logo_path):
    """Gắn một watermark vào `out`. -> khung, None nếu không có gì để gắn."""
    H, W = out.shape[:2]
    mark = build_mark(s, logo_path, s["image_tall"]) if s["image_tall"] and H > W else None
    if mark is None:                                                     # không khai logo ảnh dọc, hoặc file đã mất
        mark = build_mark(s, logo_path)
    if mark is None:
        return None
    x, y, w, h = place(W, H, mark.shape[1], mark.shape[0], s)
    if s["style"] == "graphic" and s["image_bright"] and _behind(out, x, y, w, h) > BRIGHT:
        other = build_mark(s, logo_path, s["image_bright"])
        if other is not None:
            mark = other
            x, y, w, h = place(W, H, mark.shape[1], mark.shape[0], s)
    mk = _fitted(mark, W, H, w, h, s)
    f = _scale(W, H, mark.shape[1], mark.shape[0], s)
    for tx, ty in _spots(W, H, x, y, *_turned(mark.shape[1] * f, mark.shape[0] * f, s["angle"]), s):
        _put(out, mk, tx, ty, s)
    return x, y, w, h


def put(out, spec, logo_path=None):
    """Gắn mọi watermark thẳng vào `out`. -> khung từng cái, None ở chỗ không có gì để gắn."""
    s = spec_of(spec)
    return [_one(out, spec_of(x), logo_path) for x in (s, *s["more"])]


def apply(rgb, spec, logo_path=None, own=False):
    """Gắn watermark lên rgb (float 0..1). -> (ảnh mới, (x, y, w, h)) hoặc (rgb, None) nếu không có gì."""
    out = rgb if own else rgb.copy()
    boxes = [b for b in put(out, spec, logo_path) if b]
    return (out, boxes[0]) if boxes else (rgb, None)
