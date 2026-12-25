"""CES Studio — phần mềm lọc / chỉnh / ghép ảnh sự kiện (thể thao) cho Ban điều hành Thể thao Nhân văn CES.

Các gói con:
    engine/   xử lý ảnh thuần (không Qt): đọc JPG, Develop, khử nhiễu, màu theo máy, mask chủ thể
    ai/       mô hình AI chạy bằng OpenCV DNN: người (YOLOX), tách người (U²-Net), khuôn mặt (YuNet + MediaPipe)
    library/  thư viện ảnh: catalog, lọc ảnh (culling), luồng xử lý / xuất, FTP
    design/   file thiết kế: đọc / ghi PSD, mô hình lớp + dựng ảnh (module Edit)
    ui/       giao diện PySide6 (cửa sổ chính + các tab Culling / Develop / Retouch / Export)
    app.py    chạy dòng lệnh (không giao diện)
    paths.py  mọi đường dẫn cố định (config, mô hình, assets)
    portable.py  bản Lite chạy từ USB: không có tab Retouch, file tạm và cài đặt nằm cạnh app
"""
import os as _os

_os.environ["ORT_DISABLE_TELEMETRY"] = "1"       # onnxruntime trên macOS, Linux tự gửi thống kê về Microsoft; phải tắt trước khi nạp nó

APP_NAME = "CES Studio"          # tên hiển thị (cửa sổ, splash, file cài đặt); đổi thì chạy lại tools/installer/ve_hinh.py
APP_VERSION = "1.14.0"            # phiên bản; đổi bằng tools/doi_phien_ban.py (sửa lỗi: số cuối, thêm tính năng: số giữa)
APP_SUB = "Ban điều hành Thể thao Nhân văn CES"   # dòng chữ nhỏ phía trên tên app ở góc trên trái (logo chữ 2 dòng)

# bản Lite chạy từ USB (xem portable.py); CES_LITE=0 / 1 để thử
LITE = _os.environ.get("CES_LITE", str(int(_os.path.isfile(_os.path.join(_os.path.dirname(__file__), "assets", "lite.txt"))))) == "1"
if LITE:
    APP_NAME += " Lite"

try:
    # Ảnh JPG bị thiếu đoạn cuối (thẻ nhớ lỗi, chép dở) vẫn mở được như Lightroom: phần thiếu thành xám,
    # thay vì lỗi "image file is truncated" làm hỏng phân tích / xuất. Đặt ở đây để mọi tiến trình
    # (kể cả tiến trình phụ phân tích ảnh) đều có. engine/core.is_truncated() để báo cho người dùng.
    from PIL import ImageFile as _ImageFile
    _ImageFile.LOAD_TRUNCATED_IMAGES = True
except ImportError:  # pragma: no cover
    pass
