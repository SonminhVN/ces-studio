//! Gom ảnh theo cầu thủ và chọn ra những ảnh đẹp nhất, chia đều cho mọi người. Cùng cách làm với autoedit/library/players.py; lý do của từng số
//! nằm ở đó. Mô tả từng người lấy từ ces_ai (squad.rs).
use crate::cull::{lead, Box4};
use rayon::prelude::*;

pub const HUES: usize = 4 * 16 * 16; // ô của phân bố màu: L, a, b
pub const DEEP: usize = 160; // số đo của mạng cho một phần thân người
pub const PARTS: usize = 3;
const SIZES: [usize; 5] = [HUES, HUES, DEEP, DEEP, DEEP]; // màu áo, màu quần, thân, chân, cả người
pub const KIT: usize = HUES * 2 + DEEP * PARTS;
pub const MARK: usize = 128; // số tả mặt

const GAP: f64 = 1.6;
const SAME: f32 = 0.33;
const NEED: f32 = 4.6;
const REGULAR: usize = 3;
const FEW: f32 = 40.0;

/// Một người trong ảnh. face rỗng: không thấy mặt.
#[derive(Clone, Debug, PartialEq)]
pub struct Seen {
    pub at: Box4,
    pub sharp: f32,
    pub clear: f32,
    pub kit: Vec<f32>,
    pub face: Vec<f32>,
}

/// Một ảnh để gom. fine: lúc chấm ảnh đã thấy chủ thể trọn trong khung.
pub struct Shot<'a> {
    pub when: f64,
    pub camera: &'a str,
    pub fine: bool,
    pub people: &'a [Seen],
}

/// Ghi, đọc danh sách người của một ảnh.
pub fn pack(v: &[Seen]) -> Vec<u8> {
    let mut o: Vec<f32> = vec![];
    for s in v {
        o.extend(s.at.iter().chain(&[s.sharp, s.clear, s.face.len() as f32]).chain(&s.kit).chain(&s.face));
    }
    o.iter().flat_map(|v| v.to_le_bytes()).collect()
}

pub fn unpack(d: &[u8]) -> Option<Vec<Seen>> {
    let v: Vec<f32> = d.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let (mut at, mut out) = (0, vec![]);
    while at < v.len() {
        let &[x, y, w, h, sharp, clear, n] = v.get(at..at + 7)? else { return None };
        let n = n as usize;
        out.push(Seen { at: [x, y, w, h], sharp, clear, kit: v.get(at + 7..at + 7 + KIT)?.to_vec(), face: v.get(at + 7 + KIT..at + 7 + KIT + n)?.to_vec() });
        at += 7 + KIT + n;
    }
    Some(out)
}

/// Bảng số, mỗi dòng một người.
struct Table {
    d: usize,
    v: Vec<f32>,
}

impl Table {
    fn rows(&self) -> usize {
        self.v.len() / self.d
    }
    fn row(&self, i: usize) -> &[f32] {
        &self.v[i * self.d..][..self.d]
    }
    /// Mỗi dòng dài 1; dòng toàn số 0 giữ nguyên.
    fn unit(mut self) -> Table {
        self.v.par_chunks_exact_mut(self.d).for_each(|r| { let n = r.iter().map(|v| v * v).sum::<f32>().sqrt() + 1e-6; r.iter_mut().for_each(|v| *v /= n) });
        self
    }
}

fn dot(a: &[f32], b: &[f32]) -> f32 {
    // cộng theo tám nhánh cho máy tính song song được
    let mut s = [0f32; 8];
    let (x, y) = (a.chunks_exact(8), b.chunks_exact(8));
    let rest: f32 = x.remainder().iter().zip(y.remainder()).map(|(a, b)| a * b).sum();
    x.zip(y).for_each(|(a, b)| (0..8).for_each(|i| s[i] += a[i] * b[i]));
    s.iter().sum::<f32>() + rest
}

/// Số đo sẵn (ai/models/players.bin): trung bình, độ lệch từng kênh; độ giống thường gặp giữa hai người, giữa hai loạt.
pub struct Usual {
    mean: Vec<f32>,
    std: Vec<f32>,
    person: [(f32, f32); 5],
    series: [(f32, f32); 5],
}

impl Usual {
    pub fn read(d: &[u8]) -> Option<Usual> {
        let v: Vec<f32> = d.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let n = DEEP * PARTS;
        let two = |at: usize| -> [(f32, f32); 5] { std::array::from_fn(|i| (v[at + i * 2], v[at + i * 2 + 1])) };
        (v.len() == 2 * n + 20).then(|| Usual { mean: v[..n].to_vec(), std: v[n..2 * n].to_vec(), person: two(2 * n), series: two(2 * n + 10) })
    }
}

/// Chuẩn hoá các mô tả: tích của hai dòng là độ giống của hai người.
fn prepare(all: &[&Seen], u: &Usual) -> Vec<Table> {
    let (n, mut at) = (all.len() as f32, 0);
    SIZES.iter().enumerate().map(|(k, d)| {
        let mut t = Table { d: *d, v: all.iter().flat_map(|s| &s.kit[at..at + d]).copied().collect() };
        at += d;
        if k > 1 {
            // mạng nơ-ron: mỗi kênh có thang riêng. Bộ ảnh ít người thì pha thêm số đo sẵn
            let share = n / (n + FEW);
            let fix: Vec<(f32, f32)> = (0..*d).map(|c| {
                let v = || t.v.iter().skip(c).step_by(*d);
                let mean = v().sum::<f32>() / n;
                let std = (v().map(|x| (x - mean).powi(2)).sum::<f32>() / n).sqrt();
                let i = (k - 2) * DEEP + c;
                (share * mean + (1.0 - share) * u.mean[i], share * std + (1.0 - share) * u.std[i] + 1e-4)
            }).collect();
            t.v.chunks_exact_mut(*d).for_each(|r| r.iter_mut().zip(&fix).for_each(|(v, (m, s))| *v = (*v - m) / s));
        }
        t.unit()
    }).collect()
}

/// (trung bình, độ lệch) của độ giống giữa hai người bất kỳ, cho từng mô tả.
fn scales(t: &[Table], usual: &[(f32, f32); 5]) -> Vec<(f32, f32)> {
    let n = t[0].rows();
    let pick: Vec<usize> = (0..n).step_by(n.div_ceil(1200).max(1)).collect();
    t.iter().zip(usual).map(|(t, (mean, std))| {
        let (c, s, q) = (1..pick.len()).into_par_iter().map(|i| (0..i).fold((0f64, 0f64, 0f64), |a, j| { let v = dot(t.row(pick[i]), t.row(pick[j])) as f64; (a.0 + 1.0, a.1 + v, a.2 + v * v) })).reduce(|| (0.0, 0.0, 0.0), |a, b| (a.0 + b.0, a.1 + b.1, a.2 + b.2));
        let share = if c > 1.0 { n as f32 / (n as f32 + FEW) } else { 0.0 };
        let (m, d) = if c > 0.0 { ((s / c) as f32, (q / c - (s / c).powi(2)).max(0.0).sqrt() as f32) } else { (0.0, 0.0) };
        (share * m + (1.0 - share) * mean, share * d + (1.0 - share) * std + 1e-4)
    }).collect()
}

/// Độ giống của hai người. 0: như hai người bất kỳ. Cộng trừ theo mặt (thấy mặt cả hai mới xét), trừ khi màu áo khác hẳn.
fn alike(t: &[Table], faces: &Table, scale: &[(f32, f32)], gain: f32, a: usize, b: usize) -> f32 {
    let look = t.iter().zip(scale).map(|(t, (m, s))| (dot(t.row(a), t.row(b)) - m) / s).sum::<f32>() / t.len() as f32;
    let (fa, fb) = (faces.row(a), faces.row(b));
    let face = if fa.iter().any(|v| *v != 0.0) && fb.iter().any(|v| *v != 0.0) { ((dot(fa, fb) - SAME) * 9.0).clamp(-2.5, 3.0) } else { 0.0 };
    gain * look + face - ((0.55 - dot(t[0].row(a), t[0].row(b))) * 12.0).clamp(0.0, 4.0)
}

fn shared(a: &Box4, b: &Box4) -> f32 {
    let w = ((a[0] + a[2]).min(b[0] + b[2]) - a[0].max(b[0])).max(0.0);
    let h = ((a[1] + a[3]).min(b[1] + b[3]) - a[1].max(b[1])).max(0.0);
    w * h / (a[2] * a[3] + b[2] * b[3] - w * h + 1e-9)
}

/// Nối người giống nhau ở hai ảnh chụp liền nhau -> loạt của từng người.
fn links(shots: &[Shot], first: &[usize], t: &[Table], faces: &Table, u: &Usual) -> Vec<usize> {
    let scale = scales(t, &u.person);
    let mut label: Vec<usize> = (0..*first.last().unwrap()).collect();
    let mut order: Vec<usize> = (0..shots.len()).collect();
    order.sort_by(|a, b| shots[*a].camera.cmp(shots[*b].camera).then(shots[*a].when.total_cmp(&shots[*b].when)));
    for w in order.windows(2) {
        let (j, i) = (w[0], w[1]);
        let (p, q) = (shots[j].people, shots[i].people);
        if shots[i].camera != shots[j].camera || shots[i].when - shots[j].when > GAP || p.is_empty() || q.is_empty() { continue }
        let mut s: Vec<(f32, usize, usize)> = (0..p.len()).flat_map(|a| (0..q.len()).map(move |b| (a, b))).map(|(a, b)| {
            let (o, n) = (&p[a].at, &q[b].at);
            let tall = (o[3] / n[3]).ln();
            let mid = o[0] + o[2] / 2.0 - n[0] - n[2] / 2.0;
            let size = tall + (o[2] / n[2]).ln();
            (alike(t, faces, &scale, 2.98, first[j] + a, first[i] + b) - 0.46 * tall.abs() + 2.15 * shared(o, n) - 0.69 * mid.abs() - 0.38 * size.abs(), a, b)
        }).collect();
        s.sort_by(|a, b| b.0.total_cmp(&a.0));
        let (mut left, mut right) = (vec![true; p.len()], vec![true; q.len()]);
        for (v, a, b) in s {
            if v > NEED && left[a] && right[b] {
                label[first[i] + b] = label[first[j] + a];
                (left[a], right[b]) = (false, false);
            }
        }
    }
    tidy(label)
}

/// Đánh số lại từ 0, liền nhau.
fn tidy(v: Vec<usize>) -> Vec<usize> {
    let mut all = v.clone();
    all.sort_unstable();
    all.dedup();
    v.into_iter().map(|x| all.binary_search(&x).unwrap()).collect()
}

/// Ghép dần hai nhóm giống nhau nhất tới khi không còn cặp nào hơn `join` -> nhóm của từng loạt.
fn merge(t: &[Table], faces: &Table, series: &[usize], photo: &[usize], join: f32, u: &Usual) -> Vec<usize> {
    let n = series.iter().max().unwrap() + 1;
    let mean = |t: &Table| -> Table {
        let mut o = Table { d: t.d, v: vec![0.0; n * t.d] };
        series.iter().enumerate().for_each(|(i, s)| o.v[s * t.d..][..t.d].iter_mut().zip(t.row(i)).for_each(|(o, v)| *o += v));
        o.unit()
    };
    let (mid, face): (Vec<Table>, Table) = (t.iter().map(mean).collect(), mean(faces));
    let scale = scales(&mid, &u.series);
    // hai loạt cùng có mặt trong một ảnh thì chắc chắn là hai người khác nhau
    let mut here: Vec<Vec<usize>> = vec![vec![]; photo.iter().max().unwrap() + 1];
    series.iter().zip(photo).for_each(|(s, p)| here[*p].push(*s));
    let mut total: Vec<f32> = (0..n * n).into_par_iter().map(|k| { let (a, b) = (k / n, k % n); if a == b { -1e6 } else { alike(&mid, &face, &scale, 1.0, a.min(b), a.max(b)) } }).collect(); // tổng độ giống; chia cho số cặp ra trung bình
    for h in &here { for a in h { for b in h { total[a * n + b] = -1e6 } } }
    let (mut count, mut group, mut live) = (vec![1f32; n], (0..n).collect::<Vec<_>>(), vec![true; n]);
    let mut score = total.clone();
    let top = |row: &[f32]| (0..n).fold(0, |b, i| if row[i] > row[b] { i } else { b });
    let mut best: Vec<usize> = score.chunks_exact(n).map(top).collect();
    while let Some(a) = (0..n).filter(|i| live[*i]).max_by(|x, y| score[x * n + best[*x]].total_cmp(&score[y * n + best[*y]])) {
        if score[a * n + best[a]] <= join { break }
        let b = best[a];
        for i in 0..n { let v = total[a * n + i] + total[b * n + i]; total[a * n + i] = v; total[i * n + a] = v }
        count[a] += count[b];
        group.iter_mut().filter(|g| **g == b).for_each(|g| *g = a);
        live[b] = false;
        total[a * n + a] = -1e6;
        for i in 0..n {
            let v = if live[i] { total[a * n + i] / (count[a] * count[i]) } else { -9e9 };
            (score[a * n + i], score[i * n + a], score[b * n + i], score[i * n + b]) = (v, v, -9e9, -9e9);
        }
        for i in (0..n).filter(|i| live[*i]) {
            if i == a || best[i] == a || best[i] == b { best[i] = top(&score[i * n..][..n]) } else if score[i * n + a] > score[i * n + best[i]] { best[i] = a }
        }
    }
    tidy(group)
}

/// Mức ghép: gộp mạnh, vừa, tách kỹ.
pub const TIGHT: [(&str, f32); 3] = [("Gộp mạnh", 0.9), ("Vừa (khuyên dùng)", 1.2), ("Tách kỹ", 1.7)];

/// Cầu thủ của từng ảnh, đánh số từ người có nhiều ảnh nhất. None: ảnh không có ai đủ lớn, hoặc (whole) không ai nằm trọn trong khung.
pub fn gather(shots: &[Shot], join: f32, whole: bool, u: &Usual) -> Vec<Option<usize>> {
    let mut first = vec![0];
    shots.iter().for_each(|s| first.push(first[first.len() - 1] + s.people.len()));
    let all: Vec<&Seen> = shots.iter().flat_map(|s| s.people).collect();
    if all.is_empty() { return vec![None; shots.len()] }
    let t = prepare(&all, u);
    let raw = Table { d: MARK, v: all.iter().flat_map(|s| (0..MARK).map(|i| s.face.get(i).map_or(0.0, |v| v * s.clear))).collect() }.unit();
    let photo: Vec<usize> = (0..shots.len()).flat_map(|i| std::iter::repeat_n(i, shots[i].people.len())).collect();
    let series = links(shots, &first, &t, &raw, u);
    let who = merge(&t, &raw, &series, &photo, join, u);
    let main: Vec<Option<usize>> = shots.iter().enumerate().map(|(i, s)| {
        let (at, net): (Vec<Box4>, Vec<f32>) = s.people.iter().map(|p| (p.at, p.sharp)).unzip();
        lead(&at, &net, whole && !s.fine).map(|k| who[series[first[i] + k]])
    }).collect();
    let mut order: Vec<usize> = main.iter().flatten().copied().collect();
    order.sort_unstable();
    order.dedup();
    order.sort_by_key(|m| (std::cmp::Reverse(main.iter().filter(|v| **v == Some(*m)).count()), main.iter().position(|v| *v == Some(*m))));
    main.into_iter().map(|m| m.map(|m| order.iter().position(|o| *o == m).unwrap())).collect()
}

/// Chọn `most` ảnh (0: chỉ theo each), chia đều cho các nhóm: lần lượt mỗi nhóm một tấm đẹp nhất còn lại; tấm cùng pha với tấm đã lấy để sau cùng.
/// groups: trong nhóm ảnh đẹp đứng trước. each: mỗi nhóm không quá bấy nhiêu tấm (0: không giới hạn); vẫn thiếu thì lấy ảnh trong free, rồi mới cho
/// mỗi nhóm thêm tấm.
pub fn pick(groups: &[Vec<usize>], most: usize, when: impl Fn(usize) -> f64, gap: f64, each: usize, free: &[usize]) -> Vec<usize> {
    let lines: Vec<Vec<usize>> = groups.iter().map(|g| {
        let (mut fresh, mut spare): (Vec<usize>, Vec<usize>) = (vec![], vec![]);
        g.iter().for_each(|i| if fresh.iter().any(|o| (when(*i) - when(*o)).abs() < gap) { spare.push(*i) } else { fresh.push(*i) });
        fresh.extend(spare);
        fresh
    }).collect();
    if most == 0 {
        return if each > 0 { lines.iter().flat_map(|l| l.iter().take(each)).chain(free).copied().collect() } else { vec![] };
    }
    let (mut out, mut turn) = (vec![], 0);
    while out.len() < most && lines.iter().any(|l| turn < l.len()) {
        if each > 0 && turn == each { out.extend(free.iter().take(most - out.len())) }
        for l in &lines { if turn < l.len() && out.len() < most { out.push(l[turn]) } }
        turn += 1;
    }
    if each == 0 || turn <= each {
        for i in free { if out.len() < most && !out.contains(i) { out.push(*i) } }
    }
    out
}

/// Một cầu thủ có từ bấy nhiêu ảnh mới được một phần riêng khi chọn ảnh.
pub fn regular(each: usize) -> usize {
    if each > 0 && each < REGULAR { 1 } else { REGULAR }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn usual() -> Usual {
        let z = [(0.4, 0.25), (0.5, 0.2), (0.0, 0.25), (0.0, 0.3), (0.0, 0.18)];
        Usual { mean: vec![0.0; DEEP * PARTS], std: vec![1.0; DEEP * PARTS], person: z, series: z }
    }

    /// Người mặc bộ đồ số k, đứng ở x.
    fn person(k: usize, x: f32) -> Seen {
        let mut kit = vec![0f32; KIT];
        for i in 0..6 { kit[(k * 97 + i) % HUES] = 0.4; kit[HUES + (k * 53 + i) % HUES] = 0.4 }
        for i in 0..DEEP * PARTS { kit[HUES * 2 + i] = ((i * (k + 3) * 31) % 17) as f32 / 8.0 - 1.0 }
        Seen { at: [x, 0.2, 0.15, 0.6], sharp: 80.0, clear: 0.0, kit, face: vec![] }
    }

    #[test]
    fn each_player_gets_a_group() {
        // hai cầu thủ thay nhau làm người chính, chụp rải rác
        let people: Vec<Vec<Seen>> = (0..12).map(|i| if i % 3 == 0 { vec![person(1, 0.45)] } else { vec![person(2, 0.4), person(1, 0.02)] }).collect();
        let shots: Vec<Shot> = people.iter().enumerate().map(|(i, p)| Shot { when: i as f64 * 10.0, camera: "A", fine: false, people: p }).collect();
        let g = gather(&shots, 1.2, true, &usual());
        assert_eq!(g, (0..12).map(|i| Some((i % 3 == 0) as usize)).collect::<Vec<_>>());
        assert_eq!(gather(&[Shot { when: 0.0, camera: "A", fine: false, people: &[] }], 1.2, true, &usual()), [None]);
        assert_eq!(unpack(&pack(&people[1])), Some(people[1].clone()));
        assert!(unpack(&pack(&people[1])[..90]).is_none());
    }

    #[test]
    fn photos_are_shared_out_evenly() {
        let when = |i: usize| [0.0, 0.5, 60.0, 100.0, 200.0, 300.0][i];
        let g = [vec![0, 1, 2], vec![3], vec![4]];
        assert_eq!(pick(&g, 4, when, 4.0, 0, &[]), [0, 3, 4, 2], "tấm cùng pha với tấm đã lấy để sau cùng");
        assert_eq!(pick(&g, 5, when, 4.0, 1, &[5]), [0, 3, 4, 5, 2]);
        assert_eq!(pick(&g, 0, when, 4.0, 1, &[5]), [0, 3, 4, 5]);
        assert_eq!(pick(&g, 99, when, 4.0, 0, &[5]).len(), 6);
    }
}
