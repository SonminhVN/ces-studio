//! Ingest: chép ảnh từ thẻ nhớ hoặc thư mục vào máy, cùng cách làm với autoedit/library/ingest.py của bản 1.x.
//!
//! Mỗi tấm (Shot) gồm mọi file cùng tên trong một thư mục (RAW, JPG, XMP): luôn đi cùng nhau và giữ chung một tên mới. Thẻ nhớ chỉ được đọc, không
//! bao giờ bị ghi hay xoá.
use crate::{acts, crew, folder, host, model::*, pics, settings::{tweak, SETTINGS}};
use dioxus::{core::spawn_forever, prelude::*};
use rayon::prelude::*;
use serde::{Deserialize, Serialize};
use std::{collections::{BTreeMap, BTreeSet, HashSet}, fs, io::Write, path::{Path, PathBuf}, sync::atomic::{AtomicBool, Ordering::Relaxed}, time::{Duration, UNIX_EPOCH}};

/// Các mục trong cửa sổ Ingest, nhớ cho lần sau. Tên và mặc định như bản 1.x.
#[derive(Clone, PartialEq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Plan {
    pub from: String, // disks | folders | ftp
    pub remote: String, // thư mục trên máy chủ FTP; địa chỉ máy chủ dùng chung với cửa sổ nhận ảnh từ FTP
    pub folders: Vec<String>,
    pub keep_tree: bool, // giữ nguyên thư mục con như ở nguồn
    pub into: String,    // direct | dated | named | dated_named
    pub date: String,
    pub name: String, // tên thư mục, chèn biến được
    pub dest: String,
    pub dest2_on: bool,
    pub dest2: String,
    pub lock: String, // all | locked | unlocked
    pub kind: String, // all | raw | jpg
    pub only_new: bool,
    pub rename_on: bool,
    pub rename: String,
    pub start: u32,
    pub words: String, // tên mẫu caption ghi vào ảnh, rỗng: không ghi
    pub then: String, // rỗng: để nguyên; full: FULL AUTO; còn lại: tên preset
    pub open: bool,
    pub popup: bool, // cắm thẻ là bật cửa sổ này
    pub auto: bool,  // cắm thẻ là chép luôn, không hỏi
}

impl Default for Plan {
    fn default() -> Self {
        Plan {
            from: "disks".into(), remote: "/".into(), folders: vec![], keep_tree: false, into: "dated_named".into(), date: "%Y-%m-%d".into(), name: String::new(), dest: String::new(), dest2_on: false, dest2: String::new(), lock: "all".into(),
            kind: "all".into(), only_new: true, rename_on: false, rename: "{ngay}_{so}".into(), start: 1, words: String::new(), then: String::new(), open: true, popup: true, auto: false,
        }
    }
}

pub const DATES: [(&str, &str); 4] = [("%Y%m%d", "20261225"), ("%Y-%m-%d", "2026-12-25"), ("%d-%m-%Y", "25-12-2026"), ("%Y/%m/%d", "2026 / 12 / 25")];
pub const VARS: [(&str, &str); 9] = [
    ("{ten}", "Tên file trong máy ảnh"), ("{so}", "Số thứ tự"), ("{ngay}", "Ngày chụp, 20261225"), ("{nam}", "Năm"), ("{thang}", "Tháng"), ("{ngaythang}", "Ngày trong tháng"), ("{gio}", "Giờ phút giây, 153012"),
    ("{may}", "Tên máy ảnh"), ("{thumuc}", "Thư mục chứa ảnh ở nguồn, 100MSDCF"),
];

#[derive(Clone, PartialEq, Debug)]
pub struct One {
    pub path: PathBuf,
    pub bytes: u64,
    pub time: u64, // giờ ghi file, giây
    pub ext: String,
}

/// Một tấm: các file cùng tên trong một thư mục.
#[derive(Clone, PartialEq, Debug, Default)]
pub struct Shot {
    pub stem: String,
    pub sub: String, // thư mục con tính từ nguồn
    pub files: Vec<One>,
    pub locked: bool, // đã bấm khoá (Protect) trên máy ảnh
    pub taken: String, // "2026-12-25 08:30:00"
    pub camera: String,
}

impl Shot {
    pub fn bytes(&self) -> u64 {
        self.files.iter().map(|f| f.bytes).sum()
    }
    /// File đại diện: JPG đọc thông tin nhanh hơn RAW.
    fn lead(&self) -> Option<&One> {
        self.files.iter().filter(|f| f.ext != "xmp").min_by_key(|f| pics::is_raw(&f.ext))
    }
    fn read(&mut self) {
        let Some(f) = self.lead() else { return };
        let got = ces_core::head::peek(&f.path.to_string_lossy()).map(|p| pics::shot(&p.bytes).0).unwrap_or_default();
        self.taken = if got.taken.len() >= 19 { got.taken } else { folder::stamp(f.time) };
        self.camera = got.camera;
    }
}

/// Thẻ nhớ đang cắm: (đường dẫn, tên).
pub static CARDS: GlobalSignal<Vec<(PathBuf, String)>> = Signal::global(Vec::new);
/// Thẻ đang bỏ tick trong danh sách nguồn.
pub static OFF: GlobalSignal<HashSet<PathBuf>> = Signal::global(HashSet::new);
/// Các tấm sẽ chép và số tấm đã nhập từ trước. None: đang đếm.
pub static SHOTS: GlobalSignal<Option<(Vec<Shot>, usize)>> = Signal::global(|| Some((vec![], 0)));
pub static COPYING: GlobalSignal<bool> = Signal::global(|| false);
static STOP: AtomicBool = AtomicBool::new(false);

pub fn plan() -> Plan {
    SETTINGS.read().take.clone()
}

// ------------------------------------------------------------ nguồn
/// Ổ đĩa có thư mục DCIM: thẻ nhớ, hoặc máy ảnh cắm dây.
fn cards() -> Vec<(PathBuf, String)> {
    let mut out: Vec<PathBuf> = std::env::var_os("CES_THE").map(PathBuf::from).into_iter().collect();
    if cfg!(windows) {
        out.extend((b'D'..=b'Z').map(|c| PathBuf::from(format!("{}:\\", c as char))));
    } else {
        let me = std::env::var("USER").unwrap_or_default();
        for top in ["/Volumes".to_string(), format!("/media/{me}"), format!("/run/media/{me}")] {
            out.extend(fs::read_dir(top).into_iter().flatten().flatten().map(|d| d.path()));
        }
    }
    out.into_iter().filter(|d| d.join("DCIM").is_dir()).map(|d| { let n = d.file_name().map_or_else(|| d.to_string_lossy().trim_end_matches('\\').to_string(), |n| n.to_string_lossy().into()); (d, n) }).collect()
}

/// Dò thẻ nhớ mỗi vài giây, chạy suốt đời app. Thẻ vừa cắm vào thì bật cửa sổ Ingest, chọn sẵn thẻ đó.
pub async fn watch() {
    let mut due = false; // có thẻ mới mà app đang bận hoặc đang mở hộp khác: rảnh thì mới bật
    loop {
        let now = tokio::task::spawn_blocking(cards).await.unwrap_or_default();
        let old = CARDS.peek().clone();
        if now != old {
            due = !now.is_empty() && (due || now.iter().any(|c| !old.contains(c)));
            OFF.write().retain(|d| now.iter().any(|c| c.0 == *d));
            *CARDS.write() = now;
            if *SHEET.peek() == Some(Sheet::Take) {
                due = false;
                spawn_forever(count());
            }
        }
        if due && BUSY.peek().is_none() && SHEET.peek().is_none() {
            due = false;
            let p = SETTINGS.peek().take.clone();
            if p.auto {
                tweak(|s| s.take.from = "disks".into());
                count().await;
                run();
            } else if p.popup {
                ask();
            }
        }
        tokio::time::sleep(Duration::from_secs(2)).await;
    }
}

/// Mở cửa sổ Ingest. Có thẻ đang cắm thì chọn sẵn "Thẻ nhớ".
pub fn ask() {
    if !CARDS.peek().is_empty() {
        tweak(|s| s.take.from = "disks".into());
        OFF.write().clear();
    }
    *SHEET.write() = Some(Sheet::Take);
    spawn_forever(count());
}

pub fn ask_card(d: &Path) {
    ask();
    let others = CARDS.peek().iter().filter(|c| c.0 != d).map(|c| c.0.clone()).collect();
    *OFF.write() = others;
    spawn_forever(count());
}

fn sources() -> Vec<PathBuf> {
    let p = SETTINGS.peek();
    if p.take.from == "folders" { p.take.folders.iter().map(PathBuf::from).collect() } else { CARDS.peek().iter().filter(|c| !OFF.peek().contains(&c.0)).map(|c| c.0.clone()).collect() }
}

/// Câu báo khi chưa đọc được máy chủ FTP.
pub static FTP_SAY: GlobalSignal<String> = Signal::global(String::new);

/// Mọi tấm trong thư mục đang chọn trên máy chủ. Giờ chụp chưa biết, tạm lấy giờ file; chép về rồi mới đọc giờ thật.
fn scan_ftp(h: &crate::ftp::Host, root: &str, p: &Plan) -> Result<Vec<Shot>, String> {
    let mut f = crate::ftp::connect(h).map_err(|e| crate::ftp::friendly(&e))?;
    let rows = crate::ftp::walk(&mut f, root, true, &|| true).map_err(|e| crate::ftp::friendly(&e))?;
    let mut all: BTreeMap<(String, String), Shot> = BTreeMap::new();
    for (sub, e) in rows {
        let (stem, ext) = e.name.rsplit_once('.').map(|(s, x)| (s.to_string(), x.to_lowercase())).unwrap_or_default();
        if !is_photo(&ext) || match p.kind.as_str() { "raw" => !pics::is_raw(&ext), "jpg" => pics::is_raw(&ext), _ => false } { continue }
        let s = all.entry((sub.clone(), stem.to_lowercase())).or_insert_with(|| Shot { stem: crate::ftp::safe(&stem), sub: sub.split('/').map(crate::ftp::safe).collect::<Vec<_>>().join("/"), taken: folder::stamp(e.time), ..Default::default() });
        s.files.push(One { path: PathBuf::from(crate::ftp::join(&crate::ftp::join(root, &sub), &e.name)), bytes: e.size, time: e.time, ext });
    }
    Ok(all.into_values().filter(|s| s.lead().is_some()).collect())
}

type Line = std::sync::Arc<std::sync::Mutex<Option<crate::ftp::Link>>>;
/// Tải một tấm từ máy chủ về chỗ tạm. Đứt mạng thì nối lại, tải tiếp phần thiếu. -> tấm đó, file nằm trong máy
fn pull(line: &Line, h: &crate::ftp::Host, s: &Shot) -> std::io::Result<Shot> {
    let dir = host::home().join("tam_nhap").join(&s.sub);
    fs::create_dir_all(&dir)?;
    let mut line = line.lock().unwrap_or_else(|e| e.into_inner());
    let mut out = s.clone();
    for f in &mut out.files {
        let to = dir.join(crate::ftp::safe(&f.path.file_name().unwrap_or_default().to_string_lossy()));
        let mut last = String::new();
        let mut ok = false;
        for _ in 0..3 {
            if STOP.load(Relaxed) { return Err(std::io::Error::other("đã dừng")) }
            if line.is_none() { match crate::ftp::connect(h) { Ok(l) => *line = Some(l), Err(e) => { last = crate::ftp::friendly(&e); std::thread::sleep(Duration::from_secs(1)); continue } } }
            match crate::ftp::fetch(line.as_mut().unwrap(), &f.path.to_string_lossy().replace('\\', "/"), &to, f.bytes, &|| !STOP.load(Relaxed)) {
                Ok(()) => { ok = true; break }
                Err(e) => { last = crate::ftp::friendly(&e); *line = None }
            }
        }
        if !ok { return Err(std::io::Error::other(last)) }
        f.path = to;
    }
    out.read();
    Ok(out)
}

fn ledger() -> PathBuf {
    host::home().join("da_nhap.txt")
}

fn note(f: &One) -> String {
    format!("{}|{}|{}", f.path.file_name().unwrap_or_default().to_string_lossy().to_lowercase(), f.bytes, f.time)
}

/// Đuôi file đi cùng một tấm ảnh.
pub fn is_photo(ext: &str) -> bool {
    pics::is_raw(ext) || matches!(ext, "jpg" | "jpeg" | "png" | "tif" | "tiff" | "webp" | "xmp")
}

/// Mọi tấm trong các nguồn, theo thứ tự thư mục rồi tên.
fn scan(tops: &[PathBuf], p: &Plan) -> Vec<Shot> {
    fn walk(top: &Path, dir: &Path, deep: usize, all: &mut BTreeMap<(PathBuf, String), Shot>) {
        for f in fs::read_dir(dir).into_iter().flatten().flatten() {
            let (path, Ok(m)) = (f.path(), f.metadata()) else { continue };
            if f.file_name().to_string_lossy().starts_with('.') {
                continue;
            }
            if m.is_dir() {
                if deep > 0 { walk(top, &path, deep - 1, all) }
                continue;
            }
            let ext = path.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
            if m.len() == 0 || !is_photo(&ext) {
                continue;
            }
            let time = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
            let stem = path.file_stem().unwrap_or_default().to_string_lossy().to_string();
            let s = all.entry((dir.to_path_buf(), stem.to_lowercase())).or_insert_with(|| Shot { stem, sub: dir.strip_prefix(top).unwrap_or(Path::new("")).to_string_lossy().to_string(), ..Default::default() });
            s.locked |= m.permissions().readonly() && ext != "xmp"; // thẻ nhớ ghi dấu khoá của máy ảnh bằng cờ chỉ đọc
            s.files.push(One { path, bytes: m.len(), time, ext });
        }
    }
    let mut all = BTreeMap::new();
    for top in tops {
        let dcim = top.join("DCIM");
        let top = if dcim.is_dir() { dcim } else { top.clone() };
        walk(&top, &top, 8, &mut all);
    }
    all.into_values().filter_map(|mut s| {
        s.files.retain(|f| match p.kind.as_str() { "raw" => pics::is_raw(&f.ext) || f.ext == "xmp", "jpg" => !pics::is_raw(&f.ext) && f.ext != "xmp", _ => true });
        let lock = match p.lock.as_str() { "locked" => s.locked, "unlocked" => !s.locked, _ => true };
        (lock && s.lead().is_some()).then_some(s)
    }).collect()
}

/// Đếm lại các tấm sẽ chép, ở nền. Gọi mỗi khi nguồn hoặc bộ lọc đổi.
pub async fn count() {
    static TURN: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
    let me = TURN.fetch_add(1, Relaxed) + 1;
    *SHOTS.write() = None;
    let (tops, p) = (sources(), SETTINGS.peek().take.clone());
    let (server, say) = (SETTINGS.peek().ftp_get.from.clone(), std::sync::Arc::new(std::sync::Mutex::new(String::new())));
    let tell = say.clone();
    let got = tokio::task::spawn_blocking(move || {
        let had: HashSet<String> = if p.only_new { fs::read_to_string(ledger()).unwrap_or_default().lines().map(str::to_string).collect() } else { HashSet::new() };
        let mut v = if p.from != "ftp" { scan(&tops, &p) } else if server.host.trim().is_empty() { vec![] } else { scan_ftp(&server, &p.remote, &p).unwrap_or_else(|e| { *tell.lock().unwrap() = e; vec![] }) };
        let all = v.len();
        v.retain(|s| !s.files.iter().filter(|f| f.ext != "xmp").all(|f| had.contains(&note(f))));
        let old = all - v.len();
        // giờ chụp của tấm đầu, để hiện đúng tên thư mục và tên file sẽ ra
        if let Some(s) = v.first_mut().filter(|_| p.from != "ftp") { s.read() }
        (v, old)
    }).await.unwrap_or_default();
    if TURN.load(Relaxed) == me {
        *SHOTS.write() = Some(got);
        *FTP_SAY.write() = say.lock().unwrap().clone();
    }
}

// ------------------------------------------------------------ tên thư mục, tên file
use crate::ship::plain_name as clean;

fn fill(t: &str, s: &Shot, n: usize, width: usize) -> String {
    let d: String = s.taken.chars().filter(char::is_ascii_digit).chain(std::iter::repeat('0')).take(14).collect();
    let seq = format!("{n:0width$}");
    let from = s.files.first().and_then(|f| f.path.parent()?.file_name()).map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
    let vals = [s.stem.as_str(), &seq, &d[..8], &d[..4], &d[4..6], &d[6..8], &d[8..14], if s.camera.is_empty() { "may" } else { &s.camera }, &from];
    VARS.iter().zip(vals).fold(t.to_string(), |t, (v, x)| t.replace(v.0, x))
}

/// Thư mục con trong nơi lưu mà tấm này sẽ nằm.
fn sub(s: &Shot, p: &Plan) -> PathBuf {
    let d: String = s.taken.chars().filter(char::is_ascii_digit).chain(std::iter::repeat('0')).take(8).collect();
    let (y, m, day) = (&d[..4], &d[4..6], &d[6..8]);
    let date = match p.date.as_str() { "%Y%m%d" => d.clone(), "%d-%m-%Y" => format!("{day}-{m}-{y}"), "%Y/%m/%d" => format!("{y}/{m}/{day}"), _ => format!("{y}-{m}-{day}") };
    let name = clean(&fill(&p.name, s, 1, 1));
    let first = match p.into.as_str() { "dated" => date, "named" => name, "dated_named" => format!("{date} {name}").trim().to_string(), _ => String::new() };
    let out = PathBuf::from(first);
    if p.keep_tree && !s.sub.is_empty() { out.join(&s.sub) } else { out }
}

/// Tên mới, không đuôi, của tấm thứ i (từ 0).
pub fn stem(s: &Shot, p: &Plan, i: usize, total: usize) -> String {
    if !p.rename_on || p.rename.trim().is_empty() {
        return s.stem.clone();
    }
    let first = p.start as usize;
    let width = (if first + total > 999 { 4 } else { 3 }).max((first + total.max(1) - 1).to_string().len());
    let t = clean(&fill(&p.rename, s, first + i, width));
    if t.is_empty() { s.stem.clone() } else { t }
}

pub fn base(p: &Plan) -> PathBuf {
    if !p.dest.is_empty() {
        return PathBuf::from(&p.dest);
    }
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_default().join("Pictures")
}

/// Nơi tấm đầu tiên sẽ nằm: (thư mục, tên file).
pub fn example() -> Option<(PathBuf, String)> {
    let (p, all) = (plan(), SHOTS.read());
    let v = &all.as_ref()?.0;
    let s = v.first()?;
    Some((base(&p).join(sub(s, &p)), format!("{}.{}", stem(s, &p, 0, v.len()), s.lead()?.path.extension()?.to_string_lossy())))
}

// ------------------------------------------------------------ chép
/// Tên không đụng file có sẵn cho cả nhóm file của một tấm. -> (tên, đã có đủ file y hệt ở đích)
pub fn free(dir: &Path, want: &str, files: &[One], used: &mut HashSet<PathBuf>) -> (String, bool) {
    for k in 0.. {
        let name = if k == 0 { want.to_string() } else { format!("{want}_{k}") };
        let outs: Vec<PathBuf> = files.iter().map(|f| dir.join(format!("{name}.{}", f.path.extension().unwrap_or_default().to_string_lossy()))).collect();
        let key = |p: &PathBuf| PathBuf::from(p.to_string_lossy().to_lowercase());
        if outs.iter().any(|o| used.contains(&key(o))) {
            continue;
        }
        let have: Vec<Option<bool>> = outs.iter().zip(files).map(|(o, f)| fs::metadata(o).ok().map(|m| m.len() == f.bytes)).collect();
        if have.iter().all(|h| *h == Some(true)) {
            return (name, true);
        }
        if !have.contains(&Some(false)) {
            used.extend(outs.iter().map(key)); // chưa có gì, hoặc lần trước chép dở: chép tiếp phần thiếu
            return (name, false);
        }
    }
    unreachable!()
}

/// Mẫu caption điền theo từng ảnh: {ngay}, {gio}, {file}, {may}, {stt}.
fn fill_words(t: &crate::caption::Words, s: &Shot, name: &str, n: usize) -> crate::caption::Words {
    let mut p = Photo { name: format!("{name}.jpg"), ..Default::default() };
    (p.info.taken, p.info.camera) = (s.taken.clone(), s.camera.clone());
    t.iter().map(|(k, v)| (k.clone(), crate::caption::expand(v, &p, n).trim().to_string())).filter(|w| !w.1.is_empty()).collect()
}

/// Chép một file: ghi ra tên tạm, đủ dung lượng mới đổi tên.
pub fn copy(f: &One, out: &Path) -> std::io::Result<()> {
    if fs::metadata(out).is_ok_and(|m| m.len() == f.bytes) {
        return Ok(());
    }
    let tmp = out.with_file_name(format!("{}.dang_chep", out.file_name().unwrap_or_default().to_string_lossy()));
    let mut to = fs::File::create(&tmp)?;
    let done = std::io::copy(&mut fs::File::open(&f.path)?, &mut to)?; // không dùng fs::copy: nó chép cả cờ chỉ đọc của ảnh đã khoá
    if done != f.bytes {
        let _ = fs::remove_file(&tmp);
        return Err(std::io::Error::other("chép thiếu"));
    }
    let _ = to.set_modified(UNIX_EPOCH + Duration::from_secs(f.time));
    drop(to);
    fs::rename(&tmp, out)
}

/// Mọi tấm trong thư mục theo dõi của Live Ingest, kể cả trong các thư mục con (mỗi máy ảnh một thư mục).
pub fn watch_list(d: &Path) -> Vec<Shot> {
    scan(&[d.to_path_buf()], &Plan::default())
}

/// Chép một tấm vào thư mục đang mở, không đè lên ảnh có sẵn.
pub fn bring(s: &Shot, dir: &Path) -> std::io::Result<()> {
    let (name, had) = free(dir, &s.stem, &s.files, &mut HashSet::new());
    if !had {
        for f in &s.files {
            copy(f, &dir.join(format!("{name}.{}", f.path.extension().unwrap_or_default().to_string_lossy())))?;
        }
    }
    Ok(())
}

pub fn stop() {
    STOP.store(true, Relaxed);
}

/// Chép các tấm đang liệt kê theo thiết lập trong cửa sổ Ingest.
pub fn run() {
    let (Some((shots, _)), p) = (SHOTS.peek().clone(), SETTINGS.peek().take.clone()) else { return };
    if shots.is_empty() || BUSY.peek().is_some() {
        return;
    }
    *SHEET.write() = None;
    STOP.store(false, Relaxed);
    spawn_forever(async move {
        *COPYING.write() = true;
        *BUSY.write() = Some(("Đang đọc giờ chụp".into(), 0, 0));
        let (away, server, line) = (p.from == "ftp", SETTINGS.peek().ftp_get.from.clone(), Line::default());
        let shots = tokio::task::spawn_blocking(move || {
            let mut v = shots;
            if !away { v.par_iter_mut().for_each(Shot::read) }
            v.sort_by(|a, b| (&a.taken, &a.stem).cmp(&(&b.taken, &b.stem))); // số thứ tự theo giờ chụp, kể cả khi có hai thẻ
            v
        }).await.unwrap_or_default();
        let (all, mut new, mut bad, mut used) = (shots.len(), 0, vec![], HashSet::new());
        let mut into: BTreeMap<PathBuf, usize> = BTreeMap::new();
        let mut tagged = BTreeSet::new();
        for (i, s) in shots.iter().enumerate() {
            *BUSY.write() = Some(("Đang chép ảnh vào máy".into(), i, all));
            if STOP.load(Relaxed) {
                break;
            }
            let near; // bản đã tải về chỗ tạm, nếu nguồn là máy chủ
            let from = s;
            let s = if away {
                let (line, server, one) = (line.clone(), server.clone(), s.clone());
                match crew::run(move || pull(&line, &server, &one)).await {
                    Some(Ok(n)) => { near = n; &near }
                    e => { if !STOP.load(Relaxed) { bad.push(format!("{}: {}", s.stem, e.and_then(Result::err).map_or("hết bộ nhớ".into(), |e| e.to_string()))) } continue }
                }
            } else { s };
            let dir = base(&p).join(sub(s, &p));
            let (name, had) = free(&dir, &stem(s, &p, i, all), &s.files, &mut used);
            let second = (p.dest2_on && !p.dest2.is_empty()).then(|| PathBuf::from(&p.dest2).join(sub(s, &p)));
            let (one, to, what) = (s.clone(), dir.clone(), name.clone());
            let words = SETTINGS.peek().captions.iter().find(|c| c.0 == p.words).map(|c| fill_words(&c.1, s, &name, i + 1)).filter(|w| !w.is_empty() && !had);
            let made = crew::run(move || -> std::io::Result<()> {
                for to in [Some(to), second].into_iter().flatten() {
                    fs::create_dir_all(&to)?;
                    for f in &one.files {
                        let out = to.join(format!("{what}.{}", f.path.extension().unwrap_or_default().to_string_lossy()));
                        copy(f, &out)?;
                        // ghi xong thì file to thêm; nhập lại đúng thẻ này mà bỏ tick "chưa nhập lần nào" thì ra thêm một bản
                        if let Some(w) = words.as_ref().filter(|_| f.ext != "xmp") { if pics::is_raw(&f.ext) || matches!(f.ext.as_str(), "jpg" | "jpeg") { crate::caption::write(&out, pics::is_raw(&f.ext), w).map_err(std::io::Error::other)?; } }
                    }
                }
                Ok(())
            }).await;
            match made {
                Some(Ok(())) => {
                    new += !had as usize;
                    *into.entry(dir).or_default() += 1;
                    if s.locked { tagged.insert(name.to_lowercase()); }
                    if let Ok(mut l) = fs::File::options().create(true).append(true).open(ledger()) {
                        for f in &from.files { let _ = writeln!(l, "{}", note(f)); }
                    }
                    if away { s.files.iter().for_each(|f| { let _ = fs::remove_file(&f.path); }) }
                }
                Some(Err(e)) => bad.push(format!("{}: {e}", s.stem)),
                None => bad.push("hết bộ nhớ".into()),
            }
        }
        (*BUSY.write(), *COPYING.write()) = (None, false);
        let mut say = if new == all { format!("Đã chép {new} ảnh.{}", if p.from == "disks" { " Rút thẻ được rồi." } else { "" }) } else { format!("Đã chép {new} / {all} ảnh") };
        if new < all && bad.is_empty() && !STOP.load(Relaxed) { say += ", phần còn lại đã có sẵn ở đích" }
        if into.len() > 1 { say += &format!(" Ảnh nằm trong {} thư mục theo ngày chụp.", into.len()) }
        if let Some(e) = bad.first() { say += &format!(" {} ảnh lỗi, {e}", bad.len()) }
        let most = into.into_iter().max_by_key(|d| d.1).map(|d| d.0);
        if let (true, Some(d)) = (p.open, most) {
            folder::open(d);
            // mở thư mục xong mới báo, không thì câu này bị xoá theo thư mục cũ
            for _ in 0..200 {
                tokio::time::sleep(Duration::from_millis(50)).await;
                if !PHOTOS.peek().is_empty() { break }
            }
            // ảnh đã khoá trên máy ảnh thì Tag sẵn
            PHOTOS.write().iter_mut().filter(|x| tagged.contains(&x.name.rsplit('/').next().unwrap_or("").rsplit_once('.').map_or("", |t| t.0).to_lowercase())).for_each(|x| x.flag = Flag::Tag);
            after(&p.then);
        }
        *NOTE.write() = say;
    });
}

/// Việc làm tiếp cho ảnh vừa nhập, theo lựa chọn của người dùng.
fn after(then: &str) {
    if then.is_empty() || PHOTOS.peek().is_empty() {
        return;
    }
    *PICKED.write() = shown().into_iter().collect();
    if then == "full" {
        acts::auto(3);
    } else if let Some(p) = crate::preset::find(then) {
        crate::preset::apply(targets(), &p);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn put(d: &Path, files: &[(&str, usize)]) {
        fs::create_dir_all(d).unwrap();
        files.iter().for_each(|(n, b)| fs::write(d.join(n), vec![7u8; *b]).unwrap());
    }

    #[test]
    fn card_is_only_read_and_raw_travels_with_jpg() {
        let top = std::env::temp_dir().join(format!("ces_the_{}", std::process::id()));
        let _ = fs::remove_dir_all(&top);
        put(&top.join("the/DCIM/100MSDCF"), &[("DSC1.JPG", 10), ("DSC1.ARW", 30), ("DSC2.JPG", 20), ("DSC2.xmp", 3), ("ghi_chu.txt", 5), ("le.xmp", 2)]);
        let from = [top.join("the")];
        let s = scan(&from, &Plan::default());
        assert_eq!((s.len(), s[0].files.len(), s[1].files.len()), (2, 2, 2)); // file .xmp đứng một mình thì không phải ảnh
        assert_eq!(scan(&from, &Plan { kind: "raw".into(), ..Default::default() }).len(), 1);
        assert_eq!(scan(&from, &Plan { lock: "locked".into(), ..Default::default() }).len(), 0);
        let (to, mut used) = (top.join("may"), HashSet::new());
        put(&to, &[("DSC2.JPG", 4)]);
        assert_eq!(free(&to, "DSC1", &s[0].files, &mut used), ("DSC1".into(), false));
        assert_eq!(free(&to, "DSC2", &s[1].files, &mut used), ("DSC2_1".into(), false)); // trùng tên khác ảnh: giữ cả hai
        for f in &s[0].files { copy(f, &to.join(f.path.file_name().unwrap())).unwrap() }
        assert_eq!(free(&to, "DSC1", &s[0].files, &mut HashSet::new()), ("DSC1".into(), true));
        assert!(!fs::read_dir(&to).unwrap().flatten().any(|f| f.file_name().to_string_lossy().contains("dang_chep")));
        assert_eq!(fs::read_dir(top.join("the/DCIM/100MSDCF")).unwrap().count(), 6);
        let _ = fs::remove_dir_all(&top);
    }

    #[test]
    fn folders_and_names() {
        let s = Shot { stem: "DSC_0042".into(), sub: "101MSDCF".into(), taken: "2026-12-25 05:30:12".into(), camera: "ILCE-7C".into(), ..Default::default() };
        let p = |into: &str, date: &str| Plan { into: into.into(), date: date.into(), name: "Chung kết {nam}".into(), ..Default::default() };
        assert_eq!(sub(&s, &p("dated", "%Y%m%d")), PathBuf::from("20261225"));
        assert_eq!(sub(&s, &p("dated_named", "%Y-%m-%d")), PathBuf::from("2026-12-25 Chung kết 2026"));
        assert_eq!(sub(&s, &Plan { keep_tree: true, ..p("dated", "%Y/%m/%d") }), PathBuf::from("2026/12/25/101MSDCF"));
        assert_eq!(sub(&s, &p("direct", "")), PathBuf::new());
        let r = Plan { rename_on: true, rename: "{ngay}_{gio}_{so}_{may}".into(), start: 8, ..Default::default() };
        assert_eq!((stem(&s, &r, 1, 50), stem(&s, &r, 1, 2000), stem(&s, &Plan::default(), 1, 50)), ("20261225_053012_009_ILCE-7C".into(), "20261225_053012_0009_ILCE-7C".into(), "DSC_0042".into()));
    }
}
