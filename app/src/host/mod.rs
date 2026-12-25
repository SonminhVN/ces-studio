//! Những việc phải nhờ hệ điều hành: chỗ cất file, lưu vào thư viện ảnh, chia sẻ, đổi HEIC sang JPG, bộ nhớ còn trống.
//! Mỗi hệ một file, cùng sáu hàm: home, save, share, to_jpg, free_memory, settle_window.
#[cfg(target_os = "android")]
#[path = "android.rs"]
mod here;
#[cfg(target_os = "ios")]
#[path = "ios.rs"]
mod here;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
#[path = "desk.rs"]
mod here;

pub use here::*;
