"""Đọc trọng số trong file .onnx mà không cần onnxruntime, cho phần chạy mô hình viết bằng Rust (native.Restore).

File .onnx là protobuf: mỗi trường gồm một số (số hiệu trường * 8 + kiểu) rồi tới nội dung."""
from __future__ import annotations

import numpy as np

GRAPH, INITIALIZER = 7, 5                       # ModelProto.graph, GraphProto.initializer
DATA_TYPE, NAME, RAW_DATA = 2, 8, 9             # TensorProto
FLOAT = 1


def _fields(data):
    """-> từng (số hiệu trường, giá trị): số nguyên, hoặc memoryview với chuỗi byte và phần lồng nhau."""
    i, n = 0, len(data)

    def number():
        nonlocal i
        value = shift = 0
        while True:
            b = data[i]
            i += 1
            value |= (b & 127) << shift
            shift += 7
            if b < 128:
                return value
    while i < n:
        tag = number()
        kind = tag & 7
        if kind == 0:
            value = number()
        else:
            size = number() if kind == 2 else 8 if kind == 1 else 4
            value = data[i:i + size]
            i += size
        yield tag >> 3, value


def tensors(blob):
    """-> {tên: mảng float32 một chiều} theo đúng thứ tự trong file."""
    graph = next(v for k, v in _fields(memoryview(blob)) if k == GRAPH)
    out = {}
    for k, v in _fields(graph):
        if k == INITIALIZER:
            t = dict(_fields(v))
            if t.get(DATA_TYPE) == FLOAT and RAW_DATA in t:
                out[bytes(t[NAME]).decode()] = np.frombuffer(t[RAW_DATA], np.float32)
    return out
