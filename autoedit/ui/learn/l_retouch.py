"""Bài học: retouch da mặt (tab Retouch)."""
from __future__ import annotations

from autoedit.ui.learn.common import opener, panel, shot, sliders

TITLE, SUB, ICON, TAB = "Retouch ảnh", "Tab Retouch: xoá mụn, làm đều da, tạo khối khuôn mặt", "✨", 3


def chapters(m):
    """Các bài của mô-đun này. Mỗi bước: tiêu đề, giải thích, công cụ được làm sáng, phần app tự diễn."""
    page = m.retouch_tab
    tab = lambda: page.ensure()                             # noqa: E731
    pv = lambda: tab().preview                              # noqa: E731

    def level(i):
        return lambda: (shot(m, "face"), tab().pre_btns[i].click())

    def face(title):
        return opener(tab, title, lambda: (shot(m, "face"), tab().set_view("loupe"), tab().k_mask.setChecked(False)))

    def compare():
        level(1)()
        tab().set_view("lr")

    return [
        {"title": "Bắt đầu", "steps": [
            {"title": "Tab Retouch", "target": pv, "prepare": face("Heal"), "learn": "Tab Retouch",
             "text": "App tự tìm khuôn mặt, chỉ xử lý vùng da, chừa mắt, môi, tóc và quần áo. Hợp với chân dung và ảnh có mặt đủ lớn. "
                     "Mặt quá nhỏ hoặc quay ngang hẳn có thể không được nhận."},
            {"title": "Chọn nhanh", "target": lambda: tab().pre_btns[0].parentWidget(), "also": pv, "prepare": face("Heal"),
             "text": "Bốn mức đặt sẵn cho các công cụ. Chọn nhiều ảnh rồi bấm thì áp cho tất cả.", "items": [
                 ("Tự nhiên", "Nhẹ tay, dùng cho hầu hết ảnh.", lambda: tab().pre_btns[0], level(0)),
                 ("Chân dung", "Da đều hơn, mặt có khối hơn.", lambda: tab().pre_btns[1], level(1)),
                 ("Kỹ (beauty)", "Mạnh nhất, cho ảnh thẻ, ảnh thời trang.", lambda: tab().pre_btns[2], level(2)),
                 ("Ảnh thể thao", "Giữ mồ hôi, vân da, chỉ dọn nhẹ.", lambda: tab().pre_btns[3], level(3))]},
        ]},
        {"title": "Heal: xoá mụn, đốm", "steps": [
            {"title": "Heal", "target": lambda: panel(tab().panels, "Heal"), "also": pv, "prepare": face("Heal"), "learn": "Tab Retouch",
             "text": "Tìm đốm đỏ, vết thâm nhỏ rồi đắp bằng da sạch bên cạnh. Lỗ chân lông và nếp nhăn được giữ.", "items": sliders(tab, [
                 ("Cường độ", "0 là tắt, 100 là xoá hẳn các đốm tìm thấy.", "rt_heal", 100, 0)]) + [
                 ("Độ nhạy", "Cao thì bắt cả đốm mờ, thấp thì chỉ đốm rõ.", lambda: tab().rows["rt_heal_sens"]),
                 ("Cỡ đốm", "Đốm to nhất được coi là mụn, tính theo bề ngang mặt.", lambda: tab().rows["rt_heal_size"]),
                 ("Giữ nốt ruồi", "Đốm đậm, nâu đen được coi là nốt ruồi và để nguyên.", lambda: tab().k_mole)]},
        ]},
        {"title": "Dodge & Burn: đều sáng tối trên da", "steps": [
            {"title": "Dodge & Burn", "target": lambda: panel(tab().panels, "Dodge"), "also": pv, "prepare": face("Dodge & Burn"),
             "text": "San các mảng sáng tối loang lổ mà vẫn còn vân da, khác với làm mịn kiểu nhoè.", "learn": "Tab Retouch",
             "items": sliders(tab, [
                 ("Cường độ", "Mức san. 30 là nhẹ, trên 70 là rất kỹ.", "rt_db", 100, 0),
                 ("Đều màu da", "Bớt chỗ đỏ, chỗ vàng lệch với màu da chung.", "rt_color", 100, 0)]) + [
                 ("Cỡ mảng", "Thấp thì san vết nhỏ, cao thì san cả quầng lớn dưới mắt, bên má.", lambda: tab().rows["rt_db_size"])]},
        ]},
        {"title": "Portrait Volumes: tạo khối", "steps": [
            {"title": "Portrait Volumes", "target": lambda: panel(tab().panels, "Portrait"), "also": pv, "prepare": face("Portrait Volumes"),
             "text": "Sáng gò má, sống mũi, trán và tối hõm má, cạnh hàm, để mặt bớt phẳng khi chụp đèn trực diện.", "learn": "Tab Retouch",
             "items": sliders(tab, [("Cường độ", "Độ mạnh chung. 15 đến 35 là tự nhiên.", "rt_vol", 100, 0)]) + [
                 ("Vùng sáng, Vùng tối", "Tăng giảm riêng phần làm sáng và phần làm tối.",
                  lambda: [tab().rows["rt_vol_hi"], tab().rows["rt_vol_sh"]])]},
        ]},
        {"title": "Làm trắng răng", "steps": [
            {"title": "Làm trắng răng", "target": lambda: panel(tab().panels, "Làm trắng"), "also": pv, "prepare": face("Làm trắng răng"),
             "text": "AI tìm răng của từng người đang cười. Chỉ răng đổi màu, môi và lợi giữ nguyên. Miệng khép thì không có gì để làm.", "learn": "Tab Retouch",
             "items": sliders(tab, [("Cường độ", "Bớt màu vàng. 30 đến 60 là tự nhiên.", "rt_teeth", 100, 0)]) + [
                 ("Độ sáng", "Răng sáng thêm bao nhiêu khi làm trắng. 0 là chỉ bớt vàng.", lambda: tab().rows["rt_teeth_light"])]},
        ]},
        {"title": "Vùng da, so sánh, áp hàng loạt", "steps": [
            {"title": "Vùng da", "target": lambda: panel(tab().panels, "Vùng da"), "also": pv, "prepare": face("Vùng da"), "items": [
                ("Hiện vùng da (O)", "Tô màu vùng app đang xử lý, để kiểm tra trước khi tăng mạnh.", lambda: tab().k_mask,
                 lambda: (level(0)(), tab().k_mask.setChecked(True))),
                ("Gồm cả tai và cổ", "Làm thêm da ngoài khuôn mặt, tránh mặt một màu, cổ một màu.", lambda: tab().k_body)],
             "text": "Xem và mở rộng vùng được chỉnh."},
            {"title": "So sánh", "target": pv, "demo": compare, "prepare": face("Heal"),
             "text": "Phím <b>\\</b> hoặc các nút chia đôi: xem trước và sau. “Trước” ở đây là ảnh đã chỉnh màu nhưng chưa retouch."},
            {"title": "Áp cho nhiều ảnh", "target": lambda: tab().b_sync.parentWidget(), "prepare": face("Heal"), "hands": False,
             "text": "Chọn nhiều ảnh ở filmstrip rồi bấm <b>Sync</b> để chép phần retouch. <b>Reset</b> chỉ bỏ retouch, giữ nguyên chỉnh màu."},
            {"title": "Retouch khi xuất", "target": None, "learn": "Retouch khi xuất",
             "text": "Muốn cả loạt được retouch cùng một mức mà không phải mở từng ảnh: vào tab <b>Export</b>, mục <b>Retouch</b>, tích bật rồi bấm "
                     "<b>Cài đặt...</b> để chọn mức. Ảnh đã retouch riêng vẫn giữ thiết lập của nó."},
        ]},
    ]
