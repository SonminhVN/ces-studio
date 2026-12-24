//! Dò mặt bằng YuNet. Cùng cách làm với autoedit/ai/faceai.py.
use crate::{thin, Net, Res};
use ces_core::plane::Plane;

const NAMES: [&str; 9] = ["cls_8", "obj_8", "bbox_8", "cls_16", "obj_16", "bbox_16", "cls_32", "obj_32", "bbox_32"];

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
    Ok(find(net, rgb, sure)?.into_iter().take(8).map(|f| f.map(f32::round_ties_even)).collect())
}

/// Mọi khung mặt, to trước.
pub fn find(net: &Net, rgb: &Plane, sure: f32) -> Res<Vec<[f32; 4]>> {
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
    let (mut boxes, mut sures) = (vec![], vec![]);
    for (step, o) in [8, 16, 32].into_iter().zip(out.chunks_exact(3)) {
        let k = step as f32;
        for (i, (c, s)) in o[0].iter().zip(&o[1]).enumerate() {
            let s = (c.clamp(0.0, 1.0) * s.clamp(0.0, 1.0)).sqrt();
            if s >= sure {
                let (b, col, row) = (&o[2][i * 4..][..4], (i % (w / step)) as f32, (i / (w / step)) as f32);
                let (bw, bh) = (b[2].exp() * k, b[3].exp() * k);
                boxes.push([(b[0] + col) * k - bw / 2.0, (b[1] + row) * k - bh / 2.0, bw, bh]);
                sures.push(s);
            }
        }
    }
    let whole: Vec<_> = boxes.iter().map(|b| b.map(f32::trunc)).collect();
    let mut faces: Vec<[f32; 4]> = thin(&whole, &sures, 0.3)
        .into_iter()
        .filter_map(|i| {
            let [x, y, w, h] = boxes[i];
            let (x0, y0) = (x.max(0.0), y.max(0.0));
            let (w, h) = ((x + w).min(rgb.w as f32) - x0, (y + h).min(rgb.h as f32) - y0);
            (w >= 4.0 && h >= 4.0).then_some([x0, y0, w, h])
        })
        .collect();
    faces.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    Ok(faces)
}
