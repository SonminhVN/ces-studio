"""Trợ lý nhỏ trong app: trả lời câu hỏi về tính năng, dẫn tới đúng nút, làm thay theo lệnh. Chạy hoàn toàn trên máy.

    ../../ai/helper.py   bộ não: hiểu câu tiếng Việt (có dấu, không dấu, viết tắt) và chọn việc; tìm trong sách hướng dẫn
    skills.py            những việc trợ lý biết: cách người dùng hay hỏi, câu trả lời, nút cần chỉ, cách làm thay
    acts.py              phần làm thay: chọn ảnh, bấm nút, chờ việc chạy nền xong rồi làm bước kế tiếp
    panel.py             khung trò chuyện

Thêm một việc mới: thêm một skill(...) trong skills.py rồi chạy tools/day_tro_ly.py để dạy lại bộ não."""
