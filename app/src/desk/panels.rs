//! Các mục ở cột phải của Develop, cùng thứ tự với bản 1.x: Tone Curve, Color Mixer, Color Grading, Detail, Lens Corrections, Transform, Effects,
//! Calibration. Mục nào cũng có công tắc tắt tạm và nút Reset.
use super::{develop::{auto_skin, skin_say, Row, Slide}, js, room::{Glyph, Spark, DROP, PULL}, tools::{self, hold, toggle}, Panel};
use crate::{acts, dials::*, flick, model::*, refine, settings::{tweak, SETTINGS}, tones};
use ces_core::{lens::{Up, UPS}, more::{at, monotone, straight, Dial::{self, *}, MONO, SWITCHES}, photo::{Edit, HUE, LUM, SAT}};
use dioxus::prelude::*;

/// Đổi một thiết lập không phải thanh kéo: ô tick, ô chọn.
fn put(name: &str, d: Dial, v: f32) {
    acts::pull(hand(), name, move |old| { let mut e = old.clone(); e[d] = v; e });
}

/// Đưa mọi thiết lập của một mục về ban đầu.
pub fn blank(e: &mut Edit, id: &str) {
    if let Some(i) = SWITCHES.iter().position(|s| s.0 == id) {
        e.take(&Edit::default(), SWITCHES[i].1);
        e[Off] = (e[Off] as u32 & !(1 << i)) as f32;
    }
}

/// Mục có công tắc bật tắt tạm ở đầu, như bản 1.x. Đã chỉnh gì thì rê chuột lên tên mục có thêm nút Reset.
#[component]
fn Part(id: &'static str, title: &'static str, children: Element) -> Element {
    let i = SWITCHES.iter().position(|s| s.0 == id).unwrap();
    let e = seen();
    let mut plain = e.clone();
    blank(&mut plain, id);
    let off = e[Off] as u32 >> i & 1 == 1;
    rsx! {
        Panel { id, title,
            extra: rsx! {
                input { r#type: "checkbox", checked: !off, title: "Bật / tắt tác dụng của mục này", "aria-label": "Bật mục {title}",
                    onchange: move |x| { let on = x.checked(); acts::apply(hand(), &format!("{title}: {}", if on { "bật" } else { "tắt" }), move |old| { let mut e = old.clone(); let was = e[Off] as u32; e[Off] = if on { was & !(1 << i) } else { was | 1 << i } as f32; e }) } }
                if plain != e { button { class: "tiny ghost", title: "Đưa mục này về ban đầu", onclick: move |_| acts::apply(hand(), &format!("Reset {title}"), move |old| { let mut e = old.clone(); blank(&mut e, id); e }), "Reset" } }
            },
            {children}
        }
    }
}

#[component]
fn Rows(list: Vec<(Dial, &'static str)>) -> Element {
    rsx! { for (d, name) in list { Row { key: "{name}", i: at(d), name } } }
}

/// Nút kéo màu trên ảnh.
#[component]
fn Grab(part: u8, #[props(default = "")] name: &'static str) -> Element {
    let on = *TOOL.read() == Tool::Pull(part);
    rsx! { button { class: if on { "pic on" } else { "pic" }, "aria-pressed": on, "aria-label": "Kéo {name} trên ảnh", title: "Kéo {name} trên ảnh: bấm nút, đặt chuột lên một chỗ trong ảnh rồi kéo lên / xuống. Bấm lại nút hoặc Esc để thôi", onclick: move |_| toggle(Tool::Pull(part)), Glyph { d: PULL } } }
}

/// Dãy chữ chọn một, như Lightroom.
#[component]
fn Seg(list: Vec<(usize, &'static str)>, now: usize, set: EventHandler<usize>, #[props(default = rsx! {})] children: Element) -> Element {
    rsx! { div { class: "seg3", role: "tablist", for (i, n) in list { button { key: "{n}", role: "tab", "aria-selected": now == i, class: if now == i { "on" }, onclick: move |_| set.call(i), "{n}" } } {children} } }
}

// ------------------------------------------------------------ Basic: phần đầu
const PROFILES: [&str; 7] = ["Màu (Color)", "Sống động (Vivid)", "Phong cảnh (Landscape)", "Chân dung (Portrait)", "Trung tính (Neutral)", "Phẳng (Flat)", "Đơn sắc (Monochrome)"];
const LIGHTS: [(&str, f32, f32); 6] = [("Như lúc chụp (As Shot)", 0.0, 0.0), ("Trời mây", 10.0, 2.0), ("Bóng râm", 18.0, 4.0), ("Đèn sợi đốt", -35.0, 0.0), ("Đèn huỳnh quang", -22.0, 12.0), ("Flash", 6.0, 0.0)];

#[component]
pub fn Treatment() -> Element {
    let e = seen();
    let (profile, cast) = (e[Profile] as usize, e[Dial::Cast] as usize);
    let luts = use_memo(|| { let _ = crate::preset::MINE.read().len(); ces_core::lut::names() })();
    rsx! {
        div { class: "seg3",
            span { class: "cap", "Treatment:" }
            for (n, bw) in [("Màu", false), ("Đen trắng", true)] {
                button { key: "{n}", class: if e.bw == bw { "on" }, "aria-pressed": e.bw == bw, onclick: move |_| acts::apply(hand(), n, move |old| Edit { bw, ..old.clone() }), "{n}" }
            }
        }
        div { class: "line2",
            label { r#for: "profile", "Profile" }
            select { id: "profile", onchange: |e| put("Profile", Profile, e.value().parse().unwrap_or(0.0)), for (i, n) in PROFILES.iter().enumerate() { option { key: "{i}", value: "{i}", selected: i == profile, "{n}" } }
                if !luts.is_empty() { optgroup { label: "Kèm preset đã nhập", for (i, n) in luts { option { key: "{i}", value: "{i}", selected: i as usize == profile, "{n}" } } } } }
        }
        if profile > 0 && profile != MONO { Row { i: at(ProfileAmount), name: "Amount" } }
        div { class: "line2",
            label { class: "cap", title: "Tự khớp cân bằng trắng, sáng tối, độ đậm và từng dải màu của ảnh về một đích đã đo sẵn. Không đổi thanh nào", "Auto màu" }
            button { class: if cast > 0 { "btn on" } else { "btn" }, "aria-pressed": cast > 0, "aria-label": "Auto màu", title: "Bật / tắt tự chỉnh màu và sáng theo đích màu cho ảnh này", onclick: move |_| put(if cast > 0 { "Auto màu: tắt" } else { "Auto màu: bật" }, Dial::Cast, if cast > 0 { 0.0 } else { 1.0 }), if cast > 0 { "Bật" } else { "Tắt" } }
            select { "aria-label": "Đích của Auto màu", title: "Đích của Auto màu", onchange: |e| put("Auto màu: đích", Dial::Cast, e.value().parse().unwrap_or(1.0)), for (i, n) in refine::goals().into_iter().enumerate() { option { key: "{n}", value: "{i + 1}", selected: cast == i + 1 || cast == 0 && i == 0, "{n}" } } }
        }
    }
}

#[component]
pub fn Balance() -> Element {
    let e = seen();
    let now = LIGHTS.iter().position(|l| (l.1, l.2) == (e.temp, e.tint));
    let on = *TOOL.read() == Tool::Pipette;
    rsx! {
        div { class: "line2",
            button { class: if on { "pic drop1 on" } else { "pic drop1" }, "aria-pressed": on, "aria-label": "Ống hút cân bằng trắng", title: "Ống hút cân bằng trắng (W): nhấp vào vùng lẽ ra trắng / xám", onclick: |_| toggle(Tool::Pipette), Glyph { d: DROP, full: true } }
            label { class: "cap", r#for: "wb", "WB:" }
            select { id: "wb", onchange: |x| match x.value().as_str() {
                    "auto" => tools::auto_wb(),
                    v => if let Some((n, temp, tint)) = v.parse::<usize>().ok().and_then(|i| LIGHTS.get(i)) { acts::pull(hand(), &format!("White Balance: {n}"), move |old| Edit { temp: *temp, tint: *tint, ..old.clone() }) }
                },
                option { value: "0", selected: now == Some(0), "{LIGHTS[0].0}" }
                option { value: "auto", "Auto" }
                option { value: "own", selected: now.is_none(), disabled: true, "Tuỳ chỉnh (Custom)" }
                for (i, l) in LIGHTS.iter().enumerate().skip(1) { option { key: "{i}", value: "{i}", selected: now == Some(i), "{l.0}" } }
            }
        }
    }
}

// ------------------------------------------------------------ Tone Curve
/// Đang chỉnh đường nào: 0..3 chung, đỏ, lục, lam; 4 đường tham số.
pub static LINE: GlobalSignal<usize> = Signal::global(|| 4);
/// Điểm đang kéo.
static POINT: GlobalSignal<Option<usize>> = Signal::global(|| None);

fn points(e: &Edit, c: usize) -> Vec<[f32; 2]> {
    if e.curves[c].is_empty() { vec![[0.0, 0.0], [255.0, 255.0]] } else { e.curves[c].clone() }
}

/// Chuột trên ô đường cong, (x, y) 0..1 tính từ góc trên trái.
pub fn curve_hand(what: &str, x: f32, y: f32) {
    let c = *LINE.peek();
    if c > 3 {
        return;
    }
    let (x, y) = ((x * 255.0).clamp(0.0, 255.0).round(), ((1.0 - y) * 255.0).clamp(0.0, 255.0).round());
    let mut e = seen();
    let mut p = points(&e, c);
    let near = p.iter().position(|q| (q[0] - x).abs() < 10.0 && (q[1] - y).abs() < 10.0);
    let ends = |i: usize, n: usize| i == 0 || i == n - 1;
    let done = match what {
        "down" => {
            let i = near.unwrap_or_else(|| { let i = p.partition_point(|q| q[0] < x); p.insert(i, [x, y]); i });
            *POINT.write() = Some(i);
            false
        }
        "move" | "up" => {
            let Some(i) = *POINT.peek() else { return };
            let (lo, hi) = (if i > 0 { p[i - 1][0] + 2.0 } else { 0.0 }, p.get(i + 1).map_or(255.0, |q| q[0] - 2.0));
            p[i] = [x.clamp(lo, hi.max(lo)), y];
            what == "up"
        }
        // nhấp đúp hay bấm phải vào một điểm: bỏ điểm; nhấp đúp chỗ trống: về đường thẳng
        "twice" | "right" => {
            match near {
                Some(i) if !ends(i, p.len()) => { p.remove(i); }
                None if what == "twice" => p.clear(),
                _ => return,
            }
            true
        }
        _ => return,
    };
    if straight(&p) && p.len() <= 2 {
        p.clear();
    }
    if done {
        *POINT.write() = None;
        *DRAFT.write() = None;
        acts::pull(hand(), "Tone Curve", move |old| { let mut e = old.clone(); e.curves[c] = p.clone(); e });
    } else {
        e.curves[c] = p;
        *DRAFT.write() = Some(e);
    }
}

/// Đang kéo một thanh bằng hình: (thanh, chỗ bắt đầu, số lúc bắt đầu, số đang tới).
static DIAL: GlobalSignal<Option<(Dial, f32, f32, f32)>> = Signal::global(|| None);
const SPLITS: [(Dial, f32, f32); 3] = [(Split1, 5.0, 45.0), (Split2, 30.0, 70.0), (Split3, 55.0, 95.0)];

fn drawn(what: &str, d: Dial, v: f32) {
    if what == "move" {
        let mut e = seen();
        e[d] = v;
        *DRAFT.write() = Some(e);
    } else {
        *DRAFT.write() = None;
        *DIAL.write() = None;
        put("Tone Curve", d, v);
    }
}

/// Ba tay nắm dưới đường cong: chỗ chia bốn vùng sáng tối. Nhấp đúp: về chỗ ban đầu.
pub fn split_hand(what: &str, h: &str, x: f32) {
    if what == "down" {
        let e = seen();
        let i = h.parse().unwrap_or_else(|_| (0..3).min_by(|a, b| (e[SPLITS[*a].0] - x * 100.0).abs().total_cmp(&(e[SPLITS[*b].0] - x * 100.0).abs())).unwrap_or(0));
        *DIAL.write() = Some((SPLITS[i].0, 0.0, 0.0, 0.0));
        return;
    }
    if what == "twice" { return acts::pull(hand(), "Tone Curve", |old| { let mut e = old.clone(); for (d, v) in [(Split1, 25.0), (Split2, 50.0), (Split3, 75.0)] { e[d] = v } e }) }
    let Some((d, ..)) = *DIAL.peek() else { return };
    if let Some((_, lo, hi)) = SPLITS.iter().find(|s| s.0 == d) { drawn(what, d, (x * 100.0).round().clamp(*lo, *hi)) }
}

/// Kéo dọc trong ô đường cong tham số: chỉnh vùng sáng tối dưới con trỏ.
pub fn zones_hand(what: &str, x: f32, y: f32) {
    if what == "down" {
        let e = seen();
        let d = [(Split1, CurveShadows), (Split2, CurveDarks), (Split3, CurveLights)].into_iter().find(|(s, _)| x * 100.0 < e[*s]).map_or(CurveHighlights, |t| t.1);
        *DIAL.write() = Some((d, y, e[d], e[d]));
        return;
    }
    let Some((d, from, was, _)) = *DIAL.peek() else { return };
    let v = (was + (from - y) * 250.0).round().clamp(-100.0, 100.0);
    if what == "up" && v == was { (*DIAL.write(), *DRAFT.write()) = (None, None); return }
    if matches!(what, "move" | "up") { drawn(what, d, v) }
}

#[component]
pub fn Curve() -> Element {
    let (line, e) = (*LINE.read(), seen());
    let table = if line == 4 { e.parametric().unwrap_or_else(|| monotone(&[])) } else { monotone(&points(&e, line)) };
    let path: String = (0..=64).map(|i| { let k = i * (table.len() - 1) / 64; format!("{}{:.1} {:.1}", if i == 0 { "M" } else { "L" }, i as f32 * 255.0 / 64.0, 255.0 - table[k] * 255.0) }).collect();
    let h = HIST.read();
    let back: String = if h.len() < 192 { String::new() } else {
        let v: Vec<f32> = (0..64).map(|i| match line { 1..=3 => h[(line - 1) * 64 + i], _ => (0..3).map(|k| h[k * 64 + i]).sum::<u32>() / 3 } as f32).collect();
        let top = { let mut s = v.clone(); s.sort_by(f32::total_cmp); s[61].max(1.0) };
        v.iter().enumerate().map(|(i, v)| format!("L{:.0} {:.0}", i as f32 * 255.0 / 63.0, 255.0 - 200.0 * (v / top).min(1.0).sqrt())).collect()
    };
    let colour = ["#ddd", "#ef5350", "#66bb6a", "#42a5f5", "#ddd"][line];
    rsx! {
        Part { id: "curve", title: "Tone Curve",
            Seg { list: vec![(4, "Parametric"), (0, "Point"), (1, "Đỏ"), (2, "Lục"), (3, "Lam")], now: line, set: |i| *LINE.write() = i, i { class: "push" } Grab { part: 3, name: "đường cong" } }
            div { class: "curvebox",
                svg { class: "curve live", "data-pad": if line < 4 { "curve" } else { "zones" }, view_box: "0 0 255 255", role: "img", "aria-label": "Đường cong sáng tối",
                    path { class: "back", d: "M0 255{back}L255 255Z" }
                    for k in 1..4 { path { key: "{k}", class: "grid", d: "M{k * 64} 0V255M0 {k * 64}H255" } }
                    path { d: "{path}", stroke: "{colour}", class: "way" }
                    if line < 4 { for (i, p) in points(&e, line).iter().enumerate() { circle { key: "{i}", cx: "{p[0]}", cy: "{255.0 - p[1]}", r: "5", stroke: "{colour}" } } }
                }
                if line == 4 {
                    div { class: "splits", "data-pad": "split", title: "Kéo ba tay nắm để đổi chỗ chia vùng, nhấp đúp để về ban đầu", style: "--a:{e[Split1]}%;--b:{e[Split2]}%;--c:{e[Split3]}%",
                        for (i, (d, ..)) in SPLITS.iter().enumerate() { b { key: "{i}", "data-h": "{i}", style: "left:{e[*d]}%" } } }
                }
            }
            if line == 4 {
                Rows { list: vec![(CurveHighlights, "Highlights"), (CurveLights, "Lights"), (CurveDarks, "Darks"), (CurveShadows, "Shadows")] }
            } else {
                p { class: "hint", "Nhấp để thêm điểm · kéo để chỉnh · nhấp đúp / chuột phải vào điểm để xoá · nhấp đúp ô trống: về đường thẳng" }
            }
        }
    }
}

// ------------------------------------------------------------ Color Mixer
/// Đang mở Hue, Saturation, Luminance hay cả ba (3).
pub static MIX: GlobalSignal<usize> = Signal::global(|| 0);
/// Trang của Color Mixer: 0 HSL, 1 theo từng màu, 2 B&W.
pub static MODE: GlobalSignal<usize> = Signal::global(|| 0);
const HSL: [&str; 3] = ["Hue", "Saturation", "Luminance"];

/// Đầu mỗi mục Hue, Saturation, Luminance: nút kéo trên ảnh, tên, Reset của riêng mục.
#[component]
fn MixHead(part: usize) -> Element {
    let name = HSL[part];
    rsx! {
        div { class: "mixhead", Grab { part: part as u8, name } span { class: "cap", "{name}" }
            button { class: "btn", title: "Đưa các thanh {name} về 0", onclick: move |_| acts::pull(hand(), &format!("Color Mixer: Reset {name}"), move |old| { let mut e = old.clone(); (0..8).for_each(|i| e.set([HUE, SAT, LUM][part] + i, 0.0)); e }), "Reset" } }
    }
}

#[component]
pub fn Mixer(busy: bool) -> Element {
    let (mode, which, mut chip) = (*MODE.read(), *MIX.read(), use_signal(|| 0usize));
    // ảnh vừa đổi sang đen trắng thì mở trang B&W, đổi lại thì về HSL
    let grey = use_memo(|| seen().grey());
    use_effect(move || { let g = grey(); if g != (*MODE.peek() == 2) { *MODE.write() = if g { 2 } else { 0 } } });
    let hue = |i: usize| COLOURS[i].0;
    rsx! {
        Part { id: "mixer", title: "Color Mixer",
            Seg { list: vec![(0, "HSL"), (1, "Color"), (2, "B&W")], now: mode, set: |i| { *MODE.write() = i; if matches!(*TOOL.peek(), Tool::Pull(0..=2)) { hold(Tool::None) } },
                i { class: "push" }
                if mode == 1 { Grab { part: 1, name: "màu" } }
                if mode == 2 { Grab { part: 2, name: "B&W" } }
                button { class: "btn", disabled: busy, title: "Tự cân cả ba mục Hue, Saturation, Luminance: kéo các kênh màu về màu tự nhiên và độ đậm vừa phải, không cần ảnh mẫu. Cân bằng trắng giữ nguyên", onclick: |_| acts::auto(2), "Auto" }
            }
            SkinPart {}
            Match { busy }
            h2 { "Chỉnh tay" }
            if mode == 2 {
                div { class: "mixhead", span { class: "cap", "B&W Mix" } button { class: "btn", title: "Tự đặt B&W Mix theo màu của ảnh", onclick: |_| tools::auto_grey(), "Auto" } }
                for i in 0..8 { Row { key: "g{i}", i: at(BwRed) + i, name: hue(i), groove: groove(2, i) } }
            } else if mode == 1 {
                div { class: "chips", role: "radiogroup", "aria-label": "Màu", for i in 0..8 { button { key: "{i}", class: if chip() == i { "on" }, role: "radio", "aria-checked": chip() == i, "aria-label": hue(i), title: hue(i), style: "background:hsl({COLOURS[i].1} 70% 50%)", onclick: move |_| chip.set(i) } } }
                for (k, n) in HSL.into_iter().enumerate() { Row { key: "c{k}{chip}", i: [HUE, SAT, LUM][k] + chip(), name: n, groove: groove(k, chip()) } }
            } else {
                Seg { list: vec![(0, "Hue"), (1, "Saturation"), (2, "Luminance"), (3, "Tất cả")], now: which, set: |i| { *MIX.write() = i; if i < 3 && matches!(*TOOL.peek(), Tool::Pull(0..=2)) { hold(Tool::Pull(i as u8)) } } }
                for part in if which == 3 { 0..3 } else { which..which + 1 } {
                    MixHead { key: "h{part}", part }
                    for i in 0..8 { Row { key: "{part}{i}", i: [HUE, SAT, LUM][part] + i, name: hue(i), groove: groove(part, i) } }
                }
            }
        }
    }
}

/// Da người trong Color Mixer: nút Auto trắng da; bật rồi thì có kiểu da và bốn thanh.
#[component]
fn SkinPart() -> Element {
    let e = seen();
    let (on, look, say) = (e.skin.amt > 0.0, e.skin.look as usize, skin_say());
    rsx! {
        h2 { "Da người" }
        div { class: "line2 skinline",
            button { class: if on { "smart on" } else { "smart" }, "aria-pressed": on, title: "AI tìm da của từng người, kéo màu da về đúng đường skin tone trên vectorscope, rồi chỉnh thành da trắng hồng. Màu xung quanh giữ nguyên. Chọn nhiều ảnh thì áp cho cả loạt, mỗi ảnh đo riêng. Bấm lần nữa để tắt", onclick: |_| auto_skin(), Spark {} "Auto trắng da" }
            if on { Seg { list: vec![(0, "Tự nhiên"), (1, "Beauty"), (2, "Trắng sáng")], now: look, set: |i| super::develop::skin_look(i as u8) } }
        }
        if on && !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
        if on { super::develop::SkinRows {} }
    }
}

/// Vectorscope: mỗi điểm là một màu có trong ảnh. desk.js vẽ từ chính khung hình đang hiện.
#[component]
pub fn Vectorscope(face: bool) -> Element {
    let s = SETTINGS.read().vector;
    use_effect(|| { let _ = SETTINGS.read().vector; super::js("requestAnimationFrame(cesScope)".into()) });
    rsx! {
        div { class: "scope",
            div {
                button { class: "text", "aria-expanded": !s.shut, title: "Màu có trong ảnh: hướng là sắc màu, càng xa tâm càng đậm. Vệt da nằm dọc đường nét đứt thì da đúng màu", onclick: move |_| tweak(|t| t.vector.shut = !s.shut), if s.shut { "▸ Vectorscope" } else { "▾ Vectorscope" } }
                if !s.shut {
                    button { class: if s.near { "tiny on" } else { "tiny" }, "aria-pressed": s.near, title: "Phóng gấp đôi phần giữa để xem màu nhạt", onclick: move |_| tweak(|t| t.vector.near = !s.near), "2×" }
                    button { class: "tiny", title: "Đổi cỡ: nhỏ hoặc to", "aria-label": "Đổi cỡ Vectorscope", onclick: move |_| tweak(|t| t.vector.big = !s.big), "⤢" }
                }
                button { class: "tiny", title: "Ẩn Vectorscope. Hiện lại: chuột phải vào histogram, hoặc menu View", "aria-label": "Ẩn Vectorscope", onclick: move |_| tweak(|t| if face { t.vector.face = false } else { t.vector.show = false }), "×" }
            }
            if !s.shut { canvas { id: "scope", class: if s.big { "big" }, "data-near": s.near, role: "img", "aria-label": "Vectorscope" } }
        }
    }
}

/// Khớp màu theo ảnh mẫu.
#[component]
fn Match(busy: bool) -> Element {
    let c = SETTINGS.read().tone.clone();
    let list = tones::LIST.read().clone();
    let mut naming = use_signal(|| None::<Vec<std::path::PathBuf>>);
    let mut name = use_signal(String::new);
    let new = move |how: String| { spawn(async move {
        let d = rfd::AsyncFileDialog::new();
        let files: Vec<std::path::PathBuf> = match how.as_str() {
            "files" => d.set_title("Chọn các ảnh mẫu có màu bạn ưng ý").add_filter("Ảnh", &["jpg", "jpeg", "png", "tif", "tiff", "webp"]).pick_files().await.into_iter().flatten().map(|f| f.path().into()).collect(),
            "folder" => { let Some(f) = d.set_title("Chọn thư mục ảnh mẫu").pick_folder().await else { return }; let mut v: Vec<_> = std::fs::read_dir(f.path()).into_iter().flatten().flatten().map(|f| f.path()).filter(|p| p.extension().is_some_and(|e| matches!(e.to_string_lossy().to_lowercase().as_str(), "jpg" | "jpeg" | "png" | "tif" | "tiff" | "webp"))).collect(); v.sort(); v }
            _ => vec![],
        };
        if how != "picked" && files.is_empty() { return }
        name.set(String::new());
        naming.set(Some(files));
    }); };
    let n = naming.read().as_ref().map_or(0, |f| if f.is_empty() { targets().len() } else { f.len() });
    rsx! {
        h2 { "Khớp màu theo ảnh mẫu" }
        div { class: "line2",
            label { class: "cap", "Hồ sơ:" }
            select { "aria-label": "Hồ sơ màu", title: "Hồ sơ màu: đo từ bộ ảnh mẫu bạn thấy ưng ý", onchange: |e| tweak(|s| s.tone.key = e.value()), for (k, n) in list { option { key: "{k}", value: "{k}", selected: k == c.key, if k == tones::OURS { "★ {n}" } else { "{n}" } } } }
            select { class: "tiny", id: "tone-new", "aria-label": "Hồ sơ màu: tạo, xoá", title: "Tạo hồ sơ màu mới từ ảnh mẫu, hoặc xoá", onchange: { let key = c.key.clone(); move |e| { let v = e.value(); super::js("$('#tone-new').value = ''; $('#tone-new').blur()".into()); if v == "del" { tones::remove(&key); tweak(|s| s.tone.key = tones::OURS.into()) } else if !v.is_empty() { new(v) } } },
                option { value: "", selected: true, "＋" }
                option { value: "files", "Tạo từ các file ảnh..." }
                option { value: "folder", "Tạo từ một thư mục..." }
                option { value: "picked", "Tạo từ các ảnh đang chọn" }
                if c.key != tones::OURS { option { value: "del", "Xoá hồ sơ đang chọn" } }
            }
            button { class: "btn", disabled: busy || !(c.wb || c.hsl || c.light), title: "Tự chỉnh Temp, Tint và Color Mixer cho giống hồ sơ màu, mỗi ảnh tính riêng", onclick: |_| tones::fit(targets(), ""), "Khớp màu" }
        }
        if naming.read().is_some() {
            div { class: "line2",
                input { r#type: "text", placeholder: "Tên hồ sơ, {n} ảnh mẫu", value: "{name}", "aria-label": "Tên hồ sơ màu mới", onmounted: |e| async move { let _ = e.set_focus(true).await; }, oninput: move |e| name.set(e.value()) }
                button { disabled: busy || name.read().trim().is_empty(), onclick: move |_| if let Some(f) = naming.take() { tones::build(name.peek().clone(), f) }, "Tạo" }
            }
        }
        div { class: "line2 opts",
            for (k, t, on) in [(0u8, "WB", c.wb), (1, "HSL", c.hsl), (2, "Sáng", c.light)] { label { key: "{k}", title: ["Khớp Temp, Tint theo các vùng gần trung tính", "Khớp Hue, Saturation, Luminance của tám kênh màu", "Khớp cả độ sáng trung bình (Exposure)"][k as usize], input { r#type: "checkbox", checked: on, onchange: move |e| tweak(|s| *match k { 0 => &mut s.tone.wb, 1 => &mut s.tone.hsl, _ => &mut s.tone.light } = e.checked()) } "{t}" } }
            i { class: "push" }
            label { title: "Mức khớp: 100 % là giống hồ sơ nhất có thể", "Mức:" input { r#type: "number", min: 20, max: 100, step: 5, value: "{c.force}", "aria-label": "Mức khớp", onchange: |e| tweak(|s| s.tone.force = e.value().trim().parse::<f32>().unwrap_or(85.0).clamp(20.0, 100.0)) } "%" }
        }
    }
}

// ------------------------------------------------------------ Color Grading
/// Đang xem cả ba vùng (4) hay một vùng: 0 Shadows, 1 Midtones, 2 Highlights, 3 Global.
static ZONE: GlobalSignal<usize> = Signal::global(|| 4);
const ZONES: [&str; 4] = ["Shadows", "Midtones", "Highlights", "Global"];
const RING: &str = "linear-gradient(90deg,lch(65% 55 0),lch(65% 55 60),lch(65% 55 120),lch(65% 55 180),lch(65% 55 240),lch(65% 55 300),lch(65% 55 360))";

/// Chuột trên vòng màu. pad: "wheel0" tới "wheel3", số là vùng.
pub fn wheel_hand(pad: &str, what: &str, x: f32, y: f32) {
    let i = at(ShadowHue) + pad[5..].parse::<usize>().unwrap_or(0).min(3) * 3;
    let (dx, dy) = (x * 2.0 - 1.0, y * 2.0 - 1.0);
    let (hue, sat) = (dy.atan2(dx).to_degrees().rem_euclid(360.0).round(), (dx.hypot(dy).min(1.0) * 100.0).round());
    let put = move |old: &Edit| { let mut e = old.clone(); e.set(i, hue); e.set(i + 1, sat); e };
    match what {
        "down" | "move" => { let e = put(&seen()); *DRAFT.write() = Some(e) }
        "up" => { *DRAFT.write() = None; acts::pull(hand(), "Color Grading", put) }
        "twice" => { *DRAFT.write() = None; acts::pull(hand(), "Color Grading", move |old| { let mut e = old.clone(); e.set(i + 1, 0.0); e }) }
        _ => {}
    }
}

#[component]
fn Wheel(zone: usize, #[props(default)] small: bool) -> Element {
    let (i, e) = (at(ShadowHue) + zone * 3, seen());
    let ((sin, cos), r) = (e.get(i).to_radians().sin_cos(), e.get(i + 1) / 2.0);
    rsx! { div { class: if small { "wheel three" } else { "wheel" }, "data-pad": "wheel{zone}", role: "img", "aria-label": "Vòng màu {ZONES[zone]}", title: "Kéo ra xa tâm để đậm hơn, nhấp đúp để bỏ màu", i { style: "left:{50.0 + r * cos}%;top:{50.0 + r * sin}%;background:lch(65% {e.get(i + 1) * 0.6} {e.get(i)})" } } }
}

#[component]
pub fn Grading() -> Element {
    let zone = *ZONE.read();
    let i = at(ShadowHue) + zone.min(3) * 3;
    rsx! {
        Part { id: "grading", title: "Color Grading",
            Seg { list: vec![(4, "3 vùng"), (0, "Shadows"), (1, "Midtones"), (2, "Highlights"), (3, "Global")], now: zone, set: |i| *ZONE.write() = i }
            if zone == 4 {
                div { class: "wheels", for z in [1usize, 0, 2] { div { key: "{z}", class: "z{z}", span { class: "cap", "{ZONES[z]}" } Wheel { zone: z, small: true } div { title: "Luminance", Row { i: at(ShadowHue) + z * 3 + 2, name: "" } } } } }
            } else {
                Wheel { zone }
                Row { i, name: "Hue", groove: RING }
                Row { i: i + 1, name: "Saturation" }
                Row { i: i + 2, name: "Luminance" }
            }
            Rows { list: vec![(Blending, "Blending"), (Dial::Balance, "Balance")] }
        }
    }
}

// ------------------------------------------------------------ các mục chỉ có thanh
#[component]
pub fn Detail() -> Element {
    rsx! {
        Part { id: "detail", title: "Detail",
            h2 { "Sharpening" }
            Rows { list: vec![(Sharp, "Amount"), (SharpRadius, "Radius"), (SharpDetail, "Detail"), (SharpMask, "Masking")] }
            h2 { "Smart Denoise" }
            SmartBox { brief: false }
            h2 { class: "with", "Noise Reduction (thủ công)" button { class: "btn", title: "Đo mức nhiễu của ảnh (ở 100 %) và tự đặt Nhiễu hạt, Nhiễu màu", onclick: |_| tools::auto_noise(), "Auto" } }
            div { title: "Nhiễu hạt (luminance): hạt lấm tấm sáng tối. Ngưỡng tự theo mức nhiễu đo được của ảnh, vùng tối được khử mạnh hơn vùng sáng", Row { i: at(NrLight), name: "Nhiễu hạt" } }
            div { title: "Cao: giữ chi tiết nhỏ (tóc, vải). Thấp: mịn hơn", Row { i: at(NrLightDetail), name: "Detail" } }
            div { title: "Cao: giữ tương phản cục bộ, tránh da bị bết", Row { i: at(NrLightContrast), name: "Contrast" } }
            div { class: "gap2" }
            div { title: "Nhiễu màu (chroma): đốm, vệt màu xanh đỏ lốm đốm, nhất là ở vùng tối", Row { i: at(NrColour), name: "Nhiễu màu" } }
            div { title: "Cao: giữ viền màu nhỏ sắc nét. Thấp: khử sạch hơn", Row { i: at(NrColourDetail), name: "Detail" } }
            div { title: "Cao: khử thêm các mảng màu loang lớn", Row { i: at(NrColourSmooth), name: "Smoothness" } }
        }
    }
}

/// Smart Denoise: nút bật tắt và ba thanh, dùng chung cho Develop và Quick Develop.
#[component]
pub fn SmartBox(brief: bool) -> Element {
    let (e, ids) = (seen(), targets());
    let on = e[Clean] > 0.0;
    let say = current().map(|p| refine::describe(&p)).unwrap_or_default();
    let press = move |_| {
        let ids = targets();
        // đang bật mà ảnh đã bị dừng hay lỗi: bấm là chạy lại
        if on && current().is_some_and(|p| refine::SKIP.peek().contains_key(&p.id)) { return refine::retry(&ids) }
        let was = seen()[Clean];
        if on { tweak(|s| s.clean_level = was) } // lần sau bấm nút là dùng lại mức này
        let to = if on { 0.0 } else { let l = SETTINGS.peek().clean_level; if l > 0.0 { l } else { 80.0 } };
        acts::apply(ids.clone(), if on { "Tắt Smart Denoise" } else { "Smart Denoise" }, move |old| { let mut e = old.clone(); e[Clean] = to; e });
        refine::retry(&ids);
    };
    rsx! {
        div { class: if ids.is_empty() { "smart off" } else { "smart" },
            button { class: if on { "smart on" } else { "smart" }, "aria-pressed": on, title: "Một nút làm hai việc: AI khử nhiễu rồi bù nét lại, dùng được cho JPG. Chạy nền, mỗi ảnh được đo riêng: ảnh sạch để nguyên, nhiễu nhẹ khử nhẹ, ISO cao bị bết thì AI dựng lại. Chọn nhiều ảnh thì áp cho cả loạt. Bấm lần nữa để tắt", onclick: press, "Smart Denoise" if ids.len() > 1 { " · {ids.len()} ảnh" } }
            if !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
            if on || !brief {
            div { title: "Hoà ảnh gốc với bản đã khử nhiễu: 0 là ảnh gốc, 100 là khử hết", Row { i: at(Clean), name: "Mức khử" } }
            div { class: if !on { "faint" }, title: "Độ gọn của cạnh sau khi khử nhiễu. 50: đúng như AI dựng lại; thấp: mềm như ảnh gốc; cao: sắc hơn", Row { i: at(CleanSharp), name: "Phục hồi nét" } }
            div { class: if !on { "faint" }, title: "Trả lại hạt mịn của ảnh gốc cho da, vải khỏi bệt như sáp. 0: nhẵn hết, 35: tự nhiên, cao: có chất phim", Row { i: at(CleanTex), name: "Vân mịn" } }
            }
            FlickBox { brief }
        }
    }
}

/// Smart Deflicker: ô bật tắt, hai thanh, và các lệnh cho cả loạt.
#[component]
fn FlickBox(brief: bool) -> Element {
    let (e, p) = (seen(), current());
    let on = e[Flick] > 0.0 || e[Even] > 0.0;
    let say = p.as_ref().map(flick::describe).unwrap_or_default();
    let set = |d: Dial, name: &'static str| move |(v, last): (f32, bool)| {
        if !last {
            let mut n = seen();
            n[d] = v;
            *DRAFT.write() = Some(n);
            return;
        }
        *DRAFT.write() = None;
        let ids = targets();
        acts::apply(ids.clone(), &format!("{}: {name}", flick::NAME), move |old| { let mut e = old.clone(); e[d] = v; e });
        if d == Flick && v > 0.0 { flick::deeper(ids) }
    };
    let burst = flick::burst();
    let (some, auto) = (PHOTOS.read().iter().filter(|p| flick::flagged(p)).count(), !SETTINGS.read().no_flick);
    let run = move |e: FormEvent| {
        match e.value().as_str() {
            "burst" => flick::remove_all(flick::burst()),
            "scan" => flick::scan(),
            "all" => flick::remove_all(PHOTOS.peek().iter().filter(|p| flick::flagged(p)).map(|p| p.id).collect()),
            "auto" => tweak(|s| s.no_flick = !s.no_flick),
            _ => {}
        }
        js("document.querySelectorAll('.flick select').forEach(s => s.value = '')".into());
    };
    rsx! {
        div { class: "flick",
            div { class: "line2",
                label { class: "check", title: "Làm đều ánh sáng đèn sân, trước khi khử nhiễu. Khử nháy: đưa cả loạt chụp về một độ sáng, một màu, san phẳng sọc đèn LED; app tự dò, ảnh không nháy thì bỏ qua. Đều sáng: trong từng ảnh, chỗ tối được nâng lên, chỗ chói dịu xuống",
                    input { r#type: "checkbox", checked: on, onchange: |e| { let on = e.checked(); acts::apply(targets(), &if on { flick::NAME.to_string() } else { format!("Tắt {}", flick::NAME) }, move |old| { let mut e = old.clone(); (e[Flick], e[Even]) = if on { (100.0, flick::EVEN) } else { (0.0, 0.0) }; e }) } }
                    "Smart Deflicker"
                }
                select { title: "Khử cả loạt, dò cả thư mục, tự dò khi mở ảnh", "aria-label": "Lệnh khác của Smart Deflicker", onchange: run,
                    option { value: "", selected: true, "▾" }
                    option { value: "burst", disabled: burst.len() < 2, "Khử nháy cả loạt chụp này ({burst.len()} ảnh)" }
                    option { value: "scan", "Dò mọi ảnh trong thư mục" }
                    option { value: "all", disabled: some == 0, "Khử mọi ảnh đã dò thấy nháy ({some} ảnh)" }
                    option { value: "auto", if auto { "✓ Tự dò khi mở ảnh" } else { "Tự dò khi mở ảnh (đang tắt)" } }
                }
            }
            if !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
            if on || !brief {
                div { title: "100: đúng mức đo được, thấp hơn: giữ lại một phần, cao hơn: bù mạnh tay. Kéo thanh ở ảnh chưa thấy nháy: app dò lại kỹ hơn", Slide { name: "Khử nháy", v: e[Flick], max: 200.0, on: set(Flick, "Khử nháy") } }
                div { title: "Cân ánh sáng trong từng ảnh: sân bên sáng bên tối, bên xanh bên vàng thì về gần nhau. So cỏ với cỏ, tường với tường, áo với áo. Nền trời đêm giữ nguyên", Slide { name: "Đều sáng", v: e[Even], max: 100.0, on: set(Even, "Đều sáng") } }
            }
        }
    }
}

#[component]
fn Tick(d: Dial, name: &'static str, title: &'static str) -> Element {
    rsx! { label { class: "check", title, input { r#type: "checkbox", checked: seen()[d] != 0.0, onchange: move |e| put(name, d, e.checked() as u8 as f32) } "{name}" } }
}

#[component]
pub fn LensPart() -> Element {
    let mut page = use_signal(|| 0usize);
    rsx! {
        Part { id: "lens", title: "Lens Corrections",
            Seg { list: vec![(0, "Profile"), (1, "Manual")], now: page(), set: move |i| page.set(i) }
            if page() == 0 {
                Tick { d: FixCa, name: "Remove Chromatic Aberration (khử viền sắc sai)", title: "Viền xanh, đỏ ở rìa ảnh do ống kính" }
                label { class: "check off", title: "File JPG không kèm dữ liệu méo, tối góc của ống kính. Dùng tab Manual để chỉnh tay", input { r#type: "checkbox", disabled: true } "Enable Profile Corrections" }
                p { class: "hint", "Ảnh JPG đã được máy ảnh sửa ống kính một phần; méo hình, tối góc còn lại: chỉnh ở tab Manual." }
            } else {
                h2 { "Distortion" }
                Row { i: at(Distort), name: "Amount" }
                Tick { d: Constrain, name: "Constrain Crop", title: "Phóng ảnh vừa đủ để mép không hở" }
                h2 { "Defringe" }
                Row { i: at(FringePurple), name: "Purple", groove: "linear-gradient(90deg,#333,#a040ff)" }
                Row { i: at(FringeGreen), name: "Green", groove: "linear-gradient(90deg,#333,#40c040)" }
                h2 { "Vignetting" }
                Rows { list: vec![(LensVig, "Amount"), (LensVigMid, "Midpoint")] }
            }
        }
    }
}

#[component]
pub fn TransformPart() -> Element {
    const ORDER: [(Up, &str, &str); 6] = [(Up::Off, "Off", "Không dựng thẳng"), (Up::Auto, "Auto", "Cân bằng, sửa vừa phải"), (Up::Guided, "Guided", "Tự kẻ các đường phải thẳng"), (Up::Level, "Level", "Chỉ xoay cho ngang"), (Up::Vertical, "Vertical", "Dựng đường dọc"), (Up::Full, "Full", "Dựng cả dọc lẫn ngang")];
    let now = UPS[(seen()[Upright] as usize).min(UPS.len() - 1)];
    let lines = *TOOL.read() == Tool::Lines;
    rsx! {
        Part { id: "transform", title: "Transform",
            h2 { "Upright" }
            div { class: "seg3",
                for (u, n, t) in ORDER {
                    button { key: "{n}", class: if now == u { "on" }, "aria-pressed": now == u, title: t, onclick: move |_| if lines && u == Up::Guided { hold(Tool::None) } else { tools::upright(u, false) }, "{n}" }
                }
            }
            if lines { p { class: "hint", role: "status", "Kẻ trên ảnh 2 tới 4 đường, rồi Enter hoặc bấm Guided lần nữa." } }
            Tick { d: Constrain, name: "Constrain Crop", title: "Phóng ảnh vừa đủ để mép không hở" }
            h2 { "Transform" }
            Rows { list: vec![(Vertical, "Vertical"), (Horizontal, "Horizontal"), (Rotate, "Rotate"), (Aspect, "Aspect"), (Scale, "Scale"), (ShiftX, "X Offset"), (ShiftY, "Y Offset")] }
        }
    }
}

#[component]
pub fn Effects() -> Element {
    let style = seen()[VigStyle] as usize;
    rsx! {
        Part { id: "effects", title: "Effects",
            h2 { "Post-Crop Vignetting" }
            div { class: "line2", label { class: "cap", r#for: "vig", "Style" }
                select { id: "vig", onchange: |e| put("Vignette", VigStyle, e.value().parse().unwrap_or(0.0)), for (i, n) in [(0usize, "Highlight Priority"), (2, "Color Priority"), (1, "Paint Overlay")] { option { key: "{i}", value: "{i}", selected: i == style, "{n}" } } }
            }
            Row { i: at(Vig), name: "Amount", groove: "linear-gradient(90deg,#111,#eee)" }
            Rows { list: vec![(VigMid, "Midpoint"), (VigRound, "Roundness"), (VigFeather, "Feather"), (VigKeep, "Highlights")] }
            h2 { "Grain" }
            Rows { list: vec![(Grain, "Amount"), (GrainSize, "Size"), (GrainRough, "Roughness")] }
        }
    }
}

#[component]
pub fn Calibration() -> Element {
    rsx! {
        Part { id: "calibration", title: "Calibration",
            p { class: "hint", "Process: phiên bản hiện tại" }
            h2 { "Shadows" }
            Row { i: at(CalTint), name: "Tint", groove: TINT }
            for (n, h, s, c) in [("Red Primary", CalRedHue, CalRedSat, "#e53935"), ("Green Primary", CalGreenHue, CalGreenSat, "#43a047"), ("Blue Primary", CalBlueHue, CalBlueSat, "#1e88e5")] {
                h2 { key: "{n}", "{n}" }
                Row { i: at(h), name: "Hue", groove: "linear-gradient(90deg,#f33,#ff3,#3f3,#3ff,#33f,#f3f,#f33)" }
                Row { i: at(s), name: "Saturation", groove: "linear-gradient(90deg,#777,{c})" }
            }
        }
    }
}
