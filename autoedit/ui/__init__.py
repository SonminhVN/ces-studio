"""Giao diện PySide6.

    mainwindow   cửa sổ chính: thanh module, tab Culling (lưới ảnh, panel trái, preview), menu, phím tắt
    main_jobs    phần việc nền của cửa sổ chính: phân tích, lọc ảnh, xuất, FTP (mixin)
    splash       màn hình khởi động logo CES + hàm run() khởi chạy app
    common/      dùng chung: theme (stylesheet + biểu tượng vẽ tay), widgets (lưới / ô ảnh / preview),
                 shell (thanh module, panel, Ingest), dialogs (Cài đặt), jobs (chạy hàm ở luồng nền)
    culling/     tab Culling: panel Lọc hỗ trợ, Quick Develop, cửa sổ xem lớn, hộp thoại màu
    develop/     tab Develop (kiểu Lightroom): develop_tab + tools / library (mixin), preview, widgets
    edit/        tab Edit (kiểu Photoshop): edit_module + các mixin, canvas, panels, taskbar, Tách người
"""
