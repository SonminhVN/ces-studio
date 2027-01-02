# CES Studio 2

Bản viết lại hoàn toàn bằng Rust: một app cho máy tính (Windows, macOS) và điện thoại (Android, iPhone, đang làm), dùng chung lõi chỉnh ảnh (`../native`) và AI (`../ai`). Mọi việc chạy trên máy, không gửi ảnh đi đâu.

## Trên máy tính

- **Nhập ảnh** (Ctrl+G): cắm thẻ nhớ thì cửa sổ Ingest tự bật, chọn sẵn thẻ. Bố cục như bản 1.x: nguồn, nơi lưu và bản sao, thư mục theo ngày và tên, lọc ảnh khoá, RAW / JPG, đổi tên, việc làm tiếp, bộ thiết lập lưu sẵn. Ảnh đã nhập lần trước được bỏ qua; ảnh khoá trên máy ảnh vào app được Tag sẵn. Thẻ chỉ được đọc, không bị ghi hay xoá.
- **Menu** (góc trái trên): mọi việc nhập, xuất. Bấm ngôi sao để đưa một việc ra Thao tác nhanh. Live Ingest theo dõi thư mục đang mở, ảnh mới tự hiện lên lưới.
- **Culling**: cột trái có Thao tác nhanh, Quick Develop (FULL AUTO kèm thanh trắng da, preset, White Balance, các nút « ‹ › »), Lọc tự động. Trên lưới chọn nhóm ảnh được hiện, dưới lưới là Tag, Loại, sao, nhãn màu.
- **Develop**: cột trái như bản 1.x: Navigator (FIT, FILL, 1:1, 2:1), Presets (nhập được preset Lightroom, rê chuột để xem thử), Snapshots (Ctrl+N), History, Copy, Paste. Bên phải đủ các mục của Lightroom, thêm Da người, Masking, Nắn dáng, Smart Denoise, Smart Deflicker, Khớp màu, Vectorscope. AI học theo cách bạn kéo lại thanh; đọc được file thói quen của bản 1.x.
- **Phím tắt**: cùng phím với bản 1.x, bảng đầy đủ trong app ở Ctrl+/ (`src/desk/keys.rs`). Phím mới: Ctrl+Alt+U là FULL AUTO, Ctrl+F11 mở cửa sổ xem ảnh cho màn hình thứ hai.
- **Retouch**: bốn mức gợi ý, rồi Heal, Dodge & Burn, Portrait Volumes, mỗi mục có ô tick riêng.
- **Export**: cùng các mục với bản 1.x: nơi lưu, đặt tên, định dạng (JPEG, WebP, PNG, TIFF, 8 hoặc 16 bit), cỡ ảnh, làm nét, logo hoặc chữ, metadata, preset, xuất một lượt nhiều bản. App chỉ xuất khi bạn bấm.
- Ảnh gốc nằm nguyên chỗ cũ; Tag, sao, nhãn, chỉnh sửa ghi trong sổ của app.

- **Trợ lý** (F2, `src/helper/`), **Learn**, **sách hướng dẫn** (F1, `assets/huong_dan.md`), **Cài đặt** (Ctrl+,).

Khác bản 1.x: *Preset màu* và *Hiệu chỉnh màu theo máy* được thay bằng *Khớp màu theo ảnh mẫu* và *Đồng bộ màu*. AI chạy bằng CPU, chưa dùng card đồ hoạ. AVIF chỉ ghi sRGB. Cờ, sao, chỉnh màu đã làm ở bản 1.x không tự chuyển sang.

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

**Windows 10, 11 (64 bit):** chạy file `CES_Studio_2_Setup_*.exe`, hoặc giải nén gói `_Portable.zip` rồi mở thẳng (chạy được từ USB: có thư mục `Du lieu` cạnh file chạy thì mọi thứ nằm trong đó). Nằm cạnh bản 1.x, không đụng tới nhau.

**macOS 13 trở lên:** mở file `CES_Studio_2_*_macOS_AppleSilicon.dmg` (M1 trở lên) hoặc `_Intel.dmg`, kéo app vào Applications. App tự ký, không có chữ ký của Apple: lần đầu vào System Settings → Privacy & Security, bấm Open Anyway. Dữ liệu ở `~/Library/Application Support/CES Studio 2`.

**Android 10 trở lên:** mở file `.apk` trên điện thoại, máy hỏi thì cho phép cài từ nguồn này. Bản sau cài đè lên được, ảnh trong app còn nguyên.

**iPhone, iPad (iOS 16 trở lên):** Apple chỉ cho cài app đã ký. Có hai đường: tài khoản Apple Developer (99 USD một năm, phát qua TestFlight), hoặc tự ký file `.ipa` bằng Apple ID của mình với Sideloadly hay AltStore (phải ký lại sau mỗi 7 ngày).

## Dựng

| Việc | Lệnh |
|---|---|
| Chạy trên máy đang dùng | `cargo run --release` (thêm `CES_DIEN_THOAI=1` để xem giao diện điện thoại) |
| File cài Windows, dựng trên Linux | `./dung_windows.sh` |
| File .dmg cho Mac, dựng trên máy Mac | `cargo build --release && ./thu_vien_mac.sh arm64 kem && ./dong_goi_mac.sh target/release/ces_app kem <phiên bản> AppleSilicon ra` (Intel: `x86_64`, `Intel`, cần `brew install nasm`) |
| File APK | `./dung_android.sh arm64` (cần dioxus-cli 0.7.10, Android SDK 35, NDK 27, JDK 17), rồi ký bằng `apksigner` |
| App iPhone | `./dung_ios.sh may` trên máy Mac có Xcode |
| Tự thử | workflow *May tinh* (Windows, macOS, `assets/trial_desk.js`) và *Dien thoai* (máy ảo Android, iOS Simulator, `assets/trial.js`): app tự bấm hết các chức năng |
| Ghi lại danh sách giấy phép | `python ../tools/giay_phep_app.py` |
