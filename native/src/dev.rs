//! Các bước chỉnh màu của Develop, tính theo từng điểm ảnh: sáng + profile, thanh Tone, màu, làm nét, tối góc.
//! Mỗi bước là một hàm chạy trên khối N điểm (từng kênh một mảng) để trình biên dịch gộp thành lệnh SIMD. Công thức giống
//! bản numpy trong autoedit/engine/develop.py; phần làm mờ (cần cả vùng ảnh) vẫn do OpenCV làm, ở phía Python.
use crate::{spread, P};

/// Chạy thân vòng lặp cho từng dòng. Thân được đặt thẳng vào hàm có AVX2 (closure thường bị tách riêng, chạy bằng SSE2 chậm hơn nhiều).
macro_rules! lines {
    ($w:expr, $h:expr, [$($k:ident: $t:ty),*], |$y:ident| $body:block) => {{
        #[inline(always)]
        #[allow(clippy::too_many_arguments)]
        unsafe fn one($($k: $t,)* $y: usize) $body
        #[cfg(target_arch = "x86_64")]
        #[target_feature(enable = "avx2")]
        #[allow(clippy::too_many_arguments)]
        unsafe fn wide($($k: $t,)* y0: usize, y1: usize) {
            for y in y0..y1 {
                one($($k,)* y)
            }
        }
        #[cfg(target_arch = "x86_64")]
        let avx2 = is_x86_feature_detected!("avx2");
        spread($w, $h, |y0, y1| unsafe {
            #[cfg(target_arch = "x86_64")]
            if avx2 {
                return wide($($k,)* y0, y1);
            }
            for y in y0..y1 {
                one($($k,)* y)
            }
        });
    }};
}

pub(crate) use lines;

pub(crate) const N: usize = 16;
pub(crate) type V = [f32; N];

// ------------------------------------------------------------------ hàm toán không rẽ nhánh
/// max, min viết bằng phép so sánh. f32::max và f32::min có quy tắc riêng cho NaN: WebAssembly không có lệnh tương ứng nên mỗi số thành một
/// lời gọi hàm, chậm hơn cả chục lần. NaN thì ra số kia, như f32::max.
pub(crate) trait Fast {
    fn hi(self, b: f32) -> f32;
    fn lo(self, b: f32) -> f32;
}

impl Fast for f32 {
    #[inline(always)]
    fn hi(self, b: f32) -> f32 {
        if self > b { self } else { b }
    }

    #[inline(always)]
    fn lo(self, b: f32) -> f32 {
        if self < b { self } else { b }
    }
}

#[inline(always)]
pub(crate) fn log2(x: f32) -> f32 {
    let b = x.to_bits() as i32;
    let e = b.wrapping_sub(0x3f35_04f3) >> 23;
    let m = f32::from_bits(b.wrapping_sub(e << 23) as u32);
    let t = (m - 1.0) / (m + 1.0);
    let q = t * t;
    e as f32 + t * (2.885_390_1 + q * (0.961_796_7 + q * (0.577_078 + q * (0.412_198_6 + q * 0.320_598_9))))
}

#[inline(always)]
pub(crate) fn exp2(x: f32) -> f32 {
    let x = x.hi(-120.0).lo(120.0);
    // SAFETY: đã chặn trong -120..120. Cộng 128 rồi cắt phần lẻ = làm tròn, có lệnh SIMD trên mọi CPU (floor thì không)
    #[cfg(not(target_arch = "wasm32"))]
    let (n, r) = {
        let n: i32 = unsafe { (x + 128.5).to_int_unchecked::<i32>() } - 128;
        (n, n as f32)
    };
    // WebAssembly: phép đổi trên không chạy theo khối. Cộng 1,5 * 2^23 thì phần nguyên nằm sẵn ở các bit cuối
    #[cfg(target_arch = "wasm32")]
    let (n, r) = {
        const BIG: f32 = 12_582_912.0;
        let t = x + BIG;
        ((t.to_bits() as i32).wrapping_sub(BIG.to_bits() as i32), t - BIG)
    };
    let f = x - r;
    let p = 1.0 + f * (0.693_147_2 + f * (0.240_226_5 + f * (0.055_504_11 + f * (0.009_618_13 + f * (0.001_333_36 + f * 0.000_154_035)))));
    p * f32::from_bits(((n + 127) << 23) as u32)
}

#[inline(always)]
fn pow(x: f32, p: f32) -> f32 {
    exp2(p * log2(x))
}

#[inline(always)]
pub(crate) fn pick(c: bool, a: f32, b: f32) -> f32 {
    if c { a } else { b }
}

#[inline(always)]
pub(crate) fn clip(x: f32) -> f32 {
    x.hi(0.0).lo(1.0)
}

#[inline(always)]
pub(crate) fn step(e0: f32, k: f32, x: f32) -> f32 {
    let t = clip((x - e0) * k);
    t * t * (3.0 - 2.0 * t)
}

#[inline(always)]
pub(crate) fn to_linear(x: f32) -> f32 {
    pick(x <= 0.04045, x * (1.0 / 12.92), pow((x.hi(0.04) + 0.055) * (1.0 / 1.055), 2.4))
}

#[inline(always)]
pub(crate) fn to_srgb(x: f32) -> f32 {
    pick(x <= 0.003_130_8, x * 12.92, 1.055 * pow(x.hi(0.003), 1.0 / 2.4) - 0.055)
}

/// sin(2πx) với x trong khoảng 0..1
#[inline(always)]
fn sin1(x: f32) -> f32 {
    let u = 0.5 - x;
    let v = pick(u.abs() > 0.25, 0.5f32.copysign(u) - u, u) * std::f32::consts::TAU;
    let q = v * v;
    v * (1.0 + q * (-0.166_666_67 + q * (0.008_333_33 + q * (-0.000_198_412_7 + q * 2.755_7e-6))))
}

/// Góc màu của (a, b), độ, 0..360
#[inline(always)]
fn hue(a: f32, b: f32) -> f32 {
    let (x, y) = (a.abs(), b.abs());
    let z = x.lo(y) / x.hi(y).hi(1e-12);
    let q = z * z;
    let t = z * (0.999_977_26 + q * (-0.332_623_47 + q * (0.193_543_46 + q * (-0.116_432_87 + q * (0.052_653_32 - q * 0.011_721_2))))) * 57.295_78;
    let t = pick(y > x, 90.0 - t, t);
    let t = pick(a < 0.0, 180.0 - t, t);
    pick(b < 0.0, 360.0 - t, t)
}

/// exp(-((x - c) / w)²)
#[inline(always)]
pub(crate) fn bell(x: f32, c: f32, w: f32) -> f32 {
    let t = (x - c) / w;
    exp2(-1.442_695 * t * t)
}

// ------------------------------------------------------------------ đổi không gian màu (hằng số như OpenCV, D65)
#[inline(always)]
fn lab_f(t: f32) -> f32 {
    pick(t > 0.008856, pow(t.hi(0.008), 1.0 / 3.0), 7.787 * t + 16.0 / 116.0)
}

#[inline(always)]
pub(crate) fn lin_to_lab(c: &mut [V; 3]) {
    for i in 0..N {
        let (r, g, b) = (clip(c[0][i]), clip(c[1][i]), clip(c[2][i]));
        let fx = lab_f((0.412453 * r + 0.357580 * g + 0.180423 * b) * (1.0 / 0.950456));
        let y = 0.212671 * r + 0.715160 * g + 0.072169 * b;
        let fy = lab_f(y);
        let fz = lab_f((0.019334 * r + 0.119193 * g + 0.950227 * b) * (1.0 / 1.088754));
        c[0][i] = pick(y > 0.008856, 116.0 * fy - 16.0, 903.3 * y);
        c[1][i] = 500.0 * (fx - fy);
        c[2][i] = 200.0 * (fy - fz);
    }
}

#[inline(always)]
fn inv_f(t: f32) -> f32 {
    pick(t > 0.206_893, t * t * t, (t - 16.0 / 116.0) * (1.0 / 7.787))
}

#[inline(always)]
pub(crate) fn lab_to_lin(c: &mut [V; 3]) {
    for i in 0..N {
        let l = c[0][i];
        let y0 = l * (1.0 / 903.3);
        let fy = pick(l > 8.0, (l + 16.0) * (1.0 / 116.0), 7.787 * y0 + 16.0 / 116.0);
        let y = pick(l > 8.0, fy * fy * fy, y0);
        let x = inv_f(fy + c[1][i] * 0.002) * 0.950456;
        let z = inv_f(fy - c[2][i] * 0.005) * 1.088754;
        c[0][i] = clip(3.240479 * x - 1.53715 * y - 0.498535 * z);
        c[1][i] = clip(-0.969256 * x + 1.875991 * y + 0.041556 * z);
        c[2][i] = clip(0.055648 * x - 0.204043 * y + 1.057311 * z);
    }
}

#[inline(always)]
pub(crate) fn each(c: &mut [V; 3], f: impl Fn(f32) -> f32) {
    for k in c.iter_mut() {
        for v in k.iter_mut() {
            *v = f(*v);
        }
    }
}

#[inline(always)]
fn to_lab(c: &mut [V; 3]) {
    each(c, |v| to_linear(clip(v)));
    lin_to_lab(c);
}

#[inline(always)]
fn to_rgb(c: &mut [V; 3]) {
    lab_to_lin(c);
    each(c, |v| clip(to_srgb(v)));
}

// ------------------------------------------------------------------ thông số từ Python (develop.Params, cùng thứ tự)
#[repr(C)]
pub struct Params {
    pub(crate) m: [f32; 9], // tuyến tính: ma trận màu nhân WB và Exposure
    pub(crate) plain: i32,  // 1: không có gì phải làm trong không gian tuyến tính
    pub(crate) dehaze: f32,
    pub(crate) air: f32,
    pub(crate) pull: f32,
    pub(crate) look_c: f32,
    pub(crate) look_s: f32,
    pub(crate) look_w: f32,
    pub(crate) look_g: f32,
    pub(crate) look_p: f32,
    pub(crate) look: i32,
    pub(crate) contrast: f32,
    pub(crate) highlights: f32,
    pub(crate) shadows: f32,
    pub(crate) whites: f32,
    pub(crate) blacks: f32,
    pub(crate) vib: f32,
    pub(crate) sat: f32,
    pub(crate) tint: f32,
    pub(crate) cg: [f32; 12], // (dịch a, dịch b, dịch sáng) của vùng tối, giữa, sáng, toàn ảnh
    pub(crate) cg_mid: f32,
    pub(crate) cg_pow: f32,
    pub(crate) grade: i32,
    pub(crate) bw: i32,
    pub(crate) mix: i32, // bit 0 có bảng hue, 1 sat, 2 lum, 3 đen trắng
    pub(crate) curves: *const f32, // 3 x 4096, rỗng = không có
    pub(crate) table: *const f32,  // 4 x 362: dịch hue, nhân sat, dịch sáng, dịch sáng đen trắng theo từng độ
    pub(crate) lut: *const crate::lut::Lut, // bảng màu của profile, rỗng = không có
    pub(crate) lut_k: f32,
}
unsafe impl Sync for Params {}

/// Sáng, WB, Dehaze, profile: RGB -> Lab
#[inline(always)]
fn light(p: &Params, c: &mut [V; 3], dark: Option<&V>) {
    if p.plain == 0 {
        each(c, to_linear);
        for i in 0..N {
            let (r, g, b) = (c[0][i], c[1][i], c[2][i]);
            c[0][i] = p.m[0] * r + p.m[1] * g + p.m[2] * b;
            c[1][i] = p.m[3] * r + p.m[4] * g + p.m[5] * b;
            c[2][i] = p.m[6] * r + p.m[7] * g + p.m[8] * b;
        }
        if let Some(d) = dark {
            for i in 0..N {
                let v = (p.dehaze * 0.6 * d[i] / p.air).hi(0.0).lo(0.85);
                let k = 1.0 / (1.0 - v);
                for q in c.iter_mut() {
                    q[i] = (q[i] - v * p.air) * k;
                }
            }
        } else if p.dehaze < 0.0 {
            let (k, o) = (1.0 + p.dehaze * 0.55, p.dehaze * 0.55 * 0.75);
            each(c, |v| v * k - o);
        }
        if p.pull > 0.0 {
            for i in 0..N {
                let m = c[0][i].hi(c[1][i]).hi(c[2][i]);
                let t = (m - 0.55).hi(0.0) * (1.0 / 0.45);
                let want = (0.55 + 0.45 * (t / (1.0 + t) * 1.25)).lo(m);
                let s = pick(m > 0.55, 1.0 + p.pull * (want / m.hi(1e-6) - 1.0), 1.0);
                for q in c.iter_mut() {
                    q[i] *= s;
                }
            }
        }
        if p.look == 0 {
            return lin_to_lab(c);
        }
        each(c, |v| to_srgb(clip(v)));
    }
    // SAFETY: rỗng hoặc trỏ tới bảng mà người gọi còn giữ
    if let Some(t) = unsafe { p.lut.as_ref() } {
        for i in 0..N {
            let x = [c[0][i], c[1][i], c[2][i]].map(clip);
            let y = t.at(x);
            (0..3).for_each(|k| c[k][i] = clip(x[k] + (y[k] - x[k]) * p.lut_k));
        }
    } else if p.look != 0 {
        if p.look_c != 0.0 {
            let k = p.look_c * 0.9 / std::f32::consts::TAU;
            each(c, |v| {
                let v = clip(v);
                v - k * sin1(v)
            });
        }
        to_lab(c);
        for i in 0..N {
            let (a, b) = (c[1][i], c[2][i]);
            let mut f = 1.0 + p.look_s;
            if p.look_g != 0.0 || p.look_p != 0.0 {
                let h = hue(a, b);
                f += p.look_g * (bell(h, 150.0, 50.0) + bell(h, 250.0, 40.0)) - p.look_p * bell(h, 55.0, 22.0);
            }
            c[1][i] = a * f;
            c[2][i] = b * f + p.look_w * 6.0;
        }
        to_rgb(c);
    }
    to_lab(c);
}

/// Contrast trên độ sáng 0..1
#[inline(always)]
pub(crate) fn contrast(p: &Params, l: &mut V) {
    if p.contrast != 0.0 {
        let k = p.contrast * 0.75 / std::f32::consts::TAU;
        for v in l.iter_mut() {
            *v -= k * sin1(clip(*v));
        }
    }
}

/// Highlights, Shadows (soft: bản đã làm mượt giữ cạnh), Whites, Blacks
#[inline(always)]
pub(crate) fn levels(p: &Params, l: &mut V, soft: Option<&V>) {
    if let Some(s) = soft {
        for i in 0..N {
            let b = s[i];
            let up = p.shadows * 0.30 * (1.0 - step(0.0, 1.0 / 0.6, b)) * clip(0.35 + 0.65 * b / 0.6);
            l[i] += up + p.highlights * 0.30 * step(0.35, 1.0 / 0.65, b);
        }
    }
    if p.whites != 0.0 {
        for v in l.iter_mut() {
            *v += p.whites * 0.18 * step(0.45, 1.0 / 0.55, *v);
        }
    }
    if p.blacks != 0.0 {
        for v in l.iter_mut() {
            *v += p.blacks * 0.15 * (1.0 - step(0.0, 2.0, *v));
        }
    }
}

/// Bảng 361 mức theo độ, nội suy. at: bảng thứ mấy
#[inline(always)]
unsafe fn by_hue(p: &Params, at: usize, h: &V) -> V {
    let t = p.table.add(at * 362);
    let mut o = [0f32; N];
    for i in 0..N {
        let x = h[i].hi(0.0).lo(360.0);
        let k: i32 = x.to_int_unchecked();
        let f = x - k as f32;
        let a = *t.add(k as usize);
        o[i] = a + (*t.add(k as usize + 1) - a) * f;
    }
    o
}

/// Curve, Color Mixer, Vibrance, đen trắng, Color Grading: Lab -> RGB (keep: ra Lab)
#[inline(always)]
pub(crate) unsafe fn colour(p: &Params, c: &mut [V; 3], keep: bool) {
    let in_lab = keep || p.mix & 4 != 0 || p.vib != 0.0 || p.sat != 0.0 || p.bw != 0 || p.grade != 0 || p.tint != 0.0;
    let in_rgb = !p.curves.is_null() || p.mix != 0;
    let (mut lum, mut mono) = ([0f32; N], [0f32; N]);
    if in_rgb {
        to_rgb(c);
        if !p.curves.is_null() {
            for (k, q) in c.iter_mut().enumerate() {
                let t = p.curves.add(k * 4096);
                for v in q.iter_mut() {
                    let i: i32 = (*v * 4095.0 + 0.5).to_int_unchecked();
                    *v = clip(*t.add(i as usize));
                }
            }
        }
        if p.mix != 0 {
            let (mut h, mut s, mut v) = ([0f32; N], [0f32; N], [0f32; N]);
            for i in 0..N {
                let (r, g, b) = (c[0][i], c[1][i], c[2][i]);
                let hi = r.hi(g).hi(b);
                let d = hi - r.lo(g).lo(b);
                let k = 60.0 / (d + f32::EPSILON);
                let t = pick(hi == r, (g - b) * k, pick(hi == g, (b - r) * k + 120.0, (r - g) * k + 240.0));
                h[i] = pick(t < 0.0, t + 360.0, t);
                s[i] = d / (hi + f32::EPSILON);
                v[i] = hi;
            }
            // Hue trước, rồi Saturation, Luminance tính theo màu đã đổi
            if p.mix & 1 != 0 {
                let dh = by_hue(p, 0, &h);
                for i in 0..N {
                    let t = h[i] + dh[i];
                    h[i] = pick(t < 0.0, t + 360.0, pick(t >= 360.0, t - 360.0, t));
                }
            }
            if p.mix & 2 != 0 {
                let ds = by_hue(p, 1, &h);
                for i in 0..N {
                    s[i] = clip(s[i] * (1.0 + ds[i]));
                }
            }
            if p.mix & 4 != 0 {
                lum = by_hue(p, 2, &h);
                for i in 0..N {
                    lum[i] *= s[i].sqrt();
                }
            }
            if p.mix & 8 != 0 {
                mono = by_hue(p, 3, &h);
                for i in 0..N {
                    mono[i] *= s[i].sqrt();
                }
            }
            if p.mix & 3 != 0 {
                for i in 0..N {
                    let t = h[i] * (1.0 / 60.0);
                    for (q, n) in c.iter_mut().zip([5.0f32, 3.0, 1.0]) {
                        let k = n + t;
                        let k = pick(k >= 6.0, k - 6.0, k);
                        q[i] = v[i] - v[i] * s[i] * clip(k.lo(4.0 - k));
                    }
                }
            }
        }
        if !in_lab {
            return;
        }
        to_lab(c);
    }
    if p.mix & 4 != 0 {
        for i in 0..N {
            c[0][i] = (c[0][i] + lum[i]).hi(0.0).lo(100.0);
        }
    }
    if p.vib != 0.0 || p.sat != 0.0 {
        for i in 0..N {
            let (a, b) = (c[1][i], c[2][i]);
            let mut f = 1.0 + p.sat;
            if p.vib != 0.0 {
                let skin = if p.vib > 0.0 { 1.0 - 0.6 * bell(hue(a, b), 55.0, 25.0) } else { 1.0 };
                f *= 1.0 + p.vib * clip(1.0 - (a * a + b * b).sqrt() * (1.0 / 70.0)) * skin;
            }
            c[1][i] = a * f;
            c[2][i] = b * f;
        }
    }
    if p.bw != 0 {
        if p.mix & 8 != 0 {
            for i in 0..N {
                c[0][i] = (c[0][i] + mono[i]).hi(0.0).lo(100.0);
            }
        }
        c[1] = [0.0; N];
        c[2] = [0.0; N];
    }
    if p.grade != 0 {
        let (mut ws, mut wm, mut wh) = ([0f32; N], [0f32; N], [0f32; N]);
        for i in 0..N {
            let x = clip(c[0][i] * 0.01 - p.cg_mid);
            ws[i] = (1.0 - x) * (1.0 - x);
            wh[i] = x * x;
            wm[i] = clip(1.0 - ws[i] - wh[i]);
        }
        if p.cg_pow != 1.0 {
            for q in [&mut ws, &mut wm, &mut wh] {
                for v in q.iter_mut() {
                    *v = pick(*v > 0.0, pow(v.hi(1e-20), p.cg_pow), 0.0);
                }
            }
        }
        for (g, w) in p.cg.chunks_exact(3).zip([&ws, &wm, &wh, &[1f32; N]]) {
            for i in 0..N {
                c[1][i] += g[0] * w[i];
                c[2][i] += g[1] * w[i];
                c[0][i] = (c[0][i] + g[2] * w[i]).hi(0.0).lo(100.0);
            }
        }
    }
    if p.tint != 0.0 {
        for i in 0..N {
            let d = 1.0 - clip(c[0][i] * 0.01);
            c[1][i] += p.tint * 12.0 * d * d;
        }
    }
    if !keep {
        to_rgb(c);
    }
}

// ------------------------------------------------------------------ đọc / ghi từng khối trong một dòng
#[inline(always)]
pub(crate) fn load(s: &[f32]) -> [V; 3] {
    let mut c = [[0f32; N]; 3];
    if s.len() == N * 3 {
        for i in 0..N {
            c[0][i] = s[i * 3];
            c[1][i] = s[i * 3 + 1];
            c[2][i] = s[i * 3 + 2];
        }
    } else {
        for (i, q) in s.chunks_exact(3).enumerate() {
            c[0][i] = q[0];
            c[1][i] = q[1];
            c[2][i] = q[2];
        }
    }
    c
}

#[inline(always)]
fn save(c: &[V; 3], d: &mut [f32]) {
    if d.len() == N * 3 {
        for i in 0..N {
            d[i * 3] = c[0][i];
            d[i * 3 + 1] = c[1][i];
            d[i * 3 + 2] = c[2][i];
        }
    } else {
        for (i, q) in d.chunks_exact_mut(3).enumerate() {
            q[0] = c[0][i];
            q[1] = c[1][i];
            q[2] = c[2][i];
        }
    }
}

#[inline(always)]
pub(crate) fn load1(s: &[f32]) -> V {
    let mut o = [0f32; N];
    o[..s.len()].copy_from_slice(s);
    o
}

#[inline(always)]
unsafe fn part(p: P<f32>, y: usize, x: usize, n: usize) -> Option<V> {
    if p.null() {
        None
    } else {
        Some(load1(std::slice::from_raw_parts(p.row(y, 1).as_ptr().add(x), n)))
    }
}

/// Tham số chung: src, dst là ảnh float32 ba kênh w x h (có thể là cùng một ảnh); các ảnh một kênh có thể rỗng.
/// job: 0 RGB -> Lab (light); 1 Lab + kênh sáng -> RGB (colour); 2 như 1 nhưng ra Lab; 3 làm hết trong một lượt; 4 như 3, ra Lab.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ h dòng.
#[no_mangle]
pub unsafe extern "C" fn ces_dev(
    src: *const f32, ss: isize, dst: *mut f32, ds: isize, dark: *const f32, ks: isize, lum: *const f32, ls: isize,
    w: usize, h: usize, p: *const Params, job: i32,
) {
    let (s, d, k, l, p) = (P::new(src, ss), P::new(dst as *const f32, ds), P::new(dark, ks), P::new(lum, ls), &*p);
    lines!(w, h, [s: P<f32>, d: P<f32>, k: P<f32>, l: P<f32>, p: &Params, w: usize, job: i32], |y| {
        let (a, b) = (s.row(y, w * 3), d.row_mut(y, w * 3));
        for (i, o) in b.chunks_mut(N * 3).enumerate() {
            let (x, n) = (i * N, o.len() / 3);
            let mut c = load(&a[x * 3..(x + n) * 3]);
            if job == 0 || job >= 3 {
                light(p, &mut c, part(k, y, x, n).as_ref());
            }
            if job >= 3 {
                let mut v = c[0];
                for q in v.iter_mut() {
                    *q *= 0.01;
                }
                contrast(p, &mut v);
                levels(p, &mut v, None);
                for i in 0..N {
                    c[0][i] = clip(v[i]) * 100.0;
                }
            }
            if job > 0 {
                if let Some(v) = part(l, y, x, n) {
                    for i in 0..N {
                        c[0][i] = clip(v[i]) * 100.0;
                    }
                }
                colour(p, &mut c, job == 2 || job == 4);
            }
            save(&c, o);
        }
    });
}

/// Kênh tối nhất của ảnh đã qua WB, Exposure (cho Dehaze).
/// # Safety
/// Như ces_dev.
#[no_mangle]
pub unsafe extern "C" fn ces_dev_dark(src: *const f32, ss: isize, dst: *mut f32, ds: isize, w: usize, h: usize, p: *const Params) {
    let (s, d, p) = (P::new(src, ss), P::new(dst as *const f32, ds), &*p);
    lines!(w, h, [s: P<f32>, d: P<f32>, p: &Params, w: usize], |y| {
        let (a, b) = (s.row(y, w * 3), d.row_mut(y, w));
        for (q, o) in a.chunks(N * 3).zip(b.chunks_mut(N)) {
            let mut c = load(q);
            each(&mut c, to_linear);
            let mut v = [0f32; N];
            for i in 0..N {
                let (r, g, b) = (c[0][i], c[1][i], c[2][i]);
                let x = p.m[0] * r + p.m[1] * g + p.m[2] * b;
                let y = p.m[3] * r + p.m[4] * g + p.m[5] * b;
                v[i] = x.lo(y).lo(p.m[6] * r + p.m[7] * g + p.m[8] * b);
            }
            o.copy_from_slice(&v[..o.len()]);
        }
    });
}

/// Các bước trên kênh sáng (0..1). job: 0 tách từ lab + Contrast; 1 Highlights, Shadows, Whites, Blacks; 2 Texture; 3 Clarity;
/// 4 độ sáng Lab của ảnh RGB (cho làm nét). src: ảnh ba kênh (job 0, 4), soft: bản làm mờ, k: mức của Texture / Clarity.
/// # Safety
/// Như ces_dev.
#[no_mangle]
pub unsafe extern "C" fn ces_dev_lum(
    src: *const f32, ss: isize, lum: *mut f32, ls: isize, soft: *const f32, fs: isize, w: usize, h: usize, p: *const Params, job: i32, k: f32,
) {
    let (s, l, f, p) = (P::new(src, ss), P::new(lum as *const f32, ls), P::new(soft, fs), &*p);
    lines!(w, h, [s: P<f32>, l: P<f32>, f: P<f32>, p: &Params, w: usize, job: i32, k: f32], |y| {
        let line = l.row_mut(y, w);
        for (i, o) in line.chunks_mut(N).enumerate() {
            let (x, n) = (i * N, o.len());
            let mut v = if job == 0 || job == 4 {
                let mut c = load(&s.row(y, w * 3)[x * 3..(x + n) * 3]);
                if job == 4 {
                    each(&mut c, |v| to_linear(clip(v)));
                    for i in 0..N {
                        let y = 0.212671 * c[0][i] + 0.715160 * c[1][i] + 0.072169 * c[2][i];
                        c[0][i] = pick(y > 0.008856, 116.0 * pow(y.hi(0.008), 1.0 / 3.0) - 16.0, 903.3 * y);
                    }
                } else {
                    for v in c[0].iter_mut() {
                        *v *= 0.01;
                    }
                }
                c[0]
            } else {
                load1(o)
            };
            let b = part(f, y, x, n);
            match (job, b) {
                (0, _) => contrast(p, &mut v),
                (1, b) => levels(p, &mut v, b.as_ref()),
                (2, Some(b)) => {
                    for i in 0..N {
                        v[i] += k * 0.9 * (v[i] - b[i]);
                    }
                }
                (3, Some(b)) => {
                    for i in 0..N {
                        let m = 2.0 * clip(v[i]) - 1.0;
                        v[i] += k * 0.6 * (v[i] - b[i]) * (1.0 - m * m);
                    }
                }
                _ => {}
            }
            o.copy_from_slice(&v[..n]);
        }
    });
}

/// Làm nét kênh sáng, ghi đè lên rgb. lum: độ sáng 0..100, soft: bản mờ, edge: độ mạnh của cạnh (rỗng = không dùng Masking).
/// # Safety
/// Như ces_dev.
#[no_mangle]
pub unsafe extern "C" fn ces_dev_crisp(
    rgb: *mut f32, rs: isize, lum: *const f32, ls: isize, soft: *const f32, fs: isize, edge: *const f32, es: isize, w: usize, h: usize,
    amount: f32, lim: f32, gain: f32, thr: f32,
) {
    let (d, l, f, g) = (P::new(rgb as *const f32, rs), P::new(lum, ls), P::new(soft, fs), P::new(edge, es));
    let (e0, ek) = (thr * 0.5, 1.0 / (thr * 1.5 + 1e-3 - thr * 0.5).hi(1e-6));
    lines!(w, h, [d: P<f32>, l: P<f32>, f: P<f32>, g: P<f32>, w: usize, amount: f32, lim: f32, gain: f32, e0: f32, ek: f32], |y| {
        for (i, o) in d.row_mut(y, w * 3).chunks_mut(N * 3).enumerate() {
            let (x, n) = (i * N, o.len() / 3);
            let (Some(a), Some(b)) = (part(l, y, x, n), part(f, y, x, n)) else { return };
            let mut c = load(o);
            to_lab(&mut c);
            let mut hp = [0f32; N];
            for i in 0..N {
                let t = exp2((a[i] - b[i]) / lim * 2.885_390_1);          // tanh(x) = (e^2x - 1) / (e^2x + 1)
                hp[i] = lim * (t - 1.0) / (t + 1.0) * gain;
            }
            if let Some(q) = part(g, y, x, n) {
                for i in 0..N {
                    hp[i] *= step(e0, ek, q[i]);
                }
            }
            for i in 0..N {
                c[0][i] = (a[i] + amount * 1.2 * hp[i]).hi(0.0).lo(100.0);
            }
            to_rgb(&mut c);
            save(&c, o);
        }
    });
}

/// Tối / sáng góc, ghi đè lên rgb. xs, ys: phần theo cột / theo dòng của khoảng cách tới tâm, đã lấy mũ `pw`.
/// style: 0 giữ vùng sáng (Highlight Priority), 1 Paint Overlay, 2 Color Priority; amount > 0 = sáng góc.
/// # Safety
/// xs có w số, ys có h số.
#[no_mangle]
pub unsafe extern "C" fn ces_dev_vignette(
    rgb: *mut f32, rs: isize, xs: *const f32, ys: *const f32, w: usize, h: usize, pw: f32, start: f32, end: f32, amount: f32, keep: f32, style: i32,
) {
    let (d, xs, ys) = (P::new(rgb as *const f32, rs), std::slice::from_raw_parts(xs, w), std::slice::from_raw_parts(ys, h));
    let (inv, k) = (1.0 / pw, 1.0 / (end - start).hi(1e-6));
    lines!(w, h, [d: P<f32>, xs: &[f32], ys: &[f32], w: usize, inv: f32, start: f32, k: f32, amount: f32, keep: f32, style: i32], |y| {
        for (i, o) in d.row_mut(y, w * 3).chunks_mut(N * 3).enumerate() {
            let (x, n) = (i * N, o.len() / 3);
            let (mut c, nx) = (load(o), load1(&xs[x..x + n]));
            let mut m = [0f32; N];
            for i in 0..N {
                let r = pow(((nx[i] + ys[y]) * 0.5).hi(1e-20), inv);
                m[i] = step(start, k, r);
            }
            if amount > 0.0 {
                for q in c.iter_mut() {
                    for i in 0..N {
                        q[i] += (1.0 - q[i]) * amount * 0.75 * m[i];
                    }
                }
            } else {
                for i in 0..N {
                    m[i] *= amount * 0.85;
                    if keep > 0.0 {
                        let l = c[0][i] * 0.2126 + c[1][i] * 0.7152 + c[2][i] * 0.0722;
                        m[i] *= 1.0 - keep * step(0.55, 2.5, l);
                    }
                }
                if style == 2 {
                    to_lab(&mut c);
                    for i in 0..N {
                        c[0][i] *= 1.0 + m[i];
                    }
                    to_rgb(&mut c);
                } else {
                    if style == 0 {
                        each(&mut c, |v| to_linear(clip(v)));
                    }
                    for q in c.iter_mut() {
                        for i in 0..N {
                            q[i] *= 1.0 + m[i];
                        }
                    }
                    if style == 0 {
                        each(&mut c, |v| to_srgb(clip(v)));
                    }
                }
            }
            save(&c, o);
        }
    });
}

/// Cỡ của Params: Python so lại trước khi dùng.
#[no_mangle]
pub extern "C" fn ces_params_size() -> usize {
    std::mem::size_of::<Params>()
}
