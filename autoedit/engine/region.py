"""Dựng riêng vùng đang nhìn ở độ phân giải gốc (preview Develop / Retouch khi phóng to).

Ở 100% màn hình chỉ thấy khoảng 1/15 ảnh 24 MP, nên chỉ cắt đúng vùng đó (kèm lề cho các phép làm mờ rộng) rồi chạy
cùng công thức với lúc xuất. Những đại lượng phải tính trên cả ảnh được đưa vào qua View: cạnh dài, mức sáng nền của
Dehaze, ngưỡng Masking của Sharpening, vị trí Vignette. Phần đứng trước chỉnh màu (retouch, ống kính, Transform, spot)
cần cả ảnh nên được tính một lần rồi giữ lại."""
from __future__ import annotations

import threading
from collections import OrderedDict

import cv2
import numpy as np

from autoedit.engine import automask, bodyshape, colorprofile, core, cropping, develop, devlocal, flicker, masking, retouch, skintone, smartdn
from autoedit.engine import raw as rawlib

LOW = 900              # cạnh dài ảnh nhỏ dùng để tính thống kê và mask
U16 = 65535 / rawlib.TOP                # bản uint16 chứa giá trị 0..TOP: ảnh RAW còn vùng sáng lớn hơn 1
_BROAD = ("clarity", "dehaze", "highlights", "shadows")


class View:
    """Thông tin toàn ảnh cho một vùng. off / size: vị trí vùng trong ảnh đã crop (ở tỉ lệ đang dựng)."""
    def __init__(self, long, ref):
        self.long, self.ref = long, ref
        self.graded = None               # ảnh nhỏ sau chỉnh màu (để vẽ mask)
        self.regions = None              # vùng AI của Masking (automask.Regions)
        self.to_low = None               # (sx, sy, ox, oy): điểm ảnh vùng -> điểm ảnh nhỏ
        self.off, self.size, self.thr = (0, 0), None, None

    def mask(self, mk, shape):
        low, (sx, sy, ox, oy) = self.graded, self.to_low
        if any(p.get("type") in automask.KINDS for p in mk.get("parts", [])):      # mép vùng AI sắc hơn cỡ LOW: vẽ ở cỡ của nó
            f = automask.SIDE / max(low.shape[:2])
            low = cv2.resize(low, None, fx=f, fy=f, interpolation=cv2.INTER_LINEAR)
            sx, sy = sx * low.shape[1] / self.graded.shape[1], sy * low.shape[0] / self.graded.shape[0]
        m = masking.raster(mk, low, self.regions)
        M = np.float64([[sx, 0, (ox + .5) * sx - .5], [0, sy, (oy + .5) * sy - .5]])
        return cv2.warpAffine(m, M, (shape[1], shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)


def to_float(a):
    """Ảnh cỡ gốc đang giữ (uint8, hoặc uint16 của Source) -> float."""
    if a.dtype == np.uint8:
        return a.astype(np.float32) * (1 / 255.0)
    return a.astype(np.float32) * (1 / U16)


def _u16(a):
    return (np.clip(a, 0, rawlib.TOP) * U16 + .5).astype(np.uint16)


def before_colour(edit):
    """Phần thiết lập đứng trước chỉnh màu; None nếu không dùng (lúc đó vùng cắt thẳng từ ảnh gốc)."""
    g = develop.get
    if not (retouch.active(edit) or flicker.changes(edit) or devlocal.geometry_active(edit) or g(edit, "spots") or g(edit, "redeye") or
            any(g(edit, k) for k in ("burn_amt", "lens_ca", "defringe_purple", "defringe_green", "lens_vig")) or bodyshape.part(edit)):
        return None
    return {k: v for k, v in edit.items() if k.startswith(("rt_", "sh_", "shape_", "lens_", "defringe_", "tr_", "up_"))
            or k in ("rotate", "spots", "redeye", "flicker", "flicker_amt", "flicker_even", "burn_amt")}


class _Memo:
    """Vài mảnh ảnh vừa hoà với bản Smart Denoise. Kéo các thanh khác (Exposure, Contrast...) thì vùng đang xem không đổi, khỏi hoà lại."""
    def __init__(self, room=32 << 20):
        self.got, self.room, self.lock = OrderedDict(), room, threading.Lock()

    def get(self, raw, clean, look, make):
        """look: những gì làm nên mảnh này ngoài hai ảnh nguồn (mức khử, nét, vân, vị trí cắt)."""
        k = id(raw), id(clean), look
        with self.lock:
            hit = self.got.get(k)
            if hit is not None and hit[0] is raw and hit[1] is clean:
                self.got.move_to_end(k)
                return hit[2]
        a = make()
        with self.lock:
            self.got[k] = raw, clean, a
            while len(self.got) > 1 and sum(g[2].nbytes for g in self.got.values()) > self.room:
                self.got.popitem(last=False)
        return a

    def clear(self):
        with self.lock:
            self.got.clear()


class _Mix:
    """Ảnh cỡ gốc hoà với bản Smart Denoise, chỉ tính ở vùng được cắt ra: kéo thanh khử nhiễu ở 100% vẫn tức thì."""
    def __init__(self, raw, clean, dn, memo=None):
        self.raw, self.clean, self.dn, self.shape, self.memo = raw, clean, dn, raw.shape, memo

    def __getitem__(self, at):
        ys, xs = at
        if self.memo is None:
            return self._cut(ys, xs)
        look = *self.dn[:-1], ys.start, ys.stop, xs.start, xs.stop
        return self.memo.get(self.raw, self.clean, look, lambda: self._cut(ys, xs))

    def _cut(self, ys, xs):
        m, x = smartdn.MARGIN, max(0, xs.start - smartdn.MARGIN)
        out = np.empty((ys.stop - ys.start, xs.stop - xs.start, 3), self.raw.dtype)

        def part(y0, y1):
            y = max(0, ys.start + y0 - m)
            cut = slice(y, ys.start + y1 + m), slice(x, xs.stop + m)
            a = smartdn.mix(self.raw[cut], self.clean[cut], *self.dn[:-1])
            out[y0:y1] = a[ys.start + y0 - y:ys.start + y1 - y, xs.start - x:xs.stop - x]
        develop.each(develop.bands(*out.shape[:2]), part)
        return out


class Source:
    """Ảnh cỡ gốc của tấm đang xem (uint8; RAW: uint16), bản đã Smart Denoise của nó, và vài bản đã qua phần "trước chỉnh màu"
    (uint16). Dùng được từ nhiều luồng."""
    def __init__(self):
        self._raw = self._clean = None
        self._pre, self._keep, self._memo = OrderedDict(), 2, _Memo()
        self._lock = threading.Lock()

    def raw(self, key):
        with self._lock:
            if self._raw is None or self._raw[0] != key:
                self._raw = self._clean = None
                self._pre.clear()
                self._memo.clear()
                p = key[0]
                self._raw = (key, _u16(rawlib.develop(p)) if rawlib.is_raw(p) else core.load_u8(p))
            return self._raw[1]

    def clean(self, file, shape):
        """Bản đã Smart Denoise ở cỡ gốc (None: file hỏng hoặc khác cỡ)."""
        with self._lock:
            if self._clean is None or self._clean[0] != file:
                try:
                    a = core.load_u8(file)
                except OSError:
                    a = None
                a = a if a is not None and a.shape == shape else None
                raw = self._raw[1] if self._raw else None
                if a is not None and raw is not None and raw.dtype == np.uint16:      # RAW: cùng kiểu, giữ vùng sáng lớn hơn 1
                    a = np.where(raw > U16, raw, _u16(to_float(a)))
                self._clean = (file, a)
            return self._clean[1]

    @staticmethod
    def _key(key, edit, auto, tkey, cam):
        pre = before_colour(edit)
        if pre is None and not auto:
            return None
        return repr((key, sorted((pre or {}).items(), key=lambda t: t[0]), automask.Regions(key[0], edit, compute=False).shape_stamp(), auto, tkey if auto else "", cam))

    def ready(self, key, edit, auto, tkey, cam):
        """Có sẵn để dựng ngay (dùng lúc đang kéo thanh)."""
        raw, edit = self._raw, develop.effective(edit)
        if raw is None or raw[0] != key:
            return False
        k, dn = self._key(key, edit, auto, tkey, cam), smartdn.key(edit, key[0])
        if dn and (self._clean is None or self._clean[0] != dn[-1]):
            return False
        return k is None or all(t in self._pre for t in ([(k, None), (k, dn[-1])] if dn else [(k, None)]))

    def geom(self, key, edit, auto, target, tkey, cfg, cam):
        """-> (ảnh cỡ gốc trước chỉnh màu, bản nhỏ float của nó, ma trận máy còn phải áp hoặc None)."""
        raw = self.raw(key)
        edit = develop.effective(edit)
        k = self._key(key, edit, auto, tkey, cam)
        dn = smartdn.key(edit, key[0])
        clean = self.clean(dn[-1], raw.shape) if dn else None
        self._keep = 2 if clean is None else 4
        img, low = self._stage(raw, None, key, k, edit, auto, target, cfg, cam)
        if clean is not None:       # bước trước chỉnh màu làm riêng cho hai bản rồi mới hoà: đổi mức khử khỏi tính lại
            img2, low2 = self._stage(clean, dn[-1], key, k, edit, auto, target, cfg, cam)
            f = max(low.shape[:2]) / max(raw.shape[:2])
            low = self._memo.get(low, low2, (*dn[:-1], f), lambda: smartdn.mix(low, low2, *dn[:-1], f=f))
            img = _Mix(img, img2, dn, self._memo)
        return img, low, cam if k is None else None

    def _stage(self, raw, name, key, k, edit, auto, target, cfg, cam):
        from autoedit.library import pipeline
        k2 = k or repr((key, "low")), name
        got = self._pre.get(k2)
        if got is None:
            if k is None:
                img = raw
            else:
                rgb = pipeline.base_auto(to_float(raw), auto, target, cfg, cam, edit)
                rgb = pipeline.before_color(rgb, edit, automask.Regions(key[0], edit, compute=False))
                img = _u16(rgb)
            s = min(1.0, LOW / max(img.shape[:2]))
            low = to_float(cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
            if k is None and cam is not None:
                low = colorprofile.apply_matrix(low, cam)
            got = self._pre[k2] = (img, low)
            while len(self._pre) > self._keep:
                self._pre.popitem(last=False)
        return got

    def clear(self):
        with self._lock:
            self._raw = self._clean = None
            self._pre.clear()
            self._memo.clear()


def _pad(edit, long):
    """Lề cần thêm quanh vùng để các phép làm mờ cho kết quả như khi dựng cả ảnh."""
    g = develop.get
    adj = [m.get("adj") or {} for m in g(edit, "masks") or []]
    p = 12
    if g(edit, "texture") or any(a.get("texture") for a in adj):
        p += long * .005
    if g(edit, "nr_color") or g(edit, "nr_lum"):
        p += 64
    if any(g(edit, k) for k in _BROAD) or any(a.get(k) for a in adj for k in _BROAD):
        p += long * .035
    return int(p)


def _threshold(img, cam, edit, f, view):
    """Ngưỡng Masking của Sharpening: lấy mẫu 12 ô rải đều cả ảnh (ở đúng tỉ lệ đang dựng)."""
    H, W = img.shape[:2]
    n = int(min(220 / f, H, W))
    out = []
    for gy in (.1, .5, .9):
        for gx in (.08, .36, .64, .92):
            y, x = int((H - n) * gy), int((W - n) * gx)
            t = _take(img, cam, x, y, x + n, y + n, f)
            L = cv2.cvtColor(develop.apply_global(t, edit, f, view), cv2.COLOR_RGB2Lab)[..., 0]
            out.append(develop.edge_strength(L)[6:-6:3, 6:-6:3].ravel())
    return float(np.percentile(np.concatenate(out), 30 + develop.get(edit, "sharp_masking") * .65))


def _take(img, cam, x0, y0, x1, y1, f):
    a = img[y0:y1, x0:x1]
    if f < 1:
        a = cv2.resize(a, (max(1, round((x1 - x0) * f)), max(1, round((y1 - y0) * f))), interpolation=cv2.INTER_AREA)
    a = to_float(a)
    return colorprofile.apply_matrix(a, cam) if cam is not None else a


def render(geom, edit, crop, rect, f=1.0, px_scale=1.0, seed=0, regions=None):
    """geom: kết quả Source.geom. rect: (u0, v0, u1, v1) trên ảnh đã crop. f: tỉ lệ dựng (1 = điểm ảnh gốc).
    regions: vùng AI của Masking.
    -> (ảnh float của vùng, rect thật sau khi làm tròn theo điểm ảnh)."""
    img, low, cam = geom
    edit = develop.effective(edit)
    H, W = img.shape[:2]
    X0, Y0, X1, Y1 = cropping.crop_box(crop, W, H)
    cw, ch = X1 - X0, Y1 - Y0
    x0, x1 = X0 + int(rect[0] * cw), min(X1, X0 + int(np.ceil(rect[2] * cw)))
    y0, y1 = Y0 + int(rect[1] * ch), min(Y1, Y0 + int(np.ceil(rect[3] * ch)))
    x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
    p = _pad(edit, max(H, W))
    px0, py0, px1, py1 = max(0, x0 - p), max(0, y0 - p), min(W, x1 + p), min(H, y1 + p)
    view = View(max(H, W) * f, low)
    rgb = _take(img, cam, px0, py0, px1, py1, f)
    fy, fx = rgb.shape[0] / (py1 - py0), rgb.shape[1] / (px1 - px0)
    thr = None
    if develop.get(edit, "sharp_amount") and develop.get(edit, "sharp_masking"):
        thr = _threshold(img, cam, edit, f, view)
    rgb = develop.apply_global(rgb, edit, f, view)
    (lift, masks), skin = masking.first(develop.get(edit, "masks")), skintone.active(edit) and regions and regions.ready("skin")
    if lift or masks or skin:
        s = View(max(low.shape[:2]), low)
        view.graded = develop.apply_global(low, edit, max(low.shape[:2]) / max(H, W), s)
        view.to_low = (low.shape[1] / W / fx, low.shape[0] / H / fy, px0 * fx, py0 * fy)
        view.regions = regions
    if lift:                               # nâng người ngược sáng: đi trước Auto trắng da, như pipeline.render_stages
        rgb = masking.apply(rgb, lift, f, view)
        view.graded = masking.apply(view.graded, lift, max(low.shape[:2]) / max(H, W), regions=regions)
    if skin:
        seen = regions.map(skintone.PART, low.shape[:2])
        lips = regions.map(skintone.LIPS, low.shape[:2]) if regions.ready("lips") else None
        fix = skintone.measure(view.graded, seen, edit, lips)
        place = 1 / W / fx, 1 / H / fy, px0 / W, py0 / H
        near = view.mask({"parts": [skintone.LIPS]}, rgb.shape) if fix is not None and fix.lips is not None else None
        rgb = skintone.apply(rgb, edit, view.mask(skintone.MASK, rgb.shape), fix, place, lips=near)
        view.graded = skintone.apply(view.graded, edit, seen, fix, lips=lips)
    if masks:
        rgb = masking.apply(rgb, masks, f, view)
    # bỏ lề, chừa vài điểm cho Sharpening
    k = 8
    ax0, ay0 = max(px0, x0 - k, X0), max(py0, y0 - k, Y0)
    ax1, ay1 = min(px1, x1 + k, X1), min(py1, y1 + k, Y1)

    def cut(a, ox, oy, l, t, r, b):
        return a[round((t - oy) * fy):max(1, round((b - oy) * fy)), round((l - ox) * fx):max(1, round((r - ox) * fx))]
    rgb = cut(rgb, px0, py0, ax0, ay0, ax1, ay1)
    view.off, view.size, view.thr = ((ax0 - X0) * fx, (ay0 - Y0) * fy), (cw * fx, ch * fy), thr
    rgb = develop.apply_output(rgb, edit, px_scale * f, seed, view)
    rgb = cut(rgb, ax0, ay0, x0, y0, x1, y1)
    return np.ascontiguousarray(rgb), ((x0 - X0) / cw, (y0 - Y0) / ch, (x1 - X0) / cw, (y1 - Y0) / ch)
