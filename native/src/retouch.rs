//! Retouch chân dung: Heal, Dodge & Burn, Portrait Volumes, làm trắng răng (teeth.rs). Cùng cách làm với autoedit/engine/retouch.py, sửa một bên thì sửa cả bên kia.
//!
//! Mỗi khuôn mặt: 478 mốc mặt và màu da của chính người đó cho ra mặt nạ da (trừ mắt, lông mày, môi, râu, tóc).
//!   Heal              tìm đốm nhỏ tối hoặc đỏ nổi trên nền da, vá bằng nền nội suy và vân da lấy ngay cạnh
//!   Dodge & Burn      san dải tần giữa vân da và khối mặt; lỗ chân lông và khối mặt giữ nguyên
//!   Portrait Volumes  tăng sáng, tối theo khối có sẵn của mặt và theo mốc mặt
//! Chạy trên ảnh gốc, trước mọi chỉnh màu. Kích thước tính theo bề ngang khuôn mặt nên bản xem và bản xuất cho cùng kết quả. Các bản đồ
//! nằm lại trong Canvas, kéo thanh cường độ chỉ là nhân hệ số.
use crate::{local::Map, plane::{even, lab, percentile, Plane}, teeth::{self, Side, Teeth}};
use rayon::prelude::*;

/// Các thanh của tab Retouch, 0..100.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Retouch {
    pub heal: f32,
    pub sens: f32,  // Độ nhạy
    pub size: f32,  // Cỡ đốm
    pub mole: bool, // Giữ nốt ruồi
    pub even: f32,  // Dodge & Burn
    pub patch: f32, // Cỡ mảng
    pub tint: f32,  // Đều màu da
    pub form: f32,  // Portrait Volumes
    pub high: f32,
    pub low: f32,
    pub body: bool, // gồm cả tai và cổ
    pub off: u8,    // công cụ đang tắt: 1 Heal, 2 Dodge & Burn, 4 Portrait Volumes, 8 Làm trắng răng
    pub teeth: f32, // Làm trắng răng: bớt vàng
    pub shine: f32, // răng sáng thêm bao nhiêu
}

impl Default for Retouch {
    fn default() -> Self {
        Retouch { heal: 0.0, sens: 50.0, size: 50.0, mole: true, even: 0.0, patch: 50.0, tint: 0.0, form: 0.0, high: 50.0, low: 50.0, body: false, off: 0, teeth: 0.0, shine: 50.0 }
    }
}

impl Retouch {
    pub const LEN: usize = 14;

    /// Thiết lập thật sự chạy: công cụ đang tắt thì mức về 0, các thanh của nó vẫn được nhớ.
    pub fn live(mut self) -> Retouch {
        if self.off & 1 > 0 { self.heal = 0.0 }
        if self.off & 2 > 0 { (self.even, self.tint) = (0.0, 0.0) }
        if self.off & 4 > 0 { self.form = 0.0 }
        if self.off & 8 > 0 { self.teeth = 0.0 }
        self
    }

    /// Có thanh cường độ nào khác 0 không.
    pub fn on(&self) -> bool {
        let r = self.live();
        r.teeth > 0.0 || r.on_skin()
    }

    /// Có công cụ nào làm trên da không: khi đó mới phải tính vùng da.
    fn on_skin(&self) -> bool {
        self.heal > 0.0 || self.even > 0.0 || self.tint > 0.0 || self.form > 0.0
    }

    pub fn pack(&self) -> [f32; Self::LEN] {
        [self.heal, self.sens, self.size, self.mole as u8 as f32, self.even, self.patch, self.tint, self.form, self.high, self.low, self.body as u8 as f32, self.off as f32, self.teeth, self.shine]
    }

    /// Dãy 11 số là của bản chưa có ô bật tắt từng công cụ, 12 số là của bản chưa làm trắng răng.
    pub fn unpack(v: &[f32]) -> Option<Retouch> {
        let &[heal, sens, size, mole, even, patch, tint, form, high, low, body, ref more @ ..] = v else { return None };
        Some(Retouch { heal, sens, size, mole: mole > 0.0, even, patch, tint, form, high, low, body: body > 0.0, off: more.first().map_or(0, |o| *o as u8 & 15), teeth: more.get(1).copied().unwrap_or(0.0), shine: more.get(2).copied().unwrap_or(50.0) })
    }
}

pub type Spot = [f32; 2];

/// Một khuôn mặt, toạ độ chia theo cạnh ảnh.
#[derive(Clone, Debug, PartialEq)]
pub struct Face {
    pub at: [f32; 4], // khung x, y, rộng, cao
    pub wide: f32,    // bề ngang mặt
    pub points: Vec<Spot>,  // 478 mốc; rỗng khi mặt quay nghiêng, không đặt được mốc
    pub side: Option<Side>, // mặt quay nghiêng: chỉ làm trắng răng được
}

const OVAL: [usize; 36] = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109];
const HOLES: [&[usize]; 5] = [
    &[33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], // mắt
    &[263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249],
    &[61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146], // môi
    &[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], // lông mày
    &[300, 293, 334, 296, 336, 285, 295, 282, 283, 276],
];
/// Gợi ý khối: (mốc mặt, bán kính theo bề ngang mặt, độ mạnh); dương là chỗ sáng.
const HINTS: [(usize, f32, f32); 15] = [
    (151, 0.11, 0.8), (6, 0.035, 0.7), (197, 0.035, 0.8), (195, 0.035, 0.8), (50, 0.075, 0.9), (280, 0.075, 0.9), (199, 0.06, 0.6),
    (187, 0.075, -0.9), (411, 0.075, -0.9), (172, 0.09, -0.8), (397, 0.09, -0.8), (103, 0.08, -0.5), (332, 0.08, -0.5), (198, 0.03, -0.6), (420, 0.03, -0.6),
];

/// Bề ngang mặt theo các mốc và khung mặt (điểm ảnh).
pub fn width(points: &[Spot], frame: f32) -> f32 {
    let (a, b) = OVAL.iter().fold((f32::MAX, f32::MIN), |m, i| (m.0.min(points[*i][0]), m.1.max(points[*i][0])));
    (b - a) * 0.5 + frame * 0.5
}

pub(crate) fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn map(p: &Plane, f: impl Fn(f32) -> f32) -> Plane {
    Plane { v: p.v.iter().map(|v| f(*v)).collect(), ..*p }
}

fn zip(a: &Plane, b: &Plane, f: impl Fn(f32, f32) -> f32) -> Plane {
    Plane { v: a.v.iter().zip(&b.v).map(|(a, b)| f(*a, *b)).collect(), ..*a }
}

fn channel(p: &Plane, c: usize) -> Plane {
    Plane { n: 1, v: p.v.iter().skip(c).step_by(3).copied().collect(), ..*p }
}

/// Làm mờ từng kênh.
fn soften(p: &Plane, sigma: f64) -> Plane {
    let c: Vec<Plane> = (0..p.n).map(|c| if p.n == 1 { p.blur(sigma) } else { channel(p, c).blur(sigma) }).collect();
    Plane { v: (0..p.w * p.h).flat_map(|i| c.iter().map(move |c| c.v[i])).collect(), ..*p }
}

/// Làm mờ chỉ tính trong mặt nạ: không kéo màu tóc, nền vào da. wide: bản đồ mờ của chính mặt nạ, tính một lần dùng nhiều kênh.
fn inside(x: &Plane, m: &Plane, sigma: f64) -> Plane {
    let (a, b) = (zip(x, m, |x, m| x * m).haze(sigma), m.haze(sigma));
    zip(&a, &b, |a, b| a / b.max(1e-3))
}

// ------------------------------------------------------------ hình trên lưới điểm ảnh
/// Bao lồi.
fn hull(p: &[Spot]) -> Vec<Spot> {
    let mut p = p.to_vec();
    p.sort_by(|a, b| a[0].total_cmp(&b[0]).then(a[1].total_cmp(&b[1])));
    let cross = |o: Spot, a: Spot, b: Spot| (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    let half = |p: &mut dyn Iterator<Item = Spot>| {
        let mut h: Vec<Spot> = vec![];
        for q in p {
            while h.len() > 1 && cross(h[h.len() - 2], h[h.len() - 1], q) <= 0.0 {
                h.pop();
            }
            h.push(q);
        }
        h.pop();
        h
    };
    let mut out = half(&mut p.iter().copied());
    out.extend(half(&mut p.iter().rev().copied()));
    out
}

/// Tô đa giác, kể cả các điểm nằm trên cạnh.
fn fill(on: &mut [bool], w: usize, h: usize, ring: &[Spot]) {
    let ring: Vec<Spot> = ring.iter().map(|p| p.map(f32::round_ties_even)).collect();
    let edges = || ring.iter().zip(ring.iter().cycle().skip(1));
    let (lo, hi) = ring.iter().fold((f32::MAX, f32::MIN), |m, p| (m.0.min(p[1]), m.1.max(p[1])));
    for y in lo.max(0.0) as usize..=(hi.max(0.0) as usize).min(h - 1) {
        let fy = y as f32;
        let mut row = |a: f32, b: f32| {
            let (a, b) = (a.max(0.0) as usize, b.min(w as f32 - 1.0));
            if b >= a as f32 {
                on[y * w + a..=y * w + b as usize].fill(true);
            }
        };
        let mut cuts: Vec<f32> = edges().filter(|(a, b)| (a[1] <= fy) != (b[1] <= fy)).map(|(a, b)| a[0] + (fy - a[1]) / (b[1] - a[1]) * (b[0] - a[0])).collect();
        cuts.sort_by(f32::total_cmp);
        cuts.chunks_exact(2).for_each(|c| row(c[0].round(), c[1].round()));
        // phần cạnh nằm trong hàng này
        for (a, b) in edges() {
            let (a, b) = if a[1] <= b[1] { (a, b) } else { (b, a) };
            if a[1] == b[1] {
                if a[1] == fy { row(a[0].min(b[0]), a[0].max(b[0])) }
            } else if fy >= a[1] && fy <= b[1] {
                let k = (b[0] - a[0]) / (b[1] - a[1]);
                let at = |y: f32| a[0] + (y.clamp(a[1], b[1]) - a[1]) * k;
                let (x0, x1) = (at(fy - 0.5), at(fy + 0.5));
                row(x0.min(x1).round(), x0.max(x1).round());
            }
        }
    }
}

/// Nở vùng ra bằng hình tròn bán kính r.
pub(crate) fn grow(on: &[bool], w: usize, h: usize, r: usize) -> Vec<bool> {
    let half = |d: i32| { let q = r as f32; (q * (1.0 - (d as f32 / q).powi(2)).max(0.0).sqrt()).round_ties_even() as usize };
    let before: Vec<u32> = on.chunks_exact(w).flat_map(|row| std::iter::once(0).chain(row.iter().scan(0u32, |s, v| { *s += *v as u32; Some(*s) })).collect::<Vec<_>>()).collect();
    let mut out = vec![false; w * h];
    for (y, row) in out.chunks_exact_mut(w).enumerate() {
        for d in -(r as i32)..=r as i32 {
            let sy = y as i32 + d;
            if sy < 0 || sy >= h as i32 {
                continue;
            }
            let (s, k) = (&before[sy as usize * (w + 1)..][..w + 1], half(d));
            for (x, o) in row.iter_mut().enumerate() {
                *o |= s[(x + k + 1).min(w)] > s[x.saturating_sub(k)];
            }
        }
    }
    out
}

pub(crate) fn shave(on: &[bool], w: usize, h: usize, r: usize) -> Vec<bool> {
    let off: Vec<bool> = on.iter().map(|v| !v).collect();
    grow(&off, w, h, r).iter().map(|v| !v).collect()
}

struct Blob {
    at: [usize; 4], // x0, y0, x1, y1 (không kể đầu sau)
    dots: Vec<usize>,
}

/// Các mảng liền nhau (tám hướng).
fn blobs(on: &[bool], w: usize) -> Vec<Blob> {
    let (h, mut seen, mut out) = (on.len() / w, vec![false; on.len()], vec![]);
    for s in 0..on.len() {
        if !on[s] || seen[s] {
            continue;
        }
        seen[s] = true;
        let mut b = Blob { at: [s % w, s / w, s % w + 1, s / w + 1], dots: vec![s] };
        let mut i = 0;
        while i < b.dots.len() {
            let (x, y) = (b.dots[i] % w, b.dots[i] / w);
            i += 1;
            b.at = [b.at[0].min(x), b.at[1].min(y), b.at[2].max(x + 1), b.at[3].max(y + 1)];
            for ny in y.saturating_sub(1)..(y + 2).min(h) {
                for nx in x.saturating_sub(1)..(x + 2).min(w) {
                    let n = ny * w + nx;
                    if on[n] && !seen[n] {
                        seen[n] = true;
                        b.dots.push(n);
                    }
                }
            }
        }
        out.push(b);
    }
    out
}

/// Lấp chỗ trống bằng mặt mịn nối từ mép: từ thô tới mịn, mỗi mức vài vòng trung bình bốn hướng.
pub(crate) fn membrane(p: &Plane, hole: &[bool]) -> Plane {
    if !hole.contains(&true) {
        return p.clone();
    }
    if !hole.contains(&false) {
        return map(p, |_| 0.0);
    }
    let (w, h, n) = (p.w, p.h, p.n);
    let (up, rounds) = if w.min(h) > 3 {
        let size = (w.div_ceil(2), h.div_ceil(2));
        let k = Plane::new(w, h, 1, hole.iter().map(|h| !h as u8 as f32).collect());
        let part = Plane { v: p.v.iter().enumerate().map(|(i, v)| v * k.v[i / n]).collect(), ..*p }.area(size.0, size.1);
        let sk = k.area(size.0, size.1);
        let low = Plane { v: part.v.iter().enumerate().map(|(i, v)| v / sk.v[i / n].max(1e-6)).collect(), ..part };
        let empty: Vec<bool> = sk.v.iter().map(|v| *v < 1e-6).collect();
        (membrane(&low, &empty).linear(w, h), 12)
    } else {
        let count = hole.iter().filter(|h| !**h).count() as f32;
        let mean: Vec<f32> = (0..n).map(|c| (0..w * h).filter(|i| !hole[*i]).map(|i| p.v[i * n + c]).sum::<f32>() / count).collect();
        (Plane { v: (0..w * h).flat_map(|_| mean.clone()).collect(), ..*p }, 8)
    };
    let mut out = Plane { v: (0..w * h * n).map(|i| if hole[i / n] { up.v[i] } else { p.v[i] }).collect(), ..*p };
    let dots: Vec<usize> = (0..w * h).filter(|i| hole[*i]).collect();
    let near: Vec<[usize; 4]> = dots.iter().map(|i| { let (x, y) = (i % w, i / w); [y * w + x.saturating_sub(1), y * w + (x + 1).min(w - 1), y.saturating_sub(1) * w + x, (y + 1).min(h - 1) * w + x] }).collect();
    for _ in 0..rounds {
        let new: Vec<f32> = near.iter().flat_map(|q| { let v = &out.v; (0..n).map(move |c| q.iter().map(|j| v[j * n + c]).sum::<f32>() * 0.25) }).collect();
        for (i, v) in dots.iter().zip(new.chunks_exact(n)) {
            out.v[i * n..][..n].copy_from_slice(v);
        }
    }
    out
}

// ------------------------------------------------------------ mặt nạ da
/// Phần của khuôn mặt này trong từng điểm của ô, khi làm cả tai và cổ. Da liền nhau giữa hai người đứng sát: điểm nào thuộc về người gần
/// hơn (so theo cỡ mặt). Da còn chạy tiếp ra ngoài ô (cổ, vai): mờ dần tới mép ô. Thiếu hai bước này thì lộ một vệt thẳng trên da.
/// others: tâm và bề ngang các khuôn mặt khác. open: cạnh trái, trên, phải, dưới của ô không phải là cạnh ảnh.
fn share(w: usize, h: usize, pts: &[Spot], wide: f32, others: &[(Spot, f32)], open: [bool; 4]) -> Vec<f32> {
    let me = center(pts);
    let far = |c: Spot, wide: f32, x: f32, y: f32| (x - c[0]).hypot(y - c[1]) / wide;
    let soft = 0.18 * wide;
    (0..w * h).map(|i| {
        let (x, y) = ((i % w) as f32, (i / w) as f32);
        let gaps = [x, y, (w - 1) as f32 - x, (h - 1) as f32 - y];
        let edge = gaps.iter().zip(open).filter(|(_, o)| *o).map(|(g, _)| *g).fold(f32::MAX, f32::min);
        let next = others.iter().map(|o| far(o.0, o.1, x, y)).fold(f32::MAX, f32::min);
        step(0.0, soft, edge) * step(-0.1, 0.1, (next - far(me, wide, x, y)).min(1.0))
    }).collect()
}

/// Giữa khuôn mặt.
fn center(pts: &[Spot]) -> Spot {
    [(pts[10][0] + pts[152][0]) / 2.0, (pts[10][1] + pts[152][1]) / 2.0]
}

/// im: ô quanh mặt; pts, wide: theo điểm ảnh của ô đó. body: thêm cổ, tai; kèm phần của mặt này ở từng điểm (share).
fn skin(im: &Plane, pts: &[Spot], wide: f32, body: Option<&[f32]>) -> Plane {
    let (w, h) = (im.w, im.h);
    let none = Plane::new(w, h, 1, vec![0.0; w * h]);
    // mốc mặt dừng ở chân tóc thấp: kéo phần trán lên một chút, màu da sẽ tự cắt chỗ tóc
    let (c, up) = (pts[168], [pts[10][0] - pts[152][0], pts[10][1] - pts[152][1]]);
    let long = (up[0] * up[0] + up[1] * up[1]).max(1e-6);
    let ring = OVAL.map(|i| {
        let p = pts[i];
        let t = (((p[0] - c[0]) * up[0] + (p[1] - c[1]) * up[1]) / long).clamp(0.0, 1.0) * 0.16;
        [p[0] + t * up[0], p[1] + t * up[1]]
    });
    let (mut oval, mut holes) = (vec![false; w * h], vec![false; w * h]);
    fill(&mut oval, w, h, &ring);
    for list in HOLES {
        let p: Vec<Spot> = list.iter().map(|i| pts[*i].map(f32::round_ties_even)).collect();
        fill(&mut holes, w, h, &hull(&p));
    }
    let holes = grow(&holes, w, h, (0.022 * wide).round_ties_even().max(1.0) as usize);
    let soft = (0.012 * wide).max(0.6) as f64;
    let ycc = soften(&Plane { v: im.v.chunks_exact(3).flat_map(|p| {
        let [r, g, b] = [p[0], p[1], p[2]].map(|v| v.clamp(0.0, 1.0));
        let y = 0.299 * r + 0.587 * g + 0.114 * b;
        [y, (r - y) * 0.713 + 0.5, (b - y) * 0.564 + 0.5]
    }).collect(), ..*im }, soft);
    let mut s: Vec<&[f32]> = ycc.v.chunks_exact(3).enumerate().filter(|(i, _)| oval[*i] && !holes[*i]).map(|(_, p)| p).collect();
    if s.len() < 60 {
        return none;
    }
    let dim = percentile(&mut s.iter().map(|p| p[0]).collect::<Vec<_>>(), 30.0);
    s.retain(|p| p[0] > dim);
    if s.is_empty() {
        return none;
    }
    let med: [f32; 3] = std::array::from_fn(|k| percentile(&mut s.iter().map(|p| p[k]).collect::<Vec<_>>(), 50.0));
    let dev: [f32; 3] = std::array::from_fn(|k| (percentile(&mut s.iter().map(|p| (p[k] - med[k]).abs()).collect::<Vec<_>>(), 50.0) * 1.48).max([0.03, 0.012, 0.012][k]));
    let far = |p: &[f32]| (((p[1] - med[1]) / dev[1]).powi(2) + ((p[2] - med[2]) / dev[2]).powi(2)).sqrt();
    let light = |p: &[f32]| p[0] / med[0].max(1e-3);
    // tóc, râu, lỗ mũi: tối hẳn so với da
    let like: Vec<f32> = ycc.v.chunks_exact(3).map(|p| (1.0 - step(3.2, 5.5, far(p))) * step(0.38, 0.58, light(p))).collect();
    let mut m: Vec<f32> = like.iter().zip(&oval).map(|(l, o)| if *o { *l } else { 0.0 }).collect();
    if let Some(share) = body {
        let strict: Vec<bool> = ycc.v.chunks_exact(3).zip(&m).map(|(p, m)| (1.0 - step(2.0, 3.2, far(p))) * step(0.45, 0.6, light(p)) > 0.5 || *m > 0.5).collect();
        // bỏ các vệt mảnh (ô 3 x 3) rồi lấy mảng dính với khuôn mặt nhiều nhất
        let near = |i: usize| { let (x, y) = (i % w, i / w); (y.saturating_sub(1)..(y + 2).min(h)).flat_map(move |y| (x.saturating_sub(1)..(x + 2).min(w)).map(move |x| y * w + x)) };
        let thin: Vec<bool> = (0..w * h).map(|i| near(i).all(|j| strict[j])).collect();
        let open: Vec<bool> = (0..w * h).map(|i| near(i).any(|j| thin[j])).collect();
        if let Some(b) = blobs(&open, w).into_iter().max_by_key(|b| b.dots.iter().filter(|i| oval[**i]).count()).filter(|b| b.dots.iter().any(|i| oval[*i])) {
            b.dots.iter().for_each(|i| m[*i] = m[*i].max(like[*i]));
        }
        m.iter_mut().zip(share).for_each(|(m, s)| *m *= s);
    }
    m.iter_mut().zip(&holes).filter(|(_, h)| **h).for_each(|(m, _)| *m = 0.0);
    let mut out = Plane::new(w, h, 1, m).blur(soft);
    out.v.iter_mut().zip(&holes).for_each(|(v, h)| *v = if *h { 0.0 } else { v.clamp(0.0, 1.0) });
    out
}

// ------------------------------------------------------------ Heal
struct Patch {
    x: usize,
    y: usize,
    add: Plane,
}

/// Độ sáng L và độ đỏ a của Lab, chia 100.
fn lightness(p: &Plane) -> (Plane, Plane) {
    let (l, a) = p.v.chunks_exact(3).map(|q| { let [l, a, _] = lab([q[0], q[1], q[2]].map(|v| v.clamp(0.0, 1.0))); (l / 100.0, a / 100.0) }).unzip();
    (Plane { n: 1, v: l, ..*p }, Plane { n: 1, v: a, ..*p })
}

/// Đốm trên da. im: cỡ làm việc, wide: bề ngang mặt theo cỡ đó.
fn spots(im: &Plane, m: &Plane, wide: f32, r: &Retouch) -> Vec<Blob> {
    let (sens, size) = (r.sens / 100.0, r.size / 100.0);
    let (l, a) = lightness(im);
    let (big, fine) = ((wide * (0.018 + 0.022 * size)) as f64, (wide * 0.0035).max(0.5) as f64);
    let core = map(m, |v| (v > 0.6) as u8 as f32);
    let dark = zip(&inside(&l, &core, big), &l.blur(fine), |a, b| a - b);
    let red = zip(&a.blur(fine), &inside(&a, &core, big), |a, b| a - b);
    let core: Vec<bool> = core.v.iter().map(|v| *v > 0.0).collect();
    let inn = shave(&core, im.w, im.h, (0.016 * wide).round_ties_even().max(1.0) as usize);
    if inn.iter().filter(|v| **v).count() < 100 {
        return vec![];
    }
    let sd = |p: &Plane| {
        let v: Vec<f32> = p.v.iter().zip(&inn).filter(|(_, i)| **i).map(|(v, _)| *v).collect();
        let mid = percentile(&mut v.clone(), 50.0);
        1.48 * percentile(&mut v.iter().map(|v| (v - mid).abs()).collect::<Vec<_>>(), 50.0)
    };
    let q = 1.6 - 1.1 * sens;
    let (kd, kr) = ((0.030 * q).max(3.4 * q * sd(&dark)), (0.028 * q).max(3.6 * q * sd(&red)));
    let hot: Vec<bool> = (0..inn.len()).map(|i| inn[i] && (dark.v[i] / kd).max(red.v[i] / kr) > 1.0).collect();
    let (least, most) = ((0.005 * wide).powi(2).max(3.0), wide * (0.028 + 0.05 * size));
    blobs(&hot, im.w).into_iter().filter(|b| {
        let n = b.dots.len() as f32;
        if n < least || (b.at[2] - b.at[0]).max(b.at[3] - b.at[1]) as f32 > most {
            return false;
        }
        if n > 6.0 {
            // vệt dài: nếp nhăn, sợi tóc, để nguyên
            let (mx, my) = b.dots.iter().fold((0.0, 0.0), |s, i| (s.0 + (i % im.w) as f32 / n, s.1 + (i / im.w) as f32 / n));
            let (xx, yy, xy) = b.dots.iter().fold((0.0, 0.0, 0.0), |s, i| { let (x, y) = ((i % im.w) as f32 - mx, (i / im.w) as f32 - my); (s.0 + x * x, s.1 + y * y, s.2 + x * y) });
            let (xx, yy, xy) = (xx / (n - 1.0) + 0.08, yy / (n - 1.0) + 0.08, xy / (n - 1.0));
            let (mid, half) = ((xx + yy) / 2.0, (((xx - yy) / 2.0).powi(2) + xy * xy).sqrt());
            if mid + half > 6.5 * (mid - half) {
                return false;
            }
        }
        let mean = |p: &Plane| b.dots.iter().map(|i| p.v[*i]).sum::<f32>() / n;
        // nốt ruồi: đậm, nâu đen, không đỏ
        !(r.mole && b.dots.iter().any(|i| dark.v[*i] > 0.13) && mean(&dark) > 2.2 * mean(&red).max(0.0))
    }).collect()
}

/// Phần cộng vào ô quanh mặt để xoá từng đốm. m: mặt nạ da (cỡ nào cũng được).
fn heal(im: &Plane, m: &Plane, wide: f32, r: &Retouch) -> Vec<Patch> {
    let k = (700.0 / wide).min(1.0);
    let sm = if k < 1.0 { im.area(even((im.w as f32 * k) as f64).max(1), even((im.h as f32 * k) as f64).max(1)) } else { im.clone() };
    let good = spots(&sm, &m.linear(sm.w, sm.h), wide * k, r);
    if good.is_empty() {
        return vec![];
    }
    let mut hole = vec![false; sm.w * sm.h];
    good.iter().flat_map(|b| &b.dots).for_each(|i| hole[*i] = true);
    let hole = grow(&hole, sm.w, sm.h, (0.007 * wide * k).round_ties_even().max(1.0) as usize);
    let small = |x: usize, y: usize| (((x as f32 + 0.5) * sm.w as f32 / im.w as f32) as usize).min(sm.w - 1) + (((y as f32 + 0.5) * sm.h as f32 / im.h as f32) as usize).min(sm.h - 1) * sm.w;
    let clean = m.linear(im.w, im.h);
    let free = |x: usize, y: usize| clean.v[y * im.w + x] > 0.7 && !hole[small(x, y)];
    let (pad, grain, fine) = (((0.012 * wide) as usize).max(4), (0.010 * wide).max(0.8) as f64, (0.003 * wide).max(0.6) as f64);
    blobs(&hole, sm.w).par_iter().filter_map(|b| {
        let [x0, y0, x1, y1] = b.at.map(|v| (v as f32 / k).round_ties_even() as usize);
        let (bw, bh) = (x1 - x0, y1 - y0);
        let (x0, y0, x1, y1) = (x0.saturating_sub(pad), y0.saturating_sub(pad), (x1 + pad).min(im.w), (y1 + pad).min(im.h));
        let (w, h) = (x1 - x0, y1 - y0);
        let gone: Vec<bool> = (0..w * h).map(|i| hole[small(x0 + i % w, y0 + i / w)]).collect();
        if !gone.contains(&true) || !gone.contains(&false) {
            return None;
        }
        let here = im.cut(x0, y0, x1, y1);
        let mut base = membrane(&soften(&here, fine), &gone);
        let around = |p: &Plane| -> [f32; 3] {
            let n = gone.iter().filter(|g| !**g).count() as f32;
            std::array::from_fn(|c| gone.iter().enumerate().filter(|(_, g)| !**g).map(|(i, _)| p.v[i * 3 + c]).sum::<f32>() / n)
        };
        // vân da: ô sạch gần nhất, cùng độ sáng
        let (reach, mine) = ((bw.max(bh) + pad) as f32, around(&here));
        let mut best: Option<(f32, Plane)> = None;
        for q in [1.0f32, 1.6, 2.3] {
            for j in 0..12 {
                let (sin, cos) = (j as f32 * std::f32::consts::PI / 6.0).sin_cos();
                let (tx, ty) = (x0 as f32 + (cos * reach * q).round_ties_even(), y0 as f32 + (sin * reach * q).round_ties_even());
                if tx < 0.0 || ty < 0.0 || tx as usize + w > im.w || ty as usize + h > im.h {
                    continue;
                }
                let (tx, ty) = (tx as usize, ty as usize);
                let (all, ok) = gone.iter().enumerate().filter(|(_, g)| **g).fold((0, 0), |s, (i, _)| (s.0 + 1, s.1 + free(tx + i % w, ty + i / w) as usize));
                if (ok as f32) < 0.97 * all as f32 {
                    continue;
                }
                let there = im.cut(tx, ty, tx + w, ty + h);
                let off = around(&there).iter().zip(mine).map(|(a, b)| (a - b).abs()).sum::<f32>() + 0.02 * q;
                if best.as_ref().is_none_or(|b| off < b.0) {
                    best = Some((off, there));
                }
            }
        }
        if let Some((_, p)) = best {
            let flat = soften(&p, grain);
            base.v.iter_mut().zip(p.v.iter().zip(&flat.v)).for_each(|(b, (p, f))| *b += p - f);
        }
        let soft = Plane::new(w, h, 1, gone.iter().map(|g| *g as u8 as f32).collect()).blur(fine);
        let add = base.v.iter().zip(&here.v).enumerate().map(|(i, (b, v))| (b - v) * (soft.v[i / 3] * 1.5).clamp(0.0, 1.0)).collect();
        Some(Patch { x: x0, y: y0, add: Plane::new(w, h, 3, add) })
    }).collect()
}

// ------------------------------------------------------------ Dodge & Burn, khối sáng tối
/// Bù sáng tối và bù màu: dải tần giữa vân da và khối mặt.
fn dodge(sm: &Plane, m: &Plane, wide: f32, size: f32) -> (Plane, Plane) {
    let l = sm.gray();
    let core = map(m, |v| (v * 1.2).clamp(0.0, 1.0));
    let press = |v: f32| v / (1.0 + v.abs() / 0.10);
    let band = zip(&inside(&l, &core, (0.009 * wide).max(0.7) as f64), &inside(&l, &core, (wide * (0.03 + 0.06 * size)) as f64), |a, b| a - b);
    let light = zip(&band, m, |b, m| -press(b) * m);
    let cast: Vec<Plane> = (0..3).into_par_iter().map(|c| {
        let c = zip(&channel(sm, c), &l, |v, l| v - l);
        zip(&zip(&inside(&c, &core, (0.02 * wide).max(0.8) as f64), &inside(&c, &core, (wide * 0.22) as f64), |a, b| a - b), m, |c, m| -press(c) * m)
    }).collect();
    (light, Plane { v: (0..sm.w * sm.h).flat_map(|i| cast.iter().map(move |c| c.v[i])).collect(), ..*sm })
}

/// Khối có sẵn trên mặt cộng gợi ý theo mốc mặt (gò má, sống mũi, trán, cằm; hõm má, cạnh hàm).
fn volumes(sm: &Plane, m: &Plane, wide: f32, pts: &[Spot]) -> Plane {
    let l = sm.gray();
    let core = map(m, |v| (v * 1.2).clamp(0.0, 1.0));
    let form = zip(&inside(&l, &core, (0.055 * wide) as f64), &inside(&l, &core, (0.38 * wide) as f64), |a, b| { let v = a - b; v / (1.0 + v.abs() / 0.18) });
    let v = (0..l.v.len()).map(|i| {
        if m.v[i] <= 0.0 {
            return 0.0;
        }
        let (x, y) = ((i % sm.w) as f32, (i / sm.w) as f32);
        let hint: f32 = HINTS.iter().map(|&(p, r, a)| a * (-((x - pts[p][0]).powi(2) + (y - pts[p][1]).powi(2)) / (2.0 * (r * wide).powi(2))).exp()).sum();
        (0.75 * form.v[i] + 0.055 * hint.clamp(-1.0, 1.0)) * m.v[i]
    }).collect();
    Plane { v, ..l }.blur((0.02 * wide).max(0.8) as f64)
}

// ------------------------------------------------------------ cả ảnh
/// Một khuôn mặt trên một ảnh cụ thể, kèm các bản đồ đã tính.
struct Part {
    at: [usize; 4],
    wide: f32,
    pts: Vec<Spot>, // theo `small`
    small: Plane,
    k: f32,
    others: Vec<(Spot, f32)>, // tâm, bề ngang các khuôn mặt khác, theo `small`
    open: [bool; 4],          // cạnh nào của ô không phải cạnh ảnh
    skin: [Option<Plane>; 2],
    heal: Option<([f32; 3], bool, Vec<Patch>)>, // (độ nhạy, cỡ, giữ nốt ruồi), body
    dodge: Option<(f32, bool, (Plane, Plane))>,
    form: Option<(bool, Plane)>,
    teeth: Option<Option<Teeth>>, // đã tìm chưa, có thấy không
    side: Option<(f32, [Spot; 5], Vec<u8>)>, // mặt quay nghiêng: chiều cao mặt, năm điểm theo ô, bảng của mô hình
}

/// Khuôn mặt của một ảnh ở một cỡ, và mọi bản đồ đã tính cho nó.
#[derive(Default)]
pub struct Canvas(Vec<Part>);

const LEAST: f32 = 28.0; // mặt nhỏ hơn chừng này điểm ảnh thì bỏ qua
const LEAST_HEAL: f32 = 48.0;

impl Canvas {
    /// Vùng răng của mọi người trong ảnh, cho Masking.
    pub fn teeth(&mut self, rgb: &Plane) -> Map {
        let mut m = Map { w: rgb.w, h: rgb.h, v: vec![0; rgb.w * rgb.h] };
        for p in &mut self.0 {
            let [x0, y0, ..] = p.at;
            let Some(t) = p.teeth(rgb) else { continue };
            for (y, row) in t.area.v.chunks_exact(t.area.w).enumerate() {
                m.v[(y0 + t.y + y) * rgb.w + x0 + t.x..].iter_mut().zip(row).for_each(|(o, v)| *o = (*o).max((v * 255.0 + 0.5) as u8));
            }
        }
        m
    }

    pub fn new(rgb: &Plane, faces: &[Face]) -> Canvas {
        let (iw, ih) = (rgb.w as f32, rgb.h as f32);
        Canvas(faces.iter().filter_map(|f| {
            let [x, y, w, h] = [f.at[0] * iw, f.at[1] * ih, f.at[2] * iw, f.at[3] * ih];
            let wide = f.wide * iw;
            let (x0, y0) = ((x - 0.45 * w).max(0.0) as usize, (y - 0.3 * h).max(0.0) as usize);
            let (x1, y1) = ((x + 1.45 * w).min(iw) as usize, (y + 1.65 * h).min(ih) as usize);
            if w < LEAST || x1 < x0 + 8 || y1 < y0 + 8 {
                return None;
            }
            if let Some(s) = &f.side {
                let side = Some((s.tall * ih, s.points.map(|p| [p[0] * iw - x0 as f32, p[1] * ih - y0 as f32]), s.sure.clone()));
                return Some(Part { at: [x0, y0, x1, y1], wide, pts: vec![], small: Plane::new(0, 0, 3, vec![]), k: 1.0, others: vec![], open: [false; 4], skin: [None, None], heal: None, dodge: None, form: None, teeth: None, side });
            }
            let im = rgb.cut(x0, y0, x1, y1);
            let k = (360.0 / wide).min(1.0);
            let small = if k < 1.0 { im.area(even((im.w as f32 * k) as f64).max(1), even((im.h as f32 * k) as f64).max(1)) } else { im };
            let here = |f: &Face| -> Vec<Spot> { f.points.iter().map(|p| [(p[0] * iw - x0 as f32) * k, (p[1] * ih - y0 as f32) * k]).collect() };
            let others = faces.iter().filter(|o| *o != f && o.side.is_none()).map(|o| (center(&here(o)), o.wide * iw * k)).collect();
            let (pts, open) = (here(f), [x0 > 0, y0 > 0, x1 < rgb.w, y1 < rgb.h]);
            Some(Part { at: [x0, y0, x1, y1], wide, pts, small, k, others, open, skin: [None, None], heal: None, dodge: None, form: None, teeth: None, side: None })
        }).collect())
    }

    /// Số khuôn mặt đủ lớn để làm, không kể mặt quay nghiêng.
    pub fn faces(&self) -> usize {
        self.0.iter().filter(|p| p.side.is_none()).count()
    }

    /// Số đốm Heal đã xoá ở lần apply gần nhất.
    pub fn healed(&self) -> usize {
        self.0.iter().filter_map(|p| p.heal.as_ref()).map(|h| h.2.len()).sum()
    }

    /// Số người thấy răng ở lần làm trắng răng gần nhất.
    pub fn smiles(&self) -> usize {
        self.0.iter().filter(|p| matches!(p.teeth, Some(Some(_)))).count()
    }

    /// Ảnh đã retouch, cùng cỡ. rgb phải là ảnh đã đưa vào lúc new.
    pub fn apply(&mut self, rgb: &Plane, r: &Retouch) -> Plane {
        let mut out = rgb.clone();
        if !r.on() {
            return out;
        }
        let r = &r.live();
        for p in &mut self.0 {
            p.paint(rgb, &mut out, r);
        }
        out.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
        out
    }

    /// Vùng được chỉnh của cả ảnh, 0..1: da, thêm răng khi đang làm trắng răng.
    pub fn area(&mut self, w: usize, h: usize, r: &Retouch) -> Vec<f32> {
        let mut out = vec![0f32; w * h];
        for p in &mut self.0 {
            let [x0, y0, x1, y1] = p.at;
            if p.side.is_none() {
                let m = p.mask(r.body).linear(x1 - x0, y1 - y0);
                for (row, y) in m.v.chunks_exact(m.w).zip(y0..) {
                    out[y * w + x0..][..m.w].iter_mut().zip(row).for_each(|(o, v)| *o = o.max(*v));
                }
            }
            if let (Some(Some(t)), true) = (&p.teeth, r.live().teeth > 0.0) {
                for (row, y) in t.area.v.chunks_exact(t.area.w).zip(y0 + t.y..) {
                    out[y * w + x0 + t.x..][..t.area.w].iter_mut().zip(row).for_each(|(o, v)| *o = o.max(*v));
                }
            }
        }
        out
    }
}

impl Part {
    fn mask(&mut self, body: bool) -> Plane {
        let (im, pts, wide, others, open) = (&self.small, &self.pts, self.wide * self.k, &self.others, self.open);
        self.skin[body as usize].get_or_insert_with(|| skin(im, pts, wide, body.then(|| share(im.w, im.h, pts, wide, others, open)).as_deref())).clone()
    }

    fn teeth(&mut self, rgb: &Plane) -> Option<&Teeth> {
        let [x0, y0, x1, y1] = self.at;
        let (k, pts, side, cut) = (self.k, &self.pts, &self.side, || rgb.cut(x0, y0, x1, y1));
        self.teeth.get_or_insert_with(|| match side {
            Some((tall, p, sure)) => teeth::side(&cut(), p, *tall, sure),
            None => teeth::look(&cut(), &pts.iter().map(|p| p.map(|v| v / k)).collect::<Vec<_>>()),
        }).as_ref()
    }

    fn paint(&mut self, rgb: &Plane, out: &mut Plane, r: &Retouch) {
        let [x0, y0, x1, y1] = self.at;
        if r.teeth > 0.0 {
            if let Some(t) = self.teeth(rgb) {
                t.whiten(out, x0, y0, (r.teeth / 100.0).min(1.0), r.shine / 100.0);
            }
        }
        if !r.on_skin() || self.side.is_some() {
            return;
        }
        let m = self.mask(r.body);
        let (w, h, wide) = (x1 - x0, y1 - y0, self.wide * self.k);
        if r.heal > 0.0 && self.wide >= LEAST_HEAL {
            let key = [r.sens, r.size, r.mole as u8 as f32];
            if self.heal.as_ref().is_none_or(|h| h.0 != key || h.1 != r.body) {
                self.heal = Some((key, r.body, heal(&rgb.cut(x0, y0, x1, y1), &m, self.wide, r)));
            }
            let part = (r.heal / 100.0).min(1.0);
            for p in &self.heal.as_ref().unwrap().2 {
                for (row, y) in p.add.v.chunks_exact(p.add.w * 3).zip(y0 + p.y..) {
                    out.v[(y * rgb.w + x0 + p.x) * 3..][..row.len()].iter_mut().zip(row).for_each(|(o, d)| *o += d * part);
                }
            }
        } else {
            self.heal = None;
        }
        let mut light: Option<Plane> = None;
        let mut cast = None;
        if r.even > 0.0 || r.tint > 0.0 {
            if self.dodge.as_ref().is_none_or(|d| d.0 != r.patch || d.1 != r.body) {
                self.dodge = Some((r.patch, r.body, dodge(&self.small, &m, wide, r.patch / 100.0)));
            }
            let (a, c) = &self.dodge.as_ref().unwrap().2;
            light = Some(map(a, |v| v * r.even / 100.0 * 0.9));
            cast = (r.tint > 0.0).then(|| map(c, |v| v * r.tint / 100.0 * 0.9));
        }
        if r.form > 0.0 {
            if self.form.as_ref().is_none_or(|f| f.0 != r.body) {
                self.form = Some((r.body, volumes(&self.small, &m, wide, &self.pts)));
            }
            let (hi, lo) = (r.form / 100.0 * r.high / 50.0, r.form / 100.0 * r.low / 50.0);
            let v = map(&self.form.as_ref().unwrap().1, |v| if v > 0.0 { v * hi } else { v * lo });
            light = Some(match light { Some(l) => zip(&l, &v, |a, b| a + b), None => v });
        }
        let (light, cast) = (light.map(|p| p.linear(w, h)), cast.map(|p| p.linear(w, h)));
        for y in 0..h {
            let row = &mut out.v[((y0 + y) * rgb.w + x0) * 3..][..w * 3];
            for (x, q) in row.chunks_exact_mut(3).enumerate() {
                if let Some(l) = &light {
                    // nhân đều ba kênh: giữ sắc da
                    let f = (1.0 + l.v[y * w + x] / (0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]).max(0.04)).clamp(0.5, 1.8);
                    q.iter_mut().for_each(|v| *v *= f);
                }
                if let Some(c) = &cast {
                    q.iter_mut().zip(&c.v[(y * w + x) * 3..][..3]).for_each(|(v, c)| *v += c);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shapes() {
        let mut on = vec![false; 49];
        fill(&mut on, 7, 7, &[[1.0, 1.0], [5.0, 1.0], [5.0, 5.0], [1.0, 5.0]]);
        assert_eq!(on.iter().filter(|v| **v).count(), 25);
        assert_eq!(shave(&on, 7, 7, 1).iter().filter(|v| **v).count(), 9);
        assert_eq!(blobs(&on, 7)[0].at, [1, 1, 6, 6]);
        assert_eq!(hull(&[[0.0, 0.0], [2.0, 0.0], [1.0, 0.5], [2.0, 2.0], [0.0, 2.0]]).len(), 4);
    }

    #[test]
    fn hole_is_filled_from_its_edge() {
        let p = Plane::new(20, 20, 1, (0..400).map(|i| (i % 20) as f32 / 20.0).collect());
        let hole: Vec<bool> = (0..400).map(|i| (6..14).contains(&(i % 20)) && (6..14).contains(&(i / 20))).collect();
        let broken = Plane { v: p.v.iter().zip(&hole).map(|(v, h)| if *h { 9.0 } else { *v }).collect(), ..p };
        let got = membrane(&broken, &hole);
        assert!(got.v.iter().zip(&p.v).all(|(a, b)| (a - b).abs() < 0.06));
    }

    #[test]
    fn settings_round_trip() {
        let r = Retouch { heal: 80.0, mole: false, body: true, ..Default::default() };
        assert_eq!(Retouch::unpack(&r.pack()), Some(r));
        assert!(!Retouch::default().on() && r.on());
        let old = Retouch::unpack(&r.pack()[..12]).unwrap();
        assert_eq!((old.teeth, old.shine, old.heal), (0.0, 50.0, 80.0), "thiết lập của bản chưa làm trắng răng");
        let t = Retouch { teeth: 40.0, ..Default::default() };
        assert!(t.on() && !Retouch { off: 8, ..t }.on());
    }
}
