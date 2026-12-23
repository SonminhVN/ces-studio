"""Quy tắc đặt tên file chung (Cài đặt > File): ký tự cấm, khoảng trắng, dấu tiếng Việt. Dùng khi xuất, đổi tên, Ingest."""
from __future__ import annotations

import re
import unicodedata

RULE = {"bad": "_", "space": " ", "ascii": False}


def configure(bad="_", space=" ", ascii=False):  # noqa: A002
    RULE.update(bad=bad if bad in ("_", "-") else "_", space=space if space in (" ", "_", "-") else " ", ascii=bool(ascii))


def plain(s):
    """Bỏ dấu: "Chung kết Đà Nẵng" -> "Chung ket Da Nang"."""
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def legal(s, put="_"):
    """Thay ký tự Windows không cho đặt trong tên file, không theo quy tắc riêng (ảnh tải về phải luôn ra cùng một tên)."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', put, s).strip(" .")


def tidy(s, empty="anh"):
    """Tên file hoặc thư mục (không đuôi) theo quy tắc đang đặt. empty: trả về khi không còn chữ nào."""
    s = legal(s, RULE["bad"])
    if RULE["ascii"]:
        s = plain(s)
    return (re.sub(r"\s+", RULE["space"], s) if RULE["space"] != " " else s) or empty
