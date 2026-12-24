"""Lời mô tả cho công cụ không có trang riêng trong bài Learn, dùng cho thẻ rê chuột (hovercard.py).

Khoá: chữ trên nút, hoặc dòng đầu của toolTip. Khoá trong PATTERNS là biểu thức tìm trong tên."""
from __future__ import annotations

import re

MORE = {
    # Đầu cửa sổ
    "Culling": "Chọn ảnh: xem nhanh, Tag, chấm sao, loại ảnh hỏng, chỉnh nhanh cả loạt.",
    "Develop": "Chỉnh sáng, màu, crop, khử nhiễu từng ảnh hoặc đồng bộ cả loạt. Phím tắt: D.",
    "Edit": "Ghép thiết kế theo lớp: khung, chữ, logo, xoá vật thừa, mở file PSD.",
    "Export": "Xuất ảnh ra file: nơi lưu, tên, định dạng, kích thước, logo, gửi FTP.",
    # Culling
    "Xoá crop": "Bỏ khung crop của các ảnh đang chọn, ảnh trở lại nguyên khung. Lúc xuất sẽ không cắt.",
    "Bật lọc theo sao": "Bỏ tích để tạm ngưng lọc theo sao mà vẫn nhớ các nút sao bạn đã chọn.",
    "Bật lọc theo nhãn màu": "Bỏ tích để tạm ngưng lọc theo màu mà vẫn nhớ các màu bạn đã chọn.",
    "Không nhãn": "Chỉ hiện ảnh chưa gắn nhãn màu. Bấm thêm màu khác để hiện cả hai nhóm.",
    "Mở rộng / thu gọn": "Mở thêm các nút chỉnh chi tiết của mục này.",
    "Phạm vi lọc": "Lọc trên tất cả ảnh của thư mục, hoặc chỉ những ảnh đang chọn.",
    "Tiêu chí": "Những gì app xét khi lọc. Bấm để mở hoặc thu gọn. Chỉ ô được tích mới có tác dụng.",
    "Ảnh trùng": "Cách gom loạt chụp giống nhau: khoảng thời gian và độ giống. Bấm để mở hoặc thu gọn.",
    "Cầu thủ": "AI nhận ra từng cầu thủ, gom ảnh của mỗi người thành một stack, rồi chọn giúp số ảnh đẹp nhất bạn cần. Mặc định tắt.",
    "Màu": "Nhãn màu gắn cho từng nhóm ảnh sau khi lọc. Bấm để mở hoặc thu gọn.",
    "Nhập ảnh": "Mở thư mục, chép từ thẻ nhớ, nhận ảnh trực tiếp khi đang chụp. Bấm để mở hoặc thu gọn.",
    "Xuất & gửi": "Xuất ảnh, chép ảnh gốc sang thư mục khác, gửi FTP. Bấm để mở hoặc thu gọn.",
    "Cài đặt": "Logo, FTP, preset màu và cài đặt chung. Bấm để mở hoặc thu gọn.",
    # Develop
    "Bật / tắt tác dụng của panel này": "Tạm tắt mọi chỉnh sửa trong panel để so sánh trước và sau. Các con số vẫn còn, bật lại là như cũ.",
    "Parametric": "Chỉnh đường cong bằng bốn thanh: sáng, hơi sáng, hơi tối, tối. Dễ kiểm soát, khó làm hỏng ảnh.",
    "Point": "Tự đặt điểm trên đường cong: bấm để thêm, kéo để uốn, nhấp đúp để xoá.",
    "Đỏ": "Đường cong riêng của kênh đỏ. Kéo lên thì ảnh đỏ hơn, kéo xuống thì ngả xanh ngọc.",
    "Lục": "Đường cong riêng của kênh xanh lá. Kéo lên thì ảnh xanh hơn, kéo xuống thì ngả hồng tím.",
    "Lam": "Đường cong riêng của kênh xanh dương. Kéo lên thì ảnh xanh hơn, kéo xuống thì ngả vàng.",
    "HSL": "Xem theo từng thuộc tính: Hue, Saturation, Luminance của tám màu.",
    "Color": "Xem theo từng màu: chọn một màu rồi chỉnh cả ba thuộc tính của nó.",
    "Hue": "Đổi sắc của từng màu, ví dụ cỏ vàng úa thành xanh.",
    "Saturation": "Làm từng màu đậm lên hoặc nhạt đi.",
    "Luminance": "Làm màu hoặc vùng này sáng lên hay tối đi mà không đổi sắc.",
    "Tất cả": "Hiện cả ba nhóm Hue, Saturation, Luminance cùng lúc.",
    "3 vùng": "Hiện ba vòng màu cạnh nhau: vùng tối, vùng giữa, vùng sáng.",
    "Shadows": "Nhuộm màu cho vùng tối. Kéo chấm từ tâm ra ngoài: hướng là màu, xa là đậm.",
    "Midtones": "Nhuộm màu cho vùng sáng vừa, nơi có da người.",
    "Highlights": "Nhuộm màu cho vùng sáng.",
    "Global": "Nhuộm một màu cho cả ảnh.",
    "Remove Chromatic Aberration": "Khử viền xanh đỏ quanh cạnh tương phản do ống kính.",
    "FULL AUTO": "Khử nháy đèn, AI Auto Tone, màu da và khử nhiễu trong một lần bấm, cho mọi ảnh đang chọn. Ảnh không nháy, không nhiễu thì "
                 "bước đó tự bỏ qua. Chỉ đặt thông số, không xuất. Không ưng thì Ctrl+Z.",
    "Auto trắng da": "Chỉ chỉnh da người: đưa về đường skin tone rồi làm sáng, hồng nhẹ. Quần áo, nền và ánh sáng chung không đổi. Bấm lần nữa để tắt.",
    "Tự nhiên": "Da đúng tông, độ đậm như da thật. Hợp ảnh sự kiện, thể thao.",
    "Trắng da": "Bấm một phát là da trắng sáng, chỉ da đổi. Dùng kèm preset, hoặc khi thấy da còn tối. Bấm lần nữa để tắt.",
    "Trắng sáng": "Sáng và rõ nhất, là kiểu của nút Trắng da cạnh FULL AUTO.",
    "Beauty": "Da sáng hơn và nhạt hơn kiểu ảnh làm đẹp. Hợp chân dung, ảnh cưới.",
    # Develop: Nắn dáng
    "Mask": "Chọn một vùng của ảnh (chủ thể, nền, trời, tự tô...) rồi chỉnh màu và ánh sáng riêng cho vùng đó.",
    "Nắn dáng": "AI nhận dáng từng người, bạn kéo thanh để bóp mặt, thon eo, dài chân. Còn có cọ để tự nắn chỗ nhỏ. File gốc không đổi.",
    "Gọn mặt": "Bóp hai bên má vào. Kéo ngược lại thì mặt đầy hơn.",
    "Thon cằm": "Thu hai bên quai hàm, giữ nguyên gò má.",
    "Dài cằm": "Kéo cằm xuống. Kéo ngược lại thì cằm ngắn đi.",
    "Mắt to": "Phóng nhẹ cả hai mắt. Quá 40 là dễ lộ.",
    "Thon mũi": "Thu cánh mũi, sống mũi giữ nguyên.",
    "Đầu nhỏ": "Thu nhỏ cả đầu, cổ và vai giữ nguyên. Hợp với ảnh chụp góc rộng từ trên xuống.",
    "Gọn cả người": "Thu đều thân, tay và chân. Mặt không đổi.",
    "Thon eo": "Thu phần eo, vai và hông giữ nguyên.",
    "Gọn hông": "Thu hai bên hông.",
    "Rộng vai": "Đẩy hai vai ra cho dáng khoẻ hơn. Kéo ngược lại thì vai nhỏ đi.",
    "Thon tay": "Thu cánh tay và cẳng tay.",
    "Thon chân": "Thu đùi và bắp chân.",
    "Dài chân": "Kéo dài từ hông xuống cổ chân, bàn chân giữ nguyên. Người đang nằm hoặc nhào lộn thì thanh này không có tác dụng.",
    "Đẩy": "Đặt cọ lên mép cần chỉnh rồi kéo theo hướng muốn dời. Làm nhiều nét ngắn sẽ mượt hơn một nét dài.",
    "Thu nhỏ": "Tô lên chỗ cần nhỏ lại, tô thêm thì nhỏ thêm.",
    "Phồng to": "Tô lên chỗ cần đầy hơn, tô thêm thì đầy thêm.",
    "Khôi phục": "Tô lên chỗ lỡ tay để trả lại như trước khi nắn bằng cọ. Các thanh kéo không bị ảnh hưởng.",
    "Độ mạnh": "Mỗi nét cọ tác dụng nhiều hay ít.",
    "Giữ để so sánh": "Nhấn giữ để thấy ảnh lúc chưa nắn. Màu và ánh sáng vẫn như đã chỉnh.",
    "FIT": "Hiện trọn ảnh vừa khung xem.", "FILL": "Phóng ảnh phủ kín khung xem.",
    "1:1": "Xem 100 %, một điểm ảnh ứng với một điểm màn hình. Dùng khi kiểm tra nét và nhiễu.",
    "2:1": "Xem 200 % để soi kỹ một chỗ.",
    "Tạo preset từ thiết lập hiện tại": "Lưu các mức chỉnh của ảnh này thành preset. Bạn chọn được mục nào sẽ lưu.",
    "Tạo snapshot": "Chụp lại trạng thái hiện tại để so sánh hoặc quay về bất cứ lúc nào. Lưu cùng ảnh.",
    "Xoá lịch sử": "Dọn danh sách các bước đã làm. Ảnh giữ nguyên như đang thấy.",
    "Hồ sơ màu": "Tính màu bằng cách so ảnh của bạn với bộ ảnh mẫu bạn ưng ý.",
    "Trước / Sau": "Cách so sánh ảnh gốc với ảnh đã chỉnh: hai ảnh cạnh nhau, trên dưới, hoặc chia đôi một ảnh.",
    "Zoom": "Chọn mức phóng. Trên ảnh: bấm chuột trái để phóng vào chỗ đó, giữ Ctrl và lăn chuột để phóng từ từ.",
    "Các lựa chọn Sync": "Quick Sync từ ảnh chọn trước, Sync từ ảnh đang xem, Đồng bộ màu giữa các góc máy, hoặc dán thiết lập vừa chỉnh gần đây.",
    "Loupe: một ảnh": "Xem một ảnh lớn, không so sánh.",
    "Tag / bỏ Tag": "Đánh dấu ảnh giữ lại. Ảnh đã Tag có thể xuất cả loạt ở tab Export.",
    "Loại / bỏ loại": "Đánh dấu bỏ. Ảnh vẫn còn trên đĩa, bấm lần nữa để lấy lại.",
    # Edit
    "Căn trái": "Dời lớp đang chọn sát mép trái khung. Chọn nhiều lớp thì căn theo nhau.",
    "Căn giữa ngang": "Đưa lớp vào giữa theo chiều ngang.", "Căn giữa dọc": "Đưa lớp vào giữa theo chiều dọc.",
    "Căn phải": "Dời lớp đang chọn sát mép phải khung.", "Căn trên": "Dời lớp đang chọn sát mép trên khung.",
    "Căn dưới": "Dời lớp đang chọn sát mép dưới khung.",
    "Lật ngang": "Lật lớp như soi gương, trái thành phải.", "Lật dọc": "Lật lớp từ trên xuống dưới.",
    "Tách người khỏi ảnh nền": "AI khoanh người trong ảnh và đưa lên một lớp riêng, để đặt chữ hoặc nền phía sau người.",
    "Quick Mask": "Vẽ vùng chọn bằng cọ: chỗ phủ đỏ là chỗ không chọn. Bấm lần nữa để biến thành vùng chọn.",
    "Đổi chế độ màn hình": "Đổi vòng: bình thường, ẩn bớt panel, chỉ còn ảnh. Bấm F tiếp để quay lại.",
    "Giữ tỉ lệ": "Đổi rộng thì cao đổi theo, hình không bị méo.",
    "Phủ kín canvas": "Phóng lớp vừa đủ phủ hết khung, phần thừa nằm ngoài mép.",
    "Vừa canvas": "Thu lớp vừa lọt trong khung, thấy trọn hình.", "Về cỡ gốc": "Trả lớp về đúng cỡ file ban đầu.",
    "Các thao tác khác cho lớp": "Nhân bản, gộp, khoá, chuyển thành mask cắt và các lệnh khác của lớp.",
    "X": "Vị trí theo chiều ngang, tính từ mép trái khung.", "Y": "Vị trí theo chiều dọc, tính từ mép trên khung.",
    "W": "Bề rộng của lớp.", "H": "Chiều cao của lớp.", "Rộng": "Bề rộng của lớp.", "Cao": "Chiều cao của lớp.",
    "Xoay": "Góc xoay của lớp, tính bằng độ.",
    # Export
    "Export Location": "File xuất nằm ở thư mục nào, có tạo thư mục con không, trùng tên thì làm gì.",
    "Choose...": "Chọn thư mục để lưu ảnh xuất.",
    "File Naming": "Giữ tên gốc hoặc đổi tên hàng loạt theo mẫu.",
    "File Settings": "Loại file, chất lượng, không gian màu, giới hạn dung lượng.",
    "Progressive": "Ảnh trên web hiện mờ trước rồi rõ dần, hợp với mạng chậm. Chất lượng không đổi.",
    "Image Sizing": "Thu nhỏ ảnh theo cạnh dài, khung, megapixel hoặc phần trăm.",
    "Retouch": "Làm đẹp da mặt: xoá mụn, làm đều sáng tối, nhấn khối. Ở mục xuất thì áp cho cả loạt.",
    "Heal": "Xoá mụn, vết nhỏ trên da.", "Dodge & Burn": "Làm đều sáng tối trên da mà vẫn giữ vân da.",
    "Portrait Volumes": "Nhấn khối sáng tối của khuôn mặt cho có chiều sâu.",
    "Ảnh đã retouch riêng thì giữ thiết lập của ảnh đó": "Ảnh nào bạn đã tự chỉnh ở tab Retouch thì giữ đúng như vậy, "
                                                         "các ảnh còn lại dùng thiết lập chung.",
    "Metadata": "Thông tin ghi kèm file: máy ảnh, bản quyền, caption, từ khoá.",
    "Post-Processing": "Việc làm sau khi xuất xong: mở thư mục, mở bằng app khác, hoặc gửi FTP.",
}
PATTERNS = (
    (r"^Nhãn màu \d", "Chỉ hiện ảnh mang nhãn này. Bấm nhiều màu để hiện nhiều nhóm, bấm lại để bỏ."),
    (r"^\d sao", "Chấm sao cho ảnh đang chọn. Bấm lại đúng số sao đó để bỏ."),
    (r"^(Exposure|Contrast|Highlights|Shadows|Whites|Blacks|Clarity|Vibrance|Saturation|Temp\w*|Tint) [+-]",
     "Cộng thêm vào mức đang có của từng ảnh, nên cả loạt vẫn giữ chênh lệch riêng."),
)


def more(name):
    """Lời mô tả theo tên công cụ, "" nếu chưa có. "File Naming: đặt tên file" tìm cả theo phần trước dấu hai chấm."""
    for k in (name, re.split(r"\s*[:(]\s+|\s+\(", name, maxsplit=1)[0]):
        if k in MORE:
            return MORE[k]
    return next((t for p, t in PATTERNS if re.search(p, name)), "")
