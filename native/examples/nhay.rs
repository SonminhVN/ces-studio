//! Đối chiếu flicker.rs với bản Python: đọc 0.bin, 1.bin... (w, h u32, RGB 8 bit) của một loạt chụp. Chạy bởi tools/doi_chieu_nhay.py.
use ces_core::{flicker::*, plane::Bytes};
use std::{env, fs, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let all: Vec<_> = (0..).map_while(|i| fs::read(format!("{dir}/{i}.bin")).ok()).map(|d| {
        let n = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize;
        Bytes { w: n(0), h: n(4), v: d[8..].to_vec() }.cut(0, 0, n(0), n(4))
    }).collect();
    let t = Instant::now();
    let ms: Vec<Shot> = all.iter().map(|p| measure(p).unwrap()).collect();
    let a = t.elapsed().as_secs_f64();
    let r = analyse(&ms, Sense::Medium);
    println!("  2.0: đo {:.2} giây, dò {:.2} giây", a, t.elapsed().as_secs_f64() - a);
    for (i, r) in r.iter().enumerate() {
        println!("  {i}: {:?} ev {:+.3} sọc {:.3} màu {:+.3} f {:.2}", r.kind, r.ev, r.band, r.tint, r.fix.as_ref().map_or(0.0, |f| f.f));
        let mut p = all[i].clone();
        apply(&mut p, r.fix.as_ref(), 100.0, 0.0);
        let mut q = all[i].clone();
        apply(&mut q, None, 0.0, 100.0);
        fs::write(format!("{dir}/khu_{i}.bin"), p.v.iter().chain(&q.v).flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
    }
}
