"""Nhận ảnh từ máy chủ FTP / FTPS vào máy. Không đụng tới giao diện, không bao giờ xoá hay sửa gì trên máy chủ.

Remote   một kết nối: liệt kê thư mục (MLSD, máy chủ cũ thì LIST), tải một file
Puller   luồng nền: cứ vài giây xem thư mục trên máy chủ, tải ảnh mới về bằng nhiều kết nối cùng lúc"""
from __future__ import annotations

import calendar
import ftplib
import os
import posixpath
import queue
import re
import threading
import time
import zlib
from dataclasses import dataclass

from autoedit.library import cards, ftpup, naming
from autoedit.library.catalog import EXTS

NEED = EXTS + (".xmp",)
SPARE = 300_000_000                             # chừa lại trên ổ đích
RESERVED = {"con", "prn", "aux", "nul", *(f"{a}{i}" for a in ("com", "lpt") for i in range(1, 10))}
UNIX = re.compile(r"^([dl\-])\S{9,}\s+\S+\s+\S+\s+\S+\s+(\d+)\s+(\w{3}\s+\d{1,2}\s+[\d:]{4,5})\s(.+)$")
UNIX3 = re.compile(r"^([dl\-])\S{9,}\s+\S+\s+\S+\s+(\d+)\s+(\w{3}\s+\d{1,2}\s+[\d:]{4,5})\s(.+)$")      # máy chủ không in nhóm
DOS = re.compile(r"^(\d\d-\d\d-\d{2,4}\s+\d\d:\d\d(?:[AP]M)?)\s+(<DIR>|\d+)\s+(.+)$", re.I)


@dataclass
class Entry:
    name: str
    is_dir: bool
    size: int = 0
    stamp: str = ""                              # giờ sửa YYYYMMDDHHMMSS (UTC), "" nếu máy chủ không cho biết


def local_name(name):
    """Tên file trên máy chủ -> tên an toàn trên Windows (không thể thoát ra ngoài thư mục đích)."""
    s = naming.legal(name) or "anh"
    return "_" + s if s.split(".")[0].lower() in RESERVED else s


def parse_list(line):
    """Một dòng trả lời của lệnh LIST -> Entry, None nếu không hiểu."""
    m = UNIX.match(line) or UNIX3.match(line)
    if m:
        kind, size, _when, name = m.groups()
        if kind == "l":
            name = name.split(" -> ")[0]
        return None if name in (".", "..") else Entry(name, kind != "-", int(size))
    m = DOS.match(line)
    if m:
        _when, size, name = m.groups()
        return None if name in (".", "..") else Entry(name, size.upper() == "<DIR>", 0 if size.upper() == "<DIR>" else int(size))
    return None


class Remote:
    def __init__(self, cfg):
        self.cfg, self.ftp, self.mlsd = cfg, None, True

    def open(self):
        if not self.cfg.get("host"):
            raise OSError("Chưa nhập địa chỉ máy chủ")
        self.ftp = ftpup.connect(self.cfg)
        try:
            self.ftp.sendcmd("OPTS UTF8 ON")
        except ftplib.Error:
            pass
        return self

    def close(self):
        ftp, self.ftp = self.ftp, None
        if ftp is not None:
            try:
                ftp.quit()
            except (OSError, EOFError, ftplib.Error):
                ftp.close()

    def alive(self):
        """Còn kết nối thì thôi, máy chủ đã ngắt thì nối lại."""
        if self.ftp is not None:
            try:
                self.ftp.voidcmd("NOOP")
                return
            except (OSError, EOFError, ftplib.Error):
                self.ftp.close()
                self.ftp = None
        self.open()

    def home(self):
        return self.ftp.pwd()

    def listdir(self, path):
        """Thư mục trước, rồi tới file, theo tên."""
        self.ftp.cwd(path or "/")
        out = None
        if self.mlsd:
            try:
                out = [Entry(n, f.get("type", "").lower().endswith("dir"), int(f.get("size") or 0), f.get("modify", "").split(".")[0])
                       for n, f in self.ftp.mlsd() if f.get("type", "").lower() not in ("cdir", "pdir") and n not in (".", "..")]
            except ftplib.error_perm:                      # máy chủ cũ không có MLSD
                self.mlsd = False
        if out is None:
            rows = []
            self.ftp.retrlines("LIST", rows.append)
            out = [e for e in map(parse_list, rows) if e]
        return sorted(out, key=lambda e: (not e.is_dir, e.name.lower()))

    def walk(self, path, deep=True, stop=lambda: False):
        """[(thư mục con tính từ path, Entry)] mọi ảnh trong thư mục."""
        todo, out = [""], []
        while todo and not stop():
            sub = todo.pop()
            for e in self.listdir(posixpath.join(path, sub) if sub else path):
                if e.is_dir:
                    if deep and not e.name.startswith("."):
                        todo.append(posixpath.join(sub, e.name))
                elif e.size and not e.name.startswith(".") and e.name.lower().endswith(NEED):
                    out.append((sub, e))
        return out

    def fetch(self, remote, part, size, step=lambda n: None, stop=lambda: False):
        """Tải remote vào file part. Đứt giữa chừng, gọi lại thì tải tiếp phần còn thiếu."""
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if not 0 < have < size:
            have = 0

        def run(rest):
            with open(part, "ab" if rest else "wb") as f:
                def take(b):
                    if stop():
                        raise Stopped
                    f.write(b)
                    step(len(b))
                self.ftp.retrbinary(f"RETR {remote}", take, blocksize=256 * 1024, rest=rest or None)
        try:
            run(have)
        except ftplib.error_perm:
            if not have:
                raise
            run(0)                                          # máy chủ không cho tải tiếp: tải lại từ đầu
        got = os.path.getsize(part)
        if got != size:
            os.remove(part)
            raise OSError(f"tải được {got} / {size} byte")


class Stopped(Exception):
    pass


def mtime_of(stamp):
    try:
        return calendar.timegm(time.strptime(stamp[:14], "%Y%m%d%H%M%S"))
    except ValueError:
        return None


class Puller(threading.Thread):
    """on_event(loại, dữ liệu) gọi từ luồng nền:
        state (chữ)          trạng thái để hiện: đang kết nối, chờ ảnh mới, mất kết nối...
        count (xong, tổng)   số ảnh của lượt đang tải (tổng tăng dần khi có ảnh mới)
        file (đường dẫn)     một ảnh vừa về đủ
        error (chữ)          một ảnh tải không được, hoặc phải dừng hẳn"""

    def __init__(self, cfg, on_event, seen=None):
        """cfg: server (dict kết nối), remote (thư mục), dest, deep, only_new, every, conns. seen: sổ đã tải {khoá: tên ở máy}."""
        super().__init__(daemon=True, name="ftp-in")
        self.cfg, self.on_event = cfg, on_event
        self.seen = {} if seen is None else seen
        self.key0 = f"{cfg['server'].get('host', '')}:{cfg['server'].get('port', 21)}"
        self.q, self.lock = queue.Queue(), threading.Lock()
        self.busy, self.last = set(), {}
        self.done = self.total = self.bytes = self.failed = 0
        self.tries = {}
        self._quit = threading.Event()
        self.fatal = ""

    # ------------------------------------------------------------ điều khiển
    def stop(self):
        self._quit.set()

    def stopped(self):
        return self._quit.is_set()

    def _key(self, path, e):
        return f"{self.key0}{path}|{e.size}|{e.stamp}"

    # ------------------------------------------------------------ vòng chính: xem có ảnh mới không
    def run(self):
        c, root = self.cfg, self.cfg.get("remote") or "/"
        workers = [threading.Thread(target=self._work, daemon=True, name=f"ftp-get-{i}") for i in range(max(1, min(5, int(c.get("conns", 3)))))]
        for w in workers:
            w.start()
        r, wait, first, told = Remote(c["server"]), 2.0, True, ""
        while not self.stopped():
            try:
                if r.ftp is None:
                    self.on_event("state", "Đang kết nối...")
                r.alive()
                files = r.walk(root, c.get("deep", True), self.stopped)
                wait = 2.0
            except (OSError, EOFError, ftplib.Error) as e:
                r.close()
                self.on_event("state", f"Mất kết nối, thử lại sau {wait:.0f} giây ({friendly(e)})")
                told = ""
                self._quit.wait(wait)
                wait = min(30.0, wait * 2)
                continue
            if first and c.get("only_new", True):
                for sub, e in files:                         # ảnh có sẵn từ trước: không tải
                    self.seen.setdefault(self._key(posixpath.join(root, sub, e.name), e), "")
            settling = self._plan(root, files)
            first = False
            text = f"Đang chờ ảnh mới trong {root}" if self.done >= self.total else f"Đang tải ảnh từ {root}"
            if text != told:
                self.on_event("state", text)
                told = text
            self._quit.wait(1.0 if settling else float(c.get("every", 3)))
        r.close()
        for _w in workers:
            self.q.put(None)
        for w in workers:
            w.join(10)
        self.on_event("state", self.fatal or "Đã dừng")

    def _plan(self, root, files):
        """Đưa ảnh mới vào hàng chờ tải. Ảnh máy ảnh đang gửi dở (cỡ còn tăng) thì đợi. -> còn ảnh phải đợi?"""
        now, settling = {}, False
        for sub, e in files:
            path = posixpath.join(root, sub, e.name)
            key = self._key(path, e)
            now[path] = key
            if key in self.seen or key in self.busy:
                continue
            if self.last.get(path) != key:
                settling = True
                continue
            with self.lock:
                self.busy.add(key)
                self.total += 1
            self.q.put((path, sub, e, key))
            self.on_event("count", (self.done, self.total))
        self.last = now
        return settling

    # ------------------------------------------------------------ các luồng tải
    def _work(self):
        r = Remote(self.cfg["server"])
        while True:
            job = self.q.get()
            if job is None or self.stopped():
                break
            path, sub, e, key = job
            err = ""
            for k in range(4):
                if self.stopped():
                    break
                try:
                    r.alive()
                    out = self._get(r, path, sub, e)
                    err = ""
                    break
                except Stopped:
                    break
                except (OSError, EOFError, ftplib.Error) as x:
                    err = friendly(x)
                    r.close()
                    self._quit.wait(1.5 * (k + 1))
            if self.stopped():
                break
            with self.lock:
                self.done += 1
                self.busy.discard(key)
                if err:
                    self.failed += 1
                    self.tries[path] = self.tries.get(path, 0) + 1
                    if self.tries[path] >= 3:                # lỗi mãi (không có quyền đọc...): thôi, không thử vô tận
                        self.seen[key] = ""
                else:
                    self.seen[key] = out
            if err:
                self.on_event("error", f"{e.name}: {err}")
            else:
                self.on_event("file", out)
            self.on_event("count", (self.done, self.total))
        r.close()

    def _get(self, r, path, sub, e):
        folder = os.path.join(self.cfg["dest"], *[local_name(p) for p in sub.split("/") if p])
        os.makedirs(folder, exist_ok=True)
        free = cards.free_space(folder)
        if free is not None and free < e.size + SPARE:
            self.fatal = "Đã dừng: ổ lưu ảnh sắp đầy"
            self.on_event("error", self.fatal)
            self.stop()
            raise Stopped
        out = os.path.join(folder, local_name(e.name))
        part = f"{out}.{zlib.crc32(path.encode()):08x}.part"
        got = [0]

        def step(n):
            got[0] += n
            self.bytes += n
        try:
            r.fetch(path, part, e.size, step, self.stopped)
        except Stopped:
            if os.path.exists(part):
                os.remove(part)
            raise
        t = mtime_of(e.stamp)
        if t:
            os.utime(part, (t, t))
        with self.lock:
            mine = {v for k, v in self.seen.items() if v and k.startswith(f"{self.key0}{path}|")}
            base, ext = os.path.splitext(out)
            k = 0
            while os.path.exists(out) and out not in mine:   # file khác trùng tên có sẵn ở máy: giữ cả hai
                if os.path.getsize(out) == e.size and _same(out, part):
                    os.remove(part)
                    return out
                k += 1
                out = f"{base}_{k}{ext}"
            os.replace(part, out)                            # ảnh cùng tên máy chủ vừa thay bản mới: cập nhật bản đã tải
        return out


def _same(a, b):
    with open(a, "rb") as f, open(b, "rb") as g:
        while True:
            x, y = f.read(1 << 20), g.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def friendly(e):
    """Lỗi mạng / FTP -> câu người dùng hiểu được."""
    s = str(e)
    if isinstance(e, ftplib.error_perm) and s.startswith("530"):
        return "sai tài khoản hoặc mật khẩu"
    if isinstance(e, ftplib.error_perm) and s.startswith("550"):
        return "máy chủ không cho đọc, hoặc thư mục không còn"
    if isinstance(e, TimeoutError) or "timed out" in s:
        return "máy chủ không trả lời"
    if isinstance(e, ConnectionRefusedError):
        return "máy chủ từ chối kết nối, kiểm tra lại địa chỉ và cổng"
    if isinstance(e, OSError) and ("getaddrinfo" in s or "Name or service" in s or "nodename" in s):
        return "không tìm thấy máy chủ, kiểm tra lại địa chỉ và mạng"
    if isinstance(e, EOFError):
        return "máy chủ ngắt kết nối"
    return s or type(e).__name__


# ------------------------------------------------------------------ sổ ảnh đã tải
def load_seen(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for row in f:
                k, _tab, v = row.rstrip("\n").partition("\t")
                if k:
                    out[k] = v
    except OSError:
        pass
    return out


def save_seen(path, seen, limit=100_000):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = list(seen.items())[-limit:]
    with open(path + ".part", "w", encoding="utf-8") as f:
        f.writelines(f"{k}\t{v}\n" for k, v in rows if "\n" not in k)
    os.replace(path + ".part", path)
