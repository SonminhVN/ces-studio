//! Người đứng sát mép dưới có thấy đủ hai bàn chân không. Cùng cách làm với autoedit/ai/pose.py.
use crate::{Net, Res};
use ces_core::{cull::Box4, plane::Plane};

const SIZE: usize = 256;
const TOES: [usize; 2] = [31, 32];
const CENTRE: usize = 33;
const TOP: usize = 34; // tâm hông, điểm trên vòng tròn ôm cả người

/// Kết quả một lượt nhìn: các điểm (x, y, độ thấy rõ) trên ảnh, độ tin, vùng người trên ô, phép đổi ô -> ảnh.
struct Look {
    points: Vec<[f32; 3]>,
    sure: f32,
    body: Vec<f32>,
    turn: [f32; 6],
}

fn look(net: &Net, rgb: &Plane, (cx, cy): (f32, f32), half: f32, angle: f32) -> Res<Look> {
    let (s, (sin, cos)) = (2.0 * half / SIZE as f32, angle.sin_cos());
    let m = [cos * s, -sin * s, sin * s, cos * s];
    let mid = SIZE as f32 / 2.0;
    let t = [m[0], m[1], cx - (m[0] + m[1]) * mid, m[2], m[3], cy - (m[2] + m[3]) * mid];
    let mut x = Vec::with_capacity(SIZE * SIZE * 3);
    let at = |x: isize, y: isize, c: usize| {
        if x < 0 || y < 0 || x >= rgb.w as isize || y >= rgb.h as isize { 0.0 } else { rgb.v[(y as usize * rgb.w + x as usize) * 3 + c] }
    };
    for v in 0..SIZE {
        for u in 0..SIZE {
            let (u, v) = (u as f32, v as f32);
            // toạ độ làm tròn tới 1/32 điểm như OpenCV
            let (px, py) = (((t[0] * u + t[1] * v + t[2]) * 32.0).round() / 32.0, ((t[3] * u + t[4] * v + t[5]) * 32.0).round() / 32.0);
            let (fx, fy) = (px - px.floor(), py - py.floor());
            let (ix, iy) = (px.floor() as isize, py.floor() as isize);
            for c in 0..3 {
                let a = at(ix, iy, c) * (1.0 - fx) + at(ix + 1, iy, c) * fx;
                let b = at(ix, iy + 1, c) * (1.0 - fx) + at(ix + 1, iy + 1, c) * fx;
                x.push((a * (1.0 - fy) + b * fy).clamp(0.0, 1.0));
            }
        }
    }
    let mut out = net.run([1, SIZE, SIZE, 3], x, &["Identity", "Identity_1", "Identity_2"])?;
    let (body, sure) = (out.pop().unwrap(), out.pop().unwrap()[0]);
    let points = out[0].chunks_exact(5).map(|p| [t[0] * p[0] + t[1] * p[1] + t[2], t[3] * p[0] + t[4] * p[1] + t[5], 1.0 / (1.0 + (-p[3]).exp())]).collect();
    Ok(Look { points, sure, body, turn: t })
}

pub fn feet_shown(net: &Net, rgb: &Plane, b: Box4) -> Res<bool> {
    let (w, h) = (rgb.w as f32, rgb.h as f32);
    let (x, y, bw, bh) = (b[0] * w, b[1] * h, b[2] * w, b[3] * h);
    let long = bw.max(bh);
    let mut got = look(net, rgb, (x + bw / 2.0, y + bh / 2.0), 0.6 * long, 0.0)?;
    if got.sure < 0.3 {
        return Ok(false);
    }
    let (c, t) = (got.points[CENTRE], got.points[TOP]);
    let (vx, vy) = (t[0] - c[0], t[1] - c[1]);
    let r = vx.hypot(vy);
    if 0.25 * long < r && r < 1.5 * long {
        let again = look(net, rgb, (c[0], c[1]), 1.2 * r, vx.atan2(-vy))?;
        if again.sure >= 0.3 {
            got = again;
        }
    }
    let toes = TOES.map(|i| got.points[i]);
    if toes[0][1].max(toes[1][1]) >= h || toes[0][2].max(toes[1][2]) < 0.75 {
        return Ok(false);
    }
    // thân người có chạm hàng điểm ảnh cuối không
    let [a, b2, c2, d, e, f] = got.turn;
    let det = a * e - b2 * d;
    let (from, to) = (b[0].max(0.0) * w, (b[0] + b[2]).min(1.0) * w - 1.0);
    Ok(!(0..64).any(|i| {
        let (px, py) = (from + (to - from) * i as f32 / 63.0 - c2, h - 3.0 - f);
        let (u, v) = (((e * px - b2 * py) / det).round_ties_even(), ((a * py - d * px) / det).round_ties_even());
        let n = SIZE as f32;
        u >= 0.0 && u < n && v >= 0.0 && v < n && got.body[v as usize * SIZE + u as usize] > 0.0
    }))
}
