"""Tăng tốc GPU qua OpenCL (OpenCV T-API / UMat) — bật trong Cài đặt, mặc định tắt.

Chỉ các phép lọc nặng (làm mờ Gauss cho Clarity / Texture / Dehaze, lọc tách tầng của khử nhiễu) chạy trên GPU,
và chỉ với ảnh đủ lớn (chép dữ liệu sang GPU tốn thời gian). Khi bật, benchmark() so CPU / GPU trên chính máy
và chỉ bật nếu GPU thực sự nhanh hơn. Máy không có OpenCL: mọi thứ chạy CPU như cũ."""
from __future__ import annotations

import sys
import time

import cv2
import numpy as np

MIN_PIXELS = 600_000            # ảnh nhỏ hơn: CPU nhanh hơn (khỏi chép qua lại GPU)
_on = False


def available():
    if sys.platform == "darwin":            # Apple đã ngừng OpenCL, chưa có máy thật để thử: chạy CPU cho chắc
        return False
    try:
        return bool(cv2.ocl.haveOpenCL())
    except cv2.error:
        return False


def device_name():
    try:
        d = cv2.ocl.Device.getDefault()
        return f"{d.vendorName()} {d.name()}".strip() or "GPU OpenCL"
    except cv2.error:
        return ""


def configure(on):
    """Bật / tắt dùng GPU trong tiến trình này. Trả về trạng thái thực tế."""
    global _on
    _on = bool(on) and available()
    try:
        cv2.ocl.setUseOpenCL(_on)
    except cv2.error:
        _on = False
    return _on


def enabled():
    return _on


def takes(img):
    """Phép lọc trên ảnh này có chạy bằng GPU không."""
    return _on and img.size >= MIN_PIXELS


def gaussian(img, sigma):
    if takes(img):
        return cv2.GaussianBlur(cv2.UMat(img), (0, 0), sigma).get()
    return cv2.GaussianBlur(img, (0, 0), sigma)


def sep_filter(img, k, border=cv2.BORDER_REFLECT):
    if takes(img):
        return cv2.sepFilter2D(cv2.UMat(img), -1, k, k, borderType=border).get()
    return cv2.sepFilter2D(img, -1, k, k, borderType=border)


def benchmark(size=(1800, 2700), reps=6):
    """-> (ms CPU, ms GPU) cho một loạt phép lọc tiêu biểu trên ảnh cỡ 'size'. GPU None nếu không có."""
    img = np.random.default_rng(0).random(size, dtype=np.float32)
    k = np.array([1, 4, 6, 4, 1], np.float32) / 16

    def run(gpu):
        global _on
        old = _on
        _on = gpu
        try:
            gaussian(img, 3.0)                       # khởi động (biên dịch kernel OpenCL lần đầu)
            t = time.perf_counter()
            for _ in range(reps):
                gaussian(img, 3.0)
                sep_filter(img, k)
            return (time.perf_counter() - t) * 1000 / reps
        finally:
            _on = old
    cpu = run(False)
    if not available():
        return cpu, None
    cv2.ocl.setUseOpenCL(True)
    try:
        gpu = run(True)
    finally:
        cv2.ocl.setUseOpenCL(_on)
    return cpu, gpu
