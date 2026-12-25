# Mô hình chỉ bản Rust dùng

- `scene_lite0.onnx`: EfficientNet-Lite0 của Google MediaPipe (Apache-2.0), đổi từ `autoedit/models/scene_efficientnet_lite0.tflite` bằng `tools/doi_tflite_onnx.py`, bỏ lớp đoán nhãn, trọng số float16. Dùng để nhận cảnh cho AI Auto Tone và nhận khoảnh khắc.
- `face_landmarks.onnx`: 478 điểm trên khuôn mặt, MediaPipe Face Landmarker (Apache-2.0), đổi từ `autoedit/models/face_landmarks.tflite` bằng `tools/doi_tflite_onnx.py`, trọng số float16. Dùng để tìm viền môi khi trắng da.
- `tone.bin`: các bảng số của AI Auto Tone, gói bằng `tools/goi_tone.py` từ `lut3d_fivek.npz` (Image-Adaptive 3D LUT, Apache-2.0), `ai_tone_ces.npz` và `scene_indoor.npz` (tự huấn luyện). Xem `autoedit/models/README.txt`.
- `moment.bin`: bảng số nhận khoảnh khắc ảnh bóng đá (tự huấn luyện), gói bằng `tools/goi_khoanh_khac.py` từ `autoedit/models/moment.npz`.

Các mô hình khác lấy thẳng từ `autoedit/models/`.
