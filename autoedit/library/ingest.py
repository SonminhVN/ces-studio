"""Ingest: chép ảnh từ thẻ nhớ / thư mục / máy chủ FTP vào máy như Photo Mechanic. Không đụng tới giao diện.

Mỗi tấm (Shot) gồm mọi file cùng tên trong một thư mục (RAW, JPG, XMP): luôn đi cùng nhau và giữ chung một tên mới.
Thẻ nhớ và máy chủ chỉ được đọc, không bao giờ bị ghi hay xoá."""
from __future__ import annotations

import os
import posixpath
import re
import stat
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace

from autoedit import disk, paths
from autoedit.engine import raw
from autoedit.library import copier, ftp_in, iptc, naming
from autoedit.library.catalog import EXTS, read_metas

COPIES = 3                                    # số tấm chép cùng lúc
TMP = ".dang_tai"                             # trong nơi lưu: chỗ để tạm file tải từ máy chủ, trước khi biết ngày chụp để đặt tên
LEDGER = os.path.join(paths.APP_ROOT, "presets", "da_nhap.txt")
LEDGER_MAX = 200_000                          # số dòng nhớ lại; cũ hơn thì quên
DATE_FORMATS = ("%Y%m%d", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d")
KIND = [("all", "Chép cả RAW và JPG"), ("raw", "Chỉ chép RAW"), ("jpg", "Chỉ chép JPG")]
LOCK = [("all", "Chép cả ảnh khoá và không khoá"), ("locked", "Chỉ ảnh đã khoá trong máy (Protect)"), ("unlocked", "Chỉ ảnh không khoá")]
STRUCT = [("flat", "Bỏ qua, gộp mọi ảnh vào một chỗ"), ("keep", "Giữ nguyên thư mục con như ở nguồn")]
INTO = [("direct", "Thẳng vào thư mục đích"), ("dated", "Vào thư mục theo ngày chụp"), ("named", "Vào thư mục tự đặt tên"),
        ("dated_named", "Vào thư mục ngày + tên")]
VARS = [("{ten}", "Tên file trong máy ảnh"), ("{so}", "Số thứ tự"), ("{ngay}", "Ngày chụp, 20261223"), ("{nam}", "Năm"), ("{thang}", "Tháng"),
        ("{ngaythang}", "Ngày trong tháng"), ("{gio}", "Giờ phút giây, 153012"), ("{may}", "Tên máy ảnh"), ("{thumuc}", "Thư mục chứa ảnh ở nguồn, 100MSDCF")]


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


def _wanted(name, kind):
    low = name.lower()
    if name.startswith(".") or not low.endswith(EXTS + (".xmp",)):
        return False
    return kind == "all" or low.endswith(".xmp") or raw.is_raw(low) == (kind == "raw")


def _tidy(shots):
    """Bỏ các nhóm chỉ có .xmp, xếp theo thư mục rồi tên."""
    return sorted((s for s in shots.values() if any(not f[0].lower().endswith(".xmp") for f in s.files)),
                  key=lambda s: (s.folder.lower(), s.stem.lower()))


def scan(sources, kind="all", lock="all", stop=lambda: False):
    """-> [Shot] sắp theo thư mục rồi tên. sources: thư mục hoặc file."""
    shots = {}

    def add(path, st, root):
        name = os.path.basename(path)
        if not _wanted(name, kind):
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
    return [s for s in _tidy(shots) if lock == "all" or s.locked == (lock == "locked")]


def scan_ftp(server, path, kind="all", deep=True, stop=lambda: False, tell=lambda n: None):
    """-> [Shot] trong thư mục path của máy chủ. Đường dẫn trong Shot.files là trên máy chủ, giờ là giờ máy chủ ghi (0 nếu không có)."""
    r, shots = ftp_in.Remote(server).open(), {}
    try:
        for sub, e in r.walk(path, deep, stop, tell):
            if "_XUAT" in sub.split("/") or not _wanted(e.name, kind):
                continue
            stem = os.path.splitext(ftp_in.local_name(e.name))[0]
            s = shots.get((sub, stem.lower()))
            if s is None:
                s = shots[sub, stem.lower()] = Shot(posixpath.join(path, ftp_in.readable(sub)), stem,
                                                    os.path.join("", *(ftp_in.local_name(p) for p in sub.split("/") if p)))
            t = ftp_in.mtime_of(e.stamp) or 0
            s.files.append((posixpath.join(path, sub, e.name), e.size, t))
            s.time = min(s.time or t, t)
    finally:
        r.close()
    return _tidy(shots)


def only_new(shots, ledger, have=lambda f: False):
    return [s for s in shots if not all(ledger.has(f) or have(f) for f in s.files)]


def received(server, seen):
    """-> hàm have cho only_new: file trên máy chủ đã về máy qua "Nhận ảnh từ máy chủ FTP" (seen là sổ của phần đó)."""
    def have(f):
        path, size, t = f
        return bool(seen.get(ftp_in.book_key(server, path, size, time.strftime("%Y%m%d%H%M%S", time.gmtime(t)) if t else "")))
    return have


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
    """Một lượt Ingest chạy nền. progress(xong, tổng tấm, byte xong, tổng byte, tên) gọi từ luồng chép.
    begin(thư mục) gọi một lần khi đã biết ảnh sẽ nằm ở đâu.
    server: máy chủ FTP (dict kết nối) khi shots lấy từ scan_ftp; mỗi tấm được tải về chỗ tạm, đọc ngày chụp rồi mới đặt tên."""

    def __init__(self, shots, options, progress=lambda *a: None, ledger=None, guard=None, server=None, begin=lambda d: None, conns=COPIES):
        self.shots, self.o, self.progress, self.ledger, self.guard, self.begin = shots, options, progress, ledger, guard, begin
        self.pool = ftp_in.Pool(server, conns) if server else None
        self.stopped = False
        self.done = self.skipped = self.bytes = self.count = 0
        self.total, self.size, self.told, self.tops = len(shots), sum(s.size for s in shots), 0.0, set()
        self.errors, self.out, self.locked = [], [], []
        self._names, self._names2, self._lock = _Names(), _Names(), threading.Lock()

    def stop(self):
        self.stopped = True
        if self.pool:
            self.pool.stop()

    def run(self):
        """Chép tất cả. -> self (done, skipped, errors, out: file ảnh ở đích, locked: những file vốn bị khoá)."""
        if self.pool:
            shots = self.shots                                                  # số thứ tự theo tên file trên máy chủ
            todo = sorted(range(self.total), key=lambda i: (i and i != self.total - 1, i))      # tấm đầu, tấm cuối trước: biết cả loạt có cùng ngày không
        else:
            read_times(self.shots)
            shots, todo = sorted(self.shots, key=lambda s: (s.time, s.stem.lower())), range(self.total)      # số thứ tự theo giờ chụp
            self.tops = {subfolder(s, self.o).split(os.sep)[0] for s in shots}
            self._begin()
        with ThreadPoolExecutor(self.pool.size if self.pool else COPIES, thread_name_prefix="ingest") as ex:
            for f in as_completed([ex.submit(self._one, shots[i], i, self.total) for i in todo]):
                self.count += 1
                if self.pool and self.tops and self.count >= min(2, self.total):
                    self._begin()
                self._tell(f.result())
        if self.pool:
            self.pool.close()
            try:
                os.rmdir(os.path.join(self.o["dest"], TMP))
            except OSError:
                pass
        return self

    def _begin(self):
        """Mọi ảnh vào cùng một thư mục con: báo đúng thư mục đó, không thì báo nơi lưu."""
        begin, self.begin = self.begin, lambda d: None
        with self._lock:
            tops = list(self.tops)
        begin(os.path.join(self.o["dest"], tops[0]) if len(tops) == 1 and tops[0] else self.o["dest"])

    def _tell(self, name=""):
        self.told = time.monotonic()
        self.progress(self.count, self.total, self.bytes, self.size, name)

    def _one(self, shot, i, total):
        if self.stopped:
            return shot.stem
        if not self.pool:
            return self._copy(shot, shot, i, total)
        got, tmp = [0], []

        def step(n):
            with self._lock:
                got[0] += n
                self.bytes += n
            if time.monotonic() - self.told > .3:
                self._tell(shot.stem)
        try:
            return self._copy(self._fetch(shot, step, tmp), shot, i, total)
        except ftp_in.Stopped:
            return shot.stem
        except OSError as e:
            with self._lock:
                self.errors.append(f"{shot.stem}: {e}")
                if self.pool.lost >= 3 or isinstance(e, ftp_in.DiskFull):       # hết chỗ, hoặc mấy tấm liền hỏng vì mạng: thôi, không thử hết cả loạt
                    self.stop()
            return shot.stem
        finally:
            with self._lock:
                self.bytes += shot.size - got[0]                                # tải lại từ đầu hoặc tải tiếp phần dở: tính đúng một lần
            for p in tmp:
                if os.path.exists(p):
                    os.remove(p)

    def _fetch(self, shot, step, tmp):
        """Tải cả nhóm file của một tấm về chỗ tạm. -> Shot trong máy, đã đọc ngày chụp. tmp: nhận tên các file tạm để dọn."""
        folder, files = os.path.join(self.o["dest"], TMP), []
        os.makedirs(folder, exist_ok=True)
        for p, size, t in shot.files:
            out = os.path.join(folder, f"{zlib.crc32(f'{p}|{size}|{t}'.encode()):08x}" + os.path.splitext(p)[1])
            tmp += [out, out + ".part"]
            self.pool.fetch(p, out + ".part", size, step)
            if t:
                os.utime(out + ".part", (t, t))
            disk.replace(out + ".part", out)
            files.append((out, size, t or time.time()))
        here = replace(shot, files=files, time=0.0)
        read_times([here])
        return here

    def _copy(self, shot, origin, i, total):
        """Đặt tấm này vào nơi lưu và bản sao. origin: tấm ở nguồn, để ghi sổ đã nhập."""
        try:
            sub, stem = subfolder(shot, self.o, int(self.o.get("start", 1)) + i), new_stem(shot, self.o, i, total)
            made = self._put(shot, os.path.join(self.o["dest"], sub), stem, self._names, None)
        except OSError as e:
            with self._lock:
                self.errors.append(f"{shot.stem}: {e}")
            return shot.stem
        with self._lock:
            self.tops.add(sub.split(os.sep)[0])
            if not self.pool:
                self.bytes += shot.size
            if made is None:
                self.skipped += 1
            else:
                self.done += 1
                self.out += made
                if shot.locked:
                    self.locked += made
        if self.ledger is not None:
            self.ledger.add(origin.files)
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
            move = bool(self.pool) and not ready
            _new, dst = copier.copy(src, folder, name + ext, "both", self.guard if ready else None, data, move)
            if data is None and os.path.getsize(dst) != (size if move else os.path.getsize(src)):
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
