"""Các công cụ của tab Edit có thao tác chuột riêng (canvas chuyển sự kiện cho lớp Tool tương ứng).

Chọn: hàng / cột 1 px, lasso đa giác, lasso từ tính, chọn vật thể, quick selection. Sửa ảnh: patch, content-aware move, mắt đỏ,
tẩy nền theo màu. Khác: bút pen, thước đo, crop phối cảnh, Distort / Perspective (dạng "modal": giữ chuột tới khi Enter / Esc).
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF, QTransform

from autoedit.design import compose as cp
from autoedit.design import inpaint
from autoedit.ui.edit.paint import Sampler, apply, unpremul


def _pen(color, w=1.0, dash=None):
    p = QPen(QColor(color), w)
    p.setCosmetic(True)
    if dash:
        p.setDashPattern(dash)
    return p


def sel_mode(m, tool, shift, alt):
    if shift or alt:
        return 3 if shift and alt else 1 if shift else 2
    return m.opts.get(tool + "_mode", 0) or 0


class Tool:
    cursor = Qt.CrossCursor

    def __init__(self, m):
        self.m, self.cv = m, m.canvas

    def press(self, x, y, mods, pos):
        pass

    def move(self, x, y, mods, pos, down):
        pass

    def release(self, x, y, mods):
        pass

    def double(self):
        return False

    def commit(self):
        """Enter. Trả về True nếu đã xử lý."""
        return False

    def cancel(self):
        """Esc."""
        return False

    def back(self):
        """Backspace / Delete."""
        return False

    def leave(self):
        """Đổi sang công cụ khác."""
        self.cancel()

    def draw(self, p):
        pass

    def _poly(self, p, pts, closed=False):
        q = QPolygonF([self.cv.to_scr(*t) for t in pts])
        for pen in (_pen("#000000", 1), _pen("#ffffff", 1, [4, 4])):
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            (p.drawPolygon if closed else p.drawPolyline)(q)


# ====================================================================== công cụ chọn
class RowCol(Tool):
    def __init__(self, m, axis):
        super().__init__(m)
        self.axis = axis

    def press(self, x, y, mods, pos):
        d = self.m.doc
        self.a = (x, y)
        s = np.zeros((d.h, d.w), np.uint8)
        if self.axis == "row":
            s[min(d.h - 1, max(0, int(y)))] = 255
        else:
            s[:, min(d.w - 1, max(0, int(x)))] = 255
        self.m.set_selection(s, sel_mode(self.m, "marquee", mods[0], mods[1]))


class PolyLasso(Tool):
    """Bấm từng điểm; bấm đúp / Enter / bấm lại điểm đầu để khép; Backspace bỏ điểm cuối."""

    def __init__(self, m):
        super().__init__(m)
        self.pts, self.cur, self.md = [], None, (False, False)

    def press(self, x, y, mods, pos):
        if not self.pts:
            self.md = mods[:2]
        elif len(self.pts) > 2 and self._near(self.pts[0], pos):
            self.commit()
            return
        self.pts.append(self._snap45(x, y, mods[0]))
        self.cv.update()

    def _near(self, q, pos):
        s = self.cv.to_scr(*q)
        return math.hypot(s.x() - pos.x(), s.y() - pos.y()) < 8

    def _snap45(self, x, y, shift):
        if not shift or not self.pts:
            return x, y
        a = self.pts[-1]
        t = round(math.atan2(y - a[1], x - a[0]) / (math.pi / 4)) * (math.pi / 4)
        r = math.hypot(x - a[0], y - a[1])
        return a[0] + r * math.cos(t), a[1] + r * math.sin(t)

    def move(self, x, y, mods, pos, down):
        if self.pts:
            self.cur = self._snap45(x, y, mods[0])
            self.cv.update()

    def _path(self):
        return self.pts

    def commit(self):
        pts = self._path()
        md = self.md
        self.cancel()
        if len(pts) > 2:
            self.m.select_polygon(pts, sel_mode(self.m, "lasso", *md))
            return True
        return False

    double = commit

    def cancel(self):
        had = bool(self.pts)
        self.pts, self.cur = [], None
        self.cv.update()
        return had

    def back(self):
        if self.pts:
            self.pts.pop()
            self.cv.update()
            return True
        return False

    def draw(self, p):
        if self.pts:
            self._poly(p, self.pts + ([self.cur] if self.cur else []))
            p.setBrush(QColor("white"))
            p.setPen(_pen("#1e90ff"))
            q = self.cv.to_scr(*self.pts[0])
            p.drawRect(QRectF(q.x() - 3, q.y() - 3, 6, 6))


class MagneticLasso(PolyLasso):
    """Đường tự bám vào mép vật: bấm để bắt đầu, rê chuột dọc mép, bấm thêm điểm neo khi cần."""
    SIDE = 1000

    def __init__(self, m):
        super().__init__(m)
        self.seg, self.done, self.key = [], [], None

    def _prep(self):
        img, s, key = self.m.view_rgb(self.SIDE)
        if key != self.key:
            t = cv2.segmentation.IntelligentScissorsMB()
            t.setEdgeFeatureCannyParameters(16, 60)
            t.setGradientMagnitudeMaxLimit(160)
            t.applyImage(cv2.GaussianBlur(img, (0, 0), 1.0))
            self.tool, self.key, self.shape = t, key, img.shape[:2]
        self.s = s

    def _px(self, x, y):
        h, w = self.shape
        return min(w - 1, max(0, int(x * self.s))), min(h - 1, max(0, int(y * self.s)))

    def press(self, x, y, mods, pos):
        self._prep()
        if not self.pts:
            self.md, self.done, self.seg = mods[:2], [], []
        elif len(self.done) + len(self.seg) > 8 and self._near(self.pts[0], pos):
            self.commit()
            return
        self.done += self.seg or [(x, y)]
        self.seg = []
        self.pts.append(self.done[-1])
        self.tool.buildMap(self._px(*self.done[-1]))
        self.cv.update()

    def move(self, x, y, mods, pos, down):
        if not self.pts:
            return
        c = self.tool.getContour(self._px(x, y))
        if c is None or len(c) < 2:
            return
        q = [((a + 0.5) / self.s, (b + 0.5) / self.s) for a, b in c.reshape(-1, 2).tolist()]
        if len(q) > 140:                    # đoạn dài: tự ghim phần đầu
            self.done += q[:90]
            self.pts.append(q[89])
            self.tool.buildMap(self._px(*q[89]))
            q = q[90:]
        self.seg = q
        self.cv.update()

    def _path(self):
        return self.done + self.seg

    def cancel(self):
        self.done, self.seg = [], []
        return super().cancel()

    def back(self):
        if len(self.pts) < 2:
            return self.cancel()
        self.pts.pop()
        q = self.pts[-1]
        i = max(i for i, t in enumerate(self.done) if t == q)
        self.done, self.seg = self.done[:i + 1], []
        self.tool.buildMap(self._px(*q))
        self.cv.update()
        return True

    def draw(self, p):
        if self.pts:
            self._poly(p, self.done + self.seg)
            p.setBrush(QColor("white"))
            p.setPen(_pen("#1e90ff"))
            for t in self.pts:
                q = self.cv.to_scr(*t)
                p.drawRect(QRectF(q.x() - 2.5, q.y() - 2.5, 5, 5))


def grab_cut(img, seed, box, iters=4):
    """img uint8 RGB, seed: cờ GrabCut (h, w), box: vùng tính. -> mask uint8 0/255 cỡ img."""
    x0, y0, x1, y1 = box
    out = np.zeros(img.shape[:2], np.uint8)
    sub = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2BGR)
    g = seed[y0:y1, x0:x1].copy()
    fg = np.isin(g, (cv2.GC_FGD, cv2.GC_PR_FGD))
    if fg.all() or not fg.any():
        out[y0:y1, x0:x1] = fg * 255
        return out
    cv2.setRNGSeed(3)
    cv2.grabCut(sub, g, None, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_MASK)
    m = np.isin(g, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)      # bỏ các đốm vụn
    if n > 2:
        keep = st[1:, cv2.CC_STAT_AREA] > 0.02 * st[1:, cv2.CC_STAT_AREA].max()
        m = np.append(False, keep)[lab].astype(np.uint8)
    out[y0:y1, x0:x1] = m * 255
    return out


class ObjectSelect(Tool):
    """Kéo khung quanh vật: tự tìm vật bên trong khung."""

    def __init__(self, m):
        super().__init__(m)
        self.a = self.b = None

    def press(self, x, y, mods, pos):
        self.a = self.b = (x, y)
        self.md = mods[:2]

    def move(self, x, y, mods, pos, down):
        if down and self.a:
            self.b = (x, y)
            self.cv.update()

    def release(self, x, y, mods):
        a, b = self.a, self.b
        self.a = self.b = None
        self.cv.update()
        if a and abs(a[0] - b[0]) > 4 and abs(a[1] - b[1]) > 4:
            self.m.select_object((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])),
                                 sel_mode(self.m, "object", *self.md))

    def cancel(self):
        had, self.a, self.b = self.a is not None, None, None
        return had

    def draw(self, p):
        if self.a:
            r = QRectF(self.cv.to_scr(*self.a), self.cv.to_scr(*self.b)).normalized()
            p.setPen(_pen("white", 1, [4, 4]))
            p.setBrush(QColor(30, 144, 255, 30))
            p.drawRect(r)


class QuickSelect(Tool):
    """Quét lên vật: vùng chọn lan tới mép (Alt = bớt)."""
    cursor = Qt.BlankCursor

    def __init__(self, m):
        super().__init__(m)
        self.pts = []

    def press(self, x, y, mods, pos):
        self.pts, self.alt = [(x, y)], mods[1]
        self.new = not mods[0] and not mods[1] and (self.m.opts.get("quicksel_mode", 1) == 0)
        self.cv.update()

    def move(self, x, y, mods, pos, down):
        if down and self.pts:
            self.pts.append((x, y))
        self.cv.update()

    def release(self, x, y, mods):
        pts, self.pts = self.pts, []
        if pts:
            mode = 2 if self.alt or self.m.opts.get("quicksel_mode", 1) == 2 else 0 if self.new else 1
            self.m.quick_select(pts, self.m.opts.get("quicksel_size", 40), mode)
        self.cv.update()

    def draw(self, p):
        r = self.m.opts.get("quicksel_size", 40) * self.cv.zoom / 2
        if self.pts:
            pen = _pen(QColor(255, 60, 60, 110) if self.alt else QColor(60, 160, 255, 110), max(1.0, r * 2))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            q = [self.cv.to_scr(*t) for t in self.pts]
            p.drawPolyline(QPolygonF(q if len(q) > 1 else q * 2))


# ====================================================================== sửa ảnh
class PatchTool(Tool):
    """Khoanh vùng lỗi rồi kéo sang chỗ đẹp (Patch); hoặc kéo vật sang chỗ khác, chỗ cũ tự lấp (Content-Aware Move)."""

    def __init__(self, m, move=False):
        super().__init__(m)
        self.is_move, self.pts, self.p0, self.d = move, [], None, (0, 0)

    def press(self, x, y, mods, pos):
        s, ix, iy = self.m.sel, int(x), int(y)
        if s is not None and not (mods[0] or mods[1]) and 0 <= iy < s.shape[0] and 0 <= ix < s.shape[1] and s[iy, ix] > 127:
            self.p0, self.d = (x, y), (0, 0)
            return
        self.pts, self.md = [(x, y)], mods[:2]

    def move(self, x, y, mods, pos, down):
        if not down:
            return
        if self.p0:
            self.d = (x - self.p0[0], y - self.p0[1])
        elif self.pts:
            self.pts.append((x, y))
        self.cv.update()

    def release(self, x, y, mods):
        pts, p0, d = self.pts, self.p0, self.d
        self.pts, self.p0, self.d = [], None, (0, 0)
        if p0:
            if abs(d[0]) + abs(d[1]) >= 2:
                key = "camove_mode" if self.is_move else "patch_mode"
                self.m.patch_selection(int(round(d[0])), int(round(d[1])), self.is_move, int(self.m.opts.get(key, 0) or 0))
        elif len(pts) > 2:
            self.m.select_polygon(pts, sel_mode(self.m, "lasso", *self.md) if any(self.md) else 0)
        self.cv.update()

    def cancel(self):
        had = bool(self.pts or self.p0)
        self.pts, self.p0, self.d = [], None, (0, 0)
        self.cv.update()
        return had

    def draw(self, p):
        if self.pts:
            self._poly(p, self.pts)
        if self.p0 and self.cv.qimg is not None:
            sp, z = self.cv.sel_path(), self.cv.zoom
            if sp is None:
                return
            src_mode = not self.is_move and int(self.m.opts.get("patch_mode", 0) or 0) == 0
            show, content = ((0, 0), self.d) if src_mode else (self.d, (0, 0))      # vẽ hình ở đâu / lấy hình từ đâu
            p.save()
            T = QTransform().translate(self.cv.ox + show[0] * z, self.cv.oy + show[1] * z).scale(z, z)
            p.setClipPath(T.map(sp))
            k = (show[0] - content[0]) * z, (show[1] - content[1]) * z
            self.cv.draw_image(p, *k)
            p.restore()
            p.setPen(_pen("white", 1, [4, 4]))
            p.setBrush(Qt.NoBrush)
            p.drawPath(QTransform().translate(self.cv.ox + self.d[0] * z, self.cv.oy + self.d[1] * z).scale(z, z).map(sp))


class RedEye(Tool):
    """Bấm vào mắt đỏ (hoặc kéo khung quanh mắt)."""

    def __init__(self, m):
        super().__init__(m)
        self.a = None

    def press(self, x, y, mods, pos):
        self.a = self.b = (x, y)

    def move(self, x, y, mods, pos, down):
        if down and self.a:
            self.b = (x, y)
            self.cv.update()

    def release(self, x, y, mods):
        if self.a is None:
            return
        a, b = self.a, self.b
        self.a = None
        if abs(a[0] - b[0]) < 5 and abs(a[1] - b[1]) < 5:
            r = max(12, max(self.m.doc.w, self.m.doc.h) * 0.018)
            box = (a[0] - r, a[1] - r, a[0] + r, a[1] + r)
        else:
            box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        self.m.fix_red_eye(box)

    def draw(self, p):
        if self.a:
            p.setPen(_pen("white", 1, [4, 4]))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(self.cv.to_scr(*self.a), self.cv.to_scr(*self.b)).normalized())


class MagicEraser(Tool):
    cursor = Qt.PointingHandCursor

    def press(self, x, y, mods, pos):
        self.m.magic_erase(x, y)


# ====================================================================== pen
def bezier(a, b, n=24):
    """Đoạn cong giữa hai điểm neo [x, y, vào x, vào y, ra x, ra y]."""
    t = np.linspace(0, 1, n + 1)[1:, None]
    P = [np.array(q, np.float64) for q in (a[:2], a[4:6], b[2:4], b[:2])]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t * t * P[2] + t ** 3 * P[3]


class PenTool(Tool):
    """Bấm = điểm góc, bấm rồi kéo = điểm cong. Bấm điểm đầu để khép. Ctrl+kéo = dời điểm / tay nắm, Alt+bấm điểm = góc <-> cong.
    Ctrl+Enter = tạo vùng chọn."""

    def __init__(self, m):
        super().__init__(m)
        self.subs, self.g, self.cur = [], None, None

    def _hit(self, pos):
        for si, s in enumerate(self.subs):
            for i, q in enumerate(s["p"]):
                for k in (0, 2, 4):
                    t = self.cv.to_scr(q[k], q[k + 1])
                    if math.hypot(t.x() - pos.x(), t.y() - pos.y()) < 7 and (k == 0 or (q[k], q[k + 1]) != (q[0], q[1])):
                        return si, i, k
        return None

    def press(self, x, y, mods, pos):
        shift, alt, ctrl = mods
        hit = self._hit(pos)
        op = self.subs[-1] if self.subs and not self.subs[-1]["c"] else None
        if hit and not ctrl and not alt and op is not None and hit == (len(self.subs) - 1, 0, 0) and len(op["p"]) > 1:
            op["c"] = True
            self.g = (len(self.subs) - 1, 0, "in")
        elif hit and alt and hit[2] == 0:
            q = self.subs[hit[0]]["p"][hit[1]]
            flat = q[2:4] == q[:2] and q[4:6] == q[:2]
            q[2:6] = [q[0] - 40 / self.cv.zoom, q[1], q[0] + 40 / self.cv.zoom, q[1]] if flat else q[:2] * 2
            self.g = None
        elif hit and (ctrl or op is None or alt):
            self.g = (*hit, "alone" if alt else "drag")
        elif not ctrl:
            if op is None:
                op = {"p": [], "c": False}
                self.subs.append(op)
            op["p"].append([x, y] * 3)
            self.g = (len(self.subs) - 1, len(op["p"]) - 1, "new")
        self.cv.update()

    def move(self, x, y, mods, pos, down):
        self.cur = (x, y)
        if down and self.g:
            q = self.subs[self.g[0]]["p"][self.g[1]]
            how = self.g[-1]
            if how == "new":
                q[4:6], q[2:4] = [x, y], [2 * q[0] - x, 2 * q[1] - y]
            elif how == "in":
                q[2:4] = [2 * q[0] - x, 2 * q[1] - y]
            else:
                k = self.g[2]
                if k == 0:
                    dx, dy = x - q[0], y - q[1]
                    q[:] = [v + (dx, dy)[i % 2] for i, v in enumerate(q)]
                else:
                    q[k:k + 2] = [x, y]
                    o = 6 - k
                    if how == "drag" and q[o:o + 2] != q[:2]:       # tay nắm đối diện giữ thẳng hàng
                        r = math.hypot(q[o] - q[0], q[o + 1] - q[1])
                        d = max(1e-6, math.hypot(x - q[0], y - q[1]))
                        q[o:o + 2] = [q[0] - (x - q[0]) * r / d, q[1] - (y - q[1]) * r / d]
        self.cv.update()

    def release(self, x, y, mods):
        self.g = None

    def flat(self):
        """Các đường gấp khúc [(điểm (n, 2), khép kín)]."""
        out = []
        for s in self.subs:
            P = s["p"]
            if len(P) < 2:
                continue
            seg = [np.array([P[0][:2]], np.float64)] + [bezier(a, b) for a, b in zip(P, P[1:])]
            if s["c"]:
                seg.append(bezier(P[-1], P[0]))
            out.append((np.concatenate(seg), s["c"]))
        return out

    def commit(self):
        if self.subs and not self.subs[-1]["c"]:
            if len(self.subs[-1]["p"]) < 2:
                self.subs.pop()
            else:
                self.subs[-1]["c"] = "open"          # kết thúc đường hở
            self.cv.update()
            return True
        return False

    def cancel(self):
        if not self.subs:
            return False
        self.subs, self.g = [], None
        self.cv.update()
        return True

    def back(self):
        if not self.subs:
            return False
        s = self.subs[-1]
        if s["c"]:
            s["c"] = False
        s["p"].pop()
        if not s["p"]:
            self.subs.pop()
        self.cv.update()
        return True

    def leave(self):
        self.g = None

    def draw(self, p):
        for i, s in enumerate(self.subs):
            P = s["p"]
            path = QPainterPath(self.cv.to_scr(*P[0][:2]))
            pairs = list(zip(P, P[1:])) + ([(P[-1], P[0])] if s["c"] is True else [])
            for a, b in pairs:
                path.cubicTo(self.cv.to_scr(*a[4:6]), self.cv.to_scr(*b[2:4]), self.cv.to_scr(*b[:2]))
            p.setBrush(Qt.NoBrush)
            for pen in (_pen("#000000", 2.4), _pen("#3ea6ff", 1.2)):
                p.setPen(pen)
                p.drawPath(path)
            if not s["c"] and self.cur and i == len(self.subs) - 1 and not self.g:
                p.setPen(_pen("#3ea6ff", 1, [3, 3]))
                p.drawLine(self.cv.to_scr(*P[-1][:2]), self.cv.to_scr(*self.cur))
            for q in P:
                c = self.cv.to_scr(*q[:2])
                p.setPen(_pen("#3ea6ff"))
                for k in (2, 4):
                    if q[k:k + 2] != q[:2]:
                        t = self.cv.to_scr(*q[k:k + 2])
                        p.drawLine(c, t)
                        p.setBrush(QColor("#3ea6ff"))
                        p.drawEllipse(t, 2.6, 2.6)
                p.setBrush(QColor("white"))
                p.drawRect(QRectF(c.x() - 3, c.y() - 3, 6, 6))


# ====================================================================== thước đo
class RulerTool(Tool):
    """Kéo một đường để đo độ dài, góc; bấm Làm thẳng để xoay ảnh theo đường đó."""

    def __init__(self, m):
        super().__init__(m)
        self.a = self.b = None

    def press(self, x, y, mods, pos):
        self.a = self.b = (x, y)

    def move(self, x, y, mods, pos, down):
        if down and self.a:
            if mods[0]:
                t = round(math.atan2(y - self.a[1], x - self.a[0]) / (math.pi / 4)) * (math.pi / 4)
                r = math.hypot(x - self.a[0], y - self.a[1])
                x, y = self.a[0] + r * math.cos(t), self.a[1] + r * math.sin(t)
            self.b = (x, y)
            self.m.opts.set_ruler(self.a, self.b)
            self.cv.update()

    def angle(self):
        return math.degrees(math.atan2(self.b[1] - self.a[1], self.b[0] - self.a[0])) if self.a and self.a != self.b else None

    def cancel(self):
        had, self.a, self.b = self.a is not None, None, None
        self.cv.update()
        return had

    def draw(self, p):
        if self.a:
            a, b = self.cv.to_scr(*self.a), self.cv.to_scr(*self.b)
            for pen in (_pen("#000000", 3), _pen("#ffffff", 1)):
                p.setPen(pen)
                p.drawLine(a, b)
                for c in (a, b):
                    p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
                    p.drawLine(c + QPointF(0, -5), c + QPointF(0, 5))
            t = f"{math.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1]):.0f} px · {-(self.angle() or 0):.1f}°"
            r = QRectF(b.x() + 10, b.y() + 8, 130, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            p.drawRoundedRect(r, 4, 4)
            p.setPen(QColor("white"))
            p.drawText(r, Qt.AlignCenter, t)


# ====================================================================== khung 4 góc
class QuadBase(Tool):
    quad = None

    def _corner(self, pos):
        for i, q in enumerate(self.quad or ()):
            s = self.cv.to_scr(*q)
            if math.hypot(s.x() - pos.x(), s.y() - pos.y()) < 9:
                return i
        return None

    def _draw_quad(self, p, grid=True):
        q = [self.cv.to_scr(*t) for t in self.quad]
        p.setPen(_pen("#1e90ff", 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF(q))
        if grid:
            T = QTransform()
            if QTransform.squareToQuad(QPolygonF(q), T):
                p.setPen(_pen(QColor(255, 255, 255, 110)))
                for i in (1, 2):
                    p.drawLine(T.map(QPointF(i / 3, 0)), T.map(QPointF(i / 3, 1)))
                    p.drawLine(T.map(QPointF(0, i / 3)), T.map(QPointF(1, i / 3)))
        p.setPen(_pen("#1e90ff"))
        p.setBrush(QColor("white"))
        for t in q:
            p.drawRect(QRectF(t.x() - 4, t.y() - 4, 8, 8))


class PerspectiveCrop(QuadBase):
    """Đặt 4 góc theo vật bị nghiêng (tấm bảng, sân...) rồi Enter: cắt và nắn thẳng."""

    def press(self, x, y, mods, pos):
        i = self._corner(pos)
        self.g = i
        if i is None:
            if self.quad is not None and QPolygonF([self.cv.to_scr(*q) for q in self.quad]).containsPoint(pos, Qt.OddEvenFill):
                self.g = ("all", x, y, [tuple(q) for q in self.quad])
            else:
                self.a, self.g = (x, y), "new"
                self.quad = [(x, y)] * 4

    def move(self, x, y, mods, pos, down):
        if not down or self.quad is None:
            return
        g = self.g
        if g == "new":
            self.quad = [self.a, (x, self.a[1]), (x, y), (self.a[0], y)]
        elif isinstance(g, tuple):
            self.quad = [(q[0] + x - g[1], q[1] + y - g[2]) for q in g[3]]
        elif g is not None:
            self.quad[g] = (x, y)
        self.cv.update()

    def commit(self):
        q, self.quad = self.quad, None
        self.cv.update()
        if q is None:
            return False
        self.m.perspective_crop(q)
        return True

    double = commit

    def cancel(self):
        had, self.quad = self.quad is not None, None
        self.cv.update()
        return had

    def draw(self, p):
        if self.quad:
            self._draw_quad(p)


class QuadTransform(QuadBase):
    """Distort / Perspective / Skew: kéo 4 góc của lớp, Enter để áp."""

    def __init__(self, m, L, src, M, mode):
        super().__init__(m)
        from autoedit.ui.edit.canvas import alpha_bbox
        from autoedit.ui.edit.qtdraw import rgba_to_qimage
        self.L, self.src, self.mode = L, src, mode
        x0, y0, x1, y1 = alpha_bbox(src)
        self.box = (x0, y0, x1, y1)
        self.quad = [apply(M, u, v) for u, v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        self.q0 = list(self.quad)
        s = min(1.0, 1100 / max(x1 - x0, y1 - y0))
        self.img = rgba_to_qimage(cv2.resize(src[y0:y1, x0:x1], (max(1, int((x1 - x0) * s)), max(1, int((y1 - y0) * s))),
                                             interpolation=cv2.INTER_AREA))
        self.g = None

    def press(self, x, y, mods, pos):
        self.g = (self._corner(pos), (x, y), [tuple(q) for q in self.quad], self.mode)
        if self.g[0] is None and self.mode == "skew":
            for i in range(4):
                a, b = self.cv.to_scr(*self.quad[i]), self.cv.to_scr(*self.quad[(i + 1) % 4])
                c = (a + b) / 2
                if math.hypot(c.x() - pos.x(), c.y() - pos.y()) < 12:
                    self.g = (("edge", i), *self.g[1:])

    def move(self, x, y, mods, pos, down):
        if not down or self.g is None:
            return
        i, (px, py), q0, mode = self.g
        dx, dy = x - px, y - py
        q = [list(t) for t in q0]
        if i is None:
            q = [[a + dx, b + dy] for a, b in q0]
        elif isinstance(i, tuple):                      # skew: trượt một cạnh theo phương của nó
            a, b = q0[i[1]], q0[(i[1] + 1) % 4]
            u = np.array([b[0] - a[0], b[1] - a[1]])
            u = u / max(1e-6, np.linalg.norm(u))
            k = dx * u[0] + dy * u[1]
            for j in (i[1], (i[1] + 1) % 4):
                q[j] = [q0[j][0] + k * u[0], q0[j][1] + k * u[1]]
        else:
            q[i] = [q0[i][0] + dx, q0[i][1] + dy]
            if mode == "perspective":                   # góc đối xứng qua trục đi ngược lại
                hor = abs(dx) >= abs(dy)
                j = {0: 1, 1: 0, 2: 3, 3: 2}[i] if hor else {0: 3, 3: 0, 1: 2, 2: 1}[i]
                q[i] = [q0[i][0] + (dx if hor else 0), q0[i][1] + (0 if hor else dy)]
                q[j] = [q0[j][0] - (dx if hor else 0), q0[j][1] - (0 if hor else dy)]
        self.quad = [tuple(t) for t in q]
        self.cv.update()

    def release(self, x, y, mods):
        self.g = None

    def commit(self):
        self.m.quad_commit(self)
        return True

    double = commit

    def cancel(self):
        self.m.quad_cancel()
        return True

    def draw(self, p):
        T = QTransform()
        w, h = self.img.width(), self.img.height()
        q = QPolygonF([self.cv.to_scr(*t) for t in self.quad])
        if QTransform.quadToQuad(QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)]), q, T):
            p.save()
            p.setTransform(T, True)
            p.setOpacity(self.L.opacity)
            p.drawImage(0, 0, self.img)
            p.restore()
        self._draw_quad(p)


# ====================================================================== phần xử lý trong EditModule
class ToolsMixin:
    """Xử lý ảnh cho các công cụ ở trên."""

    def _make_tools(self):
        self.ctls = {"row": RowCol(self, "row"), "col": RowCol(self, "col"), "polylasso": PolyLasso(self),
                     "maglasso": MagneticLasso(self), "object": ObjectSelect(self), "quicksel": QuickSelect(self),
                     "patch": PatchTool(self), "camove": PatchTool(self, True), "redeye": RedEye(self),
                     "magiceraser": MagicEraser(self), "pen": PenTool(self), "ruler": RulerTool(self), "pcrop": PerspectiveCrop(self)}

    # ------------------------------------------------------------ ảnh ghép để tính toán
    def sample_photo(self):
        """Ảnh chính để lấy mẫu: bản gốc đầy đủ nếu đã dựng xong, không thì bản xem trước. -> (ảnh, tỉ lệ)."""
        f = getattr(self, "_full", None)
        if f is not None and f[0] == self.photo_key and self.doc is not None and self.doc.photo_size:
            return f[1], f[1].shape[1] / float(self.doc.photo_size[0])
        return self.photo, self.photo_k

    def view_rgb(self, side):
        """Ảnh ghép mọi lớp đang hiện, thu nhỏ còn `side` px -> (uint8 RGB, tỉ lệ, khoá)."""
        d = self.doc
        key = (self.hidx, id(self.history), id(self.photo), side, self.item.path if self.item else "")
        c = getattr(self, "_view_cache", None)
        if c is None or c[2] != key:
            s = min(1.0, side / max(d.w, d.h))
            r = cp.render(d, s, self.photo, self.photo_k)
            rgb = r[..., :3] + np.array(d.bg, np.float32) / 255 * (1 - r[..., 3:4])
            c = self._view_cache = (np.clip(rgb * 255 + 0.5, 0, 255).astype(np.uint8), r.shape[1] / d.w, key)
        return c

    def region(self, x0, y0, x1, y1):
        """Ảnh ghép đúng cỡ tài liệu trong khung [x0, x1) × [y0, y1) (premul float), theo lớp đang chọn và các lớp dưới."""
        T = cp.Layer("t", "pixel", src=np.zeros((self.doc.h, self.doc.w, 4), np.uint8))
        L = self.active
        T.id = L.id if L is not None else T.id
        return Sampler(self, T).get(x0, y0, x1, y1)

    def put_region(self, rgb, a, x0, y0, label, name="Sửa ảnh"):
        """Đặt mảng rgb (float) với độ phủ a tại (x0, y0) lên lớp pixel đang chọn, hoặc tạo lớp mới nếu đang chọn ảnh chính."""
        from autoedit.ui.edit.paint import expand_to_doc, trim_layer
        L = self.active
        h, w = a.shape
        if L is None or L.locked or L.kind != "pixel" or L.src is None:
            L = cp.Layer(self._name(name), "pixel", src=np.zeros((h, w, 4), np.uint8), M=[1, 0, x0, 0, 1, y0])
            L.auto = "retouch"
            self._insert(L)
        if not expand_to_doc(L, self.doc):
            L.src = L.src.copy()
        T = np.array([L.M[0:3], L.M[3:6]], np.float64)
        T[0, 2] -= x0
        T[1, 2] -= y0
        sh, sw = L.src.shape[:2]
        c = [apply(cp.mat_inv(L.M), x, y) for x in (x0, x0 + w) for y in (y0, y0 + h)]
        bx0, by0 = max(0, int(min(q[0] for q in c)) - 1), max(0, int(min(q[1] for q in c)) - 1)
        bx1, by1 = min(sw, int(max(q[0] for q in c)) + 2), min(sh, int(max(q[1] for q in c)) + 2)
        if bx1 > bx0 and by1 > by0:
            T[:, 2] += T[:, :2] @ [bx0, by0]
            P = cv2.warpAffine(np.dstack([rgb * a[..., None], a]).astype(np.float32), T, (bx1 - bx0, by1 - by0),
                               flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
            o = L.src[by0:by1, bx0:bx1].astype(np.float32) / 255
            sa = P[..., 3:4]
            O = np.dstack([o[..., :3] * o[..., 3:4], o[..., 3]]) * (1 - sa) + P
            if L.lock_alpha:
                O = np.dstack([unpremul(O) * o[..., 3:4], o[..., 3]])
            L.src[by0:by1, bx0:bx1] = np.clip(np.dstack([unpremul(O), O[..., 3]]) * 255 + 0.5, 0, 255).astype(np.uint8)
        trim_layer(L)
        L.touch()
        self.commit(label)
        return L

    def _sel_box(self, pad=0):
        ys, xs = np.flatnonzero(self.sel.any(1)), np.flatnonzero(self.sel.any(0))
        d = self.doc
        return (max(0, int(xs[0]) - pad), max(0, int(ys[0]) - pad), min(d.w, int(xs[-1]) + 1 + pad), min(d.h, int(ys[-1]) + 1 + pad))

    # ------------------------------------------------------------ chọn vật
    def select_object(self, box, mode):
        img, s, _k = self.view_rgb(900)
        h, w = img.shape[:2]
        x0, y0, x1, y1 = (int(round(v * s)) for v in box)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            return
        seed = np.full((h, w), cv2.GC_BGD, np.uint8)
        seed[y0:y1, x0:x1] = cv2.GC_PR_FGD
        p = max(6, int(0.25 * max(x1 - x0, y1 - y0)))
        with self.busy():
            m = grab_cut(img, seed, (max(0, x0 - p), max(0, y0 - p), min(w, x1 + p), min(h, y1 + p)), 5)
            if m.any():
                m = self._refine_edge(m, img)
        if not m.any():
            self.status("Không thấy vật rõ ràng trong khung, thử khung sát hơn")
            return
        self.set_selection(self._feather(self._to_doc_mask(m), self.opts.get("object_feather", 0)), mode)

    def quick_select(self, pts, size, mode):
        img, s, _k = self.view_rgb(900)
        h, w = img.shape[:2]
        r = max(1.5, size * s / 2)
        seed = np.zeros((h, w), np.uint8)
        q = np.round(np.array(pts) * s * 8).astype(np.int32)
        cv2.polylines(seed, [q if len(q) > 1 else np.repeat(q, 2, 0)], False, 1, max(1, int(round(r * 1.5))), cv2.LINE_8, 3)
        ys, xs = np.nonzero(seed)
        if not len(ys):
            return
        p = int(max(30, r * 5, 0.6 * max(np.ptp(xs), np.ptp(ys))))
        b = max(0, xs.min() - p), max(0, ys.min() - p), min(w, xs.max() + p), min(h, ys.max() + p)
        cols = img[seed > 0].astype(np.float32)
        with self.busy():
            # vùng có màu gần với nét quét và nối liền với nó -> "có thể là vật"; phần còn lại -> "có thể là nền"
            c = cols[np.linspace(0, len(cols) - 1, min(len(cols), 400)).astype(int)]
            K = min(4, len(c))
            _e, _l, cen = cv2.kmeans(c, K, None, (3, 12, 1.0), 2, cv2.KMEANS_PP_CENTERS)
            sub = cv2.GaussianBlur(img, (0, 0), 1.2)[b[1]:b[3], b[0]:b[2]].astype(np.float32)
            d = np.min([np.abs(sub - t).max(-1) for t in cen], 0)
            near = ((d < 14 + 1.5 * c.std(0).mean()) | (seed[b[1]:b[3], b[0]:b[2]] > 0)).astype(np.uint8)
            _n, lab = cv2.connectedComponents(near, connectivity=4)
            hit = np.unique(lab[seed[b[1]:b[3], b[0]:b[2]] > 0])
            near = np.isin(lab, hit[hit > 0])
            g = np.full((h, w), cv2.GC_BGD, np.uint8)
            g[b[1]:b[3], b[0]:b[2]] = np.where(near, cv2.GC_PR_FGD, cv2.GC_PR_BGD)
            g[seed > 0] = cv2.GC_FGD
            m = self._refine_edge(grab_cut(img, g, b, 2), img)
        self.set_selection(self._to_doc_mask(m), mode)

    def _to_doc_mask(self, m):
        return cv2.resize(m, (self.doc.w, self.doc.h), interpolation=cv2.INTER_LINEAR)

    # ------------------------------------------------------------ patch / move / mắt đỏ / tẩy theo màu
    def _norm_sel(self):
        return self.sel.astype(np.float32) / 255.0

    def patch_selection(self, dx, dy, move, mode):
        """Patch: mode 0 = vùng chọn lấy ruột ở chỗ kéo tới, 1 = chép vùng chọn sang chỗ kéo tới. move: dời hẳn, chỗ cũ tự lấp."""
        d = self.doc
        with self.busy():
            sel = self._norm_sel()
            x0, y0, x1, y1 = self._sel_box(6)
            m = sel[y0:y1, x0:x1]
            if not move and mode == 0:
                rgb = inpaint.heal_from(unpremul(self.region(x0, y0, x1, y1)), unpremul(self.region(x0 + dx, y0 + dy, x1 + dx, y1 + dy)),
                                        m, soft=np.ones_like(m))
                self.put_region(rgb, m, x0, y0, "Patch")
                return
            X0, Y0, X1, Y1 = min(x0, x0 + dx), min(y0, y0 + dy), max(x1, x1 + dx), max(y1, y1 + dy)
            p = int(0.7 * max(x1 - x0, y1 - y0)) + 24 if move else 0
            X0, Y0, X1, Y1 = max(0, X0 - p), max(0, Y0 - p), min(d.w, X1 + p), min(d.h, Y1 + p)
            R = unpremul(self.region(X0, Y0, X1, Y1))
            S = sel[Y0:Y1, X0:X1]
            T = np.array([[1, 0, dx], [0, 1, dy]], np.float64)
            size = (X1 - X0, Y1 - Y0)
            sm = cv2.warpAffine(S, T, size)
            obj = cv2.warpAffine(R, T, size, borderMode=cv2.BORDER_REPLICATE)
            base, a = R, sm
            if move and mode == 0:
                hole = cv2.dilate(S, np.ones((5, 5), np.uint8))
                base = inpaint.fill(R, hole, avoid=sm > 0.5)
                a = np.maximum(hole, sm)
            healed = inpaint.heal_from(base, obj, cv2.dilate(sm, np.ones((7, 7), np.uint8)) if move else sm, soft=sm)
            self.put_region(healed, a, X0, Y0, "Content-Aware Move" if move else "Patch")
            self.set_selection(cv2.warpAffine(self.sel, T, (d.w, d.h)))

    def fix_red_eye(self, box):
        d = self.doc
        x0, y0, x1, y1 = max(0, int(box[0])), max(0, int(box[1])), min(d.w, int(box[2])), min(d.h, int(box[3]))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return
        c = unpremul(self.region(x0, y0, x1, y1))
        r, g, b = c[..., 0], c[..., 1], c[..., 2]
        red = (r - np.maximum(g, b)) / np.maximum(r, 0.05)
        m = ((red > 0.32) & (r > 0.16)).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        if n < 2:
            self.status("Không thấy mắt đỏ ở đây")
            return
        q = np.array([(x1 - x0) / 2, (y1 - y0) / 2])
        score = st[1:, cv2.CC_STAT_AREA] / (1 + (np.linalg.norm(cen[1:] - q, axis=1) / max(4, 0.35 * min(x1 - x0, y1 - y0))) ** 2)
        m = (lab == 1 + int(np.argmax(score))).astype(np.uint8)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(m, cs, -1, 1, -1)              # lấp chấm phản sáng ở giữa
        a = np.clip(cv2.GaussianBlur(cv2.dilate(m, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), max(0.8, (x1 - x0) * 0.012)), 0, 1)
        dark = self.opts.get("redeye_dark", 50) / 100.0
        k = np.clip(red * 1.6, 0, 1)[..., None]
        gray = np.minimum(g, b)[..., None] * (1.15 - 0.7 * dark)
        self.put_region(np.clip(c * (1 - k) + gray * k, 0, 1), a, x0, y0, "Red Eye", "Mắt đỏ")

    def magic_erase(self, x, y):
        """Bấm một điểm: xoá trong suốt vùng cùng màu (ảnh chính: thêm vào mask, không phá ảnh)."""
        L = self.active
        if L is None or not self._editable(L, "tẩy"):
            return
        old, ver = self.sel, self.last_sel
        self.sel = None
        try:
            self.magic_wand(x, y, 0, tol=self.opts.get("magiceraser_tol", 32), contig=self.opts.get("magiceraser_contig", True),
                            allv=False)
            hit = self.sel
            if hit is None:
                return
            if old is not None:
                hit = np.minimum(hit, old)
            self.sel = cv2.GaussianBlur(hit, (3, 3), 0)
            self.clear(keep_layer=True)
        finally:
            self.sel, self.last_sel = old, ver
            self.sel_version += 1
            self.canvas.update()

    # ------------------------------------------------------------ pen
    def path_action(self, what):
        pen = self.ctls["pen"]
        lines = pen.flat()
        if what == "clear":
            pen.cancel()
            return
        if not lines:
            self.status("Vẽ đường bằng Pen (P) trước")
            return
        d = self.doc
        m = np.zeros((d.h, d.w), np.uint8)
        cv2.fillPoly(m, [np.round(P * 8).astype(np.int32) for P, _c in lines], 255, cv2.LINE_AA, 3)
        if what == "stroke":
            tool = "brush"
            st = self.stroke_begin(tool, *lines[0][0][0])
            if st is None:
                return
            for P, c in lines:
                st.last = None
                for q in np.concatenate([P, P[:1]]) if c is True else P:
                    st.to(*q)
            self.stroke_end(st)
            return
        if what == "fill":
            old, self.sel = self.sel, m
            try:
                self.fill(self.toolbar.swatch.fg)
            finally:
                self.sel = old
            return
        if what == "shape":
            L = cp.Layer(self._name("Hình"), "fill", fill_color=tuple(self.toolbar.swatch.fg))
            L.mask = cp._trim_mask({"img": m, "x": 0, "y": 0, "default": 0, "enabled": True})
            self._insert(L)
            self.commit("Hình từ đường Pen")
        else:
            self.set_selection(m, 0)
        pen.cancel()

    # ------------------------------------------------------------ thước / phối cảnh / distort
    def straighten(self):
        """Xoay lớp ảnh sao cho đường vừa đo nằm ngang (hoặc dọc, tuỳ gần phương nào hơn)."""
        r = self.ctls["ruler"]
        a = r.angle()
        if a is None:
            self.status("Kéo thước dọc theo đường cần làm thẳng trước")
            return
        a = (a + 45) % 90 - 45
        L = self.doc.photo_layer() if self.active is None or self.active.kind in ("adjust", "fill") else self.active
        if L is None or not self._editable(L, "xoay"):
            return
        c = self._frame_center(L)
        if c is None:
            return
        k = 1.0
        if L.kind == "photo":                      # phóng vừa đủ để không hở góc
            w, h = self.doc.photo_size
            t = abs(math.radians(a))
            k = max(math.cos(t) + math.sin(t) * h / w, math.cos(t) + math.sin(t) * w / h)
        self._xform(L, cp.mat_scale_about(k, k, c[0], c[1], -a))
        r.cancel()
        self.commit("Làm thẳng")

    def perspective_crop(self, q):
        q = np.array(q, np.float32)
        w = int(round((np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2))
        h = int(round((np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2))
        if w < 4 or h < 4:
            return
        d = self.doc
        with self.busy():
            full = cp.unpremul_u8(cp.render(d, 1.0, *self._photo_full_now()))
            H = cv2.getPerspectiveTransform(q, np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32))
            out = cv2.warpPerspective(full, H, (w, h), flags=cv2.INTER_CUBIC)
        P = d.photo_layer()
        L = cp.Layer("Ảnh (crop phối cảnh)", "pixel", src=out)
        d.layers = [L]
        if P is not None:                          # giữ lớp ảnh gốc (ẩn) để còn dùng lại
            P.visible, P.mask = False, None
            d.layers.append(P)
        d.w, d.h, d.guides, d.alphas = w, h, [], {}
        self.active_id = L.id
        self.deselect()
        self.commit("Perspective Crop")
        self.canvas.fit_view()

    def _photo_full_now(self):
        """(ảnh chính đủ độ phân giải, tỉ lệ) — dựng ngay nếu chưa có."""
        ph, k = self.sample_photo()
        if self.item is not None and ph is self.photo and self.photo is not None and self.photo_k < 0.98:
            self._full = (self.photo_key, self._rgba8(self._full_photo(self.item)))
            ph, k = self.sample_photo()
        return ph, k

    def start_quad(self, mode="distort"):
        L = self.active
        if L is None or not self._editable(L, "biến dạng"):
            return
        if L.is_group or L.kind in ("fill", "adjust"):
            self.status("Chọn một lớp ảnh / chữ / hình")
            return
        if self.canvas.tf is not None:
            self.tf_commit()
        if L.kind == "photo":
            if not self.ask_yes("Distort", "Ảnh chính luôn lấy từ Develop nên không bẻ phối cảnh trực tiếp được.\n"
                                           "Tạo một bản pixel của ảnh để chỉnh?"):
                return
            self.rasterize(L, quiet=True)
            L = self.active
        src, M = self._layer_pixels(L)
        if not src[..., 3].any():
            self.status("Lớp đang trống")
            return
        self.canvas.modal = QuadTransform(self, L, src, M, mode)
        self.canvas.skip = {L.id}
        self.opts.show_tool("quad", {"distort": "Distort", "perspective": "Perspective", "skew": "Skew"}[mode])
        self.canvas.request()

    def quad_cancel(self):
        self.canvas.modal, self.canvas.skip = None, set()
        self.set_tool(self.canvas.tool)
        self.canvas.request()

    def quad_commit(self, t):
        q = np.array(t.quad, np.float32)
        changed = any(abs(a - b) > 1e-3 for u, v in zip(t.quad, t.q0) for a, b in zip(u, v))
        L = t.L
        if changed:
            x0, y0 = np.floor(q.min(0)).astype(int)
            x1, y1 = np.ceil(q.max(0)).astype(int)
            k = min(1.0, math.sqrt(40e6 / max(1, (x1 - x0) * (y1 - y0))))
            bx0, by0, bx1, by1 = t.box
            H = cv2.getPerspectiveTransform(np.array([[bx0, by0], [bx1, by0], [bx1, by1], [bx0, by1]], np.float32),
                                            ((q - [x0, y0]) * k).astype(np.float32))
            pm = cv2.cvtColor(t.src, cv2.COLOR_RGBA2mRGBA)
            out = cv2.warpPerspective(pm, H, (max(1, int((x1 - x0) * k)), max(1, int((y1 - y0) * k))), flags=cv2.INTER_LINEAR)
            self._set_src(L, cv2.cvtColor(out, cv2.COLOR_mRGBA2RGBA))
            L.M = [1 / k, 0.0, float(x0), 0.0, 1 / k, float(y0)]
        self.quad_cancel()
        if changed:
            self.commit({"distort": "Distort", "perspective": "Perspective", "skew": "Skew"}[t.mode])


__all__ = ["Tool", "ToolsMixin", "PenTool", "QuadTransform", "grab_cut", "sel_mode"]
