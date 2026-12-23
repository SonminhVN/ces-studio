"""Nét vẽ của tab Edit: cọ, bút chì, tẩy, clone stamp và các cọ sửa ảnh (hàn vết, dodge / burn, làm mờ...).

Sampler: ảnh nguồn để lấy mẫu (lớp đang chọn và các lớp bên dưới), dựng theo từng ô khi cần, ở độ phân giải của lớp vẽ.
Stroke:  một lần đè chuột. Vẽ lên pixel của lớp (src) hoặc mask / Quick Mask (toạ độ tài liệu).
         over=True: vẽ kết quả đè lên một lớp riêng, không đụng tới ảnh bên dưới.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from autoedit.design import compose as cp
from autoedit.engine import native
from autoedit.design import inpaint

PAINT_TOOLS = ("brush", "pencil", "eraser", "replace", "history", "clone", "heal", "spot", "bgeraser", "blurt", "sharpt",
               "smudge", "dodge", "burn", "sponge")                      # công cụ dùng con trỏ hình tròn + cỡ / độ cứng
SAMPLE_TOOLS = ("clone", "heal")                                         # cần Alt+bấm lấy mẫu
EFFECT_TOOLS = ("blurt", "sharpt", "smudge", "dodge", "burn", "sponge", "replace")   # biến đổi pixel có sẵn
LW = np.array([0.299, 0.587, 0.114], np.float32)
TIPS = ("round", "chalk", "spatter", "star")                             # đầu cọ


def apply(M, x, y):
    return M[0] * x + M[1] * y + M[2], M[3] * x + M[4] * y + M[5]


def unpremul(p):
    a = p[..., 3:4]
    return np.where(a > 1e-5, p[..., :3] / np.maximum(a, 1e-5), 0)


class Sampler:
    """Ảnh đã ghép của lớp L và mọi lớp bên dưới, theo toạ độ pixel của lớp L (premul float), dựng theo ô 512 px."""
    TILE = 512

    def __init__(self, m, L, doc=None, layers=None):
        d = (doc or m.doc).clone()
        self.d, self.layers = d, layers
        self.skip = set()
        top = next((X for X in d.layers if X.id == L.id or (X.is_group and any(c.id == L.id for c, _ in d.walk(X.children)))), None)
        if layers is None and top is not None:      # không lấy khung / chữ phía trên
            self.skip = {X.id for X in d.layers[:d.layers.index(top)]}
        self.photo, self.pk = m.sample_photo()
        self.bind(L)

    def bind(self, L):
        """Theo toạ độ pixel hiện tại của lớp L (gọi lại khi lớp vừa được nới rộng)."""
        self.M = list(L.M)
        f = math.hypot(self.M[0], self.M[3])
        self.rs = 1.0 / f
        ox, oy = self.M[2] * self.rs, self.M[5] * self.rs
        self.grid = (abs(self.M[1]) + abs(self.M[3]) < 1e-9 and abs(self.M[0] - self.M[4]) < 1e-9 and self.M[0] > 0
                     and self.rs <= 1.0001 and abs(ox - round(ox)) + abs(oy - round(oy)) < 1e-3 and cp.view_safe(self.d))
        self.o = (int(round(ox)), int(round(oy)))
        self.tiles = {}
        self.whole = None
        self.shape = L.src.shape[:2]

    def _render(self, rs, view=None):
        return cp.render(self.d, rs, self.photo, self.pk, skip=self.skip, layers=self.layers, view=view)

    def get(self, x0, y0, x1, y1):
        out = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
        if not self.grid:                           # lớp xoay / nghiêng: dựng cả tài liệu rồi nắn về lớp
            if self.whole is None:
                rs = min(1.0, self.rs)
                A = np.array([[v * rs for v in self.M[0:3]], [v * rs for v in self.M[3:6]]], np.float64)
                self.whole = cv2.warpAffine(self._render(rs), A, self.shape[::-1], flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
            h, w = self.shape
            a, b, c, d = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
            if c > a and d > b:
                out[b - y0:d - y0, a - x0:c - x0] = self.whole[b:d, a:c]
            return out
        T = self.TILE
        for ty in range(y0 // T, (y1 - 1) // T + 1):
            for tx in range(x0 // T, (x1 - 1) // T + 1):
                t = self.tiles.get((tx, ty))
                if t is None:
                    t = self.tiles[(tx, ty)] = self._render(self.rs, (tx * T + self.o[0], ty * T + self.o[1], T, T))
                a, b, c, d = max(x0, tx * T), max(y0, ty * T), min(x1, (tx + 1) * T), min(y1, (ty + 1) * T)
                out[b - y0:d - y0, a - x0:c - x0] = t[b - ty * T:d - ty * T, a - tx * T:c - tx * T]
        return out


def expand_to_doc(L, doc, cap=48e6):
    """Nới ảnh của lớp cho phủ kín tài liệu để vẽ ra ngoài khung cũ (lớp không xoay). -> đã nới hay chưa."""
    M = L.M
    if abs(M[1]) + abs(M[3]) > 1e-9 or M[0] <= 0 or M[4] <= 0:
        return False
    h, w = L.src.shape[:2]
    x0, y0 = min(0, int(math.floor(-M[2] / M[0]))), min(0, int(math.floor(-M[5] / M[4])))
    x1, y1 = max(w, int(math.ceil((doc.w - M[2]) / M[0]))), max(h, int(math.ceil((doc.h - M[5]) / M[4])))
    if (x0, y0, x1, y1) == (0, 0, w, h) or (x1 - x0) * (y1 - y0) > cap:
        return False
    src = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    src[-y0:h - y0, -x0:w - x0] = L.src
    L.src = src
    L.M = [M[0], 0.0, M[2] + x0 * M[0], 0.0, M[4], M[5] + y0 * M[4]]
    return True


def trim_layer(L):
    """Cắt bớt phần trong suốt quanh lớp (nhẹ bộ nhớ, file nhỏ)."""
    a = L.src[..., 3]
    ys, xs = np.flatnonzero(a.any(1)), np.flatnonzero(a.any(0))
    if not len(ys):
        return
    x0, x1, y0, y1 = int(xs[0]), int(xs[-1]) + 1, int(ys[0]), int(ys[-1]) + 1
    if (x1 - x0) * (y1 - y0) < 0.95 * a.size:
        L.src = L.src[y0:y1, x0:x1].copy()
        M = L.M
        L.M = [M[0], M[1], M[0] * x0 + M[1] * y0 + M[2], M[3], M[4], M[3] * x0 + M[4] * y0 + M[5]]


def heal_region(D, S, mask):
    """D, S: premul (h, w, 4) cùng khung; mask 0..1. -> rgb: chi tiết của S, tông màu theo mép của D."""
    return inpaint.heal_from(unpremul(D), unpremul(S), mask, soft=np.ones_like(mask))


def best_offset(rgb, hole, r):
    """Tìm chỗ lân cận hợp nhất để vá (Proximity Match) -> (dx, dy)."""
    h, w = hole.shape
    k = np.ones((3, 3), np.uint8)
    ring = (cv2.dilate(hole.astype(np.uint8), k, iterations=max(2, int(r * 0.25))) > 0) & ~hole
    if not ring.any():
        return 0, 0
    ys, xs = np.nonzero(ring)
    st = max(1, len(ys) // 1500)
    ys, xs = ys[::st], xs[::st]
    best, off = 1e9, (0, 0)
    for q in (2.2, 3.0, 3.8):
        for i in range(12):
            dx, dy = int(round(math.cos(i * math.pi / 6) * r * q)), int(round(math.sin(i * math.pi / 6) * r * q))
            y, x = ys + dy, xs + dx
            ok = (y >= 0) & (y < h) & (x >= 0) & (x < w)
            if ok.mean() < 0.99:
                continue
            d = rgb[y, x] - rgb[ys, xs]
            e = float((d - d.mean(0)).std() + 0.25 * np.abs(d.mean(0)).mean())
            if e < best:
                best, off = e, (dx, dy)
    return off


class Stroke:
    def __init__(self, m, L, target, tool, o, color, offset=None, sampler=None, over=False, bg=(255, 255, 255)):
        self.m, self.L, self.target, self.tool, self.o, self.over = m, L, target, tool, o, over
        doc = m.doc
        self.before = (L.src, list(L.M), dict(L.mask) if L.mask else None)
        self.grown = False
        if target == "mask":
            mk = L.mask
            full = cp._mask_region(mk, 1.0, 0, 0, doc.w, doc.h)
            L.mask = {**mk, "img": (full * 255 + 0.5).astype(np.uint8), "x": 0, "y": 0}
            self.buf = L.mask["img"]
            self.orig = self.buf.copy()
            self.Minv = [1, 0, 0, 0, 1, 0]
        else:
            self.grown = tool not in ("eraser", "bgeraser") and not L.lock_alpha and expand_to_doc(L, doc)
            if self.grown and sampler is not None:
                sampler.bind(L)
            self.orig = L.src
            L.src = L.src.copy()
            self.buf = L.src
            self.Minv = cp.mat_inv(L.M)
        self.k = math.hypot(self.Minv[0], self.Minv[3])         # px đích / px tài liệu
        self.r = max(0.5, o["size"] * self.k / 2)
        self.hard, self.op, self.flow = o.get("hard", 70) / 100.0, o.get("op", 100) / 100.0, o.get("flow", 100) / 100.0
        self.strength = o.get("strength", 50) / 100.0
        self.color = np.array(color[:3], np.float32) / 255.0
        self.bg = np.array(bg[:3], np.float32) / 255.0
        self.gray = float(np.dot(self.color, LW))
        h, w = self.buf.shape[:2]
        self.acc = np.zeros((h, w), np.float32)
        self.sel = None
        if m.sel is not None and L is not getattr(m, "qm", None):
            if (h, w) == m.sel.shape and (target == "mask" or L.M == [1, 0, 0, 0, 1, 0]):
                self.sel = m.sel
            else:
                self.sel = cv2.warpAffine(m.sel, np.array([L.M[0:3], L.M[3:6]], np.float64), (w, h),
                                          flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
        self.sampler = sampler
        self.off = None
        if offset is not None:
            self.off = (int(round(self.Minv[0] * offset[0] + self.Minv[1] * offset[1])),
                        int(round(self.Minv[3] * offset[0] + self.Minv[4] * offset[1])))
        self.rr = int(math.ceil(self.r))
        self.last = None
        self.box = None
        self.fresh = None                  # phần vừa đổi từ lần take_dirty() trước
        self.carry = None                  # màu cọ đang kéo theo (Smudge)
        self.pick = None                   # màu mẫu dưới tâm cọ (Background Eraser, Color Replacement)
        self._k = None
        self._rng = np.random.default_rng(1)

    # ------------------------------------------------------------ hình đầu cọ
    def _kernel(self):
        if self._k is None:
            rr = self.rr
            yy, xx = np.mgrid[-rr:rr + 1, -rr:rr + 1].astype(np.float32)
            dist = np.sqrt(xx * xx + yy * yy)
            tip = self.o.get("tip", "round")
            if tip == "star":
                ang = np.arctan2(yy, xx)
                dist = dist * (1 + 0.9 * np.abs(np.sin(ang * 2.5)))
            if self.tool == "pencil":
                k = (dist <= max(0.5, self.r)).astype(np.float32)
            else:
                inner = self.r * min(0.99, self.hard)
                k = np.clip((self.r - dist) / max(1.0 if self.r > 1.5 else 0.5, self.r - inner), 0, 1)
                k = k * k * (3 - 2 * k)
            if tip in ("chalk", "spatter"):
                n = np.random.default_rng(7).random(k.shape).astype(np.float32)
                g = max(0.6, self.r / (14 if tip == "chalk" else 6))
                n = cv2.GaussianBlur(n, (0, 0), g)
                n = (n - n.min()) / max(1e-6, float(np.ptp(n)))
                k = k * np.clip((n - (0.42 if tip == "chalk" else 0.55)) * 9, 0, 1)
            self._k = k
        return self._k

    # ------------------------------------------------------------ đọc ảnh
    def _orig(self, X0, Y0, X1, Y1):
        return self.orig[Y0:Y1, X0:X1].astype(np.float32) * (1 / 255.0)

    def _source(self, X0, Y0, X1, Y1):
        """Ảnh nền để biến đổi (premul RGBA): ghép các lớp nếu vẽ đè sang lớp riêng, không thì chính lớp này."""
        if self.over and self.sampler is not None:
            return self.sampler.get(X0, Y0, X1, Y1)
        h, w = self.orig.shape[:2]
        a, b, c, d = max(0, X0), max(0, Y0), min(w, X1), min(h, Y1)
        o = self._orig(a, b, c, d)
        if o.ndim == 2:
            o = np.dstack([o, o, o, np.ones_like(o)])
        else:
            o[..., :3] *= o[..., 3:4]
        if (a, b, c, d) != (X0, Y0, X1, Y1):
            o = cv2.copyMakeBorder(o, b - Y0, Y1 - d, a - X0, X1 - c, cv2.BORDER_REPLICATE)
        return o

    def _effect(self, X0, Y0, X1, Y1):
        """Ảnh sau khi biến đổi trong khung (premul RGBA)."""
        t = self.tool
        if t == "smudge":
            return self.work[Y0:Y1, X0:X1]
        if t in ("blurt", "sharpt"):
            sg = max(0.7, min(12.0, self.r * 0.12)) * (0.5 + self.strength)
            p = int(sg * 3) + 2
            S = self._source(X0 - p, Y0 - p, X1 + p, Y1 + p)
            B = cv2.GaussianBlur(S, (0, 0), sg)
            if t == "sharpt":
                B = np.clip(S + (S - cv2.GaussianBlur(S, (0, 0), 1.2)) * (0.4 + 1.6 * self.strength), 0, S[..., 3:4])
                B[..., 3] = S[..., 3]
            return B[p:-p, p:-p]
        S = self._source(X0, Y0, X1, Y1)
        c, a = unpremul(S), S[..., 3:4]
        e = self.strength
        if t in ("dodge", "burn"):
            rg = int(self.o.get("range", 1))
            L = (c @ LW)[..., None]
            w = np.clip(1 - L * 2.2, 0, 1) if rg == 0 else np.clip(L * 2.2 - 1.2, 0, 1) if rg == 2 else np.clip(4 * L * (1 - L), 0, 1) ** 0.5
            w = w * e
            c2 = (1 - (1 - c) ** (1 + w * 0.9)) if t == "dodge" else c ** (1 + w * 0.9)
            if rg == 2 and t == "burn":
                c2 = c * (1 - w * 0.35)
            if rg == 0 and t == "dodge":
                c2 = c + (1 - c) * w * 0.35
            if self.o.get("protect", True):            # giữ sắc màu, tránh cháy bệt
                L2 = (c2 @ LW)[..., None]
                c2 = 0.5 * c2 + 0.5 * np.clip(c * (L2 / np.maximum(L, 0.02)), 0, 1)
        elif t == "sponge":
            L = (c @ LW)[..., None]
            f = 1 + e if int(self.o.get("mode", 0)) else 1 - e
            c2 = np.clip(L + (c - L) * f, 0, 1)
        else:                                          # replace: thay màu, giữ sáng tối
            md = ("color", "hue", "saturation", "luminosity")[int(self.o.get("mode", 0))]
            c2 = np.clip(cp.blend_fn(md, c, np.broadcast_to(self.color, c.shape)), 0, 1)
        return np.dstack([c2 * a, a[..., 0]])

    # ------------------------------------------------------------ chấm cọ
    def dab(self, x, y):
        h, w = self.buf.shape[:2]
        if self.o.get("scatter"):
            s = self.o["scatter"] / 100.0 * self.r * 2
            x, y = x + self._rng.uniform(-s, s), y + self._rng.uniform(-s, s)
        cx, cy, rr = int(round(x)), int(round(y)), self.rr
        x0, y0, x1, y1 = cx - rr, cy - rr, cx + rr + 1, cy + rr + 1
        X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if X1 <= X0 or Y1 <= Y0:
            return None
        k = self._kernel()
        if self.o.get("tip") in ("chalk", "spatter", "star"):
            k = np.rot90(k, int(self._rng.integers(0, 4)))
        k = k[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
        if self.sel is not None:
            k = k * (self.sel[Y0:Y1, X0:X1] * (1 / 255.0)).astype(np.float32)
        if self.tool in ("bgeraser", "replace") and self.target != "mask":
            S = unpremul(self._source(X0, Y0, X1, Y1))
            if self.pick is None or int(self.o.get("sampling", 0)) == 0:
                py, px = min(max(cy, Y0), Y1 - 1) - Y0, min(max(cx, X0), X1 - 1) - X0
                self.pick = S[max(0, py - 1):py + 2, max(0, px - 1):px + 2].reshape(-1, 3).mean(0)
            t = max(1.0, self.o.get("tol", 30) * 2.55) / 255.0
            k = k * np.clip((t * 1.25 - np.abs(S - self.pick).max(-1)) / (t * 0.25 + 0.01), 0, 1)
        if self.tool == "smudge":
            self._smudge(cx, cy, x0, y0, x1, y1, X0, Y0, X1, Y1, k)
        reg = self.acc[Y0:Y1, X0:X1]
        if self.flow < 0.995:
            reg += (1 - reg) * k * self.flow
        else:
            np.maximum(reg, k, out=reg)
        return X0, Y0, X1, Y1

    def _smudge(self, cx, cy, x0, y0, x1, y1, X0, Y0, X1, Y1, k):
        if self.carry is None:
            self.work = np.zeros(self.buf.shape[:2] + (4,), np.float32)
            self.have = np.zeros(self.buf.shape[:2], bool)
        hv = self.have[Y0:Y1, X0:X1]
        W = self.work[Y0:Y1, X0:X1]
        if not hv.all():
            S = self._source(X0, Y0, X1, Y1)
            W[~hv] = S[~hv]
            hv[:] = True
        if self.carry is None:
            self.carry = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
            self.carry[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] = W
            if self.o.get("finger"):
                self.carry[:] = np.append(self.color, 1.0)
        c = self.carry[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
        W += (c - W) * (k * min(0.98, self.strength))[..., None]
        c[:] = W

    def _update(self, X0, Y0, X1, Y1):
        s = (slice(Y0, Y1), slice(X0, X1))
        a = self.acc[s] * self.op
        t = self.tool
        if self.target == "mask":
            o = self._orig(X0, Y0, X1, Y1)
            if t in EFFECT_TOOLS and t != "replace":
                v = self._effect(X0, Y0, X1, Y1)[..., 0]
            else:
                v = 0.0 if t == "eraser" else self.gray
            self.buf[s] = np.clip((o + (v - o) * a) * 255 + 0.5, 0, 255).astype(np.uint8)
            return
        if self._native(s, t):
            return
        o = self._orig(X0, Y0, X1, Y1)
        oa = o[..., 3]
        A = a[..., None]
        if t in ("eraser", "bgeraser"):
            if self.L.lock_alpha:
                rgb, na = o[..., :3] + (self.bg - o[..., :3]) * A, oa
            else:
                rgb, na = o[..., :3], oa * (1 - a)
            self.buf[s] = np.clip(np.dstack([rgb, na]) * 255 + 0.5, 0, 255).astype(np.uint8)
            return
        if t == "spot":                                # đang tô: chỉ phủ vệt tối, xử lý khi nhả chuột
            src = np.dstack([np.zeros(a.shape + (3,), np.float32), np.full_like(a, 0.4)])
        elif t in SAMPLE_TOOLS:
            ox, oy = self.off
            src = self.sampler.get(X0 + ox, Y0 + oy, X1 + ox, Y1 + oy)
        elif t in EFFECT_TOOLS or t == "history":
            src = self.sampler.get(X0, Y0, X1, Y1) if t == "history" else self._effect(X0, Y0, X1, Y1)
            if not self.over:                          # thay pixel tại chỗ
                P = np.dstack([o[..., :3] * oa[..., None], oa])
                P += (src - P) * A
                if t not in ("history", "smudge", "blurt") or self.L.lock_alpha:
                    P[..., :3] = unpremul(P) * oa[..., None]
                    P[..., 3] = oa
                self._write(s, P)
                return
        else:
            c = np.broadcast_to(self.color, a.shape + (3,))
            md = self.o.get("mode", "normal")
            if md not in ("normal", "dissolve", "pass"):
                c = c * (1 - oa[..., None]) + np.clip(cp.blend_fn(md, o[..., :3], c), 0, 1) * oa[..., None]
            src = np.dstack([c, np.ones_like(a)])
        sa = src[..., 3] * a
        if self.L.lock_alpha:
            P = np.dstack([(o[..., :3] * (1 - sa[..., None]) + src[..., :3] * A) * oa[..., None], oa])
        else:
            P = np.dstack([o[..., :3] * oa[..., None] * (1 - sa[..., None]) + src[..., :3] * A, oa + sa - oa * sa])
        self._write(s, P)

    def _native(self, s, t):
        """Cọ thường và tẩy: để thư viện Rust làm. -> False: dùng bản numpy."""
        lock = self.L.lock_alpha
        if t in ("eraser", "bgeraser"):
            kind, col = (3, self.bg) if lock else (2, self.bg)
        elif t in ("brush", "pencil") and self.o.get("mode", "normal") in ("normal", "dissolve", "pass"):
            kind, col = int(lock), self.color
        else:
            return False
        return native.brush(self.orig[s], self.buf[s], self.acc[s], col, self.op, kind)

    def _write(self, s, P):
        self.buf[s] = np.clip(np.dstack([unpremul(P), P[..., 3]]) * 255 + 0.5, 0, 255).astype(np.uint8)

    def to(self, dx, dy):
        """Điểm mới (toạ độ tài liệu)."""
        x, y = apply(self.Minv, dx, dy)
        pts = [(x, y)]
        if self.last is not None:
            lx, ly = self.last
            d = math.hypot(x - lx, y - ly)
            sp = self.o.get("spacing", 0) / 100.0 or (0.12 if self.tool == "smudge" or self.flow < 0.995 else 0.25)
            step = max(1.0, self.r * (sp if sp <= 0.3 else sp * 2))
            n = int(d / step)
            if not n:
                return
            pts = [(lx + (x - lx) * i * step / d, ly + (y - ly) * i * step / d) for i in range(1, n + 1)]
        box = None
        for px, py in pts:
            b = self.dab(px, py)
            if b:
                box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
        self.last = pts[-1]
        if box:
            self.box = box if self.box is None else (min(box[0], self.box[0]), min(box[1], self.box[1]),
                                                     max(box[2], self.box[2]), max(box[3], self.box[3]))
            self.fresh = box if self.fresh is None else (min(box[0], self.fresh[0]), min(box[1], self.fresh[1]),
                                                         max(box[2], self.fresh[2]), max(box[3], self.fresh[3]))
            self._update(*box)
            self.L.touch()

    def take_dirty(self):
        """Khung (toạ độ tài liệu) vừa bị nét này đổi kể từ lần hỏi trước, hoặc None."""
        b, self.fresh = self.fresh, None
        if b is None or self.target == "mask":
            return b
        c = [apply(self.L.M, x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]
        xs, ys = [q[0] for q in c], [q[1] for q in c]
        return min(xs), min(ys), max(xs), max(ys)

    # ------------------------------------------------------------ kết thúc
    def _heal(self):
        """Healing Brush / Spot Healing: tính lại cả vùng đã tô khi nhả chuột."""
        X0, Y0, X1, Y1 = self.box
        h, w = self.buf.shape[:2]
        m = self.acc[Y0:Y1, X0:X1]
        if self.tool == "heal":
            p = 6
            Y0, X0, Y1, X1 = Y0 - p, X0 - p, Y1 + p, X1 + p
            m = cv2.copyMakeBorder(m, p, p, p, p, cv2.BORDER_CONSTANT)
            ox, oy = self.off
            rgb = heal_region(self.sampler.get(X0, Y0, X1, Y1), self.sampler.get(X0 + ox, Y0 + oy, X1 + ox, Y1 + oy), m)
            a = m
        else:
            p = int(max(48, 1.3 * max(X1 - X0, Y1 - Y0)))
            X0, Y0, X1, Y1 = max(0, X0 - p), max(0, Y0 - p), min(w, X1 + p), min(h, Y1 + p)
            m = self.acc[Y0:Y1, X0:X1]
            D = self.sampler.get(X0, Y0, X1, Y1)
            base, hole = unpremul(D), m > 0.02
            void = D[..., 3] < 0.5
            if int(self.o.get("mode", 0)) == 1:
                dx, dy = best_offset(base, hole, self.r)
                T = np.array([[1, 0, -dx], [0, 1, -dy]], np.float64)
                src = cv2.warpAffine(base, T, (base.shape[1], base.shape[0]), borderMode=cv2.BORDER_REFLECT)
                rgb = inpaint.heal_from(base, src, hole.astype(np.float32))
            else:
                rgb = inpaint.fill(base, hole.astype(np.float32), avoid=void, reach=1.3)
            a = np.clip(m * 1.6, 0, 1)
        a0, b0, a1, b1 = max(0, X0), max(0, Y0), min(w, X1), min(h, Y1)
        r = (slice(b0 - Y0, b1 - Y0), slice(a0 - X0, a1 - X0))
        a, rgb = a[r] * self.op, rgb[r]
        o = self._orig(a0, b0, a1, b1)
        oa = o[..., 3]
        na = oa if self.L.lock_alpha or not self.over else oa + a - oa * a
        P = o[..., :3] * oa[..., None] * (1 - a[..., None]) + rgb * (a * (oa if na is oa else 1))[..., None]
        self._write((slice(b0, b1), slice(a0, a1)), np.dstack([P, na]))

    def finish(self):
        if self.target == "mask":
            self.L.mask = cp._trim_mask(self.L.mask)
        else:
            if self.tool in ("heal", "spot") and self.box is not None:
                self._heal()
            if self.grown or self.over:
                trim_layer(self.L)
        self.L.touch()

    def cancel(self):
        self.L.src, self.L.M, mk = self.before
        self.L.mask = mk
        self.L.touch()


__all__ = ["Stroke", "Sampler", "PAINT_TOOLS", "SAMPLE_TOOLS", "EFFECT_TOOLS", "TIPS", "apply", "expand_to_doc", "trim_layer",
           "unpremul", "heal_region"]
