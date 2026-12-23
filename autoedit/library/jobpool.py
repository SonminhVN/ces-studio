"""Nhóm tiến trình chạy việc nặng (phân tích, xuất, AI Auto Tone) với hàng chờ riêng của app.

Khác ProcessPoolExecutor ở hai điểm:
- Việc người dùng vừa bấm (first=True) chen lên trước hàng trăm ảnh đang chờ phân tích.
- Một tiến trình sập (driver card đồ hoạ, hết RAM) thì mở nhóm mới và làm lại việc dở dang một lần, thay vì mọi việc sau
  đó đều lỗi."""
from __future__ import annotations

import heapq
import itertools
import threading
from concurrent.futures import CancelledError, Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool


class JobPool:
    def __init__(self, workers, initializer=None, on_crash=None):
        """on_crash(): gọi (ở luồng nền) mỗi lần phải mở nhóm mới vì có tiến trình sập."""
        self.workers, self.initializer, self.on_crash = workers, initializer, on_crash
        self.lock = threading.RLock()
        self.queue, self.seq = [], itertools.count()       # (thứ bậc, số thứ tự, Future, hàm, tham số, số lần đã sập)
        self.running, self.closed, self.ex = 0, False, None

    def submit(self, fn, *args, first=False):
        """-> Future; huỷ được chừng nào việc còn nằm trong hàng chờ."""
        f = Future()
        with self.lock:
            if self.closed:
                raise RuntimeError("nhóm tiến trình đã đóng")
            heapq.heappush(self.queue, (0 if first else 1, next(self.seq), f, fn, args, 0))
        self._feed()
        return f

    def shutdown(self, wait=True):
        with self.lock:
            self.closed, left, self.queue = True, self.queue, []
        for job in left:
            job[2].cancel()
        if self.ex is not None:
            self.ex.shutdown(wait=wait, cancel_futures=True)

    # ------------------------------------------------------------
    def _feed(self):
        """Giao việc cho các tiến trình, dư một việc để không tiến trình nào phải chờ."""
        while True:
            with self.lock:
                if self.closed or not self.queue or self.running > self.workers:
                    return
                job = heapq.heappop(self.queue)
                if not (job[2].running() or job[2].set_running_or_notify_cancel()):
                    continue                                 # đã huỷ
                self.running += 1
                if self.ex is None:
                    self.ex = ProcessPoolExecutor(self.workers, initializer=self.initializer)
                ex = self.ex
            try:
                inner = ex.submit(job[3], *job[4])
            except RuntimeError as e:                        # gồm cả BrokenProcessPool: nhóm vừa sập
                self._end(job, ex, None, e)
                continue
            inner.add_done_callback(lambda i, job=job, ex=ex: self._end(
                job, ex, *((None, CancelledError()) if i.cancelled() else (None, i.exception()) if i.exception() else (i.result(), None))))

    def _end(self, job, ex, res, err):
        rank, seq, f, fn, args, crashes = job
        crashed = again = False
        with self.lock:
            self.running -= 1
            if isinstance(err, BrokenProcessPool):
                crashed = self.ex is ex
                if crashed:
                    self.ex = None
                again = not crashes and not self.closed
                if again:
                    heapq.heappush(self.queue, (rank, seq, f, fn, args, 1))
        if crashed and self.on_crash:
            self.on_crash()
        self._feed()
        if again:
            return
        if err is not None:
            f.set_exception(err)
        else:
            f.set_result(res)
