//! Dải ảnh dưới cùng, chung cho Culling (xem lớn), Develop, Retouch, Export. Mỗi ảnh một ô như bản 1.x: cờ, nhãn màu, dấu đã chỉnh, crop, stack, sao.
//! Mọi ảnh đang chọn đều sáng lên, ảnh đang xem sáng nhất. Chỉ vẽ các ô trong tầm mắt nên cuộn được hết thư mục.
use super::js;
use crate::{folder, model::*, serve::url, settings::SETTINGS};
use dioxus::prelude::*;

/// Dải ảnh đang cuộn tới đâu, rộng bao nhiêu (điểm ảnh). desk.js báo về.
pub static SEEN: GlobalSignal<(f32, f32)> = Signal::global(|| (0.0, 1200.0));
/// Cỡ đang kéo dở: (chiều cao ảnh ở dải ảnh, cột trái, cột phải của Develop). Buông tay mới ghi vào cài đặt.
pub static SIZES: GlobalSignal<[f32; 3]> = Signal::global(|| SETTINGS.peek().sizes);
/// Nhỏ nhất, lớn nhất của từng cỡ, như mép kéo của bản 1.x.
const ROOM: [(f32, f32); 3] = [(44.0, 190.0), (210.0, 340.0), (330.0, 700.0)];

/// Kéo mép: which 0 dải ảnh, 1 cột trái, 2 cột phải.
pub fn resize(which: usize, to: f32, done: bool) {
    let Some((lo, hi)) = ROOM.get(which) else { return };
    let v = to.round().clamp(*lo, *hi);
    if SIZES.peek()[which] != v { SIZES.write()[which] = v }
    if done { let s = *SIZES.peek(); crate::settings::tweak(|t| t.sizes = s) }
}

/// Bước giữa hai ô: ô rộng vừa một ảnh ngang 3:2.
fn step(tall: f32) -> f32 {
    (tall * 1.5).round() + 20.0
}

#[component]
pub fn Film() -> Element {
    let ids = use_memo(shown);
    let tall = SIZES.read()[0];
    let wide = step(tall);
    // ảnh đang xem ra khỏi tầm mắt thì cuộn tới; đang trong tầm mắt thì để yên, khỏi trôi khi đang Ctrl + bấm chọn nhiều ảnh
    use_effect(move || {
        let (now, ids) = (*NOW.read(), ids.read());
        let at = ids.iter().position(|i| Some(*i) == now).unwrap_or(0);
        js(format!("requestAnimationFrame(() => cesFilm({at}, {}))", step(SIZES.read()[0])));
    });
    let (ids, all, picked, now, (left, room)) = (ids.read(), PHOTOS.read(), PICKED.read(), *NOW.read(), *SEEN.read());
    let from = ((left / wide).floor() as usize).saturating_sub(3).min(ids.len());
    let to = (((left + room) / wide).ceil() as usize + 3).min(ids.len()).max(from);
    folder::wish(ids[from..to].to_vec());
    let name = now.and_then(|n| all.iter().find(|p| p.id == n)).map(|p| p.name.clone()).unwrap_or_default();
    let n = ids.iter().filter(|i| picked.contains(i)).count();
    rsx! {
        div { class: "filmbox", style: "--fh:{tall}px;--fw:{wide - 8.0}px",
            i { class: "edge up", "data-size": "0", "data-now": "{tall}", title: "Kéo để đổi cỡ dải ảnh" }
            p { class: "filmhead", role: "status", "{ids.len()} ảnh  /  " b { "{n} đang chọn" } "  ·  {name}" }
            div { class: "film",
                div { class: "roll", style: "width:{wide * ids.len() as f32}px",
                    for (i, p) in (from..to).filter_map(|i| all.iter().find(|p| p.id == ids[i]).map(|p| (i, p))) {
                        Frame { key: "{p.id}", x: wide * i as f32, id: p.id, ver: p.ver, name: p.name.clone(), now: now == Some(p.id), picked: picked.contains(&p.id), flag: p.flag, out: p.out(), stars: p.stars, label: p.label,
                            marks: (p.quick, !p.edit.is_plain(), p.edit.crop().is_some(), if p.pile > 0 && p.head { all.iter().filter(|q| q.pile == p.pile).count() } else { 0 }) }
                    }
                }
            }
        }
    }
}

/// Một ô. marks: trong Quick Collection, đã chỉnh, đã crop, số ảnh trong stack.
#[component]
fn Frame(x: f32, id: u32, ver: u32, name: String, now: bool, picked: bool, flag: Flag, out: bool, stars: u8, label: u8, marks: (bool, bool, bool, usize)) -> Element {
    let class = format!("{}{}{}", if picked { "picked" } else { "" }, if now { " now" } else { "" }, if out { " reject" } else { "" });
    rsx! {
        button { class, style: "left:{x}px", title: "{name}", "aria-pressed": picked,
            onclick: move |e| super::cull::click(id, e),
            i { class: match (flag, out) { (Flag::Tag, _) => "flag on", (_, true) => "flag no", _ => "flag" }, title: "Tag / bỏ Tag",
                onclick: move |e| { e.stop_propagation(); change(&[id], |p| p.flag = if p.flag == Flag::Tag { Flag::None } else { Flag::Tag }) },
                svg { view_box: "0 0 12 12", path { d: "M2.5 1.5V11M2.5 2H10L8 5L10 8H2.5" } }
            }
            span { class: "marks",
                if marks.3 > 1 { "⧉{marks.3} " }
                if marks.2 { "✂ " }
                if marks.1 { "± " }
                if marks.0 { "○ " }
                if label > 0 { i { class: "dot", style: "background:{LABELS[label as usize % LABELS.len()].1}" } }
            }
            img { src: url("t", id, ver), alt: "{name}", draggable: "false" }
            if stars > 0 { em { {"★".repeat(stars as usize)} } }
        }
    }
}
