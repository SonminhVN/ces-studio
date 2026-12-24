#!/bin/sh
# Dựng bản web vào web/dist. Cần: rustup target add wasm32-unknown-unknown; cargo install wasm-bindgen-cli --version 0.2.130
set -e
cd "$(dirname "$0")"
FLAGS="-C target-feature=+simd128 --remap-path-prefix=$(cd .. && pwd)=. --remap-path-prefix=$HOME/.cargo=cargo"
(cd ai && RUSTFLAGS="$FLAGS" cargo build --release --target wasm32-unknown-unknown) &          # luồng phụ chạy AI
RUSTFLAGS="$FLAGS" cargo build --release --target wasm32-unknown-unknown
wait $!
rm -rf dist
mkdir -p dist/mau
wasm-bindgen --target web --no-typescript --out-dir dist target/wasm32-unknown-unknown/release/ces_studio.wasm
cp index.html assets/style.css assets/soi.png assets/soi_dau.png dist/
cp ../autoedit/assets/khoi_dong/*.jpg dist/mau/
wasm-bindgen --target no-modules --no-typescript --out-dir dist/ai ai/target/wasm32-unknown-unknown/release/ces_worker.wasm
cat dist/ai/ces_worker.js ai/look.js > dist/ai/look.js
rm dist/ai/ces_worker.js
for m in yolox_nano face_detection_yunet pose_mediapipe skin_multiclass; do cp ../autoedit/models/$m.onnx dist/ai/; done
cp ../ai/models/*.onnx ../ai/models/tone.bin dist/ai/
# địa chỉ kèm mã phiên bản: vừa đăng bản mới thì trình duyệt không trộn file cũ trong bộ nhớ đệm với file mới
V=$(find dist -type f | sort | xargs cat | cksum | cut -d" " -f1)
sed -i "s#\./ces_studio\.js#&?v=$V#; s#\./ces_studio_bg\.wasm#&?v=$V#; s#href=\"style\.css#&?v=$V#; s#<script type=\"module\">#&\nglobalThis.CES_V = \"$V\";#" dist/index.html
ls -la dist
