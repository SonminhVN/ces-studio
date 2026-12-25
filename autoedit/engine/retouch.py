"""Retouch chân dung (tab Retouch): Heal, Dodge & Burn, Portrait Volumes, làm trắng răng. Tự viết, chạy trên máy.

Mỗi khuôn mặt: 478 mốc mặt + mô hình màu da của chính người đó -> mặt nạ da (trừ mắt, lông mày, môi, râu, tóc).
* Heal: tìm đốm nhỏ tối / đỏ nổi trên nền da, vá bằng nền nội suy + vân da lấy ngay cạnh.
* Dodge & Burn: san dải tần giữa vân da và khối mặt (vết loang, quầng), lỗ chân lông và khối mặt giữ nguyên.
* Portrait Volumes: tăng sáng / tối theo khối có sẵn của mặt và theo mốc mặt.
* Làm trắng răng: bớt ngả vàng và sáng lên, chỉ trên răng (ai/teeth.py).
Mọi kích thước tính theo bề ngang khuôn mặt nên preview và ảnh xuất cho cùng kết quả. Các bản đồ thay đổi được nhớ lại,
kéo thanh cường độ chỉ là nhân hệ số."""
from __future__ import annotations

import threading
import zlib

import cv2
import numpy as np

from autoedit.ai import faceai, teeth
from autoedit.design.inpaint import membrane

KEYS = ("rt_heal", "rt_db", "rt_color", "rt_vol", "rt_teeth")          # có cường độ > 0 thì mới chạy
TOOLS = (("rt_heal", "Heal", ("rt_heal",)), ("rt_db", "Dodge & Burn", ("rt_db", "rt_color")),
         ("rt_vol", "Portrait Volumes", ("rt_vol",)), ("rt_teeth", "Làm trắng răng", ("rt_teeth",)))
START = {"rt_heal": 80.0, "rt_db": 30.0, "rt_color": 20.0, "rt_vol": 15.0, "rt_teeth": 50.0}       # mức "Tự nhiên"
MOST = 40                                                  # nhiều nhất bấy nhiêu khuôn mặt trong một ảnh (ảnh tập thể), mặt to trước
MIN_FACE = 28                                              # px: mặt nhỏ hơn thì bỏ qua
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150,
        136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
HOLES = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7],                      # mắt
         [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249],
         [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146],         # môi
         [70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276])      # lông mày
LIGHT = ((151, .11, .8), (6, .035, .7), (197, .035, .8), (195, .035, .8), (50, .075, .9), (280, .075, .9), (199, .06, .6))
SHADE = ((187, .075, .9), (411, .075, .9), (172, .09, .8), (397, .09, .8), (103, .08, .5), (332, .08, .5),
         (198, .03, .6), (420, .03, .6))
_lock = threading.Lock()
CACHE_MB = 160
_cache: dict = {}                                          # khoá -> (bản đồ, số byte); đầy CACHE_MB thì bỏ cái cũ nhất


# ------------------------------------------------------------------ retouch khi xuất (tab Export)
def has_own(edit):
    """Ảnh có retouch riêng không (công tắc panel tắt thì không tính)."""
    off = set((edit or {}).get("off") or [])
    return any((edit or {}).get(k) for g, _n, ks in TOOLS if g not in off for k in ks)


def export_set(es):
    """Thiết lập rt_* sẽ dùng: chỉ các công cụ đang tích; công cụ tích mà chưa đặt mức thì lấy mức Tự nhiên."""
    out = {k: v for k, v in (es.get("retouch") or {}).items() if k.startswith("rt_")}
    on = es.get("retouch_tools") or []
    for g, _n, ks in TOOLS:
        if g not in on:
            for k in ks:
                out.pop(k, None)
        elif not any(out.get(k) for k in ks):
            out.update({k: START[k] for k in ks})
    return out


def with_set(edit, rt):
    """`edit` với toàn bộ phần retouch thay bằng `rt`."""
    out = {k: v for k, v in (edit or {}).items() if not k.startswith("rt_")}
    if out.get("off"):
        out["off"] = [g for g in out["off"] if not g.startswith("rt_")]
    return {**out, **rt}


def for_export(edit, es):
    """Thiết lập của ảnh khi xuất, sau khi xét mục Retouch của tab Export."""
    if not es.get("retouch_on") or (es.get("retouch_keep", True) and has_own(edit)):
        return dict(edit or {})
    return with_set(edit, export_set(es))


def export_summary(es):
    rt = export_set(es)
    return " · ".join(f"{n} {max(rt.get(k, 0) for k in ks):.0f}" for g, n, ks in TOOLS if g in (es.get("retouch_tools") or []))


def _weight(v):
    """Kết quả này chiếm bao nhiêu byte."""
    return v.nbytes if isinstance(v, np.ndarray) else sum(map(_weight, v)) if isinstance(v, (list, tuple)) else 64


def _memo(key, fn):
    with _lock:
        if key in _cache:
            _cache[key] = _cache.pop(key)
            return _cache[key][0]
    v = fn()
    n = _weight(v)
    with _lock:
        room = CACHE_MB * 1e6 - n
        while _cache and sum(size for _v, size in _cache.values()) > room:
            _cache.pop(next(iter(_cache)))
        _cache[key] = v, n
    return v


def _finger(rgb):
    s = rgb[::max(1, rgb.shape[0] // 97), ::max(1, rgb.shape[1] // 97)]
    return rgb.shape[:2] + (zlib.crc32(np.ascontiguousarray(s).tobytes()),)


def active(edit):
    return any((edit or {}).get(k) for k in KEYS)


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _luma(rgb):
    return rgb @ np.array([.299, .587, .114], np.float32)


def _mblur(x, m, s):
    """Gaussian chỉ tính trong mặt nạ (không kéo màu tóc, nền vào da)."""
    k = m if x.ndim == 2 else m[..., None]
    a, b = cv2.GaussianBlur(x * k, (0, 0), s), cv2.GaussianBlur(m, (0, 0), s)
    return a / np.maximum(b if x.ndim == 2 else b[..., None], 1e-3)


def find_faces(rgb):
    """-> [{"roi": (x0, y0, x1, y1), "pts": mốc theo roi, "W": bề ngang mặt}], lớn -> nhỏ. Mặt quay nghiêng không đặt được mốc thì đứng cuối và có
    "side": khuôn mặt theo roi; chỉ làm trắng răng được."""
    out, turned = [], []
    H, W = rgb.shape[:2]
    for f in faceai.detect(rgb, side=1600)[:MOST]:
        x, y, w, h = f["box"]
        if w < MIN_FACE:
            continue
        r = faceai.landmarks(rgb, f)
        x0, y0 = int(max(0, x - .45 * w)), int(max(0, y - .3 * h))
        x1, y1 = int(min(W, x + 1.45 * w)), int(min(H, y + 1.65 * h))
        if r is None or r[1] < 0.5:
            turned.append({"roi": (x0, y0, x1, y1), "side": {"box": (x - x0, y - y0, w, h), "pts": np.float32(f["pts"]) - (x0, y0)}})
            continue
        pts = r[0][:, :2] - (x0, y0)
        out.append({"roi": (x0, y0, x1, y1), "pts": pts.astype(np.float32), "W": float(np.ptp(pts[OVAL, 0]) * .5 + w * .5),
                    "open": (x0 > 0, y0 > 0, x1 < W, y1 < H)})                # cạnh nào của ô không phải cạnh ảnh
    for f in out:                                                              # tâm (theo ô của f) và bề ngang các khuôn mặt khác
        f["others"] = [((g["pts"][10] + g["pts"][152]) / 2 + np.subtract(g["roi"][:2], f["roi"][:2]), g["W"]) for g in out if g is not f]
    return out + turned


def _share(w, h, face, k):
    """Phần của khuôn mặt này trong từng điểm của ô, khi làm cả tai và cổ. Da liền nhau giữa hai người đứng sát: điểm nào thuộc về người gần
    hơn (so theo cỡ mặt). Da còn chạy tiếp ra ngoài ô (cổ, vai): mờ dần tới mép ô. Thiếu hai bước này thì lộ một vệt thẳng trên da."""
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    W, near = face["W"] * k, np.full((h, w), 1e9, np.float32)
    for on, gap in zip(face["open"], (xx, yy, w - 1 - xx, h - 1 - yy)):
        if on:
            near = np.minimum(near, gap)

    def far(c, wide):
        return np.hypot(xx - c[0], yy - c[1]) / wide
    me, out = far((face["pts"][10] + face["pts"][152]) / 2 * k, W), _smooth(0, .18 * W, near)
    for c, wide in face["others"]:
        out = np.minimum(out, _smooth(0, .18 * W, near) * _smooth(-.1, .1, np.minimum(far(c * k, wide * k) - me, 1)))
    return out


def skin_mask(im, face, body=False):
    """Mặt nạ da 0..1 cỡ im (im = roi có thể đã thu nhỏ). body: thêm cổ, tai."""
    h, w = im.shape[:2]
    x0, y0, x1, y1 = face["roi"]
    k = w / (x1 - x0)
    W, pts = face["W"] * k, face["pts"] * k
    oval, holes = np.zeros((h, w), np.uint8), np.zeros((h, w), np.uint8)
    # mốc mặt dừng ở chân tóc thấp: kéo phần trán lên một chút, màu da sẽ tự cắt chỗ tóc
    poly = pts[OVAL].copy()
    c, up = pts[168], pts[10] - pts[152]
    top = ((poly - c) @ up) / max(float(up @ up), 1e-6)
    poly += np.clip(top, 0, 1)[:, None] * up * .16
    cv2.fillPoly(oval, [np.round(poly).astype(np.int32)], 1)
    for i, idx in enumerate(HOLES):
        cv2.fillPoly(holes, [cv2.convexHull(np.round(pts[idx]).astype(np.int32))], 1)
    d = max(1, int(round(.022 * W)))
    holes = cv2.dilate(holes, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * d + 1, 2 * d + 1)))
    ycc = cv2.cvtColor(np.clip(im, 0, 1).astype(np.float32), cv2.COLOR_RGB2YCrCb)
    ycc = cv2.GaussianBlur(ycc, (0, 0), max(.6, .012 * W))
    s = ycc[(oval > 0) & (holes == 0)]
    if len(s) < 60:
        return np.zeros((h, w), np.float32)
    s = s[s[:, 0] > np.quantile(s[:, 0], .3)]
    med = np.median(s, 0)
    dev = np.maximum(np.median(np.abs(s - med), 0) * 1.48, (.03, .012, .012))
    dc = np.sqrt((((ycc[..., 1:] - med[1:]) / dev[1:]) ** 2).sum(-1))
    like = 1 - _smooth(3.2, 5.5, dc)
    like *= _smooth(.38, .58, ycc[..., 0] / max(med[0], 1e-3))              # tóc, râu, lỗ mũi: tối hẳn so với da
    m = oval * like
    if body:
        strict = ((1 - _smooth(2.0, 3.2, dc)) * _smooth(.45, .6, ycc[..., 0] / max(med[0], 1e-3)) > .5) | (m > .5)
        n, lab = cv2.connectedComponents(cv2.morphologyEx(strict.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
        ids = np.bincount(lab[(oval > 0) & (lab > 0)], minlength=n) if n > 1 else np.zeros(1)
        if n > 1 and ids.max() > 0:
            m = np.maximum(m, (lab == int(ids.argmax())) * like)
        m = m * _share(w, h, face, k)
    m = m * (1 - holes)
    return np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), max(.6, .012 * W)) * (1 - holes), 0, 1)


def _roi(rgb, f):
    x0, y0, x1, y1 = f["roi"]
    return rgb[y0:y1, x0:x1]


def _shrink(im, W, side):
    k = min(1.0, side / W)
    return (cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im), k


# ------------------------------------------------------------------ Heal

def _spots(im, m, W, sens, size, keep):
    """Đốm trên da -> (nhãn, danh sách nhãn nhận). im cỡ làm việc, W bề ngang mặt theo cỡ đó."""
    lab = cv2.cvtColor(np.clip(im, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)
    L, a = lab[..., 0] / 100, lab[..., 1] / 100
    big = W * (.018 + .022 * size)
    fine = max(.5, W * .0035)
    core = (m > .6).astype(np.float32)
    dark = _mblur(L, core, big) - cv2.GaussianBlur(L, (0, 0), fine)
    red = cv2.GaussianBlur(a, (0, 0), fine) - _mblur(a, core, big)
    k = max(1, int(round(.016 * W)))
    inn = cv2.erode(core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))) > 0
    if inn.sum() < 100:
        return None, []
    sd = lambda v: 1.48 * np.median(np.abs(v[inn] - np.median(v[inn])))                       # noqa: E731
    q = 1.6 - 1.1 * sens
    score = np.maximum(dark / max(.030 * q, 3.4 * q * sd(dark)), red / max(.028 * q, 3.6 * q * sd(red)))
    n, lb, st, _c = cv2.connectedComponentsWithStats(((score > 1) & inn).astype(np.uint8), connectivity=8)
    good, lim = [], W * (.028 + .05 * size)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < max(3, (.005 * W) ** 2) or max(w, h) > lim:
            continue
        ys, xs = np.nonzero(lb[y:y + h, x:x + w] == i)
        if area > 6:                                                       # vệt dài: nếp nhăn, sợi tóc -> để nguyên
            ev = np.linalg.eigvalsh(np.cov(np.stack([ys, xs])) + np.eye(2) * .08)
            if ev[1] > 6.5 * ev[0]:
                continue
        s = np.s_[y:y + h, x:x + w]
        sel = lb[s] == i
        if keep and dark[s][sel].max() > .13 and dark[s][sel].mean() > 2.2 * max(red[s][sel].mean(), 0):
            continue                                                       # nốt ruồi: đậm, nâu đen, không đỏ
        good.append(i)
    return lb, good


def _heal_map(rgb, f, m, sens, size, keep):
    """-> [(y, x, delta)]: phần cộng vào roi để xoá từng đốm."""
    im = _roi(rgb, f)
    sm, k = _shrink(im, f["W"], 700)
    ms = cv2.resize(m, (sm.shape[1], sm.shape[0]), interpolation=cv2.INTER_LINEAR)
    W = f["W"]
    lb, good = _spots(sm, ms, W * k, sens, size, keep)
    if not good:
        return []
    H, Wd = im.shape[:2]
    hole = np.isin(lb, good).astype(np.uint8)
    g = max(1, int(round(.007 * W * k)))
    hole = cv2.dilate(hole, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1)))
    n, lb, st, _c = cv2.connectedComponentsWithStats(hole)
    big = cv2.resize(lb.astype(np.float32), (Wd, H), interpolation=cv2.INTER_NEAREST).astype(np.int32) if k < 1 else lb
    free = (cv2.resize(m, (Wd, H), interpolation=cv2.INTER_LINEAR) > .7) & (big == 0)
    out = []
    pad = max(4, int(.012 * W))
    sg = max(.8, .010 * W)
    for i in range(1, n):
        x, y, w, h = [int(round(v / k)) for v in st[i][:4]]
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(Wd, x + w + pad), min(H, y + h + pad)
        s = np.s_[y0:y1, x0:x1]
        hl = big[s] > 0
        if not hl.any() or hl.all():
            continue
        base = membrane(cv2.GaussianBlur(im[s], (0, 0), max(.6, .003 * W)), hl)
        r0, best = max(w, h) + pad, None
        for q in (1.0, 1.6, 2.3):                                          # vân da: ô sạch gần nhất, cùng độ sáng
            for j in range(12):
                dy, dx = int(round(np.sin(j * np.pi / 6) * r0 * q)), int(round(np.cos(j * np.pi / 6) * r0 * q))
                if y0 + dy < 0 or x0 + dx < 0 or y1 + dy > H or x1 + dx > Wd:
                    continue
                t = np.s_[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
                if free[t][hl].mean() < .97:
                    continue
                e = float(np.abs(im[t][~hl].mean(0) - im[s][~hl].mean(0)).sum()) + .02 * q
                if best is None or e < best[0]:
                    best = (e, t)
        if best is not None:
            p = im[best[1]]
            base = base + (p - cv2.GaussianBlur(p, (0, 0), sg))
        soft = np.clip(cv2.GaussianBlur(hl.astype(np.float32), (0, 0), max(.6, .003 * W)) * 1.5, 0, 1)[..., None]
        out.append((y0, x0, ((base - im[s]) * soft).astype(np.float32)))
    return out


# ------------------------------------------------------------------ Dodge & Burn, khối sáng tối

def _db_map(sm, m, W, size):
    """Bù sáng tối (L) và bù màu: dải tần giữa vân da và khối mặt."""
    L = _luma(sm)
    core = np.clip(m * 1.2, 0, 1)
    s1, s2 = max(.7, .009 * W), W * (.03 + .06 * size)
    band = _mblur(L, core, s1) - _mblur(L, core, s2)
    d = -band / (1 + np.abs(band) / .10) * m
    C = sm - L[..., None]
    c = -(_mblur(C, core, max(.8, .02 * W)) - _mblur(C, core, W * .22))
    return d.astype(np.float32), (c / (1 + np.abs(c) / .10) * m[..., None]).astype(np.float32)


def _vol_map(sm, m, W, pts):
    """Khối sáng tối: phần khối có sẵn trên mặt + gợi ý theo mốc mặt (gò má, sống mũi, trán, cằm / hõm má, cạnh hàm)."""
    L = _luma(sm)
    core = np.clip(m * 1.2, 0, 1)
    form = _mblur(L, core, .055 * W) - _mblur(L, core, .38 * W)
    form = form / (1 + np.abs(form) / .18)
    yy, xx = np.mgrid[:sm.shape[0], :sm.shape[1]].astype(np.float32)
    t = np.zeros(L.shape, np.float32)
    for sign, group in ((1, LIGHT), (-1, SHADE)):
        for i, r, a in group:
            x, y = pts[i]
            t += sign * a * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (r * W) ** 2))
    v = (.75 * form + .055 * np.clip(t, -1, 1)) * m
    return cv2.GaussianBlur(v, (0, 0), max(.8, .02 * W)).astype(np.float32)


def _g(edit, k, d):
    v = edit.get(k)
    return d if v is None else v


def _teeth(rgb, fp, i, f):
    """Răng của khuôn mặt thứ i (kết quả của teeth.look, toạ độ theo ô của mặt), None nếu không thấy."""
    return _memo((fp, i, "teeth"), lambda: (teeth.side(_roi(rgb, f), f["side"]) if "side" in f else teeth.look(_roi(rgb, f), f["pts"]),))[0]


def apply(rgb, edit):
    """rgb float 0..1 -> ảnh đã retouch (cùng cỡ). Không có mặt người / không bật gì: trả lại đúng rgb."""
    edit = edit or {}
    if not active(edit) or not faceai.available():
        return rgb
    fp = _finger(rgb)
    faces = _memo((fp, "faces"), lambda: find_faces(rgb))
    if not faces:
        return rgb
    body = bool(_g(edit, "rt_body", False))
    out = np.array(rgb, np.float32)
    heal, db = _g(edit, "rt_heal", 0) / 100, _g(edit, "rt_db", 0) / 100
    col, vol = _g(edit, "rt_color", 0) / 100, _g(edit, "rt_vol", 0) / 100
    white = _g(edit, "rt_teeth", 0) / 100
    on_skin = heal > 0 or db > 0 or col > 0 or vol > 0
    for i, f in enumerate(faces):
        dst = _roi(out, f)
        seen = white > 0 and _teeth(rgb, fp, i, f)
        if seen:
            teeth.whiten(dst, seen, white, _g(edit, "rt_teeth_light", 50) / 100)
        if not on_skin or "side" in f:
            continue
        W = f["W"]
        small, k = _memo((fp, i, "small"), lambda f=f, W=W: _shrink(_roi(rgb, f), W, 360))
        m = _memo((fp, i, "skin", body), lambda f=f: skin_mask(small, f, body))
        if heal > 0 and W >= 48:
            key = (_g(edit, "rt_heal_sens", 50) / 100, _g(edit, "rt_heal_size", 50) / 100, bool(_g(edit, "rt_mole", True)))
            for y, x, d in _memo((fp, i, "heal", body) + key, lambda f=f: _heal_map(rgb, f, m, *key)):
                dst[y:y + d.shape[0], x:x + d.shape[1]] += d * min(1.0, heal)
        dl, dc = 0, None
        if db > 0 or col > 0:
            size = _g(edit, "rt_db_size", 50) / 100
            a, c = _memo((fp, i, "db", body, size), lambda: _db_map(small, m, W * k, size))
            dl, dc = a * db * .9, c * col * .9 if col > 0 else None
        if vol > 0:
            v = _memo((fp, i, "vol", body), lambda f=f: _vol_map(small, m, W * k, f["pts"] * k))
            hi, sh = _g(edit, "rt_vol_hi", 50) / 50, _g(edit, "rt_vol_sh", 50) / 50
            dl = dl + vol * np.where(v > 0, v * hi, v * sh)
        if np.ndim(dl) == 0 and dc is None:
            continue
        sz = (dst.shape[1], dst.shape[0])
        if np.ndim(dl):
            up = cv2.resize(dl.astype(np.float32), sz, interpolation=cv2.INTER_LINEAR)
            L = np.maximum(_luma(dst), .04)
            dst *= np.clip(1 + up / L, .5, 1.8)[..., None]                 # nhân đều 3 kênh: giữ sắc da
        if dc is not None:
            dst += cv2.resize(dc, sz, interpolation=cv2.INTER_LINEAR)
    return np.clip(out, 0, 1)


def overlay(rgb, edit):
    """Cho tab Retouch: (vùng được chỉnh trên cả ảnh 0..1, số khuôn mặt, số đốm tìm thấy, số người thấy răng). Vùng được chỉnh là da, thêm răng khi
    đang làm trắng răng."""
    fp = _finger(rgb)
    faces = _memo((fp, "faces"), lambda: find_faces(rgb)) if faceai.available() else []
    M, n, smiles = np.zeros(rgb.shape[:2], np.float32), 0, 0
    body = bool(_g(edit, "rt_body", False))
    for i, f in enumerate(faces):
        r = _roi(M, f)
        if "side" not in f:
            small, _k = _memo((fp, i, "small"), lambda f=f: _shrink(_roi(rgb, f), f["W"], 360))
            m = _memo((fp, i, "skin", body), lambda f=f: skin_mask(small, f, body))
            np.maximum(r, cv2.resize(m, (r.shape[1], r.shape[0]), interpolation=cv2.INTER_LINEAR), out=r)
        seen = edit.get("rt_teeth") and _teeth(rgb, fp, i, f)
        if seen:
            x0, y0, x1, y1, white, _b = seen
            np.maximum(r[y0:y1, x0:x1], white, out=r[y0:y1, x0:x1])
            smiles += 1
        if edit.get("rt_heal") and "side" not in f and f["W"] >= 48:
            key = (_g(edit, "rt_heal_sens", 50) / 100, _g(edit, "rt_heal_size", 50) / 100, bool(_g(edit, "rt_mole", True)))
            n += len(_memo((fp, i, "heal", body) + key, lambda f=f: _heal_map(rgb, f, m, *key)))
    return M, sum("side" not in f for f in faces), n, smiles
