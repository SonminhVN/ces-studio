"""Ảnh RAW của mọi hãng (LibRaw qua thư viện rawpy). File RAW chỉ được đọc, không bao giờ bị ghi.

Mỗi file RAW có hai cách đọc:
- preview()  ảnh JPG máy ảnh nhúng sẵn trong file: nhẹ như mở JPG. Dùng cho lưới, xem ảnh chưa chỉnh, lọc AI, dò mặt.
- develop()  giải mã cảm biến thật, 16 bit. Dùng cho mọi nút AI Auto, xem ảnh đã chỉnh, tab Develop, Edit, Retouch và khi xuất.
Ảnh develop() được khớp tông và màu với JPG nhúng (đo riêng từng ảnh), nên chuyển từ Culling sang Develop ảnh không đổi
màu. Vùng sáng máy ảnh đã cắt mất trong JPG vẫn được giữ ở các giá trị lớn hơn 1: kéo Exposure hoặc Highlights xuống là
thấy lại (develop.apply_global xử lý phần này)."""
from __future__ import annotations

import io
import os
import struct
import threading
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image

EXTS = (".3fr", ".arw", ".cr2", ".cr3", ".crw", ".dcr", ".dng", ".erf", ".fff", ".gpr", ".iiq", ".k25", ".kdc", ".mef", ".mos",
        ".mrw", ".nef", ".nrw", ".orf", ".ori", ".pef", ".raf", ".raw", ".rw2", ".rwl", ".sr2", ".srf", ".srw", ".x3f")
_TURN = {3: Image.ROTATE_180, 5: Image.ROTATE_90, 6: Image.ROTATE_270}      # mã xoay của LibRaw
_ORIENT = {0: 1, 3: 3, 5: 8, 6: 6}                                         # -> mã xoay EXIF
JPG_KEEP, LIN_KEEP = 48 << 20, 180 << 20      # bộ nhớ giữ JPG nhúng / ảnh cảm biến nửa cỡ vừa giải mã
MATCH_SIDE, TONE_SIDE = 900, 150               # JPG nhúng nhỏ hơn: quá thô để khớp màu; chỉ khớp sáng tối, dưới cỡ sau thì thôi


def is_raw(path):
    return path.lower().endswith(EXTS)


def available():
    try:
        import rawpy
        return bool(rawpy.libraw_version)
    except ImportError:
        return False


class _Cache:
    """Giữ các bản vừa đọc, bỏ bản lâu không dùng khi vượt dung lượng. Nhiều luồng hỏi cùng một file chỉ đọc một lần."""

    def __init__(self, limit):
        self.limit, self.items, self.used = limit, OrderedDict(), 0
        self.lock, self.busy = threading.Lock(), {}

    def get(self, path, extra, make):
        st = os.stat(path)
        key = path, st.st_size, st.st_mtime_ns, extra
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key][0]
            gate = self.busy.setdefault(key, threading.Lock())
        with gate:
            with self.lock:
                if key in self.items:
                    return self.items[key][0]
            try:
                v, size = make()
            finally:
                with self.lock:
                    self.busy.pop(key, None)
            with self.lock:
                self.items[key] = v, size
                self.used += size
                while self.used > self.limit and len(self.items) > 1:
                    self.used -= self.items.popitem(last=False)[1][1]
            return v


_jpgs, _lins, _looks = _Cache(JPG_KEEP), _Cache(LIN_KEEP), _Cache(4000)


def keep(mb):
    """Đặt lại phần RAM giữ ảnh cảm biến vừa giải mã."""
    _lins.limit = mb << 20


def forget():
    """Bỏ các bản đang giữ (sắp hết RAM)."""
    for c in (_jpgs, _lins):
        with c.lock:
            c.items.clear()
            c.used = 0


# ------------------------------------------------------------------ thông tin chụp
class _Patched:
    """File RAW kiểu TIFF có chữ ký riêng (Olympus, Panasonic): đọc như TIFF thường."""

    def __init__(self, f, head):
        self.f, self.head = f, head

    def read(self, n=-1):
        at = self.f.tell()
        b = self.f.read(n)
        return self.head[at:at + len(b)] + b[max(0, len(self.head) - at):] if at < len(self.head) else b

    def seek(self, *a):
        return self.f.seek(*a)

    def tell(self):
        return self.f.tell()


def _boxes(f, end):
    """Các khối của file CR3 (ISO BMFF): (loại, vị trí nội dung, vị trí hết)."""
    while f.tell() + 8 <= end:
        at = f.tell()
        n, kind = struct.unpack(">I4s", f.read(8))
        body = at + 8
        if n == 1:
            n, body = struct.unpack(">Q", f.read(8))[0], at + 16
        if n < 8:
            return
        yield kind, body, min(end, at + n)
        f.seek(at + n)


def _cr3_exif(f, size):
    e = Image.Exif()
    for kind, a, b in _boxes(f, size):
        if kind != b"moov":
            continue
        f.seek(a)
        for k2, a2, b2 in _boxes(f, b):
            if k2 != b"uuid":
                continue
            f.seek(a2)
            if f.read(16).hex() != "85c0b687820f11e08111f4ce462b6a48":
                f.seek(b2)
                continue
            found = {}
            for k3, a3, b3 in _boxes(f, b2):
                if k3 in (b"CMT1", b"CMT2", b"CMT4"):
                    f.seek(a3)
                    found[k3] = f.read(b3 - a3)
            if b"CMT1" in found:
                e.load(found[b"CMT1"])
            for k, tag in ((b"CMT2", 0x8769), (b"CMT4", 0x8825)):
                if k in found:
                    x = Image.Exif()
                    x.load(found[k])
                    e.get_ifd(tag).update(dict(x))
            return e
    return e


def _exif(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(100)
        f.seek(0)
        if head[:15] == b"FUJIFILMCCD-RAW":
            at, n = struct.unpack(">II", head[84:92])
            f.seek(at)
            return _detached(Image.open(io.BytesIO(f.read(n))).getexif())
        if head[4:12] == b"ftypcrx ":
            return _detached(_cr3_exif(f, size))
        if head[:2] in (b"II", b"MM"):
            e = Image.Exif()
            e.load_from_fp(_Patched(f, b"II*\0" if head[:2] == b"II" else b"MM\0*"))
            return _detached(e)
    return _detached(Image.open(io.BytesIO(jpeg(path)[0])).getexif())        # hãng khác: EXIF trong JPG nhúng


def _detached(e):
    """Chép ra khỏi file để đóng file được; chỉ giữ thông tin chụp, bỏ phần riêng của file RAW."""
    out = Image.Exif()
    for k in (0x010E, 0x010F, 0x0110, 0x0112, 0x0131, 0x0132, 0x013B, 0x8298):
        if e.get(k) not in (None, ""):
            out[k] = e[k]
    for tag, drop in ((0x8769, (0x927C, 0x9286, 0xA002, 0xA003, 0xA005)), (0x8825, ())):
        try:
            src = dict(e.get_ifd(tag))
        except Exception:  # noqa: BLE001
            src = {}
        src = {k: v for k, v in src.items() if k not in drop}
        if src:
            out.get_ifd(tag).update(src)
    return out


class Header:
    """Thay cho Image.open(path) ở những chỗ chỉ cần cỡ ảnh và EXIF."""
    info: dict = {}
    n_frames = 1
    format = "RAW"

    def __init__(self, path):
        with _open(path) as r:
            self.flip = r.sizes.flip
            self.size = r.sizes.width, r.sizes.height           # cỡ chưa xoay, như Image.size của JPG
        try:
            self._ex = _exif(path)
        except Exception:  # noqa: BLE001  (thiếu / hỏng EXIF: vẫn mở được ảnh)
            self._ex = Image.Exif()
        self._ex[0x0112] = _ORIENT.get(self.flip, 1)

    def getexif(self):
        return self._ex

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def header(path):
    """Image.open(path) cho ảnh thường; Header cho RAW."""
    return Header(path) if is_raw(path) else Image.open(path)


def _open(path, whole=False):
    """whole: đọc cả file vào RAM rồi đóng ngay, để ảnh đang giải mã (vài giây) vẫn đổi tên, xoá được trên Windows."""
    if not available():
        raise OSError("Thiếu thư viện đọc ảnh RAW (rawpy). Chạy lại Cai_Dat.bat để cài.")
    import rawpy
    if not whole:
        return rawpy.imread(path)
    with open(path, "rb") as f:
        return rawpy.imread(f)


# ------------------------------------------------------------------ JPG nhúng
def jpeg(path):
    """-> (byte của JPG nhúng lớn nhất, mã xoay cần áp). File không có JPG nhúng: dựng một bản nhỏ."""
    def make():
        with _open(path) as r:
            import rawpy
            flip = r.sizes.flip
            try:
                t = r.extract_thumb()
                data = t.data
                if t.format != rawpy.ThumbFormat.JPEG:
                    data = None if max(data.shape[:2]) < 600 else _encode(data)
            except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError, NotImplementedError):
                data = None
            if data is None or max(Image.open(io.BytesIO(data)).size) < 600:
                lin = r.postprocess(half_size=True, user_flip=0, **_PARAMS)
                k = min(1.0, 2048 / max(lin.shape[:2]))
                lin = cv2.resize(lin, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
                data = _encode((np.clip(_apply(lin, _plain_look(lin)), 0, 1) * 255 + .5).astype(np.uint8))
        w, h = Image.open(io.BytesIO(data)).size
        if flip in (5, 6) and h > w:                            # máy đã xoay sẵn JPG nhúng
            flip = 0
        return (data, flip), len(data)
    return _jpgs.get(path, "", make)


def _encode(rgb):
    b = io.BytesIO()
    Image.fromarray(rgb).save(b, "JPEG", quality=92)
    return b.getvalue()


def preview(path, side=None):
    """JPG nhúng dạng ảnh PIL RGB đã xoay đúng chiều; side: chỉ giải mã vừa đủ cạnh dài này."""
    data, flip = jpeg(path)
    im = Image.open(io.BytesIO(data))
    if side and side < max(im.size):
        s = side / max(im.size)
        im.draft("RGB", (max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))))
    im = im.convert("RGB")
    return im.transpose(_TURN[flip]) if flip in _TURN else im


def full_view(path):
    """Ảnh để soi 100 %: JPG nhúng nếu đủ điểm ảnh, không thì giải mã RAW."""
    data, _flip = jpeg(path)
    if max(Image.open(io.BytesIO(data)).size) >= .8 * max(Header(path).size):
        return preview(path)
    return Image.fromarray((np.clip(develop(path), 0, 1) * 255 + .5).astype(np.uint8))


# ------------------------------------------------------------------ giải mã thật
def _params():
    try:
        import rawpy
    except ImportError:
        return {}
    return dict(use_camera_wb=True, no_auto_bright=True, output_bps=16, gamma=(1, 1), output_color=rawpy.ColorSpace.sRGB,
                highlight_mode=rawpy.HighlightMode.Blend)


_PARAMS = _params()


def linear(path, half=False):
    """Ảnh cảm biến đã nội suy màu, tuyến tính, uint16, đã xoay. half: nửa độ phân giải, nhanh hơn nhiều lần."""
    def make():
        with _open(path, True) as r:
            a = r.postprocess(half_size=half, **_PARAMS)
        return a, a.nbytes
    return _lins.get(path, "", make) if half else make()[0]


def _shrink(a, side):
    k = side / max(a.shape[:2])
    return cv2.resize(a, (max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), interpolation=cv2.INTER_AREA) if k < 1 else a


def _enc(x):
    """Tuyến tính -> sRGB, kéo dài được quá 1."""
    x = np.maximum(x, 0)
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-9), 1 / 2.4) - .055)


def _dec(y):
    y = np.maximum(y, 0)
    return np.where(y <= .04045, y / 12.92, ((y + .055) / 1.055) ** 2.4)


_X = np.concatenate([[0.0], np.geomspace(1 / 65535, 1, 400)])            # điểm đặt đường cong (thang tuyến tính)


def _film(x):
    """Đường cong kiểu máy ảnh: vùng giữa dốc hơn, vùng sáng thoải dần rồi đi tiếp quá 1 (không cắt)."""
    t = _enc(x)
    s = np.clip(t, 0, 1)
    y = t + .30 * (s * s * (3 - 2 * s) - s)
    return np.where(y > .8, .8 + (y - .8) * (1 - .35 * np.clip((y - .8) / .4, 0, 1)), y)


LUMA = np.array([.2126, .7152, .0722], np.float32)


def _plain_look(lin):
    """Không có JPG để theo: đường cong mặc định, sáng vừa phải."""
    y = _shrink(lin, 256).astype(np.float32).reshape(-1, 3) @ LUMA / 65535
    g = np.clip(.18 / max(float(np.exp(np.log(y + 1e-4).mean())), 1e-4), .5, 6)
    g = min(g, max(1.0, 1.1 / max(float(np.quantile(y, .99)), 1e-4)))
    return _table(_film(_X * g)), None


def _table(y):
    y = np.maximum.accumulate(y)
    return np.interp(np.arange(65536) / 65535, _X, y).astype(np.float32)


def _look(path):
    """(bảng tông 65536 mức, ma trận màu 3x3) để ảnh giải mã trông giống JPG máy ảnh nhúng trong file."""
    def make():
        lin = _shrink(linear(path, True), 512)
        jpg = np.asarray(preview(path, 512))
        data, _flip = jpeg(path)
        size = max(Image.open(io.BytesIO(data)).size)
        if size < TONE_SIDE:
            return _plain_look(lin), 1
        ref = _shrink(_dec(jpg.astype(np.float32) / 255).astype(np.float32), 512)
        table, m = _match(lin.astype(np.float32) / 65535, ref)
        return (table, m if size >= MATCH_SIDE else None), 1
    return _looks.get(path, "", make)


def _match(lin, ref):
    """lin: ảnh cảm biến nhỏ (tuyến tính); ref: JPG nhúng nhỏ, cũng đã về tuyến tính."""
    lin = cv2.resize(_same_frame(lin, ref), (ref.shape[1], ref.shape[0]), interpolation=cv2.INTER_AREA)
    q = np.linspace(.004, .996, 140)
    x = np.quantile(lin.reshape(-1, 3) @ LUMA, q)
    y = _enc(np.quantile(ref.reshape(-1, 3) @ LUMA, q))
    use = (y < .965) & (y > .012) & (x > 2e-5)                    # bỏ phần JPG đã cắt trắng / bệt đen
    if use.sum() < 12:
        return _plain_look((np.clip(lin, 0, 1) * 65535).astype(np.uint16))
    x, y = x[use], y[use]
    gs = np.geomspace(.25, 16, 121)                               # độ sáng chung: đường cong mặc định khớp nhất
    g = gs[int(np.argmin([np.median(np.abs(_film(x * k) - y)) for k in gs]))]
    base = _film(_X * g)
    lx, lX = np.log(x), np.log(np.maximum(_X, 1e-7))
    keep = np.concatenate([[True], np.diff(lx) > 1e-4])
    lx, d = lx[keep], (y - _film(x * g))[keep]
    grid = np.linspace(lx[0], lx[-1], 24)                         # phần lệch so với đường cong mặc định, làm trơn
    dg = cv2.GaussianBlur(np.interp(grid, lx, d).astype(np.float32).reshape(1, -1), (0, 0), 1.0, borderType=cv2.BORDER_REPLICATE)[0]
    corr = np.interp(lX, grid, dg)
    corr *= np.clip(1 - (grid[0] - lX) / 3, 0, 1)                 # ngoài khoảng đo được: tắt dần về mặc định
    corr *= np.clip(1 - (lX - grid[-1]) / 2.5, 0, 1)
    table = _table(np.maximum(base + corr, 0) * np.clip(_X / 2e-4, 0, 1))
    a = _tone(lin, table)
    small = min(a.shape[:2]) / 48                                 # so màu trên bản rất mờ: lệch vài điểm ảnh không sao
    a, b = (cv2.GaussianBlur(np.clip(v, 0, 1).astype(np.float32), (0, 0), small)[4::9, 4::9].reshape(-1, 3) for v in (a, _enc(ref)))
    ok = (a.max(1) < .93) & (b.max(1) < .93) & (a.min(1) > .03)
    if ok.sum() < 40:
        return table, None
    a, b, m = a[ok], b[ok], np.eye(3, dtype=np.float32)
    for i in range(3):                                            # mỗi hàng cộng lại bằng 1: xám vẫn là xám
        j = [k for k in range(3) if k != i]
        D, r = a[:, j] - a[:, [i]], b[:, i] - a[:, i]
        s = np.linalg.solve(D.T @ D + .02 * len(a) * .01 * np.eye(2), D.T @ r)
        s = np.clip(s, -.6, .6)
        m[i, j], m[i, i] = s, 1 - s.sum()
    return table, m


def _same_frame(a, ref):
    """Chụp ở tỉ lệ khác (16:9, 1:1...): lấy đúng phần giữa mà JPG có."""
    h, w = a.shape[:2]
    r = ref.shape[1] / ref.shape[0]
    if abs(w / h / r - 1) < .015:
        return a
    cw, ch = (round(h * r), h) if w / h > r else (w, round(w / r))
    return a[(h - ch) // 2:(h - ch) // 2 + ch, (w - cw) // 2:(w - cw) // 2 + cw]


def _tone(lin, table):
    from autoedit.engine.core import lut16
    if lin.dtype != np.uint16:
        lin = (np.clip(lin, 0, 1) * 65535 + .5).astype(np.uint16)
    return lut16(lin, table)


def _apply(lin, look):
    table, m = look
    rgb = _tone(lin, table)
    if m is not None:
        for i in range(0, len(rgb), 256):                         # từng dải cho đỡ RAM
            rgb[i:i + 256] = np.clip(cv2.transform(rgb[i:i + 256], m), 0, TOP)
    return rgb


def develop(path, side=None):
    """Ảnh RAW đã giải mã: float32 theo thang sRGB, đã xoay, giống tông JPG của máy; vùng sáng có thể lớn hơn 1."""
    look = _look(path)
    long = max(Header(path).size)
    if side and side <= long // 2:
        return _apply(_shrink(linear(path, True), side), look)
    rgb = _apply(linear(path), look)
    y = cv2.transform(rgb, LUMA.reshape(1, 3))                    # nét nền: ảnh cảm biến mềm hơn JPG của máy
    y -= cv2.GaussianBlur(y, (0, 0), .8)
    for i in range(0, len(rgb), 256):
        x = rgb[i:i + 256]
        x += np.clip(y[i:i + 256] * .6, -.06, .06)[..., None]
        np.maximum(x, 0, out=x)
    return _shrink(rgb, side) if side else rgb


# ------------------------------------------------------------------ vùng sáng lớn hơn 1
TOP = 2.0                                     # mức cao nhất giữ lại (thang sRGB; khoảng +2,4 EV so với trắng)
_TO_LIN = _dec(np.linspace(0, TOP, 65536)).astype(np.float32)


def over(rgb):
    """Ảnh có còn dữ liệu vùng sáng ngoài khoảng 0..1 không."""
    return rgb.dtype == np.float32 and rgb.size > 0 and float(rgb.max()) > 1.0005


def to_linear(rgb):
    from autoedit.engine.core import lut16
    return lut16(np.clip(rgb * (65535 / TOP) + .5, 0, 65535).astype(np.uint16), _TO_LIN)


def file_filter(label="Ảnh"):
    """Bộ lọc của hộp chọn file: JPG và mọi loại RAW."""
    return f"{label} (*.jpg *.jpeg " + " ".join("*" + e for e in EXTS) + ")"


def recover(lin, amount):
    """Kéo Highlights xuống: gom vùng sáng quá ngưỡng về lại trong khung, giữ nguyên màu. amount 0..1."""
    k = .55
    m = lin.max(axis=2)
    t = np.maximum(m - k, 0) / (1 - k)
    want = np.where(m > k, k + (1 - k) * (t / (1 + t) * 1.25), m)
    want = np.minimum(want, m)
    s = np.where(m > k, 1 + amount * (want / np.maximum(m, 1e-6) - 1), 1)
    return lin * s[..., None].astype(np.float32)
