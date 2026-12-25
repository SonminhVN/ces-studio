//! Tìm da rồi trắng da cho các ảnh thô, ghi kết quả ra file để so với Python (tools/doi_chieu_da.py): da <thư mục mã nguồn> <ảnh cỡ 1600> <file ra>
use ces_ai::Finder;
use ces_core::{photo::{Edit, Skin}, plane::Plane, white};
use std::time::Instant;

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let m = |n: &str| std::fs::read(format!("{}/{n}", a[0])).unwrap();
    let f = Finder::new(m("autoedit/models/yolox_nano.onnx"), m("autoedit/models/face_detection_yunet.onnx"), m("autoedit/models/skin_multiclass.onnx"), m("ai/models/face_landmarks.onnx"), m("autoedit/models/teeth.onnx")).unwrap();
    let d: Vec<f32> = std::fs::read(&a[1]).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
    let p = Plane::new(d[0] as usize, d[1] as usize, 3, d[2..].to_vec());
    let t = Instant::now();
    let area = f.find(&p).unwrap();
    let find = t.elapsed().as_secs_f64() * 1e3;
    let e = Edit { skin: Skin { amt: 100.0, ..Skin::default() }, ..Edit::default() };
    let t = Instant::now();
    let mut out = white::develop(&p.v, p.w, p.h, &e, Some(&area.at(p.w, p.h)));
    let paint = t.elapsed().as_secs_f64() * 1e3;
    out.extend(area.skin.iter().chain(&area.lips).map(|v| *v as f32 / 255.0));
    std::fs::write(&a[2], out.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>()).unwrap();
    println!("{find:.0} {paint:.0}");
}
