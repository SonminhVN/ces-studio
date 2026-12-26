//! Retouch một ảnh thô để đối chiếu với bản Python: retouch <vào.bin> <rộng> <cao> <ra.bin> <14 số của Retouch>. Ảnh: f32 RGB xếp liền.
use ces_ai::{Finder, FACES};
use ces_core::{plane::Plane, retouch::{Canvas, Retouch}};
use std::{env, fs, time::Instant};

fn main() {
    let a: Vec<String> = env::args().skip(1).collect();
    let (w, h) = (a[1].parse().unwrap(), a[2].parse().unwrap());
    let rgb = Plane::new(w, h, 3, fs::read(&a[0]).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect());
    let m = |p: &str| fs::read(p).unwrap();
    let f = Finder::new(m("../autoedit/models/yolox_nano.onnx"), m("../autoedit/models/face_detection_yunet.onnx"), m("../autoedit/models/skin_multiclass.onnx"), m("models/face_landmarks.onnx"), m("../autoedit/models/teeth.onnx")).unwrap();
    let t = Instant::now();
    let faces = f.faces(&rgb.fit(FACES)).unwrap();
    let find = t.elapsed().as_millis();
    let r = Retouch::unpack(&a[4..].iter().map(|v| v.parse().unwrap()).collect::<Vec<f32>>()).unwrap();
    let mut c = Canvas::new(&rgb, &faces);
    let t = Instant::now();
    let out = c.apply(&rgb, &r);
    let first = t.elapsed().as_millis();
    let t = Instant::now();
    c.apply(&rgb, &Retouch { heal: r.heal * 0.9, even: r.even * 0.9, ..r });
    println!("{} mặt, {} đốm, tìm mặt {find} ms, lần đầu {first} ms, kéo thanh {} ms", c.faces(), c.healed(), t.elapsed().as_millis());
    let mut skin = c.area(w, h, &r);
    skin.extend(out.v);
    fs::write(&a[3], skin.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>()).unwrap();
}
