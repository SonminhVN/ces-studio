//! Cửa sổ Ingest, bố cục như bản 1.x và Photo Mechanic: trái là nguồn và cách đặt thư mục, phải là nơi lưu, lọc file, đổi tên, dưới là ảnh sẽ nằm ở đâu.
use super::{export::{Check, Count, Field, Pick}, Ico, CARD, FOLDER};
use crate::{folder, model::*, preset, settings::{tweak, SETTINGS}, take::{self, Plan, CARDS, DATES, OFF, SHOTS, VARS}};
use dioxus::{core::spawn_forever, prelude::*};

fn put(f: impl FnOnce(&mut Plan)) {
    tweak(|s| f(&mut s.take));
}

/// Đổi một mục làm số ảnh thay đổi: đếm lại.
fn recount(f: impl FnOnce(&mut Plan)) {
    put(f);
    spawn_forever(take::count());
}

fn size(b: u64) -> String {
    if b >= 1_000_000_000 { format!("{:.1} GB", b as f64 / 1e9) } else { format!("{:.0} MB", b as f64 / 1e6) }
}

/// Hộp chọn thư mục rồi giao kết quả cho f.
pub fn choose(title: &'static str, f: impl FnOnce(String) + 'static) {
    spawn_forever(async move {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title(title).pick_folder().await {
            f(d.path().to_string_lossy().into());
        }
    });
}

#[component]
pub fn Ingest() -> Element {
    let p = take::plan();
    let all = SHOTS.read().clone();
    let mut picked = use_signal(|| None::<String>); // thư mục đang bấm trong danh sách, để nút Bỏ biết bỏ cái nào
    let (disks, away) = (!matches!(p.from.as_str(), "folders" | "ftp"), p.from == "ftp");
    let on = use_signal(|| false);
    let n = all.as_ref().map_or(0, |a| a.0.len());
    let close = |_| *SHEET.write() = None;
    let dated = matches!(p.into.as_str(), "dated" | "dated_named");
    let named = matches!(p.into.as_str(), "named" | "dated_named");
    let vars = |label: &'static str, f: fn(&mut Plan, &str)| rsx! {
        select { class: "vars", "aria-label": label, onchange: move |e| { let v = e.value(); if !v.is_empty() { put(|p| f(p, &v)) } super::js(format!("document.querySelector('[aria-label=\"{label}\"]').value = ''")) },
            option { value: "", selected: true, "Biến..." } for (v, t) in VARS { option { key: "{v}", value: v, "{v}   {t}" } } }
    };
    rsx! {
        div { class: "veil", onclick: close }
        section { class: "dialog ingest", role: "dialog", "aria-label": "Ingest: chép ảnh vào máy",
            header { h1 { "Ingest: chép ảnh vào máy" } Sets {} }
            div { class: "cols",
                div {
                    fieldset { class: "box", legend { "Nguồn" }
                        div { class: "radios",
                            label { class: "tick", input { r#type: "radio", name: "from", checked: disks, onchange: |_| recount(|p| p.from = "disks".into()) } "Thẻ nhớ" }
                            label { class: "tick", input { r#type: "radio", name: "from", checked: !disks && !away, onchange: |_| recount(|p| p.from = "folders".into()) } "Thư mục" }
                            label { class: "tick", input { r#type: "radio", name: "from", checked: away, onchange: |_| put(|p| p.from = "ftp".into()) } "Máy chủ FTP" }
                        }
                        if away {
                            super::wire::Server { host: SETTINGS.read().ftp_get.from.clone(), dir: p.remote.clone(), on, set: |h| tweak(|s| s.ftp_get.from = h), go: |d| recount(|p| p.remote = d) }
                            if !take::FTP_SAY.read().is_empty() { p { class: "hint bad", role: "alert", "{take::FTP_SAY}" } }
                        } else { div { class: "list",
                            if disks {
                                for (d, name) in CARDS.read().iter() {
                                    label { key: "{d.display()}", class: "tick",
                                        input { r#type: "checkbox", checked: !OFF.read().contains(d), onchange: { let d = d.clone(); move |e: FormEvent| { if e.checked() { OFF.write().remove(&d); } else { OFF.write().insert(d.clone()); } spawn_forever(take::count()); } } }
                                        Ico { d: CARD } span { "{name}" } small { "{d.display()}" }
                                    }
                                }
                                if CARDS.read().is_empty() { p { class: "hint", "Chưa thấy thẻ nhớ. Cắm thẻ vào, danh sách tự cập nhật." } }
                            } else {
                                for d in p.folders.clone() {
                                    button { key: "{d}", class: if *picked.read() == Some(d.clone()) { "line on" } else { "line" }, title: "{d}", onclick: { let d = d.clone(); move |_| picked.set(Some(d.clone())) }, Ico { d: FOLDER } span { "{d}" } }
                                }
                                if p.folders.is_empty() { p { class: "hint", "Bấm Thêm để chọn thư mục đang chứa ảnh." } }
                            }
                        }
                        } if !disks && !away {
                            div { class: "radios",
                                button { onclick: |_| choose("Lấy ảnh từ thư mục", |d| recount(|p| if !p.folders.contains(&d) { p.folders.push(d) })), "Thêm..." }
                                button { disabled: picked.read().is_none(), onclick: move |_| { let d = picked.take(); recount(|p| p.folders.retain(|f| Some(f) != d.as_ref())) }, "Bỏ" }
                            }
                        }
                        Check { on: p.only_new, text: "Chỉ chép ảnh chưa nhập lần nào", set: |v| recount(|p| p.only_new = v) }
                        Check { on: p.popup, text: "Cắm thẻ thì tự bật cửa sổ này", set: |v| put(|p| p.popup = v) }
                        Check { on: p.auto, text: "Tự chép ngay khi cắm thẻ, không hỏi", set: |v| put(|p| p.auto = v) }
                    }
                    Field { name: "Thư mục con ở nguồn", Pick { value: if p.keep_tree { "keep" } else { "flat" }, options: vec![("flat", "Bỏ qua, gộp mọi ảnh vào một chỗ"), ("keep", "Giữ nguyên như ở nguồn")], set: |v: String| put(|p| p.keep_tree = v == "keep"), label: "Thư mục con ở nguồn" } }
                    Field { name: "Chép ảnh", Pick { value: p.into.clone(), options: vec![("direct", "Thẳng vào nơi lưu"), ("dated", "Vào thư mục theo ngày chụp"), ("named", "Vào thư mục tự đặt tên"), ("dated_named", "Vào thư mục ngày + tên")], set: |v| put(|p| p.into = v), label: "Chép ảnh vào" } }
                    Field { name: "Tên thư mục",
                        Pick { value: p.date.clone(), options: DATES.to_vec(), off: !dated, set: |v| put(|p| p.date = v), label: "Kiểu ngày" }
                        input { r#type: "text", disabled: !named, placeholder: "vd: Chung kết futsal", value: "{p.name}", "aria-label": "Tên thư mục", oninput: |e| put(|p| p.name = e.value()) }
                    }
                }
                div {
                    fieldset { class: "box", legend { "Nơi lưu" }
                        Field { name: "Chính", span { class: "path", title: "{take::base(&p).display()}", "{take::base(&p).display()}" } button { onclick: |_| choose("Chọn nơi lưu", |d| put(|p| p.dest = d)), "Chọn..." } }
                        Field { name: "", Check { on: p.dest2_on, text: "Bản sao", set: |v| { put(|p| p.dest2_on = v); if v && SETTINGS.peek().take.dest2.is_empty() { choose("Chọn nơi lưu bản sao", |d| put(|p| p.dest2 = d)) } } }
                            span { class: "path", title: "{p.dest2}", if p.dest2.is_empty() { "ghi thêm một bản sang ổ khác" } else { "{p.dest2}" } } button { disabled: !p.dest2_on, onclick: |_| choose("Chọn nơi lưu bản sao", |d| put(|p| p.dest2 = d)), "Chọn..." } }
                    }
                    Field { name: "Lọc file",
                        Pick { value: p.lock.clone(), options: vec![("all", "Cả ảnh khoá và không khoá"), ("locked", "Chỉ ảnh đã khoá trong máy (Protect)"), ("unlocked", "Chỉ ảnh không khoá")], set: |v| recount(|p| p.lock = v), label: "Lọc theo khoá" }
                        Pick { value: p.kind.clone(), options: vec![("all", "Chép cả RAW và JPG"), ("raw", "Chỉ chép RAW"), ("jpg", "Chỉ chép JPG")], set: |v| recount(|p| p.kind = v), label: "Loại file" } }
                    Field { name: "", Check { on: p.rename_on, text: "Đổi tên ảnh thành", set: |v| put(|p| p.rename_on = v) } }
                    Field { name: "Mẫu tên", input { r#type: "text", disabled: !p.rename_on, value: "{p.rename}", "aria-label": "Mẫu tên ảnh", oninput: |e| put(|p| p.rename = e.value()) } if p.rename_on { {vars("Chèn biến vào tên ảnh", |p, v| p.rename += v)} } }
                    Field { name: "Số bắt đầu", Count { value: p.start as f32, min: 0.0, max: 999999.0, unit: "", off: !p.rename_on, set: |v| put(|p| p.start = v as u32), label: "Số bắt đầu" } }
                    Field { name: "Caption", select { "aria-label": "Mẫu caption ghi vào ảnh", title: "Ghi người chụp, bản quyền, địa điểm... vào ảnh ngay lúc chép. Tạo mẫu trong hộp Caption (phím I)", disabled: SETTINGS.read().captions.is_empty(), onchange: |e| put(|p| p.words = e.value()),
                        option { value: "", selected: p.words.is_empty(), if SETTINGS.read().captions.is_empty() { "Chưa có mẫu nào (tạo ở hộp Caption, phím I)" } else { "(không ghi caption)" } }
                        for (n, _) in SETTINGS.read().captions.iter() { option { key: "{n}", value: "{n}", selected: *n == p.words, "{n}" } } } }
                    Field { name: "Áp cho ảnh mới",
                        select { "aria-label": "Áp cho ảnh mới", onchange: |e| put(|p| p.then = e.value()),
                            option { value: "", selected: p.then.is_empty(), "(để nguyên ảnh)" }
                            option { value: "full", selected: p.then == "full", "FULL AUTO" }
                            preset::Options { now: p.then.clone() }
                        } }
                    Field { name: "Lưới ảnh", Pick { value: if p.open { "after" } else { "no" }, options: vec![("after", "Mở lưới sau khi chép xong"), ("no", "Không mở lưới")], set: |v: String| put(|p| p.open = v == "after"), label: "Lưới ảnh" } }
                }
            }
            fieldset { class: "box will", legend { "Sẽ chép" }
                dl {
                    dt { "Tới" } dd { if let Some((d, f)) = take::example() { "{d.display()}", small { "  tấm đầu: {f}" } } else { "{take::base(&p).display()}" } }
                    dt { "Số ảnh" } dd { role: "status", match &all {
                        None => rsx! { "Đang đếm..." },
                        Some((v, old)) if v.is_empty() => rsx! { if *old > 0 { "Không có ảnh mới, {old} ảnh đã nhập từ trước" } else { "Chưa có ảnh nào" } },
                        Some((v, old)) => rsx! { "{v.len()} ảnh, {size(v.iter().map(|s| s.bytes()).sum())}" if *old > 0 { ", bỏ qua {old} ảnh đã nhập từ trước" } },
                    } }
                }
            }
            footer {
                button { onclick: close, "Đóng" }
                button { class: "main", disabled: n == 0 || BUSY.read().is_some(), onclick: |_| take::run(), if n > 0 { "Ingest {n} ảnh" } else { "Ingest" } }
            }
        }
    }
}

/// Bộ thiết lập: lưu cả cửa sổ thành một tên, lần sau chọn lại bằng một lần bấm.
#[component]
fn Sets() -> Element {
    let sets = SETTINGS.read().take_sets.clone();
    let now = sets.iter().find(|s| s.1 == take::plan()).map(|s| s.0.clone()).unwrap_or_default();
    let mut naming = use_signal(|| false);
    let mut name = use_signal(String::new);
    rsx! {
        div { class: "sets",
            if naming() {
                input { r#type: "text", placeholder: "Tên bộ thiết lập", value: "{name}", "aria-label": "Tên bộ thiết lập", oninput: move |e| name.set(e.value()), onmounted: move |e| async move { let _ = e.set_focus(true).await; } }
                button { onclick: move |_| { let n = name.peek().trim().to_string(); if !n.is_empty() { tweak(|s| { let p = s.take.clone(); s.take_sets.retain(|x| x.0 != n); s.take_sets.push((n, p)) }) } naming.set(false); name.set(String::new()) }, "Lưu" }
            } else {
                select { "aria-label": "Bộ thiết lập", onchange: |e| { let v = e.value(); let set = SETTINGS.peek().take_sets.iter().find(|s| s.0 == v).map(|s| s.1.clone()); if let Some(p) = set { recount(|q| *q = p) } },
                    option { value: "", selected: now.is_empty(), "Bộ thiết lập" }
                    for (n, _) in sets { option { key: "{n}", value: "{n}", selected: n == now, "{n}" } }
                }
                if !now.is_empty() { button { class: "tiny", onclick: { let n = now.clone(); move |_| tweak(|s| s.take_sets.retain(|x| x.0 != n)) }, "Xoá bộ này" } }
                button { class: "tiny", title: "Lưu các mục đang chọn thành một bộ", onclick: move |_| naming.set(true), "Lưu..." }
            }
        }
    }
}

/// Live Ingest: theo dõi một thư mục (nơi máy chủ FTP, phần mềm chụp nối dây, thẻ Wi-Fi đổ ảnh vào), ảnh mới tự vào app.
#[component]
pub fn Live() -> Element {
    let s = SETTINGS.read().clone();
    let (on, here) = (*folder::LIVE.read(), folder::FOLDER.read().clone());
    let same = s.live_dir.is_empty() || here.as_ref().is_some_and(|h| h.to_string_lossy() == s.live_dir);
    let name = here.as_ref().map(|h| h.file_name().map_or(h.to_string_lossy(), |n| n.to_string_lossy()).to_string());
    let close = |_| *SHEET.write() = None;
    rsx! {
        div { class: "veil", onclick: close }
        section { class: "dialog live", role: "dialog", "aria-label": "Live Ingest",
            h1 { "Live Ingest" }
            p { class: "hint", "Theo dõi một thư mục: máy chủ FTP, phần mềm chụp nối dây hay thẻ Wi-Fi đổ ảnh vào đó thì ảnh tự hiện lên lưới sau vài giây." }
            Field { name: "Thư mục theo dõi", input { r#type: "text", disabled: on, value: "{s.live_dir}", placeholder: "trống: chính thư mục đang mở", "aria-label": "Thư mục theo dõi", onchange: |e| tweak(|s| s.live_dir = e.value().trim().to_string()) }
                button { disabled: on, onclick: |_| choose("Thư mục theo dõi", |d| tweak(|s| s.live_dir = d)), "Chọn..." } }
            if !same {
                Field { name: "Ảnh mới thì",
                    div { class: "stack",
                        label { class: "tick", input { r#type: "radio", name: "how", disabled: on, checked: !s.live_copy || here.is_none(), onchange: |_| tweak(|s| s.live_copy = false) } "Mở thư mục theo dõi, làm việc thẳng ở đó" }
                        label { class: "tick", input { r#type: "radio", name: "how", disabled: on || here.is_none(), checked: s.live_copy && here.is_some(), onchange: |_| tweak(|s| s.live_copy = true) } if let Some(n) = &name { "Chép vào thư mục đang mở: {n}" } else { "Chép vào thư mục đang mở (chưa mở thư mục nào)" } }
                    }
                }
                if s.live_copy && here.is_some() { Field { name: "", Check { on: s.live_old, text: "Lấy cả ảnh đang nằm sẵn trong đó", off: on, set: |v| tweak(|s| s.live_old = v) } } }
            }
            Field { name: "Tự làm cho ảnh mới",
                select { "aria-label": "Tự làm cho ảnh mới", onchange: |e| tweak(|s| s.live_then = e.value()),
                    option { value: "", selected: s.live_then.is_empty(), "(để nguyên ảnh)" }
                    option { value: "full", selected: s.live_then == "full", "FULL AUTO" }
                    preset::Options { now: s.live_then.clone() }
                } }
            if on { p { class: "hint", role: "status", "Đang chạy, đã nhận {folder::LIVED} ảnh từ lúc bật." } }
            footer {
                button { onclick: close, "Đóng" }
                if on { button { onclick: |_| folder::live_on(false), "Tắt Live Ingest" } } else { button { class: "main", disabled: here.is_none() && s.live_dir.is_empty(), onclick: |_| { *SHEET.write() = None; folder::live_on(true) }, "Bật Live Ingest" } }
            }
        }
    }
}
