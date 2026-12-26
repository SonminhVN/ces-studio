//! Thu nhỏ ảnh RGB uint8 về float32 0..1 trong một lượt, cùng kết quả với cv2.resize(INTER_AREA) chạy trên bản float.
use crate::{rows, P};

/// Các điểm nguồn (chỉ số, trọng số) góp vào từng điểm đích, dọc một chiều.
pub(crate) fn weights(src: usize, dst: usize) -> Vec<(usize, Vec<f32>)> {
    (0..dst).map(|d| weight(src, dst, d)).collect()
}

/// Như trên, của riêng điểm đích thứ d.
fn weight(src: usize, dst: usize, d: usize) -> (usize, Vec<f32>) {
    let scale = src as f64 / dst as f64;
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
}

const K: f32 = 1.0 / 255.0;

/// o += k * v với v là số 8 bit, dùng AVX2 nếu máy có.
fn add8(o: &mut [f32], v: &[u8], k: f32) {
    #[inline(always)]
    fn go(o: &mut [f32], v: &[u8], k: f32) {
        o.iter_mut().zip(v).for_each(|(o, v)| *o += *v as f32 * k);
    }
    #[cfg(target_arch = "x86_64")]
    {
        #[target_feature(enable = "avx2")]
        unsafe fn wide(o: &mut [f32], v: &[u8], k: f32) {
            go(o, v, k)
        }
        if is_x86_feature_detected!("avx2") {
            // SAFETY: vừa kiểm là máy có AVX2
            return unsafe { wide(o, v, k) };
        }
    }
    go(o, v, k)
}

/// Gộp một dòng RGB theo chiều ngang. sum dài hơn dòng một số, để mỗi điểm được cộng cả bốn làn một lúc; from: cột đầu của sum trong ảnh gốc.
pub(crate) fn across(out: &mut [f32], sum: &[f32], from: usize, wx: &[(usize, Vec<f32>)]) {
    for (o, (x0, w)) in out.chunks_exact_mut(3).zip(wx) {
        let mut c = [0f32; 4];
        for (i, &k) in w.iter().enumerate() {
            let p: &[f32; 4] = sum[(x0 - from + i) * 3..][..4].try_into().unwrap();
            for j in 0..4 {
                c[j] += p[j] * k;
            }
        }
        o.copy_from_slice(&c[..3]);
    }
}

/// Riêng ô (x0, y0) .. (x1, y1) của bản dw x dh, đúng từng số như khi thu nhỏ cả ảnh.
pub(crate) fn part(rgb: &[u8], (sw, sh): (usize, usize), (dw, dh): (usize, usize), [x0, y0, x1, y1]: [usize; 4]) -> Vec<f32> {
    if (sw, sh) == (dw, dh) {
        return (y0..y1).flat_map(|y| rgb[(y * sw + x0) * 3..(y * sw + x1) * 3].iter().map(|v| *v as f32 * K)).collect();
    }
    let wx: Vec<_> = (x0..x1).map(|x| weight(sw, dw, x)).collect();
    let (Some(first), Some(last)) = (wx.first(), wx.last()) else { return vec![] };
    let (a, b) = (first.0, last.0 + last.1.len());
    let mut out = vec![0f32; (x1 - x0) * (y1 - y0) * 3];
    for (row, y) in out.chunks_exact_mut((x1 - x0) * 3).zip(y0..) {
        let (top, w) = weight(sh, dh, y);
        let mut sum = vec![0f32; (b - a) * 3 + 1];
        for (i, k) in w.iter().enumerate() {
            add8(&mut sum, &rgb[((top + i) * sw + a) * 3..((top + i) * sw + b) * 3], k * K);
        }
        across(row, &sum, a, &wx);
    }
    out
}

/// src: sw x sh điểm RGB uint8 -> dst: dw x dh điểm RGB float32 (dw <= sw, dh <= sh).
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_area(src: *const u8, ss: isize, sw: usize, sh: usize, dst: *mut f32, ds: isize, dw: usize, dh: usize) {
    let (s, d) = (P::new(src, ss), P::new(dst as *const f32, ds));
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
        let mut sum = vec![0f32; sw * 3 + 1];
        for (i, &k) in w.iter().enumerate() {
            add8(&mut sum, unsafe { s.row(y0 + i, sw * 3) }, k * K);
        }
        across(unsafe { d.row_mut(y, dw * 3) }, &sum, 0, &wx);
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_part_equals_the_same_place_in_the_whole() {
        let (sw, sh) = (217, 143);
        let rgb: Vec<u8> = (0..sw * sh * 3).map(|i| (i * 7919 % 251 + i % 5) as u8).collect();
        for (dw, dh) in [(217, 143), (200, 131), (100, 66), (37, 143)] {
            let mut all = vec![0f32; dw * dh * 3];
            unsafe { ces_area(rgb.as_ptr(), (sw * 3) as isize, sw, sh, all.as_mut_ptr(), (dw * 12) as isize, dw, dh) };
            for [x0, y0, x1, y1] in [[0, 0, dw, dh], [3, 5, 30, 60], [dw - 9, dh - 4, dw, dh]] {
                let want: Vec<f32> = (y0..y1).flat_map(|y| all[(y * dw + x0) * 3..(y * dw + x1) * 3].to_vec()).collect();
                assert!(part(&rgb, (sw, sh), (dw, dh), [x0, y0, x1, y1]) == want, "{dw} x {dh}");
            }
        }
    }
}
