# CES Studio 1.15.1: lọc, chỉnh, crop, gắn logo, xuất và upload ảnh sự kiện

> **Cài nhanh:** giải nén zip, nhấp đúp **`Cai_Dat.bat`**. **Gỡ:** nhấp đúp **`Go_Cai_Dat.bat`** hoặc Settings → Apps. Xem mục *Cài đặt (Windows): 1 click*. Máy Mac, Linux: xem mục *Cài đặt trên macOS và Linux*.

Giao diện lai giữa Photo Mechanic và Lightroom Classic. Thanh trên cùng có bốn module như Lightroom: **Culling** (thay cho Library, giao diện kiểu contact sheet của Photo Mechanic), **Develop** (chỉnh màu chuyên sâu kiểu Develop của LrC), **Retouch** (làm sạch da, Dodge & Burn, tạo khối chân dung) và **Export** (xuất ảnh). Bấm tên module, phím **G** / **D**, hoặc **Ctrl+Alt+1 … 4** để chuyển. Mới dùng lần đầu: bấm **🎓 Learn** ở đầu cột trái tab Culling.

**Vì sao preview nhanh như Photo Mechanic:** file JPG từ máy ảnh luôn chứa sẵn ảnh nhỏ nhúng bên trong (thumbnail EXIF khoảng 160px và ảnh preview khoảng 1600px). Phần mềm cũng đọc thẳng các ảnh nhúng đó, không giải mã ảnh 24MP:
- **Thumbnail**: hiện ảnh nhúng ngay (vài ms mỗi ảnh). Nếu ô lưới to hơn ảnh nhúng, phần mềm giải mã thêm bản nét hơn ở chế độ thu nhỏ DCT (khoảng 30ms).
- **Preview**: hiện ảnh preview nhúng trước (khoảng 15–50ms), rồi thay bằng bản giải mã đúng cỡ màn hình (khoảng 60–150ms). Ảnh kế tiếp, ảnh trước và ảnh sau nữa được nạp sẵn, nên bấm → gần như không phải chờ.

## Có gì mới trong bản này

**1.15.1**
- **Làm trắng răng nhận cả mặt quay nghiêng**, cả ở tab Retouch lẫn vùng Răng trong Masking.

**1.15.0**
- **Làm trắng răng**: tab Retouch có mục mới, AI tìm răng của từng người rồi bớt ngả vàng, làm sáng. Masking (Develop) có thêm vùng **Răng** để tự chỉnh (xem mục *Tab Retouch*).

**1.14.0**
- **Lọc theo khoảnh khắc**: AI nhận từng ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, bên lề hay khán giả; xếp tấm có khoảnh khắc đẹp lên trước và chọn giúp một bộ ảnh đủ cảnh (xem mục *Khoảnh khắc*).

**1.13.0**
- **Trợ lý hiểu yêu cầu trọn gói**: nói một câu nhiều ý ("lọc 100 tấm đẹp nhất, mỗi người 2, 3 tấm, hậu kỳ đẹp, da trắng, không cháy sáng"), xem kế hoạch rồi bấm **Làm luôn** (xem mục *Trợ lý*).
- **Lọc ảnh cầu thủ** có thêm *Mỗi người* tối đa mấy tấm và *Ưu tiên khoảnh khắc*.

**1.12.2**
- **AI Auto Tone, FULL AUTO học được thói quen chỉnh ảnh của bạn.** Trước đây app có ghi lại nhưng gần như không áp được vào ảnh. Nay kéo lại vài ảnh là lần sau AI làm sẵn, mỗi loại cảnh một thói quen (xem mục *AI Auto Tone → Học thói quen của bạn*). Những gì học trước bản này được để riêng, AI học lại từ đầu.

**1.12.1**
- **AI Auto Tone, FULL AUTO không còn tấm sáng tấm tối trong cùng một loạt chụp**: các tấm chụp liền nhau mà ảnh gốc sáng như nhau thì dùng chung một bộ thanh, lấy của tấm nằm giữa về độ sáng. Ảnh bạn đã tự chỉnh thêm thì vẫn tính riêng. Loạt cũ đang lệch: chọn cả loạt rồi bấm lại một lần.

**1.12.0**
- **Trợ lý sói**: bấm *Trợ lý* cạnh dấu ? hoặc phím F2, hỏi cách dùng hoặc bảo làm luôn (xem mục *Trợ lý*).

**1.11.1**
- **Hết viền sáng quanh người** sau FULL AUTO, AI Auto Tone. Ảnh đã bị viền thì bấm FULL AUTO lại một lần.
- **FULL AUTO làm luôn Auto của Color Mixer và trắng da** ở mức 30, kiểu Tự nhiên (xem mục *FULL AUTO*). Nút Trắng da riêng bên cạnh được bỏ cho gọn.
- **Tiêu chí lọc mới: chủ thể bị cắt đầu, cắt chân** (mặc định bật). Chụp chân dung, nửa người, trao giải thì bỏ tích ô này trước khi Chạy lọc.
- **Ảnh RAW** xem bản đã chỉnh ở Culling giống hệt Develop và file xuất, không còn cháy trắng sau FULL AUTO.
- **Lọc "Chủ thể mờ" đúng hơn**: người nhoè mà nền nét không còn lọt. Ảnh cũ được phân tích lại một lần khi bấm Chạy lọc.
- **Nhận dạng cầu thủ**: chỉ chọn ảnh cầu thủ trọn trong khung.

**1.11.0**
- **App không còn tự xuất ảnh**: bấm qua lại giữa các ảnh hay đổi tab không tạo file nữa, chỉ xuất khi bạn bấm xuất. Ai cần thì bật lại ở Cài đặt → File.
- **Bấm Xuất là xuất ngay**, không còn phải chờ FULL AUTO, tìm da chạy xong cả thư mục.
- **FULL AUTO, Trắng da cho cả thư mục nhanh gấp đôi**, và thêm nhiều phần AI chạy được bằng card đồ hoạ.
- **Phân tích ảnh để lọc nhanh gấp đôi**: mắt nhắm chỉ được xét khi lựa chọn lọc cần tới.
- **AI Auto Tone, AI Auto và FULL AUTO ra cùng một bộ số** cho cùng một ảnh, cả JPG lẫn RAW.
- **Các thanh chỉnh da ở Culling**: Mức, Sáng, Hồng, Đậm và ba kiểu Tự nhiên / Beauty / Trắng sáng.
- **Live Ingest tự FULL AUTO, tự Trắng da**: hai ô tích mới trong Quick Develop và Cài đặt Live Ingest, ảnh vừa vào là được chỉnh luôn.
- **Vùng cháy (AI)** trong panel Basic: dựng lại trời, áo trắng, da bị cháy sáng của ảnh JPG (xem mục *Vùng cháy (AI)*).

**1.10.0**
- **Nhận dạng cầu thủ** (Culling, panel Lọc hỗ trợ): mỗi cầu thủ một stack, và chọn giúp 50, 100, 200 ảnh đẹp nhất chia đều cho mọi người (xem mục *Nhận dạng cầu thủ*).
- **Trắng da** giữ nguyên hình xăm.

**1.9.0**
- **AI Auto Tone đo sáng theo da người** và không kể nền: ảnh sân đêm không còn bị sáng quá, ảnh có đèn flash không cháy mặt. Ảnh ngược sáng thì da được nâng riêng, nền giữ nguyên (xem mục *AI Auto Tone*).
- **Auto màu**, **Auto của Color Mixer** và **Auto trắng da** tự nhận ra ảnh sân cỏ buổi tối và dùng màu học từ album ưng ý. Thêm preset **Sân cỏ đêm**.
- **Phục hồi nét sau crop**: crop sâu bị mờ thì AI dựng lại cho nét, ảnh ra to gấp đôi. Hai thanh nằm trong ngăn Crop của Develop (xem mục *Phục hồi nét sau crop*).
- **Smart Denoise nhanh hơn nhiều** khi chạy bằng CPU, nhờ mô hình AI mới gọn hơn.

**1.8.0**
- **Nhanh hơn** khi dùng khử viền tím, hạt phim, khử nhiễu và Auto trắng da, cả lúc chỉnh lẫn lúc xuất. Lọc ảnh bằng AI cũng nhanh hơn một chút.

**1.7.0**
- **Đăng nhập bằng mã thành viên**: nhập một lần trên mỗi máy (xem mục *Đăng nhập bằng mã thành viên*).
- **Watermark Editor**: kéo logo thẳng trên ảnh, nhiều logo cùng lúc, xoay, lặp kín ảnh, logo riêng cho ảnh dọc và nền sáng (xem mục *Watermark Editor*).

**1.6.0**
- **FULL AUTO**: một nút ở trên cùng Quick Develop (Culling) và trên cùng cột phải Develop, thay cho mục *Chế độ xử lý* cũ (xem mục *FULL AUTO*).
- **Auto trắng da** trong Color Mixer: chỉ chỉnh da người, kéo về đường skin tone rồi làm trắng hồng (xem mục *Auto trắng da*).
- **Máy ảnh gửi ảnh thẳng vào app** qua Wi-Fi: app hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để nhập vào máy ảnh, không cần phần mềm FTP riêng (xem mục *Máy ảnh gửi ảnh thẳng vào app*).
- **Smart Denoise đỡ bệt màu** ở ảnh ISO cao, thêm thanh **Vân mịn** (xem mục *Smart Denoise*).
- **Nhập preset Lightroom kèm mask**: gradient thẳng, gradient tròn và mask nền trong file `.xmp` giờ vào thẳng Masking của app.
- **Gắn logo, Xuất ngay khi Tag, Tự upload FTP** chuyển sang mục **Xuất & gửi** của bảng Thao tác nhanh.

**1.5.0**
- **Nắn dáng** trong Masking: bóp mặt, thon eo, dài chân... bằng thanh kéo, chỉnh riêng từng người, kèm cọ nắn tay (xem mục *Nắn dáng (bóp mặt, chỉnh form người)*).

**1.4.0**
- **Nhẹ hơn khi mở thư mục**: AI chỉ phân tích ảnh khi cần, lúc bạn bấm **Chạy lọc** hoặc xếp ảnh theo điểm. Mở thư mục rồi xem, chấm sao, chỉnh màu thì không phải chờ việc đó nữa. Muốn phân tích sẵn như trước: ⚙ Cài đặt → *Chung* → **Phân tích AI mọi ảnh ngay khi mở thư mục**.
- **Cột chỉnh của Develop rộng hơn**: thanh dài hơn, vùng bấm cao hơn, cột cao hết cửa sổ và kéo mép để đổi bề rộng. Giữ **Shift** khi kéo để chỉnh thật nhẹ, hoặc kéo ngang ngay trên tên thanh.
- **Masking**: AI tự chọn **Chủ thể** hoặc **Nền**, rồi chỉnh màu và ánh sáng riêng từng phần. Chép sang ảnh khác thì AI tìm lại chủ thể của ảnh đó (xem mục *Công cụ (dải ngay dưới histogram)*).
- **Đều sáng** trong Smart Deflicker: cân ánh sáng trong từng ảnh, chỗ xa đèn sáng lên, chỗ gần đèn dịu xuống (xem mục *Smart Deflicker*).
- **Đồng bộ màu** (Ctrl+Alt+M): đưa màu và độ sáng của cả loạt về giống ảnh đang xem, kể cả ảnh chụp ở góc khác (xem mục *Đồng bộ màu cả loạt*).
- **Develop nhanh hơn**: phần chỉnh màu và khử nhiễu tính bằng Rust trên mọi nhân CPU.
- **Đã bỏ** gợi ý crop và trợ lý AI Claude. **Tab Edit tạm gỡ**: ảnh đã có thiết kế vẫn xuất đúng.

Các bản trước: xem file `CHANGELOG.md` hoặc mục Releases trên GitHub.

## Các tính năng dùng khi nhận và lọc ảnh

**Xuất ảnh**
- **Ctrl+Shift+E**: xuất ngay theo thiết lập lần trước. Lần đầu (chưa có thiết lập) thì mở tab Export. Muốn lần nào cũng xem lại: tích **"Ctrl+Shift+E mở tab này"** trong tab Export.
- **Ctrl+Alt+Shift+E** hoặc File → **Xuất...**: luôn mở tab Export.

**Lọc theo cờ và xoá ảnh bị loại**
- Thanh lọc trên lưới có 3 chip cờ: **⚑** (có Tag), **⚐** (không cờ), **✕** (bị loại). Bấm nhiều chip để xem kết hợp, bấm lại để bỏ.
- **Delete** (hoặc Ctrl+Backspace, nút **Xoá n ảnh bị loại** ở panel Lọc hỗ trợ, nút thùng rác trên thanh lọc, File → **Xoá ảnh bị loại...**): chọn **Chuyển vào Thùng rác** (khôi phục được) hoặc **Chỉ bỏ khỏi danh sách** (file vẫn còn trên ổ). Nếu ổ không có Thùng rác (USB, ổ mạng), ảnh được chuyển vào `<thư mục ảnh>/.autoedit/thung_rac`.

**Huỷ tác vụ đang chạy**: mỗi dòng trên thanh **Activity** (góc trên trái) có nút **✕**: dừng xuất ảnh, upload FTP và cả **phân tích ảnh**.

**Ảnh trùng và Stack** (panel **Lọc hỗ trợ** → **Ảnh trùng**)
- Nhận diện ảnh trùng viết lại theo **giờ chụp**: hai ảnh cùng máy chụp cách nhau tối đa **0,7 giây** (chỉnh 0,1–5 giây ở ô "Cách nhau tối đa") mới được so nội dung. Mỗi tấm chỉ so với tấm ngay trước nó, và một nhóm kéo dài tối đa 10 giây. Ảnh khác cảnh mà mép khung giống nhau không còn bị gộp nhầm.
- Bật bằng ô tích **Ảnh trùng** trong mục Tiêu chí (mặc định tắt). Cách nhận diện: **Loạt chụp liên tiếp** (chỉ theo giờ chụp) · **Ảnh trùng** (giờ chụp + nội dung, độ nhạy Thấp / Vừa / Cao).
- **Tự stack ảnh trùng** (mặc định bật): ảnh trùng xếp chồng thành một ô, **ảnh tốt nhất nằm trên**. Ô stack có huy hiệu **⧉ n** và hai lớp khung phía sau. Ô **Giữ / loạt** = "Không lọc" (0): không loại ảnh nào, chỉ xếp stack.
- Nhấp huy hiệu **⧉ n** hoặc phím **S** để mở / gộp stack. Khi mở, mỗi ảnh có số thứ tự **1/n, 2/n...**
- **Ctrl+K**: gom các ảnh đang chọn thành một stack. **Ctrl+Shift+K**: **Unstack** (tách các ảnh ra, lần lọc sau không gom lại). Menu Image → **Stack (ảnh trùng)** có thêm Mở / Gộp tất cả stack.

**AI Auto Tone (Develop → Basic, Ctrl+U)**: nút **✨ AI Auto Tone** dưới chữ "Tone" (Quick Develop → **✨ AI Auto** cũng dùng nó). Một lần bấm, AI làm 4 việc, tất cả chạy trên máy, không cần mạng, khoảng 0,6 giây mỗi ảnh:
  1. **Nhận diện ảnh**: loại cảnh (đá bóng, trong nhà, sân khấu...) bằng mô hình EfficientNet-Lite0, khuôn mặt, và ảnh chụp trong nhà hay ngoài trời. Ảnh đã áp preset có tên *nhà thi đấu*, *trong nhà*, *futsal*, *indoor*, *gym* thì luôn tính là trong nhà.
  2. **Dự đoán độ sáng theo phong cách CES**: mô hình học từ 858 ảnh ban đã chỉnh.
     - **Đo sáng theo da người, không kể nền**: phần sáng của da (trán, gò má) về khoảng **76 IRE**, giữa khuôn mặt khoảng 60 IRE. Đó là mức đo được trên ảnh đã chỉnh ưng ý. Nền tối cứ để tối. Nhiều người thì lấy trung bình các khuôn mặt chính, người ở xa không tính.
     - **Ngược sáng, trời cháy**: nâng cả ảnh cho đủ sáng mặt thì nền trắng xoá, nên app giữ nền như ảnh gốc rồi nâng riêng màu da: kéo **Luminance** kênh **Cam** và **Đỏ** trong **Color Mixer**, còn thiếu thì thêm **Shadows**. Không dùng mask nên không có viền quanh người. Muốn mặt sáng thêm thì kéo tiếp Luminance kênh Cam, hoặc tăng **Mức** ở khối **Da người**. Khung có nhiều màu gỗ, đất thì app nâng nhẹ tay hơn. Áo cam trong khung cũng sáng lên một chút.
     - Ảnh không thấy mặt nào thì đo cả khung như trước.
     - **Ảnh trong nhà**: giữ dáng biểu đồ của chính ảnh, điểm sáng nhất dừng ở khoảng 87 %, nên biểu đồ lệch nhẹ sang trái và tường, áo trắng còn chi tiết.
  3. **Đặt các thanh** Exposure / Contrast / Highlights / Shadows / Whites / Blacks (+ Vibrance). Kết quả là thanh kéo, sửa tiếp được. Dòng chữ nhỏ dưới nút cho biết AI nhận ra gì.
  4. **Cộng thói quen của bạn** (xem dưới).

  **Học thói quen của bạn**: chạy AI Auto Tone hoặc FULL AUTO, kéo lại các thanh Basic theo ý bạn (trong Develop, hoặc bằng nút + − ở Quick Develop), rồi làm tiếp ảnh khác. App nhớ bạn đã kéo thêm bao nhiêu ở từng thanh. Lần sau, số đó được **cộng thẳng vào kết quả**, và dòng chữ dưới nút ghi rõ cộng gì, ví dụ *cộng thói quen của bạn: Exposure +0.25, Shadows +8*.
  - Mỗi **loại cảnh** (đá bóng đêm, chạy bộ ban ngày, trong nhà...) có thói quen riêng. Cảnh chưa gặp thì dùng thói quen chung, nhẹ tay hơn.
  - Một ảnh thì AI chỉ theo một phần, để một tấm cá biệt không kéo cả loạt. Khoảng 4 ảnh cùng loại là theo hơn nửa, trên chục ảnh là gần đủ. Đổi gu thì vài chục ảnh sau AI đổi theo.
  - Ảnh bạn **giữ nguyên** số của AI khi xem trong Develop, hoặc đem **xuất**, được tính là đồng ý. Nhờ vậy sửa 5 tấm hỏng trong 200 tấm không làm AI tưởng tấm nào cũng cần sửa.
  - **Không tính** là gu của bạn: Undo về trước khi chạy AI, Reset, áp preset, dán hoặc đồng bộ thiết lập từ ảnh khác, ảnh trong chế độ Learn.
  - Trời, đèn sắp cháy thì phần kéo sáng được bớt lại; bạn vẫn kéo sáng nhiều lần ở loại cảnh đó thì AI làm theo.
  - Nút **⋯** cạnh AI Auto Tone: xem đã học gì, bật / tắt học, bật / tắt cộng, **xuất / nhập** ra file để chia sẻ trong ban, quên hết. Dữ liệu nằm ở `presets/ai_style.json` trên máy bạn, chỉ gồm số liệu, không có ảnh.

  Thử với "người dùng ảo" lần nào cũng chỉnh lại đúng một kiểu, trên ảnh chạy bộ chưa dùng để học: người thích sáng hơn 0,35 EV, AI theo được 55 % sau 4 ảnh và 85 % sau 18 ảnh; người thích tối hơn 0,3 EV, 66 % và 96 %.

  **Đo hiệu quả** (sai số độ sáng ΔL trong không gian Lab, càng nhỏ càng tốt; 150 ảnh không dùng để học, bị làm hỏng phơi sáng / tương phản / màu ngẫu nhiên rồi cho tự khôi phục):

  | | Ảnh hỏng | Auto cũ | AI v1 | **AI v2 (hiện tại)** |
  |---|---|---|---|---|
  | Sai số toàn ảnh | 9,76 | 7,03 | 6,74 | **3,13** |
  | Sai số vùng mặt | 13,66 | 7,73 | 7,36 | **2,97** |
  | Số ảnh bị làm tệ hơn | | 32/150 | 28/150 | **2/150** |

  - Bài đo này cho biết AI bắt được phong cách CES tốt tới đâu, vì ảnh đích là ảnh ban đã chỉnh. Ảnh học gần như toàn bóng đá.
  - Với cảnh lạ (quán cà phê, sân khấu, lễ), AI tự nhận ra và **chỉnh thận trọng** hơn. Ở ảnh quán cà phê bạn gửi, v2 lệch Auto của Lightroom Classic nhiều hơn v1 (2,80 so với 1,31) vì nó theo gu CES: mặt người sáng hơn. Chỉnh lại vài ảnh loại đó là AI học theo.
  - **Tự áp cho ảnh Live Ingest**: tab Culling → Quick Develop → tích **"Tự AI Auto Tone cho ảnh Live Ingest"**.

**Auto Tone (Develop) viết lại**: mỗi ảnh tự tính riêng Exposure, Contrast, Highlights, Shadows, Whites, Blacks và Vibrance theo biểu đồ sáng của chính nó, ưu tiên vùng giữa ảnh (chủ thể). Ảnh khác nhau cho số khác nhau, kết quả gần với Auto của Lightroom Classic trên ảnh mẫu của CES. Phím Ctrl+U như cũ.

**Color Mixer → nút AUTO**: tự chỉnh từng dải màu (Hue, Saturation và một chút Luminance) của ảnh đang xem về màu tự nhiên (da, trời, cỏ), giảm dải màu quá rực. **Reset** cạnh tên Hue, Saturation hoặc Luminance đưa riêng mục ấy về 0. Không cần ảnh mẫu. Cân bằng trắng (Temp / Tint) giữ nguyên; muốn chỉnh tự động thì dùng Ctrl+Shift+U. Ctrl+Z để hoàn tác.

**Live Ingest**
- Ngay dưới nút Live Ingest có **📂 Chọn thư mục Live Ingest...** và **⚙ Cài đặt Live Ingest...**
- **Thư mục con** (vd 2 máy ảnh cùng đẩy ảnh lên máy chủ FTP, mỗi máy một thư mục CamA, CamB):
  - **Gộp chung, sắp theo giờ chụp** (mặc định) hoặc **sắp theo tên file**.
  - **Mỗi thư mục con một tab riêng**: trên lưới hiện thanh tab "Tất cả · CamA · CamB", mỗi tab là một phiên riêng như Photo Mechanic.
  - **Gộp chung, ảnh mới nhận luôn nằm cuối**: không xét giờ chụp. Hợp khi các máy ảnh lệch giờ nhau.
  - **Không theo dõi thư mục con**.
- **Ảnh bị chép đè cùng tên**: **Cập nhật** (phân tích lại, giữ chỉnh màu / cờ / sao) hoặc **Bỏ qua**.
- **Khi xuất, thêm tên thư mục con vào tên file** (CamA/DSC_0001 → CamA_DSC_0001.jpg) để 2 máy không trùng tên.
- **Tự chỉnh ảnh mới**: ba ô tích trong Quick Develop, cũng có ở ⚙ Cài đặt Live Ingest. Mặc định tắt.
  - **AI Auto Tone**: đặt độ sáng cho từng ảnh vừa vào (xem *AI Auto Tone*).
  - **FULL AUTO**: khử nháy đèn, AI Auto Tone, màu da, khử nhiễu cho từng ảnh vừa vào. Đã gồm AI Auto Tone. Không tự xuất.
  - **Trắng da**: da mọi người trong ảnh vừa vào được làm trắng hồng nhẹ (mức 30, kiểu Tự nhiên). FULL AUTO đã gồm việc này; ô này để dùng cùng AI Auto Tone hay preset.
  - Ảnh vào dồn dập thì xếp hàng làm lần lượt, bạn vẫn lọc và chỉnh ảnh khác bình thường.
- **Chép thêm một bản sang** (tuỳ chọn): mỗi ảnh mới nhận được chép thêm sang thư mục bạn chọn, giữ thư mục con của từng máy. Ảnh có sẵn từ trước không được chép.
- **Ảnh đang xem đứng yên**: ảnh mới vào không làm đổi ảnh đang chọn. Nếu ảnh đang xem bị tự loại hoặc bị gom vào stack, nó vẫn hiện cho tới khi bạn chuyển sang ảnh khác.
- **Preset khi nhập**: chọn một preset Develop (có sẵn, theo ảnh mẫu, hoặc của bạn) để tự áp cho mọi ảnh mới vào (Live Ingest, Ingest, mở thư mục). Ô chọn nằm ở cột trái Culling, trong Quick Develop (có ô tích bật / tắt), hộp Ingest và Cài đặt Live Ingest; đổi ở một nơi thì các nơi kia đổi theo.

**Photo Merge** (menu Image → Photo Merge, chọn 2 ảnh trở lên)
- **HDR (Ctrl+H)**: ghép các ảnh chụp bù trừ sáng (bracketing). Tự căn chỉnh rung tay, **Deghost** bỏ bóng người / vật di chuyển.
- **Panorama (Ctrl+M)**: ghép ảnh chụp lia ngang / dọc. Phép chiếu **Spherical** (chiếu cầu, góc rộng) hoặc **Flat / Scan** (phẳng: tài liệu, bảng, tường), **Auto Crop** cắt viền trống.
- **HDR Panorama**: mỗi vị trí chụp một bộ bracketing; app tự chia bộ theo bù sáng EXIF, ghép HDR từng bộ rồi ghép panorama.
- Cửa sổ có ảnh xem trước. Kết quả lưu cạnh ảnh đầu tiên (`tên-HDR.jpg`, `tên-Pano.jpg`, `tên-HDR-Pano.jpg`), kèm EXIF của ảnh giữa, tự vào danh sách và được chọn. Ghép chạy nền, xem tiến độ trên thanh Activity.

**Tab Retouch**: tab thứ 4 (Ctrl+Alt+4). Xem mục *Tab Retouch*.

**Tăng tốc GPU**: app **tự bật**. Lần chạy đầu (và mỗi khi đổi card) app đo ngầm vài giây rồi bật nếu GPU nhanh hơn CPU; máy không có GPU rời thường giữ CPU. Kết quả ghi ở nhật ký. Muốn tự quyết: ⚙ Cài đặt → **Tăng tốc GPU (OpenCL)**, app sẽ giữ theo lựa chọn của bạn. Tăng tốc phần làm mờ / khử nhiễu của preview Develop và khi xuất.

**Dò mặt, dò người, tách da, vùng cháy bằng GPU** (Windows): lần đầu chạy cả loạt ảnh sau mỗi lần cập nhật, app đo từng mô hình bằng CPU và bằng GPU (DirectML) rồi chọn cách có lợi. Kết quả đo hiện ở ⚙ Cài đặt → *Hiệu năng*. Bỏ tick ô **Dò mặt, dò người, tách da dùng GPU** để luôn dùng CPU; tick lại thì app đo lần nữa. Đọc file JPG và đo nét vẫn do CPU làm, nên có GPU mạnh thì tổng thời gian cũng chỉ giảm một phần.

## Giao diện Culling (tối, kiểu Library của Lightroom Classic)

Tab Culling dùng giao diện tối giống Library của LrC (cùng tông với tab Develop): panel xám đậm, nút bo góc, ô chọn không viền, thanh cuộn mảnh. Cách thao tác và phím tắt vẫn như Photo Mechanic. Cửa sổ xem ảnh lớn (Space) cũng dùng giao diện tối.

- **Menu** (File / Edit / Image / View / Tools / Help) giống Photo Mechanic. File có mọi việc với file ảnh: mở, Ingest, nhận từ FTP, trình chiếu, đổi tên, chép / chuyển, xoá, lưu thành file mới, mở bằng app khác, upload, xuất, in (xem mục *Đổi tên, lưu, in, trình chiếu*). Sang tab Develop thì thanh menu đổi sang bộ riêng của Develop. **Ctrl+E** mở ảnh đang chọn bằng app ngoài (như "Edit in Photoshop" của LrC).
- **Cột trái gồm các panel thu gọn được như Library của Lightroom**: nhấp thanh tiêu đề (▾ / ▸) để mở hoặc thu gọn; panel thu gọn chỉ còn thanh tiêu đề. Panel đang mở luôn hiện đủ các dòng; cột dài hơn màn hình thì lăn chuột để cuộn cả cột. App nhớ panel nào đang mở. Thứ tự: Thao tác nhanh · **Lọc hỗ trợ (Assisted Culling)** · Quick Develop · Tác vụ.
- **Panel "Thao tác nhanh"** (cột trái) gồm các mục thu gọn được (nhấp ▾ / ▸ ở tên mục, app nhớ trạng thái):
  - **NHẬP ẢNH**: Mở thư mục, **Ingest**, **Live Ingest** (nút sáng lên khi đang chạy), **Nhận ảnh từ máy chủ FTP**.
  - **XUẤT & GỬI**: tab Export, Xuất ảnh Tag, Chép / chuyển ảnh, **FTP Upload**, Cài đặt FTP, và ba ô **Gắn logo**, **Xuất ngay khi Tag**, **Tự upload FTP sau khi xuất**.
  - **CÀI ĐẶT**.
- Mục **LỌC & MÀU** cũ đã gộp vào panel **Lọc hỗ trợ** (mục con **▸ Màu**: đích Auto màu, Bù màu theo máy, Preset màu..., Hiệu chỉnh màu theo máy...).
- **Quick Develop** (giữa cột trái, cũng có trong cửa sổ xem lớn), giống Quick Develop của Lightroom: chỉnh nhanh cho nhiều ảnh mà không cần vào tab Develop.
  - **FULL AUTO**: nháy đèn, tone, màu da, nhiễu trong một lần bấm (xem mục *FULL AUTO*).
  - **Áp cho**: *Ảnh đang chọn* hoặc *Tất cả ảnh đang hiện* (theo bộ lọc hiện tại, ví dụ chỉ ảnh đã Tag).
  - **Saved Preset**: áp một preset chỉnh tay đã lưu ở tab Develop.
  - **White Balance**: Như lúc chụp / Auto (theo ảnh mẫu) / Trời mây / Bóng râm / Đèn sợi đốt / Đèn huỳnh quang / Flash. Bấm ◀ để mở thêm Temp, Tint.
  - **Tone Control**:
    - **Auto**: Auto Tone cho từng ảnh. Phần mềm tự tính Exposure / Highlights / Shadows / Whites / Blacks riêng cho mỗi ảnh, sau đó vẫn sửa được ở tab Develop. Ảnh vốn đã sáng vừa thì gần như giữ nguyên.
  - **Color Mixer → Auto**: tự chỉnh từng kênh màu (da, cỏ, trời...) riêng cho từng ảnh, giống nút **Auto** của Color Mixer trong Develop. Cân bằng trắng và các thanh sáng tối giữ nguyên.
    - Bấm **◀ / ▼** ở Tone Control để thu gọn (chỉ Exposure, Clarity, Vibrance) hoặc mở chi tiết (Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Clarity, Vibrance, Saturation).
  - **Nút « ‹ › »**: cộng / trừ **tương đối** vào thiết lập hiện có của từng ảnh, như Lightroom. Exposure: ‹ › = 1/3 stop, « » = 1 stop. Các thanh khác: ‹ › = 5, « » = 20.
  - **Reset All**: xoá chỉnh tay. **↶ Hoàn tác**: lùi lại các lần áp gần nhất (tối đa 20 lần).
  - Ảnh đã xuất mà bị chỉnh lại thì có dấu **↻**. App không tự xuất, bấm xuất khi bạn muốn file mới.
- **Bảng "Tác vụ"** (dưới cột trái): thanh tiến độ phân tích / xuất / FTP và nhật ký.
- **Thanh trên lưới**: kéo cỡ ô ảnh (Ctrl+= / Ctrl+-), Sắp xếp, Đảo ngược, Hiện (Tất cả / Đã Tag / Bị loại / nhóm ảnh lặp...), tìm tên file, và các chip lọc **0★–5★** và **nhãn màu** (bấm nhiều chip để lọc kết hợp, bấm lại để bỏ).
- **Lưới ảnh** kiểu ô mở rộng (Expanded Cells) của LrC: ô xám bo góc, ô đang chọn sáng hơn. Dải trên: số thứ tự mờ lớn, tên file, giờ chụp + độ nét, các huy hiệu (LOẠI, ⧉ nhóm lặp, ✓ đã xuất, FTP...). Dải dưới: **cờ** ở góc trái (nhấp để Tag / bỏ Tag; cờ đỏ có dấu X = bị loại), sao ở giữa, nhãn màu và dấu **±** (đã chỉnh), ✂ (có crop) ở góc phải. Ảnh bị loại mờ đi và có dấu X đỏ.
- **Ô preview** bên phải:
  - **⇱ Tách ra**: thành cửa sổ riêng (kéo sang màn hình thứ 2). Đóng cửa sổ đó hoặc bấm **⇲ Gắn lại** để đưa về.
  - **» Thu gọn** (phím **P**): ẩn đi cho lưới rộng hơn. Bấm nút **Preview** ở cuối thanh lọc để hiện lại.
  - **⛶ Xem lớn** (phím **Space**): mở cửa sổ xem ảnh lớn, xem mục dưới.

### Cửa sổ xem ảnh lớn (Space), giống Preview của Photo Mechanic

Bấm **Space** ở lưới (hoặc nhấp đúp vào ảnh) để mở; **Space** hoặc **Esc** để đóng. Bố cục: thanh công cụ trên cùng, ảnh lớn ở giữa, filmstrip dưới đáy, cột panel bên phải (ẩn/hiện được bằng nút Filmstrip / Panel):
- **Info**: ngày giờ chụp, máy, ống kính, tiêu cự, ISO, khẩu, tốc, bù sáng, chế độ chụp, cỡ ảnh, điểm nét chủ thể và mặt (0–100), số mặt, điểm, nhóm ảnh lặp, lý do bị loại.
- **Lọc nhanh**: Tag, Loại, 0–5 sao, nhãn màu. Tích **"Tự sang ảnh kế sau khi Tag / Loại / chấm sao"** (cũng có trong menu Image) để lọc liên tục: mỗi lần bấm phím là ảnh tự chuyển sang tấm kế.
- **Auto cho ảnh này** (preset auto riêng từng ảnh, áp cho mọi ảnh đang chọn):
  - **Auto màu / sáng**, **Gắn logo**: Theo chế độ / Bật / Tắt.
  - **Đích màu**: theo đích chung, màu mặc định, hoặc một preset màu bất kỳ. Ví dụ ảnh chụp trong nhà dùng preset "Futsal", ảnh ngoài trời dùng preset khác.
  - **Preset chỉnh tay**: các preset đã lưu ở tab Develop, nhấp đúp để áp.
  - **Về theo cài đặt chung**: bỏ hết tuỳ chọn riêng.

  Các tuỳ chọn này được dùng cả khi xem bản chỉnh (E) lẫn khi xuất.
- **Crop**: Crop (C), tỉ lệ, Copy / Paste crop sang các ảnh đang chọn, Xoá.
- **Zoom**: Vừa khung / 25% / 50% / 100% / 200%. Phím **Z**, hoặc nhấp đúp vào ảnh để zoom 100% đúng chỗ nhấp (kiểm tra nét). Kéo chuột hoặc lăn chuột để di chuyển. Khi zoom, phần mềm giải mã ảnh gốc đầy đủ; ảnh kế tiếp vẫn giữ mức zoom và vị trí.
- **Histogram** của ảnh đang xem (gốc hoặc bản chỉnh).

Mọi phím tắt lọc ảnh (T, X, 0–5, 6–9, `, C, E, Z, ← →, Ctrl+Shift+E, Ctrl+U...) đều dùng được ngay trong cửa sổ này.
- **Thanh trạng thái**: số ảnh đang chọn (MB), Tag / Loại / Đã xuất, Live Ingest, thư mục đang mở.

### Ingest (chép ảnh từ thẻ nhớ)

**Ảnh đã có trên máy** thì dùng **Mở thư mục làm việc** (Ctrl+O). **Ảnh trên thẻ nhớ** thì dùng **Ingest** (Ctrl+G) để chép vào máy trước. Cắm thẻ vào là cửa sổ Ingest tự mở. Lỡ chọn thẻ bằng Mở thư mục, app cũng nhận ra và mở Ingest; muốn xem thẳng trên thẻ thì bấm nút mở thẻ trong cửa sổ đó.

| Mục | Làm gì |
|---|---|
| **Nguồn** | Thẻ nhớ (tự liệt kê, tích nhiều thẻ một lúc được), thư mục bất kỳ, **máy chủ FTP** (xem bên dưới), hoặc ảnh đang chọn trong lưới (**File → Ingest từ ảnh đang chọn**) |
| **Chỉ chép ảnh chưa nhập lần nào** | App nhớ ảnh đã nhập, cắm lại thẻ cũ thì chỉ chép phần chụp thêm |
| **Tự chép ngay khi cắm thẻ** | Không hỏi, chép theo đúng các mục đang đặt. Mặc định tắt |
| **Thư mục con ở nguồn** | Gộp hết vào một chỗ, hoặc giữ nguyên như trên thẻ / máy chủ |
| **Chép ảnh** | Thẳng vào thư mục đích, vào thư mục theo ngày chụp, thư mục tự đặt tên, hoặc ngày + tên |
| **Nơi lưu** | Thư mục chính và **Bản sao** (vd ổ cứng ngoài). Một nơi lỗi thì nơi kia vẫn chép tiếp, app báo số lỗi |
| **Lọc file** | Chỉ ảnh đã khoá trong máy (Protect), chỉ ảnh không khoá; chỉ RAW, chỉ JPG. Ảnh khoá vào app được Tag sẵn |
| **Ghi caption theo mẫu** | Điền caption, tên giải, người chụp... cho mọi ảnh bằng mẫu đã lưu ở cửa sổ Caption |
| **Đổi tên ảnh thành** | Mẫu có biến `{ten}` `{so}` `{ngay}` `{nam}` `{thang}` `{ngaythang}` `{gio}` `{may}` `{thumuc}`. RAW, JPG, XMP của một tấm luôn chung một tên |
| **Áp preset Develop** | Màu áp ngay cho ảnh vừa vào |

Phần **Sẽ chép** đếm số ảnh, dung lượng và kiểm tra ổ đích còn đủ chỗ không. Ảnh được chép nền ba tấm một lúc (ghi file tạm `.part` rồi đổi tên), nên hiện dần vào lưới trong lúc đang chép và không bao giờ đọc phải file chép dở. Tiến độ và nút huỷ ở thanh Activity.

**Nguồn là máy chủ FTP**

1. Ở mục Nguồn chọn **Máy chủ FTP**, điền máy chủ, cổng, tài khoản, mật khẩu (tích **FTPS** nếu máy chủ yêu cầu) rồi bấm **Kết nối**.
2. Cây thư mục hiện ra. Bấm mũi tên để mở nhánh, bấm vào thư mục có ảnh. App đếm ảnh trong đó, tính cả thư mục con nếu ô **Lấy cả ảnh trong thư mục con** đang tích.
3. Chọn nơi lưu và các mục còn lại như khi chép từ thẻ, rồi bấm **Ingest**.

- Ngày chụp chỉ đọc được sau khi ảnh về máy. Vì vậy dòng **Tới** tạm lấy ngày ghi trên máy chủ, còn ảnh được xếp vào thư mục theo ngày chụp thật. Số thứ tự khi đổi tên đi theo tên file, không theo giờ chụp.
- Đứt mạng thì app tự nối lại và tải tiếp phần dở. Mất hẳn máy chủ thì app dừng và báo; bấm Ingest lại là chỉ tải phần còn thiếu.
- Máy chủ không cho biết ảnh nào được khoá trong máy ảnh, nên mục lọc ảnh khoá bị mờ.
- App chỉ đọc, không xoá hay sửa gì trên máy chủ. Lần sau mở cửa sổ, app nối sẵn tới thư mục cũ.
- Muốn ảnh **tự về liên tục** trong lúc đang chụp thì dùng mục *Nhận ảnh từ máy chủ FTP* bên dưới. Ingest là tải một lượt.

Không muốn cửa sổ tự mở: **Cài đặt → Chung**, bỏ tích **Tự mở cửa sổ Ingest khi cắm thẻ nhớ**.

### Máy ảnh gửi ảnh thẳng vào app

**File → Máy ảnh gửi ảnh vào app...** (cũng ở cột trái, mục Nhập ảnh). App tự làm một máy chủ FTP nhỏ, máy ảnh có Wi-Fi hoặc cổng mạng gửi ảnh thẳng vào máy tính. Không cần phần mềm nào khác, không cần Internet.

1. Cho máy ảnh và máy tính vào **cùng một mạng**: cùng Wi-Fi, cùng bộ phát, hoặc máy tính nối vào điểm phát của điện thoại.
2. Chọn thư mục **Lưu vào**, bấm **Bật**. Windows hỏi về tường lửa thì bấm **Cho phép (Allow access)**.
3. Trong menu FTP của máy ảnh, tạo một máy chủ mới kiểu **FTP** (không phải FTPS hay SFTP), nhập đúng bốn dòng app đang hiện: **địa chỉ IP, cổng, tên đăng nhập, mật khẩu**. Thư mục đích để trống hoặc "/".
4. Bật gửi ảnh tự động trên máy ảnh. Chụp xong, ảnh hiện trong lưới.

- Đóng cửa sổ này thì app vẫn nhận. Thanh trạng thái dưới cùng ghi số máy đang nối và số ảnh đã nhận. Bấm **Tắt** hoặc thoát app để dừng.
- **Nhiều máy ảnh**: dùng chung bốn dòng đó. Đặt thư mục đích khác nhau trên từng máy (ví dụ `/MAY1`, `/MAY2`) để ảnh chia theo máy; Live Ingest có thể mở mỗi máy một tab.
- App chỉ nhận ảnh JPG, HEIF và RAW. Video bị từ chối, có ghi trong nhật ký.
- Ảnh gửi dở vì rớt mạng không lọt vào lưới; máy ảnh gửi lại là được. Ảnh trùng tên nhưng khác nội dung được thêm `-2`, không đè.
- Máy ảnh chỉ gửi vào được, không xem, không tải và không xoá được gì trong máy tính. App chỉ nhận kết nối từ mạng nội bộ.
- Mật khẩu giữ nguyên giữa các lần mở app để khỏi nhập lại vào máy ảnh; muốn đổi thì bấm **Đổi mật khẩu khác** lúc đang tắt. FTP không mã hoá, nên dùng mạng của riêng bạn, tránh Wi-Fi công cộng.

**Máy ảnh báo không nối được?** Xem theo thứ tự: hai máy có cùng một mạng không; địa chỉ trong app có đổi không (bộ phát có thể cấp địa chỉ mới mỗi lần nối); tường lửa Windows đã cho CES Studio qua chưa; Wi-Fi khách sạn, trường học thường chặn các máy thấy nhau, khi đó dùng điểm phát của điện thoại.

### Nhận ảnh từ máy chủ FTP

**File → Nhận ảnh từ máy chủ FTP...** (cũng ở cột trái, mục Nhập ảnh). Dùng khi máy ảnh gửi ảnh lên máy chủ, hoặc người khác đẩy ảnh lên đó. App nối thẳng tới máy chủ, không cần FileZilla hay phần mềm nào khác.

1. Điền máy chủ, cổng, tên đăng nhập, mật khẩu, tích **FTPS** nếu máy chủ yêu cầu, rồi bấm nối. Cây thư mục trên máy chủ hiện ra.
2. Chọn thư mục có ảnh và chọn nơi **Lưu vào** trên máy.
3. Chọn tải mọi ảnh đang có hay chỉ ảnh mới từ lúc này, bao lâu xem một lần (mặc định 3 giây), tải mấy ảnh cùng lúc.
4. Bấm bắt đầu. Ảnh về tới đâu hiện trong lưới tới đó, có áp preset nếu bạn chọn.

- App **chỉ đọc** máy chủ: không xoá, không đổi tên gì trên đó.
- Ảnh máy ảnh đang gửi dở thì app chờ đủ rồi mới lấy. Mất mạng thì tự nối lại và tải tiếp phần còn thiếu.
- Bật / tắt nhanh theo thiết lập lần trước: **File → Đang nhận ảnh từ FTP**.
- Mật khẩu lưu dạng chữ thường trong `config.json` trên máy.

### Đổi tên, lưu, in, trình chiếu (menu File)

- **Đổi tên ảnh** (Ctrl+M): đổi hàng loạt theo mẫu, xem trước tên mới trước khi làm. RAW, JPG và `.xmp` cùng tên đổi chung; sao, cờ, chỉnh màu, thiết kế đi theo. Đổi nhầm thì **Hoàn tác đổi tên / chuyển ảnh**.
- **Lưu ảnh thành...** (Ctrl+S): lưu bản đã chỉnh, crop, có logo thành file mới, tự chọn tên và nơi lưu.
- **Mở bằng app khác...** (Ctrl+Alt+E): dựng bản đã chỉnh đặt cạnh ảnh gốc rồi mở bằng Photoshop, Affinity Photo... Chọn ứng dụng, định dạng, tên file ở **Cài đặt → Mở app ngoài**. Bản JPEG hiện luôn trong lưới, xếp chung stack với ảnh gốc và tự cập nhật khi bạn lưu ở app kia.
- **Trình chiếu** (Ctrl+Alt+L): chiếu toàn màn hình. Space dừng / chạy, ← → chuyển ảnh, 1–5 chấm sao, T để Tag, Esc thoát. Đang Live Ingest thì ảnh vừa chụp hiện lên ngay.
- **In ảnh** (Ctrl+P): 1 đến 30 ảnh mỗi trang, có xem trước, kèm tên file hoặc caption, hoặc lưu thành PDF. **Thiết lập trang in** (Ctrl+Shift+P) chọn máy in và khổ giấy.
- **Thư mục hay dùng** và **Mở gần đây**: mở lại nhanh.
- **Xoá ảnh đang chọn** (Ctrl+Delete) khác với **Xoá ảnh bị loại** (Delete): cả hai đều hỏi trước rồi mới chuyển vào Thùng rác.

### Chép ảnh sang thư mục khác

**Ctrl+Y**, nút **Chép ảnh sang thư mục** (cột trái, mục Xuất & gửi) hoặc nút **Chép ảnh đạt sang thư mục** (panel Lọc hỗ trợ):
- **Chép**: ảnh đang chọn, ảnh đạt sau khi lọc, ảnh đã Tag, ảnh có sao, hoặc ảnh đang hiện trong lưới (theo bộ lọc). Có số ảnh của từng nhóm.
- **Vào thư mục**: chọn mới hoặc lấy từ danh sách gần đây; có thể tạo thêm thư mục con.
- **Nếu trùng tên**: giữ cả hai (thêm `_1`), bỏ qua, hoặc ghi đè.
- **Chuyển hẳn**: đưa file sang thư mục mới thay vì chép, hoàn tác được ở menu File.

App chép **file gốc**, không chép bản đã chỉnh màu (dùng Xuất cho việc đó). Việc chép chạy nền, xem tiến độ và huỷ ở thanh Activity. Khi chọn Chép, file ở thư mục cũ vẫn còn nguyên.

### Caption và thông tin ảnh

- **Ô caption dưới ảnh** (Ctrl+I): gõ rồi **Enter** để lưu, **Ctrl+Enter** để lưu và sang ảnh sau, **Shift+Enter** xuống dòng, **Esc** bỏ. Chuyển sang ảnh khác khi đang gõ thì phần đã gõ được lưu cho ảnh cũ.
- **Phím I**: caption, tiêu đề, từ khoá, người chụp, nguồn ảnh, bản quyền, địa điểm, thành phố, quốc gia. Chọn nhiều ảnh thì chỉ những mục bạn sửa được ghi vào tất cả.
- **Mẫu**: lưu các mục hay dùng (tên giải, sân, người chụp...) rồi điền lại bằng một lần chọn. **Dán lần trước** điền lại đúng những gì vừa lưu.
- **Biến**: `{ngay}` `{gio}` `{file}` `{may}` `{stt}` được thay theo từng ảnh.
- Ô **Tìm tên, caption** trên lưới tìm được cả caption, từ khoá, tiêu đề của các ảnh đã xem hoặc đã sửa thông tin trong app.

Caption lưu **vào file JPG gốc** theo chuẩn IPTC và XMP, nên Photo Mechanic, Lightroom, Photoshop đọc được. Dữ liệu ảnh được giữ nguyên, không nén lại. Nếu file gốc bị khoá, caption vẫn được nhớ trong app và có trong ảnh xuất. Ảnh xuất JPG tự kèm caption, theo mục Metadata của cửa sổ Export; sửa caption sau khi xuất thì file đã xuất cũng được cập nhật.

## Cài đặt (Windows): 1 click

1. Giải nén **đầy đủ** file zip ra một thư mục, ví dụ `Downloads\auto-photo-editor`. Không chạy thẳng trong cửa sổ xem zip.
2. Nhấp đúp **`Cai_Dat.bat`**. Bộ cài tự làm hết các việc sau:
   - tìm Python 3.10–3.13 trên máy; không có thì tự cài Python 3.12 (qua winget hoặc tải từ python.org);
   - chép app vào `%LOCALAPPDATA%\CES Studio` (không cần quyền Admin);
   - cài thư viện vào môi trường riêng của app (lần đầu 3–10 phút, cần mạng), rồi tự kiểm tra nhanh;
   - tạo shortcut **"CES Studio"** ngoài Desktop và trong Start Menu;
   - đăng ký app trong **Settings → Apps**.
3. Xong, bộ cài hỏi có mở app ngay không. Mỗi lần mở app sẽ hiện màn hình khởi động khoảng 5 giây với ảnh hoạt động của CES, nhấp chuột vào đó để vào app ngay khi nạp xong.
4. Đặt logo xuất ảnh vào `logo\logo.png` trong thư mục cài (PNG nền trong suốt; nhiều logo thì ghép sẵn thành 1 file).

**Cập nhật bản mới**: giải nén bản mới rồi nhấp đúp `Cai_Dat.bat` lần nữa. Bộ cài tự đóng app nếu đang mở (có hỏi trước). Cài đặt và FTP (`config.json`), preset, logo được **giữ nguyên**.

**Gỡ cài đặt (1 click)**: vào **Settings → Apps → CES Studio → Uninstall**, hoặc nhấp đúp **`Go_Cai_Dat.bat`** (trong thư mục cài hoặc thư mục giải nén). Bộ gỡ hỏi:
- **Có**: giữ lại cài đặt, FTP, preset và logo để lần cài sau dùng tiếp;
- **Không**: xoá sạch.

Shortcut và mục trong Settings luôn được xoá. Ảnh của bạn và thư mục `.autoedit\` trong các thư mục ảnh (sao, nhãn, chỉnh màu, thiết kế) **không bị đụng tới**.

Ghi chú:
- Nhật ký cài đặt nằm ở `%TEMP%\CES_Studio_cai_dat.log`. Gửi file này nếu cài bị lỗi.
- Chạy không cần cài (bản "xách tay"): nhấp đúp `Chay_Giao_Dien.bat` ngay trong thư mục giải nén. Cách này cần máy đã có Python, tick "Add Python to PATH".
- Tham số cho người quản trị: `Cai_Dat.bat -Quiet` cài không hỏi; `-Mode source` / `-Mode exe` chọn cách cài; `-Dir D:\APD` chọn thư mục khác. Bộ gỡ dùng `-Quiet` (giữ cài đặt) hoặc `-Quiet -Purge` (xoá sạch).

### Tạo file cài đặt .exe (giống các app trên thị trường)

Làm **một lần** trên một máy Windows có Python:

1. Nhấp đúp **`Dong_Goi_EXE.bat`**. Lần đầu mất khoảng 10–15 phút. Script tự làm 4 bước:
   - cài thư viện;
   - đóng gói app bằng PyInstaller;
   - tìm NSIS (chương trình miễn phí tạo file cài đặt), chưa có thì tự cài qua winget (Windows có thể hỏi quyền, bấm Yes);
   - tạo file cài đặt.
2. Kết quả:
   - **`dist\CES_Studio_Setup_<phiên bản>.exe`**: **file cài đặt duy nhất**, gửi cho cả đội (khoảng 200–250 MB).
   - `dist\CES Studio\CES Studio.exe`: bản chạy thẳng, không cần cài.

**Người dùng cài bằng file Setup.exe** (như cài các phần mềm khác):
- Nhấp đúp file Setup, rồi đi qua các bước:
  1. **Chào mừng**: màn hình có logo và tên CES Studio.
  2. **Chọn thành phần**: có tạo shortcut Desktop không.
  3. **Chọn thư mục**: mặc định `%LOCALAPPDATA%\CES Studio`, không cần quyền Admin.
  4. **Cài đặt**.
  5. **Hoàn tất**: tick "Mở app ngay".
- Có shortcut trong Start Menu (và Desktop nếu chọn). App có mục trong **Settings → Apps**, kèm biểu tượng, phiên bản và nhà phát hành.
- **Cập nhật**: chạy file Setup bản mới. Trình cài tự đóng app đang mở (có hỏi trước) và giữ nguyên `config.json` (cài đặt, FTP), preset, logo. Bản 1.0.1 trở về trước nằm ở thư mục `AutoPhotoDesk`: trình cài chuyển sang `CES Studio` rồi dọn thư mục, shortcut và mục Settings cũ.
- **Gỡ**: Settings → Apps → CES Studio → Uninstall. Trình gỡ hỏi giữ lại cài đặt hay xoá sạch. Ảnh và dữ liệu `.autoedit` trong các thư mục ảnh không bị đụng tới.
- Cài / gỡ im lặng cho người quản trị:
  - `CES_Studio_Setup_<phiên bản>.exe /S` cài không hỏi;
  - `uninstall.exe /S` gỡ và giữ cài đặt.

Ghi chú:
- **Đổi logo màn hình khởi động**: đặt file `splash_logo.png` (PNG nền trong suốt) cạnh `CES Studio.exe` (hoặc cạnh `run_gui.py`). Logo đóng kèm: `autoedit/assets/club_logo.png`. Biểu tượng app: `autoedit/assets/app.ico` (đổi xong thì đóng gói lại).
- File `.exe` tự đóng gói chưa có chữ ký số nên lần đầu Windows SmartScreen có thể hỏi: bấm **More info → Run anyway**. Một số phần mềm diệt virus báo nhầm với app đóng gói bằng PyInstaller; nếu bị chặn, thêm thư mục app vào danh sách loại trừ.
- `config.json`, `logo\`, `presets\` nằm cạnh file exe, sửa trực tiếp được.

## Cài đặt trên macOS và Linux

Có từ bản 1.9.1, đủ bốn tab như bản đầy đủ trên Windows. Tải ở mục Releases trên GitHub.

**macOS 13 trở lên**

1. Tải đúng file cho máy: chip Apple (M1, M2, M3...) dùng file `..._macOS_AppleSilicon.dmg`, máy Intel dùng `..._macOS_Intel.dmg`. Không rõ máy nào thì xem ở menu Apple → **About This Mac**.
2. Mở file, kéo **CES Studio** thả vào **Applications**.
3. App chưa có chữ ký của Apple nên lần đầu máy sẽ chặn:
   - macOS 15 trở lên: mở app, bấm **Done**, vào **System Settings → Privacy & Security**, kéo xuống cuối, bấm **Open Anyway**.
   - macOS 13, 14: trong Applications, giữ **Control** và nhấp vào CES Studio, chọn **Open**, rồi **Open** lần nữa.
4. Máy hỏi quyền vào thư mục ảnh, thẻ nhớ thì bấm **Allow**.

Phím tắt: chỗ nào sách ghi **Ctrl** thì bấm **⌘**, **Alt** thì bấm **⌥**. Phím F1 – F12 có thể phải giữ thêm **fn**.

**Linux 64 bit** (Ubuntu 22.04, Debian 12, Mint 21, Fedora 36 trở lên)

- Ubuntu, Debian, Mint: tải file `.deb`, nhấp đúp để cài, mở CES Studio trong menu ứng dụng. Gỡ như mọi app khác.
- Bản Linux khác: tải file `.tar.xz`, giải nén, nhấp đúp file `CES Studio`. Chạy `them_vao_menu.sh` để có biểu tượng trong menu.

**Khác bản Windows**

- Cài đặt, preset, logo nằm ở `~/Library/Application Support/CES Studio` (Mac) hoặc `~/.local/share/CES Studio` (Linux). Cài bản mới không đụng tới thư mục này.
- Xử lý ảnh bằng CPU, chưa dùng card đồ hoạ cho AI. Riêng Linux vẫn dùng được OpenCL cho các phép lọc.
- Máy ảnh gửi ảnh thẳng vào app: cổng FTP mặc định là **2121**, không phải 21. Nhập đúng số app đang hiện vào máy ảnh.
- Mã thành viên dùng chung với bản Windows, mỗi máy tính tính là một máy.
- Chưa có bản Lite.

## Trợ lý

Bấm nút **Trợ lý** (hình sói) cạnh dấu ? trên cùng, hoặc phím **F2**. Gõ tiếng Việt bình thường, có dấu hay không dấu đều được.

- **Hỏi**: "khử nhiễu là gì", "gắn logo ở đâu", "sao app tự xuất ảnh vậy". Dưới câu trả lời có nút **Chỉ cho tôi** (app mở đúng chỗ và làm sáng nút), **Làm luôn**, **Đọc thêm**.
- **Bảo làm**: lệnh áp cho ảnh đang chọn, trừ khi bạn nói "tất cả ảnh", "ảnh đã tag".
  - Kéo thanh: "tăng sáng 0.5", "giảm tương phản 10", "highlights -30 cho tất cả ảnh", "exposure về 0", "ảnh tối quá".
  - Tự động: "full auto", "trắng da 60", "khử nhiễu", "áp preset sân cỏ đêm", "sang đen trắng".
  - Lọc: "loại ảnh mờ", "loại ảnh cắt chân", "chọn 200 ảnh cầu thủ", "chỉ hiện ảnh đã tag", "chấm 4 sao".
  - Nhiều việc nối nhau: "chọn tất cả ảnh rồi full auto xong chấm 4 sao". Việc sau chờ việc trước xong.
- **Yêu cầu trọn gói**: nói một câu có nhiều ý, ví dụ "lọc ra 100 tấm ổn nhất, mỗi nhân vật 2, 3 tấm, khoảnh khắc đẹp, hậu kỳ đẹp, không cháy sáng, da trắng". Trợ lý viết lại thành kế hoạch đánh số; đúng ý thì bấm **Làm luôn**.
  - Nó hiểu: số tấm hoặc phần trăm, mỗi người mấy tấm, nét, trọn người, không nhắm mắt, không trùng, thấy rõ mặt, khoảnh khắc đẹp, chỉnh màu, da trắng, da mịn, khử nhiễu, không cháy sáng, gắn Tag, xuất.
  - Muốn đổi thì nói thêm "50 tấm thôi", "mỗi người 2 tấm", "không cần trắng da". Nói "thôi" là bỏ.
  - "Da trắng" là mức 45; "trắng nhẹ, tự nhiên" là 30; "thật trắng, trắng bật tông" là 60. Không nhắc tới da thì FULL AUTO vẫn làm mức 30 như thường.
  - "Không cháy sáng": chỉnh xong, app soi lại từng ảnh, tấm nào cháy thêm so với ảnh gốc thì hạ vùng sáng vừa đủ. Chỗ ảnh gốc đã trắng xoá thì cần *Vùng cháy (AI)*.
  - Thiếu người để giữ đúng "mỗi người 2 tấm" thì trợ lý lấy thêm cho đủ số và nói rõ.
- **An toàn**: lệnh chỉnh ảnh có nút Hoàn tác ngay dưới câu trả lời. Xuất, xoá, bỏ hết chỉnh sửa thì trợ lý hỏi và chờ bạn bấm nút.
- Nói như nhắn tin cũng được: "mặt tối thui", "cỏ vàng quá", "logo to quá", "app đơ". Trợ lý không chắc thì hỏi lại; bạn chọn đúng ý nào, lần sau nó nhớ câu đó.
- Mọi thứ chạy trên máy, không gửi câu hỏi hay ảnh đi đâu. Trợ lý chỉ rành việc trong app.

## Chế độ Learn

Nút **🎓 Learn** ở đầu cột trái tab Culling (hoặc Help → *Learn*). App hỏi bạn muốn học mô-đun nào:

| Mô-đun | Tab | Nội dung |
|---|---|---|
| **Nhập ảnh** | Culling | nhập ảnh, xem, chấm sao, lọc tự động, crop nhanh, Quick Develop |
| **Hậu kỳ ảnh** | Develop | preset, crop, xoá đốm, mask, từng thanh Basic đến Calibration, Smart Denoise, Smart Deflicker, copy và sync |
| **Retouch ảnh** | Retouch | xoá mụn, làm đều da, tạo khối khuôn mặt |
| **Xuất ảnh** | Export | nơi lưu, đặt tên, định dạng, kích thước, logo, FTP |

- App mở bộ 14 ảnh demo có sẵn, nhảy tới tab tương ứng, làm sáng từng thanh công cụ kèm lời giải thích.
- **▶ Xem thử**: app tự kéo thanh trên ảnh demo để thấy tác dụng. Bạn cũng kéo thử được ngay trên thanh đang sáng.
- **Tiếp / Quay lại** hoặc phím → ←. Bấm tên công cụ trong bong bóng để nhảy tới công cụ đó. **Mục lục** để chọn phần. **Bỏ qua phần này** khi đã biết.
- **Esc** hoặc **✕** để nghỉ, lần sau app hỏi học tiếp từ chỗ cũ.
- Ảnh, chỉnh sửa và thiết lập của bạn không bị đụng tới. Trong lúc học, Live Ingest, FTP và các chế độ tự động tạm tắt; thoát ra app mở lại đúng thư mục, ảnh và tab trước đó.

## Đăng nhập bằng mã thành viên

Ai cũng tải và cài được CES Studio, nhưng cần **mã thành viên** để dùng. Người quản lý cấp mã; gõ hoa hay thường, có gạch hay không đều được.

- Chỉ nhập một lần trên mỗi máy. Sau đó app vào thẳng, kể cả khi không có mạng. Có mạng thì app tự gia hạn, không hỏi gì.
- Quá số ngày cho phép dùng không mạng (thường là 14) thì app cần nối mạng một lần để vào tiếp.
- Mỗi mã dùng được trên một số máy. Hết chỗ thì máy mới hiện **chờ duyệt**; cứ để cửa sổ mở, được duyệt là app tự vào.
- Đổi máy: ở máy cũ vào **Help → Tài khoản... → Đăng xuất khỏi máy này** để trả lại chỗ.
- Bản Lite trên USB tính chiếc USB là một máy, cắm vào máy tính nào cũng dùng được.

App gửi cho người quản lý: mã thành viên, tên máy, mã máy đã băm, số phiên bản. App không gửi ảnh.

Dành cho người quản lý: cách lập danh sách, cấp và khoá mã ở `tools/quan_ly/HUONG_DAN_CAP_QUYEN.md`.

## Quy trình làm việc

1. **Mở thư mục** (Ctrl+O) hoặc **Ingest** từ thẻ nhớ: chọn thư mục mà ảnh từ các máy đổ về (thẻ nhớ, máy chụp tethering, ổ mạng, thư mục đồng bộ...). Phần mềm nạp ảnh có sẵn và tự bật **Live Ingest**.
2. **Live Ingest**: phần mềm theo dõi thư mục, kể cả thư mục con. Ảnh mới chép xong (kích thước file đã ổn định) được tự thêm vào hàng chờ. **Ô preview không tự nhảy sang ảnh mới**: bạn đang xem ảnh nào thì vẫn ở ảnh đó.
3. Bấm **Chạy lọc** thì AI phân tích từng ảnh ở nền: độ nét, độ sáng, mặt người, mắt. Mở ảnh ra xem hay chỉnh thì không cần bước này. Độ nét (0–100) hiện ở góc dưới mỗi ô: `nét 92/75` = chủ thể 92, mặt 75 (chỉ một số khi không thấy mặt).
4. Lọc ảnh, crop, chọn các ảnh giữ lại rồi bấm **FULL AUTO** hoặc chỉnh tay.
5. Xem lại, rồi xuất (**Ctrl+Shift+E** hoặc tab Export). App không tự xuất, trừ khi bạn bật **Xuất ngay khi Tag**.

## FULL AUTO

Chọn ảnh rồi bấm **⚡ FULL AUTO**: ở trên cùng **Quick Develop** (tab Culling), hoặc trên cùng cột phải của tab **Develop**, trên panel Basic. Ở Develop, nút áp cho ảnh đang mở, hoặc các ảnh đang chọn trên filmstrip. Nút cũng có trong menu Settings của Develop.

AI đo **riêng từng ảnh** rồi tự đặt thông số, theo thứ tự:

| Bước | Khi nào chạy | Sau đó chỉnh lại ở đâu |
|---|---|---|
| **Smart Deflicker** (khử nháy đèn) | chỉ ảnh dò thấy bị nháy | Detail → Smart Deflicker |
| **AI Auto Tone** | mọi ảnh | Basic |
| **Auto của Color Mixer** | mọi ảnh, trừ ảnh đen trắng và ảnh đã có màu riêng ở Color Mixer (do preset hoặc bạn tự kéo) | Color Mixer |
| **Trắng da**, mức 30, kiểu Tự nhiên | mọi ảnh; ảnh không có người thì không đổi gì | khối **Da người**: ngay dưới nút ở Culling, trong Color Mixer ở Develop |
| **Smart Denoise** | chỉ ảnh đo thấy có nhiễu; nhiễu càng nhiều mức khử càng cao | Detail → Smart Denoise |

- **Cùng số với AI Auto Tone.** Các thanh sáng tối của Basic giống hệt khi bấm riêng AI Auto Tone. Ảnh cuối vẫn khác vì FULL AUTO còn làm thêm màu ở Color Mixer, màu da, khử nhiễu và khử nháy. Bấm riêng AI Auto Tone rồi Auto của Color Mixer cũng ra đúng phần tone và màu đó.
- **Không tự xuất.** Nút chỉ đặt thông số. Ảnh đã xuất trước đó cũng không bị xuất lại.
- Những thanh khác bạn đã chỉnh (Color Grading, Texture, crop, mask...) giữ nguyên. Các thanh sáng tối của Basic được đặt lại.
- Thông số có sau vài giây; khử nhiễu chạy tiếp ở nền, xem tiến độ ở góc trên trái.
- Không ưng thì **↶ Hoàn tác** (Culling) hoặc **Ctrl+Z** (Develop). Một lần hoàn tác trả lại cả bốn bước.

Mục *Chế độ xử lý* (Thủ công / Auto 1 phần / Full Auto) của các bản trước đã bỏ. App không còn tự lọc ảnh mới đến: bấm **Chạy lọc** khi cần. Ô *Auto màu / sáng* chung cũng bỏ; **Auto màu** cho từng ảnh vẫn có ở Basic. Người dùng cũ của chế độ Full Auto vẫn được bật sẵn Gắn logo.

**App chỉ xuất khi bạn bấm xuất.** Sửa màu, crop, FULL AUTO, bấm qua lại giữa các ảnh hay đổi tab đều không tạo file. Muốn app tự xuất thì có hai ô, cả hai mặc định tắt:

- **Xuất ngay khi Tag**: ở cột trái Culling, mục Xuất & gửi.
- **Tự xuất lại khi sửa ảnh đã xuất**: ở Cài đặt → File. Ảnh có dấu ↻ được xuất đè lên file cũ khi bạn chuyển sang ảnh khác hoặc về tab Culling.

## Lọc ảnh thủ công: phím tắt

| Phím | Tác dụng |
|---|---|
| ← → ↑ ↓ | chuyển ảnh |
| **T** (hoặc bấm ô vuông góc trái ô ảnh) | Tag / bỏ Tag |
| **1–5**, **0** | chấm sao, xoá sao |
| **6 7 8 9**, **`** | nhãn màu đỏ / vàng / xanh lá / xanh dương, xoá nhãn |
| **X** | loại / bỏ loại |
| **Space** hoặc nhấp đúp | mở / đóng cửa sổ xem ảnh lớn |
| **C** | bật crop; **Enter** áp dụng, **Esc** huỷ, nhấp đúp trong khung cũng là áp dụng |
| **I** · **Ctrl+I** | cửa sổ Caption và thông tin ảnh · sửa nhanh caption dưới ảnh |
| **Ctrl+Y** | chép / chuyển ảnh sang thư mục khác |
| **Ctrl+M** | đổi tên ảnh |
| **Ctrl+S** · **Ctrl+P** | lưu thành file mới · in |
| **Ctrl+Alt+L** | trình chiếu |
| **Ctrl+E** hoặc **Ctrl+Alt+E** | mở bằng app khác |
| **B** · **Ctrl+B** | đưa vào Quick Collection · chỉ hiện Quick Collection |
| **Ctrl+L** | tắt / bật bộ lọc đang đặt |
| **E** | xem trước bản đã chỉnh (crop + màu + chỉnh tay + logo) |
| **D** / **G** | sang module Develop / về Culling |
| **Ctrl+Alt+1 / 2 / 3 / 4** | Culling / Develop / Retouch / Export |
| **P** | bật/tắt ô preview bên phải |
| **Z** | zoom 100% / về vừa khung (nhấp đúp vào ảnh cũng được) |
| **Ctrl+Shift+E** | xuất ngay theo thiết lập lần trước (lần đầu thì mở tab Export) |
| **Ctrl+Alt+X** hoặc **Ctrl+Alt+Shift+E** | mở tab **Export** cho các ảnh đang chọn |
| **Ctrl+Alt+Shift+X** | xuất mọi ảnh đã Tag |
| **Delete** (hoặc **Ctrl+Backspace**) | xoá các ảnh bị loại (Thùng rác / chỉ bỏ khỏi danh sách) |
| **Ctrl+Delete** | xoá ảnh đang chọn (có hỏi) |
| **S** · **Ctrl+K** · **Ctrl+Shift+K** | mở / gộp stack · gom ảnh đang chọn thành stack · unstack |
| **Ctrl+H** | Photo Merge: HDR (Panorama ở menu Image) |
| **Ctrl+U** | upload FTP các ảnh đang chọn (đã xuất) |
| **F11** | ẩn / hiện thanh của hệ điều hành (toàn màn hình) |
| **Ctrl+A** | chọn tất cả (Shift / Ctrl + nhấp chuột để chọn nhiều) |

Các thao tác tag, sao, nhãn, loại áp dụng cho mọi ảnh đang chọn. Thanh lọc phía trên lưới cho phép xem theo: Đã Tag / Chưa Tag / Ảnh đạt / Bị loại / Đã xuất / Chưa xuất / Lỗi, theo số sao, theo nhãn màu, tìm theo tên. Sắp xếp được theo giờ chụp (ảnh từ nhiều máy xếp chung theo thời gian), tên file, thứ tự nhận, hoặc điểm chất lượng.

Huy hiệu trên ô ảnh: **✓** đã xuất · **FTP** đã upload · **FTP…** đang upload · **LOẠI** bị loại (rê chuột vào để xem lý do) · **✂** có crop tay · **!** lỗi · thanh màu dưới đáy ô là nhãn màu.

## Crop thủ công

Bấm **✂ Crop (C)**, chọn tỉ lệ (theo ảnh gốc, 3:2, 4:5, 1:1, 16:9, tự do...), rồi:
- kéo góc để đổi cỡ (giữ đúng tỉ lệ),
- kéo bên trong khung để di chuyển,
- kéo ngoài khung để vẽ khung mới.

**Xoá crop** để lấy lại cả ảnh.

## Tab Develop: chỉnh màu kiểu Lightroom Classic

Bấm **Develop** trên thanh module (phím **D**; phím **G** để quay lại Culling). Giao diện tối xám-đen và bố cục giống Develop của Lightroom Classic:

- **Trái:** Navigator · Presets · Snapshots · History · Copy... / Paste
- **Giữa:** ảnh lớn + thanh công cụ (Loupe / Trước-Sau, cờ, sao, Zoom)
- **Phải:** Histogram · Vectorscope · dải công cụ (Crop, Spot, Mắt đỏ, Masking) · các panel chỉnh · Auto Sync / Sync (Quick Sync) / Reset
- **Dưới:** filmstrip

**Kéo thanh:**
- Cả chiều cao của dòng đều bấm được, không cần nhắm trúng núm. Bấm gần núm thì núm đứng yên chờ kéo, bấm chỗ khác trên rãnh thì núm tới đó.
- Giữ **Shift** khi kéo để chỉnh thật nhẹ (chậm hơn 5 lần). Kéo ngang ngay trên **tên thanh** cũng được. Rê chuột lên thanh rồi lăn để chỉnh từng nấc.
- **Chỉnh bằng bàn phím**: bấm vào một thanh rồi dùng phím mũi tên. Nhấn một lần là lướt êm một nấc, giữ phím là chạy liên tục và nhanh dần, nhả phím là dừng. **Shift** là nấc lớn, **Home** / **End** về hai đầu thanh. Trong ô số, phím mũi tên lên / xuống cũng chỉnh được.
- Nhấp đúp vào tên hoặc thanh để về mặc định.
- **Cột phải** kéo mép trái để rộng hoặc hẹp, app nhớ cho lần sau. Muốn thấy nhiều thanh hơn: ⚙ Cài đặt → *Giao diện* → **Các dòng thanh kéo** → Gọn, hoặc bấm ▾ thu Vectorscope.

**Giao diện mềm kiểu LrC:** Nút bo góc chuyển màu nhẹ, ô chọn không viền (chỉ hiện khung khi rê chuột), thanh cuộn mảnh. Dải công cụ dưới histogram là các biểu tượng (Crop, Spot, Mắt đỏ, Masking; tên hiện khi rê chuột). Filmstrip dùng ô xám bo góc như LrC: cờ ở góc trái (nhấp để Tag), sao ở đáy, dấu **±** là ảnh đã chỉnh. Ảnh nhỏ đổi theo thông số và khung crop ngay sau khi bạn thả tay; lưới Culling cũng vậy, nhưng giữ cả khung và vẽ viền crop.

Mọi panel đều mở/đóng được bằng cách nhấp vào tiêu đề. Chuột phải lên tiêu đề để bật **Solo Mode** (mở panel này thì panel khác tự đóng). Công tắc nhỏ ở đầu panel tắt tạm tác dụng của cả panel để so sánh.

### Menu của Develop

Sang tab Develop, thanh menu đổi sang bộ riêng xếp như Lightroom Classic. Các mục về Import và Catalog không có, vì app làm việc thẳng trên thư mục.

- **File**: chụp nối máy, nhập preset Lightroom, xuất theo preset, Quick Collection, bộ sưu tập, bộ lọc ảnh, in.
- **Edit**: hoàn tác, chọn ảnh theo sao / nhãn màu / Tag, Cài đặt.
- **Develop**: preset, snapshot, đặt thiết lập hiện tại làm preset tự áp khi nhập, xoá History.
- **Photo**: mở bằng app khác, Photo Merge, stack, cờ, sao, nhãn màu, caption.
- **Settings**: mọi lệnh Copy / Paste / Sync / Reset, **Đồng bộ màu** (Ctrl+Alt+M, xem mục *Đồng bộ màu cả loạt*), **Match Total Exposures** (Ctrl+Alt+Shift+M: dựa vào tốc độ, khẩu độ, ISO để đưa cả loạt về cùng độ sáng với ảnh đang xem).
- **Tools**: từng công cụ, và kéo trên ảnh cho Hue / Saturation / Luminance (Ctrl+Alt+Shift+H / S / L).
- **View**, **Window**: cách xem, zoom, mở từng panel.

### Quick Collection và bộ sưu tập

Gom tạm vài ảnh mà không đụng tới cờ và sao.

- **B**: đưa ảnh đang chọn vào hoặc lấy ra. Ảnh trong bộ có vòng tròn nhỏ ở góc ô.
- **Ctrl+B**: chỉ hiện các ảnh đó, bấm lại để hiện tất cả.
- **Ctrl+Alt+B**: lưu thành bộ sưu tập có tên. Mở lại bằng ô **Hiện** trên lưới hoặc menu File.
- **Ctrl+Shift+B**: bỏ hết ảnh khỏi Quick Collection.
- **Ctrl+L**: tắt tạm mọi bộ lọc đang đặt, bấm lại để bật.

### Chụp nối máy (Tethered Capture)

**Ctrl+T** hoặc **File → Tethered Capture**: ảnh vừa chụp hiện ngay trong Develop.

- **Dây USB**: mở phần mềm của hãng (Canon EOS Utility, Nikon NX Tether, Sony Imaging Edge...), cho nó lưu ảnh vào một thư mục, rồi chọn đúng thư mục đó trong app.
- **Máy ảnh gửi thẳng vào app qua Wi-Fi**: app hiện địa chỉ, cổng, tên, mật khẩu để nhập vào máy ảnh, xem *Máy ảnh gửi ảnh thẳng vào app*.
- **Máy chủ FTP có sẵn**: app nhận theo thiết lập ở *Nhận ảnh từ máy chủ FTP*.
- **Chỉnh màu ảnh mới**: không áp gì, một preset, hoặc **Giống ảnh chụp trước** (chép mọi chỉnh sửa của tấm chụp ngay trước, không chép crop). Chỉnh một tấm cho đẹp, các tấm sau tự giống.
- **Tự xem**: chuyển sang ảnh vừa chụp. Đang kéo thanh hoặc crop dở thì app chờ bạn xong.
- Ảnh của buổi chụp được gom vào một bộ sưu tập mang tên buổi đó. Thanh dưới ảnh ghi tốc độ, khẩu độ, ISO của tấm vừa về. Ctrl+T ẩn / hiện thanh, **Dừng** để kết thúc.

App nhận và hiện ảnh. App **không** bấm máy, không đổi thông số máy và không có live view: mấy việc đó làm trên máy ảnh hoặc phần mềm của hãng.

### Panel trái

- **Navigator:** ảnh nhỏ của bản đang chỉnh. Các nút FIT / FILL / 1:1 / 2:1 để đổi mức zoom. Khi đang zoom, nhấp hoặc kéo trên Navigator để di chuyển vùng xem. Rê chuột lên một preset, snapshot hoặc bước History thì Navigator hiện **xem trước** kết quả.
- **Presets:** có sẵn các nhóm Màu, Đen trắng, Chân dung, Thể thao / sự kiện, Hiệu ứng. Nhấp một preset để áp cho mọi ảnh đang chọn. Bấm **+** để tạo preset: đặt tên, chọn thư mục và chọn nhóm thiết lập. Preset được lưu trong `presets/develop/`. Chuột phải lên preset để cập nhật hoặc xoá.
- **Snapshots:** lưu lại một trạng thái để quay về sau (**+** hoặc Ctrl+N). Chuột phải để cập nhật, đổi tên hoặc xoá.
- **History:** mọi thao tác được ghi lại, tối đa 40 bước mỗi ảnh và lưu cùng catalog. Nhấp một bước để quay về đó. **Ctrl+Z** hoàn tác, **Ctrl+Shift+Z** làm lại. Kéo cùng một thanh nhiều lần liền nhau sẽ gộp thành một bước.

### Histogram

- **Kéo ngang trên histogram** để chỉnh trực tiếp Blacks, Shadows, Exposure, Highlights, Whites (vùng đang trỏ được tô sáng).
- Nhấp hai tam giác ở góc, hoặc bấm **J**, để hiện cảnh báo: đỏ là vùng cháy sáng, xanh là vùng bệt đen.
- Dòng dưới histogram ghi ISO, tiêu cự, khẩu, tốc từ EXIF. Rê chuột trên ảnh thì dòng này đổi thành số **R G B** (phần trăm) của điểm dưới con trỏ, tiện xem chỗ trắng có bị ám không. Tắt ở Cài đặt → Hiệu năng.

**Vectorscope** (ngay dưới histogram): mỗi điểm là một màu có trong ảnh. Hướng là sắc màu (R, Y, G, C, B, M), càng xa tâm càng đậm.
- **Cân bằng trắng**: chỗ trắng, xám phải nằm ở tâm. Cả đám lệch về một phía là ảnh ám màu phía đó.
- **Màu da**: vệt da nên nằm dọc đường nét đứt ghi *da*. Lệch về Y là da vàng, lệch về R / M là da đỏ.
- **Độ đậm**: chạm các ô vuông là màu đã rất rực.
- Nhấp chữ **Vectorscope** để thu gọn hoặc mở, **2×** (hoặc nhấp đúp vào hình) để phóng phần giữa, **⤢** đổi cỡ nhỏ / to, **×** để ẩn. Hiện lại: chuột phải vào histogram, hoặc menu View. App nhớ trạng thái. Tab Retouch cũng có, mặc định ẩn.

### Công cụ (dải ngay dưới histogram)

| Công cụ | Phím | Cách dùng |
|---|---|---|
| **Crop & Straighten** | R | Kéo góc hoặc cạnh để cắt, kéo **bên ngoài** khung để xoay. Có tỉ lệ khoá sẵn (1x1, 4x5, 2x3, 16x9...), ổ khoá tỉ lệ, thanh Angle, nút **Auto** xoay thẳng theo đường chân trời, và Constrain to Image. **Enter** hoặc nhấp đúp để xong, **Esc** để huỷ. |
| **Spot Removal** | Q | Nhấp vào vết bụi hoặc mụn: phần mềm **tự chọn vùng nguồn**. Kéo vòng nguồn để đổi. Có hai chế độ Heal / Clone, các thanh Size / Feather / Opacity, và tuỳ chọn **Visualize Spots** để thấy bụi rõ hơn. Đổi cỡ bằng `[` `]` hoặc lăn chuột. Delete để xoá. |
| **Red Eye** | | Kéo một khung quanh mắt đỏ, rồi chỉnh Pupil Size và Darken. |
| **Masking** | Shift+W | Tạo mask để chỉnh cục bộ (xem bảng dưới). |

**Các loại mask:**

| Loại | Phím / cách tạo |
|---|---|
| **Chủ thể** | AI tự chọn người trong ảnh. Không có người thì chọn vật nổi bật nhất |
| **Nền** | mọi thứ còn lại, trừ chủ thể |
| **Bầu trời** | tự nhận diện trời |
| **Brush** | phím K; giữ Alt để xoá. Có Size, Feather, Flow, Density |
| **Linear Gradient** | phím M; kéo trên ảnh |
| **Radial Gradient** | phím Shift+M; kéo từ tâm ra |
| **Dải màu** | nhấp vào màu cần chọn |
| **Dải sáng** | chọn theo khoảng độ sáng |

- **Chỉnh riêng người và nền**: bấm **Chủ thể** rồi kéo Exposure, Temp, Saturation...; bấm **Nền** để có mask thứ hai và chỉnh ngược lại. Copy / Sync hoặc lưu thành preset đều được: mỗi ảnh được AI tìm chủ thể lại từ đầu.
- Mỗi mask có thể **Thêm / Trừ / Giao** với thành phần khác, có ô **Đảo mask** và **Amount**.
- Thanh chỉnh riêng cho vùng mask: Temp, Tint, Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Texture, Clarity, Dehaze, Hue, Saturation, Sharpness, Noise, cùng vòng màu để phủ màu.
- **O** bật/tắt lớp phủ đỏ. **H** ẩn/hiện ghim.
- Tích hoặc bỏ tích ở danh sách mask để bật/tắt từng mask. Nhấp đúp vào tên mask để đổi tên.

### Phục hồi nét sau crop

Crop sâu thì ảnh còn ít điểm ảnh, phóng to lên bị mờ. AI dựng lại phần còn lại ở cỡ gấp đôi với cạnh gọn, giữ nguyên màu và ánh sáng.

- **Ở đâu:** Develop → **Crop (R)**, ngay dưới thanh Angle.
- **Ngưỡng crop** (0–99 %, mặc định 50): cắt bỏ từ bấy nhiêu phần trăm ảnh trở lên thì AI mới chạy. 50 là khi khung còn nửa tấm ảnh hoặc ít hơn. 0 là crop bao nhiêu cũng chạy.
- **Độ mạnh AI** (0–100): 0 là tắt, 70 là tự nhiên, 100 là nét gắt. Mặc định 0, app không tự bật.
- **Ô so sánh** phóng to một mẩu trong khung (lấy ở khuôn mặt nếu có): bên trái là phóng to thường, bên phải là AI. Kéo thanh là thấy ngay.
- Bấm **Xong**: AI chạy ở nền, tiến độ ở góc trên trái. Mỗi khung crop chỉ chạy một lần, sau đó đổi độ mạnh hay chỉnh màu không phải chạy lại.
- **Ảnh xuất ra to theo**: khung 1500 × 1000 cho ra file 3000 × 2000, nhưng không bao giờ to hơn ảnh gốc. Vẫn theo cỡ bạn chọn ở Image Sizing: đặt cạnh dài 2048 thì ra 2048.
- **Cho cả loạt:** bấm **Áp cho cả thư mục**, hoặc Copy / Sync / lưu preset mục *Phục hồi nét sau crop*. AI chỉ chạy ở ảnh crop quá ngưỡng, kể cả ảnh crop sau đó ở Culling.
- Ảnh vừa crop sâu vừa nhiễu: bật thêm **Smart Denoise**, app khử nhiễu trước rồi mới phục hồi nét.
- AI làm gọn cạnh và vân đang có, không vẽ lại được thứ máy ảnh chưa ghi. Mặt quá nhỏ hoặc ảnh rung nặng sẽ đỡ mờ chứ không thành nét hẳn.

### Nắn dáng (bóp mặt, chỉnh form người)

Mở **Masking** (Shift+W) rồi bấm **Nắn dáng** ở đầu ngăn, hoặc menu **Tools → Nắn dáng**. AI nhận dáng người trong ảnh (thường dưới một giây, máy yếu lâu hơn), sau đó kéo thanh:

| Nhóm | Thanh |
|---|---|
| **Khuôn mặt** | Gọn mặt, Thon cằm, Dài cằm, Mắt to, Thon mũi, Đầu nhỏ |
| **Cơ thể** | Gọn cả người, Thon eo, Gọn hông, Rộng vai, Thon tay, Thon chân, Dài chân |

- Kéo sang phải là gọn / dài hơn, sang trái là ngược lại. **Mức 10 đến 40 là tự nhiên nhất.** Nhấp đúp tên thanh để về 0.
- **Ảnh có nhiều người**: để **Mọi người** thì thanh tác dụng lên tất cả. Bấm số **1, 2, 3...** ở ngăn hoặc số trên đầu người đó trong ảnh để chỉnh riêng.
- **Cọ nắn tay** cho chỗ các thanh không với tới, dùng được cả với đồ vật và ảnh không có người: **Đẩy** (kéo ảnh theo tay), **Thu nhỏ**, **Phồng to**, **Khôi phục**. Đổi cỡ bằng lăn chuột hoặc `[` `]`. Nhiều nét ngắn mượt hơn một nét dài. Bấm lại nút cọ hoặc **Esc** để thôi vẽ.
- **Giữ để so sánh**: nhấn giữ để thấy ảnh lúc chưa nắn. **Bỏ nét cuối** lùi từng nét, **Bỏ nắn dáng** trả ảnh về như cũ. File gốc không đổi.
- **Nền**: app dò các đường thẳng phía sau (tường, cột, khung thành, vạch sân) và cố giữ chúng thẳng. Kéo quá mạnh mà người đứng sát một đường kẻ rõ thì vẫn có thể thấy đường đó hơi lượn; phóng 1:1 để kiểm tra.
- **Copy / Sync / preset**: tích ô **Nắn dáng** (mặc định bỏ tích, để không nắn nhầm cả loạt). Chỉ mức của các thanh ở **Mọi người** được chép, ảnh nhận tự nhận dáng lại. Mức riêng từng người và nét cọ ở lại ảnh của nó.
- Người quay lưng hoặc mặt bị che thì các thanh **Khuôn mặt** không có tác dụng (trừ Đầu nhỏ). **Dài chân** cần thấy cả hông lẫn cổ chân và người đang đứng.

### Các panel chỉnh

| Panel | Nội dung |
|---|---|
| **Basic** | Xử lý Màu / Đen trắng (V), **Profile** (Màu, Sống động, Phong cảnh, Chân dung, Trung tính, Phẳng, Đơn sắc) + Amount. **Auto màu** bật/tắt và chọn đích (ảnh mẫu / preset màu đã đo). Cân bằng trắng gồm ống hút (W), danh sách As Shot / Auto / Trời mây / Bóng râm / Đèn sợi đốt / Huỳnh quang / Flash, và Temp, Tint. Tone có nút **Auto** (Ctrl+U) và Exposure, Contrast, Highlights, Shadows, Whites, Blacks. Presence gồm Texture, Clarity, Dehaze, Vibrance, Saturation |
| **Tone Curve** | **Parametric**: đường cong theo 4 vùng, kéo trong ô để chỉnh vùng dưới con trỏ, 3 tay nắm chia vùng. **Point**: kênh RGB / Đỏ / Lục / Lam. Nút tròn có hai mũi tên lên xuống là **Target Adjustment**: kéo lên/xuống ngay trên ảnh để chỉnh vùng tông ở đó |
| **Color Mixer** | **Auto trắng da** và **Khớp màu theo ảnh mẫu** (xem mục riêng bên dưới). **HSL**: Hue / Saturation / Luminance / Tất cả cho 8 màu. **Color**: chọn một màu rồi chỉnh H/S/L của màu đó. **B&W**: mix 8 màu, có nút Auto. Cạnh tên mỗi mục Hue / Saturation / Luminance có nút tròn **kéo trên ảnh**: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên hoặc xuống, app tự chỉnh đúng các thanh của màu đó |
| **Color Grading** | **3 vùng** (3 vòng màu Shadows / Midtones / Highlights + độ sáng), hoặc từng vùng riêng và Global với vòng màu lớn + Hue / Saturation / Luminance. Thêm Blending, Balance |
| **Detail** | Sharpening: Amount, Radius, Detail, Masking. **Smart Denoise** và **Smart Deflicker** (xem hai mục riêng bên dưới). Noise Reduction (thủ công): **Nhiễu hạt** (Detail, Contrast) · **Nhiễu màu** (Detail, Smoothness) · nút **Auto** |
| **Lens Corrections** | **Profile**: Remove Chromatic Aberration. **Manual**: Distortion, Defringe (Tím / Xanh lá), Vignetting (Amount, Midpoint), Constrain Crop |
| **Transform** | **Upright**: Off / Auto / Guided / Level / Vertical / Full. Với **Guided**, vẽ 2–4 đường lẽ ra phải thẳng. Thanh chỉnh: Vertical, Horizontal, Rotate, Aspect, Scale, X Offset, Y Offset, Constrain Crop |
| **Effects** | Post-Crop Vignetting: Style (Highlight Priority / Color Priority / Paint Overlay), Amount, Midpoint, Roundness, Feather, Highlights. Grain: Amount, Size, Roughness |
| **Calibration** | Shadows Tint, Red / Green / Blue Primary (Hue, Saturation) |

**Khử nhiễu bằng tay (panel Detail → Noise Reduction)** có hai thang riêng, dùng khi muốn tự quyết hoặc khử thêm sau Smart Denoise:
- **Nhiễu hạt**: hạt lấm tấm sáng/tối (ISO cao, ảnh bị kéo sáng).
  - Phần mềm tự đo mức nhiễu của chính ảnh, theo từng vùng sáng/tối, rồi chỉ bỏ phần nhỏ hơn mức nhiễu. Vì vậy cùng một giá trị thanh, ảnh sạch gần như không đổi, ảnh nhiễu được khử mạnh. Vùng tối (thường nhiễu hơn) được khử mạnh hơn vùng sáng.
  - Chấm li ti lẻ loi cũng được dọn. Cạnh, chữ, viền áo được giữ sắc.
  - **Detail**: cao = giữ chi tiết nhỏ (tóc, vải), thấp = mịn hơn. **Contrast**: cao = giữ khối/tương phản, tránh da bị "nhựa".
- **Nhiễu màu**: đốm/vệt màu xanh đỏ lốm đốm, nhất là ở vùng tối.
  - Xử lý các mảng màu ở nhiều cỡ; viền màu thật (chữ, logo, mép áo) được giữ nên màu không bị loang.
  - **Detail**: cao = giữ viền màu nhỏ. **Smoothness**: cao = khử thêm các vệt màu loang lớn.
- Nút **Auto** đo nhiễu ở vùng giữa ảnh (độ phân giải gốc, đúng như khi xem 100%) và tự đặt cả hai thang. Với ảnh JPG sạch, Auto đặt Nhiễu hạt 0, Nhiễu màu khoảng 10.
- Nên xem ở **1:1** (phím Z) khi chỉnh. Ảnh 24MP mất thêm khoảng 2–3 giây khi xuất nếu bật khử nhiễu.

- Nhấp đúp vào tên thanh hoặc vào thanh để về mặc định. Có thể gõ số trực tiếp. Lăn chuột khi rê lên thanh để chỉnh nhẹ.
- **Auto màu** (panel Basic) là kiểu tự khớp màu cũ, chạy ẩn, *riêng cho ảnh này*. Các thanh chỉnh *thêm* lên trên bản Auto. Nên dùng **Khớp màu theo ảnh mẫu** ở Color Mixer thay thế: kết quả nằm trên các thanh, nhìn thấy và sửa tiếp được.
- Khi đang kéo, preview dựng ở độ phân giải thấp cho mượt rồi tự nét lại khi thả chuột (độ phân giải lúc kéo tự hạ nếu máy chậm, để giữ khoảng 20 hình/giây). Ở zoom 1:1 trở lên, ảnh được dựng ở độ phân giải gốc. Ảnh xuất dùng **cùng một bộ xử lý** với preview.
- **Mở ảnh nhanh:** vừa chọn ảnh là hiện ngay ảnh xem trước nhúng trong file JPG, rồi mới thay bằng bản đã chỉnh. Ảnh kế tiếp / trước đó được nạp sẵn ở nền, nên bấm → sang ảnh sau gần như tức thì (thử với ảnh 24MP: nạp ảnh đầu 0,7 s thay vì 1,6 s; kéo thanh khoảng 24 hình/giây thay vì 9; sang ảnh kế tiếp khoảng 0,05 s).

### Auto trắng da

Nút trong **Color Mixer → Da người**. Chỉ da người thay đổi; quần áo, sân cỏ, nền và ánh sáng chung giữ nguyên.

- **Cách làm:** AI tìm vùng da (mặt, tay, chân) của mọi người trong ảnh. App đo màu da của chính ảnh đó, quay về **đường skin tone** trên vectorscope, rồi đưa độ đậm và độ sáng về mức da trắng hồng. Ảnh ám vàng, ám xanh hay ám hồng đều về cùng một tông, không phụ thuộc máy ảnh.
- **FULL AUTO** tự bật phần này ở mức 30, kiểu Tự nhiên. Muốn trắng hơn thì kéo **Mức** lên hoặc đổi kiểu. Dùng kèm preset nào cũng được, bấm trước hay sau đều vậy: preset không nói gì về da thì phần da giữ nguyên. Bấm FULL AUTO lại thì da về mức 30.
- Ở **Culling**, bấm FULL AUTO xong thì khối **Da người** mở ra ngay dưới nút: ba kiểu Tự nhiên / Beauty / Trắng sáng và các thanh Mức, Sáng, Hồng, Đậm, giống khối trong Color Mixer. Đang chọn nhiều ảnh thì cả loạt cùng đổi.
- **Trắng sáng** là kiểu của nút đó, rõ nhất trong ba kiểu.
- **Tự nhiên / Beauty:** Tự nhiên giữ độ đậm của da thật, riêng ảnh sân cỏ buổi tối thì da ấm hơn và sáng vừa phải cho hợp nền đen; Beauty sáng hơn và nhạt màu hơn. App nhớ kiểu bạn dùng lần trước.
- **Mức** chỉnh mạnh nhẹ cả hiệu ứng. **Sáng**, **Hồng**, **Đậm** chỉnh thêm theo ý bạn. Nhấp đúp tên thanh để về 0. Bấm nút lần nữa để tắt.
- **Cả loạt:** chọn nhiều ảnh trên filmstrip rồi bấm, mỗi ảnh được đo riêng. Copy / Sync có mục **Auto trắng da**.
- **Mask "Da":** Masking có thêm nút **Da** để tự chỉnh sáng, màu, độ mịn riêng cho vùng da. Nút **Răng** bên cạnh cũng vậy, cho răng của mọi người đang cười.
- Lần đầu mỗi ảnh mất khoảng một giây để tìm da, sau đó kéo thanh là thấy ngay. Người quá nhỏ hoặc quay lưng xa có thể không nhận ra. Da vốn tối được nâng nhẹ, không ép thành trắng. Ảnh đen trắng thì nút không có tác dụng.

### Vùng cháy (AI)

Thanh **Vùng cháy (AI)** nằm trong panel **Basic**, dưới Blacks. Dành cho ảnh JPG bị cháy sáng: trời trắng xoá, áo trắng bệt, da loá đèn flash.

- Kéo lên lần đầu, AI nhìn cả tấm ảnh rồi đoán ở chỗ cháy từng kênh màu thật ra sáng tới đâu (chạy một lần cho mỗi ảnh). Sau đó kéo thanh thì thấy ngay. 100 = dựng lại trọn vẹn phần AI đoán được.
- **Được gì:** chỗ còn ít nhất một kênh màu chưa cháy (trời xanh nhạt, da loá, áo màu) lấy lại được cả màu lẫn vân thật. Chỗ trắng xoá cả ba kênh thì app nội suy mảng sáng tối và màu cho hợp với xung quanh.
- **Không được gì:** vân vải, nét chữ, đám mây đã mất hoàn toàn thì không có gì để lấy lại. App không vẽ thêm chi tiết giả.
- Vùng sáng còn nguyên cũng dịu xuống một chút, để chỗ vừa dựng lại nối liền với xung quanh. Ảnh không có chỗ cháy thì không đổi gì.
- Ảnh **RAW** không cần thanh này: dữ liệu thật vẫn còn trong file, kéo **Highlights** hoặc **Exposure** xuống là thấy.
- Copy, Sync, preset, xuất hàng loạt đều dùng được. Bấm **J** để xem chỗ đang cháy.

### Smart Denoise

Khử nhiễu ảnh ISO cao như Denoise của Lightroom, nhưng dùng được cho **JPG**. Một nút làm hai việc: AI khử nhiễu rồi bù nét lại.

- **Ở đâu:** Develop → **Detail**, ngay trên phần khử nhiễu thủ công; và Culling → **Quick Develop**.
- **Mỗi ảnh chạy một lần, ở nền.** App đo nhiễu từng ảnh: ảnh sạch thì để nguyên, nhiễu nhẹ thì khử nhẹ, ISO cao bị bết thì dùng mô hình AI. Trong lúc đó bạn cứ chỉnh tiếp. Tiến độ và nút ✕ để huỷ nằm ở góc trên trái.
- **Mức khử** (0–100): hoà ảnh gốc với bản đã khử. 100 là khử hết, 30 là giữ lại nhiều hạt cho tự nhiên.
- **Phục hồi nét** (0–100): 50 là đúng như AI dựng lại, thấp hơn thì mềm như ảnh gốc, cao hơn thì cạnh sắc hơn.
- **Vân mịn** (0–100, mặc định 35): trả lại hạt mịn của ảnh gốc để da và vải khỏi bệt như sáp. Chỉ thêm độ sáng nên không kéo đốm màu về. 0 là nhẵn hết.
- Kéo hai thanh là thấy ngay, không phải chạy lại AI. Bấm nút lần nữa để tắt.

**Làm cho cả loạt, có ba cách:**
1. **Culling:** chọn các ảnh, bấm **Smart Denoise** trong Quick Develop. Ánh sáng và màu của từng ảnh giữ nguyên. Hai thanh lấy tấm đầu làm mẫu: kéo cho tấm đó, các tấm còn lại nhận đúng con số ấy.
2. **Develop:** chọn các ảnh trên filmstrip rồi bấm nút hoặc kéo thanh, giống như trên.
3. **Copy / Paste / Sync:** ví dụ ảnh 1 đã chỉnh màu và để Mức khử 30, chọn 100 ảnh rồi bấm **Sync**. App chép màu, ánh sáng trước, sau đó khử nhiễu lần lượt từng ảnh với mức 30.

**Nên biết:**
- Xuất ảnh khi chưa khử xong: app tự khử nốt rồi mới xuất. Cần ảnh gấp thì tích **Bỏ qua Smart Denoise** dưới nút Xuất ở tab Export: app xuất ngay với ảnh chưa khử nhiễu, thiết lập của ảnh vẫn giữ nguyên để lần sau xuất bản đã khử.
- Kết quả lưu ở `.autoedit/denoise` cạnh ảnh, nên mở lại không phải chạy lại. Ảnh gốc không bị sửa. Muốn cất ở ổ khác, đặt dung lượng tối đa (mặc định 10 GB) hoặc xoá bớt: ⚙ Cài đặt → *Hiệu năng* → **Cache trên ổ đĩa**. Ảnh nào cần thì app khử lại.
- App dùng card đồ hoạ (DirectML, Windows) nếu chạy nhanh hơn CPU, tắt ở ⚙ Cài đặt. Nhật ký ghi rõ đang chạy bằng gì và mất bao nhiêu giây mỗi ảnh. Máy không có card rời thì ảnh 24 MP ISO cao mất khoảng nửa phút với CPU 4 nhân, máy yếu thì lâu hơn.
- Đang kéo thanh, cuộn hay lật ảnh thì AI tạm dừng nhường máy, ngơi tay là chạy tiếp.
- AI dựng lại cạnh dựa trên những gì còn trong ảnh. Chữ rất nhỏ đã nhoè hẳn có thể ra hình dạng không đúng: giảm **Phục hồi nét** hoặc **Mức khử** nếu gặp.

### Smart Deflicker

Đèn LED và đèn cao áp sáng tối theo chu kỳ điện. Chụp nhanh dưới đèn sân, các ảnh trong cùng loạt lệch sáng, lệch màu, hoặc một ảnh có sọc sáng tối. Ô **Smart Deflicker** nằm ngay dưới Smart Denoise, ở cả Develop và Quick Develop.

- **Tích ô** là xong: app dò từng ảnh, ảnh có nháy được đưa về độ sáng và màu chung của loạt, sọc được san phẳng. Ảnh không nháy thì bỏ qua. Khử nháy luôn làm trước khử nhiễu.
- **Khử nháy** (kéo tay, 0–200): 100 là đúng mức đo được, thấp hơn giữ lại một phần, cao hơn thì bù mạnh tay. Kéo thanh ở ảnh chưa thấy nháy: app dò lại kỹ hơn.
- **Tự dò**: mở ảnh nào ở Develop, app dò ảnh đó ở nền. Dòng chữ dưới ô cho biết có nháy hay không, chênh bao nhiêu, và so với mấy ảnh cùng loạt. Tắt ở nút **▾** → *Tự dò khi mở ảnh*.
- Nút **▾** (Develop): khử cả loạt chụp này · dò mọi ảnh trong thư mục · khử mọi ảnh đã dò thấy nháy.
- Hộp **Copy / Sync / New Preset** có ô **Smart Deflicker** trong nhóm Detail. Sang ảnh khác, app chỉ chép mức khử rồi tự đo lại cho từng ảnh, vì mỗi ảnh bắt một đoạn khác của chu kỳ đèn.

- **Đều sáng** (0–100): cân ánh sáng **bên trong** từng ảnh, dành cho sân mà một góc sáng, một góc tối. App đo ánh sáng rọi lên mặt sân, tường, rồi nâng chỗ tối và dịu chỗ gắt; người và áo không bị coi là chỗ tối. Tích ô Smart Deflicker là thanh này tự bật ở 60. Ảnh không nháy mà chỉ lệch sáng thì kéo riêng thanh này.

**Nên biết:**
- Kết quả tốt nhất khi có từ 2 ảnh chụp liên tiếp cùng cảnh: app so các ảnh với nhau để tách nháy đèn khỏi cảnh. Dải tối rộng gần bằng nửa khung chỉ dò được theo cách này.
- Khử nháy là bù sáng và màu, không vẽ thêm chi tiết. Vùng tối đen hoặc cháy trắng hẳn không cứu được.
- **Sân có nhiều đèn lệch pha** (mặt cỏ khi xanh khi tím, tường khi xanh khi hồng, áo đổi màu giữa các tấm): app canh các ảnh của loạt theo chuyển động rồi khử riêng từng vùng. Dòng chữ ghi *từng vùng sáng tối, ngả màu khác nhau*. Cách này cần từ 2 ảnh chụp liên tiếp, ảnh lẻ không làm được.
- Thử trên 16 ảnh thật chụp sân đêm (Sony A9, 1/800–1/1000 s, ISO 20000): chênh lệch sáng giữa các ảnh giảm 83–91%, lệch màu giảm 74–91%. Tấm nháy quá nặng thì nên bỏ, vì phần thiếu sáng kéo lên sẽ nhiều hạt.
- Lần sau nên bật *Anti-flicker* / *Flicker reduction* trong máy ảnh, hoặc dùng màn trập cơ.

### Khớp màu theo ảnh mẫu (Color Mixer)

Dùng khi muốn cả loạt ảnh có **tông màu giống bộ ảnh mẫu** mà bạn đã ưng (ảnh đã chỉnh của CES, ảnh của một nhiếp ảnh gia...).

**Preset "Sân cỏ đêm"** (Presets → *Có sẵn · Thể thao / sự kiện*) là cùng phong cách ở dạng thanh kéo cố định: áp tức thì, mọi ảnh cùng một bộ số, sửa tiếp được. Hồ sơ dưới đây thì đo và giải riêng từng ảnh.

**Hồ sơ có sẵn (★):** **bóng đá-sân cỏ-tối**: bóng đá sân cỏ buổi tối dưới đèn (cỏ xanh-vàng tươi, áo trắng sạch, màu áo rực, nền tối), đo từ 300 ảnh mẫu của CES. Hồ sơ có sẵn cũng nằm ở panel **Presets** (cột trái), nhóm **Có sẵn · Theo ảnh mẫu**: chọn các ảnh ở filmstrip rồi nhấp tên hồ sơ là khớp màu luôn. Hồ sơ bạn tự tạo cũng hiện ở nhóm này.

1. **Tạo hồ sơ màu** (làm 1 lần): mở panel **Color Mixer**, bấm **+** cạnh ô "Hồ sơ", chọn *Tạo từ các file ảnh...*, *Tạo từ một thư mục...* hoặc *Tạo từ các ảnh đang chọn ở filmstrip*, rồi đặt tên. Phần mềm đo màu từng kênh (hue, độ bão hoà, độ sáng của 8 kênh màu và màu của các vùng trắng / xám) và lưu ở `presets/match/<tên>.json`. Nên dùng 5–30 ảnh mẫu cùng tông, nội dung giống ảnh bạn hay chụp (cùng môn thể thao / cùng kiểu sân).
2. **Khớp màu:** chọn hồ sơ rồi bấm **Khớp màu**. Ảnh đang xem được chỉnh; nếu đang chọn nhiều ảnh ở filmstrip thì **mọi ảnh đang chọn** được chỉnh (mỗi ảnh tính riêng, chạy nền, khoảng 0,3 giây một ảnh).
3. Kết quả là giá trị trên các thanh **Temp / Tint** và **24 thanh HSL** (Hue / Saturation / Luminance của 8 kênh). Bạn sửa tiếp bằng tay như bình thường. **Ctrl+Z** để hoàn tác. Auto màu cũ của ảnh được tắt để không chỉnh chồng.

Tuỳ chọn ở dòng dưới:
- **WB**: khớp cân bằng trắng theo các vùng trắng / xám. **HSL**: khớp 8 kênh màu. **Sáng**: khớp cả Exposure (mặc định tắt, vì độ sáng phụ thuộc cảnh).
- **Mức** (20–100 %): 100 % = giống hồ sơ nhất có thể, thấp hơn = nhẹ tay hơn.

Hồ sơ ghi cả **mức dao động tự nhiên** giữa các ảnh mẫu (cùng tông nhưng cảnh khác nhau). Ảnh nào đã nằm trong mức đó thì coi như đúng tông và gần như không bị đổi; chỉ phần lệch vượt ra ngoài mới được kéo về. Vì vậy ảnh đã đẹp sẽ không bị chỉnh hỏng (thử trên 20 ảnh mẫu giữ lại: đổi trung bình ΔE 0,7, mắt thường gần như không thấy), còn ảnh nhạt màu / ám màu rõ thì 19–20/20 ảnh được kéo về gần tông mẫu. Muốn kéo mạnh hơn thì để **Mức** 100 % rồi chỉnh thêm tay.

Ảnh mẫu thường khác cảnh với ảnh đang chỉnh, nên phần mềm chỉ chỉnh ở mức một "tông màu" thường tạo ra (không đẩy thanh ra biên), giữ màu da (kênh Đỏ / Cam khó xoay Hue hơn) và Tint (ám tím / xanh lá) được chỉnh dè dặt hơn Temp. Kênh màu nào ảnh gần như không có thì thanh của nó đứng yên. Bấm **+ → Mở thư mục hồ sơ** để chép hồ sơ sang máy khác, **+ → Xoá hồ sơ đang chọn** để xoá.

### Đồng bộ màu cả loạt

Dùng khi cùng một trận mà ảnh chụp ở góc khác, máy khác hoặc lúc khác bị lệch màu, lệch sáng.

1. Chỉnh một ảnh cho ưng, rồi chọn thêm các ảnh cần giống nó (ảnh đang xem là ảnh làm chuẩn).
2. Bấm **Ctrl+Alt+M** (menu Settings, hoặc nút ▾ cạnh Sync → *Đồng bộ màu theo ảnh đang xem*).

App so các phần thường có trong mọi ảnh (da, cỏ, sàn, đèn) và độ sáng chung, tính lại **Temp, Tint, Exposure** riêng cho từng ảnh. Màu áo hay cảnh nền khác nhau không làm sai kết quả. Số nằm trên các thanh nên sửa tiếp được, có Undo.

**Nên biết:** chọn từ khoảng 10 ảnh trở lên thì chắc nhất, vì app có nhiều phần chung để so. Nhóm 3 hoặc 4 ảnh thì ít cải thiện. Ảnh lệch Temp quá nặng chỉ được kéo lại một phần, nên chỉnh tay thêm.

### Xem Trước / Sau

| Phím | Chế độ |
|---|---|
| `\` | ảnh gốc |
| **Y** | Trước \| Sau trái-phải |
| **Alt+Y** | trên-dưới |
| **Shift+Y** | chia đôi |

Chọn chế độ cũng được ở thanh công cụ dưới ảnh. Bấm lại cùng phím để về Loupe. **Z** chuyển giữa Fit và 1:1.

### Copy / Paste / Sync (giống LrC)

**Hộp Copy Settings / Synchronize Settings / New Develop Preset** có bố cục như Lightroom Classic: 4 cột, mỗi panel một ô cha và các ô con.
- **Cột 1:** Treatment & Profile; Basic (White Balance, Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Texture, Clarity, Dehaze, Vibrance, Saturation); Curve (Parametric / Point).
- **Cột 2:** Color Mixer (HSL / B&W Mix); Color Grading; Detail (Sharpening, Smart Denoise, Luminance / Color Noise Reduction, Smart Deflicker); Lens Corrections; Transform.
- **Cột 3:** Effects (Post-Crop Vignetting, Grain); Remove (Spot, Red Eye); Crop; Calibration.
- **Cột 4:** Masking; Nắn dáng (mặc định không tích).
- Nhấp ô cha để tích / bỏ cả panel. Ô cha hiện **■** khi chỉ chọn một phần.
- **Check All** / **Check None**. **Subset** chọn nhanh: Default, Tất cả, Basic, Tone, Màu, Detail & Effects, Không chọn.
- Lựa chọn của Copy và Sync được nhớ cho lần sau, kể cả sau khi tắt app. Preset Develop cũ (lưu theo nhóm) vẫn mở và áp đúng.

| Nút | Phím | Tác dụng |
|---|---|---|
| **Copy...** | Ctrl+Shift+C | mở hộp **Copy Settings** (giống LrC) để chọn mục cần sao chép từ ảnh đang xem |
| **Paste** | Ctrl+Shift+V | dán cho tất cả ảnh đang chọn |
| **Sync** (khi chọn 1 ảnh) | | mở menu: **Sync thiết lập gần nhất** (Ctrl+Alt+V, thiết lập của ảnh vừa chỉnh gần nhất) hoặc **Sync thiết lập trước đó** (ảnh chỉnh trước đó nữa). Rê chuột lên nút để xem tên 2 ảnh nguồn |
| **Quick Sync** (khi chọn từ 2 ảnh) | Ctrl+Alt+S | nút **Sync tự đổi chữ thành "Quick Sync" và chuyển xanh dương**. Bấm là hiện cửa sổ tích mục cần chép (app nhớ lựa chọn lần trước, mặc định là tất cả trừ Transform, Spot, Red Eye, Mask, Nắn dáng và Crop), rồi chép từ **ảnh chọn trước** sang **các ảnh chọn sau**, không phụ thuộc thứ tự sắp xếp. Cửa sổ ghi rõ lấy từ ảnh nào. Đang chọn 1 ảnh mà bấm Ctrl+Alt+S: lấy từ ảnh bạn vừa xem trước đó |
| nút **▾** cạnh Sync | | menu đủ: Sync gần nhất / trước đó, Quick Sync, **Sync từ ảnh đang xem...** (Ctrl+Shift+S) |
| công tắc **Auto Sync** | | bật lên thì mỗi thay đổi áp cho **tất cả** ảnh đang chọn (nút ghi "Auto Sync") |
| **Reset** | Ctrl+Shift+R | xoá chỉnh của các ảnh đang chọn |

Chọn nhiều ảnh ở filmstrip bằng Ctrl/Shift + nhấp (dùng chung lựa chọn với Culling). Quy trình nhanh: chọn và chỉnh một ảnh chuẩn → giữ Ctrl / Shift chọn thêm cả loạt cùng ánh sáng → nút chuyển xanh **Quick Sync** → bấm → Enter.

Ảnh đã chỉnh có huy hiệu **✎**. Nếu ảnh **đã xuất** rồi mới chỉnh, ảnh có huy hiệu **↻**: file đã xuất là bản cũ. App không tự xuất lại (trừ khi bạn bật ô đó ở Cài đặt → File); muốn xuất gọn các ảnh này thì vào tab Export, chọn **Chưa xuất hoặc đã sửa sau khi xuất**.

**Phóng to bằng chuột (giống LrC):** con trỏ là kính lúp. **Nhấp chuột trái một lần** để phóng to **đúng chỗ nhấp** (điểm đó nằm yên dưới con trỏ), **nhấp lần nữa** để về Fit. Khi đang phóng to, giữ chuột trái và kéo để di chuyển (con trỏ bàn tay). Mức phóng khi nhấp là mức chọn gần nhất ở Navigator (mặc định 1:1, chọn 2:1 thì nhấp sẽ phóng 2:1).

**Phím tắt tab Develop (theo Lightroom Classic).** Bấm **Ctrl+/** để mở bảng phím tắt ngay trong app.

| Nhóm | Phím | Tác dụng |
|---|---|---|
| Chuyển module | G / D / Ctrl+E | Culling / Develop / mở ảnh ở Edit (như "Edit in Photoshop") |
| Xem | Nhấp chuột trái | phóng to tại điểm nhấp · nhấp lần nữa: về Fit |
| | Z / Space | Fit ↔ 1:1 |
| | Ctrl+= / Ctrl+- | phóng to / thu nhỏ một nấc (Fit, Fill, 25 %, 50 %, 1:1, 2:1, 3:1, 4:1) |
| | `\` · Y · Alt+Y · Shift+Y | Trước / Sau · trái-phải · trên-dưới · chia đôi |
| | J | báo cháy sáng / mất vùng tối |
| | F | toàn màn hình, chỉ còn ảnh (Esc hoặc F để thoát) |
| | L | Lights Out: tối mờ → tắt đèn → bình thường |
| | Tab / Shift+Tab | ẩn / hiện 2 cột bên · ẩn / hiện mọi panel |
| | ← / → | ảnh trước / sau |
| Đánh dấu | P / X / U | Pick (Tag) / Loại / bỏ đánh dấu |
| | 0–5 · 6–9 | số sao · nhãn màu |
| Chỉnh ảnh | , / . | chọn thanh Basic trước / sau (thanh đang chọn được tô sáng) |
| | + / - (Shift: bước lớn) | tăng / giảm thanh đang chọn, giữ phím để chạy liên tục |
| | phím mũi tên (Shift: bước lớn), Home / End | chỉnh thanh vừa bấm vào |
| | Ctrl+U / Ctrl+Shift+U | Auto Tone / Auto White Balance |
| | W | ống hút cân bằng trắng |
| | V | Đen trắng |
| | Ctrl+Shift+R | Reset |
| | Ctrl+Z / Ctrl+Shift+Z | hoàn tác / làm lại |
| Công cụ | R · Q · Shift+W | Crop · Spot · Masking |
| | M / Shift+M / K | mask Linear / Radial / Brush |
| | O · H · `[` `]` | lớp phủ mask · ẩn ghim · cỡ cọ |
| | Enter / Esc | xong / huỷ công cụ |
| Panel | Ctrl+1 … Ctrl+9 | mở / đóng Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens, Transform, Effects, Calibration |
| | Ctrl+0 | đóng mọi panel phải |
| | Ctrl+Shift+0 … 3 | Navigator, Presets, Snapshots, History |
| Copy / Sync | Ctrl+Shift+C / Ctrl+Shift+V | Copy / Paste thiết lập |
| | Ctrl+Alt+V | Sync thiết lập gần nhất |
| | Ctrl+Shift+S / Ctrl+Alt+S | Sync... (chọn mục) / Quick Sync |
| | Ctrl+N / Ctrl+Shift+N | Snapshot / preset mới |
| Tệp | Ctrl+Shift+E | xuất ngay theo thiết lập lần trước |
| | Ctrl+Alt+Shift+E | tab Export |
| | Ctrl+R | mở thư mục chứa ảnh |

## Tab Retouch

Tab thứ 4 (**Ctrl+Alt+4**), dành cho ảnh chân dung và ảnh có khuôn mặt đủ lớn. App tự tìm khuôn mặt, chỉ xử lý vùng da, chừa mắt, môi, tóc và quần áo. Mọi thay đổi là thiết lập, không ghi vào ảnh gốc, sửa hoặc bỏ lúc nào cũng được.

**Chọn nhanh**: bốn nút mức ở đầu cột phải đặt sẵn mọi thanh. Chọn nhiều ảnh ở filmstrip rồi bấm thì áp cho tất cả.

- **Heal**: xoá mụn, vết thâm, đốm nhỏ. **Độ nhạy** tăng thì bắt cả vết mờ; **Cỡ đốm** là đốm to nhất được xoá. Tích **Giữ nốt ruồi** để không xoá nốt ruồi.
- **Dodge & Burn**: làm đều sáng tối trên da mà giữ vân da, khác với làm mịn kiểu nhoè. **Đều màu da** giảm vệt đỏ, vàng.
- **Portrait Volumes**: tăng khối khuôn mặt bằng cách nâng vùng sáng và hạ vùng tối có sẵn, chỉnh riêng hai phần.
- **Làm trắng răng**: AI tìm răng của từng người đang cười, chỉ răng đổi màu, môi và lợi giữ nguyên. **Cường độ** bớt ngả vàng (30 đến 60 là tự nhiên), **Độ sáng** là răng sáng thêm bao nhiêu. Ảnh ám vàng vì ánh đèn thì răng cũng chỉ trắng tương đối theo ánh đèn, không bị hoá xanh. Miệng khép, răng quá nhỏ hoặc bị khuất thì app để nguyên. Muốn tự chỉnh màu răng: Develop → Masking → **Răng**. Áp cho cả loạt: chọn nhiều ảnh rồi Sync, hoặc tích **Làm trắng răng** ở tab Export, mục Retouch.
- **Vùng da**: tích **Hiện vùng được chỉnh** (phím **O**) để xem app đang tác động ở đâu; tích **Gồm cả tai và cổ** để xử lý thêm da ngoài khuôn mặt.

**So sánh** trước / sau bằng phím **\** hoặc các nút chia đôi màn hình. "Trước" ở tab này là ảnh đã chỉnh màu nhưng chưa retouch. **Reset** chỉ bỏ phần retouch, giữ chỉnh màu.

Giới hạn: khuôn mặt nhỏ (ảnh toàn cảnh sân) hoặc quay ngang hẳn có thể không được nhận. Đây là công cụ do app tự viết, không phải plugin của hãng khác.

## Lọc ảnh

### Panel Lọc hỗ trợ (Assisted Culling) ở cột trái

Mọi lựa chọn lọc đều nằm trong panel **Lọc hỗ trợ** ở cột trái tab Culling (menu **Tools → Lọc hỗ trợ**, Ctrl+Alt+C, mở nhanh panel này). Panel có hai mục con thu gọn được: **▾ Tiêu chí** và **▾ Ảnh trùng**. Mỗi tiêu chí có biểu đồ phân bố nhỏ (bấm / kéo trên biểu đồ để đặt ngưỡng), ô số và số ảnh sẽ bị loại. Thay đổi được lưu ngay, không cần nút Lưu. Mục con **▸ Màu** chứa phần chỉnh màu (xem mục Preset màu bên dưới). Thanh dưới đáy panel luôn hiện: số ảnh sẽ bị loại, phạm vi (Tất cả ảnh / Ảnh đang chọn), nút **🧹 Chạy lọc**, **Bỏ dấu** (bỏ đánh dấu loại tự động). **Chỉ những ô đã tích mới được xét.** Mặc định tích sẵn: Chủ thể mờ (ngưỡng 30) và Cháy sáng quá (kèm ảnh quá tối). **Ảnh trùng** mặc định không tích.

1. **Lọc hỗ trợ (kiểu Assisted Culling)** — các tiêu chí bật/tắt riêng:
   - **Không có mặt người**: loại ảnh không nhận ra khuôn mặt nào (người quay lưng, cảnh, đồ vật...). Mặt được nhận bằng bộ dò mặt, cộng thêm vùng da ở đầu mỗi người (YOLOX-Nano) để bắt cả mặt nhỏ hoặc hơi mờ.
   - **Mặt mờ**: đo độ nét trên khuôn mặt lớn nhất. Mặt nhỏ (< 40 px ở ảnh phân tích) được đo lại trên bản giải mã 3000 px. Mặt quá nhỏ thì không chấm (ghi "mặt nhỏ"). Ảnh không có mặt không bị xét tiêu chí này.
   - **Chủ thể bị cắt đầu, cắt chân** (mặc định bật): ảnh ổn thì phải thấy trọn người chính. Mép khung cắt mất đầu, chân hay một bên người thì ảnh bị loại, lý do ghi rõ cắt ở đâu. Người nhoè đứng sát ống kính không tính là chủ thể nếu phía sau có người được lấy nét. Ảnh không có người thì không xét. Chụp chân dung, nửa người, trao giải thì bỏ tích ô này. Nhận dạng cầu thủ cũng theo ô này.
   - **Chủ thể mờ**: đo độ nét trên đầu và thân người chính, bỏ phần nền hai bên để lưới hay cây phía sau không kéo điểm lên (không có người thì vùng chủ thể nổi bật). Bắt ảnh rung tay, lệch nét, người chạy bị nhoè. App xem mỗi mép trên người dốc hay thoải: mép nét thì chuyển sáng tối gọn trong một hai điểm ảnh, mép nhoè thì trải rộng.
   - Mỗi thang đo **0–100**: 0 = nhoè rất nặng, khoảng 30 = mờ thấy rõ, từ 60 trở lên = nét. Thanh trượt đi từ **Nới lỏng** (trái) tới **Khắt khe** (phải): ảnh có điểm dưới ngưỡng bị loại.
   - Cạnh mỗi thanh có **biểu đồ phân bố độ nét** của cả thư mục (cột đỏ = sẽ bị loại; bấm lên biểu đồ để đặt ngưỡng) và số **"loại N/M"**. Các con số cập nhật ngay khi kéo, từ dữ liệu đã phân tích, không cần chạy lại. Chưa có gì bị đánh dấu cho tới khi bấm **Chạy lọc**.
   - **Loại theo ngưỡng mắt (AI, thử nghiệm)**: loại hẳn ảnh có mặt chính mở mắt dưới ngưỡng, kể cả khi ảnh nét. AI đo **độ mở mắt** (0 = nhắm hẳn, 20–30 = lim dim / nhìn xuống, 50+ = mở). Mặt đang **cúi đầu** (nhìn bóng) hoặc **quay ngang** không bị xét, vì mí che mắt dù mắt vẫn mở. Mức mở mắt khác nhau theo từng người, nên tiêu chí này **mặc định tắt**: muốn dùng thì xem biểu đồ rồi đặt ngưỡng.
   - **Xét mắt nhắm (AI)** — công tắc chính cho mọi xét mắt, có ở ngay dưới các tiêu chí, ở menu **Tools**. **Tắt** cho cảnh cảm xúc (cầu thủ nhắm mắt ăn mừng, cầu nguyện...): khi đó chỉ cần ảnh nét. Áp dụng ở lần bấm Chạy lọc tiếp theo.
     Xét mắt tốn thời gian hơn cả phần còn lại, nên app chỉ làm khi kết quả được dùng tới: ảnh nằm trong nhóm trùng, loạt chụp, stack cầu thủ, hoặc khi bạn tích **Loại theo ngưỡng mắt**. Trước đó số đếm ở dòng mắt hiện "—".
   - **Bỏ qua mặt đang biểu cảm** (mặc định bật): AI nhận ra miệng há to (hét, ăn mừng, cười to): mắt khép lúc đó coi là cảm xúc, không phải chớp mắt. Cười mỉm / cười khép miệng vẫn được xét bình thường.
   - **Cháy sáng quá**: loại ảnh cháy sáng quá X% diện tích (và ảnh quá tối).

   **AI khuôn mặt** (chạy trên máy, không cần mạng, khoảng 0,1–0,3 giây/ảnh):
   - Dò mặt bằng mô hình **YuNet** thay cho bộ dò cũ: bắt được mặt nghiêng, mặt nhỏ, ít nhận nhầm. Tiêu chí "Không có mặt người", "Mặt mờ" đều chính xác hơn.
   - **Chọn ảnh tốt nhất trong nhóm ảnh lặp / loạt chụp**: **độ nét luôn được ưu tiên trước**. Chỉ khi các tấm nét ngang nhau (≥ 85% tấm nét nhất) thì AI mới so độ mở mắt: tấm **chớp mắt** (độ mở thấp hẳn so với tấm mở nhất nhóm) bị xếp sau, lý do loại ghi thêm "mắt nhắm so với ảnh khác cùng nhóm". Tấm nhắm mắt mà nét vẫn được giữ hơn tấm mở mắt mà mờ. Mặt **cười** được cộng điểm nhẹ. Tắt "Xét mắt nhắm" thì chỉ xét nét.
   - Cửa sổ xem ảnh lớn (Space) hiện "Mắt (AI)" (kèm "đang biểu cảm" nếu có) và "Cười (AI)" của ảnh.
   - Thư mục đã phân tích bằng bản cũ được phân tích lại một lần khi bấm Chạy lọc.
2. **Ảnh trùng** (xem thêm mục *Có gì mới → Ảnh trùng và Stack*), chỉ chạy khi tích ô **Ảnh trùng** ở mục Tiêu chí; chọn **Loạt chụp liên tiếp** hoặc **Ảnh trùng**. Stack bạn tự gom bằng Ctrl+K luôn được giữ khi ô này tắt:
   - **Loạt chụp**: ảnh cùng máy chụp cách nhau ≤ khoảng "Cách nhau tối đa" (mặc định 0,7 giây) là một loạt; giữ N ảnh tốt nhất.
   - **Ảnh trùng (kiểu Aftershoot)**:
     - Ảnh cùng máy, chụp cách nhau tối đa 0,7 giây (chỉnh được) **và giống tấm ngay trước về bố cục, màu** được gộp một nhóm; một nhóm dài tối đa 10 giây.
     - Mỗi nhóm giữ 1 tấm tốt nhất (chỉnh được). Ảnh tốt nhất chọn theo điểm nét chủ thể + mặt, có mặt hay không và phơi sáng.
     - Độ nhạy: **Thấp** chỉ gộp ảnh gần như y hệt; **Vừa** là mức khuyên dùng; **Cao** gộp cả ảnh hơi khác bố cục.
     - Bật **Tự stack ảnh trùng**: nhóm xếp chồng thành một ô, ảnh tốt nhất ở trên, huy hiệu **⧉ n** (nhấp để mở / gộp).
     - Ô "Hiển thị" có thêm mục **Nhóm ảnh lặp / loạt chụp** để xem riêng các nhóm. Muốn dùng một ảnh khác trong nhóm thì bấm X để bỏ loại ảnh đó.

**Chạy lọc ngay**: chọn phạm vi (tất cả ảnh / ảnh đang chọn) rồi bấm **Chạy lọc**.
- Ảnh loại thủ công (X) và ảnh đã Tag không bị thay đổi.
- Ảnh của thư mục cũ thiếu dữ liệu sẽ được phân tích lại tự động trước khi lọc.
- **Bỏ toàn bộ đánh dấu loại tự động** để làm lại từ đầu.

Ảnh bị loại vẫn nằm trong lưới, có nhãn **LOẠI** và lý do (rê chuột vào ô ảnh để xem). Muốn dùng lại thì bấm X để bỏ loại, rồi Ctrl+Shift+E để xuất. Dọn hẳn ảnh loại: Ctrl+Backspace.

### Nhận dạng cầu thủ

Dành cho ảnh bóng đá, nằm ở mục **Cầu thủ** của panel Lọc hỗ trợ. Mặc định tắt.

1. Tích **Nhận dạng cầu thủ (bóng đá)** rồi bấm **Chạy lọc**. App phân tích ảnh (nếu chưa), rồi quét từng cầu thủ. Tiến độ hiện ở góc trên trái, bấm ✕ để dừng. Mỗi ảnh chỉ quét một lần, lần sau chạy lại rất nhanh.
2. Ảnh của mỗi cầu thủ gom thành một stack, ảnh đẹp nhất lên đầu. Bấm nhãn ⧉ hoặc phím **S** để mở, gộp stack. Rê chuột lên ảnh để thấy *Cầu thủ 1, 2, 3...* (số nhỏ là người có nhiều ảnh nhất).
3. **Chỉ lấy**: chọn 50, 100, 200, 300, 500 ảnh hoặc gõ số khác. App lần lượt lấy mỗi cầu thủ một tấm đẹp nhất, hết lượt thì quay lại từ đầu, và mỗi pha bóng chỉ lấy một tấm trước khi lấy tấm tương tự. Ảnh ngoài số đó được đánh dấu loại, không bị xoá; bấm **Bỏ dấu** để lấy lại. Ảnh bạn đã Tag luôn được giữ và tính vào số ảnh.
4. **Mỗi người**: mỗi cầu thủ không quá bấy nhiêu tấm. Đặt cả *Chỉ lấy* mà không đủ người thì app dùng tới ảnh không rõ ai, rồi mới cho mỗi người thêm tấm.
5. **Mức tách**: thấy hai người bị gom chung thì chọn *Tách kỹ*; thấy một người bị tách thành nhiều stack thì chọn *Gộp mạnh*.
6. Tích thêm **Ưu tiên khoảnh khắc đẹp** ở mục Khoảnh khắc ngay bên dưới thì trong ảnh của mỗi người, tấm tranh bóng, ăn mừng, đang cười, hét lên trước.

Mỗi ảnh chỉ thuộc về một cầu thủ: người to, gần giữa và nét nhất. App dựa vào mặt, tóc, màu áo quần. Cầu thủ quay lưng hoặc mặt nhoè không có mặt để so nên có thể lẫn với đồng đội mặc giống nhau; chọn các ảnh đó rồi **Ctrl+Shift+K** để tách, **Ctrl+K** để gom lại theo ý bạn. App không tự gom lại những ảnh bạn đã tách hoặc gom tay.

Mọi thứ chạy trên máy bạn: app không gửi ảnh đi đâu và không biết tên ai. Số đo của từng người cất trong thư mục `.autoedit` cạnh ảnh, xoá thư mục đó là mất.

### Khoảnh khắc

Dành cho ảnh bóng đá, futsal, nằm ở mục **Khoảnh khắc** của panel Lọc hỗ trợ. Mặc định tắt.

1. Tích **Ưu tiên khoảnh khắc đẹp (AI)** rồi bấm **Chạy lọc**. AI xem mỗi ảnh thuộc loại nào: *Tranh bóng*, *Xử lý bóng*, *Thủ môn*, *Ăn mừng, cảm xúc*, *Đội hình, nghi thức*, *Bên lề*, *Khán giả, toàn cảnh*, *Không bóng*. Mỗi ảnh chỉ xem một lần.
2. Trong ảnh trùng và trong stack của mỗi cầu thủ, các tấm **nét ngang nhau** thì tấm có khoảnh khắc đẹp hơn, đang cười hay hét, đứng trước. Tấm mờ không vì khoảnh khắc đẹp mà vượt lên tấm nét.
3. **Số ảnh bên phải mỗi loại**: bấm vào để lưới chỉ hiện loại đó, bấm lần nữa để hiện lại hết. Ô **Hiện** trên lưới cũng có các mục *Khoảnh khắc: ...*.
4. **Bỏ tích một loại** (ví dụ *Khán giả*, *Không bóng*) rồi Chạy lọc: ảnh loại đó bị đánh dấu loại.
5. **Chỉ lấy**: app chọn đúng bấy nhiêu ảnh, chia theo tỉ lệ các loại cảnh của một bộ ảnh hoàn chỉnh (khoảng 60 % là pha bóng, thủ môn, ăn mừng; còn lại là đội hình, bên lề, khán giả). Loại nào thiếu ảnh thì nhường cho loại khác; mỗi pha lấy một tấm trước rồi mới tới tấm thứ hai. Ảnh đã Tag luôn được giữ và tính vào số này. Đang bật Nhận dạng cầu thủ thì số ảnh đặt ở mục Cầu thủ, app chia đều cho mọi người.

AI học từ hai album futsal của giải, ảnh gốc sân đêm và một album sân cỏ. Tách pha hành động với ảnh đứng yên thì khá chắc; gọi đúng tên từng loại ở một trận mới thì khoảng 4 tới 7 ảnh trong 10, hay lẫn nhất là *Tranh bóng* với *Xử lý bóng*, *Không bóng* với *Bên lề*. Vì vậy nên lướt lại trước khi xoá ảnh bị loại theo loại cảnh. Bộ ảnh không phải bóng đá (chạy bộ, sự kiện) thì app tự nhận ra và chỉ xét biểu cảm khuôn mặt.

## Preset màu và Bù màu theo máy (đồng nhất màu nhiều máy)

Mục con **Màu** trong panel **Lọc hỗ trợ** có **Auto màu theo:** [Mặc định / các preset], ô **Bù màu theo máy**, nút **🎨 Preset màu...** và **📷 Hiệu chỉnh màu theo máy...** (cũng có ở menu Tools).

Ảnh đi qua các bước theo thứ tự:
**ảnh gốc → bù màu theo máy (ma trận riêng từng đời máy) → Auto màu theo preset (đo từng ảnh, kéo về đích) → chỉnh tay ở tab Develop → crop → logo**.

### 1. Preset màu: đo từ ảnh có màu ưng ý

1. Chọn ảnh có màu bạn ưng trong thư viện (hoặc một file bất kỳ), mở **🎨 Preset màu...** rồi bấm **Tạo từ ảnh đang chọn** (hoặc **Tạo từ file ảnh...**).
2. App luôn tự đo toàn ảnh: điểm trắng, phân bố độ sáng (vùng tối, trung tông, vùng sáng), độ bão hoà, **12 dải màu** (sắc độ, độ bão hoà, độ sáng của từng dải) và màu da (nếu thấy mặt).
3. Không bắt buộc, nhưng có thể kéo chuột khoanh thêm vùng để đo chính xác hơn:
   - **Màu chuẩn** (khung vàng): màu bắt buộc phải đúng, ví dụ áo đấu, logo nhà tài trợ, sàn, tường. Ảnh mới có màu gần giống sẽ được kéo về đúng màu này. Bấm đúp để đặt nhãn.
   - **Trắng / xám**: vật thật sự trắng hoặc xám (áo trắng, vạch sân), dùng làm điểm trắng.
   - **Da người**: vùng da đẹp nhất, dùng làm màu da đích.
   - Danh sách bên phải hiện thông số từng vùng và cảnh báo khi vùng “trắng” còn nhiều màu, hoặc vùng “da” không giống màu da. Chuột phải lên vùng để xoá.
4. Đặt tên rồi bấm **Đo & Lưu preset**. Chọn preset ở ô **Auto màu theo** để dùng.

Preset **không phải** một bộ thông số cộng cố định. Với mỗi ảnh mới, app đo ảnh đó rồi tự tính mức chỉnh riêng để kéo về đích: cân trắng, đường cong sáng, độ bão hoà, rồi xoay sắc độ, chỉnh độ bão hoà và độ sáng của từng dải màu.
- Có giới hạn an toàn: tối đa ±12° sắc độ và ±25% độ bão hoà cho mỗi dải.
- Dải nào ảnh mới không có, hoặc có quá ít, thì không bị kéo. Ví dụ ảnh cận mặt không có tường xanh thì không bị nhuộm xanh.
- Vùng gần như không màu (trắng, xám) được giữ nguyên.
- Mức khớp chỉnh trong **⚙ Cài đặt → Tự động**: mức khớp dải màu, mức kéo màu da, mức kéo vùng màu chuẩn.

Preset lưu trong thư mục `presets/` cạnh `config.json` (mỗi preset gồm một file .json và một ảnh thu nhỏ .jpg). Có thể copy thư mục này sang máy khác để dùng chung.

### 2. Hiệu chỉnh theo máy (làm một lần cho mỗi bộ máy)

1. Cho tất cả máy chụp **cùng một cảnh, cùng lúc, cùng ánh sáng**. Tốt nhất là có bảng màu ColorChecker trong cảnh; nếu không, chọn cảnh nhiều màu (áo đấu, banner, sàn) và nên đứng gần nhau. Mỗi máy chụp 1–6 ảnh.
2. Copy các ảnh đó vào thư mục Incoming. Trong Culling, chọn các ảnh đó (Ctrl+click), mở **📷 Hiệu chỉnh máy...**, chọn **Máy chuẩn** (máy bạn ưng màu nhất), rồi bấm **Hiệu chỉnh từ ảnh đang chọn**.
3. App tự căn khớp ảnh giữa các máy (kể cả khi lệch khung hoặc zoom khác), so màu hàng chục nghìn điểm rồi tính ma trận màu đưa từng máy về máy chuẩn.
   - Bảng kết quả có cột **ΔE trước → sau**: độ lệch màu giữa hai máy trước và sau khi bù. Dưới 2 là mắt thường khó thấy khác biệt.
   - Mỗi máy có ô **Cường độ** và ô **Bật** riêng.
   - Nếu không căn khớp được (khác cảnh), app chuyển sang chế độ **Ước lượng** theo dải màu. Chế độ này kém tin cậy hơn nên cường độ mặc định chỉ 60%.
4. Tên máy lấy từ EXIF, nên mỗi đời máy chỉ cần hiệu chỉnh một lần. Ảnh của các máy đó từ nay tự được bù màu. Ô thông tin ảnh hiện “(đã bù màu máy)”.

Ma trận **giữ nguyên màu xám**, tức là không chứa cân bằng trắng: cân bằng trắng thay đổi theo từng kiểu chụp và vẫn do Auto màu xử lý. Ma trận chỉ bù “chất màu” của máy, ví dụ Sony ngả xanh lá, Canon đỏ hồng hơn.

**Giới hạn:** ảnh JPG đã qua xử lý trong máy (picture style, nén), nên chỉ đồng nhất được khoảng 85–90%, không bằng làm từ RAW. Ánh sáng hỗn hợp, ví dụ đèn sân lẫn ánh sáng cửa sổ, vẫn có thể cần chỉnh tay ở tab Develop.

## Chỉnh màu / sáng (giống bản trước)

Phần mềm khử ám màu dựa vào các vùng trắng thật (kéo màu về trung thực), đồng bộ độ sáng và tương phản theo **màu mặc định** của ban (một bộ số đo có sẵn trong app), căn sáng mặt về đúng mức đó, và đồng bộ nhẹ độ bão hoà giữa các hãng máy. Muốn dùng màu khác thì tạo preset màu từ ảnh bạn ưng.

## FTP

Bấm **FTP...** để nhập máy chủ, cổng, tài khoản, mật khẩu, thư mục trên server, FTPS/Passive, rồi bấm **Kiểm tra kết nối**.
- Phần mềm upload file tạm `tên.jpg.part` rồi mới đổi tên, nên thư viện ảnh phía server không nhận phải file dở dang.
- Nếu upload lỗi, phần mềm tự kết nối lại và thử lại 3 lần. Ảnh lỗi có dấu **!**; chọn ảnh đó rồi bấm Ctrl+U để upload lại.
- Mật khẩu được lưu dạng chữ thường trong `config.json` trên máy. Đừng chia sẻ file này.

## Cài đặt (⚙)

Mở bằng **Ctrl+,**, nút **Cài đặt** ở cột trái hoặc menu Edit. Rê chuột vào một mục để xem giải thích. Mục nào cần mở lại app thì có ghi chú, và nút **Khởi động lại app** ở góc dưới làm việc đó.

| Thẻ | Có gì |
|---|---|
| **Chung** | Mở lại thư mục lần trước hay không, màn hình chào, hỏi khi thoát; tự mở Ingest khi cắm thẻ; chụp RAW + JPG thì hiện file nào; phân tích AI ngay khi mở thư mục hay chờ tới lúc cần; **âm báo** khi nhập, tether, xuất, chỉnh AI xong (tiếng bíp, âm Windows hoặc file .wav); hiện lại mọi lời nhắc |
| **Preset** | Preset tự áp cho ảnh mới, và **preset riêng cho từng máy ảnh**; mở thư mục chứa preset |
| **Tự động** | Mức của Auto màu (theo độ sáng, khử ám màu, căn mặt, khớp dải màu, màu da), logo (file, vị trí, cỡ) |
| **Mở app ngoài** | Ứng dụng mở bằng Ctrl+Alt+E, định dạng gửi đi (JPEG, TIFF, PNG 8 / 16 bit, file gốc), không gian màu, ppi, tên file, xếp chung stack |
| **File** | Thư mục xuất mặc định; quy tắc tên file (thay ký tự cấm, thay khoảng trắng, **bỏ dấu tiếng Việt**) dùng chung cho xuất, đổi tên và Ingest |
| **Giao diện** | Cỡ chữ và nút (80–150 %); các dòng thanh kéo Thoáng / Gọn; màu nền quanh ảnh, nền toàn màn hình; màu và mức che của Lights Out; dấu, sao, thông tin trên dải phim; ảnh nhỏ đổi theo thông số đã chỉnh; cách phóng to khi nhấp; thẻ mô tả khi rê chuột |
| **Hiệu năng** | GPU tự động / bật / tắt, tên card đang thấy, GPU cho Smart Denoise, GPU cho dò mặt (kèm kết quả đo), **Thông tin hệ thống** (chép được, dùng khi báo lỗi); **giới hạn RAM cho app**, số tiến trình chạy cùng lúc; **thư mục cache và dung lượng tối đa**, nút xoá cache; số ảnh nhỏ giữ trong bộ nhớ; số R G B dưới con trỏ; xem thử khi rê chuột |
| **Màn hình** | Mở app và cửa sổ xem ảnh lớn ở màn hình nào, có toàn màn hình không |
| **Mạng** | Proxy (theo hệ điều hành, không dùng, tự nhập); FTP chờ bao lâu, thử lại mấy lần; mở cài đặt máy chủ gửi và nhận |

- Định dạng, chất lượng JPG và cỡ ảnh xuất đặt ở tab **Export**.
- **Giới hạn RAM**: nên để *Tự động*. Máy yếu hoặc phải mở thêm app khác thì chọn một mức, ví dụ máy 8 GB chọn 4 GB. Mức này tính cả giao diện lẫn các tiến trình chạy nền. Mức càng thấp thì xuất càng ít ảnh cùng lúc, chậm hơn nhưng không treo máy. App giữ mức này bằng cách tự tính trước, nên lúc cao điểm có thể vượt chút ít.
- Auto màu không cần ảnh mẫu: số đo mặc định nằm sẵn trong app. Muốn theo ảnh của bạn thì tạo **Preset màu**.
- Mọi cài đặt lưu trong `config.json` cạnh app. Trạng thái lọc (Tag, sao, crop, đã xuất, đã upload) lưu ở `<thư mục ảnh>/.autoedit/catalog.json`, tắt app rồi mở lại vẫn còn nguyên.

## Chạy không cần giao diện (dòng lệnh)

```
python -m autoedit.app -i "D:\Anh_goc" -o "D:\Anh_xuat" --cull --watch
```
Thêm `--preset "Tên preset"` để dùng preset màu, hoặc `-r <ảnh>` để lấy một ảnh làm mẫu. Nếu đã hiệu chỉnh máy trong giao diện, bản dòng lệnh cũng tự bù màu theo máy (đọc từ `presets/cameras.json`).
Lọc thêm khi dùng dòng lệnh: `--loc-lap` (gộp ảnh lặp, giữ ảnh tốt nhất), `--loai-khong-mat` (loại ảnh không có mặt), `--mat-net 40` (loại ảnh mặt nét dưới 40), `--chu-the-net 30` (ngưỡng chủ thể mờ; `0` = tắt). Ở chế độ `--watch`, ảnh lặp chỉ được gộp trong cùng một đợt ảnh mới vào.
`--watch` để chạy liên tục, `--cull` để bỏ qua ảnh mờ hoặc cháy sáng. File `Chay_Lien_Tuc.bat` dùng lệnh này.

## Cấu trúc mã nguồn (cho người bảo trì)

Chi tiết kiến trúc, luồng dữ liệu, cách chạy thử và quy ước đặt tên: xem **KIEN_TRUC.md**. Tóm tắt:

| Thư mục | Nội dung |
|---|---|
| `autoedit/engine/` | xử lý ảnh thuần, không Qt: đọc / ghi JPG, Develop, chỉnh cục bộ, khử nhiễu, màu theo máy, mask chủ thể |
| `autoedit/ai/` | mô hình AI (OpenCV DNN): tìm người, tách người U²-Net, khuôn mặt + mắt |
| `autoedit/library/` | catalog ảnh, lọc ảnh (culling), phân tích / xuất ảnh, FTP |
| `autoedit/design/` | đọc / ghi PSD, mô hình nhiều lớp + dựng ảnh có thiết kế khi xuất |
| `autoedit/ui/` | giao diện: `mainwindow.py` (cửa sổ chính), `common/`, `culling/`, `develop/`, `retouch/`, `export/`, `learn/`; `tabs.py` cho biết bản này có tab nào (`edit/` đang tạm gỡ) |
| `autoedit/paths.py` | mọi đường dẫn cố định (config.json, mô hình, assets) |
| `autoedit/app.py` | chạy dòng lệnh không giao diện |
| `run_gui.py`, `CES_Studio.spec`, `Dong_Goi_EXE.bat`, `tools/installer/CES_Studio.nsi` | khởi chạy giao diện, đóng gói exe, file cài đặt Setup.exe (NSIS) |
| `Cai_Dat.bat`, `Go_Cai_Dat.bat`, `tools/installer/` | cài / gỡ 1 click (PowerShell) |

## Tab Export

Mở bằng tên **Export** ở thanh trên, **Ctrl+Alt+5**, hoặc **Ctrl+Alt+Shift+E** (File → Xuất...). Ba cột: chọn ảnh và preset bên trái, thiết lập ở giữa, xem trước bên phải.

**Cột trái**
- **Ảnh sẽ xuất**: Ảnh đang chọn · Ảnh đã Tag · Mọi ảnh đang hiện ở lưới · Ảnh đạt (không bị loại) · Chưa xuất hoặc đã sửa sau khi xuất. Ô **Bỏ qua ảnh bị loại**.
- **Preset xuất**: nhấp để nạp vào bảng giữa. **Tích ô** ở nhiều preset để xuất một lượt nhiều bản, ví dụ bản web và bản cỡ gốc; mỗi preset vào một thư mục con riêng (tắt được). Có sẵn: JPG chất lượng cao (cỡ gốc) · Đăng Facebook / web (2048 px) · Gửi nhanh Zalo / Messenger (1200 px, dưới 500 KB) · In ấn (TIFF 300 ppi). Preset có sẵn chỉ đổi định dạng / cỡ / làm nét / metadata, giữ nguyên nơi lưu và cách đặt tên của bạn.
- **Lưu preset...** lưu thiết lập hiện tại vào "Preset của tôi". Chuột phải vào preset của bạn để cập nhật hoặc xoá.

**Cột giữa** (nhấp tiêu đề để thu gọn; khi thu gọn, tiêu đề hiện tóm tắt)

| Mục | Tuỳ chọn |
|---|---|
| **Export Location** | Lưu vào: thư mục xuất (trong ⚙ Cài đặt) / thư mục chọn riêng / cùng thư mục ảnh gốc / Desktop. **Subfolder**: thư mục con. **Existing Files** (khi trùng tên): Hỏi tôi / Đặt tên mới / Ghi đè / Bỏ qua |
| **File Naming** | Tên gốc · tên gốc - số · tên tuỳ chọn - số · tên tuỳ chọn (x / tổng) · ngày - tên gốc · tên tuỳ chọn · **Tự ghép mẫu tên**: gõ chữ xen với biến, ví dụ `{ngay}_{chu}_{so4}`. Nút **Chèn biến** có đủ: tên gốc, số thứ tự, ngày, giờ, máy ảnh, cỡ ảnh... Dòng **Example** cho xem trước |
| **File Settings** | **JPEG** (chất lượng, giới hạn dung lượng, giữ đủ màu 4:4:4 hoặc 4:2:0, progressive) · **WebP** · **AVIF** · **PNG** và **TIFF** 8 / 16 bit. **Color Space**: như ảnh gốc / sRGB / Adobe RGB (1998) / Display P3, có nhúng hồ sơ màu |
| **Image Sizing** | Cạnh dài / cạnh ngắn / rộng & cao / megapixel / phần trăm. Nút **Cỡ hay dùng**: Facebook, Instagram, Story, Zalo, Full HD, 4K, in 10 × 15, in A4. **Không phóng to**. **Resolution** (ppi), kèm cỡ in tính ra cm |
| **Output Sharpening** | Làm nét cho Màn hình / Giấy mờ / Giấy bóng, mức Nhẹ / Vừa / Mạnh |
| **Nội dung ảnh** | Chọn áp phần nào vào ảnh xuất: chỉnh màu + retouch + khử nháy đèn · Smart Denoise (bỏ tích để xuất ngay, không chờ khử nhiễu) · crop · khung và lớp thiết kế (ảnh đã làm ở tab Edit của bản trước). Bỏ hết để xuất ảnh như gốc |
| **Retouch** | Retouch da mặt cả loạt khi xuất, xem mục *Retouch khi xuất* |
| **Watermarking** | Logo CES (theo Cài đặt) · watermark có sẵn · watermark của bạn · **Sửa...** mở Watermark Editor. Bỏ tích = không gắn gì |
| **Metadata** | Tất cả EXIF / chỉ bản quyền / không. Bỏ tên người, vị trí GPS, caption và từ khoá. Điền **Tác giả**, **Bản quyền** cho cả loạt |
| **Post-Processing** | Sau khi xuất: không làm gì / mở thư mục / mở bằng ứng dụng khác. Thêm: upload **FTP**, kêu bíp khi xong |

**Cột phải: xem trước**
- Hiện ảnh sẽ xuất cùng tên file, kích thước, cỡ in, dung lượng ước tính cho cả loạt và chỗ trống còn lại trên ổ. Không đủ chỗ thì app báo trước.
- **Dựng thử** dựng đúng file sẽ xuất (không ghi ra ổ) để xem ở 100 % và biết dung lượng chính xác. Nhấp vào ảnh để đổi giữa vừa khung và 100 %.
- Dung lượng có dấu **≈** là ước tính từ ảnh nhỏ. Với TIFF 16 bit, số ước tính thường cao hơn thực tế; bấm **Dựng thử** để có số đúng.
- **Xuất** để bắt đầu, **Dừng** để bỏ các ảnh chưa xử lý.

**Chạy action Photoshop của bạn sau khi xuất**

Action và panel Photoshop chỉ chạy bên trong Photoshop, nên app giao ảnh cho Photoshop làm bước đó:

1. Trong Photoshop: **File → Automate → Create Droplet...**, chọn action, mục **Destination** chọn **Save and Close** (hoặc một thư mục khác), rồi lưu ra một file `.exe`.
2. Trong CES Studio, tab **Export → Post-Processing**: **After Export** chọn **Mở bằng ứng dụng khác**, dòng **Application** chọn file droplet vừa tạo.
3. Bấm **Xuất**. Xuất xong cả loạt, app đưa hết ảnh cho droplet, Photoshop tự mở từng tấm, chạy action và lưu lại.

**Nên biết**
- Thiết lập tự lưu, không cần bấm lưu.
- **Ctrl+Shift+E** ở bất cứ tab nào xuất ngay ảnh đang chọn theo thiết lập này.
- Khi **tự bấm xuất** mà file đã có và mục Existing Files là "Hỏi tôi", app hỏi: Đặt tên mới / Ghi đè / Bỏ qua các file đó / Huỷ.
- **Xuất ngay khi Tag** và **Tự xuất lại** (nếu bạn tích các ô đó) không hỏi: ảnh đã xuất được ghi đè lên đúng file cũ của nó.
- Đăng thư viện web thì đặt cạnh dài **2048–3000 px**: file nhẹ và xuất nhanh hơn nhiều so với để nguyên 24 MP.
- Đăng web hoặc gửi điện thoại thì để **sRGB**. Adobe RGB xem trên web hay điện thoại thường bị nhạt màu.

### Watermark Editor (sửa logo / chữ bản quyền)

Mở từ tab Export → Watermarking → **Sửa...**

- **Kéo thẳng trên ảnh:** nắm logo kéo tới chỗ muốn đặt, kéo ô vuông ở góc để đổi cỡ. Gần giữa ảnh logo tự hút vào giữa, giữ **Alt** để không hút.
- **Trên:** ô preset watermark, nút **◀ ▶** để xem thử trên các ảnh đang xuất, và **Watermark Style: Text / Graphic** (chữ hay ảnh logo).
- **Các logo trên ảnh:** một watermark gồm tối đa 8 logo và dòng chữ. **Thêm logo**, **Thêm chữ**, **Nhân đôi**, **Bỏ**. Bấm vào logo nào trên ảnh thì sửa logo đó.
- **Image Options** (kiểu Graphic): **Choose...** chọn ảnh PNG (nên nền trong suốt) hoặc JPG; nút **Logo CES** dùng logo trong ⚙ Cài đặt.
  - **Ảnh dọc:** logo riêng cho ảnh chụp dọc.
  - **Nền sáng:** logo riêng khi chỗ gắn có nền sáng, ví dụ logo trắng cho nền tối và logo đen cho nền sáng. App tự đo từng ảnh lúc xuất.
- **Text Options** (kiểu Text): ô dưới ảnh để gõ chữ, được nhiều dòng, có dấu tiếng Việt. Font và Style lấy từ font cài trên máy; căn lề, màu, bóng đổ.
- **Cỡ:** Proportional (tự chọn) / Fit (vừa khít ảnh) / Fill (phủ kín ảnh). Cỡ tính theo bề rộng, bề cao, **cạnh dài** hoặc **cạnh ngắn**; chọn hai loại sau thì ảnh ngang và ảnh dọc có logo bằng nhau. Đơn vị **%** hoặc **px**; px tính trên ảnh đã đổi cỡ lúc xuất.
- **Vị trí:** 9 điểm Anchor kèm khoảng cách tới mép, hoặc **Tự do**.
- **Watermark Effects:** Opacity, **Hoà vào ảnh** (Multiply bỏ nền trắng của logo JPG, Screen bỏ nền đen), **Xoay** góc bất kỳ, xoay 90°.
- **Lặp kín ảnh:** lặp logo khắp ảnh, chỉnh khoảng hở và hàng so le. Hợp cho ảnh xem trước gửi khách.
- **Save** đặt tên và lưu watermark. Nó hiện ngay trong danh sách Watermark của tab Export và được nhớ cho lần sau. Watermark đã lưu ở bản cũ vẫn dùng được và ra ảnh y như trước.
- Watermark có sẵn: **Bản quyền đơn giản (chữ)** "© Ban điều hành Thể thao Nhân văn CES" góc dưới phải; **Logo CES góc dưới phải**.
- Watermark được gắn **sau khi đổi cỡ và làm nét**, nên luôn đúng tỉ lệ trên ảnh xuất.
- Ảnh nào đã tắt logo riêng (thao tác nhanh / Quick Develop) thì không bị gắn watermark.

### Preset Lightroom

Ở tab Develop, đầu panel **Presets** có nút **Nhập** (menu File cũng có hai lệnh đầu):

- **Nhập preset Lightroom...**: chọn một hay nhiều file `.xmp`, `.lrtemplate`, `.zip` hoặc `.dng` (preset cho điện thoại). Có thể kéo file, thư mục thả thẳng vào danh sách preset. File `.zip` không cần giải nén.
- **Nhập cả thư mục preset...**: đọc mọi preset trong thư mục và thư mục con.
- **Lấy màu từ ảnh**: cũng ở *Nhập preset Lightroom...*, đổi loại file sang ảnh rồi chọn một tấm JPG xuất từ Lightroom còn giữ metadata. App tạo preset từ thiết lập ghi trong ảnh.
- **Áp thiết lập Lightroom có sẵn trong ảnh đang chọn**: dành cho ảnh đã chỉnh trong Lightroom và lưu bằng *Save Metadata to File*, hoặc có file `.xmp` cùng tên nằm cạnh. App áp màu và crop. Ảnh Lightroom đã xuất ra thì màu nằm sẵn trong ảnh, app không áp thêm lần nữa.

Preset nhập vào nằm theo nhóm trong panel Presets, dùng được ở Quick Develop và *Preset khi nhập*. Nhấp chuột phải vào tên nhóm để xoá cả nhóm.

**Giống Lightroom tới đâu:** app dùng cùng tên và thang số nhưng công thức riêng, nên màu gần giống, không trùng hoàn toàn. Những phần không đọc được, app liệt kê sau khi nhập: profile không kèm bảng màu trong file, mask, Point Color, và nhiệt độ Kelvin (chỉ có nghĩa với RAW). Preset đời trước Lightroom 4 được đổi gần đúng.

**Profile có bảng màu:** nhiều bộ preset đặt phần lớn màu trong profile. App đọc được bảng màu này, áp cùng preset, và thêm tên profile vào ô **Profile** ở panel Basic; kéo **Amount** (0–200) để giảm hoặc tăng độ mạnh. Preset và profile nằm ở hai file riêng thì chọn cả hai, hoặc nhập nguyên file `.zip`. Bảng màu lưu ở `presets/profiles`; gỡ preset không xoá các file này để ảnh đã chỉnh không mất màu.

**Preset thể thao có sẵn:** nhóm *Có sẵn · Thể thao* gồm 24 preset lấy từ EmulsionPresets (giấy phép MIT) và OpenPresets (CC0), đặt lại tên tiếng Việt. Giấy phép ghi trong file `autoedit/assets/packs/the_thao.json`.

**Get more...** (dòng cuối nhóm preset có sẵn) để cài thêm:
1. **Chọn bộ preset**: tích các bộ muốn cài. Mỗi bộ ghi rõ số preset, tác giả, giấy phép.
2. **Next**: nếu có bộ *Chỉ dùng cá nhân*, app hiện trang cam kết dùng cá nhân, phi thương mại. Tích đồng ý rồi bấm **Đồng ý và cài**. Các bộ khác cài luôn, không qua trang này.
3. **Tải và cài**: app tải thẳng từ trang tác giả. Bộ nào trang không cho app tải thẳng (Football Field), hoặc khi mạng lỗi: bấm **1. Mở trang tải**, tải bản miễn phí, rồi bấm **2. Chọn file đã tải...**.

| Bộ | Số preset | Điều kiện |
|---|---|---|
| EmulsionPresets | 462 | Giấy phép mở MIT |
| Synaptic Presets | 80 | Giấy phép mở GPLv3 |
| Athletic (SparkleStock) | 10 | Chỉ dùng cá nhân |
| Game Day (SparkleStock) | 5 | Chỉ dùng cá nhân |
| Football Field (Cinemora) | 4 | Miễn phí, dùng được cả cho việc có thu tiền; không chia sẻ lại file |

Mỗi bộ nằm thành nhóm riêng trong panel Presets. Mở lại **Get more...** để gỡ.

### Retouch khi xuất

1. Trong tab Export, mở mục **Retouch: da mặt**, tích **Retouch tất cả ảnh khi xuất**.
2. Tích công cụ muốn dùng: **Heal**, **Dodge & Burn**, **Portrait Volumes**, **Làm trắng răng**. Chưa chỉnh gì thì dùng mức Tự nhiên.
3. Bấm **Cài đặt...**: app sang tab Retouch với ảnh đầu tiên trong nhóm sắp xuất. Kéo thanh để xem kết quả; bấm ảnh khác ở dải ảnh bên dưới để thử cùng mức đó. Lúc này bạn chỉ đang đặt thử, thiết lập của từng ảnh không bị đổi.
4. Bấm nút xác nhận để về tab Export (hoặc **Huỷ** để giữ mức cũ), rồi bấm **Xuất**.

- Ảnh đã retouch riêng ở tab Retouch thì mặc định giữ thiết lập riêng. Bỏ tích ô đó để mọi ảnh dùng chung một mức.
- Khi **tắt**, ảnh đã retouch riêng vẫn được xuất kèm retouch của nó.
- Thiết lập được nhớ cho lần sau, kể cả khi xuất nhanh bằng Ctrl+Shift+E và khi tự xuất, và lưu được trong preset xuất.
- Ảnh không có khuôn mặt đủ lớn thì giữ nguyên. Xuất sẽ lâu hơn vì phải tìm khuôn mặt ở từng ảnh.

## Ảnh RAW

App đọc RAW của các hãng phổ biến: Canon (CR2, CR3), Nikon (NEF, NRW), Sony (ARW), Fujifilm (RAF), Panasonic (RW2), OM System / Olympus (ORF), Pentax (PEF), Leica, Hasselblad, Phase One, DNG và nhiều loại khác. Máy quá mới thì có thể phải chờ bản cập nhật của thư viện LibRaw.

- **Lướt ảnh nhẹ như JPG**: lưới, xem trước, xem lớn và AI lọc ảnh dùng JPG đầy đủ mà máy ảnh nhúng sẵn trong file RAW, không phải giải mã.
- **Chỉnh trên dữ liệu thật**: Develop, Edit, Retouch và Export giải mã RAW 16 bit. Ảnh ban đầu được khớp với màu JPG của máy, nên lúc chuyển từ Culling sang Develop màu không nhảy. Vùng sáng vượt mức trắng vẫn còn trong dữ liệu: kéo **Highlights** hoặc **Exposure** xuống là hiện lại.
- **File gốc không bao giờ bị ghi.** Caption lưu ra file `.xmp` cạnh ảnh, Lightroom và Photo Mechanic đọc được. Sao, cờ, chỉnh màu nằm trong `.autoedit` như ảnh JPG.
- **Chụp RAW + JPG**: hai file cùng tên được coi là một tấm. ⚙ Cài đặt Live Ingest → **RAW + JPG** để chọn dùng RAW, dùng JPG, hoặc hiện cả hai.
- **Xuất**: luôn ra JPEG, WebP, AVIF, PNG hoặc TIFF. TIFF 16 bit giữ được nhiều sắc độ nhất.

## CES Studio Lite: chạy từ USB

Bản nhẹ để cắm vào máy nào cũng dùng được ngay, không cài và không cần quyền Admin.

1. Tải `CES_Studio_Lite_<phiên bản>_Portable.zip` ở mục Releases, giải nén cả thư mục vào USB (nên dùng USB 3.0 trở lên).
2. Nhấp đúp `CES Studio Lite.exe`.
3. Thoát app rồi mới rút USB.

- **Có**: Culling, Develop, Export, FTP, ảnh RAW, Smart Denoise, Smart Deflicker, preset. **Không có**: Retouch.
- Ảnh đã làm ở bản đầy đủ mở ra vẫn giữ sao, cờ và chỉnh màu. Ảnh đã có thiết kế làm ở tab Edit của bản trước vẫn xuất đúng.
- Cài đặt, preset và file tạm nằm trong thư mục của app trên USB. Mật khẩu FTP không được ghi lại, trừ khi bạn tích **Nhớ mật khẩu trong USB**.
- **Cập nhật**: giải nén bản mới đè lên thư mục cũ, cài đặt và preset được giữ.
- USB chậm thì lần mở đầu lâu hơn bản cài trên máy.

## Ảnh bị lỗi file (thẻ nhớ / chép dở)

- Ảnh JPG **bị thiếu đoạn cuối** (thẻ nhớ lỗi, rút thẻ khi đang chép...) vẫn mở, phân tích và xuất được như Lightroom, phần thiếu ở đáy ảnh thành xám. Nhật ký ghi một dòng **Cảnh báo** cho ảnh đó; nên chép lại từ thẻ nếu còn.
- File **hỏng hẳn** (không đọc được) chỉ báo "LỖI phân tích" **một lần**. Lọc ảnh không phân tích lại nó nữa, trừ khi file được chép đè bản mới. Trước đây lỗi này làm nhật ký lặp "phân tích lại" liên tục và tiến độ kẹt (vd 822/824).

## Thanh Activity (góc trên trái, như Lightroom Classic)

- Khi có việc đang chạy, chỗ tên app ở góc trên trái đổi thành **dòng trạng thái + thanh tiến trình mảnh**:
  - "Đang phân tích ảnh 12 / 824";
  - "Đang xuất ảnh 3 / 10";
  - "Đang upload FTP 5 / 20".
- Nhiều việc cùng lúc thì xếp chồng 2 dòng (việc thứ 3 trở đi ghi "+n việc khác đang chạy").
- Nút **✕** để huỷ:
  - **Xuất:** bỏ các ảnh chưa bắt đầu xử lý; ảnh đang xử lý dở xuất nốt; ảnh bị huỷ trở lại trạng thái cũ, không báo lỗi.
  - **Upload FTP:** bỏ hàng chờ; file đang upload dở chạy nốt.
- Xong việc, thanh chuyển xanh với kết quả (vd "Đã xuất 16 ảnh · đã huỷ 44 ảnh", "· 2 lỗi") trong khoảng 2,5 giây, rồi hiện lại tên app.

## Hiệu ứng zoom

- Ở Develop, ô preview Culling và cửa sổ xem lớn, phóng to / thu nhỏ có **hiệu ứng trượt mượt khoảng 0,2 giây**:
  - áp dụng cho nhấp chuột, Z / Space, Ctrl + / −, nút Fit / Fill / 1:1 / 2:1, nhấp đúp ở Culling;
  - điểm bạn nhấp nằm yên dưới con trỏ trong suốt hiệu ứng.
- Trong lúc đó bản nét cho mức zoom mới được dựng song song, xong là thay vào. Vì vậy không còn khoảnh khắc ảnh nhảy cục hay hiện "(đang tải ảnh gốc...)".

## Độ mượt giao diện

- **Cuộn mượt** ở mọi nơi: lưới Culling, filmstrip, các panel Develop, tab Export.
  - Mỗi nấc lăn trượt êm khoảng 0,2 s: lưới khoảng 0,8 hàng ảnh, panel 100 px.
  - Lăn nhanh liên tục thì tự tăng tốc tới 3 lần.
  - Touchpad cuộn thẳng theo tay.
- Đang cuộn panel mà chuột đi ngang qua **thanh trượt**, **ô chọn** hay **ô số** thì chúng không "nuốt" nấc lăn nữa: panel không bị khựng và không đổi nhầm giá trị.
  - Muốn chỉnh thanh bằng con lăn: dừng cuộn, rê chuột lên thanh rồi lăn.
  - Ô chọn và ô số chỉ đổi giá trị bằng con lăn sau khi đã bấm vào ô.
- Thumbnail được thu nhỏ sẵn đúng cỡ ô (kể cả màn hình HiDPI 125–150 %), nên cuộn không phải tính lại ảnh.
- **Tự lưu catalog không còn làm khựng app:**
  - Trước đây mỗi 3 giây app ghi lại toàn bộ catalog, khoảng 150 ms với 300 ảnh và 0,5 s với 1000 ảnh. Lúc đó lăn chuột bị khựng nhẹ.
  - Giờ phần trạng thái (sao, cờ, chỉnh màu...) ghi trong khoảng 3 ms. Phần phân tích ảnh (lớn) tách ra file `analysis.json`, chỉ ghi khi có ảnh vừa phân tích xong, ở luồng nền.

## Giới hạn cần biết

- Nhận ảnh **JPG** và **RAW**. RAW mới thử bằng file DNG tự tạo, chưa thử với file từ máy ảnh thật; gặp file không mở được thì gửi lại tên máy và đuôi file.
- Mặt bị che nhiều, quá nhỏ (dưới ~10 px ở ảnh phân tích) hoặc quay hẳn ra sau có thể không nhận ra. Khi đó mask **Chủ thể** dựa vào vùng nổi bật của ảnh.
- Thang nét đo trên chi tiết cạnh. Ảnh không có người, ISO rất cao (nhiễu hạt nhiều) có thể được chấm nét hơn thực tế; người ở sát ống kính, áo trơn ít chi tiết có thể bị chấm lệch; ảnh chủ thể mềm có chủ ý (soft focus, khói, sương) có thể bị chấm mờ. Nên xem cột đỏ trên biểu đồ trước khi chạy lọc.
- **Mắt nhắm**: AI so rất tốt giữa các tấm trong cùng nhóm ảnh lặp. Còn chấm từng ảnh riêng lẻ thì chưa chắc (mắt người châu Á khi cười / nhìn xuống có độ mở thấp tự nhiên), nên tiêu chí loại theo ngưỡng mặc định tắt. Mặt cúi đầu hoặc quay ngang không được chấm mắt.
- **Nắn dáng** nhận nhiều nhất 8 người lớn nhất trong ảnh. Ảnh tập thể đứng chen nhau, người bị che gần hết hoặc quá nhỏ thì có thể không nhận ra; khi đó dùng cọ nắn tay.
- Vùng đã cháy trắng thì không khôi phục được chi tiết.
- Tab Develop không có profile ống kính tự động: méo hình và tối góc còn lại cần chỉnh tay ở Lens Corrections → Manual.
- **Upright**, **Chủ thể** và **Bầu trời** dùng thuật toán tự động. Ảnh ít đường thẳng rõ, hoặc trời và tường cùng màu, có thể cho kết quả chưa đúng: khi đó dùng Guided, hoặc Thêm/Trừ bằng Brush.
- Chưa có Virtual Copy (bản sao ảo). Muốn giữ nhiều phiên bản, dùng Snapshots.
- **Smart Denoise** cho ảnh ISO cao dùng mô hình AI nhỏ, chạy trên máy, không cần mạng. Tăng tốc bằng card đồ hoạ (DirectML) chưa thử được trên card thật trong lúc phát triển: app tự so với CPU, sai khác hoặc chậm hơn thì dùng CPU.
- **GPU (OpenCL)**: chưa thử được trên card đồ hoạ thật trong lúc phát triển. App tự đo và tự bật nếu GPU nhanh hơn. Nếu driver làm app tắt đột ngột lúc đo, lần sau app giữ CPU và không đo lại. Gặp lỗi hiển thị thì tắt trong ⚙ Cài đặt.
- **Dò mặt bằng GPU** cũng chưa thử được trên card thật. Nó chạy ở tiến trình riêng nên driver lỗi không làm tắt app: app ghi vào nhật ký, chuyển về CPU và làm tiếp.
- **Ảnh trùng theo giờ chụp** cần EXIF có phần lẻ giây (SubSecTime) để phân biệt ảnh trong cùng 1 giây. Ảnh đã qua Google Photos / Zalo / Facebook thường mất phần này, khi đó ảnh cùng giây vẫn được so nội dung.
- **Photo Merge**: panorama cần các ảnh chồng nhau khoảng 20–40 %. Ảnh quá ít chi tiết (trời trơn, tường trắng) có thể không ghép được; app báo lý do.
