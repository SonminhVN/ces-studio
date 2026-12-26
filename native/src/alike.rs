//! Khớp màu theo ảnh mẫu: đo màu của bộ ảnh người dùng ưng ý thành một hồ sơ, rồi tự đặt Temp, Tint, Color Mixer (và Exposure) để ảnh khác gần giống.
//! Cùng phép tính với autoedit/engine/colormatch.py; lý do của từng mức nằm ở đó.
use crate::flicker::solve;
use crate::mixer::{bands, hsv, weights, wrap, Band, CENTERS, MIN_FRAC};
use crate::photo::{light, render, Edit};
use crate::plane::{percentile, Plane};

pub const SIDE: usize = 600;
const SOLVE: usize = 420;
const LIMITS: [f64; 3] = [40.0, 50.0, 30.0]; // Hue, Saturation, Luminance
const SOFT: [f64; 3] = [8.0, 0.25, 2.5];
const SOFT_WB: [f64; 2] = [2.5, 5.0]; // Tint chặt hơn Temp
const GUARD: [[f64; 2]; 3] = [[2.0, 4.0], [1.5, 2.0], [1.0, 1.0]]; // kênh đỏ, cam là da người: khó xoay hơn
const RIDGE: [f64; 3] = [0.002, 1e-6, 5e-4];
const CALM: f64 = 1.5; // chênh trong ngần này độ lệch chuẩn của bộ ảnh mẫu thì coi là đã đúng tông

/// Số đo màu của một ảnh.
#[derive(Clone, Debug)]
pub struct Stats {
    pub bands: [Band; 8],
    pub grey: [f64; 2], // a, b trung bình của các vùng gần trung tính
    pub light: f64,
}

/// Hồ sơ màu của một bộ ảnh. spread: độ dao động tự nhiên của từng kênh (sắc độ, độ đậm, độ sáng) và của vùng trung tính.
#[derive(Clone, Debug)]
pub struct Tone {
    pub all: Stats,
    pub spread: [[f64; 3]; 8],
    pub grey_spread: [f64; 2],
}

pub const SPREAD: [f64; 3] = [3.0, 0.03, 2.0];
pub const GREY_SPREAD: [f64; 2] = [1.0, 1.0];

/// Khớp mạnh cỡ nào (0..1), khớp những gì.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Want {
    pub force: f64,
    pub wb: bool,
    pub hsl: bool,
    pub light: bool,
}

fn lab_of(p: &Plane) -> Vec<[f32; 3]> {
    p.v.chunks_exact(3).map(|q| crate::plane::lab([q[0], q[1], q[2]])).collect()
}

/// Điểm gần trung tính, không quá tối, quá sáng.
fn grey(lab: &[[f32; 3]]) -> Vec<bool> {
    let c: Vec<f32> = lab.iter().map(|q| q[1].hypot(q[2])).collect();
    let m: Vec<bool> = lab.iter().zip(&c).map(|(q, c)| *c < 12.0 && q[0] > 20.0 && q[0] < 92.0).collect();
    if m.iter().filter(|m| **m).count() >= 50 { return m }
    let low = percentile(&mut c.clone(), 10.0);
    c.iter().map(|c| *c < low).collect()
}

fn mean_ab(lab: &[[f32; 3]], m: &[bool]) -> [f64; 2] {
    let (mut s, mut n) = ([0f64; 2], 0.0);
    lab.iter().zip(m).filter(|q| *q.1).for_each(|(q, _)| { s[0] += q[1] as f64; s[1] += q[2] as f64; n += 1.0 });
    s.map(|v| v / f64::max(n, 1.0))
}

pub fn measure(p: &Plane) -> Stats {
    let mut p = if p.long() > SIDE { p.fit(SIDE) } else { p.clone() };
    p.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
    let lab = lab_of(&p);
    Stats { bands: bands(&p), grey: mean_ab(&lab, &grey(&lab)), light: percentile(&mut lab.iter().map(|q| q[0]).collect::<Vec<_>>(), 50.0) as f64 }
}

fn median(mut v: Vec<f64>) -> f64 {
    v.sort_by(f64::total_cmp);
    let n = v.len();
    if n == 0 { 0.0 } else { (v[(n - 1) / 2] + v[n / 2]) / 2.0 }
}

/// Gộp số đo nhiều ảnh mẫu thành hồ sơ.
pub fn gather(all: &[Stats]) -> Tone {
    let n = all.len().max(1) as f64;
    let bands: [Band; 8] = std::array::from_fn(|i| {
        let sum = |f: &dyn Fn(&Band) -> f64| all.iter().map(|s| s.bands[i].part * f(&s.bands[i])).sum::<f64>();
        let whole = sum(&|_| 1.0);
        if whole <= 0.0 { return Band { hue: CENTERS[i] as f64, ..Band::default() } }
        Band { part: whole / n, hue: sum(&|b| b.hue.to_radians().sin()).atan2(sum(&|b| b.hue.to_radians().cos())).to_degrees().rem_euclid(360.0), deep: sum(&|b| b.deep) / whole, light: sum(&|b| b.light) / whole }
    });
    let spread = std::array::from_fn(|i| {
        let some: Vec<&Band> = all.iter().map(|s| &s.bands[i]).filter(|b| b.part >= MIN_FRAC).collect();
        if some.len() < 3 { return SPREAD }
        let mad = |f: &dyn Fn(&Band) -> f64| 1.4826 * median(some.iter().map(|b| f(b).abs()).collect());
        [mad(&|b| wrap(b.hue - bands[i].hue)), mad(&|b| b.deep - bands[i].deep), mad(&|b| b.light - bands[i].light)]
    });
    let grey_spread = if all.len() < 3 { GREY_SPREAD } else { [0, 1].map(|k| { let m = median(all.iter().map(|s| s.grey[k]).collect()); 1.4826 * median(all.iter().map(|s| (s.grey[k] - m).abs()).collect()) }) };
    Tone { all: Stats { bands, grey: [0, 1].map(|k| all.iter().map(|s| s.grey[k]).sum::<f64>() / n), light: all.iter().map(|s| s.light).sum::<f64>() / n }, spread, grey_spread }
}

fn calm(d: f64, sd: f64) -> f64 {
    d.signum() * (d.abs() - CALM * sd).max(0.0)
}

fn shown(p: &Plane, e: &Edit) -> Plane {
    Plane { v: render(&p.v, p.w, p.h, e).iter().map(|v| v.clamp(0.0, 1.0)).collect(), ..*p }
}

/// Exposure để độ sáng giữa khung bằng ảnh mẫu.
fn exposure(p: &Plane, e: &Edit, want: f64) -> f32 {
    let mut ev = e.exposure as f64;
    let at = |ev: f64| measure(&shown(p, &Edit { exposure: ev as f32, ..e.clone() })).light;
    for _ in 0..4 {
        let now = at(ev);
        if (want - now).abs() < 0.8 { break }
        let slope = (at(ev + 0.25) - now) / 0.25;
        if slope <= 0.5 { break }
        ev = (ev + ((want - now) / slope).clamp(-0.7, 0.7)).clamp(-2.5, 2.5);
    }
    ev as f32
}

/// Temp, Tint để các vùng gần trung tính giống ảnh mẫu. Vùng đó chọn một lần trên ảnh chưa chỉnh rồi giữ cố định.
fn balance(p: &Plane, e: &Edit, r: &Tone, force: f64) -> (f32, f32) {
    let m = grey(&lab_of(&shown(p, e)));
    let at = |t: f64, n: f64| mean_ab(&lab_of(&shown(p, &Edit { temp: t as f32, tint: n as f32, ..e.clone() })), &m);
    let (t0, n0) = (e.temp as f64, e.tint as f64);
    let (mut t, mut n) = (t0, n0);
    let mut now = at(t, n);
    let want = [0, 1].map(|k| now[k] + SOFT_WB[k] * (calm(r.all.grey[k] - now[k], r.grey_spread[k]) / SOFT_WB[k]).tanh() * force);
    for _ in 0..4 {
        let off = [want[0] - now[0], want[1] - now[1]];
        if off[0].abs().max(off[1].abs()) < 0.4 { break }
        let (a, b) = (at(t + 4.0, n), at(t, n + 4.0));
        let [[p, q], [s, u]] = [[(a[0] - now[0]) / 4.0, (b[0] - now[0]) / 4.0], [(a[1] - now[1]) / 4.0, (b[1] - now[1]) / 4.0]];
        let d = p * u - q * s;
        if d.abs() < 1e-9 { break }
        let step = [(u * off[0] - q * off[1]) / d, (p * off[1] - s * off[0]) / d].map(|v| v.clamp(-25.0, 25.0));
        t = (t + step[0]).clamp((t0 - 40.0).max(-100.0), (t0 + 40.0).min(100.0));
        n = (n + step[1]).clamp((n0 - 40.0).max(-100.0), (n0 + 40.0).min(100.0));
        now = at(t, n);
    }
    (t.round_ties_even() as f32, n.round_ties_even() as f32)
}

/// 24 thanh Color Mixer: Gauss-Newton trên các điểm có màu của ảnh chưa chỉnh Color Mixer, đo lại đúng những điểm đó ở mỗi vòng.
fn mixer(p: &Plane, e: &Edit, r: &Tone, force: f64) -> [f32; 24] {
    let first = shown(p, e);
    let seen: Vec<(usize, [f32; 8], f64)> = first.v.chunks_exact(3).enumerate().filter_map(|(i, q)| { let [h, s, v] = hsv(q); (s >= 0.12 && (0.08..=0.995).contains(&v)).then(|| (i, weights(h), s as f64)) }).collect();
    let mut out = [0f32; 24];
    if seen.len() < 50 { return out }
    let all = (p.w * p.h) as f64;
    let mut whole = [0f64; 8];
    let mut a = [[[0f64; 8]; 8]; 3]; // mỗi nấc của thanh j đổi số đo của kênh i bao nhiêu
    for (_, m, s) in &seen {
        for i in 0..8 {
            let w = m[i] as f64 * s;
            if w == 0.0 { continue }
            whole[i] += w;
            for j in 0..8 { let mj = m[j] as f64; a[0][i][j] += w * mj * 0.30; a[1][i][j] += w * mj * s / 100.0; a[2][i][j] += w * mj * 22.0 * s.sqrt() / 100.0 }
        }
    }
    a.iter_mut().for_each(|a| a.iter_mut().zip(whole).for_each(|(r, w)| r.iter_mut().for_each(|v| *v /= w.max(1e-6))));
    let stats = |q: &Plane| -> [[f64; 3]; 8] {
        let mut o = [[0f64; 4]; 8];
        let lab = light(&q.v, q.w, q.h).1;
        for (at, m, s) in &seen {
            let [h, deep, _] = hsv(&q.v[at * 3..][..3]);
            let (sin, cos) = (h as f64).to_radians().sin_cos();
            for i in 0..8 { let w = m[i] as f64 * s; if w > 0.0 { o[i][0] += w * sin; o[i][1] += w * cos; o[i][2] += w * deep as f64; o[i][3] += w * lab[at * 2] as f64 } }
        }
        std::array::from_fn(|i| if whole[i] < 1e-6 { [0.0; 3] } else { [o[i][0].atan2(o[i][1]).to_degrees().rem_euclid(360.0), o[i][2] / whole[i], o[i][3] / whole[i]] })
    };
    let start = stats(&first);
    let part = whole.map(|w| if w < 1e-6 { 0.0 } else { w / all });
    let trust: [f64; 8] = std::array::from_fn(|i| if part[i] >= MIN_FRAC && r.all.bands[i].part >= MIN_FRAC && start[i][1] > 0.02 { part[i] / (part[i] + 0.01) } else { 0.0 });
    if trust.iter().all(|t| *t == 0.0) { return out }
    // ảnh mẫu thường khác cảnh: chênh lệch lớn phần nhiều do nội dung khác, nên nén mềm về mức mà một tông màu hay tạo ra
    let soft = |x: f64, k: usize| SOFT[k] * (x / SOFT[k]).tanh() * force;
    let want: [[f64; 3]; 8] = std::array::from_fn(|i| {
        let (b, [h, s, l], sd) = (&r.all.bands[i], start[i], r.spread[i]);
        [h + soft(calm(wrap(b.hue - h), sd[0]), 0), s * (1.0 + soft(calm(b.deep - s, sd[1]) / s.max(1e-3), 1)), l + soft(calm(b.light - l, sd[2]), 2)]
    });
    let mut v = [[0f64; 8]; 3];
    let mut now = start;
    for turn in 0..3 {
        let mut moved = 0f64;
        for t in 0..3 {
            let d: [f64; 8] = std::array::from_fn(|i| { let d = want[i][t] - now[i][t]; if trust[i] == 0.0 { 0.0 } else if t == 0 { wrap(d) } else { d } });
            let ridge = |j: usize| RIDGE[t] * GUARD[t].get(j).copied().unwrap_or(1.0);
            let (mut m, mut b) = (vec![0.0; 64], vec![[0.0]; 8]);
            for i in 0..8 { for j in 0..8 { for k in 0..8 { m[i * 8 + j] += a[t][k][i] * trust[k] * a[t][k][j] } b[i][0] += a[t][j][i] * trust[j] * d[j] } m[i * 9] += ridge(i); b[i][0] -= ridge(i) * v[t][i] }
            let s = solve(m, 8, b);
            for j in 0..8 { let n = (v[t][j] + s[j][0]).clamp(-LIMITS[t], LIMITS[t]); moved = moved.max((n - v[t][j]).abs()); v[t][j] = n }
        }
        if moved < 1.0 || turn == 2 { break }
        let f = |t: usize| v[t].map(|x| x as f32);
        now = stats(&shown(p, &Edit { hue: f(0), sat: f(1), lum: f(2), ..e.clone() }));
    }
    (0..24).for_each(|i| out[i] = v[i / 8][i % 8].round_ties_even() as f32);
    out
}

/// Thiết lập mới để ảnh (chưa chỉnh, đã cắt khung) có màu giống hồ sơ. Các thanh khác giữ nguyên.
pub fn fit_to(base: &Plane, e: &Edit, r: &Tone, w: &Want) -> Edit {
    let p = if base.long() > SOLVE { base.fit(SOLVE) } else { base.clone() };
    let mut e = Edit { hue: [0.0; 8], sat: [0.0; 8], lum: [0.0; 8], ..e.clone() };
    if w.light { e.exposure += ((exposure(&p, &e, r.all.light) - e.exposure) as f64 * w.force * 100.0).round() as f32 / 100.0 }
    if w.wb { (e.temp, e.tint) = balance(&p, &e, r, w.force) }
    if w.hsl {
        let m = mixer(&p, &e, r, w.force);
        (0..8).for_each(|i| (e.hue[i], e.sat[i], e.lum[i]) = (m[i], m[8 + i], m[16 + i]));
    }
    e
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_photo_moves_toward_the_sample() {
        // cỏ xanh, da, tường xám; bản mẫu là chính ảnh đó đã chỉnh
        let p = Plane::new(300, 200, 3, (0..60_000).flat_map(|i| { let (x, k) = (i % 300, ((i * 37) % 50) as f32 / 400.0); if x < 120 { [0.20 + k, 0.45 + k, 0.22 + k] } else if x < 200 { [0.75 + k, 0.55 + k, 0.42 + k] } else { [0.5 + k, 0.5 + k, 0.5 + k] } }).collect());
        let made = Edit { temp: 12.0, sat: [0.0, 0.0, 10.0, 20.0, 0.0, 0.0, 0.0, 0.0], hue: [0.0, 0.0, 0.0, -20.0, 0.0, 0.0, 0.0, 0.0], ..Default::default() };
        let tone = gather(&[measure(&shown(&p, &made))]);
        let e = fit_to(&p, &Edit::default(), &tone, &Want { force: 1.0, wb: true, hsl: true, light: false });
        let off = |e: &Edit| { let s = measure(&shown(&p, e)); (wrap(s.bands[3].hue - tone.all.bands[3].hue).abs(), (s.grey[1] - tone.all.grey[1]).abs()) };
        let (a, b) = (off(&Edit::default()), off(&e));
        assert!(b.0 < a.0 * 0.8 && b.1 < a.1, "{a:?} -> {b:?}, {e:?}");
        let still = fit_to(&p, &Edit::default(), &gather(&[measure(&p)]), &Want { force: 1.0, wb: true, hsl: true, light: true });
        assert_eq!(still, Edit::default(), "đã đúng tông thì không đụng tới");
    }
}
