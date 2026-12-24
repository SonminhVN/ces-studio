"""Auto màu theo ảnh mẫu: đo màu của bộ ảnh mẫu (ảnh đã chỉnh mà mình hài lòng), rồi TỰ ĐẶT các thanh chỉnh của
Develop cho ảnh hiện tại để màu gần giống: Cân bằng trắng (Temp / Tint), Color Mixer HSL (Hue / Saturation /
Luminance của 8 kênh màu) và (tuỳ chọn) Exposure.

Khác với auto màu cũ (chạy ẩn): kết quả là giá trị trên các thanh, nhìn thấy và sửa tiếp được.

Cách làm: đo trên ảnh nhỏ (~600 px), mỗi kênh màu lấy hue trung bình, độ bão hoà, độ sáng của các điểm thuộc kênh
đó (trọng số tam giác giống hệt cách Color Mixer trộn kênh). Giải lặp: đặt thanh -> dựng ảnh bằng chính engine
Develop -> đo lại -> chỉnh tiếp, nên kết quả khớp với cách app dựng ảnh thật.

Hồ sơ màu mẫu lưu ở presets/match/<tên>.json (tạo từ nhiều ảnh: lấy trung bình có trọng số)."""
from __future__ import annotations

import json
import math
import os

import cv2
import numpy as np

from autoedit import paths
from autoedit.engine import core, develop as dv

SIDE = 600                 # cạnh dài ảnh dùng để đo ảnh mẫu
SOLVE_SIDE = 420           # cạnh dài ảnh dùng khi giải (dựng thử nhiều lần)
MIN_FRAC = 0.004           # kênh màu chiếm dưới 0.4% ảnh (ở ảnh hiện tại hoặc ảnh mẫu) thì không chỉnh
LIMITS = {"hue": 40.0, "sat": 50.0, "lum": 30.0}      # giới hạn an toàn cho thanh HSL
# Mức chênh tối đa được khớp: độ hue / tỉ lệ sat / L / a* (xanh lá-tím = Tint) và b* (lam-vàng = Temp).
# Tint chặt hơn Temp: tông màu đẹp hiếm khi ám tím / xanh lá, còn ấm / lạnh thì hay gặp.
SOFT = {"hue": 8.0, "sat": 0.25, "lum": 2.5, "wb": np.array([2.5, 5.0])}
# Bảo vệ màu da: kênh Đỏ / Cam (da người) khó xoay Hue hơn (phạt ridge gấp bội) — màu da lệch là thấy ngay.
SKIN_GUARD = {"hue": [2.0, 4.0, 1, 1, 1, 1, 1, 1], "sat": [1.5, 2.0, 1, 1, 1, 1, 1, 1], "lum": [1] * 8}
CENTERS = np.array(dv.HUE_CENTERS + [360], np.float32)
DEADZONE = 1.5             # chênh trong 1,5 độ lệch chuẩn của bộ ảnh mẫu thì coi là đã đúng tông
DEFAULT_SPREAD = {"band": {"h": 3.0, "s": 0.03, "L": 2.0}, "neutral_ab": [1.0, 1.0]}


def _wrap(d):
    return (d + 180.0) % 360.0 - 180.0


def _memberships(H):
    """Trọng số (N, 8) của mỗi điểm vào 8 kênh, đúng như np.interp trong Color Mixer của engine."""
    n = len(dv.COLORS8)
    W = np.zeros((len(H), n), np.float32)
    for i in range(n):
        onehot = [0.0] * (n + 1)
        onehot[i] = 1.0
        if i == 0:
            onehot[n] = 1.0
        W[:, i] = np.interp(H, CENTERS, onehot)
    return W


def band_stats(rgb):
    """rgb float 0..1 -> {"bands": [8 x {frac, h, s, L}], "neutral_ab": [a, b], "L_median": L}."""
    rgb = np.clip(rgb.astype(np.float32), 0, 1)
    if max(rgb.shape[:2]) > SIDE:
        rgb = core.resize_long(rgb, SIDE)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).reshape(-1, 3)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab).reshape(-1, 3)
    H, S, V = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    L = lab[:, 0]
    n_all = max(1, len(H))
    ok = (S >= 0.12) & (V >= 0.08) & (V <= 0.995)
    W = _memberships(H[ok]) * S[ok, None]
    Hs, Ss, Ls = H[ok], S[ok], L[ok]
    bands = []
    for i in range(len(dv.COLORS8)):
        w = W[:, i]
        tot = float(w.sum())
        if tot < 1e-6:
            bands.append({"frac": 0.0, "h": float(dv.HUE_CENTERS[i]), "s": 0.0, "L": 0.0})
            continue
        r = np.radians(Hs)
        h = math.degrees(math.atan2(float((w * np.sin(r)).sum()), float((w * np.cos(r)).sum()))) % 360
        bands.append({"frac": tot / n_all, "h": h, "s": float((w * Ss).sum() / tot), "L": float((w * Ls).sum() / tot)})
    C = np.hypot(lab[:, 1], lab[:, 2])
    neu = (C < 12) & (L > 20) & (L < 92)
    if neu.sum() < 50:
        neu = C < np.percentile(C, 10)
    return {"bands": bands, "neutral_ab": [float(lab[neu, 1].mean()), float(lab[neu, 2].mean())],
            "L_median": float(np.median(L))}


def merge_stats(stats_list):
    """Gộp thống kê nhiều ảnh mẫu (trung bình có trọng số theo diện tích kênh; hue trung bình vòng tròn)."""
    out = {"bands": [], "neutral_ab": [0.0, 0.0], "L_median": 0.0}
    k = len(stats_list)
    for i in range(len(dv.COLORS8)):
        bs = [s["bands"][i] for s in stats_list]
        tot = sum(b["frac"] for b in bs)
        if tot <= 0:
            out["bands"].append({"frac": 0.0, "h": float(dv.HUE_CENTERS[i]), "s": 0.0, "L": 0.0})
            continue
        sx = sum(b["frac"] * math.sin(math.radians(b["h"])) for b in bs)
        cx = sum(b["frac"] * math.cos(math.radians(b["h"])) for b in bs)
        out["bands"].append({"frac": tot / k, "h": math.degrees(math.atan2(sx, cx)) % 360,
                             "s": sum(b["frac"] * b["s"] for b in bs) / tot,
                             "L": sum(b["frac"] * b["L"] for b in bs) / tot})
    out["neutral_ab"] = [sum(s["neutral_ab"][j] for s in stats_list) / k for j in (0, 1)]
    out["L_median"] = sum(s["L_median"] for s in stats_list) / k
    # Độ dao động tự nhiên giữa các ảnh mẫu (cùng một tông nhưng cảnh khác nhau): ảnh đang chỉnh nằm trong
    # khoảng này thì coi như đã đúng tông, không chỉnh (xem _deadzone).
    spread = []
    for i in range(len(dv.COLORS8)):
        mb = out["bands"][i]
        bs = [s["bands"][i] for s in stats_list if s["bands"][i]["frac"] >= MIN_FRAC]
        if len(bs) < 3:
            spread.append(dict(DEFAULT_SPREAD["band"]))
            continue
        # độ dao động "bền" (MAD x 1.4826 ~ độ lệch chuẩn nếu phân bố chuẩn): vài ảnh đặc biệt (cảnh khác,
        # biển quảng cáo...) không làm vùng chấp nhận phình to
        def mad(xs):
            return float(1.4826 * np.median(np.abs(np.asarray(xs))))
        sd = {"h": mad([_wrap(b["h"] - mb["h"]) for b in bs]), "s": mad([b["s"] - mb["s"] for b in bs]),
              "L": mad([b["L"] - mb["L"] for b in bs])}
        spread.append(sd)
    if k >= 3:
        ab = np.array([s["neutral_ab"] for s in stats_list])
        ab_sd = (1.4826 * np.median(np.abs(ab - np.median(ab, 0)), 0)).tolist()
    else:
        ab_sd = list(DEFAULT_SPREAD["neutral_ab"])
    out["spread"] = {"bands": spread, "neutral_ab": ab_sd}
    return out


def _spread(ref):
    sp = ref.get("spread")
    if not sp:            # hồ sơ đo từ 1 ảnh (hoặc bản cũ): dùng độ dao động mặc định
        return [dict(DEFAULT_SPREAD["band"]) for _ in dv.COLORS8], list(DEFAULT_SPREAD["neutral_ab"])
    return sp["bands"], sp["neutral_ab"]


def _deadzone(d, sd):
    """Bỏ phần chênh lệch nằm trong độ dao động tự nhiên của ảnh mẫu (DEADZONE x độ lệch chuẩn)."""
    z = DEADZONE * sd
    return np.sign(d) * np.maximum(0.0, np.abs(d) - z)


# ------------------------------------------------------------------ hồ sơ màu mẫu
def profile_dir(preset_dir):
    return os.path.join(preset_dir, "match")


BUILTIN_DIR = paths.asset("match")      # hồ sơ có sẵn, đi kèm app (chỉ đọc)
BUILTIN_PREFIX = "@"                   # khoá hồ sơ có sẵn: "@<tên file>"; hồ sơ người dùng: "<tên file>"


def is_builtin(key):
    return bool(key) and key.startswith(BUILTIN_PREFIX)


def _profile_path(preset_dir, key):
    if is_builtin(key):
        return os.path.join(BUILTIN_DIR, key[len(BUILTIN_PREFIX):] + ".json")
    return os.path.join(profile_dir(preset_dir), key + ".json")


def list_profiles(preset_dir, builtin=True):
    """[(khoá, tên hiển thị)]: hồ sơ có sẵn trước (tên lấy trong file), rồi hồ sơ người dùng (tên = tên file)."""
    out = []
    if builtin and os.path.isdir(BUILTIN_DIR):
        for f in sorted(os.listdir(BUILTIN_DIR)):
            if f.endswith(".json"):
                stem = f[:-5]
                try:
                    with open(os.path.join(BUILTIN_DIR, f), encoding="utf-8") as fh:
                        name = json.load(fh).get("name") or stem
                except (OSError, ValueError):
                    continue
                out.append((BUILTIN_PREFIX + stem, name))
    d = profile_dir(preset_dir)
    if os.path.isdir(d):
        out += [(f[:-5], f[:-5]) for f in sorted(os.listdir(d)) if f.endswith(".json")]
    return out


def load_profile(preset_dir, key):
    with open(_profile_path(preset_dir, key), encoding="utf-8") as f:
        return json.load(f)


def delete_profile(preset_dir, key):
    if is_builtin(key):
        raise ValueError("Hồ sơ có sẵn của app không xoá được")
    os.remove(_profile_path(preset_dir, key))


def build_profile(paths, name, preset_dir=None, progress=None):
    """Đo bộ ảnh mẫu thành hồ sơ. Lưu vào presets/match/<name>.json nếu có preset_dir."""
    stats = []
    for i, p in enumerate(paths):
        try:
            stats.append(band_stats(core.load_rgb(p, SIDE)))
        except Exception:  # noqa: BLE001  (bỏ qua file hỏng / không phải ảnh)
            pass
        if progress:
            progress(i + 1, len(paths))
    if not stats:
        raise ValueError("Không đọc được ảnh mẫu nào")
    prof = {"name": name, "n_images": len(stats), "sources": [os.path.basename(p) for p in paths][:200],
            **merge_stats(stats)}
    if preset_dir:
        os.makedirs(profile_dir(preset_dir), exist_ok=True)
        with open(os.path.join(profile_dir(preset_dir), name + ".json"), "w", encoding="utf-8") as f:
            json.dump(prof, f, ensure_ascii=False, indent=1)
    return prof


# ------------------------------------------------------------------ giải các thanh
HSL_KEYS = [f"{p}_{c}" for p in ("hue", "sat", "lum") for c in dv.COLORS8]


def _render(base, edit):
    return np.clip(dv.apply_global(base, edit), 0, 1)


def _neutral_mask(rgb):
    lab = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab).reshape(-1, 3)
    C = np.hypot(lab[:, 1], lab[:, 2])
    m = (C < 12) & (lab[:, 0] > 20) & (lab[:, 0] < 92)
    return m if m.sum() >= 50 else C < np.percentile(C, 10)


def _solve_wb(base, edit, ref_ab, ab_sd, strength=1.0, iters=4, max_step=40.0):
    """Temp / Tint sao cho màu các vùng gần trung tính giống ảnh mẫu (Newton 2 biến, đạo hàm số).

    Vùng trung tính chọn 1 lần trên ảnh chưa chỉnh rồi giữ cố định: nếu chọn lại mỗi vòng thì điểm bị ám màu
    mạnh nhất sẽ rơi khỏi vùng đo, số đo ám màu bị hụt và bộ giải đẩy Temp / Tint quá tay."""
    t0, n0 = float(dv.get(edit, "temp")), float(dv.get(edit, "tint"))
    m = _neutral_mask(_render(base, edit))

    def ab(tt, nn):
        lab = cv2.cvtColor(np.clip(_render(base, {**edit, "temp": tt, "tint": nn}), 0, 1).astype(np.float32),
                           cv2.COLOR_RGB2Lab).reshape(-1, 3)[m]
        return lab[:, 1:].mean(0)
    t, n = t0, n0
    cur = ab(t, n)
    d = _deadzone(np.array(ref_ab) - cur, np.array(ab_sd))
    target = cur + SOFT["wb"] * np.tanh(d / SOFT["wb"]) * strength      # nén mềm như HSL (ảnh mẫu khác cảnh)
    for _ in range(iters):
        err = target - cur
        if np.abs(err).max() < 0.4:
            break
        J = np.stack([(ab(t + 4, n) - cur) / 4, (ab(t, n + 4) - cur) / 4], axis=1)
        try:
            step = np.linalg.lstsq(J, err, rcond=None)[0]
        except np.linalg.LinAlgError:
            break
        step = np.clip(step, -25, 25)
        t = float(np.clip(t + step[0], max(-100, t0 - max_step), min(100, t0 + max_step)))
        n = float(np.clip(n + step[1], max(-100, n0 - max_step), min(100, n0 + max_step)))
        cur = ab(t, n)
    return round(t), round(n)


def _solve_exposure(base, edit, ref_L, iters=4):
    ev = float(dv.get(edit, "exposure"))
    for _ in range(iters):
        cur = band_stats(_render(base, {**edit, "exposure": ev}))["L_median"]
        err = ref_L - cur
        if abs(err) < 0.8:
            break
        hi = band_stats(_render(base, {**edit, "exposure": ev + 0.25}))["L_median"]
        slope = (hi - cur) / 0.25
        if slope <= 0.5:
            break
        ev = float(np.clip(ev + np.clip(err / slope, -0.7, 0.7), -2.5, 2.5))
    return round(ev, 2)


def _track(rgb):
    """Chọn tập điểm có màu từ ảnh CHƯA chỉnh HSL và trọng số kênh của chúng.
    Các vòng sau đo lại đúng các điểm đó (điểm ảnh đổi kênh khi xoay hue không làm số đo nhảy)."""
    hsv = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV).reshape(-1, 3)
    ok = (hsv[:, 1] >= 0.12) & (hsv[:, 2] >= 0.08) & (hsv[:, 2] <= 0.995)
    M = _memberships(hsv[ok, 0])
    S = hsv[ok, 1]
    return ok, M, S, max(1, len(hsv))


def _tracked_stats(rgb, ok, W, n_all):
    rgb = np.clip(rgb, 0, 1).astype(np.float32)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).reshape(-1, 3)[ok]
    L = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab).reshape(-1, 3)[ok, 0]
    r = np.radians(hsv[:, 0])
    sin, cos = np.sin(r), np.cos(r)
    tot = W.sum(0)
    out = []
    for i in range(W.shape[1]):
        w, t = W[:, i], float(tot[i])
        if t < 1e-6:
            out.append({"frac": 0.0, "h": 0.0, "s": 0.0, "L": 0.0})
            continue
        h = math.degrees(math.atan2(float(w @ sin), float(w @ cos))) % 360
        out.append({"frac": t / n_all, "h": h, "s": float(w @ hsv[:, 1]) / t, "L": float(w @ L) / t})
    return out


# Phạt độ lớn thanh (ridge): kênh nào ảnh gần như không có thì thanh của nó đứng yên ở 0
# thay vì bị đẩy lung tung để bù cho kênh bên cạnh.
RIDGE = {"hue": 0.002, "sat": 1e-6, "lum": 5e-4}


def _solve_hsl(base, edit, ref, strength, iters=3):
    """Gauss-Newton có ridge với Jacobian giải tích của Color Mixer.

    Mỗi điểm ảnh bị dịch theo tổng có trọng số các thanh (trọng số = membership np.interp của engine), nên
    trung bình mỗi kênh đo được thay đổi gần tuyến tính theo 8 thanh: dh_i = sum_j A_ij v_j. Kênh lân cận
    ảnh hưởng chéo nhau được tính đủ, nên không còn chuyện chỉnh kênh này mà sai dấu vì kênh kia."""
    keys = {t: [f"{t}_{c}" for c in dv.COLORS8] for t in ("hue", "sat", "lum")}
    ok, M, S, n_all = _track(_render(base, edit))
    if len(S) < 50:
        return {}
    W = M * S[:, None]
    tot = W.sum(0)
    Wn = W / np.maximum(tot, 1e-6)
    J = {"hue": Wn.T @ M * 0.30,                                  # độ / 1 nấc
         "sat": Wn.T @ (M * S[:, None]) / 100.0,                  # S / 1 nấc
         "lum": Wn.T @ (M * (22.0 * np.sqrt(S))[:, None]) / 100.0}  # L / 1 nấc
    cur0 = _tracked_stats(_render(base, edit), ok, W, n_all)
    rb = ref["bands"]
    use = np.array([a["frac"] >= MIN_FRAC and b["frac"] >= MIN_FRAC and a["s"] > 0.02
                    for a, b in zip(cur0, rb)])
    if not use.any():
        return {}
    fr = np.array([a["frac"] for a in cur0])
    wgt = np.where(use, fr / (fr + 0.01), 0.0)          # kênh lớn nặng hơn nhưng có trần
    # Ảnh mẫu thường KHÁC cảnh với ảnh đang chỉnh: chênh lệch lớn ở một kênh phần nhiều do nội dung khác
    # (da người vs sàn gỗ cùng nằm ở kênh cam...), không phải do "tông màu". Nên chênh lệch được nén mềm
    # (tanh) về mức mà một tông màu thường tạo ra, tránh đẩy thanh ra biên.
    def soft(x, k):
        return k * math.tanh(x / k)
    sp, _ab = _spread(ref)
    target = {"hue": [], "sat": [], "lum": []}
    for a, b, sd in zip(cur0, rb, sp):
        dh = float(_deadzone(_wrap(b["h"] - a["h"]), sd["h"]))
        ds = float(_deadzone(b["s"] - a["s"], sd["s"]))
        dL = float(_deadzone(b["L"] - a["L"], sd["L"]))
        target["hue"].append(a["h"] + soft(dh, SOFT["hue"]) * strength)
        target["sat"].append(a["s"] * (1 + soft(ds / max(a["s"], 1e-3), SOFT["sat"]) * strength))
        target["lum"].append(a["L"] + soft(dL, SOFT["lum"]) * strength)
    target = {t: np.array(v) for t, v in target.items()}
    v = {t: np.zeros(8) for t in J}
    cur = cur0
    for it in range(iters):
        meas = {"hue": np.array([c["h"] for c in cur]), "sat": np.array([c["s"] for c in cur]),
                "lum": np.array([c["L"] for c in cur])}
        moved = 0.0
        for t, A in J.items():
            d = target[t] - meas[t]
            if t == "hue":
                d = np.array([_wrap(x) for x in d])
            d = np.where(use, d, 0.0)
            AtW = A.T * wgt
            R = RIDGE[t] * np.array(SKIN_GUARD[t], float)
            lhs = AtW @ A + np.diag(R)
            rhs = AtW @ d - R * v[t]
            nv = np.clip(v[t] + np.linalg.solve(lhs, rhs), -LIMITS[t], LIMITS[t])
            moved = max(moved, float(np.abs(nv - v[t]).max()))
            v[t] = nv
        if moved < 1.0 or it == iters - 1:
            break
        vals = {k: float(x) for t in v for k, x in zip(keys[t], v[t])}
        cur = _tracked_stats(_render(base, {**edit, **vals}), ok, W, n_all)
    out = {}
    for t in v:
        for k, x in zip(keys[t], v[t]):
            if round(x):
                out[k] = int(round(x))
    return out


def match(base, edit, ref, strength=0.85, wb=True, hsl=True, exposure=False):
    """Tính các thanh cần đặt để ảnh `base` (rgb 0..1, đã bù máy, chưa chỉnh) có màu giống hồ sơ `ref`.

    edit: thiết lập hiện tại của ảnh (các thanh khác được giữ nguyên khi dựng thử).
    Trả về dict các thanh mới (temp, tint, exposure, hue_/sat_/lum_*) — thanh HSL không có trong dict = 0."""
    base = base.astype(np.float32)
    if max(base.shape[:2]) > SOLVE_SIDE:
        base = core.resize_long(base, SOLVE_SIDE)
    e = {k: v for k, v in dv.clean(dict(edit or {})).items() if k not in HSL_KEYS}
    e["auto"] = False
    out = {}
    if exposure:
        ev0 = float(dv.get(e, "exposure"))
        out["exposure"] = round(ev0 + (_solve_exposure(base, e, ref["L_median"]) - ev0) * strength, 2)
        e["exposure"] = out["exposure"]
    if wb:
        t, n = _solve_wb(base, e, ref["neutral_ab"], _spread(ref)[1], strength)
        out["temp"], out["tint"] = t, n
        e["temp"], e["tint"] = t, n
    if hsl:
        out.update(_solve_hsl(base, e, ref, strength))
    return out


def match_error(rgb, ref):
    """Độ lệch màu trung bình giữa ảnh và hồ sơ (để đánh giá / test): hue (độ), sat, L, neutral."""
    st = band_stats(rgb)
    dh, ds, dl, w = 0.0, 0.0, 0.0, 0.0
    for a, b in zip(st["bands"], ref["bands"]):
        if a["frac"] < MIN_FRAC or b["frac"] < MIN_FRAC:
            continue
        f = min(a["frac"], b["frac"])
        dh += abs(_wrap(a["h"] - b["h"])) * f
        ds += abs(a["s"] - b["s"]) * f
        dl += abs(a["L"] - b["L"]) * f
        w += f
    w = max(w, 1e-9)
    return {"hue": dh / w, "sat": ds / w, "L": dl / w,
            "neutral": math.hypot(st["neutral_ab"][0] - ref["neutral_ab"][0], st["neutral_ab"][1] - ref["neutral_ab"][1])}


# ------------------------------------------------------------------ AUTO cân màu (không cần ảnh mẫu)
# "Màu nhớ" (memory colors, hue HSV độ) của từng kênh Color Mixer: da người ~ cam 25°, cỏ / lá ~ 105°, trời ~ 215°...
BALANCED_HUE = {"red": 2.0, "orange": 25.0, "yellow": 52.0, "green": 105.0, "aqua": 185.0, "blue": 215.0,
                "purple": 270.0, "magenta": 320.0}
BALANCED_SAT = (0.28, 0.55)        # độ đậm trung bình dễ chịu của một kênh
# khoảng độ sáng L (Lab) tự nhiên của từng kênh: da sáng, cỏ và trời trầm hơn
BALANCED_LUM = {"red": (38, 58), "orange": (56, 76), "yellow": (60, 84), "green": (38, 62), "aqua": (44, 72), "blue": (36, 64),
                "purple": (34, 62), "magenta": (40, 66)}
# Sân cỏ buổi tối dưới đèn: cỏ rực, trời và lùm cây xanh sẫm. Đo từ 215 ảnh đã chỉnh ưng ý (khoảng giữa của 60 % số ảnh):
# kênh -> (hue, khoảng độ đậm, khoảng độ sáng L). hue None: kênh lẫn màu da hoặc hiếm gặp, dùng màu nhớ chung
NIGHT_PITCH = {"red": (None, (.38, .58), (40, 55)), "orange": (None, (.36, .61), (45, 64)), "yellow": (78.0, (.60, .75), (59, 70)),
               "green": (98.0, (.56, .68), (38, 62)), "aqua": (200.0, (.46, .57), (15, 34)), "blue": (224.0, (.50, .66), (18, 40))}


def night_pitch(rgb, st):
    """Ảnh giống sân cỏ buổi tối cỡ nào, 0..1: khung có mảng tối lớn và có cỏ. st: band_stats của chính ảnh đó."""
    dark = float(np.percentile(cv2.cvtColor(np.clip(rgb[::3, ::3], 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)[..., 0], 25))
    grass = sum(b["frac"] for c, b in zip(dv.COLORS8, st["bands"]) if c in ("yellow", "green"))
    return float(np.clip((32 - dark) / 12, 0, 1) * np.clip((grass - .04) / .05, 0, 1))


def balanced_profile(st, night=0.0):
    """Hồ sơ "màu cân đối" dựng từ chính ảnh (band_stats): hue kéo 35 % về màu nhớ (tối đa 6°), độ đậm kéo 50 % vào
    vùng BALANCED_SAT, độ sáng kéo 50 % vào khoảng BALANCED_LUM. night (0..1): nghiêng về khoảng màu của NIGHT_PITCH và kéo mạnh hơn.
    -> 8 x {h, s, L}"""
    bands = []
    for c, b in zip(dv.COLORS8, st["bands"]):
        hue, sat, lum = NIGHT_PITCH.get(c, (None, BALANCED_SAT, BALANCED_LUM[c]))
        sat, lum = ([p + (q - p) * night for p, q in zip(*r)] for r in ((BALANCED_SAT, sat), (BALANCED_LUM[c], lum)))
        known = night if hue is not None else 0.0
        d = _wrap((BALANCED_HUE[c] if known < .5 else hue) - b["h"])
        # chỉ kéo khi kênh thật sự chứa màu đó (gần màu nhớ); kênh chỉ có màu tràn từ kênh bên cạnh thì để yên.
        # Cỏ dưới đèn LED hay ngả xanh ngọc (130 độ và hơn) nên sân đêm được kéo từ xa hơn
        most = 6 + 6 * known
        h = b["h"] + (float(np.clip(d * (0.35 + .25 * known), -most, most)) if abs(d) <= 20 + 25 * known else 0.0)
        s, L = (x + (float(np.clip(x, *rng)) - x) * (0.5 + .25 * night) for x, rng in ((b["s"], sat), (b["L"], lum)))
        bands.append({"h": h % 360, "s": s, "L": L})
    return bands


def hsl_keys(parts):
    return {f"{p}_{c}" for p in parts for c in dv.COLORS8}


def auto_balance(base, edit, parts=("hue", "sat", "lum")):
    """Nút AUTO của Color Mixer: chỉ tự đặt các thanh HSL thuộc `parts` cho màu cân đối, tự nhiên. Cân bằng trắng
    (Temp / Tint) và các mục khác giữ nguyên như đang chỉnh. Tính THẲNG từng kênh từ độ lệch so với hồ sơ cân đối (không giải nghịch đảo: kênh chồng
    nhau như cỏ vàng-xanh sẽ không bị 2 thanh kéo ngược nhau ra biên)."""
    e = {k: v for k, v in dv.clean(dict(edit or {})).items() if k not in hsl_keys(parts)}
    e["auto"] = False
    small = base.astype(np.float32)
    if max(small.shape[:2]) > SOLVE_SIDE:
        small = core.resize_long(small, SOLVE_SIDE)
    out = {}
    now = _render(small, e)
    st = band_stats(now)
    for c, b, r in zip(dv.COLORS8, st["bands"], balanced_profile(st, night_pitch(now, st))):
        if b["frac"] < 2 * MIN_FRAC or b["s"] <= 0.05:
            continue
        dh = _wrap(r["h"] - b["h"])
        if "hue" in parts and abs(dh) > 0.5:
            out[f"hue_{c}"] = int(round(np.clip(dh / 0.30, -40, 40)))       # 1 nấc Hue = 0,3°
        if "sat" in parts and abs(r["s"] - b["s"]) > 0.01:
            out[f"sat_{c}"] = int(round(np.clip((r["s"] / b["s"] - 1) * 100, -30, 30)))
        if "lum" in parts and abs(r["L"] - b["L"]) > 0.5:
            out[f"lum_{c}"] = int(round(np.clip((r["L"] - b["L"]) / (0.22 * math.sqrt(b["s"])), -20, 20)))     # L / 1 nấc như develop
    return {k: v for k, v in out.items() if v}
