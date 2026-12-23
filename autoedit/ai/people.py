"""Nhận diện người (YOLOX-Nano, chạy bằng onnxruntime, thiếu thì OpenCV DNN) và đoán người đó có lộ mặt về phía máy không.

Đoán lộ mặt (không cần mô hình mặt riêng):
  - vùng đầu = phần trên ~20% khung người;
  - có mặt Haar (chính diện / nghiêng) nằm trong vùng đầu -> thấy mặt;
  - nếu không: mảng da lớn nhất trong vùng đầu so với diện tích đầu ước lượng; đủ lớn -> thấy mặt
    (khung mặt = khung mảng da đó).
"""
from __future__ import annotations

import os

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import ort

MODEL = paths.model("yolox_nano.onnx")
INPUT = 416
_net = None
threads = 2                 # số luồng CPU (tiến trình phân tích đặt 1)


def available():
    return os.path.exists(MODEL)


def _get_net():
    """-> hàm (1, 3, 416, 416) -> (3549, 85)."""
    global _net
    if _net is None:
        data = paths.read_model(MODEL)
        try:
            s = ort.session(data.tobytes(), threads=threads)
            _net = lambda x: s.run(None, {"images": x})[0][0]
        except Exception:  # noqa: BLE001   thiếu onnxruntime
            n = cv2.dnn.readNetFromONNX(data)

            def _net(x):
                n.setInput(x)
                return n.forward()[0]
    return _net


def _grid():
    gs, ss = [], []
    for st in (8, 16, 32):
        n = INPUT // st
        yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        g = np.stack([xv, yv], -1).reshape(-1, 2)
        gs.append(g)
        ss.append(np.full((len(g), 1), st))
    return np.concatenate(gs).astype(np.float32), np.concatenate(ss).astype(np.float32)


_G, _S = _grid()


def detect(rgb, conf=0.35):
    """Người trong ảnh -> [(x, y, w, h, điểm)] toạ độ chuẩn hoá 0..1."""
    if not available():
        return None
    h, w = rgb.shape[:2]
    r = min(INPUT / h, INPUT / w)
    img = np.full((INPUT, INPUT, 3), 114, np.float32)
    rs = cv2.resize(rgb, (max(1, int(w * r)), max(1, int(h * r))), interpolation=cv2.INTER_AREA)
    img[:rs.shape[0], :rs.shape[1]] = rs[..., ::-1] * 255.0          # mô hình nhận BGR 0..255
    out = _get_net()(img.transpose(2, 0, 1)[None])
    sc = out[:, 4] * out[:, 5]                                      # điểm "người" (lớp 0 COCO)
    k = sc > conf
    if not k.any():
        return []
    xy = (out[k, :2] + _G[k]) * _S[k]
    wh = np.exp(np.clip(out[k, 2:4], -10, 10)) * _S[k]
    boxes = np.concatenate([xy - wh / 2, wh], 1) / r
    idx = cv2.dnn.NMSBoxes(boxes.tolist(), sc[k].tolist(), conf, 0.45)
    res = []
    for i in np.array(idx).ravel():
        x, y, bw, bh = boxes[i]
        x0, y0 = max(0.0, x / w), max(0.0, y / h)
        x1, y1 = min(1.0, (x + bw) / w), min(1.0, (y + bh) / h)
        if x1 > x0 and y1 > y0:
            res.append((round(float(x0), 4), round(float(y0), 4), round(float(x1 - x0), 4), round(float(y1 - y0), 4),
                        round(float(sc[k][i]), 3)))
    return res


def face_of(rgb, box, faces):
    """Mặt của một người. box, faces: chuẩn hoá (x, y, w, h). -> khung mặt chuẩn hoá hoặc None."""
    H, W = rgb.shape[:2]
    x, y, bw, bh = box
    hx0, hx1 = x, x + bw
    hy0, hy1 = y, y + bh * 0.2
    for f in faces or []:
        fx, fy, fw, fh = f
        cx, cy = fx + fw / 2, fy + fh / 2
        if hx0 <= cx <= hx1 and hy0 - bh * 0.03 <= cy <= hy1 and fh < bh * 0.35:
            return tuple(f)
    px0, px1 = int(hx0 * W), int(hx1 * W)
    py0, py1 = int(hy0 * H), int(hy1 * H)
    head_px = (0.13 * bh * H) ** 2
    if px1 - px0 < 8 or py1 - py0 < 8 or head_px < 150:      # người quá nhỏ: không đoán
        return None
    u8 = (np.clip(rgb[py0:py1, px0:px1], 0, 1) * 255).astype(np.uint8)
    ycc = cv2.cvtColor(u8, cv2.COLOR_RGB2YCrCb)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV)
    Yc, Cr, Cb = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    skin = (Cr >= 135) & (Cr <= 180) & (Cb >= 80) & (Cb <= 130) & (Yc > 50) & (hsv[..., 0] <= 25) & (hsv[..., 1] >= 40)
    n, _, st, _ = cv2.connectedComponentsWithStats(skin.astype(np.uint8))
    if n <= 1:
        return None
    i = 1 + int(np.argmax(st[1:, 4]))
    if st[i, 4] / head_px < 0.45:
        return None
    sx, sy, sw, sh = st[i, :4]
    return ((px0 + sx) / W, (py0 + sy) / H, sw / W, sh / H)


def analyze_people(rgb, faces, dets=None):
    """Danh sách người + khung mặt (None nếu không lộ mặt). Trả về None nếu không có mô hình."""
    dets = detect(rgb) if dets is None else dets
    if dets is None:
        return None
    out = []
    for (x, y, w, h, c) in dets:
        f = face_of(rgb, (x, y, w, h), faces)
        out.append({"box": [x, y, w, h], "conf": c, "face": [round(float(v), 4) for v in f] if f else None})
    return out


def main_person(people):
    """Người chính: to nhất, ưu tiên gần giữa ảnh."""
    if not people:
        return None

    def key(p):
        x, y, w, h = p["box"]
        cx = x + w / 2
        return w * h * (1.0 - 0.6 * abs(cx - 0.5))
    return max(people, key=key)


def subject_mask(rgb, dets=None, side=1000):
    """Tách người khỏi nền (giống "Select Subject"): khung người YOLOX làm gợi ý cho GrabCut.
    rgb float 0..1 -> mask uint8 (0..255) cùng cỡ ảnh, hoặc None nếu không thấy người."""
    if dets is None:
        dets = detect(rgb)
    dets = [d for d in (dets or []) if d[4] >= 0.5] or [d for d in (dets or []) if d[4] >= 0.35]
    if not dets:
        return None
    H, W = rgb.shape[:2]
    s = min(1.0, side / max(H, W))
    h, w = max(8, int(H * s)), max(8, int(W * s))
    small = cv2.resize(np.clip(rgb * 255, 0, 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_AREA)[..., ::-1].copy()
    m = np.full((h, w), cv2.GC_BGD, np.uint8)
    for x, y, bw, bh, _ in dets:
        x0, y0 = int((x - bw * 0.06) * w), int((y - bh * 0.04) * h)
        x1, y1 = int((x + bw * 1.06) * w), int((y + bh * 1.02) * h)
        m[max(0, y0):y1, max(0, x0):x1] = cv2.GC_PR_FGD
    for x, y, bw, bh, _ in dets:          # lõi chắc chắn là người: dải giữa thân + đầu
        cx, hw = int((x + bw / 2) * w), max(1, int(bw * w * 0.07))
        m[int((y + bh * 0.12) * h):int((y + bh * 0.75) * h), max(0, cx - hw):cx + hw] = cv2.GC_FGD
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(small, m, None, bg, fg, 6, cv2.GC_INIT_WITH_MASK)
    f = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    f = cv2.morphologyEx(f, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(f)
    keep = np.zeros_like(f)
    for i in range(1, n):
        if st[i, 4] > 0.002 * h * w:
            keep[lab == i] = 255
    full = cv2.resize(keep, (W, H), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(full, (0, 0), max(0.6, 0.6 / s))
