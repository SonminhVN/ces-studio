"""Giao diện PySide6.

    splash       màn hình khởi động + hàm run() khởi chạy app
    tabs         bản này có những tab nào
    mainwindow   cửa sổ chính; các phần của nó chia ra main_*.py (mixin, mỗi file một việc) và folder_io
    memory       canh RAM, tự thu gọn bộ nhớ đệm
    common/      dùng chung: theme, widgets (lưới, ô ảnh, preview), shell (thanh tab, panel), jobs (chạy hàm ở luồng nền), hướng dẫn
    prefs/       cửa sổ Cài đặt
    culling/     tab Culling: lọc hỗ trợ, Quick Develop, Ingest, FTP, caption, in, trình chiếu
    develop/     tab Develop
    retouch/     tab Retouch (kế thừa Develop)
    export/      tab Export, Watermark Editor
    learn/       chế độ Learn
    edit/        tab Edit, đang tạm gỡ (xem edit/README.md)

Bảng "lệnh nào nằm ở file nào": KIEN_TRUC.md, mục 5."""
