# So sánh CES Studio 1.15 và CES Studio 2

So bản **1.15.1** (Python, Qt) với bản **2.2** (viết lại toàn bộ bằng Rust). Từng dòng đã đối chiếu với mã nguồn của cả hai bản. Hai bản cài riêng, dùng song song được trên một máy.

## Chọn bản nào

| Bạn đang | Nên dùng |
|---|---|
| Dùng Windows, làm buổi chụp mới | **Bản 2** |
| Dùng Windows, đang làm dở ở bản 1.x | **Bản 2**: mở thư mục là cờ, sao, chỉnh màu tự sang theo |
| Dùng máy Mac | **Bản 2**, có từ 2.4.1 |
| Dùng Linux | **1.15.1**, bản 2 chưa có cho hệ này |
| Khử nhiễu nhiều và máy có card đồ hoạ mạnh | **1.15.1** có thể nhanh hơn, vì bản 2 mới chạy AI bằng CPU |
| Cần Preset màu, bù màu theo máy, hoặc preset riêng cho từng máy ảnh | **1.15.1** |

## Tốc độ

Đo trên cùng một máy: Linux, 4 nhân CPU, không có card đồ hoạ, 20 ảnh JPG 24 MP, trung bình hai lượt. Số nhỏ hơn là tốt hơn.

| Việc | 1.15.1 | 2.0 | Kết quả |
|---|---|---|---|
| Mở app tới lúc thấy lưới ảnh, không tính màn hình chào | 2,0 giây | 0,9 giây | nhanh gấp 2,2 lần |
| Kéo thanh Exposure, mỗi khung hình | 97 ms | 59 ms | mượt hơn 1,6 lần |
| Thả tay tới lúc ảnh nét | 245 ms | 168 ms | nhanh hơn 1,5 lần |
| Sang ảnh kế trong Develop | 247 ms | 160 ms | nhanh hơn 1,5 lần |
| Mở Develop lần đầu | 289 ms | 328 ms | chậm hơn 13 % |
| Xuất ảnh 24 MP | 0,73 giây | 0,69 giây | nhanh hơn 5 % |
| AI lọc, mỗi ảnh | 110 ms | 92 ms (từ 2.1.1; bản 2.0 là 117 ms) | nhanh hơn 1,2 lần |
| FULL AUTO, mỗi ảnh | 0,65 giây | 0,71 giây | chậm hơn 9 % |
| RAM lúc xử lý nặng nhất | khoảng 4,3 GB | khoảng 4,3 GB | như nhau |

Bản 2 nhanh rõ ở những việc bạn chờ bằng mắt: mở app, kéo thanh, lật ảnh. FULL AUTO gần như ngang nhau vì hai bản dùng chung mô hình. Máy Windows của bạn sẽ ra con số khác.

## Cài đặt

| | 1.15.1 | 2.2 |
|---|---|---|
| Windows | có | có |
| macOS | có | có, từ 2.4.1 |
| Linux | có | chưa có |
| File cài cho Windows | 205 MB | khoảng 98 MB |
| Bản chạy từ USB | Lite, 163 MB, không có Retouch | khoảng 107 MB, đủ bốn tab |
| Đăng nhập bằng mã thành viên | có | có, dùng chung mã |
| Chọn ổ đĩa để ảnh xem trước (cache) | có | chưa có, chỉ đặt được dung lượng tối đa |

## Nhận ảnh

| | 1.15.1 | 2.2 |
|---|---|---|
| Loại file mở được | JPG, RAW | JPG, RAW, PNG, TIFF, WebP |
| Chụp RAW + JPG | chọn hiện RAW, JPG hoặc cả hai | luôn hiện tấm JPG |
| Ingest từ thẻ nhớ, thư mục, máy chủ FTP | có | có |
| Live Ingest | có | có |
| Live Ingest: mỗi thư mục con một tab riêng | có | chưa có, các máy ảnh nằm chung một lưới |
| Máy ảnh gửi ảnh thẳng vào app qua Wi-Fi | có | có |
| Tethered Capture | có | có |
| Preset riêng cho từng máy ảnh | có | chưa có |

## Culling

| | 1.15.1 | 2.2 |
|---|---|---|
| Tag, Loại, sao, nhãn màu, stack, bộ sưu tập, caption | có | có |
| AI lọc: nét chủ thể, nét mặt, cháy sáng, trọn người, ảnh trùng | có | có |
| Loại hẳn ảnh nhắm mắt | có, thử nghiệm | có, bỏ qua người đang hét, cười to, cúi đầu |
| Nhận dạng cầu thủ, Khoảnh khắc | có | có |
| Trợ lý | có | có, cùng cách hiểu câu |
| Xem ảnh ở màn hình thứ hai | cửa sổ xem lớn (Space) đặt được sang màn hình khác | cửa sổ riêng luôn hiện ảnh đang chọn (Ctrl+F11) |
| Lấy cờ, sao, chỉnh màu của bản 1.x | | có |

## Develop

| | 1.15.1 | 2.2 |
|---|---|---|
| Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens, Transform, Effects, Calibration | có | có |
| FULL AUTO, AI Auto Tone, trắng da | có | có |
| Smart Denoise, phục hồi nét, Smart Deflicker, vùng cháy (AI) | có | có |
| AI chạy bằng card đồ hoạ | có, tự đo và chỉ bật khi nhanh hơn | chưa có |
| Masking với chủ thể, nền, da, răng, bầu trời; Nắn dáng | có | có |
| Khớp màu theo ảnh mẫu, Đồng bộ màu | có | có |
| Preset màu, bù màu theo máy | có | không có, dùng Khớp màu và Đồng bộ màu |
| Preset Lightroom kèm bảng màu | có | có |
| Photo Merge: HDR, Panorama | có | có |
| Snapshots | có | có |
| Auto màu (tự khớp màu, sáng về một đích đo sẵn) | có | có |
| History sau khi đóng app | còn đủ từng bước | còn đủ từng bước |

## Retouch và Export

| | 1.15.1 | 2.2 |
|---|---|---|
| Heal, Dodge & Burn, Portrait Volumes, làm trắng răng | có | có |
| JPEG, WebP, AVIF, PNG, TIFF 8 / 16 bit | có | có, AVIF chỉ có sRGB |
| Xuất nhiều preset một lượt, Watermark Editor nhiều logo, FTP | có | có |
| Mở bản đã chỉnh bằng app khác (Ctrl+Alt+E) | có | có |
| Chạy hàng loạt bằng dòng lệnh | có | chưa có |

## Chuyển từ bản 1.x sang bản 2

1. Mở thư mục ảnh ở bản 2. Lần đầu, app tự lấy phần đã làm ở bản 1.x và báo số ảnh đã lấy.
2. Sang theo ảnh: Tag, Loại, sao, nhãn màu, crop, mọi thanh chỉnh màu, Masking, Nắn dáng, Retouch, Snapshots, bộ sưu tập, stack, dấu đã xuất. Ảnh mà bộ lọc của 1.x đã loại thì sang thành cờ Loại.
3. Không sang: từng bước trong History, kết quả AI lọc (bấm Lọc lại ở bản 2), Preset màu.
4. Làm thêm ở bản 1.x sau đó thì vào menu ☰, chọn **Lấy lại cờ, sao, chỉnh màu từ bản 1.x**.

Bản 2 chỉ đọc sổ của bản 1.x, không sửa gì, nên bản 1.x vẫn mở thư mục đó như cũ.
