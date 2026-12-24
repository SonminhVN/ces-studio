//! Tab Culling. Trái: phễu lọc, mỗi dòng vừa là bộ lọc vừa cho biết đã lọc tới đâu. Giữa: lưới hoặc ảnh lớn. Phải: ảnh đang xem.
//! Dưới: các lệnh cho ảnh đang chọn, luôn nằm một chỗ.
use crate::{acts, develop::{Histogram, Stage}, model::*, sift};
use ces_core::cull::Why;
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
            h2 { "Ảnh" }
            Line { name: "Tất cả", show: Show::All }
            Line { name: "Đã Tag", show: Show::Tagged }
            Line { name: "Chưa xem", show: Show::Fresh }
            Line { name: "Bị loại", show: Show::Rejected }
            Line { name: "Đã chỉnh", show: Show::Edited }
            Sift {}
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

/// Một tiêu chí: ô bật tắt, và số ảnh nó đang loại (bấm vào số để xem các ảnh đó).
#[component]
fn Rule(name: String, why: Why, on: bool, set: EventHandler<bool>, #[props(default)] tip: String) -> Element {
    let n = PHOTOS.read().iter().filter(|p| Show::Why(why).takes(p)).count();
    let here = *SHOW.read() == Show::Why(why);
    rsx! {
        div { class: "rule", title: "{tip}",
            label {
                input { r#type: "checkbox", checked: on, onchange: move |e| set.call(e.checked()) }
                "{name}"
            }
            if n > 0 {
                button { class: if here { "on" }, "aria-label": "Xem {n} ảnh bị loại vì {name}", onclick: move |_| *SHOW.write() = if here { Show::All } else { Show::Why(why) }, "{n}" }
            }
        }
    }
}

/// Ngưỡng độ nét của một tiêu chí.
#[component]
fn Least(value: f32, set: EventHandler<f32>) -> Element {
    rsx! {
        div { class: "least",
            input { r#type: "range", min: 5, max: 95, value: "{value}", "aria-label": "Nét tối thiểu", oninput: move |e| if let Ok(v) = e.value().parse() { set.call(v) } }
            output { "{value:.0}" }
        }
    }
}

#[component]
fn Sift() -> Element {
    let r = sift::RULES.read().clone();
    let (left, looking) = (sift::waiting().len(), *sift::LOOKING.read());
    rsx! {
        h2 { "Lọc tự động" }
        Rule { name: "Cắt đầu, cắt chân", why: Why::Cut, on: r.whole, set: |v| sift::rule(|r| r.whole = v), tip: "Loại ảnh mà chủ thể bị mép khung cắt. Chụp chân dung nửa người thì bỏ tick." }
        Rule { name: "Chủ thể mờ", why: Why::Subject, on: r.subject.is_some(), set: |v: bool| sift::rule(|r| r.subject = v.then_some(30.0)), tip: "Đo độ nét trên người chính, không tính nền." }
        if let Some(v) = r.subject {
            Least { value: v, set: |v| sift::rule(|r| r.subject = Some(v)) }
        }
        Rule { name: "Mặt mờ", why: Why::Face, on: r.face.is_some(), set: |v: bool| sift::rule(|r| r.face = v.then_some(40.0)), tip: "Đo độ nét của khuôn mặt lớn nhất." }
        if let Some(v) = r.face {
            Least { value: v, set: |v| sift::rule(|r| r.face = Some(v)) }
        }
        Rule { name: "Không có mặt người", why: Why::NoFace, on: r.need_face, set: |v| sift::rule(|r| r.need_face = v) }
        Rule { name: "Cháy sáng, quá tối", why: Why::Light, on: r.light, set: |v| sift::rule(|r| r.light = v) }
        Rule { name: "Trùng, giữ tấm đẹp", why: Why::Twin, on: r.best, set: |v| sift::rule(|r| r.best = v), tip: "Các ảnh chụp liền nhau, giống nhau: chỉ giữ tấm nét và đủ người nhất." }
        if looking {
            button { class: "wide", onclick: |_| sift::stop(), "Dừng" }
        } else {
            button { class: "wide main", disabled: left == 0 || BUSY.read().is_some(), onclick: |_| sift::run(), if left > 0 { "Lọc {left} ảnh" } else { "Đã lọc xong" } }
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
                onchange: |e| *SORT.write() = match e.value().as_str() { "name" => Sort::Name, "new" => Sort::Newest, "best" => Sort::Best, _ => Sort::Taken },
                option { value: "taken", "Giờ chụp" }
                option { value: "new", "Mới nhất trước" }
                option { value: "name", "Tên file" }
                option { value: "best", "Đẹp nhất trước" }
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
    why: Option<&'static str>,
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
        match p.flag { Flag::Tag => " tag", Flag::Reject => " reject", Flag::None if p.why.is_some() => " reject", Flag::None => "" }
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
                if let Some(w) = p.why {
                    s { "{w}" }
                }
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
        id: p.id, name: p.name.clone(), src: p.edited.clone().unwrap_or(p.thumb.clone()), flag: p.flag, why: p.auto.as_ref().filter(|_| p.flag == Flag::None).map(sift::short), stars: p.stars, label: p.label, edited: !p.edit.is_plain(), raw: p.raw,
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
                    class: match (now == Some(p.id), p.out()) { (true, _) => "now", (_, true) => "reject", _ => "" },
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
            } else if p.out() {
                span { class: "badge no", if let Some((_, w)) = p.auto.as_ref().filter(|_| p.flag == Flag::None) { "Bị loại: {w}" } else { "Bị loại" } }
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
                button { class: "main", disabled: off || BUSY.read().is_some(), title: "Một nút làm hết: AI Auto Tone, Auto màu, trắng da nhẹ, riêng từng ảnh (Ctrl+Shift+U). Không tự xuất.", onclick: |_| acts::full(), "FULL AUTO" }
                button { disabled: off, title: "AI nhận cảnh, đo sáng theo da rồi tự kéo các thanh, riêng từng ảnh (Ctrl+U)", onclick: |_| acts::tone(), "Auto Tone" }
                button { disabled: off, title: "Tự cân các màu ở Color Mixer, riêng từng ảnh", onclick: |_| acts::colour(), "Auto màu" }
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
    let seen = p.report.as_ref().map(|r| {
        let who = match r.whole { Some(true) => ", trọn khung", Some(false) => ", bị cắt", None => "" };
        (format!("nét {:.0}{who}", r.subject), if r.faces.is_empty() { "không thấy".into() } else { format!("{}{}", r.faces.len(), r.face.map_or(", nhỏ".into(), |f| format!(", nét {f:.0}"))) })
    });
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
            if let Some((who, face)) = seen {
                dl { class: "seen",
                    dt { "Chủ thể" } dd { "{who}" }
                    dt { "Khuôn mặt" } dd { "{face}" }
                }
            }
            if let Some((_, w)) = p.auto.as_ref().filter(|_| p.flag == Flag::None) {
                p { class: "why", "Bị loại: {w}." button { onclick: |_| acts::flag(Flag::Reject), "Giữ lại" kbd { "X" } } }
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
