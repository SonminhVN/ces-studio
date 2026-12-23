# Tab Edit (đang tạm gỡ khỏi app từ 1.4.0)

Ghép thiết kế nhiều lớp kiểu Photoshop. Mã nguồn giữ nguyên để có thể bật lại, nhưng bản phát hành không đóng gói thư mục này
và app không nạp nó.

- Chạy thử: đặt biến môi trường `CES_EDIT_TAB=1` rồi mở app.
- Đưa trở lại hẳn: đổi `EDIT` thành `True` trong `ui/tabs.py`. Spec của PyInstaller đọc cùng biến môi trường đó, nên khi đóng gói cũng phải đặt nó.
- Ảnh đã có thiết kế từ bản cũ (`.autoedit/edit/<tên ảnh>.apd`) vẫn được ghép khi xuất: phần dựng nằm ở `design/`, vẫn đi kèm app.

Kiến trúc chung của app: `KIEN_TRUC.md` ở thư mục gốc.

## File

`edit_module.py` giữ lớp `EditModule`; các mixin cùng thư mục: `menus` (bảng lệnh + phím tắt), `layer_ops`, `transform`, `selection_paint`, `select_ops`, `adjust_canvas`, `doc_io`, `quick_ops`, `view_ops`, `tools_extra` (bộ điều khiển công cụ chuột).

## Thiết kế (tab Edit)
- `design/compose.py`: một `Document` gồm nhiều `Layer`. Lớp `kind="photo"` là ảnh đã chỉnh ở Develop. Lớp này luôn dựng lại từ ảnh gốc, nên không mất chất lượng.
- `EditModule` tự lưu `.apd` sau mỗi thao tác. Khi xuất JPG, `pipeline.render(..., compose=path)` ghép thiết kế vào ảnh.
- Nhập PSD qua `psd.read()` rồi `compose.from_psd()`. Xuất PSD qua `compose.export_psd()`.

## Dựng theo vùng nhìn (tab Edit, `ui/edit/canvas.py`, `design/compose.py`)
- `compose.render(..., view=(x, y, w, h))` chỉ dựng một vùng (toạ độ đã nhân tỉ lệ). `RenderContext.off` / `full`: `_place(..., off=)` trừ gốc vùng vào phép biến đổi, mask (`_mask_f`), khung ảnh (`L.box`) và gradient của lớp màu cũng tính theo gốc này.
- `view_safe(doc)` = False khi có lớp **Dissolve** hoặc **Gradient Overlay** (hai thứ tính theo cả khung lớp): khi đó dựng cả tài liệu như cũ.
- `PsCanvas._plan_render`: khi phần đang thấy (+ lề `VIEW_MARGIN` 25 %) < `VIEW_PART` (55 %) tài liệu thì dựng theo vùng, ở tỉ lệ `min(1, zoom × dpr)`, trần 4 MP (1,4 MP khi đang kéo). `qimg_view` / `qimg_off` cho biết ảnh đang có ứng với vùng nào; `paintEvent` vẽ đúng chỗ, eyedropper trừ `qimg_off`. Cuộn / kéo ra ngoài vùng đã dựng -> `_ensure_view()` dựng lại.
- Ảnh chính: `photo_premul(photo, f)` giữ bản thu nhỏ 1, 1/2, 1/4... (mipmap) theo đối tượng ảnh; `_layer_content` chọn mức nhỏ nhất vẫn ≥ độ phân giải cần vẽ.
- `PsCanvas._render_doc` dựng phần nằm dưới lớp đang chọn một lần rồi nhớ (`_under`, khoá là `compose.fingerprint`), các lần sau chỉ dựng tiếp phần trên (`compose.render(onto=...)`). Kết quả trùng tuyệt đối với dựng đủ. Thêm trường mới ảnh hưởng tới cách dựng lớp thì phải đưa vào `Layer.FIELDS`.
- Tự lưu `.apd`: `EditModule._autosave` nén PNG ở luồng nền (`compose.encode`, nhớ theo mảng trong `_PNG_CACHE`), xong mới ghi file ở luồng giao diện. Vì vậy **không sửa tại chỗ** `L.src` / `L.mask["img"]` của lớp đã `commit`: luôn gán mảng mới, History cũng dựa vào điều này.
- `_is_empty(L)`: lớp pixel trong suốt hoàn toàn (vừa tạo) bị bỏ qua; kết quả cache theo (id lớp, phiên bản, id ảnh nguồn).
- Phím kiểu Photoshop: `wheelEvent` (lăn = cuộn, Ctrl / Alt + lăn = zoom, `_clamp_pan`), Alt + kéo chuột phải (`drag["kind"] == "bsize"`, `_brush_drag`), `[` `]` / Shift+`[` `]`, phím số -> `EditModule.quick_opacity`, Alt+`[` `]` -> `select_near`.
- So sánh dựng theo vùng với dựng cả ảnh trên ~90 file PSD mẫu: trùng nhau, chỉ lệch ≤ 3 % ở vài điểm ảnh do làm tròn nội suy.

## Mẫu thao tác trong tab Edit
Mọi thao tác sửa tài liệu theo cùng một khuôn:

```python
def my_action(self):
    L = self.active()
    if not self._editable(L):          # kiểm tra lớp bị khoá / không hợp lệ, có báo lỗi
        return
    ...                                # sửa self.doc / L
    self.commit("Tên bước trong History")   # lưu History + vẽ lại + hẹn tự lưu .apd
```

## Thêm lệnh, bộ lọc, công cụ cho tab Edit
- **Lệnh menu / phím tắt**: thêm một dòng `("Tên", hàm, "Phím")` vào `_menu_table()` trong `menus.py`. Lệnh tự có trong Ctrl+F và bảng phím tắt. Phím người dùng tự đổi lưu ở `config["app"]["edit_keys"]` theo đường dẫn "Menu › Mục", nên đổi tên lệnh là mất phím riêng của lệnh đó.
- **Bộ lọc / phép chỉnh màu**: viết hàm `f(rgb, a, v) -> (rgb, a)` (float 0..1) trong `design/filters.py`, khai báo thông số trong `ADJUSTMENTS`, thêm khoá vào `FILTER_MENU` hoặc `ADJUST_LAYERS`. Hộp thoại, xem trước, lớp chỉnh màu và panel Properties tự dựng từ bảng thông số (`param_form.py`).
- **Công cụ**: thêm vào `TOOL_GROUPS` (`toolbar.py`), trang tuỳ chọn trong `OptionsBar`, rồi viết bộ điều khiển trong `tools_extra.py` (`press / move / release / draw / leave`), hoặc một chế độ của `paint.Stroke` nếu là loại cọ.
- **Thông số bán kính tính theo px của tài liệu**: hàm xem trước nhận tỉ lệ và tự nhân, đừng dùng px màn hình.
- Lớp chứa pixel của riêng một ảnh có `Layer.auto` = `"retouch"` (nét sửa) hoặc `"photo_px"` (bản pixel của ảnh); `compose.drop_photo_pixels` bỏ chúng khi đem thiết kế sang ảnh khác.

## Giao diện

- Edit dùng `PS_CSS` trong `ui/edit/controls.py`, kiểu Photoshop: nền `#323232`, màu nhấn `#1473e6`, nút bo tròn. Nút biểu tượng dùng `IconButton` (tự vẽ, không qua stylesheet), nhóm chọn một dùng `IconGroup`, đầu panel dùng `PanelHead`, dòng trạng thái dùng `TextLine`.
- Giữ cho tab Edit nhẹ:
  - Chữ hay đổi (trạng thái, tên ảnh) để trong `TextLine`; `QLabel.setText` làm cả cửa sổ sắp xếp lại.
  - `OptionsBar` tự đặt chỗ các trang, không dùng layout, cùng lý do trên.
  - Rê chuột chỉ vẽ lại vùng quanh vòng cọ (`PsCanvas._hover_update`); đừng gọi `canvas.update()` không tham số trong lúc rê.
  - `LayersPanel._fill_row` và `HistoryPanel.refresh` so với lần trước rồi mới sửa. Thêm thứ mới vào dòng lớp thì thêm vào `sig`.
