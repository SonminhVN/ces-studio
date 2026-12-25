#!/usr/bin/env bash
# Dựng app iPhone, iPad. dung_ios.sh <may|gia> [tính năng cargo]     cần: máy Mac có Xcode
#   may: file .ipa chưa ký cho máy thật     gia: thư mục .app cho iOS Simulator
set -euo pipefail
cd "$(dirname "$0")"
case "$1" in may) target=aarch64-apple-ios; platform=iPhoneOS;; gia) target=aarch64-apple-ios-sim; platform=iPhoneSimulator;; *) echo "may hoặc gia"; exit 2;; esac
extra=${2:-}
export IPHONEOS_DEPLOYMENT_TARGET=16.0
version=$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -1)
export RUSTFLAGS="--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}/registry/src=thu_vien --remap-path-prefix=$(cd .. && pwd)=ces --remap-path-prefix=$HOME=nha ${RUSTFLAGS:-}"
cargo build --release --target "$target" --no-default-features --features "mobile${extra:+,$extra}"
app="ra/$1/Payload/CES Studio.app"
mkdir -p "$app"
cp "target/$target/release/ces_app" "$app/ces_app"
cp bieu_tuong/ios_120.png "$app/AppIcon60x60@2x.png"; cp bieu_tuong/ios_180.png "$app/AppIcon60x60@3x.png"
cp bieu_tuong/ios_152.png "$app/AppIcon76x76@2x~ipad.png"; cp bieu_tuong/ios_167.png "$app/AppIcon83.5x83.5@2x~ipad.png"
short=${version%%-*}; build=$short.$([[ $version == *-* ]] && echo "${version##*.}" || echo 999)
cat > "$app/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleDisplayName</key><string>CES Studio</string>
<key>CFBundleName</key><string>CES Studio</string>
<key>CFBundleExecutable</key><string>ces_app</string>
<key>CFBundleIdentifier</key><string>vn.ces.studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
<key>CFBundleShortVersionString</key><string>$short</string>
<key>CFBundleVersion</key><string>$build</string>
<key>CFBundleDevelopmentRegion</key><string>vi</string>
<key>CFBundleSupportedPlatforms</key><array><string>$platform</string></array>
<key>CFBundleIcons</key><dict><key>CFBundlePrimaryIcon</key><dict><key>CFBundleIconFiles</key><array><string>AppIcon60x60</string></array></dict></dict>
<key>CFBundleIcons~ipad</key><dict><key>CFBundlePrimaryIcon</key><dict><key>CFBundleIconFiles</key><array><string>AppIcon60x60</string><string>AppIcon76x76</string><string>AppIcon83.5x83.5</string></array></dict></dict>
<key>LSRequiresIPhoneOS</key><true/>
<key>MinimumOSVersion</key><string>16.0</string>
<key>UIDeviceFamily</key><array><integer>1</integer><integer>2</integer></array>
<key>UILaunchScreen</key><dict/>
<key>UIStatusBarStyle</key><string>UIStatusBarStyleLightContent</string>
<key>UIUserInterfaceStyle</key><string>Dark</string>
<key>UISupportedInterfaceOrientations</key><array><string>UIInterfaceOrientationPortrait</string><string>UIInterfaceOrientationLandscapeLeft</string><string>UIInterfaceOrientationLandscapeRight</string></array>
<key>UISupportedInterfaceOrientations~ipad</key><array><string>UIInterfaceOrientationPortrait</string><string>UIInterfaceOrientationPortraitUpsideDown</string><string>UIInterfaceOrientationLandscapeLeft</string><string>UIInterfaceOrientationLandscapeRight</string></array>
<key>NSPhotoLibraryAddUsageDescription</key><string>Để lưu ảnh đã chỉnh vào thư viện ảnh của bạn.</string>
<key>NSCameraUsageDescription</key><string>Để chụp ảnh mới rồi chỉnh ngay trong app.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
<key>ITSAppUsesNonExemptEncryption</key><false/>
</dict></plist>
P
plutil -lint "$app/Info.plist"
if [ "$1" = may ]; then (cd ra/may && zip -qry "../ces_studio_ios_chua_ky.ipa" Payload); fi
ls -la ra
