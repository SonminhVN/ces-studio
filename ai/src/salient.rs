//! Vùng chủ thể của ảnh: quanh mặt, người, không có ai thì chỗ nổi bật nhất. Cùng cách làm với autoedit/engine/subject.py.
use ces_core::{cull::Box4, plane::{percentile, Plane}};
use std::f64::consts::TAU;

pub const SIDE: usize = 900;

type C = (f64, f64);

/// Biến đổi Fourier của từng dòng (ảnh nhỏ nên tính thẳng), rồi xoay dọc thành ngang: gọi hai lần là xong hai chiều.
fn waves(v: &[C], w: usize, h: usize, sign: f64) -> Vec<C> {
    let k: Vec<C> = (0..w).map(|i| { let (s, c) = (sign * TAU * i as f64 / w as f64).sin_cos(); (c, s) }).collect();
    let mut out = vec![(0.0, 0.0); w * h];
    for (y, line) in v.chunks_exact(w).enumerate() {
        for u in 0..w {
            let (mut re, mut im, mut at) = (0.0, 0.0, 0);
            for p in line {
                let (c, s) = k[at];
                re += p.0 * c - p.1 * s;
                im += p.0 * s + p.1 * c;
                at += u;
                at -= if at >= w { w } else { 0 };
            }
            out[u * h + y] = (re, im);
        }
    }
    out
}

/// Độ nổi bật của từng điểm (spectral residual, Hou và Zhang 2007).
fn map(rgb: &Plane) -> Plane {
    let g = rgb.gray8();
    let (gw, gh) = if g.w >= g.h { (128, (128.0 * g.h as f64 / g.w as f64) as usize) } else { ((128.0 * g.w as f64 / g.h as f64) as usize, 128) };
    let s = g.linear(gw, gh);
    let f = waves(&waves(&s.v.iter().map(|v| (*v as f64, 0.0)).collect::<Vec<_>>(), gw, gh, -1.0), gh, gw, -1.0);
    let log = Plane::new(gw, gh, 1, f.iter().map(|c| (c.0.hypot(c.1) + 1e-6).ln() as f32).collect());
    let flat = log.box3();
    let g2: Vec<C> = f.iter().zip(log.v.iter().zip(&flat.v)).map(|(c, (a, b))| { let (k, turn) = (((a - b) as f64).exp(), c.1.atan2(c.0)); (k * turn.cos(), k * turn.sin()) }).collect();
    let back = waves(&waves(&g2, gw, gh, 1.0), gh, gw, 1.0);
    let n = (gw * gh) as f64;
    Plane::new(gw, gh, 1, back.iter().map(|c| ((c.0 * c.0 + c.1 * c.1) / (n * n)) as f32).collect()).blur(3.0).linear(rgb.w, rgb.h)
}

/// Khung chủ thể (x0, y0, x1, y1) chuẩn hoá. rgb: cạnh dài SIDE; faces: theo điểm ảnh; people: chuẩn hoá.
pub fn subject(rgb: &Plane, faces: &[[f32; 4]], people: &[(Box4, f32)]) -> Box4 {
    let (w, h) = (rgb.w as f32, rgb.h as f32);
    let mut all: Vec<([f32; 4], f32)> = faces.iter().map(|&[x, y, a, b]| ([x - 2.4 * a, y - 0.8 * b, x + 3.4 * a, y + 7.5 * b], a * b * 4.0)).collect();
    all.extend(people.iter().filter(|p| p.1 >= 0.45).map(|&([x, y, a, b], _)| ([x * w, y * h, (x + a) * w, (y + b) * h], a * w * b * h * 0.5)));
    if all.is_empty() {
        let m = map(rgb);
        let floor = percentile(&mut m.v.clone(), 93.0);
        let at: Vec<usize> = (0..m.v.len()).filter(|i| m.v[*i] >= floor).collect();
        let (mut xs, mut ys): (Vec<f32>, Vec<f32>) = at.iter().map(|i| ((i % m.w) as f32, (i / m.w) as f32)).unzip();
        all.push(([percentile(&mut xs, 5.0), percentile(&mut ys, 5.0), percentile(&mut xs, 95.0), percentile(&mut ys, 95.0)], 1.0));
    }
    let top = all.iter().map(|a| a.1).fold(0f32, f32::max);
    let b = all.iter().filter(|a| a.1 >= 0.2 * top).fold([f32::MAX, f32::MAX, f32::MIN, f32::MIN], |b, (a, _)| [b[0].min(a[0]), b[1].min(a[1]), b[2].max(a[2]), b[3].max(a[3])]);
    [b[0].max(0.0) / w, b[1].max(0.0) / h, b[2].min(w) / w, b[3].min(h) / h]
}
