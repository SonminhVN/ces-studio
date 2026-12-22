"""Đổi số phiên bản ở mọi nơi cùng lúc.

    python tools/doi_phien_ban.py sua         sửa lỗi:            1.1.0 -> 1.1.1 (số cuối)
    python tools/doi_phien_ban.py tinh-nang   thêm tính năng:     1.1.1 -> 1.2.0 (số giữa)
    python tools/doi_phien_ban.py 2.0.0       đặt thẳng một số

Đẩy thay đổi lên nhánh main là GitHub tự đóng gói và đăng bản mới ở mục Releases."""
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PLACES = (("autoedit/__init__.py", r'(?m)^(APP_VERSION = ")[\d.]+(")'),
          ("tools/installer/cai_dat.ps1", r'(?m)^(\$AppVersion = ")[\d.]+(")'),
          ("HUONG_DAN.md", r"\A(# CES Studio )[\d.]+(:)"))


def bump(cur, how):
    a, b, c = (int(x) for x in cur.split("."))
    if how == "sua":
        return f"{a}.{b}.{c + 1}"
    if how == "tinh-nang":
        return f"{a}.{b + 1}.0"
    if re.fullmatch(r"\d+\.\d+\.\d+", how):
        return how
    raise SystemExit(__doc__)


def main(how):
    out = []
    for f, pat in PLACES:
        p = os.path.join(ROOT, f)
        with open(p, encoding="utf-8", newline="") as fh:        # newline="": giữ nguyên CRLF và BOM
            t = fh.read()
        if len(re.findall(pat, t)) != 1:
            raise SystemExit(f"Không thấy chỗ ghi phiên bản trong {f}")
        out.append((p, pat, t))
    cur = re.search(r'(?m)^APP_VERSION = "([\d.]+)"', out[0][2]).group(1)
    new = bump(cur, how)
    for p, pat, t in out:
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(re.sub(pat, rf"\g<1>{new}\g<2>", t))
    print(f"{cur} -> {new}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
