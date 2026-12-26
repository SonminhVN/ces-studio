//! Đo dáng từng người trong ảnh, cho Nắn dáng (ces_core::shape). Cùng cách làm với measure trong autoedit/engine/bodyshape.py.
use crate::{face, lips, people, pose, Eyes, Finder, Res};
use ces_core::{lens, plane::Plane, shape::{grid, Body, Person, Pt, BONES, HIP, SHO, T_AT}};

const MOST: usize = 8; // số người nhiều nhất, lớn trước
const SMALL: f32 = 0.10; // người thấp hơn chừng này cạnh dài thì bỏ qua

fn mid(a: Pt, b: Pt) -> Pt {
    [(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0]
}
fn far(a: Pt, b: Pt) -> f32 {
    (a[0] - b[0]).hypot(a[1] - b[1])
}

/// Từ điểm `at` đi theo hướng n tới khi ra khỏi cơ thể: bao nhiêu điểm ảnh, nhiều nhất `reach`.
fn scan(l: &pose::Look, at: Pt, n: Pt, reach: f32) -> f32 {
    let mut k = 0.0;
    while k < reach && l.inside((at[0] + n[0] * k).round(), (at[1] + n[1] * k).round()) { k += 1.0 }
    k.min(reach)
}

fn across(a: Pt, b: Pt) -> (Pt, f32) {
    let size = far(a, b).max(1e-6);
    ([-(b[1] - a[1]) / size, (b[0] - a[0]) / size], size)
}

/// Nửa bề ngang của tay, chân quanh xương a-b: bên nào dính vào thân thì lấy bên kia.
fn thick(l: &pose::Look, a: Pt, b: Pt) -> f32 {
    let (n, size) = across(a, b);
    let mut w: Vec<f32> = (0..7).map(|i| 0.2 + 0.1 * i as f32).map(|t| [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]).map(|p| scan(l, p, n, size).min(scan(l, p, [-n[0], -n[1]], size))).collect();
    w.sort_by(f32::total_cmp);
    w[3].clamp(0.09 * size, 0.30 * size)
}

/// Các đoạn thẳng dài của nền; đoạn cùng nằm trên một đường thì nối lại. Theo cạnh dài.
fn lines(rgb: &Plane, people: impl Fn(Pt) -> bool) -> Vec<[f32; 4]> {
    let light = Plane { v: rgb.v.iter().map(|v| v.clamp(0.0, 1.0).sqrt()).collect(), ..*rgb }; // ảnh tối vẫn thấy cạnh
    let (all, w, h) = lens::lines(&light, 0.02);
    let long = w.max(h);
    let len = |l: &[f32; 4]| far([l[0], l[1]], [l[2], l[3]]);
    let mut seg: Vec<[f32; 4]> = all.iter().map(|l| l.map(|v| (v / long) as f32)).filter(|l| !people(mid([l[0], l[1]], [l[2], l[3]]))).collect();
    seg.sort_by(|a, b| len(b).total_cmp(&len(a)));
    let mut out: Vec<[f32; 4]> = vec![];
    for s in seg {
        let home = out.iter_mut().find_map(|o| {
            let a = [o[0], o[1]];
            let (n, size) = across(a, [o[2], o[3]]);
            let v = [n[1], -n[0]];
            let at = |p: Pt| ((p[0] - a[0]) * v[0] + (p[1] - a[1]) * v[1], (p[0] - a[0]) * n[0] + (p[1] - a[1]) * n[1]);
            let (p, q) = (at([s[0], s[1]]), at([s[2], s[3]]));
            let (lo, hi) = (p.0.min(q.0), p.0.max(q.0));
            (p.1.abs().max(q.1.abs()) < 0.0035 && lo < size + 0.15 && hi > -0.15).then(|| (o, a, v, lo.min(0.0), hi.max(size)))
        });
        match home {
            Some((o, a, v, lo, hi)) => *o = [a[0] + v[0] * lo, a[1] + v[1] * lo, a[0] + v[0] * hi, a[1] + v[1] * hi],
            None => out.push(s),
        }
    }
    out.sort_by(|a, b| len(b).total_cmp(&len(a)));
    out.retain(|l| len(l) > 0.06);
    out.truncate(80);
    out
}

/// rgb: cạnh dài SKIN, chưa chỉnh.
pub fn measure(eyes: &Eyes, finder: &Finder, rgb: &Plane) -> Res<Body> {
    let (iw, ih, long) = (rgb.w as f32, rgb.h as f32, rgb.long() as f32);
    let size = [iw / long, ih / long];
    let (w, h) = grid(size);
    let mut found: Vec<_> = people::detect(&eyes.people, rgb)?.into_iter().map(|p| p.0).filter(|b| b[3] * ih / long >= SMALL).collect();
    found.sort_by(|a, b| (b[2] * b[3]).total_cmp(&(a[2] * a[3])));
    found.truncate(MOST);
    let mut faces = if found.is_empty() { vec![] } else { face::on_large(&eyes.face, rgb, 0.6)? };
    let (mut all, mut map) = (vec![], vec![0u8; w * h]);
    for at in found {
        let Some(l) = pose::find(&eyes.pose, rgb, at)? else { continue };
        // mỗi ô của lưới thưa: phần diện tích có người, đo ở 16 điểm
        let on: Vec<f32> = (0..w * h).map(|i| {
            let p = [(i % w) as f32 / w as f32, (i / w) as f32 / h as f32];
            if p[0] + 1.0 / (w as f32) < at[0] - at[2] * 0.6 || p[0] > at[0] + at[2] * 1.6 || p[1] + 1.0 / (h as f32) < at[1] - at[3] * 0.6 || p[1] > at[1] + at[3] * 1.6 { return 0.0 }
            (0..16).filter(|k| l.inside((p[0] + ((k % 4) as f32 + 0.5) / 4.0 / w as f32) * iw - 0.5, (p[1] + ((k / 4) as f32 + 0.5) / 4.0 / h as f32) * ih - 0.5)).count() as f32 / 16.0
        }).collect();
        if on.iter().sum::<f32>() * (iw * ih) / ((w * h) as f32) < 400.0 { continue }
        let p: Vec<Pt> = l.points[..33].iter().map(|p| [p[0], p[1]]).collect();
        let (sho, hip) = (mid(p[SHO[0]], p[SHO[1]]), mid(p[HIP[0]], p[HIP[1]]));
        let (n, size) = across(sho, hip);
        let torso = [1.0, -1.0].map(|s| T_AT.map(|t| scan(&l, [sho[0] + (hip[0] - sho[0]) * t, sho[1] + (hip[1] - sho[1]) * t], [n[0] * s, n[1] * s], size).clamp(0.22 * size, 0.52 * size) / long));
        // khuôn mặt nằm ở chỗ đầu của người này
        let head = [(p[0][0] + p[7][0] + p[8][0]) / 3.0, (p[0][1] + p[7][1] + p[8][1]) / 3.0];
        let off = |f: &face::Face| far([f.at[0] + f.at[2] / 2.0, f.at[1] + f.at[3] / 2.0], head);
        let own = (0..faces.len()).filter(|i| off(&faces[*i]) < 0.8 * faces[*i].at[2].max(faces[*i].at[3])).min_by(|a, b| off(&faces[*a]).total_cmp(&off(&faces[*b])));
        let face = match own.map(|i| faces.swap_remove(i)) {
            Some(f) => { let (p, sure) = lips::points(&finder.points, rgb, &f, false)?; if sure >= 0.5 { p.iter().map(|q| [q[0] / long, q[1] / long]).collect() } else { vec![] } }
            None => vec![],
        };
        all.push(Person { at, pts: p.iter().map(|q| [q[0] / long, q[1] / long]).collect(), seen: l.points[..33].iter().map(|p| p[2]).collect(), half: BONES.map(|[a, b]| thick(&l, p[a], p[b]) / long), torso, face });
        let id = all.len() as u8;
        map.iter_mut().zip(on).filter(|(m, on)| **m == 0 && *on > 0.4).for_each(|(m, _)| *m = id);
    }
    // đánh số người từ trái qua phải
    let mut order: Vec<usize> = (0..all.len()).collect();
    order.sort_by(|a, b| all[*a].middle()[0].total_cmp(&all[*b].middle()[0]));
    map.iter_mut().filter(|m| **m > 0).for_each(|m| *m = order.iter().position(|i| *i + 1 == *m as usize).unwrap() as u8 + 1);
    let people: Vec<Person> = order.into_iter().map(|i| all[i].clone()).collect();
    let g = (w, h, map);
    let lines = lines(rgb, |p| { let c = |k: usize, n: usize| ((p[k] * n.max(1) as f32 / size[k]) as usize).min(n - 1); g.2[c(1, g.1) * g.0 + c(0, g.0)] > 0 });
    Ok(Body { size, people, w, h, map: g.2, lines })
}
