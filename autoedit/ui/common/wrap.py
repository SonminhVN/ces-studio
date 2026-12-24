"""Vừa màn hình nhỏ: hàng nút tự xuống dòng khi thiếu chỗ (WrapRow), cửa sổ con không to hơn màn hình (keep_inside).

Laptop Full HD để Windows phóng 150 % chỉ còn 1280 x 720 điểm. Một hàng nút cứng làm cả cửa sổ đòi rộng hơn màn hình, phần bên phải bị
đẩy ra ngoài."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLayout, QSizePolicy, QSplitter, QWidget


class WrapRow(QLayout):
    """Như QHBoxLayout khi đủ chỗ. Thiếu chỗ thì nút nào không vừa mới xuống dòng dưới, không giấu và không bóp nút nào."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items, self.gaps, self.split = [], {}, None        # split: vị trí addStretch, gaps: khoảng cách thêm trước một ô

    # -------------------------------------------------------------- phần QLayout đòi
    def addItem(self, item):
        self.items.append(item)
        self.invalidate()

    def addStretch(self, _factor=0):
        self.split = len(self.items)

    def addSpacing(self, px):
        self.gaps[len(self.items)] = px

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), False)

    def sizeHint(self):
        one = self._shown()
        m = self.contentsMargins()
        return QSize(self._wide(one, True) + m.left() + m.right(), self._tall(one) + m.top() + m.bottom())

    def minimumSize(self):
        one = self._shown()
        m = self.contentsMargins()
        return QSize(max((self._least(i) for i, _n in one), default=0) + m.left() + m.right(), self._tall(one) + m.top() + m.bottom())

    def setGeometry(self, r):
        super().setGeometry(r)
        self._place(r, True)

    # -------------------------------------------------------------- xếp chỗ
    def _shown(self):
        return [(it, n) for n, it in enumerate(self.items) if not it.isEmpty()]

    @staticmethod
    def _least(it):
        return max(it.minimumSize().width(), 1)

    @staticmethod
    def _tall(row):
        return max((it.sizeHint().height() for it, _n in row), default=0)

    def _wide(self, row, full=False):
        """Bề rộng của một hàng: ở cỡ ưa thích (full) hoặc cỡ nhỏ nhất."""
        return sum((max(it.sizeHint().width(), self._least(it)) if full else self._least(it)) + (self._gap(n) if k else 0)
                   for k, (it, n) in enumerate(row))

    def _gap(self, n):
        return max(0, self.spacing()) + self.gaps.get(n, 0)

    def _rows(self, room):
        rows, row = [], []
        for one in self._shown():
            if row and self._wide([*row, one]) > room:
                rows.append(row)
                row = []
            row.append(one)
        return [*rows, row] if row else rows

    def _place(self, r, really):
        m = self.contentsMargins()
        x0, y, room = r.x() + m.left(), r.y() + m.top(), max(1, r.width() - m.left() - m.right())
        rows = self._rows(room)
        for row in rows:
            tall = self._tall(row)
            if really:
                self._lay(row, x0, y, room, tall, len(rows) == 1)
            y += tall + max(0, self.spacing())
        return y - (max(0, self.spacing()) if rows else 0) + m.bottom() - r.y()

    def _lay(self, row, x, y, room, tall, alone):
        """Một hàng: mỗi ô bắt đầu từ cỡ nhỏ nhất, chia chỗ thừa tới cỡ ưa thích, rồi cho ô co giãn được; còn dư thì dồn vào chỗ addStretch."""
        size = [self._least(it) for it, _n in row]
        spare = room - self._wide(row)
        for grow in (lambda it: it.sizeHint().width(), lambda it: it.maximumSize().width() if it.expandingDirections() & Qt.Horizontal else 0):
            for k, (it, _n) in enumerate(row):
                more = min(spare, max(0, min(grow(it), it.maximumSize().width()) - size[k]))
                size[k] += more
                spare -= more
        for k, (it, n) in enumerate(row):
            x += self._gap(n) if k else 0
            if alone and self.split is not None and n >= self.split and spare > 0:
                x, spare = x + spare, 0
            h = min(tall, it.sizeHint().height()) if not it.expandingDirections() & Qt.Vertical else tall
            it.setGeometry(QRect(x, y + (tall - h) // 2, size[k], h))
            x += size[k]


def wrap_bar(name):
    """-> (khung có nền theo tên CSS, WrapRow của nó): thanh công cụ tự xuống dòng."""
    box = QWidget()
    box.setObjectName(name)
    box.setAttribute(Qt.WA_StyledBackground, True)
    row = WrapRow(box)
    policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)            # Fixed thì khung kẹt ở chiều cao một hàng
    policy.setHeightForWidth(True)
    box.setSizePolicy(policy)
    return box, row


class AutoSplit(QSplitter):
    """Vách ngăn tự chia cột theo bề rộng cửa sổ: share(chỗ trống) -> cỡ từng cột. Người dùng đã tự kéo vách thì giữ đúng chỗ họ đặt."""

    def __init__(self, share):
        super().__init__(Qt.Horizontal)
        self.share, self.moved = share, False
        self.splitterMoved.connect(lambda *_: setattr(self, "moved", True))

    def fit(self):
        room = self.width() - self.handleWidth() * (self.count() - 1)
        if room > 100 and not any(self.widget(i).isHidden() for i in range(self.count())):
            self.setSizes(self.share(room))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self.moved:
            self.fit()

    def showEvent(self, e):
        super().showEvent(e)
        if not self.moved:
            self.fit()


def low_screen():
    """Màn hình thấp hơn thường lệ (máy 1366 x 768 để Windows phóng 125 %): bớt những phần cao cố định."""
    s = QGuiApplication.primaryScreen()
    return s is not None and s.availableGeometry().height() < 640


def keep_inside(w):
    """Cửa sổ con vừa hiện mà to hơn màn hình thì thu lại cho vừa và kéo vào trong. Gọi từ bộ lọc sự kiện chung ở smooth.py."""
    if w.windowType() not in (Qt.Dialog, Qt.Window) or w.isMaximized() or w.isFullScreen() or w.screen() is None:
        return
    room, extra = w.screen().availableGeometry(), w.frameGeometry().size() - w.size()
    most = QSize(max(200, room.width() - extra.width()), max(150, room.height() - max(extra.height(), 32)))        # 32: thanh tiêu đề
    if w.width() > most.width() or w.height() > most.height():
        w.resize(w.size().boundedTo(most))
        w.move(room.topLeft())
