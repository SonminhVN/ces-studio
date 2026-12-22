"""File thiết kế của module Edit.

    psd      đọc / ghi Photoshop PSD (lớp ảnh, chữ, nhóm, mask, hiệu ứng, blend if)
    filters     bảng ADJUSTMENTS: mọi phép chỉnh màu và bộ lọc (numpy), không phụ thuộc giao diện
    psd_adjust  đổi lớp chỉnh màu trong PSD <-> thông số của filters
    inpaint     content-aware fill (PatchMatch) và heal (trộn liền mép)
    compose  mô hình tài liệu nhiều lớp + dựng ảnh (blend, mask, layer style, chỉnh màu lớp), lưu .apd
"""
