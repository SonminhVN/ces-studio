"""Chạy mô hình ONNX bằng onnxruntime: CPU, hoặc GPU qua DirectML trên Windows.

Nhanh hơn OpenCV DNN khoảng 2-3 lần trên CPU mà kết quả như nhau. Thiếu onnxruntime thì nơi gọi tự về OpenCV."""
from __future__ import annotations

import os
import time


def has_gpu():
    try:
        import onnxruntime as ort
        return "DmlExecutionProvider" in ort.get_available_providers()
    except Exception:  # noqa: BLE001   chưa cài onnxruntime hoặc thiếu thư viện hệ thống
        return False


def session(model, gpu=False, threads=1):
    """model: đường dẫn hoặc nội dung file .onnx. -> InferenceSession; None khi cần GPU mà máy không có DirectML."""
    import onnxruntime as ort
    ort.set_default_logger_severity(3)
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    prov = ["CPUExecutionProvider"]
    if gpu:
        if not has_gpu():
            return None
        o.enable_mem_pattern = False                                # DirectML yêu cầu
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        prov.insert(0, ("DmlExecutionProvider", {"performance_preference": "high_performance", "device_filter": "gpu"}))
    s = ort.InferenceSession(model, o, providers=prov)
    return None if gpu and "DmlExecutionProvider" not in s.get_providers() else s


def spare(leave=1):
    """Số luồng dùng được khi chừa lại vài nhân cho giao diện."""
    return max(1, (os.cpu_count() or 2) - leave)


def clock(f, reps=1):
    """-> (kết quả, giây nhanh nhất). Lần đầu gồm cả khởi động nên không tính."""
    f()
    best = 1e9
    for _ in range(reps):
        t = time.perf_counter()
        r = f()
        best = min(best, time.perf_counter() - t)
    return r, best
