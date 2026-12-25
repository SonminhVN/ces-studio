"""Bộ chỉnh màu thủ công kiểu Lightroom Classic (Develop).

Ảnh vào/ra: float32 sRGB [0..1], HxWx3. Thiết lập (dict) chỉ lưu các giá trị khác mặc định.
Thứ tự xử lý gần với LrC:
  apply_global : WB → Exposure → Dehaze → Contrast/Highlights/Shadows/Whites/Blacks → Texture/Clarity
                 → Tone Curve (parametric + point) → Color Mixer (HSL) → Vibrance/Saturation → B&W
                 → Color Grading → Noise Reduction
  rotate       : xoay thẳng (tự phóng để không lộ viền)
  apply_output : (sau crop/resize) Sharpening → Vignette (post-crop) → Grain
"""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
import unicodedata

import cv2
import numpy as np

from autoedit.engine import accel, colorlut, denoise, grade, native
from autoedit.engine import raw as rawlib
from autoedit.engine.core import linear_to_srgb, lut16, shrink, srgb_to_linear      # noqa: F401  (dùng chung, các module khác gọi dv.*)

COLORS8 = ["red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta"]
HUE_CENTERS = [0, 30, 60, 120, 180, 240, 270, 300]
COLOR_LABELS = {"red": "Đỏ", "orange": "Cam", "yellow": "Vàng", "green": "Xanh lá", "aqua": "Xanh ngọc",
                "blue": "Xanh dương", "purple": "Tím", "magenta": "Hồng tím"}

DEFAULTS: dict = {
    "auto": None,            # None = theo chế độ; True/False = ép bật/tắt auto màu theo ảnh mẫu
    "logo": None,            # None = theo chế độ; True/False = ép gắn / không gắn logo
    "preset": None,          # None = đích màu chung; "" = ảnh mẫu (ref); "tên" = preset màu riêng cho ảnh này
    "scene": None,           # "indoor" = preset đã áp dành cho ảnh trong nhà (AI Auto Tone dùng); None = tự nhận
    "bw": False,
    "profile": "color", "profile_amount": 100.0,
    "temp": 0.0, "tint": 0.0,
    "burn_amt": 0.0,         # Vùng cháy (AI): dựng lại phần sáng bị cắt của JPG, 0 = tắt (engine/highlight.py)
    "exposure": 0.0, "contrast": 0.0, "highlights": 0.0, "shadows": 0.0, "whites": 0.0, "blacks": 0.0,
    "texture": 0.0, "clarity": 0.0, "dehaze": 0.0, "vibrance": 0.0, "saturation": 0.0,
    "pc_highlights": 0.0, "pc_lights": 0.0, "pc_darks": 0.0, "pc_shadows": 0.0,
    "pc_split1": 25.0, "pc_split2": 50.0, "pc_split3": 75.0,
    "curve_rgb": None, "curve_r": None, "curve_g": None, "curve_b": None,
    # Auto trắng da (engine/skintone.py): mức 0 = tắt; kiểu; sáng, hồng, đậm hơn hay kém màu đích
    "skin_amt": 0.0, "skin_look": "natural", "skin_light": 0.0, "skin_pink": 0.0, "skin_sat": 0.0,
    "cg_shadow_h": 0.0, "cg_shadow_s": 0.0, "cg_shadow_l": 0.0,
    "cg_mid_h": 0.0, "cg_mid_s": 0.0, "cg_mid_l": 0.0,
    "cg_high_h": 0.0, "cg_high_s": 0.0, "cg_high_l": 0.0,
    "cg_global_h": 0.0, "cg_global_s": 0.0, "cg_global_l": 0.0,
    "cg_blend": 50.0, "cg_balance": 0.0,
    "sharp_amount": 0.0, "sharp_radius": 1.0, "sharp_detail": 25.0, "sharp_masking": 0.0,
    "nr_lum": 0.0, "nr_lum_detail": 50.0, "nr_lum_contrast": 0.0,
    "nr_color": 0.0, "nr_color_detail": 50.0, "nr_color_smooth": 50.0,
    "sd_amt": 0.0, "sd_sharp": 50.0, "sd_tex": 35.0,     # Smart Denoise: mức khử, phục hồi nét, vân mịn (engine/smartdn.py)
    "ca_amt": 0.0, "ca_from": 50.0,          # phục hồi nét sau crop: độ mạnh AI, ngưỡng crop % (engine/cropai.py)
    "flicker_amt": 0.0,      # khử nháy đèn, % (100 = đúng mức đo được, xem engine/flicker.py)
    "flicker_even": 0.0,     # cân sáng đều trong từng ảnh, % (engine/evenlight.py)
    "flicker": None,         # số đo nháy đèn của riêng ảnh này: không copy / sync, tự đo lại khi thiếu
    "lens_ca": False, "lens_distort": 0.0, "lens_vig": 0.0, "lens_vig_mid": 50.0,
    "defringe_purple": 0.0, "defringe_green": 0.0,
    "upright": "off", "up_rot": 0.0, "up_v": 0.0, "up_h": 0.0,
    "tr_vertical": 0.0, "tr_horizontal": 0.0, "rotate": 0.0, "tr_aspect": 0.0, "tr_scale": 100.0,
    "tr_x": 0.0, "tr_y": 0.0, "tr_constrain": False,
    "vig_style": "highlight", "vig_amount": 0.0, "vig_mid": 50.0, "vig_round": 0.0, "vig_feather": 50.0,
    "vig_highlights": 0.0,
    "grain_amount": 0.0, "grain_size": 25.0, "grain_rough": 50.0,
    "cal_shadow_tint": 0.0, "cal_red_h": 0.0, "cal_red_s": 0.0, "cal_green_h": 0.0, "cal_green_s": 0.0,
    "cal_blue_h": 0.0, "cal_blue_s": 0.0,
    "spots": None,           # [{x, y, r, sx, sy, mode: heal|clone, feather, opacity}] (toạ độ chuẩn hoá, sau transform)
    "redeye": None,          # [{x, y, rx, ry, pupil, darken}]
    "masks": None,           # [{name, parts:[{type, mode, ...}], invert, amount, adj:{...}, on}]
    # tab Retouch (engine/retouch.py): 0 = tắt
    "rt_heal": 0.0, "rt_heal_sens": 50.0, "rt_heal_size": 50.0, "rt_mole": True,
    "rt_db": 0.0, "rt_db_size": 50.0, "rt_color": 0.0,
    "rt_vol": 0.0, "rt_vol_hi": 50.0, "rt_vol_sh": 50.0, "rt_teeth": 0.0, "rt_teeth_light": 50.0, "rt_body": False,
    # Nắn dáng (engine/bodyshape.py), -100..100, 0 = tắt. sh_*: cho mọi người trong ảnh, copy / sync được
    "sh_face": 0.0, "sh_jaw": 0.0, "sh_chin": 0.0, "sh_eyes": 0.0, "sh_nose": 0.0, "sh_head": 0.0,
    "sh_slim": 0.0, "sh_waist": 0.0, "sh_hips": 0.0, "sh_shoulders": 0.0, "sh_arms": 0.0, "sh_legs": 0.0, "sh_height": 0.0,
    "shape_who": None,       # [{at: [x, y], sh_...: mức riêng của người đứng chỗ đó}]: gắn với ảnh, không copy
    "shape_push": None,      # [{mode, r, k, pts}]: các nét nắn tay, không copy
    # Color Mixer do Auto đặt: [[thanh, số trước đó, số Auto đặt]], để bấm lại không cộng dồn (engine/ai_tone.undo). Không copy
    "auto_lum": None,        # phần nâng da của AI Auto Tone
    "auto_mix": None,        # Auto của Color Mixer
    "off": None,             # các nhóm panel đang tắt (công tắc panel kiểu LrC)
}
LIST_KEYS = ("spots", "redeye", "masks", "off", "flicker", "shape_who", "shape_push", "auto_lum", "auto_mix")
PROFILES = [("color", "Màu (Color)"), ("vivid", "Sống động (Vivid)"), ("landscape", "Phong cảnh (Landscape)"),
            ("portrait", "Chân dung (Portrait)"), ("neutral", "Trung tính (Neutral)"), ("flat", "Phẳng (Flat)"),
            ("mono", "Đơn sắc (Monochrome)")]
for _c in COLORS8:
    DEFAULTS[f"hue_{_c}"] = 0.0
    DEFAULTS[f"sat_{_c}"] = 0.0
    DEFAULTS[f"lum_{_c}"] = 0.0
    DEFAULTS[f"bw_{_c}"] = 0.0

GROUPS = {
    "treatment": ("Xử lý & Profile (B&W, preset auto riêng)", ["auto", "logo", "preset", "scene", "bw", "profile",
                                                             "profile_amount"]),
    "wb": ("Cân bằng trắng", ["temp", "tint"]),
    "tone": ("Tone cơ bản", ["exposure", "contrast", "highlights", "shadows", "whites", "blacks"]),
    "burn": ("Vùng cháy (AI)", ["burn_amt"]),
    "presence": ("Presence", ["texture", "clarity", "dehaze", "vibrance", "saturation"]),
    "curve": ("Tone Curve", ["pc_highlights", "pc_lights", "pc_darks", "pc_shadows", "pc_split1", "pc_split2",
                             "pc_split3", "curve_rgb", "curve_r", "curve_g", "curve_b"]),
    "mixer": ("Color Mixer (HSL / B&W, Auto trắng da)", [*(f"{p}_{c}" for p in ("hue", "sat", "lum", "bw") for c in COLORS8),
                                                         *(k for k in DEFAULTS if k.startswith("skin_"))]),
    "grading": ("Color Grading", [k for k in DEFAULTS if k.startswith("cg_")]),
    "detail": ("Detail (nét, khử nhiễu, khử nháy đèn)", ["sharp_amount", "sharp_radius", "sharp_detail", "sharp_masking", "nr_lum",
                                            "nr_lum_detail", "nr_lum_contrast", "nr_color", "nr_color_detail",
                                            "nr_color_smooth", "sd_amt", "sd_sharp", "sd_tex", "flicker_amt", "flicker_even"]),
    "crop_ai": ("Phục hồi nét sau crop", ["ca_amt", "ca_from"]),
    "lens": ("Lens Corrections", ["lens_ca", "lens_distort", "lens_vig", "lens_vig_mid", "defringe_purple",
                                  "defringe_green"]),
    "transform": ("Transform (Upright, phối cảnh, xoay)", ["upright", "up_rot", "up_v", "up_h", "tr_vertical",
                                                           "tr_horizontal", "rotate", "tr_aspect", "tr_scale", "tr_x",
                                                           "tr_y", "tr_constrain"]),
    "effects": ("Effects (vignette, grain)", ["vig_style", "vig_amount", "vig_mid", "vig_round", "vig_feather",
                                              "vig_highlights", "grain_amount", "grain_size", "grain_rough"]),
    "calibration": ("Calibration", [k for k in DEFAULTS if k.startswith("cal_")]),
    "spots": ("Spot Removal", ["spots"]),
    "redeye": ("Red Eye", ["redeye"]),
    "masks": ("Masking (chỉnh cục bộ)", ["masks"]),
    "shape": ("Nắn dáng (bóp mặt, chỉnh form)", [k for k in DEFAULTS if k.startswith("sh_")]),
    "rt_heal": ("Retouch: Heal", ["rt_heal", "rt_heal_sens", "rt_heal_size", "rt_mole"]),
    "rt_db": ("Retouch: Dodge & Burn", ["rt_db", "rt_db_size", "rt_color"]),
    "rt_vol": ("Retouch: Portrait Volumes", ["rt_vol", "rt_vol_hi", "rt_vol_sh"]),
    "rt_teeth": ("Retouch: làm trắng răng", ["rt_teeth", "rt_teeth_light"]),
    "rt_area": ("Retouch: vùng da", ["rt_body"]),
}

# Mục con của hộp Copy / Sync / Tạo preset (chia nhỏ như Copy Settings của Lightroom Classic).
# Mỗi mục -> các khoá thiết lập. Một "mục" có thể là tên nhóm trong GROUPS (wb, grading, calibration...)
# hoặc tên mục con dưới đây; preset / lựa chọn cũ lưu theo nhóm (tone, presence...) vẫn dùng được.
COPY_ITEMS = {
    "exposure": ["exposure"], "contrast": ["contrast"], "highlights": ["highlights"], "shadows": ["shadows"],
    "whites": ["whites"], "blacks": ["blacks"], "texture": ["texture"], "clarity": ["clarity"],
    "dehaze": ["dehaze"], "vibrance": ["vibrance"], "saturation": ["saturation"],
    "pcurve": [k for k in GROUPS["curve"][1] if k.startswith("pc_")],
    "pointcurve": [k for k in GROUPS["curve"][1] if k.startswith("curve_")],
    "hsl": [f"{p}_{c}" for p in ("hue", "sat", "lum") for c in COLORS8],
    "bwmix": [f"bw_{c}" for c in COLORS8],
    "skin_tone": [k for k in DEFAULTS if k.startswith("skin_")],
    "sharpen": [k for k in GROUPS["detail"][1] if k.startswith("sharp_")],
    "nr_lum": [k for k in GROUPS["detail"][1] if k.startswith("nr_lum")],
    "nr_color": [k for k in GROUPS["detail"][1] if k.startswith("nr_color")],
    "smart_dn": ["sd_amt", "sd_sharp", "sd_tex"],
    "flicker_rm": ["flicker_amt", "flicker_even"],
    "lens_ca": ["lens_ca", "defringe_purple", "defringe_green"],
    "lens_distort": ["lens_distort"],
    "lens_vig": ["lens_vig", "lens_vig_mid"],
    "upright_mode": ["upright"],
    "upright_tr": ["up_rot", "up_v", "up_h"],
    "manual_tr": ["tr_vertical", "tr_horizontal", "rotate", "tr_aspect", "tr_scale", "tr_x", "tr_y", "tr_constrain"],
    "pc_vignette": [k for k in GROUPS["effects"][1] if k.startswith("vig_")],
    "grain": [k for k in GROUPS["effects"][1] if k.startswith("grain_")],
}
# Bố cục hộp chọn (4 cột như LrC): (mục cha, nhãn, [(mục con, nhãn)]). Cha không có con = tự nó là một mục.
COPY_LAYOUT = [
    [("treatment", "Treatment & Profile", []),
     ("basic", "Basic", [("wb", "White Balance"), ("exposure", "Exposure"), ("contrast", "Contrast"),
                         ("highlights", "Highlights"), ("shadows", "Shadows"), ("whites", "Whites"),
                         ("blacks", "Blacks"), ("burn", "Vùng cháy (AI)"), ("texture", "Texture"), ("clarity", "Clarity"), ("dehaze", "Dehaze"),
                         ("vibrance", "Vibrance"), ("saturation", "Saturation")]),
     ("curve", "Curve", [("pcurve", "Parametric Curve"), ("pointcurve", "Point Curve")])],
    [("mixer", "Color Mixer", [("hsl", "Mixer (HSL)"), ("bwmix", "B&W Mix"), ("skin_tone", "Auto trắng da")]),
     ("grading", "Color Grading", []),
     ("detail", "Detail", [("sharpen", "Sharpening"), ("smart_dn", "Smart Denoise"), ("nr_lum", "Luminance Noise Reduction"),
                           ("nr_color", "Color Noise Reduction"), ("flicker_rm", "Smart Deflicker (khử nháy, đều sáng)")]),
     ("lens", "Lens Corrections", [("lens_ca", "Remove Chromatic Aberration"), ("lens_distort", "Manual Distortion"),
                                   ("lens_vig", "Manual Vignetting")]),
     ("transform", "Transform", [("upright_mode", "Upright Mode"), ("upright_tr", "Upright Transforms"),
                                 ("manual_tr", "Manual Transform")])],
    [("effects", "Effects", [("pc_vignette", "Post-Crop Vignetting"), ("grain", "Grain")]),
     ("remove", "Remove", [("spots", "Spot Removal"), ("redeye", "Red Eye")]),
     ("crop", "Crop", []),
     ("crop_ai", "Phục hồi nét sau crop", []),
     ("calibration", "Calibration", [])],
    [("masks", "Masking", []),
     ("shape", "Nắn dáng", []),
     ("retouch", "Retouch", [("rt_heal", "Heal"), ("rt_db", "Dodge & Burn"), ("rt_vol", "Portrait Volumes"),
                             ("rt_teeth", "Làm trắng răng"), ("rt_area", "Vùng da")])],
]
# nhóm cũ -> mục con tương ứng (để mở lại lựa chọn / preset cũ trong hộp mới)
GROUP_ITEMS = {"tone": ["exposure", "contrast", "highlights", "shadows", "whites", "blacks"],
               "presence": ["texture", "clarity", "dehaze", "vibrance", "saturation"],
               "basic": ["wb", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "burn", "texture",
                         "clarity", "dehaze", "vibrance", "saturation"],
               "remove": ["spots", "redeye"]}
for _col in COPY_LAYOUT:
    for _pid, _lab, _ch in _col:
        if _ch and _pid not in GROUP_ITEMS:
            GROUP_ITEMS[_pid] = [c for c, _ in _ch]


def item_keys(item):
    """Các khoá thiết lập của một mục (tên nhóm GROUPS hoặc mục con COPY_ITEMS). "crop" không có khoá."""
    if item in GROUPS:
        return GROUPS[item][1]
    if item in COPY_ITEMS:
        return COPY_ITEMS[item]
    return [k for c in GROUP_ITEMS.get(item, []) for k in item_keys(c)]


def is_copy_item(item):
    return item in GROUPS or item in COPY_ITEMS or item in GROUP_ITEMS or item == "crop"


def expand_items(items):
    """Nhóm (kể cả nhóm cũ: tone, presence...) -> mục lá như trong hộp Copy Settings."""
    out = []
    for g in items:
        for x in (expand_items(GROUP_ITEMS[g]) if g in GROUP_ITEMS else [g]):
            if x not in out:
                out.append(x)
    return out


# ------------------------------------------------------------------ tiện ích thiết lập

def get(s, k):
    v = (s or {}).get(k)
    return DEFAULTS[k] if v is None else v


def clean(s):
    """Bỏ các giá trị bằng mặc định (để lưu gọn và biết ảnh có chỉnh hay chưa)."""
    out = {}
    for k, v in (s or {}).items():
        if k not in DEFAULTS:
            continue
        d = DEFAULTS[k]
        if k.startswith("curve_"):
            if v and not _is_identity_curve(v):
                out[k] = [[float(a), float(b)] for a, b in v]
            continue
        if k in LIST_KEYS:
            if v:
                out[k] = v
            continue
        if v is None or v == d:
            continue
        if isinstance(d, float) and isinstance(v, (int, float)) and abs(v - d) < 1e-6:
            continue
        out[k] = v
    if "flicker_amt" not in out:
        out.pop("flicker", None)
    if "sd_amt" not in out:
        out.pop("sd_sharp", None)
        out.pop("sd_tex", None)
    if "ca_amt" not in out:
        out.pop("ca_from", None)
    if "skin_amt" not in out:
        for k in GROUP_SKIN:
            out.pop(k, None)
    return out


GROUP_SKIN = COPY_ITEMS["skin_tone"]
OVERRIDES = ("auto", "logo", "preset")
INDOOR_WORDS = ("nhà thi đấu", "trong nhà", "futsal", "indoor", "gym", "hội trường")


def scene_of(*names):
    """Tên preset (và tên nhóm) nói ảnh chụp trong nhà -> "indoor", còn lại None."""
    text = unicodedata.normalize("NFC", " ".join(n for n in names if n)).lower()
    return "indoor" if any(w in text for w in INDOOR_WORDS) else None


def is_edited(s):
    c = clean(s)
    for k in (*OVERRIDES, "scene"):
        c.pop(k, None)
    return bool(c)


def effective(s):
    """Thiết lập thực sự áp dụng: bỏ các nhóm có công tắc panel đang tắt."""
    off = (s or {}).get("off")
    if not off:
        return s
    drop = set()
    for g in off:
        drop.update(GROUPS.get(g, ("", []))[1])
    return {k: v for k, v in s.items() if k not in drop}


def overrides(s):
    return {k: s[k] for k in OVERRIDES if (s or {}).get(k) is not None}


def subset(s, groups):
    keys = set()
    for g in groups:
        keys.update(item_keys(g))
    return {k: v for k, v in (s or {}).items() if k in keys}


def merge(dst, src, groups):
    """Gán các nhóm `groups` từ src vào dst (nhóm được chọn mà src không có -> về mặc định)."""
    out = dict(dst or {})
    for g in groups:
        for k in item_keys(g):
            out.pop(k, None)
            if k in (src or {}):
                out[k] = src[k]
    return clean(out)


def _is_identity_curve(pts):
    return all(abs(a - b) < 0.5 for a, b in pts) if pts else True


# ------------------------------------------------------------------ màu cơ bản

_XS = np.linspace(0, 1, 4096, dtype=np.float32)
_LIN = srgb_to_linear(_XS)


def lut_apply(img, lut):
    """Áp LUT 4096 mức cho mảng giá trị 0..1."""
    idx = np.clip(img * 4095 + 0.5, 0, 4095).astype(np.uint16)
    if img.size < 1e5 or lut.shape != (4096,):
        return lut[idx]
    table = np.empty(65536, np.float32)
    table[:4096] = lut
    return lut16(idx, table)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0, 1)
    return t * t * (3 - 2 * t)


def blur(img, sigma):
    """Gaussian nhanh cho sigma lớn: thu nhỏ -> làm mờ -> phóng lại."""
    if sigma <= 0.3:
        return img
    h, w = img.shape[:2]
    f = 1.0
    if sigma > 8:
        f = 4.0 / sigma
        small = cv2.resize(img, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), 4.0)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    return accel.gaussian(img, sigma)


def guided(I, r, eps):
    """Guided filter (He et al.) với ảnh dẫn = chính nó: làm mượt giữ cạnh, dùng cho Highlights/Shadows."""
    h, w = I.shape
    f = 1.0
    if r > 16:  # tính ở ảnh nhỏ cho nhanh rồi phóng hệ số a, b
        f = 16.0 / r
        Is = cv2.resize(I, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)
        rs = 16
    else:
        Is, rs = I, max(1, int(r))
    k = (2 * rs + 1, 2 * rs + 1)
    m = cv2.boxFilter(Is, -1, k)
    v = cv2.boxFilter(Is * Is, -1, k) - m * m
    a = v / (v + eps)
    b = m - a * m
    a = cv2.boxFilter(a, -1, k)
    b = cv2.boxFilter(b, -1, k)
    if f < 1:
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_LINEAR)
    a *= I
    if f < 1:
        b = cv2.resize(b, (w, h), interpolation=cv2.INTER_LINEAR)
    a += b
    return a


# ------------------------------------------------------------------ cân bằng trắng

K_TEMP = 0.0040
K_TINT = 0.0030


def wb_gains(temp, tint):
    """Hệ số nhân kênh (linear) cho Temp/Tint (-100..100). Temp+ ấm hơn, Tint+ hồng tím hơn."""
    lr = K_TEMP * temp + K_TINT * tint
    lb = -K_TEMP * temp + K_TINT * tint
    lg = -K_TINT * tint
    g = np.exp(np.array([lr, lg, lb], np.float32))
    Y = np.array([0.2126, 0.7152, 0.0722], np.float32)
    return g / float(np.dot(Y, g))


def wb_from_sample(rgb_srgb, cur_temp=0.0, cur_tint=0.0):
    """Ống hút cân bằng trắng: trả về (temp, tint) để điểm mẫu thành xám trung tính."""
    lin = srgb_to_linear(np.asarray(rgb_srgb, np.float32).reshape(3))
    lin = np.maximum(lin, 1e-4)
    lr = math.log(lin[1] / lin[0])   # ln(G/R)
    lb = math.log(lin[1] / lin[2])   # ln(G/B)
    d_tint = (lr + lb) / (4 * K_TINT)
    d_temp = (lr - lb) / (2 * K_TEMP)
    return (float(np.clip(cur_temp + d_temp, -100, 100)), float(np.clip(cur_tint + d_tint, -100, 100)))


# ------------------------------------------------------------------ đường cong

def monotone_curve(points, n=4096):
    """Nội suy đơn điệu (Fritsch–Carlson) qua các điểm (0..255) -> LUT 0..1."""
    pts = sorted((float(x), float(y)) for x, y in points)
    xs = np.array([p[0] for p in pts]) / 255.0
    ys = np.array([p[1] for p in pts]) / 255.0
    if len(xs) < 2:
        return _XS.copy()
    _, uniq = np.unique(xs, return_index=True)
    xs, ys = xs[uniq], ys[uniq]
    d = np.diff(ys) / np.maximum(np.diff(xs), 1e-9)
    m = np.zeros_like(xs)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        m[i] = 0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2
    for i in range(len(d)):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            s = a * a + b * b
            if s > 9:
                t = 3 / math.sqrt(s)
                m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    x = _XS.astype(np.float64)
    out = np.interp(x, xs, ys)
    idx = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    inside = (x >= xs[0]) & (x <= xs[-1])
    x0, x1 = xs[idx], xs[idx + 1]
    h = np.maximum(x1 - x0, 1e-9)
    t = (x - x0) / h
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    herm = h00 * ys[idx] + h10 * h * m[idx] + h01 * ys[idx + 1] + h11 * h * m[idx + 1]
    out = np.where(inside, herm, out)
    return np.clip(out, 0, 1).astype(np.float32)


def parametric_lut(s):
    hl, li, da, sh = (get(s, k) / 100.0 for k in ("pc_highlights", "pc_lights", "pc_darks", "pc_shadows"))
    if not any((hl, li, da, sh)):
        return None
    s1, s2, s3 = (get(s, k) / 100.0 for k in ("pc_split1", "pc_split2", "pc_split3"))
    x = _XS
    edges = [(0.0, s1), (s1, s2), (s2, s3), (s3, 1.0)]
    vals = [sh, da, li, hl]
    delta = np.zeros_like(x)
    for (a, b), v in zip(edges, vals):
        if v == 0:
            continue
        c, wdt = (a + b) / 2, max(b - a, 0.05)
        bump = np.clip(1 - ((x - c) / wdt) ** 2, 0, 1) ** 1.5
        delta += v * 0.22 * bump
    env = np.minimum(1, np.minimum(x * 6, (1 - x) * 6))
    y = np.clip(x + delta * env, 0, 1)
    return np.maximum.accumulate(y).astype(np.float32)


def curve_luts(s):
    """Trả về LUT cho R, G, B (đã gộp parametric + master + từng kênh) hoặc None."""
    master = parametric_lut(s)
    pts = get(s, "curve_rgb")
    if pts and not _is_identity_curve(pts):
        pc = monotone_curve(pts)
        master = pc if master is None else lut_apply(master, pc)
    luts = []
    any_ch = False
    for k in ("curve_r", "curve_g", "curve_b"):
        p = get(s, k)
        if p and not _is_identity_curve(p):
            c = monotone_curve(p)
            luts.append(c if master is None else lut_apply(master, c))
            any_ch = True
        else:
            luts.append(master)
    if master is None and not any_ch:
        return None
    return [l if l is not None else _XS for l in luts]


# ------------------------------------------------------------------ calibration / profile

def calibration_matrix(s):
    """Ma trận 3x3 (tuyến tính) dịch Hue / Saturation của 3 màu cơ bản R, G, B, giữ nguyên điểm trắng."""
    vals = [(get(s, f"cal_{c}_h") / 100.0, get(s, f"cal_{c}_s") / 100.0) for c in ("red", "green", "blue")]
    if not any(h or sa for h, sa in vals):
        return None
    M = np.zeros((3, 3), np.float32)
    for i, (h, sa) in enumerate(vals):
        col = np.zeros(3, np.float32)
        col[i] = 1.0
        # hue: đẩy màu cơ bản sang màu kế bên (R→G→B→R khi dương)
        nxt, prv = (i + 1) % 3, (i - 1) % 3
        if h > 0:
            col[nxt] += 0.35 * h
        elif h < 0:
            col[prv] += -0.35 * h
        # saturation: xa / gần trục xám
        grey = col.mean()
        col = grey + (col - grey) * (1 + 0.6 * sa)
        M[:, i] = col
    return M / np.maximum(M.sum(axis=1, keepdims=True), 1e-6)    # giữ trắng


# profile: (tương phản, độ rực, ấm, đẩy riêng xanh lá / xanh trời)
LOOKS = {"vivid": (0.18, 0.28, 0.0, 0.0), "landscape": (0.10, 0.12, 0.0, 0.22), "portrait": (-0.06, -0.05, 0.08, 0.0),
         "neutral": (-0.16, -0.14, 0.0, 0.0), "flat": (-0.38, -0.12, 0.0, 0.0)}


def _profile_look(rgb, name, amt):
    """Profile kiểu LrC: "nền" màu ban đầu trước mọi thanh kéo. amt: 0..2 (Amount 0..200%)."""
    if name in ("color", "mono") or amt == 0:
        return rgb
    if name.startswith("lut:"):
        return colorlut.look(rgb, name, amt)
    con, sat, warm, green_blue = LOOKS.get(name, (0, 0, 0, 0))
    con, sat, warm, green_blue = con * amt, sat * amt, warm * amt, green_blue * amt
    x = np.clip(rgb, 0, 1)
    if con:
        x = x - con * 0.9 * np.sin(2 * np.pi * x) / (2 * np.pi)
    lab = cv2.cvtColor(np.clip(x, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    a, b = lab[..., 1], lab[..., 2]
    f = 1 + sat
    if green_blue:
        hue = np.degrees(np.arctan2(b, a)) % 360
        gb = np.exp(-((hue - 150) / 50) ** 2) + np.exp(-((hue - 250) / 40) ** 2)
        f = f + green_blue * gb
    if name == "portrait":
        hue = np.degrees(np.arctan2(b, a)) % 360
        f = f - 0.12 * amt * np.exp(-((hue - 55) / 22) ** 2)
    lab[..., 1] = a * f
    lab[..., 2] = b * f + warm * 6
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)


# ------------------------------------------------------------------ xử lý chính
CALIBRATE = [f"cal_{c}_{k}" for c in ("red", "green", "blue") for k in "hs"]
LIGHT_KEYS = ["temp", "tint", "exposure", "dehaze", "profile", "profile_amount", *CALIBRATE]                 # quyết định _light
TONE_STEP = ("contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity")                  # quyết định _tone
OUTPUT_KEYS = [k for k in DEFAULTS if k.startswith(("sharp_", "vig_", "grain_"))]                            # apply_output
GRADE = [k for k in DEFAULTS if k.startswith("cg_") and k.endswith(("_s", "_l"))]
COLOUR_KEYS = {*LIGHT_KEYS, *TONE_STEP, "vibrance", "saturation", "bw", "cal_shadow_tint",                   # apply_global
               *(k for k in DEFAULTS if k.startswith(("pc_", "curve_", "cg_", "hue_", "sat_", "lum_", "bw_", "nr_")))}


def once(memo, key, make):
    """make() hoặc kết quả đã nhớ của nó. memo None: luôn tính. key: (tên bước, các thiết lập ảnh hưởng tới nó...)."""
    if memo is None:
        return make()
    if key not in memo:
        memo[key] = make()
    return memo[key]


class Latest(dict):
    """Bộ nhớ các bước cho Develop lúc đang kéo thanh: mỗi bước chỉ giữ kết quả gần nhất. Kéo Hue thì bước sáng và Tone ở
    trước nó không đổi, khỏi tính lại; kéo Exposure thì mọi bước đều đổi, repeats() báo để khỏi mất công giữ."""

    def __init__(self):
        super().__init__()
        self._asked = self._image = None

    def __setitem__(self, key, value):
        for k in [k for k in self if k[0] == key[0]]:
            del self[k]
        super().__setitem__(key, value)

    def repeats(self, image, key):
        """Lần dựng trước cũng hỏi đúng ảnh này, key này. Ảnh khác (vừa xoay, vừa đổi Lens): quên các bước chỉnh màu của ảnh cũ."""
        same = self._image is image and self._asked == key
        if self._image is not image:
            for k in [k for k in self if k[0] in ("light", "soft", "tone")]:
                del self[k]
        self._image, self._asked = image, key
        return same


def bands(h, w, px=1 << 18):
    """Các dải ngang (đầu, cuối) của ảnh h x w, mỗi dải khoảng px điểm ảnh. Phép tính theo từng điểm ảnh chạy trên từng dải
    cho cùng kết quả mà không phải giữ các bản sao cỡ cả ảnh: ảnh 24 MP đỡ khoảng 2 GB RAM, lại vừa bộ nhớ đệm của CPU."""
    n = max(32, -(-px // max(1, w)))
    return [(y, min(h, y + n)) for y in range(0, h, n)]


_threads, _crew = 1, None


def use_threads(n):
    """Số luồng tính các dải cùng lúc trong tiến trình này."""
    global _threads, _crew
    if n != _threads:
        _threads, old, _crew = n, _crew, ThreadPoolExecutor(n, "dai") if n > 1 else None
        native.threads(n)
        if old:
            old.shutdown(wait=False)


def each(rows, fn):
    """fn(đầu, cuối) cho mọi dải; các dải không phụ thuộc nhau."""
    crew = _crew
    if crew is None or len(rows) < 2:
        for y0, y1 in rows:
            fn(y0, y1)
    else:
        for _ in crew.map(lambda r: fn(*r), rows):
            pass


def apply_global(rgb, s, nr_scale=1.0, view=None, memo=None, own=False):
    """Các điều chỉnh toàn ảnh (trước crop). nr_scale = độ phân giải hiện tại / độ phân giải gốc.
    view (region.View): rgb chỉ là một vùng của ảnh; cạnh dài và mức sáng nền lấy theo cả ảnh.
    memo (dict): giữ lại các bước đầu giữa những lần dựng CÙNG một ảnh chỉ khác nhau ở nhóm Tone (Auto Tone dò hàng
    trăm lần), khỏi tính lại. Latest: các lần dựng được khác nhau ở mọi thanh (preview của Develop).
    own: được ghi đè lên rgb (float32) để đỡ RAM."""
    s = s or {}
    hdr = rawlib.over(rgb)                       # ảnh RAW: còn dữ liệu vùng sáng ngoài khung
    if not is_edited(s):
        return np.minimum(rgb, 1, out=rgb if own else None) if hdr else rgb
    h, w = rgb.shape[:2]
    long = view.long if view else max(h, w)
    rows = bands(h, w)
    ev, pull = get(s, "exposure"), max(0.0, -get(s, "highlights") / 100.0) if hdr else 0.0
    own = own and memo is None and rgb.dtype == np.float32 and rgb.flags.writeable and rgb.flags.c_contiguous
    nrc, nrl = get(s, "nr_color") / 100.0, get(s, "nr_lum") / 100.0
    nr = nrc > 0 or nrl > 0
    p = grade.params(s, pull) if grade.ready() and grade.usable(rgb) else None
    lut = str(get(s, "profile")).startswith("lut:") and get(s, "profile_amount")
    before = (ev, pull)                          # mọi thứ quyết định bước sáng
    if isinstance(memo, Latest):
        before = (pull, *(get(s, k) for k in LIGHT_KEYS))
        if not p or not memo.repeats(rgb, before):
            memo = None
    if p and memo is None and not lut and p.dehaze <= 0 and not any(get(s, k) for k in ("highlights", "shadows", "texture", "clarity")):
        lab = grade.run(grade.ALL_LAB if nr else grade.ALL, rgb, rgb if own else np.empty_like(rgb), p)      # một lượt là xong
    else:
        lab = once(memo, ("light", *before), lambda: _light(rgb, s, hdr, pull, long, rows, view, memo, rgb if own else None, None if lut else p))
        kept = lab
        if memo is not None and p is None:
            lab = lab.copy()
        tone = tuple(get(s, k) for k in TONE_STEP) if isinstance(memo, Latest) else None

        def toned():
            return _tone(lab, s, long, rows, lambda f: once(memo, ("soft", *before, get(s, "contrast")), f), p)
        L = once(memo, ("tone", *before, *tone), toned) if tone else toned()
        if p:
            lab = grade.run(grade.COLOUR_LAB if nr else grade.COLOUR, kept, np.empty_like(kept) if memo is not None else kept, p, lum=L)
            del L
        else:
            colour = _colour(s, keep_lab=nr)

            def paint(y0, y1):
                lab[y0:y1] = colour(lab[y0:y1])
            each(rows, paint)
    if not nr:
        return lab                               # đã là RGB
    # 9) Khử nhiễu (module denoise): nhiễu màu (Detail / Smoothness) rồi nhiễu hạt (Detail / Contrast)
    if nrc > 0:
        denoise.color(lab, nrc, get(s, "nr_color_detail") / 100.0, get(s, "nr_color_smooth") / 100.0, own=True)
    if nrl > 0 and nr_scale > 0.2:          # ảnh thumbnail rất nhỏ: nhiễu hạt không thấy, bỏ qua cho nhanh
        light = lab[..., 0]
        clean = denoise.luminance(light, nrl, get(s, "nr_lum_detail") / 100.0, get(s, "nr_lum_contrast") / 100.0, own=True)
        if clean is not light:
            lab[..., 0] = clean

    def back(y0, y1):
        lab[y0:y1] = np.clip(cv2.cvtColor(lab[y0:y1], cv2.COLOR_Lab2RGB), 0, 1)
    each(rows, back)
    return lab


def _light(rgb, s, hdr, pull, long, rows, view, memo, out, p):
    """Bước 1: WB + Exposure + Dehaze (không gian tuyến tính) và profile -> ảnh Lab. out: nơi ghi, None = mảng mới.
    p: thông số cho Rust, None = tính bằng numpy."""
    temp, tint, ev, dh = get(s, "temp"), get(s, "tint"), get(s, "exposure"), get(s, "dehaze") / 100.0
    calm = calibration_matrix(s)
    name, amount = get(s, "profile"), get(s, "profile_amount") / 100.0
    out = np.empty(rgb.shape, np.float32) if out is None else out

    def linear(x):
        lin = rawlib.to_linear(x) if hdr else lut_apply(x, _LIN)
        return lin if calm is None else cv2.transform(lin, calm)

    def to_lab(x):
        return cv2.cvtColor(np.clip(_profile_look(x, name, amount), 0, 1), cv2.COLOR_RGB2Lab)
    if p and dh <= 0:
        return grade.run(grade.LIGHT, rgb, out, p)
    if not (temp or tint or ev or dh or calm is not None or pull):
        def plain(y0, y1):
            out[y0:y1] = to_lab(rgb[y0:y1].astype(np.float32, copy=False))
        each(rows, plain)
        return out
    gains = wb_gains(temp, tint) * (2.0 ** ev)
    whole = None if memo is None or p else once(memo, ("lin",), lambda: linear(rgb))

    def lit(y0, y1):
        return (linear(rgb[y0:y1]) if whole is None else whole[y0:y1]) * gains
    if dh > 0:
        dark = grade.darkest(rgb, p) if p else np.empty(rgb.shape[:2], np.float32)

        def least(y0, y1):
            lin = lit(y0, y1)
            dark[y0:y1] = np.minimum(np.minimum(lin[..., 0], lin[..., 1]), lin[..., 2])
        if not p:
            each(rows, least)
        dark = blur(dark, long * 0.02)
        ref = lut_apply(view.ref[::2, ::2], _LIN) if view else None      # mức sáng nền tính trên cả ảnh (bản nhỏ), không phải riêng vùng này
        ref = (linear(rgb[::6, ::6]) if ref is None else ref if calm is None else cv2.transform(ref, calm)) * gains
        A = max(float(np.percentile(ref.max(axis=2), 99.5)), 0.3)
        if p:
            p.air = A
            return grade.run(grade.LIGHT, rgb, out, p, dark=dark)

    def full(y0, y1):
        lin = lit(y0, y1)
        if dh > 0:
            v = np.clip(dh * 0.6 * dark[y0:y1] / A, 0, 0.85)[..., None]
            lin = (lin - v * A) / (1 - v)
        elif dh < 0:
            lin = lin * (1 + dh * 0.55) - dh * 0.55 * 0.75
        if pull:
            lin = rawlib.recover(lin, pull)
        out[y0:y1] = to_lab(linear_to_srgb(np.maximum(lin, 0)))
    each(rows, full)
    return out


def _tone(lab, s, long, rows, held, p=None):
    """Bước 2, 3 trên kênh sáng của lab (ghi đè): Contrast, Highlights, Shadows, Whites, Blacks, Texture, Clarity.
    p: thông số cho Rust; khi đó lab giữ nguyên, trả về kênh sáng mới (0..1). held(f): f() hoặc bản đã nhớ của nó."""
    c, hl, sh, wh, bl, tex, cla = (get(s, k) / 100.0 for k in ("contrast", "highlights", "shadows", "whites", "blacks", "texture", "clarity"))
    L = np.empty(lab.shape[:2], np.float32)
    if p:
        grade.lum(grade.SPLIT, L, p, src=lab)
        grade.lum(grade.LEVELS, L, p, soft=held(lambda: guided(L, long * SOFT_R, SOFT_EPS)) if hl or sh else None)
        if tex:
            grade.lum(grade.TEXTURE, L, soft=blur(L, max(0.8, long * 0.0012)), k=tex)
        if cla:
            grade.lum(grade.CLARITY, L, soft=blur(L, long * 0.012), k=cla)
        return L

    def contrast(y0, y1):
        x = lab[y0:y1, :, 0] / 100.0
        L[y0:y1] = x - c * 0.75 * np.sin(2 * np.pi * x) / (2 * np.pi) if c else x
    each(rows, contrast)
    soft = held(lambda: guided(L, long * SOFT_R, SOFT_EPS)) if hl or sh else None

    def levels(y0, y1):
        x = L[y0:y1]
        if hl or sh:
            base = soft[y0:y1]
            nb = base.copy()
            if sh:
                nb += sh * 0.30 * (1 - smoothstep(0.0, 0.6, base)) * (0.35 + 0.65 * base / 0.6).clip(0, 1)
            if hl:
                nb += hl * 0.30 * smoothstep(0.35, 1.0, base)
            x = nb + (x - base)
        if wh:
            x = x + wh * 0.18 * smoothstep(0.45, 1.0, x)
        if bl:
            x = x + bl * 0.15 * (1 - smoothstep(0.0, 0.5, x))
        L[y0:y1] = x

    def texture(y0, y1):                         # chi tiết vừa
        x = L[y0:y1]
        L[y0:y1] = x + tex * 0.9 * (x - soft[y0:y1])

    def clarity(y0, y1):                         # tương phản cục bộ, tập trung trung tông
        x = L[y0:y1]
        mid = 1 - np.abs(2 * np.clip(x, 0, 1) - 1) ** 2
        L[y0:y1] = x + cla * 0.6 * (x - soft[y0:y1]) * mid

    def store(y0, y1):
        lab[y0:y1, :, 0] = np.clip(L[y0:y1], 0, 1) * 100.0
    if hl or sh or wh or bl:
        each(rows, levels)
    if tex:
        soft = None
        soft = blur(L, max(0.8, long * 0.0012))
        each(rows, texture)
    if cla:
        soft = None
        soft = blur(L, long * 0.012)
        each(rows, clarity)
    each(rows, store)


def _colour(s, keep_lab=False):
    """Bước 4 đến 8 -> hàm tính một dải: Lab vào, RGB ra (keep_lab: ra Lab, để khử nhiễu tiếp)."""
    luts = curve_luts(s)
    hue_v, sat_v, lum_v, bw_v = ([get(s, f"{k}_{c}") for c in COLORS8] for k in ("hue", "sat", "lum", "bw"))
    bw = bool(get(s, "bw")) or get(s, "profile") == "mono"
    need_hsv = any(hue_v) or any(sat_v) or any(lum_v) or (bw and any(bw_v))
    vib, sat = get(s, "vibrance") / 100.0, get(s, "saturation") / 100.0
    st = 0.0 if bw else get(s, "cal_shadow_tint") / 100.0
    grading = any(get(s, k) for k in GRADE)
    in_lab = keep_lab or any(lum_v) or vib or sat or bw or grading or st
    cx = HUE_CENTERS + [360]

    def run(lab):
        rgb = cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)
        # 4) Tone curve (parametric + point, theo từng kênh RGB)
        if luts:
            rgb = np.clip(rgb, 0, 1)
            for i in range(3):
                rgb[..., i] = lut_apply(rgb[..., i], luts[i])
        # 5) Color mixer HSL
        lum_shift = bw_shift = None
        if need_hsv:
            hsv = cv2.cvtColor(np.clip(rgb, 0, 1), cv2.COLOR_RGB2HSV)
            H, S = hsv[..., 0], hsv[..., 1]

            def interp(vals):
                return np.interp(H, cx, vals + [vals[0]]).astype(np.float32)
            if any(hue_v):
                hsv[..., 0] = (H + interp([v / 100.0 * 30.0 for v in hue_v])) % 360
            if any(sat_v):
                hsv[..., 1] = np.clip(S * (1 + interp([v / 100.0 for v in sat_v])), 0, 1)
            if any(lum_v):
                lum_shift = interp([v / 100.0 * 22.0 for v in lum_v]) * np.sqrt(S)
            if bw and any(bw_v):
                bw_shift = interp([v / 100.0 * 30.0 for v in bw_v]) * np.sqrt(S)
            if any(hue_v) or any(sat_v):
                rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
        rgb = np.clip(rgb, 0, 1)
        if not in_lab:
            return rgb                           # không còn gì phải làm trong Lab
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab)
        if lum_shift is not None:
            lab[..., 0] = np.clip(lab[..., 0] + lum_shift, 0, 100)

        # 6) Vibrance / Saturation (trên độ bão hoà Lab)
        if vib or sat:
            a, b = lab[..., 1], lab[..., 2]
            C = np.hypot(a, b)
            f = np.full_like(C, 1 + sat)
            if vib:
                hue = np.degrees(np.arctan2(b, a))
                skin = 1 - 0.6 * np.exp(-((hue - 55) / 25) ** 2) if vib > 0 else 1.0
                f = f * (1 + vib * np.clip(1 - C / 70, 0, 1) * skin)
            lab[..., 1] = a * f
            lab[..., 2] = b * f

        # 7) Đen trắng
        if bw:
            if bw_shift is not None:
                lab[..., 0] = np.clip(lab[..., 0] + bw_shift, 0, 100)
            lab[..., 1] = 0
            lab[..., 2] = 0

        # 8) Color grading (shadows / midtones / highlights / global)
        if grading:
            x = np.clip(lab[..., 0] / 100.0 - get(s, "cg_balance") / 100.0 * 0.3, 0, 1)
            p = 1 + (50 - get(s, "cg_blend")) / 50.0
            ws, wh_ = (1 - x) ** 2, x ** 2
            wm = np.clip(1 - ws - wh_, 0, 1)
            if p != 1:
                ws, wm, wh_ = ws ** p, wm ** p, wh_ ** p
            for key, wgt in (("shadow", ws), ("mid", wm), ("high", wh_), ("global", 1.0)):
                hh, ss, ll = get(s, f"cg_{key}_h"), get(s, f"cg_{key}_s") / 100.0, get(s, f"cg_{key}_l") / 100.0
                if ss:
                    rad = math.radians(hh)
                    lab[..., 1] += ss * 30 * math.cos(rad) * wgt
                    lab[..., 2] += ss * 30 * math.sin(rad) * wgt
                if ll:
                    lab[..., 0] = np.clip(lab[..., 0] + ll * 20 * wgt, 0, 100)

        # 8b) Calibration: Shadows tint (xanh lá ↔ hồng tím ở vùng tối)
        if st:
            wsh = (1 - np.clip(lab[..., 0] / 100.0, 0, 1)) ** 2
            lab[..., 1] += st * 12 * wsh
        return lab if keep_lab else np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)
    return run


def rotate(rgb, angle):
    if not angle or abs(angle) < 0.01:
        return rgb
    h, w = rgb.shape[:2]
    t = math.radians(abs(angle))
    c, s_ = math.cos(t), math.sin(t)
    scale = max((w * c + h * s_) / w, (w * s_ + h * c) / h)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    return cv2.warpAffine(rgb, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def edge_strength(L):
    """Độ mạnh của cạnh (cho Masking của Sharpening)."""
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.GaussianBlur(np.hypot(gx, gy), (0, 0), 1.5)


def _grain_tile(rng, view, h, w, size):
    """Hạt cho một vùng: lát từ một ô 1024 theo toạ độ ảnh, nên kéo ảnh hạt không nhảy."""
    n = max(1, int(1024 / size))
    t = cv2.resize(rng.standard_normal((n, n)).astype(np.float32), (1024, 1024), interpolation=cv2.INTER_LINEAR)
    ox, oy = int(view.off[0]), int(view.off[1])
    return t[np.ix_((oy + np.arange(h)) % 1024, (ox + np.arange(w)) % 1024)]


def apply_output(rgb, s, px_scale=1.0, seed=0, view=None, own=False):
    """Sau crop/resize: Sharpening, Vignette, Grain. px_scale = tỉ lệ ảnh này / ảnh xuất. own: được ghi đè lên rgb."""
    s = s or {}
    amt = get(s, "sharp_amount") / 100.0
    vig = get(s, "vig_amount") / 100.0
    gr = get(s, "grain_amount") / 100.0
    if not (amt or vig or gr):
        return rgb
    if not (own and rgb.dtype == np.float32 and rgb.flags.writeable):
        rgb = rgb.astype(np.float32, copy=True)
    h, w = rgb.shape[:2]
    rows = bands(h, w)
    if amt:
        _sharpen(rgb, s, amt, px_scale, view, rows)
    vignette = _vignette(rgb, s, vig, view) if vig else None
    if vig and vignette is None:                 # Rust đã làm xong trên cả ảnh
        vig = 0
    if gr:
        rng = np.random.default_rng(seed)
        size = 1 + get(s, "grain_size") / 100.0 * 3 * max(px_scale, 0.3)
        rough = get(s, "grain_rough") / 100.0
        if view:
            noise = _grain_tile(rng, view, h, w, size)
            fine = _grain_tile(rng, view, h, w, 1) if rough > 0 else None
        else:
            noise = rng.standard_normal((max(1, int(h / size)), max(1, int(w / size)))).astype(np.float32)
            if not vig and native.grain(rgb, noise, gr * .04, rough, seed):
                return rgb
            noise = cv2.resize(noise, (w, h), interpolation=cv2.INTER_LINEAR)
    for y0, y1 in rows:
        x = rgb[y0:y1]
        if vig:
            x = vignette(x, y0)
        if gr:
            n = noise[y0:y1]
            if rough > 0:                        # Roughness: thêm hạt nhỏ không đều
                f = fine[y0:y1] if view else rng.standard_normal((y1 - y0, w)).astype(np.float32)
                n = n * (1 - 0.5 * rough) + f * 0.6 * rough
            x = np.clip(x + (gr * 0.04 * n)[..., None], 0, 1)
        if vig or gr:
            rgb[y0:y1] = x
    return rgb


def _sharpen(rgb, s, amt, px_scale, view, rows):
    """Sharpening trên kênh sáng, ghi đè lên rgb."""
    L = np.empty(rgb.shape[:2], np.float32)
    fast = grade.ready() and grade.usable(rgb)

    def light(y0, y1):
        L[y0:y1] = cv2.cvtColor(np.clip(rgb[y0:y1], 0, 1), cv2.COLOR_RGB2Lab)[..., 0]
    if fast:
        grade.lum(grade.LIGHTNESS, L, src=rgb)
    else:
        each(rows, light)
    soft = accel.gaussian(L, max(0.4, get(s, "sharp_radius") * px_scale))
    det = get(s, "sharp_detail") / 100.0
    lim = 2.0 + 30.0 * det              # Detail thấp: chặn quầng sáng (halo) ở cạnh mạnh
    m = get(s, "sharp_masking") / 100.0
    if m > 0:
        g = edge_strength(L)
        thr = view.thr if view else np.percentile(g[::4, ::4], 30 + m * 65)
    if fast:
        return grade.crisp(rgb, L, soft, g if m > 0 else None, amt, lim, 0.6 + 0.8 * det, float(thr) if m > 0 else 0.0)

    def crisp(y0, y1):
        hp = L[y0:y1] - soft[y0:y1]
        hp = lim * np.tanh(hp / lim) * (0.6 + 0.8 * det)
        if m > 0:
            hp = hp * smoothstep(thr * 0.5, thr * 1.5 + 1e-3, g[y0:y1])
        lab = cv2.cvtColor(np.clip(rgb[y0:y1], 0, 1), cv2.COLOR_RGB2Lab)
        lab[..., 0] = np.clip(L[y0:y1] + amt * 1.2 * hp, 0, 100)
        rgb[y0:y1] = np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)
    each(rows, crisp)


def _vignette(rgb, s, vig, view):
    """Tối / sáng góc. Có Rust: ghi đè luôn lên rgb, trả về None. Không có: -> hàm(dải ảnh, hàng đầu của dải)."""
    h, w = rgb.shape[:2]
    (ox, oy), (W, H) = (view.off, view.size) if view else ((0, 0), (w, h))
    rnd = get(s, "vig_round") / 100.0
    pw = 2.0 + max(0.0, -rnd) * 4.0              # âm: gần hình chữ nhật bo góc
    mid, fe = get(s, "vig_mid") / 100.0, max(get(s, "vig_feather") / 100.0, 0.05)
    start = 0.15 + mid * 0.6
    style, hlp = get(s, "vig_style"), get(s, "vig_highlights") / 100.0

    def axis(n, off, size):
        """Phần của một chiều trong khoảng cách tới tâm ảnh, đã lấy mũ pw."""
        d = np.abs(np.arange(n, dtype=np.float32) + off - size / 2)
        d = d / (size / 2) if rnd <= 0 else (1 - rnd) * d / (size / 2) + rnd * d / (min(W, H) / 2)     # dương: dần thành hình tròn
        return np.ascontiguousarray(d ** pw, np.float32)
    nx, ny = axis(w, ox, W), axis(h, oy, H)
    if grade.ready() and grade.usable(rgb):
        return grade.vignette(rgb, nx, ny, pw, start - fe * 0.5, start + fe * 0.6, vig, hlp, {"paint": 1, "color": 2}.get(style, 0))

    def run(rgb, y0):
        r = ((nx + ny[y0:y0 + len(rgb), None]) / 2) ** (1 / pw)
        mask = smoothstep(start - fe * 0.5, start + fe * 0.6, r)[..., None]
        if vig > 0:
            return rgb + (1 - rgb) * vig * 0.75 * mask
        k = vig * 0.85 * mask
        if hlp > 0:                              # giữ lại vùng sáng trong vùng tối góc
            Y = (rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722)[..., None]
            k = k * (1 - hlp * smoothstep(0.55, 0.95, Y))
        if style == "paint":
            return rgb * (1 + k)
        if style == "color":                     # Color priority: tối đi nhưng giữ độ bão hoà
            lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
            lab[..., 0] *= (1 + k[..., 0])
            return np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)
        return linear_to_srgb(lut_apply(rgb, _LIN) * (1 + k))
    return run


# ------------------------------------------------------------------ Auto (Tone / WB) kiểu LrC

TONE_KEYS = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks")


def _lum(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


AUTO_RANGES = {"exposure": (-2.0, 2.0), "contrast": (-30, 30), "highlights": (-70, 20), "shadows": (-15, 70),
               "whites": (-30, 30), "blacks": (-50, 20)}
AUTO_STEP = {"exposure": 0.4, "contrast": 16, "highlights": 16, "shadows": 16, "whites": 16, "blacks": 16}


def _percentiles(x, qs):
    """np.percentile của mảng một chiều; xếp thứ tự cả mảng nhanh hơn hẳn khi mảng nhỏ."""
    x = np.sort(x)
    at = np.multiply(qs, (len(x) - 1) / 100.0)
    i = at.astype(int)
    lo, hi = x[i].astype(np.float64), x[np.minimum(i + 1, len(x) - 1)]
    return lo + (hi - lo) * (at - i)


def _tone_stats(rgb, faces=None):
    """Thống kê độ sáng, vùng giữa ảnh (chủ thể) tính gấp đôi — nền tối của ảnh đêm không kéo Auto sáng quá.
    faces: khung mặt chuẩn hoá -> thêm "face" (độ sáng trung vị vùng mặt) và "skin" (phần sáng của da) cho AI Auto Tone."""
    fast = native.tone_stats(rgb)
    if fast:
        v, light = fast
        st = dict(zip(("p005", "p25", "med", "p75", "p995", "clip", "C", "hot"), v))
    else:
        st, light = _tone_stats_numpy(rgb)
    if faces:
        from autoedit.engine.ai_tone import face_lum, skin_lum
        f, _ = face_lum(light / 100.0, faces)
        if f is not None:
            st["face"], st["skin"] = f, skin_lum(light / 100.0, faces)
    return st


def _tone_stats_numpy(rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    h, w = lab.shape[:2]
    Lc = lab[h // 4:h * 3 // 4, w // 4:w * 3 // 4, 0].ravel()
    L = np.concatenate([lab[..., 0].ravel(), Lc]) / 100.0
    p = _percentiles(L, (0.5, 25, 50, 75, 99.5))
    px = np.ascontiguousarray(rgb).reshape(-1, 3)
    top, low = (cv2.reduce(px, 1, op) for op in (cv2.REDUCE_MAX, cv2.REDUCE_MIN))      # nhanh gấp chục lần rgb.max(-1)
    st = {"p005": p[0], "p25": p[1], "med": p[2], "p75": p[3], "p995": p[4], "clip": float(np.mean(L > 0.985)),
          "C": _chroma(lab),
          "hot": float(np.mean((top > 0.985) & (low < 0.6)))}     # màu đậm bị cháy một kênh (vàng ngả chanh)
    return st, lab[..., 0]


def _chroma(lab):
    return float(np.mean(cv2.magnitude(lab[..., 1], lab[..., 2])))


def auto_targets(st):
    """Đích histogram cho Auto Tone, tính từ chính ảnh (học theo kết quả Auto của LrC trên ảnh mẫu):
    trung độ kéo ~55 % về 0,46; vùng tối mở ra; điểm trắng GIỮ nguyên nếu ảnh không cháy nhiều (không ép
    highlight làm ảnh xỉn); điểm đen sâu vừa; tương phản giữ gần như cũ."""
    m0, spread0 = st["med"], st["p75"] - st["p25"]
    med = float(np.clip(m0 + float(np.clip((0.46 - m0) * 0.55, -0.08, 0.09)), 0.22, 0.6))
    p25 = st["p25"] + (med - m0) * 0.8                       # vùng tối đi theo trung độ ...
    p25 += max(0.0, 0.20 - p25) * 0.5                          # ... và chỉ được MỞ thêm nếu còn quá tối
    return {"med": med, "p25": float(p25),
            "p995": float(np.clip(max(st["p995"], 0.94), 0.90, 0.982)),
            "p005": float(np.clip(st["p005"] * 0.5, 0.006, 0.03)),
            "spread": float(spread0 * (1 + 0.25 * (med - m0) / max(m0, 0.1)) + (0.36 - spread0) * 0.15),
            "clip": float(np.clip(st["clip"], 0.003, 0.02)),
            "C": float(np.clip(st["C"] + (30.0 - st["C"]) * 0.35, st["C"], st["C"] + 3))}


SKIN_FRAME = 0.15          # khi đo sáng theo da: độ sáng cả khung còn nặng từng này phần


def _tone_cost(st, t, e):
    by_skin = "skin" in st and "skin" in t          # đo sáng theo da: nền sáng hay tối chỉ còn là gợi ý
    w = SKIN_FRAME if by_skin else 1.0
    c = (w * (40 * (st["med"] - t["med"]) ** 2 + 25 * (st["p25"] - t["p25"]) ** 2) + 25 * (st["p995"] - t["p995"]) ** 2
         + 25 * (st["p005"] - t["p005"]) ** 2 + 8 * ((st["p75"] - st["p25"]) - t["spread"]) ** 2
         + 400 * max(0.0, st["clip"] - t["clip"]) ** 2)
    if by_skin:
        c += 150 * (st["skin"] - t["skin"]) ** 2 + 150 * (st["face"] - t["face"]) ** 2 + 1000 * max(0.0, st["med"] - t["top"]) ** 2
    if "hot" in t:
        c += 4 * max(0.0, st["hot"] - t["hot"])
    if "p75" in t:
        c += 15 * w * (st["p75"] - t["p75"]) ** 2
    reg = 0.004 * e.get("exposure", 0) ** 2 + 1.2e-5 * sum(v * v for k, v in e.items() if k != "exposure")
    return c + reg


def auto_tone(rgb, base_edit=None, vibrance=True, targets=None, faces=None):
    """Auto Tone kiểu LrC: tìm đồng thời Exposure / Contrast / Highlights / Shadows / Whites / Blacks (+ Vibrance)
    sao cho histogram ảnh đạt các đích tính riêng cho ảnh này (auto_targets). Dựng thử bằng chính apply_global
    trên ảnh nhỏ (~240 px), dò từng thanh với bước giảm dần -> mỗi ảnh ra bộ số riêng, khớp đúng thanh kéo.
    Có mặt người (targets["skin"] + faces) thì đo sáng theo da, gần như không kể nền."""
    small = rgb
    if max(rgb.shape[:2]) > 240:
        small = shrink(rgb, 240)
    base = {k: v for k, v in (base_edit or {}).items() if k not in TONE_KEYS and k != "vibrance"}
    base["auto"] = False

    t = targets or auto_targets(_tone_stats(apply_global(small, dict(base))))     # targets: đích có sẵn (vd từ AI Auto Tone)
    faces = faces if "skin" in t else None
    out = _search_rust(small, base, t, faces, vibrance) or _search(small, base, t, faces, vibrance)
    return {k: v for k, v in out.items() if abs(v) > 1e-3}


AUTO_ORDER, AUTO_ROUNDS = ("exposure", "highlights", "shadows", "whites", "blacks", "contrast"), 7
SOFT_R, SOFT_EPS = 0.015, 0.02                       # độ mượt của Highlights, Shadows (_tone)


def _search_rust(small, base, t, faces, vibrance):
    """Như _search nhưng cả vòng chạy bằng Rust, nhanh gấp nhiều lần. None: ảnh có thiết lập mà bản Rust không dựng được."""
    if not grade.ready() or not grade.usable(small) or rawlib.over(small) or str(get(base, "profile")).startswith("lut:") \
            or get(base, "dehaze") > 0 or any(get(base, k) for k in ("texture", "clarity", "nr_color", "nr_lum")):
        return None
    long = max(small.shape[:2])
    goal = [t.get(k, math.nan) for k in ("med", "p25", "p75", "p995", "p005", "spread", "clip", "hot", "skin", "face", "top")]
    v = native.tone_fit(small, grade.params(base), max(1, int(long * SOFT_R)), SOFT_EPS, [AUTO_RANGES[k] for k in AUTO_ORDER],
                        [AUTO_STEP[k] for k in AUTO_ORDER], AUTO_ROUNDS, [*goal, SKIN_FRAME, t["C"] if vibrance else math.nan], faces)
    out = dict(zip(AUTO_ORDER, v))
    return {**out, "vibrance": v[6]} if v[6] else out


def _search(small, base, t, faces, vibrance):
    """Dò từng thanh với bước giảm dần tới khi _tone_cost không giảm nữa, rồi tìm Vibrance."""
    memo, seen = {}, {}

    def render(e):
        return apply_global(small, {**base, **e}, memo=memo)

    def cost(e):
        return once(seen, tuple(e.values()), lambda: _tone_cost(_tone_stats(render(e), faces), t, e))
    e, step = dict.fromkeys(AUTO_RANGES, 0.0), dict(AUTO_STEP)
    best = cost(e)
    for _ in range(AUTO_ROUNDS):
        moved = False
        for k in AUTO_ORDER:
            for d in (1, -1):
                v = float(np.clip(e[k] + d * step[k], *AUTO_RANGES[k]))
                if v == e[k]:
                    continue
                c = cost({**e, k: v})
                if c < best:
                    best, e, moved = c, {**e, k: v}, True
                    break
        if not moved:
            step = {k: v / 2 for k, v in step.items()}
            if step["contrast"] < 2:
                break
    out = {k: (round(v, 2) if k == "exposure" else float(round(v))) for k, v in e.items()}
    if vibrance:                       # màu: đưa độ đậm trung bình về đích (dò nhị phân, đơn điệu)
        def colour(v):
            return _tone_stats(render({**out, "vibrance": v}))["C"]
        if abs(colour(0.0) - t["C"]) > 0.8:
            lo, hi = 0.0, 20.0
            for _ in range(8):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if colour(mid) < t["C"] else (lo, mid)
            out["vibrance"] = float(round((lo + hi) / 2))
    return out


def auto_wb(rgb, base_edit=None):
    """Auto White Balance: tìm "điểm trắng" (vùng sáng ít màu: áo trắng, vạch sân, tường...) rồi tính Temp/Tint
    đưa nó về trung tính; độ tin cậy thấp thì chỉnh ít đi."""
    from autoedit.engine.core import estimate_neutral
    small = cv2.resize(np.clip(rgb, 0, 1).astype(np.float32), None, fx=min(1.0, 600 / max(rgb.shape[:2])),
                       fy=min(1.0, 600 / max(rgb.shape[:2])), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2Lab)
    (na, nb), conf = estimate_neutral(lab)
    if conf <= 0:
        return {"temp": 0.0, "tint": 0.0}
    ref = cv2.cvtColor(np.float32([[[70.0, na, nb]]]), cv2.COLOR_Lab2RGB)[0, 0]
    t, ti = wb_from_sample(np.clip(ref, 1e-3, 1), 0.0, 0.0)
    f = 0.5 + 0.5 * conf
    return {"temp": float(np.clip(round(t * f), -80, 80)), "tint": float(np.clip(round(ti * f), -60, 60))}
