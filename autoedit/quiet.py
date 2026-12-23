"""Nhường máy cho người dùng: việc nền đứng lại trong lúc họ kéo thanh, cuộn hay lật ảnh, để máy yếu vẫn theo kịp tay.

Giao diện gọi touch() ở mỗi thao tác; việc nền gọi wait() giữa các bước của nó. Việc người dùng vừa bấm và đang ngồi chờ (AI tìm
chủ thể) chạy trong `with asked():`, việc nền cũng đứng lại chờ nó."""
from __future__ import annotations

import time
from contextlib import contextmanager

GAP = .4               # thao tác xong bấy lâu (giây) thì việc nền chạy tiếp
MOST = 12.0            # nhường nhiều nhất chừng này mỗi lần, để việc nền không bị bỏ đói
_last = -1e9
_asked = 0


def touch():
    global _last
    _last = time.monotonic()


def busy():
    """Người dùng vừa thao tác."""
    return time.monotonic() - _last < GAP


@contextmanager
def asked():
    global _asked
    _asked += 1
    try:
        yield
    finally:
        _asked -= 1


def wanted():
    """Lúc này máy đang dành cho người dùng: họ đang thao tác, hoặc đang chờ việc vừa bấm."""
    return busy() or _asked > 0


def wait():
    """Chờ tới khi người dùng ngơi tay và việc họ bấm đã xong."""
    end = time.monotonic() + MOST
    while wanted() and time.monotonic() < end:
        time.sleep(.04)
