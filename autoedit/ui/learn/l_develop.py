"""Bài học: hậu kỳ (tab Develop), mỗi thanh chỉnh một trang có kéo thử trên ảnh demo."""
from __future__ import annotations

from autoedit.ui.learn.common import by_text, expand, opener, panel, seg, shot, slide, sliders

TITLE, SUB, ICON, TAB = "Hậu kỳ ảnh", "Tab Develop: sáng tối, màu, crop, mask, khử nhiễu, khử nháy đèn, preset", "🎚", 1
MIX = (("red", "Đỏ", "Áo đỏ, cờ, môi."), ("orange", "Cam", "Gần như toàn bộ màu da. Chỉnh nhẹ tay."),
       ("yellow", "Vàng", "Áo vàng, cỏ khô, đèn vàng."), ("green", "Xanh lá", "Cỏ, cây."), ("aqua", "Xanh ngọc", "Tường, sàn nhà thi đấu, nước."),
       ("blue", "Xanh dương", "Trời, áo xanh."), ("purple", "Tím", "Đèn sân khấu, viền tím."), ("magenta", "Hồng tím", "Đèn LED hồng, da bị ám hồng."))


def chapters(m):
    """Các bài của mô-đun này. Mỗi bước: tiêu đề, giải thích, công cụ được làm sáng, phần app tự diễn."""
    dt = m.develop_tab
    tab = lambda: dt                                        # noqa: E731
    pv = lambda: dt.preview                                 # noqa: E731

    def on(title, key="ok", *then):
        """Mở panel, chọn ảnh demo hợp với bài, chạy thêm các lệnh trong then."""
        def before():
            dt.set_tool(None)
            shot(m, key)
            for fn in then:
                fn()
        return opener(tab, title, before)

    def left(title):
        return lambda: panel(dt.left_panels, title)

    def tool(name, key="ok", *then):
        def fn():
            shot(m, key)
            dt.set_tool(name)
            for f in then:
                f()
        return fn

    def mask(kind="subject"):
        """Chuẩn bị sẵn một mask chủ thể để các thanh chỉnh của mask có chỗ tác dụng."""
        def fn():
            it = shot(m, "ok", keep=True)
            dt.set_tool("mask")
            if it is not None and not (it.edit or {}).get("masks"):
                dt.new_mask(kind)
        return fn

    def local(rows):
        """Kéo thử thanh của mask: ghi thẳng vào thanh rồi trả về."""
        def play(k, v):
            def fn():
                mask()()
                dt.local_rows[k].set_value(v)
                dt._local_value(k, v, False)
            return fn
        return [(n, t, lambda k=k: dt.local_rows[k], play(k, v)) for n, t, k, v in rows]

    def spots():
        tool("spot")()
        dt._spot_add(.17, .20)

    def compare():
        shot(m, "dark")
        dt.auto_tone()
        dt.set_view("lr")

    def loupe():
        dt.set_view("loupe")
        shot(m, "ok")

    def upright(mode):
        return lambda: (shot(m, "tilt"), dt.set_upright(mode))

    detail = "Các panel chỉnh"
    return [
        {"title": "Giao diện Develop", "steps": [
            {"title": "Develop", "target": pv, "prepare": lambda: (dt.set_tool(None), loupe()),
             "text": "Ảnh ở giữa, panel chỉnh bên phải, preset và lịch sử bên trái. <b>Nhấp vào ảnh</b> để phóng to đúng chỗ đó, nhấp lần nữa để về vừa khung. "
                     "Mọi chỉnh sửa chỉ là thiết lập, ảnh gốc không đổi.", "learn": "Tab Develop"},
            {"title": "Filmstrip", "target": lambda: dt.film,
             "text": "Dải ảnh của thư mục. Giữ <b>Ctrl</b> hoặc <b>Shift</b> để chọn nhiều ảnh rồi Paste, Sync. Phím ← → sang ảnh khác."},
            {"title": "Thanh dưới ảnh", "target": lambda: dt.b_loupe.parentWidget(), "also": pv, "prepare": loupe,
             "text": "Cách xem và đánh dấu ngay trong Develop.", "learn": "Xem Trước / Sau", "items": [
                 ("Một ảnh", "Xem ảnh đang chỉnh, chế độ thường dùng.", lambda: dt.b_loupe, loupe),
                 ("Trước / Sau", "Đặt ảnh trước và sau cạnh nhau. Phím <b>Y</b> trái phải, <b>Alt+Y</b> trên dưới, <b>Shift+Y</b> chia đôi.",
                  lambda: [dt.b_compare, dt.c_view], compare),
                 ("Trước \\", "Giữ xem ảnh lúc chưa chỉnh, bấm lần nữa để quay lại. Phím <b>\\</b>.", lambda: dt.b_before),
                 ("Cờ và sao", "Tag, loại, chấm sao mà không cần về Culling. Phím <b>P</b>, <b>X</b>, <b>U</b>, <b>0–5</b>.",
                  lambda: [dt.t_tag, dt.t_rej, dt.t_stars]),
                 ("Zoom", "Mức phóng. Phím <b>Z</b> đổi qua lại giữa vừa khung và 100 %, <b>Ctrl</b> + lăn chuột để zoom tại con trỏ.",
                  lambda: dt.c_zoom)]},
        ]},
        {"title": "Navigator, Preset, Lịch sử", "steps": [
            {"title": "Cột trái", "target": left("Presets"), "also": pv, "learn": "Panel trái",
             "prepare": lambda: (loupe(), [expand(p) for p in dt.left_panels]),
             "text": "Áp màu có sẵn và quay lại các bước đã làm.", "items": [
                 ("Navigator", "Ảnh nhỏ cho biết đang phóng vào đâu, bấm FIT, FILL, 1:1, 2:1 để đổi mức. Rê chuột lên một preset thì ở đây hiện kết quả xem trước.",
                  left("Navigator")),
                 ("Presets", "Rê chuột để xem trước, nhấp để áp cho mọi ảnh đang chọn. Bấm <b>+</b> để lưu thiết lập của ảnh này thành preset của bạn.",
                  lambda: dt.preset_tree),
                 ("Nhập preset Lightroom", "Nút <b>Nhập</b> đọc preset .xmp, .lrtemplate, .dng, hoặc lấy lại phần chỉnh mà Lightroom đã ghi trong ảnh.",
                  lambda: dt.b_lr),
                 ("Get more", "Cuối danh sách preset có mục <b>Get more</b>: tích chọn bộ preset muốn thêm, đọc cam kết sử dụng rồi cài.", lambda: dt.preset_tree),
                 ("Snapshots", "Chụp lại một trạng thái để so các phương án. Bấm <b>+</b> hoặc <b>Ctrl+N</b>.", left("Snapshots")),
                 ("History", "Mọi bước đã làm. Nhấp một bước để quay về đó. <b>Ctrl+Z</b> hoàn tác, <b>Ctrl+Shift+Z</b> làm lại.", left("History")),
                 ("Copy và Paste", "<b>Copy...</b> cho bạn tích những mục cần chép, <b>Paste</b> dán cho mọi ảnh đang chọn.",
                  lambda: [dt.b_copy, dt.b_paste])]},
        ]},
        {"title": "Histogram", "steps": [
            {"title": "Histogram", "target": lambda: dt.hist, "also": pv, "prepare": lambda: (dt.set_tool(None), shot(m, "dark")),
             "text": "Biểu đồ độ sáng: trái là tối, phải là sáng. Dồn hết sang trái là thiếu sáng, chạm mép phải là cháy. Kéo ngang trên biểu đồ để chỉnh trực tiếp. "
                     "Rê chuột trên ảnh thì dòng dưới hiện số R G B của điểm đó. "
                     "Phím <b>J</b> tô đỏ chỗ cháy, xanh chỗ mất chi tiết tối.", "learn": "Histogram"},
            {"title": "Vectorscope", "target": lambda: dt.scope, "also": pv, "prepare": lambda: (dt.scope.show_scope(True), shot(m, "warm")),
             "text": "Mỗi điểm là một màu trong ảnh: hướng là sắc màu, càng xa tâm càng đậm. Ảnh demo này ám đèn vàng nên cả đám lệch về phía <b>Y</b>. "
                     "Kéo Temp cho chỗ trắng về giữa tâm là hết ám.", "learn": "Histogram", "items": [
                 ("Đường da", "Vệt màu da nằm dọc đường nét đứt <b>da</b> thì da đúng màu. Lệch về Y là da vàng, về R là da đỏ.", lambda: dt.scope.plot),
                 ("Thu gọn", "Nhấp chữ <b>Vectorscope</b> để thu gọn hoặc mở.", lambda: dt.scope.b_title),
                 ("Phóng to và ẩn", "<b>2×</b> phóng phần giữa để xem màu nhạt, <b>⤢</b> đổi cỡ, <b>×</b> ẩn đi. Hiện lại bằng chuột phải vào histogram.",
                  lambda: [dt.scope.b_zoom, dt.scope.b_hide])]},
        ]},
        {"title": "Crop và xoay thẳng", "steps": [
            {"title": "Crop & Straighten (R)", "target": lambda: dt.tool_btns["crop"], "also": pv, "prepare": tool("crop", "tilt"),
             "text": "Kéo góc hoặc cạnh để cắt, kéo <b>bên ngoài</b> khung để xoay. <b>Enter</b> để xong, <b>Esc</b> để huỷ.",
             "learn": "Công cụ (dải ngay dưới histogram)", "items": [
                 ("Aspect", "Tỉ lệ khung: 3:2, 4:5, 1:1, 16:9... Ổ khoá giữ nguyên tỉ lệ khi kéo.", lambda: [dt.c_crop_aspect, dt.b_lock]),
                 ("Angle", "Xoay từng chút. Ảnh demo này nghiêng 4 độ.", lambda: dt.crop_angle),
                 ("Auto", "Tự tìm đường chân trời hoặc cạnh thẳng đứng rồi xoay cho thẳng.", lambda: by_text(dt.drawer_pages["crop"], "Auto"),
                  lambda: dt._auto_straighten()),
                 ("Constrain", "Giữ khung nằm trong ảnh, không lộ góc trống sau khi xoay.", lambda: dt.k_constrain2)]},
            {"title": "Phục hồi nét sau crop", "target": lambda: dt.crop_sharp, "also": pv, "prepare": tool("crop", "tilt"),
             "text": "Crop sâu thì ảnh còn ít điểm ảnh nên mờ. AI dựng lại phần còn lại ở cỡ gấp đôi với cạnh gọn, giữ nguyên màu.",
             "learn": "Phục hồi nét sau crop", "items": [
                 ("Ngưỡng crop", "Cắt bỏ từ bấy nhiêu phần trăm ảnh trở lên thì AI mới chạy. 50 là khung còn nửa tấm ảnh hoặc ít hơn.",
                  lambda: dt.crop_sharp.rows["ca_from"], slide(tab, "ca_from", 90, 10)),
                 ("Độ mạnh AI", "0 là tắt, 70 là tự nhiên, 100 là nét gắt. Kéo là thấy ngay ở ô so sánh.",
                  lambda: dt.crop_sharp.rows["ca_amt"], slide(tab, "ca_amt", 100, 0)),
                 ("Ô so sánh", "Cùng một mẩu ảnh phóng to gấp đôi: bên trái là phóng to thường, bên phải là AI.", lambda: dt.crop_sharp.peek),
                 ("Áp cho cả thư mục", "Đặt hai con số này cho mọi ảnh. AI chỉ chạy ở ảnh crop quá ngưỡng, nên ảnh crop nhẹ không tốn thời gian.",
                  lambda: dt.crop_sharp.b_all)]},
        ]},
        {"title": "Xoá đốm và mắt đỏ", "steps": [
            {"title": "Spot Removal (Q)", "target": lambda: dt.tool_btns["spot"], "also": pv, "prepare": tool("spot"),
             "text": "Nhấp vào vết bụi hoặc vật nhỏ thừa, app tự tìm chỗ sạch gần đó để đắp vào.",
             "learn": "Công cụ (dải ngay dưới histogram)", "items": [
                 ("Xem thử", "Một chấm được đặt lên tường. Vòng còn lại là chỗ lấy mẫu, kéo được sang chỗ khác.", lambda: dt.tool_btns["spot"], spots),
                 ("Heal / Clone", "<b>Heal</b> hoà màu với xung quanh, dùng cho hầu hết trường hợp. <b>Clone</b> chép y nguyên, dùng ở sát mép vật.",
                  lambda: dt.seg_spot),
                 ("Size", "Cỡ vòng. Đổi nhanh bằng <b>[</b> <b>]</b> hoặc lăn chuột.", lambda: dt.spot_rows["r"]),
                 ("Feather", "Độ mềm của mép.", lambda: dt.spot_rows["feather"]),
                 ("Opacity", "Độ đậm của phần đắp, giảm xuống để giữ lại một ít vết cũ.", lambda: dt.spot_rows["opacity"]),
                 ("Visualize Spots", "Chuyển ảnh sang dạng nét trắng đen để dễ thấy bụi cảm biến.", lambda: dt.k_visualize)]},
            {"title": "Red Eye", "target": lambda: dt.tool_btns["redeye"], "also": pv, "prepare": tool("redeye", "face"),
             "text": "Kéo một khung quanh mắt đỏ. <b>Pupil Size</b> là cỡ con ngươi, <b>Darken</b> là độ đen."},
        ]},
        {"title": "Masking: chỉnh từng vùng", "steps": [
            {"title": "Masking (Shift+W)", "target": lambda: dt.tool_btns["mask"], "also": pv, "prepare": tool("mask"),
             "text": "Tạo vùng chọn rồi chỉnh màu, sáng riêng cho vùng đó. Ví dụ: làm sáng người, làm tối nền.",
             "learn": "Công cụ (dải ngay dưới histogram)", "items": [
                 ("Chủ thể", "AI tìm người trong ảnh. Vùng chọn hiện màu đỏ, tự ẩn khi bạn bắt đầu kéo thanh.", lambda: dt.mask_btns["subject"], mask()),
                 ("Nền", "Mọi thứ phía sau chủ thể: làm tối nền, bớt màu nền để người nổi lên.", lambda: dt.mask_btns["background"], mask("background")),
                 ("Bầu trời", "AI tìm bầu trời, dùng khi trời quá sáng.", lambda: by_text(dt.drawer_pages["mask"], "Bầu trời")),
                 ("Brush", "Tự tô vùng cần chỉnh (<b>K</b>). Giữ <b>Alt</b> để xoá bớt.", lambda: by_text(dt.drawer_pages["mask"], "Brush (K)")),
                 ("Linear", "Chuyển dần theo một hướng (<b>M</b>): làm tối trời, làm sáng nửa sân bị khuất.",
                  lambda: by_text(dt.drawer_pages["mask"], "Linear (M)")),
                 ("Radial", "Hình bầu dục (<b>Shift+M</b>): làm sáng quanh một cầu thủ.", lambda: by_text(dt.drawer_pages["mask"], "Radial (⇧M)")),
                 ("Dải màu", "Nhấp vào một màu, mọi chỗ cùng màu được chọn.", lambda: by_text(dt.drawer_pages["mask"], "Dải màu")),
                 ("Dải sáng", "Chọn theo độ sáng, ví dụ chỉ các vùng sáng.", lambda: by_text(dt.drawer_pages["mask"], "Dải sáng"))]},
            {"title": "Quản lý mask", "target": lambda: dt.mask_list, "also": pv, "prepare": mask(),
             "text": "Mỗi mask gồm một hoặc nhiều thành phần.", "items": [
                 ("Danh sách", "Bỏ tích để tắt tạm một mask. Nhấp đúp để đổi tên.", lambda: dt.mask_list),
                 ("Thêm, Trừ, Giao", "Ghép thêm thành phần: ví dụ Chủ thể <b>trừ</b> Brush để bỏ bớt một người.", lambda: dt.combine_btns),
                 ("Đảo mask", "Đổi sang phần còn lại của ảnh.", lambda: dt.k_minv),
                 ("Lớp phủ đỏ (O)", "Hiện hoặc ẩn màu đỏ đánh dấu vùng chọn.", lambda: dt.k_overlay),
                 ("Amount", "Tăng giảm cùng lúc mọi chỉnh sửa của mask này.", lambda: dt.mask_amount)]},
            {"title": "Thanh chỉnh của mask", "target": lambda: dt.local_rows["exposure"], "also": pv, "prepare": mask(),
             "text": "Giống các thanh ở panel Basic nhưng chỉ tác dụng trong vùng mask. Copy hoặc Sync sang ảnh khác: AI tự tìm lại chủ thể của từng ảnh.",
             "items": local([
                 ("Exposure", "Làm sáng hoặc tối riêng vùng đó. Xem thử: người sáng lên, nền giữ nguyên.", "exposure", .9),
                 ("Temp", "Ấm hơn hoặc lạnh hơn, dùng khi người và nền khác màu đèn.", "temp", 40),
                 ("Shadows", "Kéo sáng phần tối trên mặt, áo.", "shadows", 60),
                 ("Clarity", "Nổi khối. Giá trị âm làm mềm.", "clarity", 50),
                 ("Saturation", "Màu đậm nhạt riêng cho vùng.", "saturation", 40)]) + [
                 ("Các thanh còn lại", "Tint, Contrast, Highlights, Whites, Blacks, Texture, Dehaze, Hue, Sharpness, Noise và ô Color để phủ một màu. "
                                       "Ý nghĩa như ở các panel bên dưới.", lambda: [dt.local_rows["tint"], dt.local_rows["hue"]])]},
        ]},
        {"title": "Nắn dáng: bóp mặt, chỉnh form", "steps": [
            {"title": "Trang Nắn dáng", "target": lambda: dt.drawer_pages["shape"], "also": pv, "prepare": tool("shape"),
             "text": "Mở <b>Masking</b> (Shift+W) rồi bấm <b>Nắn dáng</b>. AI nhận dáng từng người trong vài giây, sau đó bạn kéo thanh. "
                     "Mức 10 đến 40 là tự nhiên nhất. File gốc không đổi, bỏ lúc nào cũng được.",
             "learn": "Nắn dáng (bóp mặt, chỉnh form người)", "items": [
                 ("Chọn người", "Ảnh có nhiều người thì hiện nút <b>Mọi người</b>, <b>1</b>, <b>2</b>... và số trên đầu từng người. Chọn số để chỉnh riêng người đó.",
                  lambda: dt.shape_info),
                 ("Khuôn mặt", "Gọn mặt, Thon cằm, Dài cằm, Mắt to, Thon mũi, Đầu nhỏ. Cần thấy rõ khuôn mặt mới có tác dụng.",
                  lambda: [dt.shape_rows["face"], dt.shape_rows["head"]]),
                 ("Cơ thể", "Gọn cả người, Thon eo, Gọn hông, Rộng vai, Thon tay, Thon chân, Dài chân. Kéo sang trái thì ngược lại.",
                  lambda: [dt.shape_rows["slim"], dt.shape_rows["height"]]),
                 ("Giữ để so sánh", "Nhấn giữ để thấy ảnh lúc chưa nắn.", lambda: dt.b_peek),
                 ("Bỏ nắn dáng", "Trả mọi người trong ảnh về như cũ.", lambda: dt.b_shape_reset)]},
            {"title": "Cọ nắn tay", "target": lambda: dt.push_btns["push"].parentWidget(), "also": pv, "prepare": tool("shape"),
             "text": "Dùng cho chỗ các thanh không với tới: nếp áo phồng, một bên má, bắp tay bị ép. Dùng được cả với đồ vật.", "items": [
                 ("Đẩy", "Kéo ảnh theo tay. Nhiều nét ngắn mượt hơn một nét dài.", lambda: dt.push_btns["push"]),
                 ("Thu nhỏ, Phồng to", "Tô lên chỗ cần nhỏ lại hoặc đầy hơn.", lambda: [dt.push_btns["shrink"], dt.push_btns["grow"]]),
                 ("Khôi phục", "Tô lên chỗ lỡ tay để trả lại.", lambda: dt.push_btns["restore"]),
                 ("Size, Độ mạnh", "Đổi cỡ cọ nhanh bằng lăn chuột hoặc <b>[</b> <b>]</b>.", lambda: [dt.push_rows["size"], dt.push_rows["power"]]),
                 ("Bỏ nét cuối", "Lùi từng nét. <b>Xoá hết nét</b> bỏ mọi nét cọ, các thanh giữ nguyên.", lambda: dt.b_push_undo)]},
        ]},
        {"title": "Basic: sáng tối và màu", "steps": [
            {"title": "Basic", "target": lambda: panel(dt.panels, "Basic"), "also": pv, "prepare": on("Basic"), "learn": detail,
             "text": "Panel dùng nhiều nhất. Làm từ trên xuống: cân bằng trắng, độ sáng, rồi độ đậm màu. Nhấp đúp vào tên thanh để về 0, giữ <b>Shift</b> khi kéo để chỉnh thật nhẹ. "
                     "Bấm <b>Xem lại</b> để xem thanh tự chạy, hoặc tự kéo.", "items": [
                 ("FULL AUTO", "Nằm trên cùng cột: khử nháy đèn, AI Auto Tone, Color Mixer, màu da, khử nhiễu trong một lần bấm. Bước nào ảnh không cần thì app bỏ qua.", lambda: dt.b_full),
                 ("Treatment", "Ảnh màu hoặc đen trắng (phím <b>V</b>).", lambda: dt.seg_treat),
                 ("Profile", "Kiểu màu nền trước khi chỉnh. <b>Amount</b> tăng giảm độ mạnh của profile.", lambda: dt.c_profile),
                 ("AI Auto Tone", "AI đo sáng theo da người rồi tự đặt các thanh sáng tối: nền tối cứ để tối, mặt vẫn rõ. Ảnh ngược sáng thì da được nâng riêng bằng kênh Cam của Color Mixer, nền không cháy. Ảnh trong nhà được chừa vùng sáng (áp preset <b>Nhà thi đấu</b> là nhận ngay). Bấm trước để có điểm khởi đầu, sau đó sửa theo ý bạn. App ghi nhớ cách bạn sửa cho lần sau.",
                  lambda: dt.b_ai_tone, lambda: (shot(m, "dark"), dt.b_ai_tone.click()))]},
            {"title": "Cân bằng trắng", "target": lambda: dt.c_wb, "also": pv, "prepare": on("Basic", "warm"),
             "text": "Ảnh này chụp dưới đèn vàng nên áo trắng bị ám.", "items": [
                 ("Ống hút (W)", "Nhấp vào chỗ đáng lẽ trắng hoặc xám (quần trắng, vạch sân), màu cả ảnh tự cân lại.", lambda: dt.b_pick),
                 ("WB", "Chọn sẵn theo loại ánh sáng, hoặc Auto.", lambda: dt.c_wb)] + sliders(tab, [
                     ("Temp", "Trái là lạnh (xanh), phải là ấm (vàng). Ảnh đèn vàng thì kéo sang trái.", "temp", -45, 30),
                     ("Tint", "Trái là xanh lá, phải là hồng. Đèn nhà thi đấu hay bị ám xanh lá, kéo nhẹ sang phải.", "tint", 40, -40)])},
            {"title": "Sáng tối", "target": lambda: dt.rows["exposure"], "also": pv, "prepare": on("Basic"),
             "text": "Sáu thanh cho độ sáng, mỗi thanh lo một vùng, và một thanh cứu chỗ cháy.", "items": sliders(tab, [
                 ("Exposure", "Độ sáng chung của ảnh. +1 là sáng gấp đôi.", "exposure", 1.2, -1.2),
                 ("Contrast", "Khoảng cách sáng tối. Cao thì gắt, thấp thì dịu.", "contrast", 70, -70),
                 ("Highlights", "Vùng sáng: áo trắng, trời, đèn. Kéo xuống để lấy lại chi tiết sắp cháy.", "highlights", -100, 60),
                 ("Shadows", "Vùng tối: mặt trong bóng, tóc, quần sẫm. Kéo lên để thấy rõ hơn.", "shadows", 90, -70),
                 ("Whites", "Điểm sáng nhất. Kéo lên cho ảnh trong, dừng trước khi cháy (phím J để kiểm tra).", "whites", 70, -60),
                 ("Blacks", "Điểm tối nhất. Kéo xuống một chút cho ảnh có chiều sâu.", "blacks", -70, 60)]) + [
                     ("Vùng cháy (AI)", "Dành cho JPG bị cháy: trời trắng xoá, áo trắng bệt, mặt loá đèn flash. AI đoán lại phần sáng và màu đã mất từ xung quanh. "
                                        "Chỗ mất trắng hoàn toàn thì chỉ có lại mảng màu, không có lại vân vải hay nét chữ.", lambda: dt.rows["burn_amt"])]},
            {"title": "Presence: chi tiết và độ đậm màu", "target": lambda: dt.rows["texture"], "also": pv, "prepare": on("Basic"),
             "text": "Năm thanh cho độ nổi và độ rực màu.", "items": sliders(tab, [
                 ("Texture", "Vân nhỏ: vải, tóc, cỏ. Âm thì mịn da.", "texture", 90, -90),
                 ("Clarity", "Độ nổi khối ở vùng trung bình. Ảnh thể thao hợp +10 đến +25, chân dung nên để thấp.", "clarity", 80, -80),
                 ("Dehaze", "Bớt mờ do sương, khói, ngược sáng.", "dehaze", 60, -50),
                 ("Vibrance", "Tăng màu nhạt trước, giữ da khỏi bị cháy màu. Dùng thanh này trước Saturation.", "vibrance", 90, -90),
                 ("Saturation", "Tăng đều mọi màu. Kéo mạnh thì da dễ bị cam.", "saturation", 70, -100)])},
        ]},
        {"title": "Tone Curve", "steps": [
            {"title": "Tone Curve", "target": lambda: panel(dt.panels, "Tone Curve"), "also": pv, "learn": detail,
             "prepare": on("Tone Curve", "ok", lambda: seg(dt.seg_curve, "param")),
             "text": "Đường cong sáng tối: trục ngang là độ sáng gốc, trục dọc là độ sáng mới. Kéo lên là sáng hơn.", "items": sliders(tab, [
                 ("Highlights", "Phần sáng nhất của đường cong.", "pc_highlights", 80, -80), ("Lights", "Phần sáng vừa.", "pc_lights", 70, -70),
                 ("Darks", "Phần tối vừa.", "pc_darks", 70, -70), ("Shadows", "Phần tối nhất.", "pc_shadows", 80, -80)]) + [
                 ("Chia vùng", "Ba con trượt dưới biểu đồ dời ranh giới giữa các vùng trên.", lambda: dt.pcurve),
                 ("Kéo trên ảnh", "Bật nút tròn rồi kéo lên xuống ngay trên ảnh, app tự chỉnh đúng vùng sáng đó.", lambda: dt.b_tat_curve)]},
            {"title": "Point và từng kênh màu", "target": lambda: dt.curve, "also": pv,
             "prepare": on("Tone Curve", "ok", lambda: seg(dt.seg_curve, "curve_rgb")),
             "text": "Chế độ <b>Point</b>: nhấp lên đường để thêm điểm, kéo để uốn, nhấp đúp để xoá điểm. Dáng chữ S nhẹ làm ảnh trong hơn. "
                     "Các nút Đỏ, Lục, Lam uốn riêng từng màu, dùng để tạo tông phim."},
        ]},
        {"title": "Color Mixer: từng màu", "steps": [
            {"title": "Color Mixer", "target": lambda: panel(dt.panels, "Color Mixer"), "also": pv, "learn": "Khớp màu theo ảnh mẫu (Color Mixer)",
             "prepare": on("Color Mixer", "ok", lambda: seg(dt.seg_mixmode, "hsl"), lambda: seg(dt.seg_hsl, "hue")),
             "text": "Chỉnh riêng từng màu. <b>Hue</b> đổi sắc, <b>Saturation</b> đậm nhạt, <b>Luminance</b> sáng tối.", "items": [
                 ("Auto", "Tự kéo da, cỏ, trời về màu tự nhiên bằng các thanh ở đây. Cân bằng trắng giữ nguyên.",
                  lambda: dt.b_mix_auto, lambda: (shot(m, "warm"), dt.auto_mixer())),
                 ("Kéo trên ảnh", "Mỗi mục Hue, Saturation, Luminance có nút tròn riêng. Bấm nút, đặt chuột lên một màu trong ảnh rồi kéo lên xuống, "
                  "app tự tìm đúng thanh màu.", lambda: dt.b_hsl_tat["hue", "hue"]),
                 ("Color", "Cách xem gom ba thanh của một màu vào một chỗ.", lambda: by_text(dt.seg_mixmode, "Color")),
                 ("B&W", "Khi ảnh ở chế độ đen trắng: mỗi thanh quyết định màu đó thành xám sáng hay xám tối.", lambda: by_text(dt.seg_mixmode, "B&W"))]},
            {"title": "Auto trắng da", "target": lambda: dt.b_skin, "also": pv, "learn": "Auto trắng da",
             "prepare": on("Color Mixer", "face", lambda: dt.b_skin.isChecked() or dt.b_skin.click()),
             "text": "AI tìm da của từng người, kéo về đường skin tone trên vectorscope rồi chỉnh thành da trắng hồng. "
                     "Quần áo, sân cỏ, nền và ánh sáng giữ nguyên.", "items": [
                 ("Có sẵn trong FULL AUTO", "FULL AUTO tự bật khối này ở mức 30, kiểu Tự nhiên. Muốn trắng hơn thì kéo Mức hoặc đổi kiểu.", lambda: dt.b_full),
                 ("Tự nhiên, Beauty, Trắng sáng", "<b>Tự nhiên</b> giữ độ đậm của da thật, ảnh sân đêm thì da ấm hơn cho hợp nền đen. <b>Beauty</b> sáng hơn và nhạt hơn, hợp ảnh cưới, chân dung. <b>Trắng sáng</b> rõ nhất.", lambda: dt.seg_skin),
                 *sliders(tab, [("Mức", "Mạnh nhẹ của cả hiệu ứng. 0 là tắt.", "skin_amt", 100, 30), ("Sáng", "Da sáng lên hoặc trầm xuống.", "skin_light", 60, -60),
                                ("Hồng", "Kéo phải thì hồng hơn, kéo trái thì vàng hơn.", "skin_pink", 60, -60), ("Đậm", "Màu da đậm hay nhạt.", "skin_sat", 60, -60)])]},
            {"title": "Hue: đổi sắc", "target": lambda: dt.rows["hue_red"], "also": pv,
             "prepare": on("Color Mixer", "ok", lambda: seg(dt.seg_mixmode, "hsl"), lambda: seg(dt.seg_hsl, "hue")),
             "text": "Dời một màu sang màu cạnh nó.", "items": sliders(tab, [(n, t, f"hue_{k}", 70, -70) for k, n, t in MIX])},
            {"title": "Saturation: đậm nhạt", "target": lambda: dt.rows["sat_red"], "also": pv,
             "prepare": on("Color Mixer", "ok", lambda: seg(dt.seg_mixmode, "hsl"), lambda: seg(dt.seg_hsl, "sat")),
             "text": "Làm một màu rực lên hoặc nhạt đi.", "items": sliders(tab, [(n, t, f"sat_{k}", 80, -90) for k, n, t in MIX])},
            {"title": "Luminance: sáng tối", "target": lambda: dt.rows["lum_red"], "also": pv,
             "prepare": on("Color Mixer", "ok", lambda: seg(dt.seg_mixmode, "hsl"), lambda: seg(dt.seg_hsl, "lum")),
             "text": "Làm một màu sáng hoặc tối đi. Tăng Cam để sáng da, giảm Xanh dương để trời đậm.",
             "items": sliders(tab, [(n, t, f"lum_{k}", 70, -70) for k, n, t in MIX])},
        ]},
        {"title": "Color Grading: phủ màu", "steps": [
            {"title": "Color Grading", "target": lambda: panel(dt.panels, "Color Grading"), "also": pv, "learn": detail,
             "prepare": on("Color Grading", "ok", lambda: seg(dt.seg_cg, "3way")),
             "text": "Phủ màu riêng cho vùng tối, vùng giữa, vùng sáng. Kéo chấm trong vòng: hướng là màu, càng xa tâm càng đậm.", "items": [
                 ("Shadows", "Phủ màu vùng tối. Xanh ngọc rất nhẹ cho cảm giác điện ảnh.", lambda: dt.wheels["shadow"][0],
                  lambda: (shot(m, "ok"), dt.set_value("cg_shadow_h", 200.), dt.set_value("cg_shadow_s", 45.))),
                 ("Midtones", "Phủ màu vùng giữa, ảnh hưởng nhiều tới da. Dùng ít.", lambda: dt.wheels["mid"][0]),
                 ("Highlights", "Phủ màu vùng sáng. Vàng nhẹ cho cảm giác nắng.", lambda: dt.wheels["high"][0],
                  lambda: (shot(m, "ok"), dt.set_value("cg_high_h", 45.), dt.set_value("cg_high_s", 40.)))] + sliders(tab, [
                      ("Blending", "Các vùng hoà vào nhau nhiều hay ít.", "cg_blend", 100, 0),
                      ("Balance", "Nghiêng tác dụng về vùng sáng (phải) hoặc vùng tối (trái).", "cg_balance", 80, -80)])},
        ]},
        {"title": "Detail: làm nét, khử nhiễu, khử nháy đèn", "steps": [
            {"title": "Sharpening: làm nét", "target": lambda: dt.rows["sharp_amount"], "also": pv, "learn": detail,
             "prepare": on("Detail", "ok", lambda: dt.set_zoom(1.0)),
             "text": "Xem ở 100 % mới thấy đúng. App vừa phóng to ảnh cho bạn.", "items": sliders(tab, [
                 ("Amount", "Độ nét. 40 đến 60 là vừa cho JPG.", "sharp_amount", 130, 0),
                 ("Radius", "Bề dày nét. Khoảng 1.0 cho ảnh thường.", "sharp_radius", 3.0, .5),
                 ("Detail", "Nét cả vân nhỏ. Cao thì dễ lộ hạt.", "sharp_detail", 100, 0),
                 ("Masking", "Chỉ làm nét ở cạnh, chừa da và nền phẳng. Chân dung nên để 50 trở lên.", "sharp_masking", 100, 0)])},
            {"title": "Smart Denoise: khử nhiễu và phục hồi nét", "target": lambda: dt.b_smart, "also": pv, "learn": "Smart Denoise",
             "prepare": on("Detail", "noise", lambda: dt.set_zoom(1.0)),
             "text": "Ảnh này chụp ISO 12800 nên nhiều hạt. Smart Denoise giống Denoise của Lightroom, dùng được cho cả JPG lẫn RAW.", "items": [
                 ("Smart Denoise", "Một nút làm hai việc: AI khử nhiễu rồi bù nét lại. Mỗi ảnh được đo và chạy riêng ở nền, bạn cứ chỉnh tiếp. "
                                   "Bấm lần nữa để tắt.", lambda: dt.b_smart, lambda: dt.b_smart.click()),
                 ("Mức khử", "Hoà ảnh gốc với bản đã khử: 100 là khử hết, 30 là giữ lại nhiều hạt cho tự nhiên. Kéo là thấy ngay, không chạy lại AI.",
                  lambda: dt.rows["sd_amt"], slide(tab, "sd_amt", 100, 20)),
                 ("Phục hồi nét", "50 là đúng như AI dựng lại. Thấp hơn thì mềm như ảnh gốc, cao hơn thì cạnh sắc hơn.",
                  lambda: dt.rows["sd_sharp"], slide(tab, "sd_sharp", 100, 0)),
                 ("Vân mịn", "Trả lại hạt mịn của ảnh gốc để da và vải khỏi bệt như sáp. 0 là nhẵn hết, 35 là tự nhiên.",
                  lambda: dt.rows["sd_tex"], slide(tab, "sd_tex", 100, 0)),
                 ("Áp cho cả loạt", "Chọn nhiều ảnh rồi bấm hoặc kéo: mọi ảnh nhận cùng con số, còn việc khử thì chạy riêng cho từng ảnh. "
                                    "Copy, Paste, Sync và preset cũng mang theo thiết lập này.", lambda: [dt.b_smart, dt.b_sync])]},
            {"title": "Smart Deflicker: khử nháy đèn", "target": lambda: [dt.k_flick, dt.l_flick, dt.rows["flicker_amt"]], "also": pv,
             "learn": "Smart Deflicker", "prepare": on("Detail", "flick1", lambda: dt.set_zoom("fit")),
             "text": "Đèn LED, đèn cao áp nháy theo điện lưới làm ảnh có sọc tối, hoặc các tấm trong một loạt lệch sáng, lệch màu.", "items": [
                 ("Tự phát hiện", "App dò ngay khi mở ảnh và so với các tấm chụp cùng loạt. Kết quả hiện ở dòng này.", lambda: dt.l_flick),
                 ("Đều sáng", "Cân sáng trong từng ảnh: chỗ tối vì xa đèn sáng lên, chỗ gần đèn dịu xuống. Ảnh vốn đã đều thì gần như không đổi.",
                  lambda: dt.rows["flicker_even"], slide(tab, "flicker_even", 100, 60)),
                 ("Smart Deflicker", "Tích để khử, áp cho mọi ảnh đang chọn. Ảnh nào không nháy thì app bỏ qua. Khử nháy luôn làm trước khử nhiễu.",
                  lambda: dt.k_flick, lambda: dt.k_flick.click()),
                 ("Khử nháy", "Tự kéo để bù mạnh hoặc nhẹ. 100 là đúng mức đo được, thấp hơn thì giữ lại một phần.", lambda: dt.rows["flicker_amt"]),
                 ("Nút ▾", "Khử cả loạt chụp, dò cả thư mục, hoặc bật tắt việc tự dò.", lambda: dt.b_flick_more)]},
            {"title": "Noise Reduction: khử nhiễu bằng tay", "target": lambda: dt.rows["nr_lum"], "also": pv,
             "prepare": on("Detail", "noise", lambda: dt.set_zoom(1.0)),
             "text": "Dùng khi muốn tự quyết, hoặc khử thêm một chút sau Smart Denoise.", "items": [
                 ("Auto", "Đo nhiễu rồi tự đặt Nhiễu hạt và Nhiễu màu, không đổi độ nét.",
                  lambda: by_text(panel(dt.panels, "Detail"), "Auto"))] + sliders(tab, [
                      ("Nhiễu hạt", "Hạt lấm tấm sáng tối. Cao quá thì da bị bệt.", "nr_lum", 90, 0),
                      ("Nhiễu màu", "Đốm xanh đỏ lốm đốm, nhất là ở vùng tối.", "nr_color", 90, 0)]) + [
                 ("Detail, Contrast, Smoothness", "Cao thì giữ thêm chi tiết nhỏ, thấp thì mịn hơn. Thường để nguyên là được.",
                  lambda: [dt.rows["nr_lum_detail"], dt.rows["nr_lum_contrast"], dt.rows["nr_color_detail"], dt.rows["nr_color_smooth"]])]},
        ]},
        {"title": "Lens và Transform", "steps": [
            {"title": "Lens Corrections", "target": lambda: panel(dt.panels, "Lens"), "also": pv, "learn": detail,
             "prepare": on("Lens Corrections", "ok", lambda: seg(dt.seg_lens, "manual"), lambda: dt.set_zoom("fit")),
             "text": "Sửa méo, viền màu và tối góc do ống kính.", "items": sliders(tab, [
                 ("Distortion", "Méo phồng (góc rộng) hoặc méo lõm (tele).", "lens_distort", 60, -60),
                 ("Purple", "Khử viền tím quanh cạnh tương phản mạnh.", "defringe_purple", 15, 0),
                 ("Green", "Khử viền xanh lá.", "defringe_green", 15, 0),
                 ("Vignetting", "Làm sáng (hoặc tối) bốn góc.", "lens_vig", 80, -80),
                 ("Midpoint", "Phần sửa góc lan vào giữa ảnh tới đâu.", "lens_vig_mid", 100, 0)]) + [
                 ("Khử sắc sai", "Tab Profile: tự khử viền xanh đỏ do ống kính.", lambda: dt.seg_lens)]},
            {"title": "Transform", "target": lambda: panel(dt.panels, "Transform"), "also": pv,
             "prepare": on("Transform", "tilt"), "text": "Nắn phối cảnh: cột nghiêng, sân bị chúi.", "items": [
                 ("Upright", "<b>Auto</b> tự nắn. <b>Level</b> chỉ xoay ngang. <b>Vertical</b> dựng thẳng cột. <b>Full</b> nắn cả hai chiều. "
                             "<b>Guided</b>: bạn tự vẽ 2 đến 4 đường phải thẳng.", lambda: dt.seg_upright, upright("auto"))] + sliders(tab, [
                      ("Vertical", "Ngả ảnh theo chiều dọc.", "tr_vertical", 50, -50), ("Horizontal", "Xoay ảnh theo chiều ngang.", "tr_horizontal", 50, -50),
                      ("Rotate", "Xoay tự do.", "rotate", 6, -6), ("Aspect", "Kéo bẹt hoặc kéo cao.", "tr_aspect", 50, -50),
                      ("Scale", "Phóng to để che góc trống.", "tr_scale", 130, 80), ("X Offset", "Dời ngang.", "tr_x", 25, -25),
                      ("Y Offset", "Dời dọc.", "tr_y", 25, -25)]) + [
                 ("Constrain Crop", "Tự cắt phần góc trống sau khi nắn.", lambda: dt.k_constrain)]},
        ]},
        {"title": "Effects và Calibration", "steps": [
            {"title": "Effects", "target": lambda: panel(dt.panels, "Effects"), "also": pv, "prepare": on("Effects"), "learn": detail,
             "text": "Tối góc và hạt phim, áp sau khi crop.", "items": sliders(tab, [
                 ("Vignette Amount", "Tối góc (trái) kéo mắt vào giữa ảnh, sáng góc (phải).", "vig_amount", -70, 50)]) + [
                 ("Midpoint, Roundness, Feather", "Vùng tối lan vào tới đâu, tròn hay theo khung, mép mềm hay gắt. Có tác dụng khi Amount khác 0.",
                  lambda: [dt.rows["vig_mid"], dt.rows["vig_round"], dt.rows["vig_feather"]]),
                 ("Highlights", "Giữ các chỗ sáng ở góc khỏi bị xám.", lambda: dt.rows["vig_highlights"])] + sliders(tab, [
                     ("Grain Amount", "Hạt phim. Ít hạt giúp che nhiễu còn sót.", "grain_amount", 80, 0)]) + [
                 ("Size, Roughness", "Cỡ hạt và độ đều của hạt.", lambda: [dt.rows["grain_size"], dt.rows["grain_rough"]])]},
            {"title": "Calibration", "target": lambda: panel(dt.panels, "Calibration"), "also": pv, "prepare": on("Calibration"),
             "text": "Đổi ba màu gốc nên ảnh hưởng mọi màu trong ảnh. Hay dùng để tạo tông riêng.", "items": sliders(tab, [
                 ("Shadows Tint", "Bù ám xanh lá hoặc hồng ở vùng tối.", "cal_shadow_tint", 60, -60),
                 ("Red Hue", "Sắc của màu đỏ gốc, đổi da và áo đỏ.", "cal_red_h", 60, -60), ("Red Saturation", "Độ đậm đỏ gốc.", "cal_red_s", 70, -70),
                 ("Green Hue", "Sắc của xanh lá gốc, đổi cỏ và áo vàng.", "cal_green_h", 60, -60), ("Green Saturation", "Độ đậm xanh lá gốc.", "cal_green_s", 70, -70),
                 ("Blue Hue", "Sắc của xanh dương gốc. Kéo trái cho trời ngả ngọc.", "cal_blue_h", 60, -60),
                 ("Blue Saturation", "Tăng nhẹ làm cả ảnh trong và đậm màu.", "cal_blue_s", 70, -70)])},
        ]},
        {"title": "Đồng bộ nhiều ảnh", "steps": [
            {"title": "Áp cho nhiều ảnh", "target": lambda: dt.b_sync.parentWidget(), "hands": False, "learn": "Copy / Paste / Sync (giống LrC)",
             "prepare": lambda: (loupe(), dt.set_tool(None)),
             "text": "Chỉnh một ảnh chuẩn rồi đem sang cả loạt.", "items": [
                 ("Sync", "Chọn một ảnh: lấy thiết lập của ảnh vừa chỉnh gần nhất. Chọn từ hai ảnh: nút thành <b>Quick Sync</b>: tích mục cần chép, app chép từ ảnh bạn chọn trước sang các ảnh chọn sau.",
                  lambda: [dt.b_sync, dt.b_sync_more]),
                 ("Đồng bộ màu", "Trong menu <b>▾</b>, hoặc <b>Ctrl+Alt+M</b>. Chọn cả loạt, mở tấm đã chỉnh ưng ý rồi bấm: app so màu áo, da, cỏ và bù riêng cho từng góc máy. "
                                 "Chọn từ khoảng mười ảnh trở lên thì chính xác nhất.", lambda: dt.b_sync_more),
                 ("Auto Sync", "Bật lên thì mỗi lần kéo thanh, mọi ảnh đang chọn cùng đổi. Nhớ tắt khi xong.", lambda: dt.k_autosync),
                 ("Reset", "Xoá hết chỉnh sửa của các ảnh đang chọn (<b>Ctrl+Shift+R</b>).", lambda: dt.b_reset)]},
        ]},
        {"title": "Menu, Quick Collection, chụp nối máy", "steps": [
            {"title": "Menu của Develop", "target": lambda: m.menuBar(), "hands": False, "learn": "Menu của Develop",
             "text": "Ở Develop, thanh menu đổi sang bộ riêng xếp như Lightroom Classic: File, Edit, Develop, Photo, Settings, Tools, View, Window, Help. "
                     "Lệnh nào có phím tắt thì ghi ngay bên cạnh."},
            {"title": "Quick Collection", "target": lambda: dt.film, "hands": False, "learn": "Quick Collection và bộ sưu tập",
             "text": "Gom tạm vài ảnh mà không đụng tới cờ và sao. Phím <b>B</b> đưa ảnh vào hoặc lấy ra, <b>Ctrl+B</b> chỉ hiện các ảnh đó, "
                     "<b>Ctrl+Alt+B</b> lưu lại thành bộ sưu tập có tên."},
            {"title": "Chụp nối máy (Tethered Capture)", "target": lambda: m.menuBar(), "hands": False, "learn": "Chụp nối máy (Tethered Capture)",
             "text": "<b>Ctrl+T</b> bắt đầu một buổi chụp: ảnh từ máy ảnh về tới đâu hiện ngay trong Develop tới đó, tự áp preset hoặc giống ảnh chụp trước. "
                     "Cần phần mềm của hãng máy ảnh, hoặc máy ảnh có Wi-Fi gửi thẳng vào app. App không bấm máy thay bạn."},
        ]},
    ]
