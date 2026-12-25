//! Các hộp thoại làm việc với ảnh ở Culling: Copy / Sync từng mục, đổi tên, chép và chuyển, xoá, caption, bộ sưu tập.
use super::export::{Check, Field, Pick};
use crate::{acts, caption::{self, Words, FIELDS}, crew, files, model::*, settings::{tweak, SETTINGS}, shelf, take::VARS};
use ces_core::more::{OWN, PARTS};
use dioxus::{core::spawn_forever, prelude::*};
use std::path::{Path, PathBuf};

fn close() {
    *SHEET.write() = None;
}

/// Khung chung: nền mờ, bấm ra ngoài là đóng.
#[component]
fn Frame(title: String, #[props(default)] class: &'static str, children: Element) -> Element {
    rsx! {
        div { class: "veil", onclick: |_| close() }
        section { class: "dialog {class}", role: "dialog", "aria-label": "{title}", h1 { "{title}" } {children} }
    }
}

// ------------------------------------------------------------ Copy, Sync
#[component]
pub fn SyncBox(all: bool) -> Element {
    let skip = SETTINGS.read().skip_parts.clone();
    let n = PICKED.read().iter().filter(|i| Some(**i) != *NOW.read()).count();
    let mut groups: Vec<&'static str> = PARTS.iter().map(|p| p.0).collect();
    groups.dedup();
    rsx! {
        Frame { title: if all { "Sync: chọn mục để đồng bộ" } else { "Copy: chọn mục để chép" }, class: "parts",
            div { class: "cols4",
                for g in groups {
                    section { key: "{g}", h2 { "{g}" }
                        for (_, name, _) in PARTS.iter().filter(|p| p.0 == g).copied() {
                            Check { key: "{name}", on: !skip.iter().any(|s| s == name), text: name, set: move |v: bool| tweak(|s| { s.skip_parts.retain(|k| k != name); if !v { s.skip_parts.push(name.into()) } }) }
                        }
                    }
                }
            }
            if all { p { class: "hint", role: "status", if n > 0 { "{n} ảnh đang chọn sẽ theo ảnh đang xem." } else { "Chọn thêm ảnh ở Culling (Ctrl hoặc Shift + bấm) rồi mở lại hộp này." } } }
            footer {
                button { onclick: |_| tweak(|s| s.skip_parts.clear()), "Chọn hết" }
                button { onclick: |_| tweak(|s| s.skip_parts = PARTS.iter().map(|p| p.1.to_string()).collect()), "Bỏ hết" }
                button { title: "Mọi mục, trừ Crop và Transform", onclick: |_| tweak(|s| s.skip_parts = OWN.map(String::from).to_vec()), "Mặc định" }
                button { onclick: |_| close(), "Đóng" }
                button { class: "main", disabled: all && n == 0, onclick: move |_| { close(); if all { acts::sync() } else { acts::copy() } }, if all { "Đồng bộ {n} ảnh" } else { "Copy" } }
            }
        }
    }
}

// ------------------------------------------------------------ đổi tên
#[component]
pub fn RenameBox() -> Element {
    let ids = use_hook(|| if PICKED.peek().len() > 1 { targets() } else { shown() });
    let shots = use_hook(|| { let list = files::chosen(&ids); ids.iter().copied().zip(files::shots(&list)).collect::<Vec<_>>() });
    let mut name = use_signal(|| SETTINGS.peek().name_as.clone());
    let mut start = use_signal(|| 1u32);
    let moves = use_memo(move || files::plan_names(&shots, &name.read(), start()));
    let m = moves.read();
    let short = |p: &Path| p.file_name().unwrap_or_default().to_string_lossy().to_string();
    let changed = m.iter().filter(|m| m.files.iter().any(|(a, b)| a != b)).count();
    rsx! {
        Frame { title: "Đổi tên {ids.len()} ảnh", class: "wide",
            p { class: "hint", "RAW, JPG, .xmp cùng tên đổi theo nhau. Sao, cờ, chỉnh sửa giữ nguyên, và hoàn tác được." }
            Field { name: "Mẫu tên",
                input { r#type: "text", value: "{name}", "aria-label": "Mẫu tên", oninput: move |e| name.set(e.value()) }
                select { class: "vars", "aria-label": "Chèn biến", onchange: move |e| { let v = e.value(); if !v.is_empty() { name.write().push_str(&v) } super::js("document.querySelector('.dialog .vars').value = ''".into()) }, option { value: "", "Biến..." } for (v, t) in VARS { option { key: "{v}", value: v, "{v}   {t}" } } }
            }
            Field { name: "Số bắt đầu", input { r#type: "text", inputmode: "numeric", value: "{start}", "aria-label": "Số bắt đầu", onchange: move |e| start.set(e.value().trim().parse().unwrap_or(1)) } }
            div { class: "names", for m in m.iter().take(60) { p { key: "{m.id}", span { "{short(&m.files[0].0)}" } i { "→" } span { "{short(&m.files[0].1)}" } } } if m.len() > 60 { p { "và {m.len() - 60} ảnh nữa" } } }
            footer {
                button { onclick: |_| close(), "Thôi" }
                button { class: "main", disabled: changed == 0 || BUSY.read().is_some(), onclick: move |_| { tweak(|s| s.name_as = name.peek().clone()); files::go(moves.peek().clone(), "đổi tên") }, "Đổi tên {changed} ảnh" }
            }
        }
    }
}

// ------------------------------------------------------------ chép, chuyển
const FROM: [(&str, &str); 5] = [("sel", "Ảnh đang chọn"), ("good", "Ảnh đạt (không bị loại)"), ("tag", "Ảnh đã Tag"), ("star", "Ảnh có sao"), ("shown", "Mọi ảnh đang hiện ở lưới")];

fn from(which: &str) -> Vec<u32> {
    let all = PHOTOS.read();
    match which {
        "sel" => targets(),
        "shown" => shown(),
        w => all.iter().filter(|p| match w { "good" => !p.out(), "tag" => p.flag == Flag::Tag, _ => p.stars > 0 }).map(|p| p.id).collect(),
    }
}

#[component]
pub fn SendBox(away: bool) -> Element {
    let s = SETTINGS.read().clone();
    let mut scope = use_signal(|| if PICKED.peek().is_empty() { "good" } else { "sel" }.to_string());
    let mut dir = use_signal(|| SETTINGS.peek().copy_to.first().cloned().unwrap_or_default());
    let mut open = use_signal(|| false);
    let ids = from(&scope.read());
    let n = ids.len();
    let what = if away { "Chuyển" } else { "Chép" };
    let go = move |_| {
        let (to, ids) = (dir.peek().trim().to_string(), from(&scope.peek()));
        tweak(|s| { s.copy_to.retain(|d| *d != to); s.copy_to.insert(0, to.clone()); s.copy_to.truncate(8) });
        let to = PathBuf::from(to);
        if away {
            let list = files::chosen(&ids);
            files::go(files::plan_move(&ids.iter().copied().zip(files::shots(&list)).collect::<Vec<_>>(), &to), "chuyển");
        } else {
            files::copy(ids, to, SETTINGS.peek().copy_how.clone(), open());
        }
    };
    rsx! {
        Frame { title: "{what} ảnh sang thư mục khác", class: "wide",
            Field { name: "Ảnh nào", Pick { value: scope.read().clone(), options: FROM.to_vec(), set: move |v| scope.set(v), label: "Ảnh nào" } }
            Field { name: "Tới thư mục",
                input { r#type: "text", value: "{dir}", placeholder: "Chọn thư mục", "aria-label": "Tới thư mục", onchange: move |e| dir.set(e.value()) }
                button { onclick: move |_| { spawn_forever(async move { if let Some(d) = rfd::AsyncFileDialog::new().set_title("Chọn thư mục").pick_folder().await { dir.set(d.path().to_string_lossy().into()) } }); }, "Chọn..." }
            }
            if !s.copy_to.is_empty() { Field { name: "Vừa dùng", select { "aria-label": "Thư mục vừa dùng", onchange: move |e| if !e.value().is_empty() { dir.set(e.value()) }, option { value: "", "Chọn lại một nơi vừa dùng" } for d in s.copy_to.iter() { option { key: "{d}", value: "{d}", "{d}" } } } } }
            if !away {
                Field { name: "Trùng tên", Pick { value: s.copy_how.clone(), options: vec![("both", "Giữ cả hai, thêm _1 vào tên"), ("skip", "Bỏ qua ảnh đó"), ("over", "Ghi đè")], set: |v| tweak(|s| s.copy_how = v), label: "Trùng tên" } }
                Field { name: "", Check { on: open(), text: "Mở thư mục đó khi chép xong", set: move |v| open.set(v) } }
            }
            p { class: "hint", if away { "Sao, cờ, chỉnh sửa đi theo ảnh sang thư mục mới. Hoàn tác được trong menu." } else { "Chép file gốc, kèm RAW, JPG, .xmp cùng tên. Muốn lấy ảnh đã chỉnh thì dùng tab Export." } }
            footer {
                button { onclick: |_| close(), "Thôi" }
                button { class: "main", disabled: n == 0 || dir.read().trim().is_empty() || BUSY.read().is_some(), onclick: go, "{what} {n} ảnh" }
            }
        }
    }
}

// ------------------------------------------------------------ xoá
#[component]
pub fn TrashBox(out: bool) -> Element {
    let ids: Vec<u32> = if out { PHOTOS.read().iter().filter(|p| p.out()).map(|p| p.id).collect() } else { targets() };
    let n = ids.len();
    let first = ids.first().copied().and_then(photo).map(|p| p.name).unwrap_or_default();
    rsx! {
        Frame { title: if out { "Xoá {n} ảnh bị loại?" } else { "Xoá {n} ảnh đang chọn?" },
            if n == 0 { p { "Không có ảnh nào bị loại." } } else {
                p { "File gốc của " if n == 1 { "ảnh {first}" } else { "{n} ảnh này" } ", kèm RAW, JPG, .xmp cùng tên, được bỏ vào Thùng rác của máy. Muốn lấy lại thì mở Thùng rác." }
            }
            footer {
                button { onclick: |_| close(), "Thôi" }
                button { class: "main no", disabled: n == 0 || BUSY.read().is_some(), onclick: move |_| files::trash(ids.clone()), "Bỏ vào Thùng rác" }
            }
        }
    }
}

// ------------------------------------------------------------ caption
/// Ghi các mục vào file của từng ảnh, ở nền.
fn write(ids: Vec<u32>, new: Words) {
    if ids.is_empty() || new.is_empty() {
        return;
    }
    spawn_forever(async move {
        let (all, mut bad) = (ids.len(), None);
        for (i, p) in files::chosen(&ids).into_iter().enumerate() {
            let words: Words = new.iter().map(|(k, v)| (k.clone(), caption::expand(v, &p, i + 1).trim().to_string())).collect();
            let (id, raw, path) = (p.id, p.raw, p.path.clone());
            match crew::run(move || caption::write(Path::new(&path), raw, &words)).await {
                Some(Ok(size)) if !raw => {
                    // file đổi dung lượng, giờ ghi: các bản nhỏ đã làm vẫn dùng được
                    shelf::moved(id, Path::new(&p.path), size);
                    change(&[id], |p| p.bytes = size);
                }
                Some(Err(e)) => bad = Some(format!("{}: {e}", p.name)),
                _ => {}
            }
        }
        *READ.write() += 1;
        *NOTE.write() = match bad { Some(e) => format!("Có ảnh không ghi được caption. {e}"), None => format!("Đã ghi caption vào {all} ảnh") };
    });
}

/// Tăng mỗi khi caption đổi, để chỗ đang hiện đọc lại.
static READ: GlobalSignal<u32> = Signal::global(|| 0);

/// Ô caption ở cột phải Culling. Enter là lưu cho các ảnh đang chọn.
#[component]
pub fn Capt(id: u32) -> Element {
    let mut text = use_signal(String::new);
    let now = (id, *READ.read());
    use_effect(use_reactive!(|now| {
        spawn(async move {
            let Some(p) = photo(now.0) else { return };
            let got = crew::run(move || caption::read(Path::new(&p.path), p.raw)).await.unwrap_or_default();
            text.set(got.get("caption").cloned().unwrap_or_default());
        });
    }));
    rsx! {
        textarea { class: "capt", "aria-label": "Caption", placeholder: "Caption (Ctrl+I). Enter để lưu", value: "{text}",
            onchange: move |e| { let v = e.value(); if v != *text.peek() { write(targets(), Words::from([("caption".into(), v)])) } } }
    }
}

#[component]
pub fn CaptionBox() -> Element {
    let ids = use_hook(targets);
    let n = ids.len();
    let list = files::chosen(&ids);
    let mut old = use_signal(|| None::<(Words, Vec<String>)>); // các mục giống nhau ở mọi ảnh, tên các mục khác nhau
    let mut new = use_signal(Words::new);
    use_hook(move || spawn(async move {
        let got = crew::run(move || {
            let all: Vec<Words> = list.iter().take(400).map(|p| caption::read(Path::new(&p.path), p.raw)).collect();
            let first = all.first().cloned().unwrap_or_default();
            let mixed: Vec<String> = FIELDS.iter().filter(|f| all.iter().any(|w| w.get(f.key) != first.get(f.key))).map(|f| f.key.to_string()).collect();
            (first.into_iter().filter(|(k, _)| !mixed.contains(k)).collect(), mixed)
        }).await;
        old.set(got);
    }));
    let Some((same, mixed)) = old.read().clone() else { return rsx! { Frame { title: "Caption và thông tin ảnh", p { "Đang đọc..." } } } };
    let sets = SETTINGS.read().captions.clone();
    let mut naming = use_signal(|| false);
    let value = |k: &str| new.read().get(k).or(same.get(k)).cloned().unwrap_or_default();
    let full = { let mut w = same.clone(); w.extend(new.read().clone()); w.retain(|_, v| !v.is_empty()); w };
    rsx! {
        Frame { title: "Caption và thông tin ảnh: {n} ảnh", class: "wide",
            div { class: "sets",
                if naming() {
                    input { r#type: "text", placeholder: "Tên mẫu", "aria-label": "Tên mẫu", onmounted: move |e| async move { let _ = e.set_focus(true).await; }, onchange: move |e| { let name = e.value().trim().to_string(); if !name.is_empty() { let w = full.clone(); tweak(|s| { s.captions.retain(|c| c.0 != name); s.captions.push((name, w)) }) } naming.set(false) } }
                } else {
                    select { "aria-label": "Mẫu điền sẵn", onchange: move |e| { let v = e.value(); if let Some(c) = SETTINGS.peek().captions.iter().find(|c| c.0 == v) { new.write().extend(c.1.clone()) } }, option { value: "", "Mẫu điền sẵn" } for (name, _) in sets { option { key: "{name}", value: "{name}", "{name}" } } }
                    button { class: "tiny", title: "Lưu các mục đang điền thành mẫu", onclick: move |_| naming.set(true), "Lưu mẫu..." }
                }
            }
            for f in FIELDS.iter() {
                Field { key: "{f.key}", name: f.name,
                    if f.key == "caption" {
                        textarea { rows: 3, "aria-label": f.name, placeholder: if mixed.iter().any(|m| m == f.key) { "(các ảnh có nội dung khác nhau, gõ để thay tất cả)" }, value: "{value(f.key)}", oninput: move |e| { new.write().insert(f.key.into(), e.value()); } }
                    } else {
                        input { r#type: "text", "aria-label": f.name, placeholder: if mixed.iter().any(|m| m == f.key) { "(khác nhau)" } else if f.key == "keywords" { "cách nhau bằng dấu phẩy" }, value: "{value(f.key)}", oninput: move |e| { new.write().insert(f.key.into(), e.value()); } }
                    }
                }
            }
            p { class: "hint", "Dùng được: " for (k, t) in caption::VARS { span { key: "{k}", "{k} {t}  " } } }
            footer {
                button { onclick: |_| close(), "Thôi" }
                button { class: "main", disabled: new.read().is_empty(), onclick: move |_| { close(); write(ids.clone(), new.peek().clone()) }, "Ghi vào {n} ảnh" }
            }
        }
    }
}

// ------------------------------------------------------------ bộ sưu tập
#[component]
pub fn GatherBox() -> Element {
    let mut name = use_signal(String::new);
    let n = PHOTOS.read().iter().filter(|p| p.quick).count();
    rsx! {
        Frame { title: "Lưu Quick Collection thành bộ sưu tập",
            if n == 0 { p { "Quick Collection đang trống: chọn ảnh rồi bấm B để đưa vào." } } else {
                Field { name: "Tên", input { r#type: "text", placeholder: "vd: Ảnh đăng Facebook", "aria-label": "Tên bộ sưu tập", value: "{name}", oninput: move |e| name.set(e.value()), onmounted: move |e| async move { let _ = e.set_focus(true).await; } } }
                p { class: "hint", "{n} ảnh. Bộ sưu tập chỉ là dấu ghi trong app, không chép hay chuyển file." }
            }
            footer { button { onclick: |_| close(), "Thôi" } button { class: "main", disabled: n == 0 || name.read().trim().is_empty(), onclick: move |_| { close(); acts::gather(&name.peek()) }, "Lưu" } }
        }
    }
}
