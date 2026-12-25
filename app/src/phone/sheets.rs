//! Các tấm trượt lên từ cạnh dưới: lọc tự động, xuất, việc khác.
use super::{choosing, develop::Dial};
use crate::{acts, model::*, shelf, sift::{self, RULES}};
use ces_core::cull::Rules;
use dioxus::prelude::*;

#[component]
pub fn Sheets() -> Element {
    let Some(s) = *SHEET.read() else { return rsx! {} };
    rsx! {
        div { class: "veil", onclick: |_| *SHEET.write() = None }
        section { class: "sheet", role: "dialog",
            i { class: "handle" }
            match s {
                Sheet::Filter => rsx! { Filter {} },
                Sheet::Export => rsx! { Export {} },
                Sheet::More => rsx! { More {} },
                Sheet::About => rsx! { About {} },
                Sheet::Take | Sheet::Live | Sheet::Keys | Sheet::Menu | Sheet::Clash | Sheet::Mark => rsx! {},
                Sheet::Habits => rsx! { h2 { "Thói quen AI đã học" } crate::taste::Habits {} },
            }
        }
    }
}

type Rule = (&'static str, fn(&Rules) -> bool, fn(&mut Rules, bool));

#[component]
fn Filter() -> Element {
    let r = RULES.read().clone();
    let looking = *sift::LOOKING.read();
    let left = sift::left();
    let moments = WANT.read().on;
    let rules: [Rule; 6] = [
        ("Cắt đầu, cắt chân", |r| r.whole, |r, v| r.whole = v),
        ("Chủ thể mờ", |r| r.subject.is_some(), |r, v| r.subject = v.then_some(30.0)),
        ("Mặt mờ", |r| r.face.is_some(), |r, v| r.face = v.then_some(30.0)),
        ("Không có mặt người", |r| r.need_face, |r, v| r.need_face = v),
        ("Cháy sáng, quá tối", |r| r.light, |r, v| r.light = v),
        ("Ảnh trùng, giữ tấm đẹp nhất", |r| r.best, |r, v| r.best = v),
    ];
    rsx! {
        h2 { "Loại những ảnh này" }
        for (i, (name, get, set)) in rules.into_iter().enumerate() {
            label { key: "{name}", class: "check",
                span { "{name}" }
                input { r#type: "checkbox", checked: get(&r), onchange: move |e| sift::rule(|r| set(r, e.checked())) }
            }
            if let Some(v) = [None, r.subject, r.face].get(i).copied().flatten() {
                Dial { key: "{i}", name: "Nét dưới", value: v, min: 0.0, max: 100.0, step: 1.0,
                    onmove: move |v| sift::rule(|r| *(if i == 1 { &mut r.subject } else { &mut r.face }) = Some(v)),
                    ondone: move |v| sift::rule(|r| *(if i == 1 { &mut r.subject } else { &mut r.face }) = Some(v)) }
            }
        }
        label { class: "check",
            span { "Ưu tiên khoảnh khắc đẹp (bóng đá)" }
            input { r#type: "checkbox", checked: moments, onchange: |e| sift::want(|w| w.on = e.checked()) }
        }
        p { class: "hint", "Ảnh bị loại chỉ mờ đi trên lưới, không mất. Mở ảnh rồi bấm Loại lần nữa để lấy lại." }
        if looking {
            button { class: "big", onclick: |_| sift::stop(), "Dừng" }
        } else {
            button { class: "main big", disabled: left == 0 || BUSY.read().is_some(), onclick: |_| { *SHEET.write() = None; sift::run() }, if left > 0 { "Lọc {left} ảnh" } else { "Đã lọc hết" } }
        }
    }
}

#[component]
fn Export() -> Element {
    let n = targets().len();
    let size = *acts::SIZE.read();
    let busy = BUSY.read().is_some();
    rsx! {
        h2 { "Xuất {n} ảnh JPG" }
        div { class: "seg", role: "group", "aria-label": "Cạnh dài",
            for (v, name) in acts::SIZES {
                button { key: "{v}", class: if v == size { "on" }, onclick: move |_| *acts::SIZE.write() = v, "{name}" }
            }
        }
        p { class: "hint", if size == 0 { "Giữ nguyên số điểm ảnh của ảnh gốc." } else { "Cạnh dài {size} điểm ảnh. Ảnh nhỏ hơn thì giữ nguyên cỡ." } " Ảnh vào thư viện của máy, giờ chụp và thông số máy ảnh vẫn còn." }
        button { class: "main big", disabled: busy || n == 0, onclick: |_| acts::export(false), "Lưu vào thư viện" }
        button { class: "big", disabled: busy || n == 0, onclick: |_| acts::export(true), "Lưu rồi chia sẻ" }
    }
}

#[component]
fn More() -> Element {
    let n = targets().len();
    let busy = BUSY.read().is_some();
    let grid = *PAGE.read() == Page::Grid;
    let chosen = grid && !PICKED.read().is_empty();
    let mut sure = use_signal(|| false);
    let done = |f: fn()| move |_| { *SHEET.write() = None; f() };
    let full = use_hook(shelf::weight);
    rsx! {
        h2 { if n == 1 { "Ảnh này" } else { "Cho {n} ảnh" } }
        button { class: "item", disabled: busy || n == 0, onclick: done(|| acts::auto(1)), "AI Auto Tone" small { "sáng tối theo cảnh và da" } }
        button { class: "item", disabled: busy || n == 0, onclick: done(|| acts::auto(2)), "Auto màu" small { "cân tám màu ở Color Mixer" } }
        if n == 1 {
            button { class: "item", onclick: done(acts::copy), "Chép thiết lập" }
        }
        button { class: "item", disabled: CLIP.read().is_none() || n == 0, onclick: done(acts::paste), "Dán thiết lập" }
        button { class: "item", disabled: n == 0, onclick: done(acts::reset), "Bỏ mọi chỉnh sửa" }
        button { class: "item", onclick: |_| *SHEET.write() = Some(Sheet::Habits), "Thói quen AI đã học" small { "từ cách bạn chỉnh lại ảnh, {crate::taste::MEMORY.read().samples.len()} ảnh" } }
        if grid {
            button { class: "item", onclick: |_| *SHEET.write() = Some(Sheet::About), "Về app và giấy phép" small { "bản " {env!("CARGO_PKG_VERSION")} } }
            if sure() {
                button { class: "item red", onclick: move |_| { *SHEET.write() = None; acts::forget(targets()); choosing(false) }, "Bấm lần nữa để bỏ {n} ảnh" small { "ảnh trong thư viện còn nguyên" } }
            } else {
                button { class: "item red", disabled: n == 0 || busy, onclick: move |_| sure.set(true), if chosen { "Bỏ ảnh đã chọn khỏi app" } else { "Bỏ các ảnh đang hiện khỏi app" } small { "app đang giữ {full:.0} MB" } }
            }
        }
    }
}

#[component]
fn About() -> Element {
    rsx! {
        h2 { "CES Studio " {env!("CARGO_PKG_VERSION")} }
        p { class: "hint", "Ban điều hành Thể thao Nhân văn CES. Lọc, chỉnh, AI và xuất đều chạy trên máy này; app không gửi ảnh hay thông tin gì ra ngoài. App giữ bản sao của ảnh bạn chọn cho tới khi bạn bỏ ảnh khỏi app; ảnh trong thư viện của máy không bị thay đổi." }
        pre { class: "legal", {include_str!("../../giay_phep.txt")} }
    }
}
