//! Đối chiếu photo.rs với bản Python: đọc vào.bin (w, h, ảnh f32), in Auto Tone, ghi ra ảnh đã dựng. Chạy bởi tools/doi_chieu_rust.py.
use ces_core::photo::{auto_tone, render, Edit};
use std::{env, fs, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let floats = |f: &str| -> Vec<f32> { fs::read(format!("{dir}/{f}")).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect() };
    let v = floats("vao.bin");
    let (w, h) = (v[0] as usize, v[1] as usize);
    let img = &v[2..];
    for (i, q) in floats("sua.bin").chunks_exact(36).enumerate() {
        let a = |k: usize| -> [f32; 8] { q[k..k + 8].try_into().unwrap() };
        let e = Edit {
            temp: q[0], tint: q[1], exposure: q[2], contrast: q[3], highlights: q[4], shadows: q[5], whites: q[6], blacks: q[7], texture: q[8], clarity: q[9],
            vibrance: q[10], saturation: q[11], hue: a(12), sat: a(20), lum: a(28), bw: false,
        };
        let t = Instant::now();
        let out = render(img, w, h, &e);
        eprintln!("{i}: {:.1} ms", t.elapsed().as_secs_f64() * 1e3);
        fs::write(format!("{dir}/ra{i}.bin"), out.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
    }
    let s = floats("nho.bin");
    let e = auto_tone(&s[2..], s[0] as usize, s[1] as usize, &Edit::default());
    println!("{} {} {} {} {} {} {}", e.exposure, e.contrast, e.highlights, e.shadows, e.whites, e.blacks, e.vibrance);
}
