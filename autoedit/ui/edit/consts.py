"""Hằng số dùng chung của tab Edit."""
from __future__ import annotations


PHOTO_SIDE = 2400           # cạnh dài ảnh xem trước của lớp ảnh chính
PAINT_MAX = 4096            # cạnh dài tối đa của lớp vẽ mới
RETOUCH_MAX = 6144          # cạnh dài tối đa của lớp cọ / sửa ảnh (đủ nét cho ảnh máy 24 MP)
MERGE_PIX = 12e6            # số điểm ảnh tối đa khi gộp lớp
HIST_MAX = 50               # số bước History
HIST_BYTES = 1.3e9          # bộ nhớ tối đa cho pixel trong History
