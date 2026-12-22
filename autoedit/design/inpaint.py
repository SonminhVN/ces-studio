"""Tô theo nội dung (Content-Aware Fill) và hàn vết (healing) — tự viết bằng numpy + OpenCV, chạy trên máy.

* fill(): lấp vùng chọn bằng cách tìm các mảng giống nhất ở phần còn lại của ảnh (PatchMatch nhiều mức), rồi hoà màu mép.
* membrane(): nội suy mịn phần thiếu từ mép (nghiệm phương trình Laplace) — dùng để hoà màu khi hàn / dán.
* heal_from(): chi tiết lấy từ ảnh nguồn, màu và độ sáng theo chỗ đích (Healing Brush, Patch).
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

_POOL = None


def _pmap(fn, n, step):
    """Chạy fn(a, b) trên các đoạn [a, b) song song."""
    global _POOL
    parts = [(a, min(n, a + step)) for a in range(0, n, step)]
    if len(parts) < 2:
        return [fn(*p) for p in parts]
    if _POOL is None:
        _POOL = ThreadPoolExecutor(min(8, os.cpu_count() or 2))
    return list(_POOL.map(lambda p: fn(*p), parts))


def membrane(val, hole):
    """Lấp val (h, w, c) tại hole bằng mặt mịn nối từ mép: kim tự tháp thô -> mịn, mỗi mức vài vòng Jacobi."""
    val = np.asarray(val, np.float32)
    if val.ndim == 2:
        return membrane(val[..., None], hole)[..., 0]
    hole = np.asarray(hole, bool)
    if not hole.any():
        return val
    if hole.all():
        return np.zeros_like(val)
    h, w = hole.shape
    if min(h, w) > 3:
        k = (~hole).astype(np.float32)
        sz = ((w + 1) // 2, (h + 1) // 2)
        sk = cv2.resize(k, sz, interpolation=cv2.INTER_AREA)
        sv = cv2.resize(val * k[..., None], sz, interpolation=cv2.INTER_AREA).reshape(sz[1], sz[0], -1)
        low = membrane(sv / np.maximum(sk, 1e-6)[..., None], sk < 1e-6)
        up = cv2.resize(low, (w, h), interpolation=cv2.INTER_LINEAR).reshape(val.shape)
        n = 12
    else:
        up, n = np.broadcast_to(val[~hole].mean(0), val.shape), 8
    out = np.where(hole[..., None], up, val).astype(np.float32)
    kern = np.array([[0, .25, 0], [.25, 0, .25], [0, .25, 0]], np.float32)
    for _ in range(n):
        av = cv2.filter2D(out, -1, kern, borderType=cv2.BORDER_REPLICATE).reshape(val.shape)
        out[hole] = av[hole]
    return out


def heal_from(dst, src, mask, soft=None):
    """dst, src: rgb float (h, w, 3) đã khớp vị trí; mask: vùng cần hàn (0..1). Chi tiết từ src, tông theo mép dst."""
    m = np.asarray(mask, np.float32)
    hole = m > 0.02
    if not hole.any():
        return dst
    d = membrane(dst - src, hole)
    k = (m if soft is None else soft)[..., None]
    return np.clip(np.where(hole[..., None], dst + (src + d - dst) * k, dst), 0, 1).astype(np.float32)


class _Match:
    """Trường láng giềng gần nhất (NNF) cho các ô phủ lên lỗ."""

    def __init__(self, img, hole, bad, r, rng):
        self.r, self.rng = r, rng
        self.h, self.w = hole.shape
        self.img = img.reshape(-1, 3)
        k = np.ones((2 * r + 1, 2 * r + 1), np.uint8)
        inner = np.zeros(hole.shape, bool)
        inner[r:-r or None, r:-r or None] = True
        self.valid = inner & (cv2.dilate((hole | bad).astype(np.uint8), k) == 0)
        self.tgt = inner & (cv2.dilate(hole.astype(np.uint8), k) > 0)
        self.hole = hole
        self.ty, self.tx = np.nonzero(self.tgt)
        self.src = np.flatnonzero(self.valid)
        self.idx = np.full(hole.shape, -1, np.int32)
        self.idx[self.ty, self.tx] = np.arange(len(self.ty))
        o = np.arange(-r, r + 1)
        self.off = (o[:, None] * self.w + o[None]).ravel()
        self.t = (self.ty * self.w + self.tx).astype(np.int64)

    def random(self):
        return self.src[self.rng.integers(0, len(self.src), len(self.t))]

    def dist(self, c, sel=None, best=None):
        t = self.t if sel is None else self.t[sel]

        def part(a, b):
            d = np.take(self.img, t[a:b, None] + self.off, axis=0) - np.take(self.img, c[a:b, None] + self.off, axis=0)
            return np.einsum("ijk,ijk->i", d, d)
        r = _pmap(part, len(t), 6000)
        return np.concatenate(r) if r else np.zeros(0, np.float32)

    def improve(self, c, d, iters):
        """Lan truyền từ 4 phía + tìm ngẫu nhiên thu hẹp dần."""
        w, n = self.w, len(self.t)
        vf = self.valid.ravel()
        idx = self.idx.ravel()
        hw = self.h * w

        def attempt(cand, ok):
            ok = np.flatnonzero(ok)
            if len(ok):
                nd = self.dist(cand[ok], ok)
                up = nd < d[ok]
                c[ok[up]], d[ok[up]] = cand[ok[up]], nd[up]
        for it in range(iters):
            for st in ((1, 1, 4, 16) if it == 0 else (1, 2)):
                for s in (st, -st, st * w, -st * w):
                    nb = self.t - s
                    k = np.where((nb >= 0) & (nb < hw), idx[np.clip(nb, 0, hw - 1)], -1)
                    cand = np.where(k >= 0, c[k] + s, 0)
                    ok = (k >= 0) & (cand >= 0) & (cand < hw)
                    cand = np.where(ok, cand, 0)
                    attempt(cand, ok & vf[cand])
            rad = max(self.h, self.w) // 2
            while rad >= 1:
                cy = c // w + self.rng.integers(-rad, rad + 1, n)
                cx = c % w + self.rng.integers(-rad, rad + 1, n)
                ok = (cy >= 0) & (cy < self.h) & (cx >= 0) & (cx < w)
                cand = np.where(ok, cy * w + cx, 0)
                attempt(cand, ok & vf[cand])
                rad //= 3
        return c, d

    def vote(self, c, d, edge, match_edge=False):
        """Mỗi điểm trong lỗ = trung bình có trọng số các ô phủ lên nó -> ảnh mới."""
        sg = max(float(np.quantile(d, 0.6)), 1e-6)
        wt = np.exp(-d / (2 * sg)) * edge[self.ty, self.tx] + 1e-9
        hw = self.h * self.w

        def part(a, b):
            q = (self.t[a:b, None] + self.off).ravel()
            ww = np.repeat(wt[a:b], len(self.off))
            s = np.take(self.img, (c[a:b, None] + self.off).ravel(), axis=0)
            return [np.bincount(q, ww * s[:, i], hw) for i in range(3)] + [np.bincount(q, ww, hw)]
        acc = None
        for p in _pmap(part, len(self.t), max(20000, len(self.t) // 4 + 1)):
            acc = p if acc is None else [x + y for x, y in zip(acc, p)]
        k = np.flatnonzero(self.hole.ravel() & (acc[3] > 0))
        out = self.img.copy()
        out[k] = np.stack([acc[i][k] / acc[3][k] for i in range(3)], -1)
        if match_edge:                      # các mảng chép vào lệch tông ở mép: bù phần lệch, tan dần vào trong
            q = np.flatnonzero(~self.hole.ravel() & (acc[3] > 0))
            df = np.zeros_like(self.img)
            df[q] = np.clip(self.img[q] - np.stack([acc[i][q] / acc[3][q] for i in range(3)], -1), -0.2, 0.2)
            df = membrane(cv2.blur(df.reshape(self.h, self.w, 3), (3, 3)), self.hole).reshape(-1, 3)
            out[k] += df[k]
        return out.reshape(self.h, self.w, 3)


def _edge_weight(hole):
    d = cv2.distanceTransform(hole.astype(np.uint8), cv2.DIST_L2, 3)
    return np.power(1.25, -np.minimum(d, 60)).astype(np.float32) + 1e-3


def _solve(img, hole, bad, seed=0, work=420):
    """Lõi: img float (h, w, 3), hole / bad bool. -> ảnh đã lấp."""
    rng = np.random.default_rng(seed)
    r = 3
    p = 8                                   # đệm mép: chỗ lỗ chạm biên ảnh cũng là lỗ
    img = cv2.copyMakeBorder(img, p, p, p, p, cv2.BORDER_REPLICATE)
    pad = np.ones(img.shape[:2], bool)
    pad[p:-p, p:-p] = False
    hole = cv2.copyMakeBorder(hole.astype(np.uint8), p, p, p, p, cv2.BORDER_REPLICATE) > 0
    bad = (cv2.copyMakeBorder(bad.astype(np.uint8), p, p, p, p, cv2.BORDER_REPLICATE) > 0) | pad
    H, W = hole.shape
    f = f0 = min(1.0, work / max(H, W))
    pyr = []
    while True:
        h, w = max(12, int(round(H * f))), max(12, int(round(W * f)))
        hl = cv2.resize(hole.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.02
        bd = cv2.resize(bad.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.02
        k = (~hole).astype(np.float32)
        a = cv2.resize(k, (w, h), interpolation=cv2.INTER_AREA)[..., None]
        im = cv2.resize(img * k[..., None], (w, h), interpolation=cv2.INTER_AREA) / np.maximum(a, 1e-4)
        pyr.append((im.astype(np.float32), hl, bd))
        thick = cv2.distanceTransform(hl.astype(np.uint8), cv2.DIST_L2, 3).max()
        if min(h, w) < 40 or thick < 3.5 or len(pyr) > 7:
            break
        f *= 0.5
    cur, nn = None, None
    for lv in range(len(pyr) - 1, -1, -1):
        im, hl, bd = pyr[lv]
        m = _Match(im, hl, bd, r, rng)
        if len(m.src) < 8:                  # mức này không đủ mảng nguồn: để mức mịn hơn lo
            if lv == 0:
                return None
            continue
        if cur is None:
            cur = membrane(im, hl)
        else:
            cur = np.where(hl[..., None], cv2.resize(cur, (hl.shape[1], hl.shape[0]), interpolation=cv2.INTER_LINEAR), im)
        edge = _edge_weight(hl)
        c = m.random()
        if nn is not None:                  # nối tiếp kết quả mức thô
            py, px, (ph, pw) = nn
            sy, sx = np.minimum(m.ty * ph // m.h, ph - 1), np.minimum(m.tx * pw // m.w, pw - 1)
            cy = (py[sy, sx] * m.h / ph + m.ty).round().astype(np.int64)
            cx = (px[sy, sx] * m.w / pw + m.tx).round().astype(np.int64)
            ok = (cy >= 0) & (cy < m.h) & (cx >= 0) & (cx < m.w)
            q = np.where(ok, cy * m.w + cx, 0)
            ok &= m.valid.ravel()[q]
            c = np.where(ok, q, c)
        big = len(m.t) > 60000
        for it in range(2 if lv == 0 else 5 if lv < len(pyr) - 1 else 9):
            m.img = cur.reshape(-1, 3)
            d = m.dist(c)
            c, d = m.improve(c, d, 1 if (it or big) else 2)
            cur = m.vote(c, d, edge, lv == 0 and it == 1 and f0 >= 1)
        oy, ox = np.zeros(hl.shape, np.float32), np.zeros(hl.shape, np.float32)
        oy[m.ty, m.tx], ox[m.ty, m.tx] = c // m.w - m.ty, c % m.w - m.tx
        nn = (oy, ox, hl.shape)
    if cur is None:
        return None
    if cur.shape[:2] != (H, W):             # đưa về cỡ gốc: chép chi tiết thật theo vị trí nguồn đã tìm
        cur = np.where(hole[..., None], cv2.resize(cur, (W, H), interpolation=cv2.INTER_CUBIC), img).astype(np.float32)
        m = _Match(img, hole, bad, 2, rng)
        if len(m.src):
            py, px, (ph, pw) = nn
            sy, sx = np.minimum(m.ty * ph // H, ph - 1), np.minimum(m.tx * pw // W, pw - 1)
            cy = (py[sy, sx] * H / ph + m.ty).round().astype(np.int64)
            cx = (px[sy, sx] * W / pw + m.tx).round().astype(np.int64)
            ok = (cy >= 0) & (cy < H) & (cx >= 0) & (cx < W)
            q = np.where(ok, cy * W + cx, 0)
            ok &= m.valid.ravel()[q]
            c = np.where(ok, q, m.random())
            m.img = cur.reshape(-1, 3)
            d = m.dist(c)
            for st in (1, -1, W, -W):       # nối các mảng liền nhau cho khớp chi tiết
                k = m.idx.ravel()[np.clip(m.t - st, 0, H * W - 1)]
                cand = np.where(k >= 0, c[k] + st, 0)
                good = np.flatnonzero((k >= 0) & (cand >= 0) & (cand < H * W) & m.valid.ravel()[np.clip(cand, 0, H * W - 1)])
                nd = m.dist(cand[good], good)
                up = nd < d[good]
                c[good[up]], d[good[up]] = cand[good[up]], nd[up]
            cur = m.vote(c, d, _edge_weight(hole), True)
    return cur[p:-p, p:-p]


# ------------------------------------------------------------------ ghép mảng (shift-map): lõi chính
# Mỗi điểm trong lỗ nhận một độ dời s và chép nguyên điểm ảnh ở x + s. Các độ dời lấy từ thống kê những mảng giống nhau
# trong phần ảnh còn lại (vân lặp, đường thẳng kéo dài), chia vùng sao cho đường nối ít lộ nhất, rồi hoà gradient ở đường nối.
# Không lấy trung bình các mảng nên giữ nguyên độ nét và hạt của ảnh thật.

def _feat(im):
    """Đặc trưng để so đường nối: màu + gradient (hoà gradient sẽ bù lệch sáng nên gradient nặng hơn)."""
    g = im @ np.array([.3, .59, .11], np.float32)
    gx = cv2.filter2D(g, -1, np.array([[-1, 0, 1]], np.float32))
    gy = cv2.filter2D(g, -1, np.array([[-1], [0], [1]], np.float32))
    return np.dstack([im * 0.8, gx * 1.2, gy * 1.2]).astype(np.float32)


def _offsets(im, known, hole, k, rng):
    """Các độ dời hay gặp nhất giữa những mảng 7x7 giống nhau -> [(dy, dx)]."""
    h, w = hole.shape
    r, n = 3, int(hole.sum())                       # lỗ nhỏ: ít mẫu hơn cho nhanh
    ok = cv2.erode(known.astype(np.uint8), np.ones((7, 7), np.uint8), borderValue=0) > 0
    src = np.flatnonzero(ok)
    if len(src) < 50:
        return []
    d = cv2.distanceTransform((~hole).astype(np.uint8), cv2.DIST_L2, 3).ravel()[src]
    near = src[np.argsort(d + rng.random(len(d)) * d.max() * 0.35)[:min(3000, 400 + n)]]     # ưu tiên quanh lỗ
    if len(src) > min(24000, 4000 + 8 * n):
        src = rng.choice(src, min(24000, 4000 + 8 * n), replace=False)
    o = np.arange(-r, r + 1)
    off = (o[:, None] * w + o[None]).ravel()
    flat = im.reshape(-1, 3)

    def desc(p):
        v = flat[p[:, None] + off].astype(np.float32)
        return (v - 0.6 * v.mean(1, keepdims=True)).reshape(len(p), -1)
    A, B = desc(near), desc(src)
    mu = B.mean(0)
    A, B = A - mu, B - mu
    _, vec = np.linalg.eigh(B[::4].T @ B[::4])
    P = vec[:, -20:]
    A, B = A @ P, B @ P
    b2 = (B * B).sum(1)
    ys, xs = np.nonzero(hole)
    tau = max(4.0, 0.12 * max(np.ptp(ys), np.ptp(xs)))
    sy, sx = src // w, src % w
    H = np.zeros((2 * h + 1, 2 * w + 1), np.float32)

    def part(a, b):
        D = b2[None] - 2 * (A[a:b] @ B.T)
        ny, nx = near[a:b] // w, near[a:b] % w
        D[(sy[None] - ny[:, None]) ** 2 + (sx[None] - nx[:, None]) ** 2 < tau * tau] = np.inf
        j = np.argpartition(D, 2, axis=1)[:, :2]
        return (sy[j] - ny[:, None]).ravel(), (sx[j] - nx[:, None]).ravel()
    for dy, dx in _pmap(part, len(near), 500):
        np.add.at(H, (dy + h, dx + w), 1)
        np.add.at(H, (h - dy, w - dx), 1)                                          # chiều ngược lại cũng dùng được
    H = cv2.GaussianBlur(H, (0, 0), 1.2)
    out = []
    for _ in range(k):
        i = int(H.argmax())
        y, x = divmod(i, H.shape[1])
        if H[y, x] <= 0:
            break
        out.append((y - h, x - w))
        H[max(0, y - 2):y + 3, max(0, x - 2):x + 3] = 0
    return out


def _label(F, ok, hole, offs):
    """Chia vùng ở mức thô bằng lan truyền niềm tin (min-sum, quét 4 hướng). -> nhãn (h, w), -1 ngoài lỗ; None nếu không phủ hết."""
    ys, xs = np.nonzero(hole)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    H, W, K = y1 - y0, x1 - x0, len(offs)
    h, w = hole.shape
    hl = hole[y0:y1, x0:x1]
    # đệm 1 điểm: V(p, q; a, b) = |F(p+a) - F(p+b)|^2 + |F(q+a) - F(q+b)|^2
    gy, gx = np.mgrid[y0 - 1:y1 + 1, x0 - 1:x1 + 1]
    C = np.zeros((H + 2, W + 2, K, F.shape[2]), np.float32)
    V = np.zeros((H + 2, W + 2, K), bool)
    for i, (dy, dx) in enumerate(offs):
        yy, xx = gy + dy, gx + dx
        good = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
        yy, xx = np.clip(yy, 0, h - 1), np.clip(xx, 0, w - 1)
        C[:, :, i], V[:, :, i] = F[yy, xx], good & ok[yy, xx]
    if not V[1:-1, 1:-1][hl].any(1).all():
        return None
    big = 1e3
    U = np.where(V[1:-1, 1:-1], 0, big).astype(np.float32)
    U += 2e-3 * np.hypot([o[0] for o in offs], [o[1] for o in offs]).astype(np.float32) / max(H, W)      # ưu tiên lấy gần
    cy, cx = np.clip(gy, 0, h - 1), np.clip(gx, 0, w - 1)
    inimg = (gy >= 0) & (gy < h) & (gx >= 0) & (gx < w)
    kn = inimg & ok[cy, cx] & ~hole[cy, cx]
    Fk = F[cy, cx]
    dk = ((C - Fk[:, :, None]) ** 2).sum(-1)                    # lệch với ảnh thật tại chính điểm đó
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):           # điểm kề mép: phải khớp với ảnh thật bên ngoài
        s = (slice(1 + dy, H + 1 + dy), slice(1 + dx, W + 1 + dx))
        U += np.where(kn[s][..., None], np.where(V[s], 2 * dk[s], 0.05), 0)
    U[~hl] = 0
    C2 = (C ** 2).sum(-1)

    def pair(i, j):                                             # (n, K, K) giữa các điểm i và j
        r = 0
        for p in (i, j):
            c, c2 = C[p], C2[p]
            r = r + c2[:, :, None] + c2[:, None, :] - 2 * (c @ c.transpose(0, 2, 1))
        return np.maximum(r, 0) + 4e-4 * (1 - np.eye(K, dtype=np.float32))
    M = np.zeros((4, H, W, K), np.float32)                      # tin đến từ trên, dưới, trái, phải
    pv = [pair(np.s_[y, 1:-1], np.s_[y + 1, 1:-1]) for y in range(1, H)]
    ph = [pair(np.s_[1:-1, x], np.s_[1:-1, x + 1]) for x in range(1, W)]

    def send(belief, P, a, b):
        m = (belief[:, :, None] + P).min(1)
        m -= m.min(1, keepdims=True)
        return np.where((a & b)[:, None], np.minimum(m, big), 0)
    for _ in range(6):
        for y in range(H - 1):
            M[0][y + 1] = send(U[y] + M[0][y] + M[2][y] + M[3][y], pv[y], hl[y], hl[y + 1])
        for y in range(H - 1, 0, -1):
            M[1][y - 1] = send(U[y] + M[1][y] + M[2][y] + M[3][y], pv[y - 1], hl[y], hl[y - 1])
        for x in range(W - 1):
            M[2][:, x + 1] = send(U[:, x] + M[2][:, x] + M[0][:, x] + M[1][:, x], ph[x], hl[:, x], hl[:, x + 1])
        for x in range(W - 1, 0, -1):
            M[3][:, x - 1] = send(U[:, x] + M[3][:, x] + M[0][:, x] + M[1][:, x], ph[x - 1], hl[:, x], hl[:, x - 1])
    lab = np.full(hole.shape, -1, np.int32)
    b = np.where(V[1:-1, 1:-1], U + M.sum(0), np.inf)
    lab[y0:y1, x0:x1] = np.where(hl, b.argmin(-1), -1)
    return lab


def _shift_take(A, lab, offs, idx):
    """A tại x + s(nhãn) cho các điểm idx; nhãn -1 là chính nó. -> (giá trị, chỉ số nguồn, trong ảnh)"""
    h, w = lab.shape
    o = np.vstack([np.asarray(offs, np.int64).reshape(-1, 2), [[0, 0]]])
    l_ = lab.ravel()[idx] if lab.size else lab
    y, x = idx // w + o[l_, 0], idx % w + o[l_, 1]
    good = (y >= 0) & (y < h) & (x >= 0) & (x < w)
    p = np.clip(y, 0, h - 1) * w + np.clip(x, 0, w - 1)
    return A.reshape(h * w, -1)[p], p, good


def _refine(F, ok, hole, lab, offs):
    """Mức mịn hơn: chỉnh từng độ dời +-2 điểm cho khớp đường nối, rồi dời đường nối tới chỗ ít lộ."""
    h, w = hole.shape
    n4 = (1, -1, w, -w)
    okf = ok.ravel()
    FF = F.reshape(h * w, -1)
    offs = [tuple(o) for o in offs]
    inner = np.zeros(hole.shape, bool)
    inner[1:-1, 1:-1] = True
    order = np.argsort(-np.bincount(lab[hole], minlength=len(offs)))
    for li in order:                                            # 1) chỉnh độ dời của từng mảng
        seg = np.flatnonzero((lab == li) & inner)
        if not len(seg):
            continue
        ps = [seg[lab.ravel()[seg + d] != li] for d in n4]
        q = np.concatenate([p + d for p, d in zip(ps, n4)]) if sum(map(len, ps)) else np.zeros(0, np.int64)
        q = q[(lab.ravel()[q] >= 0) | okf[q]]
        if not len(q):
            continue
        if len(q) > 3000:
            q = q[:: len(q) // 3000 + 1]
        want = _shift_take(F, lab, offs, q)[0]
        best = None
        some = seg[:: max(1, len(seg) // 4000)]
        for dy in (0, -1, 1, -2, 2):
            for dx in (0, -1, 1, -2, 2):
                oy, ox = offs[li][0] + dy, offs[li][1] + dx
                ys, xs = some // w + oy, some % w + ox
                g = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
                bad = 1 - (g & okf[np.clip(ys, 0, h - 1) * w + np.clip(xs, 0, w - 1)]).mean()
                ys, xs = np.clip(q // w + oy, 0, h - 1), np.clip(q % w + ox, 0, w - 1)
                e = float(((FF[ys * w + xs] - want) ** 2).sum(1).mean()) + bad + 1e-6 * (abs(dy) + abs(dx))
                if best is None or e < best[0]:
                    best = (e, (oy, ox))
        offs[li] = best[1]
    ids = np.flatnonzero(hole)                                  # 2) điểm rơi vào chỗ không lấy được: mượn nhãn kề
    lf = lab.ravel()
    for _ in range(40):
        _, p, g = _shift_take(F, lab, offs, ids)
        bad = ids[~(g & okf[p])]
        if not len(bad):
            break
        new = lf[bad].copy()
        for d in n4:
            t = bad + d
            t = np.where((t >= 0) & (t < h * w), t, bad)
            c = lf[t]
            o = np.asarray(offs)[np.maximum(c, 0)]
            y, x = bad // w + o[:, 0], bad % w + o[:, 1]
            gd = (c >= 0) & (y >= 0) & (y < h) & (x >= 0) & (x < w)
            gd &= okf[np.clip(y, 0, h - 1) * w + np.clip(x, 0, w - 1)]
            new = np.where(gd, c, new)
        if (new == lf[bad]).all():
            return None, None
        lf[bad] = new
    else:
        return None, None
    par = (ids // w + ids % w) % 2
    inn = inner.ravel()[ids]
    for it in range(8):                                         # 3) dời đường nối (ICM hai màu, chỉ ở sát đường nối)
        ch = 0
        for c in (0, 1):
            t = ids[(par == c) & inn]
            nb = np.stack([lf[t + d] for d in n4], 1)
            t, nb = (lambda e: (t[e], nb[e]))((nb != lf[t][:, None]).any(1))
            if not len(t):
                continue
            cands = np.concatenate([lf[t][:, None], nb], 1)
            O = np.vstack([np.asarray(offs, np.int64), [[0, 0]]])

            def at(pos, lb):
                y, x = pos // w + O[lb, 0], pos % w + O[lb, 1]
                g = (y >= 0) & (y < h) & (x >= 0) & (x < w)
                p = np.clip(y, 0, h - 1) * w + np.clip(x, 0, w - 1)
                return FF[p], g & okf[p]
            ref = [(at(t, nb[:, j])[0], at(t + d, nb[:, j])[0], (nb[:, j] >= 0) | okf[t + d]) for j, d in enumerate(n4)]
            cost = np.full((len(t), 5), np.inf, np.float32)
            for k in range(5):
                lb = cands[:, k]
                a, g = at(t, lb)
                e = np.zeros(len(t), np.float32)
                for j, d in enumerate(n4):
                    b = at(t + d, lb)[0]
                    v = ((a - ref[j][0]) ** 2).sum(1) + ((b - ref[j][1]) ** 2).sum(1) + 4e-4
                    e += np.where((lb != nb[:, j]) & ref[j][2], v, 0)
                cost[:, k] = np.where(g & (lb >= 0), e, np.inf)
            j = cost.argmin(1)
            j = np.where(np.isfinite(cost[np.arange(len(t)), j]), j, 0)
            new = cands[np.arange(len(t)), j]
            ch += int((new != lf[t]).sum())
            lf[t] = new
        if ch < 3:
            break
    return lab, offs


def _relax(e, rhs, hole, n):
    """Vài vòng Jacobi có đà cho: tổng 4 kề - 4e = rhs trong lỗ, e = 0 bên ngoài."""
    kern = np.array([[0, .25, 0], [.25, 0, .25], [0, .25, 0]], np.float32)
    k = hole[..., None].astype(np.float32)
    for i in range(n):
        e = (e + (0.95 if i % 2 else 0.7) * (cv2.filter2D(e, -1, kern, borderType=cv2.BORDER_REPLICATE).reshape(e.shape) - rhs * .25 - e)) * k
    return e


def _poisson(rhs, hole):
    """Nghiệm e của phương trình Poisson trong lỗ (0 ở ngoài), nhiều mức thô -> mịn."""
    h, w = hole.shape
    if min(h, w) <= 6 or hole.sum() < 30:
        return _relax(np.zeros_like(rhs), rhs, hole, 40)
    e = _relax(np.zeros_like(rhs), rhs, hole, 4)
    lap = cv2.filter2D(e, -1, np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], np.float32), borderType=cv2.BORDER_REPLICATE).reshape(e.shape)
    res = (rhs - lap) * hole[..., None]
    sz = ((w + 1) // 2, (h + 1) // 2)
    lo = cv2.resize(res, sz, interpolation=cv2.INTER_AREA).reshape(sz[1], sz[0], -1) * 4
    hl = cv2.resize(hole.astype(np.float32), sz, interpolation=cv2.INTER_AREA) > 0.75
    if hl.any():
        e = e + cv2.resize(_poisson(lo, hl), (w, h), interpolation=cv2.INTER_LINEAR).reshape(e.shape) * hole[..., None]
    return _relax(e, rhs, hole, 8)


def _stitch(img, hole, lab, offs):
    """Chép điểm ảnh theo nhãn rồi hoà gradient: bên trong mỗi mảng giữ nguyên chi tiết, lệch sáng ở đường nối tan đều."""
    h, w = hole.shape
    ids = np.flatnonzero(hole)
    out = img.reshape(-1, 3).copy()
    out[ids] = _shift_take(img, lab, offs, ids)[0]
    comp = out.reshape(h, w, 3)
    rhs = np.zeros_like(comp)
    O = np.vstack([np.asarray(offs, np.int64), [[0, 0]]])
    flat, lf = img.reshape(-1, 3), lab.ravel()

    def grad(p, q, l_):                                         # gradient q - p đo trong ảnh nguồn của nhãn l_
        v = []
        for t in (p, q):
            y, x = np.clip(t // w + O[l_, 0], 0, h - 1), np.clip(t % w + O[l_, 1], 0, w - 1)
            v.append(flat[y * w + x])
        return v[1] - v[0]
    for step, sl_a, sl_b in ((1, np.s_[:, :-1], np.s_[:, 1:]), (w, np.s_[:-1], np.s_[1:])):
        cut = np.zeros(hole.shape, bool)
        cut[sl_a] = (lab[sl_a] != lab[sl_b])
        p = np.flatnonzero(cut)
        q = p + step
        have = out[q] - out[p]
        a, b = grad(p, q, lf[p]), grad(p, q, lf[q])
        a = np.where((lf[p] < 0)[:, None], b, a)                # phía ảnh thật: gradient lấy theo mảng chép vào
        b = np.where((lf[q] < 0)[:, None], a, b)
        r = rhs.reshape(-1, 3)
        d = np.clip((a + b) * 0.5 - have, -0.35, 0.35)          # phần gradient giả do đường nối
        np.add.at(r, p, d)
        np.add.at(r, q, -d)
    ys, xs = np.nonzero(hole)
    s = np.s_[max(0, ys.min() - 2):ys.max() + 3, max(0, xs.min() - 2):xs.max() + 3]
    e = np.zeros_like(comp)
    e[s] = _poisson(rhs[s] * hole[s][..., None], hole[s])
    return comp + e


def _shift_solve(img, hole, bad, seed=0):
    """Lấp bằng ghép mảng; None nếu ảnh không đủ chỗ lấy mẫu."""
    H, W = hole.shape
    ys, xs = np.nonzero(hole)
    f = min(1.0, 52 / max(np.ptp(ys) + 1, np.ptp(xs) + 1), 230 / max(H, W))
    scales = [f]
    while scales[-1] < 1:
        scales.append(min(1.0, scales[-1] * 2) if scales[-1] * 2 < 0.8 else 1.0)
    rng = np.random.default_rng(seed)
    lab = offs = None
    k = (~hole).astype(np.float32)
    for s in scales:
        h, w = max(8, int(round(H * s))), max(8, int(round(W * s)))
        if s < 1:
            a = cv2.resize(k, (w, h), interpolation=cv2.INTER_AREA)
            im = cv2.resize(img * k[..., None], (w, h), interpolation=cv2.INTER_AREA) / np.maximum(a, 1e-4)[..., None]
            hl = a < 0.98
            bd = cv2.resize(bad.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.02
        else:
            im, hl, bd = img, hole, bad
        ok = ~(hl | bd)
        F = _feat(np.where(hl[..., None], 0, im).astype(np.float32))
        okf = cv2.erode(ok.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0 if ok.sum() > 200 else ok
        if lab is None:
            offs = _offsets(im.astype(np.float32), ok, hl, min(44, 14 + int(hl.sum()) // 30), rng)
            yy, xx = np.nonzero(hl)
            bh, bw = np.ptp(yy) + 3, np.ptp(xx) + 3
            for m in (1.0, 1.5):                                # thêm vài độ dời đều quanh lỗ để luôn phủ hết
                offs += [(int(bh * m * u), int(bw * m * v)) for u in (-1, 0, 1) for v in (-1, 0, 1) if u or v]
            offs = [o for o in dict.fromkeys((int(a_), int(b_)) for a_, b_ in offs) if abs(o[0]) < h and abs(o[1]) < w]
            lab = _label(F, okf, hl, offs)
            if lab is None:
                return None
        else:
            ph, pw = lab.shape
            # nhãn mức trước chỉ có trong lỗ: lan ra 2 điểm rồi phóng to
            for _ in range(3):
                for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)):
                    lab = np.where(lab < 0, np.roll(lab, d, ax), lab)
            yy, xx = np.minimum(np.arange(h) * ph // h, ph - 1), np.minimum(np.arange(w) * pw // w, pw - 1)
            lab = np.where(hl, lab[yy][:, xx], -1).astype(np.int32)
            if (lab[hl] < 0).any():
                return None
            offs = [(int(round(o[0] * h / ph)), int(round(o[1] * w / pw))) for o in offs]
        lab, offs = _refine(F, okf, hl, np.ascontiguousarray(lab), offs)
        if lab is None:
            return None
    return _stitch(img, hole, lab, offs)


def fill(rgb, mask, avoid=None, seed=0, reach=1.0, work=420):
    """Lấp vùng mask (0..1) của ảnh rgb float 0..1 theo nội dung xung quanh. avoid: chỗ không được lấy mẫu.
    reach: phạm vi lấy mẫu quanh vùng (bội số cỡ vùng). -> ảnh mới (cùng cỡ)."""
    m = np.asarray(mask, np.float32)
    hole = m > 0.02
    if not hole.any():
        return rgb
    H, W = hole.shape
    ys, xs = np.flatnonzero(hole.any(1)), np.flatnonzero(hole.any(0))
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    pad = int(np.clip(max(y1 - y0, x1 - x0) * reach, 48, max(H, W)))
    for _ in range(4):                      # nới khung tới khi đủ chỗ lấy mẫu
        Y0, Y1, X0, X1 = max(0, y0 - pad), min(H, y1 + pad), max(0, x0 - pad), min(W, x1 + pad)
        hl = hole[Y0:Y1, X0:X1]
        bad = np.zeros(hl.shape, bool) if avoid is None else np.asarray(avoid[Y0:Y1, X0:X1]) > 0.5
        if (~(hl | bad)).sum() > max(400, 0.6 * hl.sum()) or (Y1 - Y0 == H and X1 - X0 == W):
            break
        pad *= 2
    reg = np.ascontiguousarray(rgb[Y0:Y1, X0:X1], np.float32)
    out = _shift_solve(reg, hl, bad, seed)
    sharp = out is not None                 # đã hoà gradient ở mép: không làm mềm mép nữa
    if out is None:                         # không đủ chỗ để chép nguyên mảng: dựng dần từ các mảng nhỏ
        out = _solve(reg, hl, bad, seed, work)
    if out is None:                         # không có gì để lấy mẫu: nội suy mịn từ mép
        out = membrane(reg, hl)
    ring = cv2.dilate(hl.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    known = reg if ring.all() else np.where(hl[..., None], out, reg)
    low = cv2.GaussianBlur(known, (0, 0), 1.2)
    k = np.clip(cv2.GaussianBlur(hl.astype(np.float32), (0, 0), 0.8) * 2, 0, 1)[..., None] * hl[..., None]
    res = np.where(hl[..., None], out, reg) if sharp else np.where(hl[..., None], out * k + low * (1 - k), reg)
    res = reg + (res - reg) * np.maximum(m[Y0:Y1, X0:X1], (m[Y0:Y1, X0:X1] > 0.98))[..., None]
    new = np.array(rgb, np.float32)
    new[Y0:Y1, X0:X1] = np.clip(res, 0, 1)
    return new


__all__ = ["fill", "membrane", "heal_from"]
