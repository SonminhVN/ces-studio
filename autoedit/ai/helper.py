"""Bộ não của trợ lý trong app (ui/helper/). Một mạng rất nhỏ tự dạy (tools/day_tro_ly.py), không gọi ra mạng, không gửi gì đi đâu.

Câu của người dùng -> các mảnh chữ (từ, cặp từ, cụm 3 chữ cái, có dấu và không dấu) -> mỗi mảnh một véc-tơ, lấy trung bình -> điểm của
từng việc. Nhờ các mảnh nhỏ mà gõ thiếu dấu, sai một chữ, viết tắt vẫn hiểu. Câu hỏi nằm ngoài những việc đã dạy thì tìm trong sách
hướng dẫn (Book) bằng cách so từ khoá."""
from __future__ import annotations

import math
import re
import unicodedata
import zlib
from collections import Counter

import numpy as np

from autoedit import paths

MODEL = paths.model("tro_ly.npz")
BUCKETS, WIDTH = 1 << 14, 48
COVER = .55                     # đoạn sách phải chứa từng này phần từ khoá của câu hỏi (từ hiếm nặng hơn) mới đáng đưa ra
SURE, MAYBE = .55, .22          # chắc hơn SURE thì làm luôn; từ MAYBE tới SURE thì hỏi lại; dưới nữa thì đưa ba việc gần nhất cho chọn
HINT = .06                      # việc nào dưới mức này thì không đáng đưa ra

# viết tắt, tiếng lóng hay gặp khi nhắn tin
SHORT = {"ko": "không", "k": "không", "hok": "không", "khong": "không", "dc": "được", "đc": "được", "dk": "được", "j": "gì", "ntn": "như thế nào", "sao": "sao",
         "z": "vậy", "v": "vậy", "r": "rồi", "mik": "mình", "mk": "mình", "bn": "bao nhiêu", "nhìu": "nhiều", "wa": "quá", "wá": "quá", "cx": "cũng", "vs": "với",
         "hem": "không", "lm": "làm", "tớ": "tôi", "t": "tôi", "pic": "ảnh", "hình": "ảnh", "tấm": "ảnh", "pix": "ảnh", "auto": "auto", "ps": "photoshop", "lr": "lightroom",
         "lrc": "lightroom", "bật": "bật", "xoá": "xóa", "hoà": "hòa", "in4": "thông tin", "tks": "cảm ơn", "thanks": "cảm ơn", "thank": "cảm ơn", "hi": "chào", "hello": "chào",
         "coi": "xem", "vô": "vào", "zô": "vào", "lun": "luôn", "bự": "to", "xéo": "nghiêng", "phông": "nền", "background": "nền", "sạn": "hạt", "hột": "hạt", "mập": "béo", "ú": "béo", "nhoè": "mờ", "nhòe": "mờ",
         "nhoà": "mờ", "nhòa": "mờ", "lóa": "loá", "tông": "tone", "folder": "thư mục", "nhé": "", "nha": "", "ạ": "", "á": "", "dùm": "giúp", "giùm": "giúp", "hộ": "giúp", "hoài": "", "ghê": "quá"}


def plain(s):
    """Bỏ dấu tiếng Việt."""
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    return "".join(c for c in s if not unicodedata.combining(c))


def words(s):
    """Câu -> các từ đã chuẩn hoá, giữ số và dấu + -."""
    s = unicodedata.normalize("NFC", s.lower())
    out = re.findall(r"[+\-]?\d+(?:[.,:/]\d+)?%?|[^\W\d_]+\d*", s)
    return " ".join(SHORT.get(w, w) for w in out).split()


def pieces(s):
    """Các mảnh chữ của câu, dạng số thứ tự trong bảng băm."""
    ws = words(s)
    flat = [plain(w) for w in ws]
    flat = ["#" if re.fullmatch(r"[+\-]?\d.*", w) else w for w in flat]
    out = ["w" + w for w in flat] * 2 + ["a" + w for w, p in zip(ws, flat) if w != p and p != "#"]
    out += [f"b{a}_{b}" for a, b in zip(["^"] + flat, flat + ["$"])]
    for w in flat:
        w = f"<{w}>"
        out += ["c" + w[i:i + 3] for i in range(len(w) - 2)] if len(w) > 4 else []
    return np.fromiter((zlib.crc32(p.encode()) % BUCKETS for p in out), np.int64, len(out))


class Brain:
    def __init__(self, table, out, bias, names):
        self.table, self.out, self.bias, self.names = table, out, bias, names

    @classmethod
    def load(cls, path=MODEL):
        try:
            z = np.load(path)
        except OSError:                      # thiếu file: câu nào cũng coi như chưa hiểu, trợ lý tìm trong sách hướng dẫn
            return cls(np.zeros((BUCKETS, 1), np.float32), np.zeros((1, 1), np.float32), np.zeros(1, np.float32), ["other"])
        with z:
            return cls(z["table"].astype(np.float32) * z["scale"], z["out"].astype(np.float32), z["bias"].astype(np.float32), [str(n) for n in z["names"]])

    def embed(self, text):
        p = pieces(text)
        return self.table[p].mean(0) if len(p) else np.zeros(self.table.shape[1], np.float32)

    def rank(self, text):
        """-> [(tên việc, xác suất)] từ hợp nhất tới kém hợp nhất."""
        s = self.out @ self.embed(text) + self.bias
        p = np.exp(s - s.max())
        p /= p.sum()
        return [(self.names[i], float(p[i])) for i in np.argsort(-p)]


# ------------------------------------------------------------ đọc các chi tiết trong câu
ALL = r"\b(tat ca|het|toan bo|moi (anh|tam)|ca (thu muc|album|bo|lo)|cac anh)\b"
TAGGED = r"\b(da tag|co tag|gan co|da gan co|anh tag|da chon co)\b"
UP = r"\b(tang|nang|them|keo len|cao hon|dam hon|sang hon|ruc hon|net hon|am hon|hong hon|manh hon|sang len|len|cho sang|cho ruc)\b"
DOWN = r"\b(giam|ha|bot|keo xuong|thap hon|nhat hon|toi hon|toi di|diu|bot di|xuong|lanh hon|nhe di)\b"
SMALL, BIG = r"\b(chut|xiu|ti|nhe|hoi|mot it)\b", r"\b(nhieu|manh|han|that|rat|hon nua)\b"
ASK = r"(\?|\b(lam sao|lam the nao|the nao|cach|kieu gi|la gi|de lam gi|dung lam gi|tai sao|vi sao|sao (lai|no|app|anh)|co (the|the nao)|duoc khong|khong vay|nghia la|co .* khong|khac gi|khi nao|bao nhieu)\b)"
WHERE = r"\b(o dau|cho nao|nam dau|nam o|chi (toi|minh|em|cho)|dan (toi|minh|em)|tim .* o|mo cho|den cho|toi cho|vao dau|bam vao dau|nut nao)\b"


# "tất cả", "toàn bộ", "cả bộ", "bộ lọc" viết không dấu thì lẫn với "tắt", "bỏ"
OFF = r"\b(tat(?! ca\b)|(?<!toan )(?<!ca )bo(?! (loc|suu|anh)\b)|huy|go|ngung|dung lai|thoi)\b"


class Said:
    """Một câu đã đọc: văn bản không dấu và các chi tiết tìm được trong đó."""

    def __init__(self, text):
        self.text = text
        t = self.flat = " ".join(plain(w) for w in words(text))
        has = lambda p: re.search(p, t) is not None                 # noqa: E731
        self.all, self.tagged = has(ALL), has(TAGGED)
        self.where, self.ask = has(WHERE), "?" in text or has(ASK)
        self.up = 1 if has(UP) and not has(DOWN) else -1 if has(DOWN) else 0
        self.much = .5 if has(SMALL) else 2.0 if has(BIG) else 1.0
        self.off = has(OFF) and not has(r"\bbat\b")
        self.nums = [float(x.replace(",", ".")) for x in re.findall(r"(?<![\w.])[+\-]?\d+(?:[.,]\d+)?", t)]
        self.signed = re.search(r"(?<!\w)[+\-]\d", t) is not None
        self.to = has(r"\b(len|ve|toi|den|muc|bang|la|=) \d")
        self.stars = next((int(a) for a in re.findall(r"\b([1-5]) sao\b", t)), 5 if has(r"\bnam sao\b") else None)

    @property
    def num(self):
        return self.nums[0] if self.nums else None


JOIN = r"\s*(?:,|;|\.\s|\brồi\b|\brồi thì\b|\bsau đó\b|\bxong\b|\btiếp theo\b|\broi\b|\bsau do\b)\s*(?:rồi|thì|sau đó|roi|thi|xong)?\s*"


def steps(text):
    """Câu lệnh nhiều việc -> từng việc: "chọn ảnh 4 sao rồi full auto" -> hai câu."""
    out = [s.strip() for s in re.split(JOIN, text, flags=re.I) if s and len(words(s)) > 0]
    return out or [text]


# ------------------------------------------------------------ sách hướng dẫn
class Book:
    """Tìm đoạn hợp với câu hỏi trong sách hướng dẫn (BM25 trên từ không dấu, từ ở đề mục nặng hơn)."""

    def __init__(self, text):
        self.parts = []                         # (đề mục, nội dung)
        head, body = "", []
        for line in text.split("\n") + ["# "]:
            if line.startswith("#"):
                if body and any(b.strip() for b in body):
                    self.parts.append((head, "\n".join(body).strip()))
                head, body = line.lstrip("# ").strip(), []
            else:
                body.append(line)
        bags = [Counter(self._terms(h) * 4 + self._terms(b)) for h, b in self.parts]
        self.size = [sum(b.values()) for b in bags]
        self.mean, self.bags = float(np.mean(self.size)) if bags else 1.0, bags
        df = Counter(w for b in bags for w in b)
        self.idf = {w: math.log(1 + (len(bags) - n + .5) / (n + .5)) for w, n in df.items()}

    STOP = set("la co the cua cho va de duoc khong thi ma nay do toi minh ban app anh lam sao nao gi o khi vao ra len hay hoac mot cac nhung voi bang trong theo muon".split())

    @classmethod
    def _terms(cls, s):
        ws = [w for w in plain(re.sub(r"[*`|_>]", " ", s)).replace("-", " ").split()]
        ws = [re.sub(r"[^\w]", "", w) for w in ws]
        ws = [w for w in ws if w and w not in cls.STOP]
        return ws + [f"{a} {b}" for a, b in zip(ws, ws[1:])]

    def find(self, text, n=3):
        """-> [(đề mục, đoạn trích, điểm)]."""
        q = set(self._terms(" ".join(words(text))))
        one, rare, out = [w for w in q if " " not in w], max(self.idf.values(), default=1.0), []
        for (h, b), bag, size in zip(self.parts, self.bags, self.size):
            s = sum(self.idf[w] * bag[w] * 2.2 / (bag[w] + 1.2 * (.25 + .75 * size / self.mean)) for w in q if w in bag)
            if s > 0 and sum(self.idf.get(w, rare) for w in one if w in bag) >= COVER * sum(self.idf.get(w, rare) for w in one):
                out.append((h, b, s))
        out.sort(key=lambda t: -t[2])
        return [(h, self.quote(b, q), s) for h, b, s in out[:n]]

    def quote(self, body, q):
        """Một, hai câu trong đoạn hợp với câu hỏi nhất."""
        lines = [re.sub(r"^\s*(?:[-*]|\d+\.)\s*", "", x).strip() for x in body.split("\n") if x.strip() and not re.match(r"^\s*(\||```)", x)]
        if not lines:
            return ""
        best = max(lines, key=lambda x: sum(self.idf.get(w, 0) for w in set(self._terms(x)) & q) / (1 + len(x) / 900))
        return best if len(best) <= 420 else best[:best.rfind(" ", 0, 420)] + "..."
