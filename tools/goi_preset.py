"""Preset có sẵn của bản 1.x (autoedit/ui/develop/library.py và gói giấy phép mở assets/packs/the_thao.json) -> app/assets/preset.json của bản 2.0.

    QT_QPA_PLATFORM=offscreen python3 tools/goi_preset.py"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.paths import asset, read_json  # noqa: E402
from autoedit.ui.develop import library as lib  # noqa: E402

pack = read_json(asset("packs/the_thao.json"))
out = [{"folder": f, "presets": [{"name": n, "edit": e} for n, e in items.items()]} for f, items in lib.BUILTIN_PRESETS.items() if f != pack["title"]]
out.append({"folder": pack["title"], "license": pack["license"], "presets": [{"name": p["name"], "edit": p["edit"], "parts": p["groups"]} for p in pack["presets"]]})
with open(os.path.join(ROOT, "app", "assets", "preset.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(sum(len(g["presets"]) for g in out), "preset")
