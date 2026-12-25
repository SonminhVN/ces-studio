//! Xuất ảnh ra thư mục. Chỉ chạy khi người dùng bấm nút hoặc phím.
use crate::{acts, crew, folder, host, model::*, taste, settings::{tweak, SETTINGS}};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::BTreeSet, path::PathBuf, sync::{Arc, Mutex}};

const SIZES: [(usize, &str); 5] = [(1600, "1600"), (2048, "2048"), (3000, "3000"), (4096, "4096"), (0, "Cỡ gốc")];

fn place() -> Option<PathBuf> {
    let s = SETTINGS.peek();
    if !s.out_dir.is_empty() {
        return Some(PathBuf::from(&s.out_dir));
    }
    let sub = s.out_sub.trim().trim_matches(['/', '\\']).to_string();
    folder::FOLDER.peek().as_ref().map(|d| if sub.is_empty() { d.join("Xuat") } else { d.join(sub) })
}

/// Xuất các ảnh đang chọn theo thiết lập hiện có.
pub fn run() {
    let (ids, Some(dir)) = (targets(), place()) else { return };
    if ids.is_empty() || BUSY.peek().is_some() {
        return;
    }
    *SHEET.write() = None;
    taste::learn(&ids, 1.0); // ảnh đem giao là ảnh đã ưng
    let (side, quality, suffix) = { let s = SETTINGS.peek(); (s.out_side, s.out_quality, s.out_suffix.clone()) };
    spawn_forever(async move {
        if let Err(e) = std::fs::create_dir_all(&dir) {
            *NOTE.write() = format!("Không tạo được thư mục xuất: {e}");
            return;
        }
        // hai ảnh trùng tên ở hai thư mục con thì tấm sau thêm số
        let names = Arc::new(Mutex::new(BTreeSet::new()));
        let (done, bad) = (std::cell::Cell::new(0), std::cell::RefCell::new(String::new()));
        crew::each(&ids, "Đang xuất", || true, |id| {
            let (dir, suffix, names, done, bad) = (dir.clone(), suffix.clone(), names.clone(), &done, &bad);
            async move {
                let Some(p) = photo(id) else { return };
                let made = crew::run(move || {
                    let (b, _) = crew::finish(&p, side, quality)?;
                    let stem = p.name.rsplit('/').next().unwrap_or(&p.name).rsplit_once('.').map_or(p.name.as_str(), |t| t.0).to_string();
                    let mut name = format!("{stem}{suffix}.jpg");
                    let mut n = 1;
                    while !names.lock().unwrap().insert(name.to_lowercase()) || dir.join(&name) == PathBuf::from(&p.path) {
                        n += 1;
                        name = format!("{stem}{suffix}-{n}.jpg");
                    }
                    std::fs::write(dir.join(name), b).map_err(|e| e.to_string())
                })
                .await;
                match made {
                    Some(Ok(())) => done.set(done.get() + 1),
                    Some(Err(e)) => *bad.borrow_mut() = e,
                    None => *bad.borrow_mut() = "hết bộ nhớ".into(),
                }
            }
        })
        .await;
        let bad = bad.into_inner();
        *acts::LAST.write() = vec![dir.to_string_lossy().into()];
        *NOTE.write() = format!("Đã xuất {} / {} ảnh{}", done.get(), ids.len(), if bad.is_empty() { String::new() } else { format!(". Lỗi: {bad}") });
    });
}

pub fn open_last() {
    if let Some(d) = acts::LAST.peek().first() {
        host::reveal(&PathBuf::from(d));
    }
}

#[component]
pub fn Dialog() -> Element {
    let s = SETTINGS.read().clone();
    let n = targets().len();
    let own = s.out_dir.is_empty();
    rsx! {
        div { class: "veil", onclick: |_| *SHEET.write() = None }
        section { class: "dialog", role: "dialog", "aria-label": "Xuất ảnh",
            h1 { "Xuất {n} ảnh JPG" }
            fieldset {
                legend { "Lưu vào" }
                label { input { r#type: "radio", name: "to", checked: own, onchange: |_| tweak(|s| s.out_dir.clear()) } "Thư mục con cạnh ảnh gốc"
                    input { r#type: "text", value: "{s.out_sub}", disabled: !own, "aria-label": "Tên thư mục con", onchange: |e| tweak(|s| s.out_sub = e.value()) } }
                label { input { r#type: "radio", name: "to", checked: !own, onchange: |_| choose() } "Thư mục khác"
                    button { title: "{s.out_dir}", onclick: |_| choose(), if own { "Chọn..." } else { {PathBuf::from(&s.out_dir).file_name().map_or(s.out_dir.clone(), |n| n.to_string_lossy().into())} } } }
            }
            fieldset {
                legend { "Cạnh dài" }
                div { class: "seg", for (v, name) in SIZES { button { key: "{v}", class: if v == s.out_side { "on" }, onclick: move |_| tweak(|s| s.out_side = v), "{name}" } } }
            }
            div { class: "two",
                label { "Chất lượng" input { r#type: "range", min: 60, max: 100, value: "{s.out_quality}", oninput: |e| if let Ok(v) = e.value().parse() { tweak(|s| s.out_quality = v) } } output { "{s.out_quality}" } }
                label { "Thêm vào tên" input { r#type: "text", value: "{s.out_suffix}", onchange: |e| tweak(|s| s.out_suffix = e.value().replace(['/', '\\', ':', '*', '?', '"', '<', '>', '|'], "")) } }
            }
            p { class: "hint", "Ảnh cùng tên từ lần xuất trước được ghi đè. Giờ chụp và thông số máy ảnh đi theo ảnh." }
            footer {
                button { onclick: |_| *SHEET.write() = None, "Đóng" }
                button { class: "main", disabled: n == 0 || BUSY.read().is_some(), onclick: |_| run(), "Xuất {n} ảnh" }
            }
        }
    }
}

/// Những gì AI đã học từ cách người dùng chỉnh ảnh.
#[component]
pub fn Habits() -> Element {
    rsx! {
        div { class: "veil", onclick: |_| *SHEET.write() = None }
        section { class: "dialog", role: "dialog", "aria-label": "Thói quen AI đã học",
            h1 { "Thói quen AI đã học" }
            taste::Habits {}
            footer {
                button { title: "File ai_style.json của bản 1.x, hoặc file người khác gửi", onclick: |_| bring(), "Nhập từ file..." }
                button { class: "main", onclick: |_| *SHEET.write() = None, "Xong" }
            }
        }
    }
}

fn bring() {
    spawn_forever(async {
        if let Some(f) = rfd::AsyncFileDialog::new().set_title("File thói quen").add_filter("Thói quen AI", &["json"]).pick_file().await {
            *NOTE.write() = match taste::import(f.path()) {
                Some(0) => "File này không có mẫu nào dùng được: các mẫu đã có sẵn, hoặc do bản trước 1.12.2 ghi".into(),
                Some(n) => format!("Đã nhận thêm {n} mẫu"),
                None => "Không đọc được file này".into(),
            };
        }
    });
}

fn choose() {
    spawn_forever(async {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title("Lưu ảnh xuất vào").pick_folder().await {
            tweak(|s| s.out_dir = d.path().to_string_lossy().into());
        }
    });
}
