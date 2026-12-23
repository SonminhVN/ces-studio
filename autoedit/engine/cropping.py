"""Cắt khung ảnh. Khung crop là (x, y, rộng, cao) theo tỉ lệ 0..1 của ảnh; None = cả ảnh."""
from __future__ import annotations

import numpy as np

# tỉ lệ rộng / cao của từng lựa chọn, None = theo ảnh gốc
ASPECTS = {"original": None, "3:2": 1.5, "2:3": 2 / 3, "4:3": 4 / 3, "3:4": 0.75,
           "16:9": 16 / 9, "4:5": 0.8, "5:4": 1.25, "1:1": 1.0}


def apply_crop(rgb, crop):
    if not crop:
        return rgb
    x0, y0, x1, y1 = crop_box(crop, rgb.shape[1], rgb.shape[0])
    return np.ascontiguousarray(rgb[y0:y1, x0:x1])


def crop_box(crop, W, H):
    """Khung crop (tỉ lệ 0..1) -> (x0, y0, x1, y1) theo điểm ảnh của ảnh W × H."""
    if not crop:
        return 0, 0, W, H
    x, y, w, h = crop
    x0, y0 = int(round(x * W)), int(round(y * H))
    x1, y1 = int(round((x + w) * W)), int(round((y + h) * H))
    x0, y0 = max(0, x0), max(0, y0)
    return x0, y0, min(W, max(x1, x0 + 1)), min(H, max(y1, y0 + 1))
