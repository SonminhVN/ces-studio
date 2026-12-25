//! Máy tính: Windows, macOS, Linux.
use crate::pics::Pic;
use std::{env, fs, path::{Path, PathBuf}};

/// Chỗ cất sổ công việc, cài đặt, bộ nhớ đệm của app.
pub fn home() -> PathBuf {
    let of = |k: &str| env::var_os(k).map(PathBuf::from);
    if let Some(p) = of("CES_KHO") {
        return p;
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
    fs::read_to_string("/proc/meminfo").ok().and_then(|t| t.lines().find(|l| l.starts_with("MemAvailable"))?.split_whitespace().nth(1)?.parse::<u64>().ok()).map_or(6 << 30, |k| k * 1024)
}

pub fn settle_window() {}

/// Mở các file bằng một ứng dụng khác.
pub fn launch(app: &str, files: &[PathBuf]) -> Result<(), String> {
    let mut c = if cfg!(target_os = "macos") { let mut c = std::process::Command::new("open"); c.arg("-a").arg(app); c } else { std::process::Command::new(app) };
    c.args(files).spawn().map(|_| ()).map_err(|e| e.to_string())
}

/// Mở thư mục trong trình quản lý file của máy.
pub fn reveal(dir: &Path) {
    let tool = if cfg!(windows) { "explorer" } else if cfg!(target_os = "macos") { "open" } else { "xdg-open" };
    let _ = std::process::Command::new(tool).arg(dir).spawn();
}
