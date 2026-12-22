"""Tự động crop bỏ phần thừa: tìm vùng chủ thể (mặt, người, vùng nổi bật) rồi cắt theo tỉ lệ khung."""
from __future__ import annotations

import cv2
import numpy as np

from autoedit.engine import core

ANALYZE_SIZE = 900

ASPECTS = {"original": None, "3:2": 1.5, "2:3": 2 / 3, "4:3": 4 / 3, "3:4": 0.75,
           "16:9": 16 / 9, "4:5": 0.8, "5:4": 1.25, "1:1": 1.0}

_hog = None


def _people(small_rgb, dets=None):
    """Người trong ảnh (toạ độ pixel của small_rgb): YOLOX nếu có mô hình, không thì HOG.
    dets: kết quả people.detect đã có sẵn (chuẩn hoá) để khỏi chạy mô hình lần nữa."""
    if dets is None:
        from autoedit.ai import people
        try:
            dets = people.detect(small_rgb, conf=0.45)
        except Exception:  # noqa: BLE001
            dets = None
    else:
        dets = [d for d in dets if d[4] >= 0.45]
    if dets is not None:
        H, W = small_rgb.shape[:2]
        return [(x * W, y * H, w * W, h * H) for (x, y, w, h, c) in dets]
    global _hog
    if _hog is None:
        _hog = cv2.HOGDescriptor()
        _hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    s = 640 / max(small_rgb.shape[:2])
    img = cv2.resize(small_rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else small_rgb
    s = min(s, 1.0)
    bgr = cv2.cvtColor((img * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    rects, w = cv2.HOGDescriptor.detectMultiScale(_hog, bgr, winStride=(8, 8), padding=(8, 8), scale=1.05)
    out = []
    for (x, y, rw, rh), wt in zip(rects, np.ravel(w) if len(w) else []):
        if wt > 0.5:
            out.append((x / s, y / s, rw / s, rh / s))
    return out


def saliency_map(small_rgb):
    """Spectral residual saliency (Hou & Zhang 2007), trả về map [0..1] cùng kích thước."""
    g = cv2.cvtColor((small_rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    gs = cv2.resize(g, (128, int(128 * h / w))) if w >= h else cv2.resize(g, (int(128 * w / h), 128))
    f = np.fft.fft2(gs)
    log_amp = np.log(np.abs(f) + 1e-6)
    phase = np.angle(f)
    resid = log_amp - cv2.blur(log_amp, (3, 3))
    sal = np.abs(np.fft.ifft2(np.exp(resid + 1j * phase))) ** 2
    sal = cv2.GaussianBlur(sal.astype(np.float32), (0, 0), 3)
    sal = cv2.resize(sal, (w, h))
    sal -= sal.min()
    return sal / (sal.max() + 1e-9)


def subject_box(rgb, faces=None, dets=None):
    """Hộp chủ thể theo toạ độ chuẩn hoá (x0, y0, x1, y1) và danh sách mặt (chuẩn hoá)."""
    small = core.resize_long(rgb, ANALYZE_SIZE)
    H, W = small.shape[:2]
    if faces is None:
        faces = core.detect_faces(small)
    boxes, weights = [], []
    for (x, y, w, h) in faces:  # mặt -> ước lượng thân người (khoảng 7 lần chiều cao mặt)
        boxes.append((x - 2.4 * w, y - 0.8 * h, x + 3.4 * w, y + 7.5 * h))
        weights.append(w * h * 4)
    for (x, y, w, h) in _people(small, dets):
        boxes.append((x, y, x + w, y + h))
        weights.append(w * h * 0.5)
    sal = saliency_map(small)
    thr = np.percentile(sal, 93)
    ys, xs = np.nonzero(sal >= thr)
    if len(xs) > 20:
        sb = (np.percentile(xs, 5), np.percentile(ys, 5), np.percentile(xs, 95), np.percentile(ys, 95))
        if not boxes:
            boxes.append(sb)
            weights.append(1.0)
        else:
            boxes.append(sb)
            weights.append(0.0)  # chỉ dùng mở rộng nhẹ, không quyết định
    if not boxes:
        return None, []
    # giữ các chủ thể đủ lớn (>= 20% chủ thể lớn nhất); bỏ người nhỏ xa
    wmax = max(weights)
    sel = [b for b, wt in zip(boxes, weights) if wt >= 0.2 * wmax and wt > 0]
    if not sel:
        sel = boxes
    x0 = min(b[0] for b in sel); y0 = min(b[1] for b in sel)
    x1 = max(b[2] for b in sel); y1 = max(b[3] for b in sel)
    box = (max(0, x0) / W, max(0, y0) / H, min(W, x1) / W, min(H, y1) / H)
    nfaces = [(x / W, y / H, w / W, h / H) for (x, y, w, h) in faces]
    return box, nfaces


def compute_crop(img_shape, box, faces, aspect="original", min_area=0.6, padding=0.06):
    """Trả về crop chuẩn hoá (x, y, w, h). Luôn chứa chủ thể (nếu được), giữ tối thiểu min_area diện tích."""
    H, W = img_shape[:2]
    ar = ASPECTS.get(aspect) if isinstance(aspect, str) else aspect
    if ar is None:
        ar = W / H
    # khung lớn nhất có tỉ lệ ar
    if W / H > ar:
        fh, fw = H, H * ar
    else:
        fw, fh = W, W / ar
    if box is None:
        cw, ch = fw, fh
        cx, cy = W / 2, H / 2
    else:
        bx0, by0, bx1, by1 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
        bw, bh = (bx1 - bx0) * (1 + 2 * padding), (by1 - by0) * (1 + 2 * padding)
        # nhỏ nhất chứa chủ thể với tỉ lệ ar
        cw = max(bw, bh * ar)
        ch = cw / ar
        # không thu nhỏ quá min_area so với khung lớn nhất
        scale_min = np.sqrt(min_area)
        if cw < fw * scale_min:
            cw, ch = fw * scale_min, fh * scale_min
        cw, ch = min(cw, fw), min(ch, fh)
        cx = (bx0 + bx1) / 2
        cy = (by0 + by1) / 2
        if faces:  # đặt mặt chính gần đường 1/3 trên
            fx, fy, fw_, fh_ = max(faces, key=lambda f: f[2] * f[3])
            face_cy = (fy + fh_ / 2) * H
            want_cy = face_cy + ch * (0.5 - 0.33)
            # chỉ dịch nếu vẫn chứa chủ thể theo chiều dọc
            lo, hi = by1 - ch / 2, by0 + ch / 2
            cy = float(np.clip(want_cy, min(lo, hi), max(lo, hi))) if ch >= (by1 - by0) else cy
    x = float(np.clip(cx - cw / 2, 0, W - cw))
    y = float(np.clip(cy - ch / 2, 0, H - ch))
    return (x / W, y / H, cw / W, ch / H)


def auto_crop(rgb, aspect="original", min_area=0.6):
    box, faces = subject_box(rgb)
    return compute_crop(rgb.shape, box, faces, aspect, min_area), box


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
