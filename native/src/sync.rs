//! Đồng bộ màu và độ sáng giữa các ảnh chụp cùng một sự kiện nhưng khác góc máy: so theo chất liệu (áo, da, cỏ) chứ không so màu trung bình của khung.
//! Cùng phép tính với autoedit/engine/colorsync.py; lý do của từng mức nằm ở đó. Ảnh mẫu luôn giữ nguyên.
use crate::plane::{percentile, Plane};

pub const SIDE: usize = 360;
const MOST: usize = 8; // số người lớn nhất được lấy mẫu
const STAGES: [(usize, usize, f64); 3] = [(5, 3, 0.16), (8, 3, 0.11), (12, 5, 0.075)]; // từ thô đến kỹ: số nhóm, số vòng, điểm xa tâm quá mức này thì không thuộc nhóm
const KEEP: f64 = 0.9;
const SKIN: [f64; 3] = [1.0, 0.2, 0.05]; // độ tin của da mặt: đỏ, lam, sáng
const BRIGHT: f64 = 1.5;
const CAST: f64 = 0.3;
const START_CAST: f64 = 0.85;
const START: [f64; 2] = [0.85, 0.75];
const DIM: f64 = 0.03;
const CROWD: usize = 3000;
const RUNS: u64 = 5;
const LEAST: f64 = 0.02;
const PULL: f64 = 0.25;
const PULL_EV: f64 = 0.4;
const MAX_COLOR: f64 = 0.8;
const MAX_EV: f64 = 1.3;
const LUM: [f64; 3] = [0.2126, 0.7152, 0.0722];

type C3 = [f64; 3];
type C2 = [f64; 2];

fn lum(c: C3) -> f64 {
    (0..3).map(|k| c[k] * LUM[k]).sum()
}
fn lin(v: u8) -> f64 {
    let v = v as f64 / 255.0;
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}

/// Những gì cần nhớ của một ảnh để so với ảnh khác.
#[derive(Clone, Debug)]
pub struct Sample {
    lin: Vec<C3>,
    weight: Vec<f64>,
    skin: Option<(C3, f64)>,
    bright: f64,
    cast: C2,
}

fn mid(mut v: Vec<f64>) -> f64 {
    v.sort_by(f64::total_cmp);
    let n = v.len();
    if n == 0 { 0.0 } else { (v[(n - 1) / 2] + v[n / 2]) / 2.0 }
}

/// Màu da giữa các khuôn mặt: chất liệu duy nhất ảnh nào cũng có. Lấy phần sáng của giữa mặt, tránh tóc, mắt, bóng đổ.
fn skin(rgb: &Plane, faces: &[[f32; 4]]) -> Option<(C3, f64)> {
    let mut out: Vec<C3> = vec![];
    for [x, y, w, h] in faces.iter().take(6) {
        if w * 1000.0 < 14.0 * rgb.long() as f32 { continue }
        let (x0, x1) = ((x + 0.18 * w).max(0.0) as usize, ((x + 0.82 * w) as usize + 1).min(rgb.w));
        let (y0, y1) = ((y + 0.2 * h).max(0.0) as usize, ((y + 0.85 * h) as usize + 1).min(rgb.h));
        let px: Vec<(C3, f64, f32)> = (y0..y1).flat_map(|y| (x0..x1).map(move |x| (y, x))).map(|(y, x)| { let q = &rgb.v[(y * rgb.w + x) * 3..][..3]; let l = [q[0], q[1], q[2]].map(|v| { let v = v as f64; if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) } }); (l, lum(l), q[0].max(q[1]).max(q[2])) }).collect();
        if px.is_empty() { continue }
        let mut l: Vec<f32> = px.iter().map(|p| p.1 as f32).collect();
        let (lo, hi) = (percentile(&mut l, 45.0) as f64, percentile(&mut l, 92.0) as f64);
        let ok: Vec<_> = px.iter().filter(|p| p.1 >= lo && p.1 <= hi && p.2 < 0.985).collect();
        if ok.len() > 5 && mid(ok.iter().map(|p| p.1).collect()) > DIM { out.push([0, 1, 2].map(|k| mid(ok.iter().map(|p| p.0[k]).collect()))) }
    }
    let n = out.len() as f64;
    (n > 0.0).then(|| ([0, 1, 2].map(|k| mid(out.iter().map(|c| c[k]).collect())), n / (n + 2.0))) // một mặt thì tin ít, nhiều mặt thì tin nhiều
}

/// Gộp điểm gần cùng màu. Trọng số một người (hay một mảng cảnh) là căn của số điểm: người to không át người nhỏ.
fn pack(px: &[[u8; 3]], out: &mut Sample) {
    let mut bins: std::collections::HashMap<u16, (usize, C3)> = Default::default();
    for p in px {
        let b = bins.entry(((p[0] >> 3) as u16) << 10 | ((p[1] >> 3) as u16) << 5 | (p[2] >> 3) as u16).or_default();
        b.0 += 1;
        (0..3).for_each(|k| b.1[k] += lin(p[k]));
    }
    let mut v: Vec<(u16, (usize, C3))> = bins.into_iter().collect();
    v.sort_by_key(|b| (std::cmp::Reverse(b.1.0), b.0));
    let mut sum = 0;
    for (_, (n, c)) in v {
        out.lin.push(c.map(|v| v / n as f64));
        out.weight.push(n as f64 / (px.len() as f64).sqrt());
        sum += n;
        if sum as f64 >= KEEP * px.len() as f64 { break }
    }
}

/// rgb: ảnh chưa chỉnh ở Develop. boxes: khung người chuẩn hoá. faces: khung mặt, theo điểm ảnh của rgb.
pub fn sample(rgb: &Plane, boxes: &[[f32; 4]], faces: &[[f32; 4]]) -> Sample {
    let s = if rgb.long() > SIDE { rgb.fit(SIDE) } else { rgb.clone() };
    let (w, h) = (s.w, s.h);
    let px: Vec<[u8; 3]> = s.v.chunks_exact(3).map(|q| [0, 1, 2].map(|k| (q[k].clamp(0.0, 1.0) * 255.0 + 0.5) as u8)).collect();
    let top = |p: &[u8; 3]| p[0].max(p[1]).max(p[2]);
    let lit: Vec<C3> = px.iter().filter(|p| top(p) < 250).map(|p| p.map(lin)).collect();
    let tone: C3 = if lit.is_empty() { [0.0; 3] } else { [0, 1, 2].map(|k| (lit.iter().map(|c| c[k].powi(6)).sum::<f64>() / lit.len() as f64 + 1e-9).log2() / 6.0) }; // trung bình bậc 6: nghiêng về phần sáng
    let mut l: Vec<f32> = px.iter().map(|p| lum(p.map(lin)) as f32).collect();
    let bright = [90.0, 97.0].map(|q| (percentile(&mut l, q) as f64 + 1e-4).log2()).iter().sum::<f64>() / 2.0;
    let mut out = Sample { lin: vec![], weight: vec![], skin: skin(rgb, faces), bright, cast: [tone[0] - tone[1], tone[2] - tone[1]] };
    let mut scene = vec![true; w * h];
    let mut big: Vec<&[f32; 4]> = boxes.iter().collect();
    big.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    let (fw, fh) = (w as f32, h as f32);
    let mut add = |v: Vec<[u8; 3]>, dark: u8, least: usize| { let v: Vec<_> = v.into_iter().filter(|p| top(p) > dark && top(p) < 250).collect(); if v.len() > least { pack(&v, &mut out) } };
    for [x, y, bw, bh] in big.into_iter().take(MOST) {
        for r in (y * fh).max(0.0) as usize..(((y + bh) * fh) as usize).min(h) { for c in (x * fw).max(0.0) as usize..(((x + bw) * fw) as usize).min(w) { scene[r * w + c] = false } }
        let (cx, cy, rx, ry) = ((x + bw / 2.0) * fw, (y + bh / 2.0) * fh, (bw * fw * 0.36).max(1.0), (bh * fh * 0.47).max(1.0));
        add((0..w * h).filter(|i| ((i % w) as f32 - cx).powi(2) / (rx * rx) + ((i / w) as f32 - cy).powi(2) / (ry * ry) <= 1.0).map(|i| px[i]).collect(), 55, 25);
    }
    add((0..w * h).filter(|i| scene[*i]).step_by(4).map(|i| px[i]).collect(), 90, 100);
    let n: f64 = out.weight.iter().sum();
    out.weight.iter_mut().for_each(|w| *w /= n);
    out
}

struct Dice(u64);
impl Dice {
    fn next(&mut self) -> f64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 11) as f64 / (1u64 << 53) as f64
    }
    /// Một chỗ ngẫu nhiên, theo tổng dồn của các trọng số.
    fn pick(&mut self, sums: &[f64]) -> usize {
        let v = self.next() * sums[sums.len() - 1];
        sums.partition_point(|s| *s <= v).min(sums.len() - 1)
    }
}
fn sums(w: impl Iterator<Item = f64>) -> Vec<f64> {
    w.scan(0.0, |s, w| { *s += w; Some(*s) }).collect()
}

/// EV của R, B -> hệ số nhân giữ nguyên độ sáng của màu xám.
fn gain(c: C2) -> C3 {
    let g = [c[0].exp2(), 1.0, c[1].exp2()];
    g.map(|v| v / lum(g))
}
fn chroma(c: C3, g: C3) -> C2 {
    let v = [0, 1, 2].map(|k| c[k] * g[k]);
    let s = v.iter().sum::<f64>().max(1e-6);
    [v[0] / s, v[2] / s]
}
fn far(a: C2, b: C2) -> f64 {
    (a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2)
}
fn nearest(p: C2, c: &[C2]) -> (usize, f64) {
    c.iter().enumerate().map(|(i, c)| (i, far(p, *c))).min_by(|a, b| a.1.total_cmp(&b.1)).unwrap()
}

fn groups(x: &[C2], n: usize, dice: &mut Dice) -> Vec<C2> {
    let mut c = vec![x[(dice.next() * x.len() as f64) as usize]];
    while c.len() < n { let s = sums(x.iter().map(|p| nearest(*p, &c).1 + 1e-12)); c.push(x[dice.pick(&s)]) }
    for _ in 0..12 {
        let mut sum = vec![[0f64; 3]; n];
        for p in x { let j = nearest(*p, &c).0; sum[j][0] += p[0]; sum[j][1] += p[1]; sum[j][2] += 1.0 }
        c.iter_mut().zip(sum).filter(|s| s.1[2] > 0.0).for_each(|(c, s)| *c = [s[0] / s[2], s[1] / s[2]]);
    }
    c
}

/// Mỗi ảnh, mỗi nhóm: màu giữa và độ tin (đỏ, lam, sáng). Tâm nhóm được dời theo.
fn materials(all: &[Sample], order: &[[Vec<usize>; 3]], color: &[C2], centre: &mut [C2], reach: f64) -> Vec<Vec<(C3, C3)>> {
    let k = centre.len();
    let mut seats: Vec<[Vec<f64>; 2]> = vec![Default::default(); k];
    let out = all.iter().zip(order).zip(color).map(|((s, order), c)| {
        let mut o = vec![([1.0; 3], [0.0; 3]); k];
        if s.weight.is_empty() { return o }
        let g = gain(*c);
        let p: Vec<C2> = s.lin.iter().map(|c| chroma(*c, g)).collect();
        let home: Vec<Option<usize>> = p.iter().map(|p| { let (j, d) = nearest(*p, centre); (d < reach * reach).then_some(j) }).collect();
        for j in 0..k {
            let mine = |i: usize| if home[i] == Some(j) { s.weight[i] } else { 0.0 };
            let share: f64 = (0..p.len()).map(mine).sum();
            if share < LEAST { continue }
            let m: C3 = [0, 1, 2].map(|ch| { let mut sum = 0.0; let at = order[ch].iter().copied().find(|i| { sum += mine(*i); sum >= share / 2.0 }).unwrap_or(0); s.lin[at][ch] });
            // kênh gần bằng 0 (lam trong áo vàng) thì tỉ lệ toàn nhiễu: không tin
            let clear = |ch: usize| ((m[ch].min(m[1]) - 0.006) / 0.03).clamp(0.0, 1.0);
            o[j] = (m, [clear(0), clear(2), 1.0].map(|v| v * share.sqrt()));
            (0..2).for_each(|a| seats[j][a].push((0..p.len()).map(|i| mine(i) * p[i][a]).sum::<f64>() / share));
        }
        o
    }).collect();
    centre.iter_mut().zip(seats).filter(|s| !s.1[0].is_empty()).for_each(|(c, s)| *c = s.map(mid));
    out
}

fn middle(mut v: Vec<(f64, f64)>) -> f64 {
    v.sort_by(|a, b| a.0.total_cmp(&b.0));
    let half = v.iter().map(|p| p.1).sum::<f64>() / 2.0;
    let mut s = 0.0;
    v.iter().find(|p| { s += p.1; s >= half }).or(v.last()).map_or(0.0, |p| p.0)
}

/// Dời shift để value + shift của mọi ảnh về mức chung của từng nhóm. v: mỗi ảnh một dòng (số đo, độ tin). tail: lệch quá mức này thì bớt tin.
fn settle(v: &[Vec<(f64, f64)>], shift: &mut [f64], pull: f64, floor: f64, tail: f64) {
    let (n, k) = (v.len(), v[0].len());
    let pull = pull * (1.0 + 4.0 / n as f64);
    let (mut level, mut steady) = (vec![0.0; k], vec![0.0; k]);
    for j in 0..k {
        let some: Vec<(f64, f64)> = (0..n).filter(|i| v[*i][j].1 > 1e-3).map(|i| (v[i][j].0 + shift[i], v[i][j].1)).collect();
        if some.len() < 2 { continue }
        let w: f64 = some.iter().map(|s| s.1).sum();
        let l = if some.len() > 2 { middle(some.clone()) } else { some.iter().map(|s| s.0 * s.1).sum::<f64>() / w };
        (level[j], steady[j]) = (l, 1.0 / (some.iter().map(|s| (s.0 - l).abs() * s.1).sum::<f64>() / w + floor));
    }
    let calm = steady.iter().sum::<f64>() / k as f64;
    for i in 0..n {
        let want: Vec<(f64, f64)> = (0..k).map(|j| (level[j] - v[i][j].0, v[i][j].1 * steady[j])).filter(|w| w.1 > 1e-4).collect();
        if want.is_empty() { continue }
        let mut x = middle(want.clone());
        for _ in 0..4 {
            let r: Vec<f64> = want.iter().map(|(q, w)| w / (1.0 + ((q - x) / tail).powi(2))).collect();
            x = r.iter().zip(&want).map(|(r, w)| r * w.0).sum::<f64>() / (r.iter().sum::<f64>() + pull * calm);
        }
        shift[i] = x;
    }
    let m = mid(shift.to_vec());
    shift.iter_mut().for_each(|s| *s -= m);
}

fn solve(all: &[Sample], order: &[[Vec<usize>; 3]], at: usize, dice: &mut Dice) -> Vec<(C2, f64)> {
    let n = all.len();
    // khởi đầu theo da mặt và ám màu chung của khung, để lần chia nhóm đầu tiên áo vàng gặp đúng áo vàng
    let cast: C2 = [0, 1].map(|c| mid(all.iter().map(|s| s.cast[c]).collect()));
    let ratio = |s: &C3| [s[0] / s[1], s[2] / s[1]].map(|v| v.log2());
    let faces: Vec<C2> = all.iter().filter_map(|s| s.skin.map(|k| ratio(&k.0))).collect();
    let face: C2 = [0, 1].map(|c| mid(faces.iter().map(|f| f[c]).collect()));
    let mut color: Vec<C2> = all.iter().map(|s| {
        let w = [0, 1].map(|c| START_CAST * (cast[c] - s.cast[c]));
        match s.skin { Some(k) if faces.len() > 1 => [0, 1].map(|c| (w[c] + START[c] * (face[c] - ratio(&k.0)[c])) / 2.0), _ => w }
    }).collect();
    let mut ev = vec![0.0; n];
    let points: Vec<(usize, C3)> = all.iter().enumerate().flat_map(|(i, s)| s.lin.iter().map(move |c| (i, *c))).collect();
    let heavy = sums(all.iter().flat_map(|s| s.weight.iter().copied()));
    let some: Vec<usize> = if points.len() <= CROWD { (0..points.len()).collect() } else { (0..CROWD).map(|_| dice.pick(&heavy)).collect() };
    let mut mats = vec![];
    for (k, rounds, reach) in STAGES {
        let mut centre = groups(&some.iter().map(|i| chroma(points[*i].1, gain(color[points[*i].0]))).collect::<Vec<_>>(), k, dice);
        for _ in 0..rounds {
            mats = materials(all, order, &color, &mut centre, reach);
            // da mặt là một nhóm nữa: không phải đoán nhóm nên đáng tin
            mats.iter_mut().zip(all).for_each(|(m, s)| m.push(s.skin.map_or(([1.0; 3], [0.0; 3]), |(c, t)| (c, SKIN.map(|v| v * t)))));
            for (c, ch) in [(0, 0), (1, 2)] {
                let v: Vec<Vec<(f64, f64)>> = mats.iter().zip(all).map(|(m, s)| m.iter().map(|(q, t)| ((q[ch] / q[1] + 1e-4).log2(), t[c])).chain([(s.cast[c], CAST)]).collect()).collect();
                let mut one: Vec<f64> = color.iter().map(|v| v[c]).collect();
                settle(&v, &mut one, PULL, 0.05, 0.15);
                color.iter_mut().zip(one).for_each(|(v, x)| v[c] = x);
            }
        }
    }
    let zero = color[at];
    color.iter_mut().for_each(|c| *c = [0, 1].map(|k| (c[k] - zero[k]).clamp(-MAX_COLOR, MAX_COLOR)));
    let v: Vec<Vec<(f64, f64)>> = mats.iter().zip(all).zip(&color).map(|((m, s), c)| { let g = gain(*c); m.iter().map(|(q, t)| (lum([0, 1, 2].map(|k| q[k] * g[k])).max(1e-9).log2(), t[2])).chain([(s.bright, BRIGHT)]).collect() }).collect();
    (0..10).for_each(|_| settle(&v, &mut ev, PULL_EV, 0.1, 0.4));
    let e0 = ev[at];
    color.into_iter().zip(ev).map(|(c, e)| (c, (e - e0).clamp(-MAX_EV, MAX_EV))).collect()
}

/// Mức bù của từng ảnh để khớp ảnh thứ `at`: số cộng vào Temp, Tint, Exposure. Cách chia nhóm có phần ngẫu nhiên nên giải vài lượt rồi lấy giữa.
pub fn align(all: &[Sample], at: usize) -> Vec<[f32; 3]> {
    if all.len() < 2 || all[at].weight.is_empty() { return vec![[0.0; 3]; all.len()] }
    let order: Vec<[Vec<usize>; 3]> = all.iter().map(|s| [0, 1, 2].map(|c| { let mut o: Vec<usize> = (0..s.lin.len()).collect(); o.sort_by(|a, b| s.lin[*a][c].total_cmp(&s.lin[*b][c])); o })).collect();
    let runs: Vec<Vec<(C2, f64)>> = (0..RUNS).map(|r| solve(all, &order, at, &mut Dice(0x9E37_79B9_7F4A_7C15 ^ (r * 7919 + 1)))).collect();
    (0..all.len()).map(|i| {
        let m = |f: &dyn Fn(&(C2, f64)) -> f64| mid(runs.iter().map(|r| f(&r[i])).collect());
        let (r, b) = (m(&|v| v.0[0]) * std::f64::consts::LN_2, m(&|v| v.0[1]) * std::f64::consts::LN_2);
        [((r - b) / (2.0 * 0.0040)) as f32, ((r + b) / (4.0 * 0.0030)) as f32, m(&|v| v.1) as f32]
    }).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_same_shirt_gets_the_same_colour() {
        // hai góc máy: cùng cỏ, áo vàng, tường; góc sau ám xanh, tối hơn, và khung toàn cỏ
        let shot = |wide: usize, g: [f32; 3]| Plane::new(300, 200, 3, (0..60_000).flat_map(|i| { let (x, k) = (i % 300, ((i * 7919) % 97) as f32 / 1600.0); let c: [f32; 3] = if x < wide { [0.20, 0.36, 0.12] } else if x < wide + 60 { [0.80, 0.66, 0.15] } else { [0.62, 0.60, 0.58] }; [0, 1, 2].map(|j| { let l = lin(((c[j] + k) * 255.0) as u8) as f32 * g[j]; if l <= 0.0031308 { l * 12.92 } else { 1.055 * l.powf(1.0 / 2.4) - 0.055 } }) }).collect());
        let all: Vec<Sample> = [(100, [1.0, 1.0, 1.0]), (190, [0.70, 0.80, 0.92]), (60, [1.0, 1.0, 1.0])].iter().map(|(w, g)| sample(&shot(*w, *g), &[], &[])).collect();
        let v = align(&all, 0);
        assert_eq!(v[0], [0.0; 3]);
        assert!(v[1][0] > 2.0 && v[1][2] > 0.12, "ảnh ám xanh, tối được kéo ấm và sáng lên: {v:?}");
        assert!(v[2][0].abs() < 6.0 && v[2][2].abs() < 0.12, "ảnh cùng ánh sáng thì gần như giữ nguyên: {v:?}");
    }
}
