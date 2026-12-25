//! Vòng dò của Auto Tone: tìm Exposure, Contrast, Highlights, Shadows, Whites, Blacks (rồi Vibrance) để số đo của ảnh nhỏ gần các đích
//! nhất. Mỗi lần thử là dựng lại cả ảnh nhỏ và đo, khoảng trăm lần một ảnh, nên cả vòng nằm trọn ở đây. Bản numpy cho cùng kết quả:
//! _search trong autoedit/engine/develop.py.
use crate::dev::{ces_dev, ces_dev_lum, clip, colour, contrast, lab_to_lin, levels, lin_to_lab, load, load1, Params, N, Fast};
use crate::tone::levels_of;
use crate::{cores, plane::mirror, pool, P};
use rayon::prelude::*;
use std::ptr::null;

const KEYS: usize = 6; // exposure, highlights, shadows, whites, blacks, contrast
type Set = [f64; KEYS];

/// Đích và cách chấm điểm. NaN: không có đích đó.
struct Goal {
    med: f64,
    p25: f64,
    p75: f64,
    p995: f64,
    p005: f64,
    spread: f64,
    clip: f64,
    hot: f64,
    skin: f64,
    face: f64,
    top: f64,
    frame: f64,
}

/// Trung bình quanh mỗi điểm trong ô (2r+1)², mép ảnh soi gương như cv2.boxFilter.
fn blur(src: &[f32], w: usize, h: usize, r: usize) -> Vec<f32> {
    let (n, k) = (2 * r + 1, 1.0 / ((2 * r + 1) * (2 * r + 1)) as f32);
    let mut across = vec![0f32; w * h];
    crate::each_row(&mut across, w, w, |y, out| {
        let row = &src[y * w..][..w];
        let pad: Vec<f32> = (0..w + 2 * r).map(|i| row[mirror(i as isize - r as isize, w)]).collect();
        for j in 0..n {
            for (o, p) in out.iter_mut().zip(&pad[j..j + w]) {
                *o += p;
            }
        }
    });
    let mut out = vec![0f32; w * h];
    let (to, line) = (P::new(out.as_mut_ptr(), (w * 4) as isize), |y: isize| &across[mirror(y, h) * w..][..w]);
    crate::spread(w, h, |y0, y1| {
        let mut sum = vec![0f32; w];
        for y in y0 as isize - r as isize..=(y0 + r) as isize {
            sum.iter_mut().zip(line(y)).for_each(|(s, v)| *s += v);
        }
        for y in y0..y1 {
            // SAFETY: mỗi dòng của out chỉ thuộc một phần
            let o = unsafe { to.row_mut(y, w) };
            let (new, old) = (line((y + r + 1) as isize), line(y as isize - r as isize));
            for (((o, s), a), b) in o.iter_mut().zip(&mut sum).zip(new).zip(old) {
                *o = *s * k;
                *s += a - b;
            }
        }
    });
    out
}

/// Làm mượt giữ cạnh, ảnh dẫn là chính nó (guided trong develop.py).
pub(crate) fn guided(l: &[f32], w: usize, h: usize, r: usize, eps: f32) -> Vec<f32> {
    let (a, mut b) = guided_parts(l, w, h, r, eps);
    for ((b, a), l) in b.iter_mut().zip(&a).zip(l) {
        *b += a * l;
    }
    b
}

/// Hai hệ số a, b của guided: kết quả = a * ảnh + b.
pub(crate) fn guided_parts(l: &[f32], w: usize, h: usize, r: usize, eps: f32) -> (Vec<f32>, Vec<f32>) {
    let m = blur(l, w, h, r);
    let square: Vec<f32> = l.iter().map(|v| v * v).collect();
    let mut a = blur(&square, w, h, r);
    let mut b = vec![0f32; w * h];
    for ((a, b), m) in a.iter_mut().zip(b.iter_mut()).zip(&m) {
        let v = *a - m * m;
        *a = v / (v + eps);
        *b = m - *a * m;
    }
    (blur(&a, w, h, r), blur(&b, w, h, r))
}

/// Phân vị q (0..1) nội suy tuyến tính như numpy. v bị xếp lại thứ tự.
fn quantile(v: &mut [f32], q: f64) -> f64 {
    v.sort_unstable_by(f32::total_cmp);
    let at = q * (v.len() - 1) as f64;
    let i = at as usize;
    let (a, b) = (v[i] as f64, v[(i + 1).min(v.len() - 1)] as f64);
    a + (b - a) * (at - i as f64)
}

/// Các bước chung của một ảnh, tính một lần rồi dùng cho mọi lần thử.
struct Shot<'a> {
    src: *const f32,
    ss: isize,
    w: usize,
    h: usize,
    base: &'a Params,
    r: usize,
    eps: f32,
    faces: &'a [[f32; 4]],
    lit: Vec<(f64, Vec<f32>)>,          // theo exposure: ảnh Lab sau bước sáng
    soft: Vec<((f64, f64), Vec<f32>)>, // theo exposure, contrast: kênh sáng đã làm mượt
}
unsafe impl Sync for Shot<'_> {}

/// Số đo của một lần thử.
struct Seen {
    p005: f64,
    p25: f64,
    med: f64,
    p75: f64,
    p995: f64,
    clip: f64,
    colour: f64,
    hot: f64,
    face: Option<(f64, f64)>,
}

/// Dựng cả ảnh từ bản Lab (lab, w*h*3 số) và đo luôn: lum nhận độ sáng 0..100 từng điểm. -> (tổng độ đậm màu, số điểm cháy một kênh).
/// Không đổi sang sRGB rồi đổi ngược như khi hiện ảnh, vì số đo chỉ cần màu tuyến tính đã cắt về 0..1.
#[inline(always)]
unsafe fn render(p: &Params, lab: &[f32], soft: Option<&[f32]>, lum: &mut [f32]) -> (f64, u32) {
    let (mut sum, mut hot) = (0f64, 0u32);
    for (i, out) in lum.chunks_mut(N).enumerate() {
        let (at, n) = (i * N, out.len());
        let mut c = load(&lab[at * 3..(at + n) * 3]);
        let mut v = c[0];
        for q in v.iter_mut() {
            *q *= 0.01;
        }
        contrast(p, &mut v);
        let s = soft.map(|s| load1(&s[at..at + n]));
        levels(p, &mut v, s.as_ref());
        for k in 0..N {
            c[0][k] = clip(v[k]) * 100.0;
        }
        colour(p, &mut c, true);
        lab_to_lin(&mut c); // đã cắt về 0..1
        let mut one = [0u32; N];
        for k in 0..N {
            // 0,985 và 0,6 của sRGB
            one[k] = ((c[0][k].hi(c[1][k]).hi(c[2][k]) > 0.966_36) & (c[0][k].lo(c[1][k]).lo(c[2][k]) < 0.318_55)) as u32;
        }
        lin_to_lab(&mut c);
        let mut deep = [0f32; N];
        for k in 0..N {
            deep[k] = (c[1][k] * c[1][k] + c[2][k] * c[2][k]).sqrt();
        }
        out.copy_from_slice(&c[0][..n]);
        sum += deep[..n].iter().sum::<f32>() as f64;
        hot += one[..n].iter().sum::<u32>();
    }
    (sum, hot)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn render_avx2(p: &Params, lab: &[f32], soft: Option<&[f32]>, lum: &mut [f32]) -> (f64, u32) {
    render(p, lab, soft, lum)
}

impl Shot<'_> {
    fn params(&self, e: &Set, vib: f64) -> Params {
        // SAFETY: Params chỉ gồm số và hai con trỏ mượn của người gọi
        let mut p = unsafe { std::ptr::read(self.base) };
        for m in p.m.iter_mut() {
            *m *= 2f64.powf(e[0]) as f32;
        }
        p.plain = (p.plain != 0 && e[0] == 0.0) as i32;
        p.highlights = (e[1] / 100.0) as f32;
        p.shadows = (e[2] / 100.0) as f32;
        p.whites = (e[3] / 100.0) as f32;
        p.blacks = (e[4] / 100.0) as f32;
        p.contrast = (e[5] / 100.0) as f32;
        p.vib = (vib / 100.0) as f32;
        p
    }

    /// Tính sẵn các bước chung mà những lần thử này cần.
    unsafe fn ready(&mut self, sets: &[Set]) {
        let (w, h) = (self.w, self.h);
        let (mut lit, mut soft): (Vec<&Set>, Vec<&Set>) = (vec![], vec![]);
        for e in sets {
            if !self.lit.iter().any(|(k, _)| *k == e[0]) && !lit.iter().any(|o| o[0] == e[0]) {
                lit.push(e);
            }
            if (e[1] != 0.0 || e[2] != 0.0) && !self.soft.iter().any(|(k, _)| *k == (e[0], e[5])) && !soft.iter().any(|o| (o[0], o[5]) == (e[0], e[5])) {
                soft.push(e);
            }
        }
        let me = &*self;
        let light = |e: &Set| {
            let mut lab = vec![0f32; w * h * 3];
            ces_dev(me.src, me.ss, lab.as_mut_ptr(), (w * 12) as isize, null(), 0, null(), 0, w, h, &me.params(e, 0.0), 0);
            (e[0], lab)
        };
        let new: Vec<_> = if lit.len() < 2 { lit.into_iter().map(light).collect() } else { pool().install(|| lit.into_par_iter().map(light).collect()) };
        self.lit.extend(new);
        let me = &*self;
        let smooth = |e: &Set| {
            let lab = me.lit.iter().find(|(k, _)| *k == e[0]).unwrap().1.as_ptr();
            let mut l = vec![0f32; w * h];
            ces_dev_lum(lab, (w * 12) as isize, l.as_mut_ptr(), (w * 4) as isize, null(), 0, w, h, &me.params(e, 0.0), 0, 0.0);
            ((e[0], e[5]), guided(&l, w, h, me.r, me.eps))
        };
        let new: Vec<_> = if soft.len() < 2 { soft.into_iter().map(smooth).collect() } else { pool().install(|| soft.into_par_iter().map(smooth).collect()) };
        self.soft.extend(new);
    }

    /// Dựng ảnh với các thanh e rồi đo, trên một luồng. Phải gọi ready() trước.
    unsafe fn measure(&self, e: &Set, vib: f64, skin: bool) -> Seen {
        let (w, h, p) = (self.w, self.h, self.params(e, vib));
        let lab = &self.lit.iter().find(|(k, _)| *k == e[0]).unwrap().1[..];
        let soft = (e[1] != 0.0 || e[2] != 0.0).then(|| &self.soft.iter().find(|(k, _)| *k == (e[0], e[5])).unwrap().1[..]);
        let mut lum = vec![0f32; w * h];
        #[cfg(target_arch = "x86_64")]
        let (sum, hot) = if is_x86_feature_detected!("avx2") { render_avx2(&p, lab, soft, &mut lum) } else { render(&p, lab, soft, &mut lum) };
        #[cfg(not(target_arch = "x86_64"))]
        let (sum, hot) = render(&p, lab, soft, &mut lum);
        let st = levels_of(&lum, w, h);
        Seen {
            p005: st[0], p25: st[1], med: st[2], p75: st[3], p995: st[4], clip: st[5],
            colour: sum / (w * h) as f64, hot: hot as f64 / (w * h) as f64, face: if skin { self.skin(&lum) } else { None },
        }
    }

    /// (độ sáng giữa của các khuôn mặt, phần sáng của da), 0..1; None nếu mặt nào cũng quá nhỏ. Như face_lum, skin_lum trong ai_tone.py.
    fn skin(&self, lum: &[f32]) -> Option<(f64, f64)> {
        let (w, h) = (self.w as f64, self.h as f64);
        let core = |f: &[f32; 4]| {
            let [x, y, bw, bh] = f.map(|v| v as f64);
            [((x + bw * 0.2) * w) as isize, ((y + bh * 0.2) * h) as isize, ((x + bw * 0.8) * w) as isize, ((y + bh * 0.8) * h) as isize]
        };
        let pixels = |[x0, y0, x1, y1]: [isize; 4]| -> Vec<f32> {
            let inside = |v: isize, n: usize| v.clamp(0, n as isize) as usize;
            let (x0, x1) = (inside(x0, self.w), inside(x1, self.w));
            (inside(y0, self.h)..inside(y1, self.h)).flat_map(|y| (x0..x1).map(move |x| y * self.w + x)).map(|i| lum[i] * 0.01).collect()
        };
        let (mut mid, mut top, mut n, mut m) = (0.0, 0.0, 0.0, 0.0);
        let big = self.faces.iter().map(|f| f[2] * f[3]).fold(0f32, f32::max);
        for f in self.faces {
            let (b, area) = (core(f), (f[2] * f[3]) as f64);
            if b[2] - b[0] >= 2 && b[3] - b[1] >= 2 {
                let mut v = pixels(b);
                if !v.is_empty() {
                    mid += quantile(&mut v, 0.5) * area;
                    n += area;
                }
            }
            if f[2] * f[3] >= 0.3 * big {
                let mut v = pixels([b[0], b[1], b[2].max(b[0] + 1), b[3].max(b[1] + 1)]);
                if !v.is_empty() {
                    top += quantile(&mut v, 0.9) * area;
                    m += area;
                }
            }
        }
        (n > 0.0 && m > 0.0).then(|| (mid / n, top / m))
    }

    /// Lệch đích bao nhiêu (_tone_cost).
    unsafe fn cost(&self, e: &Set, t: &Goal) -> f64 {
        let s = self.measure(e, 0.0, !t.skin.is_nan() && !self.faces.is_empty());
        let over = |v: f64| v.max(0.0);
        let sq = |v: f64| v * v;
        let k = if s.face.is_some() { t.frame } else { 1.0 };
        let mut c = k * (40.0 * sq(s.med - t.med) + 25.0 * sq(s.p25 - t.p25)) + 25.0 * sq(s.p995 - t.p995) + 25.0 * sq(s.p005 - t.p005)
            + 8.0 * sq(s.p75 - s.p25 - t.spread) + 400.0 * sq(over(s.clip - t.clip));
        if let Some((face, skin)) = s.face {
            c += 150.0 * sq(skin - t.skin) + 150.0 * sq(face - t.face) + 1000.0 * sq(over(s.med - t.top));
        }
        if !t.hot.is_nan() {
            c += 4.0 * over(s.hot - t.hot);
        }
        if !t.p75.is_nan() {
            c += 15.0 * k * sq(s.p75 - t.p75);
        }
        c + 0.004 * e[0] * e[0] + 1.2e-5 * e[1..].iter().map(|v| v * v).sum::<f64>()
    }

    /// Chấm điểm nhiều lần thử cùng lúc, mỗi nhân một lần.
    unsafe fn costs(&mut self, sets: &[Set], t: &Goal) -> Vec<f64> {
        self.ready(sets);
        let me = &*self;
        if sets.len() < 2 {
            return sets.iter().map(|e| me.cost(e, t)).collect();
        }
        pool().install(|| sets.par_iter().map(|e| me.cost(e, t)).collect())
    }
}

/// src: ảnh nhỏ RGB float32 w x h. p: các thiết lập khác của ảnh (thanh Tone để 0). r, eps: độ mượt của Highlights, Shadows.
/// lims: 6 cặp (thấp nhất, cao nhất), steps: 6 bước đầu, theo thứ tự KEYS. goal: 13 số theo thứ tự trong Goal, số cuối là đích độ đậm
/// màu (NaN: không tìm Vibrance). faces: nf khung mặt chuẩn hoá (x, y, rộng, cao). out: 6 thanh (đã làm tròn như trên giao diện) và
/// Vibrance. -> số lần đã dựng thử.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_tone_fit(
    src: *const f32, ss: isize, w: usize, h: usize, p: *const Params, r: usize, eps: f32, lims: *const f64, steps: *const f64, rounds: usize,
    goal: *const f64, faces: *const f32, nf: usize, out: *mut f64,
) -> usize {
    let (lims, g) = (std::slice::from_raw_parts(lims, KEYS * 2), std::slice::from_raw_parts(goal, 13));
    let mut step: Set = std::ptr::read(steps as *const Set);
    let t = Goal {
        med: g[0], p25: g[1], p75: g[2], p995: g[3], p005: g[4], spread: g[5], clip: g[6], hot: g[7], skin: g[8], face: g[9], top: g[10], frame: g[11],
    };
    let faces = if nf == 0 { &[][..] } else { std::slice::from_raw_parts(faces as *const [f32; 4], nf) };
    let mut shot = Shot { src, ss, w, h, base: &*p, r, eps, faces, lit: vec![], soft: vec![] };
    let (mut e, mut tries, many): (Set, usize, usize) = ([0.0; KEYS], 1, cores());
    let mut best = shot.costs(&[e], &t)[0];
    let mut seen: Vec<(Set, f64)> = vec![(e, best)];
    for _ in 0..rounds {
        let (mut moved, mut turn) = (false, 0);                  // turn: lần thử thứ mấy trong lượt, mỗi thanh hai lần (lên, xuống)
        while turn < KEYS * 2 {
            // các lần thử kế tiếp nếu không lần nào khá hơn; thử cả loạt cùng lúc rồi nhận lần đầu tiên khá hơn, như khi thử lần lượt
            let mut next: Vec<(usize, Set)> = vec![];
            let mut at = turn;
            while at < KEYS * 2 && next.len() < many {
                let (k, d) = (at / 2, if at % 2 == 0 { 1.0 } else { -1.0 });
                let v = (e[k] + d * step[k]).max(lims[k * 2]).min(lims[k * 2 + 1]);
                if v != e[k] {
                    let mut cand = e;
                    cand[k] = v;
                    next.push((at, cand));
                }
                at += 1;
            }
            let new: Vec<Set> = next.iter().map(|(_, c)| *c).filter(|c| !seen.iter().any(|(s, _)| s == c)).collect();
            tries += new.len();
            seen.extend(new.iter().copied().zip(shot.costs(&new, &t)));
            let better = next.iter().find_map(|(i, c)| seen.iter().find(|(s, v)| s == c && *v < best).map(|(_, v)| (*i, *c, *v)));
            if let Some((i, c, v)) = better {
                (best, e, moved, turn) = (v, c, true, (i / 2 + 1) * 2);
            } else {
                turn = at;
            }
        }
        if !moved {
            step.iter_mut().for_each(|s| *s *= 0.5);
            if step[KEYS - 1] < 2.0 {
                break;
            }
        }
    }
    e[0] = (e[0] * 100.0).round_ties_even() / 100.0;
    e[1..].iter_mut().for_each(|v| *v = v.round_ties_even());
    let mut vib = 0.0;
    if !g[12].is_nan() {
        shot.ready(&[e]);
        let now = shot.measure(&e, 0.0, false).colour;
        if (now - g[12]).abs() > 0.8 {
            let (mut lo, mut hi) = (0.0, 20.0);
            for _ in 0..8 {
                let mid = (lo + hi) / 2.0;
                if shot.measure(&e, mid, false).colour < g[12] {
                    lo = mid;
                } else {
                    hi = mid;
                }
            }
            vib = ((lo + hi) / 2.0f64).round_ties_even();
        }
    }
    let out = std::slice::from_raw_parts_mut(out, KEYS + 1);
    out[..KEYS].copy_from_slice(&e);
    out[KEYS] = vib;
    tries
}
