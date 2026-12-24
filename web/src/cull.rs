//! Tab Culling. Trái: phễu lọc, mỗi dòng vừa là bộ lọc vừa cho biết đã lọc tới đâu. Giữa: lưới hoặc ảnh lớn. Phải: ảnh đang xem.
//! Dưới: các lệnh cho ảnh đang chọn, luôn nằm một chỗ.
use crate::{acts, develop::{Histogram, Stage}, model::*};
use dioxus::prelude::*;
use wasm_bindgen::JsCast;

/// Số cột của lưới đang hiện, cho phím lên / xuống.
pub fn columns() -> usize {
    let doc = web_sys::window().unwrap().document().unwrap();
    let w = doc.get_element_by_id("grid").map_or(0, |e| e.unchecked_into::<web_sys::HtmlElement>().client_width() - 24);
    (w / (*CELL.peek() as i32 + 6)).max(1) as usize
}

#[component]
pub fn Culling() -> Element {
    let big = *PAGE.read() == Page::Loupe;
    rsx! {
        div { class: "cull",
            Rail {}
            main {
                if big {
                    Loupe {}
                } else {
                    Tools {}
                    Grid {}
                }
                Bar {}
            }
            Side {}
        }
    }
}

// ------------------------------------------------------------ cột trái
#[component]
fn Line(name: String, show: Show, #[props(default)] dot: String) -> Element {
    let all = PHOTOS.read();
    let n = all.iter().filter(|p| show.takes(p)).count();
    let part = n as f32 / all.len().max(1) as f32;
    rsx! {
        button {
            class: if *SHOW.read() == show { "line on" } else { "line" },
            onclick: move |_| {
                let now = *SHOW.peek();
                *SHOW.write() = if now == show { Show::All } else { show };
            },
            if !dot.is_empty() {
                i { class: "dot", style: "background:{dot}" }
            }
            span { "{name}" }
            em { "{n}" }
            u { style: "--p:{part}" }
        }
    }
}

#[component]
fn Rail() -> Element {
    rsx! {
        aside { class: "rail",
            h2 { "Lọc" }
            Line { name: "Tất cả", show: Show::All }
            Line { name: "Đã Tag", show: Show::Tagged }
            Line { name: "Chưa xem", show: Show::Fresh }
            Line { name: "Bị loại", show: Show::Rejected }
            Line { name: "Đã chỉnh", show: Show::Edited }
            h2 { "Sao" }
            for n in (1..=5u8).rev() {
                Line { key: "{n}", name: if n == 5 { "★★★★★".to_string() } else { format!("{} trở lên", "★".repeat(n as usize)) }, show: Show::Stars(n) }
            }
            h2 { "Nhãn màu" }
            for (i, (name, hex)) in LABELS.iter().enumerate().skip(1) {
                Line { key: "{i}", name: name.to_string(), show: Show::Label(i as u8), dot: hex.to_string() }
            }
        }
    }
}

// ------------------------------------------------------------ giữa
#[component]
fn Tools() -> Element {
    let (n, all) = (shown().len(), PHOTOS.read().len());
    rsx! {
        div { class: "tools",
            input { r#type: "search", placeholder: "Tìm tên ảnh", value: "{FIND}", "aria-label": "Tìm tên ảnh", oninput: |e| *FIND.write() = e.value() }
            select {
                "aria-label": "Sắp xếp",
                onchange: |e| *SORT.write() = match e.value().as_str() { "name" => Sort::Name, "new" => Sort::Newest, _ => Sort::Taken },
                option { value: "taken", "Giờ chụp" }
                option { value: "new", "Mới nhất trước" }
                option { value: "name", "Tên file" }
            }
            span { class: "count", if n == all { "{all} ảnh" } else { "{n} / {all} ảnh" } }
            label { class: "size",
                "Cỡ ô"
                input { r#type: "range", min: 110, max: 360, value: "{CELL}", oninput: |e| if let Ok(v) = e.value().parse() { *CELL.write() = v } }
            }
        }
    }
}

#[derive(Clone, PartialEq, Props)]
struct CellProps {
    id: u32,
    name: String,
    src: String,
    flag: Flag,
    stars: u8,
    label: u8,
    edited: bool,
    raw: bool,
    picked: bool,
    now: bool,
}

#[allow(non_snake_case)]
fn Cell(p: CellProps) -> Element {
    let id = p.id;
    let class = format!(
        "cell{}{}{}",
        if p.picked { " picked" } else { "" },
        if p.now { " now" } else { "" },
        match p.flag { Flag::Tag => " tag", Flag::Reject => " reject", Flag::None => "" }
    );
    rsx! {
        div {
            class,
            id: "c{id}",
            onclick: move |e: MouseEvent| {
                let m = e.modifiers();
                if m.shift() {
                    let v = shown();
                    let from = NOW.peek().and_then(|n| v.iter().position(|i| *i == n)).unwrap_or(0);
                    let to = v.iter().position(|i| *i == id).unwrap_or(0);
                    *PICKED.write() = v[from.min(to)..=from.max(to)].iter().copied().collect();
                } else if m.ctrl() || m.meta() {
                    let had = !PICKED.write().insert(id);
                    if had {
                        PICKED.write().remove(&id);
                    }
                    *NOW.write() = Some(id);
                } else {
                    pick(id);
                }
            },
            ondoubleclick: move |_| {
                pick(id);
                *PAGE.write() = Page::Loupe;
            },
            img { src: "{p.src}", alt: "{p.name}", draggable: false }
            div { class: "foot",
                if p.label > 0 {
                    i { class: "dot", style: "background:{LABELS[p.label as usize].1}" }
                }
                span { "{p.name}" }
                if p.edited {
                    b { title: "Đã chỉnh", "±" }
                }
                if p.stars > 0 {
                    em { {"★".repeat(p.stars as usize)} }
                }
            }
        }
    }
}

#[component]
fn Grid() -> Element {
    let ids = shown();
    let (all, picked, now) = (PHOTOS.read(), PICKED.read(), *NOW.read());
    use_effect(|| {
        if let Some(n) = *NOW.read() {
            reveal(&format!("c{n}"));
        }
    });
    let cells: Vec<CellProps> = ids.iter().filter_map(|i| all.iter().find(|p| p.id == *i)).map(|p| CellProps {
        id: p.id, name: p.name.clone(), src: p.edited.clone().unwrap_or(p.thumb.clone()), flag: p.flag, stars: p.stars, label: p.label, edited: !p.edit.is_plain(), raw: p.raw,
        picked: picked.contains(&p.id), now: now == Some(p.id),
    }).collect();
    rsx! {
        div { id: "grid", class: "grid", style: "--cell:{CELL}px",
            for c in cells {
                Cell { key: "{c.id}", ..c }
            }
            if ids.is_empty() {
                p { class: "none", "Không có ảnh nào khớp bộ lọc." button { onclick: |_| { *SHOW.write() = Show::All; FIND.write().clear() }, "Hiện tất cả" } }
            }
        }
    }
}

/// Cuộn vừa đủ để thấy phần tử.
fn reveal(id: &str) {
    if let Some(e) = web_sys::window().unwrap().document().unwrap().get_element_by_id(id) {
        let o = web_sys::ScrollIntoViewOptions::new();
        o.set_block(web_sys::ScrollLogicalPosition::Nearest);
        o.set_inline(web_sys::ScrollLogicalPosition::Nearest);
        e.scroll_into_view_with_scroll_into_view_options(&o);
    }
}

/// Dải ảnh nhỏ dưới ảnh lớn (Culling xem lớn và Develop).
#[component]
pub fn Film() -> Element {
    let ids = shown();
    let (all, now) = (PHOTOS.read(), *NOW.read());
    use_effect(|| {
        if let Some(n) = *NOW.read() {
            reveal(&format!("f{n}"));
        }
    });
    rsx! {
        div { class: "film",
            for p in ids.iter().filter_map(|i| all.iter().find(|p| p.id == *i)) {
                button {
                    key: "{p.id}",
                    id: "f{p.id}",
                    class: match (now == Some(p.id), p.flag) { (true, _) => "now", (_, Flag::Reject) => "reject", _ => "" },
                    title: "{p.name}",
                    onclick: { let id = p.id; move |_| pick(id) },
                    img { src: p.edited.as_deref().unwrap_or(&p.thumb), alt: "{p.name}" }
                    if p.flag == Flag::Tag {
                        i { class: "tagged" }
                    }
                }
            }
        }
    }
}

/// Ảnh lớn. Bấm vào ảnh để xem 100 % đúng chỗ bấm, bấm lần nữa để thu về.
#[component]
fn Loupe() -> Element {
    let mut zoom = use_signal(|| None::<(f64, f64)>);
    use_effect(move || {
        let _ = *NOW.read();
        zoom.set(None);
    });
    let Some(p) = current() else { return rsx! {} };
    let k = if let Some((x, y)) = zoom() { format!("transform-origin:{x}% {y}%;transform:scale({})", (p.w as f64 / 900.0).max(2.0)) } else { "transform:none".to_string() };
    rsx! {
        div { class: "loupe",
            onclick: move |e: MouseEvent| {
                let at = e.client_coordinates();
                let doc = web_sys::window().unwrap().document().unwrap();
                let r = doc.query_selector(".loupe img, .loupe canvas").ok().flatten().map(|i| i.get_bounding_client_rect());
                zoom.set(match (zoom(), r) {
                    (None, Some(r)) => Some((((at.x - r.x()) / r.width() * 100.0).clamp(0.0, 100.0), ((at.y - r.y()) / r.height() * 100.0).clamp(0.0, 100.0))),
                    _ => None,
                });
            },
            if p.edit.is_plain() {
                img { src: "{p.full}", class: if zoom().is_some() { "in" }, style: "{k}", alt: "{p.name}", draggable: false }
            } else {
                Stage { style: k }
            }
            if p.flag == Flag::Tag {
                span { class: "badge", "Đã Tag" }
            } else if p.flag == Flag::Reject {
                span { class: "badge no", "Bị loại" }
            }
        }
        Film {}
    }
}

// ------------------------------------------------------------ thanh lệnh
#[component]
fn Bar() -> Element {
    let ids = targets();
    let (n, off) = (ids.len(), ids.is_empty());
    rsx! {
        div { class: "bar",
            span { class: "count", if n == 1 { "1 ảnh" } else { "{n} ảnh đang chọn" } }
            div { class: "set",
                button { disabled: off, title: "Tag (T)", onclick: |_| acts::flag(Flag::Tag), "Tag" kbd { "T" } }
                button { disabled: off, title: "Loại (X)", onclick: |_| acts::flag(Flag::Reject), "Loại" kbd { "X" } }
            }
            div { class: "set stars", title: "Chấm sao (1 tới 5, 0 để xoá)",
                for s in 1..=5u8 {
                    button { key: "{s}", disabled: off, "aria-label": "{s} sao", onclick: move |_| acts::stars(s), "★" }
                }
            }
            div { class: "set dots", title: "Nhãn màu (6 tới 9)",
                for (i, (name, hex)) in LABELS.iter().enumerate().skip(1) {
                    button { key: "{i}", disabled: off, "aria-label": "Nhãn {name}", onclick: move |_| acts::label(i as u8), i { class: "dot", style: "background:{hex}" } }
                }
            }
            div { class: "set",
                button { disabled: off, title: "Tự cân sáng từng ảnh (Ctrl+U)", onclick: |_| acts::tone(), "Auto Tone" }
                button { disabled: off, title: "Chép thiết lập của ảnh đang xem (Ctrl+Shift+C)", onclick: |_| acts::copy(), "Chép" }
                button { disabled: off || CLIP.read().is_none(), title: "Dán cho các ảnh đang chọn (Ctrl+Shift+V)", onclick: |_| acts::paste(), "Dán" }
                button { disabled: off, title: "Bỏ mọi chỉnh sửa (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Bỏ chỉnh" }
            }
        }
    }
}

// ------------------------------------------------------------ cột phải
#[component]
fn Side() -> Element {
    let mut size = use_signal(|| 2048u32);
    let n = targets().len();
    let Some(p) = current() else { return rsx! { aside { class: "side" } } };
    let i = &p.info;
    let shot: Vec<&String> = [&i.shutter, &i.aperture, &i.iso, &i.focal].into_iter().filter(|s| !s.is_empty()).collect();
    let rows = [("Giờ chụp", i.taken.clone()), ("Máy", i.camera.clone()), ("Ống kính", i.lens.clone()), ("Cỡ ảnh", format!("{} × {}", p.w, p.h)), ("Dung lượng", format!("{:.1} MB", p.bytes / 1e6))];
    rsx! {
        aside { class: "side",
            if *PAGE.read() == Page::Cull {
                button { class: "view", title: "Xem lớn (Space)", onclick: |_| *PAGE.write() = Page::Loupe, img { src: p.edited.clone().unwrap_or(p.thumb.clone()), alt: "{p.name}" } }
            }
            Histogram {}
            h3 { "{p.name}" if p.raw { small { "RAW" } } }
            if !shot.is_empty() {
                p { class: "shot", for s in shot { span { "{s}" } } }
            }
            dl {
                for (k, v) in rows.iter().filter(|r| !r.1.is_empty()) {
                    dt { "{k}" }
                    dd { "{v}" }
                }
            }
            button { class: "wide", onclick: |_| acts::go_develop(), "Chỉnh ảnh này" kbd { "D" } }
            h2 { "Xuất JPG" }
            div { class: "pair",
                select { "aria-label": "Cỡ ảnh xuất", onchange: move |e| size.set(e.value().parse().unwrap_or(2048)),
                    option { value: "2048", "2048 px" }
                    option { value: "1600", "1600 px" }
                    option { value: "3000", "3000 px" }
                }
                button { class: "main", disabled: BUSY.read().is_some(), onclick: move |_| acts::export(size()), "Xuất {n} ảnh" }
            }
        }
    }
}
