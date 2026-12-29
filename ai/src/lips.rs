//! Môi của từng khuôn mặt, để trắng da giữ sắc môi. Cùng cách làm với autoedit/ai/lips.py và landmarks trong autoedit/ai/faceai.py.
use rayon::prelude::*;
use crate::{face::Face, warp, Dots, Net, Res};
use ces_core::plane::{lab, percentile, Plane};

const SIZE: usize = 256;
const OUTER: [usize; 20] = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185];
const INNER: [usize; 20] = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191];

type Spot = [f32; 2];

/// 478 điểm trên mặt (toạ độ ảnh) và độ tin.
pub fn points(net: &Net, rgb: &Plane, f: &Face, many: bool) -> Res<(Vec<Spot>, f32)> {
    let (p, sure) = at(net, rgb, f, many)?;
    Ok((p.into_iter().map(|p| [p[0], p[1]]).collect(), sure))
}

/// Như points, kèm chiều sâu của từng mốc.
pub(crate) fn depth(net: &Net, rgb: &impl Dots, f: &Face) -> Res<(Vec<[f32; 3]>, f32)> {
    at(net, rgb, f, false)
}

fn at(net: &Net, rgb: &impl Dots, f: &Face, many: bool) -> Res<(Vec<[f32; 3]>, f32)> {
    let [x, y, w, h] = f.at;
    let [a, b] = [f.points[0], f.points[1]];
    let (sin, cos) = (b[1] - a[1]).atan2(b[0] - a[0]).sin_cos();
    let k = w.max(h) * 1.5 / SIZE as f32;
    let (cx, cy, half) = (x + w / 2.0, y + h / 2.0, SIZE as f32 / 2.0);
    let t = [cos * k, -sin * k, cx - (cos - sin) * k * half, sin * k, cos * k, cy - (sin + cos) * k * half];
    let tile = warp(rgb, t, SIZE, SIZE);
    let planes = (0..3).flat_map(|c| tile.v.iter().skip(c).step_by(3).map(|v| v.clamp(0.0, 1.0)).collect::<Vec<_>>()).collect();
    let out = net.go([1, 3, SIZE, SIZE], planes, &["points", "sure"], many)?;
    let p = out[0].chunks_exact(3).map(|p| [t[0] * p[0] + t[1] * p[1] + t[2], t[3] * p[0] + t[4] * p[1] + t[5], p[2]]).collect();
    Ok((p, 1.0 / (1.0 + (-out[1][0]).exp())))
}

/// Môi đoán từ hai khoé miệng.
fn oval(f: &Face) -> Vec<Spot> {
    let (a, b) = (f.points[3], f.points[4]);
    let (dx, dy) = ((b[0] - a[0]) / 2.0, (b[1] - a[1]) / 2.0);
    (0..24)
        .map(|i| {
            let (sin, cos) = (i as f32 / 23.0 * std::f32::consts::TAU).sin_cos();
            [(a[0] + b[0]) / 2.0 + 1.05 * dx * cos - 0.42 * dy * sin, (a[1] + b[1]) / 2.0 + 1.05 * dy * cos + 0.42 * dx * sin]
        })
        .collect()
}

/// Tô đa giác lên khung w x h có góc ở (x0, y0). Mép mềm và lấn ra nửa điểm ảnh, như fillPoly của OpenCV.
fn fill(ring: &[Spot], x0: f32, y0: f32, w: usize, h: usize) -> Plane {
    let v = (0..w * h)
        .map(|i| {
            let (x, y) = (x0 + (i % w) as f32, y0 + (i / w) as f32);
            let (mut near, mut inside) = (f32::MAX, false);
            for (a, b) in ring.iter().zip(ring.iter().cycle().skip(1)) {
                let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
                let t = (((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy).max(1e-9)).clamp(0.0, 1.0);
                near = near.min((a[0] + t * dx - x).hypot(a[1] + t * dy - y));
                inside ^= (a[1] <= y) != (b[1] <= y) && x < a[0] + (y - a[1]) / dy * dx;
            }
            (1.0 + if inside { near } else { -near }).clamp(0.0, 1.0)
        })
        .collect();
    Plane::new(w, h, 1, v)
}

/// Miệng có đang bị che không: khẩu trang, bàn tay, vạt áo, đầu người đứng trước. Mốc mặt vẫn được đặt lên chỗ bị che như thường, nên phải xem
/// quanh miệng (nhân trung, cằm) có đúng là da của mặt này không. ring: viền môi; skin: vùng da AI đã khoanh.
fn covered(rgb: &Plane, f: &Face, ring: &[Spot], skin: &[f32]) -> bool {
    let (a, b) = (f.points[3], f.points[4]);
    let long = (b[0] - a[0]).hypot(b[1] - a[1]).max(1e-3);
    let u = [(b[0] - a[0]) / long, (b[1] - a[1]) / long];
    let ends = |p: &[Spot], k: usize| p.iter().fold((f32::MAX, f32::MIN), |m, p| (m.0.min(p[k]), m.1.max(p[k])));
    let c = [0, 1].map(|k| { let (lo, hi) = ends(ring, k); (lo + hi) / 2.0 });
    // nới viền môi ra: theo chiều ngang của miệng, theo chiều dọc
    let wide = |along: f32, up: f32| -> Vec<Spot> {
        ring.iter().map(|p| { let (x, y) = (p[0] - c[0], p[1] - c[1]); let (s, t) = ((x * u[0] + y * u[1]) * along, (y * u[0] - x * u[1]) * up); [c[0] + s * u[0] - t * u[1], c[1] + s * u[1] + t * u[0]] }).collect()
    };
    let outer = wide(1.25, 2.4);
    let ((ax, bx), (ay, by)) = (ends(&outer, 0), ends(&outer, 1));
    let (x0, y0) = (ax.floor().max(0.0) as usize, ay.floor().max(0.0) as usize);
    let (x1, y1) = ((bx.max(0.0) as usize + 1).min(rgb.w), (by.max(0.0) as usize + 1).min(rgb.h));
    if x1 <= x0 || y1 <= y0 {
        return true;
    }
    let [outer, inner, lip] = [&outer[..], &wide(1.1, 1.25)[..], ring].map(|r| fill(r, x0 as f32, y0 as f32, x1 - x0, y1 - y0).v);
    let at = |i: usize| (y0 + i / (x1 - x0)) * rgb.w + x0 + i % (x1 - x0);
    let around: Vec<usize> = (0..outer.len()).filter(|i| outer[*i] > 0.5 && inner[*i] < 0.5).map(at).collect();
    if around.is_empty() || around.iter().map(|i| skin[*i]).sum::<f32>() / (around.len() as f32) < 0.5 {
        return true;
    }
    // vài khẩu trang bị nhận nhầm là da: nhìn màu. Quanh miệng một màu với môi, mà khác hẳn màu da ở mắt, mũi
    let mid = |v: &[usize]| -> [f32; 3] {
        let v: Vec<[f32; 3]> = v.iter().map(|i| lab([0, 1, 2].map(|k| rgb.v[i * 3 + k].clamp(0.0, 1.0)))).collect();
        std::array::from_fn(|k| percentile(&mut v.iter().map(|v| v[k]).collect::<Vec<_>>(), 50.0))
    };
    let [x, y, w, h] = f.at;
    let span = |a: f32, b: f32, n: usize| (a.max(0.0) as usize).min(n)..(b.max(0.0) as usize + 1).min(n);
    let above: Vec<usize> = span(y + 0.12 * h, y + 0.55 * h, rgb.h).flat_map(|y| span(x + 0.25 * w, x + 0.75 * w, rgb.w).map(move |x| y * rgb.w + x)).filter(|i| skin[*i] > 0.5).collect();
    let lip: Vec<usize> = (0..lip.len()).filter(|i| lip[*i] > 0.5).map(at).collect();
    if above.len() < 6 || lip.is_empty() {
        return false;
    }
    let (lip, near, face) = (mid(&lip), mid(&around), mid(&above));
    let far = |a: [f32; 3], b: [f32; 3]| (a[1] - b[1]).hypot(a[2] - b[2]);
    far(lip, near).hypot(0.4 * (lip[0] - near[0])) < 4.0 && (far(near, face) > (0.6 * face[1].hypot(face[2])).max(10.0) || near[0] < 0.45 * face[0])
}

/// -> (miệng, môi), mỗi cái w x h số 0..1. Miệng gồm cả răng khi đang há; môi thì không. Miệng bị che thì không có gì. skin: vùng da của cả ảnh.
pub fn find(net: &Net, rgb: &Plane, faces: &[Face], skin: &[f32]) -> Res<(Vec<f32>, Vec<f32>)> {
    let (mut mouth, mut lips) = (vec![0f32; rgb.w * rgb.h], vec![0f32; rgb.w * rgb.h]);
    let faces: Vec<&Face> = faces.iter().filter(|f| f.at[2] >= 16.0).collect();
    let seen = faces.par_iter().map(|f| points(net, rgb, f, faces.len() > 2)).collect::<Res<Vec<_>>>()?;
    for (f, (p, sure)) in faces.into_iter().zip(seen) {
        let sure = sure > 0.4;
        let rings = if sure { vec![OUTER.map(|i| p[i]).to_vec(), INNER.map(|i| p[i]).to_vec()] } else { vec![oval(f)] };
        if covered(rgb, f, &rings[0], skin) {
            continue;
        }
        let ends = |k: usize| rings[0].iter().fold((f32::MAX, f32::MIN), |m, p| (m.0.min(p[k]), m.1.max(p[k])));
        let ((ax, bx), (ay, by)) = (ends(0), ends(1));
        let (x0, y0) = ((ax.floor() - 6.0).max(0.0) as usize, (ay.floor() - 6.0).max(0.0) as usize);
        let (x1, y1) = (((bx.ceil() + 7.0).max(0.0) as usize).min(rgb.w), ((by.ceil() + 7.0).max(0.0) as usize).min(rgb.h));
        if x1 < x0 + 3 || y1 < y0 + 3 {
            continue;
        }
        let soft = (0.015 * f.at[2]).max(0.6) as f64;
        let drawn: Vec<Plane> = rings.iter().map(|r| fill(r, x0 as f32, y0 as f32, x1 - x0, y1 - y0).blur(soft)).collect();
        for i in 0..drawn[0].v.len() {
            let at = (y0 + i / drawn[0].w) * rgb.w + x0 + i % drawn[0].w;
            let whole = drawn[0].v[i];
            mouth[at] = mouth[at].max(whole);
            lips[at] = lips[at].max(if sure { (whole - drawn[1].v[i]).clamp(0.0, 1.0) } else { 0.8 * whole });
        }
    }
    Ok((mouth, lips))
}
