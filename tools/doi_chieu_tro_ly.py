"""So bộ não của trợ lý bản 2.0 (app/src/helper) với bản 1.x: hiểu cùng việc, cùng chi tiết trong câu, cùng yêu cầu trọn gói.

    python3 tools/doi_chieu_tro_ly.py file_chạy_test        (đường dẫn in ra khi: cd app && cargo test --profile thu --no-run)"""
import dataclasses
import json
import os
import re
import subprocess
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ai import helper, wish  # noqa: E402
from tools.cau_doi_thuong import SAY  # noqa: E402

lines = []
for one in (s for v in SAY.values() for s in v):                # "{a|b}" là các cách nói thay nhau: thử cách đầu và cách cuối
    for k in (0, -1):
        lines.append(re.sub(r"\{([^{}]*)\}", lambda m: m[1].split("|")[k], one.replace("\n", " ")))
lines = list(dict.fromkeys(lines))
for m in ("tests/tro_ly.txt", "tools/cau_tron_goi.txt"):
    if os.path.exists(os.path.join(ROOT, m)):
        lines += open(os.path.join(ROOT, m), encoding="utf-8").read().splitlines()
lines += ["lọc 100 tấm đẹp nhất, mỗi người 2-3 tấm, chỉnh màu, da trắng, không cháy sáng", "highlights -30", "tăng sáng 20% cho ảnh đã tag", "chọn một phần ba ảnh đẹp nhất rồi xuất", "loại ảnh mờ rồi full auto, xong xuất luôn",
          "đừng làm trắng da, chỉ chỉnh màu thôi", "giảm tương phản nhiều nhiều", "nửa số ảnh thôi, ưu tiên ăn mừng", "chấm 4 sao tất cả ảnh"]
with tempfile.TemporaryDirectory() as d:
    open(f"{d}/a", "w", encoding="utf-8").write("\n".join(lines))
    subprocess.run([sys.argv[1], "dump_wishes"], env={**os.environ, "CES_CAU": f"{d}/a", "CES_CAU_RA": f"{d}/b"}, check=True, capture_output=True)
    theirs = json.load(open(f"{d}/b", encoding="utf-8"))
brain, bad, far = helper.Brain.load(), [], 0.0
for line, r in zip(lines, theirs):
    w, s, top = wish.read(line), helper.Said(line), brain.rank(line)[0]
    mine = {k: (sorted(v) if isinstance(v, (set, frozenset)) else v) for k, v in dataclasses.asdict(w).items() if k in r}
    said = {k: getattr(s, k) for k in ("all", "tagged", "ask", "where", "up", "much", "off", "num", "signed", "to", "stars") if hasattr(s, k)}
    far = max(far, abs(top[1] - r["p"]))
    diff = [f"{k}: {v!r} / {r[k]!r}" for k, v in {**mine, **said, "top": top[0], "steps": helper.steps(line)}.items() if not (v == r[k] or isinstance(v, (int, float)) and isinstance(r[k], (int, float)) and abs(v - r[k]) < 1e-4 or not v and not r[k])]
    if diff:
        bad.append(f"  {line}\n      " + "; ".join(diff))
print(f"{len(lines)} câu, khác {len(bad)}, độ chắc lệch nhiều nhất {far:.5f}")
print("\n".join(bad[:25]))
