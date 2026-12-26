"""Đổi hai mô hình .tflite sang .onnx cho bản Rust (thư mục ai/): python3 tools/doi_tflite_onnx.py. Cần gói onnx.

  scene_lite0.onnx     nhận cảnh (EfficientNet-Lite0), chỉ giữ phần rút đặc trưng, bỏ lớp đoán 1000 nhãn
  face_landmarks.onnx  478 điểm trên khuôn mặt (MediaPipe Face Landmarker)

Trọng số ghi float16. File .tflite là một flatbuffer; ở đây chỉ đọc vừa đủ các bảng cần tới (schema.fbs của TensorFlow Lite). Kết quả được so
với bản gốc chạy bằng OpenCV."""
import os
import struct
import sys

import numpy as np
from onnx import TensorProto, checker, helper, numpy_helper

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "autoedit", "models")
ADD, AVG_POOL, CONV, DEPTHWISE, DEQUANTIZE, LOGISTIC, MAX_POOL, RESHAPE, PAD, PRELU = 0, 1, 3, 4, 6, 14, 17, 22, 34, 54
RELU6 = 3
HALF = 1                       # kiểu float16 trong bảng Tensor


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


def convert(src, dst, size, until=None, outputs=()):
    """until: dừng ở phép tính này, kết quả tên "look". outputs: tên đặt cho các đầu ra, theo thứ tự trong file."""
    with open(os.path.join(MODELS, src), "rb") as f:
        d = f.read()
    model = Table(d, struct.unpack_from("<I", d, 0)[0])
    codes = [max(c.num(0, "<b"), c.num(3)) for c in model.tables(1)]
    buffers, graph = model.tables(4), model.tables(2)[0]
    tensors, nodes, init, whole, done = graph.tables(0), [], [], {}, set()
    shape = lambda t: [int(v) for v in tensors[t].array(0)]

    def raw(t, kind=None):
        t = whole.get(t, t)                                        # float16 được giải ra float32 bằng DEQUANTIZE: đọc thẳng bản gốc
        kind = kind or (np.float16 if tensors[t].num(1, "<b") == HALF else np.float32)
        return np.frombuffer(buffers[tensors[t].num(2, "<I")].array(0, np.uint8).tobytes(), kind).reshape(shape(t))

    def const(t, perm=None, like=None):
        v = raw(t)
        v = v if perm is None else v.transpose(perm)
        v = v if like is None else v.reshape(like)
        name = f"w{t}"
        if name in done:                                          # nhiều lớp dùng chung một bộ số
            return name
        done.add(name)
        init.append(numpy_helper.from_array(np.ascontiguousarray(v).astype(np.float16), name + "_16"))
        nodes.append(helper.make_node("Cast", [name + "_16"], [name], to=TensorProto.FLOAT))
        return name

    def same(size, k, s):
        need = max(0, (-(-size // s) - 1) * s + k - size)
        return need // 2, need - need // 2

    def out(op, inputs, t, act=0, **attr):
        """Thêm một phép tính, kèm hàm kích hoạt gộp trong nó."""
        name = f"t{t}"
        nodes.append(helper.make_node(op, inputs, [name + ("_raw" if act else "")], **attr))
        if act:
            assert act == RELU6, act
            nodes.append(helper.make_node("Clip", [name + "_raw", "zero", "six"], [name]))
    init.extend([numpy_helper.from_array(np.float32(0), "zero"), numpy_helper.from_array(np.float32(6), "six")])
    for op in graph.tables(3):
        code, (x, *rest), (y, *_) = codes[op.num(0, "<I")], op.array(1), op.array(2)
        o = op.table(4) if op._slot(4) else None
        if code == until:
            nodes.append(helper.make_node("GlobalAveragePool", [f"t{x}"], ["look"]))
            break
        if code == DEQUANTIZE:
            whole[y] = x
        elif code == ADD:
            out("Add", [f"t{x}", f"t{rest[0]}"], y, o.num(0, "<b") if o else 0)
        elif code in (CONV, DEPTHWISE):
            _, H, W, C = shape(x)
            sw, sh = o.num(1, default=1), o.num(2, default=1)
            deep = code == DEPTHWISE
            _n, kh, kw, _c = shape(rest[0])
            pads = [0] * 4 if o.num(0, "<b") else [v for p in zip(same(H, kh, sh), same(W, kw, sw)) for v in p]
            out("Conv", [f"t{x}", const(rest[0], (3, 0, 1, 2) if deep else (0, 3, 1, 2)), const(rest[1])], y, o.num(4 if deep else 3, "<b"),
                kernel_shape=[kh, kw], strides=[sh, sw], pads=pads, group=C if deep else 1)
        elif code == MAX_POOL:
            _, H, W, _c = shape(x)
            sw, sh, kw, kh = (o.num(i, default=1) for i in (1, 2, 3, 4))
            pads = [0] * 4 if o.num(0, "<b") else [v for p in zip(same(H, kh, sh), same(W, kw, sw)) for v in p]
            out("MaxPool", [f"t{x}"], y, o.num(5, "<b"), kernel_shape=[kh, kw], strides=[sh, sw], pads=pads)
        elif code == PRELU:
            out("PRelu", [f"t{x}", const(rest[0], like=(-1, 1, 1))], y)
        elif code == PAD:
            p = raw(rest[0], np.int32)[[0, 3, 1, 2]]                       # NHWC -> NCHW
            init.append(numpy_helper.from_array(np.int64([*p[:, 0], *p[:, 1]]), f"p{y}"))
            out("Pad", [f"t{x}", f"p{y}"], y)
        elif code == LOGISTIC:
            out("Sigmoid", [f"t{x}"], y)
        elif code == RESHAPE:
            out("Flatten", [f"t{x}"], y)
        else:
            sys.exit(f"phép tính lạ: {code}")
    first = int(graph.array(1)[0])
    ends = [f"t{int(t)}" for t in graph.array(2)] if until is None else ["look"]
    if outputs:
        for t, name in zip(ends, outputs):
            nodes.append(helper.make_node("Flatten", [t], [name]))
        ends = list(outputs)
    g = helper.make_graph(nodes, "g", [helper.make_tensor_value_info(f"t{first}", TensorProto.FLOAT, [1, 3, size, size])],
                          [helper.make_tensor_value_info(n, TensorProto.FLOAT, [1, "n"] if outputs else [1, "n", 1, 1]) for n in ends], init)
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
    checker.check_model(m)
    dst = os.path.join(ROOT, "ai", "models", dst)
    with open(dst, "wb") as f:
        f.write(m.SerializeToString())
    print(dst, f"{os.path.getsize(dst) / 1e6:.1f} MB")
    return d, m.SerializeToString(), f"t{first}"


def convert_mixer(src, dst):
    """Mô hình biểu cảm (52 số, từ 146 mốc trên mặt): không có tích chập thật, chỉ có nhân ma trận, nên đổi thẳng từng phép tính."""
    with open(os.path.join(MODELS, src), "rb") as f:
        d = f.read()
    model = Table(d, struct.unpack_from("<I", d, 0)[0])
    codes = [max(c.num(0, "<b"), c.num(3)) for c in model.tables(1)]
    buffers, graph = model.tables(4), model.tables(2)[0]
    tensors, nodes, init, whole = graph.tables(0), [], [], {}
    kinds = {0: np.float32, 1: np.float16, 2: np.int32}

    def raw(t):
        t = whole.get(t, t)
        v = np.frombuffer(buffers[tensors[t].num(2, "<I")].array(0, np.uint8).tobytes(), kinds[tensors[t].num(1, "<b")])
        return v.reshape([int(n) for n in tensors[t].array(0)])

    def name(t):
        if (t in whole or buffers[tensors[t].num(2, "<I")].array(0, np.uint8).size) and not any(i.name == f"t{t}" for i in init):
            v = raw(t)
            init.append(numpy_helper.from_array(np.ascontiguousarray(v.astype(np.float32) if v.dtype != np.int32 else v.astype(np.int64)), f"t{t}"))
        return f"t{t}"

    def add(op, inputs, y, **attr):
        nodes.append(helper.make_node(op, inputs, [f"t{y}"], **attr))

    def put(n, v):
        init.append(numpy_helper.from_array(np.asarray(v), n))
        return n
    two = {0: "Add", 18: "Mul", 41: "Sub", 42: "Div"}
    for op in graph.tables(3):
        code, xs, y = codes[op.num(0, "<I")], [int(v) for v in op.array(1)], int(op.array(2)[0])
        o = op.table(4) if op._slot(4) else None
        if code == DEQUANTIZE:
            whole[y] = xs[0]
        elif code in two:
            add(two[code], [name(xs[0]), name(xs[1])], y)
        elif code == 99:                                                     # (a - b)^2
            nodes.append(helper.make_node("Sub", [name(xs[0]), name(xs[1])], [f"d{y}"]))
            add("Mul", [f"d{y}", f"d{y}"], y)
        elif code == 40:
            add("ReduceMean", [name(xs[0])], y, axes=[int(v) for v in raw(xs[1]).ravel()], keepdims=1)
        elif code == 74:
            add("ReduceSum", [name(xs[0]), name(xs[1])], y, keepdims=1)
        elif code == 75:
            add("Sqrt", [name(xs[0])], y)
        elif code == 76:
            nodes.append(helper.make_node("Sqrt", [name(xs[0])], [f"q{y}"]))
            add("Div", [put(f"one{y}", np.float32(1)), f"q{y}"], y)
        elif code == 59:
            add("Neg", [name(xs[0])], y)
        elif code == LOGISTIC:
            add("Sigmoid", [name(xs[0])], y)
        elif code == RESHAPE:
            add("Reshape", [name(xs[0]), put(f"to{y}", np.int64(tensors[y].array(0)))], y)
        elif code == 39:
            add("Transpose", [name(xs[0])], y, perm=[int(v) for v in raw(xs[1])])
        elif code == 2:
            add("Concat", [name(x) for x in xs], y, axis=o.num(0))
        elif code == 45:                                                     # mọi lát cắt ở đây đều lấy theo cỡ ra, bước 1
            a, n = raw(xs[1]).astype(np.int64), [int(v) for v in tensors[xs[0]].array(0)]
            to = [int(v) for v in tensors[y].array(0)]
            if len(to) == len(n):
                put(f"e{y}", np.int64([p + q for p, q in zip(a, to)]))
                add("Slice", [name(xs[0]), put(f"b{y}", a), f"e{y}"], y)
            else:
                add("Reshape", [name(xs[0]), put(f"to{y}", np.int64(to))], y)
        elif code == CONV:                                                   # nhân ma trận 1 x 1 trên chiều cuối
            w = raw(xs[1])
            assert w.shape[1:3] == (1, 1) and o.num(3, "<b") in (0, 1), (w.shape, o.num(3, "<b"))
            nodes.append(helper.make_node("MatMul", [name(xs[0]), put(f"w{y}", np.ascontiguousarray(w[:, 0, 0].T).astype(np.float32))], [f"m{y}"]))
            act = o.num(3, "<b")
            nodes.append(helper.make_node("Add", [f"m{y}", name(xs[2])], [f"r{y}" if act else f"t{y}"]))
            if act:
                add("Relu", [f"r{y}"], y)
        else:
            sys.exit(f"phép tính lạ: {code}")
    first, last = int(graph.array(1)[0]), int(graph.array(2)[0])
    nodes.insert(0, helper.make_node("Reshape", ["x", put("tox", np.int64([1, 146, 2]))], [f"t{first}"]))      # mọi mô hình khác nhận vào bốn chiều
    g = helper.make_graph(nodes, "g", [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 1, 146, 2])], [helper.make_tensor_value_info(f"t{last}", TensorProto.FLOAT, [52])], init)
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
    checker.check_model(m)
    half(m)
    dst = os.path.join(ROOT, "ai", "models", dst)
    with open(dst, "wb") as f:
        f.write(m.SerializeToString())
    print(dst, f"{os.path.getsize(dst) / 1e6:.1f} MB", f"ra t{last}")
    return d, m.SerializeToString()


def half(m):
    """Ghi các bảng số lớn bằng float16, lúc nạp đổi lại float32."""
    new = []
    for i, t in enumerate(list(m.graph.initializer)):
        v = numpy_helper.to_array(t)
        if v.dtype == np.float32 and v.size > 64:
            n = t.name
            m.graph.initializer[i].CopyFrom(numpy_helper.from_array(v.astype(np.float16), n + "_16"))
            new.append(helper.make_node("Cast", [n + "_16"], [n], to=TensorProto.FLOAT))
    old = list(m.graph.node)
    del m.graph.node[:]
    m.graph.node.extend(new + old)


def compare(d, m, x, first, theirs):
    """x: ảnh vào (h, w, 3); theirs: tên các đầu ra của bản .tflite trong OpenCV, theo thứ tự đầu ra của bản .onnx."""
    import cv2
    import onnxruntime as ort
    net = cv2.dnn.readNetFromTFLite(np.frombuffer(d, np.uint8))
    net.setInput(cv2.dnn.blobFromImage(x))
    for a, b in zip(net.forward(theirs), ort.InferenceSession(m).run(None, {first: x.transpose(2, 0, 1)[None]})):
        print(f"  lệch lớn nhất {np.abs(a.ravel() - b.ravel()).max():.4f} trên thang {np.abs(a).max():.2f}")


def main():
    import cv2
    noise = lambda n: cv2.GaussianBlur(np.random.default_rng(1).random((n, n, 3), np.float32), (0, 0), 6)
    d, m, first = convert("scene_efficientnet_lite0.tflite", "scene_lite0.onnx", 224, until=AVG_POOL)
    compare(d, m, noise(224) * 6 - 3, first, ["efficientnet-lite0/model/head/Squeeze1"])
    d, m, first = convert("face_landmarks.tflite", "face_landmarks.onnx", 256, outputs=("points", "sure", "side"))
    compare(d, m, np.clip(noise(256) * 3 - 1, 0, 1), first, ["Identity"])
    moods()


def moods():
    import cv2
    import onnxruntime as ort
    d, m = convert_mixer("face_blendshapes.tflite", "face_moods.onnx")
    net, s = cv2.dnn.readNetFromTFLite(np.frombuffer(d, np.uint8)), ort.InferenceSession(m)
    for seed in range(3):
        x = np.random.default_rng(seed).random((1, 146, 2), np.float32) * 200 + 50
        net.setInput(x)
        print(f"  lệch lớn nhất {np.abs(net.forward().ravel() - s.run(None, {"x": x[None]})[0].ravel()).max():.5f}")


if __name__ == "__main__":
    main()
