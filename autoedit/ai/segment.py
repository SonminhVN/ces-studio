"""Tách người khỏi nền (module "Tách người" của tab Edit).

1. Mô hình U²-Net (bản huấn luyện tách người, Apache-2.0) chạy trên cả ảnh -> bản đồ người thô.
2. Chạy lại trên từng người do YOLOX tìm thấy (khung cắt riêng) -> mép chi tiết hơn nhiều khi ảnh có cả nhóm người,
   đồng thời biết pixel nào thuộc người nào (để bật / tắt từng người).
3. Lọc dẫn hướng (guided filter) theo ảnh gốc -> mép tóc, tay áo bám sát ảnh thật.
Không có mô hình thì dùng GrabCut gợi ý bằng khung người (kém hơn).
"""
from __future__ import annotations

import os
import threading

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import people

MODEL = paths.model("u2net_human_seg.onnx")
SIDE = 320
WORK = 2048            # cạnh dài tối đa khi tính mask
_net = None
_lock = threading.Lock()


def available():
    return os.path.exists(MODEL)


def _get_net():
    global _net
    if _net is None:
        _net = cv2.dnn.readNetFromONNX(paths.read_model(MODEL))
    return _net


def _prep(rgb):
    x = cv2.resize(rgb, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(np.float32)
    x = x / max(1e-6, float(x.max()))
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    return x.transpose(2, 0, 1)


def _run(crops):
    """Danh sách ảnh RGB float -> danh sách bản đồ người (cùng cỡ ảnh), 0..1."""
    if not crops:
        return []
    blob = np.stack([_prep(c) for c in crops]).astype(np.float32)
    with _lock:
        net = _get_net()
        net.setInput(blob)
        names = list(net.getUnconnectedOutLayersNames())
        out = net.forward(names)[0]              # (N, 1, 320, 320) — đầu ra chính d0 (đã sigmoid)
    res = []
    for i, c in enumerate(crops):
        d = out[i, 0]
        lo, hi = float(d.min()), float(d.max())
        d = (d - lo) / (hi - lo) if hi - lo > 0.2 else np.clip(d, 0, 1)
        res.append(cv2.resize(d, (c.shape[1], c.shape[0]), interpolation=cv2.INTER_CUBIC).clip(0, 1))
    return res


def guided(I, p, r, eps):
    """Lọc dẫn hướng (He et al.) với ảnh dẫn xám I — làm mép mask bám theo ảnh."""
    k = (2 * r + 1, 2 * r + 1)
    mI = cv2.boxFilter(I, -1, k)
    mp = cv2.boxFilter(p, -1, k)
    cIp = cv2.boxFilter(I * p, -1, k) - mI * mp
    vI = cv2.boxFilter(I * I, -1, k) - mI * mI
    a = cIp / (vI + eps)
    b = mp - a * mI
    return cv2.boxFilter(a, -1, k) * I + cv2.boxFilter(b, -1, k)


def analyze(rgb, dets=None):
    """rgb float 0..1 (H, W, 3) -> dict: alpha (h, w) float, inst (h, w) int16 (-1 = phần khác),
    boxes [(x, y, w, h, điểm)] chuẩn hoá, scale (h / H). Tính ở cạnh dài tối đa WORK."""
    H, W = rgb.shape[:2]
    s = min(1.0, WORK / max(H, W))
    img = cv2.resize(rgb, (max(1, int(W * s)), max(1, int(H * s))), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    img = img.astype(np.float32)
    h, w = img.shape[:2]
    if dets is None:
        try:
            dets = people.detect(img) or []
        except Exception:  # noqa: BLE001
            dets = []
    dets = [d for d in dets if d[4] >= 0.4]
    dets.sort(key=lambda d: d[0])
    if not available():
        m = people.subject_mask(img, dets) if dets else None
        alpha = (m.astype(np.float32) / 255.0) if m is not None else np.zeros((h, w), np.float32)
        inst = _assign(alpha, dets, w, h, None)
        return {"alpha": alpha, "inst": inst, "boxes": dets, "scale": s, "model": False}
    crops, boxes = [img], []
    for x, y, bw, bh, _ in dets:
        x0, y0 = max(0, int((x - bw * 0.15) * w)), max(0, int((y - bh * 0.08) * h))
        x1, y1 = min(w, int((x + bw * 1.15) * w)), min(h, int((y + bh * 1.05) * h))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        crops.append(img[y0:y1, x0:x1])
        boxes.append((x0, y0, x1, y1))
    maps = []
    for i in range(0, len(crops), 4):                 # chạy theo lô cho nhanh
        maps += _run(crops[i:i + 4])
    glob = maps[0]
    tiles = []
    best = glob.copy()                                  # cả ảnh: vẫn giữ người nhỏ / bị che không có khung
    for (x0, y0, x1, y1), m in zip(boxes, maps[1:]):
        # mờ dần ở mép khung cắt để không lộ đường nối; chỉ nhận vùng toàn ảnh cũng thấy là người
        fh, fw = m.shape
        wy = np.minimum(1, np.minimum(np.arange(fh), np.arange(fh)[::-1]) / max(1, fh * 0.06) + 0.15)
        wx = np.minimum(1, np.minimum(np.arange(fw), np.arange(fw)[::-1]) / max(1, fw * 0.06) + 0.15)
        gate = cv2.dilate((glob[y0:y1, x0:x1] > 0.35).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32)
        t = m * np.minimum(1, wy[:, None] * wx[None, :]) * gate
        tiles.append(((x0, y0, x1, y1), t))
        reg = best[y0:y1, x0:x1]
        np.maximum(reg, t, out=reg)
    alpha = _refine(img, best)
    inst = _assign(alpha, dets, w, h, tiles)
    return {"alpha": alpha, "inst": inst, "boxes": dets, "scale": s, "model": True}


def _refine(img, a):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    r = max(2, int(round(max(img.shape[:2]) / 700)))
    out = guided(g, a.astype(np.float32), r, 1e-3)
    out = guided(g, np.clip(out, 0, 1), max(1, r // 2), 4e-4)
    return np.clip((out - 0.5) * 1.35 + 0.5, 0, 1).astype(np.float32)


def _assign(alpha, dets, w, h, tiles):
    """Gán mỗi điểm thuộc người cho 1 người (theo bản đồ riêng mạnh nhất), -1 nếu không thuộc khung nào."""
    inst = np.full((h, w), -1, np.int16)
    score = np.zeros((h, w), np.float32)
    if tiles:
        for i, ((x0, y0, x1, y1), t) in enumerate(tiles):
            reg, sc = inst[y0:y1, x0:x1], score[y0:y1, x0:x1]
            better = t > sc
            reg[better] = i
            sc[better] = t[better]
        inst[score < 0.2] = -1
    else:
        for i, (x, y, bw, bh, _) in enumerate(dets):
            x0, y0, x1, y1 = int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h)
            inst[y0:y1, x0:x1] = i
    return inst


def build(seg, keep=None, others=True, shift=0.0, feather=0.0, smooth=0, contrast=0, paint=None):
    """Mask cuối (h, w) float 0..1 từ kết quả analyze.
    keep: tập chỉ số người giữ lại (None = tất cả); others: giữ phần người không thuộc khung nào;
    shift: dời mép (px, + nở / - co); feather: làm mềm mép (px); smooth: làm trơn đường viền 0..100;
    contrast: làm mép sắc 0..100; paint: (h, w) float -1..1 nét cọ (+ thêm, - bớt)."""
    a = seg["alpha"].copy()
    inst = seg["inst"]
    n = len(seg["boxes"])
    if keep is not None and set(keep) != set(range(n)):
        drop = np.ones(n + 1, bool)
        for i in keep:
            if 0 <= i < n:
                drop[i] = False
        drop[n] = False                       # chỉ số -1 -> phần tử cuối
        idx = np.where(inst < 0, n, inst)
        a[drop[idx]] = 0
    if not others:
        a[inst < 0] = 0
    s = max(seg["scale"], 1e-6)
    if smooth:
        k = 1 + 2 * int(smooth / 100 * 6 / max(0.5, 1 / s / 2))
        a = cv2.GaussianBlur(a, (k, k), 0)
        a = np.clip((a - 0.5) * 2.5 + 0.5, 0, 1)
    if shift:
        r = int(round(abs(shift) * s))
        if r > 0:
            ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
            a = cv2.dilate(a, ker) if shift > 0 else cv2.erode(a, ker)
    if contrast:
        c = 1 + contrast / 100 * 6
        a = np.clip((a - 0.5) * c + 0.5, 0, 1)
    if paint is not None:
        a = np.clip(a + np.clip(paint, 0, 1) * (1 - a) - np.clip(-paint, 0, 1) * a, 0, 1)
    if feather:
        a = cv2.GaussianBlur(a, (0, 0), max(0.3, feather * s / 2))
    return a.astype(np.float32)


def matte(rgb, params=None):
    """Tiện ích: ảnh -> mask uint8 cùng cỡ ảnh (dùng khi xuất / áp mẫu cho ảnh khác)."""
    params = dict(params or {})
    seg = analyze(rgb)
    if not seg["boxes"] and not seg["alpha"].any():
        return None
    a = build(seg, None, params.get("others", True), params.get("shift", 0), params.get("feather", 0),
              params.get("smooth", 0), params.get("contrast", 0))
    H, W = rgb.shape[:2]
    if a.shape != (H, W):
        a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
