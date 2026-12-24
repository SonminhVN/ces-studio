"""Mô tả từng người trong một ảnh thể thao, để nhận ra cùng một cầu thủ ở các ảnh khác (library/players.py gom lại).

Bộ đồ: khung người từ lúc phân tích ảnh (ai/people.py), vùng tóc / da / quần áo (ai/skin.py) và một lớp giữa của mạng nhận cảnh
EfficientNet (engine/ai_scene.py), nơi mạng còn thấy chi tiết như số áo, viền áo, kiểu tóc. Đủ để tách hai đội, thủ môn, trọng tài và
nối cùng một người qua các ảnh chụp liền nhau, nhưng hai người cùng đội mặc giống hệt nhau thì phải nhìn mặt: SFace cho 128 số tả mặt.
Mọi thứ tính trên máy, không gắn tên ai; kết quả là các dãy số cất cạnh ảnh như những vùng AI khác.

Mô tả bộ đồ của mỗi người gồm SIZES số: màu áo, màu quần (phân bố Lab), rồi thân, chân, cả người theo mạng."""
from __future__ import annotations

import os
import threading

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import faceai, ort, skin

MODEL = paths.model("scene_efficientnet_lite0.tflite")
FACE = paths.model("face_sface.onnx")
LAYER = "efficientnet-lite0/model/blocks_7/Add"         # 80 kênh, lưới 14 x 14
SIDE = 1800                    # cạnh dài của ảnh đưa vào look()
VERSION, EXT = 1, ".nguoi.npz"  # kết quả của look() cất cạnh ảnh (photocache.py); đổi cách tả thì tăng VERSION
TILE, NET = 448, 224
MOST = 4                       # xét nhiều nhất bấy nhiêu người mỗi ảnh
TALL = .2                      # người thấp hơn phần này của chiều cao ảnh: ở xa, bỏ qua
BINS = (4, 16, 16)             # ô của phân bố màu: L, a, b
HUES = int(np.prod(BINS))
PARTS = ((.10, .55), (.45, .82), (0, 1.0))              # thân, chân, cả người: đoạn theo chiều cao khung người
SIZES = (HUES, HUES) + (160,) * len(PARTS)

FACE_AT = np.float32([[38.29, 51.70], [73.53, 51.50], [56.03, 71.74], [41.55, 92.37], [70.73, 92.20]])     # mắt, mũi, khoé miệng trên ô 112 x 112
EYES = 8.0                     # hai mắt cách nhau dưới bấy nhiêu điểm ảnh: mặt quá nhỏ, không so được

_net, _face, _lock = None, None, threading.Lock()


def available():
    return os.path.isfile(MODEL) and os.path.isfile(skin.MODEL)


def _forward(crop, mask):
    """Trung bình và độ lệch của từng kênh trong vùng người."""
    global _net
    blob = ((crop * 255 - 127) / 128).transpose(2, 0, 1)[None].astype(np.float32)
    with _lock:
        if _net is None:
            _net = cv2.dnn.readNetFromTFLite(paths.read_model(MODEL))
        _net.setInput(np.ascontiguousarray(blob))
        out = _net.forward(LAYER)[0]
    w = cv2.resize(mask, out.shape[:0:-1], interpolation=cv2.INTER_AREA) + 1e-3
    w /= w.sum()
    mean = (out * w).sum((1, 2))
    return np.concatenate([mean, np.sqrt(((out - mean[:, None, None]) ** 2 * w).sum((1, 2)) + 1e-9)])


def _hues(lab, weight):
    """Căn bậc hai của phân bố màu, đã làm mềm theo a, b."""
    n, na, nb = BINS
    at = (np.clip(lab[..., 0] / 100 * n, 0, n - 1).astype(int) * na + np.clip((lab[..., 1] + 80) / 160 * na, 0, na - 1).astype(int)) * nb \
        + np.clip((lab[..., 2] + 80) / 160 * nb, 0, nb - 1).astype(int)
    h = np.bincount(at.ravel(), weight.ravel(), n * na * nb).reshape(BINS) / (float(weight.sum()) + 1e-3)
    return np.sqrt(np.stack([cv2.GaussianBlur(v, (0, 0), .8) for v in h])).ravel()


def _one(rgb, box):
    H, W = rgb.shape[:2]
    x, y, w, h = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    r = max(w, h) * .54
    s, x0, y0 = 2 * r / TILE, x + w / 2 - r, y + h / 2 - r
    tile = cv2.warpAffine(rgb, np.float32([[s, 0, x0], [0, s, y0]]), (TILE, TILE), flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP).clip(0, 1)
    kind = skin.classes(cv2.resize(tile, (256, 256), interpolation=cv2.INTER_AREA))
    kind = cv2.resize(kind, (TILE, TILE), interpolation=cv2.INTER_LINEAR)
    a, b, c, d = (int(np.clip(v, 0, TILE)) for v in ((x - x0) / s, (y - y0) / s, (x + w - x0) / s, (y + h - y0) / s))
    inside = np.zeros((TILE, TILE), np.float32)
    inside[b:d, a:c] = 1
    body, cloth, tall = (1 - kind[..., skin.BACK]) * inside, kind[..., skin.CLOTH] * inside, d - b
    lab = cv2.cvtColor(tile.astype(np.float32), cv2.COLOR_RGB2Lab)
    rows = np.arange(TILE)[:, None]

    def band(p, q):
        return ((rows >= b + p * tall) & (rows < b + q * tall)).astype(np.float32)
    out = [_hues(lab, cloth * band(.12, .5)), _hues(lab, cloth * band(.48, .78))]
    for p, q in PARTS:
        y0, y1 = int(b + p * tall), max(int(b + p * tall) + 4, min(TILE, int(b + q * tall)))
        seen = np.where((body[y0:y1] > .5).any(0))[0]
        left, right = (seen[0], seen[-1]) if len(seen) else (a, c)
        half = max(y1 - y0, right - left) / 2 + 2
        M = np.float32([[2 * half / NET, 0, (left + right) / 2 - half], [0, 2 * half / NET, (y0 + y1) / 2 - half]])
        part, m = (cv2.warpAffine(v, M, (NET, NET), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) for v in (tile, body))
        out.append(_forward(part * m[..., None] + .43 * (1 - m[..., None]), m))
    return np.concatenate(out).astype(np.float16)


def _face_net():
    global _face
    with _lock:
        if _face is None:
            data = paths.read_model(FACE)
            try:
                s = ort.session(data.tobytes())
                name = s.get_inputs()[0].name
                _face = lambda x: s.run(None, {name: x})[0]
            except Exception:  # noqa: BLE001   thiếu onnxruntime: dùng OpenCV
                n = cv2.dnn.readNetFromONNX(data)

                def _face(x):
                    n.setInput(x)
                    return n.forward()
    return _face


def _faces(rgb, boxes):
    """-> (mô tả mặt (n, 128), độ rõ (n,)); độ rõ 0 = không thấy mặt. Mặt quay ngang, mặt nhỏ thì kém tin hơn."""
    marks, clear = np.zeros((len(boxes), 128), np.float32), np.zeros(len(boxes), np.float32)
    if not (os.path.isfile(FACE) and faceai.available() and len(boxes)):
        return marks, clear
    H, W = rgb.shape[:2]
    for f in faceai.detect(rgb, side=max(H, W)):
        p = np.float32(f["pts"])
        gap = float(np.linalg.norm(p[1] - p[0]))
        cx, cy = (f["box"][0] + f["box"][2] / 2) / W, (f["box"][1] + f["box"][3] / 2) / H
        near = [(abs(cx - x - w / 2) / w + abs(cy - y - .09 * h) / h, i) for i, (x, y, w, h) in enumerate(boxes)
                if x <= cx <= x + w and y - .03 * h <= cy <= y + .45 * h]
        if gap < EYES or not near:
            continue
        side = abs(float(np.dot(p[2] - (p[0] + p[1]) / 2, (p[1] - p[0]) / gap))) / gap       # mũi lệch khỏi giữa hai mắt: quay ngang
        sure = min(gap - EYES, 30.0) * max(.15, 1 - 1.6 * side)
        i = min(near)[1]
        if sure <= clear[i]:
            continue
        M = cv2.estimateAffinePartial2D(p, FACE_AT, method=cv2.LMEDS)[0]
        if M is None:
            continue
        tile = cv2.warpAffine(rgb, M, (112, 112), flags=cv2.INTER_AREA).clip(0, 1) * 255
        v = _face_net()(np.ascontiguousarray(tile[..., ::-1].transpose(2, 0, 1)[None], np.float32)).ravel()
        marks[i], clear[i] = v / (np.linalg.norm(v) + 1e-6), sure
    return marks, clear


def look(rgb, boxes):
    """rgb: ảnh float 0..1, boxes: khung người chuẩn hoá (x, y, w, h). -> dict các mảng, mỗi dòng một người: "box" khung (n, 4),
    "sharp" độ nét, "kit" mô tả bộ đồ (n, tổng SIZES), "face" mô tả mặt (n, 128), "clear" độ rõ của mặt."""
    from autoedit.library import cull
    big = sorted((b for b in boxes if b[3] >= TALL and b[3] * rgb.shape[0] >= 120), key=lambda b: -b[2] * b[3])[:MOST]
    sharp = [cull.sharp_score(cull._gray(cull._crop(rgb, (b[0], b[1], b[2], b[3] * .6)))) or 0.0 for b in big]
    face, clear = _faces(rgb, big)
    return {"box": np.float32(big).reshape(-1, 4), "sharp": np.float32(sharp), "face": face.astype(np.float16), "clear": clear,
            "kit": np.stack([_one(rgb, b) for b in big]) if big else np.zeros((0, sum(SIZES)), np.float16)}
