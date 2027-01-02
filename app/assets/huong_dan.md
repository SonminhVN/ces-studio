# Quy trình làm việc
1. Mở thư mục ảnh (`Ctrl+O`) hoặc chép ảnh từ thẻ nhớ (`Ctrl+G`).
2. Ở Culling, mục **Lọc tự động**: tick tiêu chí rồi bấm **Lọc**. Ảnh không đạt chỉ bị đánh dấu loại, không bị xoá.
3. Xem lại: `Space` xem lớn, `T` Tag, `X` loại, `1` tới `5` chấm sao.
4. Chọn ảnh (`Ctrl+A` là chọn hết) rồi bấm **FULL AUTO**.
5. Sang Develop (`D`) sửa thêm từng ảnh, Retouch nếu cần làm da mặt.
6. Mở tab Export, chọn cỡ và nơi lưu, bấm Xuất. App không bao giờ tự xuất.

Ảnh gốc không bao giờ bị sửa. Cờ, sao, thông số chỉnh tự lưu theo từng thư mục.

# Có gì mới
- **2.1**: cờ, sao, chỉnh màu làm ở bản 1.x tự sang khi mở thư mục.
- **2.0**: viết lại toàn bộ bằng Rust: mở nhanh, nhẹ máy, xem và chỉnh mượt hơn; giao diện mới.
- Culling: nhận dạng cầu thủ, lọc theo khoảnh khắc, xét mắt nhắm, gom ảnh trùng.
- Develop: Masking bằng AI, Nắn dáng, Smart Denoise, Smart Deflicker, dựng lại vùng cháy sáng, Photo Merge, Khớp màu và Đồng bộ màu, Vectorscope.
- Nhập preset Lightroom kèm bảng màu, Get more, chụp nối máy (Tethered), trợ lý, Learn.

# Đưa ảnh vào
## Mở thư mục
Bấm **Mở thư mục** trong menu ☰ hoặc `Ctrl+O`, hoặc kéo thư mục thả vào cửa sổ. App đọc cả thư mục con, trừ thư mục ảnh đã xuất. Máy chụp RAW + JPG thì mỗi tấm hiện một lần, bằng file JPG.

## Thư mục đã làm ở bản 1.x
Mở lần đầu, app tự lấy cờ, sao, nhãn màu, crop, chỉnh màu, Masking, Retouch, Snapshots, bộ sưu tập, stack của bản 1.x và báo số ảnh đã lấy. Ảnh đã làm gì đó ở bản này thì giữ nguyên. Làm thêm ở bản 1.x sau đó: menu ☰ → **Lấy lại cờ, sao, chỉnh màu từ bản 1.x**; phần đó đè lên phần đang có, bản chỉnh trước còn trong History.
- Không sang: từng bước trong History, kết quả AI lọc (bấm **Lọc** lại), Preset màu.
- Sổ của bản 1.x chỉ được đọc, nên bản đó vẫn mở thư mục như cũ.

## Ingest: chép ảnh từ thẻ nhớ
`Ctrl+G`. Chọn thẻ nhớ, thư mục hoặc máy chủ FTP làm nguồn, chọn nơi chép tới. Chia thư mục theo ngày, đổi tên theo mẫu, chép thêm một bản dự phòng, bỏ qua ảnh đã chép lần trước. Ảnh mới có thể tự nhận preset hoặc FULL AUTO.
- Cắm thẻ là cửa sổ tự mở.
- App chép xong mới kiểm lại dung lượng, không xoá gì trên thẻ.

## Live Ingest: ảnh mới tự vào app
`Ctrl+Alt+G` bật tắt nhanh; mở menu ☰ → **Live Ingest** để đặt. App theo dõi một thư mục: ảnh vừa nằm vào đó là hiện lên lưới, tự áp preset hoặc FULL AUTO nếu bạn chọn. Có thể chép ảnh mới từ thư mục đó sang thư mục đang mở.

## Máy ảnh gửi ảnh qua Wi-Fi
Menu ☰ → **Máy ảnh gửi ảnh qua Wi-Fi (FTP)**. App hiện địa chỉ, cổng, tên đăng nhập, mật khẩu; nhập các số đó vào mục FTP của máy ảnh. Máy ảnh và máy tính phải cùng một mạng. Windows hỏi tường lửa thì bấm cho phép ở mạng riêng.

## Nhận ảnh từ máy chủ FTP
Menu ☰ → **Nhận ảnh từ máy chủ FTP**. Điền máy chủ, bấm Kết nối, chọn thư mục. Ảnh mới trên đó tự tải về suốt buổi chụp. App không xoá gì trên máy chủ. Mật khẩu được lưu trong máy ở dạng chữ thường, nên đừng dùng mật khẩu quan trọng.

## Tethered Capture: chụp nối máy
`Ctrl+T`. Phần mềm của hãng máy ảnh lưu ảnh vào một thư mục, hoặc máy ảnh gửi qua FTP; app hiện ngay tấm vừa chụp trong Develop và chỉnh như tấm chụp trước hoặc theo preset. App không bấm máy và không có live view.

# Culling: lọc và chọn ảnh
## Lọc tự động
Mục **Lọc tự động** ở cột trái. Tick tiêu chí rồi bấm **Lọc**. Mỗi ảnh AI chỉ phải xem một lần: đổi tiêu chí thì kết quả đổi ngay. Tiêu chí được nhớ riêng cho từng thư mục, mở lại là y như lúc đóng. Lỡ bỏ Tag, lỡ lấy lại ảnh bị loại, hoặc muốn làm lại từ đầu theo tiêu chí mới thì bấm **Lọc lại**, có kết quả ngay. Ảnh bạn đã Tag, đã loại bằng tay được giữ nguyên, trừ khi tick **Lọc lại cả ảnh tôi đã Tag, đã loại**; bấm **Trả lại đánh dấu cũ** nếu đổi ý.
- **Cắt đầu, cắt chân**: loại ảnh mà người chính bị mép khung cắt. Chụp chân dung, nửa người thì bỏ tick.
- **Chủ thể mờ**: đo độ nét trên người chính, không tính nền. Ngưỡng 30 là vừa.
- **Mặt mờ**, **Không có mặt người**, **Cháy sáng, quá tối**.
- **Nhắm mắt**: loại hẳn ảnh mà người chính nhắm mắt. Người cúi đầu, quay ngang thì không xét.
- **Trùng, giữ tấm đẹp**: ảnh chụp liền nhau và giống nhau thì giữ tấm nét, đủ người, mở mắt.

Con số bên phải mỗi tiêu chí là số ảnh bị loại vì nó, bấm vào để xem. Ảnh bị loại oan thì chọn rồi bấm `T`, app giữ nguyên ý bạn.

## Nhận dạng cầu thủ
Tick **Nhận dạng cầu thủ** rồi bấm **Lọc**. AI nhìn mặt, tóc, áo, quần để gom ảnh của mỗi người thành một stack, tấm đẹp nhất đứng đầu. **Chỉ lấy** bao nhiêu ảnh, **Mỗi người** tối đa mấy tấm: app chọn chia đều cho mọi người. **Mức tách**: Gộp mạnh thì ít stack hơn, Tách kỹ thì ít lẫn người hơn. Chạy trên máy, không gắn tên ai.

## Khoảnh khắc
AI nhận từng ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, bên lề hay khán giả. Bỏ tick loại không cần, đặt **Chỉ lấy** để app chọn một bộ đủ cảnh. Bấm số ảnh bên phải để chỉ xem loại đó.

## Lọc bằng tay, phím tắt
`T` Tag, `X` loại, `1` tới `5` chấm sao, `0` xoá sao, `6` `7` `8` `9` nhãn màu, `` ` `` xoá nhãn. `Space` xem lớn, `Z` xem 100 %, `E` xem ảnh gốc hay bản đã chỉnh. Hàng nút trên lưới lọc theo cờ, sao, màu; `Ctrl+L` tạm tắt bộ lọc.

## Stack và ảnh trùng
`Ctrl+K` gộp ảnh đang chọn thành stack, `Ctrl+Shift+K` tách, `S` mở hoặc gộp. Menu ☰ → **Gom ảnh trùng thành stack** gom cả thư mục.

## Bộ sưu tập
`B` đưa ảnh vào Quick Collection, `Ctrl+B` chỉ hiện các ảnh đó, `Ctrl+Alt+B` lưu thành bộ sưu tập có tên.

## Caption và thông tin ảnh
Phím `I`: caption, tiêu đề, từ khoá, người chụp, bản quyền, địa điểm; lưu thành mẫu để dùng lại. Thông tin ghi vào file .xmp cạnh ảnh và vào ảnh xuất ra.

## Đổi tên, chép, chuyển, xoá
`Ctrl+M` đổi tên theo mẫu, `Ctrl+Y` chép hoặc chuyển ảnh sang thư mục khác, `Ctrl+Delete` xoá ảnh đang chọn, `Delete` xoá các ảnh bị loại. RAW, JPG, .xmp cùng tên đi theo nhau. App hỏi trước khi xoá và bỏ vào Thùng rác. Đổi tên, chuyển ảnh hoàn tác được trong menu ☰.

## Trình chiếu, in, cửa sổ thứ hai
`Ctrl+Alt+L` trình chiếu toàn màn hình. `Ctrl+P` in 1 tới 30 ảnh mỗi trang hoặc lưu PDF. `Ctrl+F11` mở cửa sổ xem ảnh riêng để kéo sang màn hình thứ hai: nó luôn hiện ảnh bạn đang chọn.

# Chỉnh tự động
## FULL AUTO
Một nút làm lần lượt: khử nháy đèn nếu có, AI Auto Tone, Auto của Color Mixer, trắng da mức 30 kiểu Tự nhiên. Mỗi ảnh được đo riêng. Chỉ đặt thông số lên các thanh kéo, không xuất.

## AI Auto Tone
`Ctrl+U`. AI nhận cảnh, đo sáng theo da người rồi tự đặt Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Vibrance. App chỉnh các thanh khác trước, còn thiếu sáng mới nâng Exposure, và giữ cho mặt, áo của người chính không bị cháy. Gặp ảnh chân dung (chụp mẫu, ảnh cưới, tối đa ba người) app tự đổi sang kiểu nhẹ hơn: da sáng, vùng tối mở ra, màu dịu. Bạn kéo lại thanh nào thì **khi bấm xuất ảnh** app mới học theo; ảnh chưa xuất thì không tính. Xem và xoá ở **Thói quen AI đã học**.

## Trắng da
Develop: nút **Auto trắng da** trong mục Color Mixer. Culling: khối **Da người** ở Quick Develop. Thanh Mức là độ mạnh; Sáng, Hồng, Đậm chỉnh thêm. Ba kiểu: Tự nhiên, Beauty, Trắng sáng. Chỉ đổi da người, không đổi áo và nền.

## Smart Denoise
AI khử nhiễu rồi bù nét, chạy nền từng ảnh. **Mức khử** hoà ảnh gốc với bản đã khử, **Phục hồi nét** chỉnh độ gọn của cạnh, **Vân mịn** trả lại hạt mịn cho da, vải khỏi bệt. Ảnh sạch thì app để nguyên.

## Smart Deflicker
Đèn LED làm ảnh trong cùng một loạt lúc sáng lúc tối, hoặc có sọc. App so với các ảnh chụp liền nhau rồi bù lại. **Khử nháy** là độ mạnh, **Đều sáng** cân sáng giữa các vùng trong ảnh.

# Develop: chỉnh màu
## Cột phải
Từ trên xuống: Histogram, Vectorscope, dải công cụ, FULL AUTO, Basic, Tone Curve, Color Mixer (có Auto trắng da và Khớp màu), Color Grading, Detail, Lens Corrections, Transform, Effects, Calibration. Bấm tên mục để gập mở, `Ctrl+1` tới `Ctrl+9` mở nhanh, chuột phải vào tên mục để chọn Solo Mode. Nhấp đúp tên thanh để về 0. Giữ `Shift` khi kéo để đi chậm. Kéo ngang trên Histogram để chỉnh Blacks, Shadows, Exposure, Highlights, Whites. Dưới cùng: **Auto Sync**, **Sync**, **Reset**. Kéo mép giữa cột và ảnh để đổi bề rộng.

## Dải ảnh phía dưới
Mọi ảnh đang chọn đều sáng lên, ảnh đang xem sáng nhất. `Ctrl` + bấm chọn thêm từng ảnh, `Shift` + bấm chọn cả dải, `Shift` + mũi tên chọn tiếp ảnh kề bên, `Ctrl+A` chọn hết. Kéo mép trên của dải để phóng to, nhấp đúp mép để về cỡ ban đầu.

Đang chọn nhiều ảnh thì cờ, sao, FULL AUTO, AI Auto Tone, preset, dán, Reset áp cho tất cả ảnh đó. Thanh kéo chỉ áp cho ảnh đang xem, trừ khi bật **Auto Sync**.

## Auto màu
Trong mục Basic. Bật lên thì app tự khớp cân bằng trắng, sáng tối và từng dải màu của ảnh về một đích đo sẵn, không đổi thanh nào. Hai đích: Mặc định, Sân cỏ đêm.

## Vectorscope
Nằm dưới Histogram, bấm × để ẩn, chuột phải vào Histogram để hiện lại. Mỗi điểm là một màu có trong ảnh: hướng là sắc màu, càng xa tâm càng đậm. Vệt da nằm dọc đường nét đứt thì da đúng màu; lệch về phía nào là ám màu đó.

## Preset
Cây Presets ở cột trái: rê chuột để xem thử, bấm để áp cho các ảnh đang chọn. Nút **+** (`Ctrl+Shift+N`) lưu thiết lập đang có, chọn được từng mục. Nút bút chì để đổi tên, đổi nhóm.

## Preset Lightroom
Nút **Nhập** cạnh Presets: file .xmp, .lrtemplate, .zip, .dng, hoặc cả thư mục. App đọc các thanh kéo, đường cong, mask gradient, chủ thể, nền, trời và bảng màu của profile. Phần không có tương đương được báo lại. **Áp thiết lập Lightroom có sẵn trong ảnh** đọc phần chỉnh nằm trong ảnh hoặc file .xmp cạnh ảnh. Các thanh do app tự viết nên màu gần giống, không giống từng điểm ảnh.

## Get more
Tải thêm bộ preset miễn phí từ trang của tác giả. Bộ ghi **Chỉ dùng cá nhân** thì phải cam kết trước khi cài. Gỡ bộ nào bấm Gỡ ở đúng chỗ đó.

## Khớp màu theo ảnh mẫu
Trong mục Color Mixer. Bấm **＋** để tạo hồ sơ màu từ các ảnh bạn ưng ý, rồi bấm **Khớp màu**: app tự đặt Temp, Tint và Color Mixer cho từng ảnh đang chọn. **Sáng** thì khớp cả độ sáng. Có sẵn một hồ sơ bóng đá sân cỏ buổi tối.

## Copy, Sync, Đồng bộ màu
`Ctrl+Shift+C`, `Ctrl+Shift+V` chép dán thiết lập, chọn được từng mục. `Ctrl+Alt+V` dán của ảnh vừa chỉnh trước đó. `Ctrl+Alt+S` (Quick Sync) chép từ ảnh chọn trước sang các ảnh chọn sau. `Ctrl+Shift+S` đồng bộ các ảnh đang chọn theo ảnh đang xem. Nhiều máy, nhiều góc chụp thì dùng **Đồng bộ màu** `Ctrl+Alt+M`: app chép màu rồi bù riêng từng ảnh để cùng một chiếc áo ra cùng một màu.

## Crop và xoay
`R` ở Develop, `C` ở Culling. Kéo góc, cạnh tự do; giữ `Shift` để giữ tỉ lệ, hoặc chọn tỉ lệ ở **Aspect** rồi khoá lại. Kéo trong khung để dời, `Ctrl` + kéo để vẽ hẳn khung mới (chưa cắt gì thì kéo thẳng trong ảnh), kéo ngoài khung để xoay, `Enter` là xong. **Phục hồi nét sau crop** dành cho ảnh cắt sâu.

## Masking
`Shift+W`. Chọn Chủ thể, Nền, Da, Răng, Bầu trời để AI tìm vùng, hoặc vẽ bằng Brush `K`, Linear Gradient `M`, Radial Gradient `Shift+M`. Kéo các thanh trong ngăn Masking để chỉnh riêng vùng đó. `O` ẩn hiện lớp phủ đỏ. Trừ, giao thêm vùng bằng các nút trong ngăn.

## Nắn dáng
Trong dải công cụ, cạnh Masking. AI tìm từng người: bóp mặt, thon eo, dài chân, thon tay... chung cho mọi người hoặc riêng từng người; cọ để nắn tay. Nền được giữ thẳng.

## Xoá vết, sửa mắt đỏ
`Q`: nhấp vào vết để xoá, kéo để đổi chỗ lấy mẫu. **Mắt đỏ** có nút riêng cạnh đó.

## Vùng cháy sáng
Kéo **Highlights** xuống trước. Ảnh JPG cháy trắng hẳn thì kéo **Vùng cháy**: AI dựng lại phần đã mất. Vân vải, nét chữ đã mất thì không lấy lại được. Phím `J` tô chỗ cháy.

## Trước và sau
`\` xem ảnh gốc, `Y` hai bản trái phải, `Alt+Y` trên dưới, `Shift+Y` chia đôi. Phóng to hay dời thì hai ảnh đi cùng nhau, luôn cùng một chỗ. Snapshot (`Ctrl+N`) giữ lại một bản chỉnh, History quay lại bước bất kỳ, `Ctrl+Z` lùi một bước, `Ctrl+Shift+Z` làm lại (`Ctrl+Y` ở Develop là chép, chuyển ảnh).

## Photo Merge: HDR, Panorama
Chọn các ảnh rồi `Ctrl+H` (HDR) hoặc `Ctrl+M` ở Develop (Panorama); HDR Panorama ở menu ☰. HDR gộp các tấm khác phơi sáng của cùng một khung hình, có khử bóng ma. Panorama cần các tấm chồng lên nhau khoảng 30 %. Ảnh ghép lưu cạnh ảnh đầu tiên.

## Ảnh RAW
Đọc RAW của mọi hãng lớn. Xem và lọc dùng JPG có sẵn trong file cho nhanh; chỉnh và xuất thì giải mã RAW thật, giữ thêm chi tiết ở vùng sáng.

# Retouch: làm da mặt
AI tìm từng khuôn mặt. **Heal** xoá mụn, **Dodge & Burn** san mảng sáng tối trên da, **Portrait Volumes** tạo khối cho mặt, **Làm trắng răng**. Bốn mức gợi ý sẵn: Tự nhiên, Chân dung, Kỹ, Ảnh thể thao. Áp cho nhiều ảnh: chọn ảnh ở dải ảnh phía dưới hoặc ở Culling trước.

## Cọ tẩy
- **Tẩy vết** (`Q`): tô lên sẹo, mụn, sợi tóc, vết bẩn. App vá bằng phần ảnh lành gần đó, giữ vân da và ánh sáng quanh chỗ tô.
- **Trả về gốc** (`Shift+Q`): tô lên chỗ không muốn retouch, chỗ đó về như lúc chưa retouch.

Giữ `Alt` để đổi tạm sang kiểu kia. `[` `]` hoặc lăn chuột để đổi cỡ cọ, giữ nút giữa của chuột mà kéo để dời ảnh khi đang phóng to. **Bỏ nét cuối**, **Xoá hết**, hoặc `Ctrl+Z`. Nét cọ gắn với chỗ đứng trong ảnh nên Copy, Sync không chép theo, trừ khi tick **Spot Removal, cọ tẩy**.

# Export: xuất ảnh
Tab Export (`Ctrl+Alt+X`), hoặc `Ctrl+Shift+E` xuất ngay theo thiết lập lần trước. App chỉ xuất khi bạn bấm. Bên phải là hình đúng như file sẽ ra: bấm vào để xem 100 %, **Dựng thử** để biết dung lượng chính xác. **Dừng** để thôi giữa chừng.
- **Export Location**: nơi lưu, thư mục con.
- **File Naming**: đặt tên theo mẫu.
- **File Settings**: JPEG, PNG, TIFF, WebP, AVIF; chất lượng, giới hạn dung lượng; hệ màu như ảnh gốc, sRGB, Adobe RGB, Display P3.
- **Image Sizing**: cạnh dài, cạnh ngắn, số điểm ảnh; cỡ hay dùng cho Facebook, Instagram, in.
- **Nội dung ảnh**: có áp chỉnh màu, Smart Denoise, crop hay không.
- **Retouch**: làm da mặt cho mọi ảnh lúc xuất. **Cài đặt** mở tab Retouch để đặt mức riêng cho lần xuất, ảnh thật không bị đổi.
- **Watermarking**: logo CES, hình khác hoặc chữ bản quyền; bấm Sửa để đổi vị trí, cỡ, độ mờ.
- **Post-Processing**: mở thư mục, mở bằng app khác, gửi FTP, kêu bíp.

Tích vài preset để xuất nhiều cỡ một lượt. Trùng tên file có sẵn thì app hỏi.

## Gửi ảnh lên máy chủ FTP
`Ctrl+U` ở Culling: dựng ảnh đang chọn theo tab Export rồi gửi lên. Đổi máy chủ, thư mục ở menu ☰.

## Mở bằng app khác
`Ctrl+E` mở file gốc. `Ctrl+Alt+E` dựng bản đã chỉnh thành file TIFF hoặc JPEG cạnh ảnh gốc rồi mở bản đó.

# Trợ lý
Phím `F2`. Hỏi cách dùng, trợ lý chỉ tận nơi. Hoặc bảo làm luôn: "full auto tất cả ảnh", "tăng sáng 0.3", "lọc 100 tấm đẹp nhất, mỗi người 2 tấm, da trắng, không cháy sáng". Yêu cầu nhiều ý thì trợ lý đưa kế hoạch để bạn xem rồi mới làm. Chạy ngay trên máy, không gửi câu hỏi hay ảnh đi đâu.

# Learn
Menu ☰ → **Learn**: bài học đi qua từng công cụ, chưa mở thư mục nào thì chạy trên ảnh mẫu của app.

# Cài đặt
`Ctrl+,`: Chung, Hiệu năng, Xem ảnh, AI, File. Giới hạn RAM, số ảnh làm cùng lúc, dọn kho ảnh xem trước nằm ở **Hiệu năng**.

## App chạy chậm
- Đang có việc chạy nền (thanh trên cùng) thì chờ xong, hoặc bấm × để dừng.
- Máy ít RAM: đặt Giới hạn RAM thấp xuống, app làm ít ảnh cùng lúc hơn.
- Ổ đĩa gần đầy: dọn kho ảnh xem trước.

# Phím tắt trên máy Mac
Chỗ nào ghi `Ctrl` thì bấm **⌘**, `Alt` thì bấm **⌥**. Riêng ⌘H và ⌘M là phím ẩn app, thu nhỏ của macOS: HDR bấm `Control+H`, Panorama và đổi tên ảnh bấm `Control+M`. Bàn phím MacBook không có phím Delete: bấm `fn` + ⌫, hoặc ⌘ + ⌫ để dọn ảnh bị loại. Phím `F2`, `F11`: giữ thêm `fn`.

# Mã thành viên
Mỗi thành viên có một mã do Ban điều hành cấp, nhập lần đầu mở app. Xem và đăng xuất ở menu ☰ → **Tài khoản**. Đổi máy hay hết lượt máy thì nhắn Ban điều hành. Mất mạng thì app vẫn dùng được trong một thời gian.

# Giới hạn cần biết
- Ảnh gốc không bao giờ bị sửa; thông số chỉnh nằm trong kho của app.
- AI có thể nhầm: ảnh bị loại oan thì bấm `T` để giữ.
- Nhận dạng cầu thủ có thể lẫn hai người cùng đội khi quay lưng.
- Tethered Capture không điều khiển máy ảnh.
