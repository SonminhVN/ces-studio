//! CES Studio 2 chạy thẳng trên máy. Lõi chỉnh ảnh: ../native, AI: ../ai. Giao diện: Dioxus vẽ trong khung web có sẵn của máy.
//!
//!   model.rs    ảnh, trạng thái chung            pics.rs    đọc, ghi JPG và RAW
//!   shelf.rs    kho file của app, sổ công việc    crew.rs    việc nặng ở luồng phụ: AI, dựng ảnh nhỏ, xuất
//!   stage.rs    dựng ảnh đang chỉnh              look.rs    ảnh lớn cho màn hình xem
//!   serve.rs    đưa ảnh cho giao diện            dials.rs   các thanh, preset, biểu đồ sáng
//!   taste.rs    học thói quen chỉnh ảnh cho Auto
//!   sift.rs     lọc tự động                      acts.rs    các lệnh
//!   both.rs     phần chạy nền chung của hai giao diện
//!   host/       phần riêng của từng hệ điều hành
//!   phone/      giao diện điện thoại, máy tính bảng
//!   helper/     trợ lý (F2): hiểu câu hỏi, chỉ chỗ, làm thay
//!   desk/       giao diện máy tính, cùng folder.rs (mở thư mục ảnh), take.rs (nhập từ thẻ nhớ), ship.rs (xuất ảnh), settings.rs (cài đặt)
#![cfg_attr(all(windows, not(feature = "tu_thu")), windows_subsystem = "windows")]
#![cfg_attr(any(target_os = "android", target_os = "ios"), allow(dead_code, unused_imports))] // có những hàm chỉ giao diện máy tính gọi
mod acts;
mod both;
mod crew;
mod dials;
mod host;
mod look;
mod model;
mod old;
mod phone;
mod pics;
mod serve;
mod shelf;
mod sift;
mod stage;
mod taste;
#[cfg(feature = "tu_thu")]
mod trial;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod access;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod camera;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod caption;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod ftp;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod flick;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod team;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod lrc;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod tones;
mod preset;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod raw;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod refine;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod desk;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod helper;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod files;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod folder;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod settings;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod mark;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod ship;
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod take;

#[cfg(not(feature = "mobile"))]
pub use dioxus::desktop as shell;
#[cfg(feature = "mobile")]
pub use dioxus::mobile as shell;

macro_rules! page {
    ($css:literal, $js:literal) => { concat!(
        r#"<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CES Studio</title>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<style>"#, include_str!($css), "</style><script>", include_str!("../assets/chung.js"), include_str!($js), r#"</script></head><body><div id="main"></div></body></html>"#
    ) };
}

#[cfg(not(any(target_os = "android", target_os = "ios")))]
#[global_allocator]
static MEMORY: mimalloc::MiMalloc = mimalloc::MiMalloc;

#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn icon() -> Option<shell::tao::window::Icon> {
    image::load_from_memory(include_bytes!("../bieu_tuong/cua_so.png")).ok().map(|i| i.to_rgba8()).and_then(|i| shell::tao::window::Icon::from_rgba(i.to_vec(), i.width(), i.height()).ok())
}

/// Cửa sổ chính của bản máy tính. hidden: màn hình chào đang hiện, xong mới tới lượt nó.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn studio(hidden: bool) -> shell::Config {
    let small = !model::desk();
    let size = std::env::var("CES_CO").ok().and_then(|s| s.split_once('x').and_then(|(w, h)| Some((w.parse().ok()?, h.parse().ok()?)))).unwrap_or(if small { (412.0, 860.0) } else { (1440.0, 900.0) });
    let window = shell::WindowBuilder::new().with_title("CES Studio 2").with_inner_size(shell::LogicalSize::<f64>::new(size.0, size.1)).with_visible(!hidden).with_maximized(!hidden && !small && std::env::var_os("CES_CO").is_none()).with_window_icon(icon());
    let page = if small { page!("../assets/phone.css", "../assets/phone.js") } else { page!("../assets/desk.css", "../assets/desk.js") };
    let c = shell::Config::new().with_background_color((26, 26, 27, 255)).with_disable_context_menu(true).with_data_directory(host::home().join("web")).with_window(window).with_custom_index(page.into());
    // macOS: thanh menu ở đầu màn hình phải có Quit, Copy, Paste thì các phím đó mới chạy trong ô gõ; phím tắt của app vẫn tới khung web trước
    if cfg!(target_os = "macos") { c } else { c.with_menu(None) }
}

fn main() {
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    ces_core::lut::home(host::home().join("profiles"));
    #[cfg(any(target_os = "android", target_os = "ios"))]
    {
        let c = shell::Config::new().with_background_color((26, 26, 27, 255)).with_disable_context_menu(true);
        dioxus::LaunchBuilder::new().with_cfg(c.with_custom_index(page!("../assets/phone.css", "../assets/phone.js").into())).launch(phone::App);
    }
    #[cfg(windows)]
    {
        #[link(name = "kernel32")]
        extern "system" {
            fn SetErrorMode(mode: u32) -> u32;
        }
        // SAFETY: chỉ đổi cách Windows báo lỗi cho riêng app này. 1: hỏi tới ổ đọc thẻ đang trống thì trả lỗi, không bật hộp "chưa có đĩa"
        unsafe { SetErrorMode(1) };
    }
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    {
        // CES_DIEN_THOAI=1: mở giao diện điện thoại trên máy tính, để thử
        let small = std::env::var_os("CES_DIEN_THOAI").is_some();
        model::DESK.store(!small, std::sync::atomic::Ordering::Relaxed);
        if !small && desk::splash::wanted() {
            desk::splash::launch();
        } else {
            dioxus::LaunchBuilder::new().with_cfg(studio(false)).launch(if small { phone::App } else { desk::App });
        }
    }
}
