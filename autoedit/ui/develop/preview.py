"""Vùng xem ảnh của tab Develop (kiểu Loupe trong Develop của LrC).

- Zoom như LrC: nhấp chuột trái 1 lần = phóng to đúng chỗ nhấp (điểm đó nằm yên dưới con trỏ), nhấp lần nữa = về
  Fit; đang phóng to thì kéo để di chuyển. Mức phóng to lấy theo lựa chọn ở Navigator (mặc định 1:1).
- Before/After: Loupe, Trái|Phải, Trên|Dưới, Chia đôi trái/phải, Chia đôi trên/dưới.
- Lớp công cụ: Crop (kéo góc/cạnh, kéo ngoài khung để xoay), Spot Removal, Red Eye, Masking (Linear / Radial / Brush),
  Nắn dáng (thẻ số trên đầu từng người, cọ nắn tay), Guided Upright (vẽ đường dẫn), ống hút WB, Target Adjustment (kéo dọc trên ảnh), báo cháy sáng / mất vùng tối.

Toạ độ công cụ dùng không gian hình học chuẩn hoá (0..1, trước crop). Ảnh đang hiển thị là phần crop
`view_crop` = (x, y, w, h) của không gian đó (hoặc cả ảnh khi đang dùng công cụ Crop)."""
from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QWidget

from autoedit.ui.common.widgets import zoom_lerp_rect

CLICK_SLOP = 4        # nhấp mà di chuột dưới ngưỡng này (px) vẫn tính là nhấp, không phải kéo
_ZOOM_CURSORS = {}


ZOOM_MS = 220          # thời gian hiệu ứng zoom
TAG = 11               # bán kính thẻ số trên đầu từng người (Nắn dáng)


def zoom_cursor(plus=True):
    """Con trỏ kính lúp (+ phóng to, - thu nhỏ) giống LrC."""
    if plus not in _ZOOM_CURSORS:
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addEllipse(QRectF(3, 3, 17, 17))
        path.moveTo(18, 18)
        path.lineTo(28, 28)
        path.moveTo(7.5, 11.5)
        path.lineTo(15.5, 11.5)
        if plus:
            path.moveTo(11.5, 7.5)
            path.lineTo(11.5, 15.5)
        for col, wdt in (("#000000", 4.2), ("#ffffff", 2.0)):
            p.strokePath(path, QPen(QColor(col), wdt, Qt.SolidLine, Qt.RoundCap))
        p.end()
        _ZOOM_CURSORS[plus] = QCursor(pm, 11, 11)
    return _ZOOM_CURSORS[plus]


BG_COLORS = [("Đen", "#000000"), ("Xám tối", "#262626"), ("Xám vừa", "#3d3d3d"), ("Xám sáng", "#7a7a7a"),
             ("Trắng", "#ffffff")]


class DevPreview(QWidget):
    navigate = Signal(int)
    picked = Signal(float, float)                 # ống hút WB: toạ độ trên ảnh đang xem (0..1)
    probed = Signal(object)                       # (r, g, b) dưới con trỏ, None khi ra khỏi ảnh
    spotAdd = Signal(float, float)
    spotSelect = Signal(int)
    spotChanged = Signal(int, bool)               # chỉ số, đang kéo?
    redeyeAdd = Signal(dict)
    redeyeSelect = Signal(int)
    redeyeChanged = Signal(int, bool)
    cropChanged = Signal(object, bool)            # [x, y, w, h], đang kéo?
    angleChanged = Signal(float, bool)
    maskEdited = Signal(bool)                     # part đang chọn bị sửa (đang kéo?)
    maskCreated = Signal(dict)                    # vẽ xong một part mới (linear / radial)
    brushStroke = Signal(dict, bool)
    pushStroke = Signal(dict, bool)               # nét nắn tay {mode, r, pts} (toạ độ hình học), đang kéo?
    personPicked = Signal(object)                 # bấm thẻ số trên đầu một người: chỉ số, None = bỏ chọn
    colorPicked = Signal(float, float)            # Color Range: toạ độ hình học
    tatDrag = Signal(float, float, float, bool)   # Target Adjustment: u, v (ảnh đang xem), delta, đang kéo?
    guidesChanged = Signal(object)
    keyAction = Signal(str)
    zoomChanged = Signal()
    resized = Signal()
    zoomRequest = Signal(object, object)          # mức zoom ("fit" hoặc số), điểm neo (QPointF hoặc None)

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(300, 200)
        self.after = None
        self.before = None
        self.message = "Chọn một ảnh ở filmstrip bên dưới"
        self.label = ""
        self.mode = "loupe"           # loupe | lr | tb | split_lr | split_tb
        self.show_before = False      # phím \ ở Loupe
        self.zoom = "fit"             # fit | fill | số (1.0 = 100% điểm ảnh gốc)
        self.full_size = None         # (w, h) độ phân giải gốc của phần ảnh đang xem
        self.sharp = None             # vùng nét cỡ gốc phủ lên ảnh khi phóng to: (pixmap, (u0, v0, u1, v1), tỉ lệ)
        self.sharp_before = None
        self.sharp_clip = None
        self.zc = [0.5, 0.5]
        self.bg = QColor("#262626")
        self.probing, self.center_zoom = True, False     # Cài đặt: số RGB dưới con trỏ, nhấp phóng to đưa điểm vào giữa
        self._probe_key = self._probe_img = None
        self.tool = None              # None | crop | spot | redeye | mask | wb | tat | guided
        self.view_crop = (0.0, 0.0, 1.0, 1.0)
        self.clip_img = None
        self.mask_img = None
        self.show_area = False        # tab Retouch: phủ vùng da
        self.overlay_mode = "auto"    # auto | always | never (hiện ghim công cụ)
        # dữ liệu công cụ (tab Edit đưa vào, sửa trực tiếp)
        self.crop = None              # [x, y, w, h] trên ảnh không crop
        self.crop_ratio = None        # w/h theo điểm ảnh, None = tự do
        self.geom_aspect = 1.5        # w/h của ảnh hình học
        self.angle = 0.0
        self.spots = []
        self.spot_sel = -1
        self.eyes = []
        self.eye_sel = -1
        self.parts = []               # part của mask đang chọn
        self.part_sel = -1
        self.new_part = None          # linear | radial | brush | color | None
        self.brush = {"size": 0.04, "feather": 60, "flow": 100, "density": 100, "erase": False}
        self.people = []              # Nắn dáng: chỗ đặt thẻ số của từng người [(gx, gy)], trống nếu ảnh có một người
        self.person = None            # người đang chọn
        self.push_mode = None         # cọ nắn tay đang bật: push | shrink | grow | restore
        self.push_r = 0.06
        self.guides = []
        self.show_pins = True
        self._drag = None
        self._mouse = None
        self._stroke = None
        # hiệu ứng zoom: ảnh hiện có phóng / thu dần từ khung cũ sang khung mới (~0,22 s) trong lúc bản nét
        # cho mức zoom mới đang được dựng -> không còn khoảnh khắc ảnh nhảy / mờ khi chờ preview
        self._zfrom = self._zto = None
        self._zanim = QVariantAnimation(self)
        self._zanim.setDuration(ZOOM_MS)
        self._zanim.setEasingCurve(QEasingCurve.OutCubic)
        self._zanim.setStartValue(0.0)
        self._zanim.setEndValue(1.0)
        self._zanim.valueChanged.connect(lambda _v: self.update())
        self._zanim.finished.connect(self._zoom_anim_done)

    # ------------------------------------------------------------ dữ liệu
    @property
    def pix(self):
        return self.after

    def set_images(self, after, before=None):
        self.after = after
        self.before = before
        self.update()

    def set_message(self, msg):
        self.after = None
        self.before = None
        self.message = msg
        self.update()

    # ------------------------------------------------------------ hình học hiển thị
    def _areas(self):
        r = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        if self.tool is None and self.mode == "lr":
            w = (r.width() - 6) / 2
            return [("before", QRectF(r.left(), r.top(), w, r.height())),
                    ("after", QRectF(r.left() + w + 6, r.top(), w, r.height()))]
        if self.tool is None and self.mode == "tb":
            h = (r.height() - 6) / 2
            return [("before", QRectF(r.left(), r.top(), r.width(), h)),
                    ("after", QRectF(r.left(), r.top() + h + 6, r.width(), h))]
        return [("main", r)]

    def _scale(self, area, pix):
        iw, ih = pix.width(), pix.height()
        if self.zoom == "fit":
            return min(area.width() / iw, area.height() / ih)
        if self.zoom == "fill":
            return max(area.width() / iw, area.height() / ih)
        fw = (self.full_size or (iw, ih))[0]
        return float(self.zoom) * fw / iw

    def image_rect(self, area=None, pix=None):
        pix = pix or self.after
        if pix is None:
            return QRectF()
        if area is None:
            area = [a for k, a in self._areas() if k in ("main", "after")][0]
        s = self._scale(area, pix)
        w, h = pix.width() * s, pix.height() * s
        if self.full_size and abs(self.full_size[1] * w / self.full_size[0] - h) < h * .01:
            h = self.full_size[1] * w / self.full_size[0]     # ảnh nền đổi cỡ (đang kéo / đứng yên) khung vẫn y nguyên
        x = area.center().x() - self.zc[0] * w
        y = area.center().y() - self.zc[1] * h
        x = area.left() + (area.width() - w) / 2 if w <= area.width() else min(area.left(), max(area.right() - w, x))
        y = area.top() + (area.height() - h) / 2 if h <= area.height() else min(area.top(), max(area.bottom() - h, y))
        return QRectF(x, y, w, h)

    def zoomed(self):
        return self.zoom != "fit"

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()

    def set_zoom(self, z, center=None):
        if center is not None:
            self.zc = [min(max(center[0], 0.0), 1.0), min(max(center[1], 0.0), 1.0)]
        self.zoom = z
        self.zoomChanged.emit()
        self.update()

    def color_at(self, pos):
        """(r, g, b) 0..255 của ảnh đã chỉnh tại vị trí chuột; None nếu ngoài ảnh."""
        if self.after is None:
            return None
        for k, a in self._areas():
            r = self.image_rect(a)
            if a.contains(pos) and r.contains(pos) and k in ("main", "after"):
                if self._probe_key != self.after.cacheKey():
                    self._probe_key, self._probe_img = self.after.cacheKey(), self.after.toImage()
                im = self._probe_img
                x, y = int((pos.x() - r.left()) / r.width() * im.width()), int((pos.y() - r.top()) / r.height() * im.height())
                return im.pixelColor(min(x, im.width() - 1), min(y, im.height() - 1)).getRgb()[:3]
        return None

    def leaveEvent(self, e):
        self.probed.emit(None)
        super().leaveEvent(e)

    def zoom_at(self, z, pos=None, animate=True, center=False):
        """Đổi zoom, giữ điểm ảnh dưới `pos` nằm yên dưới con trỏ (như LrC); có hiệu ứng phóng / thu mượt."""
        main = [a for k, a in self._areas() if k in ("main", "after")][0]
        r0 = self.image_rect(main) if (animate and self.after is not None) else QRectF()
        self._zoom_at(z, pos, center)
        if r0.isEmpty() or len(self._areas()) != 1 or self.tool == "crop":
            return
        r1 = self.image_rect(main)
        if abs(r1.width() - r0.width()) < 1 and abs(r1.left() - r0.left()) < 1 and abs(r1.top() - r0.top()) < 1:
            return
        self._zfrom, self._zto = r0, r1
        self._zanim.stop()
        self._zanim.start()

    def _zoom_anim_done(self):
        self._zfrom = self._zto = None
        self.update()

    def _zoom_anim_rect(self):
        return zoom_lerp_rect(self._zfrom, self._zto, float(self._zanim.currentValue() or 0.0))

    def _zoom_at(self, z, pos=None, center=False):
        if pos is None or self.after is None or z in ("fit", "fill"):
            self.set_zoom(z)
            return
        area, pix = None, self.after
        for k, a in self._areas():
            if a.contains(pos):
                area = a
                if k == "before" and self.before is not None:
                    pix = self.before
                break
        if area is None:
            area = [a for k, a in self._areas() if k in ("main", "after")][0]
        r = self.image_rect(area, pix)
        u = min(max((pos.x() - r.left()) / max(r.width(), 1), 0.0), 1.0)
        v = min(max((pos.y() - r.top()) / max(r.height(), 1), 0.0), 1.0)
        if center:                       # điểm nhấp ra giữa khung
            self.set_zoom(z, (u, v))
            return
        old = self.zoom
        self.zoom = z
        s = self._scale(area, pix)
        self.zoom = old
        w, h = pix.width() * s, pix.height() * s
        self.set_zoom(z, (u - (pos.x() - area.center().x()) / max(w, 1), v - (pos.y() - area.center().y()) / max(h, 1)))

    def visible_rect01(self):
        """Phần ảnh đang thấy (chuẩn hoá) để Navigator vẽ khung."""
        r = self.image_rect()
        if r.isEmpty():
            return QRectF(0, 0, 1, 1)
        area = [a for k, a in self._areas() if k in ("main", "after")][0]
        vis = r.intersected(area)
        return QRectF((vis.left() - r.left()) / r.width(), (vis.top() - r.top()) / r.height(),
                      vis.width() / r.width(), vis.height() / r.height())

    # toạ độ: view <-> ảnh đang xem (u, v) <-> hình học (gx, gy)
    def v2u(self, pt):
        r = self.image_rect()
        return (pt.x() - r.left()) / max(r.width(), 1), (pt.y() - r.top()) / max(r.height(), 1)

    def u2g(self, u, v):
        cx, cy, cw, ch = self.view_crop
        return cx + u * cw, cy + v * ch

    def g2u(self, gx, gy):
        cx, cy, cw, ch = self.view_crop
        return (gx - cx) / max(cw, 1e-6), (gy - cy) / max(ch, 1e-6)

    def g2v(self, gx, gy):
        r = self.image_rect()
        u, v = self.g2u(gx, gy)
        return QPointF(r.left() + u * r.width(), r.top() + v * r.height())

    def v2g(self, pt):
        return self.u2g(*self.v2u(pt))

    def _px_per_g(self):
        """Số pixel màn hình trên 1 đơn vị chuẩn hoá theo cạnh dài của ảnh hình học."""
        r = self.image_rect()
        cx, cy, cw, ch = self.view_crop
        gw = r.width() / max(cw, 1e-6)
        gh = r.height() / max(ch, 1e-6)
        return max(gw, gh)

    # ------------------------------------------------------------ chuột
    def contextMenuEvent(self, e):
        if self.tool in ("mask", "spot", "redeye", "crop", "guided"):
            return
        m = QMenu(self)
        sub = m.addMenu("Màu nền")
        for name, col in BG_COLORS:
            a = sub.addAction(name)
            a.triggered.connect(lambda _=False, c=col: (setattr(self, "bg", QColor(c)), self.update()))
        m.exec(e.globalPos())

    def wheelEvent(self, e):
        sizing = self.tool in ("mask", "spot") or self._pushing()
        if self.zoomed() and self.after is not None and not sizing:
            r = self.image_rect()
            d = e.angleDelta()
            self.zc[0] = min(max(self.zc[0] - d.x() / max(r.width(), 1) * 0.6, 0), 1)
            self.zc[1] = min(max(self.zc[1] - d.y() / max(r.height(), 1) * 0.6, 0), 1)
            self.zoomChanged.emit()
            self.update()
            return
        if sizing and self.after is not None:
            self.keyAction.emit("size+" if e.angleDelta().y() > 0 else "size-")
            return
        super().wheelEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.tool == "crop":
            self.keyAction.emit("crop_done")
            return
        if (self.tool is None or self.tool == "shape") and e.button() == Qt.LeftButton:
            self.mousePressEvent(e)       # nhấp nhanh 2 lần = 2 lần nhấp (vào rồi ra), như LrC

    def mousePressEvent(self, e):
        """Bấm chuột: tuỳ công cụ đang mở (crop, spot, mask...), không thì là kéo ảnh hoặc nhấp để zoom."""
        self.setFocus()
        pos = e.position()
        if self.after is None or e.button() != Qt.LeftButton:
            return
        t = self.tool
        if t == "wb":
            u, v = self.v2u(pos)
            if 0 <= u <= 1 and 0 <= v <= 1:
                self.picked.emit(u, v)
            return
        if t == "tat":
            u, v = self.v2u(pos)
            self._drag = ("tat", u, v, pos.y())
            return
        if t == "crop":
            self._crop_press(pos)
            return
        if t == "spot":
            self._spot_press(pos)
            return
        if t == "redeye":
            self._eye_press(pos)
            return
        if t == "mask":
            self._mask_press(pos, e.modifiers())
            return
        if t == "guided":
            g = self.v2g(pos)
            self.guides.append([g[0], g[1], g[0], g[1]])
            self.guides = self.guides[-4:]
            self._drag = ("guide", len(self.guides) - 1)
            return
        if t == "shape" and self._shape_press(pos):
            return
        # không có công cụ: nhấp = zoom vào / ra, kéo (khi đang zoom) = di chuyển ảnh
        self._drag = ("click", pos, list(self.zc), self.zoomed())
        if self.zoomed():
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        """Rê: báo màu dưới con trỏ và đổi hình con trỏ. Kéo: chuyển cho thao tác đang giữ trong self._drag."""
        pos = e.position()
        self._mouse = pos
        d = self._drag
        if self.probing:
            self.probed.emit(self.color_at(pos))
        if d is None:
            self._hover_cursor(pos)
            if self.tool in ("spot", "mask") or self._pushing():
                self.update()
            return
        kind = d[0]
        if kind == "click":
            _, p0, zc0, was_zoomed = d
            if not was_zoomed or (pos - p0).manhattanLength() < CLICK_SLOP:
                return
            d = self._drag = ("pan", p0, zc0)
            kind = "pan"
        if kind == "pan":
            _, p0, (cx, cy) = d
            r = self.image_rect()
            self.zc = [min(max(cx - (pos.x() - p0.x()) / max(r.width(), 1), 0.0), 1.0),
                       min(max(cy - (pos.y() - p0.y()) / max(r.height(), 1), 0.0), 1.0)]
            self.zoomChanged.emit()
        elif kind == "tat":
            _, u, v, y0 = d
            self.tatDrag.emit(u, v, (y0 - pos.y()), True)
        elif kind.startswith("crop"):
            self._crop_move(pos)
        elif kind.startswith("spot"):
            self._spot_move(pos)
        elif kind.startswith("eye"):
            self._eye_move(pos)
        elif kind.startswith("mask") or kind == "brush":
            self._mask_move(pos)
        elif kind == "push":
            self._push_move(pos)
        elif kind == "guide":
            g = self.v2g(pos)
            self.guides[d[1]][2:] = [g[0], g[1]]
        self.update()

    def mouseReleaseEvent(self, e):
        """Thả chuột: kết thúc thao tác đang giữ trong self._drag (phần tử đầu là loại thao tác) và báo bản cuối."""
        d = self._drag
        self._drag = None
        if d is None:
            return
        kind = d[0]
        if kind == "click":
            _, p0, _zc, was_zoomed = d
            if e.button() == Qt.LeftButton and (e.position() - p0).manhattanLength() < CLICK_SLOP:
                self.zoomRequest.emit("fit" if was_zoomed else None, e.position())
            self._hover_cursor(e.position())
        elif kind == "pan":
            self._hover_cursor(e.position())
        elif kind == "tat":
            self.tatDrag.emit(d[1], d[2], d[3] - e.position().y(), False)
        elif kind.startswith("crop"):
            if kind == "crop_rot":
                self.angleChanged.emit(self.angle, False)
            else:
                self.cropChanged.emit(list(self.crop) if self.crop else None, False)
        elif kind.startswith("spot") and self.spot_sel >= 0:
            self.spotChanged.emit(self.spot_sel, False)
        elif kind == "eye_new":
            ex = self.eyes[-1] if self.eyes else None
            if ex is not None and ex.get("_new"):
                ex.pop("_new")
                self.eyes.pop()
                if ex["rx"] > 0.003 and ex["ry"] > 0.003:
                    self.redeyeAdd.emit(ex)
        elif kind.startswith("eye") and self.eye_sel >= 0:
            self.redeyeChanged.emit(self.eye_sel, False)
        elif kind == "mask_new":
            part = d[1]
            ok = (math.hypot(part["x1"] - part["x0"], part["y1"] - part["y0"]) > 0.01) if part["type"] == "linear" \
                else (part["rx"] > 0.01 and part["ry"] > 0.01)
            if ok:
                self.maskCreated.emit(part)
            self._newpart = None
        elif kind == "brush":
            if self._stroke and self._stroke["pts"]:
                self.brushStroke.emit(self._stroke, False)
            self._stroke = None
        elif kind == "push":
            self._push_move(e.position(), last=True)
            st, self._stroke = self._stroke, None
            if st["mode"] != "push" or len(st["pts"]) > 1:
                self.pushStroke.emit(st, False)
        elif kind.startswith("mask"):
            self.maskEdited.emit(False)
        elif kind == "guide":
            g = self.guides[d[1]]
            if math.hypot(g[2] - g[0], g[3] - g[1]) < 0.02:
                self.guides.pop(d[1])
            self.guidesChanged.emit(list(self.guides))
        self.update()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self.keyAction.emit("enter")
            return
        if k == Qt.Key_Escape:
            self.keyAction.emit("escape")
            return
        if k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.keyAction.emit("delete")
            return
        if self.tool is None or not self.zoomed():
            if k in (Qt.Key_Left, Qt.Key_Up):
                self.navigate.emit(-1)
                return
            if k in (Qt.Key_Right, Qt.Key_Down):
                self.navigate.emit(1)
                return
        super().keyPressEvent(e)

    def _hover_cursor(self, pos):
        t = self.tool
        if t in ("wb",):
            self.setCursor(Qt.CrossCursor)
        elif t == "tat":
            self.setCursor(Qt.SizeVerCursor)
        elif t == "crop":
            h = self._crop_hit(pos)
            self.setCursor({"tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor,
                            "bl": Qt.SizeBDiagCursor, "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
                            "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor, "move": Qt.SizeAllCursor}.get(
                h, Qt.PointingHandCursor if h is None else Qt.ArrowCursor))
        elif t in ("spot", "mask", "redeye", "guided"):
            self.setCursor(Qt.BlankCursor if (t == "mask" and self.new_part == "brush") or t == "spot"
                           else Qt.CrossCursor)
        elif self.after is None:
            self.setCursor(Qt.ArrowCursor)
        elif self._pushing():
            self.setCursor(Qt.BlankCursor)
        elif t == "shape" and self._person_at(pos) is not None:
            self.setCursor(Qt.PointingHandCursor)
        elif self.zoomed():
            self.setCursor(Qt.OpenHandCursor if self._drag is None else Qt.ClosedHandCursor)
        else:
            self.setCursor(zoom_cursor(True))

    # ------------------------------------------------------------ Crop
    def _crop_rect_v(self):
        c = self.crop or [0, 0, 1, 1]
        return QRectF(self.g2v(c[0], c[1]), self.g2v(c[0] + c[2], c[1] + c[3]))

    def _crop_hit(self, pos):
        r = self._crop_rect_v()
        H = 9
        pts = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
        for k, p in pts.items():
            if abs(p.x() - pos.x()) <= H and abs(p.y() - pos.y()) <= H:
                return k
        if r.top() <= pos.y() <= r.bottom():
            if abs(pos.x() - r.left()) <= 6:
                return "l"
            if abs(pos.x() - r.right()) <= 6:
                return "r"
        if r.left() <= pos.x() <= r.right():
            if abs(pos.y() - r.top()) <= 6:
                return "t"
            if abs(pos.y() - r.bottom()) <= 6:
                return "b"
        if r.contains(pos):
            return "move"
        return None

    def _crop_press(self, pos):
        h = self._crop_hit(pos)
        c = list(self.crop or [0, 0, 1, 1])
        if h is None:     # kéo ngoài khung: xoay ảnh (như LrC)
            r = self._crop_rect_v()
            a0 = math.degrees(math.atan2(pos.y() - r.center().y(), pos.x() - r.center().x()))
            self._drag = ("crop_rot", a0, self.angle)
        else:
            self._drag = ("crop_" + h, self.v2g(pos), c)

    def _crop_move(self, pos):
        """Đang kéo khung crop: xoay, dời, hoặc kéo một cạnh / góc (giữ tỉ lệ nếu có chọn)."""
        d = self._drag
        if d[0] == "crop_rot":
            r = self._crop_rect_v()
            a = math.degrees(math.atan2(pos.y() - r.center().y(), pos.x() - r.center().x()))
            self.angle = max(-45.0, min(45.0, round(d[2] - (a - d[1]), 2)))
            self.angleChanged.emit(self.angle, True)
            return
        h = d[0][5:]
        g0, c0 = d[1], d[2]
        g = self.v2g(pos)
        x0, y0, x1, y1 = c0[0], c0[1], c0[0] + c0[2], c0[1] + c0[3]
        dx, dy = g[0] - g0[0], g[1] - g0[1]
        if h == "move":
            w, hh = x1 - x0, y1 - y0
            nx = min(max(x0 + dx, 0), 1 - w)
            ny = min(max(y0 + dy, 0), 1 - hh)
            self.crop = [nx, ny, w, hh]
        else:
            if "l" in h:
                x0 = min(max(0.0, x0 + dx), x1 - 0.03)
            if "r" in h:
                x1 = max(min(1.0, x1 + dx), x0 + 0.03)
            if "t" in h:
                y0 = min(max(0.0, y0 + dy), y1 - 0.03)
            if "b" in h:
                y1 = max(min(1.0, y1 + dy), y0 + 0.03)
            if self.crop_ratio:
                rr = self.crop_ratio / self.geom_aspect      # tỉ lệ trong toạ độ chuẩn hoá
                w, hh = x1 - x0, y1 - y0
                if h in ("l", "r"):
                    hh = w / rr
                elif h in ("t", "b"):
                    w = hh * rr
                else:
                    if w / max(hh, 1e-6) > rr:
                        hh = w / rr
                    else:
                        w = hh * rr
                s = min(1.0, 1 / max(w, 1e-6), 1 / max(hh, 1e-6))
                w, hh = w * s, hh * s
                ax = x1 if "l" in h else x0
                ay = y1 if "t" in h else y0
                if h in ("t", "b"):      # kéo cạnh trên/dưới: giữ tâm ngang
                    x0n = min(max((c0[0] + c0[2] / 2) - w / 2, 0), 1 - w)
                    x0, x1 = x0n, x0n + w
                else:
                    x0, x1 = (ax - w, ax) if "l" in h else (ax, ax + w)
                if h in ("l", "r"):
                    y0n = min(max((c0[1] + c0[3] / 2) - hh / 2, 0), 1 - hh)
                    y0, y1 = y0n, y0n + hh
                else:
                    y0, y1 = (ay - hh, ay) if "t" in h else (ay, ay + hh)
                if x0 < 0:
                    x0, x1 = 0, w
                if x1 > 1:
                    x0, x1 = 1 - w, 1
                if y0 < 0:
                    y0, y1 = 0, hh
                if y1 > 1:
                    y0, y1 = 1 - hh, 1
            self.crop = [x0, y0, x1 - x0, y1 - y0]
        self.cropChanged.emit(list(self.crop), True)

    # ------------------------------------------------------------ Spot
    def _spot_hit(self, pos):
        ppg = self._px_per_g()
        for i in range(len(self.spots) - 1, -1, -1):
            s = self.spots[i]
            r = max(4, s["r"] * ppg)
            if (self.g2v(s["x"], s["y"]) - pos).manhattanLength() <= r:
                return i, "dst"
            if (self.g2v(s["sx"], s["sy"]) - pos).manhattanLength() <= r:
                return i, "src"
        return None, None

    def _spot_press(self, pos):
        i, part = self._spot_hit(pos)
        if i is None:
            g = self.v2g(pos)
            self.spotAdd.emit(g[0], g[1])
            return
        self.spot_sel = i
        self.spotSelect.emit(i)
        s = self.spots[i]
        self._drag = ("spot_" + part, self.v2g(pos), dict(s))

    def _spot_move(self, pos):
        _k, g0, s0 = self._drag
        g = self.v2g(pos)
        s = self.spots[self.spot_sel]
        dx, dy = g[0] - g0[0], g[1] - g0[1]
        if self._drag[0] == "spot_dst":
            s["x"], s["y"] = s0["x"] + dx, s0["y"] + dy
        else:
            s["sx"], s["sy"] = s0["sx"] + dx, s0["sy"] + dy
        self.spotChanged.emit(self.spot_sel, True)

    # ------------------------------------------------------------ Red eye
    def _eye_press(self, pos):
        g = self.v2g(pos)
        for i in range(len(self.eyes) - 1, -1, -1):
            ex = self.eyes[i]
            if abs(ex["x"] - g[0]) <= ex["rx"] and abs(ex["y"] - g[1]) <= ex["ry"]:
                self.eye_sel = i
                self.redeyeSelect.emit(i)
                self._drag = ("eye_move", g, dict(ex))
                return
        ex = {"x": g[0], "y": g[1], "rx": 0.0, "ry": 0.0, "pupil": 50, "darken": 50, "_new": True}
        self.eyes.append(ex)
        self._drag = ("eye_new", g)

    def _eye_move(self, pos):
        g = self.v2g(pos)
        if self._drag[0] == "eye_new":
            g0 = self._drag[1]
            ex = self.eyes[-1]
            ex["rx"], ex["ry"] = abs(g[0] - g0[0]), abs(g[1] - g0[1])
            ex["x"], ex["y"] = g0[0], g0[1]
        else:
            g0, e0 = self._drag[1], self._drag[2]
            ex = self.eyes[self.eye_sel]
            ex["x"], ex["y"] = e0["x"] + g[0] - g0[0], e0["y"] + g[1] - g0[1]
            self.redeyeChanged.emit(self.eye_sel, True)

    # ------------------------------------------------------------ Masking
    def _linear_pts(self, p):
        a = self.g2v(p["x0"], p["y0"])
        b = self.g2v(p["x1"], p["y1"])
        return a, b, (a + b) / 2

    def _mask_hit(self, pos):
        """(chỉ số part, phần): phần = center | p0 | p1 | rx | ry | rot."""
        for i in range(len(self.parts) - 1, -1, -1):
            p = self.parts[i]
            if p.get("type") == "linear":
                a, b, c = self._linear_pts(p)
                for name, q in (("center", c), ("p0", a), ("p1", b)):
                    if (q - pos).manhattanLength() < 10:
                        return i, name
            elif p.get("type") == "radial":
                c = self.g2v(p["cx"], p["cy"])
                if (c - pos).manhattanLength() < 10:
                    return i, "center"
                an = math.radians(p.get("angle", 0))
                ppx = self.image_rect().width() / max(self.view_crop[2], 1e-6)
                ppy = self.image_rect().height() / max(self.view_crop[3], 1e-6)
                hx = c + QPointF(math.cos(an) * p["rx"] * ppx, math.sin(an) * p["rx"] * ppx)
                hy = c + QPointF(-math.sin(an) * p["ry"] * ppy, math.cos(an) * p["ry"] * ppy)
                if (hx - pos).manhattanLength() < 10:
                    return i, "rx"
                if (hy - pos).manhattanLength() < 10:
                    return i, "ry"
        return None, None

    def _mask_press(self, pos, mods):
        g = self.v2g(pos)
        i, part = self._mask_hit(pos)
        if i is not None and self.new_part is None:
            self.part_sel = i
            self._drag = ("mask_" + part, g, dict(self.parts[i]), i)
            return
        np_ = self.new_part
        if np_ == "brush":
            erase = bool(mods & Qt.AltModifier) or self.brush.get("erase")
            self._stroke = {"pts": [[round(g[0], 4), round(g[1], 4)]], "size": self.brush["size"],
                            "feather": self.brush["feather"], "flow": self.brush["flow"],
                            "density": self.brush.get("density", 100), "erase": erase}
            self._drag = ("brush",)
            return
        if np_ == "linear":
            part = {"type": "linear", "x0": g[0], "y0": g[1], "x1": g[0], "y1": g[1]}
            self._newpart = part
            self._drag = ("mask_new", part)
            return
        if np_ == "radial":
            part = {"type": "radial", "cx": g[0], "cy": g[1], "rx": 0.0, "ry": 0.0, "angle": 0.0, "feather": 50}
            self._newpart = part
            self._drag = ("mask_new", part)
            return
        if np_ == "color":
            self.colorPicked.emit(g[0], g[1])
            return

    def _mask_move(self, pos):
        """Đang kéo một phần của mask: nét cọ, gradient, hoặc điểm điều khiển."""
        g = self.v2g(pos)
        d = self._drag
        if d[0] == "brush":
            st = self._stroke
            last = st["pts"][-1]
            if math.hypot(g[0] - last[0], g[1] - last[1]) > st["size"] * 0.25:
                st["pts"].append([round(g[0], 4), round(g[1], 4)])
                self.brushStroke.emit(st, True)
            return
        if d[0] == "mask_new":
            p = d[1]
            if p["type"] == "linear":
                p["x1"], p["y1"] = g[0], g[1]
            else:
                p["rx"] = abs(g[0] - p["cx"])
                p["ry"] = abs(g[1] - p["cy"])
            return
        _k, g0, p0, i = d
        p = self.parts[i]
        dx, dy = g[0] - g0[0], g[1] - g0[1]
        what = d[0][5:]
        if p["type"] == "linear":
            if what == "center":
                for kx, ky in (("x0", "y0"), ("x1", "y1")):
                    p[kx], p[ky] = p0[kx] + dx, p0[ky] + dy
            elif what == "p0":
                p["x0"], p["y0"] = p0["x0"] + dx, p0["y0"] + dy
            else:
                p["x1"], p["y1"] = p0["x1"] + dx, p0["y1"] + dy
        else:
            if what == "center":
                p["cx"], p["cy"] = p0["cx"] + dx, p0["cy"] + dy
            elif what == "rx":
                an = math.radians(p0.get("angle", 0))
                vx, vy = g[0] - p0["cx"], g[1] - p0["cy"]
                p["rx"] = max(0.005, abs(vx * math.cos(an) + vy * math.sin(an)))
            elif what == "ry":
                an = math.radians(p0.get("angle", 0))
                vx, vy = g[0] - p0["cx"], g[1] - p0["cy"]
                p["ry"] = max(0.005, abs(-vx * math.sin(an) + vy * math.cos(an)))
        self.maskEdited.emit(True)

    # ------------------------------------------------------------ Nắn dáng
    def _pushing(self):
        return self.tool == "shape" and self.push_mode is not None

    def _tags(self):
        """Tâm các thẻ số trên đầu từng người, theo toạ độ màn hình (không tràn ra ngoài khung xem)."""
        room = QRectF(self.rect()).adjusted(TAG, TAG, -TAG, -TAG)
        pts = [self.g2v(*g) for g in self.people] if self.show_pins and self.overlay_mode != "never" else []
        return [QPointF(pt.x(), max(pt.y() - TAG, room.top())) if room.left() < pt.x() < room.right() else None for pt in pts]

    def _person_at(self, pos):
        """Thẻ số dưới con trỏ (chỉ số người), None nếu không có."""
        return next((i for i, c in enumerate(self._tags()) if c is not None and (c - pos).manhattanLength() < TAG * 1.4), None)

    def _shape_press(self, pos):
        """Bấm chuột ở trang Nắn dáng: bắt đầu nét cọ hoặc chọn người. False: để chuột phóng to / dời ảnh như thường."""
        if self._pushing():
            self._stroke = {"mode": self.push_mode, "r": self.push_r, "pts": [self.v2g(pos)]}
            self._drag = ("push",)
            if self.push_mode != "push":                # Đẩy phải kéo mới có tác dụng, các cọ khác bấm là thấy
                self.pushStroke.emit(self._stroke, True)
            return True
        i = self._person_at(pos)
        if i is not None:
            self.personPicked.emit(None if i == self.person else i)
        return i is not None

    def _push_move(self, pos, last=False):
        """Thêm điểm vào nét đang kéo khi con trỏ đã đi đủ xa. last: điểm lúc thả chuột, gần mấy cũng lấy."""
        st = self._stroke
        step = (pos - self.g2v(*st["pts"][-1])).manhattanLength()
        if last and step >= 1:
            st["pts"].append(self.v2g(pos))
        elif step >= max(3, .12 * st["r"] * self._px_per_g()):
            st["pts"].append(self.v2g(pos))
            self.pushStroke.emit(st, True)

    def _paint_people(self, p):
        for i, c in enumerate(self._tags()):
            if c is None:
                continue
            on = i == self.person
            p.setPen(QPen(QColor(0, 0, 0, 170), 1.5))
            p.setBrush(QColor("#2f80ed") if on else QColor(38, 38, 38, 215))
            p.drawEllipse(c, TAG, TAG)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(c.x() - TAG, c.y() - TAG, 2 * TAG, 2 * TAG), Qt.AlignCenter, str(i + 1))

    # ------------------------------------------------------------ vẽ
    def _draw_pix(self, p, pix, area, clip=None):
        r = self.image_rect(area, pix)
        p.save()
        p.setClipRect(clip if clip is not None else area)
        p.drawPixmap(r, pix, QRectF(pix.rect()))
        self._draw_sharp(p, r, self.sharp if pix is self.after else self.sharp_before)
        p.restore()
        return r

    def _draw_sharp(self, p, r, sharp):
        if sharp is not None and (self.zoomed() or self.covered()):
            u0, v0, u1, v1 = sharp[1]
            q = QRectF(r.left() + u0 * r.width(), r.top() + v0 * r.height(), (u1 - u0) * r.width(), (v1 - v0) * r.height())
            if abs(q.width() - sharp[0].width()) < 1 and abs(q.height() - sharp[0].height()) < 1:
                p.drawPixmap(q.topLeft().toPoint(), sharp[0])      # đúng 100%: chép thẳng điểm ảnh (nét và nhanh nhất)
            else:
                p.drawPixmap(q, sharp[0], QRectF(sharp[0].rect()))

    def covered(self, scale=0.0):
        """Vùng nét hiện có phủ hết phần đang thấy và đủ nét chưa."""
        if self.sharp is None:
            return False
        v, (u0, v0, u1, v1) = self.visible_rect01(), self.sharp[1]
        e = 2e-3
        return (u0 <= v.left() + e and v0 <= v.top() + e and u1 >= v.right() - e and v1 >= v.bottom() - e
                and self.sharp[2] >= scale * .95)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), self.bg)
        if self.after is None:
            p.setPen(QColor("#8a8a8a"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        areas = self._areas()
        before = self.before or self.after
        if len(areas) == 2:
            for k, a in areas:
                self._draw_pix(p, before if k == "before" else self.after, a)
                p.setPen(QColor("#d0d0d0"))
                p.drawText(QRectF(a.left() + 6, a.bottom() - 20, 200, 18), Qt.AlignLeft,
                           "Trước" if k == "before" else "Sau")
            return
        a = areas[0][1]
        if self._zfrom is not None:          # đang chạy hiệu ứng zoom: chỉ vẽ ảnh, chưa vẽ ghim / công cụ
            show = before if (self.show_before and self.tool is None) else self.after
            p.save()
            p.setClipRect(a)
            ar = self._zoom_anim_rect()
            p.drawPixmap(ar, show, QRectF(show.rect()))
            self._draw_sharp(p, ar, self.sharp if show is self.after else self.sharp_before)
            p.restore()
            return
        if self.tool is None and self.mode in ("split_lr", "split_tb"):
            r = self.image_rect(a)
            if self.mode == "split_lr":
                c1 = QRectF(a.left(), a.top(), r.center().x() - a.left(), a.height())
                c2 = QRectF(r.center().x(), a.top(), a.right() - r.center().x(), a.height())
            else:
                c1 = QRectF(a.left(), a.top(), a.width(), r.center().y() - a.top())
                c2 = QRectF(a.left(), r.center().y(), a.width(), a.bottom() - r.center().y())
            self._draw_pix(p, before, a, c1.intersected(a))
            self._draw_pix(p, self.after, a, c2.intersected(a))
            p.setPen(QPen(QColor("#ffffff"), 1))
            if self.mode == "split_lr":
                p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
            else:
                p.drawLine(QPointF(r.left(), r.center().y()), QPointF(r.right(), r.center().y()))
            p.setPen(QColor("#d0d0d0"))
            p.drawText(QRectF(r.left() + 6, r.top() + 4, 100, 18), Qt.AlignLeft, "Trước")
            p.drawText(QRectF(r.right() - 106, r.bottom() - 22, 100, 18), Qt.AlignRight, "Sau")
            return
        show = before if (self.show_before and self.tool is None) else self.after
        r = self._draw_pix(p, show, a)
        if self.clip_img is not None and not self.show_before:
            if self.sharp_clip is not None and self.covered():
                u0, v0, u1, v1 = self.sharp[1]
                p.drawImage(QRectF(r.left() + u0 * r.width(), r.top() + v0 * r.height(), (u1 - u0) * r.width(),
                                   (v1 - v0) * r.height()), self.sharp_clip)
            else:
                p.drawImage(r, self.clip_img)
        if self.mask_img is not None and (self.show_area or self.tool == "mask"):
            p.drawImage(r, self.mask_img)
        p.setRenderHint(QPainter.Antialiasing, True)
        pins = self.show_pins and self.overlay_mode != "never"
        if self.tool == "crop":
            self._paint_crop(p, r)
        elif self.tool == "spot" and pins:
            self._paint_spots(p)
        elif self.tool == "redeye":
            self._paint_eyes(p)
        elif self.tool == "mask" and pins:
            self._paint_mask(p)
        elif self.tool == "shape":
            self._paint_people(p)
            if self.push_mode:
                self._cursor_circle(p, self.push_r)
        elif self.tool == "guided":
            self._paint_guides(p)
        if self.show_before and self.tool is None:
            p.setPen(QColor("#ffcc80"))
            p.drawText(QRectF(r.left() + 8, r.top() + 6, 300, 18), Qt.AlignLeft, "TRƯỚC (ảnh gốc)")
        if self.label:
            p.setPen(QColor("#ffcc80"))
            p.drawText(QRectF(r.left() + 8, r.bottom() - 24, 600, 18), Qt.AlignLeft, self.label)

    def _paint_crop(self, p, img_r):
        cr = self._crop_rect_v()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        for rr in (QRectF(img_r.left(), img_r.top(), img_r.width(), cr.top() - img_r.top()),
                   QRectF(img_r.left(), cr.bottom(), img_r.width(), img_r.bottom() - cr.bottom()),
                   QRectF(img_r.left(), cr.top(), cr.left() - img_r.left(), cr.height()),
                   QRectF(cr.right(), cr.top(), img_r.right() - cr.right(), cr.height())):
            if rr.width() > 0 and rr.height() > 0:
                p.drawRect(rr)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 110), 1))
        for i in (1, 2):
            p.drawLine(QPointF(cr.left() + cr.width() * i / 3, cr.top()), QPointF(cr.left() + cr.width() * i / 3, cr.bottom()))
            p.drawLine(QPointF(cr.left(), cr.top() + cr.height() * i / 3), QPointF(cr.right(), cr.top() + cr.height() * i / 3))
        p.setPen(QPen(QColor("white"), 1.5))
        p.drawRect(cr)
        p.setBrush(QColor("white"))
        for pt in (cr.topLeft(), cr.topRight(), cr.bottomLeft(), cr.bottomRight()):
            p.drawRect(QRectF(pt.x() - 4, pt.y() - 4, 8, 8))
        for pt in (QPointF(cr.center().x(), cr.top()), QPointF(cr.center().x(), cr.bottom()),
                   QPointF(cr.left(), cr.center().y()), QPointF(cr.right(), cr.center().y())):
            p.drawRect(QRectF(pt.x() - 3, pt.y() - 3, 6, 6))
        c = self.crop or [0, 0, 1, 1]
        fw, fh = self.full_size or (0, 0)
        txt = f"{c[2] * 100:.0f}% x {c[3] * 100:.0f}%" + (f"  ({c[2] * fw:.0f} x {c[3] * fh:.0f})" if fw else "") + \
              (f"   góc {self.angle:+.2f}°" if self.angle else "")
        p.setPen(QColor("white"))
        p.drawText(QRectF(cr.left() + 4, cr.top() + 3, 400, 18), Qt.AlignLeft, txt)

    def _cursor_circle(self, p, r_g, col="#ffffff"):
        if self._mouse is None:
            return
        rad = max(3, r_g * self._px_per_g())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 2.5))
        p.drawEllipse(self._mouse, rad, rad)
        p.setPen(QPen(QColor(col), 1))
        p.drawEllipse(self._mouse, rad, rad)

    def _paint_spots(self, p):
        ppg = self._px_per_g()
        for i, s in enumerate(self.spots):
            sel = i == self.spot_sel
            d = self.g2v(s["x"], s["y"])
            sr = self.g2v(s["sx"], s["sy"])
            rad = max(3, s["r"] * ppg)
            p.setBrush(Qt.NoBrush)
            if sel:
                p.setPen(QPen(QColor(255, 255, 255, 140), 1, Qt.DashLine))
                p.drawEllipse(sr, rad, rad)
                ang = math.atan2(d.y() - sr.y(), d.x() - sr.x())
                a = sr + QPointF(math.cos(ang) * rad, math.sin(ang) * rad)
                b = d - QPointF(math.cos(ang) * rad, math.sin(ang) * rad)
                p.drawLine(a, b)
            p.setPen(QPen(QColor(0, 0, 0, 170), 2.5))
            p.drawEllipse(d, rad, rad)
            p.setPen(QPen(QColor("#ffffff" if sel else "#cfcfcf"), 1.3 if sel else 1))
            p.drawEllipse(d, rad, rad)
        self._cursor_circle(p, self.brush.get("spot_r", 0.02))

    def _paint_eyes(self, p):
        for i, ex in enumerate(self.eyes):
            a = self.g2v(ex["x"] - ex["rx"], ex["y"] - ex["ry"])
            b = self.g2v(ex["x"] + ex["rx"], ex["y"] + ex["ry"])
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#ffffff" if i == self.eye_sel else "#bbbbbb"), 1.3))
            p.drawEllipse(QRectF(a, b))
            c = (a + b) / 2
            p.drawLine(c - QPointF(5, 0), c + QPointF(5, 0))
            p.drawLine(c - QPointF(0, 5), c + QPointF(0, 5))

    def _pin(self, p, pt, sel):
        p.setPen(QPen(QColor("#111"), 1.5))
        p.setBrush(QColor("#ffffff") if sel else QColor("#9e9e9e"))
        p.drawEllipse(pt, 5.5, 5.5)
        if sel:
            p.setBrush(QColor("#111"))
            p.drawEllipse(pt, 2.2, 2.2)

    def _paint_mask(self, p):
        """Vẽ ghim của các mask và đường điều khiển của phần đang chọn."""
        parts = list(self.parts)
        np_ = getattr(self, "_newpart", None)
        if self._drag and self._drag[0] == "mask_new":
            parts = parts + [self._drag[1]]
        for i, part in enumerate(parts):
            sel = i == self.part_sel or part is np_
            t = part.get("type")
            if t == "linear":
                a, b, c = self._linear_pts(part)
                dx, dy = b.x() - a.x(), b.y() - a.y()
                L = max(math.hypot(dx, dy), 1e-6)
                nx, ny = -dy / L * 4000, dx / L * 4000
                for q, style in ((a, Qt.SolidLine), (c, Qt.DashLine), (b, Qt.SolidLine)):
                    p.setPen(QPen(QColor(255, 255, 255, 200 if sel else 110), 1, style))
                    p.drawLine(q - QPointF(nx, ny), q + QPointF(nx, ny))
                self._pin(p, c, sel)
                if sel:
                    for q in (a, b):
                        p.setPen(QPen(QColor("#111"), 1))
                        p.setBrush(QColor("#ffffff"))
                        p.drawEllipse(q, 3.5, 3.5)
            elif t == "radial":
                c = self.g2v(part["cx"], part["cy"])
                r = self.image_rect()
                ppx = r.width() / max(self.view_crop[2], 1e-6)
                ppy = r.height() / max(self.view_crop[3], 1e-6)
                rx, ry = part["rx"] * ppx, part["ry"] * ppy
                p.save()
                p.translate(c)
                p.rotate(part.get("angle", 0))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(255, 255, 255, 210 if sel else 110), 1.2))
                p.drawEllipse(QPointF(0, 0), rx, ry)
                f = 1 - part.get("feather", 50) / 100.0
                p.setPen(QPen(QColor(255, 255, 255, 120 if sel else 60), 1, Qt.DashLine))
                p.drawEllipse(QPointF(0, 0), rx * f, ry * f)
                if sel:
                    p.setPen(QPen(QColor("#111"), 1))
                    p.setBrush(QColor("#ffffff"))
                    for q in (QPointF(rx, 0), QPointF(-rx, 0), QPointF(0, ry), QPointF(0, -ry)):
                        p.drawRect(QRectF(q.x() - 3, q.y() - 3, 6, 6))
                p.restore()
                self._pin(p, c, sel)
            elif t == "brush" and sel:
                pts = [pt for st in part.get("strokes", []) for pt in st.get("pts", [])[:1]]
                if pts:
                    self._pin(p, self.g2v(*pts[0]), True)
        if self.new_part == "brush":
            er = self.brush.get("erase")
            rad_g = self.brush["size"]
            self._cursor_circle(p, rad_g, "#ff8a80" if er else "#ffffff")
            self._cursor_circle(p, rad_g * (1 - self.brush["feather"] / 100.0 * 0.6), "#bbbbbb")

    def _paint_guides(self, p):
        for g in self.guides:
            a, b = self.g2v(g[0], g[1]), self.g2v(g[2], g[3])
            p.setPen(QPen(QColor("#00e5ff"), 1.5))
            p.drawLine(a, b)
            p.setBrush(QColor("#00e5ff"))
            p.drawEllipse(a, 3, 3)
            p.drawEllipse(b, 3, 3)
