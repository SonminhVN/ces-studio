"""Chỉnh màu và bộ lọc của tab Edit (numpy + OpenCV, không phụ thuộc giao diện).

Mỗi mục trong ADJUSTMENTS: key -> (tên, hàm fn(rgb, a, v) -> (rgb, a), [tham số]).
    rgb float32 0..1 (không premul), a float32 0..1, v: dict giá trị tham số.
Tham số là bộ 5: (key, nhãn, min, max, mặc định) — thanh trượt; hoặc dạng đặc biệt khi phần tử thứ 3 là chuỗi:
    "choice" (phần tử 4 = danh sách tên, giá trị = chỉ số), "bool", "color" (rgb 0..255), "curve", "lut".
Tham số theo trang ("trang.tên", vd. "red.hue"): tên trang ở PAGES. Nhãn có "(px)" là độ dài theo pixel ảnh
(xem trước trên ảnh thu nhỏ thì nhân theo tỉ lệ — xem scale_params).

ADJUST_LAYERS: các mục dùng được làm lớp chỉnh màu (adjustment layer, không phá ảnh) — compose.py gọi apply_adjust.
"""
from __future__ import annotations

import base64
import math
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import cv2
import numpy as np

from autoedit.engine import colorlut, core

LW = np.array([0.299, 0.587, 0.114], np.float32)
_POOL = None


# ---------------------------------------------------------------- tiện ích
def _lum(rgb):
    return rgb[..., 0] * LW[0] + rgb[..., 1] * LW[1] + rgb[..., 2] * LW[2]


def _gray3(g):
    return np.repeat(g[..., None], 3, -1)


def _col(c):
    return np.asarray(c, np.float32)[:3] / 255.0


def _premul_op(rgb, a, fn):
    """Chạy bộ lọc không gian trên ảnh premul để màu ở chỗ trong suốt không lem ra viền."""
    p = np.dstack([rgb * a[..., None], a]).astype(np.float32)
    p = fn(p)
    na = np.clip(p[..., 3], 0, 1)
    out = np.where(na[..., None] > 1e-5, p[..., :3] / np.maximum(na[..., None], 1e-5), 0)
    return np.clip(out, 0, 1).astype(np.float32), na.astype(np.float32)


def _gb(x, r):
    """Gaussian blur; bán kính lớn thì tính trên ảnh thu nhỏ (lệch trung bình dưới 1/255, nhanh hơn hàng chục lần)."""
    x, r = np.asarray(x, np.float32), max(0.3, float(r))
    h, w = x.shape[:2]
    f = min(int(r / 4), min(h, w) // 12)
    if f < 2:
        return cv2.GaussianBlur(x, (0, 0), r)
    H, W = (h + f - 1) // f, (w + f - 1) // f
    q = cv2.copyMakeBorder(x, 0, H * f - h, 0, W * f - w, cv2.BORDER_REFLECT_101)
    q = cv2.resize(q, (W, H), interpolation=cv2.INTER_AREA)
    s2 = r * r / (f * f) - 1 / 12.0 - 1 / 6.0                 # trừ phần nhoè sẵn do thu nhỏ rồi phóng to
    q = cv2.GaussianBlur(q, (0, 0), max(0.5, s2) ** 0.5, borderType=cv2.BORDER_REFLECT)
    q = cv2.copyMakeBorder(q, 1, 1, 1, 1, cv2.BORDER_REFLECT)
    return cv2.resize(q, ((W + 2) * f, (H + 2) * f), interpolation=cv2.INTER_LINEAR)[f:f + h, f:f + w]


def _chunks(fn, rgb, v):
    """Hàm điểm ảnh fn(rgb, v): chia dải ngang chạy song song (numpy nhả GIL) — nhanh hơn 2-4 lần với ảnh lớn."""
    h = rgb.shape[0]
    n = min(8, os.cpu_count() or 1)
    if n < 2 or rgb.ndim != 3 or h < 16 or h * rgb.shape[1] < 150_000:
        return fn(rgb, v)
    global _POOL
    if _POOL is None:
        _POOL = ThreadPoolExecutor(n)
    st = int(math.ceil(h / (n * 2)))
    return np.concatenate(list(_POOL.map(lambda y: fn(rgb[y:y + st], v), range(0, h, st))))


def _pt(fn):
    def run(rgb, a, v):
        return np.clip(_chunks(fn, rgb, v), 0, 1).astype(np.float32), a
    return run


@lru_cache(64)
def _wide(*luts):
    """Ghép các bảng tra nối tiếp (dạng bytes) thành một bảng 65536 mức."""
    g = np.linspace(0, 1, 65536, dtype=np.float32)
    for b in luts:
        g = _interp(g, np.frombuffer(b, np.float32))
    return g.astype(np.float32)


def _lut1(x, *luts):
    """Tra lần lượt các bảng 1 chiều (n mức trên 0..1) có nội suy. Ảnh lớn thì tra một lần qua bảng ghép sẵn: nhanh hơn ~10 lần."""
    if x.size < 4096:
        for lut in luts:
            x = _interp(x, lut)
        return x
    i = np.multiply(x, 65535, dtype=np.float32)
    i += 0.5
    np.clip(i, 0, 65535, out=i)
    return core.lut16(i.astype(np.uint16), _wide(*(np.asarray(b, np.float32).tobytes() for b in luts)))


def _interp(x, lut):
    n = len(lut) - 1
    f = np.clip(x, 0, 1) * n
    i = np.minimum(f.astype(np.int32), n - 1)
    d = f - i
    lo = lut[i]
    return lo + (lut[i + 1] - lo) * d


def _keep_lum(src, out):
    """Giữ độ sáng cũ (Preserve Luminosity), ép màu về trong 0..1 mà không lệch sắc."""
    l0 = _lum(src)[..., None]
    c = out + (l0 - _lum(out)[..., None])
    mn, mx = c.min(-1, keepdims=True), c.max(-1, keepdims=True)
    c = np.where(mn < 0, l0 + (c - l0) * l0 / np.maximum(l0 - mn, 1e-6), c)
    return np.where(mx > 1, l0 + (c - l0) * (1 - l0) / np.maximum(mx - l0, 1e-6), c)


# ---------------------------------------------------------------- chỉnh màu từng điểm ảnh
def p_brightness(x, v):
    """Đường cong Brightness/Contrast của Photoshop (hệ số đo từ ảnh mẫu, theo psd-tools - MIT)."""
    b, c = float(v.get("brightness", 0)), float(v.get("contrast", 0))
    t = np.linspace(0, 1, 1025)
    if v.get("legacy"):
        k = 100 / max(100 - c, 1e-6) if c > 0 else (100 + c) / 100
        y = (t + (b / 255 if c > 0 else 0) - 127 / 255) * k + 127 / 255 + (0 if c > 0 else b / 255)
        return _lut1(x, np.clip(y, 0, 1).astype(np.float32))
    b, c = b / 150, c / 100
    cs = curve_lut([[0, 0], [63, 63 - 25 * c], [191, 191 + 25 * c], [255, 255]])
    q = abs(b)
    h = 0.5 * (q * (1.65 * t ** 0.35 - t ** 10) + (1 - q) * (1.96 * t ** 0.4 + t ** 4) + t ** 1.25)
    bs = b * t * (1 - t) * h
    return _lut1(x, np.clip(np.interp(t, t - bs, cs + bs), 0, 1).astype(np.float32))


def _levels_lut(v, pg):
    g = lambda k, d: float(v.get(f"{pg}.{k}", v.get(k, d) if pg == "rgb" else d))
    b, w = g("black", 0) / 255.0, g("white", 255) / 255.0
    w = max(w, b + 1 / 255.0)
    t = np.linspace(0, 1, 1025)
    y = np.clip((t - b) / (w - b), 0, 1) ** (1.0 / max(0.05, g("gamma", 1.0)))
    ob, ow = g("out_black", 0) / 255.0, g("out_white", 255) / 255.0
    return (ob + y * (ow - ob)).astype(np.float32)


def p_levels(x, v):
    m = _levels_lut(v, "rgb")
    return np.stack([_lut1(x[..., i], _levels_lut(v, c), m) for i, c in enumerate("rgb")], -1)


def curve_lut(pts, n=1025):
    """Các điểm [[vào, ra]...] (0..255) -> bảng 0..1: đường cong bậc 3 tự nhiên, như Curves của Photoshop."""
    p = sorted((float(a), float(b)) for a, b in (pts or [[0, 0], [255, 255]]))
    xs, ys = [p[0][0]], [p[0][1]]
    for a, b in p[1:]:
        if a > xs[-1] + 1e-3:
            xs.append(a)
            ys.append(b)
    t = np.linspace(0, 255, n)
    if len(xs) == 1:
        return np.full(n, ys[0] / 255.0, np.float32)
    x, y = np.array(xs), np.array(ys)
    if len(xs) == 2:
        out = np.interp(t, x, y)
    else:
        h = np.diff(x)
        A = np.zeros((len(x), len(x)))
        r = np.zeros(len(x))
        A[0, 0] = A[-1, -1] = 1
        for i in range(1, len(x) - 1):
            A[i, i - 1], A[i, i], A[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
            r[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
        m = np.linalg.solve(A, r)
        i = np.clip(np.searchsorted(x, t, side="right") - 1, 0, len(x) - 2)
        a, b = (x[i + 1] - t) / h[i], (t - x[i]) / h[i]
        out = a * y[i] + b * y[i + 1] + ((a ** 3 - a) * m[i] + (b ** 3 - b) * m[i + 1]) * h[i] ** 2 / 6
        out = np.where(t < x[0], y[0], np.where(t > x[-1], y[-1], out))
    return np.clip(out / 255.0, 0, 1).astype(np.float32)


def p_curves(x, v):
    c = v.get("curve") or {}
    m = curve_lut(c.get("rgb"))
    out = []
    for i, k in enumerate("rgb"):
        out.append(_lut1(x[..., i], *([curve_lut(c[k])] if c.get(k) else []), m))
    return np.stack(out, -1)


def p_exposure(x, v):
    t = np.linspace(0, 1, 4097) ** 2.2 * 2.0 ** float(v.get("exposure", 0))
    y = np.clip(t + float(v.get("offset", 0)) / 100.0, 0, 1) ** (1 / 2.2 / min(9.99, max(0.01, float(v.get("gamma", 1)))))
    return _lut1(x, y.astype(np.float32))


def p_light(x, v):
    """Adjustment "Light": đường cong độ sáng gộp từ 6 thanh như Develop."""
    g = lambda k: float(v.get(k, 0)) / 100.0
    t = np.linspace(0, 1, 1025)
    y = np.clip(t * 2.0 ** (float(v.get("exposure", 0)) * 0.45), 0, 1)
    y = y + g("shadows") * 0.32 * y * (1 - y) ** 3 * 4 + g("highlights") * 0.32 * y ** 3 * (1 - y) * 4
    y = y + g("whites") * 0.12 * y ** 4 + g("blacks") * 0.12 * (1 - y) ** 6 * np.where(g("blacks") < 0, 1, 1)
    y = np.clip(y, 0, 1)
    c = g("contrast")
    y = y + (y - np.sin(2 * np.pi * y) / (2 * np.pi) - y) * c if c > 0 else 0.5 + (y - 0.5) * (1 + c * 0.6)
    y = np.maximum.accumulate(np.clip(y, 0, 1)).astype(np.float32)
    return _lut1(x, y)


def p_vibrance(x, v):
    g = _lum(x)[..., None]
    sat = x.max(-1, keepdims=True) - x.min(-1, keepdims=True)
    k = float(v.get("vibrance", 0)) / 100.0 * (1 - sat) + float(v.get("saturation", 0)) / 100.0
    return g + (x - g) * (1 + k)


HUES = (("red", 0), ("yellow", 60), ("green", 120), ("cyan", 180), ("blue", 240), ("magenta", 300))


def _lighten(x, li):
    return x * (1 + li) if li < 0 else x + (1 - x) * li


def p_hue_sat(x, v):
    x = np.clip(x, 0, 1).astype(np.float32)
    g = lambda k, d=0.0: float(v.get(k, v.get(k[2:], d) if k.startswith("m.") else d))
    if v.get("colorize"):
        hls = cv2.cvtColor(x, cv2.COLOR_RGB2HLS)
        hls[..., 0], hls[..., 2] = g("m.hue") % 360, min(1.0, max(0.0, g("m.saturation") / 100.0))
        hls[..., 1] = _lighten(hls[..., 1], g("m.lightness") / 100.0)
        return cv2.cvtColor(hls, cv2.COLOR_HLS2RGB)
    li = g("m.lightness") / 100.0
    hls = cv2.cvtColor(_lighten(x, li) if li else x, cv2.COLOR_RGB2HLS)
    H = hls[..., 0]
    gain = lambda q: q / (1.01 - q) if q > 0 else q            # tăng bão hoà cộng dồn theo q / (1 - q), giảm theo q
    dh, ds, dl = g("m.hue"), 0.0, None
    for name, c in HUES:
        a, b, e = g(name + ".hue"), g(name + ".saturation") / 100.0, g(name + ".lightness") / 100.0
        if not (a or b or e):
            continue
        r = v.get(name + ".range") or [c - 45, c - 15, c + 15, c + 45]
        q = (H - r[0]) % 360                                    # dải màu hình thang: 0 -> 1 -> 0
        r1, r2, r3 = ((t - r[0]) % 360 for t in r[1:])
        w = np.clip(np.minimum(q / max(r1, 1e-3), (r3 - q) / max(r3 - r2, 1e-3)), 0, 1)
        dh = dh + a * w
        if b > 0:
            t = b * (1 - (1 - w) ** (1.5 / (1.05 - b ** 4)))
            ds = ds + t / (1.01 - t)
        elif b:
            ds = ds + b * w
        if e:
            dl = e * w if dl is None else np.clip(dl + e * w, -1, 1)
    if dl is not None:                                          # sáng / tối theo dải màu: tính trong HSV
        hsv = cv2.cvtColor(cv2.cvtColor(hls, cv2.COLOR_HLS2RGB), cv2.COLOR_RGB2HSV)
        S, V = hsv[..., 1].copy(), hsv[..., 2]
        hsv[..., 2] = np.where(dl >= 0, V, V * (1 + dl * S))
        d = 1 / (S + 1e-3)
        hsv[..., 1] = np.clip(np.where(dl >= 0, S * (1 - dl), 1 + (d - 1) / np.minimum(np.abs(dl) - d + 1e-3, -1e-3)), 0, 1)
        hls[..., 1:] = cv2.cvtColor(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), cv2.COLOR_RGB2HLS)[..., 1:]
    hls[..., 0] = (H + dh) % 360
    S = np.clip(hls[..., 2] * (1 + gain(g("m.saturation") / 100.0)), 0, 1)          # Master trước, từng dải màu sau
    hls[..., 2] = np.clip(S * np.maximum(1 + ds, 0), 0, 1)
    return cv2.cvtColor(hls, cv2.COLOR_HLS2RGB)


def p_color_balance(x, v):
    l = (x.max(-1) + x.min(-1))[..., None] * 0.5
    a, b = 0.25, 0.333
    w = {"sh": np.clip((l - b) / -a + 0.5, 0, 1) * 0.35, "mid": 1.4 * l * (1 - l),
         "hi": np.clip((l + b - 1) / a + 0.5, 0, 1) * 0.35}
    out = x
    for t, wt in w.items():
        sh = np.array([float(v.get(f"{t}.{k}", v.get(k, 0) if t == "mid" else 0))
                       for k in ("cyan_red", "magenta_green", "yellow_blue")], np.float32) / 100.0
        if sh.any():
            out = out + sh * wt
    if out is x:
        return x
    out = np.clip(out, 0, 1)
    return _keep_lum(x, out) if v.get("keep", 1) else out


BW_KEYS = ("red", "yellow", "green", "cyan", "blue", "magenta")


def p_bw(x, v):
    """Black & White: độ xám = nhỏ nhất + (giữa - nhỏ) × màu phụ + (lớn - giữa) × màu chính, như Photoshop."""
    k = [float(v.get(n, d)) / 100.0 for n, d in zip(BW_KEYS, (40, 60, 40, 60, 20, 80))]
    mx, mn = x.max(-1), x.min(-1)
    mid = x.sum(-1) - mx - mn
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    pri = np.where(r >= mx, k[0], np.where(g >= mx, k[2], k[4]))
    sec = np.where(b <= mn, k[1], np.where(r <= mn, k[3], k[5]))
    out = _gray3(np.clip(mn + (mid - mn) * sec + (mx - mid) * pri, 0, 1))
    if v.get("tint"):
        c = _col(v.get("tint_color", (225, 211, 179)))
        out = _keep_lum(out, out + (c - _lum(c)) * 1.0)
    return out


def p_photo_filter(x, v):
    c = _col(v.get("color", (236, 138, 0)))
    d = float(v.get("density", 25)) / 100.0
    out = x * (1 - d + d * c ** 2.2) ** (1 / 2.2)            # nhân màu kính lọc trong ánh sáng tuyến tính
    return _keep_lum(x, out) if v.get("keep", 1) else out


def p_mixer(x, v):
    d = {"r": (100, 0, 0), "g": (0, 100, 0), "b": (0, 0, 100)}
    rows = [[float(v.get(f"{ch}.{s}", d[ch][i])) / 100.0 for i, s in enumerate("rgb")]
            + [float(v.get(f"{ch}.const", 0)) / 100.0] for ch in "rgb"]
    M = np.array(rows, np.float32)
    if v.get("mono"):
        return _gray3(np.clip(x @ M[0, :3] + M[0, 3], 0, 1))
    return x @ M[:, :3].T + M[:, 3]


SEL_RANGES = (("red", "Reds"), ("yellow", "Yellows"), ("green", "Greens"), ("cyan", "Cyans"), ("blue", "Blues"),
              ("magenta", "Magentas"), ("white", "Whites"), ("neutral", "Neutrals"), ("black", "Blacks"))


def p_selective(x, v):
    mx, mn = x.max(-1), x.min(-1)
    mid = x.sum(-1) - mx - mn
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    hi, lo = mx - mid, mid - mn
    w = {"red": lambda: np.where(r >= mx, hi, 0), "yellow": lambda: np.where(b <= mn, lo, 0),
         "green": lambda: np.where(g >= mx, hi, 0), "cyan": lambda: np.where(r <= mn, lo, 0),
         "blue": lambda: np.where(b >= mx, hi, 0), "magenta": lambda: np.where(g <= mn, lo, 0),
         "white": lambda: np.clip((mn - 0.5) * 2, 0, 1), "black": lambda: np.clip((0.5 - mx) * 2, 0, 1),
         "neutral": lambda: np.clip(1 - np.abs(mx - 0.5) - np.abs(mn - 0.5), 0, 1)}
    rel = not v.get("absolute")
    d = np.zeros_like(x)
    for name, _ in SEL_RANGES:
        c, m, y, k = (float(v.get(f"{name}.{s}", 0)) / 100.0 for s in "cmyk")
        if not (c or m or y or k):
            continue
        wt = w[name]()
        for i, adj in enumerate((c, m, y)):
            q = (-1 - adj) * k - adj
            xi = x[..., i]
            d[..., i] += np.clip(q * (1 - xi) if rel else q, -xi, 1 - xi) * wt
    return x + d


def p_gradmap(x, v):
    st = v.get("stops") or [(0, v.get("c1", (0, 0, 0))), (1, v.get("c2", (255, 255, 255)))]
    st = sorted((float(p), tuple(c)) for p, c in st)
    t = np.linspace(0, 1, 1025)
    if v.get("reverse"):
        t = 1 - t
    lut = np.stack([np.interp(t, [p for p, _ in st], [c[i] / 255.0 for _, c in st]) for i in range(3)], -1)
    l = x[..., 0] * 0.3 + x[..., 1] * 0.59 + x[..., 2] * 0.11
    return np.stack([_lut1(l, lut[:, i].astype(np.float32)) for i in range(3)], -1)


def p_invert(x, v):
    return 1 - x


def p_desat(x, v):
    return _gray3((x.max(-1) + x.min(-1)) * 0.5)


def p_threshold(x, v):
    l = np.round((x[..., 0] * 0.3 + x[..., 1] * 0.59 + x[..., 2] * 0.11) * 255)
    return _gray3((l >= float(v.get("level", 128))).astype(np.float32))


def p_posterize(x, v):
    n = max(2, int(v.get("levels", 4)))
    return np.minimum(np.floor(np.round(np.clip(x, 0, 1) * 255) / 256 * n), n - 1) / (n - 1)


def p_solarize(x, v):
    return np.where(x > 0.5, 1 - x, x)


# ---- 3D LUT (.cube)
def read_cube(path):
    """File .cube -> {"size", "data" (base64 float16, thứ tự R nhanh nhất), "name"}."""
    n, dmin, dmax, vals = 0, [0.0] * 3, [1.0] * 3, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.split()
            if not p or p[0].startswith("#"):
                continue
            k = p[0].upper()
            if k == "LUT_3D_SIZE":
                n = int(p[1])
            elif k == "LUT_1D_SIZE":
                raise ValueError("LUT 1D chưa hỗ trợ, cần LUT 3D")
            elif k == "DOMAIN_MIN":
                dmin = [float(t) for t in p[1:4]]
            elif k == "DOMAIN_MAX":
                dmax = [float(t) for t in p[1:4]]
            elif k[0] in "-0123456789.":
                vals.append([float(t) for t in p[:3]])
    if not 2 <= n <= 129 or len(vals) != n ** 3:
        raise ValueError("File .cube không hợp lệ")
    if any(abs(a) > 1e-6 for a in dmin) or any(abs(a - 1) > 1e-6 for a in dmax):
        raise ValueError("LUT có miền giá trị khác 0..1, chưa hỗ trợ")
    return {"size": n, "data": base64.b64encode(np.array(vals, np.float16).tobytes()).decode("ascii"),
            "name": os.path.splitext(os.path.basename(path))[0]}


_LUTS: dict = {}


def p_lookup(x, v):
    lt = v.get("lut")
    if not lt:
        return x
    n = int(lt["size"])
    key = (n, hash(lt["data"]))
    L = _LUTS.get(key)
    if L is None:
        L = np.frombuffer(base64.b64decode(lt["data"]), np.float16).astype(np.float32).reshape(n, n, n, 3).transpose(2, 1, 0, 3)
        if len(_LUTS) > 6:
            _LUTS.clear()
        L = _LUTS[key] = colorlut.texture(L)
    out = colorlut.lookup(L, np.clip(x, 0, 1))
    s = float(v.get("strength", 100)) / 100.0
    return x + (out - x) * s


# ---------------------------------------------------------------- chỉnh màu theo cả ảnh
def f_clarity(rgb, a, v):
    """Clarity and Dehaze (dùng được làm lớp chỉnh màu; v["_s"]: tỉ lệ dựng so với tài liệu)."""
    s = float(v.get("_s", 1.0))
    c, h = float(v.get("clarity", 0)) / 100.0, float(v.get("dehaze", 0)) / 100.0
    out = rgb
    if h:
        dark = _gb(cv2.erode(rgb.min(-1), np.ones((3, 3), np.uint8)), 40 * s)
        if h > 0:
            t = np.clip(1 - 0.85 * h * dark, 0.15, 1)[..., None]
            out = (out - 0.92) / t + 0.92
        else:
            out = out + (0.9 - out) * (-h) * 0.55
        out = np.clip(out, 0, 1)
    if c:
        l = _lum(out)
        d = l - _gb(l, 35 * s)
        d = d * (1 - np.abs(2 * l - 1) ** 2) * c * 1.1
        out = out + d[..., None]
    return np.clip(out, 0, 1).astype(np.float32), a


def f_shadows_highlights(rgb, a, v):
    sh, hi = float(v.get("shadows", 35)) / 100.0, float(v.get("highlights", 0)) / 100.0
    l = _lum(rgb)
    r = float(v.get("radius", 30))
    m = cv2.GaussianBlur(l, (0, 0), max(0.5, r)) if r > 0 else l
    ws, wh = np.clip(1 - m / 0.6, 0, 1) ** 1.2, np.clip((m - 0.4) / 0.6, 0, 1) ** 1.2
    g = 1 - 0.62 * sh * ws + 1.3 * hi * wh
    nl = np.clip(l, 1e-4, 1) ** g
    k = (nl / np.maximum(l, 1e-4))[..., None]
    out = rgb * np.minimum(k, 6)
    cc = float(v.get("color", 20)) / 100.0
    if cc:
        out = nl[..., None] + (out - nl[..., None]) * (1 + cc * np.abs(k - 1).clip(0, 1))
    return np.clip(out, 0, 1).astype(np.float32), a


def _stretch(x, w, clip):
    lo, hi = np.quantile(x[w], [clip, 1 - clip]) if w.any() else (0, 1)
    return (0.0, 1.0) if hi - lo < 0.02 else (float(lo), float(hi))


def auto_levels(rgb, a, mode="tone"):
    """Auto Tone (từng kênh) / Auto Contrast (chung 3 kênh) / Auto Color (từng kênh + cân trung tính)
    -> thông số Levels tương ứng (dùng được cho lớp chỉnh màu)."""
    w = a > 0.5
    v = {}
    if mode == "contrast":
        q = [_stretch(rgb[..., i], w, 0.001) for i in range(3)]
        lo, hi = min(t[0] for t in q), max(t[1] for t in q)
        return {"rgb.black": lo * 255, "rgb.white": max(hi, lo + 0.02) * 255}
    q = [_stretch(rgb[..., i], w, 0.001 if mode == "tone" else 0.003) for i in range(3)]
    for c, (lo, hi) in zip("rgb", q):
        v[c + ".black"], v[c + ".white"] = lo * 255, hi * 255
    if mode == "color" and w.any():
        out = np.stack([np.clip((rgb[..., i] - lo) / (hi - lo), 0, 1) for i, (lo, hi) in enumerate(q)], -1)
        sat, l = out.max(-1) - out.min(-1), _lum(out)
        neu = w & (sat < 0.25) & (l > 0.15) & (l < 0.9)
        if neu.sum() > 200:
            m = out[neu].mean(0)
            t = float(m.mean())
            for i, c in enumerate("rgb"):     # gamma từng kênh để phần gần trung tính về xám
                g = np.log(max(t, 1e-3)) / np.log(max(float(m[i]), 1e-3))
                v[c + ".gamma"] = 1 / float(np.clip(g, 0.6, 1.6))
    return v


def f_auto(rgb, a, v):
    return p_levels(rgb, auto_levels(rgb, a, v.get("mode", "tone"))), a


def f_equalize(rgb, a, v):
    l = np.clip(rgb * 255, 0, 255).astype(np.uint8)
    h = np.bincount(l[a > 0.5].ravel(), minlength=256).astype(np.float64) if (a > 0.5).any() else np.ones(256)
    c = np.cumsum(h) / max(1.0, h.sum())
    return c[l].astype(np.float32), a


def f_camera_raw(rgb, a, v):
    """Camera Raw Filter: dùng chính bộ chỉnh của module Develop."""
    from autoedit.engine import develop as dv
    e = {k: float(x) for k, x in v.items() if x and not k.startswith("_")}
    e["auto"] = False
    return np.clip(dv.apply_global(rgb.astype(np.float32), e), 0, 1).astype(np.float32), a


# ---------------------------------------------------------------- làm mờ
def f_average(rgb, a, v):
    w = float(a.sum())
    m = (rgb * a[..., None]).sum((0, 1)) / w if w > 0 else np.zeros(3)
    return np.broadcast_to(m.astype(np.float32), rgb.shape).copy(), a


def f_blur(rgb, a, v):
    return _premul_op(rgb, a, lambda p: _gb(p, v["radius"]))


def f_box(rgb, a, v):
    k = int(v["radius"]) * 2 + 1
    return _premul_op(rgb, a, lambda p: cv2.blur(p, (k, k), borderType=cv2.BORDER_REPLICATE))


def _disk(r):
    n = int(math.ceil(r))
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    k = np.clip(r + 0.5 - np.hypot(xx, yy), 0, 1).astype(np.float32)
    return k / k.sum()


def f_lens_blur(rgb, a, v):
    """Mờ ống kính: nhoè hình tròn, điểm sáng nở thành đốm bokeh."""
    r = max(0.6, float(v["radius"]))
    b = 1 + float(v.get("bright", 30)) / 12.0

    def fn(p):
        q = p.copy()
        q[..., :3] = np.power(np.maximum(q[..., :3], 0), b)
        q = cv2.filter2D(q, -1, _disk(r), borderType=cv2.BORDER_REPLICATE)
        q[..., :3] = np.power(np.maximum(q[..., :3], 0), 1 / b)
        return q
    return _premul_op(rgb, a, fn)


def f_motion(rgb, a, v):
    d = max(1, int(v["distance"]))
    k = np.zeros((2 * d + 1, 2 * d + 1), np.float32)
    t = math.radians(v["angle"])
    cv2.line(k, (int(round(d - d * math.cos(t))), int(round(d + d * math.sin(t)))),
             (int(round(d + d * math.cos(t))), int(round(d - d * math.sin(t)))), 1.0, 1, cv2.LINE_AA)
    k /= k.sum()
    return _premul_op(rgb, a, lambda p: cv2.filter2D(p, -1, k, borderType=cv2.BORDER_REPLICATE))


def _center(v, w, h):
    return w * float(v.get("cx", 50)) / 100.0, h * float(v.get("cy", 50)) / 100.0


def f_radial(rgb, a, v):
    """Radial Blur: Spin (xoay quanh tâm) hoặc Zoom (toả từ tâm)."""
    h, w = a.shape
    cx, cy = _center(v, w, h)
    amt = float(v["amount"])
    n = int(np.clip(amt * 0.8, 6, 48))

    def fn(p):
        out = np.zeros_like(p)
        for i in range(n):
            t = (i / (n - 1) - 0.5) if v.get("mode", 0) == 0 else i / (n - 1)
            if v.get("mode", 0) == 0:
                M = cv2.getRotationMatrix2D((cx, cy), t * amt * 0.6, 1.0)
            else:
                M = cv2.getRotationMatrix2D((cx, cy), 0, 1 + t * amt / 100.0 * 0.6)
            out += cv2.warpAffine(p, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return out / n
    return _premul_op(rgb, a, fn)


def f_surface(rgb, a, v):
    """Surface Blur: làm mịn mảng phẳng, giữ cạnh."""
    r, t = float(v["radius"]), float(v["threshold"]) / 255.0
    f = min(1.0, 5.0 / max(r, 1))            # bán kính lớn: tính trên ảnh nhỏ rồi đưa chi tiết cạnh về bằng guided filter
    x = rgb.astype(np.float32)
    if f < 1:
        h, w = a.shape
        sm = cv2.resize(x, (max(2, int(w * f)), max(2, int(h * f))), interpolation=cv2.INTER_AREA)
        sm = cv2.bilateralFilter(sm, 0, t * 1.2, r * f)
        up = cv2.resize(sm, (w, h), interpolation=cv2.INTER_CUBIC)
        d = np.abs(x - up).max(-1, keepdims=True)
        k = np.clip((d - t) / max(t, 1e-3), 0, 1)
        return np.clip(up + (x - up) * k, 0, 1), a
    return np.clip(cv2.bilateralFilter(x, 0, t * 1.2, max(1.0, r)), 0, 1), a


def _depth_blur(rgb, a, m, r):
    """Mờ thay đổi theo bản đồ m (0 = nét, 1 = mờ nhất)."""
    def fn(p):
        lv = [p, _gb(p, r * 0.25), _gb(p, r * 0.5), _gb(p, r)]
        t = np.clip(m, 0, 1) * 3
        out = np.zeros_like(p)
        for i, q in enumerate(lv):
            out += q * np.clip(1 - np.abs(t - i), 0, 1)[..., None]
        return out
    return _premul_op(rgb, a, fn)


def f_tilt_shift(rgb, a, v):
    h, w = a.shape
    cx, cy = _center(v, w, h)
    t = math.radians(float(v.get("angle", 0)))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.abs((xx - cx) * math.sin(t) + (yy - cy) * math.cos(t)) / h
    f = float(v["focus"]) / 200.0
    return _depth_blur(rgb, a, (d - f) / max(0.02, float(v["fall"]) / 100.0), float(v["radius"]))


def f_iris(rgb, a, v):
    h, w = a.shape
    cx, cy = _center(v, w, h)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    R = float(v["focus"]) / 100.0
    d = np.hypot((xx - cx) / (w / 2), (yy - cy) / (h / 2))
    return _depth_blur(rgb, a, (d - R) / max(0.05, float(v["fall"]) / 100.0), float(v["radius"]))


# ---------------------------------------------------------------- làm nét
def f_unsharp(rgb, a, v):
    d = rgb - _gb(rgb, v["radius"])
    t = float(v.get("threshold", 0))
    if t > 0:
        d = np.where(np.abs(d) * 255 >= t, d, 0)
    return np.clip(rgb + d * float(v["amount"]) / 100.0, 0, 1).astype(np.float32), a


def _sharp(amount, r=0.8, edges=False):
    def fn(rgb, a, v):
        d = rgb - _gb(rgb, r)
        if edges:
            l = _lum(rgb)
            e = np.hypot(cv2.Sobel(l, cv2.CV_32F, 1, 0), cv2.Sobel(l, cv2.CV_32F, 0, 1))
            d = d * np.clip(e * 2.5 - 0.15, 0, 1)[..., None]
        return np.clip(rgb + d * amount, 0, 1).astype(np.float32), a
    return fn


def f_smart_sharpen(rgb, a, v):
    """Smart Sharpen: khử mờ lặp (Van Cittert) trên độ sáng, chặn viền sáng, giảm nhiễu ở mảng phẳng."""
    r, k = float(v["radius"]), float(v["amount"]) / 100.0
    l = _lum(rgb)
    x = l.copy()
    for _ in range(3):
        x = x + (l - _gb(x, r)) * 0.5
    d = (x - l) * k
    lo = cv2.erode(l, np.ones((3, 3), np.uint8))
    hi = cv2.dilate(l, np.ones((3, 3), np.uint8))
    m = 0.02 + 0.1 * k
    nl = np.clip(l + d, lo - m, hi + m)
    n = float(v.get("noise", 10)) / 100.0
    if n:
        e = _gb(np.abs(l - _gb(l, 1.5)), 2)
        nl = l + (nl - l) * np.clip(e / (0.02 * n + 1e-4), 0, 1)
    return np.clip(rgb + (nl - l)[..., None], 0, 1).astype(np.float32), a


# ---------------------------------------------------------------- nhiễu
def f_noise(rgb, a, v):
    rng = np.random.default_rng(1234)
    amt = float(v["amount"]) / 100.0 * 0.5
    sh = rgb.shape[:2] + ((1,) if v.get("mono", 1) >= 0.5 else (3,))
    n = rng.standard_normal(sh, np.float32) * amt if v.get("dist", 0) == 0 else (rng.random(sh, np.float32) - 0.5) * amt * 3.4
    return np.clip(rgb + n, 0, 1).astype(np.float32), a


def _u8(x):
    return np.clip(x * 255 + 0.5, 0, 255).astype(np.uint8)


def f_median(rgb, a, v):
    return cv2.medianBlur(_u8(rgb), min(101, int(v["radius"]) * 2 + 1)).astype(np.float32) / 255.0, a


def f_despeckle(rgb, a, v):
    m = cv2.medianBlur(_u8(rgb), 3).astype(np.float32) / 255.0
    l = _lum(rgb)
    e = np.clip(np.hypot(cv2.Sobel(l, cv2.CV_32F, 1, 0), cv2.Sobel(l, cv2.CV_32F, 0, 1)) - 0.25, 0, 1)[..., None]
    return m + (rgb - m) * np.minimum(1, e * 3), a


def f_dust(rgb, a, v):
    m = cv2.medianBlur(_u8(rgb), min(101, int(v["radius"]) * 2 + 1)).astype(np.float32) / 255.0
    d = np.abs(rgb - m).max(-1, keepdims=True) * 255 > float(v.get("threshold", 0))
    return np.where(d, m, rgb), a


def f_reduce_noise(rgb, a, v):
    k, c = float(v["strength"]) / 10.0, float(v["color"]) / 100.0
    ycc = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2YCrCb)
    y = ycc[..., 0]
    ys = cv2.bilateralFilter(y, 0, 0.02 + 0.09 * k, 1.5 + 2 * k)
    dt = float(v.get("detail", 60)) / 100.0
    ycc[..., 0] = y + (ys - y) * k * (1 - 0.5 * dt)
    if c:
        for i in (1, 2):
            ycc[..., i] += (cv2.bilateralFilter(ycc[..., i], 0, 0.12, 6) - ycc[..., i]) * c
    return np.clip(cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB), 0, 1), a


def f_grain(rgb, a, v):
    rng = np.random.default_rng(99)
    h, w = a.shape
    s = max(1.0, float(v["size"]) / 12.0)
    n = rng.standard_normal((int(h / s) + 2, int(w / s) + 2), np.float32)
    n = cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC)
    l = _lum(rgb)
    return np.clip(rgb + (n * float(v["amount"]) / 100.0 * 0.22 * (0.35 + 0.65 * (1 - np.abs(2 * l - 1))))[..., None],
                   0, 1).astype(np.float32), a


# ---------------------------------------------------------------- pixelate
def f_pixelate(rgb, a, v):
    c = max(2, int(v["cell"]))
    h, w = a.shape

    def fn(p):
        ph, pw = -h % c, -w % c
        q = cv2.copyMakeBorder(p, 0, ph, 0, pw, cv2.BORDER_REPLICATE)
        sm = cv2.resize(q, (q.shape[1] // c, q.shape[0] // c), interpolation=cv2.INTER_AREA)
        return cv2.resize(sm, (q.shape[1], q.shape[0]), interpolation=cv2.INTER_NEAREST)[:h, :w]
    return _premul_op(rgb, a, fn)


def _cells(h, w, c, seed=5):
    """Ô Voronoi ngẫu nhiên cỡ ~c px -> (chỉ số ô mỗi điểm, toạ độ tâm)."""
    rng = np.random.default_rng(seed)
    gy, gx = int(math.ceil(h / c)) + 2, int(math.ceil(w / c)) + 2
    jx, jy = rng.random((gy, gx), np.float32), rng.random((gy, gx), np.float32)
    px, py = (np.arange(gx)[None] - 1 + jx) * c, (np.arange(gy)[:, None] - 1 + jy) * c
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    iy, ix = (yy / c).astype(np.int32) + 1, (xx / c).astype(np.int32) + 1
    best = np.full((h, w), 1e9, np.float32)
    idx = np.zeros((h, w), np.int32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            y2, x2 = np.clip(iy + dy, 0, gy - 1), np.clip(ix + dx, 0, gx - 1)
            d = (px[y2, x2] - xx) ** 2 + (py[y2, x2] - yy) ** 2
            m = d < best
            best[m] = d[m]
            idx[m] = (y2 * gx + x2)[m]
    return idx, px.ravel(), py.ravel(), np.sqrt(best)


def f_crystallize(rgb, a, v):
    h, w = a.shape
    idx, *_ = _cells(h, w, max(3, float(v["cell"])))

    def fn(p):
        n = int(idx.max()) + 1
        cnt = np.maximum(np.bincount(idx.ravel(), minlength=n), 1)
        cols = np.stack([np.bincount(idx.ravel(), p[..., i].ravel(), n) / cnt for i in range(4)], -1).astype(np.float32)
        return cols[idx]
    return _premul_op(rgb, a, fn)


def f_pointillize(rgb, a, v):
    h, w = a.shape
    c = max(3, float(v["cell"]))
    idx, px, py, d = _cells(h, w, c)
    cx, cy = np.clip(px, 0, w - 1).astype(np.int32), np.clip(py, 0, h - 1).astype(np.int32)
    bl = _gb(rgb, c * 0.3)
    col = bl[cy, cx][idx]
    k = np.clip(c * 0.52 - d + 0.5, 0, 1)[..., None]
    return col * k + _col(v.get("bg", (255, 255, 255))) * (1 - k), a


def f_fragment(rgb, a, v):
    def fn(p):
        q = np.pad(p, ((4, 4), (4, 4), (0, 0)), "edge")
        h, w = p.shape[:2]
        return (q[0:h, 0:w] + q[0:h, 8:w + 8] + q[8:h + 8, 0:w] + q[8:h + 8, 8:w + 8]) / 4
    return _premul_op(rgb, a, fn)


def _screen(h, w, cell, ang):
    """Lưới chấm in (0..1): giá trị ngưỡng tại từng điểm."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = math.radians(ang)
    u = (xx * math.cos(t) + yy * math.sin(t)) * math.pi / cell
    q = (-xx * math.sin(t) + yy * math.cos(t)) * math.pi / cell
    return (np.cos(u) * np.cos(q) + 1) / 2


def f_halftone_color(rgb, a, v):
    """Color Halftone: tách C M Y K thành chấm tròn nghiêng góc khác nhau như in lụa."""
    r = max(3.0, float(v["radius"]))
    h, w = a.shape
    k = 1 - rgb.max(-1)
    cmy = (1 - rgb - k[..., None]) / np.maximum(1 - k[..., None], 1e-4)
    out = np.ones_like(rgb)
    soft = 0.9 / r
    for ch, ang in ((0, 108 - 90), (1, 162 - 90), (2, 0)):
        dot = np.clip((_gb(cmy[..., ch], r * 0.3) - (1 - _screen(h, w, r, ang))) / soft + 0.5, 0, 1)
        out[..., ch] *= 1 - dot
    dot = np.clip((_gb(k, r * 0.3) - (1 - _screen(h, w, r, 45))) / soft + 0.5, 0, 1)
    return out * (1 - dot[..., None]), a


def f_halftone(rgb, a, v):
    """Halftone Pattern: chấm / vạch / vòng tròn hai màu."""
    r = max(2.0, float(v["size"]))
    h, w = a.shape
    l = np.clip((_gb(_lum(rgb), r * 0.35) - 0.5) * (1 + float(v.get("contrast", 5)) / 10.0) + 0.5, 0, 1)
    m = int(v.get("mode", 0))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if m == 1:
        s = (np.cos((xx * 0.7071 + yy * 0.7071) * 2 * math.pi / r) + 1) / 2
    elif m == 2:
        s = (np.cos(np.hypot(xx - w / 2, yy - h / 2) * 2 * math.pi / r) + 1) / 2
    else:
        s = _screen(h, w, r, 45)
    k = np.clip((l - s) / (1.2 / r) + 0.5, 0, 1)[..., None]
    return _col(v.get("fg", (0, 0, 0))) * (1 - k) + _col(v.get("bg", (255, 255, 255))) * k, a


# ---------------------------------------------------------------- biến dạng
def _remap(rgb, a, fn, border=cv2.BORDER_REPLICATE):
    h, w = a.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    mx, my = fn(xx, yy, w, h)
    return _premul_op(rgb, a, lambda p: cv2.remap(p, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR,
                                                  borderMode=border))


def _norm(xx, yy, w, h, v):
    cx, cy = _center(v, w, h)
    dx, dy = (xx - cx) / (w / 2), (yy - cy) / (h / 2)
    return cx, cy, dx, dy, np.hypot(dx, dy)


def f_twirl(rgb, a, v):
    def fn(xx, yy, w, h):
        cx, cy, dx, dy, r = _norm(xx, yy, w, h, v)
        t = math.radians(float(v["angle"])) * np.clip(1 - r, 0, 1) ** 2
        c, s = np.cos(t), np.sin(t)
        X, Y = xx - cx, yy - cy
        return cx + X * c + Y * s, cy - X * s + Y * c
    return _remap(rgb, a, fn)


def f_pinch(rgb, a, v):
    k = float(v["amount"]) / 100.0

    def fn(xx, yy, w, h):
        cx, cy, dx, dy, r = _norm(xx, yy, w, h, v)
        q = np.where(r < 1, np.power(np.maximum(np.sin(np.clip(r, 0, 1) * math.pi / 2), 1e-4), -k), 1)
        return cx + (xx - cx) * q, cy + (yy - cy) * q
    return _remap(rgb, a, fn)


def f_spherize(rgb, a, v):
    k = float(v["amount"]) / 100.0

    def fn(xx, yy, w, h):
        cx, cy, dx, dy, r = _norm(xx, yy, w, h, v)
        m = int(v.get("mode", 0))
        rr = np.abs(dx) if m == 1 else np.abs(dy) if m == 2 else r
        rr = np.clip(rr, 1e-4, 1)
        s = (np.arcsin(rr) / (math.pi / 2)) / rr if k > 0 else np.sin(rr * math.pi / 2) / rr
        q = np.where((r if m == 0 else rr) < 1, 1 + (s - 1) * abs(k), 1)
        return cx + (xx - cx) * (1 if m == 2 else q), cy + (yy - cy) * (1 if m == 1 else q)
    return _remap(rgb, a, fn)


def f_ripple(rgb, a, v):
    k = float(v["amount"]) / 100.0
    L = {0: 6.0, 1: 14.0, 2: 32.0}[int(v.get("size", 1))]

    def fn(xx, yy, w, h):
        return xx + np.sin(yy * 2 * math.pi / L) * L * 0.18 * k, yy + np.sin(xx * 2 * math.pi / L) * L * 0.18 * k
    return _remap(rgb, a, fn)


def f_wave(rgb, a, v):
    A, L = float(v["amp"]), max(2.0, float(v["length"]))

    def fn(xx, yy, w, h):
        f = (lambda t: 2 / math.pi * np.arcsin(np.sin(t))) if v.get("mode", 0) == 1 else \
            (lambda t: np.sign(np.sin(t))) if v.get("mode", 0) == 2 else np.sin
        return xx + A * f(yy * 2 * math.pi / L), yy + A * float(v.get("vert", 0)) / 100.0 * f(xx * 2 * math.pi / L)
    return _remap(rgb, a, fn)


def f_zigzag(rgb, a, v):
    k, n = float(v["amount"]) / 100.0, float(v["ridges"])

    def fn(xx, yy, w, h):
        cx, cy, dx, dy, r = _norm(xx, yy, w, h, v)
        s = np.sin(r * n * 2 * math.pi) * k * 0.12 * np.clip(1 - r, 0, 1)
        return xx + (xx - cx) * s, yy + (yy - cy) * s
    return _remap(rgb, a, fn)


def f_shear(rgb, a, v):
    k = float(v["amount"]) / 100.0

    def fn(xx, yy, w, h):
        t = yy / max(1, h - 1)
        s = np.sin(t * math.pi) if v.get("mode", 0) == 0 else (t - 0.5) * 2
        mx = xx - s * k * w * 0.5
        return (mx % w if v.get("wrap") else mx), yy
    return _remap(rgb, a, fn)


def f_polar(rgb, a, v):
    def fn(xx, yy, w, h):
        cx, cy = w / 2, h / 2
        if v.get("mode", 0) == 0:                    # chữ nhật -> cực
            dx, dy = (xx - cx) / (w / 2), (yy - cy) / (h / 2)
            return (np.arctan2(dx, -dy) / (2 * math.pi) + 0.5) * (w - 1), np.hypot(dx, dy) * (h - 1)
        t, r = (xx / w - 0.5) * 2 * math.pi, yy / h
        return cx + np.sin(t) * r * w / 2, cy - np.cos(t) * r * h / 2
    return _remap(rgb, a, fn)


def f_offset(rgb, a, v):
    h, w = a.shape
    dx, dy = int(v["dx"]), int(v["dy"])
    p = np.dstack([rgb, a])
    if v.get("mode", 0) == 0:
        p = np.roll(p, (dy, dx), (0, 1))
    else:
        p = cv2.warpAffine(p, np.float32([[1, 0, dx], [0, 1, dy]]), (w, h),
                           borderMode=cv2.BORDER_REPLICATE if v["mode"] == 1 else cv2.BORDER_CONSTANT)
    return p[..., :3], p[..., 3]


def f_lens(rgb, a, v):
    """Lens Correction: méo thùng / gối, tối góc, phối cảnh dọc / ngang, xoay."""
    k = float(v.get("distort", 0)) / 100.0 * 0.35
    pv, ph = float(v.get("vert", 0)) / 100.0, float(v.get("horz", 0)) / 100.0
    t, sc = math.radians(float(v.get("angle", 0))), float(v.get("scale", 100)) / 100.0

    def fn(xx, yy, w, h):
        R = math.hypot(w, h) / 2
        x, y = (xx - w / 2) / R / sc, (yy - h / 2) / R / sc
        x, y = x * math.cos(t) + y * math.sin(t), -x * math.sin(t) + y * math.cos(t)
        d = 1 + pv * 0.6 * y + ph * 0.6 * x
        x, y = x / d, y / d
        q = 1 + k * (x * x + y * y)
        return x * q * R + w / 2, y * q * R + h / 2
    rgb, a = _remap(rgb, a, fn, cv2.BORDER_CONSTANT)
    vg = float(v.get("vignette", 0)) / 100.0
    if vg:
        h, w = a.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = np.hypot(xx - w / 2, yy - h / 2) / (math.hypot(w, h) / 2)
        g = 1 + vg * np.clip((r - 0.35) / 0.65, 0, 1) ** 2 * (1.0 if vg > 0 else 0.95)
        rgb = np.clip(rgb * g[..., None], 0, 1)
    return rgb, a


# ---------------------------------------------------------------- dựng hình
def _fractal(h, w, seed, base=None):
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros((h, w), np.float32), 1.0, 0.0
    n = 3
    base = base or max(h, w)
    while n < base:
        g = rng.random((int(n * h / base) + 3, int(n * w / base) + 3), np.float32)
        out += cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC) * amp
        tot += amp
        amp *= 0.55
        n *= 2
        if n > 1024:
            break
    out /= tot
    return np.clip((out - 0.5) * 1.9 + 0.5, 0, 1)


def f_clouds(rgb, a, v):
    n = _fractal(*a.shape, int(v.get("seed", 1)))[..., None]
    c = _col(v.get("fg", (0, 0, 0))) * n + _col(v.get("bg", (255, 255, 255))) * (1 - n)
    if v.get("diff"):
        return np.abs(rgb - c).astype(np.float32), a
    return c.astype(np.float32), np.ones_like(a)


def f_diff_clouds(rgb, a, v):
    return f_clouds(rgb, a, {**v, "diff": True})


def f_flare(rgb, a, v):
    """Lens Flare: quầng sáng + chuỗi bóng ống kính đối xứng qua tâm ảnh."""
    h, w = a.shape
    k = float(v["amount"]) / 100.0
    x0, y0 = w * float(v.get("cx", 25)) / 100.0, h * float(v.get("cy", 25)) / 100.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    D = max(w, h)
    r = np.hypot(xx - x0, yy - y0) / D
    out = np.exp(-r / 0.035)[..., None] * np.array([1, .97, .9], np.float32) * 1.3
    out = out + (np.exp(-r / 0.16) * 0.5)[..., None] * np.array([1, .72, .45], np.float32)
    ang = np.arctan2(yy - y0, xx - x0)
    out = out + (np.exp(-r / 0.11) * np.abs(np.cos(ang * 6)) ** 24 * 0.7)[..., None]
    out = out + (np.exp(-((r - 0.19) / 0.006) ** 2) * 0.16)[..., None] * np.array([1, .5, .35], np.float32)
    for t, s, c, g in ((0.45, .03, (.5, .9, .6), .22), (0.75, .018, (1, .7, .4), .3), (1.25, .055, (.4, .6, 1), .16),
                       (1.6, .09, (.9, .6, .3), .12), (1.9, .04, (.6, 1, .8), .15)):
        gx, gy = x0 + (w / 2 - x0) * t * 1.0 * 2 / 2 * 1.0 + (w / 2 - x0) * 0, y0 + (h / 2 - y0) * t
        d = np.hypot(xx - gx, yy - gy) / D
        out = out + (np.clip((s - d) / (s * 0.25), 0, 1) * g * (0.4 + 0.6 * np.clip(d / s, 0, 1)))[..., None] \
            * np.array(c, np.float32)
    return (1 - (1 - rgb) * (1 - np.clip(out * k, 0, 1))).astype(np.float32), a


def f_lighting(rgb, a, v):
    """Lighting Effects (đèn Spot / Point đơn giản)."""
    h, w = a.shape
    cx, cy = _center(v, w, h)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xx - cx) / w, (yy - cy) / h) / max(0.05, float(v["radius"]) / 100.0)
    g = np.exp(-(r ** 2) * 1.2) * float(v["amount"]) / 100.0 * 1.6 + float(v.get("ambient", 30)) / 100.0
    c = _col(v.get("color", (255, 244, 224)))
    return np.clip(rgb * g[..., None] * c, 0, 1).astype(np.float32), a


# ---------------------------------------------------------------- phong cách
def _edges(rgb):
    return np.stack([np.hypot(cv2.Sobel(rgb[..., i], cv2.CV_32F, 1, 0), cv2.Sobel(rgb[..., i], cv2.CV_32F, 0, 1))
                     for i in range(3)], -1)


def f_find_edges(rgb, a, v):
    return np.clip(1 - _edges(rgb.astype(np.float32)) * 1.2, 0, 1), a


def f_glow_edges(rgb, a, v):
    x = _gb(rgb, max(0.3, float(v.get("smooth", 5)) / 3))
    e = _edges(x) * float(v["bright"]) / 3.0
    k = int(v["width"])
    if k > 1:
        e = cv2.dilate(e, np.ones((k, k), np.uint8))
    return np.clip(_gb(e, 0.7), 0, 1), a


def f_emboss(rgb, a, v):
    d, t = float(v["height"]), math.radians(float(v["angle"]))
    l = _lum(rgb)
    dx, dy = math.cos(t) * d, -math.sin(t) * d
    h, w = a.shape
    s = lambda q: cv2.warpAffine(l, np.float32([[1, 0, q * dx], [0, 1, q * dy]]), (w, h), borderMode=cv2.BORDER_REPLICATE)
    return _gray3(np.clip(0.5 + (s(0.5) - s(-0.5)) * float(v["amount"]) / 100.0, 0, 1)), a


def f_diffuse(rgb, a, v):
    rng = np.random.default_rng(11)
    r = float(v["radius"])

    def fn(xx, yy, w, h):
        return xx + (rng.random(xx.shape, np.float32) - 0.5) * 2 * r, yy + (rng.random(xx.shape, np.float32) - 0.5) * 2 * r
    return _remap(rgb, a, fn)


def f_wind(rgb, a, v):
    n = int(v["length"])
    x = rgb if v.get("dir", 0) == 0 else rgb[:, ::-1]
    rng = np.random.default_rng(4)
    row = rng.random((a.shape[0], 1), np.float32) ** 1.5
    out, cur = x.copy(), x.copy()
    st = max(1, n // 24)
    for i in range(0, n, st):
        cur = np.roll(cur, st, 1)
        cur[:, :st] = 0
        out = np.maximum(out, cur * np.clip(row * 1.2 - i / n, 0, 1)[..., None])
    return (out if v.get("dir", 0) == 0 else out[:, ::-1]).astype(np.float32), a


def _oil(x8, r, levels=20):
    """Tranh sơn dầu: mỗi điểm lấy màu trung bình của mức sáng xuất hiện nhiều nhất quanh nó."""
    l = (cv2.cvtColor(x8, cv2.COLOR_RGB2GRAY).astype(np.int32) * levels // 256).astype(np.uint8)
    k = (2 * r + 1, 2 * r + 1)
    best = np.zeros(l.shape, np.float32)
    out = np.zeros(x8.shape, np.float32)
    x = x8.astype(np.float32)
    for q in range(int(l.min()), int(l.max()) + 1):
        m = (l == q).astype(np.float32)
        c = cv2.GaussianBlur(m, k, 0)
        up = c > best
        if up.any():
            s = cv2.GaussianBlur(x * m[..., None], k, 0)
            out[up] = s[up] / c[up][:, None]
            best[up] = c[up]
    return out / 255.0


def f_oil(rgb, a, v):
    x = _u8(cv2.bilateralFilter(rgb.astype(np.float32), 0, 0.08, 3))
    out = _oil(x, max(1, int(v["radius"])))
    s = float(v.get("shine", 20)) / 100.0
    if s:
        l = _lum(out)
        out = out + ((l - np.roll(l, (1, 1), (0, 1))) * s * 3)[..., None]
    return np.clip(out, 0, 1).astype(np.float32), a


def f_contour(rgb, a, v):
    m = (rgb * 255 >= float(v["level"])).astype(np.uint8)
    e = cv2.morphologyEx(m, cv2.MORPH_GRADIENT, np.ones((2, 2), np.uint8))
    return 1 - e.reshape(rgb.shape).astype(np.float32), a


def f_tiles(rgb, a, v):
    n = max(2, int(v["count"]))
    h, w = a.shape
    s = max(4, h // n)
    rng = np.random.default_rng(8)
    k = float(v["offset"]) / 100.0 * s
    out = np.empty_like(rgb)
    out[:] = _col(v.get("bg", (255, 255, 255)))
    for y in range(0, h, s):
        for x in range(0, w, s):
            dx, dy = (int(q) for q in rng.uniform(-k, k, 2))
            t = rgb[y:y + s, x:x + s]
            Y, X = max(0, y + dy), max(0, x + dx)
            t = t[Y - (y + dy):, X - (x + dx):][:h - Y, :w - X]
            if t.size:
                out[Y:Y + t.shape[0], X:X + t.shape[1]] = t
    return out, a


def f_poster_edges(rgb, a, v):
    n = max(2, int(v["levels"]))
    x = cv2.bilateralFilter(rgb.astype(np.float32), 0, 0.1, 3)
    p = np.round(x * n) / n
    e = np.clip(_edges(_gray3(_lum(x)))[..., :1] * float(v["edge"]) / 5.0 - 0.15, 0, 1)
    return np.clip(p * (1 - e), 0, 1).astype(np.float32), a


def f_cutout(rgb, a, v):
    """Cutout: ảnh giấy cắt, gom về vài màu chủ đạo."""
    n = max(2, int(v["levels"]))
    r = float(v["smooth"])
    h, w = a.shape
    f = min(1.0, 700 / max(h, w))
    sm = cv2.resize(_u8(rgb), (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(cv2.pyrMeanShiftFiltering(sm, 4 + r, 18 + r * 2), cv2.COLOR_RGB2LAB)
    X = lab.reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(3)
    _, _, c = cv2.kmeans(X[::max(1, len(X) // 20000)], n, None, (3, 20, 0.5), 2, cv2.KMEANS_PP_CENTERS)
    full = cv2.cvtColor(cv2.medianBlur(cv2.resize(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), (w, h),
                                                  interpolation=cv2.INTER_CUBIC), 5), cv2.COLOR_RGB2LAB).astype(np.float32)
    best, idx = np.full((h, w), 1e9, np.float32), np.zeros((h, w), np.int32)
    for i, q in enumerate(c):
        d = ((full - q) ** 2).sum(-1)
        m = d < best
        best[m], idx[m] = d[m], i
    pal = cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8)[None], cv2.COLOR_LAB2RGB)[0].astype(np.float32) / 255
    return pal[idx], a


def f_sketch(rgb, a, v):
    """Vẽ chì: chia ảnh xám cho bản đảo làm mờ (dodge), thêm đậm nét."""
    l = _lum(rgb)
    s = np.clip(l / np.maximum(_gb(l, float(v["radius"])), 1e-3), 0, 1) ** (1 + float(v["dark"]) / 20.0)
    s = s[..., None]
    if v.get("color"):
        return np.clip(rgb * 0.35 + 0.65, 0, 1).astype(np.float32) * s, a
    return _col(v.get("fg", (0, 0, 0))) * (1 - s) + _col(v.get("bg", (255, 255, 255))) * s, a


def f_diffuse_glow(rgb, a, v):
    l = _lum(rgb)
    g = _gb(np.clip((l - 1 + float(v["clear"]) / 20.0) * 2, 0, 1), 8)
    n = np.random.default_rng(2).standard_normal(l.shape, np.float32) * float(v.get("grain", 3)) / 90.0
    g = np.clip(g * float(v["amount"]) / 10.0 + n * g, 0, 1)[..., None]
    return np.clip(rgb + (_col(v.get("bg", (255, 255, 255))) - rgb) * g, 0, 1).astype(np.float32), a


def f_stamp(rgb, a, v):
    l = _gb(_lum(rgb), max(0.3, float(v["smooth"]) / 2))
    k = np.clip((l - float(v["balance"]) / 50.0) * 18 + 0.5, 0, 1)[..., None]
    return _col(v.get("fg", (0, 0, 0))) * (1 - k) + _col(v.get("bg", (255, 255, 255))) * k, a


def f_texture(rgb, a, v):
    """Texturizer: vải bố / vải thô / gạch."""
    h, w = a.shape
    s = max(2.0, float(v["scale"]))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    m = int(v.get("mode", 0))
    if m == 2:
        row = np.floor(yy / (s * 2))
        u = (xx + (row % 2) * s * 2) % (s * 4)
        t = np.minimum(np.minimum(u, s * 4 - u), np.minimum(yy % (s * 2), s * 2 - yy % (s * 2)))
        z = np.clip(t / 1.6, 0, 1)
    else:
        z = (np.sin(xx * 2 * math.pi / s) + np.sin(yy * 2 * math.pi / s)) / 4 + 0.5
        z = z + np.random.default_rng(1).standard_normal((h, w), np.float32) * (0.12 if m == 0 else 0.25)
    d = z - np.roll(_gb(z, 0.6), (1, 1), (0, 1))
    return np.clip(rgb + (d * float(v["relief"]) / 40.0)[..., None], 0, 1).astype(np.float32), a


# ---------------------------------------------------------------- khác
def f_highpass(rgb, a, v):
    return np.clip(rgb - _gb(rgb, v["radius"]) + 0.5, 0, 1).astype(np.float32), a


def _minmax(op):
    def fn(rgb, a, v):
        r = max(1, int(v["radius"]))
        if v.get("mode", 0):                                   # vuông: tách ngang + dọc
            return _premul_op(rgb, a, lambda p: op(op(p, np.ones((1, 2 * r + 1), np.uint8)), np.ones((2 * r + 1, 1), np.uint8)))
        if r <= 6:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
            return _premul_op(rgb, a, lambda p: op(p, k))

        def octagon(p):                                        # tròn cỡ lớn: gần đúng bằng bát giác (vuông + hai đường chéo)
            d = max(1, round(r * 0.4142 / 1.4142))
            b = r - 2 * d
            if b > 0:
                p = op(op(p, np.ones((1, 2 * b + 1), np.uint8)), np.ones((2 * b + 1, 1), np.uint8))
            e = np.eye(2 * d + 1, dtype=np.uint8)
            return op(op(p, e), e[::-1].copy())
        return _premul_op(rgb, a, octagon)
    return fn


# ====================================================================== bảng tra
def _ch(key, label, names, dv=0):
    return (key, label, "choice", names, dv)


def _bo(key, label, dv=0):
    return (key, label, "bool", None, dv)


def _cl(key, label, dv):
    return (key, label, "color", None, dv)


_XY = [("cx", "Tâm ngang (%)", 0, 100, 50), ("cy", "Tâm dọc (%)", 0, 100, 50)]
_FGBG = [_cl("fg", "Màu 1", (0, 0, 0)), _cl("bg", "Màu 2", (255, 255, 255))]
_HSL = [("hue", "Hue", -180, 180, 0), ("saturation", "Saturation", -100, 100, 0), ("lightness", "Lightness", -100, 100, 0)]


def _pg(pages, items):
    return [(f"{p}.{k}", *rest) for p in pages for (k, *rest) in items]


ADJUSTMENTS = {
    # ---- chỉnh màu
    "brightness": ("Brightness/Contrast", _pt(p_brightness), [("brightness", "Brightness", -150, 150, 0),
                                                              ("contrast", "Contrast", -100, 100, 0),
                                                              _bo("legacy", "Kiểu cũ (Use Legacy)")]),
    "levels": ("Levels", _pt(p_levels), _pg(("rgb", "r", "g", "b"), [
        ("black", "Đen vào", 0, 253, 0), ("gamma", "Gamma", 0.1, 9.9, 1.0), ("white", "Trắng vào", 2, 255, 255),
        ("out_black", "Đen ra", 0, 255, 0), ("out_white", "Trắng ra", 0, 255, 255)])),
    "curves": ("Curves", _pt(p_curves), [("curve", "Đường cong", "curve", None, {})]),
    "exposure": ("Exposure", _pt(p_exposure), [("exposure", "Exposure (EV)", -5, 5, 0), ("offset", "Offset", -50, 50, 0),
                                               ("gamma", "Gamma", 0.1, 9.9, 1.0)]),
    "light": ("Light", _pt(p_light), [("exposure", "Exposure", -5, 5, 0), ("contrast", "Contrast", -100, 100, 0),
                                      ("highlights", "Highlights", -100, 100, 0), ("shadows", "Shadows", -100, 100, 0),
                                      ("whites", "Whites", -100, 100, 0), ("blacks", "Blacks", -100, 100, 0)]),
    "vibrance": ("Vibrance", _pt(p_vibrance), [("vibrance", "Vibrance", -100, 100, 0),
                                               ("saturation", "Saturation", -100, 100, 0)]),
    "hue_sat": ("Hue/Saturation", _pt(p_hue_sat), _pg(("m",) + tuple(n for n, _ in HUES), _HSL)
                + [_bo("colorize", "Colorize (nhuộm một màu)")]),
    "color_balance": ("Color Balance", _pt(p_color_balance), _pg(("mid", "sh", "hi"), [
        ("cyan_red", "Cyan ↔ Red", -100, 100, 0), ("magenta_green", "Magenta ↔ Green", -100, 100, 0),
        ("yellow_blue", "Yellow ↔ Blue", -100, 100, 0)]) + [_bo("keep", "Giữ độ sáng (Preserve Luminosity)", 1)]),
    "bw": ("Black & White", _pt(p_bw), [("red", "Reds", -200, 300, 40), ("yellow", "Yellows", -200, 300, 60),
                                        ("green", "Greens", -200, 300, 40), ("cyan", "Cyans", -200, 300, 60),
                                        ("blue", "Blues", -200, 300, 20), ("magenta", "Magentas", -200, 300, 80),
                                        _bo("tint", "Nhuộm màu (Tint)"), _cl("tint_color", "Màu nhuộm", (225, 211, 179))]),
    "photo_filter": ("Photo Filter", _pt(p_photo_filter), [_cl("color", "Màu kính lọc", (236, 138, 0)),
                                                           ("density", "Density (%)", 1, 100, 25),
                                                           _bo("keep", "Giữ độ sáng (Preserve Luminosity)", 1)]),
    "mixer": ("Channel Mixer", _pt(p_mixer), [
        (f"{c}.{s}", n, -200, 200, 100 if c == s else 0) for c in "rgb"
        for s, n in (("r", "Red"), ("g", "Green"), ("b", "Blue"), ("const", "Constant"))]
        + [_bo("mono", "Monochrome (theo trang Đỏ)")]),
    "lookup": ("Color Lookup (LUT .cube)", _pt(p_lookup), [("lut", "File LUT", "lut", None, None),
                                                           ("strength", "Cường độ (%)", 0, 100, 100)]),
    "selective": ("Selective Color", _pt(p_selective), _pg([n for n, _ in SEL_RANGES], [
        ("c", "Cyan", -100, 100, 0), ("m", "Magenta", -100, 100, 0), ("y", "Yellow", -100, 100, 0),
        ("k", "Black", -100, 100, 0)]) + [_bo("absolute", "Absolute (tuyệt đối)")]),
    "gradmap": ("Gradient Map", _pt(p_gradmap), [_cl("c1", "Màu vùng tối", (20, 24, 82)),
                                                 _cl("c2", "Màu vùng sáng", (255, 214, 120)), _bo("reverse", "Đảo chiều")]),
    "clarity": ("Clarity and Dehaze", f_clarity, [("clarity", "Clarity", -100, 100, 0), ("dehaze", "Dehaze", -100, 100, 0)]),
    "threshold": ("Threshold", _pt(p_threshold), [("level", "Ngưỡng", 1, 255, 128)]),
    "posterize": ("Posterize", _pt(p_posterize), [("levels", "Số mức", 2, 64, 4)]),
    "invert": ("Invert", _pt(p_invert), []),
    "desat": ("Desaturate", _pt(p_desat), []),
    "shadows": ("Shadows/Highlights", f_shadows_highlights, [
        ("shadows", "Shadows (%)", 0, 100, 35), ("highlights", "Highlights (%)", 0, 100, 0),
        ("radius", "Bán kính (px)", 0, 250, 30), ("color", "Màu (%)", -100, 100, 20)]),
    "auto_tone": ("Auto Tone", lambda r, a, v: f_auto(r, a, {"mode": "tone"}), []),
    "auto_contrast": ("Auto Contrast", lambda r, a, v: f_auto(r, a, {"mode": "contrast"}), []),
    "auto_color": ("Auto Color", lambda r, a, v: f_auto(r, a, {"mode": "color"}), []),
    "equalize": ("Equalize", f_equalize, []),
    # ---- bộ lọc độc lập
    "camera_raw": ("Camera Raw Filter", f_camera_raw, [
        ("temp", "Temp", -100, 100, 0), ("tint", "Tint", -100, 100, 0), ("exposure", "Exposure", -5, 5, 0),
        ("contrast", "Contrast", -100, 100, 0), ("highlights", "Highlights", -100, 100, 0),
        ("shadows", "Shadows", -100, 100, 0), ("whites", "Whites", -100, 100, 0), ("blacks", "Blacks", -100, 100, 0),
        ("texture", "Texture", -100, 100, 0), ("clarity", "Clarity", -100, 100, 0), ("dehaze", "Dehaze", -100, 100, 0),
        ("vibrance", "Vibrance", -100, 100, 0), ("saturation", "Saturation", -100, 100, 0)]),
    "lens": ("Lens Correction", f_lens, [
        ("distort", "Remove Distortion", -100, 100, 0), ("vignette", "Vignette", -100, 100, 0),
        ("vert", "Phối cảnh dọc", -100, 100, 0), ("horz", "Phối cảnh ngang", -100, 100, 0),
        ("angle", "Xoay (°)", -45, 45, 0), ("scale", "Scale (%)", 50, 150, 100)]),
    # ---- Blur
    "average": ("Average", f_average, []),
    "blur1": ("Blur", lambda r, a, v: f_blur(r, a, {"radius": 0.8}), []),
    "blur2": ("Blur More", lambda r, a, v: f_blur(r, a, {"radius": 1.8}), []),
    "box": ("Box Blur", f_box, [("radius", "Bán kính (px)", 1, 250, 8)]),
    "blur": ("Gaussian Blur", f_blur, [("radius", "Bán kính (px)", 0.1, 250, 4)]),
    "lens_blur": ("Lens Blur", f_lens_blur, [("radius", "Bán kính (px)", 1, 60, 10), ("bright", "Đốm sáng bokeh", 0, 100, 30)]),
    "motion": ("Motion Blur", f_motion, [("angle", "Góc", -180, 180, 0), ("distance", "Khoảng cách (px)", 1, 200, 12)]),
    "radial": ("Radial Blur", f_radial, [_ch("mode", "Kiểu", ["Spin (xoay)", "Zoom (toả)"]), ("amount", "Amount", 1, 100, 20)] + _XY),
    "surface": ("Surface Blur", f_surface, [("radius", "Bán kính (px)", 1, 60, 6), ("threshold", "Threshold", 2, 255, 20)]),
    "iris": ("Iris Blur", f_iris, [("radius", "Độ mờ (px)", 1, 100, 15), ("focus", "Vùng nét (%)", 0, 150, 50),
                                   ("fall", "Chuyển tiếp (%)", 5, 150, 50)] + _XY),
    "tilt": ("Tilt-Shift", f_tilt_shift, [("radius", "Độ mờ (px)", 1, 100, 15), ("focus", "Dải nét (%)", 0, 100, 25),
                                          ("fall", "Chuyển tiếp (%)", 2, 100, 25), ("angle", "Góc", -90, 90, 0)] + _XY),
    # ---- Distort
    "pinch": ("Pinch", f_pinch, [("amount", "Amount", -100, 100, 50)] + _XY),
    "polar": ("Polar Coordinates", f_polar, [_ch("mode", "Kiểu", ["Chữ nhật → cực", "Cực → chữ nhật"])]),
    "ripple": ("Ripple", f_ripple, [("amount", "Amount", -999, 999, 100), _ch("size", "Cỡ sóng", ["Nhỏ", "Vừa", "Lớn"], 1)]),
    "shear": ("Shear", f_shear, [("amount", "Amount", -100, 100, 25), _ch("mode", "Kiểu", ["Uốn cong", "Nghiêng"]),
                                 _bo("wrap", "Cuộn vòng")]),
    "spherize": ("Spherize", f_spherize, [("amount", "Amount", -100, 100, 100),
                                          _ch("mode", "Kiểu", ["Bình thường", "Chỉ ngang", "Chỉ dọc"])] + _XY),
    "twirl": ("Twirl", f_twirl, [("angle", "Góc (°)", -999, 999, 90)] + _XY),
    "wave": ("Wave", f_wave, [("amp", "Biên độ (px)", 0, 300, 12), ("length", "Bước sóng (px)", 2, 2000, 120),
                              ("vert", "Sóng dọc (%)", 0, 100, 0), _ch("mode", "Dạng", ["Sine", "Triangle", "Square"])]),
    "zigzag": ("ZigZag", f_zigzag, [("amount", "Amount", -100, 100, 40), ("ridges", "Số gợn", 1, 20, 5)] + _XY),
    # ---- Noise
    "noise": ("Add Noise", f_noise, [("amount", "Amount (%)", 0.1, 100, 8), _bo("mono", "Đơn sắc (Monochromatic)", 1),
                                     _ch("dist", "Phân bố", ["Gaussian", "Uniform"])]),
    "despeckle": ("Despeckle", f_despeckle, []),
    "dust": ("Dust & Scratches", f_dust, [("radius", "Bán kính (px)", 1, 50, 2), ("threshold", "Threshold", 0, 255, 12)]),
    "median": ("Median", f_median, [("radius", "Bán kính (px)", 1, 50, 2)]),
    "reduce_noise": ("Reduce Noise", f_reduce_noise, [("strength", "Strength", 0, 10, 6), ("detail", "Preserve Details (%)", 0, 100, 60),
                                                      ("color", "Reduce Color Noise (%)", 0, 100, 45)]),
    # ---- Pixelate
    "halftone_color": ("Color Halftone", f_halftone_color, [("radius", "Cỡ chấm (px)", 4, 127, 8)]),
    "crystallize": ("Crystallize", f_crystallize, [("cell", "Cỡ ô (px)", 3, 300, 14)]),
    "fragment": ("Fragment", f_fragment, []),
    "pixelate": ("Mosaic", f_pixelate, [("cell", "Cỡ ô (px)", 2, 200, 12)]),
    "pointillize": ("Pointillize", f_pointillize, [("cell", "Cỡ chấm (px)", 3, 300, 10), _FGBG[1]]),
    # ---- Render
    "clouds": ("Clouds", f_clouds, [("seed", "Mẫu số", 1, 999, 1)] + _FGBG),
    "diff_clouds": ("Difference Clouds", f_diff_clouds, [("seed", "Mẫu số", 1, 999, 1)] + _FGBG),
    "flare": ("Lens Flare", f_flare, [("amount", "Brightness (%)", 10, 300, 100), ("cx", "Vị trí ngang (%)", 0, 100, 25),
                                      ("cy", "Vị trí dọc (%)", 0, 100, 25)]),
    "lighting": ("Lighting Effects", f_lighting, [("amount", "Cường độ", 0, 200, 80), ("radius", "Bán kính (%)", 5, 150, 45),
                                                  ("ambient", "Ánh sáng nền", 0, 100, 30),
                                                  _cl("color", "Màu đèn", (255, 244, 224))] + _XY),
    # ---- Sharpen
    "sharpen": ("Sharpen", _sharp(0.8), []),
    "sharpen_edges": ("Sharpen Edges", _sharp(1.4, 0.9, True), []),
    "sharpen_more": ("Sharpen More", _sharp(2.2), []),
    "smart_sharpen": ("Smart Sharpen", f_smart_sharpen, [("amount", "Amount (%)", 1, 500, 120), ("radius", "Radius (px)", 0.1, 20, 1.2),
                                                         ("noise", "Reduce Noise (%)", 0, 100, 10)]),
    "unsharp": ("Unsharp Mask", f_unsharp, [("amount", "Amount (%)", 1, 500, 80), ("radius", "Radius (px)", 0.1, 100, 1.5),
                                            ("threshold", "Threshold", 0, 255, 0)]),
    # ---- Stylize
    "diffuse": ("Diffuse", f_diffuse, [("radius", "Bán kính (px)", 0.5, 50, 2)]),
    "emboss": ("Emboss", f_emboss, [("angle", "Góc", -180, 180, 135), ("height", "Height (px)", 1, 100, 3), ("amount", "Amount (%)", 1, 500, 100)]),
    "find_edges": ("Find Edges", f_find_edges, []),
    "oil": ("Oil Paint", f_oil, [("radius", "Cỡ nét (px)", 1, 20, 4), ("shine", "Shine", 0, 100, 20)]),
    "solarize": ("Solarize", _pt(p_solarize), []),
    "tiles": ("Tiles", f_tiles, [("count", "Số ô theo chiều cao", 2, 99, 10), ("offset", "Độ lệch (%)", 0, 99, 10), _FGBG[1]]),
    "contour": ("Trace Contour", f_contour, [("level", "Level", 0, 255, 128)]),
    "wind": ("Wind", f_wind, [("length", "Độ dài (px)", 4, 400, 60), _ch("dir", "Hướng", ["Từ trái", "Từ phải"])]),
    # ---- Other
    "highpass": ("High Pass", f_highpass, [("radius", "Bán kính (px)", 0.1, 250, 6)]),
    "maximum": ("Maximum", _minmax(cv2.dilate), [("radius", "Bán kính (px)", 1, 100, 2), _ch("mode", "Giữ", ["Bo tròn", "Vuông góc"])]),
    "minimum": ("Minimum", _minmax(cv2.erode), [("radius", "Bán kính (px)", 1, 100, 2), _ch("mode", "Giữ", ["Bo tròn", "Vuông góc"])]),
    "offset": ("Offset", f_offset, [("dx", "Ngang (px)", -5000, 5000, 100), ("dy", "Dọc (px)", -5000, 5000, 100),
                                    _ch("mode", "Chỗ trống", ["Cuộn vòng", "Lặp mép", "Trong suốt"])]),
    # ---- Filter Gallery
    "cutout": ("Cutout", f_cutout, [("levels", "Số màu", 2, 12, 5), ("smooth", "Độ mượt", 0, 20, 6)]),
    "grain": ("Film Grain", f_grain, [("amount", "Grain", 0, 100, 30), ("size", "Cỡ hạt", 1, 100, 20)]),
    "poster_edges": ("Poster Edges", f_poster_edges, [("levels", "Số mức", 2, 12, 4), ("edge", "Độ đậm nét", 0, 30, 10)]),
    "sketch": ("Vẽ chì (Pencil Sketch)", f_sketch, [("radius", "Cỡ nét (px)", 1, 60, 8), ("dark", "Độ đậm", 0, 100, 20),
                                                    _bo("color", "Giữ màu")] + _FGBG),
    "halftone": ("Halftone Pattern", f_halftone, [("size", "Cỡ chấm (px)", 2, 100, 8), ("contrast", "Contrast", 0, 50, 8),
                                                  _ch("mode", "Kiểu", ["Chấm", "Vạch", "Vòng tròn"])] + _FGBG),
    "stamp": ("Stamp", f_stamp, [("balance", "Light/Dark Balance", 1, 50, 25), ("smooth", "Smoothness", 1, 50, 5)] + _FGBG),
    "diffuse_glow": ("Diffuse Glow", f_diffuse_glow, [("amount", "Glow Amount", 0, 20, 8), ("clear", "Clear Amount", 0, 20, 12),
                                                      ("grain", "Graininess", 0, 10, 2), _FGBG[1]]),
    "glow_edges": ("Glowing Edges", f_glow_edges, [("width", "Edge Width", 1, 14, 2), ("bright", "Edge Brightness", 0, 20, 8),
                                                   ("smooth", "Smoothness", 1, 15, 5)]),
    "texture": ("Texturizer", f_texture, [_ch("mode", "Chất liệu", ["Vải bố", "Vải thô", "Gạch"]), ("scale", "Cỡ (px)", 2, 100, 6),
                                          ("relief", "Độ nổi", 0, 50, 8)]),
}

PAGES = {   # tham số theo trang: key -> [(trang, tên hiển thị)]
    "levels": [("rgb", "RGB"), ("r", "Đỏ (Red)"), ("g", "Lục (Green)"), ("b", "Lam (Blue)")],
    "hue_sat": [("m", "Master")] + [(n, n.capitalize() + "s") for n, _ in HUES],
    "color_balance": [("mid", "Midtones"), ("sh", "Shadows"), ("hi", "Highlights")],
    "mixer": [("r", "Kênh ra: Đỏ"), ("g", "Kênh ra: Lục"), ("b", "Kênh ra: Lam")],
    "selective": list(SEL_RANGES),
}

ADJUST_LAYERS = ("brightness", "levels", "curves", "exposure", "light", None, "vibrance", "hue_sat", "color_balance", "bw",
                 "photo_filter", "mixer", "lookup", None, "invert", "posterize", "threshold", "gradmap", "selective", None,
                 "clarity")

FILTER_MENU = (
    ("Blur", ("average", "blur1", "blur2", "box", "blur", "lens_blur", "motion", "radial", "surface")),
    ("Blur Gallery", ("iris", "tilt")),
    ("Distort", ("pinch", "polar", "ripple", "shear", "spherize", "twirl", "wave", "zigzag")),
    ("Noise", ("noise", "despeckle", "dust", "median", "reduce_noise")),
    ("Pixelate", ("halftone_color", "crystallize", "fragment", "pixelate", "pointillize")),
    ("Render", ("clouds", "diff_clouds", "flare", "lighting")),
    ("Sharpen", ("sharpen", "sharpen_edges", "sharpen_more", "smart_sharpen", "unsharp")),
    ("Stylize", ("diffuse", "emboss", "find_edges", "oil", "solarize", "tiles", "contour", "wind")),
    ("Other", ("highpass", "maximum", "minimum", "offset")),
    ("Filter Gallery", ("cutout", "grain", "poster_edges", "sketch", "halftone", "stamp", "diffuse_glow", "glow_edges", "texture")),
)


def defaults(key):
    return {p[0]: p[4] for p in ADJUSTMENTS[key][2]}


def is_default(key, v):
    """Lớp chỉnh màu chưa đổi gì (dựng nhanh: bỏ qua)."""
    ps = ADJUSTMENTS[key][2]
    if not ps or key in ("bw", "gradmap", "threshold", "posterize", "photo_filter"):
        return False
    return all(v.get(p[0], p[4]) in (p[4], None) or (p[2] == "curve" and not any((v.get(p[0]) or {}).values()))
               for p in ps if p[2] not in ("bool",) or v.get(p[0]))


def scale_params(key, v, s):
    """Tham số cho ảnh xem trước thu nhỏ s lần (các độ dài tính bằng px)."""
    out = dict(v)
    for p in ADJUSTMENTS[key][2]:
        if "px)" in p[1] and p[0] in out and not isinstance(p[2], str):
            out[p[0]] = out[p[0]] * s
    return out


def run(key, rgb, a, v):
    return ADJUSTMENTS[key][1](rgb, a, {**defaults(key), **(v or {})})


LUT_ADJUST = ("brightness", "levels", "curves", "exposure", "light")       # mỗi kênh chỉ phụ thuộc chính nó: tra bảng được
_RAMP = None
_LUTS: dict = {}


def adjust_luts(adj):
    """3 bảng 65536 mức (R, G, B) cho kết quả đúng như apply_adjust, hoặc None nếu loại này không tra bảng được."""
    global _RAMP
    key = adj.get("type")
    if key not in LUT_ADJUST:
        return None
    k = (key, repr(sorted((adj.get("params") or {}).items())))
    if k not in _LUTS:
        if _RAMP is None:
            _RAMP = np.repeat((np.arange(65536, dtype=np.float32) / 65535).reshape(256, 256, 1), 3, -1)
        out = apply_adjust(_RAMP, adj)
        if len(_LUTS) >= 16:
            _LUTS.pop(next(iter(_LUTS)))
        _LUTS[k] = tuple(np.ascontiguousarray(out[..., i]).reshape(-1) for i in range(3))
    return _LUTS[k]


def apply_adjust(rgb, adj, scale=1.0):
    """Lớp chỉnh màu {"type", "params"} lên ảnh rgb (không premul)."""
    key = adj.get("type")
    if key not in ADJUSTMENTS:
        return rgb
    v = {**defaults(key), **(adj.get("params") or {}), "_s": scale}
    return ADJUSTMENTS[key][1](rgb, np.ones(rgb.shape[:2], np.float32), v)[0]


__all__ = ["ADJUSTMENTS", "ADJUST_LAYERS", "FILTER_MENU", "PAGES", "SEL_RANGES", "defaults", "is_default", "scale_params",
           "run", "apply_adjust", "curve_lut", "read_cube"]
