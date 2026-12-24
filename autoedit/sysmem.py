"""RAM của máy và phần app được dùng, tính bằng MB.

JobPool (library/jobpool.py) dựa vào free() để biết làm được bao nhiêu ảnh cùng lúc; các bộ nhớ đệm dựa vào share() để biết
giữ bao nhiêu ảnh. LIMIT là "Giới hạn RAM" trong Cài đặt: free() và total() khi đó tính theo giới hạn thay vì theo máy."""
from __future__ import annotations

import multiprocessing
import os
import sys
import threading
import time
from concurrent.futures.process import BrokenProcessPool

LIMIT = 0                      # app (cả các tiến trình con) được dùng tối đa; 0 = tự động
SYSTEM = 1800                  # phần Windows và app khác thường chiếm
LOW = 350                      # RAM trống dưới mức này là sắp hết
GROUP = ""                     # thư mục cgroup giới hạn RAM (chỉ dùng khi chạy thử)


def _windows():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (k, ctypes.c_ulonglong) for k in ("total", "free", "page_total", "page_free", "virt_total", "virt_free", "ext")]
    m = Status()
    m.size = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError("GlobalMemoryStatusEx")
    return m.total >> 20, min(m.free, m.page_free) >> 20      # page_free: phần Windows còn cho xin (RAM + file hoán trang)


def _linux():
    info = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            k, v = line.split(":")
            info[k] = int(v.split()[0]) >> 10
    total, free = info["MemTotal"], info["MemAvailable"]
    if GROUP:
        lim, used = (int(open(f"{GROUP}/memory.{k}_in_bytes", encoding="ascii").read()) >> 20 for k in ("limit", "usage"))
        total, free = min(total, lim), min(free, lim - used)
    return total, free


def _mac():
    import ctypes
    n = ctypes.c_uint32
    q = ctypes.c_uint64

    class Pages(ctypes.Structure):                            # vm_statistics64, đơn vị là trang nhớ
        _fields_ = [(k, n) for k in ("free", "active", "inactive", "wire")] + [(f"q{i}", q) for i in range(9)] + [
            ("purgeable", n), ("speculative", n)] + [(f"r{i}", q) for i in range(4)] + [(f"n{i}", n) for i in range(4)] + [("last", q)]
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    lib.mach_host_self.restype = n
    v, size = Pages(), n(ctypes.sizeof(Pages) // 4)
    if lib.host_statistics64(lib.mach_host_self(), 4, ctypes.byref(v), ctypes.byref(size)):        # 4 = HOST_VM_INFO64
        raise OSError("host_statistics64")
    page = os.sysconf("SC_PAGE_SIZE")
    return os.sysconf("SC_PHYS_PAGES") * page >> 20, (v.free + v.inactive + v.purgeable) * page >> 20


def read():
    """-> (tổng RAM, RAM còn trống). Không đọc được: coi như máy 8 GB còn một nửa."""
    try:
        return _windows() if os.name == "nt" else _mac() if sys.platform == "darwin" else _linux()
    except (OSError, ValueError, KeyError, AttributeError):
        return 8192, 4096


def total():
    """RAM để chia phần: của máy, hoặc của một máy vừa đủ cho giới hạn trong Cài đặt."""
    t = read()[0]
    return min(t, LIMIT + SYSTEM) if LIMIT else t


def free():
    """RAM app còn được dùng thêm lúc này."""
    f = read()[1]
    return min(f, LIMIT - used()) if LIMIT else f


def _private(pid):
    """RAM riêng của một tiến trình (không tính phần dùng chung), MB."""
    if sys.platform == "darwin":
        import ctypes
        buf = (ctypes.c_uint64 * 32)()                        # rusage_info_v0: uuid (2 ô), sáu số đếm, đang nằm trong RAM, phần của riêng nó
        bad = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(pid, 0, buf)
        return 0 if bad else buf[9] >> 20
    if os.name != "nt":
        with open(f"/proc/{pid}/statm", encoding="ascii") as f:
            v = f.read().split()
        return (int(v[1]) - int(v[2])) * os.sysconf("SC_PAGE_SIZE") >> 20
    import ctypes

    class Count(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (k, ctypes.c_size_t) for k in ("ws_peak", "ws", "qpp", "qp", "qnp", "qn", "page", "page_peak", "private")]
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1000, False, pid)                     # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return 0
    try:
        c = Count()
        c.size = ctypes.sizeof(c)
        return c.private >> 20 if k.K32GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(c), c.size) else 0
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def used():
    """RAM cả app đang dùng: giao diện và mọi tiến trình con."""
    n = 0
    for pid in [os.getpid()] + [p.pid for p in multiprocessing.active_children()]:
        try:
            n += _private(pid)
        except (OSError, ValueError, AttributeError):         # vừa đóng
            pass
    return n


def give_back():
    """Trả phần đã giải phóng về cho hệ điều hành."""
    try:
        import ctypes
        if os.name == "nt":
            ctypes.cdll.msvcrt._heapmin()
        elif sys.platform == "darwin":
            ctypes.CDLL(None).malloc_zone_pressure_relief(None, ctypes.c_size_t(0))
        else:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def share(part, lo, hi):
    """Phần RAM dành cho một bộ nhớ đệm (MB): part của RAM máy, trong khoảng lo..hi. Máy nhiều RAM giữ nhiều, máy 4 GB giữ ít."""
    return int(min(hi, max(lo, total() * part)))


def small():
    """Máy ít RAM (dưới 6 GB): bỏ các việc làm sẵn cho nhanh mà tốn RAM."""
    return total() < 6000


def workers(cpus):
    """Số tiến trình phân tích / xuất: chừa một nhân cho giao diện, và mỗi tiến trình cần chừng 0,9 GB sau phần của Windows."""
    return max(1, min(cpus - 1, (total() - SYSTEM) // 900))


def trim(cache, limit, size):
    """Bỏ các mục cũ nhất của cache (dict) tới khi tổng size(mục) còn trong limit MB. Luôn giữ mục mới nhất."""
    used = sum(size(v) for v in cache.values())
    for k in list(cache)[:-1]:
        if used <= limit << 20:
            break
        used -= size(cache.pop(k))


def exhausted(e):
    """Lỗi này có phải do hết RAM không (numpy, OpenCV, onnxruntime mỗi nơi báo một kiểu)."""
    t = str(e).lower()
    return isinstance(e, MemoryError) or any(k in t for k in ("insufficient memory", "outofmemory", "bad_alloc", "bad allocation",
                                                              "failed to allocate", "unable to allocate", "not enough memory"))


def explain(e):
    """Lời báo lỗi cho người dùng khi một việc chạy nền hỏng vì hết RAM; lỗi khác thì giữ nguyên."""
    if exhausted(e) or isinstance(e, BrokenProcessPool):
        why = "Máy hết RAM" if exhausted(e) else "Tiến trình bị đóng giữa chừng, thường do hết RAM"
        return f"{why}. App đã thử lại một mình ảnh này mà vẫn không được. Hãy đóng bớt app khác, hoặc xuất cỡ nhỏ hơn, rồi thử lại"
    return f"{type(e).__name__}: {e}"


def follow_app():
    """Gọi ở tiến trình phụ: app bị tắt ngang (sập, End task) thì tự thoát, không nằm lại giữ vài trăm MB RAM."""
    def watch():
        if os.name == "nt":
            multiprocessing.parent_process().join()
        else:
            app = os.getppid()
            while os.getppid() == app:
                time.sleep(1)
        os._exit(1)
    threading.Thread(target=watch, daemon=True, name="theo-app").start()
