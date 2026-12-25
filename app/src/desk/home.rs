//! Màn hình khi chưa mở thư mục nào.
use crate::{folder, settings::SETTINGS};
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
        main { class: "hello",
            img { class: "wolf", src: "/ces/o/soi.png", alt: "Linh vật sói mặc áo CES, cầm máy ảnh" }
            h1 { "Mở thư mục để bắt đầu lọc" }
            p { "Kéo thả thư mục vào đây, hoặc chọn từ máy. Ảnh gốc nằm nguyên chỗ cũ, app không sửa vào file. Mở lại thư mục cũ thì Tag, sao và chỉnh sửa vẫn còn." }
            div {
                button { class: "main big", onclick: |_| ask(), "Mở thư mục" kbd { "Ctrl+O" } }
                button { class: "big", onclick: |_| folder::sample(), "Dùng ảnh mẫu" }
            }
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
