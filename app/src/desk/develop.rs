//! Tab Develop. Trái: Navigator, Presets, Snapshots, History (left.rs). Giữa: ảnh, phân loại, dải ảnh. Phải: biểu đồ sáng, các nút Auto, các thanh.
use super::{cull::{Bar, Film}, keys::AIM, left::Left, js, Panel};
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
        div { class: if *AIM.read() == Some(i) { "row aim" } else { "row" }, "data-i": "{i}",
            span { title: "Nhấp đúp để về mức ban đầu", ondoubleclick: move |_| commit(rest(i)), "{name}" }
            input {
                r#type: "range", min: "{min}", max: "{max}", step: "{step}", value: "{v}",
                class: if !groove.is_empty() { "tinted" },
                style: "--g:{groove};--p:{(v - min) / (max - min)};--z:{-min / (max - min)}",
                "aria-label": "{name}",
                "data-n": if i == 2 { "0.05" }, // một nấc của phím mũi tên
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
        div { class: "stagebox", onmounted: |_| js("cesFit()".into()),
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

/// Ba kiểu trắng da.
#[component]
pub fn Looks() -> Element {
    let look = seen().skin.look as usize;
    rsx! {
        div { class: "tabs3",
            for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() {
                button { key: "{n}", class: if look == i { "on" }, onclick: move |_| acts::apply(targets(), n, move |old| { let mut e = old.clone(); e.skin.look = i as u8; e }), "{n}" }
            }
        }
    }
}

/// Tốc độ, khẩu độ, ISO, tiêu cự dưới biểu đồ sáng.
#[component]
pub fn Taken() -> Element {
    let Some(p) = current() else { return rsx! {} };
    let i = &p.info;
    let v: Vec<&String> = [&i.iso, &i.focal, &i.aperture, &i.shutter].into_iter().filter(|s| !s.is_empty()).collect();
    rsx! { p { class: "shot mid", for s in v { span { "{s}" } } } }
}

/// Nút xem ảnh gốc, trên thanh dưới ảnh.
#[component]
pub fn Before(name: &'static str) -> Element {
    let on = *BEFORE.read();
    rsx! { button { class: if on { "on" }, title: "Bấm để so trước và sau (\\)", onclick: move |_| *BEFORE.write() = !on, "{name}" kbd { "\\" } } }
}

#[component]
pub fn Develop() -> Element {
    let mut part = use_signal(|| 0usize);
    let Some(p) = current() else { return rsx! {} };
    let busy = BUSY.read().is_some();
    let now = seen();
    rsx! {
        div { class: "dev",
            Left {}
            main {
                Stage {}
                Bar { Before { name: "Ảnh gốc" } }
                Film {}
            }
            aside { class: "side panels",
                Histogram {}
                Taken {}
                button { class: "main full", disabled: busy, title: "AI Auto Tone, Auto màu, trắng da nhẹ (Ctrl+Alt+U)", onclick: |_| acts::auto(3), "FULL AUTO" }
                button { class: "line", title: "AI học từ cách bạn kéo lại các thanh sau khi chạy Auto", onclick: |_| *SHEET.write() = Some(Sheet::Habits), span { "Thói quen AI đã học" } em { "{taste::MEMORY.read().samples.len()} ảnh" } }
                div { class: "pair",
                    button { disabled: busy, title: "AI nhận cảnh, đo sáng theo da (Ctrl+U)", onclick: |_| acts::auto(1), "AI Auto Tone" }
                    button { disabled: p.edit.is_plain(), title: "Bỏ mọi chỉnh sửa (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Reset" }
                }
                Panel { id: "basic", title: "Basic",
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
                }
                Panel { id: "white", title: "Trắng da",
                    Row { i: SKIN, name: "Mức" }
                    if now.skin.amt > 0.0 {
                        Looks {}
                        Row { i: 37, name: "Sáng" }
                        Row { i: 38, name: "Hồng" }
                        Row { i: 39, name: "Đậm" }
                        if p.skin == Skin::Failed {
                            p { class: "hint", "AI không tìm được vùng da trong ảnh này." }
                        } else if p.skin == Skin::Unknown {
                            p { class: "hint", "Đang tìm vùng da..." }
                        }
                    }
                }
                Panel { id: "mixer", title: "Color Mixer", extra: rsx! { button { class: "tiny", disabled: busy, title: "Tự cân các màu của ảnh này", onclick: |_| acts::auto(2), "Auto" } },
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
}
