//! Máy chủ FTP / FTPS: xem thư mục, nhận ảnh về máy, gửi ảnh lên. Cùng cách làm với bản 1.x (library/ftp_in.py, ftpup.py).
//! Khi nhận thì chỉ đọc, không xoá hay sửa gì trên máy chủ. Ảnh tải vào tên tạm .part, đủ rồi mới đổi tên nên lưới không thấy ảnh dở.
use crate::{host, pics};
use serde::{Deserialize, Serialize};
use std::{
    collections::{HashMap, HashSet, VecDeque},
    fs, io::{self, Read, Write},
    net::{TcpStream, ToSocketAddrs},
    path::{Path, PathBuf},
    sync::{atomic::{AtomicBool, Ordering::Relaxed}, Arc, Mutex},
    time::{Duration, UNIX_EPOCH},
};
use suppaftp::{list::{File, ListParser}, types::FileType, ActivePeerCheck, Encoding, FtpError, Mode, NativeTlsConnector, Status};
pub use suppaftp::NativeTlsFtpStream as Link;

const WAIT: Duration = Duration::from_secs(20);
const DEPTH: usize = 12; // số cấp thư mục con: liên kết vòng trên máy chủ không làm đi mãi
pub const SPARE: u64 = 300_000_000; // chừa lại trên ổ đích

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Host {
    pub host: String,
    pub port: u16,
    pub user: String,
    pub password: String,
    pub tls: bool,
    pub loose: bool, // chấp nhận chứng chỉ tự ký
    pub passive: bool,
}
impl Default for Host {
    fn default() -> Self {
        Host { host: String::new(), port: 21, user: String::new(), password: String::new(), tls: false, loose: false, passive: true }
    }
}

#[derive(Clone, PartialEq, Debug)]
pub struct Entry {
    pub name: String,
    pub dir: bool,
    pub size: u64,
    pub time: u64, // giờ sửa, giây; 0: máy chủ không cho biết
}

/// Tên file theo UTF-8; byte nào của máy chủ cũ không phải UTF-8 thì cất trong vùng ký tự riêng, gửi trả đúng byte đó.
#[derive(Debug)]
struct Names;
const ODD: u32 = 0xF700;
impl Encoding for Names {
    fn decode(&self, mut b: &[u8]) -> String {
        let mut s = String::new();
        loop {
            match std::str::from_utf8(b) {
                Ok(t) => return s + t,
                Err(e) => {
                    let (good, rest) = b.split_at(e.valid_up_to());
                    s += std::str::from_utf8(good).unwrap();
                    s.push(char::from_u32(ODD + rest[0] as u32).unwrap());
                    b = &rest[1..];
                }
            }
        }
    }
    fn encode(&self, text: &str) -> io::Result<Vec<u8>> {
        let mut out = vec![];
        for c in text.chars() {
            if (ODD..ODD + 256).contains(&(c as u32)) { out.push((c as u32 - ODD) as u8) } else { out.extend(c.encode_utf8(&mut [0; 4]).as_bytes()) }
        }
        Ok(out)
    }
}

/// Tên để hiện ra: byte lạ thì coi là chữ Latin-1.
pub fn readable(name: &str) -> String {
    name.chars().map(|c| if (ODD..ODD + 256).contains(&(c as u32)) { char::from((c as u32 - ODD) as u8) } else { c }).collect()
}

/// Tên file trên máy chủ -> tên an toàn trên mọi hệ điều hành, không thể thoát ra ngoài thư mục đích.
pub fn safe(name: &str) -> String {
    let s: String = readable(name).chars().map(|c| if "/\\:*?\"<>|".contains(c) || c.is_control() { '_' } else { c }).collect();
    let s = s.trim().trim_end_matches(['.', ' ']);
    let stem = s.split('.').next().unwrap_or("").to_lowercase();
    let held = matches!(stem.as_str(), "con" | "prn" | "aux" | "nul") || (stem.len() == 4 && (stem.starts_with("com") || stem.starts_with("lpt")) && stem.ends_with(|c: char| c.is_ascii_digit() && c != '0'));
    if s.is_empty() { "anh".into() } else if held || s.starts_with('.') { format!("_{}", s.trim_start_matches('.')) } else { s.into() }
}

/// Ảnh, hoặc file .xmp đi kèm.
pub fn wanted(name: &str) -> bool {
    let e = name.rsplit_once('.').map_or(String::new(), |t| t.1.to_lowercase());
    matches!(e.as_str(), "jpg" | "jpeg" | "png" | "tif" | "tiff" | "webp" | "xmp" | "heic" | "heif") || pics::is_raw(&e)
}

/// Lỗi mạng / FTP -> câu người dùng hiểu được.
pub fn friendly(e: &FtpError) -> String {
    match e {
        FtpError::UnexpectedResponse(r) if r.status == Status::NotLoggedIn => "sai tài khoản hoặc mật khẩu".into(),
        FtpError::UnexpectedResponse(r) if r.status == Status::FileUnavailable => "máy chủ không cho phép, hoặc thư mục không còn".into(),
        FtpError::UnexpectedResponse(r) => String::from_utf8_lossy(&r.body).trim().to_string(),
        FtpError::SecureError(_) => "không lập được kết nối mã hoá (FTPS). Máy chủ dùng chứng chỉ tự ký thì tích “Chấp nhận chứng chỉ tự ký”".into(),
        FtpError::ConnectionError(e) => match e.kind() {
            io::ErrorKind::TimedOut | io::ErrorKind::WouldBlock => "máy chủ không trả lời".into(),
            io::ErrorKind::ConnectionRefused => "máy chủ từ chối kết nối, kiểm tra lại địa chỉ và cổng".into(),
            io::ErrorKind::UnexpectedEof | io::ErrorKind::ConnectionReset | io::ErrorKind::ConnectionAborted | io::ErrorKind::BrokenPipe => "máy chủ ngắt kết nối".into(),
            _ => e.to_string(),
        },
        e => e.to_string(),
    }
}

fn odd(e: io::Error) -> FtpError {
    FtpError::ConnectionError(e)
}

/// Lỗi vì đường truyền (thử lại được), khác với máy chủ trả lời là không.
fn network(e: &FtpError) -> bool {
    !matches!(e, FtpError::UnexpectedResponse(_))
}

pub fn connect(h: &Host) -> Result<Link, FtpError> {
    if h.host.trim().is_empty() {
        return Err(odd(io::Error::other("chưa nhập địa chỉ máy chủ")));
    }
    let at = (h.host.trim(), h.port).to_socket_addrs().ok().and_then(|mut a| a.next()).ok_or_else(|| odd(io::Error::other("không tìm thấy máy chủ, kiểm tra lại địa chỉ và mạng")))?;
    let dial = |a| -> Result<TcpStream, FtpError> {
        let s = TcpStream::connect_timeout(&a, WAIT).map_err(odd)?;
        s.set_read_timeout(Some(WAIT)).and_then(|_| s.set_write_timeout(Some(WAIT))).map_err(odd)?;
        Ok(s)
    };
    let mut f = Link::connect_with_stream(dial(at)?)?;
    f.set_encoding(Names);
    if h.tls {
        let tls = suppaftp::native_tls::TlsConnector::builder().danger_accept_invalid_certs(h.loose).danger_accept_invalid_hostnames(h.loose).build().map_err(|e| FtpError::SecureError(e.to_string()))?;
        f = f.into_secure(NativeTlsConnector::from(tls), h.host.trim())?;
    }
    f = f.passive_stream_builder(dial);
    f.set_passive_nat_workaround(true);
    f.set_active_peer_check(ActivePeerCheck::ControlPeer);
    f.set_mode(if h.passive { Mode::Passive } else { Mode::Active });
    f.login(if h.user.is_empty() { "anonymous" } else { h.user.as_str() }, h.password.as_str())?;
    let _ = f.opts("UTF8", Some("ON"));
    f.transfer_type(FileType::Binary)?;
    Ok(f)
}

/// Thư mục trước, rồi tới file, theo tên.
pub fn list(f: &mut Link, dir: &str) -> Result<Vec<Entry>, FtpError> {
    f.cwd(if dir.is_empty() { "/" } else { dir })?;
    let rows: Vec<File> = match f.mlsd(None) {
        Ok(v) => v.iter().filter(|l| !l.to_lowercase().contains("type=cdir") && !l.to_lowercase().contains("type=pdir")).filter_map(|l| ListParser::parse_mlsd(l).ok()).collect(),
        Err(FtpError::UnexpectedResponse(_)) => f.list(None)?.iter().filter_map(|l| ListParser::parse_posix(l).or_else(|_| ListParser::parse_dos(l)).ok()).collect(), // máy chủ cũ không có MLSD
        Err(e) => return Err(e),
    };
    let mut v: Vec<Entry> = rows.iter().map(|r| Entry { name: r.name().into(), dir: r.is_directory() || r.is_symlink(), size: r.size() as u64, time: r.modified().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs()) }).filter(|e| !matches!(e.name.as_str(), "" | "." | "..") && !e.name.contains(['/', '\0', '\r', '\n'])).collect();
    v.sort_by_key(|e| (!e.dir, e.name.to_lowercase()));
    Ok(v)
}

pub fn join(a: &str, b: &str) -> String {
    if b.is_empty() { a.into() } else { format!("{}/{b}", a.trim_end_matches('/')) }
}

/// Mọi ảnh trong một thư mục: (thư mục con, file). Thư mục con không đọc được thì bỏ qua, lấy các thư mục khác.
pub fn walk(f: &mut Link, root: &str, deep: bool, go: &dyn Fn() -> bool) -> Result<Vec<(String, Entry)>, FtpError> {
    let (mut todo, mut out) = (vec![String::new()], vec![]);
    while let Some(sub) = todo.pop().filter(|_| go()) {
        let rows = match list(f, &join(root, &sub)) {
            Ok(r) => r,
            Err(e) if sub.is_empty() || network(&e) => return Err(e),
            Err(_) => continue,
        };
        for e in rows.into_iter().filter(|e| !e.name.starts_with('.')) {
            if e.dir {
                if deep && sub.matches('/').count() < DEPTH { todo.push(if sub.is_empty() { e.name } else { format!("{sub}/{}", e.name) }) }
            } else if e.size > 0 && wanted(&e.name) {
                out.push((sub.clone(), e));
            }
        }
    }
    Ok(out)
}

/// Tải một file vào `part`. Đứt giữa chừng, gọi lại thì tải tiếp phần còn thiếu.
pub fn fetch(f: &mut Link, remote: &str, part: &Path, size: u64, go: &dyn Fn() -> bool) -> Result<(), FtpError> {
    let have = fs::metadata(part).map_or(0, |m| m.len());
    let mut from = if have < size { have } else { 0 };
    if from > 0 && f.resume_transfer(from as usize).is_err() {
        from = 0; // máy chủ không cho tải tiếp: tải lại từ đầu
    }
    let mut file = fs::OpenOptions::new().create(true).write(true).append(from > 0).truncate(from == 0).open(part).map_err(odd)?;
    let mut s = f.retr_as_stream(remote)?;
    let mut buf = vec![0u8; 256 << 10];
    loop {
        if !go() {
            return Err(odd(io::Error::other("đã dừng")));
        }
        let n = s.read(&mut buf).map_err(odd)?;
        if n == 0 { break }
        file.write_all(&buf[..n]).map_err(odd)?;
    }
    s.finish()?;
    let got = file.metadata().map_err(odd)?.len();
    if got != size {
        drop(file);
        let _ = fs::remove_file(part);
        return Err(odd(io::Error::other(format!("tải được {got} / {size} byte"))));
    }
    Ok(())
}

pub fn same(a: &Path, b: &Path) -> bool {
    let read = |p: &Path| fs::read(p).ok();
    fs::metadata(a).map(|m| m.len()).ok() == fs::metadata(b).map(|m| m.len()).ok() && read(a).is_some() && read(a) == read(b)
}

// ------------------------------------------------------------ nhận ảnh
#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Get {
    pub from: Host,
    pub remote: String,
    pub dest: String,
    pub deep: bool,
    pub old: bool, // tải cả ảnh có sẵn từ trước
    pub every: u32,
    pub hands: u32,
}
impl Default for Get {
    fn default() -> Self {
        Get { from: Host::default(), remote: "/".into(), dest: String::new(), deep: true, old: false, every: 3, hands: 3 }
    }
}

/// Tình trạng để hiện ra màn hình.
#[derive(Clone, Default, PartialEq)]
pub struct State {
    pub on: bool,
    pub say: String,
    pub done: usize,
    pub all: usize,
    pub bad: usize,
    pub last: String,
}

#[derive(Default)]
struct Work {
    queue: VecDeque<(String, String, Entry, String)>, // đường dẫn trên máy chủ, thư mục con, file, khoá trong sổ
    busy: HashSet<String>,
    seen: HashMap<String, String>, // sổ đã nhận: khoá -> file ở máy, rỗng: không lấy
    tries: HashMap<String, u8>,
    state: State,
}

pub struct Puller {
    set: Get,
    quit: AtomicBool,
    work: Mutex<Work>,
}

fn book() -> PathBuf {
    host::home().join("da_nhan_ftp.txt")
}

impl Puller {
    pub fn start(set: Get) -> Arc<Puller> {
        let seen = fs::read_to_string(book()).unwrap_or_default().lines().filter_map(|l| l.split_once('\t')).map(|(k, v)| (k.into(), v.into())).collect();
        let p = Arc::new(Puller { quit: AtomicBool::new(false), work: Mutex::new(Work { seen, state: State { on: true, say: "Đang kết nối...".into(), ..Default::default() }, ..Default::default() }), set });
        let me = p.clone();
        std::thread::spawn(move || me.look());
        for _ in 0..p.set.hands.clamp(1, 5) {
            let me = p.clone();
            std::thread::spawn(move || me.haul());
        }
        p
    }

    pub fn stop(&self) {
        self.quit.store(true, Relaxed);
        let mut w = self.work.lock().unwrap();
        w.state.on = false;
        let rows: String = w.seen.iter().filter(|(k, _)| !k.contains(['\n', '\t'])).map(|(k, v)| format!("{k}\t{v}\n")).collect();
        let tmp = book().with_extension("part");
        let _ = fs::write(&tmp, rows).and_then(|_| fs::rename(&tmp, book()));
    }

    pub fn state(&self) -> State {
        self.work.lock().unwrap().state.clone()
    }

    fn go(&self) -> bool {
        !self.quit.load(Relaxed)
    }

    fn say(&self, t: String) {
        self.work.lock().unwrap().state.say = t;
    }

    fn nap(&self, secs: f32) {
        let end = std::time::Instant::now() + Duration::from_secs_f32(secs);
        while self.go() && std::time::Instant::now() < end {
            std::thread::sleep(Duration::from_millis(100));
        }
    }

    /// Cứ vài giây xem thư mục trên máy chủ. File mà cỡ còn đổi giữa hai lần xem là máy ảnh đang gửi dở: đợi.
    fn look(&self) {
        let (mut link, mut wait, mut first, mut last) = (None::<Link>, 2.0f32, true, HashMap::<String, String>::new());
        while self.go() {
            let got = (|| {
                if link.as_mut().is_none_or(|l| l.noop().is_err()) {
                    link = Some(connect(&self.set.from)?);
                }
                walk(link.as_mut().unwrap(), &self.set.remote, self.set.deep, &|| self.go())
            })();
            let files = match got {
                Ok(f) => f,
                Err(e) => {
                    link = None;
                    self.say(format!("Mất kết nối, thử lại sau {wait:.0} giây ({})", friendly(&e)));
                    self.nap(wait);
                    wait = (wait * 2.0).min(30.0);
                    continue;
                }
            };
            wait = 2.0;
            let mut w = self.work.lock().unwrap();
            let (mut now, mut settling) = (HashMap::new(), false);
            for (sub, e) in files {
                let path = join(&join(&self.set.remote, &sub), &e.name);
                let key = format!("{}:{}{path}|{}|{}", self.set.from.host, self.set.from.port, e.size, e.time);
                if first && !self.set.old {
                    w.seen.entry(key.clone()).or_default(); // ảnh có sẵn từ trước: không tải
                }
                now.insert(path.clone(), key.clone());
                if w.seen.contains_key(&key) || w.busy.contains(&key) {
                    continue;
                }
                if last.get(&path) != Some(&key) {
                    settling = true;
                    continue;
                }
                w.busy.insert(key.clone());
                w.state.all += 1;
                w.queue.push_back((path, sub, e, key));
            }
            (last, first) = (now, false);
            w.state.say = if w.state.done >= w.state.all { format!("Đang chờ ảnh mới trong {}", readable(&self.set.remote)) } else { format!("Đang tải ảnh từ {}", readable(&self.set.remote)) };
            drop(w);
            self.nap(if settling { 1.0 } else { self.set.every.max(1) as f32 });
        }
    }

    /// Một luồng tải. Lỗi mạng thì thử lại vài lần, tải tiếp phần còn thiếu.
    fn haul(&self) {
        let mut link = None::<Link>;
        while self.go() {
            let Some((path, sub, e, key)) = self.work.lock().unwrap().queue.pop_front() else { self.nap(0.2); continue };
            let mut made = Err(String::new());
            for k in 0..4 {
                let got = (|| {
                    if link.as_mut().is_none_or(|l| l.noop().is_err()) {
                        link = Some(connect(&self.set.from)?);
                    }
                    self.get(link.as_mut().unwrap(), &path, &sub, &e)
                })();
                match got {
                    Ok(f) => { made = Ok(f); break }
                    Err(x) => {
                        made = Err(friendly(&x));
                        link = None;
                        if !network(&x) || !self.go() { break }
                        self.nap(1.5 * (k + 1) as f32);
                    }
                }
            }
            if !self.go() { return }
            let mut w = self.work.lock().unwrap();
            w.busy.remove(&key);
            w.state.done += 1;
            match made {
                Ok(f) => { w.state.last = f.file_name().unwrap_or_default().to_string_lossy().into(); w.seen.insert(key, f.to_string_lossy().into()); }
                Err(x) => {
                    w.state.bad += 1;
                    w.state.last = format!("{}: {x}", readable(&e.name));
                    let n = w.tries.entry(path).or_default();
                    *n += 1;
                    if *n >= 3 { w.seen.insert(key, String::new()); } // lỗi mãi: thôi, không thử vô tận
                }
            }
        }
    }

    fn get(&self, link: &mut Link, path: &str, sub: &str, e: &Entry) -> Result<PathBuf, FtpError> {
        let dir = sub.split('/').filter(|p| !p.is_empty()).fold(PathBuf::from(&self.set.dest), |d, p| d.join(safe(p)));
        fs::create_dir_all(&dir).map_err(odd)?;
        if host::free_space(&dir).is_some_and(|f| f < e.size + SPARE) {
            self.say("Đã dừng: ổ lưu ảnh sắp đầy".into());
            self.stop();
            return Err(odd(io::Error::other("ổ lưu ảnh sắp đầy")));
        }
        let out = dir.join(safe(&e.name));
        let part = out.with_file_name(format!(".{}.{:08x}.part", safe(&e.name), path.bytes().fold(5381u32, |h, b| h.wrapping_mul(33) ^ b as u32)));
        fetch(link, path, &part, e.size, &|| self.go()).inspect_err(|_| if !self.go() { let _ = fs::remove_file(&part); })?;
        if e.time > 0 {
            let _ = fs::File::options().write(true).open(&part).and_then(|f| f.set_modified(UNIX_EPOCH + Duration::from_secs(e.time)));
        }
        let _one = PLACE.lock().unwrap(); // hai luồng không chọn cùng một tên
        let mine = |f: &Path| { let head = format!("{}:{}{path}|", self.set.from.host, self.set.from.port); self.work.lock().unwrap().seen.iter().any(|(k, v)| Path::new(v) == f && k.starts_with(&head)) };
        settle(&part, out, mine).map(|p| p.0).map_err(odd)
    }
}

static PLACE: Mutex<()> = Mutex::new(());

/// Đưa file tạm về đúng chỗ. Trùng tên mà khác ảnh thì giữ cả hai (thêm số); đúng ảnh đã có thì thôi. mine: bản cũ của chính ảnh này, ghi đè được.
/// -> (chỗ nằm, có thêm ảnh mới không)
pub fn settle(part: &Path, want: PathBuf, mine: impl Fn(&Path) -> bool) -> io::Result<(PathBuf, bool)> {
    let (stem, ext) = (want.file_stem().unwrap_or_default().to_string_lossy().to_string(), want.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default());
    let mut out = want.clone();
    for i in 2.. {
        if !out.exists() || mine(&out) { break }
        if same(&out, part) {
            fs::remove_file(part)?;
            return Ok((out, false));
        }
        out = want.with_file_name(format!("{stem}-{i}{ext}"));
    }
    fs::rename(part, &out)?;
    Ok((out, true))
}

// ------------------------------------------------------------ gửi ảnh lên
/// Tạo dần các cấp thư mục rồi vào đó.
fn enter(f: &mut Link, dir: &str) -> Result<(), FtpError> {
    if f.cwd(if dir.is_empty() { "/" } else { dir }).is_ok() {
        return Ok(());
    }
    let mut at = if dir.starts_with('/') { String::from("/") } else { String::new() };
    for p in dir.split('/').filter(|p| !p.is_empty()) {
        at = if at.is_empty() || at == "/" { at + p } else { at + "/" + p };
        if f.cwd(&at).is_err() { let _ = f.mkdir(&at); }
    }
    f.cwd(dir)
}

pub struct Up {
    to: Host,
    dir: String,
    link: Option<Link>,
}

impl Up {
    pub fn new(to: Host, dir: String) -> Up {
        Up { to, dir, link: None }
    }

    /// Gửi vào tên tạm rồi mới đổi tên, để bên nhận không lấy phải file dở. Đứt thì nối lại, thử thêm hai lần.
    pub fn send(&mut self, name: &str, d: &[u8]) -> Result<(), String> {
        let mut last = String::new();
        for k in 0..3 {
            match self.try_send(name, d) {
                Ok(()) => return Ok(()),
                Err(e) => {
                    self.link = None;
                    last = friendly(&e);
                    if !network(&e) { break }
                    std::thread::sleep(Duration::from_millis(1500 * (k + 1)));
                }
            }
        }
        Err(last)
    }

    fn try_send(&mut self, name: &str, d: &[u8]) -> Result<(), FtpError> {
        if self.link.as_mut().is_none_or(|l| l.noop().is_err()) {
            let mut l = connect(&self.to)?;
            enter(&mut l, &self.dir)?;
            self.link = Some(l);
        }
        let f = self.link.as_mut().unwrap();
        let part = format!("{name}.part");
        f.put_file(&part, &mut &d[..])?;
        let _ = f.rm(name);
        f.rename(part.as_str(), name)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Với một máy chủ thật: CES_FTP=cổng (ở 127.0.0.1, tài khoản an / matkhau) cargo test nhan_gui_that
    #[test]
    fn nhan_gui_that() {
        let Ok(port) = std::env::var("CES_FTP") else { return };
        let h = Host { host: "127.0.0.1".into(), port: port.parse().unwrap(), user: "an".into(), password: "matkhau".into(), tls: std::env::var("CES_TLS").is_ok(), loose: true, ..Default::default() };
        let top = std::env::temp_dir().join(format!("ces_nhan_{}_{port}", std::process::id()));
        let d: Vec<u8> = (0..3_000_000u32).map(|i| (i * 31 % 251) as u8).collect();
        let mut up = Up::new(h.clone(), "/giải đấu/ngày 1".into());
        up.send("cũ.jpg", &d[..1000]).unwrap();
        let p = Puller::start(Get { from: h.clone(), remote: "/giải đấu".into(), dest: top.to_string_lossy().into(), every: 1, ..Default::default() });
        std::thread::sleep(Duration::from_secs(2));
        (0..4).for_each(|i| up.send(&format!("ảnh {i}.jpg"), &d).unwrap());
        up.send("ghi chú.txt", b"x").unwrap();
        for _ in 0..80 {
            if p.state().done >= 4 { break }
            std::thread::sleep(Duration::from_millis(100));
        }
        let s = p.state();
        p.stop();
        assert_eq!((s.done, s.all, s.bad), (4, 4, 0), "{}", s.say);
        let mut names: Vec<String> = fs::read_dir(top.join("ngày 1")).unwrap().flatten().map(|f| f.file_name().to_string_lossy().into()).collect();
        names.sort();
        assert_eq!(names, ["ảnh 0.jpg", "ảnh 1.jpg", "ảnh 2.jpg", "ảnh 3.jpg"]); // ảnh có sẵn từ trước không tải
        assert!(names.iter().all(|n| fs::read(top.join("ngày 1").join(n)).unwrap() == d));
        // tải tiếp phần còn thiếu
        let (mut l, part) = (connect(&h).unwrap(), top.join("dở.part"));
        fs::write(&part, &d[..1_200_000]).unwrap();
        fetch(&mut l, "/giải đấu/ngày 1/ảnh 2.jpg", &part, d.len() as u64, &|| true).unwrap();
        assert_eq!(fs::read(&part).unwrap(), d);
        fs::remove_dir_all(&top).unwrap();
    }

    #[test]
    fn odd_names_keep_their_bytes() {
        let raw = b"tr\xe2n \xc3\xa2.jpg";
        let s = Names.decode(raw);
        assert_eq!((Names.encode(&s).unwrap().as_slice(), readable(&s).as_str()), (&raw[..], "trân â.jpg"));
    }
}
