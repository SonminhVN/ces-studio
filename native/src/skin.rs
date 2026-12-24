//! Hai việc chỉ đụng tới một phần màu của ảnh: Auto trắng da (_blend, alike trong autoedit/engine/skintone.py) và khử viền tím / xanh
//! (defringe trong autoedit/engine/devlocal.py). Bản numpy ở hai file đó.
use crate::dev::{bell, clip, exp2, log2, lines, step};
use crate::{spread, P};

const N: usize = 16;

/// rgb (0..1) được chỉnh tại chỗ theo mask (vùng da) và maps (lw x lh x 8 số: Y, Cb, Cr trung bình; phần thực, phần ảo của phép xoay +
/// co giãn; dịch Cb, Cr; số mũ sáng). at: [kx, x0, ky, y0], điểm x của ảnh nằm ở kx * x + x0 trên maps.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên; at có 4 số.
#[no_mangle]
pub unsafe extern "C" fn ces_skin(
    rgb: *mut f32, rs: isize, mask: *const f32, ms: isize, w: usize, h: usize, maps: *const f32, lw: usize, lh: usize, at: *const f64, amount: f32,
    even: f32,
) {
    let (d, m) = (P::new(rgb, rs), P::new(mask, ms));
    let (maps, at) = (std::slice::from_raw_parts(maps, lw * lh * 8), std::slice::from_raw_parts(at, 4));
    lines!(w, h, [d: P<f32>, m: P<f32>, maps: &[f32], at: &[f64], w: usize, lw: usize, lh: usize, amount: f32, even: f32], |y| {
        let m = m.row(y, w);
        let Some(first) = m.iter().position(|&v| v > 1e-4) else { return };
        let last = w - m.iter().rev().position(|&v| v > 1e-4).unwrap_or(0);
        let fy = (at[2] * y as f64 + at[3]).clamp(0.0, (lh - 1) as f64);
        let (a, t) = (fy as usize, (fy - fy.floor()) as f32);
        let (p, q) = (&maps[a * lw * 8..(a + 1) * lw * 8], &maps[(a + 1).min(lh - 1) * lw * 8..][..lw * 8]);
        let low: Vec<f32> = p.iter().zip(q).map(|(p, q)| p + (q - p) * t).collect();
        let row = d.row_mut(y, w * 3);
        let mut x = first;
        while x < last {
            let n = N.min(last - x);
            if m[x..x + n].iter().all(|&v| v <= 1e-4) {
                x += n;
                continue;
            }
            let (mut c, mut g, mut k) = ([[0f32; N]; 3], [[0f32; N]; 8], [0f32; N]);
            for i in 0..n {
                let fx = (at[0] * (x + i) as f64 + at[1]).clamp(0.0, (lw - 1) as f64);
                let (a, t) = (fx as usize, (fx - fx.floor()) as f32);
                let (p, q) = (&low[a * 8..a * 8 + 8], &low[(a + 1).min(lw - 1) * 8..][..8]);
                for j in 0..8 {
                    g[j][i] = p[j] + (q[j] - p[j]) * t;
                }
                for j in 0..3 {
                    c[j][i] = row[(x + i) * 3 + j];
                }
                k[i] = m[x + i];
            }
            for i in 0..N {
                let (r, v, b) = (clip(c[0][i]), clip(c[1][i]), clip(c[2][i]));
                let (my, mb, mr, kr, ki, db, dr, pw) = (g[0][i], g[1][i], g[2][i], g[3][i], g[4][i], g[5][i], g[6][i], g[7][i]);
                let y0 = 0.2126 * r + 0.7152 * v + 0.0722 * b;
                let (cb, cr) = ((b - y0) * (1.0 / 1.8556), (r - y0) * (1.0 / 1.5748));
                // giống màu da quanh đó tới đâu (alike)
                let (cc, mm) = ((cb * cb + cr * cr).sqrt(), (mb * mb + mr * mr).sqrt() + 1e-4);
                let cos = (cb * mb + cr * mr) / (cc * mm + 1e-5);
                let (dark, strong) = (y0 / (my + 1e-3), cc / mm.max(0.06) * (my / (y0 + 0.05)).max(0.6).min(1.3));
                let near = step(0.70, 1.0 / 0.23, cos);
                let grey = (1.0 - step(0.022, 1.0 / 0.036, cc)) * step(0.55, 1.0 / 0.30, dark); // tối mà xám là mực xăm, không phải da
                let tight = near.max(grey) * (1.0 - step(1.75, 1.0 / 0.75, strong)) * step(0.28, 1.0 / 0.22, dark);
                // chỗ AI chắc là da mà ngả vàng hơn (chân dưới đèn sân): xét rộng tay hơn
                let loose = step(0.47, 1.0 / 0.23, cos).max(grey) * (1.0 - step(2.6, 1.0, strong)) * step(0.15, 1.0 / 0.17, dark);
                let yellow = step(0.04, 1.0 / 0.16, (mb * cr - mr * cb) / (cc * mm + 1e-5)) * step(0.5, 2.5, k[i]);
                let ink = (1.0 - step(0.65, 1.0 / 0.30, cc / (y0 + 0.05) * (my + 0.05) / mm)) * (1.0 - step(0.55, 1.0 / 0.30, dark));
                let a = (tight + (loose.max(tight) - tight) * yellow) * (1.0 - ink) * k[i] * amount * (1.0 - step(0.80, 1.0 / 0.17, y0)); // da cháy sáng: chừa ra
                let (mut b2, mut r2) = (kr * cb - ki * cr + db, kr * cr + ki * cb + dr);
                b2 += even * (kr * mb - ki * mr + db - b2);
                r2 += even * (kr * mr + ki * mb + dr - r2);
                let y2 = exp2(pw * log2(y0.max(1e-4).min(1.0)));
                let fade = 1.0 - step(0.90, 10.0, y2);                    // sát trắng: để đốm bóng trên da vẫn trắng
                let (b2, r2) = (cb + (b2 - cb) * fade, cr + (r2 - cr) * fade);
                let (nr, nb) = (y2 + 1.5748 * r2, y2 + 1.8556 * b2);
                let nv = (y2 - 0.2126 * nr - 0.0722 * nb) * (1.0 / 0.7152);
                c[0][i] = clip(r + (nr - r) * a);
                c[1][i] = clip(v + (nv - v) * a);
                c[2][i] = clip(b + (nb - b) * a);
            }
            for i in 0..n {
                for j in 0..3 {
                    row[(x + i) * 3 + j] = c[j][i];
                }
            }
            x += n;
        }
    });
}

/// Khử viền tím, xanh lá ở cạnh tương phản mạnh, tại chỗ. purple, green: 0..1; k: cạnh vùng quanh cạnh tương phản (số lẻ, điểm ảnh).
/// # Safety
/// rgb trỏ tới h dòng, mỗi dòng w x 3 số.
#[no_mangle]
pub unsafe extern "C" fn ces_fringe(rgb: *mut f32, rs: isize, w: usize, h: usize, purple: f32, green: f32, k: usize) {
    let d = P::new(rgb, rs);
    let (top, wide) = (vec![0f32; w * h], vec![0f32; w * h]);              // kênh sáng nhất, rồi độ gắt của cạnh gần đó (nới theo chiều ngang)
    let (t, e, half) = (P::new(top.as_ptr(), (w * 4) as isize), P::new(wide.as_ptr(), (w * 4) as isize), k / 2);
    lines!(w, h, [d: P<f32>, t: P<f32>, w: usize], |y| {
        for (o, q) in t.row_mut(y, w).iter_mut().zip(d.row_mut(y, w * 3).chunks_exact_mut(3)) {
            for v in q.iter_mut() {
                *v = clip(*v);
            }
            *o = q[0].max(q[1]).max(q[2]);
        }
    });
    lines!(w, h, [t: P<f32>, e: P<f32>, w: usize, h: usize, half: usize], |y| {
        let u = t.row(if y > 0 { y - 1 } else { 1.min(h - 1) }, w);
        let n = t.row(if y + 1 < h { y + 1 } else { h.saturating_sub(2) }, w);
        let m = t.row(y, w);
        let mut g = vec![0f32; w];
        let slope = |a: usize, i: usize, b: usize| {
            let gx = (u[b] - u[a]) + 2.0 * (m[b] - m[a]) + (n[b] - n[a]);
            let gy = (n[a] - u[a]) + 2.0 * (n[i] - u[i]) + (n[b] - u[b]);
            (gx * gx + gy * gy).sqrt()
        };
        for i in 1..w.max(1) - 1 {
            g[i] = slope(i - 1, i, i + 1);
        }
        g[0] = slope(1.min(w - 1), 0, 1.min(w - 1));
        g[w - 1] = slope(w.saturating_sub(2), w - 1, w.saturating_sub(2));
        widen(&g, e.row_mut(y, w), half);
    });
    drop(top);
    spread(w, h, |y0, y1| {
        let mut most = vec![0f32; w];
        for y in y0..y1 {
            most.fill(0.0);
            for j in y.saturating_sub(half)..(y + half + 1).min(h) {
                for (o, &v) in most.iter_mut().zip(e.row(j, w)) {
                    *o = if v > *o { v } else { *o };
                }
            }
            for (q, &g) in d.row_mut(y, w * 3).chunks_exact_mut(3).zip(&most) {
                if g <= 0.08 {
                    continue;
                }
                let (r, v, b) = (q[0], q[1], q[2]);
                let (hi, lo) = (r.max(v).max(b), r.min(v).min(b));
                let span = hi - lo;
                let sat = span / (hi + f32::EPSILON);
                if sat <= 0.15 {
                    continue;
                }
                let turn = 60.0 / (span + f32::EPSILON);
                let mut hue = if hi == r { (v - b) * turn } else if hi == v { 120.0 + (b - r) * turn } else { 240.0 + (r - v) * turn };
                if hue < 0.0 {
                    hue += 360.0;
                }
                let mut a = purple * bell(hue, 290.0, 35.0);
                a = a.max(green * bell(hue, 110.0, 30.0));
                a = 1.0 - clip(a * step(0.08, 1.0 / 0.22, g) * step(0.15, 1.0 / 0.30, sat));
                for v in q {
                    *v = hi - (hi - *v) * a;                               // giữ góc màu và độ sáng, chỉ bớt đậm
                }
            }
        }
    });
}

/// out[i] = số lớn nhất của g trong khoảng i - half ..= i + half.
#[inline(always)]
fn widen(g: &[f32], out: &mut [f32], half: usize) {
    let w = g.len();
    let mut deque: std::collections::VecDeque<usize> = Default::default();
    for j in 0..w + half {
        if j < w {
            while deque.back().is_some_and(|&b| g[b] <= g[j]) {
                deque.pop_back();
            }
            deque.push_back(j);
        }
        if j >= half {
            let i = j - half;
            while deque.front().is_some_and(|&f| f + half < i) {
                deque.pop_front();
            }
            out[i] = deque.front().map_or(0.0, |&f| g[f]);
        }
    }
}
