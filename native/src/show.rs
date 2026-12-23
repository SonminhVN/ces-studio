//! Khung hình của Develop: đổi ảnh float32 sang điểm ảnh của màn hình và lấy luôn số liệu cho histogram, vectorscope,
//! cảnh báo cháy / bệt đen. Bản numpy tương ứng nằm trong autoedit/ui/develop/render.py và scope.py.
use crate::dev::lines;
use crate::{spread, P};

const N: usize = 16;
const BINS: usize = 128;

#[inline(always)]
fn byte(v: f32) -> u8 {
    // SAFETY: đã chặn trong 0..255 (NaN thành 0)
    unsafe { (v.max(0.0).min(1.0) * 255.0 + 0.5).to_int_unchecked::<i32>() as u8 }
}

/// src: ảnh RGB float32 -> dst: BGRA 8 bit (QImage RGB32).
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ h dòng.
#[no_mangle]
pub unsafe extern "C" fn ces_screen(src: *const f32, ss: isize, dst: *mut u8, ds: isize, w: usize, h: usize) {
    let (s, d) = (P::new(src, ss), P::new(dst as *const u8, ds));
    lines!(w, h, [s: P<f32>, d: P<u8>, w: usize], |y| {
        let (a, b) = (s.row(y, w * 3), d.row_mut(y, w * 4));
        let mut to = b.chunks_exact_mut(N * 4);
        for (q, o) in a.chunks_exact(N * 3).zip(&mut to) {
            let mut v = [0u8; N * 3];
            for i in 0..N * 3 {
                v[i] = byte(q[i]);
            }
            for i in 0..N {
                o[i * 4] = v[i * 3 + 2];
                o[i * 4 + 1] = v[i * 3 + 1];
                o[i * 4 + 2] = v[i * 3];
                o[i * 4 + 3] = 255;
            }
        }
        for (q, o) in a[w / N * N * 3..].chunks_exact(3).zip(to.into_remainder().chunks_exact_mut(4)) {
            o.copy_from_slice(&[byte(q[2]), byte(q[1]), byte(q[0]), 255]);
        }
    });
}

/// Lớp phủ cảnh báo: chỗ cháy (kênh sáng nhất >= 0,995) tô đỏ, chỗ bệt đen (<= 0,004) tô xanh, còn lại trong suốt.
/// # Safety
/// Như ces_screen.
#[no_mangle]
pub unsafe extern "C" fn ces_clip(src: *const f32, ss: isize, dst: *mut u32, ds: isize, w: usize, h: usize, lo: i32, hi: i32) {
    let (s, d) = (P::new(src, ss), P::new(dst as *const u32, ds));
    let (red, blue) = (if hi != 0 { 0xffff_2828u32 } else { 0 }, if lo != 0 { 0xff28_78ffu32 } else { 0 });
    lines!(w, h, [s: P<f32>, d: P<u32>, w: usize, red: u32, blue: u32], |y| {
        for (q, o) in s.row(y, w * 3).chunks_exact(3).zip(d.row_mut(y, w)) {
            let m = q[0].max(q[1]).max(q[2]);
            *o = if m <= 0.004 { blue } else if m >= 0.995 { red } else { 0 };
        }
    });
}

/// Số liệu lấy thưa trên ảnh. hist: 3 x 128 mức của R, G, B; frac: phần điểm bệt đen, phần điểm cháy;
/// scope (có thể rỗng): bảng 128 x 128, hàng = Cr, cột = Cb trong khoảng -full..full.
/// # Safety
/// Như ces_screen; hist, frac, scope đủ cỡ nói trên và đã xoá về 0.
#[no_mangle]
pub unsafe extern "C" fn ces_stats(src: *const f32, ss: isize, w: usize, h: usize, hist: *mut f32, frac: *mut f32, scope: *mut f32, full: f32) {
    let s = P::new(src, ss);
    let hist = std::slice::from_raw_parts_mut(hist, 3 * BINS);
    for y in (0..h).step_by(3) {
        for q in s.row(y, w * 3).chunks_exact(3).step_by(3) {
            for c in 0..3 {
                let i = (q[c].max(0.0).min(1.0) * 127.0).to_int_unchecked::<i32>() as usize;
                hist[c * BINS + i] += 1.0;
            }
        }
    }
    let (mut dark, mut hot, mut all) = (0u32, 0u32, 0u32);
    for y in (0..h).step_by(4) {
        for q in s.row(y, w * 3).chunks_exact(3).step_by(4) {
            let m = q[0].max(q[1]).max(q[2]);
            dark += (m <= 0.004) as u32;
            hot += (m >= 0.995) as u32;
            all += 1;
        }
    }
    *frac = dark as f32 / all.max(1) as f32;
    *frac.add(1) = hot as f32 / all.max(1) as f32;
    if scope.is_null() {
        return;
    }
    let scope = std::slice::from_raw_parts_mut(scope, BINS * BINS);
    let (k, z) = (w.max(h).div_ceil(320), BINS as f32 / (2.0 * full));
    for y in (0..h).step_by(k) {
        for q in s.row(y, w * 3).chunks_exact(3).step_by(k) {
            let (r, g, b) = (q[0].max(0.0).min(1.0), q[1].max(0.0).min(1.0), q[2].max(0.0).min(1.0));
            let l = 0.2126 * r + 0.7152 * g + 0.0722 * b;
            // Cb, Cr không vượt quá 0,5 < full nên chỉ số luôn nằm trong bảng
            let (cb, cr) = (((b - l) / 1.8556 + full) * z, ((r - l) / 1.5748 + full) * z);
            let i = (cr.max(0.0) as usize).min(BINS - 1) * BINS + (cb.max(0.0) as usize).min(BINS - 1);
            scope[i] += 1.0;
        }
    }
}
