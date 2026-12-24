"""Thiết lập xuất ảnh kiểu Export của Lightroom Classic (phần xử lý, không Qt).

Một dict `es` (export settings) mô tả: nơi lưu, đặt tên, định dạng / chất lượng / giới hạn dung lượng, kích thước,
làm nét khi xuất, metadata, logo, việc sau khi xuất. pipeline.export_job đọc `job["export"]` = es.
Giao diện: tab Export (ui/export/). Thiết lập lần cuối lưu ở config.json, mục "export".
"""
from __future__ import annotations

import io
import os
import re
import struct
import time
import zlib

import cv2
import numpy as np
from PIL import Image, PngImagePlugin, TiffImagePlugin, features

from autoedit import disk
from autoedit.engine import develop
from autoedit.engine import icc as iccs
from autoedit.engine import raw
from autoedit.library import naming

EXPORT_DEFAULTS = {
    # Export Location
    "location": "default",          # default (thư mục xuất trong Cài đặt) | folder | same (cạnh ảnh gốc) | desktop
    "folder": "",
    "subfolder_on": False,
    "subfolder": "",
    "existing": "ask",              # ask | unique (đặt tên mới) | overwrite | skip
    # File Naming
    "rename_on": False,
    "rename": "filename",           # filename | custom_seq | custom_n_of | date_filename | filename_seq | custom | template
    "custom": "",
    "template": "{ngay}_{chu}_{so}",   # biến: xem NAME_VARS
    "start": 1,
    "ext_case": "lower",            # lower | upper
    # File Settings
    "format": "jpg",                # jpg | webp | avif | png | tif
    "quality": 95,
    "chroma": "auto",               # JPG: auto (chất lượng >= 90 giữ đủ màu) | 444 | 420
    "progressive": False,           # JPG hiện dần khi mở trên web
    "bits": 8,                      # PNG, TIFF: 8 | 16 bit mỗi kênh
    "tif_comp": "lzw",              # none | lzw | zip
    "colorspace": "same",           # same (như ảnh gốc, thường là sRGB) | srgb | adobe | p3
    "limit_on": False,
    "limit_kb": 1000,
    # Image Sizing
    "resize_on": False,
    "resize_mode": "long",          # long | short | wh | mp | pct
    "resize_w": 2048,
    "resize_h": 2048,
    "resize_mp": 12.0,
    "resize_pct": 50,
    "no_enlarge": True,
    "ppi": 300,
    # Output Sharpening
    "sharpen_on": False,
    "sharpen_for": "screen",        # screen | matte | glossy
    "sharpen_amount": "standard",   # low | standard | high
    # Metadata
    "metadata": "all",              # all | copyright | none
    "strip_gps": False,
    "strip_person": False,          # bỏ tên người (Artist, chủ máy, tác giả)
    "strip_caption": False,         # bỏ caption, tiêu đề, từ khoá, địa điểm
    "artist": "",                   # ghi vào mọi ảnh xuất (trống = giữ như ảnh gốc)
    "copyright": "",
    # Nội dung ảnh
    "use_edit": True,               # chỉnh màu, retouch, khử nháy ở Culling / Develop / Retouch
    "use_sdn": True,                # Smart Denoise; tắt: xuất ngay, không chờ khử nhiễu (thiết lập của ảnh giữ nguyên)
    "use_crop": True,
    "use_design": True,             # khung / lớp thiết kế của tab Edit
    # Watermarking
    "watermark_on": True,
    "watermark": "auto",            # auto (logo CES theo Cài đặt) | tên watermark có sẵn / của tôi (engine/watermark.py)
    # Retouch (engine/retouch.for_export)
    "retouch_on": False,
    "retouch_tools": ("rt_heal", "rt_db", "rt_vol"),
    "retouch": {},                  # khoá rt_* đặt ở tab Retouch; trống = mức Tự nhiên
    "retouch_keep": True,           # ảnh đã retouch riêng thì giữ thiết lập riêng
    # Post-Processing
    "after": "nothing",             # nothing | explorer | app (mở bằng ứng dụng khác)
    "app_path": "",
    "beep": False,
    "ftp": False,
}

RENAME_TEMPLATES = [
    ("filename", "Tên gốc (Filename)"),
    ("filename_seq", "Tên gốc - số thứ tự (Filename - Sequence)"),
    ("custom_seq", "Tên tuỳ chọn - số thứ tự (Custom Name - Sequence)"),
    ("custom_n_of", "Tên tuỳ chọn (x / tổng) (Custom Name (x of y))"),
    ("date_filename", "Ngày - tên gốc (Date - Filename)"),
    ("custom", "Tên tuỳ chọn (Custom Name)"),
    ("template", "Tự ghép mẫu tên (Template)"),
]
NAME_VARS = [("{ten}", "tên gốc"), ("{chu}", "chữ ở ô Custom Text"), ("{so}", "số thứ tự"), ("{so4}", "số thứ tự đủ 4 chữ số"),
             ("{tong}", "tổng số ảnh"), ("{ngay}", "ngày chụp, 20250501"), ("{nam}", "năm chụp"), ("{thang}", "tháng chụp"),
             ("{ngaythang}", "ngày trong tháng"), ("{gio}", "giờ chụp, 193005"), ("{may}", "máy ảnh"), ("{rong}", "bề rộng ảnh gốc"),
             ("{cao}", "chiều cao ảnh gốc")]
EXT = {"jpg": ".jpg", "webp": ".webp", "avif": ".avif", "png": ".png", "tif": ".tif"}
FORMATS = [("jpg", "JPEG"), ("webp", "WebP (nhẹ hơn JPEG, cho web)")] + \
    ([("avif", "AVIF (nhẹ nhất, trình duyệt mới)")] if features.check("avif") else []) + [("png", "PNG"), ("tif", "TIFF")]
LOSSY = ("jpg", "webp", "avif")

# Có sẵn (giống "Lightroom Presets"): chỉ các mục khác mặc định
BUILTIN_PRESETS = {
    "JPG chất lượng cao (cỡ gốc)": {"format": "jpg", "quality": 95},
    "Đăng Facebook / web (cạnh dài 2048 px)": {"format": "jpg", "quality": 85, "resize_on": True,
                                               "resize_mode": "long", "resize_w": 2048, "resize_h": 2048,
                                               "sharpen_on": True, "sharpen_for": "screen", "ppi": 72,
                                               "strip_gps": True},
    "Gửi nhanh qua Zalo / Messenger (1200 px, dưới 500 KB)": {"format": "jpg", "quality": 80, "resize_on": True,
                                                              "resize_mode": "long", "resize_w": 1200,
                                                              "resize_h": 1200, "limit_on": True, "limit_kb": 500,
                                                              "sharpen_on": True, "ppi": 72, "metadata": "copyright"},
    "In ấn (TIFF 300 ppi)": {"format": "tif", "ppi": 300, "sharpen_on": True, "sharpen_for": "glossy"},
}


def settings(es=None, legacy_output=None):
    """Thiết lập đầy đủ: mặc định <- cfg["output"] cũ (chất lượng, cạnh dài, EXIF) <- es."""
    out = dict(EXPORT_DEFAULTS)
    if legacy_output:
        out["quality"] = int(legacy_output.get("quality", out["quality"]))
        le = int(legacy_output.get("max_long_edge", 0) or 0)
        if le:
            out.update(resize_on=True, resize_mode="long", resize_w=le, resize_h=le)
        if not legacy_output.get("keep_exif", True):
            out["metadata"] = "none"
    out.update({k: v for k, v in (es or {}).items() if k in EXPORT_DEFAULTS})
    if out["format"] not in EXT or (out["format"] == "avif" and not features.check("avif")):
        out["format"] = "jpg"
    if out["watermark"] == "off":        # bản trước: "off" = không gắn logo
        out.update(watermark_on=False, watermark="auto")
    return out


# ------------------------------------------------------------------ nơi lưu + tên file
def export_dir(es, default_dir, src):
    loc = es.get("location", "default")
    if loc == "folder" and es.get("folder"):
        d = es["folder"]
    elif loc == "same":
        d = os.path.dirname(src)
    elif loc == "desktop":
        d = os.path.join(os.path.expanduser("~"), "Desktop")
    else:
        d = default_dir
    if es.get("subfolder_on") and es.get("subfolder", "").strip():
        d = os.path.join(d, safe_name(es["subfolder"].strip()))
    return d


safe_name = naming.tidy


def photo_info(path):
    """-> (ngày 'YYYYMMDD', giờ 'HHMMSS', máy ảnh, rộng, cao); thiếu giờ chụp trong EXIF thì lấy giờ sửa file."""
    cam, w, h = "", 0, 0
    try:
        with raw.header(path) as im:
            ex = im.getexif()
            w, h = im.size[::-1] if ex.get(0x0112, 1) >= 5 else im.size
            cam = str(ex.get(0x0110) or "").strip(" \0")
            v = ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132)
            if v:
                d = re.sub(r"\D", "", str(v)).ljust(14, "0")
                return d[:8], d[8:14], cam, w, h
    except Exception:  # noqa: BLE001
        pass
    try:
        t = time.localtime(os.path.getmtime(path))
    except OSError:
        t = time.localtime()
    return time.strftime("%Y%m%d", t), time.strftime("%H%M%S", t), cam, w, h


def fill_template(text, src, base, custom, n, seq, total):
    d, t, cam, w, h = photo_info(src) if re.search(r"\{(ngay|nam|thang|ngaythang|gio|may|rong|cao)\}", text) else ("", "", "", 0, 0)
    vals = {"ten": base, "chu": custom, "so": seq, "so4": f"{n:04d}", "tong": total, "ngay": d, "nam": d[:4], "thang": d[4:6],
            "ngaythang": d[6:], "gio": t, "may": cam or "may", "rong": w, "cao": h}
    return re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m[1], m[0])), text)


def file_name(src, es, idx=0, total=1, suffix=""):
    """Tên file xuất (có đuôi). idx: thứ tự trong lượt xuất (0, 1, ...)."""
    base = os.path.splitext(os.path.basename(src))[0]
    if es.get("_prefix") and (not es.get("rename_on") or es.get("rename") in ("filename", "filename_seq",
                                                                               "date_filename")):
        base = safe_name(es["_prefix"]) + "_" + base     # ảnh từ thư mục con (nhiều máy cùng tên file)
    if es.get("rename_on"):
        n = int(es.get("start", 1)) + idx
        width = max(1, len(str(int(es.get("start", 1)) + max(total - 1, 0))))
        seq = str(n).zfill(width)
        custom = safe_name(es.get("custom", "").strip()) if es.get("custom", "").strip() else "anh"
        t = es.get("rename", "filename")
        if t == "filename_seq":
            base = f"{base}-{seq}"
        elif t == "custom_seq":
            base = f"{custom}-{seq}"
        elif t == "custom_n_of":
            base = f"{custom} ({n} of {total})"
        elif t == "date_filename":
            base = f"{photo_info(src)[0]}-{base}"
        elif t == "custom":
            base = custom if total <= 1 else f"{custom}-{seq}"
        elif t == "template":
            text = es.get("template") or "{ten}"
            base = fill_template(text, src, base, custom if es.get("custom", "").strip() else "", n, seq, total).strip("_- ") or base
    ext = EXT.get(es.get("format", "jpg"), ".jpg")
    if es.get("ext_case") == "upper":
        ext = ext.upper()
    return safe_name(base + (suffix or "")) + ext


def unique_path(path, taken=()):
    """path chưa có (trên đĩa và trong `taken`) — thêm -1, -2... nếu trùng."""
    if not os.path.exists(path) and path not in taken:
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{root}-{i}{ext}") or f"{root}-{i}{ext}" in taken:
        i += 1
    return f"{root}-{i}{ext}"


# ------------------------------------------------------------------ kích thước
def output_scale(w, h, crop, es, up=1.0):
    """Hệ số đổi cỡ phần ảnh sau crop theo Image Sizing (>1 = phóng to, chỉ khi bỏ 'Không phóng to').
    up: AI phục hồi nét đã dựng phần sau crop to hơn bấy nhiêu lần (cropai.enlarge): xem như ảnh vốn to từng đó."""
    if not es.get("resize_on"):
        return up
    cw, ch = (w * crop[2] * up, h * crop[3] * up) if crop else (w, h)
    mode = es.get("resize_mode", "long")
    if mode == "long":
        f = float(es.get("resize_w", 2048)) / max(cw, ch, 1)
    elif mode == "short":
        f = float(es.get("resize_w", 2048)) / max(min(cw, ch), 1)
    elif mode == "wh":         # vừa khung W x H (giữ tỉ lệ)
        f = min(float(es.get("resize_w", 2048)) / max(cw, 1), float(es.get("resize_h", 2048)) / max(ch, 1))
    elif mode == "pct":
        f = float(es.get("resize_pct", 50)) / 100.0
    else:                      # megapixel
        f = (float(es.get("resize_mp", 12.0)) * 1e6 / max(cw * ch, 1)) ** 0.5
    if es.get("no_enlarge", True):
        f = min(1.0, f)
    return max(f * up, 1e-3)


# ------------------------------------------------------------------ làm nét khi xuất
SHARPEN = {  # (bán kính px, mức) theo nơi dùng; nhân thêm với mức Low / Standard / High
    "screen": (0.6, 0.45), "matte": (1.0, 0.65), "glossy": (0.8, 0.55)}
AMOUNT = {"low": 0.6, "standard": 1.0, "high": 1.5}


def output_sharpen(rgb, es, own=False):
    """own: được ghi đè lên rgb."""
    if not es.get("sharpen_on"):
        return rgb
    r, a = SHARPEN.get(es.get("sharpen_for", "screen"), SHARPEN["screen"])
    a *= AMOUNT.get(es.get("sharpen_amount", "standard"), 1.0)
    out = rgb if own and rgb.dtype == np.float32 and rgb.flags.writeable else np.empty(rgb.shape, np.float32)
    rows, L = develop.bands(*rgb.shape[:2]), np.empty(rgb.shape[:2], np.float32)

    def lab_of(y0, y1):
        return cv2.cvtColor(np.clip(rgb[y0:y1], 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)

    def light(y0, y1):
        L[y0:y1] = lab_of(y0, y1)[..., 0]
    develop.each(rows, light)
    soft = cv2.GaussianBlur(L, (0, 0), r)

    def crisp(y0, y1):
        lab, d = lab_of(y0, y1), L[y0:y1] - soft[y0:y1]
        d = np.where(np.abs(d) < 0.6, 0, d)      # bỏ nhiễu nhỏ (threshold) để không làm sần vùng phẳng
        lab[..., 0] = np.clip(L[y0:y1] + a * d, 0, 100)
        out[y0:y1] = cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)
    develop.each(rows, crisp)
    return out


def _pixels(rgb, dtype):
    """Ảnh float 0..1 -> số nguyên 8 / 16 bit, làm từng dải cho đỡ RAM."""
    out, top = np.empty(rgb.shape, dtype), np.iinfo(dtype).max

    def part(y0, y1):
        out[y0:y1] = np.clip(rgb[y0:y1] * float(top) + 0.5, 0, top)
    develop.each(develop.bands(*rgb.shape[:2]), part)
    return out


# ------------------------------------------------------------------ metadata
def filter_exif(exif, es):
    """EXIF bytes theo mục Metadata: tất cả / chỉ bản quyền / không; tuỳ chọn bỏ vị trí GPS."""
    mode, own = es.get("metadata", "all"), {t: es.get(k, "").strip() for t, k in ((0x013B, "artist"), (0x8298, "copyright"))}
    if mode == "none" or not (exif or any(own.values())):
        return None
    try:
        ex = Image.Exif()
        if exif:
            ex.load(exif)
    except Exception:  # noqa: BLE001
        return exif if mode == "all" and not es.get("strip_gps") else None
    ex.update({t: v for t, v in own.items() if v})
    if mode == "copyright":
        keep = {0x013B: ex.get(0x013B), 0x8298: ex.get(0x8298)}   # Artist, Copyright
        ex = Image.Exif()
        for k, v in keep.items():
            if v:
                ex[k] = v
        return ex.tobytes() if len(ex) else None
    if es.get("strip_gps") and 0x8825 in ex:
        del ex[0x8825]
    if es.get("strip_person"):
        for tag in (0x013B, 0x9C9D, 0xA430):        # Artist, XPAuthor, CameraOwnerName
            if tag in ex and not own.get(tag):
                del ex[tag]
        sub = ex.get_ifd(0x8769)
        if 0xA430 in sub:
            del sub[0xA430]
    return ex.tobytes()


# ------------------------------------------------------------------ ghi file
def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def _png16(arr, ppi, icc, exif=None, xmp=None):
    h, w = arr.shape[:2]
    z, last, idat = zlib.compressobj(5), np.zeros((1, w * 6), np.uint8), []
    for y in range(0, h, 256):                         # từng dải cho đỡ RAM
        a = arr[y:y + 256].astype(">u2").view(np.uint8).reshape(-1, w * 6)
        up = a - np.vstack([last, a[:-1]])             # lọc "Up": nén tốt hơn hẳn cho ảnh chụp
        idat.append(z.compress(np.hstack([np.full((len(a), 1), 2, np.uint8), up]).tobytes()))
        last = a[-1:]
    idat.append(z.flush())
    out = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0))
    if icc:
        out += _chunk(b"iCCP", b"icc\0\0" + zlib.compress(icc))
    ppm = round(ppi / .0254)
    out += _chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
    if exif:
        out += _chunk(b"eXIf", exif.removeprefix(b"Exif\0\0"))
    if xmp:
        out += _chunk(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0" + xmp)
    return out + _chunk(b"IDAT", b"".join(idat)) + _chunk(b"IEND", b"")


def _tif16(arr, ppi, icc, comp):
    """TIFF RGB 16 bit (Pillow chỉ ghi được 8 bit). comp: "none", còn lại nén ZIP với bộ dự đoán theo hàng."""
    h, w = arr.shape[:2]
    if comp == "none":
        data = arr.astype("<u2").tobytes()
    else:
        z, data = zlib.compressobj(5), []
        for y in range(0, h, 256):
            d = arr[y:y + 256].copy()
            d[:, 1:] -= arr[y:y + 256, :-1]
            data.append(z.compress(d.astype("<u2").tobytes()))
        data = b"".join(data + [z.flush()])
    tags = [(256, 4, w), (257, 4, h), (258, 3, (16, 16, 16)), (259, 3, 1 if comp == "none" else 8), (262, 3, 2), (273, 4, 8), (277, 3, 3),
            (278, 4, h), (279, 4, len(data)), (282, 5, (ppi, 1)), (283, 5, (ppi, 1)), (284, 3, 1), (296, 3, 2),
            (317, 3, 1 if comp == "none" else 2)] + ([(34675, 7, icc)] if icc else [])
    data += b"\0" * (len(data) % 2)
    ifd, extra, at = b"", b"", 8 + len(data) + 2 + 12 * len(tags) + 4
    for tag, typ, v in tags:
        if typ == 7:
            n, raw = len(v), v + b"\0" * (len(v) % 2)
        elif typ == 5:
            n, raw = 1, struct.pack("<II", *v)
        else:
            v = v if isinstance(v, tuple) else (v,)
            n, raw = len(v), struct.pack(f"<{len(v)}{'H' if typ == 3 else 'I'}", *v)
        if len(raw) > 4:
            raw, extra = struct.pack("<I", at + len(extra)), extra + raw
        ifd += struct.pack("<HHI", tag, typ, n) + raw.ljust(4, b"\0")
    return b"II*\0" + struct.pack("<I", 8 + len(data)) + data + struct.pack("<H", len(tags)) + ifd + b"\0\0\0\0" + extra


def _tif_exif(data, exif, xmp=None):
    """Ghi EXIF, XMP vào file TIFF đã dựng: chép bảng thẻ ra cuối file, thêm tên máy, ngày giờ và hai bảng con EXIF, GPS.
    (libtiff của Pillow không nhận khối EXIF của JPG.)"""
    if not exif and not xmp:
        return data
    ex = Image.Exif()
    if exif:
        ex.load(exif)
    e = "<" if data[:2] == b"II" else ">"
    at, = struct.unpack(e + "I", data[4:8])
    n, = struct.unpack(e + "H", data[at:at + 2])
    rows = {struct.unpack(e + "H", data[i:i + 2])[0]: data[i:i + 12] for i in range(at + 2, at + 2 + 12 * n, 12)}
    data += b"\0" * (len(data) % 2)
    more, base = b"", len(data)

    def add(tag, typ, count, raw):
        nonlocal more
        if len(raw) > 4:
            raw, more = struct.pack(e + "I", base + len(more)), more + raw + b"\0" * (len(raw) % 2)
        rows[tag] = struct.pack(e + "HHI", tag, typ, count) + raw.ljust(4, b"\0")
    for tag in (0x010E, 0x010F, 0x0110, 0x0131, 0x0132, 0x013B, 0x8298):
        v = str(ex.get(tag) or "").strip("\0 ")
        if v:
            raw = v.encode("utf-8") + b"\0"
            add(tag, 2, len(raw), raw)
    if xmp:
        add(700, 1, len(xmp), xmp)
    for tag in (0x8769, 0x8825):
        d = TiffImagePlugin.ImageFileDirectory_v2(prefix=data[:2], group=tag)
        for k, v in ex.get_ifd(tag).items():
            if k != 0xA005:                               # bảng tương thích, trỏ tới chỗ không còn
                d[k] = v
        if len(d):
            here = base + len(more)
            raw = d.tobytes(here)
            more += raw + b"\0" * (len(raw) % 2)
            rows[tag] = struct.pack(e + "HHII", tag, 4, 1, here)
    end = base + len(more)
    return data[:4] + struct.pack(e + "I", end) + data[8:] + more + struct.pack(e + "H", len(rows)) + b"".join(
        rows[t] for t in sorted(rows)) + b"\0" * 4


def _encode(im, es, quality, kw):
    buf, fmt = io.BytesIO(), es.get("format", "jpg")
    if fmt == "jpg":
        full = {"444": True, "420": False}.get(es.get("chroma"), quality >= 90)
        im.save(buf, format="JPEG", quality=int(quality), subsampling=0 if full else 2, optimize=True,
                progressive=bool(es.get("progressive")), **kw)
    elif fmt in ("webp", "avif"):
        kw = {k: v for k, v in kw.items() if k != "dpi"}
        im.save(buf, format=fmt.upper(), quality=int(quality), **({"method": 4} if fmt == "webp" else {"speed": 7}), **kw)
    elif fmt == "png":
        im.save(buf, format="PNG", optimize=False, compress_level=6, **kw)
    else:
        c = {"none": None, "zip": "tiff_adobe_deflate"}.get(es.get("tif_comp"), "tiff_lzw")
        im.save(buf, format="TIFF", **({"compression": c} if c else {}), **kw)
    return buf.getvalue()


def encode(rgb, es, exif=None, icc=None, xmp=None):
    """-> bytes của file xuất (JPG, WebP, AVIF có thể hạ chất lượng để vừa 'Giới hạn dung lượng').
    xmp: chú thích, bản quyền... cho các định dạng không phải JPG (JPG ghi sau bằng iptc.embed).
    rgb: ảnh, hoặc [ảnh] thì lấy ra và bỏ ngay khi đã đổi sang số nguyên (đỡ RAM lúc nén)."""
    rgb = rgb.pop() if isinstance(rgb, list) else rgb
    fmt, ppi, space = es.get("format", "jpg"), int(es.get("ppi", 300)), es.get("colorspace", "same")
    if space in iccs.SPACES:
        rgb, icc = iccs.convert(rgb, iccs.detect(icc), space), iccs.profile(space)
    if fmt in ("png", "tif") and int(es.get("bits", 8)) == 16:
        arr = _pixels(rgb, np.uint16)
        del rgb
        return _png16(arr, ppi, icc, exif, xmp) if fmt == "png" else _tif_exif(_tif16(arr, ppi, icc, es.get("tif_comp", "lzw")), exif, xmp)
    im = Image.fromarray(_pixels(rgb, np.uint8), "RGB")
    del rgb
    kw = {"dpi": (ppi, ppi)}
    if icc:
        kw["icc_profile"] = icc
    if exif and fmt != "tif":
        kw["exif"] = exif
    if xmp and fmt in ("webp", "avif"):
        kw["xmp"] = xmp
    elif xmp and fmt == "png":
        kw["pnginfo"] = PngImagePlugin.PngInfo()
        kw["pnginfo"].add_itxt("XML:com.adobe.xmp", xmp.decode("utf-8"))
    q = int(es.get("quality", 95))
    data = _encode(im, es, q, kw)
    lim = int(es.get("limit_kb", 1000)) * 1024
    if fmt in LOSSY and es.get("limit_on") and len(data) > lim:
        lo, hi, best = 5, q - 1, None
        while lo <= hi:                       # tìm chất lượng cao nhất còn vừa giới hạn
            mid = (lo + hi) // 2
            d = _encode(im, es, mid, kw)
            if len(d) <= lim:
                best, lo = d, mid + 1
            else:
                hi = mid - 1
        data = best or _encode(im, es, 5, kw)
    return _tif_exif(data, exif, xmp) if fmt == "tif" else data


def write(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    disk.replace(tmp, path)


def summary(es):
    """Một dòng tóm tắt (hiện ở tiêu đề các mục khi thu gọn, như LrC)."""
    k = es.get("format", "jpg")
    fmt = {"jpg": "JPEG", "webp": "WebP", "avif": "AVIF", "png": "PNG", "tif": "TIFF"}[k]
    fmt += f" {es.get('quality', 95)}" if k in LOSSY else " 16 bit" if int(es.get("bits", 8)) == 16 else ""
    size = "cỡ gốc"
    if es.get("resize_on"):
        m = es.get("resize_mode")
        size = {"long": f"cạnh dài {es.get('resize_w')} px", "short": f"cạnh ngắn {es.get('resize_w')} px",
                "wh": f"{es.get('resize_w')}x{es.get('resize_h')} px", "mp": f"{es.get('resize_mp')} MP",
                "pct": f"{es.get('resize_pct')} %"}[m]
    return f"{fmt} · {size}"



__all__ = ["EXPORT_DEFAULTS", "BUILTIN_PRESETS", "RENAME_TEMPLATES", "NAME_VARS", "FORMATS", "LOSSY", "settings", "export_dir",
           "file_name", "unique_path", "output_scale", "output_sharpen", "filter_exif", "encode", "write", "summary"]


def handfuls(files, room=30000):
    """Chia danh sách file để đưa cho ứng dụng khác: Windows chỉ nhận dòng lệnh dài 32767 ký tự, vài trăm ảnh là quá."""
    some, n = [], 0
    for f in files:
        if some and n + len(f) + 3 > room:
            yield some
            some, n = [], 0
        some.append(f)
        n += len(f) + 3                                # hai dấu nháy và một khoảng trắng
    if some:
        yield some
