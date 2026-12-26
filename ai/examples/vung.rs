//! Chạy Masking của bản 2.0 rồi ghi kết quả cho tools/doi_chieu_mask.py so. Vào: thư mục có anh.bin (w, h u32, RGB 8 bit), sua.bin (Local::pack), goc.bin.
use ces_ai::{sky, Cutter, Finder};
use ces_core::{local::*, plane::{Bytes, Plane}};
use std::{env, fs, sync::Arc, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let root = concat!(env!("CARGO_MANIFEST_DIR"), "/../");
    let read = |f: &str| fs::read(format!("{dir}/{f}")).unwrap();
    let model = |f: &str| fs::read(format!("{root}{f}")).unwrap();
    let put = |f: &str, d: Vec<u8>| fs::write(format!("{dir}/{f}"), d).unwrap();
    let floats = |p: &Plane| p.v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>();
    let nums = |d: Vec<u8>| d.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect::<Vec<f32>>();
    let d = read("anh.bin");
    let size = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize;
    let (w, h) = (size(0), size(4));
    let img = Bytes { w, h, v: d[8..].to_vec() }.cut(0, 0, w, h);
    let cutter = Cutter::new(model("ai/models/person.onnx"), model("autoedit/models/yolox_nano.onnx")).unwrap();
    let finder = Finder::new(model("autoedit/models/yolox_nano.onnx"), model("autoedit/models/face_detection_yunet.onnx"), model("autoedit/models/skin_multiclass.onnx"), model("ai/models/face_landmarks.onnx"), model("autoedit/models/teeth.onnx")).unwrap();
    let mut t = Instant::now();
    let mut lap = |n: &str| { println!("  {n}: {:.2} giây", t.elapsed().as_secs_f64()); t = Instant::now() };
    let person = cutter.subject(&img).unwrap();
    lap("chủ thể");
    let full = |s: &Map| Plane::new(s.w, s.h, 1, s.v.iter().map(|v| *v as f32).collect()).linear(w, h).v.iter().map(|v| *v as u8).collect::<Vec<_>>();
    put("chu_the.bin", full(&person));
    put("troi.bin", full(&sky(&img)));
    lap("trời");
    put("rang.bin", finder.teeth(&img).unwrap().v);
    lap("răng");
    // so phép tính mask: dùng vùng chủ thể của bản 1.x để hai bên cùng đầu vào
    let given = Map { w, h, v: read("vung.bin") };
    let all = Local::unpack(&nums(read("sua.bin"))).expect("thiết lập");
    let find: Find = &|p, w, h| Some(Arc::new(fitted(&given, p, &Default::default(), None, w, h)));
    lap("đọc");
    for (i, m) in all.masks.iter().enumerate() {
        put(&format!("mask_{i}.bin"), floats(&raster(m, &img, find).unwrap()));
        lap(&format!("vẽ mask {i}"));
        let mut p = img.clone();
        masks(&mut p, &[m.clone()], 1.0, find);
        put(&format!("anh_{i}.bin"), floats(&p));
        lap(&format!("mask {i}"));
    }
    let mut p = img.clone();
    heal(&mut p, &all.spots);
    unred(&mut p, &all.eyes);
    put("cham.bin", floats(&p));
    put("nguon.bin", all.spots.iter().flat_map(|s| source(&img, s.at[0], s.at[1], s.r)).flat_map(|v| v.to_le_bytes()).collect());
}
