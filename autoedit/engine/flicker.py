"""Nháy đèn (flicker): dò và khử ảnh lệch sáng / lệch màu trong loạt chụp và sọc sáng tối trong một ảnh.

Đèn điện xoay chiều và đèn LED sáng tối theo chu kỳ. Màn trập nhanh chỉ bắt một đoạn của chu kỳ nên:
  - các ảnh trong cùng loạt chụp sáng tối, ngả màu khác nhau;
  - mỗi hàng của cảm biến đọc ở một thời điểm khác nhau, tạo dải sáng tối chạy song song cạnh dài của cảm biến.
Mô hình cho mỗi ảnh, từng kênh màu, đơn vị EV, u = 0..1 dọc hướng đọc cảm biến:
    F(u) = dc + tổng_h [ a_h cos(2 pi h f u) + b_h sin(2 pi h f u) ]
  - Theo loạt: ghép hai ảnh gần nhau (bù lia máy), lấy hiệu theo từng hàng; cảnh giống nhau tự triệt tiêu, phần còn lại
    là nháy đèn. Mọi ảnh của loạt chung một f.
  - Trong một ảnh: cảnh khác nhau giữa các cột, còn sọc nháy thì mọi cột cùng pha, cùng biên độ, đều suốt chiều đọc.
  - Sân có nhiều đèn lệch pha: mỗi vùng lệch một kiểu, khử theo hàng không đủ -> thêm bản đồ theo vùng (flickermap.py).
Kết quả lưu trong edit["flicker"], áp ở đầu pipeline (trước auto màu), file gốc không đổi. Cùng chỗ đó áp luôn phần cân
sáng đều trong từng ảnh (thanh "Đều sáng", evenlight.py)."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import cv2
import numpy as np

from autoedit.engine import core, evenlight
from autoedit.engine import flickermap as fmap
from autoedit.engine import raw as rawlib
from autoedit.engine.flickermap import LOG, LUM, overlap, shift

NAME = "Smart Deflicker"    # tên hiện trong app
SIDE = 1024                 # cỡ giải mã để đo
GRID = 384                  # cạnh dài ảnh nhỏ dùng khi so theo loạt
COLS, SETS = 192, 6         # dò trong một ảnh: số cột, chia làm mấy nhóm cột để đối chiếu
GAP, KMAX = 1.5, 24         # một loạt: các ảnh cách nhau <= GAP giây, tối đa KMAX ảnh một lượt
HARM = 3
STRIP = 128
MATCH, SPREAD = .42, .30    # hai ảnh cùng cảnh: độ khớp đường nét tối thiểu, độ tản EV trong một hàng tối đa
MIN_DC = {"low": .25, "medium": .15, "high": .08}         # lệch sáng (EV) so với loạt mới báo
MIN_BAND = {"low": .22, "medium": .13, "high": .07}       # sọc: chênh sáng tối (EV)
MIN_TINT = {"low": .22, "medium": .15, "high": .08}       # lệch màu đỏ - xanh (EV)
COHER = {"low": .70, "medium": .63, "high": .56}          # dò trong một ảnh: độ đồng pha giữa các nhóm cột
WIDE, WIDE_MORE = 8.0, .16  # sọc thưa hơn 8 chu kỳ / khung dễ lẫn với cảnh: đòi đồng pha cao hơn, muốn chắc phải có loạt chụp
STEADY = {"low": .45, "medium": .6, "high": .8}
AREA_EV = {"low": .40, "medium": .28, "high": .21}        # lệch theo vùng: mức lệch (EV)
AREA = {"low": .5, "medium": .4, "high": .3}              # và phần vùng so được bị lệch rõ
ENOUGH = .2                 # khử theo hàng còn sót dưới 20% thì không cần bản đồ theo vùng
PROM, TOP = 3.0, 1.3        # đỉnh phổ nổi hơn xung quanh; chênh sáng tối tối đa (EV) chấp nhận khi chỉ có một ảnh


# ------------------------------------------------------------------ đo một ảnh
def shot_info(path):
    """Thông số chụp cần để biết hai ảnh có cùng phơi sáng không."""
    try:
        with rawlib.header(path) as im:
            ex = im.getexif().get_ifd(0x8769)
        num = lambda k: float(ex[k]) if ex.get(k) else None       # noqa: E731
        iso = ex.get(0x8827)
        iso = iso[0] if isinstance(iso, (tuple, list)) and iso else iso
        return {"t": num(0x829A), "f": num(0x829D), "iso": float(iso) if iso else None,
                "bias": float(ex.get(0x9204) or 0), "flash": bool(int(ex.get(0x9209) or 0) & 1)}
    except Exception:  # noqa: BLE001  (ảnh không EXIF: vẫn so được, chỉ thiếu thông số)
        return {"t": None, "f": None, "iso": None, "bias": 0.0, "flash": False}


_TO_LIN = core.srgb_to_linear(np.linspace(0, 1, 65536, dtype=np.float32))
_TO_SRGB = core.linear_to_srgb(np.linspace(0, 1, 65536, dtype=np.float32))


def measure(path):
    """Số đo dùng cho dò nháy (khoảng 0,4 MB mỗi ảnh)."""
    return {**measure_array(core.load_u8(path, SIDE)), "shot": shot_info(path)}


def measure_array(rgb):
    if rgb.dtype != np.uint8:
        rgb = (np.clip(rgb, 0, 1) * 255 + .5).astype(np.uint8)
    ax = 0 if rgb.shape[1] >= rgb.shape[0] else 1            # hướng đọc cảm biến = cạnh ngắn
    if ax:
        rgb = cv2.transpose(rgb)
    h, w = rgb.shape[:2]
    s = min(1.0, GRID / w)
    small = cv2.resize(rgb, (max(32, round(w * s)), max(24, round(h * s))), interpolation=cv2.INTER_AREA)
    fine = cv2.resize(rgb, (COLS, min(h, 680)), interpolation=cv2.INTER_AREA)
    return {"ax": ax, "small": small, "fine": fine}


# ------------------------------------------------------------------ dò trong một ảnh
# Đo độ dốc sáng tối theo hướng đọc L(n + k) - L(n - k) rồi lấy trung vị trên nhiều cột: mép vật và hoa văn chỉ làm lệch một ít
# cột, còn sọc nháy có mặt ở mọi cột. Hai cỡ bước k: bước rộng cho sọc thưa, bước hẹp cho sọc dày.
PARTS = ((0, .5), (.25, .75), (.5, 1))             # đầu, giữa, cuối khung theo hướng đọc
STEPS = ((10, 3.0, 14.0), (3, 14.0, 97.0))         # (k tính cho 680 hàng, tần số từ, đến)


def _slopes(m, k, chans, sets):
    """Độ dốc trung vị theo hàng của từng nhóm cột -> (g (hàng, nhóm), trọng số) cho từng kênh."""
    f = m["fine"]
    peak = f.max(axis=2)
    ok = (peak > 23) & (peak < 247)
    ok = ok[2 * k:] & ok[:-2 * k]
    cnt = ok.reshape(len(ok), sets, -1).sum(2)
    lg, out = cv2.LUT(f, LOG), []
    for c in chans:
        v = lg @ LUM if c is None else lg[..., c]
        d = np.where(ok, v[2 * k:] - v[:-2 * k], np.inf).reshape(len(ok), sets, -1)
        d.sort(axis=2)
        g = np.take_along_axis(d, (cnt // 2)[..., None], 2)[..., 0]
        out.append(np.where(cnt >= 5, g, 0).astype(np.float32))
    return out, np.minimum(cnt / (.3 * COLS / sets), 1).astype(np.float32)


@lru_cache(6)
def _grid(n, i):
    _k, lo, hi = STEPS[i]
    f = np.arange(lo, min(hi, n / 7), .1 if i == 0 else .2)
    return f, _kernels(n, i, f)


def _kernels(n, i, f):
    k = _step(n, i)
    u, out = (np.arange(n - 2 * k) + k + .5) / n, []
    for a, b in PARTS:
        uu = u[int(a * len(u)):int(b * len(u))]
        out.append((np.exp(-2j * np.pi * np.outer(f, uu)) * np.hanning(len(uu) + 2)[1:-1]).astype(np.complex64))
    return out


def _step(n, i):
    return max(1, round(STEPS[i][0] * n / 680))


def _coef(g, w, n, i, f, ker=None):
    """Hệ số Fourier của độ sáng (suy từ độ dốc) theo 3 đoạn và nhóm cột -> (F, 3, nhóm) phức, biên độ EV."""
    out = []
    for (a, b), e in zip(PARTS, ker or _kernels(n, i, f)):
        k = slice(int(a * len(g)), int(b * len(g)))
        ww = np.hanning(k.stop - k.start + 2)[1:-1, None] * w[k]
        sw = np.maximum(ww.sum(0), 1e-6)
        out.append(2 * (e @ (w[k] * (g[k] - (ww * g[k]).sum(0) / sw)).astype(np.complex64)) / sw)
    return np.stack(out, 1) / (2j * np.sin(2 * np.pi * f * _step(n, i) / n))[:, None, None]


def _coherence(c, use):
    """-> (giá trị chung, biên độ, độ đồng pha 0..1) của mẫu phức c (F, 3, nhóm); use: ô đủ dữ liệu."""
    v = c[:, use]
    mid = np.median(v.real, 1) + 1j * np.median(v.imag, 1)
    spread = np.median(np.abs(v - mid[:, None]), 1)
    amp = np.abs(mid)
    return mid, amp, amp / (amp + spread + 1e-6)


def _steady(c, use, mid):
    """Sọc đèn đều suốt khung: từng đoạn (đầu, giữa, cuối) và từng nửa trái / phải phải cho cùng biên độ, cùng pha.
    Trả về độ lệch lớn nhất so với giá trị chung (0 = trùng khít)."""
    bad, n = 0.0, 0
    for sel in [np.arange(3)[:, None] == p for p in range(3)] + [np.arange(SETS)[None] < SETS // 2, np.arange(SETS)[None] >= SETS // 2]:
        v = c[use & np.broadcast_to(sel, use.shape)]
        if len(v) >= 3:
            n += 1
            bad = max(bad, abs(complex(np.median(v.real), np.median(v.imag)) - mid) / (abs(mid) + 1e-9))
    return bad if n >= 3 else 9.0


def _usable(w):
    return np.stack([w[int(a * len(w)):int(b * len(w))].mean(0) > .5 for a, b in PARTS])


def single(m, sens="medium", around=None):
    """Tìm sọc nháy trong một ảnh -> {"f", "z": (HARM, 3) phức, "amp", "coh"} hoặc None. around: chỉ xét quanh tần số này."""
    n = len(m["fine"])
    best = None
    for i, (_k, lo, hi) in enumerate(STEPS):
        if around is not None and not lo - .5 <= around < hi:
            continue
        (g,), w = _slopes(m, _step(n, i), (None,), SETS)
        use = _usable(w)
        if use.sum() < 8:
            continue
        f, ker = _grid(n, i) if around is None else (np.arange(max(2.5, around - .5), around + .5, .05), None)
        co = _coef(g, w, n, i, f, ker)
        mid, amp, coh = _coherence(co, use)
        if around is not None:
            j = int(np.argmax(amp * coh))
            best = (1.0, i, float(f[j]), float(amp[j]), float(coh[j]) if _steady(co[j], use, mid[j]) < .6 else 0.0)
            break
        good = np.flatnonzero((coh > COHER[sens] + WIDE_MORE * (f < WIDE)) & (amp * 2 > MIN_BAND[sens]) & (amp * 2 < TOP))
        for j in good[np.argsort(-coh[good] * np.minimum(amp[good], .3))][:12]:
            # đỉnh phải nổi hẳn lên so với các tần số lân cận (đường biên quảng cáo, hàng ghế cho phổ trải rộng)
            near = (f > f[j] * .55) & (f < f[j] * 1.8) & (np.abs(f - f[j]) > 2.2)
            prom = amp[j] / (np.median(amp[near] if near.any() else amp) + .004)
            score = coh[j] * min(prom / 4, 1.5) * min(amp[j], .3)
            if prom > PROM and _steady(co[j], use, mid[j]) < STEADY[sens] and (best is None or score > best[0]):
                best = (score, i, float(f[j]), float(amp[j]), float(coh[j]))
    if best is None:
        return None
    _s, i, f0, amp, coh = best
    z = np.zeros((HARM, 3), complex)
    for h in range(1, HARM + 1):
        i = 0 if h * f0 < STEPS[0][2] else 1
        if h * f0 >= n / 7:
            break
        gs, w = _slopes(m, _step(n, i), (None, 0, 1, 2), SETS)
        use = _usable(w)
        if use.sum() < 4:
            break
        if h == 1:
            fine = np.arange(f0 - .15, f0 + .151, .01)
            f0 = float(fine[int(np.argmax(_coherence(_coef(gs[0], w, n, i, fine), use)[1]))])
        mid, _a, ch = _coherence(np.concatenate([_coef(g, w, n, i, np.array([h * f0])) for g in gs]), use)
        if h > 1 and ch[0] < .6:
            continue
        z[h - 1] = np.conj(mid[1:])
    return {"f": f0, "z": z, "amp": amp, "coh": coh}


# ------------------------------------------------------------------ dò theo loạt
def _logs(m):
    peak = m["small"].max(axis=2)
    return cv2.LUT(m["small"], LOG), (peak > 23) & (peak < 242)


def _median(d, ok, cnt):
    """Trung vị theo hàng của các điểm hợp lệ, d (n, m, 3) -> (n, 3)."""
    v = np.sort(np.where(ok[..., None], d, np.inf).transpose(0, 2, 1), axis=2)
    return v[np.arange(len(d))[:, None], np.arange(3)[None], (cnt // 2)[:, None]]


def _pair(a, b, la, lb):
    """Hiệu EV theo hàng giữa hai ảnh của một loạt -> (ua, ub, y (n, 3), trọng số) hoặc None nếu không cùng cảnh."""
    if a["small"].shape != b["small"].shape or a["ax"] != b["ax"]:
        return None
    dx, dy, c = shift(a, b)
    if c < MATCH:
        return None
    (ya, yb), (ka, kb) = overlap(la[0], lb[0], dx, dy), overlap(la[1], lb[1], dx, dy)
    ok = ka & kb
    cnt = ok.sum(1)
    good = cnt > .25 * ok.shape[1]
    if good.sum() < 24:
        return None
    n = a["small"].shape[0]
    rows = np.arange(max(0, -dy), max(0, -dy) + len(cnt))[good]
    d, ok, c = (ya - yb)[good], ok[good], cnt[good]
    y = _median(d, ok, c)
    dev = _median(np.abs(d - y[:, None]), ok, c).mean(1)
    if np.median(dev) > SPREAD:
        return None
    # hai nửa trái / phải đo riêng: nháy đèn cho cùng kết quả ở cả hai, cảnh khác nhau thì không
    half = d.shape[1] // 2
    side = [_median(d[:, k], ok[:, k], ok[:, k].sum(1)) for k in (slice(0, half), slice(half, None))]
    full = np.isfinite(side[0]).all(1) & np.isfinite(side[1]).all(1) & (ok[:, :half].sum(1) > 12) & (ok[:, half:].sum(1) > 12)
    if full.sum() < 24:
        return None
    rows, y, dev, c = rows[full], y[full], dev[full], c[full]
    side = [v[full] @ LUM for v in side]
    w = 1 / (dev + .03) * np.sqrt(np.minimum(c / (.7 * ok.shape[1]), 1))
    # máy nhích lên xuống hoặc zoom nhẹ: nền tối dần theo chiều dọc (cỏ, trời) tạo hiệu giống sọc. Phần đó tỉ lệ với độ dốc
    # sáng tối theo hàng, tách riêng ra để không tính vào nháy đèn
    prof = _median(yb, kb, kb.sum(1)) @ LUM
    prof = cv2.GaussianBlur(np.where(np.isfinite(prof), prof, 0).astype(np.float32)[:, None], (1, 0), 0, sigmaY=1.5)[:, 0]
    grad = np.clip(np.gradient(prof), -.5, .5)[good][full]
    q, r = np.linalg.qr(np.stack([grad, grad * (rows / n - .5)], 1) * w[:, None] + 1e-9)
    q = q[:, np.abs(np.diag(r)) > 1e-3]
    one = w - q @ (q.T @ w)
    q1 = np.concatenate([q, (one / np.linalg.norm(one))[:, None]], 1)
    third = np.array_split(np.arange(len(rows)), 3)
    tiles = np.array([np.median(v[t]) for v in side for t in third])
    return {"ua": (rows + .5) / n, "ub": (rows + dy + .5) / n, "y": y, "w": w / w.mean(), "dev": float(np.median(dev)),
            "side": side, "tiles": tiles, "q": q, "q1": q1}


def _design(u, f, k):
    """Cột cos, sin của k hoạ âm tại u -> (n, 2k)."""
    t = 2 * np.pi * np.outer(u, f * np.arange(1, k + 1))
    return np.concatenate([np.cos(t), np.sin(t)], 1)


def _part(p, m, q="q"):
    """Nhân trọng số rồi bỏ thành phần do khung hình xê dịch (q1: bỏ cả mức chung)."""
    m = m * (p["w"][:, None] if m.ndim == 2 else p["w"])
    return m - p[q] @ (p[q].T @ m)


def _fit2(c, s, y):
    """Bình phương tối thiểu y ~ a c + b s cho từng cột -> (a, b, phần năng lượng giải thích được)."""
    aa, bb, ab, ya, yb = (c * c).sum(0), (s * s).sum(0), (c * s).sum(0), c.T @ y, s.T @ y
    det = np.maximum(aa * bb - ab * ab, 1e-4 * aa * bb + 1e-9)
    a, b = (bb * ya - ab * yb) / det, (aa * yb - ab * ya) / det
    return a, b, a * ya + b * yb


def _explained(pairs, fs):
    """Phần dao động của các hiệu theo hàng được giải thích bởi một sóng, cho từng tần số trong fs."""
    e, t = 0.0, 0.0
    for p in pairs:
        ph = 2 * np.pi * np.outer(p["ua"], fs)
        y = _part(p, p["y"] @ LUM, "q1")
        e = e + _fit2(_part(p, np.cos(ph), "q1"), _part(p, np.sin(ph), "q1"), y)[2]
        t += float(y @ y)
    return e / max(t, 1e-9)


def _agree(pairs, f):
    """Sóng tìm từ nửa trái khung hình giải thích được bao nhiêu nửa phải và ngược lại (1 = khớp hoàn toàn)."""
    e = t = 0.0
    for p in pairs:
        ph = 2 * np.pi * p["ua"][:, None] * f
        c, s = _part(p, np.cos(ph), "q1"), _part(p, np.sin(ph), "q1")
        l, r = (_part(p, v, "q1") for v in p["side"])
        for x, y in ((l, r), (r, l)):
            a, b, _e = _fit2(c, s, x)
            e += float(np.sum((y - c[:, 0] * a[0] - s[:, 0] * b[0]) ** 2))
            t += float(y @ y)
    return 1 - e / max(t, 1e-9)


def _frequency(pairs, n):
    """Tần số sọc chung của loạt -> (f, độ khớp giữa hai nửa khung)."""
    fs = np.concatenate([np.arange(.3, 4, .1), np.arange(4, 12, .2), np.arange(12, n / 6, .3)])
    use = sorted(pairs, key=lambda p: p["dev"])[:10]
    i = int(np.argmax(_explained(use, fs)))
    step = .1 if fs[i] < 4 else .2 if fs[i] < 12 else .3
    fine = np.linspace(max(.25, fs[i] - step), fs[i] + step, 25)
    f = float(fine[int(np.argmax(_explained(use, fine)))])
    return f, _agree(use, f)


def _solve(idx_pairs, K, f, harm):
    """Bình phương tối thiểu cho mọi ảnh của loạt -> dc (K, 3), z (K, HARM, 3) phức (a + i b)."""
    P = 1 + 2 * harm
    A = np.zeros((K * P, K * P))
    B = np.zeros((K * P, 3))
    for (i, j), p in idx_pairs:
        ua, ub, y = p["ua"], p["ub"], p["y"]
        Xi = np.concatenate([np.ones((len(ua), 1)), _design(ua, f, harm)], 1) if harm else np.ones((len(ua), 1))
        Xj = np.concatenate([np.ones((len(ub), 1)), _design(ub, f, harm)], 1) if harm else np.ones((len(ub), 1))
        X, Y = _part(p, np.concatenate([Xi, -Xj], 1)), _part(p, y)
        ii = np.r_[i * P:i * P + P, j * P:j * P + P]
        A[np.ix_(ii, ii)] += X.T @ X
        B[ii] += X.T @ Y
    A += np.eye(K * P) * 1e-3 * max(np.trace(A) / (K * P), 1e-6)
    q = np.linalg.solve(A, B).reshape(K, P, 3)
    z = np.zeros((K, HARM, 3), complex)
    if harm:
        z[:, :harm] = q[:, 1:1 + harm] + 1j * q[:, 1 + harm:]
    return q[:, 0], z


def _center(z, prior):
    """Hiệu giữa các ảnh không cho biết phần sọc chung của cả loạt. Đèn sáng tối cùng biên độ ở mọi ảnh, chỉ khác pha,
    nên các điểm z nằm trên một đường tròn quanh gốc: tìm tâm. prior: z đo riêng từng ảnh (None nếu không có)."""
    c, lam = 0j, .15 * len(z)
    got = [(i, p) for i, p in enumerate(prior) if p is not None]
    if len(got) >= max(1, len(z) // 3):
        return np.median([(z[i] - p).real for i, p in got]) + 1j * np.median([(z[i] - p).imag for i, p in got])
    if len(z) < 3:
        return 0j
    scale = np.abs(z).mean() + 1e-9
    v = z / scale
    for _ in range(40):
        d = v - c
        r = np.abs(d) + 1e-9
        J = np.stack([-(d.real / r - np.mean(d.real / r)), -(d.imag / r - np.mean(d.imag / r))], 1)
        g, H = J.T @ (r - r.mean()), J.T @ J + lam * .1 * np.eye(2)
        s = np.linalg.solve(H, -g - lam * .1 * np.array([c.real, c.imag]))
        c += complex(*np.clip(s, -.3, .3))
    return c * scale if abs(c) < 1.5 else 0j


def burst(ms, sens="medium"):
    """ms: số đo của một loạt (theo thứ tự chụp) -> danh sách kết quả (None = không so được với ảnh nào)."""
    K = len(ms)
    if K < 2:
        return [None] * K
    logs = [_logs(m) for m in ms]
    pr = [((i, j), p) for d in (1, 2) for i in range(K - d) for j in [i + d]
          if (p := _pair(ms[i], ms[j], logs[i], logs[j])) is not None]
    if not pr:
        return [None] * K
    group = _components(K, [ij for ij, _p in pr])
    out = [None] * K
    n = ms[0]["small"].shape[0]
    for g in group:
        if len(g) < 2:
            continue
        pos = {i: k for k, i in enumerate(g)}
        sub = [((pos[i], pos[j]), p) for (i, j), p in pr if i in pos and j in pos]
        f, ratio = _frequency([p for _ij, p in sub], n)
        singles = [single(ms[i], sens) for i in g]
        fs = [s["f"] for s in singles if s]
        if len(fs) >= max(2, len(g) / 2):                  # đa số ảnh tự thấy sọc cùng tần số: tin tần số đó
            f1 = float(np.median(fs))
            if np.mean(np.abs(np.array(fs) - f1) < .4) > .6 and (r1 := _agree([p for _ij, p in sub], f1)) > .3:
                f, ratio = f1, max(r1, .5)
        band = ratio > .42
        harm = 0 if not band else min(HARM if f > 1 else 1, max(1, int(n / 5 / f)))
        dc, z = _solve(sub, len(g), f, harm)
        if band:
            prior = [single(ms[i], sens, around=f) if f >= 3 else None for i in g]
            prior = [p if p and p["coh"] > .6 else None for p in prior]
            for h in range(harm):
                for c in range(3):
                    z[:, h, c] -= _center(z[:, h, c], [p["z"][h, c] if p else None for p in prior])
            for k in range(len(g)):                        # sóng tìm được phải làm hiệu giữa các ảnh nhỏ đi rõ rệt
                if not _helps(sub, k, dc, z, f):
                    dc[k] += _wave_mean(z[k], f)
                    z[k] = 0
        mean = dc + np.array([_wave_mean(z[k], f) for k in range(len(g))])
        ref = np.median(mean, 0) if len(g) > 2 else mean[int(np.argmax(mean @ LUM))]
        # nhiều hơn 2 ảnh: canh theo ảnh giữa của loạt; chỉ có 2 ảnh: canh theo tấm sáng hơn
        for k, i in enumerate(g):
            # độ lệch sáng phải đều khắp khung: so độ tản giữa 6 ô của các cặp có ảnh này
            sp = [float(np.median(np.abs(p["tiles"] - np.median(p["tiles"])))) for ij, p in sub if k in ij]
            out[i] = {"dc": dc[k] - ref, "f": f if band else 0.0, "z": z[k], "n": len(g), "mean": mean[k] - ref,
                      "noise": float(np.median(sp)) if sp else 0.0}
    return out


def _helps(pairs, k, dc, z, f):
    a = b = 0.0
    for (i, j), p in pairs:
        if k in (i, j):
            e = p["y"] - dc[i] - _wave(z[i], f, p["ua"]) + dc[j] + _wave(z[j], f, p["ub"])
            a += float(np.sum(_part(p, p["y"] @ LUM, "q1") ** 2))
            b += float(np.sum(_part(p, e @ LUM, "q1") ** 2))
    return b < .6 * a


def _wave_mean(z, f):
    u = (np.arange(64) + .5) / 64
    return _wave(z, f, u).mean(0)


def _wave(z, f, u):
    t = 2 * np.pi * np.outer(u, f * np.arange(1, HARM + 1))
    return np.cos(t) @ z.real + np.sin(t) @ z.imag


def _components(k, edges):
    par = list(range(k))

    def find(i):
        while par[i] != i:
            i = par[i]
        return i
    for a, b in edges:
        par[find(a)] = find(b)
    g = {}
    for i in range(k):
        g.setdefault(find(i), []).append(i)
    return list(g.values())


# ------------------------------------------------------------------ gộp lại thành kết quả
def groups(shots):
    """shots: [(khoá, máy, giờ chụp, thông số)] -> [[khoá...]] các loạt chụp cùng thiết lập phơi sáng (tách bracket, ảnh có flash)."""
    out, last = [], {}
    for key, cam, t, s in sorted(shots, key=lambda x: (x[1] or "?", x[2] or 0, str(x[0]))):
        g = last.get(cam)
        if g and 0 <= (t or 0) - g[-1][1] <= GAP and len(g) < KMAX and _same_setup(g[-1][2], s):
            g.append((key, t or 0, s))
        else:
            g = [(key, t or 0, s)]
            out.append(g)
            last[cam] = g
    return [[k for k, _t, _s in g] for g in out]


def _same_setup(a, b):
    if a["flash"] != b["flash"] or abs(a["bias"] - b["bias"]) > .2:
        return False
    if all(x[k] for x in (a, b) for k in ("t", "f", "iso")):
        ev = lambda s: np.log2(s["t"] * s["iso"] / s["f"] ** 2)         # noqa: E731
        return abs(ev(a) - ev(b)) < .5
    return True


DAYLIGHT = 12.0            # EV100: cỡ 10.000 lux, ngoài trời ban ngày. Đèn sân vận động mạnh nhất cũng chỉ khoảng 10


def daylight(s):
    """Thông số chụp cho thấy cảnh sáng như ngoài trời ban ngày: đèn, nếu có, không đáng kể nên không thể nháy."""
    return bool(s["t"] and s["f"] and s["iso"]) and float(np.log2(s["f"] ** 2 / s["t"] * 100 / s["iso"])) >= DAYLIGHT


def nothing(n):
    """Kết quả "không nháy" của một ảnh trong loạt n ảnh."""
    return {"kind": "", "ev": 0.0, "band": 0.0, "tint": 0.0, "n": n, "fix": None}


def analyse(ms, sens="medium"):
    """ms: số đo các ảnh của một loạt -> [kết quả] cùng thứ tự: {"kind": "" | "frame" | "band" | "both" | "area", "ev", "band", "tint",
    "n": số ảnh đã so, "fix": thiết lập cho edit["flicker"] hoặc None}."""
    out = [_verdict(m, r, sens) for m, r in zip(ms, burst(ms, sens))]
    # cả loạt chụp cùng tốc màn trập nên cùng tần số sọc: ảnh chưa thấy sọc thì dò lại đúng tần số của ảnh khác trong loạt
    known = [r["fix"]["f"] for r in out if r["band"]]
    if known and len(known) < len(ms) and (f := float(np.median(known))) >= 3:
        for i, m in enumerate(ms):
            if not out[i]["band"] and (s := single(m, sens, around=f)) and s["coh"] > .62:
                out[i] = _verdict(m, out[i]["raw"], sens, s)
    out = [{k: v for k, v in r.items() if k != "raw"} for r in out]
    return _by_area(ms, out, sens) if len(ms) > 1 else out


def _by_area(ms, out, sens):
    """Loạt chụp dưới nhiều đèn lệch pha: thay / bổ sung kết quả theo hàng bằng bản đồ theo vùng."""
    b = fmap.Burst(ms)

    def left(maps):                                  # (mức lệch, phần vùng bị lệch) giữa các ảnh của loạt
        v = [x for m in maps if m and (x := fmap.strength(*m))[1]]
        return np.median(v or [(0, 0)], axis=0)
    ev, part = left(b.solve(rounds=1))
    if part < AREA[sens] or ev < AREA_EV[sens]:
        return out
    maps, dense = b.solve(), False
    if any(r["fix"] for r in out):
        rows = [r["fix"] and np.broadcast_to(curve(r["fix"], (np.arange(len(m["small"])) + .5) / len(m["small"]))[:, None],
                                             m["small"].shape).astype(np.float32) for m, r in zip(ms, out)]
        if left(b.solve(rows, 1))[0] < ENOUGH * ev:
            return out
        dense = max(r["fix"].get("f", 0) for r in out if r["fix"]) >= WIDE       # sọc dày: bản đồ quá thô, giữ phần theo hàng
        maps = b.solve(rows) if dense else maps
    for i, (m, r, got) in enumerate(zip(ms, out, maps)):
        if got is None or (amount := fmap.strength(*got)[0]) < .1:
            continue
        old = r["fix"] if dense and r["fix"] else {"ax": m["ax"], "dc": [0.0, 0.0, 0.0]}
        out[i] = {**r, "kind": "area", "ev": round(amount, 3), "band": r["band"] if dense else 0.0, "n": len(ms),
                  "fix": {**old, "map": fmap.pack(got[0])}}
    return out


def _verdict(m, r, sens, s=None):
    raw = r
    if r is None or not r["f"]:
        s = s or single(m, sens)
        if s:
            r = {"dc": r["dc"] if r else np.zeros(3), "mean": r["mean"] if r else np.zeros(3), "f": s["f"], "z": s["z"], "n": r["n"] if r else 1,
                 "noise": r["noise"] if r else 0.0}
    if r is None:
        return {"kind": "", "ev": 0.0, "band": 0.0, "tint": 0.0, "n": 1, "fix": None, "raw": None}
    u = (np.arange(256) + .5) / 256
    wv = _wave(r["z"], r["f"], u) if r["f"] else np.zeros((1, 3))
    lum = wv @ LUM
    ptp = float(np.percentile(lum, 98) - np.percentile(lum, 2))
    ev, tint = float(r["mean"] @ LUM), float(r["mean"][0] - r["mean"][2])
    band = ptp >= MIN_BAND[sens]
    frame = (abs(ev) >= MIN_DC[sens] or abs(tint) >= MIN_TINT[sens]) and (band or max(abs(ev), abs(tint)) > 1.5 * r["noise"])
    kind = "both" if band and frame else "band" if band else "frame" if frame else ""
    fix = None
    if kind:
        dc = r["dc"] if frame else r["dc"] - r["mean"]
        fix = {"ax": m["ax"], "dc": [round(float(np.clip(v, -2, 2)), 4) for v in dc]}
        if band:
            z = r["z"]
            fix |= {"f": round(r["f"], 4), "z": [[[round(float(z[h, c].real), 4), round(float(z[h, c].imag), 4)] for c in range(3)]
                                                for h in range(HARM) if np.abs(z[h]).max() > .004]}
            if not frame:                       # chỉ khử sọc: giữ nguyên độ sáng chung của ảnh
                fix["dc"] = [round(-float(v), 4) for v in _wave_mean(r["z"], r["f"])]
    return {"kind": kind, "ev": round(ev, 3), "band": round(ptp if band else 0.0, 3), "tint": round(tint, 3), "n": r["n"], "fix": fix, "raw": raw}


def describe(r):
    """Kết quả dò -> một dòng cho người dùng."""
    if not r or not r.get("kind"):
        return "Không thấy nháy đèn" + ("" if not r or r.get("n", 1) > 1 else " (ảnh lẻ: chỉ dò được sọc)")
    if r["kind"] == "area":
        return f"Nháy đèn: từng vùng sáng tối, ngả màu khác nhau, lệch tới {r['ev']:.1f} EV"
    t = []
    if r["kind"] in ("frame", "both"):
        t.append(f"{'sáng' if r['ev'] > 0 else 'tối'} hơn loạt {abs(r['ev']):.1f} EV" if abs(r["ev"]) >= .05 else "lệch màu so với loạt")
    if r["kind"] in ("band", "both"):
        t.append(f"có sọc, chênh {r['band']:.1f} EV")
    return "Nháy đèn: " + ", ".join(t)


# ------------------------------------------------------------------ khử
def active(edit):
    e = edit or {}
    return bool(e.get("flicker") and e.get("flicker_amt"))


def missing(edit):
    """Đã bật khử nháy (copy, preset...) nhưng ảnh này chưa được đo."""
    e = edit or {}
    return bool(e.get("flicker_amt") and not e.get("flicker") and "detail" not in (e.get("off") or ()))


def flagged(it):
    """Ảnh dò thấy nháy rõ (mức dò thường) mà chưa khử: bộ lọc và huy hiệu ở Culling."""
    r = it.extra.get("flicker") or {}
    return bool(r.get("kind")) and r.get("sens") == "medium" and not active(it.edit)


def evening(edit):
    """Mức "Đều sáng", 0..1."""
    return float((edit or {}).get("flicker_even") or 0) / 100.0


def changes(edit):
    """Có việc gì phải làm với ánh sáng ở đầu pipeline không (khử nháy hoặc cân đều)."""
    return active(edit) or evening(edit) > 0


def key(edit):
    """Khoá cache của phần khử nháy + cân sáng đều (None = không dùng)."""
    return repr([edit.get(k) for k in ("flicker_amt", "flicker", "flicker_even")]) if changes(edit) else None


def curve(fix, u):
    """F(u) theo EV, (n, 3)."""
    out = np.tile(np.float64(fix["dc"]), (len(u), 1))
    for h, row in enumerate(fix.get("z") or [], 1):
        t = 2 * np.pi * h * fix["f"] * u
        for c, (a, b) in enumerate(row):
            out[:, c] += a * np.cos(t) + b * np.sin(t)
    return out


def apply(rgb, edit, own=False):
    """Khử nháy theo edit["flicker"] rồi cân sáng đều theo edit["flicker_even"], trong một lượt. own: được ghi đè lên rgb."""
    if not changes(edit):
        return rgb
    ax, rows, area = _deflicker_ev(edit)
    if evening(edit):
        side = (evenlight.W * 4, evenlight.H * 4)
        small = cv2.resize(rgb, side if rgb.shape[1] >= rgb.shape[0] else side[::-1], interpolation=cv2.INTER_AREA)
        if rows or area is not None:                       # đo trên ảnh đã khử nháy, kẻo bù hai lần
            small = _relight(small, ax, rows and rows(small.shape[ax]), area)
        even = evening(edit) * evenlight.cached_field(small)
        if area is not None:
            even = cv2.resize(even, area.shape[1::-1], interpolation=cv2.INTER_LINEAR) + area
        area = even
    own = own and rgb.dtype == np.float32 and rgb.flags.writeable and rgb.flags.c_contiguous
    return _relight(rgb, ax, rows and rows(rgb.shape[ax]), area, rgb if own else None)


def _deflicker_ev(edit):
    """-> (hướng đọc cảm biến, hàm n -> EV theo hàng (n, 3) hoặc None, bản đồ EV theo vùng hoặc None), đã nhân mức khử."""
    if not active(edit):
        return 0, None, None
    fix, k = edit["flicker"], edit["flicker_amt"] / 100.0
    ax, area = fix.get("ax", 0), None
    if fix.get("map"):
        area = k * fmap.unpack(fix["map"])
        area = cv2.transpose(area) if ax else area
    return ax, lambda n: k * curve(fix, (np.arange(n) + .5) / n), area


def _relight(rgb, ax, rows, area, out=None):
    """Bớt đi `rows` (EV theo hàng) và `area` (bản đồ EV nhỏ) khỏi ánh sáng của ảnh. Vùng cháy giữ nguyên trắng, không ngả màu."""
    h, w = rgb.shape[:2]

    def gain(ev):
        return np.exp2(-np.clip(ev, -2.5, 2.5)).astype(np.float32)
    if rows is not None:
        rows = gain(rows)
        rows = rows[:, None] if ax == 0 else rows[None]
    if area is not None:
        area = gain(area)
        sx, sy = area.shape[1] / w, area.shape[0] / h
    out = np.empty(rgb.shape, np.float32) if out is None else out

    def part(tops):                                       # từng dải, dùng lại bộ đệm: ảnh 24 MP không tốn thêm bộ nhớ
        x, t, idx, g = (np.empty((STRIP, w, 3), d) for d in (np.float32, np.float32, np.uint16, np.float32))
        for a in tops:
            m = min(STRIP, h - a)
            X, T, I, G = x[:m], t[:m], idx[:m], g[:m]
            core.lut16(_index(rgb[a:a + m], T, I), _TO_LIN, X)
            G[...] = 1 if rows is None else rows[a:a + m] if ax == 0 else rows
            if area is not None:
                M = np.float64([[sx, 0, sx / 2 - .5], [0, sy, (a + .5) * sy - .5]])
                cv2.warpAffine(area, M, (w, m), dst=T, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
                G *= T
            # vùng sáng nén dần để chỗ cháy vẫn trắng: g x / (1 + (g - 1) x^2)
            np.subtract(G, 1, out=T)
            T *= X
            T *= X
            T += 1
            X *= G
            X /= T
            core.lut16(_index(X, T, I), _TO_SRGB, out[a:a + m])
    tops = range(0, h, STRIP)
    jobs = min(4, os.cpu_count() or 1, len(tops))
    if jobs < 2 or h * w < 1e6:
        part(tops)
    else:
        with ThreadPoolExecutor(jobs) as ex:
            list(ex.map(part, (tops[i::jobs] for i in range(jobs))))
    return out


def _index(v, tmp, idx):
    """Giá trị 0..1 -> chỉ số bảng tra 16 bit (ghi vào idx, tmp là chỗ tính tạm)."""
    np.clip(v, 0, 1, out=tmp)
    tmp *= 65535
    tmp += .5
    idx[...] = tmp
    return idx
