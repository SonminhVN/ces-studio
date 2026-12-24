//! Dựng một ảnh từ thiết lập Develop, gọi thẳng từ Rust (giao diện 2.0, thư mục web/). Cùng công thức, cùng kết quả với apply_global và
//! auto_tone trong autoedit/engine/develop.py; Python vẫn gọi các bước rời qua ctypes.
use crate::dev::{ces_dev, ces_dev_lum, Params};
use crate::fit::{ces_tone_fit, guided};
use crate::tone::ces_tone_stats;
use std::ptr::null;

const SOFT_R: f32 = 0.015; // độ mượt của Highlights, Shadows
const SOFT_EPS: f32 = 0.02;
const CENTERS: [f32; 9] = [0.0, 30.0, 60.0, 120.0, 180.0, 240.0, 270.0, 300.0, 360.0]; // đỏ, cam, vàng, lục, ngọc, lam, tím, hồng, đỏ

/// Thiết lập của một ảnh, cùng thang số với các thanh trên giao diện.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Edit {
    pub temp: f32,
    pub tint: f32,
    pub exposure: f32,
    pub contrast: f32,
    pub highlights: f32,
    pub shadows: f32,
    pub whites: f32,
    pub blacks: f32,
    pub texture: f32,
    pub clarity: f32,
    pub vibrance: f32,
    pub saturation: f32,
    pub hue: [f32; 8],
    pub sat: [f32; 8],
    pub lum: [f32; 8],
    pub bw: bool,
}

/// Bảng theo độ màu mà Params trỏ tới; phải sống lâu hơn Params.
struct Tables(Box<[f32; 4 * 362]>);

impl Edit {
    fn params(&self, t: &mut Tables) -> Params {
        // SAFETY: Params chỉ gồm số và hai con trỏ được phép rỗng
        let mut p: Params = unsafe { std::mem::zeroed() };
        let (k, m) = ((0.0040 * self.temp, 0.0030 * self.tint), 2f32.powf(self.exposure));
        let g = [(k.0 + k.1).exp(), (-k.1).exp(), (k.1 - k.0).exp()];
        let y = 0.2126 * g[0] + 0.7152 * g[1] + 0.0722 * g[2];
        for i in 0..3 {
            p.m[i * 4] = g[i] / y * m;
        }
        p.air = 1.0;
        p.cg_pow = 1.0;
        p.plain = (self.temp == 0.0 && self.tint == 0.0 && self.exposure == 0.0) as i32;
        (p.contrast, p.highlights, p.shadows) = (self.contrast / 100.0, self.highlights / 100.0, self.shadows / 100.0);
        (p.whites, p.blacks, p.vib, p.sat) = (self.whites / 100.0, self.blacks / 100.0, self.vibrance / 100.0, self.saturation / 100.0);
        p.bw = self.bw as i32;
        for (i, (v, k)) in [(&self.hue, 0.3), (&self.sat, 0.01), (&self.lum, 0.22)].into_iter().enumerate() {
            if v.iter().any(|x| *x != 0.0) {
                p.mix |= 1 << i;
                for d in 0..362 {
                    let x = d.min(360) as f32;
                    let at = (0..8).rev().find(|i| CENTERS[*i] <= x).unwrap();
                    let f = (x - CENTERS[at]) / (CENTERS[at + 1] - CENTERS[at]);
                    t.0[i * 362 + d] = (v[at] * (1.0 - f) + v[(at + 1) % 8] * f) * k;
                }
            }
        }
        if p.mix != 0 {
            p.table = t.0.as_ptr();
        }
        p
    }

    pub fn is_plain(&self) -> bool {
        *self == Edit::default()
    }
}

/// Thu ảnh một kênh theo trung bình diện tích (cv2.INTER_AREA).
fn shrink(src: &[f32], w: usize, h: usize, nw: usize, nh: usize) -> Vec<f32> {
    let spans = |n: usize, m: usize| -> Vec<(usize, Vec<f32>)> {
        let k = n as f64 / m as f64;
        (0..m).map(|i| {
            let (a, b) = (i as f64 * k, ((i + 1) as f64 * k).min(n as f64));
            let (first, last) = (a as usize, (b.ceil() as usize).min(n));
            (first, (first..last).map(|j| ((b.min(j as f64 + 1.0) - a.max(j as f64)) / (b - a)) as f32).collect())
        }).collect()
    };
    let (xs, ys) = (spans(w, nw), spans(h, nh));
    let mut out = vec![0f32; nw * nh];
    let mut line = vec![0f32; w];
    for (row, (y, ws)) in out.chunks_exact_mut(nw).zip(&ys) {
        line.fill(0.0);
        for (j, k) in ws.iter().enumerate() {
            for (l, s) in line.iter_mut().zip(&src[(y + j) * w..]) {
                *l += s * k;
            }
        }
        for (o, (x, ws)) in row.iter_mut().zip(&xs) {
            *o = line[*x..].iter().zip(ws).map(|(a, b)| a * b).sum();
        }
    }
    out
}

/// Phóng ảnh một kênh, nội suy hai chiều (cv2.INTER_LINEAR).
fn grow(src: &[f32], w: usize, h: usize, nw: usize, nh: usize) -> Vec<f32> {
    let at = |i: usize, n: usize, m: usize| {
        let x = ((i as f32 + 0.5) * n as f32 / m as f32 - 0.5).clamp(0.0, (n - 1) as f32);
        let a = x as usize;
        (a, (a + 1).min(n - 1), x - a as f32)
    };
    let xs: Vec<_> = (0..nw).map(|i| at(i, w, nw)).collect();
    let mut out = vec![0f32; nw * nh];
    for (y, row) in out.chunks_exact_mut(nw).enumerate() {
        let (a, b, f) = at(y, h, nh);
        let (p, q) = (&src[a * w..][..w], &src[b * w..][..w]);
        for (o, (i, j, g)) in row.iter_mut().zip(&xs) {
            let (u, v) = (p[*i] + (p[*j] - p[*i]) * g, q[*i] + (q[*j] - q[*i]) * g);
            *o = u + (v - u) * f;
        }
    }
    out
}

/// Làm mượt giữ cạnh; bán kính lớn thì tính ở bản nhỏ rồi phóng hệ số lên (guided trong develop.py).
fn smooth(l: &[f32], w: usize, h: usize, r: f32) -> Vec<f32> {
    if r <= 16.0 {
        return guided(l, w, h, (r as usize).max(1), SOFT_EPS);
    }
    let f = 16.0 / r;
    let (nw, nh) = (((w as f32 * f) as usize).max(1), ((h as f32 * f) as usize).max(1));
    let (a, b) = crate::fit::guided_parts(&shrink(l, w, h, nw, nh), nw, nh, 16, SOFT_EPS);
    let (a, mut b) = (grow(&a, nw, nh, w, h), grow(&b, nw, nh, w, h));
    for ((b, a), l) in b.iter_mut().zip(&a).zip(l) {
        *b += a * l;
    }
    b
}

/// Làm mờ Gauss (mép soi gương), cho Texture và Clarity.
fn gauss(src: &[f32], w: usize, h: usize, sigma: f32) -> Vec<f32> {
    if sigma > 6.0 {
        // mờ rộng: làm ở bản nhỏ, mắt và số đều không thấy khác
        let f = 3.0 / sigma;
        let (nw, nh) = (((w as f32 * f) as usize).max(2), ((h as f32 * f) as usize).max(2));
        return grow(&gauss(&shrink(src, w, h, nw, nh), nw, nh, 3.0), nw, nh, w, h);
    }
    let r = (sigma * 3.0).ceil() as isize;
    let mut k: Vec<f32> = (-r..=r).map(|i| (-(i * i) as f32 / (2.0 * sigma * sigma)).exp()).collect();
    let sum: f32 = k.iter().sum();
    k.iter_mut().for_each(|v| *v /= sum);
    let mirror = |i: isize, n: usize| (if i < 0 { -i } else if i >= n as isize { 2 * n as isize - 2 - i } else { i }).clamp(0, n as isize - 1) as usize;
    let mut mid = vec![0f32; w * h];
    for (s, d) in src.chunks_exact(w).zip(mid.chunks_exact_mut(w)) {
        for (x, o) in d.iter_mut().enumerate() {
            *o = k.iter().enumerate().map(|(i, k)| k * s[mirror(x as isize + i as isize - r, w)]).sum();
        }
    }
    let mut out = vec![0f32; w * h];
    for (y, d) in out.chunks_exact_mut(w).enumerate() {
        for (i, k) in k.iter().enumerate() {
            for (o, s) in d.iter_mut().zip(&mid[mirror(y as isize + i as isize - r, h) * w..][..w]) {
                *o += k * s;
            }
        }
    }
    out
}

/// Dựng ảnh. rgb: w x h x 3 số 0..1 (thang sRGB). -> ảnh cùng cỡ.
pub fn render(rgb: &[f32], w: usize, h: usize, e: &Edit) -> Vec<f32> {
    assert_eq!(rgb.len(), w * h * 3);
    if e.is_plain() {
        return rgb.to_vec();
    }
    let mut t = Tables(Box::new([0f32; 4 * 362]));
    let p = e.params(&mut t);
    let mut out = vec![0f32; rgb.len()];
    let (row, line) = ((w * 12) as isize, (w * 4) as isize);
    let long = w.max(h) as f32;
    // SAFETY: mọi vùng nhớ đều đủ w x h, p và bảng của nó còn sống tới hết hàm
    unsafe {
        if e.highlights == 0.0 && e.shadows == 0.0 && e.texture == 0.0 && e.clarity == 0.0 {
            ces_dev(rgb.as_ptr(), row, out.as_mut_ptr(), row, null(), 0, null(), 0, w, h, &p, 3);
            return out;
        }
        ces_dev(rgb.as_ptr(), row, out.as_mut_ptr(), row, null(), 0, null(), 0, w, h, &p, 0);
        let mut l = vec![0f32; w * h];
        ces_dev_lum(out.as_ptr(), row, l.as_mut_ptr(), line, null(), 0, w, h, &p, 0, 0.0);
        let soft = (e.highlights != 0.0 || e.shadows != 0.0).then(|| smooth(&l, w, h, long * SOFT_R));
        ces_dev_lum(null(), 0, l.as_mut_ptr(), line, soft.as_ref().map_or(null(), |s| s.as_ptr()), line, w, h, &p, 1, 0.0);
        for (job, k, sigma) in [(2, e.texture, (long * 0.0012).max(0.8)), (3, e.clarity, long * 0.012)] {
            if k != 0.0 {
                let b = gauss(&l, w, h, sigma);
                ces_dev_lum(null(), 0, l.as_mut_ptr(), line, b.as_ptr(), line, w, h, &p, job, k / 100.0);
            }
        }
        ces_dev(out.as_ptr(), row, out.as_mut_ptr(), row, null(), 0, l.as_ptr(), line, w, h, &p, 1);
    }
    out
}

/// Số đo độ sáng của ảnh.
#[derive(Clone, Copy, Debug, Default)]
pub struct Stats {
    pub p005: f32,
    pub p25: f32,
    pub med: f32,
    pub p75: f32,
    pub p995: f32,
    pub clip: f32,
    pub colour: f32,
    pub hot: f32,
}

pub fn stats(rgb: &[f32], w: usize, h: usize) -> Stats {
    let (mut lab, mut o) = (vec![0f32; w * h * 2], [0f32; 8]);
    // SAFETY: lab đủ w x h x 2 số, o đủ 8 số
    unsafe { ces_tone_stats(rgb.as_ptr(), (w * 12) as isize, lab.as_mut_ptr(), w, h, o.as_mut_ptr()) };
    Stats { p005: o[0], p25: o[1], med: o[2], p75: o[3], p995: o[4], clip: o[5], colour: o[6], hot: o[7] }
}

/// Auto Tone theo biểu đồ sáng của chính ảnh. rgb: bản nhỏ, cạnh dài khoảng 240. -> thiết lập cũ với các thanh sáng tối và Vibrance mới.
pub fn auto_tone(rgb: &[f32], w: usize, h: usize, old: &Edit) -> Edit {
    let mut e = Edit { exposure: 0.0, contrast: 0.0, highlights: 0.0, shadows: 0.0, whites: 0.0, blacks: 0.0, vibrance: 0.0, texture: 0.0, clarity: 0.0, ..old.clone() };
    let seen = render(rgb, w, h, &e);
    let s = stats(&seen, w, h);
    let [m0, a, b, top, low, burnt, deep] = [s.med, s.p25, s.p75, s.p995, s.p005, s.clip, s.colour].map(|v| v as f64);
    let med = (m0 + ((0.46 - m0) * 0.55).clamp(-0.08, 0.09)).clamp(0.22, 0.6);
    let mut p25 = a + (med - m0) * 0.8;
    p25 += (0.20 - p25).max(0.0) * 0.5;
    let spread = b - a;
    let want = spread * (1.0 + 0.25 * (med - m0) / m0.max(0.1)) + (0.36 - spread) * 0.15;
    let none = f64::NAN;
    let colour = (deep + (30.0 - deep) * 0.35).max(deep).min(deep + 3.0);
    let goal = [med, p25, none, top.max(0.94).clamp(0.90, 0.982), (low * 0.5).clamp(0.006, 0.03), want, burnt.clamp(0.003, 0.02), none, none, none, none, 0.15, colour];
    let lims = [-2.0, 2.0, -70.0, 20.0, -15.0, 70.0, -30.0, 30.0, -50.0, 20.0, -30.0, 30.0];
    let steps = [0.4, 16.0, 16.0, 16.0, 16.0, 16.0];
    let mut t = Tables(Box::new([0f32; 4 * 362]));
    let p = e.params(&mut t);
    let mut o = [0f64; 7];
    let r = ((w.max(h) as f32 * SOFT_R) as usize).max(1);
    // SAFETY: các mảng đủ số phần tử ces_tone_fit cần
    unsafe { ces_tone_fit(rgb.as_ptr(), (w * 12) as isize, w, h, &p, r, SOFT_EPS, lims.as_ptr(), steps.as_ptr(), 7, goal.as_ptr(), null(), 0, o.as_mut_ptr()) };
    [e.exposure, e.highlights, e.shadows, e.whites, e.blacks, e.contrast, e.vibrance] = o.map(|v| v as f32);
    e
}
