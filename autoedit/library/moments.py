"""Dùng loại khoảnh khắc (ai/moment.py) khi lọc: xếp hạng, bỏ loại không cần, chọn N ảnh đủ cảnh như một bộ ảnh hoàn chỉnh."""
from __future__ import annotations

from collections import Counter

from autoedit.ai.moment import KINDS, NAMES, SHARE, VERSION
from autoedit.library.players import spread

KEYS = tuple(k for k, *_ in KINDS if k != "other")          # các loại cho người dùng chọn lấy hay bỏ
FACE, ACTION = 14.0, 22.0       # điểm cộng nhiều nhất cho biểu cảm, cho khoảnh khắc (điểm ảnh thường chạy từ 30 tới 90)
APART = 4.0                     # giây: chụp cách nhau dưới mức này coi như một pha
PLAIN = .4                      # giá trị của ảnh không phải bóng đá: như nhau hết, chỉ còn xét biểu cảm


def on(cfg):
    return bool((cfg or {}).get("moments"))


def known(a):
    """Ảnh đã nhận khoảnh khắc bằng bản hiện tại chưa."""
    return ((a or {}).get("moment") or {}).get("v") == VERSION


def kind(a):
    return ((a or {}).get("moment") or {}).get("kind")


def label(a):
    """"tranh bóng 82%" để hiện cạnh ảnh; rỗng khi chưa nhận hoặc không phải bóng đá."""
    k = kind(a)
    return "" if k in (None, "other") else f"{NAMES[k].lower()} {a['moment'].get('sure', 0) * 100:.0f}%"


def foreign(analyses):
    """Bộ ảnh này không phải bóng đá: phần lớn ảnh AI thấy khác hẳn. Khi đó vài tấm lẻ bị đoán nhầm là pha bóng cũng không được tính."""
    seen = [kind(a) for a in analyses if known(a)]
    return bool(seen) and seen.count("other") > .5 * len(seen)


def bonus(a, plain=False):
    """Điểm cộng khi xếp hạng: biểu cảm (cười, hét) và khoảnh khắc. plain: bộ ảnh không phải bóng đá."""
    a = a or {}
    face = max(a.get("smile") or 0, bool(a.get("emotion")))
    return FACE * face + ACTION * (PLAIN if plain or not known(a) else a["moment"]["worth"])


def skipped(a, cfg, plain=False):
    """Loại khoảnh khắc này người dùng không lấy: trả về lý do để ghi, không thì rỗng."""
    k = kind(a)
    if not on(cfg) or plain or k in (None, "other") or k not in (cfg.get("moments_skip") or ()):
        return ""
    return f"không lấy loại “{NAMES[k].lower()}”"


def counts(analyses):
    return Counter(kind(a) for a in analyses if known(a))


def pick(items, most, value, when, taken=()):
    """Chọn `most` ảnh. Mỗi loại khoảnh khắc được một phần như trong hai album mẫu; loại nào không đủ ảnh thì nhường cho loại khác. Trong
    một loại lấy tấm điểm cao trước, cùng một pha chỉ lấy một tấm tới khi hết pha khác. taken: ảnh đã Tag, tính vào phần của loại đó."""
    lines = {}
    for it in sorted(items, key=lambda i: -value(i)):
        lines.setdefault(kind(it.analysis) or "other", []).append(it)
    for k, line in lines.items():
        lines[k] = spread(line, when, APART)
    have, out = Counter(kind(it.analysis) or "other" for it in taken), []
    for part in (0, 1):                                     # hết mọi pha khác nhau rồi mới lấy tấm thứ hai của cùng một pha
        queue = {k: list(v[part]) for k, v in lines.items() if v[part]}
        while queue and len(out) < most:
            k = max(queue, key=lambda k: max(SHARE[k], .02) / (have[k] + .5))
            out.append(queue[k].pop(0))
            have[k] += 1
            if not queue[k]:
                del queue[k]
    return out
