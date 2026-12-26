//! Máy chủ FTP nhỏ trong app: máy ảnh cùng mạng gửi ảnh thẳng vào một thư mục. Cùng quy tắc với bản 1.x (library/ftp_server.py).
//! Chỉ có chiều vào: máy ảnh tạo được thư mục con, gửi được ảnh, xem được danh sách. Không tải về, không sửa, không xoá, không ghi đè.
//! Ảnh đang nhận nằm ở TMP, nhận đủ mới chuyển vào chỗ thật, và khi đó mới báo "đã nhận" để máy ảnh biết mà gửi lại nếu hỏng.
use crate::{folder::stamp, ftp::{safe, settle, wanted, SPARE}, host};
use serde::{Deserialize, Serialize};
use std::{
    fs, io::{self, BufRead, BufReader, Read, Write},
    net::{IpAddr, Ipv4Addr, Shutdown, SocketAddr, TcpListener, TcpStream},
    path::{Path, PathBuf},
    sync::{atomic::{AtomicBool, AtomicU32, Ordering::Relaxed}, Arc, Mutex},
    time::{Duration, Instant, UNIX_EPOCH},
};

const TMP: &str = ".ces_nhan_ftp";
const DATA_WAIT: Duration = Duration::from_secs(60); // máy ảnh ra khỏi vùng Wi-Fi giữa chừng: bỏ tấm đang gửi, máy ảnh sẽ gửi lại

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Cam {
    pub port: u16,
    pub user: String,
    pub password: String,
    pub dest: String,
}
impl Default for Cam {
    fn default() -> Self {
        // 21 là cổng ghi sẵn trong máy ảnh; ngoài Windows cổng dưới 1024 cần quyền quản trị
        Cam { port: if cfg!(windows) { 21 } else { 2121 }, user: "ces".into(), password: new_password(), dest: String::new() }
    }
}

/// 8 chữ số: gõ được trên mọi máy ảnh, kể cả máy chỉ có nút xoay.
pub fn new_password() -> String {
    use std::hash::{BuildHasher, Hasher};
    // RandomState lấy khoá ngẫu nhiên của hệ điều hành
    format!("{:08}", std::collections::hash_map::RandomState::new().build_hasher().finish() % 100_000_000)
}

#[derive(Clone, Default, PartialEq)]
pub struct State {
    pub cams: usize,
    pub n: usize,
    pub bytes: u64,
    pub last: String,
    pub say: String, // câu báo mới nhất
}

pub struct Box {
    set: Cam,
    quit: AtomicBool,
    state: Mutex<State>,
    lines: Mutex<Vec<(u32, TcpStream)>>, // các kết nối đang mở
    no: AtomicU32,
    place: Mutex<()>,
}

/// Lỗi khi mở cổng -> câu người dùng hiểu được.
pub fn friendly(e: &io::Error, port: u16) -> String {
    match e.kind() {
        io::ErrorKind::AddrInUse => format!("cổng {port} đang được phần mềm khác dùng, hãy đổi số cổng (ví dụ 2121)"),
        io::ErrorKind::PermissionDenied => format!("máy không cho mở cổng {port}, hãy đổi số cổng (ví dụ 2121)"),
        _ => e.to_string(),
    }
}

/// Máy gọi tới có nằm trong mạng nội bộ không. Trường học, cơ quan cấp địa chỉ công cộng cho máy trong nhà: tính cùng dải mạng.
fn nearby(them: IpAddr, here: IpAddr) -> bool {
    match (them, here) {
        (IpAddr::V4(a), IpAddr::V4(b)) => a.is_private() || a.is_loopback() || a.is_link_local() || a.octets()[..3] == b.octets()[..3],
        _ => them.is_loopback(),
    }
}

/// JPG có đủ tới dấu kết thúc của ảnh chính không. Dấu này không nhất thiết nằm sát cuối file, và ảnh nhỏ kèm trong file cũng có dấu của nó,
/// nên phải đi qua các khối đầu file rồi mới tìm.
pub fn whole_jpg(d: &[u8]) -> bool {
    let ends = |d: &[u8]| d.windows(2).any(|w| w == [0xff, 0xd9]);
    if ends(&d[d.len().saturating_sub(1024)..]) {
        return true;
    }
    let mut i = 2;
    while i + 3 < d.len() && d[i] == 0xff {
        if d[i + 1] == 0xda { return ends(&d[i..]) }
        i += if d[i + 1] == 0xff { 1 } else { 2 + u16::from_be_bytes([d[i + 2], d[i + 3]]) as usize };
    }
    false
}

/// (tên mạng, địa chỉ) các mạng máy tính đang nối, mạng dễ dùng nhất đứng đầu.
pub fn networks() -> Vec<(String, String)> {
    let rank = |n: &str, ip: &str| if ip.starts_with("169.254.") { 3 } else if ["virtual", "vmware", "vbox", "vethernet", "hyper-v", "docker", "wsl", "tailscale", "zerotier", "vpn", "tun", "tap"].iter().any(|v| n.to_lowercase().contains(v)) { 2 } else { 0 };
    let mut v: Vec<(String, String)> = if_addrs::get_if_addrs().unwrap_or_default().into_iter().filter(|i| !i.is_loopback() && i.ip().is_ipv4()).map(|i| (i.name.clone(), i.ip().to_string())).collect();
    v.sort_by_key(|(n, ip)| rank(n, ip));
    v
}

impl Box {
    /// Tạo xong là cổng đã mở, máy ảnh nối vào được.
    pub fn open(set: Cam) -> io::Result<Arc<Box>> {
        let tmp = Path::new(&set.dest).join(TMP);
        fs::create_dir_all(&tmp)?;
        // dọn ảnh nhận dở của lần trước (mất điện, tắt ngang)
        fs::read_dir(&tmp)?.flatten().filter(|f| f.path().extension().is_some_and(|e| e == "part")).for_each(|f| { let _ = fs::remove_file(f.path()); });
        let door = TcpListener::bind((Ipv4Addr::UNSPECIFIED, set.port))?;
        door.set_nonblocking(true)?;
        let b = Arc::new(Box { set: Cam { port: door.local_addr()?.port(), ..set }, quit: AtomicBool::new(false), state: Mutex::default(), lines: Mutex::default(), no: AtomicU32::new(1), place: Mutex::default() });
        let me = b.clone();
        std::thread::spawn(move || {
            while !me.quit.load(Relaxed) {
                match door.accept() {
                    Ok((s, _)) if me.lines.lock().unwrap().len() < 64 => { let me = me.clone(); std::thread::spawn(move || me.serve(s)); }
                    _ => std::thread::sleep(Duration::from_millis(100)),
                }
            }
        });
        Ok(b)
    }

    #[cfg(test)]
    pub fn port(&self) -> u16 {
        self.set.port
    }

    pub fn stop(&self) {
        self.quit.store(true, Relaxed);
        self.lines.lock().unwrap().iter().for_each(|l| { let _ = l.1.shutdown(Shutdown::Both); });
    }

    pub fn state(&self) -> State {
        self.state.lock().unwrap().clone()
    }

    fn say(&self, t: String) {
        self.state.lock().unwrap().say = t;
    }

    fn serve(self: Arc<Box>, s: TcpStream) {
        let id = self.no.fetch_add(1, Relaxed);
        let (Ok(peer), Ok(here), Ok(copy), Ok(out)) = (s.peer_addr(), s.local_addr(), s.try_clone(), s.try_clone()) else { return };
        if !nearby(peer.ip(), here.ip()) {
            return self.say(format!("Đã chặn một máy ngoài mạng nội bộ ({})", peer.ip()));
        }
        let _ = s.set_nonblocking(false);
        let _ = s.set_read_timeout(Some(Duration::from_secs(3600))); // giữa hai lần bấm máy có thể nghỉ lâu
        self.lines.lock().unwrap().push((id, copy));
        let mut c = Session { b: &self, out, peer: peer.ip(), here: here.ip(), cwd: vec![], user: String::new(), ok: false, wrong: 0, way: Way::None };
        let mut lines = BufReader::new(s);
        c.answer("220 CES Studio");
        let mut line = vec![];
        while !self.quit.load(Relaxed) {
            line.clear();
            match (&mut lines).take(4096).read_until(b'\n', &mut line) {
                Ok(n) if n > 0 && c.act(String::from_utf8_lossy(&line).trim_end_matches(['\r', '\n'])) => {}
                _ => break,
            }
        }
        let was = c.ok;
        self.lines.lock().unwrap().retain(|l| l.0 != id);
        if was { self.state.lock().unwrap().cams -= 1 }
    }
}

enum Way {
    None,
    Wait(TcpListener),
    Call(SocketAddr),
}

/// Một kết nối của máy ảnh.
struct Session<'a> {
    b: &'a Box,
    out: TcpStream,
    peer: IpAddr,
    here: IpAddr,
    cwd: Vec<String>,
    user: String,
    ok: bool,
    wrong: u8,
    way: Way,
}

impl Session<'_> {
    fn answer(&mut self, t: &str) -> bool {
        self.out.write_all(format!("{t}\r\n").as_bytes()).is_ok()
    }

    /// Đường dẫn máy ảnh đưa -> các cấp thư mục, tên đã làm sạch nên không bao giờ ra khỏi thư mục nhận ảnh.
    fn at(&self, p: &str) -> Vec<String> {
        let mut v = if p.starts_with('/') { vec![] } else { self.cwd.clone() };
        for x in p.split(['/', '\\']) {
            match x { "" | "." => {} ".." => { v.pop(); } x => v.push(safe(x)) }
        }
        v
    }

    fn disk(&self, v: &[String]) -> PathBuf {
        v.iter().fold(PathBuf::from(&self.b.set.dest), |d, p| d.join(p))
    }

    /// Nối đường gửi dữ liệu.
    fn data(&mut self) -> io::Result<TcpStream> {
        let s = match std::mem::replace(&mut self.way, Way::None) {
            Way::None => return Err(io::Error::other("chưa có PASV hay PORT")),
            Way::Call(a) => TcpStream::connect_timeout(&a, Duration::from_secs(15))?,
            Way::Wait(l) => {
                l.set_nonblocking(true)?;
                let end = Instant::now() + Duration::from_secs(30);
                loop {
                    match l.accept() {
                        Ok((s, a)) if a.ip() == self.peer => break s,
                        Ok(_) => {}
                        Err(e) if e.kind() != io::ErrorKind::WouldBlock || Instant::now() > end => return Err(e),
                        Err(_) => std::thread::sleep(Duration::from_millis(10)),
                    }
                }
            }
        };
        s.set_nonblocking(false)?;
        s.set_read_timeout(Some(DATA_WAIT))?;
        s.set_write_timeout(Some(DATA_WAIT))?;
        Ok(s)
    }

    /// Làm một lệnh. false: đóng kết nối.
    fn act(&mut self, line: &str) -> bool {
        let (cmd, arg) = line.split_once(' ').unwrap_or((line, ""));
        let (cmd, arg) = (cmd.to_uppercase(), arg.trim());
        match cmd.as_str() {
            "USER" => { self.user = arg.into(); return self.answer("331 Password please") }
            "PASS" => {
                if self.user == self.b.set.user && arg == self.b.set.password {
                    if !self.ok { self.b.state.lock().unwrap().cams += 1 }
                    self.ok = true;
                    return self.answer("230 Welcome");
                }
                self.b.say(format!("Máy ảnh ({}) gõ sai tên đăng nhập hoặc mật khẩu", self.peer));
                std::thread::sleep(Duration::from_secs(2)); // để không dò được mật khẩu
                self.wrong += 1;
                return self.answer("530 Wrong user or password") && self.wrong < 3;
            }
            "QUIT" => { self.answer("221 Bye"); return false }
            "FEAT" => return self.answer("211-Features:\r\n EPRT\r\n EPSV\r\n MDTM\r\n MLSD type*;size*;modify*;\r\n PASV\r\n SIZE\r\n UTF8\r\n211 End"),
            "OPTS" | "TYPE" | "MODE" | "STRU" | "NOOP" => return self.answer("200 OK"),
            "SYST" => return self.answer("215 UNIX Type: L8"),
            "HELP" | "STAT" => return self.answer("214 CES Studio"),
            _ if !self.ok => return self.answer("530 Log in first"),
            _ => {}
        }
        match cmd.as_str() {
            "PWD" | "XPWD" => { let t = format!("257 \"/{}\"", self.cwd.join("/").replace('"', "\"\"")); self.answer(&t) }
            "CWD" | "XCWD" | "CDUP" | "XCUP" => {
                let to = self.at(if cmd.ends_with("UP") { ".." } else { arg });
                if self.disk(&to).is_dir() { self.cwd = to; self.answer("250 OK") } else { self.answer("550 No such directory") }
            }
            "MKD" | "XMKD" => {
                let to = self.at(arg);
                match fs::create_dir_all(self.disk(&to)) { Ok(()) => { let t = format!("257 \"/{}\"", to.join("/")); self.answer(&t) } Err(_) => self.answer("550 Cannot create directory") }
            }
            "SIZE" | "MDTM" => {
                let m = fs::metadata(self.disk(&self.at(arg))).ok().filter(|m| m.is_file());
                match m { Some(m) => { let t = if cmd == "SIZE" { format!("213 {}", m.len()) } else { format!("213 {}", when(&m)) }; self.answer(&t) } None => self.answer("550 No such file") }
            }
            "ALLO" => self.answer("202 OK"),
            "ABOR" => { self.way = Way::None; self.answer("226 OK") }
            "PASV" | "EPSV" => {
                let Ok(l) = TcpListener::bind((self.here, 0)) else { return self.answer("425 Cannot open data port") };
                let p = l.local_addr().map_or(0, |a| a.port());
                self.way = Way::Wait(l);
                match self.here {
                    IpAddr::V4(ip) if cmd == "PASV" => { let o = ip.octets(); let t = format!("227 Entering Passive Mode ({},{},{},{},{},{})", o[0], o[1], o[2], o[3], p >> 8, p & 255); self.answer(&t) }
                    _ => { let t = format!("229 Entering Extended Passive Mode (|||{p}|)"); self.answer(&t) }
                }
            }
            "PORT" | "EPRT" => {
                let to = if cmd == "PORT" {
                    let n: Vec<u8> = arg.split(',').filter_map(|x| x.trim().parse().ok()).collect();
                    (n.len() == 6).then(|| SocketAddr::from(([n[0], n[1], n[2], n[3]], (n[4] as u16) << 8 | n[5] as u16)))
                } else {
                    let v: Vec<&str> = arg.split(arg.chars().next().unwrap_or('|')).collect();
                    (v.len() >= 4).then(|| Some(SocketAddr::new(v[2].parse().ok()?, v[3].parse().ok()?))).flatten()
                };
                // chỉ gọi lại đúng máy đang nối
                match to.filter(|a| a.ip() == self.peer) { Some(a) => { self.way = Way::Call(a); self.answer("200 OK") } None => self.answer("501 Bad address") }
            }
            "LIST" | "NLST" | "MLSD" => self.list(&cmd, arg),
            "STOR" => self.take(arg),
            _ => self.answer("502 Not supported"), // tải về, xoá, đổi tên, ghi nối
        }
    }

    fn list(&mut self, cmd: &str, arg: &str) -> bool {
        let to = self.at(if arg.starts_with('-') { arg.split_once(' ').map_or("", |t| t.1) } else { arg });
        let Ok(dir) = fs::read_dir(self.disk(&to)) else { return self.answer("550 No such directory") };
        let mut text = String::new();
        for f in dir.flatten() {
            let (Ok(m), n) = (f.metadata(), f.file_name().to_string_lossy().to_string()) else { continue };
            if n.starts_with('.') { continue }
            text += &match cmd {
                "NLST" => format!("{n}\r\n"),
                "MLSD" => format!("type={};size={};modify={}; {n}\r\n", if m.is_dir() { "dir" } else { "file" }, m.len(), when(&m)),
                _ => format!("{}rw-r--r--   1 ces      ces      {:>12} Jan 01  2026 {n}\r\n", if m.is_dir() { 'd' } else { '-' }, m.len()),
            };
        }
        if !self.answer("150 Here it comes") { return false }
        match self.data().and_then(|mut d| d.write_all(text.as_bytes())) { Ok(()) => self.answer("226 Done"), Err(_) => self.answer("425 No data connection") }
    }

    /// Nhận một tấm ảnh.
    fn take(&mut self, arg: &str) -> bool {
        let to = self.at(arg);
        let (Some(name), want) = (to.last().cloned(), self.disk(&to)) else { return self.answer("553 Bad name") };
        if !wanted(&name) {
            self.b.say(format!("Máy ảnh gửi {name}: không phải ảnh nên không nhận"));
            return self.answer("550 Only photos are accepted");
        }
        if host::free_space(Path::new(&self.b.set.dest)).is_some_and(|f| f < SPARE) {
            self.b.say("Ổ lưu ảnh sắp đầy, không nhận thêm".into());
            return self.answer("452 Disk is full");
        }
        let part = Path::new(&self.b.set.dest).join(TMP).join(format!("{}.part", self.b.no.fetch_add(1, Relaxed)));
        if !self.answer("150 Send it") { return false }
        let got = (|| -> io::Result<u64> {
            let mut d = self.data()?;
            let mut f = fs::create_dir_all(part.parent().unwrap()).and_then(|_| fs::File::create(&part))?;
            let mut buf = vec![0u8; 256 << 10];
            let mut n = 0;
            loop {
                let k = d.read(&mut buf)?; // mất kết nối là lỗi, khác với gửi xong
                if k == 0 { return Ok(n) }
                f.write_all(&buf[..k])?;
                n += k as u64;
            }
        })();
        let low = name.to_lowercase();
        let cut = got.as_ref().is_ok_and(|n| *n > 0) && (low.ends_with(".jpg") || low.ends_with(".jpeg")) && !fs::read(&part).is_ok_and(|d| whole_jpg(&d));
        match got {
            Ok(0) => { let _ = fs::remove_file(&part); self.answer("226 Empty file ignored") } // máy ảnh thử kết nối
            Ok(n) if !cut => {
                let one = self.b.place.lock().unwrap(); // hai máy ảnh không chọn cùng một tên
                let done = fs::create_dir_all(want.parent().unwrap()).and_then(|_| settle(&part, want, |_| false));
                drop(one);
                match done {
                    Ok((f, new)) => {
                        let mut s = self.b.state.lock().unwrap();
                        if new { (s.n, s.bytes) = (s.n + 1, s.bytes + n) }
                        s.last = f.file_name().unwrap_or_default().to_string_lossy().into();
                        drop(s);
                        self.answer("226 Photo saved")
                    }
                    Err(e) => {
                        let kept = part.with_file_name(format!("{}_{name}", self.b.no.fetch_add(1, Relaxed))); // tên khác .part nên không bị dọn
                        let _ = fs::rename(&part, &kept);
                        self.b.say(format!("Không lưu được {name}: {e}. Ảnh để tạm ở {}", kept.display()));
                        self.answer("451 Photo could not be saved, please send again.")
                    }
                }
            }
            _ => {
                let _ = fs::remove_file(&part);
                self.b.say(format!("{name} đang gửi thì mất kết nối, chờ máy ảnh gửi lại"));
                self.answer("426 Photo is incomplete, please send again.")
            }
        }
    }
}

/// Giờ sửa file kiểu 20261225183000.
fn when(m: &fs::Metadata) -> String {
    let s = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
    stamp(s).chars().filter(char::is_ascii_digit).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ftp::{self, Get, Host, Puller, Up};

    fn photo(n: usize) -> Vec<u8> {
        [&[0xff, 0xd8, 0xff, 0xda, 0, 2][..], &(0..n).map(|i| (i * 7 % 200) as u8).collect::<Vec<_>>(), &[0xff, 0xd9]].concat()
    }

    /// Đủ một vòng: "máy ảnh" gửi ảnh vào app, rồi app nhận về từ chính máy chủ đó.
    #[test]
    fn photos_travel_both_ways() {
        let top = std::env::temp_dir().join(format!("ces_ftp_{}", std::process::id()));
        let (inn, out) = (top.join("vào"), top.join("ra"));
        fs::create_dir_all(&inn).unwrap();
        let set = Cam { port: 0, user: "ces".into(), password: "12345678".into(), dest: inn.to_string_lossy().into() };
        let b = Box::open(set.clone()).unwrap();
        let to = Host { host: "127.0.0.1".into(), port: b.port(), user: "ces".into(), password: "12345678".into(), ..Default::default() };
        for passive in [true, false] {
            let to = Host { passive, ..to.clone() };
            let mut up = Up::new(to.clone(), "/DCIM/100 Trận".into());
            // đổi tên không được phép ở máy chủ này nên gửi thẳng bằng lệnh của máy ảnh
            assert!(up.send("a.jpg", &photo(10)).is_err());
            let mut f = ftp::connect(&to).unwrap();
            f.cwd("/DCIM/100 Trận").unwrap();
            assert_eq!(f.pwd().unwrap(), "/DCIM/100 Trận");
            assert_eq!(f.put_file("Sút phạt.JPG", &mut &photo(700_000)[..]).unwrap(), 700_008);
            f.put_file("Sút phạt.JPG", &mut &photo(700_000)[..]).unwrap(); // gửi lại đúng ảnh đó: không thêm bản thứ hai
            f.put_file("Sút phạt.JPG", &mut &photo(if passive { 500 } else { 600 })[..]).unwrap(); // khác ảnh, cùng tên: giữ cả hai
            assert!(f.put_file("nhac.mp3", &mut &[1u8, 2][..]).is_err() && f.put_file("do.jpg", &mut &photo(900)[..500]).is_err());
            assert!(f.rm("Sút phạt.JPG").is_err() && f.retr_as_buffer("Sút phạt.JPG").is_err() && f.cwd("../../..").is_ok() && f.pwd().unwrap() == "/");
            f.put_file("../../thoat.jpg", &mut &photo(5)[..]).unwrap();
        }
        assert!(inn.join("thoat.jpg").is_file() && !top.join("thoat.jpg").exists());
        let dir = inn.join("DCIM/100 Trận");
        let mut names: Vec<String> = fs::read_dir(&dir).unwrap().flatten().map(|f| f.file_name().to_string_lossy().into()).collect();
        names.sort();
        assert_eq!(names, ["Sút phạt-2.JPG", "Sút phạt-3.JPG", "Sút phạt.JPG"]);
        assert_eq!(fs::read(dir.join("Sút phạt.JPG")).unwrap(), photo(700_000));
        assert!(ftp::connect(&Host { password: "sai".into(), ..to.clone() }).is_err_and(|e| ftp::friendly(&e).starts_with("sai tài khoản")));
        assert_eq!(fs::read_dir(inn.join(TMP)).unwrap().count(), 0);
        let v = ftp::walk(&mut ftp::connect(&to).unwrap(), "/", true, &|| true).unwrap();
        assert_eq!(v.iter().map(|x| (x.0.as_str(), x.1.name.as_str())).collect::<Vec<_>>(), [("", "thoat.jpg"), ("DCIM/100 Trận", "Sút phạt-2.JPG"), ("DCIM/100 Trận", "Sút phạt-3.JPG"), ("DCIM/100 Trận", "Sút phạt.JPG")]);
        b.stop();
        // nhận về: máy chủ thật cho tải; ở đây chỉ kiểm phần báo lỗi khi không nối được
        let p = Puller::start(Get { from: to, dest: out.to_string_lossy().into(), ..Default::default() });
        std::thread::sleep(Duration::from_millis(600));
        assert!(p.state().say.starts_with("Mất kết nối"), "{}", p.state().say);
        p.stop();
        fs::remove_dir_all(&top).unwrap();
    }

    #[test]
    fn half_photos_are_seen() {
        let d = photo(5000);
        assert!(whole_jpg(&d) && !whole_jpg(&d[..3000]) && whole_jpg(&[&d[..], &vec![0; 9000]].concat()) && !whole_jpg(&[]));
        assert_eq!([safe("../a:b?.jpg"), safe("CON.jpg"), safe(".an"), safe("  ")], ["__a_b_.jpg", "_CON.jpg", "_an", "anh"]);
    }
}
