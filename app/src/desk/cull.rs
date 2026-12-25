//! Tab Culling. Trái: phễu lọc, mỗi dòng vừa là bộ lọc vừa cho biết đã lọc tới đâu. Giữa: lưới hoặc ảnh lớn. Phải: ảnh đang xem.
//! Dưới: các lệnh cho ảnh đang chọn, luôn nằm một chỗ.
use super::{cell, js, PORT};
use crate::{acts, crew, dials::{Histogram, HIST}, folder, look, model::*, pics::Pic, serve::url, settings::tweak, sift, stage};
use ces_core::cull::Why;
use dioxus::prelude::*;

const GAP: f32 = 6.0;
const EDGE: f32 = 12.0;

/// Số cột, bề rộng và chiều cao một ô theo khung nhìn hiện tại.
fn layout(cell: f32, wide: f32) -> (usize, f32, f32) {
    let room = (wide - 2.0 * EDGE).max(120.0);
    let n = ((room + GAP) / (cell + GAP)).floor().max(1.0);
    let w = (room - GAP * (n - 1.0)) / n;
    (n as usize, w, (w - 16.0) * 0.68 + 34.0)
}

/// Số cột của lưới đang hiện, cho phím lên / xuống.
pub fn columns() -> usize {
    layout(crate::settings::SETTINGS.peek().cell as f32, PORT.peek().2).0
}

#[component]
pub fn Culling() -> Element {
    let big = *PAGE.read() == Page::View;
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
            input { r#type: "range", min: 5, max: 95, value: "{value}", style: "--p:{(value - 5.0) / 90.0};--z:0", "aria-label": "Nét tối thiểu", oninput: move |e| if let Ok(v) = e.value().parse() { set.call(v) } }
            output { "{value:.0}" }
        }
    }
}

#[component]
fn Sift() -> Element {
    let r = sift::RULES.read().clone();
    let left = PHOTOS.read().iter().filter(|p| p.report.is_none() && !p.unread).count();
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
        if *sift::LOOKING.read() {
            button { class: "wide", onclick: |_| sift::stop(), "Dừng" }
        } else {
            button { class: "wide main", disabled: left == 0 || BUSY.read().is_some(), onclick: |_| sift::run(), if left > 0 { "Lọc {left} ảnh" } else { "Đã lọc xong" } }
        }
    }
}

// ------------------------------------------------------------ giữa
#[component]
fn Tools() -> Element {
    let (n, all, hidden) = (shown().len(), PHOTOS.read().len(), *folder::PAIRS.read());
    let c = cell();
    rsx! {
        div { class: "tools",
            input { r#type: "search", placeholder: "Tìm tên ảnh", value: "{FIND}", "aria-label": "Tìm tên ảnh", oninput: |e| *FIND.write() = e.value() }
            select {
                "aria-label": "Sắp xếp",
                onchange: |e| *SORT.write() = match e.value().as_str() { "name" => Sort::Name, "new" => Sort::Newest, "best" => Sort::Best, _ => Sort::Taken },
                for (v, name, s) in [("taken", "Giờ chụp", Sort::Taken), ("new", "Mới nhất trước", Sort::Newest), ("name", "Tên file", Sort::Name), ("best", "Đẹp nhất trước", Sort::Best)] {
                    option { key: "{v}", value: v, selected: *SORT.read() == s, "{name}" }
                }
            }
            span { class: "count", title: if hidden > 0 { "{hidden} file RAW có JPG cùng tên được ẩn, mỗi tấm chỉ hiện một lần" }, if n == all { "{all} ảnh" } else { "{n} / {all} ảnh" } if hidden > 0 { ", ẩn {hidden} RAW" } }
            label { class: "size",
                "Cỡ ô"
                input { r#type: "range", min: 110, max: 420, value: "{c}", style: "--p:{(c - 110.0) / 310.0};--z:0", oninput: |e| if let Ok(v) = e.value().parse() { tweak(|s| s.cell = v) } }
            }
        }
    }
}

#[derive(Clone, PartialEq, Props)]
struct CellProps {
    id: u32,
    ver: u32,
    name: String,
    flag: Flag,
    why: Option<&'static str>,
    stars: u8,
    label: u8,
    edited: bool,
    raw: bool,
    unread: bool,
    picked: bool,
    now: bool,
    x: f32,
    y: f32,
}

fn click(id: u32, e: MouseEvent) {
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
            style: "transform:translate({p.x}px,{p.y}px)",
            onclick: move |e| click(id, e),
            ondoubleclick: move |_| {
                pick(id);
                *PAGE.write() = Page::View;
            },
            if p.unread {
                div { class: "broken", "Không đọc được file này" }
            } else {
                img { src: url("t", id, p.ver), alt: "", draggable: "false" }
            }
            div { class: "foot",
                if p.label > 0 {
                    i { class: "dot", style: "background:{LABELS[p.label as usize].1}" }
                }
                span { "{p.name}" }
                if p.raw {
                    small { "RAW" }
                }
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

/// Lưới chỉ vẽ các hàng trong tầm mắt và hai hàng hai đầu: thư mục vài nghìn ảnh vẫn cuộn nhẹ.
#[component]
fn Grid() -> Element {
    let ids = use_memo(shown);
    let (all, picked, now) = (PHOTOS.read(), PICKED.read(), *NOW.read());
    let (top, tall, wide) = *PORT.read();
    let (n, w, h) = layout(cell(), wide);
    let row = h + GAP;
    let ids_ = ids.read();
    let first = ((top - EDGE) / row).floor().max(0.0) as usize;
    let (from, to) = (first.saturating_sub(2) * n, ((first + (tall / row).ceil() as usize + 3) * n).min(ids_.len()));
    let spots = &ids_[from.min(to)..to];
    // ảnh trong tầm mắt được làm bản nét trước, tính từ hàng trên cùng đang thấy
    folder::wish(ids_[(first * n).min(ids_.len())..to].iter().chain(spots).copied().collect());
    use_effect(move || {
        let Some(at) = NOW.read().and_then(|n| ids.read().iter().position(|i| *i == n)) else { return };
        let (n, _, h) = layout(cell(), PORT.peek().2);
        let y = EDGE + (at / n) as f32 * (h + GAP);
        js(format!("cesReveal({y},{})", y + h));
    });
    let by: std::collections::HashMap<u32, &Photo> = all.iter().map(|p| (p.id, p)).collect();
    let cells: Vec<CellProps> = spots.iter().enumerate().filter_map(|(k, i)| Some((from + k, *by.get(i)?))).map(|(k, p)| CellProps {
        id: p.id, ver: p.ver, name: p.name.clone(), flag: p.flag, why: p.auto.as_ref().filter(|_| p.flag == Flag::None).map(sift::short), stars: p.stars, label: p.label, edited: !p.edit.is_plain(), raw: p.raw, unread: p.unread,
        picked: picked.contains(&p.id), now: now == Some(p.id), x: EDGE + (k % n) as f32 * (w + GAP), y: EDGE + (k / n) as f32 * row,
    }).collect();
    let none = ids_.is_empty();
    let full = EDGE * 2.0 + ids_.len().div_ceil(n) as f32 * row;
    rsx! {
        div { id: "grid", class: "grid", onmounted: move |_| js(format!("cesGrid({})", PORT.peek().0)),
            div { class: "sheetful", style: "height:{full}px;--w:{w}px;--h:{h}px",
                for c in cells {
                    Cell { key: "{c.id}", ..c }
                }
            }
            if none {
                p { class: "none", "Không có ảnh nào khớp bộ lọc." button { onclick: |_| { *SHOW.write() = Show::All; FIND.write().clear() }, "Hiện tất cả" } }
            }
        }
    }
}

/// Dải ảnh nhỏ dưới ảnh lớn (Culling xem lớn và Develop): vài chục ảnh quanh ảnh đang xem.
#[component]
pub fn Film() -> Element {
    const SIDE: usize = 40;
    let ids = use_memo(shown);
    let (all, now) = (PHOTOS.read(), *NOW.read());
    use_effect(move || {
        let _ = (*NOW.read(), ids.read().len());
        js("requestAnimationFrame(cesFilm)".into());
    });
    let ids = ids.read();
    let at = ids.iter().position(|i| Some(*i) == now).unwrap_or(0);
    let near = &ids[at.saturating_sub(SIDE)..(at + SIDE).min(ids.len())];
    folder::wish(ids[at.min(ids.len().saturating_sub(1))..(at + 12).min(ids.len())].iter().chain(near).copied().collect());
    rsx! {
        div { class: "film",
            for p in near.iter().filter_map(|i| all.iter().find(|p| p.id == *i)) {
                button {
                    key: "{p.id}",
                    class: match (now == Some(p.id), p.out()) { (true, _) => "now", (_, true) => "reject", _ => "" },
                    title: "{p.name}",
                    style: "--r:{p.ratio()}",
                    onclick: { let id = p.id; move |_| pick(id) },
                    img { src: url("t", p.id, p.ver), alt: "{p.name}", draggable: "false" }
                    if p.flag == Flag::Tag {
                        i { class: "tagged" }
                    }
                }
            }
        }
    }
}

/// Ảnh lớn. Bấm vào ảnh để xem 100 % đúng chỗ bấm, bấm lần nữa để thu về (desk.js).
#[component]
fn Loupe() -> Element {
    use_effect(|| {
        let _ = *NOW.read();
        js("unzoom()".into());
    });
    let Some(p) = current() else { return rsx! {} };
    let (large, sharp) = (look::large_ready(&p), look::sharp_ready(&p));
    rsx! {
        div { class: "loupe",
            div { key: "{p.id}", class: "zoom", "data-id": "{p.id}", "data-ver": "{p.ver}", "data-w": "{p.w}", style: "--r:{p.ratio()}",
                img { src: url("t", p.id, p.ver), alt: "", draggable: "false" }
                if large {
                    img { src: url("v", p.id, p.ver), alt: "{p.name}", draggable: "false" }
                }
                if sharp {
                    img { src: url("f", p.id, p.ver), alt: "", draggable: "false" }
                }
            }
            if p.flag == Flag::Tag {
                span { class: "badge", "Đã Tag" }
            } else if p.out() {
                span { class: "badge no", if let Some((_, w)) = p.auto.as_ref().filter(|_| p.flag == Flag::None) { "Bị loại: {w}" } else { "Bị loại" } }
            }
            if p.stars > 0 {
                span { class: "badge stars", {"★".repeat(p.stars as usize)} }
            }
        }
        Film {}
    }
}

// ------------------------------------------------------------ thanh lệnh
#[component]
fn Bar() -> Element {
    let n = targets().len();
    let (off, busy) = (n == 0, BUSY.read().is_some());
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
                button { class: "main", disabled: off || busy, title: "Một nút làm hết: AI Auto Tone, Auto màu, trắng da nhẹ, riêng từng ảnh (Ctrl+Shift+U). Không tự xuất.", onclick: |_| acts::auto(3), "FULL AUTO" }
                button { disabled: off || busy, title: "AI nhận cảnh, đo sáng theo da rồi tự kéo các thanh, riêng từng ảnh (Ctrl+U)", onclick: |_| acts::auto(1), "Auto Tone" }
                button { disabled: off || busy, title: "Tự cân các màu ở Color Mixer, riêng từng ảnh", onclick: |_| acts::auto(2), "Auto màu" }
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
    // biểu đồ sáng của ảnh đang xem, tính từ ảnh nhỏ cho nhẹ
    let want = use_memo(|| current().map(|p| (p.id, p.ver)));
    use_effect(move || {
        let Some(p) = want().and_then(|w| photo(w.0)) else { return };
        spawn(async move {
            let id = p.id;
            let h = crew::run(move || crew::small(&p).map(|s| stage::histogram(&if p.edit.is_plain() { s } else { Pic::from(&crew::develop(&s.plane(), p.id, &p.edit)) }, 1))).await;
            if let (Some(Ok(h)), true) = (h, *NOW.peek() == Some(id)) {
                *HIST.write() = h;
            }
        });
    });
    let Some(p) = current() else { return rsx! { aside { class: "side" } } };
    let i = &p.info;
    let shot: Vec<&String> = [&i.shutter, &i.aperture, &i.iso, &i.focal].into_iter().filter(|s| !s.is_empty()).collect();
    let seen = p.report.as_ref().map(|r| {
        let who = match r.whole { Some(true) => ", trọn khung", Some(false) => ", bị cắt", None => "" };
        (format!("nét {:.0}{who}", r.subject), if r.faces.is_empty() { "không thấy".into() } else { format!("{}{}", r.faces.len(), r.face.map_or(", nhỏ".into(), |f| format!(", nét {f:.0}"))) })
    });
    let rows = [("Giờ chụp", i.taken.clone()), ("Máy", i.camera.clone()), ("Ống kính", i.lens.clone()), ("Cỡ ảnh", if p.w > 0 { format!("{} × {}", p.w, p.h) } else { String::new() }), ("Dung lượng", format!("{:.1} MB", p.bytes as f64 / 1e6))];
    rsx! {
        aside { class: "side",
            if *PAGE.read() == Page::Grid {
                button { class: "view", title: "Xem lớn (Space)", onclick: |_| *PAGE.write() = Page::View, img { src: url("t", p.id, p.ver), alt: "{p.name}" } }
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
            button { class: "wide", onclick: |_| *PAGE.write() = Page::Develop, "Chỉnh ảnh này" kbd { "D" } }
        }
    }
}
