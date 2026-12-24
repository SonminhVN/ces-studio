"""Đổi mô hình nhận cảnh (EfficientNet-Lite0, .tflite) sang .onnx cho bản Rust, chỉ giữ phần rút đặc trưng (bỏ lớp đoán 1000 nhãn):
python3 tools/doi_canh_onnx.py. Cần gói onnx. Trọng số ghi float16. Ra ai/models/scene_lite0.onnx.

File .tflite là một flatbuffer; ở đây chỉ đọc vừa đủ các bảng cần tới (schema.fbs của TensorFlow Lite)."""
import os
import struct
import sys

import numpy as np
from onnx import TensorProto, checker, helper, numpy_helper

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "autoedit", "models")
ADD, AVG_POOL, CONV, DEPTHWISE = 0, 1, 3, 4
RELU6 = 3


class Table:
    """Một bảng flatbuffer tại vị trí `at`."""
    def __init__(self, d, at):
        self.d, self.at = d, at
        self.vt = at - struct.unpack_from("<i", d, at)[0]
        self.n = struct.unpack_from("<H", d, self.vt)[0] // 2 - 2

    def _slot(self, i):
        o = struct.unpack_from("<H", self.d, self.vt + 4 + 2 * i)[0] if i < self.n else 0
        return self.at + o if o else None

    def num(self, i, kind="<i", default=0):
        p = self._slot(i)
        return default if p is None else struct.unpack_from(kind, self.d, p)[0]

    def _ref(self, p):
        return p + struct.unpack_from("<I", self.d, p)[0]

    def table(self, i):
        return Table(self.d, self._ref(self._slot(i)))

    def tables(self, i):
        p = self._ref(self._slot(i))
        return [Table(self.d, self._ref(p + 4 + 4 * k)) for k in range(struct.unpack_from("<I", self.d, p)[0])]

    def array(self, i, kind=np.int32):
        p = self._slot(i)
        if p is None:
            return np.zeros(0, kind)
        p = self._ref(p)
        n = struct.unpack_from("<I", self.d, p)[0]
        return np.frombuffer(self.d, kind, n if kind != np.uint8 else n, p + 4)


def main():
    with open(os.path.join(MODELS, "scene_efficientnet_lite0.tflite"), "rb") as f:
        d = f.read()
    model = Table(d, struct.unpack_from("<I", d, 0)[0])
    codes = [max(c.num(0, "<b"), c.num(3)) for c in model.tables(1)]
    buffers, graph = model.tables(4), model.tables(2)[0]
    tensors, nodes, init = graph.tables(0), [], []
    shape = lambda t: [int(v) for v in tensors[t].array(0)]

    def const(t, perm=None, name=None):
        v = np.frombuffer(buffers[tensors[t].num(2, "<I")].array(0, np.uint8).tobytes(), np.float32).reshape(shape(t))
        v = v if perm is None else v.transpose(perm)
        name = name or f"w{t}"
        init.append(numpy_helper.from_array(np.ascontiguousarray(v).astype(np.float16), name + "_16"))
        nodes.append(helper.make_node("Cast", [name + "_16"], [name], to=TensorProto.FLOAT))
        return name

    def same(size, k, s):
        need = max(0, (-(-size // s) - 1) * s + k - size)
        return need // 2, need - need // 2

    def out(op, inputs, t, act, **attr):
        """Thêm một phép tính, kèm hàm kích hoạt gộp trong nó."""
        name = f"t{t}"
        nodes.append(helper.make_node(op, inputs, [name + ("_raw" if act else "")], **attr))
        if act:
            assert act == RELU6, act
            nodes.append(helper.make_node("Clip", [name + "_raw", "zero", "six"], [name]))
    init.extend([numpy_helper.from_array(np.float32(0), "zero"), numpy_helper.from_array(np.float32(6), "six")])
    for op in graph.tables(3):
        code, (x, *rest), (y, *_) = codes[op.num(0, "<I")], op.array(1), op.array(2)
        if code == ADD:
            out("Add", [f"t{x}", f"t{rest[0]}"], y, op.table(4).num(0, "<b"))
        elif code in (CONV, DEPTHWISE):
            o, (_, H, W, C) = op.table(4), shape(x)
            sw, sh = o.num(1, default=1), o.num(2, default=1)
            deep = code == DEPTHWISE
            _n, kh, kw, _c = shape(rest[0])
            pads = [0] * 4 if o.num(0, "<b") else [v for p in zip(same(H, kh, sh), same(W, kw, sw)) for v in p]
            out("Conv", [f"t{x}", const(rest[0], (3, 0, 1, 2) if deep else (0, 3, 1, 2)), const(rest[1])], y, o.num(4 if deep else 3, "<b"),
                kernel_shape=[kh, kw], strides=[sh, sw], pads=pads, group=C if deep else 1)
        elif code == AVG_POOL:                                  # hết phần rút đặc trưng
            nodes.append(helper.make_node("GlobalAveragePool", [f"t{x}"], ["look"]))
            break
        else:
            sys.exit(f"phép tính lạ: {code}")
    first = int(graph.array(1)[0])
    g = helper.make_graph(nodes, "scene", [helper.make_tensor_value_info(f"t{first}", TensorProto.FLOAT, [1, 3, 224, 224])],
                          [helper.make_tensor_value_info("look", TensorProto.FLOAT, [1, 1280, 1, 1])], init)
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
    checker.check_model(m)
    dst = os.path.join(ROOT, "ai", "models", "scene_lite0.onnx")
    with open(dst, "wb") as f:
        f.write(m.SerializeToString())
    print(dst, f"{os.path.getsize(dst) / 1e6:.1f} MB")
    # so với bản gốc chạy bằng OpenCV
    import cv2
    net = cv2.dnn.readNetFromTFLite(np.frombuffer(d, np.uint8))
    import onnxruntime as ort
    s = ort.InferenceSession(m.SerializeToString())
    x = cv2.GaussianBlur(np.random.default_rng(1).random((224, 224, 3), np.float32), (0, 0), 6) * 6 - 3
    net.setInput(cv2.dnn.blobFromImage(x))
    a, b = net.forward("efficientnet-lite0/model/head/Squeeze1").ravel(), s.run(None, {f"t{first}": x.transpose(2, 0, 1)[None]})[0].ravel()
    print(f"lệch lớn nhất {np.abs(a - b).max():.4f} trên thang {np.abs(a).max():.2f}")


if __name__ == "__main__":
    main()
