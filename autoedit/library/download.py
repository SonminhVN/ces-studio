"""Tải một file từ mạng về đĩa (chạy ở luồng nền): chỉ HTTPS, có trần dung lượng, huỷ được giữa chừng."""
from __future__ import annotations

import os
import urllib.error
import urllib.request

from autoedit import disk

LIMIT = 200 << 20
SCHEMES = ("https",)
AGENT = "Mozilla/5.0 (compatible; preset-downloader)"


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check(newurl)                      # không để trang chuyển hướng sang http hoặc file cục bộ
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check(url):
    if url.split(":", 1)[0].lower() not in SCHEMES:
        raise ValueError("đường tải không an toàn (không phải https)")


def why(e):
    """Lỗi mạng -> câu ngắn cho người dùng."""
    if isinstance(e, urllib.error.HTTPError):
        return {404: "file không còn ở địa chỉ này", 403: "trang từ chối tải tự động"}.get(e.code, f"trang báo lỗi {e.code}")
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "không kết nối được, kiểm tra mạng"
    return str(e)


def opener():
    return urllib.request.build_opener(_SafeRedirect)


def fetch(url, dest, progress=None, stop=lambda: False, timeout=30, limit=LIMIT):
    """Tải url vào file dest -> True, hoặc False nếu bị huỷ. progress(đã tải, tổng hoặc 0)."""
    check(url)
    op = opener()
    part, ok = dest + ".part", False
    try:
        with op.open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=timeout) as r, open(part, "wb") as f:
            total, n = int(r.headers.get("Content-Length") or 0), 0
            if total > limit:
                raise ValueError("file quá lớn")
            while chunk := r.read(1 << 16):
                if stop():
                    return False
                n += len(chunk)
                if n > limit:
                    raise ValueError("file quá lớn")
                f.write(chunk)
                if progress:
                    progress(n, total)
            if total and n < total:
                raise ConnectionError("đứt giữa chừng")
        disk.replace(part, dest)
        ok = True
        return True
    finally:
        if not ok and os.path.exists(part):
            os.remove(part)


__all__ = ["fetch", "why", "check", "opener"]
