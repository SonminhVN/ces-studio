//! Chỉnh riêng từng chỗ của ảnh: Masking, Spot Removal, Red Eye. Cùng cách tính với autoedit/engine/masking.py và devlocal.py.
//! Toạ độ là phần của chiều rộng, chiều cao (0..1) trên ảnh sau Lens và Transform, trước khi cắt khung.
use crate::mask::ces_mask;
use crate::photo::{render_in, Edit};
use crate::plane::{lab, Plane};
use crate::teeth::rgb;
use crate::shape::{self, Field, Own, Push, Shape, BRUSHES};
use crate::{each_row, lens};
use rayon::prelude::*;
use std::sync::Arc;

/// Phần chỉnh riêng từng chỗ của một ảnh.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Local {
    pub spots: Vec<Spot>,
    pub eyes: Vec<Eye>,
    pub masks: Vec<Mask>,
    pub shape: Shape,
    pub rubs: Vec<Rub>,
}

/// Một chấm Heal, Clone. r: bán kính theo cạnh dài; (sx, sy): chỗ lấy mẫu.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Spot {
    pub at: [f32; 2],
    pub from: [f32; 2],
    pub r: f32,
    pub heal: bool,
    pub feather: f32,
    pub opacity: f32,
}

/// Một nét cọ ở tab Retouch. keep: trả chỗ đó về lúc chưa retouch. Không thì tẩy vết: vá bằng phần ảnh cách đó `from`. r: bán kính theo
/// cạnh dài.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Rub {
    pub keep: bool,
    pub r: f32,
    pub feather: f32,
    pub from: [f32; 2],
    pub pts: Vec<[f32; 2]>,
}

/// Một mắt đỏ: tâm, hai bán kính.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Eye {
    pub at: [f32; 2],
    pub r: [f32; 2],
    pub pupil: f32,
    pub darken: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Kind { Linear, Radial, Light, Colour, Brush, Subject, Back, Skin, Teeth, Sky }
use Kind::*;

pub const KINDS: [Kind; 10] = [Linear, Radial, Light, Colour, Brush, Subject, Back, Skin, Teeth, Sky];

impl Kind {
    pub fn name(self) -> &'static str {
        ["Linear Gradient", "Radial Gradient", "Dải sáng", "Dải màu", "Brush", "Chủ thể", "Nền", "Da", "Răng", "Bầu trời"][self as usize]
    }
    /// Vùng do AI tìm. Chỉ nhớ tên loại, nên chép sang ảnh khác thì ảnh đó tự được nhận lại.
    pub fn ai(self) -> bool {
        self as u8 >= Subject as u8
    }
    /// Nền là phần còn lại của chủ thể nên dùng chung kết quả.
    pub fn source(self) -> Kind {
        if self == Back { Subject } else { self }
    }
}

/// Cách ghép một thành phần vào mask.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Join { #[default] Add, Sub, Cross }

/// Một thành phần của mask. q: Linear x0 y0 x1 y1; Radial cx cy rx ry góc feather; Light từ, đến, độ mềm; Colour a, b, độ rộng;
/// vùng AI: co nở mép, feather.
#[derive(Clone, Debug, PartialEq)]
pub struct Part {
    pub kind: Kind,
    pub join: Join,
    pub invert: bool,
    pub q: [f32; 6],
    pub strokes: Vec<Stroke>,
}

impl Part {
    pub fn new(kind: Kind) -> Part {
        let q = match kind { Light => [50.0, 100.0, 50.0, 0.0, 0.0, 0.0], Radial => [0.5, 0.5, 0.2, 0.2, 0.0, 50.0], Colour => [0.0, 0.0, 50.0, 0.0, 0.0, 0.0], _ => [0.0; 6] };
        Part { kind, join: Join::Add, invert: false, q, strokes: vec![] }
    }
}

/// Một nét cọ. size: bán kính theo cạnh dài.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Stroke {
    pub size: f32,
    pub feather: f32,
    pub flow: f32,
    pub density: f32,
    pub erase: bool,
    pub pts: Vec<[f32; 2]>,
}

/// Các thanh chỉnh riêng cho vùng, theo thứ tự trong Mask::adj.
#[derive(Clone, Copy, PartialEq)]
pub enum Adj { Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Temp, Tint, Hue, Saturation, Texture, Clarity, Dehaze, Sharpness, Noise, TintHue, TintSat }
pub const ADJ: usize = 17;

#[derive(Clone, Debug, PartialEq)]
pub struct Mask {
    pub name: String,
    pub on: bool,
    pub invert: bool,
    pub amount: f32,
    pub parts: Vec<Part>,
    pub adj: [f32; ADJ],
}

impl Mask {
    pub fn new(name: String, part: Part) -> Mask {
        Mask { name, on: true, invert: false, amount: 100.0, parts: vec![part], adj: [0.0; ADJ] }
    }
    fn acts(&self) -> bool {
        self.on && self.amount > 0.0 && self.adj[..Adj::TintHue as usize].iter().any(|v| *v != 0.0) || self.on && self.adj[Adj::TintSat as usize] != 0.0
    }
}

// ------------------------------------------------------------ ghi thành dãy số
struct Read<'a>(&'a [f32]);
const NONE: f32 = 1000.0; // Own: thanh này theo mức chung

impl<'a> Read<'a> {
    fn some(&mut self, n: usize) -> Option<&'a [f32]> {
        let v = self.0.get(..n)?;
        self.0 = &self.0[n..];
        v.iter().all(|v| v.is_finite()).then_some(v)
    }
    fn one(&mut self) -> Option<f32> {
        self.some(1).map(|v| v[0])
    }
    fn many<T>(&mut self, f: impl Fn(&mut Self) -> Option<T>) -> Option<Vec<T>> {
        let n = self.one()? as usize;
        if n > self.0.len() { return None; } // số lượng hỏng: không cấp vùng nhớ theo nó
        (0..n).map(|_| f(self)).collect()
    }
    fn fix<const N: usize>(&mut self) -> Option<[f32; N]> {
        self.some(N)?.try_into().ok()
    }
}

impl Local {
    pub fn pack(&self, v: &mut Vec<f32>) {
        if *self == Local::default() {
            return;
        }
        v.push(self.spots.len() as f32);
        for s in &self.spots {
            v.extend([s.at[0], s.at[1], s.from[0], s.from[1], s.r, s.heal as u8 as f32, s.feather, s.opacity]);
        }
        v.push(self.eyes.len() as f32);
        for e in &self.eyes {
            v.extend([e.at[0], e.at[1], e.r[0], e.r[1], e.pupil, e.darken]);
        }
        v.push(self.masks.len() as f32);
        for m in &self.masks {
            v.push(m.name.chars().count() as f32);
            v.extend(m.name.chars().map(|c| c as u32 as f32));
            v.extend([m.on as u8 as f32, m.invert as u8 as f32, m.amount]);
            v.extend(m.adj);
            v.push(m.parts.len() as f32);
            for p in &m.parts {
                v.extend([p.kind as u8 as f32, p.join as u8 as f32, p.invert as u8 as f32]);
                v.extend(p.q);
                v.push(p.strokes.len() as f32);
                for s in &p.strokes {
                    v.extend([s.size, s.feather, s.flow, s.density, s.erase as u8 as f32, s.pts.len() as f32]);
                    v.extend(s.pts.iter().flatten());
                }
            }
        }
        v.extend(self.shape.all);
        v.push(self.shape.own.len() as f32);
        for o in &self.shape.own {
            v.extend(o.at.into_iter().chain(o.v.map(|v| v.unwrap_or(NONE))));
        }
        v.push(self.shape.push.len() as f32);
        for s in &self.shape.push {
            v.extend([s.how as u8 as f32, s.r, s.k, s.pts.len() as f32]);
            v.extend(s.pts.iter().flatten());
        }
        v.push(self.rubs.len() as f32);
        for s in &self.rubs {
            v.extend([s.keep as u8 as f32, s.r, s.feather, s.from[0], s.from[1], s.pts.len() as f32]);
            v.extend(s.pts.iter().flatten());
        }
    }

    pub fn unpack(v: &[f32]) -> Option<Local> {
        if v.is_empty() {
            return Some(Local::default());
        }
        let mut r = Read(v);
        let spots = r.many(|r| r.fix().map(|[x, y, sx, sy, r, heal, feather, opacity]| Spot { at: [x, y], from: [sx, sy], r, heal: heal > 0.0, feather, opacity }))?;
        let eyes = r.many(|r| r.fix().map(|[x, y, rx, ry, pupil, darken]| Eye { at: [x, y], r: [rx, ry], pupil, darken }))?;
        let masks = r.many(|r| {
            let name = r.many(|r| char::from_u32(r.one()? as u32))?.into_iter().collect();
            let [on, invert, amount] = r.fix()?;
            let adj = r.fix()?;
            let parts = r.many(|r| {
                let [kind, join, invert] = r.fix()?;
                let q = r.fix()?;
                let strokes = r.many(|r| {
                    let [size, feather, flow, density, erase] = r.fix()?;
                    Some(Stroke { size, feather, flow, density, erase: erase > 0.0, pts: r.many(|r| r.fix())? })
                })?;
                Some(Part { kind: *KINDS.get(kind as usize)?, join: *[Join::Add, Join::Sub, Join::Cross].get(join as usize)?, invert: invert > 0.0, q, strokes })
            })?;
            Some(Mask { name, on: on > 0.0, invert: invert > 0.0, amount, parts, adj })
        })?;
        let all = r.fix()?;
        let own = r.many(|r| Some(Own { at: r.fix()?, v: r.fix()?.map(|v: f32| (v != NONE).then_some(v)) }))?;
        let push = r.many(|r| { let [how, rad, k] = r.fix()?; Some(Push { how: *BRUSHES.get(how as usize)?, r: rad, k, pts: r.many(|r| r.fix())? }) })?;
        // thiết lập ghi từ bản 2.2 trở về trước hết ở đây
        let rubs = if r.0.is_empty() { vec![] } else { r.many(|r| { let [keep, rad, feather, x, y] = r.fix()?; Some(Rub { keep: keep > 0.0, r: rad, feather, from: [x, y], pts: r.many(|r| r.fix())? }) })? };
        Some(Local { spots, eyes, masks, shape: Shape { all, own, push }, rubs })
    }

    /// Các vùng AI mà ảnh này cần.
    pub fn needs(&self) -> Vec<Kind> {
        let mut all: Vec<Kind> = self.masks.iter().filter(|m| m.on).flat_map(|m| &m.parts).filter(|p| p.kind.ai()).map(|p| p.kind.source()).collect();
        all.sort_by_key(|k| *k as u8);
        all.dedup();
        all
    }
}

// ------------------------------------------------------------ vùng chọn
/// Vùng AI đã tìm trên ảnh gốc, 0..255.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Map {
    pub w: usize,
    pub h: usize,
    pub v: Vec<u8>,
}

/// Nơi lấy vùng AI cho một thành phần ở cỡ w x h. None: AI chưa tìm xong.
pub type Find<'a> = &'a (dyn Fn(&Part, usize, usize) -> Option<Arc<Plane>> + 'a);

fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Nở (up) hay co vùng theo hình tròn bán kính r.
pub fn morph(m: &Map, r: usize, up: bool) -> Map {
    let (w, h) = (m.w, m.h);
    let mix = |a: u8, b: u8| if up { a.max(b) } else { a.min(b) };
    let wide: Vec<usize> = (0..=r).map(|dy| (r as f32 * (1.0 - (dy * dy) as f32 / (r * r).max(1) as f32).sqrt()).round_ties_even() as usize).collect();
    let mut line = m.v.clone(); // lớn nhất trong khoảng -k..k của mỗi dòng
    let mut out = vec![if up { 0 } else { 255 }; w * h];
    for k in 0..=r {
        if k > 0 {
            line.par_chunks_exact_mut(w).zip(m.v.par_chunks_exact(w)).for_each(|(o, s)| {
                for x in 0..w {
                    let a = if x >= k { s[x - k] } else { o[x] };
                    let b = if x + k < w { s[x + k] } else { o[x] };
                    o[x] = mix(o[x], mix(a, b));
                }
            });
        }
        let rows: Vec<isize> = (0..=r).filter(|dy| wide[*dy] == k).flat_map(|dy| [dy as isize, -(dy as isize)]).collect();
        out.par_chunks_exact_mut(w).enumerate().for_each(|(y, o)| {
            for dy in rows.iter().map(|d| y as isize + d).filter(|y| *y >= 0 && *y < h as isize) {
                o.iter_mut().zip(&line[dy as usize * w..][..w]).for_each(|(o, v)| *o = mix(*o, *v));
            }
        });
    }
    Map { w, h, v: out }
}

/// Vùng AI theo thông số của thành phần, uốn theo hình học đang chỉnh, ở cỡ đang dựng.
pub fn fitted(m: &Map, part: &Part, e: &Edit, field: Option<&Field>, w: usize, h: usize) -> Plane {
    let long = m.w.max(m.h) as f32;
    let mut m = Map { v: if part.kind == Back { m.v.iter().map(|v| 255 - v).collect() } else { m.v.clone() }, ..*m };
    let [shift, feather, ..] = part.q;
    if shift != 0.0 {
        m = morph(&m, ((shift.abs() / 100.0 * long * 0.015).round_ties_even() as usize).max(1), shift > 0.0);
    }
    let mut p = Plane::new(m.w, m.h, 1, m.v.iter().map(|v| *v as f32 / 255.0).collect());
    if feather > 0.0 {
        p = p.haze((feather / 100.0 * long * 0.02).max(0.5) as f64);
    }
    if let Some(f) = field { p = shape::warp(&p, f) }
    if lens::bends(e) {
        p = lens::bend(&p, e, 0.0);
    }
    p.linear(w, h)
}

/// Bình phương khoảng cách từ điểm tới đoạn thẳng.
fn far([px, py]: [f32; 2], [ax, ay]: [f32; 2], [bx, by]: [f32; 2]) -> f32 {
    let (dx, dy) = (bx - ax, by - ay);
    let t = (((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy).max(1e-9)).clamp(0.0, 1.0);
    (px - ax - t * dx).powi(2) + (py - ay - t * dy).powi(2)
}

/// Vệt cọ đi qua các điểm trên ảnh w x h: (góc trên trái, độ phủ 0..1). size: bán kính theo cạnh dài. None: nằm ngoài ảnh.
fn trail(all: &[[f32; 2]], size: f32, feather: f32, w: usize, h: usize) -> Option<([usize; 2], Plane)> {
    let rad = (size * w.max(h) as f32).max(1.0);
    let mut pts: Vec<[f32; 2]> = vec![];
    for (i, [x, y]) in all.iter().enumerate() {
        let q = [x * w as f32, y * h as f32];
        if i + 1 == all.len() || pts.last().is_none_or(|l| (l[0] - q[0]).hypot(l[1] - q[1]) > rad / 8.0) { pts.push(q) }
    }
    let sigma = if feather > 0.0 { (rad * feather / 100.0 * 0.6).max(0.5) } else { 0.0 };
    let pad = rad + sigma * 4.0 + 2.0;
    let side = |k: usize, n: usize| { let v = pts.iter().map(|p| p[k]); ((v.clone().fold(f32::MAX, f32::min) - pad).max(0.0) as usize, ((v.fold(f32::MIN, f32::max) + pad).max(0.0) as usize + 1).min(n)) };
    let ((x0, x1), (y0, y1)) = (side(0, w), side(1, h));
    if x1 <= x0 || y1 <= y0 {
        return None;
    }
    let (bw, bh) = (x1 - x0, y1 - y0);
    let mut near = vec![f32::MAX; bw * bh];
    near.par_chunks_exact_mut(bw).enumerate().for_each(|(y, row)| {
        let py = (y0 + y) as f32;
        for i in 0..pts.len() {
            let (a, b) = (pts[i.saturating_sub(1)], pts[i]);
            if py < a[1].min(b[1]) - rad - 1.0 || py > a[1].max(b[1]) + rad + 1.0 { continue; }
            let from = ((a[0].min(b[0]) - rad - 1.0).max(x0 as f32) as usize - x0).min(bw);
            let to = ((a[0].max(b[0]) + rad + 2.0).max(x0 as f32) as usize - x0).min(bw);
            (from..to).for_each(|x| row[x] = row[x].min(far([(x0 + x) as f32, py], a, b)));
        }
    });
    let l = Plane::new(bw, bh, 1, near.into_iter().map(|d| (rad + 0.5 - d.sqrt()).clamp(0.0, 1.0)).collect());
    Some(([x0, y0], if sigma > 0.0 { l.haze(sigma as f64) } else { l }))
}

/// Các nét cọ, vẽ ở cỡ nhỏ (nét cọ mềm nên không thấy khác) rồi phóng lên.
fn brush(strokes: &[Stroke], w: usize, h: usize) -> Plane {
    let s = (1024.0 / w.max(h) as f32).min(1.0);
    let (sw, sh) = (((w as f32 * s) as usize).max(1), ((h as f32 * s) as usize).max(1));
    let mut m = Plane::new(sw, sh, 1, vec![0f32; sw * sh]);
    for st in strokes {
        let Some(([x0, y0], l)) = trail(&st.pts, st.size, st.feather, sw, sh) else { continue };
        let flow = st.flow / 100.0 * st.density / 100.0;
        for (row, line) in l.v.chunks_exact(l.w).zip(m.v[y0 * sw..].chunks_mut(sw)) {
            for (k, o) in row.iter().zip(&mut line[x0..x0 + l.w]) {
                *o = if st.erase { *o * (1.0 - k * flow) } else { *o + (1.0 - *o) * k * flow };
            }
        }
    }
    m.linear(w, h)
}

/// Công thức của một thành phần cho ces_mask. None: cọ, vùng AI.
fn numbers(p: &Part, w: usize, h: usize) -> Option<(i32, [f32; 8])> {
    let (w, h, q) = (w as f32, h as f32, p.q);
    Some(match p.kind {
        Linear => {
            let (x0, y0) = (q[0] * w, q[1] * h);
            let (dx, dy) = (q[2] * w - x0, q[3] * h - y0);
            (0, [x0, y0, dx, dy, 1.0 / (dx * dx + dy * dy + 1e-6), 0.0, 0.0, 0.0])
        }
        Radial => {
            let (sin, cos) = q[4].to_radians().sin_cos();
            let soft = (q[5] / 100.0).max(0.01);
            (1, [q[0] * w, q[1] * h, cos, sin, 1.0 / (q[2] * w).max(1.0), 1.0 / (q[3] * h).max(1.0), 1.0 - soft, 1.0 / soft])
        }
        Light => (2, [q[0] / 100.0, q[1] / 100.0, (q[2] / 100.0 * 0.25).max(0.005), 0.0, 0.0, 0.0, 0.0, 0.0]),
        Colour => { let tol = 6.0 + q[2] / 100.0 * 40.0; (3, [q[0], q[1], tol * 0.6, 1.0 / (tol * 0.4), 0.0, 0.0, 0.0, 0.0]) }
        _ => return None,
    })
}

/// Vùng của một mask, 0..1. rgb: ảnh sau chỉnh màu, để chọn theo dải màu, dải sáng. None: vùng AI chưa có.
pub fn raster(m: &Mask, rgb: &Plane, find: Find) -> Option<Plane> {
    let (w, h) = (rgb.w, rgb.h);
    let mut out = Plane::new(w, h, 1, vec![0f32; w * h]);
    for (i, p) in m.parts.iter().enumerate() {
        let formula = numbers(p, w, h);
        let given = match (formula, p.kind) { (Some(_), _) => None, (_, Brush) => Some(Arc::new(brush(&p.strokes, w, h))), _ => Some(find(p, w, h)?) };
        let (kind, q) = formula.unwrap_or((4, [0.0; 8]));
        let (from, wide) = given.as_ref().map_or((rgb.v.as_ptr(), w * 12), |g| (g.v.as_ptr(), w * 4));
        let join = if i == 0 { 0 } else { p.join as i32 + 1 };
        // SAFETY: out và from đều đủ h dòng, mỗi dòng w (hay w x 3) số; q có 8 số
        unsafe { ces_mask(out.v.as_mut_ptr(), (w * 4) as isize, from, wide as isize, w, h, kind, q.as_ptr(), join, (p.invert != (i == 0 && p.join == Join::Sub)) as i32) };
    }
    if m.invert { out.v.iter_mut().for_each(|v| *v = 1.0 - *v) }
    Some(out)
}

// ------------------------------------------------------------ chỉnh trong vùng
/// Làm mờ ảnh màu.
fn soft(p: &Plane, sigma: f64) -> Plane {
    let c: Vec<Plane> = (0..3).into_par_iter().map(|c| Plane::new(p.w, p.h, 1, p.v.iter().skip(c).step_by(3).copied().collect()).blur(sigma)).collect();
    Plane::new(p.w, p.h, 3, (0..p.w * p.h).flat_map(|i| [c[0].v[i], c[1].v[i], c[2].v[i]]).collect())
}

/// Làm mượt giữ cạnh (bilateralFilter của OpenCV): điểm quanh đó càng khác màu càng ít góp phần.
fn calm(p: &Plane, colour: f32, space: f32) -> Plane {
    let r = ((space * 1.5).round_ties_even() as isize).max(1);
    let (w, h) = (p.w, p.h);
    let near: Vec<(isize, isize, f32)> = (-r..=r).flat_map(|y| (-r..=r).map(move |x| (x, y))).filter(|(x, y)| x * x + y * y <= r * r).map(|(x, y)| (x, y, -0.5 * (x * x + y * y) as f32 / (space * space))).collect();
    let k = -0.5 / (colour * colour);
    let mut out = vec![0f32; p.v.len()];
    each_row(&mut out, w * 3, w * 3 * near.len(), |y, row| {
        for (x, o) in row.chunks_exact_mut(3).enumerate() {
            let c = &p.v[(y * w + x) * 3..][..3];
            let (mut sum, mut n) = ([0f32; 3], 0f32);
            for (dx, dy, s) in &near {
                let q = &p.v[(crate::plane::mirror(y as isize + dy, h) * w + crate::plane::mirror(x as isize + dx, w)) * 3..][..3];
                let d = (q[0] - c[0]).abs() + (q[1] - c[1]).abs() + (q[2] - c[2]).abs();
                let g = (s + d * d * k).exp();
                (0..3).for_each(|i| sum[i] += q[i] * g);
                n += g;
            }
            (0..3).for_each(|i| o[i] = sum[i] / n);
        }
    });
    Plane::new(w, h, 3, out)
}

/// Ảnh sau khi áp các thanh chỉnh riêng (cả ảnh); trộn bằng mask ở ngoài. scale: cỡ ảnh này so với ảnh gốc.
fn adjust(p: &Plane, m: &Mask, scale: f32) -> Plane {
    use Adj::*;
    let k = m.amount / 100.0;
    let a = |i: Adj| m.adj[i as usize] * k;
    let mut e = Edit { exposure: a(Exposure), contrast: a(Contrast), highlights: a(Highlights), shadows: a(Shadows), whites: a(Whites), blacks: a(Blacks), temp: a(Temp), tint: a(Tint), texture: a(Texture), clarity: a(Clarity), saturation: a(Saturation), ..Default::default() };
    e[crate::more::Dial::Dehaze] = a(Dehaze);
    let mut out = Plane { v: render_in(p.v.clone(), p.w, p.h, &e, 1.0), ..*p };
    let (hue, cs, ch) = (a(Hue), a(TintSat), m.adj[TintHue as usize].to_radians());
    if hue != 0.0 || cs != 0.0 {
        let (sin, cos) = (hue / 3.0).to_radians().sin_cos();
        let (da, db) = (cs / 4.0 * ch.cos(), cs / 4.0 * ch.sin());
        each_row(&mut out.v, p.w * 3, p.w * 60, |_, row| {
            for q in row.chunks_exact_mut(3) {
                let [l, a, b] = lab([q[0], q[1], q[2]].map(|v| v.clamp(0.0, 1.0)));
                q.copy_from_slice(&rgb([l, a * cos - b * sin + da, a * sin + b * cos + db]));
            }
        });
    }
    let (sharp, noise) = (a(Sharpness), a(Noise));
    if sharp > 0.0 {
        let s = soft(&out, (scale as f64).max(0.6));
        out.v.par_iter_mut().zip(&s.v).for_each(|(v, s)| *v = (*v + sharp / 100.0 * 1.2 * (*v - s)).clamp(0.0, 1.0));
    } else if sharp < 0.0 {
        out = soft(&out, (-sharp / 100.0 * 4.0 * scale.max(0.2)).max(0.5) as f64);
    }
    if noise > 0.0 {
        out = calm(&out, noise / 100.0 * 0.12, (3.0 * scale).max(1.0));
    }
    out
}

/// Áp các mask lên ảnh đã chỉnh màu.
pub fn masks(p: &mut Plane, all: &[Mask], scale: f32, find: Find) {
    let on: Vec<&Mask> = all.iter().filter(|m| m.acts()).collect();
    let base = (on.len() > 1).then(|| p.clone()); // mọi mask đều chọn theo ảnh lúc chưa có mask nào
    let (w, h) = (p.w, p.h);
    for m in on {
        let Some(area) = raster(m, base.as_ref().unwrap_or(p), find) else { continue };
        let mut b = [w, h, 0, 0];
        for y in (0..h).step_by(4) {
            for x in (0..w).step_by(4).filter(|x| area.v[y * w + x] > 1e-3) {
                b = [b[0].min(x), b[1].min(y), b[2].max(x), b[3].max(y)];
            }
        }
        if b[2] < b[0] || b[3] < b[1] {
            continue;
        }
        let pad = (w.max(h) as f32 * 0.04) as usize; // lề cho Clarity, Dehaze (dùng bản mờ diện rộng)
        let mut b = [b[0].saturating_sub(pad), b[1].saturating_sub(pad), (b[2] + 4 + pad).min(w), (b[3] + 4 + pad).min(h)];
        if (b[2] - b[0]) * (b[3] - b[1]) * 4 > 3 * w * h {
            b = [0, 0, w, h];
        }
        let [x0, y0, x1, y1] = b;
        let new = adjust(&p.cut(x0, y0, x1, y1), m, scale);
        p.v.par_chunks_exact_mut(w * 3).skip(y0).zip(new.v.par_chunks_exact(new.w * 3)).zip(area.v.par_chunks_exact(w).skip(y0)).for_each(|((o, n), a)| {
            for ((o, n), a) in o[x0 * 3..x1 * 3].chunks_exact_mut(3).zip(n.chunks_exact(3)).zip(&a[x0..x1]) {
                (0..3).for_each(|c| o[c] = (o[c] + (n[c] - o[c]) * a).clamp(0.0, 1.0));
            }
        });
    }
}

// ------------------------------------------------------------ Spot Removal, Red Eye
/// Hình tròn mép mềm trong ô size x size.
fn disc(size: usize, feather: f32) -> Vec<f32> {
    let (r, f) = (size as f32 / 2.0, (feather / 100.0).max(0.02));
    (0..size * size).map(|i| 1.0 - step(1.0 - f, 1.0, ((i % size) as f32 - r + 0.5).hypot((i / size) as f32 - r + 0.5) / r.max(1.0))).collect()
}

/// Tự chọn chỗ lấy mẫu cho một chấm: chỗ nào quanh đó có vành giống vành của vết nhất.
pub fn source(p: &Plane, x: f32, y: f32, r: f32) -> [f32; 2] {
    let s = p.fit(800);
    let (w, h) = (s.w as isize, s.h as isize);
    let r = ((r * s.long() as f32) as isize).max(2);
    let (cx, cy) = ((x * w as f32) as isize, (y * h as f32) as isize);
    let (n, inner, outer) = (4 * r as usize, disc(2 * r as usize, 1.0), disc(4 * r as usize, 30.0));
    let ring: Vec<f32> = (0..n * n).map(|i| {
        let (x, y) = ((i % n) as isize - r, (i / n) as isize - r);
        let hole = if (0..2 * r).contains(&x) && (0..2 * r).contains(&y) { inner[(y * 2 * r + x) as usize] } else { 0.0 };
        (outer[i] - hole).clamp(0.0, 1.0)
    }).collect();
    let patch = |x: isize, y: isize| { let (x, y) = (x - 2 * r, y - 2 * r); (x >= 0 && y >= 0 && x + 4 * r <= w && y + 4 * r <= h).then(|| s.cut(x as usize, y as usize, (x + 4 * r) as usize, (y + 4 * r) as usize)) };
    let own = patch(cx, cy);
    let mut best = (f32::MAX, [(cx + 3 * r).clamp(0, w - 1), cy]);
    for far in [2.4f32, 3.2, 4.2] {
        for a in (0..360).step_by(30) {
            let (sin, cos) = (a as f32).to_radians().sin_cos();
            let at = [(cx as f32 + cos * far * r as f32) as isize, (cy as f32 + sin * far * r as f32) as isize];
            let Some(q) = patch(at[0], at[1]) else { continue };
            let off = match &own {
                Some(o) => q.v.chunks_exact(3).zip(o.v.chunks_exact(3)).zip(&ring).map(|((a, b), k)| ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2)) * k).sum(),
                None => { let m = q.v.iter().sum::<f32>() / q.v.len() as f32; q.v.iter().map(|v| (v - m).powi(2)).sum() }
            };
            if off < best.0 { best = (off, at) }
        }
    }
    [best.1[0] as f32 / w as f32, best.1[1] as f32 / h as f32]
}

/// Heal, Clone từng chấm theo thứ tự đã đặt.
pub fn heal(p: &mut Plane, spots: &[Spot]) {
    let (w, h, long) = (p.w as isize, p.h as isize, p.long() as f32);
    for s in spots {
        let r = ((s.r * long).round_ties_even() as isize).max(1);
        let size = 2 * r + 1;
        let corner = |[x, y]: [f32; 2]| [(x * w as f32).round_ties_even() as isize - r, (y * h as f32).round_ties_even() as isize - r];
        let ([dx, dy], [sx, sy]) = (corner(s.at), corner(s.from));
        let (x0, y0) = (0.max(-dx).max(-sx), 0.max(-dy).max(-sy));
        let (x1, y1) = (size.min(w - dx).min(w - sx), size.min(h - dy).min(h - sy));
        if x1 <= x0 || y1 <= y0 {
            continue;
        }
        let part = |x: isize, y: isize| p.cut((x + x0) as usize, (y + y0) as usize, (x + x1) as usize, (y + y1) as usize);
        let (dst, mut src) = (part(dx, dy), part(sx, sy));
        if s.heal {
            let sigma = (r as f64 / 3.0).max(1.0);
            let (a, b) = (soft(&dst, sigma), soft(&src, sigma));
            src.v.iter_mut().zip(a.v.iter().zip(&b.v)).for_each(|(v, (a, b))| *v += a - b);
        }
        let (a, top) = (disc(size as usize, s.feather), if p.v.iter().step_by(97).any(|v| *v > 1.0) { 2.0 } else { 1.0 });
        for y in y0..y1 {
            for x in x0..x1 {
                let k = a[(y * size + x) as usize] * s.opacity / 100.0;
                let from = ((y - y0) * (x1 - x0) + x - x0) as usize * 3;
                let o = &mut p.v[((dy + y) * w + dx + x) as usize * 3..][..3];
                (0..3).for_each(|c| o[c] = o[c] * (1.0 - k) + src.v[from + c].clamp(0.0, top) * k);
            }
        }
    }
}

/// Chỗ lấy mẫu cho một nét tẩy vết: dời đi bao nhiêu thì phần ảnh quanh nét giống nhau nhất, mà không lấy lại chính vết đang tẩy.
pub fn away(p: &Plane, pts: &[[f32; 2]], r: f32) -> [f32; 2] {
    let (w, h) = (p.w as isize, p.h as isize);
    let rad = (r * p.long() as f32).max(2.0);
    let whole = |k: f32| -> Vec<bool> {
        let mut m = vec![false; p.w * p.h];
        if let Some(([x0, y0], t)) = trail(pts, k * rad / p.long() as f32, 0.0, p.w, p.h) {
            t.v.iter().enumerate().filter(|t| *t.1 > 0.5).for_each(|(i, _)| m[(y0 + i / t.w) * p.w + x0 + i % t.w] = true);
        }
        m
    };
    let (inner, near, outer) = (whole(1.0), whole(1.25), whole(1.8));
    let some = |f: &dyn Fn(usize) -> bool| -> Vec<isize> { let v: Vec<isize> = (0..p.w * p.h).filter(|i| f(*i)).map(|i| i as isize).collect(); v.iter().step_by(v.len().div_ceil(400).max(1)).copied().collect() };
    let (inside, ring) = (some(&|i| inner[i]), some(&|i| outer[i] && !near[i]));
    let at = |i: isize| -> [f32; 3] { p.v[i as usize * 3..][..3].try_into().unwrap() };
    let mean = |v: &mut dyn Iterator<Item = [f32; 3]>| { let (s, n) = v.fold(([0f32; 3], 0f32), |(s, n), q| (std::array::from_fn(|c| s[c] + q[c]), n + 1.0)); s.map(|v| v / n.max(1.0)) };
    let gap = |a: [f32; 3], b: [f32; 3]| (0..3).map(|c| (a[c] - b[c]).powi(2)).sum::<f32>();
    let mut best = (f32::MAX, [(rad * 3.0) / w as f32, 0.0]);
    for k in [2.4f32, 3.0, 3.8, 5.0, 6.5] {
        for a in 0..24 {
            let (sin, cos) = (a as f32 * 15.0).to_radians().sin_cos();
            let (dx, dy) = ((cos * k * rad).round() as isize, (sin * k * rad).round() as isize);
            let to = |i: &isize| { let (x, y) = (i % w + dx, i / w + dy); ((0..w).contains(&x) && (0..h).contains(&y) && !near[(y * w + x) as usize]).then_some(y * w + x) };
            let (Some(from), around) = (inside.iter().map(to).collect::<Option<Vec<_>>>(), ring.iter().filter_map(|i| Some((*i, to(i)?))).collect::<Vec<_>>()) else { continue };
            if around.len() * 2 < ring.len() || around.is_empty() { continue }
            let edge = around.iter().map(|(i, j)| gap(at(*i), at(*j))).sum::<f32>() / around.len() as f32;
            // chỗ lấy mẫu phải lành: phần giữa không khác hẳn phần viền của chính nó
            let own = mean(&mut around.iter().map(|(_, j)| at(*j)));
            let rough = from.iter().map(|j| gap(at(*j), own)).sum::<f32>() / from.len().max(1) as f32;
            let off = (edge + 0.5 * rough) * (1.0 + 0.03 * k);
            if off < best.0 { best = (off, [dx as f32 / w as f32, dy as f32 / h as f32]) }
        }
    }
    best.1
}

/// Các nét cọ Retouch, theo thứ tự đã vẽ. plain: ảnh lúc chưa retouch, cùng cỡ; cần khi có nét keep.
pub fn rub(p: &mut Plane, plain: Option<&Plane>, all: &[Rub]) {
    for s in all {
        let Some(([x0, y0], a)) = trail(&s.pts, s.r, s.feather, p.w, p.h) else { continue };
        let new = if !s.keep {
            patched(p, [x0, y0], &a, s.from)
        } else if let Some(q) = plain {
            q.cut(x0, y0, x0 + a.w, y0 + a.h)
        } else {
            continue;
        };
        let w = p.w * 3;
        p.v.par_chunks_exact_mut(w).skip(y0).zip(new.v.par_chunks_exact(a.w * 3)).zip(a.v.par_chunks_exact(a.w)).for_each(|((o, n), a)| {
            for ((o, n), a) in o[x0 * 3..].chunks_exact_mut(3).zip(n.chunks_exact(3)).zip(a) {
                (0..3).for_each(|c| o[c] += (n[c] - o[c]) * a);
            }
        });
    }
}

/// Phần ảnh dưới vệt cọ `a` sau khi vá: vân lấy ở cách đó `from`, còn sáng tối và màu nối êm từ viền của chỗ được vá.
fn patched(p: &Plane, [x0, y0]: [usize; 2], a: &Plane, from: [f32; 2]) -> Plane {
    let (dx, dy) = ((from[0] * p.w as f32).round() as isize, (from[1] * p.h as f32).round() as isize);
    let own = p.cut(x0, y0, x0 + a.w, y0 + a.h);
    let mut new = Plane::new(a.w, a.h, 3, (0..a.w * a.h).flat_map(|i| {
        let j = crate::plane::mirror((y0 + i / a.w) as isize + dy, p.h) * p.w + crate::plane::mirror((x0 + i % a.w) as isize + dx, p.w);
        [p.v[j * 3], p.v[j * 3 + 1], p.v[j * 3 + 2]]
    }).collect());
    let hole: Vec<bool> = a.v.iter().map(|v| *v > 0.02).collect();
    // phần lệch ở viền, làm mịn trước khi nối vào giữa để vân da ở viền không kéo thành sọc
    let sigma = (a.w.min(a.h) as f64 / 40.0).clamp(0.6, 6.0);
    let k = Plane::new(a.w, a.h, 1, hole.iter().map(|h| !h as u8 as f32).collect());
    let part = Plane { v: own.v.iter().zip(&new.v).enumerate().map(|(i, (o, n))| (o - n) * k.v[i / 3]).collect(), ..own };
    let (part, k) = (soft(&part, sigma), k.blur(sigma));
    let edge = Plane { v: part.v.iter().enumerate().map(|(i, v)| v / k.v[i / 3].max(1e-4)).collect(), ..part };
    let fill = crate::retouch::membrane(&edge, &hole);
    let top = if own.v.iter().any(|v| *v > 1.0) { 2.0 } else { 1.0 };
    new.v.iter_mut().zip(&fill.v).for_each(|(v, f)| *v = (*v + f).clamp(0.0, top));
    new
}

/// Khử mắt đỏ.
pub fn unred(p: &mut Plane, eyes: &[Eye]) {
    let (w, h) = (p.w as f32, p.h as f32);
    for e in eyes {
        let (rx, ry, cx, cy) = ((e.r[0] * w).max(2.0), (e.r[1] * h).max(2.0), e.at[0] * w, e.at[1] * h);
        let side = |c: f32, r: f32, n: f32| ((c - r * 1.2).max(0.0) as usize, (c + r * 1.2 + 1.0).clamp(0.0, n) as usize);
        let ((x0, x1), (y0, y1)) = (side(cx, rx, w), side(cy, ry, h));
        let k = 0.7 + e.pupil / 100.0 * 0.6;
        for y in y0..y1 {
            for x in x0..x1 {
                let q = &mut p.v[(y * p.w + x) * 3..][..3];
                let inside = 1.0 - step(0.75, 1.0, ((x as f32 - cx) / (rx * k)).hypot((y as f32 - cy) / (ry * k)));
                let rest = (q[1] + q[2]) / 2.0;
                let m = if q[0] > 0.12 { inside * step(1.25, 1.8, q[0] / (rest + 0.02)) } else { 0.0 };
                let grey = rest * (1.0 - e.darken / 100.0 * 0.6);
                q.iter_mut().for_each(|v| *v = *v * (1.0 - m) + grey * m);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn all() -> Local {
        let mut brush = Part::new(Brush);
        brush.strokes.push(Stroke { size: 0.05, feather: 60.0, flow: 100.0, density: 80.0, erase: false, pts: vec![[0.2, 0.3], [0.6, 0.5]] });
        let mut m = Mask::new("Chủ thể 1".into(), Part::new(Subject));
        m.parts.push(Part { join: Join::Sub, ..brush });
        m.parts.push(Part { join: Join::Cross, invert: true, ..Part::new(Radial) });
        m.adj[Adj::Exposure as usize] = 0.5;
        Local { spots: vec![Spot { at: [0.5, 0.5], from: [0.6, 0.5], r: 0.02, heal: true, feather: 50.0, opacity: 100.0 }], eyes: vec![Eye { at: [0.1, 0.2], r: [0.01, 0.02], pupil: 50.0, darken: 50.0 }], masks: vec![m],
            shape: Shape { all: std::array::from_fn(|i| i as f32), own: vec![Own { at: [0.3, 0.4], v: std::array::from_fn(|i| (i == 2).then_some(-20.0)) }], push: vec![Push { how: BRUSHES[2], r: 0.05, k: 50.0, pts: vec![[0.1, 0.1]] }] },
            rubs: vec![Rub { keep: true, r: 0.02, feather: 40.0, from: [0.1, 0.0], pts: vec![[0.4, 0.4], [0.5, 0.4]] }] }
    }

    #[test]
    fn survives_packing() {
        let a = all();
        let mut v = vec![];
        a.pack(&mut v);
        assert_eq!(Local::unpack(&v), Some(a.clone()));
        assert_eq!((1..v.len()).filter(|n| Local::unpack(&v[..*n]).is_some()).count(), 1); // bị cắt dở thì bỏ cả, không đọc sai; trừ chỗ bản 2.2 dừng, lúc chưa có cọ tẩy
        let e = Edit { local: a.clone(), exposure: 1.0, ..Default::default() };
        assert_eq!(Edit::unpack(&e.pack()), Some(e));
        assert_eq!(a.needs(), [Subject]);
    }

    #[test]
    fn a_mask_changes_only_its_area() {
        let grey = Plane::new(300, 200, 3, vec![0.4; 300 * 200 * 3]);
        let none: Find = &|_, _, _| None;
        let mut p = grey.clone();
        let mut m = Mask::new("a".into(), Part { q: [0.5, 0.5, 0.2, 0.2, 0.0, 20.0], ..Part::new(Radial) });
        m.adj[Adj::Exposure as usize] = 1.0;
        masks(&mut p, &[m.clone()], 1.0, none);
        assert!(p.v[(100 * 300 + 150) * 3] > 0.5 && p.v[0] == 0.4);
        // vùng AI chưa tìm xong: không đổi gì
        let mut p = grey.clone();
        m.parts[0].kind = Subject;
        masks(&mut p, &[m], 1.0, none);
        assert!(p.v == grey.v);
    }

    #[test]
    fn a_spot_is_healed_from_nearby() {
        let mut p = Plane::new(400, 300, 3, (0..400 * 300).flat_map(|i| [0.3 + (i % 400) as f32 / 1000.0; 3]).collect());
        let clean = p.clone();
        for y in 145..155 { for x in 195..205 { p.v[(y * 400 + x) * 3..][..3].fill(0.0) } }
        let r = 0.03;
        let s = Spot { at: [0.5, 0.5], from: source(&p, 0.5, 0.5, r), r, heal: false, feather: 30.0, opacity: 100.0 };
        heal(&mut p, &[s]);
        let i = (150 * 400 + 200) * 3;
        assert!((p.v[i] - clean.v[i]).abs() < 0.05, "{} {}", p.v[i], clean.v[i]);
    }

    /// Tấm da giả: chuyển sáng dần, có vân.
    fn skin() -> Plane {
        Plane::new(400, 300, 3, (0..400 * 300).flat_map(|i| { let (x, y) = (i % 400, i / 400); let v = 0.45 + x as f32 / 2000.0 + if (x * 7 + y * 13) % 5 == 0 { 0.02 } else { 0.0 }; [v, v * 0.8, v * 0.7] }).collect())
    }

    #[test]
    fn a_stroke_wipes_a_scar_or_brings_the_skin_back() {
        let clean = skin();
        let mut scarred = clean.clone();
        for x in 150..250 { for y in 147..153 { scarred.v[(y * 400 + x) * 3..][..3].copy_from_slice(&[0.3, 0.1, 0.1]) } }
        let pts = vec![[0.36, 0.5], [0.64, 0.5]];
        let from = away(&scarred, &pts, 0.02);
        let mut p = scarred.clone();
        rub(&mut p, None, &[Rub { keep: false, r: 0.02, feather: 30.0, from, pts: pts.clone() }]);
        let worst = (150..250).flat_map(|x| (147..153).map(move |y| (y * 400 + x) * 3)).map(|i| (p.v[i] - clean.v[i]).abs()).fold(0f32, f32::max);
        assert!(worst < 0.04, "{worst} {from:?}");
        assert!(p.v[..120 * 400 * 3] == scarred.v[..120 * 400 * 3], "ngoài nét thì không đổi");
        // trả về gốc: nét sau đè lên nét trước, chỉ ở chỗ đã tô
        let blur = Plane { v: vec![0.5; clean.v.len()], ..clean };
        let mut p = blur.clone();
        rub(&mut p, Some(&clean), &[Rub { keep: true, r: 0.02, feather: 30.0, from: [0.0; 2], pts }]);
        assert!((p.v[(150 * 400 + 200) * 3] - clean.v[(150 * 400 + 200) * 3]).abs() < 0.01 && p.v[0] == 0.5);
        // nét vắt qua mép ảnh, nét nằm hẳn ngoài: không được hỏng
        rub(&mut p, Some(&clean), &[Rub { keep: false, r: 0.1, feather: 0.0, from: [-0.3, 0.2], pts: vec![[0.0, 0.0], [1.0, 1.0]] }, Rub { keep: true, r: 0.01, pts: vec![[3.0, 3.0]], ..Default::default() }]);
        assert!(p.v.iter().all(|v| v.is_finite()));
    }

    #[test]
    fn grows_and_shrinks() {
        let mut m = Map { w: 40, h: 40, v: vec![0; 1600] };
        m.v[20 * 40 + 20] = 255;
        let big = morph(&m, 5, true);
        assert!(big.v[20 * 40 + 25] == 255 && big.v[25 * 40 + 20] == 255 && big.v[20 * 40 + 26] == 0 && big.v[25 * 40 + 25] == 0);
        assert_eq!(morph(&big, 5, false).v, m.v);
    }
}
