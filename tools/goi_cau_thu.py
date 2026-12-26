"""Các mô hình của phần Nhận dạng cầu thủ, từ bản 1.x sang bản 2.0:
  face_sface.onnx    -> ai/models/face_mark.onnx  bỏ bước Dropout (chỉ dùng lúc huấn luyện)
  players_usual.npz  -> ai/models/players.bin     các số đo sẵn, ghi thẳng thành số thực
  scene_lite0.onnx   thêm đầu ra t129: lớp giữa của mạng (blocks_7/Add), nơi còn thấy số áo, viền áo

    python3 tools/goi_cau_thu.py"""
import os

import numpy as np
import onnx
from onnx import TensorProto as T, helper

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
old, new = os.path.join(HERE, "autoedit", "models"), os.path.join(HERE, "ai", "models")

m = onnx.load(os.path.join(old, "face_sface.onnx"))
swap = {n.output[0]: n.input[0] for n in m.graph.node if n.op_type == "Dropout"}
keep = [n for n in m.graph.node if n.op_type != "Dropout"]
for n in keep:
    n.input[:] = [swap.get(i, i) for i in n.input]
del m.graph.node[:]
m.graph.node.extend(keep)
onnx.checker.check_model(m)
onnx.save(m, os.path.join(new, "face_mark.onnx"))

d = np.load(os.path.join(old, "players_usual.npz"))
np.concatenate([d[k].astype("<f4").ravel() for k in ("mean", "std", "person", "series")]).tofile(os.path.join(new, "players.bin"))

path = os.path.join(new, "scene_lite0.onnx")
m = onnx.load(path)
if "t129" not in [o.name for o in m.graph.output]:
    m.graph.output.append(helper.make_tensor_value_info("t129", T.FLOAT, [1, 80, 14, 14]))
    onnx.checker.check_model(m)
    onnx.save(m, path)
print("xong")
