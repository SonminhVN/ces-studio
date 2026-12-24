"""Chạy các mô hình phục hồi ảnh: ảnh vào float 0..1, ảnh ra to gấp đôi. Dùng cho Smart Denoise (engine/smartdn.py) và phục hồi
nét sau crop (engine/cropai.py).

Mỗi mô hình có ba cách chạy, kết quả như nhau: bản viết riêng bằng Rust (native/src/restore.rs, nhanh nhất trên CPU), onnxruntime
(CPU, hoặc GPU qua DirectML trên Windows), và OpenCV DNN khi thiếu cả hai. GPU chỉ được dùng khi thử thấy đúng và nhanh hơn."""
from __future__ import annotations

import os
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from autoedit import paths, sysmem
from autoedit.ai import onnxfile, ort
from autoedit.engine import native

EDGE = 8                            # mô hình bỏ bấy nhiêu điểm ảnh vào ở mép ô (chỗ đó thiếu ảnh xung quanh nên kém chính xác)
SIDE = 288                          # cỡ ô khi không chạy bằng Rust: mô hình cần mọi ô một cỡ
CELL = 12                           # chiều rộng ô phải chia hết cho số này (Rust), chiều cao phải chẵn
STOP, PAUSE = 1, 2                  # giá trị của ctl (0 = chạy), giao diện đặt từ tiến trình khác; khớp native/src/restore.rs
# run(ô, ctl): float32 h x w x 3 (0..1) -> ảnh to gấp đôi, đã bỏ lề EDGE; None = bị bỏ giữa chừng. workers: số ô chạy cùng lúc. tall: nhận ô cao
Engine = namedtuple("Engine", "run device workers tall")
_nets, _lock = {}, threading.Lock()


def rust(model):
    """Bản viết bằng Rust, mỗi luồng một ô; None nếu máy không chạy được."""
    if native.LIB is None:
        return None
    parts = [v for k, v in onnxfile.tensors(paths.read_model(model)).items() if k != "sc"]     # sc: tỉ lệ phóng, không phải trọng số
    net = native.Restore(np.concatenate(parts), (len(parts) - 5) // 3)      # lớp đầu và mỗi lớp giữa: w, bias, slope; lớp cuối: w, bias
    # dùng hết nhân (tiến trình này ưu tiên thấp hơn giao diện), trừ khi RAM ít: mỗi luồng cần thêm khoảng 30 MB
    n = min(os.cpu_count() or 1, max(2, int(sysmem.free() // 100)))
    return Engine(lambda x, ctl=None: net(x, EDGE, ctl), "CPU", n, True) if net.ok else None


def _one_by_one(f, device):
    """Mô hình tự dùng nhiều nhân (hoặc GPU): mỗi lúc một ô, trong khi luồng thứ hai hoàn thiện ô trước."""
    busy, e = threading.Lock(), 2 * EDGE

    def run(x, ctl=None):
        with busy:
            while ctl is not None and ctl.value == PAUSE:
                time.sleep(.02)
            if ctl is not None and ctl.value == STOP:
                return None
            r = f(np.ascontiguousarray(x.transpose(2, 0, 1))[None])[0]
        return np.ascontiguousarray(r[:, e:-e, e:-e].transpose(1, 2, 0))
    return Engine(run, device, 2, False)


def onnx(model, gpu=False):
    s = ort.session(model, gpu, ort.spare())
    return s and _one_by_one(lambda x: s.run(None, {"x": x})[0], "GPU (DirectML)" if gpu else "CPU")


def opencv(model):
    n = cv2.dnn.readNetFromONNX(paths.read_model(model))

    def f(x):
        n.setInput(x)
        return n.forward()
    return _one_by_one(f, "CPU (OpenCV)")


def _cpu(model):
    fast = rust(model)
    if fast:
        return fast
    try:
        return onnx(model)
    except Exception:   # noqa: BLE001   chưa cài onnxruntime hoặc thiếu thư viện hệ thống
        return opencv(model)


def _probe(e):
    """-> (kết quả một ô, giây cho mỗi ô khi chạy hết sức)."""
    x = np.random.default_rng(0).random((SIDE, SIDE, 3), np.float32)
    with ThreadPoolExecutor(e.workers) as ex:
        t = time.perf_counter()
        out = list(ex.map(e.run, [x] * e.workers))
        return out[0], (time.perf_counter() - t) / e.workers


def engine(model, gpu=True):
    """-> Engine của file mô hình. GPU chỉ được dùng khi chạy đúng như CPU và nhanh hơn, thử trên vài ô."""
    with _lock:
        if (model, gpu) not in _nets:
            best = _cpu(model)
            if gpu and ort.has_gpu():
                try:
                    g = onnx(model, True)
                    if g:
                        _probe(g)                       # lần đầu gồm cả khởi động nên không tính
                        (a, ta), (b, tb) = _probe(best), _probe(g)
                        if tb < ta and np.abs(a - b).mean() < .01:
                            best = g
                except Exception:   # noqa: BLE001   driver không chạy được: dùng CPU
                    pass
            _nets[model, gpu] = best
        return _nets[model, gpu]


def device(model, gpu=True):
    """Tên thiết bị đang chạy mô hình; "" nếu chưa chạy lần nào."""
    return _nets[model, gpu].device if (model, gpu) in _nets else ""


class Tiles:
    """Chia ảnh h x w thành các ô chồng lề `pad`, hợp với cách chạy của Engine.

    each(làm, step, ctl) chạy từng ô trên e.workers luồng: làm(kết quả mô hình đã bỏ lề, y, x) với y, x là góc phần chính của ô trên
    ảnh vào. Kết quả còn thừa `rim` điểm ảnh ra ở mỗi mép."""
    def __init__(self, e, h, w, pad=20, tall=500):
        self.e, self.h, self.w, self.pad, self.rim = e, h, w, pad, 2 * (pad - EDGE)
        core = SIDE - 2 * pad
        self.ny, self.nx = -(-h // (tall if e.tall else core)), -(-w // core)
        if e.tall:                                          # Rust: chia đều, ít lề chồng hơn; chiều cao chẵn
            self.ch, self.cw = (-(-h // self.ny) + 1) // 2 * 2, -(-w // self.nx)
        else:
            self.ch, self.cw = core, core
        self.th, self.tw = self.ch + 2 * pad, -(-(self.cw + 2 * pad) // CELL) * CELL

    def spread(self, a, m=1):
        """Thêm lề quanh ảnh (đã phóng m lần) cho mọi ô đủ cỡ."""
        p = self.pad
        return cv2.copyMakeBorder(a, m * p, m * (self.ny * self.ch - self.h + p), m * p,
                                  m * ((self.nx - 1) * self.cw + self.tw - p - self.w), cv2.BORDER_REPLICATE)

    def each(self, img, work, step=None, ctl=None):
        """img: ảnh vào đã qua spread(). step(tỉ lệ đã xong 0..1): trả True để dừng. -> False nếu bị dừng giữa chừng."""
        stop, n = threading.Event(), self.ny * self.nx

        def one(i):
            if stop.is_set():
                return
            y, x = i // self.nx * self.ch, i % self.nx * self.cw
            r = self.e.run(img[y:y + self.th, x:x + self.tw], ctl)
            if r is None:
                stop.set()
            else:
                work(r, y, x)
        with ThreadPoolExecutor(self.e.workers) as ex:
            for k, _ in enumerate(ex.map(one, range(n))):
                if step and not stop.is_set() and step((k + 1) / n):
                    stop.set()                              # các ô chưa chạy thoát ngay, ô đang chạy thì chạy nốt
        return not stop.is_set()
