"""Nắn dáng (Develop → Masking → Nắn dáng): gọn mặt, thon eo, tay, chân... và nắn tay bằng cọ.

Cách làm: nhận dáng từng người một lần (measure), mỗi thanh là một trường dịch chuyển mượt trên lưới thưa, dựng quanh trục của phần
cơ thể đó (_basis), rồi chỉnh lại cho nền đứng yên và đường thẳng trong nền vẫn thẳng (_settle). Trường tỉ lệ thuận với
mức kéo, nên mỗi thanh chỉ tính một lần, kéo tiếp chỉ là nhân và cộng. Cọ nắn tay dịch thêm từng chấm trên lưới đó (_pushes).

Thiết lập trong edit: sh_face, sh_waist... (-100..100, cho mọi người trong ảnh), shape_who (mức riêng của từng người), shape_push
(các nét nắn tay). Copy / sync chỉ mang sh_*: ảnh nhận tự nhận dáng lại; hai mục kia gắn với vị trí nên ở lại ảnh của nó.

Đơn vị: mọi toạ độ và độ dịch tính theo cạnh dài của ảnh gốc, trước lens / transform, nên xem cỡ nào và xuất cỡ nào cũng như nhau.
Trường D(p) nói điểm ảnh p của ảnh ra lấy màu ở p + D(p) của ảnh vào."""
from __future__ import annotations

import io
import json
import threading
from collections import OrderedDict

import cv2
import numpy as np

from autoedit.ai import faceai, people, pose
from autoedit.engine import core, develop, photocache

SIDE = 1600                     # cạnh dài ảnh dùng để nhận dáng
VERSION, EXT = 1, ".npz"        # số đo cất trên đĩa (photocache); đổi cách đo thì tăng VERSION
GRID = 256                      # cạnh dài lưới của các thanh
FINE = 640                      # cạnh dài lưới của cọ nắn tay, mắt, mũi
TILE = 128                      # cạnh ô lưới riêng quanh một khuôn mặt nhỏ
STRAIGHT, ROUNDS = 150.0, 110   # giữ nền: đường thẳng của nền cứng tới đâu, số vòng lặp nhiều nhất
BAND = 256                      # nắn ảnh từng dải cao chừng này px
MOST = 8                        # số người nhiều nhất trong một ảnh, lớn trước
SMALL = .10                     # người thấp hơn chừng này cạnh dài thì bỏ qua

# khoá -> (tên, nhóm, độ dịch lớn nhất khi kéo hết: tỉ lệ co giãn). Kéo hết là mức còn tự nhiên với đa số người.
SLIDERS = {"face": ("Gọn mặt", "Khuôn mặt", .16), "jaw": ("Thon cằm", "Khuôn mặt", .20), "chin": ("Dài cằm", "Khuôn mặt", .14),
           "eyes": ("Mắt to", "Khuôn mặt", .18), "nose": ("Thon mũi", "Khuôn mặt", .22), "head": ("Đầu nhỏ", "Khuôn mặt", .12),
           "slim": ("Gọn cả người", "Cơ thể", .10), "waist": ("Thon eo", "Cơ thể", .18), "hips": ("Gọn hông", "Cơ thể", .14),
           "shoulders": ("Rộng vai", "Cơ thể", .12), "arms": ("Thon tay", "Cơ thể", .22), "legs": ("Thon chân", "Cơ thể", .18),
           "height": ("Dài chân", "Cơ thể", .10)}
FACE = tuple(k for k, v in SLIDERS.items() if v[1] == "Khuôn mặt")

P = pose
_ARMS = ((P.L_SHO, P.L_ELB), (P.L_ELB, P.L_WRI), (P.R_SHO, P.R_ELB), (P.R_ELB, P.R_WRI))
_LEGS = ((P.L_HIP, P.L_KNE), (P.L_KNE, P.L_ANK), (P.R_HIP, P.R_KNE), (P.R_KNE, P.R_ANK))
_SEEN = .5                      # độ thấy rõ tối thiểu của một khớp


# ------------------------------------------------------------------ nhận dáng
def measure(rgb):
    """rgb float cạnh dài SIDE -> {"size": (rộng, cao) theo cạnh dài, "people": [...], "map": uint8, 0 = nền, i + 1 = người thứ i}."""
    H, W = rgb.shape[:2]
    long = max(H, W)
    f = GRID / long
    gw, gh = max(2, round(W * f)), max(2, round(H * f))
    out, area = [], np.zeros((gh, gw), np.uint8)
    dets = sorted((d for d in people.detect(rgb) or [] if d[3] * H / long >= SMALL), key=lambda d: -d[2] * d[3])[:MOST]
    faces = faceai.detect(rgb) if dets else []
    for d in dets:
        got = pose.find(rgb, d[:4])
        if got is None:
            continue
        pts, logit, M, _conf = got
        full = cv2.warpAffine(logit, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=-9)
        body = (full > 0).astype(np.uint8)
        if body.sum() < 400:
            continue
        who = _person(body, pts, d[:4])
        face = _face_of(faces, pts, long)
        if face is not None:
            faces = [x for x in faces if x is not face]
            lm = faceai.landmarks(rgb, face)
            if lm is not None and lm[1] >= faceai.FLAG_MIN:
                who["face"] = (lm[0][:, :2] / long).round(5).tolist()
        out.append(who)
        small = cv2.resize(body.astype(np.float32), (gw, gh), interpolation=cv2.INTER_AREA) > .4
        area[small & (area == 0)] = len(out)
    order = sorted(range(len(out)), key=lambda i: middle(out[i])[0])          # đánh số người từ trái qua phải
    rank = np.zeros(len(out) + 1, np.uint8)
    rank[[i + 1 for i in order]] = range(1, len(out) + 1)
    return {"size": (W / long, H / long), "people": [out[i] for i in order], "map": rank[area], "lines": _lines(rgb, area)}


def _person(body, pts, box):
    """Số đo một người từ vùng cơ thể (h, w) và các khớp (px)."""
    long = max(body.shape)
    sho, hip = pts[[P.L_SHO, P.R_SHO], :2].mean(0), pts[[P.L_HIP, P.R_HIP], :2].mean(0)
    return {"box": [float(v) for v in box], "pts": (pts[:, :2] / long).tolist(), "seen": pts[:, 2].tolist(),
            "half": {f"{a}-{b}": _halfwidth(body, pts[a, :2], pts[b, :2]) / long for a, b in _ARMS + _LEGS},
            "torso": (_profile(body, sho, hip) / long).tolist()}


def _face_of(faces, pts, long):
    """Khuôn mặt nằm ở chỗ đầu của người này."""
    head = pts[[P.NOSE, P.L_EAR, P.R_EAR], :2].mean(0)
    best, reach = None, 1e9
    for f in faces:
        x, y, w, h = f["box"]
        d = np.hypot(*(np.array([x + w / 2, y + h / 2]) - head))
        if d < min(reach, .8 * max(w, h)):
            best, reach = f, d
    return best


def _scan(body, at, n, reach):
    """Từ điểm at đi theo hướng n tới khi ra khỏi cơ thể -> số px (nhiều nhất reach)."""
    k = np.arange(0, reach, 1.0)
    x, y = np.rint(at[0] + n[0] * k).astype(int), np.rint(at[1] + n[1] * k).astype(int)
    ok = (x >= 0) & (y >= 0) & (x < body.shape[1]) & (y < body.shape[0])
    inside = np.zeros(len(k), bool)
    inside[ok] = body[y[ok], x[ok]] > 0
    gone = np.flatnonzero(~inside)
    return float(k[gone[0]]) if len(gone) else float(reach)


def _across(a, b):
    v = b - a
    size = max(1e-6, float(np.hypot(*v)))
    v = v / size
    return v, np.array([-v[1], v[0]]), size


def _halfwidth(body, a, b):
    """Nửa bề ngang (px) của tay / chân quanh xương a-b: bên nào dính vào thân thì lấy bên kia."""
    _v, n, size = _across(a, b)
    w = [min(_scan(body, a + (b - a) * t, n, size), _scan(body, a + (b - a) * t, -n, size)) for t in np.linspace(.2, .8, 7)]
    return float(np.clip(np.median(w), .09 * size, .30 * size))


T_AT = np.linspace(-.15, 1.25, 9)         # các mốc dọc thân: 0 = vai, 1 = hông


def _profile(body, sho, hip):
    """Nửa bề ngang thân (px) ở các mốc T_AT, hai bên trục -> 2 x 9."""
    _v, n, size = _across(sho, hip)
    w = np.array([[_scan(body, sho + (hip - sho) * t, s * n, size) for t in T_AT] for s in (1, -1)])
    return np.clip(w, .22 * size, .52 * size)


def _lines(rgb, area):
    """Các đoạn thẳng dài trong nền (mép tường, cột, vạch sân...) -> [[x0, y0, x1, y1]] theo cạnh dài."""
    long = max(rgb.shape[:2])
    f = 900 / long
    g = cv2.cvtColor(np.clip(cv2.resize(rgb, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), 0, 1).astype(np.float32), cv2.COLOR_RGB2GRAY)
    got = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect((np.sqrt(g) * 255).astype(np.uint8))[0]
    if got is None:
        return []
    seg = got.reshape(-1, 4) / 900
    size = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    seg = seg[np.argsort(-size)][:min(400, int((size > .02).sum()))]
    mid = np.clip(((seg[:, :2] + seg[:, 2:]) / 2 * GRID).astype(int), 0, np.array(area.shape[::-1]) - 1)
    joined = _join(seg[area[mid[:, 1], mid[:, 0]] == 0])
    return sorted((s for s in joined if np.hypot(s[2] - s[0], s[3] - s[1]) > .06), key=lambda s: -np.hypot(s[2] - s[0], s[3] - s[1]))[:80]


def _join(seg):
    """Nối các đoạn cùng nằm trên một đường (LSD cắt đường dài ở mỗi chỗ giao nhau, chỗ bị người che)."""
    out = []
    for s in seg:                                              # dài trước
        for o in out:
            a, b = np.array(o[:2]), np.array(o[2:])
            v, n, size = _across(a, b)
            p = [(s[:2] - a) @ v, (s[2:] - a) @ v]
            off = max(abs((s[:2] - a) @ n), abs((s[2:] - a) @ n))
            if off < .0035 and min(p) < size + .15 and max(p) > -.15:
                lo, hi = min(0, *p), max(size, *p)
                o[:] = [*(a + v * lo), *(a + v * hi)]
                break
        else:
            out.append([float(x) for x in s])
    return [[round(float(x), 5) for x in o] for o in out]


# ------------------------------------------------------------------ trường dịch chuyển của từng thanh
def _ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _bump(t, at, wide):
    return np.exp(-((t - at) / wide) ** 2)


def _fade(s, reach):
    """1 trong cơ thể (s <= 1), giảm mượt về 0 ở s = reach."""
    return 1 - _ease((s - 1) / (reach - 1))


def _taper(X, Y, a, b, half, along, reach=2.6):
    """Bóp ngang quanh trục a-b: trường 1 đơn vị co giãn. half(t, bên) và along(t): bề ngang, độ mạnh dọc trục. -> (trường, trọng số)."""
    v, n, size = _across(a, b)
    dx, dy = X - a[0], Y - a[1]
    t, d = (dx * v[0] + dy * v[1]) / size, dx * n[0] + dy * n[1]
    w = along(t) * _fade(np.abs(d) / half(t, d), reach)
    return np.stack([w * d * n[0], w * d * n[1]], -1), w


def _limbs(X, Y, who, bones):
    """Các đoạn tay hoặc chân: chỗ hai đoạn gặp nhau thì chia phần, không cộng dồn."""
    pts, total, weight = np.array(who["pts"]), 0.0, 1e-6
    for a, b in bones:
        if min(who["seen"][a], who["seen"][b]) < _SEEN:
            continue
        half = who["half"][f"{a}-{b}"]
        u, w = _taper(X, Y, pts[a], pts[b], lambda t, d, h=half: h, lambda t: _ease((t + .12) / .3) * _ease((1.12 - t) / .3))
        total, weight = total + u, weight + w
    return total / np.maximum(1, weight)[..., None] if np.ndim(total) else None


def _torso(X, Y, who, along):
    pts = np.array(who["pts"])
    sho, hip = pts[[P.L_SHO, P.R_SHO]].mean(0), pts[[P.L_HIP, P.R_HIP]].mean(0)
    left, right = np.array(who["torso"])
    return _taper(X, Y, sho, hip, lambda t, d: np.where(d > 0, np.interp(t, T_AT, left), np.interp(t, T_AT, right)), along)[0]


def _swell(X, Y, center, radius, about=None, reach=1.9):
    """Phóng / thu quanh một điểm (about: điểm đứng yên)."""
    f = _fade(np.hypot(X - center[0], Y - center[1]) / radius, reach)
    c = center if about is None else about
    return np.stack([f * (X - c[0]), f * (Y - c[1])], -1)


def _basis(key, who, X, Y, size, alone=False):
    """Trường của một thanh cho một người, ở mức kéo hết. None: ảnh không thấy phần cơ thể đó."""
    k, pts, seen = SLIDERS[key][2], np.array(who["pts"]), who["seen"]
    if key in FACE:
        lm = np.array(who["face"]) if who.get("face") else None
        if key == "head":
            if lm is not None:
                chin, top = lm[152], lm[10]
                r = .72 * np.hypot(*(top - chin))
                return k * _swell(X, Y, (chin + top) / 2 + (top - chin) * .12, r, about=chin + (chin - top) * .12)
            ears = pts[[P.L_EAR, P.R_EAR]].mean(0)
            neck = pts[[P.L_SHO, P.R_SHO]].mean(0)
            r = .75 * np.hypot(*(ears - neck))
            return k * _swell(X, Y, ears + (ears - neck) * .15, r, about=neck + (ears - neck) * .35)
        return None if lm is None else k * _face(key, lm, X, Y)
    if key == "waist":
        return k * _torso(X, Y, who, lambda t: _bump(t, .66, .26))
    if key == "hips":
        return k * _torso(X, Y, who, lambda t: _bump(t, 1.06, .2))
    if key == "shoulders":
        return -k * _torso(X, Y, who, lambda t: _bump(t, .02, .16))
    if key in ("arms", "legs"):
        u = _limbs(X, Y, who, _ARMS if key == "arms" else _LEGS)
        return None if u is None else k * u
    if key == "slim":
        u = _torso(X, Y, who, lambda t: _ease((t + .1) / .3) * _ease((1.35 - t) / .3))
        for bones in (_ARMS, _LEGS):
            more = _limbs(X, Y, who, bones)
            u = u if more is None else np.where(np.hypot(*np.moveaxis(more, -1, 0)) > np.hypot(*np.moveaxis(u, -1, 0)), more.transpose(2, 0, 1), u.transpose(2, 0, 1)).transpose(1, 2, 0)
        return k * u
    return _legs_longer(k, pts, seen, who, X, Y, size, alone) if key == "height" else None


def _face(key, lm, X, Y):
    brow, chin = lm[168], lm[152]
    if key == "eyes":
        u = 0
        for iris, a, b in ((468, 33, 133), (473, 263, 362)):
            u = u - _swell(X, Y, lm[iris], .62 * np.hypot(*(lm[a] - lm[b])), reach=1.8)
        return u
    if key == "nose":
        axis = lm[6], lm[2]
        half = max(1e-6, .5 * np.hypot(*(lm[98] - lm[327])))
        return _taper(X, Y, *axis, lambda t, d: half, lambda t: _ease((t - .15) / .6) * _ease((1.45 - t) / .35), 1.9)[0]
    v, n, size = _across(brow, chin)
    if key == "chin":                                        # kéo cằm dọc theo mặt, từ miệng trở xuống
        t, d = ((X - brow[0]) * v[0] + (Y - brow[1]) * v[1]) / size, (X - brow[0]) * n[0] + (Y - brow[1]) * n[1]
        w = _ease((t - .62) / .38) * _ease((1.5 - t) / .45) * _fade(np.abs(d) / (.42 * size), 2.2)
        return -np.stack([w * v[0], w * v[1]], -1) * .5 * size
    rim = lm[[234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454]] - brow
    t, d = rim @ v / size, rim @ n                            # viền mặt: từ tai này qua cằm tới tai kia
    sides = [np.array(sorted(zip(t[d * s > 0], np.abs(d[d * s > 0])))) for s in (1, -1)]
    half = lambda tt, dd: np.maximum(.22 * size, np.where(dd > 0, np.interp(tt, *sides[0].T), np.interp(tt, *sides[1].T)))
    along = (lambda tt: _ease((tt + .1) / .5) * _ease((1.5 - tt) / .5)) if key == "face" else (lambda tt: _bump(tt, .92, .3))
    return _taper(X, Y, brow, chin, half, along, 2.0)[0]


def _legs_longer(k, pts, seen, who, X, Y, size, alone):
    """Kéo dài phần từ hông xuống cổ chân. Bên nào của ảnh còn nhiều chỗ hơn (dưới chân hay trên đầu) thì dời về bên đó."""
    if min(max(seen[P.L_ANK], seen[P.R_ANK]), max(seen[P.L_HIP], seen[P.R_HIP])) < _SEEN:
        return None
    hip = pts[[P.L_HIP, P.R_HIP]].mean(0)
    foot = pts[[i for i in (P.L_ANK, P.R_ANK) if seen[i] >= _SEEN]].mean(0)
    v, n, leg = _across(hip, foot)
    if v[1] < .6 or leg < .05:                                # đang nằm, nhào lộn
        return None
    x, y, w, h = np.array(who["box"]) * [*size, *size]
    t, d = (X - hip[0]) * v[0] + (Y - hip[1]) * v[1], np.abs((X - (x + w / 2)) * n[0] + (Y - hip[1]) * n[1])
    shift = k * leg
    below, above = size[1] - (y + h), y
    end = .12 * leg                                            # bàn chân: dời theo cổ chân, không kéo dãn
    if below >= above or below > 4 * shift:
        room = max(below, 1e-3)
        s = np.clip(t / leg, 0, 1) * (1 - _ease((t - leg - end) / max(room, 3 * shift)))
        s = -s
    else:
        top = -(hip[1] - y)                                    # đỉnh đầu, tính từ hông
        s = (1 - np.clip(t / leg, 0, 1)) * (1 - _ease((top - t) / max(above, 3 * shift)))
    if not alone:                                              # có người khác trong ảnh: chỉ kéo quanh người này
        s = s * _fade(d / max(.55 * w, .12 * leg), 2.4)
    s = s * shift
    return np.stack([s * v[0], s * v[1]], -1)


# ------------------------------------------------------------------ giữ nền
def _settle(want, still, L, straight=STRAIGHT, rounds=ROUNDS):
    """Chỉnh trường want (lưới): chỗ still (cơ thể) giữ nguyên, nền trôi mượt theo và các đường thẳng của nền (L) không cong.
    Bình phương tối thiểu, giải bằng gradient liên hợp. Tuyến tính theo want."""
    want = want.astype(np.float32)
    if not np.abs(want).max():
        return want
    hold = np.where(still, 6.0, .02).astype(np.float32)[..., None]

    def A(x):
        y = hold * x
        dx, dy = x[:, 1:] - x[:, :-1], x[1:] - x[:-1]
        y[:, 1:] += dx
        y[:, :-1] -= dx
        y[1:] += dy
        y[:-1] -= dy
        if L.n:
            y += straight * L.back(L.bend(x))
        return y
    x = want.copy()
    r = hold * want - A(x)
    p, rr = r.copy(), float((r * r).sum())
    stop = 1e-5 * max(rr, 1e-20)
    for _ in range(rounds):
        q = A(p)
        a = rr / max(float((p * q).sum()), 1e-20)
        x += a * p
        r -= a * q
        new = float((r * r).sum())
        if new < stop:
            break
        p = r + new / rr * p
        rr = new
    return cv2.GaussianBlur(x, (0, 0), 1.0)


class _Lines:
    """Độ cong của các đoạn thẳng nền theo trường dịch: hiệu bậc hai của phần dịch vuông góc với đoạn, tại các điểm rải đều.
    lines: toạ độ theo ô lưới. body: các ô có người."""
    def __init__(self, lines, body):
        h, w = body.shape
        idx, wei, nor = [], [], []
        for x0, y0, x1, y1 in np.asarray(lines, np.float64).reshape(-1, 4):
            m = max(3, int(np.hypot(x1 - x0, y1 - y0) / 2) + 1)
            x, y = np.linspace(x0, x1, m), np.linspace(y0, y1, m)
            ok = (x >= 0) & (y >= 0) & (x < w - 1.001) & (y < h - 1.001)
            if ok.sum() < 3:
                continue
            x, y = x[ok], y[ok]
            ix, iy = x.astype(int), y.astype(int)
            if body[iy, ix].any():                             # đoạn chạy qua sau lưng người: phần bị che không cần thẳng
                keep = ~body[iy, ix]
                x, y, ix, iy = x[keep], y[keep], ix[keep], iy[keep]
                if len(x) < 3:
                    continue
            fx, fy = x - ix, y - iy
            i = np.stack([iy * w + ix, iy * w + ix + 1, (iy + 1) * w + ix, (iy + 1) * w + ix + 1], -1)
            b = np.stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy], -1)
            v = np.array([x1 - x0, y1 - y0]) / max(1e-6, np.hypot(x1 - x0, y1 - y0))
            # mỗi hàng: điểm giữa trừ trung bình hai đầu đoạn, theo vị trí -> 0 khi đoạn vẫn thẳng (dời, xoay, co đều được)
            s = np.linspace(0, 1, len(x))[1:-1, None]
            idx.append(np.concatenate([i[1:-1], np.repeat(i[:1], len(s), 0), np.repeat(i[-1:], len(s), 0)], 1))
            wei.append(np.concatenate([b[1:-1], -b[:1] * (1 - s), -b[-1:] * s], 1))
            nor.append(np.repeat([[-v[1], v[0]]], len(s), 0))
        self.n, self.shape = len(idx), (h, w)
        if self.n:
            self.i, self.w, self.v = np.concatenate(idx), np.concatenate(wei).astype(np.float32), np.concatenate(nor).astype(np.float32)

    def bend(self, x):
        got = (x.reshape(-1, 2)[self.i] * self.w[..., None]).sum(1)
        return (got * self.v).sum(-1)

    def back(self, e):
        out, size = [], self.shape[0] * self.shape[1]
        for c in range(2):
            out.append(np.bincount(self.i.ravel(), (self.w * (e * self.v[:, c])[:, None]).ravel(), size))
        return np.stack(out, -1).reshape(*self.shape, 2).astype(np.float32)


# ------------------------------------------------------------------ ghép các thanh và cọ
_bases: OrderedDict = OrderedDict()             # (id bản đo, thanh, những người dùng chung mức) -> (bản đo, trường)
_lock = threading.Lock()


def _grid(size, side):
    """Toạ độ tâm các ô của lưới cạnh dài `side`."""
    w, h = max(2, round(size[0] * side)), max(2, round(size[1] * side))
    return np.meshgrid((np.arange(w, dtype=np.float32) + .5) / w * size[0], (np.arange(h, dtype=np.float32) + .5) / h * size[1])


def _small_face(rec, key, i):
    """Thanh gọn mặt / cằm của một khuôn mặt nhỏ: lưới GRID quá thưa, nên giữ nền trên ô lưới riêng quanh mặt. -> trường ở lưới FINE."""
    who = rec["people"][i]
    if not who.get("face"):
        return 0
    top, chin = np.array(who["face"])[[10, 152]]
    cell = 3.2 * np.hypot(*(top - chin)) / TILE
    corner = (top + chin) / 2 - cell * TILE / 2
    at = (np.arange(TILE, dtype=np.float32) + .5) * cell
    X, Y = np.meshgrid(corner[0] + at, corner[1] + at)

    def to(scale):                                             # ô của lưới riêng -> ô của lưới cả ảnh, cạnh dài `scale`
        return np.c_[np.eye(2) * cell * scale, (corner + cell / 2) * scale - .5]
    area = cv2.warpAffine(rec["map"], to(GRID), (TILE, TILE), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
    want = np.where(((area == 0) | (area == i + 1))[..., None], _basis(key, who, X, Y, rec["size"]), 0)
    lines = (np.reshape(rec["lines"], (-1, 2)) - corner) / cell - .5
    still = area > 0
    still[[0, -1]] = still[:, [0, -1]] = True                  # mép ô đứng yên: ghép vào ảnh không lộ
    u = _settle(want, still, _Lines(lines, area > 0))
    w, h = max(2, round(rec["size"][0] * FINE)), max(2, round(rec["size"][1] * FINE))
    return cv2.warpAffine(u, to(FINE), (w, h), flags=cv2.INTER_LINEAR)


def _is_fine(rec, key, who):
    """Mắt, mũi và mặt nhỏ cần lưới mịn; còn lại dùng lưới thưa."""
    if key in ("eyes", "nose"):
        return True
    if key not in FACE or key == "head":
        return False
    faces = [np.array(rec["people"][i]["face"]) for i in who if rec["people"][i].get("face")]
    return min((np.hypot(*(f[152] - f[10])) for f in faces), default=0) < .12


def _field(rec, key, who):
    """Trường của một thanh cho nhóm người who (chỉ số), ở mức kéo hết."""
    k = id(rec), key, who
    with _lock:
        got = _bases.get(k)
        if got is not None:
            _bases.move_to_end(k)
            return got[1]
    fine = _is_fine(rec, key, who)
    X, Y = _grid(rec["size"], FINE if fine else GRID)
    area, u = rec["map"], np.zeros((*X.shape, 2), np.float32)
    for i in who:
        if fine and key not in ("eyes", "nose"):
            u += _small_face(rec, key, i)
            continue
        more = _basis(key, rec["people"][i], X, Y, rec["size"], len(rec["people"]) == 1)
        if more is not None:
            u += more if fine else np.where(((area == 0) | (area == i + 1))[..., None], more, 0)
    if not fine:
        if "bent" not in rec:
            rec["bent"] = _Lines(np.array(rec["lines"]) * GRID - .5, area > 0)
        u = _settle(u, area > 0, rec["bent"])
    with _lock:
        _bases[k] = rec, u
        while len(_bases) > 60:
            _bases.popitem(last=False)
    return u


def nearest(rec, at):
    """Người gần điểm at nhất (chỉ số), None nếu điểm đó xa mọi người."""
    best, reach = None, 1e9
    for i, who in enumerate(rec["people"]):
        x, y, w, h = np.array(who["box"]) * [*rec["size"], *rec["size"]]
        d = np.hypot(*(np.array(at) - middle(who)))
        if d < reach and d < .6 * max(w, h):
            best, reach = i, d
    return best


def middle(who):
    """Điểm nhận ra một người khi mở lại ảnh: giữa hai vai."""
    return np.array(who["pts"])[[P.L_SHO, P.R_SHO]].mean(0)


def values(rec, edit):
    """Mức các thanh của từng người: mức chung, người nào chỉnh riêng thì lấy mức riêng. -> [{"face": 40, ...}]."""
    out = [{k: develop.get(edit, "sh_" + k) for k in SLIDERS} for _ in rec["people"]]
    for own in develop.get(edit, "shape_who") or []:
        i = nearest(rec, own["at"])
        if i is not None:
            out[i].update({k[3:]: v for k, v in own.items() if k[3:] in SLIDERS})
    return out


def _up(u, shape):
    return cv2.resize(u, shape[::-1], interpolation=cv2.INTER_CUBIC) if u.shape[:2] != shape else u


def _then(first, u, X, Y, size):
    """Ghép hai trường: ảnh đã dịch theo u, dịch tiếp theo first. D(p) = first(p) + u(p + first(p))."""
    h, w = u.shape[:2]
    mx, my = (X + first[..., 0]) / size[0] * w - .5, (Y + first[..., 1]) / size[1] * h - .5
    return first + cv2.remap(u, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _tightest(u, size):
    """Chỗ bị ép chặt nhất: tỉ lệ diện tích nhỏ nhất. <= 0 là ảnh gập lên nhau."""
    sx, sy = u.shape[1] / size[0], u.shape[0] / size[1]
    ax, ay = np.diff(u, axis=1)[:-1] * sx, np.diff(u, axis=0)[:, :-1] * sy
    return float(((1 + ax[..., 0]) * (1 + ay[..., 1]) - ax[..., 1] * ay[..., 0]).min())


def field(rec, edit):
    """Trường dịch chuyển chung của mọi thanh và cọ (lưới FINE), None nếu không có gì để nắn. rec chỉ có "size": chỉ tính cọ."""
    size = rec["size"]
    X, Y = _grid(size, FINE)
    sums = {True: 0, False: 0}                                # True: lưới mịn
    groups = {}
    for i, vals in enumerate(values(rec, edit) if rec.get("people") else ()):
        for k, v in vals.items():
            if v:
                groups.setdefault((k, v), []).append(i)
    for (k, v), who in groups.items():
        fine = _is_fine(rec, k, tuple(who))
        sums[fine] = sums[fine] + v / 100 * _field(rec, k, tuple(who))
    D = None
    if np.ndim(sums[False]):
        D = sums[False]
        while _tightest(D, size) < .3:                        # nhiều thanh cộng lại quá tay: bớt đều cho ảnh không gập
            D = D * .85
        D = _up(D, X.shape)
    if np.ndim(sums[True]):
        D = sums[True] if D is None else _then(D, sums[True], X, Y, size)
    push = _pushes(develop.get(edit, "shape_push"), size, X, Y)
    if push is not None:
        D = push if D is None else _then(push, D, X, Y, size)
    return D


# ------------------------------------------------------------------ cọ nắn tay
_strokes = [None, None]                         # (dấu nhận biết các nét, trường) của lần trước: thêm nét thì tính tiếp từ đó


def _pushes(strokes, size, X, Y):
    """strokes: [{"mode": push | shrink | grow | restore, "r": bán kính, "k": độ mạnh 0-100, "pts": [[x, y], ...]}], đơn vị cạnh dài."""
    if not strokes:
        return None
    marks = [json.dumps([size, s["mode"], s["r"], s["k"], s["pts"]]) for s in strokes]
    old, D = _strokes
    n = len(old or ())
    if D is not None and n <= len(marks) and list(old) == marks[:n] and D.shape[:2] == X.shape:
        D = D.copy()
    else:
        n, D = 0, np.zeros((*X.shape, 2), np.float32)
    for i in range(n, len(marks)):
        if i == len(marks) - 1:                               # nét cuối có thể đang kéo dở: chỉ nhớ các nét trước nó
            _strokes[:] = marks[:i], D.copy()
        _stroke(D, strokes[i], X, Y, size)
    return D


def _stroke(D, s, X, Y, size):
    r, k, mode = max(s["r"], 2 / FINE), s["k"] / 100, s["mode"]
    pts = np.array(s["pts"], np.float64).reshape(-1, 2)
    gone = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    at = np.append(np.arange(0, gone[-1], r * .25), gone[-1]) if gone[-1] else gone[:1]        # rải đều dọc nét: tay nhanh hay chậm ra như nhau
    path = np.stack([np.interp(at, gone, pts[:, c]) for c in (0, 1)], -1)
    if mode == "push":
        for a, b in zip(path, path[1:]):
            _dab(D, b, r, X, Y, size, move=(b - a) * k)
    else:
        for c in path if len(path) > 1 else np.repeat(path, 3, 0):         # nhấp một cái cũng thấy tác dụng
            _dab(D, c, r, X, Y, size, **({"keep": 1 - .35 * k} if mode == "restore" else {"zoom": (.10 if mode == "shrink" else -.10) * k}))


def _dab(D, c, r, X, Y, size, move=None, zoom=0.0, keep=None):
    """Một chấm cọ tâm c, bán kính r. move: kéo ảnh theo hướng này; zoom: thu (+) / phồng (-); keep: giữ lại bao nhiêu phần đã nắn.
    Mỗi chấm dịch ít hơn hẳn bán kính và tắt mượt ở mép nên ảnh không gập, chia nét thành mấy chấm cũng ra như nhau."""
    h, w = X.shape
    x0, x1 = (np.array([c[0] - r, c[0] + r]) / size[0] * w).astype(int) + [-1, 2]
    y0, y1 = (np.array([c[1] - r, c[1] + r]) / size[1] * h).astype(int) + [-1, 2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if x0 >= x1 or y0 >= y1:
        return
    at = slice(y0, y1), slice(x0, x1)
    dx, dy = X[at] - c[0], Y[at] - c[1]
    left = np.maximum(0, r * r - dx * dx - dy * dy)
    if keep is not None:
        D[at] *= (1 - (1 - keep) * _ease(left / (r * r)))[..., None]
        return
    if move is not None:
        f = (left / (r * r)) ** 2
        ux, uy = -f * move[0], -f * move[1]
    else:
        f = zoom * _ease(left / (r * r))
        ux, uy = f * dx, f * dy
    m = 3 + int(np.ceil(max(np.abs(ux).max() / size[0] * w, np.abs(uy).max() / size[1] * h)))
    a, b = max(0, y0 - m), max(0, x0 - m)
    old = D[a:y1 + m, b:x1 + m].copy()
    mx, my = (X[at] + ux) / size[0] * w - .5 - b, (Y[at] + uy) / size[1] * h - .5 - a
    D[at] = np.stack([ux, uy], -1) + cv2.remap(old, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# ------------------------------------------------------------------ áp lên ảnh
def warp(img, D):
    """Dịch ảnh (h, w, 3) hoặc vùng chọn (h, w) theo trường D. Chỉ tính vùng có thay đổi, từng dải một cho đỡ RAM."""
    h, w = img.shape[:2]
    how = cv2.INTER_CUBIC if img.ndim == 3 else cv2.INTER_LINEAR              # vùng chọn: không vọt quá 0..1
    long = max(h, w)
    near = (np.abs(D[..., 0]) > .05 / long) | (np.abs(D[..., 1]) > .05 / long)
    if not near.any():
        return img
    gh, gw = near.shape
    ys, xs = np.flatnonzero(near.any(1)), np.flatnonzero(near.any(0))
    y0, y1 = max(0, int((ys[0] - 1) * h / gh)), min(h, int((ys[-1] + 2) * h / gh) + 1)
    x0, x1 = max(0, int((xs[0] - 1) * w / gw)), min(w, int((xs[-1] + 2) * w / gw) + 1)
    out = img.copy()
    M = np.float64([[gw / w, 0, (x0 + .5) * gw / w - .5], [0, gh / h, 0]])
    X = np.arange(x0, x1, dtype=np.float32)[None]
    grow = cv2.INTER_CUBIC if w > 2 * gw else cv2.INTER_LINEAR                 # phóng trường lên nhiều lần thì cần mượt hơn
    for a in range(y0, y1, BAND):
        b = min(y1, a + BAND)
        if not near[max(0, int(a * gh / h) - 2):int(b * gh / h) + 3].any():
            continue
        M[1, 2] = (a + .5) * gh / h - .5
        d = cv2.warpAffine(D, M, (x1 - x0, b - a), flags=grow | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        mx, my = d[..., 0] * long + X, d[..., 1] * long + np.arange(a, b, dtype=np.float32)[:, None]
        t, e = max(0, int(my.min()) - 3), min(h, int(my.max()) + 4)
        t = min(t, h - 1)
        got = cv2.remap(img[t:max(e, t + 1)], mx, my - t, how, borderMode=cv2.BORDER_REPLICATE)
        out[a:b, x0:x1] = np.maximum(got, 0)
    return out


# ------------------------------------------------------------------ dùng khi dựng ảnh
_known: OrderedDict = OrderedDict()             # (đường dẫn, mã nội dung) -> số đo
_made: OrderedDict = OrderedDict()              # (id số đo, cỡ, thiết lập nắn) -> (số đo, trường)
_running = threading.Lock()


def _keep(store, key, value, most):
    with _lock:
        store[key] = value
        store.move_to_end(key)
        while len(store) > most:
            store.popitem(last=False)
    return value


def part(edit):
    """Phần thiết lập của Nắn dáng, None nếu ảnh không nắn gì."""
    got = {k: v for k, v in (edit or {}).items() if k.startswith(("sh_", "shape_")) and v}
    return got or None


def needs_ai(edit):
    """Có thanh nào cần nhận dáng người không (cọ nắn tay thì không cần)."""
    return any(k != "shape_push" for k in part(develop.effective(edit)) or ())


def find(path):
    """Số đo đã có của ảnh, None nếu chưa nhận dáng."""
    try:
        key = path, photocache.tag(path, VERSION)
    except OSError:
        return None
    got = _known.get(key)
    if got is None:
        file = photocache.find(path, VERSION, EXT)
        if file:
            try:
                with np.load(file, allow_pickle=False) as z:
                    got = json.loads(bytes(z["data"]).decode())
                    got["map"] = z["map"]
                _keep(_known, key, got, 12)
            except (OSError, ValueError, KeyError):              # file cất bị hỏng: đo lại
                return None
    return got


def make(path):
    """Nhận dáng và cất lại. -> số đo."""
    with _running:
        got = find(path)
        if got is not None:
            return got
        rec = measure(core.load_rgb(path, SIDE, develop=True))
        text = json.dumps({k: rec[k] for k in ("size", "people", "lines")}).encode()

        def write(tmp):
            buf = io.BytesIO()
            np.savez_compressed(buf, data=np.frombuffer(text, np.uint8), map=rec["map"])
            with open(tmp, "wb") as f:
                f.write(buf.getvalue())
        photocache.save(path, VERSION, EXT, write)
        return _keep(_known, (path, photocache.tag(path, VERSION)), rec, 12)


def stamp(path, edit):
    """Dấu nhận biết số đo mà edit cần: đổi khi ảnh vừa được nhận dáng xong."""
    return id(find(path)) if needs_ai(edit) else 0


def field_of(path, edit, size, compute=True):
    """Trường nắn của ảnh theo edit, None nếu không nắn. size: (rộng, cao) theo cạnh dài.
    compute: chưa nhận dáng thì chạy ngay (xuất file); False: tạm dựng chưa có các thanh, giao diện tự xếp hàng (MaskService)."""
    edit = part(develop.effective(edit))
    if edit is None:
        return None
    rec = None
    if needs_ai(edit):
        rec = find(path) or (make(path) if compute else None)
    rec = rec or {"size": tuple(size)}
    key = id(rec) if "map" in rec else 0, rec["size"][0], rec["size"][1], json.dumps(edit, sort_keys=True)
    with _lock:
        got = _made.get(key)
    return got[1] if got is not None else _keep(_made, key, (rec, field(rec, edit)), 3)[1]
