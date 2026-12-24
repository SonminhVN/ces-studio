"""Mọi đường dẫn cố định của app ở một chỗ (chạy từ mã nguồn hoặc bản đóng gói .exe).

APP_ROOT   dữ liệu của người dùng: config.json, presets/, logo/. Bản đóng gói: Windows để cạnh file .exe; macOS và Linux không cho app ghi
           vào chỗ cài nên để trong thư mục riêng của người dùng
BOOK       HUONG_DAN.md
SEED_DIR   cài đặt mẫu đi kèm bản đóng gói cho macOS, Linux (host.seed chép ra lần đầu mở)
PKG_DIR    thư mục package autoedit (trong _internal/ khi đóng gói)
MODELS_DIR mô hình AI (.onnx / .tflite)
ASSETS_DIR logo CES, icon app, ảnh nhỏ cho giao diện (assets/ui)
"""
from __future__ import annotations

import json
import os
import sys

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))
SEED_DIR = os.path.join(os.path.dirname(PKG_DIR), "mau")


def _user_dir():
    if not FROZEN:
        return os.path.dirname(PKG_DIR)
    if sys.platform == "win32":
        return os.path.dirname(sys.executable)
    base = "~/Library/Application Support" if sys.platform == "darwin" else os.environ.get("XDG_DATA_HOME") or "~/.local/share"
    return os.path.join(os.path.expanduser(base), "CES Studio")


APP_ROOT = _user_dir()
BOOK = os.path.join(SEED_DIR if FROZEN and sys.platform != "win32" else APP_ROOT, "HUONG_DAN.md")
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
