"""In phần của một phiên bản trong CHANGELOG.md, dùng làm ghi chú ở mục Releases.

    python tools/ghi_chu_ban.py [phiên bản] [file ghi ra]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit import APP_VERSION  # noqa: E402

HEAD = """Chọn file theo máy của bạn:

| Máy | File |
|---|---|
| Windows 10, 11 | **`CES_Studio_Setup_{v}.exe`**: nhấp đúp để cài |
| Windows, chạy từ USB | **`CES_Studio_Lite_{v}_Portable.zip`**: giải nén là dùng, có Culling, Develop, Export |
| Mac chip Apple (M1 trở lên) | **`CES_Studio_{v}_macOS_AppleSilicon.dmg`** |
| Mac chip Intel | **`CES_Studio_{v}_macOS_Intel.dmg`** |
| Ubuntu, Debian, Mint | **`CES_Studio_{v}_Linux_amd64.deb`** |
| Linux khác | **`CES_Studio_{v}_Linux_x86_64.tar.xz`** |

Cài đè lên bản cũ thì cài đặt, FTP, preset và logo được giữ nguyên.

App chưa có chữ ký số nên lần đầu máy sẽ hỏi. Windows: bấm **More info → Run anyway**. macOS 15 trở lên: mở app, bấm **Done**, vào **System Settings → Privacy & Security**, bấm **Open Anyway**. macOS 13, 14: giữ **Control**, nhấp vào app, chọn **Open**.
"""

HEAD2 = """Chọn file theo máy của bạn:

| Máy | File | Cách dùng |
|---|---|---|
| Windows 10, 11 (64 bit) | **`CES_Studio_2_Setup_{v}.exe`** | Nhấp đúp để cài, không cần quyền Admin |
| Windows, chạy từ USB | **`CES_Studio_2_{v}_Portable.zip`** | Giải nén vào USB hoặc ổ bất kỳ rồi chạy, mọi thứ nằm trong thư mục đó |
| Mac chip Apple (M1 trở lên) | **`CES_Studio_2_{v}_macOS_AppleSilicon.dmg`** | Mở file, kéo CES Studio 2 vào Applications. Cần macOS 13 trở lên |
| Mac chip Intel | **`CES_Studio_2_{v}_macOS_Intel.dmg`** | như trên |

Bản 2 nằm riêng, không đụng tới CES Studio 1.x đang có trong máy; hai bản dùng song song được. Mở lần đầu cần nhập mã thành viên. [So sánh bản 1.15 và bản 2](https://github.com/SonminhVN/ces-studio/blob/main/SO_SANH.md). Linux tạm thời vẫn dùng [bản 1.15.1](https://github.com/SonminhVN/ces-studio/releases/tag/v1.15.1).

App chưa có chữ ký số nên lần đầu máy sẽ hỏi. Windows: bấm **More info → Run anyway**. macOS 15 trở lên: mở app, bấm **Done**, vào **System Settings → Privacy & Security**, bấm **Open Anyway**. macOS 13, 14: giữ **Control**, nhấp vào app, chọn **Open**.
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
    text = (HEAD2 if v.startswith("2.") else HEAD).format(v=v) + "\n" + body + "\n"
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
