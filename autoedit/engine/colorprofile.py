"""Preset màu đo từ ảnh mẫu + hiệu chỉnh màu theo đời máy.

1) PRESET MÀU: đo ảnh "ưng ý" -> lưu thông số đích (điểm trắng, phân bố sáng, độ bão hoà,
   12 dải màu: sắc độ/độ bão hoà/độ sáng, màu da, các vùng khoanh tay). Khi áp cho ảnh mới,
   app đo ảnh đó rồi tính mức chỉnh RIÊNG cho từng ảnh để kéo về đích (không phải cộng số cố định).

2) HIỆU CHỈNH THEO MÁY: từ các ảnh chụp cùng cảnh bằng nhiều máy, căn khớp ảnh (ORB + homography),
   so màu từng điểm và giải ma trận màu 3x3 (không gian tuyến tính) đưa máy X về máy chuẩn.
   Ma trận giữ nguyên màu xám (không chứa cân bằng trắng của từng kiểu) -> chỉ bù "chất màu" của máy.
"""
from __future__ import annotations

import json
import math
import os
import re
import time

import cv2
import numpy as np
from PIL import Image

from autoedit import disk, paths
from autoedit.engine import core, develop

N_BINS = 12
BIN_W = 360.0 / N_BINS
CENTERS = (np.arange(N_BINS) + 0.5) * BIN_W
BIN_NAMES = ["Hồng đỏ", "Đỏ", "Cam", "Vàng", "Vàng chanh", "Lục", "Lục lam", "Lam ngọc",
             "Xanh lơ", "Xanh dương", "Tím", "Hồng tím"]
MIN_C = 10.0                 # dưới mức này coi là gần trung tính, không tính vào dải màu
MEASURE_SIDE = 1000
Y = np.array([0.2126, 0.7152, 0.0722], np.float32)

HUE_DEFAULTS = {"enabled": True, "strength": 0.7, "max_hue": 12.0, "max_sat": 1.25, "max_L": 6.0,
                "L_weight": 0.5, "min_frac": 0.005, "skin_strength": 0.8, "anchor_strength": 0.9}


def wrap(d):
    return (d + 180.0) % 360.0 - 180.0


def lch(lab):
    L = lab[..., 0]
    a, b = lab[..., 1], lab[..., 2]
    return L, np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360.0


def _sub(lab, max_px=120_000):
    """Lấy mẫu thưa (bước đều) để đo thống kê: tối đa ~max_px điểm, đủ chính xác mà nhanh."""
    n = lab.shape[0] * lab.shape[1]
    k = max(1, math.ceil(math.sqrt(n / max_px)))
    return lab[::k, ::k].reshape(-1, 3)


def memberships(h):
    """Trọng số tam giác của mỗi hue vào 12 dải (tổng = 1)."""
    d = wrap(np.asarray(h)[..., None] - CENTERS)
    return np.clip(1.0 - np.abs(d) / BIN_W, 0, None)


def _circ_mean(h, w):
    r = np.radians(h)
    return float(np.degrees(math.atan2(float((w * np.sin(r)).sum()), float((w * np.cos(r)).sum()))) % 360)


def hue_stats(lab):
    """Thống kê 12 dải màu: hue trung bình, chroma, L, tỉ lệ diện tích."""
    p = _sub(lab)
    L, C, h = lch(p)
    n_all = max(1, len(p))
    sel = (C >= MIN_C) & (L > 6) & (L < 97)
    L, C, h = L[sel], C[sel], h[sel]
    out = []
    if len(h) == 0:
        return [{"h": float(c), "C": 0.0, "L": 0.0, "frac": 0.0} for c in CENTERS]
    W = memberships(h)
    for i in range(N_BINS):
        w = W[:, i]
        s = float(w.sum())
        if s < 1:
            out.append({"h": float(CENTERS[i]), "C": 0.0, "L": 0.0, "frac": 0.0})
            continue
        out.append({"h": round(_circ_mean(h, w), 2), "C": round(float((w * C).sum() / s), 2),
                    "L": round(float((w * L).sum() / s), 2), "frac": round(s / n_all, 5)})
    return out


def anchor_measure(lab, anchor, min_frac=0.003, sigma=14.0):
    """Tìm vùng màu tương ứng một 'màu chuẩn' trong ảnh (theo hue + chroma gần giống)."""
    p = _sub(lab)
    L, C, h = lch(p)
    hc, Ca = anchor["h"], max(anchor["C"], 8.0)
    res = None
    for _ in range(2):   # lặp 2 lần để bám theo màu đã lệch
        d = wrap(h - hc)
        w = np.exp(-0.5 * (d / sigma) ** 2) * np.exp(-0.5 * ((C - Ca) / (0.6 * Ca + 5)) ** 2)
        w *= (C >= 6) & (L > 6) & (L < 97)
        s = float(w.sum())
        if s / max(1, len(p)) < min_frac:
            return res
        hc = _circ_mean(h, w)
        res = {"h": hc, "C": float((w * C).sum() / s), "L": float((w * L).sum() / s), "frac": s / len(p)}
    return res


def skin_measure(lab, stats):
    """Màu da hiện tại (đo trên vùng mặt đã phát hiện)."""
    if not stats or not stats.faces:
        return None
    h, w = lab.shape[:2]
    sw, sh = max(1, round(w * stats.scale)), max(1, round(h * stats.scale))
    small = cv2.resize(lab, (sw, sh), interpolation=cv2.INTER_AREA) if stats.scale < 1 else lab
    px = core.face_skin_pixels(small, stats.faces)
    if px is None:
        return None
    a, b = float(np.median(px[:, 1])), float(np.median(px[:, 2]))
    return {"h": math.degrees(math.atan2(b, a)) % 360, "C": math.hypot(a, b), "L": float(np.median(px[:, 0]))}


# ------------------------------------------------------------------ khớp màu theo dải

def _delta(cur, tgt, cfg, conf):
    dh = float(np.clip(wrap(tgt["h"] - cur["h"]), -cfg["max_hue"], cfg["max_hue"]))
    ms = cfg["max_sat"]
    lr = math.log(float(np.clip(tgt["C"] / max(cur["C"], 1e-3), 1 / ms, ms)))
    dl = float(np.clip(tgt["L"] - cur["L"], -cfg["max_L"], cfg["max_L"])) * cfg["L_weight"]
    return np.array([dh, lr, dl]) * conf


def build_hue_lut(cur_bins, tgt_bins, anchors, cfg):
    """Bảng chỉnh theo hue (360 mức): [dh, log(tỉ lệ chroma), dL]."""
    mf = cfg["min_frac"]
    D = np.zeros((N_BINS, 3))
    used = []
    for i, (c, t) in enumerate(zip(cur_bins, tgt_bins)):
        if c["frac"] >= mf and t["frac"] >= mf and c["C"] > 0 and t["C"] > 0:
            conf = min(1.0, c["frac"] / (3 * mf), t["frac"] / (3 * mf))
            D[i] = _delta(c, t, cfg, conf)
            used.append(i)
    grid = np.arange(360, dtype=np.float64)
    lut = memberships(grid) @ D * cfg["strength"]
    for cur, tgt, strength, sigma in anchors:   # màu da / màu khoanh tay: ưu tiên hơn dải tự động
        g = np.exp(-0.5 * (wrap(grid - cur["h"]) / sigma) ** 2)[:, None]
        d = _delta(cur, tgt, cfg, 1.0) * strength
        lut = lut * (1 - g) + d[None, :] * g
    return lut, used


def apply_hue_lut(lab, lut):
    """Áp bảng chỉnh theo hue. Mọi hiệu chỉnh chỉ phụ thuộc (a,b) -> dựng bảng 2D 256x256 rồi remap (nhanh)."""
    if not np.any(np.abs(lut) > 1e-4):
        return lab
    a = np.arange(-128, 128, dtype=np.float32)
    A, B = np.meshgrid(a, a)          # hàng = b, cột = a
    C = np.hypot(A, B)
    h = np.degrees(np.arctan2(B, A)) % 360
    i0 = np.floor(h).astype(int) % 360
    f = (h - np.floor(h))[..., None]
    v = lut[i0] * (1 - f) + lut[(i0 + 1) % 360] * f
    fade = develop.smoothstep(3.0, 12.0, C)     # giữ nguyên vùng trung tính
    nh = np.radians(h + v[..., 0] * fade)
    nC = C * np.exp(v[..., 1] * fade)
    dL = v[..., 2] * fade * np.clip(C / 25.0, 0, 1)
    table = np.dstack([dL, nC * np.cos(nh), nC * np.sin(nh)]).astype(np.float32)
    Lc, ac, bc = cv2.split(lab.astype(np.float32, copy=False))
    m = cv2.remap(table, cv2.add(ac, 128.0), cv2.add(bc, 128.0), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    dl, na, nb = cv2.split(m)
    Lc = cv2.add(Lc, dl)
    np.clip(Lc, 0, 100, out=Lc)
    return cv2.merge([Lc, na, nb])


def match_hues(lab, stats, target, cfg):
    cfg = {**HUE_DEFAULTS, **(cfg or {})}
    info = {}
    small = core.resize_long(lab, MEASURE_SIDE) if max(lab.shape[:2]) > MEASURE_SIDE else lab
    cur_bins = hue_stats(small)
    tgt_bins = target.get("hue_bins") or [{"frac": 0, "C": 0, "h": c, "L": 0} for c in CENTERS]
    anchors = []
    ts = target.get("face_ab")
    if ts and target.get("face_found_in_ref") and cfg["skin_strength"] > 0:
        cs = skin_measure(lab, stats)
        if cs and cs["C"] > 4:
            tgt = {"h": math.degrees(math.atan2(ts[1], ts[0])) % 360, "C": math.hypot(*ts), "L": cs["L"]}
            anchors.append((cs, tgt, cfg["skin_strength"], 12.0))
            info["skin_dh"] = round(wrap(tgt["h"] - cs["h"]), 1)
    for an in target.get("anchors") or []:
        cur = anchor_measure(small, an)
        if cur:
            anchors.append((cur, an, cfg["anchor_strength"], 14.0))
    lut, used = build_hue_lut(cur_bins, tgt_bins, anchors, cfg)
    info["hue_bins_used"] = len(used)
    info["hue_anchors"] = len(anchors)
    return apply_hue_lut(lab, lut), info


# ------------------------------------------------------------------ preset

def _region_px(lab, box):
    h, w = lab.shape[:2]
    x, y, bw, bh = box
    x0, y0 = int(x * w), int(y * h)
    x1, y1 = max(x0 + 1, int((x + bw) * w)), max(y0 + 1, int((y + bh) * h))
    p = lab[y0:y1, x0:x1].reshape(-1, 3)
    return p[(p[:, 0] > 3) & (p[:, 0] < 99)]


def region_stats(lab, box):
    p = _region_px(lab, box)
    if len(p) < 10:
        return None
    L, a, b = (float(np.median(p[:, i])) for i in range(3))
    return {"L": L, "a": a, "b": b, "C": math.hypot(a, b), "h": math.degrees(math.atan2(b, a)) % 360}


def build_preset(path, config, regions=(), name=None, cam=None):
    """Đo ảnh mẫu thành preset. regions: [{"kind": color|neutral|skin, "box": [x,y,w,h] (0..1), "label"}]."""
    rgb, _, _ = core.load_image(path)
    if cam is not None:
        rgb = apply_matrix(rgb, cam)
    t = core.target_from_rgb(rgb, config, os.path.basename(path))
    lab = core.to_lab(core.resize_long(rgb, 1600))
    anchors, regs = [], []
    for r in regions or []:
        st = region_stats(lab, r["box"])
        if not st:
            continue
        kind = r.get("kind", "color")
        if kind == "color" and st["C"] < 8:
            kind = "neutral"          # vùng gần như không màu -> dùng làm điểm trắng/xám
        rr = {"kind": kind, "box": [round(v, 4) for v in r["box"]], "label": r.get("label", ""),
              "lab": [round(st["L"], 2), round(st["a"], 2), round(st["b"], 2)]}
        regs.append(rr)
        if kind == "neutral":
            t["neutral_ab"] = [st["a"], st["b"]]
            t["neutral_from_region"] = True
        elif kind == "skin":
            t["face_ab"] = [st["a"], st["b"]]
            t["face_L"] = st["L"]
            t["face_found_in_ref"] = True
        else:
            anchors.append({"h": round(st["h"], 2), "C": round(st["C"], 2), "L": round(st["L"], 2),
                            "label": r.get("label", "")})
    # nhiều vùng trắng/xám -> lấy trung bình
    neu = [r["lab"] for r in regs if r["kind"] == "neutral"]
    if neu:
        t["neutral_ab"] = [float(np.mean([n[1] for n in neu])), float(np.mean([n[2] for n in neu]))]
    t.update(anchors=anchors, regions=regs, name=name or os.path.splitext(os.path.basename(path))[0],
             source_path=path, created=time.strftime("%Y-%m-%d %H:%M"), version=1)
    return t


def safe_name(name):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .")
    return s or "preset"


BUILTIN = paths.asset("auto_mau")       # đích màu đi kèm app (chỉ đọc); khoá là "@" + tên file


def list_builtin():
    """[(khoá, tên hiện ra)] các đích màu đi kèm app."""
    return [("@" + n, load_preset(BUILTIN, n)["name"]) for n in list_presets(BUILTIN)]


def list_presets(d):
    if not os.path.isdir(d):
        return []
    return [os.path.splitext(f)[0] for f in sorted(os.listdir(d), key=str.lower) if f.endswith(".json") and f != "cameras.json"]


def preset_path(d, name):
    if name.startswith("@"):
        d, name = BUILTIN, name[1:]
    return os.path.join(d, safe_name(name) + ".json")


def save_preset(d, preset, thumb_rgb=None):
    os.makedirs(d, exist_ok=True)
    p = preset_path(d, preset["name"])
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(preset, f, ensure_ascii=False, indent=1)
    disk.replace(tmp, p)
    if thumb_rgb is not None:
        im = Image.fromarray((np.clip(core.resize_long(thumb_rgb, 320), 0, 1) * 255).astype(np.uint8))
        im.save(os.path.splitext(p)[0] + ".jpg", quality=85)
    return p


def load_preset(d, name):
    p = preset_path(d, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def delete_preset(d, name):
    base = os.path.splitext(preset_path(d, name))[0]
    for ext in (".json", ".jpg"):
        if os.path.exists(base + ext):
            os.remove(base + ext)


def rename_preset(d, old, new):
    pr = load_preset(d, old)
    if pr is None:
        return False
    thumb = os.path.splitext(preset_path(d, old))[0] + ".jpg"
    pr["name"] = new
    save_preset(d, pr)
    if os.path.exists(thumb):
        disk.replace(thumb, os.path.splitext(preset_path(d, new))[0] + ".jpg")
    if safe_name(old) != safe_name(new):
        os.remove(preset_path(d, old))
    return True


def resolve_target(config, preset_dir):
    """Đích màu đang dùng: preset (nếu chọn) hoặc đo từ ảnh mẫu ref."""
    name = config["app"].get("preset") or ""
    if name:
        pr = load_preset(preset_dir, name)
        if pr:
            return pr
    return core.build_target(config["app"].get("ref") or None, config)


def target_key(config, preset_dir):
    name = config["app"].get("preset") or ""
    p = preset_path(preset_dir, name) if name else (config["app"].get("ref") or "")
    mt = os.path.getmtime(p) if p and os.path.exists(p) else 0
    secs = {k: config.get(k) for k in ("white_balance", "tone_match", "face", "saturation_match", "hue_match")}
    return [name, p, mt, json.dumps(secs, sort_keys=True)]


# ------------------------------------------------------------------ hiệu chỉnh theo máy

def apply_matrix(rgb, M, strength=1.0):
    M = np.asarray(M, np.float32)
    if strength != 1.0:
        M = np.eye(3, dtype=np.float32) + (M - np.eye(3, dtype=np.float32)) * strength
    # gamma 2.2 đi/về (đối xứng nên sai khác với sRGB chuẩn rất nhỏ, nhanh hơn nhiều với ảnh 24MP)
    lin = cv2.pow(np.maximum(rgb, 0).astype(np.float32), 2.2)
    out = cv2.transform(lin, M)
    np.clip(out, 0, 1, out=out)
    return cv2.pow(out, 1 / 2.2)


def load_cameras(d):
    p = os.path.join(d, "cameras.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("cameras", {})
            return data
        except (OSError, ValueError):
            pass
    return {"reference": "", "cameras": {}}


def save_cameras(d, data):
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "cameras.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    disk.replace(p + ".tmp", p)


def camera_matrix(data, camera):
    """Ma trận (đã nhân cường độ) cho máy này, hoặc None."""
    if not camera or not data:
        return None
    c = data.get("cameras", {}).get(camera)
    if not c or not c.get("enabled", True) or camera == data.get("reference"):
        return None
    s = float(c.get("strength", 1.0))
    M = np.eye(3) + (np.asarray(c["matrix"]) - np.eye(3)) * s
    return M.round(5).tolist()


def _gray8(rgb):
    g = (cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) * 255).astype(np.uint8)
    return cv2.createCLAHE(2.0, (8, 8)).apply(g)


def align(src, dst):
    """Căn ảnh src lên dst. Trả về (src đã warp, mask hợp lệ, số điểm khớp) hoặc None."""
    g1, g2 = _gray8(src), _gray8(dst)
    orb = cv2.ORB_create(5000)
    k1, d1 = orb.detectAndCompute(g1, None)
    k2, d2 = orb.detectAndCompute(g2, None)
    if d1 is None or d2 is None or len(k1) < 50 or len(k2) < 50:
        return None
    knn = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d1, d2, k=2)
    good = [m[0] for m in knn if len(m) == 2 and m[0].distance < 0.75 * m[1].distance]
    if len(good) < 30:
        return None
    p1 = np.float32([k1[m.queryIdx].pt for m in good])
    p2 = np.float32([k2[m.trainIdx].pt for m in good])
    H, inl = cv2.findHomography(p1, p2, cv2.RANSAC, 3.0)
    if H is None:
        return None
    n_in = int(inl.sum())
    if n_in < 40 or n_in / len(good) < 0.25:
        return None
    det = np.linalg.det(H[:2, :2])
    if not (0.05 < det < 20):
        return None
    h, w = dst.shape[:2]
    warped = cv2.warpPerspective(src, H, (w, h), flags=cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(np.ones(src.shape[:2], np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
    valid = cv2.erode(valid, np.ones((9, 9), np.uint8)) > 0
    if valid.mean() < 0.15:
        return None
    # kiểm tra lại độ khớp bằng tương quan ảnh xám
    a = _gray8(warped).astype(np.float32)[valid]
    b = g2.astype(np.float32)[valid]
    ncc = float(np.corrcoef(a, b)[0, 1]) if len(a) > 100 else 0
    if ncc < 0.5:
        return None
    return warped, valid, n_in


def pair_samples(warped, dst, valid, max_n=25000, seed=0):
    """Lấy cặp điểm màu (tuyến tính) ở vùng phẳng, không cháy/không quá tối."""
    a = cv2.GaussianBlur(warped, (0, 0), 2.0)
    b = cv2.GaussianBlur(dst, (0, 0), 2.0)
    g = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY)
    grad = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    ok = valid & (a.max(2) < 0.96) & (b.max(2) < 0.96) & (a.max(2) > 0.06) & (b.max(2) > 0.06)
    if ok.sum() < 500:
        return None
    ok &= grad < np.percentile(grad[ok], 60)
    idx = np.flatnonzero(ok)
    if len(idx) < 300:
        return None
    rng = np.random.default_rng(seed)
    if len(idx) > max_n:
        idx = rng.choice(idx, max_n, replace=False)
    s = develop.srgb_to_linear(a.reshape(-1, 3)[idx])
    d = develop.srgb_to_linear(b.reshape(-1, 3)[idx])
    return s, d


def bin_samples(src, dst):
    """Khi không căn khớp được: so màu trung bình theo dải màu + vùng trung tính (ước lượng)."""
    out_s, out_d, wts = [], [], []

    def means(rgb):
        lab = core.to_lab(rgb)
        L, C, h = lch(lab.reshape(-1, 3))
        lin = develop.srgb_to_linear(rgb.reshape(-1, 3))
        ok = (L > 15) & (L < 95)
        res = {}
        neu = ok & (C < 6)
        if neu.sum() > 200:
            res["n"] = (lin[neu].mean(0), neu.mean())
        col = ok & (C >= MIN_C)
        W = memberships(h[col])
        lc = lin[col]
        for i in range(N_BINS):
            w = W[:, i]
            if w.sum() > 100:
                res[i] = ((lc * w[:, None]).sum(0) / w.sum(), w.sum() / len(L))
        return res
    ms, md = means(src), means(dst)
    for k in ms:
        if k in md and min(ms[k][1], md[k][1]) >= 0.01:
            out_s.append(ms[k][0])
            out_d.append(md[k][0])
            wts.append(math.sqrt(min(ms[k][1], md[k][1])))
    if len(out_s) < 4:
        return None
    return np.array(out_s, np.float32), np.array(out_d, np.float32), np.array(wts, np.float32)


def _lab_of_lin(x):
    return cv2.cvtColor(develop.linear_to_srgb(np.clip(x, 0, 1)).reshape(-1, 1, 3).astype(np.float32),
                        cv2.COLOR_RGB2Lab).reshape(-1, 3)


def _trim_mean(x, q=95):
    return float(np.mean(x[x <= np.percentile(x, q)])) if len(x) else 0.0


def fit_matrix(src, dst, w=None):
    """Giải ma trận màu 3x3 M (tổng mỗi hàng = 1: giữ nguyên xám) đưa màu tuyến tính src -> dst.

    Mô hình: dst_i ≈ k_i · M · G · src_i
      k_i: hệ số sáng riêng từng điểm (bỏ khác biệt phơi sáng / tone curve giữa hai máy)
      G  : hệ số kênh chung (= cân bằng trắng của lần chụp, KHÔNG lưu vào profile)
      M  : 'chất màu' riêng của máy -> phần được lưu.
    Giải bằng cách luân phiên A = M·G (bình phương tối thiểu có trọng số Huber) và k_i."""
    src = np.asarray(src, np.float64)
    dst = np.asarray(dst, np.float64)
    w = np.ones(len(src)) if w is None else np.asarray(w, np.float64)
    keep = (src @ Y > 1e-3) & (dst @ Y > 1e-3)
    src, dst, w = src[keep], dst[keep], w[keep]
    k = (dst @ Y) / (src @ Y)
    A = np.eye(3)
    ww = w.copy()
    for _ in range(10):
        X = src * k[:, None]
        Xw = X * ww[:, None]
        G_ = Xw.T @ X
        lam = 1e-4 * np.trace(G_)
        A = np.linalg.solve(G_ + lam * np.eye(3), Xw.T @ dst + lam * np.eye(3)).T
        P = src @ A.T
        k = np.maximum((P * dst).sum(1) / np.maximum((P * P).sum(1), 1e-12), 1e-6)
        r = np.linalg.norm(dst - P * k[:, None], axis=1)
        c = 1.5 * (np.median(r) + 1e-9) / 0.6745
        ww = w * np.minimum(1.0, c / np.maximum(r, 1e-12))   # Huber: giảm ảnh hưởng điểm lệch
    g_inv = np.linalg.solve(A, np.ones(3))      # A = M·diag(1/g_inv)  với  M·1 = 1
    if np.any(g_inv <= 0):
        g_inv = np.abs(g_inv) + 1e-6
    M = A @ np.diag(g_inv)
    M = M / M.sum(1, keepdims=True)
    M = np.eye(3) + np.clip(M - np.eye(3), -0.6, 0.6)  # giới hạn an toàn
    G = np.diag(1.0 / g_inv)

    def de(Mx):
        P = src @ (Mx @ G).T
        kk = np.maximum((P * dst).sum(1) / np.maximum((P * P).sum(1), 1e-12), 1e-6)
        return np.linalg.norm(_lab_of_lin(P * kk[:, None]) - _lab_of_lin(dst), axis=1)
    return M, _trim_mean(de(np.eye(3))), _trim_mean(de(M))


def calibrate_job(groups, reference, side=1200, max_per_cam=6):
    """groups: {máy: [đường dẫn ảnh]}; reference: tên máy chuẩn. Chạy trong tiến trình con."""
    t0 = time.time()
    refs = [(core.load_rgb(p, side), p) for p in groups.get(reference, [])[:max_per_cam]]
    out, log = {}, []
    if not refs:
        return {"cameras": {}, "log": ["Không có ảnh nào của máy chuẩn trong các ảnh đang chọn."], "t": 0}
    for cam, paths in groups.items():
        if cam == reference:
            continue
        S, D, pairs, tried = [], [], 0, 0
        BS, BD, BW = [], [], []
        for p in paths[:max_per_cam]:
            src = core.load_rgb(p, side)
            for dst, q in refs:
                tried += 1
                al = align(src, dst)
                if al:
                    sm = pair_samples(al[0], dst, al[1], seed=tried)
                    if sm:
                        S.append(sm[0])
                        D.append(sm[1])
                        pairs += 1
                        log.append(f"{cam}: khớp {os.path.basename(p)} ↔ {os.path.basename(q)} ({al[2]} điểm)")
                        continue
                bs = bin_samples(src, dst)
                if bs:
                    BS.append(bs[0])
                    BD.append(bs[1])
                    BW.append(bs[2])
        if S:
            M, de_b, de_a = fit_matrix(np.concatenate(S), np.concatenate(D))
            method, strength, n = "align", 1.0, int(sum(len(x) for x in S))
        elif BS:
            M, de_b, de_a = fit_matrix(np.concatenate(BS), np.concatenate(BD), np.concatenate(BW))
            method, strength, n = "estimate", 0.6, int(sum(len(x) for x in BS))
            log.append(f"{cam}: không căn khớp được cặp nào -> ước lượng theo dải màu (độ tin cậy thấp)")
        else:
            log.append(f"{cam}: không đủ dữ liệu để hiệu chỉnh")
            continue
        if de_a >= de_b:
            log.append(f"{cam}: ma trận không cải thiện (ΔE {de_b:.2f} → {de_a:.2f}), bỏ qua")
            continue
        out[cam] = {"matrix": np.round(M, 5).tolist(), "method": method, "strength": strength, "enabled": True,
                    "samples": n, "pairs": pairs, "tried": tried, "de_before": round(de_b, 2),
                    "de_after": round(de_a, 2), "images": len(paths), "date": time.strftime("%Y-%m-%d %H:%M")}
        log.append(f"{cam}: ΔE {de_b:.2f} → {de_a:.2f} ({'căn khớp' if method == 'align' else 'ước lượng'}, "
                   f"{n} mẫu)")
    return {"cameras": out, "log": log, "t": round(time.time() - t0, 1)}
