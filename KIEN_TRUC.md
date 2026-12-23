# Kiến trúc mã nguồn CES Studio (cho developer)

Tài liệu dành cho người bảo trì hoặc nhận bàn giao code. Hướng dẫn sử dụng app nằm ở `HUONG_DAN.md`.

## 1. Tổng quan

- Ngôn ngữ: Python 3.11+ (đang dùng 3.13). Giao diện: PySide6 (Qt 6). Xử lý ảnh: numpy, OpenCV, Pillow.
- Mô hình AI: dò mặt, dò người và Smart Denoise chạy bằng `onnxruntime` (`ai/ort.py`; Windows có thêm DirectML), thiếu thư viện này thì về OpenCV, kết quả như nhau. Các mô hình còn lại (`.tflite`, tách người) chạy bằng `cv2.dnn`. Danh sách thư viện: `requirements.txt` (thêm `anthropic` cho Trợ lý AI, `rawpy` để đọc RAW; thiếu hai thư viện này app vẫn chạy).
- Vài việc nặng viết bằng Rust trong `native/` (mục *Phần Rust*). Thiếu thư viện đó thì mọi việc quay về Python, kết quả như nhau, chỉ chậm hơn.
- Tên app ở `autoedit/__init__.py`: `APP_NAME` = "CES Studio", `APP_SUB` = "Ban điều hành Thể thao Nhân văn CES" (dòng nhỏ trên tên ở logo chữ góc trên trái). Thư mục cài, tên exe và khoá registry đều là `CES Studio`. Tên cũ "AutoPhotoDesk" (tới 1.0.1) chỉ còn trong phần chuyển dữ liệu: `core._upgrade()` và hai bộ cài.
- Đọc **JPG và RAW**, xuất JPG / PNG / TIFF / WebP / AVIF. Ảnh gốc không bao giờ bị sửa: mọi chỉnh sửa lưu thành dữ liệu (JSON / `.apd`) rồi dựng lại khi xem hoặc xuất.
- Hai cách chạy:
  - Giao diện: `python run_gui.py` (hoặc `Chay_Giao_Dien.bat`).
  - Dòng lệnh, không giao diện: `python -m autoedit.app ...` (hoặc `Chay_Lien_Tuc.bat`).

## 2. Sơ đồ package

```
autoedit/
  portable.py       bản CES Studio Lite: tab bị lược, file tạm và cài đặt nằm cạnh app
  sysmem.py         RAM của máy, phần app đang dùng, giới hạn RAM trong Cài đặt; follow_app() cho tiến trình phụ
  disk.py           đổi tên / thay / xoá file có chờ khi file bận (Windows), dọn file tạm, giữ cache trong mức GB
  paths.py          mọi đường dẫn cố định: APP_ROOT, CONFIG_PATH, MODELS_DIR, ASSETS_DIR, model(), asset()
  app.py            chạy dòng lệnh (theo dõi thư mục, xử lý hàng loạt bằng ProcessPoolExecutor)
  engine/           xử lý ảnh thuần, KHÔNG import Qt (dùng được ở tiến trình phụ và dòng lệnh)
    core.py           cấu hình mặc định (DEFAULT_CONFIG, load_config), đọc / ghi ảnh (load_image, load_u8 giải mã nhanh cỡ nhỏ), sRGB <-> linear, auto màu, logo
    fastjpeg.py       đọc nhanh thumbnail / preview nhúng trong JPG
    raw.py            ảnh RAW: JPG nhúng để xem (preview, header), giải mã 16 bit bằng LibRaw để chỉnh (develop)
    native.py         cầu nối tới thư viện Rust (ghép lớp, cọ, thu ảnh, đọc đầu file)
    develop.py        thiết lập Develop kiểu Lightroom (DEFAULTS, nhóm thanh) + áp lên ảnh
    devlocal.py       ống kính, Transform / Upright, Spot, mắt đỏ, mask cục bộ
    denoise.py        đo nhiễu, khử nhiễu thường
    smartdn.py        Smart Denoise: mô hình AI khử nhiễu + phục hồi nét, bản đã khử lưu ở .autoedit/denoise
    colorprofile.py   preset màu đo từ ảnh mẫu, hiệu chỉnh màu theo đời máy (presets/cameras.json)
    colormatch.py     "Khớp màu theo ảnh mẫu": hồ sơ màu (presets/match/*.json) + giải Temp/Tint/HSL cho 1 ảnh
    watermark.py      watermark chữ / ảnh kiểu Watermark Editor của LrC (dùng khi xuất)
    merge.py          Photo Merge: HDR, Panorama, HDR Panorama
    accel.py          tăng tốc GPU (OpenCL) có đo trước khi bật
    flicker.py        dò và khử nháy đèn (ảnh lệch sáng trong loạt, sọc trong ảnh)
    flickermap.py     phần nháy đèn lệch theo vùng khi sân có nhiều đèn: canh chuyển động giữa các ảnh, bản đồ EV nhỏ
    lrpreset.py       đọc preset và thiết lập Lightroom (.xmp, .lrtemplate, .dng, metadata trong JPG)
    colorlut.py       bảng màu 3D dùng làm Profile: đọc từ preset Lightroom, lưu ở presets/profiles, nội suy nhanh
    icc.py            hồ sơ màu sRGB / Adobe RGB / Display P3 khi xuất
    region.py         dựng riêng vùng đang nhìn ở cỡ gốc cho preview Develop / Retouch khi phóng to
    retouch.py        tab Retouch: tìm mặt, mask da, Heal, Dodge & Burn, Portrait Volumes
    ai_assist.py      Trợ lý AI: gọi Claude (thư viện anthropic), kiểm tra + kẹp thông số trả về
    ai_tone.py        AI Auto Tone: 3D LUT + mô hình phong cách CES -> đích độ sáng cho Auto Tone (toàn khung rồi tới mặt; đích riêng cho ảnh trong nhà); learn() ghi lại chỗ người dùng sửa
    ai_scene.py       nhận diện cảnh (EfficientNet-Lite0) + khuôn mặt + trong nhà / ngoài trời (scene_indoor.npz), dùng cho ai_tone
    ai_style.py       StyleMemory: học gu người dùng từ các lần chỉnh lại thanh (presets/ai_style.json)
    autocrop.py       khung crop theo người / mặt
  ai/               mô hình AI (file trong autoedit/models)
    people.py         tìm người (YOLOX-Nano, dự phòng HOG)
    ort.py            mở mô hình ONNX bằng onnxruntime (CPU hoặc DirectML), đo thời gian
    segment.py        tách người khỏi nền (U²-Net human seg, bản fp16)
    faceai.py         dò mặt (YuNet) + 478 điểm / biểu cảm (MediaPipe) -> độ mở mắt, hướng đầu, nụ cười
  library/          thư viện ảnh và luồng xử lý
    catalog.py        Item (một ảnh: sao, nhãn, crop, edit, phân tích...) + Catalog (lưu .autoedit/catalog.json)
    cull.py           chấm điểm nét / mặt / mắt, lý do loại, nhóm ảnh lặp, xếp hạng trong nhóm
    jobpool.py        JobPool: nhóm tiến trình chạy việc nặng, có hàng ưu tiên, nhận việc theo RAM còn trống, tự mở lại khi có tiến trình sập, tự đóng khi rảnh
    pipeline.py       analyze_job (phân tích 1 ảnh), tone_job / mix_job (Auto cho loạt ảnh), dup_sig_job, render / export_job (dựng ảnh cuối)
    iptc.py           đọc / ghi caption, từ khoá... (IPTC-IIM + XMP) vào JPG, không nén lại
    copier.py         chép file gốc an toàn (.part, trùng tên), dùng cho Ingest / Live Ingest / Ctrl+Y
    cards.py          nhận ra thẻ nhớ đang cắm (thư mục DCIM, ổ tháo được)
    ingest.py         đọc thẻ, gộp RAW + JPG + XMP thành một tấm, lập kế hoạch chép, sổ ảnh đã nhập (presets/da_nhap.txt)
    ftp_in.py         nhận ảnh từ máy chủ FTP: Remote (kết nối, liệt kê), Puller (luồng nền, tải tiếp, chờ file ghi xong)
    rename.py         đổi tên / chuyển ảnh hàng loạt kèm mọi file đi theo, hoàn tác
    naming.py         quy tắc tên file chung: legal() theo Windows, tidy() theo cài đặt của người dùng (bỏ dấu, khoảng trắng)
    exporter.py       thiết lập xuất ảnh: tên file, thư mục, định dạng, cỡ, làm nét, metadata
    ftpup.py          upload FTP
  design/           file thiết kế của tab Edit
    psd.py            đọc / ghi PSD, PSB (tự viết): lớp, nhóm, mask, chữ, hiệu ứng, blend if
    psd_adjust.py     đổi lớp chỉnh màu của PSD <-> {"type", "params"} của filters
    filters.py        bảng ADJUSTMENTS: mọi phép chỉnh màu / bộ lọc (numpy); ADJUST_LAYERS, FILTER_MENU quyết định menu
    inpaint.py        content-aware fill (shift-map + belief propagation; dự phòng PatchMatch nhiều tầng) + heal (trộn liền mép)
    compose.py        Document / Layer, dựng ảnh nhiều lớp (27 blend mode, mask, clipping, layer style), lưu .apd
  ui/               giao diện PySide6
    splash.py         màn hình khởi động + run() (điểm vào của run_gui.py): nạp sẵn mô hình AI ở luồng nền, dựng sẵn tab, giữ ít nhất READ_SECONDS
    mainwindow.py     MainWindow: thanh module, tab Culling (lưới, panel trái, preview), menu, phím tắt
    folder_io.py      mixin của MainWindow: mở thư mục, thêm ảnh, quét Live Ingest ở luồng nền
    main_jobs.py      mixin của MainWindow: phân tích nền, lọc, Full Auto, xuất, FTP
    common/           dùng chung: theme, widgets, shell, dialogs, jobs, tour (lớp phủ hướng dẫn) + tours (nội dung), hovercard + hovertext (thẻ mô tả khi rê chuột), quotes (câu nói ở màn hình khởi động)
    prefs/            cửa sổ Cài đặt: __init__ (DEFAULTS, get), window (PrefsDialog), ops (PrefsMixin của MainWindow: áp dụng, âm báo, mở app ngoài, khởi động lại)
    culling/          tab Culling: cull_panel, quick_develop, big_preview, color_dialogs, merge_dialog, copy_dialog, caption,
                      ingest_dialog, rename_dialog, print_dialog, slideshow, ftp_browser (cây thư mục FTP);
                      mixin của MainWindow: photo_ops, file_ops (menu File), ingest_ops, ftp_receive, collect (Quick Collection, bộ sưu tập, bộ lọc)
    develop/          tab Develop: develop_tab (DevelopTab) + menus (thanh menu riêng), tether (chụp nối máy), tools, library, keys, colormatch_ui, flicker_ui, smartdn_ui, lr_import (mixin), get_more, ai_panel, preview, widgets
    edit/             tab Edit: edit_module (EditModule) + 10 mixin, canvas, paint, liquify, controls, toolbar, options_bar, layers_panel, props_panel, layer_style, qtdraw, param_form, dialogs, taskbar, subject_dialog
    retouch/          tab Retouch: retouch_tab (kế thừa DevelopTab)
    export/           tab Export: export_tab, form (các mục thiết lập), watermark_dialog
    learn/            chế độ Learn: session, player, picker, demo + bài học l_import / l_develop / l_edit / l_retouch / l_export
  models/           yolox_nano.onnx, u2net_human_seg.onnx (fp16), restore_srvgg.onnx, face_detection_yunet.onnx, face_landmarks / face_blendshapes.tflite
  assets/           logo CES, icon app, ui/ (mũi tên, dấu tích, tay nắm thanh kéo dạng PNG + @2x)
tools/kiem_tra_nhanh.py   tự kiểm tra sau khi sửa code (mục 6)
```

Mỗi package con có `__init__.py` mô tả ngắn từng file. Đọc các docstring đó trước khi mở file.

### Quy tắc phụ thuộc (import một chiều)

```
ui       ──>  design, library, ai, engine, paths
library  ──>  design, ai, engine
design   ──>  engine   (+ ai.segment, import trong hàm, khi tự tách lại người lúc xuất)
engine   ──>  numpy / OpenCV / Pillow   (+ ai.people / ai.faceai, import trong hàm, cho auto crop và mask chủ thể)
ai       ──>  paths
```

- `engine`, `ai`, `library`, `design` **không được import Qt**. Phân tích, xuất và Auto cho loạt ảnh chạy ở tiến trình phụ (`library/jobpool.JobPool`); bản dòng lệnh dùng ProcessPoolExecutor.
- Chỗ `engine` hoặc `design` cần AI thì import **bên trong hàm**. Làm vậy để tránh vòng import và để file mô hình chỉ được nạp khi thật sự dùng.
- Trong `ui`, các tab gần như không import lẫn nhau: chúng gọi qua `MainWindow` (thuộc tính `main`). Phần dùng chung đặt ở `ui/common`.
  - Ngoại lệ duy nhất: cửa sổ xem lớn của Culling dùng lại `HistogramWidget` của `ui/develop/widgets.py`.
- Import luôn viết tuyệt đối: `from autoedit.engine import core`.

## 3. Luồng dữ liệu

### Mở thư mục / Ingest
1. `MainWindow.open_folder(dir)` tạo `Catalog(dir)`. Dữ liệu của phiên nằm ở `<dir>/.autoedit/`:
   - `catalog.json`: mọi Item.
   - `edit/<tên ảnh>.apd`: thiết kế của tab Edit.
   - Cache thumbnail.
2. Ảnh mới được đưa vào `JobPool` (`MainWindow.pool`), chạy `pipeline.analyze_job(path, cfg)`:
   - tìm người;
   - tính auto crop;
   - dò mặt, chấm mắt (`faceai`);
   - chấm nét và lý do loại (`cull.analyze` / `cull.verdict`).
3. Kết quả ghi vào `Item.analysis`, `score`, `cull_ok`, `auto_crop`. `faceai.AI_VERSION` thay đổi thì ảnh cũ được phân tích lại.

`ui/folder_io.py`: luồng giao diện **không chạm vào file**. Luồng nền lưu catalog cũ, nạp catalog mới, `scan`, đọc EXIF (`read_meta_st`, 12 luồng với ổ chậm, 2 luồng với ổ nhanh) rồi gửi gói qua `queue`; `_drain` nhận mỗi lượt ≤ 25 ms, thêm vào lưới ≤ `STEP` ảnh một lần. `_fgen` tăng mỗi lần đổi thư mục, gói của lần cũ bị bỏ; `drop_analysis()` huỷ phân tích còn xếp hàng. `poll_ingest` cũng quét ở luồng nền. `Catalog.save(background=True)` chụp trạng thái ở luồng gọi, tuần tự hoá và ghi ở luồng nền.

### Lọc ảnh (tab Culling)
- `ui/culling/cull_panel.py` đọc `cfg["cull"]` và vẽ biểu đồ phân bố từ `Item.analysis`. Bấm "Chạy lọc" thì gọi `main_jobs` để đánh dấu `auto_reject`.
- Ảnh lặp được nhóm bằng `cull.group_items`. Trong mỗi nhóm, `cull.group_rank` xếp ảnh theo thứ tự: nét trước, mắt sau. Ảnh có biểu cảm được miễn tiêu chí mắt.

### Chỉnh màu (tab Develop)
- Thiết lập của từng ảnh là một dict `Item.edit`. Các khoá mặc định nằm ở `engine/develop.py`.
- Preview và file xuất đi qua cùng một hàm, `pipeline.render()`, nên ảnh xem và ảnh xuất luôn khớp nhau. Thứ tự xử lý:
  1. bù màu theo máy;
  2. auto màu;
  3. lens;
  4. transform;
  5. spot / mắt đỏ;
  6. chỉnh tay;
  7. mask;
  8. crop;
  9. nét / vignette / grain;
  10. thiết kế tab Edit (`.apd`);
  11. logo.
- **Preview nhanh** (`develop_tab.py`):
  - `get_base()` cache ảnh nền (đã bù máy + auto màu) theo (ảnh, cạnh, thiết lập auto), tối đa 10 bản, khoá `_CACHE_LOCK` vì dùng từ 2 luồng. Cần cạnh nhỏ hơn mà đã có bản lớn thì chỉ thu nhỏ bản lớn.
  - Lúc kéo thanh: dựng ở `drag_side` (1000 → 820 → 680 → 560 px), `_adapt_drag` tự hạ / nâng để mỗi khung ~45 ms.
  - Mở ảnh: `placeholder_image()` hiện ngay preview nhúng trong JPG (luồng `ppool`); sau khi dựng xong, `_prefetch` nạp sẵn ảnh trước / sau (luồng `xpool`).
- **Phím tắt Develop** (`keys.py`): `shortcut_map()` trả về danh sách (phím, hàm). `MainWindow._shortcuts` đăng ký chúng thành QShortcut chỉ bật khi đang ở Develop (`_dev_only_sc`, bật / tắt trong `_dev_keys`), và tạm gỡ phím trùng của QAction Culling (P, Ctrl+=, Ctrl+-) để Qt không báo "ambiguous" rồi bỏ qua cả hai.
- **Zoom bằng chuột** (`preview.py`): nhấp không kéo (dưới `CLICK_SLOP` px) phát `zoomRequest`; `zoom_at(z, pos)` giữ điểm nhấp nằm yên dưới con trỏ.
- **Khớp màu theo ảnh mẫu** (`engine/colormatch.py`):
  - `band_stats()` đo mỗi kênh trong 8 kênh Color Mixer (trọng số tam giác giống hệt `np.interp` của engine): hue trung bình vòng tròn, độ bão hoà, L; cộng a*b* của vùng gần trung tính. `build_profile()` gộp nhiều ảnh mẫu thành hồ sơ.
  - `match()` giải WB trước (Newton 2 biến, vùng trung tính chọn 1 lần rồi giữ cố định), rồi HSL bằng Gauss-Newton có ridge với **Jacobian giải tích** (mỗi điểm ảnh dịch theo tổng có trọng số các thanh, nên trung bình kênh tuyến tính theo 24 thanh). Chênh lệch được nén mềm (`SOFT`, tanh) vì ảnh mẫu thường khác cảnh; `SKIN_GUARD` giữ Hue kênh Đỏ / Cam.
  - `merge_stats()` lưu thêm `spread` (độ dao động "bền" MAD x 1,4826 giữa các ảnh mẫu, theo từng kênh và vùng trung tính). `_deadzone()` bỏ phần chênh nằm trong `DEADZONE` (1,5) lần độ dao động: ảnh đã đúng tông thì gần như không đổi.
  - Ảnh dựng thử bằng chính `dv.apply_global`, nên kết quả khớp với cách app dựng ảnh thật. Cỡ giải 420 px, ~0,2–0,5 s / ảnh.
  - Hồ sơ **có sẵn** nằm ở `autoedit/assets/match/*.json` (chỉ đọc, đi kèm exe), khoá `"@<tên file>"`, tên hiển thị lấy từ trường `name`. Hồ sơ người dùng ở `presets/match/`. `list_profiles()` trả về cả hai; panel Presets hiện chúng ở nhóm `MATCH_GROUP` ("Có sẵn · Theo ảnh mẫu"), nhấp thì gọi `color_match(key, items)`.
  - Thêm hồ sơ có sẵn mới: đo bộ ảnh bằng `build_profile(paths, "<tên hiển thị>")`, bỏ trường `sources`, lưu vào `autoedit/assets/match/<tên_ascii>.json`.

**Preview khi phóng to** (`engine/region.py`): ảnh nền luôn ≤ `BASE_SIDE`; khi mức zoom cần nét hơn, `_view_spec()` cho vùng đang thấy + tỉ lệ, `region.render()` cắt đúng vùng đó (kèm lề cho phép làm mờ rộng) và chạy cùng công thức với lúc xuất. Đại lượng của cả ảnh (cạnh dài, mức sáng nền Dehaze, ngưỡng Masking, vị trí Vignette, mask) truyền qua `region.View`, tham số `view` của `apply_global` / `apply_output` / `apply_masks`: **thêm thanh mới có dùng thống kê hoặc toạ độ toàn ảnh thì phải xét `view`**. Phần trước chỉnh màu (`pipeline.before_color`) tính một lần trên cả ảnh, giữ ở `region.Source`. `DevPreview.sharp` là vùng nét phủ lên ảnh nền. `request(..., view=True)`: chỉ đổi zoom / vị trí. Hẹn giờ dựng ảnh không được khởi động lại khi đang chạy, nếu không kéo nhanh sẽ không có khung nào.

**Tab Retouch**: `ui/retouch/retouch_tab.py` kế thừa `DevelopTab`, thay cột phải; thiết lập là các khoá `rt_*` trong `edit`, chạy ở đầu `before_color`.
Preset Lightroom: `engine/lrpreset.py` (`scan`, `read_photo`, `convert`; thêm khoá mới ở `PAIRS`) đổi khoá Camera Raw sang khoá Develop; giao diện ở `ui/develop/lr_import.py`. Hue của Color Grading phải qua `lab_hue` vì engine dùng góc Lab. Bảng RGB trong profile: `engine/colorlut.py` đổi thành `Lut` (luôn về sRGB); `Found.keep()` lưu ra `presets/profiles/<mã>.npz` và `edit["profile"] = "lut:<mã>"`, nên sync, snapshot, xuất ảnh chạy như profile có sẵn. `scan()` ghép preset với profile ở file khác theo UUID (`_link`) và bỏ bản trùng. Tab Edit (Color Lookup) dùng chung `colorlut.lookup`. Gói có sẵn: `assets/packs/the_thao.json`. Get more: danh mục `assets/packs/get_more.json`, giao diện `ui/develop/get_more.py`; `url` trống thì mở trang tác giả để người dùng tự tải. Preset cài từ đây mang khoá `pack` để gỡ được.
Retouch khi xuất: `retouch.for_export(edit, es)` thay phần `rt_*` của từng ảnh lúc tạo job (không ghi vào ảnh). Nút Cài đặt của tab Export gọi `RetouchPage.start_session(...)`; xong thì quay lại tab Export (`open_at("retouch")`). Trong phiên này `RetouchTab.draft` khác None và `self.item` là **bản sao** của ảnh (`_stand_in`), nên mọi thao tác không đụng ảnh thật.

**Smart Deflicker**: `engine/flicker.py` đo (`analyse`) và khử (`apply`, chạy đầu `base_auto`, trước auto màu). `ui/develop/flicker_ui.py`: `FlickerService` (main.flicker) gom loạt chụp, dò ở luồng nền, ghi vào `it.extra["flicker"]`; `FlickerMixin` gắn khối Smart Denoise + Smart Deflicker vào panel Detail. Khoá trong `edit`: `flicker_amt` (mức) và `flicker` (số đo riêng của ảnh, không copy sang ảnh khác mà đo lại). `analyse` thử mô hình theo hàng trước; phần còn sót trên 20% thì `_by_area` thay bằng bản đồ `fix["map"]` (JPEG base64, 6–10 KB). History / Snapshot không chép số đo (`LibraryMixin._state`), lúc quay lại thì lấy từ `it.extra`.

**Smart Denoise**: thiết lập chỉ có `sd_amt` (mức khử) và `sd_sharp` (phục hồi nét), nên copy / sync / preset được. `engine/smartdn.py`: `make(path)` đo rồi khử một ảnh, lưu JPG ở `.autoedit/denoise/<tên>.<crc>.jpg` (ảnh sạch: file `.clean` rỗng), hoặc ở thư mục cache người dùng chọn (`roots()`, tiến trình phụ gọi `use(cfg)` trước); `find()` tra bản đã khử; `apply()` hoà ảnh gốc với bản đó theo hai thanh, chạy đầu dây chuyền trước khử nháy và chỉnh màu. Đổi cách xử lý thì tăng `VERSION`. `ui/develop/smartdn_ui.py`: `DenoiseService` (`main.sdn`) xếp hàng, chạy ở **một tiến trình riêng kiểu spawn** (driver card đồ hoạ sập thì app vẫn sống, chạy lại bằng CPU); `SmartBox` là khối nút + thanh dùng chung cho Develop và Quick Develop. Ảnh nào có `sd_amt` mà chưa có bản đã khử thì `on_edit_changed` tự xếp hàng; `export_items` chờ dò nháy và khử xong mới xuất. `run_gui.py` phải gọi `freeze_support()` trước khi nạp gì khác.

**Vectorscope**: `ui/develop/scope.py`. `scope_data()` chạy ở luồng dựng ảnh cùng `histogram()` (chỉ khi khối đang mở), `VectorScope` vẽ bảng 128 × 128. Trạng thái nằm ở `cfg["app"]["scope"]` (Retouch: `scope_retouch`).

**Cột trái Culling**: `PanelColumn` (`ui/common/shell.py`) xếp panel từ trên xuống, panel không bao giờ thấp hơn nội dung của nó, thiếu chỗ thì cuộn cả cột. **Mở / thoát**: `MainWindow.open_window()` (đầy màn hình hoặc F11 như lần trước), `confirm_exit()` hỏi khi thoát và liệt kê việc đang chạy.

### Thẻ mô tả khi rê chuột
- `ui/common/hovercard.py`: `HoverCards` (`main.cards`) hỏi vị trí chuột 8 lần mỗi giây, không lọc sự kiện của cả app. Lời mô tả lấy theo thứ tự: bài Learn của tab đang mở (so theo widget đích), `toolTip`, rồi `hovertext.py` (theo chữ trên nút). **Thêm công cụ mới** thì thêm một dòng vào bài Learn, hoặc đặt `toolTip` với dòng đầu là tên. Trong lúc hiện thẻ, `toolTip` của widget được cất tạm để Qt không hiện thêm khung của nó.

### Learn (học trên ảnh demo)
- `ui/learn/session.py`: `Session` cất cfg, thư mục, tab, ảnh đang xem; chép ảnh demo ra thư mục tạm (`demo.py` tạo 14 ảnh từ `assets/demo/demo.jpg`), chặn `save_cfg` để thiết lập nháp không ghi ra đĩa; `end()` trả lại hết. `main.learn` khác None khi đang học. Tiến độ ở `cfg["app"]["learn"]`.
- `player.py`: `LearnTour` kế thừa `common/tour.Tour` (chương, mục lục, tự kéo thử, khoét lỗ để bấm được công cụ đang sáng). `picker.py`: hộp chọn mô-đun.
- Mỗi bài là một file `l_<mô-đun>.py` có `TITLE, SUB, ICON, TAB, chapters(m)`. **Đổi tên / dời một công cụ thì sửa bài tương ứng.** Mục `learn` của mỗi trang là một đoạn tên đề mục trong HUONG_DAN.md.

### Thiết kế (tab Edit)
- `design/compose.py`: một `Document` gồm nhiều `Layer`. Lớp `kind="photo"` là ảnh đã chỉnh ở Develop. Lớp này luôn dựng lại từ ảnh gốc, nên không mất chất lượng.
- `EditModule` tự lưu `.apd` sau mỗi thao tác. Khi xuất JPG, `pipeline.render(..., compose=path)` ghép thiết kế vào ảnh.
- Nhập PSD qua `psd.read()` rồi `compose.from_psd()`. Xuất PSD qua `compose.export_psd()`.

### Xuất / FTP
- `pipeline.export_job` dựng ảnh rồi ghi file. `job["export"]` là thiết lập tab Export (`library/exporter.py`, khoá trong `EXPORT_DEFAULTS`, lưu ở `cfg["export"]`; thiếu khoá thì lấy theo `cfg["output"]` cũ).
  - Thu nhỏ ảnh gốc trước khi dựng (nhanh). Phóng to (nếu bỏ Don't Enlarge) sau khi dựng.
  - Sau đó lần lượt: `output_sharpen`, `filter_exif`, `icc` đổi không gian màu và nhúng hồ sơ (`engine/icc.py`), `encode` (JPG / WebP / AVIF / PNG / TIFF, 8 hoặc 16 bit; giới hạn dung lượng dò nhị phân chất lượng), `write` (ghi `.part` rồi đổi tên).
- Giao diện `ui/export/`: `export_tab.py` (nhóm ảnh, preset, xem trước, chạy), `form.py` (các mục thiết lập; ô nào ứng với khoá nào nằm ở một bảng duy nhất), `watermark_dialog.py`. Tab chỉ được dựng khi mở lần đầu. `export_shortcut()` (Ctrl+Shift+E) xuất luôn với thiết lập cũ; chỉ mở tab khi `cfg["export"]` còn trống hoặc `cfg["export_ui"]["ask"]` bật.
- Xem trước dùng đúng `export_job` nhưng không ghi file. Nhiều preset một lượt: xếp hàng, xong preset này mới tới preset sau.
- `JobsMixin.export_items(items, opts, force, es)`:
  - `_plan_export` tính file đích (`out_path` = `exporter.export_dir` + `exporter.file_name`) và xử lý trùng tên.
  - `force=True` (người dùng bấm): hỏi khi trùng. `force=False` (tự động): ghi đè bản xuất cũ của chính ảnh.
- Nếu bật FTP, `ftpup` upload. Trạng thái cập nhật vào `Item.status` / `Item.ftp`.
- Preset xuất người dùng ở `cfg["export_presets"]`.
- Watermark: `engine/watermark.py` (không Qt, chạy ở tiến trình xuất).
  - `apply(rgb, spec, logo_path)` gắn chữ (PIL + font trên máy, `font_index()`) hoặc ảnh, có bóng đổ, opacity, size, inset, anchor, rotate.
  - `export_job` gắn sau `output_sharpen`.
  - Watermark người dùng ở `cfg["watermarks"]`; watermark có sẵn ở `watermark.BUILTIN`.
  - `es["watermark"] == "auto"` là logo CES (cách gắn cũ, `core.apply_logo` trong `render`).
  - Giao diện: `ui/export/watermark_dialog.py` (`WatermarkEditor`).

### Ảnh RAW (`engine/raw.py`)

- Lưới, xem trước, lọc và AI dùng **JPG máy ảnh nhúng sẵn** (`header`, `preview`): nhẹ như ảnh JPG. Develop, Retouch, Edit và lúc xuất mới giải mã RAW thật (`develop`: 16 bit, trả về ảnh float có thể vượt 1.0 ở vùng sáng để thanh Highlights kéo lại được).
- `_match` đo đường cong màu từ JPG nhúng để ảnh RAW mở ra giống màu máy ảnh; không có JPG nhúng thì dùng `_plain_look`.
- File RAW không bao giờ bị ghi. Caption nằm ở `.xmp` cùng tên (`iptc.sidecar`).
- RAW + JPG cùng tên là một tấm: `Catalog._pair` ẩn bớt một file theo `cfg["app"]["live"]["raw_jpg"]`; `Catalog.mates(path)` trả về file đi kèm để chép / xoá cùng.

### Phần Rust (`native/`, `engine/native.py`)

- `blend.rs`, `lib.rs`: ghép lớp, chỉnh màu theo bảng, cọ, thu nhỏ cho canvas tab Edit. `area.rs`: thu ảnh kiểu INTER_AREA. `head.rs`: đọc giờ chụp, máy, cỡ ảnh, vị trí JPG nhúng của hàng nghìn file cùng lúc.
- Build: `python tools/build_native.py` (cần cargo). Thư viện nằm ở `autoedit/native/`, không đưa vào git; GitHub Actions build lại mỗi lần phát hành.
- Đổi chữ ký hàm hoặc cấu trúc `Head` thì tăng `ABI` ở **cả** `lib.rs` lẫn `engine/native.py`: thư viện cũ sẽ bị bỏ qua thay vì đọc sai bộ nhớ.
- Chạy với `CES_NO_NATIVE=1` để thử đường Python. Hai đường phải cho cùng kết quả (`tools/kiem_tra_nhanh.py` có so).

### RAM

- `sysmem.free()` là RAM app còn được dùng: theo máy, và theo `app.ram_limit` nếu người dùng đặt. `JobPool.submit(fn, ..., mb=...)` khai trước việc cần thêm bao nhiêu MB; pool chỉ cho chạy khi đủ chỗ. Hết RAM (`MemoryError`) hoặc tiến trình sập thì việc đó được làm lại **một mình** một lần. `pipeline.export_cost()` ước lượng cho một lượt xuất: sửa engine làm tốn RAM hơn thì phải sửa số này.
- Xuất ảnh dựng theo từng dải (`develop.each`, `bands`), và ghi đè lên mảng cũ khi được phép (`own=True`). `render_stages` nhận ảnh trong một danh sách `[img]` để bỏ bản gốc sớm. Thêm bước mới thì tránh `.copy()` và mảng tạm cỡ cả ảnh.
- `ui/memory.py` (`main.memory`) xem RAM mỗi 2 giây, sắp hết thì bỏ bớt các bộ nhớ đệm. Bộ nhớ đệm mới phải tính theo byte và lấy mức từ `sysmem.share()`.
- Tiến trình phụ gọi `sysmem.follow_app()` để tắt theo app; nhóm tiến trình tự đóng khi rảnh.

### Bản Lite (`autoedit/portable.py`, `tools/dong_goi_lite.py`)

- `autoedit.LITE` bật bằng `assets/lite.txt` (spec tạo khi đóng gói với `CES_LITE=1`) hoặc biến môi trường `CES_LITE=1`. Tab Edit và Retouch thay bằng `OffTab`.
- Mọi thứ app ghi đều nằm trong thư mục của nó. GitHub Actions chạy thử từ file zip rồi so thư mục cài đặt và registry của máy để chắc không để lại gì.

### Copy / Sync / Preset Develop
- Hộp chọn: `ui/develop/copy_dialog.py` (`GroupDialog`), bố cục 4 cột lấy từ `develop.COPY_LAYOUT`.
- Mục lá là tên nhóm `GROUPS` hoặc mục con `COPY_ITEMS` (exposure, sharpen, hsl...). `develop.item_keys` / `merge` / `subset` nhận cả hai loại.
- `expand_items` đổi nhóm cũ (tone, presence...) ra mục con, nên preset và lựa chọn cũ vẫn dùng được.
- Lựa chọn lưu ở `cfg["develop_ui"]`.

### Độ mượt
- `ui/common/smooth.py`:
  - `SmoothScroller` (cuộn có hoạt ảnh ease-out, tăng tốc khi lăn nhanh, touchpad theo pixel) được `apply_all(widget)` gắn cho mọi vùng cuộn.
  - `WheelGuard` (cài cho QApplication) chuyển nấc lăn của ô chọn / ô số chưa focus và thanh trượt (khi panel vừa cuộn) về vùng cuộn chứa nó.
  - Widget / hộp thoại mới có vùng cuộn thì gọi `smooth.apply_all(self)` cuối `__init__`.
- `ThumbCache.scaled()` cache thumbnail đã thu nhỏ đúng cỡ ô × devicePixelRatio. Delegate vẽ bằng `_draw_thumb`, không scale lúc vẽ.
- Catalog tách `catalog.json` (trạng thái, ghi mỗi lần tự lưu, vài ms) và `analysis.json`.
  - `analysis.json` chỉ ghi khi `id(it.analysis)` đổi: phân tích luôn được thay object mới, không sửa tại chỗ — giữ quy ước này.
  - Ghi ở luồng nền, tối đa mỗi `ANALYSIS_EVERY` giây. `autosave(final=True)` khi đóng ghi đủ và chờ luồng nền.
  - Không dùng `dataclasses.asdict` (chậm) mà dùng `item.__dict__`.

### Activity (góc trên trái) và hiệu ứng zoom
- `ui/common/shell.py`: `ActivityView` nằm trong `ModuleHeader` (thay chỗ tên app khi có việc).
  - API: `set_task(key, text, value, total, cancellable)` / `finish(key, text)` / `remove`; tín hiệu `cancel(key)`.
- `JobsMixin.refresh_activity()` vẽ lại từ bộ đếm `_act(key)` ("an", "ex", "ftp"). Mọi sự kiện gọi `_act_kick()`, kiểu throttle 80 ms: KHÔNG khởi động lại timer đang chạy, nếu không việc dồn dập sẽ không bao giờ cập nhật.
- Huỷ (`cancel_task`):
  - Xuất: `Future.cancel()` các job chưa chạy; `on_exported` nhận mã `CANCELLED`.
  - FTP: `Uploader.clear()`.
  - Phân tích ("an"): huỷ các `Future` trong `_an_futs`; `on_analyzed` nhận `CANCELLED`, ảnh chưa phân tích được phân tích lại lần sau.
- Hiệu ứng zoom:
  - Develop: `DevPreview.zoom_at(animate=True)` lưu khung trước / sau, `paintEvent` vẽ ảnh ở `zoom_lerp_rect` (cỡ theo cấp số nhân, giữ điểm neo).
  - Culling: `PreviewWidget.set_zoom(animate=True)` + `ZoomAnim` (`ui/common/widgets.py`).
  - Trong hiệu ứng chỉ vẽ ảnh, không vẽ ghim / công cụ.

### Ảnh trùng và Stack (`library/cull.py`, `ui/main_jobs.py`, `ui/common/widgets.py`)
- `cull.group_mode(cfg)` -> `off` / `burst` / `dup` (`off` = `group_off`, ô "Ảnh trùng" không tích, mặc định). `group_items` chỉ so mỗi ảnh với **tấm ngay trước** (cùng máy, cách nhau ≤ `dup_window`, mặc định 0,7 s), nhóm dài tối đa `DUP_SPAN` = 10 s. Chế độ `dup` so thêm nội dung bằng `signature2` (16×16 vùng giữa + HOG 4×4×8) và `similarity2`, ngưỡng `DUP_SPLIT` theo độ nhạy.
- Ảnh thư mục cũ chưa có `sig2`: `run_cull` chạy `pipeline.dup_sig_job` ở tiến trình phụ (`bridge.sig` -> `on_sig`) rồi mới gom.
- `_mark_group` ghi vào `Item.extra`: `group`, `group_n`, `group_best`, `stack_top`, `stack_t`, `stack_i` (ảnh tốt nhất đứng đầu). `nostack` = người dùng đã Unstack, lần lọc sau giữ là ảnh lẻ.
- `FilterProxy.stacks_on` ẩn ảnh không phải `stack_top` của stack đang gộp; `expanded` là tập stack đang mở. `lessThan` khi sắp theo giờ xếp cả stack liền nhau, đầu stack trước.
- `ThumbDelegate` vẽ huy hiệu `⧉ n` / `i/n` và 2 khung lệch phía sau; nhấp huy hiệu -> `on_stack`. **Không** đặt thuộc tính tên `flags` cho proxy (đè `QSortFilterProxyModel.flags()`): bộ lọc cờ là `flag_filter`.

### Auto Tone, Color Mixer AUTO, Smart Denoise
- `develop.auto_tone(rgb, edit)`: dò toạ độ (coordinate descent) 6 thanh tone + Vibrance để thống kê sáng (`_tone_stats`, vùng giữa ảnh nặng ×2) tiến tới `auto_targets` (học từ ảnh mẫu LrC của CES). Chi phí `_tone_cost` có phạt nhẹ để không đẩy thanh ra biên; khoảng ở `AUTO_RANGES`.
- **AI Auto Tone v2**: `ai_tone.analyze(rgb)` lấy đặc trưng cảnh + mặt (`ai_scene`), `CESModel` dự đoán các đích độ sáng theo phong cách CES (học từ ảnh ban đã chỉnh, càng lạ thì càng ít tin), cộng độ lệch cá nhân từ `ai_style.StyleMemory`, rồi `develop.auto_tone(..., targets=...)` dò các thanh kéo. Người dùng sửa thanh rồi sang ảnh khác thì `ai_tone.learn()` lưu chênh lệch. `develop.auto_tone` giải hai bước: đo toàn khung trước, mặt nằm ngoài khoảng cho phép (`t.face` .. `FACE_MAX`) mới dò tiếp với `t["frame"]` giữ khung không tối đi. **Trong nhà**: `edit["scene"] == "indoor"` (đặt bởi `dv.scene_of(tên preset)` khi áp preset, cả lúc ingest) thì chắc chắn, không có thì `ai_scene.indoor(emb)`; đích do `_indoor_targets` tính từ chính ảnh (điểm sáng nhất về `INDOOR_TOP`), không dùng trung độ của `CESModel`. File học: `presets/ai_style.json` (đổi chỗ bằng biến môi trường `CES_STYLE_FILE`, dùng khi chạy thử để không đụng dữ liệu thật).
- **Thành phần 3D LUT của AI Auto Tone** (`engine/ai_tone.py`): mô hình Image-Adaptive 3D LUT (Apache-2.0, `models/lut3d_fivek.npz`). `lut_weights` chạy CNN (5 tích chập stride 2 + InstanceNorm + LeakyReLU, tích chập 8×8 cuối) bằng numpy trên ảnh 256×256 -> 3 trọng số; `build_lut` trộn 3 bảng 33³ đánh số [kênh, b, g, r]; `apply_lut` nội suy tam tuyến như `trilinear.c` gốc. `targets(cur)`: trung độ = trung bình (mô hình, `auto_targets`), các đích khác theo `auto_targets`; `auto_tone` gọi `develop.auto_tone(..., targets=...)`. Develop (nút Basic, Ctrl+U) và Quick Develop dùng hàm này. `QuickDevelop.run_tone(items, label)` chạy theo lô: quá `FEW` ảnh thì gửi `pipeline.tone_job` sang `JobPool` với `first=True` (chen trước ảnh đang chờ phân tích), ít ảnh thì tính ở QThreadPool cho khỏi chờ mở tiến trình (nhiều lô song song, `busy("tone")`). `develop.auto_tone` dựng thử khoảng 90 lần mỗi ảnh nên truyền `memo` cho `apply_global` để giữ các bước không đổi; `MainWindow.poll_ingest` gọi nó cho ảnh mới khi `cfg["live"]["ai_tone"]` bật (ô tick trong Quick Develop, các bảng đồng bộ qua `main._quick_devs`). Trọng số .pth gốc được đổi bằng bộ đọc pickle chỉ cho phép tensor (không cần torch); app chỉ đọc .npz.
- `colormatch.auto_balance(rgb, edit, parts=("hue", "sat", "lum"))`: chỉ đặt các thanh HSL thuộc `parts` (không đụng Temp / Tint; Lum kẹp ±20) theo `BALANCED_HUE` (màu ký ức: da, trời, cỏ) và `BALANCED_SAT`. Chỉ kéo dải đang lệch trong ±20° / ±6°, không đẩy hai dải kề nhau ngược chiều.
- `denoise.smart_params(lum, col)` (Smart Denoise khi nhiễu nhẹ, dưới `AI_FROM`): từ mức nhiễu đo ở độ phân giải gốc (`estimate_file`) -> `nr_lum ≈ 0,75 × Auto`, `nr_color`, và làm nét bù chỉ ở viền (`sharp_masking` cao). Hệ số chọn bằng thí nghiệm SSIM so với ảnh sạch.

### GPU (`engine/accel.py`)
- `configure(on)` chỉ bật OpenCL nếu `benchmark()` cho thấy GPU nhanh hơn CPU; ảnh nhỏ hơn `MIN_PIXELS` luôn chạy CPU. `gaussian()` / `sep_filter()` dùng `cv2.UMat` khi bật, nếu lỗi tự quay về CPU.
- `MainWindow.auto_gpu()` đo ngầm một lần cho mỗi card rồi tự bật (`gpu_test` = tên card đã đo, "đang đo" = lần trước sập giữa chừng); người dùng tự đổi trong Cài đặt thì `gpu_by_user` = True và app không tự đổi nữa.
- `MainWindow` gọi `accel.configure(cfg["app"]["gpu"])` lúc khởi động; tiến trình xuất gọi lại trong `export_job` (mỗi tiến trình có trạng thái OpenCL riêng).

- **Dò mặt** (`ai/faceai.py`): file YuNet ghi cứng đầu vào 320 × 320, `_Yunet.session` thay hai con số đó để có phiên cho từng cỡ ảnh. `MainWindow.measure_face_gpu()` gửi `faceai.benchmark` sang tiến trình phân tích ở lần phân tích đầu của mỗi phiên bản, `on_face_gpu` quyết định và ghi `app.face_gpu_test`; `analyze_job` đọc lại qua `pipeline.face_gpu(cfg)`. GPU chỉ có một mà mọi tiến trình cùng dùng, nên điều kiện tính cả số tiến trình. Không bật GPU ở tiến trình giao diện: driver sập thì chỉ mất tiến trình phụ, `JobPool` mở nhóm mới và `on_pool_crash` chuyển dò mặt về CPU.

### Live Ingest (`ui/mainwindow.py`, `library/catalog.py`)
- Cấu hình `cfg["live"]`: `subdirs` (`merge_time` / `merge_name` / `merge_ingest` / `tabs` / `top`), `dup` (`update` / `skip`), `export_prefix`, `preset`, `preset_on`, `copy_on`, `copy_to`.
- `Catalog.scan(recursive)` dùng `os.scandir`, trả thêm danh sách file **bị chép đè** (`changed`, so cỡ + giờ sửa); `refresh(it)` cập nhật rồi phân tích lại, giữ chỉnh màu / cờ / sao.
- Chế độ `tabs`: `sess_tabs` (QTabBar trên lưới) + `FilterProxy.subfolder`. `out_path` thêm `_prefix` (tên thư mục con) khi `export_prefix`.
- `_apply_ingest_preset(items)` áp preset Develop cho ảnh mới (mọi đường nhập: Live, Ingest, mở thư mục).
- **Giữ yên ảnh đang chọn** (`ui/culling/photo_ops.py`): mọi hàm chạy do việc nền (ảnh mới, phân tích xong, xuất xong, FTP) phải có `@steady` hoặc nằm trong `with self.hold_view()`. Hàm này ghim ảnh hiện tại (`FilterProxy.pinned`: vẫn hiện dù không còn hợp bộ lọc / stack, tới khi người dùng sang ảnh khác hoặc tự đổi bộ lọc) và bù thanh cuộn của lưới, các filmstrip để ảnh mốc đứng yên.
- Preset tự áp: đọc bằng `ingest_preset()`, đổi bằng `set_ingest_preset(name, on)` (tự đồng bộ mọi ô chọn). Preset theo ảnh mẫu đi qua `_match_new` -> `DevelopTab.color_match`, chờ nếu loạt trước chưa xong.
- `Catalog.ignored`: ảnh "Chỉ bỏ khỏi danh sách" (Ctrl+Backspace), lưu trong `catalog.json`, `scan` bỏ qua.

### Ingest và nhận FTP (`library/{cards,ingest,ftp_in}.py`, `ui/culling/{ingest_dialog,ingest_ops,ftp_browser,ftp_receive}.py`)
- `cards.CardWatch` là luồng nền xem ổ mới mỗi 2 giây; thấy thẻ thì gọi `ingest_ops`, app mở `IngestDialog` hoặc tự chép nếu `cfg["ingest"]["auto"]`. `open_folder` hỏi `cards.card_of(path)` trước, nên mở nhầm thẻ cũng ra cửa sổ này.
- `ingest.scan` gộp RAW + JPG + XMP cùng tên thành một `Shot`; mọi file của một `Shot` nhận chung một tên mới. `ingest.Job` chép `COPIES` tấm cùng lúc qua file `.part`, ghi `Ledger` khi xong.
- Nguồn FTP: `ingest.scan_ftp` liệt kê bằng `ftp_in.Remote`, trả về `Shot` có đường dẫn trên máy chủ. `Job(server=...)` tải từng tấm về `TMP` trong nơi lưu qua `ftp_in.Pool` (vài kết nối dùng chung, tự nối lại, tự bớt khi máy chủ giới hạn), đọc ngày chụp rồi mới đặt tên và chuyển vào chỗ. Vì chưa biết ngày chụp, số thứ tự theo tên file và `begin` chỉ gọi sau khi tải xong hai tấm. Máy chủ lưu ở `cfg["ingest"]["ftp"]`, tách khỏi bộ thiết lập để mật khẩu không bị chép theo.
- Máy chủ không dùng UTF-8: `Remote` đọc tên theo `latin-1` (giữ nguyên từng byte, ghi vào `encoding` của dict kết nối dùng chung); chỗ hiện tên hoặc đặt tên ở máy đi qua `readable` / `local_name`.
- `ftp_in.Puller`: một kết nối liệt kê, `conns` kết nối tải. File chỉ được tải khi dung lượng đứng yên giữa hai lần liệt kê; tải dở thì tiếp bằng `REST`. Danh sách đã tải nằm trong thư mục ảnh (`load_seen` / `save_seen`). Không có lệnh ghi hay xoá nào gửi lên máy chủ.
- `FtpBrowser(server, remote)` là widget độc lập (đăng nhập + cây thư mục nạp dần), dùng lại được ở cửa sổ khác.

### Cài đặt (`ui/prefs/`)
- Tuỳ chọn mới nằm ở `cfg["prefs"]`, mặc định trong `prefs.DEFAULTS`; đọc bằng `prefs.get(cfg, key)` hoặc `main.pref(key)`. Thẻ dựng bằng `Section` + `bind(widget, "đường.dẫn")`, nên thêm một mục chỉ cần một dòng.
- Bấm OK: `PrefsDialog.changes()` trả về những khoá đã đổi, `apply_prefs(changed)` áp ngay. Mục cần mở lại app (cỡ chữ, màn hình chào) được đọc sớm ở `splash._early_prefs()`, trước khi có QApplication.
- `restart_app()` đặt `splash.AGAIN`; `run_gui.py` mở tiến trình mới sau khi app cũ đã đóng hẳn.
- `edit_outside()` dựng bản đã chỉnh cạnh ảnh gốc, mở app ngoài rồi theo dõi file (`_watch_outside`). Bản JPEG vào danh sách qua `add_photos` với `edit` tắt mọi bước tự động, để màu không bị áp hai lần.

### Chụp nối máy và Quick Collection (`ui/develop/tether.py`, `ui/culling/collect.py`)
- `main.tether` là một buổi chụp đang chạy (None khi không chụp). Ảnh vào bằng Live Ingest hoặc `ftp_in`, `Tether` chỉ gom vào bộ sưu tập, áp màu và chuyển ảnh đang xem. Đang kéo thanh hoặc crop thì chờ.
- Quick Collection và bộ sưu tập ghi ngay trên từng ảnh (`Item.extra`), nên đổi tên hay chuyển thư mục vẫn giữ.

### Chép ảnh và caption (`library/copier.py`, `library/iptc.py`, `ui/culling/photo_ops.py`)
- `_run_files(key, jobs, each, finish)`: chạy việc với file lần lượt ở một luồng nền, đếm trên thanh Activity (`cp` chép ảnh, `cap` ghi caption). `each` trả về chuỗi = lỗi.
- Chép vào thư mục nằm trong thư mục đang mở: `_copy_guard()` thêm bản sao vào `Catalog.ignored` trước khi file xuất hiện, để Live Ingest không nhập lại.
- `iptc.embed(data, fields)` chỉ thay APP13 / APP1-XMP, giữ các khối khác và sửa vị trí ảnh phụ trong MPF; từ SOS trở đi chép nguyên. Mục không có trong `fields` được giữ, mục rỗng là xoá. Sau khi ghi phải cập nhật `it.size` / `it.mtime`, nếu không `scan` coi là ảnh bị chép đè.
- `Item.extra["iptc"]` = thông tin đã đọc; `iptc_local` = chưa ghi được vào file gốc (export và chép ảnh sẽ tự gắn).

### Photo Merge (`engine/merge.py`, `ui/culling/merge_dialog.py`)
- `merge.hdr(imgs, align, deghost)`: `AlignMTB` + `MergeMertens`, khử bóng ma bằng tấm phơi sáng giữa, `_normalize`. `merge.panorama(imgs, projection, crop)`: `cv2.Stitcher` (PANORAMA / SCANS), `crop_valid` cắt viền trống; lỗi trả `MergeError` với lời giải thích tiếng Việt.
- `bracket_sets(paths)` chia bộ bracketing theo `ExposureBiasValue` EXIF cho HDR Panorama.
- `MergeDialog` dựng xem trước ở 900 px trong luồng; `JobsMixin.photo_merge(kind)` chạy bản đầy đủ ở QThreadPool riêng (1 luồng), ghi JPG cạnh ảnh đầu (`merge_dialog.out_path`, không ghi đè), chép EXIF ảnh giữa, nhập vào catalog, chọn ảnh mới, báo trên Activity (`"merge"`).

### Trợ lý AI (`engine/ai_assist.py`, `ui/develop/ai_panel.py`)
- Dùng thư viện chính thức `anthropic` (có trong `requirements.txt`; thiếu thư viện thì panel báo cách cài, phần còn lại của app không ảnh hưởng). Import trong hàm.
- Xác thực: `cfg["ai"]["api_key"]` nếu có, không thì `anthropic.Anthropic()` tự tìm `ANTHROPIC_API_KEY` hoặc phiên `ant auth login`.
- Đăng nhập (`LoginDialog`): khi cửa sổ được kích hoạt lại, đọc clipboard; chuỗi giống key (`looks_like_key`) được dán và kiểm tra ngay bằng `check_key` (`client.models.list(limit=1)`, không tốn credit), đạt thì lưu và đóng. `AiError.kind == "auth"` (thiếu / sai key) khiến panel mở lại hộp đăng nhập rồi tự gửi lại yêu cầu (`retry`). `logged_in(cfg)`: có key, có biến môi trường, hoặc `cfg["ai"]["logged_in"]` (đã đăng nhập thành công với ô trống nhờ `ant auth login`).
- Yêu cầu: `model` (mặc định `claude-opus-5-5`; có `claude-sonnet-5-5`, `claude-haiku-5-5`), `thinking={"type": "adaptive"}`, `output_config={"effort": ..., "format": {"type": "json_schema", "schema": SCHEMA}}`, `max_tokens=16000`. Opus / Sonnet đi qua `client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default")` để máy chủ tự chạy lại trên mô hình khác nếu bị từ chối.
- Nội dung gửi: ảnh preview đã chỉnh (JPEG, cạnh dài ≤ `IMG_SIDE` 1280 px) + thông số đang khác mặc định + yêu cầu; tối đa `HISTORY_TURNS` lượt cũ (chỉ chữ).
- `SCHEMA`: `advice` (chữ), `treatment` (`keep` / `color` / `bw`), `changes` = danh sách `{key, value}` với `key` thuộc `RANGES`. `parse_reply` kẹp giá trị trong khoảng và bỏ khoá lạ; `to_updates` đổi ra khoá develop. Kiểm `stop_reason` (`refusal`, `max_tokens`) trước khi đọc.
- Lỗi API đổi thành `AiError` tiếng Việt theo loại (`AuthenticationError`, `RateLimitError`, hết credit...). Gọi trong `threading.Thread`, kết quả về qua tín hiệu Qt; lượt cũ bị bỏ nếu đã gửi lượt mới (`turn`).
- Áp dụng = `_write` + `_load_controls` + `_commit` -> một bước History, Ctrl+Z được.
- Test không cần key: `ai_test.py` trong thư mục test dựng máy chủ Anthropic giả ở localhost (`ANTHROPIC_BASE_URL`).

### Dựng theo vùng nhìn (tab Edit, `ui/edit/canvas.py`, `design/compose.py`)
- `compose.render(..., view=(x, y, w, h))` chỉ dựng một vùng (toạ độ đã nhân tỉ lệ). `RenderContext.off` / `full`: `_place(..., off=)` trừ gốc vùng vào phép biến đổi, mask (`_mask_f`), khung ảnh (`L.box`) và gradient của lớp màu cũng tính theo gốc này.
- `view_safe(doc)` = False khi có lớp **Dissolve** hoặc **Gradient Overlay** (hai thứ tính theo cả khung lớp): khi đó dựng cả tài liệu như cũ.
- `PsCanvas._plan_render`: khi phần đang thấy (+ lề `VIEW_MARGIN` 25 %) < `VIEW_PART` (55 %) tài liệu thì dựng theo vùng, ở tỉ lệ `min(1, zoom × dpr)`, trần 4 MP (1,4 MP khi đang kéo). `qimg_view` / `qimg_off` cho biết ảnh đang có ứng với vùng nào; `paintEvent` vẽ đúng chỗ, eyedropper trừ `qimg_off`. Cuộn / kéo ra ngoài vùng đã dựng -> `_ensure_view()` dựng lại.
- Ảnh chính: `photo_premul(photo, f)` giữ bản thu nhỏ 1, 1/2, 1/4... (mipmap) theo đối tượng ảnh; `_layer_content` chọn mức nhỏ nhất vẫn ≥ độ phân giải cần vẽ.
- `PsCanvas._render_doc` dựng phần nằm dưới lớp đang chọn một lần rồi nhớ (`_under`, khoá là `compose.fingerprint`), các lần sau chỉ dựng tiếp phần trên (`compose.render(onto=...)`). Kết quả trùng tuyệt đối với dựng đủ. Thêm trường mới ảnh hưởng tới cách dựng lớp thì phải đưa vào `Layer.FIELDS`.
- Tự lưu `.apd`: `EditModule._autosave` nén PNG ở luồng nền (`compose.encode`, nhớ theo mảng trong `_PNG_CACHE`), xong mới ghi file ở luồng giao diện. Vì vậy **không sửa tại chỗ** `L.src` / `L.mask["img"]` của lớp đã `commit`: luôn gán mảng mới, History cũng dựa vào điều này.
- `_is_empty(L)`: lớp pixel trong suốt hoàn toàn (vừa tạo) bị bỏ qua; kết quả cache theo (id lớp, phiên bản, id ảnh nguồn).
- Phím kiểu Photoshop: `wheelEvent` (lăn = cuộn, Ctrl / Alt + lăn = zoom, `_clamp_pan`), Alt + kéo chuột phải (`drag["kind"] == "bsize"`, `_brush_drag`), `[` `]` / Shift+`[` `]`, phím số -> `EditModule.quick_opacity`, Alt+`[` `]` -> `select_near`.
- So sánh dựng theo vùng với dựng cả ảnh trên ~90 file PSD mẫu: trùng nhau, chỉ lệch ≤ 3 % ở vài điểm ảnh do làm tròn nội suy.

### Ảnh JPG hỏng
- `autoedit/__init__.py` bật `PIL.ImageFile.LOAD_TRUNCATED_IMAGES` cho mọi tiến trình. `core.is_truncated()` kiểm dấu FFD9 để cảnh báo.
- Phân tích lỗi thì lưu `Item.extra["err_sig"]` (cỡ + giờ sửa file). `run_cull` bỏ qua ảnh lỗi có chữ ký file không đổi, nên không lặp phân tích lại mãi.

## 4. Các lớp giao diện lớn và cách chia file

| Lớp | File chính | Mixin (cùng thư mục) |
|---|---|---|
| `MainWindow` | `ui/mainwindow.py` | `ui/main_jobs.py` (việc nền) |
| `DevelopTab` | `ui/develop/develop_tab.py` | `tools.py` (công cụ trên ảnh), `library.py` (History, Presets, Sync / Quick Sync, nhớ thiết lập gần đây), `keys.py` (phím tắt kiểu LrC, Lights Out, toàn màn hình, bảng phím tắt Ctrl+/), `colormatch_ui.py` (khối Khớp màu ở Color Mixer) |
| `EditModule` | `ui/edit/edit_module.py` | `menus` (bảng lệnh + phím tắt), `layer_ops`, `transform`, `selection_paint`, `select_ops`, `adjust_canvas`, `doc_io`, `quick_ops`, `view_ops`, `tools_extra` (bộ điều khiển công cụ chuột) |

Một mixin chỉ chứa method, không có `__init__`. Mixin dùng thuộc tính của lớp chính (`self.doc`, `self.canvas`, `self.commit()`...). Khi thêm chức năng, đặt method vào mixin cùng chủ đề. Nếu chức năng cần thuộc tính mới, khởi tạo thuộc tính đó trong `__init__` của lớp chính.

### Mẫu thao tác trong tab Edit
Mọi thao tác sửa tài liệu theo cùng một khuôn:

```python
def my_action(self):
    L = self.active()
    if not self._editable(L):          # kiểm tra lớp bị khoá / không hợp lệ, có báo lỗi
        return
    ...                                # sửa self.doc / L
    self.commit("Tên bước trong History")   # lưu History + vẽ lại + hẹn tự lưu .apd
```

### Thêm lệnh, bộ lọc, công cụ cho tab Edit
- **Lệnh menu / phím tắt**: thêm một dòng `("Tên", hàm, "Phím")` vào `_menu_table()` trong `menus.py`. Lệnh tự có trong Ctrl+F và bảng phím tắt. Phím người dùng tự đổi lưu ở `config["app"]["edit_keys"]` theo đường dẫn "Menu › Mục", nên đổi tên lệnh là mất phím riêng của lệnh đó.
- **Bộ lọc / phép chỉnh màu**: viết hàm `f(rgb, a, v) -> (rgb, a)` (float 0..1) trong `design/filters.py`, khai báo thông số trong `ADJUSTMENTS`, thêm khoá vào `FILTER_MENU` hoặc `ADJUST_LAYERS`. Hộp thoại, xem trước, lớp chỉnh màu và panel Properties tự dựng từ bảng thông số (`param_form.py`).
- **Công cụ**: thêm vào `TOOL_GROUPS` (`toolbar.py`), trang tuỳ chọn trong `OptionsBar`, rồi viết bộ điều khiển trong `tools_extra.py` (`press / move / release / draw / leave`), hoặc một chế độ của `paint.Stroke` nếu là loại cọ.
- **Thông số bán kính tính theo px của tài liệu**: hàm xem trước nhận tỉ lệ và tự nhân, đừng dùng px màn hình.
- Lớp chứa pixel của riêng một ảnh có `Layer.auto` = `"retouch"` (nét sửa) hoặc `"photo_px"` (bản pixel của ảnh); `compose.drop_photo_pixels` bỏ chúng khi đem thiết kế sang ảnh khác.

### Giao diện tối
- Develop dùng `theme.dev_css("#objectName")`, stylesheet kiểu Lightroom. Culling dùng `theme.flat_css(...)`: cùng nền đó, phủ thêm nút phẳng, thanh kéo tròn, ô tích và công tắc xanh. Ảnh mũi tên và dấu tích lấy từ `assets/ui`.
- Edit dùng `PS_CSS` trong `ui/edit/controls.py`, kiểu Photoshop: nền `#323232`, màu nhấn `#1473e6`, nút bo tròn. Nút biểu tượng dùng `IconButton` (tự vẽ, không qua stylesheet), nhóm chọn một dùng `IconGroup`, đầu panel dùng `PanelHead`, dòng trạng thái dùng `TextLine`.
- Biểu tượng được vẽ bằng QPainter: `theme.icon(kind, size, color, hover_color)`. Muốn thêm biểu tượng thì thêm một dòng vào `SHAPES` trong `ui/common/icons.py` (chuỗi nét trên lưới 20 × 20), hoặc một nhánh trong `_draw` nếu hình phức tạp. `icon()` tự nhớ kết quả.
- Giữ cho tab Edit nhẹ:
  - Chữ hay đổi (trạng thái, tên ảnh) để trong `TextLine`; `QLabel.setText` làm cả cửa sổ sắp xếp lại.
  - `OptionsBar` tự đặt chỗ các trang, không dùng layout, cùng lý do trên.
  - Rê chuột chỉ vẽ lại vùng quanh vòng cọ (`PsCanvas._hover_update`); đừng gọi `canvas.update()` không tham số trong lúc rê.
  - `LayersPanel._fill_row` và `HistoryPanel.refresh` so với lần trước rồi mới sửa. Thêm thứ mới vào dòng lớp thì thêm vào `sig`.
- Dải ảnh của Develop, Edit và cửa sổ xem lớn đều tạo bằng `common.widgets.film_strip()`.
- Lưu ý khi sửa stylesheet:
  - Không đặt `min-height:0` cho nút, vì nút sẽ bị bóp mất.
  - Chữ có `&` phải viết `&&`.

## 5. Đường dẫn, cấu hình, mô hình

- Mọi đường dẫn đều lấy từ `autoedit/paths.py`. Khi đóng gói exe, `APP_ROOT` là thư mục chứa `CES Studio.exe`, còn package nằm trong `_internal/`.
- `config.json` nằm cạnh app. Khi nạp, `core.load_config` trộn file này đè lên `core.DEFAULT_CONFIG`. Khi thêm cấu hình mới, thêm khoá vào `DEFAULT_CONFIG` để file config cũ vẫn chạy được.
- Mật khẩu FTP lưu dạng chữ thường trong `config.json` (giao diện có cảnh báo).
- Thư mục `presets/` cạnh app:
  - preset màu (`*.json`);
  - hiệu chỉnh máy (`cameras.json`);
  - preset Develop (`develop/`) và bảng màu của Profile (`profiles/`);
  - hồ sơ khớp màu (`match/`).
- Mô hình: xem `autoedit/models/README.txt`. U²-Net đã đổi sang fp16 (88 MB thay vì 176 MB), kết quả gần như trùng bản gốc (IoU 0.9999).
  - Thiếu mô hình thì app vẫn chạy, nhưng chức năng tương ứng bị tắt: `people.available()`, `segment.available()`, `faceai.eyes_available()`.

## 6. Kiểm tra sau khi sửa

```bash
python tools/kiem_tra_nhanh.py
```

Script này chạy khoảng 5–30 giây và không cần ảnh thật. Các bước:
1. nạp đủ mọi module;
2. kiểm tra mô hình AI;
3. chạy thử U²-Net;
4. dựng ảnh qua pipeline;
5. chấm điểm lọc;
6. ghi / đọc PSD;
7. mở cửa sổ chính với 4 tab (offscreen, không dùng `config.json` thật).

Thêm `--no-gui` để bỏ bước giao diện. Mã thoát 0 nghĩa là tất cả đều đạt.

Nên chạy thêm:
- `python -m pyflakes autoedit run_gui.py tools` để bắt import thừa hoặc tên chưa định nghĩa. Lỗi này hay gặp khi chuyển method giữa các mixin.
- Thử tay trên một thư mục ảnh thật: lọc, chỉnh Develop, ghép một PSD ở tab Edit, xuất JPG.

## 7. Đóng gói exe (Windows)

- Chạy `Dong_Goi_EXE.bat`. File này dùng PyInstaller với `CES_Studio.spec` (chế độ onedir) và kết quả nằm ở `dist/CES Studio/`.
- `tools/installer/CES_Studio.nsi` (NSIS 3) tạo file cài đặt `dist/CES_Studio_Setup_<phiên bản>.exe`. `Dong_Goi_EXE.bat` gọi bước này, phiên bản lấy từ `autoedit/__init__.py` qua `tools/installer/version.py`.
  - Trình cài tiếng Việt, ảnh lấy từ `tools/installer/res/`. Hai ảnh này được tạo từ logo CES (`ve_hinh.py`): wizard 328×628 và header 300×114, đều là BMP.
  - Mục trong Settings → Apps dùng chung khoá `HKCU\...\Uninstall\CES Studio` với bộ cài dạng script. Gặp bản cũ (khoá `AutoPhotoDesk`) thì chuyển dữ liệu sang rồi dọn.
  - Biên dịch được cả trên Linux (`apt install nsis`) để kiểm tra script: `makensis -WX -DDIST=<thư mục dist> tools/installer/CES_Studio.nsi`.
- Spec đã loại các thư viện Qt không dùng: Quick / QML / PDF / WebEngine / bàn phím ảo / opengl32sw / file dịch Qt. Nếu sau này dùng thêm module Qt nào, kiểm tra danh sách `DROP` và `excludes` trong spec.
- Kiểm tra bản đóng gói: đặt biến môi trường `APD_SMOKE_TEST=<file kết quả>` rồi chạy exe. App mở xong, chạy thử AI khử nhiễu ở tiến trình riêng, ghi `SMOKE OK ...` vào file đó và tự thoát.
- GitHub: `.github/workflows/build.yml` làm đúng các bước của `Dong_Goi_EXE.bat` trên máy Windows của GitHub, chạy thử bản đóng gói rồi tạo file cài đặt. Tự chạy khi đổi `APP_VERSION` trên nhánh `main` (hoặc bấm Run workflow), file cài đặt được đăng ở mục Releases với thẻ `v<phiên bản>`.

### Bộ cài / gỡ 1 click
- `Cai_Dat.bat` gọi `tools/installer/cai_dat.ps1`, `Go_Cai_Dat.bat` gọi `tools/installer/go_cai_dat.ps1`. Cả hai chạy bằng Windows PowerShell 5.1, không cần Admin.
- Bộ cài tự chọn chế độ:
  - **exe**: cạnh script có `CES Studio.exe` hoặc `dist\CES Studio\`.
  - **source**: tìm hoặc cài Python 3.10–3.13, tạo `.venv` trong thư mục cài, `pip install -r requirements.txt`, chạy `tools/kiem_tra_nhanh.py --no-gui`.
- Cài vào `%LOCALAPPDATA%\CES Studio`, ghi `install_info.json`, đăng ký `HKCU\...\Uninstall\CES Studio`.
- Danh sách dữ liệu người dùng không bị ghi đè khi cài lại (`$UserData`: config.json, presets, logo, splash_logo.png) phải **giống nhau ở cả hai script**.
- Đổi phiên bản: `python tools/doi_phien_ban.py sua` (bản sửa lỗi, tăng số cuối) hoặc `tinh-nang` (thêm tính năng, tăng số giữa). Lệnh sửa cả `APP_VERSION`, `$AppVersion` và dòng đầu sách hướng dẫn.
- File `.ps1` lưu UTF-8 **có BOM** (PowerShell 5.1 mới đọc đúng tiếng Việt); file `.bat` chỉ dùng chữ không dấu.

## 8. Quy ước

- Bình luận, docstring và chữ trên giao diện viết bằng tiếng Việt. Tên biến / hàm viết tiếng Anh, kiểu `snake_case`, lớp viết `CamelCase`.
- Ảnh trong bộ nhớ là `float32` RGB 0..1, kích thước (H, W, 3). Lớp trong tab Edit là RGBA `uint8`. Khi dựng ảnh, lớp được chuyển sang dạng premultiplied float.
- Hàm chạy lâu (phân tích, xuất, tách người) không được chạy ở luồng giao diện:
  - Dùng `ui/common/jobs.FnJob` + `QThreadPool` cho việc trong cùng tiến trình.
  - Dùng `MainWindow.pool.submit(hàm, ..., first=True nếu người dùng đang chờ)` cho việc hàng loạt. Hàm phải nằm ở cấp module và không import Qt.
- Không thêm thư viện mới nếu chưa thật cần, vì exe sẽ nặng thêm. Mô hình AI mới nên chọn loại chạy được bằng `onnxruntime` hoặc `cv2.dnn`.
- Không dùng tên hay thương hiệu Adobe trong preset và tên chức năng.
