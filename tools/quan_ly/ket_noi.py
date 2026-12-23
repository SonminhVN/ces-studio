"""Gắn máy chủ cấp quyền vào app: ghi autoedit/assets/quyen.json từ dòng "CES1 <địa chỉ> <khoá>" mà web app hiện ra.

    python tools/quan_ly/ket_noi.py "CES1 https://script.google.com/macros/s/.../exec ab12..."
    python tools/quan_ly/ket_noi.py bo          bỏ đòi đăng nhập

Xem HUONG_DAN_CAP_QUYEN.md."""
import json
import os
import re
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "autoedit", "assets", "quyen.json")


def main(text):
    if text.strip() == "bo":
        if os.path.exists(OUT):
            os.remove(OUT)
        return "App không đòi đăng nhập nữa"
    m = re.fullmatch(r"CES1\s+(https://script\.google\.com/(?:a/macros/[\w.-]+|macros)/s/[\w-]+/exec)\s+([0-9a-f]{512})", text.strip())
    if not m:
        sys.exit("Dòng kết nối không đúng. Chép cả dòng bắt đầu bằng CES1 trên trang web app; địa chỉ phải kết thúc bằng /exec")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"url": m[1], "n": m[2]}, f, indent=1)
        f.write("\n")
    return "Đã ghi autoedit/assets/quyen.json: từ bản dựng sau, app đòi mã thành viên"


if __name__ == "__main__":
    print(main(" ".join(sys.argv[1:])))
