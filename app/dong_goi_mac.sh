#!/bin/bash
# Đóng bản macOS: dong_goi_mac.sh <file chạy> <thư mục của thu_vien_mac.sh> <phiên bản> <AppleSilicon | Intel> <thư mục ra>. Chạy trên máy Mac.
# Ra CES_Studio_2_<phiên bản>_macOS_<chip>.dmg: mở ra, kéo app vào Applications. App tự ký (ad-hoc), không có chữ ký của Apple, nên lần mở đầu
# người dùng phải bấm Open Anyway; cách làm ghi trong file chữ nằm cạnh app.
set -eu
G=$(cd "$(dirname "$0")" && pwd); BOX=$(mktemp -d); A="$BOX/CES Studio 2.app/Contents"; mkdir -p "$A/MacOS" "$A/Resources" "$5"
cp "$1" "$A/MacOS/CES Studio 2"; cp "$2/libonnxruntime.dylib" "$A/MacOS/"; cp "$G/giay_phep.txt" "$2/GIAY_PHEP_ONNX.txt" "$A/Resources/"
I=$(mktemp -d)/app.iconset; mkdir "$I"
for s in 16 32 128 256; do
    sips -z $s $s "$G/../autoedit/assets/app_icon.png" --out "$I/icon_${s}x$s.png" > /dev/null
    [ $s = 256 ] || sips -z $((s * 2)) $((s * 2)) "$G/../autoedit/assets/app_icon.png" --out "$I/icon_${s}x$s@2x.png" > /dev/null
done
iconutil -c icns -o "$A/Resources/app.icns" "$I"
# các câu hỏi quyền của macOS: nói rõ app cần để làm gì
cat > "$A/Info.plist" << HET
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>vn.ces.studio2</string>
<key>CFBundleName</key><string>CES Studio 2</string>
<key>CFBundleDisplayName</key><string>CES Studio 2</string>
<key>CFBundleExecutable</key><string>CES Studio 2</string>
<key>CFBundleIconFile</key><string>app</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$3</string>
<key>CFBundleVersion</key><string>$3</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.photography</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSSupportsAutomaticGraphicsSwitching</key><true/>
<key>NSDesktopFolderUsageDescription</key><string>Để mở thư mục ảnh bạn chọn.</string>
<key>NSDocumentsFolderUsageDescription</key><string>Để mở thư mục ảnh bạn chọn.</string>
<key>NSDownloadsFolderUsageDescription</key><string>Để mở thư mục ảnh bạn chọn.</string>
<key>NSRemovableVolumesUsageDescription</key><string>Để nhập ảnh từ thẻ nhớ.</string>
<key>NSNetworkVolumesUsageDescription</key><string>Để mở thư mục ảnh trên ổ mạng.</string>
<key>NSLocalNetworkUsageDescription</key><string>Để nhận ảnh máy ảnh gửi qua Wi-Fi, và gửi ảnh lên máy chủ FTP trong mạng.</string>
</dict></plist>
HET
codesign --force --sign - "$A/MacOS/libonnxruntime.dylib"; codesign --force --sign - "$BOX/CES Studio 2.app"; codesign --verify --deep --strict "$BOX/CES Studio 2.app"
ln -s /Applications "$BOX/Applications"
cat > "$BOX/Mở lần đầu.txt" << 'HET'
1. Kéo CES Studio 2 vào Applications.
2. Mở app. macOS báo không kiểm tra được nhà phát triển: bấm Done (Xong).
3. Vào System Settings (Cài đặt hệ thống) → Privacy & Security (Quyền riêng tư & Bảo mật), kéo xuống dưới, bấm Open Anyway (Vẫn mở).
Chỉ phải làm một lần cho mỗi bản. App chưa mua chữ ký của Apple nên mới có bước này.

Phím tắt: dùng ⌘ thay cho Ctrl, ⌥ thay cho Alt.
HET
hdiutil create -quiet -volname "CES Studio 2" -srcfolder "$BOX" -fs HFS+ -format UDZO -ov "$5/CES_Studio_2_$3_macOS_$4.dmg"
