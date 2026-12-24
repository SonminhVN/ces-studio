"""Bài học: nhập ảnh, xem và lọc ảnh (tab Culling)."""
from __future__ import annotations

from autoedit.ui.learn.common import expand, quick, quick_box, shot

TITLE, SUB, ICON, TAB = "Nhập ảnh", "Tab Culling: nhập, xem, chọn, lọc tự động, chỉnh nhanh hàng loạt", "📥", 0


def chapters(m):
    """Các bài của mô-đun này. Mỗi bước: tiêu đề, giải thích, công cụ được làm sáng, phần app tự diễn."""
    act = m.acts
    cp = m.cull_panel

    def btn(key):
        """Nút của một lệnh ở panel Thao tác nhanh."""
        from autoedit.ui.common.shell import ActionButton
        return next((b for b in m.lp_quick.findChildren(ActionButton) if b.action is act[key]), None)

    def cull():
        expand(m.lp_cull)
        cp.sec_crit.set_expanded(True)

    def qd():
        shot(m, "dark")
        expand(m.lp_qd)
        for b in (m.quick_dev.wb_box, m.quick_dev.tone_box):
            b.setVisible(True)

    def edited(on=True):
        shot(m, "dark", keep=True)
        m.b_edit.setChecked(on)

    def crop(on):
        shot(m, "tall" if on else "ok")
        if m.b_crop.isChecked() != on:
            m.b_crop.setChecked(on)

    def run_cull():
        """Chạy lọc trên ảnh demo: chủ thể mờ, mặt mờ và ảnh trùng."""
        for k, on in (("faceblur", True), ("subjblur", True)):
            cp.rows[k][0].setChecked(on)
        cp.k_dup.setChecked(True)
        cp.run()

    def tag_demo():
        it = shot(m, "ok")
        m.toggle_tag_selected() if it and not it.tag else None

    def star_demo():
        shot(m, "burst1")
        m.set_rating(5)

    def color_demo():
        shot(m, "burst3")
        m.set_color(3)

    def reject_demo():
        it = shot(m, "blur")
        m.toggle_reject_selected() if it and not it.reject else None

    grid = lambda: m.view                                   # noqa: E731
    pv = lambda: m.preview                                  # noqa: E731
    return [
        {"title": "Giao diện Culling", "steps": [
            {"title": "Bắt đầu với bộ ảnh demo", "target": None, "prepare": lambda: shot(m, "ok"),
             "text": "App vừa mở 14 ảnh demo có đủ lỗi hay gặp khi chụp sự kiện: thiếu sáng, cháy, ám màu, nghiêng, rung, nhiễu, nháy đèn. "
                     "Ảnh của bạn không bị đụng tới.<br><br>Bấm <b>Tiếp</b> hoặc phím <b>→</b>. Bấm tên công cụ để nhảy thẳng tới đó, "
                     "<b>Mục lục</b> để đổi phần. Vùng đang sáng thì bấm thử được.",
             "learn": "Quy trình làm việc"},
            {"title": "5 tab", "target": lambda: m.header, "hands": False,
             "text": "Làm từ trái sang phải: <b>Culling</b> chọn ảnh, <b>Develop</b> chỉnh màu, <b>Edit</b> ghép thiết kế, <b>Retouch</b> da mặt, "
                     "<b>Export</b> xuất. Đổi nhanh bằng <b>Ctrl+Alt+1…5</b>, hoặc <b>G</b> (Culling), <b>D</b> (Develop)."},
            {"title": "Thanh tiến trình", "target": lambda: m.header.activity.parentWidget(), "hands": False,
             "text": "Khi app phân tích, xuất hay gửi FTP, thanh tiến trình hiện ở góc này, có nút huỷ. Bạn vẫn làm việc khác được trong lúc chờ.",
             "learn": "Thanh Activity (góc trên trái"},
        ]},
        {"title": "Đưa ảnh vào app", "steps": [
            {"title": "Mục Nhập ảnh", "target": lambda: quick_box(m, "import"), "prepare": lambda: quick(m, "import"), "hands": False,
             "text": "Ảnh đã có trên máy thì mở thư mục, ảnh trên thẻ nhớ thì Ingest, đang chụp thì Live Ingest hoặc nhận từ FTP.", "learn": "Ingest (chép ảnh từ thẻ nhớ)", "items": [
                 ("Mở thư mục", "Mở thư mục ảnh (JPG, RAW) đã có trên máy (<b>Ctrl+O</b>). App nhớ cờ, sao, chỉnh màu của từng thư mục, lần sau mở lại còn nguyên. "
                                "Lỡ chọn thư mục nằm trên thẻ nhớ thì app nhận ra và mở cửa sổ Ingest.",
                  lambda: btn("open")),
                 ("Ingest", "Chép ảnh vào máy (<b>Ctrl+G</b>) từ thẻ nhớ, thư mục khác hoặc máy chủ FTP. Cắm thẻ là cửa sổ tự mở. Chia thư mục theo ngày, đổi tên, "
                            "điền caption theo mẫu, chép thêm bản sao, chỉ lấy ảnh khoá hoặc ảnh chưa nhập. Ảnh hiện dần trong lúc chép.", lambda: btn("ingest")),
                 ("Live Ingest", "Theo dõi thư mục (<b>Ctrl+Alt+G</b>): máy ảnh gửi ảnh qua FTP hay cáp vào thư mục nào thì ảnh tự hiện lên lưới, "
                                 "ảnh bạn đang xem vẫn đứng yên.", lambda: btn("live")),
                 ("Chọn thư mục Live", "Chọn thư mục mà máy ảnh hoặc máy chủ FTP đang đổ ảnh vào.", lambda: btn("live_dir")),
                 ("Cài đặt Live Ingest", "Nhiều máy ảnh, mỗi máy một thư mục con: gộp chung theo giờ chụp, hoặc mỗi máy một tab riêng. "
                                         "Chọn cách xử lý khi ảnh trùng tên.", lambda: btn("live_set")),
                 ("Máy ảnh gửi ảnh vào app", "Máy ảnh có Wi-Fi gửi thẳng vào máy tính, không cần phần mềm khác. App hiện địa chỉ, cổng, tên đăng nhập, mật khẩu; "
                                             "nhập vào mục FTP của máy ảnh, hai máy cùng một mạng là chụp xong ảnh hiện trong lưới.", lambda: btn("cam_ftp")),
                 ("Nhận ảnh từ máy chủ FTP", "Nối thẳng tới máy chủ FTP, chọn thư mục trên đó. Ảnh mới tự tải về và hiện trong lưới suốt buổi chụp. Chỉ cần tải một lượt thì dùng Ingest. "
                                             "App chỉ đọc, không xoá gì trên máy chủ.", lambda: btn("ftp_get")),
                 ("Preset khi nhập", "Chọn một preset màu ở đây, mọi ảnh mới vào được áp ngay. Hợp khi cả buổi chụp cùng một điều kiện ánh sáng.",
                  lambda: m.c_ingest_preset)]},
            {"title": "Menu File", "target": lambda: m.menuBar(), "hands": False,
             "text": "Các việc với file ảnh nằm ở đây: đổi tên hàng loạt (<b>Ctrl+M</b>, hoàn tác được), chép hoặc chuyển sang thư mục khác (<b>Ctrl+Y</b>), "
                     "lưu thành file mới (<b>Ctrl+S</b>), in (<b>Ctrl+P</b>), trình chiếu toàn màn hình (<b>Ctrl+Alt+L</b>), mở bằng app khác (<b>Ctrl+Alt+E</b>).",
             "learn": "Đổi tên, lưu, in, trình chiếu (menu File)"},
        ]},
        {"title": "Lưới ảnh", "steps": [
            {"title": "Lưới ảnh", "target": grid, "prepare": lambda: shot(m, "ok"),
             "text": "Mỗi ô là một ảnh: cờ ở góc trái, sao ở giữa, <b>±</b> là đã chỉnh, <b>✂</b> là đã crop, <b>✓</b> là đã xuất. "
                     "Giữ <b>Ctrl</b> hoặc <b>Shift</b> khi bấm để chọn nhiều ảnh, <b>Ctrl+A</b> chọn hết.",
             "learn": "Giao diện Culling (tối"},
            {"title": "Đánh dấu ảnh", "target": grid, "also": pv,
             "text": "Chọn ảnh rồi bấm phím. Làm được cho nhiều ảnh cùng lúc. Menu <b>Image → Tự sang ảnh kế</b> giúp lọc rất nhanh.",
             "learn": "Lọc ảnh thủ công: phím tắt", "items": [
                 ("Tag (T)", "Phím <b>T</b>: gắn cờ cho ảnh được chọn. Nút <b>Xuất ảnh Tag</b> xuất đúng những ảnh có cờ.", grid, tag_demo),
                 ("Loại (X)", "Phím <b>X</b>: đánh dấu loại. Ảnh mờ đi và vẫn còn trên đĩa, bấm X lần nữa để lấy lại. "
                              "<b>Delete</b> xoá mọi ảnh bị loại (app hỏi trước, rồi chuyển vào Thùng rác).", grid, reject_demo),
                 ("Sao (0–5)", "Phím <b>1</b> đến <b>5</b> chấm sao, <b>0</b> xoá sao.", grid, star_demo),
                 ("Nhãn màu (6–9)", "Phím <b>6 7 8 9</b>: đỏ, vàng, xanh lá, xanh dương. Phím <b>`</b> xoá nhãn. Dùng để chia nhóm, "
                                    "ví dụ đỏ cho đội A, xanh cho đội B.", grid, color_demo)]},
            {"title": "Thanh trên lưới", "target": lambda: m.sl_size.parentWidget(),
             "text": "Sắp xếp, tìm và lọc những ảnh đang hiện.", "items": [
                 ("Cỡ ô ảnh", "Kéo để phóng to, thu nhỏ ô ảnh (<b>Ctrl+=</b> / <b>Ctrl+-</b>).", lambda: m.sl_size),
                 ("Sắp xếp", "Theo giờ chụp, tên file, thứ tự nhận hoặc điểm chất lượng. Chụp nhiều máy thì để giờ chụp.", lambda: m.c_sort),
                 ("Đảo ngược", "Đảo thứ tự: ảnh mới nhất lên đầu.", lambda: m.k_reverse),
                 ("Hiện", "Chỉ hiện một nhóm: đã Tag, bị loại, đã xuất, chưa xuất, nhóm ảnh trùng...", lambda: m.c_show),
                 ("Tìm", "Gõ tên file, caption hoặc từ khoá.", lambda: m.e_search),
                 ("Lọc sao, cờ, màu", "Bấm nhiều nút để lọc kết hợp, bấm lại để bỏ. Không bấm gì nghĩa là hiện tất cả.", lambda: m.rc_filter),
                 ("Số ảnh", "Số ảnh đang hiện trên tổng số ảnh.", lambda: m.l_count)]},
        ]},
        {"title": "Ô xem ảnh", "steps": [
            {"title": "Ô xem trước", "target": pv, "prepare": lambda: shot(m, "ok"),
             "text": "Nhấp đúp hoặc phím <b>Z</b> để xem 100 % đúng chỗ nhấp, kiểm tra nét. Kéo để di chuyển. Phím <b>P</b> ẩn hoặc hiện ô này.",
             "learn": "Cửa sổ xem ảnh lớn (Space)"},
            {"title": "Nút trên ô xem", "target": lambda: m.b_crop.parentWidget(), "also": pv,
             "text": "Hàng nút crop và xem.", "learn": "Crop thủ công", "items": [
                 ("Crop (C)", "Bật khung crop. Kéo góc để đổi cỡ, kéo trong khung để dời, kéo ngoài khung để vẽ khung mới. "
                              "<b>Enter</b> áp dụng, <b>Esc</b> huỷ.", lambda: m.b_crop, lambda: crop(True)),
                 ("Tỉ lệ", "Khoá tỉ lệ khung: theo ảnh gốc, 3:2, 4:5 (Instagram), 1:1, 16:9 hoặc tự do.", lambda: m.c_aspect),
                 ("Xem bản chỉnh (E)", "Xem ảnh sau khi áp màu, crop, logo như lúc xuất. Tắt đi để xem ảnh gốc.", lambda: m.b_edit),
                 ("Xem lớn", "Phím <b>Space</b>: mở cửa sổ lớn có filmstrip, thông số máy, histogram và mọi phím tắt lọc. "
                             "<b>Tách ra</b> đưa ô xem sang màn hình thứ hai.", lambda: m.b_pop)]},
            {"title": "Caption", "target": lambda: m.caption_bar, "prepare": lambda: crop(False),
             "text": "Gõ caption rồi <b>Enter</b> để lưu, <b>Ctrl+Enter</b> để lưu và sang ảnh sau. Caption ghi vào file theo chuẩn IPTC nên "
                     "Lightroom, Photo Mechanic đọc được. Phím <b>I</b> mở đủ thông tin: người chụp, bản quyền, địa điểm, mẫu điền sẵn.",
             "learn": "Caption và thông tin ảnh"},
        ]},
        {"title": "Lọc hỗ trợ AI", "steps": [
            {"title": "Lọc hỗ trợ (Assisted Culling)", "target": lambda: m.lp_cull, "prepare": cull,
             "text": "App chấm độ nét, khuôn mặt, độ sáng từng ảnh rồi đánh dấu loại giúp bạn. Chỉ những tiêu chí được tích mới có tác dụng, "
                     "và chỉ khi bạn bấm <b>Chạy lọc</b>.", "learn": "Panel Lọc hỗ trợ (Assisted Culling) ở cột trái", "items": [
                 ("Không có mặt người", "Loại ảnh không thấy khuôn mặt nào: quay lưng, cảnh, đồ vật.", lambda: cp.k_face),
                 ("Chủ thể bị cắt đầu, cắt chân", "Loại ảnh mà người chính bị mép khung cắt mất đầu, chân hay một bên người. Bỏ tích khi chụp chân dung, nửa người.", lambda: cp.k_whole),
                 ("Mặt mờ", "Đo độ nét trên khuôn mặt lớn nhất. Kéo sang phải là khắt khe hơn. Biểu đồ nhỏ cho thấy bao nhiêu ảnh sẽ bị loại.",
                  lambda: cp.rows["faceblur"][0]),
                 ("Chủ thể mờ", "Đo độ nét trên đầu và thân người chính, không tính nền. Bắt ảnh rung tay, lệch nét, người chạy bị nhoè.", lambda: cp.rows["subjblur"][0]),
                 ("Mắt nhắm (AI)", "Trong một loạt ảnh nét ngang nhau, tấm chớp mắt bị xếp sau. Tắt khi chụp cảnh cảm xúc, ăn mừng.",
                  lambda: cp.k_eyes),
                 ("Mặt đang biểu cảm", "Hét, cười to thì mắt hay khép: bật ô này để không bị coi là chớp mắt.", lambda: cp.k_emo),
                 ("Cháy sáng quá", "Loại ảnh cháy sáng nhiều hơn mức phần trăm đã đặt, hoặc quá tối.", lambda: cp.k_clip),
                 ("Ảnh trùng", "Gom loạt chụp giống nhau và giữ tấm tốt nhất. Cách gom chỉnh ở mục <b>Ảnh trùng</b> phía dưới.", lambda: cp.k_dup),
                 ("Cầu thủ", "Dành cho bóng đá, mặc định tắt. Tích ô này rồi bấm Chạy lọc: AI nhận ra từng cầu thủ và gom ảnh của mỗi người thành một "
                             "stack. <b>Chỉ lấy</b> 50, 100, 200 ảnh... thì app chọn ảnh đẹp nhất, chia đều cho mọi người. Người quay lưng có thể bị "
                             "lẫn với đồng đội.", lambda: cp.k_players),
                 ("Chạy lọc", "Lọc theo các ô đã tích, trên tất cả ảnh hoặc ảnh đang chọn. Ảnh bạn đã Tag hoặc tự loại không bị đổi. "
                              "Xem thử: ảnh rung và ảnh mất nét bị loại.", lambda: cp.runbar, run_cull),
                 ("Bỏ dấu", "Xoá mọi dấu loại tự động để làm lại. Dấu loại bạn tự bấm (X) vẫn giữ.", lambda: cp.b_clear, lambda: cp.clear())]},
        ]},
        {"title": "Quick Develop: chỉnh nhanh hàng loạt", "steps": [
            {"title": "Quick Develop", "target": lambda: m.lp_qd, "prepare": qd, "also": pv,
             "text": "Chỉnh nhiều ảnh cùng lúc mà không phải rời Culling. Các nút cộng trừ thêm vào mức đang có của từng ảnh.",
             "learn": "Panel trái", "items": [
                 ("FULL AUTO", "Một nút làm hết: khử nháy đèn nếu có, AI Auto Tone, cân màu ở Color Mixer, màu da trắng hồng, khử nhiễu nếu ảnh có nhiễu. AI đo riêng từng ảnh. "
                               "Không tự xuất: bạn xem lại rồi mới xuất.", lambda: m.quick_dev.b_full),
                 ("Áp cho", "Ảnh đang chọn, hoặc tất cả ảnh đang hiện trên lưới (theo bộ lọc).", lambda: m.quick_dev.c_scope),
                 ("Saved Preset", "Chọn một preset màu, áp ngay cho các ảnh.", lambda: m.quick_dev.c_preset),
                 ("White Balance", "Như lúc chụp, tự động, hoặc theo loại đèn. Mở rộng để có thêm Temp (ấm, lạnh) và Tint (xanh, hồng).",
                  lambda: m.quick_dev.c_wb),
                 ("AI Auto", "AI đọc từng ảnh rồi tự đặt Exposure, Highlights, Shadows... Ảnh nào cũng sửa lại được. Xem thử trên ảnh thiếu sáng.",
                  lambda: m.quick_dev.b_auto, lambda: (edited(), m.quick_dev.b_auto.click())),
                 ("Auto màu", "Kéo da, cỏ, trời về màu tự nhiên bằng các thanh Color Mixer. Không đổi cân bằng trắng và độ sáng.", lambda: m.quick_dev.b_mix,
                  lambda: (shot(m, "warm"), m.b_edit.setChecked(True), m.quick_dev.b_mix.click())),
                 ("Smart Denoise", "Khử nhiễu cả loạt ngay ở Culling: chọn ảnh, bấm một lần. AI khử nhiễu rồi bù nét lại cho từng ảnh ở nền, "
                                   "ánh sáng và màu của từng ảnh giữ nguyên. Ảnh sạch thì app tự bỏ qua.",
                  lambda: m.quick_dev.smart.b_dn, lambda: (shot(m, "noise"), m.b_edit.setChecked(True), m.quick_dev.smart.b_dn.click())),
                 ("Mức khử, Phục hồi nét, Vân mịn", "Ba thanh lấy tấm đầu trong nhóm làm mẫu: kéo cho tấm đó, các tấm còn lại nhận đúng con số ấy. "
                                           "Kéo lại lúc nào cũng được, không phải chạy lại AI.",
                  lambda: [m.quick_dev.smart.rows[k] for k in ("sd_amt", "sd_sharp", "sd_tex")]),
                 ("Smart Deflicker", "Tích ô này để khử nháy đèn LED trước khi khử nhiễu. App tự dò: ảnh nào không nháy thì bỏ qua. "
                                     "Thanh <b>Khử nháy</b> chỉnh mạnh nhẹ, 100 là đúng mức đo được.",
                  lambda: [m.quick_dev.smart.k_fl, m.quick_dev.smart.rows["flicker_amt"]]),
                 ("Nút « ‹ › »", "Một mũi tên là bước nhỏ, hai mũi tên là bước lớn. Exposure: 1/3 và 1 stop. Thanh khác: 5 và 20.",
                  lambda: m.quick_dev.tone_box),
                 ("Tự áp cho ảnh mới", "Bật để ảnh vừa vào qua Live Ingest được áp preset, AI Auto Tone, FULL AUTO hoặc Trắng da ngay.",
                  lambda: [m.quick_dev.k_live_preset, m.quick_dev.c_live_preset, *m.quick_dev.live_boxes.values()]),
                 ("Hoàn tác", "Lùi lại lần áp gần nhất, tối đa 20 lần.", lambda: m.quick_dev.b_undo)]},
        ]},
        {"title": "Xuất & gửi, Tác vụ", "steps": [
            {"title": "Xuất & gửi", "target": lambda: quick_box(m, "export"), "hands": False,
             "prepare": lambda: (m.b_edit.setChecked(False), shot(m, "ok"), quick(m, "export")),
             "text": "Mở tab Export, xuất các ảnh đã Tag, chép file gốc sang thư mục khác (<b>Ctrl+Y</b>), gửi FTP. "
                     "<b>Ctrl+Shift+E</b> xuất ngay theo thiết lập lần trước.", "learn": "Chép ảnh sang thư mục khác", "items": [
                 ("Gắn logo", "Tự gắn logo CES khi xuất. Chỉnh vị trí, cỡ logo trong Cài đặt.", lambda: m.k_logo),
                 ("Xuất ngay khi Tag", "Bấm T là ảnh được xuất luôn. Hợp khi cần đăng ngay trong trận.", lambda: m.k_ontag),
                 ("Tự upload FTP sau khi xuất", "Xuất xong là gửi lên máy chủ đã khai báo.", lambda: m.k_ftp)]},
            {"title": "Tác vụ", "target": lambda: m.lp_tasks, "prepare": lambda: expand(m.lp_tasks), "hands": False,
             "text": "Tiến độ phân tích, xuất, FTP và nhật ký. Có gì trục trặc thì xem dòng cuối ở đây trước."},
            {"title": "Cài đặt", "target": lambda: quick_box(m, "settings"), "prepare": lambda: quick(m, "settings"), "hands": False,
             "text": "Cửa sổ <b>Cài đặt</b> (<b>Ctrl+,</b>) có 9 thẻ: khởi động, âm báo, preset tự áp theo từng máy ảnh, app mở ngoài, quy tắc tên file, "
                     "giao diện, GPU, màn hình, mạng. Rê chuột vào một mục để xem giải thích.", "learn": "Cài đặt (⚙)"},
        ]},
    ]
