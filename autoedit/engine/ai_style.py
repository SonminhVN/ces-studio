"""Học phong cách người dùng cho AI Auto Tone (cá nhân hoá theo thao tác).

Mỗi lần người dùng bấm AI Auto Tone rồi kéo lại thanh, app so ảnh theo thông số của người dùng với ảnh theo thông
số AI: chênh lệch độ sáng (trung độ, vùng tối, vùng sáng, điểm đen, độ tương phản, độ đậm màu, độ sáng khuôn mặt)
được lưu thành một "mẫu", kèm đặc trưng loại cảnh (từ ai_scene). Giữ nguyên thông số AI rồi chuyển ảnh = mẫu
"đồng ý" (chênh lệch 0, trọng số nhẹ hơn).

Lần sau, dự đoán chỉnh thêm = trộn
  * trung bình mọi mẫu (thói quen chung: "thích sáng hơn", "thích tương phản hơn"...), mẫu mới nặng hơn mẫu cũ;
  * trung bình các mẫu của ảnh GIỐNG ảnh này (cùng loại cảnh: đá bóng đêm, trong nhà, chân dung...);
rồi co lại khi còn ít mẫu (n / (n + 3)) để vài lần chỉnh đầu không làm AI lệch mạnh.
Dữ liệu là một file JSON nhỏ (presets/ai_style.json), xuất / nhập được để chia sẻ phong cách trong ban.
"""
from __future__ import annotations

import json
import os
import time

import numpy as np

from autoedit import disk
from autoedit.paths import read_json

KEYS = ("med", "p25", "p75", "p995", "p005", "C", "face")
LIMIT = {"med": 0.15, "p25": 0.15, "p75": 0.15, "p995": 0.08, "p005": 0.05, "C": 0.12, "face": 0.15}
MAX_SAMPLES = 600
HALF_LIFE = 150          # số mẫu: mẫu cũ hơn chừng này nặng một nửa
TAU = 0.08               # độ "kén" khi so loại cảnh (cosine): nhỏ = chỉ dựa vào ảnh rất giống
SHRINK = 3.0


def _unit(v):
    v = np.asarray(v, np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-9 else v


class StyleMemory:
    def __init__(self, path=None):
        self.path = path
        self.samples: list[dict] = []
        self._emb = None             # đặc trưng của mọi mẫu dạng ma trận, dựng khi cần, mẫu đổi thì bỏ
        self.enabled = True          # học từ thao tác
        self.apply = True            # dùng phong cách đã học khi chạy AI
        if path and os.path.isfile(path):
            try:
                self._from_dict(read_json(path))
            except (OSError, ValueError, TypeError, KeyError):
                self.samples = []

    # ---------------------------------------------------------------- lưu / nạp
    def _from_dict(self, d):
        self.samples = [s for s in d.get("samples", []) if isinstance(s, dict) and "d" in s and "e" in s]
        self._emb = None
        self.enabled = bool(d.get("enabled", True))
        self.apply = bool(d.get("apply", True))

    def to_dict(self):
        return {"version": 1, "enabled": self.enabled, "apply": self.apply, "samples": self.samples}

    def save(self):
        self._emb = None
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False)
        disk.replace(tmp, self.path)

    def export(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=0)

    def import_(self, path, merge=True):
        d = read_json(path)
        other = StyleMemory()
        other._from_dict(d)
        self.samples = (self.samples + other.samples if merge else other.samples)[-MAX_SAMPLES:]
        self.save()
        return len(other.samples)

    def clear(self):
        self.samples = []
        self.save()

    def __len__(self):
        return len(self.samples)

    # ---------------------------------------------------------------- học
    def add(self, emb, ai_stats: dict, user_stats: dict, ai_edit: dict, user_edit: dict, labels=(), name=""):
        """Một lần người dùng sửa (hoặc giữ nguyên) kết quả AI."""
        d = {k: float(np.clip(user_stats.get(k, 0) - ai_stats.get(k, 0), -LIMIT[k], LIMIT[k])) for k in KEYS
             if k in ai_stats and k in user_stats}
        changed = any(abs(v) > 0.004 for v in d.values())
        sl = {k: round(float(user_edit.get(k, 0)) - float(ai_edit.get(k, 0)), 2)
              for k in set(ai_edit) | set(user_edit)}
        self.samples.append({"t": round(time.time()), "e": [round(float(x), 4) for x in _unit(emb)],
                             "d": {k: round(v, 4) for k, v in d.items()}, "s": {k: v for k, v in sl.items() if v},
                             "w": 1.0 if changed else 0.5, "l": [str(x) for x in labels][:3], "n": name})
        del self.samples[:-MAX_SAMPLES]
        self.save()
        return changed

    # ---------------------------------------------------------------- dự đoán
    def predict(self, emb):
        """-> (chênh lệch đích {khoá: giá trị}, thông tin {n, giống, ...}). Chưa có mẫu -> ({}, ...)."""
        n = len(self.samples)
        if n == 0 or not self.apply:
            return {}, {"n": n, "similar": 0}
        e = _unit(emb)
        if self._emb is None or len(self._emb) != n:
            self._emb = np.array([s["e"] for s in self.samples], np.float32)
        E = self._emb
        if E.shape[1] != e.shape[0]:                       # mẫu từ mô hình nhận diện khác: chỉ dùng thói quen chung
            sim = np.zeros(n, np.float32)
        else:
            sim = E @ e
        age = np.arange(n)[::-1]
        rec = np.power(0.5, age / HALF_LIFE) * np.array([s.get("w", 1.0) for s in self.samples])
        kern = np.exp((sim - 1.0) / TAU) * rec
        out = {}
        a = float(kern.sum() / (kern.sum() + 1.0))           # nhiều ảnh giống -> tin phần "cùng loại cảnh"
        for k in KEYS:
            v = np.array([s["d"].get(k, 0.0) for s in self.samples], np.float32)
            g = float((rec * v).sum() / max(rec.sum(), 1e-9))
            loc = float((kern * v).sum() / max(kern.sum(), 1e-9)) if kern.sum() > 1e-6 else g
            out[k] = (1 - a) * g + a * loc
        shrink = n / (n + SHRINK)
        out = {k: float(np.clip(v * shrink, -LIMIT[k], LIMIT[k])) for k, v in out.items()}
        return out, {"n": n, "similar": int((sim > 0.85).sum()), "local": round(a, 2)}

    # ---------------------------------------------------------------- tóm tắt cho người dùng
    def summary(self):
        n = len(self.samples)
        if n == 0:
            return "Chưa học được gì: bấm AI Auto Tone rồi chỉnh lại theo ý bạn, AI sẽ ghi nhớ."
        sl = {}
        for s in self.samples:
            for k, v in s.get("s", {}).items():
                sl.setdefault(k, []).append(v)
        mean = {k: float(np.mean(v + [0.0] * (n - len(v)))) for k, v in sl.items()}
        names = {"exposure": "Exposure", "contrast": "Contrast", "highlights": "Highlights", "shadows": "Shadows",
                 "whites": "Whites", "blacks": "Blacks", "vibrance": "Vibrance"}
        parts = []
        for k, lab in names.items():
            v = mean.get(k, 0.0)
            if k == "exposure" and abs(v) >= 0.05:
                parts.append(f"{lab} {v:+.2f}")
            elif k != "exposure" and abs(v) >= 2:
                parts.append(f"{lab} {v:+.0f}")
        edited = sum(1 for s in self.samples if s.get("w", 1) >= 1)
        head = f"Đã học {n} ảnh ({edited} lần bạn chỉnh lại, {n - edited} lần giữ nguyên)."
        if parts:
            return head + " So với AI, bạn thường kéo: " + ", ".join(parts) + "."
        return head + " Bạn gần như giữ nguyên đề xuất của AI."


def default_path(preset_dir):
    """Nơi lưu phong cách; biến môi trường CES_STYLE_FILE để dùng file khác (kiểm thử, nhiều người chung máy)."""
    return os.environ.get("CES_STYLE_FILE") or os.path.join(preset_dir, "ai_style.json")


__all__ = ["StyleMemory", "default_path", "KEYS"]
