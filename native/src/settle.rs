//! Thống nhất Auto Tone trong một loạt chụp: các tấm chụp liền nhau mà ảnh gốc sáng như nhau thì dùng chung một bộ thanh, lấy của tấm nằm giữa
//! về độ sáng. Cùng cách tính với autoedit/engine/settle.py.
use crate::photo::{stats, Edit, HUE, TONE};

const NEAR: f64 = 15.0; // hai tấm liền nhau cách nhau tối đa bấy nhiêu giây
const LIKE: f32 = 0.022; // số đo của ảnh gốc (0..1) lệch dưới mức này là "sáng như nhau"
const DRIFT: f32 = 0.035; // ... so với tấm đầu loạt: để loạt dài không trôi dần sang cảnh khác

/// Số đo của một ảnh để so với các tấm bên cạnh.
#[derive(Clone, Debug, PartialEq)]
pub struct Seen {
    raw: [f32; 6], // trung vị, phân vị 25, 75, trung bình ba kênh của ảnh trước Auto Tone
    out: f32,      // độ sáng sau Auto Tone
    trust: f32,    // thấy mặt càng rõ thì số đo càng đáng tin
}

fn mean(v: &[f32]) -> f32 {
    (v.iter().map(|x| x.clamp(0.0, 1.0) as f64).sum::<f64>() / v.len().max(1) as f64) as f32
}

impl Seen {
    /// raw, out: ảnh nhỏ w x h trước và sau Auto Tone. faces: khung mặt chuẩn hoá.
    pub fn new(raw: &[f32], out: &[f32], w: usize, h: usize, faces: &[[f32; 4]]) -> Seen {
        let s = stats(raw, w, h);
        let c = |k: usize| (raw.iter().skip(k).step_by(3).map(|v| *v as f64).sum::<f64>() / (w * h) as f64) as f32;
        Seen { raw: [s.med, s.p25, s.p75, c(0), c(1), c(2)], out: mean(out), trust: 0.02 + faces.iter().map(|f| f[2] * f[3]).sum::<f32>().sqrt() }
    }

    fn like(&self, o: &Seen, most: f32) -> bool {
        self.raw.iter().zip(&o.raw).all(|(a, b)| (a - b).abs() < most)
    }
}

/// Một ảnh vừa chạy Auto. when: giờ chụp tính bằng giây, 0 là không rõ. base: `own(thiết lập)`.
pub struct Shot<'a> {
    pub when: f64,
    pub camera: &'a str,
    pub seen: Seen,
    pub base: Edit,
    pub edit: Edit,
}

/// Phần thiết lập không phải do Auto đặt: hai tấm khác nhau ở đây thì không dùng chung thanh được.
pub fn own(e: &Edit) -> Edit {
    let mut b = Edit { auto_mix: vec![], auto_lum: vec![], skin: Default::default(), ..e.clone() };
    for m in e.auto_mix.iter().chain(&e.auto_lum) {
        b.set(m.0 as usize, 0.0);
    }
    TONE.iter().for_each(|d| b.set(*d, 0.0));
    b
}

/// Các loạt từ hai tấm trở lên, mỗi loạt là các số thứ tự.
fn runs(shots: &[Shot]) -> Vec<Vec<usize>> {
    let mut order: Vec<usize> = (0..shots.len()).collect();
    order.sort_by(|a, b| (shots[*a].camera).cmp(shots[*b].camera).then(shots[*a].when.total_cmp(&shots[*b].when)));
    let mut out: Vec<Vec<usize>> = vec![];
    for i in order {
        let now = &shots[i];
        if let Some(run) = out.last_mut().filter(|_| now.when > 0.0) {
            let (first, last) = (&shots[run[0]], &shots[*run.last().unwrap()]);
            if last.when > 0.0 && last.camera == now.camera && now.when - last.when <= NEAR && now.base == last.base && now.seen.like(&last.seen, LIKE) && now.seen.like(&first.seen, DRIFT) {
                run.push(i);
                continue;
            }
        }
        out.push(vec![i]);
    }
    out.retain(|r| r.len() > 1);
    out
}

/// -> (số thứ tự, thiết lập mới) của những ảnh phải đổi cho khớp với loạt của nó.
pub fn even(shots: &[Shot]) -> Vec<(usize, Edit)> {
    let mut out = vec![];
    for mut run in runs(shots) {
        run.sort_by(|a, b| shots[*a].seen.out.total_cmp(&shots[*b].seen.out));
        let half = run.iter().map(|i| shots[*i].seen.trust).sum::<f32>() / 2.0;
        let mut sum = 0.0;
        let best = *run.iter().find(|i| { sum += shots[**i].seen.trust; sum >= half }).unwrap_or(&run[0]);
        let from = &shots[best].edit;
        for i in run {
            let mut e = Edit { auto_mix: from.auto_mix.clone(), auto_lum: from.auto_lum.clone(), ..shots[i].edit.clone() };
            // 9, 11: Clarity, Saturation, kiểu chân dung có đổi
            TONE.iter().copied().chain([9, 11]).chain(HUE..HUE + 24).for_each(|d| e.set(d, from.get(d)));
            if e != shots[i].edit {
                out.push((i, e));
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn shot(when: f64, camera: &'static str, med: f32, out: f32, exposure: f32) -> Shot<'static> {
        Shot { when, camera, seen: Seen { raw: [med, 0.3, 0.7, 0.5, 0.5, 0.5], out, trust: 0.1 }, base: Edit::default(), edit: Edit { exposure, ..Default::default() } }
    }

    #[test]
    fn a_burst_shares_the_middle_shot() {
        let s = [shot(100.0, "A", 0.5, 0.4, 0.1), shot(101.0, "B", 0.5, 0.4, 0.9), shot(102.0, "A", 0.5, 0.5, 0.2), shot(104.0, "A", 0.51, 0.9, 0.8), shot(140.0, "A", 0.5, 0.5, 0.7), shot(141.0, "A", 0.6, 0.5, 0.6)];
        assert_eq!(runs(&s), [[0, 2, 3]]);
        let new: Vec<(usize, f32)> = even(&s).into_iter().map(|(i, e)| (i, e.exposure)).collect();
        assert_eq!(new, [(0, 0.2), (3, 0.2)]);
        assert!(runs(&[shot(0.0, "A", 0.5, 0.5, 0.0), shot(0.0, "A", 0.5, 0.5, 0.0)]).is_empty(), "không có giờ chụp thì không gộp");
    }
}
