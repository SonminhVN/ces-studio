"""Phần Develop theo vị trí: Lens Corrections, Transform (Upright), Spot Removal, Red Eye, Masking.

Toạ độ của spot / red eye / mask là toạ độ chuẩn hoá 0..1 trên ảnh SAU lens + transform + xoay và TRƯỚC crop
(gọi là "không gian hình học"). Bán kính chuẩn hoá theo cạnh dài.
"""
from __future__ import annotations

import hashlib
import math
from collections import OrderedDict

import cv2
import numpy as np

from autoedit.engine import develop as dv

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
    hsv = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    gx = cv2.Sobel(V, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(V, cv2.CV_32F, 0, 1, ksize=3)
    edge = np.hypot(gx, gy)
    k = max(3, int(round(max(h, w) / 600)) * 2 + 1)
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


def _covers(Hinv, w, h, k, scale):
    """Kiểm tra khung ra (thu nhỏ theo scale) có nằm trọn trong ảnh nguồn không."""
    cx, cy = w / 2, h / 2
    ts = np.linspace(0, 1, 9)
    pts = np.concatenate([np.stack([ts * w, np.zeros_like(ts)], 1), np.stack([ts * w, np.full_like(ts, h)], 1),
                          np.stack([np.zeros_like(ts), ts * h], 1), np.stack([np.full_like(ts, w), ts * h], 1)])
    pts = (pts - [cx, cy]) / scale + [cx, cy]
    q = np.concatenate([pts, np.ones((len(pts), 1))], 1) @ Hinv.T
    xu, yu = q[:, 0] / q[:, 2], q[:, 1] / q[:, 2]
    xs, ys = _undist_to_src(xu, yu, w, h, k)
    return bool(np.all((xs >= -0.5) & (xs <= w + 0.5) & (ys >= -0.5) & (ys <= h + 0.5)))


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


def apply_geometry(rgb, s):
    if not geometry_active(s):
        return rgb
    h, w = rgb.shape[:2]
    Hinv, k = geometry_matrix(w, h, s)
    border = dict(borderMode=cv2.BORDER_CONSTANT, borderValue=(FILL, FILL, FILL))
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


# ================================================================== Masking (chỉnh cục bộ)

_AUTO_CACHE: OrderedDict = OrderedDict()



def _img_key(rgb, kind):
    small = cv2.resize(rgb, (24, 16), interpolation=cv2.INTER_AREA)
    return kind + hashlib.md5((np.clip(small, 0, 1) * 31).astype(np.uint8).tobytes()).hexdigest() + \
        f"{rgb.shape[1] / rgb.shape[0]:.3f}"


def _auto_mask(rgb, kind):
    key = _img_key(rgb, kind)
    if key in _AUTO_CACHE:
        _AUTO_CACHE.move_to_end(key)
        m = _AUTO_CACHE[key]
    else:
        s = 640 / max(rgb.shape[:2])
        small = cv2.resize(rgb, None, fx=min(1, s), fy=min(1, s), interpolation=cv2.INTER_AREA)
        m = subject_mask(small) if kind == "subject" else sky_mask(small)
        _AUTO_CACHE[key] = m
        while len(_AUTO_CACHE) > 12:
            _AUTO_CACHE.popitem(last=False)
    return cv2.resize(m, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)


def subject_mask(small):
    """Select Subject: người (YOLOX) + GrabCut tinh mép; không có người thì lấy vùng nổi bật ở giữa."""
    h, w = small.shape[:2]
    img = (np.clip(small, 0, 1) * 255).astype(np.uint8)[..., ::-1].copy()
    boxes = []
    try:
        from autoedit.ai import people
        if people.available():
            boxes = [b for b in people.detect(small, conf=0.35) if b[2] * b[3] > 0.01]
    except Exception:   # noqa: BLE001
        boxes = []
    mask = np.full((h, w), cv2.GC_BGD, np.uint8)
    if boxes:
        yy, xx = np.mgrid[0:h, 0:w]
        for (x, y, bw, bh, _sc) in boxes:
            x0, y0 = int(max(0, (x - bw * 0.05) * w)), int(max(0, (y - bh * 0.03) * h))
            x1, y1 = int(min(w, (x + bw * 1.05) * w)), int(min(h, (y + bh * 1.03) * h))
            box = mask[y0:y1, x0:x1]
            box[box == cv2.GC_BGD] = cv2.GC_PR_BGD          # trong khung: chưa chắc
            ell = ((xx - (x + bw / 2) * w) / (bw * w * 0.55)) ** 2 + ((yy - (y + bh / 2) * h) / (bh * h * 0.55)) ** 2
            inbox = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
            mask[inbox & (ell < 1) & (mask != cv2.GC_FGD)] = cv2.GC_PR_FGD
            # thân người (dải giữa khung) chắc chắn là chủ thể
            core_ = ((np.abs(xx - (x + bw / 2) * w) < bw * w * 0.12) & (yy > (y + bh * 0.1) * h) &
                     (yy < (y + bh * 0.75) * h))
            mask[core_] = cv2.GC_FGD
    else:
        yy, xx = np.mgrid[0:h, 0:w]
        ell = ((xx - w / 2) / (w * 0.32)) ** 2 + ((yy - h * 0.55) / (h * 0.4)) ** 2
        mask[ell < 1] = cv2.GC_PR_FGD
        mask[ell < 0.15] = cv2.GC_FGD
    try:
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(img, mask, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
        m = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)
    except cv2.error:
        m = np.where(mask != cv2.GC_BGD, 1.0, 0.0).astype(np.float32)
    g = cv2.cvtColor(small.astype(np.float32), cv2.COLOR_RGB2GRAY)
    m = _refine(g, m, 4)
    return np.clip(m, 0, 1)


def sky_mask(small):
    """Select Sky: vùng xanh trời / sáng, ít chi tiết, nối liền với mép trên ảnh."""
    h, w = small.shape[:2]
    lab = cv2.cvtColor(np.clip(small, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    g = cv2.cvtColor(small.astype(np.float32), cv2.COLOR_RGB2GRAY)
    tex = cv2.GaussianBlur(np.abs(cv2.Laplacian(g, cv2.CV_32F, ksize=3)), (0, 0), 3)
    blue = (b < -6) & (L > 50)
    bright = (L > 80) & (np.hypot(a, b) < 15)
    yy = np.mgrid[0:h, 0:w][0]
    cand = (blue | bright) & (tex < np.percentile(tex, 45) + 0.01) & (yy < h * 0.7)
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab_cc = cv2.connectedComponents(cand)
    top = set(np.unique(lab_cc[: max(2, h // 30)])) - {0}
    # chỉ nhận vùng chạm mép trên ở phần lớn chiều ngang (trời thật thường trải rộng mép trên)
    keep = [c for c in top if np.mean(lab_cc[: max(2, h // 30)] == c) > 0.08]
    m = np.isin(lab_cc, keep).astype(np.float32) if keep else np.zeros((h, w), np.float32)
    return np.clip(_refine(g, m, 6), 0, 1)


def _refine(guide, m, r):
    """Làm mềm mép mask bám theo cạnh ảnh (guided filter)."""
    k = (2 * r + 1, 2 * r + 1)
    mI = cv2.boxFilter(guide, -1, k)
    mp = cv2.boxFilter(m, -1, k)
    cov = cv2.boxFilter(guide * m, -1, k) - mI * mp
    var = cv2.boxFilter(guide * guide, -1, k) - mI * mI
    a = cov / (var + 1e-3)
    b = mp - a * mI
    return cv2.boxFilter(a, -1, k) * guide + cv2.boxFilter(b, -1, k)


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


def part_raster(part, rgb):
    h, w = rgb.shape[:2]
    t = part.get("type")
    if t in ("linear", "radial") and max(h, w) > 1200:    # mask hình học trơn: tính nhỏ rồi phóng
        f = 1200 / max(h, w)
        sh, sw = max(1, int(round(h * f))), max(1, int(round(w * f)))
        small = part_raster(part, np.zeros((sh, sw, 1), np.float32))
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    if t == "linear":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        x0, y0, x1, y1 = part["x0"] * w, part["y0"] * h, part["x1"] * w, part["y1"] * h
        dx, dy = x1 - x0, y1 - y0
        ll = dx * dx + dy * dy + 1e-6
        tt = ((xx - x0) * dx + (yy - y0) * dy) / ll
        return 1 - dv.smoothstep(0.0, 1.0, tt)
    if t == "radial":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = part["cx"] * w, part["cy"] * h
        rx, ry = max(part["rx"] * w, 1), max(part["ry"] * h, 1)
        an = math.radians(part.get("angle", 0))
        u = (xx - cx) * math.cos(an) + (yy - cy) * math.sin(an)
        v = -(xx - cx) * math.sin(an) + (yy - cy) * math.cos(an)
        d = np.sqrt((u / rx) ** 2 + (v / ry) ** 2)
        f = max(part.get("feather", 50) / 100.0, 0.01)
        return 1 - dv.smoothstep(1 - f, 1.0, d)
    if t == "brush":
        return _brush(part, h, w)
    if t in ("subject", "sky"):
        return _auto_mask(rgb, t)
    if t == "lum_range":
        Y = rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
        lo, hi = part.get("lo", 0) / 100.0, part.get("hi", 100) / 100.0
        sm = max(part.get("smooth", 50) / 100.0 * 0.25, 0.005)
        return dv.smoothstep(lo - sm, lo, Y) * (1 - dv.smoothstep(hi, hi + sm, Y))
    if t == "color_range":
        lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
        d = np.hypot(lab[..., 1] - part.get("a", 0), lab[..., 2] - part.get("b", 0))
        tol = 6 + part.get("tol", 50) / 100.0 * 40
        return 1 - dv.smoothstep(tol * 0.6, tol, d)
    return np.zeros((h, w), np.float32)


def mask_raster(mask, rgb):
    h, w = rgb.shape[:2]
    m = None
    for part in mask.get("parts", []):
        c = part_raster(part, rgb).astype(np.float32)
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


def apply_masks(rgb, masks, nr_scale=1.0, view=None, own=False):
    masks = [mk for mk in masks or () if mk.get("on", True) and mk.get("adj")]
    if not masks:
        return rgb
    base = rgb
    own = own and len(masks) == 1 and rgb.dtype == np.float32 and rgb.flags.writeable      # nhiều mask: mask sau còn đọc ảnh gốc
    for mk in masks:
        m = view.mask(mk, base.shape) if view else mask_raster(mk, base)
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
        for a, b in dv.bands(y1 - y0, x1 - x0):
            x = sub[a:b]
            rgb[y0 + a:y0 + b, x0:x1] = x + (adj[a:b] - x) * m[y0 + a:y0 + b, x0:x1, None]
    if rgb is base and not own:
        return np.clip(rgb, 0, 1).astype(np.float32)
    return np.clip(rgb, 0, 1, out=rgb)
