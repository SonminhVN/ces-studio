//! Tab Develop. Đang kéo thanh thì dựng bản nhỏ cho kịp tay, dừng tay thì dựng bản đủ nét.
use crate::{acts, cull::Film, load::{self, Pixels}, model::*};
use ces_core::{photo::{render, Edit, Skin}, white::{self, Cover}};
use dioxus::prelude::*;
use std::cell::{Cell, RefCell};
use std::rc::Rc;
use wasm_bindgen::JsCast;
use web_sys::{CanvasRenderingContext2d, HtmlCanvasElement};

const FULL: u32 = 1600;
const FAST: u32 = 640;

/// Thiết lập đang kéo dở của ảnh đang xem, chưa vào History.
static DRAFT: GlobalSignal<Option<Edit>> = Signal::global(|| None);

struct Base {
    id: u32,
    full: Rc<Pixels>,
    fast: Rc<Pixels>,
    cover: Option<Rc<[Cover; 2]>>, // vùng da ở hai cỡ đó
}
thread_local! {
    static BASE: RefCell<Option<Base>> = const { RefCell::new(None) };
    static TURN: Cell<u32> = const { Cell::new(0) };       // lượt vẽ mới nhất: lượt cũ thấy số đổi thì thôi
    static TINY: RefCell<Option<(u32, Rc<Pixels>)>> = const { RefCell::new(None) };
}

fn context(id: &str) -> Option<(HtmlCanvasElement, CanvasRenderingContext2d)> {
    let c: HtmlCanvasElement = web_sys::window()?.document()?.get_element_by_id(id)?.unchecked_into();
    let x = c.get_context("2d").ok()??.unchecked_into();
    Some((c, x))
}

fn paint(p: &Pixels, e: &Edit, cover: Option<&Cover>) {
    let Some((c, x)) = context("stage") else { return };
    let rgb = if *BEFORE.peek() { p.rgb.clone() } else { white::develop(&p.rgb, p.w, p.h, e, cover) };
    if c.width() != p.w as u32 || c.height() != p.h as u32 {
        c.set_width(p.w as u32);
        c.set_height(p.h as u32);
    }
    if let Ok(d) = load::bytes(p, &rgb) {
        let _ = x.put_image_data(&d, 0.0, 0.0);
    }
}

/// Vẽ lại ảnh đang xem: bản nhanh ngay, bản nét sau khi ngừng kéo.
async fn draw(id: u32, e: Edit, moving: bool) {
    let turn = TURN.with(|t| {
        t.set(t.get() + 1);
        t.get()
    });
    let stale = || TURN.with(|t| t.get() != turn);
    let have = BASE.with(|b| b.borrow().as_ref().filter(|b| b.id == id).map(|b| (b.full.clone(), b.fast.clone(), b.cover.clone())));
    let (full, fast, mut cover) = match have {
        Some(v) => v,
        None => {
            let Some(p) = photo(id) else { return };
            let (Ok(a), Ok(b)) = (load::pixels(&p.file, FULL, p.turn).await, load::pixels(p.small.as_ref().unwrap_or(&p.file), FAST, if p.small.is_some() { 0 } else { p.turn }).await) else { return };
            let v = (Rc::new(a), Rc::new(b), None);
            BASE.with(|b| *b.borrow_mut() = Some(Base { id, full: v.0.clone(), fast: v.1.clone(), cover: None }));
            v
        }
    };
    if e.skin.amt > 0.0 && cover.is_none() {
        if let Some(s) = photo(id).and_then(|p| p.skin) {
            if let Ok(a) = load::area(&s).await {
                let c = Rc::new([a.at(full.w, full.h), a.at(fast.w, fast.h)]);
                cover = Some(c.clone());
                BASE.with(|b| b.borrow_mut().iter_mut().filter(|b| b.id == id).for_each(|b| b.cover = Some(c.clone())));
            }
        }
    }
    let cover = |i: usize| cover.as_ref().map(|c| &c[i]);
    load::pause(0).await.ok();             // nhường cho thanh kéo cập nhật; có lượt mới hơn thì bỏ lượt này
    if stale() {
        return;
    }
    if moving {
        paint(&fast, &e, cover(1));
        load::pause(160).await.ok();
        if stale() {
            return;
        }
    }
    paint(&full, &e, cover(0));
}

fn seen() -> Edit {
    DRAFT.read().clone().or_else(|| current().map(|p| p.edit)).unwrap_or_default()
}

// ------------------------------------------------------------ histogram
#[component]
pub fn Histogram() -> Element {
    use_effect(|| {
        let e = seen();
        let Some(p) = current() else { return };
        spawn(async move {
            let have = TINY.with(|t| t.borrow().as_ref().filter(|t| t.0 == p.id).map(|t| t.1.clone()));
            let x = match (have, p.small) {
                (Some(x), _) => x,
                (None, Some(s)) => {
                    let Ok(x) = load::pixels(&s, 220, 0).await else { return };
                    let x = Rc::new(x);
                    TINY.with(|t| *t.borrow_mut() = Some((p.id, x.clone())));
                    x
                }
                _ => return,
            };
            bars(&render(&x.rgb, x.w, x.h, &e));
        });
    });
    rsx! { canvas { id: "hist", class: "hist", width: 256, height: 84, "aria-label": "Histogram" } }
}

fn bars(rgb: &[f32]) {
    let Some((_, x)) = context("hist") else { return };
    let mut n = [[0f32; 128]; 3];
    for q in rgb.chunks_exact(3) {
        for k in 0..3 {
            n[k][(q[k].clamp(0.0, 1.0) * 127.0) as usize] += 1.0;
        }
    }
    let mut all: Vec<f32> = n.iter().flat_map(|c| c[2..126].iter().copied()).collect();
    all.sort_by(f32::total_cmp);
    let top = all[all.len() * 99 / 100].max(1.0);
    x.clear_rect(0.0, 0.0, 256.0, 84.0);
    let _ = x.set_global_composite_operation("lighter");
    for (c, colour) in n.iter().zip(["#7d2f2f", "#2f6e39", "#32509a"]) {
        x.set_fill_style_str(colour);
        x.begin_path();
        x.move_to(0.0, 84.0);
        for (i, v) in c.iter().enumerate() {
            x.line_to(i as f64 * 256.0 / 127.0, 84.0 - 80.0 * (v / top).min(1.0).sqrt() as f64);
        }
        x.line_to(256.0, 84.0);
        x.fill();
    }
    let _ = x.set_global_composite_operation("source-over");
}

// ------------------------------------------------------------ thanh kéo
type Get = fn(&Edit) -> f32;
type Set = fn(&mut Edit, f32);

#[derive(Clone, Props)]
struct RowProps {
    name: &'static str,
    get: Get,
    set: Set,
    #[props(default = 100.0)]
    most: f32,
    #[props(default = true)]
    both: bool, // kéo được cả hai phía của số 0
    #[props(default = 1.0)]
    step: f32,
    #[props(default)]
    groove: String,
}

impl PartialEq for RowProps {
    fn eq(&self, o: &Self) -> bool {
        self.name == o.name && self.groove == o.groove
    }
}

#[allow(non_snake_case)]
fn Row(p: RowProps) -> Element {
    let v = (p.get)(&seen());
    let (set, name, step) = (p.set, p.name, p.step);
    let put = move |v: f32, done: bool| {
        let mut e = seen();
        set(&mut e, v);
        if done {
            *DRAFT.write() = None;
            acts::apply(NOW.peek().iter().copied().collect(), name, move |old| {
                let mut n = old.clone();
                set(&mut n, v);
                n
            });
        } else {
            *DRAFT.write() = Some(e);
        }
    };
    let text = if step < 1.0 { format!("{v:+.2}") } else { format!("{v:+.0}") };
    let text = if v == 0.0 { "0".to_string() } else { text };
    rsx! {
        div { class: "row",
            span { title: "Nhấp đúp để về 0", ondoubleclick: move |_| put(0.0, true), "{name}" }
            input {
                r#type: "range",
                min: if p.both { -p.most } else { 0.0 },
                max: p.most,
                step: "{step}",
                value: "{v}",
                class: if !p.groove.is_empty() { "tinted" },
                style: "--g:{p.groove}",
                "aria-label": "{name}",
                oninput: move |e| if let Ok(v) = e.value().parse() { put(v, false) },
                onchange: move |e| if let Ok(v) = e.value().parse() { put(v, true) },
                ondoubleclick: move |_| put(0.0, true),
            }
            output { "{text}" }
        }
    }
}

macro_rules! row {
    ($name:expr, $f:ident) => { rsx! { Row { name: $name, get: |e| e.$f, set: |e, v| e.$f = v } } };
    ($name:expr, $f:ident, $groove:expr) => { rsx! { Row { name: $name, get: |e| e.$f, set: |e, v| e.$f = v, groove: $groove } } };
}

const COLOURS: [(&str, f32); 8] = [("Đỏ", 0.0), ("Cam", 30.0), ("Vàng", 58.0), ("Xanh lá", 115.0), ("Xanh ngọc", 180.0), ("Xanh dương", 220.0), ("Tím", 272.0), ("Hồng tím", 312.0)];

macro_rules! eight {
    ($f:ident, $groove:expr) => { rsx! {
        Row { name: COLOURS[0].0, get: |e| e.$f[0], set: |e, v| e.$f[0] = v, groove: $groove(0) }
        Row { name: COLOURS[1].0, get: |e| e.$f[1], set: |e, v| e.$f[1] = v, groove: $groove(1) }
        Row { name: COLOURS[2].0, get: |e| e.$f[2], set: |e, v| e.$f[2] = v, groove: $groove(2) }
        Row { name: COLOURS[3].0, get: |e| e.$f[3], set: |e, v| e.$f[3] = v, groove: $groove(3) }
        Row { name: COLOURS[4].0, get: |e| e.$f[4], set: |e, v| e.$f[4] = v, groove: $groove(4) }
        Row { name: COLOURS[5].0, get: |e| e.$f[5], set: |e, v| e.$f[5] = v, groove: $groove(5) }
        Row { name: COLOURS[6].0, get: |e| e.$f[6], set: |e, v| e.$f[6] = v, groove: $groove(6) }
        Row { name: COLOURS[7].0, get: |e| e.$f[7], set: |e, v| e.$f[7] = v, groove: $groove(7) }
    } };
}

// ------------------------------------------------------------ preset
/// Preset có sẵn của bản 1.x dùng được với các thanh đã có ở đây.
fn presets() -> [(&'static str, Edit); 8] {
    let z = Edit::default;
    [
        ("Tươi sáng", Edit { vibrance: 25.0, clarity: 10.0, contrast: 10.0, ..z() }),
        ("Ấm áp", Edit { temp: 15.0, vibrance: 10.0, ..z() }),
        ("Mát", Edit { temp: -12.0, tint: 3.0, ..z() }),
        ("Tương phản cao", Edit { contrast: 35.0, clarity: 15.0, blacks: -10.0, whites: 10.0, ..z() }),
        ("Da mịn", Edit { texture: -20.0, clarity: -10.0, vibrance: 10.0, ..z() }),
        ("Sáng da", Edit { exposure: 0.2, shadows: 20.0, lum: [0.0, 15.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], sat: [0.0, -8.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], ..z() }),
        ("Sân cỏ đêm", Edit {
            hue: [0.0, -6.0, 14.0, -32.0, 4.0, 10.0, 0.0, 0.0], sat: [0.0, 0.0, 8.0, 28.0, 0.0, 6.0, 0.0, 0.0], lum: [0.0, 0.0, 0.0, 4.0, -4.0, -4.0, 0.0, 0.0], ..z()
        }),
        ("Đen trắng", Edit { bw: true, contrast: 14.0, ..z() }),
    ]
}

// ------------------------------------------------------------ cả tab
/// Khung vẽ ảnh đang xem với thiết lập hiện tại; Culling dùng lại khi xem lớn ảnh đã chỉnh.
#[component]
pub fn Stage(#[props(default)] style: String) -> Element {
    let mut last = use_signal(|| None::<u32>);
    use_effect(move || {
        let (moving, e, before) = (DRAFT.read().is_some(), seen(), *BEFORE.read());
        let _ = before;
        let Some(id) = *NOW.read() else { return };
        if *last.peek() != Some(id) {
            last.set(Some(id));
            *DRAFT.write() = None;
        }
        spawn(draw(id, e, moving));
    });
    rsx! { canvas { id: "stage", style } }
}

#[component]
pub fn Develop() -> Element {
    let mut part = use_signal(|| 0usize);
    let Some(p) = current() else { return rsx! {} };
    let (before, done) = (*BEFORE.read(), p.at);
    let light = |i: usize| format!("linear-gradient(90deg,#000,hsl({} 70% 50%),#fff)", COLOURS[i].1);
    let deep = |i: usize| format!("linear-gradient(90deg,#777,hsl({} 80% 50%))", COLOURS[i].1);
    let turn = |i: usize| format!("linear-gradient(90deg,hsl({} 70% 50%),hsl({} 70% 50%),hsl({} 70% 50%))", COLOURS[i].1 - 30.0, COLOURS[i].1, COLOURS[i].1 + 30.0);
    rsx! {
        div { class: "dev",
            aside { class: "rail",
                h2 { "Preset" }
                for (name, e) in presets() {
                    button { key: "{name}", class: "line", onclick: move |_| { let e = e.clone(); acts::apply(targets(), name, move |old| Edit { skin: old.skin, ..e.clone() }) }, span { "{name}" } }
                }
                h2 { "History" }
                for (i, (name, _)) in p.past.iter().enumerate().rev().take(40) {
                    button { key: "{i}", class: if i == done { "line on" } else { "line" }, onclick: move |_| acts::undo(i as isize - done as isize), span { "{name}" } }
                }
            }
            main {
                div { class: "stagebox",
                    Stage {}
                    if before {
                        span { class: "badge", "Ảnh gốc" }
                    }
                }
                Film {}
            }
            aside { class: "side",
                Histogram {}
                div { class: "pair",
                    button { class: "main", disabled: BUSY.read().is_some(), title: "AI Auto Tone, Auto màu, trắng da nhẹ (Ctrl+Shift+U)", onclick: |_| acts::full(), "FULL AUTO" }
                    button { title: "AI nhận cảnh, đo sáng theo da (Ctrl+U)", onclick: |_| acts::tone(), "Auto Tone" }
                }
                div { class: "pair",
                    button { class: if before { "on" }, title: "Trước / sau (\\)", onclick: move |_| *BEFORE.write() = !before, "Ảnh gốc" }
                    button { title: "Bỏ mọi chỉnh sửa", onclick: |_| acts::reset(), "Bỏ chỉnh" }
                }
                h2 { "Cân bằng trắng" }
                {row!("Temp", temp, "linear-gradient(90deg,#3f6fc4,#8a8a8a,#d9a93a)".to_string())}
                {row!("Tint", tint, "linear-gradient(90deg,#4d9a4d,#8a8a8a,#b956a8)".to_string())}
                h2 { "Sáng tối" }
                Row { name: "Exposure", get: |e| e.exposure, set: |e, v| e.exposure = v, most: 5.0, step: 0.05 }
                {row!("Contrast", contrast)}
                {row!("Highlights", highlights)}
                {row!("Shadows", shadows)}
                {row!("Whites", whites)}
                {row!("Blacks", blacks)}
                h2 { "Chi tiết và màu" }
                {row!("Texture", texture)}
                {row!("Clarity", clarity)}
                {row!("Vibrance", vibrance)}
                {row!("Saturation", saturation)}
                h2 { "Trắng da" }
                Row { name: "Mức", get: |e| e.skin.amt, set: |e, v| e.skin.amt = v, both: false }
                if seen().skin.amt > 0.0 {
                    div { class: "tabs3",
                        for (i, n) in ["Tự nhiên", "Beauty", "Trắng sáng"].into_iter().enumerate() {
                            button { key: "{n}", class: if seen().skin.look as usize == i { "on" }, onclick: move |_| acts::apply(NOW.peek().iter().copied().collect(), n, move |old| Edit { skin: Skin { look: i as u8, ..old.skin }, ..old.clone() }), "{n}" }
                        }
                    }
                    Row { name: "Sáng", get: |e| e.skin.light, set: |e, v| e.skin.light = v }
                    Row { name: "Hồng", get: |e| e.skin.pink, set: |e, v| e.skin.pink = v }
                    Row { name: "Đậm", get: |e| e.skin.sat, set: |e, v| e.skin.sat = v }
                }
                h2 { class: "with", "Color Mixer" button { title: "Tự cân các màu của ảnh này", onclick: |_| acts::colour(), "Auto" } }
                div { class: "tabs3",
                    for (i, n) in ["Hue", "Saturation", "Luminance"].into_iter().enumerate() {
                        button { key: "{n}", class: if part() == i { "on" }, onclick: move |_| part.set(i), "{n}" }
                    }
                }
                div { key: "mix{part}",
                    match part() {
                        0 => eight!(hue, turn),
                        1 => eight!(sat, deep),
                        _ => eight!(lum, light),
                    }
                }
            }
        }
    }
}
