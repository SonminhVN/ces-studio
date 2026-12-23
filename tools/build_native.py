"""Biên dịch phần Rust (native/) rồi chép thư viện vào autoedit/native/. Máy chưa có Rust: báo và bỏ qua (app vẫn chạy bằng numpy).

    python tools/build_native.py            # thêm --bat-buoc để coi việc thiếu Rust là lỗi (dùng khi đóng gói trên GitHub)
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main():
    must = "--bat-buoc" in sys.argv
    if not shutil.which("cargo"):
        print("Chưa có Rust (rustup.rs): bỏ qua, tab Edit sẽ chạy bản chậm hơn.")
        return int(must)
    src = os.path.join(ROOT, "native")
    if subprocess.run(["cargo", "build", "--release", "--locked"], cwd=src).returncode:      # chạy trong native/ để nhận .cargo/config.toml
        return 1
    os.environ["CES_NO_NATIVE"] = "1"          # chưa nạp bản cũ, để Windows cho chép đè
    from autoedit.engine import native
    del os.environ["CES_NO_NATIVE"]
    os.makedirs(os.path.dirname(native.PATH), exist_ok=True)
    shutil.copy2(os.path.join(src, "target", "release", native.NAME), native.PATH)
    ok = native._load() is not None
    print("Đã có", native.PATH if ok else "file nhưng không nạp được")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
