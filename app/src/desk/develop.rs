//! Tab Develop. Trái: Navigator, Presets, Snapshots, History (left.rs). Giữa: ảnh, phân loại, dải ảnh. Phải: biểu đồ sáng, các nút Auto, các thanh.
use super::{cull::{Bar, Film}, form::ShapeBox, keys::AIM, left::Left, js, local::{EyeBox, MaskBox, SpotBox}, panels::*, tools::{CropBox, Over, Strip}, Panel};
use crate::{acts, dials::*, look, model::*, serve::url, settings::{tweak, SETTINGS}, taste};
use ces_core::more::{at, rest, Dial, SKIN};
use dioxus::prelude::*;

/// Thanh kéo: kéo, phím mũi tên khi đang chọn, bấm vào số để gõ, nhấp đúp vào tên để về mức ban đầu. on: (số, đã thả tay chưa).
#[component]
pub fn Slide(name: &'static str, v: f32, #[props(default)] min: f32, max: f32, #[props(default = 1.0)] step: f32, #[props(default)] rest: f32, #[props(default)] groove: String, #[props(default)] tag: Option<usize>, on: EventHandler<(f32, bool)>) -> Element {
    let mut typing = use_signal(|| false);
    let commit = move |v: f32| on.call((v.clamp(min, max), true));
    rsx! {
        div { class: if tag.is_some() && *AIM.read() == tag { "row aim" } else { "row" }, "data-i": tag.map(|i| i.to_string()),
            span { title: "Nhấp đúp để về mức ban đầu", ondoubleclick: move |_| commit(rest), "{name}" }
            input {
                r#type: "range", min: "{min}", max: "{max}", step: "{step}", value: "{v}",
                class: if !groove.is_empty() { "tinted" },
                style: "--g:{groove};--p:{(v - min) / (max - min)};--z:{(rest - min) / (max - min)}",
                "aria-label": "{name}",
                "data-n": if tag == Some(2) { "0.05" }, // một nấc của phím mũi tên
                oninput: move |e| if let Ok(v) = e.value().parse() { on.call((v, false)) },
                onchange: move |e| if let Ok(v) = e.value().parse() { commit(v) },
                ondoubleclick: move |_| commit(rest),
            }
            if typing() {
                input {
                    class: "num", r#type: "text", value: "{v}", "aria-label": "Số của {name}",
                    onmounted: move |e| async move { let _ = e.set_focus(true).await; },
                    onchange: move |e| { typing.set(false); if let Ok(v) = e.value().trim().replace(',', ".").parse() { commit(v) } },
                    onblur: move |_| typing.set(false),
                }
            } else {
                output { title: "Bấm để gõ số", onclick: move |_| typing.set(true), "{say(min, step, v)}" }
            }
        }
    }
}

/// Thanh của thiết lập thứ `i`.
#[component]
pub fn Row(i: usize, name: &'static str, #[props(default)] groove: String) -> Element {
    let (min, max, step) = span(i);
    let on = move |(v, last)| {
        if last {
            *DRAFT.write() = None;
            acts::pull(targets(), name, move |old| { let mut e = old.clone(); e.set(i, v); e });
        } else {
            let mut d = seen();
            d.set(i, v);
            *DRAFT.write() = Some(d);
        }
    };
    rsx! { Slide { name, v: seen().get(i), min, max, step, rest: rest(i), groove, tag: Some(i), on } }
}

/// Khung vẽ ảnh đang xem với thiết lập hiện tại. Phóng to thì chờ một nhịp, bản đủ cỡ phủ lên.
#[component]
pub fn Stage() -> Element {
    use_stage();
    let Some(p) = current() else { return rsx! {} };
    let (before, tool, split) = (*BEFORE.read(), *TOOL.read(), *SPLIT.read());
    let split = if tool == Tool::None && !*FACING.read() { split } else { 0 };
    let sharp = look::sharp_ready(&p) && DRAFT.read().is_none() && !before && !*VEIL.read() && !*BURNT.read() && split == 0 && !matches!(tool, Tool::Crop | Tool::Lines) && super::local::veiled(&seen()).is_none() && !*super::local::DUST.read();
    let own = if tool == Tool::Crop { p.w.max(1) as f32 / p.h.max(1) as f32 } else { let mut q = p.clone(); q.edit = seen(); q.ratio() };
    let wide = p.size().0 * if split == 1 { 2 } else { 1 };
    let ratio = match split { 1 => own * 2.0, 2 => own / 2.0, _ => own };
    rsx! {
        div { class: "stagebox", onmounted: |_| js("cesFit()".into()),
            div { class: "zoom", "data-id": "{p.id}", "data-ver": "{p.ver}", "data-w": "{wide}", style: "--r:{ratio}",
                canvas { id: "stage", "aria-label": "{p.name}" }
                if sharp {
                    img { src: url("f", p.id, p.ver), alt: "", draggable: "false" }
                }
                Over {}
            }
            if split > 0 { span { class: "badge", if split == 2 { "Trên: ảnh gốc, dưới: đã chỉnh" } else { "Trái: ảnh gốc, phải: đã chỉnh" } } }
            if before {
                span { class: "badge", if *FACING.read() { "Chưa retouch" } else { "Ảnh gốc" } }
            }
        }
    }
}

/// Khối Da người, như bản 1.x: kiểu da, thanh Mức (độ mạnh) và các thanh Sáng, Hồng, Đậm bên dưới.
#[component]
pub fn SkinBox() -> Element {
    let e = seen();
    let (off, look, none) = (e.skin.amt <= 0.0, e.skin.look as usize, targets().is_empty());
    let p = current();
    let say = match p.map(|p| p.skin) {
        _ if off => "Kéo thanh Mức để làm trắng da mọi người trong ảnh.",
        _ if e.grey() => "Ảnh đang ở chế độ đen trắng nên không chỉnh màu da.",
        Some(Skin::Failed) => "Không tìm được người trong ảnh này.",
        Some(Skin::Unknown) => "AI đang tìm da...",
        _ => "",
    };
    rsx! {
        div { class: if none { "skin off" } else { "skin" },
            div { class: "tabs3",
                for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() {
                    button { key: "{n}", class: if look == i { "on" }, onclick: move |_| { tweak(|s| s.skin_look = i as u8); acts::apply(targets(), &format!("Da: {n}"), move |old| { let mut e = old.clone(); e.skin.look = i as u8; e }) }, "{n}" }
                }
            }
            div { title: "Độ mạnh: hoà ảnh gốc với da đã chỉnh. 0 là tắt, 100 là trọn vẹn", Row { i: SKIN, name: "Mức" } }
            div { class: if off { "faint" }, title: "Da sáng hơn hoặc tối hơn mức app chọn", Row { i: SKIN + 1, name: "Sáng" } }
            div { class: if off { "faint" }, title: "Trái: ngả vàng, phải: ngả hồng", Row { i: SKIN + 2, name: "Hồng", groove: "linear-gradient(90deg,#d9b45f,#e58fa0)" } }
            div { class: if off { "faint" }, title: "Màu da nhạt đi hoặc đậm lên", Row { i: SKIN + 3, name: "Đậm", groove: "linear-gradient(90deg,#777,#e04040)" } }
            if !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
        }
    }
}

/// Nút Auto trắng da: bật mức tự nhiên cho các ảnh đang chọn; ảnh đang xem đã bật thì tắt.
fn auto_skin() {
    let on = seen().skin.amt <= 0.0;
    let look = SETTINGS.peek().skin_look;
    acts::apply(targets(), if on { "Auto trắng da" } else { "Tắt Auto trắng da" }, move |old| { let mut e = old.clone(); e.skin.amt = if on { 100.0 } else { 0.0 }; if on { e.skin.look = look } e });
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
    let Some(p) = current() else { return rsx! {} };
    // dừng lại ở một ảnh thì dò nháy đèn của loạt đó
    use_effect(|| {
        let id = *NOW.read();
        spawn(async move {
            crate::both::pause(600).await;
            if *NOW.peek() == id { crate::flick::start() }
        });
    });
    let busy = BUSY.read().is_some();
    let now = seen();
    rsx! {
        div { class: "dev",
            Left {}
            main {
                Stage {}
                Bar {
                    Before { name: "Ảnh gốc" }
                    button { class: if *SPLIT.read() > 0 { "on" }, title: "Ảnh gốc và ảnh đã chỉnh cạnh nhau (Y; Alt+Y trên dưới, Shift+Y chia đôi)", onclick: |_| { let now = *SPLIT.peek(); *SPLIT.write() = (now == 0) as u8; js("cesFit()".into()) }, "So cạnh nhau" kbd { "Y" } }
                    button { class: if *BURNT.read() { "on" }, title: "Tô đỏ chỗ cháy sáng, tô xanh chỗ mất vùng tối (J)", onclick: |_| { let now = *BURNT.peek(); *BURNT.write() = !now }, "Báo cháy" kbd { "J" } }
                }
                super::tether::TetherBar {}
                Film {}
            }
            aside { class: "side panels",
                Histogram {}
                super::panels::Vectorscope {}
                Taken {}
                Strip {}
                match *TOOL.read() { Tool::Crop => rsx! { CropBox {} }, Tool::Spot => rsx! { SpotBox {} }, Tool::Eye => rsx! { EyeBox {} }, Tool::Mask => rsx! { MaskBox {} }, Tool::Shape => rsx! { ShapeBox {} }, _ => rsx! {} }
                button { class: "main full", disabled: busy, title: "AI Auto Tone, Auto màu, trắng da nhẹ (Ctrl+Alt+U)", onclick: |_| acts::auto(3), "FULL AUTO" }
                button { class: "line", title: "AI học từ cách bạn kéo lại các thanh sau khi chạy Auto", onclick: |_| *SHEET.write() = Some(Sheet::Habits), span { "Thói quen AI đã học" } em { "{taste::MEMORY.read().samples.len()} ảnh" } }
                div { class: "pair",
                    button { disabled: busy, title: "AI nhận cảnh, đo sáng theo da (Ctrl+U)", onclick: |_| acts::auto(1), "AI Auto Tone" }
                    button { disabled: p.edit.is_plain(), title: "Bỏ mọi chỉnh sửa (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Reset" }
                }
                Panel { id: "basic", title: "Basic",
                    Treatment {}
                    h2 { "Cân bằng trắng" }
                    Balance {}
                    Row { i: 0, name: "Temp", groove: TEMP }
                    Row { i: 1, name: "Tint", groove: TINT }
                    h2 { "Sáng tối" }
                    for (i, name) in [(2, "Exposure"), (3, "Contrast"), (4, "Highlights"), (5, "Shadows"), (6, "Whites"), (7, "Blacks")] {
                        Row { key: "{i}", i, name }
                    }
                    div { title: "Dựng lại vùng cháy sáng của ảnh JPG: AI đoán phần sáng và màu đã mất từ các điểm xung quanh. Vân vải, nét chữ đã mất thì không lấy lại được", Row { i: at(Dial::Burn), name: "Vùng cháy" } }
                    h2 { "Chi tiết và màu" }
                    for (i, name) in [(8, "Texture"), (9, "Clarity"), (at(Dial::Dehaze), "Dehaze"), (10, "Vibrance"), (11, "Saturation")] {
                        Row { key: "{i}", i, name }
                    }
                }
                Panel { id: "white", title: "Da người", extra: rsx! { button { class: if now.skin.amt > 0.0 { "tiny on" } else { "tiny" }, title: "AI tìm da của từng người, đưa màu da về đúng màu rồi làm trắng hồng. Bấm lần nữa để tắt", onclick: |_| auto_skin(), "Auto trắng da" } },
                    SkinBox {}
                }
                Curve {}
                Mixer { busy }
                Grading {}
                Detail {}
                LensPart {}
                TransformPart {}
                Effects {}
                Calibration {}
            }
        }
    }
}
