"""CES Studio — phần mềm lọc / chỉnh / ghép ảnh sự kiện (thể thao) cho Ban điều hành Thể thao Nhân văn CES.

Các gói con:
    engine/   xử lý ảnh thuần (không Qt): đọc JPG, Develop, khử nhiễu, màu theo máy, auto crop
    ai/       mô hình AI chạy bằng OpenCV DNN: người (YOLOX), tách người (U²-Net), khuôn mặt (YuNet + MediaPipe)
    library/  thư viện ảnh: catalog, lọc ảnh (culling), luồng xử lý / xuất, FTP
    design/   file thiết kế: đọc / ghi PSD, mô hình lớp + dựng ảnh (module Edit)
    ui/       giao diện PySide6 (cửa sổ chính + 5 tab Culling / Develop / Edit / Retouch / Export)
    app.py    chạy dòng lệnh (không giao diện)
    paths.py  mọi đường dẫn cố định (config, mô hình, assets)
"""
APP_NAME = "CES Studio"          # tên hiển thị (cửa sổ, splash, file cài đặt)
APP_VERSION = "1.0.1"            # phiên bản (splash, Giới thiệu, file Setup); đổi thì sửa cả $AppVersion trong tools/installer/cai_dat.ps1
APP_SUB = "Ban điều hành Thể thao Nhân văn CES"   # dòng chữ nhỏ phía trên tên app ở góc trên trái (logo chữ 2 dòng)
APP_ID = "AutoPhotoDesk"         # tên nội bộ (thư mục cài, registry, exe) — giữ để bản cài cũ cập nhật / gỡ đúng

try:
    # Ảnh JPG bị thiếu đoạn cuối (thẻ nhớ lỗi, chép dở) vẫn mở được như Lightroom: phần thiếu thành xám,
    # thay vì lỗi "image file is truncated" làm hỏng phân tích / xuất. Đặt ở đây để mọi tiến trình
    # (kể cả tiến trình phụ phân tích ảnh) đều có. engine/core.is_truncated() để báo cho người dùng.
    from PIL import ImageFile as _ImageFile
    _ImageFile.LOAD_TRUNCATED_IMAGES = True
except ImportError:  # pragma: no cover
    pass
