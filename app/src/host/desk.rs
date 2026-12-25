//! Máy tính: ghi thẳng ra thư mục. Đang dùng để thử giao diện điện thoại khi chưa có điện thoại trong tay.
use std::{env, fs, path::{Path, PathBuf}};

pub fn home() -> PathBuf {
    env::var_os("CES_KHO").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(env::var_os("HOME").or_else(|| env::var_os("USERPROFILE")).unwrap_or_default()).join(".ces_studio_2"))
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

/// Đổi file tại chỗ sang JPG.
pub fn to_jpg(f: &Path) -> Result<(), String> {
    let p = image::load_from_memory(&fs::read(f).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?.to_rgb8();
    let pic = crate::pics::Pic { w: p.width() as usize, h: p.height() as usize, rgb: p.into_raw() };
    fs::write(f, crate::pics::encode(&pic, 97, None)?).map_err(|e| e.to_string())
}

pub fn free_memory() -> u64 {
    8 << 30
}

pub fn settle_window() {}
