"""Áp cài đặt vào app đang chạy, và các lệnh đi kèm: âm báo, mở ảnh bằng app ngoài, thông tin hệ thống."""
from __future__ import annotations

import contextlib
import os
import platform
import shutil
import threading

from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from autoedit import APP_NAME, APP_VERSION, LITE, disk, host, sysmem
from autoedit.engine import accel, native, photocache, raw
from autoedit.library import exporter, ftpup, naming, pipeline
from autoedit.library.catalog import CAT_DIR, read_metas
from autoedit.ui import prefs, splash
from autoedit.ui.develop.widgets import SliderRow

SOUNDS = [("none", "Không"), ("beep", "Tiếng bíp"), ("windows", f"Âm báo của {host.NAME}")]
SOUND_OF = {"ing": "import", "fin": "import", "cp": "import", "ex": "export", "tone": "ai", "mix": "ai", "full": "ai", "sdn": "ai", "flk": "ai"}   # loại việc -> âm báo


# ------------------------------------------------------------------ âm báo
def play(kind):
    """kind: none | beep | windows | đường dẫn file .wav"""
    if not kind or kind in ("none", "?"):
        return
    try:
        import winsound
    except ImportError:                       # không phải Windows
        if kind == "beep" or not (host.chime() if kind == "windows" else host.sound(kind)):
            QApplication.beep()
        return
    try:
        if kind == "beep":
            winsound.MessageBeep()
        else:
            name, flag = ("SystemAsterisk", winsound.SND_ALIAS) if kind == "windows" else (kind, winsound.SND_FILENAME)
            winsound.PlaySound(name, flag | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except RuntimeError:                      # file âm thanh không còn, hoặc máy không có loa
        pass


# ------------------------------------------------------------------ mạng
_ENV = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")}


def apply_proxy(mode, host):
    """Thư viện tải file đọc proxy từ biến môi trường, không có thì theo Windows."""
    for k, v in _ENV.items():
        os.environ.pop(k, None)
        if mode == "system" and v is not None:
            os.environ[k] = v
    if mode == "none":
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"
    elif mode == "manual" and host:
        for k in ("HTTP_PROXY", "HTTPS_PROXY"):
            os.environ[k] = os.environ[k.lower()] = host if "://" in host else "http://" + host


# ------------------------------------------------------------------ dữ liệu app cất
def _photo_dirs(main):
    return sorted({main.catalog.folder} | {os.path.dirname(p) for p in main.catalog.by_path}) if main.catalog else []


def _cache_dirs(main):
    """Các thư mục đang chứa bản khử nhiễu: của mọi thư mục ảnh trong thư mục cache đã chọn, và cạnh ảnh đang mở."""
    top, own = photocache.store(), []
    with contextlib.suppress(OSError):
        own = [e.path for e in os.scandir(top) if e.is_dir()] if top else []
    return own + [d for d in (os.path.join(x, CAT_DIR, "denoise") for x in _photo_dirs(main)) if os.path.isdir(d)]


def move_cache(main, old):
    """Đổi nơi đặt cache: mang các bản đã tính sang nơi mới, khỏi phải khử nhiễu lại. old: photocache.store() trước khi đổi."""
    new, pairs = photocache.store(), []
    if new:
        with contextlib.suppress(OSError):
            pairs = [(e.path, os.path.join(new, e.name)) for e in os.scandir(old) if e.is_dir()] if old else []
    for d in _photo_dirs(main):
        near, to = os.path.join(d, CAT_DIR, "denoise"), photocache.places(os.path.abspath(d))[0]
        pairs.append((near, to) if new else (os.path.join(old, os.path.basename(photocache.places(os.path.abspath(d))[-1])), near))

    def run():
        for a, b in pairs:
            with contextlib.suppress(OSError):
                names = os.listdir(a)
                os.makedirs(b, exist_ok=True)
                for n in names:
                    with contextlib.suppress(OSError):
                        shutil.move(os.path.join(a, n), os.path.join(b, n))
                os.rmdir(a)
        disk.trim(_cache_dirs(main), int(main.cfg["app"].get("cache_gb", 10)) << 10)
    threading.Thread(target=run, daemon=True, name="chuyen-cache").start()


def cache_info(main):
    n = size = 0
    for d in _cache_dirs(main):
        with contextlib.suppress(OSError):
            for e in os.scandir(d):
                if e.is_file():
                    n, size = n + 1, size + e.stat().st_size
    return n, size


def trim_cache(main):
    """Bản khử nhiễu vượt mức trong Cài đặt: xoá bản cũ nhất (app tự tính lại khi cần). Chạy nền."""
    dirs, gb = _cache_dirs(main), int(main.cfg["app"].get("cache_gb", 10))
    if dirs:
        threading.Thread(target=disk.trim, args=(dirs, gb << 10), daemon=True, name="don-ban-khu-nhieu").start()


def purge_cache(main):
    for d in _cache_dirs(main):
        shutil.rmtree(d, ignore_errors=True)
    main.preview_cache.clear()


def system_info(main):
    """Chữ gửi kèm khi báo lỗi: máy, app, card đồ hoạ. Không có tên người dùng, đường dẫn, máy chủ."""
    import cv2
    import numpy
    import onnxruntime
    import PySide6
    a = main.cfg["app"]
    total, free = sysmem.read()
    ram = f"{total / 1024:.1f} GB, đang trống {free / 1024:.1f} GB; app đang dùng {sysmem.used() / 1024:.1f} GB, " + (
        f"giới hạn {sysmem.LIMIT / 1024:g} GB" if sysmem.LIMIT else "giới hạn tự động") + f", tối đa {main.pool.workers} ảnh cùng lúc"
    cpu = platform.processor() or platform.machine()
    try:
        cpu = next(x.split(":")[1].strip() for x in open("/proc/cpuinfo", encoding="utf-8") if x.startswith("model name"))     # noqa: SIM115
    except (OSError, StopIteration):
        pass
    on = "GPU" if accel.enabled() else "CPU"
    rows = [("App", f"{APP_NAME}{' Lite' if LITE else ''} {APP_VERSION}"), ("Hệ điều hành", platform.platform()), ("CPU", f"{cpu}, {os.cpu_count()} luồng"),
            ("RAM", ram), ("GPU (OpenCL)", accel.device_name() if accel.available() else "không có"),
            ("Lọc ảnh chạy bằng", f"{on}, {'người dùng chọn' if a.get('gpu_by_user') else 'app tự chọn'}"),
            ("Chạy bằng GPU", ", ".join((["dò mặt"] if pipeline.face_gpu(main.cfg) else []) + list((a.get("face_gpu_test") or {}).get("nets") or ())) or "không có"),
            ("AI chạy được bằng", ", ".join(x.replace("ExecutionProvider", "") for x in onnxruntime.get_available_providers())),
            ("Phần viết bằng Rust", "có" if native.LIB else "không, đang chạy bằng Python"),
            ("Thư viện RAW", raw.version() if hasattr(raw, "version") else "có" if raw.available() else "không"),
            ("Màn hình", "; ".join(f"{s.geometry().width()}×{s.geometry().height()} @{s.devicePixelRatio():g}x" for s in QGuiApplication.screens())),
            ("Thư mục đang mở", f"{len(main.model.items)} ảnh"),
            ("Python, Qt", f"{platform.python_version()}, {PySide6.__version__}"),
            ("NumPy, OpenCV, ONNX Runtime", f"{numpy.__version__}, {cv2.__version__}, {onnxruntime.__version__}")]
    return "\n".join(f"{k}: {v}" for k, v in rows)


# ------------------------------------------------------------------ cho cửa sổ chính
class PrefsMixin:
    def pref(self, key):
        return prefs.get(self.cfg, key)

    def settings(self, _checked=False, tab=0):
        from autoedit.ui.prefs.window import PrefsDialog
        d = PrefsDialog(self, tab)
        if not d.exec():
            return
        ch = d.changes()
        for path, v in ch.items():
            sec, key = path.split(".")
            self.cfg.setdefault(sec, {})[key] = v
        if d.c_preset.currentData() != d.preset0:
            self.set_ingest_preset(d.c_preset.currentData() or "")
        by = {**(self.live_cfg().get("by_camera") or {}), **{cam: c.currentData() for cam, c in d.cams}}
        self.live_cfg()["by_camera"] = {k: v for k, v in by.items() if v}
        gpu = d.c_gpu.currentData()
        if ch.get("app.face_gpu"):                        # vừa tick lại: đo lại
            self.cfg["app"].pop("face_gpu_test", None)
            self._face_asked = False
        self.save_cfg()
        self.apply_prefs(ch)
        if gpu != d.gpu0:
            self._set_gpu(gpu)
        self.log("Đã lưu cài đặt")
        if d.restart:
            self.restart_app()

    def _set_gpu(self, mode):
        a = self.cfg["app"]
        a["gpu_by_user"] = mode != "auto"
        if mode == "auto":
            a.pop("gpu_test", None)
            self.auto_gpu()
        elif mode == "on":
            a["gpu"] = self.enable_gpu()
        else:
            a["gpu"] = False
            accel.configure(False)
        self.save_cfg()

    def apply_prefs(self, changed=None):
        """Đưa cài đặt vào app. changed: các mục vừa đổi; None = lúc app mở, áp mọi mục."""
        def new(*keys):
            return changed is None or any(k in changed or (k.endswith(".") and any(c.startswith(k) for c in changed)) for k in keys)
        t = self.develop_tab
        if new("prefs.name_bad", "prefs.name_space", "prefs.name_ascii"):
            naming.configure(self.pref("name_bad"), self.pref("name_space"), self.pref("name_ascii"))
        if new("prefs.proxy", "prefs.proxy_host"):
            apply_proxy(self.pref("proxy"), self.pref("proxy_host"))
        self.uploader.retries = int(self.pref("ftp_retries"))
        ftpup.TIMEOUT[0] = int(self.pref("ftp_timeout"))
        self.memory.apply()
        old = photocache.store()
        photocache.use(self.cfg)
        if changed is not None and old != photocache.store():
            move_cache(self, old)
        elif new("app.cache_gb"):
            trim_cache(self)
        if new("prefs.bg") and t.__dict__.get("_fs_state") is None:
            t.preview.bg = QColor(self.pref("bg"))
        t.preview.center_zoom = self.pref("zoom_center")
        t.preview.probing = self.pref("hist_rgb")
        t.hist.probe = None
        SliderRow.set_density(self.pref("slider_rows"), self)
        self.model.tips = self.pref("film_tips")
        for d in self.film_delegates():
            d.badges, d.stars = self.pref("film_badges"), self.pref("film_stars")
        self.thumbs.edited.on = self.pref("thumb_edits")
        self.thumbs.edited.refresh()
        t.preview.update()
        if changed is None:
            return
        self.cards.apply_cfg()
        if new("live.raw_jpg") and self.catalog:
            self.catalog.pairs = self.cfg["live"]["raw_jpg"]
            self.poll_ingest(settle=False)
        if new("app.ref", "tone_match.", "white_balance.", "face.", "saturation_match.", "hue_match.", "logo."):
            self.target = None
            self.cull_panel.load_from_cfg()
            self.color_changed()
            self.refresh_preview()

    @staticmethod
    def put_on_screen(win, name):
        """Đưa cửa sổ sang màn hình người dùng chọn (màn hình đó không còn nối thì để nguyên)."""
        s = next((x for x in QGuiApplication.screens() if x.name() == name), None) if name else None
        if s is not None and s is not win.screen():
            win.setGeometry(s.availableGeometry().adjusted(60, 60, -60, -60))

    def film_delegates(self):
        return [x.itemDelegate() for x in (self.develop_tab.film, getattr(self.edit_module, "film", None), getattr(self.retouch_tab, "film", None))
                if x is not None and hasattr(x.itemDelegate(), "thumbs")]

    def restart_app(self):
        """Đóng rồi mở lại app (người dùng vẫn được hỏi nếu còn việc dở)."""
        self._restarting = True
        splash.AGAIN = self.close()                # run_gui.py mở bản mới khi bản này đã thoát hẳn
        self._restarting = False

    # ------------------------------------------------------------ mở bằng app ngoài
    def edit_outside(self):
        """Ctrl+Alt+E: dựng bản đã chỉnh cạnh ảnh gốc rồi mở bằng app người dùng chọn."""
        items = self.selected_items()
        if not items:
            return
        app = self.pref("ext_app")
        if not app or not os.path.exists(app):
            from autoedit.ui.prefs.window import PrefsDialog
            QMessageBox.information(self, "Mở bằng app khác", "Chọn ứng dụng trước, vd Photoshop, Affinity Photo, GIMP." if not app else
                                    f"Không thấy ứng dụng {os.path.basename(app)}. Hãy chọn lại.")
            self.settings(tab=PrefsDialog.TABS.index("Mở app ngoài"))
            return
        fmt = self.pref("ext_format")
        if fmt == "raw":
            self._launch(app, [i.path for i in items])
            return
        es = exporter.settings({"location": "same", "rename_on": True, "rename": "template", "template": self.pref("ext_name") or "{ten}-Edit",
                                "format": fmt, "quality": 100, "chroma": "444", "bits": self.pref("ext_bits"), "colorspace": self.pref("ext_space"),
                                "ppi": self.pref("ext_ppi"), "watermark_on": False})
        jobs, taken = [], set()
        for n, it in enumerate(items):
            dst = exporter.unique_path(os.path.join(os.path.dirname(it.path), exporter.file_name(it.path, es, n, len(items))), taken)
            taken.add(dst)
            job = self.make_job(it, es, dst=dst)
            jobs.append((it, dst, self.pool.submit(pipeline.export_job, job, now=True, mb=pipeline.export_cost(job, it.width or 6000, it.height or 4000))))
        self.statusBar().showMessage(f"Đang dựng {len(jobs)} ảnh để mở bằng {os.path.splitext(os.path.basename(app))[0]}...")
        timer = QTimer(self)

        def look():
            if not all(f.done() for _i, _d, f in jobs):
                return
            timer.stop()
            timer.deleteLater()
            bad = [i.name for i, _d, f in jobs if f.cancelled() or f.exception()]
            good = [(i, d) for i, d, f in jobs if i.name not in bad]
            if bad:
                self.log(f"Không dựng được {len(bad)} ảnh để mở bằng app khác: {bad[0]}")
            if good:
                self._launch(app, [d for _i, d in good])
                if fmt == "jpg" and self.catalog:
                    self._watch_outside(good)
        timer.timeout.connect(look)
        timer.start(80)

    def _launch(self, app, files):
        ok = host.open_with(app, files)
        self.statusBar().showMessage(f"Đã mở {len(files)} ảnh bằng {os.path.basename(app)}" if ok else f"Không mở được {os.path.basename(app)}", 6000)

    def _watch_outside(self, pairs):
        """Bản JPEG vào danh sách ngay, xếp cạnh ảnh gốc; app kia lưu đè thì đọc lại."""
        paths = [d for _i, d in pairs]
        new = {i.path: i for i in self.add_photos([(p, m) for p, m in zip(paths, read_metas(paths)) if m is not None])}
        for it in new.values():
            it.edit = {"auto": False, "logo": False}       # chỉnh màu, crop đã nằm trong ảnh, không áp lần nữa
        if self.pref("ext_stack"):
            for it, d in pairs:
                if d in new and it.path in self.catalog.by_path:
                    self.stack_items([it, new[d]])
        w = self.__dict__.get("_ext_watch")
        if w is None:
            w = self._ext_watch = QFileSystemWatcher(self)
            self._ext_due = set()
            self._ext_timer = QTimer(self)
            self._ext_timer.setSingleShot(True)
            self._ext_timer.setInterval(700)                  # app kia ghi nhiều lượt: đợi yên rồi mới đọc
            self._ext_timer.timeout.connect(self._outside_saved)
            w.fileChanged.connect(lambda p: (self._ext_due.add(p), self._ext_timer.start()))
        w.addPaths(list(new))

    def _outside_saved(self):
        due, self._ext_due = [p for p in self._ext_due if os.path.exists(p)], set()
        self._ext_watch.addPaths(due)                         # app kia thay file bằng file mới thì phải theo dõi lại
        if self.catalog:
            due = [p for p in due if os.path.normpath(p) in self.catalog.by_path]
            self._poll_result([], [(p, m) for p, m in zip(due, read_metas(due)) if m is not None])

    def done_sound(self, key):
        """Một loạt việc vừa xong (thanh tiến trình gọi)."""
        if key in SOUND_OF:
            play(self.pref("snd_" + SOUND_OF[key]))


__all__ = ["PrefsMixin", "SOUNDS", "apply_proxy", "cache_info", "play", "purge_cache", "system_info"]
