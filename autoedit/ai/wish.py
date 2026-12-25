"""Đọc một yêu cầu trọn gói: "lọc 100 tấm đẹp nhất, mỗi người 2, 3 tấm, hậu kỳ đẹp, không cháy sáng, da trắng".

Mạng nhỏ ở ai/helper.py chỉ trả lời câu này thuộc MỘT việc nào, nên câu nhiều ý làm nó rối. Ở đây thì bắt từng ý một bằng mẫu chữ trên câu đã
bỏ dấu: bao nhiêu tấm, mỗi người mấy tấm, ảnh phải ra sao, chỉnh thế nào, xong thì làm gì. Đủ từ hai ý trở lên thì trợ lý lập kế hoạch
(ui/helper/plan.py), người dùng xem rồi bấm một nút. Bộ câu để thử: tests của trợ lý; thêm mẫu chữ thì chạy lại bộ đó."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, fields, replace

from autoedit.ai.helper import plain

DIGIT = {"khong": 0, "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "sau": 6, "bay": 7, "chin": 9, "muoi": 10}
WHO = r"(?:nguoi|nhan vat|cau thu|ban|em|be|vdv|van dong vien|thanh vien|chu the|guong mat|khuon mat|mat|dua|thang|ong|co|chu|khach|sinh vien|hoc sinh|doi vien)"
PIC = r"(?:anh|tam|hinh|pic|pics|pix|photo|photos|buc|kieu|file|shot)"
N = r"(\d+)"
SPAN = rf"{N}(?:\s*(?:,|-|/|~|den|toi|hoac|hay|\s)\s*{N}(?!\d))?"
NOT = r"(?:khong|ko|dung|tranh|chong|khoi|het|chang|cam|han che|mien)"
FILL = r"(?:\w+ ){0,3}?"


def flat(text):
    """Câu không dấu, chữ số thay cho số viết bằng chữ, dấu câu còn lại là phẩy và chấm."""
    t = re.sub(r"\btám\b", "8", unicodedata.normalize("NFC", text.lower()))          # bỏ dấu rồi thì "tám" lẫn với "tấm"
    t = plain(t)
    t = re.sub(r"\b(k|ko|hok|hem|khg|kg)\b(?!\s*\d)", "khong", t)
    t = re.sub(r"[()\"'!?:;]", ",", t.replace("\n", ", "))
    t = re.sub(r"(?<=\d)(?=[a-z])", " ", t)
    # số viết bằng chữ: "mot tram", "hai tram ruoi", "ba chuc", "tram tam", "hai ba tam"
    one = "|".join(k for k in DIGIT if k not in ("khong", "muoi"))
    num = rf"(\d+|{one})"

    def val(s):
        return int(s) if s.isdigit() else DIGIT[s]
    t = re.sub(rf"\b{num} tram ruoi\b", lambda m: str(val(m[1]) * 100 + 50), t)
    t = re.sub(rf"\b{num} tram (?:linh )?{num} (?:chuc|muoi)\b", lambda m: str(val(m[1]) * 100 + val(m[2]) * 10), t)
    t = re.sub(rf"\b{num} tram\b", lambda m: str(val(m[1]) * 100), t)
    t = re.sub(rf"\b{num} (?:chuc|muoi)\b", lambda m: str(val(m[1]) * 10), t)
    t = re.sub(rf"\btram (?={PIC}\b)", "100 ", t)
    t = re.sub(rf"\bchuc (?={PIC}\b)", "10 ", t)
    t = re.sub(rf"\b({one}) ({one}) (?={PIC}\b)", lambda m: f"{DIGIT[m[1]]},{DIGIT[m[2]]} ", t)
    t = re.sub(rf"\b({one}) (?={PIC}\b)", lambda m: f"{DIGIT[m[1]]} ", t)
    t = re.sub(rf"\bmot (?={WHO}\b)", "1 ", t)
    return re.sub(r"\s+", " ", t).strip()


@dataclass
class Wish:
    """None: câu không nói tới. count: số ảnh; share: phần của tổng số (0..1); per: mỗi người tối đa."""
    count: int | None = None
    share: float | None = None
    per: int | None = None
    need: set = field(default_factory=set)          # sharp, whole, eyes, dup, face
    best: bool | None = None                        # có nói chọn ảnh đẹp nhất
    moment: bool | None = None                      # khoảnh khắc, biểu cảm
    edit: bool | None = None
    unburnt: bool | None = None                     # chỉnh xong không được cháy sáng
    skin: int | None = None                         # mức trắng da, 0: không làm
    smooth: bool | None = None                      # mịn da (Retouch)
    teeth: bool | None = None                       # làm trắng răng
    clean: bool | None = None                       # khử nhiễu
    tag: bool | None = None
    out: bool | None = None
    text: str = ""

    def ideas(self):
        """Số ý bắt được."""
        return sum(v is not None and v != set() for v in (self.count or self.share, self.per, self.need or None, self.moment, self.edit, self.unburnt, self.skin, self.smooth, self.teeth, self.clean, self.tag, self.out))

    def picks(self):
        return bool(self.count or self.share or self.per or self.need or self.best)

    def whole(self, words):
        """Đây là một yêu cầu trọn gói, không phải một lệnh lẻ."""
        n = self.ideas()
        return n >= 3 or n == 2 and (self.count is not None or self.share is not None or self.per is not None or words >= 9)

    def over(self, new):
        """Câu nói thêm sau khi đã có kế hoạch: ý nào mới thì thay, còn lại giữ."""
        take = {f.name: getattr(new, f.name) for f in fields(self) if f.name not in ("need", "text") and getattr(new, f.name) is not None}
        if new.count:
            take["share"] = None
        return replace(self, **take, need=self.need | new.need)


def _has(p, t):
    return re.search(rf"\b(?:{p})\b", t) is not None


def _off(what, t):
    """"không cần chỉnh màu", "đừng trắng da", "bỏ phần khử nhiễu"."""
    if _has(rf"(?:{what})(?: \w+)? (?:thi )?(?:khoi|khong|ko|mien)(?: can| phai| lam)?(?= ?(?:,|\.|$|nhe|nha|dau))", t):          # "hậu kỳ khỏi cần"
        return True
    return _has(rf"(?:khong|chua|dung|khoi|bo|mien|khong phai|dung co|khong muon|tru|ngoai tru)(?: (?:can|phai|co|lam|phan|them|nen|ap|tu|duoc)){{0,3}} (?:{what})", t)


SKIN = r"trang da|da(?: \w+){0,3} (?:trang|sang|hong|dep|hong hao)|(?:trang|sang|hong) (?:hon |dep |min )?da|len da|tone da"
EDIT = (r"hau k[iy]|chinh(?! nghieng| toi)|edit|blend|len mau|lam mau|phoi mau|sua mau|xu ly mau|xu ly anh|mau me|mau (?:dep|tuoi|trong|dam|chuan|an tuong|on)|full auto|auto (?:tone|mau)|"
        r"lam dep|lam anh dep|chinh chu|can mau|can sang|do mau|retouch|sang (?:dep|sua)|tuoi (?:tan|sang)|trong treo")
BURN = r"chay(?: (?:sang|trang|troi|ao|nen|highlight|da|xuc|xem))*|loa|gat|du sang|over|qua sang|bet trang|trang xoa|trang bech"


def read(text) -> Wish:
    t, w = flat(text), Wish(text=text)
    # ---------------- mỗi người mấy tấm (đọc trước, rồi bỏ khỏi câu để khỏi lẫn với tổng số)
    each = (rf"\b(?:moi|1|tung|cung 1|trung 1|cung|trung|cho moi|cua moi|cu) {WHO}\b(?: (?!\d)\w+){{0,5}}? {SPAN}(?: {PIC})?\b",
            rf"\b{SPAN} {PIC}(?: \w+){{0,3}}? ?(?:/|moi|cho moi|cua moi|tren|tren moi|cung|cung 1|1|tren 1|cho 1|cua 1|trung) ?{WHO}\b",
            rf"\b(?:trung|lap)(?: \w+){{0,4}}? {SPAN} {PIC}\b")
    rest = t
    for p in each:
        m = re.search(p, rest)
        if m:
            got = [int(x) for x in m.groups() if x]
            if max(got) <= 20:
                w.per, rest = max(got), rest[:m.start()] + " " + rest[m.end():]
                break
    # ---------------- bao nhiêu tấm
    m = re.search(rf"\b{N} (?:\w+ ){{0,1}}?{PIC}\b(?! sao)", rest) or re.search(rf"\b(?:loc|chon|lua|lay|giu|con|tong|tong cong|du|khoang|tam|top)(?: \w+){{0,2}} {N}\b(?! ?(?:sao|%|phan))", rest)
    pct = re.search(rf"\b{N} ?(?:%|phan tram)", rest)
    if pct and 0 < int(pct[1]) < 100:
        w.share = int(pct[1]) / 100
    elif _has(r"(?:1 )?nua (?:so )?(?:anh|tam|hinh|album)|mot nua", rest):
        w.share = .5
    elif m and int(m[1]) > 0:
        w.count = int(m[1])
    # ---------------- ảnh phải ra sao
    # "bỏ ảnh mờ, ảnh trùng, ảnh nhắm mắt": một động từ, nhiều tật
    faults = " ".join(re.findall(rf"\b(?:bo|loai|loc bo|xoa|vut|tru|{NOT})\b(.{{0,80}}?)(?=\b(?:roi|xong|sau do|chinh|hau k[iy]|full|giu|lay|chon|edit|nhung)\b|\.|$)", rest))
    if _has(rf"net|ro net|sac net|{NOT} (?:bi |anh |co |lay |chon |dinh |con |tam |hinh )*(?:mo|nhoe|nhoa|rung|out net|mat net)|(?:bo|loai|loc|xoa|vut)(?: \w+){{0,4}}? (?:mo|nhoe|nhoa|rung|out net|mat net)", rest) and not _has("bu net|lam net|tang net", rest) or _has("(?:anh |bi )(?:mo|nhoe|rung|out net)", faults) or _has("anh nao(?: \\w+){0,2} (?:mo|nhoe|rung|out net)", rest):
        w.need.add("sharp")
    if _has(rf"tron (?:nguoi|khung|ven|than|chu the)|toan ven|du (?:nguoi|dau|chan|tay chan|than)|{NOT} (?:bi |de |co |lay |chon |tam |anh |hinh |nao |cai )*(?:cat|cut|mat|lem|lep)(?: \w+){{0,3}}? ?(?:dau|chan|tay|nguoi|chu the)|(?:bo|loai|loc)(?: \w+){{0,4}}? (?:cat|cut) (?:dau|chan|nguoi)", rest) or _has("(?:cat|cut|mat) (?:dau|chan|nguoi|tay)", faults):
        w.need.add("whole")
    if _has(rf"mo mat|mat mo(?! {PIC})|(?:{NOT}|bo|loai|loc)(?: \w+){{0,5}}? (?:nham mat|chop mat|lim dim|nham nghien)", rest) or _has("nham mat|chop mat|lim dim", faults):
        w.need.add("eyes")
    if _has(rf"{NOT} (?:bi |anh |co )*(?:trung|lap|giong nhau)|(?:bo|loai|gom|gop|loc)(?: \w+){{0,3}}? (?:trung|lap|giong nhau)", rest) and w.per is None or _has("(?:anh |bi )(?:trung|lap|giong nhau)", faults):
        w.need.add("dup")
    if _has(r"(?:thay|ro|co) (?:ro )?mat|mat(?: \w+){0,2} ro", rest):
        w.need.add("face")
    w.best = True if _has(r"(?:on|dep|xin|tot|chat|dinh|ngon|hay|dang|xuat sac|chat luong|an tuong|top|best)(?: nhat)?|nhat", rest) and _has(r"loc|chon|lua|lay|giu|nhat|tuyen|gom|pick|cull|con|cho (?:minh|toi|em|anh|tui)|tam|anh", rest) else None
    if _has(r"khoanh khac|bieu cam|cam xuc|hanh dong|cuoi|an mung|than thai|pha bong|moment", rest):
        w.moment = True
    # ---------------- chỉnh thế nào
    if _off(EDIT, rest) or _has(r"(?:giu|de) (?:nguyen|mau goc)|chua chinh|anh goc", rest):
        w.edit = False
    elif _has(EDIT, rest):
        w.edit = True
    if _has(rf"(?:{NOT}|bot|giam|cuu)(?: \w+){{0,4}}? (?:{BURN})|giu (?:chi tiet )?(?:vung sang|highlight|troi|chi tiet)", rest):
        w.unburnt = True
    if _off(r"trang da|lam da|da(?: \w+)? trang|dung (?:toi|den) da", rest):
        w.skin = 0
    elif _has(SKIN, rest):
        w.skin = 30 if _has(r"tu nhien|nhe|vua|chut|that da", rest) else 60 if _has(r"that trang|trang bat|trang sang|trang tinh|rat trang|cuc trang|trang nhieu|trang hon", rest) else 45
    if _has(r"min da|da(?: \w+)? min|min mang|xoa mun|lam da mat|muot da|lang min", rest) and not _off(r"min da|lam min", rest):
        w.smooth = True
    if _has(r"(?:trang|sang|tay trang) (?:cai |ham )?rang|(?<!ro )rang (?:phai |cho |cung |thi |that )?(?:trang|sang|dep)|(?<!ro )rang(?: \w+)? (?:vang|o|xin)|(?:het|bot|khong) (?:o |vang )+rang", rest) and not _off(r"(?:trang|lam|sua) rang", rest):
        w.teeth = True
    if _has(r"(?:khu|giam|bot|het|loc|sach|xoa|khong|dung)(?: \w+)? (?:nhieu(?! anh| tam| hinh| nguoi)|noise|hat)|denoise", rest) and not _off(r"khu (?:nhieu|noise)", rest):
        w.clean = True
    # ---------------- xong thì sao
    if _has(r"tag|gan co|danh dau(?! loai)|cam co", rest) and not _has(r"da tag|co tag|bo tag", rest):
        w.tag = True
    if _off(r"xuat|export|luu ra", rest):
        w.out = False
    elif _has(r"xuat(?! sac)|export|luu ra|ra file|giao khach|gui khach", rest):
        w.out = True
    # da trắng, mịn, không cháy, khử nhiễu đều là chỉnh ảnh, trừ khi họ bảo đừng chỉnh
    if w.edit is None and (w.skin or w.smooth or w.teeth or w.clean):
        w.edit = True
    if w.edit is None and w.unburnt:
        w.edit = True if w.count or w.per or w.moment else None
    return w
