# CES Studio 2 trên điện thoại

App Android và iPhone viết bằng Rust, dùng chung lõi chỉnh ảnh (`../native`) và AI (`../ai`) với bản máy tính. Mọi việc chạy trên máy, không gửi ảnh đi đâu. Đang làm, chưa có ở Releases.

## Làm được gì

- Chọn ảnh từ thư viện của máy: JPG, PNG, HEIC, RAW (xem và chỉnh trên JPG nhúng trong file RAW).
- Lưới giữ trọn khung hình từng ảnh. Giữ một ảnh để chọn nhiều ảnh.
- Lướt ngang xem từng ảnh, chụm để phóng to, đánh Tag / Loại / sao bằng ngón cái.
- Lọc tự động: cắt đầu cắt chân, chủ thể mờ, mặt mờ, cháy sáng, ảnh trùng.
- FULL AUTO, AI Auto Tone, Auto màu, trắng da ba kiểu, tám preset, 40 thanh chỉnh, History. Giữ ngón tay trên ảnh để xem ảnh gốc.
- Xuất JPG vào thư viện (album CES Studio), giữ giờ chụp và thông số máy ảnh; chia sẻ sang Zalo, Messenger...
- App bị đóng giữa chừng thì mở lại vẫn còn ảnh và chỉnh sửa.

Chưa có so với bản máy tính: Smart Denoise, Masking, nắn dáng, crop, logo, nhận dạng cầu thủ, đăng nhập mã thành viên.

## Cài

**Android 10 trở lên:** mở file `.apk` trên điện thoại, máy hỏi thì cho phép cài từ nguồn này. Bản sau cài đè lên được, ảnh trong app còn nguyên.

**iPhone, iPad (iOS 16 trở lên):** Apple chỉ cho cài app đã ký. Có hai đường: tài khoản Apple Developer (99 USD một năm, phát qua TestFlight), hoặc tự ký file `.ipa` bằng Apple ID của mình với Sideloadly hay AltStore (phải ký lại sau mỗi 7 ngày).

## Dựng

| Việc | Lệnh |
|---|---|
| Mở giao diện điện thoại trên máy tính | `cargo run --release` |
| File APK | `./dung_android.sh arm64` (cần dioxus-cli 0.7.10, Android SDK 35, NDK 27, JDK 17), rồi ký bằng `apksigner` |
| App iPhone | `./dung_ios.sh may` trên máy Mac có Xcode |
| Tự thử | workflow *Dien thoai*: máy ảo Android và iOS Simulator tự bấm hết các chức năng (`assets/trial.js`) |
| Ghi lại danh sách giấy phép | `python ../tools/giay_phep_app.py` |
