//! Kho của app trên máy: bản sao ảnh gốc, các bản nhỏ và sổ ghi công việc. App bị hệ điều hành đóng giữa chừng thì mở lại vẫn còn nguyên.
//!   <id>.<đuôi>  file gốc     <id>_m.jpg  bản vừa để xem và chỉnh     <id>_s.jpg  ảnh nhỏ chưa chỉnh     <id>_e.jpg  ảnh nhỏ đã chỉnh
//!   <id>_a.bin   vùng da, môi     so.json  sổ
use crate::model::*;
use ces_core::{cull::Report, photo::Edit, white::Area};
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, path::PathBuf, sync::{Arc, OnceLock}};

pub fn dir() -> &'static PathBuf {
    static DIR: OnceLock<PathBuf> = OnceLock::new();
    DIR.get_or_init(|| {
        let d = crate::host::home().join("anh");
        let _ = fs::create_dir_all(&d);
        d
    })
}

pub fn file(id: u32, part: &str) -> PathBuf {
    dir().join(format!("{id}{part}"))
}

pub fn original(p: &Photo) -> PathBuf {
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

// ------------------------------------------------------------ vùng da: gần như toàn số 0 nên ghi theo khoảng
pub fn put_area(id: u32, a: &Area) -> std::io::Result<()> {
    let mut out: Vec<u8> = [a.w as u32, a.h as u32].iter().flat_map(|v| v.to_le_bytes()).collect();
    for side in [&a.skin, &a.lips] {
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
    fs::write(file(id, "_a.bin"), out)
}

pub fn area(id: u32) -> Option<Area> {
    let d = fs::read(file(id, "_a.bin")).ok()?;
    let mut at = 0;
    let num = |at: &mut usize| -> Option<usize> {
        let v = d.get(*at..*at + 4)?;
        *at += 4;
        Some(u32::from_le_bytes(v.try_into().ok()?) as usize)
    };
    let (w, h) = (num(&mut at)?, num(&mut at)?);
    let mut side = || {
        let mut v = Vec::with_capacity(w * h);
        while v.len() < w * h {
            let (gap, run) = (num(&mut at)?, num(&mut at)?);
            v.resize(v.len() + gap, 0);
            v.extend(d.get(at..at + run)?);
            at += run;
        }
        (v.len() == w * h).then_some(v)
    };
    Some(Area { w, h, skin: side()?, lips: side()? })
}

// ------------------------------------------------------------ sổ ghi công việc
#[derive(Serialize, Deserialize, Default)]
#[serde(default)]
struct Line {
    id: u32,
    name: String,
    ext: String,
    raw: bool,
    turn: u16,
    w: u32,
    h: u32,
    bytes: u64,
    info: Info,
    when: f64,
    flag: u8,
    stars: u8,
    spare: bool,
    ver: u32,
    edit: Vec<f32>,
    report: Vec<f32>,
}

#[derive(Serialize, Deserialize, Default)]
#[serde(default)]
struct Book {
    next: u32,
    photos: Vec<Line>,
}

pub static NEXT: GlobalSignal<u32> = Signal::global(|| 1); // số cho ảnh kế tiếp, không dùng lại số cũ

fn line(p: &Photo) -> Line {
    Line {
        id: p.id, name: p.name.clone(), ext: p.ext.clone(), raw: p.raw, turn: p.turn, w: p.w, h: p.h, bytes: p.bytes, info: p.info.clone(), when: p.when,
        flag: p.flag as u8, stars: p.stars, spare: p.spare, ver: p.ver,
        edit: if p.edit.is_plain() { vec![] } else { p.edit.pack() },
        report: p.report.as_ref().map(|r| r.pack()).unwrap_or_default(),
    }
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

/// Mở lại công việc lần trước.
pub fn open() {
    let book: Book = fs::read(dir().join("so.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    let mut all = vec![];
    for l in book.photos {
        let edit = Edit::unpack(&l.edit).unwrap_or_default();
        let mut p = Photo {
            id: l.id, name: l.name, ext: l.ext, raw: l.raw, turn: l.turn, w: l.w, h: l.h, bytes: l.bytes, info: l.info, when: l.when,
            flag: match l.flag { 1 => Flag::Tag, 2 => Flag::Reject, _ => Flag::None }, stars: l.stars.min(5), spare: l.spare, ver: l.ver,
            skin: if file(l.id, "_a.bin").exists() { Skin::Found } else { Skin::Unknown },
            report: Report::unpack(&l.report).map(Arc::new), ..Default::default()
        };
        if !edit.is_plain() {
            p.step("Lần trước", edit);
        }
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
        drop_files(&[900001]);
        assert!(area(900001).is_none());
    }
}
