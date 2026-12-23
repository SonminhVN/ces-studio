"""Máy chủ FTP nhỏ trong app: máy ảnh cùng mạng gửi ảnh thẳng vào một thư mục. Không đụng tới giao diện.

Chỉ có chiều vào: máy ảnh tạo được thư mục con, gửi được ảnh, xem được danh sách. Không tải về, không sửa, không xoá, không ghi đè.
Ảnh đang nhận nằm ở TMP, nhận đủ mới chuyển vào chỗ thật, nên app không bao giờ thấy ảnh dở.

Box        luồng nền chạy máy chủ (pyftpdlib)
_Files     thư mục nhận ảnh nhìn từ phía máy ảnh
_Session   một kết nối của máy ảnh"""
from __future__ import annotations

import contextlib
import errno
import ipaddress
import itertools
import logging
import os
import re
import secrets
import shutil
import socket
import threading

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.filesystems import AbstractedFS, FilesystemError
from pyftpdlib.handlers import DTPHandler, FTPHandler
from pyftpdlib.handlers.ftp.dispatchers import ActiveDTP
from pyftpdlib.ioloop import IOLoop
from pyftpdlib.servers import FTPServer

from autoedit import disk
from autoedit.engine.core import whole_jpg
from autoedit.library import ftp_in
from autoedit.library.catalog import CAT_DIR, JPG

PORT = 21 if os.name == "nt" else 2121          # 21 là cổng ghi sẵn trong máy ảnh; ngoài Windows cổng dưới 1024 cần quyền quản trị
SPARE = 300_000_000                             # chừa lại trên ổ đích
TMP = os.path.join(CAT_DIR, "nhan_ftp")
# Lệnh máy ảnh dùng để gửi ảnh. Lệnh khác (tải về, xoá, đổi tên, ghi nối) bị trả lời "không hiểu".
CMDS = {"ABOR", "ALLO", "CDUP", "CWD", "EPRT", "EPSV", "FEAT", "HELP", "LIST", "MDTM", "MKD", "MLSD", "MLST", "MODE", "NLST", "NOOP", "OPTS",
        "PASS", "PASV", "PORT", "PWD", "QUIT", "REIN", "SIZE", "STAT", "STOR", "STRU", "SYST", "TYPE", "USER", "XCUP", "XCWD", "XMKD", "XPWD"}

logging.getLogger("pyftpdlib").addHandler(logging.NullHandler())       # bản .exe không có cửa sổ chữ để in ra
logging.getLogger("pyftpdlib").propagate = False


def new_password():
    """8 chữ số: gõ được trên mọi máy ảnh, kể cả máy chỉ có nút xoay."""
    return "".join(secrets.choice("0123456789") for _ in range(8))


def nearby(remote, here):
    """Máy gọi tới có nằm trong mạng nội bộ không. Trường học, cơ quan cấp địa chỉ công cộng cho máy trong nhà: tính cùng dải mạng."""
    a, b = ipaddress.ip_address(remote), ipaddress.ip_address(here)
    return not a.is_global or a.version == 4 == b.version and int(a) >> 8 == int(b) >> 8


def friendly(e, port):
    """Lỗi khi mở cổng -> câu người dùng hiểu được."""
    code = getattr(e, "winerror", None) or e.errno
    if code in (errno.EADDRINUSE, 10048):
        return f"cổng {port} đang được phần mềm khác dùng, hãy đổi số cổng (ví dụ 2121)"
    if code in (errno.EACCES, 10013):
        return f"máy không cho mở cổng {port}, hãy đổi số cổng (ví dụ 2121)"
    return str(e)


def _part(name):
    """Tên thư mục, tên file máy ảnh đưa -> tên an toàn trên Windows; tên bắt đầu bằng dấu chấm dành riêng cho app."""
    s = ftp_in.local_name(name)
    return "_" + s.lstrip(".") if s.startswith(".") else s


def _same(a, b):
    """Hai file giống hệt nhau."""
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as f, open(b, "rb") as g:
        while True:
            x, y = f.read(1 << 20), g.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


class _Files(AbstractedFS):
    def ftp2fs(self, ftppath):
        return os.path.join(self.root, *(_part(x) for x in self.ftpnorm(ftppath).split("/") if x))

    def chdir(self, path):
        """Bản gốc đổi luôn thư mục hiện hành của cả tiến trình, app thì không được đổi."""
        if not os.path.isdir(path):
            raise FilesystemError("No such directory")
        self.cwd = self.fs2ftp(path)

    def listdir(self, path):
        return [n for n in os.listdir(path) if not n.startswith(".")]

    def mkdir(self, path):
        os.makedirs(path)

    def open(self, filename, mode):
        s = self.cmd_channel
        if mode != "wb":
            raise FilesystemError("Resume is not supported")
        if not filename.lower().endswith(ftp_in.NEED):
            s.box.tell("refuse", os.path.basename(filename))
            raise FilesystemError("Only photos are accepted")
        try:
            return s.box.begin(filename)
        except OSError as e:
            s.box.tell("error", ftp_in.friendly(e))
            raise


class _Active(ActiveDTP):
    """Kiểu nối Active (máy ảnh mở cổng, app gọi tới)."""
    given = False

    def handle_connect(self):
        super().handle_connect()
        self.given = not self._closed

    def close(self):
        """Nối được rồi thì ổ cắm thuộc về _Transfer. Thư viện vẫn đóng nó thêm lần nữa ở đây; lúc đó số hiệu đã cấp cho máy ảnh khác,
        và máy đó bị treo."""
        if self.given:
            self._closed = True
        else:
            super().close()


class _Transfer(DTPHandler):
    """Đường gửi một tấm ảnh."""
    timeout = 60                                 # máy ảnh ra khỏi vùng Wi-Fi giữa chừng: bỏ tấm đang gửi, máy ảnh sẽ gửi lại
    ac_in_buffer_size = 1 << 18
    lost = False

    def enable_receiving(self, _type, cmd):
        super().enable_receiving("i", cmd)       # máy ảnh quên báo kiểu nhị phân thì ảnh vẫn không bị đổi byte nào

    def recv(self, size):
        """Mất kết nối khác với gửi xong. Bản gốc coi hai việc là một, ảnh dở thành ảnh đủ."""
        try:
            data = self.socket.recv(size)
        except BlockingIOError:
            return super().recv(size)
        except OSError:
            data, self.lost = b"", True
        if not data:
            self.handle_close()
        return data

    def handle_close(self):
        """Máy ảnh đóng đường gửi. Chỉ báo "đã nhận" khi ảnh nguyên vẹn và đã nằm đúng chỗ, để máy ảnh biết mà gửi lại.
        Bản gốc báo trước rồi mới giao file."""
        if self._closed or not self.receive:
            super().handle_close()
            return
        self.file_obj.close()
        part, box = self.file_obj.name, self.cmd_channel.box
        if self.lost or os.path.getsize(part) and box.cut(part):
            self._refuse("426 Photo is incomplete, please send again.")
        elif not box.finish(part):
            self._refuse("451 Photo could not be saved, please send again.")
        else:
            super().handle_close()

    def _refuse(self, answer):
        self._resp = (answer, logging.getLogger("pyftpdlib").info)
        self.close()


class _Session(FTPHandler):
    abstracted_fs = _Files
    dtp_handler = _Transfer
    active_dtp = _Active
    proto_cmds = {k: v for k, v in FTPHandler.proto_cmds.items() if k in CMDS}
    banner = "CES Studio"
    timeout = 3600                               # giữa hai lần bấm máy có thể nghỉ lâu
    use_sendfile = False
    box = None

    def on_connect(self):
        if not nearby(self.remote_ip, self.socket.getsockname()[0]):
            self.box.tell("error", f"đã chặn một máy ngoài mạng nội bộ ({self.remote_ip})")
            self.close()

    def on_login(self, username):
        self.box.join_cam(self)

    def on_login_failed(self, username, password):
        self.box.tell("denied", self.remote_ip)

    def on_disconnect(self):
        self.box.leave_cam(self)

    def on_incomplete_file_received(self, file):
        self.box.drop(file)


class Box(threading.Thread):
    """cfg: dest, port, user, password. Tạo xong là cổng đã mở (lỗi thì ném OSError), start() mới bắt đầu nhận.

    on_event(kind, data) gọi từ luồng nền: "cams" số máy ảnh đang nối, "file" đường dẫn ảnh vừa nhận đủ, "refuse" tên file không phải
    ảnh, "denied" địa chỉ máy gõ sai tài khoản, "error" câu báo lỗi."""

    def __init__(self, cfg, on_event=None):
        super().__init__(name="ftp-server", daemon=True)
        self.dest, self.port = os.path.abspath(cfg["dest"]), int(cfg["port"])
        self.on_event = on_event or (lambda kind, data: None)
        self.quit = threading.Event()
        self.n, self.bytes, self.last = 0, 0, ""        # số ảnh đã nhận, dung lượng, tên ảnh mới nhất
        self.taking, self.cams, self.no = {}, set(), itertools.count(1)
        self.tmp = os.path.join(self.dest, TMP)
        os.makedirs(self.tmp, exist_ok=True)
        self._sweep()
        login = DummyAuthorizer()
        login.add_user(cfg["user"], cfg["password"], self.dest, perm="elmw")
        sock = self._listen()
        self.loop = IOLoop()
        self.server = FTPServer(sock, type("Session", (_Session,), {"authorizer": login, "box": self}), ioloop=self.loop)
        self.server.max_cons = 64

    def _listen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name == "nt":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", self.port))
        except OSError:
            s.close()
            raise
        self.port = s.getsockname()[1]
        return s

    def _sweep(self):
        """Dọn ảnh nhận dở của lần trước (mất điện, tắt ngang)."""
        for n in os.listdir(self.tmp):
            if n.endswith(".part"):
                with contextlib.suppress(OSError):
                    disk.remove(os.path.join(self.tmp, n))

    def run(self):
        while not self.quit.is_set():
            try:
                self.loop.loop(.2, False)
            except Exception as e:               # một kết nối hỏng không được làm tắt máy chủ
                self.tell("error", str(e) or type(e).__name__)
                self.quit.wait(.5)
        self.server.close_all()
        for p in list(self.taking):
            self.drop(p)

    def stop(self, wait=3):
        self.quit.set()
        if self.is_alive():
            self.join(wait)
        elif self.ident is None:                 # chưa chạy lần nào: đóng cổng ở đây
            self.server.close_all()

    def tell(self, kind, data):
        self.on_event(kind, data)

    # -------------------------------------------------------------- máy ảnh vào, ra
    def join_cam(self, s):
        self.cams.add(s)
        self.tell("cams", len({c.remote_ip for c in self.cams}))

    def leave_cam(self, s):
        if s in self.cams:
            self.cams.discard(s)
            self.tell("cams", len({c.remote_ip for c in self.cams}))

    # -------------------------------------------------------------- một tấm ảnh
    def begin(self, target):
        """Máy ảnh bắt đầu gửi: mở file tạm."""
        if shutil.disk_usage(self.dest).free < SPARE:
            raise OSError(errno.ENOSPC, "ổ lưu ảnh sắp đầy")
        os.makedirs(self.tmp, exist_ok=True)
        f = open(os.path.join(self.tmp, f"{next(self.no)}.part"), "wb")
        self.taking[f.name] = target
        return f

    def finish(self, part):
        """Đã nhận đủ: chuyển vào chỗ thật, -> False nếu không được. Trùng tên mà khác ảnh thì thêm số, đúng ảnh đã có (máy ảnh gửi
        lại) thì thôi."""
        target = self.taking.pop(part)
        try:
            size = os.path.getsize(part)
            path = self._free(part, target) if size else None      # file rỗng: máy ảnh thử kết nối
            if path is None:
                disk.remove(part)
                return True
            os.makedirs(os.path.dirname(path), exist_ok=True)
            disk.rename(part, path)
        except OSError as e:
            kept = os.path.join(self.tmp, f"{next(self.no)}_{os.path.basename(target)}")       # tên khác .part: _sweep không dọn
            with contextlib.suppress(OSError):
                disk.rename(part, kept)
            self.tell("error", f"không lưu được {os.path.basename(target)}: {ftp_in.friendly(e)}. Ảnh để tạm ở {kept}")
            return False
        self.n, self.bytes, self.last = self.n + 1, self.bytes + size, os.path.basename(path)
        self.tell("file", path)
        return True

    def cut(self, part):
        """JPG thiếu phần cuối."""
        if not self.taking[part].lower().endswith(JPG):
            return False
        with open(part, "rb") as f:
            return not whole_jpg(f.read())

    @staticmethod
    def _free(part, target):
        stem, ext = os.path.splitext(target)
        for i in itertools.count(2):
            if not os.path.exists(target):
                return target
            if _same(part, target):
                return None
            target = f"{stem}-{i}{ext}"

    def drop(self, part):
        """Máy ảnh ngắt giữa chừng: bỏ phần đã nhận, lần gửi lại nhận từ đầu."""
        target = self.taking.pop(part, None)
        with contextlib.suppress(OSError):
            disk.remove(part)
        if target:
            self.tell("error", f"{os.path.basename(target)} đang gửi thì mất kết nối, chờ máy ảnh gửi lại")


def rank(name, ip):
    """Xếp thứ tự các mạng của máy: Wi-Fi và mạng dây trước, mạng ảo của phần mềm sau, địa chỉ tự đặt khi không có mạng sau cùng."""
    if ip.startswith("169.254."):
        return 3
    return 2 if re.search(r"virtual|vmware|vbox|vethernet|hyper-v|docker|wsl|tailscale|zerotier|vpn|tun|tap", name, re.I) else 0


__all__ = ["Box", "PORT", "friendly", "nearby", "new_password", "rank"]
