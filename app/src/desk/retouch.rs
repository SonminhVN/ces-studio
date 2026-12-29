//! Tab Retouch, cùng bố cục với bản 1.x: cột trái như Develop; bên phải là bốn mức gợi ý, rồi Heal, Dodge & Burn, Portrait Volumes, Làm trắng răng, mỗi mục có ô bật
//! tắt riêng. Phép tính ở ces_core::retouch.
use super::{develop::Row, room::Room, rub::RubBox, Panel};
use crate::{dials::*, model::*};
use dioxus::prelude::*;

/// Một công cụ: ô tick bật tắt, các thanh. Tắt thì các thanh vẫn nhớ số cũ.
#[component]
fn Tool(id: &'static str, title: &'static str, bit: u8, hint: &'static str, children: Element) -> Element {
    let on = seen().retouch.off & bit == 0;
    rsx! {
        Panel { id, title,
            extra: rsx! { input { r#type: "checkbox", checked: on, "aria-label": "Dùng {title}", title: "Bỏ tick thì công cụ này không chạy, các thanh vẫn nhớ",
                onchange: move |e| { let v = e.checked(); crate::acts::apply(hand(), &format!("{title}: {}", if v { "bật" } else { "tắt" }), move |old| { let mut e = old.clone(); if v { e.retouch.off &= !bit } else { e.retouch.off |= bit } e }) } } },
            div { class: if on { "tool" } else { "tool off" }, p { class: "hint", "{hint}" } {children} }
        }
    }
}

#[component]
pub fn Retouch() -> Element {
    use_hook(|| *FACING.write() = true);
    use_drop(|| {
        *FACING.write() = false;
        *VEIL.write() = false;
        *SESSION.write() = None; // rời tab mà chưa xác nhận thì coi như huỷ
    });
    if NOW.read().is_none() {
        return rsx! {};
    }
    let r = seen().retouch;
    let many = targets().len();
    rsx! {
        if SESSION.read().is_some() {
            div { class: "session", role: "status",
                p { b { "Retouch cho {super::export::ids().len()} ảnh sắp xuất. " } "Chỉnh ở cột phải, bấm ảnh khác bên dưới để xem thử. Ảnh gốc và thiết lập riêng của ảnh không bị đổi." }
                button { class: "btn", onclick: |_| *PAGE.write() = Page::Export, "Huỷ" }
                button { class: "main", onclick: |_| { let r = *SESSION.peek(); if let Some(r) = r { super::export::put(|o| (o.retouch_own, o.retouch_on) = (Some(r.pack().to_vec()), true)) } *PAGE.write() = Page::Export }, "Xác nhận, về tab Export" }
            }
        }
        Room { face: true,
                Faces {}
                div { class: "levels",
                    for (name, level) in LEVELS {
                        button { key: "{name}", class: if r == (ces_core::retouch::Retouch { off: r.off, body: r.body, ..level }) { "on" }, title: if many > 1 { "Áp cho {many} ảnh đang chọn" } else { "Áp cho ảnh này" }, onclick: move |_| apply_level(name, level), "{name}" }
                    }
                }
                if SESSION.read().is_none() { RubBox {} } // phiên xuất chỉ chỉnh mức chung, không có ảnh nào để tô
                Tool { id: "heal", title: "Heal", bit: 1, hint: "Tự tìm và xoá mụn, đốm đỏ nhỏ trên da. Lỗ chân lông và nếp nhăn được giữ lại.",
                    Row { i: 40, name: "Cường độ" }
                    Row { i: 41, name: "Độ nhạy" }
                    Row { i: 42, name: "Cỡ đốm" }
                    Tick { name: "Giữ nốt ruồi", on: r.mole, set: |on| tick("Giữ nốt ruồi", |r, on| r.mole = on, on) }
                }
                Tool { id: "burn", title: "Dodge & Burn", bit: 2, hint: "San các mảng sáng tối loang lổ trên da, không làm bệt vân da.",
                    Row { i: 43, name: "Cường độ" }
                    Row { i: 44, name: "Cỡ mảng" }
                    Row { i: 45, name: "Đều màu da" }
                }
                Tool { id: "volume", title: "Portrait Volumes", bit: 4, hint: "Tăng khối cho khuôn mặt: sáng gò má, sống mũi, trán; tối hõm má, cạnh hàm.",
                    Row { i: 46, name: "Cường độ" }
                    Row { i: 47, name: "Vùng sáng" }
                    Row { i: 48, name: "Vùng tối" }
                }
                Tool { id: "teeth", title: "Làm trắng răng", bit: 8, hint: "AI tìm răng của từng người, chỉ răng: bớt ngả vàng và sáng lên, môi và lợi giữ nguyên.",
                    Row { i: 49, name: "Cường độ" }
                    Row { i: 50, name: "Độ sáng" }
                }
                Panel { id: "skin", title: "Vùng da",
                    Tick { name: "Hiện vùng được chỉnh (O)", on: *VEIL.read(), set: |on| *VEIL.write() = on }
                    Tick { name: "Gồm cả tai và cổ", on: r.body, set: |on| tick("Gồm cả tai và cổ", |r, on| r.body = on, on) }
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
