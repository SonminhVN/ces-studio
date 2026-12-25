//! Dựng một ảnh từ thiết lập Develop, gọi thẳng từ Rust (giao diện 2.0, thư mục web/). Cùng công thức, cùng kết quả với apply_global và
//! auto_tone trong autoedit/engine/develop.py; Python vẫn gọi các bước rời qua ctypes.
use crate::dev::{ces_dev, ces_dev_lum, Params};
use crate::each_row;
use crate::fit::{ces_tone_fit, guided};
use crate::retouch::Retouch;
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
    /// Những thanh mà Auto đã kéo: (số thứ tự trong dials, trước, sau). Nhờ đó bấm Auto lần nữa không cộng dồn, và thanh nào người dùng đã
    /// kéo lại thì giữ số của họ. auto_mix: Auto của Color Mixer; auto_lum: phần nâng da cho ảnh ngược sáng.
    pub auto_mix: Vec<Mark>,
    pub auto_lum: Vec<Mark>,
    pub skin: Skin,
    pub retouch: Retouch,
}

/// Trắng da (white.rs). amt 0: tắt.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Skin {
    pub amt: f32,
    pub look: u8, // 0 Tự nhiên, 1 Beauty, 2 Trắng sáng
    pub light: f32,
    pub pink: f32,
    pub sat: f32,
}

pub type Mark = (u8, f32, f32);

/// Số thứ tự trong Edit::dials.
pub const TONE: [usize; 7] = [2, 3, 4, 5, 6, 7, 10]; // Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Vibrance
pub const HUE: usize = 12;
pub const SAT: usize = 20;
pub const LUM: usize = 28;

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

    /// Mọi thanh, theo một thứ tự cố định: 12 thanh trên cùng rồi Hue, Saturation, Luminance của tám màu.
    pub fn dials(&mut self) -> [&mut f32; 36] {
        let Edit { temp, tint, exposure, contrast, highlights, shadows, whites, blacks, texture, clarity, vibrance, saturation, hue, sat, lum, .. } = self;
        let mut all = [temp, tint, exposure, contrast, highlights, shadows, whites, blacks, texture, clarity, vibrance, saturation].into_iter().chain(hue).chain(sat).chain(lum);
        std::array::from_fn(|_| all.next().unwrap())
    }

    pub fn get(&self, dial: usize) -> f32 {
        *self.clone().dials()[dial]
    }

    pub fn set(&mut self, dial: usize, v: f32) {
        *self.dials()[dial] = v;
    }

    /// Thành dãy số, để cất hoặc gửi cho luồng khác.
    pub fn pack(&self) -> Vec<f32> {
        let mut e = self.clone();
        let mut v: Vec<f32> = e.dials().iter().map(|d| **d).collect();
        v.push(self.bw as u8 as f32);
        for m in [&self.auto_mix, &self.auto_lum] {
            v.push(m.len() as f32);
            v.extend(m.iter().flat_map(|m| [m.0 as f32, m.1, m.2]));
        }
        let s = self.skin;
        v.extend([s.amt, s.look as f32, s.light, s.pink, s.sat]);
        v.extend(self.retouch.pack());
        v
    }

    pub fn unpack(v: &[f32]) -> Option<Edit> {
        let mut e = Edit::default();
        let (dials, rest) = (v.get(..36)?, v.get(36..)?);
        e.dials().into_iter().zip(dials).for_each(|(d, v)| *d = *v);
        e.bw = *rest.first()? > 0.0;
        let mut at = 1;
        for list in [&mut e.auto_mix, &mut e.auto_lum] {
            let n = *rest.get(at)? as usize;
            *list = rest.get(at + 1..at + 1 + n * 3)?.chunks_exact(3).map(|m| ((m[0] as u8).min(35), m[1], m[2])).collect();
            at += 1 + n * 3;
        }
        if let Some(&[amt, look, light, pink, sat]) = rest.get(at..at + 5) {
            e.skin = Skin { amt, look: look as u8, light, pink, sat };
        }
        if let Some(r) = rest.get(at + 5..).and_then(Retouch::unpack) {
            e.retouch = r;
        }
        Some(e)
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
    each_row(&mut out, nw, w * (h / nh).max(1), |y, row| {
        let (y, ws) = &ys[y];
        let mut line = vec![0f32; w];
        for (j, k) in ws.iter().enumerate() {
            for (l, s) in line.iter_mut().zip(&src[(y + j) * w..]) {
                *l += s * k;
            }
        }
        for (o, (x, ws)) in row.iter_mut().zip(&xs) {
            *o = line[*x..].iter().zip(ws).map(|(a, b)| a * b).sum();
        }
    });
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
    each_row(&mut out, nw, nw, |y, row| {
        let (a, b, f) = at(y, h, nh);
        let (p, q) = (&src[a * w..][..w], &src[b * w..][..w]);
        for (o, (i, j, g)) in row.iter_mut().zip(&xs) {
            let (u, v) = (p[*i] + (p[*j] - p[*i]) * g, q[*i] + (q[*j] - q[*i]) * g);
            *o = u + (v - u) * f;
        }
    });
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
    each_row(&mut b, w, w, |y, row| {
        for ((b, a), l) in row.iter_mut().zip(&a[y * w..]).zip(&l[y * w..]) {
            *b += a * l;
        }
    });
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
    each_row(&mut mid, w, w * k.len(), |y, d| {
        let s = &src[y * w..][..w];
        for (x, o) in d.iter_mut().enumerate() {
            *o = k.iter().enumerate().map(|(i, k)| k * s[mirror(x as isize + i as isize - r, w)]).sum();
        }
    });
    let mut out = vec![0f32; w * h];
    each_row(&mut out, w, w * k.len(), |y, d| {
        for (i, k) in k.iter().enumerate() {
            for (o, s) in d.iter_mut().zip(&mid[mirror(y as isize + i as isize - r, h) * w..][..w]) {
                *o += k * s;
            }
        }
    });
    out
}

/// Dựng ảnh. rgb: w x h x 3 số 0..1 (thang sRGB). -> ảnh cùng cỡ.
pub fn render(rgb: &[f32], w: usize, h: usize, e: &Edit) -> Vec<f32> {
    render_in(rgb.to_vec(), w, h, e)
}

/// Như render, ghi đè lên chính ảnh vào: xuất ảnh lớn đỡ được một bản sao.
pub fn render_in(mut out: Vec<f32>, w: usize, h: usize, e: &Edit) -> Vec<f32> {
    assert_eq!(out.len(), w * h * 3);
    if e.is_plain() {
        return out;
    }
    let mut t = Tables(Box::new([0f32; 4 * 362]));
    let p = e.params(&mut t);
    let (row, line) = ((w * 12) as isize, (w * 4) as isize);
    let long = w.max(h) as f32;
    // SAFETY: mọi vùng nhớ đều đủ w x h, p và bảng của nó còn sống tới hết hàm
    unsafe {
        if e.highlights == 0.0 && e.shadows == 0.0 && e.texture == 0.0 && e.clarity == 0.0 {
            ces_dev(out.as_ptr(), row, out.as_mut_ptr(), row, null(), 0, null(), 0, w, h, &p, 3);
            return out;
        }
        ces_dev(out.as_ptr(), row, out.as_mut_ptr(), row, null(), 0, null(), 0, w, h, &p, 0);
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
    light(rgb, w, h).0
}

/// Số đo, kèm (độ sáng 0..100, độ đậm màu) của từng điểm.
pub fn light(rgb: &[f32], w: usize, h: usize) -> (Stats, Vec<f32>) {
    let (mut lab, mut o) = (vec![0f32; w * h * 2], [0f32; 8]);
    // SAFETY: lab đủ w x h x 2 số, o đủ 8 số
    unsafe { ces_tone_stats(rgb.as_ptr(), (w * 12) as isize, lab.as_mut_ptr(), w, h, o.as_mut_ptr()) };
    (Stats { p005: o[0], p25: o[1], med: o[2], p75: o[3], p995: o[4], clip: o[5], colour: o[6], hot: o[7] }, lab)
}

/// Đích độ sáng của Auto Tone. NaN: không có đích đó.
#[derive(Clone, Copy, Debug)]
pub struct Goal {
    pub med: f64,
    pub p25: f64,
    pub p75: f64,
    pub p995: f64,
    pub p005: f64,
    pub spread: f64,
    pub clip: f64,
    pub hot: f64,
    pub skin: f64,
    pub face: f64,
    pub top: f64,
    pub colour: f64,
}

impl Goal {
    /// Đích tính từ chính biểu đồ của ảnh.
    pub fn of(s: &Stats) -> Goal {
        let [m0, a, b, top, low, burnt, deep] = [s.med, s.p25, s.p75, s.p995, s.p005, s.clip, s.colour].map(|v| v as f64);
        let med = (m0 + ((0.46 - m0) * 0.55).clamp(-0.08, 0.09)).clamp(0.22, 0.6);
        let mut p25 = a + (med - m0) * 0.8;
        p25 += (0.20 - p25).max(0.0) * 0.5;
        let spread = b - a;
        let none = f64::NAN;
        Goal {
            med, p25, p75: none, p995: top.max(0.94).clamp(0.90, 0.982), p005: (low * 0.5).clamp(0.006, 0.03),
            spread: spread * (1.0 + 0.25 * (med - m0) / m0.max(0.1)) + (0.36 - spread) * 0.15, clip: burnt.clamp(0.003, 0.02),
            hot: none, skin: none, face: none, top: none, colour: (deep + (30.0 - deep) * 0.35).max(deep).min(deep + 3.0),
        }
    }
}

/// Dò sáu thanh sáng tối và Vibrance cho ảnh đạt đích. rgb: cạnh dài khoảng 240; faces: khung mặt chuẩn hoá, dùng khi goal có skin.
pub fn tone_to(rgb: &[f32], w: usize, h: usize, old: &Edit, g: &Goal, faces: &[[f32; 4]]) -> Edit {
    let mut e = Edit { exposure: 0.0, contrast: 0.0, highlights: 0.0, shadows: 0.0, whites: 0.0, blacks: 0.0, vibrance: 0.0, texture: 0.0, clarity: 0.0, ..old.clone() };
    let goal = [g.med, g.p25, g.p75, g.p995, g.p005, g.spread, g.clip, g.hot, g.skin, g.face, g.top, 0.15, g.colour];
    let lims = [-2.0, 2.0, -70.0, 20.0, -15.0, 70.0, -30.0, 30.0, -50.0, 20.0, -30.0, 30.0];
    let steps = [0.4, 16.0, 16.0, 16.0, 16.0, 16.0];
    let mut t = Tables(Box::new([0f32; 4 * 362]));
    let p = e.params(&mut t);
    let mut o = [0f64; 7];
    let r = ((w.max(h) as f32 * SOFT_R) as usize).max(1);
    let faces = if g.skin.is_nan() { &[] } else { faces };
    // SAFETY: các mảng đủ số phần tử ces_tone_fit cần
    unsafe { ces_tone_fit(rgb.as_ptr(), (w * 12) as isize, w, h, &p, r, SOFT_EPS, lims.as_ptr(), steps.as_ptr(), 7, goal.as_ptr(), faces.as_ptr() as *const f32, faces.len(), o.as_mut_ptr()) };
    [e.exposure, e.highlights, e.shadows, e.whites, e.blacks, e.contrast, e.vibrance] = o.map(|v| v as f32);
    (e.texture, e.clarity) = (old.texture, old.clarity);
    e
}

/// Tích chập x (c mặt phẳng h x w) với bộ trọng số o x c x k x k.
pub fn conv(x: &[f32], (c, h, w): (usize, usize, usize), weight: &[f32], bias: &[f32], k: usize, stride: usize, pad: usize) -> (Vec<f32>, (usize, usize, usize)) {
    let (hh, ww, o) = ((h + 2 * pad - k) / stride + 1, (w + 2 * pad - k) / stride + 1, bias.len());
    assert!(x.len() == c * h * w && weight.len() == o * c * k * k);
    let mut out = vec![0f32; o * hh * ww];
    // SAFETY: vừa kiểm cỡ các mảng
    unsafe { crate::net::ces_conv(x.as_ptr(), c, h, w, weight.as_ptr(), bias.as_ptr(), o, k, stride, pad, out.as_mut_ptr()) };
    (out, (o, hh, ww))
}

/// Áp bảng màu ba chiều cạnh d.
pub fn lut3d(rgb: &[f32], lut: &[f32], d: usize) -> Vec<f32> {
    assert!(lut.len() == 3 * d * d * d);
    let mut out = vec![0f32; rgb.len()];
    // SAFETY: vừa kiểm cỡ bảng, out cỡ như rgb
    unsafe { crate::tone::ces_lut3d(rgb.as_ptr(), out.as_mut_ptr(), rgb.len() / 3, lut.as_ptr(), d) };
    out
}

/// Auto Tone theo biểu đồ sáng của chính ảnh. rgb: bản nhỏ, cạnh dài khoảng 240. -> thiết lập cũ với các thanh sáng tối và Vibrance mới.
pub fn auto_tone(rgb: &[f32], w: usize, h: usize, old: &Edit) -> Edit {
    let e = Edit { exposure: 0.0, contrast: 0.0, highlights: 0.0, shadows: 0.0, whites: 0.0, blacks: 0.0, vibrance: 0.0, texture: 0.0, clarity: 0.0, ..old.clone() };
    let goal = Goal::of(&stats(&render(rgb, w, h, &e), w, h));
    Edit { texture: 0.0, clarity: 0.0, ..tone_to(rgb, w, h, old, &goal, &[]) }
}
