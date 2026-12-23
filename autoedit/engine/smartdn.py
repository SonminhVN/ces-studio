"""Smart Denoise: khử nhiễu tự động cho từng ảnh JPG, có phục hồi nét bằng AI cho ảnh ISO cao bị bết.

Như Denoise của Lightroom nhưng dùng cho JPG: mỗi ảnh được đo và xử lý riêng một lần (make), kết quả cất trên
đĩa (photocache.py). Thiết lập chỉ có hai số nên copy / sync / preset được cho mọi ảnh:
    sd_amt     Mức khử, 0..100: hoà ảnh gốc với bản đã khử (0 = tắt)
    sd_sharp   Phục hồi nét, 0..100: 50 = đúng như mô hình dựng, thấp = cạnh mềm như ảnh gốc, cao = gọn hơn nữa
    sd_tex     Vân mịn, 0..100: phần hạt mịn của ảnh gốc trả lại cho da và vải khỏi bệt như sáp (chỉ độ sáng, không có màu)
Kéo ba thanh không phải chạy lại AI. Ảnh gốc trên đĩa không bao giờ bị sửa.

Cách xử lý theo mức nhiễu đo được (denoise.estimate): ảnh sạch thì để nguyên; nhiễu nhẹ thì khử nhiễu thường
(engine/denoise.py, giữ trọn chi tiết ở cỡ gốc); nhiễu nặng hoặc bết thì dùng mô hình SRVGGNetCompact (models/README.txt).
JPG ISO cao đã qua khử nhiễu trong máy: hạt mịn mất nhưng còn hạt loang cỡ 2-4 điểm ảnh, cạnh bị nhoè. Mô hình nhận
ảnh thu nhỏ 1/2 (hạt loang thành hạt mịn, đúng thứ nó được dạy để bỏ) rồi dựng lại đủ cỡ gốc với cạnh gọn. Vân thật
mà mô hình lỡ xoá (cỏ, vải, chữ nhỏ vượt hẳn mức nhiễu) được trả lại từ ảnh gốc (_keep_detail).

Cho ảnh khỏi bệt (đo trên bộ ISO 25600: chuyển sắc rộng của da mất 5-15 %, hạt mịn mất một nửa, nền tối mọc đốm li ti):
_drop_specks xoá đốm do mô hình tự vẽ, _keep_color trả lại chuyển sắc rộng của ảnh gốc, còn hạt mịn trả lại lúc hoà (mix).

Mô hình chạy trên ảnh gốc chưa chỉnh: đã so với chạy sau khi khử nháy đèn, lệch trung bình 0,1-0,3 % nên kết quả như nhau.
Mô hình chạy bằng GPU (Windows, DirectML) nếu máy có và nhanh hơn CPU; trên CPU là bản viết riêng bằng Rust
(native/src/restore.rs), CPU cũ hoặc không có thư viện Rust thì onnxruntime, rồi OpenCV DNN. Kết quả như nhau.
"""
from __future__ import annotations

import os
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image

from autoedit import paths, sysmem
from autoedit.ai import onnxfile, ort
from autoedit.engine import core, denoise, develop, native, photocache
from autoedit.engine import raw as rawlib

MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "restore_srvgg.onnx")
PAD = 20                            # lề chồng giữa các ô (trên ảnh đã thu nhỏ 1/2)
EDGE = 8                            # mô hình bỏ bấy nhiêu ở mép ô; phần lề còn lại dành cho các phép làm mờ sau đó
CORE = 248                          # phần dùng được của một ô: rộng (và cao, trừ khi chạy bằng Rust)
TALL = 500                          # Rust chạy ô cao mà không tốn thêm bộ nhớ: ít lề chồng hơn
QUALITY = 95
CLEAN, AI_FROM = 10, 35             # nhiễu đo được dưới CLEAN: để nguyên; từ AI_FROM: dùng AI
VERSION = 3                         # đổi cách xử lý thì tăng: các bản đã lưu được dựng lại
_net, _lock = None, threading.Lock()


# ------------------------------------------------------------------ mô hình
STOP, PAUSE = 1, 2                  # giá trị của ctl (0 = chạy), giao diện đặt từ tiến trình khác; khớp native/src/restore.rs
# run(ô, ctl): float32 h x w x 3 (0..1) -> ảnh to gấp đôi, đã bỏ lề EDGE; None = bị bỏ giữa chừng. workers: số ô chạy cùng lúc. tall: nhận ô cao
Engine = namedtuple("Engine", "run device workers tall")


def _rust():
    """Bản viết bằng Rust, mỗi luồng một ô; None nếu máy không chạy được."""
    if native.LIB is None:
        return None
    parts = [v for k, v in onnxfile.tensors(paths.read_model(MODEL)).items() if k != "sc"]     # sc: tỉ lệ phóng, không phải trọng số
    net = native.Restore(np.concatenate(parts), (len(parts) - 5) // 3)      # lớp đầu và mỗi lớp giữa: w, bias, slope; lớp cuối: w, bias
    # dùng hết nhân (tiến trình này ưu tiên thấp hơn giao diện), trừ khi RAM ít: mỗi luồng cần thêm khoảng 30 MB
    n = min(os.cpu_count() or 1, max(2, int(sysmem.free() // 100)))
    return Engine(lambda x, ctl=None: net(x, EDGE, ctl), "CPU", n, True) if net.ok else None


def _one_by_one(f, device):
    """Mô hình tự dùng nhiều nhân (hoặc GPU): mỗi lúc một ô, trong khi luồng thứ hai hoàn thiện ô trước."""
    busy, e = threading.Lock(), 2 * EDGE

    def run(x, ctl=None):
        with busy:
            while ctl is not None and ctl.value == PAUSE:
                time.sleep(.02)
            if ctl is not None and ctl.value == STOP:
                return None
            r = f(np.ascontiguousarray(x.transpose(2, 0, 1))[None])[0]
        return np.ascontiguousarray(r[:, e:-e, e:-e].transpose(1, 2, 0))
    return Engine(run, device, 2, False)


def _onnx(gpu):
    s = ort.session(MODEL, gpu, ort.spare())
    return s and _one_by_one(lambda x: s.run(None, {"x": x})[0], "GPU (DirectML)" if gpu else "CPU")


def _opencv():
    n = cv2.dnn.readNetFromONNX(paths.read_model(MODEL))

    def f(x):
        n.setInput(x)
        return n.forward()
    return _one_by_one(f, "CPU (OpenCV)")


def _cpu():
    fast = _rust()
    if fast:
        return fast
    try:
        return _onnx(False)
    except Exception:   # noqa: BLE001   chưa cài onnxruntime hoặc thiếu thư viện hệ thống
        return _opencv()


def engine(gpu=True):
    """-> Engine. GPU chỉ được dùng khi chạy đúng như CPU và nhanh hơn, thử trên vài ô."""
    global _net
    with _lock:
        if _net is None or _net[1] != gpu:
            best = _cpu()
            if gpu and ort.has_gpu():
                try:
                    g = _onnx(True)
                    if g:
                        _probe(g)                       # lần đầu gồm cả khởi động nên không tính
                        (a, ta), (b, tb) = _probe(best), _probe(g)
                        if tb < ta and np.abs(a - b).mean() < .01:
                            best = g
                except Exception:   # noqa: BLE001   driver không chạy được: dùng CPU
                    pass
            _net = best, gpu
        return _net[0]


def device(gpu=True):
    return engine(gpu).device


def _probe(e):
    """-> (kết quả một ô, giây cho mỗi ô khi chạy hết sức)."""
    side = CORE + 2 * PAD
    x = np.random.default_rng(0).random((side, side, 3), np.float32)
    with ThreadPoolExecutor(e.workers) as ex:
        t = time.perf_counter()
        out = list(ex.map(e.run, [x] * e.workers))
        return out[0], (time.perf_counter() - t) / e.workers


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


def _smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def _drop_specks(raw, out, curve):
    """Xoá các đốm, nét li ti mô hình tự vẽ trên nền yên: nơi ảnh gốc, làm mờ cho hết hạt, không có gì nổi hơn mức nhiễu."""
    H, W = raw.shape[:2]
    r = _luma(cv2.resize(raw, (W // 2, H // 2), interpolation=cv2.INTER_AREA))
    g = cv2.GaussianBlur(r, (0, 0), 1.5)
    d = cv2.GaussianBlur(r, (0, 0), 1) - cv2.GaussianBlur(r, (0, 0), 2.5)
    e = np.sqrt(cv2.GaussianBlur(d * d, (0, 0), 2)) / curve[np.clip(g * 64, 0, 63).astype(np.uint8)]
    dark = 1 - _smooth(g, .12, .3)                      # nền tối: nhiễu nhiều nhất, cũng là chỗ mọc đốm
    calm = cv2.resize(1 - _smooth(e, .45 + .8 * dark, 1 + 1.4 * dark), (W, H), interpolation=cv2.INTER_LINEAR)
    a = _luma(out)
    return out - (calm * (a - cv2.GaussianBlur(a, (0, 0), 2.2)))[..., None]


def _keep_color(raw, out):
    """Trả lại chuyển sắc rộng (má hồng, bóng đổ, nếp vải) mà mô hình san phẳng. Loang màu cỡ nhỏ không quay lại."""
    H, W = raw.shape[:2]
    d = cv2.resize(raw - out, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    d = cv2.GaussianBlur(d - _luma(d)[..., None], (0, 0), 1.5)
    return out + cv2.resize(d, (W, H), interpolation=cv2.INTER_LINEAR)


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


def run(img, level=65, gpu=True, step=None, ctl=None):
    """img: uint8 HxWx3 -> uint8 cùng cỡ; None nếu bị dừng.
    step(tỉ lệ đã xong 0..1): gọi sau mỗi ô, trả True để dừng. ctl: số nguyên ctypes, STOP / PAUSE có tác dụng ngay giữa ô."""
    H, W = img.shape[:2]
    if H % 2 or W % 2:                                  # cạnh lẻ: thêm một hàng / cột cho chia đôi khớp
        out = run(cv2.copyMakeBorder(img, 0, H % 2, 0, W % 2, cv2.BORDER_REPLICATE), level, gpu, step, ctl)
        return None if out is None else out[:H, :W]
    e = engine(gpu)
    half, curve = _prepare(img, level), _noise_curve(img)
    h, w = H // 2, W // 2
    ny, nx = -(-h // (TALL if e.tall else CORE)), -(-w // CORE)
    ch, cw = (-(-h // ny), -(-w // nx)) if e.tall else (CORE, CORE)         # Rust: chia đều; còn lại: mô hình cần mọi ô một cỡ
    th, tw = ch + 2 * PAD, -(-(cw + 2 * PAD) // 6) * 6                      # cỡ ô kể cả lề (native.Restore cần chia hết cho 6)

    def pad(a, m):
        return cv2.copyMakeBorder(a, m * PAD, m * (ny * ch - h + PAD), m * PAD, m * ((nx - 1) * cw + tw - PAD - w), cv2.BORDER_REPLICATE)
    half, big = pad(half, 1), pad(img, 2)
    p = 2 * (PAD - EDGE)                                # lề còn lại quanh kết quả của mô hình
    dither = np.random.default_rng(0).normal(0, .5 / 255, (2 * ch, 2 * cw, 1)).astype(np.float32)     # tránh vằn ở vùng chuyển mịn
    out, stop = np.empty_like(img), threading.Event()

    def one(i):
        if stop.is_set():
            return
        y, x = i // nx * ch, i % nx * cw
        r = e.run(half[y:y + th, x:x + tw], ctl)
        if r is None:
            stop.set()
            return
        y, x, m = 2 * y, 2 * x, 2 * EDGE
        src = big[y + m:y + m + r.shape[0], x + m:x + m + r.shape[1]].astype(np.float32) / 255
        r = _keep_color(src, _drop_specks(src, _keep_detail(src, r, curve), curve))
        r = np.clip((r[p:p + 2 * ch, p:p + 2 * cw] + dither) * 255 + .5, 0, 255).astype(np.uint8)[:H - y, :W - x]
        out[y:y + r.shape[0], x:x + r.shape[1]] = r
    with ThreadPoolExecutor(e.workers) as ex:
        for n, _ in enumerate(ex.map(one, range(ny * nx))):
            if step and not stop.is_set() and step((n + 1) / (ny * nx)):
                stop.set()                              # các ô chưa chạy thoát ngay, ô đang chạy thì chạy nốt
    return None if stop.is_set() else out


# ------------------------------------------------------------------ bản đã khử nhiễu cất trên đĩa
def find(path):
    """Bản đã khử của ảnh; "" = đã đo, ảnh sạch nên để nguyên; None = chưa chạy (hoặc ảnh gốc đã đổi)."""
    p = photocache.find(path, VERSION, ".jpg", ".clean")
    return "" if p and p.endswith(".clean") else p


def _save(path, img):
    if img is None:
        photocache.save(path, VERSION, ".clean", lambda tmp: open(tmp, "wb").close(), (".jpg",))
        return ""
    return photocache.save(path, VERSION, ".jpg", lambda tmp: Image.fromarray(img).save(
        tmp, format="JPEG", quality=QUALITY, subsampling=1), (".clean",))


def _eight(rgb):
    out = np.empty(rgb.shape, np.uint8)
    for y in range(0, len(rgb), 256):
        out[y:y + 256] = np.clip(rgb[y:y + 256], 0, 1) * 255 + .5
    return out


def _measure(path):
    """-> (ảnh gốc uint8, mức nhiễu hạt, mức nhiễu màu)."""
    raw = _eight(core.load_image(path)[0]) if rawlib.is_raw(path) else core.load_u8(path)
    return raw, *denoise.estimate_array(raw)


def advise(path):
    """Thiết lập nên đặt cho ảnh, đo từ chính nó: {} nếu ảnh sạch nhiễu. Nhiễu càng nặng thì khử càng nhiều."""
    if find(path) == "":
        return {}
    lum = _measure(path)[1]
    return {} if lum < CLEAN else {"sd_amt": round(float(np.interp(lum, (CLEAN, AI_FROM, 65), (60, 75, 90)))), "sd_sharp": 50.0}


def make(path, gpu=True, step=None, ctl=None):
    """Đo và khử nhiễu một ảnh rồi lưu lại. -> như find(); None nếu bị dừng."""
    got = find(path)
    if got is not None:
        return got
    raw, lum, col = _measure(path)
    if lum < CLEAN:
        return _save(path, None)
    if lum >= AI_FROM and available():
        out = run(raw, lum, gpu, step, ctl)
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
    """Phần nhận dạng cho bộ nhớ đệm: (mức, nét, vân mịn, bản đã khử); None = ảnh không đổi."""
    a = amount(edit)
    got = find(path) if a else None
    return (a, *looks(edit), got) if got else None


def looks(edit):
    """-> (nét, vân mịn), 0..1."""
    return develop.get(edit, "sd_sharp") / 100, develop.get(edit, "sd_tex") / 100


# kiểu điểm ảnh -> (kiểu của OpenCV, giá trị của mức trắng)
DEPTH = {np.dtype(np.uint8): (cv2.CV_8U, 255.0), np.dtype(np.uint16): (cv2.CV_16U, 65535 / rawlib.TOP)}
MARGIN = 8                          # mix cần thêm bấy nhiêu điểm ảnh quanh vùng muốn lấy


def mix(raw, clean, a, sharp=.5, tex=0.0, f=1.0):
    """Hoà ảnh gốc và bản đã khử (cùng kiểu uint8 / uint16 / float, cùng cỡ). f: tỉ lệ của ảnh so với cỡ gốc."""
    k, s, t = (sharp - .5) * 2, 1.0 * f, 1.5 * f
    crisp, grain = abs(k) >= 1e-3 and s >= .3, tex > 0 and t >= .4      # thu nhỏ nhiều thì cạnh vốn đã gọn, hạt mịn đã mất
    if not crisp and not grain:
        return cv2.addWeighted(raw, 1 - a, clean, a, 0)
    depth, white = DEPTH.get(raw.dtype, (cv2.CV_32F, 1.0))
    k *= (.9 if k > 0 else 1.0) if crisp else 0.0
    out = cv2.addWeighted(raw, 1 - a, clean, a * (1 + k), 0, dtype=cv2.CV_32F)
    if crisp:
        out = cv2.addWeighted(out, 1, cv2.GaussianBlur(clean, (0, 0), s), -a * k, 0, dtype=cv2.CV_32F)
    if grain:
        y = _luma(clean.astype(np.float32))
        d = np.minimum(_luma(raw.astype(np.float32)), white) - y
        d -= cv2.GaussianBlur(d, (0, 0), t)
        d *= a * tex * (.35 + .65 * _smooth(cv2.GaussianBlur(y, (0, 0), t) / white, .06, .25))      # nền tối: ít hạt hơn
        out += d[..., None]
    if depth == cv2.CV_32F:
        return out
    return cv2.convertScaleAbs(np.maximum(out, 0)) if depth == cv2.CV_8U else (np.clip(out, 0, 65535) + .5).astype(np.uint16)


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
    look, hdr = looks(edit), rawlib.over(rgb)
    out = rgb if own and rgb.dtype == np.float32 and rgb.flags.writeable else np.empty(rgb.shape, np.float32)
    H, rows = rgb.shape[0], develop.bands(*rgb.shape[:2])
    # khi ghi đè lên rgb, dải bên cạnh có thể xong trước: cất sẵn các hàng quanh mỗi mép dải
    seam = {y: rgb[max(0, y - MARGIN):y + MARGIN].copy() for y, _ in rows}

    def part(y0, y1):
        t, b = max(0, y0 - MARGIN), min(H, y1 + MARGIN)
        x = np.concatenate([seam[y0][:y0 - t], rgb[y0:y1]] + ([seam[y1][MARGIN:]] if y1 < H else []))
        r = mix(x, clean[t:b], a, *look, f)[y0 - t:y1 - t]
        out[y0:y1] = r + a * np.maximum(x[y0 - t:y1 - t] - 1, 0) if hdr else r      # RAW: giữ phần vùng sáng lớn hơn 1
    develop.each(rows, part)
    return out
