"""Đọc / ghi file Photoshop (.psd, .psb) — tự viết, chỉ cần numpy + zlib.

Đọc được: kích thước, chế độ màu (RGB, Grayscale, CMYK, Bitmap/Indexed cơ bản), độ sâu 8/16/32-bit,
ảnh gộp (merged), cây layer (group lồng nhau), tên unicode, ẩn/hiện, opacity, fill, blend mode, clipping
mask, layer mask (pixel), vector mask (đường bezier), layer chữ (nội dung, font, cỡ, màu, căn lề, ma trận),
layer màu đặc (Solid Color fill), smart object (lấy pixel đã dựng), hiệu ứng (Drop Shadow, Stroke, Outer
Glow, Inner Shadow, Inner Glow, Color / Gradient Overlay, Bevel & Emboss, Satin — tham số), lớp chỉnh màu (adjustment,
xem psd_adjust.py), nén RAW / RLE / ZIP / ZIP+dự đoán.

Ghi được: PSD 8-bit RGB nhiều layer (pixel + mask + group + blend/opacity/clipping) kèm ảnh gộp, mở lại
được trong Photoshop / GIMP / Photopea.

Kết quả đọc là các dict/list thuần + mảng numpy (RGBA uint8, mask uint8) để module compose dựng lại.
"""
from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path

import numpy as np

from autoedit.design import psd_adjust

BLEND_KEYS = {
    b"pass": "pass", b"norm": "normal", b"diss": "dissolve", b"dark": "darken", b"mul ": "multiply",
    b"idiv": "color_burn", b"lbrn": "linear_burn", b"dkCl": "darker_color", b"lite": "lighten",
    b"scrn": "screen", b"div ": "color_dodge", b"lddg": "linear_dodge", b"lgCl": "lighter_color",
    b"over": "overlay", b"sLit": "soft_light", b"hLit": "hard_light", b"vLit": "vivid_light",
    b"lLit": "linear_light", b"pLit": "pin_light", b"hMix": "hard_mix", b"diff": "difference",
    b"smud": "exclusion", b"fsub": "subtract", b"fdiv": "divide", b"hue ": "hue", b"sat ": "saturation",
    b"colr": "color", b"lum ": "luminosity",
}
BLEND_CODES = {v: k for k, v in BLEND_KEYS.items()}
# tên blend trong descriptor hiệu ứng (enum 'BlnM')
DESC_BLEND = {
    "Nrml": "normal", "Dslv": "dissolve", "Drkn": "darken", "Mltp": "multiply", "CBrn": "color_burn",
    "linearBurn": "linear_burn", "darkerColor": "darker_color", "Lghn": "lighten", "Scrn": "screen",
    "CDdg": "color_dodge", "linearDodge": "linear_dodge", "lighterColor": "lighter_color", "Ovrl": "overlay",
    "SftL": "soft_light", "HrdL": "hard_light", "vividLight": "vivid_light", "linearLight": "linear_light",
    "pinLight": "pin_light", "hardMix": "hard_mix", "Dfrn": "difference", "Xclu": "exclusion",
    "blendSubtraction": "subtract", "blendDivide": "divide", "H   ": "hue", "Strt": "saturation",
    "Clr ": "color", "Lmns": "luminosity",
}
_BIG_KEYS = {b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph", b"FMsk", b"lnk2",
             b"FEid", b"FXid", b"PxSD", b"lnkE", b"lnk3", b"extn", b"cinf", b"pths", b"artb"}
MODES = {0: "bitmap", 1: "gray", 2: "indexed", 3: "rgb", 4: "cmyk", 7: "multichannel", 8: "duotone", 9: "lab"}


class PSDError(Exception):
    pass


# ====================================================================== đọc nhị phân
class _R:
    def __init__(self, data, pos=0, end=None):
        self.d = data
        self.p = pos
        self.end = len(data) if end is None else end

    def read(self, n):
        if self.p + n > self.end:
            raise PSDError("file PSD bị cắt cụt / hỏng")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def fmt(self, f):
        n = struct.calcsize(">" + f)
        return struct.unpack(">" + f, self.read(n))

    def u8(self):
        return self.read(1)[0]

    def u16(self):
        return self.fmt("H")[0]

    def i16(self):
        return self.fmt("h")[0]

    def u32(self):
        return self.fmt("I")[0]

    def i32(self):
        return self.fmt("i")[0]

    def u64(self):
        return self.fmt("Q")[0]

    def f64(self):
        return self.fmt("d")[0]

    def skip(self, n):
        self.p += n

    def left(self):
        return self.end - self.p

    def sub(self, n):
        r = _R(self.d, self.p, self.p + n)
        self.p += n
        return r

    def pascal(self, pad=2):
        n = self.u8()
        s = self.read(n)
        tot = n + 1
        if tot % pad:
            self.skip(pad - tot % pad)
        return s.decode("mac_roman", "replace")

    def ustr(self):
        n = self.u32()
        return self.read(n * 2).decode("utf-16-be", "replace").rstrip("\x00")


# ====================================================================== giải nén kênh
def _unpackbits(src, n_out):
    """PackBits (RLE của Photoshop)."""
    out = bytearray()
    i, L = 0, len(src)
    while i < L and len(out) < n_out:
        h = src[i]
        i += 1
        if h < 128:
            out += src[i:i + h + 1]
            i += h + 1
        elif h > 128:
            if i < L:
                out += bytes([src[i]]) * (257 - h)
            i += 1
    if len(out) < n_out:
        out += bytes(n_out - len(out))
    return bytes(out[:n_out])


def _decode(comp, data, w, h, depth, counts=None):
    """-> mảng (h, w) theo độ sâu (uint8 / uint16 / float32)."""
    bpr = (w * depth + 7) // 8
    if comp == 0:
        raw = data[:bpr * h]
    elif comp == 1:
        if counts is None:
            raise PSDError("RLE thiếu bảng độ dài dòng")
        parts, p = [], 0
        for c in counts:
            parts.append(_unpackbits(data[p:p + c], bpr))
            p += c
        raw = b"".join(parts)
    elif comp in (2, 3):
        try:
            raw = zlib.decompress(data)
        except zlib.error:
            raw = zlib.decompressobj().decompress(data)
        if comp == 3:
            if depth == 8:
                a = np.frombuffer(raw, np.uint8, w * h).reshape(h, w)
                return np.cumsum(a, axis=1, dtype=np.uint8)
            if depth == 16:
                a = np.frombuffer(raw, ">u2", w * h).reshape(h, w).astype(np.uint16)
                return np.cumsum(a, axis=1, dtype=np.uint16)
            if depth == 32:
                a = np.frombuffer(raw, np.uint8, 4 * w * h).reshape(h, 4 * w)
                a = np.cumsum(a, axis=1, dtype=np.uint8).reshape(h, 4, w).transpose(0, 2, 1)
                return np.frombuffer(a.tobytes(), ">f4").reshape(h, w).astype(np.float32)
    else:
        raise PSDError(f"kiểu nén {comp} không hỗ trợ")
    raw = raw.ljust(bpr * h, b"\x00")
    if depth == 8:
        return np.frombuffer(raw, np.uint8, w * h).reshape(h, w)
    if depth == 16:
        return np.frombuffer(raw, ">u2", w * h).reshape(h, w).astype(np.uint16)
    if depth == 32:
        return np.frombuffer(raw, ">f4", w * h).reshape(h, w).astype(np.float32)
    if depth == 1:
        bits = np.unpackbits(np.frombuffer(raw, np.uint8, bpr * h).reshape(h, bpr), axis=1)[:, :w]
        return ((1 - bits) * 255).astype(np.uint8)        # bitmap: 1 = đen
    raise PSDError(f"độ sâu {depth}-bit không hỗ trợ")


def _to8(a, depth):
    if depth == 8 or depth == 1:
        return a
    if depth == 16:
        return (a >> 8).astype(np.uint8)
    # 32-bit float tuyến tính -> sRGB gần đúng
    a = np.clip(a, 0, 1)
    return (np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)


# ====================================================================== descriptor (Action descriptor)
def _key(r):
    n = r.u32()
    return r.read(n if n else 4).decode("latin-1")


def _desc_body(r):
    r.ustr()                       # tên lớp hiển thị
    cls = _key(r)
    out = {"_class": cls}
    for _ in range(r.u32()):
        k = _key(r)
        out[k] = _desc_item(r, r.read(4))
    return out


def _desc_item(r, t):
    """Đọc một giá trị trong Descriptor của Photoshop theo mã kiểu 4 ký tự."""
    if t in (b"Objc", b"GlbO"):
        return _desc_body(r)
    if t == b"VlLs":
        return [_desc_item(r, r.read(4)) for _ in range(r.u32())]
    if t == b"doub":
        return r.f64()
    if t == b"UntF":
        unit = r.read(4).decode("latin-1")
        return {"_unit": unit, "value": r.f64()}
    if t == b"UnFl":
        unit = r.read(4).decode("latin-1")
        n = r.u32()
        return {"_unit": unit, "values": [r.f64() for _ in range(n)]}
    if t == b"TEXT":
        return r.ustr()
    if t == b"enum":
        _key(r)
        return _key(r)
    if t == b"long":
        return r.i32()
    if t == b"comp":
        return r.fmt("q")[0]
    if t == b"bool":
        return bool(r.u8())
    if t in (b"type", b"GlbC"):
        r.ustr()
        return _key(r)
    if t in (b"alis", b"tdta", b"Pth "):
        return bytes(r.read(r.u32()))
    if t == b"ObAr":
        r.u32()
        r.ustr()
        cls = _key(r)
        out = {"_class": cls}
        for _ in range(r.u32()):
            k = _key(r)
            out[k] = _desc_item(r, r.read(4))
        return out
    if t == b"obj ":
        items = []
        for _ in range(r.u32()):
            kt = r.read(4)
            if kt == b"prop":
                r.ustr()
                _key(r)
                items.append(_key(r))
            elif kt == b"Clss":
                r.ustr()
                items.append(_key(r))
            elif kt == b"Enmr":
                r.ustr()
                _key(r)
                _key(r)
                items.append(_key(r))
            elif kt == b"rele":
                r.ustr()
                _key(r)
                items.append(r.u32())
            elif kt in (b"Idnt", b"indx"):
                items.append(r.u32())
            elif kt == b"name":
                r.ustr()
                _key(r)
                items.append(r.ustr())
            else:
                raise PSDError("reference lạ")
        return items
    raise PSDError(f"kiểu descriptor lạ {t!r}")


def read_descriptor(data, versioned=True):
    r = _R(data)
    if versioned:
        r.u32()
    return _desc_body(r)


def _num(v, default=0.0):
    if isinstance(v, dict):
        return float(v.get("value", default))
    if isinstance(v, (int, float)):
        return float(v)
    return default


def _color(d, default=(0, 0, 0)):
    """Descriptor màu -> (r, g, b) 0..255."""
    if not isinstance(d, dict):
        return default
    if "Rd  " in d:
        return (int(round(_num(d["Rd  "]))), int(round(_num(d.get("Grn ")))), int(round(_num(d.get("Bl  ")))))
    if "redFloat" in d:
        return tuple(int(round(_num(d.get(k)) * 255)) for k in ("redFloat", "greenFloat", "blueFloat"))
    if "Gry " in d:
        g = int(round(255 - _num(d["Gry "]) * 2.55))
        return (g, g, g)
    if "Cyn " in d:
        c, m, y, k = (_num(d.get(x)) / 100 for x in ("Cyn ", "Mgnt", "Ylw ", "Blck"))
        return tuple(int(round(255 * (1 - v) * (1 - k))) for v in (c, m, y))
    if "H   " in d:
        import colorsys
        h = _num(d["H   "]) / 360.0
        rgb = colorsys.hsv_to_rgb(h, _num(d.get("Strt")) / 100, _num(d.get("Brgh")) / 100)
        return tuple(int(round(v * 255)) for v in rgb)
    return default


# ====================================================================== EngineData của layer chữ
def parse_engine_data(data):
    """EngineData (dạng PostScript) -> dict/list Python."""
    i, n = 0, len(data)
    ws = b" \t\r\n\x00"

    def skip():
        nonlocal i
        while i < n and data[i] in ws:
            i += 1

    def value():
        nonlocal i
        skip()
        if data.startswith(b"<<", i):
            i += 2
            d = {}
            while True:
                skip()
                if data.startswith(b">>", i) or i >= n:
                    i += 2
                    return d
                if data[i:i + 1] != b"/":
                    i += 1
                    continue
                j = i + 1
                while j < n and data[j] not in ws and data[j:j + 1] not in (b"/", b"<", b"[", b"(", b">", b"]"):
                    j += 1
                k = data[i + 1:j].decode("latin-1")
                i = j
                d[k] = value()
        if data[i:i + 1] == b"[":
            i += 1
            arr = []
            while True:
                skip()
                if i >= n or data[i:i + 1] == b"]":
                    i += 1
                    return arr
                arr.append(value())
        if data[i:i + 1] == b"(":
            i += 1
            buf = bytearray()
            while i < n and data[i:i + 1] != b")":
                c = data[i]
                if c == 0x5C and i + 1 < n:          # backslash
                    i += 1
                    c = data[i]
                    c = {ord("n"): 10, ord("r"): 13, ord("t"): 9}.get(c, c)
                buf.append(c)
                i += 1
            i += 1
            b = bytes(buf)
            if b.startswith(b"\xfe\xff"):
                return b[2:].decode("utf-16-be", "replace")
            return b.decode("latin-1")
        if data[i:i + 1] == b"/":
            j = i + 1
            while j < n and data[j] not in ws and data[j:j + 1] not in (b"/", b"]", b">"):
                j += 1
            s = data[i + 1:j].decode("latin-1")
            i = j
            return s
        j = i
        while j < n and data[j] not in ws and data[j:j + 1] not in (b"]", b">", b"/", b"["):
            j += 1
        tok = data[i:j].decode("latin-1")
        i = max(j, i + 1)
        if tok == "true":
            return True
        if tok == "false":
            return False
        try:
            return float(tok) if "." in tok else int(tok)
        except ValueError:
            return tok

    try:
        return value()
    except (IndexError, RecursionError):
        return {}


def _text_info(data):
    """Khối TySh -> dict thông tin chữ (nội dung, font, cỡ, màu, căn lề, ma trận)."""
    r = _R(data)
    r.u16()
    xx, xy, yx, yy, tx, ty = r.fmt("6d")
    r.u16()
    desc = read_descriptor(bytes(r.read(r.left())), True) if r.left() > 4 else {}
    text = desc.get("Txt ", "").replace("\r", "\n")
    info = {"text": text, "matrix": [xx, xy, yx, yy, tx, ty], "font": "", "size": 24.0, "color": (0, 0, 0),
            "align": "left", "bold": False, "italic": False, "tracking": 0, "leading": None}
    eng = desc.get("EngineData")
    if isinstance(eng, (bytes, bytearray)):
        ed = parse_engine_data(bytes(eng))
        try:
            fonts = [f.get("Name", "") for f in ed["ResourceDict"]["FontSet"]]
        except (KeyError, TypeError):
            fonts = []
        try:
            ss = ed["EngineDict"]["StyleRun"]["RunArray"][0]["StyleSheet"]["StyleSheetData"]
            info["size"] = float(ss.get("FontSize", 24.0))
            fi = ss.get("Font", 0)
            if fonts and isinstance(fi, int) and fi < len(fonts):
                info["font"] = fonts[fi]
            fc = ss.get("FillColor", {}).get("Values")
            if fc and len(fc) >= 4:
                info["color"] = tuple(int(round(v * 255)) for v in fc[1:4])
            info["bold"] = bool(ss.get("FauxBold", False))
            info["italic"] = bool(ss.get("FauxItalic", False))
            info["tracking"] = ss.get("Tracking", 0)
            if not ss.get("AutoLeading", True):
                info["leading"] = ss.get("Leading")
        except (KeyError, TypeError, IndexError):
            pass
        try:
            ps = ed["EngineDict"]["ParagraphRun"]["RunArray"][0]["ParagraphSheet"]["Properties"]
            info["align"] = {0: "left", 1: "right", 2: "center"}.get(ps.get("Justification", 0), "left")
        except (KeyError, TypeError, IndexError):
            pass
        if not info["font"] and fonts:
            info["font"] = fonts[0]
    f = info["font"].lower()
    info["bold"] = info["bold"] or "bold" in f or "black" in f or "heavy" in f
    info["italic"] = info["italic"] or "italic" in f or "oblique" in f
    info["scale"] = float(np.hypot(yx, yy)) or 1.0
    return info


# ====================================================================== hiệu ứng layer (lfx2)
def _fx_one(name, d):
    if not isinstance(d, dict):
        return None
    e = {"type": name, "enabled": bool(d.get("enab", True)), "blend": DESC_BLEND.get(d.get("Md  "), "normal"),
         "opacity": _num(d.get("Opct"), 100) / 100.0, "color": _color(d.get("Clr "))}
    if name in ("drop_shadow", "inner_shadow"):
        e.update(angle=_num(d.get("lagl"), 120), distance=_num(d.get("Dstn"), 5), spread=_num(d.get("Ckmt"), 0),
                 size=_num(d.get("blur"), 5), use_global=bool(d.get("uglg", True)))
    elif name in ("outer_glow", "inner_glow"):
        e.update(spread=_num(d.get("Ckmt"), 0), size=_num(d.get("blur"), 5))
    elif name == "stroke":
        e.update(size=_num(d.get("Sz  "), 3), position={"OutF": "outside", "InsF": "inside", "CtrF": "center"}.get(
            d.get("Styl"), "outside"))
        if d.get("PntT") == "GrFl" and isinstance(d.get("Grad"), dict):
            e["gradient"] = _gradient(d)
    elif name == "gradient_overlay":
        e.update(_gradient(d))
    elif name == "satin":
        e.update(angle=_num(d.get("lagl"), 19), distance=_num(d.get("Dstn"), 11), size=_num(d.get("blur"), 14),
                 invert=bool(d.get("Invr", True)))
    elif name == "bevel":
        e = {"type": name, "enabled": e["enabled"], "style": {"OtrB": "outer", "Embs": "emboss", "PlEb": "pillow"}.get(
            d.get("bvlS"), "inner"), "depth": _num(d.get("srgR"), 100), "size": _num(d.get("blur"), 5),
             "soften": _num(d.get("Sftn"), 0), "angle": _num(d.get("lagl"), 120), "altitude": _num(d.get("Lald"), 30),
             "up": d.get("bvlD") != "Out ", "opacity": 1.0, "blend": "normal",
             "hi_blend": DESC_BLEND.get(d.get("hglM"), "screen"), "hi_color": _color(d.get("hglC"), (255, 255, 255)),
             "hi_opacity": _num(d.get("hglO"), 75) / 100.0, "sh_blend": DESC_BLEND.get(d.get("sdwM"), "multiply"),
             "sh_color": _color(d.get("sdwC")), "sh_opacity": _num(d.get("sdwO"), 75) / 100.0}
    return e


def _gradient(d):
    g = d.get("Grad") or {}
    stops = [(_num(c.get("Lctn"), 0) / 4096.0, _color(c.get("Clr "))) for c in g.get("Clrs") or [] if isinstance(c, dict)]
    alphas = [(_num(t.get("Lctn"), 0) / 4096.0, _num(t.get("Opct"), 100) / 100.0)
              for t in g.get("Trns") or [] if isinstance(t, dict)]
    return {"stops": stops or [(0, (0, 0, 0)), (1, (255, 255, 255))], "alphas": alphas or [(0, 1.0), (1, 1.0)],
            "angle": _num(d.get("Angl"), 90), "style": d.get("Type", "Lnr "), "reverse": bool(d.get("Rvrs", False)),
            "scale": _num(d.get("Scl "), 100) / 100.0}


_FX_KEYS = {"DrSh": "drop_shadow", "IrSh": "inner_shadow", "OrGl": "outer_glow", "IrGl": "inner_glow",
            "FrFX": "stroke", "SoFi": "color_overlay", "GrFl": "gradient_overlay", "ebbl": "bevel", "ChFX": "satin",
            "dropShadowMulti": "drop_shadow", "innerShadowMulti": "inner_shadow", "frameFXMulti": "stroke",
            "solidFillMulti": "color_overlay", "gradientFillMulti": "gradient_overlay"}


def _effects(data):
    try:
        r = _R(data)
        r.u32()                      # object effects version
        d = read_descriptor(bytes(r.read(r.left())), True)
    except Exception:  # noqa: BLE001
        return []
    if not d.get("masterFXSwitch", True):
        return []
    scl = _num(d.get("Scl "), 100.0) / 100.0          # "Scale Effects" của layer style
    out = []
    for k, name in _FX_KEYS.items():
        v = d.get(k)
        if v is None:
            continue
        for item in (v if isinstance(v, list) else [v]):
            e = _fx_one(name, item)
            if e and e["enabled"] and item.get("present", True):
                for k in ("size", "distance"):
                    if k in e:
                        e[k] *= scl
                out.append(e)
    return out


# ====================================================================== vector mask
def _vector_paths(data, W, H):
    """vmsk/vsms -> (danh sách subpath [(anchor, ctrl_in, ctrl_out) toạ độ px], invert, disabled)."""
    r = _R(data)
    r.u32()
    flags = r.u32()
    paths, cur = [], None
    while r.left() >= 26:
        sel = r.u16()
        if sel in (0, 3):
            r.skip(24)
            cur = {"closed": sel == 0, "knots": []}
            paths.append(cur)
        elif sel in (1, 2, 4, 5):
            vals = r.fmt("6i")
            pts = [(vals[k + 1] / 16777216.0 * W, vals[k] / 16777216.0 * H) for k in (0, 2, 4)]
            if cur is not None:
                cur["knots"].append((pts[1], pts[0], pts[2]))      # anchor, ctrl vào, ctrl ra
        else:
            r.skip(24)
    return paths, bool(flags & 1), bool(flags & 4)


def rasterize_paths(paths, W, H, invert=False):
    """Vẽ các subpath bezier thành mask uint8 (H, W) — dùng cv2, chia nhỏ đường cong."""
    import cv2
    m = np.zeros((H, W), np.uint8)
    polys = []
    for sp in paths:
        ks = sp["knots"]
        if len(ks) < 2:
            continue
        pts = []
        seq = ks + ([ks[0]] if sp["closed"] else [])
        for a, b in zip(seq[:-1], seq[1:]):
            p0, c1, c2, p3 = np.array(a[0]), np.array(a[2]), np.array(b[1]), np.array(b[0])
            for t in np.linspace(0, 1, 16, endpoint=False):
                u = 1 - t
                pts.append(u ** 3 * p0 + 3 * u * u * t * c1 + 3 * u * t * t * c2 + t ** 3 * p3)
        polys.append(np.round(np.array(pts) * 8).astype(np.int32))
    if polys:
        cv2.fillPoly(m, polys, 255, lineType=cv2.LINE_AA, shift=3)
    return 255 - m if invert else m


# ====================================================================== đọc file
def read(path_or_bytes, load_pixels=True):
    """Đọc PSD/PSB -> dict:
    {"width","height","depth","mode","channels","layers":[cây layer], "merged": RGBA uint8 | None,
     "icc": bytes | None, "dpi": float}
    Mỗi layer: name, kind (pixel/group/text/fill/smart/adjustment/empty), visible, opacity, fill, blend,
    clip, left, top, image (RGBA uint8 | None), mask {left, top, image, default, disabled} | None,
    vmask (mask vector đã dựng ở cỡ canvas) | None, text {...}, fill_color, effects [...], children."""
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    r = _R(data)
    if r.read(4) != b"8BPS":
        raise PSDError("không phải file Photoshop (.psd/.psb)")
    ver = r.u16()
    if ver not in (1, 2):
        raise PSDError("phiên bản PSD lạ")
    big = ver == 2
    r.skip(6)
    nch = r.u16()
    H, W = r.u32(), r.u32()
    depth = r.u16()
    mode = MODES.get(r.u16(), "rgb")
    doc = {"width": W, "height": H, "depth": depth, "mode": mode, "channels": nch, "layers": [],
           "merged": None, "icc": None, "dpi": 72.0, "version": ver}
    palette = r.read(r.u32())                                  # color mode data (bảng màu indexed)
    res = r.sub(r.u32())
    while res.left() >= 12:
        if res.read(4) != b"8BIM":
            break
        rid = res.u16()
        res.pascal(2)
        size = res.u32()
        blob = res.read(size)
        if size % 2:
            res.skip(1)
        if rid == 1039:
            doc["icc"] = bytes(blob)
        elif rid == 1005 and len(blob) >= 4:
            doc["dpi"] = struct.unpack(">I", blob[:4])[0] / 65536.0
    lm_len = r.u64() if big else r.u32()
    lm_end = r.p + lm_len
    records = []
    if lm_len:
        records = _read_layer_info(r, big, depth, W, H, load_pixels, mode)
        # các khối toàn cục sau layer info (Lr16/Lr32 chứa layer của file 16/32-bit)
        if r.p + 4 <= lm_end:
            gl = r.u32()
            r.skip(gl)
        while r.p + 12 <= lm_end:
            sig = r.read(4)
            if sig not in (b"8BIM", b"8B64"):
                break
            key = r.read(4)
            ln = r.u64() if (big and key in _BIG_KEYS) else r.u32()
            start = r.p
            if key in (b"Lr16", b"Lr32", b"Layr") and not records:
                sub = _R(r.d, start, start + ln)
                records = _read_layer_info(sub, big, depth, W, H, load_pixels, mode, has_len=False)
            r.p = start + ln
            if ln % 4:
                r.p += 4 - ln % 4
    r.p = lm_end
    doc["layers"] = _build_tree(records)
    if load_pixels and r.left() > 2:
        try:
            doc["merged"] = _read_merged(r, big, nch, W, H, depth, mode, palette, bool(records) and
                                         any(True for _ in records), )
        except Exception:  # noqa: BLE001  (ảnh gộp hỏng: vẫn dùng được các layer)
            doc["merged"] = None
    return doc


def _read_layer_info(r, big, depth, W, H, load_pixels, mode, has_len=True):
    """Đọc danh sách lớp: vị trí, chế độ hoà trộn, kênh, các khối dữ liệu phụ."""
    if has_len:
        ln = r.u64() if big else r.u32()
        end = r.p + ln
        if ln == 0:
            return []
    else:
        end = r.end
    count = abs(r.i16())
    recs = []
    for _ in range(count):
        top, left, bottom, right = r.fmt("4i")
        nc = r.u16()
        chans = [(r.i16(), r.u64() if big else r.u32()) for _ in range(nc)]
        r.read(4)                                             # '8BIM'
        bkey = bytes(r.read(4))
        opacity, clipping, flags, _ = r.fmt("4B")
        extra = r.sub(r.u32())
        rec = {"top": top, "left": left, "bottom": bottom, "right": right, "channels": chans,
               "blend": BLEND_KEYS.get(bkey, "normal"), "opacity": opacity / 255.0, "clip": clipping == 1,
               "visible": not (flags & 2), "fill": 1.0, "name": "", "kind": "pixel", "section": 0,
               "mask_rect": None, "effects": [], "text": None, "fill_color": None, "vector": None, "id": None}
        md = extra.sub(extra.u32())
        if md.left() >= 18:
            mlen = md.left()
            mt, ml, mb, mr = md.fmt("4i")
            mdef = md.u8()
            mflags = md.u8()
            rec["mask_rect"] = (mt, ml, mb, mr, mdef, bool(mflags & 2))
            rec["mask_params"] = {}
            try:
                if any(c[0] == -3 for c in chans) and mlen >= 36:
                    md.skip(18)
                if mflags & 16 and md.left() >= 1:
                    pf = md.u8()
                    mp = {}
                    if pf & 1:
                        mp["density"] = md.u8() / 255.0
                    if pf & 2:
                        mp["feather"] = md.f64()
                    if pf & 4:
                        mp["vdensity"] = md.u8() / 255.0
                    if pf & 8:
                        mp["vfeather"] = md.f64()
                    rec["mask_params"] = mp
            except PSDError:
                pass
        n_br = extra.u32()                                    # blending ranges (Blend If)
        br = bytes(extra.read(n_br))
        if len(br) >= 8:
            src, dst = list(br[0:4]), list(br[4:8])
            if src != [0, 0, 255, 255] or dst != [0, 0, 255, 255]:
                rec["blend_if"] = {"this": src, "under": dst}
        rec["name"] = extra.pascal(4)
        while extra.left() >= 12:
            sig = extra.read(4)
            if sig not in (b"8BIM", b"8B64"):
                break
            key = bytes(extra.read(4))
            ln = extra.u64() if (big and key in _BIG_KEYS) else extra.u32()
            blob = bytes(extra.read(min(ln, extra.left())))
            try:
                _tagged(rec, key, blob, W, H)
            except Exception:  # noqa: BLE001  (khối lạ / hỏng: bỏ qua, vẫn đọc tiếp layer)
                pass
        recs.append(rec)
    # dữ liệu kênh của từng layer
    for rec in recs:
        w, h = rec["right"] - rec["left"], rec["bottom"] - rec["top"]
        planes = {}
        for cid, cl in rec["channels"]:
            start = r.p
            r.p = start + cl
            if not load_pixels or cl < 2:
                continue
            cw, chh = w, h
            if cid in (-2, -3) and rec["mask_rect"]:
                mt, ml, mb, mr = rec["mask_rect"][:4]
                cw, chh = mr - ml, mb - mt
            if cw <= 0 or chh <= 0:
                continue
            try:
                cr = _R(r.d, start, start + cl)
                comp = cr.u16()
                counts = None
                if comp == 1:
                    counts = cr.fmt(("%dI" if big else "%dH") % chh)
                planes[cid] = _to8(_decode(comp, bytes(cr.read(cr.left())), cw, chh, depth, counts), depth)
            except Exception:  # noqa: BLE001
                continue
        rec["image"] = _compose_planes(planes, w, h, mode) if (w > 0 and h > 0 and load_pixels) else None
        mr_ = rec["mask_rect"]
        if mr_ and -2 in planes:
            rec["mask"] = {"top": mr_[0], "left": mr_[1], "image": planes[-2], "default": mr_[4],
                           "disabled": mr_[5], **(rec.get("mask_params") or {})}
        else:
            rec["mask"] = None
        del rec["channels"]
    r.p = max(r.p, end) if has_len else r.p
    if has_len:
        r.p = end
    return recs


def _compose_planes(planes, w, h, mode):
    a = planes.get(-1)
    if a is None:
        a = np.full((h, w), 255, np.uint8)
    if mode in ("gray", "bitmap", "duotone"):
        g = planes.get(0, np.zeros((h, w), np.uint8))
        rgb = np.dstack([g, g, g])
    elif mode == "cmyk":
        c, m, y, k = (255 - planes.get(i, np.full((h, w), 255, np.uint8)).astype(np.float32) for i in range(4))
        kk = 1 - k / 255.0
        rgb = np.dstack([(255 - c) * kk, (255 - m) * kk, (255 - y) * kk]).clip(0, 255).astype(np.uint8)
    else:
        rgb = np.dstack([planes.get(i, np.zeros((h, w), np.uint8)) for i in range(3)])
    return np.dstack([rgb, a]).astype(np.uint8)


def _tagged(rec, key, blob, W, H):
    if key == b"luni":
        n = struct.unpack(">I", blob[:4])[0]
        rec["name"] = blob[4:4 + n * 2].decode("utf-16-be", "replace").rstrip("\x00")
    elif key in (b"lsct", b"lsdk"):
        rec["section"] = struct.unpack(">I", blob[:4])[0]
        if len(blob) >= 12 and blob[4:8] == b"8BIM":
            rec["blend"] = BLEND_KEYS.get(blob[8:12], rec["blend"])
    elif key == b"iOpa":
        rec["fill"] = blob[0] / 255.0
    elif key == b"lyid":
        rec["id"] = struct.unpack(">I", blob[:4])[0]
    elif key == b"TySh":
        rec["kind"] = "text"
        rec["text"] = _text_info(blob)
    elif key == b"SoCo":
        d = read_descriptor(blob)
        rec["kind"] = "fill"
        rec["fill_color"] = _color(d.get("Clr "))
    elif key in (b"GdFl", b"PtFl"):
        rec["kind"] = "fill"
        if key == b"GdFl":
            rec["gradient_fill"] = _gradient(read_descriptor(blob))
    elif key in (b"vmsk", b"vsms"):
        paths, inv, dis = _vector_paths(blob, W, H)
        if not dis and any(len(p["knots"]) >= 2 for p in paths):
            rec["vector"] = (paths, inv)
    elif key in (b"lfx2", b"lmfx"):
        rec["effects"] = _effects(blob)
    elif key in (b"vscg", b"vstk"):
        rec["shape"] = True
    elif key in (b"SoLd", b"PlLd", b"SoLE"):
        if rec["kind"] == "pixel":
            rec["kind"] = "smart"
    elif key in psd_adjust.KEYS:
        rec["kind"] = "adjustment"
        try:
            adj = psd_adjust.parse(key, bytes(blob), read_descriptor)
        except Exception:  # noqa: BLE001 - khối lạ: giữ lớp nhưng không áp
            adj = None
        if adj is not None and not (key == b"brit" and rec.get("adjust")):     # CgEd chính xác hơn brit
            rec["adjust"] = adj


def _build_tree(recs):
    """Bản ghi layer (dưới -> trên, có divider) -> cây (danh sách trên -> dưới như panel Layers)."""
    root = {"children": []}
    stack = [root]
    for rec in recs:                       # bản ghi đi từ dưới lên
        sec = rec.pop("section", 0)
        if sec == 3:                       # điểm bắt đầu nhóm (divider ẩn)
            g = {"kind": "group", "children": [], "name": "", "visible": True, "opacity": 1.0, "blend": "pass",
                 "clip": False, "fill": 1.0, "mask": None, "effects": [], "open": True}
            stack[-1]["children"].append(g)
            stack.append(g)
        elif sec in (1, 2):                # kết thúc nhóm: bản ghi này chứa thuộc tính nhóm
            if len(stack) > 1:
                g = stack.pop()
            else:
                g = {"kind": "group", "children": []}
                stack[-1]["children"].append(g)
            for k in ("name", "visible", "opacity", "blend", "clip", "fill", "mask", "effects", "id", "vector", "blend_if"):
                g[k] = rec.get(k)
            g["open"] = sec == 1
            g["left"], g["top"] = rec["left"], rec["top"]
        else:
            img = rec.get("image")
            if rec["kind"] == "pixel" and (img is None or img.size == 0):
                rec["kind"] = "empty" if not rec.get("fill_color") else "fill"
            stack[-1]["children"].append(rec)
    # danh sách con đang xếp dưới -> trên; đảo thành trên -> dưới
    def flip(node):
        node["children"].reverse()
        for c in node["children"]:
            if c.get("kind") == "group":
                flip(c)
    flip(root)
    return root["children"]


def _read_merged(r, big, nch, W, H, depth, mode, palette, _has_layers):
    comp = r.u16()
    data = r.d
    planes = []
    if comp == 1:
        counts = r.fmt(("%dI" if big else "%dH") % (H * nch))
        p = r.p
        for c in range(nch):
            cc = counts[c * H:(c + 1) * H]
            ln = sum(cc)
            planes.append(_decode(1, bytes(data[p:p + ln]), W, H, depth, cc))
            p += ln
    elif comp == 0:
        bpr = (W * depth + 7) // 8
        p = r.p
        for c in range(nch):
            planes.append(_decode(0, bytes(data[p:p + bpr * H]), W, H, depth))
            p += bpr * H
    else:
        rest = bytes(data[r.p:r.end])
        raw = zlib.decompress(rest)
        per = len(raw) // max(nch, 1)
        for c in range(nch):
            planes.append(_decode(0, raw[c * per:(c + 1) * per], W, H, depth))
    planes = [_to8(p, depth) for p in planes]
    if mode == "indexed" and planes and len(palette) >= 768:
        pal = np.frombuffer(palette[:768], np.uint8).reshape(3, 256).T
        rgb = pal[planes[0]]
        return np.dstack([rgb, np.full((H, W), 255, np.uint8)])
    if mode in ("gray", "bitmap", "duotone"):
        g = planes[0]
        a = planes[1] if nch >= 2 else np.full((H, W), 255, np.uint8)
        return np.dstack([g, g, g, a])
    if mode == "cmyk":
        a = planes[4] if len(planes) > 4 else np.full((H, W), 255, np.uint8)
        return _compose_planes({**dict(enumerate(planes[:4])), -1: a}, W, H, "cmyk")
    rgb = np.dstack(planes[:3]) if len(planes) >= 3 else np.dstack([planes[0]] * 3)
    a = planes[3] if len(planes) >= 4 else np.full((H, W), 255, np.uint8)
    if len(planes) >= 4:
        # ảnh gộp có kênh alpha: màu đã "matte" với nền trắng -> khử để có màu thật
        af = a.astype(np.float32)[..., None] / 255.0
        rgbf = rgb.astype(np.float32)
        with np.errstate(divide="ignore", invalid="ignore"):
            un = np.where(af > 0, (rgbf - 255.0 * (1 - af)) / np.maximum(af, 1e-6), 0)
        rgb = np.clip(un, 0, 255).astype(np.uint8)
    return np.dstack([rgb, a])


def info(path):
    """Đọc nhanh cấu trúc (không giải nén pixel) — cho hộp thoại xem trước."""
    return read(path, load_pixels=False)


def iter_layers(layers, depth=0):
    """Duyệt cây (trên -> dưới) -> (layer, độ sâu)."""
    for L in layers:
        yield L, depth
        if L.get("kind") == "group":
            yield from iter_layers(L.get("children", []), depth + 1)


# ====================================================================== ghi file
def _packbits(row):
    """Nén PackBits một dòng bytes."""
    out = bytearray()
    n = len(row)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and row[j + 1] == row[i] and j - i < 127:
            j += 1
        if j > i:
            out.append(257 - (j - i + 1))
            out.append(row[i])
            i = j + 1
            continue
        j = i
        while j < n and j - i < 128 and not (j + 2 < n and row[j] == row[j + 1] == row[j + 2]):
            j += 1
        out.append(j - i - 1)
        out += row[i:j]
        i = j
    return bytes(out)


def _rle_channel(plane):
    return [_packbits(row.tobytes()) for row in plane]


def _w_channel(plane):
    """-> bytes dữ liệu kênh (nén RLE, kèm mã nén)."""
    if plane.size == 0:
        return struct.pack(">H", 0)
    rows = _rle_channel(plane)
    return struct.pack(">H", 1) + struct.pack(">%dH" % len(rows), *[len(x) for x in rows]) + b"".join(rows)


def _pascal4(name):
    b = name.encode("mac_roman", "replace")[:255]
    s = bytes([len(b)]) + b
    return s + b"\x00" * ((4 - len(s) % 4) % 4)


def _block(key, data):
    pad = len(data) % 2              # khối tài nguyên đệm tới số chẵn byte
    return b"8BIM" + key + struct.pack(">I", len(data) + pad) + data + b"\x00" * pad


def write(path, width, height, layers, merged):
    """Ghi PSD 8-bit RGB. layers: cây (trên -> dưới) các dict:
    {name, kind: 'pixel'|'group', visible, opacity, blend, clip, left, top, image RGBA uint8,
     mask: {left, top, image, default} | None, children (group)}. merged: RGBA/RGB uint8 (H, W)."""
    recs = []                                              # (meta, channel_bytes) dưới -> trên

    def emit(L):
        if L.get("kind") == "group":
            # divider đóng nhóm (ẩn) đứng dưới cùng, rồi các con, rồi bản ghi nhóm
            recs.append(_rec({"name": "</Layer group>", "visible": True, "opacity": 1, "blend": "normal",
                              "left": 0, "top": 0, "image": None}, section=3))
            for c in reversed(L.get("children", [])):
                emit(c)
            recs.append(_rec(L, section=1 if L.get("open", True) else 2))
        else:
            recs.append(_rec(L))

    for L in reversed(layers):
        emit(L)
    lr = io.BytesIO()
    lr.write(struct.pack(">h", -len(recs) if merged is not None and merged.shape[-1] == 4 else len(recs)))
    for meta, _ in recs:
        lr.write(meta)
    for _, ch in recs:
        lr.write(ch)
    li = lr.getvalue()
    if len(li) % 2:
        li += b"\x00"
    lm = struct.pack(">I", len(li)) + li + struct.pack(">I", 0)
    out = io.BytesIO()
    out.write(b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6)
    mch = 4 if merged is not None and merged.shape[-1] == 4 else 3
    out.write(struct.pack(">HIIHH", mch, height, width, 8, 3))
    out.write(struct.pack(">I", 0))
    res = b"8BIM" + struct.pack(">H", 1005) + b"\x00\x00" + struct.pack(">I", 16) + \
        struct.pack(">IHHIHH", 72 << 16, 1, 1, 72 << 16, 1, 1)
    out.write(struct.pack(">I", len(res)) + res)
    out.write(struct.pack(">I", len(lm)) + lm)
    if merged is None:
        merged = np.zeros((height, width, 3), np.uint8)
    planes = [merged[..., i] for i in range(mch)]
    if mch == 4:      # ảnh gộp lưu màu đã matte nền trắng
        a = merged[..., 3:4].astype(np.float32) / 255.0
        mat = (merged[..., :3].astype(np.float32) * a + 255 * (1 - a)).astype(np.uint8)
        planes = [mat[..., i] for i in range(3)] + [merged[..., 3]]
    rows_all = [_rle_channel(np.ascontiguousarray(p)) for p in planes]
    out.write(struct.pack(">H", 1))
    for rows in rows_all:
        out.write(struct.pack(">%dH" % len(rows), *[len(x) for x in rows]))
    for rows in rows_all:
        out.write(b"".join(rows))
    with open(path, "wb") as f:
        f.write(out.getvalue())


def _rec(L, section=0):
    img = L.get("image")
    left, top = int(L.get("left", 0)), int(L.get("top", 0))
    h, w = (img.shape[:2] if img is not None else (0, 0))
    chans = []
    if img is not None and img.size:
        if img.shape[-1] == 3:
            img = np.dstack([img, np.full((h, w), 255, np.uint8)])
        for cid, i in ((-1, 3), (0, 0), (1, 1), (2, 2)):
            chans.append((cid, _w_channel(np.ascontiguousarray(img[..., i]))))
    else:
        for cid in (-1, 0, 1, 2):
            chans.append((cid, struct.pack(">H", 0)))
    m = L.get("mask")
    mdata = b""
    if m is not None and m.get("image") is not None and m["image"].size:
        mi = m["image"]
        mt, ml = int(m.get("top", 0)), int(m.get("left", 0))
        mdata = struct.pack(">4iBB", mt, ml, mt + mi.shape[0], ml + mi.shape[1], int(m.get("default", 0)), 0) + \
            b"\x00\x00"
        chans.append((-2, _w_channel(np.ascontiguousarray(mi))))
    meta = io.BytesIO()
    meta.write(struct.pack(">4i", top, left, top + h, left + w))
    meta.write(struct.pack(">H", len(chans)))
    for cid, data in chans:
        meta.write(struct.pack(">hI", cid, len(data)))
    blend = L.get("blend", "normal")
    if section in (1, 2) and blend == "pass":
        key = b"norm"
    else:
        key = BLEND_CODES.get(blend, b"norm")
    flags = 0 if L.get("visible", True) else 2
    if section == 3:
        flags |= 0x18           # bit 3,4: divider ẩn (theo cách Photoshop ghi)
    meta.write(b"8BIM" + key + struct.pack(">BBBB", int(round(float(L.get("opacity", 1)) * 255)),
                                         1 if L.get("clip") else 0, flags, 0))
    extra = io.BytesIO()
    extra.write(struct.pack(">I", len(mdata)) + mdata)
    bi = L.get("blend_if")
    if bi:
        rng = bytes(int(v) & 255 for v in list(bi.get("this") or (0, 0, 255, 255))[:4]) + \
            bytes(int(v) & 255 for v in list(bi.get("under") or (0, 0, 255, 255))[:4])
        rng += bytes([0, 0, 255, 255]) * 2 * 3            # R, G, B: mặc định
        extra.write(struct.pack(">I", len(rng)) + rng)
    else:
        extra.write(struct.pack(">I", 0))
    name = L.get("name", "Layer") or "Layer"
    extra.write(_pascal4(name))
    un = name.encode("utf-16-be")
    extra.write(_block(b"luni", struct.pack(">I", len(un) // 2) + un))
    if section:
        sd = struct.pack(">I", section)
        if section in (1, 2):
            sd += b"8BIM" + BLEND_CODES.get(blend, b"pass")
        extra.write(_block(b"lsct", sd))
    for k, data in L.get("blocks") or ():
        extra.write(_block(k, data))
    if "fill" in L and L.get("fill", 1) < 1:
        extra.write(_block(b"iOpa", bytes([int(round(L["fill"] * 255))]) + b"\x00\x00\x00"))
    ex = extra.getvalue()
    meta.write(struct.pack(">I", len(ex)) + ex)
    return meta.getvalue(), b"".join(d for _, d in chans)
