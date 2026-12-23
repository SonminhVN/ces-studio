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

### Độ mượt của tab Edit

- **Tab Edit**:
  - Thời gian giao diện phản hồi, đo trên máy thử với 21 lớp (trước → sau): rê chuột trên ảnh 12,5 → 0,5 ms, đổi công cụ 16 → 8 ms, chọn lớp khác 15 → 10 ms. Lần khựng khoảng 0,3 giây khi ảnh gốc vừa nạp xong đã được chuyển sang luồng nền.
  - Phần ghép lớp chạy bằng Rust. Thời gian dựng mỗi khung hình trên một máy ảo chậm (trước → sau): kéo lớp 415 → 29 ms, tô cọ 932 → 14 ms, dựng cả thiết kế 431 → 75 ms, kéo thanh của lớp chỉnh màu 425 → 73 ms; khi phóng 100 %: kéo lớp 1755 → 273 ms. Máy thường nhanh hơn máy ảo này nhiều lần.
  - Phần nằm dưới lớp đang chọn chỉ dựng một lần rồi dùng lại. Đo trên máy thử với 3 lớp chỉnh màu, thời gian dựng mỗi khung hình: kéo lớp từ khoảng 100 ms còn 4 ms, vẽ cọ từ khoảng 100 ms còn 12 ms, kéo thanh trượt của lớp chỉnh màu trên cùng từ khoảng 115 ms còn 45 ms.
  - Thiết kế tự lưu ở luồng nền, không ghi file giữa lúc bạn đang vẽ nên không còn khựng khoảng 0,25 giây như trước.
  - Làm mờ bán kính lớn nhanh hơn nhiều: bước tính Gaussian Blur 90 px trên ảnh xem trước giảm từ 0,8 giây còn khoảng 0,01 giây (đo trên máy thử).

### Giới hạn của tab Edit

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
- Không có "Prompt to edit" kiểu AI tạo sinh (vẽ thêm / xoá vật thể) vì cần mô hình rất nặng.
- Blend If mới hỗ trợ kênh Xám (chưa có Blend If riêng cho từng kênh R, G, B).
