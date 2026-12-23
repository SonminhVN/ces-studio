"""Biến đổi lớp và lớp chữ / hình của EditModule (mixin)."""
from __future__ import annotations

import math


from autoedit.design import compose as cp
from autoedit.ui.edit.canvas import TfSession, alpha_bbox, apply, frame_of, layer_frame, linked_photos
from autoedit.ui.edit.qtdraw import font_from_psd_name, render_shape, render_text


class TransformMixin:
    """Free Transform, căn chỉnh, lật / xoay lớp, tạo & sửa lớp chữ / hình."""

    # ============================================================ biến đổi
    def _movable(self, what="di chuyển"):
        """Các lớp đang chọn có thể biến đổi (bỏ lớp khoá, lớp màu đặc / chỉnh màu)."""
        Ls = self.picked()
        out = [L for L in Ls if not L.locked and L.kind not in ("fill", "adjust")]
        if not out:
            if len(Ls) == 1:
                self._editable(Ls[0], what) and self.status(f"Lớp này không {what} được")
            else:
                self.status("Chưa chọn lớp" if not Ls else "Các lớp đang chọn đều khoá")
        return out

    def free_transform(self):
        if self.doc is None or self.canvas.tf is not None or self.qm is not None:
            return
        Ls = self._movable("biến đổi")
        if not Ls or frame_of(Ls, self.doc) is None:
            return
        self.canvas.tf = TfSession(self, Ls)
        self.opts.show_tool("transform", "Free Transform")
        self.tf_feedback(self.canvas.tf)
        self.canvas.update()
        self._update_taskbar()

    def transform_again(self):
        """Lặp lại lần biến đổi gần nhất (Transform → Again)."""
        A = self._last_tf
        Ls = self._movable("biến đổi") if A else []
        if not A:
            self.status("Chưa có lần biến đổi nào để lặp lại")
        if Ls:
            self._xform_many(Ls, A)
            self.commit("Transform Again")

    def transform_duplicate(self):
        """Ctrl+Alt+T: Free Transform trên bản sao, lớp cũ giữ nguyên."""
        if self._movable("biến đổi") and self.duplicate_layer(label="Nhân bản để biến đổi") is not None:
            self.free_transform()

    def transform_copy(self):
        """Nhân bản lớp rồi lặp lại lần biến đổi gần nhất: xếp dãy, xoay tròn..."""
        if self._last_tf and self._movable("biến đổi"):
            if self.duplicate_layer(label="Transform Again (bản sao)") is not None:
                self._xform_many(self.picked(), self._last_tf)
                self.commit("Transform Again (bản sao)", coalesce=True)
        elif not self._last_tf:
            self.status("Chưa có lần biến đổi nào để lặp lại")

    def tf_feedback(self, sess):
        F, F0 = sess.frame(), sess.F0
        if not F or not F0:
            return
        cx, cy = apply(F, 0.5, 0.5)
        w0, h0 = math.hypot(F0[0], F0[3]), math.hypot(F0[1], F0[4])
        w1, h1 = math.hypot(F[0], F[3]), math.hypot(F[1], F[4])
        a = math.degrees(math.atan2(F[3], F[0]) - math.atan2(F0[3], F0[0]))
        a = (a + 180) % 360 - 180
        if self.canvas.tf is sess:
            self.opts.set_tf(cx, cy, w1 / max(1e-6, w0) * 100, h1 / max(1e-6, h0) * 100, a)

    def tf_fields(self):
        sess = self.canvas.tf
        if sess is None or not sess.F0:
            return
        F0 = sess.F0
        tf = self.opts.tf
        cx, cy = tf["x"].value(), tf["y"].value()
        sw, sh = tf["w"].value() / 100.0, tf["h"].value() / 100.0
        a = math.radians(tf["a"].value() + math.degrees(math.atan2(F0[3], F0[0])))
        w0, h0 = math.hypot(F0[0], F0[3]), math.hypot(F0[1], F0[4])
        flip = 1 if (F0[0] * F0[4] - F0[1] * F0[3]) >= 0 else -1
        c, s = math.cos(a), math.sin(a)
        ux, uy = c * w0 * sw, s * w0 * sw
        vx, vy = -s * h0 * sh * flip, c * h0 * sh * flip
        F = [ux, vx, cx - 0.5 * ux - 0.5 * vx, uy, vy, cy - 0.5 * uy - 0.5 * vy]
        sess.set(cp.mat_mul(F, cp.mat_inv(F0)))
        self.canvas.request(fast=True, dirty=sess.dirty)

    def tf_commit(self):
        sess = self.canvas.tf
        self.canvas.tf = None
        self.set_tool(self.canvas.tool)
        if sess is not None and sess.changed():
            self._last_tf = list(sess.A)
            self.commit("Free Transform")
        else:
            self.canvas.request()
        self._update_taskbar()

    def tf_cancel(self):
        sess = self.canvas.tf
        self.canvas.tf = None
        if sess is not None:
            sess.cancel()
        self.set_tool(self.canvas.tool)
        self.canvas.request()
        self._update_taskbar()

    def _xform_many(self, Ls, A):
        """Biến đổi các lớp; ảnh chính kéo theo các lớp tách người của nó."""
        seen = set()
        for L in Ls:
            for X in [L] + linked_photos(self.doc, L):
                if X.id not in seen:
                    seen.add(X.id)
                    cp.transform_layer(X, A, self.doc.photo_size)

    def _xform(self, L, A):
        self._xform_many([L], A)

    def nudge(self, dx, dy):
        sess = self.canvas.tf
        if sess is not None:
            sess.set(cp.mat_mul([1, 0, dx, 0, 1, dy], sess.A))
            self.tf_feedback(sess)
            self.canvas.request(fast=True, dirty=sess.dirty)
            return
        Ls = self._movable()
        if Ls:
            self._xform_many(Ls, [1, 0, dx, 0, 1, dy])
            self.commit("Di chuyển", coalesce=True)

    def _frame_center(self, L):
        F = layer_frame(L, self.doc)
        return apply(F, 0.5, 0.5) if F else None

    def _about_center(self, make, label, what):
        """Biến đổi các lớp đang chọn quanh tâm chung. make(cx, cy) -> ma trận."""
        Ls = self._movable(what) if self.doc is not None else []
        F = frame_of(Ls, self.doc) if Ls else None
        if F is not None:
            self._xform_many(Ls, make(*apply(F, 0.5, 0.5)))
            self.commit(label)

    def flip_layer(self, horizontal):
        self._about_center((lambda x, y: [-1, 0, 2 * x, 0, 1, 0]) if horizontal else (lambda x, y: [1, 0, 0, 0, -1, 2 * y]),
                           "Lật ngang" if horizontal else "Lật dọc", "lật")

    def rotate_layer(self, deg):
        self._about_center(lambda x, y: cp.mat_scale_about(1, 1, x, y, deg), f"Xoay {deg}°", "xoay")

    def _tight(self, L):
        """Khung sát phần có hình của lớp (x0, y0, x1, y1)."""
        if L.is_group:
            bs = [b for b in (self._tight(c) for c in L.children if c.visible) if b]
            return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)) if bs else None
        F = layer_frame(L, self.doc)
        if F is None:
            return None
        P = [apply(F, u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
        return min(q[0] for q in P), min(q[1] for q in P), max(q[0] for q in P), max(q[1] for q in P)

    def align(self, how):
        """Căn với vùng chọn; nếu chọn nhiều lớp thì căn với nhau; còn lại căn với canvas."""
        Ls = [(L, b) for L, b in ((L, self._tight(L)) for L in (self._movable("căn") if self.doc else [])) if b]
        if not Ls:
            return
        r = (0, 0, self.doc.w, self.doc.h)
        if self.sel is not None:
            r = self._sel_box()
        elif len(Ls) > 1:
            r = (min(b[0] for _, b in Ls), min(b[1] for _, b in Ls), max(b[2] for _, b in Ls), max(b[3] for _, b in Ls))
        for L, b in Ls:
            dx = {"left": r[0] - b[0], "right": r[2] - b[2], "hcenter": (r[0] + r[2] - b[0] - b[2]) / 2}.get(how, 0)
            dy = {"top": r[1] - b[1], "bottom": r[3] - b[3], "vcenter": (r[1] + r[3] - b[1] - b[3]) / 2}.get(how, 0)
            self._xform(L, [1, 0, dx, 0, 1, dy])
        self.commit("Căn lớp")

    def distribute(self, how):
        """Chia đều từ 3 lớp trở lên: 'h' / 'v' theo tâm, 'hs' / 'vs' theo khoảng hở."""
        Ls = [(L, b) for L, b in ((L, self._tight(L)) for L in (self._movable("chia đều") if self.doc else [])) if b]
        if len(Ls) < 3:
            self.status("Chọn từ 3 lớp trở lên (Ctrl+bấm trong Layers) để chia đều")
            return
        i = 0 if how[0] == "h" else 1
        Ls.sort(key=lambda q: q[1][i] + q[1][i + 2])
        n = len(Ls) - 1
        if len(how) > 1:                                # khoảng hở bằng nhau
            gap = (Ls[-1][1][i + 2] - Ls[0][1][i] - sum(b[i + 2] - b[i] for _, b in Ls)) / n
            at, pos = Ls[0][1][i], []
            for _, b in Ls:
                pos.append(at - b[i])
                at += b[i + 2] - b[i] + gap
        else:
            c = [(b[i] + b[i + 2]) / 2 for _, b in Ls]
            pos = [c[0] + (c[-1] - c[0]) * k / n - c[k] for k in range(n + 1)]
        for (L, _b), t in zip(Ls, pos):
            self._xform(L, [1, 0, t, 0, 1, 0] if i == 0 else [1, 0, 0, 0, 1, t])
        self.commit("Chia đều lớp")

    def set_geometry(self, g):
        L = self.active
        if L is None or not self._editable(L, "biến đổi") or L.kind in ("fill", "adjust"):
            return
        b = L.bounds(self.doc)
        if not b:
            return
        w = max(1e-3, b[2] - b[0])
        h = max(1e-3, b[3] - b[1])
        which = g["which"]
        if which == "X":
            A = [1, 0, g["x"] - b[0], 0, 1, 0]
        elif which == "Y":
            A = [1, 0, 0, 0, 1, g["y"] - b[1]]
        elif which in ("W", "H"):
            sx, sy = g["w"] / w, g["h"] / h
            if g["keep"]:
                sx = sy = (sx if which == "W" else sy)
            A = [sx, 0, b[0] - sx * b[0], 0, sy, b[1] - sy * b[1]]
        else:
            M = L.M
            cur = math.degrees(math.atan2(M[3], M[0]))
            c = self._frame_center(L) or ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            A = cp.mat_scale_about(1, 1, c[0], c[1], g["a"] - cur)
        self._xform(L, A)
        self._from_props = True
        try:
            self.commit("Biến đổi", coalesce=True)
        finally:
            self._from_props = False
        Lb = L.bounds(self.doc)
        self.props._loading = True
        if Lb:
            self.props.sx.setValue(Lb[0])
            self.props.sy.setValue(Lb[1])
            self.props.sw.setValue(Lb[2] - Lb[0])
            self.props.sh.setValue(Lb[3] - Lb[1])
        self.props._loading = False

    def photo_fit(self, mode):
        P = self.doc.photo_layer() if self.doc else None
        if P is None:
            return
        pw, ph = self.doc.photo_size
        old = list(P.M)
        if mode == "reset":
            P.M, P.box = [1, 0, 0, 0, 1, 0], None
        else:
            P.M = cp.fit_matrix(pw, ph, (0, 0, self.doc.w, self.doc.h), mode)
            P.box = [0, 0, self.doc.w, self.doc.h] if mode == "cover" else None
        A = cp.mat_mul(P.M, cp.mat_inv(old))
        for X in linked_photos(self.doc, P):
            cp.transform_layer(X, A, self.doc.photo_size)
            X.box = list(P.box) if P.box else None
        P.touch()
        self.commit("Đặt ảnh")

    # ============================================================ chữ / hình
    def create_text(self, x, y):
        if not self._need_doc():
            return
        o = self.opts
        size = float(o.get("text_size", 72))
        t = {"text": "Nhập chữ", "family": o.get("text_font"), "size": size, "color": list(o.get("text_color")),
             "bold": o.get("text_bold"), "italic": o.get("text_italic"),
             "align": ("left", "center", "right")[o.get("text_align", 0)], "tracking": 0, "leading": None}
        src, pad = render_text(t)
        L = cp.Layer(self._name("Chữ"), "text", src=src, M=[1, 0, x - pad, 0, 1, y - pad - size * 0.8])
        L.text = t
        self._insert(L)
        self.commit("Tạo chữ")
        self.props.focus_text()

    def update_text(self, p):
        L = self.active
        if L is None or L.kind != "text" or not self._editable(L, "sửa chữ"):
            return
        t = dict(L.text or {})
        if t.get("psd"):          # lần sửa đầu của chữ từ PSD: đổi cỡ pt -> px theo ma trận chữ
            t.pop("psd", None)
            t.pop("matrix", None)
            t.pop("scale", None)
        t.update(p)
        if not t.get("family"):
            t["family"] = font_from_psd_name(t.get("font", ""))[0]
        old = alpha_bbox(L.src) if L.src is not None else (0, 0, 1, 1)
        src, _pad = render_text(t)
        new = alpha_bbox(src)
        al = t.get("align", "left")
        ox = {"left": old[0], "center": (old[0] + old[2]) / 2, "right": old[2]}.get(al, old[0])
        nx = {"left": new[0], "center": (new[0] + new[2]) / 2, "right": new[2]}.get(al, new[0])
        M = L.M
        ax, ay = apply(M, ox, old[1])
        L.M = [M[0], M[1], ax - (M[0] * nx + M[1] * new[1]), M[3], M[4], ay - (M[3] * nx + M[4] * new[1])]
        L.text = t
        if t.get("text", "").strip():
            first = t["text"].strip().splitlines()[0][:40]
            if L.name.startswith("Chữ") or L.name == (self._last_text_name if hasattr(self, "_last_text_name") else None):
                L.name = first
                self._last_text_name = first
        self._set_src(L, src, keep_kind=True)
        self._from_props = True
        try:
            self.commit("Sửa chữ", coalesce=True)
        finally:
            self._from_props = False

    def create_shape(self, rect, line=None):
        if not self._need_doc():
            return
        o = self.opts
        typ = o.get("shape_type") or "rect"
        sw = float(o.get("shape_sw", 0))
        if line is not None:
            (ax, ay), (bx, by) = line
            x0, y0 = min(ax, bx), min(ay, by)
            s = {"type": "line", "w": max(1.0, abs(bx - ax)), "h": max(1.0, abs(by - ay)),
                 "line_from": (ax - x0, ay - y0), "line_to": (bx - x0, by - y0), "fill": None,
                 "stroke": list(o.get("shape_fill")), "stroke_w": max(2.0, sw or 4.0), "radius": 0}
        else:
            x0, y0, w, h = rect
            s = {"type": typ, "w": w, "h": h, "fill": None if o.get("shape_nofill") else list(o.get("shape_fill")),
                 "stroke": list(o.get("shape_stroke")) if sw > 0 else None, "stroke_w": sw,
                 "radius": float(o.get("shape_radius", 0)), "sides": int(o.get("shape_sides", 5))}
        src, pad = render_shape(s)
        s["pad"] = pad
        names = {"rect": "Chữ nhật", "round": "Bo góc", "ellipse": "Elip", "triangle": "Tam giác", "star": "Ngôi sao",
                 "line": "Đường", "polygon": "Đa giác", "arrow": "Mũi tên", "heart": "Trái tim", "bubble": "Khung thoại"}
        L = cp.Layer(self._name(names.get(s["type"], "Hình")), "shape", src=src, M=[1, 0, x0 - pad, 0, 1, y0 - pad])
        L.shape = s
        self._insert(L)
        self.commit("Tạo hình")

    def update_shape(self, p):
        L = self.active
        if L is None or L.kind != "shape" or not self._editable(L, "sửa hình"):
            return
        s = dict(L.shape)
        if s.get("type") == "line":
            p = dict(p)
            p["stroke"] = p.get("fill") or p.get("stroke")
            p["fill"] = None
            p["stroke_w"] = max(1.0, p.get("stroke_w") or 1.0)
        s.update(p)
        if s.get("stroke_w", 0) <= 0 and s.get("type") != "line":
            s["stroke"] = s.get("stroke") or [255, 255, 255]
        old_pad = s.get("pad", 0)
        src, pad = render_shape(s)
        s["pad"] = pad
        M = L.M
        ax, ay = apply(M, old_pad, old_pad)
        L.M = [M[0], M[1], ax - (M[0] * pad + M[1] * pad), M[3], M[4], ay - (M[3] * pad + M[4] * pad)]
        L.shape = s
        self._set_src(L, src, keep_kind=True)
        self._from_props = True
        try:
            self.commit("Sửa hình", coalesce=True)
        finally:
            self._from_props = False

    def update_fill_color(self, c):
        L = self.active
        if L is None or L.kind != "fill":
            return
        L.fill_color = tuple(c)
        L.gradient = None
        L.touch()
        self._from_props = True
        try:
            self.commit("Màu đặc", coalesce=True)
        finally:
            self._from_props = False
