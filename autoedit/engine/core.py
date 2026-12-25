"""Lõi xử lý ảnh tự động: cân bằng trắng, đồng bộ độ sáng theo ảnh mẫu, căn sáng mặt, gắn logo.

Mọi phép tính màu làm trên ảnh float32 [0..1] sRGB, phép đo độ sáng dùng Lab (L: 0..100).
"""
from __future__ import annotations

import io
import json
import math
import os
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

from autoedit import disk, paths
from autoedit.engine import native, raw

STATS_SIZE = 900          # cạnh dài khi đo thống kê (cho nhanh)
LUT_BINS = 1024

# ---------------------------------------------------------------- cấu hình

DEFAULT_CONFIG = {
    "white_balance": {"enabled": True, "strength": 0.9, "max_shift": 25.0, "ref_max_tint": 6.0},
    "tone_match": {"enabled": True, "strength": 0.85},
    "face": {"enabled": True, "strength": 0.85, "max_local_boost": 14.0},
    "saturation_match": {"enabled": True, "strength": 0.5, "min": 0.85, "max": 1.2},
    # khớp 12 dải màu + màu da + vùng màu khoanh tay theo preset/ảnh mẫu
    "hue_match": {"enabled": True, "strength": 0.7, "max_hue": 12.0, "max_sat": 1.25, "max_L": 6.0,
                  "L_weight": 0.5, "min_frac": 0.005, "skin_strength": 0.8, "anchor_strength": 0.9},
    # bù màu theo đời máy (ma trận lưu ở presets/cameras.json)
    "camera_calib": {"enabled": True},
    "logo": {
        "path": "",
        "path_dark": "",           # tuỳ chọn: logo bản tối, dùng khi nền chỗ đặt logo sáng
        "position": "top-center",  # top-left/top-center/top-right/bottom-left/bottom-center/bottom-right/center
        "width_ratio": 0.17,       # chiều rộng logo / chiều rộng ảnh
        "margin_ratio": 0.03,      # lề / cạnh ngắn ảnh
        "opacity": 1.0,
    },
    # Khớp màu theo ảnh mẫu (Color Mixer, tab Develop): hồ sơ đang chọn + tuỳ chọn
    "color_match": {"profile": "", "wb": True, "hsl": True, "exposure": False, "strength": 85},
    "output": {"quality": 95, "max_long_edge": 0, "suffix": "", "keep_exif": True},
    # Tab Export (kiểu LrC): thiết lập lần xuất gần nhất, khoá xem library/exporter.EXPORT_DEFAULTS;
    # thiếu khoá nào thì lấy theo "output" ở trên. export_presets: preset xuất của người dùng {tên: thiết lập}.
    "export": {},
    "export_presets": {},
    "watermarks": {},        # watermark của người dùng (Watermark Editor) {tên: spec, xem engine/watermark.py}
    # Live Ingest: thư mục con (tabs / merge_time / merge_name / merge_ingest / top), ảnh bị chép đè (update / skip),
    # thêm tên thư mục con khi xuất, preset Develop áp cho ảnh mới khi nhập, AI Auto Tone cho ảnh mới (Quick Develop)
    "live": {"subdirs": "merge_time", "raw_jpg": "raw", "dup": "update", "export_prefix": True, "preset": "", "preset_on": True, "ai_tone": False,
             "full_auto": False, "bright": False,          # tự FULL AUTO, tự Trắng da cho ảnh mới
             "copy_on": False, "copy_to": ""},     # copy_*: chép thêm một bản ảnh mới sang thư mục khác
    # lọc hỗ trợ: thang nét 0..100 (0 = rất mờ, 100 = nét); mỗi tiêu chí bật/tắt riêng và có ngưỡng
    "cull": {"require_face": False, "whole_on": True, "face_blur_on": False, "face_min": 40, "subj_blur_on": True, "subj_min": 30,
             "eyes_check": True, "eyes_emotion": True, "eyes_on": False, "eyes_min": 15,      # AI: loại ảnh mặt chính nhắm mắt (độ mở mắt 0..100)
             "clip_on": True, "max_clip_hi": 0.35, "min_L_median": 8, "burst_gap": 0.6, "keep_per_burst": 2,
             # group_off = ô "Ảnh trùng" chưa tích (không gom, không loại). Khi tích: dup_enabled = True so giờ chụp
             # + nội dung, False = loạt chụp chỉ theo giờ; giữ dup_keep / keep_per_burst ảnh tốt nhất mỗi nhóm
             "dup_enabled": True, "dup_sensitivity": "medium", "dup_window": 0.7, "dup_keep": 1,
             "group_off": True, "stack": True,
             # nhận dạng cầu thủ: mỗi người một stack; mức tách; chỉ lấy bấy nhiêu ảnh đẹp nhất (0 = tất cả)
             "players": False, "players_tight": "medium", "players_most": 0, "players_each": 0,
             # khoảnh khắc: AI nhận loại cảnh của từng ảnh; các loại không lấy; chỉ lấy bấy nhiêu ảnh (0 = tất cả; đang nhận dạng cầu thủ thì theo players_most)
             "moments": False, "moments_skip": [], "moments_most": 0},
    "app": {"incoming": "", "output": "", "ref": "", "preset": "",
            "auto_logo": True, "export_on_tag": False, "reexport": False,       # reexport: tự xuất lại ảnh đã xuất rồi sửa
            "auto_ftp": False, "analyze_open": False, "workers": 0, "ram_limit": 0, "cache_dir": "", "cache_gb": 10, "thumb_size": 180,
            "tours_on": True, "tours_seen": []},          # hướng dẫn trực quan cho người mới (đã xem module nào)
    "ftp": {"host": "", "port": 21, "user": "", "password": "", "remote_dir": "/", "tls": False,
            "passive": True, "timeout": 30},
    # dùng khi không có ảnh mẫu
    "fallback_target": {"face_L": 68.0, "L_percentiles": None, "neutral_ab": [0.0, 0.0], "chroma_median": None},
}


def deep_merge(base: dict, over: dict) -> dict:
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


_RENAMED = {"Logo CLB góc dưới phải": "Logo CES góc dưới phải"}     # watermark có sẵn đã đổi tên
DEFAULT_TARGET = os.path.join(paths.ASSETS_DIR, "mau_mac_dinh.json")
_APP_DIRS = ("logo", "ref", "presets", "_internal")


def _upgrade(v, base):
    """Giá trị do bản cũ lưu: tên đã đổi, và đường dẫn vào thư mục cài cũ (bản 1.0.2 đổi tên thư mục cài)."""
    if isinstance(v, dict):
        return {k: _upgrade(x, base) for k, x in v.items()}
    if isinstance(v, list):
        return [_upgrade(x, base) for x in v]
    if not isinstance(v, str):
        return v
    if os.path.isabs(v):
        parts = v.replace("\\", "/").split("/")
        for i in range(len(parts) - 2, 0, -1):
            if parts[i] in _APP_DIRS:
                new = os.path.join(base, *parts[i:])
                return new if os.path.exists(new) and not os.path.exists(v) else v
    return _RENAMED.get(v, v)


def load_config(path: str | None) -> dict:
    if path and not os.path.exists(path):          # bản Lite mới giải nén: chưa có cài đặt riêng, lấy file mẫu đi kèm
        path = os.path.join(os.path.dirname(path), "config_mau.json")
    if path and os.path.exists(path):
        base = os.path.dirname(os.path.abspath(path))
        with open(path, encoding="utf-8") as f:
            cfg = deep_merge(DEFAULT_CONFIG, _upgrade(json.load(f), base))
        cfg.pop("ai", None)                 # trợ lý Claude đã bỏ từ 1.4.0: không giữ lại API key cũ trong máy
        if os.path.basename((cfg["app"].get("ref") or "").replace("\\", "/")) == "ref_mau.jpg":
            cfg["app"]["ref"] = ""          # ảnh mẫu đi kèm bản cũ: nay là số đo trong app, kết quả như nhau
        for sec, k in (("logo", "path"), ("logo", "path_dark"), ("app", "ref")):
            v = cfg[sec].get(k)   # đường dẫn tương đối -> tính theo thư mục chứa config
            if v and not os.path.isabs(v):
                cfg[sec][k] = os.path.join(base, v)
        return cfg
    return deep_merge(DEFAULT_CONFIG, {})


def shrink(rgb, side):
    """Bản nhỏ cạnh dài `side`, float32 0..1. Ảnh RAW còn dữ liệu trên 1 thì cắt trước, để vùng cháy không lem sang xung quanh."""
    f = side / max(rgb.shape[:2])
    if rgb.dtype != np.float32 or float(rgb.max()) > 1:
        rgb = np.clip(rgb, 0, 1).astype(np.float32)
    return np.clip(cv2.resize(rgb, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), 0, 1)


# ---------------------------------------------------------------- I/O

def whole_jpg(data: bytes) -> bool:
    """JPG có đủ tới dấu kết thúc (FF D9) của ảnh chính không.

    Dấu này không nhất thiết nằm sát cuối file: máy Sony chèn hàng chục KB số 0 phía sau, điện thoại ghi thêm dữ liệu riêng. Ảnh nhỏ kèm
    trong file cũng có dấu kết thúc của nó, nên phải đi qua các khối đầu file rồi mới tìm."""
    if b"\xff\xd9" in data[-1024:]:
        return True
    i = 2
    while data[i:i + 1] == b"\xff" and i + 3 < len(data):
        if data[i + 1] == 0xDA:                  # bắt đầu dữ liệu ảnh: từ đây FF D9 chỉ có thể là dấu kết thúc
            return data.find(b"\xff\xd9", i) > 0
        i += 1 if data[i + 1] == 0xFF else 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return False


def is_truncated(path: str) -> bool:
    """JPG bị cắt dở (thẻ nhớ lỗi / chép chưa xong)."""
    if not path.lower().endswith((".jpg", ".jpeg")):
        return False
    try:
        with open(path, "rb") as f:
            return not whole_jpg(f.read())
    except OSError:
        return False


def load_image(path: str, headroom=False, fit=None):
    """Đọc ảnh, xoay đúng chiều theo EXIF. Trả về (rgb float32, exif bytes, icc).
    RAW: giải mã thật; headroom=True giữ cả phần vùng sáng lớn hơn 1 (pipeline tự xử lý).
    fit(rộng, cao) -> cỡ cần: thu nhỏ ngay từ bản 8 bit (không áp dụng cho RAW), trả thêm cỡ gốc."""
    if raw.is_raw(path):
        ex = raw.Header(path).getexif()
        ex[0x0112] = 1
        rgb = raw.develop(path)
        rgb = rgb if headroom else np.minimum(rgb, 1)
        return (rgb, ex.tobytes(), None) + ((rgb.shape[1::-1],) if fit else ())
    with Image.open(path) as im:
        icc = im.info.get("icc_profile")
        exif = None
        try:
            ex = im.getexif() if "exif" in im.info else None
            if ex:
                ex[0x0112] = 1  # orientation đã áp dụng
                exif = ex.tobytes()
        except Exception:
            exif = None
    u8 = load_u8(path)
    if fit is None:
        return to_float(u8), exif, icc
    size = u8.shape[1::-1]
    out = native.area(u8, *fit(*size))
    if out is None:
        out = cv2.resize(np.asarray(u8, np.float32) / 255.0, fit(*size), interpolation=cv2.INTER_AREA)
    return out, exif, icc, size


def save_image(path: str, rgb: np.ndarray, quality=95, exif=None, icc=None):
    arr = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB")
    kw = dict(quality=int(quality), subsampling=0, optimize=True)
    if exif:
        kw["exif"] = exif
    if icc:
        kw["icc_profile"] = icc
    tmp = path + ".part"
    im.save(tmp, format="JPEG", **kw)
    disk.replace(tmp, path)


def fast_load(path, max_side=None):
    """Đọc JPG nhanh: giải mã thu nhỏ ngay trong bộ giải mã (DCT scaling) như Photo Mechanic. Trả về ảnh PIL RGB.
    RAW: dùng JPG máy ảnh nhúng trong file."""
    if raw.is_raw(path):
        return raw.preview(path, max_side) if max_side else raw.full_view(path)
    return ImageOps.exif_transpose(open_small(path, max_side)).convert("RGB")


_TURN = {2: lambda a: cv2.flip(a, 1), 3: lambda a: cv2.rotate(a, cv2.ROTATE_180), 4: lambda a: cv2.flip(a, 0), 5: cv2.transpose,
         6: lambda a: cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE), 7: lambda a: cv2.flip(cv2.transpose(a), -1),
         8: lambda a: cv2.rotate(a, cv2.ROTATE_90_COUNTERCLOCKWISE)}
_REDUCED = {1: 0, 2: cv2.IMREAD_REDUCED_GRAYSCALE_2, 4: cv2.IMREAD_REDUCED_GRAYSCALE_4, 8: cv2.IMREAD_REDUCED_GRAYSCALE_8}


def load_u8(path, max_side=None, data=None):
    """Như np.asarray(fast_load(...)): từng điểm ảnh giống hệt nhưng nhanh hơn 2-3 lần, vì giải mã thẳng vào mảng thay vì
    chép qua lại trong Pillow. data: nội dung file nếu đã đọc sẵn."""
    if raw.is_raw(path):
        return np.asarray(fast_load(path, max_side))
    if data is None:
        with open(path, "rb") as f:
            data = f.read()
    im = Image.open(io.BytesIO(data))
    full = im.size[0]
    im = open_small(im, max_side)
    k = next((k for k in _REDUCED if -(-full // k) == im.size[0]), 0)
    if k and im.format in ("JPEG", "MPO") and im.mode in ("RGB", "L") and whole_jpg(data):      # file cắt dở: để Pillow
        a = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR_RGB | cv2.IMREAD_IGNORE_ORIENTATION | _REDUCED[k])
        if a is not None and a.shape[1::-1] == im.size:
            turn = _TURN.get(im.getexif().get(0x0112, 1))
            return turn(a) if turn else a
    return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))


def open_small(file, max_side):
    """Mở ảnh, đặt sẵn cỡ giải mã nhỏ nhất đủ cho max_side (chưa giải mã; .size là cỡ sẽ ra)."""
    im = file if isinstance(file, Image.Image) else Image.open(file)
    if max_side and im.format in ("JPEG", "MPO"):
        w, h = im.size
        s = max_side / max(w, h)
        if s < 1:
            im.draft("RGB", (max(1, int(w * s)), max(1, int(h * s))))
    return im


def load_rgb(path, side, develop=False):
    """Ảnh float32 0..1, cạnh dài tối đa `side`. develop: ảnh RAW thì giải mã thật thay vì lấy JPG nhúng (có thể > 1)."""
    if develop and raw.is_raw(path):
        return raw.develop(path, side)
    return to_float(load_u8(path, side), side)


def to_float(u8, side=1 << 30):
    """Ảnh RGB uint8 -> float32 0..1, cạnh dài tối đa `side`. Bằng Rust: một lượt, không qua bản float cỡ gốc."""
    h, w = u8.shape[:2]
    s = min(1.0, side / max(h, w))
    out = native.area(u8, round(w * s), round(h * s))
    return resize_long(np.asarray(u8, np.float32) / 255.0, side) if out is None else out


def resize_long(rgb: np.ndarray, long_edge: int) -> np.ndarray:
    h, w = rgb.shape[:2]
    s = long_edge / max(h, w)
    if s >= 1:
        return rgb
    return cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------- màu cơ bản

def to_lab(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab)


def from_lab(lab):
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)


def srgb_to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((np.maximum(x, 0) + 0.055) / 1.055) ** 2.4).astype(np.float32)


def _linear_to_srgb_exact(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055).astype(np.float32)


_TO_SRGB = _linear_to_srgb_exact(np.linspace(0, 1, 65536, dtype=np.float64))


def _has_lut16():
    try:
        return cv2.LUT(np.zeros((1, 1), np.uint16), np.zeros(65536, np.float32)).shape == (1, 1)
    except cv2.error:
        return False


_LUT16 = _has_lut16()


def lut16(i, table, out=None):
    """table[i] với i là uint16, bảng 65536 số thực. OpenCV từ 4.12 tra nhanh gấp 10 lần numpy."""
    if _LUT16 and i.size and (i.ndim == 2 or i.ndim == 3 and i.shape[2] <= 4) and table.shape == (65536,):
        r = cv2.LUT(i, table, dst=out)
        return r if r.shape == i.shape else r.reshape(i.shape)
    if out is None:
        return table[i]
    out[...] = table[i]
    return out


def linear_to_srgb(x):
    """Tuyến tính -> sRGB bằng bảng tra 65536 mức (nhanh, sai số < 0.0003)."""
    return lut16(np.clip(np.asarray(x) * 65535 + 0.5, 0, 65535).astype(np.uint16), _TO_SRGB)


# ---------------------------------------------------------------- phát hiện mặt

_cascades = None


def _get_cascades():
    global _cascades
    if _cascades is None:
        d = cv2.data.haarcascades
        _cascades = [cv2.CascadeClassifier(os.path.join(d, n))
                     for n in ("haarcascade_frontalface_alt2.xml", "haarcascade_profileface.xml")]
    return _cascades


def detect_faces(small_rgb: np.ndarray):
    """Trả về list (x, y, w, h) trên ảnh small. Dùng AI dò mặt (YuNet) nếu có mô hình, không thì Haar."""
    try:
        from autoedit.ai import faceai
        if faceai.available():
            return faceai.faces_px(small_rgb)
    except Exception:  # noqa: BLE001  (mô hình hỏng -> Haar)
        pass
    return detect_faces_haar(small_rgb)


def detect_faces_haar(small_rgb: np.ndarray):
    """Bộ dò mặt cổ điển (Haar) — dự phòng khi thiếu mô hình AI."""
    gray = cv2.cvtColor((small_rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    gray = cv2.equalizeHist(gray)
    h, w = gray.shape
    min_side = max(24, int(min(h, w) * 0.04))
    faces = []
    front, profile = _get_cascades()
    for casc, flip in ((front, False), (profile, False), (profile, True)):
        g = cv2.flip(gray, 1) if flip else gray
        found = casc.detectMultiScale(g, scaleFactor=1.1, minNeighbors=7, minSize=(min_side, min_side))
        for (x, y, fw, fh) in (found if len(found) else []):
            if flip:
                x = w - x - fw
            faces.append((int(x), int(y), int(fw), int(fh)))
    # loại khung nhầm: vùng phẳng (sàn, tường) hoặc màu không thể là da (xanh lam/xanh lá đậm)
    lab = to_lab(small_rgb)
    good = []
    for (x, y, fw, fh) in faces:
        r = lab[y + fh // 4:y + 3 * fh // 4, x + fw // 4:x + 3 * fw // 4].reshape(-1, 3)
        if len(r) < 10:
            continue
        if r[:, 0].std() < 4.0:
            continue
        ma, mb = float(np.median(r[:, 1])), float(np.median(r[:, 2]))
        if ma + mb < -6 or mb < -10:
            continue
        good.append((x, y, fw, fh))
    faces = good
    # gộp các khung chồng nhau
    faces.sort(key=lambda f: -f[2] * f[3])
    kept = []
    for f in faces:
        if all(_iou(f, k) < 0.3 for k in kept):
            kept.append(f)
    return kept[:8]


def _iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    return inter / float(aw * ah + bw * bh - inter + 1e-6)


def face_skin_pixels(lab_small, faces):
    """Lấy pixel da (vùng giữa khung mặt, lọc theo màu) -> (L, a, b) hoặc None."""
    pts = []
    for (x, y, w, h) in faces:
        cx0, cx1 = x + int(w * 0.25), x + int(w * 0.75)
        cy0, cy1 = y + int(h * 0.30), y + int(h * 0.80)
        reg = lab_small[cy0:cy1, cx0:cx1].reshape(-1, 3)
        if len(reg):
            pts.append(reg)
    if not pts:
        return None
    p = np.concatenate(pts)
    # bỏ tóc/mắt (quá tối) và vùng cháy
    p = p[(p[:, 0] > 8) & (p[:, 0] < 97)]
    return p if len(p) > 50 else None


# ---------------------------------------------------------------- đo đạc

@dataclass
class Stats:
    L_percentiles: list           # L ở các mức 0..100% (101 giá trị)
    neutral_ab: list              # (a, b) trung bình vùng gần trung tính
    neutral_frac: float
    chroma_median: float
    face_L: float | None
    face_ab: list | None
    n_faces: int
    faces: list = field(default_factory=list)  # toạ độ trên ảnh small
    scale: float = 1.0


def estimate_neutral(lab_small, exclude_mask=None):
    """Ước lượng ám màu theo "điểm trắng": lấy 5% pixel sáng nhất còn ít màu (áo trắng, giày,
    vạch sân, tường trắng...), bỏ vùng cháy hẳn và vùng mặt. Trả về ((a, b), độ tin cậy 0..1)."""
    L, a, b = lab_small[..., 0], lab_small[..., 1], lab_small[..., 2]
    C = np.hypot(a, b)
    ok = (L > 25) & (L < 98.5) & (C < 25)
    if exclude_mask is not None:
        ok &= ~exclude_mask
    if ok.sum() < 200:
        return [0.0, 0.0], 0.0
    thr = np.percentile(L[ok], 95)
    sel = ok & (L >= thr)
    sa, sb = a[sel], b[sel]
    ea, eb = float(np.median(sa)), float(np.median(sb))
    # độ tin cậy: các điểm trắng có đồng nhất màu không, và đủ sáng không
    spread = float(np.median(np.hypot(sa - ea, sb - eb)))
    conf = float(np.clip((15 - spread) / 6, 0, 1) * np.clip((thr - 40) / 20, 0, 1))
    clip_frac = float(np.mean(L > 97))       # ảnh cháy nhiều: vùng trắng thật đã mất
    conf *= float(np.clip((0.25 - clip_frac) / 0.15, 0, 1))
    return [ea, eb], conf


def measure(rgb: np.ndarray, detect=True) -> Stats:
    h, w = rgb.shape[:2]
    scale = min(1.0, STATS_SIZE / max(h, w))
    small = cv2.resize(rgb, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA) if scale < 1 else rgb
    lab = to_lab(small)
    faces = detect_faces(small) if detect else []
    skin_mask = np.zeros(lab.shape[:2], bool)
    for (x, y, fw, fh) in faces:
        skin_mask[y:y + fh, x:x + fw] = True
    neutral_ab, frac = estimate_neutral(lab, skin_mask)
    skin = face_skin_pixels(lab, faces) if faces else None
    L = lab[..., 0]
    return Stats(
        L_percentiles=np.percentile(L, np.arange(101)).astype(float).tolist(),
        neutral_ab=neutral_ab,
        neutral_frac=float(frac),
        chroma_median=float(np.median(np.hypot(lab[..., 1], lab[..., 2]))),
        face_L=float(np.median(skin[:, 0])) if skin is not None else None,
        face_ab=[float(np.median(skin[:, 1])), float(np.median(skin[:, 2]))] if skin is not None else None,
        n_faces=len(faces),
        faces=faces,
        scale=scale,
    )


def _clamp_ab(ab, m):
    mag = math.hypot(*ab)
    return list(ab) if mag <= m else [ab[0] * m / mag, ab[1] * m / mag]


def target_from_rgb(rgb, config: dict, source=None) -> dict:
    """Đo ảnh 'ưng ý' thành thông số đích."""
    from autoedit.engine import colorprofile
    fb = config["fallback_target"]
    s = measure(rgb)
    lab = to_lab(resize_long(rgb, colorprofile.MEASURE_SIDE))
    return {
        "source": source,
        "L_percentiles": s.L_percentiles,
        "neutral_ab": _clamp_ab(s.neutral_ab, config["white_balance"].get("ref_max_tint", 6.0)),
        "chroma_median": s.chroma_median,
        "face_L": s.face_L if s.face_L is not None else fb["face_L"],
        "face_ab": s.face_ab,
        "face_found_in_ref": s.face_L is not None,
        "hue_bins": colorprofile.hue_stats(lab),
    }


def build_target(ref_path: str | None, config: dict) -> dict:
    """Thông số đích: đo từ ảnh ref_path nếu có, không thì dùng màu mặc định của app (số đo sẵn, không cần file ảnh)."""
    if ref_path and os.path.exists(ref_path):
        rgb, _, _ = load_image(ref_path)
        return target_from_rgb(rgb, config, os.path.basename(ref_path))
    with open(DEFAULT_TARGET, encoding="utf-8") as f:
        t = json.load(f)
    t["neutral_ab"] = _clamp_ab(t["neutral_ab"], config["white_balance"].get("ref_max_tint", 6.0))
    t["by_scene"] = True
    return t


def scene_target(rgb, target):
    """Đích "Mặc định" của Auto màu đo từ ảnh ban ngày: ảnh sân cỏ buổi tối mà theo nó thì nền đen thành xám. Ảnh nào là sân đêm thì
    dùng đích riêng (assets/auto_mau/san_co_dem.json). Người dùng đã chọn đích cụ thể thì giữ đúng đích đó."""
    if not target.get("by_scene"):
        return target
    from autoedit.engine import colormatch, colorprofile
    small = resize_long(rgb, 420)
    night = colormatch.night_pitch(small, colormatch.band_stats(small)) >= .5
    return night and colorprofile.load_preset("", "@san_co_dem") or target


# ---------------------------------------------------------------- các bước chỉnh

def apply_white_balance(rgb, stats: Stats, target, cfg):
    """Đưa vùng trung tính về (a,b) đích bằng hệ số nhân kênh trong không gian tuyến tính."""
    ea, eb = stats.neutral_ab
    ta, tb = target["neutral_ab"]
    da, db = ea - ta, eb - tb
    mag = math.hypot(da, db)
    strength = cfg["strength"]
    strength *= stats.neutral_frac          # độ tin cậy của phép đo điểm trắng
    if mag > cfg["max_shift"]:               # lệch quá lớn thường là màu cảnh, không phải ám
        strength *= cfg["max_shift"] / mag
    if mag < 0.8 or strength <= 0:
        return rgb, {"wb_shift_ab": [0.0, 0.0]}
    # màu của "xám" hiện tại vs xám đích, tính trong linear RGB
    Lr = 60.0
    cur = from_lab(np.array([[[Lr, ea, eb]]], np.float32))[0, 0]
    tgt = from_lab(np.array([[[Lr, ea - da * strength, eb - db * strength]]], np.float32))[0, 0]
    cur_l, tgt_l = srgb_to_linear(cur), srgb_to_linear(tgt)
    gains = tgt_l / np.maximum(cur_l, 1e-4)
    # giữ nguyên độ sáng (luminance)
    Y = np.array([0.2126, 0.7152, 0.0722])
    gains = gains * (np.dot(Y, cur_l) / max(np.dot(Y, cur_l * gains), 1e-6))
    gains = np.clip(gains, 0.6, 1.6).astype(np.float32)
    # áp bằng bảng tra 1D cho từng kênh (nhanh hơn nhiều so với tính lũy thừa trên từng pixel)
    xs = np.linspace(0, 1, 4096, dtype=np.float32)
    lin = srgb_to_linear(xs)
    idx = np.clip(rgb * 4095 + 0.5, 0, 4095).astype(np.int16)
    out = np.empty_like(rgb)
    for c in range(3):
        lut = linear_to_srgb(lin * gains[c]).astype(np.float32)
        out[..., c] = lut[idx[..., c]]
    return out, {"wb_shift_ab": [round(-da * strength, 2), round(-db * strength, 2)],
                 "wb_gains": [round(float(g), 3) for g in gains]}


def _smooth_monotone(lut):
    k = 15
    pad = np.pad(lut, k, mode="edge")
    lut = np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    return np.maximum.accumulate(lut)


def tone_lut(src_pct, dst_pct, strength):
    """LUT trên L (0..100) đưa phân bố độ sáng ảnh về gần ảnh mẫu."""
    src = np.maximum.accumulate(np.asarray(src_pct, np.float64))
    dst = np.maximum.accumulate(np.asarray(dst_pct, np.float64))
    # bỏ 1% hai đầu cho ổn định, neo 0->0, 100->100
    xs = np.concatenate([[0.0], src[1:100], [100.0]])
    ys = np.concatenate([[0.0], dst[1:100], [100.0]])
    xs = np.maximum.accumulate(xs + np.arange(len(xs)) * 1e-6)
    grid = np.linspace(0, 100, LUT_BINS)
    mapped = np.interp(grid, xs, ys)
    # giới hạn độ dốc để không tạo dải màu / tương phản gắt
    slope = np.diff(mapped, prepend=0) / (100 / (LUT_BINS - 1))
    slope[0] = 1.0
    slope = np.clip(slope, 0.4, 2.2)
    mapped = np.cumsum(slope) * (100 / (LUT_BINS - 1))
    mapped -= mapped[0]
    mapped = mapped * (100.0 / mapped[-1])
    lut = grid + (mapped - grid) * strength
    return _smooth_monotone(lut).astype(np.float32)


def apply_L_lut(lab, lut):
    """Áp đường cong lên kênh L bằng bảng tra (4096 mức, đủ mịn: 0.025 L)."""
    fine = np.interp(np.linspace(0, LUT_BINS - 1, 4096), np.arange(LUT_BINS), lut).astype(np.float32)
    idx = np.clip(lab[..., 0] * (4095 / 100.0) + 0.5, 0, 4095).astype(np.int16)
    lab = lab.copy()
    lab[..., 0] = fine[idx]
    return lab


def gamma_lut(cur, tgt):
    """Đường cong gamma đưa L=cur -> L=tgt (giữ 0 và 100)."""
    cur = float(np.clip(cur, 3, 97))
    tgt = float(np.clip(tgt, 3, 97))
    g = math.log(tgt / 100) / math.log(cur / 100)
    g = float(np.clip(g, 0.5, 1.8))
    grid = np.linspace(0, 100, LUT_BINS)
    return (100 * (grid / 100) ** g).astype(np.float32), g


def face_adjust(lab, stats: Stats, target, cfg, full_shape):
    """Căn sáng mặt: phần lớn chỉnh toàn ảnh, phần còn thiếu bù cục bộ quanh mặt (mềm)."""
    info = {}
    if stats.face_L is None or not cfg["enabled"]:
        return lab, info
    # đo lại mặt sau các bước trước
    s = stats.scale
    small = cv2.resize(lab, (max(1, round(full_shape[1] * s)), max(1, round(full_shape[0] * s))),
                       interpolation=cv2.INTER_AREA) if s < 1 else lab
    skin = face_skin_pixels(small, stats.faces)
    if skin is None:
        return lab, info
    cur = float(np.median(skin[:, 0]))
    tgt = cur + (target["face_L"] - cur) * cfg["strength"]
    info["face_L_before"] = round(cur, 1)
    if abs(tgt - cur) < 2.0:
        info["face_L_after"] = round(cur, 1)
        return lab, info
    # 1) chỉnh toàn cục tối đa 60% khoảng cách (tránh làm cháy nền)
    glob_tgt = cur + (tgt - cur) * 0.6
    lut, g = gamma_lut(cur, glob_tgt)
    lab = apply_L_lut(lab, lut)
    info["face_global_gamma"] = round(g, 3)
    # 2) phần còn lại: tăng/giảm cục bộ vùng mặt + cổ, feather mềm
    remain = float(np.clip(tgt - glob_tgt, -cfg["max_local_boost"], cfg["max_local_boost"]))
    if abs(remain) > 0.5:
        H, W = lab.shape[:2]
        # tạo mặt nạ ở độ phân giải nhỏ (toạ độ mặt đang ở ảnh small) rồi phóng lên: nhanh
        sh, sw = max(1, round(H * s)), max(1, round(W * s))
        mask = np.zeros((sh, sw), np.float32)
        for (x, y, w, h) in stats.faces:
            cv2.ellipse(mask, (int(x + w / 2), int(y + h * 0.6)), (int(w * 0.9), int(h * 1.2)), 0, 0, 360, 1.0, -1)
        sigma = max(2.0, max(f[2] for f in stats.faces) * 0.5)
        mask = cv2.GaussianBlur(mask, (0, 0), sigma)
        if (sh, sw) != (H, W):
            mask = cv2.resize(mask, (W, H), interpolation=cv2.INTER_LINEAR)
        mask = np.clip(mask, 0, 1)
        L = lab[..., 0]
        # tăng theo tỉ lệ, giảm dần ở vùng rất sáng/rất tối để không cháy, không xám đen
        weight = np.clip(L / 30.0, 0, 1) * np.clip((100 - L) / 15.0, 0, 1)
        lab = lab.copy()
        lab[..., 0] = np.clip(L + remain * mask * weight, 0, 100)
        info["face_local_boost"] = round(remain, 2)
    info["face_L_after"] = round(tgt, 1)
    return lab, info


def apply_saturation(lab, cur_chroma, target_chroma, cfg):
    if not cfg["enabled"] or not target_chroma or not cur_chroma or cur_chroma < 1:
        return lab, {}
    ratio = (target_chroma / cur_chroma)
    ratio = 1 + (ratio - 1) * cfg["strength"]
    ratio = float(np.clip(ratio, cfg["min"], cfg["max"]))
    if abs(ratio - 1) < 0.02:
        return lab, {"chroma_scale": 1.0}
    lab = lab.copy()
    lab[..., 1:] *= ratio
    return lab, {"chroma_scale": round(ratio, 3)}


# ---------------------------------------------------------------- logo

_logo_cache = {}


def _load_logo(path):
    if path not in _logo_cache:
        with Image.open(path) as im:
            im = im.convert("RGBA")
        _logo_cache[path] = np.asarray(im, dtype=np.float32) / 255.0
    return _logo_cache[path]


def logo_box(img_shape, logo_shape, cfg):
    H, W = img_shape[:2]
    lw = max(1, int(W * cfg["width_ratio"]))
    lh = max(1, int(logo_shape[0] * lw / logo_shape[1]))
    m = int(min(H, W) * cfg["margin_ratio"])
    pos = cfg["position"]
    vert, _, horiz = pos.partition("-") if pos != "center" else ("center", "", "center")
    x = {"left": m, "center": (W - lw) // 2, "right": W - lw - m}[horiz]
    y = {"top": m, "center": (H - lh) // 2, "bottom": H - lh - m}[vert]
    return x, y, lw, lh


def apply_logo(rgb, cfg, own=False):
    path = cfg.get("path")
    if not path or not os.path.exists(path):
        return rgb, {}
    logo = _load_logo(path)
    x, y, lw, lh = logo_box(rgb.shape, logo.shape, cfg)
    chosen = path
    dark = cfg.get("path_dark")
    if dark and os.path.exists(dark):
        region = rgb[y:y + lh, x:x + lw]
        bg_L = float(np.mean(to_lab(np.ascontiguousarray(region))[..., 0]))
        if bg_L > 60:
            logo = _load_logo(dark)
            chosen = dark
            x, y, lw, lh = logo_box(rgb.shape, logo.shape, cfg)
    lg = cv2.resize(logo, (lw, lh), interpolation=cv2.INTER_AREA if lw < logo.shape[1] else cv2.INTER_CUBIC)
    alpha = np.clip(lg[..., 3:4] * float(cfg.get("opacity", 1.0)), 0, 1)
    out = rgb if own else rgb.copy()
    roi = out[y:y + lh, x:x + lw]
    # chỉ phần nằm trong ảnh
    lg = lg[:roi.shape[0], :roi.shape[1]]
    alpha = alpha[:roi.shape[0], :roi.shape[1]]
    out[y:y + roi.shape[0], x:x + roi.shape[1]] = roi * (1 - alpha) + lg[..., :3] * alpha
    return out, {"logo": os.path.basename(chosen)}


# ---------------------------------------------------------------- pipeline

def process_array(rgb: np.ndarray, target: dict, config: dict, color=True, logo=True):
    """Auto màu: cân bằng trắng, khớp độ sáng, căn sáng mặt, bão hoà theo `target`, rồi gắn logo. Trả về (ảnh, thông tin)."""
    info = {}
    if config["output"].get("max_long_edge"):
        rgb = resize_long(rgb, int(config["output"]["max_long_edge"]))
    if not color:
        if logo:
            rgb, linfo = apply_logo(rgb, config["logo"])
            info.update(linfo)
        return rgb, info
    target = scene_target(rgb, target)
    stats = measure(rgb, detect=config["face"]["enabled"])
    info.update(n_faces=stats.n_faces, L_median_before=round(stats.L_percentiles[50], 1),
                cast_ab_before=[round(v, 2) for v in stats.neutral_ab])

    # 1) cân bằng trắng
    if config["white_balance"]["enabled"]:
        wb = config["white_balance"]
        rgb, wb = apply_white_balance(rgb, stats, target, {**wb, "strength": wb["strength"] * target.get("wb_strength", 1.0)})
        info.update(wb)

    lab = to_lab(rgb)

    # 2) đồng bộ phân bố độ sáng theo ảnh mẫu (hoặc chỉ căn trung vị nếu không có mẫu). keep_tone: nền mỗi ảnh một khác nên chỉ căn mặt
    if config["tone_match"]["enabled"] and not target.get("keep_tone"):
        cur_pct = np.percentile(lab[::4, ::4, 0], np.arange(101))
        if target.get("L_percentiles"):
            lut = tone_lut(cur_pct, target["L_percentiles"], config["tone_match"]["strength"])
        else:  # không có mẫu: đưa trung vị về ~50 nhẹ nhàng
            lut, _ = gamma_lut(cur_pct[50], cur_pct[50] + (52 - cur_pct[50]) * 0.6)
        lab = apply_L_lut(lab, lut)

    # 3) căn sáng mặt
    lab, finfo = face_adjust(lab, stats, target, config["face"], rgb.shape)
    info.update(finfo)

    # 4) đồng bộ độ bão hoà (bù khác biệt profile màu giữa các máy)
    cur_chroma = float(np.median(np.hypot(lab[::4, ::4, 1], lab[::4, ::4, 2])))
    lab, sinfo = apply_saturation(lab, cur_chroma, target.get("chroma_median"), config["saturation_match"])
    info.update(sinfo)

    # 5) khớp từng dải màu / màu da / vùng màu chuẩn theo preset
    hm = config.get("hue_match") or {}
    if hm.get("enabled", True) and (target.get("hue_bins") or target.get("anchors")):
        from autoedit.engine import colorprofile
        lab, hinfo = colorprofile.match_hues(lab, stats, target, hm)
        info.update(hinfo)

    rgb = from_lab(lab)
    info["L_median_after"] = round(float(np.median(lab[::4, ::4, 0])), 1)

    # 6) logo
    if logo:
        rgb, linfo = apply_logo(rgb, config["logo"])
        info.update(linfo)
    return rgb, info
