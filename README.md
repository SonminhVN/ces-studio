# CES Studio

Phần mềm cho Windows, macOS và Linux, làm trọn một buổi chụp sự kiện thể thao trong một cửa sổ: nhận ảnh từ thẻ nhớ, máy ảnh hoặc máy chủ FTP, lọc ảnh, chỉnh màu, khử nhiễu, retouch, xuất và gửi FTP. Đọc ảnh **JPG và RAW**. Làm cho Ban điều hành Thể thao Nhân văn CES, dùng cá nhân.

[**Tải bản mới nhất**](https://github.com/SonminhVN/ces-studio/releases/latest) · [Nhật ký thay đổi](CHANGELOG.md) · [So sánh 1.15 và 2](SO_SANH.md) · [Sách hướng dẫn](HUONG_DAN.md) · [Dùng thử trên trình duyệt](https://sonminhvn.github.io/ces-studio/)

## Chọn bản nào

### Windows: CES Studio 2 (mới)

| | Cài vào máy | Chạy từ USB |
|---|---|---|
| File | `CES_Studio_2_Setup_<phiên bản>.exe` | `CES_Studio_2_<phiên bản>_Portable.zip` |
| Cách dùng | Nhấp đúp để cài, không cần quyền Admin | Giải nén rồi chạy `CES Studio 2.exe` |
| Tab | Culling, Develop, Retouch, Export | như bản cài |
| Nơi lưu cài đặt | Trong máy | Thư mục `Du lieu` cạnh file chạy |

Viết lại toàn bộ bằng Rust, giao diện mới. Nằm riêng, không thay bản 1.x: hai bản dùng song song được. Mở thư mục đã làm ở bản 1.x thì cờ, sao, chỉnh màu tự sang theo. Mã nguồn và cách dựng: [app/README.md](app/README.md).

### macOS: CES Studio 2 (từ bản 2.4.1)

| Máy | File | Cách cài |
|---|---|---|
| Mac chip Apple (M1 trở lên) | `CES_Studio_2_<phiên bản>_macOS_AppleSilicon.dmg` | Mở file, kéo CES Studio 2 vào Applications |
| Mac chip Intel | `CES_Studio_2_<phiên bản>_macOS_Intel.dmg` | như trên |

Cần macOS 13 trở lên. Đủ bốn tab và mọi chức năng như bản Windows. App chưa có chữ ký của Apple nên lần đầu macOS sẽ chặn: mở app một lần, bấm **Done**, vào **System Settings → Privacy & Security**, kéo xuống cuối rồi bấm **Open Anyway** (macOS 13, 14: giữ **Control**, nhấp vào app, chọn **Open**). Mỗi bản chỉ phải làm một lần. Phím tắt: chỗ nào ghi Ctrl thì bấm **⌘**, Alt thì bấm **⌥**; riêng HDR và Panorama là **Control+H**, **Control+M**, vì ⌘H, ⌘M là phím ẩn và thu nhỏ của macOS.

### So nhanh 1.15 và 2

| | 1.15.1 | 2 |
|---|---|---|
| Mở app | 2,0 giây | 0,9 giây |
| Kéo thanh Exposure, mỗi khung hình | 97 ms | 59 ms |
| Sang ảnh kế trong Develop | 247 ms | 160 ms |
| FULL AUTO, mỗi ảnh | 0,65 giây | 0,71 giây |
| File cài cho Windows | 205 MB | 98 MB |
| macOS | có | có |
| Linux | có | chưa có |
| AI chạy bằng card đồ hoạ | có | chưa có |
| Preset màu, bù màu theo máy | có | thay bằng Khớp màu, Đồng bộ màu |

Đo trên máy Linux 4 nhân, ảnh 24 MP. Bảng đầy đủ, từng tính năng: [SO_SANH.md](SO_SANH.md).

### Windows: bản 1.x

File ở trang của [bản 1.15.1](https://github.com/SonminhVN/ces-studio/releases/tag/v1.15.1).

| | Bản đầy đủ | CES Studio Lite |
|---|---|---|
| File | `CES_Studio_Setup_<phiên bản>.exe` | `CES_Studio_Lite_<phiên bản>_Portable.zip` |
| Cách dùng | Nhấp đúp để cài, không cần quyền Admin | Giải nén vào USB hoặc ổ bất kỳ rồi chạy `CES Studio Lite.exe` |
| Tab | Culling, Develop, Retouch, Export | Culling, Develop, Export |
| Nơi lưu cài đặt | Thư mục cài trên máy | Cạnh file chạy, đi theo USB |

Cần Windows 10 hoặc 11, 64 bit, RAM từ 4 GB (nên có 8 GB trở lên). File chưa có chữ ký số nên Windows có thể hỏi: bấm **More info → Run anyway**. Cài đè bản mới lên bản cũ thì cài đặt, FTP, preset và logo được giữ nguyên.

### macOS, Linux: bản 1.x

File ở trang của [bản 1.15.1](https://github.com/SonminhVN/ces-studio/releases/tag/v1.15.1). Linux chưa có CES Studio 2.

| Máy | File | Cách cài |
|---|---|---|
| Mac chip Apple (M1 trở lên) | `CES_Studio_<phiên bản>_macOS_AppleSilicon.dmg` | Mở file, kéo CES Studio vào Applications |
| Mac chip Intel | `CES_Studio_<phiên bản>_macOS_Intel.dmg` | như trên |
| Ubuntu, Debian, Mint | `CES_Studio_<phiên bản>_Linux_amd64.deb` | Nhấp đúp để cài |
| Linux khác | `CES_Studio_<phiên bản>_Linux_x86_64.tar.xz` | Giải nén rồi chạy `CES Studio` |

Cần macOS 13 trở lên; Linux 64 bit từ Ubuntu 22.04, Debian 12 hoặc tương đương. Đủ bốn tab như bản đầy đủ trên Windows, xử lý ảnh bằng CPU.

App chưa có chữ ký của Apple nên lần đầu macOS sẽ chặn: mở app một lần, bấm **Done**, vào **System Settings → Privacy & Security**, kéo xuống cuối rồi bấm **Open Anyway** (macOS 13, 14: giữ **Control**, nhấp vào app, chọn **Open**). Chỉ làm một lần. Trên Mac, chỗ nào hướng dẫn ghi Ctrl thì bấm **⌘**, Alt thì bấm **⌥**.

### Mọi máy

Từ bản 1.7.0, mở app lần đầu cần nhập **mã thành viên** do người quản lý cấp.

Mới dùng lần đầu: bấm **Learn** ở đầu cột trái tab Culling để học trên ảnh demo. Rê chuột lên một công cụ rồi để yên để xem nó làm gì.

## Tính năng

### Culling: nhận ảnh và lọc ảnh

- **Mở thư mục** hàng nghìn ảnh: thông tin ảnh đọc bằng Rust, hình nhỏ và xem trước lấy từ JPG máy ảnh nhúng sẵn trong file, nên lật ảnh không phải chờ giải mã.
- **Ingest**: cắm thẻ nhớ là cửa sổ tự mở. Lấy ảnh từ thẻ, từ thư mục bất kỳ hoặc từ máy chủ FTP. Chia thư mục theo ngày, đổi tên và điền caption theo mẫu, ghi bản sao sang ổ khác, chỉ lấy ảnh đã khoá trong máy hoặc ảnh chưa nhập.
- **Máy ảnh gửi ảnh thẳng vào app** qua Wi-Fi: app tự làm máy chủ FTP, hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để nhập vào máy ảnh. Cùng mạng là ảnh chụp xong hiện trong lưới.
- **Nhận ảnh từ máy chủ FTP** lúc đang chụp: chọn thư mục trên máy chủ, ảnh mới tự tải về và hiện trong lưới. Không cần phần mềm FTP riêng.
- **Live Ingest** theo dõi thư mục nhận ảnh lúc đang chụp. Nhiều máy ảnh thì gộp theo giờ chụp hoặc mỗi máy một tab. Ảnh mới tự nhận preset hoặc AI Auto Tone, ảnh đang xem không bị nhảy.
- **Đánh dấu** bằng phím: Tag, Loại, 0–5 sao, nhãn màu, tự sang ảnh kế. Lọc lưới theo mọi dấu đó.
- **AI lọc ảnh**, chạy khi bạn cần nên mở thư mục không phải chờ: đo nét của chủ thể và khuôn mặt, nhận mắt nhắm, cháy sáng, ảnh trùng trong một loạt bấm máy, rồi xếp ảnh trùng thành stack với tấm tốt nhất nằm trên. Chỉ lọc theo tiêu chí bạn tích.
- **Khoảnh khắc** (bóng đá, futsal): AI nhận mỗi ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, đội hình, bên lề hay khán giả, xếp khoảnh khắc đẹp lên trước và chọn giúp N ảnh đủ cảnh.
- **Trợ lý**: hỏi bằng tiếng Việt, trợ lý chỉ đúng nút cần bấm hoặc làm thay ("tăng sáng 0.5", "loại ảnh mờ rồi full auto"), kể cả yêu cầu trọn gói ("lọc 100 tấm đẹp nhất, mỗi người 2, 3 tấm, hậu kỳ đẹp, da trắng, không cháy sáng"). Chạy trên máy, không gửi gì đi đâu.
- **FULL AUTO**: một nút cho các ảnh đang chọn. AI đo từng ảnh rồi tự khử nháy đèn, đặt tone, cân màu, làm trắng da nhẹ, khử nhiễu; bước nào ảnh không cần thì bỏ qua. Không tự xuất.
- **Quick Develop**: preset, AI Auto Tone, Auto của Color Mixer, Smart Denoise, Smart Deflicker cho cả loạt đang chọn.
- **Caption** chuẩn IPTC / XMP ghi vào file JPG hoặc ra `.xmp` cạnh ảnh RAW.
- **Quản lý file**: đổi tên hàng loạt có hoàn tác, chép hoặc chuyển thư mục, in, trình chiếu toàn màn hình, mở bằng app khác.
- **Photo Merge**: HDR, panorama, HDR panorama.

### Develop: chỉnh màu

- Đủ các panel quen thuộc: Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens Corrections, Transform, Effects, Calibration. Histogram và vectorscope xem song song.
- **AI Auto Tone** nhận ra loại cảnh, đo sáng theo da người, chỉnh các thanh khác trước khi nâng Exposure, giữ mặt và áo không cháy, tự đổi kiểu cho ảnh chân dung, và học theo cách bạn chỉnh ở những ảnh đã xuất.
- **Auto trắng da**: AI chỉ tìm da người, kéo về đường skin tone trên vectorscope rồi chỉnh thành da trắng hồng (kiểu Tự nhiên, Beauty, hoặc Trắng sáng). Quần áo, nền, ánh sáng giữ nguyên.
- **Smart Denoise**: một nút khử nhiễu ảnh ISO cao rồi phục hồi nét, có hai thanh để chỉnh mạnh nhẹ.
- **Phục hồi nét sau crop**: ảnh crop sâu được AI dựng lại cho nét ở cỡ gấp đôi, chỉnh được ngưỡng crop và độ mạnh.
- **Smart Deflicker**: dò và khử sọc, lệch màu do đèn LED nháy, rồi cân sáng đều trong từng ảnh (sân một góc sáng, một góc tối).
- **Đồng bộ màu**: đưa màu và độ sáng của cả loạt về giống ảnh đang xem, kể cả ảnh chụp ở góc khác.
- **Masking**: AI tự chọn **chủ thể** hoặc **nền** để chỉnh màu và ánh sáng riêng từng phần, chép được sang cả loạt. Thêm cọ, chuyển sắc, bầu trời, dải màu, dải sáng. Heal, Clone, Red Eye, Crop.
- **Nắn dáng**: AI nhận dáng từng người để gọn mặt, thon cằm, thon eo, dài chân..., chỉnh chung hoặc riêng từng người, kèm cọ nắn tay. Đường thẳng ở nền được giữ không cong.
- **Copy / Paste / Sync / Quick Sync** với cửa sổ chọn mục cần chép. Match Total Exposures đưa cả loạt về cùng độ sáng.
- **Chụp nối máy**: ảnh vừa chụp hiện ngay trong Develop, tự áp preset hoặc giống ảnh chụp trước. Cần phần mềm của hãng máy ảnh hoặc máy ảnh gửi qua FTP; app không bấm máy và không có live view.
- **Quick Collection** và bộ sưu tập để gom ảnh mà không đụng cờ, sao.
- **Preset**: đọc preset Lightroom (`.xmp`, `.lrtemplate`, `.dng`, `.zip`) kể cả bảng màu trong Profile; kèm 24 preset thể thao giấy phép mở.
- **Đồng nhất màu nhiều máy ảnh**: đo ảnh mẫu, bù màu riêng cho từng đời máy.

### Retouch

- Xoá mụn và khuyết điểm, Dodge & Burn làm đều da, nhấn khối khuôn mặt, làm trắng răng. Chạy cho một ảnh hoặc cả loạt lúc xuất.
- **Cọ tẩy** thủ công: tô để xoá sẹo, mụn, sợi tóc, hoặc tô để trả một chỗ về như lúc chưa retouch.

### Export

- JPEG, WebP, AVIF, PNG, TIFF 8 / 16 bit; sRGB, Adobe RGB, Display P3; giới hạn dung lượng; mẫu đặt tên.
- Xem trước đúng file sẽ xuất, xuất nhiều preset một lượt.
- **Watermark Editor**: kéo thả nhiều logo và chữ trên ảnh, xoay, lặp kín ảnh, logo riêng cho ảnh dọc và nền sáng. Gửi thẳng **FTP / FTPS**, đứt mạng thì tự gửi lại.

### Ảnh RAW

- Đọc bằng LibRaw: Canon (CR2, CR3), Nikon (NEF), Sony (ARW), Fujifilm (RAF), Panasonic (RW2), Olympus / OM System (ORF), Pentax (PEF), DNG và nhiều loại khác.
- Lưới và xem trước dùng JPG nhúng cho nhẹ; chỉnh và xuất dùng dữ liệu RAW thật, 16 bit.
- File RAW gốc không bao giờ bị ghi.

### Cài đặt

- 9 thẻ, xếp như Preferences của Lightroom: khởi động và âm báo, preset theo từng máy ảnh, mức tự động, app mở ngoài, quy tắc tên file, giao diện, GPU, màn hình thứ hai, mạng.
- GPU được đo thử ở lần chạy đầu và chỉ bật khi nhanh hơn CPU.
- Giới hạn RAM cho app theo từng máy; chọn thư mục cache và dung lượng tối đa.

## Phím hay dùng

| Phím | Việc |
|---|---|
| G / D, Ctrl+Alt+1 … 4 | Đổi tab |
| Space | Xem ảnh lớn |
| T, X, 0–5 | Tag, Loại, chấm sao |
| Ctrl+G | Ingest từ thẻ nhớ, thư mục, máy chủ FTP |
| Ctrl+M | Đổi tên ảnh (Culling) |
| Delete | Xoá ảnh đã bị loại (có hỏi) |
| B, Ctrl+B | Đưa vào Quick Collection, chỉ hiện Quick Collection |
| R | Crop |
| Ctrl+U | AI Auto Tone |
| Ctrl+Shift+C / V | Copy / Paste thiết lập |
| Ctrl+Alt+S | Quick Sync |
| Ctrl+Alt+M | Đồng bộ màu theo ảnh đang xem |
| Ctrl+T | Chụp nối máy (Develop) |
| Ctrl+Shift+E | Xuất ngay theo thiết lập lần trước |
| Ctrl+, | Cài đặt |
| F1 | Sách hướng dẫn |

## Dùng thử và báo lỗi

Gặp lỗi hoặc có góp ý, mở một mục mới ở [Issues](https://github.com/SonminhVN/ces-studio/issues) và ghi giúp: phiên bản app (menu **Help → Giới thiệu**), đang ở tab nào, bấm gì thì bị, kèm ảnh chụp màn hình. Mục Issues ai cũng xem được, nên đừng gửi `config.json` (có mật khẩu FTP) hay ảnh bạn không muốn công khai.

## Riêng tư

Mọi việc phân tích, AI, chỉnh và xuất đều chạy trên máy bạn. App chỉ ra mạng khi bạn gửi hoặc nhận FTP, tải preset ở mục Get more, và để kiểm tra mã thành viên (gửi mã, tên máy, mã máy đã băm, số phiên bản cho người quản lý; không gửi ảnh). Mật khẩu FTP lưu dạng chữ thường trong `config.json` trên máy, đừng chia sẻ file này.

## Phiên bản

| Bản | Điểm chính |
|---|---|
| **2.4.2** | Sửa lỗi: tiêu chí lọc được nhớ theo từng thư mục, đánh dấu khi đang hiện Chưa xem thì sang đúng ảnh kế tiếp |
| **2.4.1** | Có bản cho máy Mac, chip Apple và chip Intel; file xuất luôn đúng cỡ đã chọn dù máy ít RAM |
| **2.4.0** | AI Auto Tone, FULL AUTO có kiểu riêng cho ảnh chân dung: da sáng, vùng tối mở ra, lá cây dịu lại; mặt ngược sáng sáng thêm |
| **2.3.0** | Cọ tẩy thủ công ở Retouch, crop tự do, nút Lọc lại; AI Auto Tone hạn chế đẩy Exposure, giữ mặt và áo không cháy, chỉ học khi xuất ảnh; trắng da không tô môi lên khẩu trang |
| **2.2.2** | Sửa lỗi so sánh trước, sau: phóng to thì cả hai ảnh cùng phóng, cùng một chỗ, nét cả hai |
| **2.2.1** | Bỏ dòng giải thích sau AI Auto Tone |
| **2.2.0** | Develop, Retouch, Export trở lại bố cục, chức năng và phím tắt của bản 1.15.1; dải ảnh phía dưới sáng mọi ảnh đang chọn, to hơn 10 %; Export xem trước đúng file sẽ ra |
| **2.1.1** | Sửa lỗi FULL AUTO cả loạt đứng giữa chừng và Develop đen; lọc ảnh nhanh gấp 1,4 tới 3,4 lần tuỳ cỡ ảnh và tiêu chí, kết quả giữ nguyên |
| **2.1.0** | Cờ, sao, chỉnh màu làm ở bản 1.x tự sang bản 2; bảng so sánh hai bản |
| **2.0.1** | Sửa lỗi mất cờ, sao, chỉnh màu khi mở lại thư mục trên ổ chậm; màn hình khởi động như bản 1.x |
| **2.0.0** | Viết lại toàn bộ bằng Rust, giao diện mới, loại ảnh nhắm mắt, cửa sổ cho màn hình thứ hai, bản Portable đủ bốn tab (Windows) |
| **1.15.1** | Làm trắng răng nhận cả khuôn mặt quay nghiêng |
| **1.15.0** | Làm trắng răng ở tab Retouch và vùng Răng trong Masking |
| **1.14.0** | Lọc theo khoảnh khắc: AI nhận tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, khán giả; ưu tiên khoảnh khắc đẹp và chọn giúp một bộ ảnh đủ cảnh |
| **1.13.0** | Trợ lý hiểu yêu cầu trọn gói: nói một câu nhiều ý, xem kế hoạch, bấm một nút là lọc và chỉnh xong; lọc cầu thủ có giới hạn mỗi người mấy tấm |
| **1.12.2** | AI Auto Tone, FULL AUTO học được thật sự cách bạn chỉnh lại ảnh, mỗi loại cảnh một thói quen |
| **1.12.1** | AI Auto Tone, FULL AUTO cho sáng đều trong cùng một loạt chụp, không còn tấm sáng tấm tối |
| **1.12.0** | Trợ lý sói: hỏi cách dùng, chỉ đúng nút, làm thay theo lệnh; chạy ngay trên máy |
| **1.11.1** | Hết viền sáng quanh người sau FULL AUTO; FULL AUTO làm luôn Auto của Color Mixer và trắng da nhẹ; lọc được ảnh cắt đầu, cắt chân; ảnh RAW xem ở Culling giống hệt bản xuất; đo nét người chính xác hơn, không bị nền nét đánh lừa |
| **1.11.0** | Live Ingest tự FULL AUTO, tự Trắng da cho ảnh vừa vào; chỉnh da ngay ở Culling; không còn tự xuất ảnh; phân tích ảnh và FULL AUTO cả thư mục nhanh gấp đôi; bấm Xuất là xuất ngay; thêm phần AI chạy GPU; Vùng cháy (AI): dựng lại chỗ cháy sáng của ảnh JPG |
| **1.10.0** | Nhận dạng cầu thủ: mỗi người một stack, chọn giúp 50, 100, 200 ảnh đẹp nhất; Trắng da giữ nguyên hình xăm |
| **1.9.2** | Trắng da nhận cả chân và giữ sắc môi; bấm Auto Tone với ảnh ngược sáng không còn chờ 5 giây; vòng dò Auto Tone viết lại bằng Rust |
| **1.9.1** | Có bản macOS và Linux; màn hình khởi động bằng ảnh hoạt động của CES |
| **1.9.0** | Phục hồi nét sau crop bằng AI, Smart Denoise nhanh hơn nhiều, AI Auto Tone đo sáng theo da, các nút Auto học màu sân cỏ đêm |
| **1.8.1** | App vừa màn hình laptop nhỏ hoặc để Windows phóng 125 – 150 %, không còn tràn bên phải |
| **1.8.0** | Viết tiếp bằng Rust: khử viền tím, hạt phim, khử nhiễu, Auto trắng da nhanh hơn 1,5 – 6 lần |
| **1.7.0** | Đăng nhập bằng mã thành viên; Watermark Editor kéo thả nhiều logo, xoay, lặp kín ảnh |
| **1.6.0** | FULL AUTO, Auto trắng da, máy ảnh gửi ảnh thẳng vào app qua Wi-Fi, Smart Denoise đỡ bệt màu |
| **1.5.1** | Chỉnh thanh kéo bằng bàn phím và con lăn mượt hơn; ảnh gốc máy Sony không còn bị báo nhầm là cắt dở |
| **1.5.0** | Nắn dáng trong Masking: bóp mặt, chỉnh form từng người bằng thanh kéo, cọ nắn tay |
| **1.4.2** | Smart Denoise nhanh gấp hơn 4 lần khi chạy bằng CPU, không làm giật lúc đang chỉnh ảnh, có ô xuất bỏ qua Smart Denoise |
| **1.4.1** | Chạy mượt trên máy yếu: Develop, Masking, histogram và Auto Tone viết tiếp bằng Rust, Culling và Develop mở ảnh nhanh gấp đôi, ảnh nhỏ đổi theo thông số đã chỉnh |
| **1.4.0** | Masking chủ thể / nền, cân sáng đều, đồng bộ màu cả loạt, cột thanh kéo rộng, mở thư mục nhẹ hơn hẳn |
| **1.3.3** | Hết lỗi tràn bộ nhớ khi xuất nhiều ảnh, chạy được trên máy 4 GB RAM, chọn giới hạn RAM và nơi đặt cache |
| **1.3.2** | Ingest lấy ảnh thẳng từ máy chủ FTP, chọn thư mục trên cây |
| **1.3.1** | AI Auto Tone nhanh gần 3 lần, phân tích nhanh hơn, dò mặt chạy được bằng GPU |
| **1.3.0** | Ingest tự nhận thẻ nhớ, nhận ảnh từ máy chủ FTP, chụp nối máy, menu riêng cho Develop, cửa sổ Cài đặt 9 thẻ |
| **1.2.0** | Ảnh RAW, bản Lite chạy từ USB, giao diện Culling mới, tab Edit và mở thư mục nhanh hơn nhờ Rust |
| **1.1.0** | Vectorscope, xoá ảnh loại, Quick Sync chọn mục, AI Auto Tone đo toàn khung, tên CES Studio |
| **1.0.1** | Smart Denoise, Smart Deflicker, tab Export, Learn, preset Lightroom |
| **1.0** | Bản đầu tiên: Culling, Develop, Edit, Retouch, Export |

Chi tiết từng bản: [CHANGELOG.md](CHANGELOG.md).

## Dành cho người sửa mã nguồn

Cần Python 3.11 – 3.13. Rust không bắt buộc: thiếu thì app dùng bản numpy, chậm hơn.

```bash
pip install -r requirements.txt
```

```bash
python tools/build_native.py
```

```bash
python run_gui.py
```

Kiểm tra nhanh sau khi sửa code:

```bash
python tools/kiem_tra_nhanh.py
```

Cấu trúc mã nguồn: [KIEN_TRUC.md](KIEN_TRUC.md).

### Ra bản mới

1. Ghi thay đổi vào đầu [CHANGELOG.md](CHANGELOG.md). Phần của phiên bản mới nhất trở thành ghi chú ở mục Releases.
2. Đổi số phiên bản. Sửa lỗi thì tăng số cuối (1.2.0 → 1.2.1):

   ```bash
   python tools/doi_phien_ban.py sua
   ```

   Có tính năng mới thì tăng số giữa (1.2.1 → 1.3.0):

   ```bash
   python tools/doi_phien_ban.py tinh-nang
   ```

3. Đẩy lên nhánh `main`. GitHub Actions tự đóng gói bản Windows, macOS, Linux, chạy thử từng bản rồi đăng ở mục Releases. Muốn dựng thử mà không đăng thì đẩy lên nhánh `thu/...`. Có thể chạy tay ở **Actions → Build installer → Run workflow**.

Đóng gói trên máy của bạn: Windows nhấp đúp `Dong_Goi_EXE.bat`; macOS, Linux chạy `python tools/dong_goi_mac_linux.py`.

`config.json` trong kho này là bản mẫu. App ghi mật khẩu FTP vào `config.json` trên máy bạn, nên đừng đẩy bản đang dùng lên đây.

## Giấy phép thành phần

Thư viện, mô hình AI và preset đi kèm có giấy phép riêng, liệt kê ở [giay_phep.txt](autoedit/assets/giay_phep.txt) và [models/README.txt](autoedit/models/README.txt).
