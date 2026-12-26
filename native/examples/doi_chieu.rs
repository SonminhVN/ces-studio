//! Đối chiếu photo.rs với bản Python: đọc vào.bin (w, h, ảnh f32), in Auto Tone, ghi ra ảnh đã dựng. Chạy bởi tools/doi_chieu_rust.py.
use ces_core::{lens::{upright, Up}, measure, photo::{auto_tone, Edit}, plane::Plane, whole::{build, With}};
use std::{env, fs, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let floats = |f: &str| -> Vec<f32> { fs::read(format!("{dir}/{f}")).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect() };
    let v = floats("vao.bin");
    let (w, h) = (v[0] as usize, v[1] as usize);
    let img = &v[2..];
    let all = Plane::new(w, h, 3, img.to_vec());
    for i in (0..).take_while(|i| fs::exists(format!("{dir}/sua{i}.bin")).unwrap()) {
        let e = Edit::unpack(&floats(&format!("sua{i}.bin"))).expect("thiết lập");
        let t = Instant::now();
        let out = build(all.clone(), &e, With { scale: 1.0, ..Default::default() });
        eprintln!("{i}: {:.1} ms", t.elapsed().as_secs_f64() * 1e3);
        fs::write(format!("{dir}/ra{i}.bin"), out.v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
    }
    let s = floats("nho.bin");
    let e = auto_tone(&s[2..], s[0] as usize, s[1] as usize, &Edit::default());
    println!("{} {} {} {} {} {} {}", e.exposure, e.contrast, e.highlights, e.shadows, e.whites, e.blacks, e.vibrance);
    let t = Instant::now();
    println!("Upright: Rust {:?}", [Up::Level, Up::Vertical, Up::Full].map(|u| upright(&all, u)));
    eprintln!("Upright x 3: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
    println!("Auto WB: Rust {:?} | nhiễu: Rust {:?}", measure::auto_wb(&all), measure::noise(&all));
}
