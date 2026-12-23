"""Ingest: chép ảnh từ thẻ nhớ / thư mục vào máy như Photo Mechanic. Không đụng tới giao diện.

Mỗi tấm (Shot) gồm mọi file cùng tên trong một thư mục (RAW, JPG, XMP): luôn đi cùng nhau và giữ chung một tên mới.
Thẻ nhớ chỉ được đọc, không bao giờ bị ghi hay xoá."""
from __future__ import annotations

import os
import re
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from autoedit import paths
from autoedit.engine import raw
from autoedit.library import copier, iptc, naming
from autoedit.library.catalog import EXTS, read_metas

COPIES = 3                                    # số tấm chép cùng lúc
LEDGER = os.path.join(paths.APP_ROOT, "presets", "da_nhap.txt")
LEDGER_MAX = 200_000                          # số dòng nhớ lại; cũ hơn thì quên
DATE_FORMATS = ("%Y%m%d", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d")
KIND = [("all", "Chép cả RAW và JPG"), ("raw", "Chỉ chép RAW"), ("jpg", "Chỉ chép JPG")]
LOCK = [("all", "Chép cả ảnh khoá và không khoá"), ("locked", "Chỉ ảnh đã khoá trong máy (Protect)"), ("unlocked", "Chỉ ảnh không khoá")]
STRUCT = [("flat", "Bỏ qua, gộp mọi ảnh vào một chỗ"), ("keep", "Giữ nguyên thư mục con như trên thẻ")]
INTO = [("direct", "Thẳng vào thư mục đích"), ("dated", "Vào thư mục theo ngày chụp"), ("named", "Vào thư mục tự đặt tên"),
        ("dated_named", "Vào thư mục ngày + tên")]
VARS = [("{ten}", "Tên file trong máy ảnh"), ("{so}", "Số thứ tự"), ("{ngay}", "Ngày chụp, 20261223"), ("{nam}", "Năm"), ("{thang}", "Tháng"),
        ("{ngaythang}", "Ngày trong tháng"), ("{gio}", "Giờ phút giây, 153012"), ("{may}", "Tên máy ảnh"), ("{thumuc}", "Thư mục trên thẻ, 100MSDCF")]


@dataclass
class Shot:
    folder: str
    stem: str
    sub: str = ""                              # thư mục con tính từ nguồn
    files: list = field(default_factory=list)  # [(đường dẫn, dung lượng, giờ sửa)]
    locked: bool = False
    time: float = 0.0
    camera: str = ""

    @property
    def lead(self):
        """File đại diện: JPG đọc thông tin nhanh hơn RAW."""
        return min((f[0] for f in self.files if not f[0].lower().endswith(".xmp")), key=raw.is_raw)

    @property
    def size(self):
        return sum(f[1] for f in self.files)


# ------------------------------------------------------------------ sổ ảnh đã nhập
def _mark(path, size, mtime):
    return f"{os.path.basename(path).lower()}|{size}|{int(mtime)}"


class Ledger:
    """Nhớ ảnh nào đã nhập (tên, dung lượng, giờ chụp), để lần sau cắm lại thẻ chỉ chép ảnh mới."""

    def __init__(self, path=None):
        self.path, self.lock = path or LEDGER, threading.Lock()
        try:
            with open(self.path, encoding="utf-8") as f:
                rows = f.read().split("\n")
        except OSError:
            rows = []
        self.seen = {r for r in rows if r}
        if len(rows) > LEDGER_MAX * 1.2:
            keep = [r for r in rows if r][-LEDGER_MAX:]
            with open(self.path, "w", encoding="utf-8") as f:
                f.write("\n".join(keep) + "\n")

    def has(self, f):
        return _mark(*f) in self.seen

    def add(self, files):
        new = [m for m in (_mark(*f) for f in files) if m not in self.seen]
        if not new:
            return
        with self.lock:
            self.seen.update(new)
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("\n".join(new) + "\n")


# ------------------------------------------------------------------ tìm ảnh ở nguồn
def _locked(st):
    return not st.st_mode & stat.S_IWRITE      # máy ảnh khoá ảnh (Protect) = file chỉ đọc


def scan(sources, kind="all", lock="all", stop=lambda: False):
    """-> [Shot] sắp theo thư mục rồi tên. sources: thư mục hoặc file."""
    shots = {}

    def add(path, st, root):
        name = os.path.basename(path)
        low = name.lower()
        if name.startswith(".") or not low.endswith(EXTS + (".xmp",)):
            return
        if not low.endswith(".xmp") and ((kind == "raw" and not raw.is_raw(low)) or (kind == "jpg" and raw.is_raw(low))):
            return
        folder, stem = os.path.dirname(path), os.path.splitext(name)[0]
        key = os.path.normcase(folder), stem.lower()
        s = shots.get(key)
        if s is None:
            sub = os.path.relpath(folder, root)
            s = shots[key] = Shot(folder, stem, "" if sub == "." else sub)
        s.files.append((path, st.st_size, st.st_mtime))
        s.locked = s.locked or _locked(st)

    for src in sources:
        if os.path.isfile(src):
            add(src, os.stat(src), os.path.dirname(src))
            continue
        base = os.path.join(src, "DCIM")
        stack = [base if os.path.isdir(base) else src]
        root = stack[0]
        while stack and not stop():
            try:
                with os.scandir(stack.pop()) as entries:
                    for e in entries:
                        if e.is_dir():
                            if not e.name.startswith(".") and e.name != "_XUAT":
                                stack.append(e.path)
                        else:
                            add(e.path, e.stat(), root)
            except OSError:
                continue
    out = [s for s in shots.values() if any(not f[0].lower().endswith(".xmp") for f in s.files)]
    if lock != "all":
        out = [s for s in out if s.locked == (lock == "locked")]
    return sorted(out, key=lambda s: (s.folder.lower(), s.stem.lower()))


def only_new(shots, ledger):
    return [s for s in shots if not all(ledger.has(f) for f in s.files)]


def read_times(shots):
    """Đọc giờ chụp và tên máy của các tấm (nhiều file cùng lúc)."""
    todo = [s for s in shots if not s.time]
    for s, m in zip(todo, read_metas([s.lead for s in todo])):
        s.time = (m or {}).get("capture") or min(f[2] for f in s.files)
        s.camera = (m or {}).get("camera") or ""


# ------------------------------------------------------------------ nơi chép tới, tên mới
def clean(name):
    """Tên file / thư mục hợp lệ; "" nếu người dùng để trống."""
    return naming.tidy(name, "") if name.strip(' .\\/:*?"<>|') else ""


def fill(text, shot, n, width=1):
    """Thay biến {ten}, {so}, {ngay}... bằng thông tin của tấm."""
    t = time.localtime(shot.time) if shot.time else time.localtime()
    vals = {"ten": shot.stem, "so": str(n).zfill(width), "ngay": time.strftime("%Y%m%d", t), "nam": time.strftime("%Y", t),
            "thang": time.strftime("%m", t), "ngaythang": time.strftime("%d", t), "gio": time.strftime("%H%M%S", t),
            "may": shot.camera or "may", "thumuc": os.path.basename(shot.folder)}
    return re.sub(r"\{(\w+)\}", lambda m: vals.get(m[1], m[0]), text)


def subfolder(shot, o, n=1):
    """Thư mục con trong thư mục đích mà tấm này sẽ nằm."""
    t = time.localtime(shot.time) if shot.time else time.localtime()
    fmt = o.get("date_fmt") if o.get("date_fmt") in DATE_FORMATS else DATE_FORMATS[0]
    date, name = time.strftime(fmt, t), clean(fill(o.get("folder_name") or "", shot, n))
    into = o.get("into", "dated")
    first = {"dated": date, "named": name, "dated_named": f"{date} {name}".strip()}.get(into, "")
    return os.path.join(*[p for p in (first, shot.sub if o.get("structure") == "keep" else "") if p] or [""])


def new_stem(shot, o, i, total):
    """Tên mới (không đuôi) của tấm thứ i (từ 0)."""
    if not o.get("rename_on") or not (o.get("rename") or "").strip():
        return shot.stem
    first = int(o.get("start", 1))
    return clean(fill(o["rename"], shot, first + i, max(4 if first + total > 999 else 3, len(str(first + total - 1))))) or shot.stem


class _Names:
    """Chọn tên không đụng file có sẵn, cho cả nhóm file của một tấm cùng lúc."""

    def __init__(self):
        self.lock, self.used = threading.Lock(), set()

    def pick(self, folder, stem, files):
        """-> (tên, đã có đủ file y hệt ở đích?)"""
        with self.lock:
            k = 0
            while True:
                name = f"{stem}_{k}" if k else stem
                outs = [os.path.join(folder, name + os.path.splitext(f[0])[1]) for f in files]
                keys = {os.path.normcase(os.path.abspath(p)) for p in outs}
                if not keys & self.used:
                    have = [os.path.getsize(p) == f[1] if os.path.exists(p) else None for p, f in zip(outs, files)]
                    if all(h is True for h in have):
                        return name, True
                    if False not in have:                  # chưa có gì, hoặc lần trước chép dở: chép tiếp phần thiếu
                        self.used |= keys
                        return name, False
                k += 1


# ------------------------------------------------------------------ chép
class Job:
    """Một lượt Ingest chạy nền. progress(xong, tổng tấm, byte xong, tổng byte, tên) gọi từ luồng chép."""

    def __init__(self, shots, options, progress=lambda *a: None, ledger=None, guard=None):
        self.shots, self.o, self.progress, self.ledger, self.guard = shots, options, progress, ledger, guard
        self.stopped = False
        self.done = self.skipped = self.bytes = 0
        self.errors, self.out, self.locked = [], [], []
        self._names, self._names2, self._lock = _Names(), _Names(), threading.Lock()

    def stop(self):
        self.stopped = True

    def run(self):
        """Chép tất cả. -> self (done, skipped, errors, out: file ảnh ở đích, locked: những file vốn bị khoá)."""
        read_times(self.shots)
        shots = sorted(self.shots, key=lambda s: (s.time, s.stem.lower()))      # số thứ tự theo giờ chụp
        total, size, n = len(shots), sum(s.size for s in shots), 0
        with ThreadPoolExecutor(COPIES, thread_name_prefix="ingest") as ex:
            for f in [ex.submit(self._one, s, i, total) for i, s in enumerate(shots)]:
                name = f.result()
                n += 1
                self.progress(n, total, self.bytes, size, name)
        return self

    def _one(self, shot, i, total):
        if self.stopped:
            return shot.stem
        try:
            sub, stem = subfolder(shot, self.o, int(self.o.get("start", 1)) + i), new_stem(shot, self.o, i, total)
            made = self._put(shot, os.path.join(self.o["dest"], sub), stem, self._names, None)
        except OSError as e:
            with self._lock:
                self.errors.append(f"{shot.stem}: {e}")
            return shot.stem
        with self._lock:
            self.bytes += shot.size
            if made is None:
                self.skipped += 1
            else:
                self.done += 1
                self.out += made
                if shot.locked:
                    self.locked += made
        if self.ledger is not None:
            self.ledger.add(shot.files)
        if self.o.get("dest2"):
            try:                                          # bản sao: chép từ ổ đích, không bắt thẻ nhớ đọc thêm lần nữa
                self._put(shot, os.path.join(self.o["dest2"], sub), stem, self._names2, made)
            except OSError as e:
                with self._lock:
                    self.errors.append(f"bản sao {shot.stem}: {e}")
        return shot.stem

    def _put(self, shot, folder, stem, names, ready):
        """Chép cả nhóm file của tấm. ready: các file vừa chép ở đích chính (đọc nhanh hơn thẻ). -> file ở đích, None nếu đã có."""
        name, have = names.pick(folder, stem, shot.files)
        if have:
            return None
        fields = self.o.get("iptc") or {}
        out = []
        for k, (p, size, _t) in enumerate(shot.files):
            ext = os.path.splitext(p)[1]
            dst = os.path.join(folder, name + ext)
            if os.path.exists(dst) and os.path.getsize(dst) == size:       # lần trước chép dở: file này đã đủ
                out.append(dst)
                continue
            data, src = None, ready[k] if ready and k < len(ready) else p
            if fields and not ready and ext.lower() in (".jpg", ".jpeg"):
                with open(p, "rb") as f:
                    data = f.read()
                try:
                    data = iptc.embed(data, self._fields(fields, shot))
                except ValueError:                                         # JPG lạ: giữ nguyên file gốc
                    data = None
            _new, dst = copier.copy(src, folder, name + ext, "both", self.guard if ready else None, data)
            if data is None and os.path.getsize(dst) != os.path.getsize(src):
                raise OSError(f"{os.path.basename(p)} chép thiếu dữ liệu")
            if _locked(os.stat(dst)):
                os.chmod(dst, stat.S_IWRITE | stat.S_IREAD)                # bản trong máy không khoá, để còn ghi caption
            out.append(dst)
        for f in out if fields and not ready else ():
            if raw.is_raw(f):                                              # caption của RAW nằm trong .xmp bên cạnh
                iptc.write_file(f, self._fields(fields, shot))
                if iptc.sidecar(f) not in out:
                    out.append(iptc.sidecar(f))
        for p in ready[len(shot.files):] if ready else ():                 # .xmp vừa tạo cho RAW: bản sao cũng có
            copier.copy(p, folder, name + os.path.splitext(p)[1], "both", self.guard)
        return out

    @staticmethod
    def _fields(fields, shot):
        return {k: v for k, v in ((k, iptc.expand(v, shot.stem, shot.time, shot.camera).strip()) for k, v in fields.items()) if v}


def summary(job):
    """Câu kết quả của một lượt Ingest."""
    text = f"Đã chép {job.done} ảnh"
    if job.skipped:
        text += f", bỏ qua {job.skipped} ảnh đã có"
    if job.errors:
        text += f", {len(job.errors)} lỗi (gần nhất: {job.errors[-1]})"
    return text + (" (đã dừng giữa chừng)" if job.stopped else "")
