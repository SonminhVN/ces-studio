//! Logo và chữ gắn lên ảnh xuất: nhiều cái một ảnh, xoay, lặp kín ảnh, hoà màu, logo riêng cho ảnh dọc và nền sáng.
//! Cùng cách tính với autoedit/engine/watermark.py của bản 1.x; khoảng cách tới mép tính theo cạnh ngắn cho cả hai chiều.
use crate::{pics, ship::grow};
use ces_core::plane::Plane;
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, fs, path::{Path, PathBuf}, sync::OnceLock};

pub const LOGO: &[u8] = include_bytes!("../../autoedit/assets/club_logo.png");
pub const MOST: usize = 8; // số logo, chữ trên một ảnh
const BRIGHT: f32 = 0.62; // nền dưới logo sáng hơn mức này thì dùng logo cho nền sáng
const TILES: f32 = 4000.0; // logo quá nhỏ mà lặp kín ảnh lớn: tăng khoảng hở thay vì chạy mãi
const EM: f32 = 160.0; // cỡ chữ dựng gốc trước khi co theo ảnh

#[derive(Clone, PartialEq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Mark {
    pub kind: String, // logo | image | text
    pub image: String,
    pub tall: String,   // logo riêng cho ảnh dọc, rỗng: như image
    pub bright: String, // logo riêng khi chỗ gắn có nền sáng
    pub text: String,
    pub font: String,  // tên phông, rỗng: phông của máy
    pub style: String, // Regular, Bold...
    pub align: String, // left | center | right
    pub color: String,
    pub shadow: f32, // độ đậm của bóng, 0: không bóng
    pub shadow_off: f32,
    pub shadow_soft: f32,
    pub anchor: String, // t m b + l c r | free
    pub at: [f32; 2],   // tâm khi đặt tự do, % ảnh
    pub mode: String,   // own | fit | fill
    pub size: f32,
    pub by: String,   // width | height | long | short: cỡ tính theo cạnh nào
    pub px: bool,     // cỡ và khoảng cách tính bằng điểm ảnh, không phải %
    pub inset: f32,   // cách mép trái phải, % cạnh ngắn
    pub inset_v: f32, // cách mép trên dưới
    pub opacity: f32,
    pub blend: String, // normal | multiply | screen | overlay | soft
    pub angle: f32,    // theo chiều kim đồng hồ
    pub tile: bool,
    pub gap: f32, // khoảng hở khi lặp, % cỡ logo
    pub shift: bool, // hàng so le
    pub more: Vec<Mark>,
}

impl Default for Mark {
    fn default() -> Self {
        let s = |v: &str| v.to_string();
        Mark { kind: s("logo"), image: s(""), tall: s(""), bright: s(""), text: s("© Ban điều hành Thể thao Nhân văn CES"), font: s(""), style: s("Bold"), align: s("center"), color: s("#ffffff"), shadow: 80.0, shadow_off: 10.0, shadow_soft: 20.0,
            anchor: s("tc"), at: [50.0, 50.0], mode: s("own"), size: 17.0, by: s("width"), px: false, inset: 3.0, inset_v: 3.0, opacity: 100.0, blend: s("normal"), angle: 0.0, tile: false, gap: 60.0, shift: true, more: vec![] }
    }
}

/// Bộ có sẵn trong Watermark Editor.
pub fn builtin() -> [(&'static str, Mark); 3] {
    [("Logo CES trên giữa", Mark::default()), ("Logo CES góc dưới phải", Mark { size: 12.0, anchor: "br".into(), inset: 2.5, inset_v: 2.5, ..Default::default() }),
     ("Chữ bản quyền góc dưới phải", Mark { kind: "text".into(), style: "Regular".into(), size: 18.0, anchor: "br".into(), inset: 2.0, inset_v: 2.0, opacity: 85.0, ..Default::default() })]
}

impl Mark {
    /// Cái thứ i trong bộ: 0 là chính nó, còn lại trong more.
    pub fn nth(&self, i: usize) -> &Mark {
        if i == 0 { self } else { self.more.get(i - 1).unwrap_or(self) }
    }
    pub fn nth_mut(&mut self, i: usize) -> &mut Mark {
        if i == 0 || i > self.more.len() { self } else { &mut self.more[i - 1] }
    }
    pub fn count(&self) -> usize {
        1 + self.more.len()
    }
    /// Bỏ cái thứ i. Còn một cái thì giữ.
    pub fn drop_nth(&mut self, i: usize) {
        if self.more.is_empty() { return }
        if i == 0 { let rest = self.more.split_off(1); *self = Mark { more: rest, ..self.more.remove(0) } } else { self.more.remove(i - 1); }
    }
}

// ------------------------------------------------------------ hình của logo: RGBA, màu nhân sẵn với độ trong
fn picture(file: Option<&str>) -> Option<Plane> {
    let own = file.filter(|f| !f.is_empty()).and_then(|f| fs::read(f).ok());
    let i = image::load_from_memory(own.as_deref().unwrap_or(LOGO)).ok()?.to_rgba8();
    let v = i.pixels().flat_map(|p| { let a = p[3] as f32 / 255.0; [p[0] as f32 / 255.0 * a, p[1] as f32 / 255.0 * a, p[2] as f32 / 255.0 * a, a] }).collect();
    Some(Plane::new(i.width() as usize, i.height() as usize, 4, v))
}

fn stamp(m: &Mark, tall: bool, bright: bool) -> Option<Plane> {
    if m.kind == "text" { return write(m) }
    let there = |f: &str| !f.is_empty() && Path::new(f).is_file();
    let file = if bright && there(&m.bright) { &m.bright } else if tall && there(&m.tall) { &m.tall } else if m.kind == "image" { &m.image } else { "" };
    picture(Some(file))
}

fn rgb(c: &str) -> [f32; 3] {
    let v = u32::from_str_radix(c.trim_start_matches('#'), 16).unwrap_or(0xffffff);
    [16, 8, 0].map(|s| (v >> s & 255) as f32 / 255.0)
}

type Fonts = BTreeMap<String, BTreeMap<String, (PathBuf, u32)>>;
/// Phông trên máy: tên -> kiểu -> file. Quét một lần, lần đầu mất chừng một giây.
pub fn fonts() -> &'static Fonts {
    static ALL: OnceLock<Fonts> = OnceLock::new();
    ALL.get_or_init(|| {
        let home = |s: &str| std::env::var_os(if cfg!(windows) { "LOCALAPPDATA" } else { "HOME" }).map(PathBuf::from).unwrap_or_default().join(s);
        let tops: Vec<PathBuf> = if cfg!(windows) { vec![PathBuf::from(std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into())).join("Fonts"), home("Microsoft\\Windows\\Fonts")] }
            else if cfg!(target_os = "macos") { vec!["/System/Library/Fonts".into(), "/Library/Fonts".into(), home("Library/Fonts")] } else { vec!["/usr/share/fonts".into(), "/usr/local/share/fonts".into(), home(".local/share/fonts"), home(".fonts")] };
        fn walk(d: &Path, deep: usize, out: &mut Vec<PathBuf>) {
            for f in fs::read_dir(d).into_iter().flatten().flatten() {
                let p = f.path();
                if p.is_dir() { if deep > 0 { walk(&p, deep - 1, out) } } else if p.extension().is_some_and(|e| ["ttf", "otf", "ttc"].contains(&e.to_string_lossy().to_lowercase().as_str())) { out.push(p) }
            }
        }
        let mut files = vec![];
        tops.iter().for_each(|d| walk(d, 5, &mut files));
        let mut all = Fonts::new();
        for f in files {
            let Ok(d) = fs::read(&f) else { continue };
            for i in 0..ttf_parser::fonts_in_collection(&d).unwrap_or(1).min(16) {
                let Ok(face) = ttf_parser::Face::parse(&d, i) else { continue };
                let name = |id: u16, other: u16| [other, id].iter().find_map(|id| face.names().into_iter().filter(|n| n.name_id == *id).find_map(|n| n.to_string())).unwrap_or_default();
                let (family, style) = (name(1, 16), name(2, 17));
                if !family.is_empty() && !family.starts_with('.') { all.entry(family).or_default().entry(if style.is_empty() { "Regular".into() } else { style }).or_insert((f.clone(), i)); }
            }
        }
        all
    })
}

fn font(m: &Mark) -> Option<ab_glyph::FontVec> {
    let all = fonts();
    let own = [m.font.as_str(), "Segoe UI", "Arial", "Helvetica Neue", "Inter", "Roboto", "DejaVu Sans", "Liberation Sans", "Noto Sans", "FreeSans"].into_iter().filter(|f| !f.is_empty()).find_map(|f| all.get(f)).or_else(|| all.values().next())?;
    let (file, i) = own.get(&m.style).or_else(|| own.get("Regular")).or_else(|| own.get("Book")).or_else(|| own.values().next())?;
    ab_glyph::FontVec::try_from_vec_and_index(fs::read(file).ok()?, *i).ok()
}

/// Chữ, nhiều dòng được, có bóng đổ xuống dưới.
fn write(m: &Mark) -> Option<Plane> {
    use ab_glyph::{Font, PxScale, ScaleFont};
    let text = m.text.trim_end();
    if text.trim().is_empty() { return None }
    let font = font(m)?;
    let f = font.as_scaled(PxScale::from(EM));
    let lay = |line: &str| { let (mut x, mut last, mut out) = (0.0f32, None, vec![]); for c in line.chars().filter(|c| !c.is_control()) { let g = f.scaled_glyph(c); x += last.map_or(0.0, |l| f.kern(l, g.id)); last = Some(g.id); out.push((x, g)); x += f.h_advance(last.unwrap()); } (x, out) };
    let lines: Vec<_> = text.lines().map(lay).collect();
    let (off, soft) = if m.shadow > 0.0 { (m.shadow_off / 100.0 * EM * 0.25, m.shadow_soft / 100.0 * EM * 0.10) } else { (0.0, 0.0) };
    let pad = (off + 3.0 * soft).ceil() + 6.0;
    let (wide, high) = (lines.iter().map(|l| l.0).fold(1.0, f32::max), f.height() + EM * 0.15);
    let (w, h) = ((wide + 2.0 * pad).ceil() as usize, (high * lines.len() as f32 + 2.0 * pad).ceil() as usize);
    let mut ink = Plane::new(w, h, 1, vec![0.0; w * h]);
    for (k, (len, glyphs)) in lines.into_iter().enumerate() {
        let left = pad + match m.align.as_str() { "left" => 0.0, "right" => wide - len, _ => (wide - len) / 2.0 };
        for (x, mut g) in glyphs {
            g.position = ab_glyph::point(left + x, pad + high * k as f32 + f.ascent());
            let Some(o) = font.outline_glyph(g) else { continue };
            let b = o.px_bounds();
            o.draw(|gx, gy, c| {
                let (px, py) = (b.min.x as i32 + gx as i32, b.min.y as i32 + gy as i32);
                if px >= 0 && py >= 0 && (px as usize) < w && (py as usize) < h { let v = &mut ink.v[py as usize * w + px as usize]; *v = v.max(c.min(1.0)); }
            });
        }
    }
    let (shade, down) = (if soft > 0.3 { ink.blur(soft as f64) } else { ink.clone() }, off.round() as usize);
    let c = rgb(&m.color);
    Some(Plane::new(w, h, 4, (0..w * h).flat_map(|i| { let a = ink.v[i]; let s = if i >= w * down { shade.v[i - w * down] * m.shadow / 100.0 } else { 0.0 }; [c[0] * a, c[1] * a, c[2] * a, a + s * (1.0 - a)] }).collect()))
}

// ------------------------------------------------------------ đặt lên ảnh
/// Khung bao của hình w x h sau khi xoay.
fn turned(w: f32, h: f32, angle: f32) -> (f32, f32) {
    if angle % 360.0 == 0.0 { return (w, h) }
    let (s, c) = angle.to_radians().sin_cos();
    (w * c.abs() + h * s.abs(), w * s.abs() + h * c.abs())
}

/// Hệ số phóng của logo. Cỡ tính trước khi xoay, nên kéo thanh xoay thì logo không to nhỏ theo. k: ảnh đang vẽ bằng mấy lần ảnh xuất thật.
fn scale(m: &Mark, w: f32, h: f32, mw: f32, mh: f32, k: f32) -> f32 {
    let (bw, bh) = turned(mw, mh, m.angle);
    match m.mode.as_str() { "fit" => return (w / bw).min(h / bh), "fill" => return (w / bw).max(h / bh), _ => {} }
    let side = match m.by.as_str() { "height" => h, "long" => w.max(h), "short" => w.min(h), _ => w };
    let want = if m.px { m.size * k } else { m.size.max(0.01) / 100.0 * side }.max(1.0);
    let f = want / if m.by == "height" { mh } else { mw };
    f.min(h / mh) // không cao quá ảnh
}

/// Khung (x, y, rộng, cao) của logo trên ảnh w x h.
fn spot(m: &Mark, w: f32, h: f32, mw: f32, mh: f32, k: f32) -> [f32; 4] {
    let f = scale(m, w, h, mw, mh, k);
    let (lw, lh) = turned(mw * f, mh * f, m.angle);
    if m.anchor == "free" { return [m.at[0] / 100.0 * w - lw / 2.0, m.at[1] / 100.0 * h - lh / 2.0, lw, lh] }
    let gap = |v: f32| if m.px { v * k } else { v / 100.0 * w.min(h) };
    let mut c = m.anchor.chars();
    let (v, u) = (c.next().unwrap_or('t'), c.next().unwrap_or('c'));
    [match u { 'l' => gap(m.inset), 'r' => w - lw - gap(m.inset), _ => (w - lw) / 2.0 }, match v { 'b' => h - lh - gap(m.inset_v), 'm' => (h - lh) / 2.0, _ => gap(m.inset_v) }, lw, lh]
}

/// Logo ở đúng cỡ gắn lên ảnh, đã xoay.
fn fitted(s: &Plane, m: &Mark, f: f32, w: usize, h: usize) -> Plane {
    let (sw, sh) = (((s.w as f32 * f).round() as usize).max(1), ((s.h as f32 * f).round() as usize).max(1));
    let turn = m.angle % 360.0 != 0.0;
    let (tw, th) = if turn { (sw, sh) } else { (w, h) };
    let s = if tw <= s.w && th <= s.h { s.area(tw, th) } else { grow(s, tw, th) };
    if !turn { return s }
    let (sin, cos) = m.angle.to_radians().sin_cos();
    let (cx, cy, ox, oy) = (w as f32 / 2.0, h as f32 / 2.0, sw as f32 / 2.0, sh as f32 / 2.0);
    let at = |x: i64, y: i64, c: usize| if x < 0 || y < 0 || x >= sw as i64 || y >= sh as i64 { 0.0 } else { s.v[(y as usize * sw + x as usize) * 4 + c] };
    let v = (0..w * h).flat_map(|i| {
        let (dx, dy) = ((i % w) as f32 + 0.5 - cx, (i / w) as f32 + 0.5 - cy);
        let (x, y) = (dx * cos + dy * sin + ox - 0.5, dy * cos - dx * sin + oy - 0.5);
        let (x0, y0) = (x.floor(), y.floor());
        let (a, b, x0, y0) = (x - x0, y - y0, x0 as i64, y0 as i64);
        std::array::from_fn::<f32, 4, _>(|c| (at(x0, y0, c) * (1.0 - a) + at(x0 + 1, y0, c) * a) * (1.0 - b) + (at(x0, y0 + 1, c) * (1.0 - a) + at(x0 + 1, y0 + 1, c) * a) * b)
    }).collect();
    Plane::new(w, h, 4, v)
}

fn mix(how: &str, b: f32, m: f32) -> f32 {
    match how { "multiply" => b * m, "screen" => 1.0 - (1.0 - b) * (1.0 - m), "overlay" => if b < 0.5 { 2.0 * b * m } else { 1.0 - 2.0 * (1.0 - b) * (1.0 - m) }, "soft" => (1.0 - 2.0 * m) * b * b + 2.0 * m * b, _ => m }
}

fn put(p: &mut Plane, s: &Plane, x: i64, y: i64, m: &Mark) {
    let k = m.opacity / 100.0;
    for j in 0..s.h {
        let Some(py) = usize::try_from(y + j as i64).ok().filter(|v| *v < p.h) else { continue };
        for i in 0..s.w {
            let Some(px) = usize::try_from(x + i as i64).ok().filter(|v| *v < p.w) else { continue };
            let a: &[f32] = &s.v[(j * s.w + i) * 4..][..4];
            if a[3] <= 0.0 { continue }
            let normal = m.blend == "normal" || m.blend.is_empty();
            p.v[(py * p.w + px) * 3..][..3].iter_mut().zip(a).for_each(|(o, c)| *o = *o * (1.0 - a[3] * k) + k * if normal { *c } else { mix(&m.blend, o.clamp(0.0, 1.0), c / a[3]).clamp(0.0, 1.0) * a[3] });
        }
    }
}

fn one(p: &mut Plane, m: &Mark, k: f32) -> Option<[f32; 4]> {
    let (w, h, tall) = (p.w as f32, p.h as f32, p.h > p.w);
    let mut s = stamp(m, tall, false)?;
    let mut b = spot(m, w, h, s.w as f32, s.h as f32, k);
    if m.kind != "text" && !m.bright.is_empty() {
        let part = p.cut((b[0].max(0.0) as usize).min(p.w - 1), (b[1].max(0.0) as usize).min(p.h - 1), ((b[0] + b[2]).max(1.0) as usize).clamp(1, p.w), ((b[1] + b[3]).max(1.0) as usize).clamp(1, p.h));
        let light = part.v.chunks_exact(3).map(|q| q[0].clamp(0.0, 1.0) * 0.299 + q[1].clamp(0.0, 1.0) * 0.587 + q[2].clamp(0.0, 1.0) * 0.114).sum::<f32>() / (part.v.len() / 3).max(1) as f32;
        if light > BRIGHT { s = stamp(m, tall, true)?; b = spot(m, w, h, s.w as f32, s.h as f32, k) }
    }
    let f = scale(m, w, h, s.w as f32, s.h as f32, k);
    let logo = fitted(&s, m, f, (b[2].round() as usize).max(1), (b[3].round() as usize).max(1));
    if !m.tile {
        put(p, &logo, b[0].round() as i64, b[1].round() as i64, m);
        return Some([b[0] / w, b[1] / h, b[2] / w, b[3] / h]);
    }
    // lưới đi qua đúng chỗ của cái đầu tiên
    let g = 1.0 + m.gap.max(0.0) / 100.0;
    let more = ((w / (b[2] * g) + 2.0) * (h / (b[3] * g) + 2.0) / TILES).max(1.0).sqrt();
    let (dx, dy) = (b[2] * g * more, b[3] * g * more);
    for j in (-(b[1] + b[3]) / dy).floor() as i64..=((h - b[1]) / dy).ceil() as i64 {
        let x0 = b[0] + if m.shift && j.rem_euclid(2) == 1 { dx / 2.0 } else { 0.0 };
        for i in (-(x0 + b[2]) / dx).floor() as i64..=((w - x0) / dx).ceil() as i64 { put(p, &logo, (x0 + i as f32 * dx).round() as i64, (b[1] + j as f32 * dy).round() as i64, m) }
    }
    Some([b[0] / w, b[1] / h, b[2] / w, b[3] / h])
}

/// Gắn cả bộ lên ảnh. k: ảnh này bằng mấy lần ảnh xuất thật (ảnh xem thử nhỏ hơn). -> khung từng cái, tính theo phần của ảnh.
pub fn draw(p: &mut Plane, m: &Mark, k: f32) -> Vec<Option<[f32; 4]>> {
    std::iter::once(m).chain(&m.more).take(MOST).map(|m| one(p, m, k)).collect()
}

/// Ảnh xem thử có gắn logo, JPG.
pub fn preview(base: &Plane, m: &Mark, k: f32) -> Option<(Vec<u8>, Vec<Option<[f32; 4]>>)> {
    let mut p = base.clone();
    let boxes = draw(&mut p, m, k);
    Some((pics::encode(&pics::Pic { w: p.w, h: p.h, rgb: p.bytes().v }, 90, None).ok()?, boxes))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn grey(w: usize, h: usize) -> Plane { Plane::new(w, h, 3, vec![0.5; w * h * 3]) }

    #[test]
    fn marks_land_where_asked() {
        let m = Mark { more: vec![Mark { kind: "text".into(), text: "CES\n2026".into(), anchor: "bl".into(), size: 20.0, ..Default::default() }, Mark { anchor: "free".into(), at: [75.0, 50.0], size: 10.0, angle: 45.0, ..Default::default() }], ..Default::default() };
        let mut p = grey(1200, 800);
        let b = draw(&mut p, &m, 1.0);
        let [a, t, f] = [b[0].unwrap(), b[1].unwrap(), b[2].unwrap()];
        assert!((a[2] - 0.17).abs() < 0.002 && (a[0] + a[2] / 2.0 - 0.5).abs() < 0.001 && (a[1] * 800.0 - 24.0).abs() < 1.0, "{a:?}");
        assert!((t[0] * 1200.0 - 24.0).abs() < 1.0 && ((1.0 - t[1] - t[3]) * 800.0 - 24.0).abs() < 1.0, "{t:?}");
        assert!((f[0] + f[2] / 2.0 - 0.75).abs() < 0.001 && f[2] > 0.1, "xoay thì khung bao rộng ra: {f:?}");
        assert!(p.v.iter().any(|v| *v > 0.9) && p.v.iter().any(|v| *v < 0.3));
        // px: ảnh xem thử nhỏ bằng nửa thì logo cũng nhỏ bằng nửa
        let px = Mark { px: true, size: 300.0, ..Default::default() };
        assert!((draw(&mut grey(600, 400), &px, 0.5)[0].unwrap()[2] - draw(&mut grey(1200, 800), &px, 1.0)[0].unwrap()[2]).abs() < 0.01);
    }

    #[test]
    fn tiles_cover_the_photo_and_a_set_can_lose_one() {
        let mut p = grey(900, 600);
        draw(&mut p, &Mark { size: 12.0, tile: true, gap: 20.0, ..Default::default() }, 1.0);
        for (x, y) in [(0, 0), (600, 0), (0, 400), (600, 400), (300, 200)] { assert!(p.cut(x, y, x + 300, y + 200).v.iter().any(|v| (*v - 0.5).abs() > 0.2), "{x} {y}") }
        let mut m = Mark { size: 1.0, more: vec![Mark { size: 2.0, ..Default::default() }, Mark { size: 3.0, ..Default::default() }], ..Default::default() };
        m.drop_nth(0);
        assert_eq!((m.size, m.count(), m.nth(1).size), (2.0, 2, 3.0));
        m.drop_nth(1);
        assert_eq!((m.size, m.count()), (2.0, 1));
        // làm tối: logo trắng không để lại gì
        let (mut a, b) = (grey(200, 100), Mark { kind: "text".into(), text: "TRẮNG".into(), shadow: 0.0, blend: "multiply".into(), size: 80.0, ..Default::default() });
        draw(&mut a, &b, 1.0);
        assert!(a.v.iter().all(|v| (*v - 0.5).abs() < 0.02));
    }
}
