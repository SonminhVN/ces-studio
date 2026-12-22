"""Khởi chạy Auto Photo Desk (giao diện kiểu Photo Mechanic). Dùng được cả khi đóng gói .exe."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from autoedit.ui.splash import run      # splash logo CLB hiện ngay, rồi mới nạp phần nặng
    sys.exit(run())
