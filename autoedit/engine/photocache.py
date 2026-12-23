"""Kết quả AI tính riêng cho từng ảnh, cất trên đĩa để lần sau khỏi chạy lại (bản Smart Denoise, vùng chủ thể của Masking, dáng người).

Nơi cất, thử lần lượt: thư mục cache chọn trong Cài đặt > Hiệu năng; cạnh ảnh (.autoedit/denoise); thư mục tạm của máy khi ảnh
nằm trên thẻ khoá hay ổ chỉ đọc. Thư mục tên "denoise" vì ban đầu chỉ có bản khử nhiễu, giữ nguyên để bản cũ vẫn dùng được.

Tên file = tên ảnh + mã 8 chữ số của nội dung ảnh, nên ảnh bị sửa thì kết quả cũ tự hết tác dụng."""
from __future__ import annotations

import os
import tempfile
import zlib

from autoedit import disk

DIR = "denoise"
root = ""                      # thư mục cache trong Cài đặt; trống = cạnh ảnh
_tags = {}


def use(cfg):
    """Lấy thư mục cache trong Cài đặt. Tiến trình phụ gọi ở đầu mỗi việc vì người dùng có thể vừa đổi."""
    global root
    root = cfg["app"].get("cache_dir") or ""


def store():
    """Thư mục riêng của app bên trong thư mục cache người dùng chọn; "" nếu cất cạnh ảnh."""
    return os.path.join(root, "CES Studio Cache", DIR) if root else ""


def places(folder):
    """Các nơi cất cho ảnh trong `folder`, theo thứ tự ưu tiên."""
    key = f"{zlib.crc32(os.path.normcase(folder).encode('utf-8', 'surrogatepass')):08x}"
    return [os.path.join(p, key) for p in [store()] if p] + [
        os.path.join(folder, ".autoedit", DIR), os.path.join(tempfile.gettempdir(), "ces_studio_denoise", key)]


def tag(path, version):
    """Mã của nội dung ảnh. Ghi caption vào JPG làm file đổi cỡ, đổi giờ nhưng phần dữ liệu ảnh ở cuối file giữ nguyên, nên
    chỉ lấy phần cuối file: khỏi phải tính lại. version: đổi cách tính thì tăng số này để bỏ các bản đã cất."""
    st = os.stat(path)
    k = path, st.st_size, st.st_mtime_ns, version
    got = _tags.get(k)
    if got is None:
        with open(path, "rb") as f:
            f.seek(max(0, st.st_size - 65536))
            got = f"{zlib.crc32(f.read() + bytes([version])):08x}"
        if len(_tags) > 20000:
            _tags.clear()
        _tags[k] = got
    return got


def find(path, version, *exts):
    """File đã cất của ảnh, đuôi nào có trước thì lấy; None nếu chưa tính hoặc ảnh đã đổi."""
    try:
        name = f"{os.path.basename(path)}.{tag(path, version)}"
    except OSError:
        return None
    for place in places(os.path.dirname(os.path.abspath(path))):
        for ext in exts:
            p = os.path.join(place, name + ext)
            if os.path.isfile(p):
                return p
    return None


def save(path, version, ext, write, others=()):
    """Cất kết quả: write(file tạm) ghi ra đĩa, xong mới đổi tên nên không bao giờ có file dở. Dọn luôn bản cũ của ảnh này
    (cùng đuôi hoặc đuôi trong others). -> đường dẫn; OSError nếu không nơi nào ghi được."""
    base = os.path.basename(path)
    name = f"{base}.{tag(path, version)}{ext}"
    for place in places(os.path.dirname(os.path.abspath(path))):
        out = os.path.join(place, name)
        tmp = f"{out}.{os.getpid()}.part"
        try:
            os.makedirs(place, exist_ok=True)
            write(tmp)
            disk.replace(tmp, out)
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            continue
        old = [len(base) + 9 + len(e) for e in (ext, *others)]
        for n in os.listdir(place):
            if n.startswith(base + ".") and n != name and n.endswith((ext, *others)) and len(n) in old:
                os.remove(os.path.join(place, n))
        return out
    raise OSError("không ghi được kết quả vào thư mục cache (ổ đĩa đầy hoặc chỉ đọc)")
