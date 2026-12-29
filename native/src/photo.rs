//! Dựng một ảnh từ thiết lập Develop, gọi thẳng từ Rust (giao diện 2.0, thư mục web/). Cùng công thức, cùng kết quả với apply_global và
//! auto_tone trong autoedit/engine/develop.py; Python vẫn gọi các bước rời qua ctypes.
use crate::dev::{ces_dev, ces_dev_dark, ces_dev_lum, Params};
use crate::local::Local;
use crate::fit::{guided_parts, search};
use crate::more::{Curves, Dial, More};
use crate::noise::{ces_nr_colour, ces_nr_light};
use crate::plane::{percentile, Plane};
use crate::retouch::Retouch;
use crate::tone::ces_tone_stats;
use crate::{each_row, P};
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
    /// Mọi mục còn lại (more.rs), gọi bằng e[Dial::...].
    pub more: More,
    pub curves: Curves,
    /// Masking, Spot Removal, Red Eye.
    pub local: Local,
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
pub(crate) struct Tables(Box<[f32; 4 * 362]>, Vec<f32>, Option<std::sync::Arc<crate::lut::Lut>>);

impl Tables {
    pub(crate) fn new() -> Tables {
        Tables(Box::new([0f32; 4 * 362]), vec![], None)
    }
}

impl Edit {
    pub(crate) fn params(&self, t: &mut Tables) -> Params {
        // SAFETY: Params chỉ gồm số và hai con trỏ được phép rỗng
        let mut p: Params = unsafe { std::mem::zeroed() };
        let (k, m) = ((0.0040 * self.temp, 0.0030 * self.tint), 2f32.powf(self.exposure));
        let g = [(k.0 + k.1).exp(), (-k.1).exp(), (k.1 - k.0).exp()];
        let y = 0.2126 * g[0] + 0.7152 * g[1] + 0.0722 * g[2];
        let calm = self.calibration();
        for i in 0..3 {
            let row = calm.map_or(std::array::from_fn(|j| (i == j) as u8 as f32), |c| c[i]);
            (0..3).for_each(|j| p.m[i * 3 + j] = row[j] * (g[i] / y * m));
        }
        (p.dehaze, p.air) = (self[Dial::Dehaze] / 100.0, 1.0);
        p.plain = (self.temp == 0.0 && self.tint == 0.0 && self.exposure == 0.0 && p.dehaze == 0.0 && calm.is_none()) as i32;
        if let Some(l) = self.look() {
            p.look = 1;
            [p.look_c, p.look_s, p.look_w, p.look_g, p.look_p] = l;
        }
        if self[Dial::Profile] as u32 >= crate::lut::FIRST {
            t.2 = crate::lut::get(self[Dial::Profile] as u32);
            if let Some(l) = &t.2 {
                (p.look, p.lut, p.lut_k) = (1, std::sync::Arc::as_ptr(l), l.part(self[Dial::ProfileAmount] / 100.0));
            }
        }
        (p.contrast, p.highlights, p.shadows) = (self.contrast / 100.0, self.highlights / 100.0, self.shadows / 100.0);
        (p.whites, p.blacks, p.vib, p.sat) = (self.whites / 100.0, self.blacks / 100.0, self.vibrance / 100.0, self.saturation / 100.0);
        p.bw = self.grey() as i32;
        p.tint = if self.grey() { 0.0 } else { self[Dial::CalTint] / 100.0 };
        for i in 0..4 {
            let [h, s, l] = std::array::from_fn(|k| self.more.0[Dial::ShadowHue as usize + i * 3 + k]);
            let (sin, cos) = h.to_radians().sin_cos();
            p.cg[i * 3..i * 3 + 3].copy_from_slice(&[s * 0.3 * cos, s * 0.3 * sin, l * 0.2]);
            p.grade |= (s != 0.0 || l != 0.0) as i32;
        }
        (p.cg_mid, p.cg_pow) = (self[Dial::Balance] / 100.0 * 0.3, 1.0 + (50.0 - self[Dial::Blending]) / 50.0);
        if let Some(c) = self.curve_tables() {
            t.1 = c;
            p.curves = t.1.as_ptr();
        }
        let grey: [f32; 8] = std::array::from_fn(|i| self.more.0[Dial::BwRed as usize + i]);
        for (i, (v, k)) in [(&self.hue, 0.3), (&self.sat, 0.01), (&self.lum, 0.22), (&grey, 0.3)].into_iter().enumerate() {
            if v.iter().any(|x| *x != 0.0) && (i < 3 || p.bw != 0) {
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
        self.more.pack(&mut v);
        for c in &self.curves {
            v.push(c.len() as f32);
            v.extend(c.iter().flatten());
        }
        self.local.pack(&mut v);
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
        // bản cũ hết ở đây
        if let Some(v) = rest.get(at + 5 + Retouch::LEN..) {
            let mut at = e.more.unpack(v).unwrap_or(v.len());
            for c in &mut e.curves {
                let Some(p) = v.get(at).and_then(|n| v.get(at + 1..at + 1 + *n as usize * 2)) else { break };
                *c = p.chunks_exact(2).map(|p| [p[0], p[1]]).collect();
                at += 1 + p.len();
            }
            e.local = v.get(at..).and_then(Local::unpack).unwrap_or_default();
        }
        Some(e)
    }

    pub fn is_plain(&self) -> bool {
        *self == Edit::default()
    }
}

/// Hai hệ số của phép làm mượt giữ cạnh: bản mượt = a * ảnh + b (guided trong develop.py). Bán kính lớn thì tính ở bản nhỏ.
fn smooth(l: &Plane, r: f32) -> [Plane; 2] {
    let f = 16.0 / r.max(16.0);
    let small = l.area(((l.w as f32 * f) as usize).max(1), ((l.h as f32 * f) as usize).max(1));
    let (a, b) = guided_parts(&small.v, small.w, small.h, if f < 1.0 { 16 } else { (r as usize).max(1) }, SOFT_EPS);
    [a, b].map(|v| Plane::new(small.w, small.h, 1, v))
}

/// Bản mờ cho Texture, Clarity (blur trong develop.py): mờ rộng thì trả về bản nhỏ, nơi dùng tự phóng lại.
fn soften(l: &Plane, sigma: f32) -> Plane {
    if sigma <= 8.0 {
        return l.blur(sigma as f64);
    }
    let f = 4.0 / sigma as f64;
    l.area(((l.w as f64 * f) as usize).max(1), ((l.h as f64 * f) as usize).max(1)).blur(4.0)
}

/// Chỉnh màu. rgb: w x h x 3 số 0..1 (thang sRGB). -> ảnh cùng cỡ.
pub fn render(rgb: &[f32], w: usize, h: usize, e: &Edit) -> Vec<f32> {
    render_in(rgb.to_vec(), w, h, e, 1.0)
}

/// Như render, ghi đè lên chính ảnh vào: xuất ảnh lớn đỡ được một bản sao. scale: cỡ ảnh này so với ảnh gốc.
pub fn render_in(mut out: Vec<f32>, w: usize, h: usize, e: &Edit, scale: f32) -> Vec<f32> {
    assert_eq!(out.len(), w * h * 3);
    if e.no_colour() {
        return out;
    }
    let mut t = Tables::new();
    let mut p = e.params(&mut t);
    // ảnh RAW còn dữ liệu vùng sáng ngoài khung: Highlights kéo xuống thì gom về
    if e.highlights < 0.0 && out.chunks(1 << 16).any(|c| c.iter().fold(0f32, |m, v| m.max(*v)) > 1.0005) {
        (p.pull, p.plain) = (-e.highlights / 100.0, 0);
    }
    let (nr_colour, nr_light) = (e[Dial::NrColour] / 100.0, if scale > 0.2 { e[Dial::NrLight] / 100.0 } else { 0.0 }); // ảnh rất nhỏ thì không thấy nhiễu hạt
    let nr = nr_colour > 0.0 || nr_light > 0.0;
    let rgb = &mut out;
    let (wide, long) = ((w * 12) as isize, w.max(h) as f32);
    // SAFETY: mọi vùng nhớ đều đủ w x h, mỗi dòng chỉ giao cho một luồng, p và bảng của nó còn sống tới hết hàm
    unsafe {
        let dark = (p.dehaze > 0.0).then(|| {
            let mut d = Plane::new(w, h, 1, vec![0f32; w * h]);
            ces_dev_dark(rgb.as_ptr(), wide, d.v.as_mut_ptr(), (w * 4) as isize, w, h, &p);
            p.air = air(rgb, w, &p);
            soften(&d, long * 0.02)
        });
        let mist = dark.as_ref().map(|d| d.stretched(w, h));
        let plain = [e.highlights, e.shadows, e.texture, e.clarity].iter().all(|v| *v == 0.0);
        if plain && mist.is_none() {
            ces_dev(rgb.as_ptr(), wide, rgb.as_mut_ptr(), wide, null(), 0, null(), 0, w, h, &p, if nr { 4 } else { 3 });
        }
        let rgb = P::new(rgb.as_mut_ptr(), wide);
        let whole = |y: usize, lum: *const f32, job: i32| {
            let fog = mist.as_ref().filter(|_| job == 0).map(|m| { let mut o = vec![0f32; w]; m(y, &mut o); o });
            ces_dev(rgb.row(y, 1).as_ptr(), wide, rgb.row_mut(y, 1).as_mut_ptr(), wide, fog.as_ref().map_or(null(), |f| f.as_ptr()), 0, lum, 0, w, 1, &p, job)
        };
        if !plain || mist.is_some() {
        let mut l = Plane::new(w, h, 1, vec![0f32; w * h]);
        each_row(&mut l.v, w, w * 8, |y, l| {
            whole(y, null(), 0);
            ces_dev_lum(rgb.row(y, 1).as_ptr(), wide, l.as_mut_ptr(), 0, null(), 0, w, 1, &p, 0, 0.0);
        });
        // mỗi bước cần bản mờ của bước trước nên phải đi hết ảnh; bước cuối thì đổi màu luôn trong cùng lượt
        let steps: Vec<(i32, f32, f32)> = [(1, 1.0, 0.0), (2, e.texture, (long * 0.0012).max(0.8)), (3, e.clarity, long * 0.012)].into_iter().filter(|s| s.1 != 0.0).collect();
        for (i, &(job, k, sigma)) in steps.iter().enumerate() {
            let maps: Vec<Plane> = match job { 1 if e.highlights == 0.0 && e.shadows == 0.0 => vec![], 1 => smooth(&l, long * SOFT_R).into(), _ => vec![soften(&l, sigma)] };
            let soft: Vec<_> = maps.iter().map(|m| m.stretched(w, h)).collect();
            each_row(&mut l.v, w, w * 8, |y, l| {
                let mut rows: Vec<Vec<f32>> = soft.iter().map(|s| { let mut o = vec![0f32; w]; s(y, &mut o); o }).collect();
                if let [a, b] = &mut rows[..] {
                    a.iter_mut().zip(b).zip(&*l).for_each(|((a, b), l)| *a = *a * l + *b);
                }
                ces_dev_lum(null(), 0, l.as_mut_ptr(), 0, rows.first().map_or(null(), |r| r.as_ptr()), 0, w, 1, &p, job, k / 100.0);
                if i + 1 == steps.len() {
                    whole(y, l.as_ptr(), 1 + nr as i32);
                }
            });
        }
        }
        if nr {
            let lab = rgb.row_mut(0, 1).as_mut_ptr();
            if nr_colour > 0.0 {
                ces_nr_colour(lab, wide, w, h, nr_colour, e[Dial::NrColourDetail] / 100.0, e[Dial::NrColourSmooth] / 100.0);
            }
            if nr_light > 0.0 {
                ces_nr_light(lab, wide, 3, w, h, nr_light, e[Dial::NrLightDetail] / 100.0, e[Dial::NrLightContrast] / 100.0);
            }
            ces_dev(lab, wide, lab, wide, null(), 0, null(), 0, w, h, &Edit::default().params(&mut Tables::new()), 1);
        }
    }
    out
}

/// Mức sáng của trời, nền (Dehaze): gần chỗ sáng nhất của ảnh tuyến tính sau WB, Exposure.
fn air(rgb: &[f32], w: usize, p: &Params) -> f32 {
    let mut top: Vec<f32> = rgb.chunks_exact(w * 3).step_by(6).flat_map(|r| r.chunks_exact(3).step_by(6)).map(|q| {
        let l = [q[0], q[1], q[2]].map(|v| crate::dev::to_linear(v.clamp(0.0, 1.0)));
        (0..3).map(|i| (0..3).map(|j| p.m[i * 3 + j] * l[j]).sum::<f32>()).fold(0.0, f32::max)
    }).collect();
    percentile(&mut top, 99.5).max(0.3)
}

/// Làm nét khi xuất, trên độ sáng L của Lab, màu giữ nguyên. Khác biệt nhỏ hơn 0,6 thì bỏ, để vùng phẳng không bị sần.
pub fn sharpen(p: &mut Plane, sigma: f64, amount: f32) {
    let (w, h, wide) = (p.w, p.h, (p.w * 12) as isize);
    let none = Edit::default().params(&mut Tables::new());
    let mut l = Plane::new(w, h, 1, vec![0f32; w * h]);
    let rgb = P::new(p.v.as_mut_ptr(), wide);
    // SAFETY: các vùng nhớ đủ w x h, mỗi dòng chỉ giao cho một luồng; none không trỏ tới bảng nào
    unsafe {
        ces_dev_lum(p.v.as_ptr(), wide, l.v.as_mut_ptr(), (w * 4) as isize, null(), 0, w, h, &none, 4, 0.0);
        let soft = l.blur(sigma);
        each_row(&mut l.v, w, w * 8, |y, l| {
            for (l, s) in l.iter_mut().zip(&soft.v[y * w..]) {
                let d = *l - s;
                *l = (*l + if d.abs() < 0.6 { 0.0 } else { amount * d }) * 0.01;
            }
            let q = rgb.row_mut(y, w * 3).as_mut_ptr();
            ces_dev(q, wide, q, wide, null(), 0, null(), 0, w, 1, &none, 0);
            ces_dev(q, wide, q, wide, null(), 0, l.as_ptr(), 0, w, 1, &none, 1);
        });
    }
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

/// Mặt và áo của các chủ thể: những chỗ Auto Tone không được làm cháy. faces: khung mặt chuẩn hoá.
pub fn precious(faces: &[[f32; 4]]) -> Vec<[f32; 4]> {
    let big = faces.iter().map(|f| f[2] * f[3]).fold(0f32, f32::max);
    faces.iter().filter(|f| f[2] * f[3] >= 0.3 * big).flat_map(|&[x, y, w, h]| [[x + 0.15 * w, y + 0.15 * h, 0.7 * w, 0.75 * h], [x - 0.25 * w, y + 1.35 * h, 1.5 * w, 1.9 * h]]).collect()
}

/// Dò sáu thanh sáng tối và Vibrance cho ảnh đạt đích: các thanh khác trước, còn thiếu sáng mới nâng Exposure. rgb: cạnh dài khoảng 240;
/// faces: khung mặt chuẩn hoá, dùng khi goal có skin; keep: chỗ không được làm cháy thêm (precious).
/// soft: 0 như ảnh thường, 1 là chân dung: mở vùng tối nhiều hơn (Shadows, Blacks), không tăng tương phản.
pub fn tone_to(rgb: &[f32], w: usize, h: usize, old: &Edit, g: &Goal, faces: &[[f32; 4]], keep: &[[f32; 4]], soft: f64) -> Edit {
    let mut e = Edit { exposure: 0.0, contrast: 0.0, highlights: 0.0, shadows: 0.0, whites: 0.0, blacks: 0.0, vibrance: 0.0, texture: 0.0, clarity: 0.0, ..old.clone() };
    let goal = [g.med, g.p25, g.p75, g.p995, g.p005, g.spread, g.clip, g.hot, g.skin, g.face, g.top, 0.15, g.colour];
    let lims = [-2.0, 2.0, -70.0 - 10.0 * soft, 20.0, -15.0, 70.0 + 30.0 * soft, -30.0, 30.0, -50.0, 20.0 + 40.0 * soft, -30.0, 30.0 - 40.0 * soft];
    let steps = [0.4, 16.0, 16.0, 16.0, 16.0, 16.0];
    // vòng dò không có bước Dehaze: khử sương trước rồi mới dò
    let haze = e[Dial::Dehaze];
    let clear;
    let rgb = if haze > 0.0 {
        let mut d = Edit::default();
        d[Dial::Dehaze] = haze;
        clear = render(rgb, w, h, &d);
        &clear[..]
    } else {
        rgb
    };
    let mut t = Tables::new();
    let mut p = e.params(&mut t);
    p.dehaze = p.dehaze.min(0.0);
    let r = ((w.max(h) as f32 * SOFT_R) as usize).max(1);
    let faces = if g.skin.is_nan() { &[] } else { faces };
    assert_eq!(rgb.len(), w * h * 3);
    // SAFETY: vừa kiểm cỡ rgb
    let (o, _) = unsafe { search(rgb.as_ptr(), (w * 12) as isize, w, h, &p, r, SOFT_EPS, lims, steps, 7, goal, faces, Some(keep), 800.0 * soft) };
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
    Edit { texture: 0.0, clarity: 0.0, ..tone_to(rgb, w, h, old, &goal, &[], &[], 0.0) }
}
