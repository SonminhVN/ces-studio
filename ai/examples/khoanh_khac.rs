//! Nhận khoảnh khắc cho các ảnh đã giải mã (.f32: rộng, cao, rồi RGB): in ra 46 số đo, loại, độ chắc. Dùng để so với bản Python.
use ces_ai::{Eyes, Judge};
use ces_core::plane::Plane;

fn main() {
    let read = |p: &str| std::fs::read(concat!(env!("CARGO_MANIFEST_DIR"), "/../").to_owned() + p).unwrap();
    let eyes = Eyes::new(read("autoedit/models/yolox_nano.onnx"), read("autoedit/models/face_detection_yunet.onnx"), read("autoedit/models/pose_mediapipe.onnx")).unwrap();
    let judge = Judge::new(read("ai/models/scene_lite0.onnx"), &read("ai/models/moment.bin")).unwrap();
    for f in std::env::args().skip(1) {
        let v: Vec<f32> = std::fs::read(&f).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let rgb = Plane::new(v[0] as usize, v[1] as usize, 3, v[2..].to_vec());
        let (look, geo) = eyes.moment_parts(&judge, &rgb).unwrap();
        let t = std::time::Instant::now();
        let m = eyes.moment(&judge, &rgb).unwrap();
        println!("{{\"kind\":{},\"sure\":{},\"worth\":{},\"ms\":{},\"geo\":{:?},\"look\":{:?}}}", m.kind, m.sure, m.worth, t.elapsed().as_millis(), geo, &look[..40]);
    }
}
