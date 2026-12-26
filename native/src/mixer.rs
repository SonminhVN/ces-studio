//! Auto của Color Mixer: đo tám kênh màu của ảnh rồi đặt các thanh Hue, Saturation, Luminance cho màu cân đối. Cùng phép tính với auto_balance
//! trong autoedit/engine/colormatch.py và mixer trong autoedit/engine/ai_tone.py.
use crate::photo::{light, render, Edit, Mark, HUE, LUM, SAT};
use crate::plane::{percentile, Plane};

pub(crate) const CENTERS: [f32; 9] = [0.0, 30.0, 60.0, 120.0, 180.0, 240.0, 270.0, 300.0, 360.0]; // đỏ, cam, vàng, lục, ngọc, lam, tím, hồng, đỏ
const SIDE: usize = 420;
pub(crate) const MIN_FRAC: f64 = 0.004;
const KNOWN: [f64; 8] = [2.0, 25.0, 52.0, 105.0, 185.0, 215.0, 270.0, 320.0]; // màu nhớ
const DEEP: (f64, f64) = (0.28, 0.55);
const BRIGHT: [(f64, f64); 8] = [(38.0, 58.0), (56.0, 76.0), (60.0, 84.0), (38.0, 62.0), (44.0, 72.0), (36.0, 64.0), (34.0, 62.0), (40.0, 66.0)];
/// Sân cỏ buổi tối: (màu nhớ, khoảng độ đậm, khoảng độ sáng). NaN: dùng màu nhớ chung.
const NIGHT: [Option<(f64, (f64, f64), (f64, f64))>; 8] = [
    Some((f64::NAN, (0.38, 0.58), (40.0, 55.0))), Some((f64::NAN, (0.36, 0.61), (45.0, 64.0))), Some((78.0, (0.60, 0.75), (59.0, 70.0))),
    Some((98.0, (0.56, 0.68), (38.0, 62.0))), Some((200.0, (0.46, 0.57), (15.0, 34.0))), Some((224.0, (0.50, 0.66), (18.0, 40.0))), None, None,
];

/// Một kênh màu: phần ảnh, sắc độ, độ đậm, độ sáng trung bình.
#[derive(Clone, Copy, Debug, Default)]
pub struct Band {
    pub part: f64,
    pub hue: f64,
    pub deep: f64,
    pub light: f64,
}

/// Sắc độ 0..360, độ đậm, độ rực 0..1.
pub fn hsv(p: &[f32]) -> [f32; 3] {
    let [r, g, b] = [p[0], p[1], p[2]].map(|v| v.clamp(0.0, 1.0));
    let (top, low) = (r.max(g).max(b), r.min(g).min(b));
    let d = top - low;
    let k = 60.0 / (d + f32::EPSILON);
    let h = if top == r { (g - b) * k } else if top == g { (b - r) * k + 120.0 } else { (r - g) * k + 240.0 };
    [if h < 0.0 { h + 360.0 } else { h }, d / (top + f32::EPSILON), top]
}

/// Sắc độ này thuộc về tám kênh màu mỗi kênh bao nhiêu.
pub(crate) fn weights(h: f32) -> [f32; 8] {
    let i = (0..8).rev().find(|i| CENTERS[*i] <= h).unwrap_or(0);
    let f = (h - CENTERS[i]) / (CENTERS[i + 1] - CENTERS[i]);
    let mut w = [0.0; 8];
    w[i] = 1.0 - f;
    w[(i + 1) % 8] += f;
    w
}

pub fn bands(p: &Plane) -> [Band; 8] {
    let lab = light(&p.v, p.w, p.h).1;
    let mut sum = [[0f64; 5]; 8]; // trọng số, sin, cos, độ đậm, độ sáng
    for (q, l) in p.v.chunks_exact(3).zip(lab.chunks_exact(2)) {
        let [h, s, v] = hsv(q);
        if s < 0.12 || !(0.08..=0.995).contains(&v) {
            continue;
        }
        let (sin, cos) = h.to_radians().sin_cos();
        for (i, f) in weights(h).into_iter().enumerate().filter(|w| w.1 > 0.0) {
            let w = (f * s) as f64;
            for (o, v) in sum[i].iter_mut().zip([1.0, sin as f64, cos as f64, s as f64, l[0] as f64]) {
                *o += w * v;
            }
        }
    }
    let n = (p.w * p.h) as f64;
    std::array::from_fn(|i| {
        let [w, sin, cos, s, l] = sum[i];
        if w < 1e-6 { Band { hue: CENTERS[i] as f64, ..Band::default() } } else { Band { part: w / n, hue: sin.atan2(cos).to_degrees().rem_euclid(360.0), deep: s / w, light: l / w } }
    })
}

/// Ảnh giống sân cỏ buổi tối cỡ nào, 0..1.
pub fn night(p: &Plane, b: &[Band; 8]) -> f64 {
    let some: Vec<f32> = (0..p.h).step_by(3).flat_map(|y| (0..p.w).step_by(3).flat_map(move |x| (0..3).map(move |c| (y * p.w + x) * 3 + c))).map(|i| p.v[i]).collect();
    let n = some.len() / 3;
    let mut l: Vec<f32> = light(&some, n, 1).1.iter().step_by(2).copied().collect();
    let dark = percentile(&mut l, 25.0) as f64;
    ((32.0 - dark) / 12.0).clamp(0.0, 1.0) * ((b[2].part + b[3].part - 0.04) / 0.05).clamp(0.0, 1.0)
}

pub(crate) fn wrap(d: f64) -> f64 {
    (d + 180.0).rem_euclid(360.0) - 180.0
}

/// Các thanh Color Mixer cho màu cân đối, tính trên ảnh đã áp e (không kể phần Color Mixer của e). -> 24 số: Hue, Saturation, Luminance.
pub fn balance(rgb: &Plane, e: &Edit) -> [f32; 24] {
    let small = rgb.fit(SIDE);
    let plain = Edit { hue: [0.0; 8], sat: [0.0; 8], lum: [0.0; 8], ..e.clone() };
    let now = Plane { v: render(&small.v, small.w, small.h, &plain).iter().map(|v| v.clamp(0.0, 1.0)).collect(), ..small };
    let b = bands(&now);
    let dusk = night(&now, &b);
    let mut out = [0f32; 24];
    for i in 0..8 {
        let Band { part, hue, deep, light } = b[i];
        if part < 2.0 * MIN_FRAC || deep <= 0.05 {
            continue;
        }
        let (own, sat, lum) = NIGHT[i].unwrap_or((f64::NAN, DEEP, BRIGHT[i]));
        let blend = |p: (f64, f64), q: (f64, f64)| (p.0 + (q.0 - p.0) * dusk, p.1 + (q.1 - p.1) * dusk);
        let (sat, lum) = (blend(DEEP, sat), blend(BRIGHT[i], lum));
        let known = if own.is_nan() { 0.0 } else { dusk };
        let d = wrap(if known < 0.5 { KNOWN[i] } else { own } - hue);
        let most = 6.0 + 6.0 * known;
        let turn = if d.abs() <= 20.0 + 25.0 * known { (d * (0.35 + 0.25 * known)).clamp(-most, most) } else { 0.0 };
        let pull = |x: f64, r: (f64, f64)| (x.clamp(r.0, r.1) - x) * (0.5 + 0.25 * dusk);
        let (s, l) = (pull(deep, sat), pull(light, lum));
        if turn.abs() > 0.5 {
            out[i] = (turn / 0.30).clamp(-40.0, 40.0).round_ties_even() as f32;
        }
        if s.abs() > 0.01 {
            out[8 + i] = (s / deep * 100.0).clamp(-30.0, 30.0).round_ties_even() as f32;
        }
        if l.abs() > 0.5 {
            out[16 + i] = (l / (0.22 * deep.sqrt())).clamp(-20.0, 20.0).round_ties_even() as f32;
        }
    }
    out
}

// ------------------------------------------------------------ Auto bấm lại không cộng dồn
/// Trả các thanh về số trước khi Auto kéo; thanh nào người dùng đã kéo lại thì giữ.
pub fn undo(e: &mut Edit, marks: Vec<Mark>) {
    for (k, mine, last) in marks {
        if (e.get(k as usize) - last).abs() < 0.5 {
            e.set(k as usize, mine);
        }
    }
}

/// Ghi lại các thanh trong `which` đã đổi từ a sang b.
pub fn marks(a: &Edit, b: &Edit, which: impl Iterator<Item = usize>) -> Vec<Mark> {
    which.map(|k| (k as u8, a.get(k), b.get(k))).filter(|m| (m.1 - m.2).abs() > 1e-6).collect()
}

/// Mức nâng da hết cỡ: Luminance của kênh cam và đỏ.
pub const SKIN: [(usize, f32); 2] = [(LUM + 1, 60.0), (LUM, 18.0)];

/// Cộng phần nâng da `up` lên số hiện có, cả hai phần tự động gộp lại không quá SKIN.
pub fn on_top(user: &Edit, now: &Edit, up: &[(usize, f32)]) -> Vec<(usize, f32)> {
    up.iter()
        .map(|&(k, d)| {
            let (have, most) = (now.get(k), SKIN.iter().find(|s| s.0 == k).map_or(0.0, |s| s.1));
            (k, have.max((have + d).min(user.get(k) + most).min(100.0)))
        })
        .collect()
}

/// Auto của Color Mixer -> thiết lập mới. Phần nâng da của AI Auto Tone, nếu có, được cộng lại lên trên.
pub fn mixer(rgb: &Plane, e: &Edit) -> Edit {
    let mut plain = e.clone();
    undo(&mut plain, e.auto_lum.clone());
    let mut mine = plain.clone();
    undo(&mut mine, plain.auto_mix.clone());
    let got = balance(rgb, &plain);
    let mut out = Edit { auto_mix: vec![], auto_lum: vec![], ..plain.clone() };
    got.iter().enumerate().for_each(|(i, v)| out.set(HUE + i, *v));
    out.auto_mix = marks(&mine, &out, HUE..HUE + 24);
    if !e.auto_lum.is_empty() {
        let had: Vec<usize> = e.auto_lum.iter().map(|m| m.0 as usize).collect();
        let base = out.clone();
        let up: Vec<_> = SKIN.iter().filter(|s| had.contains(&s.0)).map(|s| (s.0, e.get(s.0) - plain.get(s.0))).collect();
        for (k, v) in on_top(&mine, &base, &up) {
            out.set(k, v);
        }
        for k in had.into_iter().filter(|k| *k < HUE) {
            out.set(k, e.get(k));
        }
        out.auto_lum = marks(&base, &out, 0..36);
    }
    out
}

const _: () = assert!(HUE + 8 == SAT && SAT + 8 == LUM);
