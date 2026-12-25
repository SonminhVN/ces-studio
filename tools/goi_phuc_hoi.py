"""Trọng số của Smart Denoise và phục hồi nét sau crop, từ autoedit/models/*.onnx thành ai/models/*.bin cho bản 2.0: các số f32 nối liền theo thứ tự lớp.
Chạy lại khi mô hình đổi: python3 tools/goi_phuc_hoi.py"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from autoedit import paths                       # noqa: E402
from autoedit.ai import onnxfile                 # noqa: E402

for name in ("denoise_x2", "crop_x2"):
    w = onnxfile.tensors(paths.read_model(os.path.join(HERE, "autoedit", "models", name + ".onnx")))
    a = np.concatenate([v.ravel() for k, v in w.items() if k != "sc"]).astype("<f4")          # sc: tỉ lệ phóng, không phải trọng số
    a.tofile(os.path.join(HERE, "ai", "models", name + ".bin"))
    print(name, a.size)
