//! Số đo độ sáng cho Auto Tone: nó dựng thử cả trăm lần một ảnh nhỏ, mỗi lần đều cần các số này. Bản numpy: _tone_stats
//! trong autoedit/engine/develop.py.
use crate::dev::{clip, each, lin_to_lab, lines, load, to_linear, N};
use crate::{spread, P};

const LEVELS: usize = 1 << 14;

/// out: phân vị 0,5 - 25 - 50 - 75 - 99,5 của độ sáng (0..1; phần giữa ảnh tính gấp đôi), phần điểm cháy, độ đậm màu trung bình,
/// phần điểm màu đậm cháy một kênh. lab: nơi ghi (độ sáng 0..100, độ đậm màu) của từng điểm, w x h x 2 số.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên; out có 8 số.
#[no_mangle]
pub unsafe extern "C" fn ces_tone_stats(src: *const f32, ss: isize, lab: *mut f32, w: usize, h: usize, out: *mut f32) {
    let (s, d) = (P::new(src, ss), P::new(lab as *const f32, (w * 8) as isize));
    lines!(w, h, [s: P<f32>, d: P<f32>, w: usize], |y| {
        for (q, o) in s.row(y, w * 3).chunks(N * 3).zip(d.row_mut(y, w * 2).chunks_mut(N * 2)) {
            let mut c = load(q);
            each(&mut c, |v| to_linear(clip(v)));
            lin_to_lab(&mut c);
            for i in 0..o.len() / 2 {
                o[i * 2] = c[0][i];
                o[i * 2 + 1] = (c[1][i] * c[1][i] + c[2][i] * c[2][i]).sqrt();
            }
        }
    });
    let (mut hot, mut colour) = (0u32, 0f64);
    let mut lum = Vec::with_capacity(w * h);
    for y in 0..h {
        let row = d.row(y, w * 2);
        lum.extend(row.iter().step_by(2));
        colour += row.iter().skip(1).step_by(2).sum::<f32>() as f64;
        hot += s.row(y, w * 3).chunks_exact(3).map(|q| (q[0].max(q[1]).max(q[2]) > 0.985 && q[0].min(q[1]).min(q[2]) < 0.6) as u32).sum::<u32>();
    }
    let out = std::slice::from_raw_parts_mut(out, 8);
    for (o, v) in out.iter_mut().zip(levels_of(&lum, w, h)) {
        *o = v as f32;
    }
    out[6] = (colour / (w * h).max(1) as f64) as f32;
    out[7] = hot as f32 / (w * h).max(1) as f32;
}

/// Phân vị 0,5 - 25 - 50 - 75 - 99,5 (0..1) và phần điểm cháy của độ sáng lum (0..100, w x h), phần giữa ảnh tính gấp đôi.
pub(crate) fn levels_of(lum: &[f32], w: usize, h: usize) -> [f64; 6] {
    let mut bins = vec![0u32; LEVELS + 1];
    let mut burnt = 0u32;
    let mut count = |v: &[f32]| {
        for v in v {
            // SAFETY: đã chặn trong 0..LEVELS
            bins[unsafe { (v * (LEVELS as f32 / 100.0)).max(0.0).min(LEVELS as f32).to_int_unchecked::<i32>() } as usize] += 1;
            burnt += (*v > 98.5) as u32;
        }
    };
    count(lum);
    for y in h / 4..h * 3 / 4 {
        count(&lum[y * w + w / 4..y * w + w * 3 / 4]);
    }
    let all: u32 = bins.iter().sum();
    let (mut out, mut at, mut below) = ([0f64; 6], 0usize, 0u32);
    for (o, q) in out.iter_mut().zip([0.005f64, 0.25, 0.5, 0.75, 0.995]) {
        let want = q * all.saturating_sub(1) as f64;
        while at < LEVELS && (below + bins[at]) as f64 <= want {
            below += bins[at];
            at += 1;
        }
        *o = (at as f64 + ((want - below as f64 + 0.5) / bins[at].max(1) as f64).min(1.0)) / LEVELS as f64;
    }
    out[5] = burnt as f64 / all.max(1) as f64;
    out
}

/// Áp bảng màu 3 chiều cạnh d (3 x d x d x d, đánh số [kênh][b][g][r]) bằng nội suy ba chiều, ra 0..1. src, dst: RGB float32 liền nhau, n điểm.
/// # Safety
/// Con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_lut3d(src: *const f32, dst: *mut f32, n: usize, lut: *const f32, d: usize) {
    let (src, lut) = (std::slice::from_raw_parts(src, n * 3), std::slice::from_raw_parts(lut, 3 * d * d * d));
    let dst = std::slice::from_raw_parts_mut(dst, n * 3);
    let (most, side) = ((d - 2) as f32, d * d * d);
    let cells: Vec<[f32; 3]> = (0..side).map(|i| [lut[i], lut[side + i], lut[2 * side + i]]).collect();
    for (q, o) in src.chunks_exact(3).zip(dst.chunks_exact_mut(3)) {
        let at = |v: f32| {
            let x = clip(v) * (d - 1) as f32 / 1.000_001;
            let i = x.floor().min(most);
            (i as usize, x - i)
        };
        let ((r, fr), (g, fg), (b, fb)) = (at(q[0]), at(q[1]), at(q[2]));
        let i = r + d * (g + d * b);
        let mix = |a: [f32; 3], b: [f32; 3], t: f32| [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
        let line = |i: usize| mix(cells[i], cells[i + 1], fr);
        let face = |i: usize| mix(line(i), line(i + d), fg);
        let v = mix(face(i), face(i + d * d), fb);
        for (o, v) in o.iter_mut().zip(v) {
            *o = clip(v);
        }
    }
}
