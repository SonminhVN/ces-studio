# Kiến trúc mã nguồn CES Studio (cho developer)

Tài liệu dành cho người bảo trì hoặc nhận bàn giao code. Hướng dẫn sử dụng app nằm ở `HUONG_DAN.md`.

Mới vào dự án thì đọc theo thứ tự này:

1. Mục 1 và 2: app gồm những gì, một tấm ảnh đi qua những đâu.
2. Chạy `python tools/kiem_tra_nhanh.py` rồi `python run_gui.py` để chắc máy mình chạy được.
3. Mục 3: file nào làm việc gì. Mỗi file mở đầu bằng vài dòng nói nó lo việc gì và vì sao làm như vậy.
4. Mục 6: làm thử một việc nhỏ (thêm một thanh kéo) để đi hết một vòng từ engine tới giao diện.

## 1. Tổng quan

- Ngôn ngữ: Python 3.11+ (đang dùng 3.13). Giao diện: PySide6 (Qt 6). Xử lý ảnh: numpy, OpenCV, Pillow.
- Mô hình AI: dò mặt, dò người và Smart Denoise chạy bằng `onnxruntime` (`ai/ort.py`; Windows có thêm DirectML), thiếu thư viện này thì về OpenCV, kết quả như nhau. Riêng Smart Denoise khi không dùng GPU thì chạy bằng bộ tính viết bằng Rust (`native/src/restore.rs`), nhanh hơn `onnxruntime` 3 đến 4 lần. Các mô hình còn lại (`.tflite`, tách người) chạy bằng `cv2.dnn`. Danh sách thư viện: `requirements.txt` (`rawpy` để đọc RAW, thiếu thì app vẫn chạy).
- Vài việc nặng viết bằng Rust trong `native/` (mục *Phần Rust*). Thiếu thư viện đó thì mọi việc quay về Python, kết quả như nhau, chỉ chậm hơn.
- Tên app ở `autoedit/__init__.py`: `APP_NAME` = "CES Studio", `APP_SUB` = "Ban điều hành Thể thao Nhân văn CES" (dòng nhỏ trên tên ở logo chữ góc trên trái). Thư mục cài, tên exe và khoá registry đều là `CES Studio`. Tên cũ "AutoPhotoDesk" (tới 1.0.1) chỉ còn trong phần chuyển dữ liệu: `core._upgrade()` và hai bộ cài.
- Đọc **JPG và RAW**, xuất JPG / PNG / TIFF / WebP / AVIF. Ảnh gốc không bao giờ bị sửa: mọi chỉnh sửa lưu thành dữ liệu (JSON / `.apd`) rồi dựng lại khi xem hoặc xuất.
- Hai cách chạy:
  - Giao diện: `python run_gui.py` (hoặc `Chay_Giao_Dien.bat`).
  - Dòng lệnh, không giao diện: `python -m autoedit.app ...` (hoặc `Chay_Lien_Tuc.bat`).

## 2. Đường đi của một tấm ảnh

```
  thẻ nhớ / thư mục / máy chủ FTP
        │  library/ingest, ftp_in, ui/folder_io        chép vào máy, mở thư mục (luồng nền)
        ▼
  Item trong Catalog  ──────────────►  lưới Culling     ảnh nhỏ lấy từ JPG nhúng (engine/fastjpeg, raw)
        │                                    │
        │  chỉ khi bấm Chạy lọc              │ sao, cờ, nhãn màu, crop
        ▼                                    ▼
  library/pipeline.analyze_job         Item.edit  ◄──── thanh kéo ở Develop, Quick Develop, Retouch, preset, Sync
  (tiến trình phụ: nét, mặt, mắt)            │           (dict: tên thanh -> giá trị; chỉ ghi giá trị khác mặc định)
                                             ▼
                              library/pipeline.render_stages()          MỘT hàm cho cả xem và xuất
                                ├─ xem:  ui/develop/render.Shot         ảnh thu nhỏ, luồng nền, bỏ dở được
                                └─ xuất: pipeline.export_job            cỡ gốc, tiến trình phụ
                                             │
                                             ▼
                                   file JPG / PNG / TIFF ... ──► library/ftpup
```

Hai điều phải giữ khi sửa code:

- **Ảnh gốc không bao giờ bị ghi.** Mọi chỉnh sửa là số trong `Item.edit`, lưu ở `<thư mục ảnh>/.autoedit/catalog.json`.
- **Xem sao thì xuất vậy.** Đừng thêm bước chỉnh ảnh ở giao diện; thêm vào `render_stages` để cả hai đường cùng có.

## 3. Sơ đồ package

```
autoedit/
  portable.py       bản CES Studio Lite: tab bị lược, file tạm và cài đặt nằm cạnh app
  sysmem.py         RAM của máy, phần app đang dùng, giới hạn RAM trong Cài đặt; follow_app() cho tiến trình phụ
  quiet.py          việc nền đứng lại khi người dùng đang thao tác (touch / wait) hoặc đang chờ AI họ vừa bấm (asked)
  disk.py           đổi tên / thay / xoá file có chờ khi file bận (Windows), dọn file tạm, giữ cache trong mức GB
  paths.py          mọi đường dẫn cố định: APP_ROOT (dữ liệu người dùng, mỗi hệ điều hành một chỗ), CONFIG_PATH, MODELS_DIR, ASSETS_DIR, model(), asset()
  host.py           mọi chỗ khác nhau giữa Windows, macOS, Linux: chuẩn bị lúc mở app, tên phím, cỡ chữ, mở app khác, âm báo
  app.py            chạy dòng lệnh (theo dõi thư mục, xử lý hàng loạt bằng ProcessPoolExecutor)
  engine/           xử lý ảnh thuần, KHÔNG import Qt (dùng được ở tiến trình phụ và dòng lệnh)
    core.py           cấu hình mặc định (DEFAULT_CONFIG, load_config), đọc / ghi ảnh (load_image, load_u8 giải mã nhanh cỡ nhỏ), sRGB <-> linear, auto màu, logo
    fastjpeg.py       đọc nhanh thumbnail / preview nhúng trong JPG
    raw.py            ảnh RAW: JPG nhúng để xem (preview, header), giải mã 16 bit bằng LibRaw để chỉnh (develop)
    native.py         cầu nối tới thư viện Rust (thu ảnh, đọc đầu file, đưa khung hình ra màn hình, mask, số đo Auto Tone, mô hình Smart Denoise)
    grade.py          cầu nối tới phần chỉnh màu Develop viết bằng Rust
    develop.py        thiết lập Develop kiểu Lightroom (DEFAULTS, nhóm thanh) + áp lên ảnh
    devlocal.py       ống kính, Transform / Upright, Spot, mắt đỏ
    masking.py        Masking: ghép các thành phần của mask, chỉnh màu và ánh sáng riêng trong vùng đó
    automask.py       vùng AI của Masking: chủ thể, nền, bầu trời; nhận diện một lần rồi nắn theo Lens / Transform
    skintone.py       Auto trắng da: đo màu da của ảnh, đưa về đường skin tone, chỉ trong vùng da
    bodyshape.py      Nắn dáng: nhận dáng một lần, mỗi thanh một trường dịch chuyển, giữ nền thẳng, cọ nắn tay
    photocache.py     kết quả AI của từng ảnh cất trên đĩa (bản đã khử nhiễu, vùng chủ thể, số đo dáng người)
    subject.py        tìm vùng chủ thể để chấm nét khi lọc ảnh
    cropping.py       khung crop: tỉ lệ có sẵn, cắt ảnh theo khung
    denoise.py        đo nhiễu, khử nhiễu thường
    smartdn.py        Smart Denoise: mô hình AI khử nhiễu + phục hồi nét, bản đã khử lưu ở .autoedit/denoise
    cropai.py         Phục hồi nét sau crop: AI dựng lớp nét cỡ gấp đôi cho khung crop, nhân vào ảnh đã chỉnh xong
    colorprofile.py   preset màu đo từ ảnh mẫu, hiệu chỉnh màu theo đời máy (presets/cameras.json)
    colormatch.py     "Khớp màu theo ảnh mẫu": hồ sơ màu (presets/match/*.json) + giải Temp/Tint/HSL cho 1 ảnh
    watermark.py      watermark chữ / ảnh kiểu Watermark Editor của LrC (dùng khi xuất)
    merge.py          Photo Merge: HDR, Panorama, HDR Panorama
    accel.py          tăng tốc GPU (OpenCL) có đo trước khi bật
    flicker.py        dò và khử nháy đèn (ảnh lệch sáng trong loạt, sọc trong ảnh)
    flickermap.py     phần nháy đèn lệch theo vùng khi sân có nhiều đèn: canh chuyển động giữa các ảnh, bản đồ EV nhỏ
    evenlight.py      cân sáng đều trong một ảnh (chỗ gần đèn chói, chỗ xa đèn tối)
    colorsync.py      đồng bộ màu và sáng giữa các ảnh khác góc máy, so theo chất liệu (áo, da, cỏ)
    lrpreset.py       đọc preset và thiết lập Lightroom (.xmp, .lrtemplate, .dng, metadata trong JPG)
    colorlut.py       bảng màu 3D dùng làm Profile: đọc từ preset Lightroom, lưu ở presets/profiles, nội suy nhanh
    icc.py            hồ sơ màu sRGB / Adobe RGB / Display P3 khi xuất
    region.py         dựng riêng vùng đang nhìn ở cỡ gốc cho preview Develop / Retouch khi phóng to
    retouch.py        tab Retouch: tìm mặt, mask da, Heal, Dodge & Burn, Portrait Volumes
    ai_tone.py        AI Auto Tone: 3D LUT + mô hình phong cách CES -> đích độ sáng cho Auto Tone (đo theo da khi có mặt người; đích riêng cho ảnh trong nhà); learn() ghi lại chỗ người dùng sửa
    settle.py         thống nhất Auto Tone trong một loạt chụp: nhóm các tấm liền nhau sáng như nhau, dùng chung thanh của tấm giữa (bản Rust: native/src/settle.rs)
    ai_scene.py       nhận diện cảnh (EfficientNet-Lite0) + khuôn mặt + trong nhà / ngoài trời (scene_indoor.npz), dùng cho ai_tone
    ai_style.py       StyleMemory: học gu người dùng từ các lần chỉnh lại thanh (presets/ai_style.json)
  ai/               mô hình AI (file trong autoedit/models)
    people.py         tìm người (YOLOX-Nano, dự phòng HOG)
    pose.py           33 điểm khớp và vùng cơ thể của một người (MediaPipe Pose)
    ort.py            mở mô hình ONNX bằng onnxruntime (CPU hoặc DirectML), đo thời gian
    onnxfile.py       đọc trọng số trong file .onnx (cho bộ tính Rust)
    upnet.py          chạy các mô hình "ảnh ra to gấp đôi" (Smart Denoise, phục hồi nét): chọn GPU / Rust / onnxruntime / OpenCV, chia ô
    segment.py        tách người khỏi nền (U²-Net human seg, bản fp16)
    players.py        tả từng cầu thủ trong một ảnh: bộ đồ (EfficientNet lớp giữa, màu áo quần) + mặt (SFace)
    lips.py           viền môi, để Auto trắng da giữ sắc môi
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
    ftp_server.py     máy chủ FTP nhỏ cho máy ảnh gửi ảnh thẳng vào app
    access.py         quyền dùng app: đăng nhập bằng mã thành viên, giấy phép có chữ ký
    rename.py         đổi tên / chuyển ảnh hàng loạt kèm mọi file đi theo, hoàn tác
    naming.py         quy tắc tên file chung: legal() theo Windows, tidy() theo cài đặt của người dùng (bỏ dấu, khoảng trắng)
    exporter.py       thiết lập xuất ảnh: tên file, thư mục, định dạng, cỡ, làm nét, metadata
    ftpup.py          upload FTP
  design/           ghép ảnh nhiều lớp và đọc / ghi PSD, của tab Edit; phần tô theo nội dung cũng dùng cho Spot Removal
    psd.py            đọc / ghi PSD, PSB (tự viết): lớp, nhóm, mask, chữ, hiệu ứng, blend if
    psd_adjust.py     đổi lớp chỉnh màu của PSD <-> {"type", "params"} của filters
    filters.py        bảng ADJUSTMENTS: mọi phép chỉnh màu / bộ lọc (numpy); ADJUST_LAYERS, FILTER_MENU quyết định menu
    inpaint.py        content-aware fill (shift-map + belief propagation; dự phòng PatchMatch nhiều tầng) + heal (trộn liền mép)
    compose.py        Document / Layer, dựng ảnh nhiều lớp (27 blend mode, mask, clipping, layer style), lưu .apd
  ui/               giao diện PySide6
    splash.py         màn hình khởi động + run() (điểm vào của run_gui.py): nạp sẵn mô hình AI ở luồng nền, dựng sẵn tab, ảnh ở assets/khoi_dong (bảng PHOTOS), giữ ít nhất SECONDS
    tabs.py           bản này có những tab nào, tên và phím tắt của chúng (một chỗ duy nhất)
    mainwindow.py     MainWindow: trạng thái chung, đổi tab, lưu cài đặt, mở / đóng cửa sổ
    main_*.py         các mixin của MainWindow, mỗi file một việc (bảng ở mục 5)
    folder_io.py      mixin của MainWindow: mở thư mục, thêm ảnh, quét Live Ingest ở luồng nền
    edited_thumbs.py  ảnh nhỏ theo thiết lập đã chỉnh cho dải phim và lưới: chỉ dựng ô đang nhìn thấy, ở luồng nền
    memory.py         canh RAM, tự thu gọn bộ nhớ đệm khi máy sắp hết RAM
    common/           dùng chung: theme, widgets, shell, dialogs, jobs, tour (lớp phủ hướng dẫn) + tours (nội dung), hovercard + hovertext (thẻ mô tả khi rê chuột)
    prefs/            cửa sổ Cài đặt: __init__ (DEFAULTS, get), window (PrefsDialog), ops (PrefsMixin của MainWindow: áp dụng, âm báo, mở app ngoài, khởi động lại)
    culling/          tab Culling: cull_panel, quick_develop, big_preview, color_dialogs, merge_dialog, copy_dialog, caption,
                      ingest_dialog, rename_dialog, print_dialog, slideshow, ftp_browser (cây thư mục FTP);
                      mixin của MainWindow: photo_ops, file_ops (menu File), ingest_ops, ftp_receive, cam_ftp (máy ảnh gửi thẳng vào app), collect (Quick Collection, bộ sưu tập, bộ lọc)
    develop/          tab Develop: develop_tab (DevelopTab) và các mixin (bảng ở mục 5); preview (vùng xem ảnh), navigator, scope (vectorscope),
                      widgets (thanh kéo, panel, histogram), glide (chuyển động khi chỉnh thanh bằng phím / con lăn), copy_dialog, get_more
    retouch/          tab Retouch: retouch_tab (kế thừa DevelopTab)
    export/           tab Export: export_tab, form (các mục thiết lập), watermark_dialog, watermark_stage
    learn/            chế độ Learn: session, player, picker, demo + bài học l_import / l_develop / l_retouch / l_export
    edit/             tab Edit, đang tạm gỡ: không đóng gói, không nạp. Tài liệu riêng ở ui/edit/README.md
  models/           yolox_nano.onnx, u2net_human_seg.onnx (fp16), denoise_x2.onnx, crop_x2.onnx, face_detection_yunet.onnx, face_sface.onnx, face_landmarks / face_blendshapes.tflite
  assets/           logo CES, icon app, ui/ (mũi tên, dấu tích, tay nắm thanh kéo dạng PNG + @2x)
native/             phần viết bằng Rust, build bằng tools/build_native.py
tools/kiem_tra_nhanh.py   tự kiểm tra sau khi sửa code (mục 8)
```

Mỗi package con có `__init__.py` mô tả ngắn từng file. Đọc các docstring đó trước khi mở file.

### Quy tắc phụ thuộc (import một chiều)

```
ui       ──>  design, library, ai, engine, paths
library  ──>  design, ai, engine
design   ──>  engine   (+ ai.segment, import trong hàm, khi tự tách lại người lúc xuất)
engine   ──>  numpy / OpenCV / Pillow   (+ ai.people / ai.segment / ai.faceai cho vùng chủ thể và Auto Tone)
ai       ──>  paths
```

- `engine`, `ai`, `library`, `design` **không được import Qt**. Phân tích, xuất và Auto cho loạt ảnh chạy ở tiến trình phụ (`library/jobpool.JobPool`); bản dòng lệnh dùng ProcessPoolExecutor.
- Import một module `ai` không nạp mô hình: file mô hình chỉ được mở ở lần gọi đầu tiên. Chỗ nào import vòng thì import **bên trong hàm**.
- Trong `ui`, các tab gần như không import lẫn nhau: chúng gọi qua `MainWindow` (thuộc tính `main`). Phần dùng chung đặt ở `ui/common`.
  - Ngoại lệ duy nhất: cửa sổ xem lớn của Culling dùng lại `HistogramWidget` của `ui/develop/widgets.py`.
- Import luôn viết tuyệt đối: `from autoedit.engine import core`.

## 4. Từng phần hoạt động ra sao

### Mở thư mục / Ingest
1. `MainWindow.open_folder(dir)` tạo `Catalog(dir)`. Dữ liệu của phiên nằm ở `<dir>/.autoedit/`:
   - `catalog.json`: mọi Item.
   - `edit/<tên ảnh>.apd`: thiết kế của tab Edit.
   - Cache thumbnail.
2. Mở thư mục **không** chạy phân tích. Ảnh chỉ được đưa vào `JobPool` (`MainWindow.pool`) khi có việc cần tới kết quả: Chạy lọc, sắp theo điểm nét, hoặc người dùng bật "Phân tích ngay khi mở" (`cfg["app"]["analyze_open"]`).
   `pipeline.analyze_job(path, cfg)` tìm người, dò mặt, chấm nét và lý do loại (`cull.analyze` / `cull.verdict`). Phần mắt nhắm (`faceai.analyze`, tốn hơn nửa thời gian) chỉ chạy cho ảnh `cull.eyes_needed()` chỉ ra: `run_cull` gửi `pipeline.eyes_job` cho các ảnh đó rồi lọc lại.
3. Kết quả ghi vào `Item.analysis`, `score`, `cull_ok`. `faceai.AI_VERSION` thay đổi thì ảnh cũ được phân tích lại.

`ui/folder_io.py`: luồng giao diện **không chạm vào file**. Luồng nền lưu catalog cũ, nạp catalog mới, `scan`, đọc EXIF (`read_meta_st`, 12 luồng với ổ chậm, 2 luồng với ổ nhanh) rồi gửi gói qua `queue`; `_drain` nhận mỗi lượt ≤ 25 ms, thêm vào lưới ≤ `STEP` ảnh một lần. `_fgen` tăng mỗi lần đổi thư mục, gói của lần cũ bị bỏ; `drop_analysis()` huỷ phân tích còn xếp hàng. `poll_ingest` cũng quét ở luồng nền. `Catalog.save(background=True)` chụp trạng thái ở luồng gọi, tuần tự hoá và ghi ở luồng nền.

### Lọc ảnh (tab Culling)
- `ui/culling/cull_panel.py` đọc `cfg["cull"]` và vẽ biểu đồ phân bố từ `Item.analysis`. Bấm "Chạy lọc" thì gọi `main_jobs` để đánh dấu `auto_reject`.
- Ảnh lặp được nhóm bằng `cull.group_items`. Trong mỗi nhóm, `cull.group_rank` xếp ảnh theo thứ tự: nét trước, mắt sau. Ảnh có biểu cảm được miễn tiêu chí mắt.

### Chỉnh màu (tab Develop)
- Thiết lập của từng ảnh là một dict `Item.edit`. Các khoá mặc định nằm ở `engine/develop.py`.
- Preview và file xuất đi qua cùng một hàm, `pipeline.render_stages()`. Thứ tự xử lý:
  1. Smart Denoise (`pipeline.load`: hoà với bản đã khử nhiễu);
  2. khử nháy đèn và cân sáng đều (`flicker.apply`);
  3. bù màu theo máy, auto màu theo ảnh mẫu;
  4. retouch;
  5. nắn dáng (`bodyshape.warp`), lens, transform, spot, mắt đỏ;
  6. chỉnh màu chung (`develop.apply_global`);
  7. Masking (`masking.apply`);
  8. crop;
  9. nét, vignette, grain (`develop.apply_output`);
  10. thiết kế từ tab Edit (`.apd`), logo.
- **Preview** (`ui/develop/render.py`, đọc phần đầu file trước):
  - `_kick()` chụp mọi thiết lập thành một `Shot` ở luồng giao diện, `Shot` dựng ảnh ở luồng nền. Vì vậy trong `Shot` **không được đọc widget**.
  - `get_base()` giữ ảnh nền (đã khử nháy, bù máy, auto màu), khoá `_CACHE_LOCK` vì dùng từ hai luồng. Cần cỡ nhỏ hơn mà đã có bản lớn thì chỉ thu nhỏ bản lớn.
  - Dựng đúng cỡ đang hiện trên màn hình (`_base_side` chọn trong `BASE_SIDES`), không dựng to rồi thu nhỏ. Ô xem đổi cỡ (`resized`) thì dựng lại.
  - Lúc kéo thanh: dựng ở một trong các cỡ `DRAG_SIDES`, `_adapt_drag` tự hạ / nâng để mỗi khung khoảng `DRAG_TARGET_MS`.
  - Giữa hai khung hình, `develop.Latest` nhớ kết quả từng bước (sáng, vùng mềm, tông): kéo Hue thì phần sáng không tính lại. Bước nào phụ thuộc khoá nào nằm ở `LIGHT_KEYS`, `COLOUR_KEYS`, `OUTPUT_KEYS` và `pipeline._steps`: **thêm thanh mới thì xếp nó vào đúng nhóm**, nếu không khung hình sẽ dùng nhầm bước cũ. Lúc xuất không dùng bộ nhớ này.
  - Mở ảnh: `placeholder_image()` hiện ngay ảnh nhúng trong JPG; dựng xong thì `_prefetch` nạp sẵn ảnh trước / sau.
- **Phím tắt Develop** (`keys.py`): `shortcut_map()` trả về danh sách (phím, hàm). `MenusMixin._shortcuts` (`ui/main_menus.py`) đăng ký chúng thành QShortcut chỉ bật khi đang ở Develop (`_dev_only_sc`, bật / tắt trong `_dev_keys`), và tạm gỡ phím trùng của QAction Culling (P, Ctrl+=, Ctrl+-) để Qt không báo "ambiguous" rồi bỏ qua cả hai.
- **Zoom bằng chuột** (`preview.py`): nhấp không kéo (dưới `CLICK_SLOP` px) phát `zoomRequest`; `zoom_at(z, pos)` giữ điểm nhấp nằm yên dưới con trỏ.
- **Khớp màu theo ảnh mẫu** (`engine/colormatch.py`):
  - `band_stats()` đo mỗi kênh trong 8 kênh Color Mixer (trọng số tam giác giống hệt `np.interp` của engine): hue trung bình vòng tròn, độ bão hoà, L; cộng a*b* của vùng gần trung tính. `build_profile()` gộp nhiều ảnh mẫu thành hồ sơ.
  - `match()` giải WB trước (Newton 2 biến, vùng trung tính chọn 1 lần rồi giữ cố định), rồi HSL bằng Gauss-Newton có ridge với **Jacobian giải tích** (mỗi điểm ảnh dịch theo tổng có trọng số các thanh, nên trung bình kênh tuyến tính theo 24 thanh). Chênh lệch được nén mềm (`SOFT`, tanh) vì ảnh mẫu thường khác cảnh; `SKIN_GUARD` giữ Hue kênh Đỏ / Cam.
  - `merge_stats()` lưu thêm `spread` (độ dao động "bền" MAD x 1,4826 giữa các ảnh mẫu, theo từng kênh và vùng trung tính). `_deadzone()` bỏ phần chênh nằm trong `DEADZONE` (1,5) lần độ dao động: ảnh đã đúng tông thì gần như không đổi.
  - Ảnh dựng thử bằng chính `dv.apply_global`, nên kết quả khớp với cách app dựng ảnh thật. Cỡ giải 420 px, ~0,2–0,5 s / ảnh.
  - Hồ sơ **có sẵn** nằm ở `autoedit/assets/match/*.json` (chỉ đọc, đi kèm exe), khoá `"@<tên file>"`, tên hiển thị lấy từ trường `name`. Hồ sơ người dùng ở `presets/match/`. `list_profiles()` trả về cả hai; panel Presets hiện chúng ở nhóm `MATCH_GROUP` ("Có sẵn · Theo ảnh mẫu"), nhấp thì gọi `color_match(key, items)`.
  - Thêm hồ sơ có sẵn mới: đo bộ ảnh bằng `build_profile(paths, "<tên hiển thị>")`, bỏ trường `sources`, lưu vào `autoedit/assets/match/<tên_ascii>.json`.

**Preview khi phóng to** (`engine/region.py`): ảnh nền luôn ≤ `BASE_SIDE`; khi mức zoom cần nét hơn, `_view_spec()` cho vùng đang thấy + tỉ lệ, `region.render()` cắt đúng vùng đó (kèm lề cho phép làm mờ rộng) và chạy cùng công thức với lúc xuất. Đại lượng của cả ảnh (cạnh dài, mức sáng nền Dehaze, ngưỡng Masking của Sharpening, vị trí Vignette, vùng mask) truyền qua `region.View`, tham số `view` của `apply_global` / `apply_output` / `masking.apply`: **thêm thanh mới có dùng thống kê hoặc toạ độ toàn ảnh thì phải xét `view`**. Phần trước chỉnh màu (`pipeline.before_color`) tính một lần trên cả ảnh, giữ ở `region.Source`. `DevPreview.sharp` là vùng nét phủ lên ảnh nền. `request(..., view=True)`: chỉ đổi zoom / vị trí. Hẹn giờ dựng ảnh không được khởi động lại khi đang chạy, nếu không kéo nhanh sẽ không có khung nào.

**Tab Retouch**: `ui/retouch/retouch_tab.py` kế thừa `DevelopTab`, thay cột phải; thiết lập là các khoá `rt_*` trong `edit`, chạy ở đầu `before_color`.
Preset Lightroom: `engine/lrpreset.py` (`scan`, `read_photo`, `convert`; thêm khoá mới ở `PAIRS`) đổi khoá Camera Raw sang khoá Develop; giao diện ở `ui/develop/lr_import.py`. Hue của Color Grading phải qua `lab_hue` vì engine dùng góc Lab. Bảng RGB trong profile: `engine/colorlut.py` đổi thành `Lut` (luôn về sRGB); `Found.keep()` lưu ra `presets/profiles/<mã>.npz` và `edit["profile"] = "lut:<mã>"`, nên sync, snapshot, xuất ảnh chạy như profile có sẵn. `scan()` ghép preset với profile ở file khác theo UUID (`_link`) và bỏ bản trùng. Gói có sẵn: `assets/packs/the_thao.json`. Get more: danh mục `assets/packs/get_more.json`, giao diện `ui/develop/get_more.py`; `url` trống thì mở trang tác giả để người dùng tự tải. Preset cài từ đây mang khoá `pack` để gỡ được.
Retouch khi xuất: `retouch.for_export(edit, es)` thay phần `rt_*` của từng ảnh lúc tạo job (không ghi vào ảnh). Nút Cài đặt của tab Export gọi `RetouchPage.start_session(...)`; xong thì quay lại tab Export (`open_at("retouch")`). Trong phiên này `RetouchTab.draft` khác None và `self.item` là **bản sao** của ảnh (`_stand_in`), nên mọi thao tác không đụng ảnh thật.

**Masking**: `edit["masks"]` là danh sách mask, mỗi mask gồm nhiều thành phần cộng / trừ / giao (mô tả đủ các khoá ở đầu `engine/masking.py`). Thành phần do AI chọn (`subject`, `background`, `skin`, `person`, `sky`) **chỉ lưu tên loại, không lưu hình**: chép sang ảnh khác thì ảnh đó tự được nhận diện lại. `engine/automask.py`: `make(path, kind)` nhận diện một lần và cất vùng trên đĩa, `Regions(path, edit)` lấy vùng đó ra và nắn theo Lens / Transform đang đặt. `ui/develop/mask_ui.py`: `MaskService` (`main.masks`) xếp hàng nhận diện ở luồng nền, xuất ảnh chờ hàng này xong; `MaskMixin` là ngăn công cụ. `skin`, `person` (dáng người, AI Auto Tone dùng cho ảnh ngược sáng) và `lips` (môi, `ai/lips.py`, chỉ để Auto trắng da giữ sắc môi) ra cùng một lượt, khoảng nửa giây; `subject` dùng U²-Net, viền sắc hơn nhưng mất vài giây. Đổi cách nhận diện của loại nào thì tăng số của loại đó trong `automask.VERSION`.

**Nắn dáng**: `engine/bodyshape.py`, đầu file ghi cách làm và đơn vị toạ độ. `make(path)` nhận dáng một lần và cất số đo trên đĩa; `field_of(path, edit, size, compute)` ra trường dịch chuyển; `warp(ảnh, trường)` nắn ảnh hoặc vùng mask. Thêm một thanh: thêm dòng vào `SLIDERS`, khoá `sh_*` vào `develop.DEFAULTS`, và cách dịch vào `_basis`. Mỗi thanh chỉ giải phần giữ nền (`_settle`) một lần, lúc kéo chỉ nhân với mức; mặt nhỏ giải trên ô lưới riêng (`_small_face`). Nắn xảy ra trước Lens / Transform, nên vùng mask AI phải nắn theo cùng trường đó (`automask.Regions`). Giao diện: `ui/develop/shape_ui.py` (`ShapeMixin`), vẽ cọ và số trên đầu ở `preview.py`; nhận dáng đi chung hàng đợi `MaskService`. Đổi cách đo thì tăng `bodyshape.VERSION`.

**Đồng bộ màu** (Ctrl+Alt+M): `engine/colorsync.py` lấy mẫu từng ảnh (`sample`), tìm mức bù chung cho cả loạt (`align`), đổi ra Temp, Tint, Exposure (`sliders`). `ui/develop/colorsync_ui.py` chép thiết lập của ảnh đang xem sang các ảnh đang chọn rồi cộng phần bù của từng ảnh.

**Smart Deflicker**: `engine/flicker.py` đo (`analyse`) và khử (`apply`, chạy đầu `base_auto`, trước auto màu). `ui/develop/flicker_ui.py`: `FlickerService` (main.flicker) gom loạt chụp, dò ở luồng nền, ghi vào `it.extra["flicker"]`; `FlickerMixin` gắn khối Smart Denoise + Smart Deflicker vào panel Detail. Khoá trong `edit`: `flicker_amt` (mức khử), `flicker_even` (cân sáng đều trong từng ảnh, `engine/evenlight.py`, không cần loạt chụp) và `flicker` (số đo riêng của ảnh, không copy sang ảnh khác mà đo lại). `analyse` thử mô hình theo hàng trước; phần còn sót trên 20% thì `_by_area` thay bằng bản đồ `fix["map"]` (JPEG base64, 6–10 KB). History / Snapshot không chép số đo (`LibraryMixin._state`), lúc quay lại thì lấy từ `it.extra`.

**Vùng cháy (AI)**: `burn_amt`, `engine/highlight.py`. `estimate(ảnh)` chạy `highlight.onnx` trên ảnh thu nhỏ cạnh dài 480, ra bản đồ ba kênh: chỗ bị cắt thật ra sáng hơn mấy nấc. Bản đồ đi chung đường với các vùng AI của Masking (`automask`, loại `burn`, file `.chay.png`), nên có sẵn hàng đợi nền, chỗ cất và việc chờ lúc xuất; `Regions.burn()` trả bản đồ. `apply()` là bước đầu tiên của `pipeline.before_color`: nâng kênh bị cắt, mượn chi tiết của kênh còn nguyên, rồi gom về trong khung. Ảnh RAW bỏ qua vì `raw.py` còn giữ dữ liệu ngoài khung.

**Smart Denoise**: thiết lập chỉ có `sd_amt` (mức khử), `sd_sharp` (phục hồi nét) và `sd_tex` (vân mịn: trả lại hạt sáng rất nhỏ), nên copy / sync / preset được. `engine/smartdn.py`: `make(path)` đo rồi khử một ảnh, lưu JPG ở `.autoedit/denoise/<tên>.<crc>.jpg` (ảnh sạch: file `.clean` rỗng), hoặc ở thư mục cache người dùng chọn (`roots()`, tiến trình phụ gọi `use(cfg)` trước); `find()` tra bản đã khử; `make(draft=True)` cho ảnh đang xem cất thêm một bản nháp cạnh dài `DRAFT_SIDE` trước, `seen()` trả bản nháp khi bản đủ cỡ chưa xong (chỉ để hiện ảnh vừa khung, không bao giờ dùng khi xuất hay phóng to); `apply()` hoà ảnh gốc với bản đó theo hai thanh, chạy đầu dây chuyền trước khử nháy và chỉnh màu. Đổi cách xử lý thì tăng `VERSION`. `ai/upnet.py` chọn bộ chạy theo thứ tự GPU, Rust, onnxruntime, OpenCV và cắt ảnh thành ô có lề (`Tiles`); mỗi luồng lo trọn một ô (mô hình, giữ chi tiết, rắc hạt mịn). Biến `ctl` dùng chung với giao diện: `STOP` bỏ giữa chừng, `PAUSE` đứng chờ khi người dùng đang thao tác (`DenoiseService._give`, theo `quiet.wanted()`), trừ lúc có lượt xuất đang chờ. `ui/develop/smartdn_ui.py`: `DenoiseService` (`main.sdn`) xếp hàng, chạy ở **một tiến trình riêng kiểu spawn** (driver card đồ hoạ sập thì app vẫn sống, chạy lại bằng CPU); `SmartBox` là khối nút + thanh dùng chung cho Develop và Quick Develop. Ảnh nào có `sd_amt` mà chưa có bản đã khử thì `on_edit_changed` tự xếp hàng; `export_items` chờ dò nháy và khử xong mới xuất, trừ khi thiết lập xuất có `use_sdn = False` (`make_job` bỏ `sd_amt` khỏi bản thiết lập gửi đi, ảnh không đổi). `run_gui.py` phải gọi `freeze_support()` trước khi nạp gì khác.

**Phục hồi nét sau crop**: khoá `ca_amt` (độ mạnh), `ca_from` (ngưỡng, % ảnh bị cắt bỏ), nhóm `crop_ai`. `engine/cropai.py`: `make()` chạy AI trên phần ảnh trong khung (đã qua hình học và Smart Denoise, chưa chỉnh màu) rồi lưu **lớp nét** `<tên>.<crc>.<dấu của khung>.net.jpg`: tỉ số độ sáng giữa ảnh AI và ảnh phóng to thường, nên đổi màu hay độ mạnh không phải chạy lại. `apply()` nhân lớp đó ở cuối `render_stages` (trước logo) và cuối `Shot.sharp()`; `enlarge()` cho biết ảnh xuất to thêm mấy lần (`exporter.output_scale(..., up)`). Dấu của khung gồm khung crop, mọi thiết lập đứng trước chỉnh màu (`region.before_colour`) và bản Smart Denoise đang dùng. Chạy nền chung hàng đợi `main.sdn` (khử nhiễu trước, phục hồi nét sau). Giao diện: `ui/develop/cropai_ui.py`. Khung crop sâu mà ảnh nền không đủ điểm ảnh thì `_view_scale()` dựng vùng nét cả khi đang xem vừa khung.

**Vectorscope**: `ui/develop/scope.py`. `scope_data()` chạy ở luồng dựng ảnh cùng `histogram()` (chỉ khi khối đang mở), `VectorScope` vẽ bảng 128 × 128. Trạng thái nằm ở `cfg["app"]["scope"]` (Retouch: `scope_retouch`).

**Cột trái Culling**: `PanelColumn` (`ui/common/shell.py`) xếp panel từ trên xuống, panel không bao giờ thấp hơn nội dung của nó, thiếu chỗ thì cuộn cả cột. **Mở / thoát**: `MainWindow.open_window()` (đầy màn hình hoặc F11 như lần trước), `confirm_exit()` hỏi khi thoát và liệt kê việc đang chạy.

### Thẻ mô tả khi rê chuột
- `ui/common/hovercard.py`: `HoverCards` (`main.cards`) hỏi vị trí chuột 8 lần mỗi giây, không lọc sự kiện của cả app. Lời mô tả lấy theo thứ tự: bài Learn của tab đang mở (so theo widget đích), `toolTip`, rồi `hovertext.py` (theo chữ trên nút). **Thêm công cụ mới** thì thêm một dòng vào bài Learn, hoặc đặt `toolTip` với dòng đầu là tên. Trong lúc hiện thẻ, `toolTip` của widget được cất tạm để Qt không hiện thêm khung của nó.

### Learn (học trên ảnh demo)
- `ui/learn/session.py`: `Session` cất cfg, thư mục, tab, ảnh đang xem; chép ảnh demo ra thư mục tạm (`demo.py` tạo 14 ảnh từ `assets/demo/demo.jpg`), chặn `save_cfg` để thiết lập nháp không ghi ra đĩa; `end()` trả lại hết. `main.learn` khác None khi đang học. Tiến độ ở `cfg["app"]["learn"]`.
- `player.py`: `LearnTour` kế thừa `common/tour.Tour` (chương, mục lục, tự kéo thử, khoét lỗ để bấm được công cụ đang sáng). `picker.py`: hộp chọn mô-đun.
- Mỗi bài là một file `l_<mô-đun>.py` có `TITLE, SUB, ICON, TAB, chapters(m)`. **Đổi tên / dời một công cụ thì sửa bài tương ứng.** Mục `learn` của mỗi trang là một đoạn tên đề mục trong HUONG_DAN.md.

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
  - Nhiều logo: spec đầu giữ khoá `more` = danh sách spec còn lại. `put()` gắn tất cả và trả khung từng cái, `apply()` là bản dùng lúc xuất. Cỡ tính trước khi xoay `angle`, nên kéo thanh xoay thì logo không đổi cỡ.
  - Giao diện: `ui/export/watermark_dialog.py` (`WatermarkEditor`, các ô nhập luôn thuộc về logo đang chọn), `watermark_stage.py` (ảnh xem thử, kéo thả). Đơn vị px được đổi sang tỉ lệ ảnh xem thử qua `out_width`.

### Ảnh RAW (`engine/raw.py`)

- Lưới, xem trước, lọc và AI dùng **JPG máy ảnh nhúng sẵn** (`header`, `preview`): nhẹ như ảnh JPG. Develop, Retouch, Edit và lúc xuất mới giải mã RAW thật (`develop`: 16 bit, trả về ảnh float có thể vượt 1.0 ở vùng sáng để thanh Highlights kéo lại được).
- `_match` đo đường cong màu từ JPG nhúng để ảnh RAW mở ra giống màu máy ảnh; không có JPG nhúng thì dùng `_plain_look`.
- File RAW không bao giờ bị ghi. Caption nằm ở `.xmp` cùng tên (`iptc.sidecar`).
- RAW + JPG cùng tên là một tấm: `Catalog._pair` ẩn bớt một file theo `cfg["app"]["live"]["raw_jpg"]`; `Catalog.mates(path)` trả về file đi kèm để chép / xoá cùng.

### Phần Rust (`native/`, `engine/native.py`)

- `net.rs`: tích chập cho mạng nhỏ của AI Auto Tone. `dev.rs`: các bước chỉnh màu theo từng điểm ảnh của Develop (cầu nối `engine/grade.py`). `noise.rs`: khử nhiễu màu, khử nhiễu hạt trọn gói và hạt phim (`nr.rs`: hai vòng lặp chung). `skin.rs`: Auto trắng da và khử viền tím / xanh. `blend.rs`, `lib.rs`: ghép lớp, tra bảng màu, cọ, thu nhỏ. `area.rs`: thu ảnh kiểu INTER_AREA. `head.rs`: đọc giờ chụp, máy, cỡ ảnh, vị trí JPG nhúng của hàng nghìn file cùng lúc. `show.rs`: khung hình ra màn hình, histogram, vectorscope, vùng cháy. `mask.rs`: dựng và hoà mask. `tone.rs`: số đo cho Auto Tone và bảng màu 3 chiều. `burn.rs`: áp bản đồ vùng cháy. `fit.rs`: trọn vòng dò của Auto Tone, thử vài mức cùng lúc trên các nhân (bản numpy: `_search` trong `develop.py`, cho cùng kết quả). `restore.rs`: chạy mô hình Smart Denoise và phục hồi nét sau crop.
- `restore.rs` nhận mọi mô hình cùng kiểu: lớp đầu gộp mỗi khối 2×2 điểm ảnh thành một điểm (nhân 6×6, bước 2), thân là các lớp 3×3 64 kênh chạy trên lưới thưa hơn 4 lần, lớp cuối trả về ảnh to gấp đôi. Tính tích chập 3×3 bằng Winograd F(6×6) với AVX2 + FMA hoặc AVX-512 (tự dò lúc chạy), cuốn chiếu từng dải hàng nên ô cao bao nhiêu cũng chỉ cần một vùng nhớ nhỏ vừa cache. Trọng số đọc thẳng từ file ONNX (`ai/onnxfile.py`). CPU cũ không có AVX2 thì `native.Restore(...).ok` là False và app dùng `onnxruntime`.
- Build: `python tools/build_native.py` (cần cargo). Thư viện nằm ở `autoedit/native/`, không đưa vào git; GitHub Actions build lại mỗi lần phát hành.
- Việc nào cần cả vùng ảnh (làm mờ, tìm cạnh) để OpenCV làm; Rust lo các phép tính theo từng điểm. Mỗi hàm Rust có một bản numpy cùng công thức, nằm ngay chỗ gọi nó.
- Đổi chữ ký hàm hoặc cấu trúc `Head`, `Params` thì tăng `ABI` ở **cả** `lib.rs` lẫn `engine/native.py`: thư viện cũ sẽ bị bỏ qua thay vì đọc sai bộ nhớ.
- Chạy với `CES_NO_NATIVE=1` để thử đường Python. Hai đường phải cho cùng kết quả (`tools/kiem_tra_nhanh.py` có so). Riêng đổi màu Lab: Rust tính đúng công thức, OpenCV tra bảng gần đúng, nên lệch nhau trung bình 0,2 đến 0,4 / 255.

### RAM

- `sysmem.free()` là RAM app còn được dùng: theo máy, và theo `app.ram_limit` nếu người dùng đặt. `JobPool.submit(fn, ..., mb=...)` khai trước việc cần thêm bao nhiêu MB; pool chỉ cho chạy khi đủ chỗ. Hết RAM (`MemoryError`) hoặc tiến trình sập thì việc đó được làm lại **một mình** một lần. `pipeline.export_cost()` ước lượng cho một lượt xuất: sửa engine làm tốn RAM hơn thì phải sửa số này.
- Xuất ảnh dựng theo từng dải (`develop.each`, `bands`), và ghi đè lên mảng cũ khi được phép (`own=True`). `render_stages` nhận ảnh trong một danh sách `[img]` để bỏ bản gốc sớm. Thêm bước mới thì tránh `.copy()` và mảng tạm cỡ cả ảnh.
- `sysmem.small()` (dưới 6 GB): AI của Masking xin ít RAM hơn, các bộ đệm được dọn trước khi nó chạy và mô hình được bỏ ngay khi xong. `ai/ort.py session(lean=True)` là kiểu nạp mô hình lớn ít tốn RAM.
- `ui/memory.py` (`main.memory`) xem RAM mỗi 2 giây, sắp hết thì bỏ bớt các bộ nhớ đệm. Bộ nhớ đệm mới phải tính theo byte và lấy mức từ `sysmem.share()`.
- Tiến trình phụ gọi `sysmem.follow_app()` để tắt theo app; nhóm tiến trình tự đóng khi rảnh.

### Bản Lite (`autoedit/portable.py`, `tools/dong_goi_lite.py`)

- `autoedit.LITE` bật bằng `assets/lite.txt` (spec tạo khi đóng gói với `CES_LITE=1`) hoặc biến môi trường `CES_LITE=1`. Tab không có trong bản Lite thay bằng `OffTab` (`ui/tabs.py`).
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

### Trợ lý (`ai/helper.py`, `ui/helper/`)
- Câu -> các mảnh chữ (từ, cặp từ, cụm 3 chữ cái) -> bảng véc-tơ `models/tro_ly.npz` -> điểm từng việc. Dạy bằng `tools/day_tro_ly.py` từ các mẫu câu trong `ui/helper/skills.py`; sửa mẫu câu, thêm việc thì chạy lại lệnh đó (khoảng 15 giây).
- `skills.py`: mỗi việc có câu trả lời, nút cần chỉ (`at`), hàm làm thay (`do`, trong `acts.py`). `acts.py` chỉ bấm hộ những thứ có sẵn và trả về `Done`, `Ask`, hoặc ném `Sorry`. Việc chạy nền trả về `busy` để bước sau biết mà chờ.
- Câu không khớp việc nào thì `Book` (BM25) tìm trong HUONG_DAN.md.

### CES Studio 2.0 (`web/`, `native/src/photo.rs`)
- `native/src/cull.rs`, `plane.rs`: chấm điểm ảnh để lọc, cùng cách đo với `library/cull.py`. `ai/`: dò người, mặt, bàn chân bằng rten (Rust thuần), dùng chính các file .onnx trong `models/`. `tools/doi_chieu_ai.py` so hai bản trên ảnh thật: sửa một bên thì sửa cả bên kia rồi chạy lại.
- `native/src/mixer.rs` (Auto của Color Mixer), `ai/src/tune.rs`, `taste.rs` (AI Auto Tone): cùng phép tính với `engine/colormatch.py`, `engine/ai_tone.py`; `tools/doi_chieu_tone.py` so từng thanh và so ảnh dựng ra.
- `native/src/white.rs` (đo và tô da), `ai/src/skin.rs`, `lips.rs` (tìm da, môi): cùng phép tính với `engine/skintone.py`, `ai/skin.py`, `ai/lips.py`; `tools/doi_chieu_da.py` so hai bên.
- Vòng lặp nặng trong `native/src/`: dùng `hi`, `lo` (dev.rs) thay cho `max`, `min` của f32, và tránh đổi f32 sang số nguyên trong vòng lặp; hai thứ đó trên WebAssembly không chạy theo khối, chậm đi cả chục lần.
- `web/ai/`: luồng phụ của trang, mỗi luồng chấm một ảnh; `web/src/pool.js` chia việc, `sift.rs` áp tiêu chí, `keep.rs` nhớ công việc trong localStorage.
- `native/src/photo.rs` là lõi chỉnh ảnh gọi thẳng từ Rust, cùng công thức với `apply_global`, `auto_tone`. `tools/doi_chieu_rust.py` so hai bản trên ảnh thật.
- `app/` là bản chạy thẳng trên máy của 2.0, hiện có giao diện điện thoại (Android, iOS). Mở đầu mỗi file có ghi việc của nó, bản đồ nằm ở `app/src/main.rs`. Dựng: `app/dung_android.sh`, `app/dung_ios.sh`; tự thử trên máy ảo: `app/thu_android.sh`, `app/thu_ios.sh` (workflow `dien_thoai.yml`, chạy khi đẩy lên nhánh `dt/...`). Trên máy tính Linux: `cargo run --release` trong `app/` mở đúng giao diện điện thoại để thử, kho nằm ở `CES_KHO`.
- `web/`: giao diện Dioxus, dựng bằng `web/dung.sh` (WebAssembly). `web/mot_file.py` gói kết quả thành một file HTML bấm đúp là chạy, để gửi cho người khác dùng thử.
- Trang https://sonminhvn.github.io/ces-studio/ lấy từ nhánh `gh-pages`: nhánh đó chỉ chứa nội dung `web/dist` (thêm `.nojekyll`). Dựng lại xong chép đè vào, đẩy lên là GitHub tự đăng.

### Nhận dạng cầu thủ (`ai/players.py`, `library/players.py`, `ui/culling/players_ui.py`)
- `ai.players.look(ảnh, khung người)` tả từng người: `kit` (màu áo, màu quần, ba vùng qua lớp giữa của EfficientNet) và `face` (128 số của SFace, kèm độ rõ `clear`). `pipeline.player_job` cất kết quả cạnh ảnh (`photocache`, đuôi `.nguoi.npz`); đổi cách tả thì tăng `ai.players.VERSION`.
- `library.players.gather` gom ảnh: nối người ở hai ảnh chụp liền nhau thành loạt (`_links`), rồi ghép các loạt giống nhau (`_merge`, gom dần theo độ giống trung bình). Hai loạt cùng có mặt trong một ảnh không bao giờ ghép; mặt khác nhau, màu áo khác nhau thì bị trừ điểm. Chỉ dùng bộ đồ thì tách được hai đội nhưng dồn đồng đội vào một chỗ (đo trên trận ít ảnh liên tiếp), nên mặt là phần quyết định.
- Các ngưỡng đo trên một trận đã gán nhãn tay (60 ảnh, 141 lượt người): khoảng 9 trên 10 ảnh trong một stack là đúng người, gom được khoảng 8 trên 10 ảnh của người đó.
- Tiêu chí `whole_on` (chủ thể trọn khung) bật thì ảnh không có ai trọn khung không thuộc nhóm nào, `run_cull` không chọn nó khi có "Chỉ lấy". Người bị cắt vẫn dùng để nối loạt.
- `PlayerService` (`main.players`) quét ở nhóm tiến trình chung rồi gọi lại `run_cull`; `_stack_players` đánh dấu stack (`extra["player"]`) và áp "Chỉ lấy" (`library.players.pick`).

### Đo nét (`library/cull.py`)
- Người: `person_sharp` đo bề rộng từng mép (độ dốc trước / sau khi làm mờ thêm) trong hình đầu + thân ở giữa khung người, lấy phân vị 30 của các mép mạnh. Cách cũ (`edge_ratio`, vẫn dùng cho mặt và ảnh không có người) lấy trung bình cả khung nên nền nét kéo điểm lên. Trên 94 ảnh gán nhãn mắt: xếp đúng 98 % cặp nhoè / nét so với 70 %.
- Chủ thể là ai: `cull.lead` (to, gần giữa, nét; người nhoè bị mép khung cắt mà phía sau có người nét thì chỉ là tiền cảnh). Dùng chung cho lọc và nhận dạng cầu thủ. `judge_subject` ghi `whole`, `cut`; người đứng sát mép dưới thì hỏi thêm `ai/pose.feet_shown` xem có thấy bàn chân không.
- `"net"` trong kết quả phân tích là `cull.MEASURE`. Đổi cách đo thì tăng số này: `run_cull` thấy `measured()` sai thì phân tích lại ảnh đó.

### Ảnh trùng và Stack (`library/cull.py`, `ui/main_jobs.py`, `ui/common/widgets.py`)
- `cull.group_mode(cfg)` -> `off` / `burst` / `dup` (`off` = `group_off`, ô "Ảnh trùng" không tích, mặc định). `group_items` chỉ so mỗi ảnh với **tấm ngay trước** (cùng máy, cách nhau ≤ `dup_window`, mặc định 0,7 s), nhóm dài tối đa `DUP_SPAN` = 10 s. Chế độ `dup` so thêm nội dung bằng `signature2` (16×16 vùng giữa + HOG 4×4×8) và `similarity2`, ngưỡng `DUP_SPLIT` theo độ nhạy.
- Ảnh thư mục cũ chưa có `sig2`: `run_cull` chạy `pipeline.dup_sig_job` ở tiến trình phụ (`bridge.sig` -> `on_sig`) rồi mới gom.
- `_mark_group` ghi vào `Item.extra`: `group`, `group_n`, `group_best`, `stack_top`, `stack_t`, `stack_i` (ảnh tốt nhất đứng đầu). `nostack` = người dùng đã Unstack, lần lọc sau giữ là ảnh lẻ.
- `FilterProxy.stacks_on` ẩn ảnh không phải `stack_top` của stack đang gộp; `expanded` là tập stack đang mở. `lessThan` khi sắp theo giờ xếp cả stack liền nhau, đầu stack trước.
- `ThumbDelegate` vẽ huy hiệu `⧉ n` / `i/n` và 2 khung lệch phía sau; nhấp huy hiệu -> `on_stack`. **Không** đặt thuộc tính tên `flags` cho proxy (đè `QSortFilterProxyModel.flags()`): bộ lọc cờ là `flag_filter`.

### Auto Tone, Color Mixer AUTO, Smart Denoise
- `develop.auto_tone(rgb, edit)`: dò toạ độ (coordinate descent) 6 thanh tone + Vibrance để thống kê sáng (`_tone_stats`, vùng giữa ảnh nặng ×2) tiến tới `auto_targets` (học từ ảnh mẫu LrC của CES). Chi phí `_tone_cost` có phạt nhẹ để không đẩy thanh ra biên; khoảng ở `AUTO_RANGES`.
- **AI Auto Tone v2**: `ai_tone.analyze(rgb)` lấy đặc trưng cảnh + mặt (`ai_scene`), `CESModel` dự đoán các đích độ sáng theo phong cách CES (học từ ảnh ban đã chỉnh, càng lạ thì càng ít tin), cộng độ lệch cá nhân từ `ai_style.StyleMemory`, rồi `develop.auto_tone(..., targets=...)` dò các thanh kéo. Người dùng sửa thanh rồi sang ảnh khác thì `ai_tone.learn()` lưu chênh lệch. `develop.auto_tone` giải hai bước: đo toàn khung trước, mặt nằm ngoài khoảng cho phép (`t.face` .. `FACE_MAX`) mới dò tiếp với `t["frame"]` giữ khung không tối đi. **Trong nhà**: `edit["scene"] == "indoor"` (đặt bởi `dv.scene_of(tên preset)` khi áp preset, cả lúc ingest) thì chắc chắn, không có thì `ai_scene.indoor(emb)`; đích do `_indoor_targets` tính từ chính ảnh (điểm sáng nhất về `INDOOR_TOP`), không dùng trung độ của `CESModel`. File học: `presets/ai_style.json` (đổi chỗ bằng biến môi trường `CES_STYLE_FILE`, dùng khi chạy thử để không đụng dữ liệu thật).
- **Đo sáng theo da**: có mặt người thì `targets` có thêm `skin` (phần sáng của da, `SKIN_IRE`), `face` (giữa khuôn mặt, `FACE_IRE`) và `top` (trần cho nền sáng). `develop._tone_cost` khi đó để hai số của da quyết định, độ sáng cả khung chỉ còn nặng `SKIN_FRAME`. Mốc IRE đo ở bản nhỏ của ảnh nên thấp hơn số đo trên ảnh lớn khoảng 2.
- **Ngược sáng**: `auto_tone` thấy khung đã sáng (`BACKLIT`) mà da còn thiếu quá `LIFT_FROM` thì giải lại theo khung cảnh rồi `_lift()` kéo thêm `SKIN_LUM` (Luminance kênh Cam, Đỏ), còn thiếu mới tới Shadows. Trần 60: cao hơn thì điểm ảnh lẫn màu ở mép da bắt đầu lộ. `edit["auto_lum"]` nhớ số của người dùng và số sau khi cộng, `undo()` trả lại số gốc trước khi tính, nên bấm lại không cộng dồn. Auto của Color Mixer (`ai_tone.mixer`, FULL AUTO gọi qua `recolour=True`) làm tương tự với `edit["auto_mix"]`; hai phần đều đo khi chưa kể phần kia rồi cộng lại (`_on_top`, có trần), nên bấm nút nào trước cũng ra cùng số. Tới 1.11.0 chỗ này là một mask dáng người (`"auto": masking.LIFT`); ảnh cũ còn mask đó vẫn dựng như trước (áp trước Auto trắng da, `masking.first`) và mask được gỡ khi chạy Auto lại.
- **Cả loạt chụp**: `pipeline.tone_job` trả kèm `seen` (số đo của ảnh). `QuickDevelop._auto_done` ghi từng ảnh ngay khi tính xong, cả nhóm xong thì `_even()` gọi `settle.even()` để các tấm chụp liền nhau dùng chung một bộ thanh. Một ảnh lẻ (Develop) thì không qua bước này.
- **Sân cỏ buổi tối**: `colormatch.night_pitch()` cho biết ảnh giống sân đêm cỡ nào (khung có mảng tối lớn và có cỏ). Dùng ở Auto của Color Mixer (`NIGHT_PITCH`), nút Auto màu (`core.scene_target`, đích `assets/auto_mau/san_co_dem.json`) và Auto trắng da (`skintone.NIGHT`). Tính trên bản nhỏ cố định nên xem trước và xuất chọn giống nhau.
- **Thành phần 3D LUT của AI Auto Tone** (`engine/ai_tone.py`): mô hình Image-Adaptive 3D LUT (Apache-2.0, `models/lut3d_fivek.npz`). `lut_weights` chạy CNN (5 tích chập stride 2 + InstanceNorm + LeakyReLU, tích chập 8×8 cuối) bằng numpy trên ảnh 256×256 -> 3 trọng số; `build_lut` trộn 3 bảng 33³ đánh số [kênh, b, g, r]; `apply_lut` nội suy tam tuyến như `trilinear.c` gốc. `targets(cur)`: trung độ = trung bình (mô hình, `auto_targets`), các đích khác theo `auto_targets`; `auto_tone` gọi `develop.auto_tone(..., targets=...)`. Develop (nút Basic, Ctrl+U) và Quick Develop dùng hàm này. `QuickDevelop.run_tone(items, label)` chạy theo lô: quá `FEW` ảnh thì gửi `pipeline.tone_job` sang `JobPool` với `first=True` (chen trước ảnh đang chờ phân tích), ít ảnh thì tính ở QThreadPool cho khỏi chờ mở tiến trình (nhiều lô song song, `busy("tone")`). `develop.auto_tone` dựng thử khoảng 90 lần mỗi ảnh nên truyền `memo` cho `apply_global` để giữ các bước không đổi; `poll_ingest` (`ui/folder_io.py`) gọi nó cho ảnh mới khi `cfg["live"]["ai_tone"]` bật (ô tick trong Quick Develop, các bảng đồng bộ qua `main._quick_devs`). Trọng số .pth gốc được đổi bằng bộ đọc pickle chỉ cho phép tensor (không cần torch); app chỉ đọc .npz.
- `colormatch.auto_balance(rgb, edit, parts=("hue", "sat", "lum"))`: chỉ đặt các thanh HSL thuộc `parts` (không đụng Temp / Tint; Lum kẹp ±20) theo `BALANCED_HUE` (màu ký ức: da, trời, cỏ) và `BALANCED_SAT`. Chỉ kéo dải đang lệch trong ±20° / ±6°, không đẩy hai dải kề nhau ngược chiều.
- `denoise.smart_params(lum, col)` (Smart Denoise khi nhiễu nhẹ, dưới `AI_FROM`): từ mức nhiễu đo ở độ phân giải gốc (`estimate_file`) -> `nr_lum ≈ 0,75 × Auto`, `nr_color`, và làm nét bù chỉ ở viền (`sharp_masking` cao). Hệ số chọn bằng thí nghiệm SSIM so với ảnh sạch.

### GPU (`engine/accel.py`)
- `configure(on)` chỉ bật OpenCL nếu `benchmark()` cho thấy GPU nhanh hơn CPU; ảnh nhỏ hơn `MIN_PIXELS` luôn chạy CPU. `gaussian()` / `sep_filter()` dùng `cv2.UMat` khi bật, nếu lỗi tự quay về CPU.
- `GpuMixin.auto_gpu()` (`ui/main_gpu.py`) đo ngầm một lần cho mỗi card rồi tự bật (`gpu_test` = tên card đã đo, "đang đo" = lần trước sập giữa chừng); người dùng tự đổi trong Cài đặt thì `gpu_by_user` = True và app không tự đổi nữa.
- `MainWindow` gọi `accel.configure(cfg["app"]["gpu"])` lúc khởi động; tiến trình xuất gọi lại trong `export_job` (mỗi tiến trình có trạng thái OpenCL riêng).

- **Chạy mô hình** (`ai/ort.py`): `Net(tên, file)` là một mô hình một đầu vào, một đầu ra; chạy GPU nếu `ort.on` có tên nó, lỗi giữa chừng thì tự về CPU. `pipeline.gpu_benchmark()` đo cả bốn (`face`, `people`, `skin`, `burn`) ở tiến trình phụ, `GpuMixin.on_face_gpu` chọn và nhớ vào `app.face_gpu_test`. GPU chỉ bật ở tiến trình phụ: driver có làm sập thì app vẫn sống. `ort.cap = 1` và `pipeline._threads(1)` ở tiến trình phụ: đã có một tiến trình cho mỗi nhân.
- **Thứ tự việc** (`library/jobpool.py`): `now=True` (xuất ảnh, và những gì lượt xuất đang chờ) trước `first=True` (việc vừa bấm: FULL AUTO, AI Auto, dò nháy) trước việc nền (phân tích, tìm da cả loạt). `fill(..., then=)` của `MaskService`, `DenoiseService` đưa các ảnh đang được chờ lên đầu hàng.
- **Tìm da cả loạt**: `MaskService._share` giao `pipeline.mask_job` cho `main.pool` (loại trong `FAR`), chỉ ảnh đang mở ở Develop mới làm ngay trong app. Dò nháy cả loạt: `FlickerService._share` giao `pipeline.flicker_job` theo từng loạt chụp; loạt nào `flicker.daylight` thì bỏ qua.
- **Dò mặt** (`ai/faceai.py`): file YuNet ghi cứng đầu vào 320 × 320, `_Yunet.session` thay hai con số đó để có phiên cho từng cỡ ảnh. `GpuMixin.measure_face_gpu()` gửi `faceai.benchmark` sang tiến trình phân tích ở lần phân tích đầu của mỗi phiên bản, `on_face_gpu` quyết định và ghi `app.face_gpu_test`; `analyze_job` đọc lại qua `pipeline.face_gpu(cfg)`. GPU chỉ có một mà mọi tiến trình cùng dùng, nên điều kiện tính cả số tiến trình. Không bật GPU ở tiến trình giao diện: driver sập thì chỉ mất tiến trình phụ, `JobPool` mở nhóm mới và `on_pool_crash` chuyển dò mặt về CPU.

### Live Ingest (`ui/main_live.py`, `ui/folder_io.py`, `library/catalog.py`)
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
- Máy ảnh gửi thẳng vào app: `ftp_server.Box` là máy chủ FTP (pyftpdlib) chạy ở một luồng nền, `ui/culling/cam_ftp.py` là cửa sổ và `CamFtpMixin`. Ảnh ghi vào `.autoedit/nhan_ftp/*.part`, đủ byte mới đổi tên vào thư mục đích, rồi Live Ingest nhặt lên như mọi ảnh khác. Tài khoản chỉ có quyền gửi vào và tạo thư mục (`CMDS`); `nearby()` chỉ cho mạng nội bộ.
- Quyền dùng app: `library/access.py` (mã máy, kiểm giấy phép, hỏi máy chủ), `ui/login.py` (cửa sổ đăng nhập, Tài khoản, gia hạn nền), máy chủ là Google Apps Script `tools/quan_ly/may_chu.gs`. Có `assets/quyen.json` thì app mới đòi mã; ghi file đó bằng `tools/quan_ly/ket_noi.py`. `splash.run()` hỏi trước khi dựng cửa sổ chính. Giấy phép là chuỗi JSON ký RSA-SHA256, app kiểm bằng `pow(s, 65537, n)`, không cần thư viện. Web app của Google không có "bảng tính đang mở" nên máy chủ mở bảng theo mã ghi lúc cài đặt.
- Vừa màn hình nhỏ (`ui/common/wrap.py`): thanh công cụ mới thì dùng `wrap_bar()` thay `QHBoxLayout`, để thiếu chỗ là xuống dòng; vách ngăn chia theo cửa sổ dùng `AutoSplit`. Đừng đặt bề rộng tối thiểu làm cửa sổ chính đòi quá 1000 điểm (laptop Full HD phóng 150 % chỉ còn 1280).
- Ba chỗ `ftp_server` phải bọc lại pyftpdlib 2.x: (1) mất kết nối giữa chừng bị báo là "đã nhận xong", nên `_Transfer` tự phân biệt và trả lỗi 426; (2) ở chế độ Active, đối tượng cũ đóng nhầm socket của máy ảnh vừa nối sau, nên `_Active` nhớ là đã giao socket đi; (3) thư viện trả lời 226 rồi mới giao file, nên `_Transfer.handle_close` cất ảnh vào chỗ thật trước, không cất được thì trả lỗi 451. Nâng cấp thư viện thì chạy lại các ca này trước khi bỏ phần bọc.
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

### Ảnh JPG hỏng
- `autoedit/__init__.py` bật `PIL.ImageFile.LOAD_TRUNCATED_IMAGES` cho mọi tiến trình. `core.is_truncated()` kiểm dấu FFD9 để cảnh báo.
- Phân tích lỗi thì lưu `Item.extra["err_sig"]` (cỡ + giờ sửa file). `run_cull` bỏ qua ảnh lỗi có chữ ký file không đổi, nên không lặp phân tích lại mãi.

## 5. Các lớp giao diện lớn và cách chia file

`MainWindow` và `DevelopTab` có rất nhiều lệnh nên được chia thành **mixin**: mỗi file một việc, chỉ chứa method, không có `__init__`. Muốn tìm một lệnh thì tìm theo việc trong bảng này.

| Lớp | File | Lo việc gì |
|---|---|---|
| `MainWindow` | `ui/mainwindow.py` | trạng thái chung, khởi tạo, đổi tab, lưu cài đặt, mở và đóng cửa sổ |
| | `ui/main_layout.py` | dựng giao diện: thanh tab, cột trái, thanh lọc, lưới, ô preview |
| | `ui/main_menus.py` | thanh menu, phím tắt |
| | `ui/main_select.py` | chọn ảnh, Tag, Loại, sao, nhãn màu, chuyển ảnh |
| | `ui/main_preview.py` | ô preview của Culling: nạp ảnh, zoom, crop, tách cửa sổ, xem lớn |
| | `ui/main_color.py` | auto màu theo preset đã đo, bù màu theo máy, ảnh nào được gắn logo |
| | `ui/main_live.py` | Live Ingest: bật tắt, cài đặt, tab phiên |
| | `ui/main_jobs.py` | việc nền: phân tích, lọc, xuất, FTP, thanh tiến trình |
| | `ui/main_gpu.py`, `ui/main_help.py` | đo và chọn GPU; sách hướng dẫn, phím tắt, Learn |
| | `ui/folder_io.py`, `ui/culling/*_ops.py`, `ftp_receive.py`, `collect.py` | mở thư mục; chép, đổi tên, Ingest, nhận FTP, bộ sưu tập |
| | `ui/develop/tether.py`, `ui/prefs/ops.py` | chụp nối máy; áp Cài đặt vào app đang chạy |
| `DevelopTab` | `ui/develop/develop_tab.py` | ảnh đang mở, đổi giá trị thanh (`set_value`), Auto Tone, zoom, Before / After |
| | `ui/develop/layout.py`, `panels.py` | khung của tab; các panel chỉnh ở cột phải |
| | `ui/develop/render.py` | dựng ảnh xem trước ở luồng nền |
| | `ui/develop/tools.py`, `mask_ui.py`, `shape_ui.py` | Crop, Upright, Spot, Red Eye, kéo trên ảnh; Masking; Nắn dáng |
| | `ui/develop/library.py`, `lr_import.py` | History, Snapshots, Presets, Copy / Paste / Sync; nhập preset Lightroom |
| | `ui/develop/keys.py`, `menus.py` | phím tắt, Lights Out, toàn màn hình; menu |
| | `colormatch_ui.py`, `colorsync_ui.py`, `flicker_ui.py`, `smartdn_ui.py`, `skin_ui.py`, `skin_box.py` | khớp màu theo ảnh mẫu, đồng bộ màu, khử nháy, khử nhiễu, Auto trắng da (`skin_box.py`: khối của Quick Develop và phần chung) |

- Mixin dùng thuộc tính của lớp chính (`self.item`, `self.rows`, `self.cfg`...). Chức năng mới cần thuộc tính mới thì khởi tạo nó trong `__init__` của lớp chính.
- Method dựng giao diện tên là `_ui_<phần>` hoặc tên của panel; `__init__` chỉ gọi chúng theo thứ tự trên màn hình.
- `setVisible(True)` / `show()` chỉ gọi **sau khi** widget đã nằm trong layout. Gọi sớm thì nó loé lên thành một cửa sổ riêng và phím tắt ngừng chạy; `tools/kiem_tra_nhanh.py` có bắt lỗi này. Bỏ một widget thì `hide()` rồi `deleteLater()`, không `setParent(None)`.
- Hai mixin không được có method trùng tên: Python lặng lẽ lấy cái đứng trước. `RetouchTab` cố ý ghi đè vài method của `DevelopTab`.

### Giao diện tối
- Develop dùng `theme.dev_css("#objectName")`, stylesheet kiểu Lightroom. Culling dùng `theme.flat_css(...)`: cùng nền đó, phủ thêm nút phẳng, thanh kéo tròn, ô tích và công tắc xanh. Ảnh mũi tên và dấu tích lấy từ `assets/ui`.
- Biểu tượng được vẽ bằng QPainter: `theme.icon(kind, size, color, hover_color)`. Muốn thêm biểu tượng thì thêm một dòng vào `SHAPES` trong `ui/common/icons.py` (chuỗi nét trên lưới 20 × 20), hoặc một nhánh trong `_draw` nếu hình phức tạp. `icon()` tự nhớ kết quả.
- Dải ảnh của Develop, Edit và cửa sổ xem lớn đều tạo bằng `common.widgets.film_strip()`.
- Lưu ý khi sửa stylesheet:
  - Không đặt `min-height:0` cho nút, vì nút sẽ bị bóp mất.
  - Chữ có `&` phải viết `&&`.

## 6. Việc hay gặp

### Thêm một thanh kéo vào Develop

Ví dụ thanh `glow` (0 đến 100) trong panel Effects.

1. `engine/develop.py`:
   - thêm `"glow": 0.0` vào `DEFAULTS`. Giá trị này phải nghĩa là "không làm gì": ảnh chỉ lưu những khoá khác mặc định.
   - thêm `"glow"` vào nhóm của nó trong `GROUPS`, và thành một mục trong `COPY_ITEMS` + `COPY_LAYOUT`. Nhờ đó công tắc của panel, Copy, Sync, Preset, Reset đều hiểu thanh mới.
   - viết phép tính ở `apply_global` (cần chạy trước crop) hoặc `apply_output` (sau crop, theo cỡ ảnh ra). Bỏ qua hẳn khi giá trị bằng 0.
   - phép tính có dùng bán kính theo điểm ảnh thì nhân với `nr_scale` / `px_scale`; có dùng số đo hoặc toạ độ của cả ảnh thì xét `view` (lúc phóng to chỉ dựng một phần ảnh).
2. `ui/develop/panels.py`, trong `_effects`: `self._row(p, "glow", "Glow", 0, 100)`. Kéo, gõ số, nhấp đúp để về 0, History, đồng bộ nhiều ảnh có sẵn từ đây.
3. `ui/learn/l_develop.py`: thêm một dòng mô tả. Bài học và thẻ hiện khi rê chuột đều lấy từ đó.
4. `engine/lrpreset.py`, bảng `PAIRS`: nếu Lightroom có thanh tương ứng, để preset nhập vào mang theo.
5. `HUONG_DAN.md` và `CHANGELOG.md`: một dòng cho người dùng.

Muốn nhanh hơn thì viết thêm bản Rust sau khi bản numpy đã đúng: một hàm trong `native/src/dev.rs`, một trường trong `Params` ở **cả hai** phía, rồi tăng `ABI`.

### Thêm một lệnh có phím tắt

- Culling và lệnh chung: một dòng `item(...)` trong `_menu_<tên>` của `ui/main_menus.py`.
- Develop: một dòng trong bảng của `ui/develop/menus.py`. Phím không có trong menu thì thêm vào `shortcut_map()` của `keys.py`.
- Ghi phím mới vào `SHORTCUT_HELP` (`keys.py`) để bảng phím tắt Ctrl+/ có nó.

### Thêm một tuỳ chọn trong Cài đặt

Thêm khoá vào `prefs.DEFAULTS`, một dòng `bind(...)` trong thẻ tương ứng của `ui/prefs/window.py`, và phần áp dụng trong `apply_prefs` nếu cần có tác dụng ngay.

### Bật lại tab Edit

Xem `autoedit/ui/edit/README.md`.

## 7. Đường dẫn, cấu hình, mô hình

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

## 8. Kiểm tra sau khi sửa

```bash
python tools/kiem_tra_nhanh.py
```

Script này không cần ảnh thật. Các bước:
1. nạp đủ mọi module;
2. so kết quả phần Rust với bản numpy: ghép lớp, chỉnh màu Develop, đọc đầu file;
3. đọc ảnh RAW (file DNG tự tạo);
4. RAM: tiến trình phụ tự tắt khi app bị tắt ngang;
5. mô hình AI: đủ file, tách người chạy được;
6. dựng ảnh qua pipeline, khớp màu, chấm điểm lọc, ghi / đọc PSD;
7. mở cửa sổ chính, đi qua mọi tab và mọi bài Learn (offscreen, không dùng `config.json` thật).

Thêm `--no-gui` để bỏ bước giao diện. Mã thoát 0 nghĩa là tất cả đều đạt.

Nên chạy thêm:
- `python -m pyflakes autoedit run_gui.py tools` để bắt import thừa hoặc tên chưa định nghĩa. Lỗi này hay gặp khi chuyển method giữa các mixin.
- `CES_NO_NATIVE=1 python tools/kiem_tra_nhanh.py` để chắc app vẫn chạy khi không có thư viện Rust.
- Thử tay trên một thư mục ảnh thật: mở, lọc, kéo thanh ở Develop, tạo mask Chủ thể, chép sang ảnh khác, xuất JPG.

GitHub Actions chạy script này trên Windows trước khi đóng gói; bước nào lỗi thì không có bản phát hành.

## 9. Đóng gói exe (Windows)

- Chạy `Dong_Goi_EXE.bat`. File này dùng PyInstaller với `CES_Studio.spec` (chế độ onedir) và kết quả nằm ở `dist/CES Studio/`.
- `tools/installer/CES_Studio.nsi` (NSIS 3) tạo file cài đặt `dist/CES_Studio_Setup_<phiên bản>.exe`. `Dong_Goi_EXE.bat` gọi bước này, phiên bản lấy từ `autoedit/__init__.py` qua `tools/installer/version.py`.
  - Trình cài tiếng Việt, ảnh lấy từ `tools/installer/res/`. Hai ảnh này được tạo từ logo CES (`ve_hinh.py`): wizard 328×628 và header 300×114, đều là BMP.
  - Mục trong Settings → Apps dùng chung khoá `HKCU\...\Uninstall\CES Studio` với bộ cài dạng script. Gặp bản cũ (khoá `AutoPhotoDesk`) thì chuyển dữ liệu sang rồi dọn.
  - Biên dịch được cả trên Linux (`apt install nsis`) để kiểm tra script: `makensis -WX -DDIST=<thư mục dist> tools/installer/CES_Studio.nsi`.
- Spec đã loại các thư viện Qt không dùng: Quick / QML / PDF / WebEngine / bàn phím ảo / opengl32sw / file dịch Qt. Nếu sau này dùng thêm module Qt nào, kiểm tra danh sách `DROP` và `excludes` trong spec.
- Kiểm tra bản đóng gói: đặt biến môi trường `APD_SMOKE_TEST=<file kết quả>` rồi chạy exe. App mở xong, chạy thử AI khử nhiễu ở tiến trình riêng, ghi `SMOKE OK ...` vào file đó và tự thoát.
- GitHub: `.github/workflows/build.yml` làm đúng các bước của `Dong_Goi_EXE.bat` trên máy Windows của GitHub, cùng lúc dựng bản macOS (hai loại chip) và Linux, chạy thử từng bản. Đạt cả ba hệ mới đăng. Tự chạy khi đổi `APP_VERSION` trên nhánh `main` (hoặc bấm Run workflow); đẩy lên nhánh `thu/...` thì chỉ dựng và thử. File cài đặt được đăng ở mục Releases với thẻ `v<phiên bản>`.

### macOS và Linux
- `tools/dong_goi_mac_linux.py` chạy ngay trên hệ cần đóng gói: PyInstaller với cùng `CES_Studio.spec`, rồi macOS ra `.dmg`, Linux ra `.deb` và `.tar.xz`. Không đóng gói chéo được.
- Chỗ cài của hai hệ này không ghi được, nên `paths.APP_ROOT` trỏ về thư mục của người dùng; `host.seed()` chép cài đặt mẫu (`mau/` trong bản đóng gói) ra đó ở lần mở đầu tiên. Không ghi gì vào trong `.app`: ghi là hỏng chữ ký, máy không cho mở nữa.
- `requirements-macos.txt` giữ phiên bản thư viện còn chạy trên macOS 13 và máy Intel. Bản `.app` chỉ có chữ ký tự ký; muốn hết bước "Open Anyway" thì cần tài khoản Apple Developer để ký và gửi Apple kiểm.
- Bản Linux dựng trên Ubuntu 22.04 để chạy được trên các bản mới hơn. Thư viện Qt cần mà không gói kèm thì khai ở `NEEDS`.
- Tiến trình con luôn mở kiểu `spawn` như Windows (`host.prepare`).
- `tools/kiem_tra_chu.py` mở app bằng font thật của từng hệ, báo chữ nào bị cắt, cửa sổ có rộng quá không. Chạy ở mỗi lần dựng.
- Phần Rust: `restore.rs` chỉ có mã vector cho x86-64; trên chip Apple `ai/upnet.py` tự chuyển sang onnxruntime.

### Bộ cài / gỡ 1 click
- `Cai_Dat.bat` gọi `tools/installer/cai_dat.ps1`, `Go_Cai_Dat.bat` gọi `tools/installer/go_cai_dat.ps1`. Cả hai chạy bằng Windows PowerShell 5.1, không cần Admin.
- Bộ cài tự chọn chế độ:
  - **exe**: cạnh script có `CES Studio.exe` hoặc `dist\CES Studio\`.
  - **source**: tìm hoặc cài Python 3.10–3.13, tạo `.venv` trong thư mục cài, `pip install -r requirements.txt`, chạy `tools/kiem_tra_nhanh.py --no-gui`.
- Cài vào `%LOCALAPPDATA%\CES Studio`, ghi `install_info.json`, đăng ký `HKCU\...\Uninstall\CES Studio`.
- Danh sách dữ liệu người dùng không bị ghi đè khi cài lại (`$UserData`: config.json, presets, logo, splash_logo.png) phải **giống nhau ở cả hai script**.
- Đổi phiên bản: `python tools/doi_phien_ban.py sua` (bản sửa lỗi, tăng số cuối) hoặc `tinh-nang` (thêm tính năng, tăng số giữa). Lệnh sửa cả `APP_VERSION`, `$AppVersion` và dòng đầu sách hướng dẫn.
- File `.ps1` lưu UTF-8 **có BOM** (PowerShell 5.1 mới đọc đúng tiếng Việt); file `.bat` chỉ dùng chữ không dấu.

## 10. Quy ước

- Bình luận, docstring và chữ trên giao diện viết bằng tiếng Việt. Bình luận nói **vì sao**, không kể lại code làm gì. Tên biến / hàm viết tiếng Anh, kiểu `snake_case`, lớp viết `CamelCase`.
- Ảnh trong bộ nhớ là `float32` RGB 0..1, kích thước (H, W, 3). Mask là `float32` 0..1, (H, W).
- Hàm chạy lâu (phân tích, xuất, tách người) không được chạy ở luồng giao diện:
  - Dùng `ui/common/jobs.FnJob` + `QThreadPool` cho việc trong cùng tiến trình.
  - Dùng `MainWindow.pool.submit(hàm, ..., first=True nếu người dùng đang chờ)` cho việc hàng loạt. Hàm phải nằm ở cấp module và không import Qt.
- Không thêm thư viện mới nếu chưa thật cần, vì exe sẽ nặng thêm. Mô hình AI mới nên chọn loại chạy được bằng `onnxruntime` hoặc `cv2.dnn`.
- Không dùng tên hay thương hiệu Adobe trong preset và tên chức năng.
