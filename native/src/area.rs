//! Thu nhỏ ảnh RGB uint8 về float32 0..1 trong một lượt, cùng kết quả với cv2.resize(INTER_AREA) chạy trên bản float.
use crate::{rows, P};

/// Các điểm nguồn (chỉ số, trọng số) góp vào từng điểm đích, dọc một chiều.
pub(crate) fn weights(src: usize, dst: usize) -> Vec<(usize, Vec<f32>)> {
    let scale = src as f64 / dst as f64;
    (0..dst)
        .map(|d| {
            let a = d as f64 * scale;
            let b = a + scale;
            let cell = scale.min(src as f64 - a);
            let hi = (b.floor() as usize).min(src - 1);
            let lo = (a.ceil() as usize).min(hi);
            let mut first = lo;
            let mut w = Vec::with_capacity(hi - lo + 2);
            if lo as f64 - a > 1e-3 {
                first = lo - 1;
                w.push(((lo as f64 - a) / cell) as f32);
            }
            w.resize(w.len() + (hi - lo), (1.0 / cell) as f32);
            if b - hi as f64 > 1e-3 {
                w.push(((b - hi as f64).min(1.0).min(cell) / cell) as f32);
            }
            (first, w)
        })
        .collect()
}

/// src: sw x sh điểm RGB uint8 -> dst: dw x dh điểm RGB float32 (dw <= sw, dh <= sh).
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_area(src: *const u8, ss: isize, sw: usize, sh: usize, dst: *mut f32, ds: isize, dw: usize, dh: usize) {
    let (s, d) = (P::new(src, ss), P::new(dst as *const f32, ds));
    const K: f32 = 1.0 / 255.0;
    if sw == dw && sh == dh {
        return rows(sw, sh, |y| {
            let (s, d) = unsafe { (s.row(y, sw * 3), d.row_mut(y, sw * 3)) };
            for (o, &v) in d.iter_mut().zip(s) {
                *o = v as f32 * K;
            }
        });
    }
    let (wx, wy) = (weights(sw, dw), weights(sh, dh));
    rows(sw * (sh / dh).max(1), dh, |y| {
        // cộng dồn các dòng nguồn trước (chạy theo khối SIMD), rồi mới gộp theo chiều ngang
        let (y0, w) = &wy[y];
        let mut sum = vec![0f32; sw * 3];
        for (i, &k) in w.iter().enumerate() {
            let line = unsafe { s.row(y0 + i, sw * 3) };
            let k = k * K;
            for (o, &v) in sum.iter_mut().zip(line) {
                *o += v as f32 * k;
            }
        }
        let out = unsafe { d.row_mut(y, dw * 3) };
        for (o, (x0, w)) in out.chunks_exact_mut(3).zip(&wx) {
            let mut c = [0f32; 3];
            for (p, &k) in sum[x0 * 3..].chunks_exact(3).zip(w) {
                c[0] += p[0] * k;
                c[1] += p[1] * k;
                c[2] += p[2] * k;
            }
            o.copy_from_slice(&c);
        }
    });
}
