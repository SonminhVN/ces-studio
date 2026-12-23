"""Bộ ảnh demo của chế độ Learn: từ một ảnh có sẵn trong app, tạo ra các lỗi thường gặp khi chụp sự kiện."""
from __future__ import annotations

import os

import cv2
import numpy as np
from PIL import Image

from autoedit import disk, paths
from autoedit.engine import core

SOURCE = "demo/demo.jpg"
NAMES = {"ok": "01_thi_dau", "burst1": "02_lien_tiep_net", "burst2": "03_lien_tiep_rung", "burst3": "04_lien_tiep_net", "dark": "05_thieu_sang",
         "over": "06_chay_sang", "warm": "07_am_vang", "tilt": "08_nghieng", "noise": "09_nhieu_hat", "blur": "10_mat_net",
         "face": "11_chan_dung", "tall": "12_anh_doc", "flick1": "13_nhay_den", "flick2": "14_nhay_den"}


def _gain(x, *g):
    """Nhân sáng từng kênh trong ánh sáng tuyến tính, như lúc máy ảnh thu sáng."""
    v = core.srgb_to_linear(np.arange(256, dtype=np.float32) / 255)
    lut = np.stack([core.linear_to_srgb(np.clip(v * k, 0, 1)) for k in (g * 3)[:3]], 1)
    return cv2.LUT(x, (lut * 255 + .5).astype(np.uint8)[:, None])


def _crop(x, x0, y0, x1, y1, w=None):
    h0, w0 = x.shape[:2]
    c = x[int(y0 * h0):int(y1 * h0), int(x0 * w0):int(x1 * w0)]
    return cv2.resize(c, (w, round(w * c.shape[0] / c.shape[1])), interpolation=cv2.INTER_CUBIC) if w else c


def _bands(phase):
    """Sọc tối ngang do đèn nháy theo điện lưới."""
    def f(x):
        y = np.arange(x.shape[0]) / x.shape[0]
        k = (1 - .42 * (.5 + .5 * np.sin(2 * np.pi * (2.2 * y + phase))) ** 2) ** (1 / 2.2)
        k = np.repeat((k[:, None, None] * 255).astype(np.uint8), x.shape[1], 1)
        return cv2.multiply(x, cv2.merge([k, k, cv2.convertScaleAbs(k, alpha=.98)]), scale=1 / 255)
    return f


def _tilt(x):
    h, w = x.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 4, 1.13)
    return cv2.warpAffine(x, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def _noise(x):
    cv2.setRNGSeed(7)
    g, c = np.empty(x.shape[:2], np.int16), np.empty(x.shape, np.int16)
    cv2.randn(g, 0, 13)
    cv2.randn(c, 0, 12)
    d = cv2.add(cv2.add(_gain(x, .5).astype(np.int16), c), cv2.merge([g, g, g]))
    return np.clip(d, 0, 255).astype(np.uint8)


def _shots():
    """(khoá, giây chụp, ISO, hàm tạo ảnh)."""
    def motion(x):
        return cv2.blur(x, (31, 1))
    return [
        ("ok", 0, 400, lambda x: x), ("burst1", 20, 400, lambda x: _crop(x, .02, .02, .98, .98)),
        ("burst2", 20.2, 400, lambda x: motion(_crop(x, .025, .02, .985, .98))), ("burst3", 20.4, 400, lambda x: _crop(x, .03, .02, .99, .98)),
        ("dark", 60, 400, lambda x: _gain(x, .2)), ("over", 90, 400, lambda x: _gain(x, 2.3)),
        ("warm", 120, 800, lambda x: _gain(x, 1.12, .95, .58)), ("tilt", 150, 400, _tilt),
        ("noise", 180, 12800, _noise), ("blur", 210, 400, lambda x: cv2.GaussianBlur(x, (0, 0), 9)),
        ("face", 240, 400, lambda x: _crop(x, .47, .0, .76, .29, 1500)), ("tall", 270, 400, lambda x: _crop(x, .44, 0, .84, .9)),
        ("flick1", 300, 1600, _bands(.1)), ("flick2", 300.3, 1600, _bands(.6)),
    ]


def make(folder, only=None):
    """Ghi bộ ảnh demo vào `folder`. only: chỉ các khoá này."""
    os.makedirs(folder, exist_ok=True)
    src = np.asarray(Image.open(paths.asset(SOURCE)).convert("RGB"))
    for key, sec, iso, fn in _shots():
        if only is None or key in only:
            write(os.path.join(folder, NAMES[key] + ".jpg"), fn(src), sec, iso)


def write(path, rgb, sec, iso):
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "CES", "CES Demo"
    sub = ex.get_ifd(0x8769)
    t = 19 * 3600 + 30 * 60 + int(sec)
    sub[0x9003] = f"2025:05:01 {t // 3600:02d}:{t // 60 % 60:02d}:{t % 60:02d}"
    sub[0x9291] = f"{round((sec % 1) * 100):02d}"
    sub[0x8827], sub[0x829A], sub[0x829D], sub[0x920A] = iso, (1, 800), (28, 10), (135, 1)
    tmp = path + ".part"
    Image.fromarray(np.ascontiguousarray(rgb)).save(tmp, "JPEG", quality=90, exif=ex)
    disk.replace(tmp, path)
