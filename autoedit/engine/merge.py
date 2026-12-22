"""Photo Merge kiểu Lightroom Classic: Panorama, HDR, HDR Panorama (không Qt — chạy ở luồng nền).

- HDR: căn ảnh (AlignMTB, chịu được lệch tay nhẹ) rồi gộp phơi sáng Mertens (exposure fusion: không cần thời gian
  phơi sáng, hợp với JPG), có tuỳ chọn khử bóng ma (vật chuyển động giữa các tấm) bằng cách lấy vùng chuyển động
  từ tấm phơi sáng giữa.
- Panorama: OpenCV Stitcher (dò điểm đặc trưng, ước lượng camera, chiếu cầu / phẳng, hoà mép nối), tự cắt viền
  đen (khung chữ nhật lớn nhất nằm trọn trong vùng có ảnh).
- HDR Panorama: chia ảnh thành các bộ bracket (theo bù sáng EXIF, hoặc số tấm mỗi bộ), gộp HDR từng bộ rồi ghép.
Mọi hàm nhận / trả rgb float32 0..1.
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from autoedit.engine import core


class MergeError(Exception):
    pass


def _u8(rgb):
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)


def load(paths, side=None):
    return [core.load_rgb(p, side) if side else core.load_image(p)[0] for p in paths]


# ------------------------------------------------------------------ HDR
def hdr(images, align=True, deghost="off", progress=None):
    """Gộp các tấm bracket (cùng khung hình, khác phơi sáng) thành 1 ảnh dải sáng rộng."""
    if len(images) < 2:
        raise MergeError("HDR cần ít nhất 2 ảnh khác độ phơi sáng")
    h = min(i.shape[0] for i in images)
    w = min(i.shape[1] for i in images)
    u8 = [_u8(i[:h, :w]) for i in images]
    if align:
        cv2.createAlignMTB().process(u8, u8)
    if progress:
        progress(0.4)
    fused = cv2.createMergeMertens().process([u.astype(np.float32) / 255.0 for u in u8])
    out = np.clip(fused, 0, None)
    if deghost != "off":
        out = _deghost(u8, out, {"low": 0.10, "medium": 0.07, "high": 0.045}.get(deghost, 0.07))
    out = _normalize(out)
    if progress:
        progress(1.0)
    return out.astype(np.float32)


def _deghost(u8, fused, thr):
    """Vùng có vật chuyển động (các tấm lệch nhau nhiều sau khi bù sáng) lấy từ tấm phơi sáng giữa."""
    imgs = [u.astype(np.float32) / 255.0 for u in u8]
    means = [float(i.mean()) for i in imgs]
    ref = imgs[int(np.argsort(means)[len(means) // 2])]
    rl = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY)
    diff = np.zeros(rl.shape, np.float32)
    for im in imgs:
        g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
        g = g * (rl.mean() / max(g.mean(), 1e-4))                  # bù độ sáng trước khi so
        diff = np.maximum(diff, np.abs(cv2.GaussianBlur(g - rl, (0, 0), 3)))
    m = cv2.GaussianBlur((diff > thr).astype(np.float32), (0, 0), 6)[..., None]
    refn = ref * (float(np.percentile(fused, 50)) / max(float(np.percentile(ref, 50)), 1e-4))
    return fused * (1 - m) + refn * m


def _normalize(rgb):
    """Kéo dải sáng về 0..1 nhẹ nhàng (giữ điểm trắng / đen như LrC trước khi bạn chỉnh tiếp ở Develop)."""
    lo, hi = np.percentile(rgb, 0.05), np.percentile(rgb, 99.95)
    return np.clip((rgb - lo) / max(hi - lo, 1e-4), 0, 1)


# ------------------------------------------------------------------ Panorama
def panorama(images, projection="spherical", auto_crop=True, progress=None):
    if len(images) < 2:
        raise MergeError("Panorama cần ít nhất 2 ảnh chồng lấp nhau")
    mode = cv2.Stitcher_SCANS if projection == "flat" else cv2.Stitcher_PANORAMA
    st = cv2.Stitcher_create(mode)
    st.setPanoConfidenceThresh(0.6)
    if progress:
        progress(0.1)
    status, pano = st.stitch([cv2.cvtColor(_u8(i), cv2.COLOR_RGB2BGR) for i in images])
    if status != cv2.Stitcher_OK or pano is None:
        raise MergeError({cv2.Stitcher_ERR_NEED_MORE_IMGS: "Không tìm đủ điểm chung giữa các ảnh — các tấm cần "
                                                           "chồng lấp nhau ~30 %",
                          cv2.Stitcher_ERR_HOMOGRAPHY_EST_FAIL: "Không ước lượng được vị trí máy giữa các tấm",
                          cv2.Stitcher_ERR_CAMERA_PARAMS_ADJUST_FAIL: "Không căn chỉnh được thông số máy"}
                         .get(status, f"Ghép panorama thất bại (mã {status})"))
    rgb = cv2.cvtColor(pano, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    if auto_crop:
        rgb = crop_valid(rgb, pano)
    if progress:
        progress(1.0)
    return rgb


def crop_valid(rgb, bgr_u8=None):
    """Cắt lấy khung chữ nhật lớn nhất nằm trọn trong vùng có ảnh (bỏ viền đen sau khi chiếu)."""
    src = bgr_u8 if bgr_u8 is not None else _u8(rgb)
    mask = (cv2.cvtColor(src, cv2.COLOR_BGR2GRAY) > 0).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    x, y, w, h = cv2.boundingRect(mask)
    x0, y0, x1, y1 = x, y, x + w, y + h
    for _ in range(4000):                 # thu dần cạnh nào còn nhiều điểm trống nhất
        sub = mask[y0:y1, x0:x1]
        if sub.size == 0:
            break
        miss = {"t": 1 - sub[0].mean(), "b": 1 - sub[-1].mean(), "l": 1 - sub[:, 0].mean(), "r": 1 - sub[:, -1].mean()}
        k = max(miss, key=miss.get)
        if miss[k] <= 0.0:
            break
        if k == "t":
            y0 += 1
        elif k == "b":
            y1 -= 1
        elif k == "l":
            x0 += 1
        else:
            x1 -= 1
        if x1 - x0 < 16 or y1 - y0 < 16:
            return rgb
    return rgb[y0:y1, x0:x1]


# ------------------------------------------------------------------ HDR Panorama
def exposure_bias(path):
    """Bù sáng EXIF (EV) của ảnh, None nếu không có."""
    try:
        with Image.open(path) as im:
            v = im.getexif().get_ifd(0x8769).get(0x9204)
        return None if v is None else round(float(v), 2)
    except Exception:  # noqa: BLE001
        return None


def bracket_sets(paths, per_set=None):
    """Chia ảnh (theo thứ tự chụp) thành các bộ bracket. per_set None: đoán theo bù sáng EXIF lặp lại."""
    n = len(paths)
    if not per_set:
        evs = [exposure_bias(p) for p in paths]
        if all(v is not None for v in evs):
            for k in range(2, min(9, n) + 1):           # chu kỳ nhỏ nhất lặp lại đúng mẫu bù sáng
                if n % k == 0 and len(set(evs[:k])) == k and all(evs[i] == evs[i % k] for i in range(n)):
                    per_set = k
                    break
    if not per_set or n % per_set:
        raise MergeError("Không đoán được số tấm mỗi bộ bracket — hãy chọn số tấm / bộ trong hộp thoại")
    return [paths[i:i + per_set] for i in range(0, n, per_set)]


def hdr_panorama(path_sets, side=None, align=True, deghost="off", projection="spherical", auto_crop=True,
                 progress=None):
    fused = []
    for i, s in enumerate(path_sets):
        fused.append(hdr(load(s, side), align=align, deghost=deghost))
        if progress:
            progress(0.7 * (i + 1) / len(path_sets))
    return panorama(fused, projection, auto_crop)
