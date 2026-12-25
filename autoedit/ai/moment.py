"""Nhận khoảnh khắc của ảnh bóng đá, futsal: tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, bên lề, khán giả, đang chờ bóng.

Học từ hai album futsal người dùng chọn (586 ảnh) cộng ảnh gốc sân đêm, album sân cỏ và một giải chạy bộ (để biết thế nào là không phải
bóng đá). Mỗi ảnh được đo hai phần:
  - nhìn chung: 1280 số của mô hình nhận cảnh (engine/ai_scene.py);
  - số đo hình học (measure): có mấy người, đứng gần nhau không, áo khác màu không, bóng ở đâu so với người chính, tay giơ cao,
    chân dang rộng... Màu ảnh không dính vào phần này nên ảnh gốc và ảnh đã chỉnh cho kết quả gần như nhau.
Một phép nhân ma trận đổi các số đó ra xác suất từng loại (models/moment.npz). Để riêng từng trận ra mà thử thì hành động và ảnh đứng
yên được tách đúng với AUC 0,98 / 0,97 / 1,00 / 0,81 (trận cuối là ảnh gốc sân đêm, nhiều pha ở xa)."""
from __future__ import annotations

import os

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import people, pose
from autoedit.engine import ai_scene, core

VERSION = 1
MODEL = paths.model("moment.npz")
# mã, tên, giá trị của khoảnh khắc (0..1), phần của loại này khi chọn N ảnh (theo tỉ lệ trong hai album mẫu, bớt ảnh đứng chờ)
KINDS = (("duel", "Tranh bóng", 1.0, .17), ("ball", "Xử lý bóng", .8, .26), ("keeper", "Thủ môn", .75, .10), ("joy", "Ăn mừng, cảm xúc", 1.0, .08),
         ("ritual", "Đội hình, nghi thức", .45, .15), ("side", "Bên lề", .3, .10), ("crowd", "Khán giả, toàn cảnh", .35, .07), ("wait", "Không bóng", .1, .07),
         ("other", "Không phải bóng đá", .4, 0.0))
NAMES = {k: name for k, name, *_ in KINDS}
WORTH = np.float32([w for *_, w, _ in KINDS])
SHARE = {k: s for k, *_, s in KINDS}
BALL = 32                       # lớp "sports ball" của COCO
SEEN = .06                      # bóng nhỏ và nhoè nên lấy cả khung điểm thấp, cỡ bóng so với người lọc bớt sau
BALL_SIZE = .125                # bóng cao khoảng 1/8 người
MATE = .55                      # người cao từ bấy nhiêu lần người chính trở lên là đang ở cùng khoảng cách
SOME = 4                        # đo dáng nhiều nhất bấy nhiêu người
FACES = 1000                    # tìm mặt trên bản có cạnh dài này
_net = None


def available():
    return os.path.exists(MODEL) and people.available() and os.path.exists(pose.MODEL)


def _objects(rgb):
    """-> (người, bóng), mỗi dòng: điểm, x, y, w, h theo phần của ảnh."""
    raw, r = people.forward(rgb)
    H, W = rgb.shape[:2]
    out = []
    for cls, conf in ((0, .35), (BALL, SEEN)):
        b, s = people.boxes(raw, r, cls, conf)
        out.append(np.c_[s, b / [W, H, W, H]].astype(np.float32).reshape(-1, 5))
    return out


def _lead(pp):
    return int(np.argmax(pp[:, 3] * pp[:, 4] * (1 - .5 * np.abs(pp[:, 1] + pp[:, 3] / 2 - .5))))


def _near(pp, W, H):
    """Ô vuông quanh người chính, đủ rộng để thấy người đứng sát và bóng dưới chân. -> x, y, cạnh (px)."""
    if not len(pp):
        s = min(W, H)
        return (W - s) // 2, (H - s) // 2, s
    _c, x, y, w, h = pp[_lead(pp)]
    s = int(np.clip(1.45 * max(h * H, w * W), .3 * H, min(W, H)))
    return int(np.clip((x + w / 2) * W - s / 2, 0, W - s)), int(np.clip((y + h * .55) * H - s / 2, 0, H - s)), s


def _body(rgb, box):
    """Dáng một người (9 số) và màu áo (Lab 0..255)."""
    H, W = rgb.shape[:2]
    x, y, w, h = box * [W, H, W, H]
    p, sure, *_ = pose._look(rgb, (x + w / 2, y + h / 2), .6 * max(w, h), 0)
    p = p[:, :2]
    chest, hips = (p[pose.L_SHO] + p[pose.R_SHO]) / 2, (p[pose.L_HIP] + p[pose.R_HIP]) / 2
    up = [(p[s][1] - p[a][1]) / h for s, a in ((pose.L_SHO, pose.L_WRI), (pose.R_SHO, pose.R_WRI))]            # tay cao hơn vai bao nhiêu
    wrists, feet = p[[pose.L_WRI, pose.R_WRI]], p[[pose.L_ANK, pose.R_ANK]]
    v = [sure, max(up), min(up), abs(wrists[0, 0] - wrists[1, 0]) / h, abs(feet[0, 0] - feet[1, 0]) / h, abs(feet[0, 1] - feet[1, 1]) / h,
         (feet[:, 1].max() - hips[1]) / h, (chest[0] - hips[0]) / h, np.linalg.norm(wrists - p[pose.NOSE], axis=1).min() / h]
    x0, x1 = sorted((p[pose.L_SHO][0], p[pose.R_SHO][0]))
    x0, x1 = int(max(0, min(x0, x + w * .35))), int(max(x1, x + w * .65))
    y0, y1 = int(max(0, np.clip(chest[1], y, y + h * .4))), int(np.clip(hips[1], y + h * .3, y + h * .65))
    shirt = rgb[y0:max(y0 + 2, y1), x0:max(x0 + 2, x1)]
    lab = cv2.cvtColor((np.ascontiguousarray(shirt) * 255).astype(np.uint8), cv2.COLOR_RGB2Lab).reshape(-1, 3)
    return np.float32([*np.clip(v, -2, 3), *np.median(lab, axis=0)])


def _unlike(a, b):
    """Hai áo khác màu nhau cỡ nào (0..2)."""
    return min(float(np.hypot(*(a[10:] - b[10:])) / 30 + abs(a[9] - b[9]) / 60), 2.0)


def measure(rgb):
    """rgb: float32 0..1, cạnh dài 1500. -> 46 số đo hình học."""
    H, W = rgb.shape[:2]
    faces = ai_scene.faces(core.resize_long(rgb, FACES), 12)
    pp, balls = _objects(rgb)
    x, y, s = _near(pp, W, H)
    near = _objects(rgb[y:y + s, x:x + s])[1]              # nhìn gần lại một lần nữa để tìm quả bóng
    near[:, 1:] = near[:, 1:] * [s / W, s / H, s / W, s / H] + [x / W, y / H, 0, 0]
    balls, n = np.r_[balls, near], len(pp)
    me = pp[_lead(pp)] if n else np.zeros(5, np.float32)
    h, mid = max(float(me[4]), 1e-3), float(me[1] + me[3] / 2)
    off = np.abs(pp[:, 1] + pp[:, 3] / 2 - mid) * W / (h * H)                # cách người chính mấy lần chiều cao của người đó
    mates = [i for i in np.argsort(off, kind="stable") if n and pp[i, 4] > MATE * h and i != _lead(pp)]
    tall = pp[[_lead(pp), *mates], 4] if n else np.zeros(0)
    v = [min(n, 20) / 10, (pp[:, 4] > .3).sum() / 5, (pp[:, 4] < .25).sum() / 10, me[4], me[3] * W / (h * H),
         me[2] + me[4] > .985, me[2] < .015, abs(mid - .5),
         min(off[mates[0]], 3) if mates else 3, sum(off[i] < .45 for i in mates), sum(off[i] < 1 for i in mates), len(mates) / 5,
         tall.std() / h if len(tall) > 1 else .5]
    best = np.zeros(6)                                                       # quả bóng: điểm, lệch ngang, lệch dọc, ở chân, trên cao, cỡ
    for c, bx, by, bw, bh in balls:
        size = bh / h
        score = c ** .5 * (np.exp(-(np.log(max(size, 1e-3) / BALL_SIZE) / .6) ** 2) if n else .5)
        if score > best[0]:
            dx, dy = abs(bx + bw / 2 - mid) * W / (h * H), (by + bh / 2 - me[2] - me[4]) / h
            best = np.array([score, dx, dy, dx < .8 and -.45 < dy < .25, dy < -.45, size])
    big = max((f[3] for f in faces), default=0)
    v += [*np.clip(best, -3, 3), len(faces) / 6, big * 4, big / h if n else 0]
    who = np.zeros(24)
    who[9] = 1.5
    if n:
        men = [_body(rgb, pp[i, 1:].astype(np.float64)) for i in [_lead(pp), *mates[:SOME - 1]]]
        who[:9], who[20], who[23] = men[0][:9], max(m[1] for m in men), max(m[5] for m in men)
        if len(men) > 1:
            gap, diff = float(off[mates[0]]), [_unlike(m, men[0]) for m in men[1:]]
            who[9:12] = min(gap, 1.5), diff[0], diff[0] * np.exp(-(gap / .5) ** 2)
            who[12:20] = men[1][1:9]
            who[21], who[22] = np.mean([m[1] > 0 for m in men]), np.mean(diff)
    return np.float32([*v, *who])


def _load():
    global _net
    if _net is None:
        with np.load(MODEL) as z:
            _net = {k: z[k] for k in z.files}
    return _net


def guess(look, geo):
    """look: đặc trưng cảnh (1280 số); geo: measure(). -> xác suất từng loại, theo thứ tự KINDS."""
    m = _load()
    z = m["look"] @ (look / max(np.linalg.norm(look), 1e-6)) + m["geo"] @ np.clip((geo - m["mean"]) / m["std"], -3, 3) + m["bias"]
    z = np.exp(z - z.max())
    return z / z.sum()


def read(rgb):
    """-> {"v": phiên bản, "kind": mã loại, "sure": xác suất của loại đó, "worth": giá trị khoảnh khắc 0..1}."""
    p = guess(ai_scene.recognize(rgb)[0], measure(rgb))
    k = int(np.argmax(p))
    return {"v": VERSION, "kind": KINDS[k][0], "sure": round(float(p[k]), 3), "worth": round(float(p @ WORTH), 3)}
