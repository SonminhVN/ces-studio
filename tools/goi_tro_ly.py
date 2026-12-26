"""Trợ lý của bản 1.x (ai/helper.py, ui/helper/skills.py, models/tro_ly.npz) -> app/assets/tro_ly.json và ai/models/tro_ly.bin của bản 2.0.
Câu trả lời nào nói về chỗ bấm mà bản 2.0 đã đổi thì ghi lại ở TEXT; chỗ cần chỉ thì ở AT.

    QT_QPA_PLATFORM=offscreen python3 tools/goi_tro_ly.py"""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.ui.helper.skills import SKILLS  # noqa: E402

TEXT = {
    "open": "Bấm <b>Mở thư mục</b> trong menu ☰ hoặc <b>Ctrl+O</b>, chọn thư mục có ảnh JPG hay RAW. App nhớ cờ, sao, chỉnh màu của từng thư mục.",
    "ingest": "<b>Ingest</b> (<b>Ctrl+G</b>) chép ảnh từ thẻ nhớ, thư mục khác hoặc máy chủ FTP vào máy: chia thư mục theo ngày, đổi tên, tự áp preset. Cắm thẻ là cửa sổ tự mở.",
    "live": "<b>Live Ingest</b> (menu ☰, bật tắt nhanh bằng <b>Ctrl+Alt+G</b>) theo dõi thư mục: máy ảnh gửi ảnh vào là ảnh hiện lên lưới, kèm preset hoặc FULL AUTO nếu bạn đã chọn.",
    "cam_ftp": "Menu ☰ → <b>Máy ảnh gửi ảnh qua Wi-Fi</b>: app hiện địa chỉ, cổng, tên đăng nhập, mật khẩu để bạn nhập vào mục FTP của máy ảnh. Hai máy cùng một mạng là chụp xong ảnh vào thẳng lưới.",
    "ftp_get": "Menu ☰ → <b>Nhận ảnh từ máy chủ FTP</b>, điền máy chủ và chọn thư mục. Ảnh mới trên đó tự tải về suốt buổi chụp, app không xoá gì trên máy chủ.",
    "tether": "<b>Ctrl+T</b>, hoặc menu ☰ → <b>Tethered Capture</b>. Ảnh chụp ra hiện ngay trong Develop và được chỉnh như tấm chụp trước, hoặc theo preset bạn chọn.",
    "cull": "Mở mục <b>Lọc tự động</b> ở cột trái Culling, tick tiêu chí muốn dùng rồi bấm <b>Lọc</b>. Ảnh không đạt chỉ bị đánh dấu loại, không bị xoá; bỏ tick tiêu chí nào thì ảnh bị loại vì nó trở lại ngay.",
    "cull_blur": "Tick <b>Chủ thể mờ</b> rồi bấm <b>Lọc</b>. App đo từng mép trên đầu và thân người chính, không tính nền. Ngưỡng 30 là vừa, kéo lên 40 tới 50 nếu muốn khắt khe hơn.",
    "cull_cut": "Tick <b>Bị cắt đầu, cắt chân</b> rồi bấm <b>Lọc</b>: ảnh mà người chính bị mép khung cắt sẽ bị loại. Chụp chân dung, nửa người thì bỏ tick.",
    "cull_eyes": "Khi chọn tấm đẹp nhất trong loạt ảnh trùng, app tự xếp tấm chớp mắt ra sau. Muốn loại hẳn thì tick <b>Nhắm mắt</b> trong mục <b>Lọc tự động</b>; người đang hét, cười to, cúi đầu thì không tính.",
    "cull_dup": "Tick <b>Ảnh trùng: chỉ giữ tấm đẹp nhất</b> rồi bấm <b>Lọc</b>. Muốn gom thành stack để xem lại thì vào menu ☰ → <b>Gom ảnh trùng thành stack</b>; phím <b>S</b> để mở stack.",
    "cull_face": "Tick <b>Không có mặt người</b> rồi bấm <b>Lọc</b>.",
    "players": "Tick <b>Nhận dạng cầu thủ</b> trong mục Lọc tự động rồi bấm <b>Lọc</b>: ảnh của mỗi người gom thành một stack. Ở <b>Chỉ lấy</b>, đặt số ảnh muốn giữ, app chọn ảnh đẹp nhất chia đều cho mọi người.",
    "moments": "Tick <b>Khoảnh khắc</b> trong mục Lọc tự động rồi bấm <b>Lọc</b>: AI nhận từng ảnh là tranh bóng, xử lý bóng, thủ môn, ăn mừng, nghi thức, bên lề hay khán giả. Bấm số ảnh bên phải mỗi loại để chỉ xem loại đó, bỏ tick loại không cần, đặt <b>Chỉ lấy</b> để app chọn giúp một bộ đủ cảnh.",
    "cull_clear": "Bỏ tick các tiêu chí ở mục Lọc tự động: dấu loại tự động biến mất ngay. Dấu loại bạn tự bấm (X) vẫn giữ.",
    "select": "<b>Ctrl+A</b> chọn hết; giữ <b>Ctrl</b> hoặc <b>Shift</b> khi bấm để chọn nhiều ảnh. Menu ☰ có Chọn các ảnh đã Tag, Đảo vùng chọn.",
    "filter": "Dùng hàng nút trên lưới: Tất cả, Đã Tag, Chưa xem, Bị loại, Đã chỉnh, rồi sao và nhãn màu. Thấy thiếu ảnh thì thường là đang bật lọc: chọn <b>Tất cả</b>.",
    "sort": "Ô <b>Sắp xếp</b> trên lưới: giờ chụp, mới nhất trước, tên file, điểm đẹp nhất.",
    "copyto": "<b>Ctrl+Y</b>: chép hoặc chuyển hẳn file gốc của ảnh đang chọn, ảnh đạt sau khi lọc, hoặc ảnh đã Tag.",
    "rename": "<b>Ctrl+M</b> ở Culling: đổi tên theo mẫu có số thứ tự, ngày chụp. RAW, JPG cùng tên đổi theo. Hoàn tác được trong menu ☰.",
    "caption": "Phím <b>I</b> mở đủ thông tin: caption, từ khoá, người chụp, bản quyền, địa điểm, mẫu điền sẵn. <b>Ctrl+I</b> sửa nhanh caption ở cột phải.",
    "big": "<b>Space</b> xem ảnh lớn, <b>Z</b> hoặc nhấp đúp để xem 100 %.",
    "flicker": "<b>Smart Deflicker</b> dò các ảnh chụp liền nhau, tấm nào bị nháy đèn LED thì được bù sáng cho đều. Có ở Develop → Detail và Quick Develop.",
    "preset": "Cây preset ở cột trái Develop: rê chuột để xem thử, bấm để áp. Ở Culling chọn trong ô <b>Preset</b> của Quick Develop. Bảo tôi \"áp preset\" kèm tên cũng được.",
    "preset_new": "Lưu preset: ở Develop bấm <b>+</b> cạnh Presets (<b>Ctrl+Shift+N</b>). Nhập của Lightroom (.xmp, .lrtemplate, .zip): bấm <b>Nhập</b> cạnh đó. Thêm bộ có sẵn: <b>Get more</b> ở cuối cây.",
    "undo": "<b>Ctrl+Z</b>: ở Develop lùi một bước của ảnh đang xem, ở Culling lùi lần chỉnh gần nhất cho cả nhóm ảnh.",
    "reset": "<b>Ctrl+Shift+R</b>, hoặc nút <b>Reset</b>. Ảnh gốc không bao giờ bị sửa nên lúc nào cũng quay lại được.",
    "sync": "Mở ảnh mẫu, giữ Ctrl chọn thêm các ảnh kia rồi <b>Ctrl+Shift+S</b> (Sync), chọn được từng mục. Hoặc <b>Ctrl+Shift+C</b>, <b>Ctrl+Shift+V</b>. Nhiều máy, nhiều góc chụp thì dùng <b>Đồng bộ màu</b> (<b>Ctrl+Alt+M</b>).",
    "scope": "Trên cùng cột phải Develop. Phím <b>J</b> tô vùng cháy, vùng bệt đen. Vectorscope ngay dưới: đường nét đứt là màu da đúng.",
    "merge": "Chọn các ảnh rồi menu ☰ → <b>Ghép ảnh</b>: HDR (<b>Ctrl+H</b>), Panorama (<b>Ctrl+M</b> ở Develop), HDR Panorama.",
    "export_tag": "Menu ☰ hoặc Thao tác nhanh → <b>Xuất tất cả ảnh đã Tag</b>, phím <b>Ctrl+Alt+Shift+X</b>.",
    "ftp_up": "<b>Ctrl+U</b> ở Culling dựng ảnh đang chọn theo tab Export rồi gửi lên. Đổi máy chủ ở menu ☰ → <b>Gửi ảnh lên máy chủ FTP</b>.",
    "ex_when": "App không bao giờ tự xuất. Chỉ khi bạn bấm Xuất, hoặc bấm nút xác nhận khi bảo tôi xuất, thì mới có file ra.",
    "logo": "Tab Export → <b>Watermarking</b>: bật tắt logo, chọn logo CES, hình khác hoặc chữ bản quyền, bấm <b>Sửa</b> để đổi vị trí, cỡ, độ mờ.",
    "outside": "<b>Ctrl+E</b> mở file gốc bằng Photoshop hay app bạn chọn. <b>Ctrl+Alt+E</b> dựng bản đã chỉnh rồi mở bản đó. Đổi app ở menu ☰ → <b>Mở bằng app khác</b>.",
    "settings": "<b>Ctrl+,</b> hoặc menu ☰ → <b>Cài đặt</b>.",
    "speed": "Cài đặt → <b>Hiệu năng</b>: giới hạn RAM, số ảnh làm cùng lúc, dọn kho ảnh xem trước. Đang chạy FULL AUTO hay Smart Denoise cho cả thư mục thì máy bận hơn, xem tiến độ ở thanh trên cùng.",
    "keys": "<b>Ctrl+/</b> mở bảng phím tắt, hoặc menu ☰ → Phím tắt.",
    "learn": "Menu ☰ → <b>Learn</b> mở bài học từng bước trên ảnh mẫu, ảnh của bạn không bị đụng tới. Quy trình chung: mở thư mục → Lọc → FULL AUTO → xem lại → xuất.",
    "account": "Mỗi thành viên có một mã do Ban điều hành cấp, nhập lần đầu mở app. Xem trong menu ☰ → <b>Tài khoản</b>. Đổi máy hay hết lượt máy thì nhắn Ban điều hành.",
    "full": "<b>FULL AUTO</b> làm lần lượt: khử nháy đèn nếu có, AI Auto Tone, Auto của Color Mixer, trắng da mức 30 kiểu Tự nhiên. Chỉ đặt thông số, không xuất.",
    "before": "Develop: phím <b>\\</b> xem ảnh gốc, <b>Y</b> xem hai bản cạnh nhau. Culling: phím <b>E</b> bật tắt bản đã chỉnh.",
    "crop": "Phím <b>R</b> ở Develop, <b>C</b> ở Culling. Kéo góc để đổi cỡ, kéo ngoài khung để xoay, chọn tỉ lệ 3:2, 4:5, 1:1... Enter để áp dụng.",
    "skin": "FULL AUTO đã làm trắng da nhẹ (mức 30, Tự nhiên). Muốn chỉnh thêm: nút <b>Auto trắng da</b> trong mục <b>Color Mixer</b> ở Develop, hoặc khối <b>Da người</b> ở Quick Develop. Có thanh Mức, Sáng, Hồng, Đậm.",
}
# chỗ cần chỉ: tab, mục cần mở, thẻ cần làm sáng (menu: việc trong menu ☰)
G, D = "grid", "develop"
panel = lambda i, sel="": {"page": D, "open": [i], "sel": sel or f"[data-id={i}]"}  # noqa: E731
menu = lambda k: {"page": G, "menu": True, "sel": f"[data-act={k}]"}  # noqa: E731
sift = lambda sel="": {"page": G, "open": ["sift"], "sel": sel or "[data-id=sift]"}  # noqa: E731
xp = lambda i: {"page": "export", "open": [i], "sel": f"[data-id={i}]"}  # noqa: E731
AT = {
    "open": menu("open"), "ingest": menu("take"), "live": menu("live"), "cam_ftp": menu("ftp_cam"), "ftp_get": menu("ftp_get"), "tether": menu("tether"),
    "cull": sift(), "cull_blur": sift("[data-rule=blur]"), "cull_cut": sift("[data-rule=whole]"), "cull_eyes": sift("[data-rule=eyes]"), "cull_dup": sift("[data-rule=twins]"), "cull_face": sift("[data-rule=face]"),
    "players": sift("[data-rule=team]"), "moments": sift("[data-rule=moment]"), "cull_clear": sift(), "tag": {"page": G, "sel": "#grid"}, "reject": {"page": G, "sel": "#grid"}, "stars": {"page": G, "sel": "#grid"},
    "label": {"page": G, "sel": "#grid"}, "select": {"page": G, "sel": "#grid"}, "filter": {"page": G, "sel": ".filters"}, "sort": {"page": G, "sel": ".tools select"}, "thumbs": {"page": G, "sel": ".tools .size"},
    "delete": menu("trash_out"), "copyto": menu("copy"), "rename": menu("rename"), "caption": {"page": G, "sel": ".capt"}, "slides": menu("slides"), "big": {"page": G, "sel": "#grid"},
    "full": {"page": G, "open": ["qd"], "sel": "[data-id=qd] .main.full"}, "tone": {"page": D, "open": ["basic"], "sel": ".aitone"}, "mix": panel("mixer"), "skin": panel("mixer"), "teeth": {"page": "retouch", "sel": ".side.retouch"},
    "denoise": panel("detail"), "flicker": panel("detail"), "burn": panel("basic"), "sharp": panel("detail"), "slider": panel("basic"), "wb": panel("basic"), "bw": panel("basic"),
    "preset": {"page": D, "open": ["presets"], "sel": "[data-id=presets]"}, "preset_new": {"page": D, "open": ["presets"], "sel": "[data-id=presets] .px"}, "colormatch": panel("mixer"), "sync": menu("sync"),
    "crop": {"page": D, "sel": ".strip"}, "mask": {"page": D, "sel": ".strip"}, "spot": {"page": D, "sel": ".strip"}, "shape": {"page": D, "sel": ".strip"}, "curve": panel("curve"), "mixer": panel("mixer"), "grading": panel("grading"),
    "lens": panel("lens"), "transform": panel("transform"), "effects": panel("effects"), "scope": {"page": D, "sel": ".scopes"}, "merge": menu("hdr"), "retouch": {"page": "retouch", "sel": ".side.retouch"},
    "export": menu("export"), "export_tag": menu("export_tag"), "ex_size": xp("x-size"), "ex_name": xp("x-place"), "ex_format": xp("x-file"), "logo": xp("x-mark"), "ftp_up": menu("ftp_up"), "print": menu("print"),
    "outside": menu("outside"), "tab": {"page": "", "sel": "header nav"}, "settings": menu("prefs"), "keys": menu("keys"), "learn": menu("learn"), "account": menu("account"), "undo": {"page": D, "open": ["history"], "sel": "[data-id=history]"},
    "before": {"page": D, "sel": ".under"}, "reset": {"page": D, "sel": ".syncbar"},
}
NODO = {"raw", "burn", "sharp", "preset_new", "colormatch", "curve", "mixer", "grading", "lens", "transform", "effects", "scope", "ex_size", "ex_name", "ex_format", "ex_when", "saved", "account", "hello", "who", "thanks", "dumb", "other"}
out = [{"key": s.key, "name": s.name, "text": TEXT.get(s.key, s.text), "order": bool(s.order), "act": s.key not in NODO, "at": AT.get(s.key)} for s in SKILLS]
z = np.load(os.path.join(ROOT, "autoedit", "models", "tro_ly.npz"))
json.dump({"names": [str(n) for n in z["names"]], "skills": out}, open(os.path.join(ROOT, "app", "assets", "tro_ly.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
t = z["table"]
assert t.dtype == np.int8, t.dtype
with open(os.path.join(ROOT, "ai", "models", "tro_ly.bin"), "wb") as f:
    f.write(np.uint32([t.shape[0], t.shape[1], len(z["names"])]).tobytes() + np.float32([z["scale"]]).tobytes() + z["out"].astype("<f4").tobytes() + z["bias"].astype("<f4").tobytes() + t.tobytes())
print(len(out), "việc; bảng", t.shape, "thiếu trong mạng:", {s.key for s in SKILLS} - set(map(str, z["names"])))
