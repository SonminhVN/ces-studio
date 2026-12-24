"""Cầu nối tới thư viện Rust (native/ -> autoedit/native/ces_core.dll): ghép lớp, tra bảng màu, thu nhỏ, đổi kiểu điểm ảnh,
khung hình ra màn hình. Phần chỉnh màu của Develop gọi qua engine/grade.py, Masking qua engine/masking.py.

Không có file thư viện, hoặc đặt CES_NO_NATIVE=1: LIB = None và nơi gọi tự dùng bản numpy (chậm hơn, cùng kết quả).
ctypes nhả GIL trong lúc Rust chạy, nên gọi từ luồng nền không làm giao diện đứng."""
from __future__ import annotations

import ctypes as C
import os
import sys

import numpy as np

ABI = 10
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
                       "ces_nr_colour": (p, s, n, n, f, f, f), "ces_nr_light": (p, s, n, n, n, f, f, f),
                       "ces_skin": (p, s, p, s, n, n, p, n, n, p, f, f), "ces_fringe": (p, s, n, n, f, f, n),
                       "ces_grain": (p, s, n, n, p, n, n, p, f, f, C.c_uint32),
                       "ces_dev_vignette": (p, s, p, p, n, n, f, f, f, f, f, i),
                       "ces_screen": (p, s, p, s, n, n), "ces_clip": (p, s, p, s, n, n, i, i), "ces_stats": (p, s, n, n, p, p, p, f),
                       "ces_mask": (p, s, p, s, n, n, i, p, i, i), "ces_mask_mix": (p, s, p, s, p, s, n, n),
                       "ces_tint": (p, s, p, s, n, n, C.c_uint32, f), "ces_tone_stats": (p, s, p, n, n, p),
                       "ces_tone_fit": (p, s, n, n, p, n, f, p, p, n, p, p, n, p), "ces_lut3d": (p, p, n, p, n), "ces_burn": (p, s, p, s, n, n, p, n, n, f, f),
                       "ces_conv": (p, n, n, n, p, p, n, n, n, n, p),
                       "ces_restore_new": (p, n, n), "ces_restore": (p, p, n, n, n, p, i, p)}.items():
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, {"ces_over": i, "ces_embedded": n, "ces_head_size": n, "ces_params_size": n, "ces_restore_new": p, "ces_restore": i, "ces_tone_fit": n}.get(name)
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


def _rgb(a):
    """Ảnh RGB float32 mà Rust đọc thẳng được."""
    return LIB is not None and _ok(a, np.float32, 3)


def screen(src, out):
    """Ảnh RGB float32 0..1 -> BGRA 8 bit ghi vào `out` (bộ nhớ của QImage). -> False nếu không làm được."""
    if not _rgb(src):
        return False
    LIB.ces_screen(*_ps(src), *_ps(out), src.shape[1], src.shape[0])
    return True


def clip_mask(src, lo, hi):
    """Điểm ảnh ARGB (h, w) đánh dấu chỗ bệt đen (lo), cháy trắng (hi). None nếu không làm được."""
    if not _rgb(src):
        return None
    out = np.empty(src.shape[:2], np.uint32)
    LIB.ces_clip(*_ps(src), *_ps(out), src.shape[1], src.shape[0], bool(lo), bool(hi))
    return out


def stats(src, full=0.0):
    """-> (histogram 3 x 128, (phần bệt đen, phần cháy), bảng vectorscope 128 x 128 nếu full > 0). None nếu không làm được."""
    if not _rgb(src):
        return None
    hist, frac, scope = np.zeros((3, 128), np.float32), np.zeros(2, np.float32), np.zeros((128, 128), np.float32) if full else None
    LIB.ces_stats(*_ps(src), src.shape[1], src.shape[0], hist.ctypes.data, frac.ctypes.data, scope.ctypes.data if full else None, full)
    return hist, (float(frac[0]), float(frac[1])), scope


def tone_stats(src):
    """Số đo cho Auto Tone (xem native/src/tone.rs) -> (8 số, độ sáng 0..100 từng điểm). None nếu không làm được."""
    if not _rgb(src):
        return None
    h, w = src.shape[:2]
    out, lab = np.empty(8, np.float32), np.empty((h, w, 2), np.float32)
    LIB.ces_tone_stats(*_ps(src), lab.ctypes.data, w, h, out.ctypes.data)
    return out.tolist(), lab[..., 0]


def tone_fit(src, params, r, eps, lims, steps, rounds, goal, faces):
    """Vòng dò của Auto Tone (xem native/src/fit.rs). params: grade.Params. -> 7 số: 6 thanh rồi Vibrance."""
    a, out = [np.ascontiguousarray(x, np.float64) for x in (lims, steps, goal)], np.empty(7, np.float64)
    f = np.ascontiguousarray(faces if faces else np.zeros((0, 4)), np.float32)
    LIB.ces_tone_fit(*_ps(src), src.shape[1], src.shape[0], C.byref(params), r, eps, a[0].ctypes.data, a[1].ctypes.data, rounds, a[2].ctypes.data,
                     f.ctypes.data, len(f), out.ctypes.data)
    return out.tolist()


def conv(x, weight, bias, stride, pad):
    """Tích chập x (c, h, w) với weight (o, c, k, k). None nếu không có thư viện."""
    if LIB is None:
        return None
    x, weight, bias = (np.ascontiguousarray(a, np.float32) for a in (x, weight, bias))
    (c, h, w), o, k = x.shape, weight.shape[0], weight.shape[2]
    out = np.empty((o, (h + 2 * pad - k) // stride + 1, (w + 2 * pad - k) // stride + 1), np.float32)
    LIB.ces_conv(x.ctypes.data, c, h, w, weight.ctypes.data, bias.ctypes.data, o, k, stride, pad, out.ctypes.data)
    return out


def lut3d(src, lut):
    """Áp bảng màu 3 chiều (3, d, d, d) đánh số [kênh, b, g, r], ra 0..1. None nếu không có thư viện."""
    if LIB is None:
        return None
    src, lut = np.ascontiguousarray(src, np.float32), np.ascontiguousarray(lut, np.float32)
    out = np.empty_like(src)
    LIB.ces_lut3d(src.ctypes.data, out.ctypes.data, src.size // 3, lut.ctypes.data, lut.shape[1])
    return out


def burn(src, dst, low, top, knee):
    """Áp bản đồ vùng cháy (xem native/src/burn.rs). low: (lh, lw, 6). -> True nếu đã làm (có thư viện)."""
    if LIB is None:
        return False
    low = np.ascontiguousarray(low, np.float32)
    LIB.ces_burn(*_ps(src), *_ps(dst), src.shape[1], src.shape[0], low.ctypes.data, low.shape[1], low.shape[0], top, knee)
    return True


# loại thành phần và cách gộp của mask(); khớp với ces_mask trong native/src/mask.rs
LINEAR, RADIAL, LUM, COLOUR, GIVEN = range(5)
JOIN = {None: 0, "add": 1, "sub": 2, "intersect": 3}


def mask(out, kind, args=(), src=None, join=None, invert=False):
    """Tính một thành phần mask rồi gộp vào `out` (h, w) float32. src: ảnh RGB (LUM, COLOUR) hoặc bản đồ có sẵn (GIVEN)."""
    q = (C.c_float * 8)(*args)
    LIB.ces_mask(*_ps(out), *((None, 0) if src is None else _ps(src)), out.shape[1], out.shape[0], kind, q, JOIN[join], bool(invert))


def mask_mix(dst, adj, m):
    """dst += (adj - dst) * m tại chỗ, chặn trong 0..1. -> False nếu không làm được."""
    if not (_rgb(dst) and _rgb(adj) and _ok(m, np.float32, 1)):
        return False
    LIB.ces_mask_mix(*_ps(dst), *_ps(adj), *_ps(m), dst.shape[1], dst.shape[0])
    return True


def tint(m, colour, alpha):
    """Mask -> điểm ảnh ARGB đã nhân alpha, một màu (r, g, b). None nếu không làm được."""
    if LIB is None or not _ok(m, np.float32, 1):
        return None
    out = np.empty(m.shape, np.uint32)
    LIB.ces_tint(*_ps(m), *_ps(out), m.shape[1], m.shape[0], colour[0] << 16 | colour[1] << 8 | colour[2], float(alpha))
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


def nr_colour(lab, amount, detail, smooth):
    """Khử nhiễu màu tại chỗ trên a, b của ảnh Lab float32. -> False nếu không làm được. Tương tự cho các hàm dưới đây."""
    if LIB is None or not _ok(lab, np.float32, 3):
        return False
    LIB.ces_nr_colour(*_ps(lab), lab.shape[1], lab.shape[0], amount, detail, smooth)
    return True


def nr_light(light, amount, detail, contrast):
    """Khử nhiễu hạt tại chỗ trên một kênh sáng (0..100), nằm riêng hoặc xen trong ảnh Lab."""
    if LIB is None or light.dtype != np.float32 or not light.flags.writeable or light.strides[1] % 4 or light.strides[1] <= 0:
        return False
    LIB.ces_nr_light(*_ps(light), light.strides[1] // 4, light.shape[1], light.shape[0], amount, detail, contrast)
    return True


def skin(rgb, mask, maps, at, amount, even):
    """Auto trắng da tại chỗ: maps (h, w, 8) là bản đồ nhỏ, at = (kx, x0, ky, y0) đưa điểm của ảnh về maps."""
    if LIB is None or not (_ok(rgb, np.float32, 3) and _ok(mask, np.float32, 1)):
        return False
    maps, at = np.ascontiguousarray(maps, np.float32), np.float64(at)
    LIB.ces_skin(*_ps(rgb), *_ps(mask), rgb.shape[1], rgb.shape[0], maps.ctypes.data, maps.shape[1], maps.shape[0], at.ctypes.data, amount, even)
    return True


def fringe(rgb, purple, green, k):
    """Khử viền tím, xanh lá tại chỗ. purple, green: 0..1; k: cạnh vùng xét quanh cạnh tương phản."""
    if LIB is None or not _ok(rgb, np.float32, 3):
        return False
    LIB.ces_fringe(*_ps(rgb), rgb.shape[1], rgb.shape[0], purple, green, k)
    return True


_BELL = []


def grain(rgb, coarse, gain, rough, seed):
    """Hạt phim tại chỗ: coarse là bảng số ngẫu nhiên chuẩn của hạt lớn, hạt mịn sinh ngay trong Rust."""
    if LIB is None or not _ok(rgb, np.float32, 3):
        return False
    if not _BELL:
        from statistics import NormalDist
        _BELL.append(np.float32([NormalDist().inv_cdf((i + .5) / 4096) for i in range(4096)]))
    coarse = np.ascontiguousarray(coarse, np.float32)
    LIB.ces_grain(*_ps(rgb), rgb.shape[1], rgb.shape[0], coarse.ctypes.data, coarse.shape[1], coarse.shape[0], _BELL[0].ctypes.data, gain, rough,
                  seed & 0xffffffff)
    return True


def brush(orig, buf, acc, color, op, kind):
    """Nét cọ lên `buf` (0 tô, 1 tô giữ alpha, 2 tẩy, 3 tẩy về màu nền). -> False nếu không làm được."""
    if LIB is None or not (_ok(orig, np.uint8) and _ok(buf, np.uint8) and _ok(acc, np.float32, 1)):
        return False
    LIB.ces_brush(*_ps(orig), *_ps(buf), *_ps(acc), buf.shape[1], buf.shape[0], *(float(c) for c in color[:3]), float(op), kind)
    return True


class Restore:
    """Mô hình phục hồi ảnh (native/src/restore.rs, dùng qua ai/upnet.py). ok = False: CPU không đủ hoặc trọng số không khớp."""
    def __init__(self, weights, layers):
        raw = np.ascontiguousarray(weights, np.float32)
        self.net = LIB.ces_restore_new(raw.ctypes.data, raw.size, layers) if LIB else None
        self.ok = bool(self.net)

    def __call__(self, img, pad, ctl=None, wide=True):
        """img: float32 h x w x 3 (0..1), w chia hết cho 12, h chẵn -> ảnh to gấp đôi của phần trong lề pad. Chạy ở luồng đang gọi.
        ctl: số nguyên ctypes dùng chung giữa các tiến trình: 0 chạy, 1 bỏ (kết quả None), 2 tạm dừng tới khi đổi lại 0."""
        img = np.ascontiguousarray(img, np.float32)
        h, w = img.shape[:2]
        assert w % 12 == 0 and h % 2 == 0 and pad % 2 == 0 and min(h, w) > 2 * pad
        out = np.empty((2 * (h - 2 * pad), 2 * (w - 2 * pad), 3), np.float32)
        done = LIB.ces_restore(self.net, img.ctypes.data, w, h, pad, out.ctypes.data, wide, C.addressof(ctl) if ctl is not None else None)
        return out if done else None
