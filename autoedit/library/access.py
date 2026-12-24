"""Quyền dùng app: ai cũng tải và cài được, nhưng phải đăng nhập bằng mã thành viên đã được cấp. Không đụng tới giao diện.

Danh sách thành viên và máy nằm trong một Google Sheet của người quản lý (tools/quan_ly/may_chu.gs). App gửi mã thành viên, mã máy, tên máy,
số phiên bản; được phép thì nhận về một giấy phép ký bằng khoá riêng của máy chủ. App chỉ giữ nửa công khai của khoá nên tự kiểm được mà
không tự ký được. Giấy phép dùng được tới ngày ghi trong đó, kể cả không có mạng; có mạng thì app âm thầm xin gia hạn, và biết nếu đã bị khoá.

assets/quyen.json {"url": địa chỉ máy chủ, "n": khoá công khai}. Không có file này: app không hỏi mã (bản chạy từ mã nguồn, bản tự đóng gói).

needed()   bản này có đòi đăng nhập không
Access     trạng thái đăng nhập của máy này: ok(), login(mã), renew(), logout()"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import urllib.request
import uuid

from autoedit import APP_VERSION, LITE, disk, paths
from autoedit.library import download

SERVER = paths.asset("quyen.json")
STORE = os.path.join(paths.APP_ROOT, "dang_nhap.json")
TIMEOUT = 25                       # Google thường trả lời sau 1-3 giây, lần đầu trong ngày có thể lâu hơn
DAY = 86400
HASH_INFO = bytes.fromhex("3031300d060960864801650304020105000420")          # đầu khối băm SHA-256 trong chữ ký RSA PKCS#1 v1.5
OFFLINE = "Không nối được máy chủ cấp quyền. Kiểm tra mạng rồi thử lại."
CLOSED = "Máy chủ cấp quyền đang từ chối mọi máy. Báo người quản lý mở quyền truy cập web app cho \"Bất kỳ ai\"."


class Refused(Exception):
    """Máy chủ trả lời là không được phép. kind: sai | khoa | het | nhieu | cho."""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


def server():
    """-> (địa chỉ, khoá công khai) hoặc None nếu bản này không đòi đăng nhập."""
    try:
        d = paths.read_json(SERVER)
    except FileNotFoundError:
        return None
    return d["url"], int(d["n"], 16)


def needed():
    return os.path.isfile(SERVER)


# ---------------------------------------------------------------- mã máy
def _windows_id():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        return winreg.QueryValueEx(k, "MachineGuid")[0]


def _usb_id(folder):
    """Số hiệu của ổ rời chứa bản Lite. None nếu app không nằm trên ổ rời."""
    root = os.path.splitdrive(os.path.abspath(folder))[0] + "\\"
    kernel, serial = ctypes.windll.kernel32, ctypes.c_uint32()
    if kernel.GetDriveTypeW(ctypes.c_wchar_p(root)) != 2:                       # 2 = DRIVE_REMOVABLE
        return None
    if not kernel.GetVolumeInformationW(ctypes.c_wchar_p(root), None, 0, ctypes.byref(serial), None, None, None, 0):
        return None
    return f"usb-{serial.value:08x}"


def _mac_id():
    """Số hiệu phần cứng của máy Mac. None nếu không đọc được."""
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', out)
    return m and m[1]


def _raw_id():
    if sys.platform == "win32":
        return LITE and _usb_id(paths.APP_ROOT) or _windows_id()
    if sys.platform == "darwin":
        return _mac_id() or f"mac-{uuid.getnode():012x}"
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return f.read().strip()
    return platform.node()


def device():
    """-> (mã máy, tên máy). Mã máy là chuỗi băm, không suy ngược ra số hiệu thật. Bản Lite trên USB: USB là "máy", cắm đâu cũng dùng được."""
    raw = _raw_id()
    name = platform.node() or "Máy không tên"
    return "m" + hashlib.sha256(f"ces-studio|{raw}".encode()).hexdigest()[:32], ("USB Lite" if raw.startswith("usb-") else name)


# ---------------------------------------------------------------- giấy phép
def signed(text, sig, n):
    """Chữ ký RSA-SHA256 đúng là của máy chủ. Dựng lại cả khối rồi so, không dò từng phần."""
    try:
        s = int(sig, 16)
    except (TypeError, ValueError):
        return False
    size = (n.bit_length() + 7) // 8
    tail = HASH_INFO + hashlib.sha256(text.encode("utf-8")).digest()
    return 0 < s < n and pow(s, 65537, n).to_bytes(size, "big") == b"\0\1" + b"\xff" * (size - 3 - len(tail)) + b"\0" + tail


def ask(url, data):
    """Gửi một câu hỏi tới máy chủ. -> dict trả lời; ConnectionError nếu không nối được hoặc máy chủ trả lời lạ."""
    try:
        download.check(url)
        req = urllib.request.Request(url, json.dumps(data).encode("utf-8"), {"Content-Type": "application/json", "User-Agent": "CES-Studio"})
        with download.opener().open(req, timeout=TIMEOUT) as r:                 # Google trả lời bằng một lần chuyển hướng
            d = json.loads(r.read(1 << 16).decode("utf-8"))
        if not isinstance(d, dict) or d.get("why") == "ban":
            raise ValueError("máy chủ bận")
        return d
    except (OSError, ValueError) as e:
        raise ConnectionError(CLOSED if getattr(e, "code", 0) in (401, 403) else OFFLINE) from e


class Access:
    """Đăng nhập của máy này. Mọi hàm trừ login, renew, logout đều chạy tức thì, không đụng mạng."""

    def __init__(self, store=None):
        self.store = store or STORE
        self.url, self.n = server()
        self.dev, self.dev_name = device()
        self.paper, self.sig, self.seen = "", "", 0.0
        try:
            d = paths.read_json(self.store)
            self.paper, self.sig, self.seen = str(d["paper"]), str(d["sig"]), float(d["seen"])
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @property
    def info(self):
        """Nội dung giấy phép {code, name, at, until}, {} nếu chưa có hoặc không phải của máy này."""
        if not self.paper or not signed(self.paper, self.sig, self.n):
            return {}
        d = json.loads(self.paper)
        return d if d["dev"] == self.dev else {}

    def ok(self, now=None):
        """Đang được phép dùng. Vặn lùi đồng hồ để kéo dài thì phải hỏi lại máy chủ."""
        now, d = now or time.time(), self.info
        return bool(d) and max(d["at"], self.seen) - DAY <= now <= d["until"]

    def days_left(self, now=None):
        return max(0, int((self.info.get("until", 0) - (now or time.time())) // DAY))

    def login(self, code):
        """Hỏi máy chủ. Được phép: cất giấy phép. Không: ném Refused; không nối được: ConnectionError."""
        r = ask(self.url, {"do": "vao", "code": code, "dev": self.dev, "name": self.dev_name, "app": APP_VERSION + (" Lite" if LITE else "")})
        if not r.get("ok"):
            raise Refused(str(r.get("why")), str(r.get("msg") or "Chưa có quyền dùng CES Studio."))
        self.paper, self.sig = str(r.get("t")), str(r.get("s"))
        if not self.info:
            self.forget()
            raise ConnectionError("Máy chủ trả lời không đúng chữ ký. App và máy chủ cấp quyền không cùng một bộ.")
        self.seen = 0.0
        self.save()

    def renew(self):
        """Gia hạn bằng mã đang dùng. Bị từ chối thì bỏ giấy phép rồi ném Refused: phiên đang mở vẫn làm tiếp, lần mở sau phải đăng nhập lại."""
        try:
            self.login(self.info.get("code", ""))
        except Refused:
            self.forget()
            raise

    def logout(self):
        """Trả lại chỗ cho máy khác. Cần mạng, vì bảng của người quản lý phải bớt đi một máy."""
        ask(self.url, {"do": "ra", "code": self.info.get("code", ""), "dev": self.dev})
        self.forget()

    def save(self):
        """Cất giấy phép và lần cuối thấy đồng hồ. Ổ khoá ghi thì thôi, lần sau hỏi lại."""
        self.seen = max(self.seen, time.time())
        tmp = self.store + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"paper": self.paper, "sig": self.sig, "seen": self.seen}, f, ensure_ascii=False)
            disk.replace(tmp, self.store)
        except OSError:
            pass

    def forget(self):
        self.paper = self.sig = ""
        if os.path.exists(self.store):
            disk.remove(self.store)
