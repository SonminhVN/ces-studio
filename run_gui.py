"""Khởi chạy CES Studio (giao diện kiểu Photo Mechanic). Dùng được cả khi đóng gói .exe."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from autoedit import portable
    portable.start()                        # chỉ bản Lite: file tạm nằm trong thư mục app
    from autoedit.ui.splash import run      # splash logo CES hiện ngay, rồi mới nạp phần nặng
    code = run()
    portable.clean()
    sys.exit(code)
