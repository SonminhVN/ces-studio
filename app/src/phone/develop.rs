//! Chỉnh một ảnh: ảnh ở trên, thanh kéo ở dưới trong tầm ngón cái. Giữ ngón tay trên ảnh để xem ảnh gốc.
use super::{back, icons, Icon, HIST};
use crate::{acts, model::*, stage};
use ces_core::photo::{Edit, HUE, LUM, SAT};
use dioxus::prelude::*;

/// Thiết lập đang kéo dở, chưa vào History.
static DRAFT: GlobalSignal<Option<Edit>> = Signal::global(|| None);

fn seen() -> Edit {
    DRAFT.read().clone().or_else(|| current().map(|p| p.edit)).unwrap_or_default()
}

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

// các thanh ngoài 36 thanh của Edit::dials
const SKIN: usize = 36; // Mức, Sáng, Hồng, Đậm

fn get(e: &Edit, i: usize) -> f32 {
    match i {
        36 => e.skin.amt,
        37 => e.skin.light,
        38 => e.skin.pink,
        39 => e.skin.sat,
        _ => e.get(i),
    }
}

fn set(e: &mut Edit, i: usize, v: f32) {
    match i {
        36 => e.skin.amt = v,
        37 => e.skin.light = v,
        38 => e.skin.pink = v,
        39 => e.skin.sat = v,
        _ => e.set(i, v),
    }
}

/// Thanh gắn với một thông số của ảnh đang chỉnh.
#[component]
fn Knob(i: usize, name: &'static str, #[props(default)] groove: String) -> Element {
    let (min, max, step) = match i { 2 => (-5.0, 5.0, 0.05), SKIN => (0.0, 100.0, 1.0), _ => (-100.0, 100.0, 1.0) };
    rsx! {
        Dial { name, value: get(&seen(), i), min, max, step, groove,
            onmove: move |v| {
                let mut e = seen();
                set(&mut e, i, v);
                *DRAFT.write() = Some(e);
            },
            ondone: move |v| {
                *DRAFT.write() = None;
                acts::apply(targets(), name, move |old| {
                    let mut e = old.clone();
                    set(&mut e, i, v);
                    e
                });
            }
        }
    }
}

const COLOURS: [(&str, f32); 8] = [("Đỏ", 0.0), ("Cam", 30.0), ("Vàng", 58.0), ("Xanh lá", 115.0), ("Xanh ngọc", 180.0), ("Xanh dương", 220.0), ("Tím", 272.0), ("Hồng tím", 312.0)];

/// Preset có sẵn của bản 1.x dùng được với các thanh đã có ở đây.
fn presets() -> [(&'static str, Edit); 8] {
    let z = Edit::default;
    [
        ("Tươi sáng", Edit { vibrance: 25.0, clarity: 10.0, contrast: 10.0, ..z() }),
        ("Ấm áp", Edit { temp: 15.0, vibrance: 10.0, ..z() }),
        ("Mát", Edit { temp: -12.0, tint: 3.0, ..z() }),
        ("Tương phản cao", Edit { contrast: 35.0, clarity: 15.0, blacks: -10.0, whites: 10.0, ..z() }),
        ("Da mịn", Edit { texture: -20.0, clarity: -10.0, vibrance: 10.0, ..z() }),
        ("Sáng da", Edit { exposure: 0.2, shadows: 20.0, lum: [0.0, 15.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], sat: [0.0, -8.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], ..z() }),
        ("Sân cỏ đêm", Edit {
            hue: [0.0, -6.0, 14.0, -32.0, 4.0, 10.0, 0.0, 0.0], sat: [0.0, 0.0, 8.0, 28.0, 0.0, 6.0, 0.0, 0.0], lum: [0.0, 0.0, 0.0, 4.0, -4.0, -4.0, 0.0, 0.0], ..z()
        }),
        ("Đen trắng", Edit { bw: true, contrast: 14.0, ..z() }),
    ]
}

const TOOLS: [&str; 8] = ["Tự động", "Sáng", "Màu", "Chi tiết", "Da", "Mixer", "Preset", "History"];

#[component]
pub fn Develop() -> Element {
    let mut tool = use_signal(|| 0usize);
    use_hook(|| *DRAFT.write() = None);
    // chỉ dựng lại khi thứ nhìn thấy được thật sự đổi
    let want = use_memo(|| {
        let p = current()?;
        Some((p.id, seen(), p.skin, *BEFORE.read(), DRAFT.read().is_some()))
    });
    use_effect(move || {
        if let Some((id, e, _, before, moving)) = want() {
            stage::ask(id, e, before, moving);
        }
    });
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
                    span { class: "badge", "Ảnh gốc" }
                }
            }
            div { class: "tools",
                nav { class: "chips",
                    for (i, n) in TOOLS.into_iter().enumerate() {
                        button { key: "{n}", class: if tool() == i { "on" }, onclick: move |_| tool.set(i), "{n}" }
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
            Knob { i: 0, name: "Temp", groove: "linear-gradient(90deg,#3f6fc4,#8a8a8a,#d9a93a)" }
            Knob { i: 1, name: "Tint", groove: "linear-gradient(90deg,#4d9a4d,#8a8a8a,#b956a8)" }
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
                Knob { i: SKIN, name: "Trắng da" }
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
            let groove = |i: usize| {
                let h = COLOURS[i].1;
                match part() {
                    0 => format!("linear-gradient(90deg,hsl({} 70% 50%),hsl({h} 70% 50%),hsl({} 70% 50%))", h - 30.0, h + 30.0),
                    1 => format!("linear-gradient(90deg,#777,hsl({h} 80% 50%))"),
                    _ => format!("linear-gradient(90deg,#000,hsl({h} 70% 50%),#fff)"),
                }
            };
            rsx! {
                div { class: "seg", role: "group",
                    for (i, n) in ["Hue", "Saturation", "Luminance"].into_iter().enumerate() {
                        button { key: "{n}", class: if part() == i { "on" }, onclick: move |_| part.set(i), "{n}" }
                    }
                }
                for (i, (name, _)) in COLOURS.into_iter().enumerate() {
                    Knob { key: "{part}{i}", i: [HUE, SAT, LUM][part()] + i, name, groove: groove(i) }
                }
            }
        }
        6 => rsx! {
            div { class: "autos",
                for (name, e) in presets() {
                    button { key: "{name}", class: "big", onclick: move |_| { let e = e.clone(); acts::apply(targets(), name, move |old| Edit { skin: old.skin, ..e.clone() }) }, "{name}" }
                }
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

#[component]
fn Histogram() -> Element {
    let h = HIST.read();
    if h.len() < 192 {
        return rsx! {};
    }
    let mut all: Vec<u32> = h.iter().copied().collect();
    all.sort_unstable();
    let top = all[all.len() * 98 / 100].max(1) as f32;
    let line = |k: usize| (0..64).map(|i| format!("L{} {:.1}", i as f32 * 100.0 / 63.0, 36.0 - 34.0 * (h[k * 64 + i] as f32 / top).min(1.0).sqrt())).collect::<String>();
    rsx! {
        svg { class: "hist", view_box: "0 0 100 36", preserve_aspect_ratio: "none", "aria-hidden": "true",
            for (k, c) in ["#b04545", "#3f9b52", "#4a72d6"].into_iter().enumerate() {
                path { key: "{k}", d: "M0 36{line(k)}L100 36Z", fill: c }
            }
        }
    }
}
