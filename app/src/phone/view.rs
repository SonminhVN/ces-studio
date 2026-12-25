//! Xem từng ảnh: lướt ngang, chụm để phóng to, đánh dấu bằng ngón cái.
use super::{back, icons, js, Icon, REEL};
use crate::{acts, look, model::*};
use dioxus::prelude::*;

/// Mở màn hình xem ở một ảnh.
pub fn open(id: Option<u32>) {
    let mut list = shown();
    let Some(id) = id.or(list.first().copied()) else { return };
    if !list.contains(&id) {
        list = REEL.peek().iter().copied().filter(|i| photo(*i).is_some()).collect();
        if !list.contains(&id) {
            list = vec![id];
        }
    }
    *REEL.write() = list;
    *NOW.write() = Some(id);
    *PAGE.write() = Page::View;
}

/// Người dùng vừa lướt tới ảnh thứ i.
pub fn slid(i: usize) {
    let id = REEL.peek().get(i).copied();
    if id.is_some() && *NOW.peek() != id && *PAGE.peek() == Page::View {
        *NOW.write() = id;
    }
}

#[component]
pub fn View() -> Element {
    let list = REEL.read().clone();
    let now = *NOW.read();
    let at = list.iter().position(|i| Some(*i) == now).unwrap_or(0);
    let mut placed = use_signal(|| usize::MAX);
    use_effect(move || {
        let (list, now) = (REEL.read(), *NOW.read());
        let at = list.iter().position(|i| Some(*i) == now).unwrap_or(0);
        let near = |d: isize| at.checked_add_signed(d).and_then(|i| list.get(i)).copied();
        let _ = PHOTOS.read().len(); // chỉnh xong thì dựng lại
        look::prepare([0, 1, -1].into_iter().filter_map(near).collect());
        let first = *placed.peek() == usize::MAX;
        placed.set(at);
        js(format!("unzoom(); cesReel({at},{})", !first));
    });
    let Some(p) = current() else { return rsx! {} };
    let info = [&p.info.shutter, &p.info.aperture, &p.info.iso, &p.info.focal].into_iter().filter(|s| !s.is_empty()).cloned().collect::<Vec<_>>().join("  ");
    let why = if p.flag == Flag::None { p.auto.as_ref().map(|a| a.1.clone()) } else { None };
    let busy = BUSY.read().is_some();
    rsx! {
        header { class: "top",
            button { class: "round", "aria-label": "Về lưới ảnh", onclick: |_| back(), Icon { d: icons::BACK } }
            div { class: "mid two", b { "{p.name}" } small { "{at + 1} / {list.len()}" if !info.is_empty() { "   {info}" } } }
            button { class: "round", "aria-label": "Thêm", onclick: |_| *SHEET.write() = Some(Sheet::More), Icon { d: icons::MORE } }
        }
        div { class: "reel", id: "reel", "data-at": "{at}",
            for (i, id) in list.iter().copied().enumerate() {
                div { key: "{id}", class: "slide", if i.abs_diff(at) <= 2 { Slide { id } } }
            }
        }
        div { class: "say", if let Some(w) = why { "AI loại: {w}" } }
        footer { class: "judge",
            button { class: if p.out() { "no on" } else { "no" }, onclick: |_| acts::flag(Flag::Reject), Icon { d: icons::NO } "Loại" }
            div { class: "five", role: "group", "aria-label": "Sao",
                for n in 1..=5u8 {
                    button { key: "{n}", class: if n <= p.stars { "on" }, "aria-label": "{n} sao", onclick: move |_| acts::stars(n), "★" }
                }
            }
            button { class: if p.flag == Flag::Tag { "yes on" } else { "yes" }, onclick: |_| acts::flag(Flag::Tag), Icon { d: icons::TAG } "Tag" }
        }
        footer { class: "bar",
            button { class: "auto", disabled: busy, onclick: |_| acts::auto(3), Icon { d: icons::SPARK } "FULL AUTO" }
            button { onclick: |_| *PAGE.write() = Page::Develop, Icon { d: icons::DIALS } "Chỉnh" }
            button { onclick: |_| *SHEET.write() = Some(Sheet::Export), Icon { d: icons::OUT } "Xuất" }
        }
    }
}

#[component]
fn Slide(id: u32) -> Element {
    let Some(p) = photo(id) else { return rsx! {} };
    let (large, sharp) = (look::large_ready(&p), look::sharp_ready(&p));
    rsx! {
        div { class: "zoom", "data-id": "{id}", style: "--r:{p.ratio()}",
            img { src: "/ces/t/{id}/{p.ver}", alt: "", draggable: "false" }
            if large {
                img { src: "/ces/v/{id}/{p.ver}", alt: "{p.name}", draggable: "false" }
            }
            if sharp {
                img { src: "/ces/f/{id}/{p.ver}", alt: "", draggable: "false" }
            }
        }
    }
}
