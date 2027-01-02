//! Bản máy tính: mở một thư mục ảnh. Ảnh nằm nguyên chỗ cũ; app chỉ đọc. Hiện danh sách ngay, rồi ở nền: đọc thông số chụp và ảnh nhỏ mà máy ảnh
//! nhúng sẵn, sau đó làm bản nhỏ nét hơn, phần đang nhìn thấy đi trước. Mở thư mục khác thì việc nền của thư mục cũ tự dừng.
use crate::{crew, host, look, model::*, old::{self, Books}, pics::{self, Pic}, settings, shelf, sift::RULES, take, taste, team::{Team, TEAM}};
use ces_core::cull::Rules;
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
pub fn stamp(t: u64) -> String {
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

/// Một file ảnh trong thư mục top. None: không phải ảnh, hoặc rỗng.
fn found(top: &Path, path: &Path, m: &fs::Metadata) -> Option<Found> {
    let ext = path.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
    ((FLAT.contains(&ext.as_str()) || pics::is_raw(&ext)) && m.len() > 0).then(|| {
        let changed = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
        Found { name: path.strip_prefix(top).unwrap_or(path).to_string_lossy().replace('\\', "/"), path: path.to_string_lossy().into(), ext, bytes: m.len(), changed }
    })
}

fn scan(top: &Path, skip: &Path) -> (Vec<Found>, usize) {
    // cả thư mục con như bản 1.x, trừ nơi app xuất ảnh ra
    fn walk(top: &Path, dir: &Path, skip: &Path, deep: usize, out: &mut Vec<Found>) {
        for f in fs::read_dir(dir).into_iter().flatten().flatten() {
            let (path, name) = (f.path(), f.file_name().to_string_lossy().to_string());
            let Ok(m) = f.metadata() else { continue };
            if name.starts_with('.') {
                continue;
            }
            if m.is_dir() {
                if deep > 0 && !matches!(name.as_str(), "Xuat" | "_XUAT") && path != skip { walk(top, &path, skip, deep - 1, out) }
                continue;
            }
            out.extend(found(top, &path, &m));
        }
    }
    let mut out = vec![];
    walk(top, top, skip, 12, &mut out);
    // máy chụp RAW + JPG: mỗi tấm hiện một lần, bằng file JPG
    let stem = |f: &Found| f.path[..f.path.len() - f.ext.len()].to_lowercase();
    let flat: BTreeSet<String> = out.iter().filter(|f| f.ext == "jpg" || f.ext == "jpeg").map(stem).collect();
    let all = out.len();
    out.retain(|f| !(pics::is_raw(&f.ext) && flat.contains(&stem(f))));
    out.sort_by(|a, b| a.name.cmp(&b.name));
    let hidden = all - out.len();
    (out, hidden)
}

/// Thư mục xuất do người dùng tự chọn. Nằm trong thư mục ảnh thì ảnh xuất ra không quay lại lưới.
fn out_dir() -> PathBuf {
    let s = settings::SETTINGS.peek();
    PathBuf::from(if s.out.place == "folder" { s.out.folder.as_str() } else { "" })
}

// ------------------------------------------------------------ sổ của từng thư mục
#[derive(Serialize, Deserialize, Default, Clone)]
#[serde(default)]
struct Book {
    dir: String,
    old: bool, // đã lấy công việc của bản 1.x
    ticks: Option<Ticks>, // None: chưa lọc lần nào
    photos: Vec<shelf::Line>,
}

/// Các ô tích ở mục Lọc tự động của một thư mục. Ảnh nào bị loại được tính lại từ điểm AI và các ô này, nên mở lại phải đặt đúng như lúc đóng.
#[derive(Serialize, Deserialize, Default, Clone)]
#[serde(default)]
struct Ticks {
    #[serde(with = "settings::RulesDef")]
    rules: Rules,
    want: Want,
    team: Team,
}

fn book(dir: &Path) -> PathBuf {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    dir.to_string_lossy().bytes().for_each(|b| h = (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
    host::home().join("so").join(format!("{h:016x}.json"))
}

/// Ghi sổ rồi mới trả lời, cho lúc sắp thoát.
pub fn keep() {
    if let Some(t) = save() {
        let _ = t.join();
    }
}

/// Những dòng trong sổ của thư mục đang mở mà lần này không thấy ảnh (ổ mạng đứt, thẻ rút ra): giữ lại, ghi trả vào sổ.
/// Kèm old và ticks của sổ. None: thư mục chưa đọc xong, sổ của nó chưa được đụng tới, kẻo lưới còn trống mà ghi đè mất công việc cũ.
static REST: Mutex<Option<Book>> = Mutex::new(None);

/// Ghi sổ ở luồng phụ. Ghi ra file tạm rồi đổi tên: mất điện giữa chừng thì sổ cũ vẫn còn.
pub fn save() -> Option<std::thread::JoinHandle<()>> {
    let dir = FOLDER.peek().clone()?;
    let mut b = REST.lock().unwrap().clone()?;
    settings::tweak(|s| s.rules = RULES.peek().clone());
    if PHOTOS.peek().iter().any(|p| p.report.is_some()) {
        b.ticks = Some(Ticks { rules: RULES.peek().clone(), want: WANT.peek().clone(), team: TEAM.peek().clone() });
    }
    let had: Vec<shelf::Line> = PHOTOS.peek().iter().filter(|p| p.flag != Flag::None || p.stars > 0 || p.label > 0 || p.spare || p.report.is_some() || !p.edit.is_plain() || !p.snaps.is_empty() || p.sent > 0 || p.quick || p.pile > 0 || !p.cols.is_empty() || p.past.len() > 1).map(shelf::line).collect();
    b.photos.extend(had);
    b.dir = dir.to_string_lossy().into();
    static LAST: Mutex<()> = Mutex::new(());
    Some(std::thread::spawn(move || {
        let _one = LAST.lock();
        let real = book(&dir);
        let _ = fs::create_dir_all(real.parent().unwrap());
        let tmp = real.with_extension("tmp");
        if serde_json::to_vec(&b).is_ok_and(|b| fs::write(&tmp, b).is_ok()) {
            let _ = fs::rename(tmp, real);
        }
    }))
}

/// Ảnh vừa được chuyển sang thư mục khác: ghi sao, cờ, chỉnh sửa của nó vào sổ của thư mục đó.
pub fn hand_over(list: &[Photo]) {
    let mut by: HashMap<PathBuf, Vec<shelf::Line>> = HashMap::new();
    for p in list {
        by.entry(Path::new(&p.path).parent().unwrap_or(Path::new("")).to_path_buf()).or_default().push(shelf::line(p));
    }
    for (dir, lines) in by {
        let to = book(&dir);
        let mut b: Book = fs::read(&to).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        b.dir = dir.to_string_lossy().into();
        b.photos.retain(|o| !lines.iter().any(|l| l.name == o.name));
        b.photos.extend(lines);
        let _ = fs::create_dir_all(to.parent().unwrap());
        let _ = serde_json::to_vec(&b).map(|b| fs::write(to, b));
    }
}

// ------------------------------------------------------------ mở thư mục
/// Rời thư mục đang mở: ghi sổ, dừng việc nền của nó, dọn lưới. -> số thứ tự cho thư mục kế, luồng đang ghi sổ.
fn leave() -> (u32, Option<std::thread::JoinHandle<()>>) {
    let saved = save();
    *REST.lock().unwrap() = None;
    taste::new_folder();
    let me = TURN.fetch_add(1, Relaxed) + 1;
    PHOTOS.write().clear();
    crate::team::clear();
    crate::sift::BACK.write().clear();
    PICKED.write().clear();
    *NOW.write() = None;
    *PAGE.write() = Page::Grid;
    *SHOW.write() = Show::All;
    FIND.write().clear();
    look::LARGE.write().clear();
    look::SHARP.write().clear();
    *THUMBS.write() = None;
    shelf::unlink_all();
    *QUICK.lock().unwrap() = Some(HashMap::new());
    (me, saved)
}

pub fn close() {
    let busy = BUSY.peek().clone();
    if let Some((what, ..)) = busy {
        *NOTE.write() = format!("{what}: xong rồi hãy đóng thư mục");
    } else if FOLDER.peek().is_some() {
        if *LIVE.peek() {
            live_on(false);
        }
        crate::desk::wire::stop_all();
        leave();
        *FOLDER.write() = None;
        *PAIRS.write() = 0;
        *NOTE.write() = "Đã đóng thư mục".into();
    }
}

pub fn open(dir: PathBuf) {
    let (me, saved) = leave();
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
        let (at, skip) = (dir.clone(), out_dir());
        let got = crew::run(move || {
            let (found, hidden) = scan(&at, &skip);
            let _ = saved.map(|t| t.join()); // mở lại chính thư mục vừa rời: đợi sổ ghi xong
            let b: Book = fs::read(book(&at)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
            let mut known: HashMap<(String, u64), shelf::Line> = b.photos.into_iter().map(|l| ((l.name.clone(), l.bytes), l)).collect();
            let mut photos: Vec<(Photo, bool)> = found.into_iter().enumerate().map(|(i, f)| {
                let id = first + i as u32;
                shelf::link(id, &f.path, f.bytes, f.changed);
                let line = known.remove(&(f.name.clone(), f.bytes));
                let mut p = Photo { id, raw: pics::is_raw(&f.ext), path: f.path, name: f.name, ext: f.ext, bytes: f.bytes, saved: stamp(f.changed), turn: 1, ver: 1, ..Default::default() };
                if let Some(l) = &line {
                    shelf::recall(&mut p, l);
                }
                let made = shelf::file(id, "_s.jpg").exists();
                (p, made)
            }).collect();
            // lần đầu mở ở bản này: lấy cờ, sao, chỉnh màu làm ở bản 1.x cho những ảnh chưa đụng tới ở đây
            let from = if b.old { None } else { Books::find(photos.iter().map(|p| &p.0)) };
            let got = from.as_ref().map(|b| photos.iter_mut().filter(|p| !old::touched(&p.0)).filter_map(|p| b.give(&mut p.0)).collect::<Vec<bool>>());
            photos.iter().filter(|p| p.0.edit.is_plain()).for_each(|p| { let _ = fs::remove_file(shelf::file(p.0.id, "_e.jpg")); });
            (photos, hidden, Book { old: b.old || from.is_some(), ticks: b.ticks, photos: known.into_values().collect(), ..Default::default() }, got.unwrap_or_default())
        })
        .await;
        *BUSY.write() = None;
        let Some((all, hidden, rest, old)) = got.filter(|_| TURN.load(Relaxed) == me) else { return };
        *shelf::NEXT.write() = first + all.len() as u32;
        *PAIRS.write() = hidden;
        *NOTE.write() = if all.is_empty() { "Không thấy ảnh nào trong thư mục này".into() } else if old.is_empty() { format!("{} ảnh", all.len()) } else { old_note(&old) };
        let left: BTreeSet<u32> = all.iter().filter(|p| !p.1).map(|p| p.0.id).collect();
        let stale: Vec<u32> = all.iter().filter(|p| !p.0.edit.is_plain() && !shelf::file(p.0.id, "_e.jpg").exists()).map(|p| p.0.id).collect();
        crate::team::clear();
        *PHOTOS.write() = all.into_iter().map(|p| p.0).collect();
        if let Some(t) = rest.ticks.clone() {
            (*RULES.write(), *WANT.write(), *TEAM.write()) = (t.rules, t.want, t.team);
        }
        *REST.lock().unwrap() = Some(rest);
        crate::sift::judge();
        if TEAM.peek().on {
            spawn_forever(crate::team::again());
        }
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

fn old_note(got: &[bool]) -> String {
    let lost = got.iter().filter(|l| **l).count();
    format!("Đã lấy cờ, sao, chỉnh màu của {} ảnh từ bản 1.x{}", got.len(), if lost > 0 { format!(". {lost} ảnh dùng Preset màu hoặc Profile riêng của bản đó: màu có thể khác, hãy xem lại") } else { String::new() })
}

/// Lấy lại công việc của bản 1.x, đè lên cờ, sao, chỉnh màu đang có; bản chỉnh trước đó còn trong History.
pub fn bring_old() {
    let me = TURN.load(Relaxed);
    *BUSY.write() = Some(("Đang đọc sổ của bản 1.x".into(), 0, 0));
    spawn_forever(async move {
        let mut all = PHOTOS.peek().clone();
        let got = crew::run(move || {
            let b = Books::find(all.iter())?;
            let mut lost = vec![];
            all.retain_mut(|p| b.give(p).map(|l| lost.push(l)).is_some());
            Some((all, lost))
        }).await.flatten();
        *BUSY.write() = None;
        if TURN.load(Relaxed) != me { return }
        let Some((new, lost)) = got.filter(|g| !g.1.is_empty()) else { *NOTE.write() = "Thư mục này chưa làm gì ở bản 1.x".into(); return };
        let ids: Vec<u32> = new.iter().map(|p| p.id).collect();
        let mut by: HashMap<u32, Photo> = new.into_iter().map(|p| (p.id, p)).collect();
        PHOTOS.write().iter_mut().for_each(|p| if let Some(n) = by.remove(&p.id) { *p = n });
        if let Some(r) = REST.lock().unwrap().as_mut() { r.old = true }
        crate::sift::judge();
        *NOTE.write() = old_note(&lost);
        crew::refresh(ids).await;
    });
}

// ------------------------------------------------------------ Live Ingest: ảnh mới tự vào app
pub static LIVE: GlobalSignal<bool> = Signal::global(|| false);
/// Số ảnh Live Ingest đã đưa vào từ lúc bật.
pub static LIVED: GlobalSignal<usize> = Signal::global(|| 0);
/// Ảnh đang được đổ thẳng vào thư mục đang mở (FTP, máy ảnh): khỏi xem thư mục theo dõi.
static POURED: GlobalSignal<bool> = Signal::global(|| false);

/// Thư mục sắp có ảnh đổ vào: tạo nếu chưa có, mở trong app, bật Live Ingest.
pub fn pour_into(dir: &Path) -> Result<(), String> {
    fs::create_dir_all(dir).map_err(|e| format!("Không tạo được thư mục {}: {e}", dir.display()))?;
    if !FOLDER.peek().as_ref().is_some_and(|f| dir.starts_with(f)) {
        open(dir.to_path_buf());
    }
    *POURED.write() = true;
    *LIVED.write() = 0;
    *LIVE.write() = true;
    Ok(())
}

/// Các tấm trong thư mục theo dõi không lấy nữa: có sẵn từ trước lúc bật, hoặc đã chép.
static PASSED: Mutex<BTreeSet<PathBuf>> = Mutex::new(BTreeSet::new());

/// Thư mục theo dõi riêng, khi nó khác thư mục đang mở và người dùng chọn chép ảnh sang.
fn inbox() -> Option<PathBuf> {
    if *POURED.peek() {
        return None;
    }
    let s = settings::SETTINGS.peek();
    let d = PathBuf::from(&s.live_dir);
    (s.live_copy && !s.live_dir.is_empty() && FOLDER.peek().as_ref() != Some(&d)).then_some(d)
}

pub fn live_on(on: bool) {
    let (dir, copy, old) = { let s = settings::SETTINGS.peek(); (s.live_dir.clone(), s.live_copy, s.live_old) };
    if on && !dir.is_empty() && !Path::new(&dir).is_dir() {
        *NOTE.write() = format!("Không thấy thư mục theo dõi: {dir}");
        return;
    }
    *POURED.write() = false;
    let here = FOLDER.peek().clone();
    if on && !dir.is_empty() && here.as_deref() != Some(Path::new(&dir)) && (!copy || here.is_none()) {
        open(PathBuf::from(&dir)); // làm việc thẳng trong thư mục theo dõi, như bản 1.x
    }
    if on && here.is_none() && dir.is_empty() {
        return;
    }
    *LIVED.write() = 0;
    PASSED.lock().unwrap().clear();
    if let Some(d) = inbox().filter(|_| on) {
        if !old {
            *PASSED.lock().unwrap() = take::watch_list(&d).into_iter().flat_map(|s| s.files).map(|f| f.path).collect();
        }
    }
    *LIVE.write() = on;
    *NOTE.write() = if on { "Live Ingest đang chạy: ảnh mới sẽ tự hiện lên lưới".into() } else { "Đã tắt Live Ingest".into() };
}

/// Chép các tấm mới trong thư mục theo dõi vào thư mục đang mở. Chỉ đọc thư mục theo dõi. last: dung lượng ở lần nhìn trước.
async fn collect(from: PathBuf, to: PathBuf, last: &mut HashMap<PathBuf, u64>) {
    let shots = tokio::task::spawn_blocking(move || take::watch_list(&from)).await.unwrap_or_default();
    let fresh: Vec<take::Shot> = shots.into_iter().filter(|s| s.files.iter().any(|f| !PASSED.lock().unwrap().contains(&f.path))).collect();
    let now: HashMap<PathBuf, u64> = fresh.iter().flat_map(|s| s.files.iter().map(|f| (f.path.clone(), f.bytes))).collect();
    let ready: Vec<take::Shot> = fresh.into_iter().filter(|s| s.files.iter().all(|f| last.get(&f.path) == Some(&f.bytes))).collect();
    *last = now;
    for s in ready {
        let (one, dir) = (s.clone(), to.clone());
        match crew::run(move || take::bring(&one, &dir)).await {
            Some(Ok(())) => PASSED.lock().unwrap().extend(s.files.into_iter().map(|f| f.path)),
            Some(Err(e)) => *NOTE.write() = format!("Live Ingest chưa chép được {}: {e}", s.stem), // lần nhìn sau thử lại
            None => {}
        }
    }
}

/// Vài giây nhìn lại thư mục một lần. Ảnh nào mà dung lượng đứng yên qua hai lần nhìn mới lấy: file đang chép dở thì chờ.
pub async fn live() {
    let mut last: HashMap<String, u64> = HashMap::new();
    let mut box_last: HashMap<PathBuf, u64> = HashMap::new();
    loop {
        tokio::time::sleep(Duration::from_millis(1500)).await;
        if *LIVE.peek() && BUSY.peek().is_none() {
            let to = FOLDER.peek().clone();
            if let (Some(from), Some(to)) = (inbox(), to) {
                collect(from, to, &mut box_last).await;
            }
        }
        let Some(dir) = FOLDER.peek().clone().filter(|_| *LIVE.peek() && BUSY.peek().is_none() && THUMBS.peek().is_none()) else { continue };
        let (me, skip) = (TURN.load(Relaxed), out_dir());
        let found = tokio::task::spawn_blocking(move || scan(&dir, &skip).0).await.unwrap_or_default();
        let have: BTreeSet<String> = PHOTOS.peek().iter().map(|p| p.path.clone()).collect();
        let fresh: Vec<Found> = found.into_iter().filter(|f| !have.contains(&f.path)).collect();
        let still = |f: &Found| last.get(&f.path) == Some(&f.bytes);
        let now: HashMap<String, u64> = fresh.iter().map(|f| (f.path.clone(), f.bytes)).collect();
        let ready: Vec<Found> = fresh.into_iter().filter(still).collect();
        last = now;
        if ready.is_empty() || TURN.load(Relaxed) != me {
            continue;
        }
        let Some(ids) = adopt(me, ready).await else { continue };
        *LIVED.write() += ids.len();
        if crate::desk::tether::on() {
            crate::desk::tether::arrived(ids);
            continue;
        }
        let then = settings::SETTINGS.peek().live_then.clone();
        *NOTE.write() = format!("Live Ingest: {} ảnh mới", ids.len());
        if then == "full" {
            crate::acts::auto_for(ids, 3);
        } else if let Some(p) = crate::preset::find(&then) {
            crate::preset::apply(ids, &p);
        }
    }
}

/// Đưa các file vừa có thêm vào lưới, làm ảnh nhỏ. None: người dùng đã sang thư mục khác.
async fn adopt(me: u32, ready: Vec<Found>) -> Option<Vec<u32>> {
    let first = *shelf::NEXT.peek();
    *shelf::NEXT.write() = first + ready.len() as u32;
    let new = crew::run(move || ready.into_par_iter().enumerate().map(|(i, f)| {
            let id = first + i as u32;
            shelf::link(id, &f.path, f.bytes, f.changed);
            let raw = pics::is_raw(&f.ext);
            let mut p = Photo { id, raw, path: f.path, name: f.name, ext: f.ext, bytes: f.bytes, saved: stamp(f.changed), turn: 1, ver: 1, ..Default::default() };
            if let Some(h) = read_head(id, &p.path, raw) {
                (p.info, p.turn, p.when, p.w, p.h) = (h.info, h.turn, h.when, h.w, h.h);
            }
            p
        }).collect::<Vec<_>>()).await.unwrap_or_default();
    if TURN.load(Relaxed) != me {
        return None;
    }
    let ids: Vec<u32> = new.iter().map(|p| p.id).collect();
    let empty = PHOTOS.peek().is_empty();
    PHOTOS.write().extend(new);
    if empty {
        pick(ids[0]);
    }
    crate::sift::judge();
    thumbs(me, ids.iter().copied().collect()).await;
    Some(ids)
}

/// Các file app vừa tạo: hiện ngay trong lưới nếu nằm trong thư mục đang mở. -> số của từng ảnh
pub async fn bring_in(files: Vec<PathBuf>) -> Vec<u32> {
    let Some(top) = FOLDER.peek().clone() else { return vec![] };
    let have = |f: &PathBuf| PHOTOS.peek().iter().any(|p| Path::new(&p.path) == f);
    let list: Vec<Found> = files.iter().filter(|f| f.starts_with(&top) && !have(f)).filter_map(|f| found(&top, f, &fs::metadata(f).ok()?)).collect();
    if list.is_empty() { vec![] } else { adopt(TURN.load(Relaxed), list).await.unwrap_or_default() }
}

/// Theo dõi một ảnh app khác đang sửa: file được lưu đè thì đọc lại, cờ, sao, stack giữ nguyên.
pub async fn follow(mut id: u32) {
    let me = TURN.load(Relaxed);
    let look = |f: &str| fs::metadata(f).ok().map(|m| (m.len(), m.modified().ok()));
    let Some(path) = photo(id).map(|p| p.path) else { return };
    let (mut had, mut last) = (look(&path), look(&path));
    loop {
        tokio::time::sleep(Duration::from_secs(1)).await;
        if TURN.load(Relaxed) != me || photo(id).is_none() { return }
        let now = look(&path);
        // hai lần nhìn liền nhau như nhau mới là app kia ghi xong
        if now.is_some() && now != had && now == last {
            had = now;
            let (Some(old), Some(top)) = (photo(id), FOLDER.peek().clone()) else { return };
            let Some(f) = fs::metadata(&path).ok().and_then(|m| found(&top, Path::new(&path), &m)) else { continue };
            let Some(new) = adopt(me, vec![f]).await.and_then(|v| v.first().copied()) else { return };
            let seen = *NOW.peek() == Some(id);
            crate::model::change(&[new], |p| (p.flag, p.stars, p.label, p.pile, p.head, p.quick, p.cols) = (old.flag, old.stars, old.label, old.pile, old.head, old.quick, old.cols.clone()));
            PHOTOS.write().retain(|p| p.id != id);
            if seen { pick(new) }
            id = new;
        }
        last = now;
    }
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

    /// Đo việc đọc thông số chụp của cả một thư mục: CES_DOC=thu_muc cargo test --release do_doc -- --nocapture
    #[test]
    fn do_doc() {
        let Ok(d) = std::env::var("CES_DOC") else { return };
        let t = std::time::Instant::now();
        let all = scan(Path::new(&d), Path::new("")).0;
        println!("liệt kê {} file: {} ms", all.len(), t.elapsed().as_millis());
        *QUICK.lock().unwrap() = Some(HashMap::new());
        for _ in 0..2 {
            let t = std::time::Instant::now();
            let n = all.par_iter().enumerate().filter_map(|(i, f)| read_head(i as u32, &f.path, false)).count();
            println!("đọc thông số {n} ảnh: {} ms", t.elapsed().as_millis());
        }
    }

    #[test]
    fn raw_beside_jpg_shows_once_and_card_folders_are_found() {
        let top = std::env::temp_dir().join("ces_thu_the");
        let sub = top.join("DCIM/100MSDCF");
        fs::create_dir_all(&sub).unwrap();
        for n in ["A1.JPG", "A1.ARW", "A2.ARW", ".an.jpg", "ghi_chu.txt"] {
            fs::write(sub.join(n), b"x").unwrap();
        }
        let (v, hidden) = scan(&top, Path::new(""));
        assert_eq!((v.iter().map(|f| f.name.as_str()).collect::<Vec<_>>(), hidden), (vec!["DCIM/100MSDCF/A1.JPG", "DCIM/100MSDCF/A2.ARW"], 1));
    }
}
