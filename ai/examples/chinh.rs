//! AI Auto Tone cho các ảnh thô (như cham.rs), in các thanh để so với Python (tools/doi_chieu_tone.py): chinh <thư mục mã nguồn> <ảnh>...
use ces_ai::Tuner;
use ces_core::{photo::Edit, plane::Plane};
use std::time::Instant;

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let m = |n: &str| std::fs::read(format!("{}/{n}", a[0])).unwrap();
    let t = Tuner::new(m("autoedit/models/face_detection_yunet.onnx"), m("ai/models/scene_lite0.onnx"), &m("ai/models/tone.bin")).unwrap();
    for f in &a[1..] {
        let d: Vec<f32> = std::fs::read(f).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
        let p = Plane::new(d[0] as usize, d[1] as usize, 3, d[2..].to_vec());
        let at = Instant::now();
        let one = t.tone(&p, &Edit::default(), false).unwrap();
        let ms = at.elapsed().as_secs_f64() * 1e3;
        let full = t.tone(&p, &Edit::default(), true).unwrap();
        // bấm lại, bấm nút khác trước: phải ra cùng một bộ số
        assert_eq!(t.tone(&p, &full, true).unwrap(), full, "bấm lần hai khác lần đầu");
        assert_eq!(Edit::unpack(&full.pack()).as_ref(), Some(&full));
        println!("{{\"ms\":{ms:.0},\"tone\":{:?},\"full\":{:?},\"lift\":{}}}", &one.pack()[..36], &full.pack()[..36], full.auto_lum.len());
    }
}
