//! Chạy Nắn dáng của bản 2.0 cho tools/doi_chieu_dang.py so. Vào: thư mục có anh.bin (w, h u32, RGB 8 bit).
use ces_ai::{measure, Eyes, Finder};
use ces_core::{plane::Bytes, shape::*};
use std::{env, fs, sync::Arc, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let model = |f: &str| fs::read(format!("{}/../autoedit/models/{f}", env!("CARGO_MANIFEST_DIR"))).unwrap();
    let marks = fs::read(concat!(env!("CARGO_MANIFEST_DIR"), "/models/face_landmarks.onnx")).unwrap();
    let d = fs::read(format!("{dir}/anh.bin")).unwrap();
    let size = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize;
    let (w, h) = (size(0), size(4));
    let img = Bytes { w, h, v: d[8..].to_vec() }.cut(0, 0, w, h);
    let eyes = Eyes::new(model("yolox_nano.onnx"), model("face_detection_yunet.onnx"), model("pose_mediapipe.onnx")).unwrap();
    let finder = Finder::new(model("yolox_nano.onnx"), model("face_detection_yunet.onnx"), model("skin_multiclass.onnx"), marks, model("teeth.onnx")).unwrap();
    let t = Instant::now();
    let b = Arc::new(measure(&eyes, &finder, &img).unwrap());
    println!("  đo dáng {:.2} giây: {} người, {} đoạn thẳng nền, {} mặt", t.elapsed().as_secs_f64(), b.people.len(), b.lines.len(), b.people.iter().filter(|p| !p.face.is_empty()).count());
    let put = |f: &str, v: Vec<f32>| fs::write(format!("{dir}/{f}"), v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
    put("nguoi.bin", b.people.iter().flat_map(|p| p.middle().into_iter().chain(p.half).chain(p.torso.into_iter().flatten())).collect());
    for (k, (name, ..)) in SLIDERS.iter().enumerate().chain([(DIALS, &("Tất cả 40", false, 0.0))]) {
        let mut s = Shape::default();
        if k < DIALS { s.all[k] = 100.0 } else { s.all = [40.0; DIALS] }
        let t = Instant::now();
        let f = field(Some(&b), b.size, &s);
        let spent = t.elapsed().as_secs_f64();
        let f = f.unwrap();
        put(&format!("t{k}.bin"), [f.w as f32, f.h as f32].into_iter().chain(f.v.iter().flatten().copied()).collect());
        let t = Instant::now();
        let out = warp(&img, &f);
        println!("  {name}: trường {:.0} ms, nắn {:.0} ms", spent * 1e3, t.elapsed().as_secs_f64() * 1e3);
        if k == DIALS { put("anh_ra.bin", out.v) }
    }
}
