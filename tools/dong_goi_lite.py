"""Đóng gói CES Studio Lite: bản chạy từ USB, không cài đặt.

    python tools/dong_goi_lite.py            # -> dist/CES Studio Lite/ và dist/CES_Studio_Lite_<phiên bản>_Portable.zip
    python tools/dong_goi_lite.py --chi-nen  # đã có dist/CES Studio Lite: chỉ chép file đi kèm và nén lại
"""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
from autoedit import APP_VERSION  # noqa: E402

OUT = os.path.join("dist", "CES Studio Lite")
ZIP = os.path.join("dist", f"CES_Studio_Lite_{APP_VERSION}_Portable.zip")
NOTE = f"""CES Studio Lite {APP_VERSION}: bản chạy thẳng từ USB, không cần cài đặt.

CÁCH DÙNG
1. Giải nén cả thư mục "CES Studio Lite" vào USB (nên dùng USB 3.0 trở lên). Đừng chạy ngay trong cửa sổ file zip.
2. Mở thư mục đó, nhấp đúp "CES Studio Lite.exe". Windows hỏi thì bấm More info, rồi Run anyway.
3. Xong việc: thoát app rồi mới rút USB.

CÓ GÌ
Culling, Develop, Export: nhập ảnh, lọc ảnh, chỉnh màu, xuất, gửi FTP, đọc ảnh RAW, Smart Denoise.
Không có Edit, Retouch và Trợ lý AI. Ảnh đã làm ở bản đầy đủ mở ra vẫn giữ sao, chỉnh màu, và xuất đúng như cũ.

DỮ LIỆU
Cài đặt (config.json) và preset nằm trong thư mục này. Sao, cờ, chỉnh màu của ảnh nằm cạnh ảnh như bản đầy đủ.
Mật khẩu FTP không được ghi lại, trừ khi bạn tích "Nhớ mật khẩu trong USB".

CẬP NHẬT
Giải nén bản mới đè lên thư mục cũ. config.json và preset của bạn được giữ nguyên.
"""


def main():
    if "--chi-nen" not in sys.argv:
        env = {**os.environ, "CES_LITE": "1"}
        cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--workpath", "build/lite", "CES_Studio.spec"]
        if subprocess.run(cmd, env=env).returncode:
            return 1
    shutil.copytree("logo", os.path.join(OUT, "logo"), dirs_exist_ok=True)
    shutil.copy2("HUONG_DAN.md", OUT)
    # không kèm config.json, để giải nén bản mới đè lên không làm mất cài đặt của người dùng (core.load_config đọc file mẫu này)
    shutil.copy2("config.json", os.path.join(OUT, "config_mau.json"))
    with open(os.path.join(OUT, "DOC_TRUOC.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(NOTE)
    n = 0
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for d, _ds, fs in os.walk(OUT):
            for f in fs:
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, "dist"))
                n += os.path.getsize(p)
    print(f"{ZIP}: {os.path.getsize(ZIP) / 1e6:.0f} MB, giải nén ra {n / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
