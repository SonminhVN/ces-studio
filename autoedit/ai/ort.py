"""Chạy mô hình ONNX bằng onnxruntime: CPU, hoặc GPU qua DirectML trên Windows.

Nhanh hơn OpenCV DNN khoảng 2-3 lần trên CPU mà kết quả như nhau. Thiếu onnxruntime thì nơi gọi tự về OpenCV."""
from __future__ import annotations

import os
import threading
import time

import numpy as np

from autoedit import paths, sysmem


TIGHT = 1000                    # MB: còn ít RAM hơn mức này thì mô hình lớn chạy kiểu tiết kiệm nhất


def has_gpu():
    try:
        import onnxruntime as ort
        return "DmlExecutionProvider" in ort.get_available_providers()
    except Exception:  # noqa: BLE001   chưa cài onnxruntime hoặc thiếu thư viện hệ thống
        return False


def session(model, gpu=False, threads=1, lean=False):
    """model: đường dẫn hoặc nội dung file .onnx. -> InferenceSession; None khi cần GPU mà máy không có DirectML.
    lean: mô hình lớn chạy ít lượt. Bỏ kho nhớ riêng và bản chép trọng số của onnxruntime: U²-Net từ 1126 còn 731 MB, tốc độ
    và kết quả y như cũ. RAM sắp hết thì bỏ thêm bước đổi cách xếp điểm ảnh: còn 570 MB, chậm hơn khoảng 40%."""
    import onnxruntime as ort
    ort.set_default_logger_severity(3)
    ort.disable_telemetry_events()
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    prov = ["CPUExecutionProvider"]
    if lean and not gpu:
        o.enable_cpu_mem_arena = False
        o.add_session_config_entry("session.disable_prepacking", "1")
        if sysmem.free() < TIGHT:
            o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
    if gpu:
        if not has_gpu():
            return None
        o.enable_mem_pattern = False                                # DirectML yêu cầu
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        prov.insert(0, ("DmlExecutionProvider", {"performance_preference": "high_performance", "device_filter": "gpu"}))
    s = ort.InferenceSession(model, o, providers=prov)
    return None if gpu and "DmlExecutionProvider" not in s.get_providers() else s


cap = 0                         # số luồng tối đa của tiến trình này, 0 = không chặn (các tiến trình phân tích, xuất chạy song song: 1)
on = frozenset()                # tên các mô hình đang chạy GPU ở tiến trình này


def spare(leave=1):
    """Số luồng dùng được khi chừa lại vài nhân cho giao diện."""
    n = max(1, (os.cpu_count() or 2) - leave)
    return min(n, cap) if cap else n


class Net:
    """Mô hình .onnx một đầu vào, một đầu ra. Chạy GPU nếu `on` có tên nó, không thì CPU; thiếu onnxruntime thì dùng OpenCV.
    Chỉ bật GPU ở tiến trình phụ: driver có làm sập thì app vẫn sống. GPU lỗi giữa chừng thì tự về CPU."""

    def __init__(self, name, file, threads=spare):
        self.name, self.file, self.threads = name, file, threads
        self.lock, self.made, self.bad = threading.Lock(), {}, False

    def _make(self, gpu):
        data = paths.read_model(paths.model(self.file))
        try:
            s = session(data.tobytes(), gpu, 1 if gpu else self.threads())
            name = s.get_inputs()[0].name

            def run(x):
                return s.run(None, {name: x})[0]
            if not gpu:
                return run
        except Exception:  # noqa: BLE001
            if gpu:
                raise
            import cv2
            n = cv2.dnn.readNetFromONNX(data)

            def run(x):
                n.setInput(x)
                return n.forward()
        use = threading.Lock()                              # DirectML và OpenCV: mỗi lúc một lượt

        def one(x):
            with use:
                return run(x)
        return one

    def get(self, gpu):
        with self.lock:
            f = self.made.get(gpu)
            if f is None:
                f = self.made[gpu] = self._make(gpu)
        return f

    def __call__(self, x):
        if self.name in on and not self.bad:
            try:
                return self.get(True)(x)
            except Exception:  # noqa: BLE001
                self.bad = True
        return self.get(False)(x)

    def release(self):
        """Trả lại bộ nhớ của mô hình."""
        with self.lock:
            self.made = {}

    def benchmark(self, x, near=.03):
        """-> (ms CPU một luồng, ms GPU). GPU None nếu không có, bị lỗi, hoặc ra kết quả khác CPU quá `near`."""
        old, self.threads = self.threads, lambda: 1
        self.release()
        try:
            a, cpu = clock(lambda: self.get(False)(x), 3)
        finally:
            self.threads = old
            self.release()
        if not has_gpu():
            return cpu * 1000, None
        try:
            b, gpu = clock(lambda: self.get(True)(x), 5)
        except Exception:  # noqa: BLE001
            return cpu * 1000, None
        finally:
            self.release()
        return cpu * 1000, gpu * 1000 if np.abs(a - b).max() < near * max(1.0, float(np.abs(a).max())) else None


def clock(f, reps=1):
    """-> (kết quả, giây nhanh nhất). Lần đầu gồm cả khởi động nên không tính."""
    f()
    best = 1e9
    for _ in range(reps):
        t = time.perf_counter()
        r = f()
        best = min(best, time.perf_counter() - t)
    return r, best
