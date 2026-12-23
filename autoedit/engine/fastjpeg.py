"""Đọc ảnh siêu nhanh kiểu Photo Mechanic: dùng ảnh nhúng sẵn trong file JPG của máy ảnh.

- Thumbnail: ảnh EXIF nhúng (~160x120, vài KB) — chỉ đọc phần đầu file, không giải mã ảnh lớn.
- Preview: ảnh xem trước MPF nhúng (Sony/Canon/Nikon... thường 1616–1920px) — giải mã ~10ms thay vì
  giải mã cả ảnh 24MP.
Không có ảnh nhúng -> trả về None để nơi gọi giải mã thu nhỏ bằng DCT (fast_load) như cũ.
"""
from __future__ import annotations

import io
import struct

from PIL import Image, ImageOps

from autoedit.engine import core, native, raw

HEAD = 256 * 1024
_TRANSPOSE = {2: Image.FLIP_LEFT_RIGHT, 3: Image.ROTATE_180, 4: Image.FLIP_TOP_BOTTOM, 5: Image.TRANSPOSE,
              6: Image.ROTATE_270, 7: Image.TRANSVERSE, 8: Image.ROTATE_90}


def _parse_tiff(tiff):
    """-> (orientation, (offset, length) của ảnh thumbnail IFD1 hoặc None)."""
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return 1, None
    e = "<" if tiff[:2] == b"II" else ">"

    def u16(o):
        return struct.unpack_from(e + "H", tiff, o)[0]

    def u32(o):
        return struct.unpack_from(e + "I", tiff, o)[0]
    try:
        ifd0 = u32(4)
        n = u16(ifd0)
        orient = 1
        for k in range(n):
            o = ifd0 + 2 + 12 * k
            if u16(o) == 0x0112:
                orient = u16(o + 8)
        ifd1 = u32(ifd0 + 2 + 12 * n)
        if not ifd1 or ifd1 + 2 > len(tiff):
            return orient, None
        off = ln = None
        for k in range(u16(ifd1)):
            o = ifd1 + 2 + 12 * k
            tag = u16(o)
            if tag in (0x0201, 0x0202):
                typ = u16(o + 2)
                v = u32(o + 8) if typ == 4 else u16(o + 8)
                if tag == 0x0201:
                    off = v
                else:
                    ln = v
        if off and ln and off + ln <= len(tiff):
            return orient, (off, ln)
        return orient, None
    except struct.error:
        return 1, None


def read_head(path):
    with open(path, "rb") as f:
        return f.read(HEAD)


def exif_info(head):
    """Tìm APP1 Exif ở đầu file JPG -> (orientation, bytes thumbnail hoặc None)."""
    if head[:2] != b"\xff\xd8":
        return 1, None
    i = 2
    while i + 4 <= len(head):
        if head[i] != 0xFF:
            return 1, None
        m = head[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        ln = int.from_bytes(head[i + 2:i + 4], "big")
        if m == 0xE1 and head[i + 4:i + 10] == b"Exif\x00\x00":
            tiff = head[i + 10:i + 2 + ln]
            orient, th = _parse_tiff(tiff)
            data = tiff[th[0]:th[0] + th[1]] if th else None
            return orient, (data if data and data[:2] == b"\xff\xd8" else None)
        if m == 0xDA:
            break
        i += 2 + ln
    return 1, None


def _strip_bars(im):
    """Bỏ viền đen trên/dưới (thumbnail 160x120 của ảnh 3:2 thường có viền)."""
    g = im.convert("L")
    w, h = g.size
    px = g.load()

    def dark_row(y):
        return sum(px[x, y] for x in range(0, w, 4)) / len(range(0, w, 4)) < 10
    top = 0
    while top < h // 4 and dark_row(top):
        top += 1
    bot = h
    while bot > h - h // 4 and dark_row(bot - 1):
        bot -= 1
    if top > 1 or bot < h - 1:
        return im.crop((0, top, w, bot))
    return im


def _middle(im, w, h):
    """Phần giữa của thumbnail theo tỉ lệ ảnh gốc: bỏ viền đen máy ảnh thêm cho đủ khung 4:3."""
    k = min(im.width / w, im.height / h)
    x, y = round((im.width - w * k) / 2), round((im.height - h * k) / 2)
    return im.crop((x, y, im.width - x, im.height - y)) if max(x, y) > 1 else im


def _turn(im, orient):
    t = _TRANSPOSE.get(orient)
    return im.transpose(t) if t is not None else im


def _camera_view(path, kind, side):
    """Ảnh xem trước máy ảnh nhúng trong JPG, còn đúng khung hình của ảnh gốc: (ảnh chưa giải mã, mã xoay) hoặc None.
    Ảnh đã cắt bằng phần mềm khác có khi vẫn giữ ảnh xem trước cũ: tỉ lệ khung khác nhau thì không dùng."""
    got = native.embedded(path, kind)
    if not got:
        return None
    data, orient, (w, h) = got
    im = Image.open(io.BytesIO(data))
    if max(im.size) < side or not h or abs(im.width / im.height / (w / h) - 1) > .02:
        return None
    return im, orient


def sharp_thumb(path, side):
    """Thumbnail nét cạnh dài khoảng `side`: thu nhỏ từ ảnh xem trước máy ảnh nhúng trong JPG (vài ms), không có thì từ ảnh gốc."""
    im = None
    if native.LIB is not None and not raw.is_raw(path):
        try:
            got = _camera_view(path, native.SMALL, side)
            if got:
                got[0].draft("RGB", (side, side))
                im = _turn(got[0].convert("RGB"), got[1])
        except Exception:  # noqa: BLE001  (ảnh nhúng hỏng: dùng ảnh gốc)
            im = None
    if im is None:
        im = core.fast_load(path, side)
    im.thumbnail((side, side))
    return im


def embedded_thumb(path, min_side=120):
    """Thumbnail EXIF đã xoay đúng chiều, hoặc None."""
    if raw.is_raw(path):
        return None                      # ảnh nhúng của RAW lớn, thu nhỏ ngay khi giải mã: xem core.fast_load
    try:
        size = None
        if native.LIB is not None:
            data, orient, size = native.embedded(path, native.THUMB) or (None, 1, None)
        else:
            orient, data = exif_info(read_head(path))
        if not data:
            return None
        im = Image.open(io.BytesIO(data))
        im.load()
        if max(im.size) < min_side:
            return None
        im = im.convert("RGB")
        return _turn(_middle(im, *size) if size and all(size) else _strip_bars(im), orient)
    except Exception:  # noqa: BLE001
        return None


def embedded_preview(path, min_side=1000):
    """Ảnh xem trước MPF nhúng (khung thứ 2 của file MPO/JPG) đã xoay đúng chiều, hoặc None. RAW: JPG nhúng thu nhỏ."""
    try:
        if raw.is_raw(path):
            return raw.preview(path, max(min_side, 1100))
        if native.LIB is not None:
            got = _camera_view(path, native.LARGE, min_side)
            return got and _turn(got[0].convert("RGB"), got[1])
        with Image.open(path) as im:
            if not any("Large Thumbnail" in e["Attribute"]["MPType"] for e in (getattr(im, "mpinfo", None) or {}).get(0xB002, ())[1:2]):
                return None
            orient, ratio = im.getexif().get(0x0112, 1), im.width / im.height
            im.seek(1)
            if max(im.size) < min_side or abs(im.width / im.height / ratio - 1) > .02:
                return None
            return _turn(im.convert("RGB"), orient)
    except Exception:  # noqa: BLE001
        return None


def full_size(path):
    """Kích thước ảnh đã xoay (không giải mã)."""
    with raw.header(path) as im:
        w, h = im.size
        if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):
            w, h = h, w
        return w, h


__all__ = ["embedded_thumb", "embedded_preview", "exif_info", "full_size", "ImageOps"]
