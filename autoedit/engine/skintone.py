"""Auto trắng da: đưa màu da người về đường màu da trên vectorscope, rồi chỉnh độ đậm và độ sáng thành da trắng hồng.

Chỉ da đổi: vùng da do AI tìm (loại "skin" của automask.py), rồi từng điểm ảnh còn phải mang màu gần màu da của chính người đó, nên
áo, tóc, mắt, môi, cỏ và ánh sáng xung quanh giữ nguyên. Chạy sau chỉnh màu chung, trước Masking.

Cách tính, trong hệ Y / Cb / Cr của vectorscope:
  1. measure(): trên bản nhỏ của ảnh, màu da trung bình quanh mỗi điểm (từng người, từng vùng sáng có số riêng), so với màu đích
     ra ba bản đồ trơn: xoay + co giãn màu, dịch màu, đường cong sáng.
  2. apply(): áp ba bản đồ đó lên ảnh ở cỡ đang dựng. Vì số đo luôn lấy từ bản nhỏ nên preview, phóng 100 % và file xuất giống nhau.

Màu đích (LOOKS) đo từ ảnh mẫu, không ép mọi người về một màu: ai lệch nhiều cũng chỉ được kéo trong giới hạn (LIFT, TURN, GAIN)."""
from __future__ import annotations

import math

import cv2
import numpy as np

from autoedit.engine import develop, native

LOW = 480                      # cạnh dài của bản nhỏ dùng để đo
KY = np.float32([0.2126, 0.7152, 0.0722])
SKIN_DEG = 123.0               # đường màu da trên vectorscope, độ tính từ trục Cb
# kiểu -> (tên, lệch khỏi đường màu da (độ, + = hồng hơn), độ đậm màu, độ sáng Y). Đo từ ba bộ ảnh nhà thi đấu đã chỉnh ưng ý
# (107 ảnh, giữa bộ: đậm .081 / .099 / .110, Y .58 .. .63); Beauty theo nhóm ảnh da sáng và nhạt nhất (đậm .07 .. .08, Y .69 .. .72)
# "Trắng sáng": kiểu của nút Trắng da cạnh FULL AUTO, bấm một phát là thấy ngay (da lên 7 .. 15 IRE); sáng hơn nữa thì bắt đầu bệch
LOOKS = {"natural": ("Tự nhiên", 0.0, .095, .67), "beauty": ("Beauty", 1.5, .078, .75), "bright": ("Trắng sáng", 1.5, .080, .80)}
# kiểu Tự nhiên trên ảnh sân cỏ buổi tối: da ấm, có màu, sáng vừa phải để hợp với nền đen. Đo từ album đã chỉnh ưng ý (93 ảnh, Y .56 .. .62)
NIGHT = (-2.0, .105, .62)
FOLLOW = .8                    # đi được từng này phần quãng đường tới độ sáng đích: người da sậm sáng lên mà vẫn sậm hơn người khác
LIFT = (-.05, .13)             # Y được đổi nhiều nhất
LIFT_BRIGHT = .17              # ... với kiểu Trắng sáng
BURNT = (.80, .97)             # da vốn sáng từ mức này được chừa dần ra: chỗ cháy đèn flash gần như không còn màu, kéo màu là nổi viền loang
TURN = math.radians(32)        # xoay màu nhiều nhất
GAIN = (.5, 1.7)               # độ đậm được co giãn trong khoảng này
PALE = .06                     # da nhạt hơn mức này (ảnh ám lạnh): so độ rực với mức này, không thì má, quanh miệng bị coi là "rực quá"
EVEN = .22                     # kéo các mảng đỏ, vàng loang lổ về gần màu da chung
PART = {"type": "skin"}        # vùng da trong Regions; MASK: cùng vùng đó, viết như một mask của Masking
MASK = {"parts": [PART]}
LEVEL = 100.0                  # mức khi bấm nút
KEYS = ("skin_amt", "skin_look", "skin_light", "skin_pink", "skin_sat")


def active(edit):
    g = develop.get
    return g(edit, "skin_amt") > 0 and not g(edit, "bw")


def _smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def split(rgb):
    """RGB hiển thị -> (Y, Cb, Cr) theo BT.709, đúng như vectorscope."""
    y = rgb @ KY
    return y, (rgb[..., 2] - y) / 1.8556, (rgb[..., 0] - y) / 1.5748


def join(y, cb, cr):
    r, b = y + 1.5748 * cr, y + 1.8556 * cb
    return np.stack([r, (y - KY[0] * r - KY[2] * b) / KY[1], b], -1)


def alike(y, cb, cr, my, mb, mr):
    """Độ giống màu da quanh đó (0..1) của từng điểm: cùng hướng màu, không rực hơn hẳn (môi, áo đỏ), không tối hẳn (tóc, mắt)."""
    c, m = np.hypot(cb, cr), np.hypot(mb, mr) + 1e-4
    cos = (cb * mb + cr * mr) / (c * m + 1e-5)
    near = _smooth(.70, .93, cos)                                    # lệch 21 độ: trọn vẹn, 45 độ: không
    grey = 1 - _smooth(.022, .058, c)                                # gần như không màu (da cháy sáng, bóng dầu): hướng vô nghĩa
    rich = 1 - _smooth(1.75, 2.5, c / np.maximum(m, PALE) * np.clip(my / (y + .05), .6, 1.3))
    return np.maximum(near, grey) * rich * _smooth(.28, .5, y / (my + 1e-3))


class Fix:
    """Kết quả measure(): các bản đồ nhỏ cần để áp lên ảnh ở mọi cỡ."""
    def __init__(self, maps):
        self.maps = maps                             # (h, w, 8): Y, Cb, Cr trung bình; k (phần thực, ảo); dịch Cb, Cr; số mũ sáng


def target(edit, night=0.0):
    """Màu da đích theo kiểu đang chọn và ba thanh tinh chỉnh -> (góc rad, độ đậm, Y). night: ảnh giống sân cỏ buổi tối cỡ nào, 0..1."""
    g = develop.get
    _name, *look = LOOKS.get(g(edit, "skin_look"), LOOKS["natural"])
    pink, sat, light = (a + (b - a) * night for a, b in zip(look, NIGHT))
    pink += g(edit, "skin_pink") / 100 * 14
    return math.radians(SKIN_DEG - pink), sat * 2 ** (g(edit, "skin_sat") / 100 * .8), light + g(edit, "skin_light") / 100 * .13


def measure(rgb, mask, edit):
    """rgb: cả ảnh sau chỉnh màu (cỡ nào cũng được), mask: vùng da cùng cỡ. -> Fix, hoặc None nếu ảnh không có da."""
    f = min(1.0, LOW / max(rgb.shape[:2]))
    size = max(1, round(rgb.shape[1] * f)), max(1, round(rgb.shape[0] * f))
    small = np.clip(cv2.resize(rgb, size, interpolation=cv2.INTER_AREA), 0, 1)
    m = cv2.resize(mask, size, interpolation=cv2.INTER_AREA)
    y, cb, cr = split(small)
    # chỉ đo trên điểm chắc là da: có hơi ấm của da, không cháy trắng, không tối đen
    warm = _smooth(.0, .03, cr - .25 * cb) * _smooth(.05, .16, y) * (1 - .8 * _smooth(.93, .99, y))
    w = np.clip(m * 1.6 - .6, 0, 1) * warm
    total = float(w.sum())
    if total < 6:
        return None
    middle = [float(np.average(v, weights=w)) for v in (y, cb, cr)]
    w = w * alike(y, cb, cr, *middle)                                # bỏ vải áo màu khác lọt vào vùng da
    if float(w.sum()) < 6:
        return None
    middle = [float(np.average(v, weights=w)) for v in (y, cb, cr)]
    # bán kính lấy trung bình theo cỡ người: rộng hơn cả khuôn mặt để không làm phẳng khối sáng tối, đủ hẹp để người
    # đứng cạnh nhau có số riêng
    thick = float(cv2.distanceTransform((m > .5).astype(np.uint8), cv2.DIST_L2, 3).max())
    r = min(max(1.6 * thick, .012 * max(size)), .09 * max(size))
    n = cv2.GaussianBlur(w, (0, 0), r) + 1e-3
    my, mb, mr = ((cv2.GaussianBlur(v * w, (0, 0), r) + 1e-3 * c) / n for v, c in zip((y, cb, cr), middle))

    night = 0.0
    if develop.get(edit, "skin_look") == "natural":
        from autoedit.engine import colormatch
        tiny = np.ascontiguousarray(small[::2, ::2], np.float32)
        night = colormatch.night_pitch(tiny, colormatch.band_stats(tiny))
    angle, sat, light = target(edit, night)
    size_now = np.hypot(mb, mr) + 1e-4
    turn = np.clip(angle - np.arctan2(mr, mb), -TURN, TURN)
    # da sáng nhạt hơn, da tối đậm hơn: độ đậm đích đi theo độ sáng thật sự đạt được
    lift = np.clip((light - my) * FOLLOW, LIFT[0], LIFT_BRIGHT if develop.get(edit, "skin_look") == "bright" else LIFT[1])
    reach = my + lift
    want = sat * (1 + .9 * np.clip(light - reach, 0, .4))
    gain = np.clip(want / size_now, *GAIN)
    kr, ki = gain * np.cos(turn), gain * np.sin(turn)
    # phần xoay + co giãn chưa tới (ám màu quá nặng): dịch thêm một nửa quãng còn lại
    db = .5 * (want * math.cos(angle) - (kr * mb - ki * mr))
    dr = .5 * (want * math.sin(angle) - (kr * mr + ki * mb))
    power = np.log(np.clip(reach, .03, .97)) / np.log(np.clip(my, .03, .97))
    return Fix(np.dstack([my, mb, mr, kr, ki, db, dr, power]).astype(np.float32))


def _blend(rgb, mask, maps, amount):
    """Một mảnh ảnh, vùng da và các bản đồ cùng cỡ -> mảnh đã chỉnh."""
    my, mb, mr, kr, ki, db, dr, power = np.moveaxis(maps, -1, 0)
    y, cb, cr = split(rgb)
    w = mask * alike(y, cb, cr, my, mb, mr) * amount * (1 - _smooth(*BURNT, y))
    b2, r2 = kr * cb - ki * cr + db, kr * cr + ki * cb + dr
    b2 += EVEN * (kr * mb - ki * mr + db - b2)
    r2 += EVEN * (kr * mr + ki * mb + dr - r2)
    y2 = np.clip(y, 1e-4, 1) ** power
    fade = 1 - _smooth(.90, 1.0, y2)                                 # sát trắng: để đốm bóng trên da vẫn trắng
    b2, r2 = cb + (b2 - cb) * fade, cr + (r2 - cr) * fade
    return rgb + (join(y2, b2, r2) - rgb) * w[..., None]


def apply(rgb, edit, mask, fix, to_low=None, own=False, tile=256):
    """rgb: ảnh hoặc một phần ảnh, mask: vùng da cùng cỡ. to_low: (sx, sy, ox, oy) điểm ảnh này -> phần của cả ảnh 0..1.
    own: ghi đè lên rgb. Chỉ tính những ô có da nên ảnh 24 MP cũng nhẹ."""
    if fix is None:
        return rgb
    H, W = rgb.shape[:2]
    lh, lw = fix.maps.shape[:2]
    sx, sy, ox, oy = to_low or (1 / W, 1 / H, 0, 0)
    amount = develop.get(edit, "skin_amt") / 100
    out = rgb if own else rgb.copy()
    mask = np.ascontiguousarray(mask, np.float32)
    if native.skin(out, mask, fix.maps, (sx * lw, (ox + .5 * sx) * lw - .5, sy * lh, (oy + .5 * sy) * lh - .5), amount, EVEN):
        return out

    def row(y0, y1):
        for x0 in range(0, W, tile):
            x1 = min(W, x0 + tile)
            m = mask[y0:y1, x0:x1]
            if float(m.max()) < .004:
                continue
            M = np.float64([[sx * lw, 0, (ox + (x0 + .5) * sx) * lw - .5], [0, sy * lh, (oy + (y0 + .5) * sy) * lh - .5]])
            maps = np.dstack([cv2.warpAffine(fix.maps[..., a:a + 4], M, (x1 - x0, y1 - y0), borderMode=cv2.BORDER_REPLICATE,
                                             flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) for a in (0, 4)])
            out[y0:y1, x0:x1] = np.clip(_blend(np.clip(rgb[y0:y1, x0:x1], 0, 1), m, maps, amount), 0, 1)
    develop.each([(y, min(H, y + tile)) for y in range(0, H, tile)], row)
    return out


def run(rgb, edit, regions, own=False):
    """Cả ảnh. regions: automask.Regions; vùng da chưa nhận diện xong thì trả ảnh như cũ."""
    if not active(edit) or regions is None or not regions.ready("skin"):
        return rgb
    mask = regions.map(PART, rgb.shape[:2])
    return apply(rgb, edit, mask, measure(rgb, mask, edit), own=own)

