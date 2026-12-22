"""Chép ảnh gốc sang thư mục khác: không đè file có sẵn, không để lại file dở dang.

Dùng chung cho Ingest (bản sao thứ hai), Live Ingest (tự chép ảnh mới) và "Chép ảnh sang thư mục"."""
from __future__ import annotations

import os
import shutil
import threading

_LOCK = threading.Lock()              # hai luồng cùng chép vào một thư mục: không chọn trùng tên


def inside(path, folder):
    """path có phải là folder hoặc nằm trong folder không (không phân biệt hoa thường trên Windows)."""
    a, b = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def copy(src, folder, name=None, existing="both", before=None, data=None):
    """-> (đã chép?, đường dẫn đích). Khi đích đã có file cùng tên:
    existing="both": cùng dung lượng thì bỏ qua, khác thì giữ cả hai (thêm _1, _2...) · "always": luôn chép thêm bản mới
    · "skip": bỏ qua · "overwrite": thay file cũ.
    data: nội dung cần ghi nếu khác file gốc (vd đã thêm caption).
    before(đích): gọi ngay trước khi file xuất hiện ở thư mục đích."""
    with _LOCK:
        os.makedirs(folder, exist_ok=True)
        base, ext = os.path.splitext(os.path.join(folder, name or os.path.basename(src)))
        out, k = base + ext, 0
        while os.path.exists(out) and existing != "overwrite":
            if existing == "skip" or (existing == "both" and (os.path.getsize(src) if data is None else len(data)) == os.path.getsize(out)):
                return False, out
            k += 1
            out = f"{base}_{k}{ext}"
        if os.path.exists(out) and os.path.samefile(src, out):
            return False, out
        tmp = out + ".part"
        try:
            if data is None:
                shutil.copy2(src, tmp)
            else:
                with open(tmp, "wb") as f:
                    f.write(data)
                shutil.copystat(src, tmp)
            if before is not None:
                before(out)
            os.replace(tmp, out)
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        return True, out
