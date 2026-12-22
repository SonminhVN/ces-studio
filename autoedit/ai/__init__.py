"""Mô hình AI (file trong autoedit/models, chạy bằng OpenCV DNN, không cần thư viện khác).

    people   tìm người (YOLOX-Nano, dự phòng HOG)
    segment  tách người khỏi nền (U²-Net human seg, fp16) — Xoá nền / Tách người ở tab Edit
    faceai   dò mặt (YuNet) + 478 điểm / biểu cảm (MediaPipe) -> độ mở mắt, hướng đầu, nụ cười
"""
