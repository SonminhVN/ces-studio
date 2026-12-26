//! Auto màu của Develop: đưa cân bằng trắng, phân bố sáng tối, độ sáng khuôn mặt, độ đậm và mười hai dải màu của ảnh về gần một đích đã đo sẵn.
//! Cùng phép tính với process_array ở autoedit/engine/core.py và match_hues ở colorprofile.py. learn() đo một lần trên bản nhỏ, apply() dùng cho mọi cỡ
//! nên bản xem và bản xuất giống nhau.
use crate::plane::{lab, percentile, Plane};
use rayon::prelude::*;

pub const SIDE: usize = 900;
const FINE: usize = 4096; // số mức của bảng tra L
const BINS: usize = 12;
const WIDE: f64 = 360.0 / BINS as f64;

/// Một dải màu: sắc độ, độ đậm, độ sáng, phần diện tích.
#[derive(Clone, Copy, Default)]
pub struct Bin {
    pub h: f64,
    pub c: f64,
    pub l: f64,
    pub frac: f64,
}

/// Đích màu, đo sẵn từ một bộ ảnh.
#[derive(Clone)]
pub struct Goal {
    pub keep_tone: bool, // nền mỗi ảnh một khác thì không ép phân bố sáng tối
    pub wb_strength: f64,
    pub light: Vec<f64>, // L ở các mức 0 tới 100 %
    pub neutral_ab: [f64; 2],
    pub chroma_median: f64,
    pub face: f64,
    pub face_ab: Option<[f64; 2]>,
    pub hue_bins: Vec<Bin>,
}

/// Những gì phải làm với một ảnh.
#[derive(Clone)]
pub struct Fix {
    gain: [f32; 3],                  // nhân kênh, trong không gian tuyến tính
    curve: Vec<f32>,                 // bảng tra L
    face: Option<(f32, Vec<[f32; 4]>)>, // tăng giảm riêng quanh mặt, khung mặt theo tỉ lệ ảnh
    deep: f32,
    hue: Option<Vec<[f32; 3]>>,      // bảng 256 x 256 theo (b, a): cộng L, a mới, b mới
}

fn wrap(d: f64) -> f64 {
    (d + 180.0).rem_euclid(360.0) - 180.0
}

fn middle(v: &mut [f32]) -> f64 {
    percentile(v, 50.0) as f64
}

fn linear(v: f32) -> f32 {
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}

fn curved(v: f32) -> f32 {
    if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }
}

/// Lab -> sRGB, cắt về 0..1.
fn unlab([l, a, b]: [f32; 3]) -> [f32; 3] {
    let fy = (l + 16.0) / 116.0;
    let back = |f: f32| if f > 0.206893 { f * f * f } else { (f - 16.0 / 116.0) / 7.787 };
    let y = if l > 7.9996 { fy * fy * fy } else { l / 903.3 };
    let fy = if l > 7.9996 { fy } else { 7.787 * y + 16.0 / 116.0 };
    let (x, z) = (back(fy + a / 500.0) * 0.950456, back(fy - b / 200.0) * 1.088754);
    [3.240479 * x - 1.53715 * y - 0.498535 * z, -0.969256 * x + 1.875991 * y + 0.041556 * z, 0.055648 * x - 0.204043 * y + 1.057311 * z].map(|v| curved(v.max(0.0)).min(1.0))
}

// ------------------------------------------------------------ đo
/// Các điểm da: vùng giữa khung mặt, bỏ tóc, mắt và chỗ cháy.
fn skin(p: &Plane, faces: &[[f32; 4]]) -> Option<[f64; 3]> {
    let mut v: [Vec<f32>; 3] = Default::default();
    for [x, y, w, h] in faces {
        let at = |v: f32, n: usize| (v.max(0.0) as usize).min(n);
        for r in at(y + h * 0.3, p.h)..at(y + h * 0.8, p.h) {
            for c in at(x + w * 0.25, p.w)..at(x + w * 0.75, p.w) {
                let q = &p.v[(r * p.w + c) * 3..][..3];
                if q[0] > 8.0 && q[0] < 97.0 { (0..3).for_each(|k| v[k].push(q[k])) }
            }
        }
    }
    (v[0].len() > 50).then(|| std::array::from_fn(|k| middle(&mut v[k])))
}

/// Ám màu theo điểm trắng: 5 % điểm sáng nhất còn ít màu, bỏ chỗ cháy và khuôn mặt. -> ((a, b), độ tin cậy)
fn neutral(p: &Plane, faces: &[[f32; 4]]) -> ([f64; 2], f64) {
    let inside = |i: usize| { let (x, y) = ((i % p.w) as f32, (i / p.w) as f32); faces.iter().any(|f| x >= f[0] && x < f[0] + f[2] && y >= f[1] && y < f[1] + f[3]) };
    let ok: Vec<&[f32]> = p.v.chunks_exact(3).enumerate().filter(|(i, q)| q[0] > 25.0 && q[0] < 98.5 && q[1].hypot(q[2]) < 25.0 && !inside(*i)).map(|t| t.1).collect();
    if ok.len() < 200 { return ([0.0; 2], 0.0) }
    let top = percentile(&mut ok.iter().map(|q| q[0]).collect::<Vec<_>>(), 95.0);
    let pick: Vec<&&[f32]> = ok.iter().filter(|q| q[0] >= top).collect();
    let ab = [1, 2].map(|k| middle(&mut pick.iter().map(|q| q[k]).collect::<Vec<_>>()));
    let spread = middle(&mut pick.iter().map(|q| (q[1] - ab[0] as f32).hypot(q[2] - ab[1] as f32)).collect::<Vec<_>>());
    let burnt = p.v.chunks_exact(3).filter(|q| q[0] > 97.0).count() as f64 / (p.w * p.h) as f64;
    (ab, ((15.0 - spread) / 6.0).clamp(0.0, 1.0) * ((top as f64 - 40.0) / 20.0).clamp(0.0, 1.0) * ((0.25 - burnt) / 0.15).clamp(0.0, 1.0))
}

/// Phần của một sắc độ trong từng dải, tổng bằng 1.
fn share(h: f64) -> [f64; BINS] {
    std::array::from_fn(|i| (1.0 - wrap(h - (i as f64 + 0.5) * WIDE).abs() / WIDE).max(0.0))
}

fn hues(p: &Plane) -> [Bin; BINS] {
    let k = ((p.w * p.h) as f64 / 120_000.0).sqrt().ceil().max(1.0) as usize;
    let (mut sum, mut all) = ([[0f64; 5]; BINS], 0f64); // trọng số, sin, cos, độ đậm, L
    for y in (0..p.h).step_by(k) {
        for x in (0..p.w).step_by(k) {
            let q = &p.v[(y * p.w + x) * 3..][..3];
            all += 1.0;
            let (l, c) = (q[0] as f64, q[1].hypot(q[2]) as f64);
            if c < 10.0 || l <= 6.0 || l >= 97.0 { continue }
            let h = (q[2] as f64).atan2(q[1] as f64);
            for (s, w) in sum.iter_mut().zip(share(h.to_degrees().rem_euclid(360.0))).filter(|t| t.1 > 0.0) {
                for (a, b) in s.iter_mut().zip([w, w * h.sin(), w * h.cos(), w * c, w * l]) { *a += b }
            }
        }
    }
    sum.map(|[w, s, c, deep, l]| if w < 1.0 { Bin::default() } else { Bin { h: s.atan2(c).to_degrees().rem_euclid(360.0), c: deep / w, l: l / w, frac: w / all } })
}

// ------------------------------------------------------------ các đường cong
const STEPS: usize = 1024;

/// Đường cong L đưa phân bố sáng tối của ảnh về gần đích.
fn tone_curve(from: &[f64], to: &[f64], force: f64) -> Vec<f64> {
    let rise = |v: &[f64]| { let mut m = f64::MIN; v.iter().map(|x| { m = m.max(*x); m }).collect::<Vec<_>>() };
    let (a, b) = (rise(from), rise(to));
    let xs: Vec<f64> = rise(&std::iter::once(0.0).chain(a[1..100].iter().copied()).chain([100.0]).enumerate().map(|(i, v)| v + i as f64 * 1e-6).collect::<Vec<_>>());
    let ys: Vec<f64> = std::iter::once(0.0).chain(b[1..100].iter().copied()).chain([100.0]).collect();
    let gap = 100.0 / (STEPS - 1) as f64;
    let (mut was, mut sum, mut out) = (0.0, 0.0, Vec::with_capacity(STEPS));
    for i in 0..STEPS {
        let now = between(&xs, &ys, i as f64 * gap);
        let slope = if i == 0 { 1.0 } else { ((now - was) / gap).clamp(0.4, 2.2) };
        was = now;
        sum += slope * gap;
        out.push(sum);
    }
    let (first, last) = (out[0], out[STEPS - 1] - out[0]);
    let raw: Vec<f64> = out.iter().enumerate().map(|(i, v)| { let g = i as f64 * gap; g + ((v - first) * 100.0 / last - g) * force }).collect();
    let soft: Vec<f64> = (0..STEPS as isize).map(|i| (i - 15..=i + 15).map(|j| raw[j.clamp(0, STEPS as isize - 1) as usize]).sum::<f64>() / 31.0).collect();
    rise(&soft)
}

/// Nội suy thẳng; xs tăng dần.
fn between(xs: &[f64], ys: &[f64], x: f64) -> f64 {
    let i = xs.partition_point(|v| *v <= x);
    if i == 0 { return ys[0] }
    if i == xs.len() { return ys[i - 1] }
    ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])
}

fn look_up(t: &[f32], l: f32) -> f32 {
    t[(l * ((FINE - 1) as f32 / 100.0) + 0.5).clamp(0.0, (FINE - 1) as f32) as usize]
}

// ------------------------------------------------------------ đo một ảnh, rồi áp
/// p: bản nhỏ của ảnh, sRGB 0..1. faces: khung mặt (x, y, rộng, cao) theo điểm ảnh của p.
pub fn learn(p: &Plane, faces: &[[f32; 4]], g: &Goal) -> Fix {
    let mut m = Plane::new(p.w, p.h, 3, p.v.par_chunks_exact(3).flat_map_iter(|q| lab([q[0], q[1], q[2]])).collect());
    // cân bằng trắng
    let (ab, sure) = neutral(&m, faces);
    let (mut want, most) = (g.neutral_ab, 6.0);
    let far = want[0].hypot(want[1]);
    if far > most { want = want.map(|v| v * most / far) }
    let (da, db) = (ab[0] - want[0], ab[1] - want[1]);
    let off = da.hypot(db);
    let force = 0.9 * g.wb_strength * sure * if off > 25.0 { 25.0 / off } else { 1.0 };
    let mut gain = [1.0f32; 3];
    if off >= 0.8 && force > 0.0 {
        let grey = |a: f64, b: f64| unlab([60.0, a as f32, b as f32]).map(linear);
        let (now, to) = (grey(ab[0], ab[1]), grey(ab[0] - da * force, ab[1] - db * force));
        let light = |c: [f32; 3]| 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
        gain = std::array::from_fn(|k| to[k] / now[k].max(1e-4));
        let k = light(now) / light(std::array::from_fn(|k| now[k] * gain[k])).max(1e-6);
        gain = gain.map(|v| (v * k).clamp(0.6, 1.6));
        m.v = p.v.par_chunks_exact(3).flat_map_iter(|q| lab(std::array::from_fn(|k| curved(linear(q[k]) * gain[k]).min(1.0)))).collect();
    }
    // sáng tối
    let mut curve: Vec<f32> = (0..FINE).map(|i| i as f32 * 100.0 / (FINE - 1) as f32).collect();
    let bend = |curve: &mut Vec<f32>, m: &mut Plane, f: &dyn Fn(f64) -> f64| {
        let t: Vec<f32> = (0..FINE).map(|i| f(i as f64 * 100.0 / (FINE - 1) as f64) as f32).collect();
        curve.iter_mut().for_each(|v| *v = look_up(&t, *v));
        m.v.chunks_exact_mut(3).for_each(|q| q[0] = look_up(&t, q[0]));
    };
    if !g.keep_tone && g.light.len() == 101 {
        let mut l: Vec<f32> = (0..m.h).step_by(4).flat_map(|y| (0..m.w).step_by(4).map(move |x| (y, x))).map(|(y, x)| m.v[(y * m.w + x) * 3]).collect();
        l.sort_unstable_by(f32::total_cmp);
        let from: Vec<f64> = (0..=100).map(|q| { let at = (l.len() - 1) as f64 * q as f64 / 100.0; let i = at as usize; let (a, b) = (l[i] as f64, l[(i + 1).min(l.len() - 1)] as f64); a + (b - a) * at.fract() }).collect();
        let t = tone_curve(&from, &g.light, 0.85);
        let xs: Vec<f64> = (0..STEPS).map(|i| i as f64 * 100.0 / (STEPS - 1) as f64).collect();
        bend(&mut curve, &mut m, &|x| between(&xs, &t, x));
    }
    // khuôn mặt: 60 % chỉnh cả ảnh, phần còn lại chỉ quanh mặt
    let mut face = None;
    if let Some([now, ..]) = skin(&m, faces) {
        let to = now + (g.face - now) * 0.85;
        if (to - now).abs() >= 2.0 {
            let mid = now + (to - now) * 0.6;
            let e = ((mid.clamp(3.0, 97.0) / 100.0).ln() / (now.clamp(3.0, 97.0) / 100.0).ln()).clamp(0.5, 1.8);
            bend(&mut curve, &mut m, &|x| 100.0 * (x / 100.0).powf(e));
            let more = (to - mid).clamp(-14.0, 14.0) as f32;
            if more.abs() > 0.5 {
                let (w, h) = (p.w as f32, p.h as f32);
                face = Some((more, faces.iter().map(|f| [f[0] / w, f[1] / h, f[2] / w, f[3] / h]).collect::<Vec<_>>()));
                near(&mut m, face.as_ref().unwrap());
            }
        }
    }
    // độ đậm
    let deep = middle(&mut (0..m.h).step_by(4).flat_map(|y| (0..m.w).step_by(4).map(move |x| (y, x))).map(|(y, x)| { let q = &m.v[(y * m.w + x) * 3..]; q[1].hypot(q[2]) }).collect::<Vec<_>>());
    let mut k = if deep < 1.0 || g.chroma_median <= 0.0 { 1.0 } else { (1.0 + (g.chroma_median / deep - 1.0) * 0.5).clamp(0.85, 1.2) } as f32;
    if (k - 1.0).abs() < 0.02 { k = 1.0 }
    m.v.chunks_exact_mut(3).for_each(|q| { q[1] *= k; q[2] *= k });
    Fix { gain, curve, face, deep: k, hue: hue_table(&m, faces, g) }
}

/// Bảng chỉnh theo màu, None khi không phải đổi gì.
fn hue_table(m: &Plane, faces: &[[f32; 4]], g: &Goal) -> Option<Vec<[f32; 3]>> {
    const LEAST: f64 = 0.005;
    let delta = |c: [f64; 3], t: [f64; 3], sure: f64| [wrap(t[0] - c[0]).clamp(-12.0, 12.0) * sure, (t[1] / c[1].max(1e-3)).clamp(1.0 / 1.25, 1.25).ln() * sure, (t[2] - c[2]).clamp(-6.0, 6.0) * 0.5 * sure];
    let mut d = [[0f64; 3]; BINS];
    for (i, (c, t)) in hues(m).iter().zip(&g.hue_bins).enumerate() {
        if c.frac >= LEAST && t.frac >= LEAST && c.c > 0.0 && t.c > 0.0 {
            d[i] = delta([c.h, c.c, c.l], [t.h, t.c, t.l], (c.frac / (3.0 * LEAST)).min(t.frac / (3.0 * LEAST)).min(1.0));
        }
    }
    let mut ring: Vec<[f64; 3]> = (0..360).map(|h| { let w = share(h as f64); std::array::from_fn(|k| (0..BINS).map(|i| w[i] * d[i][k]).sum::<f64>() * 0.7) }).collect();
    // màu da đo được thì ưu tiên hơn dải màu
    if let (Some([a, b]), Some([l, sa, sb])) = (g.face_ab, skin(m, faces)) {
        let turn = |a: f64, b: f64| (b.atan2(a).to_degrees().rem_euclid(360.0), a.hypot(b));
        let ((h, c), (th, tc)) = (turn(sa, sb), turn(a, b));
        if c > 4.0 {
            let v = delta([h, c, l], [th, tc, l], 1.0).map(|v| v * 0.8);
            for (i, r) in ring.iter_mut().enumerate() {
                let near = (-0.5 * (wrap(i as f64 - h) / 12.0).powi(2)).exp();
                (0..3).for_each(|k| r[k] = r[k] * (1.0 - near) + v[k] * near);
            }
        }
    }
    if ring.iter().flatten().all(|v| v.abs() <= 1e-4) { return None }
    Some((0..256 * 256).map(|i| {
        let (a, b) = ((i % 256) as f64 - 128.0, (i / 256) as f64 - 128.0);
        let (c, h) = (a.hypot(b), b.atan2(a).to_degrees().rem_euclid(360.0));
        let (n, f) = (h as usize % 360, h.fract());
        let v: [f64; 3] = std::array::from_fn(|k| ring[n][k] * (1.0 - f) + ring[(n + 1) % 360][k] * f);
        let t = ((c - 3.0) / 9.0).clamp(0.0, 1.0);
        let fade = t * t * (3.0 - 2.0 * t); // vùng trung tính giữ nguyên
        let (nh, nc) = ((h + v[0] * fade).to_radians(), c * (v[1] * fade).exp());
        [v[2] * fade * (c / 25.0).min(1.0), nc * nh.cos(), nc * nh.sin()].map(|v| v as f32)
    }).collect())
}

/// Sáng thêm, tối bớt quanh các khuôn mặt, mép mềm. p là Lab.
fn near(p: &mut Plane, (more, faces): &(f32, Vec<[f32; 4]>)) {
    // mặt nạ mềm nên dựng ở cỡ nhỏ rồi phóng lên
    let k = (240.0 / p.long() as f32).min(1.0);
    let (w, h) = (((p.w as f32 * k).round() as usize).max(1), ((p.h as f32 * k).round() as usize).max(1));
    let boxes: Vec<[f32; 4]> = faces.iter().map(|f| [f[0] * w as f32, f[1] * h as f32, f[2] * w as f32, f[3] * h as f32]).collect();
    let v = (0..w * h).map(|i| { let (x, y) = ((i % w) as f32 + 0.5, (i / w) as f32 + 0.5); boxes.iter().any(|b| ((x - b[0] - b[2] / 2.0) / (b[2] * 0.9)).hypot((y - b[1] - b[3] * 0.6) / (b[3] * 1.2)) <= 1.0) as u8 as f32 }).collect();
    let soft = Plane::new(w, h, 1, v).blur(boxes.iter().map(|b| b[2]).fold(0.0, f32::max).max(1.0) as f64 * 0.5).stretch(p.w, p.h);
    p.v.par_chunks_exact_mut(3).zip(&soft.v).for_each(|(q, m)| {
        let l = q[0];
        q[0] = (l + more * m.clamp(0.0, 1.0) * (l / 30.0).clamp(0.0, 1.0) * ((100.0 - l) / 15.0).clamp(0.0, 1.0)).clamp(0.0, 100.0);
    });
}

/// Áp vào ảnh sRGB cỡ bất kỳ.
pub fn apply(p: &mut Plane, f: &Fix) {
    let gain = f.gain != [1.0; 3];
    p.v.par_chunks_exact_mut(3).for_each(|q| {
        let mut c: [f32; 3] = std::array::from_fn(|k| q[k].clamp(0.0, 1.0));
        if gain { c = std::array::from_fn(|k| curved(linear(c[k]) * f.gain[k]).min(1.0)) }
        let [l, a, b] = lab(c);
        q.copy_from_slice(&[look_up(&f.curve, l), a, b]);
    });
    if let Some(m) = &f.face { near(p, m) }
    p.v.par_chunks_exact_mut(3).for_each(|q| {
        let (mut l, mut a, mut b) = (q[0], q[1] * f.deep, q[2] * f.deep);
        if let Some(t) = &f.hue {
            let (x, y) = ((a + 128.0).clamp(0.0, 254.999), (b + 128.0).clamp(0.0, 254.999));
            let (i, j, u, v) = (x as usize, y as usize, x.fract(), y.fract());
            let at = |j: usize, i: usize| t[j * 256 + i];
            let mix: [f32; 3] = std::array::from_fn(|k| (at(j, i)[k] * (1.0 - u) + at(j, i + 1)[k] * u) * (1.0 - v) + (at(j + 1, i)[k] * (1.0 - u) + at(j + 1, i + 1)[k] * u) * v);
            (l, a, b) = ((l + mix[0]).clamp(0.0, 100.0), mix[1], mix[2]);
        }
        q.copy_from_slice(&unlab([l, a, b]));
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lab_goes_both_ways() {
        for c in [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.8, 0.2, 0.1], [0.02, 0.01, 0.03], [0.3, 0.6, 0.9]] {
            assert!(unlab(lab(c)).iter().zip(c).all(|(a, b)| (a - b).abs() < 2e-3), "{c:?} {:?}", unlab(lab(c)));
        }
    }

    /// So với bản 1.x: CES_CAST=<thư mục có 0a.f32 (ảnh vào), 0b.f32 (ảnh bản 1.x ra), 0.txt (cỡ, khung mặt, đích), 1a.f32...> cargo test cast
    #[test]
    fn same_as_the_python_one() {
        let Ok(d) = std::env::var("CES_CAST") else { return };
        for n in 0.. {
            let Ok(j) = std::fs::read_to_string(format!("{d}/{n}.txt")) else { assert!(n > 0); return };
            let mut v = j.split_whitespace().map(|x| x.parse::<f64>().unwrap());
            let mut take = |k: usize| v.by_ref().take(k).collect::<Vec<f64>>();
            let head = take(3);
            let (w, h) = (head[0] as usize, head[1] as usize);
            let faces: Vec<[f32; 4]> = (0..head[2] as usize).map(|_| { let f = take(4); std::array::from_fn(|k| f[k] as f32) }).collect();
            let (a, light, b) = (take(2), take(101), take(6));
            let goal = Goal { keep_tone: a[0] > 0.0, wb_strength: a[1], light, neutral_ab: [b[0], b[1]], chroma_median: b[2], face: b[3], face_ab: Some([b[4], b[5]]), hue_bins: (0..BINS).map(|_| { let q = take(4); Bin { h: q[0], c: q[1], l: q[2], frac: q[3] } }).collect() };
            let read = |k: &str| Plane::new(w, h, 3, std::fs::read(format!("{d}/{n}{k}.f32")).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect());
            let (mut a, b) = (read("a"), read("b"));
            let f = learn(&a, &faces, &goal);
            apply(&mut a, &f);
            let mut e: Vec<f32> = a.v.iter().zip(&b.v).map(|(a, b)| (a - b).abs() * 255.0).collect();
            let mean = e.iter().sum::<f32>() / e.len() as f32;
            println!("{n}: lệch trung bình {mean:.3}, 99 % dưới {:.2} (trên 255)", percentile(&mut e, 99.0));
            assert!(mean < 1.5, "{n}: {mean}");
        }
    }
}
