//! Số đo cho các nút Auto của Develop: Auto White Balance, ống hút, B&W Mix, Noise Reduction. Cùng cách tính với autoedit/engine/develop.py,
//! core.py (estimate_neutral), denoise.py (_measure).
use crate::plane::{lab, percentile, Plane};
use rayon::prelude::*;

/// Temp, Tint để điểm màu này (sRGB 0..1) thành xám.
pub fn wb_from(rgb: [f32; 3]) -> (f32, f32) {
    let l = rgb.map(|v| crate::dev::to_linear(v.clamp(0.0, 1.0)).max(1e-4));
    let (r, b) = ((l[1] / l[0]).ln(), (l[1] / l[2]).ln());
    (((r - b) / 0.008).clamp(-100.0, 100.0), ((r + b) / 0.012).clamp(-100.0, 100.0))
}

/// Tìm phần sáng ít màu nhất (áo trắng, vạch sân, tường) rồi đưa nó về trung tính; không chắc thì chỉnh ít.
pub fn auto_wb(p: &Plane) -> (f32, f32) {
    let p = p.fit(600);
    let l: Vec<[f32; 3]> = p.v.chunks_exact(3).map(|q| lab([q[0], q[1], q[2]].map(|v| v.clamp(0.0, 1.0)))).collect();
    let calm: Vec<&[f32; 3]> = l.iter().filter(|c| c[0] > 25.0 && c[0] < 98.5 && c[1].hypot(c[2]) < 25.0).collect();
    if calm.len() < 200 {
        return (0.0, 0.0);
    }
    let top = percentile(&mut calm.iter().map(|c| c[0]).collect::<Vec<_>>(), 95.0);
    let white: Vec<&[f32; 3]> = calm.into_iter().filter(|c| c[0] >= top).collect();
    let mid = |f: &dyn Fn(&[f32; 3]) -> f32| percentile(&mut white.iter().map(|c| f(c)).collect::<Vec<_>>(), 50.0);
    let (a, b) = (mid(&|c| c[1]), mid(&|c| c[2]));
    let spread = mid(&|c| (c[1] - a).hypot(c[2] - b));
    let burnt = l.iter().filter(|c| c[0] > 97.0).count() as f32 / l.len() as f32;
    let sure = ((15.0 - spread) / 6.0).clamp(0.0, 1.0) * ((top - 40.0) / 20.0).clamp(0.0, 1.0) * ((0.25 - burnt) / 0.15).clamp(0.0, 1.0);
    if sure <= 0.0 {
        return (0.0, 0.0);
    }
    let (t, i) = wb_from(crate::teeth::rgb([70.0, a, b]).map(|v| v.max(1e-3)));
    let k = 0.5 + 0.5 * sure;
    ((t * k).round().clamp(-80.0, 80.0), (i * k).round().clamp(-60.0, 60.0))
}

/// B&W Mix: màu nào tối thì nâng sáng, để các màu tách nhau khi thành đen trắng.
pub fn auto_grey(p: &Plane) -> [f32; 8] {
    let p = p.fit(480);
    let mut sum = [(0f32, 0f32); 8];
    for q in p.v.chunks_exact(3) {
        let (hi, lo) = (q[0].max(q[1]).max(q[2]), q[0].min(q[1]).min(q[2]));
        let d = hi - lo;
        if d <= 0.0 {
            continue;
        }
        let hue = 60.0 * if hi == q[0] { ((q[1] - q[2]) / d).rem_euclid(6.0) } else if hi == q[1] { (q[2] - q[0]) / d + 2.0 } else { (q[0] - q[1]) / d + 4.0 };
        for (s, c) in sum.iter_mut().zip([0.0, 30.0, 60.0, 120.0, 180.0, 240.0, 270.0, 300.0]) {
            let off = (hue - c).abs();
            let k = (-(off.min(360.0 - off) / 25.0).powi(2)).exp() * d / hi;
            *s = (s.0 + k, s.1 + k * hi);
        }
    }
    sum.map(|(k, v)| if k < 1e-3 { 0.0 } else { ((0.55 - v / k) * 80.0).round().clamp(-40.0, 40.0) })
}

/// Nhiễu trong ảnh cỡ gốc -> gợi ý hai thanh Luminance, Color của Noise Reduction. Đo ở vùng giữa.
pub fn noise(p: &Plane) -> (f32, f32) {
    const CELL: usize = 24;
    let (w0, h0) = (p.w.min(1600), p.h.min(1600));
    let (w, h) = (w0 / CELL * CELL, h0 / CELL * CELL);
    if w == 0 || h == 0 {
        return (0.0, 0.0);
    }
    let (x, y) = ((p.w - w0) / 2, (p.h - h0) / 2);
    let l: Vec<[f32; 3]> = p.cut(x, y, x + w, y + h).v.par_chunks_exact(3).map(|q| lab([q[0], q[1], q[2]])).collect();
    let part = |c: usize| Plane::new(w, h, 1, l.iter().map(|v| v[c]).collect());
    let (cw, ch) = (w / CELL, h / CELL);
    let less = |a: &Plane, b: &Plane| Plane::new(w, h, 1, a.v.iter().zip(&b.v).map(|(a, b)| a - b).collect());
    let square = |p: &Plane| Plane::new(w, h, 1, p.v.iter().map(|v| v * v).collect());
    let light = part(0);
    let (mut now, mut scales) = (light.clone(), vec![]);
    for (j, n) in [(0, 0.889), (1, 0.2), (2, 0.0857)] {
        let soft = now.wavelet(1 << j);
        scales.push(square(&less(&now, &soft)).area(cw, ch).v.into_iter().map(|v| v.sqrt() / n).collect::<Vec<f32>>());
        now = soft;
    }
    let both = [1, 2].map(|c| { let p = part(c); square(&less(&p, &p.wavelet(2))) });
    let colour: Vec<f32> = Plane::new(w, h, 1, both[0].v.iter().zip(&both[1].v).map(|(a, b)| a + b).collect()).area(cw, ch).v.into_iter().map(|v| v.sqrt() / 1.2).collect();
    let mid = light.area(cw, ch).v;
    let mut got = vec![];
    for (lo, hi) in [(6.0, 15.0), (15.0, 25.0), (25.0, 40.0), (40.0, 60.0), (60.0, 80.0)] {
        let mut on: Vec<usize> = (0..mid.len()).filter(|i| mid[*i] > lo && mid[*i] < hi).collect();
        if (on.len() as f32) < (0.009 * mid.len() as f32).max(12.0) {
            continue;
        }
        on.sort_by(|a, b| scales[2][*a].total_cmp(&scales[2][*b]));
        on.truncate((on.len() * 15 / 100).max(12));
        let m = |v: &[f32]| percentile(&mut on.iter().map(|i| v[*i]).collect::<Vec<_>>(), 50.0);
        let (fine, blotch, rough) = (m(&scales[0]), m(&scales[1]), m(&scales[2]));
        let sure = ((2.8 - rough / blotch.max(1e-6)) / 0.4).clamp(0.0, 1.0) * ((fine - 0.28) / 0.12).clamp(0.0, 1.0) * (6.0 - fine).clamp(0.0, 1.0);
        got.push((fine.max(blotch) * sure, m(&colour), blotch > fine));
    }
    if got.is_empty() {
        return (0.0, 0.0);
    }
    let m = |f: fn(&(f32, f32, bool)) -> f32| percentile(&mut got.iter().map(f).collect::<Vec<_>>(), 50.0);
    let five = |v: f32| (v / 5.0).round_ties_even() * 5.0;
    let light = five(70.0 * (1.0 - (-(0.889 * m(|g| g.0) - 0.25).max(0.0) / 0.9).exp()));
    let colour = five(10.0 + 40.0 * (1.0 - (-(m(|g| g.1) - 0.2).max(0.0) / 0.8).exp()));
    let blotchy = got.iter().filter(|g| g.2).count() * 2 > got.len(); // hạt loang luôn kèm vệt màu mà thang mịn không thấy
    (light, if blotchy { colour.max(five(light * 0.6)) } else { colour })
}
