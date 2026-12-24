"""Khởi chạy CES Studio (giao diện kiểu Photo Mechanic). Dùng được cả khi đóng gói .exe."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from autoedit import host, portable
    host.prepare()                          # khác biệt của macOS, Linux
    portable.start()                        # chỉ bản Lite: file tạm nằm trong thư mục app
    from autoedit.ui import splash          # logo CES hiện ngay, rồi mới nạp phần nặng
    code = splash.run()
    portable.clean()
    splash.again()
    sys.exit(code)
