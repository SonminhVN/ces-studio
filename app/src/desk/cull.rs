//! Tab Culling. Trái: Thao tác nhanh, Quick Develop, Lọc tự động. Trên lưới: chọn nhóm ảnh nào được hiện. Giữa: lưới hoặc ảnh lớn. Dưới: phân
//! loại các ảnh đang chọn (Tag, Loại, sao, nhãn màu). Phải: ảnh đang xem.
use super::{boxes::Capt, cell, develop::SkinBox, panels::SmartBox, home, js, menu::Pinned, Ico, Panel, CARD, FOLDER, PORT};
use crate::{acts, crew, dials::*, folder, look, model::*, pics::Pic, preset, serve::url, settings::{tweak, SETTINGS}, sift, team, stage, take::{self, CARDS}};
use ces_core::{cull::Why, moment::{KINDS, OTHER}};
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
    let (empty, bare) = (PHOTOS.read().is_empty(), SETTINGS.read().no_side);
    rsx! {
        div { class: if bare { "cull nopane" } else { "cull" },
            Rail {}
            main {
                if empty {
                    home::Welcome {}
                } else {
                    if !big {
                        Tools {}
                    }
                    Filters {}
                    if big {
                        Loupe {}
                    } else {
                        Grid {}
                    }
                    Bar {}
                }
            }
            if !bare { Side {} }
        }
    }
}

// ------------------------------------------------------------ cột trái: Thao tác nhanh, Quick Develop, Lọc tự động
#[component]
fn Rail() -> Element {
    rsx! {
        aside { class: "rail quick",
            Panel { id: "quick", title: "Thao tác nhanh", extra: rsx! { button { class: "tiny", title: "Mọi việc nhập, xuất; ghim việc hay dùng ra đây", onclick: |_| *SHEET.write() = Some(Sheet::Menu), "Thêm..." } }, Actions {} }
            Panel { id: "qd", title: "Quick Develop", Quick {} }
            Panel { id: "sift", title: "Lọc tự động", Sift {} }
        }
    }
}

/// Nhập và xuất, mỗi việc một nút.
#[component]
fn Actions() -> Element {
    let (busy, here) = (BUSY.read().is_some(), folder::FOLDER.read().clone());
    let old: Vec<(String, String)> = SETTINGS.read().recent.iter().filter(|r| here.as_ref().is_none_or(|h| h.to_string_lossy() != r.as_str())).take(8).map(|r| (r.clone(), std::path::Path::new(r).file_name().map_or(r.clone(), |n| n.to_string_lossy().into()))).collect();
    rsx! {
        div { class: "pair",
            button { title: "Mở thư mục ảnh có sẵn trong máy (Ctrl+O)", onclick: |_| home::ask(), Ico { d: FOLDER } "Mở thư mục" }
            button { title: "Chép ảnh từ thẻ nhớ vào máy rồi mở (Ctrl+G)", disabled: busy, onclick: |_| take::ask(), Ico { d: CARD } "Nhập ảnh" }
        }
        for (d, name) in CARDS.read().iter() {
            button { key: "{d.display()}", class: "card", disabled: busy, onclick: { let d = d.clone(); move |_| take::ask_card(&d) }, Ico { d: CARD } span { "Thẻ nhớ {name}" } em { "Chép vào máy" } }
        }
        if !old.is_empty() {
            select { class: "wide", "aria-label": "Thư mục vừa mở", onchange: |e| if !e.value().is_empty() { folder::open(e.value().into()) },
                option { value: "", selected: true, "Thư mục vừa mở" }
                for (full, name) in old { option { key: "{full}", value: "{full}", title: "{full}", "{name}" } }
            }
        }
        Pinned {}
    }
}

/// Bước nhỏ, bước lớn của một thanh trong Quick Develop.
fn step(i: usize) -> (f32, f32) {
    if i == 2 { (1.0 / 3.0, 1.0) } else { (5.0, 20.0) }
}

/// Cân bằng trắng cho ảnh JPG: (tên, temp, tint) so với lúc chụp.
const LIGHTS: [(&str, f32, f32); 6] = [("Như lúc chụp", 0.0, 0.0), ("Trời mây", 10.0, 2.0), ("Bóng râm", 18.0, 4.0), ("Đèn sợi đốt", -35.0, 0.0), ("Đèn huỳnh quang", -22.0, 12.0), ("Flash", 6.0, 0.0)];

/// Chỉnh nhanh cho các ảnh đang chọn, không cần sang Develop.
#[component]
fn Quick() -> Element {
    let ids = targets();
    let (off, busy, all) = (ids.is_empty(), BUSY.read().is_some(), SETTINGS.read().all_steps);
    let e = seen();
    let light = LIGHTS.iter().position(|l| (l.1, l.2) == (e.temp, e.tint)).map_or(-1, |i| i as i32);
    let steps: &[(usize, &'static str)] = if all { &[(2, "Exposure"), (3, "Contrast"), (4, "Highlights"), (5, "Shadows"), (6, "Whites"), (7, "Blacks"), (9, "Clarity"), (10, "Vibrance")] } else { &[(2, "Exposure"), (9, "Clarity"), (10, "Vibrance")] };
    let nudge = |i: usize, name: &'static str, d: f32| acts::pull(targets(), name, move |old| {
        let (mut e, (min, max, _)) = (old.clone(), span(i));
        e.set(i, (old.get(i) + d).clamp(min, max));
        e
    });
    rsx! {
        button { class: "main full", disabled: off || busy, title: "Một nút làm hết: AI Auto Tone, Auto màu, trắng da nhẹ, riêng từng ảnh (Ctrl+Alt+U). Không tự xuất.", onclick: |_| acts::auto(3), "FULL AUTO" }
        h2 { "Da người" }
        SkinBox {}
        SmartBox { brief: true }
        div { class: "opt", span { "Preset" }
            select { disabled: off, "aria-label": "Áp preset", onchange: |ev| { let v = ev.value(); if let Some(p) = preset::find(&v).filter(|_| !v.is_empty()) { preset::apply(targets(), &p) } js("document.activeElement?.blur?.(); document.querySelectorAll('.opt select')[0].value = ''".into()) },
                option { value: "", selected: true, "Chọn preset" }
                preset::Options {}
            }
        }
        div { class: "opt", span { "White Balance" }
            select { disabled: off, "aria-label": "White Balance", onchange: |ev| if let Some(l) = ev.value().parse::<usize>().ok().and_then(|i| LIGHTS.get(i)) { let (t, n) = (l.1, l.2); acts::pull(targets(), "White Balance", move |old| ces_core::photo::Edit { temp: t, tint: n, ..old.clone() }) },
                if light < 0 { option { value: "x", selected: true, "Tự chỉnh" } }
                for (i, l) in LIGHTS.iter().enumerate() { option { key: "{i}", value: "{i}", selected: light == i as i32, "{l.0}" } }
            }
        }
        div { class: "opt", span { "Tone Control" } button { disabled: off || busy, title: "AI nhận cảnh, đo sáng theo da rồi tự kéo các thanh, riêng từng ảnh", onclick: |_| acts::auto(1), "AI Auto" } }
        div { class: "opt", span { "Color Mixer" } button { disabled: off || busy, title: "Tự cân các màu ở Color Mixer, riêng từng ảnh", onclick: |_| acts::auto(2), "Auto" } }
        for (i, name) in steps.iter().copied() {
            div { key: "{i}", class: "opt steps", span { "{name}" }
                div { for (t, k) in [("«", -1.0f32), ("‹", -0.5), ("›", 0.5), ("»", 1.0)] {
                    button { key: "{t}", disabled: off, "aria-label": "{name} {t}", onclick: move |_| { let (s, b) = step(i); nudge(i, name, if k.abs() < 1.0 { s * k.signum() } else { b * k }) }, "{t}" }
                } }
            }
        }
        button { class: "tiny more", onclick: move |_| tweak(|s| s.all_steps = !all), if all { "Thu gọn" } else { "Thêm thanh" } }
        div { class: "pair",
            button { disabled: off, title: "Chọn mục rồi chép thiết lập của ảnh đang xem (Ctrl+Shift+C)", onclick: |_| *SHEET.write() = Some(Sheet::Sync(false)), "Chép" }
            button { disabled: off || CLIP.read().is_none(), title: "Dán cho các ảnh đang chọn (Ctrl+Shift+V)", onclick: |_| acts::paste(), "Dán" }
        }
        div { class: "pair",
            button { disabled: acts::BATCHES.read().is_empty(), title: "Lùi lần chỉnh gần nhất cho mọi ảnh của lần đó (Ctrl+Z)", onclick: |_| acts::unbatch(), "Hoàn tác" }
            button { disabled: off, title: "Bỏ mọi chỉnh sửa (Ctrl+Shift+R)", onclick: |_| acts::reset(), "Reset All" }
        }
    }
}

/// Một tiêu chí: ô bật tắt, và số ảnh nó đang loại (bấm vào số để xem các ảnh đó).
#[component]
fn Rule(#[props(default)] id: &'static str, name: String, why: Why, on: bool, set: EventHandler<bool>, #[props(default)] tip: String) -> Element {
    let n = PHOTOS.read().iter().filter(|p| Show::Why(why).takes(p)).count();
    let here = *SHOW.read() == Show::Why(why);
    rsx! {
        div { class: "rule", title: "{tip}", "data-rule": id,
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
    let left = sift::left();
    rsx! {
        Rule { id: "whole", name: "Cắt đầu, cắt chân", why: Why::Cut, on: r.whole, set: |v| { sift::rule(|r| r.whole = v); team::regroup() }, tip: "Loại ảnh mà chủ thể bị mép khung cắt. Chụp chân dung nửa người thì bỏ tick." }
        Rule { id: "blur", name: "Chủ thể mờ", why: Why::Subject, on: r.subject.is_some(), set: |v: bool| sift::rule(|r| r.subject = v.then_some(30.0)), tip: "Đo độ nét trên người chính, không tính nền." }
        if let Some(v) = r.subject {
            Least { value: v, set: |v| sift::rule(|r| r.subject = Some(v)) }
        }
        Rule { name: "Mặt mờ", why: Why::Face, on: r.face.is_some(), set: |v: bool| sift::rule(|r| r.face = v.then_some(40.0)), tip: "Đo độ nét của khuôn mặt lớn nhất." }
        if let Some(v) = r.face {
            Least { value: v, set: |v| sift::rule(|r| r.face = Some(v)) }
        }
        Rule { id: "eyes", name: "Nhắm mắt", why: Why::Eyes, on: r.eyes.is_some(), set: |v: bool| sift::rule(|r| { r.eyes = v.then_some(15.0); r.blink |= v }), tip: "Loại hẳn ảnh mà người chính nhắm mắt, kể cả khi ảnh nét. Người cúi đầu, quay ngang thì không xét. Thường không cần bật: khi chọn tấm đẹp trong các ảnh trùng, app đã xếp tấm chớp mắt ra sau." }
        if let Some(v) = r.eyes {
            Least { value: v, set: |v| sift::rule(|r| r.eyes = Some(v)) }
        }
        if r.eyes.is_some() || r.best || team::TEAM.read().on {
            div { class: "rule sub2", title: "Trong các tấm nét ngang nhau, tấm chớp mắt xếp sau tấm mở mắt. Tắt cho cảnh cảm xúc (ăn mừng, cầu nguyện): chỉ cần ảnh nét.",
                label { input { r#type: "checkbox", checked: r.blink, onchange: |e| sift::rule(|r| { r.blink = e.checked(); if !r.blink { r.eyes = None } }) } "Xét mắt nhắm" } }
            if r.blink { div { class: "rule sub2", title: "Miệng há to (hét, ăn mừng, cười to): mắt khép lúc đó là cảm xúc, không coi là chớp mắt.",
                label { input { r#type: "checkbox", checked: r.emotion, onchange: |e| sift::rule(|r| r.emotion = e.checked()) } "Bỏ qua mặt đang biểu cảm" } } }
        }
        Rule { id: "face", name: "Không có mặt người", why: Why::NoFace, on: r.need_face, set: |v| sift::rule(|r| r.need_face = v) }
        Rule { name: "Cháy sáng, quá tối", why: Why::Light, on: r.light, set: |v| sift::rule(|r| r.light = v) }
        Rule { id: "twins", name: "Trùng, giữ tấm đẹp", why: Why::Twin, on: r.best, set: |v| sift::rule(|r| r.best = v), tip: "Các ảnh chụp liền nhau, giống nhau: chỉ giữ tấm nét và đủ người nhất." }
        Players {}
        Moments {}
        if *sift::LOOKING.read() {
            button { class: "wide", onclick: |_| sift::stop(), "Dừng" }
        } else {
            button { class: "wide main", disabled: left == 0 || BUSY.read().is_some(), onclick: |_| sift::run(), if left > 0 { "Lọc {left} ảnh" } else if PHOTOS.read().is_empty() { "Lọc ảnh" } else { "Đã lọc xong" } }
        }
    }
}

/// Nhận dạng cầu thủ: gom ảnh của mỗi người thành một stack, chọn ảnh chia đều cho mọi người.
#[component]
fn Players() -> Element {
    let (t, show) = (team::TEAM.read().clone(), *SHOW.read());
    let extra = PHOTOS.read().iter().filter(|p| Show::Why(Why::Extra).takes(p)).count();
    let n = team::count();
    rsx! {
        div { class: "rule", "data-rule": "team",
            title: "Bật rồi bấm Lọc: AI nhận ra từng cầu thủ và gom ảnh của mỗi người thành một stack, ảnh đẹp nhất lên đầu. Mỗi ảnh tính cho người chính: to, gần giữa, nét. AI nhìn mặt, tóc, áo, quần; người quay lưng hay mặt nhoè có thể bị lẫn với đồng đội. Chạy ngay trên máy, không gửi ảnh đi đâu và không gắn tên ai.",
            label {
                input { r#type: "checkbox", checked: t.on, onchange: |e| team::set(|t| t.on = e.checked()) }
                "Nhận dạng cầu thủ (bóng đá)"
            }
        }
        if t.on {
            div { class: "kinds",
                label { class: "most", title: "Chỉ giữ bấy nhiêu ảnh đẹp nhất, chia đều cho mọi cầu thủ. Mỗi pha bóng lấy một tấm trước rồi mới tới tấm kế tiếp. Ảnh đã Tag luôn được giữ. Để trống: lấy hết.",
                    "Chỉ lấy"
                    input { r#type: "number", min: 0, max: 99999, step: 10, placeholder: "tất cả", value: if t.most > 0 { "{t.most}" } else { "" }, "aria-label": "Chỉ lấy mấy ảnh, chia đều cho cầu thủ",
                        onchange: |e| team::set(|t| t.most = e.value().trim().parse().unwrap_or(0)) }
                    "ảnh"
                    if extra > 0 {
                        button { class: if show == Show::Why(Why::Extra) { "on" }, title: "Xem các ảnh không được chọn", onclick: move |e| { e.prevent_default(); *SHOW.write() = if show == Show::Why(Why::Extra) { Show::All } else { Show::Why(Why::Extra) } }, "{extra}" }
                    }
                }
                div { class: "line2", title: "Mỗi cầu thủ không quá bấy nhiêu ảnh. Đang đặt Chỉ lấy mà không đủ người thì app lấy thêm cho đủ số.",
                    label { r#for: "each", "Mỗi người" }
                    select { id: "each", onchange: |e| team::set(|t| t.each = e.value().parse().unwrap_or(0)),
                        for k in [0, 1, 2, 3, 4, 5, 8, 10] { option { key: "{k}", value: "{k}", selected: k == t.each, if k == 0 { "Không giới hạn" } else { "Tối đa {k} ảnh" } } }
                    }
                }
                div { class: "line2", title: "Gộp mạnh: ít stack hơn, dễ lẫn người hơn. Tách kỹ: ít lẫn người hơn, một cầu thủ có thể thành vài stack.",
                    label { r#for: "tight", "Mức tách" }
                    select { id: "tight", onchange: |e| team::set(|t| t.tight = e.value().parse().unwrap_or(1)),
                        for (i, (name, _)) in ces_core::squad::TIGHT.iter().enumerate() { option { key: "{i}", value: "{i}", selected: i == t.tight, "{name}" } }
                    }
                }
                if n > 0 { p { class: "hint", role: "status", "{n} cầu thủ, mỗi người một stack. Bấm S trên một ảnh để mở stack." } }
            }
        }
    }
}

/// Lọc theo khoảnh khắc (bóng đá, futsal): loại cảnh nào được lấy, chỉ lấy mấy ảnh.
#[component]
fn Moments() -> Element {
    let (want, plain, show) = (WANT.read().clone(), *PLAIN.read(), *SHOW.read());
    let all = PHOTOS.read();
    let (seen, extra) = (all.iter().any(|p| p.moment.is_some()), all.iter().filter(|p| Show::Why(Why::Extra).takes(p)).count());
    rsx! {
        div { class: "rule", "data-rule": "moment",
            title: "AI xem mỗi ảnh là cảnh gì. Trong các tấm nét ngang nhau, tấm có khoảnh khắc đẹp hơn được xếp trước. AI học từ hai album futsal của giải; ảnh không phải bóng đá thì không xét.",
            label {
                input { r#type: "checkbox", checked: want.on, onchange: |e| sift::want(|w| w.on = e.checked()) }
                "Ưu tiên khoảnh khắc đẹp"
            }
        }
        if want.on {
            div { class: "kinds",
                if team::TEAM.read().on { p { class: "hint", "Số ảnh muốn lấy: đặt ở mục Cầu thủ." } } else { label { class: "most", title: "Chọn một bộ đủ cảnh theo tỉ lệ của album mẫu, mỗi pha lấy một tấm trước. Ảnh đã Tag luôn được giữ. Để trống: lấy hết.",
                    "Chỉ lấy"
                    input { r#type: "number", min: 0, max: 99999, step: 10, placeholder: "tất cả", value: if want.most > 0 { "{want.most}" } else { "" }, "aria-label": "Chỉ lấy mấy ảnh",
                        onchange: |e| sift::want(|w| w.most = e.value().trim().parse().unwrap_or(0)) }
                    "ảnh"
                    if extra > 0 {
                        button { class: if show == Show::Why(Why::Extra) { "on" }, title: "Xem các ảnh không được chọn", onclick: move |e| { e.prevent_default(); *SHOW.write() = if show == Show::Why(Why::Extra) { Show::All } else { Show::Why(Why::Extra) } }, "{extra}" }
                    }
                } }
                if plain {
                    p { class: "hint", "Bộ ảnh này không giống bóng đá, nên không xét khoảnh khắc." }
                } else {
                    for k in 0..8u8 {
                        Kind { key: "{k}", k, on: !want.skip[k as usize], n: all.iter().filter(|p| Show::Kind(k).takes(p)).count(), seen }
                    }
                }
            }
        }
    }
}

#[component]
fn Kind(k: u8, on: bool, n: usize, seen: bool) -> Element {
    let (name, here) = (KINDS[k as usize].0, *SHOW.read() == Show::Kind(k));
    rsx! {
        div { class: "rule", title: "Bỏ tích: ảnh loại này bị loại. Bấm số ảnh để chỉ xem loại này.",
            label {
                input { r#type: "checkbox", checked: on, onchange: move |e| sift::want(|w| w.skip[k as usize] = !e.checked()) }
                "{name}"
            }
            if seen {
                button { class: if here { "see on" } else { "see" }, disabled: n == 0, "aria-label": "Xem {n} ảnh {name}", onclick: move |_| *SHOW.write() = if here { Show::All } else { Show::Kind(k) }, "{n}" }
            }
        }
    }
}

// ------------------------------------------------------------ trên lưới: đang hiện nhóm nào
/// Nhóm theo trạng thái chọn một; số sao và nhãn màu lọc thêm bên trong nhóm đó.
#[component]
fn Filters() -> Element {
    let all = PHOTOS.read();
    let (show, least, hue) = (*SHOW.read(), *LEAST.read(), *HUE.read());
    let count = |s: Show| all.iter().filter(|p| s.takes(p)).count();
    let toggle = |v: u8, sig: &GlobalSignal<u8>| { let now = *sig.peek(); *sig.write() = if now == v { 0 } else { v } };
    rsx! {
        div { class: "filters", role: "toolbar", "aria-label": "Chọn ảnh nào được hiện",
            div { class: "seg", for (name, s) in [("Tất cả", Show::All), ("Đã Tag", Show::Tagged), ("Chưa xem", Show::Fresh), ("Bị loại", Show::Rejected), ("Đã chỉnh", Show::Edited)] {
                button { key: "{name}", class: if show == s { "on" }, onclick: move |_| *SHOW.write() = s, "{name}" em { "{count(s)}" } }
            } }
            div { class: "stars", title: "Chỉ hiện ảnh từ bấy nhiêu sao trở lên",
                for n in 1..=5u8 { button { key: "{n}", class: if n <= least { "on" }, "aria-label": "Từ {n} sao, {count(Show::Stars(n))} ảnh", title: "Từ {n} sao: {count(Show::Stars(n))} ảnh", onclick: move |_| toggle(n, &LEAST), "★" } }
            }
            div { class: "dots", for (i, (name, hex)) in LABELS.iter().enumerate().skip(1) {
                button { key: "{i}", class: if hue as usize == i { "on" }, "aria-label": "Nhãn {name}", title: "Nhãn {name}: {count(Show::Label(i as u8))} ảnh", onclick: move |_| toggle(i as u8, &HUE), i { class: "dot", style: "background:{hex}" } }
            } }
            for (name, n) in acts::collections() {
                { let here = show == Show::Col(mark_of(&name)); rsx! {
                    button { key: "{name}", class: if here { "col on" } else { "col" }, title: "Bộ sưu tập {name}", onclick: { let m = mark_of(&name); move |_| *SHOW.write() = if here { Show::All } else { Show::Col(m) } }, "{name}" em { "{n}" } }
                    if here { button { class: "tiny", title: "Bỏ bộ sưu tập này, ảnh giữ nguyên", onclick: { let n = name.clone(); move |_| acts::scatter(&n) }, "Xoá bộ này" } }
                } }
            }
            if let Show::Kind(k) = show {
                button { class: "on", title: "Bấm để hiện lại tất cả", onclick: |_| *SHOW.write() = Show::All, "{KINDS[k as usize].0} ×" }
            } else if let Show::Why(w) = show {
                button { class: "on", title: "Bấm để hiện lại tất cả", onclick: |_| *SHOW.write() = Show::All, "Loại vì: {sift::label(w)} ×" }
            } else if show != Show::All || least > 0 || hue > 0 {
                button { class: "tiny", onclick: |_| all_shown(), "Bỏ lọc" }
            }
        }
    }
}

/// Bộ lọc đang tạm tắt, để Ctrl+L bật lại.
static PAUSED: GlobalSignal<Option<(Show, u8, u8, String)>> = Signal::global(|| None);

/// Ctrl+L: tạm tắt mọi bộ lọc, bấm lần nữa thì bật lại như cũ.
pub fn pause_filters() {
    let now = (*SHOW.peek(), *LEAST.peek(), *HUE.peek(), FIND.peek().clone());
    if now != (Show::All, 0, 0, String::new()) {
        all_shown();
        *PAUSED.write() = Some(now);
        *NOTE.write() = "Đã tạm tắt bộ lọc ảnh. Ctrl+L để bật lại".into();
        return;
    }
    let was = PAUSED.write().take();
    *NOTE.write() = match was {
        Some(was) => {
            (*SHOW.write(), *LEAST.write(), *HUE.write(), *FIND.write()) = was;
            "Đã bật lại bộ lọc ảnh".into()
        }
        None => "Chưa đặt bộ lọc nào".into(),
    };
}

/// Bỏ mọi bộ lọc của lưới.
fn all_shown() {
    (*SHOW.write(), *LEAST.write(), *HUE.write()) = (Show::All, 0, 0);
    FIND.write().clear();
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
    pile: usize, // số ảnh trong stack mà tấm này đứng đầu
    inpile: bool,
    quick: bool,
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
    } else if *PAGE.peek() != Page::Grid && PICKED.peek().len() > 1 && PICKED.peek().contains(&id) {
        *NOW.write() = Some(id); // đang chọn nhiều ảnh: chỉ đổi ảnh đang xem, như Lightroom
    } else {
        pick(id);
    }
}

#[allow(non_snake_case)]
fn Cell(p: CellProps) -> Element {
    let id = p.id;
    let class = format!(
        "cell{}{}{}{}",
        if p.inpile { " inpile" } else { "" },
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
                img { src: url("t", id, if *ORIGIN.read() { p.ver | ORIGIN_VER } else { p.ver }), alt: "", draggable: "false" }
            }
            if p.pile > 0 { span { class: "pile", title: "Stack {p.pile} ảnh, bấm S để mở hoặc gộp", "{p.pile}" } }
            if p.quick { i { class: "qc", title: "Trong Quick Collection (B)" } }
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
    let mut sizes: std::collections::HashMap<u32, usize> = Default::default();
    all.iter().filter(|p| p.pile > 0).for_each(|p| *sizes.entry(p.pile).or_default() += 1);
    let cells: Vec<CellProps> = spots.iter().enumerate().filter_map(|(k, i)| Some((from + k, *by.get(i)?))).map(|(k, p)| CellProps {
        id: p.id, ver: p.ver, name: p.name.clone(), flag: p.flag, why: p.auto.as_ref().filter(|_| p.flag == Flag::None).map(sift::short), stars: p.stars, label: p.label, edited: !p.edit.is_plain(), raw: p.raw, unread: p.unread,
        picked: picked.contains(&p.id), now: now == Some(p.id), pile: if p.head { sizes.get(&p.pile).copied().unwrap_or(0) } else { 0 }, inpile: p.pile > 0, quick: p.quick, x: EDGE + (k % n) as f32 * (w + GAP), y: EDGE + (k / n) as f32 * row,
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
                p { class: "none", "Không có ảnh nào khớp bộ lọc." button { onclick: |_| all_shown(), "Hiện tất cả" } }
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
                    onclick: { let id = p.id; move |e| click(id, e) },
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
    let Some(p) = current().map(Photo::as_seen) else { return rsx! {} };
    let (large, sharp) = (look::large_ready(&p), look::sharp_ready(&p));
    rsx! {
        div { class: "loupe",
            div { key: "{p.id}", class: "zoom", "data-id": "{p.id}", "data-ver": "{p.ver}", "data-w": "{p.size().0}", style: "--r:{p.ratio()}",
                img { src: url("t", p.id, p.ver), alt: "", draggable: "false" }
                if large {
                    img { src: url("v", p.id, p.ver), alt: "{p.name}", draggable: "false" }
                }
                if sharp {
                    img { src: url("f", p.id, p.ver), alt: "", draggable: "false" }
                }
            }
            if *ORIGIN.read() { span { class: "badge say", "Ảnh gốc · E để xem bản đã chỉnh" } }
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

// ------------------------------------------------------------ dưới: phân loại
/// Tag, Loại, sao, nhãn màu cho các ảnh đang chọn. Develop và Retouch dùng chung, có thêm nút xem ảnh gốc.
#[component]
pub fn Bar(#[props(default)] children: Element) -> Element {
    let ids = targets();
    let (n, all) = (ids.len(), PHOTOS.read());
    let off = n == 0;
    let mut its = all.iter().filter(|p| ids.contains(&p.id));
    let first = its.next();
    // ảnh nào cũng như nhau thì nút sáng lên theo
    let (mut tag, mut no, mut stars, mut label) = first.map_or((false, false, 0, 0), |p| (p.flag == Flag::Tag, p.out(), p.stars, p.label));
    for p in its {
        (tag, no) = (tag && p.flag == Flag::Tag, no && p.out());
        (stars, label) = (if p.stars == stars { stars } else { 0 }, if p.label == label { label } else { 0 });
    }
    rsx! {
        div { class: "bar",
            span { class: "count", if n == 1 { "1 ảnh" } else { "{n} ảnh đang chọn" } }
            div { class: "set",
                button { class: if tag { "on" }, disabled: off, title: "Tag (T)", onclick: |_| acts::flag(Flag::Tag), "Tag" kbd { "T" } }
                button { class: if no { "on no" }, disabled: off, title: "Loại (X)", onclick: |_| acts::flag(Flag::Reject), "Loại" kbd { "X" } }
            }
            div { class: "set stars", title: "Chấm sao (1 tới 5, 0 để xoá)",
                for s in 1..=5u8 {
                    button { key: "{s}", class: if s <= stars { "on" }, disabled: off, "aria-label": "{s} sao", onclick: move |_| acts::stars(s), "★" }
                }
            }
            div { class: "set dots", title: "Nhãn màu (6 tới 9)",
                for (i, (name, hex)) in LABELS.iter().enumerate().skip(1) {
                    button { key: "{i}", class: if label as usize == i { "on" }, disabled: off, "aria-label": "Nhãn {name}", onclick: move |_| acts::label(i as u8), i { class: "dot", style: "background:{hex}" } }
                }
            }
            {children}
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
            let h = crew::run(move || crew::small(&p).map(|s| stage::histogram(&if p.edit.is_plain() { s } else { Pic::from(&crew::develop(s.plane(), &p, &p.edit)) }, 1))).await;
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
                button { class: "view", title: "Xem lớn (Space)", onclick: |_| *PAGE.write() = Page::View, img { src: url("t", p.id, if *ORIGIN.read() { p.ver | ORIGIN_VER } else { p.ver }), alt: "{p.name}" } }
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
                    if let Some(m) = p.moment.filter(|m| m.kind != OTHER) {
                        dt { "Khoảnh khắc" } dd { "{m.name()}, {m.sure * 100.0:.0} %" }
                    }
                }
            }
            Capt { id: p.id }
            if let Some((_, w)) = p.auto.as_ref().filter(|_| p.flag == Flag::None) {
                p { class: "why", "Bị loại: {w}." button { onclick: |_| acts::flag(Flag::Reject), "Giữ lại" kbd { "X" } } }
            }
            button { class: "wide", onclick: |_| *PAGE.write() = Page::Develop, "Chỉnh ảnh này" kbd { "D" } }
        }
    }
}
