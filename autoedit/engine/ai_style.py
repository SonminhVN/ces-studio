"""Thói quen của người dùng: AI Auto Tone (và FULL AUTO) học từ những lần họ kéo lại thanh.

Mỗi mẫu là một ảnh AI đã đặt số rồi người dùng quyết: kéo thêm bao nhiêu ở từng thanh Basic, tính từ số của AI KHI CHƯA CỘNG thói quen.
Nhờ vậy người dùng giữ nguyên kết quả đã cộng thói quen cũng là xác nhận thói quen đó, không phải "không cần gì" (bản trước 1.12.2 tính
nhầm chỗ này nên học được một nửa rồi đứng lại).

Lần sau: thói quen chung (mọi mẫu) làm nền, ảnh cùng loại cảnh (đá bóng đêm, chạy bộ ban ngày, trong nhà...) kéo về phía riêng của loại
đó. Còn ít mẫu thì cộng dè dặt, mẫu cũ nhẹ dần. Kết quả là số cộng thẳng vào thanh kéo, sau mọi luật khác của Auto Tone: cộng vào đích độ
sáng như trước thì các luật (trần sáng, không hạ nền, giới hạn cháy) lấn mất, đo trên 26 ảnh thì 22 ảnh không đổi gì.

Dữ liệu là một file JSON nhỏ (presets/ai_style.json), xuất / nhập được để chia sẻ trong ban. Nơi gọi: ui/develop/taste.py."""
from __future__ import annotations

import base64
import json
import math
import os
import random
import time

import numpy as np

from autoedit import disk
from autoedit.paths import read_json

FORMULA = 2                  # công thức Auto Tone đang dùng. Đổi cách AI đo sáng thì tăng số này: mẫu cũ so với số cũ, không dùng tiếp được
SLIDERS = ("exposure", "contrast", "highlights", "shadows", "whites", "blacks", "vibrance")
NAMES = ("Exposure", "Contrast", "Highlights", "Shadows", "Whites", "Blacks", "Vibrance")
MOST = np.array([1.0, 40, 40, 40, 40, 40, 30])        # một mẫu, và phần cộng thêm, không quá mức này
LEAST = np.array([.03, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5])  # cộng ít hơn thế thì thôi, để số của AI không lắt nhắt
MAX_SAMPLES = 600
HALF_LIFE = 60               # thói quen chung: mẫu cũ hơn chừng này mẫu thì nặng một nửa
HALF_LIFE_SCENE = 10         # ... theo loại cảnh: chỉ tính các mẫu CÙNG CẢNH đến sau. Đổi gu là theo kịp, mà chụp cả tháng cảnh khác vẫn nhớ cảnh này
FAR = np.array([.5, 20, 20, 20, 20, 20, 15])          # một mẫu lệch mẫu giữa quá chừng này thì chỉ tính tới đây: lỡ tay một lần không kéo lệch cả thói quen
DOUBT = 3.0                  # coi như đã có sẵn chừng này mẫu "không cần chỉnh": vài lần đầu chỉ cộng một phần
DOUBT_SCENE = 1.0            # ... và chừng này mẫu theo thói quen chung, trước khi tin phần riêng của loại cảnh
ENOUGH = 3.0                 # chưa thấy đủ chừng này lần thì phần cộng không quá FAR nhân với tỉ lệ đã thấy: một tấm cá biệt không kéo cả loạt sau đó
ALIKE = (.50, .68)           # độ giống giữa hai ảnh: dưới mức đầu là khác cảnh, từ mức sau là cùng cảnh (cùng buổi chụp thường 0,53 - 0,75)


def pack(emb) -> str:
    """Đặc trưng cảnh (ai_scene.recognize) -> chuỗi ngắn, 1 byte mỗi số; độ giống lệch không quá 0,003."""
    v = np.asarray(emb, np.float32).ravel()
    return base64.b64encode(np.round(v / max(float(np.abs(v).max()), 1e-9) * 127).astype(np.int8).tobytes()).decode()


def _unpack(codes):
    """-> (ma trận int8 các đặc trưng, độ dài từng hàng). Mẫu của mô hình nhận cảnh khác (độ dài khác) thành hàng 0: chỉ góp vào thói quen chung."""
    rows = [np.frombuffer(base64.b64decode(c), np.int8) for c in codes]
    n = max(map(len, rows), default=0)
    m = np.array([r if len(r) == n else np.zeros(n, np.int8) for r in rows], np.int8).reshape(len(rows), n)
    return m, np.maximum(np.linalg.norm(m.astype(np.float32), axis=1), 1e-9)


def _mean(s, w, base, doubt):
    """Trung bình có trọng số w của các mẫu s, kéo về `base` như thể đã có sẵn `doubt` mẫu ở đó. Mẫu lệch quá xa mẫu giữa thì chỉ tính tới mức FAR."""
    total = w.sum()
    if total <= 0:
        return base
    order = np.argsort(s, 0)
    half = np.argmax(np.cumsum(w[order], 0) >= total / 2, 0)
    mid = s[order[half, range(s.shape[1])], range(s.shape[1])]
    return (w @ np.clip(s, mid - FAR, mid + FAR) + doubt * base) / (total + doubt)


def sliders(edit):
    """Các thanh Basic của một thiết lập, đúng thứ tự SLIDERS."""
    return [round(float((edit or {}).get(k) or 0.0), 2) for k in SLIDERS]


class StyleMemory:
    def __init__(self, path=None):
        self.path = path
        self.samples: list[dict] = []
        self.old: list[dict] = []    # mẫu của công thức cũ: giữ trong file, không dùng
        self.enabled = True          # học từ thao tác
        self.apply = True            # cộng thói quen khi chạy AI
        self.note = ""               # có trục trặc với file thì nói ở đây
        self._ready = None           # (cảnh, thanh, trọng số): dựng khi cần, mẫu đổi thì bỏ
        if path and os.path.isfile(path):
            try:
                self._from_dict(read_json(path))
            except (ValueError, TypeError, KeyError, AttributeError) as e:      # file hỏng: cất riêng, không ghi đè mất
                self.samples, self.old, self.note = [], [], f"File thói quen AI bị hỏng ({e}), đã cất thành {os.path.basename(path)}.hong"
                try:
                    disk.replace(path, path + ".hong")
                except OSError:
                    self.path = None
            except OSError as e:                                                # đang bị khoá, ổ lỗi: lần này học tạm, không đụng vào file
                self.path, self.note = None, f"Không đọc được file thói quen AI ({e}), lần mở app này không ghi thêm"

    def __getstate__(self):                                                     # gửi cho tiến trình khác: chỉ những gì predict cần
        return {"apply": self.apply, "_ready": self._arrays(), "samples": range(len(self.samples))}

    # ---------------------------------------------------------------- lưu / nạp
    def _from_dict(self, d):
        good = [s for s in d.get("samples", []) if isinstance(s, dict) and s.get("v") == FORMULA and isinstance(s.get("e"), str) and isinstance(s.get("s"), dict)]
        ids = {id(s) for s in good}
        self.samples, self._ready = good[-MAX_SAMPLES:], None
        self.old = ([s for s in d.get("samples", []) if id(s) not in ids] + list(d.get("old") or []))[:MAX_SAMPLES]
        self.enabled, self.apply = bool(d.get("enabled", True)), bool(d.get("apply", True))

    def to_dict(self):
        return {"version": 2, "enabled": self.enabled, "apply": self.apply, "samples": self.samples, **({"old": self.old} if self.old else {})}

    def save(self):
        self._ready = None
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False)
        disk.replace(tmp, self.path)

    def export(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({**self.to_dict(), "old": []}, f, ensure_ascii=False, indent=0)

    def import_(self, path, merge=True):
        """-> số mẫu nhận thêm. File của bản trước 1.12.2 cho 0 mẫu: số liệu trong đó so với công thức cũ."""
        other = StyleMemory()
        other._from_dict(read_json(path))
        have = {s.get("id") for s in self.samples} if merge else set()
        new = [s for s in other.samples if s.get("id") not in have]
        self.samples = ((self.samples if merge else []) + new)[-MAX_SAMPLES:]
        self.save()
        return len(new)

    def clear(self):
        self.samples, self.old = [], []
        self.save()

    def __len__(self):
        return len(self.samples)

    # ---------------------------------------------------------------- học
    def add(self, scene: str, ai: list, own: dict, user: list, weight=1.0, name="", replace=None, save=True):
        """Người dùng đã quyết xong một ảnh. ai, user: các thanh do AI đặt và các thanh sau cùng (theo SLIDERS). own: phần thói quen đã nằm sẵn
        trong ai. replace: số của mẫu trước đó của chính ảnh này. -> số của mẫu, None nếu số liệu hỏng."""
        want = np.array(user, np.float64) - np.array(ai, np.float64) + [float(own.get(k, 0.0)) for k in SLIDERS]
        if not np.isfinite(want).all():
            return None
        want = np.clip(want, -MOST, MOST)
        me = replace or random.getrandbits(48)
        self.samples = [s for s in self.samples if s.get("id") != me]
        self.samples.append({"v": FORMULA, "id": me, "t": round(time.time()), "e": scene, "s": {k: round(float(v), 2) for k, v in zip(SLIDERS, want) if abs(v) > .004},
                             "w": round(float(weight), 2), "n": name})
        del self.samples[:-MAX_SAMPLES]
        self._ready = None
        if save:
            self.save()
        return me

    # ---------------------------------------------------------------- dự đoán
    def _arrays(self):
        if self._ready is None:
            n = len(self.samples)
            s = np.array([[float(x["s"].get(k, 0.0)) for k in SLIDERS] for x in self.samples]).reshape(n, len(SLIDERS))
            w = np.array([float(x.get("w", 1.0)) for x in self.samples])
            self._ready = _unpack([x["e"] for x in self.samples]), s, w
        return self._ready

    def predict(self, emb):
        """-> (phần cộng thêm {thanh: số}, {n: số ảnh đã học, similar: số ảnh cùng loại cảnh}). Chưa có gì để cộng thì {}."""
        n = len(self.samples)
        if n == 0 or not self.apply:
            return {}, {"n": n, "similar": 0}
        (scenes, size), s, w = self._arrays()
        every = w * .5 ** (np.arange(n)[::-1] / HALF_LIFE)
        out, proof = _mean(s, every, np.zeros(len(SLIDERS)), DOUBT), every.sum() / 3          # proof: đã thấy bao nhiêu lần; cảnh khác thì ba lần tính một
        close = np.zeros(n)
        if emb is not None and scenes.shape[1] == np.size(emb):
            e = np.asarray(emb, np.float32).ravel()
            like = scenes.astype(np.float32) @ e / (size * max(float(np.linalg.norm(e)), 1e-9))
            close = np.clip((like - ALIKE[0]) / (ALIKE[1] - ALIKE[0]), 0, 1) ** 3
            later = np.cumsum(close[::-1])[::-1] - close                         # sau mẫu này còn bao nhiêu mẫu cùng cảnh
            near = close * w * .5 ** (later / HALF_LIFE_SCENE)
            out, proof = _mean(s, near, out, DOUBT_SCENE), max(proof, near.sum())
        most = MOST if proof >= ENOUGH else FAR * proof / ENOUGH
        out = np.where(np.abs(out) < LEAST, 0.0, np.clip(out, -most, most))
        got = {k: round(float(v), 2) if k == "exposure" else float(round(float(v))) for k, v in zip(SLIDERS, out)}
        return {k: v for k, v in got.items() if v and math.isfinite(v)}, {"n": n, "similar": int((close > .15).sum())}

    # ---------------------------------------------------------------- tóm tắt cho người dùng
    def summary(self):
        n = len(self.samples)
        past = f"\n\n{len(self.old)} mẫu học bằng công thức cũ (trước 1.12.2) được để riêng, không dùng nữa." if self.old else ""
        if n == 0:
            return "Chưa học được gì. Bấm AI Auto Tone hoặc FULL AUTO rồi kéo lại thanh theo ý bạn, AI sẽ ghi nhớ." + past
        _e, s, w = self._arrays()
        moved = sum(1 for x in self.samples if x["s"])
        head = f"Đã học {n} ảnh: {moved} ảnh cần chỉnh thêm, {n - moved} ảnh giữ nguyên số của AI."
        mean = np.where(np.abs(w @ s / w.sum()) < LEAST, 0.0, w @ s / w.sum())
        parts = told(dict(zip(SLIDERS, mean)))
        return head + (f" So với AI, bạn thường kéo thêm: {parts}." if parts else " Nhìn chung bạn giữ gần như nguyên số của AI.") + past


def told(own):
    """{thanh: số} -> "Exposure +0.25, Shadows +8"."""
    return ", ".join(f"{name} {own[k]:+.2f}" if k == "exposure" else f"{name} {own[k]:+.0f}" for k, name in zip(SLIDERS, NAMES) if own.get(k))


def default_path(preset_dir):
    """Nơi lưu; biến môi trường CES_STYLE_FILE để dùng file khác (kiểm thử, nhiều người chung máy)."""
    return os.environ.get("CES_STYLE_FILE") or os.path.join(preset_dir, "ai_style.json")
