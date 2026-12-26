#!/bin/bash
# Dựng bản Windows 64 bit ngay trên Linux: dung_windows.sh [thư mục ra]. -> file cài và gói chạy thẳng.
# Cần: rustup target add x86_64-pc-windows-gnu; gói gcc-mingw-w64-x86-64-posix, nsis, zip, curl, python3.
set -eu
cd "$(dirname "$0")"
OUT=$(realpath -m "${1:-ra}"); V=$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -1); T=target/x86_64-pc-windows-gnu/release
export CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER=x86_64-w64-mingw32-gcc-posix
# đường dẫn trên máy dựng không nằm lại trong app
export RUSTFLAGS="--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}/registry/src=thu_vien --remap-path-prefix=$(cd .. && pwd)=ces --remap-path-prefix=$HOME=nha ${RUSTFLAGS:-}"
cargo build --release --target x86_64-pc-windows-gnu
L=$(ls -t $T/build/webview2-com-sys-*/out/x64/WebView2Loader.dll | head -1)

W=$(pwd)/target/thu_vien_windows; ./thu_vien_windows.sh "$W"

mkdir -p "$OUT"
makensis -V2 -INPUTCHARSET UTF8 "-DVERSION=$V" "-DBIN=$T/ces_app.exe" "-DLOADER=$L" "-DLIBS=$W" "-DOUT=$OUT/CES_Studio_2_Setup_$V.exe" cai_windows.nsi
# có thư mục "Du lieu" cạnh file chạy thì app cất mọi thứ vào đó: mang theo USB được
D=$(mktemp -d); mkdir -p "$D/CES Studio 2/Du lieu"; printf 'Cai dat, ma thanh vien, so ghi sao va chinh mau cua ban chay tu USB nam o day.\r\nXoa thu muc nay thi app dung cho luu chung cua may.\r\n' > "$D/CES Studio 2/Du lieu/DOC.txt"; cp $T/ces_app.exe "$D/CES Studio 2/CES Studio 2.exe"; cp "$L" giay_phep.txt "$W"/*.dll "$W/GIAY_PHEP_ONNX.txt" "$D/CES Studio 2/"
(cd "$D" && zip -qr -9 "$OUT/CES_Studio_2_${V}_Portable.zip" "CES Studio 2")
ls -la "$OUT" | grep "$V"
