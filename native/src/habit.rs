//! Thói quen của người dùng: Auto Tone, FULL AUTO học từ những lần họ kéo lại thanh. Cùng công thức với autoedit/engine/ai_style.py, sửa
//! một bên thì sửa cả bên kia.
//!
//! Mỗi mẫu là một ảnh AI đã đặt số rồi người dùng quyết: kéo thêm bao nhiêu ở từng thanh, tính từ số của AI khi CHƯA cộng thói quen. Thói
//! quen chung làm nền, ảnh cùng loại cảnh kéo về phía riêng của loại đó; ít mẫu thì cộng dè dặt, mẫu cũ nhẹ dần. Kết quả cộng thẳng vào
//! thanh kéo, sau mọi luật khác của Auto Tone.

use crate::photo::{Edit, TONE};

/// Tên các thanh được học, cùng thứ tự với TONE.
pub const NAMES: [&str; 7] = ["Exposure", "Contrast", "Highlights", "Shadows", "Whites", "Blacks", "Vibrance"];
/// Công thức Auto Tone mà các mẫu so với. Đổi cách AI đo sáng thì tăng số này, mẫu cũ không dùng tiếp được.
pub const FORMULA: u32 = 2;
pub const MAX_SAMPLES: usize = 600;

pub type Pull = [f32; 7];
const MOST: [f64; 7] = [1.0, 40.0, 40.0, 40.0, 40.0, 40.0, 30.0]; // một mẫu, và phần cộng thêm, không quá mức này
const LEAST: [f64; 7] = [0.03, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5]; // cộng ít hơn thế thì thôi
const FAR: [f64; 7] = [0.5, 20.0, 20.0, 20.0, 20.0, 20.0, 15.0]; // lệch mẫu giữa quá chừng này thì chỉ tính tới đây
const HALF_LIFE: f64 = 60.0; // thói quen chung: mẫu cũ hơn chừng này mẫu thì nặng một nửa
const HALF_LIFE_SCENE: f64 = 10.0; // theo loại cảnh: chỉ đếm các mẫu cùng cảnh đến sau
const DOUBT: f64 = 3.0; // coi như đã có sẵn chừng này mẫu "không cần chỉnh"
const DOUBT_SCENE: f64 = 1.0; // ... và chừng này mẫu theo thói quen chung
const ENOUGH: f64 = 3.0; // chưa thấy đủ chừng này lần thì phần cộng không quá FAR nhân tỉ lệ đã thấy
const ALIKE: (f64, f64) = (0.50, 0.68); // độ giống: dưới mức đầu là khác cảnh, từ mức sau là cùng cảnh

#[derive(Clone, Debug, PartialEq)]
pub struct Sample {
    pub id: u64,
    pub look: Vec<i8>, // đặc trưng cảnh, 1 byte mỗi số
    pub want: Pull,
    pub weight: f32,
    pub name: String,
}

/// Đặc trưng cảnh (mạng nhận cảnh) -> 1 byte mỗi số.
pub fn pack(look: &[f32]) -> Vec<i8> {
    let top = look.iter().fold(1e-9f32, |a, v| a.max(v.abs()));
    look.iter().map(|v| (v / top * 127.0).round_ties_even() as i8).collect()
}

/// Các thanh được học của một thiết lập.
pub fn pulls(e: &Edit) -> Pull {
    TONE.map(|d| (e.get(d) * 100.0).round() / 100.0)
}

/// Mẫu mới. ai, user: các thanh do AI đặt và các thanh sau cùng; own: phần thói quen đã nằm sẵn trong ai. Số liệu hỏng thì None.
pub fn sample(id: u64, look: Vec<i8>, ai: &Pull, own: &Pull, user: &Pull, weight: f32, name: &str) -> Option<Sample> {
    let want: Pull = std::array::from_fn(|k| (user[k] - ai[k] + own[k]).clamp(-MOST[k] as f32, MOST[k] as f32));
    want.iter().all(|v| v.is_finite()).then(|| Sample { id, look, want: want.map(|v| (v * 100.0).round() / 100.0), weight, name: name.into() })
}

/// Trung bình có trọng số, kéo về `base` như thể đã có sẵn `doubt` mẫu ở đó. Mẫu lệch quá xa mẫu giữa thì chỉ tính tới mức FAR.
fn mean(s: &[Sample], w: &[f64], base: [f64; 7], doubt: f64) -> [f64; 7] {
    let total: f64 = w.iter().sum();
    if total <= 0.0 {
        return base;
    }
    std::array::from_fn(|k| {
        let mut order: Vec<usize> = (0..s.len()).collect();
        order.sort_by(|a, b| s[*a].want[k].total_cmp(&s[*b].want[k]));
        let mut sum = 0.0;
        let mid = order.iter().find(|i| { sum += w[**i]; sum >= total / 2.0 }).map_or(0.0, |i| s[*i].want[k] as f64);
        let all: f64 = s.iter().zip(w).map(|(s, w)| w * (s.want[k] as f64).clamp(mid - FAR[k], mid + FAR[k])).sum();
        (all + doubt * base[k]) / (total + doubt)
    })
}

/// Phần cộng thêm cho một ảnh, và số mẫu cùng loại cảnh.
pub fn predict(s: &[Sample], look: &[f32]) -> (Pull, usize) {
    let n = s.len();
    if n == 0 {
        return ([0.0; 7], 0);
    }
    let every: Vec<f64> = s.iter().enumerate().map(|(i, x)| x.weight as f64 * 0.5f64.powf((n - 1 - i) as f64 / HALF_LIFE)).collect();
    let mut out = mean(s, &every, [0.0; 7], DOUBT);
    let mut proof = every.iter().sum::<f64>() / 3.0; // đã thấy bao nhiêu lần; cảnh khác thì ba lần tính một
    let mut close = vec![0.0; n];
    let size = |v: &mut dyn Iterator<Item = f64>| v.map(|v| v * v).sum::<f64>().sqrt().max(1e-9);
    let me = size(&mut look.iter().map(|v| *v as f64));
    for (c, x) in close.iter_mut().zip(s).filter(|(_, x)| !look.is_empty() && x.look.len() == look.len()) {
        let dot: f64 = x.look.iter().zip(look).map(|(a, b)| *a as f64 * *b as f64).sum();
        let like = dot / (me * size(&mut x.look.iter().map(|v| *v as f64)));
        *c = ((like - ALIKE.0) / (ALIKE.1 - ALIKE.0)).clamp(0.0, 1.0).powi(3);
    }
    let mut near = vec![0.0; n];
    let mut later = 0.0; // sau mẫu này còn bao nhiêu mẫu cùng cảnh
    for i in (0..n).rev() {
        near[i] = close[i] * s[i].weight as f64 * 0.5f64.powf(later / HALF_LIFE_SCENE);
        later += close[i];
    }
    out = mean(s, &near, out, DOUBT_SCENE);
    proof = proof.max(near.iter().sum());
    let pull = std::array::from_fn(|k| {
        let most = if proof >= ENOUGH { MOST[k] } else { FAR[k] * proof / ENOUGH };
        let v = out[k].clamp(-most, most);
        if out[k].abs() < LEAST[k] || !v.is_finite() { 0.0 } else if k == 0 { ((v * 100.0).round_ties_even() / 100.0) as f32 } else { v.round_ties_even() as f32 }
    });
    (pull, close.iter().filter(|c| **c > 0.15).count())
}

/// "Exposure +0.25, Shadows +8".
pub fn told(p: &Pull) -> String {
    let v: Vec<String> = p.iter().zip(NAMES).enumerate().filter(|(_, (v, _))| **v != 0.0).map(|(k, (v, n))| if k == 0 { format!("{n} {v:+.2}") } else { format!("{n} {v:+.0}") }).collect();
    v.join(", ")
}

/// Người dùng thường kéo thêm bao nhiêu, tính chung mọi cảnh; và số ảnh họ có chỉnh.
pub fn usual(s: &[Sample]) -> (Pull, usize) {
    let total: f64 = s.iter().map(|x| x.weight as f64).sum::<f64>().max(1e-9);
    let p = std::array::from_fn(|k| {
        let v = s.iter().map(|x| x.weight as f64 * x.want[k] as f64).sum::<f64>() / total;
        if v.abs() < LEAST[k] { 0.0 } else { v as f32 }
    });
    (p, s.iter().filter(|x| x.want.iter().any(|v| *v != 0.0)).count())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn look(seed: u32) -> Vec<f32> {
        (0..64u32).map(|i| ((i * 37 + seed * 101) % 17) as f32 / 8.5 - 1.0).collect()
    }

    fn add(s: &mut Vec<Sample>, l: &[f32], want: f32) {
        let own = predict(s, l).0;
        let mut user = own;
        user[0] = want;
        s.push(sample(s.len() as u64, pack(l), &own, &own, &user, 1.0, "").unwrap());
    }

    #[test]
    fn steady_taste_is_learned_in_full_and_accepting_keeps_it() {
        let (l, mut s) = (look(1), vec![]);
        add(&mut s, &l, 0.4);
        assert!(predict(&s, &l).0[0] <= 0.17, "một tấm thì chỉ theo một phần");
        (0..12).for_each(|_| add(&mut s, &l, 0.4));
        let got = predict(&s, &l).0;
        assert!((got[0] - 0.4).abs() < 0.04, "{got:?}");
        for _ in 0..20 {
            let own = predict(&s, &l).0;
            s.push(sample(9, pack(&l), &own, &own, &own, 0.5, "").unwrap()); // giữ nguyên số của AI
        }
        assert!((predict(&s, &l).0[0] - got[0]).abs() < 0.02);
    }

    #[test]
    fn scenes_keep_their_own_taste() {
        let (day, night, mut s) = (look(1), look(6), vec![]);
        for _ in 0..12 {
            add(&mut s, &day, 0.4);
            add(&mut s, &night, -0.3);
        }
        let (d, n) = (predict(&s, &day).0[0], predict(&s, &night).0[0]);
        assert!(d > 0.3 && n < -0.2, "{d} {n}");
        assert_eq!(predict(&s, &[]).0.len(), 7); // không nhận được cảnh: dùng thói quen chung
    }

    #[test]
    fn bad_numbers_are_refused() {
        assert!(sample(1, vec![], &[0.0; 7], &[0.0; 7], &[f32::NAN; 7], 1.0, "").is_none());
        assert_eq!(sample(1, vec![], &[0.0; 7], &[0.0; 7], &[5.0; 7], 1.0, "").unwrap().want[0], 1.0);
    }
}
