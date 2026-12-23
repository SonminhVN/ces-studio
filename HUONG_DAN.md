# CES Studio 1.3.3: lọc, chỉnh, crop, gắn logo, xuất và upload ảnh sự kiện

> **Cài nhanh:** giải nén zip, nhấp đúp **`Cai_Dat.bat`**. **Gỡ:** nhấp đúp **`Go_Cai_Dat.bat`** hoặc Settings → Apps. Xem mục *Cài đặt (Windows): 1 click*.

Giao diện lai giữa Photo Mechanic và Lightroom Classic. Thanh trên cùng có năm module như Lightroom: **Culling** (thay cho Library, giao diện kiểu contact sheet của Photo Mechanic), **Develop** (chỉnh màu chuyên sâu kiểu Develop của LrC), **Edit** (ghép thiết kế kiểu Photoshop: mở file PSD của ban thiết kế, chèn khung thi đấu / bảng tên / chữ lên ảnh đã chỉnh), **Retouch** (làm sạch da, Dodge & Burn, tạo khối chân dung) và **Export** (xuất ảnh). Bấm tên module, phím **G** / **D**, hoặc **Ctrl+Alt+1 … 5** để chuyển. Mới dùng lần đầu: bấm **🎓 Learn** ở đầu cột trái tab Culling.

**Vì sao preview nhanh như Photo Mechanic:** file JPG từ máy ảnh luôn chứa sẵn ảnh nhỏ nhúng bên trong (thumbnail EXIF khoảng 160px và ảnh preview khoảng 1600px). Phần mềm cũng đọc thẳng các ảnh nhúng đó, không giải mã ảnh 24MP:
- **Thumbnail**: hiện ảnh nhúng ngay (vài ms mỗi ảnh). Nếu ô lưới to hơn ảnh nhúng, phần mềm giải mã thêm bản nét hơn ở chế độ thu nhỏ DCT (khoảng 30ms).
- **Preview**: hiện ảnh preview nhúng trước (khoảng 15–50ms), rồi thay bằng bản giải mã đúng cỡ màn hình (khoảng 60–150ms). Ảnh kế tiếp, ảnh trước và ảnh sau nữa được nạp sẵn, nên bấm → gần như không phải chờ.

## Có gì mới trong bản này

Danh sách gọn theo từng phiên bản nằm ở file `CHANGELOG.md` và mục Releases trên GitHub.

**1.3.3**
- **Sửa lỗi hết bộ nhớ khi xuất nhiều ảnh.** Mỗi ảnh tốn ít RAM hơn 2 đến 4 lần, app tự tính số ảnh làm cùng lúc theo RAM còn trống. Máy 4 GB RAM dùng được.
- ⚙ Cài đặt → *Hiệu năng* có thêm **Giới hạn RAM cho app** và **Cache trên ổ đĩa** (chọn thư mục, dung lượng tối đa).
- Xuất TIFF, PNG 16 bit giữ thông tin máy ảnh; caption và bản quyền ghi được vào mọi định dạng.

**1.3.2**
- **Ingest từ máy chủ FTP**: cửa sổ Ingest có thêm nguồn **Máy chủ FTP**, nối xong chọn thư mục có ảnh trên cây thư mục (xem mục *Ingest (chép ảnh từ thẻ nhớ)*).

**1.3.1**
- **AI Auto Tone nhanh gần 3 lần**, và được tính trước khi app còn đang phân tích ảnh khác.
- **Phân tích ảnh nhanh hơn** khoảng 1,4 lần. **Dò mặt dùng được GPU**: app tự đo và tự chọn, xem ở ⚙ Cài đặt → *Hiệu năng*.
- Một tiến trình nền bị sập thì app tự mở lại và làm tiếp, không còn báo lỗi hàng loạt.

**1.3.0**
- **Ingest** làm lại (xem mục *Ingest (chép ảnh từ thẻ nhớ)*): cắm thẻ là cửa sổ tự mở, mở nhầm thẻ bằng Mở thư mục cũng được nhận ra; xem trước nơi ảnh sẽ nằm, đổi tên, caption theo mẫu, bản sao, chỉ lấy ảnh khoá hoặc ảnh mới.
- **Nhận ảnh từ máy chủ FTP** thẳng vào app, không cần phần mềm FTP riêng (xem mục *Nhận ảnh từ máy chủ FTP*).
- **Menu File của Culling**: đổi tên hàng loạt, chuyển ảnh, lưu thành file mới, in, trình chiếu, thư mục hay dùng (xem mục *Đổi tên, lưu, in, trình chiếu (menu File)*).
- **Menu riêng cho Develop**, Quick Collection, **chụp nối máy** (xem các mục cùng tên trong phần *Tab Develop*).
- **Cửa sổ Cài đặt** 9 thẻ như Preferences của Lightroom (xem mục *Cài đặt (⚙)*), mở ảnh bằng app ngoài (Ctrl+Alt+E), số R G B dưới con trỏ.
- **Ctrl+M** ở Culling giờ là *Đổi tên ảnh*. Panorama vẫn ở menu Image, và vẫn là Ctrl+M trong Develop. **Ctrl+Alt+X** mở tab Export; xuất mọi ảnh đã Tag là **Ctrl+Alt+Shift+X**.

**1.2.0**
- **Ảnh RAW** (xem mục *Ảnh RAW*): mở, lọc, chỉnh và xuất RAW của mọi hãng máy phổ biến. Lướt ảnh dùng JPG nhúng nên nhẹ; Develop, Edit, Retouch và Export dùng dữ liệu RAW thật.
- **CES Studio Lite** (xem mục *CES Studio Lite: chạy từ USB*): bản giải nén là dùng, có Culling, Develop, Export.
- **Giao diện Culling mới**: bố cục giữ nguyên; nút, thanh kéo, tab, ô tích và ô ảnh được vẽ lại, nền xám trung tính để nhìn màu ảnh không bị lệch.
- **Tab Edit hết giật**: phần ghép lớp viết lại bằng Rust. Số đo ở mục *Độ mượt giao diện*.
- **Mở thư mục, phân tích và chuyển ảnh nhanh hơn**: thông tin nhiều ảnh được đọc cùng lúc, mỗi file chỉ đọc một lần khi phân tích.
- **Màu mặc định không cần file ảnh mẫu**: bộ cài không còn `ref_mau.jpg`. Auto màu dùng bộ số đo có sẵn trong app, kết quả như cũ. Ảnh mẫu riêng bạn đã chọn vẫn dùng được.
- **Color Mixer có nút kéo trên ảnh ở từng mục** Hue, Saturation, Luminance: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên hoặc xuống, app tự chỉnh đúng thanh của màu đó.

**1.1.0**
- **Xoá ảnh bị loại bằng nút hoặc phím Delete** (Culling): nút **Xoá n ảnh bị loại** ở panel *Lọc hỗ trợ* và nút thùng rác trên thanh lọc. App hỏi trước, rồi chuyển vào Thùng rác. Phím này chỉ xoá ảnh đang bị đánh dấu loại, không đụng tới ảnh khác.
- **Khung crop gợi ý màu vàng luôn hiện trên ảnh**, ở mọi chế độ, không cần bấm Crop.
- **Chế độ Thủ công**: các ô chỉ dành cho Auto 1 phần và Full Auto xám đi, không tích được. Đổi chế độ thì lựa chọn cũ trở lại.
- **Cột trái Culling**: các panel xếp từ trên xuống. Panel đang mở luôn hiện đủ các dòng, thiếu chỗ thì cuộn cả cột.
- **AI Auto Tone đo toàn khung trước, rồi mới tới khuôn mặt**: ảnh có mặt sáng không còn làm cả khung bị tối. **Ảnh trong nhà** được giữ biểu đồ sáng lệch nhẹ sang trái, chừa vùng sáng nhất. Áp preset **Nhà thi đấu** là app coi ảnh chụp trong nhà ngay; không áp thì app tự nhận.
- **Auto của Color Mixer chỉ đổi Color Mixer**, giữ nguyên cân bằng trắng (Temp / Tint). Mỗi mục Hue, Saturation, Luminance có nút **Reset** riêng.
- **Vectorscope** ngay dưới histogram của Develop: xem ảnh ám màu gì, da có đúng màu không. Thu gọn, phóng to hoặc ẩn được (xem mục *Histogram*).
- **Quick Sync** (Develop) hiện cửa sổ chọn mục cần chép, và chép từ ảnh **chọn trước** sang ảnh **chọn sau**, không theo thứ tự sắp xếp.
- **Mở app là đầy màn hình**. **F11** ẩn cả thanh Windows, app nhớ cho lần sau. **Thoát** thì app hỏi lại, và báo nếu còn ảnh đang chép, đang xuất hoặc chờ gửi FTP.
- **Màn hình khởi động** hiện mỗi lần một câu nói của danh nhân, khoảng 3 giây (nhấp chuột để vào ngay). Trong lúc đó app nạp sẵn mô hình AI và các tab, nên vào là dùng được ngay.
- **Bộ cài mang tên CES Studio**: file cài đặt, thư mục cài và mục trong Settings → Apps. Cài đè lên bản cũ thì cài đặt, FTP, preset và logo được chuyển sang. Nếu bạn đã ghim app cũ ở thanh taskbar thì ghim lại một lần.

**Learn: học từng công cụ trên ảnh demo** (xem mục *Chế độ Learn*)
- Nút **🎓 Learn** ở đầu cột trái tab Culling. Chọn một trong 5 mô-đun: Nhập ảnh, Hậu kỳ ảnh, Edit ảnh, Retouch ảnh, Xuất ảnh. App nhảy tới đúng tab, giải thích từng thanh, tự kéo thử cho xem, phần nào biết rồi thì bỏ qua.

**Tab Export** (xem mục *Tab Export*)
- Cửa sổ Export cũ thành tab thứ 5: chọn nhóm ảnh, xem trước đúng file sẽ xuất, thêm WebP / AVIF / 16 bit / không gian màu, mẫu đặt tên tự ghép, xuất một lượt nhiều preset.
- **Retouch khi xuất**: bật / tắt, chọn công cụ, nút **Cài đặt...** để sang tab Retouch xem trước rồi quay lại.

**Smart Denoise mới: AI khử nhiễu và phục hồi nét cho JPG** (xem mục *Smart Denoise*)
- Một nút làm hai việc: AI khử nhiễu rồi bù nét lại. Có hai thanh **Mức khử** và **Phục hồi nét**, kéo lúc nào cũng được mà không phải chạy lại AI.
- Chọn cả loạt rồi bấm một lần, ở **Quick Develop** (Culling) hoặc panel **Detail** (Develop). Copy / Paste / Sync / preset cũng mang theo; mỗi ảnh được đo và khử riêng ở nền.

**Smart Deflicker: khử nháy đèn** (xem mục *Smart Deflicker*)
- Tích một ô, app tự dò từng ảnh: có nháy thì khử trước rồi mới khử nhiễu, không nháy thì bỏ qua. Sân nhiều đèn lệch pha thì khử riêng từng vùng. Thanh **Khử nháy** chỉnh mạnh nhẹ.

**Rê chuột để xem công cụ làm gì**
- Rê chuột lên một nút, thanh kéo hay công cụ rồi để yên: thẻ mô tả hiện ra với tên, phím tắt và lời giải thích. Bấm **F1** lúc đó để đọc đúng mục trong sách này. Tắt ở ⚙ Cài đặt → *Hướng dẫn*.

**Preset Lightroom** (xem mục *Preset Lightroom*)
- Đọc `.xmp`, `.lrtemplate`, `.zip`, `.dng`, cả thư mục, hoặc lấy màu từ ảnh JPG đã xuất bằng Lightroom.
- Đọc được cả bảng màu nằm trong **Profile** của preset; tên profile hiện ở ô *Profile* của panel Basic, chỉnh độ mạnh bằng *Amount*.
- 24 preset thể thao giấy phép mở có sẵn trong app. **Get more...** ở cuối danh sách preset để cài thêm bộ khác.

**Crop gợi ý: bỏ được ở từng ảnh**
- Ở **Full Auto** (hoặc khi tích **Auto crop**), ảnh tự dùng crop gợi ý. Ảnh nào không ưng thì bấm **Không dùng crop gợi ý** ở mục Crop: ảnh lấy lại cả khung hình. Bấm lần nữa để dùng lại. Nút có ở cửa sổ xem lớn, trong công cụ Crop của Develop, và trên thanh ô preview của Culling (ghi ngắn là **Bỏ gợi ý / Dùng gợi ý**).
- Ở Culling, chọn nhiều ảnh rồi bấm thì áp cho tất cả; ảnh đã crop tay không bị đụng tới khi bỏ gợi ý.
- Muốn sửa lại vùng crop: bấm **R** ở Develop, cả ảnh hiện ra để kéo khung. Khung vàng nét đứt là gợi ý, khung trắng là crop của bạn.

**Mở thư mục lớn không còn treo**
- Bản trước đọc thông tin từng ảnh ngay trên giao diện, nên thư mục 2.000 ảnh nằm trên ổ mạng làm app đứng hàng chục giây. Giờ việc đọc chạy nền: cửa sổ dùng được ngay, ảnh hiện dần, góc trên trái ghi **Đang đọc thư mục n / N**.
- Đổi sang thư mục khác hoặc đóng thư mục giữa chừng: app bỏ phần đang đọc và phần phân tích còn xếp hàng của thư mục cũ.
- Live Ingest và tự lưu cũng chạy nền, nên ổ mạng chậm không làm khựng thao tác.

**Develop: chỉnh và zoom mượt hơn**
- Kéo thanh thì ảnh đổi theo liên tục. Bản trước chờ tới lúc dừng tay mới dựng ảnh nếu chuột di nhanh.
- Khi phóng to, app chỉ dựng đúng vùng đang nhìn ở độ phân giải gốc, nên thả tay là nét lại sau chưa tới nửa giây trên ảnh 24 MP (trước mất 2–3 giây).

**Tab Retouch** (Ctrl+Alt+4): xoá mụn và khuyết điểm da, làm đều sáng tối, tạo khối khuôn mặt. Xem mục *Tab Retouch*.

**Quick Develop có Auto của Color Mixer**: hàng **Color Mixer → Auto** tính riêng cho từng ảnh đang chọn, có Hoàn tác.

**GPU tự bật**: lần chạy đầu app đo thử card đồ hoạ và tự bật nếu nhanh hơn CPU, không cần vào Cài đặt.

**Spot Healing và Content-Aware (tab Edit)**: chọn mẫu và nối vân tốt hơn, vùng lấp bớt nhoè, đường kẻ và vân gạch liền mạch.

**AI Auto Tone có thanh tiến trình** ở góc trên trái, ghi rõ đang tới ảnh thứ mấy và có nút ✕ để huỷ.

**Crop đồng bộ hai chiều giữa Culling và Develop**
- Bấm **R** ở Develop: khung bắt đầu đúng phần ảnh đang thấy (crop ở Culling hoặc gợi ý auto crop), không bị ép về tỉ lệ gốc. Ô Aspect có thêm **Theo khung hiện tại**.
- Đang kéo khung mà đổi tab hoặc sang ảnh khác: khung được áp luôn. Muốn bỏ thì bấm **Esc** trước.
- **Undo** ở Develop không còn trả ảnh về crop cũ. **Reset** rồi Enter lấy lại cả ảnh, kể cả ảnh có gợi ý auto crop.

**Chạy lọc chỉ xét các ô đã tích**: ảnh trùng có ô tích riêng trong mục Tiêu chí, **mặc định tắt**. Bản trước tự giữ 2 ảnh mỗi loạt chụp dù không chọn gì. **Cháy sáng quá** cũng có ô tích riêng.

**Full Auto không còn tự xuất ảnh**: chế độ này chỉ lọc và crop, bạn xem lại rồi tự bấm Xuất. **Auto màu** mặc định tắt ở mọi chế độ, kể cả Full Auto; muốn dùng thì tích **Auto màu / sáng**.

**Culling: chép ảnh, caption, preset cho ảnh mới** (chi tiết ở mục *Chép ảnh sang thư mục khác* và *Caption và thông tin ảnh*)
- **Ingest** và **Live Ingest** có thêm ô **Chép thêm một bản sang** (không bắt buộc): mỗi ảnh được ghi vào cả hai nơi.
- **Ctrl+Y** hoặc nút **Chép ảnh đạt sang thư mục** ở panel Lọc hỗ trợ: chép ảnh đã lọc sang thư mục khác.
- **Ô caption ngay dưới ảnh** (Ctrl+I) và cửa sổ **Caption và thông tin ảnh** (phím **I**), lưu thẳng vào file JPG.
- **Quick Develop**: ô Saved Preset có đủ mọi preset; thêm ô **Tự áp preset cho ảnh mới (Live Ingest)** để bật / tắt.
- **Live Ingest không còn làm nhảy ảnh đang xem**: ảnh đang chọn, preview và vị trí cuộn đứng yên khi ảnh mới vào.

**Tab Edit: giao diện mới, nhẹ hơn**
- Nút bo tròn, đầu panel dạng thẻ, biểu tượng nét mảnh như Photoshop thay cho các ký tự cũ. Rê chuột lên nút nào cũng có chú thích.
- Thanh tuỳ chọn: kiểu vùng chọn (mới / thêm / bớt / giao), căn lề, đậm / nghiêng đổi thành nút bấm.
- Panel Layers: khoá lớp và khoá điểm trong suốt là hai nút nhỏ; lớp có hiệu ứng, chỉnh màu hoặc bị khoá hiện biểu tượng ở cuối dòng.
- Rê chuột, đổi công cụ, chọn lớp phản hồi nhanh hơn. Số đo ở mục *Độ mượt giao diện*.

**Tab Edit thành một bản "Photoshop" đầy đủ hơn**: cập nhật theo danh sách tính năng / phím tắt bạn gửi, nay có gần 350 lệnh. Chi tiết ở mục *Module Edit*. Những thứ đáng thử trước:
- **Sửa ảnh**: Spot Healing, Healing Brush, Patch, Content-Aware Move, Content-Aware Fill, Clone, Red Eye, Dodge / Burn / Sponge, Blur / Sharpen / Smudge, History Brush. Nét sửa nằm ở lớp "Sửa ảnh" riêng, ảnh gốc giữ nguyên.
- **Lớp chỉnh màu** (Curves, Levels, Hue/Saturation, Selective Color...): sửa lại lúc nào cũng được. Lớp chỉnh màu trong file PSD giờ **có tác dụng thật**, trước đây chỉ được nhập ở dạng ẩn.
- **Chọn vùng**: Object Selection, Quick Selection, Magnetic Lasso, Color Range, Focus Area, Select and Mask, Quick Mask (Q).
- **Hơn 50 bộ lọc**, Filter Gallery, Camera Raw Filter, Liquify, Fade.
- Chọn nhiều lớp cùng lúc (di chuyển, biến đổi, căn, chia đều), thước, đường dẫn, lưới, bắt dính, Pen, Image Size, Trim, Perspective Crop.
- **Ctrl+F** tìm lệnh theo tên; **Ctrl+Alt+Shift+K** xem và tự đổi phím tắt.

**Hướng dẫn trực quan cho người mới**: lần đầu mở mỗi module, app tự chạy một lượt giới thiệu ngắn: làm sáng từng công cụ chính, kèm bong bóng giải thích. Bấm **Tiếp** / **Quay lại** (hoặc phím → ←), **Esc** để bỏ qua. **Tìm hiểu thêm** mở đúng mục trong sách hướng dẫn. Xem lại bất cứ lúc nào bằng nút **?** ở góc trên phải, hoặc menu Help. **F1** mở sách hướng dẫn đầy đủ ngay trong app (có ô tìm).

**Tên mới: CES Studio**, theo Ban điều hành Thể thao Nhân văn CES. Góc trên trái giữ kiểu logo chữ 2 dòng như cũ: "Ban điều hành Thể thao Nhân văn CES" / "CES Studio". Bản cài mới tự dọn tên cũ (AutoPhotoDesk) và chuyển cài đặt sang thư mục mới; dữ liệu ảnh giữ nguyên. Muốn đổi tên khác: sửa `APP_NAME` / `APP_SUB` trong `autoedit/__init__.py`.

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
  2. **Dự đoán độ sáng theo phong cách CES**: mô hình học từ 300 ảnh ban đã chỉnh.
     - **Đo toàn khung trước, khuôn mặt sau**: mặt tối thì được nâng lên, còn mặt vốn đã sáng thì không kéo cả khung tối xuống. Mặt và màu áo rực được chặn để không cháy.
     - **Ảnh trong nhà**: giữ dáng biểu đồ của chính ảnh, điểm sáng nhất dừng ở khoảng 87 %, nên biểu đồ lệch nhẹ sang trái và tường, áo trắng còn chi tiết.
  3. **Cộng phong cách riêng của bạn** (xem dưới).
  4. **Đặt các thanh** Exposure / Contrast / Highlights / Shadows / Whites / Blacks (+ Vibrance). Kết quả là thanh kéo, sửa tiếp được. Dòng chữ nhỏ dưới nút cho biết AI nhận ra gì.

  **Học phong cách của bạn**: bấm AI Auto Tone, kéo lại các thanh theo ý bạn, rồi sang ảnh khác. App so ảnh của bạn với ảnh AI đề xuất và ghi nhớ chênh lệch. Lần sau AI áp thói quen chung của bạn, và ưu tiên cách bạn từng chỉnh những ảnh **cùng loại cảnh**. Giữ nguyên kết quả AI cũng được tính là "đồng ý". Nút **⋯** cạnh AI Auto Tone: xem phong cách đã học, bật / tắt học, **xuất / nhập** phong cách ra file để chia sẻ trong ban, quên hết. Dữ liệu nằm ở `presets/ai_style.json` trên máy bạn, chỉ gồm số liệu, không có ảnh.

  Thử với hai "người dùng ảo" có gu khác nhau (sai số so với gu của họ, càng nhỏ càng tốt): người thích ảnh sáng trong 6,3 → **4,8 sau 3 ảnh** → 4,4 sau 60 ảnh; người thích ảnh tối đậm 5,7 → **3,5 sau 3 ảnh** → 3,9 sau 60 ảnh. Nghĩa là chỉ cần chỉnh lại vài ảnh là AI đã theo gần hơn hẳn, chỉnh thêm nữa thì ít cải thiện.

  **Đo hiệu quả** (sai số độ sáng ΔL trong không gian Lab, càng nhỏ càng tốt; 150 ảnh không dùng để học, bị làm hỏng phơi sáng / tương phản / màu ngẫu nhiên rồi cho tự khôi phục):

  | | Ảnh hỏng | Auto cũ | AI v1 | **AI v2 (hiện tại)** |
  |---|---|---|---|---|
  | Sai số toàn ảnh | 9,76 | 7,03 | 6,74 | **3,13** |
  | Sai số vùng mặt | 13,66 | 7,73 | 7,36 | **2,97** |
  | Số ảnh bị làm tệ hơn | | 32/150 | 28/150 | **2/150** |

  - Bài đo này cho biết AI bắt được phong cách CES tốt tới đâu, vì ảnh đích là ảnh ban đã chỉnh. Ảnh học gần như toàn bóng đá.
  - Với cảnh lạ (quán cà phê, sân khấu, lễ), AI tự nhận ra và **chỉnh thận trọng** hơn. Ở ảnh quán cà phê bạn gửi, v2 lệch Auto của Lightroom Classic nhiều hơn v1 (2,80 so với 1,31) vì nó theo gu CES: mặt người sáng hơn. Chỉnh lại vài ảnh loại đó là AI học theo.
  - **Tự áp cho ảnh Live Ingest**: tab Culling → Quick Develop → tích **"Tự AI Auto Tone cho ảnh Live Ingest"**. Ảnh đã xuất sẽ tự xuất lại.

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
- **AI Auto Tone tự động**: tích ô trong Quick Develop để ảnh Live Ingest được AI Auto Tone ngay khi vào (xem *AI Auto Tone*).
- **Chép thêm một bản sang** (tuỳ chọn): mỗi ảnh mới nhận được chép thêm sang thư mục bạn chọn, giữ thư mục con của từng máy. Ảnh có sẵn từ trước không được chép.
- **Ảnh đang xem đứng yên**: ảnh mới vào không làm đổi ảnh đang chọn. Nếu ảnh đang xem bị tự loại hoặc bị gom vào stack, nó vẫn hiện cho tới khi bạn chuyển sang ảnh khác.
- **Preset khi nhập**: chọn một preset Develop (có sẵn, theo ảnh mẫu, hoặc của bạn) để tự áp cho mọi ảnh mới vào (Live Ingest, Ingest, mở thư mục). Ô chọn nằm ở cột trái Culling, trong Quick Develop (có ô tích bật / tắt), hộp Ingest và Cài đặt Live Ingest; đổi ở một nơi thì các nơi kia đổi theo.

**Photo Merge** (menu Image → Photo Merge, chọn 2 ảnh trở lên)
- **HDR (Ctrl+H)**: ghép các ảnh chụp bù trừ sáng (bracketing). Tự căn chỉnh rung tay, **Deghost** bỏ bóng người / vật di chuyển.
- **Panorama (Ctrl+M)**: ghép ảnh chụp lia ngang / dọc. Phép chiếu **Spherical** (chiếu cầu, góc rộng) hoặc **Flat / Scan** (phẳng: tài liệu, bảng, tường), **Auto Crop** cắt viền trống.
- **HDR Panorama**: mỗi vị trí chụp một bộ bracketing; app tự chia bộ theo bù sáng EXIF, ghép HDR từng bộ rồi ghép panorama.
- Cửa sổ có ảnh xem trước. Kết quả lưu cạnh ảnh đầu tiên (`tên-HDR.jpg`, `tên-Pano.jpg`, `tên-HDR-Pano.jpg`), kèm EXIF của ảnh giữa, tự vào danh sách và được chọn. Ghép chạy nền, xem tiến độ trên thanh Activity.

**Trợ lý AI (Claude)**: panel đầu tiên ở cột phải Develop, xem mục *Trợ lý AI* bên dưới.

**Tab Retouch**: tab thứ 4 (Ctrl+Alt+4). Xem mục *Tab Retouch*.

**Tăng tốc GPU**: app **tự bật**. Lần chạy đầu (và mỗi khi đổi card) app đo ngầm vài giây rồi bật nếu GPU nhanh hơn CPU; máy không có GPU rời thường giữ CPU. Kết quả ghi ở nhật ký. Muốn tự quyết: ⚙ Cài đặt → **Tăng tốc GPU (OpenCL)**, app sẽ giữ theo lựa chọn của bạn. Tăng tốc phần làm mờ / khử nhiễu của preview Develop và khi xuất.

**Dò mặt bằng GPU**: khi phân tích ảnh đầu tiên sau mỗi lần cập nhật, app đo thời gian dò mặt bằng CPU và bằng GPU (DirectML) rồi chọn cách có lợi. Kết quả đo hiện ở ⚙ Cài đặt → *Hiệu năng*. Bỏ tick ô **Dò mặt khi phân tích ảnh dùng GPU** để luôn dùng CPU; tick lại thì app đo lần nữa. Dò mặt chỉ là một phần của việc phân tích, nên có GPU mạnh thì tổng thời gian cũng chỉ giảm một phần.

**Module Edit mượt hơn, phím như Photoshop**: xem mục *Module Edit* → *Công cụ*.

### Trợ lý AI (Claude)

Panel **Trợ lý AI (Claude)** ở đầu cột phải tab Develop (nhấp tiêu đề để mở).
- Gõ yêu cầu bằng tiếng Việt rồi **Gửi** (Ctrl+Enter), ví dụ "nền tối hơn, da sáng hồng tự nhiên", "màu phim cũ", "ảnh này cần chỉnh gì?". Hoặc bấm nút gợi ý: **Tự chỉnh đẹp · Sáng trong · Điện ảnh · Đen trắng · Nhận xét**.
- App gửi ảnh đang xem (thu nhỏ ~1280 px) + các thông số chỉnh hiện tại tới Claude. Claude trả lời bằng lời khuyên và (nếu cần) bộ thông số mới: White Balance, Tone, Presence, Tone Curve, Color Mixer, Color Grading, Detail, Vignette, Grain, Đen trắng.
- **Tự áp dụng** (mặc định bật): thông số được áp ngay, ghi thành một bước History "Trợ lý AI: ...", **Ctrl+Z** để bỏ. Tắt ô này thì chỉ hiện đề xuất, bấm **Áp dụng** nếu muốn dùng.
- Hỏi tiếp được: Claude nhớ các lượt hỏi trước của cùng ảnh ("tối thêm chút nữa").
- **Đăng nhập** (làm 1 lần trên mỗi máy): bấm nút **🔑 Đăng nhập Claude** trong panel (hoặc cứ gõ yêu cầu và Gửi, app tự mở hộp đăng nhập).
  1. Bấm **Mở trang lấy key**: trình duyệt mở trang Claude Console. Đăng nhập (hoặc tạo tài khoản), bấm **Create Key** rồi **Copy**.
  2. Quay lại app: app **tự nhận key vừa copy**, tự kiểm tra (miễn phí, không tốn credit) và đăng nhập. Yêu cầu bạn gõ lúc nãy được gửi luôn.

  Key được nhớ trên máy (trong `config.json`, đừng chia sẻ file này). Key hỏng / bị xoá thì app tự mở lại hộp đăng nhập. Nút ⚙ trên tiêu đề panel: đổi key, **Đăng xuất**, và **Tuỳ chọn** (mô hình, mức suy nghĩ). Máy đã chạy `ant auth login` hoặc có biến `ANTHROPIC_API_KEY` thì bấm Đăng nhập với ô key trống.

  Đây là tài khoản **Claude Console**, tính phí theo lượng dùng, tách riêng với gói claude.ai (gói claude.ai không dùng được cho app khác).
- **Mô hình**: Claude Opus 5.5 (mặc định, tốt nhất) · Claude Sonnet 5.5 (nhanh, rẻ hơn) · Claude Haiku 5.5 (rẻ nhất). **Mức suy nghĩ**: Nhanh / Cân bằng / Kỹ hơn.
- Cần mạng. Nếu báo lỗi, app hiện lý do: chưa đăng nhập, key sai / hết hạn, hết tín dụng (credit), quá nhiều yêu cầu, mất mạng.

## Giao diện Culling (tối, kiểu Library của Lightroom Classic)

Tab Culling dùng giao diện tối giống Library của LrC (cùng tông với tab Develop): panel xám đậm, nút bo góc, ô chọn không viền, thanh cuộn mảnh. Cách thao tác và phím tắt vẫn như Photo Mechanic. Cửa sổ xem ảnh lớn (Space) cũng dùng giao diện tối.


- **Menu** (File / Edit / Image / View / Tools / Help) giống Photo Mechanic. File có mọi việc với file ảnh: mở, Ingest, nhận từ FTP, trình chiếu, đổi tên, chép / chuyển, xoá, lưu thành file mới, mở bằng app khác, upload, xuất, in (xem mục *Đổi tên, lưu, in, trình chiếu*). Sang tab Develop thì thanh menu đổi sang bộ riêng của Develop. **Ctrl+E** mở ảnh đang chọn ở module Edit (như "Edit in Photoshop" của LrC).
- **Cột trái gồm các panel thu gọn được như Library của Lightroom**: nhấp thanh tiêu đề (▾ / ▸) để mở hoặc thu gọn; panel thu gọn chỉ còn thanh tiêu đề. Panel đang mở luôn hiện đủ các dòng; cột dài hơn màn hình thì lăn chuột để cuộn cả cột. App nhớ panel nào đang mở. Thứ tự: Thao tác nhanh · **Lọc hỗ trợ (Assisted Culling)** · Quick Develop · Tác vụ.
- **Panel "Thao tác nhanh"** (cột trái) gồm các mục thu gọn được (nhấp ▾ / ▸ ở tên mục, app nhớ trạng thái):
  - **NHẬP ẢNH**: Mở thư mục, **Ingest**, **Live Ingest** (nút sáng lên khi đang chạy), **Nhận ảnh từ máy chủ FTP**.
  - **XUẤT & GỬI**: tab Export, Xuất ảnh Tag, Chép / chuyển ảnh, **FTP Upload**, Cài đặt FTP.
  - **CHẾ ĐỘ XỬ LÝ**: Thủ công / Auto 1 phần / Full Auto và các tuỳ chọn auto.
  - **CÀI ĐẶT**.
- Mục **LỌC & MÀU** cũ đã gộp vào panel **Lọc hỗ trợ** (mục con **▸ Màu**: đích Auto màu, Bù màu theo máy, Preset màu..., Hiệu chỉnh màu theo máy...).
- **Quick Develop** (giữa cột trái, cũng có trong cửa sổ xem lớn), giống Quick Develop của Lightroom: chỉnh nhanh cho nhiều ảnh mà không cần vào tab Develop.
  - **Áp cho**: *Ảnh đang chọn* hoặc *Tất cả ảnh đang hiện* (theo bộ lọc hiện tại, ví dụ chỉ ảnh đã Tag).
  - **Saved Preset**: áp một preset chỉnh tay đã lưu ở tab Develop.
  - **White Balance**: Như lúc chụp / Auto (theo ảnh mẫu) / Trời mây / Bóng râm / Đèn sợi đốt / Đèn huỳnh quang / Flash. Bấm ◀ để mở thêm Temp, Tint.
  - **Tone Control**:
    - **Auto**: Auto Tone cho từng ảnh. Phần mềm tự tính Exposure / Highlights / Shadows / Whites / Blacks riêng cho mỗi ảnh, sau đó vẫn sửa được ở tab Develop. Ảnh vốn đã sáng vừa thì gần như giữ nguyên.
  - **Color Mixer → Auto**: tự chỉnh từng kênh màu (da, cỏ, trời...) riêng cho từng ảnh, giống nút **Auto** của Color Mixer trong Develop. Cân bằng trắng và các thanh sáng tối giữ nguyên.
    - Bấm **◀ / ▼** ở Tone Control để thu gọn (chỉ Exposure, Clarity, Vibrance) hoặc mở chi tiết (Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Clarity, Vibrance, Saturation).
  - **Nút « ‹ › »**: cộng / trừ **tương đối** vào thiết lập hiện có của từng ảnh, như Lightroom. Exposure: ‹ › = 1/3 stop, « » = 1 stop. Các thanh khác: ‹ › = 5, « » = 20.
  - **Reset All**: xoá chỉnh tay. **↶ Hoàn tác**: lùi lại các lần áp gần nhất (tối đa 20 lần).
  - Ảnh đã xuất mà bị chỉnh lại sẽ được tự xuất lại.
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
  - **Auto màu / sáng**, **Auto crop**, **Gắn logo**: Theo chế độ / Bật / Tắt.
  - **Đích màu**: theo đích chung, màu mặc định, hoặc một preset màu bất kỳ. Ví dụ ảnh chụp trong nhà dùng preset "Futsal", ảnh ngoài trời dùng preset khác.
  - **Preset chỉnh tay**: các preset đã lưu ở tab Develop, nhấp đúp để áp.
  - **Về theo chế độ**: bỏ hết tuỳ chọn riêng.

  Các tuỳ chọn này được dùng cả khi xem bản chỉnh (E) lẫn khi xuất / Full Auto.
- **Crop**: Crop (C), tỉ lệ, Copy / Paste crop sang các ảnh đang chọn, Xoá, Dùng / Không dùng crop gợi ý.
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
3. Xong, bộ cài hỏi có mở app ngay không. Mỗi lần chạy app sẽ hiện màn hình khởi động có logo CES.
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

## Chế độ Learn

Nút **🎓 Learn** ở đầu cột trái tab Culling (hoặc Help → *Learn*). App hỏi bạn muốn học mô-đun nào:

| Mô-đun | Tab | Nội dung |
|---|---|---|
| **Nhập ảnh** | Culling | nhập ảnh, xem, chấm sao, lọc tự động, crop nhanh, Quick Develop |
| **Hậu kỳ ảnh** | Develop | preset, crop, xoá đốm, mask, từng thanh Basic đến Calibration, Smart Denoise, Smart Deflicker, copy và sync |
| **Edit ảnh** | Edit | vùng chọn, xoá vật thừa, cọ, chữ, lớp, tách người, menu |
| **Retouch ảnh** | Retouch | xoá mụn, làm đều da, tạo khối khuôn mặt |
| **Xuất ảnh** | Export | nơi lưu, đặt tên, định dạng, kích thước, logo, FTP |

- App mở bộ 14 ảnh demo có sẵn, nhảy tới tab tương ứng, làm sáng từng thanh công cụ kèm lời giải thích.
- **▶ Xem thử**: app tự kéo thanh trên ảnh demo để thấy tác dụng. Bạn cũng kéo thử được ngay trên thanh đang sáng.
- **Tiếp / Quay lại** hoặc phím → ←. Bấm tên công cụ trong bong bóng để nhảy tới công cụ đó. **Mục lục** để chọn phần. **Bỏ qua phần này** khi đã biết.
- **Esc** hoặc **✕** để nghỉ, lần sau app hỏi học tiếp từ chỗ cũ.
- Ảnh, chỉnh sửa và thiết lập của bạn không bị đụng tới. Trong lúc học, Live Ingest, FTP và các chế độ tự động tạm tắt; thoát ra app mở lại đúng thư mục, ảnh và tab trước đó.

## Quy trình làm việc

1. **Mở thư mục** (Ctrl+O) hoặc **Ingest** từ thẻ nhớ: chọn thư mục mà ảnh từ các máy đổ về (thẻ nhớ, máy chụp tethering, ổ mạng, thư mục đồng bộ...). Phần mềm nạp ảnh có sẵn và tự bật **Live Ingest**.
2. **Live Ingest**: phần mềm theo dõi thư mục, kể cả thư mục con. Ảnh mới chép xong (kích thước file đã ổn định) được tự thêm vào hàng chờ. **Ô preview không tự nhảy sang ảnh mới**: bạn đang xem ảnh nào thì vẫn ở ảnh đó.
3. Mỗi ảnh được phân tích nền: độ nét, độ sáng, mặt người, gợi ý crop. Độ nét (0–100) hiện ở góc dưới mỗi ô: `nét 92/75` = chủ thể 92, mặt 75 (chỉ một số khi không thấy mặt).
4. Lọc ảnh, crop, rồi xuất theo một trong 3 chế độ dưới đây.

## Ba chế độ (chọn ở mục "Chế độ xử lý" trong bảng Thao tác nhanh)

| Chế độ | Phần mềm làm gì |
|---|---|
| **Thủ công** | Bạn tự lọc (tag, sao, loại) và tự crop. Khi xuất chỉ áp crop tay, gắn logo nếu tích "Gắn logo". Không chỉnh màu. Các ô của hai chế độ kia xám đi, không tích được. |
| **Auto 1 phần** (mặc định) | Bạn tự lọc và chọn ảnh. Khi xuất, phần mềm tự làm những phần bạn tích: **Auto crop**, **Auto màu/sáng**, **Gắn logo**. **Auto màu/sáng mặc định tắt**: màu giữ đúng như máy chụp + những gì bạn chỉnh ở Develop (hoặc dùng Khớp màu theo ảnh mẫu). Tích lại nếu muốn tự chỉnh màu như trước. Tích thêm **"Xuất ngay khi Tag"** thì ảnh được xuất ngay khi bấm T. |
| **Full Auto** | Ảnh mới đến được tự lọc: đánh dấu loại theo các ô đã tích ở panel Lọc hỗ trợ; tự crop. **Không tự xuất**: bạn xem lại rồi bấm Xuất (Ctrl+Shift+E), lúc đó ảnh được crop, gắn logo, và chỉnh màu nếu bạn tích **Auto màu / sáng** (mặc định tắt). Khi bật chế độ này, phần mềm hỏi có lọc luôn các ảnh đã có hay không. |

Ở mọi chế độ, crop tay luôn được ưu tiên hơn auto crop. Sửa crop một ảnh đã xuất thì ảnh đó **tự được xuất lại** (và upload lại nếu đang bật tự upload). 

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
| **Ctrl+Alt+E** | mở bằng app khác |
| **B** · **Ctrl+B** | đưa vào Quick Collection · chỉ hiện Quick Collection |
| **Ctrl+L** | tắt / bật bộ lọc đang đặt |
| **E** | xem trước bản đã chỉnh (crop + màu + chỉnh tay + logo) |
| **D** / **G** | sang module Develop / về Culling |
| **Ctrl+Alt+1 / 2 / 3 / 4 / 5** | Culling / Develop / Edit / Retouch / Export |
| **P** | bật/tắt ô preview bên phải |
| **Z** | zoom 100% / về vừa khung (nhấp đúp vào ảnh cũng được) |
| **Ctrl+Shift+E** | xuất ngay theo thiết lập lần trước (lần đầu thì mở tab Export) |
| **Ctrl+Alt+X** hoặc **Ctrl+Alt+Shift+E** | mở tab **Export** cho các ảnh đang chọn |
| **Ctrl+Alt+Shift+X** | xuất mọi ảnh đã Tag |
| **Delete** (hoặc **Ctrl+Backspace**) | xoá các ảnh bị loại (Thùng rác / chỉ bỏ khỏi danh sách) |
| **Ctrl+Delete** | xoá ảnh đang chọn (có hỏi) |
| **S** · **Ctrl+K** · **Ctrl+Shift+K** | mở / gộp stack · gom ảnh đang chọn thành stack · unstack |
| **Ctrl+H** | Photo Merge: HDR (Panorama ở menu Image) |
| **Ctrl+E** | mở ảnh ở module Edit |
| **Ctrl+U** | upload FTP các ảnh đang chọn (đã xuất) |
| **F11** | ẩn / hiện thanh Windows (toàn màn hình) |
| **Ctrl+A** | chọn tất cả (Shift / Ctrl + nhấp chuột để chọn nhiều) |

Các thao tác tag, sao, nhãn, loại áp dụng cho mọi ảnh đang chọn. Thanh lọc phía trên lưới cho phép xem theo: Đã Tag / Chưa Tag / Ảnh đạt / Bị loại / Đã xuất / Chưa xuất / Lỗi, theo số sao, theo nhãn màu, tìm theo tên. Sắp xếp được theo giờ chụp (ảnh từ nhiều máy xếp chung theo thời gian), tên file, thứ tự nhận, hoặc điểm chất lượng.

Huy hiệu trên ô ảnh: **✓** đã xuất · **FTP** đã upload · **FTP…** đang upload · **LOẠI** bị loại (rê chuột vào để xem lý do) · **✂** có crop tay · **!** lỗi · thanh màu dưới đáy ô là nhãn màu.

## Crop thủ công

Bấm **✂ Crop (C)**, chọn tỉ lệ (theo ảnh gốc, 3:2, 4:5, 1:1, 16:9, tự do...), rồi:
- kéo góc để đổi cỡ (giữ đúng tỉ lệ),
- kéo bên trong khung để di chuyển,
- kéo ngoài khung để vẽ khung mới.

Khung vàng nét đứt là **gợi ý auto crop**, luôn hiện trên ảnh ở mọi chế độ khi ảnh có gợi ý. Bấm **Dùng crop gợi ý** để nhận, **Không dùng crop gợi ý** để lấy lại cả ảnh (nút chỉ hiện khi ảnh có gợi ý). **Xoá crop** bỏ crop tay; nếu đang bật Auto crop hoặc Full Auto thì ảnh quay về gợi ý.

## Tab Develop: chỉnh màu kiểu Lightroom Classic

Bấm **Develop** trên thanh module (phím **D**; phím **G** để quay lại Culling). Giao diện tối xám-đen và bố cục giống Develop của Lightroom Classic:

- **Trái:** Navigator · Presets · Snapshots · History · Copy... / Paste
- **Giữa:** ảnh lớn + thanh công cụ (Loupe / Trước-Sau, cờ, sao, Zoom)
- **Phải:** Histogram · Vectorscope · dải công cụ (Crop, Spot, Mắt đỏ, Masking) · các panel chỉnh · Auto Sync / Sync (Quick Sync) / Reset
- **Dưới:** filmstrip

**Giao diện mềm kiểu LrC:** thanh kéo mảnh với con trượt tam giác nhỏ (sáng lên khi rê chuột, trắng khi kéo; thanh Temp / Tint / Hue... có dải màu). Nhấp vào đâu trên thanh thì con trượt nhảy tới đó và kéo tiếp được ngay. Nhấp đúp vào nhãn hoặc thanh để về mặc định, rê chuột lên thanh rồi lăn chuột để chỉnh từng nấc. Nút bo góc chuyển màu nhẹ, ô chọn không viền (chỉ hiện khung khi rê chuột), thanh cuộn mảnh. Dải công cụ dưới histogram là các biểu tượng (Crop, Spot, Mắt đỏ, Masking; tên hiện khi rê chuột). Filmstrip dùng ô xám bo góc như LrC: cờ ở góc trái (nhấp để Tag), sao ở đáy, dấu **±** là ảnh đã chỉnh.

Mọi panel đều mở/đóng được bằng cách nhấp vào tiêu đề. Chuột phải lên tiêu đề để bật **Solo Mode** (mở panel này thì panel khác tự đóng). Công tắc nhỏ ở đầu panel tắt tạm tác dụng của cả panel để so sánh.

### Menu của Develop

Sang tab Develop, thanh menu đổi sang bộ riêng xếp như Lightroom Classic. Các mục về Import và Catalog không có, vì app làm việc thẳng trên thư mục.

- **File**: chụp nối máy, nhập preset Lightroom, xuất theo preset, Quick Collection, bộ sưu tập, bộ lọc ảnh, in.
- **Edit**: hoàn tác, chọn ảnh theo sao / nhãn màu / Tag, Cài đặt.
- **Develop**: preset, snapshot, đặt thiết lập hiện tại làm preset tự áp khi nhập, xoá History.
- **Photo**: mở ở tab Edit, mở bằng app khác, Photo Merge, stack, cờ, sao, nhãn màu, caption.
- **Settings**: mọi lệnh Copy / Paste / Sync / Reset, **Match Total Exposures** (Ctrl+Alt+Shift+M: dựa vào tốc độ, khẩu độ, ISO để đưa cả loạt về cùng độ sáng với ảnh đang xem).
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
- **Máy ảnh gửi qua FTP**: app nhận theo thiết lập ở *Nhận ảnh từ máy chủ FTP*.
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
| **Chủ thể** | tự nhận diện người |
| **Bầu trời** | tự nhận diện trời |
| **Brush** | phím K; giữ Alt để xoá. Có Size, Feather, Flow, Density |
| **Linear Gradient** | phím M; kéo trên ảnh |
| **Radial Gradient** | phím Shift+M; kéo từ tâm ra |
| **Dải màu** | nhấp vào màu cần chọn |
| **Dải sáng** | chọn theo khoảng độ sáng |

- Mỗi mask có thể **Thêm / Trừ / Giao** với thành phần khác, có ô **Đảo mask** và **Amount**.
- Thanh chỉnh riêng cho vùng mask: Temp, Tint, Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Texture, Clarity, Dehaze, Hue, Saturation, Sharpness, Noise, cùng vòng màu để phủ màu.
- **O** bật/tắt lớp phủ đỏ. **H** ẩn/hiện ghim.
- Tích hoặc bỏ tích ở danh sách mask để bật/tắt từng mask. Nhấp đúp vào tên mask để đổi tên.

### Các panel chỉnh

| Panel | Nội dung |
|---|---|
| **Basic** | Xử lý Màu / Đen trắng (V), **Profile** (Màu, Sống động, Phong cảnh, Chân dung, Trung tính, Phẳng, Đơn sắc) + Amount. **Auto màu** bật/tắt và chọn đích (ảnh mẫu / preset màu đã đo). Cân bằng trắng gồm ống hút (W), danh sách As Shot / Auto / Trời mây / Bóng râm / Đèn sợi đốt / Huỳnh quang / Flash, và Temp, Tint. Tone có nút **Auto** (Ctrl+U) và Exposure, Contrast, Highlights, Shadows, Whites, Blacks. Presence gồm Texture, Clarity, Dehaze, Vibrance, Saturation |
| **Tone Curve** | **Parametric**: đường cong theo 4 vùng, kéo trong ô để chỉnh vùng dưới con trỏ, 3 tay nắm chia vùng. **Point**: kênh RGB / Đỏ / Lục / Lam. Nút tròn có hai mũi tên lên xuống là **Target Adjustment**: kéo lên/xuống ngay trên ảnh để chỉnh vùng tông ở đó |
| **Color Mixer** | **Khớp màu theo ảnh mẫu** (xem mục riêng bên dưới). **HSL**: Hue / Saturation / Luminance / Tất cả cho 8 màu. **Color**: chọn một màu rồi chỉnh H/S/L của màu đó. **B&W**: mix 8 màu, có nút Auto. Cạnh tên mỗi mục Hue / Saturation / Luminance có nút tròn **kéo trên ảnh**: bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên hoặc xuống, app tự chỉnh đúng các thanh của màu đó |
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

### Smart Denoise

Khử nhiễu ảnh ISO cao như Denoise của Lightroom, nhưng dùng được cho **JPG**. Một nút làm hai việc: AI khử nhiễu rồi bù nét lại.

- **Ở đâu:** Develop → **Detail**, ngay trên phần khử nhiễu thủ công; và Culling → **Quick Develop**.
- **Mỗi ảnh chạy một lần, ở nền.** App đo nhiễu từng ảnh: ảnh sạch thì để nguyên, nhiễu nhẹ thì khử nhẹ, ISO cao bị bết thì dùng mô hình AI. Trong lúc đó bạn cứ chỉnh tiếp. Tiến độ và nút ✕ để huỷ nằm ở góc trên trái.
- **Mức khử** (0–100): hoà ảnh gốc với bản đã khử. 100 là khử hết, 30 là giữ lại nhiều hạt cho tự nhiên.
- **Phục hồi nét** (0–100): 50 là đúng như AI dựng lại, thấp hơn thì mềm như ảnh gốc, cao hơn thì cạnh sắc hơn.
- Kéo hai thanh là thấy ngay, không phải chạy lại AI. Bấm nút lần nữa để tắt.

**Làm cho cả loạt, có ba cách:**
1. **Culling:** chọn các ảnh, bấm **Smart Denoise** trong Quick Develop. Ánh sáng và màu của từng ảnh giữ nguyên. Hai thanh lấy tấm đầu làm mẫu: kéo cho tấm đó, các tấm còn lại nhận đúng con số ấy.
2. **Develop:** chọn các ảnh trên filmstrip rồi bấm nút hoặc kéo thanh, giống như trên.
3. **Copy / Paste / Sync:** ví dụ ảnh 1 đã chỉnh màu và để Mức khử 30, chọn 100 ảnh rồi bấm **Sync**. App chép màu, ánh sáng trước, sau đó khử nhiễu lần lượt từng ảnh với mức 30.

**Nên biết:**
- Xuất ảnh khi chưa khử xong: app tự khử nốt rồi mới xuất.
- Kết quả lưu ở `.autoedit/denoise` cạnh ảnh, nên mở lại không phải chạy lại. Ảnh gốc không bị sửa. Muốn cất ở ổ khác, đặt dung lượng tối đa (mặc định 10 GB) hoặc xoá bớt: ⚙ Cài đặt → *Hiệu năng* → **Cache trên ổ đĩa**. Ảnh nào cần thì app khử lại.
- App dùng card đồ hoạ (DirectML, Windows) nếu chạy nhanh hơn CPU, tắt ở ⚙ Cài đặt. Nhật ký ghi rõ đang chạy bằng gì và mất bao nhiêu giây mỗi ảnh. Máy không có card rời thì ảnh 24 MP mất vài phút.
- AI dựng lại cạnh dựa trên những gì còn trong ảnh. Chữ rất nhỏ đã nhoè hẳn có thể ra hình dạng không đúng: giảm **Phục hồi nét** hoặc **Mức khử** nếu gặp.

### Smart Deflicker

Đèn LED và đèn cao áp sáng tối theo chu kỳ điện. Chụp nhanh dưới đèn sân, các ảnh trong cùng loạt lệch sáng, lệch màu, hoặc một ảnh có sọc sáng tối. Ô **Smart Deflicker** nằm ngay dưới Smart Denoise, ở cả Develop và Quick Develop.

- **Tích ô** là xong: app dò từng ảnh, ảnh có nháy được đưa về độ sáng và màu chung của loạt, sọc được san phẳng. Ảnh không nháy thì bỏ qua. Khử nháy luôn làm trước khử nhiễu.
- **Khử nháy** (kéo tay, 0–200): 100 là đúng mức đo được, thấp hơn giữ lại một phần, cao hơn thì bù mạnh tay. Kéo thanh ở ảnh chưa thấy nháy: app dò lại kỹ hơn.
- **Tự dò**: mở ảnh nào ở Develop, app dò ảnh đó ở nền. Dòng chữ dưới ô cho biết có nháy hay không, chênh bao nhiêu, và so với mấy ảnh cùng loạt. Tắt ở nút **▾** → *Tự dò khi mở ảnh*.
- Nút **▾** (Develop): khử cả loạt chụp này · dò mọi ảnh trong thư mục · khử mọi ảnh đã dò thấy nháy.
- Hộp **Copy / Sync / New Preset** có ô **Smart Deflicker** trong nhóm Detail. Sang ảnh khác, app chỉ chép mức khử rồi tự đo lại cho từng ảnh, vì mỗi ảnh bắt một đoạn khác của chu kỳ đèn.

**Nên biết:**
- Kết quả tốt nhất khi có từ 2 ảnh chụp liên tiếp cùng cảnh: app so các ảnh với nhau để tách nháy đèn khỏi cảnh. Dải tối rộng gần bằng nửa khung chỉ dò được theo cách này.
- Khử nháy là bù sáng và màu, không vẽ thêm chi tiết. Vùng tối đen hoặc cháy trắng hẳn không cứu được.
- **Sân có nhiều đèn lệch pha** (mặt cỏ khi xanh khi tím, tường khi xanh khi hồng, áo đổi màu giữa các tấm): app canh các ảnh của loạt theo chuyển động rồi khử riêng từng vùng. Dòng chữ ghi *từng vùng sáng tối, ngả màu khác nhau*. Cách này cần từ 2 ảnh chụp liên tiếp, ảnh lẻ không làm được.
- Thử trên 16 ảnh thật chụp sân đêm (Sony A9, 1/800–1/1000 s, ISO 20000): chênh lệch sáng giữa các ảnh giảm 83–91%, lệch màu giảm 74–91%. Tấm nháy quá nặng thì nên bỏ, vì phần thiếu sáng kéo lên sẽ nhiều hạt.
- Lần sau nên bật *Anti-flicker* / *Flicker reduction* trong máy ảnh, hoặc dùng màn trập cơ.

### Khớp màu theo ảnh mẫu (Color Mixer)

Dùng khi muốn cả loạt ảnh có **tông màu giống bộ ảnh mẫu** mà bạn đã ưng (ảnh đã chỉnh của CES, ảnh của một nhiếp ảnh gia...).

**Hồ sơ có sẵn (★):** **bóng đá-sân cỏ-tối**: bóng đá sân cỏ buổi tối dưới đèn (cỏ xanh-vàng tươi, áo trắng sạch, màu áo rực, nền tối), đo từ 300 ảnh mẫu của CES. Hồ sơ có sẵn cũng nằm ở panel **Presets** (cột trái), nhóm **Có sẵn · Theo ảnh mẫu**: chọn các ảnh ở filmstrip rồi nhấp tên hồ sơ là khớp màu luôn. Hồ sơ bạn tự tạo cũng hiện ở nhóm này.

1. **Tạo hồ sơ màu** (làm 1 lần): mở panel **Color Mixer**, bấm **+** cạnh ô "Hồ sơ", chọn *Tạo từ các file ảnh...*, *Tạo từ một thư mục...* hoặc *Tạo từ các ảnh đang chọn ở filmstrip*, rồi đặt tên. Phần mềm đo màu từng kênh (hue, độ bão hoà, độ sáng của 8 kênh màu và màu của các vùng trắng / xám) và lưu ở `presets/match/<tên>.json`. Nên dùng 5–30 ảnh mẫu cùng tông, nội dung giống ảnh bạn hay chụp (cùng môn thể thao / cùng kiểu sân).
2. **Khớp màu:** chọn hồ sơ rồi bấm **Khớp màu**. Ảnh đang xem được chỉnh; nếu đang chọn nhiều ảnh ở filmstrip thì **mọi ảnh đang chọn** được chỉnh (mỗi ảnh tính riêng, chạy nền, khoảng 0,3 giây một ảnh).
3. Kết quả là giá trị trên các thanh **Temp / Tint** và **24 thanh HSL** (Hue / Saturation / Luminance của 8 kênh). Bạn sửa tiếp bằng tay như bình thường. **Ctrl+Z** để hoàn tác. Auto màu cũ của ảnh được tắt để không chỉnh chồng.

Tuỳ chọn ở dòng dưới:
- **WB**: khớp cân bằng trắng theo các vùng trắng / xám. **HSL**: khớp 8 kênh màu. **Sáng**: khớp cả Exposure (mặc định tắt, vì độ sáng phụ thuộc cảnh).
- **Mức** (20–100 %): 100 % = giống hồ sơ nhất có thể, thấp hơn = nhẹ tay hơn.

Hồ sơ ghi cả **mức dao động tự nhiên** giữa các ảnh mẫu (cùng tông nhưng cảnh khác nhau). Ảnh nào đã nằm trong mức đó thì coi như đúng tông và gần như không bị đổi; chỉ phần lệch vượt ra ngoài mới được kéo về. Vì vậy ảnh đã đẹp sẽ không bị chỉnh hỏng (thử trên 20 ảnh mẫu giữ lại: đổi trung bình ΔE 0,7, mắt thường gần như không thấy), còn ảnh nhạt màu / ám màu rõ thì 19–20/20 ảnh được kéo về gần tông mẫu. Muốn kéo mạnh hơn thì để **Mức** 100 % rồi chỉnh thêm tay.

Ảnh mẫu thường khác cảnh với ảnh đang chỉnh, nên phần mềm chỉ chỉnh ở mức một "tông màu" thường tạo ra (không đẩy thanh ra biên), giữ màu da (kênh Đỏ / Cam khó xoay Hue hơn) và Tint (ám tím / xanh lá) được chỉnh dè dặt hơn Temp. Kênh màu nào ảnh gần như không có thì thanh của nó đứng yên. Bấm **+ → Mở thư mục hồ sơ** để chép hồ sơ sang máy khác, **+ → Xoá hồ sơ đang chọn** để xoá.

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
- **Cột 4:** Masking.
- Nhấp ô cha để tích / bỏ cả panel. Ô cha hiện **■** khi chỉ chọn một phần.
- **Check All** / **Check None**. **Subset** chọn nhanh: Default, Tất cả, Basic, Tone, Màu, Detail & Effects, Không chọn.
- Lựa chọn của Copy và Sync được nhớ cho lần sau, kể cả sau khi tắt app. Preset Develop cũ (lưu theo nhóm) vẫn mở và áp đúng.

| Nút | Phím | Tác dụng |
|---|---|---|
| **Copy...** | Ctrl+Shift+C | mở hộp **Copy Settings** (giống LrC) để chọn mục cần sao chép từ ảnh đang xem |
| **Paste** | Ctrl+Shift+V | dán cho tất cả ảnh đang chọn |
| **Sync** (khi chọn 1 ảnh) | | mở menu: **Sync thiết lập gần nhất** (Ctrl+Alt+V, thiết lập của ảnh vừa chỉnh gần nhất) hoặc **Sync thiết lập trước đó** (ảnh chỉnh trước đó nữa). Rê chuột lên nút để xem tên 2 ảnh nguồn |
| **Quick Sync** (khi chọn từ 2 ảnh) | Ctrl+Alt+S | nút **Sync tự đổi chữ thành "Quick Sync" và chuyển xanh dương**. Bấm là hiện cửa sổ tích mục cần chép (app nhớ lựa chọn lần trước, mặc định là tất cả trừ Transform, Spot, Red Eye, Mask và Crop), rồi chép từ **ảnh chọn trước** sang **các ảnh chọn sau**, không phụ thuộc thứ tự sắp xếp. Cửa sổ ghi rõ lấy từ ảnh nào. Đang chọn 1 ảnh mà bấm Ctrl+Alt+S: lấy từ ảnh bạn vừa xem trước đó |
| nút **▾** cạnh Sync | | menu đủ: Sync gần nhất / trước đó, Quick Sync, **Sync từ ảnh đang xem...** (Ctrl+Shift+S) |
| công tắc **Auto Sync** | | bật lên thì mỗi thay đổi áp cho **tất cả** ảnh đang chọn (nút ghi "Auto Sync") |
| **Reset** | Ctrl+Shift+R | xoá chỉnh của các ảnh đang chọn |

Chọn nhiều ảnh ở filmstrip bằng Ctrl/Shift + nhấp (dùng chung lựa chọn với Culling). Quy trình nhanh: chọn và chỉnh một ảnh chuẩn → giữ Ctrl / Shift chọn thêm cả loạt cùng ánh sáng → nút chuyển xanh **Quick Sync** → bấm → Enter.

Ảnh đã chỉnh có huy hiệu **✎**. Nếu ảnh **đã xuất** rồi mới chỉnh, ảnh có huy hiệu **↻** và **tự xuất lại** (cùng upload lại nếu đang bật tự upload) khi bạn chuyển sang ảnh khác hoặc quay về Culling.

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
| | + / - (Shift: bước lớn) | tăng / giảm thanh đang chọn |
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
- **Vùng da**: tích **Hiện vùng da được chỉnh** (phím **O**) để xem app đang tác động ở đâu; tích **Gồm cả tai và cổ** để xử lý thêm da ngoài khuôn mặt.

**So sánh** trước / sau bằng phím **\** hoặc các nút chia đôi màn hình. "Trước" ở tab này là ảnh đã chỉnh màu nhưng chưa retouch. **Reset** chỉ bỏ phần retouch, giữ chỉnh màu.

Giới hạn: khuôn mặt nhỏ (ảnh toàn cảnh sân) hoặc quay ngang hẳn có thể không được nhận. Đây là công cụ do app tự viết, không phải plugin của hãng khác.

## Module Edit: ghép thiết kế kiểu Photoshop

Dùng khi ban thiết kế làm khung thi đấu, bài đăng, bảng tên... bằng Photoshop rồi gửi file `.psd` cho bên biên tập. Ảnh chỉnh xong ở Develop chuyển sang Edit (**Ctrl+Alt+3** hoặc bấm "Edit"), chèn thẳng các lớp trong PSD vào ảnh, sửa chữ rồi xuất. Filmstrip chọn ảnh vẫn ở dưới cùng như Develop.

**Bố cục** giống Photoshop: thanh menu riêng (Tệp / Sửa / Ảnh / Lớp / Chọn / Bộ lọc / Xem / Cửa sổ / Trợ giúp), thanh tuỳ chọn công cụ, hộp công cụ bên trái (ô màu chính / màu nền ở dưới cùng), vùng làm việc ở giữa, bên phải là Properties, Layers, History.

**Lớp "Ảnh (Develop)"** là ảnh đã chỉnh ở Develop. Lớp này luôn lấy ảnh mới nhất: quay lại Develop đổi màu thì ảnh trong thiết kế đổi theo, và khi xuất JPG dùng ảnh độ phân giải gốc (không bị mờ).

### Mở file Photoshop (Tệp → Mở / nhập, Ctrl+O)

Phần mềm tự đọc PSD và PSB (8 / 16 / 32-bit; RGB, CMYK, Grayscale, Indexed). Hộp thoại hiện ảnh xem trước và cây lớp; bỏ tích các lớp không cần. Có 3 cách đưa vào:

1. **Thêm các lớp đã chọn vào ảnh.** Các lớp giữ nguyên: nhóm, blend mode, opacity / fill, mask, clipping mask, hiệu ứng. Chữ vẫn sửa được. Chọn cỡ: phủ kín ảnh / vừa trong ảnh / kéo giãn / theo chiều ngang / giữ nguyên pixel.
2. **Dùng làm khung / mẫu thiết kế.** Canvas lấy đúng cỡ PSD (ví dụ 1080×1350 cho bài đăng), ảnh được đặt vào chỗ của lớp giữ chỗ. Đặt tên lớp giữ chỗ trong PSD là **"ẢNH"** hoặc **"PHOTO"** để phần mềm tự nhận; nếu không, chọn lớp trong danh sách. Ảnh tự co phủ kín khung (cắt phần thừa).
3. **Gộp cả file thành 1 lớp.** Giống hệt Photoshop, kể cả các hiệu ứng phần mềm chưa vẽ được, nhưng không sửa riêng từng lớp.

Tích **Áp cho tất cả ảnh đang chọn** để chèn cùng lúc vào nhiều ảnh (chọn nhiều ảnh ở filmstrip bằng Ctrl/Shift + bấm).

### Module Tách người (người đè lên chữ "FULL TIME")

Ý tưởng: ảnh gốc ở dưới cùng → các lớp thiết kế PSD đè lên (lúc này chữ FULL TIME che mất người) → tách người ra thành một lớp riêng, đặt lên trên chữ → thêm hiệu ứng cho người nổi bật.

1. Nhập PSD bằng cách **Dùng làm khung**, chọn "Toàn bộ canvas (ảnh nằm dưới cùng)".
2. Ở panel Layers, bấm chọn lớp chữ cần nằm sau người (ví dụ "FULL TIME").
3. Mở module: **Lớp → Tách người khỏi ảnh nền** (**Ctrl+Alt+K**), nút 👤 trên hộp công cụ, hoặc nút **Tách người…** trên thanh thao tác nhanh khi đang chọn lớp ảnh. Lần đầu mất khoảng 2–5 giây để phân tích ảnh (mô hình AI U²-Net chạy trên máy, không cần mạng).
4. Trong hộp thoại:
   - **Người tìm thấy**: mỗi người một dòng có ảnh nhỏ. Bỏ tích người không muốn đưa lên (ví dụ người đứng xa phía sau). Bấm vào tên để thấy khung của người đó trên ảnh. "Giữ cả người nhỏ / bị che" giữ phần người ngoài các khung.
   - **Xem**: lớp phủ đỏ (vùng bỏ đi), trên nền đen / trắng, ô caro, hoặc mask trắng đen để soi mép.
   - **Chỉnh mép**: Làm trơn, Dời mép (âm = thu vào, bỏ viền sáng quanh tóc / vai), Làm mềm, Độ sắc.
   - **Cọ sửa**: vẽ thẳng lên ảnh bên trái để Thêm vào / Bớt đi. Giữ Alt để đổi tạm, lăn chuột để đổi cỡ cọ.
   - **Hiệu ứng cho nổi bật**: chọn kiểu (Viền trắng + bóng đổ, Viền trắng, Phát sáng trắng, Phát sáng vàng + bóng, Bóng đổ mềm, Không hiệu ứng) rồi chỉnh màu / cỡ viền, phát sáng, bóng đổ.
   - **Đặt lớp người**: *Ngay trên lớp đang chọn* (mặc định khi đang chọn một lớp: người đè lên chữ FULL TIME nhưng vẫn nằm dưới tỉ số, logo như ảnh mẫu) hoặc *Trên cùng* (đè lên mọi lớp).
   - **Tự tách lại khi áp thiết kế cho ảnh khác**: bật thì mỗi ảnh tự tách người của chính nó.
5. Bấm **Tạo lớp người**. Muốn sửa lại: chọn lớp "Người (tách nền)" rồi mở module lần nữa (nút đổi thành **Cập nhật lớp người**, giữ nguyên vị trí lớp).

Lớp người vẫn lấy ảnh từ Develop nên đủ nét khi xuất, và đi theo khi dời / phóng / xoay lớp ảnh. Muốn người nổi hơn nữa: bấm **Chỉnh màu** trên thanh thao tác nhanh (nút "Tự động nổi bật" làm sáng, tăng tương phản và độ rực cho riêng lớp người). Mép chỗ nào chưa khéo thì vẽ lên mask bằng Brush (B): đen để bỏ, trắng để thêm.

Cách nhanh: chọn lớp ảnh, bấm **Xoá nền** trên thanh thao tác nhanh (Ctrl+Alt+B). Phần mềm tạo ngay lớp người trên cùng với viền trắng + bóng đổ, không qua hộp thoại. Với lớp pixel khác (ảnh dán vào, PNG cầu thủ...), nút này thêm mask chủ thể cho chính lớp đó. Muốn tự chọn vùng thì dùng **Chọn → Chọn chủ thể**, chỉnh thêm rồi **Ctrl+J**.

### Thanh thao tác nhanh (dưới ảnh)

Khi đang chọn **lớp ảnh** (ảnh chính, lớp người, lớp pixel), dưới ảnh hiện một thanh nổi:

| Nút | Tác dụng |
|---|---|
| Xoá nền | tách nhanh người / chủ thể (xem trên) |
| Tách người… | mở module Tách người |
| Chỉnh màu | bảng chỉnh màu riêng cho lớp: Phơi sáng, Độ sáng, Tương phản, Vùng sáng, Vùng tối, Nhiệt độ màu, Tint, Hue, Bão hoà, Vibrance; nút "Tự động nổi bật". Không phá ảnh: mở lại là chỉnh tiếp, "Đặt lại" để bỏ. Lớp có chỉnh màu hiện biểu tượng nửa tròn trong Layers. |
| Biểu tượng người | chọn chủ thể (vùng chọn quanh người) |
| Biểu tượng mask | thêm mask (theo vùng chọn nếu có) |
| Khung 4 góc | Free Transform |
| fx | Layer Style |
| Dấu ba chấm | lật / xoay, sắp xếp, Blending Options, nhân bản, xuất lớp PNG, xoá lớp... |

Khi **có vùng chọn**, thanh đổi thành: Đảo vùng chọn, Tạo mask, Lớp từ vùng chọn, tô màu, Feather, Bỏ chọn. Kéo tay nắm 6 chấm để dời thanh, nhấp đúp để về giữa. Ẩn / hiện: **Xem → Ẩn / hiện thanh thao tác nhanh**. Nút "Prompt to edit" (sửa ảnh bằng AI tạo sinh) không có, vì cần mô hình rất nặng.

### Áp một thiết kế cho cả loạt ảnh

- **Tệp → Áp thiết kế này cho các ảnh đang chọn** (Ctrl+Alt+Shift+A). Khung ảnh của từng ảnh tự co theo tỉ lệ ảnh đó.
- **Lưu thiết kế thành mẫu (.apd)** để dùng lại cho sự kiện sau, rồi **Mở mẫu** cho ảnh khác.
- Lớp "Sửa ảnh" (nét healing, clone...) và bản pixel của ảnh chỉ đúng với một ảnh, nên tự được bỏ ra khi áp thiết kế sang ảnh khác hoặc lưu mẫu. Lớp chỉnh màu, chữ, hình, khung thì áp bình thường.
- Thiết kế **tự lưu theo từng ảnh** (`<thư mục ảnh>/.autoedit/edit/<tên ảnh>.apd`). Khi xuất JPG (Ctrl+Shift+E, xuất lại), ảnh được ghép thiết kế rồi mới gắn logo. Ảnh có thiết kế ghi "có thiết kế" trên dòng filmstrip. **Tệp → Xoá thiết kế** để về ảnh gốc.

### Công cụ (phím tắt như Photoshop)

Nút có tam giác nhỏ là một **nhóm**: nhấn giữ (hoặc chuột phải) để mở. Bấm phím = công cụ dùng gần nhất trong nhóm, **Shift + phím** = đổi vòng.

| Phím | Công cụ |
|---|---|
| V | **Move**. Bấm vào hình để tự chọn lớp (Ctrl+bấm để tạm tắt), Shift+bấm chọn thêm lớp; kéo ô vuông trên khung để co giãn, kéo ngoài góc để xoay. Alt+kéo: nhân bản. Phím mũi tên: dịch 1 px (Shift: 10 px). |
| M | **Chọn vùng** chữ nhật / elip / một hàng / một cột pixel. Shift: thêm, Alt: trừ, Shift+Alt: giao. Giữ Shift khi kéo: vuông / tròn. |
| L | **Lasso** tự do / **Polygonal** (bấm từng đỉnh, Enter để đóng) / **Magnetic** (rê theo mép, tự bám) |
| W | **Object Selection** (khoanh khung quanh vật) / **Quick Selection** (quét để chọn) / **Magic Wand** (theo màu) |
| C | **Crop** (tỉ lệ có sẵn, lưới, làm thẳng; Enter cắt, Esc huỷ) / **Perspective Crop** (kéo 4 góc, cắt và nắn thẳng) |
| I | **Eyedropper** (Alt+bấm: lấy màu nền) / **Ruler** (đo khoảng cách, góc; nút Làm thẳng) |
| J | **Spot Healing** / **Healing Brush** / **Patch** / **Content-Aware Move** / **Red Eye** (xem mục *Sửa ảnh*) |
| B | **Brush** / **Pencil** / **Color Replacement**. `[` `]` đổi cỡ, Shift+`[` `]` đổi độ cứng, Shift+bấm nối đoạn thẳng. **Alt + kéo chuột phải**: kéo ngang đổi cỡ, kéo dọc đổi độ cứng. |
| S | **Clone Stamp**: Alt+bấm lấy điểm mẫu rồi tô |
| Y | **History Brush**: tô lại trạng thái cũ (chọn trạng thái nguồn bằng ô tròn bên trái trong panel History) |
| E | **Eraser** / **Background Eraser** / **Magic Eraser**. Tẩy trên ảnh chính sẽ vẽ đen lên mask nên không phá ảnh. |
| G | **Gradient** (Linear / Radial / Angle / Reflected / Diamond) / **Paint Bucket** |
| (không phím) | **Blur** / **Sharpen** / **Smudge** |
| O | **Dodge** (sáng) / **Burn** (tối) / **Sponge** (bão hoà), theo vùng tối / giữa / sáng |
| P | **Pen**: bấm tạo điểm, kéo tạo đường cong; rồi biến thành vùng chọn, hình, nét hoặc màu tô |
| T | **Text**: bấm lên ảnh để tạo chữ, gõ nội dung ở panel Properties |
| U | **Shape**: chữ nhật, bo góc, elip, đa giác, ngôi sao, mũi tên, tim, bong bóng thoại, đường thẳng... |
| H / Space giữ | Kéo khung nhìn. Z: zoom (Alt: thu nhỏ). **Lăn chuột = cuộn dọc**, Shift+lăn = cuộn ngang, **Ctrl+lăn** = zoom tại con trỏ |
| X / D | Đổi màu chính ↔ nền / về đen-trắng |
| Q / F / Tab | Quick Mask / chế độ màn hình / ẩn hiện mọi panel (Shift+Tab: chỉ panel phải) |

Phím hay dùng nhất:

| Việc | Phím |
|---|---|
| Undo / Redo | Ctrl+Z / Ctrl+Shift+Z |
| Free Transform / trên bản sao / lặp lại / nhân bản rồi lặp lại | Ctrl+T / Ctrl+Alt+T / Ctrl+Shift+T / Ctrl+Alt+Shift+T |
| Lớp mới / nhân bản / nhóm / bỏ nhóm / clipping mask | Ctrl+Shift+N / Ctrl+J / Ctrl+G / Ctrl+Shift+G / Ctrl+Alt+G |
| Gộp xuống / gộp các lớp hiện / Stamp lớp đang chọn / Stamp Visible | Ctrl+E / Ctrl+Shift+E / Ctrl+Alt+E / Ctrl+Alt+Shift+E |
| Sắp xếp lớp / chọn lớp trên, dưới | Ctrl+[ ] / Alt+[ ] |
| Chọn hết / bỏ chọn / chọn lại / đảo / feather | Ctrl+A / Ctrl+D / Ctrl+Shift+D / Ctrl+Shift+I / Shift+F6 |
| Select and Mask / tách nền nhanh | Ctrl+Alt+R / Ctrl+Alt+B |
| Copy / copy gộp / dán / dán đúng chỗ | Ctrl+C / Ctrl+Shift+C / Ctrl+V / Ctrl+Shift+V |
| Fill / tô màu chính / tô màu nền / Content-Aware Fill | Shift+F5 / Alt+Backspace / Ctrl+Backspace / Alt+Shift+F5 |
| Levels / Curves / Hue-Sat / Color Balance / Black & White | Ctrl+L / Ctrl+M / Ctrl+U / Ctrl+B / Ctrl+Alt+Shift+B |
| Camera Raw / Lens Correction / Liquify / lặp bộ lọc / Fade | Ctrl+Shift+A / Ctrl+Shift+R / Ctrl+Shift+X / Ctrl+Alt+F / Ctrl+Shift+F |
| Image Size / Canvas Size | Ctrl+Alt+I / Ctrl+Alt+C |
| Thước / lưới / đường dẫn / bắt dính | Ctrl+R / Ctrl+' / Ctrl+; / Ctrl+Shift+; |
| Vừa màn hình / 100 % / ẩn đường vùng chọn | Ctrl+0 / Ctrl+1 / Ctrl+H |
| So sánh với ảnh gốc (Quick Compare) | `\` |
| Blend mode | Shift + = / −, hoặc Shift+Alt+chữ (M = Multiply, S = Screen, O = Overlay, N = Normal...) |
| Opacity / Fill (của lớp, hoặc của cọ khi đang cầm cọ) | phím số 1…9, 0 (gõ nhanh 2 số: 45 %) / Shift + số |

Phím tắt của Culling / Develop tạm tắt khi ở Edit để không đụng nhau; Ctrl+Alt+1 … 5 vẫn chuyển module.

### Tìm lệnh và đổi phím tắt

- **Ctrl+F**: gõ vài chữ (không cần dấu, ví dụ "xoay", "hue") rồi Enter để chạy lệnh ngay.
- **Trợ giúp → Bảng phím tắt** (**Ctrl+Alt+Shift+K**): xem mọi lệnh và phím. Chọn một lệnh, bấm vào ô "Phím mới", nhấn tổ hợp phím rồi **Gán**. Phím đã dùng cho lệnh khác thì app hỏi trước khi chuyển. "Tất cả về mặc định" để khôi phục.

### Chọn vùng

- **Object Selection (W)**: kéo một khung quanh cầu thủ / quả bóng, phần mềm tự ôm sát vật.
- **Quick Selection**: quét lên vật, vùng chọn lan theo màu và mép. Alt+quét để bớt.
- **Chọn → Chọn chủ thể**: người trong ảnh (AI). **Color Range**: theo màu, bấm vào ảnh để lấy mẫu; có sẵn Reds, Highlights, Màu da... **Focus Area**: phần nét của ảnh.
- **Select and Mask** (Ctrl+Alt+R): tinh chỉnh mép (Radius cho tóc, Smooth, Feather, Contrast, Shift Edge), xem trên nền đỏ / đen / trắng, khử viền màu nền, xuất ra vùng chọn / mask / lớp mới.
- **Quick Mask (Q)**: vùng chưa chọn phủ đỏ; tô bằng cọ (trắng = thêm, đen = bớt), bấm Q lần nữa để về vùng chọn.
- **Grow / Similar**, **Modify** (viền, làm tròn, mở rộng, thu hẹp), **Transform Selection**, lưu / nạp vùng chọn kèm trong thiết kế.
- Đang có vùng chọn thì cọ, bộ lọc, lớp chỉnh màu chỉ tác dụng trong vùng đó.

### Sửa ảnh (xoá vật, vá, chép)

Đứng ở lớp nào cũng dùng được. Nếu đang chọn lớp ảnh chính, nét sửa tự nằm vào một lớp **"Sửa ảnh"** ngay phía trên, ở độ phân giải gốc: ẩn / xoá lớp đó là về như cũ.

| Muốn | Dùng |
|---|---|
| Xoá mụn, đốm bụi, dây điện, chai nước trên sân | **Spot Healing (J)**: quét lên là xong |
| Tự chọn chỗ lấy mẫu | **Healing Brush** (hoà màu theo xung quanh) hoặc **Clone Stamp (S)** (chép y nguyên): Alt+bấm lấy mẫu |
| Vá một vùng | **Patch**: khoanh vùng hỏng rồi kéo sang chỗ đẹp |
| Dời một vật sang chỗ khác | **Content-Aware Move**: khoanh vật rồi kéo; chỗ cũ tự lấp |
| Xoá cả người / vật lớn | chọn vùng rồi **Sửa → Content-Aware Fill** (Alt+Shift+F5), mất khoảng 1–4 giây |
| Khử mắt đỏ | **Red Eye**: kéo khung quanh mắt |
| Làm sáng / tối một chỗ | **Dodge / Burn (O)** |

Content-Aware Fill lấy chất liệu có sẵn trong ảnh để lấp (cỏ, lưới, trời, tường rất tốt). Nó không vẽ ra thứ chưa có trong ảnh như Generative Fill.

**Hiệu năng:** khi phóng to, module Edit chỉ dựng phần ảnh đang thấy trên màn hình (+ một lề) như Photoshop, nên zoom 100 % / cuộn nhanh hơn khoảng 7 lần và ảnh nét đúng 100 %. Lớp vẽ trống (vừa tạo) không tốn thời gian dựng. Khi xem thu nhỏ, ảnh chính dùng bản thu nhỏ sẵn (mipmap). Xuất lại ảnh đã sửa được dời ra sau khi tab Edit hiện xong.

### Panel Layers và Properties

- **Layers**: biểu tượng mắt (ẩn / hiện), kéo thả để sắp xếp hoặc đưa vào nhóm, nhấp đúp tên để đổi tên. Có ô Blend mode (27 chế độ như Photoshop), Opacity, Fill, nút khoá lớp, nút khoá điểm trong suốt. **Ctrl+bấm / Shift+bấm** để chọn nhiều lớp rồi di chuyển, biến đổi, căn, đổi opacity, nhóm, gộp cùng lúc. **Alt+bấm mắt**: chỉ hiện lớp đó. Bấm ảnh mask nhỏ để vẽ lên mask (Ctrl+\ để đổi qua lại). **Ctrl+bấm ô ảnh nhỏ** của lớp (hoặc ô mask) để lấy vùng chọn theo pixel. Hàng nút dưới: fx, mask, nhóm, lớp mới, nhân bản, xoá.
- **Chuột phải vào lớp** (bố cục như menu Layer của Photoshop): Dọn lớp (xoá lớp trống), Lớp / Nhóm mới, Nhân bản, Xoá, **Xuất nhanh lớp ra PNG** (vào thư mục `layers\` cạnh ảnh) / Xuất lớp thành PNG, JPG, Gộp xuống / Gộp lớp đang hiện / **Làm phẳng ảnh**, Khoá / Đổi tên / Ẩn, **Blending Options**, Layer Style, Nhóm từ lớp, Thu gọn / mở rộng mọi nhóm, Tạo Clipping Mask, Layer Mask, **Copy / Paste Layer Style**, Xoá Layer Style, Căn chữ (lớp chữ), Xoá nền nhanh, Tách người, Chỉnh màu nhanh, Transform, Sắp xếp, Rasterize lớp, **Rasterize Layer Style** (đổ hiệu ứng vào pixel), **Màu nhãn** (tô màu ô mắt để dễ tìm lớp).
- **Layer Style** (nút fx hoặc nhấp đúp ô fx):
  - **Blending Options**: Blend Mode, Opacity, Fill Opacity, kênh R / G / B, **Blend If (Xám)** cho "Lớp này" và "Lớp bên dưới". Kéo tam giác để ẩn phần tối / sáng; giữ Alt khi kéo để tách đôi tam giác cho chuyển mềm. Blend If trong file PSD được đọc và xuất lại đúng.
  - Drop Shadow, Outer Glow, Stroke, Inner Shadow, Inner Glow, Satin, Color / Gradient / Pattern Overlay, Bevel & Emboss, xem trước trực tiếp.
- **Properties**: vị trí / cỡ / góc xoay của lớp. Với lớp chữ: nội dung, font, cỡ, màu, đậm / nghiêng, căn lề, giãn chữ, khoảng cách dòng. Với lớp hình: màu tô, viền, bo góc. Với lớp ảnh chính: "Phủ kín canvas", "Vừa canvas", "Về cỡ gốc".
- **History**: bấm một bước để quay lại (tối đa 50 bước, ít hơn khi ảnh rất nặng để đỡ tốn RAM). Nút **máy ảnh** (Snapshot) giữ một mốc; ô tròn bên trái mỗi bước là nguồn cho History Brush.

### Lớp chỉnh màu và lớp tô

- Bấm nút **nửa tròn** ở hàng nút dưới panel Layers, hoặc **Lớp → Lớp chỉnh màu mới**: Brightness/Contrast, Levels, Curves, Exposure, Light, Vibrance, Hue/Saturation, Color Balance, Black & White, Photo Filter, Channel Mixer, Color Lookup (file `.cube`), Invert, Posterize, Threshold, Gradient Map, Selective Color, Clarity and Dehaze.
- Lớp này đổi màu **mọi lớp bên dưới**. Kéo các thanh ở **Properties**; bấm **Chỉ lớp dưới** để chỉ tác dụng lên một lớp. Đang có vùng chọn thì vùng đó thành mask. Tô đen lên mask để chừa chỗ không muốn đổi.
- Chỉnh màu (Ctrl+L, Ctrl+M, Ctrl+U...) khi đang chọn **ảnh chính** cũng tự tạo lớp chỉnh màu, nên không phá ảnh.
- **Lớp tô**: màu đặc, Gradient, Hoạ tiết (có sẵn, hoặc tự tạo bằng **Sửa → Define Pattern**).

### Menu Ảnh / Bộ lọc

- **Adjustments** áp thẳng lên lớp pixel đang chọn, hoặc mask nếu đang vẽ mask. Có vùng chọn thì chỉ áp trong vùng chọn. **Auto Tone / Auto Contrast / Auto Color** làm bằng một phím.
- **Bộ lọc**:
  - **Blur**: Gaussian, Box, Lens, Motion, Radial, Surface, Average; Iris Blur, Tilt-Shift.
  - **Sharpen**: Smart Sharpen, Unsharp Mask... **Noise**: Add Noise, Reduce Noise, Dust & Scratches, Median, Despeckle.
  - **Distort**: Pinch, Spherize, Twirl, Wave, ZigZag, Ripple, Shear, Polar Coordinates.
  - **Pixelate**, **Render** (Clouds, Lens Flare, Lighting Effects), **Stylize** (Oil Paint, Emboss, Find Edges, Wind...), **Other** (High Pass, Maximum, Minimum, Offset).
  - **Filter Gallery** (Cutout, Pencil Sketch, Film Grain...), **Camera Raw Filter** (các thanh như Develop cho riêng một lớp), **Lens Correction**.
  - **Liquify** (Ctrl+Shift+X): đẩy, xoáy, co, phồng, khoá vùng.
  - **Fade** (Ctrl+Shift+F): giảm bớt bộ lọc vừa áp. **Ctrl+Alt+F**: lặp lại bộ lọc gần nhất.
- **Image Size**, Trim (cắt viền trong suốt / viền một màu), Reveal All, xoay canvas góc bất kỳ.
- **Canvas Size**, xoay / lật canvas, crop theo vùng chọn, đưa canvas về đúng cỡ ảnh, màu nền khi xuất (chỗ trong suốt).
- Màu của lớp ảnh chính chỉnh ở **Develop**. Áp bộ lọc lên ảnh chính thì app hỏi rồi tự tạo một bản pixel độ phân giải gốc (hoặc tự làm bằng **Lớp → Rasterize**). Lớp ảnh gốc được ẩn đi nhưng vẫn còn đó.

### Xuất

- **Xuất JPG ngay** (Ctrl+Alt+Shift+W), hoặc xuất như bình thường ở Culling: thiết kế được ghép tự động.
- **Xuất PSD nhiều lớp**: mở lại được bằng Photoshop. Lớp chỉnh màu xuất thành adjustment layer thật (trừ Light, Clarity and Dehaze, Color Lookup: Photoshop không có dạng tương đương). Chữ, hình và hiệu ứng được chuyển thành pixel; nhóm, mask, blend mode, opacity giữ nguyên. Ảnh chính ở độ phân giải gốc.
- **Xuất PNG**: giữ nền trong suốt.

## Auto crop và lọc ảnh

- **Auto crop**: tìm chủ thể (khuôn mặt, người, vùng nổi bật) rồi cắt bớt phần thừa theo tỉ lệ đã chọn.
  - Người được nhận bằng mô hình YOLOX-Nano (`autoedit/models/yolox_nano.onnx`). Nếu thiếu file này, phần mềm tự dùng HOG cũ.
  - Mặt chính được đặt gần đường 1/3 trên.
  - Ảnh luôn giữ tối thiểu 60% diện tích (chỉnh được).

### Panel Lọc hỗ trợ (Assisted Culling) ở cột trái

Mọi lựa chọn lọc đều nằm trong panel **Lọc hỗ trợ** ở cột trái tab Culling (menu **Tools → Lọc hỗ trợ**, Ctrl+Alt+C, mở nhanh panel này). Panel có hai mục con thu gọn được: **▾ Tiêu chí** và **▾ Ảnh trùng**. Mỗi tiêu chí có biểu đồ phân bố nhỏ (bấm / kéo trên biểu đồ để đặt ngưỡng), ô số và số ảnh sẽ bị loại. Thay đổi được lưu ngay, không cần nút Lưu. Mục con **▸ Màu** chứa phần chỉnh màu (xem mục Preset màu bên dưới). Thanh dưới đáy panel luôn hiện: số ảnh sẽ bị loại, phạm vi (Tất cả ảnh / Ảnh đang chọn), nút **🧹 Chạy lọc**, **Bỏ dấu** (bỏ đánh dấu loại tự động). **Chỉ những ô đã tích mới được xét.** Mặc định tích sẵn: Chủ thể mờ (ngưỡng 30) và Cháy sáng quá (kèm ảnh quá tối). **Ảnh trùng** mặc định không tích.

1. **Lọc hỗ trợ (kiểu Assisted Culling)** — các tiêu chí bật/tắt riêng:
   - **Không có mặt người**: loại ảnh không nhận ra khuôn mặt nào (người quay lưng, cảnh, đồ vật...). Mặt được nhận bằng bộ dò mặt, cộng thêm vùng da ở đầu mỗi người (YOLOX-Nano) để bắt cả mặt nhỏ hoặc hơi mờ.
   - **Mặt mờ**: đo độ nét trên khuôn mặt lớn nhất. Mặt nhỏ (< 40 px ở ảnh phân tích) được đo lại trên bản giải mã 3000 px. Mặt quá nhỏ thì không chấm (ghi "mặt nhỏ"). Ảnh không có mặt không bị xét tiêu chí này.
   - **Chủ thể mờ**: đo độ nét trên nửa trên người chính (không có người thì vùng chủ thể nổi bật). Bắt ảnh rung tay, lệch nét, chủ thể chuyển động nhoè.
   - Mỗi thang đo **0–100**: 0 = nhoè rất nặng, khoảng 30 = mờ thấy rõ, từ 60 trở lên = nét. Thanh trượt đi từ **Nới lỏng** (trái) tới **Khắt khe** (phải): ảnh có điểm dưới ngưỡng bị loại.
   - Cạnh mỗi thanh có **biểu đồ phân bố độ nét** của cả thư mục (cột đỏ = sẽ bị loại; bấm lên biểu đồ để đặt ngưỡng) và số **"loại N/M"**. Các con số cập nhật ngay khi kéo, từ dữ liệu đã phân tích, không cần chạy lại. Chưa có gì bị đánh dấu cho tới khi bấm **Chạy lọc**.
   - **Loại theo ngưỡng mắt (AI, thử nghiệm)**: loại hẳn ảnh có mặt chính mở mắt dưới ngưỡng, kể cả khi ảnh nét. AI đo **độ mở mắt** (0 = nhắm hẳn, 20–30 = lim dim / nhìn xuống, 50+ = mở). Mặt đang **cúi đầu** (nhìn bóng) hoặc **quay ngang** không bị xét, vì mí che mắt dù mắt vẫn mở. Mức mở mắt khác nhau theo từng người, nên tiêu chí này **mặc định tắt**: muốn dùng thì xem biểu đồ rồi đặt ngưỡng.
   - **Xét mắt nhắm (AI)** — công tắc chính cho mọi xét mắt, có ở ngay dưới các tiêu chí, ở menu **Tools**. **Tắt** cho cảnh cảm xúc (cầu thủ nhắm mắt ăn mừng, cầu nguyện...): khi đó chỉ cần ảnh nét. Áp dụng ở lần bấm Chạy lọc tiếp theo.
   - **Bỏ qua mặt đang biểu cảm** (mặc định bật): AI nhận ra miệng há to (hét, ăn mừng, cười to): mắt khép lúc đó coi là cảm xúc, không phải chớp mắt. Cười mỉm / cười khép miệng vẫn được xét bình thường.
   - **Cháy sáng quá**: loại ảnh cháy sáng quá X% diện tích (và ảnh quá tối).

   **AI khuôn mặt** (chạy trên máy, không cần mạng, khoảng 0,1–0,3 giây/ảnh):
   - Dò mặt bằng mô hình **YuNet** thay cho bộ dò cũ: bắt được mặt nghiêng, mặt nhỏ, ít nhận nhầm. Tiêu chí "Không có mặt người", "Mặt mờ" và auto crop đều chính xác hơn.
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

Chế độ **Full Auto** luôn dùng các lựa chọn này cho ảnh mới vào. Khi bật ảnh lặp, nhóm được chốt sau khi không có ảnh mới cùng nhóm trong khoảng "cách nhau tối đa" + 1 giây.

Ảnh bị loại vẫn nằm trong lưới, có nhãn **LOẠI** và lý do (rê chuột vào ô ảnh để xem). Muốn dùng lại thì bấm X để bỏ loại, rồi Ctrl+Shift+E để xuất. Dọn hẳn ảnh loại: Ctrl+Backspace.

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
| **Chung** | Mở lại thư mục lần trước hay không, màn hình chào, hỏi khi thoát; tự mở Ingest khi cắm thẻ; chụp RAW + JPG thì hiện file nào; **âm báo** khi nhập, tether, xuất, chỉnh AI xong (tiếng bíp, âm Windows hoặc file .wav); hiện lại mọi lời nhắc |
| **Preset** | Preset tự áp cho ảnh mới, và **preset riêng cho từng máy ảnh**; mở thư mục chứa preset |
| **Tự động** | Mức của Auto màu (theo độ sáng, khử ám màu, căn mặt, khớp dải màu, màu da), Auto crop (tỉ lệ, giữ ít nhất bao nhiêu diện tích), logo (file, vị trí, cỡ) |
| **Mở app ngoài** | Ứng dụng mở bằng Ctrl+Alt+E, định dạng gửi đi (JPEG, TIFF, PNG 8 / 16 bit, file gốc), không gian màu, ppi, tên file, xếp chung stack |
| **File** | Thư mục xuất mặc định; quy tắc tên file (thay ký tự cấm, thay khoảng trắng, **bỏ dấu tiếng Việt**) dùng chung cho xuất, đổi tên và Ingest |
| **Giao diện** | Cỡ chữ và nút (80–150 %); màu nền quanh ảnh, nền toàn màn hình; màu và mức che của Lights Out; dấu, sao, thông tin trên dải phim; cách phóng to khi nhấp; thẻ mô tả khi rê chuột |
| **Hiệu năng** | GPU tự động / bật / tắt, tên card đang thấy, GPU cho Smart Denoise, GPU cho dò mặt (kèm kết quả đo), **Thông tin hệ thống** (chép được, dùng khi báo lỗi); **giới hạn RAM cho app**, số tiến trình chạy cùng lúc; **thư mục cache và dung lượng tối đa**, nút xoá cache; số ảnh nhỏ giữ trong bộ nhớ; số R G B dưới con trỏ; xem thử khi rê chuột |
| **Màn hình** | Mở app và cửa sổ xem ảnh lớn ở màn hình nào, có toàn màn hình không |
| **Mạng** | Proxy (theo Windows, không dùng, tự nhập); FTP chờ bao lâu, thử lại mấy lần; mở cài đặt máy chủ gửi và nhận |

- Định dạng, chất lượng JPG và cỡ ảnh xuất đặt ở tab **Export**.
- **Giới hạn RAM**: nên để *Tự động*. Máy yếu hoặc phải mở thêm app khác thì chọn một mức, ví dụ máy 8 GB chọn 4 GB. Mức này tính cả giao diện lẫn các tiến trình chạy nền. Mức càng thấp thì xuất càng ít ảnh cùng lúc, chậm hơn nhưng không treo máy. App giữ mức này bằng cách tự tính trước, nên lúc cao điểm có thể vượt chút ít.
- Auto màu không cần ảnh mẫu: số đo mặc định nằm sẵn trong app. Muốn theo ảnh của bạn thì tạo **Preset màu**.
- Mọi cài đặt lưu trong `config.json` cạnh app. Trạng thái lọc (Tag, sao, crop, đã xuất, đã upload) lưu ở `<thư mục ảnh>/.autoedit/catalog.json`, tắt app rồi mở lại vẫn còn nguyên.

## Chạy không cần giao diện (dòng lệnh)

```
python -m autoedit.app -i "D:\Anh_goc" -o "D:\Anh_xuat" --auto-crop --cull --watch
```
Thêm `--preset "Tên preset"` để dùng preset màu, hoặc `-r <ảnh>` để lấy một ảnh làm mẫu. Nếu đã hiệu chỉnh máy trong giao diện, bản dòng lệnh cũng tự bù màu theo máy (đọc từ `presets/cameras.json`).
Lọc thêm khi dùng dòng lệnh: `--loc-lap` (gộp ảnh lặp, giữ ảnh tốt nhất), `--loai-khong-mat` (loại ảnh không có mặt), `--mat-net 40` (loại ảnh mặt nét dưới 40), `--chu-the-net 30` (ngưỡng chủ thể mờ; `0` = tắt). Ở chế độ `--watch`, ảnh lặp chỉ được gộp trong cùng một đợt ảnh mới vào.
`--watch` để chạy liên tục, `--auto-crop` để tự crop, `--cull` để bỏ qua ảnh mờ hoặc cháy sáng. File `Chay_Lien_Tuc.bat` dùng lệnh này.

## Cấu trúc mã nguồn (cho người bảo trì)

Chi tiết kiến trúc, luồng dữ liệu, cách chạy thử và quy ước đặt tên: xem **KIEN_TRUC.md**. Tóm tắt:

| Thư mục | Nội dung |
|---|---|
| `autoedit/engine/` | xử lý ảnh thuần, không Qt: đọc / ghi JPG, Develop, chỉnh cục bộ, khử nhiễu, màu theo máy, auto crop |
| `autoedit/ai/` | mô hình AI (OpenCV DNN): tìm người, tách người U²-Net, khuôn mặt + mắt |
| `autoedit/library/` | catalog ảnh, lọc ảnh (culling), phân tích / xuất ảnh, FTP |
| `autoedit/design/` | đọc / ghi PSD, mô hình nhiều lớp + dựng ảnh của module Edit |
| `autoedit/ui/` | giao diện: `mainwindow.py` (cửa sổ chính), `common/`, `culling/`, `develop/`, `edit/` |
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
| **Nội dung ảnh** | Chọn áp phần nào vào ảnh xuất: chỉnh màu + retouch + khử nhiễu + khử nháy đèn · crop · khung và lớp thiết kế của tab Edit. Bỏ hết để xuất ảnh như gốc |
| **Retouch** | Retouch da mặt cả loạt khi xuất, xem mục *Retouch khi xuất* |
| **Watermarking** | Logo CES (theo Cài đặt) · watermark có sẵn · watermark của bạn · **Sửa...** mở Watermark Editor. Bỏ tích = không gắn gì |
| **Metadata** | Tất cả EXIF / chỉ bản quyền / không. Bỏ tên người, vị trí GPS, caption và từ khoá. Điền **Tác giả**, **Bản quyền** cho cả loạt |
| **Post-Processing** | Sau khi xuất: không làm gì / mở thư mục / mở bằng ứng dụng khác. Thêm: upload **FTP**, kêu bíp khi xong |

**Cột phải: xem trước**
- Hiện ảnh sẽ xuất cùng tên file, kích thước, cỡ in, dung lượng ước tính cho cả loạt và chỗ trống còn lại trên ổ. Không đủ chỗ thì app báo trước.
- **Dựng thử** dựng đúng file sẽ xuất (không ghi ra ổ) để xem ở 100 % và biết dung lượng chính xác. Nhấp vào ảnh để đổi giữa vừa khung và 100 %.
- Dung lượng có dấu **≈** là ước tính từ ảnh nhỏ. Với TIFF 16 bit, số ước tính thường cao hơn thực tế; bấm **Dựng thử** để có số đúng.
- **Xuất** để bắt đầu, **Dừng** để bỏ các ảnh chưa xử lý.

**Nên biết**
- Thiết lập tự lưu, không cần bấm lưu.
- **Ctrl+Shift+E** ở bất cứ tab nào xuất ngay ảnh đang chọn theo thiết lập này.
- Khi **tự bấm xuất** mà file đã có và mục Existing Files là "Hỏi tôi", app hỏi: Đặt tên mới / Ghi đè / Bỏ qua các file đó / Huỷ.
- **Xuất tự động** (tự xuất lại ảnh đã xuất sau khi chỉnh) không hỏi: ảnh đã xuất được ghi đè lên đúng file cũ của nó.
- Đăng thư viện web thì đặt cạnh dài **2048–3000 px**: file nhẹ và xuất nhanh hơn nhiều so với để nguyên 24 MP.
- Đăng web hoặc gửi điện thoại thì để **sRGB**. Adobe RGB xem trên web hay điện thoại thường bị nhạt màu.

### Watermark Editor (sửa logo / chữ bản quyền)

Mở từ tab Export → Watermarking → **Sửa...**. Bố cục giống Watermark Editor của Lightroom Classic.

- **Trên:** ô preset watermark, nút **◀ ▶** để xem trước trên các ảnh đang xuất, và **Watermark Style: Text / Graphic**.
- **Giữa:** ảnh xem trước có watermark (khung nét đứt quanh watermark). Ô dưới ảnh để gõ chữ, được nhiều dòng, có dấu tiếng Việt.
- **Image Options** (kiểu Graphic): **Choose...** chọn ảnh PNG (nên nền trong suốt) hoặc JPG; nút **Logo CES** dùng logo trong ⚙ Cài đặt.
- **Text Options** (kiểu Text):
  - **Font** và **Style** lấy từ các font cài trên máy.
  - Align Left / Center / Right, **Color**.
  - **Shadow** (bóng đổ): Opacity, Offset, Radius, Angle.
- **Watermark Effects:**
  - **Opacity** (độ mờ).
  - **Size:** Proportional (theo % bề rộng ảnh) / Fit (vừa khít ảnh) / Fill (phủ kín ảnh).
  - **Inset** ngang / dọc (khoảng cách tới mép).
  - **Anchor** 9 điểm (vị trí: góc, cạnh, giữa).
  - **Rotate** ↶ ↷ (xoay 90°).
- **Save** đặt tên và lưu watermark. Nó hiện ngay trong danh sách Watermark của tab Export và được nhớ cho lần sau.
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
2. Tích công cụ muốn dùng: **Heal**, **Dodge & Burn**, **Portrait Volumes**. Chưa chỉnh gì thì dùng mức Tự nhiên.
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

- **Có**: Culling, Develop, Export, FTP, ảnh RAW, Smart Denoise, Smart Deflicker, preset. **Không có**: Edit, Retouch, Trợ lý AI.
- Ảnh đã làm ở bản đầy đủ mở ra vẫn giữ sao, cờ và chỉnh màu. Ảnh có thiết kế từ tab Edit vẫn xuất đúng.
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

- **Cuộn mượt** ở mọi nơi: lưới Culling, filmstrip, các panel Develop / Edit, tab Export.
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
- **Tab Edit**:
  - Thời gian giao diện phản hồi, đo trên máy thử với 21 lớp (trước → sau): rê chuột trên ảnh 12,5 → 0,5 ms, đổi công cụ 16 → 8 ms, chọn lớp khác 15 → 10 ms. Lần khựng khoảng 0,3 giây khi ảnh gốc vừa nạp xong đã được chuyển sang luồng nền.
  - Phần ghép lớp chạy bằng Rust. Thời gian dựng mỗi khung hình trên một máy ảo chậm (trước → sau): kéo lớp 415 → 29 ms, tô cọ 932 → 14 ms, dựng cả thiết kế 431 → 75 ms, kéo thanh của lớp chỉnh màu 425 → 73 ms; khi phóng 100 %: kéo lớp 1755 → 273 ms. Máy thường nhanh hơn máy ảo này nhiều lần.
  - Phần nằm dưới lớp đang chọn chỉ dựng một lần rồi dùng lại. Đo trên máy thử với 3 lớp chỉnh màu, thời gian dựng mỗi khung hình: kéo lớp từ khoảng 100 ms còn 4 ms, vẽ cọ từ khoảng 100 ms còn 12 ms, kéo thanh trượt của lớp chỉnh màu trên cùng từ khoảng 115 ms còn 45 ms.
  - Thiết kế tự lưu ở luồng nền, không ghi file giữa lúc bạn đang vẽ nên không còn khựng khoảng 0,25 giây như trước.
  - Làm mờ bán kính lớn nhanh hơn nhiều: bước tính Gaussian Blur 90 px trên ảnh xem trước giảm từ 0,8 giây còn khoảng 0,01 giây (đo trên máy thử).

## Giới hạn cần biết

- Nhận ảnh **JPG** và **RAW**. RAW mới thử bằng file DNG tự tạo, chưa thử với file từ máy ảnh thật; gặp file không mở được thì gửi lại tên máy và đuôi file.
- Mặt bị che nhiều, quá nhỏ (dưới ~10 px ở ảnh phân tích) hoặc quay hẳn ra sau có thể không nhận ra. Khi đó auto crop dựa vào vùng nổi bật và crop nhẹ tay hơn.
- Thang nét đo trên chi tiết cạnh: ảnh ISO rất cao (nhiễu hạt nhiều) có thể được chấm nét hơn thực tế; ảnh chủ thể mềm có chủ ý (soft focus, khói, sương) có thể bị chấm mờ. Nên xem cột đỏ trên biểu đồ trước khi chạy lọc.
- **Mắt nhắm**: AI so rất tốt giữa các tấm trong cùng nhóm ảnh lặp. Còn chấm từng ảnh riêng lẻ thì chưa chắc (mắt người châu Á khi cười / nhìn xuống có độ mở thấp tự nhiên), nên tiêu chí loại theo ngưỡng mặc định tắt. Mặt cúi đầu hoặc quay ngang không được chấm mắt.
- Vùng đã cháy trắng thì không khôi phục được chi tiết.
- Tab Develop không có profile ống kính tự động: méo hình và tối góc còn lại cần chỉnh tay ở Lens Corrections → Manual.
- **Upright**, **Chủ thể** và **Bầu trời** dùng thuật toán tự động. Ảnh ít đường thẳng rõ, hoặc trời và tường cùng màu, có thể cho kết quả chưa đúng: khi đó dùng Guided, hoặc Thêm/Trừ bằng Brush.
- Chưa có Virtual Copy (bản sao ảo). Muốn giữ nhiều phiên bản, dùng Snapshots.
- Module Edit đọc PSD rất sát Photoshop: lớp pixel, chữ, smart object, hình, màu đặc, nhóm, mask, clipping, blend mode, và các hiệu ứng thường gặp. Các phần sau còn hạn chế:
  - **Adjustment layer** trong PSD đã có tác dụng và sửa được, trừ **Color Lookup** dùng profile `.look` riêng của Adobe (nhập file `.cube` thì được).
  - **Bevel & Emboss, Satin, Outer / Inner Glow** vẽ gần đúng, không trùng từng pixel với Photoshop.
  - **Smart object** được nhập thành lớp ảnh thường, không sửa được file gốc bên trong.
  - Ảnh **32-bit** được quy đổi gần đúng.
  - Cần giống y hệt Photoshop thì chọn "Gộp cả file thành 1 lớp".
- Chữ từ PSD hiển thị đúng pixel của Photoshop. Khi sửa nội dung, chữ được dựng lại bằng font có trên máy: nếu máy biên tập không có font của ban thiết kế, phần mềm dùng font gần giống, nên cài cùng bộ font. Sửa chữ PSD cũng làm mất hiệu ứng "warp" (chữ uốn cong) nếu có.
- Module Edit **không có** các phần sau của Photoshop: AI tạo sinh (Generative Fill, Neural Filters, Sky Replacement), cloud / Bridge / Actions, 3D, video / Timeline, làm việc trên không gian CMYK, smart filter, puppet warp, content-aware scale, layer comps, xoay khung nhìn.
- Lớp cọ / sửa ảnh có độ phân giải tối đa 6144 px cạnh dài, lớp vẽ khác 4096 px. Ảnh lớn hơn thì nét sửa mềm hơn ảnh gốc một chút.
- Content-Aware Fill / Spot Healing trên vùng rất lớn hoặc chỗ có vật thể phức tạp (chữ, mặt người) có thể ra kết quả lạ: thử lại từng phần nhỏ, hoặc dùng Clone Stamp.
- "Tách người" dùng mô hình U²-Net (chạy trên máy, không cần mạng) kết hợp nhận diện từng người. Người và quần áo tách tốt. Tóc bay rối, chỗ hai người chồng lên nhau, hoặc vật cầm tay (bóng, cờ) có thể cần sửa bằng cọ trong module hoặc Brush trên mask. Mỗi ảnh tốn thêm khoảng 2–5 giây khi phân tích / khi xuất với "Tự tách lại".
- Chỉ tách được **người**. Đồ vật hoặc con vật thì chọn bằng công cụ chọn rồi Ctrl+J.
- Không có "Prompt to edit" kiểu AI tạo sinh (vẽ thêm / xoá vật thể) vì cần mô hình rất nặng. Trợ lý AI (Claude) chỉ chỉnh các thanh màu / sáng của Develop.
- **Smart Denoise** cho ảnh ISO cao dùng mô hình AI nhỏ, chạy trên máy, không cần mạng. Tăng tốc bằng card đồ hoạ (DirectML) chưa thử được trên card thật trong lúc phát triển: app tự so với CPU, sai khác hoặc chậm hơn thì dùng CPU.
- **GPU (OpenCL)**: chưa thử được trên card đồ hoạ thật trong lúc phát triển. App tự đo và tự bật nếu GPU nhanh hơn. Nếu driver làm app tắt đột ngột lúc đo, lần sau app giữ CPU và không đo lại. Gặp lỗi hiển thị thì tắt trong ⚙ Cài đặt.
- **Dò mặt bằng GPU** cũng chưa thử được trên card thật. Nó chạy ở tiến trình riêng nên driver lỗi không làm tắt app: app ghi vào nhật ký, chuyển về CPU và làm tiếp.
- **Ảnh trùng theo giờ chụp** cần EXIF có phần lẻ giây (SubSecTime) để phân biệt ảnh trong cùng 1 giây. Ảnh đã qua Google Photos / Zalo / Facebook thường mất phần này, khi đó ảnh cùng giây vẫn được so nội dung.
- **Photo Merge**: panorama cần các ảnh chồng nhau khoảng 20–40 %. Ảnh quá ít chi tiết (trời trơn, tường trắng) có thể không ghép được; app báo lý do.
- **Trợ lý AI** cần mạng và tài khoản Claude Console (trả phí theo lượng dùng).
- Blend If mới hỗ trợ kênh Xám (chưa có Blend If riêng cho từng kênh R, G, B).
