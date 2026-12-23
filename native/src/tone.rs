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
    let mut bins = vec![0u32; LEVELS + 1];
    let (mut burnt, mut hot, mut colour) = (0u32, 0u32, 0f64);
    let (inside_y, inside_x) = (h / 4..h * 3 / 4, w / 4..w * 3 / 4);
    for y in 0..h {
        let mid = inside_y.contains(&y);
        let mut sum = 0f32;
        for (x, (v, q)) in d.row(y, w * 2).chunks_exact(2).zip(s.row(y, w * 3).chunks_exact(3)).enumerate() {
            let n = 1 + (mid && inside_x.contains(&x)) as u32;
            bins[(v[0] * (LEVELS as f32 / 100.0)).max(0.0).min(LEVELS as f32).to_int_unchecked::<i32>() as usize] += n;
            burnt += if v[0] > 98.5 { n } else { 0 };
            hot += (q[0].max(q[1]).max(q[2]) > 0.985 && q[0].min(q[1]).min(q[2]) < 0.6) as u32;
            sum += v[1];
        }
        colour += sum as f64;
    }
    let all: u32 = bins.iter().sum();
    let out = std::slice::from_raw_parts_mut(out, 8);
    let (mut at, mut below) = (0usize, 0u32);
    for (o, q) in out.iter_mut().zip([0.005f64, 0.25, 0.5, 0.75, 0.995]) {
        let want = q * all.saturating_sub(1) as f64;
        while at < LEVELS && (below + bins[at]) as f64 <= want {
            below += bins[at];
            at += 1;
        }
        *o = (at as f64 + ((want - below as f64 + 0.5) / bins[at].max(1) as f64).min(1.0)) as f32 / LEVELS as f32;
    }
    out[5] = burnt as f32 / all.max(1) as f32;
    out[6] = (colour / (w * h).max(1) as f64) as f32;
    out[7] = hot as f32 / (w * h).max(1) as f32;
}
