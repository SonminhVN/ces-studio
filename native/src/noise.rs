//! Khử nhiễu màu và nhiễu hạt trọn gói, cùng thuật toán với color() và luminance() trong autoedit/engine/denoise.py (giải thích từng
//! bước ở đó). Làm trọn trong một lần gọi nên không phải chép ảnh qua lại giữa Python và Rust ở mỗi thang.
use crate::area::weights;
use crate::dev::{clip, lines};
use crate::nr::{ces_nr_shrink, ces_smooth};
use crate::{spread, P};
use std::sync::Mutex;

const BINS: usize = 8;
const Q: usize = 64;
const SAMPLES: usize = 120_000;

/// Vùng nhớ vừa dùng xong, để thang sau dùng lại: xin mới mỗi lần thì hệ điều hành phải xoá trắng, chậm hơn cả phép tính.
static SPARE: Mutex<Vec<Vec<f32>>> = Mutex::new(Vec::new());

/// Một kênh float32, các dòng nằm liền nhau.
struct Plane {
    v: Vec<f32>,
    w: usize,
    h: usize,
}

impl Drop for Plane {
    fn drop(&mut self) {
        if let Ok(mut s) = SPARE.lock() {
            s.push(std::mem::take(&mut self.v));
        }
    }
}

/// Trả hết vùng nhớ dự trữ cho hệ điều hành khi một lần khử nhiễu xong.
struct Tidy;

impl Drop for Tidy {
    fn drop(&mut self) {
        if let Ok(mut s) = SPARE.lock() {
            s.clear();
        }
    }
}

impl Plane {
    /// Nội dung chưa xác định (rác của lần trước): nơi gọi phải ghi đủ.
    fn new(w: usize, h: usize) -> Self {
        let got = SPARE.lock().ok().and_then(|mut s| s.iter().position(|v| v.len() == w * h).map(|i| s.swap_remove(i)));
        Plane { v: got.unwrap_or_else(|| vec![0.0; w * h]), w, h }
    }
    fn zero(w: usize, h: usize) -> Self {
        let p = Plane::new(w, h);
        let d = p.p();
        lines!(w, h, [d: P<f32>, w: usize], |y| { d.row_mut(y, w).fill(0.0); });
        p
    }
    fn copy(&self) -> Self {
        let p = Plane::new(self.w, self.h);
        let (s, d, w) = (self.p(), p.p(), self.w);
        lines!(w, self.h, [s: P<f32>, d: P<f32>, w: usize], |y| { d.row_mut(y, w).copy_from_slice(s.row(y, w)); });
        p
    }
    fn p(&self) -> P<f32> {
        P::new(self.v.as_ptr(), (self.w * 4) as isize)
    }
}

/// Một kênh nằm xen kẽ trong ảnh: bắt đầu ở s, cách nhau `gap` số.
#[derive(Clone, Copy)]
struct Chan(P<f32>, usize);

unsafe fn split(src: &Plane, level: usize, want_detail: bool) -> (Plane, Plane) {
    let (w, h) = (src.w, src.h);
    let soft = Plane::new(w, h);
    let detail = if want_detail { Plane::new(w, h) } else { Plane { v: vec![], w, h } };
    let (s, d) = (src.p(), soft.p());
    let e = if want_detail { detail.p() } else { P::new(std::ptr::null(), 0) };
    ces_smooth(s.0, s.1, d.0, d.1, e.0, e.1, w, h, 1 << level);
    (detail, soft)
}

/// Kênh c (w x h) thu nhỏ f lần bằng trung bình vùng, như cv2.resize(INTER_AREA).
unsafe fn down(c: Chan, w: usize, h: usize, f: usize) -> Plane {
    let (dw, dh) = ((w / f).max(1), (h / f).max(1));
    let out = Plane::new(dw, dh);
    let (o, gap) = (out.p(), c.1);
    if f == 1 {
        let s = c.0;
        lines!(w, h, [s: P<f32>, o: P<f32>, w: usize, gap: usize], |y| {
            let (a, b) = (s.row(y, (w - 1) * gap + 1), o.row_mut(y, w));
            for (i, v) in b.iter_mut().enumerate() {
                *v = a[i * gap];
            }
        });
        return out;
    }
    let (wx, wy, s) = (weights(w, dw), weights(h, dh), c.0);
    spread(w * f, dh, |y0, y1| {
        let mut sum = vec![0f32; w];
        for y in y0..y1 {
            sum.fill(0.0);
            let (first, k) = &wy[y];
            for (i, &k) in k.iter().enumerate() {
                let line = s.row(first + i, (w - 1) * gap + 1);
                for (x, o) in sum.iter_mut().enumerate() {
                    *o += line[x * gap] * k;
                }
            }
            for (o, (x0, k)) in o.row_mut(y, dw).iter_mut().zip(&wx) {
                *o = sum[*x0..].iter().zip(k).map(|(a, b)| a * b).sum();
            }
        }
    });
    out
}

fn chan(p: &Plane) -> Chan {
    Chan(p.p(), 1)
}

/// to += from phóng lên cỡ w x h (nội suy thẳng, như cv2.resize(INTER_LINEAR)).
unsafe fn add_up(from: &Plane, to: Chan, w: usize, h: usize) {
    let (s, d, gap, sw, sh) = (from.p(), to.0, to.1, from.w, from.h);
    if sw == w && sh == h {
        lines!(w, h, [s: P<f32>, d: P<f32>, w: usize, gap: usize], |y| {
            let (a, b) = (s.row(y, w), d.row_mut(y, (w - 1) * gap + 1));
            for (i, v) in a.iter().enumerate() {
                b[i * gap] += v;
            }
        });
        return;
    }
    let at = |i: usize, n: usize, m: usize| {
        let f = ((i as f64 + 0.5) * m as f64 / n as f64 - 0.5).clamp(0.0, (m - 1) as f64);
        let a = (f as usize).min(m.saturating_sub(2));
        (a, (a + 1).min(m - 1), (f - a as f64) as f32)
    };
    let xs: Vec<(u32, u32, f32)> = (0..w).map(|x| { let (a, b, t) = at(x, w, sw); (a as u32, b as u32, t) }).collect();
    spread(w, h, |y0, y1| {
        let mut line = vec![0f32; sw];
        for y in y0..y1 {
            let (a, b, t) = at(y, h, sh);
            for ((o, p), q) in line.iter_mut().zip(s.row(a, sw)).zip(s.row(b, sw)) {
                *o = p + (q - p) * t;
            }
            let out = d.row_mut(y, (w - 1) * gap + 1);
            for (x, &(a, b, t)) in xs.iter().enumerate() {
                let (p, q) = (line[a as usize], line[b as usize]);
                out[x * gap] += p + (q - p) * t;
            }
        }
    });
}

fn median(v: &mut [f32]) -> f32 {
    let n = v.len();
    let (low, m, _) = v.select_nth_unstable_by(n / 2, f32::total_cmp);
    let m = *m;
    if n % 2 == 1 { m } else { (low.iter().fold(f32::MIN, |a, &b| a.max(b)) + m) * 0.5 }
}

/// 1 ở vùng phẳng: độ dốc của ảnh đã làm mượt nằm ở nửa dưới.
unsafe fn flat(soft: &Plane) -> Vec<u8> {
    let (w, h) = (soft.w, soft.h);
    let g = Plane::new(w, h);
    let (s, d) = (soft.p(), g.p());
    lines!(w, h, [s: P<f32>, d: P<f32>, w: usize, h: usize], |y| {
        let up = s.row(if y > 0 { y - 1 } else { 1.min(h - 1) }, w);
        let down = s.row(if y + 1 < h { y + 1 } else { h.saturating_sub(2) }, w);
        let (mid, out) = (s.row(y, w), d.row_mut(y, w));
        let slope = |a: usize, i: usize, b: usize| {
            let gx = (up[b] - up[a]) + 2.0 * (mid[b] - mid[a]) + (down[b] - down[a]);
            let gy = (down[a] - up[a]) + 2.0 * (down[i] - up[i]) + (down[b] - up[b]);
            gx.abs() + gy.abs()
        };
        if w > 2 {
            let (u, m, n, o) = (&up[..w], &mid[..w], &down[..w], &mut out[..w]);
            for i in 1..w - 1 {
                let gx = (u[i + 1] - u[i - 1]) + 2.0 * (m[i + 1] - m[i - 1]) + (n[i + 1] - n[i - 1]);
                let gy = (n[i - 1] - u[i - 1]) + 2.0 * (n[i] - u[i]) + (n[i + 1] - u[i + 1]);
                o[i] = gx.abs() + gy.abs();
            }
        }
        out[0] = slope(1.min(w - 1), 0, 1.min(w - 1));
        out[w - 1] = slope(w.saturating_sub(2), w - 1, w.saturating_sub(2));
    });
    let mut some: Vec<f32> = g.v.iter().step_by(7).copied().collect();
    let limit = median(&mut some);
    let calm = vec![0u8; w * h];
    let (s, d) = (g.p(), P::new(calm.as_ptr(), w as isize));
    lines!(w, h, [s: P<f32>, d: P<u8>, w: usize, limit: f32], |y| {
        for (o, &v) in d.row_mut(y, w).iter_mut().zip(s.row(y, w)) {
            *o = (v <= limit) as u8;
        }
    });
    calm
}

/// Vùng phẳng thu nhỏ f lần: ô nào quá nửa là phẳng thì phẳng.
unsafe fn flat_down(calm: &[u8], w: usize, h: usize, f: usize) -> Vec<u8> {
    let p = Plane::new(w, h);
    let (s, d) = (P::new(calm.as_ptr(), w as isize), p.p());
    lines!(w, h, [s: P<u8>, d: P<f32>, w: usize], |y| {
        for (o, &v) in d.row_mut(y, w).iter_mut().zip(s.row(y, w)) {
            *o = v as f32;
        }
    });
    down(chan(&p), w, h, f).v.iter().map(|&v| (v > 0.5) as u8).collect()
}

/// Hồ sơ nhiễu theo độ sáng: mẫu điểm ở vùng phẳng, xếp theo ô sáng; q: ô lượng tử của từng điểm để tra ngưỡng.
struct Guide {
    at: Vec<u32>,
    ends: [usize; BINS + 1],
    q: Vec<u8>,
    w: usize,
}

const WIDE: f64 = 100.0 / BINS as f64;

fn interp(x: f64, ys: &[f32; BINS]) -> f64 {
    let t = (x / WIDE - 0.5).clamp(0.0, (BINS - 1) as f64);
    let i = (t as usize).min(BINS - 2);
    ys[i] as f64 + (ys[i + 1] as f64 - ys[i] as f64) * (t - i as f64)
}

impl Guide {
    unsafe fn new(light: &Plane, flat: &[u8]) -> Self {
        let (w, h) = (light.w, light.h);
        let count = vec![0u32; h];                                // số điểm phẳng của từng dòng
        let (f, c) = (P::new(flat.as_ptr(), w as isize), P::new(count.as_ptr(), 4));
        lines!(w, h, [f: P<u8>, c: P<u32>, w: usize], |y| {
            c.row_mut(y, 1)[0] = f.row(y, w).iter().map(|&v| v as u32).sum();
        });
        let all = count.iter().map(|&v| v as usize).sum::<usize>();
        let n = all.min(SAMPLES);
        let mut picks: Vec<(u8, u32)> = Vec::with_capacity(n);
        let (mut before, mut k) = (0usize, 0usize);
        for y in 0..h {                                           // mẫu thứ k là điểm phẳng thứ k * all / n
            let after = before + count[y] as usize;
            if k < n && k * all / n < after {
                let (line, mut seen) = (&flat[y * w..(y + 1) * w], before);
                for (x, _) in line.iter().enumerate().filter(|(_, &v)| v != 0) {
                    if k < n && seen == k * all / n {
                        let i = y * w + x;
                        picks.push((((light.v[i] as f64 / WIDE).floor()).clamp(0.0, (BINS - 1) as f64) as u8, i as u32));
                        k += 1;
                    }
                    seen += 1;
                }
            }
            before = after;
        }
        picks.sort_by_key(|p| p.0);
        let mut ends = [0usize; BINS + 1];
        for p in &picks {
            ends[p.0 as usize + 1] += 1;
        }
        for i in 0..BINS {
            ends[i + 1] += ends[i];
        }
        let q = vec![0u8; w * h];
        let (s, d) = (light.p(), P::new(q.as_ptr(), w as isize));
        lines!(w, h, [s: P<f32>, d: P<u8>, w: usize], |y| {
            for (o, &v) in d.row_mut(y, w).iter_mut().zip(s.row(y, w)) {
                *o = (v * (Q as f32 / 100.0)).max(0.0).min((Q - 1) as f32).to_int_unchecked::<i32>() as u8;
            }
        });
        Guide { at: picks.into_iter().map(|p| p.1).collect(), ends, q, w }
    }

    fn profile(&self, coef: &Plane) -> [f32; BINS] {
        let mut c: Vec<f32> = self.at.iter().map(|&i| coef.v[i as usize].abs()).collect();
        let mut sig = [f32::NAN; BINS];
        for (i, s) in sig.iter_mut().enumerate() {
            let part = &mut c[self.ends[i]..self.ends[i + 1]];
            if part.len() >= 200 {
                *s = 1.4826 * median(part);
            }
        }
        let good: Vec<usize> = (0..BINS).filter(|&i| !sig[i].is_nan()).collect();
        if good.is_empty() {
            return [if c.is_empty() { 0.0 } else { 1.4826 * median(&mut c) }; BINS];
        }
        let mut full = [0f32; BINS];                              // ô thiếu mẫu: nội suy từ hai ô gần nhất có mẫu
        for (i, o) in full.iter_mut().enumerate() {
            let hi = good.iter().copied().find(|&g| g >= i).unwrap_or(good[good.len() - 1]);
            let lo = good.iter().rev().copied().find(|&g| g <= i).unwrap_or(good[0]);
            *o = if lo >= hi { sig[lo.min(hi).max(good[0])] } else { sig[lo] + (sig[hi] - sig[lo]) * (i - lo) as f32 / (hi - lo) as f32 };
        }
        std::array::from_fn(|i| 0.25 * full[i.saturating_sub(1)] + 0.5 * full[i] + 0.25 * full[(i + 1).min(BINS - 1)])
    }

    fn lut(&self, sig: &[f32; BINS], scale: f64) -> [f32; Q] {
        std::array::from_fn(|i| (interp((i as f64 + 0.5) * (100.0 / Q as f64), sig) * scale) as f32)
    }
}

unsafe fn add(to: &Plane, from: &Plane) {
    let (s, d, w) = (from.p(), to.p(), to.w);
    lines!(w, to.h, [s: P<f32>, d: P<f32>, w: usize], |y| {
        for (o, v) in d.row_mut(y, w).iter_mut().zip(s.row(y, w)) {
            *o += v;
        }
    });
}

/// Co hệ số các thang start.. của img. -> (tổng hệ số đã co, phần mượt còn lại, sigma thang cuối). Như _shrink_levels của Python.
#[allow(clippy::too_many_arguments)]
unsafe fn levels(
    img: Plane, start: usize, n: usize, g: &Guide, k: f64, wt: &[f64], keep: f32, cap: usize, decay: f32, mut prev: Option<[f32; BINS]>,
) -> (Plane, Plane, [f32; BINS]) {
    let (w, h) = (img.w, img.h);
    let out = Plane::zero(w, h);
    let mut cur = img;
    for j in 0..n {
        let (d, soft) = split(&cur, start + j, true);
        cur = soft;
        let mut sig = g.profile(&d);
        if let (Some(p), true) = (prev, j >= cap) {
            for (s, p) in sig.iter_mut().zip(p) {
                *s = s.min(p * decay);
            }
        }
        prev = Some(sig);
        let wj = wt[j.min(wt.len() - 1)];
        if wj <= 0.0 || k <= 0.0 {
            add(&out, &d);
            continue;
        }
        let lut = g.lut(&sig, k * wj);
        let (a, o) = (d.p(), out.p());
        ces_nr_shrink(a.0, a.1, g.q.as_ptr(), g.w as isize, lut.as_ptr(), keep, o.0, o.1, w, h);
    }
    (out, cur, prev.unwrap_or([0.0; BINS]))
}

/// fixed + base - from, ghi vào fixed.
unsafe fn change(fixed: &Plane, base: &Plane, from: &Plane) {
    let (a, b, c, w) = (fixed.p(), base.p(), from.p(), fixed.w);
    lines!(w, fixed.h, [a: P<f32>, b: P<f32>, c: P<f32>, w: usize], |y| {
        for ((o, p), q) in a.row_mut(y, w).iter_mut().zip(b.row(y, w)).zip(c.row(y, w)) {
            *o += p - q;
        }
    });
}

/// Khử nhiễu màu tại chỗ trên hai kênh a, b của ảnh Lab. amount, detail, smooth: 0..1.
/// # Safety
/// lab trỏ tới h dòng, mỗi dòng w x 3 số float32.
#[no_mangle]
pub unsafe extern "C" fn ces_nr_colour(lab: *mut f32, ls: isize, w: usize, h: usize, amount: f32, detail: f32, smooth: f32) {
    let _tidy = Tidy;
    let ch = |c: usize| Chan(P::new(lab.add(c), ls), 3);
    let mut f = 1;
    while w.max(h) / (f * 2) >= 1200 {
        f *= 2;
    }
    let light = down(ch(0), w, h, f);
    let soft = split(&split(&light, 0, false).1, 1, false).1;
    let g = Guide::new(&light, &flat(&soft));
    drop(soft);
    let (k, fine, sm) = (3.0 * amount as f64, 1.4 - 0.8 * detail as f64, smooth as f64);
    let wt = [fine, fine, 1.0, 0.8 + 0.6 * sm, 0.6 + 0.9 * sm, 0.4 + 1.1 * sm];
    let two = light.w.min(light.h) >= 256;
    let coarse = two.then(|| {
        let lq = down(chan(&light), light.w, light.h, 4);
        Guide::new(&lq, &flat(&split(&lq, 0, false).1))
    });
    for c in 1..3 {
        let cs = down(ch(c), w, h, f);
        let (dn, base, prev) = levels(cs.copy(), 0, if two { 3 } else { 4 }, &g, k, &wt, 0.0, 3, 0.75, None);
        if let Some(gq) = &coarse {
            let small = down(chan(&base), base.w, base.h, 4);
            let (fixed, low, _) = levels(small.copy(), 1, 3, gq, k, &wt[3..], 0.0, 0, 0.75, Some(prev));
            change(&fixed, &low, &small);
            add_up(&fixed, chan(&base), base.w, base.h);
        }
        change(&dn, &base, &cs);
        add_up(&dn, ch(c), w, h);
    }
}

/// Khử nhiễu hạt tại chỗ trên một kênh sáng (0..100), các điểm cách nhau `gap` số. amount, detail, contrast: 0..1.
/// # Safety
/// l trỏ tới h dòng, mỗi dòng (w - 1) x gap + 1 số float32.
#[no_mangle]
pub unsafe extern "C" fn ces_nr_light(l: *mut f32, ls: isize, gap: usize, w: usize, h: usize, amount: f32, detail: f32, contrast: f32) {
    let _tidy = Tidy;
    let to = Chan(P::new(l, ls), gap);
    let img = down(to, w, h, 1);
    let (amt, fine, coarse) = (amount as f64, 1.35 - 0.7 * detail as f64, 1.0 - 0.65 * contrast as f64);
    let (k, keep) = (2.6 * amt, (0.12 * (1.0 - amt)) as f32);
    let wt = [fine, fine, 0.85 * coarse, 0.7 * coarse, 0.55 * coarse];
    let (dots, soft) = split(&img, 0, true);
    let calm = flat(&split(&soft, 1, false).1);
    let g = Guide::new(&soft, &calm);
    drop(soft);
    // chấm lẻ (nhiễu xung): lệch khỏi trung vị 3x3 quá vài sigma thì thay bằng trung vị
    let mut sig = g.profile(&dots);
    drop(dots);
    sig.iter_mut().for_each(|s| *s /= 0.85);
    let lut = g.lut(&sig, 4.5 - 1.5 * amt);
    let clean = Plane::new(w, h);
    let (s, d, q, lut) = (img.p(), clean.p(), P::new(g.q.as_ptr(), w as isize), &lut[..]);
    lines!(w, h, [s: P<f32>, d: P<f32>, q: P<u8>, lut: &[f32], w: usize, h: usize], |y| {
        let (u, m, n) = (s.row(y.saturating_sub(1), w), s.row(y, w), s.row((y + 1).min(h - 1), w));
        let (o, q) = (d.row_mut(y, w), q.row(y, w));
        let one = |a: usize, i: usize, b: usize| {
            let v = middle([u[a], u[i], u[b], m[a], m[i], m[b], n[a], n[i], n[b]]);
            if (m[i] - v).abs() > lut[(q[i] & 63) as usize] { v } else { m[i] }
        };
        for i in 1..w.max(1) - 1 {
            o[i] = one(i - 1, i, i + 1);
        }
        o[0] = one(0, 0, 1.min(w - 1));
        o[w - 1] = one(w.saturating_sub(2), w - 1, w - 1);
    });
    drop(img);
    let (out, base, prev) = levels(clean, 0, 3, &g, k, &wt[..3], keep, 2, 0.6, None);
    if w.min(h) >= 256 {
        let small = down(chan(&base), w, h, 4);
        let calm = flat_down(&calm, w, h, 4);
        let g = Guide::new(&small, &calm);
        let (fixed, low, _) = levels(small.copy(), 1, 2, &g, k, &wt[3..], keep, 0, 0.6, Some(prev));
        change(&fixed, &low, &small);
        add_up(&fixed, chan(&out), w, h);
    }
    let (a, b, d) = (out.p(), base.p(), to.0);
    lines!(w, h, [a: P<f32>, b: P<f32>, d: P<f32>, w: usize, gap: usize], |y| {
        let o = d.row_mut(y, (w - 1) * gap + 1);
        for (i, (p, q)) in a.row(y, w).iter().zip(b.row(y, w)).enumerate() {
            o[i * gap] = p + q;
        }
    });
}

/// Trung vị của 9 số bằng mạng so sánh (không rẽ nhánh).
#[inline(always)]
fn middle(mut v: [f32; 9]) -> f32 {
    macro_rules! sort {
        ($($a:literal $b:literal),*) => {$(
            let (x, y) = (v[$a], v[$b]);
            v[$a] = if x < y { x } else { y };
            v[$b] = if x < y { y } else { x };
        )*};
    }
    sort!(1 2, 4 5, 7 8, 0 1, 3 4, 6 7, 1 2, 4 5, 7 8, 0 3, 5 8, 4 7, 3 6, 1 4, 2 5, 4 7, 4 2, 6 4, 4 2);
    v[4]
}

/// Hạt phim: cộng nhiễu ngẫu nhiên vào mọi kênh rồi chặn về 0..1. coarse: hạt cỡ lớn (cw x ch số ngẫu nhiên chuẩn, phóng lên cỡ ảnh);
/// bell: 4096 giá trị của phân bố chuẩn, để hạt mịn từng điểm lấy ra theo số băm của toạ độ.
/// # Safety
/// rgb trỏ tới h dòng, mỗi dòng w x 3 số; coarse, bell đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_grain(
    rgb: *mut f32, rs: isize, w: usize, h: usize, coarse: *const f32, cw: usize, ch: usize, bell: *const f32, gain: f32, rough: f32, seed: u32,
) {
    let (d, c, bell) = (P::new(rgb, rs), P::new(coarse, (cw * 4) as isize), std::slice::from_raw_parts(bell, 4096));
    let (big, small) = (gain * (1.0 - 0.5 * rough), gain * 0.6 * rough);
    let at = |i: usize, n: usize, m: usize| {
        let f = ((i as f64 + 0.5) * m as f64 / n as f64 - 0.5).clamp(0.0, (m - 1) as f64);
        let a = (f as usize).min(m.saturating_sub(2));
        (a, (a + 1).min(m - 1), (f - a as f64) as f32)
    };
    let xs: Vec<(u32, u32, f32)> = (0..w).map(|x| { let (a, b, t) = at(x, w, cw); (a as u32, b as u32, t) }).collect();
    spread(w, h, |y0, y1| {
        let mut line = vec![0f32; cw];
        for y in y0..y1 {
            let (a, b, t) = at(y, h, ch);
            for ((o, p), q) in line.iter_mut().zip(c.row(a, cw)).zip(c.row(b, cw)) {
                *o = p + (q - p) * t;
            }
            let salt = (y as u32).wrapping_mul(0x9e37_79b1) ^ seed;
            for (x, (o, &(a, b, t))) in d.row_mut(y, w * 3).chunks_exact_mut(3).zip(&xs).enumerate() {
                let (p, q) = (line[a as usize], line[b as usize]);
                let mut r = (x as u32).wrapping_mul(0x85eb_ca77) ^ salt;
                r = (r ^ r >> 15).wrapping_mul(0x2c1b_3c6d);
                r = (r ^ r >> 12).wrapping_mul(0x297a_2d39);
                let n = big * (p + (q - p) * t) + small * bell[(r >> 20) as usize];
                for v in o {
                    *v = clip(*v + n);
                }
            }
        }
    });
}
