"""Đồng bộ màu và độ sáng giữa các ảnh chụp cùng một sự kiện nhưng khác góc máy.

Copy thiết lập từ ảnh này sang ảnh kia là chưa đủ: góc máy khác thì đèn khác, nền khác, cùng một chiếc áo ra hai màu. So màu
trung bình của hai ảnh cũng sai, vì một ảnh toàn cỏ, ảnh kia toàn khán đài. Ở đây so THEO CHẤT LIỆU:

    1. sample   mỗi ảnh lấy điểm màu trên người (áo, da, giày) và ở phần cảnh sáng (cỏ, tường, biển quảng cáo);
    2. align    chia điểm của mọi ảnh thành các nhóm màu chung ("áo vàng", "cỏ"...), rồi tìm cho từng ảnh mức bù đỏ, lam và
                độ sáng để mỗi nhóm trùng nhau ở tất cả các ảnh. Nhóm nào vốn đã dao động thì bớt tin, ảnh lạ bị kéo về 0;
    3. sliders  đổi mức bù thành Temp, Tint, Exposure: người dùng thấy và sửa được.

Ảnh mẫu luôn giữ nguyên. Đo trên ảnh đã qua phần tự động nhưng chưa qua Develop (xem pipeline.base_auto)."""
from typing import NamedTuple

import cv2
import numpy as np

from autoedit.engine import core, develop
from autoedit.engine.flickermap import LUM

SIDE = 360                          # đo trên ảnh nhỏ cỡ này
MOST = 8                            # số người lớn nhất được lấy mẫu
# Từ thô đến kỹ: (số nhóm chất liệu, số vòng, điểm cách tâm nhóm quá mức này (toạ độ màu r, b) thì không thuộc nhóm).
# Bước đầu ít nhóm, để áo vàng của hai ảnh lệch màu nhau vẫn rơi vào cùng một nhóm.
STAGES = (5, 3, .16), (8, 3, .11), (12, 5, .075)
KEEP = 0.9                          # chỉ giữ các màu phổ biến nhất, đủ ngần này số điểm (bỏ màu lẻ cho nhẹ)
SKIN = 1.0, .2, .05                 # độ tin của da mặt: đỏ, lam (da ít lam, nhiễu), sáng (tuỳ hướng đèn)
BRIGHT = 1.5                        # độ tin của mức sáng phần sáng trong khung (vạch sân, lưới, áo): ổn định nhất giữa các góc
CAST = 0.3                          # độ tin của ám màu chung của khung
START_CAST = .85                    # khởi đầu theo ám màu chung: phần được tin
START = .85, .75                     # khởi đầu theo da mặt: phần được tin của đỏ, lam
DIM, SURE = .03, 2.0                 # mặt tối hơn mức này (tuyến tính) thì màu không tin được; bao nhiêu mặt thì tin một nửa
CROWD, RUNS = 3000, 5               # số điểm dùng để chia nhóm, số lượt giải
LEAST = 0.02                        # nhóm chiếm dưới 2% điểm của ảnh: bỏ qua
PULL, PULL_EV = .25, .4             # lực kéo về "không đổi" của màu, của độ sáng (nhóm ít ảnh thì kéo mạnh hơn, xem _fit)
MAX_COLOR, MAX_EV = 0.8, 1.3        # trần của mức bù (EV)

_LIN = core.srgb_to_linear(np.arange(256, dtype=np.float32) / 255).astype(np.float32)


class Sample(NamedTuple):
    """Những gì cần nhớ của một ảnh để so với ảnh khác."""
    lin: np.ndarray             # (n, 3) các màu có trong ảnh, tuyến tính
    weight: np.ndarray          # (n,) mỗi màu chiếm bao nhiêu
    skin: np.ndarray | None     # màu da mặt và độ tin (4,)
    bright: float               # mức sáng của phần sáng trong khung, log2
    cast: np.ndarray            # (2,) ám màu chung của khung: đỏ, lam so với lục, log2


def sample(rgb, boxes, faces=()):
    """Ảnh float 0..1 hoặc uint8, khung người [(x, y, w, h, điểm)] chuẩn hoá, mặt (faceai.detect trên chính ảnh đó) -> Sample."""
    skin = _skin(rgb, faces)
    h, w = rgb.shape[:2]
    k = SIDE / max(h, w)
    s = cv2.resize(rgb, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    if s.dtype != np.uint8:
        s = (np.clip(s, 0, 1) * 255 + .5).astype(np.uint8)
    lit = _LIN[s[s.max(2) < 250]] if (s.max(2) < 250).any() else np.ones((1, 3), np.float32)
    tone = np.log2((lit ** 6).mean(0) + 1e-9) / 6           # trung bình bậc 6: nghiêng về phần sáng, gần với màu của đèn
    cast = tone[[0, 2]] - tone[1]
    bright = float(np.log2(np.percentile(_LIN[s] @ LUM, (90, 97)) + 1e-4).mean())
    H, W = s.shape[:2]
    scene = np.ones((H, W), bool)
    parts = []

    def add(pixels, darkest, least):
        peak = pixels.max(1)
        pixels = pixels[(peak > darkest) & (peak < 250)]
        if len(pixels) > least:
            parts.append(_pack(pixels))
    for x, y, bw, bh, *_ in sorted(boxes, key=lambda b: -b[2] * b[3])[:MOST]:
        scene[max(0, int(y * H)):int((y + bh) * H), max(0, int(x * W)):int((x + bw) * W)] = False
        body = np.zeros((H, W), np.uint8)
        axes = max(1, int(bw * W * .36)), max(1, int(bh * H * .47))
        cv2.ellipse(body, (int((x + bw / 2) * W), int((y + bh / 2) * H)), axes, 0, 0, 360, 1, -1)
        add(s[body > 0], 55, 25)
    add(s[scene][::4], 90, 100)
    if not parts:
        return Sample(np.zeros((0, 3), np.float32), np.zeros(0, np.float32), skin, bright, cast)
    weight = np.concatenate([p[1] for p in parts])
    return Sample(np.concatenate([p[0] for p in parts]), weight / weight.sum(), skin, bright, cast)


def _skin(rgb, faces):
    """Màu da giữa các khuôn mặt: chất liệu duy nhất ảnh nào cũng có. Lấy phần sáng của giữa mặt, tránh tóc, mắt, bóng đổ."""
    out = []
    for f in faces[:6]:
        x, y, w, h = f["box"]
        if w * 1000 < 14 * max(rgb.shape[:2]):
            continue
        p = rgb[int(y + .2 * h):int(y + .85 * h) + 1, int(x + .18 * w):int(x + .82 * w) + 1].reshape(-1, 3)
        p = p.astype(np.float32) / 255 if p.dtype == np.uint8 else p
        lin = core.srgb_to_linear(p)
        light = lin @ LUM
        lo, hi = np.percentile(light, [45, 92])
        ok = (light >= lo) & (light <= hi) & (p.max(1) < .985)
        if ok.sum() > 5 and np.median(light[ok]) > DIM:
            out.append(np.median(lin[ok], 0))
    if not out:
        return None
    return np.append(np.median(out, 0), len(out) / (len(out) + SURE))        # một mặt thì tin ít, nhiều mặt thì tin nhiều


def _pack(pixels):
    """Gộp điểm gần cùng màu cho nhẹ. Trọng số một người (hay một mảng cảnh) là căn của số điểm: người to không át người nhỏ."""
    code = (pixels >> 3).astype(np.int32) @ np.int32([1024, 32, 1])
    _u, inv, count = np.unique(code, return_inverse=True, return_counts=True)
    lin = _LIN[pixels]
    mean = np.stack([np.bincount(inv, lin[:, c]) for c in range(3)], 1) / count[:, None]
    main = np.argsort(-count)[:np.searchsorted(np.cumsum(np.sort(count)[::-1]), KEEP * len(pixels)) + 1]
    return mean[main].astype(np.float32), (count[main] * len(pixels) ** -.5).astype(np.float32)


def align(samples, ref=0):
    """samples: kết quả của sample cho từng ảnh -> (color (n, 2): EV cộng vào R và B so với G, ev (n,)). Ảnh `ref` = 0.
    Cách chia nhóm có phần ngẫu nhiên, nên giải vài lượt với cách chia khác nhau rồi lấy trung vị."""
    n = len(samples)
    if n < 2 or not len(samples[ref].weight):
        return np.zeros((n, 2)), np.zeros(n)
    skins, bright, cast = [s.skin for s in samples], np.array([s.bright for s in samples]), np.array([s.cast for s in samples])
    samples = [(lin, w, np.argsort(lin, axis=0).T) for lin, w, *_ in samples]        # xếp sẵn từng kênh: tìm trung vị nhanh
    runs = [_solve(samples, skins, bright, cast, ref, np.random.default_rng(seed)) for seed in range(RUNS)]
    return np.median([color for color, _ev in runs], 0), np.median([ev for _color, ev in runs], 0)


def _solve(samples, skins, bright, cast, ref, rng):
    color, ev = _first_guess(skins, cast), np.zeros(len(samples))
    points = np.concatenate([lin for lin, *_ in samples])
    owner = np.repeat(np.arange(len(samples)), [len(w) for _l, w, _o in samples])
    weight = np.concatenate([w for _l, w, _o in samples])
    pick = rng.choice(len(points), min(CROWD, len(points)), replace=False, p=weight / weight.sum())
    for groups, rounds, reach in STAGES:
        centre = _kmeans(_chroma(points[pick] * _gains(color)[owner[pick]]), groups, rng)
        for _ in range(rounds):
            mid, trust, centre = _materials(samples, color, centre, reach)
            mid, trust = _add_skin(mid, trust, skins)
            for c, ch in ((0, 0), (1, 2)):
                ratio = np.log2(mid[..., ch] / mid[..., 1] + 1e-4)
                _fit(*_with(ratio, trust[..., c], cast[:, c], CAST), color[:, c], PULL, .05, .15)
    color = np.clip(color - color[ref], -MAX_COLOR, MAX_COLOR)
    light = np.log2((mid * _gains(color)[:, None]) @ LUM)
    light, trust = _with(light, trust[..., 2], bright, BRIGHT)
    for _ in range(10):
        _fit(light, trust, ev, PULL_EV, .1, .4)
    return color, np.clip(ev - ev[ref], -MAX_EV, MAX_EV)


def sliders(color, ev):
    """Mức bù của một ảnh -> số cộng vào thanh Temp, Tint, Exposure (ngược với develop.wb_gains)."""
    r, b = np.log(2) * np.asarray(color, float)
    return {"temp": float((r - b) / (2 * develop.K_TEMP)), "tint": float((r + b) / (4 * develop.K_TINT)), "exposure": float(ev)}


def _gains(color):
    """(n, 2) EV của R, B -> hệ số nhân (n, 3) giữ nguyên độ sáng của màu xám."""
    g = np.exp2(np.stack([color[:, 0], np.zeros(len(color)), color[:, 1]], 1))
    return g / (g @ LUM)[:, None]


def _chroma(lin):
    """Màu không kể sáng tối: tỉ lệ của R và B trong tổng."""
    return np.stack([lin[:, 0], lin[:, 2]], 1) / np.maximum(lin.sum(1, keepdims=True), 1e-6)


def _median(v, w):
    order = np.argsort(v)
    total = np.cumsum(w[order])
    return v[order][np.searchsorted(total, total[-1] / 2)]


def _kmeans(x, groups, rng):
    """Chia điểm thành nhóm màu -> tâm nhóm. Hạt giống chọn kiểu k-means++: điểm càng xa các tâm đã có càng dễ được chọn."""
    centre = x[rng.integers(len(x))][None]
    while len(centre) < groups:
        far = ((x[:, None] - centre[None]) ** 2).sum(2).min(1) + 1e-12
        centre = np.concatenate([centre, x[rng.choice(len(x), 1, p=far / far.sum())]])
    for _ in range(12):
        near = ((x[:, None] - centre[None]) ** 2).sum(2).argmin(1)
        for j in range(groups):
            if (near == j).any():
                centre[j] = x[near == j].mean(0)
    return centre


def _materials(samples, color, centre, reach):
    """Mỗi ảnh, mỗi nhóm: màu giữa (n, nhóm, 3) và độ tin (n, nhóm, 3 = đỏ, lam, sáng); kèm tâm nhóm mới."""
    n, k = len(samples), len(centre)
    mid, trust, seat = np.ones((n, k, 3)), np.zeros((n, k, 3)), np.full((n, k, 2), np.nan)
    gain = _gains(color)
    for i, (lin, w, order) in enumerate(samples):
        if not len(w):
            continue
        p = _chroma(lin * gain[i])
        d = ((p[:, None] - centre[None]) ** 2).sum(2)
        member = np.zeros((len(w), k))                                          # trọng số của từng điểm trong nhóm nó thuộc về
        rows = np.flatnonzero(d.min(1) < reach * reach)
        near = d[rows].argmin(1)
        member[rows, near] = w[rows]
        share = member.sum(0)
        for ch in range(3):                                                     # trung vị có trọng số của mọi nhóm một lượt
            half = (np.cumsum(member[order[ch]], 0) >= share / 2).argmax(0)
            mid[i, :, ch] = lin[order[ch][half], ch]
        big = share >= LEAST
        mid[i, ~big] = 1
        # kênh gần bằng 0 (lam trong áo vàng) thì tỉ lệ toàn nhiễu: không tin
        clear = np.clip((np.minimum(mid[i][:, [0, 2]], mid[i][:, 1:2]) - .006) / .03, 0, 1)
        trust[i, big] = (np.sqrt(share)[:, None] * np.concatenate([clear, np.ones((k, 1))], 1))[big]
        seat[i, big] = (member.T @ p)[big] / share[big, None]
    seen = np.isfinite(seat[..., 0]).any(0)
    centre = centre.copy()
    centre[seen] = np.nanmedian(seat[:, seen], 0)
    return mid, trust, centre


def _first_guess(skins, cast):
    """Mức bù khởi đầu theo da mặt và ám màu chung của khung, để lần chia nhóm đầu tiên áo vàng gặp đúng áo vàng."""
    want = START_CAST * (np.median(cast, 0) - cast)
    skin = np.array([s if s is not None else (1, 1, 1, 0) for s in skins])
    ratio = np.log2(skin[:, [0, 2]] / skin[:, 1:2])
    has = skin[:, 3] > 0
    if has.sum() > 1:
        by_skin = np.array(START) * (np.median(ratio[has], 0) - ratio[has])
        want[has] = (want[has] + by_skin) / 2
    return want


def _with(value, trust, extra, weight):
    """Thêm một nhóm nữa (số đo của cả khung, một số mỗi ảnh) với độ tin `weight`."""
    return np.concatenate([value, extra[:, None]], 1), np.concatenate([trust, np.full((len(value), 1), weight)], 1)


def _add_skin(mid, trust, skins):
    """Thêm da mặt làm một nhóm nữa: không phải đoán nhóm nên đáng tin, nhất là khi chỉ có vài ảnh."""
    skin = np.array([s if s is not None else (1, 1, 1, 0) for s in skins])
    return np.concatenate([mid, skin[:, None, :3]], 1), np.concatenate([trust, (skin[:, 3:] * np.array(SKIN))[:, None]], 1)


def _fit(value, trust, shift, pull, floor, tail):
    """Cập nhật shift (n,) tại chỗ để value (n, nhóm) + shift về mức chung của từng nhóm. tail: lệch quá mức này thì bớt tin."""
    n, k = value.shape
    pull = pull * (1 + 4 / n)                              # ít ảnh thì mức chung của nhóm cũng chưa chắc: sửa nhẹ tay
    level, steady = np.zeros(k), np.zeros(k)
    for j in range(k):
        m = trust[:, j] > 1e-3
        if m.sum() > 1:
            now, w = value[m, j] + shift[m], trust[m, j]
            level[j] = _median(now, w) if m.sum() > 2 else np.average(now, weights=w)
            steady[j] = 1 / (np.average(np.abs(now - level[j]), weights=w) + floor)
    for i in range(n):
        w = trust[i] * steady
        m = w > 1e-4
        if not m.any():
            continue
        want, w = level[m] - value[i, m], w[m]
        x = _median(want, w)
        for _ in range(4):    # các nhóm cùng đòi một mức thì theo hẳn; mỗi nhóm đòi một kiểu thì tiếng nói yếu đi, bị kéo về 0
            r = w / (1 + ((want - x) / tail) ** 2)
            x = (r * want).sum() / (r.sum() + pull * steady.mean())
        shift[i] = x
    shift -= np.median(shift)
