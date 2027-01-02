#!/bin/bash
# Lấy bộ chạy AI đi kèm bản macOS: thu_vien_mac.sh <arm64 | x86_64> <thư mục ra>. Cần: curl, python3.
# libonnxruntime.dylib lấy từ gói chính thức trên PyPI, so mã băm. Bản 1.23.2 là bản cuối có cho chip Intel và chạy được trên macOS 13, nên dùng cho cả hai chip.
# Thiếu file này thì app vẫn chạy, phần AI chậm hơn.
set -eu
P=https://files.pythonhosted.org/packages; mkdir -p "$2"; cd "$2"
case "$1" in
    arm64) U=$P/3d/41/fba0cabccecefe4a1b5fc8020c44febb334637f133acefc7ec492029dd2c/onnxruntime-1.23.2-cp313-cp313-macosx_13_0_arm64.whl; M=2ff531ad8496281b4297f32b83b01cdd719617e2351ffe0dba5684fb283afa1f;;
    x86_64) U=$P/fe/f9/2d49ca491c6a986acce9f1d1d5fc2099108958cc1710c28e89a032c9cfe9/onnxruntime-1.23.2-cp313-cp313-macosx_13_0_x86_64.whl; M=162f4ca894ec3de1a6fd53589e511e06ecdc3ff646849b62a9da7489dee9ce95;;
    *) echo "Không biết loại chip $1"; exit 1;;
esac
curl -fsS -o goi.whl "$U"; echo "$M  goi.whl" | shasum -a 256 -c -
python3 - << 'HET'
import zipfile
z = zipfile.ZipFile("goi.whl")
lib = next(n for n in z.namelist() if n.startswith("onnxruntime/capi/libonnxruntime.") and n.endswith(".dylib"))
open("libonnxruntime.dylib", "wb").write(z.read(lib))
open("GIAY_PHEP_ONNX.txt", "wb").write(z.read("onnxruntime/LICENSE") + z.read("onnxruntime/ThirdPartyNotices.txt"))
HET
rm goi.whl
