"""Phục hồi vùng cháy sáng cho ảnh JPG (thanh "Vùng cháy (AI)" trong Basic).

JPG cắt mọi thứ sáng hơn khung về 255: mất cả sáng tối lẫn màu. Mô hình highlight.onnx nhìn cả tấm ảnh thu nhỏ, đoán ở mỗi điểm bị cắt thì
từng kênh màu thật ra sáng gấp mấy lần (make). Kết quả là một bản đồ nhỏ, trơn, cất cạnh ảnh; kéo thanh không phải chạy lại AI.

apply() ghép bản đồ đó với ảnh ở cỡ đang dựng:
  1. kênh bị cắt được nâng lên theo bản đồ. Kênh nào chưa cắt thì còn chi tiết thật, nên kênh bị cắt mượn chi tiết của kênh đó (_borrow);
  2. phần vượt khung được gom về trong khung bằng một đường cong trơn (_fold). Ảnh không có chỗ cháy thì đường cong là đường thẳng: không đổi gì.

Chỗ cả ba kênh đều mất thì chỉ dựng lại được mảng sáng tối và màu hợp với xung quanh; vân vải, nét chữ đã mất thì không có gì để lấy lại.
Ảnh RAW không cần: dữ liệu ngoài khung vẫn còn trong file (raw.py), kéo Highlights hoặc Exposure xuống là thấy."""
from __future__ import annotations

import os

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import ort
from autoedit.engine import core, develop, grade, native
from autoedit.engine import raw as rawlib

MODEL = paths.model("highlight.onnx")
SIDE, STEP = 480, 32           # cạnh dài đưa vào mô hình; cạnh phải chia hết cho STEP
MOST = 2.5                     # sáng nhất: gấp 2^MOST lần trắng của ảnh. Bản đồ cất dạng 0..1 của MOST
PALE, NEAR = .4, .8            # chỗ cháy hết: lấy màu ở nơi ba kênh chênh nhau dưới chừng này nấc; phần của màu lấy quanh đó so với màu mô hình đoán
KNEE = .50                     # (tuyến tính) sáng hơn mức này mới bị đường cong gom lại
CUT = (.93, .06)               # kênh sáng từ .93 bắt đầu coi là bị cắt, .99 là chắc chắn; phải giống lúc dạy mô hình

NET = ort.Net("burn", "highlight.onnx", lambda: ort.spare(0))


def available():
    return os.path.isfile(MODEL)


def active(edit):
    return develop.get(edit, "burn_amt") > 0


def _cut(x):
    """0..1: kênh này bị cắt tới đâu."""
    return np.clip((x - CUT[0]) / CUT[1], 0, 1)


def estimate(rgb):
    """Ảnh hiển thị 0..1 -> bản đồ (h, w, 3) float 0..1, nhân MOST ra số nấc sáng bị mất của từng kênh. Ảnh không cháy: toàn 0."""
    f = SIDE / max(rgb.shape[:2])
    h, w = (max(STEP * 2, round(v * f / STEP) * STEP) for v in rgb.shape[:2])
    x = np.clip(cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA), 0, 1).astype(np.float32)
    m = _cut(x)
    if float(m.max()) <= 0:
        return np.zeros((h, w, 3), np.float32)
    out = NET(np.ascontiguousarray(np.concatenate([x, m], 2).transpose(2, 0, 1)[None], np.float32))[0].transpose(1, 2, 0)
    return np.clip(_tint(x, m, np.clip(out, 0, MOST)) / MOST, 0, 1) * cv2.dilate(m, np.ones((3, 3), np.uint8))


def _spread(v, w):
    """Nội suy v (h, w, 3) từ những điểm có trọng số w ra khắp ảnh: thu nhỏ dần rồi lấp ngược lên, gần thì rõ, xa thì hoà vào nhau."""
    levels = [(v * w[..., None], w)]
    while min(levels[-1][1].shape) > 2:
        a, b = levels[-1]
        size = (b.shape[1] + 1) // 2, (b.shape[0] + 1) // 2
        levels.append((cv2.resize(a, size, interpolation=cv2.INTER_AREA), cv2.resize(b, size, interpolation=cv2.INTER_AREA)))
    a, b = levels.pop()
    now = a.sum((0, 1), keepdims=True) / (b.sum() + 1e-6) * np.ones_like(a)
    for a, b in [(a, b), *reversed(levels)]:
        now = cv2.resize(now, b.shape[::-1], interpolation=cv2.INTER_LINEAR)
        k = np.clip(b * 4, 0, 1)[..., None]
        now = now * (1 - k) + a / (b[..., None] + 1e-6) * k
    return now


def _tint(x, m, E):
    """Chỗ cháy cả ba kênh không còn gì cho biết màu: lấy màu của vùng sáng quanh đó lan vào. Chỉ lấy ở nơi sáng và ít đậm màu (trời, tường, da):
    chỗ đậm màu như áo xanh, lá vàng mà lan ra thì trời, mặt sân sẽ ám màu theo."""
    gone = m.min(2)
    if float(gone.max()) < .5:
        return E
    L = np.log2(core.srgb_to_linear(x) + 1e-4)
    P = L + m * E
    light = P.mean(2, keepdims=True)
    colour = P - light                                  # chênh nhau bao nhiêu nấc giữa ba kênh
    source = (1 - gone) * np.clip((x.max(2) - .8) / .12, 0, 1) * np.exp(-(np.abs(colour).max(2) / PALE) ** 2)
    if float(source.sum()) < 20:                        # không có chỗ nào để lấy: coi như trắng
        near = np.zeros_like(P)
    else:
        near = cv2.GaussianBlur(_spread(colour, source), (0, 0), 3)
    new = np.maximum(light + NEAR * near + (1 - NEAR) * colour - L, 0)
    return np.clip(E + (new - E) * gone[..., None], 0, MOST)


def _borrow(L, m, P):
    """L: log2 sáng từng kênh ở cỡ ảnh, m: bị cắt tới đâu, P: log2 sáng thật ước lượng, trơn. Kênh bị cắt = P của nó + chi tiết (L - P) lấy
    từ các kênh còn nguyên, kênh nào đáng tin hơn thì nặng hơn."""
    trust = (1 - m) * np.clip((P + 4) / 4, .05, 1)              # kênh còn nguyên và đủ sáng thì chi tiết mới đáng tin
    w = trust ** 3
    detail = ((L - P) * w).sum(2, keepdims=True) / (w.sum(2, keepdims=True) + 1e-6)
    share = m * np.clip(trust.max(2, keepdims=True) * 1.4 - .2, 0, 1)
    return L + share * (P + detail - L)


def _fold(lin, top):
    """Gom vùng sáng tới `top` về trong 0..1, giữ màu. top = 1 thì giữ nguyên."""
    if top <= 1.001:
        return lin
    m = np.maximum(lin.max(2), 1e-6)
    t, most = np.maximum(m - KNEE, 0) / (1 - KNEE), (top - KNEE) / (1 - KNEE)
    new = np.where(m > KNEE, KNEE + (1 - KNEE) * t * (1 + t / most ** 2) / (1 + t), m)
    return lin * (new / m)[..., None]


def apply(rgb, edit, burn, own=False):
    """rgb: cả ảnh gốc ở cỡ bất kỳ (float 0..1), burn: bản đồ của estimate (uint8 hoặc float), None = chưa nhận diện xong."""
    amount = develop.get(edit, "burn_amt") / 100
    if amount <= 0 or burn is None or not burn.any() or rawlib.over(rgb):
        return rgb
    E = burn.astype(np.float32) * (amount * MOST / (255 if burn.dtype == np.uint8 else 1))
    h, w = E.shape[:2]
    small = np.clip(cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA), 0, 1)
    P = np.log2(core.srgb_to_linear(small) + 1e-4) + _cut(small) * E
    top = max(1.0, float(np.percentile(2 ** P.max(2), 99.9)))
    H, W = rgb.shape[:2]
    out = rgb if own else np.empty(rgb.shape, np.float32)
    if grade.usable(rgb) and native.burn(rgb, out, np.dstack([P, E]), top, KNEE):
        return out

    def rows(y0, y1):
        M = np.float32([[w / W, 0, .5 * w / W - .5], [0, h / H, (y0 + .5) * h / H - .5]])
        big = cv2.warpAffine(P, M, (W, y1 - y0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        ext = cv2.warpAffine(E, M, (W, y1 - y0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        x = np.clip(rgb[y0:y1], 0, 1)
        m, L = _cut(x), np.log2(core.srgb_to_linear(x) + 1e-4)
        L = _borrow(L + m * ext, m, big)
        out[y0:y1] = core.linear_to_srgb(np.clip(_fold(2 ** L - 1e-4, top), 0, 1))
    develop.each(develop.bands(H, W), rows)
    return out
