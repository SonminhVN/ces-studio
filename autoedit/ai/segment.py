"""Tách người khỏi nền: vùng "Chủ thể" / "Nền" của Masking (engine/automask.py) và module "Tách người" của tab Edit.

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
from autoedit.ai import ort, people

MODEL = paths.model("u2net_human_seg.onnx")
SIDE = 320
WORK = 2048            # cạnh dài tối đa khi tính mask
_net = None
_lock = threading.Lock()


def available():
    return os.path.exists(MODEL)


def _get_net():
    """-> hàm (1, 3, 320, 320) -> (1, 1, 320, 320)."""
    global _net
    if _net is None:
        try:
            s = ort.session(MODEL, threads=ort.spare(), lean=True)
            first, name = [s.get_outputs()[0].name], s.get_inputs()[0].name       # đầu ra chính d0 (đã sigmoid)
            _net = lambda x: s.run(first, {name: x})[0]
        except Exception:  # noqa: BLE001   thiếu onnxruntime
            n = cv2.dnn.readNetFromONNX(paths.read_model(MODEL))

            def _net(x):
                n.setInput(x)
                return n.forward(list(n.getUnconnectedOutLayersNames()))[0]
    return _net


def release():
    """Trả lại bộ nhớ của mô hình (máy ít RAM)."""
    global _net
    with _lock:
        _net = None


def _prep(rgb):
    x = cv2.resize(rgb, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(np.float32)
    x = x / max(1e-6, float(x.max()))
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    return x.transpose(2, 0, 1)


def _run(crop):
    """Ảnh RGB float -> bản đồ người (cùng cỡ ảnh), 0..1."""
    with _lock:
        d = _get_net()(_prep(crop)[None].astype(np.float32))[0, 0]
    lo, hi = float(d.min()), float(d.max())
    d = (d - lo) / (hi - lo) if hi - lo > 0.2 else np.clip(d, 0, 1)
    return cv2.resize(d, (crop.shape[1], crop.shape[0]), interpolation=cv2.INTER_CUBIC).clip(0, 1)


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


def _merge(boxes, most):
    """Gộp các khung (x0, y0, x1, y1) nằm cạnh nhau cho tới khi còn nhiều nhất `most` khung, chọn cặp gộp ít tốn chỗ nhất."""
    boxes = list(boxes)

    def union(a, b):
        return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])

    def area(a):
        return (a[2] - a[0]) * (a[3] - a[1])
    while len(boxes) > most:
        _, i, j = min((area(union(a, b)) - area(a) - area(b), i, j)
                      for i, a in enumerate(boxes) for j, b in enumerate(boxes[:i]))
        a = boxes.pop(i)
        boxes[j] = union(boxes[j], a)
    return boxes


def _people_map(img, dets, most=None):
    """Bản đồ người của cả ảnh, ghép từ lượt chạy trên cả ảnh và trên từng khung người. most: gộp khung để chỉ chạy tối đa
    chừng đó lượt. -> (bản đồ, [(khung, bản đồ riêng của khung)])."""
    h, w = img.shape[:2]
    inside = np.zeros((h, w), np.uint8)                 # trong khung người mà YOLOX đã thấy
    boxes = []
    for x, y, bw, bh, _ in dets:
        x0, y0 = max(0, int((x - bw * 0.15) * w)), max(0, int((y - bh * 0.08) * h))
        x1, y1 = min(w, int((x + bw * 1.15) * w)), min(h, int((y + bh * 1.05) * h))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        boxes.append((x0, y0, x1, y1))
        inside[int(y * h):int((y + bh) * h), int(x * w):int((x + bw) * w)] = 1
    if most:
        boxes = _merge(boxes, most)
    whole = _run(img)
    best = whole.copy()                                 # cả ảnh: vẫn giữ người nhỏ / bị che không có khung
    tiles = []
    for x0, y0, x1, y1 in boxes:
        m = _run(img[y0:y1, x0:x1])
        # mờ dần ở mép khung cắt để không lộ đường nối; ngoài khung người thì chỉ nhận chỗ lượt cả ảnh cũng thấy là người
        fh, fw = m.shape
        wy = np.minimum(1, np.minimum(np.arange(fh), np.arange(fh)[::-1]) / max(1, fh * 0.06) + 0.15)
        wx = np.minimum(1, np.minimum(np.arange(fw), np.arange(fw)[::-1]) / max(1, fw * 0.06) + 0.15)
        near = cv2.dilate((whole[y0:y1, x0:x1] > 0.35).astype(np.uint8), np.ones((9, 9), np.uint8))
        t = m * np.minimum(1, wy[:, None] * wx[None, :]) * np.maximum(near, inside[y0:y1, x0:x1])
        tiles.append(((x0, y0, x1, y1), t))
        reg = best[y0:y1, x0:x1]
        np.maximum(reg, t, out=reg)
    return best, tiles


def _work_size(rgb):
    H, W = rgb.shape[:2]
    s = min(1.0, WORK / max(H, W))
    img = cv2.resize(rgb, (max(1, int(W * s)), max(1, int(H * s))), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    return img.astype(np.float32), s


def _persons(img):
    try:
        dets = people.detect(img) or []
    except Exception:  # noqa: BLE001
        dets = []
    return sorted((d for d in dets if d[4] >= 0.4), key=lambda d: d[0])


def _snap(img, a):
    """Kéo mép vùng chọn về đúng mép người. Bản đồ của mô hình chỉ 320 điểm nên mép lệch vài điểm ảnh, chỉnh chủ thể và nền
    ngược nhau là lộ viền. Trong dải quanh mép: lấy màu người và màu nền trung bình tại chỗ (từ hai phía chắc chắn), điểm nào
    giống bên nào hơn thì thuộc bên đó. Chỗ hai bên trùng màu (áo trắng trên tường trắng) thì giữ kết quả của mô hình."""
    r = max(2, round(max(img.shape[:2]) / 230))
    solid = (a > 0.5).astype(np.uint8)
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    inner, outer = cv2.erode(solid, disk), cv2.dilate(solid, disk)
    band = (outer > 0) & (inner == 0)

    def around(sure):
        """Màu trung bình và độ tản màu của phía `sure` quanh mỗi điểm."""
        w = sure.astype(np.float32)
        n = cv2.GaussianBlur(w, (0, 0), r * 1.5) + 1e-4
        mean = cv2.GaussianBlur(img * w[..., None], (0, 0), r * 1.5) / n[..., None]
        square = cv2.GaussianBlur((img * img).sum(2) * w, (0, 0), r * 1.5) / n
        return mean, np.maximum(square - (mean * mean).sum(2), 0), n
    F, vf, nf = around(inner)
    B, vb, nb = around(1 - outer)
    d = F - B
    gap = (d * d).sum(2)
    t = ((img - B) * d).sum(2) / (gap + 1e-5)                 # 0 = màu nền, 1 = màu người
    sure = gap / (gap + 1.5 * (vf + vb) + .004) * np.minimum(1, np.minimum(nf, nb) * 12)
    sure = np.clip(sure * 1.6 - .3, 0, 1)
    out = np.where(band, a + (np.clip((t - .5) * 1.4 + .5, 0, 1) - a) * sure, solid)
    return np.clip(out, 0, 1).astype(np.float32)


def subject(rgb, most=6):
    """Vùng người trong ảnh, (h, w) float 0..1 ở cạnh dài tối đa WORK; None: không có người hoặc bản Lite không có mô hình.
    most: số lượt chạy riêng cho từng nhóm người (3 lượt thì ảnh đông người có khi chỉ còn trùng 54% với 6 lượt)."""
    if not available():
        return None
    img, _ = _work_size(rgb)
    m = _people_map(img, _persons(img), most)[0]
    return _refine(img, _snap(img, m)) if float((m > 0.5).mean()) > 0.002 else None


def analyze(rgb, dets=None):
    """rgb float 0..1 (H, W, 3) -> dict: alpha (h, w) float, inst (h, w) int16 (-1 = phần khác),
    boxes [(x, y, w, h, điểm)] chuẩn hoá, scale (h / H). Tính ở cạnh dài tối đa WORK."""
    img, s = _work_size(rgb)
    h, w = img.shape[:2]
    dets = _persons(img) if dets is None else sorted((d for d in dets if d[4] >= 0.4), key=lambda d: d[0])
    if not available():
        m = people.subject_mask(img, dets) if dets else None
        alpha = (m.astype(np.float32) / 255.0) if m is not None else np.zeros((h, w), np.float32)
        inst = _assign(alpha, dets, w, h, None)
        return {"alpha": alpha, "inst": inst, "boxes": dets, "scale": s, "model": False}
    best, tiles = _people_map(img, dets)
    alpha = _refine(img, best)
    return {"alpha": alpha, "inst": _assign(alpha, dets, w, h, tiles), "boxes": dets, "scale": s, "model": True}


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
