# Quản lý ai được dùng CES Studio

Ai cũng tải và cài được app, nhưng mở lên phải nhập **mã thành viên** do bạn cấp. Danh sách người và máy nằm trong một Google Sheet của bạn. Miễn phí, chỉ cần tài khoản Google.

## Cài một lần (khoảng 10 phút, làm trên máy tính)

1. Vào **sheets.new** để tạo một bảng tính trống, đặt tên ví dụ "Thành viên CES Studio".
2. Chọn **Tiện ích mở rộng → Apps Script** (Extensions → Apps Script). Xoá hết chữ đang có, mở file `may_chu.gs` bằng Notepad, chép toàn bộ rồi dán vào, bấm biểu tượng **Lưu**.
3. Quay lại bảng tính, tải lại trang (F5). Chờ vài giây, trên thanh menu hiện thêm mục **CES Studio**. Chọn **CES Studio → Cài đặt lần đầu**.
4. Google hỏi quyền: chọn tài khoản của bạn. Nếu hiện "Google chưa xác minh ứng dụng này" thì bấm **Nâng cao → Đi tới ...**, rồi **Cho phép**. Lời cảnh báo hiện ra vì đây là mã bạn tự dán, không phải ứng dụng đã đăng ký với Google; mã chỉ đọc và ghi trong bảng tính này. Cho phép xong, chọn **Cài đặt lần đầu** thêm một lần nữa. Bảng có ba trang mới: **Thành viên**, **Máy**, **Cài đặt**.
5. Quay lại trang Apps Script, bấm **Triển khai → Triển khai mới** (Deploy → New deployment). Bấm bánh răng cạnh "Chọn loại", chọn **Ứng dụng web** (Web app), rồi chọn:
   - Thực thi dưới dạng (Execute as): **Tôi** (Me)
   - Người có quyền truy cập (Who has access): **Bất kỳ ai** (Anyone). Đừng chọn "Bất kỳ ai có Tài khoản Google".
6. Bấm **Triển khai**, chép **địa chỉ ứng dụng web** (kết thúc bằng `/exec`), mở địa chỉ đó trong **cửa sổ ẩn danh** của trình duyệt (Ctrl+Shift+N). Trang hiện một dòng bắt đầu bằng `CES1` là đúng. Nếu hiện trang đăng nhập Google thì quyền truy cập ở bước 5 chưa phải "Bất kỳ ai": vào **Triển khai → Quản lý các bản triển khai**, bấm biểu tượng **bút chì**, đổi **Người có quyền truy cập** thành **Bất kỳ ai** rồi bấm **Triển khai**. Địa chỉ giữ nguyên.
7. **Gửi dòng `CES1 ...` đó cho người làm app.** Dòng này không phải bí mật. Bản app dựng với dòng này sẽ đòi mã thành viên.

## Dùng hằng ngày

| Việc | Cách làm |
|---|---|
| Thêm người | **CES Studio → Thêm thành viên...**, gõ họ tên (nhiều người thì cách nhau bằng dấu phẩy). Gửi mã hiện ra cho từng người |
| Khoá một người | Trang **Thành viên**, cột Trạng thái chọn **Khoá**. Mọi máy của người đó hết quyền |
| Khoá một máy | Trang **Máy**, cột Trạng thái chọn **Khoá** |
| Duyệt máy thứ ba | Máy vượt số cho phép hiện **Chờ duyệt** ở trang **Máy**: đổi thành **Cho phép**, app bên kia tự vào trong vòng 20 giây |
| Đổi số máy mỗi người | Trang **Thành viên**, cột Số máy. Số mặc định cho người mới ở trang **Cài đặt** |
| Cho dùng tới một ngày | Trang **Thành viên**, cột Hết hạn, gõ ngày |

App gửi về bảng: mã thành viên, tên máy, mã máy đã băm, số phiên bản, giờ dùng. App không gửi ảnh.

## Cần biết

- Mỗi lần có mạng, app gia hạn thêm **14 ngày** dùng không cần mạng (đổi ở trang **Cài đặt**). Vì vậy một máy bị khoá mà không vào mạng vẫn dùng được tới hết số ngày đó. Muốn khoá có tác dụng nhanh hơn thì giảm số ngày.
- Máy đang mở app mà bị khoá: app báo, cho làm nốt việc đang dở, lần mở sau mới chặn.
- **Đừng chia sẻ bảng tính này cho người khác quyền sửa.** Ai sửa được bảng là cấp được quyền; ai mở được phần Apps Script là lấy được khoá ký.
- Cách này chặn việc chuyền tay app cho người ngoài. Nó không chặn được người biết lập trình cố tình sửa app, nhất là khi mã nguồn đang công khai. Các bản từ 1.6.0 trở về trước không đòi mã.
- Sửa mã `may_chu.gs` về sau: dán bản mới, rồi **Triển khai → Quản lý các bản triển khai → biểu tượng bút chì → Phiên bản mới → Triển khai**, để giữ nguyên địa chỉ cũ.
- Đừng xoá bảng tính hoặc bản triển khai: app không gia hạn được nữa và mọi máy sẽ dừng khi hết số ngày.
