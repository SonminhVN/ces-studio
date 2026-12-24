//! Lưới ảnh. Ảnh xếp khít thành hàng theo đúng tỉ lệ của nó, không cắt xén: lọc ảnh phải thấy trọn khung hình.
use super::{choosing, icons, view, Icon};
use crate::{acts, model::*, sift};
use dioxus::prelude::*;

#[component]
pub fn Grid() -> Element {
    let all = PHOTOS.read();
    let (many, picked, show) = (*CHOOSING.read(), PICKED.read(), *SHOW.read());
    let list: Vec<Photo> = shown().iter().filter_map(|id| all.iter().find(|p| p.id == *id).cloned()).collect();
    let count = |s: Show| all.iter().filter(|p| s.takes(p)).count();
    let n = if picked.is_empty() { list.len() } else { picked.len() };
    let busy = BUSY.read().is_some();
    let ids: Vec<u32> = list.iter().map(|p| p.id).collect();
    let every = ids.len() == picked.len();
    rsx! {
        header { class: "top",
            if many {
                button { class: "text", onclick: |_| choosing(false), "Xong" }
                b { class: "mid", if picked.is_empty() { "Chọn ảnh" } else { "{picked.len()} ảnh" } }
                button { class: "text", onclick: move |_| *PICKED.write() = if every { Default::default() } else { ids.iter().copied().collect() }, if every { "Bỏ chọn" } else { "Tất cả" } }
            } else {
                div { class: "brand", small { "Ban điều hành Thể thao Nhân văn CES" } b { "CES Studio" } }
                button { class: "text", onclick: |_| choosing(true), "Chọn" }
                button { class: "round main", "data-choose": "", "aria-label": "Thêm ảnh", Icon { d: icons::PLUS } }
            }
        }
        nav { class: "chips",
            for (s, name) in [(Show::All, "Tất cả"), (Show::Tagged, "Đã Tag"), (Show::Fresh, "Chưa xem"), (Show::Rejected, "Bị loại"), (Show::Edited, "Đã chỉnh"), (Show::Stars(1), "★ trở lên"), (Show::Stars(3), "★★★ trở lên"), (Show::Stars(5), "★★★★★")] {
                if s == Show::All || s == show || count(s) > 0 {
                    button { key: "{name}", class: if s == show { "on" }, onclick: move |_| { *SHOW.write() = s; PICKED.write().clear(); }, "{name} " small { "{count(s)}" } }
                }
            }
        }
        main { class: "wall",
            for p in list {
                Cell { key: "{p.id}", id: p.id, ver: p.ver, ratio: p.ratio(), flag: p.flag, stars: p.stars, edited: !p.edit.is_plain(), why: if p.flag == Flag::None { p.auto.as_ref().map(sift::short) } else { None }, many, picked: picked.contains(&p.id) }
            }
            i { class: "rest" }
            if n == 0 {
                p { class: "none", "Không có ảnh nào ở mục này." }
            }
        }
        footer { class: "bar",
            if many && !picked.is_empty() {
                button { onclick: |_| acts::flag(Flag::Tag), Icon { d: icons::TAG } "Tag" }
                button { onclick: |_| acts::flag(Flag::Reject), Icon { d: icons::NO } "Loại" }
            } else {
                button { onclick: |_| *SHEET.write() = Some(Sheet::Filter), Icon { d: icons::FILTER } "Lọc" }
            }
            button { class: "auto", disabled: busy || n == 0, onclick: |_| acts::auto(3), Icon { d: icons::SPARK } "FULL AUTO" small { "{n} ảnh" } }
            button { disabled: n == 0, onclick: |_| *SHEET.write() = Some(Sheet::Export), Icon { d: icons::OUT } "Xuất" }
            button { onclick: |_| *SHEET.write() = Some(Sheet::More), Icon { d: icons::MORE } "Thêm" }
        }
    }
}

#[component]
fn Cell(id: u32, ver: u32, ratio: f32, flag: Flag, stars: u8, edited: bool, why: Option<&'static str>, many: bool, picked: bool) -> Element {
    let state = match flag { Flag::Tag => " tag", Flag::Reject => " out", _ if why.is_some() => " out", _ => "" };
    let tap = move |_| {
        if many {
            let mut p = PICKED.write();
            if !p.remove(&id) {
                p.insert(id);
            }
        } else {
            view::open(Some(id));
        }
    };
    rsx! {
        button {
            class: "cell{state}",
            class: if picked { "picked" },
            style: "--r:{ratio}",
            onclick: tap,
            oncontextmenu: move |_| {
                *CHOOSING.write() = true;
                PICKED.write().insert(id);
            },
            img { src: "/ces/t/{id}/{ver}", loading: "lazy", decoding: "async", alt: "", draggable: "false" }
            if flag == Flag::Tag {
                span { class: "mark", Icon { d: icons::TAG } }
            }
            if flag == Flag::Reject {
                span { class: "mark", Icon { d: icons::NO } }
            }
            if let Some(w) = why {
                span { class: "why", "{w}" }
            }
            if stars > 0 {
                span { class: "stars", {"★".repeat(stars as usize)} }
            }
            if edited {
                span { class: "edited", title: "Đã chỉnh", "±" }
            }
            if many {
                span { class: "tick", if picked { Icon { d: icons::TAG } } }
            }
        }
    }
}
