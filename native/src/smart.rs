//! Smart Denoise, phục hồi nét sau crop, dựng lại vùng cháy sáng. Cùng cách làm với autoedit/engine/smartdn.py, cropai.py, highlight.py và cho cùng
//! kết quả; vì sao làm từng bước thì xem chú thích ở đó.
use crate::{burn::ces_burn, dev::{ces_dev, to_linear}, more::Dial, noise::{ces_nr_colour, ces_nr_light}, photo::{Edit, Tables}, plane::{percentile, Bytes, Plane}, whole};
pub use crate::restore::Net;
use rayon::prelude::*;
use std::sync::atomic::{AtomicBool, AtomicI32, AtomicUsize, Ordering::Relaxed};

const EDGE: usize = 8; // mô hình bỏ bấy nhiêu điểm ảnh vào ở mép ô
const PAD: usize = 20;
const RIM: usize = 2 * (PAD - EDGE); // phần thừa ở mỗi mép kết quả một ô
const CORE: usize = 288 - 2 * PAD;
const TALL: usize = 500;
const CELL: usize = 12; // chiều rộng ô phải chia hết cho số này
/// Nhiễu đo được dưới mức này thì ảnh sạch, để nguyên; từ AI_FROM thì dùng mô hình.
pub const CLEAN: f32 = 10.0;
pub const AI_FROM: f32 = 35.0;

/// Dừng, tạm dừng việc đang chạy: 0 chạy, 1 bỏ, 2 đứng chờ.
pub type Ctl = AtomicI32;

/// Chia ảnh h x w thành các ô chồng lề, rồi chạy mô hình ở từng ô, mỗi luồng một ô. grab(x, y, w, h): lấy một mảnh ảnh vào, ngoài mép thì lặp điểm
/// ở mép. work(kết quả còn thừa RIM điểm mỗi mép, x, y, rộng, cao): x, y là góc phần chính trên ảnh vào. -> false nếu bị dừng.
fn tiles(net: &Net, w: usize, h: usize, ctl: &Ctl, step: &(dyn Fn(f32) + Sync), grab: impl Fn(isize, isize, usize, usize) -> Vec<f32> + Sync, work: impl Fn(Plane, usize, usize, usize, usize) + Sync) -> bool {
    let (ny, nx) = (h.div_ceil(TALL), w.div_ceil(CORE));
    let (ch, cw) = (h.div_ceil(ny).div_ceil(2) * 2, w.div_ceil(nx));
    let (th, tw) = (ch + 2 * PAD, (cw + 2 * PAD).div_ceil(CELL) * CELL);
    let (done, live) = (AtomicUsize::new(0), AtomicBool::new(true));
    (0..ny * nx).into_par_iter().with_max_len(1).for_each(|i| {
        if !live.load(Relaxed) { return }
        let (y, x) = (i / nx * ch, i % nx * cw);
        let img = grab(x as isize - PAD as isize, y as isize - PAD as isize, tw, th);
        match net.run(&img, tw, th, EDGE, ctl) {
            Some(v) => {
                work(Plane::new(2 * (tw - 2 * EDGE), 2 * (th - 2 * EDGE), 3, v), x, y, cw.min(w - x), ch.min(h - y));
                step((done.fetch_add(1, Relaxed) + 1) as f32 / (ny * nx) as f32);
            }
            None => live.store(false, Relaxed),
        }
    });
    live.into_inner()
}

/// Mảnh ảnh số thực, ngoài mép thì lặp điểm ở mép.
fn piece(p: &Plane, x: isize, y: isize, w: usize, h: usize) -> Vec<f32> {
    let mut v = Vec::with_capacity(w * h * p.n);
    for j in 0..h as isize {
        let row = &p.v[(y + j).clamp(0, p.h as isize - 1) as usize * p.w * p.n..][..p.w * p.n];
        for i in 0..w as isize {
            let k = (x + i).clamp(0, p.w as isize - 1) as usize * p.n;
            v.extend_from_slice(&row[k..k + p.n]);
        }
    }
    v
}

fn piece8(p: &Bytes, x: isize, y: isize, w: usize, h: usize) -> Plane {
    let mut v = Vec::with_capacity(w * h * 3);
    for j in 0..h as isize {
        let row = &p.v[(y + j).clamp(0, p.h as isize - 1) as usize * p.w * 3..][..p.w * 3];
        for i in 0..w as isize {
            let k = (x + i).clamp(0, p.w as isize - 1) as usize * 3;
            v.extend([row[k], row[k + 1], row[k + 2]].map(|b| b as f32 / 255.0));
        }
    }
    Plane::new(w, h, 3, v)
}

fn map(a: &Plane, f: impl Fn(f32) -> f32 + Sync) -> Plane {
    Plane::new(a.w, a.h, a.n, a.v.iter().map(|v| f(*v)).collect())
}
fn both(a: &Plane, b: &Plane, f: impl Fn(f32, f32) -> f32) -> Plane {
    Plane::new(a.w, a.h, a.n, a.v.iter().zip(&b.v).map(|(a, b)| f(*a, *b)).collect())
}
fn smooth(x: f32, lo: f32, hi: f32) -> f32 {
    let t = ((x - lo) / (hi - lo)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
/// Làm mờ ảnh nhiều kênh.
fn blur3(p: &Plane, sigma: f64) -> Plane {
    let c: Vec<Plane> = (0..3).into_par_iter().map(|c| Plane::new(p.w, p.h, 1, p.v.iter().skip(c).step_by(3).copied().collect()).blur(sigma)).collect();
    Plane::new(p.w, p.h, 3, (0..p.w * p.h).flat_map(|i| [c[0].v[i], c[1].v[i], c[2].v[i]]).collect())
}

fn energy(y: &Plane) -> Plane {
    map(&both(y, &y.blur(1.2), |a, b| (a - b) * (a - b)).blur(2.5), |v| v.max(0.0).sqrt())
}

/// Mức nhiễu theo độ sáng, bảng 64 mức.
fn noise_curve(img: &Bytes) -> [f32; 64] {
    let n = 256.min(img.h).min(img.w);
    let spots: Vec<(f64, f64)> = (0..5).flat_map(|j| (0..6).map(move |i| (0.02 + 0.96 * i as f64 / 5.0, 0.02 + 0.96 * j as f64 / 4.0))).collect();
    let all: Vec<(f32, f32)> = spots.par_iter().flat_map_iter(|&(gx, gy)| {
        let (x, y) = (((img.w - n) as f64 * gx) as usize, ((img.h - n) as f64 * gy) as usize);
        let a = img.cut(x, y, x + n, y + n).gray();
        let (soft, e) = (a.blur(3.0), energy(&a));
        (0..n).step_by(3).flat_map(|y| (0..n).step_by(3).map(move |x| y * n + x)).map(|i| (soft.v[i], e.v[i])).collect::<Vec<_>>()
    }).collect();
    let (mut at, mut lv) = (vec![], vec![]);
    for b in 0..16 {
        let mut v: Vec<f32> = all.iter().filter(|p| (p.0 * 16.0) as i32 == b).map(|p| p.1).collect();
        if v.len() >= 400 {
            at.push((b as f32 + 0.5) / 16.0);
            lv.push(percentile(&mut v, 30.0));
        }
    }
    if at.is_empty() {
        return [0.01; 64];
    }
    let mut top = 0;
    let key = |i: usize| if at[i] < 0.4 { lv[i] } else { 0.0 };
    for i in 1..at.len() {
        if key(i) > key(top) { top = i }
    }
    for i in top + 1..lv.len() { lv[i] = lv[i].min(lv[i - 1]) }
    for i in 0..top { lv[i] = lv[top] }
    std::array::from_fn(|i| {
        let x = (i as f32 + 0.5) / 64.0;
        let k = at.partition_point(|a| *a <= x);
        let v = if k == 0 { lv[0] } else if k == at.len() { lv[k - 1] } else { lv[k - 1] + (lv[k] - lv[k - 1]) * (x - at[k - 1]) / (at[k] - at[k - 1]) };
        v.max(2e-3)
    })
}

fn level(curve: &[f32; 64], v: f32) -> f32 {
    curve[(v * 64.0).clamp(0.0, 63.0) as usize]
}

/// Trả lại chi tiết có thật: nơi ảnh gốc có vân mịn vượt hẳn mức nhiễu mà bản AI không còn.
fn keep_detail(raw: &Plane, out: &mut Plane, curve: &[f32; 64]) {
    let (r, a) = (raw.gray(), out.gray());
    let ((er, ea), soft) = rayon::join(|| rayon::join(|| energy(&r), || energy(&a)), || r.blur(3.0));
    let w = Plane::new(r.w, r.h, 1, (0..r.v.len()).map(|i| {
        let n = level(curve, soft.v[i]);
        smooth((er.v[i] - ea.v[i].max(1.7 * n)) / (1.2 * n), 0.0, 1.0)
    }).collect()).blur(1.5);
    let d = both(&r, &a, |r, a| r - a);
    let s = d.blur(3.0);
    out.v.chunks_exact_mut(3).enumerate().for_each(|(i, q)| { let k = w.v[i] * (d.v[i] - s.v[i]); q.iter_mut().for_each(|v| *v += k) });
}

/// Xoá các đốm li ti mô hình tự vẽ trên nền yên.
fn drop_specks(raw: &Plane, out: &mut Plane, curve: &[f32; 64]) {
    let r = raw.area(raw.w / 2, raw.h / 2).gray();
    let (g, (a, b)) = rayon::join(|| r.blur(1.5), || rayon::join(|| r.blur(1.0), || r.blur(2.5)));
    let d = both(&a, &b, |a, b| (a - b) * (a - b)).blur(2.0);
    let calm = both(&d, &g, |d, g| {
        let dark = 1.0 - smooth(g, 0.12, 0.3);
        1.0 - smooth(d.max(0.0).sqrt() / level(curve, g), 0.45 + 0.8 * dark, 1.0 + 1.4 * dark)
    }).linear(raw.w, raw.h);
    let a = out.gray();
    let s = a.blur(2.2);
    out.v.chunks_exact_mut(3).enumerate().for_each(|(i, q)| { let k = calm.v[i] * (a.v[i] - s.v[i]); q.iter_mut().for_each(|v| *v -= k) });
}

/// Trả lại chuyển sắc rộng (má hồng, bóng đổ) mà mô hình san phẳng.
fn keep_colour(raw: &Plane, out: &mut Plane) {
    let mut d = both(raw, out, |r, o| r - o).area(raw.w / 4, raw.h / 4);
    d.v.chunks_exact_mut(3).for_each(|q| { let l = 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]; q.iter_mut().for_each(|v| *v -= l) });
    let d = blur3(&d, 1.5).linear(raw.w, raw.h);
    out.v.iter_mut().zip(&d.v).for_each(|(o, d)| *o += d);
}

/// Ảnh thu nhỏ 1/2 cho mô hình, đã bớt hạt loang và vệt màu theo mức nhiễu đo được.
fn prepare(img: &Bytes, noise: f32) -> Plane {
    let (w, h) = (img.w.div_ceil(2), img.h.div_ceil(2));
    let mut p = Plane::new(w, h, 3, vec![0f32; w * h * 3]);
    p.v.par_chunks_exact_mut(w * 3).enumerate().for_each(|(y, row)| {
        let (a, b) = (2 * y * img.w * 3, (2 * y + 1).min(img.h - 1) * img.w * 3);
        for (x, q) in row.chunks_exact_mut(3).enumerate() {
            let (l, r) = (2 * x * 3, (2 * x + 1).min(img.w - 1) * 3);
            for (c, o) in q.iter_mut().enumerate() {
                *o = ((img.v[a + l + c] as u32 + img.v[a + r + c] as u32 + img.v[b + l + c] as u32 + img.v[b + r + c] as u32 + 2) >> 2) as f32 / 255.0;
            }
        }
    });
    let wide = (w * 12) as isize;
    let mut t = Tables::new();
    let plain = Edit::default().params(&mut t);
    let null = std::ptr::null;
    // SAFETY: mọi vùng nhớ đều đủ w x h
    unsafe {
        let at = p.v.as_mut_ptr();
        ces_dev(at, wide, at, wide, null(), 0, null(), 0, w, h, &plain, 4);
        let raw = Plane::new(w, h, 1, p.v.iter().step_by(3).copied().collect());
        let mut lum = raw.v.clone();
        ces_nr_light(lum.as_mut_ptr(), (w * 4) as isize, 1, w, h, (0.2 + 0.3 * (noise - AI_FROM) / (65.0 - AI_FROM)).clamp(0.2, 0.5), 0.5, 0.15);
        ces_nr_colour(p.v.as_mut_ptr(), wide, w, h, 0.6, 0.5, 0.5);
        let soft = raw.blur(2.0);
        p.v.par_chunks_exact_mut(3).enumerate().for_each(|(i, q)| {
            let k = (soft.v[i] * 2.55).clamp(0.0, 255.0).floor() / 2.55;
            let dark = 1.0 - 0.8 * ((k - 22.0) / 28.0).clamp(0.0, 1.0); // vùng sáng ít nhiễu: giữ nguyên nét
            q[0] = raw.v[i] + dark * (lum[i] - raw.v[i]);
        });
        let at = p.v.as_mut_ptr();
        ces_dev(at, wide, at, wide, null(), 0, null(), 0, w, h, &plain, 1);
    }
    p
}

/// Số ngẫu nhiên gần chuẩn theo chỗ đứng, để vùng chuyển mịn không bị vằn.
fn dither(x: usize, y: usize) -> f32 {
    let mut h = (x as u32).wrapping_mul(0x9E37_79B1) ^ (y as u32).wrapping_mul(0x85EB_CA77);
    let mut sum = 0.0;
    for _ in 0..4 {
        h ^= h >> 15;
        h = h.wrapping_mul(0x2C1B_3C6D);
        h ^= h >> 12;
        sum += (h & 0xffff) as f32 / 65535.0 - 0.5;
    }
    sum * 0.866 // độ lệch chuẩn 0,5
}

/// Khử nhiễu một ảnh đủ cỡ. noise: mức nhiễu hạt đo được (measure::noise). -> ảnh cùng cỡ; None nếu bị dừng.
pub fn clean(img: &Bytes, noise: f32, net: &Net, ctl: &Ctl, step: &(dyn Fn(f32) + Sync)) -> Option<Bytes> {
    let ((w, h), half, curve) = ((img.w, img.h), prepare(img, noise), noise_curve(img));
    let mut out = vec![0u8; w * h * 3];
    let to = Shared(out.as_mut_ptr());
    let ok = tiles(net, half.w, half.h, ctl, step, |x, y, w, h| piece(&half, x, y, w, h), |mut r, x, y, cw, ch| {
        let (x, y) = (2 * x, 2 * y);
        let src = piece8(img, x as isize - RIM as isize, y as isize - RIM as isize, r.w, r.h);
        keep_detail(&src, &mut r, &curve);
        drop_specks(&src, &mut r, &curve);
        keep_colour(&src, &mut r);
        for j in 0..(2 * ch).min(h - y) {
            let from = &r.v[((RIM + j) * r.w + RIM) * 3..];
            // SAFETY: mỗi ô ghi một vùng riêng của ảnh ra
            let row = unsafe { std::slice::from_raw_parts_mut(to.at(((y + j) * w + x) * 3), (2 * cw).min(w - x) * 3) };
            for (i, (o, v)) in row.iter_mut().zip(from).enumerate() {
                *o = ((v + dither(x + i / 3, y + j) / 255.0) * 255.0 + 0.5).clamp(0.0, 255.0) as u8;
            }
        }
    });
    ok.then_some(Bytes { w, h, v: out })
}

struct Shared(*mut u8);
// SAFETY: các luồng ghi vào những vùng không chồng nhau
unsafe impl Sync for Shared {}
impl Shared {
    fn at(&self, i: usize) -> *mut u8 {
        unsafe { self.0.add(i) }
    }
}

/// Khử nhiễu thường và làm nét bù, cho ảnh nhiễu nhẹ (smart_params trong denoise.py).
pub fn light_clean(p: Plane, (light, colour): (f32, f32)) -> Plane {
    let lum = (0.75 * light / 5.0).round_ties_even() * 5.0;
    let mut e = Edit::default();
    for (d, v) in [(Dial::NrLight, lum), (Dial::NrLightDetail, if light >= 65.0 { 35.0 } else { 50.0 }), (Dial::NrLightContrast, 15.0), (Dial::NrColour, colour), (Dial::Sharp, (25.0 + lum * 0.3).round_ties_even()), (Dial::SharpMask, 65.0)] {
        e[d] = v;
    }
    whole::build(p, &e, whole::With { scale: 1.0, ..Default::default() })
}

/// Mức nên đặt cho một ảnh từ nhiễu đo được: 0 nếu ảnh sạch.
pub fn advise(noise: f32) -> f32 {
    if noise < CLEAN { 0.0 } else if noise < AI_FROM { 60.0 + 15.0 * (noise - CLEAN) / (AI_FROM - CLEAN) } else { (75.0 + 15.0 * (noise - AI_FROM) / (65.0 - AI_FROM)).min(90.0) }.round()
}

/// Hoà ảnh gốc và bản đã khử. amt, sharp, tex: 0..1. f: cỡ ảnh này so với ảnh gốc.
pub fn mix(raw: &Plane, clean: &Plane, amt: f32, sharp: f32, tex: f32, f: f32) -> Plane {
    let (mut k, s, t) = ((sharp - 0.5) * 2.0, f, 1.5 * f);
    let (crisp, grain) = (k.abs() >= 1e-3 && s >= 0.3, tex > 0.0 && t >= 0.4); // thu nhỏ nhiều thì cạnh vốn đã gọn, hạt mịn đã mất
    k *= if !crisp { 0.0 } else if k > 0.0 { 0.9 } else { 1.0 };
    let soft = crisp.then(|| blur3(clean, s as f64));
    let hair = grain.then(|| {
        let y = clean.gray();
        let d = both(&raw.gray(), &y, |r, y| r.min(1.0) - y);
        let (a, b) = rayon::join(|| d.blur(t as f64), || y.blur(t as f64));
        Plane::new(y.w, y.h, 1, (0..d.v.len()).map(|i| (d.v[i] - a.v[i]) * amt * tex * (0.35 + 0.65 * smooth(b.v[i], 0.06, 0.25))).collect())
    });
    let mut v = vec![0f32; raw.v.len()];
    let row = raw.w * 3;
    v.par_chunks_exact_mut(row).enumerate().for_each(|(y, o)| {
        let at = y * row;
        for i in 0..row {
            // RAW: giữ phần vùng sáng lớn hơn 1
            o[i] = raw.v[at + i] * (1.0 - amt) + clean.v[at + i] * amt * (1.0 + k) + amt * (raw.v[at + i] - 1.0).max(0.0);
        }
        if let Some(s) = &soft { o.iter_mut().zip(&s.v[at..]).for_each(|(o, s)| *o -= amt * k * s) }
        if let Some(h) = &hair { o.chunks_exact_mut(3).zip(&h.v[at / 3..]).for_each(|(q, h)| q.iter_mut().for_each(|v| *v += h)) }
    });
    Plane::new(raw.w, raw.h, 3, v)
}

// ------------------------------------------------------------ phục hồi nét sau crop
const REACH: f32 = 1.6; // thanh kéo hết cỡ = lớp nét mạnh gấp bấy nhiêu
const DARK: f32 = 0.02;
const STOPS: f32 = 2.0; // lớp nét giữ được từ 1/4 tới 4 lần

/// Lớp nét, 128 là giữ nguyên.
pub struct Crisp {
    pub w: usize,
    pub h: usize,
    pub v: Vec<u8>,
}

/// Phần ảnh bị cắt bỏ, %.
pub fn lost(e: &Edit) -> f32 {
    100.0 * (1.0 - e[Dial::CropW] * e[Dial::CropH])
}

/// Có cần lớp nét cho khung crop này không.
pub fn crisps(e: &Edit) -> bool {
    e[Dial::CropAmt] > 0.0 && e.crop().is_some() && lost(e) >= e[Dial::CropFrom] - 1e-3
}

/// Ảnh sau crop được phóng to mấy lần khi xuất đúng cỡ: gấp đôi, nhưng không quá số điểm ảnh của ảnh gốc.
pub fn enlarge(e: &Edit) -> f32 {
    if crisps(e) { (e[Dial::CropW] * e[Dial::CropH]).powf(-0.5).min(2.0) } else { 1.0 }
}

/// Phóng to gấp đôi như INTER_CUBIC của OpenCV. Một kênh.
fn double(p: &Plane) -> Plane {
    // chỗ đứng 1/4 và 3/4 giữa hai điểm, hệ số a = -0,75
    let c = |t: f32| { const A: f32 = -0.75; let u = 1.0 - t; let a = ((A * (t + 1.0) - 5.0 * A) * (t + 1.0) + 8.0 * A) * (t + 1.0) - 4.0 * A; let b = ((A + 2.0) * t - (A + 3.0)) * t * t + 1.0; let d = ((A + 2.0) * u - (A + 3.0)) * u * u + 1.0; [a, b, d, 1.0 - a - b - d] };
    let k = [c(0.75), c(0.25)]; // điểm đích chẵn nằm ở i - 0,25; lẻ ở i + 0,25
    let line = |s: &[f32], o: &mut [f32]| {
        let n = s.len() as isize;
        for (x, o) in o.iter_mut().enumerate() {
            let (i, k) = ((x / 2) as isize - (x % 2 == 0) as isize, &k[x % 2]);
            *o = (0..4).map(|j| s[(i - 1 + j as isize).clamp(0, n - 1) as usize] * k[j]).sum();
        }
    };
    let (w, h) = (p.w * 2, p.h * 2);
    let mut mid = vec![0f32; w * p.h];
    mid.chunks_exact_mut(w).zip(p.v.chunks_exact(p.w)).for_each(|(o, s)| line(s, o));
    let mut v = vec![0f32; w * h];
    for (y, o) in v.chunks_exact_mut(w).enumerate() {
        let (i, k) = ((y / 2) as isize - (y % 2 == 0) as isize, &k[y % 2]);
        for (j, k) in k.iter().enumerate() {
            let s = &mid[(i - 1 + j as isize).clamp(0, p.h as isize - 1) as usize * w..][..w];
            o.iter_mut().zip(s).for_each(|(o, s)| *o += s * k);
        }
    }
    Plane::new(w, h, 1, v)
}

/// img: phần ảnh trong khung crop, đã uốn hình và khử nhiễu, chưa chỉnh màu. -> lớp nét cỡ gấp đôi; None nếu bị dừng.
pub fn detail(img: &Plane, net: &Net, ctl: &Ctl, step: &(dyn Fn(f32) + Sync)) -> Option<Crisp> {
    const M: usize = 8; // phép phóng to thường cần vài điểm ảnh quanh mép
    let (w, h) = (img.w, img.h);
    let mut out = vec![0u8; 4 * w * h];
    let to = Shared(out.as_mut_ptr());
    let ok = tiles(net, w, h, ctl, step, |x, y, w, h| piece(img, x, y, w, h), |r, x, y, cw, ch| {
        let near = Plane::new(cw + 2 * M, ch + 2 * M, 3, piece(img, x as isize - M as isize, y as isize - M as isize, cw + 2 * M, ch + 2 * M));
        let (plain, sharp) = (double(&near.gray()), r.gray());
        for j in 0..2 * ch {
            let (a, b) = (&plain.v[(2 * M + j) * plain.w + 2 * M..], &sharp.v[(RIM + j) * sharp.w + RIM..]);
            // SAFETY: mỗi ô ghi một vùng riêng của ảnh ra
            let row = unsafe { std::slice::from_raw_parts_mut(to.at((2 * y + j) * 2 * w + 2 * x), 2 * cw) };
            for (o, (a, b)) in row.iter_mut().zip(a.iter().zip(b)) {
                let g = ((b.clamp(0.0, 1.0) + DARK) / (a.clamp(0.0, 1.0) + DARK)).log2() / STOPS;
                *o = (g.signum() * g.abs().min(1.0).sqrt() * 127.0 + 128.0).round() as u8;
            }
        }
    });
    ok.then_some(Crisp { w: 2 * w, h: 2 * h, v: out })
}

/// Nhân lớp nét vào ảnh đã crop và chỉnh xong. Ảnh dựng nhỏ thì không thấy được nét ở cỡ gốc nên để nguyên.
pub fn blend(p: &mut Plane, c: &Crisp, amt: f32) {
    if (p.w as f32) < 0.3 * c.w as f32 {
        return;
    }
    let k = amt / 100.0 * REACH * STOPS;
    let table: Vec<f32> = (0..256).map(|i| { let g = (i as f32 - 128.0) / 127.0; (g.signum() * g * g * k).exp2() }).collect();
    let g = Plane::new(c.w, c.h, 1, c.v.par_iter().map(|v| table[*v as usize]).collect());
    let g = if (p.w, p.h) == (c.w, c.h) { g } else if p.w < c.w { g.stretch(p.w, p.h) } else { g.linear(p.w, p.h) };
    p.v.par_chunks_exact_mut(3).zip(&g.v).for_each(|(q, g)| q.iter_mut().for_each(|v| *v *= g));
}

// ------------------------------------------------------------ vùng cháy sáng
const MOST: f32 = 2.5; // sáng nhất: gấp 2^MOST lần trắng của ảnh
const KNEE: f32 = 0.5;
pub const BURN_SIDE: usize = 480;

/// 0..1: kênh này bị cắt tới đâu.
fn cut(x: f32) -> f32 {
    ((x - 0.93) / 0.06).clamp(0.0, 1.0)
}

/// Bản đồ số nấc sáng bị mất của từng kênh, 0..1 nhân MOST. net: ảnh 6 kênh (h, w, 6 lớp nối nhau) -> 3 lớp. Ảnh không cháy: None.
pub fn burnt(rgb: &Plane, net: impl FnOnce(&[f32], usize, usize) -> Option<Vec<f32>>) -> Option<Plane> {
    let f = BURN_SIDE as f64 / rgb.long() as f64;
    let side = |v: usize| ((v as f64 * f / 32.0).round_ties_even() as usize * 32).max(64);
    let (w, h) = (side(rgb.w), side(rgb.h));
    let x = map(&rgb.stretch(w, h), |v| v.clamp(0.0, 1.0));
    let m = map(&x, cut);
    if m.v.iter().all(|v| *v <= 0.0) {
        return None;
    }
    let layers: Vec<f32> = [&x, &m].iter().flat_map(|p| (0..3).flat_map(|c| p.v.iter().skip(c).step_by(3).copied().collect::<Vec<_>>())).collect();
    let got = net(&layers, w, h)?;
    let mut e = Plane::new(w, h, 3, (0..w * h).flat_map(|i| [0, 1, 2].map(|c| got[c * w * h + i].clamp(0.0, MOST))).collect());
    tint(&x, &m, &mut e);
    // chỉ giữ ở chỗ cháy và sát quanh đó
    let wide = |c: usize| Plane::new(w, h, 1, m.v.iter().skip(c).step_by(3).copied().collect()).peak3();
    let near = [wide(0), wide(1), wide(2)];
    e.v.chunks_exact_mut(3).enumerate().for_each(|(i, q)| (0..3).for_each(|c| q[c] = (q[c] / MOST).clamp(0.0, 1.0) * near[c].v[i]));
    Some(e)
}

/// Nội suy từ những điểm có trọng số ra khắp ảnh: thu nhỏ dần rồi lấp ngược lên.
fn spread(v: &Plane, w: &Plane) -> Plane {
    let mut levels = vec![(Plane::new(v.w, v.h, 3, v.v.chunks_exact(3).zip(&w.v).flat_map(|(q, k)| [q[0] * k, q[1] * k, q[2] * k]).collect()), w.clone())];
    while levels.last().is_some_and(|l| l.1.w.min(l.1.h) > 2) {
        let (a, b) = levels.last().unwrap();
        let (nw, nh) = (b.w.div_ceil(2), b.h.div_ceil(2));
        levels.push((a.area(nw, nh), b.area(nw, nh)));
    }
    let (a, b) = levels.last().unwrap();
    let all: f32 = b.v.iter().sum::<f32>() + 1e-6;
    let mean = [0, 1, 2].map(|c| a.v.iter().skip(c).step_by(3).sum::<f32>() / all);
    let mut now = Plane::new(a.w, a.h, 3, (0..a.w * a.h).flat_map(|_| mean).collect());
    for (a, b) in levels.iter().rev() {
        now = now.linear(b.w, b.h);
        for ((q, a), b) in now.v.chunks_exact_mut(3).zip(a.v.chunks_exact(3)).zip(&b.v) {
            let k = (b * 4.0).clamp(0.0, 1.0);
            (0..3).for_each(|c| q[c] = q[c] * (1.0 - k) + a[c] / (b + 1e-6) * k);
        }
    }
    now
}

/// Chỗ cháy cả ba kênh: lấy màu của vùng sáng ít đậm màu quanh đó lan vào.
fn tint(x: &Plane, m: &Plane, e: &mut Plane) {
    let gone: Vec<f32> = m.v.chunks_exact(3).map(|q| q[0].min(q[1]).min(q[2])).collect();
    if gone.iter().all(|v| *v < 0.5) {
        return;
    }
    let l = map(x, |v| (to_linear(v) + 1e-4).log2());
    let mut light = vec![0f32; gone.len()];
    let mut colour = Plane::new(x.w, x.h, 3, vec![0f32; x.v.len()]);
    let mut source = Plane::new(x.w, x.h, 1, vec![0f32; gone.len()]);
    for i in 0..gone.len() {
        let p = [0, 1, 2].map(|c| l.v[i * 3 + c] + m.v[i * 3 + c] * e.v[i * 3 + c]);
        light[i] = (p[0] + p[1] + p[2]) / 3.0;
        (0..3).for_each(|c| colour.v[i * 3 + c] = p[c] - light[i]);
        let (top, far) = (x.v[i * 3..i * 3 + 3].iter().copied().fold(0.0, f32::max), colour.v[i * 3..i * 3 + 3].iter().map(|v| v.abs()).fold(0.0, f32::max));
        source.v[i] = (1.0 - gone[i]) * ((top - 0.8) / 0.12).clamp(0.0, 1.0) * (-(far / 0.4).powi(2)).exp();
    }
    let near = if source.v.iter().sum::<f32>() < 20.0 { None } else { Some(blur3(&spread(&colour, &source), 3.0)) }; // không có chỗ nào để lấy: coi như trắng
    for i in 0..gone.len() {
        for c in 0..3 {
            let k = i * 3 + c;
            let new = (light[i] + 0.8 * near.as_ref().map_or(0.0, |n| n.v[k]) + 0.2 * colour.v[k] - l.v[k]).max(0.0);
            e.v[k] = (e.v[k] + (new - e.v[k]) * gone[i]).clamp(0.0, MOST);
        }
    }
}

/// Dựng lại vùng cháy trên ảnh gốc ở cỡ bất kỳ, tại chỗ. map: bản đồ của burnt. amt: 0..100.
pub fn unburn(p: &mut Plane, burnt: &Plane, amt: f32) {
    if amt <= 0.0 {
        return;
    }
    let (w, h) = (burnt.w, burnt.h);
    let small = p.stretch(w, h);
    let mut low = Vec::with_capacity(w * h * 6);
    for (s, e) in small.v.chunks_exact(3).zip(burnt.v.chunks_exact(3)) {
        let e = [e[0], e[1], e[2]].map(|v| v * amt / 100.0 * MOST);
        low.extend([0, 1, 2].map(|c| { let v = s[c].clamp(0.0, 1.0); (to_linear(v) + 1e-4).log2() + cut(v) * e[c] }));
        low.extend(e);
    }
    let mut tops: Vec<f32> = low.chunks_exact(6).map(|q| q[0].max(q[1]).max(q[2]).exp2()).collect();
    let top = percentile(&mut tops, 99.9).max(1.0);
    let wide = (p.w * 12) as isize;
    // SAFETY: ghi đè lên chính ảnh vào, đủ p.w x p.h điểm; low đủ w x h x 6
    unsafe { ces_burn(p.v.as_ptr(), wide, p.v.as_mut_ptr(), wide, p.w, p.h, low.as_ptr(), w, h, top, KNEE) }
}
