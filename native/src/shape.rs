//! Nắn dáng: gọn mặt, thon eo, tay, chân... và nắn tay bằng cọ. Cùng cách tính với autoedit/engine/bodyshape.py; lý do của từng số nằm ở đó.
//!
//! Mọi toạ độ và độ dịch tính theo cạnh dài của ảnh gốc, trước Lens và Transform, nên xem cỡ nào, xuất cỡ nào cũng như nhau. Trường D(p) nói
//! điểm p của ảnh ra lấy màu ở p + D(p) của ảnh vào.
use crate::plane::Plane;
use rayon::prelude::*;
use std::sync::{Arc, Mutex};

pub type Pt = [f32; 2];

const GRID: usize = 256; // cạnh dài lưới của các thanh
const FINE: usize = 640; // của cọ, mắt, mũi
const TILE: usize = 128; // cạnh ô lưới riêng quanh một khuôn mặt nhỏ
const STRAIGHT: f32 = 150.0;
const ROUNDS: usize = 110;
const SEEN: f32 = 0.5; // độ thấy rõ tối thiểu của một khớp
pub const DIALS: usize = 13;

/// (tên, thuộc khuôn mặt, độ co giãn khi kéo hết)
pub const SLIDERS: [(&str, bool, f32); DIALS] = [
    ("Gọn mặt", true, 0.16), ("Thon cằm", true, 0.20), ("Dài cằm", true, 0.14), ("Mắt to", true, 0.18), ("Thon mũi", true, 0.22), ("Đầu nhỏ", true, 0.12),
    ("Gọn cả người", false, 0.10), ("Thon eo", false, 0.18), ("Gọn hông", false, 0.14), ("Rộng vai", false, 0.12), ("Thon tay", false, 0.22), ("Thon chân", false, 0.18), ("Dài chân", false, 0.10),
];
const FACE: usize = 0;
const CHIN: usize = 2;
const EYES: usize = 3;
const NOSE: usize = 4;
const HEAD: usize = 5;
const SLIM: usize = 6;
const WAIST: usize = 7;
const HIPS: usize = 8;
const SHOULDERS: usize = 9;
const ARMS: usize = 10;
const LEGS: usize = 11;

// các khớp của mô hình dáng người
pub const EARS: [usize; 2] = [7, 8];
pub const SHO: [usize; 2] = [11, 12];
pub const HIP: [usize; 2] = [23, 24];
const ANK: [usize; 2] = [27, 28];
/// Xương tay rồi xương chân, theo thứ tự trong Person::half.
pub const BONES: [[usize; 2]; 8] = [[11, 13], [13, 15], [12, 14], [14, 16], [23, 25], [25, 27], [24, 26], [26, 28]];
/// Các mốc dọc thân: 0 là vai, 1 là hông.
pub const T_AT: [f32; 9] = [-0.15, 0.025, 0.2, 0.375, 0.55, 0.725, 0.9, 1.075, 1.25];

/// Số đo của một người. at: khung, theo tỉ lệ ảnh; còn lại theo cạnh dài.
#[derive(Clone, Debug, PartialEq)]
pub struct Person {
    pub at: [f32; 4],
    pub pts: Vec<Pt>,
    pub seen: Vec<f32>,
    pub half: [f32; 8],
    pub torso: [[f32; 9]; 2],
    pub face: Vec<Pt>, // 478 mốc, rỗng: không thấy mặt
}

impl Person {
    fn mid(&self, two: [usize; 2]) -> Pt {
        half(self.pts[two[0]], self.pts[two[1]])
    }
    /// Điểm nhận ra một người khi mở lại ảnh: giữa hai vai.
    pub fn middle(&self) -> Pt {
        self.mid(SHO)
    }
}

/// Mọi người trong một ảnh. map: lưới thưa, 0 là nền, i + 1 là người thứ i. lines: các đoạn thẳng dài của nền.
#[derive(Clone, Debug, PartialEq)]
pub struct Body {
    pub size: Pt,
    pub people: Vec<Person>,
    pub w: usize,
    pub h: usize,
    pub map: Vec<u8>,
    pub lines: Vec<[f32; 4]>,
}

impl Body {
    /// Ghi thành file: số lượng số thực, các số thực, rồi bản đồ người.
    pub fn bytes(&self) -> Vec<u8> {
        let mut v = vec![self.size[0], self.size[1], self.w as f32, self.h as f32, self.people.len() as f32];
        for p in &self.people {
            v.extend(p.at.iter().chain(p.pts.iter().flatten()).chain(&p.seen).chain(&p.half).chain(p.torso.iter().flatten()));
            v.push(p.face.len() as f32);
            v.extend(p.face.iter().flatten());
        }
        v.extend(self.lines.iter().flatten());
        (v.len() as u32).to_le_bytes().into_iter().chain(v.iter().flat_map(|v| v.to_le_bytes())).chain(self.map.iter().copied()).collect()
    }

    pub fn read(d: &[u8]) -> Option<Body> {
        let n = u32::from_le_bytes(d.get(..4)?.try_into().ok()?) as usize;
        let v: Vec<f32> = d.get(4..4 + n.checked_mul(4)?)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let map = d[4 + n * 4..].to_vec();
        let mut at = 0;
        let mut some = |n: usize| { let s = v.get(at..at + n); at += n; s };
        let pts = |v: &[f32]| v.chunks_exact(2).map(|p| [p[0], p[1]]).collect::<Vec<Pt>>();
        let &[sw, sh, w, h, count] = some(5)? else { return None };
        let people = (0..count as usize).map(|_| {
            let (at, p, seen, half, torso) = (some(4)?.try_into().ok()?, pts(some(66)?), some(33)?.to_vec(), some(8)?.try_into().ok()?, some(18)?);
            let torso = [torso[..9].try_into().ok()?, torso[9..].try_into().ok()?];
            let n = *some(1)?.first()? as usize;
            Some(Person { at, pts: p, seen, half, torso, face: pts(some(n * 2)?) })
        }).collect::<Option<Vec<_>>>()?;
        let lines = v[at..].chunks_exact(4).map(|l| [l[0], l[1], l[2], l[3]]).collect();
        let (w, h) = (w as usize, h as usize);
        (map.len() == w * h && people.iter().all(|p| p.face.is_empty() || p.face.len() == 478)).then_some(Body { size: [sw, sh], people, w, h, map, lines })
    }
}

/// Cỡ lưới thưa của ảnh.
pub fn grid(size: Pt) -> (usize, usize) {
    cells(size, GRID)
}

fn cells(size: Pt, side: usize) -> (usize, usize) {
    let n = |v: f32| ((v * side as f32).round_ties_even() as usize).max(2);
    (n(size[0]), n(size[1]))
}

// ------------------------------------------------------------ thiết lập
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Brush { #[default] Push, Shrink, Grow, Restore }
pub const BRUSHES: [Brush; 4] = [Brush::Push, Brush::Shrink, Brush::Grow, Brush::Restore];

/// Một nét nắn tay. k: độ mạnh 0..100.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Push {
    pub how: Brush,
    pub r: f32,
    pub k: f32,
    pub pts: Vec<Pt>,
}

/// Mức riêng của một người, người đó đứng ở `at`. None: theo mức chung.
#[derive(Clone, Debug, PartialEq)]
pub struct Own {
    pub at: Pt,
    pub v: [Option<f32>; DIALS],
}

/// all: mức chung cho mọi người. Chép sang ảnh khác thì chỉ mang phần này, hai phần kia gắn với chỗ đứng trong ảnh.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Shape {
    pub all: [f32; DIALS],
    pub own: Vec<Own>,
    pub push: Vec<Push>,
}

impl Shape {
    pub fn on(&self) -> bool {
        self.needs() || !self.push.is_empty()
    }
    /// Có thanh nào cần AI nhận dáng người không (cọ thì không cần).
    pub fn needs(&self) -> bool {
        self.all.iter().any(|v| *v != 0.0) || self.own.iter().any(|o| o.v.iter().flatten().any(|v| *v != 0.0))
    }
}

/// Người gần điểm này nhất. None: điểm đó xa mọi người.
pub fn nearest(b: &Body, at: Pt) -> Option<usize> {
    let far = |p: &Person| { let m = p.middle(); (at[0] - m[0]).hypot(at[1] - m[1]) };
    let best = (0..b.people.len()).filter(|i| { let p = &b.people[*i]; far(p) < 0.6 * (p.at[2] * b.size[0]).max(p.at[3] * b.size[1]) }).min_by(|i, j| far(&b.people[*i]).total_cmp(&far(&b.people[*j])));
    best
}

/// Mức các thanh của từng người: mức chung, người nào chỉnh riêng thì lấy mức riêng.
pub fn values(b: &Body, s: &Shape) -> Vec<[f32; DIALS]> {
    let mut out = vec![s.all; b.people.len()];
    for o in &s.own {
        if let Some(i) = nearest(b, o.at) {
            out[i].iter_mut().zip(&o.v).for_each(|(v, n)| if let Some(n) = n { *v = *n });
        }
    }
    out
}

// ------------------------------------------------------------ trường dịch chuyển của từng thanh
fn half(a: Pt, b: Pt) -> Pt {
    [(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0]
}
fn sub(a: Pt, b: Pt) -> Pt {
    [a[0] - b[0], a[1] - b[1]]
}
fn long(a: Pt) -> f32 {
    a[0].hypot(a[1])
}
/// a + b * k
fn go(a: Pt, b: Pt, k: f32) -> Pt {
    [a[0] + b[0] * k, a[1] + b[1] * k]
}

fn ease(x: f32) -> f32 {
    let x = x.clamp(0.0, 1.0);
    x * x * (3.0 - 2.0 * x)
}
fn bump(t: f32, at: f32, wide: f32) -> f32 {
    (-((t - at) / wide).powi(2)).exp()
}
/// 1 trong cơ thể, giảm mượt về 0 ở reach.
fn fade(s: f32, reach: f32) -> f32 {
    1.0 - ease((s - 1.0) / (reach - 1.0))
}

/// Trục a -> b: hướng, hướng vuông góc, độ dài.
fn axis(a: Pt, b: Pt) -> (Pt, Pt, f32) {
    let v = sub(b, a);
    let n = long(v).max(1e-6);
    let v = [v[0] / n, v[1] / n];
    (v, [-v[1], v[0]], n)
}

fn interp(x: f32, xs: &[f32], ys: &[f32]) -> f32 {
    let k = xs.partition_point(|v| *v <= x);
    if k == 0 { ys[0] } else if k == xs.len() { ys[k - 1] } else { ys[k - 1] + (ys[k] - ys[k - 1]) * (x - xs[k - 1]) / (xs[k] - xs[k - 1]).max(1e-9) }
}

/// Bóp ngang quanh trục a-b. half(t, bên), along(t): bề ngang, độ mạnh dọc trục. -> (độ dịch, trọng số)
fn taper(p: Pt, a: Pt, b: Pt, half: impl Fn(f32, f32) -> f32, along: impl Fn(f32) -> f32, reach: f32) -> (Pt, f32) {
    let (v, n, size) = axis(a, b);
    let q = sub(p, a);
    let (t, d) = ((q[0] * v[0] + q[1] * v[1]) / size, q[0] * n[0] + q[1] * n[1]);
    let w = along(t) * fade(d.abs() / half(t, d), reach);
    ([w * d * n[0], w * d * n[1]], w)
}

/// Phóng, thu quanh một điểm. about: điểm đứng yên.
fn swell(p: Pt, center: Pt, r: f32, about: Pt, reach: f32) -> Pt {
    let f = fade(long(sub(p, center)) / r, reach);
    [f * (p[0] - about[0]), f * (p[1] - about[1])]
}

/// Tay hoặc chân: chỗ hai đoạn gặp nhau thì chia phần, không cộng dồn.
fn limbs(p: Pt, who: &Person, bones: std::ops::Range<usize>) -> Pt {
    let (mut sum, mut n) = ([0.0; 2], 1e-6);
    for i in bones {
        let [a, b] = BONES[i];
        if who.seen[a].min(who.seen[b]) < SEEN { continue }
        let (u, w) = taper(p, who.pts[a], who.pts[b], |_, _| who.half[i], |t| ease((t + 0.12) / 0.3) * ease((1.12 - t) / 0.3), 2.6);
        (sum, n) = (go(sum, u, 1.0), n + w);
    }
    let n = n.max(1.0);
    [sum[0] / n, sum[1] / n]
}

fn torso(p: Pt, who: &Person, along: impl Fn(f32) -> f32) -> Pt {
    taper(p, who.mid(SHO), who.mid(HIP), |t, d| interp(t, &T_AT, &who.torso[if d > 0.0 { 0 } else { 1 }]), along, 2.6).0
}

type Move<'a> = Box<dyn Fn(Pt) -> Pt + Sync + 'a>;

/// Trường của một thanh cho một người, ở mức kéo hết. None: ảnh không thấy phần cơ thể đó.
fn basis<'a>(key: usize, who: &'a Person, size: Pt, alone: bool) -> Option<Move<'a>> {
    let k = SLIDERS[key].2;
    let lm = &who.face;
    let by = move |f: Move<'a>| -> Option<Move<'a>> { Some(Box::new(move |p| { let u = f(p); [u[0] * k, u[1] * k] })) };
    match key {
        HEAD if !lm.is_empty() => {
            let (chin, top) = (lm[152], lm[10]);
            let up = sub(top, chin);
            let (c, about, r) = (go(half(chin, top), up, 0.12), go(chin, up, -0.12), 0.72 * long(up));
            by(Box::new(move |p| swell(p, c, r, about, 1.9)))
        }
        HEAD => {
            let (ears, neck) = (who.mid(EARS), who.mid(SHO));
            let up = sub(ears, neck);
            by(Box::new(move |p| swell(p, go(ears, up, 0.15), 0.75 * long(up), go(neck, up, 0.35), 1.9)))
        }
        FACE..=NOSE if lm.is_empty() => None,
        FACE..=NOSE => by(face(key, lm)),
        WAIST => by(Box::new(|p| torso(p, who, |t| bump(t, 0.66, 0.26)))),
        HIPS => by(Box::new(|p| torso(p, who, |t| bump(t, 1.06, 0.2)))),
        SHOULDERS => by(Box::new(|p| { let u = torso(p, who, |t| bump(t, 0.02, 0.16)); [-u[0], -u[1]] })),
        ARMS | LEGS => {
            let b = if key == ARMS { 0..4 } else { 4..8 };
            b.clone().any(|i| who.seen[BONES[i][0]].min(who.seen[BONES[i][1]]) >= SEEN).then_some(())?;
            by(Box::new(move |p| limbs(p, who, b.clone())))
        }
        SLIM => by(Box::new(|p| {
            [torso(p, who, |t| ease((t + 0.1) / 0.3) * ease((1.35 - t) / 0.3)), limbs(p, who, 0..4), limbs(p, who, 4..8)].into_iter().reduce(|a, b| if long(b) > long(a) { b } else { a }).unwrap()
        })),
        _ => longer(k, who, size, alone),
    }
}

/// Viền mặt: từ tai này qua cằm tới tai kia.
const RIM: [usize; 21] = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454];

fn face<'a>(key: usize, lm: &'a [Pt]) -> Move<'a> {
    let (brow, chin) = (lm[168], lm[152]);
    let (v, n, size) = axis(brow, chin);
    match key {
        EYES => Box::new(move |p| {
            [(468, 33, 133), (473, 263, 362)].into_iter().fold([0.0; 2], |u, (iris, a, b)| go(u, swell(p, lm[iris], 0.62 * long(sub(lm[a], lm[b])), lm[iris], 1.8), -1.0))
        }),
        NOSE => {
            let wide = (0.5 * long(sub(lm[98], lm[327]))).max(1e-6);
            Box::new(move |p| taper(p, lm[6], lm[2], |_, _| wide, |t| ease((t - 0.15) / 0.6) * ease((1.45 - t) / 0.35), 1.9).0)
        }
        // kéo cằm dọc theo mặt, từ miệng trở xuống
        CHIN => Box::new(move |p| {
            let q = sub(p, brow);
            let (t, d) = ((q[0] * v[0] + q[1] * v[1]) / size, q[0] * n[0] + q[1] * n[1]);
            let w = -0.5 * size * ease((t - 0.62) / 0.38) * ease((1.5 - t) / 0.45) * fade(d.abs() / (0.42 * size), 2.2);
            [w * v[0], w * v[1]]
        }),
        _ => {
            let side = |s: f32| -> (Vec<f32>, Vec<f32>) {
                let mut all: Vec<(f32, f32)> = RIM.iter().map(|i| sub(lm[*i], brow)).map(|q| ((q[0] * v[0] + q[1] * v[1]) / size, q[0] * n[0] + q[1] * n[1])).filter(|q| q.1 * s > 0.0).map(|q| (q.0, q.1.abs())).collect();
                all.sort_by(|a, b| a.0.total_cmp(&b.0));
                if all.is_empty() { all.push((0.0, 0.0)) } // mặt quay ngang hẳn: một bên không có viền
                all.into_iter().unzip()
            };
            let (l, r) = (side(1.0), side(-1.0));
            Box::new(move |p| {
                let wide = |t: f32, d: f32| { let s = if d > 0.0 { &l } else { &r }; interp(t, &s.0, &s.1).max(0.22 * size) };
                taper(p, brow, chin, wide, |t| if key == FACE { ease((t + 0.1) / 0.5) * ease((1.5 - t) / 0.5) } else { bump(t, 0.92, 0.3) }, 2.0).0
            })
        }
    }
}

/// Kéo dài phần từ hông xuống cổ chân. Bên nào của ảnh còn nhiều chỗ hơn (dưới chân hay trên đầu) thì dời về bên đó.
fn longer(k: f32, who: &Person, size: Pt, alone: bool) -> Option<Move<'_>> {
    let seen = |two: [usize; 2]| who.seen[two[0]].max(who.seen[two[1]]);
    if seen(ANK).min(seen(HIP)) < SEEN { return None }
    let feet: Vec<Pt> = ANK.iter().filter(|i| who.seen[**i] >= SEEN).map(|i| who.pts[*i]).collect();
    let foot = half(feet[0], feet[feet.len() - 1]);
    let hip = who.mid(HIP);
    let (v, n, leg) = axis(hip, foot);
    if v[1] < 0.6 || leg < 0.05 { return None } // đang nằm, nhào lộn
    let [x, y, w, h] = [who.at[0] * size[0], who.at[1] * size[1], who.at[2] * size[0], who.at[3] * size[1]];
    let shift = k * leg;
    let (below, above) = (size[1] - (y + h), y);
    Some(Box::new(move |p| {
        let t = (p[0] - hip[0]) * v[0] + (p[1] - hip[1]) * v[1];
        let d = ((p[0] - (x + w / 2.0)) * n[0] + (p[1] - hip[1]) * n[1]).abs();
        let mut s = if below >= above || below > 4.0 * shift {
            -(t / leg).clamp(0.0, 1.0) * (1.0 - ease((t - leg - 0.12 * leg) / below.max(1e-3).max(3.0 * shift))) // bàn chân dời theo cổ chân, không kéo dãn
        } else {
            (1.0 - (t / leg).clamp(0.0, 1.0)) * (1.0 - ease((y - hip[1] - t) / above.max(3.0 * shift)))
        };
        if !alone { s *= fade(d / (0.55 * w).max(0.12 * leg), 2.4) } // có người khác trong ảnh: chỉ kéo quanh người này
        [s * shift * v[0], s * shift * v[1]]
    }))
}

// ------------------------------------------------------------ giữ nền
/// Trường dịch trên một lưới.
#[derive(Clone, Debug, PartialEq)]
pub struct Field {
    pub w: usize,
    pub h: usize,
    pub v: Vec<Pt>,
}

impl Field {
    fn new(w: usize, h: usize, f: impl Fn(usize, usize) -> Pt + Sync) -> Field {
        Field { w, h, v: (0..w * h).into_par_iter().map(|i| f(i % w, i / w)).collect() }
    }
    /// Nội suy hai chiều, ngoài lưới lấy mép.
    fn at(&self, x: f32, y: f32) -> Pt {
        let (x, y) = (x.clamp(0.0, self.w as f32 - 1.0), y.clamp(0.0, self.h as f32 - 1.0));
        let (ix, iy) = (x as usize, y as usize);
        let (jx, jy) = ((ix + 1).min(self.w - 1), (iy + 1).min(self.h - 1));
        let (fx, fy) = (x - ix as f32, y - iy as f32);
        std::array::from_fn(|c| {
            let q = |x: usize, y: usize| self.v[y * self.w + x][c];
            let (a, b) = (q(ix, iy) + (q(jx, iy) - q(ix, iy)) * fx, q(ix, jy) + (q(jx, jy) - q(ix, jy)) * fx);
            a + (b - a) * fy
        })
    }
    /// Một dòng của trường ở cỡ w x h, nội suy bậc ba cho mượt. x0: cột đầu.
    fn row(&self, y: usize, h: usize, w: usize, x0: usize, out: &mut [Pt]) {
        let (iy, ky) = cubic((y as f32 + 0.5) * self.h as f32 / h as f32 - 0.5);
        let line: Vec<Pt> = (0..self.w).map(|x| (0..4).fold([0.0; 2], |s, j| go(s, self.v[(iy + j as isize).clamp(0, self.h as isize - 1) as usize * self.w + x], ky[j]))).collect();
        for (i, o) in out.iter_mut().enumerate() {
            let (ix, kx) = cubic(((x0 + i) as f32 + 0.5) * self.w as f32 / w as f32 - 0.5);
            *o = (0..4).fold([0.0; 2], |s, j| go(s, line[(ix + j as isize).clamp(0, self.w as isize - 1) as usize], kx[j]));
        }
    }
}

/// Bốn điểm quanh x và phần của từng điểm (INTER_CUBIC của OpenCV).
fn cubic(x: f32) -> (isize, [f32; 4]) {
    const A: f32 = -0.75;
    let i = x.floor();
    let t = x - i;
    let u = 1.0 - t;
    let a = ((A * (t + 1.0) - 5.0 * A) * (t + 1.0) + 8.0 * A) * (t + 1.0) - 4.0 * A;
    let b = ((A + 2.0) * t - (A + 3.0)) * t * t + 1.0;
    let c = ((A + 2.0) * u - (A + 3.0)) * u * u + 1.0;
    (i as isize - 1, [a, b, c, 1.0 - a - b - c])
}

/// Độ cong của các đoạn thẳng nền theo trường dịch: điểm giữa trừ trung bình hai đầu, phần vuông góc với đoạn, tại các điểm rải đều.
#[derive(Default)]
struct Lines {
    rows: Vec<([u32; 12], [f32; 12], Pt)>,
}

impl Lines {
    /// lines: toạ độ theo ô lưới. body: ô có người.
    fn new(lines: &[[f32; 4]], w: usize, h: usize, body: impl Fn(usize) -> bool) -> Lines {
        let mut rows = vec![];
        for &[x0, y0, x1, y1] in lines {
            let m = ((x1 - x0).hypot(y1 - y0) / 2.0) as usize + 1;
            let m = m.max(3);
            // phần bị người che thì không cần thẳng
            let on: Vec<([u32; 4], [f32; 4])> = (0..m).filter_map(|i| {
                let s = i as f32 / (m - 1) as f32;
                let (x, y) = (x0 + (x1 - x0) * s, y0 + (y1 - y0) * s);
                if x < 0.0 || y < 0.0 || x >= w as f32 - 1.001 || y >= h as f32 - 1.001 { return None }
                let (ix, iy) = (x as usize, y as usize);
                if body(iy * w + ix) { return None }
                let (fx, fy, k) = (x - ix as f32, y - iy as f32, (iy * w + ix) as u32);
                Some(([k, k + 1, k + w as u32, k + w as u32 + 1], [(1.0 - fx) * (1.0 - fy), fx * (1.0 - fy), (1.0 - fx) * fy, fx * fy]))
            }).collect();
            if on.len() < 3 { continue }
            let (v, ..) = axis([x0, y0], [x1, y1]);
            let (a, b) = (on[0], on[on.len() - 1]);
            for (j, q) in on.iter().enumerate().take(on.len() - 1).skip(1) {
                let s = j as f32 / (on.len() - 1) as f32;
                rows.push((std::array::from_fn(|i| [q.0, a.0, b.0][i / 4][i % 4]), std::array::from_fn(|i| match i / 4 { 0 => q.1[i], 1 => -a.1[i - 4] * (1.0 - s), _ => -b.1[i - 8] * s }), [-v[1], v[0]]));
            }
        }
        Lines { rows }
    }
}

/// Chỉnh trường want: chỗ still (cơ thể) giữ nguyên, nền trôi mượt theo và các đường thẳng của nền không cong. Bình phương tối thiểu, giải bằng
/// gradient liên hợp.
fn settle(want: Field, still: impl Fn(usize) -> bool, lines: &Lines) -> Field {
    let (w, h) = (want.w, want.h);
    if want.v.iter().all(|u| *u == [0.0; 2]) { return want }
    let hold: Vec<f32> = (0..w * h).map(|i| if still(i) { 6.0 } else { 0.02 }).collect();
    let run = |x: &[Pt]| -> Vec<Pt> {
        let mut y: Vec<Pt> = (0..w * h).into_par_iter().with_min_len(4096).map(|i| {
            let (cx, cy, me) = (i % w, i / w, x[i]);
            let mut o = [me[0] * hold[i], me[1] * hold[i]];
            for j in [(cx > 0).then(|| i - 1), (cx + 1 < w).then(|| i + 1), (cy > 0).then(|| i - w), (cy + 1 < h).then(|| i + w)].into_iter().flatten() {
                (0..2).for_each(|c| o[c] += me[c] - x[j][c]);
            }
            o
        }).collect();
        for (at, k, v) in &lines.rows {
            let e = STRAIGHT * (0..12).map(|i| { let q = x[at[i] as usize]; k[i] * (q[0] * v[0] + q[1] * v[1]) }).sum::<f32>();
            (0..12).for_each(|i| { let o = &mut y[at[i] as usize]; (0..2).for_each(|c| o[c] += k[i] * e * v[c]) });
        }
        y
    };
    let dot = |a: &[Pt], b: &[Pt]| a.iter().zip(b).map(|(a, b)| (a[0] * b[0] + a[1] * b[1]) as f64).sum::<f64>();
    let mut x = want.v.clone();
    let mut r: Vec<Pt> = want.v.iter().zip(&hold).zip(run(&x)).map(|((u, k), a)| [u[0] * k - a[0], u[1] * k - a[1]]).collect();
    let (mut p, mut rr) = (r.clone(), dot(&r, &r));
    let stop = 1e-5 * rr.max(1e-20);
    for _ in 0..ROUNDS {
        let q = run(&p);
        let a = (rr / dot(&p, &q).max(1e-20)) as f32;
        x.iter_mut().zip(&p).for_each(|(x, p)| *x = go(*x, *p, a));
        r.iter_mut().zip(&q).for_each(|(r, q)| *r = go(*r, *q, -a));
        let new = dot(&r, &r);
        if new < stop { break }
        let k = (new / rr) as f32;
        p.iter_mut().zip(&r).for_each(|(p, r)| *p = go(*r, *p, k));
        rr = new;
    }
    let c: Vec<Plane> = (0..2).map(|c| Plane::new(w, h, 1, x.iter().map(|u| u[c]).collect()).blur(1.0)).collect();
    Field { w, h, v: c[0].v.iter().zip(&c[1].v).map(|(a, b)| [*a, *b]).collect() }
}

// ------------------------------------------------------------ ghép các thanh và cọ
/// Tâm các ô của lưới w x h.
fn centre(size: Pt, w: usize, h: usize) -> impl Fn(usize, usize) -> Pt {
    move |x, y| [(x as f32 + 0.5) / w as f32 * size[0], (y as f32 + 0.5) / h as f32 * size[1]]
}

/// Gọn mặt, thon cằm của một khuôn mặt nhỏ: lưới thưa quá thô nên giữ nền trên ô lưới riêng quanh mặt, rồi đặt vào lưới mịn.
fn small_face(b: &Body, key: usize, i: usize, out: &mut Field) {
    let who = &b.people[i];
    let Some(f) = (!who.face.is_empty()).then(|| basis(key, who, b.size, false)).flatten() else { return };
    let (top, chin) = (who.face[10], who.face[152]);
    let cell = 3.2 * long(sub(top, chin)) / TILE as f32;
    let corner = go(half(top, chin), [1.0, 1.0], -cell * TILE as f32 / 2.0);
    let at = |k: usize| -> usize {
        let [x, y] = [0, 1].map(|c| (corner[c] + ([k % TILE, k / TILE][c] as f32 + 0.5) * cell) * GRID as f32 - 0.5).map(|v| v.round());
        if x < 0.0 || y < 0.0 || x >= b.w as f32 || y >= b.h as f32 { 0 } else { b.map[y as usize * b.w + x as usize] as usize }
    };
    let area: Vec<usize> = (0..TILE * TILE).map(at).collect();
    let want = Field::new(TILE, TILE, |x, y| if area[y * TILE + x] == 0 || area[y * TILE + x] == i + 1 { f([corner[0] + (x as f32 + 0.5) * cell, corner[1] + (y as f32 + 0.5) * cell]) } else { [0.0; 2] });
    let near: Vec<[f32; 4]> = b.lines.iter().map(|l| std::array::from_fn(|k| (l[k] - corner[k % 2]) / cell - 0.5)).collect();
    let edge = |k: usize| k < TILE || k >= TILE * (TILE - 1) || k % TILE == 0 || k % TILE == TILE - 1; // mép ô đứng yên: ghép vào ảnh không lộ
    let u = settle(want, |k| area[k] > 0 || edge(k), &Lines::new(&near, TILE, TILE, |k| area[k] > 0));
    for (k, o) in out.v.iter_mut().enumerate() {
        let [x, y] = [0, 1].map(|c| ([k % out.w, k / out.w][c] as f32 + 0.5 - (corner[c] + cell / 2.0) * FINE as f32) / (cell * FINE as f32));
        let n = TILE as f32 - 1.0;
        if x > 0.0 && y > 0.0 && x < n && y < n { *o = go(*o, u.at(x, y), 1.0) }
    }
}

/// Mắt, mũi và mặt nhỏ cần lưới mịn; còn lại dùng lưới thưa.
fn is_fine(b: &Body, key: usize, who: &[usize]) -> bool {
    match key {
        EYES | NOSE => true,
        FACE..=CHIN => who.iter().map(|i| &b.people[*i].face).filter(|f| !f.is_empty()).map(|f| long(sub(f[152], f[10]))).fold(f32::MAX, f32::min) < 0.12,
        _ => false,
    }
}

/// Trường của một thanh cho nhóm người who, ở mức kéo hết. Tính một lần rồi nhớ: kéo tiếp chỉ là nhân và cộng.
fn one(b: &Arc<Body>, key: usize, who: &[usize]) -> Arc<Field> {
    type Kept = (Arc<Body>, usize, Vec<usize>, Arc<Field>);
    static KEPT: Mutex<Vec<Kept>> = Mutex::new(Vec::new());
    let same = |k: &Kept| Arc::ptr_eq(&k.0, b) && k.1 == key && k.2 == who;
    if let Some(k) = KEPT.lock().unwrap().iter().find(|k| same(k)) { return k.3.clone() }
    let fine = is_fine(b, key, who);
    let (w, h) = if fine { cells(b.size, FINE) } else { (b.w, b.h) };
    let mut u = Field { w, h, v: vec![[0.0; 2]; w * h] };
    let at = centre(b.size, w, h);
    for &i in who {
        if fine && !matches!(key, EYES | NOSE) { small_face(b, key, i, &mut u); continue }
        let Some(f) = basis(key, &b.people[i], b.size, b.people.len() == 1) else { continue };
        u.v.par_iter_mut().enumerate().for_each(|(k, o)| if fine || b.map[k] == 0 || b.map[k] as usize == i + 1 { *o = go(*o, f(at(k % w, k / w)), 1.0) });
    }
    if !fine {
        let lines: Vec<[f32; 4]> = b.lines.iter().map(|l| l.map(|v| v * GRID as f32 - 0.5)).collect();
        u = settle(u, |k| b.map[k] > 0, &Lines::new(&lines, w, h, |k| b.map[k] > 0));
    }
    let u = Arc::new(u);
    let mut all = KEPT.lock().unwrap();
    if all.len() >= 60 { all.remove(0); }
    all.push((b.clone(), key, who.to_vec(), u.clone()));
    u
}

/// Chỗ bị ép chặt nhất: tỉ lệ diện tích nhỏ nhất. <= 0 là ảnh gập lên nhau.
fn tightest(u: &Field, size: Pt) -> f32 {
    let (sx, sy) = (u.w as f32 / size[0], u.h as f32 / size[1]);
    (0..(u.w - 1) * (u.h - 1)).into_par_iter().map(|i| {
        let k = i / (u.w - 1) * u.w + i % (u.w - 1);
        let (o, x, y) = (u.v[k], u.v[k + 1], u.v[k + u.w]);
        (1.0 + (x[0] - o[0]) * sx) * (1.0 + (y[1] - o[1]) * sy) - (x[1] - o[1]) * sx * (y[0] - o[0]) * sy
    }).reduce(|| f32::MAX, f32::min)
}

/// Ghép hai trường: ảnh đã dịch theo u, dịch tiếp theo first.
fn then(first: Field, u: &Field, size: Pt) -> Field {
    let at = centre(size, first.w, first.h);
    Field::new(first.w, first.h, |x, y| {
        let (p, d) = (at(x, y), first.v[y * first.w + x]);
        go(d, u.at((p[0] + d[0]) / size[0] * u.w as f32 - 0.5, (p[1] + d[1]) / size[1] * u.h as f32 - 0.5), 1.0)
    })
}

/// Trường chung của mọi thanh và cọ. None: không có gì để nắn. body None: chưa nhận dáng, chỉ tính cọ. size: (rộng, cao) theo cạnh dài.
pub fn field(body: Option<&Arc<Body>>, size: Pt, s: &Shape) -> Option<Field> {
    let (w, h) = cells(size, FINE);
    let (mut fine, mut wide): (Option<Field>, Option<Field>) = (None, None);
    if let Some(b) = body {
        let mut groups: Vec<(usize, f32, Vec<usize>)> = vec![];
        for (i, v) in values(b, s).iter().enumerate() {
            for (k, v) in v.iter().enumerate().filter(|v| *v.1 != 0.0) {
                match groups.iter_mut().find(|g| (g.0, g.1) == (k, *v)) { Some(g) => g.2.push(i), None => groups.push((k, *v, vec![i])) }
            }
        }
        for (k, v, who) in groups {
            let u = one(b, k, &who);
            let sum = if is_fine(b, k, &who) { &mut fine } else { &mut wide };
            let sum = sum.get_or_insert_with(|| Field { w: u.w, h: u.h, v: vec![[0.0; 2]; u.v.len()] });
            sum.v.iter_mut().zip(&u.v).for_each(|(o, u)| *o = go(*o, *u, v / 100.0));
        }
    }
    let mut out = wide.map(|mut d| {
        while tightest(&d, size) < 0.3 { d.v.iter_mut().for_each(|u| *u = u.map(|v| v * 0.85)) } // nhiều thanh cộng lại quá tay: bớt đều cho ảnh không gập
        let mut v = vec![[0.0; 2]; w * h];
        v.par_chunks_exact_mut(w).enumerate().for_each(|(y, o)| d.row(y, h, w, 0, o));
        Field { w, h, v }
    });
    if let Some(f) = fine {
        out = Some(match out { None => f, Some(d) => then(d, &f, size) });
    }
    if let Some(p) = pushes(&s.push, size) {
        out = Some(match out { None => p, Some(d) => then(p, &d, size) });
    }
    out
}

// ------------------------------------------------------------ cọ nắn tay
fn pushes(all: &[Push], size: Pt) -> Option<Field> {
    /// Các nét của lần trước (trừ nét cuối, có thể đang kéo dở) và trường của chúng: thêm nét thì tính tiếp từ đó.
    static LAST: Mutex<Option<(Vec<Push>, Field)>> = Mutex::new(None);
    if all.is_empty() { return None }
    let (w, h) = cells(size, FINE);
    let had = LAST.lock().unwrap().as_ref().filter(|l| (l.1.w, l.1.h) == (w, h) && all.starts_with(&l.0)).cloned();
    let (n, mut d) = had.map_or_else(|| (0, Field { w, h, v: vec![[0.0; 2]; w * h] }), |l| (l.0.len(), l.1));
    for (i, s) in all.iter().enumerate().skip(n) {
        if i + 1 == all.len() { *LAST.lock().unwrap() = Some((all[..i].to_vec(), d.clone())) }
        stroke(&mut d, s, size);
    }
    Some(d)
}

fn stroke(d: &mut Field, s: &Push, size: Pt) {
    let (r, k) = (s.r.max(2.0 / FINE as f32), s.k / 100.0);
    // rải đều dọc nét: tay nhanh hay chậm ra như nhau
    let mut path: Vec<Pt> = s.pts.first().map(|p| vec![*p]).unwrap_or_default();
    let mut left = r * 0.25;
    for p in s.pts.windows(2) {
        let (v, _, n) = axis(p[0], p[1]);
        let mut at = left;
        while at <= n { path.push(go(p[0], v, at)); at += r * 0.25 }
        left = at - n;
    }
    if let (Some(a), Some(b)) = (path.last(), s.pts.last()) { if a != b { path.push(*b) } }
    if s.how == Brush::Push {
        for p in path.windows(2) { let v = sub(p[1], p[0]); dab(d, p[1], r, size, |f, _| { let f = -(f * f) * k; [f * v[0], f * v[1]] }) }
        return;
    }
    if path.len() == 1 { path = vec![path[0]; 3] } // nhấp một cái cũng thấy tác dụng
    for c in path {
        match s.how {
            Brush::Restore => around(d, c, r, size).for_each(|(i, f, _)| { let k = 1.0 - 0.35 * k * ease(f); d.v[i] = d.v[i].map(|v| v * k) }),
            how => { let z = if how == Brush::Shrink { 0.10 } else { -0.10 } * k; dab(d, c, r, size, |f, q| { let f = z * ease(f); [f * q[0], f * q[1]] }) }
        }
    }
}

/// Các ô của lưới trong vòng cọ: (số thứ tự, 1 ở tâm xuống 0 ở mép, chỗ của ô so với tâm).
fn around(d: &Field, c: Pt, r: f32, size: Pt) -> impl Iterator<Item = (usize, f32, Pt)> {
    let (w, h) = (d.w, d.h);
    let span = |k: usize, n: usize| { let at = |v: f32| (v / size[k] * n as f32) as isize; ((at(c[k] - r) - 1).max(0) as usize, (at(c[k] + r) + 2).clamp(0, n as isize) as usize) };
    let ((x0, x1), (y0, y1), at) = (span(0, w), span(1, h), centre(size, w, h));
    (y0..y1).flat_map(move |y| (x0..x1).map(move |x| (x, y))).map(move |(x, y)| { let q = sub(at(x, y), c); (y * w + x, 1.0 - (q[0] * q[0] + q[1] * q[1]) / (r * r), q) }).filter(|t| t.1 > 0.0)
}

/// Một chấm cọ. Mỗi chấm dịch ít hơn hẳn bán kính và tắt mượt ở mép nên ảnh không gập.
fn dab(d: &mut Field, c: Pt, r: f32, size: Pt, by: impl Fn(f32, Pt) -> Pt) {
    let new: Vec<(usize, Pt)> = around(d, c, r, size).map(|(i, f, q)| {
        let (u, p) = (by(f, q), go(c, q, 1.0));
        (i, go(u, d.at((p[0] + u[0]) / size[0] * d.w as f32 - 0.5, (p[1] + u[1]) / size[1] * d.h as f32 - 0.5), 1.0))
    }).collect();
    new.into_iter().for_each(|(i, u)| d.v[i] = u);
}

// ------------------------------------------------------------ áp lên ảnh
/// Dịch ảnh hoặc vùng chọn theo trường. Chỉ tính vùng có thay đổi.
pub fn warp(p: &Plane, d: &Field) -> Plane {
    let (w, h, n, long) = (p.w, p.h, p.n, p.long() as f32);
    let moves = |u: &Pt| u[0].abs().max(u[1].abs()) > 0.05 / long;
    let mut b = [d.w, d.h, 0, 0];
    for (i, _) in d.v.iter().enumerate().filter(|u| moves(u.1)) { let (x, y) = (i % d.w, i / d.w); b = [b[0].min(x), b[1].min(y), b[2].max(x), b[3].max(y)] }
    let mut out = p.clone();
    if b[2] < b[0] { return out }
    let lo = |v: usize, n: usize, g: usize| v.saturating_sub(1) * n / g;
    let hi = |v: usize, n: usize, g: usize| ((v + 2) * n / g + 1).min(n);
    let (x0, x1, y0, y1) = (lo(b[0], w, d.w), hi(b[2], w, d.w), lo(b[1], h, d.h), hi(b[3], h, d.h));
    let px = |x: isize, y: isize| y.clamp(0, h as isize - 1) as usize * w + x.clamp(0, w as isize - 1) as usize;
    out.v.par_chunks_exact_mut(w * n).enumerate().skip(y0).take(y1 - y0).for_each_init(|| vec![[0f32; 2]; x1 - x0], |u, (y, row)| {
        d.row(y, h, w, x0, u);
        for (i, u) in u.iter().enumerate().filter(|u| *u.1 != [0.0; 2]) {
            let (sx, sy) = ((x0 + i) as f32 + u[0] * long, y as f32 + u[1] * long);
            let o = &mut row[(x0 + i) * n..][..n];
            if n == 1 {
                // vùng chọn: nội suy hai điểm, không vọt quá 0..1
                let (ix, iy) = (sx.floor(), sy.floor());
                let (fx, fy, ix, iy) = (sx - ix, sy - iy, ix as isize, iy as isize);
                let q = |x, y| p.v[px(x, y)];
                let (a, b) = (q(ix, iy) + (q(ix + 1, iy) - q(ix, iy)) * fx, q(ix, iy + 1) + (q(ix + 1, iy + 1) - q(ix, iy + 1)) * fx);
                o[0] = a + (b - a) * fy;
                continue;
            }
            let ((ix, kx), (iy, ky)) = (cubic(sx), cubic(sy));
            let mut s = [0f32; 4];
            for (j, ky) in ky.iter().enumerate() {
                for (i, kx) in kx.iter().enumerate() {
                    let q = &p.v[px(ix + i as isize, iy + j as isize) * n..][..n];
                    q.iter().zip(&mut s).for_each(|(q, s)| *s += q * kx * ky);
                }
            }
            o.iter_mut().zip(s).for_each(|(o, s)| *o = s.max(0.0));
        }
    });
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Một người đứng thẳng giữa ảnh 900 x 1000, nền có một cột thẳng bên phải.
    fn body() -> Arc<Body> {
        let size = [0.9, 1.0];
        let (w, h) = grid(size);
        let mut pts = vec![[0.45, 0.2]; 33];
        for (i, p) in [(11, [0.53, 0.28]), (12, [0.37, 0.28]), (13, [0.56, 0.42]), (14, [0.34, 0.42]), (15, [0.56, 0.54]), (16, [0.34, 0.54]), (23, [0.5, 0.55]), (24, [0.4, 0.55]), (25, [0.5, 0.72]), (26, [0.4, 0.72]), (27, [0.5, 0.88]), (28, [0.4, 0.88]), (7, [0.48, 0.18]), (8, [0.42, 0.18])] { pts[i] = p }
        let who = Person { at: [0.3 / 0.9, 0.08, 0.3 / 0.9, 0.86], pts, seen: vec![1.0; 33], half: [0.02; 8], torso: [[0.09; 9]; 2], face: vec![] };
        let map = (0..w * h).map(|i| { let (x, y) = (((i % w) as f32 + 0.5) / w as f32 * 0.9, ((i / w) as f32 + 0.5) / h as f32); ((x - 0.45).abs() < 0.1 && y > 0.08 && y < 0.94) as u8 }).collect();
        Arc::new(Body { size, people: vec![who], w, h, map, lines: vec![[0.62, 0.05, 0.62, 0.95]] })
    }

    #[test]
    fn the_waist_gets_slimmer_and_the_pillar_stays_straight() {
        let b = body();
        let mut s = Shape::default();
        s.all[WAIST] = 100.0;
        let d = field(Some(&b), b.size, &s).unwrap();
        let at = |x: f32, y: f32| d.at(x / 0.9 * d.w as f32 - 0.5, y * d.h as f32 - 0.5);
        let waist = 0.28 + (0.55 - 0.28) * 0.66;
        assert!(at(0.54, waist)[0] > 0.008 && at(0.36, waist)[0] < -0.008, "{:?} {:?}", at(0.54, waist), at(0.36, waist));
        assert!(at(0.45, waist)[0].abs() < 1e-3 && at(0.1, 0.1)[0].abs() < 0.002);
        let x: Vec<f32> = (1..10).map(|i| at(0.62, i as f32 / 10.0)[0]).collect();
        let bend = (1..8).map(|i| (x[i] - x[0] - (x[8] - x[0]) * i as f32 / 8.0).abs()).fold(0f32, f32::max);
        assert!(bend < 0.0012, "cột cong {bend}");
        // ảnh kẻ sọc: phần eo hẹp lại
        let p = Plane::new(450, 500, 3, (0..450 * 500).flat_map(|i| [((i % 450) as f32 / 449.0); 3]).collect());
        let q = warp(&p, &d);
        let (i, k) = (((waist * 500.0) as usize * 450 + 270) * 3, 1.0 / 449.0);
        assert!(q.v[i] - p.v[i] > 3.0 * k && q.v[0] == p.v[0]);
    }

    #[test]
    fn measurements_survive_the_file() {
        let mut b = (*body()).clone();
        assert_eq!(Body::read(&b.bytes()), Some(b.clone()));
        b.people[0].face = vec![[0.1, 0.2]; 478];
        let d = b.bytes();
        assert_eq!(Body::read(&d), Some(b));
        assert!(Body::read(&d[..d.len() - 9]).is_none() && Body::read(&d[..50]).is_none() && Body::read(&[]).is_none());
    }

    #[test]
    fn one_person_can_have_their_own_level() {
        let b = body();
        let mut o = [None; DIALS];
        o[LEGS] = Some(30.0);
        let mut s = Shape { own: vec![Own { at: b.people[0].middle(), v: o }], ..Default::default() };
        s.all[LEGS] = 80.0;
        assert_eq!((values(&b, &s)[0][LEGS], s.needs()), (30.0, true));
        s.own[0].at = [0.0, 0.9];
        assert_eq!(values(&b, &s)[0][LEGS], 80.0, "chỗ đó không có ai");
    }

    #[test]
    fn a_push_moves_the_picture_with_the_hand() {
        let size = [1.0, 0.6];
        let push = |how, pts: Vec<Pt>| Push { how, r: 0.1, k: 100.0, pts };
        let mut s = Shape { push: vec![push(Brush::Push, vec![[0.4, 0.3], [0.5, 0.3]])], ..Default::default() };
        let d = field(None, size, &s).unwrap();
        let mid = d.at(0.5 * d.w as f32, 0.3 / 0.6 * d.h as f32);
        assert!(mid[0] < -0.03 && mid[1].abs() < 0.003, "{mid:?}");
        assert!(tightest(&d, size) > 0.0);
        s.push.push(push(Brush::Restore, vec![[0.5, 0.3]; 2]));
        let back = field(None, size, &s).unwrap();
        assert!(back.at(0.5 * d.w as f32, 0.5 * d.h as f32)[0] > mid[0] * 0.9);
        assert!(!Shape::default().on() && field(None, size, &Shape::default()).is_none());
    }
}
