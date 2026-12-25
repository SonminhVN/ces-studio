//! Caption và thông tin ảnh (IPTC, XMP) trong file JPG, đọc được bằng Photo Mechanic, Lightroom, Photoshop, Bridge. Cùng cách làm với
//! autoedit/library/iptc.py: chỉ thay các khối thông tin ở đầu file, dữ liệu ảnh chép nguyên từng byte. Mỗi lần ghi đều ghi cả hai chuẩn, thông tin
//! khác có sẵn được giữ. Ảnh RAW thì ghi ra file .xmp nằm cạnh, không đụng vào RAW.
use std::{collections::BTreeMap, fs, io::{Read, Seek, SeekFrom, Write}, path::{Path, PathBuf}};

/// Các mục đang có: tên mục -> chữ.
pub type Words = BTreeMap<String, String>;

pub struct Field {
    pub key: &'static str,
    pub name: &'static str,
    set: u8,            // số của mục trong IPTC-IIM
    most: usize,        // số byte tối đa của IIM
    xmp: (&'static str, &'static str, &'static str), // (không gian tên, thẻ, kiểu danh sách)
}

const fn f(key: &'static str, name: &'static str, set: u8, most: usize, xmp: (&'static str, &'static str, &'static str)) -> Field {
    Field { key, name, set, most, xmp }
}

pub const FIELDS: [Field; 9] = [
    f("caption", "Caption", 120, 2000, ("dc", "description", "Alt")),
    f("headline", "Tiêu đề", 105, 256, ("photoshop", "Headline", "")),
    f("keywords", "Từ khoá", 25, 64, ("dc", "subject", "Bag")),
    f("creator", "Người chụp", 80, 32, ("dc", "creator", "Seq")),
    f("credit", "Nguồn ảnh", 110, 32, ("photoshop", "Credit", "")),
    f("copyright", "Bản quyền", 116, 128, ("dc", "rights", "Alt")),
    f("location", "Địa điểm", 92, 32, ("Iptc4xmpCore", "Location", "")),
    f("city", "Thành phố", 90, 32, ("photoshop", "City", "")),
    f("country", "Quốc gia", 101, 64, ("photoshop", "Country", "")),
];
const SPACES: [(&str, &str); 3] = [("dc", "http://purl.org/dc/elements/1.1/"), ("photoshop", "http://ns.adobe.com/photoshop/1.0/"), ("Iptc4xmpCore", "http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/")];
pub const VARS: [(&str, &str); 5] = [("{ngay}", "ngày chụp"), ("{gio}", "giờ chụp"), ("{file}", "tên file"), ("{may}", "máy ảnh"), ("{stt}", "số thứ tự")];

const XMP: &[u8] = b"http://ns.adobe.com/xap/1.0/\0";
const PS: &[u8] = b"Photoshop 3.0\0";
const MOST: usize = 65533;
type Res<T> = Result<T, String>;

fn list(s: &str) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for k in s.split([',', ';', '\n']).map(str::trim).filter(|k| !k.is_empty()) {
        if !out.iter().any(|o| o == k) { out.push(k.into()) }
    }
    out
}

/// Thay các biến {ngay}, {gio}... theo từng ảnh.
pub fn expand(t: &str, p: &crate::model::Photo, n: usize) -> String {
    let d: Vec<char> = p.date().chars().collect();
    let part = |a: usize, b: usize| d.get(a..b).map(|c| c.iter().collect::<String>()).unwrap_or_default();
    let day = if d.len() >= 10 { format!("{}/{}/{}", part(8, 10), part(5, 7), part(0, 4)) } else { String::new() };
    let stem = p.name.rsplit(['/', '\\']).next().unwrap_or("").rsplit_once('.').map_or(p.name.as_str(), |t| t.0).to_string();
    [("{ngay}", day), ("{gio}", part(11, 16)), ("{file}", stem), ("{may}", p.info.camera.clone()), ("{stt}", n.to_string())].iter().fold(t.to_string(), |t, (k, v)| t.replace(k, v))
}

// ------------------------------------------------------------ các khối đầu file JPG
type Part = (u8, Vec<u8>);

/// -> (các khối, vị trí bắt đầu dữ liệu ảnh)
fn parts(d: &[u8]) -> Res<(Vec<Part>, usize)> {
    if !d.starts_with(&[0xFF, 0xD8]) {
        return Err("không phải file JPG".into());
    }
    let (mut out, mut i) = (vec![], 2);
    while let Some(h) = d.get(i..i + 4) {
        match (h[0], h[1]) {
            (0xFF, 0xFF) => i += 1, // byte đệm
            (0xFF, 0xDA) => return Ok((out, i)),
            (0xFF, m) => {
                let n = u16::from_be_bytes([h[2], h[3]]) as usize;
                let Some(b) = d.get(i + 4..i + 2 + n).filter(|_| n >= 2) else { break };
                out.push((m, b.to_vec()));
                i += 2 + n;
            }
            _ => return Err("file JPG hỏng phần đầu".into()),
        }
    }
    Err("file JPG thiếu dữ liệu ảnh".into())
}

fn is_xmp(p: &Part) -> bool {
    p.0 == 0xE1 && p.1.starts_with(XMP)
}

fn is_ps(p: &Part) -> bool {
    p.0 == 0xED && p.1.starts_with(PS)
}

/// Khối MPF (ảnh xem trước cỡ lớn của Sony, Canon...) trỏ tới ảnh phụ bằng khoảng cách tính từ chính nó: phần đầu file dài ra thì sửa theo.
fn fix_mpf(p: &mut [u8], moved: i64, grown: i64) -> Option<()> {
    let little = p.get(4..6)? == b"II";
    let two = |p: &[u8], i: usize| p.get(i..i + 2).map(|b| { let b = [b[0], b[1]]; (if little { u16::from_le_bytes(b) } else { u16::from_be_bytes(b) }) as usize });
    let four = |p: &[u8], i: usize| p.get(i..i + 4).map(|b| { let b = [b[0], b[1], b[2], b[3]]; (if little { u32::from_le_bytes(b) } else { u32::from_be_bytes(b) }) as i64 });
    let put = |p: &mut [u8], i: usize, v: i64| p[i..i + 4].copy_from_slice(&if little { (v as u32).to_le_bytes() } else { (v as u32).to_be_bytes() });
    let top = 4 + four(p, 8)? as usize;
    for k in 0..two(p, top)? {
        let e = top + 2 + 12 * k;
        if two(p, e)? == 0xB002 {
            let (n, at) = (four(p, e + 4)? as usize, 4 + four(p, e + 8)? as usize);
            for i in (at..at + n).step_by(16) {
                let (size, pos) = (four(p, i + 4)?, four(p, i + 8)?);
                if pos == 0 { put(p, i + 4, size + grown) } else { put(p, i + 8, pos + moved) }
            }
        }
    }
    Some(())
}

// ------------------------------------------------------------ IPTC-IIM
type Block = (u16, Vec<u8>, Vec<u8>); // (số, tên, nội dung)

fn blocks(d: &[u8]) -> Vec<Block> {
    let (mut out, mut i) = (vec![], 0);
    while d.get(i..i + 4) == Some(b"8BIM") {
        let go = || {
            let id = u16::from_be_bytes(d.get(i + 4..i + 6)?.try_into().ok()?);
            let n = *d.get(i + 6)? as usize + 1;
            let name = d.get(i + 6..i + 6 + n + n % 2)?.to_vec();
            let p = i + 6 + name.len();
            let size = u32::from_be_bytes(d.get(p..p + 4)?.try_into().ok()?) as usize;
            Some(((id, name, d.get(p + 4..p + 4 + size)?.to_vec()), p + 4 + size + size % 2))
        };
        let Some((b, next)) = go() else { break };
        out.push(b);
        i = next;
    }
    out
}

fn iim(d: &[u8]) -> Vec<(u8, u8, Vec<u8>)> {
    let (mut out, mut i) = (vec![], 0);
    while d.get(i) == Some(&0x1C) && i + 5 <= d.len() {
        let (rec, set) = (d[i + 1], d[i + 2]);
        let mut n = u16::from_be_bytes([d[i + 3], d[i + 4]]) as usize;
        i += 5;
        if n & 0x8000 != 0 {
            let k = n & 0x7FFF; // mục dài: số byte của độ dài nằm ngay sau
            n = d.get(i..i + k).map_or(0, |b| b.iter().fold(0, |s, b| s << 8 | *b as usize));
            i += k;
        }
        let Some(v) = d.get(i..i + n) else { break };
        out.push((rec, set, v.to_vec()));
        i += n;
    }
    out
}

const UTF8: &[u8] = b"\x1b%G";

/// Chữ trong IIM: UTF-8, không phải thì coi là bảng mã Tây Âu cũ.
fn text(b: &[u8]) -> String {
    String::from_utf8(b.to_vec()).unwrap_or_else(|_| b.iter().map(|c| *c as char).collect()).replace("\r\n", "\n").replace('\r', "\n").trim_matches(['\0', ' ']).to_string()
}

fn cut(s: &str, n: usize) -> &[u8] {
    let mut n = n.min(s.len());
    while !s.is_char_boundary(n) { n -= 1 }
    &s.as_bytes()[..n]
}

fn iim_with(old: &[u8], new: &Words) -> Vec<u8> {
    let ours = |set: u8| FIELDS.iter().any(|f| f.set == set && new.contains_key(f.key));
    let mut sets: Vec<(u8, u8, Vec<u8>)> = iim(old).into_iter().filter(|(r, s, _)| !(*r == 2 && (*s == 0 || ours(*s))) && !(*r == 1 && *s == 90)).map(|(r, s, v)| (r, s, if r == 2 { text(&v).replace('\n', "\r").into_bytes() } else { v })).collect();
    sets.extend([(1, 90, UTF8.to_vec()), (2, 0, vec![0, 4])]);
    for f in &FIELDS {
        let Some(v) = new.get(f.key).filter(|v| !v.is_empty()) else { continue };
        for t in if f.key == "keywords" { list(v) } else { vec![v.clone()] } {
            sets.push((2, f.set, cut(&t.replace('\n', "\r"), f.most).to_vec()));
        }
    }
    sets.sort_by_key(|s| (s.0, s.1));
    let mut out = vec![];
    for (r, s, v) in sets {
        out.extend([0x1C, r, s]);
        if v.len() < 0x8000 { out.extend((v.len() as u16).to_be_bytes()) } else { out.extend(0x8004u16.to_be_bytes()); out.extend((v.len() as u32).to_be_bytes()) }
        out.extend(v);
    }
    out
}

// ------------------------------------------------------------ XMP
fn escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

fn unescape(s: &str) -> String {
    let mut out = String::new();
    let mut rest = s;
    while let Some(i) = rest.find('&') {
        out += &rest[..i];
        rest = &rest[i..];
        let Some(j) = rest.find(';').filter(|j| *j < 12) else { out.push('&'); rest = &rest[1..]; continue };
        let code = |t: &str| t.strip_prefix('x').map_or_else(|| t.parse().ok(), |h| u32::from_str_radix(h, 16).ok()).and_then(char::from_u32);
        match &rest[1..j] { "amp" => out.push('&'), "lt" => out.push('<'), "gt" => out.push('>'), "quot" => out.push('"'), "apos" => out.push('\''), t => out.extend(t.strip_prefix('#').and_then(code)) }
        rest = &rest[j + 1..];
    }
    out + rest
}

/// Tên mà gói XMP này đặt cho một không gian tên; hầu như luôn là tên quen thuộc.
fn prefix(x: &str, name: &'static str) -> String {
    let url = SPACES.iter().find(|s| s.0 == name).unwrap().1;
    ['"', '\''].iter().find_map(|q| { let i = x.find(&format!("={q}{url}{q}"))?; x[..i].rsplit("xmlns:").next().map(|p| p.trim().to_string()) }).unwrap_or(name.into())
}

/// Chỗ của một thẻ: (đầu, cuối, nội dung bên trong).
fn tag<'a>(x: &'a str, name: &str) -> Option<(usize, usize, &'a str)> {
    let open = format!("<{name}");
    let mut from = 0;
    loop {
        let a = from + x[from..].find(&open)?;
        let next = x[a + open.len()..].chars().next()?;
        if !(next.is_whitespace() || next == '>' || next == '/') {
            from = a + open.len();
            continue;
        }
        let head = a + x[a..].find('>')?;
        if x[..head].ends_with('/') {
            return Some((a, head + 1, ""));
        }
        let close = format!("</{name}>");
        let b = head + x[head..].find(&close)?;
        return Some((a, b + close.len(), &x[head + 1..b]));
    }
}

/// Chỗ của một thuộc tính ngắn gọn tên="...": (đầu, cuối, nội dung).
fn attr<'a>(x: &'a str, name: &str) -> Option<(usize, usize, &'a str)> {
    ['"', '\''].iter().find_map(|q| {
        let key = format!("{name}={q}");
        let a = x.match_indices(&key).map(|m| m.0).find(|a| x[..*a].ends_with(char::is_whitespace))?;
        let b = a + key.len() + x[a + key.len()..].find(*q)?;
        Some((a, b + 1, &x[a + key.len()..b]))
    })
}

fn xmp_words(x: &str) -> Words {
    let mut out = Words::new();
    for f in &FIELDS {
        let name = format!("{}:{}", prefix(x, f.xmp.0), f.xmp.1);
        let v = if let Some((_, _, body)) = tag(x, &name) {
            let mut items = vec![];
            let mut rest = body;
            while let Some((_, b, t)) = tag(rest, "rdf:li") {
                items.push(unescape(t).trim().to_string());
                rest = &rest[b..];
            }
            items.retain(|i| !i.is_empty());
            if items.is_empty() && !body.contains('<') { unescape(body) } else if matches!(f.key, "keywords" | "creator") { items.join(", ") } else { items.into_iter().next().unwrap_or_default() }
        } else {
            attr(x, &name).map(|a| unescape(a.2)).unwrap_or_default()
        };
        if !v.trim().is_empty() { out.insert(f.key.into(), v.trim().into()); }
    }
    out
}

/// Gói XMP với các mục mới; phần còn lại của gói cũ giữ nguyên từng chữ.
fn xmp_with(old: &str, new: &Words) -> String {
    let mut x = match (old.find("<x:xmpmeta"), old.rfind("</x:xmpmeta>")) { (Some(a), Some(b)) if a < b && old.contains("</rdf:RDF>") => old[a..b + 12].to_string(), _ => r#"<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"></rdf:RDF></x:xmpmeta>"#.into() };
    let mut own = String::new();
    for f in FIELDS.iter().filter(|f| new.contains_key(f.key)) {
        let name = format!("{}:{}", prefix(&x, f.xmp.0), f.xmp.1);
        while let Some((a, b, _)) = tag(&x, &name) { x.replace_range(a..b, "") }
        while let Some((a, b, _)) = attr(&x, &name) { x.replace_range(a..b, "") }
        let v = &new[f.key];
        if v.is_empty() {
            continue;
        }
        let (tag, kind) = (format!("{}:{}", f.xmp.0, f.xmp.1), f.xmp.2);
        let items: String = if f.key == "keywords" { list(v) } else { vec![v.clone()] }.iter().map(|t| format!("<rdf:li{}>{}</rdf:li>", if kind == "Alt" { r#" xml:lang="x-default""# } else { "" }, escape(t))).collect();
        own += &if kind.is_empty() { format!("<{tag}>{}</{tag}>", escape(v)) } else { format!("<{tag}><rdf:{kind}>{items}</rdf:{kind}></{tag}>") };
    }
    let spaces: String = SPACES.iter().map(|(n, u)| format!(" xmlns:{n}=\"{u}\"")).collect();
    let end = x.rfind("</rdf:RDF>").unwrap();
    if !own.is_empty() { x.insert_str(end, &format!("<rdf:Description rdf:about=\"\"{spaces}>{own}</rdf:Description>")) }
    format!("<?xpacket begin=\"\u{feff}\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n{x}\n<?xpacket end=\"w\"?>")
}

/// Gói XMP riêng, cho file không phải JPG.
pub fn packet(w: &Words) -> String {
    xmp_with("", w)
}

// ------------------------------------------------------------ dùng ở nơi khác
fn words(d: &[u8]) -> Res<Words> {
    let (all, _) = parts(d)?;
    let mut out = Words::new();
    let ps: Vec<u8> = all.iter().filter(|p| is_ps(p)).flat_map(|p| p.1[PS.len()..].to_vec()).collect();
    for b in blocks(&ps).iter().filter(|b| b.0 == 0x0404) {
        let sets = iim(&b.2);
        for f in &FIELDS {
            let v: Vec<String> = sets.iter().filter(|s| s.0 == 2 && s.1 == f.set).map(|s| text(&s.2)).filter(|t| !t.is_empty()).collect();
            if let Some(first) = v.first() { out.insert(f.key.into(), if matches!(f.key, "keywords" | "creator") { v.join(", ") } else { first.clone() }); }
        }
    }
    if let Some(p) = all.iter().find(|p| is_xmp(p)) { out.extend(xmp_words(&String::from_utf8_lossy(&p.1[XMP.len()..]))) } // XMP không bị cắt ngắn nên được ưu tiên
    Ok(out)
}

/// Phần đầu file tới hết các khối thông tin, không đọc dữ liệu ảnh.
fn head(f: &Path) -> std::io::Result<Vec<u8>> {
    let mut f = std::io::BufReader::new(fs::File::open(f)?);
    let mut out = vec![0; 2];
    f.read_exact(&mut out)?;
    loop {
        let mut h = [0u8; 4];
        f.read_exact(&mut h)?;
        if h[0] == 0xFF && h[1] == 0xFF {
            f.seek(SeekFrom::Current(-3))?;
            continue;
        }
        out.extend(h);
        if h[0] != 0xFF || h[1] == 0xDA {
            return Ok(out);
        }
        let at = out.len();
        out.resize(at + (u16::from_be_bytes([h[2], h[3]]) as usize).saturating_sub(2), 0);
        f.read_exact(&mut out[at..])?;
    }
}

fn side(p: &Path) -> PathBuf {
    ["xmp", "XMP"].iter().map(|e| p.with_extension(e)).find(|f| f.exists()).unwrap_or_else(|| p.with_extension("xmp"))
}

pub fn read(path: &Path, raw: bool) -> Words {
    if raw {
        return fs::read(side(path)).map(|b| xmp_words(&String::from_utf8_lossy(&b))).unwrap_or_default();
    }
    head(path).ok().and_then(|d| words(&d).ok()).unwrap_or_default()
}

/// Các mục có trong `new` được thay (rỗng: xoá), mục khác giữ nguyên.
pub fn embed(d: &[u8], new: &Words) -> Res<Vec<u8>> {
    if new.is_empty() {
        return Ok(d.to_vec());
    }
    let (all, at) = parts(d)?;
    let ps: Vec<u8> = all.iter().filter(|p| is_ps(p)).flat_map(|p| p.1[PS.len()..].to_vec()).collect();
    let old = blocks(&ps);
    // 0x0425 là mã kiểm của khối IPTC cũ: bỏ để phần mềm khác không coi XMP và IPTC là lệch nhau
    let list = std::iter::once((0x0404, vec![0, 0], iim_with(old.iter().find(|b| b.0 == 0x0404).map_or(&[][..], |b| &b.2), new))).chain(old.into_iter().filter(|b| !matches!(b.0, 0x0404 | 0x0425)));
    let ps: Vec<u8> = list.flat_map(|(id, name, d)| { let odd = d.len() % 2; [b"8BIM".to_vec(), id.to_be_bytes().to_vec(), name, (d.len() as u32).to_be_bytes().to_vec(), d, vec![0; odd]].concat() }).collect();
    let xmp = xmp_with(&all.iter().find(|p| is_xmp(p)).map(|p| String::from_utf8_lossy(&p.1[XMP.len()..]).to_string()).unwrap_or_default(), new);
    if xmp.len() + XMP.len() > MOST {
        return Err("caption quá dài".into());
    }
    let own = std::iter::once((0xE1, [XMP, xmp.as_bytes()].concat())).chain(ps.chunks(MOST - PS.len()).map(|c| (0xED, [PS, c].concat())));
    let mut keep: Vec<(Part, usize)> = all.iter().cloned().enumerate().filter(|(_, p)| !is_xmp(p) && !is_ps(p)).map(|(i, p)| (p, i)).collect();
    let first = keep.iter().position(|(p, _)| !(p.0 == 0xE0 || p.0 == 0xE1 && p.1.starts_with(b"Exif"))).unwrap_or(keep.len());
    keep.splice(first..first, own.map(|p| (p, usize::MAX)));
    let size = |v: &mut dyn Iterator<Item = &Part>| v.map(|p| p.1.len() as i64 + 4).sum::<i64>();
    let grown = size(&mut keep.iter().map(|k| &k.0)) - (at as i64 - 2);
    for i in 0..keep.len() {
        if keep[i].0 .0 == 0xE2 && keep[i].0 .1.starts_with(b"MPF\0") {
            let moved = size(&mut keep[i + 1..].iter().map(|k| &k.0)) - size(&mut all[keep[i].1 + 1..].iter());
            fix_mpf(&mut keep[i].0 .1, moved, grown);
        }
    }
    let mut out = vec![0xFF, 0xD8];
    for ((m, b), _) in keep {
        out.extend([0xFF, m]);
        out.extend(((b.len() + 2) as u16).to_be_bytes());
        out.extend(b);
    }
    out.extend(&d[at..]);
    Ok(out)
}

/// Ghi vào file gốc: dựng file mới bên cạnh, đọc lại kiểm tra, rồi mới thay file cũ. -> dung lượng mới của ảnh
pub fn write(path: &Path, raw: bool, new: &Words) -> Res<u64> {
    let err = |e: std::io::Error| e.to_string();
    let to = if raw { side(path) } else { path.to_path_buf() };
    let (old, out) = if raw {
        let old = fs::read(&to).unwrap_or_default();
        let new = xmp_with(&String::from_utf8_lossy(&old), new).into_bytes();
        (old, new)
    } else {
        let old = fs::read(path).map_err(err)?;
        let new = embed(&old, new)?;
        (old, new)
    };
    let got = if raw { xmp_words(&String::from_utf8_lossy(&out)) } else { words(&out)? };
    if new.iter().any(|(k, v)| v.is_empty() == got.contains_key(k)) {
        return Err("ghi thử caption không đọc lại được".into());
    }
    if out != old {
        let tmp = to.with_file_name(format!("{}.capt.part", to.file_name().unwrap_or_default().to_string_lossy()));
        let go = || -> std::io::Result<()> {
            let mut f = fs::File::create(&tmp)?;
            f.write_all(&out)?;
            f.sync_all()?;
            drop(f);
            if let Ok(m) = fs::metadata(&to) { let _ = fs::set_permissions(&tmp, m.permissions()); }
            fs::rename(&tmp, &to)
        };
        go().map_err(|e| { let _ = fs::remove_file(&tmp); e.to_string() })?;
    }
    fs::metadata(path).map(|m| m.len()).map_err(err)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn jpg() -> Vec<u8> {
        crate::pics::encode(&crate::pics::Pic { w: 48, h: 32, rgb: vec![120; 48 * 32 * 3] }, 90, None).unwrap()
    }
    fn some(v: &[(&str, &str)]) -> Words {
        v.iter().map(|(a, b)| (a.to_string(), b.to_string())).collect()
    }

    #[test]
    fn captions_come_back_and_the_picture_stays() {
        let d = jpg();
        let w = some(&[("caption", "Pha ghi bàn <phút 90> & \"ăn mừng\"\nCES 2026"), ("keywords", "futsal, CES; futsal"), ("creator", "Ban truyền thông")]);
        let a = embed(&d, &w).unwrap();
        let got = words(&a).unwrap();
        assert_eq!((got["caption"].as_str(), got["keywords"].as_str(), got["creator"].as_str()), (w["caption"].as_str(), "futsal, CES", "Ban truyền thông"));
        assert_eq!(crate::pics::decode(&a, 1).unwrap().rgb, crate::pics::decode(&d, 1).unwrap().rgb);
        // đổi một mục: mục khác còn nguyên; xoá một mục
        let b = words(&embed(&a, &some(&[("caption", "Mới"), ("creator", "")])).unwrap()).unwrap();
        assert_eq!((b["caption"].as_str(), b["keywords"].as_str(), b.get("creator")), ("Mới", "futsal, CES", None));
        // chỉ có khối IPTC, không có XMP
        let (p, at) = parts(&a).unwrap();
        let mut only: Vec<u8> = vec![0xFF, 0xD8];
        for (m, b) in p.iter().filter(|p| !is_xmp(p)) { only.extend([0xFF, *m]); only.extend(((b.len() + 2) as u16).to_be_bytes()); only.extend(b) }
        only.extend(&a[at..]);
        assert_eq!(words(&only).unwrap()["caption"], w["caption"]);
    }

    #[test]
    fn other_programs_data_survives() {
        let old = r#"<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="r"><rdf:Description rdf:about="" xmlns:crs="c" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" crs:Exposure2012="+0.50" photoshop:City="Huế"><crs:Look>x</crs:Look></rdf:Description></rdf:RDF></x:xmpmeta>"#;
        assert_eq!(xmp_words(old)["city"], "Huế");
        let new = xmp_with(old, &some(&[("city", "Cần Thơ"), ("headline", "A")]));
        assert!(new.contains("crs:Exposure2012=\"+0.50\"") && new.contains("<crs:Look>x</crs:Look>") && !new.contains("Huế"));
        assert_eq!((xmp_words(&new)["city"].as_str(), xmp_words(&new)["headline"].as_str()), ("Cần Thơ", "A"));
        assert_eq!(unescape("&#x41;&#66; &amp;lt; &khong"), "AB &lt; &khong");
    }

    /// Ghi bằng Rust để bản Python đọc lại: CES_CAP="vào.jpg ra.jpg" cargo test cap_ghi
    #[test]
    fn cap_ghi() {
        let Ok(v) = std::env::var("CES_CAP") else { return };
        let (from, to) = v.split_once(' ').unwrap();
        fs::copy(from, to).unwrap();
        write(Path::new(to), false, &some(&[("caption", "Pha ghi bàn & ăn mừng"), ("keywords", "futsal, CES"), ("city", "Cần Thơ")])).unwrap();
    }

    #[test]
    fn raw_files_are_never_touched() {
        let d = std::env::temp_dir().join(format!("ces_capt_{}", std::process::id()));
        fs::create_dir_all(&d).unwrap();
        fs::write(d.join("A.ARW"), "raw").unwrap();
        write(&d.join("A.ARW"), true, &some(&[("caption", "Đội vô địch")])).unwrap();
        assert_eq!((fs::read_to_string(d.join("A.ARW")).unwrap().as_str(), read(&d.join("A.ARW"), true)["caption"].as_str()), ("raw", "Đội vô địch"));
        fs::remove_dir_all(d).unwrap();
    }
}
