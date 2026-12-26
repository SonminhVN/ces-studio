//! Dò mặt bằng YuNet. Cùng cách làm với autoedit/ai/faceai.py.
use crate::{thin, Net, Res};
use ces_core::plane::Plane;

const NAMES: [&str; 12] = ["cls_8", "obj_8", "bbox_8", "kps_8", "cls_16", "obj_16", "bbox_16", "kps_16", "cls_32", "obj_32", "bbox_32", "kps_32"];

/// Một khuôn mặt, theo điểm ảnh: khung (x, y, rộng, cao); hai mắt, mũi, hai khoé miệng.
#[derive(Clone, Copy, Debug)]
pub struct Face {
    pub at: [f32; 4],
    pub points: [[f32; 2]; 5],
}

/// File mô hình ghi cứng ảnh vào 320 x 320 dù mạng chạy được mọi cỡ: đổi hai con số đó (protobuf, dim_value) thành cỡ tuỳ ý (dim_param).
pub fn any_size(mut data: Vec<u8>) -> Vec<u8> {
    const FIXED: [u8; 5] = [0x0A, 3, 0x08, 0xC0, 0x02];
    for name in [b'h', b'w'] {
        if let Some(i) = data.windows(5).position(|w| w == FIXED) {
            data[i + 2..i + 5].copy_from_slice(&[0x12, 1, name]);
        }
    }
    data
}

/// -> tối đa 8 khung (x, y, rộng, cao) theo điểm ảnh của rgb, làm tròn, to trước.
pub fn detect(net: &Net, rgb: &Plane, sure: f32) -> Res<Vec<[f32; 4]>> {
    Ok(boxes(&find(net, rgb, sure)?))
}

pub fn boxes(all: &[Face]) -> Vec<[f32; 4]> {
    all.iter().take(8).map(|f| f.at.map(f32::round_ties_even)).collect()
}

/// Như find nhưng thu ảnh về cạnh dài 1280 trước khi dò.
pub fn on_large(net: &Net, rgb: &Plane, sure: f32) -> Res<Vec<Face>> {
    let s = 1280.0 / rgb.long() as f64;
    if s >= 1.0 {
        return find(net, rgb, sure);
    }
    let small = rgb.area(((rgb.w as f64 * s) as usize).max(1), ((rgb.h as f64 * s) as usize).max(1));
    let s = s as f32;
    Ok(find(net, &small, sure)?
        .into_iter()
        .map(|f| {
            let [x, y, w, h] = f.at.map(|v| v / s);
            Face { at: [x, y, w.min(rgb.w as f32 - x), h.min(rgb.h as f32 - y)], points: f.points.map(|p| p.map(|v| v / s)) }
        })
        .collect())
}

/// Mọi khuôn mặt, to trước.
pub fn find(net: &Net, rgb: &Plane, sure: f32) -> Res<Vec<Face>> {
    let up = |n: usize| n.div_ceil(32) * 32;
    let (w, h) = (up(rgb.w), up(rgb.h));
    let mut x = vec![0f32; 3 * w * h];
    for (i, p) in rgb.v.chunks_exact(3).enumerate() {
        let at = i / rgb.w * w + i % rgb.w;
        for c in 0..3 {
            x[(2 - c) * w * h + at] = (p[c].clamp(0.0, 1.0) * 255.0).round_ties_even();
        }
    }
    let out = net.run([1, 3, h, w], x, &NAMES)?;
    let (mut boxes, mut sures, mut points) = (vec![], vec![], vec![]);
    for (step, o) in [8, 16, 32].into_iter().zip(out.chunks_exact(4)) {
        let k = step as f32;
        for (i, (c, s)) in o[0].iter().zip(&o[1]).enumerate() {
            let s = (c.clamp(0.0, 1.0) * s.clamp(0.0, 1.0)).sqrt();
            if s >= sure {
                let (b, col, row) = (&o[2][i * 4..][..4], (i % (w / step)) as f32, (i / (w / step)) as f32);
                let (bw, bh) = (b[2].exp() * k, b[3].exp() * k);
                boxes.push([(b[0] + col) * k - bw / 2.0, (b[1] + row) * k - bh / 2.0, bw, bh]);
                sures.push(s);
                points.push(std::array::from_fn(|j| [(o[3][i * 10 + j * 2] + col) * k, (o[3][i * 10 + j * 2 + 1] + row) * k]));
            }
        }
    }
    let whole: Vec<_> = boxes.iter().map(|b| b.map(f32::trunc)).collect();
    let mut faces: Vec<Face> = thin(&whole, &sures, 0.3)
        .into_iter()
        .filter_map(|i| {
            let [x, y, w, h] = boxes[i];
            let (x0, y0) = (x.max(0.0), y.max(0.0));
            let (w, h) = ((x + w).min(rgb.w as f32) - x0, (y + h).min(rgb.h as f32) - y0);
            (w >= 4.0 && h >= 4.0).then_some(Face { at: [x0, y0, w, h], points: points[i] })
        })
        .collect();
    faces.sort_by(|a, b| (b.at[2] * b.at[3]).total_cmp(&(a.at[2] * a.at[3])));
    Ok(faces)
}
