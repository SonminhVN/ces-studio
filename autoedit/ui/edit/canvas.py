"""Canvas của module Edit (kiểu Photoshop): hiển thị tài liệu nhiều lớp, zoom/pan, vùng chọn (marching ants),
khung biến đổi (Free Transform), và xử lý chuột cho các công cụ. Thao tác dữ liệu nằm ở EditModule (self.m)."""
from __future__ import annotations

import math
import time

import cv2
import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QCursor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from autoedit.design import compose as cp
from autoedit.ui.edit.paint import PAINT_TOOLS, SAMPLE_TOOLS, apply
from autoedit.ui.edit.qtdraw import checker_pixmap, paste_premul, premul_to_qimage
from autoedit.ui.edit.view_ops import RW, draw_aids, draw_rulers

VIEW_MARGIN = 0.25     # lề dựng thêm quanh vùng đang xem (× cỡ vùng) để cuộn nhẹ không phải dựng lại
VIEW_PART = 0.55       # chỉ dựng theo vùng khi phần cần dựng < 55% tài liệu

HANDLES = [(0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1), (0.5, 1), (0, 1), (0, 0.5)]
_BBOX = {}
SEL_TOOLS = ("marquee", "ellipse", "row", "col", "lasso", "polylasso", "maglasso", "object", "quicksel", "wand", "patch", "camove")
NO_CTRL_MOVE = ("move", "pen", "hand", "zoom", "crop", "pcrop", "ruler", "text")     # công cụ mà giữ Ctrl không đổi tạm sang Move
PICK_ALT = ("brush", "pencil", "gradient", "bucket", "shape")                        # giữ Alt = hút màu
SWAP_ALT = {"dodge": "burn", "burn": "dodge", "blurt": "sharpt", "sharpt": "blurt"}
CROP_GRIDS = 5                     # kiểu lưới gợi ý khi crop: 1/3, ô vuông, chéo, tỉ lệ vàng, không lưới


def alpha_bbox(src):
    """Khung pixel có nội dung (alpha > 0) của ảnh nguồn, có cache."""
    k = (id(src), src.shape)
    b = _BBOX.get(k)
    if b is None:
        a = src[..., 3]
        rows, cols = np.flatnonzero(a.any(1)), np.flatnonzero(a.any(0))
        b = (0, 0, src.shape[1], src.shape[0]) if len(rows) == 0 else \
            (int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1)
        if len(_BBOX) > 256:
            _BBOX.clear()
        _BBOX[k] = b
    return b


def layer_frame(L, doc):
    """Khung biến đổi: affine từ hình vuông đơn vị -> toạ độ tài liệu (hoặc None)."""
    if L is None or L.kind in ("fill", "adjust"):
        return None
    if L.is_group:
        b = L.bounds(doc)
        if not b or b[2] - b[0] < 1e-3 or b[3] - b[1] < 1e-3:
            return None
        return [b[2] - b[0], 0, b[0], 0, b[3] - b[1], b[1]]
    if L.kind == "photo":
        w, h = doc.photo_size or (0, 0)
        bx, by = 0, 0
    else:
        if L.src is None:
            return None
        x0, y0, x1, y1 = alpha_bbox(L.src)
        bx, by, w, h = x0, y0, x1 - x0, y1 - y0
    if not w or not h:
        return None
    M = L.M
    return [M[0] * w, M[1] * h, M[0] * bx + M[1] * by + M[2], M[3] * w, M[4] * h, M[3] * bx + M[4] * by + M[5]]


def linked_photos(doc, L):
    """Lớp ảnh khác đi theo khi biến đổi ảnh chính L."""
    if L is None or L.kind != "photo" or doc.photo_layer() is not L:
        return []
    return [X for X, _ in doc.walk() if X.kind == "photo" and X is not L]


def frame_of(Ls, doc):
    """Khung biến đổi của một hoặc nhiều lớp."""
    if len(Ls) == 1:
        return layer_frame(Ls[0], doc)
    bs = [b for b in (X.bounds(doc) for X in Ls if X.kind not in ("fill", "adjust")) if b]
    if not bs:
        return None
    x0, y0, x1, y1 = min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)
    return [x1 - x0, 0, x0, 0, y1 - y0, y0] if x1 - x0 > 1e-3 and y1 - y0 > 1e-3 else None


def join(a, b):
    """Khung bao của hai khung (x0, y0, x1, y1); None = rỗng."""
    if a is None or b is None:
        return a or b
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


class TfSession:
    """Một lần biến đổi lớp (một hoặc nhiều lớp): giữ bản gốc, áp affine A (doc -> doc) lên bản gốc mỗi lần kéo."""

    def __init__(self, m, Ls):
        Ls = list(Ls) if isinstance(Ls, (list, tuple)) else [Ls]
        self.m, self.L = m, Ls[0]
        self.F0 = frame_of(Ls, m.doc)
        self.A = [1, 0, 0, 0, 1, 0]
        # ảnh chính kéo theo các bản tách người / tách vùng chọn của nó (cùng ảnh, mask theo toạ độ tài liệu)
        ids = {X.id for X in Ls}
        for X in list(Ls):
            for Y in linked_photos(m.doc, X):
                if Y.id not in ids:
                    ids.add(Y.id)
                    Ls.append(Y)
        self.items = [(X, X.clone()) for X in Ls]
        self.ids = tuple(ids)
        self.dirty = None           # vùng tài liệu bị đổi bởi lần set() gần nhất (chỗ cũ và chỗ mới của các lớp)

    def set(self, A):
        self.dirty = self._bounds()
        self._apply(A)
        self.dirty = join(self.dirty, self._bounds())

    def _bounds(self):
        r = None
        for L, _ in self.items:
            r = join(r, L.bounds(self.m.doc))
        return r

    def _apply(self, A):
        self.A = A
        for L, s in self.items:
            L.M = list(s.M)
            L.mask = dict(s.mask) if s.mask else None
            L.box = list(s.box) if s.box else None
            if s.children is not None:
                L.children = [c.clone() for c in s.children]
            cp.transform_layer(L, A, self.m.doc.photo_size)
            self._keep_version(L, s)

    @staticmethod
    def _keep_version(L, s):
        """Giữ version như bản gốc: cache dựng ảnh đã tính theo ma trận nên kéo không phải tính lại pixel."""
        L.version = s.version
        if L.children is not None:
            for c, cs in zip(L.children, s.children):
                TfSession._keep_version(c, cs)

    def frame(self):
        return cp.mat_mul(self.A, self.F0) if self.F0 else None

    def cancel(self):
        self.set([1, 0, 0, 0, 1, 0])

    def changed(self):
        return any(abs(a - b) > 1e-6 for a, b in zip(self.A, [1, 0, 0, 0, 1, 0]))


# ====================================================================== canvas
class PsCanvas(QWidget):
    def __init__(self, m):
        super().__init__()
        self.m = m
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(300, 200)
        self.zoom = 1.0
        self.ox = self.oy = 0.0
        self.fit = True
        self.qimg = None
        self.qimg_scale = 1.0
        self.qimg_off = (0, 0)          # gốc ảnh đã dựng (toạ độ tài liệu * qimg_scale)
        self.qimg_view = None           # vùng đã dựng (x, y, w, h) hoặc None = cả tài liệu
        self.qimg_fast = False
        self._shown = None
        self.tool = "move"
        self.space = False
        self.drag = None
        self.hover = None
        self.tf = None              # TfSession của Free Transform (Ctrl+T)
        self.crop = None            # [x, y, w, h] (toạ độ tài liệu) khi dùng Crop
        self.crop_grid = 0          # kiểu lưới gợi ý khi crop (O)
        self.modal = None           # công cụ đang giữ chuột tới khi Enter / Esc (Distort, Perspective, Skew)
        self.skip = set()           # lớp tạm không dựng (đang được công cụ modal vẽ riêng)
        self.channel = None         # xem riêng một kênh màu: 0 / 1 / 2
        self._under = None          # (khoá, ảnh đã dựng của phần nằm dưới lớp đang chọn, ...)
        self.compare = False        # Quick Compare: chỉ hiện ảnh gốc từ Develop
        self.snap_lines = []        # đường chỉ dẫn khi bắt dính
        self.last_pt = None         # điểm cuối của nét trước (Shift+bấm = nối thẳng)
        self.erase_key = False      # đang giữ phím ` : tẩy bằng đúng đầu cọ hiện tại
        self.precise = False        # Caps Lock: con trỏ chữ thập
        self.message = "Chọn một ảnh ở filmstrip bên dưới"
        self.checker = QBrush(checker_pixmap(8))
        self.ants = 0
        self._sel_path = None
        self._sel_key = None
        self.ant_timer = QTimer(self)
        self.ant_timer.setInterval(160)
        self.ant_timer.timeout.connect(self._ant_tick)
        self.ant_timer.start()
        self.rtimer = QTimer(self)
        self.rtimer.setSingleShot(True)
        self.rtimer.setInterval(0)
        self.rtimer.timeout.connect(self._render_now)
        self._fast = False
        self._dirty = None          # vùng tài liệu cần vá ở lần dựng tới; None = dựng cả khung
        self.ztimer = QTimer(self, singleShot=True, interval=140, timeout=self.request)     # ngừng lăn zoom mới dựng nét
        self.show_edges = True

    # ------------------------------------------------------------ hiển thị
    def doc(self):
        return self.m.doc

    def ctl(self):
        """Bộ xử lý chuột riêng của công cụ hiện tại (tools_extra) hoặc None."""
        return self.modal or self.m.ctls.get(self.tool)

    def render_scale(self, fast=False):
        d = self.doc()
        dpr = self.devicePixelRatioF()
        rs = min(1.0, self.zoom * dpr)
        cap = 1.4e6 if fast else 6e6
        rs = min(rs, math.sqrt(cap / max(1, d.w * d.h)))
        return max(0.01, rs)

    def request(self, fast=False, dirty=None):
        """Hẹn dựng lại. dirty = (x0, y0, x1, y1) theo toạ độ tài liệu: chỉ chỗ đó thay đổi nên chỉ cần vá chỗ đó."""
        if self.rtimer.isActive():                       # gộp với lần hẹn đang chờ
            fast = self._fast and fast
            dirty = join(self._dirty, dirty) if self._dirty and dirty else None
        self._fast, self._dirty = fast, dirty
        self.rtimer.start()

    def _visible_doc(self, margin=0.0):
        """Vùng tài liệu đang thấy trên màn hình (x0, y0, x1, y1), nới thêm `margin` × cỡ vùng mỗi phía."""
        d = self.doc()
        x0, y0 = -self.ox / self.zoom, -self.oy / self.zoom
        x1, y1 = (self.width() - self.ox) / self.zoom, (self.height() - self.oy) / self.zoom
        mx, my = (x1 - x0) * margin, (y1 - y0) * margin
        return max(0.0, x0 - mx), max(0.0, y0 - my), min(float(d.w), x1 + mx), min(float(d.h), y1 + my)

    def _plan_render(self, fast):
        """-> (tỉ lệ dựng, vùng dựng (x, y, w, h) theo toạ độ đã nhân tỉ lệ hoặc None = cả tài liệu).
        Khi phóng to (chỉ thấy một phần ảnh) chỉ dựng vùng đang xem + lề, như Photoshop: nhanh hơn nhiều lần."""
        d = self.doc()
        rs = self.render_scale(fast)
        x0, y0, x1, y1 = self._visible_doc(VIEW_MARGIN)
        area = (x1 - x0) * (y1 - y0)
        if area <= 0 or area > VIEW_PART * d.w * d.h or not cp.view_safe(d):
            return rs, None
        want = min(1.0, self.zoom * self.devicePixelRatioF())
        rs = max(0.01, min(want, math.sqrt((1.4e6 if fast else 4e6) / area)))
        vx, vy = int(math.floor(x0 * rs)), int(math.floor(y0 * rs))
        return rs, (vx, vy, max(1, int(math.ceil(x1 * rs)) - vx), max(1, int(math.ceil(y1 * rs)) - vy))

    def _render_doc(self, d, rs, view):
        """Dựng tài liệu. Phần nằm dưới lớp đang sửa được nhớ lại, nên vẽ, kéo lớp hay kéo thanh trượt chỉ dựng phần bên trên."""
        kw = dict(view=view, skip=self.skip or None)
        photo = (self.m.photo, self.m.photo_k)
        n = self._live_split(d)
        if not n:
            return cp.render(d, rs, *photo, layers=self._before(d), **kw)
        return cp.render(d, rs, *photo, layers=d.layers[:n], onto=self._lower(d, rs, view, n), **kw)

    def _lower(self, d, rs, view, n):
        """Ảnh đã dựng của các lớp từ thứ n trở xuống (nhớ lại tới khi chúng thay đổi)."""
        photo = (self.m.photo, self.m.photo_k)
        low = d.layers[n:]
        key = (rs, view, d.w, d.h, frozenset(self.skip or ()), id(photo[0]), photo[1], cp.fingerprint(low))
        if self._under is None or self._under[0] != key:
            # giữ cả ảnh gốc và bản sao các lớp: mảng còn được giữ thì id trong khoá không bị cấp lại cho mảng khác
            self._under = (key, cp.render(d, rs, *photo, layers=low, view=view, skip=self.skip or None), photo[0],
                           [L.clone() for L in low])
        return self._under[1]

    def _state(self, d, rs, view):
        """Những gì ngoài nội dung lớp quyết định khung hình: khác đi thì không vá được, phải dựng cả khung."""
        return rs, view, d.w, d.h, id(self.m.photo), self.m.photo_k, frozenset(self.skip or ())

    def _patch(self, d, box):
        """Chỉ dựng lại vùng `box` (toạ độ tài liệu) và ghi đè lên khung đang hiện. -> False nếu phải dựng cả khung."""
        if self.qimg is None or self.compare or self.channel is not None or self.m.qm is not None or not cp.view_safe(d):
            return False
        rs, view, (ox, oy) = self.qimg_scale, self.qimg_view, self.qimg_off
        if self._shown != self._state(d, rs, view) or not any(self._plan_render(f) == (rs, view) for f in (False, True)):
            return False
        H, W = self.last_canvas.shape[:2]
        live = {L.id for L in self.m.picked()} | {self.m.active_id} | set(getattr((self.drag or {}).get("sess") or self.tf, "ids", ()))
        reach = [(cp.fx_reach(L), any(x.id in live for x, _ in d.walk([L]))) for L in d.layers]
        far = max((r for r, on in reach if on), default=0.0)             # bóng, viền... của lớp đang sửa lan ra ngoài chỗ sửa
        x0, y0 = max(0, int(math.floor((box[0] - far) * rs)) - ox - 2), max(0, int(math.floor((box[1] - far) * rs)) - oy - 2)
        x1, y1 = min(W, int(math.ceil((box[2] + far) * rs)) - ox + 2), min(H, int(math.ceil((box[3] + far) * rs)) - oy + 2)
        if x1 <= x0 or y1 <= y0:
            return True
        p = int(math.ceil(max((r for r, _ in reach), default=0.0) * rs))      # dựng dư ra để hiệu ứng ở mép vùng vá vẫn đúng
        X0, Y0, X1, Y1 = max(0, x0 - p), max(0, y0 - p), min(W, x1 + p), min(H, y1 + p)
        if (X1 - X0) * (Y1 - Y0) > 0.7 * W * H:
            return False
        n = self._live_split(d)
        img = cp.render(d, rs, self.m.photo, self.m.photo_k, skip=self.skip or None, view=(ox + X0, oy + Y0, X1 - X0, Y1 - Y0),
                        layers=d.layers[:n] if n else None, keep=False,
                        onto=self._lower(d, rs, view, n)[Y0:Y1, X0:X1] if n else None)[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        self.last_canvas[y0:y1, x0:x1] = img
        paste_premul(self.qimg, img, x0, y0)
        k = self.zoom / rs
        if self.drag is not None and self.drag["kind"] == "stroke":
            self.update(QRectF(self.ox + (ox + x0) * k, self.oy + (oy + y0) * k, (x1 - x0) * k, (y1 - y0) * k)
                        .toAlignedRect().adjusted(-2, -2, 2, 2))
        else:                                           # đang kéo lớp: khung, đường bắt dính cũng đổi
            self.update()
        return True

    def _live_split(self, d):
        """Số lớp (danh sách ngoài cùng, từ trên xuống) tính tới hết lớp đang chọn; 0 = không tách: dựng một mạch."""
        if self.compare or (self.drag is not None and self.drag["kind"] == "pan"):
            return 0
        live = {L.id for L in self.m.picked()} | {self.m.active_id}
        n = 0
        for i, L in enumerate(d.layers):
            if any(x.id in live for x, _ in d.walk([L])):
                n = i + 1
        while 0 < n < len(d.layers) and d.layers[n - 1].clip:                 # không cắt đôi một nhóm clipping mask
            n += 1
        return n if n < len(d.layers) else 0

    def _render_now(self):
        d = self.doc()
        if d is None:
            self.qimg = None
            self.update()
            return
        box, self._dirty = self._dirty, None
        if box is not None and self._patch(d, box):
            return
        rs, view = self._plan_render(self._fast)
        canvas = self._render_doc(d, rs, view)
        self.last_canvas = canvas
        if self.channel is not None:
            canvas = np.dstack([canvas[..., self.channel]] * 3 + [canvas[..., 3]])
        if self.m.qm is not None:              # Quick Mask: phủ đỏ phần chưa chọn
            h, w = canvas.shape[:2]
            a = 0.5 * (1 - cp._mask_region(self.m.qm.mask, rs, *(view[:2] if view else (0, 0)), w, h))[..., None]
            canvas = canvas * (1 - a) + np.array([1, 0, 0, 1], np.float32) * a
        self.qimg = premul_to_qimage(canvas)
        self.qimg_scale = rs
        self.qimg_off = view[:2] if view else (0, 0)
        self.qimg_view = view
        self.qimg_fast = self._fast
        self._shown = self._state(d, rs, view)
        self.update()

    def _ensure_view(self, fast=False):
        """Sau khi cuộn / kéo khung nhìn: dựng lại nếu phần đang thấy ra ngoài vùng đã dựng."""
        if not self._covers():
            self.request(fast)

    def _covers(self):
        """Ảnh đang có đủ phủ phần tài liệu đang thấy không?"""
        if self.qimg_view is None or self.doc() is None:
            return True
        s = self.qimg_scale
        vx, vy, vw, vh = self.qimg_view
        x0, y0, x1, y1 = self._visible_doc()
        return x0 * s >= vx - 1 and y0 * s >= vy - 1 and x1 * s <= vx + vw + 1 and y1 * s <= vy + vh + 1

    def set_message(self, msg):
        self.message = msg
        self.update()

    def fit_view(self):
        d = self.doc()
        if d is None:
            return
        r = RW if self.m.show_rulers else 0
        W, H = self.width() - 40 - r, self.height() - 40 - r
        self.zoom = max(0.01, min(W / d.w, H / d.h))
        self.ox = (self.width() + r - d.w * self.zoom) / 2
        self.oy = (self.height() + r - d.h * self.zoom) / 2
        self.fit = True
        self.request()

    def set_zoom(self, z, anchor=None):
        d = self.doc()
        if d is None:
            return
        z = max(0.02, min(32.0, z))
        ax, ay = anchor if anchor is not None else (self.width() / 2, self.height() / 2)
        dx, dy = (ax - self.ox) / self.zoom, (ay - self.oy) / self.zoom
        self.zoom = z
        self.ox, self.oy = ax - dx * z, ay - dy * z
        self.fit = False
        self.m.zoom_changed(z)
        self._ensure_view(fast=True)       # phóng / thu ngay trên ảnh đang có, dừng tay mới dựng lại cho nét
        self.ztimer.start()
        self.update()

    def zoom_step(self, k, anchor=None):
        steps = [0.02, 0.03, 0.05, 0.0667, 0.0833, 0.125, 0.1667, 0.25, 0.333, 0.5, 0.667, 1, 1.5, 2, 3, 4, 5, 6, 8,
                 12, 16, 24, 32]
        z = self.zoom
        if k > 0:
            nz = next((s for s in steps if s > z * 1.01), steps[-1])
        else:
            nz = next((s for s in reversed(steps) if s < z / 1.01), steps[0])
        self.set_zoom(nz, anchor)

    def resizeEvent(self, e):
        if self.fit:
            self.fit_view()
        super().resizeEvent(e)

    def to_doc(self, p):
        return ((p.x() - self.ox) / self.zoom, (p.y() - self.oy) / self.zoom)

    def to_scr(self, x, y):
        return QPointF(x * self.zoom + self.ox, y * self.zoom + self.oy)

    def _ant_tick(self):
        if self.m.sel is not None and self.show_edges and self.isVisible():
            self.ants = (self.ants + 1) % 8
            b = self.sel_path().boundingRect()             # chỉ vẽ lại quanh vùng chọn
            self.update(QRectF(self.to_scr(b.left(), b.top()), self.to_scr(b.right(), b.bottom())).toAlignedRect()
                        .adjusted(-2, -2, 2, 2))

    def sel_path(self):
        sel = self.m.sel
        if sel is None:
            return None
        key = (self.m.sel_version, round(self.zoom, 3))
        if key != self._sel_key:
            H, W = sel.shape
            s = min(1.0, max(0.05, self.zoom * 1.5), 2400 / max(W, H))
            small = cv2.resize(sel, (max(1, int(W * s)), max(1, int(H * s))), interpolation=cv2.INTER_AREA) if s < 1 else sel
            cs, _ = cv2.findContours((small > 127).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            path = QPainterPath()
            for c in cs:
                pts = c[:, 0, :].astype(np.float64) / s
                if len(pts) < 2:
                    continue
                path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
                path.closeSubpath()
            self._sel_path = path
            self._sel_key = key
        return self._sel_path

    # ------------------------------------------------------------ vẽ
    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#262626"))
        d = self.doc()
        if d is None:
            p.setPen(QColor("#8a8a8a"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            p.end()
            return
        r = QRectF(self.ox, self.oy, d.w * self.zoom, d.h * self.zoom)
        p.fillRect(r.adjusted(2, 2, 4, 4), QColor(0, 0, 0, 90))
        p.fillRect(r, self.checker)
        if self.qimg is not None:
            self.draw_image(p)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.save()
        p.translate(self.ox, self.oy)
        p.scale(self.zoom, self.zoom)
        sp = self.sel_path() if self.show_edges else None
        if sp is not None:
            if self.drag and self.drag["kind"] == "movesel":
                p.translate(*self.drag["d"])
            pen = QPen(QColor("white"), 0)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.drawPath(sp)
            pen = QPen(QColor("black"), 0)
            pen.setCosmetic(True)
            pen.setDashPattern([4, 4])
            pen.setDashOffset(self.ants)
            p.setPen(pen)
            p.drawPath(sp)
        p.restore()
        draw_aids(self, p)
        self._draw_overlays(p)
        if self.m.show_rulers:
            draw_rulers(self, p)
        p.end()

    def draw_image(self, p, dx=0.0, dy=0.0):
        """Vẽ ảnh đã dựng, dời (dx, dy) px màn hình."""
        d = self.doc()
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom * self.devicePixelRatioF() / self.qimg_scale < 2.5)
        if self.qimg_view is None:
            p.drawImage(QRectF(self.ox + dx, self.oy + dy, d.w * self.zoom, d.h * self.zoom), self.qimg)
        else:
            k = self.zoom / self.qimg_scale
            vx, vy, vw, vh = self.qimg_view
            p.drawImage(QRectF(self.ox + vx * k + dx, self.oy + vy * k + dy, vw * k, vh * k), self.qimg)

    def _cos_pen(self, color, w=1.0, dash=None):
        pen = QPen(QColor(color), w)
        pen.setCosmetic(True)
        if dash:
            pen.setDashPattern(dash)
        return pen

    def _draw_frame(self, p, F, handles=True):
        pts = [self.to_scr(*apply(F, u, v)) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        p.setPen(self._cos_pen("#1e90ff", 1))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF(pts))
        if handles:
            p.setBrush(QColor("white"))
            p.setPen(self._cos_pen("#1e90ff", 1))
            for u, v in HANDLES:
                q = self.to_scr(*apply(F, u, v))
                p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
            c = self.to_scr(*apply(F, 0.5, 0.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 4, 4)

    def _draw_overlays(self, p):
        d = self.doc()
        m = self.m
        dr = self.drag or {}
        c = self.ctl()
        if self.modal is not None:
            self.modal.draw(p)
            return
        if self.tf is not None:
            F = self.tf.frame()
            if F:
                self._draw_frame(p, F)
        elif self.tool == "move" and m.opts.get("show_tf") and m.active is not None and dr.get("kind") not in ("pan",):
            if dr.get("kind") == "tf" and dr["sess"].F0:
                self._draw_frame(p, dr["sess"].frame())
            else:
                F = frame_of(m.picked(), d)
                if F:
                    self._draw_frame(p, F, handles=not m.active.locked)
        elif c is not None:
            c.draw(p)
        if self.crop is not None:
            x, y, w, h = self.crop
            r = QRectF(self.to_scr(x, y), self.to_scr(x + w, y + h)).normalized()
            full = QRectF(self.to_scr(0, 0), self.to_scr(d.w, d.h))
            path = QPainterPath()
            path.addRect(full.united(r))
            inner = QPainterPath()
            inner.addRect(r)
            p.fillPath(path.subtracted(inner), QColor(0, 0, 0, 140))
            p.setPen(self._cos_pen("white", 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            p.setPen(self._cos_pen(QColor(255, 255, 255, 90), 1))
            self._crop_guides(p, r)
            p.setBrush(QColor("white"))
            for u, v in HANDLES:
                q = QPointF(r.left() + r.width() * u, r.top() + r.height() * v)
                p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
            p.setPen(QColor("white"))
            p.drawText(r.adjusted(4, -18, 0, 0).topLeft(), f"{int(round(w))} × {int(round(h))} px")
        k = dr.get("kind")
        if k in ("marquee", "ellipse", "shape", "crop_new"):
            a, b = dr["a"], dr["b"]
            r = QRectF(self.to_scr(*a), self.to_scr(*b)).normalized()
            p.setPen(self._cos_pen("white", 1, [4, 4]))
            p.setBrush(Qt.NoBrush)
            if k == "ellipse" or (k == "shape" and m.opts.get("shape_type") == "ellipse"):
                p.drawEllipse(r)
            elif k == "shape" and m.opts.get("shape_type") == "line":
                p.drawLine(self.to_scr(*a), self.to_scr(*b))
            else:
                p.drawRect(r)
        elif k == "lasso":
            p.setPen(self._cos_pen("white", 1, [4, 4]))
            p.drawPolyline(QPolygonF([self.to_scr(*q) for q in dr["pts"]]))
        elif k == "gradient":
            a, b = self.to_scr(*dr["a"]), self.to_scr(*dr["b"])
            p.setPen(self._cos_pen("black", 3))
            p.drawLine(a, b)
            p.setPen(self._cos_pen("white", 1))
            p.drawLine(a, b)
            p.drawEllipse(a, 3, 3)
        elif k == "guide":
            q = self.to_scr(dr["v"], dr["v"])
            p.setPen(self._cos_pen("#4affff", 1))
            p.drawLine(*((QPointF(q.x(), 0), QPointF(q.x(), self.height())) if dr["ax"] == "v" else
                         (QPointF(0, q.y()), QPointF(self.width(), q.y()))))
        bs = k == "bsize"
        if (self.tool in PAINT_TOOLS or self.tool == "quicksel") and (self.hover is not None or bs) and \
                (not self.precise or bs) and self.tf is None:
            size = m.opts.get(self.tool + "_size", 30) * self.zoom
            c = self.to_scr(*(dr["c"] if bs else self.hover))
            if bs:      # xem trước độ cứng: lõi cứng + viền mềm, kèm số
                hard = m.opts.get(self.tool + "_hard", 70) / 100.0
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 50, 50, 85))
                p.drawEllipse(c, size / 2, size / 2)
                p.setBrush(QColor(255, 50, 50, 140))
                p.drawEllipse(c, size / 2 * hard, size / 2 * hard)
                txt = f"Cỡ {m.opts.get(self.tool + '_size', 30)} px · Cứng {int(hard * 100)}%"
                tr = QRectF(c.x() - 90, c.y() + size / 2 + 8, 180, 22)
                p.setBrush(QColor(0, 0, 0, 170))
                p.drawRoundedRect(tr, 4, 4)
                p.setPen(QColor("white"))
                p.drawText(tr, Qt.AlignCenter, txt)
            p.setBrush(Qt.NoBrush)
            p.setPen(self._cos_pen(QColor(0, 0, 0, 200), 1))
            p.drawEllipse(c, size / 2 + 1, size / 2 + 1)
            p.setPen(self._cos_pen(QColor(255, 255, 255, 220), 1))
            p.drawEllipse(c, size / 2, size / 2)
        if self.tool in SAMPLE_TOOLS and m.clone_src is not None:
            c = self.to_scr(*m.clone_src)
            if m.clone_off is not None and self.hover is not None:
                c = self.to_scr(self.hover[0] + m.clone_off[0], self.hover[1] + m.clone_off[1])
            p.setPen(self._cos_pen("white", 1))
            p.drawLine(c + QPointF(-7, 0), c + QPointF(7, 0))
            p.drawLine(c + QPointF(0, -7), c + QPointF(0, 7))

    def _crop_guides(self, p, r):
        """Lưới gợi ý trong khung crop."""
        g, L = self.crop_grid % CROP_GRIDS, []
        if g in (0, 1, 3):
            ks = (1 / 3, 2 / 3) if g == 0 else [i / 8 for i in range(1, 8)] if g == 1 else (0.382, 0.618)
            for k in ks:
                L += [((k, 0), (k, 1)), ((0, k), (1, k))]
        elif g == 2:
            L = [((0, 0), (1, 1)), ((1, 0), (0, 1))]
        for a, b in L:
            p.drawLine(QPointF(r.left() + r.width() * a[0], r.top() + r.height() * a[1]),
                       QPointF(r.left() + r.width() * b[0], r.top() + r.height() * b[1]))

    # ------------------------------------------------------------ chọn lớp theo điểm
    def hit_layer(self, x, y):
        d = self.doc()

        def hit(L):
            if not L.visible or L.kind == "adjust":
                return False
            if L.mask is not None and L.mask.get("enabled", True):
                mk = L.mask
                mx, my = int(x - mk["x"]), int(y - mk["y"])
                img = mk["img"]
                v = img[my, mx] if 0 <= my < img.shape[0] and 0 <= mx < img.shape[1] else mk.get("default", 0)
                if v < 20:
                    return False
            if L.kind == "fill":
                return True
            if L.kind == "photo":
                w, h = d.photo_size or (0, 0)
                u, v = apply(cp.mat_inv(L.M), x, y)
                if not (0 <= u < w and 0 <= v < h):
                    return False
                if L.box:
                    bx, by, bw, bh = L.box
                    return bx <= x < bx + bw and by <= y < by + bh
                return True
            if L.src is None:
                return False
            u, v = apply(cp.mat_inv(L.M), x, y)
            iu, iv = int(u), int(v)
            if not (0 <= iv < L.src.shape[0] and 0 <= iu < L.src.shape[1]):
                return False
            return L.src[iv, iu, 3] > 12

        def walk(layers):
            for L in layers:
                if not L.visible:
                    continue
                if L.is_group:
                    r = walk(L.children)
                    if r is not None:
                        return r
                elif hit(L):
                    return L
            return None
        return walk(d.layers)

    def _handle_at(self, F, pos):
        """-> ('scale', (u, v)) / ('rotate', None) / ('move', None) / None."""
        for u, v in HANDLES:
            q = self.to_scr(*apply(F, u, v))
            if abs(q.x() - pos.x()) <= 6 and abs(q.y() - pos.y()) <= 6:
                return ("scale", (u, v))
        x, y = self.to_doc(pos)
        u, v = apply(cp.mat_inv(F), x, y)
        if 0 <= u <= 1 and 0 <= v <= 1:
            return ("move", None)
        for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
            q = self.to_scr(*apply(F, u, v))
            if math.hypot(q.x() - pos.x(), q.y() - pos.y()) < 26:
                return ("rotate", None)
        return None

    # ------------------------------------------------------------ chuột
    def _mods(self, e):
        md = e.modifiers()
        return bool(md & Qt.ShiftModifier), bool(md & Qt.AltModifier), bool(md & Qt.ControlModifier)

    def mousePressEvent(self, e):
        self.setFocus()
        d = self.doc()
        if d is None:
            return
        shift, alt, ctrl = self._mods(e)
        pos = e.position()
        x, y = self.to_doc(pos)
        m = self.m
        self.snap_lines = []
        tool = "hand" if (self.space or e.button() == Qt.MiddleButton) else self.tool
        if self.space and ctrl:                # Ctrl + Space: phóng to tạm thời
            tool = "zoom"
        if e.button() == Qt.RightButton:
            if alt and self.tool in PAINT_TOOLS:
                w = self.m.opts.w
                self.drag = {"kind": "bsize", "p": pos, "tool": self.tool, "c": (x, y),
                             "size0": w[self.tool + "_size"].value(), "hard0": w[self.tool + "_hard"].value()}
                self.hover = (x, y)
                return
            self.m.canvas_menu(e.globalPosition().toPoint(), (x, y))
            return
        if tool == "hand":
            self.drag = {"kind": "pan", "p": pos, "o": (self.ox, self.oy)}
            self.setCursor(Qt.ClosedHandCursor)
            return
        if tool == "zoom":
            self.zoom_step(-1 if alt else 1, (pos.x(), pos.y()))
            return
        if m.show_rulers and self.modal is None and (pos.x() < RW or pos.y() < RW):      # kéo từ thước ra: đường dẫn mới
            self.drag = {"kind": "guide", "ax": "v" if pos.x() < RW else "h", "i": None, "v": -1e9}
            return
        if self.modal is not None:
            self.modal.press(x, y, (shift, alt, ctrl), pos)
            self.drag = {"kind": "ctl", "c": self.modal}
            return
        if self.tf is not None:
            F = self.tf.frame()
            h = self._handle_at(F, pos) if F else None
            if h is None:
                return
            if ctrl and h[0] == "scale" and self.tf.L is not None:      # Ctrl + kéo góc: bẻ tự do (Distort / Perspective / Skew)
                m.tf_commit()
                m.start_quad("skew" if 0.5 in h[1] else "perspective" if shift and alt else "distort")
                if self.modal is not None:
                    self.modal.press(x, y, (shift, alt, ctrl), pos)
                    self.drag = {"kind": "ctl", "c": self.modal}
                return
            self.drag = {"kind": "tfx", "sess": self.tf, "h": h, "p0": (x, y), "A0": list(self.tf.A),
                         "F0": cp.mat_mul(self.tf.A, self.tf.F0)}
            return
        temp = ctrl and tool not in NO_CTRL_MOVE       # giữ Ctrl: tạm dùng Move
        if tool == "move" or temp:
            gi = m.guide_at(pos)
            if gi is not None:
                self.drag = {"kind": "guide", "ax": d.guides[gi][0], "i": gi, "v": d.guides[gi][1]}
                return
            L = m.active
            if L is not None and m.opts.get("show_tf") and not L.locked and not temp:
                Ls = m.picked()
                F = frame_of(Ls, d)
                h = self._handle_at(F, pos) if F else None
                if h is not None and h[0] in ("scale", "rotate"):
                    sess = TfSession(m, Ls)
                    self.drag = {"kind": "tf", "sess": sess, "h": h, "p0": (x, y), "A0": [1, 0, 0, 0, 1, 0], "F0": sess.F0}
                    return
            if bool(m.opts.get("auto_select")) != (ctrl and not temp):
                hit = self.hit_layer(x, y)
                if hit is not None and shift and hit.id != m.active_id:        # Shift: thêm / bớt lớp
                    m.toggle_pick(hit.id)
                    return
                if hit is not None and (L is None or hit.id not in {X.id for X in m.picked()}):
                    # đang chọn nhóm chứa lớp được bấm thì giữ nhóm
                    if not (L is not None and L.is_group and any(c.id == hit.id for c, _ in d.walk(L.children))):
                        m.set_active(hit.id)
                        L = m.active
            Ls = [X for X in m.picked() if not X.locked and X.kind not in ("fill", "adjust")]
            if not Ls:
                if L is not None and L.locked:
                    m.status("Lớp đang khoá")
                return
            if alt:
                m.duplicate_layer(select=True, label="Nhân bản (Alt+kéo)")
                Ls = [X for X in m.picked() if X.kind not in ("fill", "adjust")]
            sess = TfSession(m, Ls)
            self.drag = {"kind": "tf", "sess": sess, "h": ("move", None), "p0": (x, y), "A0": [1, 0, 0, 0, 1, 0],
                         "F0": sess.F0}
            return
        c = self.ctl()
        if c is not None:
            c.press(x, y, (shift, alt, ctrl), pos)
            self.drag = {"kind": "ctl", "c": c}
            return
        if tool in ("marquee", "ellipse", "lasso", "shape", "crop"):
            x, y = self._snap_pt(x, y)
        if tool in ("marquee", "ellipse"):
            if m.sel is not None and not (shift or alt) and self._sel_mode(tool, False, False) == 0 \
                    and 0 <= int(y) < d.h and 0 <= int(x) < d.w and m.sel[int(y), int(x)] > 127:      # bấm trong vùng chọn: dời nó
                self.drag = {"kind": "movesel", "p0": (x, y), "d": (0, 0)}
                return
            self.drag = {"kind": tool, "a": (x, y), "b": (x, y), "mods": (shift, alt)}
            return
        if tool == "lasso":
            self.drag = {"kind": "lasso", "pts": [(x, y)], "mods": (shift, alt)}
            return
        if tool == "wand":
            m.magic_wand(x, y, self._sel_mode(tool, shift, alt))
            return
        if tool == "crop":
            if self.crop is not None:
                r = QRectF(self.to_scr(self.crop[0], self.crop[1]),
                           self.to_scr(self.crop[0] + self.crop[2], self.crop[1] + self.crop[3])).normalized()
                for u, v in HANDLES:
                    q = QPointF(r.left() + r.width() * u, r.top() + r.height() * v)
                    if abs(q.x() - pos.x()) <= 7 and abs(q.y() - pos.y()) <= 7:
                        self.drag = {"kind": "crop_h", "h": (u, v), "c0": list(self.crop)}
                        return
                if r.contains(pos):
                    self.drag = {"kind": "crop_move", "p0": (x, y), "c0": list(self.crop)}
                    return
            self.drag = {"kind": "crop_new", "a": (x, y), "b": (x, y)}
            return
        if tool == "eyedropper" or (alt and tool in PICK_ALT):
            c = m.sample_color(x, y)
            if c is not None:
                m.set_color(c, bg=alt and tool == "eyedropper")
            return
        if tool in PAINT_TOOLS:
            if tool in SAMPLE_TOOLS and alt:
                m.clone_src = (x, y)
                m.clone_off = None
                m.status("Đã lấy điểm mẫu — giờ tô lên vùng cần sửa")
                self.update()
                return
            t = "eraser" if self.erase_key else SWAP_ALT.get(tool, tool) if alt else tool
            st = m.stroke_begin(t, x, y, opt=tool)
            if st is not None:
                self.drag = {"kind": "stroke", "st": st, "p0": (x, y), "axis": None}
                if shift and self.last_pt is not None:         # Shift + bấm: nối thẳng từ điểm trước
                    st.to(*self.last_pt)
                st.to(x, y)
                self.last_pt = (x, y)
                self.request(fast=True, dirty=st.take_dirty())
            return
        if tool == "gradient":
            self.drag = {"kind": "gradient", "a": (x, y), "b": (x, y)}
            return
        if tool == "bucket":
            m.bucket(x, y)
            return
        if tool == "text":
            hit = self.hit_layer(x, y)
            if hit is not None and hit.kind == "text":
                m.set_active(hit.id)
                m.props.focus_text()
            else:
                m.create_text(x, y)
            return
        if tool == "shape":
            self.drag = {"kind": "shape", "a": (x, y), "b": (x, y)}
            return

    def _hover_update(self, old):
        """Rê chuột: chỉ vẽ lại chỗ vòng cọ vừa rời đi và chỗ nó vừa tới, cùng hai thanh thước."""
        m, t = self.m, self.tool
        if m.show_rulers:
            self.update(0, 0, self.width(), RW)
            self.update(0, 0, RW, self.height())
        if (t not in PAINT_TOOLS and t != "quicksel") or self.precise or self.tf is not None:
            return
        r = m.opts.get(t + "_size", 30) * self.zoom / 2 + 4
        for h in (old, self.hover):
            if h is None:
                continue
            spots = [(self.to_scr(*h), r)]
            if t in SAMPLE_TOOLS and m.clone_src is not None and m.clone_off is not None:       # dấu + ở điểm lấy mẫu
                spots.append((self.to_scr(h[0] + m.clone_off[0], h[1] + m.clone_off[1]), 9))
            for c, k in spots:
                self.update(QRectF(c.x() - k, c.y() - k, 2 * k, 2 * k).toAlignedRect())

    def _snap_pt(self, x, y):
        """Điểm chuột sau khi bắt dính (đường dẫn, mép ảnh, lưới, mép lớp khác)."""
        dx, dy = self.m.snap_offset([x], [y])
        return x + dx, y + dy

    def _sel_mode(self, tool, shift, alt):
        if shift and alt:
            return 3
        if shift:
            return 1
        if alt:
            return 2
        return self.m.opts.get(tool + "_mode", 0) or 0

    def mouseMoveEvent(self, e):
        pos = e.position()
        x, y = self.to_doc(pos)
        old, self.hover = self.hover, (x, y)
        self.m.show_pos(x, y)
        dr = self.drag
        if dr is None:
            self._update_cursor(pos)
            c = self.ctl()
            if c is not None and self.tf is None:
                c.move(x, y, self._mods(e), pos, False)
            self._hover_update(old)
            return
        shift, alt, ctrl = self._mods(e)
        k = dr["kind"]
        if k == "ctl":
            dr["c"].move(x, y, (shift, alt, ctrl), pos, True)
            return
        if k == "pan":
            self.ox = dr["o"][0] + pos.x() - dr["p"].x()
            self.oy = dr["o"][1] + pos.y() - dr["p"].y()
            self.fit = False
            self._ensure_view(fast=True)
            self.update()
        elif k == "bsize":
            self._brush_drag(dr, pos)
        elif k in ("tf", "tfx"):
            if dr["h"][0] == "scale" and dr["F0"] and dr["F0"][1] == dr["F0"][3] == 0:
                x, y = self._snap_pt(x, y)
            A = self._tf_matrix(dr, x, y, shift, alt)
            if A is not None and dr["h"][0] == "move" and dr["F0"] and not ctrl:
                A = self._snap_move(A, cp.mat_mul(A, dr["F0"]), getattr(dr["sess"], "ids", ()), shift)
            if A is not None:
                sess = dr["sess"]
                sess.set(cp.mat_mul(A, dr["A0"]))
                self.m.tf_feedback(sess)
                self.request(fast=True, dirty=sess.dirty)
        elif k in ("marquee", "ellipse", "shape", "crop_new"):
            a = dr["a"]
            if self.space and "at" in dr:     # giữ Space: dời cả khung đang vẽ
                mx, my = x - dr["at"][0], y - dr["at"][1]
                a = dr["a"] = (a[0] + mx, a[1] + my)
                x, y = dr["b"][0] + mx, dr["b"][1] + my
                dr["at"] = self.hover
            else:
                dr["at"] = (x, y)
                x, y = self._snap_pt(x, y)
                ratio = self._crop_ratio() if k == "crop_new" else self._sel_ratio(k)
                if shift and not ratio:       # vuông / tròn
                    ratio = 1.0
                if ratio:
                    w, h = abs(x - a[0]), abs(y - a[1])
                    w, h = (w, w / ratio) if w / ratio >= h else (h * ratio, h)
                    x, y = a[0] + math.copysign(w, x - a[0]), a[1] + math.copysign(h, y - a[1])
            if alt and k != "crop_new":     # từ tâm
                dr["a2"] = (2 * a[0] - x, 2 * a[1] - y)
            else:
                dr.pop("a2", None)
            dr["b"] = (x, y)
            if k == "crop_new":
                self.crop = self._norm_rect(a, (x, y))
            self.update()
        elif k == "lasso":
            dr["pts"].append((x, y))
            self.update()
        elif k == "movesel":
            dr["d"] = (int(round(x - dr["p0"][0])), int(round(y - dr["p0"][1])))
            self.update()
        elif k == "guide":
            if alt != dr.get("alt", False) and dr["i"] is None:         # Alt: đổi hướng đường dẫn
                dr["ax"], dr["alt"] = "h" if dr["ax"] == "v" else "v", alt
            v = x if dr["ax"] == "v" else y
            dr["v"] = round(v) if not shift else round(v / 10) * 10
            self.update()
        elif k == "crop_move":
            c0 = dr["c0"]
            self.crop = [c0[0] + x - dr["p0"][0], c0[1] + y - dr["p0"][1], c0[2], c0[3]]
            self.update()
        elif k == "crop_h":
            c0 = dr["c0"]
            u, v = dr["h"]
            x, y = self._snap_pt(x, y)
            x0, y0, x1, y1 = c0[0], c0[1], c0[0] + c0[2], c0[1] + c0[3]
            ratio = self._crop_ratio() or (c0[2] / c0[3] if shift and c0[3] else 0)
            if u == 0:
                x0 = x
            elif u == 1:
                x1 = x
            if v == 0:
                y0 = y
            elif v == 1:
                y1 = y
            if ratio:                         # khoá tỉ lệ: cạnh còn lại chạy theo
                w, h = abs(x1 - x0), abs(y1 - y0)
                if u == 0.5:
                    c, w = (x0 + x1) / 2, h * ratio
                    x0, x1 = c - w / 2, c + w / 2
                elif v == 0.5:
                    c, h = (y0 + y1) / 2, w / ratio
                    y0, y1 = c - h / 2, c + h / 2
                elif v == 0:
                    y0 = y1 - w / ratio
                else:
                    y1 = y0 + w / ratio
            self.crop = self._norm_rect((x0, y0), (x1, y1))
            self.update()
        elif k == "stroke":
            if shift:                         # Shift + kéo: nét ngang / dọc
                p0 = dr["p0"]
                if dr["axis"] is None and math.hypot(x - p0[0], y - p0[1]) * self.zoom > 5:
                    dr["axis"] = "x" if abs(x - p0[0]) >= abs(y - p0[1]) else "y"
                x, y = (x, p0[1]) if dr["axis"] == "x" else (p0[0], y) if dr["axis"] == "y" else p0
            st = dr["st"]
            st.to(x, y)
            self.last_pt = (x, y)
            box = st.take_dirty()
            if box is not None:
                self.request(fast=True, dirty=box)
            self._hover_update(old)
        elif k == "gradient":
            if shift:
                a = dr["a"]
                ang = math.atan2(y - a[1], x - a[0])
                ang = round(ang / (math.pi / 4)) * (math.pi / 4)
                ln = math.hypot(x - a[0], y - a[1])
                x, y = a[0] + ln * math.cos(ang), a[1] + ln * math.sin(ang)
            dr["b"] = (x, y)
            self.update()

    def _before(self, d):
        """Quick Compare: riêng lớp ảnh chính, bỏ mask / hiệu ứng / chỉnh màu của lớp. Bình thường: None (dựng mọi lớp)."""
        P = d.photo_layer() if self.compare else None
        if P is None:
            return None
        c = cp.Layer(P.name, "photo", M=list(P.M))
        c.box = P.box
        return [c]

    def _crop_ratio(self):
        return self.m.opts.ratio("crop_ratio")

    def _sel_ratio(self, k):
        return self.m.opts.ratio(k + "_ratio") if k in ("marquee", "ellipse") else 0

    def _snap_move(self, A, F, skip, shift):
        """Bắt dính khung đang dời: mép và tâm vào đường dẫn, mép ảnh, lớp khác."""
        P = [apply(F, u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        x0, x1, y0, y1 = min(q[0] for q in P), max(q[0] for q in P), min(q[1] for q in P), max(q[1] for q in P)
        dx, dy = self.m.snap_offset([x0, (x0 + x1) / 2, x1], [y0, (y0 + y1) / 2, y1], skip)
        if shift:                              # đang khoá một trục thì không dính trục kia
            dx, dy = (dx, 0) if abs(A[2]) > abs(A[5]) else (0, dy)
        return [A[0], A[1], A[2] + dx, A[3], A[4], A[5] + dy]

    @staticmethod
    def _norm_rect(a, b):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        return [x0, y0, x1 - x0, y1 - y0]

    def _tf_matrix(self, dr, x, y, shift, alt):
        """Affine doc->doc của lần kéo hiện tại (so với lúc bắt đầu kéo)."""
        kind, h = dr["h"]
        x0, y0 = dr["p0"]
        F0 = dr["F0"]
        if kind == "move":
            dx, dy = x - x0, y - y0
            if shift:
                if abs(dx) > abs(dy):
                    dy = 0
                else:
                    dx = 0
            return [1, 0, dx, 0, 1, dy]
        if F0 is None:
            return None
        if kind == "rotate":
            cx, cy = apply(F0, 0.5, 0.5)
            a = math.degrees(math.atan2(y - cy, x - cx) - math.atan2(y0 - cy, x0 - cx))
            if shift:
                a = round(a / 15) * 15
            return cp.mat_scale_about(1, 1, cx, cy, a)
        # co giãn trong hệ toạ độ của khung
        Fi = cp.mat_inv(F0)
        u, v = apply(Fi, x, y)
        hu, hv = h
        au, av = (0.5, 0.5) if alt else (1 - hu, 1 - hv)
        corner = hu != 0.5 and hv != 0.5
        sx = (u - au) / (hu - au) if hu != au else 1.0
        sy = (v - av) / (hv - av) if hv != av else 1.0
        if corner and not shift:
            vx, vy = hu - au, hv - av
            s = ((u - au) * vx + (v - av) * vy) / (vx * vx + vy * vy)
            sx = sy = s
        if hu == 0.5:
            sx = 1.0
        if hv == 0.5:
            sy = 1.0
        if abs(sx) < 1e-3:
            sx = 1e-3
        if abs(sy) < 1e-3:
            sy = 1e-3
        S = [sx, 0, au - sx * au, 0, sy, av - sy * av]
        return cp.mat_mul(F0, cp.mat_mul(S, Fi))

    def mouseReleaseEvent(self, e):
        dr = self.drag
        self.drag = None
        self.snap_lines = []
        if dr is None:
            return
        m = self.m
        k = dr["kind"]
        if k == "ctl":
            x, y = self.to_doc(e.position())
            dr["c"].release(x, y, self._mods(e))
            self.update()
        elif k == "guide":
            self._drop_guide(dr, e.position())
        elif k == "movesel":
            if dr["d"] == (0, 0):
                m.deselect()
            else:
                m.shift_selection(*dr["d"])
        elif k == "pan":
            self._update_cursor(e.position())
            if self.qimg_view is not None and self.qimg_fast:
                self.request()
        elif k == "bsize":
            self.update()
        elif k == "tf":
            sess = dr["sess"]
            if sess.changed():
                kind = dr["h"][0]
                m.commit({"move": "Di chuyển", "scale": "Co giãn", "rotate": "Xoay"}[kind])
            self.request()
        elif k == "tfx":
            self.request()
        elif k in ("marquee", "ellipse"):
            a, b = dr.get("a2", dr["a"]), dr["b"]
            r = self._norm_rect(a, b)
            if r[2] < 1 or r[3] < 1:
                if self._sel_mode(k, *dr["mods"]) == 0:
                    m.deselect()
            else:
                m.select_shape(k, r, self._sel_mode(k, *dr["mods"]))
        elif k == "lasso":
            if len(dr["pts"]) > 2:
                m.select_polygon(dr["pts"], self._sel_mode("lasso", *dr["mods"]))
        elif k == "crop_new":
            if self.crop and (self.crop[2] < 2 or self.crop[3] < 2):
                self.crop = None
            self.update()
        elif k == "stroke":
            m.stroke_end(dr["st"])
        elif k == "gradient":
            a, b = dr["a"], dr["b"]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1:
                m.apply_gradient(a, b)
            self.update()
        elif k == "shape":
            a, b = dr.get("a2", dr["a"]), dr["b"]
            if m.opts.get("shape_type") == "line":
                if math.hypot(b[0] - a[0], b[1] - a[1]) > 2:
                    m.create_shape(None, line=(a, b))
            else:
                r = self._norm_rect(a, b)
                if r[2] > 2 and r[3] > 2:
                    m.create_shape(r)
            self.update()

    def _drop_guide(self, dr, pos):
        d, m = self.doc(), self.m
        out = (pos.x() if dr["ax"] == "v" else pos.y()) < RW if m.show_rulers else False
        out = out or not (-0.5 <= dr["v"] <= (d.w if dr["ax"] == "v" else d.h) + 0.5)
        if dr["i"] is None:
            if not out:
                m.add_guide(dr["ax"], dr["v"])
        elif out:                              # kéo ra ngoài = bỏ đường dẫn
            d.guides.pop(dr["i"])
            m.commit("Bỏ đường dẫn", render=False)
        elif d.guides[dr["i"]][1] != dr["v"]:
            d.guides[dr["i"]] = (dr["ax"], float(dr["v"]))
            m.commit("Dời đường dẫn", render=False)
        self.update()

    def mouseDoubleClickEvent(self, e):
        if e.button() != Qt.LeftButton or self.doc() is None:
            return
        c = self.ctl()
        if self.tf is not None:
            self.m.tf_commit()
        elif self.modal is None and self.tool == "move" and self.m.active is not None and self.m.active.kind == "text":
            self.m.props.focus_text()
        elif self.tool == "crop" and self.crop:
            self.m.commit_crop()
        elif c is not None and not self.space and c.double():
            pass
        else:
            self.mousePressEvent(e)            # bấm nhanh hai lần vẫn là hai lần bấm

    def wheelEvent(self, e):
        """Như Photoshop: lăn = cuộn dọc, Shift+lăn = cuộn ngang, Ctrl / Alt + lăn = zoom tại con trỏ."""
        d = self.doc()
        if d is None:
            return
        md = e.modifiers()
        dx, dy = e.angleDelta().x(), e.angleDelta().y()
        if md & (Qt.ControlModifier | Qt.AltModifier):
            v = dy or dx           # Alt+lăn trên vài hệ thống đổi sang trục ngang
            if not v:
                return
            f = 1.0 + min(0.5, abs(v) / 600.0)
            p = e.position()
            self.set_zoom(self.zoom * (f if v > 0 else 1 / f), (p.x(), p.y()))
            return
        if md & Qt.ShiftModifier:
            dx, dy = dx or dy, 0
        ox, oy = self._clamp_pan(self.ox + dx / 2, d.w * self.zoom, self.width(), self.ox), \
            self._clamp_pan(self.oy + dy / 2, d.h * self.zoom, self.height(), self.oy)
        if (ox, oy) != (self.ox, self.oy):
            self.ox, self.oy, self.fit = ox, oy, False
            self._ensure_view()
            self.update()

    @staticmethod
    def _clamp_pan(o, size, view, old):
        """Cuộn trên một trục: ảnh nằm gọn trong khung thì không cuộn; lớn hơn thì cuộn tới khi mép ảnh
        cách mép khung 1/4 màn hình."""
        if size <= view:
            return old
        pad = view * 0.25
        return min(max(o, view - size - pad), pad)

    # ------------------------------------------------------------ Alt + kéo chuột phải: cỡ / độ cứng cọ
    def _brush_drag(self, dr, pos):
        """Như Photoshop (Windows): kéo ngang = đổi cỡ, kéo dọc = đổi độ cứng (xuống = cứng hơn)."""
        w = self.m.opts.w
        t = dr["tool"]
        dx, dy = pos.x() - dr["p"].x(), pos.y() - dr["p"].y()
        if abs(dx) >= abs(dy) * 0.5:
            w[t + "_size"].setValue(int(round(max(1, dr["size0"] + dx * 2 / max(self.zoom, 1e-3)))))
        if abs(dy) > abs(dx) * 0.5:
            w[t + "_hard"].setValue(int(round(min(100, max(0, dr["hard0"] + dy * 0.5)))))
        self.update()

    def _update_cursor(self, pos):
        t = "hand" if self.space else self.tool
        c = self.ctl()
        cur = c.cursor if c is not None else \
            (Qt.CrossCursor if self.precise else Qt.BlankCursor) if t in PAINT_TOOLS else {"hand": Qt.OpenHandCursor, "zoom": Qt.CrossCursor, "marquee": Qt.CrossCursor, "ellipse": Qt.CrossCursor,
               "lasso": Qt.CrossCursor, "wand": Qt.PointingHandCursor, "crop": Qt.CrossCursor, "eyedropper": Qt.CrossCursor,
               "gradient": Qt.CrossCursor,
               "bucket": Qt.PointingHandCursor, "text": Qt.IBeamCursor, "shape": Qt.CrossCursor}.get(t, Qt.ArrowCursor)
        F = None
        if self.tf is not None:
            F = self.tf.frame()
        elif t == "move" and self.m.active is not None and self.m.opts.get("show_tf") and self.doc() is not None:
            F = frame_of(self.m.picked(), self.doc())
            gi = self.m.guide_at(pos)
            if gi is not None:
                self.setCursor(Qt.SplitHCursor if self.doc().guides[gi][0] == "v" else Qt.SplitVCursor)
                return
        if F and (t == "move" or self.tf is not None):
            h = self._handle_at(F, pos)
            if h:
                if h[0] == "scale":
                    u, v = h[1]
                    cur = Qt.SizeHorCursor if v == 0.5 else Qt.SizeVerCursor if u == 0.5 else \
                        (Qt.SizeFDiagCursor if u == v else Qt.SizeBDiagCursor)
                elif h[0] == "rotate":
                    cur = Qt.CrossCursor
                else:
                    cur = Qt.SizeAllCursor
        if not isinstance(cur, Qt.CursorShape) or self.cursor().shape() != cur:
            self.setCursor(QCursor(cur))

    def leaveEvent(self, _e):
        self.hover = None
        self.update()

    # ------------------------------------------------------------ phím
    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space and not e.isAutoRepeat():
            self.space = True
            self.setCursor(Qt.OpenHandCursor)
            return
        m, c = self.m, self.ctl()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            if self.tf is not None:
                m.tf_commit()
            elif self.crop is not None:
                m.commit_crop()
            elif self.tool == "pen" and self.modal is None and e.modifiers() & Qt.ControlModifier:
                m.path_action("select")
            elif c is not None:
                c.commit()
            return
        if k == Qt.Key_Escape:
            self.snap_lines = []
            if self.tf is not None:
                m.tf_cancel()
            elif self.drag is not None:
                dr, self.drag = self.drag, None
                if dr["kind"] == "stroke":
                    m.stroke_cancel(dr["st"])
                elif dr["kind"] == "tf":
                    dr["sess"].cancel()
                elif dr["kind"] == "ctl":
                    dr["c"].cancel()
                self.request()
            elif self.crop is not None:
                self.crop = None
                self.update()
            elif c is not None and c.cancel():
                pass
            elif m.screen_mode:
                m.screen_mode = 2
                m.cycle_screen()
            return
        if k == Qt.Key_QuoteLeft:
            self.erase_key = True
            return
        if k == Qt.Key_CapsLock:
            self.precise = not self.precise
            self._update_cursor(self.mapFromGlobal(QCursor.pos()).toPointF())
            self.update()
            return
        if self.crop is not None and k in (Qt.Key_X, Qt.Key_O, Qt.Key_H):
            if k == Qt.Key_X:                  # đổi khung dọc / ngang quanh tâm
                x, y, w, h = self.crop
                self.crop = [x + (w - h) / 2, y + (h - w) / 2, h, w]
                m.opts.swap_ratio()
            elif k == Qt.Key_O:
                self.crop_grid += 1
            self.update()
            return
        step = 10 if e.modifiers() & Qt.ShiftModifier else 1
        arrows = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0), Qt.Key_Up: (0, -step), Qt.Key_Down: (0, step)}
        if k in arrows:
            ctrl, alt = e.modifiers() & Qt.ControlModifier, e.modifiers() & Qt.AltModifier
            if self.tool == "move" or self.tf is not None or ctrl:
                if alt and self.tf is None:    # Alt + mũi tên: nhân bản rồi nhích
                    m.duplicate_layer(select=True, label="Nhân bản")
                m.nudge(*arrows[k])
            elif m.sel is not None and self.tool in SEL_TOOLS:
                m.shift_selection(*arrows[k])
            return
        if k in (Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End) and self.doc() is not None:
            self._page(k, e.modifiers())
            return
        md = e.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier | Qt.AltModifier)
        if k in (Qt.Key_BraceLeft, Qt.Key_BraceRight) or (
                md == Qt.ShiftModifier and k in (Qt.Key_BracketLeft, Qt.Key_BracketRight)):
            self.m.brush_hard(-1 if k in (Qt.Key_BraceLeft, Qt.Key_BracketLeft) else 1)
            self.update()
            return
        if k == Qt.Key_BracketLeft or k == Qt.Key_BracketRight:
            self.m.brush_size(-1 if k == Qt.Key_BracketLeft else 1)
            self.update()
            return
        if Qt.Key_0 <= k <= Qt.Key_9 and not md and not e.isAutoRepeat():
            self.m.quick_opacity(self._digits(k - Qt.Key_0))
            return
        super().keyPressEvent(e)

    def _digits(self, n):
        """Một số: hàng chục (5 = 50%, 0 = 100%); gõ nhanh hai số: đúng giá trị (4 rồi 5 = 45%)."""
        t, last = time.monotonic(), getattr(self, "_digit", None)
        self._digit = None if last and t - last[0] < 0.6 else (t, n)
        if last and t - last[0] < 0.6:
            return last[1] * 10 + n or 100
        return n * 10 or 100

    def _page(self, k, md):
        d = self.doc()
        if k in (Qt.Key_Home, Qt.Key_End):
            home = k == Qt.Key_Home
            self.ox = self._clamp_pan(1e9 if home else -1e9, d.w * self.zoom, self.width(), self.ox)
            self.oy = self._clamp_pan(1e9 if home else -1e9, d.h * self.zoom, self.height(), self.oy)
        else:
            n = (10 if md & Qt.ShiftModifier else self.height() * 0.9) * (1 if k == Qt.Key_PageUp else -1)
            if md & Qt.ControlModifier:
                self.ox = self._clamp_pan(self.ox + n, d.w * self.zoom, self.width(), self.ox)
            else:
                self.oy = self._clamp_pan(self.oy + n, d.h * self.zoom, self.height(), self.oy)
        self.fit = False
        self._ensure_view()
        self.update()

    def event(self, e):
        """Đang crop: X / O / H là phím của khung crop, không phải phím đổi công cụ."""
        if e.type() == QEvent.ShortcutOverride and self.crop is not None and not e.modifiers() \
                and e.key() in (Qt.Key_X, Qt.Key_O, Qt.Key_H):
            e.accept()
            return True
        return super().event(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.space = False
            self._update_cursor(self.mapFromGlobal(QCursor.pos()).toPointF())
            return
        if e.key() == Qt.Key_QuoteLeft and not e.isAutoRepeat():
            self.erase_key = False
            return
        super().keyReleaseEvent(e)
