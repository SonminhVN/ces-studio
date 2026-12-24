"""Vùng da và dáng của mọi người trong ảnh (MediaPipe Selfie Multiclass 256 x 256: nền, tóc, da người, da mặt, quần áo, vật khác).

Mô hình nhìn ô vuông nhỏ, nên chạy riêng cho từng người (khung của people.detect) rồi ghép lại: người đứng xa trong ảnh sân bóng
vẫn được nhận ra tay, chân, mặt. Một lượt ra cả hai vùng: "Da" cho Masking và Auto trắng da (engine/skintone.py), "Dáng người" cho mask
nâng người của AI Auto Tone (engine/ai_tone.py).

Mô hình học chủ yếu từ ảnh chân dung nên hay tưởng chân rám nắng là quần màu da: _legs() tìm lại chân theo màu da của chính người đó."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import ort, people

SIZE = 256                      # cạnh ô đưa vào mô hình
MODEL = paths.model("skin_multiclass.onnx")
BACK, HAIR, BODY, FACE, CLOTH = 0, 1, 2, 3, 4        # thứ tự lớp trong kết quả
MOST = 24                       # số người nhiều nhất, lấy từ người to nhất
MARGIN = .6                     # nửa cạnh ô = từng này lần cạnh dài của khung người
SHARE = .62                     # người thấp hơn không quá mức này mà nằm trọn trong ô của người khác thì khỏi cần ô riêng
HIP = .55                       # gấu quần đùi luôn thấp hơn mức này của chiều cao; quần dài màu da bắt đầu cao hơn nên không bị nhầm là chân
LUMA = np.float32([.2126, .7152, .0722])

_run, _lock = None, threading.Lock()


def _net():
    global _run
    with _lock:
        if _run is None:
            data = paths.read_model(MODEL).tobytes()
            try:
                s = ort.session(data)                 # mỗi người một luồng, chạy song song
                name = s.get_inputs()[0].name
                _run = lambda x: s.run(None, {name: x})[0]
            except Exception:  # noqa: BLE001   thiếu onnxruntime: dùng OpenCV
                n, use = cv2.dnn.readNetFromONNX(np.frombuffer(data, np.uint8)), threading.Lock()

                def _run(x):
                    with use:
                        n.setInput(x)
                        return n.forward()
    return _run


def release():
    """Trả lại bộ nhớ của mô hình."""
    global _run
    with _lock:
        _run = None


def _step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _plan(dets, W, H):
    """-> [(tâm x, tâm y, nửa cạnh, [khung người trong ô])], đơn vị điểm ảnh. Người đứng sát nhau dùng chung ô."""
    out = []
    for x, y, w, h, *_ in sorted(dets, key=lambda d: -d[2] * d[3])[:MOST]:
        x, y, w, h = x * W, y * H, w * W, h * H
        half, box = max(MARGIN * max(w, h), 8), (x, y, x + w, y + h)
        for cx, cy, r, boxes in out:
            if half > SHARE * r and box[0] >= cx - r and box[1] >= cy - r and box[2] <= cx + r and box[3] <= cy + r:
                boxes.append(box)
                break
        else:
            out.append((x + w / 2, y + h / 2, half, [box]))
    return out


def _tile(rgb, cx, cy, r):
    """Ô vuông tâm (cx, cy), nửa cạnh r của ảnh, thu về SIZE x SIZE."""
    s = 2 * r / SIZE
    x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
    part, k = rgb[y0:int(cy + r) + 2, x0:int(cx + r) + 2], max(1, int(s))
    if k > 1:                                              # thu nhỏ nhiều: gộp điểm trước cho khỏi răng cưa
        part = cv2.resize(part, (max(1, part.shape[1] // k), max(1, part.shape[0] // k)), interpolation=cv2.INTER_AREA)
    M = np.array([[s / k, 0, (cx - r - x0) / k], [0, s / k, (cy - r - y0) / k]])
    return np.clip(cv2.warpAffine(part, M, (SIZE, SIZE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP), 0, 1).astype(np.float32)


def _legs(tile, prob, boxes, cx, cy, r):
    """Độ chắc là da (0..1) sau khi tìm lại chân: vùng dưới hông, trong dáng người, cùng tông với da mặt và tay đã nhận của chính người đó
    (dưới sân chân hay vàng hơn mặt). Mô hình càng không ngờ là da thì đòi màu càng khớp, để quần kaki, quần nâu không lọt vào."""
    skin = prob[..., BODY] + prob[..., FACE]
    y = tile @ LUMA
    cb, cr = (tile[..., 2] - y) / 1.8556, (tile[..., 0] - y) / 1.5748
    out = skin
    for box in boxes:
        a, b, c, d = (int(np.clip((v - q + r) / (2 * r) * SIZE, 0, SIZE)) for v, q in zip(box, (cx, cy, cx, cy)))
        h, seen = d - b, None
        if h >= 24 and c - a >= 4:
            seen = (skin[b:d, a:c] > .6) & (y[b:d, a:c] > .04)
        if seen is None or seen.sum() < 20:
            continue
        my, mb, mr = (float(np.median(v[b:d, a:c][seen])) for v in (y, cb, cr))
        q = np.s_[b + h // 2:min(SIZE, d + 2), max(0, a - 2):c + 2]
        Y, B, R, S = y[q], cb[q], cr[q], skin[q]
        turn = (np.degrees(np.arctan2(R, B) - np.arctan2(mr, mb)) + 180) % 360 - 180        # dương: vàng hơn da ở mặt, tay
        deep = np.hypot(B, R) / (Y + .05)
        rich, light = deep / (np.hypot(mb, mr) / (my + .05) + 1e-4), Y / (my + 1e-3)
        like = (_step(-32, -22, turn) * (1 - _step(34, 44, turn)) * _step(.35, .55, rich) * (1 - _step(2.2, 3, rich)) * (1 - _step(.5, .62, deep))
                * _step(.18, .35, light) * (1 - _step(.3, .6, prob[q][..., BACK])))
        whole = cv2.morphologyEx(((like > .5) | (S > .5)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, stat, _ = cv2.connectedComponentsWithStats(whole, connectivity=8)
        good, maybe = [], []
        for i in range(1, n):
            x0, y0, w0, h0 = stat[i, :4]
            here = np.s_[y0:y0 + h0, x0:x0 + w0]
            g = (lab[here] == i) & (like[here] > .5) & (S[here] < .5)
            area, rows = int(g.sum()), (lab[here] == i).sum(1).cumsum()
            if area < max(12, .0015 * h * h) or (y0 + np.searchsorted(rows, .04 * rows[-1]) + h // 2) / h <= HIP:
                continue
            doubt, lean = _step(.04, .10, float(S[here][g].mean())), float(np.median(turn[here][g]))
            bright = float(np.median(light[here][g]))
            fits = .8 < np.median(rich[here][g]) < 1.35 and .75 < bright < 1.45
            most = 8 + 32 * doubt * (1 - _step(.95, 1.15, bright))        # vàng hơn mà lại sáng hơn da mặt, tay: giày, viền quần, áo
            if -8 - 14 * doubt < lean < most and bright < 1.5 and (doubt > .3 or fits):
                good.append((i, lean))
            elif doubt > .3 and bright < 1.15:
                maybe.append((i, lean))
        good += [(i, v) for i, v in maybe if any(abs(v - u) < 8 for _i, u in good)]             # chân kia cùng màu với chân vừa nhận
        if good:
            own = np.zeros(n, np.float32)
            own[[i for i, _v in good]] = [v for _i, v in good]
            near = np.isin(lab, [i for i, _v in good]) * (1 - _step(16, 24, np.abs(turn - own[lab])))         # cùng tông với chính ống chân đó
            found = cv2.GaussianBlur((like * near).astype(np.float32), (0, 0), .8)
            out = out.copy() if out is skin else out
            np.maximum(out[q], found, out=out[q])
    return out


def classes(tile):
    """Ô RGB SIZE x SIZE -> xác suất từng lớp (tóc, da, quần áo...) của mỗi điểm."""
    out = _net()(tile.astype(np.float32)[None])[0]
    out = np.exp(out - out.max(-1, keepdims=True))
    return out / out.sum(-1, keepdims=True)


def _look(rgb, job):
    """Một ô -> (vùng da, dáng người), mỗi cái SIZE x SIZE."""
    cx, cy, r, boxes = job
    tile = _tile(rgb, cx, cy, r)
    mid = float(np.percentile((tile @ LUMA)[40:216, 64:192], 70))
    gamma = np.clip(np.log(.55) / np.log(np.clip(mid, .02, .95)), .45, 1)          # người trong tối, ngược sáng: làm sáng cho mô hình dễ nhìn
    out = classes(tile ** gamma)
    return _legs(tile, out, boxes, cx, cy, r).astype(np.float32), (1 - out[..., BACK]).astype(np.float32)


def read(rgb, dets=None, faces=None):
    """Ảnh RGB float 0..1 -> (vùng da, dáng người), mỗi cái (h, w) float 0..1. dets: kết quả people.detect nếu đã có.
    faces: khung mặt chuẩn hoá (ai_scene.faces); mặt nào chưa được nhận là da thì nhìn riêng, vì ảnh tập thể hay sót người đứng khuất.
    Không thấy ai: nhìn cả ảnh (chân dung cận mặt có khi không lọt khung người nào)."""
    H, W = rgb.shape[:2]
    out = np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)
    _net()                                                 # nạp ở đây, không để các luồng cùng nạp
    with ThreadPoolExecutor(ort.spare(0)) as pool:
        def paste(jobs):
            for (cx, cy, r, _b), got in zip(jobs, pool.map(lambda j: _look(rgb, j), jobs)):
                x0, y0, x1, y1 = max(0, int(cx - r)), max(0, int(cy - r)), min(W, int(cx + r) + 2), min(H, int(cy + r) + 2)
                s = 2 * r / SIZE
                M = np.array([[s, 0, cx - r - x0], [0, s, cy - r - y0]])
                for whole, m in zip(out, got):
                    np.maximum(whole[y0:y1, x0:x1], cv2.warpAffine(m, M, (x1 - x0, y1 - y0)), out=whole[y0:y1, x0:x1])
        dets = people.detect(rgb) if dets is None else dets
        paste(_plan(dets or [], W, H) or ([] if faces else [(W / 2, H / 2, max(W, H) / 2, [])]))
        missed = []
        for x, y, w, h in faces or []:
            core = out[0][int((y + h * .3) * H):int((y + h * .8) * H) + 1, int((x + w * .25) * W):int((x + w * .75) * W) + 1]
            if core.size and float(core.mean()) < .5:
                missed.append(((x + w / 2) * W, (y + h * .9) * H, max(2.4 * h * H, 8), []))
        paste(missed[:MOST])
    return out


def find(rgb, dets=None, faces=None):
    """Chỉ vùng da."""
    return read(rgb, dets, faces)[0]
