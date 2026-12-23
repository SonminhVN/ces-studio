"""Cầu nối tới thư viện Rust (native/ -> autoedit/native/ces_core.dll): ghép lớp, tra bảng màu, thu nhỏ, đổi kiểu điểm ảnh.
Phần chỉnh màu của Develop gọi qua engine/grade.py.

Không có file thư viện, hoặc đặt CES_NO_NATIVE=1: LIB = None và nơi gọi tự dùng bản numpy (chậm hơn, cùng kết quả).
ctypes nhả GIL trong lúc Rust chạy, nên gọi từ luồng nền không làm giao diện đứng."""
from __future__ import annotations

import ctypes as C
import os
import sys

import numpy as np

ABI = 4
NAME = {"win32": "ces_core.dll", "darwin": "libces_core.dylib"}.get(sys.platform, "libces_core.so")
PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "native", NAME)
BLEND_IDS = {k: i for i, k in enumerate((
    "normal", "multiply", "screen", "overlay", "darken", "lighten", "color_dodge", "color_burn", "hard_light", "soft_light",
    "difference", "exclusion", "linear_dodge", "linear_burn", "subtract", "divide", "vivid_light", "linear_light", "pin_light",
    "hard_mix", "darker_color", "lighter_color", "hue", "saturation", "color", "luminosity"))}
BLEND_IDS["pass"] = 0


def _text(n):
    return np.dtype([("n", "<u4"), ("s", f"V{n}")])


# một ảnh trong kết quả của heads(); khớp với struct Head trong native/src/head.rs
HEAD = np.dtype([("size", "<u8"), ("mtime", "<f8"), ("w", "<u4"), ("h", "<u4"), ("orient", "<u4"),
                 ("state", "<u4"), ("date", _text(24)), ("subsec", _text(12)), ("make", _text(64)), ("model", _text(64)), ("_", "V4")])


def _load():
    if os.environ.get("CES_NO_NATIVE") or not os.path.exists(PATH):
        return None
    try:
        lib = C.CDLL(PATH)
        return lib if lib.ces_abi() == ABI and _declare(lib) else None
    except (OSError, AttributeError):          # thư viện hỏng, hoặc của bản app khác
        return None


def _declare(lib):
    p, s, n, f, i = C.c_void_p, C.c_ssize_t, C.c_size_t, C.c_float, C.c_int32
    for name, args in {"ces_over": (p, s, p, s, p, s, n, n, f, i), "ces_adjust_lut": (p, s, p, s, n, n, f, p, p, p),
                       "ces_to_u8": (p, s, p, s, n, n), "ces_premul": (p, s, p, s, n, n), "ces_shrink": (p, s, n, n, n, p, s),
                       "ces_brush": (p, s, p, s, p, s, n, n, f, f, f, f, i), "ces_heads": (C.c_char_p, n, p, n, n),
                       "ces_embedded": (C.c_char_p, n, C.c_uint32, p, n, p), "ces_area": (p, s, n, n, p, s, n, n), "ces_head_size": (), "ces_threads": (n,), "ces_params_size": (),
                       "ces_dev": (p, s, p, s, p, s, p, s, n, n, p, i), "ces_dev_dark": (p, s, p, s, n, n, p),
                       "ces_dev_lum": (p, s, p, s, p, s, n, n, p, i, f), "ces_dev_crisp": (p, s, p, s, p, s, p, s, n, n, f, f, f, f),
                       "ces_smooth": (p, s, p, s, p, s, n, n, n), "ces_nr_shrink": (p, s, p, s, p, f, p, s, n, n),
                       "ces_dev_vignette": (p, s, p, p, n, n, f, f, f, f, f, i)}.items():
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, {"ces_over": i, "ces_embedded": n, "ces_head_size": n, "ces_params_size": n}.get(name)
    return lib.ces_head_size() == HEAD.itemsize


LIB = _load()


def threads(n):
    """Số nhân Rust được dùng trong tiến trình này (0 = tất cả)."""
    if LIB is not None:
        LIB.ces_threads(n)


def heads(paths, threads=12):
    """Cỡ file, cỡ ảnh, EXIF của nhiều JPG cùng lúc, không giữ GIL. -> mảng HEAD theo đúng thứ tự, None nếu không có thư viện.
    state: 0 file không mở được, 1 đọc xong, 2 file lạ (nơi gọi tự đọc bằng Pillow)."""
    if LIB is None or not paths:
        return None
    out = np.zeros(len(paths), HEAD)
    names = b"\0".join(p.encode("utf-8", "replace") for p in paths)
    LIB.ces_heads(names, len(names), out.ctypes.data, len(paths), threads)
    return out


def text(field):
    """Chuỗi trong một mục của HEAD, giải mã như Pillow."""
    return field["s"].tobytes()[:int(field["n"])].decode("latin-1")


THUMB, SMALL, LARGE = 0, 1, 2          # thumbnail EXIF, ảnh xem trước nhỏ nhất / lớn nhất máy ảnh nhúng trong JPG


def embedded(path, kind):
    """-> (JPG nhúng dạng bytes, mã xoay, (rộng, cao) của ảnh gốc chưa xoay), hoặc None khi file không có."""
    name, buf, info = path.encode("utf-8", "replace"), np.empty(1 << (16 if kind == THUMB else 23), np.uint8), np.zeros(3, np.uint32)
    n = LIB.ces_embedded(name, len(name), kind, buf.ctypes.data, buf.size, info.ctypes.data)
    return (buf[:n].tobytes(), int(info[0]), (int(info[1]), int(info[2]))) if n else None


def _ok(a, dtype, ch=4):
    """Mảng (h, w[, ch]) có các điểm nằm liền nhau trong một dòng (dòng cách dòng thì tuỳ ý)."""
    if a.dtype != dtype or a.ndim != (3 if ch > 1 else 2) or not a.size:
        return False
    k = a.itemsize
    return a.strides[-1] == k and (ch == 1 or (a.shape[2] == ch and a.strides[1] == ch * k)) and a.strides[0] >= 0


def _ps(a):
    return a.ctypes.data, a.strides[0]


def over(dst, src, k=1.0, mask=None, mode="normal"):
    """Hoà src lên dst tại chỗ. -> False nếu không làm được (nơi gọi dùng bản numpy)."""
    m = BLEND_IDS.get(mode)
    if LIB is None or m is None or not (_ok(dst, np.float32) and _ok(src, np.float32) and dst.shape == src.shape) or not dst.flags.writeable:
        return False
    if mask is not None and not (_ok(mask, np.float32, 1) and mask.shape == dst.shape[:2]):
        return False
    h, w = dst.shape[:2]
    return bool(LIB.ces_over(*_ps(dst), *_ps(src), *((None, 0) if mask is None else _ps(mask)), w, h, float(k), m))


def adjust_lut(dst, luts, k=1.0, mask=None):
    """Tra 3 bảng (65536 số float32) cho R, G, B của ảnh đã nhân alpha, tại chỗ."""
    if LIB is None or not _ok(dst, np.float32) or not all(_ok(t[None], np.float32, 1) and t.size == 65536 for t in luts):
        return False
    if mask is not None and not (_ok(mask, np.float32, 1) and mask.shape == dst.shape[:2]):
        return False
    h, w = dst.shape[:2]
    LIB.ces_adjust_lut(*_ps(dst), *((None, 0) if mask is None else _ps(mask)), w, h, float(k), *(t.ctypes.data for t in luts))
    return True


def to_u8(src, out=None):
    """float đã nhân alpha -> uint8 (ghi vào `out` nếu có). None nếu không làm được."""
    if LIB is None or not _ok(src, np.float32):
        return None
    if out is None:
        out = np.empty(src.shape, np.uint8)
    LIB.ces_to_u8(*_ps(src), *_ps(out), src.shape[1], src.shape[0])
    return out


def premul(src):
    """RGBA uint8 -> float32 đã nhân alpha. None nếu không làm được."""
    if LIB is None or not _ok(src, np.uint8):
        return None
    out = np.empty(src.shape, np.float32)
    LIB.ces_premul(*_ps(src), *_ps(out), src.shape[1], src.shape[0])
    return out


def shrink(src, n):
    """RGBA uint8 -> float32 đã nhân alpha, nhỏ đi n lần (trung bình ô n x n). None nếu không làm được."""
    if LIB is None or not _ok(src, np.uint8):
        return None
    h, w = src.shape[:2]
    out = np.empty((-(-h // n), -(-w // n), 4), np.float32)
    LIB.ces_shrink(*_ps(src), w, h, n, *_ps(out))
    return out


def area(src, w, h):
    """RGB uint8 -> float32 0..1 thu về w x h (không phóng to), như cv2.resize INTER_AREA. None nếu không làm được."""
    if LIB is None or not _ok(src, np.uint8, 3) or not (0 < w <= src.shape[1] and 0 < h <= src.shape[0]):
        return None
    out = np.empty((h, w, 3), np.float32)
    LIB.ces_area(*_ps(src), src.shape[1], src.shape[0], *_ps(out), w, h)
    return out


def smooth(img, step):
    """Một kênh float32 làm mượt bằng nhân B3 giãn cách `step` -> (chi tiết, bản mượt). None nếu không làm được."""
    if LIB is None or img.dtype != np.float32 or img.ndim != 2 or img.strides[1] != 4:
        return None
    out, detail = np.empty(img.shape, np.float32), np.empty(img.shape, np.float32)
    LIB.ces_smooth(*_ps(img), *_ps(out), *_ps(detail), img.shape[1], img.shape[0], step)
    return detail, out


def nr_shrink(d, q, lut, keep, out):
    """out += hệ số d đã co theo ngưỡng lut[q] (khử nhiễu). -> False nếu không làm được."""
    if LIB is None or d.strides[1] != 4 or out.strides[1] != 4 or lut.size != 64:
        return False
    LIB.ces_nr_shrink(*_ps(d), *_ps(q), lut.ctypes.data, keep, *_ps(out), d.shape[1], d.shape[0])
    return True


def brush(orig, buf, acc, color, op, kind):
    """Nét cọ lên `buf` (0 tô, 1 tô giữ alpha, 2 tẩy, 3 tẩy về màu nền). -> False nếu không làm được."""
    if LIB is None or not (_ok(orig, np.uint8) and _ok(buf, np.uint8) and _ok(acc, np.float32, 1)):
        return False
    LIB.ces_brush(*_ps(orig), *_ps(buf), *_ps(acc), buf.shape[1], buf.shape[0], *(float(c) for c in color[:3]), float(op), kind)
    return True
