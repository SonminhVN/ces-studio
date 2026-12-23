"""Cầu nối numpy <-> Qt và phần vẽ chữ, hình bằng Qt cho module Edit."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from autoedit.engine import native


def rgba_to_qimage(a):
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    q = QImage(a.data, w, h, w * 4, QImage.Format_RGBA8888)
    return q.copy()


def premul_to_qimage(p):
    """premul float32 (h, w, 4) -> QImage (premultiplied)."""
    q = QImage(p.shape[1], p.shape[0], QImage.Format_RGBA8888_Premultiplied)
    paste_premul(q, p, 0, 0)
    return q


def paste_premul(q, p, x, y):
    """Ghi ảnh premul float32 vào QImage (Format_RGBA8888_Premultiplied) tại (x, y)."""
    h, w = p.shape[:2]
    px = np.frombuffer(q.bits(), np.uint8).reshape(q.height(), q.bytesPerLine() // 4, 4)[y:y + h, x:x + w]
    if native.to_u8(p, px) is None:
        px[:] = np.clip(p * 255 + 0.5, 0, 255).astype(np.uint8)


def qimage_to_rgba(q):
    q = q.convertToFormat(QImage.Format_RGBA8888)
    w, h = q.width(), q.height()
    b = q.constBits()
    arr = np.frombuffer(b, np.uint8, count=q.bytesPerLine() * h).reshape(h, q.bytesPerLine())[:, :w * 4]
    return arr.reshape(h, w, 4).copy()


def checker_pixmap(n=8, c1="#cccccc", c2="#ffffff"):
    pm = QPixmap(n * 2, n * 2)
    pm.fill(QColor(c2))
    p = QPainter(pm)
    p.fillRect(0, 0, n, n, QColor(c1))
    p.fillRect(n, n, n, n, QColor(c1))
    p.end()
    return pm


def qcolor(c):
    return QColor(int(c[0]), int(c[1]), int(c[2]), int(c[3]) if len(c) > 3 else 255)


def tup(qc):
    return (qc.red(), qc.green(), qc.blue())


def font_from_psd_name(name):
    """'Montserrat-BoldItalic' -> ('Montserrat', bold, italic)."""
    n = name or ""
    base = n.split("-")[0]
    for suf in ("MT", "PSMT", "PS", "Std", "Pro"):
        if base.endswith(suf) and len(base) > len(suf) + 2:
            base = base[: -len(suf)]
    import re
    base = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", base).strip()
    low = n.lower()
    return base or "Arial", ("bold" in low or "black" in low or "heavy" in low), ("italic" in low or "oblique" in low)


def make_font(t):
    fam = t.get("family") or font_from_psd_name(t.get("font", ""))[0]
    f = QFont(fam)
    f.setPixelSize(max(1, int(round(t.get("size", 48)))))
    f.setBold(bool(t.get("bold")))
    f.setItalic(bool(t.get("italic")))
    tr = t.get("tracking", 0) or 0
    if tr:
        f.setLetterSpacing(QFont.AbsoluteSpacing, tr * t.get("size", 48) / 1000.0)
    return f


def render_text(t):
    """Thông số chữ -> (RGBA uint8, lề trái/trên của khung chữ). t: text, family, size(px), color, bold,
    italic, align, tracking, leading(px)."""
    f = make_font(t)
    fm = QFontMetricsF(f)
    lines = (t.get("text") or " ").split("\n")
    widths = [fm.horizontalAdvance(L) for L in lines]
    W = max(widths + [1.0])
    lh = float(t.get("leading") or fm.lineSpacing())
    H = lh * (len(lines) - 1) + fm.ascent() + fm.descent()
    pad = int(t.get("size", 48) * 0.2) + 4
    img = QImage(int(math.ceil(W)) + 2 * pad, int(math.ceil(H)) + 2 * pad, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.setFont(f)
    p.setPen(qcolor(t.get("color", (0, 0, 0))))
    al = t.get("align", "left")
    for i, (L, w) in enumerate(zip(lines, widths)):
        x = pad + (W - w if al == "right" else (W - w) / 2 if al == "center" else 0)
        p.drawText(QPointF(x, pad + i * lh + fm.ascent()), L)
    p.end()
    return qimage_to_rgba(img), pad


def _arrow(p, r):
    P = ((0, 0.3), (0.6, 0.3), (0.6, 0), (1, 0.5), (0.6, 1), (0.6, 0.7), (0, 0.7))
    p.addPolygon(QPolygonF([QPointF(r.left() + a * r.width(), r.top() + b * r.height()) for a, b in P]))
    p.closeSubpath()


def _heart(p, r):
    def q(a, b):
        return QPointF(r.left() + a * r.width(), r.top() + b * r.height())
    p.moveTo(q(0.5, 1))
    p.cubicTo(q(0.1, 0.68), q(0, 0.45), q(0, 0.28))
    p.cubicTo(q(0, -0.08), q(0.42, -0.1), q(0.5, 0.2))
    p.cubicTo(q(0.58, -0.1), q(1, -0.08), q(1, 0.28))
    p.cubicTo(q(1, 0.45), q(0.9, 0.68), q(0.5, 1))


def _bubble(p, r):
    b = QRectF(r.left(), r.top(), r.width(), r.height() * 0.78)
    k = min(b.width(), b.height()) * 0.22
    a, t = QPainterPath(), QPainterPath()
    a.addRoundedRect(b, k, k)
    x = r.left() + r.width() * 0.22
    t.addPolygon(QPolygonF([QPointF(x, b.bottom() - 2), QPointF(x + r.width() * 0.16, b.bottom() - 2), QPointF(x - r.width() * 0.04, r.bottom())]))
    t.closeSubpath()
    p.addPath(a.united(t))


_POLY = {"arrow": _arrow, "heart": _heart, "bubble": _bubble}


def render_shape(s):
    """Thông số hình -> (RGBA uint8, lề). s: type rect|round|ellipse|line|triangle|polygon|star|arrow|
    heart|bubble, w, h, sides, fill (rgb|None),
    stroke (rgb|None), stroke_w, radius, line_from/line_to (cho line, toạ độ trong khung)."""
    sw = float(s.get("stroke_w", 0) or 0) if s.get("stroke") is not None else 0.0
    pad = int(math.ceil(sw)) + 2
    w, h = max(1.0, float(s.get("w", 100))), max(1.0, float(s.get("h", 100)))
    img = QImage(int(math.ceil(w)) + 2 * pad, int(math.ceil(h)) + 2 * pad, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(pad, pad, w, h)
    path = QPainterPath()
    t = s.get("type", "rect")
    if t == "ellipse":
        path.addEllipse(r)
    elif t == "round":
        rad = float(s.get("radius", 20))
        path.addRoundedRect(r, rad, rad)
    elif t == "triangle":
        path.moveTo(r.center().x(), r.top())
        path.lineTo(r.right(), r.bottom())
        path.lineTo(r.left(), r.bottom())
        path.closeSubpath()
    elif t == "star":
        cx, cy, R = r.center().x(), r.center().y(), min(w, h) / 2
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = R if i % 2 == 0 else R * 0.45
            pt = QPointF(cx + math.cos(ang) * rr * w / (2 * R), cy + math.sin(ang) * rr * h / (2 * R))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath()
    elif t == "polygon":
        n = max(3, int(s.get("sides", 5) or 5))
        for i in range(n):
            ang = -math.pi / 2 + i * 2 * math.pi / n
            pt = QPointF(r.center().x() + math.cos(ang) * w / 2, r.center().y() + math.sin(ang) * h / 2)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath()
    elif t in _POLY:
        _POLY[t](path, r)
    elif t == "line":
        a, b = s.get("line_from", (0, 0)), s.get("line_to", (w, h))
        path.moveTo(pad + a[0], pad + a[1])
        path.lineTo(pad + b[0], pad + b[1])
    else:
        path.addRect(r)
    if s.get("fill") is not None and t != "line":
        p.fillPath(path, qcolor(s["fill"]))
    if sw > 0 or t == "line":
        pen = QPen(qcolor(s.get("stroke") or s.get("fill") or (0, 0, 0)), max(1.0, sw or 3.0))
        pen.setJoinStyle(Qt.MiterJoin if t in ("rect", "triangle", "star") else Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawPath(path)
    p.end()
    return qimage_to_rgba(img), pad


__all__ = ["rgba_to_qimage", "premul_to_qimage", "qimage_to_rgba", "checker_pixmap", "qcolor", "tup", "font_from_psd_name", "make_font", "render_text", "render_shape"]
