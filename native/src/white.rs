//! Trắng da: đưa màu da người về đường màu da trên vectorscope rồi chỉnh độ đậm, độ sáng; môi giữ quan hệ cũ với da. Cùng phép tính với
//! autoedit/engine/skintone.py (giải thích từng số nằm ở đó); bước tô là ces_skin trong skin.rs.
use crate::mixer::{bands, night};
use crate::photo::{render_in, Edit, Skin};
use crate::plane::{even, Plane};
use crate::skin::ces_skin;

const LOW: usize = 480; // cạnh dài của bản nhỏ dùng để đo
const QUICK: usize = 700; // ảnh dựng ra nhỏ hơn cỡ này (đang kéo thanh, ảnh trên lưới): đo trên bản nhỏ hơn nữa cho nhanh
const LOOKS: [(f32, f32, f32); 3] = [(0.0, 0.095, 0.67), (1.5, 0.078, 0.75), (1.5, 0.080, 0.80)]; // hồng hơn đường màu da (độ), độ đậm, độ sáng
const NIGHT: (f32, f32, f32) = (-2.0, 0.105, 0.62);
const TURN: f32 = 32.0;
const EVEN: f32 = 0.22;

/// Vùng da và môi của một ảnh, 0..255, đo trên ảnh chưa chỉnh.
#[derive(Clone, Default)]
pub struct Area {
    pub w: usize,
    pub h: usize,
    pub skin: Vec<u8>,
    pub lips: Vec<u8>,
}

/// Vùng da và môi đã đổi về cỡ đang dựng, 0..1.
pub struct Cover {
    skin: Plane,
    lips: Plane,
}

impl Area {
    pub fn at(&self, w: usize, h: usize) -> Cover {
        let to = |v: &[u8]| Plane::new(self.w, self.h, 1, v.iter().map(|b| *b as f32 / 255.0).collect()).linear(w, h);
        Cover { skin: to(&self.skin), lips: to(&self.lips) }
    }
}

/// Các bản đồ nhỏ để tô, mỗi điểm 8 số: Y, Cb, Cr trung bình; phần thực, ảo của phép xoay + co giãn; dịch Cb, Cr; số mũ sáng.
struct Fix {
    w: usize,
    h: usize,
    skin: Vec<f32>,
    lips: Option<Vec<f32>>,
}

fn step(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Độ giống màu da quanh đó (0..1). (xem alike trong skintone.py)
fn alike([y, cb, cr]: [f32; 3], [my, mb, mr]: [f32; 3], mask: f32) -> f32 {
    let (c, m) = (cb.hypot(cr), mb.hypot(mr) + 1e-4);
    let cos = (cb * mb + cr * mr) / (c * m + 1e-5);
    let near = step(0.70, 0.93, cos);
    let (dark, strong) = (y / (my + 1e-3), c / m.max(0.06) * (my / (y + 0.05)).clamp(0.6, 1.3));
    let grey = (1.0 - step(0.022, 0.058, c)) * step(0.55, 0.85, dark);
    let tight = near.max(grey) * (1.0 - step(1.75, 2.5, strong)) * step(0.28, 0.5, dark);
    let loose = step(0.47, 0.70, cos).max(grey) * (1.0 - step(2.6, 3.6, strong)) * step(0.15, 0.32, dark);
    let yellow = step(0.04, 0.20, (mb * cr - mr * cb) / (c * m + 1e-5)) * step(0.5, 0.9, mask);
    let pale = c / (y + 0.05) * (my + 0.05) / m;
    let ink = (1.0 - step(0.65, 0.95, pale)) * (1.0 - step(0.55, 0.85, dark));
    (tight + (loose.max(tight) - tight) * yellow) * (1.0 - ink)
}

/// RGB -> (Y, Cb, Cr) theo BT.709.
fn split(p: &[f32]) -> [f32; 3] {
    let y = 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2];
    [y, (p[2] - y) / 1.8556, (p[0] - y) / 1.5748]
}

/// Nửa bề dày của mảng da dày nhất (khoảng cách xa nhất tới mép).
fn thick(m: &Plane) -> f32 {
    let (w, h) = (m.w, m.h);
    let mut d: Vec<f32> = m.v.iter().map(|v| if *v > 0.5 { 1e6 } else { 0.0 }).collect();
    let near = |d: &[f32], x: usize, y: usize, up: bool| {
        let mut best = d[y * w + x];
        let mut look = |dx: isize, dy: isize, k: f32| {
            let (nx, ny) = (x as isize + dx, y as isize + dy);
            if nx >= 0 && ny >= 0 && (nx as usize) < w && (ny as usize) < h {
                best = best.min(d[ny as usize * w + nx as usize] + k);
            }
        };
        let s = if up { -1 } else { 1 };
        look(s, 0, 0.955);
        look(-1, s, 1.3693);
        look(0, s, 0.955);
        look(1, s, 1.3693);
        best
    };
    for i in 0..w * h {
        d[i] = near(&d, i % w, i / w, true);
    }
    for i in (0..w * h).rev() {
        d[i] = near(&d, i % w, i / w, false);
    }
    d.into_iter().filter(|v| *v < 1e5).fold(0.0, f32::max)
}

/// Trung bình có trọng số w của y, cb, cr.
fn middle(p: &[[f32; 3]], w: &[f32]) -> [f32; 3] {
    let (mut s, mut n) = ([0f64; 3], 0f64);
    for (p, w) in p.iter().zip(w) {
        n += *w as f64;
        for k in 0..3 {
            s[k] += (p[k] * w) as f64;
        }
    }
    s.map(|v| (v / n) as f32)
}

/// Màu da đích: (góc, độ đậm, độ sáng).
fn target(s: &Skin, dusk: f32) -> (f32, f32, f32) {
    let k = LOOKS[(s.look as usize).min(2)];
    let mix = |a: f32, b: f32| a + (b - a) * dusk;
    let (pink, sat, light) = (mix(k.0, NIGHT.0), mix(k.1, NIGHT.1), mix(k.2, NIGHT.2));
    ((123.0 - pink - s.pink / 100.0 * 14.0).to_radians(), sat * 2f32.powf(s.sat / 100.0 * 0.8), light + s.light / 100.0 * 0.13)
}

/// Đo da trên ảnh sau chỉnh màu. None: ảnh không có da.
fn measure(rgb: &Plane, mask: &Plane, lips: &Plane, s: &Skin) -> Option<Fix> {
    let low = if rgb.long() <= QUICK { LOW / 2 } else { LOW };
    let few = 6.0 * (low as f32 / LOW as f32).powi(2); // ít điểm da hơn mức này: coi như không có
    let f = (low as f64 / rgb.long() as f64).min(1.0);
    let (w, h) = (even(rgb.w as f64 * f).max(1), even(rgb.h as f64 * f).max(1));
    let small = rgb.area(w, h);
    let m = mask.area(w, h);
    let p: Vec<[f32; 3]> = small.v.chunks_exact(3).map(|q| split(&[q[0].clamp(0.0, 1.0), q[1].clamp(0.0, 1.0), q[2].clamp(0.0, 1.0)])).collect();
    let sure: Vec<f32> = m.v.iter().map(|v| (v * 1.6 - 0.6).clamp(0.0, 1.0)).collect();
    let mut k: Vec<f32> = p.iter().zip(&sure).map(|([y, cb, cr], s)| if *s == 0.0 { 0.0 } else { s * step(0.0, 0.03, cr - 0.25 * cb) * step(0.05, 0.16, *y) * (1.0 - 0.8 * step(0.93, 0.99, *y)) }).collect();
    if k.iter().sum::<f32>() < few {
        return None;
    }
    let mid = middle(&p, &k);
    k.iter_mut().zip(p.iter().zip(&m.v)).filter(|(k, _)| **k > 0.0).for_each(|(k, (p, m))| *k *= alike(*p, mid, *m));
    if k.iter().sum::<f32>() < few {
        return None;
    }
    let mid = middle(&p, &k);
    let long = w.max(h) as f32;
    let r = (1.6 * thick(&m)).max(0.012 * long).min(0.09 * long) as f64;
    let plane = |v: Vec<f32>| Plane::new(w, h, 1, v);
    // trung bình quanh mỗi điểm của các đại lượng v, chỉ tính theo trọng số k; chỗ không có gì thì về `none`
    let around = |k: &[f32], r: f64, v: &[(&dyn Fn(usize) -> f32, f32)]| -> Vec<Vec<f32>> {
        let n = plane(k.to_vec()).haze(r).v;
        v.iter().map(|(v, none)| plane((0..w * h).map(|i| if k[i] > 0.0 { v(i) * k[i] } else { 0.0 }).collect()).haze(r).v.iter().zip(&n).map(|(a, n)| (a + 1e-3 * none) / (n + 1e-3)).collect()).collect()
    };
    let avg = around(&k, r, &[(&|i| p[i][0], mid[0]), (&|i| p[i][1], mid[1]), (&|i| p[i][2], mid[2])]);
    let dusk = if s.look == 0 {
        let tiny = Plane::new(w.div_ceil(2), h.div_ceil(2), 3, (0..h).step_by(2).flat_map(|y| (0..w).step_by(2).flat_map(move |x| [0, 1, 2].map(|c| (y * w + x) * 3 + c))).map(|i| small.v[i].clamp(0.0, 1.0)).collect());
        night(&tiny, &bands(&tiny)) as f32
    } else {
        0.0
    };
    let (angle, sat, light) = target(s, dusk);
    let most = if s.look == 2 { 0.17 } else { 0.13 };
    let inner = around(&sure, 0.3 * r, &[(&|i| p[i][0], 0.0), (&|i| p[i][1].hypot(p[i][2]), 0.0)]);
    let (own, deep) = (&inner[0], &inner[1]);
    let lips = lips.area(w, h);
    let (close, mouth) = (near(&m), near(&lips));
    let mut maps = vec![0f32; w * h * 8];
    for i in (0..w * h).filter(|i| close[*i] || mouth[*i]) {
        let (my, mb, mr) = (avg[0][i], avg[1][i], avg[2][i]);
        let size = mb.hypot(mr) + 1e-4;
        let turn = (angle - mr.atan2(mb)).clamp(-TURN.to_radians(), TURN.to_radians());
        let reach = my + ((light - my) * 0.8).clamp(-0.05, most);
        let want = sat * (1.0 + 0.9 * (light - reach).clamp(0.0, 0.4));
        let gain = (want / size).clamp(0.5, 1.7);
        let (kr, ki) = (gain * turn.cos(), gain * turn.sin());
        let (db, dr) = (0.5 * (want * angle.cos() - (kr * mb - ki * mr)), 0.5 * (want * angle.sin() - (kr * mr + ki * mb)));
        let power = reach.clamp(0.03, 0.97).ln() / my.clamp(0.03, 0.97).ln();
        let shade = step(0.6, 0.9, deep[i] / (own[i] + 0.05) * (my + 0.05) / size);
        let level = my + shade * ((1.25 * own[i]).min(my).max(0.45 * my) - my);
        maps[i * 8..i * 8 + 8].copy_from_slice(&[level, mb, mr, kr, ki, db, dr, power]);
    }
    let lips = lip_maps(&p, lips, &mouth, &avg, &maps, 0.35 * r, (w, h));
    Some(Fix { w, h, skin: maps, lips })
}

/// Những điểm có mask hoặc nằm sát đó: bản đồ chỉ cần tính ở đây.
fn near(m: &Plane) -> Vec<bool> {
    m.peak3().peak3().v.iter().map(|v| *v > 0.0).collect()
}

/// Bản đồ cho môi: giữ môi đỏ hơn, đậm hơn, tối hơn da như trước khi da đổi.
fn lip_maps(p: &[[f32; 3]], lips: Plane, close: &[bool], skin: &[Vec<f32>], maps: &[f32], r: f64, (w, h): (usize, usize)) -> Option<Vec<f32>> {
    if lips.v.iter().sum::<f32>() < 0.5 {
        return None;
    }
    let lips = lips.v;
    let mid = middle(p, &lips);
    let blur = |v: Vec<f32>| Plane::new(w, h, 1, v).haze(r.max(1.5)).v;
    let n = blur(lips.clone());
    let avg = [0, 1, 2].map(|c| blur(p.iter().zip(&lips).map(|(p, l)| p[c] * l).collect()));
    let mut out = vec![0f32; w * h * 8];
    for i in (0..w * h).filter(|i| close[*i]) {
        let [y, b, c] = [0, 1, 2].map(|k| (avg[k][i] + 1e-4 * mid[k]) / (n[i] + 1e-4));
        let (sy, sb, sc) = (skin[0][i], skin[1][i], skin[2][i]);
        let &[_, mb, mr, kr, ki, db, dr, power] = &maps[i * 8..i * 8 + 8] else { unreachable!() };
        let (ay, ab, ar) = (sy.clamp(0.02, 0.98).powf(power), kr * mb - ki * mr + db, kr * mr + ki * mb + dr);
        let pi = std::f32::consts::PI;
        let turn = ((sc.atan2(sb) - c.atan2(b) + pi).rem_euclid(2.0 * pi) - pi).clamp(10f32.to_radians(), 36f32.to_radians());
        let angle = (ar.atan2(ab) - turn).max(100f32.to_radians());
        let size = ab.hypot(ar) * (b.hypot(c) / (sb.hypot(sc) + 1e-4)).clamp(1.35, 2.3);
        let light = (ay * (y / (sy + 1e-3)).clamp(0.66, 0.85)).clamp(0.03, 0.97);
        // môi thật bao giờ cũng đậm màu cỡ da trở lên. Nhạt hẳn là khẩu trang, bàn tay đeo găng, vạt áo che miệng: để nguyên
        let real = step(0.35, 0.6, b.hypot(c) / (sb.hypot(sc) + 1e-4));
        out[i * 8..i * 8 + 8].copy_from_slice(&[y, b, c, 1.0, 0.0, real * (size * angle.cos() - b), real * (size * angle.sin() - c), 1.0 + real * (light.ln() / y.clamp(0.03, 0.97).ln() - 1.0)]);
    }
    Some(out)
}

/// Tô da (và môi) lên ảnh đã chỉnh màu, tại chỗ.
fn paint(rgb: &mut Plane, s: &Skin, Cover { skin: mask, lips }: &Cover) {
    let (w, h) = (rgb.w, rgb.h);
    let Some(fix) = measure(rgb, mask, lips, s) else { return };
    let (kx, ky) = (fix.w as f64 / w as f64, fix.h as f64 / h as f64);
    let at = [kx, 0.5 * kx - 0.5, ky, 0.5 * ky - 0.5];
    for (m, maps, even) in [(mask, Some(&fix.skin), EVEN), (lips, fix.lips.as_ref(), 0.0)] {
        if let Some(maps) = maps {
            // SAFETY: rgb, mask cỡ w x h; maps đủ fix.w x fix.h x 8 số
            unsafe { ces_skin(rgb.v.as_mut_ptr(), (w * 12) as isize, m.v.as_ptr(), (w * 4) as isize, w, h, maps.as_ptr(), fix.w, fix.h, at.as_ptr(), s.amt / 100.0, even) };
        }
    }
}

impl Cover {
    pub(crate) fn map(self, f: impl Fn(&Plane) -> Plane) -> Cover {
        Cover { skin: f(&self.skin), lips: f(&self.lips) }
    }
}

/// Chỉnh màu rồi trắng da. cover: vùng da cùng cỡ ảnh, None nếu chưa tìm.
pub fn develop(rgb: &[f32], w: usize, h: usize, e: &Edit, cover: Option<&Cover>) -> Vec<f32> {
    develop_in(rgb.to_vec(), w, h, e, cover, 1.0)
}

/// Như develop, ghi đè lên chính ảnh vào. scale: cỡ ảnh này so với ảnh gốc.
pub fn develop_in(rgb: Vec<f32>, w: usize, h: usize, e: &Edit, cover: Option<&Cover>, scale: f32) -> Vec<f32> {
    let out = render_in(rgb, w, h, e, scale);
    match cover {
        Some(a) if e.skin.amt > 0.0 && !e.grey() => {
            let mut p = Plane::new(w, h, 3, out);
            paint(&mut p, &e.skin, a);
            p.v
        }
        _ => out,
    }
}
