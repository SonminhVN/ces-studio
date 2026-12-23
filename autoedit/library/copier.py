"""Chép ảnh gốc sang thư mục khác: không đè file có sẵn, không để lại file dở dang.

Dùng chung cho Ingest (bản sao thứ hai), Live Ingest (tự chép ảnh mới) và "Chép ảnh sang thư mục"."""
from __future__ import annotations

import os
import shutil
import threading

from autoedit import disk

_LOCK = threading.Condition()         # nhiều luồng cùng chép vào một thư mục: không chọn trùng tên
_BUSY = set()                         # file đích đang được ghi: ảnh khác cùng tên đợi ghi xong rồi mới so


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def _reserve(out, mine):
    """Giữ chỗ tên out cho luồng này. -> False nếu luồng khác đang ghi đúng tên đó."""
    k = _key(out)
    with _LOCK:
        if k in _BUSY and k not in mine:
            return False
        _BUSY.add(k)
        mine.add(k)
        return True


def _release(out, mine):
    k = _key(out)
    with _LOCK:
        mine.discard(k)
        _BUSY.discard(k)
        _LOCK.notify_all()


def inside(path, folder):
    """path có phải là folder hoặc nằm trong folder không (không phân biệt hoa thường trên Windows)."""
    a, b = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def copy(src, folder, name=None, existing="both", before=None, data=None, move=False):
    """-> (đã chép?, đường dẫn đích). Khi đích đã có file cùng tên:
    existing="both": cùng dung lượng thì bỏ qua, khác thì giữ cả hai (thêm _1, _2...) · "always": luôn chép thêm bản mới
    · "skip": bỏ qua · "overwrite": thay file cũ.
    data: nội dung cần ghi nếu khác file gốc (vd đã thêm caption).
    move: src là file tạm vừa tải về, chuyển thẳng sang tên mới thay vì chép.
    before(đích): gọi ngay trước khi file xuất hiện ở thư mục đích."""
    first = os.path.join(folder, name or os.path.basename(src))
    base, ext = os.path.splitext(first)
    mine = {_key(first)}
    with _LOCK:
        _LOCK.wait_for(lambda: not mine & _BUSY)
        _BUSY.update(mine)
    try:
        os.makedirs(folder, exist_ok=True)
        out, k = first, 0
        while existing != "overwrite":
            # giữ chỗ TRƯỚC, rồi mới xem đã có file chưa. Xem trước thì ảnh cùng tên của luồng khác có thể vừa ghi xong đúng lúc đó,
            # và bị ảnh này đè mất
            held, there = _reserve(out, mine), os.path.exists(out)
            if held and not there:
                break
            if existing == "skip" or (existing == "both" and there
                                      and (os.path.getsize(src) if data is None else len(data)) == os.path.getsize(out)):
                return False, out
            if held and k:
                _release(out, mine)
            k += 1
            out = f"{base}_{k}{ext}"
        if os.path.exists(out) and os.path.samefile(src, out):
            return False, out
        tmp = out + ".part"
        try:
            if data is None and move:
                shutil.move(src, tmp)
            elif data is None:
                shutil.copy2(src, tmp)
            else:
                with open(tmp, "wb") as f:
                    f.write(data)
                shutil.copystat(src, tmp)
            if before is not None:
                before(out)
            (disk.replace if existing == "overwrite" else disk.rename)(tmp, out)      # Windows: rename báo lỗi chứ không đè file lạ vừa xuất hiện
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        return True, out
    finally:
        with _LOCK:
            _BUSY.difference_update(mine)
            _LOCK.notify_all()
