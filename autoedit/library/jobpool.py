"""Nhóm tiến trình chạy việc nặng (phân tích, xuất, AI Auto Tone) với hàng chờ riêng của app.

Khác ProcessPoolExecutor ở ba điểm:
- Lệnh xuất (now=True) đi trước mọi thứ; việc người dùng vừa bấm (first=True) đi trước việc nền (phân tích, tìm da cả loạt).
- Mỗi việc khai trước cần khoảng bao nhiêu RAM (mb). Chỉ giao thêm việc khi RAM trống của máy còn đủ, nên máy 8 GB xuất ảnh
  24 MP chậm hơn chứ không hết RAM.
- Việc hết RAM, hoặc một tiến trình sập (driver card đồ hoạ), được làm lại một lần. Việc hết RAM thì chạy lại một mình."""
from __future__ import annotations

import heapq
import itertools
import threading
import time
from concurrent.futures import CancelledError, Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from autoedit import sysmem

LIGHT = 200                    # MB cho một việc không khai gì
YOUNG = 3.0                    # giây: việc mới giao, coi như chưa xin RAM nên chưa thấy trong số RAM đang dùng


class _Job:
    __slots__ = ("rank", "seq", "future", "fn", "args", "mb", "tries", "alone", "start")

    def __init__(self, rank, seq, future, fn, args, mb):
        self.rank, self.seq, self.future, self.fn, self.args, self.mb = rank, seq, future, fn, args, mb
        self.tries, self.alone, self.start = 0, False, 0.0

    def __lt__(self, other):
        return (self.rank, self.seq) < (other.rank, other.seq)


class JobPool:
    def __init__(self, workers, initializer=None, on_crash=None):
        """on_crash(): gọi (ở luồng nền) mỗi lần phải mở nhóm mới vì có tiến trình sập."""
        self.workers, self.initializer, self.on_crash = workers, initializer, on_crash
        self.lock = threading.RLock()
        self.queue, self.seq, self.live = [], itertools.count(), set()      # việc đang chờ (heap) / đang chạy
        self.closed, self.ex, self.clock = False, None, None
        self.asked = 0.0                                          # lúc join() phải chờ: tạm không giao thêm việc nền
        gb = sysmem.total() / 1024
        self.rest = 20 if gb < 6 else 90 if gb < 12 else 600      # rảnh bấy nhiêu giây thì đóng nhóm, trả lại RAM

    @property
    def running(self):
        return len(self.live)

    def submit(self, fn, *args, first=False, now=False, mb=LIGHT):
        """-> Future; huỷ được chừng nào việc còn nằm trong hàng chờ. mb: RAM việc này cần lúc cao nhất."""
        f = Future()
        with self.lock:
            if self.closed:
                raise RuntimeError("nhóm tiến trình đã đóng")
            heapq.heappush(self.queue, _Job(-1 if now else 0 if first else 1, next(self.seq), f, fn, args, mb))
            if self.clock:
                self.clock.cancel()
        self._feed()
        return f

    def shutdown(self, wait=True):
        with self.lock:
            self.closed, left, self.queue = True, self.queue, []
        for job in left:
            job.future.cancel()
        if self.clock:
            self.clock.cancel()
        if self.ex is not None:
            self.ex.shutdown(wait=wait, cancel_futures=True)

    def fit(self, mb, n=1 << 30):
        """Số việc cỡ mb chạy được cùng lúc lúc này, tối đa n và số tiến trình."""
        return int(max(1, min(n, self.workers, sysmem.free() * .85 // mb)))

    def resize(self, workers):
        """Đổi số tiến trình; việc đang chạy vẫn xong ở nhóm cũ."""
        with self.lock:
            if workers == self.workers:
                return
            self.workers, ex, self.ex = workers, self.ex, None
        if ex is not None:
            ex.shutdown(wait=False)
        self._feed()

    def join(self, mb):
        """Việc nặng chạy ở nơi khác (Smart Denoise) xin một chỗ. -> thẻ để leave(), hoặc None nếu lúc này chưa đủ RAM."""
        job = _Job(0, next(self.seq), None, None, (), mb)
        with self.lock:
            if not self._room(job):
                self.asked = time.monotonic()
                return None
            job.start, self.asked = time.monotonic(), 0.0
            self.live.add(job)
        return job

    def leave(self, job):
        with self.lock:
            self.live.discard(job)
        self._feed()

    def _sleep(self):
        with self.lock:
            if self.live or self.queue or self.closed or self.ex is None:
                return
            ex, self.ex = self.ex, None
        ex.shutdown(wait=False)

    # ------------------------------------------------------------
    def _room(self, job):
        """Có nên giao việc này ngay không."""
        if not self.live:
            return True
        if job.alone or any(j.alone for j in self.live):
            return False
        if job.mb <= LIGHT and len(self.live) < 2:
            return True                                      # luôn chừa chỗ cho việc nhỏ người dùng vừa bấm
        now, free, grow = time.monotonic(), sysmem.free(), 0
        for j in self.live:
            if now - j.start < YOUNG:
                free -= j.mb
            else:
                grow += .3 * j.mb                            # đã chạy một lúc: phần lớn RAM đã xin, có thể xin thêm
        return free * .85 - grow >= job.mb

    def _feed(self):
        """Giao việc cho các tiến trình, dư một việc để không tiến trình nào phải chờ."""
        while True:
            with self.lock:
                while self.queue and self.queue[0].future.cancelled():
                    self._drop(heapq.heappop(self.queue))
                if self.closed or not self.queue or len(self.live) > self.workers or not self._room(self.queue[0]):
                    return
                if self.live and self.queue[0].rank > 0 and time.monotonic() - self.asked < 2:
                    return
                job = heapq.heappop(self.queue)
                if not (job.future.running() or job.future.set_running_or_notify_cancel()):
                    continue                                 # đã huỷ
                job.start = time.monotonic()
                self.live.add(job)
                if self.ex is None:
                    self.ex = ProcessPoolExecutor(self.workers, initializer=self.initializer)
                ex = self.ex
            try:
                inner = ex.submit(job.fn, *job.args)
            except RuntimeError as e:                        # gồm cả BrokenProcessPool: nhóm vừa sập
                self._end(job, ex, None, e)
                continue
            inner.add_done_callback(lambda i, job=job, ex=ex: self._end(
                job, ex, *((None, CancelledError()) if i.cancelled() else (None, i.exception()) if i.exception() else (i.result(), None))))

    @staticmethod
    def _drop(job):
        job.future.set_running_or_notify_cancel()

    def _end(self, job, ex, res, err):
        crashed = again = False
        with self.lock:
            self.live.discard(job)
            broken = isinstance(err, BrokenProcessPool)
            if broken:
                crashed = self.ex is ex
                if crashed:
                    self.ex = None
            if broken or err is not None and sysmem.exhausted(err):
                again = not job.tries and not self.closed
                if again:
                    job.tries, job.alone = 1, job.mb > LIGHT
                    heapq.heappush(self.queue, job)
            if not self.live and not self.queue and not self.closed:
                self.clock = threading.Timer(self.rest, self._sleep)
                self.clock.daemon = True
                self.clock.start()
        if crashed and self.on_crash:
            self.on_crash()
        self._feed()
        if again:
            return
        if err is not None:
            job.future.set_exception(err)
        else:
            job.future.set_result(res)
