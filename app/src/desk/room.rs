//! Khung chung của Develop và Retouch, bố cục như bản 1.x: cột trái, ảnh, thanh dưới ảnh; dải ảnh nằm dưới hai phần đó; cột phải cao hết cửa sổ, histogram và
//! dãy công cụ đứng yên ở trên, Sync và Reset đứng yên ở đáy, chỉ phần giữa cuộn.
use super::{film::{Film, SIZES}, develop::{Stage, Taken}, js, left::Left, local::PINS, menubar::{act, go, line, open_at, tick, Entry}, panels::Vectorscope, tether::TetherBar, tools::{self, Strip}};
use crate::{acts, dials::*, folder, model::*, settings::{tweak, SETTINGS}, tones};
use ces_core::photo::Edit;
use dioxus::prelude::*;

// ------------------------------------------------------------ biểu tượng, vẽ lại từ bản 1.x (khung 20 x 20)
pub const CROP: &str = "M5 1.5V15H18.5M1.5 5H15V18.5M7.5 12.5L12.5 7.5";
const HEAL: &str = "M4 10.9L10.9 4A3.6 3.6 0 0 1 16 9.1L9.1 16A3.6 3.6 0 0 1 4 10.9zM5.3 9.6L10.4 14.7M9.6 5.3L14.7 10.4M8.2 10h.01M10 8.2h.01M10 11.8h.01M11.8 10h.01";
const EYE: &str = "M1.5 10Q10 2 18.5 10Q10 18 1.5 10zM10 13.4a3.4 3.4 0 1 0 0-6.8a3.4 3.4 0 0 0 0 6.8M10 10h.01";
const MASK: &str = "M10 17.5a7.5 7.5 0 1 0 0-15a7.5 7.5 0 0 0 0 15";
const LOUPE: &str = "M4 4H16A1.5 1.5 0 0 1 17.5 5.5V14.5A1.5 1.5 0 0 1 16 16H4A1.5 1.5 0 0 1 2.5 14.5V5.5A1.5 1.5 0 0 1 4 4zM4.5 14L8.5 9.5L11 12L13 10.5L15.5 14";
const PAIR: &str = "M3 4H17A1.5 1.5 0 0 1 18.5 5.5V14.5A1.5 1.5 0 0 1 17 16H3A1.5 1.5 0 0 1 1.5 14.5V5.5A1.5 1.5 0 0 1 3 4zM10 4V16M3.5 7L5.85 10M8.2 7L5.85 10V13.5M11.8 7L14.15 10M16.5 7L14.15 10V13.5";
const FLAG: &str = "M5 2.5V18M5 3.5H16L13 7.5L16 11.5H5";
const NO: &str = "M5 2.5V18M5 3.5H16V11.5H5M8.5 5.5L12.5 9.5M12.5 5.5L8.5 9.5";
pub const PULL: &str = "M10 13.2a3.2 3.2 0 1 0 0-6.4a3.2 3.2 0 0 0 0 6.4M10 1.6L12.8 5H7.2zM10 18.4L7.2 15H12.8z";
pub const DROP: &str = "M10 2.5C10 2.5 4.5 9 4.5 12.5A5.5 5.5 0 0 0 15.5 12.5C15.5 9 10 2.5 10 2.5z";
const SPARK: &str = "M8 3C8.7 7.3 9.7 8.3 14 9C9.7 9.7 8.7 10.7 8 15C7.3 10.7 6.3 9.7 2 9C6.3 8.3 7.3 7.3 8 3zM15 11.2C15.4 13.6 15.9 14.1 18.2 14.6C15.9 15.1 15.4 15.6 15 18C14.6 15.6 14.1 15.1 11.8 14.6C14.1 14.1 14.6 13.6 15 11.2z";

#[component]
pub fn Glyph(d: &'static str, #[props(default)] full: bool) -> Element {
    rsx! { svg { class: if full { "glyph solid" } else { "glyph" }, view_box: "0 0 20 20", "aria-hidden": "true", path { d } if d == MASK { path { d: "M10 2.5a7.5 7.5 0 0 0 0 15z", fill: "currentColor" } } } }
}

#[component]
pub fn Spark() -> Element {
    rsx! { Glyph { d: SPARK, full: true } }
}

/// Các công cụ trên ảnh, chỉ hình, tên ở chú thích.
pub const TOOLS: [(Tool, &str, &str, &str); 4] = [(Tool::Crop, CROP, "Crop", "Crop Overlay: cắt và xoay thẳng (R)"), (Tool::Spot, HEAL, "Vết bụi", "Spot Removal: xoá đốm (Q)"), (Tool::Eye, EYE, "Mắt đỏ", "Red Eye Correction: sửa mắt đỏ"),
    (Tool::Mask, MASK, "Masking", "Masking: chỉnh cục bộ (Shift+W, M, Shift+M, K), nắn dáng người")];

// ------------------------------------------------------------ histogram
/// Vùng của histogram: (tên, thanh, từ, đến).
const ZONES: [(&str, usize, f32, f32); 5] = [("Blacks", 7, 0.0, 0.1), ("Shadows", 5, 0.1, 0.33), ("Exposure", 2, 0.33, 0.66), ("Highlights", 4, 0.66, 0.9), ("Whites", 6, 0.9, 1.0)];
/// Đang kéo: (vùng, chỗ bắt đầu, số lúc bắt đầu).
static HELD: GlobalSignal<Option<(usize, f32, f32)>> = Signal::global(|| None);

/// Kéo ngang trên histogram: chỉnh thanh của vùng dưới con trỏ.
pub fn hist_hand(what: &str, x: f32) {
    if what == "right" { return scope_menu() }
    if what == "down" {
        let i = ZONES.iter().position(|z| x < z.3).unwrap_or(4);
        *HELD.write() = Some((i, x, seen().get(ZONES[i].1)));
        return;
    }
    let Some((i, from, was)) = *HELD.peek() else { return };
    let (name, dial, ..) = ZONES[i];
    let v = if dial == 2 { ((was + (x - from) * 5.0).clamp(-5.0, 5.0) * 100.0).round() / 100.0 } else { (was + (x - from) * 200.0).round().clamp(-100.0, 100.0) };
    if what == "move" {
        let mut e = seen();
        e.set(dial, v);
        *DRAFT.write() = Some(e);
    } else if what == "up" {
        *HELD.write() = None;
        *DRAFT.write() = None;
        if v != was { acts::pull(crate::model::hand(), name, move |old| { let mut e = old.clone(); e.set(dial, v); e }) }
    }
}

fn scope_menu() {
    let face = *PAGE.peek() == Page::Retouch;
    let s = SETTINGS.peek().vector;
    open_at(vec![tick("Vectorscope", "", if face { s.face } else { s.show }, move || tweak(|t| if face { t.vector.face = !t.vector.face } else { t.vector.show = !t.vector.show }))]);
}

#[component]
fn Scopes(face: bool) -> Element {
    let (h, e, on) = (HIST.read(), seen(), *BURNT.read());
    let top = { let mut all: Vec<u32> = h.iter().copied().collect(); all.sort_unstable(); all.get(all.len() * 97 / 100).copied().unwrap_or(1).max(1) as f32 };
    let way = |k: usize| if h.len() < 192 { String::new() } else { (0..64).map(|i| format!("L{:.2} {:.1}", i as f32 * 100.0 / 63.0, 40.0 * (1.0 - (h[k * 64 + i] as f32 / top).min(1.0)))).collect() };
    let whole = h.iter().take(64).sum::<u32>().max(1) as f32;
    // có điểm ảnh mất vùng tối, cháy sáng thì tam giác có màu
    let (dark, light) = if h.len() < 192 { (false, false) } else { ((0..3).all(|k| h[k * 64] as f32 / whole > 0.002), (0..3).any(|k| h[k * 64 + 63] as f32 / whole > 0.002)) };
    let flip = |bit: u8| move |_| { let now = *BURNT.peek(); *BURNT.write() = now ^ bit };
    let show = { let s = SETTINGS.read().vector; if face { s.face } else { s.show } };
    rsx! {
        div { class: "scopes",
            div { class: "histo", title: "Kéo ngang để chỉnh Blacks, Shadows, Exposure, Highlights, Whites. Chuột phải: ẩn, hiện Vectorscope",
                button { class: if on & 1 > 0 { "tri dark on" } else { "tri dark" }, "data-hot": dark, "aria-pressed": on & 1 > 0, "aria-label": "Báo mất vùng tối", title: "Tô xanh chỗ mất vùng tối (J: cả hai)", onclick: flip(1) }
                button { class: if on & 2 > 0 { "tri light on" } else { "tri light" }, "data-hot": light, "aria-pressed": on & 2 > 0, "aria-label": "Báo cháy sáng", title: "Tô đỏ chỗ cháy sáng (J: cả hai)", onclick: flip(2) }
                div { class: "bars", "data-pad": "hist",
                    svg { view_box: "0 0 100 40", preserve_aspect_ratio: "none", "aria-hidden": "true",
                        for x in [25, 50, 75] { path { key: "{x}", class: "grid", d: "M{x} 0V40" } }
                        for (k, c) in ["#be2828", "#28a028", "#3250d2"].into_iter().enumerate() { path { key: "c{k}", class: "add", d: "M0 40{way(k)}L100 40Z", fill: c } }
                    }
                    for (name, dial, a, b) in ZONES { i { key: "{name}", style: "left:{a * 100.0}%;width:{(b - a) * 100.0}%", "data-say": format!("{name}  {}", say(-1.0, if dial == 2 { 0.01 } else { 1.0 }, e.get(dial))) } }
                }
                Taken {}
                p { id: "probe", class: "shot mid" }
            }
            if show { Vectorscope { face } }
        }
    }
}

// ------------------------------------------------------------ thanh dưới ảnh
const VIEWS: [&str; 4] = ["Trái | Phải", "Trên | Dưới", "Chia đôi trái | phải", "Chia đôi trên | dưới"];
const ZOOMS: [(&str, &str); 8] = [("fit", "Fit"), ("fill", "Fill"), ("0.25", "1:4"), ("0.5", "1:2"), ("one", "1:1"), ("two", "2:1"), ("3", "3:1"), ("4", "4:1")];

/// Xem trước và sau cùng lúc. how: 0 là thôi, 1 tới 4 theo VIEWS.
pub fn compare(how: u8) {
    *SPLIT.write() = how;
    if how > 0 { tweak(|s| s.split = how) }
    js("if (zoom.el) place(zoom.el, 1, 0, 0); cesFit()".into());
}

/// Loupe, Trước / Sau, cờ, sao, zoom; đang cầm công cụ thì thêm Hiện ghim và Xong.
#[component]
fn Under() -> Element {
    let (split, how, before, tool, pins) = (*SPLIT.read(), SETTINGS.read().split.clamp(1, 4), *BEFORE.read(), *TOOL.read(), *PINS.read());
    let (tag, no, stars) = current().map_or((false, false, 0), |p| (p.flag == Flag::Tag, p.out(), p.stars));
    rsx! {
        div { class: "under", role: "toolbar", "aria-label": "Thanh dưới ảnh",
            button { class: if split == 0 { "pic on" } else { "pic" }, title: "Loupe: một ảnh", "aria-label": "Loupe", onclick: |_| compare(0), Glyph { d: LOUPE } }
            button { class: if split > 0 { "pic on" } else { "pic" }, title: "Trước / Sau (Y: trái | phải, Alt+Y: trên | dưới, Shift+Y: chia đôi)", "aria-label": "Trước / Sau", onclick: move |_| compare(if split > 0 { 0 } else { how }), Glyph { d: PAIR } }
            select { "aria-label": "Kiểu so trước sau", title: "Trước / Sau", onchange: |e| compare(e.value().parse().unwrap_or(1)), for (i, n) in VIEWS.iter().enumerate() { option { key: "{n}", value: "{i + 1}", selected: i as u8 + 1 == how, "{n}" } } }
            button { class: if before { "word on" } else { "word" }, "aria-pressed": before, title: "Xem ảnh trước khi chỉnh (\\)", onclick: move |_| *BEFORE.write() = !before, "Trước \\" }
            i { class: "gap" }
            button { class: if tag { "pic on" } else { "pic" }, title: "Tag / bỏ Tag (T)", "aria-label": "Tag", onclick: |_| acts::flag(Flag::Tag), Glyph { d: FLAG, full: tag } }
            button { class: if no { "pic no" } else { "pic" }, title: "Loại / bỏ loại (X)", "aria-label": "Loại", onclick: |_| acts::flag(Flag::Reject), Glyph { d: NO } }
            span { class: "rate", for i in 1..=5u8 { button { key: "{i}", class: if i <= stars { "on" }, title: "{i} sao (phím {i})", "aria-label": "{i} sao", onclick: move |_| acts::stars(i), "★" } } }
            i { class: "gap" }
            label { "Zoom" select { id: "zoomsel", "aria-label": "Zoom", onchange: |e| js(format!("cesZoom('{}')", e.value().replace('\'', ""))), for (k, t) in ZOOMS { option { key: "{k}", value: k, "{t}" } } option { value: "", hidden: true, "" } } }
            if tool != Tool::None {
                i { class: "push" }
                if matches!(tool, Tool::Spot | Tool::Eye | Tool::Mask) { label { "Hiện ghim:" select { "aria-label": "Hiện ghim", onchange: |e| *PINS.write() = e.value().parse().unwrap_or(0), for (i, n) in ["Tự động", "Luôn hiện", "Ẩn"].into_iter().enumerate() { option { key: "{n}", value: "{i}", selected: i as u8 == pins, "{n}" } } } } }
                button { class: "btn", title: "Đóng công cụ (Enter)", onclick: |_| tools::hold(Tool::None), "Xong" }
            }
        }
    }
}

// ------------------------------------------------------------ đáy cột phải: Auto Sync, Sync, Reset
/// Mọi cách Sync, như nút ▾ của bản 1.x.
pub fn sync_list() -> Vec<Entry> {
    let (last, many) = (acts::recent(), PICKED.peek().len() > 1);
    let name = |i: usize| last.get(i).map(|p| format!(": {}", p.name)).unwrap_or_default();
    let first = acts::first_picked().and_then(photo).map(|p| format!(": {}", p.name));
    vec![
        act(format!("Sync thiết lập gần nhất{}", name(0)), "Ctrl+Alt+V", !last.is_empty(), || acts::paste_recent(0)),
        act(format!("Sync thiết lập trước đó{}", name(1)), "", last.len() > 1, || acts::paste_recent(1)),
        line(),
        act(format!("Quick Sync từ ảnh chọn trước{}", first.clone().unwrap_or_default()), "Ctrl+Alt+S", first.is_some(), || *SHEET.write() = Some(Sheet::QuickSync)),
        act("Sync từ ảnh đang xem...", "Ctrl+Shift+S", many, || *SHEET.write() = Some(Sheet::Sync(true))),
        line(),
        act("Đồng bộ màu theo ảnh đang xem (bù từng góc máy)", "Ctrl+Alt+M", many, tones::together),
    ]
}

#[component]
fn SyncBar(face: bool) -> Element {
    let (auto, many) = (*TOGETHER.read(), PICKED.read().len() > 1);
    let quick = many && !auto;
    rsx! {
        footer { class: "syncbar",
            input { r#type: "checkbox", checked: auto, "aria-label": "Auto Sync", title: "Auto Sync: mỗi thay đổi áp cho TẤT CẢ ảnh đang chọn", onchange: |e| *TOGETHER.write() = e.checked() }
            button { class: if quick { "main sync" } else { "btn sync" }, title: if quick { "Quick Sync (Ctrl+Alt+S): chép từ ảnh chọn trước sang các ảnh chọn sau, có hộp để tích mục cần chép" } else { "Dán thiết lập ảnh đã chỉnh gần nhất (Ctrl+Alt+V) hoặc trước đó cho ảnh đang chọn" },
                onclick: move |_| if quick { *SHEET.write() = Some(Sheet::QuickSync) } else if !many { open_at(sync_list()) }, if quick { "Quick Sync" } else if many { "Auto Sync" } else { "Sync" } }
            button { class: "more", title: "Các lựa chọn Sync", "aria-label": "Các lựa chọn Sync", onclick: |_| open_at(sync_list()), "▾" }
            if face {
                button { class: "btn", title: "Bỏ retouch của các ảnh đang chọn (màu và crop giữ nguyên) (Ctrl+Shift+R)", onclick: |_| apply_level("Bỏ retouch", Default::default()), "Reset" }
            } else {
                button { class: "btn", title: "Xoá mọi chỉnh của ảnh đang chọn (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Reset" }
            }
        }
    }
}

#[component]
pub fn Room(face: bool, children: Element) -> Element {
    let [_, l, r] = *SIZES.read();
    // cột vừa đổi cỡ, dải ảnh vừa cao lên: khung ảnh phải đo lại
    use_effect(|| { let _ = SIZES.read(); js("cesFit()".into()) });
    rsx! {
        div { class: "dev lrc", style: "--lw:{l}px;--rw:{r}px",
            if SESSION.read().is_some() { aside { class: "rail left idle" } } else { Left {} }
            i { class: "edge left", "data-size": "1", "data-now": "{l}", title: "Kéo để đổi bề rộng cột trái" }
            main { Stage {} Under {} TetherBar {} }
            div { class: "below", Film {} }
            i { class: "edge right", "data-size": "2", "data-now": "{r}", title: "Kéo để đổi bề rộng cột phải" }
            aside { class: if face { "side panels retouch" } else { "side panels" },
                Scopes { face }
                if !face { Strip {} }
                div { class: "scroll", {children} }
                if SESSION.read().is_none() { SyncBar { face } }
            }
        }
    }
}

/// Dòng dưới cùng của Develop, Retouch, Export.
#[component]
pub fn Status() -> Element {
    let (all, picked, live) = (PHOTOS.read(), PICKED.read(), *folder::LIVE.read());
    let size = all.iter().filter(|p| picked.contains(&p.id)).map(|p| p.bytes).sum::<u64>() as f64 / 1048576.0;
    let count = |f: fn(&&Photo) -> bool| all.iter().filter(f).count();
    let dir = folder::FOLDER.read().as_ref().map(|d| d.to_string_lossy().to_string()).unwrap_or_default();
    rsx! {
        div { class: "status", role: "status",
            span { "Chọn {picked.len()} / {all.len()}  ({size:.1} MB)" }
            span { "Tag {count(|p| p.flag == Flag::Tag)} · Loại {count(|p| p.out())} · Đã xuất {count(|p| p.sent > 0)}" }
            span { if live { "Live Ingest: BẬT" } else { "Live Ingest: tắt" } }
            span { "{dir}" }
        }
    }
}

/// Đưa một phần chỉnh về ban đầu cho mọi ảnh đang chọn.
pub fn drop_part(name: &str, f: impl Fn(&mut Edit)) {
    acts::apply(targets(), name, |old| { let mut e = old.clone(); f(&mut e); e });
}

/// Các mục của menu View về so trước sau.
pub fn views() -> Vec<Entry> {
    let now = *SPLIT.peek();
    let mut v = vec![go("Bật / tắt", "\\"), line()];
    v.extend(VIEWS.iter().zip(["Y", "Alt+Y", "Shift+Y", ""]).enumerate().map(|(i, (n, k))| { let how = i as u8 + 1; tick(*n, k, now == how, move || compare(if now == how { 0 } else { how })) }));
    v
}
