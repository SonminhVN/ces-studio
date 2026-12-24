"""Các thành phần giao diện: model lưới ảnh, delegate vẽ ô thumbnail, khung preview có crop."""
from __future__ import annotations

import os
from collections import OrderedDict
from datetime import datetime

import cv2
import numpy as np
from PySide6.QtCore import (QAbstractListModel, QEasingCurve, QModelIndex, QObject, QPointF, QRectF, QRunnable, QSize,
                            QVariantAnimation,
                            QSortFilterProxyModel, Qt, QThreadPool, Signal, QEvent, QRect)
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate, QWidget

from autoedit import host
from autoedit.library import cull
from autoedit.engine import develop, fastjpeg, flicker, native
from autoedit.library.catalog import COLORS, Item
from autoedit.engine.core import fast_load
from autoedit.ui.common import theme
from autoedit.ui.common.icons import icon

THUMB_LOAD = 256
ItemRole = Qt.UserRole + 1


def u8_to_qimage(a):
    """Mảng uint8 RGB -> QImage đúng định dạng của màn hình (32 bit). Gọi ở luồng nền thì QPixmap.fromImage ở
    luồng giao diện không còn phải đổi định dạng (ảnh 2560 px: 73 ms -> 0,01 ms trên máy đo)."""
    b = cv2.cvtColor(a, cv2.COLOR_RGB2BGRA)
    h, w = b.shape[:2]
    return QImage(b.data, w, h, w * 4, QImage.Format_RGB32).copy()


def pil_to_qimage(im):
    return u8_to_qimage(np.asarray(im.convert("RGB")))


def rgb_to_qimage(rgb):
    """Ảnh float 0..1 -> QImage đúng định dạng của màn hình; Rust ghi thẳng vào bộ nhớ của QImage, không qua bản sao nào."""
    h, w = rgb.shape[:2]
    img = QImage(w, h, QImage.Format_RGB32)
    if native.screen(rgb, np.frombuffer(img.bits(), np.uint8).reshape(h, img.bytesPerLine())):
        return img
    """Mảng float 0..1 (h, w, 3) -> QImage."""
    return u8_to_qimage((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))


# ------------------------------------------------------------------ nạp ảnh nền

class _Sig(QObject):
    done = Signal(str, object, object)   # key, QImage, extra


class LoadTask(QRunnable):
    def __init__(self, key, path, side, sig, fn=None):
        super().__init__()
        self.key, self.path, self.side, self.sig, self.fn = key, path, side, sig, fn

    def run(self):
        try:
            if self.fn:
                qimg, extra = self.fn()
            else:
                im = fast_load(self.path, self.side)
                if self.side:
                    im.thumbnail((self.side, self.side))
                qimg, extra = pil_to_qimage(im), None
        except Exception as e:  # noqa: BLE001
            qimg, extra = None, str(e)
        self.sig.done.emit(self.key, qimg, extra)


class ThumbCache(QObject):
    """Thumbnail kiểu Photo Mechanic: hiện ngay ảnh EXIF nhúng (vài ms), rồi mới lấy bản nét hơn
    (ảnh xem trước nhúng, hoặc DCT thu nhỏ từ ảnh gốc) nếu ô hiển thị lớn hơn ảnh nhúng."""
    ready = Signal(str)

    def __init__(self, limit=3000):
        super().__init__()
        self.cache: OrderedDict[str, QPixmap] = OrderedDict()
        self.hq: set[str] = set()          # đã có bản nét
        self.loading: set[str] = set()
        self.failed: set[str] = set()
        self.limit = limit
        self.display = 180                 # cỡ ô hiện tại (px)
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, min(8, (os.cpu_count() or 4) - 1)))
        self.sig = _Sig()
        self.sig.done.connect(self._done)
        self.scaled_cache: OrderedDict = OrderedDict()   # thumbnail đã thu nhỏ đúng cỡ ô (vẽ nhanh khi cuộn)
        self.edited = None                 # EditedThumbs: ảnh nhỏ theo thiết lập đã chỉnh

    def look(self, it, cropped=False):
        """Ảnh nhỏ để vẽ một ô: bản đã chỉnh nếu có, không thì ảnh gốc."""
        done = self.edited.get(it, cropped) if self.edited else None
        return done if done is not None else self.get(it.path)

    def scaled(self, pm, w, h, dpr=1.0):
        """pm thu nhỏ sẵn về w x h (điểm ảnh logic) — làm 1 lần rồi lưu lại, không phải nội suy mỗi lần vẽ."""
        W, H = max(1, round(w * dpr)), max(1, round(h * dpr))
        key = (pm.cacheKey(), W, H)
        s = self.scaled_cache.get(key)
        if s is None:
            s = pm.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            s.setDevicePixelRatio(dpr)
            self.scaled_cache[key] = s
            while len(self.scaled_cache) > 900:
                self.scaled_cache.popitem(last=False)
        else:
            self.scaled_cache.move_to_end(key)
        return s

    def _need_hq(self, pm):
        return max(pm.width(), pm.height()) < self.display * 0.95

    def get(self, path):
        pm = self.cache.get(path)
        if pm is not None:
            self.cache.move_to_end(path)
            if path not in self.hq and path not in self.loading and self._need_hq(pm):
                self.loading.add(path)
                self.pool.start(LoadTask("hq|" + path, path, None, self.sig, fn=lambda p=path: self._sharp(p)))
            return pm
        if path not in self.loading and path not in self.failed:
            self.loading.add(path)
            self.pool.start(LoadTask("fast|" + path, path, None, self.sig, fn=lambda p=path: self._fast(p)))
        return None

    def _fast(self, path):
        im = fastjpeg.embedded_thumb(path)
        if im is not None:
            return pil_to_qimage(im), "embedded"
        return self._sharp(path)

    @staticmethod
    def _sharp(path):
        return pil_to_qimage(fastjpeg.sharp_thumb(path, THUMB_LOAD)), "hq"

    def invalidate(self, path):
        self.cache.pop(path, None)
        self.hq.discard(path)
        self.failed.discard(path)
        if self.edited:
            self.edited.forget(path)

    def _done(self, key, qimg, extra):
        kind, path = key.split("|", 1)
        self.loading.discard(path)
        if qimg is None:
            if path not in self.cache:
                self.failed.add(path)
            return
        if kind == "hq" or extra == "hq":
            self.hq.add(path)
        self.cache[path] = QPixmap.fromImage(qimg)
        self.cache.move_to_end(path)
        while len(self.cache) > self.limit:
            old, _ = self.cache.popitem(last=False)
            self.hq.discard(old)
        self.ready.emit(path)


# ------------------------------------------------------------------ model

class PhotoModel(QAbstractListModel):
    """Danh sách ảnh theo thứ tự ingest (chỉ thêm vào cuối, không xê dịch hàng)."""

    def __init__(self):
        super().__init__()
        self.items: list[Item] = []
        self.row_of: dict[str, int] = {}
        self.tips = True                 # Cài đặt: hiện thông tin ảnh khi rê chuột

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        it = self.items[index.row()]
        if role == ItemRole:
            return it
        if role == Qt.DisplayRole:
            return it.name
        if role == Qt.ToolTipRole and self.tips:
            t = datetime.fromtimestamp(it.capture).strftime("%H:%M:%S.%f")[:-4] if it.capture else ""
            lines = [it.name, f"{it.camera}  {t}  {it.width}x{it.height}"]
            if (it.extra.get("iptc") or {}).get("caption"):
                lines.append("Caption: " + it.extra["iptc"]["caption"])
            if it.analysis:
                lines.append(f"{cull.describe(it.analysis)}   Điểm: {it.score}")
            if it.rejected:
                lines.append("LOẠI: " + (it.cull_reason if it.auto_reject else "thủ công"))
            if it.extra.get("group_n"):
                lines.append(f"Nhóm ảnh lặp: {it.extra['group_n']} ảnh" +
                             (" — ảnh tốt nhất (được giữ)" if it.extra.get("group_best") else ""))
            if it.export_path:
                lines.append("Đã xuất: " + it.export_path)
            if it.ftp:
                lines.append("FTP: " + it.ftp + (" " + it.message if it.message else ""))
            elif it.message:
                lines.append(it.message)
            return "\n".join(lines)
        return None

    def set_items(self, items):
        self.beginResetModel()
        self.items = list(items)
        self.row_of = {it.path: i for i, it in enumerate(self.items)}
        self.endResetModel()

    def append(self, items):
        if not items:
            return
        n = len(self.items)
        self.beginInsertRows(QModelIndex(), n, n + len(items) - 1)
        for i, it in enumerate(items):
            self.items.append(it)
            self.row_of[it.path] = n + i
        self.endInsertRows()

    def changed(self, path):
        r = self.row_of.get(path)
        if r is not None:
            idx = self.index(r)
            self.dataChanged.emit(idx, idx)


class FilterProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.show = "all"
        self.min_rating = 0
        self.color = -1
        self.ratings: set = set()      # lọc theo sao kiểu Photo Mechanic (rỗng = tất cả)
        self.colors: set = set()       # lọc theo nhãn màu (rỗng = tất cả)
        self.stacks_on = True          # gộp stack ảnh trùng (chỉ hiện ảnh đầu stack khi gộp)
        self.expanded: set = set()     # stack đang mở (khoá nhóm)
        self.subfolder = None          # tab phiên làm việc: chỉ ảnh trong thư mục con này ("" = thư mục gốc)
        self.flag_filter: set = set()  # lọc theo cờ: tag / none / reject (rỗng = tất cả). Không đặt tên "flags": trùng hàm Qt
        self.reverse = False
        self.text = ""
        self.sort_key = "capture"
        self.pinned = None             # ảnh đang xem: vẫn hiện dù việc nền vừa làm nó không còn hợp bộ lọc / stack
        self.holding = False
        self.off = False               # Ctrl+L: tạm bỏ qua mọi điều kiện lọc bên dưới (trừ tab phiên và stack)
        self.setDynamicSortFilter(True)

    def set_filter(self, **kw):
        if not self.holding:           # người dùng tự đổi bộ lọc
            self.pinned = None
        for k, v in kw.items():
            setattr(self, k, v)
        self.invalidate()
        if "sort_key" in kw:
            self.sort(0)

    def filterAcceptsRow(self, row, parent):
        it: Item = self.sourceModel().items[row]
        return it is self.pinned or self.accepts(it)

    def accepts(self, it):
        """Ảnh có qua bộ lọc của lưới không: chữ trong tên và caption, cờ, sao, màu, stack đang gộp."""
        if self.subfolder is not None and (it.name.split(os.sep)[0] if os.sep in it.name else "") != self.subfolder:
            return False
        s = "all" if self.off else self.show
        if (self.stacks_on and s != "groups" and it.extra.get("group_n") and not it.extra.get("stack_top")
                and it.extra.get("group") not in self.expanded):
            return False                       # ảnh trong stack đang gộp: chỉ hiện ảnh đầu
        if self.off:
            return True
        if s == "quick" and not it.extra.get("quick"):
            return False
        if s.startswith("col:") and s[4:] not in it.extra.get("cols", ()):
            return False
        if s == "tagged" and not it.tag:
            return False
        if s == "untagged" and it.tag:
            return False
        if s == "good" and it.rejected:
            return False
        if s == "rejected" and not it.rejected:
            return False
        if s == "groups" and not it.extra.get("group_n"):
            return False
        if s == "flicker" and not flicker.flagged(it):
            return False
        if s == "exported" and not it.export_path:
            return False
        if s == "notexported" and it.export_path:
            return False
        if s == "error" and it.status != "error" and it.ftp != "error":
            return False
        if it.rating < self.min_rating:
            return False
        if self.ratings and it.rating not in self.ratings:
            return False
        if self.colors and (it.color or 0) not in self.colors:
            return False
        if self.flag_filter and ("reject" if it.rejected else "tag" if it.tag else "none") not in self.flag_filter:
            return False
        if self.color >= 0 and it.color != self.color:
            return False
        if self.text:
            t, info = self.text.lower(), it.extra.get("iptc") or {}
            if t not in it.name.lower() and not any(t in v.lower() for v in info.values()):
                return False
        return True

    def lessThan(self, left, right):
        items = self.sourceModel().items
        a, b = items[left.row()], items[right.row()]
        if self.reverse:
            a, b = b, a
        if self.sort_key == "name":
            return (a.name.lower(), a.seq) < (b.name.lower(), b.seq)
        if self.sort_key == "ingest":
            return a.seq < b.seq
        if self.sort_key == "score":
            return (-(a.score or -999), a.seq) < (-(b.score or -999), b.seq)
        # stack: các ảnh cùng stack đứng liền nhau tại vị trí ảnh đầu stack, ảnh đầu (tốt nhất) trước
        ka = (a.extra.get("stack_t", a.capture) if a.extra.get("group_n") else a.capture, a.extra.get("group") or "",
              a.extra.get("stack_i", 0), a.capture, a.name)
        kb = (b.extra.get("stack_t", b.capture) if b.extra.get("group_n") else b.capture, b.extra.get("group") or "",
              b.extra.get("stack_i", 0), b.capture, b.name)
        return ka < kb


# ------------------------------------------------------------------ delegate (ô thumbnail)

class ThumbDelegate(QStyledItemDelegate):
    """Ô ảnh tối kiểu Lightroom Classic.
    style="grid": ô lưới mở rộng (Expanded Cells) của tab Culling — số thứ tự, tên, giờ / độ nét, huy hiệu,
                  cờ (nhấp để Tag) + sao + nhãn màu ở đáy.
    style="film": ô filmstrip gọn (Develop, Edit, cửa sổ xem lớn) — cờ góc trái, sao ở đáy."""

    def __init__(self, thumbs: ThumbCache, on_toggle_tag, parent=None, style="grid"):
        super().__init__(parent)
        self.on_stack = None                     # nhấp nhãn stack -> mở / gộp
        self.is_expanded = lambda key: False
        self._stack_hit = {}
        self.style = style
        self.badges = self.stars = True          # filmstrip: dấu đã chỉnh / crop / stack, sao (Cài đặt > Giao diện)
        self.thumbs = thumbs
        self.on_toggle_tag = on_toggle_tag
        self.size = 180
        self.f_small = QFont()
        self.f_small.setPointSizeF(host.pt(8))
        self.f_name = QFont()
        self.f_name.setPointSizeF(host.pt(8))
        self.f_name.setBold(True)
        self.f_badge = QFont()
        self.f_badge.setPointSizeF(host.pt(7))
        self.f_badge.setBold(True)

    def sizeHint(self, option, index):
        if self.style == "film":
            return QSize(int(self.size * 1.32) + 8, self.size + 26)
        return QSize(self.size + 22, self.size + self.G_TOP + self.G_BOT + 12)

    def tag_rect(self, r: QRect):
        """Vùng cờ Tag (nhấp để bật/tắt) trong ô r = option.rect thu vào 3 px."""
        if self.style == "film":
            return QRect(r.left() + 4, r.top() + 4, 14, 14)
        return QRect(r.left() + 6, r.bottom() - self.G_BOT + 2, 16, 16)

    def _draw_thumb(self, p, pm, area, dim=False, shadow=False):
        """Vẽ thumbnail giữa vùng area bằng bản đã thu nhỏ sẵn (cache), toạ độ nguyên -> không nội suy khi cuộn."""
        sz = pm.size().scaled(area.size().toSize(), Qt.KeepAspectRatio)
        w, h = max(1, sz.width()), max(1, sz.height())
        x = int(round(area.center().x() - w / 2))
        y = int(round(area.center().y() - h / 2))
        dev = p.device()
        dpr = dev.devicePixelRatioF() if dev is not None else 1.0
        spm = self.thumbs.scaled(pm, w, h, dpr)
        if shadow:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 70))
            p.drawRect(QRectF(x + 1, y + 2, w + 1, h + 1))
        if dim:
            p.setOpacity(0.35)
        p.drawPixmap(x, y, spm)
        p.setOpacity(1.0)
        return QRectF(x, y, w, h)

    def _paint_film(self, p: QPainter, option, it):
        """Ô filmstrip kiểu Lightroom Classic: ô xám bo góc, chọn = ô sáng hơn viền trắng mảnh,
        cờ / sao / dấu đã chỉnh nhỏ nằm trên khung ô."""
        r = QRectF(option.rect.adjusted(3, 3, -3, -3))
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        focus = bool(option.state & QStyle.State_HasFocus)
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        bg = QColor("#8a8a8a" if (selected and focus) else "#6a6a6a" if selected else
                    "#3d3d3d" if hover else "#303030")
        p.setPen(QPen(QColor("#141414"), 1))
        p.setBrush(bg)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
        if selected:
            p.setPen(QPen(QColor(255, 255, 255, 70 if focus else 35), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), 2.5, 2.5)
        area = r.adjusted(8, 18, -8, -10)
        pm = self.thumbs.look(it, cropped=True)
        if pm is not None:
            tr = self._draw_thumb(p, pm, area, it.rejected)
            p.setPen(QPen(QColor(0, 0, 0, 160), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(tr.adjusted(-0.5, -0.5, 0.5, 0.5))
        else:
            p.fillRect(area.adjusted(12, 8, -12, -8), QColor("#3a3a3a"))
        ink = QColor("#1c1c1c") if selected else QColor("#c8c8c8")
        dim = QColor(0, 0, 0, 90) if selected else QColor(255, 255, 255, 45)
        # cờ (Tag = Pick, Loại = Reject) góc trái trên — nhấp để bật/tắt Tag
        tg = QRectF(self.tag_rect(option.rect.adjusted(3, 3, -3, -3)))
        flag = QColor("#f0f0f0") if it.tag else (QColor("#e05050") if it.rejected else dim)
        if selected and it.tag:
            flag = QColor("#111111")
        p.setPen(QPen(flag, 1.2))
        p.drawLine(QPointF(tg.left() + 3, tg.top() + 1.5), QPointF(tg.left() + 3, tg.bottom() - 1))
        flagp = QPainterPath(QPointF(tg.left() + 3, tg.top() + 2))
        flagp.lineTo(QPointF(tg.right() - 2, tg.top() + 2))
        flagp.lineTo(QPointF(tg.right() - 4, tg.top() + 5))
        flagp.lineTo(QPointF(tg.right() - 2, tg.top() + 8))
        flagp.lineTo(QPointF(tg.left() + 3, tg.top() + 8))
        flagp.closeSubpath()
        if it.tag or it.rejected:
            p.setBrush(flag)
        else:
            p.setBrush(Qt.NoBrush)
        p.drawPath(flagp)
        # nhãn màu: chấm tròn nhỏ góc phải trên
        col = COLORS.get(it.color)
        x_right = r.right() - 7
        if col:
            p.setPen(QPen(QColor(0, 0, 0, 120), 0.8))
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x_right - 3, r.top() + 9), 4, 4)
            x_right -= 12
        if it.extra.get("quick"):          # Quick Collection: vòng tròn như LrC
            p.setPen(QPen(ink, 1.3))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x_right - 3, r.top() + 9), 3.2, 3.2)
            x_right -= 12
        # dấu đã chỉnh (±) như LrC
        p.setFont(self.f_badge)
        if self.badges and it.edit and develop.is_edited(it.edit):
            p.setPen(ink)
            p.drawText(QRectF(x_right - 12, r.top() + 2, 12, 14), Qt.AlignCenter, "±")
            x_right -= 14
        if self.badges and it.crop:
            p.setPen(ink)
            p.drawText(QRectF(x_right - 12, r.top() + 2, 12, 14), Qt.AlignCenter, "✂")
            x_right -= 14
        if self.badges and it.extra.get("group_n"):
            p.setPen(ink)
            txt = f"⧉{it.extra['group_n']}" + ("★" if it.extra.get("group_best") else "")
            p.drawText(QRectF(x_right - 30, r.top() + 2, 30, 14), Qt.AlignRight | Qt.AlignVCenter, txt)
        # sao (đáy ô) — chỉ hiện khi có sao, như LrC
        if self.stars and it.rating:
            p.setFont(self.f_small)
            p.setPen(ink)
            p.drawText(QRectF(r.left(), r.bottom() - 11, r.width(), 10), Qt.AlignCenter, "★" * int(it.rating))
        p.restore()

    G_TOP = 36      # ô lưới kiểu LrC (Expanded Cells): dải thông tin trên
    G_BOT = 22      # dải cờ / sao / nhãn màu dưới

    def _status_badges(self, it):
        """Các nhãn nhỏ trên ô ảnh: đã chỉnh, đã xuất, FTP, nháy đèn..."""
        b = []
        if it.rejected:
            b.append(("LOẠI", "#9e2f2f"))
        if it.extra.get("quick"):
            b.append(("●", "#5a5a5a"))
        if it.status == "analyzing":
            b.append(("…", "#555555"))
        if it.status == "exporting":
            b.append(("XUẤT…", "#6d5a47"))
        if it.export_path and it.status == "exported":
            b.append(("✓", "#3f6e3f"))
        if it.ftp == "done":
            b.append(("FTP", "#2f5a8a"))
        elif it.ftp in ("queued", "uploading"):
            b.append(("FTP…", "#4a5a66"))
        if it.status == "error" or it.ftp == "error":
            b.append(("!", "#b33a3a"))
        if flicker.flagged(it):
            b.append(("NHÁY", "#8a6a1f"))
        if it.extra.get("stale"):
            b.append(("↻", "#a8662a"))
        if it.extra.get("group_n"):
            n = it.extra["group_n"]
            if it.extra.get("stack_top") and not self.is_expanded(it.extra.get("group")):
                b.append((f"⧉ {n}", "#2f6fae", "stack"))            # stack đang gộp: bấm để mở
            else:
                b.append((f"{it.extra.get('stack_i', '?')}/{n}" + ("★" if it.extra.get("stack_top") else ""),
                          "#2f7a6f" if it.extra.get("stack_top") else "#4a5560", "stack"))
        return b

    def _paint_grid(self, p: QPainter, option, index, it):
        """Ô lưới: dải trên (tên, huy hiệu trạng thái, giờ chụp, độ nét, số thứ tự), ảnh ở giữa, dải dưới (cờ bấm để Tag, sao,
        dấu đã chỉnh / đã crop, nhãn màu). Đang chọn: viền màu nhấn, nền vẫn xám trung tính để không lệch mắt khi xem màu."""
        r = QRectF(option.rect.adjusted(2, 2, -2, -2))
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        focus = bool(option.state & QStyle.State_HasFocus)
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setPen(QPen(QColor(theme.ACCENT if focus else "#5b86b8"), 2) if selected else Qt.NoPen)
        p.setBrush(QColor("#383838" if selected else "#2f2f2f" if hover else "#262626"))
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 7, 7)
        ink, sub = QColor("#ffffff" if selected else "#e2e2e2"), QColor("#b0b0b0" if selected else "#8c8c8c")
        # ---- dải trên
        top = QRectF(r.left() + 10, r.top() + 5, r.width() - 19, self.G_TOP - 6)
        tx = top.left()
        badges = self._status_badges(it)
        p.setFont(self.f_badge)
        fm = p.fontMetrics()
        bx = top.right()
        self._stack_hit.pop(it.path, None)
        for text, col, *kind in reversed(badges):
            w = fm.horizontalAdvance(text) + 9
            if bx - w < tx + 40:
                break
            br = QRectF(bx - w, top.top() + 1, w, 14)
            if kind:
                self._stack_hit[it.path] = br.adjusted(-3, -3, 3, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawRoundedRect(br, 4, 4)
            p.setPen(QColor("#ffffff"))
            p.drawText(br, Qt.AlignCenter, text)
            bx -= w + 3
        p.setFont(self.f_name)
        fm = p.fontMetrics()
        p.setPen(ink)
        p.drawText(QRectF(tx, top.top(), bx - tx - 2, 15), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(os.path.basename(it.name), Qt.ElideMiddle, int(bx - tx - 2)))
        p.setFont(self.f_small)
        fm = p.fontMetrics()
        num = str(index.row() + 1)
        nw = fm.horizontalAdvance(num) + 8
        t = datetime.fromtimestamp(it.capture).strftime("%d/%m %H:%M:%S") if it.capture else ""
        a = it.analysis or {}
        if "subj_sharp" in a:
            fs = a.get("face_sharp")
            t += f"   nét {a['subj_sharp']:.0f}" + (f"/{fs:.0f}" if fs is not None else "")
        p.setPen(sub)
        line = QRectF(tx, top.top() + 15, top.width() - nw, 14)
        p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(t, Qt.ElideRight, int(line.width())))
        p.setPen(QColor("#9a9a9a" if selected else "#666666"))
        p.drawText(QRectF(top.right() - nw, line.top(), nw, 14), Qt.AlignRight | Qt.AlignVCenter, num)
        # ---- ảnh
        area = QRectF(r.left() + 10, r.top() + self.G_TOP, r.width() - 20, r.height() - self.G_TOP - self.G_BOT - 2)
        pm = self.thumbs.look(it)
        if pm is not None:
            if it.extra.get("stack_top") and it.extra.get("group_n") and not self.is_expanded(it.extra.get("group")):
                sz = pm.size().scaled(area.size().toSize(), Qt.KeepAspectRatio)   # stack đang gộp: 2 tấm phía sau
                base = QRectF(0, 0, sz.width(), sz.height())
                base.moveCenter(area.center())
                p.setBrush(QColor("#2b2b2b"))
                for k in (2, 1):
                    p.setPen(QPen(QColor(200, 200, 200, 60 + 30 * (2 - k)), 1))
                    p.drawRect(base.translated(3 * k, -3 * k))
            tr = self._draw_thumb(p, pm, area, it.rejected, shadow=True)
            p.setPen(QPen(QColor(0, 0, 0, 150), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(tr.adjusted(-0.5, -0.5, 0.5, 0.5))
            crop = it.crop
            if crop:
                p.setPen(QPen(QColor(255, 255, 255, 200), 1, Qt.DashLine))
                p.drawRect(QRectF(tr.left() + crop[0] * tr.width(), tr.top() + crop[1] * tr.height(),
                                  crop[2] * tr.width(), crop[3] * tr.height()))
            if it.rejected:                       # ảnh đã mờ đi: thêm viền đỏ
                p.setPen(QPen(QColor(224, 96, 92, 210), 1.4))
                p.drawRect(tr)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2e2e2e" if not selected else "#424242"))
            p.drawRoundedRect(area.adjusted(14, 10, -14, -10), 4, 4)
        # ---- dải dưới: cờ | sao | dấu đã chỉnh, nhãn màu
        tg = QRectF(self.tag_rect(option.rect.adjusted(3, 3, -3, -3)))
        flag = QColor("#ffffff" if it.tag else "#e0605c" if it.rejected else "#6e6e6e")
        p.setPen(QPen(flag, 1.3))
        p.drawLine(QPointF(tg.left() + 3.5, tg.top() + 2), QPointF(tg.left() + 3.5, tg.bottom() - 1))
        fp = QPainterPath(QPointF(tg.left() + 3.5, tg.top() + 2.5))
        fp.lineTo(QPointF(tg.right() - 2, tg.top() + 2.5))
        fp.lineTo(QPointF(tg.right() - 4.5, tg.top() + 6))
        fp.lineTo(QPointF(tg.right() - 2, tg.top() + 9.5))
        fp.lineTo(QPointF(tg.left() + 3.5, tg.top() + 9.5))
        fp.closeSubpath()
        p.setBrush(flag if (it.tag or it.rejected) else Qt.NoBrush)
        p.drawPath(fp)
        if it.rejected and not it.tag:
            p.setPen(QPen(QColor("#2a2a2a"), 1.2))
            p.drawLine(QPointF(tg.left() + 6, tg.top() + 4), QPointF(tg.left() + 10, tg.top() + 8))
            p.drawLine(QPointF(tg.left() + 10, tg.top() + 4), QPointF(tg.left() + 6, tg.top() + 8))
        bot = QRectF(r.left(), r.bottom() - self.G_BOT, r.width(), self.G_BOT - 2)
        p.setFont(self.f_small)
        stars = "".join("★" if i < it.rating else "·" for i in range(5))
        p.setPen(ink if it.rating else sub)
        p.drawText(bot, Qt.AlignCenter, stars)
        xr = r.right() - 8
        col = COLORS.get(it.color)
        if col:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(xr - 5, bot.center().y()), 4.6, 4.6)
            xr -= 16
        for on, kind in ((it.edit and develop.is_edited(it.edit), "tune"), (it.crop, "crop")):
            if on:
                icon(kind, 13, "#c4c4c4").paint(p, int(xr) - 13, int(bot.center().y()) - 6, 13, 13)
                xr -= 18
        p.restore()

    def paint(self, p: QPainter, option, index):
        it: Item = index.data(ItemRole)
        if self.style == "film":
            self._paint_film(p, option, it)
        else:
            self._paint_grid(p, option, index, it)

    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            if self.tag_rect(option.rect.adjusted(3, 3, -3, -3)).contains(event.position().toPoint()):
                self.on_toggle_tag(index.data(ItemRole))
                return True
            it = index.data(ItemRole)
            hit = self._stack_hit.get(it.path) if it is not None else None
            if hit is not None and self.on_stack and hit.contains(event.position()):
                self.on_stack(it)
                return True
        return False


def film_strip(main, bg="#1c1c1c", size=96, height=140):
    """Dải ảnh ngang dùng chung cho Develop, Edit và cửa sổ xem lớn -> (QListView, ThumbDelegate).
    main: cửa sổ chính (kho thumbnail, bật / tắt Tag); None thì dải để trống, không có delegate."""
    film = QListView()
    film.setViewMode(QListView.IconMode)
    film.setFlow(QListView.LeftToRight)
    film.setWrapping(False)
    film.setMovement(QListView.Static)
    film.setUniformItemSizes(True)
    film.setSelectionMode(QAbstractItemView.ExtendedSelection)
    film.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    film.setMinimumHeight(height)
    film.setMouseTracking(True)
    film.setStyleSheet(f"QListView{{background:{bg};border:none}}"
                       f"QScrollBar:horizontal{{background:{bg};height:8px;margin:0 2px}}"
                       "QScrollBar::handle:horizontal{background:#474747;min-width:30px;border-radius:3px}"
                       "QScrollBar::handle:horizontal:hover{background:#5e5e5e}"
                       "QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0}"
                       "QScrollBar::add-page,QScrollBar::sub-page{background:transparent}")
    if main is None:
        return film, None
    dele = ThumbDelegate(main.thumbs, main.toggle_tag_item, film, style="film")
    dele.size = size
    return film, dele


# ------------------------------------------------------------------ preview + crop

def zoom_lerp_rect(a: QRectF, b: QRectF, t: float) -> QRectF:
    """Khung ảnh giữa hiệu ứng zoom (t 0..1): cỡ đổi theo cấp số nhân (đều mắt), vị trí đi theo tỉ lệ đổi cỡ
    -> điểm đứng yên của phép zoom (chỗ nhấp) vẫn đứng yên suốt hiệu ứng."""
    w = a.width() * (b.width() / max(a.width(), 1e-6)) ** t
    h = a.height() * (b.height() / max(a.height(), 1e-6)) ** t
    s = (w - a.width()) / (b.width() - a.width()) if abs(b.width() - a.width()) > 1e-6 else t
    return QRectF(a.left() + (b.left() - a.left()) * s, a.top() + (b.top() - a.top()) * s, w, h)


class ZoomAnim(QVariantAnimation):
    """Hoạt ảnh 0 -> 1 (ease-out ~0,22 s) cho hiệu ứng zoom; widget vẽ ảnh ở zoom_lerp_rect(from, to, t)."""
    MS = 220

    def __init__(self, widget):
        super().__init__(widget)
        self.setDuration(self.MS)
        self.setEasingCurve(QEasingCurve.OutCubic)
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.r0 = self.r1 = None
        self.valueChanged.connect(lambda _v: widget.update())
        self.finished.connect(self._done)
        self._w = widget

    def go(self, r0, r1):
        if r0 is None or r1 is None or r0.isEmpty() or r1.isEmpty():
            return
        if abs(r1.width() - r0.width()) < 1 and abs(r1.left() - r0.left()) < 1 and abs(r1.top() - r0.top()) < 1:
            return
        self.r0, self.r1 = r0, r1
        self.stop()
        self.start()

    def active(self):
        return self.r0 is not None

    def rect(self):
        return zoom_lerp_rect(self.r0, self.r1, float(self.currentValue() or 0.0))

    def _done(self):
        self.r0 = self.r1 = None
        self._w.update()


class PreviewWidget(QWidget):
    navigate = Signal(int)
    cropApplied = Signal(object)     # list hoặc None
    cropModeChanged = Signal(bool)
    zoomChanged = Signal(float)      # 0 = vừa khung; 1.0 = 100% điểm ảnh gốc
    resized = Signal()

    HANDLE = 9

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(300, 200)
        self.pix: QPixmap | None = None
        self.message = "Chọn một ảnh để xem"
        self.crop = None          # crop đã lưu
        self.faces = []
        self.key = None            # ảnh đang hiện (đường dẫn)
        self.crop_mode = False
        self.rect_px = None       # [x0, y0, x1, y1] theo pixel ảnh preview khi đang crop
        self.aspect = "original"
        self._drag = None
        self.edited = False
        self.zoom = 0.0           # 0 = vừa khung
        self.zpix: QPixmap | None = None   # ảnh độ phân giải gốc khi zoom
        self.full_size = None     # (w, h) ảnh gốc
        self.zc = [0.5, 0.5]      # tâm zoom (toạ độ chuẩn hoá)
        self.zanim = ZoomAnim(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()

    def _shown_rect(self):
        return self._zoom_rect() if self.zoom else self.view_rect()

    # ---- zoom (kiểm tra nét như Photo Mechanic)
    def set_zoom(self, z, center=None, animate=True):
        if self.crop_mode and z:
            self.exit_crop(apply=False)
        r0 = self._shown_rect() if (animate and self.pix is not None and not self.crop_mode) else None
        if center is not None:
            self.zc = [min(max(center[0], 0.0), 1.0), min(max(center[1], 0.0), 1.0)]
        self.zoom = float(z)
        self.setCursor(Qt.OpenHandCursor if z else Qt.ArrowCursor)
        if r0 is not None:
            self.zanim.go(r0, self._shown_rect())     # phóng / thu mượt, che lúc đang tải ảnh gốc
        self.zoomChanged.emit(self.zoom)
        self.update()

    def set_zoom_pix(self, pm):
        self.zpix = pm
        self.update()

    def _zoom_rect(self):
        fw, fh = self.full_size or self.img_size()
        w, h = fw * self.zoom, fh * self.zoom
        W, H = self.width(), self.height()
        x = W / 2 - self.zc[0] * w
        y = H / 2 - self.zc[1] * h
        x = (W - w) / 2 if w <= W else min(0, max(W - w, x))
        y = (H - h) / 2 if h <= H else min(0, max(H - h, y))
        return QRectF(x, y, w, h)

    def wheelEvent(self, e):
        if self.zoom and self.pix:
            zr = self._zoom_rect()
            d = e.angleDelta()
            self.zc[0] -= d.x() / max(zr.width(), 1) * 0.6
            self.zc[1] -= d.y() / max(zr.height(), 1) * 0.6
            self.zc = [min(max(v, 0.0), 1.0) for v in self.zc]
            self.update()
            return
        super().wheelEvent(e)

    # ---- dữ liệu
    def set_image(self, pix, crop=None, edited=False, key=None):
        if self.crop_mode and key is not None and key == self.key and not edited and pix is not None and self.pix is not None:
            # bản nét hơn của chính ảnh đang crop vừa nạp xong: giữ khung đang kéo
            fx, fy = pix.width() / self.pix.width(), pix.height() / self.pix.height()
            if self.rect_px:
                x0, y0, x1, y1 = self.rect_px
                self.rect_px = [x0 * fx, y0 * fy, x1 * fx, y1 * fy]
            self.pix = pix
            self.update()
            return
        self.key = key
        self.pix = pix
        self.edited = edited
        self.crop = crop
        if self.crop_mode:
            self.exit_crop(apply=False)
        if self.zpix is not None and pix is not None and abs(
                self.zpix.width() / max(self.zpix.height(), 1) - pix.width() / max(pix.height(), 1)) > 0.02:
            self.zpix = None
        self.update()

    def set_message(self, msg):
        self.pix = None
        self.message = msg
        self.update()

    def img_size(self):
        return (self.pix.width(), self.pix.height()) if self.pix else (1, 1)

    def view_rect(self):
        if not self.pix:
            return QRectF()
        W, H = self.width() - 8, self.height() - 8
        iw, ih = self.img_size()
        s = min(W / iw, H / ih)
        w, h = iw * s, ih * s
        return QRectF(4 + (W - w) / 2, 4 + (H - h) / 2, w, h)

    def _to_view(self, x, y):
        vr = self.view_rect()
        iw, ih = self.img_size()
        return QPointF(vr.left() + x / iw * vr.width(), vr.top() + y / ih * vr.height())

    def _to_img(self, pt):
        vr = self.view_rect()
        iw, ih = self.img_size()
        x = (pt.x() - vr.left()) / max(vr.width(), 1) * iw
        y = (pt.y() - vr.top()) / max(vr.height(), 1) * ih
        return min(max(x, 0), iw), min(max(y, 0), ih)

    def ratio(self):
        from autoedit.engine.cropping import ASPECTS
        if self.aspect == "free":
            return None
        r = ASPECTS.get(self.aspect)
        if r is None:
            iw, ih = self.img_size()
            return iw / ih
        return r

    # ---- crop mode
    def enter_crop(self):
        if not self.pix or self.edited:
            return
        if self.zoom:
            self.set_zoom(0)
        iw, ih = self.img_size()
        if self.crop:
            x, y, w, h = self.crop
            self.rect_px = [x * iw, y * ih, (x + w) * iw, (y + h) * ih]
        else:
            self.rect_px = [0, 0, iw, ih]
        r = self.ratio()
        if r:
            x0, y0, x1, y1 = self.rect_px
            if abs((x1 - x0) / max(y1 - y0, 1e-6) - r) > 0.01:
                self.fit_aspect()
        self.crop_mode = True
        self.cropModeChanged.emit(True)
        self.setFocus()
        self.update()

    def exit_crop(self, apply=True):
        if not self.crop_mode:
            return
        self.crop_mode = False
        if apply and self.rect_px:
            iw, ih = self.img_size()
            x0, y0, x1, y1 = self.rect_px
            c = [round(float(v), 5) for v in (x0 / iw, y0 / ih, (x1 - x0) / iw, (y1 - y0) / ih)]
            if c[2] > 0.985 and c[3] > 0.985:
                c = None
            self.crop = c
            self.cropApplied.emit(c)
        self.rect_px = None
        self.cropModeChanged.emit(False)
        self.update()

    def set_aspect(self, aspect):
        self.aspect = aspect
        if self.crop_mode:
            self.fit_aspect()
            self.update()

    def fit_aspect(self):
        r = self.ratio()
        if r is None or not self.rect_px:
            return
        iw, ih = self.img_size()
        x0, y0, x1, y1 = self.rect_px
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        area = max((x1 - x0) * (y1 - y0), 100)
        w = (area * r) ** 0.5
        h = w / r
        s = min(1.0, iw / w, ih / h)
        w, h = w * s, h * s
        x0 = min(max(cx - w / 2, 0), iw - w)
        y0 = min(max(cy - h / 2, 0), ih - h)
        self.rect_px = [x0, y0, x0 + w, y0 + h]

    def _rect_from_anchor(self, ax, ay, mx, my):
        iw, ih = self.img_size()
        r = self.ratio()
        dx, dy = mx - ax, my - ay
        w, h = abs(dx), abs(dy)
        if r:
            if h == 0 or w / max(h, 1e-6) > r:
                h = w / r
            else:
                w = h * r
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        maxw = (iw - ax) if sx > 0 else ax
        maxh = (ih - ay) if sy > 0 else ay
        s = min(1.0, maxw / max(w, 1e-6), maxh / max(h, 1e-6))
        w, h = w * s, h * s
        x0, x1 = sorted((ax, ax + sx * w))
        y0, y1 = sorted((ay, ay + sy * h))
        return [x0, y0, x1, y1]

    def _hit(self, pos):
        if not self.rect_px:
            return None
        x0, y0, x1, y1 = self.rect_px
        corners = {"tl": (x0, y0), "tr": (x1, y0), "bl": (x0, y1), "br": (x1, y1)}
        for k, (x, y) in corners.items():
            v = self._to_view(x, y)
            if abs(v.x() - pos.x()) <= self.HANDLE and abs(v.y() - pos.y()) <= self.HANDLE:
                return k
        ix, iy = self._to_img(pos)
        if x0 <= ix <= x1 and y0 <= iy <= y1:
            return "move"
        return None

    def mousePressEvent(self, e):
        self.setFocus()
        if self.zoom and e.button() == Qt.LeftButton:
            self._drag = ("pan", e.position(), list(self.zc))
            self.setCursor(Qt.ClosedHandCursor)
            return
        if not self.crop_mode or e.button() != Qt.LeftButton:
            return
        pos = e.position()
        hit = self._hit(pos)
        ix, iy = self._to_img(pos)
        x0, y0, x1, y1 = self.rect_px
        if hit == "move":
            self._drag = ("move", ix, iy, list(self.rect_px))
        elif hit:
            anchor = {"tl": (x1, y1), "tr": (x0, y1), "bl": (x1, y0), "br": (x0, y0)}[hit]
            self._drag = ("resize", anchor)
        else:
            self._drag = ("resize", (ix, iy))

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._drag and self._drag[0] == "pan":
            _, p0, (cx, cy) = self._drag
            zr = self._zoom_rect()
            self.zc = [min(max(cx - (pos.x() - p0.x()) / max(zr.width(), 1), 0.0), 1.0),
                       min(max(cy - (pos.y() - p0.y()) / max(zr.height(), 1), 0.0), 1.0)]
            self.update()
            return
        if self.crop_mode and not self._drag:
            hit = self._hit(pos)
            self.setCursor({"tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor, "tr": Qt.SizeBDiagCursor,
                            "bl": Qt.SizeBDiagCursor, "move": Qt.SizeAllCursor}.get(hit, Qt.CrossCursor))
            return
        if not self._drag:
            return
        ix, iy = self._to_img(pos)
        iw, ih = self.img_size()
        if self._drag[0] == "move":
            _, sx, sy, (x0, y0, x1, y1) = self._drag
            w, h = x1 - x0, y1 - y0
            nx = min(max(x0 + ix - sx, 0), iw - w)
            ny = min(max(y0 + iy - sy, 0), ih - h)
            self.rect_px = [nx, ny, nx + w, ny + h]
        else:
            ax, ay = self._drag[1]
            nr = self._rect_from_anchor(ax, ay, ix, iy)
            if nr[2] - nr[0] > 8 and nr[3] - nr[1] > 8:
                self.rect_px = nr
        self.update()

    def mouseReleaseEvent(self, e):
        if self._drag and self._drag[0] == "pan":
            self.setCursor(Qt.OpenHandCursor)
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        if self.crop_mode:
            self.exit_crop(apply=True)
            return
        if not self.pix:
            return
        # nhấp đúp: zoom 100% đúng chỗ nhấp / nhấp đúp lần nữa về vừa khung
        if self.zoom:
            self.set_zoom(0)
        else:
            vr = self.view_rect()
            pos = e.position()
            self.set_zoom(1.0, ((pos.x() - vr.left()) / max(vr.width(), 1), (pos.y() - vr.top()) / max(vr.height(), 1)))

    def keyPressEvent(self, e):
        k = e.key()
        if self.crop_mode:
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self.exit_crop(apply=True)
                return
            if k == Qt.Key_Escape:
                self.exit_crop(apply=False)
                return
        if k in (Qt.Key_Left, Qt.Key_Up):
            self.navigate.emit(-1)
            return
        if k in (Qt.Key_Right, Qt.Key_Down):
            self.navigate.emit(1)
            return
        super().keyPressEvent(e)

    # ---- vẽ
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1e1e1e"))
        if not self.pix:
            p.setPen(QColor("#888"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self.zanim.active():
            src = self.zpix if (self.zoom and self.zpix is not None) else self.pix
            p.drawPixmap(self.zanim.rect(), src, QRectF(src.rect()))
            return
        if self.zoom:
            src = self.zpix if self.zpix is not None else self.pix
            zr = self._zoom_rect()
            p.drawPixmap(zr, src, QRectF(src.rect()))
            p.setPen(QColor("#ffcc80"))
            p.drawText(QRectF(8, 6, 420, 18), Qt.AlignLeft,
                       f"ZOOM {self.zoom * 100:.0f}%" + ("" if self.zpix is not None else "  (đang tải ảnh gốc...)"))
            return
        vr = self.view_rect()
        p.drawPixmap(vr, self.pix, QRectF(self.pix.rect()))
        iw, ih = self.img_size()

        def nrect(c):
            return QRectF(vr.left() + c[0] * vr.width(), vr.top() + c[1] * vr.height(),
                          c[2] * vr.width(), c[3] * vr.height())

        def dim_outside(rr, alpha):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRect(QRectF(vr.left(), vr.top(), vr.width(), rr.top() - vr.top()))
            p.drawRect(QRectF(vr.left(), rr.bottom(), vr.width(), vr.bottom() - rr.bottom()))
            p.drawRect(QRectF(vr.left(), rr.top(), rr.left() - vr.left(), rr.height()))
            p.drawRect(QRectF(rr.right(), rr.top(), vr.right() - rr.right(), rr.height()))

        if self.crop_mode and self.rect_px:
            x0, y0, x1, y1 = self.rect_px
            rr = QRectF(self._to_view(x0, y0), self._to_view(x1, y1))
            dim_outside(rr, 160)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 110), 1))
            for i in (1, 2):
                p.drawLine(QPointF(rr.left() + rr.width() * i / 3, rr.top()), QPointF(rr.left() + rr.width() * i / 3, rr.bottom()))
                p.drawLine(QPointF(rr.left(), rr.top() + rr.height() * i / 3), QPointF(rr.right(), rr.top() + rr.height() * i / 3))
            p.setPen(QPen(QColor("white"), 1.5))
            p.drawRect(rr)
            p.setBrush(QColor("white"))
            for pt in (rr.topLeft(), rr.topRight(), rr.bottomLeft(), rr.bottomRight()):
                p.drawRect(QRectF(pt.x() - 4, pt.y() - 4, 8, 8))
            p.setPen(QColor("white"))
            p.drawText(QRectF(rr.left() + 4, rr.top() + 2, 200, 18), Qt.AlignLeft,
                       f"{(x1 - x0) / iw * 100:.0f}% x {(y1 - y0) / ih * 100:.0f}%")
        else:
            if self.crop and not self.edited:
                rr = nrect(self.crop)
                dim_outside(rr, 110)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("white"), 1.5))
                p.drawRect(rr)
        if self.edited:
            p.setPen(QColor("#80cbc4"))
            p.drawText(QRectF(vr.left() + 6, vr.top() + 4, 300, 18), Qt.AlignLeft, "BẢN ĐÃ CHỈNH (xem trước)")
