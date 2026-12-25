"""Tự động lọc ảnh kiểu "assisted culling": có mặt hay không, mặt nét/mờ, chủ thể nét/mờ (thang 0..100),
phơi sáng, ảnh trùng trong loạt chụp (burst) và nhóm ảnh lặp (giống nhau về bố cục/màu) để giữ ảnh tốt nhất."""
from __future__ import annotations

import math

import cv2
import numpy as np

from autoedit.ai import pose
from autoedit.engine import core

SIZE = 1024
# Thang độ nét 0..100: tỉ số năng lượng tần cao / tần trung tại các cạnh mạnh. Không phụ thuộc độ tương
# phản; đo ở độ phân giải phân tích (cạnh dài 1500). ~0.22 = rất mờ (nhoè cỡ 4px), ~0.46 = nét.
E_BLUR, E_SHARP = 0.22, 0.46
# Người: đo bề rộng từng mép (person_sharp). Chỉnh trên 94 ảnh gán nhãn mắt (sân đêm, chạy bộ ban ngày), kiểm trên 175 ảnh khác:
# xếp đúng thứ tự 98 % cặp nhoè / nét, cách đo cũ 70 %. 1,15 = nhoè hẳn; 2,0 = nét như ảnh bình thường; ngưỡng 30 điểm ứng với 1,4.
W_BLUR, W_SHARP = 1.15, 2.0
MEASURE = 2           # cách đo hiện tại, ghi trong kết quả phân tích ("net"); đổi cách đo thì tăng, ảnh cũ được phân tích lại khi lọc
FACE_MIN_PX = 40      # mặt nhỏ hơn (ở ảnh phân tích) -> đo lại trên bản giải mã lớn hơn
FACE_CAP_PX = 120     # mặt lớn hơn -> thu nhỏ về cỡ này để thang đo mặt to/nhỏ như nhau
FACE_JUDGE_PX = 22    # mặt nhỏ hơn mức này (sau khi đã đo bản lớn) -> quá nhỏ, không chấm điểm
HIRES_SIDE = 3000


def ahash(small_rgb):
    """Hash trung bình 16x16 -> chuỗi hex 64 ký tự."""
    g = cv2.cvtColor((small_rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    g = cv2.resize(g, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32)
    return np.packbits((g > g.mean()).ravel()).tobytes().hex()


# ------------------------------------------------------------------ ảnh trùng (bản 2: thời gian chụp trước, nội dung sau)
# Bản cũ so cả khung ảnh 32x32 + màu: ảnh thể thao cùng sân / cùng đèn khác pha bóng vẫn "giống" (đo trên 300 ảnh bóng
# đá đêm: 2340 cặp khác cảnh bị chấm giống). Bản 2: chỉ ảnh CHỤP LIÊN TIẾP cách nhau <= dup_window giây (mặc định 1 s)
# mới có thể cùng nhóm; nội dung chỉ dùng để TÁCH khi máy lia sang cảnh khác giữa loạt (so vùng giữa ảnh + hướng cạnh).
SIG2_N = 16                    # lưới xám vùng giữa ảnh
DUP_SPLIT = {"low": 0.60, "medium": 0.46, "high": 0.33}   # giống dưới ngưỡng -> cảnh khác (độ nhạy cao = gộp nhiều hơn)
DUP_SPAN = 10.0                # một nhóm dài tối đa (giây) dù chụp liên tục


def _z(a):
    a = np.asarray(a, np.float32)
    return (a - a.mean()) / (a.std() + 1e-6)


def signature2(small_rgb):
    """Chữ ký so ảnh trùng: vùng giữa ảnh (60 %) xám 16x16 + histogram hướng cạnh 4x4x8 (cấu trúc người / vật)."""
    g = cv2.cvtColor((np.clip(small_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    h, w = g.shape
    f = 192 / max(h, w)
    g = cv2.resize(g, (max(16, round(w * f)), max(16, round(h * f))), interpolation=cv2.INTER_AREA).astype(np.float32)
    h, w = g.shape
    c = cv2.resize(g[int(h * 0.15):int(h * 0.85), int(w * 0.2):int(w * 0.8)], (32, 32), interpolation=cv2.INTER_AREA)
    gx, gy = cv2.Sobel(c, cv2.CV_32F, 1, 0), cv2.Sobel(c, cv2.CV_32F, 0, 1)
    mag = np.hypot(gx, gy)
    ang = ((np.arctan2(gy, gx) % np.pi) / np.pi * 8).astype(int) % 8
    hog = np.array([np.bincount(ang[i:i + 8, j:j + 8].ravel(), mag[i:i + 8, j:j + 8].ravel(), 8)
                    for i in range(0, 32, 8) for j in range(0, 32, 8)], np.float32).ravel()
    hog /= np.linalg.norm(hog) + 1e-6
    cb = cv2.resize(cv2.GaussianBlur(c, (0, 0), 1.2), (SIG2_N, SIG2_N), interpolation=cv2.INTER_AREA)
    return {"c": np.clip(np.round(_z(cb) * 32), -127, 127).astype(int).tolist(),
            "o": [round(float(v), 2) for v in hog], "aspect": round(small_rgb.shape[1] / small_rgb.shape[0], 3)}


def similarity2(a, b):
    """Độ giống 0..1 (vùng giữa ảnh, cho phép lệch 1 ô do lia máy nhẹ + cấu trúc cạnh)."""
    if not a or not b or abs(math.log(a["aspect"] / b["aspect"])) > 0.08:
        return 0.0
    n = SIG2_N
    A, B = np.asarray(a["c"], np.float32).reshape(n, n), np.asarray(b["c"], np.float32).reshape(n, n)
    best = max(float((_z(A[max(0, dy):n + min(0, dy), max(0, dx):n + min(0, dx)]) *
                      _z(B[max(0, -dy):n + min(0, -dy), max(0, -dx):n + min(0, -dx)])).mean())
               for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    o = float(np.dot(np.asarray(a["o"], np.float32), np.asarray(b["o"], np.float32)))
    return max(0.0, 0.55 * best + 0.45 * o)


def group_mode(cfg):
    """off (không gom, mặc định) | burst (loạt chụp theo thời gian) | dup (ảnh trùng: thời gian + nội dung)."""
    if cfg.get("group_off"):
        return "off"
    return "dup" if cfg.get("dup_enabled") else "burst"


def same_group(prev, it, cfg):
    """prev, it: ảnh chụp liền trước / liền sau (cùng máy). Cùng nhóm?"""
    if (prev.camera or "?") != (it.camera or "?"):
        return False
    dt = abs((it.capture or 0) - (prev.capture or 0))
    mode = group_mode(cfg)
    if mode == "off":
        return False
    if mode == "burst":
        return dt <= cfg.get("burst_gap", 0.6)
    if dt > cfg.get("dup_window", 0.7):
        return False
    sa, sb = (prev.analysis or {}).get("sig2"), (it.analysis or {}).get("sig2")
    if not sa or not sb:
        return True                       # chưa có chữ ký: chỉ theo thời gian
    return similarity2(sa, sb) >= DUP_SPLIT.get(cfg.get("dup_sensitivity", "medium"), 0.46)


def group_items(items, cfg):
    """Chia ảnh thành các nhóm theo từng máy và thời gian chụp: chỉ so ảnh liền trước (chuỗi liên tục)."""
    groups, last = [], {}
    span = cfg.get("dup_span", DUP_SPAN) if group_mode(cfg) == "dup" else 1e9
    for it in sorted(items, key=lambda i: ((i.camera or "?"), i.capture or 0, i.name)):
        cam = it.camera or "?"
        g = last.get(cam)
        if g and (it.capture or 0) - (g[0].capture or 0) <= span and same_group(g[-1], it, cfg):
            g.append(it)
        else:
            g = [it]
            groups.append(g)
            last[cam] = g
    return groups


def stacks(cfg):
    """Lưới có gộp stack không: ô "Tự stack ảnh trùng", hoặc đang nhận dạng cầu thủ (mỗi cầu thủ một stack)."""
    return bool(cfg.get("stack", True) or cfg.get("players"))


def group_text(extra):
    """Nhóm của ảnh, viết cho người đọc: ("Cầu thủ 3", "19 ảnh ★ ảnh được giữ") hoặc ("Nhóm ảnh lặp", ...)."""
    name = f"Cầu thủ {extra['player']}" if extra.get("player") else "Nhóm ảnh lặp"
    return name, f"{extra['group_n']} ảnh" + (" ★ ảnh được giữ" if extra.get("group_best") else "")


BLINK_REL = 0.72     # trong nhóm ảnh lặp: mắt mở < 72% tấm mở nhất của nhóm -> coi như chớp mắt
SHARP_TIE = 0.85     # trong nhóm: ảnh nét >= 85% tấm nét nhất coi là "nét ngang nhau"; chỉ khi đó mới xét mắt


def eyes_check(cfg):
    """Có xét mắt nhắm (AI) không. Tắt cho các cảnh cảm xúc: khi đó chỉ cần ảnh nét."""
    return bool((cfg or {}).get("eyes_check", True))


def eyes_value(a, cfg=None):
    """Độ mở mắt dùng để xét (None = không xét). Bỏ qua mặt đang biểu cảm (cười lớn, hét) nếu cfg cho phép."""
    if not a or not eyes_check(cfg):
        return None
    if (cfg or {}).get("eyes_emotion", True) and "eyes_open_calm" in a:
        return a.get("eyes_open_calm")
    return a.get("eyes_open")


def sharpness(a):
    """Độ nét tổng (chủ thể + mặt) 0..100 — tiêu chí ưu tiên số 1 khi chọn ảnh tốt nhất nhóm."""
    a = a or {}
    subj = a.get("subj_sharp", 0.0) or 0.0
    face = a.get("face_sharp")
    return 0.55 * subj + 0.45 * (face if face is not None else subj * 0.8)


def group_rank(items, cfg=None, plus=None):
    """Xếp hạng ảnh trong một nhóm lặp / loạt chụp (tốt -> kém).
    Độ nét luôn ưu tiên cao nhất: chỉ trong các tấm nét ngang nhau (>= SHARP_TIE x tấm nét nhất) thì tấm chớp
    mắt (AI, so với tấm mở mắt nhất nhóm) mới bị xếp sau. Tấm nhắm mắt nhưng nét vẫn hơn tấm mở mắt mà mờ.
    Tắt xét mắt (cfg eyes_check = False) -> chỉ theo điểm thường.
    plus(phân tích) -> điểm cộng thêm, vd cho khoảnh khắc đẹp; chỉ đổi thứ tự các tấm nét ngang nhau.
    items có .analysis và .score. Trả về [(item, điểm hiệu chỉnh, True nếu chớp mắt so với nhóm)]."""
    sh = [sharpness(it.analysis) for it in items]
    top = max(sh, default=0.0)
    eo = [eyes_value(it.analysis, cfg) for it in items]
    ref = max((v for v in eo if v is not None), default=None)
    out = []
    for it, v, sv in zip(items, eo, sh):
        s = float(it.score or 0) + (plus(it.analysis) if plus else 0)
        tier = 0 if (sv >= SHARP_TIE * top or top - sv <= 4) else 1
        blink = False
        if ref is not None and v is not None and ref >= 25 and v < BLINK_REL * ref:
            blink = True
            s -= 10 + (BLINK_REL * ref - v) * 0.5
        out.append((it, s, blink, tier))
    out.sort(key=lambda t: (t[3], t[2], -t[1]))
    return [(it, s, b) for it, s, b, _t in out]


def keep_count(cfg):
    """Số ảnh giữ lại mỗi nhóm (0 = không loại ảnh nào, chỉ gom / stack)."""
    m = group_mode(cfg)
    if m == "off":
        return 0
    return int(cfg.get("dup_keep", 1) if m == "dup" else cfg.get("keep_per_burst", 2))


def edge_ratio(gray):
    """gray float32 0..1 -> tỉ số E (None nếu vùng quá phẳng, không có cạnh để đo)."""
    if min(gray.shape[:2]) < 12:
        return None
    b1 = cv2.GaussianBlur(gray, (0, 0), 1.0)
    b2 = cv2.GaussianBlur(gray, (0, 0), 2.5)
    hi = np.abs(gray - b1)
    mid = np.abs(b1 - b2)
    m = mid > np.percentile(mid, 90)
    if m.sum() < 30:
        return None
    md = float(mid[m].mean())
    if md < 0.004:            # gần như không có chi tiết (trời, tường trơn)
        return None
    return float(hi[m].mean()) / md


def sharp_score(gray):
    """Độ nét 0..100 (None nếu không đo được)."""
    e = edge_ratio(gray)
    if e is None:
        return None
    return round(float(np.clip((e - E_BLUR) / (E_SHARP - E_BLUR), 0, 1)) * 100, 1)


def person_sharp(rgb, box):
    """Độ nét 0..100 của một người (khung chuẩn hoá), None nếu không đủ mép để đo.

    Chỉ nhìn phần đầu và thân ở giữa khung: hai bên khung là nền, mà lưới hay cây phía sau nét thì người vẫn có thể nhoè. Ở mỗi mép, so độ dốc
    trước và sau khi làm mờ thêm: mép nét sụt nhiều, mép vốn đã nhoè gần như không đổi. Lấy phân vị thấp, vì người chạy ngang bị nhoè các mép
    dọc trong khi mép ngang (viền áo, chữ) vẫn nét."""
    x, y, w, h = box
    g = _gray(_crop(rgb, (x, y, w, h * .6)))
    H, W = g.shape
    if min(H, W) < 12:
        return None
    a = cv2.GaussianBlur(g, (0, 0), 1.0)                 # bớt nhiễu ISO cao trước, không thì hạt nhiễu bị tính là nét
    b = cv2.GaussianBlur(a, (0, 0), 2.2)
    slope, soft = (cv2.magnitude(cv2.Sobel(v, cv2.CV_32F, 1, 0), cv2.Sobel(v, cv2.CV_32F, 0, 1)) for v in (a, b))
    side = np.abs((np.arange(W) + .5) / W - .5)
    inside = np.where((np.arange(H) / H < .3)[:, None], side < .16, side < .27)          # đầu hẹp hơn thân
    ridge = (slope >= cv2.dilate(slope, np.ones((3, 3), np.uint8)) * .98) & inside
    s, r = slope[ridge], slope[ridge] / (soft[ridge] + 1e-4)
    if len(s) < 40:
        return None
    r = r[s > max(.02, float(np.percentile(s, 60)))]
    if len(r) < 16:
        return None
    return round(float(np.clip((np.percentile(r, 30) - W_BLUR) / (W_SHARP - W_BLUR), 0, 1)) * 100, 1)


EDGE, FEET = .01, .02 # khung người cách mép ảnh dưới mức này (phần cạnh ảnh) là bị mép khung cắt; FEET: mép dưới
ENOUGH = .6           # người trọn khung phải nổi bật ít nhất bằng ngần này của người nổi bật nhất, không thì chỉ là người đứng xa phía sau
TALL, MOST = .2, 5    # xét nhiều nhất MOST người; người thấp hơn TALL của chiều cao ảnh thì không thay được người đứng trước


def lead(boxes, nets, whole=False):
    """Chủ thể là ai: người to, gần giữa, nét. -> số thứ tự, None nếu không có. nets: độ nét từng người (person_sharp).
    Người nhoè bị mép khung cắt mà phía sau có người được lấy nét thì chỉ là tiền cảnh, không phải chủ thể.
    whole: chỉ nhận người nằm trọn trong khung (thấy đủ đầu, chân) và đủ nổi bật."""
    if not len(boxes):
        return None
    x, y, w, h = np.float32(boxes).reshape(-1, 4).T
    nets = np.float32(nets)
    clear = np.clip(nets / max(30.0, float(nets.max())), 0, 1)
    inside = np.minimum.reduce([x, y, 1 - x - w, 1 - y - h - FEET + EDGE]) >= EDGE
    stands = w * h * (1 - .6 * np.abs(x + w / 2 - .5)) * (.25 + clear)
    if (focus := (nets >= 45) & (h >= TALL)).any():
        stands = np.where((clear < .4) & ~inside & ~focus, 0, stands)
    if whole:
        most = float((stands * (clear > .3)).max())
        stands = np.where(inside, stands, 0)
        if stands.max() <= ENOUGH * most:
            return None
    return int(np.argmax(stands))


def cut_where(box):
    """Mép khung cắt chỗ nào của người này: "đầu", "chân", "mép"; rỗng nếu thấy đủ."""
    x, y, w, h = box
    return ", ".join(t for t, m in (("cắt đầu", y), ("cắt chân", 1 - y - h - FEET + EDGE), ("cắt ở mép bên", min(x, 1 - x - w))) if m < EDGE)


def cast(rgb, people):
    """Những người đáng kể trong ảnh -> (khung (n, 4), độ nét từng người), to trước."""
    big = sorted((p["box"] for p in people or [] if p.get("conf", 1) >= .4), key=lambda b: -b[2] * b[3])[:MOST]
    return big, [person_sharp(rgb, b) or 0.0 for b in big]


def measured(a):
    """Kết quả phân tích này có độ nét theo cách đo hiện tại không."""
    return bool(a) and a.get("net", 1) >= MEASURE and "subj_sharp" in a


def _gray(rgb):
    return cv2.cvtColor(np.ascontiguousarray(rgb, np.float32), cv2.COLOR_RGB2GRAY)


def _crop(img, box, pad=0.0):
    """box chuẩn hoá (x, y, w, h) -> vùng ảnh (có nới pad theo tỉ lệ cạnh)."""
    H, W = img.shape[:2]
    x, y, w, h = box
    x0, y0 = int(max(0, (x - w * pad)) * W), int(max(0, (y - h * pad)) * H)
    x1, y1 = int(min(1, (x + w * (1 + pad))) * W), int(min(1, (y + h * (1 + pad))) * H)
    return img[y0:max(y1, y0 + 1), x0:max(x1, x0 + 1)]


def _iou(a, b):
    ax1, ay1, bx1, by1 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw = max(0.0, min(ax1, bx1) - max(a[0], b[0]))
    ih = max(0.0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    return inter / max(a[2] * a[3] + b[2] * b[3] - inter, 1e-9)


def _faces(faces, people):
    """Gộp mặt Haar + mặt suy ra từ người (vùng da ở đầu). -> [(x, y, w, h)] không trùng."""
    out = [tuple(f) for f in faces or []]
    for p in people or []:
        f = p.get("face")
        if f and all(_iou(f, g) < 0.2 for g in out):
            out.append(tuple(f))
    return out


def face_scores(rgb, faces, load=None):
    """Điểm nét của từng mặt -> [(x, y, w, h, điểm hoặc None)]. Mặt nhỏ đo lại trên bản 3000px (load(cạnh dài) -> rgb, float hoặc uint8)."""
    H = rgb.shape[0]
    hi = None
    res = []
    for f in faces:
        img = rgb
        if f[3] * H < FACE_MIN_PX and load:
            if hi is None:
                try:
                    hi = load(HIRES_SIDE)
                except Exception:  # noqa: BLE001
                    hi = rgb
            img = hi
        fh = f[3] * img.shape[0]
        sc = None
        if fh >= FACE_JUDGE_PX:
            c = _crop(img, f, 0.1)
            if c.dtype == np.uint8:                     # chỉ đổi sang float đúng khuôn mặt, không đổi cả bản lớn
                c = c.astype(np.float32) / 255
            if fh > FACE_CAP_PX:
                k = FACE_CAP_PX / fh
                c = cv2.resize(c, (max(1, int(c.shape[1] * k)), max(1, int(c.shape[0] * k))),
                               interpolation=cv2.INTER_AREA)
            sc = sharp_score(_gray(c))
        res.append((*[round(float(v), 4) for v in f], sc))
    return res


def judge_subject(rgb, people, subject):
    """-> {độ nét chủ thể, chủ thể có trọn trong khung không (None: ảnh không có người), bị cắt chỗ nào}.
    Không có người (hay người quá trơn để đo) thì đo nét ở vùng nổi bật, cuối cùng là cả ảnh."""
    boxes, nets = cast(rgb, people)
    k = lead(boxes, nets)
    box = None if k is None else boxes[k]
    s = None if k is None else nets[k] or None
    if s is None:
        s = sharp_score(_gray(_crop(rgb, subject_region(box, subject))))
    if s is None:
        s = sharp_score(_gray(rgb))
    whole = None if box is None else lead(boxes, nets, whole=True) is not None
    if whole is False and cut_where(box) == "cắt chân" and pose.feet_shown(rgb, box):           # đứng sát mép dưới: nhìn kỹ lại bàn chân
        whole = True
    return {"subj_sharp": s if s is not None else 0.0, "whole": whole, "cut": cut_where(box) if whole is False else ""}


def subject_region(box, subject):
    if box:
        x, y, w, h = box
        return (x, y, w, h * 0.6)
    if subject:
        x0, y0, x1, y1 = subject
        return (x0, y0, x1 - x0, y1 - y0)
    return (0.2, 0.2, 0.6, 0.6)


def analyze(rgb, faces_small=None, subject=None, people=None, load=None, fa=None):
    """Trả về dict điểm số. faces_small: mặt Haar chuẩn hoá (x, y, w, h); subject: (x0, y0, x1, y1);
    people: kết quả people.analyze_people; load(cạnh dài) -> rgb: để đo mặt nhỏ trên bản lớn hơn;
    fa: kết quả faceai.analyze (AI: độ mở mắt, nụ cười) hoặc None."""
    small = core.resize_long(rgb, SIZE)
    faces = _faces(faces_small, people)
    fq = face_scores(rgb, faces, load)
    judged = [f for f in fq if f[4] is not None]
    main = max(judged, key=lambda f: f[2] * f[3]) if judged else None
    L = core.to_lab(small)[..., 0]
    return {
        "has_face": bool(faces),
        "n_faces": len(faces),
        "faces_q": [list(f) for f in fq],
        "face_sharp": main[4] if main else None,
        **judge_subject(rgb, people, subject),
        "net": MEASURE,
        "L_median": round(float(np.median(L)), 1),
        "clip_hi": round(float(np.mean(L > 98)), 4),
        "clip_lo": round(float(np.mean(L < 3)), 4),
        "hash": ahash(small),
        "sig2": signature2(small),
        "people": people,
        **(eyes_part(fa) if fa is not None else {}),
    }


def eyes_part(fa):
    """Phần mắt, nụ cười trong kết quả phân tích. fa: kết quả faceai.analyze."""
    calm = {"eyes_open_calm": fa.get("eyes_open_calm"), "emotion": fa.get("emotion", 0)} if "eyes_open_calm" in fa else {}
    return {"ai": fa.get("ai", 1), "eyes_open": fa.get("eyes_open"), "smile": fa.get("smile"), "faces_ai": fa.get("faces", []), **calm}


def eyes_needed(items, cfg, squads=()):
    """Những ảnh phải biết mắt mở hay nhắm mới lọc được. Đo mắt tốn hơn cả phần còn lại nên chỉ đo khi dùng tới: mọi ảnh nếu loại theo
    ngưỡng mắt hoặc đang chấm khoảnh khắc (cần biết ai đang cười, hét), không thì chỉ ảnh nằm trong một nhóm (để chọn tấm đẹp nhất). squads: nhóm có sẵn, vd ảnh của từng cầu thủ."""
    if not eyes_check(cfg):
        return []
    if cfg.get("eyes_on") or cfg.get("moments"):
        return list(items)
    groups = group_items([i for i in items if not i.extra.get("nostack")], cfg) if group_mode(cfg) != "off" else []
    return list({id(i): i for g in (*groups, *squads) if len(g) > 1 for i in g}.values())


def score(a):
    """Điểm tổng 0..~100 (càng cao càng tốt) để chọn ảnh tốt nhất trong nhóm."""
    subj = a.get("subj_sharp", 0.0)
    face = a.get("face_sharp")
    s = 0.55 * subj + 0.45 * (face if face is not None else subj * 0.8)
    if a.get("has_face"):
        s += 8
    if a.get("whole") is False:             # cùng một pha thì tấm thấy đủ người đứng trước
        s -= 10
    s -= a["clip_hi"] * 60 + a["clip_lo"] * 40
    s -= abs(a["L_median"] - 55) * 0.15
    # mắt nhắm KHÔNG trừ ở đây (bật/tắt được, xét trong group_rank sau độ nét); mặt cười cộng nhẹ
    if a.get("smile") is not None:
        s += 3.0 * a["smile"]
    return float(s)


def reasons(a, cfg):
    """[(loại, mô tả)] các lý do loại theo cấu hình lọc. loại: noface/part/faceblur/subjblur/quality."""
    out = []
    if cfg.get("require_face") and not a.get("has_face"):
        out.append(("noface", "không có mặt"))
    if cfg.get("whole_on", True) and a.get("whole") is False:
        out.append(("part", "chủ thể bị " + (a.get("cut") or "mép khung cắt")))
    face = a.get("face_sharp")
    if cfg.get("face_blur_on") and face is not None and face < cfg.get("face_min", 40):
        out.append(("faceblur", f"mặt mờ (nét {face:.0f} < {cfg.get('face_min', 40):.0f})"))
    subj = a.get("subj_sharp", 0.0)
    if cfg.get("subj_blur_on", True) and subj < cfg.get("subj_min", 30):
        out.append(("subjblur", f"chủ thể mờ (nét {subj:.0f} < {cfg.get('subj_min', 30):.0f})"))
    eo = eyes_value(a, cfg)
    if cfg.get("eyes_on") and eo is not None and eo < cfg.get("eyes_min", 15):
        out.append(("eyes", f"mắt nhắm / lim dim (mở {eo:.0f} < {cfg.get('eyes_min', 15):.0f})"))
    if not cfg.get("clip_on", True):
        return out
    if a["clip_hi"] > cfg.get("max_clip_hi", 0.35):
        out.append(("quality", f"cháy sáng {a['clip_hi'] * 100:.0f}%"))
    if a["L_median"] < cfg.get("min_L_median", 8):
        out.append(("quality", "quá tối"))
    return out


def verdict(a, cfg):
    """Trả về (đạt?, lý do)."""
    r = reasons(a, cfg)
    return (not r), "; ".join(t for _, t in r)


def kind_of(a, cfg):
    """Loại lý do đầu tiên (để thống kê), None nếu đạt."""
    r = reasons(a, cfg)
    return r[0][0] if r else None


def describe(a):
    """Một dòng mô tả ngắn cho thanh thông tin / tooltip."""
    if not a or "subj_sharp" not in a:
        return ""
    face = a.get("face_sharp")
    if a.get("has_face"):
        fs = f"mặt nét {face:.0f}" if face is not None else "mặt nhỏ"
    else:
        fs = "không mặt"
    t = f"Chủ thể nét {a['subj_sharp']:.0f} · {fs}"
    if a.get("cut"):
        t += f" · {a['cut']}"
    if a.get("eyes_open") is not None:
        t += f" · mắt mở {a['eyes_open']:.0f}"
        if a.get("emotion"):
            t += " (đang biểu cảm)"
    from autoedit.library import moments
    return t + (f" · {moments.label(a)}" if moments.label(a) else "")
