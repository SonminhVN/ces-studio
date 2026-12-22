"""In phiên bản app (APP_VERSION trong autoedit/__init__.py) — Dong_Goi_EXE.bat dùng để đặt tên file Setup."""
import os
import re

src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "autoedit", "__init__.py")
m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', open(src, encoding="utf-8").read())
print(m.group(1) if m else "1.0.1")
