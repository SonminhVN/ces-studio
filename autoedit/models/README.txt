yolox_nano.onnx — mô hình nhận diện người YOLOX-Nano (Megvii, giấy phép Apache-2.0)
Nguồn: https://github.com/Megvii-BaseDetection/YOLOX (bản phát hành 0.1.1rc0)
Dùng để: tìm người trong ảnh (auto crop, lọc ảnh quay lưng). Chạy bằng onnxruntime, không có thì OpenCV DNN. Nếu thiếu file này phần mềm tự dùng HOG của OpenCV.

u2net_human_seg.onnx — mô hình tách người U²-Net (bản huấn luyện cho người), giấy phép Apache-2.0
Nguồn: U²-Net (https://github.com/xuebinqin/U-2-Net), file ONNX từ bản phát hành v0.0.0 của rembg
(https://github.com/danielgatis/rembg, MIT). Chạy bằng OpenCV DNN, không cần thư viện khác.
Đã chuyển trọng số sang float16 (thêm nút Cast về float32) để giảm từ 176 MB xuống 88 MB; mặt nạ gần
như y hệt bản gốc (IoU 0,9999 trên ảnh thử).
Dùng để: module Tách người, Xoá nền nhanh, Chọn chủ thể trong tab Edit. Nếu thiếu file này phần mềm dùng
nhận diện người + GrabCut (kém hơn).

pose_mediapipe.onnx — MediaPipe Pose Landmarker (Google), giấy phép Apache-2.0
Nguồn: OpenCV Zoo, https://github.com/opencv/opencv_zoo (models/pose_estimation_mediapipe, Apache-2.0), giữ nguyên file.
Dùng để: Nắn dáng (Develop → Masking → Nắn dáng), tìm 33 điểm khớp và vùng cơ thể của từng người (ai/pose.py). Chạy bằng onnxruntime,
không có thì OpenCV DNN. Thiếu file -> trang Nắn dáng chỉ còn các cọ nắn tay.

skin_multiclass.onnx — MediaPipe Selfie Multiclass 256×256 (Google), giấy phép Apache-2.0
Nguồn: https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite
Đã chuyển từ TFLite sang ONNX, trọng số float16; giá trị giữ nguyên. Kiểu phóng ảnh ghi là "asymmetric" (cho cùng kết quả) để bản Rust đọc được.
Dùng để: Auto trắng da và mask "Da" (ai/skin.py), tìm da mặt và da người. Chạy bằng onnxruntime, không có thì OpenCV DNN.
Thiếu file -> Auto trắng da không có tác dụng.

face_detection_yunet.onnx — mô hình dò mặt YuNet (libfacedetection, Shiqi Yu), giấy phép BSD-3-Clause
Nguồn: https://github.com/ShiqiYu/libfacedetection.train (onnx/yunet_n_320_320.onnx)
Dùng để: dò mặt (lọc ảnh, auto crop). Chạy bằng onnxruntime (Windows: GPU qua DirectML khi máy đo thấy có lợi), không có thì cv2.FaceDetectorYN. Thiếu file -> dùng Haar cũ.

face_sface.onnx — SFace (Yaoyao Zhong, Weihong Deng và cộng sự), giấy phép Apache-2.0
Nguồn: OpenCV Zoo, https://github.com/opencv/opencv_zoo (models/face_recognition_sface/face_recognition_sface_2021dec.onnx).
Đã đổi: trọng số nén về 8 bit (thêm nút Cast, Mul trả lại float32 lúc nạp) để giảm từ 39 MB xuống 10 MB; khả năng phân biệt giữ nguyên
trên ảnh thử. Dùng để: nhận dạng cầu thủ ở tab Culling (ai/players.py), cho 128 số tả mặt để biết hai ảnh có cùng một người không. Chạy
trên máy, không gắn tên. Chạy bằng onnxruntime, không có thì OpenCV DNN. Thiếu file -> chỉ phân biệt theo bộ đồ, hay lẫn người cùng đội.

players_usual.npz — vài số thống kê (trung bình, độ lệch) đo từ một trận bóng, để nhận dạng cầu thủ khi thư mục có ít ảnh
(library/players.py). Không chứa ảnh, không chứa số tả mặt của ai.

face_landmarks.tflite, face_blendshapes.tflite — MediaPipe Face Landmarker (Google), giấy phép Apache-2.0
Nguồn: gói face_landmarker.task (float16, v1) của MediaPipe:
https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
(face_landmarks_detector.tflite -> face_landmarks.tflite; face_blendshapes.tflite giữ nguyên tên)
Dùng để: 478 điểm trên mặt + biểu cảm -> độ mở mắt, hướng đầu, nụ cười khi lọc ảnh. Viền môi cho Auto trắng da (ai/lips.py). Chạy bằng
cv2.dnn.readNetFromTFLite (cần OpenCV 4.8 trở lên).

lut3d_fivek.npz — "Image-Adaptive 3D LUT" (Hui Zeng, Jianrui Cai, Lida Li, Zisheng Cao, Lei Zhang,
IEEE TPAMI 2020), bản sRGB huấn luyện có cặp trên MIT-Adobe FiveK (chuyên gia C). Giấy phép Apache-2.0
(bản sao: LICENSE_lut3d_fivek.txt). Nguồn: https://github.com/HuiZeng/Image-Adaptive-3DLUT
(pretrained_models/sRGB/LUTs.pth + classifier.pth). Đã đổi sang .npz (3 bảng 33×33×33 + trọng số CNN),
không đổi giá trị; đọc file .pth bằng bộ giải mã chỉ cho phép tensor, không cần PyTorch.
Dùng để: nút "AI Auto Tone" (Develop → Basic, Ctrl+U, Quick Develop). Chạy bằng numpy (engine/ai_tone.py).
Thiếu file -> dùng Auto Tone thuật toán cũ.

scene_efficientnet_lite0.tflite — EfficientNet-Lite0 (ImageNet, 1000 lớp), bản float32 của Google MediaPipe
Image Classifier. Giấy phép Apache-2.0. Nguồn:
https://storage.googleapis.com/mediapipe-models/image_classifier/efficientnet_lite0/float32/1/efficientnet_lite0.tflite
Dùng để: AI Auto Tone nhận diện loại cảnh (engine/ai_scene.py). Thiếu file -> bỏ phần nhận diện cảnh.

ai_tone_ces.npz — bộ dự đoán độ sáng "phong cách CES" cho AI Auto Tone, tự huấn luyện từ 858 ảnh ban đã chỉnh
(Ridge + Gradient Boosting, xuất sang mảng numpy, không cần scikit-learn khi chạy). Thiếu file -> AI Auto Tone
dùng lut3d_fivek.npz (bản v1).

denoise_x2.onnx — mô hình khử nhiễu và phục hồi nét của Smart Denoise, tự huấn luyện (12 lớp, 446.000 tham số, 1,6 MB).
Học để cho ra kết quả như SRVGGNetCompact của Real-ESRGAN (Xintao Wang, BSD-3-Clause; bản phát hành v0.2.5.0: realesr-general-x4v3
và realesr-general-wdn-x4v3 trộn 50/50), mô hình app dùng tới bản 1.8.1, nhưng nhanh hơn khoảng mười lần. Ảnh học: ảnh ISO cao của
ban điều hành, và ảnh sạch của ban được thêm hạt giả. File chỉ chứa trọng số, không chứa ảnh.
Dùng để: Smart Denoise cho ảnh ISO cao (engine/smartdn.py). Đầu vào 1×3×H×W (H, W chẵn), đầu ra to gấp đôi. Chạy qua ai/upnet.py:
GPU (Windows, onnxruntime + DirectML) khi có lợi, không thì bộ tính Rust (native/src/restore.rs), rồi onnxruntime, OpenCV DNN.
Thiếu file -> chỉ còn khử nhiễu thường.

crop_x2.onnx — mô hình phục hồi nét sau crop, tự huấn luyện, cùng cấu trúc với denoise_x2.onnx.
Học từ hai nguồn: kết quả của RealESRGAN_x2plus (Xintao Wang, BSD-3-Clause, bản phát hành v0.2.1) trên ảnh của ban, và ảnh nét của ban
được làm mờ, thu nhỏ rồi yêu cầu dựng lại đúng bản nét. File chỉ chứa trọng số, không chứa ảnh.
Dùng để: phục hồi nét sau crop (engine/cropai.py). Thiếu file -> hai thanh trong ngăn Crop không có tác dụng.

highlight.onnx — mô hình phục hồi vùng cháy, tự huấn luyện (U-Net 6 tầng, 977.000 tham số, trọng số float16).
Cách làm tham khảo từ các nghiên cứu dựng ảnh HDR từ một ảnh (Eilertsen và cộng sự, "HDR image reconstruction from a single exposure using
deep CNNs", 2017): đoán phần sáng vượt khung ở chỗ bị cắt. Không dùng mã hay trọng số của họ. Ảnh học: 2.200 ảnh Open Images (Google;
nhãn CC BY 4.0, ảnh CC BY 2.0) và 380 ảnh của ban, được phơi thừa giả rồi cắt như máy ảnh, mô hình phải đoán lại phần đã cắt. File chỉ chứa trọng số, không chứa ảnh.
Dùng để: thanh Vùng cháy (AI) trong Develop (engine/highlight.py). Đầu vào 1×6×H×W (RGB hiển thị và mức bị cắt của từng kênh, H và W chia
hết cho 32), đầu ra 1×3×H×W: số nấc sáng bị mất. Đo trên 63 ảnh không dùng để học: sai số độ sáng ở vùng cháy 0,41 còn 0,18 nấc. Thiếu file -> thanh không có tác dụng.

scene_portrait.npz — bộ nhận ảnh chân dung (chụp mẫu, ảnh cưới), chỉ bản 2.x dùng. Tự huấn luyện như scene_indoor.npz: 560 ảnh chân dung,
    620 ảnh thể thao, ảnh có người khác của Open Images và 475 ảnh giải, ảnh sự kiện của CES. Chỉ có bộ trọng số, không có ảnh nào.

scene_indoor.npz — bộ phân biệt ảnh trong nhà / ngoài trời, tự huấn luyện (hồi quy logistic trên đặc trưng của
scene_efficientnet_lite0.tflite). Ảnh học: 640 ảnh Open Images (Google; nhãn CC BY 4.0, ảnh CC BY 2.0) và ảnh của ban.
File chỉ chứa 1280 trọng số, không chứa ảnh. Dùng để: AI Auto Tone chừa vùng sáng cho ảnh trong nhà
(engine/ai_scene.py, hàm indoor). Thiếu file -> chỉ nhận qua preset.

tro_ly.npz — mạng hiểu câu của trợ lý, tự dạy bằng tools/day_tro_ly.py từ các mẫu câu viết tay trong ui/helper/skills.py. Không dùng dữ liệu
hay mô hình của ai khác. Đầu vào: câu chia thành từ, cặp từ và cụm 3 chữ cái; đầu ra: người dùng đang muốn việc nào.
Dùng để: trợ lý, phím F2 (ai/helper.py). Thiếu file -> trợ lý chỉ còn tìm trong sách hướng dẫn.

moment.npz — bộ nhận khoảnh khắc ảnh bóng đá, tự huấn luyện (hồi quy logistic trên đặc trưng của scene_efficientnet_lite0.tflite và 46 số đo
hình học: người, bóng, dáng, màu áo). Ảnh học: hai album futsal của giải, ảnh gốc sân đêm, một album sân cỏ và một giải chạy bộ của ban điều hành.
File chỉ chứa trọng số, không chứa ảnh. Dùng để: mục Khoảnh khắc ở Lọc hỗ trợ (ai/moment.py). Thiếu file -> mục này bị khoá.

teeth.onnx — mô hình khoanh răng quanh miệng, tự huấn luyện (U-Net nhỏ, 59.551 tham số). Ảnh học: ô miệng cắt từ ảnh của ban; nhãn của mặt thẳng lấy
từ chính luật tìm răng trong ai/teeth.py, nhãn của mặt nghiêng được duyệt bằng mắt. File chỉ chứa trọng số, không chứa ảnh.
Dùng để: làm trắng răng cho khuôn mặt quay nghiêng, khi bộ 478 điểm không đặt được mốc (ai/teeth.py, hàm side; bản 2.0: ai/src/skin.rs). Đầu vào
1×3×96×96 (RGB trừ 0,5), đầu ra 1×1×48×48: độ chắc là răng. Thiếu file -> mặt nghiêng bị bỏ qua như trước.
