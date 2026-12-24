//! Áp bản đồ vùng cháy lên ảnh (apply, _borrow, _fold trong autoedit/engine/highlight.py; bản numpy ở đó).
use crate::dev::{clip, exp2, lines, load, log2, pick, to_linear, to_srgb, N};
use crate::{spread, P};

const EPS: f32 = 1e-4;

/// src, dst: RGB float32 w x h (có thể là cùng một ảnh). low: lw x lh x 6 số: log2 sáng thật ước lượng của ba kênh, rồi số nấc sáng bị mất của
/// ba kênh. top: chỗ sáng nhất của ảnh sau khi dựng lại (1 = trắng của ảnh gốc), knee: sáng hơn mức này mới bị gom lại.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_burn(src: *const f32, ss: isize, dst: *mut f32, ds: isize, w: usize, h: usize, low: *const f32, lw: usize, lh: usize, top: f32, knee: f32) {
    let (s, d, low) = (P::new(src, ss), P::new(dst as *const f32, ds), std::slice::from_raw_parts(low, lw * lh * 6));
    lines!(w, h, [s: P<f32>, d: P<f32>, low: &[f32], w: usize, h: usize, lw: usize, lh: usize, top: f32, knee: f32], |y| {
        let fy = ((y as f32 + 0.5) * lh as f32 / h as f32 - 0.5).max(0.0).min((lh - 1) as f32);
        let (a, t) = (fy as usize, fy - fy.floor());
        let (p, q) = (&low[a * lw * 6..(a + 1) * lw * 6], &low[(a + 1).min(lh - 1) * lw * 6..][..lw * 6]);
        let line: Vec<f32> = p.iter().zip(q).map(|(p, q)| p + (q - p) * t).collect();
        let (from, to, most) = (s.row(y, w * 3), d.row_mut(y, w * 3), (top - knee) / (1.0 - knee));
        for (i, (a, b)) in from.chunks(N * 3).zip(to.chunks_mut(N * 3)).enumerate() {
            let (n, x0) = (a.len() / 3, i * N);
            if a.iter().all(|&v| v < 0.735) {
                // tối hơn knee: không đổi
                b.copy_from_slice(a);
                continue;
            }
            let (mut c, mut g) = (load(a), [[0f32; N]; 6]);
            for k in 0..n {
                let fx = (((x0 + k) as f32 + 0.5) * lw as f32 / w as f32 - 0.5).max(0.0).min((lw - 1) as f32);
                let (u, t) = (fx as usize, fx - fx.floor());
                let (p, q) = (&line[u * 6..u * 6 + 6], &line[(u + 1).min(lw - 1) * 6..][..6]);
                for j in 0..6 {
                    g[j][k] = p[j] + (q[j] - p[j]) * t;
                }
            }
            for k in 0..N {
                let (mut l, mut m) = ([0f32; 3], [0f32; 3]);
                for j in 0..3 {
                    let v = clip(c[j][k]);
                    m[j] = clip((v - 0.93) * (1.0 / 0.06));
                    l[j] = log2(to_linear(v) + EPS) + m[j] * g[j + 3][k];
                }
                // kênh bị cắt mượn chi tiết của các kênh còn nguyên và đủ sáng
                let f = |j: usize| (1.0 - m[j]) * ((g[j][k] + 4.0) * 0.25).max(0.05).min(1.0);
                let (t0, t1, t2) = (f(0), f(1), f(2));
                let best = t0.max(t1).max(t2);
                let (w0, w1, w2) = (t0 * t0 * t0, t1 * t1 * t1, t2 * t2 * t2);
                let gap = ((l[0] - g[0][k]) * w0 + (l[1] - g[1][k]) * w1 + (l[2] - g[2][k]) * w2) / (w0 + w1 + w2 + 1e-6);
                let share = clip(best * 1.4 - 0.2);
                for j in 0..3 {
                    l[j] = exp2(l[j] + m[j] * share * (g[j][k] + gap - l[j])) - EPS;
                }
                let v = l[0].max(l[1]).max(l[2]).max(1e-6);
                let t = (v - knee).max(0.0) / (1.0 - knee);
                let r = pick(v > knee, (knee + (1.0 - knee) * t * (1.0 + t / (most * most)) / (1.0 + t)) / v, 1.0);
                for j in 0..3 {
                    c[j][k] = clip(to_srgb(clip(l[j] * r)));
                }
            }
            for (k, o) in b.chunks_exact_mut(3).enumerate() {
                o.copy_from_slice(&[c[0][k], c[1][k], c[2][k]]);
            }
        }
    });
}
