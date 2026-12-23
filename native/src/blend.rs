//! Kiểu hoà trộn như Photoshop: màu kết quả B(nền, lớp), không nhân alpha, 0..1. Cùng công thức với blend_fn trong compose.py.

#[inline(always)]
pub fn sep(f: impl Fn(f32, f32) -> f32 + Copy) -> impl Fn([f32; 3], [f32; 3]) -> [f32; 3] + Copy {
    move |b, s| [f(b[0], s[0]), f(b[1], s[1]), f(b[2], s[2])]
}

#[inline(always)]
pub fn lum(c: [f32; 3]) -> f32 {
    c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11
}

#[inline(always)]
pub fn sat(c: [f32; 3]) -> f32 {
    c[0].max(c[1]).max(c[2]) - c[0].min(c[1]).min(c[2])
}

#[inline(always)]
pub fn set_lum(c: [f32; 3], l: f32) -> [f32; 3] {
    let d = l - lum(c);
    let mut c = c.map(|v| v + d);
    let l = lum(c);
    let (n, x) = (c[0].min(c[1]).min(c[2]), c[0].max(c[1]).max(c[2]));
    if n < 0.0 {
        c = c.map(|v| l + (v - l) * l / (l - n).max(1e-6));
    }
    if x > 1.0 {
        c = c.map(|v| l + (v - l) * (1.0 - l) / (x - l).max(1e-6));
    }
    c
}

#[inline(always)]
pub fn set_sat(c: [f32; 3], s: f32) -> [f32; 3] {
    let n = c[0].min(c[1]).min(c[2]);
    let r = c[0].max(c[1]).max(c[2]) - n;
    if r > 1e-6 { c.map(|v| (v - n) * s / r) } else { [0.0; 3] }
}

#[inline(always)]
pub fn dodge(b: f32, s: f32) -> f32 {
    if b <= 0.0 { 0.0 } else if s >= 1.0 { 1.0 } else { (b / (1.0 - s).max(1e-6)).min(1.0) }
}

#[inline(always)]
pub fn burn(b: f32, s: f32) -> f32 {
    if b >= 1.0 { 1.0 } else if s <= 0.0 { 0.0 } else { 1.0 - ((1.0 - b) / s.max(1e-6)).min(1.0) }
}

#[inline(always)]
pub fn vivid(b: f32, s: f32) -> f32 {
    if s <= 0.5 {
        if s <= 0.0 { 0.0 } else { 1.0 - ((1.0 - b) / (2.0 * s).max(1e-6)).min(1.0) }
    } else if s >= 1.0 {
        1.0
    } else {
        (b / (2.0 * (1.0 - s)).max(1e-6)).min(1.0)
    }
}

/// Số thứ tự trùng với BLEND_IDS trong autoedit/engine/native.py. Trả 1 nếu làm được, 0 nếu không biết kiểu này.
macro_rules! dispatch {
    ($mode:expr, $go:ident) => {{
        use crate::blend::*;
        match $mode {
            1 => $go!(sep(|b, s| b * s)),
            2 => $go!(sep(|b, s| b + s - b * s)),
            3 => $go!(sep(|b, s| if b <= 0.5 { 2.0 * b * s } else { 1.0 - 2.0 * (1.0 - b) * (1.0 - s) })),
            4 => $go!(sep(|b: f32, s: f32| b.min(s))),
            5 => $go!(sep(|b: f32, s: f32| b.max(s))),
            6 => $go!(sep(dodge)),
            7 => $go!(sep(burn)),
            8 => $go!(sep(|b, s| if s <= 0.5 { 2.0 * b * s } else { 1.0 - 2.0 * (1.0 - b) * (1.0 - s) })),
            9 => $go!(sep(|b: f32, s: f32| if s <= 0.5 {
                2.0 * b * s + b * b * (1.0 - 2.0 * s)
            } else {
                2.0 * b * (1.0 - s) + b.max(0.0).sqrt() * (2.0 * s - 1.0)
            })),
            10 => $go!(sep(|b: f32, s: f32| (b - s).abs())),
            11 => $go!(sep(|b, s| b + s - 2.0 * b * s)),
            12 => $go!(sep(|b: f32, s: f32| (b + s).min(1.0))),
            13 => $go!(sep(|b: f32, s: f32| (b + s - 1.0).max(0.0))),
            14 => $go!(sep(|b: f32, s: f32| (b - s).max(0.0))),
            15 => $go!(sep(|b: f32, s: f32| if s <= 0.0 { if b > 0.0 { 1.0 } else { 0.0 } } else { (b / s.max(1e-6)).min(1.0) })),
            16 => $go!(sep(vivid)),
            17 => $go!(sep(|b: f32, s: f32| b + 2.0 * s - 1.0)),
            18 => $go!(sep(|b: f32, s: f32| if s <= 0.5 { b.min(2.0 * s) } else { b.max(2.0 * s - 1.0) })),
            19 => $go!(sep(|b, s| if b + s >= 1.0 { 1.0 } else { 0.0 })),
            20 => $go!(|b, s| if lum(s) < lum(b) { s } else { b }),
            21 => $go!(|b, s| if lum(s) > lum(b) { s } else { b }),
            22 => $go!(|b, s| set_lum(set_sat(s, sat(b)), lum(b))),
            23 => $go!(|b, s| set_lum(set_sat(b, sat(s)), lum(b))),
            24 => $go!(|b, s| set_lum(s, lum(b))),
            25 => $go!(|b, s| set_lum(b, lum(s))),
            _ => return 0,
        }
        1
    }};
}
pub(crate) use dispatch;
