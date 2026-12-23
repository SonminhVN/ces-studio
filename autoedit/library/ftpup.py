"""Upload FTP/FTPS chạy nền: hàng đợi, tự kết nối lại, thử lại, upload file tạm rồi đổi tên."""
from __future__ import annotations

import ftplib
import os
import posixpath
import queue
import threading
import time


TIMEOUT = [30]          # giây chờ máy chủ (Cài đặt > Mạng)


def connect(cfg, encoding="utf-8"):
    cls = ftplib.FTP_TLS if cfg.get("tls") else ftplib.FTP
    ftp = cls(timeout=TIMEOUT[0])
    ftp.encoding = encoding
    ftp.connect(cfg["host"], int(cfg.get("port", 21) or 21))
    ftp.login(cfg.get("user") or "anonymous", cfg.get("password") or "")
    if cfg.get("tls"):
        ftp.prot_p()
    ftp.set_pasv(bool(cfg.get("passive", True)))
    return ftp


def ensure_dir(ftp, remote_dir):
    if not remote_dir or remote_dir == "/":
        return
    parts = [p for p in remote_dir.replace("\\", "/").split("/") if p]
    path = "/" if remote_dir.startswith("/") else ""
    for p in parts:
        path = posixpath.join(path, p) if path else p
        try:
            ftp.cwd(path)
        except ftplib.error_perm:
            try:
                ftp.mkd(path)
            except ftplib.error_perm:
                pass


def test_connection(cfg):
    ftp = connect(cfg)
    try:
        ensure_dir(ftp, cfg.get("remote_dir", "/"))
        ftp.cwd(cfg.get("remote_dir", "/") or "/")
        return ftp.pwd()
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()


class Uploader(threading.Thread):
    """on_status(key, status, message): status = uploading / done / error."""

    def __init__(self, get_cfg, on_status, retries=2):
        super().__init__(daemon=True)
        self.get_cfg = get_cfg
        self.on_status = on_status
        self.retries = retries
        self.q: queue.Queue = queue.Queue()
        self.ftp = None
        self._stop = threading.Event()

    def put(self, key, local_path, subdir=""):
        self.q.put((key, local_path, subdir))

    def pending(self):
        return self.q.qsize()

    def clear(self):
        """Huỷ các file đang chờ (file đang upload dở vẫn chạy nốt). -> danh sách key đã huỷ."""
        keys = []
        while True:
            try:
                job = self.q.get_nowait()
            except queue.Empty:
                break
            if job is None:               # lệnh dừng: trả lại hàng chờ
                self.q.put(None)
                break
            keys.append(job[0])
        return keys

    def stop(self):
        self._stop.set()
        self.q.put(None)

    def _close(self):
        if self.ftp:
            try:
                self.ftp.quit()
            except Exception:
                try:
                    self.ftp.close()
                except Exception:
                    pass
        self.ftp = None

    def _upload(self, local_path, subdir):
        cfg = self.get_cfg()
        if not cfg.get("host"):
            raise RuntimeError("Chưa cài đặt máy chủ FTP")
        if self.ftp is None:
            self.ftp = connect(cfg)
        else:
            try:
                self.ftp.voidcmd("NOOP")
            except Exception:
                self._close()
                self.ftp = connect(cfg)
        rdir = posixpath.join(cfg.get("remote_dir", "/") or "/", subdir) if subdir else (cfg.get("remote_dir", "/") or "/")
        ensure_dir(self.ftp, rdir)
        self.ftp.cwd(rdir)
        name = os.path.basename(local_path)
        tmp = name + ".part"
        with open(local_path, "rb") as f:
            self.ftp.storbinary(f"STOR {tmp}", f, blocksize=64 * 1024)
        try:
            self.ftp.delete(name)
        except ftplib.error_perm:
            pass
        self.ftp.rename(tmp, name)

    def run(self):
        while not self._stop.is_set():
            try:
                job = self.q.get(timeout=20)
            except queue.Empty:
                self._close()          # rảnh lâu -> đóng kết nối
                continue
            if job is None:
                break
            key, path, subdir = job
            self.on_status(key, "uploading", "")
            if not os.path.exists(path):
                self.on_status(key, "error", "Không tìm thấy file: " + path)
                continue
            err = None
            for attempt in range(1 + self.retries):
                try:
                    self._upload(path, subdir)
                    err = None
                    break
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {e}"
                    self._close()
                    if attempt < self.retries:
                        time.sleep(1.5 * (attempt + 1))
            self.on_status(key, "error" if err else "done", err or "")
        self._close()
