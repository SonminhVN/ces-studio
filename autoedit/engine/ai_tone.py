"""AI Auto Tone: mô hình mở "Image-Adaptive 3D LUT" (Zeng, Cai, Li, Cao, Zhang — IEEE TPAMI 2020,
https://github.com/HuiZeng/Image-Adaptive-3DLUT, giấy phép Apache-2.0), bản sRGB huấn luyện trên bộ ảnh
MIT-Adobe FiveK (ảnh chỉnh tay của chuyên gia C).

Cách chạy: một mạng CNN nhỏ (5 lớp tích chập, xem ảnh thu về 256×256) cho ra 3 trọng số trộn 3 bảng màu 3D
(33×33×33) thành một bảng riêng cho ảnh này -> áp bảng lên ảnh = ảnh "chuyên gia chỉnh". Chạy bằng numpy /
OpenCV, không cần PyTorch. Trọng số đã đổi sang `models/lut3d_fivek.npz` (2 MB).

App KHÔNG dán thẳng ảnh của mô hình: lấy độ sáng của ảnh đó làm ĐÍCH rồi dò các thanh Exposure / Contrast /
Highlights / Shadows / Whites / Blacks (develop.auto_tone với targets=...) -> kết quả vẫn là thanh kéo sửa được.

Đích dùng (phương án "mid2", chọn sau khi so trên 2 bộ thử, xem HUONG_DAN.md): trung độ = trung bình của mô hình
và quy tắc cũ (auto_targets); điểm đen / trắng, tương phản, độ đậm màu giữ theo quy tắc cũ. Mô hình thuần học
phong cách FiveK (đen sâu, màu rất đậm) nên một mình nó lệch xa Auto của LrC.
"""
from __future__ import annotations

import os

import cv2
import numpy as np

from autoedit import paths
from autoedit.engine import ai_style, masking, native
from autoedit.engine.core import _linear_to_srgb_exact, shrink, srgb_to_linear

MODEL_FILE = "lut3d_fivek.npz"
_W = None


def available() -> bool:
    return os.path.isfile(paths.model(MODEL_FILE))


def _weights():
    global _W
    if _W is None:
        with np.load(paths.model(MODEL_FILE)) as z:
            _W = {k: z[k] for k in z.files}
    return _W


def _conv(x, w, b, stride=2, pad=1):
    """Tích chập 2D: x (C, H, W), w (O, C, k, k) -> (O, H', W')."""
    fast = native.conv(x, w, b, stride, pad)
    if fast is not None:
        return fast
    o, c, k, _ = w.shape
    if pad:
        x = np.pad(x, ((0, 0), (pad, pad), (pad, pad)))
    win = np.lib.stride_tricks.sliding_window_view(x, (k, k), axis=(1, 2))[:, ::stride, ::stride]   # C,H',W',k,k
    hh, ww = win.shape[1:3]
    cols = win.transpose(1, 2, 0, 3, 4).reshape(hh * ww, c * k * k)
    return (cols @ w.reshape(o, -1).T + b).T.reshape(o, hh, ww)


def _lrelu(x):
    return np.where(x > 0, x, 0.2 * x)


def _inorm(x, g, b, eps=1e-5):
    m = x.mean(axis=(1, 2), keepdims=True)
    v = x.var(axis=(1, 2), keepdims=True)
    return (x - m) / np.sqrt(v + eps) * g[:, None, None] + b[:, None, None]


def lut_weights(rgb) -> np.ndarray:
    """CNN của mô hình: ảnh RGB 0..1 -> 3 trọng số trộn bảng màu."""
    W = _weights()
    p = lambda i, n: W[f"cls.model.{i}.{n}"]
    x = cv2.resize(np.clip(rgb, 0, 1).astype(np.float32), (256, 256), interpolation=cv2.INTER_LINEAR)
    x = x.transpose(2, 0, 1)
    x = _inorm(_lrelu(_conv(x, p(1, "weight"), p(1, "bias"))), p(3, "weight"), p(3, "bias"))
    for c, n in ((4, 6), (7, 9), (10, 12)):
        x = _inorm(_lrelu(_conv(x, p(c, "weight"), p(c, "bias"))), p(n, "weight"), p(n, "bias"))
    x = _lrelu(_conv(x, p(13, "weight"), p(13, "bias")))
    x = _conv(x, p(16, "weight"), p(16, "bias"), stride=1, pad=0)
    return x.reshape(3)


def build_lut(rgb) -> np.ndarray:
    W = _weights()
    w = lut_weights(rgb)
    return (w[0] * W["lut0"] + w[1] * W["lut1"] + w[2] * W["lut2"]).astype(np.float32)   # (3, b, g, r)


def apply_lut(rgb, lut) -> np.ndarray:
    """Nội suy tam tuyến bảng (3, D, D, D) đánh số [kênh, b, g, r] (như trilinear.c của tác giả)."""
    fast = native.lut3d(rgb, lut)
    if fast is not None:
        return fast
    d = lut.shape[1]
    x = np.clip(rgb, 0, 1).reshape(-1, 3).astype(np.float32) * (d - 1) / 1.000001
    i0 = np.clip(np.floor(x).astype(np.int64), 0, d - 2)
    fr, fg, fb = np.split(x - i0, 3, axis=1)
    cells, at = lut.reshape(3, -1).T, i0 @ (1, d, d * d)           # bảng trải phẳng: r đổi nhanh nhất, rồi g, b

    def mix(step, f, sub):
        """Trộn hai mặt của ô theo một trục."""
        def go(o):
            a = sub(o)
            return a + (sub(o + step) - a) * f
        return go
    line = mix(1, fr, lambda o: cells.take(at + o, axis=0))
    out = mix(d * d, fb, mix(d, fg, line))(0)
    return np.clip(out, 0, 1).reshape(rgb.shape)


def enhance(rgb, side=512) -> np.ndarray:
    """Ảnh "chuyên gia chỉnh" do mô hình dựng (ở cạnh dài `side`, dùng làm đích / xem trước)."""
    small = rgb
    if max(rgb.shape[:2]) > side:
        small = _small(rgb, side)
    return apply_lut(small, build_lut(small))


def targets(cur, better=None):
    """Đích độ sáng cho ảnh `cur` (đã áp các chỉnh khác, cỡ nhỏ): trung độ = trung bình mô hình + quy tắc cũ. better: enhance(cur, 320) đã có."""
    from autoedit.engine import develop as dv
    t = dv.auto_targets(dv._tone_stats(cur))
    med = (dv._tone_stats(enhance(cur, 320) if better is None else better)["med"] + t["med"]) / 2
    return {**t, "med": float(med), "p25": float(t["p25"] + (med - t["med"]) * 0.8)}


# ------------------------------------------------------------------ đặc trưng (dùng chung cho huấn luyện + app)
FEAT_TONE = ("p01", "p05", "p10", "p25", "p50", "p75", "p90", "p95", "p99", "mean", "std", "clip_hi", "clip_lo",
             "c_mean", "c_p90", "center", "face", "face_on", "face_area")


def face_lum(L, boxes):
    """Độ sáng trung vị vùng mặt (lõi 60 % mỗi khung), có trọng số theo diện tích -> (L, tổng diện tích)."""
    h, w = L.shape
    vals, ws = [], []
    for (x, y, bw, bh) in boxes or ():
        x0, y0 = int((x + bw * 0.2) * w), int((y + bh * 0.2) * h)
        x1, y1 = int((x + bw * 0.8) * w), int((y + bh * 0.8) * h)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        vals.append(float(np.median(L[y0:y1, x0:x1])))
        ws.append(bw * bh)
    if not vals:
        return None, 0.0
    return float(np.average(vals, weights=ws)), float(sum(ws))


# phần sáng của da (trán, gò má) trên thang IRE. Album 858 ảnh đã chỉnh ưng ý: ảnh nào cũng quanh 76 (70 .. 81), trong khi độ sáng
# cả khung nhảy từ 13 tới 55 tuỳ nền. Auto Tone đo trên bản nhỏ của ảnh, ở đó điểm sáng bị trung bình với xung quanh nên mốc là 74
SKIN_IRE = 74.0
FACE_IRE = 60.0             # mức giữa của cả khuôn mặt, cùng nguồn đo
BRIGHT = 0.62               # nền tối thì cứ để tối, nhưng không vì khuôn mặt mà đẩy cả khung sáng quá mức này (ngược sáng, ban ngày)
SKIN_TOP = 90               # "phần sáng" = mức mà 90 % điểm ảnh trên mặt nằm dưới
MAIN_FACE = 0.3             # chỉ đo mặt to từ bấy nhiêu lần mặt to nhất: người ở xa, khán giả không tính


def ire(x):
    """Mức IRE (độ sáng tín hiệu 0..100) -> độ sáng L của Lab (0..1), thang dùng trong Auto Tone."""
    y = float(srgb_to_linear(np.float32(x / 100)))
    return (116 * y ** (1 / 3) - 16) / 100 if y > .008856 else 9.033 * y


def skin_lum(L, boxes):
    """Độ sáng phần sáng của da: đo riêng từng khuôn mặt chính (lõi 60 % mỗi khung) rồi lấy trung bình, để một người bị đèn chiếu gắt
    không đại diện cho tất cả. boxes không rỗng."""
    h, w = L.shape
    big = max(b[2] * b[3] for b in boxes)
    main = [b for b in boxes if b[2] * b[3] >= MAIN_FACE * big]
    tops = [np.percentile(L[int((y + bh * .2) * h):max(int((y + bh * .8) * h), int((y + bh * .2) * h) + 1),
                            int((x + bw * .2) * w):max(int((x + bw * .8) * w), int((x + bw * .2) * w) + 1)], SKIN_TOP) for x, y, bw, bh in main]
    return float(np.average(tops, weights=[b[2] * b[3] for b in main]))


def tone_vec(rgb, boxes=()):
    """Véc-tơ đặc trưng độ sáng / màu của ảnh nhỏ (FEAT_TONE)."""
    lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    L = lab[..., 0] / 100.0
    C = np.hypot(lab[..., 1], lab[..., 2]) / 100.0
    h, w = L.shape
    p = np.percentile(L, (1, 5, 10, 25, 50, 75, 90, 95, 99))
    center = float(np.median(L[h // 4:h * 3 // 4, w // 4:w * 3 // 4]))
    f, area = face_lum(L, boxes)
    return np.array(list(p) + [float(L.mean()), float(L.std()), float(np.mean(L > 0.985)), float(np.mean(L < 0.02)),
                               float(C.mean()), float(np.percentile(C, 90)), center,
                               f if f is not None else center, 1.0 if f is not None else 0.0, min(area, 1.0)],
                    np.float32)


# ------------------------------------------------------------------ bộ dự đoán phong cách CES (v2)
CES_FILE = "ai_tone_ces.npz"
_CES = None
FRAME_GAIN, FRAME_MAX = 0.7, 0.08       # kéo trung độ cả khung lên phía quy tắc đo toàn khung (70 %, tối đa 0,08)
INDOOR_TOP = 0.87                       # ảnh trong nhà: điểm sáng nhất dừng ở đây, biểu đồ lệch nhẹ sang trái
NOVEL_START, NOVEL_END = 1.0, 1.5       # khoảng cách loại cảnh: dưới 1,0 tin hẳn mô hình CES, trên 1,5 tin ít nhất
DAY = 0.42                              # một phần tư tối nhất của khung sáng cỡ này là ảnh ban ngày


class CESModel:
    """Dự đoán đích độ sáng (trung độ, vùng tối, vùng sáng, điểm trắng / đen, độ đậm màu, độ sáng mặt) mà ban
    CES sẽ chỉnh cho ảnh này. Học từ 858 ảnh CES đã chỉnh. Gộp Ridge (30 %)
    + Gradient Boosting (70 %, 500 cây / đích) trên đặc trưng độ sáng + ý kiến mô hình 3D-LUT + loại cảnh."""

    def __init__(self, d):
        self.d = d
        self.keys = [str(k) for k in d["ykeys"]]

    def novelty(self, emb):
        """Cảnh này lạ cỡ nào so với ảnh đã học: ~0,9 = điển hình (đá bóng), > 1,5 = cảnh hiếm gặp trong dữ liệu."""
        d = self.d
        if "scene_mu" not in d:
            return 1.0
        z = (np.asarray(emb, np.float32) - d["pca_mean"]) @ d["pca_comp"].T
        return float(np.sqrt((((z - d["scene_mu"]) / d["scene_sd"]) ** 2).mean()))

    def confidence(self, emb):
        """1 = tin hoàn toàn bộ dự đoán CES; giảm dần với cảnh lạ (thấp nhất 0,25)."""
        return float(np.clip((NOVEL_END - self.novelty(emb)) / (NOVEL_END - NOVEL_START), 0.25, 1.0))

    def predict(self, tone, lut, emb):
        d = self.d
        e = (np.asarray(emb, np.float32) - d["pca_mean"]) @ d["pca_comp"].T
        x = np.concatenate([tone, lut, e]).astype(np.float64)
        r = ((x - d["sc_mean"]) / d["sc_scale"]) @ d["ridge_coef"].T + d["ridge_int"]
        node = d["g_roots"].copy()                       # (số đích, số cây): duyệt mọi cây cùng lúc
        leaf, feat, thr = d["g_leaf"], d["g_feat"], d["g_thr"]
        for _ in range(64):
            done = leaf[node]
            if done.all():
                break
            go_left = x[feat[node]] <= thr[node]
            node = np.where(done, node, np.where(go_left, d["g_left"][node], d["g_right"][node]))
        g = d["g_base"] + d["g_val"][node].sum(axis=1)
        w = float(d["w_ridge"])
        return w * r + (1 - w) * g


def ces_model():
    global _CES
    if _CES is None and os.path.isfile(paths.model(CES_FILE)):
        with np.load(paths.model(CES_FILE)) as z:
            _CES = CESModel({k: z[k] for k in z.files})
    return _CES


TONE_SET = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "vibrance")


def _indoor_targets(s0, t):
    """Đích cho ảnh trong nhà: giữ dáng biểu đồ của chính ảnh, chỉ dời cho điểm sáng nhất về INDOOR_TOP. Không dùng
    trung độ đoán theo ảnh CES (học từ sân đêm nên kéo tường, sàn sáng xuống quá tối)."""
    gain = float(srgb_to_linear(np.float32(INDOOR_TOP)) / srgb_to_linear(np.float32(max(s0["p995"], 0.05))))
    gain = float(np.clip(gain, 0.6 if s0["med"] > 0.55 else 0.85, 4.0))      # cửa sổ, đèn trong khung: không vì chúng mà hạ cả ảnh
    out = {**t, "p995": INDOOR_TOP}
    for k in ("med", "p25", "p75"):
        out[k] = float(_linear_to_srgb_exact(np.float32(min(1.0, srgb_to_linear(np.float32(s0[k])) * gain))))
    return out


def analyze(rgb, base_edit=None, faces=None, model=None):
    """Nhận diện ảnh + dự đoán đích độ sáng theo phong cách CES. -> info: faces, emb, labels, pred (đích), targets (cho develop.auto_tone)..."""
    from autoedit.engine import ai_scene, colormatch, develop as dv
    base = {k: v for k, v in (base_edit or {}).items() if k not in TONE_SET}
    raw = _small(rgb)
    cur = dv.apply_global(raw, {**base, "auto": False})
    if faces is None:
        faces = ai_scene.faces(rgb)
    if ai_scene.available():
        emb, labels = ai_scene.recognize(cur)
    else:
        emb, labels = None, []
    model = model or ces_model()
    info = {"raw": raw, "base": base, "faces": list(faces or []), "emb": emb, "labels": labels}
    s0 = dv._tone_stats(cur)
    t0 = dv.auto_targets(s0)
    if model is None or not available():          # thiếu mô hình v2: đích kiểu v1 (3D-LUT + quy tắc)
        info["targets"] = targets(cur) if available() else t0
        return info
    if emb is None:
        emb = model.d["pca_mean"]
    tv = tone_vec(cur, faces)
    better = enhance(cur, 320)
    lut = tone_vec(better, faces)
    pred = dict(zip(model.keys, (float(v) for v in model.predict(tv, lut, emb))))
    info["pred"] = pred
    t = {"med": pred["med"], "p25": pred["p25"], "p75": pred["p75"], "p995": min(pred["p995"], 0.99),
         "p005": max(pred["p005"], 0.0), "spread": pred["p75"] - pred["p25"], "clip": t0["clip"],
         "hot": s0["hot"] + 0.004, "C": pred["C"] * 100.0}
    # bộ dự đoán chỉ thấy ảnh sân đêm: cảnh lạ, hoặc khung không có vùng tối (ban ngày), thì tin ít đi
    conf = min(model.confidence(emb) if info["labels"] else 1.0, float(np.clip((DAY - s0["p25"]) / 0.17, 0.25, 1.0)))
    info["confidence"] = conf
    if conf < 0.999:                        # cảnh lạ với dữ liệu CES: nghiêng về đích an toàn kiểu v1
        safe = targets(cur, better)
        for k in ("med", "p25", "p995", "p005", "spread", "C"):
            t[k] = conf * t[k] + (1 - conf) * safe[k]
        t["p75"] = t["p25"] + t["spread"]
    # đo toàn khung: bộ dự đoán hay để khung tối theo ảnh đêm đã học, quy tắc đo cả khung cho sáng hơn thì nghiêng theo
    if "indoor" in (base.get("scene"), dv.scene_of(base.get("preset"))):         # đã áp preset nhà thi đấu / trong nhà
        inside = 1.0
    else:
        inside = float(np.clip((ai_scene.indoor(emb) - 0.4) / 0.2, 0, 1)) if info["labels"] else 0.0
    info["indoor"] = inside
    by_skin = bool(info["faces"]) and tv[FEAT_TONE.index("face_on")] > 0
    # (đo sáng theo da, hoặc sân cỏ buổi tối, thì bỏ qua: nền tối cứ để tối)
    up = 0.0 if by_skin else (1 - colormatch.night_pitch(cur, colormatch.band_stats(cur))) * min(max(0.0, t0["med"] - t["med"]) * FRAME_GAIN, FRAME_MAX)
    for k, g in (("med", 1.0), ("p25", 0.7), ("p75", 1.0)):
        t[k] += up * g
    if inside:
        room = _indoor_targets(s0, t)
        t = {k: v + (room[k] - v) * inside for k, v in t.items()}
    t["spread"] = t["p75"] - t["p25"]
    if by_skin:
        t["face"] = ire(FACE_IRE)
        t["skin"], t["top"] = ire(SKIN_IRE), max(BRIGHT, s0["med"] + 0.03)
        if inside < .5 and s0["clip"] > .005:            # trời, đèn đã cháy sẵn: để trắng, kéo xuống chỉ ra màu xám
            t["clip"], t["p995"] = max(t["clip"], s0["clip"]), max(t["p995"], min(s0["p995"], 0.995))
    info["targets"] = t
    return info


# ------------------------------------------------------------------ khung đã sáng mà da còn tối: ngược sáng, tường sáng sau lưng
# Nâng cả ảnh thì nền cháy. Nâng riêng bằng mask hình người (tới 1.11.0) thì mép mask lấn ra nền thành viền sáng, áo sáng màu cháy theo.
# Nay nâng theo màu: Luminance của các kênh màu da ở Color Mixer, còn thiếu thì thêm Shadows. Không có mép nào để lộ.
LIFT_FROM = 0.05                        # da còn tối hơn mốc từ chừng này (thang L) thì mới nâng
BACKLIT = 0.48                          # giữa khung sáng từ mức này: nâng cả ảnh cho đủ sáng mặt là cháy nền
SKIN_LUM = (("lum_orange", 60.0), ("lum_red", 18.0))        # mức nâng hết cỡ
LIFT_SHADOWS = 45.0
WOODY = .25, .5                         # phần khung có màu như da mà không phải người (sàn gỗ, sân đất): nhiều tới đâu thì bớt nâng tới đó


def lift_in(masks):
    return next((m for m in masks or [] if m.get("auto") == masking.LIFT), None)


def undo(edit, mark):
    """Thiết lập trước khi Auto kéo các thanh Color Mixer ghi trong edit[mark]. Thanh nào người dùng đã kéo lại thì giữ số của họ."""
    e = dict(edit or {})
    for k, mine, final in e.pop(mark, None) or []:
        if abs(float(e.get(k, 0.0)) - final) < .5:
            e[k] = mine
    return e


def marks(before, after):
    """Ghi lại các thanh đã đổi, cho undo()."""
    return [[k, float(before.get(k, 0.0)), float(v)] for k, v in after.items() if abs(v - float(before.get(k, 0.0))) > 1e-6] or None


def _on_top(user, now, up):
    """Cộng phần nâng da `up` {thanh: mức nâng} lên số hiện có, cả hai phần tự động gộp lại không quá SKIN_LUM."""
    most = dict(SKIN_LUM)
    out = {}
    for k, d in up.items():
        have = float(now.get(k, 0.0))
        out[k] = max(have, min(have + d, float(user.get(k, 0.0)) + most[k], 100.0))
    return out


def mixer(rgb, edit, parts=("hue", "sat", "lum")):
    """Auto của Color Mixer (colormatch.auto_balance) -> các thanh cần ghi. Phần nâng da của AI Auto Tone, nếu có, được cộng lại lên trên."""
    from autoedit.engine import colormatch
    keys, plain = colormatch.hsl_keys(parts), undo(edit, "auto_lum")
    mine, got = undo(plain, "auto_mix"), colormatch.auto_balance(rgb, plain, parts)
    new = {k: float(got.get(k, 0.0)) for k in keys}
    out = {**new, "auto_mix": marks(mine, {k: float(plain.get(k, 0.0)) for k in colormatch.HSL_KEYS} | new)}
    if (edit or {}).get("auto_lum"):
        base, had = {**plain, **new}, {k for k, _mine, _final in edit["auto_lum"]}
        up = _on_top(mine, base, {k: float(edit.get(k, 0.0)) - float(plain.get(k, 0.0)) for k, _v in SKIN_LUM if k in had})
        out.update(up, auto_lum=marks(base, {**up, **{k: edit.get(k, 0.0) for k in had if k in TONE_SET}}))
    return out


def _woody(rgb, faces):
    """Phần khung (0..1) có màu như da nằm ngoài mọi người (đoán thân người từ khuôn mặt)."""
    h, s, _v = cv2.split(cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV))
    like = (h > 10) & (h < 48) & (s > .18)
    H, W = like.shape
    for x, y, w, b in faces or ():
        like[max(0, int((y - .3 * b) * H)):int((y + 8 * b) * H) + 1, max(0, int((x - 1.6 * w) * W)):int((x + 2.6 * w) * W) + 1] = False
    return float(like.mean())


def _lift(rgb, edit, faces, t):
    """Các thanh phải kéo thêm để da lên đúng mốc -> {thanh: số mới}, {} nếu da đã đủ sáng."""
    from autoedit.engine import develop as dv
    small = _small(rgb, 240)
    room = 1 - .6 * float(np.clip((_woody(small, faces) - WOODY[0]) / (WOODY[1] - WOODY[0]), 0, 1))
    mixer = {} if dv.get(edit, "bw") or "mixer" in (edit.get("off") or []) else {k: v * room for k, v in SKIN_LUM}

    def values(part, shade=0.0):
        """part, shade: 0..1 của mức nâng hết cỡ."""
        out = {k: float(np.clip(round(dv.get(edit, k) + v * part), -100, 100)) for k, v in mixer.items()}
        return out | ({"shadows": float(np.clip(round(dv.get(edit, "shadows") + LIFT_SHADOWS * shade), -100, 100))} if shade else {})

    def gap(new):
        st = dv._tone_stats(dv.apply_global(small, {**edit, **new, "auto": False}), faces)
        return (st["skin"] - t["skin"] + st["face"] - t["face"]) / 2

    def solve(f):
        """Phần nhỏ nhất đủ đưa da tới mốc; 1 nếu hết cỡ vẫn thiếu."""
        if gap(f(1.0)) < 0:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(6):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if gap(f(mid)) < 0 else (lo, mid)
        return hi
    if gap({}) > -LIFT_FROM:
        return {}
    part = solve(values) if mixer else 0.0
    if gap(values(part)) > -LIFT_FROM / 2:
        return values(part)
    return values(part, solve(lambda x: values(part, x)))


def auto_tone(rgb, base_edit=None, vibrance=True, faces=None, style=None, with_info=False, model=None, recolour=False):
    """AI Auto Tone: nhận diện ảnh -> đích độ sáng -> dò các thanh Basic -> cộng thói quen đã học của người dùng (style). Khung đã sáng mà da còn tối
    (ngược sáng): sáng của khung đặt theo cảnh, da được nâng thêm bằng Color Mixer (lum_orange, lum_red, và auto_lum để bấm lại không cộng dồn).
    recolour (FULL AUTO): đặt luôn Auto của Color Mixer, trừ khi ảnh đã có màu của preset hay của người dùng ở đó. Các thanh Basic được đo khi
    chưa kể phần Color Mixer tự động, nên có bật hay không, bấm nút nào trước cũng ra cùng một bộ số.
    with_info=True -> (thông số, info) để app hiện AI nhận ra gì; "seen" -> (thông số, số đo cho settle.py). Cả hai có thêm "own" trong thông số
    (phần thói quen đã cộng, không phải thanh kéo) và "scene" (đặc trưng cảnh) để học khi người dùng chỉnh lại: ui/develop/taste.py lấy ra."""
    from autoedit.engine import colormatch, develop as dv
    before, mixed = base_edit or {}, undo(base_edit, "auto_lum")             # mixed: còn phần Auto của Color Mixer
    base_edit = undo(mixed, "auto_mix")
    info = analyze(rgb, base_edit, faces, model)
    t, faces, lift, dark = info["targets"], info["faces"] or None, {}, False
    res = dv.auto_tone(rgb, base_edit, vibrance=vibrance, targets=t, faces=faces)
    if "skin" in t:
        st = dv._tone_stats(dv.apply_global(info["raw"], {**info["base"], **res, "auto": False}), faces)
        if st["med"] > BACKLIT and (st["skin"] - t["skin"] + st["face"] - t["face"]) / 2 < -LIFT_FROM:
            scene, s0 = {k: v for k, v in t.items() if k not in ("skin", "face", "top")}, dv._tone_stats(dv.apply_global(info["raw"], info["base"]))
            for k in ("med", "p25", "p75", "p995", "clip"):          # nền không tối đi so với ảnh gốc: trời sáng mà hạ xuống là thành xám
                scene[k] = max(t[k], s0[k])
            scene["spread"] = scene["p75"] - scene["p25"]
            res = dv.auto_tone(rgb, base_edit, vibrance=vibrance, targets=scene)
            dark = True
    own = _habit(style, info, res, vibrance)
    told = {**{k: v for k, v in res.items() if k in TONE_SET}, **{k: res.get(k, 0.0) + v for k, v in own.items()}}      # cho Auto của Color Mixer: ảnh sáng tối đúng như người dùng sẽ thấy
    if before.get("auto_lum"):                               # trả các thanh về số của người dùng trước đã
        res.update({k: float(mixed.get(k, 0.0)) for k, _mine, _final in before["auto_lum"] if k not in TONE_SET}, auto_lum=None)
    if recolour and not dv.get(base_edit, "bw") and not any(dv.get(base_edit, k) for k in colormatch.HSL_KEYS):
        new = mixer(rgb, {**base_edit, **told})
        res.update(new)
        mixed = {**mixed, **new}
    if dark:                                                 # đo khi chưa kể Color Mixer tự động, rồi cộng lên trên nó
        lift = _lift(rgb, {**base_edit, **{k: v for k, v in res.items() if k in TONE_SET}}, faces, t)
        up = _on_top(base_edit, mixed, {k: lift[k] - float(base_edit.get(k, 0.0)) for k, _v in SKIN_LUM if k in lift})
        lift = {**lift, **up}
    if lift:
        res.update(lift, auto_lum=marks({**mixed, "shadows": res.get("shadows", 0.0)}, lift))
    for k, v in own.items():                                 # thói quen của người dùng nằm trên cùng, không luật nào ở trên lấn mất
        most, had = 5.0 if k == "exposure" else 100.0, res.get(k, 0.0)
        res[k] = round(float(np.clip(had + v, -most, most)), 2)
        own[k] = round(res[k] - had, 2)                      # thanh đã chạm mức cuối thì ghi đúng phần cộng được
    if own.get("shadows") and res.get("auto_lum"):
        res["auto_lum"] = [[k, a + own["shadows"], res["shadows"]] if k == "shadows" else [k, a, b] for k, a, b in res["auto_lum"]]
    if lift_in(base_edit.get("masks")):                      # mask nâng người của bản cũ
        res["masks"] = [m for m in base_edit["masks"] if m.get("auto") != masking.LIFT]
    info["lift"], info["own"] = lift, own
    scene = "" if info["emb"] is None else ai_style.pack(info["emb"])
    if with_info == "seen":                                  # chạy cả loạt: kèm số đo để thống nhất với các tấm bên cạnh (settle.py)
        from autoedit.engine import settle
        cur = dv.apply_global(info["raw"], {**info["base"], "auto": False})
        return {**res, "own": own}, {**settle.seen(cur, np.clip(dv.apply_global(info["raw"], {**info["base"], **res, "auto": False}), 0, 1), info["faces"]), "scene": scene}
    if not with_info:
        return res
    info["scene"] = scene
    return {**res, "own": own}, info


BURN = .03, .12               # thói quen kéo sáng không được làm cháy thêm quá chừng này diện tích ảnh: lúc mới học, và thêm bao nhiêu khi đã thấy
SURE = 12                     # người dùng quyết chừng này ảnh cùng loại cảnh (họ vẫn kéo sáng ở cảnh đó thì là chủ ý)


def _habit(style, info, res, vibrance):
    """Phần thói quen đã học cộng cho ảnh này {thanh: số}. Ảnh nào cộng đủ thì cháy thêm nhiều thì cộng bớt lại."""
    from autoedit.engine import develop as dv
    if style is None or not len(style):
        return {}
    own, info["style_info"] = style.predict(info["emb"])
    if not vibrance:
        own.pop("vibrance", None)
    if not own:
        return {}

    def burnt(part):
        e = {**info["base"], **res, **{k: res.get(k, 0.0) + v * part for k, v in own.items()}, "auto": False}
        return float((dv.apply_global(info["raw"], e).min(-1) > .99).mean())
    most = burnt(0.0) + BURN[0] + BURN[1] * min(info["style_info"]["similar"] / SURE, 1.0)
    part = next((p for p in (1.0, .75, .5, .25) if burnt(p) <= most), 0.0)
    return {k: v for k, v in ((k, round(v * part, 2) if k == "exposure" else float(round(v * part))) for k, v in own.items()) if v}


def describe(info):
    """Một dòng cho người dùng: AI nhận ra gì, bao nhiêu khuôn mặt, có áp phong cách riêng không."""
    from autoedit.engine import ai_scene
    parts = []
    labs = [ai_scene.label_vi(n) for n, p in info.get("labels", []) if p >= 0.08][:2]
    if labs:
        parts.append("nhận ra: " + ", ".join(labs))
    if info.get("indoor", 0) > 0.5:
        parts.append("ảnh trong nhà: chừa vùng sáng")
    if info.get("lift"):
        up = info["lift"]
        parts.append("da còn tối: nâng " + ", ".join([f"Luminance kênh Cam {up['lum_orange']:+.0f}"] * ("lum_orange" in up) + ["Shadows"] * ("shadows" in up)))
    if info.get("confidence", 1.0) < 0.75:
        parts.append("cảnh ít gặp: chỉnh thận trọng")
    nf = len(info.get("faces") or [])
    if nf:
        parts.append(f"{nf} khuôn mặt (đo sáng theo da)")
    if info.get("own"):
        si = info["style_info"]
        parts.append(f"cộng thói quen của bạn: {ai_style.told(info['own'])} (học từ {si['n']} ảnh" + (f", {si['similar']} ảnh cùng loại cảnh" if si.get("similar") else "") + ")")
    return "AI " + " · ".join(parts) if parts else "AI Auto Tone"


def _small(rgb, side=320):
    if max(rgb.shape[:2]) <= side:
        return np.clip(rgb, 0, 1).astype(np.float32)
    return shrink(rgb, side)
