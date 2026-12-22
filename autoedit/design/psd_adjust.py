"""Đọc / ghi khối dữ liệu lớp chỉnh màu (adjustment layer) của PSD <-> {"type", "params"} của filters.py."""
from __future__ import annotations

import os
import struct
import tempfile

from autoedit.design import filters as F

HUE_ORDER = [n for n, _ in F.HUES]
SEL_ORDER = [n for n, _ in F.SEL_RANGES]
KEYS = {b"levl", b"curv", b"brit", b"CgEd", b"hue2", b"hue ", b"blnc", b"selc", b"mixr", b"phfl", b"expA", b"vibA",
        b"grdm", b"thrs", b"post", b"nvrt", b"blwh", b"clrL"}


def _lab_rgb(L, a, b):
    """Lab (D50) -> sRGB 0..255."""
    fy = (L + 16) / 116.0
    f = [fy + a / 500.0, fy, fy - b / 200.0]
    xyz = [w * (t ** 3 if t > 6 / 29 else (t - 16 / 116.0) / 7.787) for t, w in zip(f, (0.9642, 1.0, 0.8249))]
    return _xyz_rgb(*xyz)


def _xyz_rgb(x, y, z):
    """XYZ (D50, Y = 1) -> sRGB 0..255 (ma trận Bradford)."""
    lin = (3.1338561 * x - 1.6168667 * y - 0.4906146 * z, -0.9787684 * x + 1.9161415 * y + 0.0334540 * z,
           0.0719453 * x - 0.2289914 * y + 1.4052427 * z)
    out = []
    for v in lin:
        v = min(1.0, max(0.0, v))
        out.append(int(round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))))
    return tuple(out)


def _space_color(space, c):
    """Màu theo không gian của Photoshop (0 RGB, 1 HSB, 2 CMYK, 7 Lab, 8 xám) -> RGB 0..255."""
    if space == 0:
        return tuple(v // 257 for v in c[:3])
    if space == 1:
        import colorsys
        return tuple(int(round(v * 255)) for v in colorsys.hsv_to_rgb(*(v / 65535.0 for v in c[:3])))
    if space == 2:
        c, m, y, k = (1 - v / 65535.0 for v in c)
        return tuple(int(round(255 * (1 - v) * (1 - k))) for v in (c, m, y))
    if space == 7:
        s = [v - 65536 if v > 32767 else v for v in c]
        return _lab_rgb(c[0] / 100.0, s[1] / 100.0, s[2] / 100.0)
    if space == 8:
        g = int(round(255 * (1 - c[0] / 10000.0)))
        return (g, g, g)
    return tuple(v // 257 for v in c[:3])


def _curves(b):
    is_map, ver, cnt = struct.unpack(">BHI", b[:7])
    o, curve = 7, {}
    names = {0: "rgb", 1: "r", 2: "g", 3: "b"}

    def points(o, table):
        if table:
            return [[i, v] for i, v in enumerate(b[o:o + 256]) if i % 15 == 0], o + 256
        n = struct.unpack(">H", b[o:o + 2])[0]
        o += 2
        pts = [list(struct.unpack(">2H", b[o + 4 * i:o + 4 * i + 4]))[::-1] for i in range(n)]
        return pts, o + 4 * n
    ids = [i for i in range(32) if cnt >> i & 1] if ver == 1 else list(range(min(cnt, 32)))
    for i in ids:
        pts, o = points(o, is_map)
        if i in names:
            curve[names[i]] = pts
    if b[o:o + 4] == b"Crv ":          # bản đầy đủ: kèm số kênh rõ ràng
        n = struct.unpack(">I", b[o + 6:o + 10])[0]
        o, curve = o + 10, {}
        for _ in range(n):
            ch = struct.unpack(">H", b[o:o + 2])[0]
            pts, o = points(o + 2, is_map)
            if ch in names:
                curve[names[ch]] = pts
    ident = lambda p: p == [[0, 0], [255, 255]]
    return {"curve": {k: p for k, p in curve.items() if not ident(p)}}


def _gradmap(b):
    ver, rev, _dith = struct.unpack(">HBB", b[:4])
    o = 8 if ver == 3 else 4
    n = struct.unpack(">I", b[o:o + 4])[0]
    o += 4 + 2 * n
    cnt = struct.unpack(">H", b[o:o + 2])[0]
    o += 2
    stops = []
    for _ in range(cnt):
        loc, _mid, mode = struct.unpack(">2IH", b[o:o + 10])
        stops.append([loc / 4096.0, list(_space_color(mode, struct.unpack(">4H", b[o + 10:o + 18])))])
        o += 20
    stops = stops or [[0, [0, 0, 0]], [1, [255, 255, 255]]]
    return {"stops": stops, "c1": tuple(stops[0][1]), "c2": tuple(stops[-1][1]), "reverse": bool(rev)}


def _cube(text):
    fd, p = tempfile.mkstemp(suffix=".cube")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text)
        return F.read_cube(p)
    finally:
        os.remove(p)


def parse(key, b, read_descriptor):
    """Khối dữ liệu -> {"type", "params"}; None nếu không đọc được."""
    from autoedit.design.psd import _color, _num
    if key == b"levl":
        v = {}
        for i, pg in enumerate(("rgb", "r", "g", "b")):
            r = struct.unpack(">5H", b[2 + 10 * i:12 + 10 * i])
            if r[1] or r[3] or r[4]:
                for k, x in zip(("black", "white", "out_black", "out_white", "gamma"), r):
                    v[f"{pg}.{k}"] = x / 100.0 if k == "gamma" else x
        return {"type": "levels", "params": v}
    if key == b"curv":
        return {"type": "curves", "params": _curves(b)}
    if key == b"brit":
        br, ct = struct.unpack(">2h", b[:4])
        return {"type": "brightness", "params": {"brightness": br, "contrast": ct, "legacy": True}}
    if key == b"CgEd":
        d = read_descriptor(b)
        return {"type": "brightness", "params": {"brightness": _num(d.get("Brgh")), "contrast": _num(d.get("Cntr")),
                                                 "legacy": bool(d.get("useLegacy"))}}
    if key == b"hue2":
        colz = b[2]
        cz, m = struct.unpack(">3h", b[4:10]), struct.unpack(">3h", b[10:16])
        ks = ("hue", "saturation", "lightness")
        v = {f"m.{k}": x for k, x in zip(ks, cz if colz else m)}
        v["colorize"] = bool(colz)
        for i, n in enumerate(HUE_ORDER):
            r = struct.unpack(">7h", b[16 + 14 * i:30 + 14 * i])
            v.update({f"{n}.{k}": x for k, x in zip(ks, r[4:]) if x})
            if any(r[4:]):
                v[f"{n}.range"] = list(r[:4])
        return {"type": "hue_sat", "params": v}
    if key == b"blnc":
        v = {}
        for i, t in enumerate(("sh", "mid", "hi")):
            v.update({f"{t}.{k}": x for k, x in zip(("cyan_red", "magenta_green", "yellow_blue"),
                                                    struct.unpack(">3h", b[6 * i:6 * i + 6]))})
        v["keep"] = bool(b[18])
        return {"type": "color_balance", "params": v}
    if key == b"selc":
        v = {"absolute": bool(struct.unpack(">H", b[2:4])[0])}
        for i, n in enumerate(SEL_ORDER):
            v.update({f"{n}.{k}": x for k, x in zip("cmyk", struct.unpack(">4h", b[12 + 8 * i:20 + 8 * i])) if x})
        return {"type": "selective", "params": v}
    if key == b"mixr":
        v = {"mono": bool(struct.unpack(">H", b[2:4])[0])}
        for i, c in enumerate("rgb"):
            if len(b) >= 14 + 10 * i:
                r = struct.unpack(">5h", b[4 + 10 * i:14 + 10 * i])
                v.update({f"{c}.{k}": x for k, x in zip(("r", "g", "b", "_", "const"), r) if k != "_"})
        return {"type": "mixer", "params": v}
    if key == b"phfl":
        if struct.unpack(">H", b[:2])[0] == 3:
            c, o = _xyz_rgb(*(v / 32768.0 for v in struct.unpack(">3I", b[2:14]))), 14
        else:
            sp, *c = struct.unpack(">5H", b[2:12])
            c, o = _space_color(sp, c), 12
        d, keep = struct.unpack(">IB", b[o:o + 5])
        return {"type": "photo_filter", "params": {"color": c, "density": d, "keep": bool(keep)}}
    if key == b"expA":
        _, e, off, g = struct.unpack(">H3f", b[:14])
        return {"type": "exposure", "params": {"exposure": e, "offset": off * 100, "gamma": g}}
    if key == b"vibA":
        d = read_descriptor(b)
        return {"type": "vibrance", "params": {"vibrance": _num(d.get("vibrance")), "saturation": _num(d.get("Strt"))}}
    if key == b"blwh":
        d = read_descriptor(b)
        v = {k: _num(d.get(p), 50) for k, p in zip(F.BW_KEYS, ("Rd  ", "Yllw", "Grn ", "Cyn ", "Bl  ", "Mgnt"))}
        v["tint"] = bool(d.get("useTint"))
        v["tint_color"] = _color(d.get("tintColor"), (225, 211, 179))
        return {"type": "bw", "params": v}
    if key == b"grdm":
        return {"type": "gradmap", "params": _gradmap(b)}
    if key == b"thrs":
        return {"type": "threshold", "params": {"level": struct.unpack(">H", b[:2])[0]}}
    if key == b"post":
        return {"type": "posterize", "params": {"levels": struct.unpack(">H", b[:2])[0]}}
    if key == b"nvrt":
        return {"type": "invert", "params": {}}
    if key == b"clrL":
        d = read_descriptor(b[2:])
        raw = d.get("LUT3DFileData") or b""
        if b"LUT_3D_SIZE" in raw:
            lt = _cube(raw)
            lt["name"] = str(d.get("LUT3DFileName") or d.get("Nm  ") or lt["name"])
            return {"type": "lookup", "params": {"lut": lt}}
    return None


# ---------------------------------------------------------------- ghi
def _dkey(k):
    b = k.encode("latin-1")
    return (struct.pack(">I", 0) if len(b) == 4 else struct.pack(">I", len(b))) + b


def _desc(items, cls="null"):
    out = struct.pack(">I", 1) + b"\0\0" + _dkey(cls) + struct.pack(">I", len(items))
    for k, v in items:
        out += _dkey(k)
        if isinstance(v, bool):
            out += b"bool" + bytes([v])
        elif isinstance(v, tuple):
            out += b"Objc" + _desc([("Rd  ", float(v[0])), ("Grn ", float(v[1])), ("Bl  ", float(v[2]))], "RGBC")
        elif isinstance(v, float):
            out += b"doub" + struct.pack(">d", v)
        elif isinstance(v, str):
            out += b"TEXT" + struct.pack(">I", len(v) + 1) + v.encode("utf-16-be") + b"\0\0"
        else:
            out += b"long" + struct.pack(">i", int(v))
    return out


def build(adj):
    """{"type", "params"} -> [(khoá, dữ liệu)] để ghi PSD; None nếu PSD không có loại lớp này."""
    t = adj.get("type")
    if t not in F.ADJUSTMENTS:
        return None
    v = {**F.defaults(t), **(adj.get("params") or {})}
    i = lambda k, d=0: int(round(float(v.get(k, d) or 0)))
    P = struct.pack
    if t == "levels":
        rec = b"".join(P(">5H", i(f"{p}.black"), i(f"{p}.white", 255), i(f"{p}.out_black"), i(f"{p}.out_white", 255),
                         min(999, max(10, int(round(float(v.get(f"{p}.gamma", 1)) * 100))))) for p in ("rgb", "r", "g", "b"))
        return [(b"levl", P(">H", 2) + rec + P(">5H", 0, 255, 0, 255, 100) * 25 + b"Lvls" + P(">HH", 3, 29) + b"\0\0")]
    if t == "curves":
        c = v.get("curve") or {}
        items = [(n, [[int(round(q)) for q in p] for p in (c.get(k) or [[0, 0], [255, 255]])][:19])
                 for n, k in enumerate(("rgb", "r", "g", "b")) if n == 0 or c.get(k)]
        pts = lambda p: P(">H", len(p)) + b"".join(P(">2H", y, x) for x, y in p)
        b = P(">BHI", 0, 1, sum(1 << n for n, _ in items)) + b"".join(pts(p) for _, p in items)
        b += b"Crv " + P(">HI", 4, len(items)) + b"".join(P(">H", n) + pts(p) for n, p in items)
        return [(b"curv", b + b"\0" * (-len(b) % 4))]
    if t == "brightness":
        lg = bool(v.get("legacy"))
        return [(b"brit", P(">2hHBB", i("brightness"), i("contrast"), 127, 0, 0)),
                (b"CgEd", P(">I", 16) + _desc([("Vrsn", 1), ("Brgh", i("brightness")), ("Cntr", i("contrast")),
                                               ("means", 127), ("Lab ", False), ("useLegacy", lg), ("Auto", False)]))]
    if t == "exposure":
        return [(b"expA", P(">H3f", 1, float(v["exposure"]), float(v["offset"]) / 100, float(v["gamma"])) + b"\0\0")]
    if t == "vibrance":
        return [(b"vibA", P(">I", 16) + _desc([("vibrance", i("vibrance")), ("Strt", i("saturation"))]))]
    if t == "hue_sat":
        cz = bool(v.get("colorize"))
        m = (i("m.hue"), i("m.saturation"), i("m.lightness"))
        b = P(">HBB3h3h", 2, int(cz), 0, *((m[0] % 360, max(0, m[1]), m[2]) if cz else (0, 25, 0)), *((0, 0, 0) if cz else m))
        for n, c in F.HUES:
            rg = v.get(f"{n}.range") or [(c - 45) % 360, (c - 15) % 360, (c + 15) % 360, (c + 45) % 360]
            b += P(">7h", *rg, i(n + ".hue"), i(n + ".saturation"), i(n + ".lightness"))
        return [(b"hue2", b)]
    if t == "color_balance":
        b = b"".join(P(">3h", *(i(f"{p}.{k}") for k in ("cyan_red", "magenta_green", "yellow_blue"))) for p in ("sh", "mid", "hi"))
        return [(b"blnc", b + bytes([1 if v.get("keep") else 0, 0]))]
    if t == "bw":
        it = [(k, i(n)) for k, n in zip(("Rd  ", "Yllw", "Grn ", "Cyn ", "Bl  ", "Mgnt"), F.BW_KEYS)]
        it += [("useTint", bool(v.get("tint"))), ("tintColor", tuple(v.get("tint_color") or (225, 211, 179))),
               ("bwPresetKind", 1), ("blackAndWhitePresetFileName", "")]
        return [(b"blwh", P(">I", 16) + _desc(it))]
    if t == "photo_filter":
        c = v["color"]
        return [(b"phfl", P(">H5HIB", 2, 0, *(int(q) * 257 for q in c[:3]), 0, i("density"), 1 if v.get("keep") else 0) + b"\0")]
    if t == "mixer":
        b = P(">2H", 1, 1 if v.get("mono") else 0)
        for c in "rgb":
            b += P(">5h", i(c + ".r"), i(c + ".g"), i(c + ".b"), 0, i(c + ".const"))
        return [(b"mixr", b + P(">5h", 0, 0, 0, 100, 0))]
    if t == "selective":
        b = P(">2H", 1, 1 if v.get("absolute") else 0) + P(">4h", 0, 0, 0, 0)
        return [(b"selc", b + b"".join(P(">4h", *(i(f"{n}.{k}") for k in "cmyk")) for n in SEL_ORDER))]
    if t == "threshold":
        return [(b"thrs", P(">HH", i("level"), 0))]
    if t == "posterize":
        return [(b"post", P(">HH", i("levels"), 0))]
    if t == "invert":
        return [(b"nvrt", b"")]
    if t == "gradmap":
        st = v.get("stops") or [[0, v["c1"]], [1, v["c2"]]]
        b = P(">HBB", 1, 1 if v.get("reverse") else 0, 0) + P(">I", 7) + "Custom\0".encode("utf-16-be") + P(">H", len(st))
        for p, c in st:
            b += P(">2IH4HH", int(round(p * 4096)), 50, 0, *(int(q) * 257 for q in c[:3]), 0, 0)
        b += P(">H", 2) + P(">2IH", 0, 50, 100) + P(">2IH", 4096, 50, 100)
        b += P(">4HI2HIH", 2, 4096, 32, 0, 0, 0, 0, 2048, 3) + P(">4H", 0, 0, 0, 0) + P(">4H", 32768, 32768, 32768, 32768) + b"\0\0"
        return [(b"grdm", b + b"\0" * (-len(b) % 4))]
    return None


__all__ = ["KEYS", "parse", "build"]
