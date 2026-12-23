"""Cân sáng đều trong một ảnh: sân có vài cụm đèn, chỗ gần đèn sáng, chỗ xa tối và ngả màu khác.

Ảnh chụp = màu của vật x ánh sáng rọi vào nó. Cần tách riêng phần ánh sáng, vốn thay đổi từ từ theo vị trí:
  1. Thu ảnh về lưới 72 x 48 ô, đổi sang log2 để "nhân" thành "cộng".
  2. Lấy rất nhiều cặp ô CÙNG CHẤT LIỆU (cùng màu): cỏ với cỏ, tường với tường, áo với áo, gần nhau và cách nửa khung.
     Hai ô cùng chất liệu mà sáng khác nhau thì phần chênh là do đèn. Cặp khác màu hoặc chênh quá xa (mép vật) bị bỏ.
  3. Tìm một mặt trơn (lưới NX x NY nút, nội suy tuyến tính) giải thích các phần chênh đó: bình phương tối thiểu, vài vòng,
     mỗi vòng giảm trọng số các cặp lệch nhiều.
Kết quả là bản đồ EV cho từng kênh màu, trung bình 0: khử nó đi thì chỗ tối sáng lên, chỗ chói dịu xuống, độ sáng chung giữ
nguyên. Nền trời đêm được chừa ra, không bị nâng thành xám."""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from autoedit.engine.flickermap import LOG, LUM

W, H = 72, 48                       # lưới ô để so
NX, NY = 14, 10                     # số nút của mặt ánh sáng
ROUNDS = 6
LIMIT = 1.6                         # chỉnh tối đa khoảng 1,6 EV
CALM = .15                          # chênh dưới mức này (EV) coi như đã đều
SMOOTH = 1.0                        # độ cứng của mặt: nhỏ thì bám theo từng vật, ảnh bị phẳng
# Các kiểu cặp ô: (độ lệch vị trí, chênh sáng còn coi là do đèn (EV), chênh màu còn coi là cùng chất liệu, trọng số)
PAIRS = (
    (((3, 0), (0, 3), (5, 5), (5, -5)), .25, .15, 1.0),                                                   # sát nhau
    (((10, 0), (18, 0), (28, 0), (40, 0), (54, 0), (20, 4), (20, -4), (36, 5), (36, -5)), .7, .25, .7),   # ngang khung
    (((0, 8), (0, 14)), .4, .2, .5),                                                                     # dọc: dè dặt, dễ lẫn xa gần
)


def field(rgb):
    """rgb: uint8 hoặc float 0..1, cỡ bất kỳ -> bản đồ EV (H, W, 3) (ảnh dọc: (W, H, 3))."""
    if rgb.shape[0] > rgb.shape[1]:
        return cv2.transpose(field(cv2.transpose(rgb)))
    m, trust, lum = _cells(rgb)
    nodes = _fit(m, trust)
    bx, by, _nodes, _stiff = _surface()
    ev = (by @ nodes.reshape(NY, NX, 3).transpose(2, 0, 1) @ bx.T).transpose(1, 2, 0)
    ev -= (ev * trust[..., None]).sum((0, 1)) / trust.sum()
    lo, hi = np.percentile(ev @ LUM, [5, 95])
    ev = LIMIT * np.tanh(ev / LIMIT) * np.clip((hi - lo - CALM) / CALM, 0, 1)            # ánh sáng vốn đã đều: để nguyên
    night = np.clip((cv2.GaussianBlur(lum, (0, 0), 2) + 8.5) / 3.5, .15, 1)[..., None]
    return np.where(ev < 0, ev * night, ev).astype(np.float32)          # âm = chỗ tối, sẽ được nâng: nền đêm thì nâng ít


def cached_field(small):
    """Như field, nhớ vài ảnh gần nhất: kéo thanh "Đều sáng" không phải đo lại."""
    small = small if small.dtype == np.uint8 else (np.clip(small, 0, 1) * 255 + .5).astype(np.uint8)
    return _field_of(small.shape, small.tobytes())


@lru_cache(8)
def _field_of(shape, data):
    return field(np.frombuffer(data, np.uint8).reshape(shape))


def _cells(rgb):
    """-> (log2 trung bình của từng ô (H, W, 3), độ tin 0..1, độ sáng log2). Ô cháy hoặc đen kịt thì ít tin."""
    small = cv2.resize(rgb, (W * 4, H * 4), interpolation=cv2.INTER_AREA)
    if small.dtype != np.uint8:
        small = (np.clip(small, 0, 1) * 255 + .5).astype(np.uint8)
    peak = small.max(axis=2)
    ok = ((peak > 12) & (peak < 248)).astype(np.float32)
    n = cv2.resize(ok, (W, H), interpolation=cv2.INTER_AREA)
    m = cv2.resize(cv2.LUT(small, LOG) * ok[..., None], (W, H), interpolation=cv2.INTER_AREA) / (n[..., None] + 1e-3)
    lum = m @ LUM
    return m, n * np.clip((lum + 8) / 3, .02, 1), lum


def _fit(m, trust):
    """Mặt ánh sáng khớp với chênh lệch của các cặp ô cùng chất liệu -> giá trị EV ở các nút (NX * NY, 3)."""
    _bx, _by, basis, stiff = _surface()
    slope, diff, weight, scale = [], [], [], []
    for offsets, light, colour, gain in PAIRS:
        for dx, dy in offsets:
            a = slice(max(0, -dy), H - max(0, dy)), slice(0, W - dx)
            b = slice(max(0, dy), H - max(0, -dy)), slice(dx, W)
            d = (m[a] - m[b]).reshape(-1, 3)
            dl = d @ LUM
            w = np.minimum(trust[a], trust[b]).ravel() / (1 + (np.abs(d - dl[:, None]).max(1) / colour) ** 2) ** 2
            keep = (w > .02) & (np.abs(dl) < 3 * light)
            slope.append((basis[a] - basis[b]).reshape(-1, NX * NY)[keep])
            diff.append(d[keep])
            weight.append(w[keep] * gain)
            scale.append(np.full(int(keep.sum()), light, np.float32))
    slope, diff, weight, scale = map(np.concatenate, (slope, diff, weight, scale))
    ridge = stiff * SMOOTH * float(weight.sum()) + np.eye(NX * NY, dtype=np.float32) * 1e-4
    nodes = np.zeros((NX * NY, 3), np.float32)
    for _ in range(ROUNDS):
        off = np.abs((diff - slope @ nodes) @ LUM) / scale
        s = (slope * (weight / (1 + off ** 2) ** 2)[:, None]).T
        nodes = np.linalg.solve(s @ slope + ridge, s @ diff)
    return nodes


@lru_cache(1)
def _surface():
    """Phần không đổi giữa các ảnh: hàm nội suy theo x (W, NX), theo y (H, NY), theo ô (H, W, nút) và ma trận phạt độ gãy."""
    def hats(n, k):
        x = (np.arange(n) + .5) / n * (k - 1)
        return np.maximum(0, 1 - np.abs(x[:, None] - np.arange(k))).astype(np.float32)
    bx, by = hats(W, NX), hats(H, NY)
    grid = np.arange(NX * NY).reshape(NY, NX)
    rows = []
    for g in (grid, grid.T):
        for line in g:
            for a, b, c in zip(line, line[1:], line[2:]):               # độ gãy: đạo hàm bậc hai
                rows.append({a: 1, b: -2, c: 1})
            for a, b in zip(line, line[1:]):                            # độ dốc: phạt rất nhẹ, để chỗ không có số đo nằm yên
                rows.append({a: .12, b: -.12})
    bend = np.zeros((len(rows), NX * NY), np.float32)
    for r, row in zip(bend, rows):
        r[list(row)] = list(row.values())
    return bx, by, np.einsum("yj,xi->yxji", by, bx).reshape(H, W, -1), bend.T @ bend / len(rows)
