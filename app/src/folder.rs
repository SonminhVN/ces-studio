//! Bản máy tính: mở một thư mục ảnh. Ảnh nằm nguyên chỗ cũ; app chỉ đọc. Hiện danh sách ngay, rồi ở nền: đọc thông số chụp và ảnh nhỏ mà máy ảnh
//! nhúng sẵn, sau đó làm bản nhỏ nét hơn, phần đang nhìn thấy đi trước. Mở thư mục khác thì việc nền của thư mục cũ tự dừng.
use crate::{crew, host, look, model::*, pics::{self, Pic}, settings, shelf, taste};
use dioxus::{core::spawn_forever, prelude::*};
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::{collections::{BTreeSet, HashMap}, fs, path::{Path, PathBuf}, sync::{atomic::{AtomicU32, Ordering::Relaxed}, Arc, Mutex}, time::{Duration, UNIX_EPOCH}};
use tokio::sync::mpsc::unbounded_channel;

pub static FOLDER: GlobalSignal<Option<PathBuf>> = Signal::global(|| None);
/// Đang làm ảnh nhỏ: đã xong, tổng.
pub static THUMBS: GlobalSignal<Option<(usize, usize)>> = Signal::global(|| None);
/// Số file RAW được ẩn vì có JPG cùng tên.
pub static PAIRS: GlobalSignal<usize> = Signal::global(|| 0);

static TURN: AtomicU32 = AtomicU32::new(0); // thư mục thứ mấy; việc nền thấy số đổi thì thôi
static WISH: Mutex<Vec<u32>> = Mutex::new(Vec::new()); // các ảnh đang nhìn thấy
static QUICK: Mutex<Option<HashMap<u32, Vec<u8>>>> = Mutex::new(None);

const FLAT: [&str; 6] = ["jpg", "jpeg", "png", "webp", "tif", "tiff"];
const FIRST: usize = 80; // số ảnh đầu lưới được đọc trước
const GATHER: Duration = Duration::from_millis(90); // gom kết quả của nhiều ảnh rồi mới vẽ lại lưới

pub fn quick(id: u32) -> Option<Vec<u8>> {
    QUICK.lock().unwrap().as_ref()?.get(&id).cloned()
}

/// Giây kể từ 1970 -> "2026-12-25 08:30:00", cùng dạng với giờ chụp trong EXIF.
fn stamp(t: u64) -> String {
    let (days, s) = (t / 86400, t % 86400);
    // đổi ngày theo lịch Gregory, năm bắt đầu từ tháng 3 cho dễ tính năm nhuận
    let z = days + 719_468;
    let (era, doe) = (z / 146_097, z % 146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    format!("{:04}-{m:02}-{d:02} {:02}:{:02}:{:02}", yoe + era * 400 + (m <= 2) as u64, s / 3600, s / 60 % 60, s % 60)
}

/// Lưới báo các ảnh đang nằm trong tầm mắt.
pub fn wish(ids: Vec<u32>) {
    *WISH.lock().unwrap() = ids;
}

struct Found {
    path: String,
    name: String, // tên file, có thư mục con thì kèm thư mục con
    ext: String,
    bytes: u64,
    changed: u64,
}

fn scan(top: &Path) -> (Vec<Found>, usize) {
    fn walk(top: &Path, dir: &Path, deep: usize, out: &mut Vec<Found>) {
        let (mut subs, from) = (vec![], out.len());
        for f in fs::read_dir(dir).into_iter().flatten().flatten() {
            let (path, name) = (f.path(), f.file_name().to_string_lossy().to_string());
            let Ok(m) = f.metadata() else { continue };
            if name.starts_with('.') {
                continue;
            }
            if m.is_dir() {
                subs.push(path);
                continue;
            }
            let ext = path.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
            if (FLAT.contains(&ext.as_str()) || pics::is_raw(&ext)) && m.len() > 0 {
                let changed = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
                out.push(Found { name: path.strip_prefix(top).unwrap_or(&path).to_string_lossy().replace('\\', "/"), path: path.to_string_lossy().into(), ext, bytes: m.len(), changed });
            }
        }
        // thư mục không có ảnh nào nằm thẳng bên trong (thẻ nhớ, thư mục mẹ): tìm trong các thư mục con
        if out.len() == from && deep > 0 {
            subs.sort();
            subs.iter().for_each(|s| walk(top, s, deep - 1, out));
        }
    }
    let mut out = vec![];
    walk(top, top, 3, &mut out);
    // máy chụp RAW + JPG: mỗi tấm hiện một lần, bằng file JPG
    let stem = |f: &Found| f.path[..f.path.len() - f.ext.len()].to_lowercase();
    let flat: BTreeSet<String> = out.iter().filter(|f| f.ext == "jpg" || f.ext == "jpeg").map(stem).collect();
    let all = out.len();
    out.retain(|f| !(pics::is_raw(&f.ext) && flat.contains(&stem(f))));
    out.sort_by(|a, b| a.name.cmp(&b.name));
    let hidden = all - out.len();
    (out, hidden)
}

// ------------------------------------------------------------ sổ của từng thư mục
#[derive(Serialize, Deserialize, Default)]
#[serde(default)]
struct Book {
    dir: String,
    photos: Vec<shelf::Line>,
}

fn book(dir: &Path) -> PathBuf {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    dir.to_string_lossy().bytes().for_each(|b| h = (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
    host::home().join("so").join(format!("{h:016x}.json"))
}

/// Ghi sổ ở luồng phụ. Ghi ra file tạm rồi đổi tên: mất điện giữa chừng thì sổ cũ vẫn còn.
pub fn save() {
    let Some(dir) = FOLDER.peek().clone() else { return };
    let lines: Vec<shelf::Line> = PHOTOS.peek().iter().filter(|p| p.flag != Flag::None || p.stars > 0 || p.label > 0 || p.spare || p.report.is_some() || !p.edit.is_plain()).map(shelf::line).collect();
    let book_ = Book { dir: dir.to_string_lossy().into(), photos: lines };
    static LAST: Mutex<()> = Mutex::new(());
    std::thread::spawn(move || {
        let _one = LAST.lock();
        let real = book(&dir);
        let _ = fs::create_dir_all(real.parent().unwrap());
        let tmp = real.with_extension("tmp");
        if serde_json::to_vec(&book_).is_ok_and(|b| fs::write(&tmp, b).is_ok()) {
            let _ = fs::rename(tmp, real);
        }
    });
}

// ------------------------------------------------------------ mở thư mục
pub fn open(dir: PathBuf) {
    taste::flush();
    save();
    taste::new_folder();
    let me = TURN.fetch_add(1, Relaxed) + 1;
    PHOTOS.write().clear();
    PICKED.write().clear();
    *NOW.write() = None;
    *PAGE.write() = Page::Grid;
    *SHOW.write() = Show::All;
    FIND.write().clear();
    look::LARGE.write().clear();
    *look::SHARP.write() = None;
    *THUMBS.write() = None;
    shelf::unlink_all();
    *QUICK.lock().unwrap() = Some(HashMap::new());
    *FOLDER.write() = Some(dir.clone());
    *BUSY.write() = Some(("Đang đọc thư mục".into(), 0, 0));
    settings::tweak(|s| {
        let d = dir.to_string_lossy().to_string();
        s.recent.retain(|r| *r != d);
        s.recent.insert(0, d);
        s.recent.truncate(8);
    });
    spawn_forever(async move {
        let first = *shelf::NEXT.peek();
        let at = dir.clone();
        let got = crew::run(move || {
            let (found, hidden) = scan(&at);
            let b: Book = fs::read(book(&at)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
            let known: HashMap<(&str, u64), &shelf::Line> = b.photos.iter().map(|l| ((l.name.as_str(), l.bytes), l)).collect();
            let photos: Vec<(Photo, bool)> = found.into_iter().enumerate().map(|(i, f)| {
                let id = first + i as u32;
                shelf::link(id, &f.path, f.bytes, f.changed);
                let line = known.get(&(f.name.as_str(), f.bytes)).copied();
                let mut p = Photo { id, raw: pics::is_raw(&f.ext), path: f.path, name: f.name, ext: f.ext, bytes: f.bytes, saved: stamp(f.changed), turn: 1, ver: 1, ..Default::default() };
                if let Some(l) = line {
                    shelf::recall(&mut p, l);
                }
                if p.edit.is_plain() {
                    let _ = fs::remove_file(shelf::file(id, "_e.jpg"));
                }
                let made = shelf::file(id, "_s.jpg").exists();
                (p, made)
            }).collect();
            (photos, hidden)
        })
        .await;
        *BUSY.write() = None;
        let Some((all, hidden)) = got.filter(|_| TURN.load(Relaxed) == me) else { return };
        *shelf::NEXT.write() = first + all.len() as u32;
        *PAIRS.write() = hidden;
        *NOTE.write() = if all.is_empty() { "Không thấy ảnh nào trong thư mục này".into() } else { format!("{} ảnh", all.len()) };
        let left: BTreeSet<u32> = all.iter().filter(|p| !p.1).map(|p| p.0.id).collect();
        let stale: Vec<u32> = all.iter().filter(|p| !p.0.edit.is_plain() && !shelf::file(p.0.id, "_e.jpg").exists()).map(|p| p.0.id).collect();
        *PHOTOS.write() = all.into_iter().map(|p| p.0).collect();
        crate::sift::judge();
        let start = shown().first().copied();
        if let Some(id) = start {
            pick(id);
        }
        heads(me).await;
        // biết giờ chụp thì thứ tự đổi: người dùng chưa đi đâu thì vẫn đứng ở ảnh đầu
        if let Some(id) = shown().first().filter(|_| TURN.load(Relaxed) == me && *NOW.peek() == start && PICKED.peek().len() == 1) {
            pick(*id);
        }
        thumbs(me, left).await;
        if TURN.load(Relaxed) == me {
            crew::refresh(stale).await;
        }
    });
}

struct Head {
    id: u32,
    info: Info,
    turn: u16,
    when: f64,
    w: u32,
    h: u32,
}

/// Thông số chụp của một file, đọc vài chục KB đầu. Ảnh nhỏ trong EXIF thì cất tạm để lưới có hình ngay.
fn read_head(id: u32, path: &str, raw: bool) -> Option<Head> {
    let (info, turn, when, mut w, mut h);
    if raw {
        let d = pics::read_at(&mut fs::File::open(path).ok()?, 0, 2 << 20)?;
        (info, turn, when) = pics::shot(&d);
        (w, h) = pics::raw_size(Path::new(path)).unwrap_or((0, 0));
    } else {
        let p = ces_core::head::peek(path)?;
        (info, turn, when) = pics::shot(&p.bytes);
        (w, h) = (p.w as usize, p.h as usize);
        if let Some(t) = p.thumb.and_then(|t| pics::decode(&t, 1).ok()) {
            // máy ảnh chừa dải đen cho đủ khung 4:3: cắt đi theo đúng tỉ lệ ảnh
            let (tw, th) = (t.w.min((t.h as f64 * w as f64 / h as f64).round() as usize).max(1), t.h.min((t.w as f64 * h as f64 / w as f64).round() as usize).max(1));
            let (x, y) = ((t.w - tw) / 2, (t.h - th) / 2);
            let cut = Pic { w: tw, h: th, rgb: (y..y + th).flat_map(|r| t.rgb[(r * t.w + x) * 3..(r * t.w + x + tw) * 3].iter().copied()).collect() };
            if let (Ok(b), Some(q)) = (pics::encode(&cut.upright(turn), 80, None), QUICK.lock().unwrap().as_mut()) {
                q.insert(id, b);
            }
        }
    }
    if turn >= 5 {
        (w, h) = (h, w);
    }
    Some(Head { id, info, turn, when, w: w as u32, h: h as u32 })
}

async fn heads(me: u32) {
    let mut list: Vec<(u32, String, bool)> = PHOTOS.peek().iter().map(|p| (p.id, p.path.clone(), p.raw)).collect();
    *THUMBS.write() = Some((0, list.len()));
    // các ảnh đang nằm trong tầm mắt đọc trước
    let seen: HashMap<u32, usize> = shown().into_iter().take(FIRST).enumerate().map(|(i, id)| (id, i)).collect();
    list.sort_by_key(|l| seen.get(&l.0).copied().unwrap_or(usize::MAX));
    let rest = list.split_off(seen.len().min(list.len()));
    let (tell, mut hear) = unbounded_channel();
    std::thread::spawn(move || [list, rest].iter().for_each(|part| part.par_iter().for_each(|(id, path, raw)| {
        if TURN.load(Relaxed) == me {
            if let Some(h) = read_head(*id, path, *raw) {
                let _ = tell.send(h);
            }
        }
    })));
    while let Some(h) = hear.recv().await {
        let mut part = HashMap::from([(h.id, h)]);
        tokio::time::sleep(GATHER).await;
        while let Ok(h) = hear.try_recv() {
            part.insert(h.id, h);
        }
        if TURN.load(Relaxed) != me {
            return;
        }
        for p in PHOTOS.write().iter_mut() {
            if let Some(h) = part.remove(&p.id) {
                (p.info, p.turn, p.when, p.w, p.h) = (h.info, h.turn, h.when, h.w, h.h);
                p.ver += quick(p.id).is_some() as u32; // vừa có ảnh nhỏ tạm: tải lại hình
            }
        }
    }
    crate::sift::judge(); // ảnh trùng xét theo giờ chụp, giờ mới biết
}

/// Làm ảnh nhỏ cho các ảnh chưa có.
async fn thumbs(me: u32, left: BTreeSet<u32>) {
    if left.is_empty() || TURN.load(Relaxed) != me {
        if TURN.load(Relaxed) == me {
            *THUMBS.write() = None;
        }
        return;
    }
    let (all, mut done) = (left.len(), 0);
    let photos: Arc<HashMap<u32, Photo>> = Arc::new(PHOTOS.peek().iter().filter(|p| left.contains(&p.id)).map(|p| (p.id, p.clone())).collect());
    let left = Arc::new(Mutex::new(left));
    let (tell, mut hear) = unbounded_channel();
    for n in 0..std::thread::available_parallelism().map_or(4, |n| n.get()).saturating_sub(1).clamp(1, 12) {
        let (left, photos, tell) = (left.clone(), photos.clone(), tell.clone());
        std::thread::spawn(move || loop {
            // người dùng đang chờ việc khác: chỉ một luồng làm tiếp, và chỉ làm các ảnh đang nằm trong tầm mắt
            let busy = crew::wanted();
            if busy && n > 0 {
                std::thread::sleep(GATHER);
                continue;
            }
            let id = {
                let mut l = left.lock().unwrap();
                if l.is_empty() || TURN.load(Relaxed) != me {
                    return;
                }
                let near = WISH.lock().unwrap().iter().copied().find(|i| l.contains(i));
                match near { Some(i) => l.take(&i), None if busy => None, None => l.pop_first() }
            };
            if busy && id.is_none() {
                std::thread::sleep(GATHER);
                continue;
            }
            let Some(id) = id.filter(|_| TURN.load(Relaxed) == me) else { return };
            let made = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| crew::small(&photos[&id]).ok().map(|s| (s.w as u32, s.h as u32)))).ok().flatten();
            if tell.send((id, made)).is_err() {
                return;
            }
        });
    }
    drop(tell);
    *THUMBS.write() = Some((0, all));
    while let Some(one) = hear.recv().await {
        let mut part = HashMap::from([one]);
        tokio::time::sleep(GATHER).await;
        while let Ok((i, s)) = hear.try_recv() {
            part.insert(i, s);
        }
        if TURN.load(Relaxed) != me {
            return;
        }
        done += part.len();
        for p in PHOTOS.write().iter_mut() {
            match part.get(&p.id) {
                Some(Some((w, h))) => {
                    p.ver += 1;
                    if p.w == 0 {
                        (p.w, p.h) = (*w, *h); // không phải JPG: chưa biết cỡ thật thì tạm lấy theo ảnh nhỏ để đúng tỉ lệ
                    }
                    if let Some(q) = QUICK.lock().unwrap().as_mut() {
                        q.remove(&p.id);
                    }
                }
                Some(None) => p.unread = true,
                None => {}
            }
        }
        *THUMBS.write() = Some((done, all));
    }
    *THUMBS.write() = None;
}

/// Năm ảnh hoạt động đi kèm app, để thử khi chưa có ảnh trong tay.
pub fn sample() {
    macro_rules! own {
        ($n:literal) => { ($n, include_bytes!(concat!("../../autoedit/assets/khoi_dong/", $n)).as_slice()) };
    }
    let dir = host::home().join("mau");
    let _ = fs::create_dir_all(&dir);
    for (name, d) in [own!("1_cup.jpg"), own!("2_bong.jpg"), own!("3_lau_san.jpg"), own!("4_tap_the.jpg"), own!("5_may_quay.jpg")] {
        if !dir.join(name).exists() {
            let _ = fs::write(dir.join(name), d);
        }
    }
    open(dir);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn file_time_reads_like_exif() {
        assert_eq!(stamp(0), "1970-01-01 00:00:00");
        assert_eq!(stamp(1_709_210_096), "2024-02-29 12:34:56");
        assert_eq!(stamp(1_798_185_600), "2026-12-25 08:00:00");
    }

    #[test]
    fn raw_beside_jpg_shows_once_and_card_folders_are_found() {
        let top = std::env::temp_dir().join("ces_thu_the");
        let sub = top.join("DCIM/100MSDCF");
        fs::create_dir_all(&sub).unwrap();
        for n in ["A1.JPG", "A1.ARW", "A2.ARW", ".an.jpg", "ghi_chu.txt"] {
            fs::write(sub.join(n), b"x").unwrap();
        }
        let (v, hidden) = scan(&top);
        assert_eq!((v.iter().map(|f| f.name.as_str()).collect::<Vec<_>>(), hidden), (vec!["DCIM/100MSDCF/A1.JPG", "DCIM/100MSDCF/A2.ARW"], 1));
    }
}
