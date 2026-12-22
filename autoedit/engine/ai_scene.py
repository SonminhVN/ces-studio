"""Nhận diện ảnh cho AI Auto Tone: EfficientNet-Lite0 (ImageNet, 1000 lớp) của Google MediaPipe, giấy phép
Apache-2.0, chạy bằng OpenCV DNN (~25 ms / ảnh).

- recognize(rgb) -> (véc-tơ đặc trưng 1280 chiều, [(nhãn, xác suất)...]): đặc trưng dùng để nhận ra "loại cảnh"
  (đá bóng đêm, quán cà phê, sân khấu...) cho bộ dự đoán độ sáng và để tìm ảnh giống nhau khi học phong cách
  người dùng; nhãn để hiện cho người dùng biết AI đã nhận ra gì.
- faces(rgb): khung mặt (chuẩn hoá 0..1) bằng bộ dò mặt YuNet có sẵn của app -> đo sáng theo mặt.
"""
from __future__ import annotations

import os
import threading
import zipfile

import cv2
import numpy as np

from autoedit import paths

MODEL_FILE = "scene_efficientnet_lite0.tflite"
INDOOR_FILE = "scene_indoor.npz"
EMB_LAYER = "efficientnet-lite0/model/head/Squeeze1"
_net = None
_indoor = None
_labels: list[str] = []
_lock = threading.Lock()

# vài nhãn ImageNet hay gặp ở ảnh sự kiện / thể thao -> tiếng Việt (nhãn khác giữ tiếng Anh)
LABEL_VI = {
    "soccer ball": "bóng đá", "ballplayer": "cầu thủ", "rugby ball": "bóng bầu dục", "volleyball": "bóng chuyền",
    "basketball": "bóng rổ", "tennis ball": "quần vợt", "racket": "vợt", "football helmet": "mũ bóng bầu dục",
    "scoreboard": "bảng tỉ số", "stage": "sân khấu", "restaurant": "nhà hàng / quán", "barbershop": "tiệm / quán",
    "groom": "chú rể", "jersey": "áo thi đấu", "sweatshirt": "áo nỉ", "suit": "vest", "microphone": "micro",
    "spotlight": "đèn sân khấu", "torch": "đèn / đuốc", "theater curtain": "rèm sân khấu", "cinema": "rạp",
    "electric guitar": "guitar điện", "acoustic guitar": "guitar", "drum": "trống", "trophy": "cúp",
    "ping-pong ball": "bóng bàn", "pool table": "bi-a", "swimming trunks": "đồ bơi", "lakeside": "bờ hồ",
    "seashore": "bãi biển", "valley": "thung lũng", "alp": "núi", "cliff": "vách núi", "fountain": "đài phun nước",
    "library": "thư viện", "classroom": "lớp học", "church": "nhà thờ", "palace": "cung điện",
    "street sign": "biển báo", "traffic light": "đèn giao thông", "park bench": "ghế công viên",
    "plate": "đĩa ăn", "pizza": "pizza", "cup": "cốc", "espresso": "cà phê", "wine bottle": "rượu vang",
}


def available() -> bool:
    return os.path.isfile(paths.model(MODEL_FILE))


def _load():
    global _net, _labels
    if _net is None:
        p = paths.model(MODEL_FILE)
        _net = cv2.dnn.readNetFromTFLite(paths.read_model(p))
        try:
            with zipfile.ZipFile(p) as z:              # nhãn nhúng trong file .tflite (metadata dạng zip)
                _labels = z.read(z.namelist()[0]).decode("utf-8").splitlines()
        except (zipfile.BadZipFile, IndexError, KeyError):
            _labels = []
    return _net


def recognize(rgb, top=3):
    """rgb float 0..1 / uint8 -> (đặc trưng float32[1280], [(nhãn, xác suất)])."""
    a = np.asarray(rgb)
    if a.dtype != np.uint8:
        a = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    x = cv2.resize(a[..., :3], (224, 224), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1.0
    with _lock:
        net = _load()
        net.setInput(cv2.dnn.blobFromImage(x))
        emb, prob = net.forward([EMB_LAYER, "Softmax"])
    prob = prob.ravel()
    idx = np.argsort(-prob)[:top]
    labs = [(_labels[i] if i < len(_labels) else str(i), float(prob[i])) for i in idx]
    return emb.ravel().astype(np.float32), labs


def indoor(emb) -> float:
    """Xác suất ảnh chụp trong nhà (0..1), tính từ đặc trưng của recognize(). Bộ phân loại tuyến tính học từ 640 ảnh
    Open Images (trong nhà / ngoài trời, nửa là thể thao) cộng ảnh sân đêm; đúng 96 % khi kiểm chéo."""
    global _indoor
    if _indoor is None:
        p = paths.model(INDOOR_FILE)
        if not os.path.isfile(p):
            return 0.0
        with np.load(p) as z:
            _indoor = z["w"].astype(np.float32), float(z["b"])
    return float(1 / (1 + np.exp(-(np.dot(_indoor[0], emb) + _indoor[1]))))


def label_vi(name: str) -> str:
    return LABEL_VI.get(name, name)


def faces(rgb, max_n=6):
    """Khung mặt chuẩn hoá [(x, y, w, h)] (lớn -> nhỏ) bằng YuNet; không có mô hình -> []."""
    try:
        from autoedit.ai import faceai
        if not faceai.available():
            return []
        h, w = rgb.shape[:2]
        return [(f["box"][0] / w, f["box"][1] / h, f["box"][2] / w, f["box"][3] / h)
                for f in faceai.detect(rgb)[:max_n]]
    except Exception:  # noqa: BLE001  (mô hình hỏng: bỏ đo theo mặt)
        return []
