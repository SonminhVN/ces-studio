"""Vùng da của mọi người trong ảnh (MediaPipe Selfie Multiclass 256 x 256: nền, tóc, da người, da mặt, quần áo, vật khác).

Mô hình nhìn ô vuông nhỏ, nên chạy riêng cho từng người (khung của people.detect) rồi ghép lại: người đứng xa trong ảnh sân bóng
vẫn được nhận ra tay, chân, mặt. Dùng cho loại vùng "Da" của Masking (engine/automask.py) và Auto trắng da (engine/skintone.py)."""
from __future__ import annotations

import threading

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import people

SIZE = 256                      # cạnh ô đưa vào mô hình
MODEL = paths.model("skin_multiclass.onnx")
BODY, FACE = 2, 3               # thứ tự lớp trong kết quả
MOST = 24                       # số người nhiều nhất, lấy từ người to nhất
MARGIN = .6                     # nửa cạnh ô = từng này lần cạnh dài của khung người

_run, _lock = None, threading.Lock()


def _net():
    global _run
    with _lock:
        if _run is None:
            from autoedit.ai import ort
            data = paths.read_model(MODEL).tobytes()
            try:
                s = ort.session(data, threads=ort.spare())
                name = s.get_inputs()[0].name
                _run = lambda x: s.run(None, {name: x})[0]
            except Exception:  # noqa: BLE001   thiếu onnxruntime: dùng OpenCV
                n, use = cv2.dnn.readNetFromONNX(np.frombuffer(data, np.uint8)), threading.Lock()

                def _run(x):
                    with use:
                        n.setInput(x)
                        return n.forward()
    return _run


def release():
    """Trả lại bộ nhớ của mô hình."""
    global _run
    with _lock:
        _run = None


def _look(rgb, center, half):
    """Độ chắc là da (0..1) trong ô vuông tâm center, nửa cạnh half (px). -> (bản đồ SIZE x SIZE, ma trận ô -> ảnh)."""
    s = 2 * half / SIZE
    M = np.array([[s, 0, center[0] - half], [0, s, center[1] - half]])
    x0, y0 = max(0, int(center[0] - half)), max(0, int(center[1] - half))
    part = rgb[y0:int(center[1] + half) + 2, x0:int(center[0] + half) + 2]
    if s > 1.2:                                            # thu nhỏ nhiều: làm mờ trước cho khỏi răng cưa
        part = cv2.GaussianBlur(part, (0, 0), s * .45)
    shift = M.copy()
    shift[:, 2] -= x0, y0
    tile = cv2.warpAffine(part, shift, (SIZE, SIZE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=(0, 0, 0))
    out = _net()(np.clip(tile, 0, 1).astype(np.float32)[None])[0]
    out = np.exp(out - out.max(-1, keepdims=True))
    return ((out[..., BODY] + out[..., FACE]) / out.sum(-1)).astype(np.float32), M


def find(rgb, dets=None):
    """Ảnh RGB float 0..1 -> vùng da (h, w) float 0..1. dets: kết quả people.detect nếu đã có. Không thấy người: nhìn cả ảnh
    (chân dung cận mặt có khi không lọt khung người nào)."""
    H, W = rgb.shape[:2]
    dets = people.detect(rgb) if dets is None else dets
    looks = [((x + w / 2) * W, (y + h / 2) * H, MARGIN * max(w * W, h * H))
             for x, y, w, h, *_ in sorted(dets or [], key=lambda d: -d[2] * d[3])[:MOST]]
    if not looks:
        looks = [(W / 2, H / 2, max(W, H) / 2)]
    out = np.zeros((H, W), np.float32)
    for cx, cy, half in looks:
        m, M = _look(rgb, (cx, cy), max(half, 8))
        x0, y0 = max(0, int(cx - half)), max(0, int(cy - half))
        x1, y1 = min(W, int(cx + half) + 2), min(H, int(cy + half) + 2)
        M[:, 2] -= x0, y0
        part = cv2.warpAffine(m, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderValue=0)
        np.maximum(out[y0:y1, x0:x1], part, out=out[y0:y1, x0:x1])
    return out
