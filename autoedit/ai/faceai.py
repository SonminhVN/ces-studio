"""AI cho khuôn mặt (chạy trên máy, không cần mạng):

- Dò mặt: YuNet (libfacedetection, BSD-3) -> khung mặt + 5 điểm (2 mắt, mũi, 2 khoé miệng). Chạy bằng onnxruntime,
  trên GPU nếu use_gpu(True); thiếu onnxruntime thì dùng cv2.FaceDetectorYN, kết quả như nhau.
- 478 điểm trên mặt (kể cả mống mắt): MediaPipe Face Landmarker (Apache-2.0).
- Biểu cảm (52 "blendshape": nhắm mắt, nheo mắt, cười...): MediaPipe Face Blendshapes (Apache-2.0).

Dùng cho lọc ảnh: mắt nhắm / lim dim, mặt cười (ưu tiên khi chọn ảnh tốt nhất trong nhóm ảnh lặp)."""
from __future__ import annotations

import os
import threading

import cv2
import numpy as np

from autoedit import paths
from autoedit.ai import ort

_DIR = paths.MODELS_DIR
DET_MODEL = os.path.join(_DIR, "face_detection_yunet.onnx")
LM_MODEL = os.path.join(_DIR, "face_landmarks.tflite")
BS_MODEL = os.path.join(_DIR, "face_blendshapes.tflite")

LM_SIZE = 256               # cỡ ảnh vào của mô hình 478 điểm
ROI_SCALE = 1.5             # khung cắt = 1.5 lần khung mặt (như MediaPipe)
DET_SIDE = 1280             # cạnh dài ảnh khi dò mặt
EYE_MIN_PX = 140            # mặt nhỏ hơn (cao, px) -> đo mắt trên bản ảnh lớn hơn (mí mắt cần đủ điểm ảnh)
EYE_JUDGE_PX = 34           # mặt nhỏ hơn mức này (tính trên ảnh cạnh dài HIRES_SIDE) -> không chấm mắt
HIRES_SIDE = 4000
FLAG_MIN = 0.6              # độ tin "đây là mặt" của mô hình 478 điểm
MAIN_FACE_RATIO = 0.55      # chỉ chấm mắt các mặt cao >= 55% mặt lớn nhất (mặt chính, không phải người phía sau)
MAX_FACES = 5
PITCH_DOWN = -15.0          # đầu cúi hơn mức này (độ) -> mắt nhìn xuống là bình thường (nhìn bóng), không chấm
YAW_MAX = 50.0              # mặt quay ngang hơn mức này -> không chấm mắt
EMO_JAW = 0.35       # jawOpen >= : há miệng to (hét, ăn mừng)
EMO_SMILE = 0.6      # cười lớn (mouthSmile >=) kèm hé miệng (jawOpen >= EMO_SMILE_JAW) = cười to
EMO_SMILE_JAW = 0.2
AI_VERSION = 2       # tăng khi đổi dữ liệu phân tích -> ảnh cũ được phân tích lại khi lọc

# 146 điểm (trong 478) làm đầu vào mô hình biểu cảm — theo mediapipe face_blendshapes_graph.cc
BS_IDX = [0, 1, 4, 5, 6, 7, 8, 10, 13, 14, 17, 21, 33, 37, 39, 40, 46, 52, 53, 54, 55, 58, 61, 63, 65, 66, 67, 70, 78,
          80, 81, 82, 84, 87, 88, 91, 93, 95, 103, 105, 107, 109, 127, 132, 133, 136, 144, 145, 146, 148, 149, 150, 152,
          153, 154, 155, 157, 158, 159, 160, 161, 162, 163, 168, 172, 173, 176, 178, 181, 185, 191, 195, 197, 234, 246,
          249, 251, 263, 267, 269, 270, 276, 282, 283, 284, 285, 288, 291, 293, 295, 296, 297, 300, 308, 310, 311, 312,
          314, 317, 318, 321, 323, 324, 332, 334, 336, 338, 356, 361, 362, 365, 373, 374, 375, 377, 378, 379, 380, 381,
          382, 384, 385, 386, 387, 388, 389, 390, 397, 398, 400, 402, 405, 409, 415, 454, 466, 468, 469, 470, 471, 472,
          473, 474, 475, 476, 477]
BS_NAMES = ["_neutral", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft", "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight", "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight", "jawForward", "jawLeft", "jawOpen", "jawRight", "mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight", "mouthFunnel", "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight", "noseSneerLeft", "noseSneerRight"]
# mí mắt (trên giữa, dưới giữa) và mống mắt (4 điểm viền) theo lưới 478 điểm
EYES = {"L": {"up": (159, 158, 160), "lo": (145, 153, 144), "iris": (469, 470, 471, 472)},
        "R": {"up": (386, 385, 387), "lo": (374, 380, 373), "iris": (474, 475, 476, 477)}}

_lock = threading.Lock()
_det = None                 # bộ dò dự phòng của OpenCV
_gpu = False
threads = 2                 # số luồng CPU cho một lần dò (tiến trình phân tích đặt 1)
_lm = None
_bs = None
_fail = set()


def available():
    return os.path.isfile(DET_MODEL)


def eyes_available():
    return available() and os.path.isfile(LM_MODEL) and hasattr(cv2.dnn, "readNetFromTFLite")


def _detector():
    global _det
    if _det is None and "det" not in _fail:
        try:
            _det = cv2.FaceDetectorYN.create("onnx", paths.read_model(DET_MODEL), np.zeros(0, np.uint8), (320, 320), 0.6, 0.3, 200)
        except Exception:  # noqa: BLE001
            _fail.add("det")
    return _det


# ------------------------------------------------------------------ dò mặt bằng onnxruntime
class _Yunet:
    """YuNet cho mọi cỡ ảnh. File mô hình ghi cứng cỡ vào 320 x 320 dù mạng chạy được cỡ bất kỳ, nên mỗi cỡ là một phiên
    riêng, tạo từ cùng nội dung file với hai con số đó thay bằng cỡ thật. Ảnh một buổi chụp chỉ có vài cỡ."""
    MARK = b"\x0a\x03\x08\xc0\x02"                    # một chiều dài 320 trong khai báo đầu vào (protobuf)
    KEEP = 6
    GPU_SIDES = (736, 864, 960, DET_SIDE)            # GPU: dồn cạnh ngắn về vài cỡ, vì tạo phiên mới lâu

    def __init__(self):
        self.data = paths.read_model(DET_MODEL).tobytes()
        i = self.data.index(self.MARK)
        self.at = i + 3, self.data.index(self.MARK, i + 1) + 3
        self.sess = {}

    def session(self, w, h, gpu):
        k = (w, h, gpu)
        with _lock:
            s = self.sess.pop(k, None)
            if s is None:
                b = bytearray(self.data)
                for at, v in zip(self.at, (h, w)):
                    b[at:at + 2] = v & 127 | 128, v >> 7
                s = ort.session(bytes(b), gpu, threads)
                if s is None:
                    raise RuntimeError("không có DirectML")
            self.sess[k] = s                          # cỡ vừa dùng nằm cuối
            while len(self.sess) > self.KEEP:
                self.sess.pop(next(iter(self.sess)))
        return s

    def run(self, bgr, min_score, gpu=False):
        """-> (n, 15) như cv2.FaceDetectorYN: khung, 5 điểm, điểm tin."""
        h, w = bgr.shape[:2]
        H, W = -(-h // 32) * 32, -(-w // 32) * 32
        gpu = gpu and 640 < max(H, W) <= DET_SIDE
        if gpu:
            H, W = (next(v for v in self.GPU_SIDES if v >= n) for n in (H, W))
        x = np.zeros((1, 3, H, W), np.float32)
        x[0, :, :h, :w] = bgr.transpose(2, 0, 1)
        s = self.session(W, H, gpu)
        out = dict(zip((o.name for o in s.get_outputs()), s.run(None, {"input": x})))
        rows = []
        for st in (8, 16, 32):
            cls, obj, box, kps = (out[f"{n}_{st}"][0] for n in ("cls", "obj", "bbox", "kps"))
            sc = np.sqrt(np.clip(cls[:, 0], 0, 1) * np.clip(obj[:, 0], 0, 1))
            i = np.flatnonzero(sc >= min_score)
            c, r = i % (W // st), i // (W // st)
            box, size = box[i], np.exp(box[i, 2:]) * st
            mid = (box[:, :2] + np.stack([c, r], 1)) * st
            rows.append(np.c_[mid - size / 2, size, (kps[i] + np.stack([c, r] * 5, 1)) * st, sc[i]])
        rows = np.concatenate(rows)
        if not len(rows):
            return rows
        return rows[np.ravel(cv2.dnn.NMSBoxes(rows[:, :4].astype(int).tolist(), rows[:, 14].tolist(), min_score, 0.3, top_k=200))]


_yunet = None


def _ort_faces(bgr, min_score, gpu):
    global _yunet
    if _yunet is None:
        _yunet = _Yunet()
    return _yunet.run(bgr, min_score, gpu)


def use_gpu(on):
    """Dò mặt bằng GPU trong tiến trình này. Chỉ gọi ở tiến trình phân tích: driver có làm sập thì app vẫn sống.
    Ảnh nhỏ vẫn chạy CPU vì đưa qua GPU không lời."""
    global _gpu
    if bool(on) != _gpu:
        _gpu = bool(on)
        _fail.discard("gpu")


def benchmark():
    """-> (ms CPU một luồng, ms GPU) cho một lần dò ở cỡ phân tích. GPU None nếu không có hoặc ra kết quả khác CPU."""
    global threads
    img = (np.random.default_rng(0).random((DET_SIDE * 2 // 3, DET_SIDE, 3)) * 255).astype(np.uint8)
    img[200:500, 300:520] = (150, 180, 225)
    old, threads = threads, 1
    try:
        a, cpu = ort.clock(lambda: _ort_faces(img, .3, False), 3)
    finally:
        threads = old
    if not ort.has_gpu():
        return cpu * 1000, None
    try:
        b, gpu = ort.clock(lambda: _ort_faces(img, .3, True), 5)
    except Exception:  # noqa: BLE001   có DirectML nhưng không có card nào chạy được (máy ảo, driver cơ bản)
        return cpu * 1000, None
    same = a.shape == b.shape and (not len(a) or np.abs(a - b).max() < 2)
    return cpu * 1000, gpu * 1000 if same else None


def _nets():
    global _lm, _bs
    if _lm is None and "lm" not in _fail:
        try:
            _lm = cv2.dnn.readNetFromTFLite(paths.read_model(LM_MODEL))
        except Exception:  # noqa: BLE001
            _fail.add("lm")
    if _bs is None and "bs" not in _fail and os.path.isfile(BS_MODEL):
        try:
            _bs = cv2.dnn.readNetFromTFLite(paths.read_model(BS_MODEL))
        except Exception:  # noqa: BLE001
            _fail.add("bs")
    return _lm, _bs


def _u8(rgb):
    if rgb.dtype == np.uint8:
        return rgb
    return cv2.convertScaleAbs(np.maximum(rgb, 0), alpha=255)


def _find(bgr, min_score):
    """Dò mặt trên ảnh BGR 8 bit: GPU nếu được bật, rồi CPU, cuối cùng là bộ dò của OpenCV."""
    for way in ("gpu", "ort"):
        if way in _fail or (way == "gpu" and not _gpu):
            continue
        try:
            return _ort_faces(bgr, min_score, way == "gpu")
        except Exception:  # noqa: BLE001   thiếu onnxruntime, driver lỗi...: từ giờ dùng cách kế tiếp
            _fail.add(way)
    d = _detector()
    if d is None:
        return []
    with _lock:
        d.setInputSize((bgr.shape[1], bgr.shape[0]))
        d.setScoreThreshold(min_score)
        f = d.detect(bgr)[1]
    return f if f is not None else []


def detect(rgb, side=DET_SIDE, min_score=0.6):
    """rgb (float 0..1 hoặc uint8) -> [{"box": (x, y, w, h) px, "pts": 5 điểm [(x, y)], "score"}], lớn -> nhỏ."""
    H, W = rgb.shape[:2]
    s = min(1.0, side / float(max(H, W)))
    bgr = cv2.cvtColor(_u8(rgb), cv2.COLOR_RGB2BGR)
    if s < 1:
        bgr = cv2.resize(bgr, (max(1, int(W * s)), max(1, int(H * s))), interpolation=cv2.INTER_AREA)
    out = []
    for raw in _find(bgr, min_score):
        r = raw[:14] / s
        x, y, w, h = [float(v) for v in r[:4]]
        x0, y0 = max(0.0, x), max(0.0, y)
        w, h = min(W, x + w) - x0, min(H, y + h) - y0
        if w < 4 or h < 4:
            continue
        out.append({"box": (x0, y0, w, h), "pts": [(float(r[4 + 2 * i]), float(r[5 + 2 * i])) for i in range(5)],
                    "score": float(raw[14])})
    out.sort(key=lambda o: -o["box"][2] * o["box"][3])
    return out


def scaled(faces, k):
    """Mặt tìm trên bản nhỏ -> toạ độ trên bản lớn gấp k lần."""
    return [{**f, "box": tuple(v * k for v in f["box"]), "pts": [(x * k, y * k) for x, y in f["pts"]]} for f in faces]


def faces_px(small_rgb, max_n=8):
    """Thay cho bộ dò mặt cũ: [(x, y, w, h)] px trên ảnh small."""
    return [tuple(int(round(v)) for v in f["box"]) for f in detect(small_rgb)[:max_n]]


def _roi(face):
    x, y, w, h = face["box"]
    (rx, ry), (lx, ly) = face["pts"][0], face["pts"][1]
    ang = float(np.degrees(np.arctan2(ly - ry, lx - rx)))
    cx, cy = x + w / 2.0, y + h / 2.0
    S = max(w, h) * ROI_SCALE
    M = cv2.getRotationMatrix2D((cx, cy), ang, LM_SIZE / S)
    M[0, 2] += LM_SIZE / 2.0 - cx
    M[1, 2] += LM_SIZE / 2.0 - cy
    return M


def landmarks(rgb, face, shapes=True):
    """-> (478x3 điểm theo toạ độ ảnh, độ tin là mặt 0..1, blendshape dict hoặc None) hoặc None. shapes: tính cả biểu cảm."""
    lm, bs = _nets()
    if lm is None:
        return None
    M = near = _roi(face)
    if rgb.dtype == np.uint8:                    # chỉ đổi sang float phần quanh mặt, không đổi cả ảnh lớn
        back = cv2.invertAffineTransform(M)
        c = np.float64([[0, 0, 1], [LM_SIZE, 0, 1], [0, LM_SIZE, 1], [LM_SIZE, LM_SIZE, 1]]) @ back.T
        x0, y0 = np.maximum(np.floor(c.min(0)).astype(int) - 2, 0)
        x1, y1 = np.ceil(c.max(0)).astype(int) + 3
        f = rgb[y0:y1, x0:x1].astype(np.float32) / 255.0
        near = M.copy()
        near[:, 2] += M[:, :2] @ (x0, y0)
    else:
        f = rgb.astype(np.float32, copy=False)
    crop = cv2.warpAffine(f, near, (LM_SIZE, LM_SIZE), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    blob = np.ascontiguousarray(np.clip(crop, 0, 1).transpose(2, 0, 1)[None])
    with _lock:
        lm.setInput(blob)
        names = lm.getUnconnectedOutLayersNames()
        outs = dict(zip(names, lm.forward(names)))
    pts = None
    flag = 0.0
    for n, o in outs.items():
        if o.size == 478 * 3:
            pts = o.reshape(478, 3).astype(np.float32)
        elif n == "Identity_1":
            flag = float(1 / (1 + np.exp(-o.ravel()[0])))
    if pts is None:
        return None
    Mi = cv2.invertAffineTransform(M)
    xy = np.c_[pts[:, :2], np.ones(478, np.float32)] @ Mi.T.astype(np.float32)
    pts = np.c_[xy, pts[:, 2:]]
    found = None
    if bs is not None and shapes:
        try:
            with _lock:
                bs.setInput(np.ascontiguousarray(pts[BS_IDX, :2][None].astype(np.float32)))
                b = bs.forward().ravel()
            found = {k: float(v) for k, v in zip(BS_NAMES, b)}
        except Exception:  # noqa: BLE001
            found = None
    return pts, flag, found


def eye_open(pts, side):
    """Độ hở mí so với đường kính mống mắt (~0.5–0.9 mắt mở, < ~0.25 nhắm)."""
    e = EYES[side]
    up = pts[list(e["up"]), :2].mean(0)
    lo = pts[list(e["lo"]), :2].mean(0)
    i = pts[list(e["iris"]), :2]
    d = 0.5 * (np.linalg.norm(i[0] - i[2]) + np.linalg.norm(i[1] - i[3])) + 1e-6
    return float(np.linalg.norm(up - lo) / d)


def head_pose(pts):
    """-> (pitch, yaw) độ, ước lượng từ chiều sâu lưới 478 điểm. pitch < 0: cúi xuống."""
    v = pts[152] - pts[10]                     # trán -> cằm
    pitch = float(np.degrees(np.arctan2(-v[2], np.hypot(v[0], v[1]))))
    h = pts[454] - pts[234]                    # má trái -> má phải
    yaw = float(np.degrees(np.arctan2(h[2], np.hypot(h[0], h[1]))))
    return pitch, yaw


def face_state(rgb, face):
    """-> dict {"open": 0..100 (mắt mở hơn trong 2 mắt), "eyes": [trái, phải], "blink", "smile", "flag"} hoặc None."""
    r = landmarks(rgb, face)
    if r is None:
        return None
    pts, flag, sh = r
    oL, oR = eye_open(pts, "L"), eye_open(pts, "R")
    pitch, yaw = head_pose(pts)
    st = {"flag": round(flag, 3), "eyes": [round(oL * 100, 1), round(oR * 100, 1)],
          # mặt nghiêng: mắt phía xa bị che -> lấy mắt mở hơn (chỉ coi là nhắm khi CẢ HAI mắt khép)
          "open": round(min(100.0, max(oL, oR) * 100), 1),
          "pitch": round(pitch, 1), "yaw": round(yaw, 1),
          # cúi đầu (nhìn bóng, nhìn xuống) hoặc quay ngang nhiều: mí che mống mắt dù mắt vẫn mở -> không chấm
          "judge": pitch > PITCH_DOWN and abs(yaw) < YAW_MAX}
    if sh:
        st["blink"] = [round(sh["eyeBlinkLeft"], 3), round(sh["eyeBlinkRight"], 3)]
        st["smile"] = round((sh["mouthSmileLeft"] + sh["mouthSmileRight"]) / 2, 3)
        st["squint"] = round(max(sh["eyeSquintLeft"], sh["eyeSquintRight"]), 3)
        st["jaw"] = round(sh["jawOpen"], 3)
        # đang biểu cảm mạnh (hét, ăn mừng, cười to há miệng): mắt khép thường là cảm xúc chứ không phải chớp mắt.
        # Cười mỉm / cười khép miệng vẫn bị xét bình thường.
        st["emo"] = bool(st["jaw"] >= EMO_JAW or (st["smile"] >= EMO_SMILE and st["jaw"] >= EMO_SMILE_JAW))
    return st


def analyze(rgb, found, hires_loader=None):
    """Phân tích mặt cho lọc ảnh. rgb: ảnh phân tích (float 0..1), found: kết quả detect trên chính ảnh đó ở cỡ nào cũng được
    (scaled đưa về cỡ của rgb). Mặt nhỏ được đo lại trên ảnh cỡ gốc (hires_loader(): -> rgb lớn hơn). -> {"faces": [...chuẩn hoá...], "eyes_open": điểm mắt tệ nhất trong các mặt
    chính (None nếu không chấm được), "eyes_closed": số mặt chính nhắm mắt (theo 25), "smile": 0..1 hoặc None}."""
    H, W = rgb.shape[:2]
    faces = found
    res = {"faces": [], "eyes_open": None, "smile": None, "ai": AI_VERSION}
    if not faces:
        return res
    big = max(f["box"][3] for f in faces[:MAX_FACES])
    hi = None
    judged = []
    for f in faces[:MAX_FACES]:
        x, y, w, h = f["box"]
        item = {"box": [round(x / W, 4), round(y / H, 4), round(w / W, 4), round(h / H, 4)],
                "score": round(f["score"], 3)}
        main = h >= MAIN_FACE_RATIO * big
        if main and eyes_available():
            img, ff = rgb, f
            if h < EYE_MIN_PX and hires_loader is not None:
                if hi is None:
                    try:
                        hi = hires_loader()
                    except Exception:  # noqa: BLE001
                        hi = rgb
                k = hi.shape[1] / float(W)
                img = hi
                ff = {"box": tuple(v * k for v in f["box"]), "pts": [(px * k, py * k) for px, py in f["pts"]]}
            fh = ff["box"][3]
            if fh * min(1.0, HIRES_SIDE / max(img.shape[:2])) >= EYE_JUDGE_PX:
                st = face_state(img, ff)
                if st is not None and st["flag"] >= FLAG_MIN:
                    item.update(st)
                    if st["judge"]:
                        judged.append(st)
                    else:
                        item["down" if st["pitch"] <= PITCH_DOWN else "side"] = True
            else:
                item["small"] = True
        res["faces"].append(item)
    if judged:
        res["eyes_open"] = min(s["open"] for s in judged)
        calm = [s["open"] for s in judged if not s.get("emo")]
        res["eyes_open_calm"] = min(calm) if calm else None     # bỏ qua mặt đang biểu cảm
        res["emotion"] = sum(1 for s in judged if s.get("emo"))
    sm = [f["smile"] for f in res["faces"] if "smile" in f]
    res["smile"] = round(max(sm), 3) if sm else None
    res["looking_down"] = sum(1 for f in res["faces"] if f.get("down"))
    return res


__all__ = ["AI_VERSION", "available", "eyes_available", "detect", "scaled", "faces_px", "analyze", "face_state"]
