//! Photo Merge: HDR (gộp các tấm khác phơi sáng), Panorama (ghép các tấm chồng lên nhau), HDR Panorama. Bản 1.x nhờ OpenCV
//! (autoedit/engine/merge.py); ở đây viết lại: HDR theo Mertens 2007, canh ảnh theo Ward 2003; panorama theo Brown và Lowe 2007.
use crate::flicker::solve;
use crate::plane::{mirror, percentile, Plane};
use rayon::prelude::*;

pub type Res<T> = Result<T, String>;

// ------------------------------------------------------------ tháp ảnh
const K5: [f32; 5] = [0.0625, 0.25, 0.375, 0.25, 0.0625];

/// Thu nhỏ một nửa.
fn down(p: &Plane) -> Plane {
    let (n, w, h) = (p.n, p.w.div_ceil(2), p.h.div_ceil(2));
    let mut out = vec![0f32; w * h * n];
    out.par_chunks_exact_mut(w * n).enumerate().for_each(|(y, o)| {
        let mut line = vec![0f32; p.w * n];
        for (k, c) in K5.iter().enumerate() {
            let r = &p.v[mirror(2 * y as isize + k as isize - 2, p.h) * p.w * n..][..p.w * n];
            line.iter_mut().zip(r).for_each(|(l, r)| *l += c * r);
        }
        for x in 0..w {
            for (k, c) in K5.iter().enumerate() {
                let i = mirror(2 * x as isize + k as isize - 2, p.w) * n;
                (0..n).for_each(|q| o[x * n + q] += c * line[i + q]);
            }
        }
    });
    Plane::new(w, h, n, out)
}

/// Hai hay ba điểm nguồn góp vào điểm thứ i khi phóng to gấp đôi.
fn near(i: usize, n: usize) -> [(usize, f32); 3] {
    let k = i / 2;
    if i % 2 == 0 { [(k.saturating_sub(1), 0.125), (k.min(n - 1), 0.75), ((k + 1).min(n - 1), 0.125)] } else { [(k.min(n - 1), 0.5), ((k + 1).min(n - 1), 0.5), (0, 0.0)] }
}

/// Phóng to gấp đôi, về đúng cỡ w x h.
fn up(p: &Plane, w: usize, h: usize) -> Plane {
    let n = p.n;
    let mut out = vec![0f32; w * h * n];
    out.par_chunks_exact_mut(w * n).enumerate().for_each(|(y, o)| {
        let mut line = vec![0f32; p.w * n];
        for (k, c) in near(y, p.h) { if c > 0.0 { line.iter_mut().zip(&p.v[k * p.w * n..][..p.w * n]).for_each(|(l, r)| *l += c * r) } }
        for x in 0..w { for (k, c) in near(x, p.w) { if c > 0.0 { (0..n).for_each(|q| o[x * n + q] += c * line[k * n + q]) } } }
    });
    Plane::new(w, h, n, out)
}

fn each(a: &mut Plane, b: &Plane, f: impl Fn(&mut f32, f32) + Sync) {
    a.v.par_iter_mut().zip(&b.v).with_min_len(1 << 14).for_each(|(a, b)| f(a, *b));
}

/// Tháp chi tiết: mỗi tầng là phần mất đi khi thu nhỏ, tầng cuối là bản nhỏ nhất.
fn details(p: Plane, levels: usize) -> Vec<Plane> {
    let mut out = vec![p];
    for i in 0..levels {
        let s = down(&out[i]);
        let u = up(&s, out[i].w, out[i].h);
        each(&mut out[i], &u, |a, b| *a -= b);
        out.push(s);
    }
    out
}

fn collapse(mut t: Vec<Plane>) -> Plane {
    let mut p = t.pop().unwrap();
    while let Some(mut d) = t.pop() {
        let u = up(&p, d.w, d.h);
        each(&mut d, &u, |a, b| *a += b);
        p = d;
    }
    p
}

// ------------------------------------------------------------ HDR
fn level_at(g: &Plane, part: f64) -> f32 {
    percentile(&mut g.v.iter().step_by((g.v.len() / 200_000).max(1)).copied().collect::<Vec<_>>(), part)
}

/// Bản đồ sáng / tối so với mức `part` phần trăm của ảnh, và những điểm quá gần mức đó nên không tin được.
fn halves(g: &Plane, part: f64) -> Vec<(bool, bool)> {
    let mid = level_at(g, part);
    g.v.iter().map(|v| (*v > mid, (v - mid).abs() > 4.0 / 255.0)).collect()
}

/// Độ lệch (dx, dy) để b nằm đúng lên a, dù hai tấm sáng tối khác nhau.
fn offset(a: &Plane, b: &Plane) -> (isize, isize) {
    // tấm quá sáng hay quá tối thì mức giữa nằm trong vùng đã cháy, đã bệt: lấy mức khác
    let part = [50.0, 17.0, 83.0].into_iter().find(|p| [a, b].iter().all(|g| (0.05..0.92).contains(&level_at(g, *p)))).unwrap_or(50.0);
    let (mut ta, mut tb) = (vec![a.clone()], vec![b.clone()]);
    while ta.len() < 6 && ta[ta.len() - 1].w.min(ta[ta.len() - 1].h) > 64 {
        for t in [&mut ta, &mut tb] { let p = &t[t.len() - 1]; let s = p.area(p.w / 2, p.h / 2); t.push(s) }
    }
    let (mut dx, mut dy) = (0isize, 0isize);
    for (a, b) in ta.iter().zip(&tb).rev() {
        (dx, dy) = (dx * 2, dy * 2);
        let (w, h, ma, mb) = (a.w as isize, a.h as isize, halves(a, part), halves(b, part));
        // phần điểm khác nhau trong chỗ hai tấm chồng lên nhau, tính theo phần triệu
        let miss = |x: isize, y: isize| -> usize {
            let n: usize = (0..h).into_par_iter().map(|r| {
                let s = r + y;
                if s < 0 || s >= h { return 0 }
                (0.max(-x)..w.min(w - x)).filter(|c| { let (p, q) = (ma[(r * w + c) as usize], mb[(s * w + c + x) as usize]); p.0 != q.0 && p.1 && q.1 }).count()
            }).sum();
            n * 1_000_000 / ((w - x.abs()) * (h - y.abs())).max(1) as usize
        };
        let best = (-1..=1).flat_map(|j| (-1..=1).map(move |i| (i, j))).map(|(i, j)| (miss(dx + i, dy + j), i.abs() + j.abs(), dx + i, dy + j)).min().unwrap();
        (dx, dy) = (best.2, best.3);
    }
    (dx, dy)
}

/// Gộp các tấm cùng khung hình, khác phơi sáng. ghost: khử bóng ma, 0 tắt, 1 nhẹ, 2 vừa, 3 mạnh.
pub fn hdr(mut all: Vec<Plane>, align: bool, ghost: u8) -> Res<Plane> {
    if all.len() < 2 { return Err("HDR cần ít nhất 2 ảnh khác độ phơi sáng".into()) }
    let (w, h) = (all.iter().map(|p| p.w).min().unwrap(), all.iter().map(|p| p.h).min().unwrap());
    if all.iter().any(|p| p.w.abs_diff(w) * 20 > w || p.h.abs_diff(h) * 20 > h) { return Err("Các ảnh không cùng cỡ: HDR cần các tấm chụp cùng một khung hình".into()) }
    all.iter_mut().filter(|p| (p.w, p.h) != (w, h)).for_each(|p| *p = p.cut(0, 0, w, h));
    if align {
        let g: Vec<Plane> = all.iter().map(|p| p.gray()).collect();
        let mid = g.len() / 2;
        let at: Vec<(isize, isize)> = g.iter().enumerate().map(|(i, p)| if i == mid { (0, 0) } else { offset(&g[mid], p) }).collect();
        // phần mà tấm nào cũng có
        let side = |k: fn(&(isize, isize)) -> isize| (at.iter().map(|d| (-k(d)).max(0)).max().unwrap(), at.iter().map(|d| k(d).max(0)).max().unwrap());
        let ((l, r), (t, b)) = (side(|d| d.0), side(|d| d.1));
        let (nw, nh) = (w as isize - l - r, h as isize - t - b);
        if nw * 10 > w as isize * 8 && nh * 10 > h as isize * 8 {
            all.iter_mut().zip(&at).for_each(|(p, (dx, dy))| { let (x, y) = ((l + dx) as usize, (t + dy) as usize); *p = p.cut(x, y, x + nw as usize, y + nh as usize) });
        }
    }
    let (w, h) = (all[0].w, all[0].h);
    // mỗi điểm: tấm nào có nét, có màu ở đó thì góp nhiều hơn
    let mut weights: Vec<Plane> = all.iter().map(|p| {
        let g = p.gray();
        Plane::new(w, h, 1, (0..w * h).into_par_iter().map(|i| {
            let (x, y) = ((i % w) as isize, (i / w) as isize);
            let at = |dx: isize, dy: isize| g.v[mirror(y + dy, h) * w + mirror(x + dx, w)];
            let edge = (at(-1, 0) + at(1, 0) + at(0, -1) + at(0, 1) - 4.0 * at(0, 0)).abs();
            let q = &p.v[i * 3..][..3];
            let m = (q[0] + q[1] + q[2]) / 3.0;
            edge * ((q[0] - m).powi(2) + (q[1] - m).powi(2) + (q[2] - m).powi(2)).sqrt() + 1e-12
        }).collect())
    }).collect();
    let mut sum = Plane::new(w, h, 1, vec![0f32; w * h]);
    weights.iter().for_each(|p| each(&mut sum, p, |a, b| *a += b));
    weights.iter_mut().for_each(|p| each(p, &sum, |a, b| *a /= b));
    drop(sum);
    let levels = (w.min(h) as f32).log2() as usize - 1;
    let mut total: Option<Vec<Plane>> = None;
    for (p, mut g) in all.iter().zip(weights) {
        let mut d = details(p.clone(), levels);
        for (i, d) in d.iter_mut().enumerate() {
            if i > 0 { g = down(&g) }
            d.v.par_chunks_exact_mut(3).zip(&g.v).with_min_len(1 << 13).for_each(|(q, k)| q.iter_mut().for_each(|v| *v *= k));
        }
        match &mut total { Some(t) => t.iter_mut().zip(&d).for_each(|(t, d)| each(t, d, |a, b| *a += b)), None => total = Some(d) }
    }
    let mut out = collapse(total.unwrap());
    out.v.par_iter_mut().for_each(|v| *v = v.max(0.0));
    if ghost > 0 { still(&all, &mut out, [0.10, 0.07, 0.045][ghost.min(3) as usize - 1]) }
    // kéo dải sáng về 0..1
    let mut some: Vec<f32> = out.v.iter().step_by((out.v.len() / 900_000).max(1) | 1).copied().collect();
    let (lo, hi) = (percentile(&mut some, 0.05), percentile(&mut some, 99.95));
    out.v.par_iter_mut().for_each(|v| *v = ((*v - lo) / (hi - lo).max(1e-4)).clamp(0.0, 1.0));
    Ok(out)
}

/// Vùng có vật chuyển động (các tấm lệch nhau nhiều sau khi bù sáng) lấy từ tấm phơi sáng giữa.
fn still(all: &[Plane], out: &mut Plane, least: f32) {
    let mean = |v: &[f32]| v.par_iter().map(|v| *v as f64).sum::<f64>() as f32 / v.len() as f32;
    let mut order: Vec<usize> = (0..all.len()).collect();
    let light: Vec<f32> = all.iter().map(|p| mean(&p.v)).collect();
    order.sort_by(|a, b| light[*a].total_cmp(&light[*b]));
    let ref_ = &all[order[order.len() / 2]];
    let g = ref_.gray();
    let m = mean(&g.v);
    let mut off = Plane::new(g.w, g.h, 1, vec![0f32; g.v.len()]);
    for p in all {
        let mut q = p.gray();
        let k = m / mean(&q.v).max(1e-4);
        each(&mut q, &g, |a, b| *a = *a * k - b);
        each(&mut off, &q.blur(3.0), |a, b| *a = a.max(b.abs()));
    }
    off.v.iter_mut().for_each(|v| *v = (*v > least) as u8 as f32);
    let moved = off.haze(6.0);
    let mid = |p: &Plane| percentile(&mut p.v.iter().step_by((p.v.len() / 300_000).max(1) | 1).copied().collect::<Vec<_>>(), 50.0);
    let k = mid(out) / mid(ref_).max(1e-4);
    out.v.par_chunks_exact_mut(3).zip(ref_.v.par_chunks_exact(3)).zip(&moved.v).for_each(|((o, r), m)| (0..3).for_each(|c| o[c] = o[c] * (1.0 - m) + r[c] * k * m));
}

/// Chia ảnh (theo thứ tự chụp) thành các bộ bracket. bias: bù sáng của từng ảnh; each: số tấm mỗi bộ, 0 là tự đoán theo bù sáng lặp lại.
pub fn sets(bias: &[Option<f32>], mut each: usize) -> Res<usize> {
    let n = bias.len();
    if each == 0 && bias.iter().all(|b| b.is_some()) {
        each = (2..=n.min(9)).find(|k| n % k == 0 && (0..*k).all(|i| (0..i).all(|j| bias[i] != bias[j])) && (0..n).all(|i| bias[i] == bias[i % k])).unwrap_or(0);
    }
    if each == 0 || n % each > 0 { return Err("Không đoán được số tấm mỗi bộ bracket: hãy chọn số tấm mỗi bộ".into()) }
    Ok(each)
}

// ------------------------------------------------------------ điểm mốc
type P2 = [f64; 2];
type M3 = [[f64; 3]; 3];

/// Một điểm mốc: chỗ trên ảnh nhỏ, tính từ tâm ảnh; 64 số tả vùng quanh nó, đã xoay theo hướng cạnh.
struct Spot {
    at: P2,
    tell: [f32; 64],
}

fn spots(p: &Plane) -> Vec<Spot> {
    let mut out = vec![];
    for k in [1.0f64, 1.5, 2.25] {
        let g = if k > 1.0 { p.area((p.w as f64 / k) as usize, (p.h as f64 / k) as usize) } else { p.clone() };
        let (w, h) = (g.w, g.h);
        if w.min(h) < 80 { break }
        let (dx, dy) = g.blur(1.0).slopes();
        let mix = |a: &Plane, b: &Plane| Plane::new(w, h, 1, a.v.iter().zip(&b.v).map(|(a, b)| a * b).collect()).blur(1.5);
        let (xx, xy, yy) = (mix(&dx, &dx), mix(&dx, &dy), mix(&dy, &dy));
        let hot: Vec<f32> = (0..w * h).map(|i| (xx.v[i] * yy.v[i] - xy.v[i] * xy.v[i]) / (xx.v[i] + yy.v[i] + 1e-9)).collect();
        let (soft, (tx, ty)) = (g.blur(2.0), g.blur(4.5).slopes());
        let edge = 27;
        // chia ô để điểm mốc trải khắp ảnh
        let mut cells: Vec<Vec<(f32, usize)>> = vec![vec![]; 100];
        for y in edge..h - edge {
            for x in edge..w - edge {
                let i = y * w + x;
                if hot[i] > 1e-6 && (-2isize..=2).all(|b| (-2isize..=2).all(|a| hot[(i as isize + b * w as isize + a) as usize] <= hot[i])) { cells[y * 10 / h * 10 + x * 10 / w].push((hot[i], i)) }
            }
        }
        for c in &mut cells {
            c.sort_by(|a, b| b.0.total_cmp(&a.0));
            for (_, i) in c.iter().take((9.0 / k) as usize) {
                let (x, y) = ((i % w) as f32, (i / w) as f32);
                let (sin, cos) = ty.v[*i].atan2(tx.v[*i]).sin_cos();
                let mut t: [f32; 64] = std::array::from_fn(|j| {
                    let (u, v) = (((j % 8) as f32 - 3.5) * 5.0, ((j / 8) as f32 - 3.5) * 5.0);
                    let (px, py) = ((x + u * cos - v * sin).clamp(0.0, w as f32 - 1.0), (y + u * sin + v * cos).clamp(0.0, h as f32 - 1.0));
                    soft.v[py as usize * w + px as usize]
                });
                let m = t.iter().sum::<f32>() / 64.0;
                let s = t.iter().map(|v| (v - m).powi(2)).sum::<f32>().sqrt();
                if s < 0.05 { continue }
                t.iter_mut().for_each(|v| *v = (*v - m) / s);
                out.push(Spot { at: [(x as f64 + 0.5) * p.w as f64 / w as f64 - p.w as f64 / 2.0, (y as f64 + 0.5) * p.h as f64 / h as f64 - p.h as f64 / 2.0], tell: t });
            }
        }
    }
    out
}

/// Các cặp điểm mốc giống nhau rõ ràng của hai ảnh.
fn pairs(a: &[Spot], b: &[Spot]) -> Vec<(P2, P2)> {
    let best = |a: &[Spot], b: &[Spot]| -> Vec<Option<usize>> {
        a.par_iter().map(|p| {
            let (mut top, mut next, mut at) = (-1f32, -1f32, 0);
            for (i, q) in b.iter().enumerate() {
                let s: f32 = p.tell.iter().zip(&q.tell).map(|(a, b)| a * b).sum();
                if s > top { (next, top, at) = (top, s, i) } else if s > next { next = s }
            }
            ((1.0 - top) < 0.7 * (1.0 - next)).then_some(at)
        }).collect()
    };
    let (ab, ba) = rayon::join(|| best(a, b), || best(b, a));
    ab.iter().enumerate().filter_map(|(i, j)| j.filter(|j| ba[*j] == Some(i)).map(|j| (a[i].at, b[j].at))).collect()
}

// ------------------------------------------------------------ hình học
fn mul(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| (0..3).map(|k| a[i][k] * b[k][j]).sum()))
}
fn turn(a: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| a[j][i]))
}
fn on(m: &M3, v: [f64; 3]) -> [f64; 3] {
    std::array::from_fn(|i| (0..3).map(|k| m[i][k] * v[k]).sum())
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn unit(v: [f64; 3]) -> [f64; 3] {
    let n = v.iter().map(|v| v * v).sum::<f64>().sqrt().max(1e-12);
    v.map(|v| v / n)
}
fn det(m: &M3) -> f64 {
    (0..3).map(|i| m[0][i] * cross(m[1], m[2])[i]).sum()
}
fn inverse(m: &M3) -> M3 {
    let d = det(m);
    let c = [cross(m[1], m[2]), cross(m[2], m[0]), cross(m[0], m[1])];
    std::array::from_fn(|i| std::array::from_fn(|j| c[j][i] / d))
}
/// Ma trận xoay gần m nhất.
fn upright(m: &M3) -> M3 {
    let k = det(m).abs().cbrt() * det(m).signum();
    let mut r = m.map(|r| r.map(|v| v / k));
    for _ in 0..20 {
        let t = turn(&inverse(&r));
        r = std::array::from_fn(|i| std::array::from_fn(|j| (r[i][j] + t[i][j]) / 2.0));
    }
    r
}
/// Phép xoay quanh trục v một góc |v|.
fn twist(v: [f64; 3]) -> M3 {
    let a = v.iter().map(|v| v * v).sum::<f64>().sqrt();
    let (s, c) = if a > 1e-9 { (a.sin() / a, (1.0 - a.cos()) / (a * a)) } else { (1.0, 0.5) };
    let k = [[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]];
    let kk = mul(&k, &k);
    std::array::from_fn(|i| std::array::from_fn(|j| (i == j) as u8 as f64 + s * k[i][j] + c * kk[i][j]))
}

fn at(h: &M3, p: P2) -> P2 {
    let q = on(h, [p[0], p[1], 1.0]);
    [q[0] / q[2], q[1] / q[2]]
}

/// Phép chiếu đưa các điểm trước tới các điểm sau, bình phương tối thiểu.
fn fit(p: &[(P2, P2)]) -> M3 {
    let s = 1.0 / p.iter().map(|(a, _)| a[0].abs() + a[1].abs()).fold(1.0, f64::max); // cho các số cùng cỡ
    let (mut a, mut b) = (vec![0.0; 64], vec![[0.0]; 8]);
    for (p, q) in p {
        let ([x, y], [u, v]) = (p.map(|v| v * s), q.map(|v| v * s));
        for (row, t) in [([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y], u), ([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y], v)] {
            for i in 0..8 { for j in 0..8 { a[i * 8 + j] += row[i] * row[j] } b[i][0] += row[i] * t }
        }
    }
    (0..8).for_each(|i| a[i * 9] += 1e-12);
    let h = solve(a, 8, b);
    [[h[0][0], h[1][0], h[2][0] / s], [h[3][0], h[4][0], h[5][0] / s], [h[6][0] * s, h[7][0] * s, 1.0]]
}

/// Phép chiếu mà nhiều cặp điểm đồng ý nhất, và các cặp đó.
fn agree(p: &[(P2, P2)]) -> Option<(M3, Vec<(P2, P2)>)> {
    if p.len() < 8 { return None }
    let ok = |h: &M3, (a, b): &(P2, P2)| { let q = at(h, *a); (q[0] - b[0]).hypot(q[1] - b[1]) < 3.0 };
    let mut seed = 0x9E37_79B9_7F4A_7C15u64;
    let mut next = |n: usize| { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; (seed % n as u64) as usize };
    let tries: Vec<[usize; 4]> = (0..1500).map(|_| std::array::from_fn(|_| next(p.len()))).filter(|t: &[usize; 4]| (0..4).all(|i| (0..i).all(|j| t[i] != t[j]))).collect();
    let best = tries.par_iter().map(|t| { let h = fit(&t.map(|i| p[i])); (p.iter().filter(|q| ok(&h, q)).count(), h) }).max_by_key(|t| t.0)?;
    let mut h = best.1;
    let mut good = vec![];
    for _ in 0..4 {
        good = p.iter().filter(|q| ok(&h, q)).copied().collect::<Vec<_>>();
        if good.len() < 8 { return None }
        h = fit(&good);
    }
    // ngẫu nhiên thì không có ngần này cặp cùng khớp
    (good.len() as f64 > 8.0 + 0.3 * p.len() as f64).then_some((h, good))
}

/// Tiêu cự (điểm ảnh) suy từ phép chiếu giữa hai tấm chụp cùng một chỗ đứng.
fn focal(h: &M3) -> Option<f64> {
    let [[a, b, c], [d, e, f], [g, i, _]] = *h;
    let pick = |v1: f64, v2: f64, d1: f64, d2: f64| { let (hi, lo) = if v1 < v2 { (v2, v1) } else { (v1, v2) }; if hi > 0.0 && lo > 0.0 { Some(if d1.abs() > d2.abs() { v1 } else { v2 }.sqrt()) } else if hi > 0.0 { Some(hi.sqrt()) } else { None } };
    let (d1, d2) = (g * i, (i - g) * (i + g));
    let f1 = pick(-(a * b + d * e) / d1, (a * a + d * d - b * b - e * e) / d2, d1, d2)?;
    let (d1, d2) = (a * d + b * e, a * a + b * b - d * d - e * e);
    let f0 = pick(-c * f / d1, (f * f - c * c) / d2, d1, d2)?;
    let v = (f0 * f1).sqrt();
    v.is_finite().then_some(v)
}

struct Link {
    i: usize,
    j: usize,
    h: M3,
    good: Vec<(P2, P2)>,
}

/// Hướng máy của từng tấm (thế giới -> máy) và tiêu cự chung, chỉnh cho mọi cặp điểm khớp nhất.
fn cameras(n: usize, links: &[Link], long: f64) -> (Vec<M3>, f64) {
    let mut all: Vec<f64> = links.iter().filter_map(|l| focal(&l.h)).collect();
    all.sort_by(f64::total_cmp);
    let mut f = if all.is_empty() { long * 1.4 } else { all[all.len() / 2] }.clamp(long * 0.4, long * 12.0);
    // đi từ tấm nối với nhiều tấm nhất, theo mối nối chắc nhất
    let mut m: Vec<Option<M3>> = vec![None; n];
    let hub = (0..n).max_by_key(|k| links.iter().filter(|l| l.i == *k || l.j == *k).map(|l| l.good.len()).sum::<usize>()).unwrap();
    m[hub] = Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]);
    while let Some(l) = links.iter().filter(|l| m[l.i].is_some() != m[l.j].is_some()).max_by_key(|l| l.good.len()) {
        let k = |f: f64| [[f, 0.0, 0.0], [0.0, f, 0.0], [0.0, 0.0, 1.0]];
        let r = upright(&mul(&k(1.0 / f), &mul(&l.h, &k(f)))); // từ máy i sang máy j
        if let Some(a) = m[l.i] { m[l.j] = Some(mul(&r, &a)) } else { m[l.i] = Some(mul(&turn(&r), &m[l.j].unwrap())) }
    }
    let mut back: Vec<M3> = m.into_iter().map(|m| turn(&m.unwrap_or([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]))).collect(); // máy -> thế giới
    let d = 3 * n + 1;
    let ray = |p: P2, f: f64| unit([p[0], p[1], f]);
    let off = |back: &[M3], f: f64| -> f64 { links.iter().flat_map(|l| l.good.iter().map(move |g| (l, g))).map(|(l, (p, q))| { let (a, b) = (on(&back[l.i], ray(*p, f)), on(&back[l.j], ray(*q, f))); let e = f * (0..3).map(|c| (a[c] - b[c]).powi(2)).sum::<f64>().sqrt(); if e < 2.0 { e * e } else { 4.0 * e - 4.0 } }).sum() };
    let (mut now, mut calm) = (off(&back, f), 1e-3);
    for _ in 0..40 {
        let (mut a, mut b) = (vec![0.0; d * d], vec![[0.0]; d]);
        for l in links {
            for (p, q) in &l.good {
                let (u, v) = (on(&back[l.i], ray(*p, f)), on(&back[l.j], ray(*q, f)));
                let (u2, v2) = (on(&back[l.i], ray(*p, f * 1.001)), on(&back[l.j], ray(*q, f * 1.001)));
                let e: [f64; 3] = std::array::from_fn(|c| f * (u[c] - v[c]));
                let size = e.iter().map(|v| v * v).sum::<f64>().sqrt();
                let w = if size < 2.0 { 1.0 } else { 2.0 / size };
                for c in 0..3 {
                    // xoay thêm δ: tia u thành u + δ x u
                    let spin = |v: [f64; 3]| cross(v, std::array::from_fn(|k| (k == c) as u8 as f64)).map(|x| x * f);
                    let (gu, gv, gf) = (spin(u), spin(v), ((u2[c] - v2[c]) * 1.001 - (u[c] - v[c])) / 0.001 * f);
                    let mut g: [(usize, f64); 7] = [(0, 0.0); 7];
                    for k in 0..3 { g[k] = (l.i * 3 + k, gu[k]); g[3 + k] = (l.j * 3 + k, -gv[k]) }
                    g[6] = (d - 1, gf); // theo log của tiêu cự
                    for (i, x) in g { for (j, y) in g { a[i * d + j] += w * x * y } b[i][0] -= w * x * e[c] }
                }
            }
        }
        for i in 0..d { let k = a[i * d + i]; a[i * d + i] += k * calm + 1e-6 }
        for k in 0..3 { let i = hub * 3 + k; a[i * d + i] += 1e12 } // tấm giữa đứng yên
        let s = solve(a, d, b);
        let new: Vec<M3> = back.iter().enumerate().map(|(i, m)| mul(&twist([s[i * 3][0], s[i * 3 + 1][0], s[i * 3 + 2][0]]), m)).collect();
        let nf = f * s[d - 1][0].clamp(-0.2, 0.2).exp();
        let cost = off(&new, nf);
        if cost < now {
            let done = (now - cost) < 1e-7 * now;
            (back, f, now, calm) = (new, nf, cost, calm * 0.3);
            if done { break }
        } else {
            calm *= 8.0;
            if calm > 1e6 { break }
        }
    }
    (back.iter().map(turn).collect(), f)
}

/// Xoay cả thế giới cho đường chân trời nằm ngang: trục ngang của mọi máy nằm gần cùng một mặt phẳng.
fn level(m: &mut [M3]) {
    let side: Vec<[f64; 3]> = m.iter().map(|m| m[0]).collect();
    let mut c: M3 = std::array::from_fn(|i| std::array::from_fn(|j| side.iter().map(|s| s[i] * s[j]).sum()));
    // trị riêng của ma trận đối xứng (Jacobi)
    let mut v: M3 = std::array::from_fn(|i| std::array::from_fn(|j| (i == j) as u8 as f64));
    for _ in 0..30 {
        for (p, q) in [(0, 1), (0, 2), (1, 2)] {
            if c[p][q].abs() < 1e-14 { continue }
            let t = 0.5 * (2.0 * c[p][q]).atan2(c[q][q] - c[p][p]);
            let mut r: M3 = std::array::from_fn(|i| std::array::from_fn(|j| (i == j) as u8 as f64));
            (r[p][p], r[q][q], r[p][q], r[q][p]) = (t.cos(), t.cos(), t.sin(), -t.sin());
            c = mul(&turn(&r), &mul(&c, &r));
            v = mul(&v, &r);
        }
    }
    let mut order = [0, 1, 2];
    order.sort_by(|a, b| c[*a][*a].total_cmp(&c[*b][*b]));
    if c[order[1]][order[1]] < 1e-3 * m.len() as f64 { return } // chụp theo chiều dọc: không biết phương ngang
    let mut y = [0, 1, 2].map(|i| v[i][order[0]]);
    if m.iter().map(|m| (0..3).map(|k| m[1][k] * y[k]).sum::<f64>()).sum::<f64>() < 0.0 { y = y.map(|v| -v) }
    let ahead: [f64; 3] = std::array::from_fn(|k| m.iter().map(|m| m[2][k]).sum());
    let x = unit(cross(y, ahead));
    let world = [x, y, cross(x, y)];
    m.iter_mut().for_each(|m| *m = mul(m, &turn(&world)));
}

// ------------------------------------------------------------ ghép
/// Chỗ lấy màu trên ảnh gốc (tính từ tâm) cho một điểm của ảnh ghép.
type Look = Box<dyn Fn(f64, f64) -> Option<P2> + Sync>;

const BANDS: usize = 5;

/// Ghép các ảnh chồng lên nhau. flat: chiếu phẳng (ảnh tài liệu, bảng, tường), không thì chiếu cầu. most: số điểm ảnh nhiều nhất của kết quả.
/// crop: cắt bỏ viền trống.
pub fn panorama(all: &[Plane], flat: bool, crop: bool, most: usize) -> Res<Plane> {
    let n = all.len();
    if n < 2 { return Err("Panorama cần ít nhất 2 ảnh chồng lấp nhau".into()) }
    let k = |p: &Plane| ((600_000.0 / (p.w * p.h) as f64).sqrt()).min(1.0);
    let small: Vec<Plane> = all.par_iter().map(|p| { let k = k(p); p.area((p.w as f64 * k) as usize, (p.h as f64 * k) as usize) }).collect();
    let marks: Vec<Vec<Spot>> = small.iter().map(|p| spots(&p.gray())).collect();
    let mut links: Vec<Link> = (0..n).flat_map(|i| (i + 1..n).map(move |j| (i, j))).collect::<Vec<_>>().into_par_iter().filter_map(|(i, j)| agree(&pairs(&marks[i], &marks[j])).map(|(h, good)| Link { i, j, h, good })).collect();
    // nhóm ảnh nối được với nhau lớn nhất
    let mut home: Vec<usize> = (0..n).collect();
    for l in &links { let (a, b) = (home[l.i], home[l.j]); home.iter_mut().filter(|h| **h == a).for_each(|h| *h = b) }
    let top = *home.iter().max_by_key(|h| home.iter().filter(|o| o == h).count()).unwrap();
    let used: Vec<usize> = (0..n).filter(|i| home[*i] == top).collect();
    if used.len() < 2 { return Err("Không tìm đủ điểm chung giữa các ảnh: các tấm cần chồng lấp nhau khoảng 30 %".into()) }
    links.retain(|l| home[l.i] == top);
    links.iter_mut().for_each(|l| (l.i, l.j) = (used.iter().position(|u| *u == l.i).unwrap(), used.iter().position(|u| *u == l.j).unwrap()));
    let ratio: Vec<f64> = used.iter().map(|i| all[*i].w as f64 / small[*i].w as f64).collect();
    let size: Vec<P2> = used.iter().map(|i| [small[*i].w as f64, small[*i].h as f64]).collect();
    // looks: điểm của ảnh ghép (đơn vị điểm của ảnh nhỏ) -> chỗ trên ảnh nhỏ; ahead: ngược lại
    let (looks, ahead): (Vec<Look>, Vec<Look>) = if flat {
        let hub = (0..used.len()).max_by_key(|k| links.iter().filter(|l| l.i == *k || l.j == *k).map(|l| l.good.len()).sum::<usize>()).unwrap();
        let mut to: Vec<Option<M3>> = vec![None; used.len()]; // ảnh -> tấm giữa
        to[hub] = Some([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]);
        while let Some(l) = links.iter().filter(|l| to[l.i].is_some() != to[l.j].is_some()).max_by_key(|l| l.good.len()) {
            if let Some(m) = to[l.j] { to[l.i] = Some(mul(&m, &l.h)) } else { to[l.j] = Some(mul(&to[l.i].unwrap(), &inverse(&l.h))) }
        }
        to.into_iter().map(|m| { let (m, b) = (m.unwrap(), inverse(&m.unwrap())); let go = |m: M3| -> Look { Box::new(move |x, y| { let q = on(&m, [x, y, 1.0]); (q[2] > 1e-6).then(|| [q[0] / q[2], q[1] / q[2]]) }) }; (go(b), go(m)) }).unzip()
    } else {
        let (mut m, f) = cameras(used.len(), &links, size[0][0].max(size[0][1]));
        level(&mut m);
        m.into_iter().map(|m| {
            let b = turn(&m);
            let look: Look = Box::new(move |x, y| { let ((sx, cx), (sy, cy)) = ((x / f).sin_cos(), (y / f).sin_cos()); let q = on(&m, [sx * cy, sy, cx * cy]); (q[2] > 0.05).then(|| [f * q[0] / q[2], f * q[1] / q[2]]) });
            let ahead: Look = Box::new(move |x, y| { let q = unit(on(&b, [x, y, f])); Some([f * q[0].atan2(q[2]), f * q[1].clamp(-1.0, 1.0).asin()]) });
            (look, ahead)
        }).unzip()
    };
    // khung của từng ảnh trên ảnh ghép
    let boxes: Vec<[f64; 4]> = ahead.iter().zip(&size).map(|(f, [w, h])| {
        (0..=40).flat_map(|i| { let t = i as f64 / 40.0 - 0.5; [[t * w, -h / 2.0], [t * w, h / 2.0], [-w / 2.0, t * h], [w / 2.0, t * h]] }).filter_map(|[x, y]| f(x, y)).fold([f64::MAX, f64::MAX, f64::MIN, f64::MIN], |b, [x, y]| [b[0].min(x), b[1].min(y), b[2].max(x), b[3].max(y)])
    }).collect();
    let all_box = boxes.iter().fold([f64::MAX, f64::MAX, f64::MIN, f64::MIN], |b, o| [b[0].min(o[0]), b[1].min(o[1]), b[2].max(o[2]), b[3].max(o[3])]);
    let (bw, bh) = (all_box[2] - all_box[0], all_box[3] - all_box[1]);
    let long = size.iter().map(|s| s[0].max(s[1])).fold(0.0, f64::max);
    if bw > long * 40.0 || bh > long * 40.0 || !(bw * bh).is_finite() { return Err("Không ước lượng được vị trí máy giữa các tấm".into()) }
    let scale = ratio.iter().copied().fold(f64::MAX, f64::min).min((most as f64 / (bw * bh)).sqrt());
    let step = 1 << BANDS;
    let round = |v: f64| (v.ceil() as usize).next_multiple_of(step);
    let (w, h) = (round(bw * scale), round(bh * scale));
    // chỗ của điểm ảnh ghép (x, y) trên ảnh gốc thứ i, và cách mép bao xa (âm: ngoài ảnh)
    let find = |i: usize, x: f64, y: f64| -> Option<(P2, f64)> {
        let p = looks[i]((x + 0.5) / scale + all_box[0], (y + 0.5) / scale + all_box[1])?;
        let s = size[i];
        Some(([p[0] + s[0] / 2.0, p[1] + s[1] / 2.0], (s[0] / 2.0 - p[0].abs()).min(s[1] / 2.0 - p[1].abs()) / s[0].min(s[1])))
    };
    let gain = gains(&used.iter().map(|i| &small[*i]).collect::<Vec<_>>(), w, h, &find);
    // mỗi điểm thuộc về tấm mà nó nằm xa mép nhất
    let owner: Vec<u8> = (0..w * h).into_par_iter().with_min_len(4096).map(|i| {
        let (x, y) = ((i % w) as f64, (i / w) as f64);
        (0..used.len()).filter_map(|k| find(k, x, y).filter(|f| f.1 > 0.0).map(|f| (f.1, k as u8))).max_by(|a, b| a.0.total_cmp(&b.0)).map_or(255, |b| b.1)
    }).collect();
    let mut sum: Vec<Plane> = vec![];
    let mut wide: Vec<Plane> = vec![];
    for l in 0..=BANDS { let (a, b) = (w >> l, h >> l); sum.push(Plane::new(a, b, 3, vec![0f32; a * b * 3])); wide.push(Plane::new(a, b, 1, vec![0f32; a * b])) }
    for (k, i) in used.iter().enumerate() {
        let b = boxes[k];
        let lo = |v: f64, from: f64| (((v - from) * scale) as isize - step as isize).max(0) as usize / step * step;
        let hi = |v: f64, from: f64, n: usize| ((((v - from) * scale) as usize) + step).next_multiple_of(step).min(n);
        let (x0, y0, x1, y1) = (lo(b[0], all_box[0]), lo(b[1], all_box[1]), hi(b[2], all_box[0], w), hi(b[3], all_box[1], h));
        let (rw, rh) = (x1 - x0, y1 - y0);
        let (src, r) = (&all[*i], ratio[k]);
        let mut p = Plane::new(rw, rh, 3, vec![0f32; rw * rh * 3]);
        let mut m = Plane::new(rw, rh, 1, vec![0f32; rw * rh]);
        p.v.par_chunks_exact_mut(rw * 3).zip(m.v.par_chunks_exact_mut(rw)).enumerate().for_each(|(y, (row, own))| {
            for x in 0..rw {
                own[x] = (owner[(y0 + y) * w + x0 + x] == k as u8) as u8 as f32;
                let Some((q, far)) = find(k, (x0 + x) as f64, (y0 + y) as f64) else { continue };
                if far < -0.3 { continue }
                let (sx, sy) = ((q[0] * r - 0.5).clamp(0.0, src.w as f64 - 1.0) as f32, (q[1] * r - 0.5).clamp(0.0, src.h as f64 - 1.0) as f32);
                let (ix, iy) = (sx as usize, sy as usize);
                let (jx, jy, fx, fy) = ((ix + 1).min(src.w - 1), (iy + 1).min(src.h - 1), sx.fract(), sy.fract());
                for c in 0..3 {
                    let v = |x: usize, y: usize| src.v[(y * src.w + x) * 3 + c];
                    let (a, b) = (v(ix, iy) + (v(jx, iy) - v(ix, iy)) * fx, v(ix, jy) + (v(jx, jy) - v(ix, jy)) * fx);
                    row[x * 3 + c] = (a + (b - a) * fy) * gain[k];
                }
            }
        });
        let d = details(p, BANDS);
        for (l, d) in d.iter().enumerate() {
            if l > 0 { m = down(&m) }
            let (ox, oy, gw) = (x0 >> l, y0 >> l, w >> l);
            for y in 0..d.h {
                let (s, o) = (&mut sum[l].v[((oy + y) * gw + ox) * 3..][..d.w * 3], &mut wide[l].v[(oy + y) * gw + ox..][..d.w]);
                for x in 0..d.w { let k = m.v[y * d.w + x]; o[x] += k; (0..3).for_each(|c| s[x * 3 + c] += d.v[(y * d.w + x) * 3 + c] * k) }
            }
        }
    }
    sum.iter_mut().zip(&wide).for_each(|(s, o)| s.v.par_chunks_exact_mut(3).zip(&o.v).for_each(|(q, k)| q.iter_mut().for_each(|v| *v /= k.max(1e-5))));
    let mut out = collapse(sum);
    out.v.par_chunks_exact_mut(3).zip(&owner).for_each(|(q, o)| q.iter_mut().for_each(|v| *v = if *o == 255 { 0.0 } else { v.clamp(0.0, 1.0) }));
    let [x0, y0, x1, y1] = if crop { full(&owner, w, h) } else { bounds(&owner, w, h) };
    Ok(out.cut(x0, y0, x1, y1))
}

/// Mức bù sáng của từng tấm, để chỗ chồng nhau sáng như nhau (Brown và Lowe).
fn gains(small: &[&Plane], w: usize, h: usize, find: &(dyn Fn(usize, f64, f64) -> Option<(P2, f64)> + Sync)) -> Vec<f32> {
    let n = small.len();
    let step = (w.max(h) / 300).max(1);
    let (mut count, mut light) = (vec![0f64; n * n], vec![0f64; n * n]);
    for y in (0..h).step_by(step) {
        for x in (0..w).step_by(step) {
            let here: Vec<(usize, f64)> = (0..n).filter_map(|k| find(k, x as f64, y as f64).filter(|f| f.1 > 0.0).map(|(p, _)| { let s = small[k]; let i = (p[1] as usize).min(s.h - 1) * s.w + (p[0] as usize).min(s.w - 1); (k, (0.299 * s.v[i * 3] + 0.587 * s.v[i * 3 + 1] + 0.114 * s.v[i * 3 + 2]) as f64) })).collect();
            for a in &here { for b in &here { if a.0 != b.0 { count[a.0 * n + b.0] += 1.0; light[a.0 * n + b.0] += a.1 } } }
        }
    }
    let (mut a, mut b) = (vec![0.0; n * n], vec![[0.0]; n]);
    let (noise, free) = (1.0 / (0.04f64 * 0.04), 1.0 / (0.1f64 * 0.1));
    for i in 0..n {
        for j in 0..n {
            let c = count[i * n + j];
            if i == j || c == 0.0 { continue }
            let (p, q) = (light[i * n + j] / c, light[j * n + i] / c);
            a[i * n + i] += c * (2.0 * p * p * noise + free);
            a[i * n + j] -= c * 2.0 * p * q * noise;
            b[i][0] += c * free;
        }
        if a[i * n + i] == 0.0 { (a[i * n + i], b[i][0]) = (1.0, 1.0) }
    }
    solve(a, n, b).iter().map(|g| (g[0] as f32).clamp(0.4, 2.5)).collect()
}

fn bounds(o: &[u8], w: usize, h: usize) -> [usize; 4] {
    let mut b = [w, h, 0, 0];
    o.iter().enumerate().filter(|v| *v.1 != 255).for_each(|(i, _)| { let (x, y) = (i % w, i / w); b = [b[0].min(x), b[1].min(y), b[2].max(x + 1), b[3].max(y + 1)] });
    b
}

/// Khung chữ nhật nằm trọn trong vùng có ảnh: thu dần cạnh nào còn nhiều điểm trống nhất.
fn full(o: &[u8], w: usize, h: usize) -> [usize; 4] {
    let whole = bounds(o, w, h);
    let [mut x0, mut y0, mut x1, mut y1] = whole;
    while x1 > x0 + 16 && y1 > y0 + 16 {
        let row = |y: usize| o[y * w + x0..y * w + x1].iter().filter(|v| **v == 255).count() as f64 / (x1 - x0) as f64;
        let col = |x: usize| (y0..y1).filter(|y| o[y * w + x] == 255).count() as f64 / (y1 - y0) as f64;
        let miss = [row(y0), row(y1 - 1), col(x0), col(x1 - 1)];
        let k = (0..4).fold(0, |b, i| if miss[i] > miss[b] { i } else { b });
        if miss[k] <= 0.0 { return [x0, y0, x1, y1] }
        match k { 0 => y0 += 1, 1 => y1 -= 1, 2 => x0 += 1, _ => x1 -= 1 }
    }
    whole
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Màu của cảnh giả ở hướng nhìn (kinh độ, vĩ độ).
    fn world(lon: f64, lat: f64) -> [f32; 3] {
        let n = |x: i64, y: i64, k: i64| { let h = (x * 374_761_393 + y * 668_265_263 + k * 97).wrapping_mul(1_274_126_177); ((h ^ (h >> 16)) & 1023) as f32 / 1023.0 };
        let mut v = 0.0;
        for (s, a) in [(30.0, 0.5), (75.0, 0.35), (160.0, 0.15)] {
            let (x, y) = (lon * s + 500.0, lat * s + 500.0);
            let (ix, iy, fx, fy) = (x as i64, y as i64, x.fract() as f32, y.fract() as f32);
            let q = |i, j| n(ix + i, iy + j, s as i64);
            v += a * ((q(0, 0) * (1.0 - fx) + q(1, 0) * fx) * (1.0 - fy) + (q(0, 1) * (1.0 - fx) + q(1, 1) * fx) * fy);
        }
        [v, v * 0.8 + 0.1, 1.0 - v]
    }

    fn shot(m: &M3, f: f64, w: usize, h: usize, light: f32) -> Plane {
        Plane::new(w, h, 3, (0..w * h).flat_map(|i| { let q = unit(on(m, [(i % w) as f64 + 0.5 - w as f64 / 2.0, (i / w) as f64 + 0.5 - h as f64 / 2.0, f])); world(q[0].atan2(q[2]), q[1].asin()).map(|v| v * light) }).collect())
    }

    #[test]
    fn three_views_become_one() {
        let (w, h, f) = (640, 480, 700.0);
        let all: Vec<Plane> = [(-0.42, 1.0), (0.02, 0.8), (0.40, 0.9)].iter().map(|(a, l)| shot(&twist([0.01, *a, 0.0]), f, w, h, *l)).collect();
        let p = panorama(&all, false, true, 4_000_000).unwrap();
        // ba tấm trải 0,82 rad, mỗi tấm rộng 0,86 rad
        assert!(p.w > 1000 && p.w < 1260 && p.h > 330 && p.h < 480, "{} x {}", p.w, p.h);
        // so với cảnh thật: tìm chỗ khớp nhất rồi xem còn lệch bao nhiêu
        let g = p.gray();
        let real = |sx: f64, sy: f64, k: f64| -> f64 { let (mut e, mut n, mut sa, mut sb) = (vec![], 0.0, 0.0, 0.0); for y in (20..p.h - 20).step_by(11) { for x in (20..p.w - 20).step_by(11) { let c = world((x as f64 - p.w as f64 / 2.0) / (f * k) + sx, (y as f64 - p.h as f64 / 2.0) / (f * k) + sy); let a = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]; e.push((a as f64, g.v[y * p.w + x] as f64)); n += 1.0; sa += a as f64; sb += g.v[y * p.w + x] as f64 } } let (ma, mb) = (sa / n, sb / n); let (ab, aa, bb) = e.iter().fold((0.0, 0.0, 0.0), |s, (a, b)| (s.0 + (a - ma) * (b - mb), s.1 + (a - ma).powi(2), s.2 + (b - mb).powi(2))); ab / (aa * bb).sqrt() };
        let mut best = (-1.0, 0.0, 0.0, 1.0);
        for i in -14..=14 { for j in -14..=14 { let (x, y) = (i as f64 * 0.004, j as f64 * 0.004); let r = real(x, y, 1.0); if r > best.0 { best = (r, x, y, 1.0) } } }
        for d in [0.0015, 0.0007] { for i in -2..=2 { for j in -2..=2 { for k in -3..=3 { let (x, y, k) = (best.1 + i as f64 * d, best.2 + j as f64 * d, best.3 + k as f64 * d * 1.5); let r = real(x, y, k); if r > best.0 { best = (r, x, y, k) } } } } }
        assert!(best.0 > 0.93, "khớp {best:?}");
        assert!(panorama(&[all[0].clone(), shot(&twist([0.0, 2.5, 0.0]), f, w, h, 1.0)], false, true, 4_000_000).is_err(), "hai tấm không liên quan");
    }

    #[test]
    fn brackets_are_fused() {
        let m = twist([0.0, 0.0, 0.0]);
        let scene = shot(&m, 500.0, 400, 300, 1.0);
        let take = |k: f32, dx: usize| { let p = Plane::new(400, 300, 3, scene.v.iter().map(|v| (v * k).min(1.0)).collect()); p.cut(dx, 0, 380 + dx, 300) };
        let out = hdr(vec![take(0.35, 5), take(1.0, 0), take(1.8, 9)], true, 2).unwrap();
        assert!(out.w > 360 && out.w <= 380 && out.h > 290, "{} {}", out.w, out.h);
        // chi tiết ở cả vùng sáng và vùng tối còn nguyên: tương quan cao với cảnh
        assert_eq!(offset(&take(1.0, 0).gray(), &take(1.8, 9).gray()), (-9, 0));
        assert_eq!(sets(&[Some(0.0), Some(-2.0), Some(2.0), Some(0.0), Some(-2.0), Some(2.0)], 0), Ok(3));
        assert!(sets(&[None, Some(1.0)], 0).is_err() && sets(&[None; 6], 2) == Ok(2) && sets(&[None; 5], 2).is_err());
    }
}
