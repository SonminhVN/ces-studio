//! Ghép HDR, panorama ngoài app, cho tools/doi_chieu_ghep.py. ghep hdr|pano ra.bin a.bin b.bin...; file: w, h u32 rồi RGB 8 bit.
use ces_core::{merge, plane::Bytes};
use std::{env, fs, time::Instant};

fn main() {
    let a: Vec<String> = env::args().skip(1).collect();
    let all: Vec<_> = a[2..].iter().map(|f| {
        let d = fs::read(f).unwrap();
        let n = |i: usize| u32::from_le_bytes(d[i..i + 4].try_into().unwrap()) as usize;
        Bytes { w: n(0), h: n(4), v: d[8..].to_vec() }.cut(0, 0, n(0), n(4))
    }).collect();
    let t = Instant::now();
    let p = if a[0] == "hdr" { merge::hdr(all, true, 0) } else { merge::panorama(&all, false, true, 120_000_000) }.unwrap_or_else(|e| { println!("{e}"); std::process::exit(1) });
    println!("{} x {}, {:.2} giây", p.w, p.h, t.elapsed().as_secs_f64());
    let mut o = [(p.w as u32).to_le_bytes(), (p.h as u32).to_le_bytes()].concat();
    o.extend(p.v.iter().map(|v| (v * 255.0 + 0.5) as u8));
    fs::write(&a[1], o).unwrap();
}
