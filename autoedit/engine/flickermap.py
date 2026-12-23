"""Nháy đèn khi sân có nhiều đèn lệch pha: mỗi vùng ảnh sáng tối, ngả màu một kiểu, mô hình theo hàng (flicker.py) không tả được.

Cách làm: dò chuyển động giữa các ảnh gần nhau của loạt trên bản đã chuẩn hoá tương phản (nên đổi sáng không làm lệch),
đưa các ảnh về cùng toạ độ, so từng điểm với mức trung bình của cả loạt, rồi làm mượt có giữ biên sáng tối.
Kết quả là bản đồ EV nhỏ cho từng kênh màu, nén JPEG khoảng 4 KB, lưu ở fix["map"]."""
from __future__ import annotations

import base64

import cv2
import numpy as np

from autoedit import quiet
from autoedit.engine import core

LUM = np.float32([.2126, .7152, .0722])
LOG = np.log2(core.srgb_to_linear(np.arange(256, dtype=np.float32) / 255) + 1e-3).astype(np.float32)
NEAR = 3                    # so mỗi ảnh với tối đa 3 ảnh trước và 3 ảnh sau
LIMIT = 2.2                 # chênh quá mức này (EV) là vật khác, không phải nháy đèn
SPAN = 5.0                  # khoảng EV của bản đồ nén: -2,5..2,5
BINS = 9                    # số nấc sáng của lưới song phương (log2 từ -9 tới 0)


# ------------------------------------------------------------------ canh hai ảnh
def overlap(a, b, dx, dy):
    """Phần chung của a và b khi b lệch (dx, dy) so với a."""
    h, w = a.shape[:2]
    return (a[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)],
            b[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)])


def shift(a, b):
    """Độ lệch (dx, dy) để b khớp a, và độ tin cậy 0..1."""
    def prep(m):
        g = cv2.cvtColor(m["small"], cv2.COLOR_RGB2GRAY).astype(np.float32)
        g = cv2.GaussianBlur(np.log1p(g), (0, 0), 1.0)
        g = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
        return np.minimum(g, np.percentile(g, 97))
    ga, gb = prep(a), prep(b)
    win = cv2.createHanningWindow(ga.shape[::-1], cv2.CV_32F)
    (dx, dy), _r = cv2.phaseCorrelate(ga, gb, win)
    dx, dy = int(round(dx)), int(round(dy))
    best = (0, 0, 0.0)
    for sx, sy in {(dx, dy), (0, 0)}:
        pa, pb = overlap(ga, gb, sx, sy)
        if pa.size > .35 * ga.size:
            c = float(np.corrcoef(pa.ravel(), pb.ravel())[0, 1])
            if c > best[2]:
                best = (sx, sy, c)
    return best


def _blur(v, sx, sy=0):
    return cv2.GaussianBlur(v, (0, 0), sx, sigmaY=sy or sx)


def _prep(m):
    lg = cv2.LUT(m["small"], LOG)
    g = lg @ LUM
    d = g - _blur(g, 5)
    s = np.sqrt(_blur(d * d, 7))
    n, peak = d / (s + .12), m["small"].max(axis=2)
    return {"lg": lg, "lum": g, "n": n, "s": s, "ok": ((peak > 16) & (peak < 247)).astype(np.float32),
            "u8": np.clip(n * 40 + 128, 0, 255).astype(np.uint8)}


def _match(a, b, start, dis):
    """Chuyển động từ a sang b -> (bản đồ toạ độ, độ tin 0..1 của từng điểm)."""
    h, w = a["n"].shape
    f = np.empty((h, w, 2), np.float32)
    f[...] = start
    f = dis.calc(a["u8"], b["u8"], f)
    f[..., 0] += np.arange(w, dtype=np.float32)
    f[..., 1] += np.arange(h, dtype=np.float32)[:, None]

    def at(v, out=0):
        return cv2.remap(v, f, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=out)
    nb = at(b["n"])
    ncc = _blur(a["n"] * nb, 4) / np.sqrt(_blur(a["n"] ** 2, 4) * _blur(nb ** 2, 4) + 1e-3)
    flat = np.clip(1.5 - np.maximum(a["s"], at(b["s"], 9)) / .12, 0, 1) * .35       # tường trơn: không có nét để khớp, vẫn dùng được
    return f, np.maximum(np.clip((ncc - .35) / .4, 0, 1), flat) * a["ok"] * (at(b["ok"]) > .99)


def _smooth(d, c, lum):
    """Trung bình có trọng số c, giữ biên theo độ sáng (lưới song phương, tính ở cỡ 1/4); chỗ thiếu số đo lấy theo các điểm
    cùng hàng."""
    h, w = c.shape
    small = (max(8, w // 4), max(8, h // 4))
    t = (np.clip(lum, -9, 0) + 9) / 9 * (BINS - 1)
    dc = np.dstack([d * c[..., None], c])
    wide = cv2.resize(_blur(cv2.resize(dc, small, interpolation=cv2.INTER_AREA), 10, 3.5), (w, h))
    acc = .06 * wide
    for k in range(BINS):
        near = np.abs(t - k).astype(np.float32)
        part = cv2.resize(dc * np.maximum(0, 1 - near / 1.6)[..., None], small, interpolation=cv2.INTER_AREA)
        acc += np.maximum(0, 1 - near)[..., None] * cv2.resize(_blur(part, 1.75), (w, h))
    return acc[..., :3] / (acc[..., 3:] + 1e-4)


class Burst:
    """Một loạt chụp đã canh nhau. solve(base) -> [(bản đồ EV, độ tin) | None] từng ảnh; base: phần đã khử trước (EV)."""

    def __init__(self, ms):
        self.p, self.link = [_prep(m) for m in ms], {}
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        for i, a in enumerate(self.p):
            for j in range(i + 1, min(len(ms), i + NEAR + 1)):
                if ms[i]["small"].shape != ms[j]["small"].shape or ms[i]["ax"] != ms[j]["ax"]:
                    continue
                quiet.wait()                           # đang kéo thanh, lật ảnh: nhường CPU
                dx, dy, c = shift(ms[i], ms[j])
                if c > .2:
                    self.link[i, j] = _match(a, self.p[j], (dx, dy), dis)
                    self.link[j, i] = _match(self.p[j], a, (-dx, -dy), dis)

    def solve(self, base=None, rounds=3):
        n = len(self.p)
        cur = [np.exp2(p["lg"] - (0 if base is None or base[i] is None else base[i])) for i, p in enumerate(self.p)]
        out = [None] * n
        for _ in range(rounds):                        # mỗi ảnh chỉ so với vài ảnh gần nó: lặp để cả loạt về chung một mức
            step = []
            for i in range(n):
                quiet.wait()
                step.append(self._against(i, cur))
            for i, s in enumerate(step):
                if s:
                    cur[i] = cur[i] * np.exp2(-s[0])
                    out[i] = (s[0] + (out[i][0] if out[i] else 0), s[1])
        return out

    def _against(self, i, cur):
        """Ảnh i lệch bao nhiêu EV so với trung bình của nó và các ảnh gần. cur: ảnh tuyến tính hiện có của cả loạt."""
        a, near = self.p[i], [j for j in range(len(self.p)) if (i, j) in self.link]
        if not near:
            return None
        me, top = cur[i], 2 ** LIMIT
        total, conf = me * a["ok"][..., None], np.zeros_like(a["ok"])
        for j in near:
            f, c = self.link[i, j]
            v = cv2.remap(cur[j], f, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            c = c * ((v < me * top) & (me < v * top)).all(axis=2)
            total += v * c[..., None]
            conf += c
        mean = total / (conf + a["ok"] + 1e-6)[..., None]
        conf = np.minimum(conf / min(3, len(near)), 1)
        d = np.where(conf[..., None] > 0, np.clip(np.log2(me / (mean + 1e-6) + 1e-6), -LIMIT, LIMIT), 0).astype(np.float32)
        return _smooth(d, conf, a["lum"]), conf


def strength(m, conf):
    """-> (mức lệch EV, phần vùng so được bị lệch rõ). Nháy đèn làm lệch cả mảng lớn, còn người và vật di chuyển chỉ làm lệch
    vài mẩu nhỏ, làm mượt thì tự triệt tiêu."""
    ok = conf > .5
    if ok.mean() < .1:
        return 0.0, 0.0
    v, w = m @ LUM, ok.astype(np.float32)
    wide = np.abs(_blur(v * w, 25) / (_blur(w, 25) + 1e-3))[ok]
    return float(np.percentile(wide, 85)), float((np.abs(v[ok]) > .2).mean())


# ------------------------------------------------------------------ nén / giải nén
def pack(d):
    x = cv2.resize(d, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    x = (np.clip(x / SPAN + .5, 0, 1) * 255 + .5).astype(np.uint8)
    ok, b = cv2.imencode(".jpg", x, [cv2.IMWRITE_JPEG_QUALITY, 90, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
    return base64.b64encode(b).decode("ascii") if ok else ""


def unpack(text):
    """-> bản đồ EV nhỏ (h, w, 3) theo hướng đọc cảm biến."""
    x = cv2.imdecode(np.frombuffer(base64.b64decode(text), np.uint8), cv2.IMREAD_COLOR)
    return (x.astype(np.float32) / 255 - .5) * SPAN
