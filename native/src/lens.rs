//! Ống kính và hình học: sắc sai, viền tím, tối góc, méo, Upright, Transform, xoay. Làm trước chỉnh màu. Cùng cách làm với
//! autoedit/engine/devlocal.py; riêng phần dò đường thẳng cho Upright thì tự viết (Python nhờ Canny và Hough của OpenCV).
use crate::dev::{step, to_linear, to_srgb};
use crate::each_row;
use crate::more::Dial::{self, *};
use crate::photo::Edit;
use crate::plane::{percentile, Plane};
use crate::skin::ces_fringe;

pub const FILL: f32 = 0.82; // màu phần trống lộ ra khi không bật Constrain
type M3 = [[f64; 3]; 3];

const LENS: [Dial; 4] = [FixCa, FringePurple, FringeGreen, LensVig];
const MOVES: [Dial; 10] = [Distort, UpRotate, UpVertical, UpHorizontal, Vertical, Horizontal, Rotate, Aspect, ShiftX, ShiftY];

/// Có gì phải làm ở bước hình học không.
pub fn bends(e: &Edit) -> bool {
    MOVES.iter().any(|d| e[*d] != 0.0) || e[Scale] != 100.0
}

/// Thiết lập quyết định kết quả của `before`: giống nhau thì khỏi làm lại.
pub fn stamp(e: &Edit) -> [f32; 17] {
    let mut all = LENS.iter().chain(&MOVES).chain(&[LensVigMid, Scale, Constrain]).map(|d| e[*d]);
    std::array::from_fn(|_| all.next().unwrap())
}

/// Mọi bước trên cả ảnh, trước chỉnh màu. None: không có gì phải làm.
pub fn before(p: &Plane, e: &Edit) -> Option<Plane> {
    let mut out = None;
    if e[FixCa] != 0.0 {
        out = fix_ca(p);
    }
    let (purple, green) = (e[FringePurple] / 20.0, e[FringeGreen] / 20.0);
    if purple > 0.0 || green > 0.0 {
        let o = out.get_or_insert_with(|| p.clone());
        let k = ((o.long() as f64 / 600.0).round_ties_even() as usize * 2 + 1).max(3);
        // SAFETY: o có h dòng, mỗi dòng w x 3 số
        unsafe { ces_fringe(o.v.as_mut_ptr(), (o.w * 12) as isize, o.w, o.h, purple, green, k) };
    }
    if e[LensVig] != 0.0 {
        brighten(out.get_or_insert_with(|| p.clone()), e[LensVig] / 100.0, e[LensVigMid] / 100.0);
    }
    if bends(e) {
        out = Some(bend(out.as_ref().unwrap_or(p), e, FILL));
    }
    out
}

/// Bù tối góc của ống kính.
fn brighten(p: &mut Plane, k: f32, mid: f32) {
    let (w, hw, hh) = (p.w, p.w as f32 / 2.0, p.h as f32 / 2.0);
    let start = 0.1 + mid * 0.6 - 0.15;
    each_row(&mut p.v, w * 3, w * 30, |y, row| {
        let dy = (y as f32 - hh) / hh;
        for (x, q) in row.chunks_exact_mut(3).enumerate() {
            let r = ((x as f32 - hw) / hw).hypot(dy) / std::f32::consts::SQRT_2;
            let m = 1.0 + k * 1.2 * step(start, 1.0 / (1.0 - start), r).powf(1.3);
            for v in q {
                *v = to_srgb((to_linear(v.clamp(0.0, 1.0)) * m).clamp(0.0, 1.0));
            }
        }
    });
}

/// Đọc một điểm nằm giữa các điểm ảnh; ra ngoài ảnh là `fill`, None: soi gương.
#[inline(always)]
fn peek(p: &Plane, x: f32, y: f32, c: usize, fill: Option<f32>) -> f32 {
    let (fx, fy) = (x - x.floor(), y - y.floor());
    let (ix, iy) = (x.floor() as isize, y.floor() as isize);
    let at = |x: isize, y: isize| {
        let inside = x >= 0 && y >= 0 && x < p.w as isize && y < p.h as isize;
        match fill {
            Some(f) if !inside => f,
            _ if inside => p.v[(y as usize * p.w + x as usize) * p.n + c],
            _ => p.v[(crate::plane::mirror(y, p.h) * p.w + crate::plane::mirror(x, p.w)) * p.n + c],
        }
    };
    let a = at(ix, iy) * (1.0 - fx) + at(ix + 1, iy) * fx;
    let b = at(ix, iy + 1) * (1.0 - fx) + at(ix + 1, iy + 1) * fx;
    a * (1.0 - fy) + b * fy
}

/// Kênh c phóng k lần quanh tâm.
fn zoomed(p: &Plane, c: usize, k: f32, out: &mut [f32], gap: usize, from: usize) {
    let (cx, cy, w) = (p.w as f32 / 2.0, p.h as f32 / 2.0, p.w);
    each_row(out, w * gap, w * 8, |y, row| {
        for x in 0..w {
            row[x * gap + from] = peek(p, (x as f32 - cx) / k + cx, (y as f32 - cy) / k + cy, c, None);
        }
    });
}

/// Sắc sai ngang: phóng kênh đỏ, lam cho cạnh khớp với kênh lục. None: ảnh không bị.
fn fix_ca(p: &Plane) -> Option<Plane> {
    let s = p.fit(900);
    let one = |c: usize| Plane::new(s.w, s.h, 1, s.v.iter().skip(c).step_by(3).copied().collect());
    let green = one(1).slope();
    let bar = percentile(&mut green.v.clone(), 90.0);
    let (cx, cy) = (s.w as f32 / 2.0, s.h as f32 / 2.0);
    let far = cx.hypot(cy) * 0.45;
    let on: Vec<usize> = (0..s.w * s.h).filter(|i| green.v[*i] > bar && ((i % s.w) as f32 - cx).hypot((i / s.w) as f32 - cy) > far).collect();
    if on.len() < 200 {
        return None;
    }
    let best = |c: usize| {
        let from = one(c);
        let cost = |k: f32| {
            let mut o = from.clone();
            zoomed(&from, 0, k, &mut o.v, 1, 0);
            let g = o.slope();
            on.iter().map(|i| ((g.v[*i] - green.v[*i]) as f64).powi(2)).sum::<f64>()
        };
        (0..17).map(|i| 0.996 + i as f32 * 0.0005).map(|k| (cost(k), k)).min_by(|a, b| a.0.total_cmp(&b.0)).unwrap().1
    };
    let (r, b) = (best(0), best(2));
    if (r - 1.0).abs() < 1e-4 && (b - 1.0).abs() < 1e-4 {
        return None;
    }
    let mut out = p.clone();
    for (c, k) in [(0, r), (2, b)] {
        zoomed(p, c, k, &mut out.v, 3, c);
    }
    Some(out)
}

// ------------------------------------------------------------ hình học
fn mul(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| (0..3).map(|k| a[i][k] * b[k][j]).sum()))
}

fn invert(m: &M3) -> M3 {
    let c = |i: usize, j: usize| { let (a, b, c, d) = ((i + 1) % 3, (i + 2) % 3, (j + 1) % 3, (j + 2) % 3); m[a][c] * m[b][d] - m[a][d] * m[b][c] };
    let det: f64 = (0..3).map(|j| m[0][j] * c(0, j)).sum();
    std::array::from_fn(|i| std::array::from_fn(|j| c(j, i) / det))
}

fn at(m: &M3, x: f64, y: f64) -> (f64, f64) {
    let q = |i: usize| m[i][0] * x + m[i][1] * y + m[i][2];
    (q(0) / q(2), q(1) / q(2))
}

/// Phép chiếu đưa khung w x h thành tứ giác q (trên trái, trên phải, dưới phải, dưới trái).
fn quad(w: f64, h: f64, q: [(f64, f64); 4]) -> M3 {
    let [(x0, y0), (x1, y1), (x2, y2), (x3, y3)] = q;
    let (dx1, dx2, sx) = (x1 - x2, x3 - x2, x0 - x1 + x2 - x3);
    let (dy1, dy2, sy) = (y1 - y2, y3 - y2, y0 - y1 + y2 - y3);
    let det = dx1 * dy2 - dx2 * dy1;
    let (g, k) = ((sx * dy2 - dx2 * sy) / det, (dx1 * sy - sx * dy1) / det);
    [[(x1 - x0 + g * x1) / w, (x3 - x0 + k * x3) / h, x0], [(y1 - y0 + g * y1) / w, (y3 - y0 + k * y3) / h, y0], [g / w, k / h, 1.0]]
}

/// Ảnh gốc đã hết méo -> ảnh ra, chưa tính phần phóng cho khỏi hở viền. up: (xoay, dọc, ngang) của Upright.
fn forward(w: f64, h: f64, e: &Edit, up: [f64; 3]) -> M3 {
    let d = |d: Dial| e[d] as f64;
    let (v, hz, turn) = ((d(Vertical) + up[1]) / 100.0 * 0.22 * w, (d(Horizontal) + up[2]) / 100.0 * 0.22 * h, -(d(Rotate) + up[0]).to_radians());
    let p = quad(w, h, [(-v, 0.0), (w + v, -hz), (w, h + hz), (0.0, h)]);
    let (a, k) = (d(Aspect) / 100.0, d(Scale) / 100.0);
    let (ax, ay) = ((1.0 + a.max(0.0) * 0.5) * k, (1.0 + (-a).max(0.0) * 0.5) * k);
    let (sin, cos) = turn.sin_cos();
    let mid = [[1.0, 0.0, -w / 2.0], [0.0, 1.0, -h / 2.0], [0.0, 0.0, 1.0]];
    let spin = [[cos * ax, -sin * ay, w / 2.0 + d(ShiftX) / 100.0 * 0.25 * w], [sin * ax, cos * ay, h / 2.0 + d(ShiftY) / 100.0 * 0.25 * h], [0.0, 0.0, 1.0]];
    mul(&spin, &mul(&mid, &p))
}

/// Chỗ của một điểm ảnh ra trên ảnh gốc.
pub struct Bend {
    m: M3,
    k: f64, // độ méo ống kính
    w: f64,
    h: f64,
}

impl Bend {
    pub fn new(w: usize, h: usize, e: &Edit) -> Bend {
        let (w, h) = (w as f64, h as f64);
        let m = forward(w, h, e, [UpRotate, UpVertical, UpHorizontal].map(|d| e[d] as f64));
        let mut b = Bend { m: invert(&m), k: -e[Distort] as f64 / 400.0, w, h };
        let none = |l: &[Dial]| l.iter().all(|d| e[*d] == 0.0);
        let persp = !none(&[Vertical, Horizontal, UpVertical, UpHorizontal]);
        let turned_only = !persp && none(&[Distort, Aspect, ShiftX, ShiftY]) && e[Scale] == 100.0;
        if e[Constrain] != 0.0 || turned_only || b.k != 0.0 && !persp && none(&[Rotate, UpRotate]) {
            // phóng vừa đủ để không lộ chỗ trống
            let (mut lo, mut hi) = (1.0, 4.0);
            if !b.covers(1.0) {
                for _ in 0..22 {
                    let mid = (lo + hi) / 2.0;
                    if b.covers(mid) { hi = mid } else { lo = mid }
                }
                b.m = mul(&b.m, &[[1.0 / hi, 0.0, w / 2.0 * (1.0 - 1.0 / hi)], [0.0, 1.0 / hi, h / 2.0 * (1.0 - 1.0 / hi)], [0.0, 0.0, 1.0]]);
            }
        }
        b
    }

    pub fn source(&self, x: f64, y: f64) -> (f64, f64) {
        let (x, y) = at(&self.m, x, y);
        if self.k == 0.0 {
            return (x, y);
        }
        let (cx, cy) = (self.w / 2.0, self.h / 2.0);
        let r2 = (cx * cx + cy * cy).recip() * ((x - cx).powi(2) + (y - cy).powi(2));
        (cx + (x - cx) * (1.0 + self.k * r2), cy + (y - cy) * (1.0 + self.k * r2))
    }

    /// Khung ra, phóng `s` lần, có nằm trọn trong ảnh gốc không.
    fn covers(&self, s: f64) -> bool {
        let (w, h) = (self.w, self.h);
        (0..9).map(|i| i as f64 / 8.0).map(|t| (t * (w - 1.0), t * (h - 1.0))).flat_map(|(x, y)| [(x, 0.0), (x, h - 1.0), (0.0, y), (w - 1.0, y)]).all(|(x, y)| {
            let (x, y) = self.source((x - w / 2.0) / s + w / 2.0, (y - h / 2.0) / s + h / 2.0);
            x >= 0.0 && x <= w - 1.0 && y >= 0.0 && y <= h - 1.0
        })
    }
}

/// Uốn một ảnh (hay một vùng chọn) theo Lens và Transform.
pub fn bend(p: &Plane, e: &Edit, fill: f32) -> Plane {
    let b = Bend::new(p.w, p.h, e);
    let mut out = Plane::new(p.w, p.h, p.n, vec![0f32; p.v.len()]);
    each_row(&mut out.v, p.w * p.n, p.w * 24, |y, row| {
        for (x, q) in row.chunks_exact_mut(p.n).enumerate() {
            let (sx, sy) = b.source(x as f64, y as f64);
            for (c, v) in q.iter_mut().enumerate() {
                *v = peek(p, sx as f32, sy as f32, c, Some(fill));
            }
        }
    });
    out
}

// ------------------------------------------------------------ Upright
pub type Line = [f64; 4];

/// Các đoạn thẳng rõ nét trong ảnh: gom những điểm liền nhau có cùng hướng cạnh, rồi lấy trục dài của nhóm. part: bỏ đoạn ngắn hơn chừng này
/// cạnh dài. -> (đoạn, rộng, cao)
pub fn lines(p: &Plane, part: f64) -> (Vec<Line>, f64, f64) {
    let g = p.fit(1000).gray().blur(1.0);
    let (w, h) = (g.w, g.h);
    let (dx, dy) = g.slopes();
    let size: Vec<f32> = dx.v.iter().zip(&dy.v).map(|(a, b)| a.hypot(*b)).collect();
    let bar = percentile(&mut size.clone(), 80.0).max(0.12);
    let turn: Vec<f32> = dx.v.iter().zip(&dy.v).map(|(a, b)| b.atan2(*a)).collect();
    let mut order: Vec<usize> = (0..w * h).filter(|i| size[*i] > bar).collect();
    order.sort_by(|a, b| size[*b].total_cmp(&size[*a]));
    let mut used = vec![false; w * h];
    let mut out = vec![];
    let least = w.max(h) as f64 * part;
    for i in order {
        if used[i] {
            continue;
        }
        used[i] = true;
        let (mut group, mut at, mut sin, mut cos) = (vec![i], 0, turn[i].sin(), turn[i].cos());
        while at < group.len() {
            let (x, y) = (group[at] % w, group[at] / w);
            let way = sin.atan2(cos);
            for j in (y.max(1) - 1..(y + 2).min(h)).flat_map(|y| (x.max(1) - 1..(x + 2).min(w)).map(move |x| y * w + x)) {
                let off = (turn[j] - way + 9.424778).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
                if !used[j] && size[j] > bar && off.abs() < 0.39 {
                    used[j] = true;
                    group.push(j);
                    sin += turn[j].sin();
                    cos += turn[j].cos();
                }
            }
            at += 1;
        }
        if (group.len() as f64) < least {
            continue;
        }
        let (mut s, mut mx, mut my) = (0f64, 0f64, 0f64);
        for j in &group {
            let k = size[*j] as f64;
            (s, mx, my) = (s + k, mx + k * (j % w) as f64, my + k * (j / w) as f64);
        }
        (mx, my) = (mx / s, my / s);
        let (mut xx, mut xy, mut yy) = (0f64, 0f64, 0f64);
        for j in &group {
            let (k, x, y) = (size[*j] as f64, (j % w) as f64 - mx, (j / w) as f64 - my);
            (xx, xy, yy) = (xx + k * x * x, xy + k * x * y, yy + k * y * y);
        }
        let (c, d) = (0.5 * (2.0 * xy).atan2(xx - yy)).sin_cos();
        let (mut lo, mut hi, mut wide) = (0f64, 0f64, 0f64);
        for j in &group {
            let (x, y) = ((j % w) as f64 - mx, (j / w) as f64 - my);
            let t = x * d + y * c;
            (lo, hi, wide) = (lo.min(t), hi.max(t), wide.max((y * d - x * c).abs()));
        }
        // dài, mảnh thì mới là đường thẳng
        if hi - lo >= least && wide < 4.0 + 0.02 * (hi - lo) {
            out.push([mx + lo * d, my + lo * c, mx + hi * d, my + hi * c]);
        }
    }
    (out, w as f64, h as f64)
}

/// Độ lệch của các đường khỏi phương đứng / ngang sau phép m.
fn cost(l: &[Line], m: &M3, upright: bool) -> f64 {
    l.iter().map(|l| {
        let ((ax, ay), (bx, by)) = (at(m, l[0], l[1]), at(m, l[2], l[3]));
        let (x, y) = (bx - ax, by - ay);
        let off = if upright { x } else { y } / (x.hypot(y) + 1e-9);
        (l[2] - l[0]).hypot(l[3] - l[1]) * (off * off).min(0.012)
    }).sum()
}

/// Góc của một đường, 0..180 độ.
fn way(l: &Line) -> f64 {
    (l[3] - l[1]).atan2(l[2] - l[0]).to_degrees().rem_euclid(180.0)
}

/// Góc lệch trung vị (theo độ dài) của các đường gần đứng / gần ngang -> (góc, tổng độ dài).
fn lean<'a>(l: impl Iterator<Item = &'a Line>, upright: bool) -> Option<(f64, f64)> {
    let mut v: Vec<(f64, f64)> = l.map(|l| (if upright { way(l) - 90.0 } else { (way(l) + 90.0).rem_euclid(180.0) - 90.0 }, (l[2] - l[0]).hypot(l[3] - l[1]))).filter(|t| t.0.abs() < 7.0).collect();
    if v.len() < 2 {
        return None;
    }
    v.sort_by(|a, b| a.0.total_cmp(&b.0));
    let all: f64 = v.iter().map(|t| t.1).sum();
    let mut sum = 0.0;
    let mid = v.iter().find(|t| { sum += t.1; sum >= all / 2.0 })?.0;
    Some((mid, all))
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Up {
    Off,
    Auto,
    Guided,
    Level,
    Vertical,
    Full,
}

pub const UPS: [Up; 6] = [Up::Off, Up::Auto, Up::Guided, Up::Level, Up::Vertical, Up::Full];

/// Tự dựng thẳng: (xoay, dọc, ngang) cho ba thanh Up...
pub fn upright(p: &Plane, how: Up) -> [f32; 3] {
    let (l, w, h) = lines(p, 1.0 / 14.0);
    let plain = Edit::default();
    let tall: Vec<Line> = l.iter().copied().filter(|l| (way(l) - 90.0).abs() < 20.0).collect();
    let flat: Vec<Line> = l.iter().copied().filter(|l| way(l) < 20.0 || way(l) > 160.0).collect();
    // góc xoay: đường ngang, và đường dọc gần giữa ảnh (ít bị phối cảnh)
    let x = |l: &Line| (l[0] + l[2]) / 2.0 - w / 2.0;
    let mid: Vec<&Line> = tall.iter().filter(|l| x(l).abs() < w * 0.2).collect();
    let v = if mid.len() >= 2 {
        lean(mid.into_iter(), true)
    } else if tall.iter().any(|l| x(l) < -w * 0.15) && tall.iter().any(|l| x(l) > w * 0.15) {
        lean(tall.iter().filter(|l| x(l) < 0.0), true).zip(lean(tall.iter().filter(|l| x(l) >= 0.0), true)).map(|(a, b)| ((a.0 + b.0) / 2.0, a.1 + b.1))
    } else if how == Up::Level {
        lean(tall.iter(), true).map(|t| (t.0, t.1 * 0.5))
    } else {
        None
    };
    let turns: Vec<(f64, f64)> = lean(flat.iter(), false).into_iter().chain(v).collect();
    let turn = if turns.is_empty() { 0.0 } else { (turns.iter().map(|t| t.0 * t.1).sum::<f64>() / turns.iter().map(|t| t.1).sum::<f64>()).clamp(-10.0, 10.0) };
    let (mut v, mut hz) = (0.0, 0.0);
    let search = |l: &[Line], from: f64, to: f64, by: f64, weight: f64, m: &dyn Fn(f64) -> M3, upright: bool, first: f64| {
        let mut best = (cost(l, &m(first), upright) * (1.0 + weight * first.abs()), first);
        for i in 0..=((to - from) / by).round() as i32 {
            let v = from + i as f64 * by;
            let c = cost(l, &m(v), upright) * (1.0 + weight * v.abs());
            if c < best.0 {
                best = (c, v);
            }
        }
        best.1
    };
    // ảnh người, sân bãi có vài đoạn thẳng lẻ tẻ mỗi đoạn một hướng: phải đủ dài và thật sự cùng thẳng lại thì mới bẻ hình
    let long = |l: &[Line], side: f64| l.len() >= 2 && l.iter().map(|l| (l[2] - l[0]).hypot(l[3] - l[1])).sum::<f64>() > 1.2 * side;
    let better = |l: &[Line], old: M3, new: M3, upright: bool| cost(l, &new, upright) < 0.5 * cost(l, &old, upright);
    if how != Up::Level && long(&tall, h) {
        let m = |v: f64| forward(w, h, &plain, [turn, v, 0.0]);
        v = search(&tall, -60.0, 60.0, 2.0, 0.0005, &m, true, 0.0);
        v = search(&tall, v - 2.0, v + 2.0, 0.5, 0.0005, &m, true, v);
        v = if better(&tall, m(0.0), m(v), true) { v } else { 0.0 };
    }
    if how == Up::Full && long(&flat, w) {
        let m = |x: f64| forward(w, h, &plain, [turn, v, x]);
        hz = search(&flat, -40.0, 40.0, 2.0, 0.0008, &m, false, 0.0);
        hz = if better(&flat, m(0.0), m(hz), false) { hz } else { 0.0 };
    }
    if how == Up::Auto {
        v *= 0.7;
    }
    round(turn, v, hz)
}

fn round(turn: f64, v: f64, hz: f64) -> [f32; 3] {
    [(turn * 100.0).round() / 100.0, (v * 10.0).round() / 10.0, (hz * 10.0).round() / 10.0].map(|v| v as f32)
}

/// Guided: các đường người dùng kẻ (toạ độ 0..1 của ảnh w x h) phải thành đứng / ngang.
pub fn guided(l: &[[f32; 4]], w: f64, h: f64) -> [f32; 3] {
    let (tall, flat): (Vec<Line>, Vec<Line>) = l.iter().map(|l| [l[0] as f64 * w, l[1] as f64 * h, l[2] as f64 * w, l[3] as f64 * h]).partition(|l| (way(l) - 90.0).abs() < 45.0);
    let plain = Edit::default();
    let price = |[r, v, x]: [f64; 3]| {
        let m = forward(w, h, &plain, [r, v, x]);
        50.0 * (cost(&tall, &m, true) + cost(&flat, &m, false)) + 1e-6 * (v * v + x * x)
    };
    let range = |on: bool, n: i32, by: f64| -> Vec<f64> { if on { (-n..=n).map(|i| i as f64 * by).collect() } else { vec![0.0] } };
    let (uv, uh) = (tall.len() >= 2, flat.len() >= 2);
    let mut best = (price([0.0; 3]), [0.0; 3]);
    let mut round_trip = |from: [f64; 3], r: Vec<f64>, v: Vec<f64>, x: Vec<f64>| -> [f64; 3] {
        for r in r {
            for v in &v {
                for x in &x {
                    let t = [from[0] + r, from[1] + v, from[2] + x];
                    let c = price(t);
                    if c < best.0 {
                        best = (c, t);
                    }
                }
            }
        }
        best.1
    };
    let mut now = round_trip([0.0; 3], range(true, 15, 1.0), range(uv, 10, 8.0), range(uh, 10, 8.0));
    for (r, v) in [(0.5, 4.0), (0.2, 1.5), (0.05, 0.5)] {
        for _ in 0..4 {
            now = round_trip(now, range(true, 1, r), range(uv, 1, v), range(uh, 1, v));
        }
    }
    round(now[0], now[1], now[2])
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Lưới ô vuông bị nghiêng 4 độ rồi chụm lên trên: Upright phải trả lại gần đúng chừng đó.
    #[test]
    fn upright_undoes_a_tilt() {
        let grid = Plane::new(900, 600, 3, (0..900 * 600).flat_map(|i| [if i % 900 % 120 < 8 || i / 900 % 120 < 8 { 0.2 } else { 0.75 }; 3]).collect());
        let mut e = Edit::default();
        (e[UpRotate], e[UpVertical], e[Constrain]) = (-4.0, 20.0, 1.0);
        let [turn, v, _] = upright(&bend(&grid, &e, FILL), Up::Vertical);
        assert!((turn - 4.0).abs() < 0.4 && (v + 18.0).abs() < 5.0, "{turn} {v}");
        assert_eq!(upright(&grid, Up::Level), [0.0; 3]);
    }

    #[test]
    fn straightening_never_shows_the_edge() {
        let white = Plane::new(300, 200, 3, vec![1.0; 300 * 200 * 3]);
        let mut e = Edit::default();
        e[Rotate] = 7.0;
        assert!(bend(&white, &e, 0.0).v.iter().all(|v| *v > 0.99));
        (e[Rotate], e[Vertical]) = (0.0, -40.0);
        assert!(bend(&white, &e, 0.0).v.contains(&0.0), "không bật Constrain thì thấy chỗ trống");
        e[Constrain] = 1.0;
        assert!(bend(&white, &e, 0.0).v.iter().all(|v| *v > 0.99));
    }

    #[test]
    fn two_drawn_lines_become_upright() {
        let up = guided(&[[0.2, 0.0, 0.25, 1.0], [0.8, 0.0, 0.75, 1.0]], 900.0, 600.0);
        assert!(up[0].abs() < 0.3 && up[1].abs() > 10.0, "{up:?}");
    }
}
