//! Người trong ảnh, và khuôn mặt của từng người. Cùng cách làm với autoedit/ai/people.py.
use crate::{thin, Net, Res};
use ces_core::{cull::Box4, plane::Plane};

const SIZE: usize = 416;
pub const SURE: f32 = 0.35;

fn four(v: f32) -> f32 {
    (v * 1e4).round_ties_even() / 1e4
}

/// Chạy mô hình một lượt. -> đầu ra thô và tỉ lệ thu nhỏ, cho `boxes`.
pub fn forward(net: &Net, rgb: &Plane) -> Res<(Vec<f32>, f32)> {
    let r = (SIZE as f64 / rgb.h as f64).min(SIZE as f64 / rgb.w as f64);
    let small = rgb.stretch(((rgb.w as f64 * r) as usize).max(1), ((rgb.h as f64 * r) as usize).max(1));
    let mut x = vec![114f32; 3 * SIZE * SIZE];
    for y in 0..small.h {
        for (i, p) in small.v[y * small.w * 3..][..small.w * 3].chunks_exact(3).enumerate() {
            for c in 0..3 {
                x[(2 - c) * SIZE * SIZE + y * SIZE + i] = p[c] * 255.0; // mô hình nhận xanh dương trước
            }
        }
    }
    Ok((net.run([1, 3, SIZE, SIZE], x, &["output"])?.remove(0), r as f32))
}

/// Khung (theo điểm ảnh) và điểm của các vật thuộc một lớp COCO, đã bỏ khung trùng, điểm cao trước.
pub fn boxes((out, r): &(Vec<f32>, f32), class: usize, least: f32) -> Vec<(Box4, f32)> {
    let (mut boxes, mut sure, mut at) = (vec![], vec![], 0);
    for step in [8, 16, 32] {
        let n = SIZE / step;
        for y in 0..n {
            for x in 0..n {
                let o = &out[at..at + 85];
                at += 85;
                let s = o[4] * o[5 + class];
                if s > least {
                    let k = step as f32;
                    let (w, h) = (o[2].clamp(-10.0, 10.0).exp() * k, o[3].clamp(-10.0, 10.0).exp() * k);
                    boxes.push([((o[0] + x as f32) * k - w / 2.0) / r, ((o[1] + y as f32) * k - h / 2.0) / r, w / r, h / r]);
                    sure.push(s);
                }
            }
        }
    }
    thin(&boxes, &sure, 0.45).into_iter().map(|i| (boxes[i], sure[i])).collect()
}

/// -> (khung chuẩn hoá, độ chắc) của từng người.
pub fn detect(net: &Net, rgb: &Plane) -> Res<Vec<(Box4, f32)>> {
    let (w, h) = (rgb.w as f32, rgb.h as f32);
    Ok(boxes(&forward(net, rgb)?, 0, SURE)
        .into_iter()
        .filter_map(|([x, y, bw, bh], sure)| {
            let (x0, y0, x1, y1) = ((x / w).max(0.0), (y / h).max(0.0), ((x + bw) / w).min(1.0), ((y + bh) / h).min(1.0));
            (x1 > x0 && y1 > y0).then(|| ([four(x0), four(y0), four(x1 - x0), four(y1 - y0)], sure))
        })
        .collect())
}

/// Mặt của một người: mặt đã dò được nằm ở phần đầu, không thì mảng da lớn nhất ở đó.
pub fn face_of(rgb: &Plane, [x, y, w, h]: Box4, faces: &[Box4]) -> Option<Box4> {
    let head = h * 0.2;
    if let Some(f) = faces.iter().find(|f| {
        let (cx, cy) = (f[0] + f[2] / 2.0, f[1] + f[3] / 2.0);
        x <= cx && cx <= x + w && y - h * 0.03 <= cy && cy <= y + head && f[3] < h * 0.35
    }) {
        return Some(f.map(four));
    }
    let (pw, ph) = (rgb.w as f32, rgb.h as f32);
    let (x0, x1, y0, y1) = ((x * pw) as usize, (((x + w) * pw) as usize).min(rgb.w), (y * ph) as usize, (((y + head) * ph) as usize).min(rgb.h));
    let area = (0.13 * h * ph).powi(2);
    if x1 < x0 + 8 || y1 < y0 + 8 || area < 150.0 {
        return None;
    }
    let (cw, ch) = (x1 - x0, y1 - y0);
    let mut skin: Vec<bool> = (0..cw * ch).map(|i| is_skin(&rgb.v[((y0 + i / cw) * rgb.w + x0 + i % cw) * 3..][..3])).collect();
    let mut best = (0usize, [0usize; 4]);
    let mut todo = vec![];
    for i in 0..cw * ch {
        if !std::mem::take(&mut skin[i]) {
            continue;
        }
        todo.push(i);
        let (mut n, mut b) = (0, [cw, ch, 0, 0]);
        while let Some(i) = todo.pop() {
            let (px, py) = (i % cw, i / cw);
            n += 1;
            b = [b[0].min(px), b[1].min(py), b[2].max(px), b[3].max(py)];
            for ny in py.saturating_sub(1)..(py + 2).min(ch) {
                for nx in px.saturating_sub(1)..(px + 2).min(cw) {
                    if std::mem::take(&mut skin[ny * cw + nx]) {
                        todo.push(ny * cw + nx);
                    }
                }
            }
        }
        if n > best.0 {
            best = (n, b);
        }
    }
    if (best.0 as f32) < area * 0.45 {
        return None;
    }
    let [a, b, c, d] = best.1;
    Some([(x0 + a) as f32 / pw, (y0 + b) as f32 / ph, (c - a + 1) as f32 / pw, (d - b + 1) as f32 / ph].map(four))
}

fn is_skin(p: &[f32]) -> bool {
    let [r, g, b] = [0, 1, 2].map(|i| (p[i].clamp(0.0, 1.0) * 255.0) as i32);
    let y = (r * 4899 + g * 9617 + b * 1868 + 8192) >> 14;
    let half = (128 << 14) + 8192;
    let (cr, cb) = (((r - y) * 11682 + half) >> 14, ((b - y) * 9241 + half) >> 14);
    if !(135..=180).contains(&cr) || !(80..=130).contains(&cb) || y <= 50 {
        return false;
    }
    let (top, low) = (r.max(g).max(b), r.min(g).min(b));
    let d = (top - low) as f32;
    let sat = d * 255.0 / top.max(1) as f32;
    let hue = match top {
        _ if d == 0.0 => 0.0,
        t if t == r => 30.0 * (g - b) as f32 / d,
        t if t == g => 60.0 + 30.0 * (b - r) as f32 / d,
        _ => 120.0 + 30.0 * (r - g) as f32 / d,
    };
    let hue = if hue < 0.0 { hue + 180.0 } else { hue };
    hue.round() <= 25.0 && sat.round() >= 40.0
}
