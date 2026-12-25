"""Phần Develop theo vị trí: Lens Corrections, Transform (Upright), Spot Removal, Red Eye. Masking ở masking.py.

Toạ độ của spot / red eye / mask là toạ độ chuẩn hoá 0..1 trên ảnh SAU lens + transform + xoay và TRƯỚC crop
(gọi là "không gian hình học"). Bán kính chuẩn hoá theo cạnh dài.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from autoedit.engine import develop as dv
from autoedit.engine import native

FILL = 0.82   # màu nền vùng trống khi transform mà không bật Constrain Crop (xám sáng như LrC)


# ================================================================== Lens Corrections (trước hình học)

def _ca_scales(rgb):
    """Ước lượng sắc sai ngang (lateral CA): tỉ lệ phóng kênh R và B so với G để khớp cạnh."""
    small = cv2.resize(rgb, None, fx=min(1.0, 900 / max(rgb.shape[:2])), fy=min(1.0, 900 / max(rgb.shape[:2])),
                       interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    g = cv2.Sobel(small[..., 1], cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(small[..., 1], cv2.CV_32F, 0, 1) ** 2
    yy, xx = np.mgrid[0:h, 0:w]
    rr = np.hypot(xx - w / 2, yy - h / 2) / math.hypot(w / 2, h / 2)
    wgt = (rr > 0.45) & (g > np.percentile(g, 90))
    if wgt.sum() < 200:
        return 1.0, 1.0
    out = []
    for c in (0, 2):
        best, bs = 1e18, 1.0
        for sc in np.linspace(0.996, 1.004, 17):
            M = cv2.getRotationMatrix2D((w / 2, h / 2), 0, sc)
            ch = cv2.warpAffine(small[..., c], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            gc = cv2.Sobel(ch, cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(ch, cv2.CV_32F, 0, 1) ** 2
            err = float(np.sum((np.sqrt(gc) - np.sqrt(g))[wgt] ** 2))
            if err < best:
                best, bs = err, sc
        out.append(bs)
    return out[0], out[1]


def remove_ca(rgb):
    sr, sb = _ca_scales(rgb)
    if abs(sr - 1) < 1e-4 and abs(sb - 1) < 1e-4:
        return rgb
    h, w = rgb.shape[:2]
    out = rgb.copy()
    for c, sc in ((0, sr), (2, sb)):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), 0, sc)
        out[..., c] = cv2.warpAffine(np.ascontiguousarray(rgb[..., c]), M, (w, h), flags=cv2.INTER_LINEAR,
                                     borderMode=cv2.BORDER_REFLECT)
    return out


def defringe(rgb, purple, green):
    """Khử viền màu tím / xanh lá ở cạnh tương phản mạnh (Defringe). purple, green: 0..20."""
    if not purple and not green:
        return rgb
    h, w = rgb.shape[:2]
    k = max(3, int(round(max(h, w) / 600)) * 2 + 1)
    out = np.array(rgb, np.float32)
    if native.fringe(out, purple / 20.0, green / 20.0, k):
        return out
    hsv = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    gx = cv2.Sobel(V, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(V, cv2.CV_32F, 0, 1, ksize=3)
    edge = np.hypot(gx, gy)
    edge = cv2.dilate(edge, np.ones((k, k), np.uint8))
    near = dv.smoothstep(0.08, 0.3, edge)
    m = np.zeros_like(S)
    if purple:
        m = np.maximum(m, purple / 20.0 * np.exp(-((H - 290) / 35) ** 2))
    if green:
        m = np.maximum(m, green / 20.0 * np.exp(-((H - 110) / 30) ** 2))
    m = m * near * dv.smoothstep(0.15, 0.45, S)
    hsv[..., 1] = S * (1 - np.clip(m, 0, 1))
    return np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0, 1)


def lens_vignette(rgb, amount, mid):
    """Bù tối góc do ống kính (Lens Vignetting). amount -100..100 (dương = sáng góc)."""
    if not amount:
        return rgb
    h, w = rgb.shape[:2]
    start = 0.1 + (mid / 100.0) * 0.6
    xx, out = np.arange(w, dtype=np.float32)[None], np.empty(rgb.shape, np.float32)

    def part(y0, y1):
        yy = np.arange(y0, y1, dtype=np.float32)[:, None]
        r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / math.sqrt(2)
        m = dv.smoothstep(start - 0.15, 1.0, r) ** 1.3
        lin = dv.lut_apply(rgb[y0:y1], dv._LIN) * (1 + amount / 100.0 * 1.2 * m)[..., None]
        out[y0:y1] = dv.linear_to_srgb(np.maximum(lin, 0))
    dv.each(dv.bands(h, w), part)
    return out


def apply_lens(rgb, s):
    if dv.get(s, "lens_ca"):
        rgb = remove_ca(rgb)
    rgb = defringe(rgb, dv.get(s, "defringe_purple"), dv.get(s, "defringe_green"))
    return lens_vignette(rgb, dv.get(s, "lens_vig"), dv.get(s, "lens_vig_mid"))


# ================================================================== Transform (Upright, phối cảnh) + méo ống kính

def _forward_h(w, h, s, extra=None):
    """Ma trận 3x3 (toạ độ ảnh nguồn đã khử méo -> toạ độ ảnh ra) cho Transform + xoay, CHƯA tính phóng to tự động."""
    e = {k: dv.get(s, k) for k in ("tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_scale", "tr_x", "tr_y",
                                     "up_rot", "up_v", "up_h")}
    if extra:
        e.update(extra)
    v = (e["tr_vertical"] + e["up_v"]) / 100.0
    hz = (e["tr_horizontal"] + e["up_h"]) / 100.0
    rot = e["rotate"] + e["up_rot"]
    cx, cy = w / 2, h / 2
    # phối cảnh: Vertical dương = mép trên rộng ra (sửa đường dọc chụp hếch lên), Horizontal dương = mép phải rộng ra
    dv_ = v * 0.22 * w
    dh_ = hz * 0.22 * h
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[-dv_, 0], [w + dv_, -dh_], [w, h + dh_], [0, h]])
    P = cv2.getPerspectiveTransform(src, dst).astype(np.float64)
    a = e["tr_aspect"] / 100.0
    ax, ay = (1 + max(a, 0) * 0.5), (1 + max(-a, 0) * 0.5)
    sc = e["tr_scale"] / 100.0
    T0 = np.array([[1, 0, -cx], [0, 1, -cy], [0, 0, 1]], np.float64)
    A = np.diag([ax * sc, ay * sc, 1.0])
    t = math.radians(-rot)
    R = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0], [0, 0, 1]], np.float64)
    T1 = np.array([[1, 0, cx + e["tr_x"] / 100.0 * 0.25 * w], [0, 1, cy + e["tr_y"] / 100.0 * 0.25 * h], [0, 0, 1]],
                  np.float64)
    return T1 @ R @ A @ T0 @ P


def _distort_k(s):
    return -dv.get(s, "lens_distort") / 100.0 * 0.25


def _undist_to_src(xu, yu, w, h, k):
    """Toạ độ đã khử méo -> toạ độ trên ảnh gốc (mô hình méo xuyên tâm 1 hệ số)."""
    if not k:
        return xu, yu
    cx, cy, R = w / 2, h / 2, math.hypot(w / 2, h / 2)
    dx, dy = (xu - cx) / R, (yu - cy) / R
    f = 1 + k * (dx * dx + dy * dy)
    return cx + dx * f * R, cy + dy * f * R


def to_source(u, v, w, h, s):
    """Điểm (0..1) trên ảnh đã qua lens / transform -> chỗ của nó trên ảnh gốc w x h (0..1)."""
    if not geometry_active(s):
        return u, v
    Hinv, k = geometry_matrix(w, h, s)
    q = Hinv @ (u * w, v * h, 1.0)
    x, y = _undist_to_src(q[0] / q[2], q[1] / q[2], w, h, k)
    return float(x / w), float(y / h)


def from_source(u, v, w, h, s):
    """Ngược lại của to_source."""
    if not geometry_active(s):
        return u, v
    Hinv, k = geometry_matrix(w, h, s)
    x, y = xu, yu = u * w, v * h
    for _ in range(12 if k else 0):                       # méo ống kính không có công thức ngược gọn: lặp tới khi khớp
        sx, sy = _undist_to_src(xu, yu, w, h, k)
        xu, yu = xu + x - sx, yu + y - sy
    q = np.linalg.solve(Hinv, (xu, yu, 1.0))
    return float(q[0] / q[2] / w), float(q[1] / q[2] / h)


def _covers(Hinv, w, h, k, scale):
    """Kiểm tra khung ra (thu nhỏ theo scale) có nằm trọn trong ảnh nguồn không."""
    cx, cy = w / 2, h / 2
    xs, ys, lo = np.linspace(0, w - 1, 9), np.linspace(0, h - 1, 9), np.zeros(9)     # tâm các điểm ảnh ở mép
    pts = np.concatenate([np.stack([xs, lo], 1), np.stack([xs, lo + h - 1], 1), np.stack([lo, ys], 1), np.stack([lo + w - 1, ys], 1)])
    pts = (pts - [cx, cy]) / scale + [cx, cy]
    q = np.concatenate([pts, np.ones((len(pts), 1))], 1) @ Hinv.T
    xu, yu = q[:, 0] / q[:, 2], q[:, 1] / q[:, 2]
    xs, ys = _undist_to_src(xu, yu, w, h, k)
    return bool(np.all((xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)))           # ra ngoài một chút là mép ảnh pha màu nền


def geometry_active(s):
    return any(dv.get(s, k) for k in ("lens_distort", "tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_x",
                                       "tr_y", "up_rot", "up_v", "up_h")) or dv.get(s, "tr_scale") != 100


def geometry_matrix(w, h, s):
    """(Hinv, k): ma trận ngược (ảnh ra -> ảnh đã khử méo, đã gồm phóng để không lộ viền nếu cần) và hệ số méo."""
    H = _forward_h(w, h, s)
    k = _distort_k(s)
    only_rot = not any(dv.get(s, kk) for kk in ("lens_distort", "tr_vertical", "tr_horizontal", "tr_aspect", "tr_x",
                                                 "tr_y", "up_v", "up_h")) and dv.get(s, "tr_scale") == 100
    constrain = dv.get(s, "tr_constrain") or only_rot or (k and not any(
        dv.get(s, kk) for kk in ("tr_vertical", "tr_horizontal", "rotate", "up_rot", "up_v", "up_h")))
    Hinv = np.linalg.inv(H)
    if constrain:
        lo, hi = 1.0, 4.0
        if not _covers(Hinv, w, h, k, 1.0):
            for _ in range(22):
                mid = (lo + hi) / 2
                if _covers(Hinv, w, h, k, mid):
                    hi = mid
                else:
                    lo = mid
            sc = hi
            cx, cy = w / 2, h / 2
            S = np.array([[sc, 0, cx - sc * cx], [0, sc, cy - sc * cy], [0, 0, 1]], np.float64)
            Hinv = np.linalg.inv(S @ H)
    return Hinv, k


def apply_geometry(rgb, s, fill=FILL):
    """Méo ống kính + Upright / Transform + xoay. fill: giá trị phần trống lộ ra."""
    if not geometry_active(s):
        return rgb
    h, w = rgb.shape[:2]
    Hinv, k = geometry_matrix(w, h, s)
    border = dict(borderMode=cv2.BORDER_CONSTANT, borderValue=(fill, fill, fill))
    if not k:
        return cv2.warpPerspective(rgb, Hinv, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, **border)
    # có méo ống kính: tính bản đồ trên lưới thưa rồi phóng (bản đồ trơn) -> remap
    step = 8
    gw, gh = w // step + 2, h // step + 2
    # điểm lưới i đặt tại pixel (i+0.5)*step-0.5 = đúng vị trí cv2.resize (INTER_LINEAR) coi là tâm ô
    gx, gy = np.meshgrid((np.arange(gw, dtype=np.float64) + 0.5) * step - 0.5,
                         (np.arange(gh, dtype=np.float64) + 0.5) * step - 0.5)
    q = np.stack([gx, gy, np.ones_like(gx)], -1) @ Hinv.T
    xs, ys = _undist_to_src(q[..., 0] / q[..., 2], q[..., 1] / q[..., 2], w, h, k)
    mx = cv2.resize(xs.astype(np.float32), None, fx=step, fy=step, interpolation=cv2.INTER_LINEAR)
    my = cv2.resize(ys.astype(np.float32), None, fx=step, fy=step, interpolation=cv2.INTER_LINEAR)
    mx, my = np.ascontiguousarray(mx[:h, :w]), np.ascontiguousarray(my[:h, :w])
    return cv2.remap(rgb, mx, my, cv2.INTER_LINEAR, **border)


# ------------------------------------------------------------------ Upright (tự dựng thẳng)

def _lines(rgb):
    s = 1000 / max(rgb.shape[:2])
    small = cv2.resize(rgb, None, fx=min(1, s), fy=min(1, s), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor((np.clip(small, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    g = cv2.GaussianBlur(g, (3, 3), 0)
    e = cv2.Canny(g, 50, 140)
    h, w = g.shape
    L = cv2.HoughLinesP(e, 1, np.pi / 720, threshold=60, minLineLength=max(h, w) // 14, maxLineGap=6)
    if L is None:
        return np.zeros((0, 4)), w, h
    return L[:, 0, :].astype(np.float64), w, h


def _angle_cost(lines, H, kind):
    if not len(lines):
        return 0.0
    w0 = np.hypot(lines[:, 2] - lines[:, 0], lines[:, 3] - lines[:, 1])   # trọng số theo độ dài GỐC
    p0 = np.concatenate([lines[:, :2], np.ones((len(lines), 1))], 1) @ H.T
    p1 = np.concatenate([lines[:, 2:], np.ones((len(lines), 1))], 1) @ H.T
    d = p1[:, :2] / p1[:, 2:] - p0[:, :2] / p0[:, 2:]
    ln = np.hypot(d[:, 0], d[:, 1]) + 1e-9
    if kind == "v":
        dev = d[:, 0] / ln          # sin lệch khỏi phương đứng
    else:
        dev = d[:, 1] / ln          # sin lệch khỏi phương ngang
    return float(np.sum(w0 * np.minimum(dev ** 2, 0.012)))


def _robust_angle(lines, kind):
    """Góc lệch (độ) trung vị có trọng số độ dài của các đường gần ngang / gần đứng (bỏ đường xiên phối cảnh)."""
    if not len(lines):
        return None, 0.0
    d = lines[:, 2:] - lines[:, :2]
    ln = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    dev = ((ang + 90) % 180) - 90 if kind == "h" else ((ang % 180) - 90)
    ok = np.abs(dev) < 7
    if ok.sum() < 2:
        return None, 0.0
    dv_, w = dev[ok], ln[ok]
    o = np.argsort(dv_)
    cw = np.cumsum(w[o])
    med = float(dv_[o][np.searchsorted(cw, cw[-1] / 2)])
    return med, float(w.sum())


def upright_params(rgb, mode):
    """Tìm up_rot / up_v / up_h cho Upright: auto, level, vertical, full (như LrC). Trả về dict."""
    zero = {"up_rot": 0.0, "up_v": 0.0, "up_h": 0.0}
    if mode == "off":
        return zero
    lines, w, h = _lines(rgb)
    if not len(lines):
        return zero
    d = lines[:, 2:] - lines[:, :2]
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    vert = lines[np.abs(ang - 90) < 20]
    hor = lines[(ang < 20) | (ang > 160)]
    base = dict.fromkeys(("tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_x", "tr_y"), 0.0)
    base["tr_scale"] = 100.0

    def H(rot, v, hz):
        return _forward_h(w, h, {}, {**base, "up_rot": rot, "up_v": v, "up_h": hz})

    # 1) góc xoay (Level): ưu tiên đường ngang, kết hợp đường dọc gần giữa ảnh (ít bị phối cảnh)
    ah, wh = _robust_angle(hor, "h")
    cx = w / 2
    mid_v = vert[np.abs((vert[:, 0] + vert[:, 2]) / 2 - cx) < w * 0.2] if len(vert) else vert
    xs_v = (vert[:, 0] + vert[:, 2]) / 2 if len(vert) else np.zeros(0)
    two_sides = bool(len(vert) and (xs_v < cx - w * 0.15).any() and (xs_v > cx + w * 0.15).any())
    if len(mid_v) >= 2:
        av, wv = _robust_angle(mid_v, "v")
    elif two_sides:      # đường dọc hai bên: trung bình hai phía triệt tiêu phần phối cảnh
        al, wl = _robust_angle(vert[xs_v < cx], "v")
        ar, wr = _robust_angle(vert[xs_v >= cx], "v")
        av, wv = (None, 0.0) if al is None or ar is None else ((al + ar) / 2, wl + wr)
    elif mode == "level":   # chỉ xoay: dùng được cả đường dọc một phía
        av, wv = _robust_angle(vert, "v")
        wv *= 0.5
    else:                # đường dọc chỉ ở một phía: không tách được xoay với phối cảnh -> để phối cảnh lo
        av, wv = None, 0.0
    cands = [(a, wt) for a, wt in ((ah, wh), (av, wv)) if a is not None]
    rot = 0.0
    if cands:
        rot = sum(a * wt for a, wt in cands) / max(sum(wt for _a, wt in cands), 1e-6)
    rot = float(np.clip(rot, -10, 10))      # up_rot dương = xoay ngược chiều kim đồng hồ, bù đúng độ lệch đo được
    if mode == "level":
        return {"up_rot": round(rot, 2), "up_v": 0.0, "up_h": 0.0}

    # 2) phối cảnh dọc (Vertical): với góc đã cố định, tìm v làm các đường dọc song song
    v = 0.0
    if len(vert) >= 2:
        best = (_angle_cost(vert, H(rot, 0, 0), "v"), 0.0)
        for vv in np.arange(-60, 60.1, 2):
            c = _angle_cost(vert, H(rot, vv, 0), "v") * (1 + 0.0005 * abs(vv))
            if c < best[0]:
                best = (c, float(vv))
        v = best[1]
        for vv in np.arange(v - 2, v + 2.01, 0.5):
            c = _angle_cost(vert, H(rot, vv, 0), "v") * (1 + 0.0005 * abs(vv))
            if c < best[0]:
                best = (c, float(vv))
        v = best[1]
    hz = 0.0
    if mode == "full" and len(hor) >= 2:   # 3) phối cảnh ngang (Full)
        best = (_angle_cost(hor, H(rot, v, 0), "h"), 0.0)
        for hh in np.arange(-40, 40.1, 2):
            c = _angle_cost(hor, H(rot, v, hh), "h") * (1 + 0.0008 * abs(hh))
            if c < best[0]:
                best = (c, float(hh))
        hz = best[1]
    if mode == "auto":     # Auto: cân bằng, sửa vừa phải cho tự nhiên
        v *= 0.7
    return {"up_rot": round(rot, 2), "up_v": round(v, 1), "up_h": round(hz, 1)}


def upright_from_guides(guides, w, h):
    """Guided Upright: các đường người dùng vẽ (toạ độ chuẩn hoá) phải thành thẳng đứng / nằm ngang."""
    if not guides:
        return {"up_rot": 0.0, "up_v": 0.0, "up_h": 0.0}
    L = np.array([[g[0] * w, g[1] * h, g[2] * w, g[3] * h] for g in guides], np.float64)
    d = L[:, 2:] - L[:, :2]
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    vert = L[np.abs(ang - 90) < 45]
    hor = L[np.abs(ang - 90) >= 45]
    base = dict.fromkeys(("tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_x", "tr_y"), 0.0)
    base["tr_scale"] = 100.0

    def cost(r, v, hz):
        H = _forward_h(w, h, {}, {**base, "up_rot": r, "up_v": v, "up_h": hz})
        return _angle_cost(vert, H, "v") * 50 + _angle_cost(hor, H, "h") * 50 + 1e-6 * (v * v + hz * hz)
    use_v = len(vert) >= 2
    use_h = len(hor) >= 2
    best = (cost(0, 0, 0), 0.0, 0.0, 0.0)
    for r in np.arange(-15, 15.01, 1.0):
        for v in (np.arange(-80, 80.1, 8) if use_v else [0.0]):
            for hz in (np.arange(-80, 80.1, 8) if use_h else [0.0]):
                c = cost(r, v, hz)
                if c < best[0]:
                    best = (c, r, v, hz)
    _, r, v, hz = best
    for sr, sv in ((0.5, 4.0), (0.2, 1.5), (0.05, 0.5)):
        for _ in range(4):
            for dr in (-sr, 0, sr):
                for dv_ in ((-sv, 0, sv) if use_v else (0,)):
                    for dh in ((-sv, 0, sv) if use_h else (0,)):
                        c = cost(r + dr, v + dv_, hz + dh)
                        if c < best[0]:
                            best = (c, r + dr, v + dv_, hz + dh)
            _, r, v, hz = best
    return {"up_rot": round(float(r), 2), "up_v": round(float(v), 1), "up_h": round(float(hz), 1)}


# ================================================================== Spot Removal / Red Eye

def _circle_alpha(size, feather):
    r = size / 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.hypot(xx - r + 0.5, yy - r + 0.5) / max(r, 1)
    f = max(feather / 100.0, 0.02)
    return 1 - dv.smoothstep(1 - f, 1.0, d)


def find_source(rgb, x, y, r):
    """Tự chọn vùng nguồn cho spot: so vành xung quanh với các vị trí ứng viên (giống LrC tự chọn)."""
    h, w = rgb.shape[:2]
    L = max(h, w)
    small_f = min(1.0, 800 / L)
    sm = cv2.resize(rgb, None, fx=small_f, fy=small_f, interpolation=cv2.INTER_AREA) if small_f < 1 else rgb
    sh, sw = sm.shape[:2]
    R = max(2, int(r * max(sh, sw)))
    cx, cy = int(x * sw), int(y * sh)
    ring = np.clip(_circle_alpha(4 * R, 30) - np.pad(_circle_alpha(2 * R, 1), R), 0, 1)   # vành quanh vết

    def patch(px, py):
        x0, y0 = px - 2 * R, py - 2 * R
        if x0 < 0 or y0 < 0 or x0 + 4 * R > sw or y0 + 4 * R > sh:
            return None
        return sm[y0:y0 + 4 * R, x0:x0 + 4 * R]
    ref = patch(cx, cy)
    best, bxy = 1e18, None
    for dist in (2.4, 3.2, 4.2):
        for a in range(0, 360, 30):
            px = int(cx + math.cos(math.radians(a)) * dist * R)
            py = int(cy + math.sin(math.radians(a)) * dist * R)
            p = patch(px, py)
            if p is None:
                continue
            if ref is None:
                err = float(np.var(p))
            else:
                err = float(np.sum(((p - ref) ** 2).sum(-1) * ring))
            if err < best:
                best, bxy = err, (px, py)
    if bxy is None:
        bxy = (min(max(cx + 3 * R, 0), sw - 1), cy)
    return bxy[0] / sw, bxy[1] / sh


def apply_spots(rgb, spots):
    if not spots:
        return rgb
    rgb = rgb.copy()
    h, w = rgb.shape[:2]
    L = max(h, w)
    for sp in spots:
        R = max(1, int(round(sp["r"] * L)))
        size = 2 * R + 1
        dx, dy = int(round(sp["x"] * w)) - R, int(round(sp["y"] * h)) - R
        sx, sy = int(round(sp["sx"] * w)) - R, int(round(sp["sy"] * h)) - R
        # vùng hợp lệ (cắt mép)
        x0, y0 = max(0, -dx, -sx), max(0, -dy, -sy)
        x1, y1 = min(size, w - dx, w - sx), min(size, h - dy, h - sy)
        if x1 <= x0 or y1 <= y0:
            continue
        a = _circle_alpha(size, sp.get("feather", 50))[y0:y1, x0:x1] * (sp.get("opacity", 100) / 100.0)
        dst = rgb[dy + y0:dy + y1, dx + x0:dx + x1]
        src = rgb[sy + y0:sy + y1, sx + x0:sx + x1].copy()
        if sp.get("mode", "heal") == "heal":
            sig = max(1.0, R / 3)
            src = src + (cv2.GaussianBlur(dst, (0, 0), sig) - cv2.GaussianBlur(src, (0, 0), sig))
        rgb[dy + y0:dy + y1, dx + x0:dx + x1] = dst * (1 - a[..., None]) + np.clip(src, 0, 1) * a[..., None]
    return rgb


def apply_redeye(rgb, eyes):
    if not eyes:
        return rgb
    rgb = rgb.copy()
    h, w = rgb.shape[:2]
    for e in eyes:
        rx, ry = max(2, e["rx"] * w), max(2, e["ry"] * h)
        cx, cy = e["x"] * w, e["y"] * h
        x0, x1 = int(max(0, cx - rx * 1.2)), int(min(w, cx + rx * 1.2 + 1))
        y0, y1 = int(max(0, cy - ry * 1.2)), int(min(h, cy + ry * 1.2 + 1))
        if x1 <= x0 or y1 <= y0:
            continue
        reg = rgb[y0:y1, x0:x1]
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        ps = 0.7 + e.get("pupil", 50) / 100.0 * 0.6
        d = np.hypot((xx - cx) / (rx * ps), (yy - cy) / (ry * ps))
        inside = 1 - dv.smoothstep(0.75, 1.0, d)
        R, G, B = reg[..., 0], reg[..., 1], reg[..., 2]
        red = dv.smoothstep(1.25, 1.8, R / ((G + B) / 2 + 0.02)) * (R > 0.12)
        m = (inside * red)[..., None]
        dk = 1 - e.get("darken", 50) / 100.0 * 0.6
        grey = ((G + B) / 2 * dk)[..., None]
        rgb[y0:y1, x0:x1] = reg * (1 - m) + grey * m
    return rgb
