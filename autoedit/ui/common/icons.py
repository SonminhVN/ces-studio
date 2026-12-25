"""Biểu tượng vẽ bằng nét (không cần file ảnh): công cụ Develop, công cụ Edit, nút trên panel.
icon(tên, cỡ, màu, màu khi bật) trả QIcon đã nhớ sẵn, gọi bao nhiêu lần cũng không phải vẽ lại."""
from __future__ import annotations

import math
from functools import cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF)

# Biểu tượng đơn giản viết thành chuỗi trên lưới 20 × 20, các nét cách nhau bằng ";":
#   M x y / L x y / C x1 y1 x2 y2 x y / Z: đường; R x y w h r: chữ nhật bo góc; E x y rx ry: elip
#   đầu nét:  f = tô đặc, d = nét đứt, w = nét mảnh
SHAPES = {
    "align_l": "M 3 2.5 L 3 17.5; f R 5.5 4.5 11 4 .8; f R 5.5 11.5 7 4 .8",
    "align_hc": "M 10 2.5 L 10 17.5; f R 3 4.5 14 4 .8; f R 5.5 11.5 9 4 .8",
    "align_r": "M 17 2.5 L 17 17.5; f R 3.5 4.5 11 4 .8; f R 7.5 11.5 7 4 .8",
    "align_t": "M 2.5 3 L 17.5 3; f R 4.5 5.5 4 11 .8; f R 11.5 5.5 4 7 .8",
    "align_vc": "M 2.5 10 L 17.5 10; f R 4.5 3 4 14 .8; f R 11.5 5.5 4 9 .8",
    "align_b": "M 2.5 17 L 17.5 17; f R 4.5 3.5 4 11 .8; f R 11.5 7.5 4 7 .8",
    "flip_h": "d M 10 2 L 10 18; M 7.5 5 L 7.5 15 L 2 15 Z; f M 12.5 5 L 12.5 15 L 18 15 Z",
    "flip_v": "d M 2 10 L 18 10; M 5 7.5 L 15 7.5 L 15 2 Z; f M 5 12.5 L 15 12.5 L 15 18 Z",
    "sel_new": "f R 4 4 12 12 1",
    "sel_add": "f M 3 3 L 12 3 L 12 8 L 17 8 L 17 17 L 8 17 L 8 12 L 3 12 Z",
    "sel_sub": "f M 3 3 L 12 3 L 12 8 L 8 8 L 8 12 L 3 12 Z; w R 8 8 9 9 0",
    "sel_int": "w R 3 3 9 9 0; w R 8 8 9 9 0; f R 8 8 4 4 0",
    "text_l": "M 3 5 L 17 5; M 3 8.5 L 12 8.5; M 3 12 L 17 12; M 3 15.5 L 10 15.5",
    "text_c": "M 3 5 L 17 5; M 5.5 8.5 L 14.5 8.5; M 3 12 L 17 12; M 6.5 15.5 L 13.5 15.5",
    "text_r": "M 3 5 L 17 5; M 8 8.5 L 17 8.5; M 3 12 L 17 12; M 10 15.5 L 17 15.5",
    "swap": "M 3 7 L 16 7; M 13 4 L 16 7 L 13 10; M 17 13 L 4 13; M 7 10 L 4 13 L 7 16",
    "check": "M 4 10.5 L 8.5 15 L 16.5 5.5",
    "eye": "M 1.8 10 C 5 4.2 15 4.2 18.2 10 C 15 15.8 5 15.8 1.8 10 Z; f E 10 10 2.7 2.7",
    "lock": "f R 4.5 9 11 8.5 1.2; M 6.8 9 L 6.8 6.5 C 6.8 1.9 13.2 1.9 13.2 6.5 L 13.2 9",
    "alpha": "w R 3 3 14 14 1; f R 3 3 4.7 4.7 0; f R 12.3 3 4.7 4.7 0; f R 7.7 7.7 4.6 4.6 0; f R 3 12.3 4.7 4.7 0; "
             "f R 12.3 12.3 4.7 4.7 0",
    "folder": "M 2.5 16 L 2.5 4.5 L 8 4.5 L 9.8 6.7 L 17.5 6.7 L 17.5 16 Z",
    "new_layer": "R 3 3 14 14 1.5; M 10 6.8 L 10 13.2; M 6.8 10 L 13.2 10",
    "dup": "R 2.8 2.8 10.5 10.5 1.2; M 7 16.8 L 15.6 16.8 C 16.4 16.8 17 16.2 17 15.4 L 17 7",
    "trash": "M 3.5 5.5 L 16.5 5.5; M 7.5 5.2 L 7.5 3 L 12.5 3 L 12.5 5.2; M 5 5.7 L 5.8 17 L 14.2 17 L 15 5.7; "
             "w M 8.2 8.5 L 8.2 14; w M 11.8 8.5 L 11.8 14",
    "add_mask": "R 2.5 4 15 12 1; f E 10 10 3.4 3.4",
    "blend_if": "w R 2.5 5 15 4 0; f M 5.5 11 L 3 15.5 L 8 15.5 Z; M 14.5 11 L 12 15.5 L 17 15.5 Z",
    "transform": "w R 4 4 12 12 0; f R 2.2 2.2 3.6 3.6 0; f R 14.2 2.2 3.6 3.6 0; f R 2.2 14.2 3.6 3.6 0; f R 14.2 14.2 3.6 3.6 0",
    "feather": "d E 10 10 7.5 7.5; f E 10 10 3.2 3.2",
    "remove_bg": "d R 2 2 16 16 2; f E 10 7 2.6 2.8; f M 4.8 16.5 C 5 9.6 15 9.6 15.2 16.5 Z",
    "people": "E 7 6.5 2.8 2.8; M 1.8 16.5 C 1.8 10 12.2 10 12.2 16.5; M 12.5 3.9 C 16.4 3.9 16.4 9.2 12.8 9.2; "
              "M 14.2 11.3 C 17 12 18.2 14 18.2 16.5",
    "face": "M 4 7.5 C 4 1.2 16 1.2 16 7.5 C 16 13 13.4 17.6 10 17.6 C 6.6 17.6 4 13 4 7.5 Z; M 4.2 7.6 C 8 7.4 10.4 6.2 11.6 3.9 C 12.4 6 13.8 7.2 15.8 7.6; "
            "f E 7.6 10.4 .9 .9; f E 12.4 10.4 .9 .9; w M 7.8 13.6 C 9 14.8 11 14.8 12.2 13.6",
    "tooth": "M 6.4 2.8 C 3.4 2.8 2.9 6 3.8 9 C 4.6 11.6 4.6 17.2 6.6 17.2 C 8.6 17.2 8 12.2 10 12.2 C 12 12.2 11.4 17.2 13.4 17.2 C 15.4 17.2 15.4 11.6 16.2 9 C 17.1 6 16.6 2.8 13.6 2.8 C 12 2.8 11.3 3.8 10 3.8 C 8.7 3.8 8 2.8 6.4 2.8 Z",
    "background": "R 2.2 3 15.6 14 1.5; M 2.2 14 L 7 9 L 10.5 12.5 L 13 10.5 L 17.8 14.5; f E 13.3 6.6 1.4 1.4",
    "invert": "R 3 3 14 14 1; f M 3 3 L 17 3 L 3 17 Z",
    "camera": "M 2.5 6 L 6 6 L 7.5 3.8 L 12.5 3.8 L 14 6 L 17.5 6 L 17.5 16 L 2.5 16 Z; E 10 10.8 3 3",
    "grip": "f E 7.5 5 1.1 1.1; f E 12.5 5 1.1 1.1; f E 7.5 10 1.1 1.1; f E 12.5 10 1.1 1.1; f E 7.5 15 1.1 1.1; f E 12.5 15 1.1 1.1",
    "more": "f E 4 10 1.5 1.5; f E 10 10 1.5 1.5; f E 16 10 1.5 1.5",
    "menu": "M 4 6 L 16 6; M 4 10 L 16 10; M 4 14 L 16 14",
    "search": "E 8.6 8.6 5.2 5.2; M 12.5 12.5 L 17 17",
    "grid": "f R 3 3 6 6 1.2; f R 11 3 6 6 1.2; f R 3 11 6 6 1.2; f R 11 11 6 6 1.2",
    "bolt": "M 11 2.5 L 5 11 L 9.5 11 L 8.5 17.5 L 15 8.5 L 10.5 8.5 Z",
    "ingest": "M 10 2.8 L 10 11.6; M 6.3 8 L 10 11.7 L 13.7 8; M 3 12.5 L 3 17 L 17 17 L 17 12.5",
    "export": "M 10 12 L 10 3; M 6.3 6.6 L 10 2.9 L 13.7 6.6; M 3 11.5 L 3 17 L 17 17 L 17 11.5",
    "live": "f E 10 10 2.5 2.5; M 6 5.6 C 3.6 8 3.6 12 6 14.4; M 14 5.6 C 16.4 8 16.4 12 14 14.4",
    "copy_to": "M 2.5 16 L 2.5 4.5 L 8 4.5 L 9.8 6.7 L 17.5 6.7 L 17.5 16 Z; M 6.8 11.4 L 13 11.4; M 10.7 9 L 13.1 11.4 L 10.7 13.8",
    "cloud_up": "M 6 14.6 C 1.4 14.6 1.2 8.9 5.3 8.5 C 5.6 3.1 13.4 2.8 14.4 7.7 C 18.8 7.9 18.6 14.6 14 14.6; M 10 17.4 L 10 10.2; "
                "M 7.4 12.5 L 10 9.9 L 12.6 12.5",
    "tat": "E 10 10 3.2 3.2; f E 10 10 1.2 1.2; f M 10 1.6 L 12.8 5 L 7.2 5 Z; f M 10 18.4 L 7.2 15 L 12.8 15 Z",
    "ftp_in": "M 6 14.6 C 1.4 14.6 1.2 8.9 5.3 8.5 C 5.6 3.1 13.4 2.8 14.4 7.7 C 18.8 7.9 18.6 14.6 14 14.6; M 10 9.8 L 10 17; "
              "M 7.4 14.7 L 10 17.3 L 12.6 14.7",
    "tune": "M 3 6 L 17 6; M 3 14 L 17 14; f E 12.7 6 2.4 2.4; f E 7.3 14 2.4 2.4",
    "filter": "M 3 4 L 17 4 L 11.8 10.4 L 11.8 16.6 L 8.2 14.4 L 8.2 10.4 Z",
    "learn": "M 1.6 8 L 10 4.2 L 18.4 8 L 10 11.8 Z; M 5 9.8 L 5 14 C 7 16.2 13 16.2 15 14 L 15 9.8",
    "popout": "M 8.5 4.5 L 3.5 4.5 L 3.5 16.5 L 15.5 16.5 L 15.5 11.5; M 11.5 3 L 17 3 L 17 8.5; M 17 3 L 9.5 10.5",
    "dock": "M 8.5 4.5 L 3.5 4.5 L 3.5 16.5 L 15.5 16.5 L 15.5 11.5; M 15 10.5 L 9.5 10.5 L 9.5 5; M 17 3 L 9.5 10.5",
    "side": "R 2.5 3.5 15 13 1.6; M 12.2 3.5 L 12.2 16.5; M 6 7.6 L 8.4 10 L 6 12.4",
    "expand": "M 3 7.5 L 3 3 L 7.5 3; M 12.5 3 L 17 3 L 17 7.5; M 17 12.5 L 17 17 L 12.5 17; M 7.5 17 L 3 17 L 3 12.5",
    "chev_d": "M 5 7.7 L 10 12.7 L 15 7.7", "chev_r": "M 7.7 5 L 12.7 10 L 7.7 15", "chev_l": "M 12.3 5 L 7.3 10 L 12.3 15",
    "film": "R 2 5 16 10 1.4; M 7.3 5 L 7.3 15; M 12.7 5 L 12.7 15",
    "undo": "M 7 4 L 3.5 7.5 L 7 11; M 3.5 7.5 L 12 7.5 C 17.5 7.5 17.5 15.5 12 15.5 L 8 15.5",
    "spark": "f M 8 3 C 8.7 7.3 9.7 8.3 14 9 C 9.7 9.7 8.7 10.7 8 15 C 7.3 10.7 6.3 9.7 2 9 C 6.3 8.3 7.3 7.3 8 3 Z; "
             "f M 15 11.2 C 15.4 13.6 15.9 14.1 18.2 14.6 C 15.9 15.1 15.4 15.6 15 18 C 14.6 15.6 14.1 15.1 11.8 14.6 C 14.1 14.1 14.6 13.6 15 11.2 Z",
    "info": "E 10 10 7 7; M 10 9.4 L 10 14; f E 10 6.5 1 1",
    "palette": "M 10 2.8 C 0.6 2.8 0.6 17.2 10 17.2 C 12.6 17.2 10.2 13.6 12.6 13.2 C 15 12.8 17.4 13.6 17.4 9.4 C 17.4 5.4 14 2.8 10 2.8 Z; "
               "f E 6 9 1.1 1.1; f E 8.6 6 1.1 1.1; f E 12.6 6.2 1.1 1.1",
    "flag_on": "M 5 2.5 L 5 18; f M 5 3 L 16.5 3 L 13.4 7.5 L 16.5 12 L 5 12 Z",
    "clip": "M 4 3 L 4 11.5 L 14.5 11.5; M 11 8 L 14.5 11.5 L 11 15",
}


def _draw_shape(text, p, c):
    for part in text.split(";"):
        t = part.split()
        mode = t.pop(0) if t[0] in "fdw" else ""
        path, i = QPainterPath(), 0
        while i < len(t):
            op, n = t[i], {"M": 2, "L": 2, "C": 6, "Z": 0, "R": 5, "E": 4}[t[i]]
            v = [float(x) for x in t[i + 1:i + 1 + n]]
            i += n + 1
            if op == "M":
                path.moveTo(*v)
            elif op == "L":
                path.lineTo(*v)
            elif op == "C":
                path.cubicTo(*v)
            elif op == "R":
                path.addRoundedRect(QRectF(*v[:4]), v[4], v[4])
            elif op == "E":
                path.addEllipse(QPointF(*v[:2]), *v[2:])
            else:
                path.closeSubpath()
        if mode == "f":
            p.fillPath(path, QColor(c))
        else:
            p.setPen(QPen(QColor(c), 1.2, Qt.DashLine) if mode == "d" else _pen(c, 1.0 if mode == "w" else 1.35))
            p.drawPath(path)


def _pen(c, w=1.3):
    p = QPen(QColor(c), w)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def _draw(kind, p, s, c):
    k = s / 20.0
    p.scale(k, k)
    p.setPen(_pen(c, 1.35))
    p.setBrush(Qt.NoBrush)
    if kind in SHAPES:
        _draw_shape(SHAPES[kind], p, c)
    elif kind in _LETTERS:
        _draw_letters(kind, p, c)
    elif kind == "crop":                         # hai góc vuông lồng nhau + đường chéo
        p.drawPolyline([QPointF(5, 1.5), QPointF(5, 15), QPointF(18.5, 15)])
        p.drawPolyline([QPointF(1.5, 5), QPointF(15, 5), QPointF(15, 18.5)])
        p.setPen(_pen(c, 0.9))
        p.drawLine(QPointF(7.5, 12.5), QPointF(12.5, 7.5))
    elif kind == "heal":                       # băng dán chéo
        p.save()
        p.translate(10, 10)
        p.rotate(-45)
        path = QPainterPath()
        path.addRoundedRect(QRectF(-8.5, -3.6, 17, 7.2), 3.6, 3.6)
        p.drawPath(path)
        p.drawRect(QRectF(-3, -3.6, 6, 7.2))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c))
        for dx, dy in ((-1.3, -1.3), (1.3, -1.3), (-1.3, 1.3), (1.3, 1.3)):
            p.drawEllipse(QPointF(dx, dy), 0.55, 0.55)
        p.restore()
    elif kind == "redeye":                     # con mắt
        path = QPainterPath(QPointF(1.5, 10))
        path.quadTo(QPointF(10, 2), QPointF(18.5, 10))
        path.quadTo(QPointF(10, 18), QPointF(1.5, 10))
        p.drawPath(path)
        p.drawEllipse(QPointF(10, 10), 3.4, 3.4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(10, 10), 1.4, 1.4)
    elif kind == "mask":                       # vòng tròn nửa tô (masking)
        p.drawEllipse(QPointF(10, 10), 7.5, 7.5)
        path = QPainterPath(QPointF(10, 2.5))
        path.arcTo(QRectF(2.5, 2.5, 15, 15), 90, 180)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c))
        p.drawPath(path)
    elif kind == "loupe":                      # khung ảnh đơn
        p.drawRoundedRect(QRectF(2.5, 4, 15, 12), 1.5, 1.5)
        p.drawPolyline([QPointF(4.5, 14), QPointF(8.5, 9.5), QPointF(11, 12), QPointF(13, 10.5), QPointF(15.5, 14)])
    elif kind == "before_after":               # Y | Y
        p.drawRoundedRect(QRectF(1.5, 4, 17, 12), 1.5, 1.5)
        p.drawLine(QPointF(10, 4), QPointF(10, 16))
        for x0 in (3.5, 11.8):
            p.drawLine(QPointF(x0, 7), QPointF(x0 + 2.35, 10))
            p.drawLine(QPointF(x0 + 4.7, 7), QPointF(x0 + 2.35, 10))
            p.drawLine(QPointF(x0 + 2.35, 10), QPointF(x0 + 2.35, 13.5))
    elif kind == "flag":
        p.drawLine(QPointF(5, 2.5), QPointF(5, 18))
        path = QPainterPath(QPointF(5, 3.5))
        path.lineTo(QPointF(16, 3.5))
        path.lineTo(QPointF(13, 7.5))
        path.lineTo(QPointF(16, 11.5))
        path.lineTo(QPointF(5, 11.5))
        p.drawPath(path)
    elif kind == "reject":
        p.drawLine(QPointF(5, 2.5), QPointF(5, 18))
        p.drawRect(QRectF(5, 3.5, 11, 8))
        p.drawLine(QPointF(8.5, 5.5), QPointF(12.5, 9.5))
        p.drawLine(QPointF(12.5, 5.5), QPointF(8.5, 9.5))
    elif kind == "gear":
        pts = []
        for i in range(32):                        # 8 răng: mỗi răng 4 điểm
            r = 7.4 if i % 4 in (0, 1) else 5.4
            a = (i + (.25 if i % 2 else -.25)) * math.pi / 16 - math.pi / 32
            pts.append(QPointF(10 + r * math.cos(a), 10 + r * math.sin(a)))
        p.drawPolygon(QPolygonF(pts))
        p.drawEllipse(QPointF(10, 10), 2.3, 2.3)
    elif kind == "star":
        pts = []
        for i in range(10):
            r = 8 if i % 2 == 0 else 3.5
            a = -math.pi / 2 + i * math.pi / 5
            pts.append(QPointF(10 + r * math.cos(a), 10.6 + r * math.sin(a)))
        p.setBrush(QColor(c))
        p.drawPolygon(QPolygonF(pts))
    elif kind == "plus":
        p.drawLine(QPointF(10, 4), QPointF(10, 16))
        p.drawLine(QPointF(4, 10), QPointF(16, 10))
    elif kind == "close":
        p.drawLine(QPointF(5, 5), QPointF(15, 15))
        p.drawLine(QPointF(15, 5), QPointF(5, 15))
    # ---- công cụ module Edit (kiểu Photoshop)
    elif kind == "move":
        for (x0, y0, x1, y1) in ((10, 2, 10, 18), (2, 10, 18, 10)):
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        for tip in (((10, 2), (7.5, 4.8), (12.5, 4.8)), ((10, 18), (7.5, 15.2), (12.5, 15.2)),
                    ((2, 10), (4.8, 7.5), (4.8, 12.5)), ((18, 10), (15.2, 7.5), (15.2, 12.5))):
            p.drawPolyline([QPointF(*tip[1]), QPointF(*tip[0]), QPointF(*tip[2])])
    elif kind == "marquee":
        p.setPen(QPen(QColor(c), 1.4, Qt.DashLine))
        p.drawRect(QRectF(3, 4, 14, 12))
    elif kind == "ellipse":
        p.setPen(QPen(QColor(c), 1.4, Qt.DashLine))
        p.drawEllipse(QRectF(2.5, 4, 15, 12))
    elif kind == "lasso":
        path = QPainterPath(QPointF(6, 15))
        path.cubicTo(QPointF(-1, 10), QPointF(4, 2), QPointF(11, 3))
        path.cubicTo(QPointF(19, 4), QPointF(19, 12), QPointF(11, 13))
        path.cubicTo(QPointF(7, 13.5), QPointF(6, 15), QPointF(7.5, 18))
        p.drawPath(path)
    elif kind == "wand":
        p.drawLine(QPointF(3, 17), QPointF(12, 8))
        for a_, b_ in (((14, 2), (14, 5)), ((14, 8), (14, 11)), ((10, 6), (11.5, 6)), ((16.5, 6), (18, 6)),
                       ((11, 3), (12, 4)), ((16, 8), (17, 9)), ((17, 3), (16, 4))):
            p.drawLine(QPointF(*a_), QPointF(*b_))
    elif kind == "crop_tool":
        p.drawPolyline([QPointF(5, 1.5), QPointF(5, 15), QPointF(18.5, 15)])
        p.drawPolyline([QPointF(1.5, 5), QPointF(15, 5), QPointF(15, 18.5)])
    elif kind == "eyedropper":
        p.drawLine(QPointF(3, 17), QPointF(11, 9))
        path = QPainterPath()
        path.addRoundedRect(QRectF(-2, -3.2, 8, 6.4), 2.5, 2.5)
        p.save()
        p.translate(14, 6)
        p.rotate(-45)
        p.drawPath(path)
        p.restore()
        p.drawLine(QPointF(9.5, 7.5), QPointF(12.5, 10.5))
    elif kind == "brush":
        path = QPainterPath(QPointF(17, 3))
        path.lineTo(QPointF(9, 12))
        path.lineTo(QPointF(8, 11))
        path.lineTo(QPointF(16, 2))
        path.closeSubpath()
        p.drawPath(path)
        tip = QPainterPath(QPointF(8, 11))
        tip.cubicTo(QPointF(4, 10), QPointF(3, 14), QPointF(2.5, 17.5))
        tip.cubicTo(QPointF(6, 17), QPointF(9.5, 16), QPointF(9, 12))
        p.setBrush(QColor(c))
        p.drawPath(tip)
    elif kind == "clone":
        p.drawRoundedRect(QRectF(4, 13, 12, 4), 1, 1)
        p.drawLine(QPointF(10, 13), QPointF(10, 8))
        p.drawEllipse(QPointF(10, 5.5), 3, 2.6)
        p.drawLine(QPointF(3, 18.5), QPointF(17, 18.5))
    elif kind == "eraser":
        p.save()
        p.translate(10, 10)
        p.rotate(-40)
        p.drawRoundedRect(QRectF(-7.5, -3.5, 15, 7), 1.5, 1.5)
        p.drawLine(QPointF(-1.5, -3.5), QPointF(-1.5, 3.5))
        p.restore()
    elif kind == "gradient":
        g = QLinearGradient(3, 0, 17, 0)
        g.setColorAt(0, QColor(c))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(g))
        p.drawRect(QRectF(3, 4, 14, 12))
    elif kind == "bucket":
        p.save()
        p.translate(9, 11)
        p.rotate(-35)
        p.drawRoundedRect(QRectF(-5, -4.5, 10, 9), 1.5, 1.5)
        p.restore()
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(16.5, 15), 1.6, 2.2)
    elif kind == "text_tool":
        f = QFont()
        f.setPixelSize(17)
        f.setFamily("Times New Roman")
        p.setFont(f)
        p.drawText(QRectF(0, 0, 20, 20), Qt.AlignCenter, "T")
    elif kind == "shape":
        p.drawRoundedRect(QRectF(3, 5, 14, 10), 1.5, 1.5)
    elif kind == "hand":
        path = QPainterPath(QPointF(6, 18))
        path.lineTo(QPointF(4, 12))
        path.lineTo(QPointF(3.5, 9.5))
        path.lineTo(QPointF(5.5, 9.5))
        path.lineTo(QPointF(7, 12))
        path.lineTo(QPointF(7, 3.5))
        path.lineTo(QPointF(9, 3.5))
        path.lineTo(QPointF(9, 9))
        path.lineTo(QPointF(9, 2.5))
        path.lineTo(QPointF(11, 2.5))
        path.lineTo(QPointF(11, 9))
        path.lineTo(QPointF(11, 3.5))
        path.lineTo(QPointF(13, 3.5))
        path.lineTo(QPointF(13, 9.5))
        path.lineTo(QPointF(13, 5.5))
        path.lineTo(QPointF(15, 5.5))
        path.lineTo(QPointF(15, 13))
        path.lineTo(QPointF(13.5, 18))
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "zoom":
        p.drawEllipse(QPointF(8.5, 8.5), 5.5, 5.5)
        p.setPen(_pen(c, 2.2))
        p.drawLine(QPointF(12.6, 12.6), QPointF(17.5, 17.5))
    elif kind == "person":
        p.drawEllipse(QPointF(10, 6), 3.4, 3.4)
        path = QPainterPath(QPointF(3.5, 18))
        path.cubicTo(QPointF(3.5, 11), QPointF(16.5, 11), QPointF(16.5, 18))
        p.drawPath(path)
        p.setPen(QPen(QColor(c), 1, Qt.DashLine))
        p.drawRoundedRect(QRectF(1, 1, 18, 18), 3, 3)
    elif kind == "row":
        p.setPen(QPen(QColor(c), 1.4, Qt.DashLine))
        p.drawLine(QPointF(2, 8.5), QPointF(18, 8.5))
        p.drawLine(QPointF(2, 11.5), QPointF(18, 11.5))
    elif kind == "col":
        p.setPen(QPen(QColor(c), 1.4, Qt.DashLine))
        p.drawLine(QPointF(8.5, 2), QPointF(8.5, 18))
        p.drawLine(QPointF(11.5, 2), QPointF(11.5, 18))
    elif kind == "polylasso":
        p.drawPolyline([QPointF(6, 14), QPointF(3, 6), QPointF(11, 2.5), QPointF(17.5, 7), QPointF(13, 13), QPointF(6, 14), QPointF(8, 18)])
    elif kind == "maglasso":                   # lasso + nam châm
        p.drawPolyline([QPointF(4, 11), QPointF(3, 5), QPointF(11, 2.5), QPointF(17, 6.5)])
        path = QPainterPath(QPointF(8, 17.5))
        path.lineTo(QPointF(8, 12.5))
        path.cubicTo(QPointF(8, 8), QPointF(16, 8), QPointF(16, 12.5))
        path.lineTo(QPointF(16, 17.5))
        p.setPen(_pen(c, 2.2))
        p.drawPath(path)
    elif kind == "object":
        p.setPen(QPen(QColor(c), 1.2, Qt.DashLine))
        p.drawRect(QRectF(2, 2, 16, 16))
        p.setPen(_pen(c, 1.4))
        p.drawEllipse(QPointF(10, 8), 2.6, 2.6)
        path = QPainterPath(QPointF(5.5, 15.5))
        path.cubicTo(QPointF(6, 10.5), QPointF(14, 10.5), QPointF(14.5, 15.5))
        p.drawPath(path)
    elif kind == "quicksel":
        p.setPen(QPen(QColor(c), 1.3, Qt.DashLine))
        p.drawEllipse(QRectF(1.5, 8, 10, 10))
        p.setPen(_pen(c, 2.2))
        p.drawLine(QPointF(9, 10.5), QPointF(17, 2.5))
    elif kind == "pcrop":
        p.drawPolygon(QPolygonF([QPointF(5, 4), QPointF(15, 2), QPointF(18, 17), QPointF(2, 15)]))
        p.setPen(_pen(c, 1))
        p.drawLine(QPointF(10, 3), QPointF(10, 16))
        p.drawLine(QPointF(3.5, 9.5), QPointF(16.5, 9.5))
    elif kind == "ruler":
        p.save()
        p.translate(10, 10)
        p.rotate(-45)
        p.drawRect(QRectF(-8.5, -3, 17, 6))
        for x in (-5.5, -2.5, 0.5, 3.5, 6):
            p.drawLine(QPointF(x, -3), QPointF(x, -0.5))
        p.restore()
    elif kind == "spot":                       # băng dán + chấm
        _draw("heal", p, 20, c)
        p.setPen(QPen(QColor(c), 1.2, Qt.DotLine))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(15.5, 15), 3.4, 3.4)
    elif kind == "patch":
        path = QPainterPath(QPointF(4, 5))
        path.lineTo(QPointF(8, 3))
        path.cubicTo(QPointF(9, 5), QPointF(11, 5), QPointF(12, 3))
        path.lineTo(QPointF(16, 5))
        path.lineTo(QPointF(16.5, 16))
        path.lineTo(QPointF(3.5, 16))
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "camove":
        p.drawEllipse(QRectF(2, 6, 8, 8))
        p.drawLine(QPointF(12, 10), QPointF(18, 10))
        p.drawPolyline([QPointF(15.5, 7.5), QPointF(18, 10), QPointF(15.5, 12.5)])
    elif kind == "pencil":
        p.save()
        p.translate(10, 10)
        p.rotate(-45)
        p.drawPolygon(QPolygonF([QPointF(-8.5, 0), QPointF(-5, -2.4), QPointF(8, -2.4), QPointF(8, 2.4), QPointF(-5, 2.4)]))
        p.restore()
    elif kind == "replace":
        _draw("brush", p, 20, c)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(10, 10, 8, 8), -30 * 16, 230 * 16)
    elif kind == "history":
        p.drawArc(QRectF(3, 3, 14, 14), -60 * 16, 290 * 16)
        p.drawPolyline([QPointF(3, 3.5), QPointF(4, 7.5), QPointF(8, 6.5)])
        p.drawPolyline([QPointF(10, 6), QPointF(10, 10.5), QPointF(13, 12)])
    elif kind == "bgeraser":
        _draw("eraser", p, 20, c)
        p.setPen(QPen(QColor(c), 1.2, Qt.DotLine))
        p.drawLine(QPointF(3, 18), QPointF(17, 18))
    elif kind == "magiceraser":
        _draw("eraser", p, 20, c)
        p.setPen(_pen(c, 1.2))
        for a_, b_ in (((16, 13), (16, 18)), ((13.5, 15.5), (18.5, 15.5))):
            p.drawLine(QPointF(*a_), QPointF(*b_))
    elif kind == "blurt":
        path = QPainterPath(QPointF(10, 2.5))
        path.cubicTo(QPointF(14, 8), QPointF(16, 10), QPointF(16, 13))
        path.cubicTo(QPointF(16, 19.5), QPointF(4, 19.5), QPointF(4, 13))
        path.cubicTo(QPointF(4, 10), QPointF(6, 8), QPointF(10, 2.5))
        p.drawPath(path)
    elif kind == "sharpt":
        p.drawPolygon(QPolygonF([QPointF(10, 2.5), QPointF(16, 17), QPointF(4, 17)]))
    elif kind == "smudge":
        path = QPainterPath(QPointF(3, 17))
        path.cubicTo(QPointF(5, 8), QPointF(9, 14), QPointF(11, 8))
        path.cubicTo(QPointF(12, 4), QPointF(16, 2), QPointF(17, 6))
        path.cubicTo(QPointF(17.5, 10), QPointF(12, 13), QPointF(10, 17))
        p.drawPath(path)
    elif kind == "dodge":
        p.drawEllipse(QPointF(12, 7), 4.8, 4.8)
        p.setPen(_pen(c, 2.2))
        p.drawLine(QPointF(8.4, 10.8), QPointF(3, 17))
    elif kind == "burn":
        path = QPainterPath(QPointF(4, 11))
        path.cubicTo(QPointF(4, 5), QPointF(10, 6), QPointF(11, 2.5))
        path.cubicTo(QPointF(16, 5), QPointF(17, 11), QPointF(15, 14))
        path.cubicTo(QPointF(12, 18.5), QPointF(4, 17), QPointF(4, 11))
        p.setBrush(QColor(c))
        p.drawPath(path)
    elif kind == "sponge":
        p.drawRoundedRect(QRectF(2.5, 6, 15, 10), 4, 4)
        p.setBrush(QColor(c))
        for q in ((6, 10), (10, 12.5), (13.5, 9.5), (9.5, 8.7)):
            p.drawEllipse(QPointF(*q), 0.9, 0.9)
    elif kind == "pen":
        p.drawPolygon(QPolygonF([QPointF(3, 17), QPointF(6, 8), QPointF(12, 5), QPointF(15, 8), QPointF(12, 14)]))
        p.drawLine(QPointF(3, 17), QPointF(9, 11))
        p.drawLine(QPointF(13, 3), QPointF(17, 7))
    elif kind == "quickmask":
        p.drawRect(QRectF(2.5, 4, 15, 12))
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(10, 10), 3.6, 3.6)
    elif kind == "screen":
        p.drawRect(QRectF(2.5, 4, 15, 11))
        p.drawLine(QPointF(7, 18), QPointF(13, 18))
    elif kind == "adjust":                     # vòng tròn nửa đặc
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.setBrush(QColor(c))
        p.drawPie(QRectF(3, 3, 14, 14), 90 * 16, 180 * 16)


_LETTERS = {"bold": ("B", True, False, 15), "italic": ("I", False, True, 15), "fx": ("fx", False, True, 14)}


def _draw_letters(kind, p, c):
    t, bold, italic, px = _LETTERS[kind]
    f = QFont("Georgia")
    f.setStyleHint(QFont.Serif)
    f.setPixelSize(px)
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(QColor(c))
    p.drawText(QRectF(0, 0, 20, 19), Qt.AlignCenter, t)


@cache
def icon(kind, size=18, color="#bdbdbd", on="#ffffff"):
    """QIcon vẽ tay; trạng thái bật / rê chuột dùng màu sáng hơn."""
    ic = QIcon()
    for color_, states in ((color, ((QIcon.Normal, QIcon.Off),)),
                           (on, ((QIcon.Active, QIcon.Off), (QIcon.Normal, QIcon.On), (QIcon.Active, QIcon.On))),
                           ("#5a5a5a", ((QIcon.Disabled, QIcon.Off),))):
        for scale in (1, 2):
            pm = QPixmap(size * scale, size * scale)
            pm.setDevicePixelRatio(scale)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            _draw(kind, p, size, color_)
            p.end()
            for mode, state in states:
                ic.addPixmap(pm, mode, state)
    return ic


__all__ = ["icon"]
