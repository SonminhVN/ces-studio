//! Phần tính nặng của CES Studio: chỉnh màu Develop (dev.rs), Masking (mask.rs), vòng dò Auto Tone (fit.rs), phục hồi vùng cháy (burn.rs), khung hình ra màn hình (show.rs), khử nhiễu (noise.rs, nr.rs), da và viền tím (skin.rs), mô hình AI của Smart Denoise (restore.rs), ghép lớp, tra bảng màu, thu nhỏ, đổi kiểu điểm ảnh; đọc nhanh
//! đầu file ảnh (head.rs).
//! Mọi hàm nhận con trỏ + bước dòng (byte) của mảng numpy, chạy song song nhiều nhân và cho cùng kết quả với bản numpy
//! trong autoedit/design/compose.py (bản đó vẫn dùng khi máy không có thư viện này). Ảnh: RGBA float32 đã nhân alpha.
pub mod alike;
mod area;
mod blend;
mod burn;
pub mod cast;
pub mod cull;
mod dev;
mod finish;
mod fit;
pub mod flicker;
pub mod habit;
pub mod head;
pub mod lens;
pub mod local;
pub mod lut;
mod mask;
pub mod merge;
pub mod measure;
pub mod mixer;
pub mod moment;
pub mod more;
mod net;
mod noise;
pub mod photo;
pub mod plane;
pub mod retouch;
pub mod settle;
pub mod shape;
pub mod teeth;
mod nr;
#[cfg_attr(not(target_arch = "x86_64"), allow(dead_code, unused_variables))] // thân hàm chỉ có cho x86
mod restore;
mod show;
mod skin;
pub mod smart;
pub mod squad;
pub mod sync;
mod tone;
pub mod white;
pub mod whole;

#[cfg(not(target_family = "wasm"))]
use rayon::prelude::*;
#[cfg(not(target_family = "wasm"))]
use std::sync::atomic::AtomicPtr;
use std::sync::atomic::{AtomicUsize, Ordering};

/// Tăng mỗi khi đổi chữ ký hàm: native.py so số này trước khi dùng.
const ABI: i32 = 10;

#[no_mangle]
pub extern "C" fn ces_abi() -> i32 {
    ABI
}

/// Nhóm luồng của tiến trình này. Tiến trình con tách bằng fork (Linux) không mang theo luồng của cha: dùng lại nhóm
/// của cha thì đứng mãi, nên mỗi tiến trình lập nhóm riêng.
#[cfg(not(target_family = "wasm"))]
fn pool() -> &'static rayon::ThreadPool {
    static NOW: AtomicPtr<(u32, rayon::ThreadPool)> = AtomicPtr::new(std::ptr::null_mut());
    let me = std::process::id();
    let p = unsafe { NOW.load(Ordering::Acquire).as_ref() };
    if let Some((pid, pool)) = p {
        if *pid == me {
            return pool;
        }
    }
    let new = Box::leak(Box::new((me, rayon::ThreadPoolBuilder::new().build().expect("nhóm luồng"))));
    NOW.store(new, Ordering::Release);
    &new.1
}

/// Trình duyệt: một luồng, không có tiến trình.
#[cfg(target_family = "wasm")]
struct Here;
#[cfg(target_family = "wasm")]
impl Here {
    fn install<R>(&self, f: impl FnOnce() -> R) -> R {
        f()
    }
    fn current_num_threads(&self) -> usize {
        1
    }
}
#[cfg(target_family = "wasm")]
fn pool() -> &'static Here {
    &Here
}

#[derive(Clone, Copy)]
struct P<T>(*mut T, isize);
unsafe impl<T> Send for P<T> {}
unsafe impl<T> Sync for P<T> {}

impl<T> P<T> {
    fn new(p: *const T, stride: isize) -> Self {
        P(p as *mut T, stride)
    }
    fn null(self) -> bool {
        self.0.is_null()
    }
    #[inline(always)]
    unsafe fn row<'a>(self, y: usize, n: usize) -> &'a [T] {
        std::slice::from_raw_parts((self.0 as *const u8).offset(self.1 * y as isize) as *const T, n)
    }
    #[inline(always)]
    unsafe fn row_mut<'a>(self, y: usize, n: usize) -> &'a mut [T] {
        std::slice::from_raw_parts_mut((self.0 as *mut u8).offset(self.1 * y as isize) as *mut T, n)
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn with_avx2<F: Fn(usize)>(f: &F, y0: usize, y1: usize) {
    for y in y0..y1 {
        f(y)
    }
}

/// Chạy f cho từng dòng, chia nhiều nhân khi vùng đủ lớn; dùng AVX2 nếu CPU có.
#[inline(always)]
fn rows<F: Fn(usize) + Sync>(w: usize, h: usize, f: F) {
    #[cfg(target_arch = "x86_64")]
    let avx2 = is_x86_feature_detected!("avx2");
    let part = |y0: usize, y1: usize| {
        #[cfg(target_arch = "x86_64")]
        if avx2 {
            return unsafe { with_avx2(&f, y0, y1) };
        }
        for y in y0..y1 {
            f(y)
        }
    };
    spread(w, h, part);
}

/// f(số thứ tự, dòng) cho từng dòng `w` số của out, chia nhiều nhân. work: số việc của một dòng, để biết có đáng chia không.
pub(crate) fn each_row(out: &mut [f32], w: usize, work: usize, f: impl Fn(usize, &mut [f32]) + Sync) {
    let p = P::new(out.as_ptr(), (w * 4) as isize);
    // SAFETY: mỗi dòng chỉ được giao cho một luồng, và nằm trong out
    rows(work, out.len() / w.max(1), |y| f(y, unsafe { p.row_mut(y, w) }));
}

/// Số nhân được dùng (0 = tất cả): tiến trình xuất ảnh chạy song song nhau nên mỗi tiến trình chỉ lấy một phần.
static USE: AtomicUsize = AtomicUsize::new(0);

#[no_mangle]
pub extern "C" fn ces_threads(n: usize) {
    USE.store(n, Ordering::Relaxed);
}

/// Số nhân được dùng lúc này.
fn cores() -> usize {
    let (most, all) = (USE.load(Ordering::Relaxed), pool().current_num_threads());
    if most == 0 { all } else { most.min(all) }
}

/// Chia h dòng cho các nhân khi vùng đủ lớn: part(dòng đầu, dòng cuối).
#[cfg_attr(target_arch = "wasm32", allow(unused_variables))]
fn spread<F: Fn(usize, usize) + Sync>(w: usize, h: usize, part: F) {
    #[cfg(target_family = "wasm")]
    return part(0, h);
    #[cfg(not(target_family = "wasm"))]
    spread_out(w, h, part)
}

#[cfg(not(target_family = "wasm"))]
fn spread_out<F: Fn(usize, usize) + Sync>(w: usize, h: usize, part: F) {
    let most = USE.load(Ordering::Relaxed);
    if w * h < 20_000 || most == 1 {
        return part(0, h);
    }
    let pool = pool();
    let all = pool.current_num_threads();
    let n = if most == 0 || most >= all { (h / (all * 3)).max(1).max(4000 / w.max(1)) } else { h.div_ceil(most) };
    pool.install(|| (0..h.div_ceil(n)).into_par_iter().for_each(|i| part(i * n, ((i + 1) * n).min(h))));
}

/// Hoà src lên dst tại chỗ (cùng cỡ w x h). mode: số thứ tự kiểu hoà trộn (blend.rs), mask có thể rỗng, k = độ đậm.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ h dòng, mỗi dòng w điểm RGBA (mask: w số).
#[no_mangle]
pub unsafe extern "C" fn ces_over(
    dst: *mut f32, ds: isize, src: *const f32, ss: isize, mask: *const f32, ms: isize, w: usize, h: usize, k: f32, mode: i32,
) -> i32 {
    let (d, s, m) = (P::new(dst, ds), P::new(src, ss), P::new(mask, ms));
    if mode == 0 {
        rows(w, h, |y| {
            let (d, s) = unsafe { (d.row_mut(y, w * 4), s.row(y, w * 4)) };
            let d = d.chunks_exact_mut(4).zip(s.chunks_exact(4));
            if m.null() {
                for (d, s) in d {
                    let q = 1.0 - s[3] * k;
                    for c in 0..4 {
                        d[c] = s[c] * k + d[c] * q;
                    }
                }
            } else {
                for ((d, s), &m) in d.zip(unsafe { m.row(y, w) }) {
                    let k = m * k;
                    let q = 1.0 - s[3] * k;
                    for c in 0..4 {
                        d[c] = s[c] * k + d[c] * q;
                    }
                }
            }
        });
        return 1;
    }
    macro_rules! go {
        ($f:expr) => {{
            let f = $f;
            rows(w, h, |y| {
                let (d, s) = unsafe { (d.row_mut(y, w * 4), s.row(y, w * 4)) };
                let mr = if m.null() { &[][..] } else { unsafe { m.row(y, w) } };
                for (x, (d, s)) in d.chunks_exact_mut(4).zip(s.chunks_exact(4)).enumerate() {
                    let k = if mr.is_empty() { k } else { mr[x] * k };
                    let s = [s[0] * k, s[1] * k, s[2] * k, s[3] * k];
                    let (sa, da) = (s[3], d[3]);
                    let un = |c: &[f32], a: f32| if a > 1e-6 { [c[0] / a, c[1] / a, c[2] / a] } else { [0.0; 3] };
                    let b: [f32; 3] = f(un(d, da), un(&s, sa));
                    for c in 0..3 {
                        d[c] = s[c] * (1.0 - da) + d[c] * (1.0 - sa) + sa * da * b[c].clamp(0.0, 1.0);
                    }
                    d[3] = sa + da - sa * da;
                }
            });
        }};
    }
    blend::dispatch!(mode, go)
}

/// Lớp chỉnh màu dạng bảng tra (3 bảng 65536 số cho R, G, B) lên ảnh đã nhân alpha, tại chỗ.
/// # Safety
/// Như ces_over; mỗi bảng phải có 65536 số.
#[no_mangle]
pub unsafe extern "C" fn ces_adjust_lut(
    dst: *mut f32, ds: isize, mask: *const f32, ms: isize, w: usize, h: usize, k: f32, r: *const f32, g: *const f32, b: *const f32,
) {
    let (d, m) = (P::new(dst, ds), P::new(mask, ms));
    let t = [r, g, b].map(|p| std::slice::from_raw_parts(p, 65536));
    rows(w, h, |y| {
        let d = unsafe { d.row_mut(y, w * 4) };
        let mr = if m.null() { &[][..] } else { unsafe { m.row(y, w) } };
        for (x, d) in d.chunks_exact_mut(4).enumerate() {
            let k = if mr.is_empty() { k } else { mr[x] * k };
            let a = d[3];
            if k <= 0.0 || a <= 1e-6 {
                continue;
            }
            for c in 0..3 {
                let v = d[c] / a;
                let o = t[c][(v * 65535.0 + 0.5).clamp(0.0, 65535.0) as u16 as usize].clamp(0.0, 1.0);
                d[c] = if k >= 0.9999 { o * a } else { d[c] + (o - v) * k * a };
            }
        }
    });
}

/// Ảnh float đã nhân alpha -> RGBA 8 bit (vẫn nhân alpha) cho Qt vẽ.
/// # Safety
/// Như ces_over.
#[no_mangle]
pub unsafe extern "C" fn ces_to_u8(src: *const f32, ss: isize, dst: *mut u8, ds: isize, w: usize, h: usize) {
    let (s, d) = (P::new(src, ss), P::new(dst, ds));
    rows(w, h, |y| {
        let (s, d) = unsafe { (s.row(y, w * 4), d.row_mut(y, w * 4)) };
        for (d, s) in d.iter_mut().zip(s) {
            *d = unsafe { (s * 255.0 + 0.5).clamp(0.0, 255.0).to_int_unchecked::<i32>() } as u8;
        }
    });
}

/// RGBA 8 bit thường -> float đã nhân alpha.
/// # Safety
/// Như ces_over.
#[no_mangle]
pub unsafe extern "C" fn ces_premul(src: *const u8, ss: isize, dst: *mut f32, ds: isize, w: usize, h: usize) {
    let (s, d) = (P::new(src, ss), P::new(dst, ds));
    rows(w, h, |y| {
        let (s, d) = unsafe { (s.row(y, w * 4), d.row_mut(y, w * 4)) };
        for (d, s) in d.chunks_exact_mut(4).zip(s.chunks_exact(4)) {
            let a = s[3] as f32 / 255.0;
            for c in 0..3 {
                d[c] = s[c] as f32 / 255.0 * a;
            }
            d[3] = a;
        }
    });
}

/// Nhân alpha và thu nhỏ n lần (trung bình ô n x n) trong một lượt: RGBA 8 bit (w x h) -> float ceil(w/n) x ceil(h/n).
/// Phần ô thò ra ngoài ảnh tính là trong suốt.
/// # Safety
/// Như ces_over; dst phải đủ ceil(h/n) dòng.
#[no_mangle]
pub unsafe extern "C" fn ces_shrink(src: *const u8, ss: isize, w: usize, h: usize, n: usize, dst: *mut f32, ds: isize) {
    let (s, d) = (P::new(src, ss), P::new(dst, ds));
    let (nw, nh) = (w.div_ceil(n), h.div_ceil(n));
    let ka = 1.0 / (255.0 * (n * n) as f32);
    let kc = ka / 255.0;
    rows(w * n, nh, |y| {
        let d = unsafe { d.row_mut(y, nw * 4) };
        let mut acc = vec![0u32; nw * 4];
        for yy in y * n..((y + 1) * n).min(h) {
            let s = unsafe { s.row(yy, w * 4) };
            for (t, block) in acc.chunks_exact_mut(4).zip(s.chunks(n * 4)) {
                let mut q = [0u32; 4];
                for p in block.chunks_exact(4) {
                    let a = p[3] as u32;
                    q[0] += p[0] as u32 * a;
                    q[1] += p[1] as u32 * a;
                    q[2] += p[2] as u32 * a;
                    q[3] += a;
                }
                for c in 0..4 {
                    t[c] += q[c];
                }
            }
        }
        for (d, t) in d.chunks_exact_mut(4).zip(acc.chunks_exact(4)) {
            for c in 0..3 {
                d[c] = t[c] as f32 * kc;
            }
            d[3] = t[3] as f32 * ka;
        }
    });
}

/// Nét cọ thường / tẩy: buf = orig phủ màu `rgb` theo độ phủ acc * op. kind: 0 tô, 1 tô giữ alpha, 2 tẩy, 3 tẩy về màu nền.
/// # Safety
/// orig, buf: RGBA 8 bit không nhân alpha; acc: float, cùng cỡ w x h.
#[no_mangle]
pub unsafe extern "C" fn ces_brush(
    orig: *const u8, os: isize, buf: *mut u8, bs: isize, acc: *const f32, asd: isize, w: usize, h: usize, r: f32, g: f32, b: f32, op: f32,
    kind: i32,
) {
    let (o, d, a) = (P::new(orig, os), P::new(buf, bs), P::new(acc, asd));
    let col = [r, g, b];
    let q = |v: f32| (v * 255.0 + 0.5).clamp(0.0, 255.0) as u8;
    rows(w, h, |y| {
        let (o, d, a) = unsafe { (o.row(y, w * 4), d.row_mut(y, w * 4), a.row(y, w)) };
        for ((d, o), &a) in d.chunks_exact_mut(4).zip(o.chunks_exact(4)).zip(a) {
            let a = a * op;
            if a <= 0.0 {
                d.copy_from_slice(o);
                continue;
            }
            let c = [o[0] as f32 / 255.0, o[1] as f32 / 255.0, o[2] as f32 / 255.0];
            let oa = o[3] as f32 / 255.0;
            match kind {
                0 => {
                    let na = oa + a - oa * a;
                    for i in 0..3 {
                        d[i] = if na > 1e-5 { q((c[i] * oa * (1.0 - a) + col[i] * a) / na) } else { 0 };
                    }
                    d[3] = q(na);
                }
                2 => {
                    d[..3].copy_from_slice(&o[..3]);
                    d[3] = q(oa * (1.0 - a));
                }
                _ => {
                    for i in 0..3 {
                        d[i] = q(c[i] + (col[i] - c[i]) * a);
                    }
                    d[3] = o[3];
                }
            }
        }
    });
}
