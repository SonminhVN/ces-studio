"""Tab Develop (chỉnh màu kiểu Develop của Lightroom Classic).

    develop_tab  lớp DevelopTab: bố cục, các panel chỉnh (Basic, Tone Curve, HSL, Detail...), Before/After
    tools        mixin: công cụ trên ảnh (Crop, Spot, Red Eye, Mask brush / gradient)
    library      mixin: History, Snapshots, Presets, Copy / Paste / Sync
    preview      khung ảnh xem trước (render nền, zoom, overlay công cụ)
    colorsync_ui mixin: Đồng bộ màu giữa các ảnh khác góc máy
    colormatch_ui mixin: khối Khớp màu + nút AUTO ở Color Mixer
    copy_dialog  hộp Copy / Sync Settings
    keys         phím tắt kiểu LrC
    widgets      widget vẽ tay kiểu LrC: thanh kéo, panel thu gọn, công tắc, histogram
"""
