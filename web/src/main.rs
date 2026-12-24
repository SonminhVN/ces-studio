//! CES Studio 2: giao diện viết bằng Rust. Bản này chạy trong trình duyệt (WebAssembly); lõi chỉnh ảnh là crate ces_core (../native).
//!
//!   model.rs    ảnh, bộ lọc, trạng thái chung
//!   load.rs     đọc JPG, RAW, thông số chụp; dựng ảnh nhỏ
//!   acts.rs     các lệnh (Tag, sao, Auto Tone, chép thiết lập, xuất) và phím tắt
//!   cull.rs     tab Culling: cột lọc, lưới, xem lớn, cột thông tin
//!   keep.rs     nhớ công việc trong trình duyệt
//!   sift.rs     lọc tự động: AI chấm ảnh (luồng phụ, ../ai), áp tiêu chí
//!   crew.rs     đội thợ AI ở luồng phụ (../ai, pool.js)
//!   develop.rs  tab Develop: ảnh lớn, các thanh, histogram
mod acts;
mod crew;
mod cull;
mod develop;
mod keep;
mod load;
mod model;
mod sift;

use dioxus::prelude::*;
use model::*;

fn main() {
    launch(App);
}

#[component]
fn App() -> Element {
    use_hook(acts::listen);
    // gom các thay đổi liền nhau rồi mới ghi, để kéo thanh không bị khựng
    let mut turn = use_signal(|| 0u32);
    use_effect(move || {
        let _ = PHOTOS.read().len();
        let me = turn.with_peek(|t| t + 1);
        turn.set(me);
        spawn(async move {
            load::pause(600).await.ok();
            if *turn.peek() == me {
                keep::save();
                acts::find_skin();
            }
        });
    });
    let page = PAGE.read();
    let empty = PHOTOS.read().is_empty();
    rsx! {
        div {
            class: "app",
            ondragover: |e| e.prevent_default(),
            ondrop: |e| {
                e.prevent_default();
                acts::dropped(&e);
            },
            Head {}
            if empty {
                Welcome {}
            } else if *page == Page::Develop {
                develop::Develop {}
            } else {
                cull::Culling {}
            }
            input {
                id: "files",
                r#type: "file",
                multiple: true,
                accept: "image/jpeg,image/png,image/webp,.arw,.cr2,.cr3,.nef,.raf,.dng,.orf,.rw2,.pef,.srw",
                hidden: true,
                onchange: |_| acts::chosen("files"),
            }
            input { id: "folder", r#type: "file", multiple: true, hidden: true, "webkitdirectory": "true", onchange: |_| acts::chosen("folder") }
        }
    }
}

#[component]
fn Head() -> Element {
    let page = *PAGE.read();
    let busy = BUSY.read().clone();
    let has = !PHOTOS.read().is_empty();
    rsx! {
        header {
            div { class: "brand",
                small { "Ban điều hành Thể thao Nhân văn CES" }
                b { "CES Studio" }
            }
            if let Some((what, done, all)) = busy {
                div { class: "job",
                    span { "{what}  {done} / {all}" }
                    i { style: "--p:{done as f32 / all.max(1) as f32}" }
                }
            } else {
                div { class: "note", "{NOTE}" }
            }
            nav {
                button { class: if page != Page::Develop { "on" }, disabled: !has, onclick: |_| *PAGE.write() = Page::Cull, "Culling" }
                button { class: if page == Page::Develop { "on" }, disabled: !has, onclick: |_| acts::go_develop(), "Develop" }
            }
            button { class: "main", onclick: |_| acts::open("files"), "Mở ảnh" }
        }
    }
}

#[component]
fn Welcome() -> Element {
    rsx! {
        main { class: "hello",
            img { class: "wolf", src: acts::own("soi.png"), alt: "Linh vật sói mặc áo CES, cầm máy ảnh" }
            h1 { "Mở ảnh để bắt đầu lọc" }
            p { "Kéo thả ảnh vào đây, hoặc chọn từ máy. JPG và RAW của mọi hãng đều được. Ảnh nằm nguyên trên máy bạn, không gửi đi đâu. Mở lại đúng ảnh cũ thì Tag, sao và chỉnh sửa vẫn còn." }
            div {
                button { class: "main big", onclick: |_| acts::open("files"), "Chọn ảnh" }
                button { class: "big", onclick: |_| acts::open("folder"), "Mở cả thư mục" }
                button { class: "big", onclick: |_| acts::sample(), "Dùng ảnh mẫu" }
            }
            a { href: "https://github.com/SonminhVN/ces-studio/blob/main/autoedit/assets/giay_phep.txt", target: "_blank", rel: "noopener", "Giấy phép các thành phần" }
        }
    }
}
