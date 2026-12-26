//! Đo mắt của vài ảnh, cho tools/doi_chieu_mat.py so. mat a.bin b.bin...: w, h, W, H u32, RGB 8 bit cỡ nhỏ rồi cỡ lớn.
use ces_ai::{blink::{read, Moods}, Finder};
use ces_core::plane::Bytes;
use std::{env, fs, time::Instant};

fn main() {
    let model = |f: &str| fs::read(format!("{}/../{f}", env!("CARGO_MANIFEST_DIR"))).unwrap();
    let finder = Finder::new(model("autoedit/models/yolox_nano.onnx"), model("autoedit/models/face_detection_yunet.onnx"), model("autoedit/models/skin_multiclass.onnx"), model("ai/models/face_landmarks.onnx"), model("autoedit/models/teeth.onnx")).unwrap();
    let moods = Moods::new(model("ai/models/face_moods.onnx")).unwrap();
    let t = Instant::now();
    for f in env::args().skip(1) {
        let d = fs::read(f).unwrap();
        let n = |i: usize| u32::from_le_bytes(d[i * 4..i * 4 + 4].try_into().unwrap()) as usize;
        let (w, h, bw, bh) = (n(0), n(1), n(2), n(3));
        let img = |at: usize, w: usize, h: usize| Bytes { w, h, v: d[at..at + w * h * 3].to_vec() };
        let g = read(&finder, &moods, &img(16, w, h).cut(0, 0, w, h), Some(&img(16 + w * h * 3, bw, bh)), None).unwrap();
        println!("{}", g.pack().iter().map(|v| format!("{v:.3}")).collect::<Vec<_>>().join(" "));
    }
    eprintln!("{:.2} giây", t.elapsed().as_secs_f64());
}
