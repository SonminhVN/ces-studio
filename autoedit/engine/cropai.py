"""Phục hồi nét sau crop: ảnh cắt sâu còn ít điểm ảnh nên mờ khi phóng to; AI dựng lại ở cỡ gấp đôi với cạnh gọn.

Hai thiết lập, đi theo ảnh như mọi thiết lập Develop (copy, sync, preset, History):
    ca_from    Ngưỡng crop, %: phần ảnh bị cắt bỏ từ bấy nhiêu trở lên mới chạy AI
    ca_amt     Độ mạnh AI, 0..100: 0 = tắt, khoảng 60 = đúng như AI dựng, cao hơn = gắt thêm (REACH)

AI chạy một lần cho mỗi khung crop, trên phần ảnh đã qua hình học (xoay, Transform, Retouch) và Smart Denoise nhưng chưa chỉnh màu.
Cái được giữ lại không phải ảnh mà là lớp nét: ở cỡ gấp đôi, mỗi điểm sáng hơn hay tối hơn bao nhiêu lần so với phóng to thường.
Nhân lớp đó vào ảnh đã dựng xong (apply) là ra ảnh nét, nên kéo độ mạnh hay chỉnh màu không phải chạy lại AI, màu cũng không đổi.

Ảnh xuất ra được phóng to theo, nhiều nhất gấp đôi và không vượt cỡ ảnh gốc (enlarge). Ảnh gốc trên đĩa không bị sửa."""
from __future__ import annotations

import json
import os
import threading
import zlib
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image

from autoedit.ai import upnet
from autoedit.engine import bodyshape, cropping, develop, photocache, region, smartdn

MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "crop_x2.onnx")
KEYS = ("ca_amt", "ca_from")
LEVEL = 70.0                        # độ mạnh nên dùng khi bật
REACH = 1.6                         # thanh kéo hết cỡ = lớp nét mạnh gấp bấy nhiêu. So với ảnh nét thật: 1,0 cạnh còn mềm hơn 9 %, 1,4 bằng
VERSION = 1                         # đổi cách tính thì tăng: các lớp nét đã lưu được dựng lại
EXT = ".net.jpg"
KEEP = 3                            # mỗi ảnh giữ lớp nét của bấy nhiêu khung crop gần nhất
DARK = .02                          # cộng vào độ sáng trước khi chia: vùng đen không bị khuếch đại vô lý
STOPS = 2.0                         # lớp nét lưu được từ 1/4 tới 4 lần
UP = 2


# ------------------------------------------------------------------ thiết lập
def lost(crop):
    """Phần ảnh bị cắt bỏ, %."""
    return 100 * (1 - crop[2] * crop[3]) if crop else 0.0


def active(edit, crop):
    return bool(crop) and develop.get(edit, "ca_amt") > 0 and lost(crop) >= develop.get(edit, "ca_from") - 1e-6 and available()


def available():
    return os.path.isfile(MODEL)


def enlarge(edit, crop):
    """Ảnh sau crop được phóng to mấy lần khi xuất đúng cỡ: gấp đôi, nhưng không quá số điểm ảnh của ảnh gốc."""
    return min(float(UP), (crop[2] * crop[3]) ** -.5) if active(develop.effective(edit), crop) else 1.0


def _before(edit):
    """Những thiết lập làm đổi hình ảnh trước khi crop. Khử nháy chỉ đổi độ sáng trên vùng rộng nên lớp nét vẫn đúng."""
    return {k: v for k, v in (region.before_colour(edit) or {}).items() if not k.startswith("flicker")}


def _ext(path, edit, crop):
    dn = smartdn.key(edit, path)
    shaped = bodyshape.needs_ai(edit) and bool(bodyshape.find(path))        # Nắn dáng: AI đã nhận ra dáng người chưa
    what = [round(v, 5) for v in crop], sorted(_before(edit).items()), shaped, dn and [*dn[:-1], os.path.basename(dn[-1])]
    return f".{zlib.crc32(json.dumps(what, default=str).encode()):08x}{EXT}"


def find(path, edit, crop):
    """File lớp nét của ảnh với đúng khung crop và hình học này; None = không dùng, hoặc chưa chạy."""
    edit = develop.effective(edit)
    return photocache.find(path, VERSION, _ext(path, edit, crop)) if active(edit, crop) else None


def waiting(path, edit, crop):
    """Đã bật mà chưa chạy."""
    return active(develop.effective(edit), crop) and find(path, edit, crop) is None


def key(edit, path, crop):
    """Phần nhận dạng cho bộ nhớ đệm: (độ mạnh, file lớp nét); None = ảnh không đổi."""
    got = find(path, edit, crop)
    return (power(develop.get(edit, "ca_amt")), got) if got else None


def power(level):
    """Mức trên thanh kéo (0..100) -> số mũ của lớp nét."""
    return level / 100 * REACH


# ------------------------------------------------------------------ chạy AI
def _luma(a):
    return cv2.transform(a, np.float32([[.299, .587, .114]]))


def detail(img, gpu=True, step=None, ctl=None):
    """img: float32 h x w x 3 (0..1) -> lớp nét uint8 cỡ gấp đôi; None nếu bị dừng (step, ctl: như smartdn.run).
    128 = giữ nguyên. Bước mịn dần về 128 để vùng trơn (trời, da) không bị vằn."""
    h, w = img.shape[:2]
    t = upnet.Tiles(upnet.engine(MODEL, gpu), h, w)
    big, out = t.spread(img), np.empty((UP * h, UP * w), np.uint8)
    e, m = upnet.EDGE, 8                                   # m: phép phóng to thường cần vài điểm ảnh quanh mép

    def work(r, y, x):
        y1, x1 = min(y + t.ch, h), min(x + t.cw, w)
        n, k = t.rim, t.pad - m
        plain = cv2.resize(_luma(big[y + k:y + t.pad + y1 - y + m, x + k:x + t.pad + x1 - x + m]), None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
        plain = plain[UP * m:UP * m + UP * (y1 - y), UP * m:UP * m + UP * (x1 - x)]
        sharp = _luma(r[n:n + plain.shape[0], n:n + plain.shape[1]])
        g = np.log2((np.clip(sharp, 0, 1) + DARK) / (np.clip(plain, 0, 1) + DARK)) / STOPS
        g = np.sign(g) * np.sqrt(np.minimum(np.abs(g), 1))
        out[UP * y:UP * y1, UP * x:UP * x1] = np.round(g * 127 + 128)
    assert t.pad - e >= m
    return out if t.each(big, work, step, ctl) else None


def source(path, edit, crop):
    """Phần ảnh trong khung crop ở cỡ gốc, đã qua hình học và Smart Denoise, chưa chỉnh màu."""
    edit = {**_before(edit), **{k: edit[k] for k in ("sd_amt", "sd_sharp", "sd_tex") if k in edit}}
    img = region.Source().geom((path, 0), edit, False, None, "", None, None)[0]
    x0, y0, x1, y1 = cropping.crop_box(crop, img.shape[1], img.shape[0])
    return np.clip(region.to_float(img[y0:y1, x0:x1]), 0, 1)


def make(path, edit, crop, gpu=True, step=None, ctl=None):
    """Chạy AI cho khung crop này rồi cất lớp nét. -> đường dẫn; "" nếu không cần chạy; None nếu bị dừng."""
    edit = develop.effective(edit)
    if not active(edit, crop):
        return ""
    got = find(path, edit, crop)
    if got:
        return got
    layer = detail(source(path, edit, crop), gpu, step, ctl)
    if layer is None:
        return None
    got = photocache.save(path, VERSION, _ext(path, edit, crop), lambda tmp: Image.fromarray(layer).save(tmp, format="JPEG", quality=94))
    _tidy(path, got)
    return got


def _tidy(path, new):
    """Kéo khung crop vài lần thì có vài lớp nét: chỉ giữ các lớp gần nhất."""
    folder, base = os.path.dirname(new), os.path.basename(path) + "."
    mine = [os.path.join(folder, n) for n in os.listdir(folder) if n.startswith(base) and n.endswith(EXT) and len(n) == len(os.path.basename(new))]
    for p in sorted(mine, key=os.path.getmtime)[:-KEEP]:
        if p != new:
            os.remove(p)


# ------------------------------------------------------------------ dùng khi dựng ảnh
_got, _lock = OrderedDict(), threading.Lock()


def _load(file):
    with _lock:
        a = _got.pop(file, None)
        if a is None:
            with Image.open(file) as im:
                a = np.asarray(im.convert("L"))
        _got[file] = a
        while len(_got) > 1 and sum(v.nbytes for v in _got.values()) > 80 << 20:
            _got.popitem(last=False)
        return a


def blend(rgb, layer, amount, size=None):
    """Phóng rgb (float) lên `size` = (rộng, cao) nếu có, rồi nhân lớp nét. layer: đúng phần ảnh đó, cỡ bất kỳ."""
    W, H = size or rgb.shape[1::-1]
    if (W, H) != rgb.shape[1::-1]:
        rgb = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_CUBIC if W > rgb.shape[1] else cv2.INTER_AREA)
    g = (np.arange(256, dtype=np.float32) - 128) / 127
    g = cv2.LUT(layer, np.exp2(np.sign(g) * g * g * STOPS * amount).astype(np.float32))
    if g.shape != (H, W):
        g = cv2.resize(g, (W, H), interpolation=cv2.INTER_AREA if W < g.shape[1] else cv2.INTER_LINEAR)
    return cv2.multiply(rgb, cv2.merge([g, g, g]), dtype=cv2.CV_32F)


def apply(rgb, use, size=None, rect=None):
    """rgb: ảnh đã crop và chỉnh xong, hoặc một vùng của nó. use: kết quả key(). rect: (u0, v0, u1, v1) của vùng đó trên ảnh crop.
    Ảnh dựng nhỏ (ảnh thu nhỏ, lưới) thì không thấy được nét ở cỡ gốc nên để nguyên."""
    amount, file = use
    try:
        layer = _load(file)
    except OSError:                                         # file cache vừa bị dọn: xem như chưa chạy
        layer = None
    if layer is not None and rect:
        h, w = layer.shape
        layer = layer[round(rect[1] * h):max(1, round(rect[3] * h)), round(rect[0] * w):max(1, round(rect[2] * w))]
    W = (size or rgb.shape[1::-1])[0]
    if layer is None or W < .3 * layer.shape[1]:
        return rgb if size in (None, rgb.shape[1::-1]) else cv2.resize(rgb, size, interpolation=cv2.INTER_CUBIC)
    return blend(rgb, layer, amount, size)
