//! Người đứng sát mép dưới có thấy đủ hai bàn chân không. Cùng cách làm với autoedit/ai/pose.py.
use crate::{warp, Net, Res};
use ces_core::{cull::Box4, plane::Plane};

const SIZE: usize = 256;
const TOES: [usize; 2] = [31, 32];
const CENTRE: usize = 33;
const TOP: usize = 34; // tâm hông, điểm trên vòng tròn ôm cả người

/// Kết quả một lượt nhìn: các điểm (x, y, độ thấy rõ) trên ảnh, độ tin, vùng người trên ô, phép đổi ô -> ảnh.
pub struct Look {
    pub points: Vec<[f32; 3]>,
    sure: f32,
    body: Vec<f32>,
    turn: [f32; 6],
}

impl Look {
    /// Điểm trên ảnh -> chỗ của nó trên ô.
    fn place(&self, x: f32, y: f32) -> (f32, f32) {
        let [a, b, c, d, e, f] = self.turn;
        let (det, x, y) = (a * e - b * d, x - c, y - f);
        ((e * x - b * y) / det, (a * y - d * x) / det)
    }
    /// Điểm này của ảnh có thuộc cơ thể không.
    pub fn inside(&self, x: f32, y: f32) -> bool {
        let (u, v) = self.place(x, y);
        let n = SIZE as f32 - 1.0;
        if u < 0.0 || v < 0.0 || u >= n || v >= n { return false }
        let (i, fx, fy) = (v as usize * SIZE + u as usize, u.fract(), v.fract());
        let (a, b) = (self.body[i] + (self.body[i + 1] - self.body[i]) * fx, self.body[i + SIZE] + (self.body[i + SIZE + 1] - self.body[i + SIZE]) * fx);
        a + (b - a) * fy > 0.0
    }
}

fn look(net: &Net, rgb: &Plane, (cx, cy): (f32, f32), half: f32, angle: f32) -> Res<Look> {
    let (s, (sin, cos)) = (2.0 * half / SIZE as f32, angle.sin_cos());
    let m = [cos * s, -sin * s, sin * s, cos * s];
    let mid = SIZE as f32 / 2.0;
    let t = [m[0], m[1], cx - (m[0] + m[1]) * mid, m[2], m[3], cy - (m[2] + m[3]) * mid];
    let x = warp(rgb, t, SIZE, SIZE).v.iter().map(|v| v.clamp(0.0, 1.0)).collect();
    let mut out = net.run([1, SIZE, SIZE, 3], x, &["Identity", "Identity_1", "Identity_2"])?;
    let (body, sure) = (out.pop().unwrap(), out.pop().unwrap()[0]);
    let points = out[0].chunks_exact(5).map(|p| [t[0] * p[0] + t[1] * p[1] + t[2], t[3] * p[0] + t[4] * p[1] + t[5], 1.0 / (1.0 + (-p[3]).exp())]).collect();
    Ok(Look { points, sure, body, turn: t })
}

/// Các khớp (x, y trên ảnh) của người ở giữa ô vuông tâm `at`, nửa cạnh `half`, và độ tin.
pub fn joints(net: &Net, rgb: &Plane, at: (f32, f32), half: f32) -> Res<(Vec<[f32; 2]>, f32)> {
    let got = look(net, rgb, at, half, 0.0)?;
    Ok((got.points.iter().map(|p| [p[0], p[1]]).collect(), got.sure))
}

/// Dáng của người trong khung b (chuẩn hoá). None: mô hình không chắc đó là người.
pub fn find(net: &Net, rgb: &Plane, b: Box4) -> Res<Option<Look>> {
    let (w, h) = (rgb.w as f32, rgb.h as f32);
    let (x, y, bw, bh) = (b[0] * w, b[1] * h, b[2] * w, b[3] * h);
    let long = bw.max(bh);
    let mut got = look(net, rgb, (x + bw / 2.0, y + bh / 2.0), 0.6 * long, 0.0)?;
    if got.sure < 0.3 {
        return Ok(None);
    }
    let (c, t) = (got.points[CENTRE], got.points[TOP]);
    let (vx, vy) = (t[0] - c[0], t[1] - c[1]);
    let r = vx.hypot(vy);
    if 0.25 * long < r && r < 1.5 * long {
        // lượt hai: ô đặt đúng tâm hông, xoay cho người đứng thẳng
        let again = look(net, rgb, (c[0], c[1]), 1.2 * r, vx.atan2(-vy))?;
        if again.sure >= 0.3 {
            got = again;
        }
    }
    Ok(Some(got))
}

pub fn feet_shown(net: &Net, rgb: &Plane, b: Box4) -> Res<bool> {
    let (w, h) = (rgb.w as f32, rgb.h as f32);
    let Some(got) = find(net, rgb, b)? else { return Ok(false) };
    let toes = TOES.map(|i| got.points[i]);
    if toes[0][1].max(toes[1][1]) >= h || toes[0][2].max(toes[1][2]) < 0.75 {
        return Ok(false);
    }
    // thân người có chạm hàng điểm ảnh cuối không
    let (from, to) = (b[0].max(0.0) * w, (b[0] + b[2]).min(1.0) * w - 1.0);
    Ok(!(0..64).any(|i| {
        let (u, v) = got.place(from + (to - from) * i as f32 / 63.0, h - 3.0);
        let (u, v, n) = (u.round_ties_even(), v.round_ties_even(), SIZE as f32);
        u >= 0.0 && u < n && v >= 0.0 && v < n && got.body[v as usize * SIZE + u as usize] > 0.0
    }))
}
