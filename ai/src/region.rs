//! Các vùng chọn sẵn của Masking: chủ thể (người, không có người thì vật nổi bật ở giữa) và bầu trời. Cùng cách làm với autoedit/ai/segment.py
//! và autoedit/engine/automask.py. Da, răng nằm ở skin.rs.
use crate::{people, Net, Res};
use ces_core::{local::{morph, Map}, plane::{lab, percentile, Plane}};
use rayon::prelude::*;

const SIZE: usize = 320;
const MOST: usize = 6; // số lượt nhìn riêng cho từng nhóm người

/// Lọc dẫn hướng: mép của p bám theo mép trong ảnh dẫn i.
pub(crate) fn guided(i: &Plane, p: &Plane, r: usize, eps: f32) -> Plane {
    let plane = |v: Vec<f32>| Plane::new(i.w, i.h, 1, v);
    let mul = |a: &Plane, b: &Plane| plane(a.v.iter().zip(&b.v).map(|(a, b)| a * b).collect()).boxed(r);
    let ((mi, mp), (ip, ii)) = rayon::join(|| (i.boxed(r), p.boxed(r)), || (mul(i, p), mul(i, i)));
    let a: Vec<f32> = (0..i.v.len()).map(|k| (ip.v[k] - mi.v[k] * mp.v[k]) / (ii.v[k] - mi.v[k] * mi.v[k] + eps)).collect();
    let b: Vec<f32> = (0..i.v.len()).map(|k| mp.v[k] - a[k] * mi.v[k]).collect();
    let (a, b) = rayon::join(|| plane(a).boxed(r), || plane(b).boxed(r));
    plane((0..i.v.len()).map(|k| a.v[k] * i.v[k] + b.v[k]).collect())
}

/// Kéo mép vùng người về đúng mép trong ảnh, hai lượt.
fn refine(grey: &Plane, a: Plane) -> Plane {
    let r = ((a.long() as f64 / 700.0).round_ties_even() as usize).max(2);
    let mut one = guided(grey, &a, r, 1e-3);
    one.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
    let mut out = guided(grey, &one, (r / 2).max(1), 4e-4);
    out.v.iter_mut().for_each(|v| *v = ((*v - 0.5) * 1.35 + 0.5).clamp(0.0, 1.0));
    out
}

pub struct Cutter {
    person: Net,
    people: Net,
}

type Cell = [usize; 4]; // x0, y0, x1, y1

fn area(a: &Cell) -> usize {
    (a[2] - a[0]) * (a[3] - a[1])
}
fn union(a: &Cell, b: &Cell) -> Cell {
    [a[0].min(b[0]), a[1].min(b[1]), a[2].max(b[2]), a[3].max(b[3])]
}

impl Cutter {
    /// Nội dung các file ai/models/person.onnx, yolox_nano.onnx.
    pub fn new(person: Vec<u8>, people: Vec<u8>) -> Res<Cutter> {
        Ok(Cutter { person: Net::load(person)?, people: Net::load(people)? })
    }

    /// Nhìn một phần ảnh. -> độ chắc là người của từng điểm
    fn look(&self, part: &Plane) -> Res<Plane> {
        let s = part.stretch(SIZE, SIZE);
        let top = s.v.iter().copied().fold(1e-6, f32::max);
        let x = (0..3).flat_map(|c| { let (m, d) = ([0.485, 0.456, 0.406][c], [0.229, 0.224, 0.225][c]); s.v.iter().skip(c).step_by(3).map(move |v| (v / top - m) / d) }).collect();
        let mut d = self.person.run([1, 3, SIZE, SIZE], x, &["person"])?.remove(0);
        let (lo, hi) = d.iter().fold((f32::MAX, f32::MIN), |b, v| (b.0.min(*v), b.1.max(*v)));
        if hi - lo > 0.2 { d.iter_mut().for_each(|v| *v = (*v - lo) / (hi - lo)) }
        let mut p = Plane::new(SIZE, SIZE, 1, d).linear(part.w, part.h);
        p.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
        Ok(p)
    }

    /// Vùng người, ghép từ lượt nhìn cả ảnh và nhìn riêng từng nhóm người.
    fn all(&self, img: &Plane) -> Res<Plane> {
        let (w, h) = (img.w, img.h);
        let mut found: Vec<_> = people::detect(&self.people, img)?.into_iter().filter(|p| p.1 >= 0.4).map(|p| p.0).collect();
        found.sort_by(|a, b| a[0].total_cmp(&b[0]));
        let (mut cells, mut inside): (Vec<Cell>, _) = (vec![], vec![false; w * h]);
        for [x, y, bw, bh] in found {
            let at = |v: f32, n: usize| ((v * n as f32).max(0.0) as usize).min(n);
            let c = [at(x - bw * 0.15, w), at(y - bh * 0.08, h), at(x + bw * 1.15, w), at(y + bh * 1.05, h)];
            if c[2] < c[0] + 8 || c[3] < c[1] + 8 { continue }
            cells.push(c);
            for y in at(y, h)..at(y + bh, h) { inside[y * w + at(x, w)..y * w + at(x + bw, w)].fill(true) }
        }
        while cells.len() > MOST {
            // gộp cặp ít tốn chỗ nhất
            let (_, i, j) = (0..cells.len()).flat_map(|i| (0..i).map(move |j| (i, j))).map(|(i, j)| (area(&union(&cells[i], &cells[j])) as isize - (area(&cells[i]) + area(&cells[j])) as isize, i, j)).min().unwrap();
            let a = cells.remove(i);
            cells[j] = union(&cells[j], &a);
        }
        let whole = self.look(img)?;
        let near = Map { w, h, v: whole.v.iter().map(|v| (*v > 0.35) as u8).collect() };
        let near = square(&near, 4);
        let mut best = whole;
        for [x0, y0, x1, y1] in cells {
            let m = self.look(&img.cut(x0, y0, x1, y1))?;
            // mờ dần ở mép ô để không lộ đường nối; ngoài khung người thì chỉ nhận chỗ lượt cả ảnh cũng thấy là người
            let edge = |i: usize, n: usize| (i.min(n - 1 - i) as f32 / (n as f32 * 0.06).max(1.0) + 0.15).min(1.0);
            for y in 0..m.h {
                for x in 0..m.w {
                    let i = (y0 + y) * w + x0 + x;
                    if near[i] || inside[i] { best.v[i] = best.v[i].max(m.v[y * m.w + x] * edge(y, m.h) * edge(x, m.w)) }
                }
            }
        }
        Ok(best)
    }

    /// Chủ thể của ảnh. rgb: cạnh dài SKIN, chưa chỉnh.
    pub fn subject(&self, rgb: &Plane) -> Res<Map> {
        let m = self.all(rgb)?;
        if m.v.iter().filter(|v| **v > 0.5).count() as f32 <= 0.002 * m.v.len() as f32 {
            return Ok(bytes(centre(rgb)));
        }
        Ok(bytes(refine(&rgb.gray(), snap(rgb, &m))))
    }
}

fn bytes(p: Plane) -> Map {
    Map { w: p.w, h: p.h, v: p.v.iter().map(|v| (v.clamp(0.0, 1.0) * 255.0 + 0.5) as u8).collect() }
}

/// Nở vùng 0 / 1 theo hình vuông.
fn square(m: &Map, r: usize) -> Vec<bool> {
    let side = |v: &[u8], w: usize| -> Vec<u8> { v.chunks_exact(w).flat_map(|l| (0..w).map(move |x| *l[x.saturating_sub(r)..(x + r + 1).min(w)].iter().max().unwrap())).collect() };
    let turn = |v: &[u8], w: usize| -> Vec<u8> { let h = v.len() / w; (0..w).flat_map(|x| (0..h).map(move |y| (x, y))).map(|(x, y)| v[y * w + x]).collect() };
    let a = side(&m.v, m.w);
    turn(&side(&turn(&a, m.w), m.h), m.h).into_iter().map(|v| v > 0).collect()
}

/// Kéo mép vùng chọn về đúng mép người: trong dải quanh mép, điểm giống màu người thì thuộc người, giống màu nền thì thuộc nền; chỗ hai bên trùng
/// màu thì giữ kết quả của mô hình. (giải thích ở _snap trong segment.py)
fn snap(rgb: &Plane, a: &Plane) -> Plane {
    let (w, h) = (rgb.w, rgb.h);
    let r = ((rgb.long() as f64 / 230.0).round_ties_even() as usize).max(2);
    let solid = Map { w, h, v: a.v.iter().map(|v| (*v > 0.5) as u8).collect() };
    let (inner, outer) = (morph(&solid, r, false), morph(&solid, r, true));
    let plane = |v: Vec<f32>| Plane::new(w, h, 1, v).haze(r as f64 * 1.5);
    // màu trung bình (3), độ tản màu, phần chắc chắn quanh mỗi điểm
    let around = |sure: &(dyn Fn(usize) -> f32 + Sync)| -> Vec<Plane> {
        (0..5usize).into_par_iter().map(|c| plane((0..w * h).map(|i| { let q = &rgb.v[i * 3..][..3]; sure(i) * match c { 0..=2 => q[c], 3 => q.iter().map(|v| v * v).sum(), _ => 1.0 } }).collect())).collect()
    };
    let (f, b) = (around(&|i| inner.v[i] as f32), around(&|i| 1.0 - outer.v[i] as f32));
    let mean = |p: &[Plane], i: usize| { let n = p[4].v[i] + 1e-4; let m = [p[0].v[i] / n, p[1].v[i] / n, p[2].v[i] / n]; let v = (p[3].v[i] / n - m.iter().map(|v| v * v).sum::<f32>()).max(0.0); (m, v, n) };
    Plane::new(w, h, 1, (0..w * h).into_par_iter().map(|i| {
        if outer.v[i] == 0 || inner.v[i] > 0 {
            return solid.v[i] as f32;
        }
        let ((f, vf, nf), (b, vb, nb)) = (mean(&f, i), mean(&b, i));
        let q = &rgb.v[i * 3..][..3];
        let (mut gap, mut t) = (0.0, 0.0);
        for c in 0..3 { let d = f[c] - b[c]; gap += d * d; t += (q[c] - b[c]) * d }
        t /= gap + 1e-5; // 0: màu nền, 1: màu người
        let sure = (gap / (gap + 1.5 * (vf + vb) + 0.004) * (nf.min(nb) * 12.0).min(1.0) * 1.6 - 0.3).clamp(0.0, 1.0);
        (a.v[i] + (((t - 0.5) * 1.4 + 0.5).clamp(0.0, 1.0) - a.v[i]) * sure).clamp(0.0, 1.0)
    }).collect())
}

/// Vật nổi bật quanh giữa ảnh, cho ảnh không có người: màu nào hay gặp ở giữa hơn ở ngoài rìa thì thuộc về vật.
fn centre(rgb: &Plane) -> Plane {
    // shortcut: đếm màu theo ô 12 x 12 x 12 thay cho GrabCut của bản 1.x; vật trùng màu nền thì lẫn, khi đó người dùng tô thêm bằng cọ
    const N: usize = 12;
    let s = rgb.fit(640);
    let (w, h) = (s.w as f32, s.h as f32);
    let far: Vec<f32> = (0..s.w * s.h).map(|i| { let (x, y) = ((i % s.w) as f32, (i / s.w) as f32); ((x - w / 2.0) / (w * 0.32)).powi(2) + ((y - h * 0.55) / (h * 0.4)).powi(2) }).collect();
    let cell: Vec<usize> = s.v.chunks_exact(3).map(|q| q.iter().fold(0, |k, v| k * N + ((v.clamp(0.0, 1.0) * N as f32) as usize).min(N - 1))).collect();
    let mut m = Plane::new(s.w, s.h, 1, far.iter().map(|d| (1.0 - d * 0.6).clamp(0.0, 1.0)).collect());
    for _ in 0..4 {
        let (mut on, mut off) = (vec![0.5f32; N * N * N], vec![0.5f32; N * N * N]);
        for (c, v) in cell.iter().zip(&m.v) { on[*c] += v; off[*c] += 1.0 - v }
        let (a, b): (f32, f32) = (on.iter().sum(), off.iter().sum());
        m.v = cell.iter().zip(&far).map(|(c, d)| if *d >= 1.0 { 0.0 } else if *d < 0.15 { 1.0 } else { let (p, q) = (on[*c] / a, off[*c] / b); p / (p + q) }).collect();
        m = m.blur(2.0);
        m.v.iter_mut().for_each(|v| *v = ((*v - 0.5) * 3.0 + 0.5).clamp(0.0, 1.0));
    }
    guided(&s.gray(), &m, 4, 1e-3)
}

/// Bầu trời: vùng xanh trời hoặc sáng, ít chi tiết, nối liền với mép trên ảnh. rgb: cạnh dài SKIN.
pub fn sky(rgb: &Plane) -> Map {
    let s = rgb.fit(640);
    let (w, h, g) = (s.w, s.h, s.gray());
    let at = |x: isize, y: isize| g.v[ces_core::plane::mirror(y, h) * w + ces_core::plane::mirror(x, w)];
    // Laplacian cỡ 3 của OpenCV: 2 0 2 / 0 -8 0 / 2 0 2
    let tex = Plane::new(w, h, 1, (0..w * h).map(|i| { let (x, y) = ((i % w) as isize, (i / w) as isize); (2.0 * (at(x - 1, y - 1) + at(x + 1, y - 1) + at(x - 1, y + 1) + at(x + 1, y + 1)) - 8.0 * at(x, y)).abs() }).collect()).blur(3.0);
    let calm = percentile(&mut tex.v.clone(), 45.0) + 0.01;
    let like: Vec<bool> = (0..w * h).map(|i| {
        let q = &s.v[i * 3..][..3];
        let [l, a, b] = lab([q[0].clamp(0.0, 1.0), q[1].clamp(0.0, 1.0), q[2].clamp(0.0, 1.0)]);
        (b < -6.0 && l > 50.0 || l > 80.0 && a.hypot(b) < 15.0) && tex.v[i] < calm && ((i / w) as f32) < h as f32 * 0.7
    }).collect();
    let (id, cells) = crate::skin::blobs(&crate::skin::open(&like, w), w);
    // trời thật thường trải rộng ở mép trên
    let top = (h / 30).max(2) * w;
    let keep: Vec<bool> = std::iter::once(false).chain((1..=cells.len() as u32).map(|k| id[..top].iter().filter(|i| **i == k).count() as f32 > 0.08 * top as f32)).collect();
    let m = Plane::new(w, h, 1, id.iter().map(|i| keep[*i as usize] as u8 as f32).collect());
    bytes(guided(&g, &m, 6, 1e-3))
}
