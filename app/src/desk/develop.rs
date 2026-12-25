//! Tab Develop. Trái: preset, History. Giữa: ảnh. Phải: biểu đồ sáng, các nút Auto, các thanh.
use super::cull::Film;
use crate::{acts, dials::*, look, model::*, serve::url, taste};
use ces_core::photo::{HUE, LUM, SAT};
use dioxus::prelude::*;

/// Một thanh: kéo, phím mũi tên khi đang chọn, bấm vào số để gõ, nhấp đúp vào tên để về 0.
#[component]
pub fn Row(i: usize, name: &'static str, #[props(default)] groove: String) -> Element {
    let v = get(&seen(), i);
    let (min, max, step) = span(i);
    let mut typing = use_signal(|| false);
    let commit = move |v: f32| {
        *DRAFT.write() = None;
        let v = v.clamp(min, max);
        acts::pull(targets(), name, move |old| {
            let mut e = old.clone();
            set(&mut e, i, v);
            e
        });
    };
    rsx! {
        div { class: "row",
            span { title: "Nhấp đúp để về mức ban đầu", ondoubleclick: move |_| commit(rest(i)), "{name}" }
            input {
                r#type: "range", min: "{min}", max: "{max}", step: "{step}", value: "{v}",
                class: if !groove.is_empty() { "tinted" },
                style: "--g:{groove};--p:{(v - min) / (max - min)};--z:{-min / (max - min)}",
                "aria-label": "{name}",
                oninput: move |e| if let Ok(v) = e.value().parse() {
                    let mut d = seen();
                    set(&mut d, i, v);
                    *DRAFT.write() = Some(d);
                },
                onchange: move |e| if let Ok(v) = e.value().parse() { commit(v) },
                ondoubleclick: move |_| commit(rest(i)),
            }
            if typing() {
                input {
                    class: "num", r#type: "text", value: "{v}", "aria-label": "Số của {name}",
                    onmounted: move |e| async move { let _ = e.set_focus(true).await; },
                    onchange: move |e| { typing.set(false); if let Ok(v) = e.value().trim().replace(',', ".").parse() { commit(v) } },
                    onblur: move |_| typing.set(false),
                }
            } else {
                output { title: "Bấm để gõ số", onclick: move |_| typing.set(true), "{text(i, v)}" }
            }
        }
    }
}

/// Khung vẽ ảnh đang xem với thiết lập hiện tại. Phóng to thì chờ một nhịp, bản đủ cỡ phủ lên.
#[component]
pub fn Stage() -> Element {
    use_stage();
    let Some(p) = current() else { return rsx! {} };
    let before = *BEFORE.read();
    let sharp = look::sharp_ready(&p) && DRAFT.read().is_none() && !before && !*VEIL.read();
    rsx! {
        div { class: "stagebox",
            div { class: "zoom", "data-id": "{p.id}", "data-ver": "{p.ver}", "data-w": "{p.w}", style: "--r:{p.ratio()}",
                canvas { id: "stage", "aria-label": "{p.name}" }
                if sharp {
                    img { src: url("f", p.id, p.ver), alt: "", draggable: "false" }
                }
            }
            if before {
                span { class: "badge", if *FACING.read() { "Chưa retouch" } else { "Ảnh gốc" } }
            }
        }
    }
}

#[component]
pub fn Develop() -> Element {
    let mut part = use_signal(|| 0usize);
    let Some(p) = current() else { return rsx! {} };
    let (before, at, busy) = (*BEFORE.read(), p.at, BUSY.read().is_some());
    let now = seen();
    rsx! {
        div { class: "dev",
            aside { class: "rail",
                h2 { "Preset" }
                for (name, e) in presets() {
                    button { key: "{name}", class: "line", onclick: move |_| apply_preset(name, e.clone()), span { "{name}" } }
                }
                h2 { "History" }
                for (i, (name, _)) in p.past.iter().enumerate().rev().take(60) {
                    button { key: "{i}", class: if i == at { "line on" } else { "line" }, onclick: move |_| acts::undo(i as isize - at as isize), span { "{name}" } }
                }
                if p.past.is_empty() {
                    p { class: "hint", "Mỗi lần chỉnh là một bước ở đây, bấm để quay lại." }
                }
            }
            main {
                Stage {}
                Film {}
            }
            aside { class: "side",
                Histogram {}
                div { class: "pair",
                    button { class: "main", disabled: busy, title: "AI Auto Tone, Auto màu, trắng da nhẹ (Ctrl+Shift+U)", onclick: |_| acts::auto(3), "FULL AUTO" }
                    button { disabled: busy, title: "AI nhận cảnh, đo sáng theo da (Ctrl+U)", onclick: |_| acts::auto(1), "Auto Tone" }
                }
                button { class: "line", title: "AI học từ cách bạn kéo lại các thanh sau khi chạy Auto", onclick: |_| *SHEET.write() = Some(Sheet::Habits), span { "Thói quen AI đã học" } em { "{taste::MEMORY.read().samples.len()} ảnh" } }
                div { class: "pair",
                    button { class: if before { "on" }, title: "Trước / sau (\\)", onclick: move |_| *BEFORE.write() = !before, "Ảnh gốc" }
                    button { disabled: p.edit.is_plain(), title: "Bỏ mọi chỉnh sửa (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Bỏ chỉnh" }
                }
                h2 { "Cân bằng trắng" }
                Row { i: 0, name: "Temp", groove: TEMP }
                Row { i: 1, name: "Tint", groove: TINT }
                h2 { "Sáng tối" }
                for (i, name) in [(2, "Exposure"), (3, "Contrast"), (4, "Highlights"), (5, "Shadows"), (6, "Whites"), (7, "Blacks")] {
                    Row { key: "{i}", i, name }
                }
                h2 { "Chi tiết và màu" }
                for (i, name) in [(8, "Texture"), (9, "Clarity"), (10, "Vibrance"), (11, "Saturation")] {
                    Row { key: "{i}", i, name }
                }
                h2 { "Trắng da" }
                Row { i: SKIN, name: "Mức" }
                if now.skin.amt > 0.0 {
                    div { class: "tabs3",
                        for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() {
                            button { key: "{n}", class: if now.skin.look as usize == i { "on" }, onclick: move |_| acts::apply(targets(), n, move |old| { let mut e = old.clone(); e.skin.look = i as u8; e }), "{n}" }
                        }
                    }
                    Row { i: 37, name: "Sáng" }
                    Row { i: 38, name: "Hồng" }
                    Row { i: 39, name: "Đậm" }
                    if p.skin == Skin::Failed {
                        p { class: "hint", "AI không tìm được vùng da trong ảnh này." }
                    } else if p.skin == Skin::Unknown {
                        p { class: "hint", "Đang tìm vùng da..." }
                    }
                }
                h2 { class: "with", "Color Mixer" button { disabled: busy, title: "Tự cân các màu của ảnh này", onclick: |_| acts::auto(2), "Auto" } }
                div { class: "tabs3",
                    for (i, n) in ["Hue", "Saturation", "Luminance"].into_iter().enumerate() {
                        button { key: "{n}", class: if part() == i { "on" }, onclick: move |_| part.set(i), "{n}" }
                    }
                }
                for (i, (name, _)) in COLOURS.into_iter().enumerate() {
                    Row { key: "{part}{i}", i: [HUE, SAT, LUM][part()] + i, name, groove: groove(part(), i) }
                }
            }
        }
    }
}
