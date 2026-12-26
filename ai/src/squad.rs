//! Mô tả từng người trong một ảnh thể thao để nhận ra cùng một cầu thủ ở các ảnh khác (ces_core::squad gom lại): màu áo, quần, dáng vẻ theo mạng
//! nhận cảnh, và mặt. Cùng cách làm với autoedit/ai/players.py. Chỉ là các dãy số, không gắn tên ai.
use crate::{face, skin::classes, warp, Finder, Judge, Net, Res};
use ces_core::{cull::{person_sharp, Box4}, plane::{lab, Plane}, squad::{Seen, HUES}};

pub const SIDE: usize = 1800;
const TILE: usize = 448;
const NET: usize = 224;
const MOST: usize = 4;
const TALL: f32 = 0.2; // người thấp hơn phần này của chiều cao ảnh: ở xa, bỏ qua
const BACK: usize = 0;
const CLOTH: usize = 4;
/// Mắt, mũi, khoé miệng trên ô 112 x 112.
const FACE_AT: [[f32; 2]; 5] = [[38.29, 51.70], [73.53, 51.50], [56.03, 71.74], [41.55, 92.37], [70.73, 92.20]];

/// Mô hình tả mặt (SFace).
pub struct Marker(Net);

impl Marker {
    pub fn new(d: Vec<u8>) -> Res<Marker> {
        Net::load(d).map(Marker)
    }
}

/// Căn bậc hai của phân bố màu, đã làm mềm theo a, b.
fn hues(px: &[[f32; 3]], weight: impl Fn(usize) -> f32) -> Vec<f32> {
    let mut h = vec![0f32; HUES];
    let mut sum = 1e-3;
    for (i, [l, a, b]) in px.iter().enumerate() {
        let w = weight(i);
        if w <= 0.0 { continue }
        let at = |v: f32| ((v + 80.0) / 160.0 * 16.0).clamp(0.0, 15.0) as usize;
        h[((l / 100.0 * 4.0).clamp(0.0, 3.0) as usize * 16 + at(*a)) * 16 + at(*b)] += w;
        sum += w;
    }
    h.chunks_exact(256).flat_map(|c| Plane::new(16, 16, 1, c.iter().map(|v| v / sum).collect()).blur(0.8).v).map(|v| v.max(0.0).sqrt()).collect()
}

/// Trung bình và độ lệch của từng kênh ở lớp giữa của mạng, trong vùng người.
fn deep(net: &Net, part: &Plane, mask: &Plane) -> Res<Vec<f32>> {
    let x = (0..3).flat_map(|c| part.v.iter().skip(c).step_by(3).map(|v| (v * 255.0 - 127.0) / 128.0).collect::<Vec<_>>()).collect();
    let out = net.run([1, 3, NET, NET], x, &["t129"])?.remove(0);
    let n = 14;
    let mut w: Vec<f32> = mask.area(n, n).v.iter().map(|v| v + 1e-3).collect();
    let s: f32 = w.iter().sum();
    w.iter_mut().for_each(|v| *v /= s);
    let (mean, std): (Vec<f32>, Vec<f32>) = out.chunks_exact(n * n).map(|c| { let m = c.iter().zip(&w).map(|(v, w)| v * w).sum::<f32>(); (m, (c.iter().zip(&w).map(|(v, w)| (v - m).powi(2) * w).sum::<f32>() + 1e-9).sqrt()) }).unzip();
    Ok([mean, std].concat())
}

/// Bộ đồ của một người.
fn kit(judge: &Judge, finder: &Finder, rgb: &Plane, b: Box4) -> Res<Vec<f32>> {
    let (iw, ih) = (rgb.w as f32, rgb.h as f32);
    let (x, y, w, h) = (b[0] * iw, b[1] * ih, b[2] * iw, b[3] * ih);
    let r = w.max(h) * 0.54;
    let (s, x0, y0) = (2.0 * r / TILE as f32, x + w / 2.0 - r, y + h / 2.0 - r);
    let mut tile = warp(rgb, [s, 0.0, x0, 0.0, s, y0], TILE, TILE);
    tile.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
    let kind = classes(&finder.skin, &tile.area(256, 256), false)?;
    let map = |k: usize| Plane::new(256, 256, 1, kind.iter().skip(k).step_by(6).copied().collect()).linear(TILE, TILE);
    let (back, cloth) = (map(BACK), map(CLOTH));
    let at = |v: f32| v.clamp(0.0, TILE as f32) as usize;
    let (a, t, c, d) = (at((x - x0) / s), at((y - y0) / s), at((x + w - x0) / s), at((y + h - y0) / s));
    let tall = (d - t) as f32;
    let inside = |i: usize| (a..c).contains(&(i % TILE)) && (t..d).contains(&(i / TILE));
    let body = Plane::new(TILE, TILE, 1, (0..TILE * TILE).map(|i| if inside(i) { 1.0 - back.v[i] } else { 0.0 }).collect());
    let px: Vec<[f32; 3]> = tile.v.chunks_exact(3).map(|q| lab([q[0], q[1], q[2]])).collect();
    let band = |p: f32, q: f32| hues(&px, |i| { let y = (i / TILE) as f32; if inside(i) && y >= t as f32 + p * tall && y < t as f32 + q * tall { cloth.v[i] } else { 0.0 } });
    let mut out = [band(0.12, 0.5), band(0.48, 0.78)].concat();
    // thân, chân, cả người
    for (p, q) in [(0.10, 0.55), (0.45, 0.82), (0.0, 1.0)] {
        let y0 = (t as f32 + p * tall) as usize;
        let y1 = ((t as f32 + q * tall) as usize).min(TILE).max(y0 + 4);
        let seen: Vec<usize> = (0..TILE).filter(|x| (y0..y1.min(TILE)).any(|y| body.v[y * TILE + x] > 0.5)).collect();
        let (l, r) = if seen.is_empty() { (a, c) } else { (seen[0], seen[seen.len() - 1]) };
        let half = (y1 - y0).max(r.saturating_sub(l)) as f32 / 2.0 + 2.0;
        let m = [2.0 * half / NET as f32, 0.0, (l + r) as f32 / 2.0 - half, 0.0, 2.0 * half / NET as f32, (y0 + y1) as f32 / 2.0 - half];
        let (mut part, mask) = (warp(&tile, m, NET, NET), warp(&body, m, NET, NET));
        part.v.chunks_exact_mut(3).zip(&mask.v).for_each(|(q, m)| q.iter_mut().for_each(|v| *v = *v * m + 0.43 * (1.0 - m)));
        out.extend(deep(&judge.scene, &part, &mask)?);
    }
    Ok(out)
}

/// Phép xoay, co giãn, dời đưa ô 112 x 112 về đúng khuôn mặt trong ảnh: bình phương tối thiểu trên năm điểm.
fn fit(p: &[[f32; 2]; 5]) -> [f32; 6] {
    let mean = |v: &[[f32; 2]; 5]| [0, 1].map(|c| v.iter().map(|p| p[c]).sum::<f32>() / 5.0);
    let (a, b) = (mean(&FACE_AT), mean(p));
    let (mut re, mut im, mut n) = (0.0, 0.0, 1e-9);
    for (q, p) in FACE_AT.iter().zip(p) {
        let (x, y, u, v) = (q[0] - a[0], q[1] - a[1], p[0] - b[0], p[1] - b[1]);
        (re, im, n) = (re + x * u + y * v, im + x * v - y * u, n + x * x + y * y);
    }
    let (c, s) = (re / n, im / n);
    [c, -s, b[0] - c * a[0] + s * a[1], s, c, b[1] - s * a[0] - c * a[1]]
}

/// rgb: cạnh dài SIDE; boxes: khung người lúc chấm ảnh, chuẩn hoá.
pub fn look(judge: &Judge, finder: &Finder, marker: &Marker, rgb: &Plane, boxes: &[Box4]) -> Res<Vec<Seen>> {
    let mut big: Vec<Box4> = boxes.iter().copied().filter(|b| b[3] >= TALL && b[3] * rgb.h as f32 >= 120.0).collect();
    big.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    big.truncate(MOST);
    let mut out: Vec<Seen> = big.iter().map(|b| Ok(Seen { at: *b, sharp: person_sharp(rgb, *b).unwrap_or(0.0), clear: 0.0, kit: kit(judge, finder, rgb, *b)?, face: vec![] })).collect::<Res<_>>()?;
    if out.is_empty() { return Ok(out) }
    for f in face::find(&finder.face, rgb, 0.6)? {
        let p = f.points;
        let gap = (p[1][0] - p[0][0]).hypot(p[1][1] - p[0][1]);
        let (cx, cy) = ((f.at[0] + f.at[2] / 2.0) / rgb.w as f32, (f.at[1] + f.at[3] / 2.0) / rgb.h as f32);
        let own = (0..big.len()).filter(|i| { let [x, y, w, h] = big[*i]; x <= cx && cx <= x + w && y - 0.03 * h <= cy && cy <= y + 0.45 * h })
            .min_by(|a, b| { let off = |i: &usize| { let [x, y, w, h] = big[*i]; (cx - x - w / 2.0).abs() / w + (cy - y - 0.09 * h).abs() / h }; off(a).total_cmp(&off(b)) });
        let Some(i) = own.filter(|_| gap >= 8.0) else { continue };
        // mũi lệch khỏi giữa hai mắt: mặt quay ngang, kém tin hơn
        let side = (((p[2][0] - (p[0][0] + p[1][0]) / 2.0) * (p[1][0] - p[0][0]) + (p[2][1] - (p[0][1] + p[1][1]) / 2.0) * (p[1][1] - p[0][1])) / gap).abs() / gap;
        let sure = (gap - 8.0).min(30.0) * (1.0 - 1.6 * side).max(0.15);
        if sure <= out[i].clear { continue }
        let t = warp(rgb, fit(&p), 112, 112);
        let x = [2, 1, 0].into_iter().flat_map(|c| t.v.iter().skip(c).step_by(3).map(|v| v.clamp(0.0, 1.0) * 255.0).collect::<Vec<_>>()).collect();
        let v = marker.0.run([1, 3, 112, 112], x, &["fc1"])?.remove(0);
        let n = v.iter().map(|v| v * v).sum::<f32>().sqrt() + 1e-6;
        (out[i].face, out[i].clear) = (v.iter().map(|v| v / n).collect(), sure);
    }
    Ok(out)
}
