"""Nội dung hướng dẫn trực quan cho người mới (mỗi module một "tour"). Chỉ giới thiệu tính năng chính;
phần chuyên sâu để ở "Tìm hiểu thêm" (mở đúng mục trong HUONG_DAN.md)."""
from __future__ import annotations

from autoedit import LITE
from autoedit.ui import tabs

TAB_DOES = {"culling": "lọc ảnh", "develop": "chỉnh màu", "edit": "ghép thiết kế (PSD)", "retouch": "da mặt", "export": "xuất ảnh"}


def _panel(group, title):
    for p in group or []:
        if p.title.text().replace("▾", "").replace("▸", "").strip().startswith(title):
            return p
    return None


def _expand(p):
    if p is not None and hasattr(p, "set_expanded"):
        p.set_expanded(True)


def _qsec(m, key):
    """Mở panel Thao tác nhanh + mục con `key` (không lưu trạng thái)."""
    _expand(m.lp_quick)
    m.quick_secs[key][2](True, save=False)


def _qbox(m, key):
    """Mục con `key` của Thao tác nhanh. Chỉ tra, không mở panel: thẻ mô tả khi rê chuột cũng gọi các "target"."""
    return m.quick_secs[key][1]


def culling(m):
    return [
        {"target": None, "title": "Chào mừng đến CES Studio 👋",
         "text": "Phần mềm lọc, chỉnh và xuất ảnh sự kiện của <b>Ban điều hành Thể thao Nhân văn CES</b>.<br>"
                 "Hướng dẫn này giới thiệu nhanh các công cụ chính (khoảng 1 phút). Bấm <b>Tiếp</b> hoặc phím →, "
                 "<b>Esc</b> để bỏ qua.",
         "learn": "Quy trình làm việc"},
        {"target": lambda: m.header, "title": f"{len(tabs.SHOWN)} tab",
         "text": " · ".join(f"<b>{tabs.NAMES[k]}</b> {TAB_DOES[k]}" for k in tabs.SHOWN) + ".<br>Chuyển nhanh: phím <b>G</b> / <b>D</b> hoặc "
                 f"<b>Ctrl+Alt+1…{len(tabs.SHOWN)}</b>." + (" Bản Lite chạy từ USB nên không có Retouch." if LITE else ""),
         "learn": "Giao diện Culling (tối"},
        {"target": lambda: _qbox(m, "import"), "prepare": lambda: _qsec(m, "import"), "title": "Nhập ảnh",
         "text": "<b>Mở thư mục</b> ảnh có sẵn trên máy. <b>Ingest</b> chép từ thẻ nhớ hoặc máy chủ FTP, cắm thẻ là cửa sổ tự mở. Đang chụp thì bật <b>Live Ingest</b> "
                 "hoặc <b>Máy ảnh gửi ảnh vào app</b> để ảnh mới tự hiện vào lưới.",
         "learn": "Ingest (chép ảnh từ thẻ nhớ)"},
        {"target": lambda: m.view, "title": "Lưới ảnh",
         "text": "Chọn ảnh rồi bấm <b>T</b> để Tag (giữ), <b>X</b> để loại, <b>1–5</b> chấm sao. "
                 "<b>Space</b> hoặc nhấp đúp để xem ảnh lớn, <b>←</b> <b>→</b> chuyển ảnh.",
         "learn": "Lọc ảnh thủ công: phím tắt"},
        {"target": lambda: m.rc_filter, "title": "Thanh lọc",
         "text": "Chỉ hiện ảnh theo sao, nhãn màu hoặc cờ (⚑ Tag, ✕ loại). Bấm nhiều chip để lọc kết hợp.",
         "learn": "Lọc ảnh thủ công: phím tắt"},
        {"target": lambda: m.preview, "title": "Ô xem trước",
         "text": "Xem ảnh đang chọn. <b>C</b> để crop, <b>E</b> xem bản đã chỉnh, <b>Z</b> phóng 100 % kiểm tra nét.",
         "learn": "Cửa sổ xem ảnh lớn (Space)"},
        {"target": lambda: m.lp_cull, "prepare": lambda: _expand(m.lp_cull), "title": "Lọc hỗ trợ bằng AI",
         "text": "AI chấm độ nét chủ thể, khuôn mặt, mắt nhắm và gom ảnh trùng thành stack. Chọn tiêu chí rồi "
                 "bấm <b>Chạy lọc</b>: ảnh không đạt được đánh dấu loại (vẫn xem lại được).",
         "learn": "Panel Lọc hỗ trợ (Assisted Culling) ở cột trái"},
        {"target": lambda: m.lp_qd, "prepare": lambda: _expand(m.lp_qd), "title": "Quick Develop",
         "text": "Chỉnh nhanh nhiều ảnh mà không vào Develop: <b>AI Auto</b> tự cân bằng sáng, <b>Color Mixer Auto</b> tự cân màu, preset, cân bằng "
                 "trắng. Tích <b>Tự áp preset</b> hoặc <b>Tự AI Auto Tone</b> để ảnh Live Ingest được chỉnh ngay khi vào.",
         "learn": "AI Auto Tone (Develop → Basic, Ctrl+U)"},
        {"target": lambda: m.quick_dev.b_full, "prepare": lambda: _expand(m.lp_qd), "title": "FULL AUTO",
         "text": "Chọn ảnh rồi bấm một lần: app khử nháy đèn nếu có, AI Auto Tone, cân màu ở Color Mixer, làm màu da trắng hồng, và khử nhiễu nếu ảnh có nhiễu. "
                 "Thông số AI đo riêng từng ảnh. App <b>không tự xuất</b>, bạn xem lại rồi mới xuất.",
         "learn": "FULL AUTO"},
        {"target": lambda: m.quick_dev.smart, "prepare": lambda: _expand(m.lp_qd), "title": "Khử nhiễu cả loạt",
         "text": "Chọn các ảnh ISO cao rồi bấm <b>Smart Denoise</b>: AI khử nhiễu và bù nét lại cho từng ảnh, ánh sáng giữ nguyên. "
                 "Kéo thanh ở tấm đầu, cả loạt nhận theo. Tích <b>Smart Deflicker</b> nếu ảnh bị nháy đèn LED.",
         "learn": "Smart Denoise"},
        {"target": lambda: _qbox(m, "export"), "prepare": lambda: _qsec(m, "export"), "title": "Xuất & gửi",
         "text": "<b>Ctrl+Shift+E</b> xuất ngay theo thiết lập lần trước, tab <b>Export</b> để đặt chi tiết "
                 "(cỡ ảnh, tên file, watermark). Có upload <b>FTP</b> tự động.",
         "learn": "Tab Export"},
        {"target": lambda: m.header.activity, "title": "Tiến trình",
         "text": "Khi đang phân tích, xuất hoặc upload, góc này hiện thanh tiến trình; bấm <b>✕</b> để huỷ.",
         "learn": "Thanh Activity (góc trên trái"},
        {"target": lambda: getattr(m.header, "b_help", None), "title": "Xem lại hướng dẫn",
         "text": "Bấm <b>?</b> bất cứ lúc nào để xem lại hướng dẫn của module đang mở, hoặc <b>F1</b> để mở sách "
                 "hướng dẫn đầy đủ. <b>Rê chuột lên một công cụ rồi để yên</b> để xem nó làm gì. Muốn học kỹ từng công cụ trên ảnh demo, bấm <b>🎓 Learn</b> ở đầu cột trái.",
         "learn": "Có gì mới trong bản này"},
    ]


def develop(m):
    dt = m.develop_tab
    basic = lambda: _panel(dt.panels, "Basic")
    return [
        {"target": lambda: dt.preview, "title": "Develop: chỉnh màu",
         "text": "Ảnh đang chỉnh. Nhấp chuột để phóng to đúng chỗ, nhấp lần nữa để về vừa khung. "
                 "Phím <b>\\</b> xem ảnh trước / sau khi chỉnh.",
         "learn": "Phóng to bằng chuột (giống LrC)"},
        {"target": lambda: dt.film, "title": "Filmstrip",
         "text": "Chọn ảnh để chỉnh. Chọn nhiều ảnh rồi bấm <b>Sync</b> để áp cùng thông số.",
         "learn": "Copy / Paste / Sync (giống LrC)"},
        {"target": lambda: _panel(dt.left_panels, "Presets"),
         "prepare": lambda: _expand(_panel(dt.left_panels, "Presets")), "title": "Presets",
         "text": "Bộ màu có sẵn (bóng đá đêm, chân dung, đen trắng…) và preset của bạn: nhấp một lần là áp. "
                 "Nút <b>Nhập</b> đọc preset Lightroom, mục <b>Get more</b> tải thêm bộ miễn phí.",
         "learn": "Panel trái"},
        {"target": lambda: dt.hist, "title": "Histogram",
         "text": "Phân bố sáng tối của ảnh. Kéo ngang trên biểu đồ để chỉnh vùng tối / sáng; tam giác ở góc báo "
                 "vùng cháy sáng hoặc bệt đen. Bên dưới là <b>Vectorscope</b>: xem ảnh ám màu gì, da có đúng màu không.",
         "learn": "Histogram"},
        {"target": lambda: dt.tool_btns["crop"].parentWidget(), "title": "Công cụ",
         "text": "<b>Crop</b> (R) cắt & xoay thẳng · <b>Spot</b> (Q) xoá đốm · mắt đỏ · <b>Masking</b> (Shift+W) "
                 "AI chọn sẵn chủ thể hoặc nền để chỉnh màu, ánh sáng riêng từng phần, kèm trang <b>Nắn dáng</b> để bóp mặt, chỉnh form người.",
         "learn": "Công cụ (dải ngay dưới histogram)"},
        {"target": lambda: dt.b_full, "title": "FULL AUTO",
         "text": "Khử nháy, AI Auto Tone, Color Mixer, màu da, khử nhiễu trong một lần bấm, cho ảnh đang mở hoặc các ảnh đang chọn ở Filmstrip. "
                 "Sau đó các thanh bên dưới vẫn chỉnh tay được.",
         "learn": "FULL AUTO"},
        {"target": basic, "prepare": lambda: _expand(basic()), "title": "Panel Basic",
         "text": "Cân bằng trắng (Temp, Tint) và 6 thanh sáng tối: Exposure, Contrast, Highlights, Shadows, "
                 "Whites, Blacks. Nhấp đúp tên thanh để về 0, giữ Shift khi kéo để chỉnh nhẹ.",
         "learn": "Các panel chỉnh"},
        {"target": lambda: dt.b_ai_tone.parentWidget(), "prepare": lambda: _expand(basic()),
         "title": "AI Auto Tone",
         "text": "1 click (<b>Ctrl+U</b>): AI đo sáng theo da người, không để nền làm lệch, và tự đặt các thanh sáng tối theo "
                 "phong cách CES. <b>Kéo lại thanh theo ý bạn</b>: AI ghi nhớ và lần sau làm giống bạn hơn "
                 "(nút <b>⋯</b> để xem phong cách đã học).",
         "learn": "AI Auto Tone (Develop → Basic, Ctrl+U)"},
        {"target": lambda: _panel(dt.panels, "Color Mixer"), "prepare": lambda: _expand(_panel(dt.panels, "Color Mixer")),
         "title": "Color Mixer",
         "text": "Chỉnh từng dải màu (cỏ, da, trời…). Nút <b>Auto</b> tự cân màu tự nhiên. <b>Auto trắng da</b> chỉ chỉnh da người, "
                 "màu xung quanh giữ nguyên. Có khớp màu theo ảnh mẫu.",
         "learn": "Khớp màu theo ảnh mẫu (Color Mixer)"},
        {"target": lambda: _panel(dt.panels, "Detail"), "prepare": lambda: _expand(_panel(dt.panels, "Detail")),
         "title": "Detail: nét, nhiễu, nháy đèn",
         "text": "<b>Smart Denoise</b>: một nút làm hai việc, AI khử nhiễu rồi bù nét lại, chỉnh bằng hai thanh ngay dưới. "
                 "<b>Smart Deflicker</b>: tích để khử sọc và lệch sáng do đèn LED. Copy, Sync được sang cả loạt.",
         "learn": "Smart Denoise"},
        {"target": lambda: dt.b_sync.parentWidget(), "title": "Sync & Reset",
         "text": "<b>Sync</b> áp thông số ảnh này cho các ảnh đang chọn, <b>Reset</b> xoá mọi chỉnh. "
                 "Bật công tắc Auto Sync để mỗi thay đổi áp luôn cho cả nhóm.",
         "learn": "Copy / Paste / Sync (giống LrC)"},
    ]


def edit(m):
    em = m.edit_module
    return [
        {"target": lambda: em.toolbar, "title": "Edit: hộp công cụ",
         "text": "<b>V</b> di chuyển, <b>B</b> cọ, <b>T</b> chữ, <b>U</b> hình. Nút có tam giác nhỏ là một nhóm: "
                 "nhấn giữ để mở, hoặc <b>Shift + phím</b> để đổi vòng.",
         "learn": "Công cụ (phím tắt như Photoshop)"},
        {"target": lambda: em.toolbar.btns["object"], "title": "Chọn vùng",
         "text": "<b>W</b>: khoanh một khung quanh vật, phần mềm tự ôm sát. Đang có vùng chọn thì cọ, bộ lọc, chỉnh màu chỉ tác "
                 "dụng trong vùng đó. <b>Ctrl+D</b> để bỏ chọn.",
         "learn": "Chọn vùng"},
        {"target": lambda: em.toolbar.btns["spot"], "title": "Xoá vật thừa",
         "text": "<b>J</b>: quét lên đốm, dây điện, rác trên sân là biến mất. <b>S</b> (Alt+bấm lấy mẫu) để chép chỗ khác đè lên. "
                 "Nét sửa nằm ở lớp riêng, ảnh gốc giữ nguyên.",
         "learn": "Sửa ảnh (xoá vật, vá, chép)"},
        {"target": lambda: em.opts, "title": "Thanh tuỳ chọn",
         "text": "Tuỳ chọn của công cụ đang chọn: cỡ / độ cứng cọ, font chữ, kiểu chọn vùng…",
         "learn": "Công cụ (phím tắt như Photoshop)"},
        {"target": lambda: em.canvas, "title": "Vùng làm việc",
         "text": "<b>Ctrl + lăn chuột</b> phóng to tại con trỏ, lăn chuột để cuộn, giữ <b>Space</b> để kéo. "
                 "<b>Alt + kéo chuột phải</b> đổi cỡ cọ.",
         "learn": "Công cụ (phím tắt như Photoshop)"},
        {"target": lambda: em.taskbar, "title": "Thanh thao tác nhanh",
         "text": "Các việc hay làm ngay dưới ảnh: <b>Xoá nền</b>, <b>Tách người</b> (người đè lên chữ), chỉnh màu "
                 "lớp, hiệu ứng.",
         "learn": "Thanh thao tác nhanh (dưới ảnh)"},
        {"target": lambda: em.layers, "title": "Layers",
         "text": "Các lớp của thiết kế. Lớp <b>Ảnh (Develop)</b> là ảnh đã chỉnh, luôn tự cập nhật. "
                 "Kéo để sắp xếp, mắt để ẩn / hiện, <b>Ctrl+bấm</b> để chọn nhiều lớp.",
         "learn": "Panel Layers và Properties"},
        {"target": lambda: em.layers.foot["adjust"], "title": "Lớp chỉnh màu",
         "text": "Thêm Curves, Levels, Hue/Saturation… thành một lớp riêng: chỉnh lại hoặc tắt lúc nào cũng được, tô đen lên "
                 "mask để chừa chỗ không muốn đổi.",
         "learn": "Lớp chỉnh màu và lớp tô"},
        {"target": lambda: em.props, "title": "Properties",
         "text": "Vị trí, cỡ, góc xoay, nội dung chữ, hoặc các thanh kéo của lớp chỉnh màu đang chọn.",
         "learn": "Panel Layers và Properties"},
        {"target": lambda: em.menubar, "title": "Menu, tìm lệnh, mở PSD",
         "text": "Không nhớ lệnh nằm đâu? Bấm <b>Ctrl+F</b> rồi gõ tên. <b>Ctrl+O</b> mở file PSD của ban thiết kế; thiết kế tự lưu "
                 "theo từng ảnh và được ghép khi xuất JPG.",
         "learn": "Tìm lệnh và đổi phím tắt"},
    ]


def retouch(m):
    t = m.retouch_tab.ensure()
    return [{"target": lambda: t.pre_btns[0].parentWidget(), "title": "Retouch chân dung",
             "text": "App tự tìm khuôn mặt và vùng da. Bấm một mức gợi ý (<b>Tự nhiên</b> nhẹ tay nhất), áp cho mọi ảnh đang chọn.",
             "learn": "Tab Retouch"},
            {"target": lambda: t.panels[0], "title": "Heal", "text": "Xoá mụn, đốm đỏ nhỏ. Lỗ chân lông và nếp nhăn được giữ; "
             "nốt ruồi cũng giữ nếu để tích <b>Giữ nốt ruồi</b>.", "learn": "Tab Retouch"},
            {"target": lambda: t.panels[1], "title": "Dodge & Burn", "text": "San mảng sáng tối loang lổ và màu da không đều, "
             "vân da vẫn nguyên.", "learn": "Tab Retouch"},
            {"target": lambda: t.panels[2], "title": "Portrait Volumes", "text": "Tăng khối sáng tối để khuôn mặt nổi hơn. "
             "Phím <b>\\</b> xem ảnh trước khi retouch, <b>O</b> hiện vùng da.", "learn": "Tab Retouch"},
            {"target": lambda: t.panels[3], "title": "Làm trắng răng", "text": "AI tìm răng của từng người đang cười, bớt ngả vàng và làm sáng. "
             "Mức 30 đến 60 là tự nhiên.", "learn": "Tab Retouch"}]


def export(m):
    t = m.export_tab.ensure()
    return [
        {"target": lambda: t.c_scope.parentWidget(), "title": "Export: chọn ảnh và preset",
         "text": "Chọn nhóm ảnh sẽ xuất. Nhấp một <b>preset</b> để nạp thiết lập; <b>tích</b> nhiều preset để xuất một lượt nhiều bản, "
                 "ví dụ bản web và bản cỡ gốc.",
         "learn": "Tab Export"},
        {"target": lambda: t.sc, "title": "Thiết lập xuất",
         "text": "Nơi lưu, tên file, định dạng, cỡ, làm nét, retouch, watermark, metadata, việc cần làm sau khi xuất. "
                 "Nhấp tiêu đề để thu gọn. Mọi thay đổi <b>tự lưu</b>, Ctrl+Shift+E ở tab khác dùng đúng thiết lập này.",
         "learn": "Tab Export"},
        {"target": lambda: t.view, "title": "Xem trước file xuất",
         "text": "Ảnh đúng như khi xuất: crop, màu, watermark. <b>Nhấp</b> vào ảnh để xem ở 100 % sau khi nén.",
         "learn": "Tab Export"},
        {"target": lambda: t.b_go.parentWidget(), "title": "Xuất",
         "text": "Bấm nút xanh để xuất. Phía trên có tên file, kích thước, dung lượng ước tính và chỗ trống của ổ đĩa.",
         "learn": "Tab Export"},
    ]


STEPS = {"culling": culling, "develop": develop, "edit": edit, "retouch": retouch, "export": export}
