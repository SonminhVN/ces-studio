"""Tìm môi của từng khuôn mặt, để Auto trắng da giữ sắc môi (engine/skintone.py).

Mặt đủ lớn: viền môi lấy từ 478 điểm của MediaPipe (faceai.landmarks). Mặt nhỏ, mờ, hoặc quay ngang quá: hình bầu dục giữa hai khoé
miệng mà bộ dò mặt đã cho."""
from __future__ import annotations

import cv2
import numpy as np

from autoedit.ai import faceai

OUTER = (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185)
INNER = (78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191)
SMALL = 16                     # mặt hẹp hơn mức này (điểm ảnh): môi chỉ còn một, hai điểm, bỏ qua
SURE = .4                      # độ tin của bộ 478 điểm từ mức này mới dùng


def _oval(face):
    """Môi đoán từ hai khoé miệng."""
    a, b = np.float32(face["pts"][3]), np.float32(face["pts"][4])
    along, t = (b - a) / 2, np.linspace(0, 2 * np.pi, 24)[:, None]
    return (a + b) / 2 + 1.05 * along * np.cos(t) + .42 * np.float32([-along[1], along[0]]) * np.sin(t)


def find(rgb, faces):
    """rgb: ảnh float 0..1, faces: kết quả faceai.detect trên chính ảnh đó. -> (miệng, môi), mỗi cái (h, w) float 0..1.
    Miệng gồm cả răng khi đang há; môi thì không."""
    H, W = rgb.shape[:2]
    mouth, lips = np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)
    for face in faces:
        wide = face["box"][2]
        if wide < SMALL:
            continue
        got = faceai.landmarks(rgb, face, shapes=False)
        sure = got is not None and got[1] > SURE
        rings = [got[0][list(ring), :2] for ring in (OUTER, INNER)] if sure else [_oval(face)]
        x0, y0 = np.maximum(np.floor(rings[0].min(0)).astype(int) - 6, 0)
        x1, y1 = np.minimum(np.ceil(rings[0].max(0)).astype(int) + 7, (W, H))
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        drawn = []
        for ring in rings:
            a = np.zeros((y1 - y0, x1 - x0), np.uint8)
            cv2.fillPoly(a, [np.round((ring - (x0, y0)) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
            drawn.append(cv2.GaussianBlur(a.astype(np.float32) / 255, (0, 0), max(.6, .015 * wide)))
        spot = np.s_[y0:y1, x0:x1]
        np.maximum(mouth[spot], drawn[0], out=mouth[spot])
        np.maximum(lips[spot], np.clip(drawn[0] - drawn[1], 0, 1) if sure else .8 * drawn[0], out=lips[spot])
    return mouth, lips
