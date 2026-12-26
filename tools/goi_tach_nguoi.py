"""Mô hình tách người của bản 1.x (u2net_human_seg.onnx, số 16 bit) -> ai/models/person.onnx cho bản 2.0: chỉ giữ đầu ra chính, trọng số ghi bằng
số 8 bit theo từng kênh nên file còn một nửa; lúc chạy vẫn tính bằng số thực.

    python3 tools/goi_tach_nguoi.py"""
import os
import tempfile

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T, helper, numpy_helper

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = onnx.load(os.path.join(HERE, "autoedit", "models", "u2net_human_seg.onnx"))
del m.graph.output[1:]
for i, n in enumerate((1, 3, 320, 320)):
    m.graph.input[0].type.tensor_type.shape.dim[i].dim_value = n
with tempfile.TemporaryDirectory() as d:                      # cỡ vào cố định: các bước tính cỡ được tính sẵn, trọng số thành số 32 bit
    o = ort.SessionOptions()
    o.graph_optimization_level, o.optimized_model_filepath = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC, os.path.join(d, "gon.onnx")
    ort.InferenceSession(m.SerializeToString(), o, providers=["CPUExecutionProvider"])
    m = onnx.load(o.optimized_model_filepath)
g = m.graph
init, new = {i.name: i for i in g.initializer}, []
for n in g.node:
    w = init.get(n.input[1]) if n.op_type == "Conv" else None
    if w is not None and w.name in init:
        a = numpy_helper.to_array(w)
        k = np.maximum(np.abs(a).max((1, 2, 3), keepdims=True), 1e-9) / 127
        g.initializer.remove(w)
        g.initializer.extend([numpy_helper.from_array(np.round(a / k).astype(np.int8), w.name), numpy_helper.from_array(k.astype(np.float32), w.name + "_k")])
        new += [helper.make_node("Cast", [w.name], [w.name + "_f"], to=T.FLOAT), helper.make_node("Mul", [w.name + "_f", w.name + "_k"], [w.name + "_w"])]
        n.input[1] = w.name + "_w"
    new.append(n)
names = {g.input[0].name: "image", g.output[0].name: "person"}
for n in new:
    n.input[:], n.output[:] = [names.get(i, i) for i in n.input], [names.get(i, i) for i in n.output]
g.input[0].name, g.output[0].name = "image", "person"
del g.node[:]
g.node.extend(new)
del m.opset_import[1:]
onnx.checker.check_model(m)
to = os.path.join(HERE, "ai", "models", "person.onnx")
onnx.save(m, to)
print(to, os.path.getsize(to) / 1e6, "MB,", {n.op_type for n in g.node})
