//! Kho của app trên máy: bản sao ảnh gốc, các bản nhỏ và sổ ghi công việc. App bị hệ điều hành đóng giữa chừng thì mở lại vẫn còn nguyên.
//!   <id>.<đuôi>  file gốc     <id>_m.jpg  bản vừa để xem và chỉnh     <id>_s.jpg  ảnh nhỏ chưa chỉnh     <id>_e.jpg  ảnh nhỏ đã chỉnh
//!   <id>_v1n.bin, _v1t.bin, _v1r.bin  chủ thể, bầu trời, răng (Masking)
//!   <id>_v1p.bin mô tả từng cầu thủ     <id>_v1f.bin kết quả dò nháy đèn     <id>_v1d.bin số đo dáng người (Nắn dáng)
//!   <id>_a.bin   vùng da, môi     <id>_g.bin  khuôn mặt (Retouch)     so.json  sổ
use crate::model::*;
use ces_core::{cull::Report, moment::Moment, photo::Edit, retouch::Face, teeth::{Side, GRID}, white::Area};
#[cfg(not(any(target_os = "android", target_os = "ios")))]
use ces_core::local::Map;
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, fs, path::PathBuf, sync::{Arc, OnceLock, RwLock}};

pub fn dir() -> &'static PathBuf {
    static DIR: OnceLock<PathBuf> = OnceLock::new();
    DIR.get_or_init(|| {
        let d = crate::host::home().join("anh");
        let _ = fs::create_dir_all(&d);
        d
    })
}

/// Bản máy tính: ảnh nằm ngoài kho, các bản nhỏ của nó mang tên theo đường dẫn, dung lượng, giờ sửa file; mở lại thư mục là dùng lại được.
static KEYS: RwLock<BTreeMap<u32, String>> = RwLock::new(BTreeMap::new());

pub fn link(id: u32, path: &str, bytes: u64, changed: u64) {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for b in path.bytes().chain(bytes.to_le_bytes()).chain(changed.to_le_bytes()) {
        h = (h ^ b as u64).wrapping_mul(0x100_0000_01b3); // FNV-1a: chỉ để đặt tên file, giống nhau qua mọi lần chạy
    }
    KEYS.write().unwrap().insert(id, format!("{h:016x}"));
}

/// File ảnh vừa đổi chỗ: các bản nhỏ đã làm được đổi tên theo.
pub fn moved(id: u32, path: &std::path::Path, bytes: u64) {
    const PARTS: [&str; 11] = ["_v1p.bin", "_v1f.bin", "_v1d.bin", "_s.jpg", "_e.jpg", "_m.jpg", "_a.bin", "_g.bin", "_v1n.bin", "_v1t.bin", "_v1r.bin"];
    let old = PARTS.map(|p| file(id, p));
    let changed = fs::metadata(path).ok().and_then(|m| m.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
    link(id, &path.to_string_lossy(), bytes, changed);
    for (o, p) in old.iter().zip(PARTS).filter(|(o, _)| o.exists()) {
        let new = file(id, p);
        let _ = fs::create_dir_all(new.parent().unwrap());
        let _ = fs::rename(o, new);
    }
}

pub fn unlink_all() {
    KEYS.write().unwrap().clear();
}

pub fn file(id: u32, part: &str) -> PathBuf {
    if let Some(k) = KEYS.read().unwrap().get(&id) {
        return dir().join(&k[..2]).join(format!("{k}{part}"));
    }
    dir().join(format!("{id}{part}"))
}

/// Ghi một bản nhỏ, tự tạo thư mục con nếu chưa có.
pub fn put(id: u32, part: &str, d: &[u8]) -> std::io::Result<()> {
    let f = file(id, part);
    fs::write(&f, d).or_else(|_| {
        fs::create_dir_all(f.parent().unwrap())?;
        fs::write(&f, d)
    })
}

/// Kho của bản máy tính chỉ là bộ nhớ đệm: quá `most` byte thì bỏ bớt file lâu không dùng.
/// Dung lượng tối đa của các bản nhỏ, byte.
pub static MOST: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(10 << 30);

/// Dung lượng các bản nhỏ đang giữ.
pub fn size() -> u64 {
    fs::read_dir(dir()).into_iter().flatten().flatten().filter(|d| d.path().is_dir()).flat_map(|d| fs::read_dir(d.path()).into_iter().flatten().flatten()).filter_map(|f| Some(f.metadata().ok()?.len())).sum()
}

pub fn trim(most: u64) {
    let mut all: Vec<(std::time::SystemTime, u64, PathBuf)> = fs::read_dir(dir()).into_iter().flatten().flatten().filter(|d| d.path().is_dir()).flat_map(|d| fs::read_dir(d.path()).into_iter().flatten().flatten())
        .filter_map(|f| { let m = f.metadata().ok()?; Some((m.modified().ok()?, m.len(), f.path())) }).collect();
    let mut sum: u64 = all.iter().map(|f| f.1).sum();
    if sum <= most {
        return;
    }
    all.sort();
    for (_, n, f) in all {
        if sum <= most * 8 / 10 {
            break;
        }
        if fs::remove_file(f).is_ok() {
            sum -= n;
        }
    }
}

pub fn original(p: &Photo) -> PathBuf {
    if !p.path.is_empty() {
        return PathBuf::from(&p.path);
    }
    file(p.id, &format!(".{}", p.ext))
}

/// Xoá mọi file của các ảnh này khỏi kho. Ảnh trong thư viện của máy không bị đụng tới.
pub fn drop_files(ids: &[u32]) {
    for f in fs::read_dir(dir()).into_iter().flatten().flatten() {
        let name = f.file_name().to_string_lossy().to_string();
        let id: String = name.chars().take_while(|c| c.is_ascii_digit()).collect();
        if id.parse().is_ok_and(|n: u32| ids.contains(&n)) {
            let _ = fs::remove_file(f.path());
        }
    }
}

// ------------------------------------------------------------ vùng da và các vùng AI khác: gần như toàn số 0 nên ghi theo khoảng
fn put_areas(id: u32, part: &str, (w, h): (usize, usize), all: &[&[u8]]) -> std::io::Result<()> {
    let mut out: Vec<u8> = [w as u32, h as u32].iter().flat_map(|v| v.to_le_bytes()).collect();
    for side in all {
        let mut i = 0;
        while i < side.len() {
            let gap = side[i..].iter().take_while(|v| **v == 0).count();
            let from = i + gap;
            let run = side[from..].iter().take_while(|v| **v != 0).count();
            out.extend((gap as u32).to_le_bytes().iter().chain(&(run as u32).to_le_bytes()));
            out.extend(&side[from..from + run]);
            i = from + run;
        }
    }
    put(id, part, &out)
}

fn areas<const N: usize>(id: u32, part: &str) -> Option<(usize, usize, [Vec<u8>; N])> {
    let d = fs::read(file(id, part)).ok()?;
    let mut at = 0;
    let num = |at: &mut usize| -> Option<usize> {
        let v = d.get(*at..*at + 4)?;
        *at += 4;
        Some(u32::from_le_bytes(v.try_into().ok()?) as usize)
    };
    let (w, h) = (num(&mut at)?, num(&mut at)?);
    let mut out = [const { vec![] }; N];
    for v in &mut out {
        while v.len() < w * h {
            let (gap, run) = (num(&mut at)?, num(&mut at)?);
            if gap + run > w * h - v.len() { return None; } // file hỏng
            v.resize(v.len() + gap, 0);
            v.extend(d.get(at..at + run)?);
            at += run;
        }
    }
    Some((w, h, out))
}

pub fn put_area(id: u32, a: &Area) -> std::io::Result<()> {
    put_areas(id, "_a.bin", (a.w, a.h), &[&a.skin, &a.lips])
}

pub fn area(id: u32) -> Option<Area> {
    areas(id, "_a.bin").map(|(w, h, [skin, lips])| Area { w, h, skin, lips })
}

/// Một vùng AI của Masking.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn put_map(id: u32, part: &str, m: &Map) -> std::io::Result<()> {
    put_areas(id, part, (m.w, m.h), &[&m.v])
}
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn map(id: u32, part: &str) -> Option<Map> {
    areas(id, part).map(|(w, h, [v])| Map { w, h, v })
}

/// Khuôn mặt đã tìm cho Retouch: số mặt, rồi mỗi mặt là khung, bề ngang, số mốc, các mốc.
pub fn put_faces(id: u32, all: &[Face]) -> std::io::Result<()> {
    let mut v = vec![all.len() as f32];
    for f in all {
        v.extend(f.at.iter().chain(&[f.wide, f.points.len() as f32]).chain(f.points.iter().flatten()));
        if let Some(s) = &f.side {
            v.push(s.tall);
            v.extend(s.points.iter().flatten().copied().chain(s.sure.iter().map(|b| *b as f32)));
        }
    }
    put(id, "_g.bin", &v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>())
}

pub fn faces(id: u32) -> Option<Vec<Face>> {
    let d: Vec<f32> = fs::read(file(id, "_g.bin")).ok()?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let mut at = 1;
    (0..*d.first()? as usize).map(|_| {
        let &[x, y, w, h, wide, n] = d.get(at..at + 6)? else { return None };
        let points = d.get(at + 6..at + 6 + n as usize * 2)?.chunks_exact(2).map(|p| [p[0], p[1]]).collect();
        at += 6 + n as usize * 2;
        // không có mốc: mặt quay nghiêng, kèm bảng răng
        let side = if n == 0.0 {
            let s = d.get(at..at + 11 + GRID * GRID)?;
            at += s.len();
            Some(Side { tall: s[0], points: std::array::from_fn(|i| [s[1 + i * 2], s[2 + i * 2]]), sure: s[11..].iter().map(|b| *b as u8).collect() })
        } else {
            None
        };
        Some(Face { at: [x, y, w, h], wide, points, side })
    }).collect()
}

// ------------------------------------------------------------ sổ ghi công việc
#[derive(Serialize, Deserialize, Default, Clone)]
#[serde(default)]
pub struct Line {
    id: u32,
    pub name: String,
    ext: String,
    raw: bool,
    turn: u16,
    w: u32,
    h: u32,
    pub bytes: u64,
    info: Info,
    when: f64,
    flag: u8,
    stars: u8,
    label: u8,
    spare: bool,
    ver: u32,
    edit: Vec<f32>,
    report: Vec<f32>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    moment: Vec<f32>,
    gaze: Vec<f32>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    snaps: Vec<(String, Vec<f32>)>,
    /// History: tên bước và chỗ khác với bước trước, xem `thin`; past_at là bước đang đứng.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    past: Vec<(String, Vec<f32>)>,
    past_at: usize,
    #[serde(skip_serializing_if = "none")]
    sent: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    ai: Option<crate::taste::Put>,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    quick: bool,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    head: bool,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    cols: Vec<String>,
    #[serde(skip_serializing_if = "nil")]
    pile: u32,
}

fn nil(v: &u32) -> bool {
    *v == 0
}

#[derive(Serialize, Deserialize, Default)]
#[serde(default)]
struct Book {
    next: u32,
    photos: Vec<Line>,
}

pub static NEXT: GlobalSignal<u32> = Signal::global(|| 1); // số cho ảnh kế tiếp, không dùng lại số cũ

/// Các bước History viết gọn: bước nào cũng ghi đủ thì sổ của vài nghìn ảnh phình ra. Số đầu là 1: theo sau là từng cặp (chỗ thứ mấy, số mới)
/// so với bước trước; là 0: theo sau là đủ mọi số.
fn thin(past: &[(String, Edit)]) -> Vec<(String, Vec<f32>)> {
    let mut old: Vec<f32> = vec![];
    past.iter().map(|(name, e)| {
        let new = e.pack();
        let v = if new.len() == old.len() { std::iter::once(1.0).chain((0..new.len()).filter(|i| new[*i] != old[*i]).flat_map(|i| [i as f32, new[i]])).collect() } else { std::iter::once(0.0).chain(new.iter().copied()).collect() };
        old = new;
        (name.clone(), v)
    }).collect()
}

fn thick(past: &[(String, Vec<f32>)]) -> Option<Vec<(String, Edit)>> {
    let mut now: Vec<f32> = vec![];
    past.iter().map(|(name, v)| {
        let (kind, v) = v.split_first()?;
        if *kind == 0.0 { now = v.to_vec() } else { for q in v.chunks_exact(2) { *now.get_mut(q[0] as usize)? = q[1] } }
        Some((name.clone(), Edit::unpack(&now)?))
    }).collect()
}

/// Những gì cần nhớ của một ảnh.
pub fn line(p: &Photo) -> Line {
    Line {
        id: p.id, name: p.name.clone(), ext: p.ext.clone(), raw: p.raw, turn: p.turn, w: p.w, h: p.h, bytes: p.bytes, info: p.info.clone(), when: p.when,
        flag: p.flag as u8, stars: p.stars, label: p.label, spare: p.spare, ver: p.ver,
        edit: if p.edit.is_plain() { vec![] } else { p.edit.pack() },
        report: p.report.as_ref().map(|r| r.pack()).unwrap_or_default(),
        gaze: p.gaze.map(|g| g.pack()).unwrap_or_default(),
        moment: p.moment.map(|m| m.pack().to_vec()).unwrap_or_default(),
        ai: p.ai.clone(),
        snaps: p.snaps.iter().map(|(n, e)| (n.clone(), e.pack())).collect(),
        past: thin(&p.past), past_at: p.at,
        sent: p.sent,
        quick: p.quick, head: p.head, cols: p.cols.clone(), pile: p.pile,
    }
}

fn none(v: &u64) -> bool {
    *v == 0
}

/// Ghi sổ ở luồng phụ. Ghi ra file tạm rồi đổi tên: mất điện giữa chừng thì sổ cũ vẫn còn.
pub fn save() {
    let book = Book { next: *NEXT.peek(), photos: PHOTOS.peek().iter().map(line).collect() };
    std::thread::spawn(move || {
        static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(());
        let _one = ONE.lock();
        let (tmp, real) = (dir().join("so.tmp"), dir().join("so.json"));
        if serde_json::to_vec(&book).is_ok_and(|b| fs::write(&tmp, b).is_ok()) {
            let _ = fs::rename(tmp, real);
        }
    });
}

/// Trả lại công việc đã nhớ cho một ảnh.
pub fn recall(p: &mut Photo, l: &Line) {
    p.flag = match l.flag { 1 => Flag::Tag, 2 => Flag::Reject, _ => Flag::None };
    (p.stars, p.label, p.spare) = (l.stars.min(5), l.label.min(5), l.spare);
    p.skin = if file(p.id, "_a.bin").exists() { Skin::Found } else { Skin::Unknown };
    p.report = Report::unpack(&l.report).map(Arc::new);
    p.moment = Moment::unpack(&l.moment);
    p.gaze = ces_core::cull::Gaze::unpack(&l.gaze);
    p.ai = l.ai.clone();
    p.snaps = l.snaps.iter().filter_map(|(n, e)| Some((n.clone(), Edit::unpack(e)?))).collect();
    p.sent = l.sent;
    (p.quick, p.head, p.cols, p.pile) = (l.quick, l.head, l.cols.clone(), l.pile);
    let edit = Edit::unpack(&l.edit).unwrap_or_default();
    // sổ của bản cũ không có các bước, hoặc các bước không khớp với thiết lập đang có: chỉ còn một bước
    if let Some(past) = thick(&l.past).filter(|v| v.get(l.past_at).is_some_and(|s| s.1 == edit)) {
        (p.edit, p.past, p.at) = (edit, past, l.past_at);
    } else if !edit.is_plain() {
        p.step("Lần trước", edit);
    }
}

/// Mở lại công việc lần trước.
pub fn open() {
    let book: Book = fs::read(dir().join("so.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    let mut all = vec![];
    for l in book.photos {
        let mut p = Photo { id: l.id, name: l.name.clone(), ext: l.ext.clone(), raw: l.raw, turn: l.turn, w: l.w, h: l.h, bytes: l.bytes, info: l.info.clone(), when: l.when, ver: l.ver, ..Default::default() };
        recall(&mut p, &l);
        if original(&p).exists() && file(p.id, "_s.jpg").exists() {
            all.push(p);
        }
    }
    let last = all.iter().map(|p| p.id).max().unwrap_or(0);
    *NEXT.write() = book.next.max(last + 1);
    // file lạc: app bị đóng khi đang nhận ảnh
    let stray: Vec<u32> = fs::read_dir(dir()).into_iter().flatten().flatten().filter_map(|f| f.file_name().to_string_lossy().chars().take_while(|c| c.is_ascii_digit()).collect::<String>().parse().ok()).filter(|id| !all.iter().any(|p| p.id == *id)).collect();
    drop_files(&stray);
    *PHOTOS.write() = all;
    crate::sift::judge();
}

/// Dung lượng kho, MB.
pub fn weight() -> f64 {
    fs::read_dir(dir()).into_iter().flatten().flatten().filter_map(|f| f.metadata().ok()).map(|m| m.len() as f64).sum::<f64>() / 1e6
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn skin_area_survives_the_shelf() {
        std::env::set_var("CES_KHO", std::env::temp_dir().join("ces_thu_kho"));
        let mut a = Area { w: 7, h: 5, skin: vec![0; 35], lips: vec![0; 35] };
        a.skin[3..9].fill(200);
        a.skin[34] = 1;
        a.lips[0] = 9;
        put_area(900001, &a).unwrap();
        let b = area(900001).unwrap();
        assert!((a.w, a.h) == (b.w, b.h) && a.skin == b.skin && a.lips == b.lips);
        let m = Map { w: 7, h: 5, v: a.skin.clone() };
        put_map(900001, "_v1n.bin", &m).unwrap();
        assert_eq!(map(900001, "_v1n.bin"), Some(m));
        drop_files(&[900001]);
        assert!(area(900001).is_none());
        let seen = Face { at: [0.1, 0.2, 0.3, 0.4], wide: 0.25, points: vec![[0.5, 0.6]; 478], side: None };
        let turned = Face { points: vec![], side: Some(Side { tall: 0.4, points: [[0.1, 0.2]; 5], sure: vec![7; GRID * GRID] }), ..seen.clone() };
        let f = vec![seen.clone(), turned, seen];
        put_faces(900002, &f).unwrap();
        assert_eq!(faces(900002), Some(f));
        put_faces(900002, &[]).unwrap();
        assert_eq!(faces(900002), Some(vec![]));
        drop_files(&[900002]);
        assert!(faces(900002).is_none());
    }

    #[test]
    fn history_survives_closing() {
        let mut p = Photo::default();
        for (n, d, v) in [("Exposure", 2, 0.35), ("Contrast", 3, 12.0), ("Shadows", 5, -40.0)] {
            let mut e = p.edit.clone();
            e.set(d, v);
            p.step(n, e);
        }
        let mut e = p.edit.clone();
        e.curves[0] = vec![[0.0, 0.0], [90.0, 120.0], [255.0, 255.0]]; // số của bước này dài hơn bước trước
        p.step("Đường cong", e);
        p.at = 2;
        p.edit = p.past[2].1.clone();
        let l: Line = serde_json::from_slice(&serde_json::to_vec(&line(&p)).unwrap()).unwrap();
        let mut q = Photo::default();
        recall(&mut q, &l);
        assert_eq!((q.at, q.past.len()), (2, 5));
        assert!(q.past.iter().zip(&p.past).all(|(a, b)| a.0 == b.0 && a.1 == b.1) && q.edit == p.edit);
        assert!(l.past[2].1.len() == 3, "một thanh đổi thì chỉ ghi một cặp số");
    }
}
