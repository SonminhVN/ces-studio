//! Đọc preset, thiết lập Lightroom (Camera Raw) và đổi sang thiết lập của app. Cùng cách làm với autoedit/engine/lrpreset.py và colorlut.py.
//! Đọc được .xmp, .lrtemplate, .zip chứa các file đó, và khối XMP trong .dng, .jpg, .tif. Chỉ đọc chữ, không chạy gì trong file.
//! App tự viết các thanh kéo nên cùng con số cho kết quả gần giống Lightroom. Phần không có tương đương thì bỏ qua và ghi vào notes.
use ces_core::{local::{Adj, Join, Kind, Mask, Part}, lut::Lut, more::{at, by_name, part_of, Dial, BW, CURVE, PARTS}, photo::Edit};
use roxmltree::{Document, Node};
use std::{collections::{BTreeMap, HashMap}, fs, io::{Cursor, Read, Seek}, path::{Path, PathBuf}};

const CRS: &str = "http://ns.adobe.com/camera-raw-settings/1.0/";
const RDF: &str = "http://www.w3.org/1999/02/22-rdf-syntax-ns#";
const PHOTOS: [&str; 5] = ["dng", "jpg", "jpeg", "tif", "tiff"];
const MAX_TEXT: u64 = 8 << 20; // một file preset
const MAX_PHOTO: u64 = 400 << 20; // một ảnh .dng trong .zip
const MAX_FILES: usize = 5000;
const MAX_MASKS: usize = 32;
const NOTHING: &str = "không có thiết lập màu đọc được";

pub struct Found {
    pub name: String,
    pub folder: String, // nhóm ghi trong preset, "" = không có
    pub edit: Edit,
    pub parts: Vec<&'static str>, // các mục preset có đụng tới
    pub notes: Vec<String>,       // phần không đổi được
    pub crop: Option<[f32; 4]>,   // chỉ khi đọc từ ảnh
    pub applied: bool,            // ảnh đã được xuất kèm chỉnh màu: đọc để làm preset, đừng áp lại lên chính nó
    lut: Option<std::sync::Arc<Lut>>,
    uid: String,                              // file chỉ chứa profile
    look: Option<(String, String, Option<f32>)>, // profile nằm ở file khác: mã, tên, Amount
    photo: bool,
}

impl Found {
    /// Cất bảng màu trước khi dùng edit.
    pub fn keep(&mut self) {
        if let Some(Ok(id)) = self.lut.as_ref().map(|l| l.keep()) { self.edit[Dial::Profile] = id as f32 }
    }
}

// ------------------------------------------------------------ đọc file -> {khoá: giá trị}
#[derive(Clone, Debug)]
enum Val {
    Text(String),
    Num(f64),
    Yes(bool),
    List(Vec<Val>),
    Table(Keys),
}
type Keys = HashMap<String, Val>;

impl Val {
    fn text(&self) -> String {
        match self { Val::Text(s) => s.clone(), Val::Num(v) => v.to_string(), Val::Yes(b) => b.to_string(), _ => String::new() }
    }
    fn num(&self) -> Option<f64> {
        match self { Val::Text(s) => s.trim().parse().ok(), Val::Num(v) => Some(*v), _ => None }.filter(|v: &f64| v.is_finite())
    }
    fn yes(&self) -> bool {
        match self { Val::Yes(b) => *b, Val::Num(v) => *v == 1.0, Val::Text(s) => matches!(s.trim().to_lowercase().as_str(), "true" | "1" | "1.0"), _ => false }
    }
}

fn crs<'a>(n: &Node<'a, '_>) -> Option<&'a str> {
    (n.tag_name().namespace() == Some(CRS)).then(|| n.tag_name().name())
}
fn is(n: &Node, name: &str) -> bool {
    n.has_tag_name((RDF, name))
}
fn attrs(n: &Node) -> Vec<(String, Val)> {
    n.attributes().filter(|a| a.namespace() == Some(CRS)).map(|a| (a.name().to_string(), Val::Text(a.value().to_string()))).collect()
}
fn plain(n: &Node) -> bool {
    !n.children().any(|c| c.is_element())
}
fn words(n: &Node) -> String {
    n.text().unwrap_or("").trim().to_string()
}

/// Chữ trong rdf:Alt, ưu tiên x-default.
fn alt(n: &Node) -> String {
    let all: Vec<Node> = n.descendants().filter(|c| is(c, "li")).collect();
    all.iter().find(|l| l.attribute(("http://www.w3.org/XML/1998/namespace", "lang")) == Some("x-default") && l.text().is_some()).or(all.first()).map_or_else(|| words(n), words)
}

/// Thuộc tính và thẻ con đơn giản của một phần tử, kể cả rdf:Description bọc bên trong.
fn flat(n: &Node) -> Keys {
    let mut o = Keys::new();
    for n in std::iter::once(*n).chain(n.children().filter(|c| is(c, "Description"))) {
        o.extend(attrs(&n));
        o.extend(n.children().filter(plain).filter_map(|c| Some((crs(&c)?.to_string(), Val::Text(words(&c))))));
    }
    o
}

const MASKS: [&str; 4] = ["MaskGroupBasedCorrections", "GradientBasedCorrections", "CircularGradientBasedCorrections", "PaintBasedCorrections"];

fn xmp(raw: &[u8]) -> Option<Keys> {
    let t = String::from_utf8_lossy(raw);
    let t = match (t.find("<x:xmpmeta"), t.rfind("</x:xmpmeta>")) { (Some(a), Some(b)) if a < b => &t[a..b + 12], _ => t.trim_matches(['\0', ' ', '\r', '\n', '\t', '\u{feff}']) };
    let doc = Document::parse(t).ok()?; // khai báo DTD, ENTITY bị từ chối sẵn
    let rdf = doc.descendants().find(|n| is(n, "RDF"))?;
    let mut o = Keys::new();
    for d in rdf.children().filter(|n| is(n, "Description")) {
        o.extend(attrs(&d));
        for e in d.children() {
            let Some(k) = crs(&e) else { continue };
            let v = if k.starts_with("ToneCurve") && e.children().any(|c| is(&c, "Seq")) {
                Val::List(e.descendants().filter(|c| is(c, "li")).flat_map(|l| l.text().unwrap_or("").split(',').map(|v| Val::Text(v.into())).collect::<Vec<_>>()).collect())
            } else if k == "Look" {
                let mut look = Keys::new();
                for n in std::iter::once(e).chain(e.descendants().filter(|c| is(c, "Description"))) {
                    for (q, v) in attrs(&n) { look.entry(q).or_insert(v); }
                    for c in n.children() {
                        if let Some(q) = crs(&c).filter(|q| matches!(*q, "Name" | "Amount" | "UUID") || q.starts_with("RGBTable") || q.starts_with("Table_")) { look.entry(q.into()).or_insert_with(|| Val::Text(alt(&c))); }
                    }
                }
                Val::Table(look)
            } else if matches!(k, "Name" | "Group" | "ShortName" | "SortName") {
                let s = alt(&e);
                if s.is_empty() { continue }
                Val::Text(s)
            } else if plain(&e) {
                Val::Text(words(&e))
            } else if MASKS.contains(&k) {
                Val::List(e.children().filter(|c| is(c, "Seq")).flat_map(|s| s.children().filter(|c| is(c, "li")).collect::<Vec<_>>()).map(|li| {
                    let mut c = flat(&li);
                    c.insert("CorrectionMasks".into(), Val::List(li.descendants().filter(|b| crs(b) == Some("CorrectionMasks")).flat_map(|b| b.descendants().filter(|m| is(m, "li")).collect::<Vec<_>>()).map(|m| Val::Table(flat(&m))).collect()));
                    Val::Table(c)
                }).collect())
            } else {
                Val::Yes(true) // khối phức tạp khác: chỉ cần biết là có
            };
            o.insert(k.into(), v);
        }
    }
    (!o.is_empty()).then_some(o)
}

/// Bảng `s = { ... }` của .lrtemplate. Chỉ đọc giá trị.
fn lua(t: &str) -> Option<Val> {
    enum Tok { Str(String), Sym(char), Word(String) }
    let c: Vec<char> = t.chars().collect();
    let (mut i, mut toks) = (0, vec![]);
    while i < c.len() {
        match c[i] {
            q if q.is_whitespace() => i += 1,
            '-' if c.get(i + 1) == Some(&'-') => while i < c.len() && c[i] != '\n' { i += 1 },
            '"' => {
                let mut s = String::new();
                i += 1;
                while i < c.len() && c[i] != '"' {
                    if c[i] == '\\' && i + 1 < c.len() { i += 1; s.push(match c[i] { 'n' => '\n', 't' => '\t', x => x }) } else { s.push(c[i]) }
                    i += 1;
                }
                i += 1;
                toks.push(Tok::Str(s));
            }
            q @ ('{' | '}' | '=' | ',' | ';' | '[' | ']') => { toks.push(Tok::Sym(q)); i += 1 }
            _ => {
                let from = i;
                while i < c.len() && !c[i].is_whitespace() && !"{}=,;[]\"".contains(c[i]) { i += 1 }
                toks.push(Tok::Word(c[from..i].iter().collect()));
            }
        }
    }
    fn atom(t: &Tok) -> Option<Val> {
        Some(match t { Tok::Str(s) => Val::Text(s.clone()), Tok::Word(w) => match w.as_str() { "true" => Val::Yes(true), "false" => Val::Yes(false), w => w.parse().map_or_else(|_| Val::Text(w.into()), Val::Num) }, Tok::Sym(_) => return None })
    }
    fn table(t: &[Tok], i: &mut usize, deep: usize) -> Option<Val> {
        if deep > 30 { return None }
        let sym = |i: usize, c: char| matches!(t.get(i), Some(Tok::Sym(q)) if *q == c);
        *i += 1;
        let (mut d, mut arr) = (Keys::new(), vec![]);
        while !sym(*i, '}') {
            if sym(*i, ',') || sym(*i, ';') { *i += 1; continue }
            let mut key = None;
            if sym(*i, '[') && sym(*i + 2, ']') { key = Some(atom(t.get(*i + 1)?)?.text()); *i += 4 } else if sym(*i + 1, '=') { key = Some(atom(t.get(*i)?)?.text()); *i += 2 }
            let v = if sym(*i, '{') { table(t, i, deep + 1)? } else { let v = atom(t.get(*i)?)?; *i += 1; v };
            match key { Some(k) => { d.insert(k, v); } None => arr.push(v) }
        }
        *i += 1;
        Some(if !arr.is_empty() && d.is_empty() { Val::List(arr) } else { Val::Table(d) })
    }
    let mut at = toks.iter().position(|t| matches!(t, Tok::Sym('{')))?;
    table(&toks, &mut at, 0)
}

fn template(raw: &[u8]) -> Option<Keys> {
    let Val::Table(t) = lua(String::from_utf8_lossy(raw).trim_start_matches('\u{feff}'))? else { return None };
    let Some(Val::Table(v)) = t.get("value") else { return None };
    let Some(Val::Table(s)) = v.get("settings") else { return None };
    if s.is_empty() { return None }
    let name = t.get("title").or(t.get("internalName")).map(Val::text).unwrap_or_default();
    // tên dịch theo ngôn ngữ của Lightroom: $$$/AgDevelop/...=Tên
    let name = if name.starts_with("$$$/") { name.split_once('=').map_or(name.clone(), |n| n.1.to_string()) } else { name };
    let mut s = s.clone();
    s.insert("Name".into(), Val::Text(name));
    Some(s)
}

// ------------------------------------------------------------ đổi sang thiết lập của app
/// Tên trong file Lightroom = tên của app, xem more::by_name.
const PAIRS: &str = "Exposure2012=exposure Contrast2012=contrast Highlights2012=highlights Shadows2012=shadows Whites2012=whites Blacks2012=blacks Texture=texture \
    Clarity2012=clarity Dehaze=dehaze Vibrance=vibrance Saturation=saturation IncrementalTemperature=temp IncrementalTint=tint \
    ParametricHighlights=pc_highlights ParametricLights=pc_lights ParametricDarks=pc_darks ParametricShadows=pc_shadows ParametricShadowSplit=pc_split1 \
    ParametricMidtoneSplit=pc_split2 ParametricHighlightSplit=pc_split3 Sharpness=sharp_amount SharpenRadius=sharp_radius SharpenDetail=sharp_detail \
    SharpenEdgeMasking=sharp_masking LuminanceSmoothing=nr_lum LuminanceNoiseReductionDetail=nr_lum_detail LuminanceNoiseReductionContrast=nr_lum_contrast \
    ColorNoiseReduction=nr_color ColorNoiseReductionDetail=nr_color_detail ColorNoiseReductionSmoothness=nr_color_smooth \
    LensManualDistortionAmount=lens_distort VignetteAmount=lens_vig VignetteMidpoint=lens_vig_mid DefringePurpleAmount=defringe_purple DefringeGreenAmount=defringe_green \
    PerspectiveVertical=tr_vertical PerspectiveHorizontal=tr_horizontal PerspectiveRotate=rotate PerspectiveAspect=tr_aspect PerspectiveScale=tr_scale \
    PerspectiveX=tr_x PerspectiveY=tr_y PostCropVignetteAmount=vig_amount PostCropVignetteMidpoint=vig_mid PostCropVignetteRoundness=vig_round \
    PostCropVignetteFeather=vig_feather PostCropVignetteHighlightContrast=vig_highlights GrainAmount=grain_amount GrainSize=grain_size GrainFrequency=grain_rough \
    GrainRoughness=grain_rough ShadowTint=cal_shadow_tint ColorGradeBlending=cg_blend SplitToningBalance=cg_balance ColorGradeBalance=cg_balance \
    RedHue=cal_red_h RedSaturation=cal_red_s GreenHue=cal_green_h GreenSaturation=cal_green_s BlueHue=cal_blue_h BlueSaturation=cal_blue_s";
const LOOKS: [&str; 5] = ["vivid", "landscape", "portrait", "neutral", "flat"]; // số của profile là vị trí + 1
const PLAIN: [&str; 6] = ["color", "standard", "embedded", "default color", "adobe color", "adobe standard"];

/// Khoảng cho phép của một thanh trong preset.
fn room(k: &str) -> (f64, f64) {
    match k {
        "exposure" => (-5.0, 5.0), "sharp_amount" => (0.0, 150.0), "sharp_radius" => (0.5, 3.0), "rotate" => (-45.0, 45.0), "tr_scale" => (50.0, 150.0), "defringe_purple" | "defringe_green" => (0.0, 20.0),
        "vig_mid" | "vig_feather" | "vig_highlights" | "lens_vig_mid" | "cg_blend" => (0.0, 100.0),
        k if ["sharp_", "nr_", "grain_", "pc_split"].iter().any(|p| k.starts_with(p)) => (0.0, 100.0),
        _ => (-100.0, 100.0),
    }
}

/// Hue của vòng màu (0 đỏ, 60 vàng, 240 xanh dương) -> góc a, b của Lab mà Color Grading của app dùng.
fn lab_hue(h: f64) -> f32 {
    let f = |n: f64| { let k = (n + h.rem_euclid(360.0) / 60.0) % 6.0; (0.75 - 0.75 * 0.5 * k.min(4.0 - k).clamp(0.0, 1.0)) as f32 };
    let c = ces_core::plane::lab([f(5.0), f(3.0), f(1.0)]);
    let v = c[2].atan2(c[1]).to_degrees().rem_euclid(360.0);
    (v * 10.0).round() / 10.0
}

fn curve(v: Option<&Val>) -> Option<Vec<[f32; 2]>> {
    let Some(Val::List(v)) = v else { return None };
    let n: Vec<f32> = v.iter().map(|x| x.num().map(|v| v.clamp(0.0, 255.0) as f32)).collect::<Option<_>>()?;
    (n.len() >= 4 && n.len() % 2 == 0).then(|| n.chunks_exact(2).take(32).map(|p| [p[0], p[1]]).collect())
}

/// Một hình của mask Lightroom. None: app không có loại tương đương.
fn shape(m: &Keys) -> Option<Part> {
    let n = |k: &str| m.get(k).and_then(Val::num);
    let text = |k: &str| m.get(k).map(Val::text).unwrap_or_default();
    let r4 = |v: f64| ((v * 1e4).round() / 1e4) as f32;
    match text("What").as_str() {
        "Mask/Gradient" => {
            let mut p = Part::new(Kind::Linear);
            p.q[..4].copy_from_slice(&[r4(n("FullX")?), r4(n("FullY")?), r4(n("ZeroX")?), r4(n("ZeroY")?)]);
            Some(p)
        }
        "Mask/CircularGradient" => {
            let (t, l, b, r) = (n("Top")?, n("Left")?, n("Bottom")?, n("Right")?);
            if b <= t || r <= l { return None }
            let mut p = Part::new(Kind::Radial);
            p.q = [r4((l + r) / 2.0), r4((t + b) / 2.0), r4((r - l) / 2.0), r4((b - t) / 2.0), ((n("Angle").unwrap_or(0.0) * 10.0).round() / 10.0) as f32, n("Feather").unwrap_or(50.0).clamp(0.0, 100.0) as f32];
            p.invert = !m.get("Flipped").is_some_and(Val::yes); // Flipped: tác dụng bên trong hình
            Some(p)
        }
        "Mask/Image" => match (text("MaskSubType").as_str(), text("MaskSubCategoryID").as_str()) { ("0", "22") => Some(Kind::Back), ("1", _) => Some(Kind::Subject), ("2", _) => Some(Kind::Sky), _ => None }.map(Part::new),
        _ => None,
    }
}

/// Các mask trong khối thiết lập, và số mask không đổi được.
fn masks(c: &Keys) -> (Vec<Mask>, usize) {
    const LOCAL: [(&str, Adj); 14] = [("Exposure2012", Adj::Exposure), ("Contrast2012", Adj::Contrast), ("Highlights2012", Adj::Highlights), ("Shadows2012", Adj::Shadows), ("Whites2012", Adj::Whites), ("Blacks2012", Adj::Blacks), ("Temperature", Adj::Temp), ("Tint", Adj::Tint), ("Saturation", Adj::Saturation), ("Texture", Adj::Texture), ("Clarity2012", Adj::Clarity), ("Dehaze", Adj::Dehaze), ("Sharpness", Adj::Sharpness), ("LuminanceNoise", Adj::Noise)];
    let (mut out, mut lost): (Vec<Mask>, usize) = (vec![], 0);
    for g in MASKS.iter().filter_map(|k| match c.get(*k) { Some(Val::List(l)) => Some(l), _ => None }).flatten() {
        let Val::Table(g) = g else { continue };
        if g.get("CorrectionActive").is_some_and(|v| v.text().to_lowercase() == "false") { continue } // đang tắt trong Lightroom
        let mut m = Mask::new(String::new(), Part::new(Kind::Linear));
        for (k, a) in LOCAL {
            if let Some(v) = g.get(&format!("Local{k}")).and_then(Val::num) {
                let top = if a == Adj::Exposure { 4.0 } else { 100.0 }; // file ghi -1..1
                m.adj[a as usize] = (((v * top).clamp(if a == Adj::Noise { 0.0 } else { -top }, top) * 100.0).round() / 100.0) as f32;
            }
        }
        if m.adj.iter().all(|v| *v == 0.0) { continue }
        let shapes = match g.get("CorrectionMasks") { Some(Val::List(l)) => l.as_slice(), _ => &[] };
        m.parts.clear();
        for s in shapes {
            let Val::Table(s) = s else { continue };
            let Some(mut p) = shape(s) else { continue };
            p.invert ^= s.get("MaskInverted").is_some_and(Val::yes);
            if s.get("MaskBlendMode").and_then(Val::num) == Some(1.0) && !m.parts.is_empty() { p.join = Join::Cross }
            m.parts.push(p);
        }
        if m.parts.is_empty() || m.parts.len() < shapes.len() { lost += 1; continue } // thiếu một hình là vùng chọn sai hẳn: bỏ cả mask
        let name = g.get("CorrectionName").map(Val::text).filter(|n| !n.is_empty()).unwrap_or_else(|| format!("Mask {}", out.len() + 1));
        m.name = name.chars().take(40).collect();
        m.amount = g.get("CorrectionAmount").and_then(Val::num).map_or(100.0, |a| (a.clamp(0.0, 1.0) * 1000.0).round() as f32 / 10.0);
        out.push(m);
    }
    out.truncate(MAX_MASKS);
    (out, lost)
}

/// Bảng màu của profile: chữ mã 85 ký tự -> zlib -> bảng lệch so với bảng đồng nhất.
fn table(c: &Keys, name: &str) -> Option<Lut> {
    const CODE: &[u8] = b"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-:+=^!/*?`'|()[]{}@%$#";
    let text = c.get(&format!("Table_{}", c.get("RGBTable")?.text())).map(Val::text)?;
    let v: Vec<u64> = text.bytes().map(|b| CODE.iter().position(|c| *c == b).map(|i| i as u64)).collect::<Option<_>>()?;
    let raw: Vec<u8> = v.chunks(5).flat_map(|c| (c.iter().rev().fold(0u64, |s, d| s * 85 + d) as u32).to_le_bytes()).collect();
    let size = u32::from_le_bytes(raw.get(..4)?.try_into().ok()?) as usize;
    let mut b = vec![];
    let _ = flate2::read::ZlibDecoder::new(&raw[4..]).take(1 << 20).read_to_end(&mut b); // đuôi có thể thừa vài byte lấp chỗ
    let int = |i: usize| b.get(i..i + 4).map(|q| u32::from_le_bytes(q.try_into().unwrap()));
    let (kind, dims, n) = (int(0)?, int(8)?, int(12)? as usize);
    if b.len() < size || kind != 1 || !(dims == 3 && (2..=32).contains(&n) || dims == 1 && (2..=4096).contains(&n)) { return None }
    let count = 3 * n.pow(dims);
    let (prim, gam) = (int(16 + 2 * count)? as usize, int(20 + 2 * count)? as usize);
    let real = |i: usize| b.get(i..i + 8).map(|q| f64::from_le_bytes(q.try_into().unwrap()));
    let (lo, hi) = (real(28 + 2 * count)?, real(36 + 2 * count)?);
    let step = |i: usize| ((i * 65535 + (n >> 1)) / (n - 1)) as u16;
    // cộng quay vòng đúng như cách bảng được ghi
    let at = |i: usize, same: u16| u16::from_le_bytes([b[16 + 2 * i], b[17 + 2 * i]]).wrapping_add(same);
    let mut l = Lut { n: if dims == 3 { n } else { 33 }, t: vec![], lo: 0.0, hi: 2.0, name: name.into() };
    l.t = if dims == 3 {
        (0..n * n * n).flat_map(|i| [i / n / n, i / n % n, i % n].into_iter().enumerate().map(move |(c, k)| (i * 3 + c, k))).map(|(i, k)| at(i, step(k))).collect()
    } else {
        // ba đường cong riêng cho R, G, B
        let line = |c: usize, q: usize| { let x = q as f64 / 32.0 * (n - 1) as f64; let i = (x as usize).min(n - 2); let v = |i: usize| at(i * 3 + c, step(i)) as f64; (v(i) + (v(i + 1) - v(i)) * (x - i as f64)).round() as u16 };
        (0..33 * 33 * 33).flat_map(|i| [i / 1089, i / 33 % 33, i % 33].into_iter().enumerate()).map(|(c, q)| line(c, q)).collect()
    };
    if prim > 0 || gam != 1 { l = to_srgb(l, prim, gam)? }
    if lo.is_finite() && hi.is_finite() { (l.lo, l.hi) = (lo.clamp(0.0, 1.0) as f32, hi.clamp(1.0, 2.0) as f32) }
    Some(l)
}

type M3 = [[f64; 3]; 3];
fn mul(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| (0..3).map(|k| a[i][k] * b[k][j]).sum()))
}
fn on(m: &M3, v: [f64; 3]) -> [f64; 3] {
    std::array::from_fn(|i| (0..3).map(|k| m[i][k] * v[k]).sum())
}
fn inverse(m: &M3) -> M3 {
    let c = |i: usize, j: usize| { let (a, b, p, q) = ((i + 1) % 3, (i + 2) % 3, (j + 1) % 3, (j + 2) % 3); m[a][p] * m[b][q] - m[a][q] * m[b][p] };
    let d: f64 = (0..3).map(|j| m[0][j] * c(0, j)).sum();
    std::array::from_fn(|i| std::array::from_fn(|j| c(j, i) / d))
}

/// RGB tuyến tính của không gian màu số k -> XYZ (D65).
fn space(k: usize) -> Option<M3> {
    const D65: [f64; 3] = [0.95047, 1.0, 1.08883];
    const D50: [f64; 3] = [0.96422, 1.0, 0.82521];
    let xy = *[[(0.64, 0.33), (0.30, 0.60), (0.15, 0.06)], [(0.64, 0.33), (0.21, 0.71), (0.15, 0.06)], [(0.7347, 0.2653), (0.1596, 0.8404), (0.0366, 0.0001)], [(0.68, 0.32), (0.265, 0.69), (0.15, 0.06)], [(0.708, 0.292), (0.170, 0.797), (0.131, 0.046)]].get(k)?;
    let white = if k == 2 { D50 } else { D65 };
    let m: M3 = std::array::from_fn(|i| std::array::from_fn(|j| { let (x, y) = xy[j]; [x / y, 1.0, (1.0 - x - y) / y][i] }));
    let s = on(&inverse(&m), white);
    let m: M3 = std::array::from_fn(|i| std::array::from_fn(|j| m[i][j] * s[j]));
    if k != 2 { return Some(m) }
    const B: M3 = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]]; // Bradford
    let (a, b) = (on(&B, D65), on(&B, D50));
    let scale: M3 = std::array::from_fn(|i| std::array::from_fn(|j| if i == j { a[i] / b[i] } else { 0.0 }));
    Some(mul(&mul(&inverse(&B), &mul(&scale, &B)), &m))
}

/// Bảng đo ở không gian màu khác -> bảng 33 nấc tương đương ở sRGB.
fn to_srgb(l: Lut, prim: usize, gam: usize) -> Option<Lut> {
    let g = *[1.0, 0.0, 1.8, 2.2, 2.4].get(gam)?; // 0: đường cong sRGB
    let (lin, s) = (|v: f64| if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }, |v: f64| if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 });
    let (enc, dec) = (|v: f64| if g == 0.0 { s(v) } else { v.powf(1.0 / g) }, |v: f64| if g == 0.0 { lin(v) } else { v.powf(g) });
    let m = mul(&inverse(&space(prim)?), &space(0)?);
    let back = inverse(&m);
    let t = (0..33 * 33 * 33).flat_map(|i| {
        let x = on(&m, [i / 1089, i / 33 % 33, i % 33].map(|k| lin(k as f64 / 32.0))).map(|v| enc(v.clamp(0.0, 1.0)) as f32);
        on(&back, l.at(x).map(|v| dec(v.clamp(0.0, 1.0) as f64))).map(|v| (s(v.clamp(0.0, 1.0)) * 65535.0 + 0.5) as u16)
    }).collect();
    Some(Lut { n: 33, t, ..l })
}

fn convert(c: &Keys) -> (Edit, Vec<&'static str>, Vec<String>, Option<Lut>) {
    let n = |k: &str| c.get(k).and_then(Val::num);
    let yes = |k: &str| c.get(k).is_some_and(Val::yes);
    let mut vals: BTreeMap<usize, f32> = BTreeMap::new(); // số thứ tự thanh -> số
    let mut notes: Vec<String> = vec![];
    let id = |k: &str| by_name(k).unwrap_or_else(|| unreachable!("{k}"));
    // preset trước Lightroom 4: thanh kéo khác tên, khác gốc
    if !c.keys().any(|k| k.ends_with("2012") && !k.starts_with("ToneCurve")) && ["Exposure", "Contrast", "Brightness", "HighlightRecovery", "FillLight", "Shadows", "Clarity"].iter().any(|k| n(k).is_some()) {
        let raw = n("Brightness").unwrap_or(0.0) >= 25.0; // gốc của ảnh RAW: Brightness 50, Contrast 25, Blacks 5
        if n("Exposure").is_some() || n("Brightness").is_some() { vals.insert(2, (n("Exposure").unwrap_or(0.0) + (n("Brightness").unwrap_or(0.0) - if raw { 50.0 } else { 0.0 }) / 100.0) as f32); }
        for (old, new, base, k) in [("Contrast", 3, if raw { 25.0 } else { 0.0 }, 1.0), ("HighlightRecovery", 4, 0.0, -1.0), ("FillLight", 5, 0.0, 1.0), ("Shadows", 7, if raw { 5.0 } else { 0.0 }, -1.0), ("Clarity", 9, 0.0, 1.0)] {
            if let Some(v) = n(old) { vals.insert(new, ((v - base) * k) as f32); }
        }
        notes.push("preset đời cũ (trước Lightroom 4), đổi gần đúng".into());
    }
    let mut put = |name: &str, key: &str| if let Some(v) = n(name) { let (lo, hi) = room(key); vals.insert(id(key), v.clamp(lo, hi) as f32); };
    PAIRS.split_whitespace().filter_map(|p| p.split_once('=')).for_each(|(a, b)| put(a, b));
    for (big, small) in [("Red", "red"), ("Orange", "orange"), ("Yellow", "yellow"), ("Green", "green"), ("Aqua", "aqua"), ("Blue", "blue"), ("Purple", "purple"), ("Magenta", "magenta")] {
        for (a, b) in [("HueAdjustment", "hue_"), ("SaturationAdjustment", "sat_"), ("LuminanceAdjustment", "lum_"), ("GrayMixer", "bw_")] { put(&format!("{a}{big}"), &format!("{b}{small}")) }
    }
    // Color Grading; bản cũ gọi là Split Toning
    for (zone, new, old) in [("shadow", "Shadow", "SplitToningShadow"), ("mid", "Midtone", ""), ("high", "Highlight", "SplitToningHighlight"), ("global", "Global", "")] {
        for (part, tail, before) in [("h", "Hue", "Hue"), ("s", "Sat", "Saturation"), ("l", "Lum", "")] {
            let v = n(&format!("ColorGrade{new}{tail}")).or_else(|| if old.is_empty() || before.is_empty() { None } else { n(&format!("{old}{before}")) });
            if let Some(v) = v { vals.insert(id(&format!("cg_{zone}_{part}")), match part { "h" => lab_hue(v), "s" => v.clamp(0.0, 100.0) as f32, _ => v.clamp(-100.0, 100.0) as f32 }); }
        }
        if vals.get(&id(&format!("cg_{zone}_s"))).is_none_or(|v| *v == 0.0) { vals.remove(&id(&format!("cg_{zone}_h"))); } // chưa có màu: hue không có ý nghĩa
    }
    if let Some(v) = vals.get_mut(&at(Dial::Rotate)) { *v = (*v * 100.0).round() / 100.0 }
    let mut e = Edit::default();
    let mut lines = vec![];
    for (i, k) in ["ToneCurvePV2012", "ToneCurvePV2012Red", "ToneCurvePV2012Green", "ToneCurvePV2012Blue"].iter().enumerate() {
        if let Some(p) = curve(c.get(*k).or_else(|| if i == 0 { c.get("ToneCurve") } else { None })) {
            e.curves[i] = if p.iter().all(|p| (p[0] - p[1]).abs() < 0.5) { vec![] } else { p };
            lines.push(CURVE + i);
        }
    }
    if c.contains_key("AutoLateralCA") { vals.insert(at(Dial::FixCa), yes("AutoLateralCA") as u8 as f32); }
    if c.contains_key("PostCropVignetteStyle") { vals.insert(at(Dial::VigStyle), match n("PostCropVignetteStyle").unwrap_or(1.0) as i32 { 2 => 2.0, 3 => 1.0, _ => 0.0 }); }

    let none = Keys::new();
    let look = match c.get("Look") { Some(Val::Table(t)) => t, _ => &none };
    let name = |t: &Keys, k: &str| t.get(k).map(Val::text).filter(|s| !s.is_empty());
    let lname = name(look, "Name").or_else(|| name(c, "CameraProfile")).unwrap_or_default();
    let low = lname.trim().to_lowercase();
    let base = low.strip_prefix("adobe ").or(low.strip_prefix("camera ")).unwrap_or(&low).trim().to_string();
    let mono = yes("ConvertToGrayscale") || name(c, "Treatment").is_some_and(|t| t.to_lowercase().starts_with("mono")) || base == "monochrome";
    if mono || c.contains_key("Treatment") || c.contains_key("ConvertToGrayscale") { vals.insert(BW, mono as u8 as f32); }
    let lut = table(look, &lname).or_else(|| table(c, &name(c, "Name").unwrap_or("LUT".into())));
    let known = LOOKS.iter().position(|l| *l == base);
    if lut.is_some() || known.is_some() {
        vals.insert(at(Dial::Profile), lut.as_ref().map_or_else(|| known.unwrap() as f32 + 1.0, |l| l.id() as f32));
        vals.insert(at(Dial::ProfileAmount), look.get("Amount").and_then(Val::num).map_or(100.0, |a| (a * 100.0).clamp(0.0, 200.0) as f32));
    } else if look.contains_key("Name") && !PLAIN.contains(&base.as_str()) && base != "monochrome" {
        notes.push(missing(&lname));
    }
    if c.contains_key("LookTable") || c.contains_key("RGBTable") && lut.is_none() { notes.push("bảng màu trong profile".into()) }
    if n("Temperature").is_some() && !vals.contains_key(&0) { notes.push("nhiệt độ màu Kelvin (chỉ dùng cho RAW)".into()) }
    let (got, lost) = masks(c);
    let has = |k: &str| matches!(c.get(k), Some(Val::Yes(true)));
    if lost > 0 || MASKS.iter().any(|k| has(k)) { notes.push("mask vẽ tay / mask AI không có loại tương đương".into()) }
    if has("PointColors") { notes.push("Point Color".into()) }
    if yes("AutoTone") || yes("AutoExposure") { notes.push("Auto Tone (bấm Auto trong app)".into()) }
    if n("PerspectiveUpright").unwrap_or(0.0) > 0.0 { notes.push("Upright (chọn lại ở panel Transform)".into()) }
    // toàn số 0: đừng đụng tới góc xoay của ảnh
    let turn = |i: usize| (at(Dial::Vertical)..=at(Dial::ShiftY)).contains(&i);
    if !vals.iter().any(|(i, v)| turn(*i) && *i != at(Dial::Scale) && *v != 0.0) { vals.retain(|i, _| !turn(*i)) }
    let mut parts: Vec<&'static str> = PARTS.iter().map(|p| p.0).filter(|p| vals.keys().chain(&lines).any(|i| part_of(*i).is_some_and(|q| q.0 == *p))).collect();
    if !got.is_empty() { parts.push("masks"); e.local.masks = got }
    vals.iter().for_each(|(i, v)| e.set(*i, *v));
    (e, parts, notes, lut)
}

fn missing(name: &str) -> String {
    format!("profile “{name}” (không kèm bảng màu trong file)")
}

// ------------------------------------------------------------ tìm preset trong file
fn found(c: Option<Keys>, name: &str, folder: &str) -> Option<Found> {
    let c = c?;
    let (mut edit, parts, mut notes, lut) = convert(&c);
    if parts.is_empty() { return None }
    let text = |k: &str| c.get(k).map(|v| v.text().trim().to_string()).filter(|s| !s.is_empty());
    let mut crop = None;
    if c.get("HasCrop").is_some_and(Val::yes) {
        if let [Some(t), Some(l), Some(b), Some(r)] = ["Top", "Left", "Bottom", "Right"].map(|k| c.get(&format!("Crop{k}")).and_then(Val::num)) {
            if 0.0 <= l && l < r && r <= 1.0001 && 0.0 <= t && t < b && b <= 1.0001 {
                if c.get("CropAngle").and_then(Val::num).unwrap_or(0.0).abs() < 0.01 { crop = Some([l, t, (1.0 - l).min(r - l), (1.0 - t).min(b - t)].map(|v| v as f32)) } else { notes.push("crop có xoay nghiêng".into()) }
            }
        }
    }
    let look = match c.get("Look") { Some(Val::Table(t)) if lut.is_none() => t.get("UUID").map(|u| (u.text(), t.get("Name").map(Val::text).unwrap_or_default(), t.get("Amount").and_then(Val::num).map(|v| v as f32))), _ => None };
    let uid = if lut.is_some() && text("PresetType").as_deref() == Some("Look") { text("UUID").unwrap_or_default() } else { String::new() };
    edit.set_crop(None);
    Some(Found { name: text("Name").unwrap_or(name.into()), folder: text("Group").unwrap_or(folder.into()), edit, parts, notes, crop, applied: c.get("AlreadyApplied").is_some_and(Val::yes), lut: lut.map(Into::into), uid, look, photo: false })
}

/// Khối XMP có thiết lập Camera Raw trong một file ảnh.
fn embedded(d: &[u8]) -> Option<Keys> {
    let find = |from: usize, what: &[u8]| d[from..].windows(what.len()).position(|w| w == what).map(|i| i + from);
    let mut i = 0;
    while let Some(a) = find(i, b"<x:xmpmeta") {
        let b = find(a, b"</x:xmpmeta>")? + 12;
        let raw = &d[a..b];
        if (raw.len() as u64) < MAX_TEXT && raw.windows(19).any(|w| w == b"camera-raw-settings") {
            if let Some(c) = xmp(raw) { return Some(c) }
        }
        i = b;
    }
    None
}

fn ext(p: &Path) -> String {
    p.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default()
}
fn stem(p: &Path) -> String {
    p.file_stem().unwrap_or_default().to_string_lossy().to_string()
}
fn read(ext: &str, d: &[u8]) -> Option<Keys> {
    match ext { "lrtemplate" => template(d), "xmp" => xmp(d), _ => embedded(d) }
}
fn file(p: &Path) -> std::io::Result<Option<Keys>> {
    let e = ext(p);
    if fs::metadata(p)?.len() > if PHOTOS.contains(&e.as_str()) { MAX_PHOTO } else { MAX_TEXT } { return Ok(None) }
    Ok(read(&e, &fs::read(p)?))
}

type Bad = Vec<(String, &'static str)>;

/// Tìm preset trong file zip, kể cả zip lồng nhau, có giới hạn độ sâu và số file.
fn unzip(src: impl Read + Seek, label: &str, out: &mut Vec<Found>, bad: &mut Bad, deep: usize) -> Result<(), zip::result::ZipError> {
    let mut z = zip::ZipArchive::new(src)?;
    for i in 0..z.len().min(MAX_FILES) {
        let Ok(mut f) = z.by_index(i) else { bad.push((format!("file thứ {}", i + 1), "zip có mật khẩu hoặc không đọc được")); continue };
        let full = PathBuf::from(f.name().replace('\\', "/")); // chỉ dùng tên để đặt tên preset, không ghi ra đĩa theo đường dẫn này
        let (base, e) = (full.file_name().unwrap_or_default().to_string_lossy().to_string(), ext(&full));
        if f.is_dir() || base.starts_with("._") || full.to_string_lossy().contains("__MACOSX") || out.len() >= MAX_FILES || !matches!(e.as_str(), "xmp" | "lrtemplate" | "dng" | "zip") { continue }
        let most = if matches!(e.as_str(), "xmp" | "lrtemplate") { MAX_TEXT } else { MAX_PHOTO };
        let mut raw = vec![];
        if f.size() > most { bad.push((base, "file quá lớn")); continue }
        if f.by_ref().take(most + 1).read_to_end(&mut raw).is_err() || raw.len() as u64 > most { bad.push((base, "không đọc được")); continue }
        if e == "zip" {
            if deep < 2 && unzip(Cursor::new(raw), &stem(&full), out, bad, deep + 1).is_err() { bad.push((base, "không đọc được")) }
            continue;
        }
        let parent = full.parent().and_then(|p| p.file_name()).map_or(label.to_string(), |p| p.to_string_lossy().to_string());
        match found(read(&e, &raw), &stem(&full), &parent) { Some(mut f) => { f.photo = e == "dng"; out.push(f) } None => bad.push((base, NOTHING)) }
    }
    Ok(())
}

/// Ghép preset với profile nằm ở file khác, rồi bỏ file profile đã ghép và các bản trùng.
fn link(mut out: Vec<Found>) -> Vec<Found> {
    let looks: HashMap<String, usize> = out.iter().enumerate().filter(|f| !f.1.uid.is_empty()).map(|(i, f)| (f.uid.clone(), i)).collect();
    let mut used = vec![];
    for i in 0..out.len() {
        let Some((uid, name, amt)) = out[i].look.clone() else { continue };
        let Some(&j) = looks.get(&uid) else { continue };
        used.push(uid);
        let (own, theirs, lut, base) = (out[i].parts.clone(), out[j].parts.clone(), out[j].lut.clone(), out[j].edit.clone());
        let f = &mut out[i];
        PARTS.iter().filter(|p| theirs.contains(&p.0) && !own.contains(&p.0)).for_each(|p| f.edit.take_part(&base, p));
        f.edit[Dial::Profile] = base[Dial::Profile];
        f.edit[Dial::ProfileAmount] = amt.filter(|a| *a != 1.0).map_or(base[Dial::ProfileAmount], |a| (a * 100.0).clamp(0.0, 200.0));
        f.parts = PARTS.iter().map(|p| p.0).filter(|p| own.contains(p) || theirs.contains(p)).collect();
        f.lut = lut;
        f.notes.retain(|n| *n != missing(&name));
    }
    let named: Vec<String> = out.iter().filter(|f| !f.photo).map(|f| f.name.clone()).collect();
    let mut seen: Vec<(String, String, Edit)> = vec![];
    // .dng cho điện thoại lặp lại bản .xmp
    out.into_iter().filter(|f| {
        let same = seen.iter().any(|s| s.0 == f.name && s.1 == f.folder && s.2 == f.edit);
        let ok = !used.contains(&f.uid) && !(f.photo && named.contains(&f.name)) && !same;
        if ok { seen.push((f.name.clone(), f.folder.clone(), f.edit.clone())) }
        ok
    }).collect()
}

/// Đọc mọi preset trong các file, thư mục. -> các preset, (tên file, lý do bỏ qua)
pub fn scan(paths: &[PathBuf]) -> (Vec<Found>, Bad) {
    fn walk(d: &Path, deep: usize, out: &mut Vec<PathBuf>) {
        let mut v: Vec<PathBuf> = fs::read_dir(d).into_iter().flatten().flatten().map(|f| f.path()).collect();
        v.sort();
        for p in v {
            if p.is_dir() { if deep > 0 { walk(&p, deep - 1, out) } } else if matches!(ext(&p).as_str(), "xmp" | "lrtemplate" | "dng" | "zip") && !stem(&p).starts_with("._") { out.push(p) }
        }
    }
    let (mut files, mut out, mut bad) = (vec![], vec![], vec![]);
    paths.iter().for_each(|p| if p.is_dir() { walk(p, 12, &mut files) } else { files.push(p.clone()) });
    for p in files.iter().take(MAX_FILES) {
        let (base, e) = (p.file_name().unwrap_or_default().to_string_lossy().to_string(), ext(p));
        if e == "zip" {
            let n = out.len() + bad.len();
            if fs::File::open(p).map_err(Into::into).and_then(|f| unzip(f, &stem(p), &mut out, &mut bad, 0)).is_err() { bad.push((base, "không đọc được")) } else if out.len() + bad.len() == n { bad.push((base, "không có preset Lightroom bên trong")) }
            continue;
        }
        if !matches!(e.as_str(), "xmp" | "lrtemplate") && !PHOTOS.contains(&e.as_str()) { bad.push((base, "không phải file preset Lightroom")); continue }
        let Ok(c) = file(p) else { bad.push((base, "không đọc được")); continue };
        match found(c, &stem(p), "") { Some(mut f) => { f.photo = e == "dng"; out.push(f) } None => bad.push((base, NOTHING)) }
    }
    (link(out), bad)
}

/// Thiết lập Lightroom của một ảnh: file .xmp cùng tên cạnh ảnh, không có thì khối XMP trong ảnh.
pub fn of_photo(p: &Path) -> Option<Found> {
    [p.with_extension("xmp"), p.with_extension("XMP"), p.to_path_buf()].iter().filter(|p| p.is_file()).find_map(|f| found(file(f).ok()?, &stem(p), ""))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_every_kind_of_preset() {
        let x = r#"<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/" crs:Exposure2012="+0.50" crs:SaturationAdjustmentGreen="-20" crs:ColorGradeMidtoneHue="60" crs:ColorGradeMidtoneSat="30" crs:ConvertToGrayscale="False">
            <crs:Name><rdf:Alt><rdf:li xml:lang="x-default">Ấm</rdf:li></rdf:Alt></crs:Name><crs:ToneCurvePV2012><rdf:Seq><rdf:li>0, 20</rdf:li><rdf:li>255, 240</rdf:li></rdf:Seq></crs:ToneCurvePV2012>
            <crs:MaskGroupBasedCorrections><rdf:Seq><rdf:li crs:What="Correction" crs:CorrectionAmount="1" crs:LocalExposure2012="-0.25"><crs:CorrectionMasks><rdf:Seq><rdf:li crs:What="Mask/Gradient" crs:ZeroX="0.5" crs:ZeroY="0.6" crs:FullX="0.5" crs:FullY="0.1"/></rdf:Seq></crs:CorrectionMasks></rdf:li></rdf:Seq></crs:MaskGroupBasedCorrections>
            </rdf:Description></rdf:RDF></x:xmpmeta>"#;
        let f = found(xmp(x.as_bytes()), "tệp", "").unwrap();
        assert_eq!((f.name.as_str(), f.edit.exposure, f.edit.sat[3]), ("Ấm", 0.5, -20.0));
        assert_eq!(f.edit.curves[0], [[0.0, 20.0], [255.0, 240.0]]);
        assert_eq!((f.edit.local.masks[0].adj[0], f.edit.local.masks[0].parts[0].q[1]), (-1.0, 0.1));
        assert!(["treatment", "exposure", "hsl", "grading", "pointcurve", "masks"].iter().all(|p| f.parts.contains(p)) && !f.parts.contains(&"wb"), "{:?}", f.parts);
        let l = b"s = {\n id = \"X\", internalName = \"$$$/A/B=M\xc3\xa1t\",\n value = { settings = { Exposure2012 = -0.3, Vibrance = 15, ToneCurvePV2012 = { 0, 0, 255, 255, }, }, uuid = \"1\" }, version = 0,\n}\n";
        let f = found(template(l), "tệp", "").unwrap();
        assert_eq!((f.name.as_str(), f.edit.exposure, f.edit.vibrance, f.edit.curves[0].len()), ("Mát", -0.3, 15.0, 0));
        assert!(xmp(b"<!DOCTYPE a [<!ENTITY b \"c\">]><x:xmpmeta xmlns:x=\"a\"></x:xmpmeta>").is_none() && template(b"s = {").is_none() && template(b"{{{{").is_none());
    }

    /// Đọc các file trong CES_LR rồi ghi kết quả ra CES_LR_RA, cho tools/doi_chieu_preset.py so.
    #[test]
    fn dump_presets() {
        let (Ok(from), Ok(to)) = (std::env::var("CES_LR"), std::env::var("CES_LR_RA")) else { return };
        let (got, bad) = scan(&from.split('|').map(PathBuf::from).collect::<Vec<_>>());
        let keys: Vec<String> = std::env::var("CES_LR_TEN").unwrap().split(' ').map(String::from).collect();
        let v: Vec<_> = got.iter().map(|f| serde_json::json!({"name": f.name, "folder": f.folder, "parts": f.parts, "notes": f.notes, "edit": keys.iter().map(|k| (k.clone(), f.edit.get(by_name(k).unwrap()))).collect::<HashMap<_, _>>(), "curves": f.edit.curves,
            "masks": f.edit.local.masks.iter().map(|m| serde_json::json!({"adj": m.adj, "amount": m.amount, "parts": m.parts.iter().map(|p| (p.kind as u8, p.join as u8, p.invert, p.q)).collect::<Vec<_>>()})).collect::<Vec<_>>(),
            "lut": f.lut.as_ref().map(|l| (l.lo, l.hi, l.n, [[0.1f32, 0.5, 0.9], [0.8, 0.3, 0.2], [0.33, 0.66, 0.5]].map(|c| l.at(c))))})).collect();
        fs::write(to, serde_json::to_vec(&serde_json::json!({"found": v, "bad": bad})).unwrap()).unwrap();
    }
}
