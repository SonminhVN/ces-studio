//! CES Studio 2 chạy thẳng trên máy. Lõi chỉnh ảnh: ../native, AI: ../ai. Giao diện: Dioxus vẽ trong khung web có sẵn của máy.
//!
//!   model.rs    ảnh, trạng thái chung            pics.rs   đọc, ghi JPG và RAW
//!   shelf.rs    kho file của app, sổ công việc    crew.rs   việc nặng ở luồng phụ: AI, dựng ảnh nhỏ, xuất
//!   stage.rs    dựng ảnh đang chỉnh              serve.rs  đưa ảnh cho giao diện
//!   sift.rs     lọc tự động                      acts.rs   các lệnh
//!   host/       phần riêng của từng hệ điều hành  phone/    giao diện điện thoại, máy tính bảng
mod acts;
mod crew;
mod host;
mod model;
mod phone;
mod pics;
mod serve;
mod shelf;
mod sift;
mod stage;
#[cfg(feature = "tu_thu")]
mod trial;

#[cfg(not(feature = "mobile"))]
pub use dioxus::desktop as shell;
#[cfg(feature = "mobile")]
pub use dioxus::mobile as shell;

const PAGE: &str = concat!(
    r#"<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CES Studio</title>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<style>"#, include_str!("../assets/phone.css"), "</style><script>", include_str!("../assets/phone.js"), r#"</script></head><body><div id="main"></div></body></html>"#
);

fn main() {
    let c = shell::Config::new().with_custom_index(PAGE.into()).with_background_color((26, 26, 27, 255)).with_disable_context_menu(true);
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let c = {
        let size = std::env::var("CES_CO").ok().and_then(|s| s.split_once('x').and_then(|(w, h)| Some((w.parse().ok()?, h.parse().ok()?)))).unwrap_or((412.0, 860.0));
        c.with_menu(None).with_data_directory(host::home().join("web")).with_window(shell::WindowBuilder::new().with_title("CES Studio").with_inner_size(shell::LogicalSize::<f64>::new(size.0, size.1)))
    };
    dioxus::LaunchBuilder::new().with_cfg(c).launch(phone::App);
}
