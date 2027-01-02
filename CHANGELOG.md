# Nhật ký thay đổi

Quy ước đánh số: số giữa tăng khi có tính năng mới, số cuối tăng khi sửa lỗi. File cài đặt của mọi bản nằm ở [Releases](https://github.com/SonminhVN/ces-studio/releases).

## 2.4.2 (02/01/2027)

### Sửa lỗi

- **Tiêu chí lọc được nhớ theo từng thư mục.** Trước đây đóng app rồi mở lại thì các ô tích ở mục Lọc tự động về mặc định, nên một số ảnh đã bị loại (nhắm mắt, trùng, ngoài số ảnh muốn lấy...) quay về Chưa xem. Nay mở lại thư mục nào thì ô tích, kết quả lọc và stack theo cầu thủ của thư mục đó y như lúc đóng. Thư mục chưa lọc lần nào dùng các ô tích gần nhất.
- **Đang hiện Chưa xem mà đánh dấu thì sang đúng ảnh kế tiếp.** Trước đây bấm `T`, `X` khi xem ảnh lớn là nhảy về ảnh đầu danh sách. Các bộ lọc khác (Đã Tag, sao, nhãn màu) và phím mũi tên cũng vậy.
- Hình sói ở màn hình chào và trong khung trợ lý hiện đúng cỡ, không còn bị bóp nhỏ. Ô "Thư mục vừa mở" ở cột trái không còn bị cắt chữ.

## 2.4.1 (02/01/2027)

### Có bản cho máy Mac

- **CES Studio 2 chạy trên macOS 13 trở lên**, một file cho chip Apple (M1 trở lên), một file cho chip Intel. Đủ Culling, Develop, Retouch, Export, AI, FTP, đăng nhập bằng cùng mã thành viên.
- Phím tắt dùng **⌘** thay Ctrl, **⌥** thay Alt. ⌘H ẩn app và ⌘M thu nhỏ như mọi app trên Mac; HDR là Control+H, Panorama và Đổi tên ảnh là Control+M.
- Ảnh xoá trong app vào Thùng rác của macOS, kể cả ảnh nằm trên ổ ngoài.
- Mở thư mục đã làm bằng bản 1.x trên máy Mac thì cờ, sao, chỉnh màu tự sang theo.

### Sửa lỗi (mọi máy)

- **File xuất luôn đúng cỡ đã chọn.** Trước đây khi máy còn ít RAM trống (ảnh 24 MP: dưới khoảng 2,5 GB), app lẳng lặng xuất nhỏ hơn cỡ đã chọn. Nay ít RAM thì app làm ít ảnh cùng lúc hơn, cỡ giữ nguyên.

## 2.4.0 (29/12/2026)

### AI Auto Tone, FULL AUTO

- **Có kiểu riêng cho ảnh chân dung.** App tự nhận ra ảnh chụp mẫu, ảnh cưới, chân dung rồi chỉnh theo cách người làm hậu kỳ chân dung hay làm: da sáng hơn và bớt đậm, vùng tối mở ra, Contrast, Clarity và Saturation hơi âm, nền trắng giữ trắng. FULL AUTO làm lá cây dịu lại để da là chỗ nổi nhất, màu áo giữ nguyên. Các con số rút từ một [video hướng dẫn hậu kỳ](https://youtu.be/t-3gAjCn6jo).
- Ảnh thể thao, ảnh đông người vẫn chỉnh như bản 2.3.0.
- **Mặt ngược sáng được nâng thêm** bằng Shadows khi các cách khác chưa đủ, không đẩy Exposure.

## 2.3.0 (29/12/2026)

### Tính năng mới

- **Retouch: thêm mục Cọ tẩy.** **Tẩy vết** (`Q`): tô lên sẹo, mụn, sợi tóc, app vá bằng phần ảnh lành gần đó, giữ vân da và ánh sáng. **Trả về gốc** (`Shift+Q`): tô lên chỗ không muốn retouch. Giữ `Alt` để đổi tạm sang kiểu kia, `[` `]` hoặc lăn chuột đổi cỡ cọ. Áp vào ảnh xuất, hoàn tác được từng nét.
- **Crop tự do.** Kéo góc, cạnh không còn bị khoá tỉ lệ; giữ `Shift` thì giữ tỉ lệ. Kéo thẳng trong ảnh, hoặc `Ctrl` + kéo khi đã có khung, để vẽ khung mới. Muốn đúng tỉ lệ thì chọn ở Aspect hoặc bấm ổ khoá, ảnh sau dùng tiếp tỉ lệ đó. Chỗ nắm ở góc, cạnh rộng hơn.
- **Culling: nút Lọc lại.** Lọc lại từ đầu theo tiêu chí đang đặt, có kết quả ngay vì dùng lại điểm AI đã chấm. Ảnh đã Tag, đã loại bằng tay được giữ nguyên, hoặc tick để lọc lại cả các ảnh đó. Đổi ý thì bấm Trả lại đánh dấu cũ.
- Đang cầm công cụ mà phóng to: giữ nút giữa của chuột rồi kéo để dời ảnh.

### AI Auto Tone, FULL AUTO

- **Chỉnh các thanh khác trước, còn thiếu sáng mới nâng Exposure**, và nâng vừa phải. Đo trên 132 ảnh: Exposure trung bình từ +0,23 xuống +0,09, độ sáng khuôn mặt gần như cũ.
- **Giữ mặt và áo của người chính không cháy**, xét từng kênh màu nên áo vàng, áo đỏ không bị bệt. Cũng 132 ảnh đó: số ảnh có áo cháy thêm hơn 5 % giảm từ 31 xuống 5.
- **Chỉ học thói quen khi bạn xuất ảnh.** Kéo thử, chuyển ảnh, bỏ chỉnh đều không tính. Cách đo sáng đã khác nên các mẫu học trước đây được bỏ, app học lại từ đầu.

### Sửa lỗi

- **Trắng da không còn tô môi lên khẩu trang.** Miệng bị khẩu trang, bàn tay hay vật gì che thì app để nguyên chỗ đó.
- **Ảnh có người đeo khẩu trang trắng không còn bị kéo tối.** Trước đây AI Auto Tone đo cả khẩu trang như da mặt nên tưởng ảnh đã quá sáng.

## 2.2.2 (26/12/2026)

### Sửa lỗi

- **So sánh trước, sau ở Develop và Retouch: phóng to thì cả hai ảnh cùng phóng, cùng một chỗ.** Trước đây hai ảnh ghép thành một tấm nên phóng vào đâu chỉ còn thấy ảnh bên đó. Bấm, kéo, `Ctrl` + lăn chuột, phím `Z`, ô Zoom và Navigator đều chạy cho cả hai ảnh. Kiểu chia đôi thì vạch chia luôn ở giữa khung, phóng tới đâu cũng thấy đủ hai bên.
- Ở 100 % ảnh trước cũng nét như ảnh sau, kể cả khi bấm `\` để xem ảnh gốc.
- Ảnh lớn nằm trong khung nhỏ phóng được tới đủ 100 % và hơn nữa, đúng chỗ bấm.

## 2.2.1 (26/12/2026)

- Bỏ dòng giải thích hiện ra sau khi chạy AI Auto Tone.

## 2.2.0 (26/12/2026)

### Develop, Retouch, Export trở lại như bản 1.15.1

- **Develop đúng bố cục cũ.** Thanh menu File, Edit, Develop, Photo, Settings, Tools, View, Window, Help ở trên cùng. Cột phải cao hết cửa sổ: Histogram, Vectorscope, dải công cụ, FULL AUTO, rồi Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens Corrections, Transform, Effects, Calibration; dưới cùng là Auto Sync, Sync, Reset. Dưới ảnh là thanh Loupe, Trước / Sau, cờ, sao, Zoom. Kéo mép để đổi bề rộng hai cột.
- **Phím tắt Develop, Retouch, Export khớp bản 1.15.1.** Khác bản 2.1: `Ctrl+Y` ở Develop lại là chép, chuyển ảnh (làm lại là `Ctrl+Shift+Z`); `Esc` đóng công cụ, không rời Develop; `Ctrl+Alt+S` là Quick Sync, `Ctrl+Alt+V` dán thiết lập ảnh vừa chỉnh; `Alt` + chữ gạch chân mở menu.
- **Đang chọn nhiều ảnh** thì cờ, sao, FULL AUTO, AI Auto Tone, preset, dán, Reset áp cho tất cả ảnh đó. Thanh kéo chỉ áp cho ảnh đang xem, trừ khi bật Auto Sync.
- **Trở lại từ bản 1.15.1:** Auto màu (Mặc định, Sân cỏ đêm); kéo ngang trên Histogram để chỉnh sáng tối; ba tay nắm chia vùng của Tone Curve; ba vòng màu của Color Grading; so trước sau kiểu chia đôi; Solo Mode; menu chuột phải của Preset và Snapshot; tự áp preset cho ảnh mới; dòng giải thích sau AI Auto Tone; xem thử crop Thường hoặc AI.
- **History còn đủ từng bước** sau khi đóng mở lại app.

### Dải ảnh phía dưới

- **Mọi ảnh đang chọn đều sáng lên**, ở cả Develop, Retouch và Export. `Ctrl` + bấm, `Shift` + bấm, `Shift` + mũi tên, `Ctrl+A` đều thấy ngay trên dải; phía trên dải ghi số ảnh đang chọn.
- Ảnh to hơn 10 %. Kéo mép trên để phóng to nữa, nhấp đúp mép để về cỡ ban đầu.
- Cuộn được hết thư mục. Mỗi ô hiện cờ, sao, nhãn màu, dấu đã chỉnh, đã crop.

### Export

- Hình bên phải là **đúng ảnh sẽ xuất**: đủ crop, màu, làm nét, logo. Bấm vào để xem 100 % của file thật.
- Biết trước dung lượng mỗi ảnh, cả lượt, và chỗ trống của ổ đĩa. **Dựng thử** cho dung lượng chính xác.
- Nút **Dừng** khi đang xuất. Bỏ qua Smart Denoise cho riêng lần xuất. Chọn có áp chỉnh màu, Smart Denoise, crop hay không.
- **Retouch khi xuất** có nút Cài đặt: mở tab Retouch để đặt mức riêng cho lần xuất, ảnh thật không bị đổi.
- Upload FTP ngay sau khi xuất; hệ màu "Như ảnh gốc"; TIFF nén LZW, ZIP hoặc không nén; tích "Ctrl+Shift+E mở tab này". Mục đang gập hiện tóm tắt thiết lập.

## 2.1.1 (26/12/2026)

### Sửa lỗi

- **FULL AUTO cả loạt đứng giữa chừng, Develop đen màn hình.** Smart Denoise chạy ở nền tạm nghỉ để nhường việc khác, nhưng lại giữ hết các nhân tính toán trong lúc nghỉ, nên FULL AUTO, khung ảnh Develop và xuất ảnh chờ mãi không tới lượt. Nay việc nền có nhóm luồng riêng. Đã chạy trọn 433 ảnh, vừa chạy vừa mở Develop.
- **Xuất ảnh đứng giữa chừng** khi Smart Denoise đang chạy nền: hai việc chờ lượt của nhau. Nay việc nền làm nốt ảnh dở rồi nhường.
- Một ảnh dựng hỏng không còn làm Develop đen cho tới khi mở lại app.

### Nhanh hơn

**Lọc ảnh nhanh hơn, kết quả giữ nguyên từng con số.** Đo trên máy 4 nhân, không có card đồ hoạ:

| Mỗi ảnh mất | 2.1.0 | 2.1.1 | |
|---|---|---|---|
| Ảnh 6 MP, lọc thường | 131 ms | 50 ms | nhanh gấp 2,6 lần |
| Ảnh 6 MP, có xem mắt | 212 ms | 63 ms | nhanh gấp 3,4 lần |
| Ảnh 24 MP, lọc thường | 133 ms | 94 ms | nhanh gấp 1,4 lần |
| Ảnh 24 MP, có xem mắt | 253 ms | 111 ms | nhanh gấp 2,3 lần |

App xem mắt khi bạn tích *Trùng, giữ tấm đẹp* hoặc loại theo mắt nhắm.

- Khuôn mặt nhỏ được đo nét trên đúng ô quanh mặt, không dựng cả bản ảnh lớn nữa.
- Xem mắt làm luôn trong lượt chấm, khỏi mở lại file và dò mặt lần hai.
- Lần lọc đầu sau khi mở app bớt chờ: các mô hình AI được mở cùng lúc.

## 2.1.0 (26/12/2026)

### Mới

- **Cờ, sao, chỉnh màu làm ở bản 1.x tự sang bản 2.** Mở thư mục ảnh lần đầu ở bản này, app đọc sổ của bản 1.x và báo số ảnh đã lấy.
  - Sang theo từng ảnh: Tag, Loại, sao, nhãn màu, crop, mọi thanh chỉnh màu, Masking, Nắn dáng, Retouch, Snapshots, bộ sưu tập, stack, dấu đã xuất. Bảng màu của preset Lightroom dùng ở bản 1.x cũng được lấy sang.
  - Ảnh nào đã làm gì đó ở bản 2 thì giữ nguyên phần của bản 2.
  - Làm thêm ở bản 1.x sau đó: menu ☰ → **Lấy lại cờ, sao, chỉnh màu từ bản 1.x**.
  - Chụp RAW + JPG: bản 1.x hiện tấm RAW, bản này hiện tấm JPG; phần làm trên tấm RAW chuyển sang tấm JPG cùng tên.
  - Không sang: từng bước trong History, kết quả AI lọc (bấm Lọc lại), Preset màu. App báo số ảnh dùng Preset màu để bạn xem lại.
  - Sổ của bản 1.x chỉ được đọc, không bị sửa.
- **Bảng so sánh bản 1.15 và bản 2**: tốc độ đo thật và từng tính năng, ở [SO_SANH.md](https://github.com/SonminhVN/ces-studio/blob/main/SO_SANH.md).

### Sửa lỗi

- **Tự lưu cả khi app đang bận**: lúc làm ảnh nhỏ cho thư mục lớn, app chờ xong hết mới ghi cờ, sao. Nay ghi mỗi 5 giây, nên máy tắt đột ngột cũng không mất phần vừa chấm.

## 2.0.1 (26/12/2026)

Ai đang dùng 2.0.0 nên cài bản này ngay.

- **Sửa lỗi mất cờ, sao, chỉnh màu**: mở lại một thư mục nằm trên ổ chậm (ổ mạng, thẻ nhớ, thư mục rất nhiều ảnh) thì sổ công việc của thư mục đó có thể bị ghi đè bằng sổ trống. Nay app đọc xong thư mục mới được ghi sổ.
- **Ổ mạng đứt, thẻ rút ra giữa chừng**: ảnh nào lần này không thấy thì cờ, sao, chỉnh màu của nó vẫn được giữ, ảnh trở lại là có đủ.
- **Màn hình khởi động** trở về như các bản 1.x: một tấm nhỏ bo góc giữa màn hình máy, app dựng xong ở phía sau rồi mới hiện giao diện.
- Đổi tên, xuất theo mẫu `{ten}` giữ đủ dấu `_` ở đầu tên gốc.

## 2.0.0 (26/12/2026)

CES Studio viết lại toàn bộ bằng Rust, từ lõi chỉnh ảnh, AI tới giao diện. Bản này nằm riêng, không thay bản 1.x: hai bản dùng song song được.

### Mới

- **Giao diện mới** cho cả bốn tab. Culling: cột trái là thao tác nhanh, FULL AUTO và lọc; trên lưới chọn nhóm ảnh, dưới lưới gắn cờ, sao, nhãn. Menu ☰ gom mọi việc nhập, xuất; bấm ☆ để đưa việc hay dùng ra ngoài. Phím tắt giữ như bản 1.x.
- **Nhẹ hơn**: file cài 98 MB, bằng một nửa bản 1.x, không kèm Python hay Qt.
- **Nhắm mắt**: tiêu chí loại hẳn ảnh nhắm mắt không còn là bản thử nghiệm. Người đang hét, cười to, cúi đầu thì không tính.
- **Cửa sổ xem ảnh cho màn hình thứ hai** (Ctrl+F11): luôn hiện ảnh đang chọn.
- **Sách hướng dẫn mới** (F1), tìm được theo từ khoá; **Learn** với sáu bài đi qua từng công cụ.
- **Bản Portable** chạy từ USB nay đủ cả bốn tab.

### Mang từ bản 1.x sang

Ingest từ thẻ nhớ, thư mục, máy chủ FTP; Live Ingest; máy ảnh gửi thẳng qua Wi-Fi; Tethered Capture; lọc AI, nhận dạng cầu thủ, khoảnh khắc, ảnh trùng; FULL AUTO, AI Auto Tone, trắng da, Smart Denoise, phục hồi nét, Smart Deflicker, vùng cháy sáng; đủ các mục của Develop, Masking, Nắn dáng, Photo Merge, preset Lightroom, Get more, Khớp màu, Đồng bộ màu, Vectorscope; Retouch; Export với Watermark Editor nhiều logo, FTP; trợ lý; caption; in, trình chiếu; đọc RAW.

### Khác bản 1.x

- *Preset màu* và *Hiệu chỉnh màu theo máy* được thay bằng **Khớp màu theo ảnh mẫu** (tạo hồ sơ màu từ ảnh bạn ưng) và **Đồng bộ màu**.
- AI chạy bằng CPU, chưa dùng card đồ hoạ. Máy có card mạnh thì Smart Denoise ở bản 1.x có thể nhanh hơn.
- Cờ, sao, chỉnh màu đã làm ở bản 1.x chưa tự chuyển sang (có từ 2.1.0).
- Chưa có bản macOS và Linux; các máy đó dùng tiếp bản 1.15.1.
- Ảnh RAW mới thử trên file mẫu tự dựng, chưa thử hết file thật của từng máy ảnh. Gặp file không mở được hoặc màu lạ, nhờ báo ở [Issues](https://github.com/SonminhVN/ces-studio/issues).

## 1.15.1 (26/12/2026)

### Sửa lỗi

- **Làm trắng răng nay nhận cả khuôn mặt quay nghiêng.** Trước đây app dựa vào 478 điểm mốc trên mặt; mặt nghiêng gần 90 độ thì không đặt được mốc nên bị bỏ qua, dù răng thấy rõ. Nay những khuôn mặt đó có một mô hình nhỏ riêng (234 KB, tự dạy từ ảnh của ban) khoanh răng quanh miệng. Áp dụng cho cả tab Retouch và vùng *Răng* trong Masking.
  - Thử trên 93 khuôn mặt nghiêng, khuất mà mô hình chưa từng thấy: nhận 6 trên 7 người thấy răng; 2 trên 86 người còn lại bị nhận nhầm.
  - Mặt nghiêng vẫn chưa làm được Heal, Dodge & Burn, Portrait Volumes, vì các mục đó cần đủ mốc mặt.
- **Xoay ảnh không còn viền xám mảnh ở mép.** Khi xoay thẳng hoặc bật Constrain, app phóng ảnh vừa đủ để che chỗ trống nhưng hụt chừng một điểm ảnh.

### Bên trong

- Phần dựng ảnh bằng Rust gọn hơn và nhanh hơn: phép làm mượt của Highlights, Shadows không còn cộng lại cả ô cho từng dòng. Kết quả không đổi. Bỏ vài hàm không còn ai dùng.

## 1.15.0 (25/12/2026)

### Tính năng mới

- **Làm trắng răng** (tab Retouch): AI tìm răng của từng người đang cười, bớt ngả vàng và làm sáng, có hai thanh *Cường độ* và *Độ sáng*. Môi, lợi, lưỡi, kẽ răng giữ nguyên. Ảnh ám vàng thì răng trắng theo ánh đèn, không hoá xanh.
  - Áp cho cả loạt bằng Sync, hoặc tích *Làm trắng răng* ở tab Export, mục Retouch.
  - Mức có sẵn *Chân dung* và *Kỹ (beauty)* nay làm trắng răng luôn; *Tự nhiên* và *Ảnh thể thao* thì không.
- **Tab Retouch làm tới 40 khuôn mặt trong một ảnh** (trước đây chỉ 12 mặt lớn nhất), nên ảnh tập thể không còn người được làm, người không.
- **Masking có thêm vùng *Răng***, cạnh Chủ thể, Nền, Da.
- **Trợ lý** hiểu "làm trắng răng", "răng vàng quá", "tạo mask răng", và nhận ý này trong yêu cầu trọn gói.
- Đo trên 229 miệng đang hé trong ảnh của ban: app nhận 145 miệng thấy răng. Các miệng còn lại phần lớn là môi khép hoặc mặt nhoè; vài miệng răng quá nhỏ hay khuất bóng bị bỏ sót, vì app thà bỏ sót còn hơn quét trắng lên môi.

## 1.14.0 (25/12/2026)

### Tính năng mới

- **Culling → Lọc hỗ trợ có mục *Khoảnh khắc*** (bóng đá, futsal; mặc định tắt). AI học từ hai album futsal của giải để nhận mỗi ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, đội hình, bên lề, khán giả hay không có bóng.
  - Trong các tấm nét ngang nhau (ảnh trùng, ảnh của một cầu thủ), tấm có khoảnh khắc đẹp hơn được xếp trước. Bản trước chỉ xét người đang cười, hét.
  - **Chỉ lấy N ảnh**: app chọn một bộ đủ cảnh theo tỉ lệ của album mẫu, mỗi pha một tấm trước.
  - Bấm số ảnh cạnh mỗi loại để chỉ xem loại đó trên lưới; bỏ tích loại không cần để Chạy lọc loại ra.
  - Bộ ảnh không phải bóng đá thì app tự nhận ra và chỉ xét biểu cảm.
- **Trợ lý** hiểu "lọc khoảnh khắc đẹp", "chọn 50 pha bóng", "cho xem ảnh thủ môn", "ảnh nào ăn mừng".

### Độ chính xác

- Thử bằng cách để riêng cả một trận ra ngoài lúc dạy, ở bốn trận: tách pha hành động với ảnh đứng yên đạt AUC 0,98, 0,97, 1,00 và 0,81 (trận cuối là ảnh gốc sân đêm, nhiều pha ở xa). Gọi đúng tên từng loại trong tám loại: 58 %, 69 %, 60 % và 43 %.
- Ô *Ưu tiên khoảnh khắc* trong mục Cầu thủ chuyển sang mục này; ai đang tích thì vẫn được tích.

## 1.13.0 (25/12/2026)

### Tính năng mới

- **Trợ lý hiểu yêu cầu trọn gói.** Trước đây một câu nhiều ý làm nó rối, trả lời bằng một đoạn hướng dẫn chẳng liên quan. Nay cứ nói cả yêu cầu, ví dụ "lọc ra 100 tấm ổn nhất, mỗi nhân vật 2, 3 tấm, khoảnh khắc đẹp, hậu kỳ đẹp, không cháy sáng, da trắng".
  - Trợ lý bắt từng ý, viết lại thành kế hoạch đánh số cho bạn xem, bấm **Làm luôn** là chạy hết: lọc, chọn ảnh, FULL AUTO, trắng da, soi cháy sáng.
  - Chưa đúng ý thì nói thêm: "50 tấm thôi", "mỗi người 2 tấm", "không cần trắng da". Chỉ ý đó đổi, phần còn lại giữ.
  - Xong thì lưới hiện đúng những ảnh đã chọn, có nút Hoàn tác, Gắn Tag, Xuất. Xuất vẫn phải bấm xác nhận.
  - Câu dài mà không thành kế hoạch được thì trợ lý đưa ra các việc nó bắt được cho bạn chọn, không trích sách bừa nữa.
- **Trợ lý hiểu cách nói đời thường**: "mặt tối thui", "cỏ như cỏ khô", "chụp liên thanh trùng quá trời", "ảnh xuất ra mờ". Dạy thêm hơn 330 mẫu câu than phiền, nói vòng, nói lóng.
  - Đo trên 52 câu chưa từng thấy: đúng ngay từ 22 lên 36 câu, ý đúng nằm trong ba gợi ý đầu từ 28 lên 47 câu, không có câu nào chắc mà sai. Các câu trượt đã được dạy thêm sau khi đo.
  - Không đủ chắc thì trợ lý đưa ba việc gần nhất cho bạn chọn; chọn rồi thì lần sau nó nhớ.
- **Culling → Lọc ảnh cầu thủ có thêm *Mỗi người*** (tối đa mấy tấm) và ***Ưu tiên khoảnh khắc*** (tấm đang cười, hét, ăn mừng được xếp trước trong các tấm nét ngang nhau).
- **Soi cháy sáng sau khi chỉnh** (qua trợ lý): tấm nào sau khi chỉnh cháy thêm so với ảnh gốc thì hạ Highlights, Whites, sau cùng mới tới Exposure, vừa đủ để hết.

### Sửa lỗi

- Tab Retouch, ô *Gồm cả tai và cổ*: hai người đứng sát nhau không còn vệt mờ trên má, cổ.
- Khung trợ lý luôn cuộn tới lời nhắn mới nhất.

## 1.12.2 (25/12/2026)

### Sửa lỗi

- **AI Auto Tone, FULL AUTO học theo cách bạn chỉnh lại ảnh: trước đây có ghi mà gần như không áp được.** Rà lại toàn bộ, thấy và sửa sáu chỗ:
  - Phần học được cộng vào *đích độ sáng*, rồi bị các luật thêm về sau (trần sáng khi đo theo da, không hạ nền, giới hạn cháy) lấn mất. Thử 26 ảnh thì 22 ảnh không đổi gì. Nay cộng thẳng vào thanh kéo, ở bước cuối cùng.
  - Bạn giữ nguyên kết quả đã cộng thì app hiểu là "không cần cộng", nên dù áp được cũng chỉ học tới một nửa rồi đứng lại. Nay hiểu là xác nhận.
  - Chỉ nút AI Auto Tone trong Develop mới học. Nay FULL AUTO, AI Auto ở Culling và Live Ingest đều học, kể cả chỉnh lại vào hôm sau.
  - Phần "ưu tiên ảnh cùng loại cảnh" so quá khắt khe nên không bao giờ chạy. Nay mỗi loại cảnh có thói quen riêng: chỉnh 200 ảnh ban ngày không xoá mất thói quen ở sân đêm.
  - Áp preset, Undo, Reset, dán thiết lập ngay sau khi chạy AI bị tính nhầm là gu của bạn. Nay chỉ tính những lần bạn tự kéo thanh.
  - File ghi nhớ bị hỏng hoặc đang bị khoá thì lần ghi sau đè mất. Nay file hỏng được cất riêng, file đang bị khoá thì không đụng vào.
  - Đo lại bằng "người dùng ảo" luôn chỉnh một kiểu: AI theo được 0 % ở bản 1.12.1, nay 55 tới 66 % sau 4 ảnh, 85 tới 96 % sau 18 ảnh.
  - Dòng chữ dưới nút ghi rõ đã cộng bao nhiêu ở thanh nào. File ghi nhớ nhỏ đi 5 lần, nên học nhiều cũng không làm Auto chậm.
  - Các mẫu học trước bản này được để riêng, không dùng, vì chúng so với cách đo sáng cũ. Máy chưa dạy AI bao giờ thì kết quả y như 1.12.1.

## 1.12.1 (25/12/2026)

### Sửa lỗi

- **AI Auto Tone, FULL AUTO sáng đều trong cùng một loạt chụp.** App đo sáng theo khuôn mặt; giữa hai tấm chụp liền nhau người ta quay đầu, một tấm thấy mặt tấm kia không, nên trước đây có tấm sáng tấm tối dù ảnh gốc gần như một.
  - Nay các tấm chụp liền nhau (cách nhau dưới 15 giây, cùng máy) mà ảnh gốc sáng như nhau thì dùng chung một bộ thanh, lấy của tấm nằm giữa về độ sáng; tấm thấy mặt rõ được tin hơn.
  - Đo trên 228 ảnh: chỗ lệch lớn nhất giữa hai tấm liền nhau từ 21,9 còn 5,1 trên thang 255, không còn cặp nào lệch quá 10.
  - Ảnh bạn đã tự chỉnh thêm vẫn được tính riêng, và một ảnh lẻ trong Develop thì như cũ. Loạt cũ đang lệch: chọn cả loạt rồi bấm lại một lần.

### Đang làm

- **CES Studio 2.0 cho Android và iPhone**, viết bằng Rust, dùng chung lõi chỉnh ảnh và AI. Mã nằm ở thư mục `app/`, chưa nằm trong bộ cài.

## 1.12.0 (25/12/2026)

### Tính năng mới

- **Trợ lý sói.** Nút *Trợ lý* cạnh dấu ? trên cùng, hoặc phím **F2**.
  - Hỏi cách dùng app bằng tiếng Việt, có dấu hay không dấu, viết tắt cũng hiểu. Câu nào ngoài những việc đã biết thì trợ lý tìm trong sách hướng dẫn.
  - *Chỉ cho tôi*: app mở đúng tab, đúng panel rồi làm sáng nút cần bấm.
  - *Làm thay*: "tăng sáng 0.5", "highlights -30 cho tất cả ảnh", "loại ảnh mờ", "chọn 200 ảnh cầu thủ", "áp preset sân cỏ đêm", "chọn ảnh 4 sao rồi full auto"... Lệnh chỉnh ảnh có nút Hoàn tác ngay dưới câu trả lời. Xuất ảnh, xoá, bỏ hết chỉnh sửa thì phải bấm nút xác nhận.
  - Chạy hoàn toàn trên máy bằng một mạng nhỏ tự dạy (553 KB), không gửi câu hỏi hay ảnh đi đâu. Thử 120 câu chưa từng dạy: hiểu đúng 118.
- **Bắt đầu CES Studio 2.0 viết bằng Rust.** Thư mục `web/` là bản thử chạy trên trình duyệt, dùng chung lõi chỉnh ảnh với app. Chưa nằm trong bộ cài.

## 1.11.1 (24/12/2026)

### Sửa lỗi

- **Hết viền sáng quanh người sau FULL AUTO, AI Auto Tone.** Khi khung đã sáng mà da còn tối (ngược sáng, tường sáng sau lưng), app từng tách người ra nâng bằng một mask. Mép mask lấn ra nền thành viền, áo sáng màu bị cháy theo.
  - Nay app nâng da bằng Luminance kênh Cam và Đỏ trong Color Mixer, còn thiếu thì thêm Shadows. Không có mask nên không có mép nào để lộ. Đo trên tường sát người: viền 2,5% còn 0,1%.
  - Bấm lại không bị cộng dồn. Số bạn tự kéo ở Color Mixer được giữ làm gốc.
  - Ảnh đã bị viền: bấm FULL AUTO hoặc AI Auto Tone lại một lần là mask cũ "Người (Auto)" được gỡ. Mask bạn tự tạo giữ nguyên.
- **FULL AUTO làm luôn Auto của Color Mixer.** Trước đây nút này bỏ sót, phải bấm riêng. Ảnh đã có màu riêng ở Color Mixer (do preset hoặc tự kéo) và ảnh đen trắng thì giữ nguyên.
  - Nút Auto của Color Mixer ở Develop và Culling nay đo trên cùng một ảnh nên ra cùng số, cả JPG lẫn RAW.
- **Trắng da nằm sẵn trong FULL AUTO, ở mức 30, kiểu Tự nhiên.** Nút Trắng da bên cạnh được bỏ. Bấm FULL AUTO xong, khối Da người hiện ra ngay bên dưới (Culling) hoặc trong Color Mixer (Develop) để kéo mức, đổi kiểu. Ô *Tự Trắng da* của Live Ingest dùng cùng mức này.
- **Tiêu chí lọc mới: "Chủ thể bị cắt đầu, cắt chân"** (mặc định bật). Ảnh mà người chính bị mép khung cắt mất đầu, chân hay một bên người thì bị loại, lý do ghi rõ cắt ở đâu.
  - Chọn ảnh cầu thủ cũng theo tiêu chí này, nên không còn lấy tấm người bị cắt. Ít ảnh đạt hơn số muốn lấy thì app báo.
  - Thử trên 31 ảnh đã xem bằng mắt: đúng 29. Chụp chân dung, nửa người, trao giải thì bỏ tích ô này trước khi Chạy lọc.
- **Ảnh RAW không còn cháy trắng ở ô xem Culling sau FULL AUTO.** Từ 1.11.0, AI đo trên bản giải mã thật của ảnh RAW, nhưng ô xem lại áp số đó lên JPG nhúng trong file. RAW có JPG nhúng nhỏ thì hai bản lệch sáng nhau nhiều nên ô xem cháy trắng, dù Develop và file xuất vẫn đúng.
  - Nay ô xem dựng từ cùng bản giải mã với Develop và file xuất. RAW có JPG nhúng nhỏ cũng được khớp sáng với JPG của máy.
- **Đo nét người chính xác hơn.** Người nhoè mà lưới, cây phía sau nét từng được chấm tới 100 điểm và lọt qua bộ lọc "Chủ thể mờ".
  - Nay app chỉ đo trên đầu và thân người, xem từng mép gọn hay nhoè. Người nhoè đứng sát ống kính mà phía sau có người được lấy nét thì chấm người phía sau. Thử trên 94 ảnh đã xem bằng mắt, ở ngưỡng mặc định 30: bắt được 8 trong 13 ảnh nhoè (cách cũ: 0), không loại nhầm ảnh nét nào. Muốn chặt hơn thì kéo ngưỡng lên 40 đến 50.
  - Điểm nét vì vậy khác bản cũ: ảnh thường nằm trong khoảng 60 đến 100 thay vì gần như toàn 100. Ảnh đã phân tích bằng bản cũ được phân tích lại một lần khi bấm Chạy lọc.

## 1.11.0 (24/12/2026)

### Tính năng mới

- **Live Ingest tự FULL AUTO, tự Trắng da.** Hai ô tích mới trong Quick Develop (và trong Cài đặt Live Ingest): ảnh vừa vào là được chỉnh luôn, sau preset khi nhập. Mặc định tắt, không tự xuất. Ảnh vào dồn dập thì xếp hàng, không tấm nào bị bỏ sót.
- **Các thanh chỉnh da ngay ở Culling.** Bấm Trắng da thì khối Da người mở ra bên dưới: ba kiểu Tự nhiên / Beauty / Trắng sáng, các thanh Mức, Sáng, Hồng, Đậm. Áp được cho cả loạt ảnh đang chọn.
- **Phân tích ảnh để lọc nhanh gấp đôi.** Phần xét mắt nhắm tốn hơn nửa thời gian nay chỉ chạy khi cần: ảnh nằm trong nhóm trùng hoặc stack cầu thủ, hay khi bạn tích "Loại theo ngưỡng mắt". Bớt cả những lần giải mã, tìm mặt thừa. Điểm nét, cháy sáng y như trước; khi có xét mắt, hai tấm gần như ngang nhau trong một nhóm có thể đổi chỗ.
- **FULL AUTO và Trắng da cho cả thư mục nhanh gấp đôi.** Đo trên 100 ảnh: 106 giây còn 53 giây, máy càng nhiều nhân càng lợi.
  - Tìm da nay chia cho mọi nhân CPU. Trước đây làm lần lượt từng ảnh.
  - Các tiến trình phụ không còn giành nhân CPU của nhau.
  - Dò nháy đèn bỏ qua ảnh chụp ngoài nắng (nhìn tốc độ, khẩu, ISO), và cũng chia cho mọi nhân.
  - Đo tone: một mạng nhỏ viết lại bằng Rust, bỏ phần bị tính hai lần. Kết quả y như cũ.
- **Thêm việc cho GPU** (Windows, DirectML): dò người, tách da, vùng cháy, cùng với dò mặt và Smart Denoise đã có. App tự đo từng mô hình trên máy bạn, GPU nhanh hơn và ra cùng kết quả thì mới dùng. Xem ở Cài đặt → Hiệu năng.
- **Vùng cháy (AI)**: thanh mới trong Develop, panel Basic, dưới Blacks. Dành cho ảnh JPG bị cháy sáng: trời trắng xoá, áo trắng bệt, da loá đèn flash.
  - Một mô hình nhỏ tự huấn luyện nhìn cả tấm ảnh, đoán ở chỗ cháy từng kênh màu thật ra sáng tới đâu, rồi app gom phần đó về lại trong khung.
  - Chỗ còn ít nhất một kênh màu chưa cháy thì vân và nếp gấp thật được lấy lại từ kênh đó. Chỗ trắng xoá cả ba kênh thì chỉ nội suy được mảng sáng tối và màu cho hợp với xung quanh; vân vải, nét chữ đã mất thì không có gì để lấy lại.
  - Mặc định 0, tức là tắt. AI chạy một lần cho mỗi ảnh, kéo thanh thì thấy ngay. Ảnh không cháy thì giữ nguyên.
  - Copy, Sync, preset và xuất hàng loạt đều dùng được. Ảnh RAW không cần: kéo Highlights xuống là lấy lại được dữ liệu thật.

### Sửa lỗi

- **Bấm Xuất là xuất ngay, kể cả khi FULL AUTO đang chạy dở.** Trước đây ảnh cần xuất phải xếp sau hàng trăm ảnh đang chờ FULL AUTO, tìm da, khử nhiễu. Nay lệnh xuất đi trước mọi việc khác.
- **App không còn tự xuất ảnh.** Trước đây ảnh đã xuất mà chỉnh lại (kể cả bằng FULL AUTO) thì tự xuất lại ngay khi bấm sang ảnh khác, đổi tab hoặc crop. Nay chỉ xuất khi bạn bấm xuất; ảnh sửa sau khi xuất có dấu ↻. Ai cần thì bật ô "Tự xuất lại khi sửa ảnh đã xuất" ở Cài đặt → File, mặc định tắt.
- **FULL AUTO, AI Auto và AI Auto Tone ra cùng một bộ số.** Trước đây nút ở Develop đo trên ảnh xem trước, hai nút kia đo trên file gốc (ảnh RAW thì đo JPG nhúng), nên Whites, Blacks lệch vài nấc. Nay cả ba đo chung một ảnh. Bật Auto Sync thì mỗi ảnh được đo riêng thay vì chép số của ảnh đang mở.
- Bấm FULL AUTO khi đang bật Trắng da thì da vẫn giữ kiểu trắng sáng. Trước đây bị đổi về kiểu da thường.
- Bấm FULL AUTO cho nhóm ảnh khác trong lúc đang chạy thì nhóm đó được xếp hàng làm tiếp. Trước đây bị bỏ qua.

## 1.10.0 (24/12/2026)

### Tính năng mới

- **Nhận dạng cầu thủ** cho ảnh bóng đá, trong tab Culling, panel Lọc hỗ trợ, mục **Cầu thủ**. Mặc định tắt. Bật lên rồi bấm Chạy lọc:
  - AI quét các ảnh, nhận ra từng cầu thủ và gom ảnh của mỗi người thành một stack, ảnh đẹp nhất lên đầu.
  - **Chỉ lấy** 50, 100, 200, 300, 500 ảnh hoặc số bạn tự gõ: app chọn ảnh đẹp nhất, chia đều cho mọi cầu thủ, mỗi pha bóng lấy một tấm trước. Ảnh còn lại chỉ bị đánh dấu loại, không bị xoá. Ảnh đã Tag luôn được giữ.
  - **Mức tách**: gộp mạnh, vừa, hoặc tách kỹ nếu thấy lẫn người.
  - App nhìn bộ đồ, tóc và mặt. Khi cầu thủ quay lưng hoặc mặt nhoè, app có thể lẫn với đồng đội mặc giống nhau.
  - Chạy ngay trên máy: không gửi ảnh đi đâu, không gắn tên ai. Mỗi ảnh chỉ quét một lần.

### Sửa lỗi

- **Trắng da giữ nguyên hình xăm.** Mực xăm trên tay, chân không còn bị sáng lên hay ngả hồng; da quanh đó vẫn trắng như thường.
- Huỷ phân tích giữa chừng thì nút Chạy lọc dùng lại được ngay. Chạy lọc khi app còn đang phân tích dở cũng không bỏ sót ảnh nữa.

## 1.9.2 (24/12/2026)

### Sửa lỗi

- **Trắng da không còn chừa chân lại.** Chân rám nắng, hay vàng hơn mặt vì đèn sân, trước đây bị AI tưởng là quần nên mặt trắng mà chân vẫn vàng. Giờ app so màu với mặt và tay của chính người đó để nhận ra chân. Quần, giày, viền quần giữ nguyên màu. Mặt nhỏ trong ảnh đông người cũng ít bị sót hơn. Ảnh đã bật Trắng da từ bản trước được nhận diện lại một lần khi mở tới.
- **Trắng da không còn làm bệch môi.** Trước đây môi bị kéo về cùng màu với má. Giờ app tìm viền môi của từng khuôn mặt: môi sáng lên theo da nhưng giữ sắc hồng đỏ, răng không bị nhuộm màu.
- **Ảnh ngược sáng bấm Auto Tone hết phải chờ khoảng 5 giây.** Mask *Người (Auto)* của bản 1.9.0 dùng mô hình nặng nhất trong app. Nay dùng mô hình nhẹ hơn: ảnh xong sau khoảng 1 giây, lại nhận đủ người hơn trong ảnh đông.

### Nhanh hơn

- **FULL AUTO với ảnh nhiễu**: ảnh đang xem hiện bản đã khử hạt sau khoảng 2 giây, bản đủ cỡ tự thay vào vài giây sau. Trước đây phải chờ bản đủ cỡ. Ảnh xuất ra luôn dùng bản đủ cỡ.
- Vòng dò của Auto Tone (dựng thử ảnh gần trăm lần để tìm mức sáng) viết lại bằng Rust, kết quả giữ nguyên.

## 1.9.1 (24/12/2026)

### Tính năng mới

- **Bản macOS và Linux**, đủ bốn tab Culling, Develop, Retouch, Export:
  - macOS 13 trở lên, file `.dmg` riêng cho chip Apple và chip Intel. Phím tắt hiện theo bàn phím Mac (⌘, ⌥, ⇧).
  - Linux 64 bit: file `.deb` cho Ubuntu, Debian, Mint; file `.tar.xz` cho các bản khác.
  - Khác bản Windows: AI chạy bằng CPU, chưa có bản Lite. Cách cài xem HUONG_DAN.md, mục *Cài đặt trên macOS và Linux*.
- **Màn hình khởi động mới**: ảnh hoạt động của CES hoà vào nền, mỗi lần mở hiện hai ảnh rồi lần sau sang ảnh khác, khoảng 5 giây. Không còn câu trích dẫn. Nhấp chuột để vào app ngay khi nạp xong.

### Sửa lỗi

- Tắt phần gửi thống kê sử dụng có sẵn trong thư viện AI của Microsoft (onnxruntime). App không gửi gì ngoài những việc ghi trong README.

### Nhanh hơn

- Máy chậm không phải chờ dựng sẵn tab Retouch lúc mở app, tab này được dựng khi bạn mở tới.

## 1.9.0 (24/12/2026)

### Tính năng mới

- **Phục hồi nét sau crop.** Crop sâu thì ảnh còn ít điểm ảnh nên mờ. AI dựng lại phần còn lại ở cỡ gấp đôi với cạnh gọn, giữ nguyên màu. Nằm trong ngăn Crop của Develop (R), có hai thanh:
  - **Ngưỡng crop**: cắt bỏ từ bao nhiêu phần trăm ảnh thì AI mới chạy, mặc định 50 %.
  - **Độ mạnh AI**: mặc định 0, tức là tắt. Kéo là thấy ngay ở ô so sánh bên dưới, không phải chạy lại AI.
  - Mỗi khung crop chạy một lần ở nền. Ảnh xuất ra to gấp đôi khung crop nhưng không vượt cỡ ảnh gốc.
  - Copy, Sync, preset và nút **Áp cho cả thư mục** đều dùng được: AI chỉ chạy ở ảnh crop quá ngưỡng.

- **Nút Trắng da** cạnh FULL AUTO, ở cả Culling (Quick Develop) và Develop: bấm một phát là da trắng sáng cho mọi ảnh đang chọn, bấm nữa để tắt. Dùng kèm preset nào cũng được, áp preset không làm mất Trắng da. Là kiểu mới **Trắng sáng** của Auto trắng da.

### AI Auto Tone, Auto màu, Auto trắng da

Học thêm từ album bóng đá sân cỏ đêm 858 ảnh đã chỉnh (bản trước chỉ học 300 ảnh, và chỉ cho Auto Tone).

- **AI Auto Tone đo sáng theo da người, không kể nền.** Phần sáng của da về khoảng 76 IRE. Trước đây app tính cả nền đen nên hay làm ảnh sáng quá. Phần sáng của da sau khi bấm Auto Tone, đo trên ảnh gốc chưa chỉnh:

| Loại ảnh | Ảnh gốc | 1.8.1 | 1.9.0 |
|---|---|---|---|
| Sân đêm | 64 IRE | 77 (69 – 86) | 79 (73 – 82) |
| Chạy đêm có đèn flash | 73 IRE | 82, cháy mặt | 71 (69 – 74) |

- **Ảnh ngược sáng: AI tách người ra nâng riêng.** Nâng cả ảnh cho đủ sáng mặt thì cháy nền, nên app giữ nền như ảnh gốc và tạo mask **Người (Auto)** đưa da về đúng mốc. Bản trước làm mặt tối thêm (53 IRE còn 47). Mask chỉnh tiếp được trong Masking.
- Trời hoặc đèn đã cháy sẵn trong ảnh thì để trắng, không kéo thành mảng xám.
- **Auto màu** nhận ra ảnh sân cỏ buổi tối và dùng đích riêng: nền giữ đen, không còn mờ xám. Ô chọn đích có thêm **Sân cỏ đêm**.
- **Auto của Color Mixer** với ảnh sân đêm: cỏ ngả xanh ngọc được kéo về xanh lá, giữ độ rực, không làm nhạt màu như trước.
- **Auto trắng da**, kiểu Tự nhiên: ảnh sân đêm dùng tông da của album, ấm hơn và sáng vừa phải.
- Preset mới **Sân cỏ đêm** trong nhóm Thể thao / sự kiện.

### Nhanh hơn

- **Smart Denoise nhanh gần gấp 6** khi chạy bằng CPU: ảnh 24 MP từ 23,7 xuống 4,1 giây trên cùng một máy 4 nhân. Mô hình AI cũ được thay bằng mô hình nhỏ hơn, học để cho ra cùng kết quả: hạt sạch như nhau, chữ và số áo ít méo hơn, cạnh mềm hơn một chút (thanh Phục hồi nét kéo lên được).
- Ảnh đã khử nhiễu bằng bản trước giữ nguyên, không phải chạy lại.

### Sửa lỗi

- Auto trắng da: ảnh ám lạnh hay bị sót mảng sẫm ở má, quanh miệng; mặt cháy đèn flash bị nổi viền loang.
- Crop sâu rồi xem vừa khung trong Develop bị mờ hơn ảnh thật, vì app chỉ kéo giãn bản xem trước. Giờ phần đó được dựng từ ảnh gốc.
- Bỏ "Không phóng to" khi xuất: ảnh xem trước ở tab Export nay nét đúng như file thật.

## 1.8.1 (24/12/2026)

### Sửa lỗi

- **App tràn ra ngoài màn hình bên phải trên laptop.** App đòi cửa sổ rộng ít nhất 1544 điểm, trong khi laptop Full HD để Windows phóng 125 % chỉ có 1536, 150 % chỉ có 1280. Khung xem trước, cột chỉnh và nút Xuất bị cắt. Giờ app vừa màn hình từ 1093 điểm trở lên.
  - Hàng nút trên lưới, trên ảnh xem và dưới ảnh Develop tự xuống dòng khi thiếu chỗ, không giấu nút nào. Màn hình rộng vẫn một hàng như cũ.
  - Tab Export chia lại ba cột theo bề rộng cửa sổ.
  - Watermark Editor và các cửa sổ khác không bao giờ mở to hơn màn hình.

## 1.8.0 (24/12/2026)

### Nhanh hơn

Viết lại bằng Rust những bước còn tính bằng Python và đang chậm nhất. Thời gian mỗi mục tốn thêm khi dựng một ảnh 24 MP, đo trên cùng một máy 4 nhân:

| Mục | 1.7.0 | 1.8.0 |
|---|---|---|
| Khử viền tím, viền xanh (Defringe) | 2,3 s | 0,5 s |
| Hạt phim (Grain) | 0,74 s | 0,12 s |
| Khử nhiễu sáng (Luminance) | 1,0 s | 0,64 s |
| Khử nhiễu màu (Color) | 0,53 s | 0,13 s |
| Auto trắng da | 0,45 s | 0,18 s |

- Khung xem ở Develop khi dùng các mục này cũng đỡ khựng: mỗi mục tốn thêm ít hơn khoảng một nửa.
- AI phân tích để lọc ảnh giải mã mỗi ảnh ít đi một lần, điểm số không đổi.
- Ảnh ra như bản 1.7.0. Riêng hạt phim có hoa văn khác (vẫn cùng độ mạnh, cùng cỡ hạt).

### Sửa lỗi

- **Chép ảnh có thể mất một tấm khi tên chồng chéo.** Lúc ingest hoặc chép sang thư mục khác, nếu có hai ảnh cùng tên `X.jpg` và thêm một ảnh khác tên `X_1.jpg`, tấm bị đổi tên có thể đè lên tấm kia mà app vẫn báo chép đủ. Rất hiếm (phải trùng đúng vài phần nghìn giây), nhưng có ở mọi bản từ 1.7.0 trở về trước, nên cập nhật bản này.

## 1.7.0 (24/12/2026)

### Mới

- **Đăng nhập bằng mã thành viên.** Ai cũng tải và cài được app, nhưng cần mã do người quản lý cấp để dùng. Nhập một lần trên mỗi máy, sau đó dùng được cả khi không có mạng. Danh sách người và máy nằm trong một Google Sheet của người quản lý: thêm người, khoá người, khoá máy, duyệt máy mới. Xem `tools/quan_ly/HUONG_DAN_CAP_QUYEN.md`.
- **Watermark Editor linh hoạt hơn.** Kéo logo thẳng trên ảnh để đặt chỗ và đổi cỡ; gắn nhiều logo và chữ cùng lúc; xoay góc bất kỳ; lặp kín ảnh; hoà vào ảnh (Multiply, Screen...); cỡ theo cạnh dài, cạnh ngắn hoặc px; logo riêng cho ảnh dọc và cho nền sáng. Watermark cũ ra ảnh y như trước.

## 1.6.0 (23/12/2026)

### Mới

- **FULL AUTO.** Một nút ở trên cùng Quick Develop và trên cùng cột phải tab Develop. AI đo riêng từng ảnh đang chọn rồi tự khử nháy đèn (nếu ảnh bị nháy), đặt tone, làm màu da và khử nhiễu (nếu ảnh có nhiễu). Chỉ đặt thông số, không tự xuất. Một lần hoàn tác trả lại tất cả.
- **Auto trắng da** trong Color Mixer. AI chỉ tìm da người, kéo về đường skin tone trên vectorscope, rồi chỉnh độ đậm và độ sáng thành da trắng hồng. Hai kiểu **Tự nhiên** và **Beauty**, bốn thanh Mức, Sáng, Hồng, Đậm. Quần áo, nền và ánh sáng chung giữ nguyên. Copy / Sync được sang cả loạt, mỗi ảnh đo riêng.
- **Máy ảnh gửi ảnh thẳng vào app qua Wi-Fi.** App tự làm máy chủ FTP: **File → Máy ảnh gửi ảnh vào app...** hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để nhập vào máy ảnh. Cùng mạng là ảnh chụp xong hiện ngay trong lưới, không cần phần mềm FTP riêng. Nhiều máy ảnh gửi cùng lúc được. Tethered Capture cũng dùng được kiểu này.
- **Mask "Da"** trong Masking, để tự chỉnh riêng vùng da.
- **Nhập preset Lightroom kèm mask**: gradient thẳng, gradient tròn, mask nền.

### Đẹp hơn

- **Smart Denoise đỡ bệt màu** ở ảnh ISO cao: giữ lại độ đậm và chuyển màu mà bản cũ làm phẳng, bỏ các đốm nhỏ AI tự vẽ ra ở nền tối. Thêm thanh **Vân mịn** trả lại một lớp hạt sáng rất nhỏ cho da và vải có chất, không mang hạt màu trở lại. Ảnh đã khử bằng bản cũ sẽ được khử lại khi bạn mở.

### Thay đổi

- Bỏ mục **Chế độ xử lý** (Thủ công / Auto 1 phần / Full Auto) ở tab Culling. **Gắn logo**, **Xuất ngay khi Tag**, **Tự upload FTP sau khi xuất** chuyển sang mục **Xuất & gửi**. Cài đặt cũ được giữ.
- App không còn tự lọc ảnh mới đến như chế độ Full Auto cũ. Bấm **Chạy lọc** khi cần.
- Bỏ ô **Auto màu / sáng** chung. **Auto màu** cho từng ảnh vẫn có ở panel Basic.

### Sửa lỗi

- Ingest từ máy chủ FTP: bấm **Dừng**, hoặc mất máy chủ, đúng lúc app đang mở kết nối thì việc chép có thể treo.
- Xuất vài trăm ảnh rồi mở bằng ứng dụng khác: app chia thành từng nhóm, Windows không còn từ chối vì dòng lệnh quá dài.
- Đổi sang thư mục khác thì khung xem và tab Develop vẫn giữ ảnh của thư mục trước. Giờ app rời ảnh cũ và chọn sẵn ảnh đầu của thư mục mới.

## 1.5.1 (23/12/2026)

### Mượt hơn

- **Chỉnh thanh kéo bằng bàn phím.** Bấm vào một thanh rồi dùng phím mũi tên, hoặc `,` `.` để chọn thanh Basic và `+` `-` để chỉnh:
  - Nhấn một lần: núm lướt êm tới nấc mới thay vì nhảy cóc.
  - Giữ phím: chạy liên tục và nhanh dần, ảnh đổi theo ngay. Nhả phím là dừng.
  - Shift: nấc lớn. Home / End: về hai đầu thanh.
- **Ô số** bên phải thanh nhận phím mũi tên lên / xuống.
- **Con lăn chuột** trên thanh cũng lướt êm như vậy.
- Thanh đang nhận bàn phím có viền xanh quanh núm.

### Sửa lỗi

- Ảnh JPG gốc của máy Sony không còn bị báo nhầm là "bị cắt dở, thẻ nhớ lỗi". Máy Sony chèn phần trống ở cuối file, nay app đọc đúng dấu kết thúc của ảnh.
- Phím mũi tên trên thanh Exposure trước đây nhảy hẳn 1 stop mỗi lần nhấn, nay là 0,05 (Shift: 0,5). Con lăn trên Exposure là 0,15 mỗi nấc.

## 1.5.0 (23/12/2026)

### Mới

- **Nắn dáng: bóp mặt, chỉnh form người.** Trang mới trong Masking (Shift+W → **Nắn dáng**). AI nhận dáng từng người trong ảnh, bạn kéo thanh:
  - Khuôn mặt: Gọn mặt, Thon cằm, Dài cằm, Mắt to, Thon mũi, Đầu nhỏ.
  - Cơ thể: Gọn cả người, Thon eo, Gọn hông, Rộng vai, Thon tay, Thon chân, Dài chân.
- **Chỉnh riêng từng người** khi ảnh có nhiều người: bấm số trên đầu người đó, hoặc nút 1, 2, 3.
- **Cọ nắn tay**: Đẩy, Thu nhỏ, Phồng to, Khôi phục, cho chỗ các thanh không với tới (nếp áo, bắp tay bị ép).
- **Nền được giữ thẳng**: app dò các đường thẳng phía sau (tường, cột, khung thành, vạch sân) và cố giữ chúng không cong theo người.
- Nút **Giữ để so sánh**, **Bỏ nét cuối**, **Bỏ nắn dáng**. File gốc không đổi. Mask chủ thể tự đi theo dáng đã nắn.
- Copy / Sync chép được mức của các thanh sang ảnh khác, ảnh nhận tự nhận dáng lại. Mục này mặc định không tích, để không nắn nhầm cả loạt. Mức riêng từng người và nét cọ ở lại ảnh của nó.

### Sửa lỗi

- Mục Red Eye trong menu Settings → Bỏ riêng trước đây không có tác dụng.

## 1.4.2 (23/12/2026)

### Nhanh hơn

- **Smart Denoise nhanh gấp hơn 4 lần trên máy không có card rời.** Mô hình AI chạy bằng bộ tính viết riêng bằng Rust, chia ảnh cho mọi nhân CPU. Ảnh 12 MP ISO 25600 trên máy 4 nhân 2,1 GHz: 63 giây còn 14 giây. Mô hình và kết quả giữ nguyên, ảnh đã khử ở bản trước vẫn dùng được.
- **Kéo thanh trong lúc Smart Denoise chạy nền không bị giật.** App tạm dừng AI ngay khi bạn thao tác, ngơi tay thì chạy tiếp.
- Bấm ✕ huỷ Smart Denoise thì dừng ngay, không phải chờ hết đoạn đang tính.

### Mới

- **Xuất bỏ qua Smart Denoise.** Cần gửi ảnh gấp thì tích ô này dưới nút Xuất ở tab Export (hoặc bỏ tích Smart Denoise ở mục Nội dung ảnh): app xuất ngay với ảnh chưa khử nhiễu. Thiết lập của ảnh giữ nguyên, lần sau xuất lại vẫn có bản đã khử. Lưu được theo từng preset xuất.

### Sửa lỗi

- Nút Dừng ở tab Export giờ dừng được cả lúc app còn đang khử nhiễu, dò nháy đèn hay tìm chủ thể trước khi xuất.

## 1.4.1 (23/12/2026)

Bản này dành cho máy yếu: phần lớn đoạn tính nặng lúc xem và chỉnh ảnh chuyển sang Rust, và app không tính thừa nữa.

### Mới

- **Ảnh nhỏ đổi theo thông số đã chỉnh.** Kéo thanh, sync, áp preset hay crop xong thì ảnh trong dải phim và lưới Culling đổi theo ngay. Dải phim hiện ảnh đã cắt, lưới Culling giữ cả khung và vẽ viền crop. Tắt được ở Cài đặt → Giao diện.

### Nhanh hơn

Đo trên một máy giả lập rất yếu (một nhân CPU, chừng 2 GB RAM cho app), ảnh 24 MP:

| | 1.4.0 | 1.4.1 |
|---|---|---|
| Kéo Exposure | 1,2 hình / giây | 8 |
| Kéo Clarity | 3,6 | 13 |
| Kéo Hue của Color Mixer | 3,2 | 18 |
| Thả tay tới khi ảnh nét lại | 1,8 đến 2 giây | 0,3 đến 0,4 |
| Mở Develop | 2,1 giây | 0,8 |
| Sang ảnh khác trong Develop | 1,9 giây | 1,1 |
| Lật ảnh ở Culling | 0,8 giây | 0,2 |

- Preview dựng vừa đúng cỡ khung đang xem, không dựng to rồi thu nhỏ.
- Khi kéo một thanh, bước nào không đổi thì dùng lại kết quả cũ.
- Khung hình, histogram, vectorscope, cảnh báo cháy, Masking và số đo của Auto Tone viết lại bằng Rust.
- Việc chạy nền (dò nháy đèn, nạp sẵn ảnh) đứng lại khi bạn đang kéo thanh, cuộn, lật ảnh hoặc đang chờ AI tìm chủ thể.

Tốc độ xuất ảnh như bản 1.4.0.

### Sửa

- **Masking → Chủ thể làm app bị tắt trên máy 4 GB RAM.** AI giờ cần ít RAM hơn từ một phần ba trở lên và trả lại ngay khi xong. Trên máy rất yếu vẫn phải chờ chừng nửa phút cho mỗi ảnh, app vẫn dùng được trong lúc đó.

## 1.4.0 (23/12/2026)

Bản này làm theo góp ý của những người dùng thử: nhẹ hơn, dễ kéo hơn, cân sáng đều hơn, đồng bộ màu được giữa các góc máy.

### Mới

- **Masking chủ thể và nền** (Develop, Shift+W): bấm **Chủ thể** hoặc **Nền**, AI tự khoanh vùng, rồi chỉnh màu và ánh sáng riêng từng phần. Copy, Sync, preset đều mang theo mask; sang ảnh khác thì AI tìm lại chủ thể của ảnh đó. Ghép thêm được cọ, gradient, dải màu, dải sáng.
- **Đều sáng** trong Smart Deflicker: cân ánh sáng ngay trong từng ảnh, chỗ xa đèn sáng lên, chỗ gần đèn dịu xuống, mà không làm nền trời đêm bị xám. Tích Smart Deflicker là có sẵn ở mức 60, kéo thêm bớt tuỳ ý.
- **Đồng bộ màu** (Ctrl+Alt+M): đưa màu và độ sáng của cả loạt về giống ảnh đang xem, kể cả ảnh chụp ở góc khác. App so theo màu áo, da, cỏ chứ không so cả khung hình, và bù riêng cho từng ảnh bằng Temp, Tint, Exposure nên bạn sửa lại được. Nên chọn từ khoảng mười ảnh trở lên. Ảnh lệch Temp rất mạnh thì app chỉ kéo về được một phần.

### Nhẹ và nhanh hơn

- **Mở thư mục không còn chạy AI ngay.** AI chỉ phân tích khi cần: bấm Chạy lọc, bật Full Auto, hoặc xếp ảnh theo điểm. Mở thư mục 61 ảnh: từ 35 giây CPU và 1,4 GB RAM xuống 0,2 giây và 0,2 GB. Muốn phân tích sẵn như trước thì bật trong Cài đặt → Chung.
- **Chỉnh màu và khử nhiễu ở Develop viết lại bằng Rust**, chạy trên mọi nhân của CPU. Trên máy thử 4 nhân, xuất cả loạt nhanh hơn khoảng 1,6 đến 2 lần.
- **Cột thanh kéo bên phải của Develop rộng rãi hơn**: thanh dài hơn, vùng bấm cao hơn, cột cao hết cửa sổ, kéo mép để đổi bề rộng và app nhớ bề rộng đó. Giữ Shift khi kéo để chỉnh thật nhẹ, hoặc kéo ngang ngay trên tên thanh.

### Bỏ bớt

- Bỏ **gợi ý crop**. Ảnh nào từng bật crop gợi ý thì giữ nguyên khung đó, sửa được như crop thường.
- Bỏ **trợ lý AI Claude**. API key cũ trong máy được xoá khỏi file cài đặt khi mở app.
- **Tạm gỡ tab Edit.** Ảnh đã có thiết kế vẫn xuất đúng. Ctrl+E giờ mở ảnh bằng app ngoài (Photoshop...). Retouch là Ctrl+Alt+3, Export là Ctrl+Alt+4.

### Sửa

- Vectorscope, ô tick trong hộp Sync và dòng tiến trình không còn loé lên thành cửa sổ riêng khi mở app hoặc khi xong việc.
- F1 mở đúng mục của thẻ mô tả đang hiện.
- Bản Lite: hết lỗi khi rê chuột ở tab Develop.

### Cho người đọc mã nguồn

- Hai file giao diện lớn nhất được tách theo từng việc, các hàm dài chia thành phần có tên, `KIEN_TRUC.md` viết lại: đường đi của một tấm ảnh, lệnh nào nằm ở file nào, cách thêm một thanh kéo.

## 1.3.3 (23/12/2026)

### Sửa

- **Xuất nhiều ảnh bị hết bộ nhớ** (xuất 9 ảnh chỉ ra 1, [góp ý số 1](https://github.com/SonminhVN/ces-studio/issues/1)). Trước đây app mở một lúc nhiều ảnh cỡ gốc hơn mức RAM chịu được. Giờ:
  - Mỗi ảnh tốn ít RAM hơn 2 đến 4 lần khi xuất. Ảnh 24 MP chỉnh đủ các mục: từ 3,5 GB xuống 0,9 GB. File xuất ra như cũ.
  - App xem RAM còn trống rồi mới quyết định xuất bao nhiêu ảnh cùng lúc.
  - Ảnh nào lỡ hết RAM thì tự làm lại một mình, không bỏ qua.
- App bị tắt ngang (End task, treo máy) thì các tiến trình chạy nền tắt theo. Trước đây chúng nằm lại, mỗi cái giữ khoảng 350 MB RAM cho tới khi khởi động lại máy.
- Xuất **TIFF** và **PNG 16 bit** giờ giữ thông tin máy ảnh, ống kính, ISO, giờ chụp. Caption, từ khoá, bản quyền cũng được ghi vào WebP, AVIF, PNG, TIFF, trước đây chỉ có ở JPG.
- Windows: đổi tên, xoá, ghi đè ảnh khi file đang bận thì app chờ một chút rồi làm lại thay vì báo lỗi.
- Sao, cờ, chỉnh màu tự lưu sau 2 giây (trước là 3 giây).

### Mới trong Cài đặt → Hiệu năng

- **Giới hạn RAM cho app**: để Tự động, hoặc chọn từ 1,5 GB trở lên. Máy 4 GB RAM dùng được. Khi máy sắp hết RAM, app tự bỏ bớt ảnh giữ sẵn và làm ít ảnh lại, có báo ở nhật ký.
- **Cache trên ổ đĩa**: chọn thư mục đặt cache và dung lượng tối đa (GB). Đổi chỗ thì các bản khử nhiễu đã tính được chuyển theo. File tạm cũ của app được dọn lúc mở app.

## 1.3.2 (23/12/2026)

### Mới

- **Ingest từ máy chủ FTP**: ở cửa sổ Ingest (Ctrl+G), mục Nguồn có thêm **Máy chủ FTP**. Nối xong thì cây thư mục hiện ra, chọn đúng thư mục có ảnh là app đếm số ảnh, dung lượng rồi tải về. Chia thư mục theo ngày chụp, đổi tên, caption theo mẫu, bản sao, preset và "Chỉ chép ảnh chưa nhập" đều dùng được như với thẻ nhớ.
  - Tải nhiều ảnh cùng lúc. Đứt mạng thì tự nối lại và tải tiếp phần dở.
  - App nhớ máy chủ và thư mục, lần sau mở cửa sổ là nối sẵn tới đó.
  - App chỉ đọc máy chủ, không xoá hay sửa gì.

### Sửa

- Nhận ảnh từ FTP: máy chủ cũ không ghi tên file theo UTF-8 giờ đọc được. Trước đây app đứng im, không báo lỗi. Một thư mục con không có quyền đọc cũng không còn chặn các thư mục khác.
- Cắm thẻ nhớ thì cửa sổ Ingest luôn chọn sẵn thẻ đó. Trước đây nó giữ nguồn của lần trước.
- Nút chính trong cửa sổ Ingest, Nhận ảnh FTP và Cài đặt mờ đi khi chưa bấm được.

## 1.3.1 (23/12/2026)

### Nhanh hơn

Số đo lấy trên cùng một máy 4 nhân, trước và sau khi sửa.

- **AI Auto Tone** nhanh gần 3 lần: một ảnh từ 740 xuống 263 ms, cả loạt từ 450 xuống 158 ms mỗi ảnh. Máy nhiều nhân hơn thì loạt ảnh càng nhanh. Ảnh ra gần như cũ: khoảng 1 trong 4 ảnh có thanh kéo khác đi vài nấc, độ sáng cả ảnh lệch không quá 1,2 %.
- **Bấm AI Auto khi app đang phân tích**: ảnh bạn chọn được tính trước, không phải chờ phân tích xong cả thư mục. Color Mixer Auto cũng vậy.
- **Phân tích ảnh** nhanh hơn khoảng 1,4 lần nhờ dò mặt và dò người chạy bằng bộ chạy mô hình mới.

### Mới

- **Dò mặt chạy bằng GPU**: lần phân tích đầu tiên app tự đo CPU và GPU trên máy bạn, có lợi mới dùng. Xem kết quả đo và tắt bật ở Cài đặt → Hiệu năng. Chưa thử được trên card đồ hoạ thật: gặp lỗi thì bỏ tick và báo ở [Issues](https://github.com/SonminhVN/ces-studio/issues).

### Sửa

- Một tiến trình phân tích hoặc xuất bị sập (driver, hết RAM) thì app tự mở lại và làm tiếp. Trước đây mọi ảnh sau đó đều báo lỗi cho tới khi mở lại app.

## 1.3.0 (23/12/2026)

### Mới

- **Ingest làm lại**: cắm thẻ nhớ là cửa sổ tự mở, lỡ mở thẻ bằng Mở thư mục cũng được nhận ra.
  - Xem trước ảnh trên thẻ, chép nhiều thẻ một lượt, ghi bản sao sang nơi thứ hai.
  - Chia thư mục theo ngày hoặc tự đặt tên, đổi tên theo mẫu, điền caption theo mẫu.
  - Chỉ lấy ảnh đã khoá trong máy, chỉ RAW, chỉ JPG, hoặc chỉ ảnh chưa nhập lần nào.
- **Nhận ảnh từ máy chủ FTP** thẳng vào app, không cần phần mềm riêng: chọn thư mục trên máy chủ, ảnh mới tự tải về và hiện trong lưới. Đứt mạng thì tải tiếp phần còn thiếu. App chỉ đọc, không xoá gì trên máy chủ.
- **Menu File của Culling**: đổi tên hàng loạt (hoàn tác được), chuyển ảnh sang thư mục khác, lưu thành file mới, xoá ảnh đang chọn, in, trình chiếu toàn màn hình, thư mục hay dùng.
- **Develop có menu riêng** xếp như Lightroom Classic, kèm **Quick Collection** (phím B), bộ sưu tập, bật tắt bộ lọc bằng Ctrl+L, Match Total Exposures.
- **Chụp nối máy** (Ctrl+T): ảnh vừa chụp hiện ngay trong Develop, tự áp preset hoặc giống ảnh chụp trước. Nhận qua phần mềm của hãng máy ảnh hoặc qua FTP. App không bấm máy và không có live view.
- **Cửa sổ Cài đặt 9 thẻ** (Ctrl+,): âm báo khi xong việc, preset riêng cho từng máy ảnh, quy tắc tên file (có bỏ dấu tiếng Việt), cỡ chữ và nút, màu nền quanh ảnh, GPU, màn hình thứ hai, proxy.
- **Mở bằng app khác** (Ctrl+Alt+E): gửi bản đã chỉnh sang Photoshop, Affinity Photo... Lưu ở app kia thì ảnh trong lưới tự cập nhật.
- **Số R G B** của điểm dưới con trỏ hiện ngay dưới histogram.

### Thay đổi

- Ở Culling, **Ctrl+M** giờ là Đổi tên ảnh. Panorama nằm ở menu Image, trong Develop vẫn là Ctrl+M.
- **Ctrl+Alt+X** mở tab Export. Xuất mọi ảnh đã Tag là **Ctrl+Alt+Shift+X**.
- Upload FTP có thể đổi thời gian chờ và số lần thử lại trong Cài đặt → Mạng.

## 1.2.0 (23/12/2026)

### Mới

- **Ảnh RAW**: mở được RAW của Canon, Nikon, Sony, Fujifilm, Panasonic, OM System / Olympus, Pentax, Leica, Hasselblad, DNG và nhiều hãng khác, theo danh sách của thư viện LibRaw. Chưa thử được bằng file thật của từng máy: gặp file không mở được thì báo ở [Issues](https://github.com/SonminhVN/ces-studio/issues).
  - Lưới, xem trước và AI dùng JPG nhúng sẵn trong file RAW nên nhẹ như ảnh JPG. Develop, Edit, Retouch và Export giải mã RAW thật, 16 bit, cứu được vùng sáng.
  - File RAW không bao giờ bị ghi. Caption lưu ra file `.xmp` cạnh ảnh.
  - Chụp RAW + JPG thì app gộp thành một ảnh; chọn hiện RAW, JPG hoặc cả hai trong Cài đặt Live Ingest.
- **CES Studio Lite**: bản chạy thẳng từ USB, không cần cài. Có Culling, Develop, Export; cài đặt nằm cạnh file chạy.
- **Giao diện Culling mới**: giữ nguyên bố cục, vẽ lại nút, thanh kéo, tab, ô tích và ô ảnh.
- **Color Mixer**: mỗi mục Hue, Saturation, Luminance có nút kéo trên ảnh riêng, thay cho nút Auto của từng mục. Bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên hoặc xuống. Nút Auto chung vẫn còn.

### Nhanh hơn

- **Tab Edit** hết giật: phần ghép lớp viết lại bằng Rust. Trên máy đo, mỗi khung hình khi kéo lớp giảm từ 415 xuống 29 ms, tô cọ từ 932 xuống 14 ms, kéo thanh của lớp chỉnh màu từ 425 xuống 73 ms.
- **Mở thư mục**: đọc thông tin nhiều ảnh cùng lúc bằng Rust. 2.000 ảnh hiện đủ sau khoảng 1,5 giây, trước là gần 6 giây.
- **Phân tích ảnh**: mỗi file chỉ đọc một lần, giải mã và thu nhỏ nhanh hơn.
- **Chuyển ảnh** trong Culling và Develop bớt khựng: việc đổi định dạng ảnh rời khỏi luồng giao diện.
- **Chép từ thẻ nhớ** chép ba file cùng lúc.

### Thay đổi

- Bỏ file ảnh mẫu `ref_mau.jpg` khỏi bộ cài. Màu mặc định của Auto màu nằm trong app dưới dạng số đo, kết quả giữ nguyên. Ảnh mẫu riêng bạn đã chọn vẫn dùng được.

### Sửa lỗi

- Tab Edit: xuất PSD và các lệnh dùng ảnh cỡ gốc giờ có cả Smart Denoise như bản xem trước.
- Hướng dẫn nhanh mở từ tab khác: phím Esc và mũi tên có lúc không ăn.
- Chạy trên Linux: xuất ảnh và phân tích có thể đứng im khi app vừa mở. Bản Windows không bị.

## 1.1.0 (23/12/2026)

### Mới

- **Xoá ảnh bị loại** bằng nút hoặc phím Delete, app hỏi trước rồi chuyển vào Thùng rác.
- **Khung crop gợi ý** màu vàng luôn hiện trên ảnh ở mọi chế độ.
- **Vectorscope** ngay dưới histogram của Develop, thu gọn hoặc ẩn được.
- **Quick Sync** có cửa sổ chọn mục cần chép, chép từ ảnh chọn trước sang ảnh chọn sau.
- **Color Mixer**: nút Auto và Reset riêng cho Hue, Saturation, Luminance.
- **Màn hình khởi động** hiện mỗi lần một câu nói của danh nhân và nạp sẵn các phần của app.
- App mở ra đầy màn hình, F11 ẩn cả thanh Windows; hỏi lại trước khi thoát.

### Thay đổi

- Tên chính thức: **CES Studio**, Ban điều hành Thể thao Nhân văn CES. Bộ cài tự chuyển cài đặt từ tên cũ.
- **AI Auto Tone** đo toàn khung trước, khuôn mặt sau; ảnh trong nhà giữ histogram lệch nhẹ sang trái.
- Auto của Color Mixer không đổi cân bằng trắng nữa.
- Chế độ Thủ công làm mờ các ô chỉ dành cho Auto.
- Panel ở cột trái Culling luôn hiện đủ dòng khi thu hẹp.

## 1.0.1 (23/12/2026)

### Mới

- **Smart Denoise** cho ảnh ISO cao: AI khử nhiễu rồi phục hồi nét, có hai thanh kéo, copy / sync được cho cả loạt.
- **Smart Deflicker**: tự dò và khử nháy đèn LED.
- **Tab Export**: xem trước đúng file sẽ xuất, thêm WebP, AVIF, 16 bit, nhiều preset một lượt, retouch khi xuất.
- **Learn**: học từng công cụ trên ảnh demo. Rê chuột để yên trên công cụ thì hiện thẻ mô tả.
- **Preset Lightroom**: đọc `.xmp`, `.lrtemplate`, `.dng`, `.zip`; kèm 24 preset thể thao giấy phép mở, mục Get more để cài thêm.
- Bỏ dùng crop gợi ý ở từng ảnh. GPU tự bật khi nhanh hơn CPU.

### Sửa lỗi

- Mở thư mục khoảng 2.000 ảnh không còn treo.
- Crop đồng bộ hai chiều giữa Culling và Develop.
- Develop: chỉnh và phóng to mượt hơn.

## 1.0 (22/12/2026)

Bản đầu tiên có đủ năm tab: Culling, Develop, Edit, Retouch, Export. Gồm Live Ingest, lọc ảnh bằng AI, chỉnh màu kiểu Lightroom Classic, ghép thiết kế và mở PSD kiểu Photoshop, watermark, gửi FTP, ghép HDR và panorama, trợ lý AI, file cài đặt cho Windows.
