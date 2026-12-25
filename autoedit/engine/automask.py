"""Kết quả AI của Masking: vùng chủ thể (người), da, nền, bầu trời, và chỗ nối với Nắn dáng (bodyshape.py).

Mỗi ảnh chỉ nhận diện một lần (make) trên ảnh gốc chưa chỉnh gì; vùng chủ thể và da được cất trên đĩa (photocache.py). Preview, ảnh
phóng to và file xuất đều lấy đúng bản đó rồi nắn theo Lens / Transform đang đặt (Regions), nên kéo thanh không phải chạy lại AI
và vùng chọn lúc xem với lúc xuất là một."""
from __future__ import annotations

import threading
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image

from autoedit.ai import faceai, lips, people, segment, skin, teeth
from autoedit.engine import bodyshape, core, develop, devlocal, highlight, photocache, skintone
from autoedit.engine import raw as rawlib

KINDS = ("subject", "person", "skin", "lips", "teeth", "background", "sky")
SAVED = {"subject": ".png", "person": ".ng.png", "skin": ".da.png", "lips": ".moi.png", "teeth": ".rang.png", "burn": ".chay.png"}    # loại chạy lâu: cất trên đĩa, đuôi file
TWINS = ("skin", "person", "lips")     # một lượt AI ra cả ba; "lips" chỉ để Auto trắng da giữ sắc môi, không chọn được trong Masking
# "burn" không phải vùng chọn mà là bản đồ sáng ba kênh của highlight.py; đi chung ở đây để dùng chung hàng đợi AI và chỗ cất
SIDE = 1600                    # cạnh dài của vùng cất trên đĩa
VERSION = {"skin": 3}          # đổi cách nhận diện thì tăng: các vùng đã cất được tính lại; loại không ghi ở đây là 1
_GEOMETRY = ("lens_distort", "rotate")

_lock, _running = threading.Lock(), threading.Lock()
_known: OrderedDict = OrderedDict()        # (đường dẫn, mã nội dung, loại) -> vùng uint8 trên ảnh gốc
_fitted: OrderedDict = OrderedDict()       # vùng float đã nắn, đã đổi cỡ (kéo thanh dùng lại liên tục)


def needed(edit, path=None):
    """Các vùng AI mà thiết lập này cần: thành phần của Masking, vùng da của Auto trắng da, bản đồ vùng cháy (ảnh RAW không cần)."""
    e = develop.effective(edit)
    out = {p["type"] for m in develop.get(e, "masks") or [] if m.get("on", True) for p in m.get("parts", []) if p.get("type") in KINDS}
    return out | ({"skin"} if skintone.active(e) else set()) | ({"burn"} if highlight.active(e) and not rawlib.is_raw(path or "") else set())


# ------------------------------------------------------------------ nhận diện
def _source(kind):
    """"background" là phần còn lại của "subject" nên dùng chung kết quả."""
    return "subject" if kind == "background" else kind


def _remember(store, key, value, most):
    with _lock:
        store[key] = value
        store.move_to_end(key)
        while len(store) > most:
            store.popitem(last=False)
    return value


def find(path, kind):
    """Vùng đã nhận diện (uint8, trên ảnh gốc) hoặc None nếu chưa chạy."""
    kind = _source(kind)
    try:
        version = VERSION.get(kind, 1)
        key = path, photocache.tag(path, version), kind
    except OSError:
        return None
    got = _known.get(key)
    if got is None and kind in SAVED:
        file = photocache.find(path, version, SAVED[kind])
        if file:
            try:
                with Image.open(file) as im:
                    got = _remember(_known, key, np.array(im.convert("RGB" if kind == "burn" else "L")), 18)
            except OSError:                    # file cất bị hỏng: tính lại
                return None
    return got


def make(path, kind):
    """Nhận diện và cất lại. -> vùng uint8."""
    kind = _source(kind)
    with _running:                             # hai luồng cùng cần một ảnh: luồng sau dùng kết quả của luồng trước
        got = find(path, kind)
        if got is not None:
            return got
        rgb = core.load_rgb(path, SIDE, develop=True)
        found = dict(zip(TWINS, _people(rgb))) if kind in TWINS else {kind: {"subject": _subject, "sky": _sky, "teeth": _teeth, "burn": highlight.estimate}[kind](rgb)}
        for k, m in found.items():
            m, version = (np.clip(m, 0, 1) * 255 + .5).astype(np.uint8), VERSION.get(k, 1)
            if k in SAVED:
                photocache.save(path, version, SAVED[k], lambda tmp, m=m: Image.fromarray(m).save(tmp, format="PNG", compress_level=1))
            found[k] = _remember(_known, (path, photocache.tag(path, version), k), m, 18)
        return found[kind]


def _subject(rgb):
    """Người (U²-Net). Bản Lite không kèm mô hình đó: GrabCut quanh khung người. Ảnh không có người: vùng nổi bật ở giữa."""
    m = segment.subject(rgb)
    if m is not None:
        return m
    if not segment.available():
        m = people.subject_mask(rgb)
        if m is not None:
            return m.astype(np.float32) / 255
    return _center_object(rgb)


def _people(rgb):
    """Da, dáng và môi của mọi người; vùng da không gồm miệng. Mô hình chỉ nhìn 256 điểm mỗi người nên mép được kéo về đúng mép trong ảnh."""
    try:
        faces = faceai.detect(rgb)[:40] if faceai.available() else []
        mouth, lip = lips.find(rgb, faces)
    except Exception:  # noqa: BLE001   mô hình mặt hỏng: vẫn tìm da như thường
        faces, mouth, lip = [], 0, np.zeros(rgb.shape[:2], np.float32)
    H, W = rgb.shape[:2]
    m, body = skin.read(rgb, faces=[(f["box"][0] / W, f["box"][1] / H, f["box"][2] / W, f["box"][3] / H) for f in faces])
    r = max(2, round(max(rgb.shape[:2]) / 400))
    grey = cv2.cvtColor(rgb.astype(np.float32), cv2.COLOR_RGB2YCrCb)[..., 1]            # Cr: da tách khỏi vải và cỏ rõ nhất
    m = np.clip(segment.guided(grey, m, r, 2e-5) * 1.25 - .12, 0, 1)
    return m * (1 - mouth), segment.refine(rgb.astype(np.float32), body), lip


def _teeth(rgb):
    return teeth.find(rgb, faceai.detect(rgb)[:40]) if faceai.available() else np.zeros(rgb.shape[:2], np.float32)


def _shrink(rgb, side=640):
    f = min(1.0, side / max(rgb.shape[:2]))
    return cv2.resize(rgb, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)


def _center_object(rgb):
    """Vật nổi bật quanh giữa ảnh (GrabCut)."""
    small = _shrink(rgb)
    h, w = small.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    ell = ((xx - w / 2) / (w * 0.32)) ** 2 + ((yy - h * 0.55) / (h * 0.4)) ** 2
    mask = np.full((h, w), cv2.GC_BGD, np.uint8)
    mask[ell < 1] = cv2.GC_PR_FGD
    mask[ell < 0.15] = cv2.GC_FGD
    img = (np.clip(small, 0, 1) * 255).astype(np.uint8)[..., ::-1].copy()
    try:
        cv2.grabCut(img, mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    except cv2.error:                          # ảnh một màu: giữ hình bầu dục
        pass
    m = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.float32)
    return segment.guided(cv2.cvtColor(small.astype(np.float32), cv2.COLOR_RGB2GRAY), m, 4, 1e-3)


def _sky(rgb):
    """Bầu trời: vùng xanh trời / sáng, ít chi tiết, nối liền với mép trên ảnh."""
    small = _shrink(rgb)
    h, w = small.shape[:2]
    lab = cv2.cvtColor(np.clip(small, 0, 1).astype(np.float32), cv2.COLOR_RGB2Lab)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    g = cv2.cvtColor(small.astype(np.float32), cv2.COLOR_RGB2GRAY)
    tex = cv2.GaussianBlur(np.abs(cv2.Laplacian(g, cv2.CV_32F, ksize=3)), (0, 0), 3)
    blue = (b < -6) & (L > 50)
    bright = (L > 80) & (np.hypot(a, b) < 15)
    yy = np.mgrid[0:h, 0:w][0]
    cand = (blue | bright) & (tex < np.percentile(tex, 45) + 0.01) & (yy < h * 0.7)
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab_cc = cv2.connectedComponents(cand)
    top = set(np.unique(lab_cc[: max(2, h // 30)])) - {0}
    # chỉ nhận vùng chạm mép trên ở phần lớn chiều ngang (trời thật thường trải rộng mép trên)
    keep = [c for c in top if np.mean(lab_cc[: max(2, h // 30)] == c) > 0.08]
    m = np.isin(lab_cc, keep).astype(np.float32) if keep else np.zeros((h, w), np.float32)
    return np.clip(segment.guided(g, m, 6, 1e-3), 0, 1)


# ------------------------------------------------------------------ dùng khi dựng ảnh
class Regions:
    """Những gì AI biết về một ảnh, dùng khi dựng: nắn dáng người (reshape) và các vùng chọn khớp với hình học đang chỉnh (map).

    compute: chưa nhận diện thì chạy ngay (xuất file, ảnh thu nhỏ); False: báo chưa sẵn sàng, để giao diện tự xếp hàng
    chạy nền (MaskService) mà không treo preview."""
    def __init__(self, path, edit, compute=True):
        self.path, self.compute = path, compute
        self.geometry = {k: v for k, v in (edit or {}).items() if k in _GEOMETRY or k.startswith(("tr_", "up_"))}
        self.edit = develop.effective(edit)
        self.shape = bodyshape.part(self.edit)

    # ------------------------------------------------ Nắn dáng
    def _field(self, img):
        long = max(img.shape[:2])
        return self.shape and bodyshape.field_of(self.path, self.shape, (img.shape[1] / long, img.shape[0] / long), self.compute)

    def reshape(self, img):
        """Ảnh hoặc vùng chọn trên ảnh gốc -> đã nắn dáng."""
        D = self._field(img)
        return img if D is None else bodyshape.warp(img, D)

    def shape_stamp(self):
        """Dấu nhận biết số đo dáng người và bản đồ vùng cháy đang dùng: đổi khi vừa nhận diện xong."""
        return bodyshape.stamp(self.path, self.shape), highlight.active(self.edit) and id(self.burn())

    def burn(self):
        """Bản đồ vùng cháy của ảnh gốc (highlight.py), None nếu không dùng hoặc chưa nhận diện xong."""
        return self._find("burn") if "burn" in needed(self.edit, self.path) else None

    # ------------------------------------------------ vùng chọn

    def _find(self, kind):
        got = find(self.path, kind)
        return make(self.path, kind) if got is None and self.compute else got

    def ready(self, kind):
        return self._find(kind) is not None

    def stamp(self, masks):
        """Dấu nhận biết các vùng AI mà masks đang dùng: đổi khi vùng vừa được nhận diện xong."""
        return tuple(id(self._find(p["type"])) for m in masks for p in m.get("parts", []) if p.get("type") in KINDS)

    def map(self, part, shape):
        """Thành phần AI -> (h, w) float 0..1. part: shift (-100..100) co / nở mép, feather (0..100) làm mềm mép."""
        kind, shift, feather = part["type"], part.get("shift", 0), part.get("feather", 0)
        region = self._find(kind)
        key = id(region), kind, shift, feather, shape[:2], repr(sorted(self.geometry.items())), repr(self.shape), self.shape_stamp()
        got = _fitted.get(key)
        if got is not None:
            return got[1]
        m = region
        long = max(m.shape)
        if kind == "background":
            m = 255 - m
        if shift:
            r = max(1, round(abs(shift) / 100 * long * .015))
            ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
            m = cv2.dilate(m, ker) if shift > 0 else cv2.erode(m, ker)
        m = m.astype(np.float32) / 255
        if feather:
            m = cv2.GaussianBlur(m, (0, 0), max(.5, feather / 100 * long * .02))
        m = devlocal.apply_geometry(self.reshape(m), self.geometry, fill=0)
        m = cv2.resize(m, shape[1::-1], interpolation=cv2.INTER_LINEAR)
        m.flags.writeable = False
        if m.size < 8e6:                                   # cỡ preview; ảnh xuất chỉ dùng một lần, không giữ cho đỡ RAM
            _remember(_fitted, key, (region, m), 6)        # giữ cả region để id() không bị dùng lại
        return m
