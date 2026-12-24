"""Dựng ảnh xem trước của Develop ở luồng nền.

Đường đi của một lần kéo thanh:
    request()  hẹn dựng (gom nhiều sự kiện chuột thành một)
    _kick()    chụp lại mọi thiết lập ở luồng giao diện thành một `Shot`, giao cho luồng nền
    Shot       dựng ảnh: `sharp()` = vùng đang phóng to ở độ nét gốc, `full()` = cả ảnh cỡ BASE_SIDE
    _sharp_done() / _rendered()   nhận kết quả ở luồng giao diện, vẽ lên, rồi dựng tiếp nếu có thay đổi mới hơn
Mỗi lúc chỉ có một lần dựng (self.busy); thay đổi đến trong lúc bận nằm ở self.pending."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap

from autoedit import quiet, sysmem
from autoedit.engine import automask, core, cropai, cropping, develop as dv, fastjpeg, flicker, masking, native, region, smartdn
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob
from autoedit.ui.common.widgets import ItemRole, rgb_to_qimage as to_qimage
from autoedit.ui.develop.library import NAV_SIDE
from autoedit.ui.develop.scope import FULL, scope_data
from autoedit.ui.develop.shape_ui import SHAPE_KEYS

BASE_SIDES = (1000, 1250, 1500, 1800)   # độ phân giải preview khi đứng yên: cỡ nhỏ nhất đủ nét cho khung xem đang có
BASE_SIDE = BASE_SIDES[-1]
DRAG_SIDE = 1000       # khi đang kéo thanh (tối đa)
DRAG_SIDES = (1000, 820, 680, 560, 450)   # tự hạ độ phân giải khi kéo nếu máy dựng chậm (giống LrC)
ROI_SIDES = (1300, 1000, 760, 560)    # cạnh dài vùng nét khi kéo thanh lúc đang phóng to
DRAG_TARGET_MS = 45    # thời gian dựng mong muốn cho 1 khung khi kéo
GEOM_KEYS = ("lens_distort", "upright", "up_rot", "up_v", "up_h", "tr_vertical", "tr_horizontal", "rotate",
             "tr_aspect", "tr_scale", "tr_x", "tr_y", "tr_constrain")
UPRIGHT_KEYS = ("up_rot", "up_v", "up_h")

# ================================================================== ảnh nền và các hình phụ (chạy ở luồng nền)
_CACHE_LOCK = threading.Lock()


def get_base(cache, path, side, auto, target, tkey_s, cfg, cam, edit=None):
    """Ảnh nền của preview (đã khử nháy + bù máy + auto màu) ở cạnh dài `side`, có cache.

    Cùng ảnh / cùng thiết lập mà đã có bản lớn hơn thì chỉ thu nhỏ bản đó (nhanh hơn nhiều so với đọc JPG và
    tính lại auto màu). Dùng được từ nhiều luồng (luồng dựng preview + luồng nạp sẵn ảnh kế tiếp)."""
    fk = flicker.key(dv.effective(edit)), smartdn.key(dv.effective(edit), path)
    key = (path, side, auto, tkey_s, json.dumps(cam), fk)
    with _CACHE_LOCK:
        base = cache.get(key)
        if base is not None:
            cache[key] = cache.pop(key)          # dùng gần đây -> đưa về cuối (bỏ sau cùng)
            return base
        bigger = [v for k, v in cache.items() if k[0] == path and k[2:] == key[2:] and k[1] > side]
    if bigger:
        src = min(bigger, key=lambda a: max(a.shape[:2]))
        f = side / max(src.shape[:2])
        base = cv2.resize(src, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else src
    else:                        # đang kéo thanh khử nháy / khử nhiễu: tính tiếp từ bản chưa khử, khỏi giải mã lại JPG
        def plain(p, n):
            return get_base(cache, p, n, False, None, "", cfg, None)
        rgb = plain(path, side) if any(fk) else core.load_rgb(path, side, develop=True)
        if fk[1]:
            rgb = smartdn.apply(rgb, path, dv.effective(edit), load=plain)
        base = pipeline.base_auto(rgb, auto, target, cfg, cam, edit)
    with _CACHE_LOCK:
        for k in [k for k in cache if any(fk) and any(k[5]) and k[5] != fk and k[0] == path]:
            cache.pop(k)         # mức khử cũ của ảnh này
        if max(base.shape[:2]) > BASE_SIDE:     # chỉ giữ 1 bản độ phân giải cao (tốn RAM)
            for k in [k for k in cache if max(cache[k].shape[:2]) > BASE_SIDE]:
                cache.pop(k)
        while len(cache) >= 14:
            cache.pop(next(iter(cache)))
        cache[key] = base
        sysmem.trim(cache, sysmem.share(.03, 110, 420), lambda a: a.nbytes)
    return base


def placeholder_image(path, crop, side=1100):
    """Ảnh tạm hiện ngay khi mở ảnh (preview nhúng trong JPG hoặc giải mã nhanh), đã cắt theo crop."""
    im = fastjpeg.embedded_preview(path, min_side=900)
    if im is not None:
        rgb = np.asarray(im, np.float32) / 255.0
    else:
        rgb = core.load_rgb(path, side)
    if crop:
        h, w = rgb.shape[:2]
        x, y, cw, ch = crop
        rgb = rgb[int(y * h):max(int(y * h) + 1, int((y + ch) * h)), int(x * w):max(int(x * w) + 1, int((x + cw) * w))]
    return to_qimage(np.ascontiguousarray(rgb))


def histogram(rgb):
    s = rgb[::3, ::3].reshape(-1, 3)
    return np.stack([np.bincount(np.clip((s[:, c] * 127).astype(np.int32), 0, 127), minlength=128)
                     for c in range(3)]).astype(np.float32)


def stats(rgb, scope):
    """-> (histogram, (phần bệt đen, phần cháy), dữ liệu vectorscope hoặc None)."""
    got = native.stats(rgb, FULL if scope else 0.0)
    if got is None:
        light = rgb[::4, ::4].max(axis=2)
        got = histogram(rgb), (float(np.mean(light <= 0.004)), float(np.mean(light >= 0.995))), scope_data(rgb) if scope else None
    return got


def _rgba(a):
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    return QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888).copy()


def _argb(a):
    """Điểm ảnh ARGB (đã nhân alpha) do Rust tính -> QImage đúng kiểu Qt vẽ nhanh nhất."""
    h, w = a.shape
    return QImage(a.data, w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()


def tint_image(mask, rgb_col, alpha):
    """Mask (0..1) -> lớp màu trong suốt phủ lên ảnh."""
    fast = native.tint(mask, rgb_col, alpha)
    if fast is not None:
        return _argb(fast)
    h, w = mask.shape
    a = np.zeros((h, w, 4), np.uint8)
    a[..., 0], a[..., 1], a[..., 2] = rgb_col
    a[..., 3] = (np.clip(mask, 0, 1) * alpha).astype(np.uint8)
    return _rgba(a)


def _edges(rgb):
    """Visualize Spots: chỉ còn đường nét, đốm bụi hiện rõ trên nền trắng."""
    g = cv2.cvtColor(np.clip(rgb, 0, 1).astype(np.float32), cv2.COLOR_RGB2GRAY)
    lines = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.0), cv2.CV_32F, ksize=3)) * 12
    return np.dstack([1 - np.clip(lines, 0, 1)] * 3)


def clip_image(out, lo, hi):
    """Cảnh báo cháy (đỏ) / bệt đen (xanh) như phím J của LrC."""
    fast = native.clip_mask(out, lo, hi)
    if fast is not None:
        return _argb(fast)
    a = np.zeros(out.shape[:2] + (4,), np.uint8)
    if hi:
        a[out.max(axis=2) >= 0.995] = (255, 40, 40, 255)
    if lo:
        a[out.max(axis=2) <= 0.004] = (40, 120, 255, 255)
    return _rgba(a)


@dataclass
class Shot:
    """Một lần dựng ảnh: mọi thiết lập được chụp lại ở luồng giao diện, nên luồng nền không phải đọc trạng thái đang đổi."""
    tab: object              # RenderMixin: các cache dùng chung và điểm nối _before_edit, _extra của tab Retouch
    item: object
    path: str
    edit: dict
    quick: bool              # đang kéo thanh: chỉ cần ảnh và histogram
    crop: tuple | None
    side: int                # cạnh dài của ảnh nền
    auto: bool               # Auto màu, cùng đích màu của nó
    target: object
    target_key: str
    cam: object              # ma trận bù màu theo máy
    cfg: dict
    clip: tuple              # hiện vùng (bệt đen, cháy trắng)
    mask_sel: int            # mask cần phủ đỏ, -1 = không
    edges: bool              # Visualize Spots: chỉ hiện đường nét
    before: bool             # cần cả ảnh "Trước"
    scope: bool              # cần số liệu vectorscope
    ver: int                 # số thứ tự thiết lập, để bỏ vùng nét của bản cũ
    view: tuple | None = None        # vùng đang phóng to: ((u0, v0, u1, v1), tỉ lệ)
    base_due: bool = True            # phải dựng lại cả ảnh nền

    def __post_init__(self):
        self.key = (self.path, self.item.mtime)
        self.seed = pipeline.seed_of(self.path)
        self.regions = automask.Regions(self.path, self.edit, compute=False)
        self.out_scale = pipeline.export_scale(self.item.width or 1, self.item.height or 1, self.crop, self.cfg, self.edit)
        self.crisp = cropai.key(self.edit, self.path, self.crop)         # AI phục hồi nét sau crop, nếu đã chạy xong

    # -------------------------------------------- vùng đang phóng to
    def sharp(self):
        """Dựng riêng vùng đang nhìn, từ ảnh cỡ gốc."""
        t0 = time.perf_counter()
        src, (rect, scale), px = self.tab.region, self.view, 1.0 / self.out_scale
        geom = src.geom(self.key, self.edit, self.auto, self.target, self.target_key, self.cfg, self.cam)
        out, r = region.render(geom, self.edit, self.crop, rect, min(1.0, scale), px, self.seed, self.regions)
        if self.crisp:
            out = cropai.apply(out, self.crisp, [max(1, round(n * scale / min(1.0, scale))) for n in out.shape[1::-1]], r)
        res = {"sharp": self._image(out), "rect": r, "scale": scale, "ver": self.ver, "quick": self.quick, **self._clipped(out)}
        if self.before:
            plain, tuned = self.tab._before_edit(self.edit), self.tab.before_from_base
            geom = src.geom(self.key, plain, self.auto and tuned, self.target, self.target_key, self.cfg, self.cam if tuned else None)
            res["before"] = to_qimage(region.render(geom, plain, self.crop, rect, min(1.0, scale), px, self.seed)[0])
        res["ms"] = (time.perf_counter() - t0) * 1000
        return res

    # -------------------------------------------- cả ảnh
    def full(self, stop):
        """Dựng cả ảnh ở cạnh `side`. stop() = True thì bỏ dở."""
        base = get_base(self.tab.base_cache, self.path, self.side, self.auto, self.target, self.target_key, self.cfg, self.cam, self.edit)
        t0 = time.perf_counter()                 # không tính thời gian nạp ảnh nền
        sc = max(base.shape[:2]) / (max(self.item.width, self.item.height) or 6000)
        st = pipeline.render_stages(base, self.edit, False, None, self.cfg, self.crop, nr_scale=sc, px_scale=sc / self.out_scale,
                                    seed=self.seed, logo=False, base_done=True, stop=stop, regions=self.regions, path=self.path,
                                    memo=self.tab.steps_of(base) if self.quick else None)
        if st is None:
            return {"stopped": True}
        out, geom = st["out"], st["geom"]
        hist, frac, scope = stats(out, self.scope)
        res = {"img": self._image(out), "w": out.shape[1], "h": out.shape[0], "sc": sc, "roi": self.view is not None, "side": self.side,
               "hist": hist, "clip_frac": frac,
               **self._clipped(out), **self._mask_overlay(geom)}
        if self.scope:
            res["scope"] = scope
        self.tab._extra(res, base, self.edit, self.crop, self.quick)
        if self.quick:
            res["ms"] = (time.perf_counter() - t0) * 1000
            return res
        res.update(self._samples(base, out, geom))
        if self.before:
            res["before"] = self._before_image(base)
        return res

    def _image(self, rgb):
        return to_qimage(_edges(rgb) if self.edges else rgb)

    def _clipped(self, out):
        return {"clip": clip_image(out, *self.clip)} if any(self.clip) else {}

    def _mask_overlay(self, geom):
        """Lớp phủ đỏ của mask đang chọn."""
        masks = self.edit.get("masks") or []
        if not 0 <= self.mask_sel < len(masks):
            return {}
        m = masking.raster(masks[self.mask_sel], geom, self.regions)
        if self.crop:
            m = cropping.apply_crop(m[..., None], self.crop)[..., 0]
        return {"mask": tint_image(m, (255, 40, 40), 120)}

    def _samples(self, base, out, geom):
        """Bản nhỏ của từng bước, để các công cụ lấy mẫu (ống hút WB, dải màu, Auto Tone, Upright)."""
        f = 900 / max(out.shape[:2])

        def shrink(x):
            return cv2.resize(x, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else x
        res = {"out": shrink(out), "geom": shrink(geom), "base": shrink(base), "geom_aspect": geom.shape[1] / geom.shape[0]}
        res["geom_noup"] = res["geom"]
        if any(self.edit.get(k) for k in UPRIGHT_KEYS):          # Upright phải đo trên ảnh chưa dựng thẳng
            flat = {k: v for k, v in self.edit.items() if k in GEOM_KEYS and k not in UPRIGHT_KEYS}
            res["geom_noup"] = pipeline.render_stages(res["base"], flat, False, None, self.cfg, None, logo=False, base_done=True)["geom"]
        return res

    def _before_image(self, base):
        """Ảnh "Trước": chưa chỉnh màu / auto, nhưng cùng hình học và crop để so sánh. Giữ vài bản gần nhất."""
        edit, cache = self.tab._before_edit(self.edit), self.tab.before_cache
        key = (self.path, self.side, json.dumps(self.crop), json.dumps(edit, sort_keys=True))
        if key not in cache:
            raw = base if self.tab.before_from_base else core.load_rgb(self.path, self.side, develop=True)
            img = to_qimage(pipeline.render_stages(raw, edit, False, None, self.cfg, self.crop, logo=False, base_done=True,
                                                   regions=automask.Regions(self.path, edit, compute=False))["out"])
            if len(cache) > 4:
                cache.pop(next(iter(cache)))
            cache[key] = img
        return cache[key]


class RenderMixin:
    """Trộn vào DevelopTab: hẹn dựng, dựng, nhận kết quả, tự hạ độ phân giải khi kéo, nạp sẵn ảnh kế tiếp."""

    # ============================================================ render
    def request(self, dragging, view=False):
        """Hẹn dựng ảnh. view=True: thiết lập không đổi, chỉ đổi zoom / vị trí."""
        if not self.item or not self.isVisible():
            return
        if dragging or view:
            quiet.touch()                        # việc nền (dò nháy đèn, nạp sẵn ảnh) nhường máy
        if not view:
            self._base_due = True
            self._ver += 1
            if not self._view_scale():
                self.preview.sharp = self.preview.sharp_before = None
        self.pending = dragging if not view else bool(self.pending)
        # đang hẹn rồi thì giữ nguyên giờ hẹn: chuột gửi sự kiện dày hơn 10 ms mà hẹn lại từ đầu mỗi lần thì ảnh
        # không bao giờ được dựng cho tới khi dừng tay
        if not self.timer.isActive():
            self.timer.start(8 if dragging or view else 0)

    def steps_of(self, base):
        """Các bước đã dựng khi đang kéo thanh, của đúng ảnh nền này (develop.Latest)."""
        if self._steps is None or self._steps[0] is not base:
            self._steps = base, dv.Latest()
        return self._steps[1]

    def _view_scale(self):
        """Ảnh nền không đủ nét cho cỡ đang xem (phóng to, hoặc crop sâu nên phần còn lại phải kéo giãn cho vừa khung) -> tỉ lệ dựng
        vùng nét: 1 = điểm ảnh gốc, tới 2 khi AI đã phục hồi nét sau crop. 0: ảnh nền đủ nét."""
        p, it = self.preview, self.item
        if not it or p.after is None or not p.full_size or self.tool == "crop":
            return 0.0
        fw = p.full_size[0]
        s = p.image_rect().width() * p.devicePixelRatioF() / max(fw, 1)
        long, base = max(it.width, it.height) or 6000, self._base_side()
        up = cropai.UP if cropai.key(dv.effective(it.edit), it.path, it.crop) else 1.0
        return min(up, s) if (long > base or up > 1) and s > min(1.0, base / long) * 1.05 else 0.0

    def _base_side(self, it=None):
        """Cạnh dài ảnh nền vừa đủ nét cho khung xem hiện tại. Màn hình laptop nhỏ cần chưa tới một nửa số điểm ảnh của màn
        hình lớn, nên dựng nhanh hơn hẳn mà nhìn y như nhau. it: ảnh khác ảnh đang xem (để nạp sẵn)."""
        p, it = self.preview, it or self.item
        w, h = it.width or 6000, it.height or 4000
        x0, y0, x1, y1 = cropping.crop_box(None if self.tool == "crop" else it.crop, w, h)
        fit = min(p.width() / (x1 - x0), p.height() / (y1 - y0))
        now = fit if p.zoom == "fit" else max(p.width() / (x1 - x0), p.height() / (y1 - y0)) if p.zoom == "fill" else p.zoom / p.devicePixelRatioF()
        need = [s * p.devicePixelRatioF() * max(w, h) for s in (now, fit)]
        need = need[0] if need[0] <= BASE_SIDE * 1.05 else need[1]      # phóng to nữa thì đã có vùng nét dựng riêng
        return next((s for s in BASE_SIDES if s * 1.02 >= need), BASE_SIDE)

    def _view_spec(self, dragging):
        """Vùng cần dựng nét: ((u0, v0, u1, v1), tỉ lệ) hoặc None."""
        s = self._view_scale()
        if not s:
            return None
        p = self.preview
        v = p.visible_rect01()
        m = 0.0 if dragging else .08              # chừa lề để kéo ảnh một chút vẫn nét
        w, h = v.width() * m, v.height() * m
        rect = (max(0.0, v.left() - w), max(0.0, v.top() - h), min(1.0, v.right() + w), min(1.0, v.bottom() + h))
        if dragging:
            px = max(v.width() * p.full_size[0], v.height() * p.full_size[1]) * s
            s *= min(1.0, self.roi_side / max(px, 1))
        return rect, s

    def _kick(self):
        """Dựng khung hình đang chờ (nếu có và không bận)."""
        if self.busy or self.pending is None or not self.item:
            return
        quick, self.pending = self.pending, None
        shot = self._shot(quick)
        self._base_due = False
        self.main.masks.fill([shot.item])         # vùng AI chưa có: tìm ở luồng nền rồi dựng lại
        self.busy = True
        self.gen += 1

        def stop():                              # có thao tác mới hơn đang chờ: bỏ dở bản đầy đủ
            return not quick and self.pending is True

        def work():
            if shot.view:
                self.ssig.done.emit(0, shot.sharp(), shot.path)
                if not shot.base_due:
                    return {"view": True}
                if stop():
                    return {"stopped": True}
            return shot.full(stop)
        self.pool.start(FnJob(self.gen, work, self.rsig, shot.path))

    def _shot(self, quick):
        """Chụp lại mọi thiết lập ảnh hưởng tới lần dựng này. quick: đang kéo thanh."""
        it, m = self.item, self.main
        auto = self.auto_of(it)
        edit = {k: v for k, v in (it.edit or {}).items() if not (self.shape_peek and k in SHAPE_KEYS)}
        shot = Shot(
            tab=self, item=it, path=it.path, edit=edit, quick=quick,
            crop=None if self.tool == "crop" else it.crop,
            side=min(self.drag_side, self._base_side()) if quick else self._base_side(),
            auto=auto, target=m.target_for(it) if auto else None, target_key=json.dumps(m.target_key_for(it)) if auto else "",
            cam=m.cam_of(it), cfg=m.cfg, clip=self.clip,
            mask_sel=self.mask_sel if self.overlay_shown() else -1,
            edges=self.tool == "spot" and self.k_visualize.isChecked(),
            before=self.preview.show_before or self.preview.mode != "loupe",
            scope=self.scope.on(), ver=self._ver)
        if shot.crop == self._shown_crop:         # khung vừa đổi: dựng ảnh nền trước rồi mới tới vùng nét
            shot.view = self._view_spec(quick)
        if quick and shot.view:
            if self.region.ready(shot.key, shot.edit, auto, shot.target_key, shot.cam):
                shot.side = 480                  # vùng nét che hết màn hình; ảnh nền chỉ để vẽ histogram
            else:
                shot.view = None                 # chưa có sẵn (vd đang kéo Transform): tạm dùng ảnh nền
        shot.base_due = self._base_due or not shot.view
        return shot

    # điểm nối cho tab Retouch (kế thừa DevelopTab)
    draft = None                          # tab Retouch: rt_* đang đặt thử cho lần xuất, None = dùng bình thường

    before_from_base = False

    def _before_edit(self, edit):
        """Thiết lập của ảnh "Trước": chỉ giữ hình học."""
        return {k: v for k, v in edit.items() if k in GEOM_KEYS}

    def _extra(self, res, base, edit, crop, dragging):
        pass

    def _adapt_drag(self, ms):
        """Kéo thanh: máy dựng chậm thì hạ độ phân giải tạm thời để ảnh vẫn theo kịp tay (như LrC)."""
        self._drag_ms = ms if self._drag_ms is None else self._drag_ms * 0.6 + ms * 0.4
        self.drag_side, self._drag_ms = self._adapt(DRAG_SIDES, self.drag_side, self._drag_ms)

    @staticmethod
    def _adapt(sides, cur, ms):
        i = sides.index(cur) if cur in sides else 0
        if ms > DRAG_TARGET_MS * 1.5 and i < len(sides) - 1:
            return sides[i + 1], None
        if ms < DRAG_TARGET_MS * 0.5 and i > 0:
            return sides[i - 1], None
        return cur, ms

    def _sharp_done(self, _gen, res, path):
        """Vùng nét đã dựng xong: phủ lên ảnh đang xem."""
        p = self.preview
        if not self.item or path != self.item.path or p.after is None or not self._view_scale():
            return
        if res["quick"]:
            self._roi_ms = res["ms"] if self._roi_ms is None else self._roi_ms * .6 + res["ms"] * .4
            self.roi_side, self._roi_ms = self._adapt(ROI_SIDES, self.roi_side, self._roi_ms)
        p.sharp = (QPixmap.fromImage(res["sharp"]), res["rect"], res["scale"])
        p.sharp_before = (QPixmap.fromImage(res["before"]), res["rect"], res["scale"]) if "before" in res else None
        p.sharp_clip = res.get("clip")
        p.update()

    @staticmethod
    def _full_size(it, crop, res):
        """Cỡ gốc của phần ảnh đang xem; lấy từ cỡ file để không lệch theo độ phân giải của từng lần dựng."""
        if it.width and it.height:
            x0, y0, x1, y1 = cropping.crop_box(crop, it.width, it.height)
            if abs((x1 - x0) / (y1 - y0) - res["w"] / res["h"]) < .01 * res["w"] / res["h"]:
                return x1 - x0, y1 - y0
        return res["w"] / res["sc"], res["h"] / res["sc"]

    def _neighbors(self):
        """Hai ảnh kế tiếp và ảnh trước trong filmstrip (để nạp sẵn)."""
        v = self.main.view
        cur = v.currentIndex()
        out = []
        if cur.isValid():
            for r in (cur.row() + 1, cur.row() - 1, cur.row() + 2):
                if 0 <= r < self.main.proxy.rowCount():
                    it = self.main.proxy.index(r, 0).data(ItemRole)
                    if it is not None and it is not self.item:
                        out.append(it)
        return out

    def _prefetch(self):
        """Nạp sẵn ảnh nền của ảnh kế tiếp / trước (luồng riêng) để chuyển ảnh gần như tức thì."""
        cfg, cache = self.main.cfg, self.base_cache
        it, src = self.item, self.region
        def later(fn):
            """Chạy khi người dùng ngơi tay, trừ khi họ đã sang ảnh khác."""
            def run():
                quiet.wait()
                return self.item is it and fn() is not None
            self.xpool.start(FnJob(0, run, self.nsig, it.path))
        if max(it.width, it.height) > BASE_SIDE and not sysmem.small():          # giải mã sẵn ảnh cỡ gốc: bấm phóng to là nét ngay
            key = (it.path, it.mtime)
            later(lambda: src.raw(key))
        for n in self._neighbors():
            auto, side = self.auto_of(n), self._base_side(n)
            target = self.main.target_for(n) if auto else None
            tkey = json.dumps(self.main.target_key_for(n)) if auto else ""
            cam = self.main.cam_of(n)
            edit = dict(n.edit or {})
            key = (n.path, side, auto, tkey, json.dumps(cam),
                   (flicker.key(dv.effective(edit)), smartdn.key(dv.effective(edit), n.path)))
            if key not in cache:
                later(lambda p=n.path, s=side, a=auto, t=target, k=tkey, c=cam, e=edit: get_base(cache, p, s, a, t, k, cfg, c, e))

    def _start_placeholder(self, it):
        crop = it.crop
        self.ppool.start(FnJob(self.gen, lambda: placeholder_image(it.path, crop), self.psig, it.path))

    def _placeholder_done(self, _gen, img, path):
        p = self.preview
        if not self.item or path != self.item.path or self._shown_path == path or not hasattr(img, "width"):
            return
        crop = None if self.tool == "crop" else self.item.crop
        p.view_crop = tuple(crop) if crop else (0.0, 0.0, 1.0, 1.0)
        p.set_images(QPixmap.fromImage(img), None)
        self._shown_path = path

    def _rendered(self, gen, res, path):
        """Nhận kết quả của _kick ở luồng giao diện: vẽ lên, rồi dựng tiếp nếu còn thiếu gì."""
        self.busy = False
        if isinstance(res, str):
            self.main.log("Lỗi dựng preview: " + res.splitlines()[0])
            print(res)
        elif "stopped" in res:
            self._base_due = True
            self._finish()
        elif "view" in res:
            if self._sharp_missing():             # ảnh đã bị kéo đi trong lúc dựng
                self._finish()
        elif self.item and path == self.item.path:
            self._show(res)
            if "out" not in res:                  # vừa thả tay: dựng lại bản đầy đủ
                self._base_due = self._base_due or self.pending is None
                self._finish()
            elif self._sharp_missing():           # phóng to trong lúc dựng ảnh nền: còn thiếu vùng nét
                self._finish()
            elif self.pending is None:
                self._prefetch()
        if self.pending is not None:
            self._kick()

    def _finish(self):
        """Hẹn dựng thêm một bản đầy đủ, trừ khi đã có thay đổi khác đang chờ."""
        if self.pending is None:
            self.pending = False

    def _resized(self):
        """Khung xem vừa đổi cỡ (hoặc đổi mức zoom): dựng lại nếu ảnh đang có không còn đủ nét."""
        if self.item and self._shown_path == self.item.path:
            blurry = self._base_side() > self._shown_side
            self._base_due = self._base_due or blurry
            if blurry or self._sharp_missing():
                self.request(False, view=True)

    def _sharp_missing(self):
        scale = self._view_scale()
        return bool(scale) and not self.preview.covered(scale)

    def _show(self, res):
        """Đưa một lần dựng lên ảnh, histogram, vectorscope, đường cong và Navigator."""
        it, p, edit = self.item, self.preview, self.item.edit or {}
        self._shown_path = it.path
        if "ms" in res:
            self._adapt_drag(res["ms"])
        pm = QPixmap.fromImage(res["img"])
        p.set_images(pm, QPixmap.fromImage(res["before"]) if res.get("before") is not None else p.before)
        crop = self._shown_crop = None if self.tool == "crop" else it.crop
        p.view_crop = tuple(crop) if crop else (0.0, 0.0, 1.0, 1.0)
        p.full_size = self._full_size(it, crop, res)
        if not res["roi"]:
            p.sharp = p.sharp_before = p.sharp_clip = None
        p.clip_img, p.mask_img = res.get("clip"), res.get("mask")
        if "out" in res:
            self._shown_side = res["side"]
            self.last = {k: res.get(k) for k in ("out", "geom", "base", "geom_aspect", "geom_noup")}
            if self.tool == "crop":
                p.geom_aspect = res["geom_aspect"]
            self.navigator.set_pix(pm.scaled(NAV_SIDE, NAV_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        notes = [t for on, t in ((self.main.cam_of(it) is not None, "Bù máy"), (self.auto_of(it), "Auto màu"), (dv.get(edit, "bw"), "B&W"))
                 if on] + ["đã chỉnh" if dv.is_edited(edit) else "chưa chỉnh"]
        self.hist.values = {k: dv.get(edit, k) for k in ("blacks", "shadows", "exposure", "highlights", "whites")}
        self.hist.set_hist(res["hist"], " · ".join(notes), res.get("clip_frac"))
        if "scope" in res:
            self.scope.set_data(res["scope"])
        self.curve.set_hist(res["hist"])
        self.pcurve.set_hist(res["hist"])
        self.navigator.zoomed, self.navigator.view = p.zoomed(), p.visible_rect01()
        self._update_film_head()
