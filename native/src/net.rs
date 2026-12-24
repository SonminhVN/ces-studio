//! Tích chập 2 chiều cho mạng nhỏ của AI Auto Tone (lut_weights trong autoedit/engine/ai_tone.py). Bản numpy: _conv ở cùng chỗ.

/// out[i] += Σ w[j] * src[j][i]: cộng dồn bốn mặt phẳng một lượt cho đỡ đọc ghi.
#[inline(always)]
fn add4(out: &mut [f32], s: [&[f32]; 4], w: [f32; 4]) {
    let n = out.len();
    let [a, b, c, d] = s.map(|v| &v[..n]);
    for i in 0..n {
        out[i] += w[0] * a[i] + w[1] * b[i] + w[2] * c[i] + w[3] * d[i];
    }
}

#[inline(always)]
unsafe fn sums(planes: &[f32], n: usize, weight: &[f32], bias: &[f32], out: &mut [f32]) {
    let m = planes.len() / n;
    for (o, (row, b)) in out.chunks_exact_mut(n).zip(weight.chunks_exact(m).zip(bias)) {
        o.fill(*b);
        let plane = |j: usize| &planes[j * n..(j + 1) * n];
        let mut j = 0;
        while j + 4 <= m {
            add4(o, [plane(j), plane(j + 1), plane(j + 2), plane(j + 3)], [row[j], row[j + 1], row[j + 2], row[j + 3]]);
            j += 4;
        }
        for j in j..m {
            for (o, v) in o.iter_mut().zip(plane(j)) {
                *o += row[j] * v;
            }
        }
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn sums_avx2(planes: &[f32], n: usize, weight: &[f32], bias: &[f32], out: &mut [f32]) {
    sums(planes, n, weight, bias, out)
}

/// x: c mặt phẳng h x w; weight: o x c x k x k; bias: o số; viền thêm `pad` số 0 mỗi phía; out: o mặt phẳng ((h + 2 pad - k) / stride + 1) x ...
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_conv(
    x: *const f32, c: usize, h: usize, w: usize, weight: *const f32, bias: *const f32, o: usize, k: usize, stride: usize, pad: usize, out: *mut f32,
) {
    let (hh, ww) = ((h + 2 * pad - k) / stride + 1, (w + 2 * pad - k) / stride + 1);
    let (n, x) = (hh * ww, std::slice::from_raw_parts(x, c * h * w));
    // mỗi (kênh vào, dòng, cột của nhân) là một mặt phẳng đã lấy cách bước, nên phần nhân cộng chạy thẳng một mạch
    let mut planes = vec![0f32; c * k * k * n];
    for (j, plane) in planes.chunks_exact_mut(n).enumerate() {
        let (from, dy, dx) = (&x[j / (k * k) * h * w..][..h * w], j / k % k, j % k);
        for (y, row) in plane.chunks_exact_mut(ww).enumerate() {
            let sy = (y * stride + dy).wrapping_sub(pad);
            if sy < h {
                let line = &from[sy * w..][..w];
                for (i, v) in row.iter_mut().enumerate() {
                    *v = line.get((i * stride + dx).wrapping_sub(pad)).copied().unwrap_or(0.0);
                }
            }
        }
    }
    let (weight, bias) = (std::slice::from_raw_parts(weight, o * c * k * k), std::slice::from_raw_parts(bias, o));
    let out = std::slice::from_raw_parts_mut(out, o * n);
    #[cfg(target_arch = "x86_64")]
    if is_x86_feature_detected!("avx2") {
        return sums_avx2(&planes, n, weight, bias, out);
    }
    sums(&planes, n, weight, bias, out)
}
