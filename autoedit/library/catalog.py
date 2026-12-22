"""Danh mục ảnh của một phiên làm việc: tag, sao, nhãn màu, crop, trạng thái.

Lưu ở <thư mục ảnh>/.autoedit/:
  catalog.json   trạng thái (sao, cờ, chỉnh màu, crop...) — nhỏ, ghi thường xuyên (vài ms)
  analysis.json  kết quả phân tích ảnh (độ nét, mặt, chữ ký dò ảnh trùng...) — lớn, chỉ ghi khi có ảnh vừa
                 được phân tích lại (tối đa mỗi ANALYSIS_EVERY giây), ở luồng nền.
Catalog bản cũ (phân tích nằm trong catalog.json) vẫn đọc được."""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from PIL import Image

from autoedit.paths import read_json

EXTS = (".jpg", ".jpeg")
CAT_DIR = ".autoedit"
ANALYSIS_EVERY = 20.0      # s: khoảng cách tối thiểu giữa 2 lần ghi analysis.json khi đang phân tích hàng loạt
_COMPACT = (",", ":")

COLORS = {0: None, 1: "#e53935", 2: "#fdd835", 3: "#43a047", 4: "#1e88e5", 5: "#8e24aa"}
COLOR_NAMES = {0: "Không", 1: "Đỏ", 2: "Vàng", 3: "Xanh lá", 4: "Xanh dương", 5: "Tím"}


@dataclass
class Item:
    path: str
    name: str
    size: int = 0
    mtime: float = 0.0
    capture: float = 0.0          # thời điểm chụp (epoch, có phần lẻ giây)
    camera: str = ""
    width: int = 0
    height: int = 0
    rating: int = 0
    tag: bool = False
    color: int = 0
    reject: bool = False          # loại thủ công
    crop: list | None = None      # crop thủ công (x, y, w, h chuẩn hoá)
    auto_crop: list | None = None
    analysis: dict | None = None
    score: float | None = None
    cull_ok: bool | None = None
    cull_reason: str = ""
    auto_reject: bool = False     # Full Auto loại (mờ, trùng loạt...)
    status: str = "new"           # new / analyzing / ready / exporting / exported / error
    export_path: str = ""
    ftp: str = ""                 # "" / queued / uploading / done / error
    message: str = ""
    seq: int = 0                  # thứ tự ingest
    edit: dict = field(default_factory=dict)   # thiết lập chỉnh màu thủ công (develop)
    extra: dict = field(default_factory=dict)

    @property
    def rejected(self):
        return self.reject or self.auto_reject


_PARSE = threading.Lock()


def _head(path):
    f = open(path, "rb", buffering=65536)      # noqa: SIM115  (nơi gọi đóng)
    f.peek(1)                                  # nạp sẵn 64 KB đầu file (chứa EXIF) khi chưa giữ khoá
    return f


def read_meta(path):
    """Đọc nhanh EXIF (không giải mã ảnh). Đọc đĩa chạy song song được; phần phân tích lần lượt từng file để nhiều
    luồng đọc không giành lượt chạy Python (GIL) của giao diện."""
    meta = {"capture": 0.0, "camera": "", "width": 0, "height": 0}
    try:
        with _head(path) as f, _PARSE, Image.open(f) as im:
            w, h = im.size
            ex = im.getexif()
            orient = ex.get(0x0112, 1)
            if orient in (5, 6, 7, 8):
                w, h = h, w
            meta["width"], meta["height"] = w, h
            make = str(ex.get(0x010F, "") or "").strip()
            model = str(ex.get(0x0110, "") or "").strip()
            meta["camera"] = model if model.startswith(make) else f"{make} {model}".strip()
            sub = ex.get_ifd(0x8769)
            dt = sub.get(36867) or ex.get(306)
            if dt:
                t = datetime.strptime(str(dt).strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
                ss = str(sub.get(37521, "") or "").strip()
                if ss.isdigit():
                    t += float("0." + ss)
                meta["capture"] = t
    except Exception:
        pass
    if not meta["capture"]:
        try:
            meta["capture"] = os.path.getmtime(path)
        except OSError:
            pass
    return meta


def read_meta_st(path):
    """read_meta + cỡ file, giờ sửa ("_st") trong một lần gọi, để đọc ở luồng nền. None nếu file không còn."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return {**read_meta(path), "_st": (st.st_size, st.st_mtime)}


class Catalog:
    def __init__(self, folder: str):
        self.folder = folder
        self.items: list[Item] = []
        self.by_path: dict[str, Item] = {}
        self.dirty = False
        self._seq = 0
        self.file = os.path.join(folder, CAT_DIR, "catalog.json") if folder else ""
        self.afile = os.path.join(folder, CAT_DIR, "analysis.json") if folder else ""
        self._saved_aids: dict[str, int] = {}     # đường dẫn -> id(analysis) đã ghi (phân tích chỉ bị thay, không sửa)
        self._a_time = 0.0
        self._lock = threading.Lock()
        self._writer = None
        self.error = None                         # lỗi của lần ghi nền gần nhất
        self.ignored: set[str] = set()            # ảnh đã "bỏ khỏi danh sách" (file vẫn còn): không nạp lại khi quét
        self.load()

    def load(self):
        if not self.file or not os.path.exists(self.file):
            return
        try:
            data = read_json(self.file)
        except Exception:
            return
        self.ignored = set(data.get("ignored", []))
        amap = {}
        if os.path.exists(self.afile):
            try:
                amap = read_json(self.afile).get("items", {})
            except Exception:  # noqa: BLE001  (file phân tích hỏng: phân tích lại khi cần)
                amap = {}
        known = set(Item.__dataclass_fields__)
        have = set(self.scan())                    # liệt kê một lần thay cho hỏi từng file (ổ mạng chậm)
        for d in data.get("items", []):
            if d.get("analysis") is None and d.get("path") in amap:
                d["analysis"] = amap[d["path"]]
            d = {k: v for k, v in d.items() if k in known}
            it = Item(**d)
            if it.path in have or os.path.exists(it.path):
                if it.status in ("analyzing", "exporting"):
                    it.status = "new" if not it.analysis else "ready"
                if it.ftp in ("queued", "uploading"):
                    it.ftp = ""
                self.items.append(it)
                self.by_path[it.path] = it
                self._seq = max(self._seq, it.seq)

    def save(self, background=False):
        """Ghi catalog. background=True (tự lưu định kỳ): chụp lại trạng thái ở luồng gọi, tuần tự hoá + ghi file ở
        luồng nền (ổ mạng chậm cũng không làm khựng giao diện); phân tích chỉ ghi khi đổi, tối đa mỗi ANALYSIS_EVERY giây."""
        if not self.file:
            return
        self.error = None if not background else self.error
        if background and self._writer is not None and self._writer.is_alive():
            return                                 # lần ghi trước chưa xong: vẫn dirty, lần sau ghi
        self.flush()
        rows, alist = [], []
        for i in self.items:
            d = {**i.__dict__, "extra": dict(i.extra)}
            alist.append((i.path, d.pop("analysis")))
            rows.append(d)
        changed = len(self._saved_aids) != len(alist) or any(self._saved_aids.get(p) != id(a) for p, a in alist)
        now = time.monotonic()
        late = background and changed and now - self._a_time < ANALYSIS_EVERY
        self.dirty = late                          # còn phần phân tích chưa ghi: nhắc lần tự lưu sau
        if changed and not late:
            self._a_time = now
            self._saved_aids = {p: id(a) for p, a in alist}
        else:
            alist = None
        ignored = sorted(self.ignored)
        if background:
            self._writer = threading.Thread(target=self._write_bg, args=(rows, ignored, alist), daemon=True)
            self._writer.start()
        else:
            self._write_all(rows, ignored, alist)

    def _write_bg(self, *a):
        try:
            self._write_all(*a)
            self.error = None
        except OSError as e:
            self.error, self.dirty, self._saved_aids = e, True, {}

    def _write_all(self, rows, ignored, alist):
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        # từng ảnh một (mỗi json.dumps ngắn) để luồng giao diện vẫn được chạy xen kẽ (GIL)
        parts = [json.dumps(d, ensure_ascii=False, separators=_COMPACT) for d in rows]
        head = json.dumps({"saved": time.time(), "version": 2, "ignored": ignored}, ensure_ascii=False, separators=_COMPACT)
        _write(self.file, head[:-1] + ',"items":[' + ",".join(parts) + "]}")
        if alist is not None:
            self._write_analysis(alist)

    def _write_analysis(self, alist):
        # từng ảnh một (mỗi json.dumps ngắn) để luồng giao diện vẫn được chạy xen kẽ (GIL)
        parts = [json.dumps(p, ensure_ascii=False) + ":" + json.dumps(a, ensure_ascii=False, separators=_COMPACT)
                 for p, a in alist]
        with self._lock:
            _write(self.afile, '{"version":2,"items":{' + ",".join(parts) + "}}")

    def flush(self):
        """Chờ luồng ghi nền (gọi trước khi đóng thư mục / thoát app)."""
        if self._writer is not None:
            self._writer.join()

    def scan(self, exclude_dirs=(), recursive=True, changed=None):
        """Liệt kê file JPG trong thư mục, trả về các đường dẫn chưa có trong catalog.
        recursive=False: bỏ qua thư mục con. changed (list): nhận thêm ảnh ĐÃ có trong catalog nhưng file vừa bị
        chép đè (dung lượng / giờ sửa khác) — vd máy ảnh reset số đếm, FTP ghi đè cùng tên."""
        ex = [os.path.abspath(d) for d in exclude_dirs if d]
        new = []
        stack = [self.folder]
        while stack:
            d = stack.pop()
            try:
                entries = list(os.scandir(d))
            except OSError:
                continue
            for e in entries:
                n = e.name
                if n.startswith("."):
                    continue
                try:
                    if e.is_dir():
                        if recursive and not any(os.path.abspath(e.path).startswith(x) for x in ex):
                            stack.append(e.path)
                        continue
                except OSError:
                    continue
                if not n.lower().endswith(EXTS):
                    continue
                p = e.path
                it = self.by_path.get(p)
                if it is None:
                    if p not in self.ignored:
                        new.append(p)
                elif changed is not None:
                    try:
                        st = e.stat()
                    except OSError:
                        continue
                    if st.st_size != it.size or abs(st.st_mtime - it.mtime) > 1.0:
                        changed.append(p)
        return new

    def refresh(self, it, meta=None):
        """File của ảnh vừa bị chép đè: cập nhật thông tin, xoá phân tích cũ (sẽ phân tích lại)."""
        meta = dict(meta or read_meta_st(it.path))
        size, mtime = meta.pop("_st")
        for k, v in meta.items():
            setattr(it, k, v)
        it.size, it.mtime = size, mtime
        it.analysis = None
        it.extra.pop("iptc", None)          # caption đọc lại từ file mới
        it.status = "new"
        self.dirty = True

    def remove(self, items, ignore=False):
        """Bỏ ảnh khỏi catalog. ignore=True: file vẫn còn trên ổ, ghi nhớ để lần quét sau không nạp lại."""
        gone = {it.path for it in items}
        self.items = [it for it in self.items if it.path not in gone]
        for p in gone:
            self.by_path.pop(p, None)
            self._saved_aids.pop(p, None)
        if ignore:
            self.ignored |= gone
        self.dirty = True

    def add(self, path, meta=None):
        meta = dict(meta or read_meta(path))
        size, mtime = meta.pop("_st", None) or (lambda st: (st.st_size, st.st_mtime))(os.stat(path))
        self._seq += 1
        it = Item(path=path, name=os.path.relpath(path, self.folder), size=size, mtime=mtime,
                  seq=self._seq, **meta)
        self.items.append(it)
        self.by_path[path] = it
        self.dirty = True
        return it


def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
