"""Bài học: ghép thiết kế, sửa ảnh theo lớp (tab Edit)."""
from __future__ import annotations

from autoedit.ui.learn.common import shot
from autoedit.ui.learn.player import quiet

TITLE, SUB, ICON, TAB = "Edit ảnh", "Tab Edit: lớp, vùng chọn, xoá vật thừa, chữ, khung, file PSD", "🖌", 2


def chapters(m):
    """Các bài của mô-đun này. Mỗi bước: tiêu đề, giải thích, công cụ được làm sáng, phần app tự diễn."""
    em = m.edit_module
    cv = lambda: em.canvas                                  # noqa: E731

    def fresh(key="ok"):
        """Mở ảnh demo, bỏ các lớp và vùng chọn của bước trước."""
        def fn():
            shot(m, key)
            if em.doc is not None and em.hidx > 0:
                em.history_jump(0)
            em.deselect()
        return fn

    def menu(title):
        """Vị trí một menu trên thanh menu của tab Edit."""
        def fn():
            a = next(a for a in em.menubar.actions() if a.text().replace("&", "") == title)
            return em.menubar, em.menubar.actionGeometry(a)
        return fn

    def tools(rows):
        """[(tên, lời, khoá công cụ)]: mở trang nào thì chọn luôn công cụ đó, thanh tuỳ chọn đổi theo."""
        return [(n, t, lambda k=k: em.toolbar.btns[k], quiet(lambda k=k: em.set_tool(k))) for n, t, k in rows]

    def step(title, text, rows, learn, key="ok"):
        return {"title": title, "text": text, "target": lambda: em.toolbar, "also": lambda: em.opts, "prepare": fresh(key),
                "learn": learn, "items": tools(rows)}

    def adjust():
        fresh()()
        em.new_adjust("hue_sat")

    foot = lambda k: lambda: em.layers.foot[k]              # noqa: E731
    keys = "Công cụ (phím tắt như Photoshop)"
    return [
        {"title": "Giao diện Edit", "steps": [
            {"title": "Tab Edit", "target": cv, "prepare": fresh(), "learn": keys,
             "text": "Ghép khung, chữ, logo và sửa ảnh theo lớp, phím tắt giống Photoshop. Thiết kế tự lưu theo từng ảnh và được ghép vào lúc xuất. "
                     "Ảnh gốc không đổi.", "items": [
                 ("Menu", "Mọi lệnh nằm ở đây. <b>Ctrl+F</b> để gõ tên lệnh và chạy ngay, không cần nhớ menu.", lambda: em.menubar),
                 ("Thanh tuỳ chọn", "Đổi theo công cụ đang cầm: cỡ cọ, độ cứng, tỉ lệ crop...", lambda: em.opts),
                 ("Hộp công cụ", "Nút có tam giác nhỏ là một nhóm: nhấn giữ hoặc chuột phải để mở. <b>Shift</b> + phím để đổi vòng trong nhóm.",
                  lambda: em.toolbar),
                 ("Vùng làm việc", "<b>Ctrl</b> + lăn chuột để zoom, giữ <b>Space</b> để kéo. <b>Ctrl+0</b> vừa màn hình, <b>Ctrl+1</b> 100 %.", cv),
                 ("Màu chính, màu nền", "Bấm để chọn màu. <b>X</b> đổi chỗ hai màu, <b>D</b> về đen trắng.", lambda: em.toolbar.swatch),
                 ("Filmstrip", "Chuyển ảnh. Ảnh đã có thiết kế ghi rõ dưới tên.", lambda: em.film)]},
        ]},
        {"title": "Di chuyển và chọn vùng", "steps": [
            step("Move và vùng chọn", "Chọn vùng trước rồi cọ, bộ lọc, chỉnh màu chỉ tác dụng trong vùng đó. Giữ <b>Shift</b> để thêm, <b>Alt</b> để bớt.", [
                ("Move (V)", "Bấm vào hình để chọn lớp, kéo để dời, kéo ô vuông ở góc để co giãn, kéo ngoài góc để xoay. <b>Alt</b> + kéo để nhân bản.", "move"),
                ("Chữ nhật (M)", "Kéo để chọn vùng chữ nhật. Giữ Shift thành hình vuông.", "marquee"),
                ("Elip", "Chọn vùng tròn hoặc bầu dục.", "ellipse"),
                ("Lasso (L)", "Vẽ tự do quanh vật.", "lasso"),
                ("Polygonal Lasso", "Bấm từng đỉnh, <b>Enter</b> để đóng. Hợp với vật có cạnh thẳng.", "polylasso"),
                ("Magnetic Lasso", "Rê theo mép, đường chọn tự bám vào cạnh.", "maglasso"),
                ("Object Selection (W)", "Kéo khung quanh cầu thủ hay quả bóng, app tự ôm sát vật.", "object"),
                ("Quick Selection", "Quét lên vật, vùng chọn lan theo màu.", "quicksel"),
                ("Magic Wand", "Bấm một chỗ, chọn mọi chỗ cùng màu. <b>Tolerance</b> càng cao càng chọn rộng.", "wand")], "Chọn vùng"),
        ]},
        {"title": "Cắt, đo, hút màu", "steps": [
            step("Crop, thước, hút màu", "Nhóm công cụ khung ảnh.", [
                ("Crop (C)", "Cắt khung thiết kế theo tỉ lệ có sẵn, có lưới và làm thẳng. <b>Enter</b> để cắt.", "crop"),
                ("Perspective Crop", "Kéo bốn góc theo tấm bảng bị nghiêng, app cắt và nắn thẳng.", "pcrop"),
                ("Eyedropper (I)", "Bấm vào ảnh để lấy màu. <b>Alt</b> + bấm để lấy màu nền.", "eyedropper"),
                ("Ruler", "Đo khoảng cách, góc. Kéo theo một đường nghiêng rồi bấm <b>Làm thẳng</b>.", "ruler")], keys),
        ]},
        {"title": "Sửa ảnh: xoá vật thừa", "steps": [
            step("Healing", "Nét sửa nằm trên lớp riêng tên “Sửa ảnh”, ẩn lớp đó là về như cũ.", [
                ("Spot Healing (J)", "Quét lên vết bẩn, dây điện, chai nước là xong. App tự tìm chất liệu xung quanh để lấp.", "spot"),
                ("Healing Brush", "<b>Alt</b> + bấm lấy mẫu rồi tô, màu tự hoà với xung quanh.", "heal"),
                ("Patch", "Khoanh vùng hỏng, kéo sang chỗ đẹp để vá.", "patch"),
                ("Content-Aware Move", "Khoanh một vật rồi kéo sang chỗ khác, chỗ cũ tự lấp.", "camove"),
                ("Red Eye", "Kéo khung quanh mắt đỏ.", "redeye"),
                ("Clone Stamp (S)", "Chép y nguyên từ điểm mẫu (<b>Alt</b> + bấm).", "clone")], "Sửa ảnh (xoá vật, vá, chép)"),
            {"title": "Content-Aware Fill", "target": menu("Sửa"), "prepare": fresh(), "learn": "Sửa ảnh (xoá vật, vá, chép)", "hands": False,
             "text": "Xoá cả người hoặc vật lớn: chọn vùng quanh vật, vào <b>Sửa → Content-Aware Fill</b> (<b>Alt+Shift+F5</b>). "
                     "App lấp bằng cỏ, sàn, tường có sẵn trong ảnh."},
        ]},
        {"title": "Vẽ, tẩy, đổ màu", "steps": [
            step("Cọ và tẩy", "<b>[ ]</b> đổi cỡ cọ, <b>Shift+[ ]</b> đổi độ cứng. Giữ <b>Alt</b> và kéo chuột phải: ngang đổi cỡ, dọc đổi độ cứng.", [
                ("Brush (B)", "Vẽ bằng màu chính. Đang đứng ở mask thì trắng là hiện, đen là ẩn.", "brush"),
                ("Pencil", "Như cọ nhưng mép cứng, không mờ.", "pencil"),
                ("Color Replacement", "Tô đổi màu vật mà giữ sáng tối, ví dụ đổi màu áo.", "replace"),
                ("History Brush (Y)", "Tô để lấy lại trạng thái cũ ở chỗ đó.", "history"),
                ("Eraser (E)", "Tẩy lớp. Trên ảnh chính thì tẩy bằng mask nên lấy lại được.", "eraser"),
                ("Background Eraser", "Tẩy nền cùng màu với điểm bấm, chừa vật khác màu.", "bgeraser"),
                ("Magic Eraser", "Bấm một phát, xoá cả vùng cùng màu.", "magiceraser"),
                ("Gradient (G)", "Kéo để đổ màu chuyển. Có năm kiểu ở thanh tuỳ chọn.", "gradient"),
                ("Paint Bucket", "Đổ màu vào vùng cùng màu.", "bucket")], keys),
        ]},
        {"title": "Mờ, nét, sáng, tối", "steps": [
            step("Chỉnh từng chỗ bằng cọ", "Quét nhiều lần để tăng dần. Thanh tuỳ chọn có độ mạnh.", [
                ("Blur", "Làm mờ chỗ quét.", "blurt"), ("Sharpen", "Làm nét chỗ quét.", "sharpt"), ("Smudge", "Kéo nhoè như lấy tay miết.", "smudge"),
                ("Dodge (O)", "Làm sáng, chọn được vùng tối, giữa hoặc sáng.", "dodge"), ("Burn", "Làm tối.", "burn"),
                ("Sponge", "Tăng hoặc giảm độ đậm màu.", "sponge")], keys),
        ]},
        {"title": "Chữ, hình, đường cong", "steps": [
            step("Text, Shape, Pen", "Nội dung và kiểu dáng chỉnh ở panel Properties bên phải.", [
                ("Text (T)", "Bấm lên ảnh để tạo chữ, gõ nội dung ở Properties: font, cỡ, màu, giãn chữ.", "text"),
                ("Shape (U)", "Chữ nhật, bo góc, elip, sao, mũi tên, bong bóng thoại...", "shape"),
                ("Pen (P)", "Bấm tạo điểm, kéo để cong. Sau đó biến thành vùng chọn, hình hoặc nét.", "pen"),
                ("Hand (H)", "Kéo khung nhìn. Giữ <b>Space</b> cũng được.", "hand"),
                ("Zoom (Z)", "Bấm để phóng to, <b>Alt</b> + bấm để thu nhỏ.", "zoom")], keys),
        ]},
        {"title": "Layers", "steps": [
            {"title": "Panel Layers", "target": lambda: em.layers, "prepare": fresh(), "learn": "Panel Layers và Properties",
             "text": "Lớp nằm trên che lớp nằm dưới. Kéo thả để đổi thứ tự, bấm con mắt để ẩn hiện, chuột phải để có thêm lệnh.", "items": [
                 ("Blend Mode", "Cách lớp hoà với bên dưới: Multiply làm tối, Screen làm sáng, Overlay tăng tương phản.", lambda: em.layers.c_blend),
                 ("Opacity, Fill", "Độ đục của lớp. Fill chỉ giảm phần hình, giữ viền và bóng.", lambda: [em.layers.s_op, em.layers.s_fill]),
                 ("Khoá", "Khoá điểm trong suốt, hoặc khoá hẳn lớp để khỏi dời nhầm.", lambda: [em.layers.k_alpha, em.layers.k_lock]),
                 ("Danh sách lớp", "<b>Ctrl</b> + bấm để chọn nhiều lớp. <b>Ctrl</b> + bấm ảnh nhỏ để lấy vùng chọn theo hình. Nhấp đúp tên để đổi tên.",
                  lambda: em.layers.tree),
                 ("fx: Layer Style", "Viền, bóng đổ, phát sáng, phủ màu. Rất hay dùng cho chữ và người đã tách nền.", foot("fx")),
                 ("Mask", "Che bớt một phần lớp mà không xoá: tô đen là ẩn, tô trắng là hiện.", foot("mask")),
                 ("Lớp chỉnh màu", "Nút nửa tròn: Curves, Hue/Saturation... đổi màu mọi lớp bên dưới, sửa lại lúc nào cũng được.", foot("adjust"), adjust),
                 ("Nhóm, Mới, Nhân bản, Xoá", "Gom lớp vào nhóm (<b>Ctrl+G</b>), tạo lớp trống, nhân bản (<b>Ctrl+J</b>), xoá.",
                  lambda: [em.layers.foot[k] for k in ("group", "new", "dup", "delete")])]},
            {"title": "Properties", "target": lambda: em.props, "prepare": adjust, "learn": "Panel Layers và Properties",
             "text": "Thông số của lớp đang chọn: vị trí, cỡ, góc xoay. Lớp chữ có font, màu. Lớp chỉnh màu có các thanh kéo như đang thấy."},
            {"title": "History", "target": lambda: em.hist_panel, "learn": "Panel Layers và Properties",
             "text": "Bấm một bước để quay lại. Nút máy ảnh giữ một mốc để so các phương án."},
        ]},
        {"title": "Tách người và bộ lọc", "steps": [
            {"title": "Thanh thao tác nhanh", "target": lambda: em.taskbar, "prepare": fresh(), "learn": "Thanh thao tác nhanh (dưới ảnh)",
             "text": "Các việc hay làm với lớp ảnh. Kéo tay nắm bên trái để dời thanh.", "items": [
                 ("Xoá nền", "AI tách người khỏi nền bằng một lần bấm, mất vài giây. Nền chỉ bị ẩn, lấy lại được.", lambda: em.taskbar.button("remove_bg"),
                  lambda: em.quick_remove_bg()),
                 ("Tách người…", "Mở module riêng: chọn từng người, tinh chỉnh mép tóc, thêm hiệu ứng nổi bật.", lambda: em.taskbar.button("subject_module")),
                 ("Chỉnh màu", "Bảng chỉnh màu riêng cho lớp này.", lambda: em.taskbar.button("adjust_colors")),
                 ("Chọn chủ thể", "Tạo vùng chọn quanh người. Khi có vùng chọn, thanh đổi sang các nút đảo, tạo mask, tách thành lớp.",
                  lambda: em.taskbar.button("select_subject"), lambda: em.select_subject()),
                 ("Mask, Transform, fx", "Thêm mask, biến đổi tự do (<b>Ctrl+T</b>), hiệu ứng lớp.",
                  lambda: [em.taskbar.button(k) for k in ("mask", "transform", "style")])]},
            {"title": "Các menu", "target": lambda: em.menubar, "prepare": fresh(), "hands": False, "learn": "Menu Ảnh / Bộ lọc",
             "text": "Phần chuyên sâu nằm trong menu.", "items": [
                 ("Tệp", "Mở PSD, chèn ảnh, lưu mẫu thiết kế, áp thiết kế này cho các ảnh đang chọn, xuất JPG, PNG, PSD nhiều lớp.", menu("Tệp")),
                 ("Sửa", "Hoàn tác, copy, dán, Fill, Transform, Content-Aware Fill.", menu("Sửa")),
                 ("Ảnh", "Levels, Curves, Hue/Saturation, đổi cỡ ảnh, đổi khung.", menu("Ảnh")),
                 ("Lớp", "Tạo, gộp, sắp xếp lớp, clipping mask, lớp chỉnh màu mới.", menu("Lớp")),
                 ("Chọn", "Chọn chủ thể, theo màu, vùng nét. <b>Select and Mask</b> tinh chỉnh mép tóc.", menu("Chọn")),
                 ("Bộ lọc", "Blur, Sharpen, Liquify, Camera Raw, Oil Paint... <b>Ctrl+Alt+F</b> lặp lại bộ lọc vừa dùng.", menu("Bộ lọc")),
                 ("Xem, Cửa sổ", "Thước, lưới, đường dẫn, bắt dính, ẩn hiện các panel.", menu("Xem")),
                 ("Trợ giúp", "Bảng phím tắt, đổi phím theo ý bạn.", menu("Trợ giúp"))]},
        ]},
        {"title": "Lưu và áp cho cả loạt", "steps": [
            {"title": "Thiết kế tự lưu", "target": None, "prepare": lambda: (fresh()(), em.set_tool("move")), "learn": "Áp một thiết kế cho cả loạt ảnh",
             "text": "Không cần bấm lưu. Làm xong khung và chữ cho một ảnh, chọn các ảnh còn lại rồi vào <b>Tệp → Áp thiết kế này cho các ảnh đang chọn</b>. "
                     "Khung tự co theo từng ảnh. Sau đó sang tab <b>Export</b> để xuất như bình thường."},
        ]},
    ]
