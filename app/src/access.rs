//! Quyền dùng app: ai cũng tải và cài được, nhưng phải đăng nhập bằng mã thành viên đã được cấp. Cùng máy chủ, cùng cách tính mã máy với bản 1.x
//! (autoedit/library/access.py), nên một máy cài cả hai bản vẫn chỉ tính là một máy.
//!
//! App gửi mã thành viên, mã máy, tên máy, số phiên bản; được phép thì nhận về một giấy phép ký bằng khoá riêng của máy chủ. App chỉ giữ nửa công khai
//! của khoá nên tự kiểm được mà không tự ký được. Giấy phép dùng được tới ngày ghi trong đó, kể cả không có mạng.
use crate::host;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{fs, path::PathBuf, sync::Mutex, time::{Duration, SystemTime, UNIX_EPOCH}};

const DAY: f64 = 86400.0;
const OFFLINE: &str = "Không nối được máy chủ cấp quyền. Kiểm tra mạng rồi thử lại.";
const CLOSED: &str = "Máy chủ cấp quyền đang từ chối mọi máy. Báo người quản lý mở quyền truy cập web app cho \"Bất kỳ ai\".";

#[derive(Deserialize)]
struct Server {
    url: String,
    n: String,
}

fn server() -> Server {
    serde_json::from_str(include_str!("../../autoedit/assets/quyen.json")).expect("quyen.json")
}

/// Giấy phép đang cất trên máy. seen: lần cuối thấy đồng hồ, để biết nếu đồng hồ bị vặn lùi.
#[derive(Clone, Default, Serialize, Deserialize)]
#[serde(default)]
struct Paper {
    paper: String,
    sig: String,
    seen: f64,
}

#[derive(Clone, Default, PartialEq, Debug, Deserialize)]
#[serde(default)]
pub struct Info {
    pub code: String,
    pub name: String,
    pub dev: String,
    pub at: f64,
    pub until: f64,
}

/// Vì sao chưa vào được: máy chủ từ chối (loại, câu giải thích), hoặc không nối được.
#[derive(Clone, Debug, PartialEq)]
pub enum No {
    Refused(String, String),
    Offline(String),
}

impl No {
    /// Đang chờ người quản lý duyệt máy này: cứ để đó, app tự hỏi lại.
    pub fn waiting(&self) -> bool {
        matches!(self, No::Refused(k, _) if k == "cho")
    }
    pub fn text(&self) -> &str {
        match self { No::Refused(_, t) | No::Offline(t) => t }
    }
}

static HAVE: Mutex<Option<Paper>> = Mutex::new(None);

fn store() -> PathBuf {
    host::home().join("dang_nhap.json")
}

fn have() -> Paper {
    HAVE.lock().unwrap().get_or_insert_with(|| fs::read(store()).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()).clone()
}

fn keep(p: Paper) {
    let _ = fs::create_dir_all(host::home());
    let tmp = store().with_extension("tmp");
    if serde_json::to_vec(&p).is_ok_and(|b| fs::write(&tmp, b).is_ok()) {
        let _ = fs::rename(tmp, store());
    }
    *HAVE.lock().unwrap() = Some(p);
}

fn forget() {
    let _ = fs::remove_file(store());
    *HAVE.lock().unwrap() = Some(Paper::default());
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
}

// ------------------------------------------------------------ mã máy
#[cfg(windows)]
fn raw_id() -> String {
    #[link(name = "advapi32")]
    extern "system" {
        fn RegGetValueW(key: isize, sub: *const u16, name: *const u16, flags: u32, kind: *mut u32, data: *mut u16, size: *mut u32) -> i32;
    }
    let wide = |s: &str| s.encode_utf16().chain([0]).collect::<Vec<u16>>();
    let (sub, name, mut out, mut size) = (wide("SOFTWARE\\Microsoft\\Cryptography"), wide("MachineGuid"), [0u16; 80], 160u32);
    // 0x80000002: HKEY_LOCAL_MACHINE; 0x2 chỉ nhận chữ, 0x10000 nhánh 64 bit
    // SAFETY: các chuỗi kết thúc bằng 0, out dài đúng size byte
    let ok = unsafe { RegGetValueW(0x8000_0002u32 as i32 as isize, sub.as_ptr(), name.as_ptr(), 0x2 | 0x10000, std::ptr::null_mut(), out.as_mut_ptr(), &mut size) } == 0;
    if ok { String::from_utf16_lossy(&out[..(size as usize / 2).saturating_sub(1)]) } else { name_of() }
}

#[cfg(target_os = "macos")]
fn raw_id() -> String {
    let out = std::process::Command::new("/usr/sbin/ioreg").args(["-rd1", "-c", "IOPlatformExpertDevice"]).output().map(|o| String::from_utf8_lossy(&o.stdout).to_string()).unwrap_or_default();
    out.lines().find(|l| l.contains("IOPlatformUUID")).and_then(|l| l.split('"').nth(3)).map_or_else(name_of, String::from)
}

#[cfg(not(any(windows, target_os = "macos")))]
fn raw_id() -> String {
    ["/etc/machine-id", "/var/lib/dbus/machine-id"].iter().find_map(|f| fs::read_to_string(f).ok()).map_or_else(name_of, |s| s.trim().into())
}

/// Tên máy, để người quản lý nhận ra trong bảng.
pub fn name_of() -> String {
    std::env::var(if cfg!(windows) { "COMPUTERNAME" } else { "HOSTNAME" }).ok().or_else(|| fs::read_to_string("/etc/hostname").ok().map(|s| s.trim().into()))
        .or_else(|| cfg!(target_os = "macos").then(|| std::process::Command::new("/bin/hostname").output().ok().map(|o| String::from_utf8_lossy(&o.stdout).trim().into())).flatten())
        .filter(|s| !s.is_empty()).unwrap_or("Máy không tên".into())
}

/// Mã máy là chuỗi băm, không suy ngược ra số hiệu thật.
fn device() -> String {
    format!("m{}", &hex(&Sha256::digest(format!("ces-studio|{}", raw_id())))[..32])
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|b| format!("{b:02x}")).collect()
}

// ------------------------------------------------------------ chữ ký RSA-SHA256
type Big = Vec<u32>; // số nguyên lớn, phần nhỏ đứng trước

fn big(h: &str) -> Option<Big> {
    if h.is_empty() || h.len() > 1024 || !h.bytes().all(|c| c.is_ascii_hexdigit()) {
        return None;
    }
    let b = h.as_bytes();
    Some((0..b.len().div_ceil(8)).map(|i| { let end = b.len() - i * 8; u32::from_str_radix(std::str::from_utf8(&b[end.saturating_sub(8)..end]).unwrap(), 16).unwrap() }).collect())
}

fn less(a: &[u32], b: &[u32]) -> bool {
    let n = a.len().max(b.len());
    let at = |v: &[u32], i: usize| v.get(i).copied().unwrap_or(0);
    (0..n).rev().find(|i| at(a, *i) != at(b, *i)).is_some_and(|i| at(a, i) < at(b, i))
}

/// a x b mod n, nhân theo từng bit của b: chậm mà ngắn, một chữ ký chỉ cần 17 phép nhân.
fn times(a: &Big, b: &Big, n: &Big) -> Big {
    let twice_plus = |r: &mut Big, add: Option<&Big>| {
        let mut carry = 0u64;
        for i in 0..r.len() {
            let v = ((r[i] as u64) << 1) + add.and_then(|a| a.get(i)).copied().unwrap_or(0) as u64 + carry;
            r[i] = v as u32;
            carry = v >> 32;
        }
        r.push(carry as u32);
        while !less(r, n) {
            let mut lend = 0i64;
            for i in 0..r.len() {
                let v = r[i] as i64 - n.get(i).copied().unwrap_or(0) as i64 - lend;
                lend = (v < 0) as i64;
                r[i] = v as u32;
            }
        }
        r.truncate(n.len());
    };
    let mut r = vec![0; n.len()];
    for i in (0..b.len() * 32).rev() {
        twice_plus(&mut r, (b[i / 32] >> (i % 32) & 1 == 1).then_some(a));
    }
    r
}

/// Dựng lại cả khối PKCS#1 v1.5 rồi so, không dò từng phần.
fn signed(text: &str, sig: &str, n: &str) -> bool {
    let (Some(s), Some(m)) = (big(sig), big(n)) else { return false };
    if !less(&s, &m) || s.iter().all(|v| *v == 0) {
        return false;
    }
    let mut s = s;
    s.resize(m.len(), 0);
    let mut p = s.clone();
    (0..16).for_each(|_| p = times(&p, &p, &m));
    let got: Vec<u8> = times(&p, &s, &m).iter().rev().flat_map(|v| v.to_be_bytes()).collect();
    const HEAD: [u8; 19] = [0x30, 0x31, 0x30, 0x0d, 0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x01, 0x05, 0x00, 0x04, 0x20];
    let tail = [&HEAD[..], &Sha256::digest(text.as_bytes())].concat();
    let want = [&[0, 1][..], &vec![0xff; got.len() - 3 - tail.len()], &[0], &tail].concat();
    got == want
}

// ------------------------------------------------------------ dùng ở nơi khác
fn read(p: &Paper, n: &str, dev: &str) -> Option<Info> {
    signed(&p.paper, &p.sig, n).then(|| serde_json::from_str::<Info>(&p.paper).ok()).flatten().filter(|i| i.dev == dev)
}

/// Giấy phép của máy này, None nếu chưa có.
pub fn info() -> Option<Info> {
    read(&have(), &server().n, &device())
}

/// Vặn lùi đồng hồ để kéo dài thì phải hỏi lại máy chủ.
fn fresh(i: &Info, seen: f64, now: f64) -> bool {
    i.at.max(seen) - DAY <= now && now <= i.until
}

pub fn ok() -> bool {
    info().is_some_and(|i| fresh(&i, have().seen, now()))
}

pub fn days_left() -> i64 {
    info().map_or(0, |i| ((i.until - now()) / DAY).max(0.0) as i64)
}

#[derive(Deserialize, Default)]
#[serde(default)]
struct Answer {
    ok: bool,
    why: String,
    msg: String,
    t: String,
    s: String,
}

fn ask(what: serde_json::Value) -> Result<Answer, No> {
    let agent: ureq::Agent = ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(25))).https_only(true).user_agent("CES-Studio").tls_config(ureq::tls::TlsConfig::builder().provider(ureq::tls::TlsProvider::NativeTls).root_certs(ureq::tls::RootCerts::PlatformVerifier).build()).build().into();
    let sent = agent.post(server().url).header("Content-Type", "application/json").send(what.to_string());
    let mut r = sent.map_err(|e| No::Offline(if matches!(e, ureq::Error::StatusCode(401 | 403)) { CLOSED } else { OFFLINE }.into()))?;
    let t = r.body_mut().with_config().limit(1 << 16).read_to_string().map_err(|_| No::Offline(OFFLINE.into()))?;
    serde_json::from_str::<Answer>(&t).ok().filter(|a| a.why != "ban").ok_or(No::Offline(OFFLINE.into()))
}

/// Hỏi máy chủ; được phép thì cất giấy phép. Có đụng mạng: gọi ở luồng phụ.
pub fn login(code: &str) -> Result<(), No> {
    let dev = device();
    let a = ask(serde_json::json!({ "do": "vao", "code": code.trim(), "dev": dev, "name": name_of(), "app": env!("CARGO_PKG_VERSION") }))?;
    if !a.ok {
        return Err(No::Refused(a.why, if a.msg.is_empty() { "Chưa có quyền dùng CES Studio.".into() } else { a.msg }));
    }
    let p = Paper { paper: a.t, sig: a.s, seen: now() };
    if read(&p, &server().n, &dev).is_none() {
        return Err(No::Offline("Máy chủ trả lời không đúng chữ ký. App và máy chủ cấp quyền không cùng một bộ.".into()));
    }
    keep(p);
    Ok(())
}

/// Gia hạn bằng mã đang dùng. Bị từ chối thì bỏ giấy phép: phiên đang mở vẫn làm tiếp, lần mở sau phải đăng nhập lại.
pub fn renew() -> Result<(), No> {
    let r = login(&info().unwrap_or_default().code);
    match &r {
        Err(No::Refused(..)) => forget(),
        Err(_) => keep(Paper { seen: have().seen.max(now()), ..have() }), // vẫn ghi lại giờ đã thấy
        Ok(()) => {}
    }
    r
}

/// Trả lại chỗ cho máy khác. Cần mạng, vì bảng của người quản lý phải bớt đi một máy.
pub fn logout() -> Result<(), No> {
    ask(serde_json::json!({ "do": "ra", "code": info().unwrap_or_default().code, "dev": device() }))?;
    forget();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    // khoá và chữ ký chỉ để thử, làm bằng openssl
    const N: &str = "a8b7947a8c08a34cda3dbad1fbd81efd3526b9cabd62c41ebf2e79bb83532671720ade7494d2a4a29e17110326d1456bd01b647c8083520be1ba8d5b1c2f467e4923bf6554c3048f377c09da226f4d1dc141fc8c4fb3d9585199b85f9c5f6908d51e08cc3aa716d94be5257a57362f4d37871cb245630f48647970d1f17782752ab1c0270d398d99b340469aa2f57ebc64641c6e17984f181377d6d9351f3a8ff27ec28ce89178adaba1bd976180b09a4f99b974fb378b7ba8a64bb72d4821169e6bd161cbf4e20dde86b89a14c904cef278cadcd8df14fac6fae84a352ce959d9e1f19969310908e813d5b611ad3c940a5763043ea9fd29c6c28acd5f331d41";
    const T: &str = r#"{"code": "THU-0001", "name": "Thành viên thử", "dev": "mthu", "at": 1766600000, "until": 1767800000}"#;
    const S: &str = "385ff985b576d767699c15cce81e1cd21d97b0707d7cf70c4df985471fb9ff6282540d3e88b8f3d612bece02a30c4119e033e483e9cf478dd678449e0b301a88a4bd50ed883c6408244f1077bd2962ee8eefe09d9e60e73ff81d07238eb7c585c595cc3e68d47d1cc16734714f09e1f45b2f0b1cacb06d3c56f72756e6d0aa0dbf63fbe90ddfb506b22b9ee5e24604cdc8728bfaf51befb06470e4fdaec4f32ecd5994ed80868313d4d9af4cd84d32ad04db154eb4d28f80e8f98ea58582a4003a8d67c5eaa16e359e246dd4ed878696244230240905dcc0aa4fe3bcfc2150ec9b8ca1821ca3674d560f8bdffe446e50228e92d8ff7c427e78a65a308be5ffdb";

    #[test]
    fn only_the_servers_own_signature_counts() {
        assert!(signed(T, S, N));
        assert!(!signed(&T.replace("0001", "0002"), S, N));
        let other = format!("{}{}", if S.starts_with('1') { '2' } else { '1' }, &S[1..]);
        assert!(!signed(T, &other, N) && !signed(T, "", N) && !signed(T, "0", N) && !signed(T, "zz", N) && !signed(T, N, N));
        assert!(!signed(T, S, &server().n));
        let p = Paper { paper: T.into(), sig: S.into(), seen: 0.0 };
        let i = read(&p, N, "mthu").unwrap();
        assert_eq!((i.code.as_str(), i.name.as_str()), ("THU-0001", "Thành viên thử"));
        assert!(read(&p, N, "máy khác").is_none());
        // còn hạn, hết hạn, vặn lùi đồng hồ
        assert!(fresh(&i, 0.0, 1_767_000_000.0) && !fresh(&i, 0.0, 1_768_000_000.0) && !fresh(&i, 1_767_700_000.0, 1_767_000_000.0));
    }

    /// Hỏi máy chủ thật bằng một mã không có: CES_MANG=1 cargo test khong_co_ma
    #[test]
    fn khong_co_ma() {
        if std::env::var("CES_MANG").is_ok() {
            let e = login("KHONG-CO-0000").unwrap_err();
            println!("{e:?}");
            assert!(matches!(e, No::Refused(..)), "{e:?}");
        }
    }
}
