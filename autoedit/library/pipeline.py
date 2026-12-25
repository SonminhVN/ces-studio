"""Các tác vụ nặng chạy trong tiến trình con: phân tích để lọc ảnh, và xuất ảnh."""
from __future__ import annotations

import io
import json
import multiprocessing
import os
import pickle
import time
import zipfile
import zlib

import cv2
import numpy as np
from PIL import Image

from autoedit import sysmem
from autoedit.engine import (accel, ai_style, ai_tone, automask, bodyshape, colorprofile, colorsync, core, cropai, cropping, develop, devlocal, flicker, highlight, masking,
                             photocache, retouch, skintone, smartdn, subject, watermark)
from autoedit.engine import icc as icc_lib
from autoedit.engine import raw as rawlib
from autoedit.library import cull, exporter, iptc
from autoedit.ai import faceai, moment, ort, people, players, skin

ANALYZE_SIDE = 1500
ANALYZE_MB = 350               # RAM một lượt phân tích cần thêm lúc cao nhất


def _threads(n):
    """Số nhân CPU mỗi phép tính trong tiến trình này được dùng."""
    develop.use_threads(n)
    if multiprocessing.get_start_method() != "fork":         # sau fork, OpenCV chờ các luồng không còn tồn tại rồi treo
        cv2.setNumThreads(n)


def worker_init():
    """Tiến trình phân tích / xuất chạy ưu tiên thấp hơn giao diện: lọc 2000 ảnh app vẫn mượt."""
    faceai.threads = people.threads = ort.cap = 1          # đã có một tiến trình cho mỗi nhân: mỗi tiến trình mà còn chia ra mọi nhân thì giành nhau
    _threads(1)
    sysmem.follow_app()
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)      # BELOW_NORMAL
        else:
            os.nice(5)
    except Exception:  # noqa: BLE001  (không đổi được mức ưu tiên: vẫn chạy bình thường)
        pass


class _Source:
    """Ảnh ở nhiều cỡ cho một lượt phân tích: file chỉ đọc một lần (ổ mạng), hai cỡ cùng ra một bản giải mã thì dùng chung."""

    def __init__(self, path):
        self.path, self.raw, self.u8, self.out, self.data = path, rawlib.is_raw(path), {}, {}, None
        if not self.raw:
            with open(path, "rb") as f:
                self.data = f.read()

    def __call__(self, side):
        if side not in self.out:
            size = side if self.raw else core.open_small(io.BytesIO(self.data), side).size
            if size not in self.u8:
                self.u8 = {size: core.load_u8(self.path, side, self.data)}
            self.out[side] = core.to_float(self.u8[size], side)
        return self.out[side]

    def half(self, side):
        """Bản vừa để đo độ nét mặt nhỏ: 8 bit nếu giải mã ra đã sát cỡ `side`, khỏi đổi cả ảnh sang float để dùng vài khuôn mặt."""
        if self.raw:
            return self(side)
        u8 = core.load_u8(self.path, side, self.data)
        return u8 if max(u8.shape[:2]) < side * 1.04 else core.to_float(u8, side)

    def sharp(self):
        """Bản lớn 8 bit để xem mắt của mặt nhỏ. Không thu nhỏ: chỉ vài khuôn mặt được cắt ra dùng."""
        return self(faceai.HIRES_SIDE) if self.raw else core.load_u8(self.path, faceai.HIRES_SIDE, self.data)


GPU_NETS = {"people": (people.NET, (1, 3, 416, 416)), "skin": (skin.NET, (1, 256, 256, 3)), "burn": (highlight.NET, (1, 6, 320, 480))}


def face_gpu(cfg):
    """Dò mặt có chạy GPU không: ô trong Cài đặt đang tick và máy này đo thấy GPU có lợi."""
    a = cfg["app"]
    return bool(a.get("face_gpu", True) and (a.get("face_gpu_test") or {}).get("use"))


def _use_gpu(cfg):
    """Các mô hình nào đo thấy GPU có lợi thì tiến trình này chạy bằng GPU."""
    faceai.use_gpu(face_gpu(cfg))
    a = cfg["app"]
    ort.on = frozenset((a.get("face_gpu_test") or {}).get("nets") or ()) if a.get("face_gpu", True) else frozenset()


def gpu_benchmark():
    """Đo ở tiến trình phân tích -> {tên mô hình: (ms CPU, ms GPU hoặc None)}. "face" là dò mặt."""
    r = np.random.default_rng(0)
    return {"face": faceai.benchmark(), **{k: net.benchmark(r.random(shape, np.float32) * (255 if k == "people" else 1)) for k, (net, shape) in GPU_NETS.items()}}


def _look_faces(rgb):
    """Mặt trong ảnh phân tích, tìm trên bản nhỏ của nó. -> (toạ độ px trên bản nhỏ cho subject_box, toạ độ trên rgb cho faceai.analyze)."""
    small = core.resize_long(rgb, subject.ANALYZE_SIZE)
    found = faceai.detect(small)
    return [tuple(int(round(v)) for v in f["box"]) for f in found[:8]], faceai.scaled(found, max(rgb.shape[:2]) / max(small.shape[:2]))


def eyes_job(path, cfg):
    """Chỉ phần mắt, nụ cười của một ảnh đã phân tích -> phần thêm vào kết quả phân tích."""
    _use_gpu(cfg)
    src = _Source(path)
    try:
        rgb = src(ANALYZE_SIDE)
        return {"more": cull.eyes_part(faceai.analyze(rgb, _look_faces(rgb)[1], src.sharp))}
    except Exception:  # noqa: BLE001  (lỗi mô hình mặt -> lọc như không có mặt nào chấm được)
        return {"more": {"ai": faceai.AI_VERSION, "eyes_open": None, "smile": None, "faces_ai": []}}


def moment_job(path, cfg):
    """Nhận loại khoảnh khắc của một ảnh đã phân tích -> phần thêm vào kết quả phân tích."""
    _use_gpu(cfg)
    try:
        return {"more": {"moment": moment.read(_Source(path)(ANALYZE_SIDE))}}
    except Exception:  # noqa: BLE001  (lỗi mô hình -> coi như ảnh không rõ loại, lọc vẫn chạy)
        return {"more": {"moment": {"v": moment.VERSION, "kind": "other", "sure": 0, "worth": 0.4}}}


def flicker_job(paths, sens):
    """Dò nháy đèn một loạt chụp -> {đường dẫn: kết quả của flicker.analyse}. Ảnh không đọc được thì bỏ khỏi loạt."""
    ms = {}
    for p in paths:
        try:
            ms[p] = flicker.measure(p)
        except Exception:  # noqa: BLE001
            pass
    return dict(zip(ms, flicker.analyse(list(ms.values()), sens)))


def mask_job(path, kinds, cfg):
    """Tìm da, dáng người, vùng cháy của một ảnh (engine/automask.py) rồi cất cạnh ảnh."""
    photocache.use(cfg)
    _use_gpu(cfg)
    return [automask.make(path, k) is not None for k in kinds]


def analyze_job(path, cfg, eyes=False):
    """Chấm một ảnh để lọc. eyes: đo luôn mắt nhắm, nụ cười (tốn hơn cả phần còn lại, xem cull.eyes_needed)."""
    t0 = time.time()
    _use_gpu(cfg)
    src = _Source(path)
    rgb = src(ANALYZE_SIDE)
    try:
        dets = people.detect(rgb)          # chạy mô hình người một lần, dùng chung cho mọi bước lọc
    except Exception:  # noqa: BLE001  (thiếu/hỏng mô hình -> tìm chủ thể bằng HOG, lọc không dùng người)
        dets = None
    eyes, small_faces, found = eyes and faceai.eyes_available(), None, None
    if eyes:
        try:
            small_faces, found = _look_faces(rgb)          # tìm mặt một lần, dùng cho cả chủ thể lẫn mắt
        except Exception:  # noqa: BLE001  (lỗi mô hình mặt -> lọc như trước, không chấm mắt)
            eyes = False
    box, faces = subject.subject_box(rgb, small_faces, dets)
    pp = people.analyze_people(rgb, faces, dets) if dets is not None else None
    fa = None
    if eyes:
        try:
            fa = faceai.analyze(rgb, found, src.sharp)
        except Exception:  # noqa: BLE001  (lỗi mô hình mặt -> lọc như trước, không chấm mắt)
            fa = None
    a = cull.analyze(rgb, faces, box, pp, load=src.half, fa=fa)
    ok, reason = cull.verdict(a, cfg["cull"])
    return {
        "analysis": a,
        "score": round(cull.score(a), 2),
        "cull_ok": ok,
        "cull_reason": reason,
        "subject": [round(v, 4) for v in box] if box else None,
        "faces": [[round(v, 4) for v in f] for f in faces],
        "t": round(time.time() - t0, 2),
        "truncated": core.is_truncated(path),
    }


def _noresize(cfg):
    return {**cfg, "output": {**cfg["output"], "max_long_edge": 0}}


def seed_of(path):
    return zlib.crc32(os.path.basename(path).encode("utf-8"))


def render(rgb, edit=None, auto=False, target=None, cfg=None, crop=None, nr_scale=1.0, px_scale=1.0,
           seed=0, logo=True, cam=None, compose=None, path=None):
    """Dựng ảnh cuối: bù màu theo máy → auto màu → lens → transform → spot/red eye → chỉnh tay → mask → crop
    → nét/vignette/grain → thiết kế tab Edit (compose: file .apd) → logo. Dùng chung cho preview và xuất file."""
    return render_stages(rgb, edit, auto, target, cfg, crop, nr_scale, px_scale, seed, logo, cam,
                         compose=compose, path=path)["out"]


def render_stages(rgb, edit=None, auto=False, target=None, cfg=None, crop=None, nr_scale=1.0, px_scale=1.0,
                  seed=0, logo=True, cam=None, base_done=False, compose=None, stop=None, own=False, path=None, regions=None,
                  memo=None, size=None):
    """Như render() nhưng trả thêm ảnh trung gian: "geom" (sau lens/transform/spot, trước chỉnh màu) và
    "graded" (sau chỉnh màu + mask, trước crop) — tab Develop dùng để vẽ mask, chọn nguồn spot...
    stop: hàm kiểm tra giữa các bước; trả True thì bỏ dở và trả về None (preview có việc gấp hơn).
    path: file ảnh, để tìm kết quả AI của Masking và Nắn dáng (regions: đã chuẩn bị sẵn); thiếu cả hai thì hai phần đó không có tác dụng.
    size: (rộng, cao) muốn có khi ảnh được AI phục hồi nét sau crop: phóng to cùng lúc với thêm nét, trước khi gắn logo.
    memo (develop.Latest): bước nào có thiết lập y như lần dựng trước của CÙNG ảnh rgb thì lấy lại kết quả (đang kéo thanh).
    own: rgb là [ảnh], được lấy ra dùng và ghi đè từng bước, không giữ ảnh trung gian (xuất file: đỡ RAM vài lần)."""
    edit = develop.effective(edit)
    hold = rgb if own else [rgb]
    del rgb
    if not base_done:
        hold.append(base_auto(hold.pop(), auto, target, cfg, cam, edit, own))
    stop = stop or (lambda: False)
    (lift, masks), once = masking.first(develop.get(edit, "masks")), develop.once
    seen = None if memo is None else _steps(edit)
    regions = regions or path and automask.Regions(path, edit)
    rgb = once(memo, ("geom", seen and seen[0], seen and regions and regions.shape_stamp()), lambda: before_color(hold.pop(), edit, regions))
    geom = None if own else rgb
    if stop():
        return None
    rgb = once(memo, ("colour", seen and seen[1]), lambda: develop.apply_global(rgb, edit, nr_scale, own=own, memo=memo))
    if stop():
        return None
    if lift:                                   # ngược sáng: nâng người trước, để Auto trắng da đo trên mặt đã đủ sáng
        rgb = once(memo, ("lift", seen and seen[1], seen and json.dumps(lift, sort_keys=True), seen and regions and regions.stamp(lift)),
                   lambda: masking.apply(rgb, lift, nr_scale, own=own, regions=regions))
        if stop():
            return None
    toned = [skintone.MASK] if skintone.active(edit) else []
    if toned:
        rgb = once(memo, ("skin", seen and seen[3], seen and regions and regions.stamp(toned + lift)),
                   lambda: skintone.run(rgb, edit, regions, own))
        if stop():
            return None
    if masks:
        rgb = once(memo, ("masks", seen and seen[2], seen and regions and regions.stamp(toned + lift + masks)),
                   lambda: masking.apply(rgb, masks, nr_scale, own=own, regions=regions))
    graded = None if own else rgb
    rgb = cropping.apply_crop(rgb, crop)
    rgb = develop.apply_output(rgb, edit, px_scale, seed, own=own)
    crisp = path and cropai.key(edit, path, crop)
    if crisp:
        rgb = cropai.apply(rgb, crisp, size)
    if compose and os.path.isfile(compose):         # ghép khung / lớp thiết kế của module Edit
        from autoedit.design import compose as composelib
        rgb = composelib.apply_file(rgb, compose)
    if logo:
        rgb, _ = core.apply_logo(rgb, cfg["logo"], own)
    return {"out": rgb, "geom": geom, "graded": graded}


def _steps(edit):
    """Dấu nhận biết thiết lập của từng bước -> (trước chỉnh màu, tới hết chỉnh màu, tới hết Masking, tới hết Auto trắng da)."""
    late = {*develop.OUTPUT_KEYS, *skintone.KEYS, "masks"}
    colour = {k: v for k, v in edit.items() if k not in late}
    geometry = {k: v for k, v in colour.items() if k not in develop.COLOUR_KEYS}
    toned = [colour, [edit.get(k) for k in skintone.KEYS], masking.first(edit.get("masks"))[0]]
    return tuple(json.dumps(x, sort_keys=True, default=str) for x in (geometry, colour, [toned, edit.get("masks")], toned))


def before_color(rgb, edit, regions=None):
    """Các bước làm trên cả ảnh, đứng trước chỉnh màu. regions (automask.Regions): thiếu thì không nắn dáng."""
    if regions:
        rgb = highlight.apply(rgb, edit, regions.burn())    # dựng lại vùng cháy: đầu tiên, vì mọi bước sau đều cần màu và sáng tối đúng
    rgb = retouch.apply(rgb, edit)                          # tab Retouch: trên ảnh gốc, trước mọi chỉnh hình / màu
    if regions:
        rgb = regions.reshape(rgb)                          # Nắn dáng: trước Lens / Transform, nên đổi hai mục đó không phải nắn lại
    rgb = devlocal.apply_lens(rgb, edit)                    # Lens: sắc sai, viền màu, tối góc ống kính
    rgb = devlocal.apply_geometry(rgb, edit)                # méo ống kính + Upright/Transform + xoay
    rgb = devlocal.apply_spots(rgb, develop.get(edit, "spots"))
    return devlocal.apply_redeye(rgb, develop.get(edit, "redeye"))


def load(path, side, edit, light=False):
    """Ảnh nền cỡ nhỏ của preview, đã áp Smart Denoise nếu ảnh đã chạy xong. light: ảnh RAW thì lấy JPG nhúng cho nhanh,
    chỉ dùng khi không chỉnh gì: thông số đo trên bản giải mã mà áp lên JPG nhúng thì có thể cháy hoặc tối hẳn."""
    return smartdn.apply(core.load_rgb(path, side, develop=not light), path, develop.effective(edit))


def base_auto(rgb, auto, target, cfg, cam=None, edit=None, own=False):
    """Phần đứng đầu: khử nháy đèn (nếu bật), bù màu theo máy (ma trận), khớp màu theo preset/ảnh mẫu."""
    rgb = flicker.apply(rgb, develop.effective(edit), own)
    if cam is not None:
        rgb = colorprofile.apply_matrix(rgb, cam)
    if auto and target is not None:
        rgb, _ = core.process_array(rgb, target, _noresize(cfg), color=True, logo=False)
    return rgb


_style = None, None
UNBURN_MOST = .004            # cháy thêm so với ảnh gốc dưới 0,4 % diện tích thì mắt không thấy
UNBURN = ((0, 0, 0), (-15, 0, 0), (-30, -8, 0), (-45, -15, 0), (-60, -25, -.1), (-70, -35, -.2), (-80, -45, -.35), (-90, -60, -.5))      # Highlights, Whites, Exposure: thử từ nhẹ tới mạnh


def tone_image(path, edit, auto, target, cfg, cam):
    """Ảnh mà mọi nút AI Auto đem đo (Develop, Quick Develop, FULL AUTO, Live Ingest), để cùng một ảnh luôn ra cùng bộ số: cùng cỡ, ảnh RAW
    giải mã thật, đã khử nháy, chỉnh ống kính, xoay, xoá vết. Không kể khử nhiễu, màu da, vùng cháy, nắn dáng: các phần đó chạy nền, xong lúc nào không biết trước."""
    return before_color(base_auto(core.load_rgb(path, 512, develop=True), auto, target, cfg, cam, edit), develop.effective(edit))


def tone_job(path, edit, auto, target, cfg, cam, style=None, recolour=False):
    """AI Auto Tone cho một ảnh -> các thanh Basic, kèm "seen": số đo để thống nhất trong loạt chụp (settle.py). style: StyleMemory đã đóng gói (pickle), chung cho cả loạt nên mỗi
    tiến trình chỉ mở một lần."""
    photocache.use(cfg)
    global _style
    if style != _style[0]:
        _style = style, style and pickle.loads(style)
    res, seen = ai_tone.auto_tone(tone_image(path, edit, auto, target, cfg, cam), edit, style=_style[1], recolour=recolour, with_info="seen")
    return {**res, "seen": seen}


def scene_job(path, edit, auto, target, cfg, cam):
    """Đặc trưng cảnh của một ảnh, đo như lúc AI Auto Tone chạy: để học khi ảnh được chỉnh từ lần mở app trước."""
    photocache.use(cfg)
    emb = ai_tone.analyze(tone_image(path, edit, auto, target, cfg, cam), ai_tone.undo(ai_tone.undo(edit, "auto_lum"), "auto_mix"))["emb"]
    return "" if emb is None else ai_style.pack(emb)


def full_job(path, edit, auto, target, cfg, cam, style=None):
    """FULL AUTO cho một ảnh (đã khử nháy, nếu có): AI Auto Tone, Auto của Color Mixer, trắng da nhẹ, và Smart Denoise nếu ảnh có nhiễu."""
    tone = tone_job(path, edit, auto, target, cfg, cam, style, recolour=True)
    return {**tone, **skintone.AUTO, **smartdn.advise(path)}


def unburn_job(path, edit, auto, target, cfg, cam):
    """Ảnh đã chỉnh mà cháy sáng thì hạ Highlights, Whites, rồi mới tới Exposure, vừa đủ để hết. -> các thanh cần đổi, {} nếu ảnh ổn.
    Chỗ ảnh gốc đã trắng xoá thì không tính: hạ xuống chỉ ra màu xám."""
    photocache.use(cfg)
    rgb = core.shrink(tone_image(path, edit, auto, target, cfg, cam), 400)
    e = develop.effective(edit)

    def burnt(img):
        return (img.min(-1) > .985) | (img.max(-1) > .998) & (img.min(-1) > .9)
    fine = ~burnt(rgb)                                       # chỗ ảnh gốc còn chi tiết

    def share(new):
        return float((burnt(develop.apply_global(rgb, {**e, **new, "auto": False})) & fine).mean())
    now = {k: float(e.get(k) or 0.0) for k in ("highlights", "whites", "exposure")}
    for hi, wh, ex in UNBURN:
        new = {k: round(max(v + d, lo), 2) for (k, v), d, lo in zip(now.items(), (hi, wh, ex), (-100.0, -100.0, -5.0)) if d}
        if share(new) <= UNBURN_MOST:
            break
    return new


def color_sample(path, edit, auto, target, cfg, cam):
    """Mẫu màu của một ảnh để đồng bộ với các ảnh khác góc máy (engine/colorsync.py)."""
    rgb = base_auto(core.load_rgb(path, 1000), auto, target, cfg, cam, edit)
    return colorsync.sample(rgb, people.detect(rgb) or [], faceai.detect(rgb))


def mix_job(path, edit, auto, target, cfg, cam, parts=("hue", "sat", "lum")):
    """Auto của Color Mixer cho một ảnh -> các thanh HSL. Nút Auto trong Develop, Quick Develop và FULL AUTO đều đo trên cùng ảnh này."""
    photocache.use(cfg)
    return ai_tone.mixer(tone_image(path, edit, auto, target, cfg, cam), edit, parts)


def dup_sig_job(path):
    """Chỉ tính chữ ký ảnh trùng (cho ảnh đã phân tích bằng bản cũ, chưa có "sig2") — nhanh hơn phân tích lại."""
    return cull.signature2(core.load_rgb(path, cull.SIZE))


PLAYER_MB = 500


def player_job(path, boxes, cfg):
    """Tả từng người trong ảnh để nhận dạng cầu thủ (ai/players.py) rồi cất cạnh ảnh; đã cất thì thôi. boxes: khung người lúc phân tích."""
    photocache.use(cfg)
    if photocache.find(path, players.VERSION, players.EXT):
        return
    got = players.look(core.load_rgb(path, players.SIDE), boxes)

    def write(tmp):
        with open(tmp, "wb") as f:                  # đưa tên file thì numpy tự thêm đuôi .npz
            np.savez_compressed(f, **got)
    photocache.save(path, players.VERSION, players.EXT, write)


def player_groups(shots, join, cfg):
    """shots: [(đường dẫn, giờ chụp, máy[, chủ thể trọn khung])] đã qua player_job. -> cầu thủ thứ mấy của từng ảnh (0 = nhiều ảnh nhất), None = không có ai."""
    from autoedit.library import players as squad
    photocache.use(cfg)
    none, out = players.look(np.zeros((8, 8, 3), np.float32), []), []
    for path, when, camera, *fine in shots:
        file = photocache.find(path, players.VERSION, players.EXT)
        got = none
        if file:
            try:
                with np.load(file) as z:
                    got = {k: z[k] for k in none}
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):      # file hỏng: coi như ảnh không có ai
                pass
        out.append(squad.Shot(path, when, camera, got, *fine))
    return squad.gather(out, join, cfg["cull"].get("whole_on", True))


def export_scale(w, h, crop, cfg_or_long_edge, edit=None):
    """Hệ số thu nhỏ ảnh gốc khi xuất (<= 1), theo Image Sizing của tab Export (cfg["export"]).
    Nhận cả cfg (dict) lẫn số cạnh dài kiểu cũ."""
    if isinstance(cfg_or_long_edge, dict):
        es = exporter.settings(cfg_or_long_edge.get("export"), cfg_or_long_edge.get("output"))
    elif cfg_or_long_edge:
        es = {"resize_on": True, "resize_mode": "long", "resize_w": cfg_or_long_edge, "no_enlarge": True}
    else:
        return 1.0
    return min(1.0, exporter.output_scale(w, h, crop, es, cropai.enlarge(edit, crop)))


def _export_image(job, side=None):
    """Dựng ảnh xuất. side: bản xem trước, giới hạn cạnh dài. -> (rgb, exif, icc, thiết lập, (rộng, cao) của file thật)."""
    cfg = job["config"]
    photocache.use(cfg)
    es = exporter.settings(job.get("export"), cfg.get("output"))
    crop = job.get("crop")
    up, gpu = cropai.enlarge(job.get("edit"), crop), cfg["app"].get("ai_gpu", True)
    if side:
        with rawlib.header(job["src"]) as im:
            icc, exif, (w, h) = im.info.get("icc_profile"), None, im.size
            w, h = (h, w) if im.getexif().get(0x0112, 1) >= 5 else (w, h)
        rgb = core.load_rgb(job["src"], min(max(w, h), round(1.3 * side / min(crop[2:]))) if crop else side, develop=True)
    else:
        def fit(w, h):                                 # xuất nhỏ hơn gốc: thu nhỏ ngay lúc đọc, không dựng ảnh cỡ gốc
            k = 1.0 if smartdn.active(develop.effective(job.get("edit"))) else min(1.0, exporter.output_scale(w, h, crop, es, up))
            return max(1, round(w * k)), max(1, round(h * k))
        rgb, exif, icc, (w, h) = core.load_image(job["src"], headroom=True, fit=fit)
    rgb = smartdn.apply(rgb, job["src"], develop.effective(job.get("edit")), compute=not side,
                        gpu=gpu, own=not side)
    if up > 1 and not side:
        cropai.make(job["src"], job.get("edit"), crop, gpu)
    f = exporter.output_scale(w, h, crop, es, up)
    k = min(1.0, f)
    x0, y0, x1, y1 = cropping.crop_box(crop, max(1, round(w * k)), max(1, round(h * k))) if crop else (0, 0, round(w * k), round(h * k))
    size = max(1, round((x1 - x0) * max(1.0, f))), max(1, round((y1 - y0) * max(1.0, f)))
    view = min(1.0, side / max(size)) if side else 1.0        # xem trước nhỏ hơn file thật bao nhiêu
    pre = min(1.0, f * view)
    final = max(1, round(size[0] * view)), max(1, round(size[1] * view))
    small = max(1, round(w * pre)), max(1, round(h * pre))
    if pre < 1 and rgb.shape[1::-1] != small:   # thu nhỏ trước để xử lý nhanh (ảnh cho web)
        rgb = cv2.resize(rgb, small, interpolation=cv2.INTER_AREA)
    auto = job.get("auto", job.get("color", True))
    hold = [rgb]
    del rgb
    out = render_stages(hold, job.get("edit"), auto, job.get("target"), cfg, crop, nr_scale=pre, px_scale=pre / k, seed=seed_of(job["src"]), size=final if f > 1 else None,
                        logo=job.get("logo", True), cam=job.get("cam"), compose=job.get("compose"), own=True, path=job["src"])["out"]
    if f > 1 and out.shape[1] < final[0]:     # phóng to thường (bỏ "Không phóng to", ảnh không dùng AI phục hồi nét)
        out = cv2.resize(out, final, interpolation=cv2.INTER_CUBIC)
    if view == 1:
        out = exporter.output_sharpen(out, es, own=True)
    if job.get("watermark"):            # watermark từ Watermark Editor (gắn trên ảnh đã đúng cỡ xuất, như LrC)
        out, _box = watermark.apply(out, watermark.scaled(job["watermark"], view), job.get("logo_path"), own=True)
    return out, exif, icc, es, size


def _export_bytes(job, out, exif, icc, es):
    info = iptc.for_export({**iptc.read(job["src"]), **(job.get("iptc") or {})}, es)
    if info and es.get("limit_on"):       # chừa chỗ cho caption để file vẫn vừa giới hạn dung lượng
        es = {**es, "limit_kb": max(20, int(es["limit_kb"]) - 4 - sum(len(v.encode("utf-8")) for v in info.values()) // 400)}
    jpg = es.get("format", "jpg") == "jpg"
    data = exporter.encode(out, es, exporter.filter_exif(exif, es), icc, iptc.packet(info) if info and not jpg else None)
    return iptc.embed(data, info) if info and jpg else data


def export_job(job):
    """job: src, dst, crop, auto (hoặc color), edit, logo, target, config, cam (ma trận máy), compose (.apd),
    export (thiết lập tab Export: định dạng, cỡ, làm nét, metadata... — xem library/exporter.py),
    iptc (caption chưa ghi được vào file gốc; bình thường caption đọc thẳng từ file gốc)."""
    t0 = time.time()
    accel.configure(job["config"]["app"].get("gpu", False))     # tiến trình xuất là tiến trình riêng: bật GPU theo cài đặt
    _threads(job.get("threads", 1))
    out, exif, icc, es, _size = _export_image(job)
    hold = [out]
    del out
    data = _export_bytes(job, hold, exif, icc, es)
    exporter.write(job["dst"], data)
    return {"t": round(time.time() - t0, 2), "dst": job["dst"], "bytes": len(data)}


def export_cost(job, w=6000, h=4000):
    """RAM (MB) một việc xuất cần lúc cao nhất, cho JobPool. w, h: cỡ ảnh gốc. Hệ số lấy từ đo thật (byte trên mỗi điểm ảnh)."""
    e = develop.effective(job.get("edit"))
    mp = w * h / 1e6
    k = export_scale(w, h, job.get("crop"), {"export": job.get("export"), "output": job["config"].get("output")}, e) ** 2
    per = 28 if develop.get(e, "nr_lum") > 0 else 20
    if cropai.active(e, job.get("crop")):         # ảnh ra to hơn phần crop, thêm lớp nét
        per = max(per, 24 + round(40 * job["crop"][2] * job["crop"][3] * cropai.enlarge(e, job["crop"]) ** 2))
    if smartdn.active(e):
        per, k = max(per, 32), 1.0
    if job.get("auto") and job.get("target") is not None:
        per = max(per, 60)
    if develop.get(e, "masks") or job.get("compose") or retouch.active(e) or bodyshape.part(e) or skintone.active(e):
        per = max(per, 40)
    if rawlib.is_raw(job["src"]):
        per, k = max(per, 30), max(k, .8)
    return round(120 + mp * (per * k + 5))


def export_preview(job, side):
    """Bản xem trước của file xuất -> (rgb, (rộng, cao) file thật, dung lượng ước tính)."""
    out, _exif, icc, es, size = _export_image(job, side)
    n = len(exporter.encode(out, {**es, "limit_on": False}, None, icc))
    n *= (size[0] * size[1] / (out.shape[0] * out.shape[1])) ** (.82 if es["format"] in exporter.LOSSY else .95)
    if es["format"] in exporter.LOSSY and es["limit_on"]:
        n = min(n, es["limit_kb"] * 1024)
    return out, size, int(n)


def export_exact(job):
    """Dựng thử đúng như file xuất nhưng không ghi ra đĩa -> (rgb của file đã nén, số byte)."""
    out, exif, icc, es, _size = _export_image(job)
    data = _export_bytes(job, out, exif, icc, es)
    if es["format"] in exporter.LOSSY:
        out = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), np.float32) / 255.0
        if es["colorspace"] in icc_lib.SPACES:            # màn hình của app là sRGB
            out = icc_lib.convert(out, es["colorspace"], "srgb")
    return out, len(data)
