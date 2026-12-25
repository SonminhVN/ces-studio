"""Dạy bộ não của trợ lý trong app (autoedit/ai/helper.py) từ các mẫu câu trong autoedit/ui/helper/skills.py.

    python3 tools/day_tro_ly.py        khoảng 1 phút, ghi autoedit/models/tro_ly.npz

Mỗi mẫu câu được ghép với các cách nói hay gặp ("làm sao để...", "... ở đâu", "... giúp tôi"), rồi làm "bẩn" như người gõ thật: bỏ dấu, viết
tắt, rớt chữ, gõ nhầm. Mạng chỉ gồm một bảng véc-tơ và một lớp tuyến tính nên dạy được bằng numpy, không cần card đồ hoạ."""
from __future__ import annotations

import os
import random
import re
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ai import helper  # noqa: E402
from autoedit.ui.helper.skills import SKILLS  # noqa: E402
from tools.cau_doi_thuong import SAY, WRAP  # noqa: E402

DO = ("{}", "{}", "{}", "{} đi", "{} giúp tôi", "hãy {}", "giúp mình {}", "{} cho ảnh này", "{} cho tất cả ảnh", "tôi muốn {}", "{} nhé", "{} dùm", "làm ơn {}", "{} ảnh đang chọn",
      "{} các ảnh đã tag", "cần {}", "bạn {} hộ mình")
HOW = ("làm sao để {}", "cách {}", "{} như thế nào", "{} kiểu gì", "muốn {} thì làm sao", "có {} được không", "{} thế nào", "làm thế nào để {}", "app có {} không", "{} sao vậy", "hướng dẫn {}")
WHERE = ("{} ở đâu", "nút {} ở đâu", "chỉ tôi chỗ {}", "{} nằm ở đâu", "tìm {} ở đâu", "vào đâu để {}", "chỗ nào để {}", "dẫn tôi tới {}")
WHAT = ("{} là gì", "{} để làm gì", "{} dùng làm gì", "tính năng {}", "{} có tác dụng gì", "khi nào dùng {}")
TALK = ("hello", "who", "thanks", "dumb", "other")
SLANG = {"không": "ko", "được": "đc", "gì": "j", "vậy": "z", "nhiều": "nhìu", "làm": "lm", "với": "vs", "cũng": "cx", "mình": "mik", "rồi": "r", "bao nhiêu": "bn"}


def spread(pattern):
    """Mẫu "{a|b} c" -> mọi câu ghép được (nhiều quá thì lấy ngẫu nhiên)."""
    out = [""]
    for part in re.split(r"(\{[^}]*\})", pattern):
        opts = part[1:-1].split("|") if part.startswith("{") else [part]
        out = [a + b for a in out for b in opts]
        if len(out) > 60:
            out = random.sample(out, 60)
    return [" ".join(s.split()) for s in out if s.strip()]


def dirty(s):
    """Gõ như người thật."""
    s = re.sub("#", lambda _m: random.choice(("5", "10", "20", "50", "100", "200", "0.5", "3", "4", "300")), s)
    if random.random() < .15:
        for a, b in SLANG.items():
            s = s.replace(a, b)
    ws = s.split()
    if len(ws) > 3 and random.random() < .12:
        ws.pop(random.randrange(len(ws)))
    if random.random() < .1:
        i = random.randrange(len(ws))
        w = ws[i]
        if len(w) > 3:
            k = random.randrange(len(w) - 1)
            ws[i] = w[:k] + (w[k + 1] + w[k] + w[k + 2:] if random.random() < .5 else w[k + 1:])
    s = " ".join(ws)
    return helper.plain(s) if random.random() < .45 else s


def samples(per):
    """-> [(câu, số thứ tự việc)], mỗi việc `per` câu."""
    out = []
    for i, k in enumerate(SKILLS):
        base = [s for p in (*k.ask, k.name) for s in spread(p)]
        for _ in range(per * (3 if k.key == "other" else 1)):
            s = random.choice(base)
            if k.key not in TALK:
                s = random.choice(random.choices((DO, HOW, WHERE, WHAT), (5, 3, 2, 1))[0]).format(s)
            out.append((dirty(s), i))
        # câu đời thường: mỗi mẫu một phần bằng nhau, để mẫu ghép được ít câu không bị mẫu nhiều câu lấn mất
        for p in SAY.get(k.key, ()):
            many = spread(p)
            for _ in range(per // len(SAY[k.key]) + 1):
                s = random.choice(many)
                out.append((dirty(s if k.key in TALK else random.choice(WRAP).format(s)), i))
    vocab = sorted({w for k in SKILLS if k.key == "other" for p in k.ask for s in spread(p) for w in s.split()})
    odd = "trời mưa bóng đá hôm qua con mèo ăn cơm đi chơi biển nhà bạn gái xe máy trường học bài toán lịch sử phim hay nhạc sách tiền điện thoại quán cà phê mua bán đường phố".split()
    out += [(dirty(" ".join(random.choices(vocab + odd, k=random.randint(2, 7)))), len(SKILLS) - 1) for _ in range(per * 2)]
    return out


def train(data, n_class, epochs=7, batch=256, rate=.02):
    """Trung bình véc-tơ các mảnh -> softmax. Adam viết tay, chỉ cập nhật những dòng của bảng có dùng tới."""
    r = np.random.default_rng(0)
    E = r.normal(0, .1, (helper.BUCKETS, helper.WIDTH)).astype(np.float32)
    W, b = np.zeros((n_class, helper.WIDTH), np.float32), np.zeros(n_class, np.float32)
    mom = [np.zeros_like(a) for a in (E, W, b)], [np.zeros_like(a) for a in (E, W, b)]
    ids = [helper.pieces(s) for s, _ in data]
    y = np.array([c for _, c in data])
    t = 0
    for ep in range(epochs):
        order, loss, hit = r.permutation(len(data)), 0.0, 0
        for at in range(0, len(order), batch):
            idx = [i for i in order[at:at + batch] if len(ids[i])]
            flat, size = np.concatenate([ids[i] for i in idx]), np.array([len(ids[i]) for i in idx])
            keep = r.random(len(flat)) > .15                                # bỏ bớt mảnh: khỏi dựa vào một từ duy nhất
            row = np.repeat(np.arange(len(idx)), size)
            w = (keep / np.maximum(np.bincount(row, keep, len(idx)), 1)[row]).astype(np.float32)[:, None]
            h = np.zeros((len(idx), helper.WIDTH), np.float32)
            np.add.at(h, row, E[flat] * w)
            s = h @ W.T + b
            p = np.exp(s - s.max(1, keepdims=True))
            p /= p.sum(1, keepdims=True)
            c = y[idx]
            loss -= float(np.log(p[np.arange(len(idx)), c] + 1e-9).sum())
            hit += int((p.argmax(1) == c).sum())
            g = p
            g[np.arange(len(idx)), c] -= 1
            g -= .06 * (1 / n_class - np.eye(n_class, dtype=np.float32)[c])          # làm mềm nhãn: bớt quá tự tin
            g /= len(idx)
            t += 1
            used, inv = np.unique(flat, return_inverse=True)
            gE = np.zeros((len(used), helper.WIDTH), np.float32)
            np.add.at(gE, inv, (g @ W)[row] * w)
            lr = rate * (1 - ep / epochs) * np.sqrt(1 - .999 ** t) / (1 - .9 ** t)
            for a, m, v, sel, d in ((E, mom[0][0], mom[1][0], used, gE + 1e-5 * E[used]), (W, mom[0][1], mom[1][1], slice(None), g.T @ h + 1e-4 * W), (b, mom[0][2], mom[1][2], slice(None), g.sum(0))):
                m[sel] = .9 * m[sel] + .1 * d
                v[sel] = .999 * v[sel] + .001 * d * d
                a[sel] -= lr * m[sel] / (np.sqrt(v[sel]) + 1e-8)
        print(f"lượt {ep + 1}: sai số {loss / len(data):.3f}, đúng {hit / len(data):.3f}", flush=True)
    return E, W, b


def main():
    random.seed(1)
    t = time.time()
    data = samples(420)
    print(len(data), "câu,", len(SKILLS), "việc")
    E, W, b = train(data, len(SKILLS))
    scale = float(np.abs(E).max() / 127)
    np.savez_compressed(helper.MODEL, table=np.round(E / scale).astype(np.int8), scale=np.float32(scale), out=W.astype(np.float16), bias=b.astype(np.float16),
                        names=np.array([k.key for k in SKILLS]))
    print(f"{time.time() - t:.0f} s, {os.path.getsize(helper.MODEL) >> 10} KB")


if __name__ == "__main__":
    main()
