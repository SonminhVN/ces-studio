"""Bài học: xuất ảnh (tab Export)."""
from __future__ import annotations

from autoedit.ui.learn.common import shot

TITLE, SUB, ICON, TAB = "Xuất ảnh", "Tab Export: nơi lưu, đặt tên, định dạng, kích thước, logo, FTP", "📤", 4


def chapters(m):
    """Các bài của mô-đun này. Mỗi bước: tiêu đề, giải thích, công cụ được làm sáng, phần app tự diễn."""
    tab = lambda: m.export_tab.ensure()                     # noqa: E731
    f = lambda: tab().form                                  # noqa: E731

    def sec(key, **kw):
        """Mở đúng một mục của bảng thiết lập, thu gọn các mục khác cho gọn mắt."""
        def fn():
            shot(m, "ok", keep=True)
            tab().c_scope.setCurrentIndex(0)
            for k, s in f().sec.items():
                s.set_expanded(k == key)
            for name, on in kw.items():
                getattr(f(), name).setChecked(on)
        return fn

    def body(key):
        return lambda: f().sec[key]

    out = lambda: tab().view                                # noqa: E731
    learn = "Tab Export"
    return [
        {"title": "Chọn ảnh và preset", "steps": [
            {"title": "Tab Export", "target": None, "prepare": lambda: (shot(m, "ok"), tab().c_scope.setCurrentIndex(0)), "learn": learn,
             "text": "Ba cột: bên trái chọn <b>ảnh nào, preset nào</b>, giữa là <b>thiết lập</b>, phải là <b>xem trước file sẽ ra</b>. "
                     "Thiết lập tự lưu cho lần sau."},
            {"title": "Ảnh và preset", "target": lambda: tab().c_scope.parentWidget(), "hands": False, "learn": learn,
             "prepare": lambda: tab().c_scope.setCurrentIndex(tab().c_scope.findData("tag")),
             "text": "Cột trái.", "items": [
                 ("Nhóm ảnh", "Xuất ảnh đang chọn, ảnh đã Tag, ảnh có sao, hay mọi ảnh đang hiện.", lambda: tab().c_scope),
                 ("Bỏ qua ảnh bị loại", "Ảnh mang dấu loại không được xuất dù nằm trong nhóm.", lambda: tab().k_skip),
                 ("Preset xuất", "Bấm tên để nạp thiết lập. Có sẵn bộ cho Facebook, in ấn, gửi Zalo...", lambda: tab().tree),
                 ("Xuất nhiều preset", "Tích ô vuông của vài preset: một lần bấm ra nhiều bộ file, ví dụ bản lớn để in và bản nhỏ để đăng.",
                  lambda: [tab().tree, tab().k_multi]),
                 ("Lưu preset", "Lưu thiết lập đang có thành preset của bạn.", lambda: [tab().b_add, tab().b_remove])]},
        ]},
        {"title": "Nơi lưu và tên file", "steps": [
            {"title": "Export Location", "target": body("location"), "prepare": sec("location"), "learn": learn,
             "text": "File xuất nằm ở đâu.", "items": [
                 ("Export To", "Thư mục xuất trong Cài đặt, thư mục chọn riêng, cùng chỗ ảnh gốc, hoặc Desktop.", lambda: f().c_loc),
                 ("Subfolder", "Tạo thêm thư mục con, ví dụ tên trận đấu.", lambda: [f().k_sub, f().e_sub]),
                 ("Existing Files", "Khi đã có file trùng tên: hỏi, đặt tên mới, ghi đè hoặc bỏ qua.", lambda: f().c_exist)]},
            {"title": "File Naming", "target": body("naming"), "prepare": sec("naming", k_rename=True), "learn": learn,
             "text": "Đổi tên hàng loạt khi xuất. Dòng <b>Example</b> cho thấy tên thật.", "items": [
                 ("Rename To", "Chọn kiểu có sẵn: tên gốc, tên gốc kèm số, tên tự đặt kèm số, ngày...", lambda: [f().k_rename, f().c_rename]),
                 ("Template", "Tự ghép tên. Bấm <b>Chèn biến</b> để thêm số thứ tự, ngày, giờ, máy ảnh. Bật khi chọn kiểu Template.",
                  lambda: [f().e_template, f().b_vars]),
                 ("Custom Text, Start Number", "Chữ dùng chung (tên trận) và số bắt đầu.", lambda: [f().e_custom, f().s_start]),
                 ("Example", "Tên file sẽ ra của ảnh đang xem.", lambda: f().l_example)]},
        ]},
        {"title": "Định dạng và kích thước", "steps": [
            {"title": "File Settings", "target": body("file"), "also": out, "prepare": sec("file"), "learn": learn,
             "text": "Loại file, màu và dung lượng.", "items": [
                 ("Image Format", "<b>JPEG</b> dùng được mọi nơi. <b>WebP, AVIF</b> nhẹ hơn cho web. <b>PNG</b> giữ nguyên chất lượng. <b>TIFF</b> cho in ấn.",
                  lambda: f().c_format),
                 ("Color Space", "Đăng web, gửi điện thoại: <b>sRGB</b>. Chỉ chọn Adobe RGB khi nhà in yêu cầu.", lambda: f().c_space),
                 ("Quality", "85 đến 92 là vừa đẹp vừa nhẹ. Trên 95 file nặng hẳn mà mắt khó thấy khác.", lambda: [f().sl_q, f().s_q]),
                 ("Giới hạn dung lượng", "App tự giảm chất lượng để file không vượt số KB này.", lambda: [f().k_limit, f().s_limit])]},
            {"title": "Image Sizing", "target": body("sizing"), "also": out, "prepare": sec("sizing", k_resize=True), "learn": learn,
             "text": "Kích thước điểm ảnh của file ra.", "items": [
                 ("Resize to Fit", "Theo cạnh dài, cạnh ngắn, khung rộng cao, megapixel hoặc phần trăm.", lambda: [f().k_resize, f().c_resize]),
                 ("Cỡ hay dùng", "Bấm để chọn sẵn cỡ cho Facebook, Instagram, Story, Zalo, in 10×15, A4.", lambda: f().b_sizes),
                 ("Không phóng to", "Ảnh nhỏ hơn cỡ đặt thì giữ nguyên, tránh bị mờ.", lambda: f().k_enlarge),
                 ("Resolution", "Số ppi chỉ quan trọng khi in. 300 cho ảnh in cầm tay.", lambda: f().s_ppi)]},
            {"title": "Output Sharpening", "target": body("sharpen"), "also": out, "prepare": sec("sharpen", k_sharp=True), "learn": learn,
             "text": "Thu nhỏ làm ảnh hơi mềm, mục này bù nét theo nơi dùng: màn hình, giấy mờ hoặc giấy bóng. Để mức Vừa là ổn."},
        ]},
        {"title": "Nội dung ảnh, Retouch, logo", "steps": [
            {"title": "Nội dung ảnh", "target": body("content"), "also": out, "prepare": sec("content"), "learn": learn,
             "text": "Chọn phần nào được áp vào file: chỉnh màu, Smart Denoise, crop, thiết kế đã ghép. Cần gửi ảnh gấp thì bỏ tích <b>Smart Denoise</b>: "
                     "app xuất ngay, không chờ khử nhiễu. Bỏ tích hết để xuất ảnh gốc đổi cỡ."},
            {"title": "Retouch", "target": body("retouch"), "also": out, "prepare": sec("retouch"), "learn": "Retouch khi xuất",
             "text": "Bật để mọi ảnh trong nhóm được làm da khi xuất. Tích công cụ muốn dùng, bấm <b>Cài đặt...</b> để sang tab Retouch chỉnh mức trên ảnh thật, "
                     "bấm xác nhận thì app đưa bạn về lại đây."},
            {"title": "Watermarking", "target": body("watermark"), "also": out, "prepare": sec("watermark", k_wm=True), "learn": "Watermark Editor",
             "text": "Gắn logo CES hoặc chữ bản quyền. Nút <b>Sửa...</b> mở Watermark Editor để đặt vị trí, cỡ, độ mờ và lưu nhiều mẫu."},
        ]},
        {"title": "Thông tin file và sau khi xuất", "steps": [
            {"title": "Metadata", "target": body("metadata"), "prepare": sec("metadata"), "learn": learn,
             "text": "Thông tin đi kèm file.", "items": [
                 ("Include", "Giữ tất cả, chỉ giữ bản quyền, hoặc bỏ hết.", lambda: f().c_meta),
                 ("Remove", "Bỏ tên người, vị trí GPS, caption. Nên bỏ GPS khi đăng ảnh công khai.", lambda: [f().k_person, f().k_gps, f().k_nocap]),
                 ("Tác giả, Bản quyền", "Ghi vào mọi file xuất, để trống thì giữ như ảnh gốc.", lambda: [f().e_artist, f().e_copy])]},
            {"title": "Post-Processing", "target": body("post"), "prepare": sec("post"), "hands": False, "learn": learn,
             "text": "Việc làm tiếp khi xuất xong.", "items": [
                 ("After Export", "Mở thư mục, hoặc mở ảnh bằng ứng dụng khác.", lambda: f().c_after),
                 ("Upload FTP", "Gửi luôn lên máy chủ. Khai báo máy chủ ở <b>Cài đặt FTP...</b>, có nút thử kết nối.", lambda: [f().k_ftp, f().b_ftp]),
                 ("Kêu bíp", "Báo khi xong, tiện lúc bạn làm việc khác.", lambda: f().k_beep)]},
        ]},
        {"title": "Xem trước và xuất", "steps": [
            {"title": "Xem trước file xuất", "target": out, "prepare": sec("file"), "learn": learn,
             "text": "Ảnh đúng như sẽ ra, kèm tên file, kích thước, dung lượng ước tính. Nhấp vào ảnh để xem 100 %.", "items": [
                 ("Dựng thử", "Dựng ảnh thật mà không ghi file, để biết dung lượng chính xác và soi nét.", lambda: tab().b_exact, lambda: tab().b_exact.click()),
                 ("Filmstrip", "Bấm ảnh khác để xem trước ảnh đó.", lambda: tab().film)]},
            {"title": "Xuất", "target": lambda: tab().b_go.parentWidget(), "hands": False, "learn": learn,
             "text": "Bấm <b>Export</b>. Ảnh được xuất nền, bạn quay lại làm việc ngay. App báo trước nếu ổ đĩa không đủ chỗ.<br><br>"
                     "Lần sau chỉ cần <b>Ctrl+Shift+E</b> ở bất kỳ tab nào: xuất ảnh đang chọn theo thiết lập này."},
        ]},
    ]
