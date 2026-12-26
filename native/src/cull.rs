//! Chấm điểm ảnh để lọc: độ nét của người, chủ thể là ai, có trọn trong khung không, ảnh trùng, lý do loại. Cùng cách đo, cùng thang điểm với
//! autoedit/library/cull.py (giải thích từng ngưỡng nằm ở đó). Phần dò người, dò mặt bằng mô hình nằm ở crate ces_ai.
use crate::plane::{even, percentile, Big, Plane};

pub type Box4 = [f32; 4]; // x, y, rộng, cao; chuẩn hoá 0..1

const E_BLUR: f32 = 0.22;
const E_SHARP: f32 = 0.46;
const W_BLUR: f32 = 1.15;
const W_SHARP: f32 = 2.0;
pub const FACE_MIN_PX: f32 = 40.0;
const FACE_CAP_PX: f32 = 120.0;
const FACE_JUDGE_PX: f32 = 22.0;
const EDGE: f32 = 0.01;
const FEET: f32 = 0.02;
const ENOUGH: f32 = 0.6;
const TALL: f32 = 0.2;
const MOST: usize = 5;

fn tenth(v: f32) -> f32 {
    (v * 10.0).round_ties_even() / 10.0
}

/// Một người trong ảnh; face: khung mặt nếu thấy mặt.
#[derive(Clone, Debug, PartialEq)]
pub struct Person {
    pub at: Box4,
    pub sure: f32,
    pub face: Option<Box4>,
}

/// Chữ ký để so ảnh trùng.
#[derive(Clone, Debug, PartialEq, Default)]
pub struct Sign {
    pub centre: Vec<f32>, // 16 x 16
    pub edges: Vec<f32>,  // 4 x 4 x 8 hướng
    pub aspect: f32,
}

/// Kết quả phân tích một ảnh.
#[derive(Clone, Debug, PartialEq, Default)]
pub struct Report {
    pub faces: Vec<(Box4, Option<f32>)>, // khung mặt, độ nét (None: nhỏ quá, không chấm)
    pub face: Option<f32>,               // độ nét khuôn mặt chính
    pub subject: f32,                    // độ nét chủ thể
    pub whole: Option<bool>,             // chủ thể trọn trong khung; None: ảnh không có người
    pub cut: u8,                         // bị cắt: 1 đầu, 2 chân, 4 mép bên
    pub light: f32,                      // độ sáng giữa, 0..100
    pub hot: f32,                        // phần ảnh cháy sáng
    pub dark: f32,                       // phần ảnh đen kịt
    pub sign: Sign,
    pub people: Vec<Person>,
}

impl Report {
    /// Đổi thành dãy số để gửi qua lại giữa các luồng của trình duyệt.
    pub fn pack(&self) -> Vec<f32> {
        let opt = |v: Option<f32>| v.unwrap_or(-1.0);
        let mut o = vec![opt(self.face), self.subject, self.whole.map_or(-1.0, |w| w as u8 as f32), self.cut as f32, self.light, self.hot, self.dark, self.sign.aspect];
        o.push(self.faces.len() as f32);
        for (b, s) in &self.faces {
            o.extend(b);
            o.push(opt(*s));
        }
        o.push(self.people.len() as f32);
        for p in &self.people {
            o.extend(p.at);
            o.push(p.sure);
            o.extend(p.face.unwrap_or([-1.0; 4]));
        }
        o.extend(&self.sign.centre);
        o.extend(&self.sign.edges);
        o
    }

    pub fn unpack(v: &[f32]) -> Option<Report> {
        let mut i = v.iter().copied();
        let mut one = || i.next();
        let opt = |v: f32| (v >= 0.0).then_some(v);
        let (face, subject, whole, cut, light, hot, dark, aspect) = (opt(one()?), one()?, one()?, one()? as u8, one()?, one()?, one()?, one()?);
        let mut faces = vec![];
        for _ in 0..one()? as usize {
            faces.push(([one()?, one()?, one()?, one()?], opt(one()?)));
        }
        let mut people = vec![];
        for _ in 0..one()? as usize {
            let (at, sure, f) = ([one()?, one()?, one()?, one()?], one()?, [one()?, one()?, one()?, one()?]);
            people.push(Person { at, sure, face: (f[0] >= 0.0).then_some(f) });
        }
        let rest: Vec<f32> = i.collect();
        if rest.len() != 256 + 128 {
            return None;
        }
        let sign = Sign { centre: rest[..256].to_vec(), edges: rest[256..].to_vec(), aspect };
        Some(Report { faces, face, subject, whole: opt(whole).map(|w| w > 0.5), cut, light, hot, dark, sign, people })
    }
}

// ------------------------------------------------------------ độ nét
/// Các điểm ảnh (x0, y0, x1, y1) của khung chuẩn hoá trên ảnh w x h, nới thêm pad theo cạnh khung.
fn span(iw: usize, ih: usize, b: Box4, pad: f32) -> [usize; 4] {
    let [x, y, w, h] = b.map(|v| v as f64);
    let (pw, ph, pad) = (iw as f64, ih as f64, pad as f64);
    let (x0, y0) = (((x - w * pad).max(0.0) * pw) as usize, ((y - h * pad).max(0.0) * ph) as usize);
    let (x1, y1) = (((x + w * (1.0 + pad)).min(1.0) * pw) as usize, ((y + h * (1.0 + pad)).min(1.0) * ph) as usize);
    let (x0, y0) = (x0.min(iw - 1), y0.min(ih - 1));
    [x0, y0, x1.max(x0 + 1), y1.max(y0 + 1)]
}

fn crop(p: &Plane, b: Box4, pad: f32) -> Plane {
    let [x0, y0, x1, y1] = span(p.w, p.h, b, pad);
    p.cut(x0, y0, x1, y1)
}

/// Độ nét 0..100 của một vùng xám: tỉ số chi tiết mịn trên chi tiết vừa ở các mép mạnh. None: vùng phẳng, không có gì để đo.
pub fn sharp(g: &Plane) -> Option<f32> {
    if g.w.min(g.h) < 12 {
        return None;
    }
    let (b1, b2) = (g.blur(1.0), g.blur(2.5));
    let mid: Vec<f32> = b1.v.iter().zip(&b2.v).map(|(a, b)| (a - b).abs()).collect();
    let floor = percentile(&mut mid.clone(), 90.0);
    let (mut n, mut hi, mut md) = (0usize, 0f64, 0f64);
    for ((m, v), b) in mid.iter().zip(&g.v).zip(&b1.v) {
        if *m > floor {
            n += 1;
            hi += (v - b).abs() as f64;
            md += *m as f64;
        }
    }
    if n < 30 || md / (n as f64) < 0.004 {
        return None;
    }
    Some(tenth((((hi / md) as f32 - E_BLUR) / (E_SHARP - E_BLUR)).clamp(0.0, 1.0) * 100.0))
}

/// Độ nét 0..100 của một người: bề rộng các mép ở đầu và giữa thân, không nhìn nền hai bên.
pub fn person_sharp(rgb: &Plane, b: Box4) -> Option<f32> {
    let g = crop(rgb, [b[0], b[1], b[2], b[3] * 0.6], 0.0).gray();
    if g.w.min(g.h) < 12 {
        return None;
    }
    let a = g.blur(1.0);
    let (slope, soft) = (a.slope(), a.blur(2.2).slope());
    let top = slope.peak3();
    let mut at = vec![];
    for y in 0..g.h {
        let half = if (y as f64) / (g.h as f64) < 0.3 { 0.16 } else { 0.27 };
        for x in 0..g.w {
            let i = y * g.w + x;
            if ((x as f64 + 0.5) / g.w as f64 - 0.5).abs() < half && slope.v[i] >= top.v[i] * 0.98 {
                at.push((slope.v[i], slope.v[i] / (soft.v[i] + 1e-4)));
            }
        }
    }
    if at.len() < 40 {
        return None;
    }
    let floor = percentile(&mut at.iter().map(|t| t.0).collect::<Vec<_>>(), 60.0).max(0.02);
    let mut r: Vec<f32> = at.iter().filter(|t| t.0 > floor).map(|t| t.1).collect();
    if r.len() < 16 {
        return None;
    }
    Some(tenth(((percentile(&mut r, 30.0) - W_BLUR) / (W_SHARP - W_BLUR)).clamp(0.0, 1.0) * 100.0))
}

/// Độ nét của một khuôn mặt. big: bản lớn hơn của ảnh, dùng khi mặt nhỏ.
fn face_sharp(rgb: &Plane, big: Option<&Big>, f: Box4) -> Option<f32> {
    let big = big.filter(|_| f[3] * (rgb.h as f32) < FACE_MIN_PX);
    let fh = f[3] * big.map_or(rgb.h, |b| b.h) as f32;
    if fh < FACE_JUDGE_PX {
        return None;
    }
    let mut c = big.map_or_else(|| crop(rgb, f, 0.1), |b| { let [x0, y0, x1, y1] = span(b.w, b.h, f, 0.1); b.cut(x0, y0, x1, y1) });
    if fh > FACE_CAP_PX {
        let k = (FACE_CAP_PX / fh) as f64;
        c = c.area(((c.w as f64 * k) as usize).max(1), ((c.h as f64 * k) as usize).max(1));
    }
    sharp(&c.gray())
}

// ------------------------------------------------------------ chủ thể
/// Chủ thể là ai: người to, gần giữa, nét. whole: chỉ nhận người nằm trọn trong khung và đủ nổi bật. (xem cull.py: lead)
pub fn lead(boxes: &[Box4], nets: &[f32], whole: bool) -> Option<usize> {
    if boxes.is_empty() {
        return None;
    }
    let most = nets.iter().copied().fold(30f32, f32::max);
    let clear: Vec<f32> = nets.iter().map(|n| (n / most).clamp(0.0, 1.0)).collect();
    let inside: Vec<bool> = boxes.iter().map(|&[x, y, w, h]| x.min(y).min(1.0 - x - w).min(1.0 - y - h - FEET + EDGE) >= EDGE).collect();
    let focus: Vec<bool> = boxes.iter().zip(nets).map(|(b, n)| *n >= 45.0 && b[3] >= TALL).collect();
    let someone = focus.iter().any(|f| *f);
    let mut stands: Vec<f32> = (0..boxes.len())
        .map(|i| {
            let [x, _, w, h] = boxes[i];
            if someone && clear[i] < 0.4 && !inside[i] && !focus[i] {
                0.0
            } else {
                w * h * (1.0 - 0.6 * (x + w / 2.0 - 0.5).abs()) * (0.25 + clear[i])
            }
        })
        .collect();
    let max = |v: &[f32]| v.iter().copied().fold(0f32, f32::max);
    if whole {
        let most = max(&stands.iter().zip(&clear).map(|(s, c)| if *c > 0.3 { *s } else { 0.0 }).collect::<Vec<_>>());
        for (s, i) in stands.iter_mut().zip(&inside) {
            *s *= *i as u8 as f32;
        }
        if max(&stands) <= ENOUGH * most {
            return None;
        }
    }
    let top = max(&stands);
    stands.iter().position(|s| *s == top)
}

/// Mép khung cắt chỗ nào của người này: 1 đầu, 2 chân, 4 mép bên.
pub fn cut_where([x, y, w, h]: Box4) -> u8 {
    (y < EDGE) as u8 | ((1.0 - y - h - FEET + EDGE < EDGE) as u8) << 1 | ((x.min(1.0 - x - w) < EDGE) as u8) << 2
}

fn iou(a: Box4, b: Box4) -> f32 {
    let w = ((a[0] + a[2]).min(b[0] + b[2]) - a[0].max(b[0])).max(0.0);
    let h = ((a[1] + a[3]).min(b[1] + b[3]) - a[1].max(b[1])).max(0.0);
    w * h / (a[2] * a[3] + b[2] * b[3] - w * h).max(1e-9)
}

/// Phân tích một ảnh. rgb: cạnh dài 1500; big: cạnh dài 3000 nếu có; faces, people: đã dò sẵn; salient: vùng nổi bật (x0, y0, x1, y1);
/// feet: hỏi mô hình dáng người xem có thấy đủ bàn chân không, chỉ gọi khi người đứng sát mép dưới.
pub fn analyze(rgb: &Plane, big: Option<&Big>, faces: &[Box4], people: Vec<Person>, salient: Option<Box4>, mut feet: impl FnMut(Box4) -> bool) -> Report {
    let small = rgb.fit(1024);
    let mut seen = faces.to_vec();
    for f in people.iter().filter_map(|p| p.face) {
        if seen.iter().all(|g| iou(f, *g) < 0.2) {
            seen.push(f);
        }
    }
    let faces: Vec<_> = seen.into_iter().map(|f| (f, face_sharp(rgb, big, f))).collect();
    let mut face: Option<(f32, f32)> = None;
    for (b, s) in &faces {
        if let Some(s) = s {
            if face.is_none_or(|(a, _)| b[2] * b[3] > a) {
                face = Some((b[2] * b[3], *s));
            }
        }
    }
    let mut boxes: Vec<Box4> = people.iter().filter(|p| p.sure >= 0.4).map(|p| p.at).collect();
    boxes.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    boxes.truncate(MOST);
    let nets: Vec<f32> = boxes.iter().map(|b| person_sharp(rgb, *b).unwrap_or(0.0)).collect();
    let k = lead(&boxes, &nets, false);
    let at = k.map(|k| boxes[k]);
    let area = at.map(|b| [b[0], b[1], b[2], b[3] * 0.6]).or(salient.map(|s| [s[0], s[1], s[2] - s[0], s[3] - s[1]])).unwrap_or([0.2, 0.2, 0.6, 0.6]);
    let subject = k.map(|k| nets[k]).filter(|n| *n > 0.0).or_else(|| sharp(&crop(rgb, area, 0.0).gray())).or_else(|| sharp(&rgb.gray())).unwrap_or(0.0);
    let mut whole = at.map(|_| lead(&boxes, &nets, true).is_some());
    if let (Some(false), Some(b)) = (whole, at) {
        if cut_where(b) == 2 && feet(b) {
            whole = Some(true);
        }
    }
    let (light, hot, dark) = lightness(&small);
    Report {
        face: face.map(|f| f.1), faces, subject, whole, cut: if whole == Some(false) { cut_where(at.unwrap()) } else { 0 },
        light, hot, dark, sign: sign(&small), people,
    }
}

/// Độ sáng L* ở giữa (0..100), phần ảnh cháy (trên 98), phần ảnh đen kịt (dưới 3).
fn lightness(rgb: &Plane) -> (f32, f32, f32) {
    static TABLE: std::sync::OnceLock<Vec<f32>> = std::sync::OnceLock::new();
    let table: &[f32; 4097] = TABLE.get_or_init(|| (0..=4096).map(|i| crate::dev::to_linear(i as f32 / 4096.0)).collect()).as_slice().try_into().unwrap();
    let lin = |v: f32| {
        let at = v.clamp(0.0, 1.0) * 4096.0;
        let i = (at as usize).min(4095);
        table[i] + (table[i + 1] - table[i]) * (at - i as f32)
    };
    let mut y: Vec<f32> = rgb.v.chunks_exact(3).map(|p| 0.212671 * lin(p[0]) + 0.715160 * lin(p[1]) + 0.072169 * lin(p[2])).collect();
    let star = |y: f32| if y > 0.008856 { 116.0 * y.cbrt() - 16.0 } else { 903.3 * y };
    // L* tăng theo y nên đếm và xếp thẳng trên y; căn bậc ba chỉ tính cho vài điểm sát ngưỡng và ở giữa
    let n = y.len() as f32;
    const HOT: f32 = 0.949_153; // L* = 98
    let hot = y.iter().filter(|y| if (**y - HOT).abs() < 1e-3 { star(**y) > 98.0 } else { **y > HOT }).count() as f32 / n;
    let dark = y.iter().filter(|y| **y <= 0.008856 && 903.3 * **y < 3.0).count() as f32 / n;
    let (half, odd) = (y.len() / 2, y.len() % 2 == 1);
    let (rest, b, _) = y.select_nth_unstable_by(half, f32::total_cmp);
    let b = star(*b);
    let mid = if odd { b } else { let a = star(rest.iter().copied().fold(0.0, f32::max)); (a as f64 + (b as f64 - a as f64) * 0.5) as f32 };
    (tenth(mid), hot, dark)
}

// ------------------------------------------------------------ ảnh trùng
fn norm(v: impl Iterator<Item = f32> + Clone) -> Vec<f32> {
    let n = v.clone().count() as f32;
    let m = v.clone().sum::<f32>() / n;
    let s = (v.clone().map(|x| (x - m) * (x - m)).sum::<f32>() / n).sqrt();
    v.map(|x| (x - m) / (s + 1e-6)).collect()
}

fn sign(small: &Plane) -> Sign {
    let g = small.gray8();
    let f = 192.0 / g.long() as f64;
    let mut g = g.area(even(g.w as f64 * f).max(16), even(g.h as f64 * f).max(16));
    g.v.iter_mut().for_each(|v| *v = v.round_ties_even());
    let (w, h) = (g.w as f64, g.h as f64);
    let c = g.cut((w * 0.2) as usize, (h * 0.15) as usize, (w * 0.8) as usize, (h * 0.85) as usize).area(32, 32);
    let (gx, gy) = c.slopes();
    let mut edges = vec![0f32; 128];
    for i in 0..32 * 32 {
        let turn = (gy.v[i] as f64).atan2(gx.v[i] as f64).rem_euclid(std::f64::consts::PI);
        let way = (turn / std::f64::consts::PI * 8.0) as usize % 8;
        edges[(i / 32 / 8 * 4 + i % 32 / 8) * 8 + way] += gx.v[i].hypot(gy.v[i]);
    }
    let len = edges.iter().map(|v| v * v).sum::<f32>().sqrt() + 1e-6;
    edges.iter_mut().for_each(|v| *v = (*v / len * 100.0).round_ties_even() / 100.0);
    let b = c.blur(1.2).area(16, 16);
    let centre = norm(b.v.iter().copied()).iter().map(|v| (v * 32.0).round_ties_even().clamp(-127.0, 127.0)).collect();
    Sign { centre, edges, aspect: (small.w as f32 / small.h as f32 * 1000.0).round_ties_even() / 1000.0 }
}

/// Độ giống 0..1 của hai ảnh.
pub fn alike(a: &Sign, b: &Sign) -> f32 {
    if a.centre.len() != 256 || b.centre.len() != 256 || (a.aspect / b.aspect).ln().abs() > 0.08 {
        return 0.0;
    }
    let part = |s: &Sign, dx: isize, dy: isize| {
        let c = s.centre.clone();
        norm((dy.max(0)..16 + dy.min(0)).flat_map(move |y| (dx.max(0)..16 + dx.min(0)).map(move |x| (y * 16 + x) as usize)).collect::<Vec<_>>().into_iter().map(move |i| c[i]))
    };
    let mut best = f32::MIN;
    for dy in -1..=1 {
        for dx in -1..=1 {
            let (p, q) = (part(a, dx, dy), part(b, -dx, -dy));
            best = best.max(p.iter().zip(&q).map(|(x, y)| x * y).sum::<f32>() / p.len() as f32);
        }
    }
    let o: f32 = a.edges.iter().zip(&b.edges).map(|(x, y)| x * y).sum();
    (0.55 * best + 0.45 * o).max(0.0)
}

const SPAN: f64 = 10.0; // một nhóm dài tối đa (giây)
const SPLIT: f32 = 0.46;

/// Gom ảnh trùng: chụp liền nhau trong `window` giây trên cùng máy và nội dung giống nhau. shots: (giờ chụp, máy, chữ ký).
/// -> các nhóm, mỗi nhóm là số thứ tự ảnh theo giờ chụp.
pub fn groups(shots: &[(f64, &str, &Sign)], window: f64) -> Vec<Vec<usize>> {
    let mut order: Vec<usize> = (0..shots.len()).collect();
    order.sort_by(|a, b| shots[*a].1.cmp(shots[*b].1).then(shots[*a].0.total_cmp(&shots[*b].0)).then(a.cmp(b)));
    let mut out: Vec<Vec<usize>> = vec![];
    for i in order {
        let (t, cam, s) = shots[i];
        if let Some(g) = out.last_mut() {
            let (first, last) = (shots[g[0]], shots[g[g.len() - 1]]);
            if last.1 == cam && t - first.0 <= SPAN && t - last.0 <= window && alike(last.2, s) >= SPLIT {
                g.push(i);
                continue;
            }
        }
        out.push(vec![i]);
    }
    out
}

// ------------------------------------------------------------ quyết định
/// Mắt của các khuôn mặt chính, 0 nhắm hẳn, từ 50 là mở. None: không có mặt nào chấm được.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Gaze {
    pub open: Option<f32>, // người nhắm nhất
    pub calm: Option<f32>, // người nhắm nhất trong số không đang biểu cảm mạnh
    pub smile: Option<f32>,
}

impl Gaze {
    pub fn pack(&self) -> Vec<f32> {
        [self.open, self.calm, self.smile].map(|v| v.unwrap_or(-1.0)).to_vec()
    }
    pub fn unpack(v: &[f32]) -> Option<Gaze> {
        let [a, b, c] = *v else { return None };
        let some = |v: f32| (v >= 0.0).then_some(v);
        Some(Gaze { open: some(a), calm: some(b), smile: some(c) })
    }
    /// Số dùng để xét theo tiêu chí.
    pub fn value(&self, r: &Rules) -> Option<f32> {
        if !r.blink { None } else if r.emotion { self.calm } else { self.open }
    }
    pub fn fails(&self, r: &Rules) -> Option<(Why, String)> {
        let (v, min) = (self.value(r)?, r.eyes?);
        (v < min).then(|| (Why::Eyes, format!("mắt nhắm, lim dim (mở {v:.0}, cần {min:.0})")))
    }
}

/// Tấm nào chớp mắt so với tấm mở mắt nhất trong nhóm.
pub fn blinks(all: &[Option<f32>]) -> Vec<bool> {
    let top = all.iter().flatten().copied().fold(0.0, f32::max);
    all.iter().map(|v| top >= 25.0 && v.is_some_and(|v| v < 0.72 * top)).collect()
}

/// Các tiêu chí ở cột lọc.
#[derive(Clone, Debug, PartialEq)]
pub struct Rules {
    pub whole: bool,                // loại ảnh chủ thể bị cắt đầu, cắt chân
    pub subject: Option<f32>,       // loại ảnh chủ thể mờ hơn mức này
    pub face: Option<f32>,          // loại ảnh mặt mờ hơn mức này
    pub need_face: bool,            // loại ảnh không có mặt người
    pub light: bool,                // loại ảnh cháy sáng, quá tối
    pub best: bool,                 // ảnh trùng: chỉ giữ tấm đẹp nhất
    pub blink: bool,                // chọn tấm đẹp trong một nhóm: tấm chớp mắt xếp sau
    pub emotion: bool,              // không xét mắt của người đang hét, cười to
    pub eyes: Option<f32>,          // loại hẳn ảnh mắt mở ít hơn mức này
}

impl Default for Rules {
    fn default() -> Rules {
        Rules { whole: true, subject: Some(30.0), face: None, need_face: false, light: true, best: false, blink: true, emotion: true, eyes: None }
    }
}

/// Vì sao một ảnh bị loại.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Why {
    NoFace,
    Cut,
    Face,
    Subject,
    Eyes,
    Light,
    Twin,
    Kind,  // loại khoảnh khắc người dùng không lấy
    Extra, // ngoài số ảnh muốn lấy
}

impl Report {
    /// Điểm tổng, càng cao càng đẹp: để chọn tấm giữ lại trong nhóm ảnh trùng.
    pub fn score(&self) -> f32 {
        let mut s = self.sharp();
        s += if self.faces.is_empty() { 0.0 } else { 8.0 };
        s -= if self.whole == Some(false) { 10.0 } else { 0.0 };
        s - self.hot * 60.0 - self.dark * 40.0 - (self.light - 55.0).abs() * 0.15
    }

    /// Độ nét chung của chủ thể và khuôn mặt.
    pub fn sharp(&self) -> f32 {
        0.55 * self.subject + 0.45 * self.face.unwrap_or(self.subject * 0.8)
    }

    /// Lý do đầu tiên khiến ảnh bị loại, và câu giải thích cho người dùng.
    pub fn fails(&self, r: &Rules) -> Option<(Why, String)> {
        if r.need_face && self.faces.is_empty() {
            return Some((Why::NoFace, "không có mặt người".into()));
        }
        if r.whole && self.whole == Some(false) {
            let part: Vec<_> = [(1, "cắt đầu"), (2, "cắt chân"), (4, "cắt ở mép bên")].iter().filter(|t| self.cut & t.0 != 0).map(|t| t.1).collect();
            return Some((Why::Cut, format!("chủ thể bị {}", if part.is_empty() { "mép khung cắt".into() } else { part.join(", ") })));
        }
        if let (Some(min), Some(f)) = (r.face, self.face) {
            if f < min {
                return Some((Why::Face, format!("mặt mờ (nét {f:.0}, cần {min:.0})")));
            }
        }
        if let Some(min) = r.subject.filter(|m| self.subject < *m) {
            return Some((Why::Subject, format!("chủ thể mờ (nét {:.0}, cần {min:.0})", self.subject)));
        }
        if r.light && self.hot > 0.35 {
            return Some((Why::Light, format!("cháy sáng {:.0} %", self.hot * 100.0)));
        }
        if r.light && self.light < 8.0 {
            return Some((Why::Light, "quá tối".into()));
        }
        None
    }
}
