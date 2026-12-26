//! Chấm các ảnh đã đổi sang số thô, in kết quả để so với Python (tools/doi_chieu_ai.py). Mỗi ảnh hai file: <tên>.f32 (rộng, cao, RGB 0..1) và <tên>.big.
use ces_ai::Eyes;
use ces_core::plane::{Big, Plane};
use std::time::Instant;

fn read(p: &str) -> Option<Plane> {
    let d: Vec<f32> = std::fs::read(p).ok()?.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
    Some(Plane::new(d[0] as usize, d[1] as usize, 3, d[2..].to_vec()))
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let m = |n: &str| std::fs::read(format!("{}/{n}", a[0])).unwrap();
    let e = Eyes::new(m("yolox_nano.onnx"), m("face_detection_yunet.onnx"), m("pose_mediapipe.onnx")).unwrap();
    for f in &a[1..] {
        let (rgb, big) = (read(&format!("{f}.f32")).unwrap(), read(&format!("{f}.big")).map(|b| b.bytes()));
        let big = big.as_ref().map(|b| Big::new(&b.v, b.w, b.h, usize::MAX));
        let t = Instant::now();
        let r = e.look(&rgb, big.as_ref()).unwrap();
        let ms = t.elapsed().as_secs_f64() * 1e3;
        assert_eq!(ces_ai::Report::unpack(&r.pack()).as_ref(), Some(&r));
        let num = |v: Option<f32>| v.map_or("null".into(), |v| v.to_string());
        let faces: Vec<_> = r.faces.iter().map(|(b, s)| format!("[{},{},{},{},{}]", b[0], b[1], b[2], b[3], num(*s))).collect();
        let people: Vec<_> = r.people.iter().map(|p| format!("[{:?},{},{}]", p.at, p.sure, p.face.map_or("null".into(), |f| format!("{f:?}")))).collect();
        println!("{{\"ms\":{ms:.0},\"faces_q\":[{}],\"face_sharp\":{},\"subj_sharp\":{},\"whole\":{},\"cut\":{},\"L_median\":{},\"clip_hi\":{},\"clip_lo\":{},\"score\":{},\"people\":[{}],\"c\":{:?},\"o\":{:?}}}",
            faces.join(","), num(r.face), r.subject, r.whole.map_or("null".into(), |w| w.to_string()), r.cut, r.light, r.hot, r.dark, r.score(), people.join(","), r.sign.centre, r.sign.edges);
    }
}
