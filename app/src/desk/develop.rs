//! Tab Develop, cùng bố cục với bản 1.x. Khung (hai cột, thanh dưới ảnh, dải ảnh) ở room.rs; ở đây là ảnh đang chỉnh, thanh kéo và phần cuộn của cột phải.
use super::{form::ShapeBox, keys::AIM, js, local::{EyeBox, MaskBox, SpotBox, PINS}, panels::*, room::{Room, Spark}, tools::{CropBox, Over}, Panel};
use crate::{acts, dials::*, look, model::*, serve::url, settings::{tweak, SETTINGS}};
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
    // Smart Denoise đo riêng từng ảnh nên các thanh của nó áp cho mọi ảnh đang chọn; thanh khác chỉ ảnh đang xem, trừ khi bật Auto Sync
    let ids = move || if [Dial::Clean, Dial::CleanSharp, Dial::CleanTex].map(at).contains(&i) { targets() } else { hand() };
    let on = move |(v, last)| {
        if last {
            *DRAFT.write() = None;
            acts::pull(ids(), name, move |old| { let mut e = old.clone(); e.set(i, v); e });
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
    let split = if tool == Tool::None { split } else { 0 };
    let was = p.clone().as_before(*FACING.read());
    let calm = DRAFT.read().is_none() && SESSION.read().is_none() && tool == Tool::None;
    let sharp = look::sharp_ready(&p) && DRAFT.read().is_none() && SESSION.read().is_none() && !*VEIL.read() && *BURNT.read() == 0 && !matches!(tool, Tool::Crop | Tool::Lines) && super::local::veiled(&seen()).is_none() && !*super::local::DUST.read();
    let own = if tool == Tool::Crop { p.w.max(1) as f32 / p.h.max(1) as f32 } else { let mut q = p.clone(); q.edit = seen(); q.ratio() };
    let (wide, base) = (p.size().0, if *FACING.read() { "chưa retouch" } else { "ảnh gốc" });
    // một khung ảnh; old: ảnh trước khi chỉnh. Hai khung thì desk.js phóng và dời cùng nhau
    let pane = |old: bool| {
        let (q, full) = if old { (&was, calm && look::sharp_ready(&was)) } else { (&p, sharp) };
        rsx! {
            div { class: "zoom", "data-id": "{p.id}", "data-ver": "{q.ver}", "data-w": "{wide}", style: "--r:{own}",
                canvas { id: if old && split > 0 { "was" } else { "stage" }, "aria-label": "{p.name}" }
                if full { img { src: url("f", p.id, q.ver), alt: "", draggable: "false" } }
                if split == 0 { Over {} }
            }
        }
    };
    rsx! {
        div { class: if *PINS.read() == 0 { "stagebox soft" } else { "stagebox" }, onmounted: |_| js("cesFit()".into()),
            div { class: "panes two{split}",
                if split > 0 { div { class: "pane", {pane(true)} span { class: "which", "Trước ({base})" } } }
                div { class: "pane", {pane(split == 0 && before)} if split > 0 { span { class: "which", "Sau" } } }
            }
            if before && split == 0 {
                span { class: "badge", if *FACING.read() { "Chưa retouch" } else { "Ảnh gốc" } }
            }
        }
    }
}

/// Câu báo về phần da của ảnh đang xem.
pub fn skin_say() -> &'static str {
    let e = seen();
    match current().map(|p| p.skin) {
        _ if e.skin.amt <= 0.0 => "Kéo thanh Mức để làm trắng da mọi người trong ảnh.",
        _ if e.grey() => "Ảnh đang ở chế độ đen trắng nên không chỉnh màu da.",
        Some(Skin::Failed) => "Không tìm được người trong ảnh này.",
        Some(Skin::Unknown) => "AI đang tìm da...",
        _ => "",
    }
}

/// Đổi kiểu da. Lần sau bấm Auto trắng da là dùng kiểu này.
pub fn skin_look(i: u8) {
    tweak(|s| s.skin_look = i);
    acts::apply(hand(), &format!("Da: {}", ["Tự nhiên", "Beauty", "Trắng sáng"][i.min(2) as usize]), move |old| { let mut e = old.clone(); e.skin.look = i; e });
}

/// Bốn thanh của phần da.
#[component]
pub fn SkinRows() -> Element {
    let off = seen().skin.amt <= 0.0;
    rsx! {
        div { title: "Độ mạnh: hoà ảnh gốc với da đã chỉnh. 0 là tắt, 100 là trọn vẹn", Row { i: SKIN, name: "Mức" } }
        div { class: if off { "faint" }, title: "Da sáng hơn hoặc tối hơn mức app chọn", Row { i: SKIN + 1, name: "Sáng" } }
        div { class: if off { "faint" }, title: "Trái: ngả vàng, phải: ngả hồng", Row { i: SKIN + 2, name: "Hồng", groove: "linear-gradient(90deg,#d9b45f,#e58fa0)" } }
        div { class: if off { "faint" }, title: "Màu da nhạt đi hoặc đậm lên", Row { i: SKIN + 3, name: "Đậm", groove: "linear-gradient(90deg,#777,#e04040)" } }
    }
}

/// Khối Da người ở Culling (Quick Develop): kiểu da, thanh Mức và các thanh Sáng, Hồng, Đậm.
#[component]
pub fn SkinBox() -> Element {
    let (look, say) = (seen().skin.look as usize, skin_say());
    rsx! {
        div { class: if targets().is_empty() { "skin off" } else { "skin" },
            div { class: "tabs3", for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() { button { key: "{n}", class: if look == i { "on" }, onclick: move |_| skin_look(i as u8), "{n}" } } }
            SkinRows {}
            if !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
        }
    }
}

/// Nút Auto trắng da: bật mức tự nhiên cho các ảnh đang chọn; ảnh đang xem đã bật thì tắt.
pub fn auto_skin() {
    let on = seen().skin.amt <= 0.0;
    let look = SETTINGS.peek().skin_look;
    acts::apply(targets(), if on { "Auto trắng da" } else { "Tắt Auto trắng da" }, move |old| {
        let mut e = old.clone();
        e.skin.amt = if on { 100.0 } else { 0.0 };
        if on {
            e.skin.look = look;
            let i = ces_core::more::SWITCHES.iter().position(|s| s.0 == "mixer").unwrap_or(0);
            e[Dial::Off] = (e[Dial::Off] as u32 & !(1 << i)) as f32; // mục Color Mixer đang tắt thì bật lại để thấy kết quả
        }
        e
    });
}

/// Tốc độ, khẩu độ, ISO, tiêu cự dưới biểu đồ sáng.
#[component]
pub fn Taken() -> Element {
    let Some(p) = current() else { return rsx! {} };
    let i = &p.info;
    let v: Vec<&String> = [&i.iso, &i.focal, &i.aperture, &i.shutter].into_iter().filter(|s| !s.is_empty()).collect();
    rsx! { p { class: "shot mid", for s in v { span { "{s}" } } } }
}

#[component]
pub fn Develop() -> Element {
    if NOW.read().is_none() { return rsx! {} }
    // dừng lại ở một ảnh thì dò nháy đèn của loạt đó
    use_effect(|| {
        let id = *NOW.read();
        spawn(async move {
            crate::both::pause(600).await;
            if *NOW.peek() == id { crate::flick::start() }
        });
    });
    let busy = BUSY.read().is_some();
    let n = targets().len();
    rsx! {
        Room { face: false,
            match *TOOL.read() { Tool::Crop => rsx! { CropBox {} }, Tool::Spot => rsx! { SpotBox {} }, Tool::Eye => rsx! { EyeBox {} }, Tool::Mask => rsx! { MaskBox {} }, Tool::Shape => rsx! { ShapeBox {} }, _ => rsx! {} }
            div { class: "fullbox", button { class: "main full", disabled: busy, title: "Khử nháy, AI Auto Tone, Auto màu, trắng da nhẹ, Smart Denoise nếu ảnh nhiễu. Áp cho mọi ảnh đang chọn, mỗi ảnh đo riêng (Ctrl+Alt+U)", onclick: |_| acts::auto(3), if n > 1 { "FULL AUTO  ·  {n} ảnh" } else { "FULL AUTO" } } }
            Panel { id: "basic", title: "Basic",
                Treatment {}
                Balance {}
                Row { i: 0, name: "Temp", groove: TEMP }
                Row { i: 1, name: "Tint", groove: TINT }
                h2 { "Tone" }
                div { class: "line2 aitone",
                    button { class: "smart", disabled: busy, title: "1 click (Ctrl+U): AI đo sáng theo da người, nền theo phong cách CES, cộng phong cách riêng bạn đã dạy, rồi tự đặt Exposure, Contrast, Highlights, Shadows, Whites, Blacks, Vibrance. Chỉnh lại theo ý bạn: AI ghi nhớ để lần sau làm giống bạn hơn", onclick: |_| acts::auto(1), Spark {} "AI Auto Tone" }
                    button { class: "tiny habit", title: "Phong cách AI đã học từ bạn: xem, bật / tắt học, quên", "aria-label": "Phong cách AI đã học", onclick: |_| *SHEET.write() = Some(Sheet::Habits), "⋯" }
                }
                Row { i: 2, name: "Exposure", groove: "linear-gradient(90deg,#111,#eee)" }
                Row { i: 3, name: "Contrast" }
                div { class: "gap2" }
                for (i, name) in [(4, "Highlights"), (5, "Shadows"), (6, "Whites"), (7, "Blacks")] { Row { key: "{i}", i, name } }
                div { class: "gap2" }
                div { title: "Dựng lại vùng cháy sáng của ảnh JPG: AI đoán phần sáng và màu đã mất từ các điểm xung quanh. Chỗ trắng xoá hoàn toàn thì chỉ có lại mảng sáng tối và màu, không có lại vân vải hay nét chữ. Ảnh RAW không cần thanh này: kéo Highlights xuống là lấy lại được", Row { i: at(Dial::Burn), name: "Vùng cháy (AI)" } }
                h2 { "Presence" }
                for (i, name) in [(8, "Texture"), (9, "Clarity"), (at(Dial::Dehaze), "Dehaze")] { Row { key: "{i}", i, name } }
                div { class: "gap2" }
                Row { i: 10, name: "Vibrance", groove: "linear-gradient(90deg,#777,#e040a0)" }
                Row { i: 11, name: "Saturation", groove: "linear-gradient(90deg,#777,#e04040)" }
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
