"""Trợ lý chỉnh ảnh bằng Claude (Anthropic API).

Gửi ảnh preview hiện tại (thu nhỏ) + thông số develop đang có + yêu cầu của người dùng, nhận về
lời khuyên (tiếng Việt) và danh sách thông số mới (giá trị tuyệt đối) để app áp vào ảnh.

Đăng nhập: API key dán trong cài đặt, hoặc để trống để thư viện `anthropic` tự tìm
(biến ANTHROPIC_API_KEY, hoặc phiên đăng nhập trình duyệt bằng lệnh `ant auth login`).
Không phụ thuộc Qt: phần giao diện nằm ở ui/develop/ai_panel.py.
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json

import numpy as np
from PIL import Image

from autoedit.engine import develop as dv

MODELS = [("claude-opus-5-5", "Claude Opus 5.5 — tốt nhất (mặc định)"),
          ("claude-sonnet-5-5", "Claude Sonnet 5.5 — nhanh, rẻ hơn"),
          ("claude-haiku-5-5", "Claude Haiku 5.5 — rẻ nhất")]
DEFAULT_MODEL = MODELS[0][0]
# mô hình có dự phòng phía máy chủ khi bị từ chối (refusal) -> chạy lại trên mô hình khác trong cùng lần gọi
SERVER_FALLBACK = {"claude-opus-5-5", "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
IMG_SIDE = 1280          # cạnh dài ảnh gửi đi (~1.200 token ảnh)
HISTORY_TURNS = 6        # số lượt hỏi/đáp cũ gửi kèm (chỉ chữ, không kèm ảnh cũ)
CONSOLE_URL = "https://platform.claude.com"

_TONE = ["exposure", "contrast", "highlights", "shadows", "whites", "blacks"]
RANGES: dict[str, tuple[float, float]] = {"temp": (-100, 100), "tint": (-100, 100), "exposure": (-5, 5)}
RANGES.update(dict.fromkeys(_TONE[1:] + ["texture", "clarity", "dehaze", "vibrance", "saturation", "pc_highlights", "pc_lights", "pc_darks", "pc_shadows", "cg_balance", "vig_amount"], (-100, 100)))
for _c in dv.COLORS8:
    RANGES.update({f"{p}_{_c}": (-100, 100) for p in ("hue", "sat", "lum", "bw")})
for _r in ("shadow", "mid", "high", "global"):
    RANGES.update({f"cg_{_r}_h": (0, 360), f"cg_{_r}_s": (0, 100), f"cg_{_r}_l": (-100, 100)})
RANGES.update({"cg_blend": (0, 100), "sharp_amount": (0, 150), "nr_lum": (0, 100), "nr_color": (0, 100),
               "vig_mid": (0, 100), "vig_feather": (0, 100), "grain_amount": (0, 100)})
KEYS = list(RANGES)

SCHEMA = {
    "type": "object",
    "properties": {
        "advice": {"type": "string"},
        "treatment": {"type": "string", "enum": ["keep", "color", "bw"]},
        "changes": {"type": "array", "items": {
            "type": "object",
            "properties": {"key": {"type": "string", "enum": KEYS}, "value": {"type": "number"}},
            "required": ["key", "value"], "additionalProperties": False}},
    },
    "required": ["advice", "treatment", "changes"],
    "additionalProperties": False,
}

SYSTEM = """You are the photo-editing assistant built into CES Studio, a JPG photo editor used by the CES \
Humanities Sports Board ("Ban điều hành Thể thao Nhân văn CES"), a student organization (sports such as football, \
events, portraits, stage shows).

Each request gives you: the photo as it currently looks (all current settings already applied), the current \
non-default settings, and the user's request in Vietnamese. Reply with:
- advice: Vietnamese, short and practical (2-6 sentences or "- " bullet lines). If you change settings, say what \
you changed and why in plain words. If the user only asks a question or wants feedback, answer it.
- treatment: "bw" to convert to black & white, "color" to go back to color, otherwise "keep".
- changes: the settings to change, as ABSOLUTE target values (not deltas) within each key's range. Include only \
keys you want to change. Leave the list empty when the user only wants advice.

Because the photo already reflects the current settings, a small extra step means adjusting from the current \
value (exposure 0.30 -> 0.55). Edit in a natural, tasteful way that suits the subject unless the user asks for a \
strong look. Prefer a few meaningful changes over touching everything; keep skin tones natural.

Settings (standard raw-editor develop sliders; 0 = neutral unless noted):
- temp, tint (-100..100): relative white balance; + is warmer / more magenta.
- exposure (-5..5, stops). contrast, highlights, shadows, whites, blacks (-100..100).
- texture, clarity, dehaze, vibrance, saturation (-100..100).
- pc_highlights, pc_lights, pc_darks, pc_shadows (-100..100): parametric tone curve regions.
- hue_*, sat_*, lum_* for red, orange, yellow, green, aqua, blue, purple, magenta (-100..100): color mixer.
- bw_* (-100..100): black & white mix per color (only meaningful in black & white).
- cg_shadow_*, cg_mid_*, cg_high_*, cg_global_*: color grading; _h hue 0..360, _s saturation 0..100 \
(subtle looks use 5..25), _l luminance -100..100. cg_blend 0..100 (default 50), cg_balance -100..100.
- sharp_amount 0..150, nr_lum 0..100 (luminance noise reduction), nr_color 0..100.
- vig_amount -100..100 (negative darkens corners), vig_mid 0..100 (default 50), vig_feather 0..100 (default 50).
- grain_amount 0..100."""


class AiError(Exception):
    """Lỗi hiển thị thẳng cho người dùng (tiếng Việt). kind: "auth" (cần đăng nhập lại), "credit", ""."""

    def __init__(self, msg, kind=""):
        super().__init__(msg)
        self.kind = kind


def sdk_available() -> bool:
    return importlib.util.find_spec("anthropic") is not None


def current_settings(edit: dict | None) -> dict:
    """Các thông số có trong RANGES đang khác mặc định (+ bw)."""
    e = edit or {}
    out = {}
    for k in KEYS:
        v = dv.get(e, k)
        if isinstance(v, (int, float)) and abs(float(v) - float(dv.DEFAULTS.get(k, 0.0))) > 1e-6:
            out[k] = round(float(v), 2)
    if dv.get(e, "bw"):
        out["bw"] = True
    return out


def encode_image(rgb, side: int = IMG_SIDE) -> str:
    """Ảnh RGB (float 0..1 hoặc uint8) -> JPEG base64, cạnh dài tối đa `side`."""
    a = np.asarray(rgb)
    if a.dtype != np.uint8:
        a = (np.clip(a, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    im = Image.fromarray(a[..., :3])
    if max(im.size) > side:
        im.thumbnail((side, side), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")


def build_messages(img_b64: str, edit: dict | None, prompt: str, history=(), info: str = "") -> list:
    """history: [(yêu cầu cũ, json trả lời cũ)] — chỉ gửi chữ; ảnh chỉ kèm ở lượt mới nhất."""
    msgs = []
    for q, a in list(history)[-HISTORY_TURNS:]:
        msgs.append({"role": "user", "content": q})
        msgs.append({"role": "assistant", "content": a})
    state = json.dumps(current_settings(edit), ensure_ascii=False, sort_keys=True)
    text = (f"Photo: {info}\n" if info else "") + f"Current settings: {state}\n\nRequest: {prompt.strip()}"
    msgs.append({"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img_b64}},
        {"type": "text", "text": text}]})
    return msgs


def parse_reply(text: str) -> dict:
    """JSON trả về -> {"advice", "treatment", "changes": {key: value đã kẹp trong khoảng}}."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as e:
        raise AiError(f"Claude trả về dữ liệu không đọc được: {e}") from e
    if not isinstance(data, dict):
        raise AiError("Claude trả về dữ liệu không đúng dạng.")
    changes = {}
    for c in data.get("changes") or []:
        if not isinstance(c, dict):
            continue
        k, v = c.get("key"), c.get("value")
        if k in RANGES and isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v):
            lo, hi = RANGES[k]
            changes[k] = round(float(min(hi, max(lo, v))), 2 if k == "exposure" else 1)
    tr = data.get("treatment")
    return {"advice": str(data.get("advice") or "").strip(),
            "treatment": tr if tr in ("color", "bw") else "keep", "changes": changes}


def to_updates(result: dict) -> dict:
    """Kết quả -> các khoá develop cần ghi vào ảnh."""
    up = dict(result.get("changes") or {})
    if result.get("treatment") == "bw":
        up["bw"] = True
    elif result.get("treatment") == "color":
        up["bw"] = False
    return up


def _client(api_key: str, timeout: float = 180.0):
    try:
        import anthropic
    except ImportError as e:
        raise AiError("Chưa cài thư viện “anthropic”. Chạy lại Chay_Giao_Dien.bat (tự cài theo requirements.txt) "
                      "hoặc: pip install anthropic") from e
    kw = {"timeout": timeout, "max_retries": 2}
    try:
        return anthropic, (anthropic.Anthropic(api_key=api_key, **kw) if api_key else anthropic.Anthropic(**kw))
    except anthropic.AnthropicError as e:
        raise AiError(str(e), "auth") from e


def _call(anthropic, fn, model=""):
    """Gọi API, đổi mọi lỗi thành AiError tiếng Việt. kind="auth": chưa đăng nhập / key sai -> mở hộp đăng nhập."""
    try:
        return fn()
    except TypeError as e:          # không tìm thấy cách xác thực nào
        if "authentication" in str(e).lower():
            raise AiError("Chưa đăng nhập Claude.", "auth") from e
        raise
    except anthropic.AuthenticationError as e:
        raise AiError("API key không đúng, đã bị xoá hoặc phiên đăng nhập đã hết hạn.", "auth") from e
    except anthropic.PermissionDeniedError as e:
        raise AiError(f"Tài khoản không có quyền dùng mô hình này: {e.message}") from e
    except anthropic.NotFoundError as e:
        raise AiError(f"Không tìm thấy mô hình “{model}”: {e.message}") from e
    except anthropic.RateLimitError as e:
        raise AiError("Đang bị giới hạn tần suất (rate limit). Đợi một lát rồi thử lại.") from e
    except anthropic.BadRequestError as e:
        msg = e.message or ""
        if "credit balance" in msg.lower():
            raise AiError("Tài khoản Claude Console hết tín dụng (credit). Nạp thêm ở mục Billing trên "
                          f"{CONSOLE_URL}.", "credit") from e
        raise AiError(f"Yêu cầu bị từ chối: {msg}") from e
    except anthropic.APIStatusError as e:
        raise AiError(f"Lỗi máy chủ Anthropic ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AiError("Không kết nối được tới Anthropic. Kiểm tra mạng / tường lửa.") from e


def looks_like_key(text: str) -> bool:
    t = (text or "").strip()
    return t.startswith("sk-ant-") and len(t) > 30 and " " not in t


def check_key(api_key: str = "") -> bool:
    """Thử đăng nhập (liệt kê mô hình — miễn phí, không tốn credit). Lỗi -> AiError."""
    anthropic, client = _client(api_key.strip(), timeout=20.0)
    _call(anthropic, lambda: client.models.list(limit=1))
    return True


def ask(rgb, edit: dict | None, prompt: str, *, api_key: str = "", model: str = DEFAULT_MODEL,
        effort: str = "medium", history=(), info: str = "") -> dict:
    """Gọi Claude (chặn — chạy trong luồng nền). Trả về parse_reply(...) + "raw" (json gốc) + "model"."""
    if not prompt.strip():
        raise AiError("Hãy nhập yêu cầu.")
    anthropic, client = _client(api_key.strip())
    kw = dict(model=model or DEFAULT_MODEL, max_tokens=16000, system=SYSTEM,
              messages=build_messages(encode_image(rgb), edit, prompt, history, info),
              thinking={"type": "adaptive"},
              output_config={"effort": effort or "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
    if kw["model"] in SERVER_FALLBACK:
        resp = _call(anthropic, lambda: client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kw),
                     kw["model"])
    else:
        resp = _call(anthropic, lambda: client.messages.create(**kw), kw["model"])
    if resp.stop_reason == "refusal":
        raise AiError("Claude từ chối yêu cầu này. Hãy diễn đạt lại.")
    if resp.stop_reason == "max_tokens":
        raise AiError("Câu trả lời bị cắt giữa chừng. Thử yêu cầu ngắn gọn hơn.")
    text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
    res = parse_reply(text)
    res["raw"] = text
    res["model"] = getattr(resp, "model", kw["model"])
    return res
