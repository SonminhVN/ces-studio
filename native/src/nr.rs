//! Khử nhiễu (autoedit/engine/denoise.py): làm mượt giãn cách bằng nhân B3 và co hệ số nhiễu theo vùng 3x3 quanh điểm.
use crate::dev::lines;
use crate::{spread, P};

/// Chỉ số trong 0..n khi phản chiếu ở mép (cba|abc|cba), như BORDER_REFLECT của OpenCV.
fn mirror(i: isize, n: usize) -> usize {
    let n = n as isize;
    let i = i.rem_euclid(2 * n);
    (if i < n { i } else { 2 * n - 1 - i }) as usize
}

/// dst = src làm mượt bằng [1 4 6 4 1] / 16 giãn cách `step`, cả hai chiều; detail (có thể rỗng) = src - dst.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ h dòng, mỗi dòng w số.
#[no_mangle]
pub unsafe extern "C" fn ces_smooth(
    src: *const f32, ss: isize, dst: *mut f32, ds: isize, detail: *mut f32, es: isize, w: usize, h: usize, step: usize,
) {
    let (s, d, e) = (P::new(src, ss), P::new(dst as *const f32, ds), P::new(detail as *const f32, es));
    lines!(w, h, [s: P<f32>, d: P<f32>, e: P<f32>, w: usize, h: usize, step: usize], |y| {
        let at = |k: isize| unsafe { s.row(mirror(y as isize + k * step as isize, h), w) };
        let (a, b, c, f, g) = (at(-2), at(-1), at(0), at(1), at(2));
        let pad = 2 * step;                                    // chép thêm hai bên để vòng lặp ngang không phải xét mép
        let mut line = vec![0f32; w + 2 * pad];
        for (i, o) in line[pad..pad + w].iter_mut().enumerate() {
            *o = (a[i] + g[i]) * 0.0625 + (b[i] + f[i]) * 0.25 + c[i] * 0.375;
        }
        for i in 0..pad {
            line[i] = line[pad + mirror(i as isize - pad as isize, w)];
            line[pad + w + i] = line[pad + mirror((w + i) as isize, w)];
        }
        let out = d.row_mut(y, w);
        let (a, b, c, f, g) = (&line[..w], &line[step..step + w], &line[pad..pad + w], &line[pad + step..pad + step + w], &line[2 * pad..2 * pad + w]);
        for (i, o) in out.iter_mut().enumerate() {
            *o = (a[i] + g[i]) * 0.0625 + (b[i] + f[i]) * 0.25 + c[i] * 0.375;
        }
        if !e.null() {
            for ((o, &v), &m) in e.row_mut(y, w).iter_mut().zip(s.row(y, w)).zip(out.iter()) {
                *o = v - m;
            }
        }
    });
}

/// out += d · max(0, 1 − t²/E): E = trung bình d² của 3x3 điểm quanh nó, t = lut[q] là ngưỡng theo độ sáng của điểm.
/// keep: phần hệ số bị bỏ được giữ lại (hạt tự nhiên).
/// # Safety
/// Như ces_smooth; lut có 64 số, mọi giá trị trong q nhỏ hơn 64.
#[no_mangle]
pub unsafe extern "C" fn ces_nr_shrink(
    d: *const f32, ds: isize, q: *const u8, qs: isize, lut: *const f32, keep: f32, out: *mut f32, os: isize, w: usize, h: usize,
) {
    let (d, q, o, lut) = (P::new(d, ds), P::new(q, qs), P::new(out as *const f32, os), std::slice::from_raw_parts(lut, 64));
    lines!(w, h, [d: P<f32>, q: P<u8>, o: P<f32>, lut: &[f32], w: usize, h: usize, keep: f32], |y| {
        let up = d.row(if y > 0 { y - 1 } else { 1.min(h - 1) }, w);
        let down = d.row(if y + 1 < h { y + 1 } else { h.saturating_sub(2) }, w);
        let (mid, q, out) = (d.row(y, w), q.row(y, w), o.row_mut(y, w));
        let mut sum = vec![0f32; w + 2];
        for i in 0..w {
            sum[i + 1] = up[i] * up[i] + mid[i] * mid[i] + down[i] * down[i];
        }
        sum[0] = sum[1 + 1.min(w - 1)];
        sum[w + 1] = sum[1 + w.saturating_sub(2)];
        let (a, b, c) = (&sum[..w], &sum[1..w + 1], &sum[2..w + 2]);
        for i in 0..w {
            let t = lut[(q[i] & 63) as usize];
            let e = (a[i] + b[i] + c[i]) * (1.0 / 9.0) + 1e-12;
            let v = mid[i] * (1.0 - t * t / e).max(0.0);
            out[i] += v + keep * (mid[i] - v);
        }
    });
}
