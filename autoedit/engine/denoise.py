"""Khử nhiễu 2 thang: nhiễu hạt (độ sáng) và nhiễu màu (chroma), làm việc trên ảnh Lab float32.

Nhiễu hạt — lọc chấm lẻ (trung vị có điều kiện), rồi wavelet à trous (B3-spline) + co hệ số theo hồ sơ nhiễu:
  * Đo nhiễu ngay trên ảnh: lấy các vùng phẳng (ít chi tiết ở thang thô), chia theo độ sáng và ước lượng
    độ lệch chuẩn nhiễu bằng MAD ở từng thang. Nhiễu JPEG/ISO cao thường mạnh ở vùng tối hơn vùng sáng,
    nên ngưỡng ở mỗi điểm ảnh đi theo độ sáng của điểm đó (vùng tối khử mạnh hơn, vùng sáng giữ chi tiết).
  * Hệ số được co theo năng lượng vùng lân cận 3x3 (NeighShrink): nhiễu bị bỏ, cạnh/chi tiết gần như giữ nguyên,
    và không còn các chấm li ti do hệ số nhiễu lẻ loi lọt ngưỡng.
  * Detail: hạ ngưỡng ở 2 thang mịn nhất (giữ chi tiết nhỏ). Contrast: hạ ngưỡng ở các thang thô (giữ
    tương phản cục bộ, tránh da "nhựa").
  * Các thang thô được xử lý trên ảnh thu nhỏ 1/4 rồi cộng phần sửa (mượt) trở lại -> nhanh với ảnh 24MP.

Nhiễu màu — các vệt màu lốm đốm có tần số thấp:
  * a/b được khử ở độ phân giải thấp (mắt kém nhạy với chi tiết màu), wavelet nhiều thang + ngưỡng theo
    hồ sơ nhiễu màu (đo theo độ sáng như trên).
  * Hệ số lớn (viền màu thật) được giữ nên màu không loang qua cạnh. Detail: giữ viền màu nhỏ.
    Smoothness: khử thêm các mảng màu lớn (vệt loang).
"""
from __future__ import annotations

import cv2
import numpy as np

from autoedit.engine import accel, native

_B3 = np.array([1, 4, 6, 4, 1], np.float32) / 16.0
_LEVEL_W = (1.0, 1.0, 0.85, 0.7, 0.55, 0.45)      # trọng số ngưỡng mặc định theo thang (mịn -> thô)
_NBINS = 8


def _smooth(img, j):
    """Làm mượt à trous cấp j (nhân B3 giãn 2^j)."""
    return _split(img, j)[1]


def _split(img, j):
    """-> (chi tiết thang j, phần mượt còn lại)."""
    got = None if accel.takes(img) else native.smooth(img, 2 ** j)
    if got:
        return got
    k = np.zeros(4 * 2 ** j + 1, np.float32)
    k[::2 ** j] = _B3
    soft = accel.sep_filter(img, k)
    return img - soft, soft


def _shrink_rows(d, g, sig, scale, keep, out):
    """out += d đã co (sigma tra theo g), làm từng dải cho đỡ RAM."""
    h, w = d.shape
    lut = g.sigma_lut(sig, scale)
    if native.nr_shrink(d, g.q, lut, keep, out):
        return
    n = max(32, (1 << 20) // w)
    for y in range(0, h, n):
        a, b = max(0, y - 1), min(h, y + n + 1)            # thêm một hàng mỗi bên cho trung bình 3x3
        sh = _shrink(d[a:b], lut[g.q[a:b]])[y - a:y - a + n]
        if keep:
            sh += keep * (d[y:y + n] - sh)
        out[y:y + n] += sh


def _shrink(d, t):
    """Co hệ số theo năng lượng lân cận 3x3 (NeighShrink): d·max(0, 1 − t²/E), E = trung bình d² quanh điểm.
    Cạnh/chi tiết thật có cả vùng hệ số lớn nên được giữ; một hệ số nhiễu lẻ loi vượt ngưỡng (gây chấm li ti)
    vẫn bị loại vì xung quanh nó chỉ là nhiễu."""
    r = np.square(t)
    r /= cv2.blur(np.square(d), (3, 3)) + 1e-12
    np.subtract(1.0, r, out=r)
    np.maximum(r, 0.0, out=r)
    r *= d
    return r


def _flat_mask(smooth, frac=0.5):
    """Vùng phẳng = độ dốc của ảnh đã làm mượt thấp (nửa dưới) -> nơi hệ số mịn chủ yếu là nhiễu."""
    g = np.empty_like(smooth)
    h, w = smooth.shape
    n = max(32, (1 << 20) // w)
    for y in range(0, h, n):                            # từng dải, thêm một hàng mỗi bên cho Sobel 3x3
        a, b = max(0, y - 1), min(h, y + n + 1)
        x = smooth[a:b]
        g[y:y + n] = (np.abs(cv2.Sobel(x, cv2.CV_32F, 1, 0, ksize=3)) + np.abs(cv2.Sobel(x, cv2.CV_32F, 0, 1, ksize=3)))[y - a:y - a + n]
    return g <= np.percentile(g.ravel()[::7], frac * 100)


class _Guide:
    """Độ sáng dẫn đường cho hồ sơ nhiễu, tính sẵn một lần: mẫu điểm vùng phẳng + ô sáng của chúng, và chỉ số
    lượng tử của từng điểm ảnh để tra bảng sigma nhanh."""
    Q = 64

    def __init__(self, guide, mask, lo=0.0, hi=100.0, nsample=120_000):
        flat = np.flatnonzero(mask.ravel())
        if flat.size > nsample:
            flat = flat[np.arange(nsample) * flat.size // nsample]          # rải đều, để bản Rust (noise.rs) chọn đúng các điểm này
        edges = np.linspace(lo, hi, _NBINS + 1)
        self.centers = ((edges[:-1] + edges[1:]) / 2).astype(np.float32)
        bins = np.clip(np.digitize(guide.ravel()[flat], edges) - 1, 0, _NBINS - 1)
        self.idx = flat[np.argsort(bins, kind="stable")]                    # mẫu cùng ô sáng nằm liền nhau: khỏi lọc lại ở từng thang
        self.ends = np.cumsum(np.bincount(bins, minlength=_NBINS))
        self.q = np.empty(guide.shape, np.uint8)
        n = max(32, (1 << 20) // guide.shape[1])
        for y in range(0, guide.shape[0], n):
            self.q[y:y + n] = np.clip((guide[y:y + n] - lo) * (self.Q / (hi - lo)), 0, self.Q - 1).astype(np.uint8)
        self.qc = lo + (np.arange(self.Q, dtype=np.float32) + 0.5) * ((hi - lo) / self.Q)

    def profile(self, coef):
        """sigma nhiễu tại tâm từng ô sáng (MAD của hệ số trên vùng phẳng)."""
        c = np.abs(coef.ravel()[self.idx])
        sig = np.full(_NBINS, np.nan, np.float32)
        for i, v in enumerate(np.split(c, self.ends[:-1])):
            if v.size >= 200:
                sig[i] = 1.4826 * np.median(v)
        ok = ~np.isnan(sig)
        if not ok.any():
            return np.full(_NBINS, 1.4826 * float(np.median(c)) if c.size else 0.0, np.float32)
        sig = np.interp(self.centers, self.centers[ok], sig[ok]).astype(np.float32)
        sp = np.pad(sig, 1, mode="edge")                # làm mượt nhẹ giữa các ô sáng
        return (0.25 * sp[:-2] + 0.5 * sp[1:-1] + 0.25 * sp[2:]).astype(np.float32)

    def sigma_lut(self, sig, scale=1.0):
        return (np.interp(self.qc, self.centers, sig) * scale).astype(np.float32)

    def sigma_map(self, sig, scale=1.0):
        return self.sigma_lut(sig, scale)[self.q]


def _decompose(img, levels, start=0):
    det, cur = [], img
    for j in range(start, start + levels):
        d, cur = _split(cur, j)
        det.append(d)
    return det, cur


class _Levels:
    """Như _decompose nhưng tính lần lượt từng thang khi duyệt, không giữ mọi thang cùng lúc. base: phần mượt còn lại."""

    def __init__(self, img, levels):
        self.base, self.n = img, levels

    def __iter__(self):
        for j in range(self.n):
            d, self.base = _split(self.base, j)
            yield d


def _shrink_levels(det, g, k, weights, keep, jcap, decay, prev=None):
    """Co hệ số từng thang theo hồ sơ nhiễu (g: _Guide). Từ thang jcap trở đi, sigma đo được bị chặn <= sigma
    thang trước × decay: ở thang thô, kể cả vùng "phẳng" vẫn có chi tiết thật nên MAD bị đội lên, còn nhiễu
    thì giảm dần theo thang. prev: sigma thang ngay trước (khi tiếp tục trên ảnh thu nhỏ).
    -> (tổng hệ số đã co, sigma thang cuối)."""
    out = None
    for j, d in enumerate(det):
        out = np.zeros_like(d) if out is None else out
        sig = g.profile(d)
        if prev is not None and j >= jcap:
            sig = np.minimum(sig, prev * decay)
        prev = sig
        w = weights[j] if j < len(weights) else weights[-1]
        if w <= 0 or k <= 0:
            out += d
            continue
        _shrink_rows(d, g, sig, k * w, keep, out)
    return out, prev


def _down(img, f):
    if f == 1:
        return img
    return cv2.resize(img, (max(1, img.shape[1] // f), max(1, img.shape[0] // f)), interpolation=cv2.INTER_AREA)


def _up(img, shape):
    if img.shape[:2] == shape[:2]:
        return img
    return cv2.resize(img, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


def luminance(L, amount, detail=0.5, contrast=0.0, own=False):
    """L: kênh sáng Lab (0..100) float32. amount, detail, contrast: 0..1. own: được ghi đè lên L."""
    if amount <= 0:
        return L
    work = L if own else np.array(L, np.float32)
    if native.nr_light(work, amount, detail, contrast):
        return work
    L = np.ascontiguousarray(L, np.float32)
    k = 2.6 * amount                                    # ngưỡng = k × sigma nhiễu (100 -> 2.6 sigma)
    fine = 1.35 - 0.7 * detail                          # Detail cao -> ngưỡng thang mịn thấp
    coarse = 1.0 - 0.65 * contrast                      # Contrast cao -> giữ tương phản thang thô
    w = [_LEVEL_W[0] * fine, _LEVEL_W[1] * fine, _LEVEL_W[2] * coarse, _LEVEL_W[3] * coarse, _LEVEL_W[4] * coarse]
    keep = 0.12 * (1 - amount)                          # giữ chút hạt tự nhiên khi khử nhẹ (đỡ "nhựa")
    H, W = L.shape
    soft = _smooth(L, 0)
    mask = _flat_mask(_smooth(soft, 1))
    g = _Guide(soft, mask)
    # chấm lẻ (nhiễu xung): lệch khỏi trung vị 3x3 quá vài sigma thì thay bằng trung vị — wavelet không bắt
    # được vì một chấm đơn lẻ có hệ số lớn như một chi tiết thật
    np.subtract(L, soft, out=soft)
    lut = g.sigma_lut(g.profile(soft) / 0.85, 4.5 - 1.5 * amount)
    med = cv2.medianBlur(L, 3, dst=soft)
    del soft
    L = L.copy()
    n = max(32, (1 << 20) // W)
    for y in range(0, H, n):
        x, m = L[y:y + n], med[y:y + n]
        np.copyto(x, m, where=np.abs(x - m) > lut[g.q[y:y + n]])
    del med, x, m
    det = _Levels(L, 3)                                  # 3 thang mịn ở độ phân giải gốc
    del L
    out, prev = _shrink_levels(det, g, k, w[:3], keep, 2, 0.6)
    base = det.base
    if min(H, W) >= 256:                                 # 2 thang thô trên ảnh 1/4, chỉ cộng phần sửa trở lại
        small = _down(base, 4)
        sdet, sbase = _decompose(small, 2, start=1)
        smask = _down(mask.astype(np.float32), 4) > 0.5
        fixed, _ = _shrink_levels(sdet, _Guide(small, smask), k, w[3:], keep, 0, 0.6, prev)
        out += _up(fixed + sbase - small, base.shape)
    out += base
    return out


def color(lab, amount, detail=0.5, smooth=0.5, own=False):
    """Khử nhiễu màu trên a/b (own: ghi đè, không thì trả về bản sao). lab: HxWx3 float32 (L 0..100)."""
    if amount <= 0:
        return lab
    lab = lab if own else lab.copy()
    if native.nr_colour(lab, amount, detail, smooth):
        return lab
    L = np.ascontiguousarray(lab[..., 0])
    H, W = L.shape
    f = 1                                               # ảnh rất lớn: làm ở 1/2, 1/4 (mắt kém nhạy chi tiết màu)
    while max(H, W) // (f * 2) >= 1200:
        f *= 2
    Ls = _down(L, f)
    g = _Guide(Ls, _flat_mask(_smooth(_smooth(Ls, 0), 1)))
    k = 3.0 * amount
    fine = 1.4 - 0.8 * detail                           # Detail cao -> giữ viền màu nhỏ
    w = [fine, fine, 1.0, 0.8 + 0.6 * smooth, 0.6 + 0.9 * smooth, 0.4 + 1.1 * smooth]   # Smoothness: vệt lớn
    two = min(Ls.shape) >= 256                          # thang thô (3..5) làm trên ảnh 1/4 cho nhanh
    if two:
        Lq = _down(Ls, 4)
        gq = _Guide(Lq, _flat_mask(_smooth(Lq, 0)))
    for ch in (1, 2):
        c = np.ascontiguousarray(lab[..., ch])
        cs = _down(c, f)
        det, cbase = _decompose(cs, 3 if two else 4)
        dn, prev = _shrink_levels(det, g, k, w, 0.0, 3, 0.75)
        if two:
            sm = _down(cbase, 4)
            sdet, sbase = _decompose(sm, 3, start=1)
            fixed, _ = _shrink_levels(sdet, gq, k, w[3:], 0.0, 0, 0.75, prev)
            cbase = cbase + _up(fixed + sbase - sm, cbase.shape)
        lab[..., ch] = c + _up(dn + cbase - cs, c.shape)
    return lab


_TONES = ((6, 15), (15, 25), (25, 40), (40, 60), (60, 80))      # khoảng sáng (L) để đo nhiễu riêng từng khoảng


def _measure(lab, block=24):
    """(nhiễu hạt, nhiễu màu, có phải hạt loang) đo ở các ô yên nhất, quy về độ lệch chuẩn nhiễu trắng.

    JPG ISO cao đã khử nhiễu trong máy gần như không còn hạt mịn nhưng còn hạt loang cỡ 2-4 điểm ảnh, nên đo cả hai.
    Phân biệt nhiễu với vân thật bằng tỉ lệ năng lượng thang 3 / thang 2: nhiễu 1,0-2,5 lần, vân thật càng lên thang
    thô càng lớn (2,6-4,9 lần). Đo riêng từng khoảng sáng rồi lấy trung vị: nhiễu có ở mọi khoảng (vùng tối mạnh
    hơn), còn vân thì chỉ ở một hai khoảng. Nhờ vậy vùng da cháy sáng hay nền đen kịt không làm ảnh ISO 25600 bị
    tưởng là sạch, khán đài hay lá cây không làm ảnh sạch bị tưởng là nhiễu."""
    h, w = (max(1, v // block) for v in lab.shape[:2])
    lab = lab[:h * block, :w * block]

    def cells(a):
        return cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA).ravel()
    L = np.ascontiguousarray(lab[..., 0])
    e = [np.sqrt(cells(d * d)) / n for d, n in zip(_decompose(L, 3)[0], (.889, .2, .0857))]
    c = np.sqrt(cells(sum(np.square(a - _smooth(a, 1)) for a in map(np.ascontiguousarray, (lab[..., 1], lab[..., 2]))))) / 1.2
    mid = cells(L)
    got = []
    for lo, hi in _TONES:
        ok = np.flatnonzero((mid > lo) & (mid < hi))
        if ok.size < max(12, .009 * mid.size):
            continue
        ok = ok[np.argsort(e[2][ok])[:max(12, ok.size * 15 // 100)]]
        fine, blotch, rough = (float(np.median(v[ok])) for v in e)
        sure = np.clip((2.8 - rough / max(blotch, 1e-6)) / .4, 0, 1) * np.clip((fine - .28) / .12, 0, 1) * np.clip(6 - fine, 0, 1)
        got.append((max(fine, blotch) * float(sure), float(np.median(c[ok])), blotch > fine))
    if not got:
        return 0.0, 0.0, False
    lum, col, coarse = zip(*got)
    return float(np.median(lum)), float(np.median(col)), sum(coarse) * 2 > len(coarse)


def estimate(rgb):
    """Gợi ý mức khử nhiễu (nhiễu hạt, nhiễu màu) 0..100 cho ảnh rgb 0..1 — dùng cho nút Auto."""
    if max(rgb.shape[:2]) > 1600:
        s = 1600 / max(rgb.shape[:2])
        rgb = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    sl, sc, coarse = _measure(cv2.cvtColor(np.ascontiguousarray(rgb, np.float32), cv2.COLOR_RGB2Lab))
    lum, col = _suggest(.889 * sl, sc)
    if coarse:                                          # hạt loang luôn kèm vệt màu mà thang mịn không thấy
        col = max(col, int(round(lum * .6 / 5) * 5))
    return lum, col


def estimate_array(img, side=1600):
    """Như estimate() cho ảnh uint8 cỡ gốc: đo trên vùng giữa ảnh (đúng mức nhiễu khi xem 100%)."""
    h, w = img.shape[:2]
    y, x = max(0, (h - side) // 2), max(0, (w - side) // 2)
    return estimate(img[y:y + side, x:x + side].astype(np.float32) / 255)


def estimate_file(path):
    from autoedit.engine import core
    return estimate_array(core.load_u8(path))


def smart_params(lum_est, col_est):
    """Thông số khử nhiễu thường + làm nét bù cho ảnh nhiễu nhẹ của Smart Denoise (engine/smartdn.py).

    Học từ thử nghiệm: ảnh sạch + nhiễu giống ISO cao (nhiều mức, nhiều loại ảnh), dò mọi tổ hợp, chấm bằng SSIM:
    mức tối ưu ~ 75 % mức nút Auto đo được (nhất là ảnh nhiều vân); nhiễu nặng thì giữ ít chi tiết nhỏ hơn;
    làm nét bù chỉ ở cạnh (Masking cao) để ảnh không mềm mà vùng phẳng không sần lại."""
    lum = int(round(0.75 * lum_est / 5) * 5)
    return {"nr_lum": float(lum), "nr_lum_detail": 35.0 if lum_est >= 65 else 50.0, "nr_lum_contrast": 15.0,
            "nr_color": float(col_est), "nr_color_detail": 50.0, "nr_color_smooth": 50.0,
            "sharp_amount": float(round(25 + lum * 0.3)), "sharp_radius": 1.0, "sharp_detail": 25.0,
            "sharp_masking": 65.0}


def _suggest(sl, sc):
    """sigma nhiễu sáng (đơn vị L) / độ lớn nhiễu màu (đơn vị a,b) -> mức thanh trượt 0..100."""
    lum = 70 * (1 - np.exp(-max(0.0, sl - 0.25) / 0.9))
    col = 10 + 40 * (1 - np.exp(-max(0.0, sc - 0.2) / 0.8))
    return int(round(lum / 5) * 5), int(round(col / 5) * 5)
