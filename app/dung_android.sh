#!/usr/bin/env bash
# Dựng file APK. dung_android.sh <arm64|x64> [tính năng cargo]     cần: dx (dioxus-cli 0.7.10), Android SDK, NDK, JDK 17
# Ra: app/ra/ces_studio_<loại>.apk, chưa ký (ký: tools/ky_apk). Có thêm tính năng tu_thu thì ký bằng khoá thử để cài vào máy ảo.
set -euo pipefail
cd "$(dirname "$0")"
case "$1" in arm64) target=aarch64-linux-android;; x64) target=x86_64-linux-android;; *) echo "arm64 hoặc x64"; exit 2;; esac
extra=${2:-}; export DX_TELEMETRY_ENABLED=false
version=$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -1)
# không để lộ đường dẫn máy dựng trong app; căn trang 16 KB cho máy Android đời mới
export RUSTFLAGS="--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}/registry/src=thu_vien --remap-path-prefix=$(cd .. && pwd)=ces --remap-path-prefix=$HOME=nha -C link-arg=-Wl,-z,max-page-size=16384 ${RUSTFLAGS:-}"
dx build --platform android --release --target "$target" --no-default-features --features "mobile${extra:+,$extra}" || { echo "dx hỏng"; exit 1; }
gen=$(dirname "$(find target/dx -path "*android/app/gradlew" | head -1)")
main=$gen/app/src/main
python3 - "$gen" "$version" <<'P'
import re, sys, pathlib
gen, version = pathlib.Path(sys.argv[1]), sys.argv[2]
g = gen / "app/build.gradle.kts"; s = g.read_text()
n = [int(x) for x in re.findall(r"\d+", version)] + [0] * 4                    # 2.0.0-dev.5 -> 2000005, bản chính thức 2.0.0 -> 2000999
code = n[0] * 10**6 + n[1] * 10**4 + n[2] * 1000 + (n[3] if "-" in version else 999)
s = re.sub(r"versionCode = \d+", f"versionCode = {code}", s); s = re.sub(r'versionName = ".*?"', f'versionName = "{version}"', s)
s = s.replace("isMinifyEnabled = true", "isMinifyEnabled = false")               # Rust gọi các lớp Java theo tên, rút gọn mã là gãy mà máy ảo không bắt được
g.write_text(s)
m = gen / "app/src/main/AndroidManifest.xml"; s = m.read_text()                 # đổi chế độ tối, cỡ chữ, gập máy: app tự co giãn, không mở lại từ đầu
s = re.sub(r'android:configChanges="[^"]*"', 'android:configChanges="orientation|screenLayout|screenSize|smallestScreenSize|keyboard|keyboardHidden|navigation|uiMode|fontScale|density|locale|layoutDirection"', s)
s = re.sub(r'\s*<meta-data android:name="android.app.(lib|func)_name"[^>]*/>', "", s)
s = s.replace("<application ", '<application android:allowBackup="false" ', 1)       # kho ảnh của app không chép lên đám mây
m.write_text(s)
res = gen / "app/src/main/res"
for f in list(res.glob("mipmap*/ic_launcher*")) + list(res.glob("drawable*/ic_launcher*")): f.unlink()
(res / "values/colors.xml").write_text('<resources><color name="nen">#1A1A1B</color></resources>')
(res / "values/strings.xml").write_text('<resources><string name="app_name">CES Studio</string></resources>')
(res / "mipmap-anydpi-v26").mkdir(exist_ok=True)
(res / "mipmap-anydpi-v26/ic_launcher.xml").write_text('<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/nen"/><foreground android:drawable="@mipmap/hinh"/></adaptive-icon>')
P
mkdir -p "$main/res/mipmap-xxxhdpi" && cp bieu_tuong/android.png "$main/res/mipmap-xxxhdpi/hinh.png"
kind=$([ -n "$extra" ] && echo debug || echo release)
(cd "$gen" && ./gradlew --no-daemon -q "assemble${kind^}")
mkdir -p ra
cp "$gen/app/build/outputs/apk/$kind/"*.apk "ra/ces_studio_$1.apk"
ls -la ra
