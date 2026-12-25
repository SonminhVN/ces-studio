//! Các bước cuối của Develop, sau khi cắt khung: Sharpening, tối góc (Vignette), hạt phim (Grain). Cùng cách làm với apply_output trong
//! autoedit/engine/develop.py.
use crate::dev::{ces_dev_crisp, ces_dev_lum, ces_dev_vignette, Params};
use crate::more::Dial::*;
use crate::noise::ces_grain;
use crate::photo::Edit;
use crate::plane::{even, percentile, Plane};
use std::ptr::null;

/// scale: cỡ ảnh này so với ảnh xuất; seed: để hạt của mỗi ảnh một khác mà lần nào dựng cũng giống nhau.
pub fn finish(p: &mut Plane, e: &Edit, scale: f32, seed: u32) {
    if e[Sharp] != 0.0 {
        sharpen(p, e, scale);
    }
    if e[Vig] != 0.0 {
        vignette(p, e);
    }
    if e[Grain] != 0.0 {
        grain(p, e, scale, seed);
    }
}

fn sharpen(p: &mut Plane, e: &Edit, scale: f32) {
    let (w, h, wide, one) = (p.w, p.h, (p.w * 12) as isize, (p.w * 4) as isize);
    let mut l = Plane::new(w, h, 1, vec![0f32; w * h]);
    // SAFETY: Params chỉ gồm số và hai con trỏ được phép rỗng; việc 4 không dùng tới nó
    unsafe { ces_dev_lum(p.v.as_ptr(), wide, l.v.as_mut_ptr(), one, null(), 0, w, h, &std::mem::zeroed::<Params>(), 4, 0.0) };
    let soft = l.blur((e[SharpRadius] * scale).max(0.4) as f64);
    let (det, m) = (e[SharpDetail] / 100.0, e[SharpMask] / 100.0);
    let edge = (m > 0.0).then(|| l.slope().blur(1.5));
    let bar = edge.as_ref().map_or(0.0, |g| percentile(&mut g.v.chunks_exact(w).step_by(4).flat_map(|r| r.iter().step_by(4).copied()).collect::<Vec<_>>(), 30.0 + m as f64 * 65.0));
    // SAFETY: mọi mặt phẳng đều w x h
    unsafe { ces_dev_crisp(p.v.as_mut_ptr(), wide, l.v.as_ptr(), one, soft.v.as_ptr(), one, edge.as_ref().map_or(null(), |g| g.v.as_ptr()), one, w, h, e[Sharp] / 100.0, 2.0 + 30.0 * det, 0.6 + 0.8 * det, bar) };
}

fn vignette(p: &mut Plane, e: &Edit) {
    let round = e[VigRound] / 100.0;
    let pw = 2.0 + (-round).max(0.0) * 4.0; // âm: gần hình chữ nhật bo góc
    let (start, soft) = (0.15 + e[VigMid] / 100.0 * 0.6, (e[VigFeather] / 100.0).max(0.05));
    let least = p.w.min(p.h) as f32 / 2.0;
    let axis = |n: usize| -> Vec<f32> {
        let half = n as f32 / 2.0;
        (0..n).map(|i| { let d = (i as f32 - half).abs(); if round <= 0.0 { d / half } else { (1.0 - round) * d / half + round * d / least } }.powf(pw)).collect()
    };
    let (xs, ys) = (axis(p.w), axis(p.h));
    // SAFETY: xs có w số, ys có h số
    unsafe { ces_dev_vignette(p.v.as_mut_ptr(), (p.w * 12) as isize, xs.as_ptr(), ys.as_ptr(), p.w, p.h, pw, start - soft * 0.5, start + soft * 0.6, e[Vig] / 100.0, e[VigKeep] / 100.0, e[VigStyle] as i32) };
}

fn grain(p: &mut Plane, e: &Edit, scale: f32, seed: u32) {
    let bell: Vec<f32> = (0..4096).map(|i| normal((i as f64 + 0.5) / 4096.0) as f32).collect();
    let size = 1.0 + e[GrainSize] as f64 / 100.0 * 3.0 * scale.max(0.3) as f64;
    let [cw, ch] = [p.w, p.h].map(|n| ((n as f64 / size) as usize).max(1));
    let mut r = seed as u64 ^ 0x9e37_79b9_7f4a_7c15;
    let coarse: Vec<f32> = (0..cw * ch).map(|_| {
        r ^= r << 13;
        r ^= r >> 7;
        r ^= r << 17;
        bell[(r >> 52) as usize]
    }).collect();
    // SAFETY: coarse có cw x ch số, bell có 4096 số
    unsafe { ces_grain(p.v.as_mut_ptr(), (p.w * 12) as isize, p.w, p.h, coarse.as_ptr(), cw, ch, bell.as_ptr(), e[Grain] / 100.0 * 0.04, e[GrainRough] / 100.0, seed) };
}

/// Hàm ngược của phân bố chuẩn (Acklam), sai dưới 1e-8.
fn normal(p: f64) -> f64 {
    let poly = |c: &[f64], x: f64| c.iter().fold(0.0, |s, c| s * x + c);
    let tail = |q: f64| poly(&[-7.784894002430293e-3, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783], q) / poly(&[7.784695709041462e-3, 0.3224671290700398, 2.445134137142996, 3.754408661907416, 1.0], q);
    if p < 0.02425 {
        return tail((-2.0 * p.ln()).sqrt());
    }
    if p > 0.97575 {
        return -tail((-2.0 * (1.0 - p).ln()).sqrt());
    }
    let (q, r) = (p - 0.5, (p - 0.5).powi(2));
    q * poly(&[-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.3577518672690, -30.66479806614716, 2.506628277459239], r) / poly(&[-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572, 1.0], r)
}

/// Khung cắt (tỉ lệ) -> (x0, y0, x1, y1) theo điểm ảnh.
pub fn frame([x, y, w, h]: [f32; 4], iw: usize, ih: usize) -> [usize; 4] {
    let at = |v: f32, n: usize| even((v as f64 * n as f64).max(0.0)).min(n);
    let (x0, y0) = (at(x, iw).min(iw - 1), at(y, ih).min(ih - 1));
    [x0, y0, at(x + w, iw).max(x0 + 1), at(y + h, ih).max(y0 + 1)]
}
