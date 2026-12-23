"""In phần của một phiên bản trong CHANGELOG.md, dùng làm ghi chú ở mục Releases.

    python tools/ghi_chu_ban.py [phiên bản] [file ghi ra]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit import APP_VERSION  # noqa: E402

HEAD = """Hai cách dùng, chọn một:

- **`CES_Studio_Setup_{v}.exe`**: bản đầy đủ, nhấp đúp để cài. Cài đè lên bản cũ thì cài đặt, FTP, preset và logo được giữ nguyên.
- **`CES_Studio_Lite_{v}_Portable.zip`**: bản Lite chạy thẳng từ USB, giải nén là dùng. Có Culling, Develop, Export.

File chưa có chữ ký số nên Windows có thể hỏi: bấm **More info → Run anyway**.
"""


def section(v):
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        m = re.search(rf"^## {re.escape(v)}\b[^\n]*\n(.*?)(?=^## |\Z)", f.read(), re.S | re.M)
    return m[1].strip() if m else ""


if __name__ == "__main__":
    v = sys.argv[1] if len(sys.argv) > 1 else APP_VERSION
    body = section(v)
    if not body:
        sys.exit(f"CHANGELOG.md chưa có phần cho bản {v}")
    text = HEAD.format(v=v) + "\n" + body + "\n"
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
