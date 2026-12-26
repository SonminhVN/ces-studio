//! Đọc và ghi ảnh: JPG, JPG nhúng trong RAW, thông số chụp, hồ sơ màu. Ảnh đọc ra luôn đứng thẳng và ở hệ màu sRGB.
use crate::model::Info;
use ces_core::plane::{shrink8, Plane};
use rayon::prelude::*;
use std::{fs::File, io::{Cursor, Read, Seek, SeekFrom}, path::Path};

pub type Res<T> = Result<T, String>;

const RAWS: [&str; 14] = ["arw", "cr2", "cr3", "nef", "nrw", "raf", "dng", "orf", "rw2", "pef", "srw", "3fr", "iiq", "sr2"];

pub fn is_raw(ext: &str) -> bool {
    RAWS.contains(&ext)
}

/// Ảnh điểm RGB 8 bit.
pub struct Pic {
    pub w: usize,
    pub h: usize,
    pub rgb: Vec<u8>,
}

impl Pic {
    pub fn from(p: &Plane) -> Pic {
        Pic { w: p.w, h: p.h, rgb: p.v.par_iter().map(|v| (v.clamp(0.0, 1.0) * 255.0 + 0.5) as u8).collect() }
    }

    pub fn plane(&self) -> Plane {
        Plane::new(self.w, self.h, 3, self.rgb.par_iter().map(|v| *v as f32 / 255.0).collect())
    }

    /// Bản nhỏ, cạnh dài tối đa `side`.
    pub fn small(&self, side: usize) -> Plane {
        shrink8(&self.rgb, self.w, self.h, side)
    }

    /// Dựng thẳng theo mã xoay EXIF.
    pub fn upright(self, turn: u16) -> Pic {
        if !(2..=8).contains(&turn) {
            return self;
        }
        let (w, h) = (self.w, self.h);
        let (ow, oh) = if turn >= 5 { (h, w) } else { (w, h) };
        let mut rgb = vec![0u8; self.rgb.len()];
        rgb.par_chunks_exact_mut(ow * 3).enumerate().for_each(|(y, row)| {
            for (x, o) in row.chunks_exact_mut(3).enumerate() {
                let (sx, sy) = match turn {
                    2 => (w - 1 - x, y),
                    3 => (w - 1 - x, h - 1 - y),
                    4 => (x, h - 1 - y),
                    5 => (y, x),
                    6 => (y, h - 1 - x),
                    7 => (w - 1 - y, h - 1 - x),
                    _ => (w - 1 - y, x),
                };
                let i = (sy * w + sx) * 3;
                o.copy_from_slice(&self.rgb[i..i + 3]);
            }
        });
        Pic { w: ow, h: oh, rgb }
    }
}

/// Hệ màu của file JPG gốc: adobe, p3, hoặc srgb.
pub fn space_of(path: &str) -> &'static str {
    let Ok(d) = std::fs::read(path) else { return "srgb" };
    let mut d = zune_jpeg::JpegDecoder::new(std::io::Cursor::new(&d[..]));
    let Some(icc) = d.decode_headers().ok().and_then(|_| d.icc_profile()) else { return "srgb" };
    let named = |s: &str| icc.windows(s.len()).any(|w| w == s.as_bytes()) || { let w16: Vec<u8> = s.bytes().flat_map(|b| [0, b]).collect(); icc.windows(w16.len()).any(|w| w == &w16[..]) };
    if named("Adobe RGB") { "adobe" } else if named("Display P3") { "p3" } else { "srgb" }
}

/// Đưa về sRGB nếu ảnh mang hồ sơ màu khác (iPhone chụp Display P3, máy ảnh đặt Adobe RGB).
fn to_srgb(rgb: Vec<u8>, icc: &[u8]) -> Vec<u8> {
    let named = |s: &[u8]| icc.windows(s.len()).any(|w| w == s);
    if named(b"sRGB") || named(b"\0s\0R\0G\0B") {
        return rgb;
    }
    let go = || {
        let from = moxcms::ColorProfile::new_from_slice(icc).ok()?;
        let t = from.create_transform_8bit(moxcms::Layout::Rgb, &moxcms::ColorProfile::new_srgb(), moxcms::Layout::Rgb, moxcms::TransformOptions::default()).ok()?;
        let mut out = vec![0u8; rgb.len()];
        const PART: usize = 3 << 16;
        rgb.par_chunks(PART).zip(out.par_chunks_mut(PART)).try_for_each(|(a, b)| t.transform(a, b)).ok()?;
        Some(out)
    };
    go().unwrap_or(rgb)
}

pub fn decode(jpg: &[u8], turn: u16) -> Res<Pic> {
    decode_for(jpg, turn, 0)
}

/// Giải mã ở 1/2, 1/4 hay 1/8 cỡ khi chừng đó vẫn đủ cho cạnh dài `side` (0: đủ cỡ): nhanh hơn, đỡ bộ nhớ. Cùng cách chọn với bản 1.x.
pub fn decode_for(jpg: &[u8], turn: u16, side: usize) -> Res<Pic> {
    use zune_core::{bytestream::ZCursor, colorspace::ColorSpace, options::{DecoderOptions, JpegScale}};
    let o = DecoderOptions::default().jpeg_set_out_colorspace(ColorSpace::RGB).set_max_width(1 << 16).set_max_height(1 << 16);
    let mut d = zune_jpeg::JpegDecoder::new_with_options(ZCursor::new(jpg), o);
    d.decode_headers().map_err(|e| format!("{e:?}"))?;
    let full = d.dimensions().ok_or("ảnh rỗng")?;
    let k = [(8, JpegScale::Eighth), (4, JpegScale::Quarter), (2, JpegScale::Half)].into_iter().find(|k| side > 0 && full.0.max(full.1) / k.0 >= side && d.scaled_dimensions(k.1).is_some());
    let (w, h) = k.and_then(|k| d.scaled_dimensions(k.1)).unwrap_or(full);
    if let Some((_, scale)) = k {
        d.set_options(o.jpeg_set_scale(scale));
    }
    let rgb = d.decode().map_err(|e| format!("{e:?}"))?;
    if w * h == 0 || rgb.len() != w * h * 3 {
        return Err("ảnh hỏng".into());
    }
    let rgb = match d.icc_profile() {
        Some(p) => to_srgb(rgb, &p),
        None => rgb,
    };
    Ok(Pic { w, h, rgb }.upright(turn))
}

/// exif: khối EXIF để kèm vào file, từ `carry`.
pub fn encode(p: &Pic, quality: u8, exif: Option<&[u8]>) -> Res<Vec<u8>> {
    jpeg(&p.rgb, p.w, p.h, quality, true, |e| exif.map_or(Ok(()), |x| e.add_app_segment(1, x.to_vec())))
}

/// Nén JPG. split: cắt ảnh thành dải, nén trên mọi nhân rồi ghép bằng các mốc RST của chính chuẩn JPG; ảnh lũy tiến thì không cắt được.
/// dress: đặt thêm thiết lập, thông tin kèm theo.
pub fn jpeg(rgb: &[u8], w: usize, h: usize, quality: u8, split: bool, dress: impl Fn(&mut jpeg_encoder::Encoder<&mut Vec<u8>>) -> Result<(), jpeg_encoder::EncodingError> + Sync) -> Res<Vec<u8>> {
    if w * h == 0 || w > 65535 || h > 65535 {
        return Err("cỡ ảnh không ghi thành JPG được".into());
    }
    let tall = if split { (65535 / w.div_ceil(8)).min(64) / 2 * 16 } else { h }; // giữa hai mốc có tối đa 65535 ô
    let parts = rgb.par_chunks(w * 3 * tall).map(|s| {
        let mut out = Vec::with_capacity(s.len() / 6);
        let mut e = jpeg_encoder::Encoder::new(&mut out, quality);
        dress(&mut e)?;
        e.encode(s, w as u16, (s.len() / w / 3) as u16, jpeg_encoder::ColorType::Rgb)?;
        Ok(out)
    }).collect::<Result<Vec<_>, jpeg_encoder::EncodingError>>().map_err(|e| e.to_string())?;
    let mut all = parts.into_iter();
    let mut out = all.next().unwrap();
    if all.len() == 0 {
        return Ok(out);
    }
    // đầu file của dải đầu thành đầu file của cả ảnh: sửa chiều cao, thêm khoảng cách giữa các mốc
    let (mut at, mut cell) = (2, 0x11);
    while out[at + 1] != 0xDA {
        if out[at + 1] == 0xC0 {
            out[at + 5..at + 7].copy_from_slice(&(h as u16).to_be_bytes());
            cell = out[at + 11] as usize;
        }
        at += 2 + u16::from_be_bytes([out[at + 2], out[at + 3]]) as usize;
    }
    let body = at + 2 + u16::from_be_bytes([out[at + 2], out[at + 3]]) as usize;
    let every = (w.div_ceil(8 * (cell >> 4)) * tall / (8 * (cell & 15))) as u16;
    out.truncate(out.len() - 2);
    for (i, p) in all.enumerate() {
        out.extend([0xFF, 0xD0 + (i % 8) as u8]);
        out.extend(&p[body..p.len() - 2]);
    }
    out.extend([0xFF, 0xD9]);
    out.splice(at..at, [0xFF, 0xDD, 0, 4, (every >> 8) as u8, every as u8]);
    Ok(out)
}

/// Khối EXIF của file gốc, để ảnh xuất giữ giờ chụp, máy, ống kính. Mã xoay về 1 vì ảnh xuất đã đứng thẳng; bỏ ảnh nhỏ kèm theo vì nó là ảnh chưa chỉnh.
pub fn carry(jpg: &[u8]) -> Option<Vec<u8>> {
    let be = |i: usize| jpg.get(i..i + 2).map(|b| u16::from_be_bytes([b[0], b[1]]) as usize);
    let mut i = 2;
    let mut x = loop {
        let (m, n) = (be(i)?, be(i + 2)?);
        if m >> 8 != 0xFF || m == 0xFFDA || n < 2 {
            return None;
        }
        let body = jpg.get(i + 4..i + 2 + n)?;
        if m == 0xFFE1 && body.starts_with(b"Exif\0\0") {
            break body.to_vec();
        }
        i += 2 + n;
    };
    let t = &mut x[6..];
    let big = t.starts_with(b"MM");
    let two = |t: &[u8], i: usize| t.get(i..i + 2).map(|b| (if big { u16::from_be_bytes([b[0], b[1]]) } else { u16::from_le_bytes([b[0], b[1]]) }) as usize);
    let at = t.get(4..8).map(|b| { let b = [b[0], b[1], b[2], b[3]]; (if big { u32::from_be_bytes(b) } else { u32::from_le_bytes(b) }) as usize })?;
    let n = two(t, at)?;
    for k in 0..n {
        let e = at + 2 + k * 12;
        if two(t, e)? == 0x0112 {
            t.get_mut(e + 8..e + 10)?.copy_from_slice(&if big { 1u16.to_be_bytes() } else { 1u16.to_le_bytes() });
        }
    }
    t.get_mut(at + 2 + n * 12..at + 6 + n * 12)?.fill(0);
    Some(x)
}

/// JPG lớn nhất nhúng trong một file RAW, chỉ đọc đúng phần cần: file RAW vài chục MB mà ảnh nhúng chỉ vài MB.
pub fn raw_jpg(path: &Path) -> Res<Vec<u8>> {
    let mut f = File::open(path).map_err(|e| e.to_string())?;
    let found = raw_places(&mut f).into_iter().filter_map(|(at, n)| {
        let top = read_at(&mut f, at, n.min(1 << 16))?;
        jpg_size(&top).map(|(w, h)| (w * h, at, n))
    }).max_by_key(|t| t.0);
    if let Some(d) = found.and_then(|(_, at, n)| read_at(&mut f, at, n)) {
        return Ok(d);
    }
    let d = std::fs::read(path).map_err(|e| e.to_string())?;
    let at = embedded(&d).ok_or("không thấy JPG trong file RAW")?;
    Ok(d[at..].to_vec())
}

pub fn read_at(f: &mut File, at: u64, n: usize) -> Option<Vec<u8>> {
    let mut b = vec![0u8; n];
    f.seek(SeekFrom::Start(at)).ok()?;
    let mut got = 0;
    while got < n {
        match f.read(&mut b[got..]) {
            Ok(0) | Err(_) => break,
            Ok(k) => got += k,
        }
    }
    b.truncate(got);
    (got > 4).then_some(b)
}

/// Cạnh dài của một file JPG.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn decode_size(d: &[u8]) -> Option<usize> {
    jpg_size(d).map(|(w, h)| w.max(h))
}

/// Cỡ (chưa xoay) của ảnh JPG lớn nhất nhúng trong file RAW.
pub fn raw_size(path: &Path) -> Option<(usize, usize)> {
    let mut f = File::open(path).ok()?;
    raw_places(&mut f).into_iter().filter_map(|(at, n)| jpg_size(&read_at(&mut f, at, n.min(1 << 16))?)).max_by_key(|s| s.0 * s.1)
}

/// Cỡ của một JPG thường (không kể JPG không mất dữ liệu mà file RAW dùng cho chính ảnh thô).
fn jpg_size(d: &[u8]) -> Option<(usize, usize)> {
    let be = |i: usize| d.get(i..i + 2).map(|b| u16::from_be_bytes([b[0], b[1]]) as usize);
    if be(0)? != 0xFFD8 {
        return None;
    }
    let mut i = 2;
    loop {
        let (m, n) = (be(i)?, be(i + 2)?);
        if m >> 8 != 0xFF || n < 2 || m == 0xFFDA {
            return None;
        }
        if matches!(m, 0xFFC0..=0xFFC2) {
            return Some((be(i + 7)?, be(i + 5)?));
        }
        i += 2 + n;
    }
}

/// Những chỗ trong file RAW có thể là ảnh JPG: theo cấu trúc TIFF (Sony, Nikon, Canon CR2, DNG, Pentax, Panasonic...) và Fuji RAF.
fn raw_places(f: &mut File) -> Vec<(u64, usize)> {
    let Some(top) = read_at(f, 0, 256) else { return vec![] };
    if top.starts_with(b"FUJIFILMCCD-RAW") {
        let n = |i: usize| u32::from_be_bytes(top[i..i + 4].try_into().unwrap());
        return vec![(n(84) as u64, n(88) as usize)];
    }
    let little = top.starts_with(b"II");
    if !little && !top.starts_with(b"MM") {
        return vec![];
    }
    let two = |b: &[u8]| if little { u16::from_le_bytes([b[0], b[1]]) } else { u16::from_be_bytes([b[0], b[1]]) } as u32;
    let four = |b: &[u8]| { let b = [b[0], b[1], b[2], b[3]]; if little { u32::from_le_bytes(b) } else { u32::from_be_bytes(b) } };
    let (mut todo, mut seen, mut out) = (vec![four(&top[4..8]) as u64], vec![], vec![]);
    while let Some(at) = todo.pop() {
        if at == 0 || seen.contains(&at) || seen.len() > 24 {
            continue;
        }
        seen.push(at);
        let Some(n) = read_at(f, at, 6).map(|b| two(&b) as usize).filter(|n| *n < 600) else { continue };
        let Some(d) = read_at(f, at + 2, n * 12 + 4).filter(|d| d.len() >= n * 12) else { continue };
        let (mut jpg, mut strip) = ((0u64, 0usize), (0u64, 0usize));
        for e in d.chunks_exact(12).take(n) {
            let (tag, kind, count) = (two(e), two(&e[2..]), four(&e[4..]) as usize);
            let v = if kind == 3 { two(&e[8..]) } else { four(&e[8..]) };
            match tag {
                0x0201 => jpg.0 = v as u64,
                0x0202 => jpg.1 = v as usize,
                0x0111 if count == 1 => strip.0 = v as u64,
                0x0117 if count == 1 => strip.1 = v as usize,
                0x002E => out.push((v as u64, count)), // Panasonic: cả ảnh JPG nằm trong một mục
                0x014A if count == 1 => todo.push(v as u64),
                0x014A => todo.extend(read_at(f, v as u64, count.min(16) * 4).iter().flat_map(|b| b.chunks_exact(4).map(four)).map(u64::from)),
                _ => {}
            }
        }
        out.extend([jpg, strip].into_iter().filter(|p| p.0 > 0 && p.1 > 1000));
        if let Some(next) = d.get(n * 12..n * 12 + 4) {
            todo.push(four(next) as u64);
        }
    }
    out
}

/// JPG lớn nhất nhúng trong file RAW -> vị trí.
pub fn embedded(d: &[u8]) -> Option<usize> {
    let be = |i: usize| d.get(i..i + 2).map(|b| u16::from_be_bytes([b[0], b[1]]) as usize);
    let size = |start: usize| -> Option<usize> {
        let mut i = start + 2;
        loop {
            let (m, n) = (be(i)?, be(i + 2)?);
            if m >> 8 != 0xFF || n < 2 || m == 0xFFDA {
                return None;
            }
            if matches!(m, 0xFFC0..=0xFFC2) {
                return Some(be(i + 7)? * be(i + 5)?);
            }
            i += 2 + n;
        }
    };
    (0..d.len().saturating_sub(4)).filter(|&i| d[i] == 0xFF && d[i + 1] == 0xD8 && d[i + 2] == 0xFF).filter_map(|i| size(i).map(|n| (i, n))).max_by_key(|t| t.1).map(|t| t.0)
}

/// "1/833.3333" -> "1/833 s", "0.5" -> "0.5 s".
fn shutter(s: &str) -> String {
    let short = |v: &str| v.parse::<f64>().map_or(v.to_string(), |v| if v >= 10.0 { format!("{v:.0}") } else { format!("{}", (v * 10.0).round() / 10.0) });
    match s.split_once('/') {
        _ if s.is_empty() => String::new(),
        Some((a, b)) => format!("{a}/{} s", short(b)),
        None => format!("{} s", short(s)),
    }
}

/// Bù sáng (EV) ghi trong khối EXIF.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn bias(tiff: &[u8]) -> Option<f32> {
    use exif::{In, Tag, Value};
    let d = tiff.strip_prefix(b"Exif\0\0").unwrap_or(tiff);
    let x = exif::Reader::new().read_raw(d.to_vec()).ok()?;
    match &x.get_field(Tag::ExposureBiasValue, In::PRIMARY)?.value {
        Value::SRational(v) => v.first().map(|r| r.to_f32()),
        Value::Rational(v) => v.first().map(|r| r.to_f32()),
        _ => None,
    }
    .map(|v| (v * 100.0).round() / 100.0)
}

/// Thông số chụp, mã xoay, giờ chụp tính bằng giây (chỉ để so các ảnh chụp gần nhau; 0: không rõ).
pub fn shot(d: &[u8]) -> (Info, u16, f64) {
    use exif::{In, Tag, Value};
    let Ok(x) = exif::Reader::new().continue_on_error(true).read_from_container(&mut Cursor::new(d)).or_else(|e| e.distill_partial_result(|_| {})) else {
        return Default::default();
    };
    let text = |t: Tag| x.get_field(t, In::PRIMARY).map(|f| f.display_value().to_string().trim_matches('"').trim().to_string()).unwrap_or_default();
    let turn = match x.get_field(Tag::Orientation, In::PRIMARY).map(|f| &f.value) {
        Some(Value::Short(v)) => v.first().copied().unwrap_or(1),
        _ => 1,
    };
    // có phần mềm ghi phân số thành hai số nguyên: "28, 10" là 2,8
    let ratio = |t: Tag| {
        let s = text(t);
        match s.split_once(", ").and_then(|(a, b)| Some((a.parse::<f64>().ok()?, b.parse::<f64>().ok().filter(|b| *b > 0.0)?))) {
            Some((a, b)) if a < b => format!("1/{}", (b / a).round()),
            Some((a, b)) => format!("{}", (a / b * 10.0).round() / 10.0),
            None => s,
        }
    };
    let unit = |s: String, a: &str, b: &str| if s.is_empty() { s } else { format!("{a}{s}{b}") };
    let clean = |s: String| s.split('"').next().unwrap_or("").trim().to_string();
    let i = Info {
        taken: text(Tag::DateTimeOriginal),
        camera: clean(text(Tag::Model)),
        lens: clean(text(Tag::LensModel)),
        shutter: shutter(&ratio(Tag::ExposureTime)),
        aperture: unit(ratio(Tag::FNumber), "f/", ""),
        iso: unit(text(Tag::PhotographicSensitivity), "ISO ", ""),
        focal: unit(ratio(Tag::FocalLength), "", " mm"),
        flash: x.get_field(Tag::Flash, In::PRIMARY).and_then(|f| f.value.get_uint(0)).is_some_and(|v| v & 1 == 1),
    };
    let n: Vec<f64> = i.taken.split(|c: char| !c.is_ascii_digit()).filter_map(|s| s.parse().ok()).collect();
    let part: f64 = format!("0.{}", text(Tag::SubSecTimeOriginal).trim()).parse().unwrap_or(0.0);
    let when = if n.len() >= 6 { (((n[0] * 372.0 + n[1] * 31.0 + n[2]) * 24.0 + n[3]) * 60.0 + n[4]) * 60.0 + n[5] + part } else { 0.0 };
    (i, turn, when)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pic() -> Pic {
        Pic { w: 3, h: 2, rgb: (0..18).collect() }
    }

    #[test]
    fn turns_match_exif() {
        let at = |p: &Pic, x: usize, y: usize| p.rgb[(y * p.w + x) * 3];
        // điểm góc trên trái của ảnh gốc (0) phải tới đúng chỗ
        for (turn, w, x, y) in [(1, 3, 0, 0), (2, 3, 2, 0), (3, 3, 2, 1), (4, 3, 0, 1), (5, 2, 0, 0), (6, 2, 1, 0), (7, 2, 1, 2), (8, 2, 0, 2)] {
            let p = pic().upright(turn);
            assert_eq!((p.w, at(&p, x, y)), (w, 0), "mã {turn}");
        }
    }

    #[test]
    fn exif_goes_with_the_export() {
        // TIFF nhỏ nhất: mã xoay 6 và có con trỏ tới ảnh nhỏ
        let mut x = b"Exif\0\0II*\0\x08\0\0\0\x01\0\x12\x01\x03\0\x01\0\0\0\x06\0\0\0\x63\0\0\0".to_vec();
        let big = Pic { w: 64, h: 48, rgb: vec![90; 64 * 48 * 3] };
        let j = encode(&big, 90, Some(&x)).unwrap();
        x[24] = 1;
        x[28] = 0;
        assert_eq!(carry(&j).unwrap(), x);
        let d = decode(&j, 1).unwrap();
        assert!(d.w == 64 && d.rgb.iter().all(|v| v.abs_diff(90) < 3));
    }

    /// Nén theo dải phải mở ra đúng ảnh nén liền một mạch.
    #[test]
    fn strips_join_into_one_jpeg() {
        for (w, h, q) in [(700, 1300, 95), (701, 1301, 80), (9000, 1030, 95), (64, 20, 80)] {
            let rgb: Vec<u8> = (0..w * h * 3).map(|i| ((i / 3 % w) * 255 / w + (i / 3 / w) * 97 / h + i % 3 * 20) as u8).collect();
            let [a, b] = [true, false].map(|split| decode(&jpeg(&rgb, w, h, q, split, |_| Ok(())).unwrap(), 1).unwrap());
            assert!((a.w, a.h) == (w, h) && a.rgb == b.rgb, "{w}x{h}");
        }
    }
}
