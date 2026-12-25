# CES Studio 2

Bản viết lại hoàn toàn bằng Rust: một app cho máy tính (Windows, sau đó macOS, Linux) và điện thoại (Android, iPhone), dùng chung lõi chỉnh ảnh (`../native`) và AI (`../ai`). Mọi việc chạy trên máy, không gửi ảnh đi đâu. Đang làm, chưa có ở Releases.

## Trên máy tính

- Mở thư mục (hoặc kéo thả vào cửa sổ): lưới hiện ngay bằng ảnh nhỏ máy ảnh nhúng sẵn, bản nét làm ở nền. Ảnh gốc nằm nguyên chỗ cũ; Tag, sao, nhãn, chỉnh sửa ghi trong sổ của app.
- **Culling**: phím như bản 1.x (T, X, 0–5, 6–9, G, D, Space, mũi tên), lọc tự động, bấm vào ảnh để xem 100 % đúng chỗ bấm, Ctrl + lăn chuột để phóng.
- **Develop**: FULL AUTO, AI Auto Tone, 40 thanh, trắng da, Color Mixer, preset, History. AI học theo cách bạn kéo lại thanh; đọc được file thói quen của bản 1.x.
- **Retouch** (Ctrl+Alt+3): Heal, Dodge & Burn, Portrait Volumes, bốn mức gợi ý, như bản 1.x.
- Xuất JPG ra thư mục con hoặc thư mục khác (Ctrl+E; Ctrl+Shift+E xuất ngay). App chỉ xuất khi bạn bấm.

Chưa có so với bản 1.x: crop, logo, FTP, giải mã RAW thật (đang dùng JPG nhúng), Smart Denoise, Masking, nắn dáng, nhận dạng cầu thủ, trợ lý, đăng nhập mã thành viên.

## Trên điện thoại

- Chọn ảnh từ thư viện của máy: JPG, PNG, HEIC, RAW (xem và chỉnh trên JPG nhúng trong file RAW).
- Lưới giữ trọn khung hình từng ảnh. Giữ một ảnh để chọn nhiều ảnh.
- Lướt ngang xem từng ảnh, chụm để phóng to, đánh Tag / Loại / sao bằng ngón cái.
- Lọc tự động: cắt đầu cắt chân, chủ thể mờ, mặt mờ, cháy sáng, ảnh trùng.
- FULL AUTO, AI Auto Tone, Auto màu, trắng da ba kiểu, retouch da mặt, tám preset, 40 thanh chỉnh, History. Giữ ngón tay trên ảnh để xem ảnh gốc.
- Xuất JPG vào thư viện (album CES Studio), giữ giờ chụp và thông số máy ảnh; chia sẻ sang Zalo, Messenger...
- App bị đóng giữa chừng thì mở lại vẫn còn ảnh và chỉnh sửa.

Chưa có so với bản máy tính: Smart Denoise, Masking, nắn dáng, crop, logo, nhận dạng cầu thủ, đăng nhập mã thành viên.

## Cài

**Windows 10, 11 (64 bit):** chạy file `CES_Studio_2_Setup_*.exe`, hoặc giải nén gói `.zip` rồi mở thẳng. Nằm cạnh bản 1.x, không đụng tới nhau.

**Android 10 trở lên:** mở file `.apk` trên điện thoại, máy hỏi thì cho phép cài từ nguồn này. Bản sau cài đè lên được, ảnh trong app còn nguyên.

**iPhone, iPad (iOS 16 trở lên):** Apple chỉ cho cài app đã ký. Có hai đường: tài khoản Apple Developer (99 USD một năm, phát qua TestFlight), hoặc tự ký file `.ipa` bằng Apple ID của mình với Sideloadly hay AltStore (phải ký lại sau mỗi 7 ngày).

## Dựng

| Việc | Lệnh |
|---|---|
| Chạy trên máy đang dùng | `cargo run --release` (thêm `CES_DIEN_THOAI=1` để xem giao diện điện thoại) |
| File cài Windows, dựng trên Linux | `./dung_windows.sh` |
| File APK | `./dung_android.sh arm64` (cần dioxus-cli 0.7.10, Android SDK 35, NDK 27, JDK 17), rồi ký bằng `apksigner` |
| App iPhone | `./dung_ios.sh may` trên máy Mac có Xcode |
| Tự thử | workflow *May tinh* (Windows, `assets/trial_desk.js`) và *Dien thoai* (máy ảo Android, iOS Simulator, `assets/trial.js`): app tự bấm hết các chức năng |
| Ghi lại danh sách giấy phép | `python ../tools/giay_phep_app.py` |
