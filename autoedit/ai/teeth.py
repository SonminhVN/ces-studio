"""Tìm răng và làm trắng răng.

Lòng miệng lấy từ 478 điểm trên mặt (viền trong của môi); trong đó răng là phần sáng và nhạt màu, còn lưỡi, lợi thì đỏ, khoảng trống thì
tối. Mọi ngưỡng so với da ngay quanh miệng của chính người đó nên ảnh tối, ảnh ám vàng vẫn đúng. Miệng ngậm thì không có gì để tìm."""
from __future__ import annotations

import cv2
import numpy as np

from autoedit.ai import faceai
from autoedit.ai.lips import INNER, OUTER

OPEN = .06                     # hai mép môi trong cách nhau từ bấy nhiêu lần bề ngang miệng mới coi là hé
SMALL = 14                     # lòng miệng hẹp hơn mức này (điểm ảnh): răng chỉ còn vài điểm, bỏ qua
LEAST = .10                    # răng chiếm ít hơn phần này của lòng miệng: coi như không thấy răng
CERTAIN = 7.5                  # ngưỡng của điểm "chắc là răng", đặt theo 229 miệng đang hé trong ảnh của ban
SKIN_B = 17.0                  # da dưới ánh sáng trắng có b (Lab) khoảng này; lệch đi là ánh sáng ám màu
WHITE = 3.0                    # răng trắng tự nhiên vẫn hơi ngả vàng: b của răng sau khi làm trắng hết mức


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _fill(ring, at, shape):
    a = np.zeros(shape, np.uint8)
    cv2.fillPoly(a, [np.round((ring - at) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    return a.astype(np.float32) / 255


def look(im, pts):
    """im: ảnh float 0..1 có khuôn mặt; pts: 478 điểm (x, y) theo im. -> (ô x0, y0, x1, y1, vùng răng 0..1 trong ô, b của da quanh miệng) hoặc
    None khi không thấy răng."""
    H, W = im.shape[:2]
    outer, inner = pts[list(OUTER), :2], pts[list(INNER), :2]
    wide = float(np.linalg.norm(pts[78, :2] - pts[308, :2]))
    if wide < SMALL or np.linalg.norm(pts[13, :2] - pts[14, :2]) < OPEN * wide:
        return None
    c, pad = outer.mean(0), .35 * wide
    x0, y0 = np.maximum(np.floor(outer.min(0) - pad).astype(int), 0)
    x1, y1 = np.minimum(np.ceil(outer.max(0) + pad).astype(int) + 1, (W, H))
    if x1 - x0 < 8 or y1 - y0 < 6:
        return None
    at, shape = np.array([x0, y0], np.float32), (y1 - y0, x1 - x0)
    hole = _fill(inner.mean(0) + (inner - inner.mean(0)) * (1.03, 1.12), at, shape)      # viền điểm mốc hay lẹm vào chân răng
    lip, near = _fill(outer, at, shape), _fill(c + (outer - c) * (1.3, 1.55), at, shape)
    lab = cv2.cvtColor(np.clip(im[y0:y1, x0:x1], 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    lab = cv2.GaussianBlur(lab, (0, 0), max(.4, .008 * wide))
    skin, mouth, ring = lab[(near > .9) & (lip < .05)], lab[hole > .6], lab[(lip > .9) & (hole < .1)]
    if len(skin) < 12 or len(mouth) < 12 or len(ring) < 8:
        return None
    ls, as_, bs = np.median(skin, 0)
    top = float(np.percentile(mouth[:, 0], 92))                                # chỗ răng sáng nhất
    clear = mouth[mouth[:, 0] >= np.percentile(mouth[:, 0], 60)]
    pale = np.median(clear[clear[:, 1] <= np.percentile(clear[:, 1], 40)], 0)  # màu của phần vừa sáng vừa nhạt nhất trong miệng
    red = max(float(np.median(ring[:, 1])), as_ + 3)                           # môi, lợi, lưỡi đỏ cỡ này
    if top < .62 * ls or pale[1] > as_ + .55 * (red - as_) + 1:                # trong miệng chỉ có khoảng tối hoặc lưỡi
        return None
    # không nhạt màu hơn da, cũng không khác môi mấy: môi khép, hoặc điểm mốc đặt nhầm lên má
    if as_ - pale[1] + .5 * max(bs - pale[2], 0) < 2 and pale[0] - ls < 8 and red - pale[1] < 6:
        return None
    dark = float(np.percentile(lab[lip > .5][:, 0], 2))                        # chỗ tối nhất ở miệng; ảnh mù sương thì chỗ này cũng sáng
    bright = _smooth(.42, .68, lab[..., 0] / max(top, 1)) * _smooth(.10, .42, (lab[..., 0] - dark) / max(top - dark, 4))
    mid = min(float(pale[1]), as_)
    calm = 1 - _smooth(.45, .95, (lab[..., 1] - mid) / max(red - mid, 5.0))
    m = hole * bright * calm
    size, share = float(m.sum()), float(m.sum() / hole.sum())
    if share < LEAST:
        return None
    # chắc là răng thì mới nhận: khác hẳn màu môi, sáng cỡ da, chiếm nhiều phần miệng. Thà bỏ sót vài chiếc còn hơn quét trắng lên viền môi
    unlike = red - float((lab[..., 1] * m).sum()) / size
    shine = float((lab[..., 0] * m).sum()) / size / max(ls, 1)
    tall = size / max(int((m.max(0) > .5).sum()), 1) / wide
    if unlike + 10 * (min(shine, 1.1) - .8) + 8 * (min(share, .5) - .25) < CERTAIN or tall > .3:
        return None
    m = cv2.GaussianBlur(m, (0, 0), max(.5, .012 * wide))
    return x0, y0, x1, y1, np.clip(m * 1.12 - .06, 0, 1), float(bs)


def whiten(im, seen, amount, light=.5):
    """Làm trắng răng ngay trên im (float 0..1). seen: kết quả look; amount: 0..1; light: phần làm sáng 0..1."""
    x0, y0, x1, y1, m, bs = seen
    box = im[y0:y1, x0:x1]
    lab = cv2.cvtColor(np.clip(box, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    cast = np.clip(.55 * (bs - SKIN_B), -5, 9)                                 # ảnh ám vàng: răng trắng cũng hơi vàng theo, không thì hoá xanh
    k = m * amount
    nb, na = b - k * .9 * np.maximum(b - WHITE - cast, 0), a - k * .6 * (a - .5)
    nl = L + k * light * 24 * (1 - L / 100) * _smooth(8, 45, L)                 # chỗ đã sáng thì gần như giữ nguyên, kẽ răng vẫn tối
    new = cv2.cvtColor(np.dstack([nl, na, nb]).astype(np.float32), cv2.COLOR_Lab2RGB)
    box += (np.clip(new, 0, 1) - np.clip(box, 0, 1)) * (m > 0)[..., None]


def find(rgb, faces):
    """Vùng răng của mọi khuôn mặt (Masking). rgb: ảnh float 0..1; faces: kết quả faceai.detect trên chính ảnh đó. -> (h, w) 0..1."""
    out = np.zeros(rgb.shape[:2], np.float32)
    for face in faces:
        got = faceai.landmarks(rgb, face, shapes=False)
        seen = look(rgb, got[0]) if got is not None and got[1] > .4 else None
        if seen:
            x0, y0, x1, y1, m, _b = seen
            np.maximum(out[y0:y1, x0:x1], m, out=out[y0:y1, x0:x1])
    return out
