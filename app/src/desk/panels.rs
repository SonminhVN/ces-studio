//! Các mục ở cột phải của Develop, cùng thứ tự với bản 1.x: Tone Curve, Color Mixer, Color Grading, Detail, Lens Corrections, Transform, Effects,
//! Calibration. Mục nào cũng có công tắc tắt tạm và nút Reset.
use super::{develop::{Row, Slide}, js, tools::{self, hold, toggle}, Panel};
use crate::{acts, dials::*, flick, model::*, refine, settings::{tweak, SETTINGS}, tones};
use ces_core::{lens::{Up, UPS}, more::{at, monotone, straight, Dial::{self, *}, MONO, SWITCHES}, photo::{Edit, HUE, LUM, SAT}};
use dioxus::prelude::*;

/// Đổi một thiết lập không phải thanh kéo: ô tick, ô chọn.
fn put(name: &str, d: Dial, v: f32) {
    acts::pull(targets(), name, move |old| { let mut e = old.clone(); e[d] = v; e });
}

/// Mục có công tắc và Reset. extra: nút riêng của mục.
#[component]
fn Part(id: &'static str, title: &'static str, #[props(default = rsx! {})] extra: Element, children: Element) -> Element {
    let i = SWITCHES.iter().position(|s| s.0 == id).unwrap();
    let (e, plain) = (seen(), Edit::default());
    let mut reset = e.clone();
    reset.take(&plain, SWITCHES[i].1);
    let (off, changed) = (e[Off] as u32 >> i & 1 == 1, reset != e);
    rsx! {
        Panel { id, title,
            extra: rsx! {
                {extra}
                if changed || off {
                    button { class: "tiny", title: "Đưa mục này về ban đầu", onclick: move |_| acts::apply(targets(), &format!("Reset {title}"), move |old| { let mut e = old.clone(); e.take(&Edit::default(), SWITCHES[i].1); e[Off] = (e[Off] as u32 & !(1 << i)) as f32; e }), "Reset" }
                    input { r#type: "checkbox", checked: !off, title: "Tắt tạm để so trước và sau", "aria-label": "Bật mục {title}",
                        onchange: move |x| { let on = x.checked(); acts::apply(targets(), &format!("{} {title}", if on { "Bật" } else { "Tắt" }), move |old| { let mut e = old.clone(); let was = e[Off] as u32; e[Off] = if on { was & !(1 << i) } else { was | 1 << i } as f32; e }) } }
                }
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
fn Grab(part: u8) -> Element {
    let on = *TOOL.read() == Tool::Pull(part);
    rsx! { button { class: if on { "tiny on" } else { "tiny" }, "aria-pressed": on, title: "Kéo lên, xuống ngay trên ảnh để chỉnh", onclick: move |_| toggle(Tool::Pull(part)), "Kéo trên ảnh" } }
}

// ------------------------------------------------------------ Basic: phần đầu
const PROFILES: [&str; 7] = ["Màu (Color)", "Sống động (Vivid)", "Phong cảnh (Landscape)", "Chân dung (Portrait)", "Trung tính (Neutral)", "Phẳng (Flat)", "Đơn sắc (Monochrome)"];
const LIGHTS: [(&str, f32, f32); 6] = [("Như lúc chụp", 0.0, 0.0), ("Trời mây", 10.0, 2.0), ("Bóng râm", 18.0, 4.0), ("Đèn dây tóc", -35.0, 0.0), ("Đèn huỳnh quang", -22.0, 12.0), ("Đèn flash", 6.0, 0.0)];

#[component]
pub fn Treatment() -> Element {
    let e = seen();
    let profile = e[Profile] as usize;
    let luts = use_memo(|| { let _ = crate::preset::MINE.read().len(); ces_core::lut::names() })();
    rsx! {
        div { class: "tabs3",
            for (n, bw) in [("Màu", false), ("Đen trắng", true)] {
                button { key: "{n}", class: if e.bw == bw { "on" }, onclick: move |_| acts::apply(targets(), n, move |old| Edit { bw, ..old.clone() }), "{n}" }
            }
        }
        div { class: "line2",
            label { r#for: "profile", "Profile" }
            select { id: "profile", onchange: |e| put("Profile", Profile, e.value().parse().unwrap_or(0.0)), for (i, n) in PROFILES.iter().enumerate() { option { key: "{i}", value: "{i}", selected: i == profile, "{n}" } }
                if !luts.is_empty() { optgroup { label: "Kèm preset đã nhập", for (i, n) in luts { option { key: "{i}", value: "{i}", selected: i as usize == profile, "{n}" } } } } }
        }
        if profile > 0 && profile != MONO { Row { i: at(ProfileAmount), name: "Amount" } }
    }
}

#[component]
pub fn Balance() -> Element {
    let e = seen();
    let now = LIGHTS.iter().position(|l| (l.1, l.2) == (e.temp, e.tint));
    let on = *TOOL.read() == Tool::Pipette;
    rsx! {
        div { class: "line2",
            label { r#for: "wb", "Ánh sáng" }
            select { id: "wb", onchange: |x| match x.value().as_str() {
                    "auto" => tools::auto_wb(),
                    v => if let Some((n, temp, tint)) = v.parse::<usize>().ok().and_then(|i| LIGHTS.get(i)) { acts::pull(targets(), &format!("White Balance: {n}"), move |old| Edit { temp: *temp, tint: *tint, ..old.clone() }) }
                },
                for (i, l) in LIGHTS.iter().enumerate() { option { key: "{i}", value: "{i}", selected: now == Some(i), "{l.0}" } }
                option { value: "auto", "Tự cân (Ctrl+Shift+U)" }
                option { value: "own", selected: now.is_none(), disabled: true, "Tự đặt" }
            }
            button { class: if on { "tiny on" } else { "tiny" }, "aria-pressed": on, title: "Bấm vào chỗ đáng lẽ màu xám, trắng trên ảnh (W)", onclick: |_| toggle(Tool::Pipette), "Ống hút" }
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
        acts::pull(targets(), "Tone Curve", move |old| { let mut e = old.clone(); e.curves[c] = p.clone(); e });
    } else {
        e.curves[c] = p;
        *DRAFT.write() = Some(e);
    }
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
        Part { id: "curve", title: "Tone Curve", extra: rsx! { if line == 4 { Grab { part: 3 } } },
            div { class: "tabs3",
                for (i, n) in [(4, "Vùng"), (0, "RGB"), (1, "Đỏ"), (2, "Lục"), (3, "Lam")] {
                    button { key: "{i}", class: if line == i { "on" }, title: if i == 4 { "Kéo theo bốn vùng sáng tối" } else { "Bấm để thêm điểm, kéo để chỉnh, nhấp đúp vào điểm để bỏ" }, onclick: move |_| *LINE.write() = i, "{n}" }
                }
            }
            svg { class: if line == 4 { "curve" } else { "curve live" }, "data-pad": if line < 4 { "curve" }, view_box: "0 0 255 255", role: "img", "aria-label": "Đường cong sáng tối",
                path { class: "back", d: "M0 255{back}L255 255Z" }
                for k in 1..4 { path { key: "{k}", class: "grid", d: "M{k * 64} 0V255M0 {k * 64}H255" } }
                path { d: "{path}", stroke: "{colour}", class: "way" }
                if line == 4 {
                    for d in [Split1, Split2, Split3] { path { key: "{d:?}", class: "split", d: "M{e[d] * 2.55} 255v-10" } }
                } else {
                    for (i, p) in points(&e, line).iter().enumerate() { circle { key: "{i}", cx: "{p[0]}", cy: "{255.0 - p[1]}", r: "5", stroke: "{colour}" } }
                }
            }
            if line == 4 {
                Rows { list: vec![(CurveHighlights, "Highlights"), (CurveLights, "Lights"), (CurveDarks, "Darks"), (CurveShadows, "Shadows")] }
                h2 { "Mốc chia vùng" }
                Rows { list: vec![(Split1, "Tối"), (Split2, "Giữa"), (Split3, "Sáng")] }
            }
        }
    }
}

// ------------------------------------------------------------ Color Mixer
/// Đang mở Hue, Saturation hay Luminance.
pub static MIX: GlobalSignal<usize> = Signal::global(|| 0);

#[component]
pub fn Mixer(busy: bool) -> Element {
    let (grey, which) = (seen().grey(), *MIX.read());
    let name = if grey { "B&W Mix" } else { "Color Mixer" };
    rsx! {
        Part { id: "mixer", title: name, extra: rsx! {
                Grab { part: which as u8 }
                button { class: "tiny", disabled: busy, title: "Tự cân các màu của ảnh này", onclick: move |_| if grey { tools::auto_grey() } else { acts::auto(2) }, "Auto" }
            },
            if grey {
                for (i, (name, _)) in COLOURS.into_iter().enumerate() { Row { key: "g{i}", i: at(BwRed) + i, name, groove: groove(2, i) } }
            } else {
                div { class: "tabs3",
                    for (i, n) in ["Hue", "Saturation", "Luminance"].into_iter().enumerate() {
                        button { key: "{n}", class: if which == i { "on" }, onclick: move |_| { *MIX.write() = i; if matches!(*TOOL.peek(), Tool::Pull(0..=2)) { hold(Tool::Pull(i as u8)) } }, "{n}" }
                    }
                }
                for (i, (name, _)) in COLOURS.into_iter().enumerate() {
                    Row { key: "{which}{i}", i: [HUE, SAT, LUM][which] + i, name, groove: groove(which, i) }
                }
                Match { busy }
            }
        }
    }
}

/// Vectorscope: mỗi điểm là một màu có trong ảnh. desk.js vẽ từ chính khung hình đang hiện.
#[component]
pub fn Vectorscope() -> Element {
    let s = SETTINGS.read().vector;
    use_effect(|| { let _ = SETTINGS.read().vector; super::js("requestAnimationFrame(cesScope)".into()) });
    if !s.show { return rsx! {} }
    rsx! {
        div { class: "scope",
            div {
                button { class: "text", "aria-expanded": s.open, title: "Màu có trong ảnh: hướng là sắc màu, càng xa tâm càng đậm. Vệt da nằm dọc đường nét đứt thì da đúng màu", onclick: move |_| tweak(|t| t.vector.open = !s.open), if s.open { "▾ Vectorscope" } else { "▸ Vectorscope" } }
                if s.open {
                    button { class: if s.near { "tiny on" } else { "tiny" }, "aria-pressed": s.near, title: "Phóng gấp đôi phần giữa để xem màu nhạt", onclick: move |_| tweak(|t| t.vector.near = !s.near), "2×" }
                    button { class: "tiny", title: "Đổi cỡ: nhỏ hoặc to", "aria-label": "Đổi cỡ Vectorscope", onclick: move |_| tweak(|t| t.vector.big = !s.big), "⤢" }
                }
            }
            if s.open { canvas { id: "scope", class: if s.big { "big" }, "data-near": s.near, role: "img", "aria-label": "Vectorscope" } }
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
        div { class: "sub", "Khớp màu theo ảnh mẫu" }
        div { class: "line2",
            select { "aria-label": "Hồ sơ màu", title: "Hồ sơ màu: đo từ bộ ảnh mẫu bạn thấy ưng ý", onchange: |e| tweak(|s| s.tone.key = e.value()), for (k, n) in list { option { key: "{k}", value: "{k}", selected: k == c.key, if k == tones::OURS { "★ {n}" } else { "{n}" } } } }
            select { class: "tiny", id: "tone-new", "aria-label": "Hồ sơ màu: tạo, xoá", title: "Tạo hồ sơ màu mới từ ảnh mẫu, hoặc xoá", onchange: { let key = c.key.clone(); move |e| { let v = e.value(); super::js("$('#tone-new').value = ''; $('#tone-new').blur()".into()); if v == "del" { tones::remove(&key); tweak(|s| s.tone.key = tones::OURS.into()) } else if !v.is_empty() { new(v) } } },
                option { value: "", selected: true, "＋" }
                option { value: "files", "Tạo từ các file ảnh..." }
                option { value: "folder", "Tạo từ một thư mục..." }
                option { value: "picked", "Tạo từ các ảnh đang chọn" }
                if c.key != tones::OURS { option { value: "del", "Xoá hồ sơ đang chọn" } }
            }
        }
        if naming.read().is_some() {
            div { class: "line2",
                input { r#type: "text", placeholder: "Tên hồ sơ, {n} ảnh mẫu", value: "{name}", "aria-label": "Tên hồ sơ màu mới", onmounted: |e| async move { let _ = e.set_focus(true).await; }, oninput: move |e| name.set(e.value()) }
                button { disabled: busy || name.read().trim().is_empty(), onclick: move |_| if let Some(f) = naming.take() { tones::build(name.peek().clone(), f) }, "Tạo" }
            }
        }
        div { class: "line2 opts",
            for (k, t, on) in [(0u8, "WB", c.wb), (1, "HSL", c.hsl), (2, "Sáng", c.light)] { label { key: "{k}", title: ["Khớp Temp, Tint theo các vùng gần trung tính", "Khớp Hue, Saturation, Luminance của tám kênh màu", "Khớp cả độ sáng trung bình (Exposure)"][k as usize], input { r#type: "checkbox", checked: on, onchange: move |e| tweak(|s| *match k { 0 => &mut s.tone.wb, 1 => &mut s.tone.hsl, _ => &mut s.tone.light } = e.checked()) } "{t}" } }
            label { title: "Mức khớp: 100 % là giống hồ sơ nhất có thể", input { r#type: "number", min: 20, max: 100, step: 5, value: "{c.force}", "aria-label": "Mức khớp", onchange: |e| tweak(|s| s.tone.force = e.value().trim().parse::<f32>().unwrap_or(85.0).clamp(20.0, 100.0)) } "%" }
        }
        button { class: "wide", disabled: busy || !(c.wb || c.hsl || c.light), title: "Tự chỉnh Temp, Tint và Color Mixer cho giống hồ sơ màu, mỗi ảnh tính riêng", onclick: |_| tones::fit(level_targets(), ""), "Khớp màu" }
    }
}

// ------------------------------------------------------------ Color Grading
static ZONE: GlobalSignal<usize> = Signal::global(|| 0);

/// Chuột trên vòng màu.
pub fn wheel_hand(what: &str, x: f32, y: f32) {
    let i = at(ShadowHue) + *ZONE.peek() * 3;
    let (dx, dy) = (x * 2.0 - 1.0, y * 2.0 - 1.0);
    let (hue, sat) = (dy.atan2(dx).to_degrees().rem_euclid(360.0).round(), (dx.hypot(dy).min(1.0) * 100.0).round());
    let put = move |old: &Edit| { let mut e = old.clone(); e.set(i, hue); e.set(i + 1, sat); e };
    match what {
        "down" | "move" => { let e = put(&seen()); *DRAFT.write() = Some(e) }
        "up" => { *DRAFT.write() = None; acts::pull(targets(), "Color Grading", put) }
        "twice" => { *DRAFT.write() = None; acts::pull(targets(), "Color Grading", move |old| { let mut e = old.clone(); e.set(i + 1, 0.0); e }) }
        _ => {}
    }
}

#[component]
pub fn Grading() -> Element {
    let (zone, e) = (*ZONE.read(), seen());
    let i = at(ShadowHue) + zone * 3;
    let (sin, cos) = e.get(i).to_radians().sin_cos();
    let r = e.get(i + 1) / 2.0;
    rsx! {
        Part { id: "grading", title: "Color Grading",
            div { class: "tabs3",
                for (k, n) in ["Shadows", "Midtones", "Highlights", "Global"].into_iter().enumerate() { button { key: "{n}", class: if zone == k { "on" }, onclick: move |_| *ZONE.write() = k, "{n}" } }
            }
            div { class: "wheel", "data-pad": "wheel", title: "Kéo ra xa tâm để đậm hơn, nhấp đúp để bỏ màu", i { style: "left:{50.0 + r * cos}%;top:{50.0 + r * sin}%;background:lch(65% {e.get(i + 1) * 0.6} {e.get(i)})" } }
            Row { i, name: "Hue", groove: "linear-gradient(90deg,lch(65% 55 0),lch(65% 55 60),lch(65% 55 120),lch(65% 55 180),lch(65% 55 240),lch(65% 55 300),lch(65% 55 360))" }
            Row { i: i + 1, name: "Saturation" }
            Row { i: i + 2, name: "Luminance" }
            h2 { "Cả bốn vùng" }
            Rows { list: vec![(Blending, "Blending"), (Dial::Balance, "Balance")] }
        }
    }
}

// ------------------------------------------------------------ các mục chỉ có thanh
#[component]
pub fn Detail() -> Element {
    let e = seen();
    rsx! {
        Part { id: "detail", title: "Detail", extra: rsx! { button { class: "tiny", title: "Đo nhiễu của ảnh rồi đặt Luminance, Color", onclick: |_| tools::auto_noise(), "Đo nhiễu" } },
            SmartBox { brief: false }
            h2 { "Sharpening" }
            Row { i: at(Sharp), name: "Amount" }
            if e[Sharp] > 0.0 { Rows { list: vec![(SharpRadius, "Radius"), (SharpDetail, "Detail"), (SharpMask, "Masking")] } }
            h2 { "Noise Reduction" }
            Row { i: at(NrLight), name: "Luminance" }
            if e[NrLight] > 0.0 { Rows { list: vec![(NrLightDetail, "Detail"), (NrLightContrast, "Contrast")] } }
            Row { i: at(NrColour), name: "Color" }
            if e[NrColour] > 0.0 { Rows { list: vec![(NrColourDetail, "Detail"), (NrColourSmooth, "Smoothness")] } }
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
            button { class: if on { "full on" } else { "full" }, "aria-pressed": on, title: "Một nút làm hai việc: AI khử nhiễu rồi bù nét lại, dùng được cho JPG. Chạy nền, mỗi ảnh được đo riêng: ảnh sạch để nguyên, nhiễu nhẹ khử nhẹ, ISO cao bị bết thì AI dựng lại. Chọn nhiều ảnh thì áp cho cả loạt. Bấm lần nữa để tắt", onclick: press, "Smart Denoise" if ids.len() > 1 { " · {ids.len()} ảnh" } }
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
    rsx! {
        Part { id: "lens", title: "Lens Corrections",
            Tick { d: FixCa, name: "Khử sắc sai (Chromatic Aberration)", title: "Viền xanh, đỏ ở rìa ảnh do ống kính" }
            Rows { list: vec![(Distort, "Distortion"), (LensVig, "Vignetting"), (LensVigMid, "Midpoint")] }
            h2 { "Defringe" }
            Rows { list: vec![(FringePurple, "Viền tím"), (FringeGreen, "Viền xanh lá")] }
        }
    }
}

#[component]
pub fn TransformPart() -> Element {
    let now = seen()[Upright] as usize;
    let lines = *TOOL.read() == Tool::Lines;
    rsx! {
        Part { id: "transform", title: "Transform",
            div { class: "tabs3 six",
                for (i, (u, t)) in UPS.into_iter().zip(["Không dựng thẳng", "Cân bằng, sửa vừa phải", "Tự kẻ các đường phải thẳng", "Chỉ xoay cho ngang", "Dựng đường dọc", "Dựng cả dọc lẫn ngang"]).enumerate() {
                    button { key: "{i}", class: if now == i { "on" }, title: t, onclick: move |_| if lines && u == Up::Guided { hold(Tool::None) } else { tools::upright(u, false) }, "{u:?}" }
                }
            }
            if lines { p { class: "hint", "Kẻ trên ảnh 2 tới 4 đường, rồi Enter hoặc bấm Guided lần nữa." } }
            Rows { list: vec![(Vertical, "Vertical"), (Horizontal, "Horizontal"), (Rotate, "Rotate"), (Aspect, "Aspect"), (Scale, "Scale"), (ShiftX, "X Offset"), (ShiftY, "Y Offset")] }
            Tick { d: Constrain, name: "Constrain: không để lộ chỗ trống", title: "Phóng ảnh vừa đủ để mép không hở" }
        }
    }
}

#[component]
pub fn Effects() -> Element {
    let style = seen()[VigStyle] as usize;
    rsx! {
        Part { id: "effects", title: "Effects",
            h2 { "Tối góc (sau khi cắt)" }
            div { class: "line2", label { r#for: "vig", "Kiểu" }
                select { id: "vig", onchange: |e| put("Vignette", VigStyle, e.value().parse().unwrap_or(0.0)), for (i, n) in ["Highlight Priority", "Paint Overlay", "Color Priority"].iter().enumerate() { option { key: "{i}", value: "{i}", selected: i == style, "{n}" } } }
            }
            Rows { list: vec![(Vig, "Amount"), (VigMid, "Midpoint"), (VigRound, "Roundness"), (VigFeather, "Feather"), (VigKeep, "Highlights")] }
            h2 { "Hạt phim (Grain)" }
            Rows { list: vec![(Grain, "Amount"), (GrainSize, "Size"), (GrainRough, "Roughness")] }
        }
    }
}

#[component]
pub fn Calibration() -> Element {
    rsx! {
        Part { id: "calibration", title: "Calibration",
            Row { i: at(CalTint), name: "Shadows Tint", groove: TINT }
            for (n, h, s) in [("Red Primary", CalRedHue, CalRedSat), ("Green Primary", CalGreenHue, CalGreenSat), ("Blue Primary", CalBlueHue, CalBlueSat)] {
                h2 { key: "{n}", "{n}" }
                Rows { list: vec![(h, "Hue"), (s, "Saturation")] }
            }
        }
    }
}
