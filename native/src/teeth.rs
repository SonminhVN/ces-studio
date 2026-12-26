//! Tìm răng và làm trắng răng. Cùng cách làm với autoedit/ai/teeth.py, sửa một bên thì sửa cả bên kia.
//!
//! Lòng miệng lấy từ viền trong của môi (478 điểm trên mặt). Trong đó răng là phần sáng và nhạt màu; lưỡi, lợi thì đỏ, khoảng trống thì tối. Mọi
//! ngưỡng so với da ngay quanh miệng của chính người đó nên ảnh tối, ảnh ám vàng vẫn đúng.
//!
//! Mặt quay nghiêng: bộ 478 điểm chỉ biết mặt thấy cả hai bên, nên răng do mô hình riêng teeth.onnx khoanh (Side, chạy ở ai/src/skin.rs), ở đây chỉ
//! lấy lại mép theo màu.
use crate::plane::{lab, percentile, Plane};
use crate::retouch::{grow, shave, step, Spot};

pub const OUTER: [usize; 20] = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185];
pub const INNER: [usize; 20] = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191];
const OPEN: f32 = 0.06; // hai mép môi trong cách nhau từ bấy nhiêu lần bề ngang miệng mới coi là hé
const SMALL: f32 = 14.0; // lòng miệng hẹp hơn mức này (điểm ảnh) thì bỏ qua
const LEAST: f32 = 0.10; // răng chiếm ít hơn phần này của lòng miệng: coi như không thấy
const CERTAIN: f32 = 7.5; // ngưỡng của điểm "chắc là răng", đặt theo 229 miệng đang hé trong ảnh của ban
const SKIN_B: f32 = 17.0; // da dưới ánh sáng trắng có b (Lab) khoảng này; lệch đi là ánh sáng ám màu
const WHITE: f32 = 3.0; // răng trắng tự nhiên vẫn hơi ngả vàng

/// Răng của một khuôn mặt.
pub struct Teeth {
    pub x: usize,
    pub y: usize,
    pub area: Plane, // 0..1
    skin_b: f32,
}

pub(crate) fn rgb([l, a, b]: [f32; 3]) -> [f32; 3] {
    let fy = (l + 16.0) / 116.0;
    let g = |f: f32| if f > 0.206893 { f * f * f } else { (f - 16.0 / 116.0) / 7.787 };
    let (x, y, z) = (g(fy + a / 500.0) * 0.950456, if l > 8.0 { fy * fy * fy } else { l / 903.3 }, g(fy - b / 200.0) * 1.088754);
    let show = |v: f32| if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 };
    [3.240479 * x - 1.53715 * y - 0.498535 * z, -0.969256 * x + 1.875991 * y + 0.041556 * z, 0.055648 * x - 0.204043 * y + 1.057311 * z].map(|v| show(v.clamp(0.0, 1.0)))
}

/// Đẩy mép của một vòng điểm ra ngoài d điểm ảnh.
fn swell(ring: &[Spot], d: f32) -> Vec<Spot> {
    let n = ring.len();
    let turn: f32 = (0..n).map(|i| { let (a, b) = (ring[i], ring[(i + 1) % n]); a[0] * b[1] - b[0] * a[1] }).sum::<f32>().signum();
    let out = |i: usize| -> Spot {
        let (a, b) = (ring[i % n], ring[(i + 1) % n]);
        let (x, y) = (b[0] - a[0], b[1] - a[1]);
        let l = x.hypot(y).max(1e-6);
        [y / l * turn, -x / l * turn]
    };
    (0..n).map(|i| {
        let (p, q) = (out(i + n - 1), out(i));
        let (x, y) = (p[0] + q[0], p[1] + q[1]);
        let l = (x * x + y * y).max(0.5); // góc nhọn thì không đẩy ra quá xa
        [ring[i][0] + 2.0 * d * x / l, ring[i][1] + 2.0 * d * y / l]
    }).collect()
}

/// Tô kín một vòng điểm, mép mềm: mỗi điểm ảnh nhận phần diện tích nằm trong vòng. OpenCV tô rộng ra chừng 0,65 điểm ảnh mỗi mép; các ngưỡng bên
/// dưới đặt theo cách tô đó nên ở đây cũng nới ra bấy nhiêu.
fn fill(ring: &[Spot], w: usize, h: usize) -> Vec<f32> {
    let ring = &swell(ring, 0.65);
    const ROWS: usize = 8;
    let mut out = vec![0f32; w * h];
    for y in 0..h {
        for s in 0..ROWS {
            let at = y as f32 - 0.5 + (s as f32 + 0.5) / ROWS as f32;
            let mut cuts: Vec<f32> = (0..ring.len()).filter_map(|i| {
                let (a, b) = (ring[i], ring[(i + 1) % ring.len()]);
                ((a[1] <= at) != (b[1] <= at)).then(|| a[0] + (at - a[1]) / (b[1] - a[1]) * (b[0] - a[0]))
            }).collect();
            cuts.sort_by(f32::total_cmp);
            for p in cuts.chunks_exact(2) {
                let (x0, x1) = (p[0] + 0.5, p[1] + 0.5); // điểm ảnh x phủ từ x tới x + 1
                for x in x0.max(0.0) as usize..(x1.max(0.0).ceil() as usize).min(w) {
                    out[y * w + x] += (x1.min(x as f32 + 1.0) - x0.max(x as f32)).max(0.0) / ROWS as f32;
                }
            }
        }
    }
    out
}

/// im: ô ảnh có khuôn mặt; pts: 478 điểm theo im. None: không thấy răng.
pub fn look(im: &Plane, pts: &[Spot]) -> Option<Teeth> {
    let gap = |a: usize, b: usize| (pts[a][0] - pts[b][0]).hypot(pts[a][1] - pts[b][1]);
    let wide = gap(78, 308);
    if wide < SMALL || gap(13, 14) < OPEN * wide {
        return None;
    }
    let ring = |ids: &[usize]| -> (Vec<Spot>, Spot) {
        let v: Vec<Spot> = ids.iter().map(|i| pts[*i]).collect();
        let n = v.len() as f32;
        let c = [v.iter().map(|p| p[0]).sum::<f32>() / n, v.iter().map(|p| p[1]).sum::<f32>() / n];
        (v, c)
    };
    let ((outer, co), (inner, ci)) = (ring(&OUTER), ring(&INNER));
    let edge = |k: usize, f: fn(f32, f32) -> f32, from: f32| outer.iter().map(|p| p[k]).fold(from, f);
    let pad = 0.35 * wide;
    let low = |k: usize| (edge(k, f32::min, f32::MAX) - pad).floor().max(0.0) as usize;
    let high = |k: usize, most: usize| ((edge(k, f32::max, f32::MIN) + pad).ceil().max(0.0) as usize + 1).min(most);
    let (x0, y0, x1, y1) = (low(0), low(1), high(0, im.w), high(1, im.h));
    if x1 < x0 + 8 || y1 < y0 + 6 {
        return None;
    }
    let (w, h) = (x1 - x0, y1 - y0);
    let grown = |v: &[Spot], c: Spot, kx: f32, ky: f32| -> Vec<Spot> { v.iter().map(|p| [c[0] + (p[0] - c[0]) * kx - x0 as f32, c[1] + (p[1] - c[1]) * ky - y0 as f32]).collect() };
    let hole = fill(&grown(&inner, ci, 1.03, 1.12), w, h); // viền điểm mốc hay lẹm vào chân răng
    let (lip, near) = (fill(&grown(&outer, co, 1.0, 1.0), w, h), fill(&grown(&outer, co, 1.3, 1.55), w, h));
    let raw: Vec<[f32; 3]> = im.cut(x0, y0, x1, y1).v.chunks_exact(3).map(|p| lab([p[0], p[1], p[2]].map(|v| v.clamp(0.0, 1.0)))).collect();
    let blur = (0.008 * wide).max(0.4) as f64;
    let [l, a, b]: [Vec<f32>; 3] = std::array::from_fn(|c| Plane::new(w, h, 1, raw.iter().map(|p| p[c]).collect()).blur(blur).v);

    let pick = |v: &[f32], f: &dyn Fn(usize) -> bool| -> Vec<f32> { v.iter().enumerate().filter(|(i, _)| f(*i)).map(|(_, v)| *v).collect() };
    let mid = |v: &[f32], f: &dyn Fn(usize) -> bool| percentile(&mut pick(v, f), 50.0);
    let count = |f: &dyn Fn(usize) -> bool| (0..w * h).filter(|i| f(*i)).count();
    let skin = |i: usize| near[i] > 0.9 && lip[i] < 0.05;
    let mouth = |i: usize| hole[i] > 0.6;
    let rim = |i: usize| lip[i] > 0.9 && hole[i] < 0.1;
    if count(&skin) < 12 || count(&mouth) < 12 || count(&rim) < 8 {
        return None;
    }
    let (ls, sa, sb) = (mid(&l, &skin), mid(&a, &skin), mid(&b, &skin));
    let mut light = pick(&l, &mouth);
    let (top, bar) = (percentile(&mut light.clone(), 92.0), percentile(&mut light, 60.0));
    let clear = |i: usize| mouth(i) && l[i] >= bar;
    let cool = percentile(&mut pick(&a, &clear), 40.0);
    let best = |i: usize| clear(i) && a[i] <= cool;
    let (pl, pa, pb) = (mid(&l, &best), mid(&a, &best), mid(&b, &best)); // màu của phần vừa sáng vừa nhạt nhất trong miệng
    let red = mid(&a, &rim).max(sa + 3.0); // môi, lợi, lưỡi đỏ cỡ này
    if top < 0.62 * ls || pa > sa + 0.55 * (red - sa) + 1.0 {
        return None; // trong miệng chỉ có khoảng tối hoặc lưỡi
    }
    // không nhạt màu hơn da, cũng không khác môi mấy: môi khép, hoặc điểm mốc đặt nhầm lên má
    if sa - pa + 0.5 * (sb - pb).max(0.0) < 2.0 && pl - ls < 8.0 && red - pa < 6.0 {
        return None;
    }
    let dark = percentile(&mut pick(&l, &|i| lip[i] > 0.5), 2.0); // chỗ tối nhất ở miệng; ảnh mù sương thì chỗ này cũng sáng
    let base = pa.min(sa);
    let m: Vec<f32> = (0..w * h).map(|i| {
        let bright = step(0.42, 0.68, l[i] / top.max(1.0)) * step(0.10, 0.42, (l[i] - dark) / (top - dark).max(4.0));
        hole[i] * bright * (1.0 - step(0.45, 0.95, (a[i] - base) / (red - base).max(5.0)))
    }).collect();
    let (size, share) = (m.iter().sum::<f32>(), m.iter().sum::<f32>() / hole.iter().sum::<f32>().max(1e-3));
    if share < LEAST {
        return None;
    }
    // chắc là răng thì mới nhận: khác hẳn màu môi, sáng cỡ da, chiếm nhiều phần miệng. Thà bỏ sót vài chiếc còn hơn quét trắng lên viền môi
    let mean = |v: &[f32]| v.iter().zip(&m).map(|(v, m)| v * m).sum::<f32>() / size;
    let columns = (0..w).filter(|x| (0..h).any(|y| m[y * w + x] > 0.5)).count().max(1) as f32;
    let score = red - mean(&a) + 10.0 * ((mean(&l) / ls.max(1.0)).min(1.1) - 0.8) + 8.0 * (share.min(0.5) - 0.25);
    if score < CERTAIN || size / columns / wide > 0.3 {
        return None;
    }
    let mut area = Plane::new(w, h, 1, m).blur((0.012 * wide).max(0.5) as f64);
    area.v.iter_mut().for_each(|v| *v = (*v * 1.12 - 0.06).clamp(0.0, 1.0));
    Some(Teeth { x: x0, y: y0, area, skin_b: sb })
}

pub const CELL: usize = 96; // cạnh ô quanh miệng đưa vào mô hình
pub const GRID: usize = 48; // cạnh bảng kết quả
const REACH: f32 = 0.30; // nửa cạnh ô theo chiều cao mặt

/// Mặt quay nghiêng: mô hình đã khoanh răng trên ô vuông quanh miệng. Toạ độ chia theo cạnh ảnh.
#[derive(Clone, Debug, PartialEq)]
pub struct Side {
    pub tall: f32,         // chiều cao mặt theo chiều cao ảnh
    pub points: [Spot; 5], // hai mắt, mũi, hai khoé miệng
    pub sure: Vec<u8>,     // GRID x GRID, độ chắc là răng
}

/// Ô vuông quanh miệng: (giữa ô, cos, sin, một điểm của ảnh thành mấy điểm của ô). Hai mắt nằm ngang; mặt nghiêng hẳn thì hai mắt sát nhau, để nguyên.
pub fn cell(p: &[Spot; 5], tall: f32) -> (Spot, f32, f32, f32) {
    let (dx, dy) = (p[1][0] - p[0][0], p[1][1] - p[0][1]);
    let turn = if dx.abs().max(dy.abs()) > 0.12 * tall { dy.atan2(dx) } else { 0.0 };
    let (sin, cos) = if turn.abs() < 40f32.to_radians() { turn.sin_cos() } else { (0.0, 1.0) };
    ([(p[3][0] + p[4][0]) / 2.0, (p[3][1] + p[4][1]) / 2.0], cos, sin, CELL as f32 / (2.0 * REACH * tall))
}

/// Như look, từ kết quả của mô hình. p, tall: năm điểm và chiều cao mặt theo điểm ảnh của im.
pub fn side(im: &Plane, p: &[Spot; 5], tall: f32, sure: &[u8]) -> Option<Teeth> {
    let (c, cos, sin, k) = cell(p, tall);
    let (half, long) = (CELL as f32 / 2.0, 0.75 * CELL as f32 / k);
    let low = |v: f32| (v - long).floor().max(0.0) as usize;
    let (x0, y0, all) = (low(c[0]), low(c[1]), (2.0 * long).ceil() as usize + 1);
    let (x1, y1) = ((x0 + all).min(im.w), (y0 + all).min(im.h));
    if x1 < x0 + 8 || y1 < y0 + 8 {
        return None;
    }
    let (w, h) = (x1 - x0, y1 - y0);
    let sure: Vec<f32> = (0..w * h).map(|i| {
        let (x, y) = (((i % w) + x0) as f32 - c[0], ((i / w) + y0) as f32 - c[1]);
        let at = |v: f32| (k * v + half + 0.5) * GRID as f32 / CELL as f32 - 0.5;
        let (u, v) = (at(cos * x + sin * y), at(cos * y - sin * x));
        let g = |x: f32, y: f32| if x < 0.0 || y < 0.0 || x >= GRID as f32 || y >= GRID as f32 { 0.0 } else { sure[y as usize * GRID + x as usize] as f32 / 255.0 };
        let (a, b, fx, fy) = (u.floor(), v.floor(), u - u.floor(), v - v.floor());
        (g(a, b) * (1.0 - fx) + g(a + 1.0, b) * fx) * (1.0 - fy) + (g(a, b + 1.0) * (1.0 - fx) + g(a + 1.0, b + 1.0) * fx) * fy
    }).collect();
    let raw: Vec<[f32; 3]> = im.cut(x0, y0, x1, y1).v.chunks_exact(3).map(|p| lab([p[0], p[1], p[2]].map(|v| v.clamp(0.0, 1.0)))).collect();
    let [l, a, b]: [Vec<f32>; 3] = std::array::from_fn(|c| Plane::new(w, h, 1, raw.iter().map(|p| p[c]).collect()).blur((0.25 / k).max(0.4) as f64).v);
    let of = |v: &[f32], f: &dyn Fn(usize) -> bool, q: f64| { let mut v: Vec<f32> = v.iter().enumerate().filter(|(i, _)| f(*i)).map(|(_, v)| *v).collect(); (!v.is_empty()).then(|| percentile(&mut v, q)) };
    // màu da: một mảng má phía sau khoé miệng
    let mid = |i: usize, j: usize| [(p[i][0] + p[j][0]) / 2.0 - x0 as f32, (p[i][1] + p[j][1]) / 2.0 - y0 as f32];
    let (eye, lip) = (mid(0, 1), mid(3, 4));
    let back = (eye[0] + lip[0] - 2.0 * (p[2][0] - x0 as f32)).signum();
    let (cx, cy, r) = ((eye[0] + 2.0 * lip[0]) / 3.0 + back * 0.12 * tall, (eye[1] + 2.0 * lip[1]) / 3.0, 0.05 * tall);
    let cheek = |i: usize| ((i % w) as f32 - cx).abs() <= r && ((i / w) as f32 - cy).abs() <= r;
    let skin = [of(&a, &cheek, 50.0).unwrap_or(14.0), of(&b, &cheek, 50.0).unwrap_or(SKIN_B)];
    // mô hình chỉ khoanh chừng: mép thật lấy theo màu, bỏ kẽ tối, lợi và môi đỏ
    let core = |i: usize| sure[i] > 0.7;
    let (top, bar) = (of(&l, &core, 85.0)?, of(&l, &core, 50.0)?);
    let clear = |i: usize| core(i) && l[i] >= bar;
    let tone = [of(&a, &clear, 50.0)?, of(&b, &clear, 50.0)?];
    let near = grow(&sure.iter().map(|v| *v > 0.5).collect::<Vec<_>>(), w, h, (2.5 / k).max(1.0) as usize);
    let red = of(&a, &|i| near[i], 92.0)?.max(tone[0] + 6.0);
    let far = |i: usize, c: [f32; 2]| ((a[i] - c[0]) / 9.0).hypot((b[i] - c[1]) / 13.0);
    let fit: Vec<f32> = (0..w * h).map(|i| step(0.42, 0.68, l[i] / top.max(1.0)) * (1.0 - step(0.35, 0.8, (a[i] - tone[0]) / (red - tone[0]))) * (1.0 - step(1.0, 1.7, far(i, tone)))).collect();
    let mut m: Vec<f32> = (0..w * h).map(|i| step(0.15, 0.5, sure[i]) * fit[i]).collect();
    let seed: Vec<bool> = m.iter().map(|v| *v > 0.5).collect();
    let mut todo: Vec<usize> = (0..w * h).filter(|i| seed[*i]).collect();
    if todo.is_empty() {
        return None;
    }
    // răng cửa nhô ra trước hay bị sót: lan về phía trước sang phần liền kề, giống màu răng hơn hẳn màu da. Vệt mảnh là viền môi bắt sáng, không
    // phải răng. Lan quá rộng nghĩa là nền hay áo cũng màu đó: thôi
    let (count, middle) = (todo.len(), todo.iter().map(|i| (i % w) as f32).sum::<f32>() / todo.len() as f32);
    let near = grow(&seed, w, h, (0.085 * CELL as f32 / k).max(1.0) as usize);
    let like: Vec<bool> = (0..w * h).map(|i| seed[i] || near[i] && ((i % w) as f32 - middle) * back < 0.0 && fit[i] > 0.6 && far(i, tone) < 0.8 && far(i, tone) + 0.5 < far(i, skin)).collect();
    let r = (1.3 / k).round().max(1.0) as usize;
    let like = grow(&shave(&like, w, h, r), w, h, r);
    let mut seen = seed;
    let mut more = vec![];
    while let Some(i) = todo.pop() {
        for j in [(i % w > 0).then(|| i - 1), (i % w + 1 < w).then_some(i + 1), i.checked_sub(w), (i + w < w * h).then_some(i + w)].into_iter().flatten() {
            if like[j] && !seen[j] {
                seen[j] = true;
                more.push(j);
                todo.push(j);
            }
        }
    }
    if (more.len() as f32) < 0.9 * count as f32 {
        more.iter().for_each(|i| m[*i] = m[*i].max(fit[*i]));
    }
    let mut area = Plane::new(w, h, 1, m).blur((0.3 / k).max(0.5) as f64);
    area.v.iter_mut().for_each(|v| *v = (*v * 1.12 - 0.06).clamp(0.0, 1.0));
    Some(Teeth { x: x0, y: y0, area, skin_b: skin[1] })
}

impl Teeth {
    /// Làm trắng ngay trên ảnh. (x, y): góc của ô mà look đã nhìn, trên ảnh này; amount, light: 0..1.
    pub fn whiten(&self, im: &mut Plane, x: usize, y: usize, amount: f32, light: f32) {
        let cast = (0.55 * (self.skin_b - SKIN_B)).clamp(-5.0, 9.0); // ảnh ám vàng: răng trắng cũng hơi vàng theo, không thì hoá xanh
        for (row, m) in self.area.v.chunks_exact(self.area.w).enumerate() {
            let line = &mut im.v[((y + self.y + row) * im.w + x + self.x) * 3..][..self.area.w * 3];
            for (p, m) in line.chunks_exact_mut(3).zip(m).filter(|t| *t.1 > 0.0) {
                let k = m * amount;
                let [l, a, b] = lab([p[0], p[1], p[2]].map(|v| v.clamp(0.0, 1.0)));
                let new = rgb([l + k * light * 24.0 * (1.0 - l / 100.0) * step(8.0, 45.0, l), a - k * 0.6 * (a - 0.5), b - k * 0.9 * (b - WHITE - cast).max(0.0)]);
                p.copy_from_slice(&new);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Miệng vẽ tay: da, môi đỏ, lòng miệng có hàm răng ngả vàng và khe tối.
    fn mouth(open: f32) -> (Plane, Vec<Spot>) {
        let mut im = Plane::new(240, 160, 3, [0.75, 0.56, 0.46].repeat(240 * 160));
        let inside = |x: usize, y: usize, a: f32, b: f32| ((x as f32 - 120.0) / a).powi(2) + ((y as f32 - 80.0) / b).powi(2) < 1.0;
        for (i, p) in im.v.chunks_exact_mut(3).enumerate() {
            let (x, y) = (i % 240, i / 240);
            if inside(x, y, 80.0, 40.0) { p.copy_from_slice(&[0.72, 0.3, 0.3]) }
            if inside(x, y, 60.0, 22.0 * open) { p.copy_from_slice(&[0.15, 0.06, 0.06]) }
            if inside(x, y, 56.0, 18.0 * open) && y < 86 { p.copy_from_slice(&[0.85, 0.78, 0.58]) }
        }
        let mut pts = vec![[0.0; 2]; 478];
        for (ring, a, b) in [(OUTER, 80.0, 40.0), (INNER, 60.0, 22.0 * open)] {
            for (k, i) in ring.iter().enumerate() {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 20.0).sin_cos();
                pts[*i] = [120.0 - a * c, 80.0 + b * s];
            }
        }
        (im, pts)
    }

    #[test]
    fn teeth_turn_white_and_lips_stay() {
        let (im, pts) = mouth(1.0);
        let (t, mut out) = (look(&im, &pts).expect("thấy răng"), im.clone());
        t.whiten(&mut out, 0, 0, 1.0, 0.5);
        let at = |p: &Plane, x: usize, y: usize| [0, 1, 2].map(|c| p.v[(y * 240 + x) * 3 + c]);
        assert!(at(&out, 120, 78)[2] > 0.70, "răng hết vàng: {:?}", at(&out, 120, 78));
        for (x, y) in [(120, 115), (30, 20)] {
            assert_eq!(at(&out, x, y), at(&im, x, y), "môi, da giữ nguyên");
        }
    }

    #[test]
    fn a_closed_mouth_has_no_teeth() {
        let (im, pts) = mouth(0.1);
        assert!(look(&im, &pts).is_none());
    }
}
