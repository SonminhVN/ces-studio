//! Vùng da của mọi người trong ảnh (MediaPipe Selfie Multiclass, nhìn từng người một). Cùng cách làm với autoedit/ai/skin.py và _people trong
//! autoedit/engine/automask.py.
use rayon::prelude::*;
use crate::{face, lips, people, warp, Net, Res};
use ces_core::{cull::Box4, local::Map};
use ces_core::plane::{percentile, Plane};
use ces_core::retouch;
use ces_core::teeth::{self, Side, CELL, GRID};
use ces_core::white::Area;

pub const SIDE: usize = 1600;
const SIZE: usize = 256;
const BACK: usize = 0; // lớp trong kết quả mô hình
const BODY: usize = 2;
const FACE: usize = 3;
const MOST: usize = 24;
const SHARE: f32 = 0.62;
const HIP: f32 = 0.55;

/// Retouch: cạnh dài ảnh đưa vào faces(), và cạnh dài lúc dò mặt.
pub const FACES: usize = 2048;
const FACES_SCAN: usize = 1600;

/// Bộ mô hình để tìm da, môi, mốc mặt và răng.
pub struct Finder {
    people: Net,
    pub(crate) face: Net,
    pub(crate) skin: Net,
    pub(crate) points: Net,
    teeth: Net,
}

/// Một ô vuông để mô hình nhìn: tâm, nửa cạnh, khung những người nằm trong đó (x0, y0, x1, y1), đơn vị điểm ảnh.
struct Look {
    x: f32,
    y: f32,
    r: f32,
    who: Vec<[f32; 4]>,
}

fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn median(mut v: Vec<f32>) -> f32 {
    percentile(&mut v, 50.0)
}

fn luma(p: &[f32]) -> f32 {
    0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2]
}

/// Người đứng sát nhau dùng chung ô.
fn plan(people: &[(Box4, f32)], w: f32, h: f32) -> Vec<Look> {
    let mut all: Vec<Box4> = people.iter().map(|p| p.0).collect();
    all.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    let mut out: Vec<Look> = vec![];
    for b in all.into_iter().take(MOST) {
        let (x, y, bw, bh) = (b[0] * w, b[1] * h, b[2] * w, b[3] * h);
        let (half, who) = ((0.6 * bw.max(bh)).max(8.0), [x, y, x + bw, y + bh]);
        let home = out.iter_mut().find(|l| half > SHARE * l.r && who[0] >= l.x - l.r && who[1] >= l.y - l.r && who[2] <= l.x + l.r && who[3] <= l.y + l.r);
        match home {
            Some(l) => l.who.push(who),
            None => out.push(Look { x: x + bw / 2.0, y: y + bh / 2.0, r: half, who: vec![who] }),
        }
    }
    out
}

/// Ô của ảnh, thu về SIZE x SIZE.
fn tile(rgb: &Plane, l: &Look) -> Plane {
    let s = 2.0 * l.r / SIZE as f32;
    let (x0, y0) = ((l.x - l.r).max(0.0) as usize, (l.y - l.r).max(0.0) as usize);
    let (x1, y1) = (((l.x + l.r) as usize + 2).min(rgb.w), ((l.y + l.r) as usize + 2).min(rgb.h));
    let mut part = rgb.cut(x0.min(x1 - 1), y0.min(y1 - 1), x1, y1);
    let k = (s as usize).max(1);
    if k > 1 {
        part = part.area((part.w / k).max(1), (part.h / k).max(1));
    }
    let k = k as f32;
    let mut t = warp(&part, [s / k, 0.0, (l.x - l.r - x0 as f32) / k, 0.0, s / k, (l.y - l.r - y0 as f32) / k], SIZE, SIZE);
    t.v.iter_mut().for_each(|v| *v = v.clamp(0.0, 1.0));
    t
}

/// Xác suất từng lớp của mỗi điểm: SIZE x SIZE x 6.
pub(crate) fn classes(net: &Net, t: &Plane, many: bool) -> Res<Vec<f32>> {
    let mut out = net.go([1, SIZE, SIZE, 3], t.v.clone(), &["Identity"], many)?.remove(0);
    for p in out.chunks_exact_mut(6) {
        let top = p.iter().copied().fold(f32::MIN, f32::max);
        p.iter_mut().for_each(|v| *v = (*v - top).exp());
        let s: f32 = p.iter().sum();
        p.iter_mut().for_each(|v| *v /= s);
    }
    Ok(out)
}

/// Mỗi mảng liền nhau của mask: số thứ tự từng điểm (từ 1), khung (x0, y0, x1, y1) của từng mảng.
pub(crate) fn blobs(mask: &[bool], w: usize) -> (Vec<u32>, Vec<[usize; 4]>) {
    let h = mask.len() / w;
    let (mut id, mut box_, mut todo) = (vec![0u32; mask.len()], vec![], vec![]);
    for i in 0..mask.len() {
        if !mask[i] || id[i] != 0 {
            continue;
        }
        let n = box_.len() as u32 + 1;
        let mut b = [w, h, 0, 0];
        id[i] = n;
        todo.push(i);
        while let Some(i) = todo.pop() {
            let (x, y) = (i % w, i / w);
            b = [b[0].min(x), b[1].min(y), b[2].max(x + 1), b[3].max(y + 1)];
            for ny in y.saturating_sub(1)..(y + 2).min(h) {
                for nx in x.saturating_sub(1)..(x + 2).min(w) {
                    let j = ny * w + nx;
                    if mask[j] && id[j] == 0 {
                        id[j] = n;
                        todo.push(j);
                    }
                }
            }
        }
        box_.push(b);
    }
    (id, box_)
}

/// Co rồi nở một điểm: bỏ các chấm lẻ.
pub(crate) fn open(mask: &[bool], w: usize) -> Vec<bool> {
    let h = mask.len() / w;
    let near = |m: &[bool], all: bool| -> Vec<bool> {
        (0..m.len())
            .map(|i| {
                let (x, y) = (i % w, i / w);
                let mut it = (y.saturating_sub(1)..(y + 2).min(h)).flat_map(|ny| (x.saturating_sub(1)..(x + 2).min(w)).map(move |nx| ny * w + nx));
                if all { it.all(|j| m[j]) } else { it.any(|j| m[j]) }
            })
            .collect()
    };
    near(&near(mask, true), false)
}

/// Độ chắc là da sau khi tìm lại chân: mô hình hay tưởng chân rám nắng là quần màu da. (xem _legs trong skin.py)
fn legs(t: &Plane, prob: &[f32], l: &Look) -> Vec<f32> {
    let skin: Vec<f32> = prob.chunks_exact(6).map(|p| p[BODY] + p[FACE]).collect();
    let col: Vec<[f32; 3]> = t.v.chunks_exact(3).map(|p| { let y = luma(p); [y, (p[2] - y) / 1.8556, (p[0] - y) / 1.5748] }).collect();
    let mut out = skin.clone();
    for who in &l.who {
        let [a, b, c, d] = [(0, l.x), (1, l.y), (2, l.x), (3, l.y)].map(|(i, q)| ((who[i] - q + l.r) / (2.0 * l.r) * SIZE as f32).clamp(0.0, SIZE as f32) as usize);
        let h = d.saturating_sub(b);
        if h < 24 || c < a + 4 {
            continue;
        }
        let seen: Vec<usize> = (b..d).flat_map(|y| (a..c).map(move |x| y * SIZE + x)).filter(|i| skin[*i] > 0.6 && col[*i][0] > 0.04).collect();
        if seen.len() < 20 {
            continue;
        }
        let [my, mb, mr] = [0, 1, 2].map(|k| median(seen.iter().map(|i| col[*i][k]).collect()));
        let (y0, y1, x0, x1) = (b + h / 2, (d + 2).min(SIZE), a.saturating_sub(2), (c + 2).min(SIZE));
        let (w, rows) = (x1 - x0, y1 - y0);
        let at = |i: usize| (y0 + i / w) * SIZE + x0 + i % w;
        let base = mr.atan2(mb).to_degrees();
        let ref_rich = mb.hypot(mr) / (my + 0.05) + 1e-4;
        let (mut turn, mut rich, mut light, mut like) = (vec![], vec![], vec![], vec![]);
        for i in 0..w * rows {
            let j = at(i);
            let [y, cb, cr] = col[j];
            let tn = (cr.atan2(cb).to_degrees() - base + 180.0).rem_euclid(360.0) - 180.0; // dương: vàng hơn da ở mặt, tay
            let deep = cb.hypot(cr) / (y + 0.05);
            let (ri, li) = (deep / ref_rich, y / (my + 1e-3));
            like.push(step(-32.0, -22.0, tn) * (1.0 - step(34.0, 44.0, tn)) * step(0.35, 0.55, ri) * (1.0 - step(2.2, 3.0, ri)) * (1.0 - step(0.5, 0.62, deep))
                * step(0.18, 0.35, li) * (1.0 - step(0.3, 0.6, prob[j * 6 + BACK])));
            turn.push(tn);
            rich.push(ri);
            light.push(li);
        }
        let whole = open(&(0..w * rows).map(|i| like[i] > 0.5 || skin[at(i)] > 0.5).collect::<Vec<_>>(), w);
        let (id, boxes) = blobs(&whole, w);
        let (mut good, mut maybe): (Vec<(u32, f32)>, Vec<(u32, f32)>) = (vec![], vec![]);
        for (k, [bx0, by0, bx1, by1]) in boxes.into_iter().enumerate() {
            let k = k as u32 + 1;
            let here: Vec<usize> = (by0..by1).flat_map(|y| (bx0..bx1).map(move |x| y * w + x)).filter(|i| id[*i] == k).collect();
            let g: Vec<usize> = here.iter().copied().filter(|i| like[*i] > 0.5 && skin[at(*i)] < 0.5).collect();
            // dòng mà từ đó trở lên mới có 4 % số điểm: gấu quần, hay chỗ chân bắt đầu
            let mut count = vec![0usize; by1 - by0];
            here.iter().for_each(|i| count[i / w - by0] += 1);
            let (mut sum, mut top) = (0, 0);
            for (y, n) in count.iter().enumerate() {
                sum += n;
                top = y;
                if sum as f64 >= 0.04 * here.len() as f64 {
                    break;
                }
            }
            if (g.len() as f32) < (0.0015 * (h * h) as f32).max(12.0) || (by0 + top + h / 2) as f32 / h as f32 <= HIP {
                continue;
            }
            let of = |v: &[f32]| median(g.iter().map(|i| v[*i]).collect());
            let doubt = step(0.04, 0.10, g.iter().map(|i| skin[at(*i)]).sum::<f32>() / g.len() as f32);
            let (lean, bright, ri) = (of(&turn), of(&light), of(&rich));
            let fits = ri > 0.8 && ri < 1.35 && bright > 0.75 && bright < 1.45;
            let most = 8.0 + 32.0 * doubt * (1.0 - step(0.95, 1.15, bright));
            if -8.0 - 14.0 * doubt < lean && lean < most && bright < 1.5 && (doubt > 0.3 || fits) {
                good.push((k, lean));
            } else if doubt > 0.3 && bright < 1.15 {
                maybe.push((k, lean));
            }
        }
        let other: Vec<_> = maybe.into_iter().filter(|m| good.iter().any(|g| (m.1 - g.1).abs() < 8.0)).collect(); // chân kia cùng màu với chân vừa nhận
        good.extend(other);
        if good.is_empty() {
            continue;
        }
        let found = Plane::new(w, rows, 1, (0..w * rows).map(|i| good.iter().find(|g| g.0 == id[i]).map_or(0.0, |g| like[i] * (1.0 - step(16.0, 24.0, (turn[i] - g.1).abs())))).collect()).blur(0.8);
        for i in 0..w * rows {
            out[at(i)] = out[at(i)].max(found.v[i]);
        }
    }
    out
}

impl Finder {
    /// Nội dung các file yolox_nano.onnx, face_detection_yunet.onnx, skin_multiclass.onnx, face_landmarks.onnx, teeth.onnx.
    pub fn new(people: Vec<u8>, face_net: Vec<u8>, skin: Vec<u8>, points: Vec<u8>, teeth: Vec<u8>) -> Res<Finder> {
        Ok(Finder { people: Net::load(people)?, face: Net::load(face::any_size(face_net))?, skin: Net::load(skin)?, points: Net::load(points)?, teeth: Net::load(teeth)? })
    }

    /// Nhìn các ô (song song, vì mô hình một mình không dùng hết các nhân) rồi ghép vào whole.
    fn paste(&self, rgb: &Plane, looks: &[Look], whole: &mut [f32]) -> Res<()> {
        for (x0, y0, back) in looks.par_iter().map(|l| self.look(rgb, l, looks.len() > 2)).collect::<Res<Vec<_>>>()? {
            for (y, line) in back.v.chunks_exact(back.w).enumerate() {
                for (o, v) in whole[(y0 + y) * rgb.w + x0..].iter_mut().zip(line) {
                    *o = o.max(*v);
                }
            }
        }
        Ok(())
    }

    /// Nhìn một ô. -> góc trên trái của ô trong ảnh, độ chắc là da của từng điểm
    fn look(&self, rgb: &Plane, l: &Look, many: bool) -> Res<(usize, usize, Plane)> {
        let t = tile(rgb, l);
        let mid = percentile(&mut (40..216).flat_map(|y| (64..192).map(move |x| y * SIZE + x)).map(|i| luma(&t.v[i * 3..])).collect::<Vec<_>>(), 70.0);
        let gamma = (0.55f32.ln() / mid.clamp(0.02, 0.95).ln()).clamp(0.45, 1.0); // người trong tối: làm sáng cho mô hình dễ nhìn
        let prob = classes(&self.skin, &Plane { v: t.v.iter().map(|v| v.powf(gamma)).collect(), ..t }, many)?;
        let m = Plane::new(SIZE, SIZE, 1, legs(&t, &prob, l));
        let (x0, y0) = ((l.x - l.r).max(0.0) as usize, (l.y - l.r).max(0.0) as usize);
        let (x1, y1) = (((l.x + l.r) as usize + 2).min(rgb.w), ((l.y + l.r) as usize + 2).min(rgb.h));
        let k = SIZE as f32 / (2.0 * l.r);
        Ok((x0, y0, warp(&m, [k, 0.0, (x0 as f32 - (l.x - l.r)) * k, 0.0, k, (y0 as f32 - (l.y - l.r)) * k], x1 - x0, y1 - y0)))
    }

    /// Mặt quay nghiêng: khoanh răng trên ô vuông quanh miệng. None: không thấy răng.
    fn side(&self, rgb: &Plane, f: &face::Face, many: bool) -> Res<Option<Side>> {
        let ([cx, cy], cos, sin, k) = teeth::cell(&f.points, f.at[3]);
        let (half, long) = (CELL as f32 / 2.0, 0.75 * CELL as f32 / k);
        let (x0, y0) = ((cx - long).max(0.0) as usize, (cy - long).max(0.0) as usize);
        let (x1, y1) = (((cx + long) as usize + 2).min(rgb.w), ((cy + long) as usize + 2).min(rgb.h));
        if x1 < x0 + 8 || y1 < y0 + 8 {
            return Ok(None);
        }
        let mut im = rgb.cut(x0, y0, x1, y1);
        let n = (1.0 / k) as usize; // thu nhỏ nhiều: gộp điểm trước cho khỏi răng cưa
        if n > 1 {
            im = im.area((im.w / n).max(1), (im.h / n).max(1));
        }
        let (sx, sy) = (im.w as f32 / (x1 - x0) as f32, im.h as f32 / (y1 - y0) as f32);
        let (px, py) = (cx - (cos - sin) * half / k - x0 as f32 + 0.5, cy - (sin + cos) * half / k - y0 as f32 + 0.5);
        let t = warp(&im, [cos / k * sx, -sin / k * sx, px * sx - 0.5, sin / k * sy, cos / k * sy, py * sy - 0.5], CELL, CELL);
        let planes = (0..3).flat_map(|c| t.v.iter().skip(c).step_by(3).map(|v| v.clamp(0.0, 1.0) - 0.5).collect::<Vec<_>>()).collect();
        let p = self.teeth.go([1, 3, CELL, CELL], planes, &["teeth"], many)?.remove(0);
        let on: Vec<usize> = (0..p.len()).filter(|i| p[*i] > 0.5).collect();
        let mid = |f: fn(usize) -> usize| (on.iter().map(|i| f(*i) as f32 + 0.5).sum::<f32>() / on.len() as f32 / GRID as f32 - 0.5).abs();
        // ít quá, hoặc xa miệng (viền áo, dây, chữ) thì không phải răng
        if on.len() < 14 || mid(|i| i % GRID) > 0.24 || mid(|i| i / GRID) > 0.2 {
            return Ok(None);
        }
        let (w, h) = (rgb.w as f32, rgb.h as f32);
        Ok(Some(Side { tall: f.at[3] / h, points: f.points.map(|q| [q[0] / w, q[1] / h]), sure: p.into_iter().map(byte).collect() }))
    }

    /// Khung người (chuẩn hoá) và khung mặt (điểm ảnh của rgb).
    pub fn places(&self, rgb: &Plane) -> Res<(Vec<[f32; 4]>, Vec<[f32; 4]>)> {
        Ok((people::detect(&self.people, rgb)?.into_iter().map(|b| b.0).collect(), face::find(&self.face, rgb, 0.6)?.into_iter().map(|f| f.at).collect()))
    }

    /// Khuôn mặt và 478 mốc trên mặt, cho Retouch. Mặt quay nghiêng không đặt được mốc thì chỉ được trả về khi thấy răng. rgb: cạnh dài FACES, chưa chỉnh.
    pub fn faces(&self, rgb: &Plane) -> Res<Vec<retouch::Face>> {
        let (w, h) = (rgb.w as f32, rgb.h as f32);
        let small = rgb.fit(FACES_SCAN);
        let k = rgb.w as f32 / small.w as f32;
        let found: Vec<_> = face::find(&self.face, &small, 0.6)?.iter().map(|f| face::Face { at: f.at.map(|v| v * k), points: f.points.map(|p| p.map(|v| v * k)) }).collect();
        let one = |f: &face::Face| -> Res<Option<retouch::Face>> {
            let (points, sure) = lips::points(&self.points, rgb, f, found.len() > 2)?;
            let [x, y, fw, fh] = f.at;
            let at = [x / w, y / h, fw / w, fh / h];
            if sure < 0.5 {
                return Ok(self.side(rgb, f, found.len() > 2)?.map(|s| retouch::Face { at, wide: fw / w, points: vec![], side: Some(s) }));
            }
            Ok(Some(retouch::Face { at, wide: retouch::width(&points, fw) / w, points: points.iter().map(|p| [p[0] / w, p[1] / h]).collect(), side: None }))
        };
        Ok(found[..found.len().min(40)].par_iter().map(one).collect::<Res<Vec<_>>>()?.into_iter().flatten().collect())
    }

    /// Vùng răng của mọi người, cho Masking. rgb: cạnh dài SIDE, chưa chỉnh.
    pub fn teeth(&self, rgb: &Plane) -> Res<Map> {
        Ok(retouch::Canvas::new(rgb, &self.faces(rgb)?).teeth(rgb))
    }

    /// Vùng da và môi của ảnh. rgb: cạnh dài SIDE, chưa chỉnh.
    pub fn find(&self, rgb: &Plane) -> Res<Area> {
        let (w, h) = (rgb.w as f32, rgb.h as f32);
        let faces = face::on_large(&self.face, rgb, 0.6)?;
        let mut m = vec![0f32; rgb.w * rgb.h];
        let mut jobs = plan(&people::detect(&self.people, rgb)?, w, h);
        if jobs.is_empty() && faces.is_empty() {
            jobs.push(Look { x: w / 2.0, y: h / 2.0, r: w.max(h) / 2.0, who: vec![] }); // chân dung cận mặt có khi không lọt khung người nào
        }
        self.paste(rgb, &jobs, &mut m)?;
        // mặt nào chưa được nhận là da thì nhìn riêng: ảnh tập thể hay sót người đứng khuất
        let missed: Vec<Look> = faces
            .iter()
            .take(40)
            .filter_map(|f| {
                let [x, y, fw, fh] = f.at;
                let (x0, x1, y0, y1) = ((x + fw * 0.25) as usize, ((x + fw * 0.75) as usize + 1).min(rgb.w), (y + fh * 0.3) as usize, ((y + fh * 0.8) as usize + 1).min(rgb.h));
                let n = x1.saturating_sub(x0) * y1.saturating_sub(y0);
                let s: f32 = (y0..y1).flat_map(|y| m[y * rgb.w + x0..y * rgb.w + x1.max(x0)].iter()).sum();
                (n > 0 && s / (n as f32) < 0.5).then(|| Look { x: x + fw / 2.0, y: y + fh * 0.9, r: (2.4 * fh).max(8.0), who: vec![] })
            })
            .take(MOST)
            .collect();
        self.paste(rgb, &missed, &mut m)?;
        let (mouth, lips) = lips::find(&self.points, rgb, &faces[..faces.len().min(40)], &m)?;
        let skin = edge(rgb, &m).iter().zip(&mouth).map(|(m, k)| byte(m * (1.0 - k))).collect();
        Ok(Area { w: rgb.w, h: rgb.h, skin, lips: lips.into_iter().map(byte).collect() })
    }
}

fn byte(v: f32) -> u8 {
    (v.clamp(0.0, 1.0) * 255.0 + 0.5) as u8
}

/// Kéo mép vùng da về đúng mép trong ảnh (lọc dẫn hướng theo kênh Cr: da tách khỏi vải và cỏ rõ nhất). Chỉ tính quanh chỗ có da.
fn edge(rgb: &Plane, m: &[f32]) -> Vec<f32> {
    let r = ((rgb.long() as f64 / 400.0).round_ties_even() as usize).max(2);
    let mut b = [rgb.w, rgb.h, 0, 0];
    for (i, _) in m.iter().enumerate().filter(|v| *v.1 > 0.0) {
        let (x, y) = (i % rgb.w, i / rgb.w);
        b = [b[0].min(x), b[1].min(y), b[2].max(x + 1), b[3].max(y + 1)];
    }
    if b[2] == 0 {
        return m.to_vec();
    }
    let [x0, y0, x1, y1] = [b[0].saturating_sub(4 * r), b[1].saturating_sub(4 * r), (b[2] + 4 * r).min(rgb.w), (b[3] + 4 * r).min(rgb.h)];
    let c = rgb.cut(x0, y0, x1, y1);
    let (w, h) = (c.w, c.h);
    let i = Plane::new(w, h, 1, c.v.chunks_exact(3).map(|p| (p[0] - (0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2])) * 0.713 + 0.5).collect());
    let g = crate::region::guided(&i, &Plane::new(rgb.w, rgb.h, 1, m.to_vec()).cut(x0, y0, x1, y1), r, 2e-5);
    let mut out = m.to_vec();
    for k in 0..w * h {
        out[(y0 + k / w) * rgb.w + x0 + k % w] = (g.v[k] * 1.25 - 0.12).clamp(0.0, 1.0);
    }
    out
}
