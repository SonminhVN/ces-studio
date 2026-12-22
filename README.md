# CES Studio

Phần mềm Windows để lọc, chỉnh màu, khử nhiễu, ghép thiết kế, retouch và xuất ảnh sự kiện từ file **JPG**. Làm cho Ban điều hành Thể thao Nhân văn CES, dùng cá nhân.

| Tab | Làm gì |
|---|---|
| **Culling** | Mở thư mục hoặc nhận ảnh trực tiếp khi đang chụp, Tag, chấm sao, lọc ảnh mờ và nhắm mắt bằng AI, chỉnh nhanh cả loạt |
| **Develop** | Chỉnh sáng, màu, crop, mask; đọc preset Lightroom; Smart Denoise (AI khử nhiễu và phục hồi nét cho JPG); Smart Deflicker (khử nháy đèn LED) |
| **Edit** | Ghép thiết kế theo lớp, mở file PSD, xoá vật thừa |
| **Retouch** | Làm sạch da, Dodge & Burn, nhấn khối khuôn mặt |
| **Export** | Xuất JPEG, WebP, AVIF, PNG, TIFF, nhiều preset một lượt, watermark, gửi FTP |

## Cài đặt

Vào mục **Releases**, tải `AutoPhotoDesk_Setup_<phiên bản>.exe` rồi nhấp đúp. Không cần quyền Admin. File chưa có chữ ký số nên Windows có thể hỏi: bấm **More info → Run anyway**.

Mới dùng lần đầu: bấm **🎓 Learn** ở đầu cột trái tab Culling để học trên ảnh demo. Rê chuột lên một công cụ rồi để yên để xem nó làm gì. Hướng dẫn đầy đủ: [HUONG_DAN.md](HUONG_DAN.md).

## Chạy từ mã nguồn

Cần Python 3.11 – 3.13.

```bash
pip install -r requirements.txt
```

```bash
python run_gui.py
```

Kiểm tra nhanh sau khi sửa code:

```bash
python tools/kiem_tra_nhanh.py
```

Cấu trúc mã nguồn: [KIEN_TRUC.md](KIEN_TRUC.md).

## Ra bản mới

1. Đổi `APP_VERSION` trong `autoedit/__init__.py` và `$AppVersion` trong `tools/installer/cai_dat.ps1`.
2. Đẩy lên nhánh `main`. GitHub Actions tự đóng gói, chạy thử trên Windows, tạo file cài đặt và đăng ở mục Releases. Có thể chạy tay ở **Actions → Build installer → Run workflow**.

Đóng gói trên máy của bạn thì nhấp đúp `Dong_Goi_EXE.bat`.

`config.json` trong kho này là bản mẫu. App ghi mật khẩu FTP và khoá API vào `config.json` trên máy bạn, nên đừng đẩy bản đang dùng lên đây.

## Giấy phép thành phần

Thư viện, mô hình AI và preset đi kèm có giấy phép riêng, liệt kê ở [giay_phep.txt](autoedit/assets/giay_phep.txt) và [models/README.txt](autoedit/models/README.txt).
