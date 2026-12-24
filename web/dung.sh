#!/bin/sh
# Dựng bản web vào web/dist. Cần: rustup target add wasm32-unknown-unknown; cargo install wasm-bindgen-cli --version 0.2.130
set -e
cd "$(dirname "$0")"
RUSTFLAGS="-C target-feature=+simd128 --remap-path-prefix=$(cd .. && pwd)=. --remap-path-prefix=$HOME/.cargo=cargo" cargo build --release --target wasm32-unknown-unknown
rm -rf dist
mkdir -p dist/mau
wasm-bindgen --target web --no-typescript --out-dir dist target/wasm32-unknown-unknown/release/ces_studio.wasm
cp index.html assets/style.css assets/soi.png assets/soi_dau.png dist/
cp ../autoedit/assets/khoi_dong/*.jpg dist/mau/
ls -la dist
