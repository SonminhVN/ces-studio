//! Máy tính: Windows, macOS, Linux.
use crate::pics::Pic;
use std::{env, fs, path::{Path, PathBuf}};

/// Chỗ cất sổ công việc, cài đặt, bộ nhớ đệm của app.
pub fn home() -> PathBuf {
    let of = |k: &str| env::var_os(k).map(PathBuf::from);
    if let Some(p) = of("CES_KHO") {
        return p;
    }
    // có thư mục này cạnh file chạy: mọi thứ nằm trong đó, app chạy từ USB không để lại gì trên máy
    if let Some(d) = env::current_exe().ok().and_then(|e| Some(e.parent()?.join("Du lieu"))).filter(|d| d.is_dir()) {
        return d;
    }
    if cfg!(windows) {
        return of("LOCALAPPDATA").unwrap_or_default().join("CES Studio 2");
    }
    let me = of("HOME").unwrap_or_default();
    if cfg!(target_os = "macos") { me.join("Library/Application Support/CES Studio 2") } else { of("XDG_DATA_HOME").unwrap_or_else(|| me.join(".local/share")).join("ces_studio_2") }
}

/// Lưu một ảnh JPG. -> địa chỉ để chia sẻ
pub fn save(name: &str, jpg: &[u8]) -> Result<String, String> {
    let d = home().join("xuat");
    fs::create_dir_all(&d).map_err(|e| e.to_string())?;
    let f = d.join(name);
    fs::write(&f, jpg).map_err(|e| e.to_string())?;
    Ok(f.to_string_lossy().into())
}

pub fn share(_: &[String]) -> Result<(), String> {
    Err("Máy tính không có bảng chia sẻ".into())
}

/// Ảnh không phải JPG: PNG, WebP, TIFF.
pub fn other(d: &[u8]) -> Result<Pic, String> {
    let p = image::load_from_memory(d).map_err(|e| e.to_string())?.to_rgb8();
    Ok(Pic { w: p.width() as usize, h: p.height() as usize, rgb: p.into_raw() })
}

/// Đổi một file trong kho sang JPG tại chỗ (giao diện điện thoại chạy thử trên máy tính).
pub fn to_jpg(f: &Path) -> Result<(), String> {
    fs::write(f, crate::pics::encode(&other(&fs::read(f).map_err(|e| e.to_string())?)?, 97, None)?).map_err(|e| e.to_string())
}

pub fn free_memory() -> u64 {
    #[cfg(windows)]
    {
        #[repr(C)]
        struct Status {
            len: u32,
            load: u32,
            sizes: [u64; 7], // tổng RAM, RAM trống, ...
        }
        #[link(name = "kernel32")]
        extern "system" {
            fn GlobalMemoryStatusEx(s: *mut Status) -> i32;
        }
        let mut s = Status { len: std::mem::size_of::<Status>() as u32, load: 0, sizes: [0; 7] };
        // SAFETY: s đúng dạng MEMORYSTATUSEX, len đã ghi cỡ của nó
        if unsafe { GlobalMemoryStatusEx(&mut s) } != 0 {
            return s.sizes[1];
        }
    }
    #[cfg(target_os = "macos")]
    if let Some(n) = std::process::Command::new("/usr/bin/vm_stat").output().ok().and_then(|o| mac_free(&String::from_utf8_lossy(&o.stdout))) {
        return n;
    }
    fs::read_to_string("/proc/meminfo").ok().and_then(|t| t.lines().find(|l| l.starts_with("MemAvailable"))?.split_whitespace().nth(1)?.parse::<u64>().ok()).map_or(6 << 30, |k| k * 1024)
}

/// Bộ nhớ app xin được, theo bảng của lệnh vm_stat: phần trống, và phần hệ thống trả lại ngay khi cần.
#[cfg(any(target_os = "macos", test))]
fn mac_free(table: &str) -> Option<u64> {
    let page: u64 = table.split("page size of ").nth(1)?.split_whitespace().next()?.parse().ok()?;
    let of = |name: &str| table.lines().find_map(|l| l.strip_prefix(name)?.trim().trim_end_matches('.').parse::<u64>().ok()).unwrap_or(0);
    Some(["Pages free:", "Pages inactive:", "Pages speculative:", "Pages purgeable:"].iter().map(|n| of(n)).sum::<u64>() * page).filter(|n| *n > 0)
}

/// Chỗ trống trên ổ chứa thư mục này. None: không biết.
pub fn free_space(dir: &Path) -> Option<u64> {
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        #[link(name = "kernel32")]
        extern "system" {
            fn GetDiskFreeSpaceExW(dir: *const u16, mine: *mut u64, total: *mut u64, free: *mut u64) -> i32;
        }
        let w: Vec<u16> = dir.as_os_str().encode_wide().chain([0]).collect();
        let mut mine = 0u64;
        // SAFETY: w kết thúc bằng 0, mine là chỗ ghi hợp lệ, hai con trỏ kia được phép rỗng
        (unsafe { GetDiskFreeSpaceExW(w.as_ptr(), &mut mine, std::ptr::null_mut(), std::ptr::null_mut()) } != 0).then_some(mine)
    }
    #[cfg(not(windows))]
    {
        let out = std::process::Command::new("df").arg("-Pk").arg(dir).output().ok()?;
        String::from_utf8_lossy(&out.stdout).lines().nth(1)?.split_whitespace().nth(3)?.parse::<u64>().ok().map(|k| k * 1024)
    }
}

pub fn settle_window() {}

/// Mở các file bằng một ứng dụng khác.
pub fn launch(app: &str, files: &[PathBuf]) -> Result<(), String> {
    let mut c = if cfg!(target_os = "macos") { let mut c = std::process::Command::new("open"); c.arg("-a").arg(app); c } else { std::process::Command::new(app) };
    c.args(files).spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// Mở một trang web bằng trình duyệt của máy.
pub fn browse(url: &str) {
    if url.starts_with("https://") { reveal(Path::new(url)) }
}

/// Mở thư mục trong trình quản lý file của máy.
pub fn reveal(dir: &Path) {
    let tool = if cfg!(windows) { "explorer" } else if cfg!(target_os = "macos") { "open" } else { "xdg-open" };
    let _ = std::process::Command::new(tool).arg(dir).spawn();
}

/// Bỏ các file vào Thùng rác của hệ điều hành. Không bao giờ xoá hẳn mà không hỏi.
#[cfg(windows)]
pub fn trash(files: &[PathBuf]) -> Result<(), String> {
    use std::os::windows::ffi::OsStrExt;
    #[repr(C)]
    struct Op {
        window: isize,
        what: u32,
        from: *const u16,
        to: *const u16,
        flags: u16,
        stopped: i32,
        names: isize,
        title: *const u16,
    }
    #[link(name = "shell32")]
    extern "system" {
        fn SHFileOperationW(op: *mut Op) -> i32;
    }
    let list: Vec<u16> = files.iter().flat_map(|f| f.as_os_str().encode_wide().map(|c| if c == b'/' as u16 { b'\\' as u16 } else { c }).chain([0])).chain([0]).collect();
    // 3: xoá; 0x40 vào Thùng rác, 0x4 | 0x10 | 0x400 không hiện hộp, 0x4000 chỗ không có Thùng rác thì vẫn hỏi trước khi xoá hẳn
    let mut op = Op { window: 0, what: 3, from: list.as_ptr(), to: std::ptr::null(), flags: 0x40 | 0x4 | 0x10 | 0x400 | 0x4000, stopped: 0, names: 0, title: std::ptr::null() };
    // SAFETY: op đúng dạng SHFILEOPSTRUCTW của Windows 64 bit, list kết thúc bằng hai số 0 và sống tới hết lời gọi
    match unsafe { SHFileOperationW(&mut op) } {
        0 if op.stopped == 0 => Ok(()),
        0 => Err("đã dừng".into()),
        e => Err(format!("Windows báo lỗi {e:#x}")),
    }
}

#[cfg(target_os = "macos")]
pub fn trash(files: &[PathBuf]) -> Result<(), String> {
    use objc2_foundation::{NSFileManager, NSString, NSURL};
    let m = NSFileManager::defaultManager();
    files.iter().try_for_each(|f| m.trashItemAtURL_resultingItemURL_error(&NSURL::fileURLWithPath(&NSString::from_str(&f.to_string_lossy())), None).map_err(|e| e.localizedDescription().to_string()))
}

#[cfg(not(any(windows, target_os = "macos")))]
pub fn trash(files: &[PathBuf]) -> Result<(), String> {
    let r = std::process::Command::new("gio").arg("trash").args(files).output().map_err(|e| e.to_string())?;
    if r.status.success() { Ok(()) } else { Err(String::from_utf8_lossy(&r.stderr).trim().into()) }
}

#[cfg(test)]
mod tests {
    #[test]
    fn reads_the_mac_memory_table() {
        let t = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:                               10000.\nPages active:                            200000.\nPages inactive:                          150000.\nPages speculative:                         2000.\nPages throttled:                              0.\nPages purgeable:                            500.\n";
        assert_eq!(super::mac_free(t), Some(162_500 * 16384));
        assert_eq!(super::mac_free("lỗi"), None);
    }
}
