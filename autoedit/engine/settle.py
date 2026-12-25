"""Thống nhất Auto Tone trong một loạt chụp: các tấm chụp liền nhau mà ảnh gốc sáng như nhau thì dùng chung một bộ thanh.

AI Auto Tone đo sáng theo khuôn mặt. Giữa hai tấm liền nhau người ta quay đầu, một tấm dò ra mặt tấm kia không, nên số đo nhảy: xem riêng thì tấm
nào cũng được, xem cả loạt thì tấm sáng tấm tối (đo trên ảnh chạy bộ: 11 % số cặp liền nhau lệch hơn 10 / 255 dù ảnh gốc gần như một). Người chỉnh
ảnh chỉnh một tấm rồi chép cho cả loạt; ở đây cũng vậy, tấm mẫu là tấm nằm giữa về độ sáng, tính theo độ đáng tin của số đo."""
from __future__ import annotations

from autoedit.engine import colormatch
from autoedit.engine.ai_tone import TONE_SET

NEAR = 15.0                   # hai tấm liền nhau cách nhau tối đa bấy nhiêu giây
LIKE = .022                   # số đo của ảnh gốc (0..1) lệch dưới mức này là "sáng như nhau"
DRIFT = .035                  # ... so với tấm đầu loạt: để loạt dài không trôi dần sang cảnh khác
KEYS = ("med", "p25", "p75", "r", "g", "b")
SHARED = (*TONE_SET, *colormatch.HSL_KEYS, "auto_lum", "auto_mix", "own")        # các thanh do Auto đặt, được dùng chung; own: phần thói quen đã cộng


def seen(raw, out, faces):
    """Số đo của một ảnh để so với các tấm bên cạnh. raw, out: ảnh nhỏ trước và sau Auto Tone. faces: khung mặt chuẩn hoá."""
    from autoedit.engine import develop as dv
    st = dv._tone_stats(raw)
    r, g, b = (float(v) for v in raw.reshape(-1, 3).mean(0))
    return {**{k: float(st[k]) for k in ("med", "p25", "p75")}, "r": r, "g": g, "b": b, "out": float(out.mean()),
            "trust": .02 + sum(f[2] * f[3] for f in faces or ()) ** .5}


def _like(a, b, most):
    return all(abs(a[k] - b[k]) < most for k in KEYS)


def runs(shots):
    """shots: [(giờ chụp, máy, số đo seen(), thiết lập nền)] theo thứ tự bất kỳ -> các loạt từ hai tấm trở lên, mỗi loạt là các số thứ tự."""
    out = []
    for i in sorted((i for i, s in enumerate(shots) if s[2]), key=lambda i: (str(shots[i][1]), shots[i][0] or 0)):
        when, camera, now, base = shots[i]
        if out and when:
            first, last = shots[out[-1][0]], shots[out[-1][-1]]
            if last[0] and last[1] == camera and when - last[0] <= NEAR and base == last[3] and _like(now, last[2], LIKE) and _like(now, first[2], DRIFT):
                out[-1].append(i)
                continue
        out.append([i])
    return [r for r in out if len(r) > 1]


def leader(group):
    """group: các số đo seen() của một loạt -> tấm mẫu: trung vị của độ sáng sau Auto Tone, tấm thấy mặt rõ thì nặng ký hơn."""
    order = sorted(range(len(group)), key=lambda i: group[i]["out"])
    half, total = sum(s["trust"] for s in group) / 2, 0.0
    for i in order:
        total += group[i]["trust"]
        if total >= half:
            return i
    return order[-1]


def base_of(edit):
    """Phần thiết lập ảnh hưởng tới kết quả Auto mà không phải do Auto đặt: hai tấm khác nhau ở đây thì không dùng chung thanh được."""
    mine = {k for m in ("auto_mix", "auto_lum") for k, _a, _b in (edit or {}).get(m) or []}
    skip = set(TONE_SET) | {"auto_mix", "auto_lum", "crop"} | mine
    return repr(sorted((k, v) for k, v in (edit or {}).items() if k not in skip and not k.startswith(("skin_", "sd_", "fl_", "hist"))))


def even(shots, results):
    """results: kết quả Auto của từng ảnh trong shots (dict, hoặc None nếu lỗi). -> kết quả đã thống nhất, cùng thứ tự."""
    results = list(results)
    for run in runs(shots):
        run = [i for i in run if results[i]]
        if len(run) < 2:
            continue
        best = results[run[leader([shots[i][2] for i in run])]]
        for i in run:
            results[i] = {**{k: v for k, v in results[i].items() if k not in SHARED}, **{k: v for k, v in best.items() if k in SHARED}}
    return results
