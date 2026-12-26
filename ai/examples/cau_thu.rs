//! Tả và gom cầu thủ, cho tools/doi_chieu_cau_thu.py so. Vào: thư mục có 0.bin, 1.bin... (w, h u32, số khung u32, khung, RGB 8 bit) và gio.bin.
use ces_ai::{squad::*, Finder, Judge};
use ces_core::{plane::Bytes, squad::{gather, Seen, Shot, Usual}};
use rayon::prelude::*;
use std::{env, fs, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let model = |f: &str| fs::read(format!("{}/../{f}", env!("CARGO_MANIFEST_DIR"))).unwrap();
    let judge = Judge::new(model("ai/models/scene_lite0.onnx"), &model("ai/models/moment.bin")).unwrap();
    let finder = Finder::new(model("autoedit/models/yolox_nano.onnx"), model("autoedit/models/face_detection_yunet.onnx"), model("autoedit/models/skin_multiclass.onnx"), model("ai/models/face_landmarks.onnx"), model("autoedit/models/teeth.onnx")).unwrap();
    let marker = Marker::new(model("ai/models/face_mark.onnx")).unwrap();
    let nums = |d: &[u8]| d.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect::<Vec<f32>>();
    let when = nums(&fs::read(format!("{dir}/gio.bin")).unwrap());
    let t = Instant::now();
    let all: Vec<Vec<Seen>> = (0..when.len()).into_par_iter().map(|i| {
        let d = fs::read(format!("{dir}/{i}.bin")).unwrap();
        let n = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize;
        let (w, h, k) = (n(0), n(4), n(8));
        let boxes: Vec<[f32; 4]> = nums(&d[12..12 + k * 16]).chunks_exact(4).map(|b| b.try_into().unwrap()).collect();
        look(&judge, &finder, &marker, &Bytes { w, h, v: d[12 + k * 16..].to_vec() }.cut(0, 0, w, h), &boxes).unwrap()
    }).collect();
    println!("  tả {} ảnh: {:.1} giây", all.len(), t.elapsed().as_secs_f64());
    let t = Instant::now();
    let shots: Vec<Shot> = all.iter().zip(&when).map(|(p, w)| Shot { when: *w as f64, camera: "A", fine: false, people: p }).collect();
    let g = gather(&shots, 1.2, true, &Usual::read(&model("ai/models/players.bin")).unwrap());
    println!("  gom: {:.2} giây", t.elapsed().as_secs_f64());
    fs::write(format!("{dir}/nhom.bin"), g.iter().flat_map(|v| v.map_or(-1f32, |v| v as f32).to_le_bytes()).collect::<Vec<_>>()).unwrap();
    fs::write(format!("{dir}/ta.bin"), all.iter().flatten().flat_map(|s| s.kit.iter().copied().chain([s.sharp, s.clear])).flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
}
