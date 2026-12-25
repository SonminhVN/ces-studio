//! Giải mã ảnh RAW thật từ cảm biến (thư viện rawler), màu và tông khớp với JPG máy ảnh nhúng trong file, đo riêng từng ảnh: sang Develop ảnh không đổi
//! màu. Vùng sáng máy ảnh đã cắt mất trong JPG vẫn được giữ ở các giá trị lớn hơn 1. Cùng cách làm với autoedit/engine/raw.py. File RAW chỉ được đọc.
use crate::pics::{self, Res};
use ces_core::plane::Plane;
use rawler::{decoders::RawDecodeParams, imgop::{sensor::{bayer::{ppg::PPGDemosaic, superpixel::Superpixel3Channel}, xtrans::markesteijn::XTransMarkesteijnDemosaic, Demosaic, SensorType}, xyz::Illuminant, Rect}, pixarray::{Color2D, PixF32}, rawimage::RawPhotometricInterpretation, rawsource::RawSource};
use rayon::prelude::*;
use std::{fs, path::Path, sync::{Arc, Mutex}};

/// Mức cao nhất giữ lại, thang sRGB: khoảng +2,4 EV so với trắng.
const TOP: f32 = 2.0;
const LUMA: [f32; 3] = [0.2126, 0.7152, 0.0722];

type M3 = [[f32; 3]; 3];

fn times(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| (0..3).map(|k| a[i][k] * b[k][j]).sum()))
}

fn inverse(m: &M3) -> Option<M3> {
    let c = |i: usize, j: usize| { let (a, b, x, y) = ((i + 1) % 3, (i + 2) % 3, (j + 1) % 3, (j + 2) % 3); m[a][x] * m[b][y] - m[a][y] * m[b][x] };
    let det: f32 = (0..3).map(|j| m[0][j] * c(0, j)).sum();
    (det.abs() > 1e-9).then(|| std::array::from_fn(|i| std::array::from_fn(|j| c(j, i) / det)))
}

fn enc(x: f32) -> f32 {
    let x = x.max(0.0);
    if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1.0 / 2.4) - 0.055 }
}
fn dec(y: f32) -> f32 {
    let y = y.max(0.0);
    if y <= 0.04045 { y / 12.92 } else { ((y + 0.055) / 1.055).powf(2.4) }
}

/// Xoay theo mã EXIF.
fn upright(p: Plane, turn: u16) -> Plane {
    let (w, h) = (p.w, p.h);
    if !(2..=8).contains(&turn) {
        return p;
    }
    let (nw, nh) = if turn >= 5 { (h, w) } else { (w, h) };
    let mut v = vec![0f32; p.v.len()];
    v.par_chunks_exact_mut(nw * 3).enumerate().for_each(|(y, row)| {
        for (x, o) in row.chunks_exact_mut(3).enumerate() {
            let (sx, sy) = match turn { 2 => (w - 1 - x, y), 3 => (w - 1 - x, h - 1 - y), 4 => (x, h - 1 - y), 5 => (y, x), 6 => (y, h - 1 - x), 7 => (w - 1 - y, h - 1 - x), _ => (w - 1 - y, x) };
            o.copy_from_slice(&p.v[(sy * w + sx) * 3..][..3]);
        }
    });
    Plane::new(nw, nh, 3, v)
}

/// Ảnh cảm biến đã nội suy màu, tuyến tính 0..1, đã cân bằng trắng như máy, đã xoay. half: nửa độ phân giải, nhanh hơn nhiều lần.
fn sensor(path: &Path, turn: u16, half: bool) -> Res<Plane> {
    let bad = |e: rawler::RawlerError| e.to_string();
    let src = RawSource::new_from_shared_vec(Arc::new(fs::read(path).map_err(|e| e.to_string())?)).with_path(path);
    let decoder = rawler::get_decoder(&src).map_err(bad)?;
    let mut raw = decoder.raw_image(&src, &RawDecodeParams::default(), false).map_err(bad)?;
    if raw.fuji_rotation_width.is_some() {
        return Err("cảm biến xếp chéo".into());
    }
    let (_, xyz) = raw.color_matrix_find_first([Illuminant::D65, Illuminant::Daylight, Illuminant::D55, Illuminant::D50, Illuminant::Flash, Illuminant::A]).filter(|m| m.1.len() == 9).ok_or("không có bảng màu của máy ảnh này")?;
    let wb = [raw.wb_coeffs[0], raw.wb_coeffs[1], raw.wb_coeffs[2]];
    let wb = if wb.iter().all(|v| v.is_finite() && *v > 0.0) { wb } else { [1.0; 3] };
    raw.apply_scaling().map_err(bad)?;
    let all = Rect::new(rawler::imgop::Point::default(), rawler::imgop::Dim2::new(raw.width, raw.height));
    let live = raw.active_area.unwrap_or(all);
    let mut small = false;
    let rgb: Color2D<f32, 3> = match &raw.photometric {
        RawPhotometricInterpretation::Cfa(c) if raw.cpp == 1 && c.cfa.is_rgb() => {
            let pix = PixF32::new_with(raw.data.as_f32().into_owned(), raw.width, raw.height);
            match c.sensor {
                SensorType::Bayer if half => { small = true; Superpixel3Channel::new().demosaic(&pix, &c.cfa, &c.colors, live) }
                SensorType::Bayer => PPGDemosaic::new().demosaic(&pix, &c.cfa, &c.colors, live),
                SensorType::Xtrans => XTransMarkesteijnDemosaic::new_pass_1().demosaic(&pix, &c.cfa, &c.colors, live),
            }
        }
        RawPhotometricInterpretation::LinearRaw if raw.cpp == 3 => Color2D::new_with(raw.data.as_f32().chunks_exact(3).map(|x| [x[0], x[1], x[2]]).collect(), raw.width, raw.height),
        _ => return Err("kiểu cảm biến chưa hỗ trợ".into()),
    };
    // phần nên lấy, tính từ góc của phần đã nội suy
    let k = if small { 2 } else { 1 };
    let shown = raw.crop_area.unwrap_or(live);
    let base = if matches!(raw.photometric, RawPhotometricInterpretation::Cfa(_)) { live.p } else { all.p };
    let (x0, y0) = (shown.p.x.saturating_sub(base.x) / k, shown.p.y.saturating_sub(base.y) / k);
    let (w, h) = ((shown.d.w / k).min(rgb.width.saturating_sub(x0)), (shown.d.h / k).min(rgb.height.saturating_sub(y0)));
    if w < 16 || h < 16 {
        return Err("file RAW hỏng".into());
    }
    // cân bằng trắng sao cho không kênh nào vượt 1, rồi từ màu cảm biến sang sRGB
    let most = wb[0].max(wb[1]).max(wb[2]);
    let gain = wb.map(|v| v / most);
    let clip = gain[0].min(gain[1]).min(gain[2]);
    const SRGB: M3 = [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.072175], [0.0193339, 0.119192, 0.9503041]];
    let cam = times(&std::array::from_fn(|i| std::array::from_fn(|j| xyz[i * 3 + j])), &SRGB);
    let cam: M3 = cam.map(|r| { let s: f32 = r.iter().sum(); r.map(|v| v / s) }); // xám của máy vẫn là xám
    let m = inverse(&cam).ok_or("bảng màu của máy ảnh hỏng")?;
    let mut v = vec![0f32; w * h * 3];
    v.par_chunks_exact_mut(w * 3).enumerate().for_each(|(y, row)| {
        for (o, q) in row.chunks_exact_mut(3).zip(&rgb.data[(y0 + y) * rgb.width + x0..][..w]) {
            let mut c: [f32; 3] = std::array::from_fn(|i| q[i].clamp(0.0, 1.0) * gain[i]);
            if c.iter().any(|v| *v > clip) {
                c = soften(c, clip);
            }
            (0..3).for_each(|i| o[i] = (m[i][0] * c[0] + m[i][1] * c[1] + m[i][2] * c[2]).clamp(0.0, 1.0));
        }
    });
    Ok(upright(Plane::new(w, h, 3, v), turn))
}

/// Chỗ có kênh vượt mức mà kênh khác đã bão hoà: màu ở đó không còn đúng, giữ độ sáng và chỉ giữ lại màu của phần chưa bão hoà.
fn soften(c: [f32; 3], clip: f32) -> [f32; 3] {
    let spread = |c: [f32; 3]| { let m = (c[0] + c[1] + c[2]) / 3.0; (m, c.map(|v| v - m)) };
    let ((m, d), (_, e)) = (spread(c), spread(c.map(|v| v.min(clip))));
    let size = |d: [f32; 3]| d.iter().map(|v| v * v).sum::<f32>().sqrt();
    let k = size(e) / size(d).max(1e-9);
    d.map(|v| m + v * k)
}

// ------------------------------------------------------------ tông và màu theo JPG nhúng
/// Bảng tông 65536 mức, ma trận màu.
struct Look {
    table: Vec<f32>,
    m: Option<M3>,
}

/// Điểm đặt đường cong, thang tuyến tính.
fn spots() -> Vec<f64> {
    let step = (65535f64).ln() / 399.0;
    std::iter::once(0.0).chain((0..400).map(|i| (i as f64 * step - 65535f64.ln()).exp())).collect()
}

/// Đường cong kiểu máy ảnh: vùng giữa dốc hơn, vùng sáng thoải dần rồi đi tiếp quá 1.
fn film(x: f64) -> f64 {
    let t = if x <= 0.0031308 { x.max(0.0) * 12.92 } else { 1.055 * x.powf(1.0 / 2.4) - 0.055 };
    let s = t.clamp(0.0, 1.0);
    let y = t + 0.30 * (s * s * (3.0 - 2.0 * s) - s);
    if y > 0.8 { 0.8 + (y - 0.8) * (1.0 - 0.35 * ((y - 0.8) / 0.4).clamp(0.0, 1.0)) } else { y }
}

/// Nội suy theo các điểm (xs tăng dần), ngoài khoảng thì lấy điểm đầu, cuối.
fn interp(x: f64, xs: &[f64], ys: &[f64]) -> f64 {
    let k = xs.partition_point(|v| *v <= x);
    if k == 0 { ys[0] } else if k == xs.len() { ys[k - 1] } else { ys[k - 1] + (ys[k] - ys[k - 1]) * (x - xs[k - 1]) / (xs[k] - xs[k - 1]) }
}

fn table(mut y: Vec<f64>) -> Vec<f32> {
    for i in 1..y.len() { y[i] = y[i].max(y[i - 1]) }
    let xs = spots();
    (0..65536).into_par_iter().map(|i| interp(i as f64 / 65535.0, &xs, &y) as f32).collect()
}

fn luma(p: &Plane) -> Vec<f64> {
    p.v.chunks_exact(3).map(|q| (q[0] * LUMA[0] + q[1] * LUMA[1] + q[2] * LUMA[2]) as f64).collect()
}

fn quantiles(mut v: Vec<f64>, at: &[f64]) -> Vec<f64> {
    v.sort_unstable_by(f64::total_cmp);
    at.iter().map(|q| { let x = q * (v.len() - 1) as f64; let i = x as usize; v[i] + (v[(i + 1).min(v.len() - 1)] - v[i]) * (x - i as f64) }).collect()
}

/// Không có JPG để theo: đường cong mặc định, sáng vừa phải.
fn plain(lin: &Plane) -> Look {
    let y = luma(&lin.fit(256));
    let mean = (y.iter().map(|v| (v + 1e-4).ln()).sum::<f64>() / y.len() as f64).exp();
    let g = (0.18 / mean.max(1e-4)).clamp(0.5, 6.0).min((1.1 / quantiles(y, &[0.99])[0].max(1e-4)).max(1.0));
    Look { table: table(spots().iter().map(|x| film(x * g)).collect()), m: None }
}

/// lin: ảnh cảm biến nhỏ; jpg: JPG nhúng nhỏ (thang sRGB).
fn matched(lin: &Plane, jpg: &Plane, colour: bool) -> Look {
    // chụp ở tỉ lệ khác (16:9, 1:1...): lấy đúng phần giữa mà JPG có
    let r = jpg.w as f64 / jpg.h as f64;
    let lin = if (lin.w as f64 / lin.h as f64 / r - 1.0).abs() < 0.015 { lin.clone() } else {
        let (cw, ch) = if lin.w as f64 / lin.h as f64 > r { (((lin.h as f64 * r).round() as usize).min(lin.w), lin.h) } else { (lin.w, ((lin.w as f64 / r).round() as usize).min(lin.h)) };
        let (x, y) = ((lin.w - cw) / 2, (lin.h - ch) / 2);
        lin.cut(x, y, x + cw, y + ch)
    }.stretch(jpg.w, jpg.h);
    let light: Vec<f64> = jpg.v.chunks_exact(3).map(|q| (dec(q[0]) * LUMA[0] + dec(q[1]) * LUMA[1] + dec(q[2]) * LUMA[2]) as f64).collect();
    let at: Vec<f64> = (0..140).map(|i| 0.004 + 0.992 * i as f64 / 139.0).collect();
    let (x, y) = (quantiles(luma(&lin), &at), quantiles(light, &at));
    // bỏ phần JPG đã cắt trắng hay bệt đen
    let use_: Vec<(f64, f64)> = x.into_iter().zip(y).map(|(x, y)| (x, enc(y as f32) as f64)).filter(|(x, y)| *y < 0.965 && *y > 0.012 && *x > 2e-5).collect();
    if use_.len() < 12 {
        return plain(&lin);
    }
    // độ sáng chung: đường cong mặc định khớp nhất
    let off = |g: f64| { let mut d: Vec<f64> = use_.iter().map(|(x, y)| (film(x * g) - y).abs()).collect(); d.sort_unstable_by(f64::total_cmp); let n = d.len(); (d[n / 2] + d[(n - 1) / 2]) / 2.0 };
    let g = (0..121).map(|i| 0.25 * 64f64.powf(i as f64 / 120.0)).map(|g| (off(g), g)).min_by(|a, b| a.0.total_cmp(&b.0)).unwrap().1;
    // phần lệch so với đường cong mặc định, làm trơn; ngoài khoảng đo được thì tắt dần
    let (mut lx, mut d) = (vec![], vec![]);
    let mut last = f64::NEG_INFINITY;
    for (x, y) in &use_ {
        if x.ln() - last > 1e-4 { lx.push(x.ln()); d.push(y - film(x * g)); }
        last = x.ln();
    }
    let n = 24;
    let grid: Vec<f64> = (0..n).map(|i| lx[0] + (lx[lx.len() - 1] - lx[0]) * i as f64 / (n - 1) as f64).collect();
    let rough: Vec<f64> = grid.iter().map(|x| interp(*x, &lx, &d)).collect();
    let weigh: Vec<f64> = (-4i32..=4).map(|i| (-(i * i) as f64 / 2.0).exp()).collect();
    let sum: f64 = weigh.iter().sum();
    let soft: Vec<f64> = (0..n as i32).map(|i| weigh.iter().enumerate().map(|(k, w)| w * rough[(i + k as i32 - 4).clamp(0, n as i32 - 1) as usize]).sum::<f64>() / sum).collect();
    let curve = spots().iter().map(|x| {
        let l = x.max(1e-7).ln();
        let c = interp(l, &grid, &soft) * (1.0 - (grid[0] - l) / 3.0).clamp(0.0, 1.0) * (1.0 - (l - grid[n - 1]) / 2.5).clamp(0.0, 1.0);
        (film(x * g) + c).max(0.0) * (x / 2e-4).clamp(0.0, 1.0)
    }).collect();
    let table = table(curve);
    if !colour {
        return Look { table, m: None };
    }
    // so màu trên bản rất mờ: lệch vài điểm ảnh không sao
    let sigma = jpg.w.min(jpg.h) as f64 / 48.0;
    let toned = tone(&lin, &table);
    let pick = |p: &Plane| -> Vec<[f32; 3]> {
        let c: Vec<Plane> = (0..3).map(|c| Plane::new(p.w, p.h, 1, p.v.iter().skip(c).step_by(3).map(|v| v.clamp(0.0, 1.0)).collect()).blur(sigma)).collect();
        (4..p.h).step_by(9).flat_map(|y| (4..p.w).step_by(9).map(move |x| y * p.w + x)).map(|i| [c[0].v[i], c[1].v[i], c[2].v[i]]).collect()
    };
    let (a, b) = (pick(&toned), pick(jpg));
    let ok: Vec<([f32; 3], [f32; 3])> = a.into_iter().zip(b).filter(|(a, b)| a.iter().chain(b).all(|v| *v < 0.93) && a.iter().all(|v| *v > 0.03)).collect();
    if ok.len() < 40 {
        return Look { table, m: None };
    }
    let mut m = [[0f32; 3]; 3];
    for i in 0..3 {
        // mỗi hàng cộng lại bằng 1: xám vẫn là xám
        let o: Vec<usize> = (0..3).filter(|k| *k != i).collect();
        let (mut aa, mut ab, mut bb, mut ar, mut br) = (0f64, 0f64, 0f64, 0f64, 0f64);
        for (a, b) in &ok {
            let (p, q, r) = ((a[o[0]] - a[i]) as f64, (a[o[1]] - a[i]) as f64, (b[i] - a[i]) as f64);
            (aa, ab, bb, ar, br) = (aa + p * p, ab + p * q, bb + q * q, ar + p * r, br + q * r);
        }
        let ridge = 0.02 * ok.len() as f64 * 0.01;
        (aa, bb) = (aa + ridge, bb + ridge);
        let det = aa * bb - ab * ab;
        let s = [((ar * bb - br * ab) / det).clamp(-0.6, 0.6) as f32, ((br * aa - ar * ab) / det).clamp(-0.6, 0.6) as f32];
        (m[i][o[0]], m[i][o[1]], m[i][i]) = (s[0], s[1], 1.0 - s[0] - s[1]);
    }
    Look { table, m: Some(m) }
}

fn tone(lin: &Plane, table: &[f32]) -> Plane {
    Plane::new(lin.w, lin.h, 3, lin.v.par_iter().map(|v| table[(v.clamp(0.0, 1.0) * 65535.0 + 0.5) as usize]).collect())
}

fn apply(lin: Plane, look: &Look) -> Plane {
    let mut p = tone(&lin, &look.table);
    if let Some(m) = &look.m {
        p.v.par_chunks_exact_mut(3).for_each(|q| {
            let c = [q[0], q[1], q[2]];
            (0..3).for_each(|i| q[i] = (m[i][0] * c[0] + m[i][1] * c[1] + m[i][2] * c[2]).clamp(0.0, TOP));
        });
    }
    p
}

/// Bản nửa cỡ và cách lên tông của file vừa đọc: mở ảnh ở Develop rồi xuất thì khỏi đo lại.
type Kept = (std::path::PathBuf, Arc<Plane>, Arc<Look>);
static LAST: Mutex<Vec<Kept>> = Mutex::new(Vec::new());

fn known(path: &Path, turn: u16) -> Res<(Arc<Plane>, Arc<Look>)> {
    if let Some(k) = LAST.lock().unwrap().iter().find(|k| k.0 == path) {
        return Ok((k.1.clone(), k.2.clone()));
    }
    let half = sensor(path, turn, true)?;
    let small = half.fit(512);
    let look = match pics::raw_jpg(path).and_then(|d| Ok((pics::decode_for(&d, turn, 512)?, pics::decode_size(&d).unwrap_or(0)))) {
        Ok((j, long)) if long >= 150 => matched(&small, &j.small(512), long >= 900),
        _ => plain(&small),
    };
    let (half, look) = (Arc::new(half), Arc::new(look));
    let mut all = LAST.lock().unwrap();
    all.push((path.into(), half.clone(), look.clone()));
    if all.len() > 2 { all.remove(0); }
    Ok((half, look))
}

/// Ảnh RAW đã giải mã, thang sRGB, giống tông JPG của máy; vùng sáng có thể lớn hơn 1. side: cạnh dài cần có, 0 là đủ cỡ.
pub fn develop(path: &Path, turn: u16, side: usize) -> Res<Plane> {
    let go = || -> Res<Plane> {
        let (half, look) = known(path, turn)?;
        if side > 0 && side <= half.long() {
            return Ok(apply(half.fit(side), &look));
        }
        drop(half);
        let mut p = apply(sensor(path, turn, false)?, &look);
        // nét nền: ảnh cảm biến mềm hơn JPG của máy
        let y = Plane::new(p.w, p.h, 1, p.v.par_chunks_exact(3).map(|q| q[0] * LUMA[0] + q[1] * LUMA[1] + q[2] * LUMA[2]).collect());
        let s = y.blur(0.8);
        p.v.par_chunks_exact_mut(3).zip(y.v.par_iter().zip(&s.v)).for_each(|(q, (y, s))| { let d = ((y - s) * 0.6).clamp(-0.06, 0.06); q.iter_mut().for_each(|v| *v = (*v + d).max(0.0)) });
        Ok(if side > 0 { p.fit(side) } else { p })
    };
    // thư viện dừng ngang ở vài kiểu file lạ: coi như không đọc được, nơi gọi dùng JPG nhúng
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(go)).unwrap_or_else(|_| Err("không đọc được file RAW này".into()))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Ghi ảnh đã giải mã để so với bản 1.x: CES_RAW=a.dng CES_RA=thu_muc cargo test so_raw
    #[test]
    fn so_raw() {
        let (Ok(f), Ok(to)) = (std::env::var("CES_RAW"), std::env::var("CES_RA")) else { return };
        let turn = pics::shot(&fs::read(&f).unwrap()).1;
        for side in [900, 0] {
            let t = std::time::Instant::now();
            let p = develop(Path::new(&f), turn, side).unwrap();
            println!("{side}: {} x {}, {:.2} giây, sáng nhất {:.3}", p.w, p.h, t.elapsed().as_secs_f64(), p.v.iter().fold(0f32, |a, b| a.max(*b)));
            let mut d: Vec<u8> = [p.w as u32, p.h as u32].iter().flat_map(|v| v.to_le_bytes()).collect();
            d.extend(p.v.iter().flat_map(|v| v.to_le_bytes()));
            fs::write(format!("{to}/raw_{side}.bin"), d).unwrap();
        }
    }

    #[test]
    fn turns_like_exif() {
        let p = Plane::new(3, 2, 3, (0..6).flat_map(|i| [i as f32; 3]).collect());
        let first = |t: u16| { let q = upright(p.clone(), t); (q.w, q.h, q.v.iter().step_by(3).map(|v| *v as u8).collect::<Vec<_>>()) };
        assert_eq!(first(6), (2, 3, vec![3, 0, 4, 1, 5, 2]));
        assert_eq!(first(8), (2, 3, vec![2, 5, 1, 4, 0, 3]));
        assert_eq!(first(3), (3, 2, vec![5, 4, 3, 2, 1, 0]));
        let m = [[2.0, 1.0, 0.0], [0.0, 3.0, 1.0], [1.0, 0.0, 1.0]];
        let one = times(&m, &inverse(&m).unwrap());
        assert!((0..3).all(|i| (0..3).all(|j| (one[i][j] - (i == j) as u8 as f32).abs() < 1e-5)));
    }
}
