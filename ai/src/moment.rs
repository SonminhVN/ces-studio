//! Ảnh bóng đá này là khoảnh khắc gì. Cùng cách đo với autoedit/ai/moment.py: đặc trưng cảnh 1280 số và 46 số đo hình học (người, bóng,
//! dáng, màu áo), nhân ma trận ra xác suất từng loại. Tên loại, điểm cộng, cách chọn ảnh ở ces_core::moment.
use crate::{face, people, pose, Net, Res};
use ces_core::{moment::Moment, plane::Plane};

const LOOK: usize = 1280;
const GEO: usize = 46;
const BALL: usize = 32; // lớp "sports ball" của COCO
const SEEN: f32 = 0.06; // bóng nhỏ và nhoè nên lấy cả khung điểm thấp
const BALL_SIZE: f32 = 0.125; // bóng cao khoảng 1/8 người
const MATE: f32 = 0.55; // người cao từ bấy nhiêu lần người chính trở lên là ở cùng khoảng cách
const SOME: usize = 4; // đo dáng nhiều nhất bấy nhiêu người
const FACES: usize = 1000;

/// Các bảng số: look (9 x LOOK), geo (9 x GEO), mean (GEO), std (GEO), bias (9). Gói bằng tools/goi_khoanh_khac.py.
pub struct Judge(Vec<f32>);

impl Judge {
    pub fn new(data: &[u8]) -> Res<Judge> {
        let v: Vec<f32> = data.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        if v.len() == 9 * (LOOK + GEO + 1) + 2 * GEO { Ok(Judge(v)) } else { Err("file khoảnh khắc bị cắt dở".into()) }
    }

    pub fn guess(&self, look: &[f32], geo: &[f32; GEO]) -> [f32; 9] {
        let (wl, rest) = self.0.split_at(9 * LOOK);
        let (wg, rest) = rest.split_at(9 * GEO);
        let (mean, rest) = rest.split_at(GEO);
        let (std, bias) = rest.split_at(GEO);
        let size = look.iter().map(|v| v * v).sum::<f32>().sqrt().max(1e-6);
        let geo: Vec<f32> = (0..GEO).map(|i| ((geo[i] - mean[i]) / std[i]).clamp(-3.0, 3.0)).collect();
        let dot = |a: &[f32], b: &[f32]| a.iter().zip(b).map(|(a, b)| a * b).sum::<f32>();
        let z: [f32; 9] = std::array::from_fn(|k| dot(&wl[k * LOOK..][..LOOK], look) / size + dot(&wg[k * GEO..][..GEO], &geo) + bias[k]);
        let top = z.iter().copied().fold(f32::MIN, f32::max);
        let e = z.map(|v| (v - top).exp());
        let sum: f32 = e.iter().sum();
        e.map(|v| v / sum)
    }
}

/// Một vật: khung theo phần của ảnh, và điểm.
type Thing = ([f32; 4], f32);

fn things(net: &Net, p: &Plane) -> Res<(Vec<Thing>, Vec<Thing>)> {
    let raw = people::forward(net, p)?;
    let (w, h) = (p.w as f32, p.h as f32);
    let get = |class, least| people::boxes(&raw, class, least).into_iter().map(|([x, y, bw, bh], s)| ([x / w, y / h, bw / w, bh / h], s)).collect();
    Ok((get(0, people::SURE), get(BALL, SEEN)))
}

fn lead(all: &[Thing]) -> Option<usize> {
    let stands = |([x, _, w, h], _): &Thing| w * h * (1.0 - 0.5 * (x + w / 2.0 - 0.5).abs());
    (0..all.len()).fold(None, |best, i| match best {
        Some(b) if stands(&all[i]) <= stands(&all[b]) => best,
        _ => Some(i),
    })
}

/// Màu một điểm ảnh theo Lab, thang 0..255 của ảnh 8 bit như OpenCV.
fn lab(p: &[f32]) -> [f32; 3] {
    let lin = |v: f32| {
        let v = (v * 255.0).floor() / 255.0;
        if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
    };
    let [r, g, b] = [lin(p[0]), lin(p[1]), lin(p[2])];
    let f = |t: f32| if t > 0.008856 { t.cbrt() } else { 7.787 * t + 16.0 / 116.0 };
    let y = 0.212671 * r + 0.715160 * g + 0.072169 * b;
    let (fx, fy, fz) = (f((0.412453 * r + 0.357580 * g + 0.180423 * b) / 0.950456), f(y), f((0.019334 * r + 0.119193 * g + 0.950227 * b) / 1.088754));
    let l = if y > 0.008856 { 116.0 * fy - 16.0 } else { 903.3 * y };
    [l * 2.55, 500.0 * (fx - fy) + 128.0, 200.0 * (fy - fz) + 128.0].map(f32::round)
}

/// Dáng một người (9 số) và màu áo.
fn body(net: &Net, rgb: &Plane, at: [f32; 4]) -> Res<[f32; 12]> {
    let (iw, ih) = (rgb.w as f32, rgb.h as f32);
    let (x, y, w, h) = (at[0] * iw, at[1] * ih, at[2] * iw, at[3] * ih);
    let (p, sure) = pose::joints(net, rgb, (x + w / 2.0, y + h / 2.0), 0.6 * w.max(h))?;
    let mid = |a: usize, b: usize| [(p[a][0] + p[b][0]) / 2.0, (p[a][1] + p[b][1]) / 2.0];
    let (chest, hips) = (mid(11, 12), mid(23, 24));
    let up = [(p[11][1] - p[15][1]) / h, (p[12][1] - p[16][1]) / h]; // tay cao hơn vai bao nhiêu
    let far = |a: usize| (p[a][0] - p[0][0]).hypot(p[a][1] - p[0][1]);
    let v = [
        sure, up[0].max(up[1]), up[0].min(up[1]), (p[15][0] - p[16][0]).abs() / h, (p[27][0] - p[28][0]).abs() / h, (p[27][1] - p[28][1]).abs() / h,
        (p[27][1].max(p[28][1]) - hips[1]) / h, (chest[0] - hips[0]) / h, far(15).min(far(16)) / h,
    ];
    let (a, b) = (p[11][0].min(p[12][0]), p[11][0].max(p[12][0]));
    let (x0, x1) = (a.min(x + w * 0.35).max(0.0) as usize, b.max(x + w * 0.65) as usize);
    let (y0, y1) = (chest[1].clamp(y, y + h * 0.4).max(0.0) as usize, hips[1].clamp(y + h * 0.3, y + h * 0.65) as usize);
    let (x1, y1) = (x1.max(x0 + 2).min(rgb.w), y1.max(y0 + 2).min(rgb.h));
    let mut out = [0.0; 12];
    out[..9].copy_from_slice(&v.map(|v| v.clamp(-2.0, 3.0)));
    if x0 < x1 && y0 < y1 {
        let mut three: [Vec<f32>; 3] = Default::default();
        for p in rgb.cut(x0, y0, x1, y1).v.chunks_exact(3) {
            let c = lab(p);
            (0..3).for_each(|i| three[i].push(c[i]));
        }
        (0..3).for_each(|i| out[9 + i] = ces_core::plane::percentile(&mut three[i], 50.0));
    }
    Ok(out)
}

/// Hai áo khác màu nhau cỡ nào (0..2).
fn unlike(a: &[f32; 12], b: &[f32; 12]) -> f32 {
    ((a[10] - b[10]).hypot(a[11] - b[11]) / 30.0 + (a[9] - b[9]).abs() / 60.0).min(2.0)
}

/// 46 số đo hình học. rgb: cạnh dài 1500.
pub fn measure([people, faces, pose]: [&Net; 3], rgb: &Plane) -> Res<[f32; GEO]> {
    let small = rgb.fit(FACES);
    let mut heads: Vec<f32> = face::find(faces, &small, 0.6)?.iter().take(12).map(|f| f.at[3] / small.h as f32).collect();
    heads.sort_by(|a, b| b.total_cmp(a));
    let (iw, ih) = (rgb.w as f32, rgb.h as f32);
    let (men, mut balls) = things(people, rgb)?;
    let first = lead(&men);
    let me = first.map_or([0.0; 4], |i| men[i].0);
    // nhìn gần lại một lần nữa quanh người chính để tìm quả bóng
    let least = rgb.w.min(rgb.h);
    let (x, y, s) = match first {
        None => ((rgb.w - least) / 2, (rgb.h - least) / 2, least),
        Some(_) => {
            let s = (1.45 * (me[3] * ih).max(me[2] * iw)).clamp(0.3 * ih, least as f32) as usize;
            let put = |c: f32, n: usize| (c - s as f32 / 2.0).clamp(0.0, (n - s) as f32) as usize;
            (put((me[0] + me[2] / 2.0) * iw, rgb.w), put((me[1] + me[3] * 0.55) * ih, rgb.h), s)
        }
    };
    let (fx, fy, fs) = (x as f32, y as f32, s as f32);
    balls.extend(things(people, &rgb.cut(x, y, x + s, y + s))?.1.into_iter().map(|([a, b, w, h], c)| ([(fx + a * fs) / iw, (fy + b * fs) / ih, w * fs / iw, h * fs / ih], c)));

    let (h, mid) = (me[3].max(1e-3), me[0] + me[2] / 2.0);
    let off: Vec<f32> = men.iter().map(|(b, _)| (b[0] + b[2] / 2.0 - mid).abs() * iw / (h * ih)).collect(); // cách người chính mấy lần chiều cao
    let mut mates: Vec<usize> = (0..men.len()).filter(|i| Some(*i) != first && men[*i].0[3] > MATE * h).collect();
    mates.sort_by(|a, b| off[*a].total_cmp(&off[*b]));
    let tall: Vec<f32> = first.iter().chain(&mates).map(|i| men[*i].0[3]).collect();
    let mean = tall.iter().sum::<f32>() / tall.len().max(1) as f32;
    let spread = if tall.len() > 1 { (tall.iter().map(|v| (v - mean).powi(2)).sum::<f32>() / tall.len() as f32).sqrt() / h } else { 0.5 };
    let count = |f: &dyn Fn(f32) -> bool| men.iter().filter(|m| f(m.0[3])).count() as f32;
    let near = |d: f32| mates.iter().filter(|i| off[**i] < d).count() as f32;
    let yes = |b: bool| b as u8 as f32;

    let mut v = [0f32; GEO];
    v[..13].copy_from_slice(&[
        men.len().min(20) as f32 / 10.0, count(&|t| t > 0.3) / 5.0, count(&|t| t < 0.25) / 10.0, me[3], me[2] * iw / (h * ih),
        yes(me[1] + me[3] > 0.985), yes(me[1] < 0.015), (mid - 0.5).abs(), mates.first().map_or(3.0, |i| off[*i].min(3.0)), near(0.45), near(1.0), mates.len() as f32 / 5.0, spread,
    ]);
    let mut best = [0f32; 6]; // quả bóng: điểm, lệch ngang, lệch dọc, ở chân, trên cao, cỡ
    for ([bx, by, bw, bh], c) in balls {
        let size = bh / h;
        let score = c.sqrt() * if men.is_empty() { 0.5 } else { (-((size.max(1e-3) / BALL_SIZE).ln() / 0.6).powi(2)).exp() };
        if score > best[0] {
            let (dx, dy) = ((bx + bw / 2.0 - mid).abs() * iw / (h * ih), (by + bh / 2.0 - me[1] - me[3]) / h);
            best = [score, dx, dy, yes(dx < 0.8 && -0.45 < dy && dy < 0.25), yes(dy < -0.45), size];
        }
    }
    v[13..19].copy_from_slice(&best.map(|v| v.clamp(-3.0, 3.0)));
    let big = heads.first().copied().unwrap_or(0.0);
    v[19..22].copy_from_slice(&[heads.len() as f32 / 6.0, big * 4.0, if men.is_empty() { 0.0 } else { big / h }]);

    let who = &mut v[22..];
    who[9] = 1.5;
    if let Some(first) = first {
        let bodies = std::iter::once(&first).chain(mates.iter().take(SOME - 1)).map(|i| body(pose, rgb, men[*i].0)).collect::<Res<Vec<_>>>()?;
        let most = |k: usize| bodies.iter().map(|b| b[k]).fold(f32::MIN, f32::max);
        who[..9].copy_from_slice(&bodies[0][..9]);
        (who[20], who[23]) = (most(1), most(5));
        if bodies.len() > 1 {
            let (gap, n) = (off[mates[0]], bodies.len() as f32);
            let one = unlike(&bodies[1], &bodies[0]);
            who[9..12].copy_from_slice(&[gap.min(1.5), one, one * (-(gap / 0.5).powi(2)).exp()]);
            who[12..20].copy_from_slice(&bodies[1][1..9]);
            who[21] = bodies.iter().filter(|b| b[1] > 0.0).count() as f32 / n;
            who[22] = bodies[1..].iter().map(|b| unlike(b, &bodies[0])).sum::<f32>() / (n - 1.0);
        }
    }
    Ok(v)
}

/// Đặc trưng cảnh: mô hình scene_lite0 nhìn cả ảnh ở cỡ 224.
pub fn look(scene: &Net, p: &Plane) -> Res<Vec<f32>> {
    let u8s = Plane { v: p.v.iter().map(|v| (v.clamp(0.0, 1.0) * 255.0 + 0.5).floor()).collect(), ..*p };
    let s = u8s.stretch(224, 224);
    let x = (0..3).flat_map(|c| s.v.iter().skip(c).step_by(3).map(|v| v.round_ties_even() / 127.5 - 1.0).collect::<Vec<_>>()).collect();
    Ok(scene.run([1, 3, 224, 224], x, &["look"])?.remove(0))
}

pub fn read(judge: &Judge, scene: &Net, nets: [&Net; 3], rgb: &Plane) -> Res<Moment> {
    Ok(Moment::of(&judge.guess(&look(scene, rgb)?, &measure(nets, rgb)?)))
}
