//! Tab Retouch: làm da mặt bằng Heal, Dodge & Burn, Portrait Volumes. Phép tính ở ces_core::retouch.
use super::{cull::Film, develop::{Row, Stage}};
use crate::{acts, dials::*, model::*};
use dioxus::prelude::*;

#[component]
pub fn Retouch() -> Element {
    use_hook(|| *FACING.write() = true);
    use_drop(|| {
        *FACING.write() = false;
        *VEIL.write() = false;
    });
    let Some(p) = current() else { return rsx! {} };
    let (before, r) = (*BEFORE.read(), seen().retouch);
    let many = level_targets().len();
    rsx! {
        div { class: "dev",
            aside { class: "rail",
                h2 { "Mức gợi ý" }
                for (name, level) in LEVELS {
                    button { key: "{name}", class: if r == level { "line on" } else { "line" }, onclick: move |_| apply_level(name, level), span { "{name}" } }
                }
                p { class: "hint", if many > 1 { "Áp cho {many} ảnh đang chọn, rồi kéo thanh để tăng giảm từng ảnh." } else { "Bấm một mức rồi kéo thanh để tăng giảm. Muốn áp cho nhiều ảnh thì chọn chúng ở Culling trước." } }
                h2 { "History" }
                for (i, (name, _)) in p.past.iter().enumerate().rev().take(60) {
                    button { key: "{i}", class: if i == p.at { "line on" } else { "line" }, onclick: { let at = p.at; move |_| acts::undo(i as isize - at as isize) }, span { "{name}" } }
                }
            }
            main {
                Stage {}
                Film {}
            }
            aside { class: "side",
                Faces {}
                div { class: "pair",
                    button { class: if before { "on" }, title: "Trước / sau retouch (\\)", onclick: move |_| *BEFORE.write() = !before, "Trước / sau" }
                    button { disabled: !r.on(), title: "Bỏ retouch, chỉnh màu giữ nguyên", onclick: |_| apply_level("Bỏ retouch", Default::default()), "Bỏ retouch" }
                }
                h2 { "Heal" }
                p { class: "hint", "Tự tìm và xoá mụn, đốm đỏ nhỏ trên da. Lỗ chân lông và nếp nhăn được giữ lại." }
                Row { i: 40, name: "Cường độ" }
                Row { i: 41, name: "Độ nhạy" }
                Row { i: 42, name: "Cỡ đốm" }
                Tick { name: "Giữ nốt ruồi", on: r.mole, set: |on| tick("Giữ nốt ruồi", |r, on| r.mole = on, on) }
                h2 { "Dodge & Burn" }
                p { class: "hint", "San các mảng sáng tối loang lổ trên da, không làm bệt vân da." }
                Row { i: 43, name: "Cường độ" }
                Row { i: 44, name: "Cỡ mảng" }
                Row { i: 45, name: "Đều màu da" }
                h2 { "Portrait Volumes" }
                p { class: "hint", "Tăng khối cho khuôn mặt: sáng gò má, sống mũi, trán; tối hõm má, cạnh hàm." }
                Row { i: 46, name: "Cường độ" }
                Row { i: 47, name: "Vùng sáng" }
                Row { i: 48, name: "Vùng tối" }
                h2 { "Vùng da" }
                Tick { name: "Gồm cả tai và cổ", on: r.body, set: |on| tick("Gồm cả tai và cổ", |r, on| r.body = on, on) }
                Tick { name: "Hiện vùng da được chỉnh (O)", on: *VEIL.read(), set: |on| *VEIL.write() = on }
            }
        }
    }
}

#[component]
fn Tick(name: &'static str, on: bool, set: EventHandler<bool>) -> Element {
    rsx! {
        label { class: "tick", input { r#type: "checkbox", checked: on, onchange: move |e| set.call(e.checked()) } "{name}" }
    }
}
