//! Đồng bộ màu và khớp màu ngoài app, cho tools/doi_chieu_mau.py so. Vào: thư mục có 0.bin, 1.bin... (w, h, số khung, số mặt; khung; mặt; RGB 8 bit).
use ces_core::{alike::{self, Want}, photo::Edit, plane::Bytes, sync};
use std::{env, fs};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let mut shots = vec![];
    while let Ok(d) = fs::read(format!("{dir}/{}.bin", shots.len())) {
        let n = |i: usize| u32::from_le_bytes(d[i * 4..i * 4 + 4].try_into().unwrap()) as usize;
        let (w, h, a, b) = (n(0), n(1), n(2), n(3));
        let four = |at: usize, k: usize| -> Vec<[f32; 4]> { (0..k).map(|i| std::array::from_fn(|j| { let p = at + (i * 4 + j) * 4; f32::from_le_bytes(d[p..p + 4].try_into().unwrap()) })).collect() };
        shots.push((Bytes { w, h, v: d[16 + (a + b) * 16..].to_vec() }.cut(0, 0, w, h), four(16, a), four(16 + a * 16, b)));
    }
    let v = sync::align(&shots.iter().map(|(p, b, f)| sync::sample(p, b, f)).collect::<Vec<_>>(), 0);
    let tone = alike::gather(&shots[..shots.len() / 2].iter().map(|s| alike::measure(&s.0)).collect::<Vec<_>>());
    let w = Want { force: 0.85, wb: true, hsl: true, light: true };
    let fit: Vec<Vec<f32>> = shots[shots.len() / 2..].iter().map(|s| { let e = alike::fit_to(&s.0, &Edit::default(), &tone, &w); [vec![e.temp, e.tint, e.exposure], e.hue.to_vec(), e.sat.to_vec(), e.lum.to_vec()].concat() }).collect();
    println!("{v:?}\n{fit:?}");
}
