"""Xử lý ảnh thuần (numpy / OpenCV / Pillow, không phụ thuộc Qt).

    core          đọc / ghi ảnh, cấu hình mặc định, auto màu theo ảnh mẫu, logo, dò mặt
    fastjpeg      đọc nhanh ảnh nhúng trong JPG (thumbnail / preview) cho lưới ảnh
    develop       thiết lập Develop kiểu Lightroom (Basic, Tone Curve, HSL, Detail...) + áp lên ảnh
    devlocal      chỉnh cục bộ: mask (brush / gradient / chủ thể / bầu trời), spot, mắt đỏ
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
    subject       tìm vùng chủ thể (mặt, người, vùng nổi bật) để chấm nét khi lọc
    grade         cầu nối tới phần chỉnh màu Develop viết bằng Rust (native/src/dev.rs)
"""
