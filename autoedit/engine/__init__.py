"""Xử lý ảnh thuần (numpy / OpenCV / Pillow, không phụ thuộc Qt).

    core          đọc / ghi ảnh, cấu hình mặc định, auto màu theo ảnh mẫu, logo, dò mặt
    fastjpeg      đọc nhanh ảnh nhúng trong JPG (thumbnail / preview) cho lưới ảnh
    develop       thiết lập Develop kiểu Lightroom (Basic, Tone Curve, HSL, Detail...) + áp lên ảnh
    devlocal      ống kính, Transform / Upright, spot, mắt đỏ
    masking       Masking: ghép vùng, chỉnh màu và ánh sáng riêng trong vùng (automask: vùng do AI chọn)
    denoise       đo nhiễu, khử nhiễu thường (+ smart_params cho Smart Denoise khi nhiễu nhẹ)
    smartdn       Smart Denoise: AI khử nhiễu + phục hồi nét, lưu bản đã khử cạnh ảnh
    flicker       Smart Deflicker: dò và khử nháy đèn (flickermap: phần lệch theo vùng; evenlight: cân sáng đều trong từng ảnh)
    colorsync     đồng bộ màu và sáng giữa các ảnh khác góc máy (so theo chất liệu: áo, da, cỏ)
    colormatch    khớp màu theo ảnh mẫu + auto_balance (nút AUTO của Color Mixer)
    watermark     watermark chữ / ảnh khi xuất
    merge         Photo Merge: HDR (AlignMTB + Mertens), Panorama (cv2.Stitcher), HDR Panorama
    accel         tăng tốc GPU (OpenCL UMat) cho làm mờ / lọc, tự đo trước khi bật
    ai_tone       AI Auto Tone: mô hình mở Image-Adaptive 3D LUT chạy bằng numpy
    colorprofile  preset màu đo từ ảnh mẫu + hiệu chỉnh màu theo đời máy
    cropping      khung crop: tỉ lệ có sẵn, cắt ảnh theo khung
    photocache    kết quả AI của từng ảnh cất trên đĩa
    region        dựng riêng vùng đang nhìn ở độ nét gốc khi phóng to
    retouch       Heal, Dodge & Burn, Portrait Volumes
    raw           ảnh RAW: đọc JPG nhúng để xem, giải mã 16 bit để chỉnh
    lrpreset      đọc preset Lightroom (colorlut: bảng màu 3D của Profile)
    subject       tìm vùng chủ thể (mặt, người, vùng nổi bật) để chấm nét khi lọc
    native        nạp thư viện Rust; grade: phần chỉnh màu Develop viết bằng Rust (native/src/dev.rs)
"""
