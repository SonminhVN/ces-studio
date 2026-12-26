//! Xuất ảnh: đặt tên, cỡ ảnh, làm nét, hệ màu, logo, metadata, ghi file. Cùng công thức với autoedit/library/exporter.py của bản 1.x.
use crate::{caption::{self, Words}, crew, dials::LEVELS, model::*, pics::Res};
use ces_core::plane::Plane;
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, io::Cursor, path::{Path, PathBuf}, sync::OnceLock};

#[derive(Clone, PartialEq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Mark {
    pub kind: String, // logo | image | text
    pub image: String,
    pub text: String,
    pub anchor: String, // t m b + l c r
    pub size: f32,      // % bề rộng ảnh
    pub inset: f32,     // % cạnh ngắn
    pub opacity: f32,
}

impl Default for Mark {
    fn default() -> Self {
        Mark { kind: "logo".into(), image: String::new(), text: "© Ban điều hành Thể thao Nhân văn CES".into(), anchor: "tc".into(), size: 17.0, inset: 3.0, opacity: 100.0 }
    }
}

/// Thiết lập một lượt xuất. Tên và mặc định theo EXPORT_DEFAULTS của bản 1.x.
#[derive(Clone, PartialEq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Out {
    pub place: String, // default (thư mục Xuat cạnh ảnh) | folder | same | desktop
    pub folder: String,
    pub sub_on: bool,
    pub sub: String,
    pub existing: String, // ask | unique | overwrite | skip
    pub rename_on: bool,
    pub rename: String,
    pub custom: String,
    pub template: String,
    pub start: u32,
    pub upper: bool,
    pub format: String, // jpg | webp | png | tif
    pub quality: u8,
    pub chroma: String, // auto | 444 | 420
    pub progressive: bool,
    pub bits: u8,
    pub zip: bool,      // TIFF có nén
    pub space: String,  // srgb | adobe | p3
    pub limit_on: bool,
    pub limit_kb: u32,
    pub resize_on: bool,
    pub resize: String, // long | short | wh | mp | pct
    pub wide: u32,
    pub high: u32,
    pub mp: f32,
    pub pct: f32,
    pub no_enlarge: bool,
    pub ppi: u32,
    pub sharpen_on: bool,
    pub sharpen_for: String, // screen | matte | glossy
    pub sharpen: String,     // low | standard | high
    pub edit: bool,          // áp chỉnh màu, retouch
    pub retouch_on: bool,
    pub retouch_level: usize,
    pub retouch_off: u8,
    pub retouch_teeth: bool, // làm trắng răng khi xuất, kể cả khi mức đang chọn không có
    pub retouch_keep: bool,
    pub mark_on: bool,
    pub mark: Mark,
    pub metadata: String, // all | copyright | none
    pub strip_person: bool,
    pub strip_gps: bool,
    pub strip_caption: bool,
    pub artist: String,
    pub copyright: String,
    pub after: String, // nothing | explorer | app
    pub app: String,
    pub beep: bool,
}

impl Default for Out {
    fn default() -> Self {
        let s = |v: &str| v.to_string();
        Out {
            place: s("default"), folder: s(""), sub_on: false, sub: s(""), existing: s("ask"), rename_on: false, rename: s("filename"), custom: s(""), template: s("{ngay}_{chu}_{so}"), start: 1,
            upper: false, format: s("jpg"), quality: 95, chroma: s("auto"), progressive: false, bits: 8, zip: true, space: s("srgb"), limit_on: false, limit_kb: 1000, resize_on: false, resize: s("long"),
            wide: 2048, high: 2048, mp: 12.0, pct: 50.0, no_enlarge: true, ppi: 300, sharpen_on: false, sharpen_for: s("screen"), sharpen: s("standard"), edit: true, retouch_on: false, retouch_level: 0,
            retouch_off: 0, retouch_teeth: false, retouch_keep: true, mark_on: true, mark: Mark::default(), metadata: s("all"), strip_person: false, strip_gps: false, strip_caption: false, artist: s(""), copyright: s(""),
            after: s("nothing"), app: s(""), beep: false,
        }
    }
}

/// Preset xuất có sẵn. Chỉ đổi định dạng, cỡ, làm nét, metadata; nơi lưu, cách đặt tên, logo của người dùng giữ nguyên.
pub fn builtin(now: &Out) -> [(&'static str, Out); 4] {
    let d = Out::default();
    let keep = |o: Out| Out {
        place: now.place.clone(), folder: now.folder.clone(), sub_on: now.sub_on, sub: now.sub.clone(), existing: now.existing.clone(), rename_on: now.rename_on, rename: now.rename.clone(), custom: now.custom.clone(),
        template: now.template.clone(), start: now.start, upper: now.upper, after: now.after.clone(), app: now.app.clone(), beep: now.beep, mark_on: now.mark_on, mark: now.mark.clone(), retouch_on: now.retouch_on,
        retouch_level: now.retouch_level, retouch_off: now.retouch_off, retouch_teeth: now.retouch_teeth, retouch_keep: now.retouch_keep, edit: now.edit, artist: now.artist.clone(), copyright: now.copyright.clone(), ..o
    };
    [
        ("JPG chất lượng cao (cỡ gốc)", keep(d.clone())),
        ("Đăng Facebook / web (cạnh dài 2048 px)", keep(Out { quality: 85, resize_on: true, sharpen_on: true, ppi: 72, strip_gps: true, ..d.clone() })),
        ("Gửi nhanh qua Zalo / Messenger (1200 px, dưới 500 KB)", keep(Out { quality: 80, resize_on: true, wide: 1200, high: 1200, limit_on: true, limit_kb: 500, sharpen_on: true, ppi: 72, metadata: "copyright".into(), ..d.clone() })),
        ("In ấn (TIFF 300 ppi)", keep(Out { format: "tif".into(), sharpen_on: true, sharpen_for: "glossy".into(), ..d })),
    ]
}

impl Out {
    /// Thiết lập gói trong một dòng, để hỏi lại trước khi xuất.
    pub fn brief(&self) -> String {
        let place = match self.place.as_str() { "folder" => format!("thư mục {}", self.folder), "same" => "cạnh ảnh gốc".into(), "desktop" => "Desktop".into(), _ => "thư mục Xuat".into() };
        let side = if !self.resize_on { "cỡ gốc".into() } else { match self.resize.as_str() { "mp" => format!("{} MP", self.mp), "pct" => format!("{} %", self.pct), "wh" => format!("{} x {} px", self.wide, self.high), "short" => format!("cạnh ngắn {} px", self.wide), _ => format!("cạnh dài {} px", self.wide) } };
        format!("{}, {side}, {}, lưu vào {place}", self.format.to_uppercase(), if self.mark_on { "có logo" } else { "không logo" })
    }
}

// ------------------------------------------------------------ nơi lưu, tên file
static NAMING: std::sync::Mutex<(bool, String)> = std::sync::Mutex::new((false, String::new()));
/// Cách đặt tên file trong Cài đặt: bỏ dấu tiếng Việt, chữ thay khoảng trắng.
pub fn naming(ascii: bool, space: &str) {
    *NAMING.lock().unwrap() = (ascii, space.into());
}

/// Tên file, tên thư mục do người dùng đặt: bỏ ký tự hệ điều hành cấm, theo cách đặt tên trong Cài đặt.
pub fn plain_name(s: &str) -> String {
    let (ascii, space) = NAMING.lock().unwrap().clone();
    let s = if ascii { s.chars().map(|c| { let p = crate::helper::brain::plain(&c.to_string()); if c.is_uppercase() { p.to_uppercase() } else { p } }).collect() } else { s.to_string() };
    let s = tidy(&s);
    if space.is_empty() || space == " " { s } else { s.replace(' ', &space) }
}

fn tidy(s: &str) -> String {
    s.chars().map(|c| if "/\\:*?\"<>|".contains(c) || c.is_control() { '_' } else { c }).collect::<String>().trim().trim_end_matches('.').to_string()
}

/// Thư mục nhận ảnh. top: thư mục đang mở.
pub fn dir(o: &Out, src: &str, top: &Path) -> PathBuf {
    let d = match o.place.as_str() {
        "folder" if !o.folder.is_empty() => PathBuf::from(&o.folder),
        "same" => Path::new(src).parent().map_or(top.to_path_buf(), Path::to_path_buf),
        "desktop" => std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map_or(top.to_path_buf(), |h| PathBuf::from(h).join("Desktop")),
        _ => top.join("Xuat"),
    };
    if o.sub_on && !o.sub.trim().is_empty() { d.join(plain_name(&o.sub)) } else { d }
}

pub const NAMES: [(&str, &str); 7] = [
    ("filename", "Tên gốc (Filename)"), ("filename_seq", "Tên gốc - số thứ tự (Filename - Sequence)"), ("custom_seq", "Tên tuỳ chọn - số thứ tự (Custom Name - Sequence)"),
    ("custom_n_of", "Tên tuỳ chọn (x / tổng) (Custom Name (x of y))"), ("date_filename", "Ngày - tên gốc (Date - Filename)"), ("custom", "Tên tuỳ chọn (Custom Name)"), ("template", "Tự ghép mẫu tên (Template)"),
];
pub const VARS: [(&str, &str); 13] = [
    ("{ten}", "tên gốc"), ("{chu}", "chữ ở ô Custom Text"), ("{so}", "số thứ tự"), ("{so4}", "số thứ tự đủ 4 chữ số"), ("{tong}", "tổng số ảnh"), ("{ngay}", "ngày chụp, 20250501"), ("{nam}", "năm chụp"),
    ("{thang}", "tháng chụp"), ("{ngaythang}", "ngày trong tháng"), ("{gio}", "giờ chụp, 193005"), ("{may}", "máy ảnh"), ("{rong}", "bề rộng ảnh gốc"), ("{cao}", "chiều cao ảnh gốc"),
];

/// Tên file xuất, có đuôi. at: thứ tự trong lượt xuất, từ 0.
pub fn name(o: &Out, p: &Photo, at: usize, total: usize) -> String {
    let stem = p.name.rsplit('/').next().unwrap_or(&p.name);
    let mut base = stem.rsplit_once('.').map_or(stem, |t| t.0).to_string();
    let when: String = p.date().chars().filter(char::is_ascii_digit).chain(std::iter::repeat('0')).take(14).collect();
    if o.rename_on {
        let n = o.start as usize + at;
        let seq = format!("{n:0w$}", w = (o.start as usize + total.saturating_sub(1)).to_string().len());
        let own = tidy(&o.custom);
        let custom = if own.is_empty() { "anh".to_string() } else { own.clone() };
        base = match o.rename.as_str() {
            "filename_seq" => format!("{base}-{seq}"),
            "custom_seq" => format!("{custom}-{seq}"),
            "custom_n_of" => format!("{custom} ({n} of {total})"),
            "date_filename" => format!("{}-{base}", &when[..8]),
            "custom" => if total <= 1 { custom } else { format!("{custom}-{seq}") },
            "template" => {
                let (w, h) = (p.w.to_string(), p.h.to_string());
                let four = format!("{n:04}");
                let all = total.to_string();
                let camera = if p.info.camera.is_empty() { "may" } else { &p.info.camera };
                let vals = [&base, &own, &seq, &four, &all, &when[..8], &when[..4], &when[4..6], &when[6..8], &when[8..14], camera, &w, &h];
                let t = VARS.iter().zip(vals).fold(o.template.clone(), |t, (v, x)| t.replace(v.0, x));
                let t = t.trim_matches(['_', '-', ' ']).to_string();
                if t.is_empty() { base } else { t }
            }
            _ => base,
        };
    }
    let ext = if o.upper { o.format.to_uppercase() } else { o.format.clone() };
    format!("{}.{ext}", plain_name(&base))
}

/// Thêm -1, -2... tới khi chưa có trên đĩa và chưa ai dùng trong lượt này.
pub fn fresh(path: PathBuf, taken: impl Fn(&Path) -> bool) -> PathBuf {
    if !path.exists() && !taken(&path) {
        return path;
    }
    let (stem, ext) = (path.file_stem().unwrap_or_default().to_string_lossy().to_string(), path.extension().unwrap_or_default().to_string_lossy().to_string());
    (1..).map(|i| path.with_file_name(format!("{stem}-{i}.{ext}"))).find(|p| !p.exists() && !taken(p)).unwrap()
}

// ------------------------------------------------------------ cỡ ảnh
/// Cỡ ảnh ra của một ảnh w x h.
pub fn size(o: &Out, w: usize, h: usize) -> (usize, usize) {
    if !o.resize_on || w * h == 0 {
        return (w, h);
    }
    let (fw, fh, a, b) = (w as f64, h as f64, o.wide as f64, o.high as f64);
    let f = match o.resize.as_str() {
        "short" => a / fw.min(fh),
        "wh" => (a / fw).min(b / fh),
        "pct" => o.pct as f64 / 100.0,
        "mp" => (o.mp as f64 * 1e6 / (fw * fh)).sqrt(),
        _ => a / fw.max(fh),
    };
    let f = if o.no_enlarge { f.min(1.0) } else { f }.max(1e-3);
    (((fw * f).round() as usize).max(1), ((fh * f).round() as usize).max(1))
}

// ------------------------------------------------------------ làm nét khi xuất
fn sharpen(p: &mut Plane, o: &Out) {
    let (r, a) = match o.sharpen_for.as_str() { "matte" => (1.0, 0.65), "glossy" => (0.8, 0.55), _ => (0.6, 0.45) };
    ces_core::photo::sharpen(p, r, a * match o.sharpen.as_str() { "low" => 0.6, "high" => 1.5, _ => 1.0 });
}

// ------------------------------------------------------------ logo, chữ bản quyền
pub const LOGO: &[u8] = include_bytes!("../../autoedit/assets/club_logo.png");

/// Hình sẽ gắn, RGBA đã nhân trước với độ trong.
fn stamp(m: &Mark) -> Option<Plane> {
    if m.kind == "text" {
        return write(&m.text);
    }
    let own = (m.kind == "image").then(|| fs::read(&m.image).ok()).flatten();
    let i = image::load_from_memory(own.as_deref().unwrap_or(LOGO)).ok()?.to_rgba8();
    let v = i.pixels().flat_map(|p| { let a = p[3] as f32 / 255.0; [p[0] as f32 / 255.0 * a, p[1] as f32 / 255.0 * a, p[2] as f32 / 255.0 * a, a] }).collect();
    Some(Plane::new(i.width() as usize, i.height() as usize, 4, v))
}

/// Chữ trắng có bóng, bằng phông có sẵn của máy.
fn write(text: &str) -> Option<Plane> {
    use ab_glyph::{Font, FontVec, PxScale, ScaleFont};
    static FONT: OnceLock<Option<FontVec>> = OnceLock::new();
    let font = FONT.get_or_init(|| {
        let win = std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into());
        [format!("{win}\\Fonts\\segoeuib.ttf"), format!("{win}\\Fonts\\arialbd.ttf"), "/System/Library/Fonts/Supplemental/Arial Bold.ttf".into(), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf".into(),
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf".into(), "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf".into()].iter().find_map(|f| FontVec::try_from_vec(fs::read(f).ok()?).ok())
    }).as_ref()?;
    let f = font.as_scaled(PxScale::from(160.0));
    let (mut x, mut last, mut glyphs) = (20.0f32, None, vec![]);
    for c in text.trim().chars() {
        let g = f.scaled_glyph(c);
        x += last.map_or(0.0, |l| f.kern(l, g.id));
        last = Some(g.id);
        let mut g = g;
        g.position = ab_glyph::point(x, 20.0 + f.ascent());
        x += f.h_advance(last?);
        glyphs.push(g);
    }
    if glyphs.is_empty() {
        return None;
    }
    let (w, h) = (x as usize + 40, (f.height() + 60.0) as usize);
    let mut ink = Plane::new(w, h, 1, vec![0.0; w * h]);
    for g in glyphs {
        if let Some(o) = font.outline_glyph(g) {
            let b = o.px_bounds();
            o.draw(|gx, gy, c| {
                let (px, py) = (b.min.x as i32 + gx as i32, b.min.y as i32 + gy as i32);
                if px >= 0 && py >= 0 && (px as usize) < w && (py as usize) < h {
                    let v = &mut ink.v[py as usize * w + px as usize];
                    *v = v.max(c);
                }
            });
        }
    }
    let soft = ink.blur(6.0);
    let shade = |i: usize| if i >= w * 8 { soft.v[i - w * 8] * 0.8 } else { 0.0 };
    Some(Plane::new(w, h, 4, (0..w * h).flat_map(|i| { let a = ink.v[i].min(1.0); [a, a, a, a + shade(i) * (1.0 - a)] }).collect()))
}

/// Khung của logo trên ảnh w x h: x, y, rộng, cao. mw, mh: cỡ hình gốc.
fn spot(m: &Mark, w: usize, h: usize, mw: usize, mh: usize) -> (i64, i64, usize, usize) {
    let mut k = (w as f32 * m.size / 100.0).max(1.0) / mw as f32;
    if mh as f32 * k > h as f32 {
        k = h as f32 / mh as f32;
    }
    let (lw, lh) = (((mw as f32 * k) as usize).max(1), ((mh as f32 * k) as usize).max(1));
    let gap = (w.min(h) as f32 * m.inset / 100.0) as i64;
    let mut c = m.anchor.chars();
    let (v, u) = (c.next().unwrap_or('t'), c.next().unwrap_or('c'));
    let x = match u { 'l' => gap, 'r' => w as i64 - lw as i64 - gap, _ => (w as i64 - lw as i64) / 2 };
    let y = match v { 'b' => h as i64 - lh as i64 - gap, 'm' => (h as i64 - lh as i64) / 2, _ => gap };
    (x, y, lw, lh)
}

fn mark(p: &mut Plane, m: &Mark) {
    let Some(s) = stamp(m) else { return };
    let (x, y, lw, lh) = spot(m, p.w, p.h, s.w, s.h);
    let s = if lw <= s.w && lh <= s.h { s.area(lw, lh) } else { grow(&s, lw, lh) };
    for j in 0..lh {
        let Some(py) = usize::try_from(y + j as i64).ok().filter(|v| *v < p.h) else { continue };
        for i in 0..lw {
            let Some(px) = usize::try_from(x + i as i64).ok().filter(|v| *v < p.w) else { continue };
            let (a, k) = (&s.v[(j * lw + i) * 4..][..4], m.opacity / 100.0);
            p.v[(py * p.w + px) * 3..][..3].iter_mut().zip(a).for_each(|(o, c)| *o = *o * (1.0 - a[3] * k) + c * k);
        }
    }
}

/// Phóng to.
pub fn grow(p: &Plane, w: usize, h: usize) -> Plane {
    use image::{imageops::{resize, FilterType::Lanczos3}, ImageBuffer, Rgb, Rgba};
    let (sw, sh) = (p.w as u32, p.h as u32);
    let mut v = if p.n == 4 { resize(&ImageBuffer::<Rgba<f32>, _>::from_raw(sw, sh, p.v.clone()).unwrap(), w as u32, h as u32, Lanczos3).into_raw() } else { resize(&ImageBuffer::<Rgb<f32>, _>::from_raw(sw, sh, p.v.clone()).unwrap(), w as u32, h as u32, Lanczos3).into_raw() };
    v.iter_mut().for_each(|x| *x = x.clamp(0.0, 1.0));
    Plane::new(w, h, p.n, v)
}

/// Logo cho giao diện xem trước: PNG, tối đa 1000 px.
pub fn sample(m: &Mark) -> Option<(Vec<u8>, usize, usize)> {
    let s = stamp(m)?;
    let s = if s.w > 1000 { let h = (s.h * 1000 / s.w).max(1); s.area(1000, h) } else { s };
    let v: Vec<u8> = s.v.chunks_exact(4).flat_map(|q| { let a = q[3].max(1e-4); [q[0] / a, q[1] / a, q[2] / a, q[3]].map(|v| (v.clamp(0.0, 1.0) * 255.0).round() as u8) }).collect();
    let mut out = vec![];
    image::RgbaImage::from_raw(s.w as u32, s.h as u32, v)?.write_to(&mut Cursor::new(&mut out), image::ImageFormat::Png).ok()?;
    Some((out, s.w, s.h))
}

// ------------------------------------------------------------ metadata
fn exif_for(o: &Out, old: Option<Vec<u8>>) -> Option<Vec<u8>> {
    use exif::{experimental::Writer, Field, In, Tag, Value};
    let (who, right) = (o.artist.trim(), o.copyright.trim());
    if o.metadata == "none" || old.is_none() && who.is_empty() && right.is_empty() {
        return None;
    }
    let touch = o.metadata == "copyright" || o.strip_gps || o.strip_person || o.strip_caption || !who.is_empty() || !right.is_empty();
    if !touch {
        return old;
    }
    let had: Vec<Field> = old.and_then(|x| exif::parse_exif(&x[6..]).ok()).map(|f| f.0).unwrap_or_default();
    let mut keep: Vec<Field> = had.into_iter().filter(|f| {
        let (c, n) = (f.tag.context(), f.tag.number());
        let gps = c == exif::Context::Gps;
        let person = matches!((c, n), (exif::Context::Tiff, 0x013B | 0x9C9D) | (exif::Context::Exif, 0xA430));
        let words = matches!((c, n), (exif::Context::Tiff, 0x010E | 0x9C9B | 0x9C9C | 0x9C9E | 0x9C9F) | (exif::Context::Exif, 0x9286));
        let safe = !matches!((c, n), (exif::Context::Exif, 0x927C | 0xA005)) && f.ifd_num == In::PRIMARY; // ghi chú riêng của hãng trỏ vào chỗ cũ trong file, chép sang là sai
        if o.metadata == "copyright" { matches!(f.tag, Tag::Artist | Tag::Copyright) && !(person && o.strip_person) } else { safe && !(gps && o.strip_gps) && !(person && o.strip_person) && !(words && o.strip_caption) }
    }).collect();
    for (tag, v) in [(Tag::Artist, who), (Tag::Copyright, right)] {
        if !v.is_empty() {
            keep.retain(|f| f.tag != tag);
            keep.push(Field { tag, ifd_num: In::PRIMARY, value: Value::Ascii(vec![v.as_bytes().to_vec()]) });
        }
    }
    if keep.is_empty() {
        return None;
    }
    let mut w = Writer::new();
    keep.iter().for_each(|f| w.push_field(f));
    let mut b = Cursor::new(b"Exif\0\0".to_vec());
    // các vị trí trong khối tính từ đầu phần TIFF, nên ghi riêng rồi mới ghép
    let mut t = Cursor::new(vec![]);
    w.write(&mut t, true).ok()?;
    b.get_mut().extend(t.into_inner());
    Some(b.into_inner())
}

// ------------------------------------------------------------ ghi file
fn profile(space: &str) -> Option<moxcms::ColorProfile> {
    match space { "adobe" => Some(moxcms::ColorProfile::new_adobe_rgb()), "p3" => Some(moxcms::ColorProfile::new_display_p3()), _ => None }
}

/// Đổi sang hệ màu xuất. -> hồ sơ ICC để kèm vào file
fn convert(p: &mut Plane, space: &str) -> Option<Vec<u8>> {
    let to = profile(space)?;
    let icc = to.encode().ok()?;
    let t = moxcms::ColorProfile::new_srgb().create_transform_f32(moxcms::Layout::Rgb, &to, moxcms::Layout::Rgb, Default::default()).ok()?;
    let row = p.w * 3;
    p.v.par_chunks_mut(row * 16).for_each(|c| {
        let old: Vec<f32> = c.iter().map(|v| v.clamp(0.0, 1.0)).collect();
        let _ = t.transform(&old, c);
    });
    Some(icc)
}

fn eight(p: &Plane) -> Vec<u8> {
    p.v.par_iter().map(|v| (v.clamp(0.0, 1.0) * 255.0 + 0.5) as u8).collect()
}
fn sixteen(p: &Plane) -> Vec<u16> {
    p.v.par_iter().map(|v| (v.clamp(0.0, 1.0) * 65535.0 + 0.5) as u16).collect()
}

fn jpg(rgb: &[u8], w: usize, h: usize, q: u8, o: &Out, exif: Option<&[u8]>, icc: Option<&[u8]>) -> Res<Vec<u8>> {
    use jpeg_encoder::{PixelDensity, SamplingFactor};
    crate::pics::jpeg(rgb, w, h, q, !o.progressive, |e| {
        e.set_sampling_factor(if o.chroma == "444" || o.chroma == "auto" && q >= 90 { SamplingFactor::F_1_1 } else { SamplingFactor::F_2_2 });
        e.set_progressive(o.progressive);
        e.set_density(PixelDensity::dpi(o.ppi as u16));
        exif.map_or(Ok(()), |x| e.add_app_segment(1, x.to_vec()))?;
        icc.map_or(Ok(()), |i| e.add_icc_profile(i))
    })
}

fn webp(rgb: &[u8], w: usize, h: usize, q: u8) -> Vec<u8> {
    ::webp::Encoder::from_rgb(rgb, w as u32, h as u32).encode(q as f32).to_vec()
}

/// Ghi với chất lượng cao nhất mà file không quá giới hạn. Tới mức 30 vẫn quá thì lấy mức 30.
fn under(o: &Out, make: impl Fn(u8) -> Res<Vec<u8>>) -> Res<Vec<u8>> {
    let b = make(o.quality)?;
    let most = o.limit_kb as usize * 1024;
    if !o.limit_on || b.len() <= most {
        return Ok(b);
    }
    let (mut lo, mut hi) = (30u8, o.quality.max(31) - 1);
    let mut best = make(lo)?;
    while lo < hi {
        let m = (lo + hi).div_ceil(2);
        let b = make(m)?;
        if b.len() <= most { (lo, best) = (m, b) } else { hi = m - 1 }
    }
    Ok(best)
}

/// Một thẻ TIFF ghi nguyên các byte. KIND 2: chữ, thư viện chỉ nhận chữ không dấu; 7: khối dữ liệu.
struct Raw<const KIND: u16>(Vec<u8>);

impl<const KIND: u16> tiff::encoder::TiffValue for Raw<KIND> {
    const BYTE_LEN: u8 = 1;
    const FIELD_TYPE: tiff::tags::Type = if KIND == 2 { tiff::tags::Type::ASCII } else { tiff::tags::Type::UNDEFINED };
    fn count(&self) -> usize {
        self.0.len()
    }
    fn data(&self) -> std::borrow::Cow<'_, [u8]> {
        (&self.0).into()
    }
}

/// Các mục caption được ghi vào file xuất, theo mục Metadata.
fn words_for(o: &Out, mut w: Words) -> Words {
    if o.strip_person { w.remove("creator"); }
    for (k, v) in [("creator", &o.artist), ("copyright", &o.copyright)] {
        if !v.trim().is_empty() { w.insert(k.into(), v.trim().into()); }
    }
    if o.metadata == "none" { w.clear() }
    if o.metadata == "copyright" || o.strip_caption { w.retain(|k, _| k == "creator" || k == "copyright") }
    w
}

/// Gắn hồ sơ màu, EXIF, caption vào file WebP: các khối RIFF quanh phần ảnh đã nén.
fn webp_with(d: Vec<u8>, w: usize, h: usize, icc: Option<&[u8]>, exif: Option<&[u8]>, xmp: Option<&str>) -> Vec<u8> {
    if icc.is_none() && exif.is_none() && xmp.is_none() || d.len() < 12 {
        return d;
    }
    let chunk = |id: &[u8; 4], b: &[u8]| [&id[..], &(b.len() as u32).to_le_bytes(), b, &[0u8; 1][..b.len() % 2]].concat();
    let size = |n: usize| ((n - 1) as u32).to_le_bytes()[..3].to_vec();
    let flags = (icc.is_some() as u8) << 5 | (exif.is_some() as u8) << 3 | (xmp.is_some() as u8) << 2;
    let mut body = chunk(b"VP8X", &[vec![flags, 0, 0, 0], size(w), size(h)].concat());
    icc.into_iter().for_each(|i| body.extend(chunk(b"ICCP", i)));
    body.extend(&d[12..]);
    exif.into_iter().for_each(|x| body.extend(chunk(b"EXIF", &x[6..])));
    xmp.into_iter().for_each(|x| body.extend(chunk(b"XMP ", x.as_bytes())));
    [b"RIFF".to_vec(), (body.len() as u32 + 4).to_le_bytes().to_vec(), b"WEBP".to_vec(), body].concat()
}

fn encode(p: &Plane, o: &Out, exif: Option<Vec<u8>>, icc: Option<Vec<u8>>, words: &Words) -> Res<Vec<u8>> {
    let xmp = (!words.is_empty()).then(|| caption::packet(words));
    let (w, h) = (p.w as u32, p.h as u32);
    match o.format.as_str() {
        "png" => {
            let mut out = vec![];
            let mut info = png::Info::with_size(w, h);
            info.color_type = png::ColorType::Rgb;
            info.bit_depth = if o.bits == 16 { png::BitDepth::Sixteen } else { png::BitDepth::Eight };
            let ppm = (o.ppi as f64 / 0.0254).round() as u32;
            info.pixel_dims = Some(png::PixelDimensions { xppu: ppm, yppu: ppm, unit: png::Unit::Meter });
            info.icc_profile = icc.map(Into::into);
            info.exif_metadata = exif.map(|x| x[6..].to_vec().into());
            let bad = |e: png::EncodingError| e.to_string();
            let mut e = png::Encoder::with_info(&mut out, info).map_err(bad)?;
            e.set_compression(png::Compression::Fast);
            if let Some(x) = &xmp { e.add_itxt_chunk("XML:com.adobe.xmp".into(), x.clone()).map_err(bad)?; }
            let mut to = e.write_header().map_err(bad)?;
            if o.bits == 16 { to.write_image_data(&sixteen(p).iter().flat_map(|v| v.to_be_bytes()).collect::<Vec<_>>()) } else { to.write_image_data(&eight(p)) }.map_err(bad)?;
            to.finish().map_err(bad)?;
            Ok(out)
        }
        "tif" => {
            use tiff::{encoder::{colortype::{RGB16, RGB8}, Compression, DeflateLevel, Rational, TiffEncoder}, tags::{ResolutionUnit, Tag}};
            let bad = |e: tiff::TiffError| e.to_string();
            let mut b = Cursor::new(vec![]);
            let zip = if o.zip { Compression::Deflate(DeflateLevel::Balanced) } else { Compression::Uncompressed };
            let mut t = TiffEncoder::new(&mut b).map_err(bad)?.with_compression(zip);
            // thông tin chụp hay dùng: máy, giờ, tác giả, bản quyền
            let had = exif.and_then(|x| exif::parse_exif(&x[6..]).ok()).map(|f| f.0).unwrap_or_default();
            let words: Vec<(u16, String)> = had.iter().filter(|f| f.tag.context() == exif::Context::Tiff && matches!(f.tag.number(), 0x010E | 0x010F | 0x0110 | 0x0131 | 0x0132 | 0x013B | 0x8298)).filter_map(|f| match &f.value {
                exif::Value::Ascii(v) => Some((f.tag.number(), String::from_utf8_lossy(v.first()?).trim_end_matches('\0').to_string())),
                _ => None,
            }).filter(|(_, s)| !s.is_empty()).collect();
            macro_rules! put {
                ($kind:ty, $data:expr) => {{
                    let mut i = t.new_image::<$kind>(w, h).map_err(bad)?;
                    i.resolution(ResolutionUnit::Inch, Rational { n: o.ppi, d: 1 });
                    for (n, s) in &words { i.encoder().write_tag(Tag::from_u16_exhaustive(*n), Raw::<2>([s.as_bytes(), &[0]].concat())).map_err(bad)?; }
                    if let Some(c) = &icc { i.encoder().write_tag(Tag::IccProfile, Raw::<7>(c.clone())).map_err(bad)?; }
                    if let Some(x) = &xmp { i.encoder().write_tag(Tag::from_u16_exhaustive(700), Raw::<7>(x.clone().into_bytes())).map_err(bad)?; }
                    i.write_data(&$data).map_err(bad)?;
                }};
            }
            if o.bits == 16 { put!(RGB16, sixteen(p)) } else { put!(RGB8, eight(p)) }
            Ok(b.into_inner())
        }
        "webp" => { let rgb = eight(p); under(o, |q| Ok(webp_with(webp(&rgb, p.w, p.h, q), p.w, p.h, icc.as_deref(), exif.as_deref(), xmp.as_deref()))) }
        _ => { let rgb = eight(p); under(o, |q| caption::embed(&jpg(&rgb, p.w, p.h, q, o, exif.as_deref(), icc.as_deref())?, words)) }
    }
}

/// Dựng một ảnh thành file theo thiết lập. -> nội dung file, cỡ ảnh
/// Cỡ ảnh xuất ra. Ảnh được AI phục hồi nét sau crop thì to thêm.
pub fn size_of(o: &Out, p: &Photo) -> (usize, usize) {
    let ((w, h), k) = (p.size(), ces_core::smart::enlarge(&p.edit.live()) as f64);
    size(o, (w as f64 * k).round() as usize, (h as f64 * k).round() as usize)
}

pub fn make(p: &Photo, o: &Out) -> Res<(Vec<u8>, usize, usize)> {
    let mut p = p.clone();
    if !o.edit {
        p.edit = Default::default();
    }
    if o.retouch_on && !(o.retouch_keep && p.edit.retouch.on()) {
        p.edit.retouch = LEVELS[o.retouch_level.min(3)].1;
        p.edit.retouch.off = o.retouch_off;
        p.edit.retouch.teeth = if o.retouch_teeth { p.edit.retouch.teeth.max(50.0) } else { 0.0 };
    }
    let ((cw, ch), (w, h)) = (p.size(), size_of(o, &p));
    let (long, most) = (w.max(h), cw.max(ch) as usize);
    let mut a = crew::built(&p, if long < most || p.w == 0 { long } else { 0 }, Some((w, h)))?;
    if p.w > 0 && a.w.max(a.h) < long && long > most {
        a = grow(&a, w, h);
    }
    if o.sharpen_on {
        sharpen(&mut a, o);
    }
    if o.mark_on {
        mark(&mut a, &o.mark);
    }
    let icc = convert(&mut a, &o.space);
    let words = words_for(o, caption::read(Path::new(&p.path), p.raw));
    let b = encode(&a, o, exif_for(o, crew::exif(&p)), icc, &words)?;
    Ok((b, a.w, a.h))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn photo() -> Photo {
        let mut p = Photo { name: "san/DSC_0042.ARW".into(), w: 6000, h: 4000, ..Default::default() };
        (p.info.taken, p.info.camera) = ("2026-12-22 08:25:53".into(), "ILCE-7C".into());
        p
    }

    #[test]
    fn names() {
        let (p, on) = (photo(), |r: &str| Out { rename_on: true, rename: r.into(), custom: "Chung kết".into(), start: 8, ..Default::default() });
        assert_eq!(name(&Out::default(), &p, 0, 1), "DSC_0042.jpg");
        assert_eq!(name(&on("filename_seq"), &p, 4, 100), "DSC_0042-012.jpg");
        assert_eq!(name(&on("custom_n_of"), &p, 0, 3), "Chung kết (8 of 3).jpg");
        assert_eq!(name(&on("date_filename"), &p, 0, 3), "20261222-DSC_0042.jpg");
        assert_eq!(name(&Out { template: "{ngay}_{gio}_{chu}_{so4}_{may}".into(), format: "tif".into(), upper: true, ..on("template") }, &p, 1, 3), "20261222_082553_Chung kết_0009_ILCE-7C.TIF");
        assert_eq!(name(&Out { custom: "a/b:c".into(), ..on("custom") }, &p, 0, 1), "a_b_c.jpg");
    }

    #[test]
    fn sizes() {
        let o = |r: &str| Out { resize_on: true, resize: r.into(), wide: 1200, high: 600, ..Default::default() };
        assert_eq!((size(&o("long"), 6000, 4000), size(&o("short"), 6000, 4000), size(&o("wh"), 6000, 4000)), ((1200, 800), (1800, 1200), (900, 600)));
        assert_eq!((size(&o("pct"), 6000, 4000), size(&o("long"), 600, 400)), ((3000, 2000), (600, 400)));
        assert_eq!(size(&Out { no_enlarge: false, ..o("long") }, 600, 400), (1200, 800));
    }

    /// Ghi ảnh đã làm nét, đã gắn logo để so với bản 1.x: CES_SO=anh.jpg CES_RA=thu_muc cargo test so_voi_ban_1x
    #[test]
    fn so_voi_ban_1x() {
        let (Ok(f), Ok(to)) = (std::env::var("CES_SO"), std::env::var("CES_RA")) else { return };
        let pic = crate::pics::decode(&fs::read(f).unwrap(), 1).unwrap().plane();
        let save = |p: &Plane, n: &str| fs::write(Path::new(&to).join(n), encode(p, &Out { format: "png".into(), bits: 16, ..Default::default() }, None, None, &Words::new()).unwrap()).unwrap();
        for (kind, much) in [("screen", "standard"), ("glossy", "high")] {
            let mut p = pic.clone();
            sharpen(&mut p, &Out { sharpen_for: kind.into(), sharpen: much.into(), ..Default::default() });
            save(&p, &format!("net_{kind}.png"));
        }
        let mut p = pic;
        mark(&mut p, &Mark::default());
        save(&p, "logo.png");
    }

    #[test]
    fn every_format_opens_again() {
        let mut p = Plane::new(300, 200, 3, (0..180_000).map(|i| (i % 300) as f32 / 300.0).collect());
        let before = p.v.clone();
        sharpen(&mut p, &Out::default());
        assert!(p.v.iter().zip(&before).all(|(a, b)| (a - b).abs() < 0.2));
        mark(&mut p, &Mark::default());
        assert!(p.v != before);
        for (f, bits, space) in [("jpg", 8, "srgb"), ("jpg", 8, "adobe"), ("webp", 8, "srgb"), ("png", 8, "p3"), ("png", 16, "srgb"), ("tif", 8, "adobe"), ("tif", 16, "srgb")] {
            let o = Out { format: f.into(), bits, space: space.into(), copyright: "© CES".into(), ..Default::default() };
            let mut q = p.clone();
            let icc = convert(&mut q, space);
            let b = encode(&q, &o, exif_for(&o, None), icc, &Words::from([("caption".to_string(), "Đội vô địch".to_string())])).unwrap();
            let i = if f == "jpg" { crate::pics::decode(&b, 1).unwrap() } else { crate::host::other(&b).unwrap() };
            assert_eq!((i.w, i.h), (300, 200), "{f} {bits}");
            assert!(b.windows(14).any(|w| w == &"Đội vô địch".as_bytes()[..14]), "{f}: có caption");
        }
        let big = Out { limit_on: true, limit_kb: 6, ..Default::default() };
        assert!(encode(&p, &big, None, None, &Words::new()).unwrap().len() <= 6 * 1024);
    }
}
