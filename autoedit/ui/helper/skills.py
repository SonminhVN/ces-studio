"""Những việc trợ lý biết. Mỗi việc: tên, các cách người dùng hay hỏi, câu trả lời, nút cần chỉ, và cách làm thay (acts.py).

ask: mẫu câu, {a|b} là chọn một trong các chữ. Không cần viết đủ kiểu "làm sao để...", "... ở đâu": tools/day_tro_ly.py tự ghép thêm.
at: (tab, hàm chuẩn bị, hàm trả về widget cần làm sáng). do: hàm trong acts.py, None là chỉ hướng dẫn chứ không làm thay được.
order: câu chỉ có tên (vd "full auto") cũng coi là lệnh."""
from __future__ import annotations

from dataclasses import dataclass, field

from autoedit.ui.common.tours import _expand, _panel, _qbox, _qsec
from autoedit.ui.helper import acts


@dataclass
class Skill:
    key: str
    name: str
    ask: tuple
    text: str
    at: tuple | None = None
    do: object = None
    learn: str = ""
    order: bool = False
    args: dict = field(default_factory=dict)


def _dev(title, target=None):
    """Một panel bên phải của Develop."""
    def panel(m):
        return _panel(m.develop_tab.panels, title)
    return "develop", lambda m: _expand(panel(m)), (lambda m: target(m.develop_tab)) if target else panel


def _tool(name):
    return "develop", lambda m: m.develop_tab.set_tool(name) if m.develop_tab.item else None, lambda m: m.develop_tab.drawer


def _quick(sec, act=None):
    """Mục của Thao tác nhanh (cột trái Culling)."""
    def button(m):
        from autoedit.ui.common.shell import ActionButton
        box = _qbox(m, sec)
        return next((b for b in box.findChildren(ActionButton) if b.action is m.acts[act]), box) if act else box
    return "culling", lambda m: _qsec(m, sec), button


def _cull(target):
    return "culling", lambda m: m.show_cull_panel(), lambda m: target(m.cull_panel)


def _qd(target):
    return "culling", lambda m: _expand(m.lp_qd), lambda m: target(m.quick_dev)


def _export(sec):
    def prepare(m):
        f = m.export_tab.ensure().form
        for k, s in f.sec.items():
            s.set_expanded(k == sec)
    return "export", prepare, lambda m: m.export_tab.ensure().form.sec[sec]


def _grid(target):
    return "culling", None, target


CULL, DEV, FULL = "Panel Lọc hỗ trợ (Assisted Culling) ở cột trái", "Các panel chỉnh", "FULL AUTO"
SKILLS = [
    # ------------------------------------------------------------ đưa ảnh vào
    Skill("open", "Mở thư mục ảnh", ("mở {thư mục|folder|album} {ảnh|}", "{thêm|đưa|nạp|import|nhập} ảnh vào {app|phần mềm}", "mở ảnh", "chọn thư mục làm việc"),
          "Bấm <b>Mở thư mục làm việc</b> hoặc <b>Ctrl+O</b>, chọn thư mục có ảnh JPG hay RAW. App nhớ cờ, sao, chỉnh màu của từng thư mục.",
          _quick("import", "open"), acts.press("open"), "Quy trình làm việc"),
    Skill("ingest", "Chép ảnh từ thẻ nhớ (Ingest)", ("{chép|copy|đổ|lấy|nhập} ảnh từ {thẻ nhớ|thẻ|máy ảnh|usb}", "ingest", "đổ thẻ", "cắm thẻ nhớ vào thì làm gì"),
          "<b>Ingest</b> (<b>Ctrl+G</b>) chép ảnh từ thẻ nhớ, thư mục khác hoặc máy chủ FTP vào máy: chia thư mục theo ngày, đổi tên, điền caption. Cắm thẻ là cửa sổ tự mở.",
          _quick("import", "ingest"), acts.press("ingest"), "Ingest (chép ảnh từ thẻ nhớ)", order=True),
    Skill("live", "Live Ingest", ("live ingest", "{bật|chạy|mở} live ingest", "tắt live ingest", "{tự|tự động} {hiện|nhận|nhập} ảnh {mới|vừa chụp}", "theo dõi thư mục ảnh mới", "vừa chụp vừa nhận ảnh"),
          "<b>Live Ingest</b> (<b>Ctrl+Alt+G</b>) theo dõi thư mục: máy ảnh gửi ảnh vào là ảnh hiện lên lưới, kèm preset, FULL AUTO nếu bạn đã tích.",
          _quick("import", "live"), acts.live, "Các tính năng dùng khi nhận và lọc ảnh", order=True),
    Skill("cam_ftp", "Máy ảnh gửi ảnh qua Wi-Fi", ("máy ảnh {gửi|truyền|bắn} ảnh {qua wifi|không dây|thẳng vào máy tính|vào app}", "kết nối máy ảnh {với|vào} {app|máy tính} {qua wifi|}", "truyền ảnh không dây",
                                                 "nhập ip ftp vào máy ảnh"),
          "Bấm <b>Máy ảnh gửi ảnh vào app</b>: app hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để bạn nhập vào mục FTP của máy ảnh. Hai máy cùng một mạng là chụp xong ảnh vào thẳng lưới.",
          _quick("import", "cam_ftp"), acts.press("cam_ftp"), "Máy ảnh gửi ảnh thẳng vào app"),
    Skill("ftp_get", "Nhận ảnh từ máy chủ FTP", ("{tải|nhận|lấy} ảnh từ {ftp|máy chủ|server}", "kết nối {ftp|server} để {nhận|tải} ảnh"),
          "Bấm <b>Nhận ảnh từ máy chủ FTP</b>, điền máy chủ và chọn thư mục. Ảnh mới trên đó tự tải về suốt buổi chụp, app không xoá gì trên máy chủ.",
          _quick("import", "ftp_get"), acts.press("ftp_get"), "Nhận ảnh từ máy chủ FTP"),
    Skill("tether", "Chụp nối dây (Tethered)", ("chụp {nối dây|nối máy|tether|cắm dây}", "tethered capture", "cắm cáp máy ảnh chụp thẳng vào máy tính"),
          "Ở Develop: menu <b>File → Tethered Capture → Bắt đầu</b>. Ảnh chụp ra hiện ngay và nhận luôn preset bạn chọn.", None, acts.call("start_tether", "Đã mở cửa sổ Tethered Capture."),
          "Chụp nối máy (Tethered Capture)"),
    Skill("raw", "Ảnh RAW", ("{mở|đọc|xử lý|chỉnh} được {ảnh|file} raw", "app {hỗ trợ|đọc} {arw|cr3|nef|dng|raf|raw} không", "ảnh raw"),
          "App đọc được RAW của mọi hãng (Sony, Canon, Nikon, Fujifilm, DNG...). Xem và lọc dùng JPG có sẵn trong file cho nhẹ, chỉnh màu và xuất thì giải mã RAW thật. File gốc không bao giờ bị sửa.",
          None, None, "Ảnh RAW"),
    # ------------------------------------------------------------ lọc ảnh
    Skill("cull", "Chạy lọc ảnh", ("lọc ảnh", "{chạy|bấm} lọc", "{loại|bỏ|lọc} {ảnh xấu|ảnh hỏng|ảnh lỗi}", "{chọn|lựa} ảnh đẹp giúp {tôi|mình}", "phân tích ảnh", "culling"),
          "Mở <b>Lọc hỗ trợ</b> ở cột trái Culling, tích tiêu chí muốn dùng rồi bấm <b>Chạy lọc</b>. Ảnh không đạt chỉ bị đánh dấu loại, không bị xoá; bấm <b>Bỏ dấu</b> để làm lại.",
          _cull(lambda c: c.runbar), acts.cull(), CULL),
    Skill("cull_blur", "Loại ảnh mờ", ("{loại|bỏ|lọc} ảnh {mờ|nhoè|rung|out nét|mất nét|không nét}", "chủ thể mờ", "lọc theo độ nét", "đo {nét|độ nét} {thế nào|}", "ngưỡng nét"),
          "Tích <b>Chủ thể mờ</b> rồi bấm <b>Chạy lọc</b>. App đo từng mép trên đầu và thân người chính, không tính nền. Ngưỡng 30 là vừa, kéo lên 40 tới 50 nếu muốn khắt khe hơn.",
          _cull(lambda c: c.rows["subjblur"][0]), acts.cull("subjblur"), CULL),
    Skill("cull_cut", "Loại ảnh cắt đầu, cắt chân", ("{loại|bỏ|lọc} ảnh {cắt đầu|cắt chân|cụt chân|mất đầu|mất chân}", "ảnh {bị|} cắt {đầu|chân|người}", "chủ thể {trọn|toàn vẹn} trong khung", "người bị cắt ở mép"),
          "Tích <b>Chủ thể bị cắt đầu, cắt chân</b> rồi bấm <b>Chạy lọc</b>: ảnh mà người chính bị mép khung cắt sẽ bị loại. Chụp chân dung, nửa người thì bỏ tích.",
          _cull(lambda c: c.k_whole), acts.cull("whole"), CULL),
    Skill("cull_eyes", "Ảnh nhắm mắt", ("{loại|bỏ|lọc} ảnh {nhắm mắt|chớp mắt|lim dim}", "xét mắt nhắm", "tắt xét mắt"),
          "Ô <b>Xét mắt nhắm (AI)</b>: trong loạt ảnh nét ngang nhau, tấm chớp mắt bị xếp sau. Muốn loại hẳn thì tích thêm <b>Loại theo ngưỡng mắt</b>. Tắt khi chụp cảnh ăn mừng, cảm xúc.",
          _cull(lambda c: c.k_eyes), acts.cull("eyes"), CULL),
    Skill("cull_dup", "Gom ảnh trùng", ("{gom|gộp|loại|lọc} ảnh {trùng|giống nhau|lặp}", "ảnh trùng", "stack ảnh", "chọn ảnh đẹp nhất trong loạt {chụp|burst}"),
          "Tích <b>Ảnh trùng</b> rồi <b>Chạy lọc</b>: loạt chụp giống nhau gom thành một stack, tấm nét nhất đứng đầu. Bấm nhãn ⧉ hoặc phím <b>S</b> để mở stack.",
          _cull(lambda c: c.k_dup), acts.cull("dup"), CULL),
    Skill("cull_face", "Ảnh không có mặt", ("{loại|bỏ|lọc} ảnh {không có mặt|không thấy mặt|quay lưng}",),
          "Tích <b>Không có mặt người</b> rồi bấm <b>Chạy lọc</b>.", _cull(lambda c: c.k_face), acts.cull("face"), CULL),
    Skill("players", "Chọn ảnh theo cầu thủ", ("{nhận dạng|nhận diện|tìm|gom|lọc} {cầu thủ|vận động viên}", "{chọn|lấy|lọc} # ảnh {cầu thủ|đẹp nhất}", "chọn # ảnh {đẹp|} chia đều cho {cầu thủ|mọi người}",
                                               "mỗi cầu thủ một stack", "{chỉ lấy|giữ} # ảnh"),
          "Tích <b>Nhận dạng cầu thủ</b> rồi <b>Chạy lọc</b>: ảnh của mỗi người gom thành một stack. Ở <b>Chỉ lấy</b>, đặt số ảnh muốn giữ, app chọn ảnh đẹp nhất chia đều cho mọi người.",
          _cull(lambda c: c.k_players), acts.players, "Nhận dạng cầu thủ"),
    Skill("moments", "Lọc theo khoảnh khắc", ("{lọc|chọn|tìm|lấy|xem} {khoảnh khắc|khoảnh khắc đẹp|pha bóng đẹp|pha bóng}", "{ưu tiên|lọc theo} khoảnh khắc", "{chọn|lấy|lọc} # {khoảnh khắc|pha bóng} {đẹp|}",
                                               "{lọc|tìm|xem|chỉ hiện|cho xem} ảnh {tranh bóng|thủ môn|ăn mừng|khán giả|đội hình|có bóng|sút bóng|bên lề}", "ảnh nào {ăn mừng|tranh bóng|là thủ môn}",
                                               "chọn # ảnh đủ cảnh {cho album|làm album|}", "{phân loại|chia loại} {cảnh|khoảnh khắc}", "AI nhận khoảnh khắc {thế nào|}", "bỏ ảnh {khán giả|không có bóng}"),
          "Tích <b>Ưu tiên khoảnh khắc đẹp</b> ở mục Khoảnh khắc rồi <b>Chạy lọc</b>: AI nhận từng ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, bên lề hay khán giả. Bấm số ảnh bên phải mỗi loại để chỉ xem loại đó, bỏ tích loại không cần, đặt <b>Chỉ lấy</b> để app chọn giúp một bộ đủ cảnh.",
          _cull(lambda c: c.k_moment), acts.moment, "Khoảnh khắc"),
    Skill("cull_clear", "Bỏ dấu loại", ("bỏ {dấu|đánh dấu} loại", "{lấy lại|khôi phục} ảnh bị loại", "xoá kết quả lọc", "lọc lại từ đầu"),
          "Bấm <b>Bỏ dấu</b> cạnh nút Chạy lọc: mọi dấu loại tự động được xoá. Dấu loại bạn tự bấm (X) vẫn giữ.", _cull(lambda c: c.b_clear), acts.cull_clear, CULL),
    Skill("tag", "Tag ảnh", ("tag ảnh {này|}", "{gắn|đánh} {tag|cờ} {cho ảnh|}", "bỏ tag", "đánh dấu ảnh {giữ lại|chọn}"),
          "Chọn ảnh rồi bấm <b>T</b> để gắn cờ, bấm lần nữa để bỏ. <b>Xuất tất cả ảnh đã Tag</b> xuất đúng những ảnh này.", _grid(lambda m: m.view), acts.tag, "Lọc ảnh thủ công: phím tắt"),
    Skill("reject", "Loại ảnh bằng tay", ("loại ảnh này", "đánh dấu loại {ảnh này|}", "bỏ ảnh này"),
          "Chọn ảnh rồi bấm <b>X</b>. Ảnh mờ đi nhưng vẫn còn trên đĩa, bấm X lần nữa để lấy lại.", _grid(lambda m: m.view), acts.reject, "Lọc ảnh thủ công: phím tắt"),
    Skill("stars", "Chấm sao", ("{chấm|đánh|cho} # sao", "xếp hạng ảnh", "{chấm|đánh} sao {cho ảnh|}"),
          "Chọn ảnh rồi bấm phím <b>1</b> tới <b>5</b>, phím <b>0</b> để xoá sao.", _grid(lambda m: m.view), acts.stars, "Lọc ảnh thủ công: phím tắt"),
    Skill("label", "Nhãn màu", ("{gắn|đánh} nhãn {màu|} {đỏ|vàng|xanh|tím|}", "nhãn màu", "chia nhóm ảnh bằng màu"),
          "Phím <b>6 7 8 9</b>: đỏ, vàng, xanh lá, xanh dương. Phím <b>`</b> xoá nhãn.", _grid(lambda m: m.view), acts.label, "Lọc ảnh thủ công: phím tắt"),
    Skill("select", "Chọn ảnh", ("chọn {tất cả|hết} ảnh", "chọn {các|những|} ảnh đã tag", "chọn ảnh # sao", "bỏ chọn", "đảo vùng chọn", "chọn nhiều ảnh"),
          "<b>Ctrl+A</b> chọn hết; giữ <b>Ctrl</b> hoặc <b>Shift</b> khi bấm để chọn nhiều ảnh. Menu <b>Edit</b> có Chọn các ảnh đã Tag, Đảo vùng chọn.",
          _grid(lambda m: m.view), acts.select, "Lọc ảnh thủ công: phím tắt"),
    Skill("filter", "Chỉ hiện một nhóm ảnh", ("{chỉ hiện|xem|hiện|lọc hiện} ảnh {đã tag|bị loại|đạt|chưa xuất|đã xuất}", "hiện {tất cả|lại hết} ảnh", "chỉ hiện ảnh # sao", "bỏ bộ lọc", "sao {ảnh mất|không thấy ảnh}"),
          "Dùng ô <b>Hiện</b> và các nút sao, cờ, màu trên lưới. Thấy thiếu ảnh thì thường là đang bật lọc: chọn <b>Tất cả</b>.", _grid(lambda m: m.c_show), acts.show, "Lọc ảnh thủ công: phím tắt"),
    Skill("sort", "Sắp xếp ảnh", ("{sắp xếp|xếp} ảnh {theo tên|theo giờ|theo giờ chụp|theo điểm|}", "ảnh mới nhất lên đầu", "đảo thứ tự ảnh"),
          "Ô <b>Sắp xếp</b> trên lưới: giờ chụp, tên file, thứ tự nhận, điểm chất lượng. Tích <b>Đảo ngược</b> để ảnh mới nhất lên đầu.", _grid(lambda m: m.c_sort), acts.sort, "Giao diện Culling (tối"),
    Skill("thumbs", "Cỡ ô ảnh", ("{phóng to|thu nhỏ|tăng|giảm} {ô ảnh|cỡ ảnh trên lưới|ảnh nhỏ|thumbnail}", "ảnh trên lưới {nhỏ|to} quá"),
          "Kéo thanh trên lưới, hoặc <b>Ctrl+=</b> và <b>Ctrl+-</b>.", _grid(lambda m: m.sl_size), acts.thumbs, "Giao diện Culling (tối"),
    Skill("delete", "Xoá ảnh bị loại", ("xoá {hết|} ảnh {bị loại|loại|xấu}", "xoá ảnh", "dọn ảnh bị loại"),
          "Phím <b>Delete</b> xoá các ảnh bị loại, <b>Ctrl+Delete</b> xoá ảnh đang chọn. App luôn hỏi trước và chuyển vào Thùng rác.", _cull(lambda c: c.runbar), acts.delete, "Lọc ảnh thủ công: phím tắt"),
    Skill("copyto", "Chép ảnh sang thư mục khác", ("{chép|copy|chuyển} ảnh {đạt|đã tag|đang chọn|} sang {thư mục|ổ|chỗ} khác", "gom ảnh {đạt|đẹp} ra {thư mục|folder} riêng"),
          "<b>Ctrl+Y</b>: chép hoặc chuyển hẳn file gốc của ảnh đang chọn, ảnh đạt sau khi lọc, hoặc ảnh đã Tag.", _quick("export", "copyto"), acts.press("copyto"), "Chép ảnh sang thư mục khác"),
    Skill("rename", "Đổi tên hàng loạt", ("đổi tên {ảnh|file|hàng loạt|nhiều ảnh}", "đặt lại tên ảnh theo {số|ngày|mẫu}"),
          "<b>Ctrl+M</b>: đổi tên theo mẫu có số thứ tự, ngày chụp. RAW, JPG cùng tên đổi theo. Hoàn tác được trong menu File.", None, acts.press("rename"), "Đổi tên, lưu, in, trình chiếu (menu File)"),
    Skill("caption", "Caption, bản quyền", ("{ghi|sửa|thêm} {caption|chú thích|mô tả} {ảnh|}", "điền {tác giả|bản quyền|thông tin ảnh}", "iptc"),
          "Gõ vào ô <b>Caption</b> dưới ô xem rồi Enter. Phím <b>I</b> mở đủ thông tin: người chụp, bản quyền, địa điểm, mẫu điền sẵn.", _grid(lambda m: m.caption_bar), acts.press("caption"),
          "Caption và thông tin ảnh"),
    Skill("slides", "Trình chiếu", ("{trình chiếu|chiếu} ảnh", "slideshow", "chiếu ảnh lên {tivi|màn hình lớn}"),
          "<b>Ctrl+Alt+L</b>: chiếu toàn màn hình. Đang Live Ingest thì ảnh vừa chụp hiện lên ngay.", None, acts.press("slides"), "Đổi tên, lưu, in, trình chiếu (menu File)", order=True),
    Skill("big", "Xem ảnh lớn", ("xem ảnh {lớn|to|toàn màn hình}", "phóng to ảnh {để xem nét|100%|}", "zoom {ảnh|100%}", "soi nét"),
          "<b>Space</b> mở cửa sổ xem lớn, <b>Z</b> hoặc nhấp đúp để xem 100 %.", _grid(lambda m: m.preview), acts.big, "Cửa sổ xem ảnh lớn (Space)"),
    # ------------------------------------------------------------ chỉnh tự động
    Skill("full", "FULL AUTO", ("full auto", "{chỉnh|sửa|làm} {tự động|hết|tất cả} giúp {tôi|mình}", "tự động chỉnh {ảnh|màu|sáng|}", "một nút {chỉnh hết|làm hết}", "{chỉnh|làm} đẹp ảnh {này|tự động|}"),
          "<b>FULL AUTO</b> làm lần lượt: khử nháy đèn nếu có, AI Auto Tone, Auto của Color Mixer, trắng da mức 30 kiểu Tự nhiên, khử nhiễu nếu ảnh có nhiễu. Chỉ đặt thông số, không xuất.",
          _qd(lambda q: q.b_full), acts.full, FULL, order=True),
    Skill("tone", "AI Auto Tone", ("{ai|} auto tone", "tự {cân|chỉnh} sáng", "tự động {cân bằng|chỉnh} {sáng|sáng tối}", "chỉnh sáng {theo da|tự động}", "ai auto"),
          "<b>AI Auto Tone</b> (Develop, <b>Ctrl+U</b>) đo sáng theo da người rồi tự đặt Exposure, Highlights, Shadows... Bấm trước để có điểm khởi đầu rồi sửa theo ý bạn.",
          _dev("Basic"), acts.tone, "AI Auto Tone (Develop → Basic, Ctrl+U)", order=True),
    Skill("mix", "Auto của Color Mixer", ("auto color mixer", "tự {cân|chỉnh} màu", "auto màu", "cân màu {tự động|}", "chỉnh màu {cỏ|trời|} tự động"),
          "Nút <b>Auto</b> trong Color Mixer kéo màu da, cỏ, trời về màu tự nhiên, không đổi sáng tối.", _dev("Color Mixer"), acts.mix, DEV, order=True),
    Skill("skin", "Trắng da", ("{làm|} trắng da", "{chỉnh|làm} da {trắng|sáng|hồng|đẹp}", "da {đen|vàng|tối|xỉn} quá", "auto trắng da", "tắt trắng da", "màu da"),
          "FULL AUTO đã làm trắng da nhẹ (mức 30, Tự nhiên). Muốn chỉnh thêm: khối <b>Da người</b> ngay dưới nút FULL AUTO ở Culling, hoặc trong Color Mixer ở Develop. Có thanh Mức, Sáng, Hồng, Đậm.",
          _dev("Color Mixer", lambda t: t.b_skin), acts.skin, "Auto trắng da", order=True),
    Skill("teeth", "Làm trắng răng", ("{làm|} trắng răng", "{làm|chỉnh} răng {trắng|sáng|đẹp|hết vàng}", "răng {vàng|ố|xỉn|sậm|vàng khè} quá", "tẩy trắng răng", "tắt trắng răng", "răng trắng {hơn|tự nhiên|}"),
          "Tab <b>Retouch</b>, mục <b>Làm trắng răng</b>: AI tìm răng của từng người đang cười, bớt ngả vàng và làm sáng. Mức 30 đến 60 là tự nhiên. Muốn chỉnh màu răng theo ý riêng thì vào Develop → Masking, chọn <b>Răng</b>.",
          ("retouch", None, lambda m: m.header), acts.teeth, "Tab Retouch", order=True),
    Skill("denoise", "Khử nhiễu", ("{khử|giảm|xử lý} {nhiễu|noise|hạt}", "smart denoise", "ảnh {bị|} {nhiễu|noise|hạt} {quá|}", "iso cao", "ảnh {tối|đêm} bị hạt"),
          "<b>Smart Denoise</b>: AI khử nhiễu và bù nét, chạy nền từng ảnh. Có ở Quick Develop và Develop → Detail. Ảnh sạch thì app tự bỏ qua.",
          _dev("Detail"), acts.denoise, "Smart Denoise", order=True),
    Skill("flicker", "Khử nháy đèn", ("{khử|sửa} {nháy đèn|flicker|nháy sáng}", "ảnh lúc sáng lúc tối", "smart deflicker", "đèn led bị {sọc|nháy}", "cân sáng cả loạt cho đều"),
          "<b>Smart Deflicker</b> dò cả thư mục, tấm nào bị nháy đèn LED thì được bù sáng cho đều. Có ở Develop → Detail và menu Tools.", _dev("Detail"), acts.flicker, "Smart Deflicker", order=True),
    Skill("burn", "Cứu vùng cháy sáng", ("{cứu|sửa|phục hồi} {vùng cháy|cháy sáng|ảnh cháy}", "ảnh bị cháy {sáng|}", "trời {bị|} cháy trắng", "vùng cháy ai"),
          "Kéo <b>Highlights</b> xuống trước. Ảnh JPG cháy trắng hẳn thì dùng <b>Vùng cháy (AI)</b> trong Develop → Basic: AI dựng lại phần đã mất. Ảnh RAW thường kéo Highlights là đủ.",
          _dev("Basic"), None, "Vùng cháy (AI)"),
    Skill("sharp", "Làm nét", ("{làm|tăng} nét {ảnh|}", "ảnh {hơi|} mờ {thì làm sao|cứu được không|}", "sharpening", "phục hồi nét", "crop xong bị mờ"),
          "Develop → <b>Detail</b>: Sharpening cho nét viền, <b>Phục hồi nét</b> trong Smart Denoise cho ảnh ISO cao. Ảnh crop sâu thì dùng <b>Phục hồi nét sau crop</b> trong ngăn Crop.",
          _dev("Detail"), None, "Phục hồi nét sau crop"),
    Skill("slider", "Kéo thanh chỉnh", ("{tăng|giảm} {sáng|độ sáng|exposure|tương phản|contrast|highlights|shadows|whites|blacks|vibrance|saturation|độ bão hoà|clarity|texture|dehaze|vignette|độ ấm|temp|tint}",
                                         "{tăng|giảm} {sáng|tương phản|bão hoà} {lên|xuống|} #", "cho ảnh {sáng|tối|ấm|lạnh|rực|nhạt|trong} hơn {một chút|}", "ảnh {tối|sáng|nhạt|vàng|xanh|lạnh} quá",
                                         "{exposure|contrast|highlights|shadows|temp|vibrance} {+#|-#|#}", "{nâng|hạ} vùng {tối|sáng}", "đặt {exposure|contrast|highlights} {bằng|về} #"),
          "Các thanh sáng tối, màu nằm ở Develop → <b>Basic</b>. Bạn có thể bảo tôi luôn, ví dụ \"tăng sáng 0.5\", \"giảm bão hoà 10\", \"highlights -30 cho tất cả ảnh\".",
          _dev("Basic"), acts.slider, DEV),
    Skill("wb", "Cân bằng trắng", ("cân bằng trắng", "white balance", "ảnh {bị|} ám {màu|xanh|vàng}", "auto white balance", "sửa ám màu", "hút màu trắng"),
          "Develop → Basic: chọn kiểu WB, bấm <b>W</b> rồi nhấp vào chỗ trắng hoặc xám trong ảnh, hoặc để tôi bấm <b>Auto WB</b>.", _dev("Basic"), acts.wb, DEV, order=True),
    Skill("bw", "Ảnh đen trắng", ("{chuyển|đổi} {sang|ảnh|} đen trắng", "ảnh đen trắng", "black and white"),
          "Phím <b>V</b> ở Develop đổi qua lại màu và đen trắng. Color Mixer khi đó thành B&W Mix.", _dev("Basic"), acts.bw, DEV, order=True),
    Skill("preset", "Áp preset màu", ("áp preset {#|}", "{dùng|chọn|đổi} preset", "preset màu {ở đâu|}", "áp màu {phim|điện ảnh|sân cỏ|sân cỏ đêm|nhà thi đấu}"),
          "Cây preset ở cột trái Develop: rê chuột để xem thử, bấm để áp. Ở Culling chọn trong ô <b>Saved Preset</b>. Bảo tôi \"áp preset\" kèm tên cũng được.",
          _qd(lambda q: q.c_preset), acts.preset, "Panel trái"),
    Skill("preset_new", "Tạo, thêm preset", ("{tạo|lưu} preset {mới|của tôi|}", "thêm preset {lightroom|từ mạng|}", "{nhập|import|cài} preset {lightroom|xmp|lut|}", "get more preset"),
          "Lưu preset: ở Develop bấm <b>+</b> cạnh Presets (<b>Ctrl+Shift+N</b>). Nhập của Lightroom (.xmp, .lrtemplate, .zip) hay LUT: menu <b>File → Nhập profile và preset</b>. Thêm bộ có sẵn: <b>Get more</b>.",
          ("develop", None, lambda m: _panel(m.develop_tab.left_panels, "Presets")), None, "Preset Lightroom"),
    Skill("undo", "Hoàn tác", ("{hoàn tác|undo|quay lại|lùi lại}", "{bỏ|huỷ} {bước|lệnh} vừa rồi", "trả lại như {cũ|lúc nãy}"),
          "<b>Ctrl+Z</b> ở Develop, hoặc nút <b>Hoàn tác</b> của Quick Develop ở Culling (nhớ 20 lần gần nhất).", _qd(lambda q: q.b_undo), acts.undo, "Panel trái", order=True),
    Skill("reset", "Xoá hết chỉnh sửa", ("{reset|xoá hết} chỉnh {sửa|màu}", "đưa ảnh về {gốc|ban đầu}", "bỏ hết {chỉnh sửa|màu}", "reset ảnh"),
          "<b>Ctrl+Shift+R</b> ở Develop, hoặc <b>Reset All</b> ở Quick Develop. Ảnh gốc không bao giờ bị sửa nên lúc nào cũng quay lại được.", None, acts.reset, "Panel trái", order=True),
    Skill("sync", "Chép chỉnh màu sang ảnh khác", ("{copy|chép|đồng bộ|sync} {chỉnh màu|thiết lập|màu|setting} {sang|cho} {ảnh khác|cả loạt|các ảnh}", "áp {màu|chỉnh} tấm này cho {cả loạt|các tấm khác|tất cả}", "sync ảnh", "đồng bộ màu"),
          "Chọn ảnh mẫu trước, giữ Ctrl chọn các ảnh kia rồi <b>Ctrl+Alt+S</b> (Quick Sync). Hoặc <b>Ctrl+Shift+C</b>, <b>Ctrl+Shift+V</b>. Nhiều máy, nhiều góc chụp thì dùng <b>Đồng bộ màu</b> (<b>Ctrl+Alt+M</b>).",
          None, acts.sync, "Copy / Paste / Sync (giống LrC)"),
    Skill("colormatch", "Khớp màu theo ảnh mẫu", ("{khớp|bắt chước|giống} màu {theo|} {ảnh mẫu|ảnh khác|tấm khác}", "lấy màu từ ảnh mẫu", "hồ sơ màu"),
          "Color Mixer → <b>Khớp màu theo ảnh mẫu</b>: bấm <b>+</b> để tạo hồ sơ từ ảnh có màu ưng ý, rồi áp cho ảnh khác.", _dev("Color Mixer"), None, "Khớp màu theo ảnh mẫu (Color Mixer)"),
    Skill("before", "So sánh trước và sau", ("{so sánh|xem} {trước sau|trước và sau|ảnh gốc|before after}", "xem lại ảnh gốc", "xem bản {chỉnh|đã chỉnh}"),
          "Develop: phím <b>\\</b> xem ảnh gốc, <b>Y</b> xem hai bản cạnh nhau. Culling: phím <b>E</b> bật tắt bản đã chỉnh.", None, acts.before, "Xem Trước / Sau"),
    # ------------------------------------------------------------ công cụ Develop
    Skill("crop", "Crop, xoay ảnh", ("{crop|cắt|xén} ảnh", "{xoay|chỉnh nghiêng|cân thẳng} ảnh", "crop {tỉ lệ|} {3:2|4:5|1:1|16:9|vuông}", "ảnh bị nghiêng", "xoá crop"),
          "Phím <b>R</b> ở Develop, <b>C</b> ở Culling. Kéo góc để đổi cỡ, kéo ngoài khung để xoay, chọn tỉ lệ 3:2, 4:5, 1:1... Enter để áp dụng.", _tool("crop"), acts.tool("crop"), "Crop thủ công", order=True),
    Skill("mask", "Masking", ("{mask|masking|tạo mask}", "{chỉnh|làm sáng} riêng {người|chủ thể|nền|bầu trời|một vùng}", "{tách|chọn} {chủ thể|người|nền}", "làm {tối|mờ} nền", "chọn vùng để chỉnh", "{mask|tạo mask|chọn vùng} răng"),
          "<b>Masking</b> (<b>Shift+W</b>): chọn Chủ thể, Nền, Da, Răng, Bầu trời, hoặc tô bằng Brush, Gradient, rồi kéo các thanh cho riêng vùng đó.", _tool("mask"), acts.mask, "Công cụ (dải ngay dưới histogram)", order=True),
    Skill("spot", "Xoá vết, xoá vật thừa", ("xoá {mụn|vết|vật thừa|người thừa|bụi}", "{spot removal|healing|heal}", "sửa mắt đỏ"),
          "<b>Spot Removal</b> (<b>Q</b>): nhấp vào vết, kéo để tô vết dài. Mắt đỏ có công cụ riêng cạnh đó. Da mặt nhiều mụn thì dùng tab <b>Retouch</b>.", _tool("spot"), acts.tool("spot"),
          "Công cụ (dải ngay dưới histogram)"),
    Skill("shape", "Nắn dáng", ("{nắn|bóp|chỉnh} {dáng|mặt|eo|chân|form|người}", "làm {mặt nhỏ|gọn mặt|chân dài|người thon}", "beauty dáng"),
          "<b>Nắn dáng</b> trong nhóm Masking: bóp mặt, thon eo, dài chân, thon tay cho từng người, nền được giữ thẳng.", _tool("shape"), acts.tool("shape"), "Nắn dáng (bóp mặt, chỉnh form người)"),
    Skill("curve", "Tone Curve", ("tone curve", "đường cong {tone|}", "curves"), "Develop → <b>Tone Curve</b>: kéo trên đường cong, có kênh riêng Đỏ, Lục, Lam.", _dev("Tone Curve"), None, DEV),
    Skill("mixer", "Color Mixer", ("color mixer", "hsl", "chỉnh {riêng|} màu {đỏ|cam|vàng|xanh|cỏ|trời|áo}", "đổi màu {áo|cỏ|trời}"),
          "Develop → <b>Color Mixer</b>: Hue, Saturation, Luminance cho 8 màu. Nút tròn cạnh tên mỗi mục cho phép kéo thẳng trên ảnh.", _dev("Color Mixer"), None, DEV),
    Skill("grading", "Color Grading", ("color grading", "{nhuộm|phủ} màu {vùng tối|vùng sáng|điện ảnh}", "split toning"), "Develop → <b>Color Grading</b>: ba bánh xe màu cho vùng tối, giữa, sáng.",
          _dev("Color Grading"), None, DEV),
    Skill("lens", "Sửa méo, viền tím", ("{sửa|bỏ} {méo|méo ống kính|viền tím|tối góc}", "lens corrections"), "Develop → <b>Lens Corrections</b>: méo, tối góc, viền tím, viền xanh.",
          _dev("Lens Corrections"), None, DEV),
    Skill("transform", "Chỉnh phối cảnh", ("{chỉnh|sửa} phối cảnh", "transform", "nhà bị {nghiêng|chụm}", "làm thẳng {toà nhà|đường chân trời}"), "Develop → <b>Transform</b>: Upright tự làm thẳng, hoặc kéo tay.",
          _dev("Transform"), None, DEV),
    Skill("effects", "Hiệu ứng", ("{thêm|} {vignette|tối góc cho đẹp|grain|hạt phim}", "effects"), "Develop → <b>Effects</b>: Vignette và Grain.", _dev("Effects"), None, DEV),
    Skill("scope", "Histogram, Vectorscope", ("vectorscope", "đường {skin tone|màu da}", "histogram", "{xem|báo} vùng cháy sáng"),
          "Trên cùng cột phải Develop. Phím <b>J</b> tô vùng cháy, vùng bệt đen. Vectorscope có đường skin tone để kiểm tra màu da.", ("develop", None, lambda m: m.develop_tab.hist), None, "Histogram"),
    Skill("merge", "Ghép HDR, Panorama", ("ghép {hdr|panorama|ảnh toàn cảnh}", "photo merge", "gộp ảnh {sáng tối|nhiều mức sáng}"),
          "Chọn các ảnh rồi menu <b>Image → Photo Merge</b>: HDR (<b>Ctrl+H</b>), Panorama, HDR Panorama.", None, acts.merge, "Tab Develop: chỉnh màu kiểu Lightroom Classic"),
    Skill("retouch", "Làm da mặt (Retouch)", ("retouch {mặt|da|}", "{làm|} mịn da", "làm {đẹp|mịn} mặt", "xoá {mụn|nếp nhăn} trên mặt", "sáng mắt"),
          "Tab <b>Retouch</b>: chọn ảnh, chọn công cụ, AI làm từng khuôn mặt. Muốn áp cho cả loạt thì tích Retouch ở tab Export.", ("retouch", None, lambda m: m.header), acts.go("retouch"), "Tab Retouch"),
    # ------------------------------------------------------------ xuất
    Skill("export", "Xuất ảnh", ("xuất {ảnh|ảnh này|các ảnh đang chọn|}", "export", "lưu ảnh {ra file|đã chỉnh|}", "xuất hết ảnh"),
          "<b>Ctrl+Shift+E</b> xuất ngay ảnh đang chọn theo thiết lập lần trước. Muốn đổi cỡ, tên, logo thì mở tab <b>Export</b>. App chỉ xuất khi bạn bảo.",
          _quick("export", "export"), acts.export, "Tab Export"),
    Skill("export_tag", "Xuất ảnh đã Tag", ("xuất {tất cả|hết|} ảnh đã tag", "xuất ảnh {tag|có cờ}"), "Bấm <b>Xuất tất cả ảnh đã Tag</b> hoặc <b>Ctrl+Alt+Shift+X</b>.",
          _quick("export", "export_tag"), acts.export_tag, "Tab Export"),
    Skill("ex_size", "Cỡ ảnh, dung lượng khi xuất", ("{đổi|giảm|chọn} {kích thước|cỡ|dung lượng} {ảnh|file|} {khi xuất|}", "xuất ảnh {nhẹ|nhỏ|cho facebook|cho instagram|cho zalo|để in}", "giới hạn {kb|mb}", "resize ảnh"),
          "Tab Export → <b>Image Sizing</b>: đặt cạnh dài hoặc bấm <b>Cỡ hay dùng</b> (Facebook, Instagram, Zalo, in). Giới hạn số KB ở mục File Settings.", _export("sizing"), None, "Tab Export"),
    Skill("ex_name", "Tên file, nơi lưu khi xuất", ("đổi tên {file|ảnh} khi xuất", "ảnh xuất {ra|nằm|lưu} ở đâu", "{chọn|đổi} {thư mục|nơi} {xuất|lưu ảnh xuất}", "mở thư mục {xuất|đã xuất}"),
          "Tab Export: <b>Export Location</b> chọn nơi lưu, <b>File Naming</b> đặt tên theo mẫu.", _export("location"), None, "Tab Export"),
    Skill("ex_format", "Định dạng, chất lượng file", ("xuất {png|tiff|webp|avif|jpg|jpeg}", "chất lượng {file|ảnh} {khi xuất|}", "{srgb|adobe rgb|hệ màu} {khi xuất|}", "định dạng {file|ảnh}"),
          "Tab Export → <b>File Settings</b>. Đăng web thì JPEG, sRGB, chất lượng 85 tới 92 là vừa.", _export("file"), None, "Tab Export"),
    Skill("logo", "Logo, watermark", ("{gắn|thêm|chèn|đổi} {logo|watermark|chữ bản quyền}", "{chỉnh|dời} {vị trí|cỡ} logo", "bỏ logo", "watermark editor"),
          "Bật <b>Gắn logo</b> ở cột trái Culling. Đổi hình, vị trí, cỡ, độ mờ trong <b>Watermark Editor</b> (tab Export → Watermarking → Sửa...).", _export("watermark"), acts.logo, "Watermark Editor (sửa logo / chữ bản quyền)"),
    Skill("ftp_up", "Gửi ảnh lên FTP", ("{gửi|upload|đẩy|tải} ảnh lên {ftp|server|máy chủ|web}", "upload ftp", "tự {gửi|upload} sau khi xuất", "cài đặt ftp"),
          "Khai báo máy chủ ở <b>Cài đặt FTP</b>, rồi bấm <b>FTP: upload ảnh đang chọn</b>, hoặc bật <b>Tự upload FTP sau khi xuất</b>.", _quick("export", "ftp_up"), acts.press("ftp_set"), "FTP"),
    Skill("ex_when", "Khi nào app tự xuất", ("sao app tự {xuất|export}", "{tắt|bỏ} tự xuất", "app tự xuất ảnh", "xuất ngay khi tag", "tự xuất lại"),
          "App không tự xuất. Chỉ có hai ô bật thì mới tự: <b>Xuất ngay khi Tag</b> ở cột trái Culling, và <b>Tự xuất lại khi sửa ảnh đã xuất</b> trong Cài đặt → File.", _quick("export"), None, FULL),
    Skill("print", "In ảnh", ("in ảnh", "in ra {giấy|pdf}", "nhiều ảnh trên một trang"), "<b>Ctrl+P</b>: 1 tới 30 ảnh mỗi trang, hoặc lưu thành PDF.", None, acts.press("print"),
          "Đổi tên, lưu, in, trình chiếu (menu File)"),
    Skill("outside", "Mở bằng app khác", ("mở {bằng|trong} {photoshop|lightroom|affinity|app khác}", "chỉnh tiếp bằng photoshop"),
          "Menu File → <b>Mở bằng app khác</b>. App dựng bản đã chỉnh đặt cạnh ảnh gốc rồi mở nó. Chọn ứng dụng trong Cài đặt → Mở app ngoài.", None, acts.press("edit_ext"), "Cài đặt (⚙)"),
    # ------------------------------------------------------------ app
    Skill("tab", "Chuyển tab", ("{mở|chuyển sang|qua|vào} {tab|} {culling|develop|retouch|export}", "về {lưới ảnh|culling}", "mở phần {chỉnh màu|xuất ảnh|lọc ảnh}"),
          "Phím <b>G</b> về Culling, <b>D</b> sang Develop, hoặc bấm tên tab ở góc phải trên.", ("", None, lambda m: m.header), acts.tab, "Giao diện Culling (tối"),
    Skill("settings", "Cài đặt", ("{mở|vào|} cài đặt", "{đổi|chỉnh} {thiết lập|cấu hình} app", "preferences"), "<b>Ctrl+,</b> hoặc nút Cài đặt ở cột trái Culling.", _quick("settings"), acts.prefs(0), "Cài đặt (⚙)", order=True),
    Skill("speed", "App chậm, GPU, RAM", ("app {chạy|} {chậm|lag|giật|nặng}", "{bật|dùng} {gpu|card đồ hoạ}", "{tốn|hết|giới hạn} ram", "làm sao cho app {nhanh|mượt|nhẹ} hơn", "máy yếu"),
          "Cài đặt → <b>Hiệu năng</b>: app tự đo xem card đồ hoạ có nhanh hơn không rồi mới dùng, và có ô giới hạn RAM. Đang chạy FULL AUTO hay Smart Denoise cho cả thư mục thì máy bận hơn, xem tiến độ ở góc trái trên.",
          None, acts.prefs(6), "Độ mượt giao diện"),
    Skill("keys", "Phím tắt", ("{phím tắt|danh sách phím|hotkey}", "xem phím tắt", "bấm phím gì"), "Menu <b>Help → Phím tắt</b>. Ở Develop: <b>Ctrl+/</b>.", None, acts.keys, "Lọc ảnh thủ công: phím tắt", order=True),
    Skill("learn", "Học dùng app", ("{học|dạy|hướng dẫn} {dùng|sử dụng} {app|phần mềm}", "mới dùng {thì|} bắt đầu từ đâu", "learn", "bài học", "quy trình {làm việc|chỉnh ảnh}"),
          "Nút <b>Learn</b> trên cùng cột trái mở bài học trên ảnh demo, ảnh của bạn không bị đụng tới. Quy trình chung: mở thư mục → Chạy lọc → FULL AUTO → xem lại → xuất.",
          None, acts.call("start_learn", "Đã mở Learn."), "Quy trình làm việc"),
    Skill("tour", "Giới thiệu nhanh", ("giới thiệu {nhanh|tab này|giao diện}", "{chỉ|dẫn} tôi một vòng", "tour"), "Tôi dẫn bạn một vòng quanh tab đang mở.", None, acts.tour, "Quy trình làm việc", order=True),
    Skill("book", "Sách hướng dẫn", ("{mở|xem|} {sách hướng dẫn|tài liệu|help}",), "Phím <b>F1</b>.", None, acts.call("open_help", "Đã mở sách hướng dẫn."), "Quy trình làm việc", order=True),
    Skill("saved", "Chỉnh sửa lưu ở đâu", ("{chỉnh sửa|thông số} lưu ở đâu", "có {làm hỏng|sửa|ghi đè} ảnh gốc không", "{mất|tắt app có mất} chỉnh sửa không", "ảnh gốc có bị {đổi|sửa} không"),
          "Ảnh gốc không bao giờ bị sửa. Cờ, sao, thông số chỉnh tự lưu theo từng thư mục, mở lại vẫn còn. Muốn có file mới thì xuất.", None, None, "Giới hạn cần biết"),
    Skill("account", "Mã thành viên", ("{mã|tài khoản} thành viên", "{đăng nhập|đăng xuất}", "xin mã {đăng nhập|}", "dùng trên máy khác"),
          "Mỗi thành viên có một mã do Ban điều hành cấp, nhập lần đầu mở app. Xem trong menu <b>Help → Tài khoản</b>. Đổi máy hay hết lượt máy thì nhắn Ban điều hành.", None, None, "Đăng nhập bằng mã thành viên"),
    Skill("news", "Có gì mới", ("có gì mới {trong bản này|}", "phiên bản {mấy|nào|app}", "{cập nhật|update} app", "app {này|} có {những|} {tính năng|chức năng} gì"),
          "Mục <b>Có gì mới</b> ở đầu sách hướng dẫn. Bản mới tải ở trang Releases trên GitHub.", None, acts.news, "Có gì mới trong bản này"),
    # ------------------------------------------------------------ trò chuyện
    Skill("hello", "Chào", ("chào {bạn|}", "alo", "bạn ơi", "ê", "xin chào", "chào buổi {sáng|tối}"), "Chào bạn! Bạn hỏi cách dùng app, hoặc bảo tôi làm luôn, ví dụ \"full auto tất cả ảnh\" hay \"tăng sáng 0.5\"."),
    Skill("who", "Trợ lý là ai", ("bạn là ai", "bạn làm được gì", "bạn {giúp|biết} {được|} {gì|những gì}", "trợ lý {là gì|này làm gì}", "bạn có {gửi|lưu} {dữ liệu|ảnh} {đi đâu|} không"),
          "Tôi là trợ lý nhỏ của CES Studio, chạy ngay trên máy, không gửi câu hỏi hay ảnh đi đâu. Tôi trả lời về tính năng, chỉ đúng nút cần bấm, và làm thay được: lọc ảnh, FULL AUTO, kéo thanh, áp preset, xuất ảnh... "
          "Lệnh chỉnh ảnh nào cũng có nút Hoàn tác. Ngoài app thì tôi chịu."),
    Skill("thanks", "Cảm ơn", ("cảm ơn {bạn|nhiều|}", "{ok|được rồi|tốt lắm|hay quá|giỏi}", "ngon"), "Không có gì. Cần gì cứ hỏi tiếp nhé."),
    Skill("dumb", "Trợ lý hiểu sai", ("trả lời sai rồi", "không đúng ý tôi", "bạn hiểu sai rồi", "ngu quá"),
          "Xin lỗi, tôi hiểu chưa đúng. Tôi chỉ là một mạng nhỏ chạy trên máy bạn, rành việc trong app thôi. Bạn thử nói <b>muốn ảnh ra sao</b>, ví dụ \"mặt tối quá\", \"cỏ vàng quá\", "
          "hoặc cả yêu cầu, ví dụ \"lọc 100 tấm đẹp nhất, mỗi người 2 tấm, da trắng\"."),
    Skill("other", "Ngoài phạm vi", ("thời tiết {hôm nay|ngày mai}", "kể chuyện {cười|}", "{ai|đội nào} vô địch", "giá {vàng|xăng|máy ảnh}", "mấy giờ rồi", "viết {thơ|văn|email}", "bạn {bao nhiêu tuổi|có người yêu chưa}",
                                     "nấu {phở|cơm}", "tin tức", "dịch {câu này|sang tiếng anh}", "hát {một bài|đi}", "tính giúp # nhân #", "nên mua {máy ảnh|ống kính} nào"), ""),
]
BY_KEY = {s.key: s for s in SKILLS}
