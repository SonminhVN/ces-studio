"""Mọi đường dẫn cố định của app ở một chỗ (chạy từ mã nguồn hoặc bản đóng gói .exe).

APP_ROOT   thư mục chứa config.json, presets/, HUONG_DAN.md (cạnh file .exe khi đóng gói)
PKG_DIR    thư mục package autoedit (trong _internal/ khi đóng gói)
MODELS_DIR mô hình AI (.onnx / .tflite)
ASSETS_DIR logo CLB, icon app, ảnh nhỏ cho giao diện (assets/ui)
"""
from __future__ import annotations

import json
import os
import sys

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    APP_ROOT = os.path.dirname(sys.executable)
else:
    APP_ROOT = os.path.dirname(PKG_DIR)
MODELS_DIR = os.path.join(PKG_DIR, "models")
ASSETS_DIR = os.path.join(PKG_DIR, "assets")
UI_ASSETS_DIR = os.path.join(ASSETS_DIR, "ui")
CONFIG_PATH = os.path.join(APP_ROOT, "config.json")


def model(name):
    """Đường dẫn một file mô hình trong MODELS_DIR."""
    return os.path.join(MODELS_DIR, name)


def asset(name):
    """Đường dẫn một file trong ASSETS_DIR."""
    return os.path.join(ASSETS_DIR, name)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_model(path):
    """Nội dung file mô hình cho cv2.dnn. OpenCV trên Windows không mở được đường dẫn có dấu (C:\\Users\\Sơn\\...),
    nên luôn đọc bằng Python rồi đưa bộ nhớ cho nó."""
    import numpy as np          # nạp ở đây để màn hình chờ hiện ngay, không phải chờ numpy
    return np.fromfile(path, np.uint8)
