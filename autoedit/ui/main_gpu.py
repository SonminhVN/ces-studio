"""Chọn GPU hay CPU: đo thử một lần ở nền rồi mới bật, và cho người dùng tự quyết trong Cài đặt."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from autoedit import APP_VERSION
from autoedit.engine import accel
from autoedit.library import pipeline
from autoedit.ui.common.jobs import FnJob, FnSignal

NETS = {"face": "Dò mặt", "people": "Dò người", "skin": "Tách da, dáng người", "burn": "Vùng cháy"}        # các mô hình của pipeline.gpu_benchmark


class GpuMixin:
    """Trộn vào MainWindow."""

    # ------------------------------------------------------------ Live Ingest: thư mục, cài đặt, tab phiên
    def auto_gpu(self):
        """Tự bật GPU: đo ngầm một lần cho mỗi card, nhanh hơn CPU thì bật luôn, không hỏi. Người dùng tự chọn trong
        Cài đặt thì giữ theo lựa chọn đó."""
        a = self.cfg["app"]
        if a.get("gpu_by_user"):
            return
        if a.get("gpu_test") == "đang đo":        # lần trước app tắt đột ngột giữa lúc đo: driver có vấn đề
            a.update(gpu=False, gpu_test="lỗi")
            accel.configure(False)
            self.save_cfg()
            self.log("GPU: lần đo trước bị ngắt giữa chừng, giữ chạy bằng CPU (bật lại trong Cài đặt)")
            return
        if a.get("gpu_test") == "lỗi":
            return

        def test():
            name = accel.device_name() if accel.available() else ""
            if name == prev:
                return None
            return (name,) + (accel.benchmark() if name else (0, None))
        prev = a.get("gpu_test")
        a["gpu_test"] = "đang đo"                 # ghi trước khi đo: driver làm sập app thì lần sau không đo nữa
        self.save_cfg()
        self._gsig = FnSignal()
        self._gsig.done.connect(self._gpu_tested)
        self.preview_pool.start(FnJob(0, test, self._gsig))

    def _gpu_tested(self, _gen, res, _tag):
        a = self.cfg["app"]
        if a.get("gpu_by_user"):
            return
        if isinstance(res, tuple):
            name, cpu, gpu = res
            on = gpu is not None and gpu < cpu * .9
            a.update(gpu=on, gpu_test=name)
            accel.configure(on)
            if on:
                self.log(f"GPU tự BẬT ({name}): lọc ảnh {cpu:.0f} ms (CPU) → {gpu:.0f} ms (GPU)")
            elif name:
                self.log(f"GPU {name} không nhanh hơn CPU ({gpu:.0f} / {cpu:.0f} ms): giữ chạy bằng CPU")
        elif isinstance(res, str):
            a.update(gpu=False, gpu_test="lỗi")
        else:
            a["gpu_test"] = accel.device_name() if accel.available() else ""
        self.save_cfg()

    def measure_face_gpu(self):
        """Lần phân tích đầu tiên của mỗi phiên bản app: đo các mô hình AI nhỏ bằng CPU và GPU ở tiến trình phân tích."""
        a = self.cfg["app"]
        if self.__dict__.get("_face_asked") or not a.get("face_gpu", True) or (a.get("face_gpu_test") or {}).get("app") == APP_VERSION:
            return
        self._face_asked = True

        def done(f):
            if not f.cancelled():
                self.bridge.face_gpu.emit({} if f.exception() else f.result())
        self.pool.submit(pipeline.gpu_benchmark, first=True).add_done_callback(done)

    def on_face_gpu(self, res):
        """res: pipeline.gpu_benchmark(). GPU chỉ có một mà mọi tiến trình cùng dùng: phải nhanh tới mức xếp hàng vẫn lợi hơn tự tính bằng CPU."""
        good = {k for k, (cpu, gpu) in res.items() if cpu and gpu and gpu < cpu * .7 and gpu * self.pool.workers < cpu * 5}
        cpu, gpu = res.get("face", (None, None))
        self.cfg["app"]["face_gpu_test"] = {"app": APP_VERSION, "cpu": cpu, "gpu": gpu, "use": "face" in good, "nets": sorted(good - {"face"})}
        self.save_cfg()
        for k, (cpu, gpu) in res.items():
            if gpu:
                self.log(f"{NETS[k]}: CPU {cpu:.0f} ms, GPU {gpu:.0f} ms mỗi lần → chạy bằng {'GPU' if k in good else 'CPU'}")

    def enable_gpu(self):
        """Bật GPU (OpenCL): đo so sánh trên máy này, chỉ bật nếu GPU nhanh hơn CPU. -> trạng thái cuối."""
        if not accel.available():
            QMessageBox.information(self, "GPU", "Máy này không có GPU hỗ trợ OpenCL (hoặc chưa cài driver card "
                                    "đồ hoạ) — app tiếp tục chạy bằng CPU.")
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            cpu, gpu = accel.benchmark()
        finally:
            QApplication.restoreOverrideCursor()
        name = accel.device_name()
        if gpu is not None and gpu < cpu * 0.9:
            accel.configure(True)
            self.log(f"GPU BẬT ({name}): lọc ảnh {cpu:.0f} ms (CPU) → {gpu:.0f} ms (GPU)")
            QMessageBox.information(self, "GPU", f"Đã bật tăng tốc GPU: {name}\nPhép lọc thử: CPU {cpu:.0f} ms → "
                                    f"GPU {gpu:.0f} ms (nhanh hơn {cpu / max(gpu, 1e-3):.1f} lần).")
            return True
        accel.configure(False)
        QMessageBox.information(self, "GPU", f"GPU {name} không nhanh hơn CPU trên máy này (CPU {cpu:.0f} ms, GPU "
                                f"{gpu:.0f} ms) — giữ chạy bằng CPU." if gpu is not None else "Không đo được GPU.")
        return False
