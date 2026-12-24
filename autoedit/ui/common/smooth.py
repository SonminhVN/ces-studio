"""Cuộn mượt cho mọi vùng cuộn của app (lưới ảnh, filmstrip, panel, hộp thoại).

- SmoothScroller: mỗi nấc lăn chuột cộng dồn vị trí đích, thanh cuộn trượt tới đích bằng hoạt ảnh ease-out
  (~180 ms) thay vì nhảy cục. Lăn nhanh liên tục thì bước tự tăng (tối đa x3). Touchpad (cuộn theo pixel
  hoặc nấc nhỏ) cuộn thẳng theo tay, không hoạt ảnh.
- WheelGuard (cài 1 lần cho QApplication): ô chọn / ô số chưa được bấm vào, và thanh trượt Develop khi panel
  vừa được cuộn, không "nuốt" nấc lăn nữa — nấc lăn chuyển cho vùng cuộn chứa nó, panel không bị khựng giữa chừng.
apply_all(widget): gắn SmoothScroller cho mọi vùng cuộn con của widget (gọi sau khi dựng giao diện).
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QVariantAnimation
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox,
                               QHeaderView, QListView, QPlainTextEdit, QSlider,
                               QTextEdit)

from autoedit import quiet
from autoedit.ui.common.wrap import keep_inside

DURATION = 180          # ms
ACCEL_WINDOW = 0.07     # s: hai nấc cách nhau dưới mức này = đang lăn nhanh
GUARD_WINDOW = 0.45     # s: vừa cuộn panel trong khoảng này thì thanh trượt không nhận nấc lăn


class SmoothScroller(QObject):
    def __init__(self, area, step=None, horizontal=None):
        super().__init__(area)
        self.area = area
        self.step = step
        if horizontal is None:
            horizontal = isinstance(area, QListView) and area.flow() == QListView.LeftToRight and \
                area.viewMode() == QListView.IconMode and area.isWrapping() is False
        self.horizontal = horizontal
        self.target = None
        self.last = 0.0
        self.speed = 1.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(DURATION)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(lambda: setattr(self, "target", None))
        area.viewport().installEventFilter(self)
        area._smooth = self

    def bar(self):
        return self.area.horizontalScrollBar() if self.horizontal else self.area.verticalScrollBar()

    def step_px(self):
        if self.step:
            return self.step
        a = self.area
        if isinstance(a, QListView) and a.model() is not None and a.model().rowCount() > 0:
            hint = a.sizeHintForIndex(a.model().index(0, 0))
            return max(40, int((hint.width() if self.horizontal else hint.height()) * 0.8))
        return 100

    def _tick(self, v):
        self.bar().setValue(int(round(v)))

    def eventFilter(self, obj, e):
        """Biến mỗi nấc lăn thành một đoạn cuộn mượt."""
        if e.type() != QEvent.Wheel or (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            return False
        sb = self.bar()
        if sb.maximum() <= sb.minimum():
            return False
        ad, pd = e.angleDelta(), e.pixelDelta()
        d = ad.y() if (ad.y() or not self.horizontal) else ad.x()
        if self.horizontal and not d:
            d = ad.x()
        now = time.monotonic()
        quiet.touch()
        mark_scrolled(self.area)
        if not pd.isNull() or (d and abs(d) < 60):                  # touchpad: theo tay, không hoạt ảnh
            px = (pd.y() if (pd.y() or not self.horizontal) else pd.x()) if not pd.isNull() else d / 120 * self.step_px()
            self.anim.stop()
            self.target = None
            sb.setValue(int(sb.value() - px))
            return True
        if not d:
            return False
        self.speed = min(3.0, self.speed * 1.35) if now - self.last < ACCEL_WINDOW else 1.0
        self.last = now
        start = sb.value()
        base = self.target if self.target is not None else start
        self.target = max(sb.minimum(), min(sb.maximum(), base - d / 120 * self.step_px() * self.speed))
        self.anim.stop()
        self.anim.setStartValue(float(start))
        self.anim.setEndValue(float(self.target))
        self.anim.start()
        return True


# ------------------------------------------------------------------ chặn ô chọn / ô số / thanh trượt "nuốt" nấc lăn
_scrolled = {}


def mark_scrolled(area):
    _scrolled[id(area)] = time.monotonic()


def _scroll_parent(w):
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QAbstractScrollArea) and not isinstance(p, (QTextEdit, QPlainTextEdit)) \
                and hasattr(p, "_smooth"):
            return p
        p = p.parentWidget()
    return None


class WheelGuard(QObject):
    def eventFilter(self, obj, e):
        kind = e.type()
        if kind == QEvent.Show and obj.isWidgetType() and obj.isWindow():
            keep_inside(obj)
        if kind != QEvent.Wheel:
            return False
        if isinstance(obj, (QComboBox, QAbstractSpinBox)):
            if obj.hasFocus():
                return False                        # đã bấm vào ô: lăn để đổi giá trị như thường
        elif isinstance(obj, QSlider):
            area = _scroll_parent(obj)
            if area is None or time.monotonic() - _scrolled.get(id(area), 0) > GUARD_WINDOW:
                return False                        # rê chuột lên thanh rồi lăn: chỉnh thanh (như cũ)
        else:
            return False
        area = _scroll_parent(obj)
        if area is None:
            return False                            # không nằm trong vùng cuộn: giữ cách Qt mặc định
        ev = QWheelEvent(e.position(), e.globalPosition(), e.pixelDelta(), e.angleDelta(), e.buttons(),
                         e.modifiers(), e.phase(), e.inverted())
        area._smooth.eventFilter(area.viewport(), ev)
        return True


_guard = None


def install(app: QApplication):
    global _guard
    if _guard is None:
        _guard = WheelGuard(app)
        app.installEventFilter(_guard)


def apply_all(root, skip=()):
    """Gắn cuộn mượt cho mọi vùng cuộn con của root (bỏ qua ô văn bản, popup của ô chọn, các widget trong skip)."""
    n = 0
    areas = root.findChildren(QAbstractScrollArea)
    if isinstance(root, QAbstractScrollArea):
        areas.append(root)
    for a in areas:
        if hasattr(a, "_smooth") or a in skip or isinstance(a, (QTextEdit, QPlainTextEdit, QHeaderView)):
            continue
        if a.window() is not root.window():
            continue
        if isinstance(a, QAbstractItemView) and a.parentWidget() is not None and \
                a.parentWidget().metaObject().className().endswith("ComboBoxPrivateContainer"):
            continue
        if isinstance(a, QAbstractItemView):
            a.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
            a.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        SmoothScroller(a)
        n += 1
    return n
