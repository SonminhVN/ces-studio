"""Dáng người: 33 điểm khớp và vùng cơ thể của từng người trong ảnh (MediaPipe Pose, bản ONNX của OpenCV Zoo).

Dùng cho Nắn dáng (engine/bodyshape.py) và để biết ảnh có cắt mất chân không khi lọc (library/cull.py)."""
from __future__ import annotations

import threading

import cv2
import numpy as np

from autoedit import paths

SIZE = 256                      # cạnh ô đưa vào mô hình
MODEL = paths.model("pose_mediapipe.onnx")
# thứ tự điểm của mô hình
NOSE, L_EAR, R_EAR, L_SHO, R_SHO, L_ELB, R_ELB, L_WRI, R_WRI = 0, 7, 8, 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KNE, R_KNE, L_ANK, R_ANK, L_TOE, R_TOE = 23, 24, 25, 26, 27, 28, 31, 32
_CENTER, _TOP = 33, 34          # điểm phụ: tâm hông và điểm trên vòng tròn ôm cả người, để đặt lại ô cho lượt hai

_run, _lock = None, threading.Lock()


def _net():
    global _run
    with _lock:
        if _run is None:
            from autoedit.ai import ort
            data = paths.read_model(MODEL).tobytes()
            try:
                s = ort.session(data, threads=ort.spare())
                _run = lambda x: s.run(None, {"input_1": x})[:3]
            except Exception:  # noqa: BLE001   thiếu onnxruntime: dùng OpenCV
                n, use = cv2.dnn.readNetFromONNX(np.frombuffer(data, np.uint8)), threading.Lock()

                def _run(x):
                    with use:
                        n.setInput(x)
                        return n.forward(["Identity", "Identity_1", "Identity_2"])
    return _run


def release():
    """Trả lại bộ nhớ của mô hình."""
    global _run
    with _lock:
        _run = None


def _look(rgb, center, half, angle):
    """Chạy mô hình trên ô vuông tâm center, nửa cạnh half (px), xoay angle (độ). -> (điểm n x 4, độ tin, vùng người, ma trận ô -> ảnh)."""
    a = np.deg2rad(angle)
    s = 2 * half / SIZE
    M = np.array([[np.cos(a) * s, -np.sin(a) * s, 0], [np.sin(a) * s, np.cos(a) * s, 0]])
    M[:, 2] = np.asarray(center) - M[:, :2] @ [SIZE / 2, SIZE / 2]
    tile = cv2.warpAffine(rgb, M, (SIZE, SIZE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=(0, 0, 0))
    lm, conf, mask = _net()(np.clip(tile, 0, 1).astype(np.float32)[None])
    lm = lm.reshape(-1, 5)
    pts = np.c_[lm[:, :2] @ M[:, :2].T + M[:, 2], 1 / (1 + np.exp(-lm[:, 3:5]))]
    return pts, float(np.ravel(conf)[0]), mask.reshape(SIZE, SIZE), M


def feet_shown(rgb, box):
    """Người trong box có thấy đủ hai bàn chân không, hay bị mép dưới của ảnh cắt. rgb như find()."""
    got = find(rgb, box)
    if got is None:
        return False
    pts, body, M, _sure = got
    H, W = rgb.shape[:2]
    toes = pts[[L_TOE, R_TOE]]
    if toes[:, 1].max() >= H or toes[:, 2].max() < .75:
        return False
    x = np.linspace(max(0.0, box[0]) * W, min(1.0, box[0] + box[2]) * W - 1, 64)          # thân người có chạm hàng điểm ảnh cuối không
    to = cv2.invertAffineTransform(M) @ np.stack([x, np.full(64, H - 3.0), np.ones(64)])
    u, v = np.round(to).astype(int)
    ok = (u >= 0) & (u < SIZE) & (v >= 0) & (v < SIZE)
    return not (body[v[ok], u[ok]] > 0).any()


def find(rgb, box):
    """Dáng của người trong box (x, y, w, h chuẩn hoá). rgb: float32 0..1, cạnh dài khoảng 1000-1600.
    -> (điểm 33 x 4: x, y theo pixel, độ thấy rõ, độ có mặt; vùng người (logit) 256 x 256; ma trận ô -> ảnh; độ tin) hoặc None."""
    H, W = rgb.shape[:2]
    x, y, w, h = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    got = _look(rgb, (x + w / 2, y + h / 2), .6 * max(w, h), 0)
    if got[1] < .3:
        return None
    c, top = got[0][_CENTER, :2], got[0][_TOP, :2]
    v = top - c
    r = np.hypot(*v)
    if .25 * max(w, h) < r < 1.5 * max(w, h):              # lượt hai: ô đặt đúng tâm hông, xoay cho người đứng thẳng
        again = _look(rgb, c, 1.2 * r, np.rad2deg(np.arctan2(v[0], -v[1])))
        if again[1] >= .3:
            got = again
    return got[0][:33], got[2], got[3], got[1]
