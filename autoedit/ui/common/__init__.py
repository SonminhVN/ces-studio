"""Thành phần giao diện dùng chung cho cả 3 tab.

    theme    stylesheet tối kiểu Lightroom (dev_css), bảng màu, biểu tượng vẽ bằng QPainter (icon())
    widgets  mô hình lưới ảnh, ThumbDelegate (lưới Culling / filmstrip), khung xem trước
    shell    thanh module trên cùng, PMPanel (panel thu gọn được), hộp thoại Ingest
    dialogs  Cài đặt, FTP
    tour     lớp phủ hướng dẫn từng bước (khoanh sáng + bong bóng); tours: nội dung cho từng tab
    jobs     FnJob / FnSignal: chạy một hàm ở QThreadPool rồi báo kết quả về luồng giao diện
"""
