//! Ô lưới khi chưa có ảnh nào: nút nhập ảnh, mở thư mục.
use super::{Ico, CARD, FOLDER};
use crate::{folder, settings::SETTINGS, take::{self, CARDS}};
use dioxus::{core::spawn_forever, prelude::*};
use std::path::PathBuf;

/// Hộp chọn thư mục của máy.
pub fn ask() {
    let from = folder::FOLDER.peek().clone().or_else(|| SETTINGS.peek().recent.first().map(PathBuf::from));
    spawn_forever(async move {
        let mut d = rfd::AsyncFileDialog::new().set_title("Mở thư mục ảnh");
        if let Some(f) = from.filter(|f| f.is_dir()) {
            d = d.set_directory(f);
        }
        if let Some(got) = d.pick_folder().await {
            folder::open(got.path().to_path_buf());
        }
    });
}

#[component]
pub fn Welcome() -> Element {
    let recent: Vec<(String, String)> = SETTINGS.read().recent.iter().filter(|r| PathBuf::from(r).is_dir()).map(|r| (PathBuf::from(r).file_name().map_or(r.clone(), |n| n.to_string_lossy().into()), r.clone())).collect();
    rsx! {
        div { class: "hello",
            img { class: "wolf", src: "/ces/o/soi.png", alt: "Linh vật sói mặc áo CES, cầm máy ảnh" }
            h1 { "Chưa có ảnh nào" }
            div {
                button { class: "main big", title: "Chép ảnh từ thẻ nhớ hoặc thư mục khác vào máy", onclick: |_| take::ask(), Ico { d: CARD } if let Some((_, n)) = CARDS.read().first() { "Nhập ảnh từ thẻ {n}" } else { "Nhập ảnh" } kbd { "Ctrl+I" } }
                button { class: "big", title: "Ảnh có sẵn trong máy, app không sửa vào file gốc", onclick: |_| ask(), Ico { d: FOLDER } "Mở thư mục" kbd { "Ctrl+O" } }
            }
            p { "Cắm thẻ nhớ thì cửa sổ nhập ảnh tự bật lên. Cũng có thể kéo thả một thư mục vào đây, hoặc " button { class: "link", onclick: |_| folder::sample(), "dùng thử ảnh mẫu" } "." }
            if !recent.is_empty() {
                section { class: "recent",
                    h2 { "Vừa mở" }
                    for (name, full) in recent {
                        button { key: "{full}", title: "{full}", onclick: { let f = full.clone(); move |_| folder::open(PathBuf::from(&f)) }, b { "{name}" } small { "{full}" } }
                    }
                }
            }
        }
    }
}
