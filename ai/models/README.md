# Mô hình chỉ bản Rust dùng

- `scene_lite0.onnx`: EfficientNet-Lite0 của Google MediaPipe (Apache-2.0), đổi từ `autoedit/models/scene_efficientnet_lite0.tflite` bằng `tools/doi_tflite_onnx.py`, bỏ lớp đoán nhãn, trọng số float16. Dùng để nhận cảnh cho AI Auto Tone và nhận khoảnh khắc.
- `face_landmarks.onnx`: 478 điểm trên khuôn mặt, MediaPipe Face Landmarker (Apache-2.0), đổi từ `autoedit/models/face_landmarks.tflite` bằng `tools/doi_tflite_onnx.py`, trọng số float16. Dùng để tìm viền môi khi trắng da.
- `tone.bin`: các bảng số của AI Auto Tone, gói bằng `tools/goi_tone.py` từ `lut3d_fivek.npz` (Image-Adaptive 3D LUT, Apache-2.0), `ai_tone_ces.npz`, `scene_indoor.npz` và `scene_portrait.npz` (tự huấn luyện). Xem `autoedit/models/README.txt`.
- `moment.bin`: bảng số nhận khoảnh khắc ảnh bóng đá (tự huấn luyện), gói bằng `tools/goi_khoanh_khac.py` từ `autoedit/models/moment.npz`.
- `face_mark.onnx`: nét riêng của khuôn mặt (SFace, OpenCV Zoo, Apache-2.0), `players.bin`: số đo áo, tóc, quần để so cầu thủ; gói bằng `tools/goi_cau_thu.py`.
- `face_moods.onnx`: 52 biểu cảm từ các điểm trên mặt, MediaPipe Face Landmarker (Apache-2.0), đổi từ `autoedit/models/face_blendshapes.tflite` bằng `tools/doi_tflite_onnx.py`. Dùng để không coi người đang hét, cười to là nhắm mắt.
- `tro_ly.bin`: bộ não của trợ lý (tự huấn luyện, `tools/day_tro_ly.py`), gói bằng `tools/goi_tro_ly.py`.

Các mô hình khác lấy thẳng từ `autoedit/models/`.
