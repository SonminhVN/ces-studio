"""Tab Develop (chỉnh màu kiểu Develop của Lightroom Classic).

    develop_tab   lớp DevelopTab: ảnh đang mở, đổi giá trị thanh, Auto Tone, zoom, Before / After
    layout        mixin: khung của tab (cột trái, vùng ảnh, cột phải, dải phim)
    panels        mixin: các panel chỉnh (Basic, Tone Curve, Color Mixer, Detail...)
    render        mixin: dựng ảnh xem trước ở luồng nền
    tools         mixin: công cụ trên ảnh (Crop, Upright, Spot, Red Eye, kéo trên ảnh)
    mask_ui       mixin: Masking, và hàng đợi AI nhận diện người
    shape_ui      mixin: Nắn dáng, trang thứ hai của ngăn Masking
    library       mixin: History, Snapshots, Presets, Copy / Paste / Sync
    lr_import     mixin: nhập preset Lightroom
    keys, menus   phím tắt kiểu LrC; menu riêng của tab
    colormatch_ui, colorsync_ui, flicker_ui, smartdn_ui
                  khớp màu theo ảnh mẫu, đồng bộ màu giữa các góc máy, khử nháy đèn, khử nhiễu
    preview       vùng xem ảnh: zoom, crop, ghim mask, đốm
    navigator, scope, widgets
                  ô ảnh nhỏ, vectorscope, thanh kéo / panel / histogram
    copy_dialog, get_more, tether
                  hộp Copy / Sync Settings, tải thêm preset, chụp nối máy
"""
