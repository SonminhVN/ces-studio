"""Caption và thông tin ảnh (IPTC / XMP) trong file JPG, đọc được bằng Photo Mechanic, Lightroom, Photoshop, Bridge.

Chỉ thay các khối thông tin ở đầu file; dữ liệu ảnh được chép nguyên từng byte (không nén lại). Mỗi lần ghi đều ghi
cả hai chuẩn: IPTC-IIM (khối Photoshop APP13, UTF-8) và XMP (APP1). Thông tin khác có sẵn trong file được giữ lại.

    read(path) -> dict          chỉ các mục có nội dung
    embed(data, fields)         bytes -> bytes; mục "" = xoá, mục không có trong fields = giữ nguyên
    write_file(path, fields)    ghi an toàn: file tạm rồi đổi tên
    expand(text, ...)           thay biến {ngay} {gio} {file} {may} {stt}"""
from __future__ import annotations

import os
import shutil
import struct
import time
import xml.etree.ElementTree as ET
from datetime import datetime

from autoedit.engine import raw

NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "dc": "http://purl.org/dc/elements/1.1/",
      "photoshop": "http://ns.adobe.com/photoshop/1.0/", "x": "adobe:ns:meta/",
      "Iptc4xmpCore": "http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/", "xmp": "http://ns.adobe.com/xap/1.0/",
      "xmpMM": "http://ns.adobe.com/xap/1.0/mm/", "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
      "Iptc4xmpExt": "http://iptc.org/std/Iptc4xmpExt/2008-02-29/", "crs": "http://ns.adobe.com/camera-raw-settings/1.0/",
      "exif": "http://ns.adobe.com/exif/1.0/", "tiff": "http://ns.adobe.com/tiff/1.0/",
      "photomechanic": "http://ns.camerabits.com/photomechanic/1.0/"}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)

# khoá: (nhãn, dataset IIM, số byte tối đa của IIM, thuộc tính XMP, kiểu XMP)
FIELDS = {
    "caption": ("Caption", 120, 2000, "dc:description", "Alt"),
    "headline": ("Tiêu đề", 105, 256, "photoshop:Headline", ""),
    "keywords": ("Từ khoá", 25, 64, "dc:subject", "Bag"),
    "creator": ("Người chụp", 80, 32, "dc:creator", "Seq"),
    "credit": ("Nguồn ảnh", 110, 32, "photoshop:Credit", ""),
    "copyright": ("Bản quyền", 116, 128, "dc:rights", "Alt"),
    "location": ("Địa điểm", 92, 32, "Iptc4xmpCore:Location", ""),
    "city": ("Thành phố", 90, 32, "photoshop:City", ""),
    "country": ("Quốc gia", 101, 64, "photoshop:Country", ""),
}
VARS = [("{ngay}", "ngày chụp"), ("{gio}", "giờ chụp"), ("{file}", "tên file"), ("{may}", "máy ảnh"),
        ("{stt}", "số thứ tự trong các ảnh đang chọn")]
XMP_ID = b"http://ns.adobe.com/xap/1.0/\0"
PS_ID = b"Photoshop 3.0\0"
MAX_SEG = 65533
UTF8 = b"\x1b%G"


def split_keywords(text):
    out = []
    for k in str(text or "").replace(";", ",").replace("\n", ",").split(","):
        k = k.strip()
        if k and k not in out:
            out.append(k)
    return out


# ------------------------------------------------------------------ các khối đầu file JPG
def _segments(data):
    """-> ([(marker, payload)], vị trí bắt đầu SOS). Lỗi cấu trúc -> ValueError."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("không phải file JPG")
    out, i, n = [], 2, len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            raise ValueError("file JPG hỏng phần đầu")
        m = data[i + 1]
        if m == 0xFF:                    # byte đệm
            i += 1
            continue
        if m == 0xDA:
            return out, i
        size = struct.unpack(">H", data[i + 2:i + 4])[0]
        if size < 2 or i + 2 + size > n:
            break
        out.append((m, data[i + 4:i + 2 + size]))
        i += 2 + size
    raise ValueError("file JPG thiếu dữ liệu ảnh")


def _is_xmp(s):
    return s[0] == 0xE1 and s[1].startswith(XMP_ID)


def _is_ps(s):
    return s[0] == 0xED and s[1].startswith(PS_ID)


def _fix_mpf(payload, moved, grown):
    """Khối MPF (ảnh xem trước cỡ lớn của Sony, Canon...) trỏ tới ảnh phụ bằng khoảng cách tính từ chính nó."""
    base = 4
    end = "<" if payload[base:base + 2] == b"II" else ">"
    buf = bytearray(payload)
    try:
        ifd = base + struct.unpack_from(end + "I", buf, base + 4)[0]
        for k in range(struct.unpack_from(end + "H", buf, ifd)[0]):
            tag, _t, cnt, off = struct.unpack_from(end + "HHII", buf, ifd + 2 + 12 * k)
            if tag != 0xB002:
                continue
            for e in range(base + off, base + off + cnt, 16):
                size, pos = struct.unpack_from(end + "II", buf, e + 4)
                struct.pack_into(end + "II", buf, e + 4, size + (0 if pos else grown), pos + moved if pos else 0)
    except struct.error:
        return payload
    return bytes(buf)


# ------------------------------------------------------------------ IPTC-IIM
def _resources(blob):
    out, i = [], 0
    while i + 12 <= len(blob) and blob[i:i + 4] == b"8BIM":
        rid = struct.unpack(">H", blob[i + 4:i + 6])[0]
        nl = blob[i + 6] + 1
        name = blob[i + 6:i + 6 + nl + nl % 2]
        p = i + 6 + len(name)
        size = struct.unpack(">I", blob[p:p + 4])[0]
        out.append((rid, name, blob[p + 4:p + 4 + size]))
        i = p + 4 + size + size % 2
    return out


def _pack_resources(res):
    return b"".join(b"8BIM" + struct.pack(">H", rid) + name + struct.pack(">I", len(d)) + d + b"\0" * (len(d) % 2)
                    for rid, name, d in res)


def _iim(blob):
    """-> [(record, dataset, bytes)]"""
    out, i = [], 0
    while i + 5 <= len(blob) and blob[i] == 0x1C:
        rec, ds, size = blob[i + 1], blob[i + 2], struct.unpack(">H", blob[i + 3:i + 5])[0]
        i += 5
        if size & 0x8000:                 # dataset dài: số byte của độ dài nằm ngay sau
            k = size & 0x7FFF
            size = int.from_bytes(blob[i:i + k], "big")
            i += k
        out.append((rec, ds, blob[i:i + size]))
        i += size
    return out


def _text(b, utf8):
    if not utf8:
        try:
            return b.decode("utf-8")
        except UnicodeDecodeError:
            return b.decode("cp1252", "replace")
    return b.decode("utf-8", "replace")


def _cut(text, n):
    """Cắt chuỗi UTF-8 còn tối đa n byte, không cắt giữa một ký tự."""
    return text.encode("utf-8")[:n].decode("utf-8", "ignore").encode("utf-8")


def _iim_update(blob, fields):
    sets = _iim(blob)
    utf8 = any(r == 1 and d == 90 and v == UTF8 for r, d, v in sets)
    drop = {FIELDS[k][1] for k in fields}
    keep = [(r, d, v) for r, d, v in sets if not (r == 2 and (d in drop or d == 0)) and not (r == 1 and d == 90)]
    if not utf8:                          # đổi bảng mã sang UTF-8: các mục chữ khác phải đổi theo
        keep = [(r, d, _text(v, False).encode("utf-8") if r == 2 else v) for r, d, v in keep]
    new = []
    for k, val in fields.items():
        _l, ds, lim, _x, _t = FIELDS[k]
        for t in (split_keywords(val) if k == "keywords" else [val]):
            if t:
                new.append((2, ds, _cut(t.replace("\n", "\r"), lim)))
    rec1 = sorted([s for s in keep if s[0] == 1] + [(1, 90, UTF8)], key=lambda s: s[1])
    rec2 = sorted([s for s in keep if s[0] == 2] + new, key=lambda s: s[1])
    rest = [s for s in keep if s[0] not in (1, 2)]
    out = b""
    for r, d, v in rec1 + [(2, 0, b"\0\4")] + rec2 + rest:
        size = struct.pack(">H", len(v)) if len(v) < 0x8000 else struct.pack(">HI", 0x8004, len(v))
        out += bytes((0x1C, r, d)) + size + v
    return out


# ------------------------------------------------------------------ XMP
def _q(name):
    p, t = name.split(":")
    return f"{{{NS[p]}}}{t}"


def _xmp_tree(packet):
    """Cây XML của khối XMP có sẵn, hoặc cây mới nếu không có / hỏng."""
    if packet and b"<!DOCTYPE" not in packet and b"<!ENTITY" not in packet:
        a, b = packet.find(b"<x:xmpmeta"), packet.rfind(b"</x:xmpmeta>")
        try:
            root = ET.fromstring(packet[a:b + 12] if 0 <= a < b else packet.strip(b"\0 \r\n"))
            if root.find(".//" + _q("rdf:RDF")) is not None or root.tag == _q("rdf:RDF"):
                return root
        except ET.ParseError:
            pass
    root = ET.Element(_q("x:xmpmeta"))
    rdf = ET.SubElement(root, _q("rdf:RDF"))
    ET.SubElement(rdf, _q("rdf:Description"), {_q("rdf:about"): ""})
    return root


def _descs(root):
    rdf = root if root.tag == _q("rdf:RDF") else root.find(".//" + _q("rdf:RDF"))
    return rdf, rdf.findall(_q("rdf:Description"))


def _xmp_read(packet):
    out = {}
    if not packet:
        return out
    _rdf, ds = _descs(_xmp_tree(packet))
    for k, (_l, _d, _n, prop, _t) in FIELDS.items():
        for d in ds:
            el = d.find(_q(prop))
            if el is not None:
                li = [(x.text or "").strip() for x in el.iter(_q("rdf:li"))]
                v = ", ".join(x for x in li if x) if k in ("keywords", "creator") else (li[0] if li else (el.text or ""))
            else:
                v = d.get(_q(prop), "")
            if v.strip():
                out[k] = v.strip()
                break
    return out


def _xmp_update(packet, fields):
    root = _xmp_tree(packet)
    rdf, ds = _descs(root)
    if not ds:
        ds = [ET.SubElement(rdf, _q("rdf:Description"), {_q("rdf:about"): ""})]
    for k, val in fields.items():
        _l, _d, _n, prop, kind = FIELDS[k]
        for d in ds:
            d.attrib.pop(_q(prop), None)
            for el in d.findall(_q(prop)):
                d.remove(el)
        if not val:
            continue
        el = ET.SubElement(ds[0], _q(prop))
        if not kind:
            el.text = val
            continue
        box = ET.SubElement(el, _q("rdf:" + kind))
        for t in (split_keywords(val) if k == "keywords" else [val]):
            li = ET.SubElement(box, _q("rdf:li"))
            li.text = t
            if kind == "Alt":
                li.set("{http://www.w3.org/XML/1998/namespace}lang", "x-default")
    return (b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>\n' + ET.tostring(root, "utf-8")
            + b'\n<?xpacket end="w"?>')


# ------------------------------------------------------------------ dùng ở nơi khác
def parse(data):
    """Các mục có trong phần đầu file (bytes)."""
    segs, _sos = _segments(data)
    out = {}
    blob = b"".join(p[len(PS_ID):] for m, p in segs if _is_ps((m, p)))
    for rid, _n, d in _resources(blob):
        if rid != 0x0404:
            continue
        sets = _iim(d)
        utf8 = any(r == 1 and k == 90 and v == UTF8 for r, k, v in sets)
        for key, (_l, ds, *_r) in FIELDS.items():
            vals = [_text(v, utf8).replace("\r\n", "\n").replace("\r", "\n").strip("\0 ") for r, k, v in sets
                    if r == 2 and k == ds]
            vals = [v for v in vals if v]
            if vals:
                out[key] = ", ".join(vals) if key in ("keywords", "creator") else vals[0]
    out.update(_xmp_read(next((p[len(XMP_ID):] for m, p in segs if _is_xmp((m, p))), b"")))    # XMP không bị cắt ngắn
    return out


def read_head(path):
    """Phần đầu file JPG tới hết SOS (không đọc dữ liệu ảnh)."""
    with open(path, "rb") as f:
        out = f.read(2)
        while True:
            h = f.read(4)
            if len(h) < 4 or h[0] != 0xFF or h[1] == 0xDA:
                return out + h
            if h[1] == 0xFF:
                f.seek(-3, 1)
                continue
            out += h + f.read(struct.unpack(">H", h[2:])[0] - 2)


def sidecar(path):
    """File .xmp cạnh ảnh RAW (cách Lightroom, Photo Mechanic dùng): caption của RAW nằm ở đây, file RAW không bị ghi."""
    base = os.path.splitext(path)[0]
    return next((base + e for e in (".xmp", ".XMP") if os.path.isfile(base + e)), base + ".xmp")


def _read_sidecar(path):
    try:
        with open(sidecar(path), "rb") as f:
            return f.read()
    except OSError:
        return b""


def read(path):
    if raw.is_raw(path):
        return _xmp_read(_read_sidecar(path))
    try:
        return parse(read_head(path))
    except (OSError, ValueError, struct.error, IndexError):
        return {}


def embed(data, fields):
    fields = {k: str(v or "").strip() for k, v in fields.items() if k in FIELDS}
    if not fields:
        return data
    segs, sos = _segments(data)
    old_xmp = next((p[len(XMP_ID):] for m, p in segs if _is_xmp((m, p))), b"")
    res = _resources(b"".join(p[len(PS_ID):] for m, p in segs if _is_ps((m, p))))
    iim = _iim_update(next((d for r, _n, d in res if r == 0x0404), b""), fields)
    # 0x0425 = mã kiểm của khối IPTC cũ: bỏ để phần mềm khác không coi XMP và IPTC là lệch nhau
    res = [(0x0404, b"\0\0", iim)] + [r for r in res if r[0] not in (0x0404, 0x0425)]
    xmp = XMP_ID + _xmp_update(old_xmp, fields)
    if len(xmp) > MAX_SEG:
        raise ValueError("caption quá dài")
    ps = _pack_resources(res)
    step = MAX_SEG - len(PS_ID)
    new = [(0xE1, xmp)] + [(0xED, PS_ID + ps[i:i + step]) for i in range(0, len(ps), step)]
    keep = [s for s in segs if not _is_xmp(s) and not _is_ps(s)]
    at = 0
    while at < len(keep) and (keep[at][0] == 0xE0 or (keep[at][0] == 0xE1 and keep[at][1].startswith(b"Exif"))):
        at += 1
    final = keep[:at] + new + keep[at:]
    size = lambda ss: sum(len(p) + 4 for _m, p in ss)
    for i, (m, p) in enumerate(final):
        if m == 0xE2 and p.startswith(b"MPF\0"):
            j = next(k for k, s in enumerate(segs) if s[1] is p)
            moved = size(final[i + 1:]) - size(segs[j + 1:])
            final[i] = (m, _fix_mpf(p, moved, size(final) - (sos - 2)))
    return (b"\xff\xd8" + b"".join(b"\xff" + bytes((m,)) + struct.pack(">H", len(p) + 2) + p for m, p in final)
            + data[sos:])


def write_file(path, fields, tries=6):
    """Ghi vào file gốc: dựng file mới bên cạnh, đọc lại kiểm tra, rồi mới thay file cũ. -> (dung lượng, giờ sửa)
    Ảnh RAW: ghi vào file .xmp bên cạnh."""
    photo, side = path, raw.is_raw(path)
    if side:
        data, path = _read_sidecar(path), sidecar(path)
        out = _xmp_update(data, {k: str(v or "").strip() for k, v in fields.items() if k in FIELDS})
        got = _xmp_read(out)
    else:
        with open(path, "rb") as f:
            data = f.read()
        out = embed(data, fields)
        got = parse(out)
    if any(bool(got.get(k)) != bool(str(v or "").strip()) for k, v in fields.items() if k in FIELDS and k != "keywords"):
        raise ValueError("ghi thử caption không đọc lại được")
    if out != data:
        tmp = path + ".capt.part"
        try:
            with open(tmp, "wb") as f:
                f.write(out)
                f.flush()
                os.fsync(f.fileno())
            try:
                shutil.copymode(path, tmp)
            except OSError:
                pass
            for i in range(tries):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:           # Windows: file đang được phần khác của app đọc
                    if i == tries - 1:
                        raise
                    time.sleep(0.25)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    st = os.stat(photo)
    return st.st_size, st.st_mtime


def for_export(fields, es):
    """Các mục được ghi vào file xuất, theo mục Metadata của tab Export."""
    mode = es.get("metadata", "all")
    if mode == "none" or es.get("format", "jpg") != "jpg":
        return {}
    keys = ("creator", "copyright") if mode == "copyright" or es.get("strip_caption") else tuple(FIELDS)
    own = {k: es.get(s, "").strip() for k, s in (("creator", "artist"), ("copyright", "copyright"))}
    if es.get("strip_person"):
        fields = {k: v for k, v in fields.items() if k != "creator"}
    fields = {**fields, **{k: v for k, v in own.items() if v}}
    return {k: v for k, v in fields.items() if v and k in keys}


def expand(text, name="", capture=0.0, camera="", idx=1):
    if "{" not in text:
        return text
    t = datetime.fromtimestamp(capture) if capture else None
    for k, v in (("{ngay}", t.strftime("%d/%m/%Y") if t else ""), ("{gio}", t.strftime("%H:%M") if t else ""),
                 ("{file}", os.path.splitext(os.path.basename(name))[0]), ("{may}", camera), ("{stt}", str(idx))):
        text = text.replace(k, v)
    return text
