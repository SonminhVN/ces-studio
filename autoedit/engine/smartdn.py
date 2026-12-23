"""Smart Denoise: khử nhiễu tự động cho từng ảnh JPG, có phục hồi nét bằng AI cho ảnh ISO cao bị bết.

Như Denoise của Lightroom nhưng dùng cho JPG: mỗi ảnh được đo và xử lý riêng một lần (make), kết quả lưu cạnh ảnh gốc
(<thư mục ảnh>/.autoedit/denoise/). Thiết lập chỉ có hai số nên copy / sync / preset được cho mọi ảnh:
    sd_amt     Mức khử, 0..100: hoà ảnh gốc với bản đã khử (0 = tắt)
    sd_sharp   Phục hồi nét, 0..100: 50 = đúng như mô hình dựng, thấp = cạnh mềm như ảnh gốc, cao = gọn hơn nữa
Kéo hai thanh không phải chạy lại AI. Ảnh gốc trên đĩa không bao giờ bị sửa.

Cách xử lý theo mức nhiễu đo được (denoise.estimate): ảnh sạch thì để nguyên; nhiễu nhẹ thì khử nhiễu thường
(engine/denoise.py, giữ trọn chi tiết ở cỡ gốc); nhiễu nặng hoặc bết thì dùng mô hình SRVGGNetCompact (models/README.txt).
JPG ISO cao đã qua khử nhiễu trong máy: hạt mịn mất nhưng còn hạt loang cỡ 2-4 điểm ảnh, cạnh bị nhoè. Mô hình nhận
ảnh thu nhỏ 1/2 (hạt loang thành hạt mịn, đúng thứ nó được dạy để bỏ) rồi dựng lại đủ cỡ gốc với cạnh gọn. Vân thật
mà mô hình lỡ xoá (cỏ, vải, chữ nhỏ vượt hẳn mức nhiễu) được trả lại từ ảnh gốc (_keep_detail).

Mô hình chạy trên ảnh gốc chưa chỉnh: đã so với chạy sau khi khử nháy đèn, lệch trung bình 0,1-0,3 % nên kết quả như nhau.
Máy tính: onnxruntime (Windows: GPU qua DirectML), không có thì OpenCV DNN trên CPU, kết quả như nhau.
"""
from __future__ import annotations

import os
import tempfile
import threading
import zlib

import cv2
import numpy as np
from PIL import Image

from autoedit import disk, paths
from autoedit.ai import ort
from autoedit.engine import core, denoise, develop
from autoedit.engine import raw as rawlib

MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "restore_srvgg.onnx")
TILE, PAD = 288, 20                 # cạnh ô đầu vào và lề chồng (trên ảnh đã thu nhỏ 1/2)
QUALITY = 95
CLEAN, AI_FROM = 10, 35             # nhiễu đo được dưới CLEAN: để nguyên; từ AI_FROM: dùng AI
VERSION = 2                         # đổi cách xử lý thì tăng: các bản đã lưu được dựng lại
_net, _lock = None, threading.Lock()


# ------------------------------------------------------------------ mô hình
def _ort_session(gpu):
    s = ort.session(MODEL, gpu, ort.spare())
    return s and (lambda x: s.run(None, {"x": x})[0])


def _cv_net():
    n = cv2.dnn.readNetFromONNX(paths.read_model(MODEL))

    def run(x):
        n.setInput(x)
        return n.forward()
    return run


def engine(gpu=True):
    """-> (hàm chạy một ô, tên thiết bị). GPU chỉ được dùng khi chạy đúng như CPU và nhanh hơn, thử trên một ô."""
    global _net
    with _lock:
        if _net is None or _net[2] != gpu:
            try:
                f, dev = _ort_session(False), "CPU"
            except Exception:   # noqa: BLE001   chưa cài onnxruntime hoặc thiếu thư viện hệ thống
                f, dev = _cv_net(), "CPU (OpenCV)"
            if gpu:
                try:
                    g = _ort_session(True)
                    if g:
                        a, ta = _probe(f)
                        b, tb = _probe(g)
                        if tb < ta and np.abs(a - b).mean() < .01:
                            f, dev = g, "GPU (DirectML)"
                except Exception:   # noqa: BLE001   driver không chạy được: dùng CPU
                    pass
            _net = f, dev, gpu
        return _net[:2]


def device(gpu=True):
    return engine(gpu)[1]


def _probe(f):
    x = np.random.default_rng(0).random((1, 3, TILE, TILE), np.float32)
    return ort.clock(lambda: f(x))


def available():
    return os.path.isfile(MODEL)


# ------------------------------------------------------------------ dựng ảnh
def _energy(y):
    h = y - cv2.GaussianBlur(y, (0, 0), 1.2)
    return np.sqrt(cv2.GaussianBlur(h * h, (0, 0), 2.5))


def _luma(a):
    return cv2.transform(a, np.float32([[.299, .587, .114]]))


def _noise_curve(img):
    """Mức nhiễu theo độ sáng: năng lượng chi tiết mịn ở các chỗ yên của từng khoảng sáng (vùng tối nhiễu hơn vùng
    sáng 2-10 lần). -> bảng 64 mức."""
    H, W = img.shape[:2]
    n, ys, es = min(256, H, W), [], []
    for gy in np.linspace(.02, .98, 5):
        for gx in np.linspace(.02, .98, 6):
            y, x = int((H - n) * gy), int((W - n) * gx)
            a = _luma(img[y:y + n, x:x + n].astype(np.float32) / 255)
            ys.append(cv2.GaussianBlur(a, (0, 0), 3)[::3, ::3].ravel())
            es.append(_energy(a)[::3, ::3].ravel())
    q, e = (np.concatenate(ys) * 16).astype(int), np.concatenate(es)
    at, lv = [], []
    for b in range(16):
        v = e[q == b]
        if v.size >= 400:
            at.append((b + .5) / 16)
            lv.append(np.percentile(v, 30))
    if not at:
        return np.full(64, .01, np.float32)
    top = int(np.argmax([v if x < .4 else 0 for x, v in zip(at, lv)]))      # sát đen hạt bị cắt cụt nên đo ra thấp
    lv[top:] = np.minimum.accumulate(lv[top:])          # từ đó càng sáng càng ít nhiễu: ô nào cao hơn là do vân thật
    lv[:top] = [lv[top]] * top
    return np.maximum(np.interp((np.arange(64) + .5) / 64, at, lv), 2e-3).astype(np.float32)


def _keep_detail(raw, out, curve):
    """Trả lại chi tiết có thật (chữ nhỏ, vân vải, cỏ): nơi ảnh gốc có vân mịn vượt hẳn mức nhiễu mà bản AI không còn."""
    r, a = _luma(raw), _luma(out)
    er, ea = _energy(r), _energy(a)
    noise = curve[np.clip(cv2.GaussianBlur(r, (0, 0), 3) * 64, 0, 63).astype(np.uint8)]
    w = np.clip((er - np.maximum(ea, 1.7 * noise)) / (1.2 * noise), 0, 1)
    w = cv2.GaussianBlur(w * w * (3 - 2 * w), (0, 0), 1.5)
    d = r - a
    return out + (w * (d - cv2.GaussianBlur(d, (0, 0), 3)))[..., None]


def _prepare(img, level):
    """Ảnh thu nhỏ 1/2 cho mô hình, đã bớt hạt loang và vệt màu theo mức nhiễu (level: nhiễu đo được 0..100).
    Không làm bước này thì mô hình tưởng hạt loang ở nền tối là vân và vẽ nét nó lên."""
    half = cv2.resize(img, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    lab = cv2.cvtColor(half, cv2.COLOR_RGB2Lab)
    raw = lab[..., 0].copy()
    lum = denoise.luminance(raw, float(np.interp(level, (AI_FROM, 65), (.2, .5))), .5, .15)
    lab = denoise.color(lab, .6)
    dark = np.interp(np.arange(256) / 2.55, (22, 50), (1, .2)).astype(np.float32)      # vùng sáng ít nhiễu: giữ nguyên nét
    w = dark[np.clip(cv2.GaussianBlur(raw, (0, 0), 2) * 2.55, 0, 255).astype(np.uint8)]
    lab[..., 0] = raw + w * (lum - raw)
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_Lab2RGB), 0, 1)


def run(img, level=65, gpu=True, step=None):
    """img: uint8 HxWx3 -> uint8 cùng cỡ. step(tỉ lệ đã xong 0..1) -> trả True để dừng (kết quả None)."""
    H, W = img.shape[:2]
    if H % 2 or W % 2:                                  # cạnh lẻ: thêm một hàng / cột cho chia đôi khớp
        out = run(cv2.copyMakeBorder(img, 0, H % 2, 0, W % 2, cv2.BORDER_REPLICATE), level, gpu, step)
        return None if out is None else out[:H, :W]
    f, _dev = engine(gpu)
    half, curve = _prepare(img, level), _noise_curve(img)
    size = TILE - 2 * PAD
    ny, nx = -(-H // (2 * size)), -(-W // (2 * size))

    def pad(a, m):
        b = m * PAD
        return cv2.copyMakeBorder(a, b, m * size * ny - a.shape[0] + b, b, m * size * nx - a.shape[1] + b, cv2.BORDER_REPLICATE)
    half, big = pad(half, 1), pad(img, 2)
    dither = np.random.default_rng(0).normal(0, .5 / 255, (2 * TILE, 2 * TILE, 1)).astype(np.float32)     # tránh vằn ở vùng chuyển mịn
    out = np.empty_like(img)
    for i in range(ny * nx):
        if step and step(i / (ny * nx)):
            return None
        y, x = i // nx * size, i % nx * size
        r = f(np.ascontiguousarray(half[y:y + TILE, x:x + TILE].transpose(2, 0, 1))[None])[0]
        y, x, p = 2 * y, 2 * x, 2 * PAD
        r = _keep_detail(big[y:y + 2 * TILE, x:x + 2 * TILE].astype(np.float32) / 255, np.ascontiguousarray(r.transpose(1, 2, 0)), curve)
        r = np.clip((r + dither) * 255 + .5, 0, 255).astype(np.uint8)[p:-p, p:-p][:H - y, :W - x]
        out[y:y + r.shape[0], x:x + r.shape[1]] = r
    return out


# ------------------------------------------------------------------ bản đã khử nhiễu, lưu cạnh ảnh
_tags = {}
CACHE = ""                     # thư mục cache trong Cài đặt; trống = cạnh ảnh


def _names(path):
    """(thư mục ảnh, tên gắn với đúng nội dung ảnh). Ghi caption vào JPG làm file đổi cỡ, đổi giờ nhưng phần dữ liệu ảnh
    ở cuối file giữ nguyên, nên nhận dạng theo phần cuối file: khỏi phải khử lại."""
    st = os.stat(path)
    k = path, st.st_size, st.st_mtime_ns
    name = _tags.get(k)
    if name is None:
        with open(path, "rb") as f:
            f.seek(max(0, st.st_size - 65536))
            tag = zlib.crc32(f.read() + bytes([VERSION]))
        if len(_tags) > 20000:
            _tags.clear()
        name = _tags[k] = f"{os.path.basename(path)}.{tag:08x}"
    return os.path.dirname(os.path.abspath(path)), name


def use(cfg):
    """Lấy thư mục cache trong Cài đặt. Tiến trình phụ gọi ở đầu mỗi việc vì người dùng có thể vừa đổi."""
    global CACHE
    CACHE = cfg["app"].get("cache_dir") or ""


def store():
    """Thư mục riêng của app bên trong thư mục cache người dùng chọn; "" nếu cất cạnh ảnh."""
    return os.path.join(CACHE, "CES Studio Cache", "denoise") if CACHE else ""


def roots(d):
    """Nơi lưu cho ảnh trong thư mục d, thử lần lượt: thư mục cache đã chọn, cạnh ảnh; không ghi được (thẻ nhớ khoá, ổ mạng)
    thì lưu tạm trong máy."""
    key = f"{zlib.crc32(os.path.normcase(d).encode('utf-8', 'surrogatepass')):08x}"
    return [os.path.join(p, key) for p in [store()] if p] + [
        os.path.join(d, ".autoedit", "denoise"), os.path.join(tempfile.gettempdir(), "ces_studio_denoise", key)]


def find(path):
    """Bản đã khử của ảnh; "" = đã đo, ảnh sạch nên để nguyên; None = chưa chạy (hoặc ảnh gốc đã đổi)."""
    try:
        d, name = _names(path)
    except OSError:
        return None
    for root in roots(d):
        p = os.path.join(root, name)
        if os.path.isfile(p + ".jpg"):
            return p + ".jpg"
        if os.path.isfile(p + ".clean"):
            return ""
    return None


def _save(path, img):
    d, name = _names(path)
    ext = ".clean" if img is None else ".jpg"
    for root in roots(d):
        out = os.path.join(root, name + ext)
        tmp = f"{out}.{os.getpid()}.part"
        try:
            os.makedirs(root, exist_ok=True)
            if img is None:
                open(tmp, "wb").close()
            else:
                Image.fromarray(img).save(tmp, format="JPEG", quality=QUALITY, subsampling=1)
            disk.replace(tmp, out)
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            continue
        base = os.path.basename(path) + "."
        for n in os.listdir(root):                      # bản của nội dung cũ
            if n.startswith(base) and n != name + ext and len(n.split(".")[-2]) == 8 and n.count(".") == (name + ext).count("."):
                os.remove(os.path.join(root, n))
        return "" if img is None else out
    raise OSError("không ghi được bản đã khử nhiễu (ổ đĩa đầy hoặc chỉ đọc)")


def _eight(rgb):
    out = np.empty(rgb.shape, np.uint8)
    for y in range(0, len(rgb), 256):
        out[y:y + 256] = np.clip(rgb[y:y + 256], 0, 1) * 255 + .5
    return out


def make(path, gpu=True, step=None):
    """Đo và khử nhiễu một ảnh rồi lưu lại. -> như find(); None nếu bị dừng."""
    got = find(path)
    if got is not None:
        return got
    raw = _eight(core.load_image(path)[0]) if rawlib.is_raw(path) else core.load_u8(path)
    lum, col = denoise.estimate_array(raw)
    if lum < CLEAN:
        return _save(path, None)
    if lum >= AI_FROM and available():
        out = run(raw, lum, gpu, step)
        return None if out is None else _save(path, out)
    s = denoise.smart_params(lum, col)
    hold = [core.to_float(raw)]
    del raw
    out = develop.apply_global(hold.pop(), s, own=True)
    if step and step(.7):
        return None
    return _save(path, _eight(develop.apply_output(out, s, own=True)))


# ------------------------------------------------------------------ dùng trong dây chuyền dựng ảnh
def amount(edit):
    return min(1.0, max(0.0, develop.get(edit, "sd_amt") / 100.0))


def active(edit):
    return amount(edit) > 0


def key(edit, path):
    """Phần nhận dạng cho bộ nhớ đệm: (mức, nét, bản đã khử); None = ảnh không đổi."""
    a = amount(edit)
    got = find(path) if a else None
    return (a, develop.get(edit, "sd_sharp") / 100, got) if got else None


def mix(raw, clean, a, sharp=.5, f=1.0):
    """Hoà ảnh gốc và bản đã khử (cùng kiểu uint8 / uint16 / float, cùng cỡ). f: tỉ lệ của ảnh so với cỡ gốc."""
    k, s = (sharp - .5) * 2, 1.0 * f
    if abs(k) < 1e-3 or s < .3:                         # thu nhỏ nhiều thì cạnh vốn đã gọn
        return cv2.addWeighted(raw, 1 - a, clean, a, 0)
    k *= .9 if k > 0 else 1.0
    return cv2.addWeighted(cv2.addWeighted(raw, 1 - a, clean, a * (1 + k), 0, dtype=cv2.CV_32F),
                           1, cv2.GaussianBlur(clean, (0, 0), s), -a * k, 0, dtype=cv2.CV_MAKETYPE(raw_depth(raw), 3))


def raw_depth(a):
    return {np.dtype(np.uint8): cv2.CV_8U, np.dtype(np.uint16): cv2.CV_16U}.get(a.dtype, cv2.CV_32F)


def apply(rgb, path, edit, compute=False, gpu=True, load=None, own=False):
    """Áp Smart Denoise lên ảnh nền rgb (float, cỡ bất kỳ) của file path. compute: ảnh chưa chạy thì chạy ngay.
    load(file, cạnh dài): hàm đọc ảnh (để dùng bộ nhớ đệm). own: được ghi đè lên rgb."""
    a = amount(edit)
    if not a:
        return rgb
    got = make(path, gpu) if compute else find(path)
    if not got:
        return rgb
    long = max(rgb.shape[:2])
    clean = (load or core.load_rgb)(got, long)
    if clean.shape != rgb.shape:
        clean = cv2.resize(clean, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_AREA)
    with Image.open(got) as im:
        f = long / max(im.size)
    sharp, hdr = develop.get(edit, "sd_sharp") / 100, rawlib.over(rgb)
    out = rgb if own and rgb.dtype == np.float32 and rgb.flags.writeable else np.empty(rgb.shape, np.float32)
    H = rgb.shape[0]

    def part(y0, y1):
        t, b = max(0, y0 - 8), min(H, y1 + 8)               # lề cho phép làm nét của mix
        x = rgb[y0:y1]
        r = mix(edge(t, b, y0, y1), clean[t:b], a, sharp, f)[y0 - t:y1 - t]
        out[y0:y1] = r + a * np.maximum(x - 1, 0) if hdr else r      # RAW: giữ phần vùng sáng lớn hơn 1

    def edge(t, b, y0, y1):                                 # ảnh gốc của dải; phần lề không dùng tới nên để trống
        x = np.zeros((b - t,) + rgb.shape[1:], np.float32)
        x[y0 - t:y1 - t] = rgb[y0:y1]
        return x
    develop.each(develop.bands(*rgb.shape[:2]), part)
    return out
