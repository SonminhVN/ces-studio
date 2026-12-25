//! Khoảnh khắc của ảnh bóng đá: các loại cảnh, điểm cộng khi xếp hạng, và chọn N ảnh đủ cảnh. Cùng quy tắc với
//! autoedit/library/moments.py; phần nhìn ảnh nằm ở crate ai (moment.rs).

/// (tên, giá trị 0..1, phần của loại này khi chọn N ảnh). Loại cuối: không phải bóng đá.
pub const KINDS: [(&str, f32, f32); 9] = [
    ("Tranh bóng", 1.0, 0.17),
    ("Xử lý bóng", 0.8, 0.26),
    ("Thủ môn", 0.75, 0.10),
    ("Ăn mừng, cảm xúc", 1.0, 0.08),
    ("Đội hình, nghi thức", 0.45, 0.15),
    ("Bên lề", 0.3, 0.10),
    ("Khán giả, toàn cảnh", 0.35, 0.07),
    ("Không bóng", 0.1, 0.07),
    ("Không phải bóng đá", 0.4, 0.0),
];
pub const OTHER: u8 = 8;
/// Số đổi khi mô hình đổi: kết quả cũ không dùng nữa.
pub const VERSION: u8 = 1;
const ACTION: f32 = 22.0; // điểm cộng nhiều nhất cho khoảnh khắc (điểm ảnh thường chạy từ 30 tới 90)
const APART: f64 = 4.0; // giây: chụp cách nhau dưới mức này coi như một pha

/// AI thấy ảnh này là cảnh gì.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Moment {
    pub kind: u8,
    pub sure: f32,
    pub worth: f32,
}

impl Moment {
    /// p: xác suất từng loại, theo thứ tự KINDS.
    pub fn of(p: &[f32; 9]) -> Moment {
        let kind = (0..9).fold(0, |a, b| if p[b] > p[a] { b } else { a });
        Moment { kind: kind as u8, sure: p[kind], worth: p.iter().zip(KINDS).map(|(p, k)| p * k.1).sum() }
    }

    pub fn name(&self) -> &'static str {
        KINDS[self.kind as usize].0
    }

    pub fn pack(&self) -> [f32; 4] {
        [VERSION as f32, self.kind as f32, self.sure, self.worth]
    }

    pub fn unpack(v: &[f32]) -> Option<Moment> {
        let [ver, kind, sure, worth] = v.try_into().ok()?;
        (ver == VERSION as f32 && (0.0..9.0).contains(&kind)).then_some(Moment { kind: kind as u8, sure, worth })
    }
}

/// Bộ ảnh này không phải bóng đá: phần lớn ảnh khác hẳn. Khi đó vài tấm lẻ bị đoán nhầm là pha bóng cũng không được tính.
pub fn foreign(all: impl Iterator<Item = Moment>) -> bool {
    let (n, other) = all.fold((0, 0), |(n, o), m| (n + 1, o + (m.kind == OTHER) as usize));
    n > 0 && other * 2 > n
}

/// Điểm cộng khi xếp hạng. None: chưa xem, hoặc bộ ảnh không phải bóng đá.
pub fn bonus(m: Option<Moment>) -> f32 {
    ACTION * m.map_or(KINDS[OTHER as usize].1, |m| m.worth)
}

/// Một ảnh để chọn.
pub struct Pick {
    pub kind: u8,
    pub score: f32,
    pub when: f64,
}

/// Chọn `most` ảnh: mỗi loại được một phần như trong album mẫu, loại nào thiếu ảnh thì nhường loại khác; trong một loại lấy tấm điểm cao
/// trước, và hết các pha khác nhau rồi mới lấy tấm thứ hai của cùng một pha. have: số ảnh mỗi loại đã giữ sẵn. -> số thứ tự ảnh được chọn.
pub fn pick(all: &[Pick], most: usize, mut have: [usize; 9]) -> Vec<usize> {
    let mut order: Vec<usize> = (0..all.len()).collect();
    order.sort_by(|a, b| all[*b].score.total_cmp(&all[*a].score));
    let mut lines: [[Vec<usize>; 9]; 2] = Default::default(); // [tấm đầu của mỗi pha, các tấm còn lại]
    for i in order {
        let k = all[i].kind as usize;
        let again = lines[0][k].iter().any(|j| (all[*j].when - all[i].when).abs() < APART);
        lines[again as usize][k].push(i);
    }
    let mut out = vec![];
    for line in lines {
        let mut at = [0; 9];
        while out.len() < most {
            let share = |k: usize| KINDS[k].2.max(0.02) / (have[k] as f32 + 0.5);
            let Some(k) = (0..9).filter(|k| at[*k] < line[*k].len()).max_by(|a, b| share(*a).total_cmp(&share(*b))) else { break };
            out.push(line[k][at[k]]);
            (at[k], have[k]) = (at[k] + 1, have[k] + 1);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_full_set_has_every_kind_and_leans_to_action() {
        let all: Vec<Pick> = (0..80).map(|i| Pick { kind: (i % 8) as u8, score: i as f32, when: i as f64 * 10.0 }).collect();
        let got = pick(&all, 40, [0; 9]);
        let mut n = [0; 9];
        got.iter().for_each(|i| n[all[*i].kind as usize] += 1);
        assert_eq!((got.len(), n), (40, [7, 10, 4, 3, 6, 4, 3, 3, 0]), "như bản Python (tools/kiem_tra_nhanh.py)");
        assert_eq!(pick(&all, 500, [0; 9]).len(), 80);
    }

    #[test]
    fn one_shot_per_play_first() {
        let at = |when, score| Pick { kind: 1, score, when };
        let all = [at(0.0, 9.0), at(1.0, 8.0), at(60.0, 1.0)];
        assert_eq!(pick(&all, 2, [0; 9]), [0, 2]);
        assert_eq!(pick(&all, 3, [0; 9]), [0, 2, 1]);
    }

    #[test]
    fn another_sport_is_noticed_and_old_results_are_dropped() {
        let m = |kind| Moment { kind, sure: 1.0, worth: 0.5 };
        assert!(foreign([m(8), m(8), m(0)].into_iter()) && !foreign([m(8), m(0)].into_iter()) && !foreign([].into_iter()));
        assert_eq!(Moment::unpack(&m(3).pack()), Some(m(3)));
        assert_eq!(Moment::unpack(&[0.0, 3.0, 1.0, 1.0]), None);
    }
}
