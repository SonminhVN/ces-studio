#!/bin/bash
# Lấy các file .dll đi kèm bản Windows: thu_vien_windows.sh <thư mục ra>. Cần: curl, python.
# onnxruntime.dll chạy AI nhanh (ai/src/fast.rs), và bộ chạy C++ của Microsoft mà nó cần; lấy từ gói chính thức trên PyPI, so mã băm.
# Thiếu các file này thì app vẫn chạy, phần AI chậm hơn.
set -eu
P=https://files.pythonhosted.org/packages; PY=$(command -v python3 || command -v python); mkdir -p "$1"; cd "$1"
lay() { # <địa chỉ> <sha256> <thư mục trong gói> <các file...>
    local ma=$2 trong=$3; [ -f "$ma.whl" ] || curl -fsS -o "$ma.whl" "$1"
    echo "$ma  $ma.whl" | sha256sum -c --quiet
    shift 3; "$PY" - "$ma.whl" "${@/#/$trong/}" << 'HET'
import os, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for n in sys.argv[2:]:
    open(os.path.basename(n), "wb").write(z.read(n))
HET
}
lay $P/e1/3b/66b424c63fa92dfaa48d1719efaae66fc8c256b9426a832eda51d8dfe1e9/onnxruntime-1.29.0-cp313-cp313-win_amd64.whl \
    2945e1f82f81f27e88decea88c7861f45baea23818950d467bf3909aa303119e onnxruntime capi/onnxruntime.dll LICENSE ThirdPartyNotices.txt
lay $P/d7/6e/afda9ab9c5a148af65ac154815b1a857407e35c3b9a629bf08bceb308ff2/shiboken6-6.12.1-cp310-abi3-win_amd64.whl \
    2f1946526681a6b18c5cb9bc3dd40c30d1eb1e074d5ae092ab05ecdd9b50b8ff shiboken6 msvcp140.dll msvcp140_1.dll vcruntime140.dll vcruntime140_1.dll
cat LICENSE ThirdPartyNotices.txt > GIAY_PHEP_ONNX.txt
