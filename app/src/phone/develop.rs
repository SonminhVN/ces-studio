//! Chỉnh một ảnh: ảnh ở trên, thanh kéo ở dưới trong tầm ngón cái. Giữ ngón tay trên ảnh để xem ảnh gốc.
use super::{back, icons, Icon};
use crate::{acts, dials::*, model::*};
use ces_core::photo::{HUE, LUM, SAT};
use dioxus::prelude::*;

/// Một thanh kéo. phone.js lo phần theo ngón tay; ô input ẩn giữ giá trị, và để trình đọc màn hình dùng được.
#[component]
pub fn Dial(name: String, value: f32, min: f32, max: f32, step: f32, #[props(default)] groove: String, onmove: EventHandler<f32>, ondone: EventHandler<f32>) -> Element {
    let at = |v: f32| (v - min) / (max - min);
    let text = match value {
        0.0 => "0".into(),
        v if step < 1.0 => format!("{v:+.2}"),
        v if min < 0.0 => format!("{v:+.0}"),
        v => format!("{v:.0}"),
    };
    rsx! {
        div { class: if groove.is_empty() { "dial" } else { "dial tinted" }, style: "--p:{at(value)};--z:{at(0.0)};--g:{groove}",
            span { "{name}" }
            output { "{text}" }
            input {
                r#type: "range", min: "{min}", max: "{max}", step: "{step}", value: "{value}", "aria-label": "{name}",
                oninput: move |e| if let Ok(v) = e.value().parse() { onmove(v) },
                onchange: move |e| if let Ok(v) = e.value().parse() { ondone(v) },
            }
            div { class: "track", i {} b {} }
        }
    }
}

/// Thanh gắn với một thông số của ảnh đang chỉnh.
#[component]
fn Knob(i: usize, name: &'static str, #[props(default)] groove: String) -> Element {
    let (min, max, step) = span(i);
    rsx! {
        Dial { name, value: seen().get(i), min, max, step, groove,
            onmove: move |v| {
                let mut e = seen();
                e.set(i, v);
                *DRAFT.write() = Some(e);
            },
            ondone: move |v| {
                *DRAFT.write() = None;
                acts::pull(targets(), name, move |old| {
                    let mut e = old.clone();
                    e.set(i, v);
                    e
                });
            }
        }
    }
}

const TOOLS: [&str; 9] = ["Tự động", "Sáng", "Màu", "Chi tiết", "Da", "Mixer", "Preset", "History", "Retouch"];
/// Thứ tự hiện trên thanh.
const ORDER: [usize; 9] = [0, 1, 2, 3, 4, 8, 5, 6, 7];

#[component]
pub fn Develop() -> Element {
    let mut tool = use_signal(|| 0usize);
    use_stage();
    use_drop(|| *FACING.write() = false);
    let Some(p) = current() else { return rsx! {} };
    let before = *BEFORE.read();
    rsx! {
        div { class: "dev",
            header { class: "top",
                button { class: "round", "aria-label": "Về xem ảnh", onclick: |_| back(), Icon { d: icons::BACK } }
                div { class: "mid",
                    button { class: "round", disabled: p.at == 0, "aria-label": "Lùi một bước", onclick: |_| acts::undo(-1), Icon { d: icons::UNDO } }
                    button { class: "round", disabled: p.at + 1 >= p.past.len(), "aria-label": "Tới một bước", onclick: |_| acts::undo(1), Icon { d: icons::REDO } }
                }
                button { class: "round", "aria-label": "Thêm", onclick: |_| *SHEET.write() = Some(Sheet::More), Icon { d: icons::MORE } }
                button { class: "text main", onclick: |_| *SHEET.write() = Some(Sheet::Export), "Xuất" }
            }
            div { class: "stagebox",
                div { class: "zoom", "data-hold": "1", style: "--r:{p.ratio()}", canvas { id: "stage", "aria-label": "{p.name}" } }
                Histogram {}
                if before {
                    span { class: "badge", if *FACING.read() { "Chưa retouch" } else { "Ảnh gốc" } }
                }
            }
            div { class: "tools",
                nav { class: "chips",
                    for (i, n) in ORDER.map(|i| (i, TOOLS[i])) {
                        button { key: "{n}", class: if tool() == i { "on" }, onclick: move |_| { tool.set(i); *FACING.write() = i == 8 }, "{n}" }
                    }
                }
                div { class: "panel", key: "{tool}", Panel { tool: tool() } }
            }
        }
    }
}

#[component]
fn Panel(tool: usize) -> Element {
    let mut part = use_signal(|| 0usize);
    let busy = BUSY.read().is_some();
    let Some(p) = current() else { return rsx! {} };
    match tool {
        0 => rsx! {
            div { class: "autos",
                button { class: "main big", disabled: busy, onclick: |_| acts::auto(3), "FULL AUTO" small { "sáng tối, màu, trắng da nhẹ" } }
                button { class: "big", disabled: busy, onclick: |_| acts::auto(1), "AI Auto Tone" small { "sáng tối theo cảnh và da" } }
                button { class: "big", disabled: busy, onclick: |_| acts::auto(2), "Auto màu" small { "cân tám màu" } }
                button { class: "big", disabled: p.edit.is_plain(), onclick: |_| acts::reset(), "Bỏ chỉnh" small { "về ảnh gốc" } }
            }
            p { class: "hint", "Giữ ngón tay trên ảnh để xem ảnh gốc, chụm hai ngón để phóng to." }
        },
        1 => rsx! {
            for (i, name) in [(2, "Exposure"), (3, "Contrast"), (4, "Highlights"), (5, "Shadows"), (6, "Whites"), (7, "Blacks")] {
                Knob { key: "{i}", i, name }
            }
        },
        2 => rsx! {
            Knob { i: 0, name: "Temp", groove: TEMP }
            Knob { i: 1, name: "Tint", groove: TINT }
            Knob { i: 10, name: "Vibrance" }
            Knob { i: 11, name: "Saturation" }
        },
        3 => rsx! {
            Knob { i: 8, name: "Texture" }
            Knob { i: 9, name: "Clarity" }
        },
        4 => {
            let look = seen().skin.look as usize;
            rsx! {
                Knob { i: ces_core::more::SKIN, name: "Trắng da" }
                if seen().skin.amt > 0.0 {
                    div { class: "seg", role: "group", "aria-label": "Kiểu trắng da",
                        for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() {
                            button { key: "{n}", class: if look == i { "on" }, onclick: move |_| acts::apply(targets(), n, move |old| { let mut e = old.clone(); e.skin.look = i as u8; e }), "{n}" }
                        }
                    }
                    Knob { i: 37, name: "Sáng" }
                    Knob { i: 38, name: "Hồng" }
                    Knob { i: 39, name: "Đậm" }
                }
                if p.skin == Skin::Failed {
                    p { class: "hint", "AI không tìm được vùng da trong ảnh này." }
                } else if seen().bw {
                    p { class: "hint", "Ảnh đen trắng nên không chỉnh màu da." }
                }
            }
        }
        5 => {
            rsx! {
                div { class: "seg", role: "group",
                    for (i, n) in ["Hue", "Saturation", "Luminance"].into_iter().enumerate() {
                        button { key: "{n}", class: if part() == i { "on" }, onclick: move |_| part.set(i), "{n}" }
                    }
                }
                for (i, (name, _)) in COLOURS.into_iter().enumerate() {
                    Knob { key: "{part}{i}", i: [HUE, SAT, LUM][part()] + i, name, groove: groove(part(), i) }
                }
            }
        }
        6 => rsx! {
            div { class: "autos",
                for p in crate::preset::builtin() {
                    button { key: "{p.key()}", class: "big", onclick: move |_| crate::preset::apply(targets(), p), "{p.name}" }
                }
            }
        },
        8 => rsx! {
            Faces {}
            div { class: "seg", role: "group", "aria-label": "Mức gợi ý",
                for (name, level) in LEVELS {
                    button { key: "{name}", class: if seen().retouch == level { "on" }, onclick: move |_| apply_level(name, level), "{name}" }
                }
            }
            for (i, name) in [(40, "Xoá mụn"), (41, "Độ nhạy"), (42, "Cỡ đốm"), (43, "San loang lổ"), (44, "Cỡ mảng"), (45, "Đều màu da"), (46, "Tạo khối"), (47, "Vùng sáng"), (48, "Vùng tối"), (49, "Trắng răng"), (50, "Răng sáng")] {
                Knob { key: "{i}", i, name }
            }
            div { class: "seg",
                button { class: if seen().retouch.mole { "on" }, onclick: |_| tick("Giữ nốt ruồi", |r, on| r.mole = on, !seen().retouch.mole), "Giữ nốt ruồi" }
                button { class: if seen().retouch.body { "on" }, onclick: |_| tick("Gồm cả tai và cổ", |r, on| r.body = on, !seen().retouch.body), "Cả tai và cổ" }
                button { disabled: !seen().retouch.on(), onclick: |_| apply_level("Bỏ retouch", Default::default()), "Bỏ retouch" }
            }
        },
        _ => rsx! {
            for (i, (name, _)) in p.past.iter().enumerate().rev().take(40) {
                button { key: "{i}", class: if i == p.at { "item on" } else { "item" }, onclick: { let at = p.at; move |_| acts::undo(i as isize - at as isize) }, "{name}" }
            }
            if p.past.is_empty() {
                p { class: "hint", "Chưa chỉnh gì. Mỗi lần kéo thanh là một bước ở đây." }
            }
        },
    }
}
