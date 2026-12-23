//! Masking của Develop: hình dạng (dải, vòng tròn), chọn theo dải sáng / dải màu, cộng trừ các thành phần, trộn phần đã chỉnh vào
//! ảnh, lớp phủ đỏ. Công thức giống bản numpy trong autoedit/engine/masking.py.
use crate::dev::{clip, each, lines, lin_to_lab, load, load1, pick, step, to_linear, N, V};
use crate::{spread, P};

/// Tính một thành phần rồi gộp vào mask `m` đang có.
/// kind: 0 dải (x0, y0, dx, dy, 1/dài²); 1 vòng tròn (cx, cy, cos, sin, 1/rx, 1/ry, mép trong, 1/độ mềm);
/// 2 dải sáng (mức thấp, mức cao, độ mềm); 3 dải màu (a, b, mép trong, 1/độ mềm); 4 bản đồ có sẵn ở `from` (một kênh).
/// join: 0 thay, 1 cộng (lấy lớn hơn), 2 trừ, 3 giao. invert: đảo thành phần trước khi gộp. from: ảnh RGB (kind 2, 3).
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ h dòng; q có 8 số.
#[no_mangle]
pub unsafe extern "C" fn ces_mask(m: *mut f32, ms: isize, from: *const f32, fs: isize, w: usize, h: usize, kind: i32, q: *const f32, join: i32, invert: i32) {
    let (m, f, q) = (P::new(m as *const f32, ms), P::new(from, fs), &*(q as *const [f32; 8]));
    lines!(w, h, [m: P<f32>, f: P<f32>, q: &[f32; 8], w: usize, kind: i32, join: i32, invert: i32], |y| {
        for (i, o) in m.row_mut(y, w).chunks_mut(N).enumerate() {
            let (x0, n) = (i * N, o.len());
            let mut v: V = [0.0; N];
            match kind {
                0 => {
                    let b = (y as f32 - q[1]) * q[3];
                    for i in 0..N {
                        v[i] = 1.0 - step(0.0, 1.0, (((x0 + i) as f32 - q[0]) * q[2] + b) * q[4]);
                    }
                }
                1 => {
                    let b = y as f32 - q[1];
                    for i in 0..N {
                        let a = (x0 + i) as f32 - q[0];
                        let (r, s) = ((a * q[2] + b * q[3]) * q[4], (b * q[2] - a * q[3]) * q[5]);
                        v[i] = 1.0 - step(q[6], q[7], (r * r + s * s).sqrt());
                    }
                }
                2 | 3 => {
                    let mut c = load(&f.row(y, w * 3)[x0 * 3..(x0 + n) * 3]);
                    if kind == 2 {
                        for i in 0..N {
                            let l = c[0][i] * 0.2126 + c[1][i] * 0.7152 + c[2][i] * 0.0722;
                            v[i] = step(q[0] - q[2], 1.0 / q[2], l) * (1.0 - step(q[1], 1.0 / q[2], l));
                        }
                    } else {
                        each(&mut c, |v| to_linear(clip(v)));
                        lin_to_lab(&mut c);
                        for i in 0..N {
                            let (a, b) = (c[1][i] - q[0], c[2][i] - q[1]);
                            v[i] = 1.0 - step(q[2], q[3], (a * a + b * b).sqrt());
                        }
                    }
                }
                _ => v = load1(&f.row(y, w)[x0..x0 + n]),
            }
            if invert != 0 {
                for v in v.iter_mut() {
                    *v = 1.0 - *v;
                }
            }
            if join != 0 {
                let old = load1(o);
                for i in 0..N {
                    v[i] = match join {
                        1 => pick(old[i] > v[i], old[i], v[i]),
                        2 => old[i] * (1.0 - v[i]),
                        _ => old[i] * v[i],
                    };
                }
            }
            for v in v.iter_mut() {
                *v = clip(*v);
            }
            o.copy_from_slice(&v[..n]);
        }
    });
}

/// dst += (adj - dst) * mask, chặn trong 0..1. Ba ảnh cùng cỡ, dst và adj ba kênh.
/// # Safety
/// Như ces_mask.
#[no_mangle]
pub unsafe extern "C" fn ces_mask_mix(dst: *mut f32, ds: isize, adj: *const f32, adj_s: isize, mask: *const f32, ms: isize, w: usize, h: usize) {
    let (d, a, m) = (P::new(dst as *const f32, ds), P::new(adj, adj_s), P::new(mask, ms));
    lines!(w, h, [d: P<f32>, a: P<f32>, m: P<f32>, w: usize], |y| {
        let line = d.row_mut(y, w * 3).chunks_exact_mut(3).zip(a.row(y, w * 3).chunks_exact(3)).zip(m.row(y, w));
        for ((d, a), &m) in line {
            for c in 0..3 {
                d[c] = clip(d[c] + (a[c] - d[c]) * m);
            }
        }
    });
}

/// Lớp phủ một màu, độ đậm theo mask: ra điểm ảnh ARGB đã nhân alpha. colour: 0xRRGGBB, alpha 0..255.
/// # Safety
/// Như ces_mask.
#[no_mangle]
pub unsafe extern "C" fn ces_tint(mask: *const f32, ms: isize, dst: *mut u32, ds: isize, w: usize, h: usize, colour: u32, alpha: f32) {
    let (m, d) = (P::new(mask, ms), P::new(dst as *const u32, ds));
    let rgb = [(colour >> 16 & 255) as f32, (colour >> 8 & 255) as f32, (colour & 255) as f32];
    lines!(w, h, [m: P<f32>, d: P<u32>, w: usize, rgb: [f32; 3], alpha: f32], |y| {
        for (&m, o) in m.row(y, w).iter().zip(d.row_mut(y, w)) {
            let a = clip(m) * alpha;
            let part = |v: f32| -> u32 { (v * a * (1.0 / 255.0) + 0.5).to_int_unchecked::<i32>() as u32 };
            *o = (a.to_int_unchecked::<i32>() as u32) << 24 | part(rgb[0]).min(a as u32) << 16 | part(rgb[1]).min(a as u32) << 8 | part(rgb[2]).min(a as u32);
        }
    });
}
