//! Cọ tẩy ở tab Retouch: tô lên vết sẹo, mụn để xoá, hoặc tô lên chỗ không muốn retouch để trả về như cũ. Phép tính ở ces_core::local.
use super::{develop::Slide, local::{alter, apart, round, sides}, tools::{self, small, uncut}, Panel};
use crate::{dials::seen, model::*};
use ces_core::local::{self, Rub};
use dioxus::{core::spawn_forever, prelude::*};

/// Cọ đang dùng (không có điểm nào).
static PEN: GlobalSignal<Rub> = Signal::global(|| Rub { r: 0.012, feather: 40.0, ..Default::default() });
/// Nét đang vẽ.
static HELD: GlobalSignal<Option<Rub>> = Signal::global(|| None);

const LEAST: f32 = 0.002;
const MOST: f32 = 0.15;

pub fn reset() {
    *HELD.write() = None;
}

/// Phím [ và ].
pub fn size(up: bool) {
    PEN.with_mut(|p| p.r = (p.r * if up { 1.15 } else { 1.0 / 1.15 }).clamp(LEAST, MOST));
}

/// Cầm cọ kiểu này; đang cầm rồi thì buông.
pub fn take(keep: bool) {
    let same = PEN.peek().keep == keep;
    PEN.write().keep = keep;
    tools::hold(if same && *TOOL.peek() == Tool::Rub { Tool::None } else { Tool::Rub });
}

/// alt: đang giữ phím Alt, đổi sang kiểu cọ kia.
pub fn hand(what: &str, alt: bool, x: f32, y: f32) {
    let (x, y) = uncut(&seen(), x, y);
    let at = round([x, y]);
    if what == "down" {
        let p = PEN.peek().clone();
        *HELD.write() = Some(Rub { keep: p.keep != alt, pts: vec![at], ..p });
        return;
    }
    let Some(mut s) = HELD.peek().clone() else { return };
    if s.pts.last().is_none_or(|l| apart(*l, at) > 0.001) { s.pts.push(at) }
    if what == "move" {
        *HELD.write() = Some(s);
    } else if what == "up" {
        *HELD.write() = None;
        if s.keep {
            return alter("Cọ: trả về gốc", true, |l| l.rubs.push(s.clone()));
        }
        spawn_forever(async move {
            let Some((id, _, p)) = small().await else { return };
            let s = Rub { from: local::away(&p, &s.pts, s.r), ..s };
            if current().map(|p| p.id) == Some(id) { alter("Cọ: tẩy vết", true, |l| l.rubs.push(s.clone())) } // đã sang ảnh khác thì thôi
        });
    }
}

/// Lớp phủ trên ảnh: vòng cỡ cọ đi theo chuột, và nét đang vẽ.
#[component]
pub fn Shapes() -> Element {
    let [w, h] = sides();
    let [cx, cy, cw, ch] = seen().crop().unwrap_or([0.0, 0.0, 1.0, 1.0]);
    let (vw, vh) = (cw * w * 1000.0, ch * h * 1000.0);
    rsx! {
        div { class: "grip bare",
            svg { view_box: "0 0 {vw} {vh}", preserve_aspect_ratio: "none",
                if let Some(s) = &*HELD.read() {
                    { let at = |[x, y]: &[f32; 2]| format!("{} {}", (x - cx) * w * 1000.0, (y - cy) * h * 1000.0);
                      let d = format!("M{}L{}", at(&s.pts[0]), s.pts.iter().map(at).collect::<Vec<_>>().join("L"));
                      rsx! { path { class: if s.keep { "rub keep" } else { "rub" }, d, "stroke-width": "{s.r * 2000.0}" } } }
                }
            }
            i { class: "ring", style: "width:{PEN.read().r * 2000.0 / vw * 100.0}%" }
        }
    }
}

pub fn say() -> &'static str {
    if PEN.read().keep { "Tô lên chỗ không muốn retouch. Giữ Alt để tẩy vết, [ ] đổi cỡ cọ" } else { "Tô lên vết cần xoá. Giữ Alt để trả về gốc, [ ] đổi cỡ cọ" }
}

/// Mục Cọ tẩy ở cột phải.
#[component]
pub fn RubBox() -> Element {
    let (p, n, on) = (PEN.read().clone(), seen().local.rubs.len(), *TOOL.read() == Tool::Rub);
    rsx! {
        Panel { id: "rub", title: "Cọ tẩy",
            div { class: "tabs3",
                for (keep, name, tip) in [(false, "Tẩy vết", "Tô lên sẹo, mụn, tóc rối: app vá bằng phần da lành gần đó (Q)"), (true, "Trả về gốc", "Tô lên chỗ không muốn retouch: chỗ đó về như lúc chưa retouch (Shift+Q)")] {
                    button { key: "{name}", class: if on && p.keep == keep { "on" }, "aria-pressed": on && p.keep == keep, title: tip, onclick: move |_| take(keep), "{name}" }
                }
            }
            Slide { name: "Cỡ cọ", v: p.r * 100.0, min: LEAST * 100.0, max: MOST * 100.0, step: 0.1, rest: 1.2, on: |(v, _): (f32, bool)| PEN.write().r = v / 100.0 }
            Slide { name: "Mềm mép", v: p.feather, max: 100.0, rest: 40.0, on: |(v, _): (f32, bool)| PEN.write().feather = v }
            div { class: "pair",
                button { disabled: n == 0, title: "Bỏ nét vẽ gần nhất trên ảnh này", onclick: |_| alter("Bỏ nét cọ cuối", true, |l| { l.rubs.pop(); }), "Bỏ nét cuối" }
                button { disabled: n == 0, onclick: |_| alter("Xoá hết nét cọ", true, |l| l.rubs.clear()), "Xoá hết" }
            }
            p { class: "hint", "Chọn một kiểu rồi tô trên ảnh. Phóng to thì giữ nút giữa của chuột mà kéo để dời ảnh. Đang có {n} nét." }
        }
    }
}
