"""Ghi app/giay_phep.txt: mọi thành phần nằm trong app điện thoại và app Windows, kèm toàn văn các giấy phép. Chạy lại mỗi khi đổi thư viện.

    python tools/giay_phep_app.py"""
import glob
import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
HEAD = """CES Studio 2 dùng các thành phần mở sau. Bản quyền thuộc về tác giả của từng thành phần.

MÔ HÌNH AI
YOLOX-Nano, Megvii: Apache-2.0. https://github.com/Megvii-BaseDetection/YOLOX
YuNet, Shiqi Yu: BSD-3-Clause. https://github.com/ShiqiYu/libfacedetection
MediaPipe Pose, Face Landmarker (kèm mô hình biểu cảm), Selfie Multiclass, EfficientNet-Lite0, Google: Apache-2.0. https://ai.google.dev/edge/mediapipe
U²-Net (tách người), Xuebin Qin và cộng sự: Apache-2.0. https://github.com/xuebinqin/U-2-Net
SFace (so khuôn mặt khi nhận dạng cầu thủ), OpenCV Zoo: Apache-2.0. https://github.com/opencv/opencv_zoo
Image-Adaptive 3D LUT, Hui Zeng và cộng sự: Apache-2.0. https://github.com/HuiZeng/Image-Adaptive-3DLUT
Bộ chỉnh sáng của AI Auto Tone (tone.bin): trọng số của CES Studio. Phần nhận ảnh trong nhà học từ Open Images Dataset (Google): nhãn CC BY 4.0,
ảnh CC BY 2.0 của từng tác giả; app chỉ chứa trọng số, không chứa ảnh. https://storage.googleapis.com/openimages/web/index.html
Khử nhiễu, phục hồi nét, dựng vùng cháy sáng, tìm răng, nhận khoảnh khắc, trợ lý: mô hình của CES Studio.

PRESET
EmulsionPresets: MIT. OpenPresets: CC0. Toàn văn nằm trong app, ở phần giới thiệu của từng bộ. Bộ tải thêm ở Get more: giấy phép của từng tác giả, ghi trong app.

HÌNH
Đầu của linh vật sói: Fluent Emoji, Copyright (c) Microsoft Corporation: MIT. Phần thân, áo, máy ảnh: vẽ riêng cho CES Studio.
"""
WINDOWS = """
WINDOWS
WebView2Loader.dll, Microsoft Corporation: giấy phép của Microsoft Edge WebView2 SDK (kiểu BSD-3-Clause). https://www.nuget.org/packages/Microsoft.Web.WebView2
libwebp (ghi ảnh WebP), Google: BSD-3-Clause. https://chromium.googlesource.com/webm/libwebp
onnxruntime.dll (chạy các mô hình AI), Microsoft Corporation: MIT; các phần nó dùng ghi trong GIAY_PHEP_ONNX.txt. https://github.com/microsoft/onnxruntime
msvcp140.dll, msvcp140_1.dll, vcruntime140.dll, vcruntime140_1.dll, Microsoft Corporation: phần được phép phân phối kèm của Visual C++ Redistributable.
"""
ANDROID = "\nANDROID\nAndroidX, Material Components, Google: Apache-2.0. Kotlin, JetBrains: Apache-2.0\n"


def crates():
    """Thư viện Rust nằm trong app, không kể thứ chỉ dùng lúc dựng."""
    seen, info = set(), {}
    phone = ["--no-default-features", "--features", "mobile"]
    for target, how in (("aarch64-linux-android", phone), ("aarch64-apple-ios", phone), ("x86_64-pc-windows-gnu", [])):
        m = json.loads(subprocess.run(["cargo", "metadata", "--format-version", "1", *how, "--filter-platform", target], cwd=APP, capture_output=True, check=True).stdout)
        info |= {p["id"]: p for p in m["packages"]}
        nodes, todo, here = {n["id"]: n for n in m["resolve"]["nodes"]}, [m["resolve"]["root"]], set()      # mỗi hệ điều hành đi lại từ gốc
        while todo:
            i = todo.pop()
            if i not in here:
                here.add(i)
                todo += [d["pkg"] for d in nodes[i]["deps"] if any(k["kind"] is None for k in d["dep_kinds"])]
        seen |= here
    return sorted((info[i] for i in seen if info[i]["source"]), key=lambda p: (p["name"], p["version"]))


def text(names, all_):
    """Toàn văn một giấy phép, lấy từ chính một thư viện dùng nó."""
    for p in all_:
        for f in sorted(glob.glob(os.path.join(os.path.dirname(p["manifest_path"]), "LICENSE*")) + glob.glob(os.path.join(os.path.dirname(p["manifest_path"]), "license*"))):
            t = open(f, encoding="utf-8", errors="replace").read()
            if all(n in t for n in names):
                return t.strip()
    raise SystemExit(f"không thấy toàn văn: {names}")


if __name__ == "__main__":
    all_ = crates()
    out = [HEAD, ANDROID, WINDOWS, "\nTHƯ VIỆN RUST\n"]
    for p in all_:
        who = ", ".join(a.split(" <")[0] for a in p["authors"][:3])
        out.append(f"{p['name']} {p['version']}: {p['license'] or 'xem trang của thư viện'}{'. ' + who if who else ''}{'. ' + p['repository'] if p['repository'] else ''}\n")
    for title, names in (("Apache License 2.0", ("Apache License", "TERMS AND CONDITIONS FOR USE")), ("MIT License", ("Permission is hereby granted, free of charge",)), ("BSD 3-Clause License", ("Redistributions in binary form", "Neither the name")),
                         ("BSD 2-Clause License", ("Redistributions in binary form",)), ("Mozilla Public License 2.0", ("Mozilla Public License Version 2.0", "Source Code Form")),
                         ("GNU Lesser General Public License 2.1 (rawler)", ("GNU LESSER GENERAL PUBLIC LICENSE", "Version 2.1"))):
        out.append(f"\n{'-' * 60}\n{title}\n\n{text(names, all_)}\n")
    out.append("\nrawler được dùng nguyên bản. Toàn bộ mã nguồn của app ở https://github.com/SonminhVN/ces-studio: ai cũng có thể thay bản rawler khác rồi dựng lại.\n")
    out.append("\nThis software is based in part on the work of the Independent JPEG Group.\n")
    path = os.path.join(APP, "giay_phep.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(out))
    print(len(all_), "thư viện,", os.path.getsize(path), "byte; loại giấy phép:", sorted({p["license"] for p in all_ if p["license"]}))
