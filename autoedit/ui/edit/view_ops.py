"""Hỗ trợ xem và canh chỉnh của tab Edit: thước, đường dẫn hướng, lưới, bắt dính, chế độ màn hình, xem từng kênh màu."""
from __future__ import annotations

import math

from PySide6.QtCore import QLineF, QPointF, QRectF
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QInputDialog

RW = 18                       # bề rộng thước (px màn hình)
SNAP = 6                      # khoảng bắt dính (px màn hình)


def _line(p, color, w=1.0, dash=None):
    q = QPen(QColor(color), w)
    q.setCosmetic(True)
    if dash:
        q.setDashPattern(dash)
    p.setPen(q)


def nice_step(zoom, want=70):
    """Khoảng chia thước cho dễ đọc: 1, 2, 5, 10, 20, 50..."""
    v = want / zoom
    b = 10 ** math.floor(math.log10(max(v, 1e-6)))
    return max(1.0, next(k * b for k in (1, 2, 5, 10) if k * b >= v))


def draw_aids(cv, p):
    """Vẽ lưới, đường dẫn, đường bắt dính (gọi trong paintEvent của canvas)."""
    d, m = cv.doc(), cv.m
    z = cv.zoom
    x0, y0, x1, y1 = cv._visible_doc()
    if m.show_grid:
        big, sub = m.grid_step, m.grid_step / max(1, m.grid_sub)
        for st, col in ((sub, QColor(255, 255, 255, 38)), (big, QColor(255, 255, 255, 95))):
            if st * z < 4:
                continue
            _line(p, col)
            L = [QLineF(cv.to_scr(i * st, y0), cv.to_scr(i * st, y1)) for i in range(math.ceil(x0 / st), int(x1 / st) + 1)]
            L += [QLineF(cv.to_scr(x0, i * st), cv.to_scr(x1, i * st)) for i in range(math.ceil(y0 / st), int(y1 / st) + 1)]
            p.drawLines(L)
    if m.show_guides:
        _line(p, "#4affff")
        for ax, v in d.guides:
            q = cv.to_scr(v, v)
            p.drawLine(QLineF(q.x(), 0, q.x(), cv.height()) if ax == "v" else QLineF(0, q.y(), cv.width(), q.y()))
    _line(p, "#ff3df2")
    for ax, v in cv.snap_lines:
        q = cv.to_scr(v, v)
        p.drawLine(QLineF(q.x(), 0, q.x(), cv.height()) if ax == "v" else QLineF(0, q.y(), cv.width(), q.y()))


def draw_rulers(cv, p):
    W, H, z = cv.width(), cv.height(), cv.zoom
    p.setRenderHint(p.RenderHint.Antialiasing, False)
    p.fillRect(QRectF(0, 0, W, RW), QColor("#3a3a3a"))
    p.fillRect(QRectF(0, 0, RW, H), QColor("#3a3a3a"))
    f = p.font()
    f.setPixelSize(9)
    p.setFont(f)
    st = nice_step(z)
    for ax, n in (("x", W), ("y", H)):
        o = cv.ox if ax == "x" else cv.oy
        i = math.floor((RW - o) / z / st)
        while True:
            s = o + i * st * z
            if s > n:
                break
            for k in range(10):
                t = s + k * st * z / 10
                if t < RW or (st * z / 10 < 4 and k not in (0, 5)):
                    continue
                ln = RW if k == 0 else 7 if k == 5 else 4
                _line(p, "#9a9a9a" if k == 0 else "#777777")
                p.drawLine(QLineF(t, RW - ln, t, RW) if ax == "x" else QLineF(RW - ln, t, RW, t))
            if s >= RW:
                _line(p, "#cfcfcf")
                txt = str(int(round(i * st)))
                if ax == "x":
                    p.drawText(QPointF(s + 2, 9), txt)
                else:
                    for j, c in enumerate(txt):
                        p.drawText(QPointF(3, s + 9 + j * 9), c)
            i += 1
    if cv.hover is not None:
        q = cv.to_scr(*cv.hover)
        _line(p, "#ff5a5a")
        p.drawLine(QLineF(q.x(), 0, q.x(), RW))
        p.drawLine(QLineF(0, q.y(), RW, q.y()))
    p.fillRect(QRectF(0, 0, RW, RW), QColor("#2f2f2f"))
    p.setRenderHint(p.RenderHint.Antialiasing, True)


class ViewOpsMixin:
    """Bật / tắt thước, lưới, đường dẫn; bắt dính; chế độ màn hình; kênh màu."""

    def _init_view(self):
        self.show_rulers = self.show_grid = False
        self.show_guides = self.snap_on = True
        self.lock_guides = False
        self.grid_step, self.grid_sub = 100.0, 4
        self.screen_mode = 0

    def _flip(self, attr, name):
        v = not getattr(self, attr)
        setattr(self, attr, v)
        a = self.toggles.get(attr)
        if a is not None:
            a.setChecked(v)
        self.canvas.update()
        self.status(f"{name}: {'bật' if v else 'tắt'}")

    def add_guide(self, ax, pos, label="Đường dẫn mới"):
        self.doc.guides.append((ax, float(pos)))
        self.show_guides = True
        self.commit(label, render=False)
        self.canvas.update()

    def new_guide(self):
        if not self._need_doc():
            return
        ax, ok = QInputDialog.getItem(self, "New Guide", "Hướng:", ["Dọc (Vertical)", "Ngang (Horizontal)"], 0, False)
        if not ok:
            return
        t, ok = QInputDialog.getText(self, "New Guide", "Vị trí (px, hoặc % như 50%):", text="50%")
        if not ok:
            return
        n = self.doc.w if ax.startswith("D") else self.doc.h
        try:
            v = float(t.strip().rstrip("%").replace("px", "")) * (n / 100.0 if t.strip().endswith("%") else 1)
        except ValueError:
            self.status("Vị trí không hợp lệ")
            return
        self.add_guide("v" if ax.startswith("D") else "h", v)

    def guide_layout(self):
        """Chia cột / hàng đều (New Guide Layout)."""
        if not self._need_doc():
            return
        c, ok = QInputDialog.getInt(self, "New Guide Layout", "Số cột:", 3, 1, 48)
        if not ok:
            return
        r, ok = QInputDialog.getInt(self, "New Guide Layout", "Số hàng:", 3, 1, 48)
        if not ok:
            return
        g, ok = QInputDialog.getInt(self, "New Guide Layout", "Lề ngoài (px):", 0, 0, 5000)
        if not ok:
            return
        d = self.doc
        for ax, n, k in (("v", d.w, c), ("h", d.h, r)):
            d.guides += [(ax, g + (n - 2 * g) * i / k) for i in range(0 if g else 1, k + (1 if g else 0))]
        self.show_guides = True
        self.commit("Chia khung dẫn hướng", render=False)
        self.canvas.update()

    def clear_guides(self):
        if self.doc is not None and self.doc.guides:
            self.doc.guides = []
            self.commit("Xoá đường dẫn", render=False)
            self.canvas.update()

    def grid_dialog(self):
        v, ok = QInputDialog.getDouble(self, "Lưới", "Khoảng cách đường chính (px):", self.grid_step, 2, 10000, 0)
        if ok:
            self.grid_step = v
            n, ok = QInputDialog.getInt(self, "Lưới", "Chia nhỏ mỗi ô thành:", self.grid_sub, 1, 100)
            self.grid_sub = n if ok else self.grid_sub
            self.show_grid = False
            self._flip("show_grid", "Lưới")

    # ------------------------------------------------------------ bắt dính
    def snap_targets(self, skip=()):
        """(các vị trí x, các vị trí y) để bắt dính: mép + giữa canvas, đường dẫn, lưới, mép + giữa các lớp khác."""
        d = self.doc
        X, Y = [0, d.w / 2, d.w], [0, d.h / 2, d.h]
        if self.show_guides:
            X += [v for a, v in d.guides if a == "v"]
            Y += [v for a, v in d.guides if a == "h"]
        for L, _ in list(d.walk())[:60]:
            if L.id in skip or not L.visible or L.kind in ("photo", "fill", "adjust") or L.is_group:
                continue
            b = L.bounds(d)
            if b:
                X += [b[0], (b[0] + b[2]) / 2, b[2]]
                Y += [b[1], (b[1] + b[3]) / 2, b[3]]
        return X, Y

    def _snap1(self, vals, targets, grid):
        """Độ dời nhỏ nhất để một trong `vals` trùng mốc. -> (dời, mốc hoặc None)."""
        t = SNAP / max(self.canvas.zoom, 1e-6)
        best, at = t, None
        for v in vals:
            for g in targets:
                if abs(g - v) < abs(best):
                    best, at = g - v, g
            if grid:
                g = round(v / grid) * grid
                if abs(g - v) < abs(best):
                    best, at = g - v, g
        return (best, at) if at is not None else (0.0, None)

    def snap_offset(self, xs, ys, skip=()):
        """Dời (dx, dy) để khung có các mốc xs, ys dính vào mục gần nhất; đồng thời đặt đường chỉ dẫn hồng."""
        self.canvas.snap_lines = []
        if not self.snap_on or self.doc is None:
            return 0.0, 0.0
        c = getattr(self, "_snap_cache", None)
        key = (self.hidx, id(self.doc), tuple(skip), self.show_guides, tuple(self.doc.guides))
        if c is None or c[0] != key:
            c = self._snap_cache = (key, self.snap_targets(skip))
        g = self.grid_step / max(1, self.grid_sub) if self.show_grid else None
        dx, ax = self._snap1(xs, c[1][0], g)
        dy, ay = self._snap1(ys, c[1][1], g)
        self.canvas.snap_lines = [(k, v) for k, v in (("v", ax), ("h", ay)) if v is not None]
        return dx, dy

    def guide_at(self, pos):
        """Chỉ số đường dẫn dưới con trỏ (toạ độ màn hình) hoặc None."""
        if self.show_guides and not self.lock_guides and self.doc is not None:
            for i, (a, v) in enumerate(self.doc.guides):
                q = self.canvas.to_scr(v, v)
                if abs((q.x() if a == "v" else q.y()) - (pos.x() if a == "v" else pos.y())) < 4:
                    return i
        return None

    # ------------------------------------------------------------ màn hình / kênh
    def cycle_screen(self):
        """F: bình thường -> ẩn filmstrip và thanh trạng thái -> chỉ còn ảnh -> bình thường."""
        self.screen_mode = (self.screen_mode + 1) % 3
        k = self.screen_mode
        self.film.parentWidget().setVisible(k == 0)
        self.status_bar.setVisible(k == 0)
        for w in (self.menubar, self.opts, self.toolbar, self.right_panels, self.doc_tab):
            w.setVisible(k < 2)
        if k:
            self.canvas.setFocus()
            self.canvas.set_message(self.canvas.message)
        self.status(("Màn hình chuẩn", "Toàn màn hình có công cụ (F để đổi)", "Chỉ ảnh (F để trở lại)")[k])

    def quick_compare(self):
        """So sánh với ảnh gốc từ Develop: bấm để xem, bấm lần nữa (hoặc sửa gì đó) để trở lại."""
        if self._need_doc():
            cv = self.canvas
            cv.compare = not cv.compare
            cv.request()
            self.status("Đang xem ảnh gốc từ Develop (bấm \\ để trở lại)" if cv.compare else "Đang xem thiết kế")

    def view_channel(self, i):
        """None = cả ba kênh; 0, 1, 2 = xem riêng Đỏ / Lục / Lam (thang xám)."""
        self.canvas.channel = i
        self.canvas.request()
        self.status("Xem " + ("RGB" if i is None else "kênh " + ("Đỏ", "Lục", "Lam")[i] + " (Ctrl+2 để trở lại)"))


__all__ = ["ViewOpsMixin", "draw_aids", "draw_rulers", "RW"]
