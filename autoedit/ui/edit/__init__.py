"""Tab Edit (ghép thiết kế / PSD kiểu Photoshop).

    edit_module      lớp EditModule: dựng giao diện, menu, nạp ảnh, History, tự lưu, chọn công cụ
    menus            mixin: bảng lệnh (tên, hàm, phím tắt) dựng thành menu, tìm lệnh, đổi phím tắt, ẩn / hiện panel
    layer_ops        mixin: tạo / gộp / sắp xếp / chọn nhiều lớp, lớp chỉnh màu, lớp tô, mask, Layer Style, Tách người
    transform        mixin: Free Transform (một hoặc nhiều lớp), Transform Again, căn / chia đều, lật / xoay, lớp chữ / hình
    selection_paint  mixin: vùng chọn cơ bản, copy / paste, Fill / Stroke, gradient, hoạ tiết, đích vẽ và nét cọ
    select_ops       mixin: Color Range, Focus Area, Grow / Similar, Select and Mask, lưu / nạp vùng chọn, Quick Mask
    adjust_canvas    mixin: chỉnh màu / bộ lọc, Fade, Liquify, Image Size, Trim, Reveal All, xoay canvas
    view_ops         mixin: thước, đường dẫn, lưới, bắt dính, chế độ màn hình, xem từng kênh màu
    doc_io           mixin: nhập PSD / ảnh, khung mẫu, xuất JPG / PNG / PSD
    quick_ops        mixin: thanh thao tác nhanh, menu lớp, menu chuột phải
    paint            động cơ nét cọ: Sampler (nguồn pixel) + Stroke (cọ, tẩy, clone, heal, dodge, smudge...)
    tools_extra      bộ điều khiển công cụ chuột: lasso đa giác / từ tính, object select, pen, patch, thước đo, crop phối cảnh...
    liquify          cửa sổ Liquify (lưới biến dạng)
    param_form       form thông số dùng chung cho hộp thoại bộ lọc và panel Properties (thanh kéo, Curves, dải màu)
    dialogs          Fill, Stroke, Image / Canvas Size, Trim, nhập PSD, tìm lệnh, bảng phím tắt
    layer_style      hộp thoại Layer Style, Blending Options
    consts           hằng số (cỡ ảnh xem trước, số bước và dung lượng History...)
    canvas           PsCanvas: vẽ tài liệu, công cụ chuột, Free Transform
    controls         PS_CSS (giao diện tối) và nút dùng chung: IconButton, IconGroup, ColorButton, PanelHead, TextLine
    toolbar          hộp công cụ bên trái, ô màu chính / nền
    options_bar      thanh tuỳ chọn của công cụ
    layers_panel     panel Layers, ảnh thu nhỏ của lớp và mask
    props_panel      panel Properties, History
    qtdraw           đổi numpy <-> QImage, vẽ chữ và hình
    taskbar          thanh thao tác nhanh dưới ảnh, bảng Chỉnh màu, Blend If
    subject_dialog   cửa sổ Tách người
"""
