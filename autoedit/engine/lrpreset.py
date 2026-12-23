"""Đọc preset / thiết lập Lightroom (Camera Raw) và đổi sang thiết lập Develop của app.

Đọc được: .xmp (preset mới, file .xmp cạnh ảnh), .lrtemplate (preset cũ), .zip chứa các file đó, và khối XMP nằm trong
.dng / .jpg / .tif (preset cho điện thoại thường phát hành dạng .dng). Chỉ đọc chữ, không chạy gì trong file.

    scan(paths)    -> ([Found], [(tên file, lý do bỏ qua)])
    read_photo(p)  -> Found | None : thiết lập Lightroom kèm một ảnh (trong file hoặc .xmp cạnh ảnh)

App tự viết các thanh kéo nên cùng con số cho kết quả gần giống Lightroom, không giống từng điểm ảnh. Bảng màu RGB của
profile đọc được (colorlut.py); mask gradient thẳng, gradient tròn, chủ thể, nền, trời thành mask của app; phần không có
tương đương (profile của máy ảnh, mask vẽ tay, nhiệt độ Kelvin tuyệt đối...) được bỏ qua và ghi vào `notes`.
"""
from __future__ import annotations

import io
import math
import mmap
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field

import cv2
import numpy as np

from autoedit.engine import colorlut, develop as dv

CRS = "{http://ns.adobe.com/camera-raw-settings/1.0/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
TEXT_EXT = (".xmp", ".lrtemplate")
PHOTO_EXT = (".dng", ".jpg", ".jpeg", ".tif", ".tiff")
EXTS = TEXT_EXT + (".zip",) + PHOTO_EXT
MAX_TEXT = 8 << 20             # một file preset
MAX_PHOTO = 400 << 20          # một ảnh .dng trong .zip
MAX_FILES = 5000
MAX_MASKS = 32


@dataclass
class Found:
    name: str
    folder: str                # nhóm ghi trong preset ("" = không có)
    edit: dict                 # thiết lập Develop của app (đã bỏ giá trị mặc định)
    groups: list               # các mục preset có đụng tới (dv.COPY_ITEMS / GROUPS)
    notes: list = field(default_factory=list)      # phần không đổi được
    crop: list | None = None   # (x, y, w, h) chuẩn hoá, chỉ khi đọc từ ảnh
    applied: bool = False      # ảnh đã được xuất kèm chỉnh màu (đọc để làm preset, đừng áp lại lên chính nó)
    lut: colorlut.Lut | None = None      # bảng màu mà edit["profile"] trỏ tới, keep() để lưu
    uid: str = ""              # mã của profile này (file chỉ chứa profile)
    look: tuple | None = None  # (mã, tên) profile nằm ở file khác; scan() tìm và ghép
    photo: bool = False        # đọc từ file ảnh .dng

    def keep(self):
        """Lưu bảng màu trước khi dùng edit."""
        if self.lut:
            colorlut.save(self.lut)
        return self


# ------------------------------------------------------------------ đọc file -> {khoá: giá trị}
def _alt(el):
    """Chữ trong rdf:Alt (ưu tiên x-default)."""
    lis = list(el.iter(RDF + "li"))
    for li in lis:
        if li.get("{http://www.w3.org/XML/1998/namespace}lang") == "x-default" and li.text:
            return li.text.strip()
    return (lis[0].text or "").strip() if lis else (el.text or "").strip()


def _crs(el):
    """Thuộc tính và thẻ con đơn giản của một phần tử, kể cả rdf:Description bọc bên trong."""
    out = {}
    for n in [el, *el.findall(RDF + "Description")]:
        out.update({k[len(CRS):]: v for k, v in n.attrib.items() if k.startswith(CRS)})
        out.update({c.tag[len(CRS):]: (c.text or "").strip() for c in n if c.tag.startswith(CRS) and len(c) == 0})
    return out


def _corrections(el):
    """Khối mask -> [{thanh chỉnh..., "CorrectionMasks": [{hình dạng...}]}], cùng dạng với bảng trong .lrtemplate."""
    out = []
    for li in el.findall(f"{RDF}Seq/{RDF}li"):
        c = _crs(li)
        c["CorrectionMasks"] = [_crs(m) for box in li.iter(CRS + "CorrectionMasks") for m in box.iter(RDF + "li")]
        out.append(c)
    return out


def _parse_xmp(raw):
    """Khối XMP (bytes) -> dict khoá Camera Raw, None nếu không có."""
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        return None
    a = raw.find(b"<x:xmpmeta")
    b = raw.rfind(b"</x:xmpmeta>")
    try:
        root = ET.fromstring(raw[a:b + 12] if 0 <= a < b else raw.strip(b"\0 \r\n\t\xef\xbb\xbf"))
    except ET.ParseError:
        return None
    rdf = root if root.tag == RDF + "RDF" else root.find(".//" + RDF + "RDF")
    out = {}
    for d in rdf.findall(RDF + "Description") if rdf is not None else ():
        for k, v in d.attrib.items():
            if k.startswith(CRS):
                out[k[len(CRS):]] = v
        for el in d:
            if not el.tag.startswith(CRS):
                continue
            k = el.tag[len(CRS):]
            if k.startswith("ToneCurve") and el.find(RDF + "Seq") is not None:
                out[k] = [x for li in el.iter(RDF + "li") for x in (li.text or "").split(",")]
            elif k == "Look":
                look = {}
                for n in [el, *el.iter(RDF + "Description")]:
                    look.update({q[len(CRS):]: v for q, v in n.attrib.items() if q.startswith(CRS) and q[len(CRS):] not in look})
                    for c in n:
                        tag = c.tag[len(CRS):] if c.tag.startswith(CRS) else ""
                        if tag not in look and (tag in ("Name", "Amount", "UUID") or tag.startswith(("RGBTable", "Table_"))):
                            look[tag] = _alt(c)
                out[k] = look
            elif k in ("Name", "Group", "ShortName", "SortName"):
                out[k] = _alt(el) or out.get(k, "")
            elif len(el) == 0:
                out[k] = (el.text or "").strip()
            elif k in MASKS:
                out[k] = _corrections(el)
            else:
                out[k] = True                    # khối phức tạp khác (retouch...): chỉ cần biết là có
    return out or None


_LUA = re.compile(r'\s*(?:--[^\n]*\n\s*)*("(?:[^"\\]|\\.)*"|[{}=,;\[\]]|[^\s{}=,;\[\]"]+)', re.S)


def _parse_lua(text):
    """Bảng `s = { ... }` của .lrtemplate -> dict / list (chỉ đọc giá trị, không chạy mã)."""
    toks = _LUA.findall(text)
    pos = toks.index("{")

    def atom(t):
        if t[0] == '"':
            return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), t[1:-1], flags=re.S)
        if t in ("true", "false"):
            return t == "true"
        try:
            return float(t)
        except ValueError:
            return t

    def table(depth):
        nonlocal pos
        if depth > 30:
            raise ValueError("lồng quá sâu")
        pos += 1
        d, arr = {}, []
        while toks[pos] != "}":
            if toks[pos] in ",;":
                pos += 1
                continue
            key = None
            if toks[pos] == "[" and toks[pos + 2] == "]":
                key, pos = atom(toks[pos + 1]), pos + 4
            elif toks[pos + 1] == "=":
                key, pos = toks[pos], pos + 2
            if toks[pos] == "{":
                val = table(depth + 1)
            else:
                val, pos = atom(toks[pos]), pos + 1
            if key is None:
                arr.append(val)
            else:
                d[key] = val
        pos += 1
        return arr if arr and not d else d

    return table(0)


def _parse_template(raw):
    try:
        t = _parse_lua(raw.decode("utf-8-sig", "replace"))
        s = t["value"]["settings"]
    except (ValueError, KeyError, IndexError, TypeError, RecursionError):
        return None
    if not isinstance(s, dict) or not s:
        return None
    name = t.get("title") or t.get("internalName") or ""
    m = re.match(r"\$\$\$/[^=]*=(.*)", str(name))         # tên dịch theo ngôn ngữ của Lightroom
    return {**s, "Name": m[1] if m else name}


# ------------------------------------------------------------------ đổi sang thiết lập của app
def _pairs():
    """Tên thiết lập trong file Lightroom -> khoá của app."""
    p = {"Exposure2012": "exposure", "Contrast2012": "contrast", "Highlights2012": "highlights",
         "Shadows2012": "shadows", "Whites2012": "whites", "Blacks2012": "blacks", "Texture": "texture",
         "Clarity2012": "clarity", "Dehaze": "dehaze", "Vibrance": "vibrance", "Saturation": "saturation",
         "IncrementalTemperature": "temp", "IncrementalTint": "tint",
         "ParametricHighlights": "pc_highlights", "ParametricLights": "pc_lights", "ParametricDarks": "pc_darks",
         "ParametricShadows": "pc_shadows", "ParametricShadowSplit": "pc_split1", "ParametricMidtoneSplit": "pc_split2",
         "ParametricHighlightSplit": "pc_split3",
         "Sharpness": "sharp_amount", "SharpenRadius": "sharp_radius", "SharpenDetail": "sharp_detail",
         "SharpenEdgeMasking": "sharp_masking", "LuminanceSmoothing": "nr_lum",
         "LuminanceNoiseReductionDetail": "nr_lum_detail", "LuminanceNoiseReductionContrast": "nr_lum_contrast",
         "ColorNoiseReduction": "nr_color", "ColorNoiseReductionDetail": "nr_color_detail",
         "ColorNoiseReductionSmoothness": "nr_color_smooth",
         "LensManualDistortionAmount": "lens_distort", "VignetteAmount": "lens_vig", "VignetteMidpoint": "lens_vig_mid",
         "DefringePurpleAmount": "defringe_purple", "DefringeGreenAmount": "defringe_green",
         "PerspectiveVertical": "tr_vertical", "PerspectiveHorizontal": "tr_horizontal", "PerspectiveRotate": "rotate",
         "PerspectiveAspect": "tr_aspect", "PerspectiveScale": "tr_scale", "PerspectiveX": "tr_x", "PerspectiveY": "tr_y",
         "PostCropVignetteAmount": "vig_amount", "PostCropVignetteMidpoint": "vig_mid",
         "PostCropVignetteRoundness": "vig_round", "PostCropVignetteFeather": "vig_feather",
         "PostCropVignetteHighlightContrast": "vig_highlights",
         "GrainAmount": "grain_amount", "GrainSize": "grain_size", "GrainFrequency": "grain_rough",
         "GrainRoughness": "grain_rough", "ShadowTint": "cal_shadow_tint",
         "ColorGradeBlending": "cg_blend", "SplitToningBalance": "cg_balance", "ColorGradeBalance": "cg_balance"}
    for c in dv.COLORS8:
        n = c.capitalize()
        p.update({f"HueAdjustment{n}": f"hue_{c}", f"SaturationAdjustment{n}": f"sat_{c}",
                  f"LuminanceAdjustment{n}": f"lum_{c}", f"GrayMixer{n}": f"bw_{c}"})
    for c in ("Red", "Green", "Blue"):
        p.update({f"{c}Hue": f"cal_{c.lower()}_h", f"{c}Saturation": f"cal_{c.lower()}_s"})
    return p


PAIRS = _pairs()
# Color Grading: khoá của app -> các tên Lightroom có thể dùng (bản cũ gọi là Split Toning)
GRADE = {"shadow": ("Shadow", "SplitToningShadow"), "mid": ("Midtone", None), "high": ("Highlight", "SplitToningHighlight"),
         "global": ("Global", None)}
RANGE = {"exposure": (-5, 5), "sharp_amount": (0, 150), "sharp_radius": (.5, 3), "rotate": (-45, 45), "tr_scale": (50, 150),
         "defringe_purple": (0, 20), "defringe_green": (0, 20)}
CURVES = (("ToneCurvePV2012", "curve_rgb"), ("ToneCurvePV2012Red", "curve_r"), ("ToneCurvePV2012Green", "curve_g"),
          ("ToneCurvePV2012Blue", "curve_b"))
LOOKS = {"vivid": "vivid", "landscape": "landscape", "portrait": "portrait", "neutral": "neutral", "flat": "flat"}
PLAIN_LOOKS = ("color", "standard", "embedded", "default color", "adobe color", "adobe standard")
MASKS = ("MaskGroupBasedCorrections", "GradientBasedCorrections", "CircularGradientBasedCorrections", "PaintBasedCorrections")
LOCAL = {"Exposure2012": "exposure", "Contrast2012": "contrast", "Highlights2012": "highlights", "Shadows2012": "shadows",
         "Whites2012": "whites", "Blacks2012": "blacks", "Temperature": "temp", "Tint": "tint", "Saturation": "saturation",
         "Texture": "texture", "Clarity2012": "clarity", "Dehaze": "dehaze", "Sharpness": "sharpness", "LuminanceNoise": "noise"}
AI_MASKS = {("0", "22"): "background", ("1", ""): "subject", ("2", ""): "sky"}      # (MaskSubType, MaskSubCategoryID)


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _yes(v):
    return v is True or str(v).strip().lower() in ("true", "1", "1.0")


def lab_hue(h):
    """Hue của vòng màu (0 đỏ, 60 vàng, 240 xanh dương) -> góc a/b của Lab mà Color Grading của app dùng."""
    rgb = cv2.cvtColor(np.array([[[h % 360, .5, .75]]], np.float32), cv2.COLOR_HSV2RGB)
    _l, a, b = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab)[0, 0]
    return round(math.degrees(math.atan2(b, a)) % 360, 1)


def _curve(v):
    """[x, y, x, y...] (chữ hoặc số) -> [[x, y]...] hoặc None."""
    n = [_num(x) for x in v] if isinstance(v, list) else []
    if len(n) < 4 or len(n) % 2 or None in n:
        return None
    return [[min(255., max(0., n[i])), min(255., max(0., n[i + 1]))] for i in range(0, min(len(n), 64), 2)]


def _shape(m):
    """Một hình của mask Lightroom -> thành phần mask của app, None nếu không có loại tương đương."""
    kind = str(m.get("What", ""))
    n = {k: _num(m.get(k)) for k in ("ZeroX", "ZeroY", "FullX", "FullY", "Top", "Left", "Bottom", "Right", "Angle", "Feather")}
    if kind == "Mask/Gradient":
        if None in (n["ZeroX"], n["ZeroY"], n["FullX"], n["FullY"]):
            return None
        return {"type": "linear", "x0": round(n["FullX"], 4), "y0": round(n["FullY"], 4), "x1": round(n["ZeroX"], 4), "y1": round(n["ZeroY"], 4)}
    if kind == "Mask/CircularGradient":
        t, l, b, r = n["Top"], n["Left"], n["Bottom"], n["Right"]
        if None in (t, l, b, r) or b <= t or r <= l:
            return None
        out = {"type": "radial", "cx": round((l + r) / 2, 4), "cy": round((t + b) / 2, 4), "rx": round((r - l) / 2, 4), "ry": round((b - t) / 2, 4),
               "angle": round(n["Angle"] or 0, 1), "feather": 50.0 if n["Feather"] is None else min(100., max(0., n["Feather"]))}
        return out if _yes(m.get("Flipped")) else {**out, "invert": True}       # Flipped: tác dụng bên trong hình
    if kind == "Mask/Image":
        sub, cat = str(m.get("MaskSubType", "")), str(m.get("MaskSubCategoryID", ""))
        ai = AI_MASKS.get((sub, cat if sub == "0" else ""))
        return {"type": ai} if ai else None
    return None


def _masks(c):
    """Các mask trong khối thiết lập -> (danh sách mask của app, số mask không đổi được)."""
    out, lost = [], 0
    for block in (c.get(k) for k in MASKS):
        for g in block if isinstance(block, list) else ():
            if not isinstance(g, dict) or str(g.get("CorrectionActive", "true")).lower() == "false":
                continue                                            # mask đang tắt trong Lightroom: không có tác dụng
            adj = {}
            for k, key in LOCAL.items():
                v = _num(g.get("Local" + k))
                if v:
                    top = 4 if key == "exposure" else 100           # file ghi -1..1
                    adj[key] = round(min(top, max(0 if key == "noise" else -top, v * top)), 2)
            if not any(adj.values()):
                continue
            parts, shapes = [], g.get("CorrectionMasks")
            for m in shapes if isinstance(shapes, list) else ():
                p = _shape(m) if isinstance(m, dict) else None
                if p is None:
                    continue
                if _yes(m.get("MaskInverted")):
                    p["invert"] = not p.get("invert", False)
                p["mode"] = "intersect" if _num(m.get("MaskBlendMode")) == 1 and parts else "add"
                parts.append({k: v for k, v in p.items() if v is not False})
            if not parts or len(parts) < len(shapes):               # thiếu một hình là vùng chọn sai hẳn: bỏ cả mask
                lost += 1
                continue
            amt = _num(g.get("CorrectionAmount"))
            out.append({"name": str(g.get("CorrectionName") or f"Mask {len(out) + 1}")[:40], "on": True, "invert": False,
                        "amount": 100.0 if amt is None else round(min(1., max(0., amt)) * 100, 1), "parts": parts, "adj": adj})
    return out[:MAX_MASKS], lost


def _items_of(keys):
    """Các mục Copy Settings chứa những khoá này."""
    out = []
    for col in dv.COPY_LAYOUT:
        for pid, _l, ch in col:
            for g in ([c for c, _ in ch] or [pid]):
                if g != "crop" and keys & set(dv.item_keys(g)):
                    out.append(g)
    return out


def _old_process(c, vals, notes):
    """Preset trước Lightroom 4 (Process 2003 / 2010): thanh kéo khác tên, khác gốc."""
    v = {k: _num(c.get(k)) for k in ("Exposure", "Contrast", "Brightness", "HighlightRecovery", "FillLight", "Shadows",
                                     "Clarity")}
    if all(x is None for x in v.values()):
        return
    raw = (v["Brightness"] or 0) >= 25                 # gốc của ảnh RAW: Brightness 50, Contrast 25, Blacks 5
    if v["Exposure"] is not None or v["Brightness"] is not None:
        vals["exposure"] = (v["Exposure"] or 0) + ((v["Brightness"] or 0) - (50 if raw else 0)) / 100
    for old, new, base, k in (("Contrast", "contrast", 25 if raw else 0, 1), ("HighlightRecovery", "highlights", 0, -1),
                              ("FillLight", "shadows", 0, 1), ("Shadows", "blacks", 5 if raw else 0, -1),
                              ("Clarity", "clarity", 0, 1)):
        if v[old] is not None:
            vals[new] = (v[old] - base) * k
    notes.append("preset đời cũ (trước Lightroom 4), đổi gần đúng")


def _lut(c, name):
    """Bảng màu RGB nằm ngay trong khối thiết lập."""
    text = c.get("Table_" + str(c.get("RGBTable", "")))
    return colorlut.decode(text, name) if isinstance(text, str) else None


def convert(c):
    """Khoá Camera Raw -> (thiết lập của app, các mục có đụng tới, ghi chú phần bỏ qua, bảng màu | None)."""
    vals, notes = {}, []
    if not any(k.endswith("2012") and not k.startswith("ToneCurve") for k in c):
        _old_process(c, vals, notes)
    for k, key in PAIRS.items():
        n = _num(c.get(k))
        if n is None:
            continue
        d = dv.DEFAULTS[key]
        lo, hi = RANGE.get(key, (0 if key in _POSITIVE else -100, 100))
        vals[key] = float(min(hi, max(lo, n))) if isinstance(d, float) else d
    for key, (new, old) in GRADE.items():
        for part, tail, otail in (("h", "Hue", "Hue"), ("s", "Sat", "Saturation"), ("l", "Lum", None)):
            n = _num(c.get(f"ColorGrade{new}{tail}"))
            if n is None and old and otail:
                n = _num(c.get(old + otail))
            if n is not None:
                vals[f"cg_{key}_{part}"] = (lab_hue(n) if part == "h" else
                                            float(min(100, max(-100 if part == "l" else 0, n))))
        if not vals.get(f"cg_{key}_s"):
            vals.pop(f"cg_{key}_h", None)              # chưa có màu: hue không có ý nghĩa
    if vals.get("rotate"):
        vals["rotate"] = round(vals["rotate"], 2)
    for k, key in CURVES:
        p = _curve(c.get(k, c.get("ToneCurve") if key == "curve_rgb" else None))
        if p:
            vals[key] = None if dv._is_identity_curve(p) else p
    if "AutoLateralCA" in c:
        vals["lens_ca"] = _yes(c["AutoLateralCA"])
    if "PostCropVignetteStyle" in c:
        vals["vig_style"] = {2: "color", 3: "paint"}.get(int(_num(c["PostCropVignetteStyle"]) or 1), "highlight")

    look = c.get("Look") if isinstance(c.get("Look"), dict) else {}
    lname = str(look.get("Name") or c.get("CameraProfile") or "")
    base = re.sub(r"^(adobe|camera)\s+", "", lname.strip().lower())
    mono = _yes(c.get("ConvertToGrayscale")) or str(c.get("Treatment", "")).lower().startswith("mono") or base == "monochrome"
    if mono or "Treatment" in c or "ConvertToGrayscale" in c:
        vals["bw"] = mono
    lut = _lut(look, lname) or _lut(c, str(c.get("Name") or "LUT"))
    if base in LOOKS or lut:
        vals["profile"] = colorlut.key(lut) if lut else LOOKS[base]
        a = _num(look.get("Amount"))
        vals["profile_amount"] = 100.0 if a is None else float(min(200, max(0, a * 100)))
    elif look.get("Name") and base not in PLAIN_LOOKS and base != "monochrome":
        notes.append(MISSING.format(lname))
    if "LookTable" in c or "RGBTable" in c and not lut:
        notes.append("bảng màu trong profile")

    if _num(c.get("Temperature")) is not None and "temp" not in vals:
        notes.append("nhiệt độ màu Kelvin (chỉ dùng cho RAW)")
    masks, lost = _masks(c)
    if masks:
        vals["masks"] = masks
    if lost or any(c.get(k) is True for k in MASKS):
        notes.append("mask vẽ tay / mask AI không có loại tương đương")
    if c.get("PointColors") is True:
        notes.append("Point Color")
    if _yes(c.get("AutoTone")) or _yes(c.get("AutoExposure")):
        notes.append("Auto Tone (bấm Auto trong app)")
    if (_num(c.get("PerspectiveUpright")) or 0) > 0:
        notes.append("Upright (chọn lại ở panel Transform)")
    keys = set(vals)
    if not keys & {"rotate", "tr_vertical", "tr_horizontal", "tr_aspect", "tr_x", "tr_y"} or not any(
            vals.get(k) for k in ("rotate", "tr_vertical", "tr_horizontal", "tr_aspect", "tr_x", "tr_y")):
        keys = {k for k in keys if not k.startswith("tr_") and k != "rotate"}     # toàn số 0: đừng đụng tới góc xoay của ảnh
    edit = dv.clean({k: vals[k] for k in keys})
    return edit, _items_of(keys), notes, lut


MISSING = "profile “{}” (không kèm bảng màu trong file)"
_POSITIVE = {k for k in dv.DEFAULTS if k.startswith(("sharp_", "nr_", "grain_", "pc_split", "defringe_"))
             } | {"vig_mid", "vig_feather", "vig_highlights", "lens_vig_mid", "cg_blend"}


# ------------------------------------------------------------------ tìm preset trong file
def _found(c, name, folder=""):
    if not c:
        return None
    edit, groups, notes, lut = convert(c)
    if not groups:
        return None
    look = c.get("Look") if isinstance(c.get("Look"), dict) and not lut else {}
    crop = None
    if _yes(c.get("HasCrop")):
        t, l, b, r = (_num(c.get("Crop" + k)) for k in ("Top", "Left", "Bottom", "Right"))
        if None not in (t, l, b, r) and 0 <= l < r <= 1.0001 and 0 <= t < b <= 1.0001:
            if abs(_num(c.get("CropAngle")) or 0) < .01:
                crop = [l, t, min(1 - l, r - l), min(1 - t, b - t)]
            else:
                notes.append("crop có xoay nghiêng")
    return Found(str(c.get("Name") or "").strip() or name, str(c.get("Group") or "").strip() or folder, edit, groups,
                 notes, crop, _yes(c.get("AlreadyApplied")), lut,
                 str(c.get("UUID") or "") if lut and c.get("PresetType") == "Look" else "",
                 (look["UUID"], str(look.get("Name") or ""), _num(look.get("Amount"))) if look.get("UUID") else None)


def _embedded(buf):
    """Khối XMP có thiết lập Camera Raw trong một file ảnh (bytes / mmap)."""
    i = 0
    while (a := buf.find(b"<x:xmpmeta", i)) >= 0:
        b = buf.find(b"</x:xmpmeta>", a)
        if b < 0:
            return None
        if b - a < MAX_TEXT:
            raw = bytes(buf[a:b + 12])
            if b"camera-raw-settings" in raw and (c := _parse_xmp(raw)):
                return c
        i = b + 12
    return None


def _from_text(ext, raw):
    return _parse_template(raw) if ext == ".lrtemplate" else _parse_xmp(raw)


def _read_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        if os.path.getsize(path) > MAX_TEXT:
            return None
        with open(path, "rb") as f:
            return _from_text(ext, f.read())
    with open(path, "rb") as f:
        if not os.path.getsize(path):
            return None
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            return _embedded(m)


def _scan_zip(src, label, out, bad, depth=0):
    """Tìm preset trong file zip, kể cả zip lồng nhau (có giới hạn độ sâu và số file)."""
    with zipfile.ZipFile(src) as z:
        for inf in z.infolist()[:MAX_FILES]:
            full = inf.filename.replace("\\", "/")         # vài bộ nén trên Windows ghi dấu gạch ngược
            base = os.path.basename(full)
            stem, ext = os.path.splitext(base)
            ext = ext.lower()
            if inf.is_dir() or base.startswith("._") or "__MACOSX" in full or len(out) >= MAX_FILES:
                continue
            if ext not in TEXT_EXT + (".dng", ".zip"):
                continue
            if inf.file_size > (MAX_TEXT if ext in TEXT_EXT else MAX_PHOTO):
                bad.append((base, "file quá lớn"))
                continue
            try:
                raw = z.read(inf)
                if ext == ".zip":
                    if depth < 2:
                        _scan_zip(io.BytesIO(raw), stem, out, bad, depth + 1)
                    continue
                parent = os.path.basename(os.path.dirname(full)) or label
                f = _found(_embedded(raw) if ext == ".dng" else _from_text(ext, raw), stem, parent)
            except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, NotImplementedError) as e:
                bad.append((base, "zip có mật khẩu" if "password" in str(e) else "không đọc được"))
                continue
            if f:
                f.photo = ext == ".dng"
                out.append(f)
            else:
                bad.append((base, NOTHING))


def _link(out):
    """Ghép preset với profile nằm ở file khác, rồi bỏ file profile đã ghép và các bản trùng."""
    looks, used = {f.uid: f for f in out if f.uid}, set()
    for f in out:
        if f.look and (p := looks.get(f.look[0])):
            uid, name, amt = f.look
            used.add(uid)
            f.lut, f.groups = p.lut, f.groups + [g for g in p.groups if g not in f.groups]
            f.edit = {**p.edit, **f.edit, "profile": p.edit["profile"]}
            if amt is not None and amt != 1:
                f.edit["profile_amount"] = float(min(200, max(0, amt * 100)))
            f.notes = [n for n in f.notes if n != MISSING.format(name)]
    named, seen, res = {f.name for f in out if not f.photo}, set(), []
    for f in out:
        k = (f.name, f.folder, repr(sorted(f.edit.items())))
        if f.uid in used or f.photo and f.name in named or k in seen:      # .dng cho điện thoại lặp lại bản .xmp
            continue
        seen.add(k)
        res.append(f)
    return res


NOTHING = "không có thiết lập màu đọc được"


def scan(paths):
    """Đọc mọi preset trong các file / thư mục."""
    files, out, bad = [], [], []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs.sort()
                files += [os.path.join(root, n) for n in sorted(names)
                          if n.lower().endswith(TEXT_EXT + (".dng", ".zip")) and not n.startswith("._")]
        else:
            files.append(p)
    for p in files[:MAX_FILES]:
        base = os.path.basename(p)
        stem, ext = os.path.splitext(base)
        try:
            if ext.lower() == ".zip":
                n = len(out) + len(bad)
                _scan_zip(p, stem, out, bad)
                if len(out) + len(bad) == n:
                    bad.append((base, "không có preset Lightroom bên trong"))
                continue
            if ext.lower() not in EXTS:
                bad.append((base, "không phải file preset Lightroom"))
                continue
            f = _found(_read_file(p), stem)
        except (OSError, ValueError, zipfile.BadZipFile):
            bad.append((base, "không đọc được"))
            continue
        if f:
            f.photo = ext.lower() == ".dng"
            out.append(f)
        else:
            bad.append((base, NOTHING))
    return _link(out), bad


def read_photo(path):
    """Thiết lập Lightroom của một ảnh: file .xmp cùng tên cạnh ảnh, không có thì khối XMP trong ảnh."""
    stem = os.path.splitext(path)[0]
    for p in (stem + ".xmp", stem + ".XMP", path):
        if os.path.isfile(p):
            try:
                f = _found(_read_file(p), os.path.basename(stem))
            except (OSError, ValueError):
                f = None
            if f:
                return f
    return None
