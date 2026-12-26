//! Smart Deflicker: dò và khử ảnh lệch sáng, lệch màu trong loạt chụp, sọc sáng tối trong một ảnh, sân có nhiều đèn lệch pha; và cân sáng đều
//! trong từng ảnh. Cùng cách làm với autoedit/engine/flicker.py, flickermap.py, evenlight.py; mô hình và lý do của từng số nằm ở đó.
//!
//! Đơn vị EV; u = 0..1 dọc hướng đọc cảm biến (cạnh ngắn của ảnh). Ảnh dọc được xoay ngang trước khi đo (ax).
use crate::dev::to_linear;
use crate::plane::{percentile, Bytes, Plane};
use rayon::prelude::*;
use std::{collections::HashMap, f64::consts::TAU, sync::{Mutex, OnceLock}};

pub const SIDE: usize = 1024; // cạnh dài ảnh đưa vào measure
const GRID: usize = 384;
const COLS: usize = 192;
const SETS: usize = 6;
const HARM: usize = 3;
pub const MOST: usize = 24; // số ảnh nhiều nhất của một loạt
const MATCH: f64 = 0.42;
const SPREAD: f64 = 0.30;
const LUM: [f64; 3] = [0.2126, 0.7152, 0.0722];

/// Mức dò: thường, và kỹ (khi người dùng bật khử cho một ảnh cụ thể).
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Sense { Medium, High }

impl Sense {
    fn of(self, a: f64, b: f64) -> f64 {
        if self == Sense::Medium { a } else { b }
    }
    fn dc(self) -> f64 { self.of(0.15, 0.08) } // lệch sáng so với loạt mới báo
    fn band(self) -> f64 { self.of(0.13, 0.07) } // sọc: chênh sáng tối
    fn tint(self) -> f64 { self.of(0.15, 0.08) } // lệch màu đỏ - xanh
    fn coh(self) -> f64 { self.of(0.63, 0.56) } // độ đồng pha giữa các nhóm cột
    fn steady(self) -> f64 { self.of(0.6, 0.8) }
    fn area_ev(self) -> f64 { self.of(0.28, 0.21) }
    fn area(self) -> f64 { self.of(0.4, 0.3) }
}

type C = (f64, f64); // số phức
type Wave = [[C; 3]; HARM]; // từng hoạ âm, từng kênh màu: a cos + b sin

fn size(c: C) -> f64 { c.0.hypot(c.1) }
fn less(a: C, b: C) -> C { (a.0 - b.0, a.1 - b.1) }
fn dot3(v: &[f64; 3]) -> f64 { v[0] * LUM[0] + v[1] * LUM[1] + v[2] * LUM[2] }

/// Trung vị; số lượng chẵn thì trung bình hai số giữa.
fn median(mut v: Vec<f64>) -> f64 {
    if v.is_empty() { return 0.0 }
    v.sort_unstable_by(f64::total_cmp);
    let n = v.len();
    (v[n / 2] + v[(n - 1) / 2]) / 2.0
}

/// log2 của độ sáng tuyến tính, theo giá trị 0..255.
fn logs() -> &'static [f32; 256] {
    static T: OnceLock<[f32; 256]> = OnceLock::new();
    T.get_or_init(|| std::array::from_fn(|i| (to_linear(i as f32 / 255.0) + 1e-3).log2()))
}

/// Giải hệ phương trình n ẩn, R vế phải.
pub(crate) fn solve<const R: usize>(mut a: Vec<f64>, n: usize, mut b: Vec<[f64; R]>) -> Vec<[f64; R]> {
    for i in 0..n {
        let p = (i..n).max_by(|x, y| a[x * n + i].abs().total_cmp(&a[y * n + i].abs())).unwrap();
        if p != i { (0..n).for_each(|k| a.swap(i * n + k, p * n + k)); b.swap(i, p) }
        let d = if a[i * n + i].abs() < 1e-300 { 1e-300 } else { a[i * n + i] };
        let (top, rest) = a.split_at_mut((i + 1) * n);
        let pivot = &top[i * n..];
        let own = b[i];
        for (j, row) in rest.chunks_exact_mut(n).enumerate() {
            let k = row[i] / d;
            if k == 0.0 { continue }
            (i..n).for_each(|c| row[c] -= k * pivot[c]);
            (0..R).for_each(|c| b[i + 1 + j][c] -= k * own[c]);
        }
    }
    for i in (0..n).rev() {
        for c in 0..R {
            let s: f64 = (i + 1..n).map(|k| a[i * n + k] * b[k][c]).sum();
            b[i][c] = (b[i][c] - s) / if a[i * n + i].abs() < 1e-300 { 1e-300 } else { a[i * n + i] };
        }
    }
    b
}

// ------------------------------------------------------------ đo một ảnh
/// Số đo của một ảnh, đã xoay cho hướng đọc cảm biến là chiều dọc.
pub struct Shot {
    pub ax: bool, // ảnh dọc
    small: Bytes,
    fine: Bytes,
}

fn bytes(p: &Plane) -> Bytes {
    Bytes { w: p.w, h: p.h, v: p.v.iter().map(|v| (v.clamp(0.0, 1.0) * 255.0 + 0.5) as u8).collect() }
}

fn transpose(p: &Plane) -> Plane {
    let n = p.n;
    Plane::new(p.h, p.w, n, (0..p.w * p.h).flat_map(|i| { let (x, y) = (i % p.h, i / p.h); (0..n).map(move |c| (x * p.w + y) * n + c) }).map(|i| p.v[i]).collect())
}

/// rgb: cạnh dài SIDE. None: ảnh quá nhỏ.
pub fn measure(rgb: &Plane) -> Option<Shot> {
    let ax = rgb.h > rgb.w;
    let turned = ax.then(|| transpose(rgb));
    let p = turned.as_ref().unwrap_or(rgb);
    if p.w < COLS || p.h < 100 { return None }
    let s = (GRID as f64 / p.w as f64).min(1.0);
    let n = |v: usize| (v as f64 * s).round_ties_even() as usize;
    Some(Shot { ax, small: bytes(&p.area(n(p.w), n(p.h).max(24))), fine: bytes(&p.area(COLS, p.h.min(680))) })
}

// ------------------------------------------------------------ dò sọc trong một ảnh
const PARTS: [(f64, f64); 3] = [(0.0, 0.5), (0.25, 0.75), (0.5, 1.0)];
const STEPS: [(f64, f64, f64); 2] = [(10.0, 3.0, 14.0), (3.0, 14.0, 97.0)];
type Cells = [[C; SETS]; 3];
type Use = [[bool; SETS]; 3];

struct Band {
    f: f64,
    z: Wave,
    coh: f64,
}

fn pace(n: usize, i: usize) -> usize {
    ((STEPS[i].0 * n as f64 / 680.0).round_ties_even() as usize).max(1)
}

/// Độ dốc sáng tối trung vị theo hàng của từng nhóm cột, và trọng số. chan None: độ sáng.
fn slopes(m: &Shot, k: usize, chan: Option<usize>) -> (Vec<[f64; SETS]>, Vec<[f64; SETS]>) {
    let (f, t, each) = (&m.fine, logs(), COLS / SETS);
    let ok: Vec<bool> = f.v.chunks_exact(3).map(|q| { let p = q[0].max(q[1]).max(q[2]); p > 23 && p < 247 }).collect();
    let v: Vec<f32> = f.v.chunks_exact(3).map(|q| match chan { Some(c) => t[q[c] as usize], None => (0..3).map(|c| t[q[c] as usize] * LUM[c] as f32).sum() }).collect();
    (0..f.h - 2 * k).into_par_iter().map(|y| {
        let (mut g, mut w) = ([0.0; SETS], [0.0; SETS]);
        for s in 0..SETS {
            let mut d: Vec<f32> = (s * each..(s + 1) * each).filter(|x| ok[y * COLS + x] && ok[(y + 2 * k) * COLS + x]).map(|x| v[(y + 2 * k) * COLS + x] - v[y * COLS + x]).collect();
            w[s] = (d.len() as f64 / (0.3 * each as f64)).min(1.0);
            if d.len() >= 5 { let i = d.len() / 2; g[s] = *d.select_nth_unstable_by(i, f32::total_cmp).1 as f64 }
        }
        (g, w)
    }).unzip()
}

fn hann(i: usize, n: usize) -> f64 {
    0.5 - 0.5 * (TAU * (i + 1) as f64 / (n + 1) as f64).cos()
}

/// Hệ số Fourier của độ sáng (suy từ độ dốc) theo ba đoạn và từng nhóm cột, ở mỗi tần số.
fn coef(g: &[[f64; SETS]], w: &[[f64; SETS]], n: usize, i: usize, fs: &[f64]) -> Vec<Cells> {
    let k = pace(n, i);
    let parts: Vec<_> = PARTS.iter().map(|(a, b)| {
        let (from, to) = ((a * g.len() as f64) as usize, (b * g.len() as f64) as usize);
        let win: Vec<f64> = (0..to - from).map(|j| hann(j, to - from)).collect();
        let (mut sum, mut mean) = ([1e-6f64; SETS], [0.0; SETS]);
        for s in 0..SETS {
            sum[s] = win.iter().zip(&w[from..to]).map(|(h, w)| h * w[s]).sum::<f64>().max(1e-6);
            mean[s] = win.iter().zip(&w[from..to]).zip(&g[from..to]).map(|((h, w), g)| h * w[s] * g[s]).sum::<f64>() / sum[s];
        }
        let v: Vec<[f64; SETS]> = (from..to).map(|r| std::array::from_fn(|s| win[r - from] * w[r][s] * (g[r][s] - mean[s]) * 2.0 / sum[s])).collect();
        (from, v)
    }).collect();
    fs.par_iter().map(|f| {
        let turn = 2.0 * (TAU * f * k as f64 / n as f64).sin(); // chia cho 2j sin(...)
        std::array::from_fn(|p| {
            let (from, v) = &parts[p];
            let mut o = [(0.0, 0.0); SETS];
            for (r, row) in v.iter().enumerate() {
                let (sin, cos) = (-TAU * f * ((from + r + k) as f64 + 0.5) / n as f64).sin_cos();
                for (o, x) in o.iter_mut().zip(row) { o.0 += x * cos; o.1 += x * sin }
            }
            o.map(|(re, im)| (im / turn, -re / turn))
        })
    }).collect()
}

fn usable(w: &[[f64; SETS]]) -> Use {
    PARTS.map(|(a, b)| { let r = &w[(a * w.len() as f64) as usize..(b * w.len() as f64) as usize]; std::array::from_fn(|s| r.iter().map(|w| w[s]).sum::<f64>() / r.len() as f64 > 0.5) })
}

fn picked(c: &Cells, use_: &Use, on: impl Fn(usize, usize) -> bool) -> Vec<C> {
    (0..3).flat_map(|p| (0..SETS).map(move |s| (p, s))).filter(|(p, s)| use_[*p][*s] && on(*p, *s)).map(|(p, s)| c[p][s]).collect()
}

fn middle(v: &[C]) -> C {
    (median(v.iter().map(|c| c.0).collect()), median(v.iter().map(|c| c.1).collect()))
}

/// (giá trị chung, biên độ, độ đồng pha 0..1)
fn coherence(c: &Cells, use_: &Use) -> (C, f64, f64) {
    let v = picked(c, use_, |_, _| true);
    let mid = middle(&v);
    let spread = median(v.iter().map(|c| size(less(*c, mid))).collect());
    let amp = size(mid);
    (mid, amp, amp / (amp + spread + 1e-6))
}

/// Sọc đèn đều suốt khung: từng đoạn, từng nửa trái phải phải cho cùng biên độ, cùng pha. -> độ lệch lớn nhất
fn steady(c: &Cells, use_: &Use, mid: C) -> f64 {
    let (mut bad, mut n) = (0f64, 0);
    for k in 0..5 {
        let v = picked(c, use_, |p, s| match k { 0..=2 => p == k, 3 => s < SETS / 2, _ => s >= SETS / 2 });
        if v.len() >= 3 {
            n += 1;
            bad = bad.max(size(less(middle(&v), mid)) / (size(mid) + 1e-9));
        }
    }
    if n >= 3 { bad } else { 9.0 }
}

fn range(a: f64, b: f64, step: f64) -> Vec<f64> {
    (0..((b - a) / step).ceil().max(0.0) as usize).map(|i| a + i as f64 * step).collect()
}

fn count(u: &Use) -> usize {
    u.iter().flatten().filter(|v| **v).count()
}

/// Tìm sọc nháy trong một ảnh. around: chỉ xét quanh tần số này.
fn single(m: &Shot, sens: Sense, around: Option<f64>) -> Option<Band> {
    let n = m.fine.h;
    let mut best: Option<(f64, f64, f64)> = None; // điểm, tần số, độ đồng pha
    for (i, (_, lo, hi)) in STEPS.into_iter().enumerate() {
        if around.is_some_and(|f| f < lo - 0.5 || f >= hi) { continue }
        let (g, w) = slopes(m, pace(n, i), None);
        let use_ = usable(&w);
        if count(&use_) < 8 { continue }
        let fs = match around { None => range(lo, hi.min(n as f64 / 7.0), if i == 0 { 0.1 } else { 0.2 }), Some(f) => range((f - 0.5).max(2.5), f + 0.5, 0.05) };
        let co = coef(&g, &w, n, i, &fs);
        let all: Vec<(C, f64, f64)> = co.iter().map(|c| coherence(c, &use_)).collect();
        if around.is_some() {
            let j = (0..fs.len()).max_by(|a, b| (all[*a].1 * all[*a].2).total_cmp(&(all[*b].1 * all[*b].2)))?;
            best = Some((1.0, fs[j], if steady(&co[j], &use_, all[j].0) < 0.6 { all[j].2 } else { 0.0 }));
            break;
        }
        // sọc thưa dễ lẫn với cảnh: đòi đồng pha cao hơn
        let mut good: Vec<usize> = (0..fs.len()).filter(|j| { let (_, a, c) = all[*j]; c > sens.coh() + if fs[*j] < 8.0 { 0.16 } else { 0.0 } && a * 2.0 > sens.band() && a * 2.0 < 1.3 }).collect();
        good.sort_by(|a, b| (all[*b].2 * all[*b].1.min(0.3)).total_cmp(&(all[*a].2 * all[*a].1.min(0.3))));
        for j in good.into_iter().take(12) {
            // đỉnh phải nổi hẳn lên so với các tần số lân cận
            let near: Vec<f64> = (0..fs.len()).filter(|k| fs[*k] > fs[j] * 0.55 && fs[*k] < fs[j] * 1.8 && (fs[*k] - fs[j]).abs() > 2.2).map(|k| all[k].1).collect();
            let floor = median(if near.is_empty() { all.iter().map(|a| a.1).collect() } else { near });
            let (mid, amp, coh) = all[j];
            let prom = amp / (floor + 0.004);
            let score = coh * (prom / 4.0).min(1.5) * amp.min(0.3);
            if prom > 3.0 && steady(&co[j], &use_, mid) < sens.steady() && best.is_none_or(|b| score > b.0) { best = Some((score, fs[j], coh)) }
        }
    }
    let (_, mut f0, coh) = best?;
    let mut z: Wave = [[(0.0, 0.0); 3]; HARM];
    for h in 1..=HARM {
        if h as f64 * f0 >= n as f64 / 7.0 { break }
        let i = if (h as f64 * f0) < STEPS[0].2 { 0 } else { 1 };
        let (g, w) = slopes(m, pace(n, i), None);
        let use_ = usable(&w);
        if count(&use_) < 4 { break }
        if h == 1 {
            let fs = range(f0 - 0.15, f0 + 0.151, 0.01);
            let co = coef(&g, &w, n, i, &fs);
            let j = (0..fs.len()).max_by(|a, b| coherence(&co[*a], &use_).1.total_cmp(&coherence(&co[*b], &use_).1))?;
            f0 = fs[j];
        }
        let at = [h as f64 * f0];
        if h > 1 && coherence(&coef(&g, &w, n, i, &at)[0], &use_).2 < 0.6 { continue }
        for c in 0..3 {
            let (g, w) = slopes(m, pace(n, i), Some(c));
            let (mid, ..) = coherence(&coef(&g, &w, n, i, &at)[0], &use_);
            z[h - 1][c] = (mid.0, -mid.1);
        }
    }
    Some(Band { f: f0, z, coh })
}

// ------------------------------------------------------------ canh hai ảnh
/// Đường nét của ảnh, để canh: đổi sáng tối thì không đổi.
fn edges(b: &Bytes) -> Plane {
    let g = Plane::new(b.w, b.h, 1, b.v.chunks_exact(3).map(|q| (1.0 + 0.299 * q[0] as f32 + 0.587 * q[1] as f32 + 0.114 * q[2] as f32).ln()).collect()).blur(1.0);
    let (x, y) = g.slopes();
    let v: Vec<f32> = x.v.iter().zip(&y.v).map(|(a, b)| a.hypot(*b)).collect();
    let top = percentile(&mut v.clone(), 97.0);
    Plane::new(b.w, b.h, 1, v.into_iter().map(|v| v.min(top)).collect())
}

/// Phần chung của hai ảnh cỡ w x h khi ảnh sau lệch (dx, dy): (x0, y0, x1, y1) trên ảnh trước.
fn common(w: usize, h: usize, dx: isize, dy: isize) -> [usize; 4] {
    let (w, h) = (w as isize, h as isize);
    [(-dx).max(0), (-dy).max(0), (w - dx.max(0)).max(0), (h - dy.max(0)).max(0)].map(|v| v as usize)
}

/// Độ khớp (tương quan) của b với a khi b lệch (dx, dy).
fn fit(a: &Plane, b: &Plane, dx: isize, dy: isize, skip: usize) -> f64 {
    let [x0, y0, x1, y1] = common(a.w, a.h, dx, dy);
    if x1 <= x0 || y1 <= y0 || (x1 - x0) * (y1 - y0) * 20 < 7 * a.v.len() { return -1.0 }
    let (mut n, mut sa, mut sb, mut aa, mut bb, mut ab) = (0f64, 0f64, 0f64, 0f64, 0f64, 0f64);
    for y in (y0..y1).step_by(skip) {
        let (r, s) = (&a.v[y * a.w + x0..y * a.w + x1], &b.v[((y as isize + dy) as usize) * b.w + (x0 as isize + dx) as usize..]);
        for (p, q) in r.iter().step_by(skip).zip(s.iter().step_by(skip)) {
            let (p, q) = (*p as f64, *q as f64);
            (n, sa, sb, aa, bb, ab) = (n + 1.0, sa + p, sb + q, aa + p * p, bb + q * q, ab + p * q);
        }
    }
    (ab - sa * sb / n) / ((aa - sa * sa / n) * (bb - sb * sb / n)).max(1e-12).sqrt()
}

/// Độ lệch (dx, dy) để b khớp a, và độ khớp 0..1. Dò thô trên bản nhỏ 1/6 rồi tinh dần.
fn shift(a: &Plane, b: &Plane) -> (isize, isize, f64) {
    const K: isize = 6;
    let (sa, sb) = (a.area(a.w / K as usize, a.h / K as usize), b.area(b.w / K as usize, b.h / K as usize));
    let (rx, ry) = (sa.w as isize * 2 / 5, sa.h as isize * 2 / 5);
    let (_, cx, cy) = (-ry..=ry).into_par_iter().flat_map_iter(|y| (-rx..=rx).map(move |x| (x, y))).map(|(x, y)| (fit(&sa, &sb, x, y, 1), x, y)).max_by(|p, q| p.0.total_cmp(&q.0)).unwrap();
    let near = |cx: isize, cy: isize, r: isize, step: usize, skip: usize| (-r..=r).step_by(step).flat_map(|y| (-r..=r).step_by(step).map(move |x| (cx + x, cy + y))).collect::<Vec<_>>().into_par_iter().map(|(x, y)| (fit(a, b, x, y, skip), x, y)).max_by(|p, q| p.0.total_cmp(&q.0)).unwrap();
    let (_, x, y) = near(cx * K, cy * K, 6, 2, 2);
    let (c, x, y) = near(x, y, 2, 1, 1);
    let still = fit(a, b, 0, 0, 1);
    let (c, x, y) = if still >= c { (still, 0, 0) } else { (c, x, y) };
    if c > 0.0 { (x, y, c) } else { (0, 0, 0.0) }
}

// ------------------------------------------------------------ dò theo loạt
/// Hiệu theo hàng giữa hai ảnh cùng cảnh.
struct Pair {
    i: usize,
    j: usize,
    ua: Vec<f64>,
    ub: Vec<f64>,
    y: Vec<[f64; 3]>,
    w: Vec<f64>,
    dev: f64,
    side: [Vec<f64>; 2],
    tiles: Vec<f64>,
    q: Vec<Vec<f64>>,  // phần do khung hình xê dịch
    q1: Vec<Vec<f64>>, // như trên, thêm mức chung
}

/// Trung vị từng kênh của các hiệu trong một hàng; không có điểm nào thì vô cực.
fn row_median(v: &mut [Vec<f64>; 3]) -> [f64; 3] {
    std::array::from_fn(|c| { let n = v[c].len(); if n == 0 { f64::INFINITY } else { *v[c].select_nth_unstable_by(n / 2, f64::total_cmp).1 } })
}

fn sum2(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(a, b)| a * b).sum()
}

/// Bỏ khỏi v phần nằm trên các trục q.
fn clear(mut v: Vec<f64>, q: &[Vec<f64>]) -> Vec<f64> {
    let k: Vec<f64> = q.iter().map(|q| sum2(q, &v)).collect();
    q.iter().zip(k).for_each(|(q, k)| v.iter_mut().zip(q).for_each(|(v, q)| *v -= k * q));
    v
}

fn pair(a: &Shot, b: &Shot, ea: &Plane, eb: &Plane, i: usize, j: usize) -> Option<Pair> {
    if (a.small.w, a.small.h, a.ax) != (b.small.w, b.small.h, b.ax) { return None }
    let (dx, dy, c) = shift(ea, eb);
    if c < MATCH { return None }
    let (w, h, t) = (a.small.w, a.small.h, logs());
    let [x0, y0, x1, y1] = common(w, h, dx, dy);
    let (cols, half) = (x1 - x0, (x1 - x0) / 2);
    let fair = |s: &Shot, k: usize| { let q = &s.small.v[k * 3..][..3]; let p = q[0].max(q[1]).max(q[2]); p > 23 && p < 242 };
    struct Line { r: usize, y: [f64; 3], dev: f64, side: [[f64; 3]; 2], n: usize, full: bool }
    let mut prof = vec![0f32; y1 - y0];
    let lines: Vec<Line> = prof.par_iter_mut().enumerate().filter_map(|(k, prof)| {
        let (ra, rb) = ((y0 + k) * w + x0, ((y0 + k) as isize + dy) as usize * w + (x0 as isize + dx) as usize);
        let lg = |s: &Shot, k: usize, c: usize| t[s.small.v[k * 3 + c] as usize] as f64;
        let mut own: [Vec<f64>; 3] = Default::default();
        (0..cols).filter(|x| fair(b, rb + x)).for_each(|x| (0..3).for_each(|c| own[c].push(lg(b, rb + x, c))));
        let m = dot3(&row_median(&mut own));
        *prof = if m.is_finite() { m as f32 } else { 0.0 };
        let ok: Vec<usize> = (0..cols).filter(|x| fair(a, ra + x) && fair(b, rb + x)).collect();
        if ok.len() * 4 <= cols { return None }
        let d = |x: usize, c: usize| lg(a, ra + x, c) - lg(b, rb + x, c);
        let part = |on: &[usize]| { let mut v: [Vec<f64>; 3] = std::array::from_fn(|c| on.iter().map(|x| d(*x, c)).collect()); row_median(&mut v) };
        let y = part(&ok);
        let mut off: [Vec<f64>; 3] = std::array::from_fn(|c| ok.iter().map(|x| (d(*x, c) - y[c]).abs()).collect());
        let cut = ok.partition_point(|x| *x < half);
        let (l, r) = ok.split_at(cut);
        Some(Line { r: y0 + k, y, dev: row_median(&mut off).iter().sum::<f64>() / 3.0, side: [part(l), part(r)], n: ok.len(), full: l.len() > 12 && r.len() > 12 })
    }).collect();
    if lines.len() < 24 || median(lines.iter().map(|l| l.dev).collect()) > SPREAD { return None }
    let lines: Vec<Line> = lines.into_iter().filter(|l| l.full).collect();
    if lines.len() < 24 { return None }
    let n = h as f64;
    // máy nhích lên xuống, zoom nhẹ: nền tối dần theo chiều dọc tạo hiệu giống sọc. Phần đó tỉ lệ với độ dốc sáng tối theo hàng, tách riêng ra
    let prof = { let m = prof.len(); let k: Vec<f32> = (-6i32..=6).map(|i| (-(i * i) as f32 / 4.5).exp()).collect(); let s: f32 = k.iter().sum(); (0..m).map(|y| k.iter().enumerate().map(|(i, k)| k * prof[crate::plane::mirror(y as isize + i as isize - 6, m)]).sum::<f32>() / s).collect::<Vec<f32>>() };
    let slope = |k: usize| { let m = prof.len() - 1; (if k == 0 { prof[1] - prof[0] } else if k == m { prof[m] - prof[m - 1] } else { (prof[k + 1] - prof[k - 1]) / 2.0 }).clamp(-0.5, 0.5) as f64 };
    let w: Vec<f64> = lines.iter().map(|l| 1.0 / (l.dev + 0.03) * (l.n as f64 / (0.7 * cols as f64)).min(1.0).sqrt()).collect();
    let mut q: Vec<Vec<f64>> = vec![];
    for tilt in [false, true] {
        let v: Vec<f64> = lines.iter().zip(&w).map(|(l, w)| slope(l.r - y0) * if tilt { l.r as f64 / n - 0.5 } else { 1.0 } * w + 1e-9).collect();
        let v = clear(v, &q);
        let s = sum2(&v, &v).sqrt();
        if s > 1e-3 { q.push(v.into_iter().map(|v| v / s).collect()) }
    }
    let one = clear(w.clone(), &q);
    let s = sum2(&one, &one).sqrt().max(1e-12);
    let mut q1 = q.clone();
    q1.push(one.into_iter().map(|v| v / s).collect());
    let side: [Vec<f64>; 2] = [0, 1].map(|k| lines.iter().map(|l| dot3(&l.side[k])).collect());
    let m = lines.len();
    let cuts = [0, m.div_ceil(3), m.div_ceil(3) + (m + 1) / 3, m];
    let tiles = side.iter().flat_map(|v| (0..3).map(move |k| median(v[cuts[k]..cuts[k + 1]].to_vec()))).collect();
    let mean = w.iter().sum::<f64>() / m as f64;
    Some(Pair { i, j, ua: lines.iter().map(|l| (l.r as f64 + 0.5) / n).collect(), ub: lines.iter().map(|l| (l.r as f64 + dy as f64 + 0.5) / n).collect(), y: lines.iter().map(|l| l.y).collect(), w: w.iter().map(|w| w / mean).collect(), dev: median(lines.iter().map(|l| l.dev).collect()), side, tiles, q, q1 })
}

impl Pair {
    /// Nhân trọng số rồi bỏ thành phần do khung hình xê dịch. all: bỏ cả mức chung.
    fn part(&self, v: impl Iterator<Item = f64>, all: bool) -> Vec<f64> {
        clear(v.zip(&self.w).map(|(v, w)| v * w).collect(), if all { &self.q1 } else { &self.q })
    }
    fn lum(&self) -> Vec<f64> {
        self.part(self.y.iter().map(dot3), true)
    }
    fn waves(&self, f: f64) -> (Vec<f64>, Vec<f64>) {
        (self.part(self.ua.iter().map(|u| (TAU * u * f).cos()), true), self.part(self.ua.iter().map(|u| (TAU * u * f).sin()), true))
    }
}

/// Bình phương tối thiểu y ~ a c + b s. -> (a, b, phần năng lượng giải thích được)
fn fit2(c: &[f64], s: &[f64], y: &[f64]) -> (f64, f64, f64) {
    let (aa, bb, ab, ya, yb) = (sum2(c, c), sum2(s, s), sum2(c, s), sum2(c, y), sum2(s, y));
    let det = (aa * bb - ab * ab).max(1e-4 * aa * bb + 1e-9);
    let (a, b) = ((bb * ya - ab * yb) / det, (aa * yb - ab * ya) / det);
    (a, b, a * ya + b * yb)
}

/// Sóng tìm từ nửa trái khung hình giải thích được bao nhiêu nửa phải và ngược lại (1: khớp hoàn toàn).
fn agree(pairs: &[&Pair], f: f64) -> f64 {
    let (mut e, mut t) = (0.0, 0.0);
    for p in pairs {
        let (c, s) = p.waves(f);
        let [l, r] = [0, 1].map(|k| p.part(p.side[k].iter().copied(), true));
        for (x, y) in [(&l, &r), (&r, &l)] {
            let (a, b, _) = fit2(&c, &s, x);
            e += (0..y.len()).map(|k| (y[k] - c[k] * a - s[k] * b).powi(2)).sum::<f64>();
            t += sum2(y, y);
        }
    }
    1.0 - e / t.max(1e-9)
}

/// Tần số sọc chung của loạt, và độ khớp giữa hai nửa khung.
fn frequency(pairs: &[Pair], n: usize) -> (f64, f64) {
    let mut use_: Vec<&Pair> = pairs.iter().collect();
    use_.sort_by(|a, b| a.dev.total_cmp(&b.dev));
    use_.truncate(10);
    let y: Vec<Vec<f64>> = use_.iter().map(|p| p.lum()).collect();
    let explained = |f: f64| use_.iter().zip(&y).map(|(p, y)| { let (c, s) = p.waves(f); fit2(&c, &s, y).2 }).sum::<f64>();
    let best = |fs: Vec<f64>| fs.into_par_iter().map(|f| (explained(f), f)).max_by(|a, b| a.0.total_cmp(&b.0)).unwrap().1;
    let f = best([range(0.3, 4.0, 0.1), range(4.0, 12.0, 0.2), range(12.0, n as f64 / 6.0, 0.3)].concat());
    let step = if f < 4.0 { 0.1 } else if f < 12.0 { 0.2 } else { 0.3 };
    let lo = (f - step).max(0.25);
    let f = best((0..25).map(|i| lo + (f + step - lo) * i as f64 / 24.0).collect());
    (f, agree(&use_, f))
}

fn wave(z: &Wave, f: f64, u: f64) -> [f64; 3] {
    std::array::from_fn(|c| (0..HARM).map(|h| { let (sin, cos) = (TAU * u * f * (h + 1) as f64).sin_cos(); z[h][c].0 * cos + z[h][c].1 * sin }).sum())
}

fn wave_mean(z: &Wave, f: f64) -> [f64; 3] {
    let v: Vec<[f64; 3]> = (0..64).map(|i| wave(z, f, (i as f64 + 0.5) / 64.0)).collect();
    std::array::from_fn(|c| v.iter().map(|v| v[c]).sum::<f64>() / 64.0)
}

/// Mức chung và sọc của mọi ảnh trong loạt, bình phương tối thiểu. at: ảnh của cặp -> chỗ trong loạt.
fn levels(pairs: &[Pair], at: &HashMap<usize, usize>, f: f64, harm: usize) -> (Vec<[f64; 3]>, Vec<Wave>) {
    let (k, p) = (at.len(), 1 + 2 * harm);
    let n = k * p;
    let (mut a, mut b) = (vec![0.0; n * n], vec![[0.0; 3]; n]);
    for q in pairs {
        let col = |u: &[f64], c: usize, sign: f64| q.part(u.iter().map(|u| sign * if c == 0 { 1.0 } else if c <= harm { (TAU * u * f * c as f64).cos() } else { (TAU * u * f * (c - harm) as f64).sin() }), false);
        let x: Vec<Vec<f64>> = (0..p).map(|c| col(&q.ua, c, 1.0)).chain((0..p).map(|c| col(&q.ub, c, -1.0))).collect();
        let y: [Vec<f64>; 3] = std::array::from_fn(|c| q.part(q.y.iter().map(|y| y[c]), false));
        let id = |c: usize| if c < p { at[&q.i] * p + c } else { at[&q.j] * p + c - p };
        for r in 0..2 * p {
            for c in 0..2 * p { a[id(r) * n + id(c)] += sum2(&x[r], &x[c]) }
            (0..3).for_each(|c| b[id(r)][c] += sum2(&x[r], &y[c]));
        }
    }
    let ridge = 1e-3 * ((0..n).map(|i| a[i * n + i]).sum::<f64>() / n as f64).max(1e-6);
    (0..n).for_each(|i| a[i * n + i] += ridge);
    let q = solve(a, n, b);
    let z = (0..k).map(|i| std::array::from_fn(|h| std::array::from_fn(|c| if h < harm { (q[i * p + 1 + h][c], q[i * p + 1 + harm + h][c]) } else { (0.0, 0.0) }))).collect();
    ((0..k).map(|i| q[i * p]).collect(), z)
}

/// Hiệu giữa các ảnh không cho biết phần sọc chung của cả loạt. Đèn sáng tối cùng biên độ ở mọi ảnh, chỉ khác pha, nên các điểm z nằm trên một
/// đường tròn quanh gốc: tìm tâm. prior: sọc đo riêng từng ảnh.
fn centre(z: &[C], prior: &[Option<C>]) -> C {
    let got: Vec<C> = z.iter().zip(prior).filter_map(|(z, p)| p.map(|p| less(*z, p))).collect();
    if got.len() >= (z.len() / 3).max(1) { return middle(&got) }
    if z.len() < 3 { return (0.0, 0.0) }
    let (n, lam) = (z.len() as f64, 0.015 * z.len() as f64);
    let scale = z.iter().map(|z| size(*z)).sum::<f64>() / n + 1e-9;
    let mut c = (0.0, 0.0);
    for _ in 0..40 {
        let d: Vec<(C, f64)> = z.iter().map(|z| { let d = less((z.0 / scale, z.1 / scale), c); (d, size(d) + 1e-9) }).collect();
        let mean = |f: &dyn Fn(&(C, f64)) -> f64| d.iter().map(f).sum::<f64>() / n;
        let (mx, my, mr) = (mean(&|d| d.0 .0 / d.1), mean(&|d| d.0 .1 / d.1), mean(&|d| d.1));
        let (mut g, mut h) = ([lam * c.0, lam * c.1], [lam, 0.0, lam]);
        for (d, r) in &d {
            let (x, y) = (mx - d.0 / r, my - d.1 / r);
            (g[0], g[1]) = (g[0] + x * (r - mr), g[1] + y * (r - mr));
            (h[0], h[1], h[2]) = (h[0] + x * x, h[1] + x * y, h[2] + y * y);
        }
        let det = h[0] * h[2] - h[1] * h[1];
        c.0 -= ((h[2] * g[0] - h[1] * g[1]) / det).clamp(-0.3, 0.3);
        c.1 -= ((h[0] * g[1] - h[1] * g[0]) / det).clamp(-0.3, 0.3);
    }
    if size(c) < 1.5 { (c.0 * scale, c.1 * scale) } else { (0.0, 0.0) }
}

/// Một ảnh so với loạt của nó.
#[derive(Clone)]
struct Rel {
    dc: [f64; 3],
    mean: [f64; 3],
    f: f64,
    z: Wave,
    n: usize,
    noise: f64,
}

/// Các nhóm ảnh nối được với nhau.
fn joined(k: usize, pairs: &[Pair]) -> Vec<Vec<usize>> {
    let mut home: Vec<usize> = (0..k).collect();
    for p in pairs { let (a, b) = (home[p.i], home[p.j]); home.iter_mut().filter(|h| **h == a).for_each(|h| *h = b) }
    let mut out: Vec<Vec<usize>> = vec![];
    for i in 0..k { match out.iter_mut().find(|g| home[g[0]] == home[i]) { Some(g) => g.push(i), None => out.push(vec![i]) } }
    out
}

fn burst(ms: &[Shot], edge: &[Plane], sens: Sense) -> Vec<Option<Rel>> {
    let k = ms.len();
    let mut out: Vec<Option<Rel>> = vec![None; k];
    if k < 2 { return out }
    let mut pairs: Vec<Pair> = [1, 2].into_iter().flat_map(|d| (0..k.saturating_sub(d)).map(move |i| (i, i + d))).filter_map(|(i, j)| pair(&ms[i], &ms[j], &edge[i], &edge[j], i, j)).collect();
    let n = ms[0].small.h;
    for g in joined(k, &pairs) {
        if g.len() < 2 { continue }
        let (sub, rest): (Vec<Pair>, Vec<Pair>) = pairs.into_iter().partition(|p| g.contains(&p.i));
        pairs = rest;
        let (mut f, mut ratio) = frequency(&sub, n);
        let own: Vec<f64> = g.iter().filter_map(|i| single(&ms[*i], sens, None)).map(|s| s.f).collect();
        if own.len() as f64 >= (g.len() as f64 / 2.0).max(2.0) {
            // đa số ảnh tự thấy sọc cùng tần số: tin tần số đó
            let f1 = median(own.clone());
            let r1 = agree(&sub.iter().collect::<Vec<_>>(), f1);
            if own.iter().filter(|f| (*f - f1).abs() < 0.4).count() as f64 > 0.6 * own.len() as f64 && r1 > 0.3 { (f, ratio) = (f1, r1.max(0.5)) }
        }
        let band = ratio > 0.42;
        let harm = if band { (if f > 1.0 { HARM } else { 1 }).min(((n as f64 / 5.0 / f) as usize).max(1)) } else { 0 };
        let at: HashMap<usize, usize> = g.iter().enumerate().map(|(k, i)| (*i, k)).collect();
        let (mut dc, mut z) = levels(&sub, &at, f, harm);
        if band {
            let prior: Vec<Option<Band>> = g.iter().map(|i| if f >= 3.0 { single(&ms[*i], sens, Some(f)).filter(|p| p.coh > 0.6) } else { None }).collect();
            for h in 0..harm {
                for c in 0..3 {
                    let m = centre(&z.iter().map(|z| z[h][c]).collect::<Vec<_>>(), &prior.iter().map(|p| p.as_ref().map(|p| p.z[h][c])).collect::<Vec<_>>());
                    z.iter_mut().for_each(|z| z[h][c] = less(z[h][c], m));
                }
            }
            // sóng tìm được phải làm hiệu giữa các ảnh nhỏ đi rõ rệt
            for k in 0..g.len() {
                let (mut a, mut b) = (0.0, 0.0);
                for p in sub.iter().filter(|p| at[&p.i] == k || at[&p.j] == k) {
                    let (i, j) = (at[&p.i], at[&p.j]);
                    let e = p.part((0..p.y.len()).map(|r| { let (x, y) = (wave(&z[i], f, p.ua[r]), wave(&z[j], f, p.ub[r])); (0..3).map(|c| LUM[c] * (p.y[r][c] - dc[i][c] - x[c] + dc[j][c] + y[c])).sum() }), true);
                    let l = p.lum();
                    (a, b) = (a + sum2(&l, &l), b + sum2(&e, &e));
                }
                if b >= 0.6 * a {
                    let m = wave_mean(&z[k], f);
                    (0..3).for_each(|c| dc[k][c] += m[c]);
                    z[k] = [[(0.0, 0.0); 3]; HARM];
                }
            }
        }
        let mean: Vec<[f64; 3]> = (0..g.len()).map(|k| { let m = wave_mean(&z[k], f); std::array::from_fn(|c| dc[k][c] + m[c]) }).collect();
        // nhiều hơn hai ảnh: canh theo ảnh giữa của loạt; chỉ có hai ảnh: canh theo tấm sáng hơn
        let ref_: [f64; 3] = if g.len() > 2 { std::array::from_fn(|c| median(mean.iter().map(|m| m[c]).collect())) } else { *mean.iter().max_by(|a, b| dot3(a).total_cmp(&dot3(b))).unwrap() };
        for (k, i) in g.iter().enumerate() {
            // độ lệch sáng phải đều khắp khung: độ tản giữa sáu ô của các cặp có ảnh này
            let noise = median(sub.iter().filter(|p| p.i == *i || p.j == *i).map(|p| { let m = median(p.tiles.clone()); median(p.tiles.iter().map(|t| (t - m).abs()).collect()) }).collect());
            out[*i] = Some(Rel { dc: std::array::from_fn(|c| dc[k][c] - ref_[c]), mean: std::array::from_fn(|c| mean[k][c] - ref_[c]), f: if band { f } else { 0.0 }, z: z[k], n: g.len(), noise });
        }
    }
    out
}

// ------------------------------------------------------------ kết quả
/// Phần phải bớt khỏi một ảnh. map: bản đồ EV theo vùng (rộng, cao, ba kênh, 0..255 là -2,5..2,5 EV), theo hướng đọc cảm biến.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Fix {
    pub ax: bool,
    pub dc: [f32; 3],
    pub f: f32,
    pub z: Vec<[[f32; 2]; 3]>,
    pub map: Option<(usize, usize, Vec<u8>)>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Kind { #[default] None, Frame, Band, Both, Area }
const KINDS: [Kind; 5] = [Kind::None, Kind::Frame, Kind::Band, Kind::Both, Kind::Area];

/// Kết quả dò một ảnh. n: số ảnh đã so.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Found {
    pub kind: Kind,
    pub ev: f32,
    pub band: f32,
    pub tint: f32,
    pub n: usize,
    pub deep: bool, // đã dò kỹ
    pub fix: Option<Fix>,
}

impl Found {
    /// Một dòng cho người dùng.
    pub fn say(&self) -> String {
        let mut t = vec![];
        match self.kind {
            Kind::None => return format!("Không thấy nháy đèn{}", if self.n > 1 { "" } else { " (ảnh lẻ: chỉ dò được sọc)" }),
            Kind::Area => return format!("Nháy đèn: từng vùng sáng tối, ngả màu khác nhau, lệch tới {:.1} EV", self.ev),
            _ => {}
        }
        if matches!(self.kind, Kind::Frame | Kind::Both) {
            t.push(if self.ev.abs() >= 0.05 { format!("{} hơn loạt {:.1} EV", if self.ev > 0.0 { "sáng" } else { "tối" }, self.ev.abs()) } else { "lệch màu so với loạt".into() });
        }
        if matches!(self.kind, Kind::Band | Kind::Both) { t.push(format!("có sọc, chênh {:.1} EV", self.band)) }
        format!("Nháy đèn: {}", t.join(", "))
    }

    pub fn bytes(&self) -> Vec<u8> {
        let mut v = vec![self.kind as u8 as f32, self.ev, self.band, self.tint, self.n as f32, self.deep as u8 as f32, self.fix.is_some() as u8 as f32];
        let mut map = &[][..];
        if let Some(f) = &self.fix {
            v.extend([f.ax as u8 as f32, f.dc[0], f.dc[1], f.dc[2], f.f, f.z.len() as f32]);
            v.extend(f.z.iter().flatten().flatten());
            v.extend(f.map.as_ref().map_or([0.0; 2], |m| [m.0 as f32, m.1 as f32]));
            if let Some(m) = &f.map { map = &m.2 }
        }
        (v.len() as u32).to_le_bytes().into_iter().chain(v.iter().flat_map(|v| v.to_le_bytes())).chain(map.iter().copied()).collect()
    }

    pub fn read(d: &[u8]) -> Option<Found> {
        let n = u32::from_le_bytes(d.get(..4)?.try_into().ok()?) as usize;
        let v: Vec<f32> = d.get(4..4 + n.checked_mul(4)?)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let map = &d[4 + n * 4..];
        let &[kind, ev, band, tint, n, deep, has] = v.get(..7)? else { return None };
        let fix = if has > 0.0 {
            let &[ax, r, g, b, f, m] = v.get(7..13)? else { return None };
            let z = v.get(13..13 + m as usize * 6)?.chunks_exact(6).map(|q| [[q[0], q[1]], [q[2], q[3]], [q[4], q[5]]]).collect();
            let &[w, h] = v.get(13 + m as usize * 6..15 + m as usize * 6)? else { return None };
            let (w, h) = (w as usize, h as usize);
            if map.len() != w * h * 3 { return None }
            Some(Fix { ax: ax > 0.0, dc: [r, g, b], f, z, map: (w > 0).then(|| (w, h, map.to_vec())) })
        } else { None };
        Some(Found { kind: *KINDS.get(kind as usize)?, ev, band, tint, n: n as usize, deep: deep > 0.0, fix })
    }
}

fn verdict(m: &Shot, r: &Option<Rel>, sens: Sense, s: Option<Band>) -> Found {
    let deep = sens == Sense::High;
    let mut r = r.clone();
    if r.as_ref().is_none_or(|r| r.f == 0.0) {
        if let Some(s) = s.or_else(|| single(m, sens, None)) {
            let old = r.take();
            r = Some(Rel { f: s.f, z: s.z, dc: old.as_ref().map_or([0.0; 3], |r| r.dc), mean: old.as_ref().map_or([0.0; 3], |r| r.mean), n: old.as_ref().map_or(1, |r| r.n), noise: old.map_or(0.0, |r| r.noise) });
        }
    }
    let Some(r) = r else { return Found { n: 1, deep, ..Default::default() } };
    let mut lum: Vec<f32> = if r.f > 0.0 { (0..256).map(|i| dot3(&wave(&r.z, r.f, (i as f64 + 0.5) / 256.0)) as f32).collect() } else { vec![0.0] };
    let ptp = (percentile(&mut lum, 98.0) - percentile(&mut lum, 2.0)) as f64;
    let (ev, tint) = (dot3(&r.mean), r.mean[0] - r.mean[2]);
    let band = ptp >= sens.band();
    let frame = (ev.abs() >= sens.dc() || tint.abs() >= sens.tint()) && (band || ev.abs().max(tint.abs()) > 1.5 * r.noise);
    let kind = match (frame, band) { (true, true) => Kind::Both, (false, true) => Kind::Band, (true, false) => Kind::Frame, _ => Kind::None };
    let fix = (kind != Kind::None).then(|| {
        let mut dc: [f64; 3] = if frame { r.dc } else { std::array::from_fn(|c| r.dc[c] - r.mean[c]) };
        if band && !frame { dc = wave_mean(&r.z, r.f).map(|v| -v) } // chỉ khử sọc: giữ nguyên độ sáng chung của ảnh
        let z = if band { r.z.iter().filter(|z| z.iter().any(|c| size(*c) > 0.004)).map(|z| z.map(|c| [c.0 as f32, c.1 as f32])).collect() } else { vec![] };
        Fix { ax: m.ax, dc: dc.map(|v| v.clamp(-2.0, 2.0) as f32), f: if band { r.f as f32 } else { 0.0 }, z, map: None }
    });
    Found { kind, ev: ev as f32, band: if band { ptp as f32 } else { 0.0 }, tint: tint as f32, n: r.n, deep, fix }
}

/// Dò một loạt chụp, theo thứ tự chụp, tối đa MOST ảnh.
pub fn analyse(ms: &[Shot], sens: Sense) -> Vec<Found> {
    let edge: Vec<Plane> = if ms.len() > 1 { ms.par_iter().map(|m| edges(&m.small)).collect() } else { vec![] };
    let rel = burst(ms, &edge, sens);
    let mut out: Vec<Found> = ms.iter().zip(&rel).map(|(m, r)| verdict(m, r, sens, None)).collect();
    // cả loạt cùng tốc màn trập nên cùng tần số sọc: ảnh chưa thấy sọc thì dò lại đúng tần số của ảnh khác trong loạt
    let known: Vec<f64> = out.iter().filter(|r| r.band > 0.0).filter_map(|r| r.fix.as_ref().map(|f| f.f as f64)).collect();
    if !known.is_empty() && known.len() < ms.len() {
        let f = median(known);
        for i in (0..ms.len()).filter(|_| f >= 3.0) {
            if out[i].band > 0.0 { continue }
            if let Some(s) = single(&ms[i], sens, Some(f)).filter(|s| s.coh > 0.62) { out[i] = verdict(&ms[i], &rel[i], sens, Some(s)) }
        }
    }
    if ms.len() > 1 { by_area(ms, &edge, out, sens) } else { out }
}

fn curve(f: &Fix, u: f64) -> [f64; 3] {
    std::array::from_fn(|c| f.dc[c] as f64 + f.z.iter().enumerate().map(|(h, z)| { let (sin, cos) = (TAU * (h + 1) as f64 * f.f as f64 * u).sin_cos(); z[c][0] as f64 * cos + z[c][1] as f64 * sin }).sum::<f64>())
}

/// Loạt chụp dưới nhiều đèn lệch pha: thay hay bổ sung kết quả theo hàng bằng bản đồ theo vùng.
fn by_area(ms: &[Shot], edge: &[Plane], mut out: Vec<Found>, sens: Sense) -> Vec<Found> {
    let b = Aligned::new(ms, edge);
    let left = |maps: &[Area]| -> (f64, f64) {
        let v: Vec<(f64, f64)> = maps.iter().flatten().map(|m| strength(&m.0, &m.1)).filter(|v| v.1 > 0.0).collect();
        (median(v.iter().map(|v| v.0).collect()), median(v.iter().map(|v| v.1).collect()))
    };
    let (ev, part) = left(&b.solve(None, 1));
    if part < sens.area() || ev < sens.area_ev() { return out }
    let mut maps = None;
    let mut dense = false;
    if out.iter().any(|r| r.fix.is_some()) {
        let rows: Vec<Option<Vec<[f64; 3]>>> = ms.iter().zip(&out).map(|(m, r)| r.fix.as_ref().map(|f| (0..m.small.h).map(|y| curve(f, (y as f64 + 0.5) / m.small.h as f64)).collect())).collect();
        if left(&b.solve(Some(&rows), 1)).0 < 0.2 * ev { return out } // khử theo hàng là đủ
        dense = out.iter().filter_map(|r| r.fix.as_ref()).any(|f| f.f >= 8.0); // sọc dày: bản đồ quá thô, giữ phần theo hàng
        if dense { maps = Some(b.solve(Some(&rows), 3)) }
    }
    for (i, got) in maps.unwrap_or_else(|| b.solve(None, 3)).into_iter().enumerate() {
        let Some((m, conf)) = got else { continue };
        let amount = strength(&m, &conf).0;
        if amount < 0.1 { continue }
        let old = out[i].fix.take().filter(|_| dense).unwrap_or(Fix { ax: ms[i].ax, ..Default::default() });
        let s = m.area(m.w.div_ceil(2), m.h.div_ceil(2));
        let map = (s.w, s.h, s.v.iter().map(|v| ((v / 5.0 + 0.5).clamp(0.0, 1.0) * 255.0 + 0.5) as u8).collect());
        out[i] = Found { kind: Kind::Area, ev: amount as f32, band: if dense { out[i].band } else { 0.0 }, n: ms.len(), fix: Some(Fix { map: Some(map), ..old }), ..out[i].clone() };
    }
    out
}

// ------------------------------------------------------------ bản đồ theo vùng
const LIMIT: f32 = 2.2; // chênh quá mức này là vật khác, không phải nháy đèn
const BINS: usize = 9;
type Area = Option<(Plane, Vec<f32>)>; // bản đồ EV, độ tin của từng điểm

struct Look {
    lg: Plane,
    lum: Plane,
    n: Plane, // nét đã chuẩn hoá tương phản: đổi sáng thì không đổi
    s: Plane,
    ok: Vec<f32>,
}

struct Aligned {
    p: Vec<Look>,
    link: HashMap<(usize, usize), (Vec<[f32; 2]>, Vec<f32>)>,
}

fn zip(a: &Plane, b: &Plane, f: impl Fn(f32, f32) -> f32) -> Plane {
    Plane { v: a.v.iter().zip(&b.v).map(|(a, b)| f(*a, *b)).collect(), ..*a }
}

fn look(m: &Shot) -> Look {
    let (b, t) = (&m.small, logs());
    let lg = Plane::new(b.w, b.h, 3, b.v.iter().map(|v| t[*v as usize]).collect());
    let lum = Plane::new(b.w, b.h, 1, lg.v.chunks_exact(3).map(|q| (0..3).map(|c| q[c] * LUM[c] as f32).sum()).collect());
    let d = zip(&lum, &lum.blur(5.0), |a, b| a - b);
    let s = Plane { v: zip(&d, &d, |a, b| a * b).blur(7.0).v.iter().map(|v| v.max(0.0).sqrt()).collect(), ..lum };
    let ok = b.v.chunks_exact(3).map(|q| { let p = q[0].max(q[1]).max(q[2]); (p > 16 && p < 247) as u8 as f32 }).collect();
    Look { n: zip(&d, &s, |d, s| d / (s + 0.12)), lg, lum, s, ok }
}

/// Lấy điểm (x, y), nội suy hai chiều; ngoài ảnh: mép (edge) hay giá trị out.
fn sample(v: &[f32], w: usize, h: usize, n: usize, c: usize, x: f32, y: f32, out: Option<f32>) -> f32 {
    let (ix, iy) = (x.floor(), y.floor());
    let (fx, fy, ix, iy) = (x - ix, y - iy, ix as isize, iy as isize);
    let at = |x: isize, y: isize| match out {
        Some(o) if x < 0 || y < 0 || x >= w as isize || y >= h as isize => o,
        _ => v[(y.clamp(0, h as isize - 1) as usize * w + x.clamp(0, w as isize - 1) as usize) * n + c],
    };
    let (a, b) = (at(ix, iy) + (at(ix + 1, iy) - at(ix, iy)) * fx, at(ix, iy + 1) + (at(ix + 1, iy + 1) - at(ix, iy + 1)) * fx);
    a + (b - a) * fy
}

/// Chuyển động từ a sang b: từng mảnh 8 x 8 tìm chỗ khớp nhất bằng cách đi theo độ dốc, từ bản nhỏ lên bản to. -> chỗ của từng điểm trên b
fn flow(a: &Plane, b: &Plane, start: (isize, isize)) -> Vec<[f32; 2]> {
    const P: usize = 8;
    const S: usize = 4;
    let mut f: Option<(usize, usize, Vec<[f32; 2]>)> = None;
    for k in [4usize, 2, 1] {
        let (a, b) = if k > 1 { (a.area(a.w / k, a.h / k), b.area(b.w / k, b.h / k)) } else { (a.clone(), b.clone()) };
        let (w, h) = (a.w, a.h);
        let was = |x: usize, y: usize| match &f {
            Some((fw, fh, v)) => v[(y * fh / h).min(fh - 1) * fw + (x * fw / w).min(fw - 1)].map(|v| v * 2.0),
            None => [start.0 as f32 / k as f32, start.1 as f32 / k as f32],
        };
        let spots: Vec<(usize, usize)> = (0..=(h - P) / S).flat_map(|j| (0..=(w - P) / S).map(move |i| (i * S, j * S))).collect();
        let at = |p: &Plane, x: usize, y: usize| p.v[y * w + x];
        let moves: Vec<([f32; 2], f32)> = spots.par_iter().map(|&(x0, y0)| {
            let first = was(x0 + P / 2, y0 + P / 2);
            let (mut gx, mut gy, mut t, mut m) = ([0f32; P * P], [0f32; P * P], [0f32; P * P], 0f32);
            for i in 0..P * P {
                let (x, y) = (x0 + i % P, y0 + i / P);
                gx[i] = (at(&a, (x + 1).min(w - 1), y) - at(&a, x.saturating_sub(1), y)) / 2.0;
                gy[i] = (at(&a, x, (y + 1).min(h - 1)) - at(&a, x, y.saturating_sub(1))) / 2.0;
                t[i] = at(&a, x, y);
                m += t[i] / (P * P) as f32;
            }
            let (xx, xy, yy) = (0..P * P).fold((1e-3f32, 0f32, 1e-3f32), |s, i| (s.0 + gx[i] * gx[i], s.1 + gx[i] * gy[i], s.2 + gy[i] * gy[i]));
            let det = xx * yy - xy * xy;
            let cost = |u: [f32; 2], e: &mut [f32; P * P]| -> f32 {
                let mut n = 0.0;
                for (i, e) in e.iter_mut().enumerate() { *e = sample(&b.v, w, h, 1, 0, (x0 + i % P) as f32 + u[0], (y0 + i / P) as f32 + u[1], None); n += *e / (P * P) as f32 }
                e.iter_mut().zip(&t).for_each(|(e, t)| *e = (*e - n) - (t - m));
                e.iter().map(|e| e * e).sum()
            };
            let mut e = [0f32; P * P];
            let (mut u, mut best) = (first, cost(first, &mut e));
            for _ in 0..10 {
                let (bx, by) = (0..P * P).fold((0f32, 0f32), |s, i| (s.0 + gx[i] * e[i], s.1 + gy[i] * e[i]));
                let new = [u[0] - (yy * bx - xy * by) / det, u[1] - (xx * by - xy * bx) / det];
                if (new[0] - first[0]).hypot(new[1] - first[1]) > P as f32 { break }
                let mut e2 = [0f32; P * P];
                let c = cost(new, &mut e2);
                if c >= best { break }
                (u, best, e) = (new, c, e2);
            }
            (u, best / (P * P) as f32)
        }).collect();
        // mỗi điểm: trung bình các mảnh phủ lên nó, mảnh nào khớp hơn thì nặng hơn
        let (mut sum, mut n) = (vec![[0f32; 2]; w * h], vec![0f32; w * h]);
        for (&(x0, y0), (u, c)) in spots.iter().zip(&moves) {
            let k = 1.0 / (c + 0.02);
            for y in y0..y0 + P { for x in x0..x0 + P { let i = y * w + x; sum[i] = [sum[i][0] + u[0] * k, sum[i][1] + u[1] * k]; n[i] += k } }
        }
        f = Some((w, h, (0..w * h).map(|i| if n[i] > 0.0 { sum[i].map(|v| v / n[i]) } else { was(i % w, i / w) }).collect()));
    }
    let (w, _, v) = f.unwrap();
    v.into_iter().enumerate().map(|(i, u)| [(i % w) as f32 + u[0], (i / w) as f32 + u[1]]).collect()
}

/// Chỗ của từng điểm của a trên b, và độ tin 0..1.
fn matched(a: &Look, b: &Look, start: (isize, isize)) -> (Vec<[f32; 2]>, Vec<f32>) {
    let (w, h) = (a.n.w, a.n.h);
    let f = flow(&a.n, &b.n, start);
    let at = |v: &[f32], out: f32| Plane::new(w, h, 1, f.par_iter().map(|p| sample(v, w, h, 1, 0, p[0], p[1], Some(out))).collect());
    let (nb, sb, okb) = (at(&b.n.v, 0.0), at(&b.s.v, 9.0), at(&b.ok, 0.0));
    let (ab, aa, bb) = (zip(&a.n, &nb, |a, b| a * b).blur(4.0), zip(&a.n, &a.n, |a, b| a * b).blur(4.0), zip(&nb, &nb, |a, b| a * b).blur(4.0));
    let c = (0..w * h).map(|i| {
        let ncc = ab.v[i] / (aa.v[i] * bb.v[i] + 1e-3).max(1e-9).sqrt();
        let flat = (1.5 - a.s.v[i].max(sb.v[i]) / 0.12).clamp(0.0, 1.0) * 0.35; // tường trơn: không có nét để khớp, vẫn dùng được
        ((ncc - 0.35) / 0.4).clamp(0.0, 1.0).max(flat) * a.ok[i] * (okb.v[i] > 0.99) as u8 as f32
    }).collect();
    (f, c)
}

fn blur4(p: &Plane, x: f64, y: f64) -> Plane {
    let c: Vec<Plane> = (0..p.n).into_par_iter().map(|c| Plane::new(p.w, p.h, 1, p.v.iter().skip(c).step_by(p.n).copied().collect()).blur2(x, y)).collect();
    Plane { v: (0..p.w * p.h).flat_map(|i| c.iter().map(move |c| c.v[i])).collect(), ..*p }
}

/// Trung bình có trọng số, giữ biên theo độ sáng (lưới song phương, tính ở cỡ 1/4); chỗ thiếu số đo lấy theo các điểm cùng hàng.
fn smooth(d: &Plane, c: &[f32], lum: &Plane) -> Plane {
    let (w, h) = (d.w, d.h);
    let (sw, sh) = ((w / 4).max(8), (h / 4).max(8));
    let t: Vec<f32> = lum.v.iter().map(|v| (v.clamp(-9.0, 0.0) + 9.0) / 9.0 * (BINS - 1) as f32).collect();
    let dc = |k: &(dyn Fn(usize) -> f32 + Sync)| Plane::new(w, h, 4, (0..w * h).flat_map(|i| { let q = c[i] * k(i); [d.v[i * 3] * q, d.v[i * 3 + 1] * q, d.v[i * 3 + 2] * q, q] }).collect());
    let mut acc = blur4(&dc(&|_| 1.0).area(sw, sh), 10.0, 3.5).linear(w, h);
    acc.v.iter_mut().for_each(|v| *v *= 0.06);
    let parts: Vec<Plane> = (0..BINS).into_par_iter().map(|k| blur4(&dc(&|i| (1.0 - (t[i] - k as f32).abs() / 1.6).max(0.0)).area(sw, sh), 1.75, 1.75).linear(w, h)).collect();
    for (k, p) in parts.iter().enumerate() {
        acc.v.chunks_exact_mut(4).zip(p.v.chunks_exact(4)).zip(&t).for_each(|((o, p), t)| { let q = (1.0 - (t - k as f32).abs()).max(0.0); if q > 0.0 { (0..4).for_each(|c| o[c] += q * p[c]) } });
    }
    Plane::new(w, h, 3, acc.v.chunks_exact(4).flat_map(|q| [0, 1, 2].map(|c| q[c] / (q[3] + 1e-4))).collect())
}

impl Aligned {
    fn new(ms: &[Shot], edge: &[Plane]) -> Aligned {
        let p: Vec<Look> = ms.par_iter().map(look).collect();
        let mut link = HashMap::new();
        for i in 0..ms.len() {
            for j in i + 1..ms.len().min(i + 4) {
                if (ms[i].small.w, ms[i].small.h, ms[i].ax) != (ms[j].small.w, ms[j].small.h, ms[j].ax) { continue }
                let (dx, dy, c) = shift(&edge[i], &edge[j]);
                if c > 0.2 {
                    link.insert((i, j), matched(&p[i], &p[j], (dx, dy)));
                    link.insert((j, i), matched(&p[j], &p[i], (-dx, -dy)));
                }
            }
        }
        Aligned { p, link }
    }

    /// base: phần đã khử trước, theo hàng. Mỗi ảnh chỉ so với vài ảnh gần nó: lặp để cả loạt về chung một mức.
    fn solve(&self, base: Option<&[Option<Vec<[f64; 3]>>]>, rounds: usize) -> Vec<Area> {
        let mut cur: Vec<Plane> = self.p.iter().enumerate().map(|(i, p)| {
            let rows = base.and_then(|b| b[i].as_ref());
            Plane { v: p.lg.v.iter().enumerate().map(|(k, v)| (v - rows.map_or(0.0, |r| r[k / 3 / p.lg.w][k % 3] as f32)).exp2()).collect(), ..p.lg }
        }).collect();
        let mut out: Vec<Area> = (0..self.p.len()).map(|_| None).collect();
        for _ in 0..rounds {
            let step: Vec<Area> = (0..self.p.len()).map(|i| self.against(i, &cur)).collect();
            for (i, s) in step.into_iter().enumerate() {
                let Some((d, conf)) = s else { continue };
                cur[i].v.iter_mut().zip(&d.v).for_each(|(v, d)| *v *= (-d).exp2());
                out[i] = Some((match &out[i] { Some(o) => zip(&d, &o.0, |a, b| a + b), None => d }, conf));
            }
        }
        out
    }

    /// Ảnh i lệch bao nhiêu EV so với trung bình của nó và các ảnh gần.
    fn against(&self, i: usize, cur: &[Plane]) -> Area {
        let (a, me) = (&self.p[i], &cur[i]);
        let near: Vec<usize> = (0..self.p.len()).filter(|j| self.link.contains_key(&(i, *j))).collect();
        if near.is_empty() { return None }
        let (w, h, top) = (me.w, me.h, LIMIT.exp2());
        let got: Vec<([f32; 3], f32)> = (0..w * h).into_par_iter().map(|k| {
            let m = &me.v[k * 3..][..3];
            let (mut sum, mut conf): ([f32; 3], f32) = (std::array::from_fn(|c| m[c] * a.ok[k]), 0.0);
            for j in &near {
                let (f, c) = &self.link[&(i, *j)];
                if c[k] == 0.0 { continue }
                let v: [f32; 3] = std::array::from_fn(|c| sample(&cur[*j].v, w, h, 3, c, f[k][0], f[k][1], None));
                if (0..3).all(|c| v[c] < m[c] * top && m[c] < v[c] * top) { (0..3).for_each(|q| sum[q] += v[q] * c[k]); conf += c[k] }
            }
            let n = conf + a.ok[k] + 1e-6;
            let conf = (conf / near.len().min(3) as f32).min(1.0);
            (std::array::from_fn(|c| if conf > 0.0 { (m[c] / (sum[c] / n + 1e-6) + 1e-6).log2().clamp(-LIMIT, LIMIT) } else { 0.0 }), conf)
        }).collect();
        let (d, conf): (Vec<[f32; 3]>, Vec<f32>) = got.into_iter().unzip();
        Some((smooth(&Plane::new(w, h, 3, d.into_iter().flatten().collect()), &conf, &a.lum), conf))
    }
}

/// (mức lệch EV, phần vùng so được bị lệch rõ). Nháy đèn làm lệch cả mảng lớn, người và vật di chuyển chỉ làm lệch vài mẩu nhỏ.
fn strength(m: &Plane, conf: &[f32]) -> (f64, f64) {
    let ok: Vec<bool> = conf.iter().map(|c| *c > 0.5).collect();
    let n = ok.iter().filter(|v| **v).count();
    if n * 10 < ok.len() { return (0.0, 0.0) }
    let v: Vec<f32> = m.v.chunks_exact(3).map(|q| (0..3).map(|c| q[c] * LUM[c] as f32).sum()).collect();
    let on = |f: &dyn Fn(usize) -> f32| Plane::new(m.w, m.h, 1, (0..ok.len()).map(|i| if ok[i] { f(i) } else { 0.0 }).collect()).haze(25.0);
    let (a, b) = (on(&|i| v[i]), on(&|_| 1.0));
    let mut wide: Vec<f32> = (0..ok.len()).filter(|i| ok[*i]).map(|i| (a.v[i] / (b.v[i] + 1e-3)).abs()).collect();
    (percentile(&mut wide, 85.0) as f64, (0..ok.len()).filter(|i| ok[*i] && v[*i].abs() > 0.2).count() as f64 / n as f64)
}

// ------------------------------------------------------------ cân sáng đều
const W: usize = 72; // lưới ô để so
const H: usize = 48;
const NX: usize = 14; // số nút của mặt ánh sáng
const NY: usize = 10;
/// Các kiểu cặp ô: (độ lệch vị trí, chênh sáng còn coi là do đèn, chênh màu còn coi là cùng chất liệu, trọng số)
const PAIRS: [(&[(isize, isize)], f64, f64, f64); 3] = [
    (&[(3, 0), (0, 3), (5, 5), (5, -5)], 0.25, 0.15, 1.0),
    (&[(10, 0), (18, 0), (28, 0), (40, 0), (54, 0), (20, 4), (20, -4), (36, 5), (36, -5)], 0.7, 0.25, 0.7),
    (&[(0, 8), (0, 14)], 0.4, 0.2, 0.5),
];

/// Bốn nút quanh một ô và phần của từng nút.
fn nodes(x: usize, y: usize) -> [(usize, f64); 4] {
    let at = |i: usize, n: usize, k: usize| { let v = (i as f64 + 0.5) / n as f64 * (k - 1) as f64; let f = (v as usize).min(k - 2); (f, v - f as f64) };
    let ((ix, fx), (iy, fy)) = (at(x, W, NX), at(y, H, NY));
    let k = iy * NX + ix;
    [(k, (1.0 - fx) * (1.0 - fy)), (k + 1, fx * (1.0 - fy)), (k + NX, (1.0 - fx) * fy), (k + NX + 1, fx * fy)]
}

/// Bản đồ EV W x H của ánh sáng không đều trong một ảnh ngang, trung bình 0.
fn uneven(rgb: &Plane) -> Plane {
    let (small, t) = (bytes(&rgb.stretch(W * 4, H * 4)), logs());
    let ok: Vec<f32> = small.v.chunks_exact(3).map(|q| { let p = q[0].max(q[1]).max(q[2]); (p > 12 && p < 248) as u8 as f32 }).collect();
    let n = Plane::new(W * 4, H * 4, 1, ok.clone()).area(W, H);
    let m = Plane::new(W * 4, H * 4, 3, small.v.iter().enumerate().map(|(i, v)| t[*v as usize] * ok[i / 3]).collect()).area(W, H);
    let m: Vec<[f64; 3]> = m.v.chunks_exact(3).zip(&n.v).map(|(q, n)| [0, 1, 2].map(|c| q[c] as f64 / (*n as f64 + 1e-3))).collect();
    let lum: Vec<f64> = m.iter().map(dot3).collect();
    let trust: Vec<f64> = n.v.iter().zip(&lum).map(|(n, l)| *n as f64 * ((l + 8.0) / 3.0).clamp(0.02, 1.0)).collect(); // ô cháy hay đen kịt thì ít tin
    // chênh lệch của các cặp ô cùng chất liệu
    struct Row { k: [(usize, f64); 8], d: [f64; 3], w: f64, scale: f64 }
    let mut rows = vec![];
    for (offs, light, colour, gain) in PAIRS {
        for &(dx, dy) in offs {
            for y in 0.max(-dy)..H as isize - dy.max(0) {
                for x in 0..W as isize - dx {
                    let (a, b) = ((y as usize) * W + x as usize, ((y + dy) as usize) * W + (x + dx) as usize);
                    let d: [f64; 3] = std::array::from_fn(|c| m[a][c] - m[b][c]);
                    let dl = dot3(&d);
                    let off = d.iter().map(|v| (v - dl).abs()).fold(0.0, f64::max);
                    let w = trust[a].min(trust[b]) / (1.0 + (off / colour).powi(2)).powi(2);
                    if w <= 0.02 || dl.abs() >= 3.0 * light { continue }
                    let (p, q) = (nodes(x as usize, y as usize), nodes((x + dx) as usize, (y + dy) as usize));
                    rows.push(Row { k: std::array::from_fn(|i| if i < 4 { p[i] } else { (q[i - 4].0, -q[i - 4].1) }), d, w: w * gain, scale: light });
                }
            }
        }
    }
    const N: usize = NX * NY;
    let ridge: Vec<f64> = {
        // phạt độ gãy, và rất nhẹ độ dốc: chỗ không có số đo nằm yên
        let mut all: Vec<Vec<(usize, f64)>> = vec![];
        for (n, m, at) in [(NX, NY, true), (NY, NX, false)] {
            for l in 0..m {
                let id = |i: usize| if at { l * NX + i } else { i * NX + l };
                (0..n - 2).for_each(|i| all.push(vec![(id(i), 1.0), (id(i + 1), -2.0), (id(i + 2), 1.0)]));
                (0..n - 1).for_each(|i| all.push(vec![(id(i), 0.12), (id(i + 1), -0.12)]));
            }
        }
        let k = rows.iter().map(|r| r.w).sum::<f64>() / all.len() as f64;
        let mut a = vec![0.0; N * N];
        for r in &all { for (i, u) in r { for (j, v) in r { a[i * N + j] += k * u * v } } }
        (0..N).for_each(|i| a[i * N + i] += 1e-4);
        a
    };
    let mut z = vec![[0.0; 3]; N];
    for _ in 0..6 {
        let (mut a, mut b) = (ridge.clone(), vec![[0.0; 3]; N]);
        for r in &rows {
            let off = (0..3).map(|c| LUM[c] * (r.d[c] - r.k.iter().map(|(i, k)| k * z[*i][c]).sum::<f64>())).sum::<f64>().abs() / r.scale;
            let w = r.w / (1.0 + off * off).powi(2);
            for (i, u) in &r.k {
                r.k.iter().for_each(|(j, v)| a[i * N + j] += w * u * v);
                (0..3).for_each(|c| b[*i][c] += w * u * r.d[c]);
            }
        }
        z = solve(a, N, b);
    }
    let mut ev: Vec<[f64; 3]> = (0..W * H).map(|i| { let k = nodes(i % W, i / W); std::array::from_fn(|c| k.iter().map(|(i, k)| k * z[*i][c]).sum()) }).collect();
    let all: f64 = trust.iter().sum();
    let mean: [f64; 3] = std::array::from_fn(|c| ev.iter().zip(&trust).map(|(e, t)| e[c] * t).sum::<f64>() / all);
    ev.iter_mut().for_each(|e| (0..3).for_each(|c| e[c] -= mean[c]));
    let mut l: Vec<f32> = ev.iter().map(|e| dot3(e) as f32).collect();
    let (lo, hi) = (percentile(&mut l, 5.0) as f64, percentile(&mut l, 95.0) as f64);
    let k = ((hi - lo - 0.15) / 0.15).clamp(0.0, 1.0); // ánh sáng vốn đã đều: để nguyên
    let night = Plane::new(W, H, 1, lum.iter().map(|v| *v as f32).collect()).blur(2.0);
    // âm là chỗ tối, sẽ được nâng: nền đêm thì nâng ít
    Plane::new(W, H, 3, ev.iter().zip(&night.v).flat_map(|(e, n)| { let n = ((*n as f64 + 8.5) / 3.5).clamp(0.15, 1.0); e.map(|v| { let v = 1.6 * (v / 1.6).tanh() * k; (if v < 0.0 { v * n } else { v }) as f32 }) }).collect())
}

/// Bản đồ của ảnh, nhớ vài ảnh gần nhất: kéo thanh Đều sáng thì không phải đo lại.
fn light_map(small: &Plane) -> Plane {
    static LAST: Mutex<Vec<(u64, Plane)>> = Mutex::new(Vec::new());
    let key = small.v.iter().fold(small.w as u64, |h, v| (h ^ (v * 255.0) as u64).wrapping_mul(0x100_0000_01b3));
    if let Some(m) = LAST.lock().unwrap().iter().find(|m| m.0 == key) { return m.1.clone() }
    let m = if small.h > small.w { transpose(&uneven(&transpose(small))) } else { uneven(small) };
    let mut all = LAST.lock().unwrap();
    if all.len() >= 8 { all.remove(0); }
    all.push((key, m.clone()));
    m
}

// ------------------------------------------------------------ khử
/// Bớt đi phần theo hàng và bản đồ theo vùng khỏi ánh sáng của ảnh. Vùng cháy giữ nguyên trắng, không ngả màu.
fn relight(p: &mut Plane, rows: Option<(&Fix, f64)>, area: Option<&Plane>) {
    let (w, h) = (p.w, p.h);
    let gain = |ev: f32| (-ev.clamp(-2.5, 2.5)).exp2();
    let turned = rows.is_some_and(|r| r.0.ax);
    let line: Option<Vec<[f32; 3]>> = rows.map(|(f, k)| { let n = if turned { w } else { h }; (0..n).map(|i| curve(f, (i as f64 + 0.5) / n as f64).map(|v| gain((k * v) as f32))).collect() });
    let area = area.map(|a| Plane { v: a.v.iter().map(|v| gain(*v)).collect(), ..*a });
    p.v.par_chunks_exact_mut(w * 3).enumerate().for_each(|(y, row)| {
        for (x, q) in row.chunks_exact_mut(3).enumerate() {
            let own = line.as_ref().map(|l| l[if turned { x } else { y }]);
            for c in 0..3 {
                let mut g = own.map_or(1.0, |o| o[c]);
                if let Some(a) = &area { g *= sample(&a.v, a.w, a.h, 3, c, (x as f32 + 0.5) * a.w as f32 / w as f32 - 0.5, (y as f32 + 0.5) * a.h as f32 / h as f32 - 0.5, None) }
                if g == 1.0 { continue }
                // vùng sáng nén dần: g x / (1 + (g - 1) x²)
                let v = to_linear(q[c].clamp(0.0, 1.0));
                let v = (g * v / (1.0 + (g - 1.0) * v * v)).clamp(0.0, 1.0);
                q[c] = if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 };
            }
        }
    });
}

/// Khử nháy theo kết quả dò (mức amt), rồi cân sáng đều (mức even), 0..100.
pub fn apply(p: &mut Plane, fix: Option<&Fix>, amt: f32, even: f32) {
    let fix = fix.filter(|_| amt > 0.0);
    if fix.is_none() && even <= 0.0 { return }
    let k = amt as f64 / 100.0;
    let mut area = fix.and_then(|f| f.map.as_ref().map(|(w, h, v)| {
        let m = Plane::new(*w, *h, 3, v.iter().map(|v| (*v as f32 / 255.0 - 0.5) * 5.0 * k as f32).collect());
        if f.ax { transpose(&m) } else { m }
    }));
    let rows = fix.map(|f| (f, k));
    if even > 0.0 {
        let (w, h) = if p.w >= p.h { (W * 4, H * 4) } else { (H * 4, W * 4) };
        let mut small = p.stretch(w, h);
        if fix.is_some() { relight(&mut small, rows, area.as_ref()) } // đo trên ảnh đã khử nháy, kẻo bù hai lần
        let e = light_map(&small);
        let e = Plane { v: e.v.iter().map(|v| v * even / 100.0).collect(), ..e };
        area = Some(match area { Some(a) => zip(&a, &e.linear(a.w, a.h), |a, b| a + b), None => e });
    }
    relight(p, rows, area.as_ref());
}

/// Độ sáng chung của cảnh theo thông số chụp (EV100). Từ khoảng 12 là ngoài trời ban ngày: đèn, nếu có, không đáng kể nên không thể nháy.
pub fn daylight(f: f64, t: f64, iso: f64) -> bool {
    f > 0.0 && t > 0.0 && iso > 0.0 && (f * f / t * 100.0 / iso).log2() >= 12.0
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Cảnh giả: nền có nhiều mảng màu và vân, không lặp lại đều đặn.
    fn scene(w: usize, h: usize, dx: f32) -> Plane {
        let n = |x: f32, y: f32, k: f32| ((x * 12.9898 * k + y * 78.233 * k).sin() * 43758.547).fract().abs();
        Plane::new(w, h, 3, (0..w * h).flat_map(|i| {
            let (x, y) = ((i % w) as f32 + dx, (i / w) as f32);
            let (bx, by) = ((x / 37.0).floor(), (y / 41.0).floor());
            let a = 0.25 + 0.35 * n(bx, by, 1.0) + 0.06 * n((x / 5.0).floor(), (y / 5.0).floor(), 2.0);
            [a, a * (0.7 + 0.3 * n(bx, by, 3.0)), a * (0.6 + 0.4 * n(bx, by, 5.0))]
        }).collect())
    }

    fn lit(mut p: Plane, ev: impl Fn(f64) -> f64) -> Plane {
        let (w, h) = (p.w, p.h);
        for (i, v) in p.v.iter_mut().enumerate() {
            let l = to_linear(*v) * ev((i / 3 / w) as f64 / h as f64).exp2() as f32;
            *v = if l <= 0.0031308 { l * 12.92 } else { 1.055 * l.powf(1.0 / 2.4) - 0.055 };
        }
        p
    }

    fn mean(p: &Plane) -> f32 {
        p.v.iter().sum::<f32>() / p.v.len() as f32
    }

    #[test]
    fn a_dark_frame_of_a_burst_is_brought_back() {
        let all: Vec<Plane> = [0.0, 0.0, -0.6, 0.0, 0.0].iter().enumerate().map(|(i, ev)| lit(scene(1024, 683, i as f32 * 6.0), |_| *ev)).collect();
        let ms: Vec<Shot> = all.iter().map(|p| measure(p).unwrap()).collect();
        let r = analyse(&ms, Sense::Medium);
        assert!(r[2].kind != Kind::None && (r[2].ev + 0.6).abs() < 0.1, "{:?}", r[2]);
        assert!([0, 1, 3, 4].iter().all(|i| r[*i].kind == Kind::None), "{r:?}");
        let mut p = all[2].clone();
        apply(&mut p, r[2].fix.as_ref(), 100.0, 0.0);
        assert!((mean(&p) - mean(&all[0])).abs() < 0.02, "{} {}", mean(&p), mean(&all[0]));
        let b = r[2].bytes();
        assert_eq!(Found::read(&b), Some(r[2].clone()));
        assert!(Found::read(&b[..b.len() - 3]).is_none());
    }

    #[test]
    fn stripes_are_found_and_removed() {
        let clean = scene(1024, 683, 0.0);
        let bad = lit(clean.clone(), |u| 0.25 * (TAU * 9.0 * u + 1.0).sin());
        let r = analyse(&[measure(&bad).unwrap()], Sense::Medium).remove(0);
        assert!(r.kind == Kind::Band && (r.band - 0.5).abs() < 0.12 && (r.fix.as_ref().unwrap().f - 9.0).abs() < 0.2, "{r:?}");
        let mut p = bad.clone();
        apply(&mut p, r.fix.as_ref(), 100.0, 0.0);
        let off = |p: &Plane| p.v.iter().zip(&clean.v).map(|(a, b)| (a - b).abs()).sum::<f32>() / p.v.len() as f32;
        assert!(off(&p) < 0.35 * off(&bad), "{} {}", off(&p), off(&bad));
        assert_eq!(analyse(&[measure(&clean).unwrap()], Sense::Medium)[0].kind, Kind::None);
    }

    #[test]
    fn uneven_light_is_levelled() {
        let clean = scene(900, 600, 0.0);
        let mut p = clean.clone();
        for (i, v) in p.v.iter_mut().enumerate() {
            let l = to_linear(*v) * (0.9 - 1.8 * (i / 3 % 900) as f32 / 900.0).exp2();
            *v = (1.055 * l.max(0.0031308).powf(1.0 / 2.4) - 0.055).min(1.0);
        }
        let side = |p: &Plane, x0: usize| (0..600).step_by(7).flat_map(|y| (x0..x0 + 200).step_by(5).map(move |x| y * 900 + x)).map(|i| crate::plane::lab([p.v[i * 3], p.v[i * 3 + 1], p.v[i * 3 + 2]])[0]).sum::<f32>() / 86.0 / 40.0;
        let gap = |p: &Plane| (side(p, 0) - side(p, 700) - side(&clean, 0) + side(&clean, 700)).abs();
        let before = gap(&p);
        apply(&mut p, None, 0.0, 100.0);
        assert!(gap(&p) < 0.45 * before, "{} -> {}", before, gap(&p));
    }
}
